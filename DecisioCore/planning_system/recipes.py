# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Recipe helpers for planning-system demos and agent workflows."""

from __future__ import annotations

from typing import Any, Iterable

from .contracts import get_plan_node_contract
from .models import PlanNode


DEFAULT_BUSINESS_VIEWS = (
    PlanNode.MASTER_PRODUCTION_PLAN,
    PlanNode.KITTING_ANALYSIS,
    PlanNode.PROCUREMENT_LINKAGE,
    PlanNode.CAPACITY_PLANNING,
    PlanNode.PRODUCTION_SCHEDULING,
    PlanNode.INVENTORY_REPLENISHMENT,
    PlanNode.DISTURBANCE_RESPONSE,
)


def planning_system_recipe_outline(
        *,
        scene_id: str = "automotive_parts_linkage_base",
        business_views: Iterable[PlanNode | str] = DEFAULT_BUSINESS_VIEWS,
) -> dict[str, Any]:
    """Return a lightweight recipe outline for the first linkage demo."""

    nodes = [PlanNode(str(node)) if not isinstance(node, PlanNode) else node
             for node in business_views]
    return {
        "schema": "DecisioCore.planning_system.recipe_outline.v1",
        "scene_id": scene_id,
        "anchor_node": PlanNode.MASTER_PRODUCTION_PLAN.value,
        "steps": [
            {
                "order": 1,
                "name": "load_business_scene",
                "description": "载入同一生产场景下的业务视图和标准数据对象。",
            },
            {
                "order": 2,
                "name": "solve_master_production_plan",
                "description": "运行 MPS，形成需求、产能和目标材料分析。",
            },
            {
                "order": 3,
                "name": "derive_plan_bias",
                "description": "从 analysis 输出反推 PlanBias，不写入标准数据库。",
            },
            {
                "order": 4,
                "name": "route_plan_signals",
                "description": "把 PlanBias 路由到采购联动、齐套、产能、排程等节点。",
            },
            {
                "order": 5,
                "name": "explain_linkage_report",
                "description": "输出数据流、约束流、影响流和反馈流解释。",
            },
        ],
        "business_views": [
            get_plan_node_contract(node).to_dict()
            for node in nodes
        ],
        "persistence_policy": (
            "PlanBias is runtime interface data. Persist it only as "
            "JSON/Markdown evidence when explicitly requested."
        ),
    }
