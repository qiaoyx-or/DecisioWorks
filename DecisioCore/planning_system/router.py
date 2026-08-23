# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""MPS-centered routing for planning-system PlanBias objects."""

from __future__ import annotations

from typing import Any, Iterable

from .contracts import get_plan_node_contract
from .models import (
    PlanBias,
    PlanBiasType,
    PlanFeedback,
    PlanLinkageReport,
    PlanNode,
    PlanSignal,
    PlanSignalType,
    normalize_plan_node,
)


ROUTING_RULES: dict[PlanBiasType, tuple[tuple[PlanNode, PlanSignalType, str, str], ...]] = {
    PlanBiasType.DEMAND_CHANGE: (
        (
            PlanNode.MASTER_PRODUCTION_PLAN,
            PlanSignalType.DATA_FLOW,
            "订单增删改单作为 order_item delta 进入 MPS，重构需求视图和滚动计划基准。",
            "不要直接改写局部排程；先由 MPS 重新评估需求、齐套、产能和释放节奏。",
        ),
        (
            PlanNode.KITTING_ANALYSIS,
            PlanSignalType.CONSTRAINT_FLOW,
            "订单变化需要同步复核物料齐套和可生产任务。",
            "按新需求视图检查 BOM、库存、来料和替代料策略。",
        ),
        (
            PlanNode.CAPACITY_PLANNING,
            PlanSignalType.IMPACT_FLOW,
            "订单变化可能改变负荷峰值、瓶颈工作中心和产能窗口。",
            "复核 workload、idletime、班制和产能扩展策略。",
        ),
        (
            PlanNode.PRODUCTION_SCHEDULING,
            PlanSignalType.ACTION_HINT,
            "订单变化只有在 MPS 释放后才进入局部排程。",
            "排程层消费 release package，不直接消费原始 order_item delta。",
        ),
    ),
    PlanBiasType.DEMAND_COMMITMENT_RISK: (
        (
            PlanNode.DEMAND_PLANNING,
            PlanSignalType.FEEDBACK_FLOW,
            "需求承诺风险回到需求计划，复核交付窗口、订单筛选和承诺策略。",
            "结合 fulfilment_rate / final_shortage 调整需求承诺或滚动计划边界。",
        ),
        (
            PlanNode.KITTING_ANALYSIS,
            PlanSignalType.CONSTRAINT_FLOW,
            "需求承诺风险需要同步检查物料齐套是否限制可生产任务。",
            "用 ingredient / kitting_information 验证短缺是否来自物料可用性。",
        ),
        (
            PlanNode.PROCUREMENT_LINKAGE,
            PlanSignalType.DATA_FLOW,
            "向采购侧输出需求承诺风险和可能的来料优先级。",
            "确认来料计划、替代料策略和外部采购系统反馈。",
        ),
        (
            PlanNode.CAPACITY_PLANNING,
            PlanSignalType.IMPACT_FLOW,
            "需求承诺风险需要复核产能边界和负荷峰值。",
            "检查瓶颈工作中心、加班、换班制或产能扩展策略。",
        ),
    ),
    PlanBiasType.DEMAND_SHORTAGE: (
        (
            PlanNode.KITTING_ANALYSIS,
            PlanSignalType.CONSTRAINT_FLOW,
            "检查物料齐套条件是否导致 MPS 欠产。",
            "基于 ingredient / kitting_information 做齐套缺口分析。",
        ),
        (
            PlanNode.PROCUREMENT_LINKAGE,
            PlanSignalType.DATA_FLOW,
            "向采购侧输出物料需求和齐套缺口提示。",
            "确认在途、来料计划和外部采购策略，不在 DecisioWorks 内制定采购单。",
        ),
        (
            PlanNode.CAPACITY_PLANNING,
            PlanSignalType.IMPACT_FLOW,
            "评估欠产是否由产能不足或产能结构不匹配引起。",
            "检查 workload / idletime / capacity profile，并形成产能调整建议。",
        ),
        (
            PlanNode.PRODUCTION_SCHEDULING,
            PlanSignalType.ACTION_HINT,
            "把短缺相关任务作为作业释放或紧急任务候选。",
            "在排程层只处理已齐套、已释放的局部精确任务。",
        ),
    ),
    PlanBiasType.CUMULATIVE_SHORTAGE: (
        (
            PlanNode.KITTING_ANALYSIS,
            PlanSignalType.CONSTRAINT_FLOW,
            "检查阶段性欠产对齐套节奏和交付承诺的影响。",
            "对短期缺口做齐套优先策略评估。",
        ),
        (
            PlanNode.CAPACITY_PLANNING,
            PlanSignalType.IMPACT_FLOW,
            "评估阶段性负荷峰值与产能偏差。",
            "检查是否需要加班、换班制或瓶颈产能调整。",
        ),
        (
            PlanNode.PRODUCTION_SCHEDULING,
            PlanSignalType.ACTION_HINT,
            "根据阶段性欠产生成释放节奏或局部重排提示。",
            "优先处理交期风险最高的已释放任务。",
        ),
    ),
    PlanBiasType.DEMAND_SURPLUS: (
        (
            PlanNode.INVENTORY_REPLENISHMENT,
            PlanSignalType.FEEDBACK_FLOW,
            "最终盈余需要进入库存和补货策略判断。",
            "检查安全库存、库存容量和补货节奏。",
        ),
        (
            PlanNode.DEMAND_PLANNING,
            PlanSignalType.FEEDBACK_FLOW,
            "产出盈余可反向影响需求承诺或订单筛选。",
            "复核需求预测、订单承诺和生产波动解释。",
        ),
    ),
    PlanBiasType.INVENTORY_PRESSURE: (
        (
            PlanNode.INVENTORY_REPLENISHMENT,
            PlanSignalType.IMPACT_FLOW,
            "库存压力进入补货、库容和安全库存策略复核。",
            "检查库存容量、出库节奏和安全库存，避免提前生产形成库存风险。",
        ),
        (
            PlanNode.DEMAND_PLANNING,
            PlanSignalType.FEEDBACK_FLOW,
            "库存压力可反向影响需求承诺和订单筛选。",
            "复核需求节奏、订单优先级和客户承诺窗口。",
        ),
        (
            PlanNode.CAPACITY_PLANNING,
            PlanSignalType.IMPACT_FLOW,
            "提前生产可能占用后续产能窗口。",
            "检查前置负荷是否影响后续周期产能平衡。",
        ),
    ),
    PlanBiasType.CUMULATIVE_SURPLUS: (
        (
            PlanNode.INVENTORY_REPLENISHMENT,
            PlanSignalType.FEEDBACK_FLOW,
            "阶段性提前生产可作为库存缓冲或补货策略信号。",
            "评估库存水位、出库计划和安全库存。",
        ),
        (
            PlanNode.CAPACITY_PLANNING,
            PlanSignalType.IMPACT_FLOW,
            "提前生产可能意味着产能前置占用。",
            "复核负荷平衡，避免后续周期产能被提前消耗。",
        ),
    ),
    PlanBiasType.CAPACITY_BOTTLENECK: (
        (
            PlanNode.CAPACITY_PLANNING,
            PlanSignalType.IMPACT_FLOW,
            "瓶颈产能信号进入产能规划，判断是否需要扩容、加班或班制调整。",
            "结合 workload / idletime / minimum_idle_capacity 定位瓶颈资源。",
        ),
        (
            PlanNode.PRODUCTION_SCHEDULING,
            PlanSignalType.ACTION_HINT,
            "瓶颈产能会影响 MPS 向作业计划释放任务的节奏。",
            "在排程层优先处理已齐套且瓶颈敏感的局部任务。",
        ),
        (
            PlanNode.MARGINAL_CONTROL,
            PlanSignalType.IMPACT_FLOW,
            "瓶颈信号可进入边缘控制，用于后续平衡和行为控制。",
            "生成可复核的 boundary / bottleneck 候选，不直接改写求解器。",
        ),
    ),
    PlanBiasType.CAPACITY_OVERLOAD: (
        (
            PlanNode.CAPACITY_PLANNING,
            PlanSignalType.IMPACT_FLOW,
            "MPS 负荷超过可用产能，优先进入产能规划。",
            "检查产能扩展、加班、班制调整或瓶颈资源。",
        ),
        (
            PlanNode.PRODUCTION_SCHEDULING,
            PlanSignalType.ACTION_HINT,
            "产能超载可触发局部重排或释放任务降载。",
            "在排程层调整局部顺序或减少同周期拥堵。",
        ),
    ),
    PlanBiasType.LOAD_IMBALANCE: (
        (
            PlanNode.CAPACITY_PLANNING,
            PlanSignalType.IMPACT_FLOW,
            "负荷不平衡进入产能配置复核。",
            "检查负荷前置、产能空闲和跨周期平衡策略。",
        ),
        (
            PlanNode.INVENTORY_REPLENISHMENT,
            PlanSignalType.IMPACT_FLOW,
            "空闲产能可转化为库存补货或安全库存恢复机会。",
            "结合库存容量和出库节奏判断是否补货。",
        ),
        (
            PlanNode.DEMAND_PLANNING,
            PlanSignalType.FEEDBACK_FLOW,
            "负荷不足可反向影响需求承诺或订单筛选。",
            "评估是否前置需求、追加订单或调整承诺窗口。",
        ),
    ),
    PlanBiasType.CAPACITY_IDLE: (
        (
            PlanNode.DEMAND_PLANNING,
            PlanSignalType.FEEDBACK_FLOW,
            "产能利用率偏低可反向影响需求承诺或订单筛选。",
            "评估是否前置需求、追加订单或调整承诺窗口。",
        ),
        (
            PlanNode.INVENTORY_REPLENISHMENT,
            PlanSignalType.IMPACT_FLOW,
            "空闲产能可用于库存补货或安全库存恢复。",
            "检查库存容量、出库节奏和补货优先级。",
        ),
    ),
    PlanBiasType.KITTING_RISK: (
        (
            PlanNode.KITTING_ANALYSIS,
            PlanSignalType.CONSTRAINT_FLOW,
            "齐套风险进入物料可用性复核。",
            "检查 ingredient、kitting_information 和替代料策略。",
        ),
        (
            PlanNode.PROCUREMENT_LINKAGE,
            PlanSignalType.DATA_FLOW,
            "齐套风险向采购侧输出来料和替代料提示。",
            "确认在途、来料计划和采购优先级。",
        ),
    ),
    PlanBiasType.MATERIAL_GAP: (
        (
            PlanNode.PROCUREMENT_LINKAGE,
            PlanSignalType.DATA_FLOW,
            "物料缺口进入采购联动策略。",
            "确认来料计划、替代料和外部采购系统反馈。",
        ),
        (
            PlanNode.KITTING_ANALYSIS,
            PlanSignalType.CONSTRAINT_FLOW,
            "物料缺口需要回到齐套分析复核。",
            "按 BOM 和可用库存计算可生产任务。",
        ),
        (
            PlanNode.MASTER_PRODUCTION_PLAN,
            PlanSignalType.FEEDBACK_FLOW,
            "物料缺口反向影响 MPS 可执行任务。",
            "滚动更新可生产任务和计划承诺。",
        ),
    ),
    PlanBiasType.MATERIAL_SHORTAGE: (
        (
            PlanNode.PROCUREMENT_LINKAGE,
            PlanSignalType.DATA_FLOW,
            "物料缺口进入采购联动策略。",
            "确认来料计划、替代料和外部采购系统反馈。",
        ),
        (
            PlanNode.MASTER_PRODUCTION_PLAN,
            PlanSignalType.FEEDBACK_FLOW,
            "物料缺口反向影响 MPS 可执行任务。",
            "滚动更新可生产任务和计划承诺。",
        ),
    ),
    PlanBiasType.EMERGENCY_TASK: (
        (
            PlanNode.MASTER_PRODUCTION_PLAN,
            PlanSignalType.FEEDBACK_FLOW,
            "紧急插单先回到 MPS 中心重算，判断需求承诺、齐套、产能和释放窗口。",
            "将 order_item delta 纳入 MPS 滚动计划，而不是直接塞入局部排程。",
        ),
        (
            PlanNode.PRODUCTION_SCHEDULING,
            PlanSignalType.ACTION_HINT,
            "局部排程只处理 MPS 释放后的紧急任务包。",
            "通过 release_policy 的 emergency_insertion 候选控制下发范围和优先级。",
        ),
        (
            PlanNode.DEMAND_PLANNING,
            PlanSignalType.FEEDBACK_FLOW,
            "紧急任务会影响订单承诺和优先级策略。",
            "复核客户承诺、订单筛选、冻结窗口和交付风险。",
        ),
        (
            PlanNode.CAPACITY_PLANNING,
            PlanSignalType.IMPACT_FLOW,
            "紧急任务会挤占近期产能窗口。",
            "评估瓶颈工作中心、加班、换班制和释放节奏。",
        ),
        (
            PlanNode.OBJECTIVE_SYSTEM,
            PlanSignalType.FEEDBACK_FLOW,
            "紧急任务可进入目标系统，形成需求优先级和交付承诺权重候选。",
            "由 objective_system 统一治理目标权重，不在 planning_system 中直接改目标。",
        ),
        (
            PlanNode.MARGINAL_CONTROL,
            PlanSignalType.IMPACT_FLOW,
            "紧急任务可进入边缘控制，形成优先释放、边界和共识候选。",
            "由 marginal_control 评估边界、瓶颈和平衡，不在局部排程中吞掉矛盾。",
        ),
    ),
    PlanBiasType.RELEASE_CANDIDATE: (
        (
            PlanNode.PRODUCTION_SCHEDULING,
            PlanSignalType.ACTION_HINT,
            "MPS 产出形成作业计划释放候选。",
            "将已齐套、已释放的任务交给 scheduling 做局部精确排程。",
        ),
    ),
    PlanBiasType.SCHEDULE_FEEDBACK: (
        (
            PlanNode.MASTER_PRODUCTION_PLAN,
            PlanSignalType.FEEDBACK_FLOW,
            "作业计划反馈回到 MPS，影响下一轮滚动计划与释放节奏。",
            "复核释放任务、延期任务、冻结窗口和下一轮 MPS 偏差。",
        ),
        (
            PlanNode.CAPACITY_PLANNING,
            PlanSignalType.IMPACT_FLOW,
            "切换代价和局部排程压力可进入产能规划复核。",
            "检查瓶颈资源、班制、循环产能和局部负荷平衡。",
        ),
        (
            PlanNode.OBJECTIVE_SYSTEM,
            PlanSignalType.FEEDBACK_FLOW,
            "排程目标材料反馈到 objective_system，复核业务偏好与权重治理。",
            "检查切换目标项、权重组合和目标材料审计结果。",
        ),
        (
            PlanNode.MARGINAL_CONTROL,
            PlanSignalType.IMPACT_FLOW,
            "排程反馈可进入边缘控制，用于局部边界、瓶颈和平衡判定。",
            "把切换压力表达为可复核的 boundary / bottleneck / balance 候选。",
        ),
        (
            PlanNode.PRODUCTION_EXECUTION,
            PlanSignalType.FEEDBACK_FLOW,
            "作业计划反馈可进入执行侧复核。",
            "确认现场实际状态、设备占用和异常事件。",
        ),
    ),
    PlanBiasType.EXECUTION_DEVIATION: (
        (
            PlanNode.MASTER_PRODUCTION_PLAN,
            PlanSignalType.FEEDBACK_FLOW,
            "执行偏差回传 MPS，触发滚动计划或局部重构。",
            "更新实际产出、未完成任务和下一轮计划基准。",
        ),
        (
            PlanNode.DISTURBANCE_RESPONSE,
            PlanSignalType.IMPACT_FLOW,
            "执行偏差可作为扰动事件入口。",
            "判断是否需要局部调整或协同重构。",
        ),
    ),
    PlanBiasType.OBJECTIVE_AUDIT_GAP: (
        (
            PlanNode.OBJECTIVE_SYSTEM,
            PlanSignalType.FEEDBACK_FLOW,
            "目标材料审计异常进入 objective_system 复核。",
            "检查目标模板、权重治理和 GOCK material 映射。",
        ),
    ),
}


class PlanningSystemRouter:
    """Route PlanBias objects around the MPS anchor node."""

    def __init__(self, anchor_node: PlanNode | str = PlanNode.MASTER_PRODUCTION_PLAN):
        self.anchor_node = normalize_plan_node(anchor_node)

    def route_biases(self, biases: Iterable[PlanBias]) -> list[PlanSignal]:
        """Convert PlanBias objects into routed PlanSignal objects."""

        signals: list[PlanSignal] = []
        seen: set[tuple[str, str, str]] = set()
        for bias in biases:
            bias = PlanBias.from_config(bias)
            rules = ROUTING_RULES.get(bias.bias_type, ())
            if bias.candidate_targets:
                allowed_targets = set(bias.candidate_targets)
                rules = tuple(
                    rule for rule in rules if rule[0] in allowed_targets
                ) or rules

            for target, signal_type, description, action in rules:
                key = (bias.id, target.value, signal_type.value)
                if key in seen:
                    continue
                seen.add(key)
                contract = get_plan_node_contract(target)
                signals.append(
                    PlanSignal(
                        id=f"{bias.id}->{target.value}",
                        source_node=bias.source_node,
                        target_node=target,
                        signal_type=signal_type,
                        description=description,
                        bias_ids=(bias.id,),
                        standard_objects=contract.standard_objects,
                        recommended_action=action,
                        metrics=dict(bias.metrics),
                        metadata={
                            "bias_type": bias.bias_type.value,
                            "severity": bias.severity.value,
                            "flow_label": signal_type.value,
                            "source_bias_description": bias.description,
                        },
                    )
                )

        return signals

    def build_report(
            self,
            feedback: PlanFeedback | None = None,
            *,
            biases: Iterable[PlanBias] | None = None,
            report_id: str = "planning_system.linkage_report",
            metadata: dict[str, Any] | None = None,
    ) -> PlanLinkageReport:
        """Build a linkage report from feedback and optional extra biases."""

        incoming = []
        if feedback is not None:
            incoming.extend(feedback.biases)
        incoming.extend(PlanBias.from_config(bias) for bias in (biases or ()))
        signals = self.route_biases(incoming)
        affected = tuple(
            sorted(
                {signal.target_node for signal in signals},
                key=lambda item: item.value,
            )
        )
        return PlanLinkageReport(
            id=report_id,
            anchor_node=self.anchor_node,
            feedback=feedback,
            incoming_biases=tuple(incoming),
            generated_signals=tuple(signals),
            affected_nodes=affected,
            recommended_next_steps=tuple(recommended_next_steps(signals)),
            metadata=dict(metadata or {}),
        )


def recommended_next_steps(signals: Iterable[PlanSignal]) -> list[str]:
    """Generate stable next-step hints grouped by target node."""

    grouped: dict[PlanNode, list[PlanSignal]] = {}
    for signal in signals:
        grouped.setdefault(signal.target_node, []).append(signal)

    steps = []
    for node in sorted(grouped, key=lambda item: item.value):
        contract = get_plan_node_contract(node)
        actions = [
            signal.recommended_action for signal in grouped[node]
            if signal.recommended_action
        ]
        if actions:
            steps.append(f"{contract.business_view}: {actions[0]}")
        else:
            steps.append(f"{contract.business_view}: 复核联动信号。")
    return steps
