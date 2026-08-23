# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Plan-node contracts for the MPS-centered planning system."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .models import PlanBiasType, PlanNode, normalize_plan_node


@dataclass(frozen=True)
class PlanNodeContract:
    """Data and linkage contract of one planning-system node."""

    node: PlanNode | str
    business_view: str
    role: str
    standard_objects: tuple[str, ...] = field(default_factory=tuple)
    primary_inputs: tuple[str, ...] = field(default_factory=tuple)
    produced_biases: tuple[PlanBiasType | str, ...] = field(default_factory=tuple)
    downstream_nodes: tuple[PlanNode | str, ...] = field(default_factory=tuple)
    notes: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "node", normalize_plan_node(self.node))
        object.__setattr__(self, "business_view", str(self.business_view))
        object.__setattr__(self, "role", str(self.role))
        object.__setattr__(
            self,
            "standard_objects",
            tuple(str(item) for item in self.standard_objects),
        )
        object.__setattr__(
            self,
            "primary_inputs",
            tuple(str(item) for item in self.primary_inputs),
        )
        object.__setattr__(
            self,
            "produced_biases",
            tuple(
                item if isinstance(item, PlanBiasType) else PlanBiasType(str(item))
                for item in self.produced_biases
            ),
        )
        object.__setattr__(
            self,
            "downstream_nodes",
            tuple(normalize_plan_node(item) for item in self.downstream_nodes),
        )
        object.__setattr__(
            self,
            "notes",
            tuple(str(item) for item in self.notes),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "node": self.node.value,
            "business_view": self.business_view,
            "role": self.role,
            "standard_objects": list(self.standard_objects),
            "primary_inputs": list(self.primary_inputs),
            "produced_biases": [
                bias.value for bias in self.produced_biases
            ],
            "downstream_nodes": [
                node.value for node in self.downstream_nodes
            ],
            "notes": list(self.notes),
        }


DEFAULT_PLAN_NODE_CONTRACTS: dict[PlanNode, PlanNodeContract] = {
    PlanNode.DEMAND_PLANNING: PlanNodeContract(
        node=PlanNode.DEMAND_PLANNING,
        business_view="需求计划",
        role="形成订单、预测、备件、代工等需求入口，并向 MPS 提供需求变化。",
        standard_objects=(
            "order_info",
            "order_item",
            "product",
            "time_unit",
        ),
        primary_inputs=("sales_orders", "demand_forecast", "priority_policy"),
        produced_biases=(
            PlanBiasType.DEMAND_CHANGE,
            PlanBiasType.DEMAND_COMMITMENT_RISK,
        ),
        downstream_nodes=(PlanNode.MASTER_PRODUCTION_PLAN,),
        notes=("订单筛选和优先策略可由 objective_system 或 marginal_control 承接。",),
    ),
    PlanNode.MASTER_PRODUCTION_PLAN: PlanNodeContract(
        node=PlanNode.MASTER_PRODUCTION_PLAN,
        business_view="主生产计划",
        role="计划体系中心；汇聚需求、产能、物料和执行反馈，输出协调基准。",
        standard_objects=(
            "time_unit",
            "product",
            "order_item",
            "process",
            "process_adaptor",
            "capacity",
            "planning_result",
        ),
        primary_inputs=("business_data", "planning_config", "objective_weights"),
        produced_biases=(
            PlanBiasType.DEMAND_SHORTAGE,
            PlanBiasType.DEMAND_SURPLUS,
            PlanBiasType.CUMULATIVE_SHORTAGE,
            PlanBiasType.DEMAND_COMMITMENT_RISK,
            PlanBiasType.CAPACITY_OVERLOAD,
            PlanBiasType.CAPACITY_IDLE,
            PlanBiasType.CAPACITY_BOTTLENECK,
            PlanBiasType.LOAD_IMBALANCE,
            PlanBiasType.INVENTORY_PRESSURE,
            PlanBiasType.RELEASE_CANDIDATE,
            PlanBiasType.OBJECTIVE_AUDIT_GAP,
        ),
        downstream_nodes=(
            PlanNode.KITTING_ANALYSIS,
            PlanNode.PROCUREMENT_LINKAGE,
            PlanNode.CAPACITY_PLANNING,
            PlanNode.PRODUCTION_SCHEDULING,
            PlanNode.INVENTORY_REPLENISHMENT,
        ),
        notes=(
            "MPS 的核心不是执行级精确，而是联动与调度中心。",
            "planBias 不进入标准数据库，默认作为运行态接口数据传递。",
        ),
    ),
    PlanNode.KITTING_ANALYSIS: PlanNodeContract(
        node=PlanNode.KITTING_ANALYSIS,
        business_view="齐套分析",
        role="判断物料可用性对生产任务可执行性的影响。",
        standard_objects=("ingredient", "material", "kitting_information"),
        primary_inputs=("mps_output", "inventory", "incoming_plan"),
        produced_biases=(
            PlanBiasType.MATERIAL_SHORTAGE,
            PlanBiasType.MATERIAL_GAP,
            PlanBiasType.KITTING_RISK,
        ),
        downstream_nodes=(
            PlanNode.PROCUREMENT_LINKAGE,
            PlanNode.MASTER_PRODUCTION_PLAN,
        ),
        notes=("scheduling 默认齐套条件已满足；齐套主要在 planning 层处理。",),
    ),
    PlanNode.PROCUREMENT_LINKAGE: PlanNodeContract(
        node=PlanNode.PROCUREMENT_LINKAGE,
        business_view="采购计划联动",
        role="接收物料需求、齐套缺口和来料影响；不直接制定采购计划。",
        standard_objects=(
            "material",
            "ingredient",
            "kitting_information",
            "inventory",
        ),
        primary_inputs=("material_gap", "incoming_plan", "supplier_status"),
        produced_biases=(
            PlanBiasType.MATERIAL_SHORTAGE,
            PlanBiasType.MATERIAL_GAP,
            PlanBiasType.KITTING_RISK,
        ),
        downstream_nodes=(PlanNode.KITTING_ANALYSIS, PlanNode.MASTER_PRODUCTION_PLAN),
        notes=(
            "DecisioWorks 不新增采购计划表；采购侧作为外部系统或策略接口。",
        ),
    ),
    PlanNode.CAPACITY_PLANNING: PlanNodeContract(
        node=PlanNode.CAPACITY_PLANNING,
        business_view="产能规划",
        role="基于负荷、空闲、超载、job_bias 和延期信号判断产能调整方向。",
        standard_objects=(
            "workcenter",
            "capacity",
            "process_adaptor",
            "workload",
            "idletime",
        ),
        primary_inputs=("mps_capacity_statistics", "capacity_policy"),
        produced_biases=(
            PlanBiasType.CAPACITY_OVERLOAD,
            PlanBiasType.CAPACITY_IDLE,
            PlanBiasType.CAPACITY_DEVIATION,
            PlanBiasType.CAPACITY_BOTTLENECK,
            PlanBiasType.LOAD_IMBALANCE,
        ),
        downstream_nodes=(PlanNode.MASTER_PRODUCTION_PLAN,),
        notes=("32 线程等高并发配置应由授权等级和 solver profile 决定。",),
    ),
    PlanNode.PRODUCTION_SCHEDULING: PlanNodeContract(
        node=PlanNode.PRODUCTION_SCHEDULING,
        business_view="作业计划/排程",
        role="接收 MPS 释放任务和紧急任务，输出局部精确排程与执行偏差。",
        standard_objects=(
            "process",
            "workcenter",
            "product",
            "property_mapping",
            "changeover_matrix",
            "planning_result",
        ),
        primary_inputs=("released_jobs", "machine_calendar", "changeover_policy"),
        produced_biases=(
            PlanBiasType.EXECUTION_DEVIATION,
            PlanBiasType.RELEASE_SIGNAL,
            PlanBiasType.RELEASE_CANDIDATE,
            PlanBiasType.SCHEDULE_FEEDBACK,
            PlanBiasType.EMERGENCY_TASK,
        ),
        downstream_nodes=(PlanNode.MASTER_PRODUCTION_PLAN,),
        notes=("局部精确排程不默认处理齐套；齐套条件在 planning 层确认。",),
    ),
    PlanNode.INVENTORY_REPLENISHMENT: PlanNodeContract(
        node=PlanNode.INVENTORY_REPLENISHMENT,
        business_view="库存与补货",
        role="接收 MPS 生产节奏、库存水位和盈余信号，辅助补货或库存策略。",
        standard_objects=("inventory", "product", "material", "planning_result"),
        primary_inputs=("inventory_level", "safety_stock", "mps_output"),
        produced_biases=(
            PlanBiasType.DEMAND_SURPLUS,
            PlanBiasType.INVENTORY_PRESSURE,
        ),
        downstream_nodes=(PlanNode.MASTER_PRODUCTION_PLAN,),
        notes=("库存补货作为计划联动视图，不改变 MPS 核心模型边界。",),
    ),
    PlanNode.PRODUCTION_EXECUTION: PlanNodeContract(
        node=PlanNode.PRODUCTION_EXECUTION,
        business_view="生产执行反馈",
        role="回传实际产出、异常和执行偏差，触发滚动计划或局部重构。",
        standard_objects=("actual_output", "execution_event", "planning_result"),
        primary_inputs=("actual_output", "abnormal_event"),
        produced_biases=(PlanBiasType.EXECUTION_DEVIATION,),
        downstream_nodes=(
            PlanNode.MASTER_PRODUCTION_PLAN,
            PlanNode.DISTURBANCE_RESPONSE,
        ),
        notes=("执行反馈默认作为外部接口数据进入，不直接写标准 DB。",),
    ),
    PlanNode.DISTURBANCE_RESPONSE: PlanNodeContract(
        node=PlanNode.DISTURBANCE_RESPONSE,
        business_view="扰动响应",
        role="识别插单、缺料、设备异常等扰动，并生成局部/全局重构建议。",
        standard_objects=("disturbance_event", "plan_bias", "boundary_payload"),
        primary_inputs=("plan_bias", "event_stream", "marginal_boundary"),
        produced_biases=(
            PlanBiasType.EMERGENCY_TASK,
            PlanBiasType.EXECUTION_DEVIATION,
        ),
        downstream_nodes=(
            PlanNode.MASTER_PRODUCTION_PLAN,
            PlanNode.PRODUCTION_SCHEDULING,
        ),
        notes=("复杂协同、共识和平衡判定后续由 marginal_control 扩展。",),
    ),
    PlanNode.OBJECTIVE_SYSTEM: PlanNodeContract(
        node=PlanNode.OBJECTIVE_SYSTEM,
        business_view="目标系统",
        role="托管业务目标、目标模板、权重治理和 GOCK objective material 审计。",
        standard_objects=("objective_term", "objective_weight", "objective_audit"),
        primary_inputs=("plan_bias", "objective_policy", "engine_objective_terms"),
        produced_biases=(PlanBiasType.OBJECTIVE_AUDIT_GAP,),
        downstream_nodes=(PlanNode.MASTER_PRODUCTION_PLAN,),
        notes=("目标命名和业务语义以后续 objective_system 定义为准。",),
    ),
    PlanNode.MARGINAL_CONTROL: PlanNodeContract(
        node=PlanNode.MARGINAL_CONTROL,
        business_view="边缘控制",
        role="承接瓶颈、边界、共识和平衡判定，形成后续行为控制载荷。",
        standard_objects=("margin", "boundary", "consensus", "bottleneck", "balance"),
        primary_inputs=("plan_bias", "boundary_policy", "consensus_fragments"),
        produced_biases=(
            PlanBiasType.CAPACITY_BOTTLENECK,
            PlanBiasType.LOAD_IMBALANCE,
            PlanBiasType.EXECUTION_DEVIATION,
        ),
        downstream_nodes=(
            PlanNode.OBJECTIVE_SYSTEM,
            PlanNode.MASTER_PRODUCTION_PLAN,
        ),
        notes=("Margin/Boundary 属于控制层语义，不等同于 solver lower/upper。",),
    ),
}


def get_plan_node_contract(node: PlanNode | str) -> PlanNodeContract:
    """Return the contract for a planning-system node."""

    return DEFAULT_PLAN_NODE_CONTRACTS[normalize_plan_node(node)]


def list_plan_node_contracts() -> list[PlanNodeContract]:
    """Return all built-in plan-node contracts in stable order."""

    return [
        DEFAULT_PLAN_NODE_CONTRACTS[node]
        for node in DEFAULT_PLAN_NODE_CONTRACTS
    ]


def contracts_summary() -> dict[str, Any]:
    """Return JSON-safe plan-node contract summary."""

    return {
        "schema": "DecisioCore.planning_system.contracts.v1",
        "contract_count": len(DEFAULT_PLAN_NODE_CONTRACTS),
        "nodes": [
            contract.to_dict()
            for contract in list_plan_node_contracts()
        ],
    }
