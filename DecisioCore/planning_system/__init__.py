# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Planning-system linkage layer for DecisioCore.

The public API intentionally stays solver-agnostic.  Use this module to
derive and route MPS-centered ``PlanBias`` signals; use
``engine_adapters`` for actual GOCK calls.
"""

from .contracts import (
    DEFAULT_PLAN_NODE_CONTRACTS,
    PlanNodeContract,
    contracts_summary,
    get_plan_node_contract,
    list_plan_node_contracts,
)
from .capability import (
    planning_system_impact_analysis,
    register_planning_system_capabilities,
    register_planning_system_capability,
)
from .feedback import (
    biases_from_operational_feedback,
    biases_from_order_item_delta,
    biases_from_planning_report,
    biases_from_scheduling_report,
    feedback_from_operational_feedback,
    feedback_from_order_item_delta,
    feedback_from_planning_report,
    feedback_from_scheduling_report,
)
from .impact import summarize_bias_impact
from .bridges import (
    bridge_payload_from_report,
    objective_adjustments_from_biases,
    marginal_control_payload_from_biases,
)
from .release import (
    PlanReleasePackage,
    ReleasedTask,
    ReleaseValidationReport,
    SchedulingInputView,
    SchedulingRecipeBinding,
    build_next_release_policy_from_scheduling_feedback,
    build_release_policy_candidates_from_scheduling_feedback,
    build_release_package,
    build_release_outputs_from_context,
    build_scheduling_input_view,
    build_scheduling_recipe_binding,
    validate_scheduling_semantic_consistency,
)
from .models import (
    PlanBias,
    PlanBiasType,
    PlanFeedback,
    PlanLinkageReport,
    PlanNode,
    PlanSeverity,
    PlanSignal,
    PlanSignalType,
)
from .recipes import planning_system_recipe_outline
from .reports import (
    build_linkage_report_from_planning_report,
    linkage_report_to_dict,
)
from .router import PlanningSystemRouter

__all__ = [
    "DEFAULT_PLAN_NODE_CONTRACTS",
    "PlanNodeContract",
    "contracts_summary",
    "get_plan_node_contract",
    "list_plan_node_contracts",
    "planning_system_impact_analysis",
    "register_planning_system_capabilities",
    "register_planning_system_capability",
    "biases_from_operational_feedback",
    "biases_from_order_item_delta",
    "biases_from_planning_report",
    "biases_from_scheduling_report",
    "feedback_from_operational_feedback",
    "feedback_from_order_item_delta",
    "feedback_from_planning_report",
    "feedback_from_scheduling_report",
    "summarize_bias_impact",
    "bridge_payload_from_report",
    "objective_adjustments_from_biases",
    "marginal_control_payload_from_biases",
    "PlanReleasePackage",
    "ReleasedTask",
    "ReleaseValidationReport",
    "SchedulingInputView",
    "SchedulingRecipeBinding",
    "build_next_release_policy_from_scheduling_feedback",
    "build_release_policy_candidates_from_scheduling_feedback",
    "build_release_package",
    "build_release_outputs_from_context",
    "build_scheduling_input_view",
    "build_scheduling_recipe_binding",
    "validate_scheduling_semantic_consistency",
    "PlanBias",
    "PlanBiasType",
    "PlanFeedback",
    "PlanLinkageReport",
    "PlanNode",
    "PlanSeverity",
    "PlanSignal",
    "PlanSignalType",
    "planning_system_recipe_outline",
    "build_linkage_report_from_planning_report",
    "linkage_report_to_dict",
    "PlanningSystemRouter",
]
