# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Convert production analysis reports into planning-system feedback."""

from __future__ import annotations

from typing import Any, Mapping

from .models import (
    PlanBias,
    PlanBiasType,
    PlanFeedback,
    PlanNode,
    PlanSeverity,
)


FLOAT_NOISE_TOLERANCE = 1e-6


def _positive(value: float, tolerance: float = FLOAT_NOISE_TOLERANCE) -> bool:
    """Return True only when a numeric metric exceeds floating noise."""

    return value > tolerance


def _negative(value: float, tolerance: float = FLOAT_NOISE_TOLERANCE) -> bool:
    """Return True only when a numeric metric is below floating noise."""

    return value < -tolerance


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_int(value: Any, default: int = 0) -> int:
    try:
        if value is None:
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _first_positive(mapping: Mapping[str, Any], *keys: str) -> float:
    """Return the first positive numeric value from a report fragment."""

    for key in keys:
        value = _as_float(mapping.get(key))
        if value > 0:
            return value
    return 0.0


def biases_from_planning_report(report: Mapping[str, Any]) -> list[PlanBias]:
    """Extract MPS-centered PlanBias objects from an analysis report.

    The planning report is the first stable source of linkage information.
    It already reconstructs demand fulfilment, workload, overload and
    objective-audit status from a solved MPS.  This function converts those
    indicators into runtime ``PlanBias`` objects for procurement linkage,
    capacity planning, scheduling release and web explanation.
    """

    demand = dict(report.get("demand", {}) or {})
    capacity = dict(report.get("capacity", {}) or {})
    material = dict(
        report.get("material", {})
        or report.get("kitting", {})
        or report.get("procurement", {})
        or {}
    )
    biases: list[PlanBias] = []

    final_shortage = _as_float(demand.get("final_shortage_quantity"))
    fulfilment_rate = _as_float(demand.get("fulfilment_rate"), 1.0)
    if _positive(final_shortage) or fulfilment_rate < 0.98:
        biases.append(
            PlanBias(
                id="mps.demand_commitment_risk",
                bias_type=PlanBiasType.DEMAND_COMMITMENT_RISK,
                source_node=PlanNode.MASTER_PRODUCTION_PLAN,
                severity=(
                    PlanSeverity.CRITICAL
                    if _positive(final_shortage) or fulfilment_rate < 0.9
                    else PlanSeverity.WARNING
                ),
                description=(
                    "MPS 显示需求承诺存在风险，需要联动需求承诺、齐套、"
                    "采购来料和产能侧共同复核。"
                ),
                candidate_targets=(
                    PlanNode.DEMAND_PLANNING,
                    PlanNode.KITTING_ANALYSIS,
                    PlanNode.PROCUREMENT_LINKAGE,
                    PlanNode.CAPACITY_PLANNING,
                ),
                metrics={
                    "final_shortage_quantity": final_shortage,
                    "fulfilment_rate": fulfilment_rate,
                },
                evidence={"demand": demand},
                metadata={"semantic_level": "business_risk"},
            )
        )

    if _positive(final_shortage):
        biases.append(
            PlanBias(
                id="mps.final_demand_shortage",
                bias_type=PlanBiasType.DEMAND_SHORTAGE,
                source_node=PlanNode.MASTER_PRODUCTION_PLAN,
                severity=PlanSeverity.CRITICAL,
                description=(
                    "MPS 最终累计产出未完全覆盖需求，需要联动物料、产能"
                    "或作业释放策略。"
                ),
                candidate_targets=(
                    PlanNode.KITTING_ANALYSIS,
                    PlanNode.PROCUREMENT_LINKAGE,
                    PlanNode.CAPACITY_PLANNING,
                    PlanNode.PRODUCTION_SCHEDULING,
                ),
                metrics={"quantity": final_shortage},
                evidence={"demand": demand},
            )
        )

    final_surplus = _as_float(demand.get("final_surplus_quantity"))
    if _positive(final_surplus):
        biases.append(
            PlanBias(
                id="mps.final_demand_surplus",
                bias_type=PlanBiasType.DEMAND_SURPLUS,
                source_node=PlanNode.MASTER_PRODUCTION_PLAN,
                severity=PlanSeverity.WARNING,
                description="MPS 最终累计产出超过需求，需要联动库存、补货或需求承诺策略。",
                candidate_targets=(
                    PlanNode.INVENTORY_REPLENISHMENT,
                    PlanNode.DEMAND_PLANNING,
                ),
                metrics={"quantity": final_surplus},
                evidence={"demand": demand},
            )
        )

    cumulative_shortage = _as_float(
        demand.get("cumulative_shortage_quantity")
    )
    if _positive(cumulative_shortage):
        biases.append(
            PlanBias(
                id="mps.cumulative_shortage",
                bias_type=PlanBiasType.CUMULATIVE_SHORTAGE,
                source_node=PlanNode.MASTER_PRODUCTION_PLAN,
                severity=PlanSeverity.WARNING,
                description=(
                    "MPS 滚动周期内存在阶段性欠产，即使最终满足，也可能"
                    "影响齐套、交付承诺或排程释放节奏。"
                ),
                candidate_targets=(
                    PlanNode.KITTING_ANALYSIS,
                    PlanNode.PROCUREMENT_LINKAGE,
                    PlanNode.CAPACITY_PLANNING,
                    PlanNode.PRODUCTION_SCHEDULING,
                ),
                metrics={"quantity": cumulative_shortage},
                evidence={"demand": demand},
            )
        )

    cumulative_surplus = _as_float(demand.get("cumulative_surplus_quantity"))
    if _positive(final_surplus) or _positive(cumulative_surplus):
        biases.append(
            PlanBias(
                id="mps.inventory_pressure",
                bias_type=PlanBiasType.INVENTORY_PRESSURE,
                source_node=PlanNode.MASTER_PRODUCTION_PLAN,
                severity=PlanSeverity.WARNING if _positive(final_surplus) else PlanSeverity.INFO,
                description=(
                    "MPS 出现最终或阶段性提前生产，需要进入库存水位、库容"
                    "和补货策略复核。"
                ),
                candidate_targets=(
                    PlanNode.INVENTORY_REPLENISHMENT,
                    PlanNode.DEMAND_PLANNING,
                    PlanNode.CAPACITY_PLANNING,
                ),
                metrics={
                    "final_surplus_quantity": final_surplus,
                    "cumulative_surplus_quantity": cumulative_surplus,
                },
                evidence={"demand": demand},
                metadata={"semantic_level": "business_pressure"},
            )
        )

    if _positive(cumulative_surplus):
        biases.append(
            PlanBias(
                id="mps.cumulative_surplus",
                bias_type=PlanBiasType.CUMULATIVE_SURPLUS,
                source_node=PlanNode.MASTER_PRODUCTION_PLAN,
                severity=PlanSeverity.INFO,
                description="MPS 存在阶段性提前生产，可作为库存、补货或产能平衡信号。",
                candidate_targets=(
                    PlanNode.INVENTORY_REPLENISHMENT,
                    PlanNode.CAPACITY_PLANNING,
                ),
                metrics={"quantity": cumulative_surplus},
                evidence={"demand": demand},
            )
        )

    overload_quantity = _as_float(capacity.get("overload_quantity"))
    overloaded_cells = _as_int(capacity.get("overloaded_cells"))
    minimum_idle = _as_float(capacity.get("minimum_idle_capacity"))
    utilization = _as_float(capacity.get("utilization"))
    if (
        _positive(overload_quantity)
        or (_negative(minimum_idle) and overloaded_cells > 0)
        or utilization > 0.95
    ):
        biases.append(
            PlanBias(
                id="mps.capacity_bottleneck",
                bias_type=PlanBiasType.CAPACITY_BOTTLENECK,
                source_node=PlanNode.MASTER_PRODUCTION_PLAN,
                severity=(
                    PlanSeverity.CRITICAL
                    if _positive(overload_quantity) or _negative(minimum_idle)
                    else PlanSeverity.WARNING
                ),
                description=(
                    "MPS 负荷接近或超过产能边界，需要识别瓶颈工作中心、"
                    "班制调整或任务释放节奏。"
                ),
                candidate_targets=(
                    PlanNode.CAPACITY_PLANNING,
                    PlanNode.PRODUCTION_SCHEDULING,
                    PlanNode.MARGINAL_CONTROL,
                ),
                metrics={
                    "overload_quantity": overload_quantity,
                    "overloaded_cells": overloaded_cells,
                    "minimum_idle_capacity": minimum_idle,
                    "utilization": utilization,
                },
                evidence={"capacity": capacity},
                metadata={"semantic_level": "business_bottleneck"},
            )
        )

    if _positive(overload_quantity) or (_negative(minimum_idle) and overloaded_cells > 0):
        biases.append(
            PlanBias(
                id="mps.capacity_overload",
                bias_type=PlanBiasType.CAPACITY_OVERLOAD,
                source_node=PlanNode.MASTER_PRODUCTION_PLAN,
                severity=PlanSeverity.CRITICAL,
                description="MPS 计划负荷超过可用产能，需要联动产能规划或作业重排。",
                candidate_targets=(
                    PlanNode.CAPACITY_PLANNING,
                    PlanNode.PRODUCTION_SCHEDULING,
                ),
                metrics={
                    "overload_quantity": overload_quantity,
                    "overloaded_cells": overloaded_cells,
                    "utilization": _as_float(capacity.get("utilization")),
                },
                evidence={"capacity": capacity},
            )
        )

    idle_capacity = _as_float(capacity.get("idle_capacity"))
    if utilization and utilization < 0.5 and _positive(idle_capacity):
        biases.append(
            PlanBias(
                id="mps.load_imbalance",
                bias_type=PlanBiasType.LOAD_IMBALANCE,
                source_node=PlanNode.MASTER_PRODUCTION_PLAN,
                severity=PlanSeverity.INFO,
                description=(
                    "MPS 显示负荷与可用产能不平衡，可作为需求前置、库存补货"
                    "或产能配置复核信号。"
                ),
                candidate_targets=(
                    PlanNode.DEMAND_PLANNING,
                    PlanNode.INVENTORY_REPLENISHMENT,
                    PlanNode.CAPACITY_PLANNING,
                ),
                metrics={
                    "idle_capacity": idle_capacity,
                    "utilization": utilization,
                },
                evidence={"capacity": capacity},
                metadata={"semantic_level": "business_balance"},
            )
        )
        biases.append(
            PlanBias(
                id="mps.capacity_idle",
                bias_type=PlanBiasType.CAPACITY_IDLE,
                source_node=PlanNode.MASTER_PRODUCTION_PLAN,
                severity=PlanSeverity.INFO,
                description="MPS 显示产能利用率偏低，可作为需求调整或库存补货的联动信号。",
                candidate_targets=(
                    PlanNode.DEMAND_PLANNING,
                    PlanNode.INVENTORY_REPLENISHMENT,
                    PlanNode.CAPACITY_PLANNING,
                ),
                metrics={
                    "idle_capacity": idle_capacity,
                    "utilization": utilization,
                },
                evidence={"capacity": capacity},
            )
        )

    total_output = _as_float(demand.get("total_output"))
    if _positive(total_output):
        biases.append(
            PlanBias(
                id="mps.release_candidate",
                bias_type=PlanBiasType.RELEASE_CANDIDATE,
                source_node=PlanNode.MASTER_PRODUCTION_PLAN,
                severity=PlanSeverity.INFO,
                description=(
                    "MPS 已形成可下发到作业计划的生产任务基准，排程层应只"
                    "处理已齐套、已释放的局部精确任务。"
                ),
                candidate_targets=(PlanNode.PRODUCTION_SCHEDULING,),
                metrics={
                    "total_output": total_output,
                    "makespan_time_units": _as_int(
                        capacity.get("makespan_time_units")
                    ),
                },
                evidence={"demand": demand, "capacity": capacity},
                metadata={"semantic_level": "release_flow"},
            )
        )

    material_gap = _first_positive(
        material,
        "material_gap_quantity",
        "shortage_quantity",
        "kitting_shortage_quantity",
    )
    if _positive(material_gap):
        biases.append(
            PlanBias(
                id="mps.material_gap",
                bias_type=PlanBiasType.MATERIAL_GAP,
                source_node=PlanNode.KITTING_ANALYSIS,
                severity=PlanSeverity.CRITICAL,
                description=(
                    "物料或齐套侧存在缺口，需要采购来料、替代料或 MPS "
                    "可生产任务共同复核。"
                ),
                candidate_targets=(
                    PlanNode.PROCUREMENT_LINKAGE,
                    PlanNode.KITTING_ANALYSIS,
                    PlanNode.MASTER_PRODUCTION_PLAN,
                ),
                metrics={"quantity": material_gap},
                evidence={"material": material},
                metadata={"semantic_level": "material_availability"},
            )
        )

    audit_status = str(report.get("objective_audit_status", ""))
    if audit_status and audit_status not in {"passed", "partial_verified"}:
        biases.append(
            PlanBias(
                id="mps.objective_audit_gap",
                bias_type=PlanBiasType.OBJECTIVE_AUDIT_GAP,
                source_node=PlanNode.MASTER_PRODUCTION_PLAN,
                severity=PlanSeverity.WARNING,
                description=(
                    "MPS 目标材料审计未通过，需要回到目标系统或 adapter "
                    "检查目标项与 GOCK material 的桥接。"
                ),
                candidate_targets=(PlanNode.OBJECTIVE_SYSTEM,),
                metrics={
                    "objective_audit_status": audit_status,
                    "missing_objective_materials": list(
                        report.get("missing_objective_materials", []) or []
                    ),
                },
                evidence={"objective_material_audit": dict(
                    report.get("objective_material_audit", {}) or {}
                )},
            )
        )

    return biases


def feedback_from_planning_report(
        report: Mapping[str, Any],
        *,
        feedback_id: str = "mps.planning_report",
        metadata: Mapping[str, Any] | None = None,
) -> PlanFeedback:
    """Build a PlanFeedback object from ``PlanningResultAnalysis`` output."""

    biases = biases_from_planning_report(report)
    return PlanFeedback(
        id=feedback_id,
        source_node=PlanNode.MASTER_PRODUCTION_PLAN,
        report_type="production_planning_analysis",
        metrics={
            "demand": dict(report.get("demand", {}) or {}),
            "capacity": dict(report.get("capacity", {}) or {}),
            "objective_audit_status": report.get("objective_audit_status"),
            "objective_audit_passed": report.get("objective_audit_passed"),
            "gock_weighted_objective": report.get("gock_weighted_objective"),
        },
        biases=tuple(biases),
        metadata=dict(metadata or {}),
    )



def biases_from_scheduling_report(report: Mapping[str, Any]) -> list[PlanBias]:
    """Extract PlanBias objects from scheduling changeover analysis.

    Scheduling is a local precise step.  Its feedback should not rewrite the
    standardized data contract directly.  Instead, changeover cost, audit gaps
    and local sequence pressure are converted into runtime ``PlanBias`` items
    that MPS, objective_system and marginal_control can consume in the next
    coordination cycle.
    """

    report = dict(report or {})
    if not report:
        return []

    grid = dict(report.get("grid", {}) or {})
    objective_audit = dict(report.get("objective_material_audit", {}) or {})
    configured = dict(report.get("configured", {}) or {})
    weighted_cost = _as_float(
        report.get(
            "gock_weighted_changeover_cost",
            report.get("estimated_weighted_changeover_cost"),
        )
    )
    audit_delta = _as_float(report.get("audit_weighted_delta"))
    direction_status = str(report.get("direction_audit_status") or "")
    biases: list[PlanBias] = []

    if direction_status and direction_status not in {"passed"}:
        biases.append(
            PlanBias(
                id="scheduling.changeover_objective_audit_gap",
                bias_type=PlanBiasType.SCHEDULE_FEEDBACK,
                source_node=PlanNode.PRODUCTION_SCHEDULING,
                severity=PlanSeverity.WARNING,
                description=(
                    "作业计划切换目标材料审计未完全通过，需要回到目标系统、"
                    "排程配置或 adapter 映射复核。"
                ),
                candidate_targets=(
                    PlanNode.OBJECTIVE_SYSTEM,
                    PlanNode.MARGINAL_CONTROL,
                    PlanNode.MASTER_PRODUCTION_PLAN,
                ),
                metrics={
                    "direction_audit_status": direction_status,
                    "audit_weighted_delta": audit_delta,
                    "missing_objective_materials": list(
                        report.get("missing_objective_materials", []) or []
                    ),
                },
                evidence={
                    "objective_material_audit": objective_audit,
                    "configured_directions": sorted(configured),
                },
                metadata={"semantic_level": "objective_feedback"},
            )
        )

    if _positive(weighted_cost) or objective_audit:
        sequence_units = _configured_objective_units(configured, "sequence")
        circular_units = _configured_objective_units(configured, "circular")
        biases.append(
            PlanBias(
                id="scheduling.changeover_pressure",
                bias_type=PlanBiasType.SCHEDULE_FEEDBACK,
                source_node=PlanNode.PRODUCTION_SCHEDULING,
                severity=PlanSeverity.INFO if weighted_cost < 10 else PlanSeverity.WARNING,
                description=(
                    "作业计划存在可量化的序列或循环切换代价，可反馈给 MPS "
                    "释放节奏、目标系统权重和边界/瓶颈控制。"
                ),
                affected_objects=(
                    "production_analysis.changeovers",
                    "scheduling_result",
                ),
                candidate_targets=(
                    PlanNode.MASTER_PRODUCTION_PLAN,
                    PlanNode.CAPACITY_PLANNING,
                    PlanNode.OBJECTIVE_SYSTEM,
                    PlanNode.MARGINAL_CONTROL,
                ),
                metrics={
                    "weighted_changeover_cost": weighted_cost,
                    "estimated_weighted_changeover_cost": _as_float(
                        report.get("estimated_weighted_changeover_cost")
                    ),
                    "audit_weighted_delta": audit_delta,
                    "sequence_objective_units": sequence_units,
                    "circular_objective_units": circular_units,
                    "scheduled_records": _as_int(grid.get("records")),
                    "workcenter_count": _grid_item_count(grid, "workcenters", "workcenter_count"),
                    "time_unit_count": _grid_item_count(grid, "time_units", "time_unit_count"),
                },
                evidence={
                    "direction_audit_status": direction_status,
                    "objective_material_audit": objective_audit,
                },
                metadata={"semantic_level": "schedule_feedback"},
            )
        )

    return biases


def feedback_from_scheduling_report(
        report: Mapping[str, Any],
        *,
        feedback_id: str = "scheduling.changeover_report",
        metadata: Mapping[str, Any] | None = None,
) -> PlanFeedback:
    """Build a PlanFeedback object from scheduling changeover analysis."""

    report = dict(report or {})
    biases = biases_from_scheduling_report(report)
    return PlanFeedback(
        id=feedback_id,
        source_node=PlanNode.PRODUCTION_SCHEDULING,
        report_type="production_scheduling_changeover_analysis",
        metrics={
            "direction_audit_status": report.get("direction_audit_status"),
            "direction_audit_passed": report.get("direction_audit_passed"),
            "gock_weighted_changeover_cost": report.get(
                "gock_weighted_changeover_cost"
            ),
            "estimated_weighted_changeover_cost": report.get(
                "estimated_weighted_changeover_cost"
            ),
            "audit_weighted_delta": report.get("audit_weighted_delta"),
        },
        biases=tuple(biases),
        metadata=dict(metadata or {}),
    )


def biases_from_operational_feedback(report: Mapping[str, Any]) -> list[PlanBias]:
    """Extract runtime feedback from execution, equipment and inventory signals.

    These signals represent feedback after or around plan execution. They are
    not master data and should not be written into APS tables directly. The
    planning system converts them into ``PlanBias`` objects so MPS can decide
    whether to re-release, rebalance or trigger disturbance response.
    """

    report = dict(report or {})
    if not report:
        return []

    execution = _nested_mapping(report, "execution", "production_execution")
    equipment = _nested_mapping(report, "equipment", "resource", "machine")
    quality = _nested_mapping(report, "quality")
    inventory = _nested_mapping(report, "inventory", "wip")
    emergency = _nested_mapping(report, "emergency", "urgent")
    load = _nested_mapping(report, "load", "capacity")
    biases: list[PlanBias] = []

    delay = _first_positive(
        execution,
        "delay_quantity",
        "delayed_tasks",
        "delay_hours",
        "execution_deviation_quantity",
    ) or _first_positive(report, "delay_quantity", "delayed_tasks")
    if _positive(delay):
        biases.append(PlanBias(
            id="operations.execution_deviation",
            bias_type=PlanBiasType.EXECUTION_DEVIATION,
            source_node=PlanNode.PRODUCTION_EXECUTION,
            severity=PlanSeverity.CRITICAL if delay >= 10 else PlanSeverity.WARNING,
            description="执行侧出现延期或偏差，需要反馈到 MPS 释放节奏、扰动响应和作业计划复核。",
            candidate_targets=(
                PlanNode.MASTER_PRODUCTION_PLAN,
                PlanNode.PRODUCTION_SCHEDULING,
                PlanNode.DISTURBANCE_RESPONSE,
            ),
            metrics={"delay_signal": delay},
            evidence={"execution": execution},
            metadata={"semantic_level": "execution_feedback"},
        ))

    downtime = _first_positive(
        equipment,
        "downtime_hours",
        "unavailable_hours",
        "failure_hours",
        "capacity_loss",
    ) or _first_positive(report, "downtime_hours", "capacity_loss")
    if _positive(downtime):
        biases.append(PlanBias(
            id="operations.capacity_deviation",
            bias_type=PlanBiasType.CAPACITY_DEVIATION,
            source_node=PlanNode.PRODUCTION_EXECUTION,
            severity=PlanSeverity.CRITICAL if downtime >= 8 else PlanSeverity.WARNING,
            description="设备停机或资源不可用造成产能偏差，需要联动产能规划与 MPS 重排。",
            candidate_targets=(
                PlanNode.CAPACITY_PLANNING,
                PlanNode.MASTER_PRODUCTION_PLAN,
                PlanNode.DISTURBANCE_RESPONSE,
            ),
            metrics={"capacity_loss_signal": downtime},
            evidence={"equipment": equipment},
            metadata={"semantic_level": "capacity_feedback"},
        ))

    quality_hold = _first_positive(
        quality,
        "hold_quantity",
        "scrap_quantity",
        "rework_quantity",
        "quality_blocked_quantity",
    ) or _first_positive(report, "hold_quantity", "scrap_quantity")
    if _positive(quality_hold):
        biases.append(PlanBias(
            id="operations.quality_execution_deviation",
            bias_type=PlanBiasType.EXECUTION_DEVIATION,
            source_node=PlanNode.PRODUCTION_EXECUTION,
            severity=PlanSeverity.WARNING,
            description="质量冻结、返工或报废会改变可交付产出，需要反馈到 MPS 与需求承诺复核。",
            candidate_targets=(
                PlanNode.MASTER_PRODUCTION_PLAN,
                PlanNode.DEMAND_PLANNING,
                PlanNode.PRODUCTION_SCHEDULING,
            ),
            metrics={"quality_blocked_quantity": quality_hold},
            evidence={"quality": quality},
            metadata={"semantic_level": "quality_feedback"},
        ))

    wip_pressure = _first_positive(
        inventory,
        "wip_pressure_quantity",
        "inventory_pressure_quantity",
        "warehouse_pressure_quantity",
    ) or _first_positive(report, "wip_pressure_quantity", "inventory_pressure_quantity")
    if _positive(wip_pressure):
        biases.append(PlanBias(
            id="operations.inventory_pressure",
            bias_type=PlanBiasType.INVENTORY_PRESSURE,
            source_node=PlanNode.PRODUCTION_EXECUTION,
            severity=PlanSeverity.WARNING,
            description="WIP 或库存压力升高，需要联动 MPS、库存补货和释放节奏控制。",
            candidate_targets=(
                PlanNode.MASTER_PRODUCTION_PLAN,
                PlanNode.INVENTORY_REPLENISHMENT,
                PlanNode.CAPACITY_PLANNING,
            ),
            metrics={"inventory_pressure_quantity": wip_pressure},
            evidence={"inventory": inventory},
            metadata={"semantic_level": "inventory_feedback"},
        ))

    emergency_count = _first_positive(
        emergency,
        "task_count",
        "order_count",
        "emergency_quantity",
    ) or _first_positive(report, "emergency_task_count", "emergency_quantity")
    if _positive(emergency_count):
        biases.append(PlanBias(
            id="operations.emergency_task",
            bias_type=PlanBiasType.EMERGENCY_TASK,
            source_node=PlanNode.DISTURBANCE_RESPONSE,
            severity=PlanSeverity.CRITICAL,
            description="出现紧急任务或插单，需要进入 MPS 中心重新判断释放、需求承诺和局部排程优先级。",
            candidate_targets=(
                PlanNode.MASTER_PRODUCTION_PLAN,
                PlanNode.PRODUCTION_SCHEDULING,
                PlanNode.DEMAND_PLANNING,
                PlanNode.CAPACITY_PLANNING,
                PlanNode.OBJECTIVE_SYSTEM,
                PlanNode.MARGINAL_CONTROL,
            ),
            metrics={"emergency_signal": emergency_count},
            evidence={"emergency": emergency},
            metadata={
                "semantic_level": "disturbance_feedback",
                "mps_recalculation_required": True,
                "release_policy_hint": "emergency_insertion",
            },
        ))

    load_deviation = _first_positive(
        load,
        "load_deviation",
        "load_gap",
        "balance_gap",
    ) or _first_positive(report, "load_deviation", "load_gap")
    if _positive(load_deviation):
        biases.append(PlanBias(
            id="operations.load_imbalance",
            bias_type=PlanBiasType.LOAD_IMBALANCE,
            source_node=PlanNode.PRODUCTION_EXECUTION,
            severity=PlanSeverity.WARNING,
            description="现场负荷与计划假设出现偏离，可作为 MPS 负荷平衡和边缘控制的反馈。",
            candidate_targets=(
                PlanNode.CAPACITY_PLANNING,
                PlanNode.MASTER_PRODUCTION_PLAN,
                PlanNode.MARGINAL_CONTROL,
            ),
            metrics={"load_deviation": load_deviation},
            evidence={"load": load},
            metadata={"semantic_level": "load_feedback"},
        ))

    return biases


def biases_from_order_item_delta(delta: Any) -> list[PlanBias]:
    """Convert order-item add/update/delete/emergency deltas to PlanBias.

    ``order_item`` deltas are not solver instructions. They represent demand
    changes that should enter the MPS coordination center first. Normal
    changes become ``DEMAND_CHANGE``; emergency or urgent changes become
    ``EMERGENCY_TASK`` so release policy, objective_system and marginal_control
    can consume the same runtime signal without rewriting standard data.
    """

    records = _order_item_delta_records(delta)
    biases: list[PlanBias] = []
    for index, record in enumerate(records, start=1):
        action = _order_delta_action(record)
        emergency = _is_emergency_delta(record, action)
        product_id = _first_present(
            record,
            "product_id",
            "product",
            "item_id",
            "sku",
        )
        process_id = _first_present(record, "process_id", "process")
        order_id = _first_present(record, "order_id", "order", "demand_id")
        quantity = _first_present(
            record,
            "quantity_delta",
            "delta_quantity",
            "quantity",
            "demand_quantity",
            "order_quantity",
        )
        time_unit = _first_present(record, "time_unit", "period", "bucket")
        affected = [
            f"order:{order_id}" if order_id is not None else "",
            f"product:{product_id}" if product_id is not None else "",
            f"process:{process_id}" if process_id is not None else "",
            f"time_unit:{time_unit}" if time_unit is not None else "",
        ]
        affected_objects = tuple(item for item in affected if item)
        metrics = {
            "action": action,
            "quantity": _as_float(quantity) if quantity is not None else None,
            "product_id": product_id,
            "process_id": process_id,
            "order_id": order_id,
            "time_unit": time_unit,
            "due_date": _first_present(record, "due_date", "delivery_date"),
            "priority": _first_present(record, "priority", "order_priority"),
        }
        metrics = {
            key: value for key, value in metrics.items()
            if value not in {None, ""}
        }

        if emergency:
            biases.append(PlanBias(
                id=str(record.get("id") or f"order_delta.emergency.{index}"),
                bias_type=PlanBiasType.EMERGENCY_TASK,
                source_node=PlanNode.DISTURBANCE_RESPONSE,
                severity=PlanSeverity.CRITICAL,
                description=(
                    "紧急订单变化应先进入 MPS 中心重算，再通过 release policy "
                    "决定是否下发为局部排程任务。"
                ),
                affected_objects=affected_objects,
                candidate_targets=(
                    PlanNode.MASTER_PRODUCTION_PLAN,
                    PlanNode.PRODUCTION_SCHEDULING,
                    PlanNode.DEMAND_PLANNING,
                    PlanNode.CAPACITY_PLANNING,
                    PlanNode.OBJECTIVE_SYSTEM,
                    PlanNode.MARGINAL_CONTROL,
                ),
                metrics=metrics,
                evidence={"order_item_delta": record},
                metadata={
                    "semantic_level": "order_item_delta",
                    "delta_action": action,
                    "mps_recalculation_required": True,
                    "release_policy_hint": "emergency_insertion",
                },
            ))
            continue

        biases.append(PlanBias(
            id=str(record.get("id") or f"order_delta.demand_change.{index}"),
            bias_type=PlanBiasType.DEMAND_CHANGE,
            source_node=PlanNode.DEMAND_PLANNING,
            severity=(
                PlanSeverity.WARNING
                if action in {"delete", "remove", "cancel", "cancelled"}
                else PlanSeverity.INFO
            ),
            description=(
                "订单增删改单应作为需求变化进入 MPS，而不是直接改写局部排程。"
            ),
            affected_objects=affected_objects,
            candidate_targets=(
                PlanNode.MASTER_PRODUCTION_PLAN,
                PlanNode.KITTING_ANALYSIS,
                PlanNode.CAPACITY_PLANNING,
                PlanNode.PRODUCTION_SCHEDULING,
            ),
            metrics=metrics,
            evidence={"order_item_delta": record},
            metadata={
                "semantic_level": "order_item_delta",
                "delta_action": action,
                "mps_recalculation_required": True,
            },
        ))

    return biases


def feedback_from_order_item_delta(
        delta: Any,
        *,
        feedback_id: str = "order_item.delta",
        metadata: Mapping[str, Any] | None = None,
) -> PlanFeedback:
    """Build PlanFeedback from order-item deltas.

    This is the preferred planning-system entry for add/delete/update/change
    orders and emergency insertion events. It keeps order changes as runtime
    influence data and lets MPS, release policy, objective_system and
    marginal_control decide the next action.
    """

    biases = biases_from_order_item_delta(delta)
    return PlanFeedback(
        id=feedback_id,
        source_node=PlanNode.DEMAND_PLANNING,
        report_type="order_item_delta",
        metrics={"delta_count": len(_order_item_delta_records(delta))},
        biases=tuple(biases),
        metadata=dict(metadata or {}),
    )


def feedback_from_operational_feedback(
        report: Mapping[str, Any],
        *,
        feedback_id: str = "operations.feedback_report",
        metadata: Mapping[str, Any] | None = None,
) -> PlanFeedback:
    """Build PlanFeedback from execution/equipment/inventory feedback."""

    report = dict(report or {})
    biases = biases_from_operational_feedback(report)
    return PlanFeedback(
        id=feedback_id,
        source_node=PlanNode.PRODUCTION_EXECUTION,
        report_type="production_operational_feedback",
        metrics={
            "execution": dict(
                report.get("execution", {})
                or report.get("production_execution", {})
                or {}
            ),
            "equipment": dict(
                report.get("equipment", {})
                or report.get("resource", {})
                or report.get("machine", {})
                or {}
            ),
            "quality": dict(report.get("quality", {}) or {}),
            "inventory": dict(
                report.get("inventory", {})
                or report.get("wip", {})
                or {}
            ),
            "emergency": dict(
                report.get("emergency", {})
                or report.get("urgent", {})
                or {}
            ),
            "load": dict(
                report.get("load", {})
                or report.get("capacity", {})
                or {}
            ),
        },
        biases=tuple(biases),
        metadata=dict(metadata or {}),
    )


def _order_item_delta_records(delta: Any) -> list[dict[str, Any]]:
    if delta is None:
        return []
    if isinstance(delta, Mapping):
        for key in (
            "order_items",
            "order_item_deltas",
            "order_item_delta",
            "deltas",
            "items",
        ):
            value = delta.get(key)
            if isinstance(value, Mapping):
                return [dict(value)]
            if isinstance(value, list | tuple):
                return [
                    dict(item) for item in value
                    if isinstance(item, Mapping)
                ]
        return [dict(delta)]
    if isinstance(delta, list | tuple):
        return [
            dict(item) for item in delta
            if isinstance(item, Mapping)
        ]
    return []


def _order_delta_action(record: Mapping[str, Any]) -> str:
    return str(
        record.get("action")
        or record.get("delta_type")
        or record.get("operation")
        or record.get("type")
        or "update"
    ).strip().lower()


def _is_emergency_delta(record: Mapping[str, Any], action: str) -> bool:
    if bool(record.get("emergency") or record.get("is_emergency")):
        return True
    priority = str(
        record.get("priority")
        or record.get("order_priority")
        or ""
    ).strip().lower()
    disturbance = str(record.get("disturbance") or "").strip().lower()
    return (
        action in {"emergency", "urgent", "insert_emergency"}
        or priority in {"emergency", "urgent", "critical", "rush"}
        or disturbance in {"urgent_order", "emergency_order"}
    )


def _first_present(mapping: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in mapping and mapping.get(key) is not None:
            return mapping.get(key)
    return None


def _nested_mapping(report: Mapping[str, Any], *keys: str) -> dict[str, Any]:
    for key in keys:
        value = report.get(key)
        if isinstance(value, Mapping):
            return dict(value)
    return {}


def _configured_objective_units(
    configured: Mapping[str, Any],
    direction: str,
) -> float:
    item = dict(configured.get(direction, {}) or {})
    all_states = dict(item.get("all_states", {}) or {})
    return _as_float(all_states.get("objective_units"))

def _grid_item_count(
    grid: Mapping[str, Any],
    list_key: str,
    count_key: str,
) -> int:
    values = grid.get(list_key)
    if isinstance(values, (list, tuple, set)):
        return len(values)
    return _as_int(grid.get(count_key))
