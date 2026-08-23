from __future__ import annotations

import json
from typing import Any

try:  # Support both `cd DecisioCore` imports and package imports from repo root.
    from core.context import DecisionContext
    from core.result import ActionResult
except ModuleNotFoundError:  # pragma: no cover - depends on caller import root
    try:
        from ..core.context import DecisionContext
        from ..core.result import ActionResult
    except ImportError:
        from DecisioCore.core.context import DecisionContext
        from DecisioCore.core.result import ActionResult

from .system import ObjectiveSystem


DEFAULT_OBJECTIVE_KEY = "objective_system"
LEGACY_OBJECTIVE_V2_KEY = "objective_system_v2"


def objective_system_construction(
        ctx: DecisionContext,
        params: dict[str, Any] | None = None
) -> ActionResult:
    """Canonical objective-system action handler."""

    try:
        config = _resolve_config(ctx, params)
        system = ObjectiveSystem.from_config(config)
        solver_api = ctx.derived.get("solver_api")
        payload = system.prepare_solver_payload(
            solver_api=solver_api,
            solver_config=config.get("solver_config", {}),
        )
        raw_weights = system.compile_weights()
        weights = system.compile_governed_weights()
        contract = system.to_objective_contract(payload)
        material_bridge = _material_bridge_from_context(ctx, config)

        if material_bridge:
            contract["material_bridge"] = material_bridge

        ctx.objective = contract
        ctx.derived["objective_system"] = system
        ctx.derived["objective_solver_payload"] = payload.to_dict()
        ctx.derived["objective_weights"] = weights
        ctx.derived["objective_raw_weights"] = raw_weights
        ctx.derived["factor_objective_system"] = system  # compatibility
        ctx.metadata[DEFAULT_OBJECTIVE_KEY] = {
            "schema": system.schema,
            "source_keys": config.get("_source_keys", []),
            "direction": system.direction.value,
            "factor_count": len(system.manager.query_all()),
            "enabled_factor_count": len(system.manager.query_enabled()),
            "weights": weights,
            "raw_weights": raw_weights,
            "governance_enabled": system.enable_governance,
            "marginal_adjustment_count": len(
                config.get("marginal_adjustments", []) or []
            ),
            "marginal_adjustment_signature": _adjustment_signature(
                config.get("marginal_adjustments", []) or []
            ),
            "marginal_adjustments": list(
                config.get("marginal_adjustments", []) or []
            ),
            "template": contract.get("template"),
            "operator_strategy": system.strategy,
            "audit_log_count": system.manager.snapshot().get("audit_log_count", 0),
        }
        ctx.metadata[LEGACY_OBJECTIVE_V2_KEY] = {
            "snapshot": system.snapshot(),
            "payload_metadata": dict(payload.metadata),
            "audit_log_tail": system.manager.audit_log(limit=5),
        }

        engine_key = config.get("target_engine_key")
        if engine_key:
            engine = ctx.derived.get(str(engine_key))
            if engine is None:
                return ActionResult.failed(
                    ctx,
                    f"target engine not found: {engine_key}"
                )

            engine.create_objective(weights)
    except Exception as exc:
        return ActionResult.failed(ctx, str(exc))

    return ActionResult.ok(
        ctx,
        output={
            "schema": system.schema,
            "strategy": system.strategy,
            "weights": weights
        }
    )


def _material_bridge_from_context(
        ctx: DecisionContext,
        config: dict[str, Any],
) -> dict[str, Any]:
    engine_key = config.get("target_engine_key")
    engine = ctx.derived.get(str(engine_key)) if engine_key else None
    if engine is None:
        engine = ctx.derived.get("production_engine")

    if engine is None or not hasattr(engine, "objective_material_status"):
        return {}

    return {
        "engine": getattr(engine, "ENGINE_NAME", engine.__class__.__name__),
        "status": engine.objective_material_status(),
    }


def _objective_from_production_config(
        production: dict[str, Any]
) -> tuple[Any | None, str]:
    if "objective" in production:
        return production["objective"], "ctx.inputs.production.objective"

    engine = str(
        production.get("engine_type", "")
    ).lower().replace("-", "_")
    if engine in {
            "circular_sequence",
            "scheduling",
            "production_scheduling",
            "circular"
    }:
        keys = ("scheduling", "circular_sequence")
    elif engine in {
            "workshop",
            "planning",
            "production_planning",
            "workshop_planning"
    }:
        keys = ("planning", "workshop", "production_planning")
    else:
        keys = (
            "planning",
            "workshop",
            "production_planning",
            "scheduling",
            "circular_sequence"
        )

    for key in keys:
        section = production.get(key)
        if isinstance(section, dict) and "objective" in section:
            return section["objective"], f"ctx.inputs.production.{key}.objective"

    return None, ""


def _legacy_objective_to_config(objective: Any) -> dict[str, Any]:
    if isinstance(objective, dict):
        terms = []
        for name, value in objective.items():
            if isinstance(value, dict):
                item = dict(value)
                item.setdefault("name", str(name))
                raw_weight = float(item.get("weight", 1.0))
            else:
                item = {"name": str(name), "weight": abs(float(value))}
                raw_weight = float(value)

            if raw_weight < 0:
                item["weight"] = abs(raw_weight)
                item.setdefault("sense", "max")
            else:
                item.setdefault("sense", "min")
            terms.append(item)

        return {"terms": terms}

    return {"objective": objective}



def _resolve_config(
        ctx: DecisionContext,
        params: dict[str, Any] | None = None
) -> dict[str, Any]:
    config: dict[str, Any] = {}
    source_keys: list[str] = []

    for container_name, container in (
            ("inputs", ctx.inputs),
            ("metadata", ctx.metadata)
    ):
        value = container.get(DEFAULT_OBJECTIVE_KEY)
        if isinstance(value, dict):
            config.update(value)
            source_keys.append(f"ctx.{container_name}.{DEFAULT_OBJECTIVE_KEY}")

    legacy_v2 = ctx.inputs.get(LEGACY_OBJECTIVE_V2_KEY)
    if isinstance(legacy_v2, dict):
        config.update(legacy_v2)
        source_keys.append(f"ctx.inputs.{LEGACY_OBJECTIVE_V2_KEY}")

    production = ctx.inputs.get("production")
    if isinstance(production, dict) and not config:
        objective, source_key = _objective_from_production_config(production)
        if objective is not None:
            config.update(_legacy_objective_to_config(objective))
            source_keys.append(source_key)

    if params:
        config.update(params)
        source_keys.append("params")

    marginal_adjustments = _marginal_adjustments_from_context(ctx)
    if marginal_adjustments:
        existing = config.get("marginal_adjustments", [])
        if isinstance(existing, dict):
            existing = [
                {
                    "name": str(name),
                    "weight": value,
                }
                for name, value in existing.items()
            ]
        elif existing is None:
            existing = []
        elif not isinstance(existing, list):
            existing = list(existing)

        config["marginal_adjustments"] = [
            *existing,
            *marginal_adjustments,
        ]
        source_keys.extend(_objective_adjustment_source_keys(ctx))

    config["_source_keys"] = source_keys

    return config


def _objective_adjustment_source_keys(ctx: DecisionContext) -> list[str]:
    """Return evidence keys for objective adjustments found in context."""

    keys: list[str] = []
    if ctx.derived.get("marginal_objective_adjustments"):
        keys.append("ctx.derived.marginal_objective_adjustments")
    if ctx.derived.get("planning_objective_adjustments"):
        keys.append("ctx.derived.planning_objective_adjustments")
    marginal_meta = ctx.metadata.get("marginal_control")
    if (
        isinstance(marginal_meta, dict)
        and marginal_meta.get("objective_adjustment_terms")
    ):
        keys.append("ctx.metadata.marginal_control.objective_adjustment_terms")
    planning = ctx.derived.get("planning_system")
    if isinstance(planning, dict):
        bridge_payload = planning.get("bridge_payload")
        if (
            isinstance(bridge_payload, dict)
            and bridge_payload.get("objective_adjustments")
        ):
            keys.append(
                "ctx.derived.planning_system.bridge_payload.objective_adjustments"
            )
    return keys or ["ctx.derived.objective_adjustments"]


def _marginal_adjustments_from_context(
        ctx: DecisionContext,
) -> list[dict[str, Any]]:
    adjustments: list[dict[str, Any]] = []

    for candidate in (
        ctx.derived.get("marginal_objective_adjustments"),
        ctx.derived.get("planning_objective_adjustments"),
        (
            ctx.metadata.get("marginal_control", {})
            if isinstance(ctx.metadata.get("marginal_control"), dict)
            else {}
        ).get("objective_adjustment_terms"),
        (
            ctx.derived.get("planning_system", {})
            if isinstance(ctx.derived.get("planning_system"), dict)
            else {}
        ).get("bridge_payload", {}).get("objective_adjustments")
        if isinstance(
            (
                ctx.derived.get("planning_system", {})
                if isinstance(ctx.derived.get("planning_system"), dict)
                else {}
            ).get("bridge_payload"),
            dict,
        )
        else None,
    ):
        adjustments.extend(_coerce_adjustment_list(candidate))

    if not adjustments:
        return []

    return _deduplicate_adjustments(adjustments)


def _deduplicate_adjustments(
        adjustments: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Remove duplicate context-derived objective adjustments.

    planning_system stores the same bridge payload both as a direct context key
    and inside its own JSON report for auditability. Objective construction must
    consume that semantic target once, otherwise weights are double-counted.
    """

    deduplicated: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in adjustments:
        key = str(item.get("id") or "").strip()
        if not key:
            key = json.dumps(
                item,
                ensure_ascii=False,
                sort_keys=True,
                default=str,
            )
        if key in seen:
            continue
        seen.add(key)
        deduplicated.append(item)

    return deduplicated


def _coerce_adjustment_list(adjustments: Any) -> list[dict[str, Any]]:
    if not adjustments:
        return []

    if isinstance(adjustments, dict):
        return [
            {
                "name": str(name),
                "weight": value,
            }
            for name, value in adjustments.items()
        ]

    if isinstance(adjustments, (list, tuple)):
        return [
            dict(item) for item in adjustments
            if isinstance(item, dict)
        ]

    raise ValueError(
        "objective adjustments must be a list or dict"
    )


def _adjustment_signature(adjustments: Any) -> str:
    return json.dumps(
        adjustments or [],
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
