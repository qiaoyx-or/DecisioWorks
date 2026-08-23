# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""
DecisioCore public package exports for the production decision capability layer.
"""

__version__ = "1.2.1"
__license_name__ = "DecisioCore Source-Available Evaluation & Integration License"
__license_notice__ = (
    "DecisioCore source is visible for evaluation, verification, and "
    "integration testing. It is not open-source software. Commercial "
    "deployment, resale, SaaS operation, competitive reuse, redistribution, "
    "or protected capability use requires separate written authorization."
)

from core.context import DecisionContext
from core.result import (
    ActionResult,
    ActionStatus
)
from core.types import StandardActionType
from registry.capability import (
    CapabilityEntry,
    CapabilityRegistry,
    CapabilityHandler
)
from registry.action import ActionRegistry
from actions.base import IActionBase
from actions.standard import register_standard_actions
from audit.auditor import Auditor
from execution.engine import (
    ExecutionEngine,
    create_standard_engine
)
from execution.merge import ContextMerger
from capabilities.data_acquisition import (
    business_data_acquisition_loader,
    register_business_data_acquisition
)

__all__ = [
    "DecisionContext", "ActionResult", "ActionStatus", "StandardActionType",
    "CapabilityEntry", "CapabilityRegistry", "CapabilityHandler", "ActionRegistry",
    "IActionBase", "register_standard_actions", "Auditor", "ExecutionEngine",
    "create_standard_engine", "ContextMerger",
    "__version__", "__license_name__", "__license_notice__",
]
