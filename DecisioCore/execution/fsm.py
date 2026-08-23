# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Finite-state executor for ordered state transition flows."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from authorization_errors import authorization_error_metadata
from core.context import DecisionContext
from core.types import StandardActionType
from execution.pipeline import PipelineExecutor

Transition = tuple[
    Callable[[DecisionContext], bool],
    str,
    Sequence[StandardActionType | str] | None
]


class FsmExecutor:
    def __init__(self, pipeline_executor: PipelineExecutor) -> None:
        self.pipeline = pipeline_executor

    def execute(
            self,
            fsm_spec: dict[str, list[Transition]],
            start_state: str,
            initial_context: DecisionContext | None = None,
            *,
            max_steps: int = 20
    ) -> DecisionContext:

        ctx = initial_context or DecisionContext()
        ctx.metadata["execution_mode"] = "fsm"
        ctx.metadata["fsm_trace"] = []
        current_state = start_state
        for _ in range(max_steps):
            transition_triggered = False

            for condition, next_state, pipeline in fsm_spec.get(
                    current_state, []
            ):
                try:
                    matched = condition(ctx)
                except Exception as exc:
                    error_entry = {"state": current_state}
                    error_entry.update(authorization_error_metadata(exc))
                    ctx.metadata.setdefault("errors", []).append(
                        error_entry
                    )
                    matched = False

                if not matched:
                    continue

                ctx.metadata["fsm_trace"].append({
                    "from": current_state,
                    "to": next_state,
                    "pipeline": [
                        str(
                            item.value if isinstance(
                                item, StandardActionType
                            ) else item
                        ) for item in pipeline
                    ] if pipeline else [],
                })

                current_state = next_state
                transition_triggered = True
                if pipeline:
                    ctx = self.pipeline.execute(pipeline, ctx)
                break

            if not transition_triggered:
                break

        ctx.metadata["fsm_final_state"] = current_state
        return ctx
