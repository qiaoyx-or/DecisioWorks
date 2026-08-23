# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Compatibility facade for standard action contracts."""
# Keep this file as a stable import surface for older integrations.
# New behavior should be implemented in the underlying core packages.

# Core action state and standard action identifiers.
from core.context import DecisionContext
from core.result import (
    ActionResult,
    ActionStatus
)
from core.types import StandardActionType
# Public exception types raised by action execution and capability lookup.
from core.exceptions import (
    ActionExecutionError,
    CapabilityNotFoundError,
    CapabilityInvokeError
)
# Registries and action protocol bind standard actions to capability handlers.
from registry.capability import (
    CapabilityEntry,
    CapabilityRegistry,
    CapabilityHandler
)
from registry.action import ActionRegistry
from actions.base import IActionBase
# Audit and logging helpers are kept here for API compatibility.
from audit.auditor import Auditor
from audit.logging import logger, setup_logger

# Only names listed here are part of this compatibility facade.
__all__ = [
    "DecisionContext", "ActionResult", "ActionStatus", "StandardActionType",
    "ActionExecutionError", "CapabilityNotFoundError", "CapabilityInvokeError",
    "CapabilityEntry", "CapabilityRegistry", "CapabilityHandler", "ActionRegistry",
    "IActionBase", "Auditor", "logger", "setup_logger",
]
