# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Bridge planning-system linkage signals to downstream governance layers.

The bridge is intentionally candidate-only:

``planning_system`` identifies business influence from MPS analysis;
``objective_system`` remains the unified objective entry;
``marginal_control`` remains the boundary/consensus/bottleneck entry.

This file only emits JSON-safe payloads that those layers may consume in a
later action or a later planning iteration. It does not mutate solver state.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping
from collections.abc import Mapping as AbcMapping

from .models import PlanBias, PlanBiasType, PlanLinkageReport, PlanSeverity


OBJECTIVE_BY_BIAS: dict[PlanBiasType, tuple[str, str, float]] = {
    PlanBiasType.DEMAND_COMMITMENT_RISK: ("demand_balance", "max", 1.0),
    PlanBiasType.DEMAND_SHORTAGE: ("demand_balance", "max", 1.0),
    PlanBiasType.CUMULATIVE_SHORTAGE: ("demand_balance", "max", 0.6),
    PlanBiasType.CAPACITY_BOTTLENECK: ("capacity_wait_time", "min", 1.0),
    PlanBiasType.CAPACITY_OVERLOAD: ("capacity_wait_time", "min", 1.0),
    PlanBiasType.LOAD_IMBALANCE: ("capacity_wait_time", "min", 0.4),
    PlanBiasType.SCHEDULE_FEEDBACK: ("changeover_capacity", "min", 0.8),
    PlanBiasType.EXECUTION_DEVIATION: ("capacity_wait_time", "min", 0.8),
    PlanBiasType.CAPACITY_DEVIATION: ("capacity_wait_time", "min", 0.8),
    PlanBiasType.EMERGENCY_TASK: ("demand_balance", "max", 1.2),
    PlanBiasType.INVENTORY_PRESSURE: ("demand_balance", "max", 0.3),
}

BOUNDARY_BIAS_TYPES = {
    PlanBiasType.DEMAND_COMMITMENT_RISK,
    PlanBiasType.DEMAND_SHORTAGE,
    PlanBiasType.CUMULATIVE_SHORTAGE,
    PlanBiasType.CAPACITY_BOTTLENECK,
    PlanBiasType.CAPACITY_OVERLOAD,
    PlanBiasType.LOAD_IMBALANCE,
    PlanBiasType.INVENTORY_PRESSURE,
    PlanBiasType.KITTING_RISK,
    PlanBiasType.MATERIAL_GAP,
    PlanBiasType.SCHEDULE_FEEDBACK,
    PlanBiasType.EXECUTION_DEVIATION,
    PlanBiasType.CAPACITY_DEVIATION,
    PlanBiasType.EMERGENCY_TASK,
}


def bridge_payload_from_report(
        report: PlanLinkageReport | Mapping[str, Any],
) -> dict[str, Any]:
    """Create objective and marginal-control candidate payloads."""

    biases = _biases_from_report(report)
    objective_adjustments = objective_adjustments_from_biases(biases)
    marginal_payload = marginal_control_payload_from_biases(
        biases,
        objective_adjustments,
    )
    return {
        "schema": "DecisioCore.planning_system.bridge.v1",
        "objective_adjustments": objective_adjustments,
        "marginal_control": marginal_payload,
        "bias_count": len(biases),
        "objective_adjustment_count": len(objective_adjustments),
        "boundary_count": len(marginal_payload.get("boundary", {})),
        "notes": [
            "planning_system only emits candidate payloads",
            "objective_system remains the unified objective entry",
            "marginal_control remains the boundary-control entry",
        ],
    }


def objective_adjustments_from_biases(
        biases: Iterable[PlanBias | Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Convert selected PlanBias objects into ObjectiveSystem term configs."""

    terms: list[dict[str, Any]] = []
    for bias in (PlanBias.from_config(item) for item in biases):
        mapping = OBJECTIVE_BY_BIAS.get(bias.bias_type)
        if mapping is None:
            continue
        name, sense, base_weight = mapping
        severity_multiplier = _severity_multiplier(bias.severity)
        weight = base_weight * severity_multiplier
        terms.append({
            "id": f"planning_system.{bias.id}.{name}",
            "name": name,
            "weight": weight,
            "sense": sense,
            "created_by": "planning_system",
            "source": "CONSTRUCTED",
            "metadata": {
                "bridge": "planning_system -> objective_system",
                "consumer_entry": "objective_system",
                "bias_id": bias.id,
                "bias_type": bias.bias_type.value,
                "severity": bias.severity.value,
                "description": bias.description,
                "metrics": _json_safe(bias.metrics),
                "candidate_only": True,
            },
            "elements": [
                {
                    "id": f"{bias.id}.{name}.element",
                    "type": name,
                    "impact": weight,
                    "metadata": {
                        "bias_id": bias.id,
                        "bias_type": bias.bias_type.value,
                    },
                }
            ],
        })
    return terms


def marginal_control_payload_from_biases(
        biases: Iterable[PlanBias | Mapping[str, Any]],
        objective_adjustments: Iterable[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Convert PlanBias objects into marginal-control boundary candidates."""

    adjustment_by_bias: dict[str, list[dict[str, Any]]] = {}
    for item in objective_adjustments:
        metadata = dict(item.get("metadata", {}) or {})
        bias_id = str(metadata.get("bias_id", ""))
        if not bias_id:
            continue
        adjustment_by_bias.setdefault(bias_id, []).append(dict(item))

    boundary: dict[str, Any] = {}
    for bias in (PlanBias.from_config(item) for item in biases):
        if bias.bias_type not in BOUNDARY_BIAS_TYPES:
            continue
        key = f"{bias.bias_type.value}.{bias.id}".replace(" ", "_")
        severity_weight = _severity_multiplier(bias.severity)
        boundary[key] = {
            "margin_id": key,
            "kind": _boundary_kind(bias.bias_type),
            "lower": 0,
            "upper": severity_weight,
            "is_soft": True,
            "penalty_weight": severity_weight,
            "business_meaning": bias.description,
            "reachable": True,
            "metadata": {
                "bridge": "planning_system -> marginal_control",
                "consumer_entry": "marginal_control",
                "bias_id": bias.id,
                "bias_type": bias.bias_type.value,
                "severity": bias.severity.value,
                "metrics": _json_safe(bias.metrics),
                "affected_objects": list(bias.affected_objects),
                "candidate_targets": [
                    node.value for node in bias.candidate_targets
                ],
            },
        }
        adjustments = adjustment_by_bias.get(bias.id)
        if adjustments:
            refs = [
                {
                    "id": item.get("id"),
                    "name": item.get("name"),
                    "weight": item.get("weight"),
                    "sense": item.get("sense"),
                }
                for item in adjustments
            ]
            boundary[key]["objective_adjustment_refs"] = refs
            boundary[key]["metadata"]["objective_adjustment_refs"] = refs

    return {
        "schema": "DecisioCore.planning_system.marginal_bridge.v1",
        "method": "boundary_control",
        "boundary": boundary,
        "balance_scope": "planning_system",
        "bottleneck_margin_ids": [
            key for key, value in boundary.items()
            if value.get("kind") == "bottleneck"
        ],
    }


def _biases_from_report(
        report: PlanLinkageReport | Mapping[str, Any],
) -> list[PlanBias]:
    if isinstance(report, PlanLinkageReport):
        return [PlanBias.from_config(item) for item in report.incoming_biases]

    payload = dict(report)
    if "incoming_biases" in payload:
        return [
            PlanBias.from_config(item)
            for item in payload.get("incoming_biases", []) or []
        ]

    if "plan_biases" in payload:
        return [
            PlanBias.from_config(item)
            for item in payload.get("plan_biases", []) or []
        ]

    nested = payload.get("linkage_report")
    if isinstance(nested, Mapping):
        return _biases_from_report(nested)

    return []


def _severity_multiplier(severity: PlanSeverity | str) -> float:
    normalized = (
        severity
        if isinstance(severity, PlanSeverity)
        else PlanSeverity(str(severity).lower())
    )
    if normalized == PlanSeverity.CRITICAL:
        return 2.0
    if normalized == PlanSeverity.WARNING:
        return 1.0
    return 0.5


def _json_safe(value: Any) -> Any:
    """Recursively normalize planning bridge payloads for downstream layers."""

    if isinstance(value, AbcMapping):
        return {str(_json_safe(key)): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    return value


def _boundary_kind(bias_type: PlanBiasType) -> str:
    if bias_type in {PlanBiasType.CAPACITY_BOTTLENECK, PlanBiasType.CAPACITY_OVERLOAD}:
        return "bottleneck"
    if bias_type == PlanBiasType.SCHEDULE_FEEDBACK:
        return "schedule_stability"
    if bias_type in {PlanBiasType.EXECUTION_DEVIATION, PlanBiasType.CAPACITY_DEVIATION}:
        return "deviation_control"
    if bias_type == PlanBiasType.EMERGENCY_TASK:
        return "priority_release"
    if bias_type in {PlanBiasType.LOAD_IMBALANCE, PlanBiasType.INVENTORY_PRESSURE}:
        return "balance"
    if bias_type in {PlanBiasType.KITTING_RISK, PlanBiasType.MATERIAL_GAP}:
        return "material_availability"
    return "planning_bias"
