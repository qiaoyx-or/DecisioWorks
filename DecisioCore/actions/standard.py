# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""
Standard action implementations that bind action types to
capability registry handlers.
"""

from __future__ import annotations

from core.context import DecisionContext
from core.result import ActionResult
from core.types import StandardActionType
from registry.action import ActionRegistry
from .base import IActionBase

STANDARD_CAPABILITY_MAP: dict[StandardActionType, str] = {
    action_type: action_type.value for action_type in StandardActionType
}


class CapabilityAction(IActionBase):
    """Standard action that delegates all work to a named capability."""

    capability_name: str = ""

    def _run(self, context: DecisionContext) -> ActionResult:
        params = self.config.get("params", {})
        result, entry = self.cap_reg.invoke(
            self.capability_name, context, params
        )
        result.context.metadata.setdefault("capability_history", []).append({
            "action": self.action_type.value,
            "capability": entry.name,
            "version": entry.version,
            "status": result.status.value,
        })

        return result


def register_standard_actions(
        action_registry: ActionRegistry,
        capability_map: dict[StandardActionType, str] | None = None
) -> None:
    mapping = capability_map or STANDARD_CAPABILITY_MAP

    for action_type, capability_name in mapping.items():

        cls_name = "Auto" + "".join(
            part.title() for part in action_type.value.split("_")
        ) + "Action"

        action_cls = type(
            cls_name,
            (CapabilityAction,),
            {"capability_name": capability_name}
        )

        action_registry.register(action_type)(action_cls)
