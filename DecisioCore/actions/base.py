# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""
Base action protocol used by the execution layer to invoke registered capabilities.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any

from audit.auditor import Auditor
from audit.logging import logger
from core.context import DecisionContext
from core.exceptions import ActionExecutionError
from core.result import (
    ActionResult,
    ActionStatus
)
from core.types import StandardActionType
from registry.capability import CapabilityRegistry


class IActionBase(ABC):
    """Base class for all standard actions."""

    action_type: StandardActionType
    version: str = "v1.0"       # The version of the action.

    def __init__(
            self,
            capability_registry: CapabilityRegistry,
            auditor: Auditor | None = None,
            config: dict[str, Any] | None = None
    ) -> None:
        self.cap_reg = capability_registry  # Inject capability registry center
        self.auditor = auditor              # Injected auditor for traceability
        self.config = config or {}

    def execute(self, context: DecisionContext) -> ActionResult:
        """Standard execution entry point for the Action Layer.

        This is the unified method invoked by the Business Orchestration Layer.

        Execution Flow:
        1. Clone Context: Lightweight clone of the data bus to ensure isolation.
        2. Pre-check: Validate constraints, inputs, and system prerequisites.
        3. Execute Business Logic: Invoke core capabilities and domain algorithms.
        4. Post-audit/Logging: Record runtime metrics and append execution history.
        """

        start = time.perf_counter()
        ctx = context.clone(deep=bool(self.config.get("deep_clone", False)))
        logger.info(
            "Executing action: %s | request=%s",
            self.action_type.value, ctx.request_id
        )

        try:
            self.pre_check(ctx)
            result = self._run(ctx)

            if isinstance(result, DecisionContext):
                result = ActionResult.ok(result)
            if not isinstance(result, ActionResult):
                raise TypeError(
                    "Action _run must return ActionResult or DecisionContext"
                )
        except ActionExecutionError as exc:
            result = ActionResult.failed(ctx, str(exc))
        except Exception as exc:
            logger.exception("Action failed: %s", self.action_type.value)
            result = ActionResult.failed(ctx, str(exc))

        self._post_process(result, start)

        return result

    def pre_check(self, context: DecisionContext) -> None:
        """Pre-execution validation stub.

        Subclasses can extend this method to perform input argument validation,
        permission checks, and business rule boundary constraints.
        """

        pass

    def _post_process(self, result: ActionResult, start_time: float) -> None:
        """Post-execution processing hook.

        Performs telemetry and compliance routines:
            1. Measures and records elapsed execution time and action telemetry.
            2. Commits immutable records to the auditor (audit evidence chain).
        """

        elapsed = round(time.perf_counter() - start_time, 6)
        # Update execution history in context metadata
        result.context.metadata.setdefault("action_history", []).append({
            "action": self.action_type.value,
            "version": self.version,
            "elapsed": elapsed,
            "status": result.status.value,
            "error": result.error,
        })
        result.context.history.append(
            f"{self.action_type.value} | {result.status.value} | {elapsed}s"
        )

        # Commit to secure audit trail
        if self.auditor:
            self.auditor.record({
                "request_id": result.context.request_id,
                "action": self.action_type.value,
                "version": self.version,
                "elapsed": elapsed,
                "status": result.status.value,
                "timestamp": time.time(),
            })

    @abstractmethod
    def _run(self, context: DecisionContext) -> ActionResult | DecisionContext:
        """Execute core action logic.

        Must be implemented by concrete subclasses.

        Design Pattern Enforcements:
            - Business logic algorithms MUST NOT be directly hardcoded here. Instead,
              leverage Inversion of Control (IoC) via `self.cap_reg.invoke()`.
            - Lifecycle Pipeline: Invoke capabilities -> aggregate multi-agent
              results/derived data -> return a unified immutable `ActionResult`.
        """

        pass
