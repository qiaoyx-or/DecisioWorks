# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""
Domain exceptions raised by DecisioCore registries and execution components.
"""

class DecisionEngineError(Exception):
    """Base exception for the decision engine toolkit."""
# class DecisionEngineError(Exception):
#     """Base exception for the decision engine toolkit."""
#     def __init__(self, message: str, context_id: str = None):
#         super().__init__(message)
#         self.context_id = context_id  # 绑定当前的 request_id，便于追溯数据总线


class ActionExecutionError(DecisionEngineError):
    """Raised when an action cannot be executed."""


class CapabilityNotFoundError(ActionExecutionError):
    """Raised when a named capability is not registered or enabled."""


class CapabilityInvokeError(ActionExecutionError):
    """Raised when a capability handler fails."""


class DagValidationError(DecisionEngineError):
    """Raised when a DAG specification is invalid."""
