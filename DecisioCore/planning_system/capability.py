# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Standard-action capability for the MPS-centered planning system."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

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

from .models import PlanBias
from .bridges import bridge_payload_from_report
from .release import build_release_outputs_from_context
from .reports import (
    build_linkage_report_from_planning_report,
    linkage_report_to_dict,
)
from .router import PlanningSystemRouter


DEFAULT_PLANNING_SYSTEM_KEY = "planning_system"


def register_planning_system_capabilities(
    cap_reg: CapabilityRegistry,
    *,
    priority: int = 70,
    version: str = "v1.0",
) -> None:
    """Register planning-system impact analysis.

    The handler is intentionally registered on ``IMPACT_ANALYSIS`` with a
    conservative default priority, so it does not override the existing
    marginal-control impact handler when both are registered.  It does not
    compete with production solving; it runs after
    ``SOLUTION_EVALUATION`` and converts MPS analysis into plan-linkage
    signals.
    """

    cap_reg.register_handler(
        StandardActionType.IMPACT_ANALYSIS,
        planning_system_impact_analysis,
        priority=priority,
        version=version,
        singleton=True,
        tags={"layer": "planning_system", "source": "DecisioCore"},
    )


register_planning_system_capability = register_planning_system_capabilities


def planning_system_impact_analysis(
    ctx: DecisionContext,
    params: dict[str, Any] | None = None,
) -> ActionResult:
    """Build plan-linkage report from MPS analysis in ``DecisionContext``."""

    config = _resolve_config(ctx, params)
    try:
        planning_report = _resolve_planning_report(ctx, config)
        metadata = dict(config.get("metadata", {}) or {})
        metadata.setdefault("request_id", ctx.request_id)
        metadata.setdefault("source", "ctx.derived.production_analysis.planning")
        report = build_linkage_report_from_planning_report(
            planning_report,
            report_id=str(
                config.get(
                    "report_id",
                    "planning_system.linkage_report",
                )
            ),
            metadata=metadata,
        )

        extra_biases = [
            PlanBias.from_config(item)
            for item in config.get("extra_biases", ()) or ()
        ]
        if extra_biases:
            report = PlanningSystemRouter().build_report(
                report.feedback,
                biases=extra_biases,
                report_id=report.id,
                metadata={
                    **report.metadata,
                    "extra_bias_count": len(extra_biases),
                },
            )

        payload = linkage_report_to_dict(report)
        bridge_payload = bridge_payload_from_report(report)
        release_package, scheduling_input_view, scheduling_recipe_binding = _release_outputs(
            ctx,
            config,
        )
        ctx.derived[DEFAULT_PLANNING_SYSTEM_KEY] = {
            "schema": "DecisioCore.planning_system.v1",
            "planning_report_source": metadata["source"],
            "feedback": (
                report.feedback.to_dict() if report.feedback else None
            ),
            "plan_biases": [
                bias.to_dict() for bias in report.incoming_biases
            ],
            "plan_signals": [
                signal.to_dict() for signal in report.generated_signals
            ],
            "linkage_report": payload,
            "impact": payload["impact"],
            "bridge_payload": bridge_payload,
            "release_package": release_package,
            "scheduling_input_view": scheduling_input_view,
            "scheduling_recipe_binding": scheduling_recipe_binding,
        }
        ctx.derived["planning_linkage_report"] = payload
        ctx.derived["plan_biases"] = ctx.derived[
            DEFAULT_PLANNING_SYSTEM_KEY
        ]["plan_biases"]
        ctx.derived["plan_signals"] = ctx.derived[
            DEFAULT_PLANNING_SYSTEM_KEY
        ]["plan_signals"]
        ctx.derived["planning_objective_adjustments"] = bridge_payload[
            "objective_adjustments"
        ]
        ctx.derived["planning_marginal_control"] = bridge_payload[
            "marginal_control"
        ]
        ctx.derived["planning_release_package"] = release_package
        ctx.derived["scheduling_input_view"] = scheduling_input_view
        ctx.derived["scheduling_recipe_binding"] = scheduling_recipe_binding
        consumption = _consume_bridge_payloads(ctx, config)
        ctx.derived[DEFAULT_PLANNING_SYSTEM_KEY][
            "consumption"
        ] = consumption
        ctx.derived["planning_system_consumption"] = consumption
        ctx.metadata.setdefault(DEFAULT_PLANNING_SYSTEM_KEY, {}).update({
            "schema": "DecisioCore.planning_system.metadata.v1",
            "last_action": "impact_analysis",
            "bias_count": len(report.incoming_biases),
            "signal_count": len(report.generated_signals),
            "objective_adjustment_count": bridge_payload[
                "objective_adjustment_count"
            ],
            "boundary_count": bridge_payload["boundary_count"],
            "release_package_status": release_package.get(
                "validation",
                {},
            ).get("status", release_package.get("status")),
            "release_task_count": release_package.get("task_count", 0),
            "scheduling_binding_status": scheduling_recipe_binding.get("status"),
            "scheduling_binding_recipe": scheduling_recipe_binding.get("recipe_name"),
            "consumption_status": consumption.get("status"),
            "objective_consumption_status": consumption.get(
                "objective_system",
                {},
            ).get("status"),
            "marginal_consumption_status": consumption.get(
                "marginal_control",
                {},
            ).get("status"),
            "affected_nodes": [
                node.value for node in report.affected_nodes
            ],
        })
    except Exception as exc:
        return ActionResult.failed(ctx, str(exc))

    return ActionResult.ok(ctx, output=payload)


def _consume_bridge_payloads(
    ctx: DecisionContext,
    config: Mapping[str, Any],
) -> dict[str, Any]:
    """Consume planning bridge payloads through canonical downstream layers.

    planning_system remains an application layer: it does not edit objectives
    or boundary controls by itself. This helper closes the loop by invoking the
    existing objective_system and marginal_control action handlers, then writes
    a JSON-safe audit summary back to planning_system.
    """

    if config.get("consume_bridge_payloads", True) is False:
        return {
            "schema": "DecisioCore.planning_system.consumption.v1",
            "status": "disabled",
            "reason": "ctx.inputs.planning_system.consume_bridge_payloads is false",
        }

    summary: dict[str, Any] = {
        "schema": "DecisioCore.planning_system.consumption.v1",
        "status": "ok",
        "policy": {
            "planning_system_role": "application_layer_orchestrator",
            "objective_entry": "objective_system",
            "boundary_entry": "marginal_control",
            "duplicate_objective_guard": True,
        },
        "marginal_control": {"status": "skipped", "reason": "no boundary payload"},
        "objective_system": {
            "status": "skipped",
            "reason": "no objective adjustment payload",
        },
        "warnings": [],
        "errors": [],
    }

    if config.get("consume_marginal_control", True) is not False:
        marginal_payload = ctx.derived.get("planning_marginal_control")
        if isinstance(marginal_payload, dict) and marginal_payload.get("boundary"):
            marginal_result = _run_marginal_control_consumption(
                ctx,
                dict(config.get("marginal_control_params", {}) or {}),
            )
            summary["marginal_control"] = _summarize_marginal_result(
                marginal_result,
                ctx,
            )
    else:
        summary["marginal_control"] = {
            "status": "disabled",
            "reason": "consume_marginal_control is false",
        }

    if config.get("consume_objective_system", True) is not False:
        objective_adjustments = ctx.derived.get("planning_objective_adjustments")
        if objective_adjustments:
            objective_result = _run_objective_system_consumption(
                ctx,
                dict(config.get("objective_system_params", {}) or {}),
            )
            summary["objective_system"] = _summarize_objective_result(
                objective_result,
                ctx,
            )
    else:
        summary["objective_system"] = {
            "status": "disabled",
            "reason": "consume_objective_system is false",
        }

    for item in (summary["marginal_control"], summary["objective_system"]):
        if item.get("status") == "failed":
            summary["errors"].append(item.get("error") or "consumer failed")
        elif item.get("status") not in {"ok", "skipped", "disabled"}:
            summary["warnings"].append(
                item.get("reason") or f"unexpected consumer status: {item.get('status')}"
            )

    if summary["errors"]:
        summary["status"] = "error"
    elif summary["warnings"]:
        summary["status"] = "warning"

    return summary


def _run_marginal_control_consumption(
    ctx: DecisionContext,
    params: dict[str, Any],
) -> ActionResult:
    try:
        from marginal_control.capability import marginal_control_impact_analysis
    except ModuleNotFoundError:  # pragma: no cover - package import mode
        from ..marginal_control.capability import marginal_control_impact_analysis

    return marginal_control_impact_analysis(ctx, params)


def _run_objective_system_consumption(
    ctx: DecisionContext,
    params: dict[str, Any],
) -> ActionResult:
    try:
        from objective_system.capability import objective_system_construction
    except ModuleNotFoundError:  # pragma: no cover - package import mode
        from ..objective_system.capability import objective_system_construction

    return objective_system_construction(ctx, params)


def _summarize_marginal_result(
    result: ActionResult,
    ctx: DecisionContext,
) -> dict[str, Any]:
    payload = ctx.derived.get("marginal_control")
    payload = payload if isinstance(payload, dict) else {}
    balance = payload.get("balance") if isinstance(payload.get("balance"), dict) else {}
    boundary = payload.get("boundary") if isinstance(payload.get("boundary"), dict) else {}
    return {
        "status": result.status.value,
        "error": result.error,
        "boundary_count": len(boundary),
        "balance_status": balance.get("status"),
        "bottleneck_count": len(payload.get("bottlenecks", []) or []),
        "objective_adjustment_count": len(
            payload.get("objective_adjustments", []) or []
        ),
        "source": "ctx.derived.planning_marginal_control",
    }


def _summarize_objective_result(
    result: ActionResult,
    ctx: DecisionContext,
) -> dict[str, Any]:
    metadata = ctx.metadata.get("objective_system")
    metadata = metadata if isinstance(metadata, dict) else {}
    return {
        "status": result.status.value,
        "error": result.error,
        "factor_count": metadata.get("factor_count", 0),
        "enabled_factor_count": metadata.get("enabled_factor_count", 0),
        "marginal_adjustment_count": metadata.get(
            "marginal_adjustment_count",
            0,
        ),
        "weights": dict(metadata.get("weights", {}) or {}),
        "source_keys": list(metadata.get("source_keys", []) or []),
        "source": "ctx.derived.planning_objective_adjustments",
    }


def _release_outputs(
    ctx: DecisionContext,
    config: Mapping[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    if config.get("build_release_package", True) is False:
        disabled = {
            "schema": "DecisioCore.planning_system.release_package.v1",
            "status": "disabled",
            "reason": "ctx.inputs.planning_system.build_release_package is false",
            "policy": {"database_write": False},
        }
        scheduling_view = {
            "schema": "DecisioCore.planning_system.scheduling_input_view.v1",
            "status": "disabled",
            "reason": disabled["reason"],
            "policy": {"database_write": False},
        }
        binding = {
            "schema": "DecisioCore.planning_system.scheduling_recipe_binding.v1",
            "status": "disabled",
            "reason": disabled["reason"],
        }
        return disabled, scheduling_view, binding
    return build_release_outputs_from_context(ctx, config)


def _resolve_config(
    ctx: DecisionContext,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    config: dict[str, Any] = {}
    for container in (ctx.inputs, ctx.metadata):
        value = container.get(DEFAULT_PLANNING_SYSTEM_KEY)
        if isinstance(value, dict):
            config.update(value)
    if params:
        config.update(params)
    return config


def _resolve_planning_report(
    ctx: DecisionContext,
    config: Mapping[str, Any],
) -> Mapping[str, Any]:
    explicit = config.get("planning_report")
    if isinstance(explicit, Mapping):
        return explicit

    report_path = config.get("planning_report_path")
    if report_path:
        return json.loads(Path(report_path).read_text(encoding="utf-8"))

    production_analysis = ctx.derived.get("production_analysis")
    if isinstance(production_analysis, Mapping):
        planning = production_analysis.get("planning")
        if isinstance(planning, Mapping):
            return planning

    for key in ("planning_report", "planning_system_planning_report"):
        value = ctx.derived.get(key)
        if isinstance(value, Mapping):
            return value

    raise ValueError(
        "planning_system requires a planning report in "
        "ctx.derived.production_analysis.planning, "
        "ctx.derived.planning_report, or "
        "ctx.inputs.planning_system.planning_report"
    )
