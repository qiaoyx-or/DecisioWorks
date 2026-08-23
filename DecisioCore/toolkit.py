# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Compatibility facade for the refactored execution toolkit."""
# This is the high-level entry point used by demos and external callers.
# Keep it thin: import, assemble, and re-export stable public APIs only.

# Core contracts shared by every decision workflow.
from core.context import DecisionContext
from core.result import (
    ActionResult,
    ActionStatus
)
from core.types import StandardActionType
# Public error types for execution, capability, and DAG failures.
from core.exceptions import (
    DecisionEngineError,
    ActionExecutionError,
    CapabilityNotFoundError,
    CapabilityInvokeError,
    DagValidationError
)
# Capability and action registries form the standard action dispatch layer.
from registry.capability import (
    CapabilityEntry,
    CapabilityRegistry,
    CapabilityHandler
)
from registry.action import ActionRegistry
from actions.base import IActionBase
from actions.standard import (
    CapabilityAction,
    register_standard_actions
)
# Execution tracing and logging utilities.
from audit.auditor import Auditor
from audit.logging import (
    logger,
    setup_logger
)
# Engine creation and context merge helpers for pipeline execution.
from execution.engine import (
    ExecutionEngine,
    create_standard_engine
)
from execution.merge import ContextMerger
# Built-in capability registration functions exposed as the default toolkit.
from capabilities.data_acquisition import (
    business_data_acquisition_loader,
    register_business_data_acquisition
)
from capabilities.marginalization import (
    register_marginal_control_capabilities,
    register_marginalization_capabilities
)
from capabilities.objective_system import register_objective_system_capability
from capabilities.planning_system import register_planning_system_capabilities
from capabilities.production import register_production_capabilities
# Design-aligned analytical primitives for direct advanced use.
from core.marginalization import (
    MarginalizationReport,
    BoundaryExchange
)
from core.objective_system import (
    ObjectiveSystem,
    ObjectiveTerm
)
from marginal_control import (
    Boundary,
    BoundaryConstraint,
    ConsensusManager,
    Margin,
    MarginalEngine,
    SpaceControl
)
from objective_system import (
    DecisionElement,
    DecisionFactor,
    DecisionFactorManager,
    SolverPayload
)

# Explicitly define the public toolkit surface for predictable imports.
__all__ = [
    "DecisionContext", "ActionResult", "ActionStatus", "StandardActionType",
    "DecisionEngineError", "ActionExecutionError", "CapabilityNotFoundError",
    "CapabilityInvokeError", "DagValidationError", "CapabilityEntry", "CapabilityRegistry",
    "CapabilityHandler", "ActionRegistry", "IActionBase", "CapabilityAction",
    "register_standard_actions", "Auditor", "logger", "setup_logger",
    "ExecutionEngine", "create_standard_engine", "ContextMerger",
    "business_data_acquisition_loader", "register_business_data_acquisition",
    "register_marginal_control_capabilities", "register_marginalization_capabilities",
    "register_objective_system_capability", "register_planning_system_capabilities",
    "register_production_capabilities",
    "MarginalizationReport", "BoundaryExchange", "ObjectiveSystem", "ObjectiveTerm",
    "Boundary", "BoundaryConstraint", "ConsensusManager", "DecisionElement",
    "DecisionFactor", "DecisionFactorManager", "Margin", "MarginalEngine", "SolverPayload",
    "SpaceControl",
]
