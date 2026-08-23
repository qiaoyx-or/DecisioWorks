# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Production capability facade that dispatches standard actions to planning or scheduling modules."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.context import DecisionContext
from core.result import (
    ActionResult,
    ActionStatus
)
from core.types import StandardActionType
from registry.capability import CapabilityRegistry

from capabilities.production_config import (
    DEFAULT_ENGINE_KEY,
    DEFAULT_RESULT_KEY,
    business_data,
    engine_type,
    is_csp,
    objective_weights,
    production_engine_key,
    production_result_key,
    resolve_production_config,
    section,
    solver_config,
)
from capabilities.production_planning import (
    build_workshop_constraints,
    ensure_workshop_engine,
    evaluate_workshop_solution,
)
from capabilities.production_scheduling import (
    build_circular_sequence_constraints,
    ensure_circular_sequence_engine,
    evaluate_circular_sequence_solution,
)
from objective_system.capability import objective_system_construction


def _format_production_error(exc: Exception) -> str:
    """Return stable user-facing errors for solver/backend exceptions."""

    message = str(exc)
    if "StatusNotOk" in message and "canonical_code" in message:
        return (
            "solver backend returned a non-ok status that cannot be decoded "
            "by the current OR-Tools Python wrapper; verify dataset "
            "feasibility, solver time limit, and OR-Tools compatibility"
        )
    return message


def register_production_capabilities(
    cap_reg: CapabilityRegistry,
    *,
    priority: int = 100,
    version: str = "v1.0",
) -> None:
    """Register production planning/scheduling capabilities as standard actions."""

    for action_type, handler in [
        (StandardActionType.CONSTRAINT_PARSING, production_constraint_parsing),
        (StandardActionType.OBJECTIVE_CONSTRUCTION, production_objective_construction),
        (StandardActionType.SOLUTION_GENERATION, production_solution_generation),
        (StandardActionType.SOLUTION_SELECTION, production_solution_selection),
        (StandardActionType.SOLUTION_EVALUATION, production_solution_evaluation),
        (StandardActionType.EXECUTION_DISPATCH, production_execution_dispatch),
    ]:
        cap_reg.register_handler(
            action_type,
            handler,
            priority=priority,
            version=version,
            singleton=True,
            tags={"layer": "production", "source": "DecisioCore.engine_adapters"},
        )


def production_constraint_parsing(
        ctx: DecisionContext,
        params: dict[str, Any] | None = None
) -> ActionResult:
    config = resolve_production_config(ctx, params)

    try:
        engine = _ensure_engine(ctx, config)
        current_engine_type = engine_type(config)
        constraints = section(config, "constraints")

        if current_engine_type == "workshop":
            build_workshop_constraints(engine, config, constraints)
        elif current_engine_type == "circular_sequence":
            build_circular_sequence_constraints(engine, ctx, config)
        else:
            return ActionResult.failed(
                ctx,
                f"Unsupported production engine_type: {current_engine_type}"
            )

        boundary_payload = ctx.constraints.get(
            "marginal_control", {}
        ).get("boundaries")

        if boundary_payload is not None and hasattr(
                engine, "apply_boundary_constraints"
        ):
            boundary_bridge = engine.apply_boundary_constraints(
                boundary_payload
            )
            boundary_status = "accepted"

            if hasattr(engine, "require_capability"):
                boundary_status = engine.require_capability(
                    "boundary_constraints"
                ).get("status", boundary_status)
            ctx.metadata.setdefault(
                "production", {}
            )["boundary_constraints"] = boundary_status
            if boundary_bridge:
                ctx.metadata.setdefault(
                    "production", {}
                )["boundary_bridge"] = boundary_bridge
        elif boundary_payload is not None:
            ctx.metadata.setdefault(
                "production", {}
            )["boundary_constraints"] = "unsupported"

        shared_resource_bridge = getattr(
            engine, "_shared_resource_bridge", None
        )
        if shared_resource_bridge is not None:
            ctx.metadata.setdefault(
                "production", {}
            )["shared_resource_bridge"] = shared_resource_bridge

        window_bounds_bridge = getattr(
            engine, "_window_quantity_bounds_bridge", None
        )
        if window_bounds_bridge is not None:
            ctx.metadata.setdefault(
                "production", {}
            )["window_quantity_bounds_bridge"] = window_bounds_bridge

        finetune_bridge = getattr(engine, "_finetune_bridge", None)
        if finetune_bridge is not None:
            ctx.metadata.setdefault("production", {})[
                "finetune"
            ] = finetune_bridge
    except Exception as exc:
        return ActionResult.failed(ctx, _format_production_error(exc))

    ctx.constraints.setdefault(
        "production", {}
    )["engine_type"] = current_engine_type
    ctx.constraints["production"]["config"] = constraints

    return ActionResult.ok(
        ctx,
        output={"engine_type": current_engine_type, "constraints": constraints}
    )


def production_objective_construction(
        ctx: DecisionContext,
        params: dict[str, Any] | None = None
) -> ActionResult:
    config = resolve_production_config(ctx, params)

    try:
        engine = _ensure_engine(ctx, config)
        if is_csp(config):
            ctx.objective = {"CSP": True, "weights": {}}
            return ActionResult.ok(ctx, output={"CSP": True})

        weights = _ensure_objective_system_weights(ctx, config)

        if hasattr(engine, "update_objective_weights"):
            engine.update_objective_weights(weights)
        else:
            engine.create_objective(weights)

        source = "objective_system" if "objective_weights" in ctx.derived else "production.objective"
        bridge = getattr(engine, "_objective_bridge", {})
        ctx.objective = {
            "CSP": False,
            "weights": weights,
            "source": source,
            "bridge": bridge,
        }
        production_meta = ctx.metadata.setdefault("production", {})
        production_meta["objective_bridge"] = bridge
        if hasattr(engine, "objective_material_status"):
            production_meta[
                "objective_material_status"
            ] = engine.objective_material_status()

    except Exception as exc:
        return ActionResult.failed(ctx, _format_production_error(exc))

    return ActionResult.ok(ctx, output={"objective": ctx.objective})


def production_solution_generation(
        ctx: DecisionContext,
        params: dict[str, Any] | None = None
) -> ActionResult:
    config = resolve_production_config(ctx, params)

    try:
        engine = _ensure_engine(ctx, config)
        solver_conf = solver_config(config)
        iterations = int(config.get("iterations", 0))
        result_key = production_result_key(config)
        result = ctx.derived.get(result_key)

        weights = {}
        if not is_csp(config):
            weights = _ensure_objective_system_weights(ctx, config)
            initial_weights = dict(weights)
            initial_overrides = dict(
                config.get("initial_objective_overrides", {}) or {}
            )
            initial_weights.update(initial_overrides)

            if initial_overrides:
                ctx.metadata.setdefault("production", {})[
                    "initial_objective_overrides"
                ] = {
                    "source": "production.initial_objective_overrides",
                    "governed_by_objective_system": False,
                    "reason": "solve-start strategy before iterative objective restoration",
                    "values": initial_overrides,
                }

            if initial_weights:
                if hasattr(engine, "update_objective_weights"):
                    engine.update_objective_weights(initial_weights)
                else:
                    engine.create_objective(initial_weights)

        solution = engine.run(
            history=result,
            config=solver_conf
        )

        if not is_csp(config):
            for _ in range(iterations):
                if hasattr(engine, "update_objective_weights"):
                    engine.update_objective_weights(weights)
                else:
                    engine.create_objective(weights)

                # 热启动流程演示：此处可以做协同判定、结果分析、瓶颈干预的过程
                # 如果结果不符合预期，启动相关处理流程
                # 再次启动优化解算
                solution = engine.run(
                    history=solution,
                    config=solver_conf
                )

        solver = getattr(engine, "solver", None)
        if (
                solver is not None
                and hasattr(solver, "check")
                and not solver.check(solution, False)
        ):
            return ActionResult.failed(
                ctx,
                "no feasible production solution available"
            )

        if not is_csp(config):
            material_values = _objective_material_values(
                engine, solution, weights
            )
            if material_values:
                ctx.metadata.setdefault(
                    "production", {}
                )["objective_material_values"] = material_values

        if hasattr(engine, "restore_result"):
            try:
                result = engine.restore_result(
                    filter_zero_values=bool(
                        config.get("filter_zero_values", True)
                    )
                )
            except Exception as exc:
                return ActionResult.failed(
                    ctx,
                    f"no feasible production solution available: {exc}"
                )
        else:
            result = solution

        if result is None:
            return ActionResult.failed(
                ctx,
                "no feasible production solution available"
            )

        ctx.derived[result_key] = result
        ctx.derived[DEFAULT_RESULT_KEY] = result
        ctx.solutions.append({
            "type": engine_type(config),
            "result": result,
            "solver": solver_conf,
            "iterations": iterations,
        })
    except Exception as exc:
        return ActionResult.failed(ctx, _format_production_error(exc))

    return ActionResult.ok(
        ctx,
        output={"result_key": result_key, "solutions": len(ctx.solutions)}
    )

def _objective_material_values(
        engine,
        solution,
        weights: dict[str, float],
) -> dict[str, dict[str, Any]]:
    """Read solved GOCK objective-material values for result auditing.

    GOCK objective materials may be scalar or arrays of solver expressions.
    Summing each material before asking the solver for its value preserves the
    exact model objective contribution for planning and scheduling audits.
    """

    solver = getattr(engine, "solver", None)
    materials = getattr(engine, "objectives", None)
    if solver is None or not isinstance(materials, dict):
        return {}

    get_value = getattr(solver, "get_value", None)
    if not callable(get_value):
        return {}

    bridge = getattr(engine, "_objective_bridge", {}) or {}
    resolved_weights = bridge.get("resolved_weights")
    material_weights = (
        dict(resolved_weights) if isinstance(resolved_weights, dict)
        else dict(weights)
    )

    values: dict[str, dict[str, Any]] = {}
    for name, material in materials.items():
        try:
            expression = material.sum() if hasattr(material, "sum") else material
            value = float(get_value(expression, solution))
        except Exception:
            continue

        weight = float(material_weights.get(name, 0.0))
        values[name] = {
            "sum": value,
            "weight": weight,
            "weighted_contribution": value * weight,
        }
    return values

def production_solution_selection(
        ctx: DecisionContext,
        _params: dict[str, Any] | None = None
) -> ActionResult:
    if not ctx.solutions:
        return ActionResult(
            ActionStatus.FAILED,
            ctx,
            error="no production solutions available"
        )

    ctx.best_solution = ctx.solutions[-1]
    return ActionResult.ok(
        ctx,
        output={"selected": ctx.best_solution.get("type")}
    )


def production_solution_evaluation(
        ctx: DecisionContext,
        params: dict[str, Any] | None = None
) -> ActionResult:
    config = resolve_production_config(ctx, params)
    result = ctx.derived.get(DEFAULT_RESULT_KEY)
    data = ctx.derived.get(
        config.get("business_data_key", "business_data")
    ) or business_data(ctx, config)

    if result is None:
        return ActionResult.skipped(
            ctx,
            "no planning result available"
        )

    try:
        current_engine_type = engine_type(config)
        if current_engine_type == "workshop":
            analysis = evaluate_workshop_solution(
                result,
                data,
                config,
                objective_material_values=ctx.metadata.get(
                    "production", {}
                ).get("objective_material_values"),
            )
        elif current_engine_type == "circular_sequence":
            analysis = evaluate_circular_sequence_solution(
                result,
                data,
                config,
                objective_material_values=ctx.metadata.get(
                    "production", {}
                ).get("objective_material_values"),
                objective_weights=ctx.derived.get("objective_weights"),
            )
        else:
            return ActionResult.failed(
                ctx,
                f"Unsupported production engine_type: {current_engine_type}"
            )
    except Exception as exc:
        return ActionResult.failed(ctx, _format_production_error(exc))

    ctx.derived["production_analysis"] = analysis
    production_meta = ctx.metadata.setdefault("production", {})
    planning = analysis.get("planning")
    if isinstance(planning, dict):
        production_meta["planning_audit"] = {
            "material_presence_complete": planning.get(
                "material_presence_complete", False
            ),
            "business_reconstruction_complete": planning.get(
                "business_reconstruction_complete", False
            ),
            "verified_materials_passed": planning.get(
                "verified_materials_passed", False
            ),
            "objective_audit_status": planning.get("objective_audit_status"),
            "objective_audit_passed": planning.get(
                "objective_audit_passed", False
            ),
            "missing_objective_materials": planning.get(
                "missing_objective_materials", []
            ),
            "unverified_objective_materials": planning.get(
                "unverified_objective_materials", []
            ),
            "gock_weighted_objective": planning.get(
                "gock_weighted_objective"
            ),
        }
    changeovers = analysis.get("changeovers")
    if isinstance(changeovers, dict):
        production_meta["changeover_audit"] = {
            "complete": changeovers.get("direction_audit_complete", False),
            "passed": changeovers.get("direction_audit_passed", False),
            "missing_objective_materials": changeovers.get(
                "missing_objective_materials", []
            ),
            "estimated_weighted_cost": changeovers.get(
                "estimated_weighted_changeover_cost"
            ),
            "gock_weighted_cost": changeovers.get(
                "gock_weighted_changeover_cost"
            ),
        }
    return ActionResult.ok(
        ctx,
        output={
            "analysis_keys": sorted(analysis.keys()),
            "planning_audit": production_meta.get("planning_audit"),
            "changeover_audit": production_meta.get("changeover_audit"),
        }
    )


DATABASE_RESULT_SUFFIXES = {".db", ".sqlite", ".sqlite3"}


def production_execution_dispatch(
        ctx: DecisionContext,
        params: dict[str, Any] | None = None
) -> ActionResult:
    config = resolve_production_config(ctx, params)
    dispatch = section(config, "dispatch")
    target = dispatch.get("result_file") or dispatch.get("target") or config.get(
        "result_target"
    )

    dispatch_meta = ctx.metadata.setdefault("dispatch", {})
    dispatch_meta["database_writeback"] = "disabled"

    if not target:
        return ActionResult.skipped(
            ctx,
            "no standalone production result file configured"
        )

    try:
        result_file = _write_standalone_production_result(
            ctx,
            config,
            target,
        )
    except Exception as exc:
        return ActionResult.failed(ctx, _format_production_error(exc))

    dispatch_meta["production_result"] = str(result_file)
    dispatch_meta["production_result_file"] = str(result_file)
    dispatch_meta["production_result_mode"] = "standalone_json_file"
    return ActionResult.ok(
        ctx,
        output={"target": str(result_file), "mode": "standalone_json_file"}
    )


def _write_standalone_production_result(
        ctx: DecisionContext,
        config: dict[str, Any],
        target: Any,
) -> Path:
    """Write selected production result to a standalone JSON file.

    The standard business databases are immutable data-model templates in
    DecisioWorks. Solving results must not be written back to data.db. When a
    caller needs persistence, it must provide an independent result file so the
    input business contract and output evidence stay physically separated.
    """

    target_path = _normalize_result_file_path(target)
    result = ctx.derived.get(DEFAULT_RESULT_KEY)
    if result is None:
        raise ValueError("no production result available for dispatch")

    payload = {
        "schema": "DecisioCore.production_result.v1",
        "engine_type": engine_type(config),
        "database_writeback": "disabled",
        "result": _json_safe(result),
        "best_solution": _json_safe(ctx.best_solution),
        "analysis": _json_safe(ctx.derived.get("production_analysis")),
        "metadata": {
            "request_id": ctx.request_id,
            "production": _json_safe(ctx.metadata.get("production", {})),
            "dispatch": {
                "database_writeback": "disabled",
                "result_mode": "standalone_json_file",
            },
        },
    }

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target_path


def _normalize_result_file_path(target: Any) -> Path:
    target_path = Path(str(target))
    suffix = target_path.suffix.lower()

    if suffix in DATABASE_RESULT_SUFFIXES:
        raise ValueError(
            "database result writeback is disabled; configure "
            "production.dispatch.result_file or production.dispatch.target "
            "as a standalone .json file"
        )

    if suffix and suffix != ".json":
        raise ValueError(
            "production result persistence only supports standalone .json "
            "files; database writeback is disabled"
        )

    if not suffix:
        target_path = target_path / "production_result.json"

    return target_path


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value

    if isinstance(value, Path):
        return str(value)

    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}

    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]

    if hasattr(value, "to_dict"):
        try:
            if hasattr(value, "columns"):
                return _json_safe(value.to_dict(orient="records"))
            return _json_safe(value.to_dict())
        except Exception:
            pass

    if hasattr(value, "tolist"):
        try:
            return _json_safe(value.tolist())
        except Exception:
            pass

    try:
        json.dumps(value)
        return value
    except TypeError:
        return str(value)


def _ensure_objective_system_weights(
        ctx: DecisionContext,
        config: dict[str, Any]
) -> dict[str, float]:
    """Compile production objective config through objective_system.

    Existing examples keep objective settings under the production scenario
    section. This helper treats that shape as a compatibility input while still
    routing target governance through the canonical objective_system module.
    """

    marginal_adjustments = _marginal_objective_adjustments(ctx)
    marginal_adjustment_signature = _marginal_adjustment_signature(
        marginal_adjustments
    )
    cached_adjustment_count = 0
    cached_adjustment_signature = ""
    if isinstance(ctx.metadata.get("objective_system"), dict):
        cached_adjustment_count = int(
            ctx.metadata["objective_system"].get(
                "marginal_adjustment_count",
                0,
            )
        )
        cached_adjustment_signature = str(
            ctx.metadata["objective_system"].get(
                "marginal_adjustment_signature",
                "",
            )
        )

    if (
        "objective_weights" in ctx.derived
        and (
            "objective_system" in ctx.derived
            or "objective_system" in ctx.metadata
        )
        and (
            not marginal_adjustments or (
                cached_adjustment_count == len(marginal_adjustments)
                and cached_adjustment_signature == marginal_adjustment_signature
            )
        )
    ):
        return dict(ctx.derived["objective_weights"] or {})

    has_explicit_objective_system = _has_explicit_objective_system_config(ctx)
    params: dict[str, Any] = {
        "engine_type": engine_type(config),
        "solver_config": solver_config(config),
    }

    if not has_explicit_objective_system:
        params["terms"] = _objective_system_terms_from_production_config(config)

    result = objective_system_construction(ctx, params)
    if result.status != ActionStatus.OK:
        raise ValueError(result.error or "objective_system construction failed")

    use_raw_compatibility = (
        not has_explicit_objective_system and not marginal_adjustments
    )
    if use_raw_compatibility:
        # Compatibility path: production.objective historically passed raw
        # GOCK material weights such as {"job_bias": -0.001, "waittime": 1.0}.
        # Keep that behavior stable when new optional objective materials are
        # exposed. When marginal adjustments exist, keep objective_system
        # governance active so marginal_control remains part of the target chain.
        ctx.derived["objective_weights"] = dict(
            ctx.derived.get("objective_raw_weights") or {}
        )

    objective_governance_enabled = bool(
        ctx.metadata.get("objective_system", {}).get("governance_enabled")
    )
    if use_raw_compatibility:
        governance_mode = "raw_compatibility"
    elif objective_governance_enabled:
        governance_mode = "objective_system_governed"
    else:
        governance_mode = "objective_system_raw"

    production_meta = ctx.metadata.setdefault("production", {})
    production_meta["objective_system_bridge"] = {
        "source": "objective_system",
        "input": "production.objective"
        if not has_explicit_objective_system
        else "ctx.objective_system",
        "weights": dict(ctx.derived.get("objective_weights") or {}),
        "marginal_adjustment_count": len(marginal_adjustments),
        "marginal_adjustment_signature": marginal_adjustment_signature,
        "governance_mode": governance_mode,
        "governance_enabled": objective_governance_enabled,
    }

    return dict(ctx.derived.get("objective_weights") or {})


def _has_explicit_objective_system_config(ctx: DecisionContext) -> bool:
    for key in ("objective_system", "objective_system_v2"):
        if isinstance(ctx.inputs.get(key), dict):
            return True

    # Metadata may contain objective_system audit output from an earlier action.
    # Treat it as explicit config only when it still carries input-like fields,
    # otherwise production.objective remains the compatibility objective source.
    for key in ("objective_system", "objective_system_v2"):
        value = ctx.metadata.get(key)
        if isinstance(value, dict) and any(
            config_key in value for config_key in (
                "terms",
                "factors",
                "decision_factors",
                "objective",
                "objectives",
                "template",
            )
        ):
            return True

    return False


def _marginal_objective_adjustments(
        ctx: DecisionContext
) -> list[dict[str, Any]]:
    adjustments = ctx.derived.get("marginal_objective_adjustments")
    if adjustments is None:
        marginal_meta = ctx.metadata.get("marginal_control")
        if isinstance(marginal_meta, dict):
            adjustments = marginal_meta.get(
                "objective_adjustment_terms"
            )

    if not adjustments:
        return []

    if isinstance(adjustments, dict):
        return [
            {"name": str(name), "weight": value}
            for name, value in adjustments.items()
        ]

    if isinstance(adjustments, (list, tuple)):
        return [
            dict(item) for item in adjustments
            if isinstance(item, dict)
        ]

    return []


def _marginal_adjustment_signature(
        adjustments: list[dict[str, Any]]
) -> str:
    return json.dumps(
        adjustments or [],
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )


def _objective_system_terms_from_production_config(
        config: dict[str, Any]
) -> list[dict[str, Any]]:
    terms: list[dict[str, Any]] = []
    for name, weight in objective_weights(config).items():
        sense = "max" if weight < 0 else "min"
        terms.append({
            "name": name,
            "weight": abs(float(weight)),
            "sense": sense,
        })

    return terms


def _ensure_engine(ctx: DecisionContext, config: dict[str, Any]):
    """Create and cache the selected production engine in the decision context."""

    cache_key = production_engine_key(config)
    if cache_key in ctx.derived:
        ctx.derived[DEFAULT_ENGINE_KEY] = ctx.derived[cache_key]

        return ctx.derived[cache_key]

    current_engine_type = engine_type(config)
    if current_engine_type == "workshop":
        engine = ensure_workshop_engine(ctx, config)
    elif current_engine_type == "circular_sequence":
        engine = ensure_circular_sequence_engine(ctx, config)
    else:
        raise ValueError(
            f"Unsupported production engine_type: {current_engine_type}"
        )

    ctx.derived[cache_key] = engine
    ctx.derived[DEFAULT_ENGINE_KEY] = engine
    production_meta = ctx.metadata.setdefault("production", {})
    production_meta["engine_type"] = current_engine_type
    if hasattr(engine, "list_capabilities"):
        production_meta["engine_capabilities"] = engine.list_capabilities()
    if hasattr(engine, "list_objective_terms"):
        production_meta["objective_terms"] = engine.list_objective_terms()
    if hasattr(engine, "objective_material_status"):
        production_meta["objective_material_status"] = engine.objective_material_status()

    return engine
