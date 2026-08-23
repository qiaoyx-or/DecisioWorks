# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Sequential pipeline executor for standard action chains."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from core.context import DecisionContext
from core.result import (
    ActionResult,
    ActionStatus
)
from core.types import StandardActionType
from authorization_errors import authorization_error_metadata
from registry.action import ActionRegistry


class PipelineExecutor:
    def __init__(self, action_registry: ActionRegistry) -> None:
        self.action_reg = action_registry
        self.on_action_start: Callable[
            [StandardActionType, DecisionContext], None
        ] | None = None
        self.on_action_end: Callable[
            [StandardActionType, ActionResult], None
        ] | None = None
        self.on_action_error: Callable[
            [StandardActionType, ActionResult], None
        ] | None = None

    def execute(
            self,
            action_chain: Sequence[StandardActionType | str],
            initial_context: DecisionContext | None = None
    ) -> DecisionContext:
        ctx = initial_context or DecisionContext()
        ctx.metadata["execution_mode"] = "pipeline"
        for action_type in self._normalize_chain(action_chain):
            if self.on_action_start:
                self.on_action_start(action_type, ctx)

            action = self.action_reg.create(action_type)
            result = action.execute(ctx)
            ctx = result.context
            if result.status == ActionStatus.FAILED:
                error_entry = {"action": action_type.value}
                error_entry.update(authorization_error_metadata(result.error))
                ctx.metadata.setdefault("errors", []).append(
                    error_entry
                )

                if self.on_action_error:
                    self.on_action_error(action_type, result)

                break

            if self.on_action_end:
                self.on_action_end(action_type, result)

        return ctx

    def _normalize_chain(
            self,
            action_chain: Sequence[StandardActionType | str]
    ) -> list[StandardActionType]:
        if isinstance(action_chain, str):
            raise TypeError(
                "Pipeline expects a sequence of StandardActionType, not a pipeline name string"
            )

        return [
            item if isinstance(
                item, StandardActionType
            ) else StandardActionType(item) for item in action_chain
        ]
