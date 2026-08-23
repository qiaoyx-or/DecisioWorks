# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Action result objects shared by all standard action handlers."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from .context import DecisionContext


# ==============================================================================
# Execution State
# ==============================================================================
class ActionStatus(Enum):
    OK = "ok"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(frozen=True)
class ActionResult:
    """Uniform action and capability result.

    An immutable data class designed to prevent accidental modifications to the
    context during execution, thereby enhancing audit credibility and traceability.

    This architecture explicitly rejects the anti-pattern of relying on exception
    handling for standard control flow. In industrial-grade systems, raising
    exceptions is computationally expensive and inherently difficult to trace.

    By encapsulating `status`, `output`, `error`, and `metrics` within a unified
    `ActionResult`, this design enforces defensive programming. This allows the
    upper-level orchestration engine to execute graceful circuit-breaking or
    degradation strategies.
    """

    status: ActionStatus
    context: DecisionContext
    output: dict[str, Any] | None = None
    error: str | None = None
    metrics: dict[str, float | int] = field(default_factory=dict)

    @classmethod
    def ok(
            cls,
            context: DecisionContext,
            *,
            output=None, metrics=None
    ) -> "ActionResult":
        return cls(
            ActionStatus.OK,
            context,
            output=output,
            metrics=metrics or {}
        )

    @classmethod
    def failed(
            cls,
            context: DecisionContext, error: str
    ) -> "ActionResult":
        return cls(ActionStatus.FAILED, context, error=error)

    @classmethod
    def skipped(
            cls,
            context: DecisionContext, reason: str | None = None
    ) -> "ActionResult":
        return cls(ActionStatus.SKIPPED, context, error=reason)
