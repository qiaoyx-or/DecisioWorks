# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Execution engine that invokes standard actions through action and capability registries."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from actions.standard import register_standard_actions
from audit.auditor import Auditor
from core.context import DecisionContext
from core.types import StandardActionType
from execution.dag import DagExecutor
from execution.fsm import FsmExecutor
from execution.merge import ContextMerger
from execution.pipeline import PipelineExecutor
from registry.action import ActionRegistry
from registry.capability import CapabilityRegistry


class ExecutionEngine:
    """Facade for Pipeline, DAG, and FSM execution modes.
    Provides unified execution control by encapsulating three core architectural 
    patterns to solve diverse discrete manufacturing optimization problems:

    Modes:
        1. Pipeline: Linear sequential execution. Tailored for routine baseline 
           scheduling and perturbation-free, unidirectional decision-making workflows.
        2. DAG (Directed Acyclic Graph): Parallel execution with dependency awareness. 
           Optimized for concurrent multi-algorithm solving, constraint parsing, 
           and complex dependency-aware task scheduling.
        3. FSM (Finite State Machine): Event-driven reactive execution. Engineered 
           for dynamic real-time disturbance response, adaptive rescheduling, 
           and state-driven iterative decisioning.

    Key Features:
        - Non-intrusive Observability Hooks: Built-in hooks for metrics collection, 
          compliance auditing, and structured logging without bloating business logic.
        - Thread-Safety: Enforced concurrency protection for high-throughput multi-agent execution.
        - Context Isolation: Guarantees strict sandboxing per execution transaction via lightweight cloning.
    """

    def __init__(
            self,
            action_reg: ActionRegistry,
            *,
            max_workers: int = 4,
            merger: ContextMerger | None = None
    ) -> None:
        self.action_reg = action_reg  # Inject action registry
        self.cap_reg = action_reg.cap_reg  # Inject capability registry via action registry
        self.max_workers = max_workers     # Max worker threads for parallel execution
        self.merger = merger or ContextMerger()
        self.pipeline = PipelineExecutor(action_reg)
        self.dag = DagExecutor(
            action_reg, max_workers=max_workers, merger=self.merger
        )
        self.fsm = FsmExecutor(self.pipeline)

    @property
    def on_action_start(self):
        return self.pipeline.on_action_start

    @on_action_start.setter
    def on_action_start(self, callback):
        self.pipeline.on_action_start = callback
        self.dag.on_action_start = callback

    @property
    def on_action_end(self):
        return self.pipeline.on_action_end

    @on_action_end.setter
    def on_action_end(self, callback):
        self.pipeline.on_action_end = callback
        self.dag.on_action_end = callback

    @property
    def on_action_error(self):
        return self.pipeline.on_action_error

    @on_action_error.setter
    def on_action_error(self, callback):
        self.pipeline.on_action_error = callback
        self.dag.on_action_error = callback

    def execute_pipeline(
            self,
            action_chain: Sequence[StandardActionType | str],
            initial_context: DecisionContext | None = None
    ) -> DecisionContext:
        return self.pipeline.execute(
            action_chain,
            initial_context
        )

    def execute_dag(
            self,
            dag_spec: dict[str, dict[str, Any]],
            initial_context: DecisionContext | None = None
    ) -> DecisionContext:
        return self.dag.execute(
            dag_spec,
            initial_context
        )

    def execute_fsm(
            self,
            fsm_spec,
            start_state: str,
            initial_context: DecisionContext | None = None,
            max_steps: int = 20
    ) -> DecisionContext:
        return self.fsm.execute(
            fsm_spec,
            start_state,
            initial_context,
            max_steps=max_steps
        )


def create_standard_engine(*, max_workers: int = 4):
    cap_reg = CapabilityRegistry()
    auditor = Auditor()
    action_reg = ActionRegistry(cap_reg, auditor)
    register_standard_actions(action_reg)
    engine = ExecutionEngine(action_reg, max_workers=max_workers)

    return engine, cap_reg, action_reg, auditor
