from __future__ import annotations

from typing import Any

try:
    from core.context import DecisionContext
    from core.result import ActionResult
    from core.types import StandardActionType
    from registry.capability import CapabilityRegistry
except ModuleNotFoundError:  # pragma: no cover - package import mode
    from ..core.context import DecisionContext
    from ..core.result import ActionResult
    from ..core.types import StandardActionType
    from ..registry.capability import CapabilityRegistry

from .boundary import Boundary
from .consensus import ConsensusManager
from .report import MarginalizationReport
from .engine import SpaceControl


DEFAULT_MARGIN_KEY = "marginal_control"
LEGACY_MARGIN_KEY = "marginalization"

_REMOVED_METHODS = {
    "decomposition",
    "component",
    "components",
    "compression",
    "orbit",
    "orbits",
}
_REMOVED_MESSAGE = (
    "Matrix marginalization has been removed from DecisioCore; "
    "use marginal_control boundary payloads instead."
)


def register_marginal_control_capabilities(
    cap_reg: CapabilityRegistry,
    *,
    priority: int = 80,
    version: str = "v1.0",
) -> None:
    cap_reg.register_handler(
        StandardActionType.IMPACT_ANALYSIS,
        marginal_control_impact_analysis,
        priority=priority,
        version=version,
        singleton=True,
        tags={"layer": "marginal_control", "source": "DecisioCore"},
    )
    cap_reg.register_handler(
        StandardActionType.LOCAL_ADJUSTMENT,
        marginal_control_boundary_control,
        priority=priority,
        version=version,
        singleton=True,
        tags={"layer": "marginal_control", "source": "DecisioCore"},
    )


def marginal_control_impact_analysis(
        ctx: DecisionContext,
        params: dict[str, Any] | None = None
) -> ActionResult:
    config = _resolve_config(ctx, params)
    method = str(config.get("method", "boundary_control")).lower()
    if method in _REMOVED_METHODS:
        return ActionResult.skipped(ctx, _REMOVED_MESSAGE)

    try:
        boundary = _resolve_boundary_payload(config)
        consensus_manager = ConsensusManager()
        consensus_payload = _resolve_consensus_payload(config)
        effective_boundary_payload = dict(boundary)

        if consensus_payload:
            fused_consensus = consensus_manager.fuse_fragments(
                consensus_payload.get("fragments", ()),
                strategy=str(consensus_payload.get("strategy", "priority")),
            )
            effective_boundary_payload = {
                **fused_consensus.get("boundaries", {}),
                **effective_boundary_payload,
            }
        else:
            fused_consensus = {}

        boundaries = _coerce_boundaries(effective_boundary_payload)
        objective_adjustments = _extract_objective_adjustments(
            config,
            boundaries,
        )
        objective_candidates = _coerce_objective_candidates(
            config.get("objective_candidates")
        )
        balance = consensus_manager.assess_balance(
            boundaries,
            scope=str(config.get("balance_scope", "global")),
            bottleneck_margin_ids=config.get("bottleneck_margin_ids"),
        )
        bottlenecks = consensus_manager.detect_boundary_bottlenecks(boundaries)
    except Exception as exc:
        return ActionResult.failed(ctx, str(exc))

    report = MarginalizationReport(
        method="boundary_control",
        boundary=effective_boundary_payload,
        metadata={
            "schema": "DecisioCore.marginal_control.v1",
            "message": "Impact analysis is expressed as boundary-control payloads.",
            "balance": balance.to_dict(),
            "bottlenecks": bottlenecks,
            "consensus": fused_consensus,
            "objective_adjustments": objective_adjustments,
            "objective_candidates": objective_candidates,
        },
    )
    report_dict = report.to_dict()
    ctx.derived["marginal_control"] = {
        "schema": "DecisioCore.marginal_control.v1",
        "method": report.method,
        "report": report_dict,
        "boundary": effective_boundary_payload,
        "balance": balance.to_dict(),
        "bottlenecks": bottlenecks,
        "consensus": fused_consensus,
        "objective_adjustments": objective_adjustments,
        "objective_candidates": objective_candidates,
    }
    ctx.derived["marginal_control_report"] = report_dict
    ctx.derived["marginal_objective_adjustments"] = objective_adjustments
    ctx.metadata.setdefault("marginal_control", {})["last_method"] = report.method
    ctx.metadata.setdefault("marginal_control", {})[
        "objective_adjustment_terms"
    ] = objective_adjustments
    ctx.metadata.setdefault("marginal_control", {})[
        "objective_candidates"
    ] = objective_candidates

    return ActionResult.ok(ctx, output=report_dict)


def marginal_control_boundary_control(
        ctx: DecisionContext,
        params: dict[str, Any] | None = None
) -> ActionResult:
    config = _resolve_config(ctx, params)
    method = str(config.get("method", "boundary_control")).lower()
    if method in _REMOVED_METHODS:
        return ActionResult.skipped(ctx, _REMOVED_MESSAGE)

    try:
        boundary_payload = _resolve_boundary_payload(config)
        consensus_manager = ConsensusManager()
        consensus_payload = _resolve_consensus_payload(config)
        effective_boundary_payload = dict(boundary_payload)

        if consensus_payload:
            fused_consensus = consensus_manager.fuse_fragments(
                consensus_payload.get("fragments", ()),
                strategy=str(consensus_payload.get("strategy", "priority")),
            )
            effective_boundary_payload = {
                **fused_consensus.get("boundaries", {}),
                **effective_boundary_payload,
            }
        else:
            fused_consensus = {}

        boundaries = _coerce_boundaries(effective_boundary_payload)
        objective_adjustments = _extract_objective_adjustments(
            config,
            boundaries,
        )
        objective_candidates = _coerce_objective_candidates(
            config.get("objective_candidates")
        )
        result = SpaceControl().apply_behavior_control(
            config.get("business_adjustments"),
            config.get("objective_adjustments"),
            boundaries,
            consensus=fused_consensus or consensus_payload,
        )
        balance = consensus_manager.assess_balance(
            boundaries,
            scope=str(config.get("balance_scope", "global")),
            bottleneck_margin_ids=config.get("bottleneck_margin_ids"),
        )
        bottlenecks = consensus_manager.detect_boundary_bottlenecks(boundaries)

        result_metadata = result.to_dict()
        result_metadata.update({
            "balance": balance.to_dict(),
            "bottlenecks": bottlenecks,
            "consensus": fused_consensus,
            "objective_adjustments": objective_adjustments,
            "objective_candidates": objective_candidates,
        })
        report = MarginalizationReport(
            method="boundary_control",
            boundary=effective_boundary_payload,
            metadata=result_metadata,
        )
        report_dict = report.to_dict()

        ctx.constraints.setdefault(
            "marginal_control", {}
        )["boundaries"] = effective_boundary_payload
        ctx.constraints.setdefault(
            "marginal_control", {}
        )["boundary_constraints"] = [
            constraint.to_dict() for constraint in result.constraints
        ]
        ctx.constraints.setdefault("boundary", {}).update(
            effective_boundary_payload
        )
        ctx.derived["boundary_control_report"] = report_dict
        ctx.derived["boundary_exchange_report"] = report_dict
        ctx.derived["marginal_control"] = {
            "schema": "DecisioCore.marginal_control.v1",
            "method": "boundary_control",
            "report": report_dict,
            "boundary_constraints": [
                constraint.to_dict() for constraint in result.constraints
            ],
            "balance": balance.to_dict(),
            "bottlenecks": bottlenecks,
            "consensus": fused_consensus,
            "objective_adjustments": objective_adjustments,
            "objective_candidates": objective_candidates,
        }
        ctx.derived["marginal_objective_adjustments"] = objective_adjustments
        ctx.derived["marginal_objective_candidates"] = objective_candidates
        ctx.metadata.setdefault("marginal_control", {})[
            "objective_adjustment_terms"
        ] = objective_adjustments
        ctx.metadata.setdefault("marginal_control", {})[
            "objective_candidates"
        ] = objective_candidates
    except Exception as exc:
        return ActionResult.failed(ctx, str(exc))

    return ActionResult.ok(ctx, output=report_dict)


def _resolve_config(
        ctx: DecisionContext,
        params: dict[str, Any] | None = None
) -> dict[str, Any]:
    config: dict[str, Any] = {}
    for container in (ctx.inputs, ctx.metadata):
        value = container.get(DEFAULT_MARGIN_KEY)
        if isinstance(value, dict):
            config.update(value)

        legacy = container.get(LEGACY_MARGIN_KEY)
        if isinstance(legacy, dict):
            for key, item in legacy.items():
                config.setdefault(key, item)

    planning_bridge = ctx.derived.get("planning_marginal_control")
    if isinstance(planning_bridge, dict):
        for key, item in planning_bridge.items():
            config.setdefault(key, item)

    if params:
        config.update(params)

    return config


def _resolve_boundary_payload(config: dict[str, Any]) -> dict[str, Any]:
    boundary = config.get("boundary") or config.get("boundaries") or {}
    if isinstance(boundary, dict):
        return dict(boundary)

    raise ValueError("marginal_control boundary payload must be a dictionary")


def _resolve_consensus_payload(config: dict[str, Any]) -> dict[str, Any]:
    consensus = config.get("consensus") or {}
    if isinstance(consensus, dict):
        fragments = consensus.get("fragments")
        if fragments:
            return dict(consensus)

    fragments = config.get("consensus_fragments")
    if fragments:
        return {
            "fragments": fragments,
            "strategy": config.get("consensus_strategy", "priority"),
        }

    return {}


def _coerce_boundaries(
        boundary_payload: dict[str, Any]
) -> tuple[Boundary, ...]:
    boundaries: list[Boundary] = []
    for margin_id, payload in boundary_payload.items():
        if isinstance(payload, Boundary):
            boundaries.append(payload)
            continue

        if isinstance(payload, dict):
            actual_margin_id = str(payload.get("margin_id") or margin_id)
            lower = payload.get(
                "lower_bound",
                payload.get("lower", payload.get("value", 0))
            )
            upper = payload.get(
                "upper_bound",
                payload.get("upper", payload.get("value", lower))
            )

            metadata = dict(payload.get("metadata", {}))
            if "variable_indices" in payload:
                metadata["variable_indices"] = payload["variable_indices"]
            for key in (
                "reachable",
                "reachability",
                "violation",
                "attribution",
                "consensus_id",
                "node_id",
                "business_meaning",
                "boundary_key",
                "scope",
                "target_scope",
                "workcenter",
                "workcenter_id",
                "workcenter_code",
                "target_workcenter",
                "objective_adjustments",
                "objective_weights",
                "objective_term",
                "target_objective",
                "objective_name",
                "objective_weight",
                "objective_sense",
                "sense",
            ):
                if key in payload:
                    metadata[key] = payload[key]
            metadata.setdefault("boundary_key", str(margin_id))

            boundaries.append(
                Boundary(
                    margin_id=actual_margin_id,
                    lower_bound=lower,
                    upper_bound=upper,
                    is_soft=bool(payload.get("is_soft", True)),
                    penalty_weight=float(payload.get("penalty_weight", 1.0)),
                    target_value=payload.get("target_value"),
                    kind=str(payload.get("kind", metadata.get("kind", "control"))),
                    metadata=metadata,
                    id=str(payload.get("id", "")),
                    expression_key=str(payload.get("expression_key", "")),
                    group_id=str(payload.get("group_id", "")),
                )
            )

            continue

        value = float(payload)
        boundaries.append(
            Boundary(
                margin_id=str(margin_id),
                lower_bound=value,
                upper_bound=value,
                is_soft=False,
            )
        )

    return tuple(boundaries)



def _coerce_objective_candidates(raw: Any) -> list[dict[str, Any]]:
    """Normalize non-materialized objective candidates for audit handoff.

    Candidates describe custom, non-materialized objective hints that
    a downstream adapter may choose to turn into canonical objective_system
    terms. Stable targets such as due/makespan should be mapped to explicit
    objective materials, for example workshop waittime / capacity_wait_time,
    before they affect solving.
    """

    if not raw:
        return []

    if isinstance(raw, dict):
        iterable = [
            {
                "name": str(name),
                **(
                    dict(value)
                    if isinstance(value, dict)
                    else {"value": value}
                ),
            }
            for name, value in raw.items()
        ]
    elif isinstance(raw, (list, tuple)):
        iterable = list(raw)
    else:
        raise ValueError(
            "marginal_control objective_candidates must be a dictionary or list"
        )

    candidates: list[dict[str, Any]] = []
    for item in iterable:
        if not isinstance(item, dict):
            raise ValueError("objective candidate list items must be dictionaries")
        name = str(item.get("name") or item.get("id") or "").strip()
        if not name:
            raise ValueError("objective candidate name must not be empty")
        payload = dict(item)
        payload.setdefault("name", name)
        payload.setdefault("status", "candidate_not_materialized")
        candidates.append(payload)

    return candidates

def _extract_objective_adjustments(
        config: dict[str, Any],
        boundaries: tuple[Boundary, ...],
) -> list[dict[str, Any]]:
    """Extract target-objective adjustments from marginal-control payloads.

    marginal_control is intentionally lower than objective_system. When a
    boundary can be expressed as a canonical objective-system term, this helper
    emits DecisionFactor-compatible term configs and lets objective_system be
    the only production objective entry. Boundary values that cannot name an
    objective term remain solver-agnostic boundary constraints.
    """

    adjustments: list[dict[str, Any]] = []
    adjustments.extend(
        _coerce_objective_adjustment_payload(
            config.get("objective_adjustments"),
            source="marginal_control.config.objective_adjustments",
        )
    )

    for boundary in boundaries:
        boundary_payload = boundary.to_dict()
        metadata = dict(boundary.metadata or {})
        source = (
            boundary.id
            or boundary.expression_key
            or metadata.get("boundary_key")
            or boundary.margin_id
        )
        for key in ("objective_adjustments", "objective_weights"):
            adjustments.extend(
                _coerce_objective_adjustment_payload(
                    metadata.get(key),
                    source=f"marginal_control.boundary.{source}.{key}",
                    boundary=boundary_payload,
                )
            )

        objective_name = (
            metadata.get("objective_term")
            or metadata.get("target_objective")
            or metadata.get("objective_name")
        )
        if objective_name:
            scoped_objective_name = _scoped_objective_name(
                str(objective_name),
                metadata,
            )
            weight = metadata.get(
                "objective_weight",
                metadata.get("weight", boundary.penalty_weight),
            )
            adjustments.append(
                _objective_adjustment_term(
                    scoped_objective_name,
                    weight,
                    source=f"marginal_control.boundary.{source}",
                    sense=metadata.get("objective_sense", metadata.get("sense")),
                    boundary=boundary_payload,
                )
            )

    return adjustments


def _scoped_objective_name(name: str, payload: dict[str, Any]) -> str:
    """Return the canonical objective name for an explicit target scope.

    Fine-grained capacity controls are easier to express at marginal_control
    level as "this objective, on this workcenter" than by requiring callers to
    hand-build DecisioCore's dotted canonical name. The transformation is only
    applied when a workcenter scope is explicit; otherwise total objective
    terms such as ``capacity_idle_time`` remain unchanged.
    """

    objective_name = str(name).strip()
    if not objective_name:
        return objective_name

    if ".by_workcenter." in objective_name:
        return objective_name

    workcenter = _workcenter_scope_value(payload)
    if workcenter is not None:
        return f"{objective_name}.by_workcenter.{_scope_key_part(workcenter)}"

    product = _product_scope_value(payload)
    if product is not None:
        return f"{objective_name}.by_product.{_scope_key_part(product)}"

    property_scope = _product_property_scope_value(payload)
    if property_scope is not None:
        field, value = property_scope
        return (
            f"{objective_name}.by_property."
            f"{_scope_key_part(field)}.{_scope_key_part(value)}"
        )

    return objective_name


def _scope_key_part(value: Any) -> str:
    text = str(value).strip()
    if not text:
        return "_"
    return "".join(
        char if (char.isalnum() or char in {"_", "-"}) else "_"
        for char in text
    )


def _workcenter_scope_value(payload: dict[str, Any]) -> str | None:
    for key in (
            "workcenter",
            "workcenter_id",
            "workcenter_code",
            "target_workcenter",
    ):
        if key in payload and payload[key] not in (None, ""):
            return str(payload[key])

    for scope_key in ("target_scope", "scope"):
        scope = payload.get(scope_key)
        if isinstance(scope, dict):
            for key in (
                    "workcenter",
                    "workcenter_id",
                    "workcenter_code",
                    "target_workcenter",
            ):
                if key in scope and scope[key] not in (None, ""):
                    return str(scope[key])

            scope_type = str(
                scope.get("type", scope.get("kind", ""))
            ).lower()
            if scope_type in {"workcenter", "by_workcenter"}:
                for key in ("id", "code", "value", "name"):
                    if key in scope and scope[key] not in (None, ""):
                        return str(scope[key])

        elif isinstance(scope, str) and scope.lower() in {
            "workcenter",
            "by_workcenter",
        }:
            for key in ("scope_value", "scope_id", "scope_code"):
                if key in payload and payload[key] not in (None, ""):
                    return str(payload[key])

    return None


def _product_scope_value(payload: dict[str, Any]) -> str | None:
    for key in (
            "product",
            "product_id",
            "product_code",
            "target_product",
    ):
        if key in payload and payload[key] not in (None, ""):
            return str(payload[key])

    for scope_key in ("target_scope", "scope"):
        scope = payload.get(scope_key)
        if isinstance(scope, dict):
            for key in (
                    "product",
                    "product_id",
                    "product_code",
                    "target_product",
            ):
                if key in scope and scope[key] not in (None, ""):
                    return str(scope[key])

            scope_type = str(
                scope.get("type", scope.get("kind", ""))
            ).lower()
            if scope_type in {"product", "by_product"}:
                for key in ("id", "code", "value", "name"):
                    if key in scope and scope[key] not in (None, ""):
                        return str(scope[key])

        elif isinstance(scope, str) and scope.lower() in {
            "product",
            "by_product",
        }:
            for key in ("scope_value", "scope_id", "scope_code"):
                if key in payload and payload[key] not in (None, ""):
                    return str(payload[key])

    return None


def _product_property_scope_value(
        payload: dict[str, Any]
) -> tuple[str, str] | None:
    for key in (
            "product_property",
            "property",
            "property_name",
            "target_property",
    ):
        if key in payload and payload[key] not in (None, ""):
            value = (
                payload.get("property_value")
                or payload.get("value")
                or payload.get("target_value")
            )
            if value not in (None, ""):
                return str(payload[key]), str(value)

    for scope_key in ("target_scope", "scope"):
        scope = payload.get(scope_key)
        if not isinstance(scope, dict):
            continue

        scope_type = str(
            scope.get("type", scope.get("kind", ""))
        ).lower()
        if scope_type not in {
                "property",
                "product_property",
                "by_property",
        }:
            continue

        field = (
            scope.get("product_property")
            or scope.get("property")
            or scope.get("property_name")
            or scope.get("field")
            or scope.get("name")
        )
        value = (
            scope.get("property_value")
            or scope.get("value")
            or scope.get("target_value")
        )
        if field not in (None, "") and value not in (None, ""):
            return str(field), str(value)

    return None


def _coerce_objective_adjustment_payload(
        payload: Any,
        *,
        source: str,
        boundary: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    if payload is None:
        return []

    if isinstance(payload, dict):
        terms = []
        for name, value in payload.items():
            if isinstance(value, dict):
                item = dict(value)
                item.setdefault("name", str(name))
                objective_name = _scoped_objective_name(
                    str(item.get("name")),
                    item,
                )
                terms.append(
                    _objective_adjustment_term(
                        objective_name,
                        item.get("weight", item.get("objective_weight", 1.0)),
                        source=source,
                        sense=item.get("sense", item.get("objective_sense")),
                        boundary=boundary,
                        metadata={
                            key: value for key, value in item.items()
                            if key not in {
                                "id",
                                "name",
                                "weight",
                                "objective_weight",
                                "sense",
                                "objective_sense",
                            }
                        },
                    )
                )
            else:
                terms.append(
                    _objective_adjustment_term(
                        str(name),
                        value,
                        source=source,
                        boundary=boundary,
                    )
                )
        return terms

    if isinstance(payload, (list, tuple)):
        terms = []
        for index, item in enumerate(payload):
            if isinstance(item, dict):
                name = item.get(
                    "name"
                ) or item.get(
                    "objective"
                ) or item.get(
                    "target"
                )
                if not name:
                    raise ValueError(
                        "objective adjustment item requires name/objective/target"
                    )
                objective_name = _scoped_objective_name(str(name), item)
                terms.append(
                    _objective_adjustment_term(
                        objective_name,
                        item.get("weight", item.get("objective_weight", 1.0)),
                        source=f"{source}[{index}]",
                        sense=item.get("sense", item.get("objective_sense")),
                        boundary=boundary,
                        metadata={
                            key: value for key, value in item.items()
                            if key not in {
                                "id",
                                "name",
                                "objective",
                                "target",
                                "weight",
                                "objective_weight",
                                "sense",
                                "objective_sense",
                            }
                        },
                    )
                )
            else:
                raise ValueError(
                    "objective adjustment list items must be dictionaries"
                )
        return terms

    raise ValueError(
        "marginal_control objective_adjustments must be a dictionary or list"
    )


def _objective_adjustment_term(
        name: str,
        weight: Any,
        *,
        source: str,
        sense: Any = None,
        boundary: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not str(name).strip():
        raise ValueError("objective adjustment name must not be empty")

    raw_weight = float(weight)
    term_sense = str(sense or ("max" if raw_weight < 0 else "min"))
    term = {
        "id": f"{source}:{name}",
        "name": str(name),
        "weight": abs(raw_weight),
        "sense": term_sense,
        "created_by": "marginal_control",
        "source": "CONSTRUCTED",
        "metadata": {
            "sense": term_sense,
            "source": source,
            "bridge": "marginal_control -> objective_system",
            **dict(metadata or {}),
        },
        "elements": [
            {
                "id": f"{name}_marginal_adjustment",
                "type": str(name),
                "impact": 1.0,
                "metadata": {
                    "source": source,
                },
            }
        ],
    }
    if boundary is not None:
        term["metadata"]["boundary"] = boundary
        term["elements"][0]["metadata"]["boundary"] = boundary

    return term
