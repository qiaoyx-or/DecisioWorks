# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Shared adapter helpers for DecisioCore-facing GOCK engine wrappers.

GOCK DecisionLayer exposes engine behavior through concrete classes such as
``WorkshopEngine`` and ``CircularSequenceEngine``. This mixin adds the
DecisioCore-facing capability boundary around those classes without changing
GOCK internals.

Design boundary:
    - Capabilities are advertised as JSON-safe metadata for agents, recipes, and
      capability modules.
    - Objective-system and marginal-control modules may pass compiled payloads
      through this layer, but their domain logic should stay solver-agnostic.
    - Unsupported generic payloads fail explicitly; callers should use named
      advertised capabilities instead of relying on silent no-ops.
"""

from __future__ import annotations

from typing import Any

try:
    from .capabilities import EngineCapability, ObjectiveTerm, capability_map
    from .solver_config import normalize_solver_config
except ImportError:  # pragma: no cover - supports direct script execution
    from engine_adapters.capabilities import EngineCapability, ObjectiveTerm, capability_map
    from engine_adapters.solver_config import normalize_solver_config


class CapabilityAwareAdapterMixin:
    """Common behavior shared by concrete GOCK adapters.

    The mixin intentionally does not create constraints or objectives itself.
    It only manages adapter-local state, capability discovery, safe solver
    configuration, and boundary payload acceptance so concrete engines remain
    thin wrappers around GOCK DecisionLayer implementations.
    """

    CAPABILITIES: tuple[EngineCapability, ...] = ()
    OBJECTIVE_TERMS: tuple[ObjectiveTerm, ...] = ()
    ENGINE_NAME = "decision_engine"

    def _init_adapter_state(self) -> None:
        """Initialize DecisioCore adapter state isolated from GOCK class state.

        DecisionLayer note: ``EngineBase.objectives`` is used to save objective
        terms, and those terms are usually created by soft constraints before
        ``create_objective`` computes the weighted sum. GOCK currently defines
        objectives as class-level state, so adapter instances must shadow it with
        an instance-level dict.
        """
        self.objectives = {}
        self._solver_config: dict[str, Any] = {}
        self._boundary_constraints: Any = None
        self._boundary_bridge: dict[str, Any] = {}
        self._objective_bridge: dict[str, Any] = {}

    def list_capabilities(self) -> list[dict[str, Any]]:
        """Return JSON-safe capability metadata for discovery and recipes."""

        return [
            capability.to_dict() for capability in self.CAPABILITIES
        ]

    def capability_map(self) -> dict[str, dict[str, Any]]:
        """Return JSON-safe capability metadata keyed by capability name."""

        return {
            name: capability.to_dict()
            for name, capability in capability_map(self.CAPABILITIES).items()
        }

    def has_capability(self, name: str) -> bool:
        """Return True when a capability is advertised as usable.

        Status values such as ``accepted_metadata_only`` still count as usable:
        they describe a deliberately limited adapter contract rather than an
        unsupported feature.
        """

        capability = capability_map(self.CAPABILITIES).get(name)
        return capability is not None and capability.status != "unsupported"

    def require_capability(self, name: str) -> dict[str, Any]:
        """Return capability metadata or raise a clear adapter-boundary error."""

        capability = capability_map(self.CAPABILITIES).get(name)
        if capability is None or capability.status == "unsupported":
            available = ", ".join(sorted(capability_map(self.CAPABILITIES)))
            raise NotImplementedError(
                f"{self.ENGINE_NAME} does not support capability {name!r}. "
                f"Available capabilities: {available}"
            )

        return capability.to_dict()

    def dynamic_objective_terms(self) -> tuple[ObjectiveTerm, ...]:
        """Return runtime objective terms created after model setup.

        Some GOCK materials are only known after constraints have expanded over
        scene data, for example ``waittime.by_workcenter.<code>``. Concrete
        adapters expose those raw materials here; objective_system and
        marginal_control provide the business names through aliases or compiled
        payloads.
        """

        return ()

    def all_objective_terms(self) -> tuple[ObjectiveTerm, ...]:
        """Return static plus runtime objective terms exposed by this adapter."""

        return tuple(self.OBJECTIVE_TERMS) + tuple(
            self.dynamic_objective_terms()
        )

    def list_objective_terms(self) -> list[dict[str, Any]]:
        """Return atomic GOCK objective materials exposed by this adapter."""

        return [term.to_dict() for term in self.all_objective_terms()]

    def objective_term_map(self) -> dict[str, dict[str, Any]]:
        """Return objective materials keyed by adapter-facing material name."""

        return {term.name: term.to_dict() for term in self.all_objective_terms()}

    def objective_material_status(self) -> list[dict[str, Any]]:
        """Expose runtime GOCK objective-material availability.

        GOCK ``EngineBase.objectives`` is the bottom-layer material pool used by
        ``create_objective``. This status makes the bridge explicit: a canonical
        objective-system term is only applicable after its material has been
        created by the corresponding constraint/capability.
        """

        objective_materials = getattr(self, "objectives", {})
        return [
            {
                **term.to_dict(),
                "created": term.material in objective_materials,
            }
            for term in self.all_objective_terms()
        ]

    def resolve_objective_weights(
            self,
            weights: dict[str, float] | None,
            *,
            strict: bool = True,
    ) -> dict[str, float]:
        """Map objective-system weights to GOCK objective material weights.

        GOCK materials are created by enabled constraints and stored in
        ``self.objectives``. This method keeps adapter logic thin: it accepts raw
        material keys plus objective_system / marginal_control aliases and maps
        them to GOCK material weights.
        """

        input_weights = dict(weights or {})
        terms = tuple(self.all_objective_terms())
        if not terms:
            self._objective_bridge = {
                "input_weights": input_weights,
                "resolved_weights": input_weights,
                "mapping": {},
                "unknown_terms": [],
                "missing_materials": [],
                "material_status": [],
            }
            return input_weights

        term_index: dict[str, ObjectiveTerm] = {}
        for term in terms:
            term_index[term.name] = term
            for alias in term.aliases:
                term_index.setdefault(alias, term)

        resolved: dict[str, float] = {}
        mapping: dict[str, dict[str, str]] = {}
        seen_canonical: dict[str, str] = {}
        unknown_terms: list[str] = []
        missing_materials: list[str] = []
        objective_materials = getattr(self, "objectives", {})

        for raw_name, raw_weight in input_weights.items():
            name = str(raw_name)
            term = term_index.get(name)
            if term is None:
                unknown_terms.append(name)
                continue

            if term.name in seen_canonical and seen_canonical[term.name] != name:
                raise ValueError(
                    "Objective term conflict: "
                    f"{seen_canonical[term.name]!r} and {name!r} both map to "
                    f"{term.name!r}. Use the canonical objective_system name."
                )

            seen_canonical[term.name] = name
            material = term.material
            if material not in objective_materials:
                missing_materials.append(f"{term.name}->{material}")

            resolved[material] = resolved.get(material, 0.0) + float(raw_weight)
            mapping[name] = {
                "canonical": term.name,
                "material": material,
                "source_capability": term.source_capability,
                "created": material in objective_materials,
            }

        if strict and unknown_terms:
            available = ", ".join(term.name for term in terms)
            raise ValueError(
                "Unsupported objective_system terms: "
                f"{', '.join(sorted(unknown_terms))}. Available terms: {available}"
            )

        if strict and missing_materials:
            raise ValueError(
                "Objective materials have not been created by enabled constraints: "
                f"{', '.join(sorted(missing_materials))}"
            )

        self._objective_bridge = {
            "input_weights": input_weights,
            "resolved_weights": dict(resolved),
            "mapping": mapping,
            "unknown_terms": sorted(unknown_terms),
            "missing_materials": sorted(missing_materials),
            "material_status": self.objective_material_status(),
        }
        return resolved

    def apply_constraint_payload(self, payload: dict[str, Any]) -> None:
        """Reject generic solver-agnostic payloads until explicitly mapped.

        This prevents upper layers from assuming that arbitrary DecisioCore
        constraint payloads have been applied to GOCK. Concrete adapters should
        add explicit translation only when the target DecisionLayer method and
        required business-data fields are known.
        """

        raise NotImplementedError(
            f"generic constraint payloads are not supported by {self.ENGINE_NAME}; "
            "use advertised engine capabilities instead"
        )

    def apply_boundary_constraints(self, boundaries: Any) -> dict[str, Any]:
        """Accept marginal-control boundary payloads at the adapter boundary.

        Boundary payloads stay solver-agnostic here. Objective-like boundary
        controls are expected to be routed through ``objective_system`` before
        ``create_objective`` reaches GOCK materials. ``lower`` / ``upper`` are
        optimization boundary-setting fields, not a direct marginal-control to
        GOCK-constraint mapping; translating them requires an explicitly
        registered adapter node.
        """

        self.require_capability("boundary_constraints")
        self._boundary_constraints = boundaries
        self._boundary_bridge = self._summarize_boundary_bridge(boundaries)

        return self._boundary_bridge

    def boundary_bridge_status(self) -> dict[str, Any]:
        """Return the latest marginal-control bridge summary."""

        return dict(self._boundary_bridge)

    def apply_solver_config(
            self,
            config: dict[str, Any] | None
    ) -> dict[str, Any]:
        """Normalize solver runtime options before calling GOCK ``run``.

        The normalized copy is stored for audit/debug visibility and returned to
        the concrete adapter, which passes it to the protected kernel.
        """

        self.require_capability("solver_config")
        self._solver_config = normalize_solver_config(config)
        return self._solver_config

    def _summarize_boundary_bridge(self, boundaries: Any) -> dict[str, Any]:
        normalized = self._iter_boundary_payloads(boundaries)
        objective_routes = []
        deferred = []
        for boundary in normalized:
            metadata = dict(boundary.get("metadata", {}) or {})
            objective_keys = []
            for key in ("objective_adjustments", "objective_weights"):
                payload = metadata.get(key) or boundary.get(key)
                if isinstance(payload, dict):
                    objective_keys.extend(str(name) for name in payload)

            objective_term = (
                metadata.get("objective_term")
                or metadata.get("target_objective")
                or metadata.get("objective_name")
                or boundary.get("objective_term")
                or boundary.get("target_objective")
                or boundary.get("objective_name")
            )
            if objective_term:
                objective_keys.append(str(objective_term))

            if objective_keys:
                objective_routes.append({
                    "margin_id": boundary.get("margin_id"),
                    "boundary_id": boundary.get("id", ""),
                    "expression_key": boundary.get("expression_key", ""),
                    "objective_terms": sorted(set(objective_keys)),
                    "route": "marginal_control -> objective_system -> engine_adapters",
                })
            else:
                deferred.append({
                    "margin_id": boundary.get("margin_id"),
                    "boundary_id": boundary.get("id", ""),
                    "expression_key": boundary.get("expression_key", ""),
                    "reason": "no registered objective target; optimization-boundary setting translation deferred",
                })

        if objective_routes and deferred:
            status = "partial_objective_bridge"
        elif objective_routes:
            status = "routed_to_objective_system"
        else:
            status = "accepted_metadata_only"

        return {
            "schema": "DecisioCore.engine_adapters.boundary_bridge.v1",
            "status": status,
            "boundary_count": len(normalized),
            "objective_routes": objective_routes,
            "deferred_boundaries": deferred,
        }

    def _iter_boundary_payloads(
            self,
            boundaries: Any
    ) -> list[dict[str, Any]]:
        if boundaries is None:
            return []

        if isinstance(boundaries, dict):
            items = boundaries.values()
        elif isinstance(boundaries, (list, tuple)):
            items = boundaries
        else:
            return [{"value": boundaries}]

        normalized = []
        for item in items:
            if hasattr(item, "to_dict"):
                payload = item.to_dict()
            elif isinstance(item, dict):
                payload = dict(item)
            else:
                payload = {"value": item}
            normalized.append(payload)

        return normalized
