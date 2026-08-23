# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""In-memory demo capabilities used to illustrate the standard action chain."""

from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.context import DecisionContext
from core.result import ActionResult, ActionStatus
from core.types import StandardActionType
from registry.capability import CapabilityRegistry


def register_demo_capabilities(cap_reg: CapabilityRegistry) -> None:
    cap_reg.register_handler(
        StandardActionType.DATA_ACQUISITION,
        data_acquisition,
        priority=10
    )
    cap_reg.register_handler(
        StandardActionType.CONSTRAINT_PARSING,
        constraint_parsing,
        priority=10
    )
    cap_reg.register_handler(
        StandardActionType.OBJECTIVE_CONSTRUCTION,
        objective_construction,
        priority=10
    )
    cap_reg.register_handler(
        StandardActionType.SOLUTION_GENERATION,
        solution_generation,
        priority=10
    )
    cap_reg.register_handler(
        StandardActionType.SOLUTION_SELECTION,
        solution_selection,
        priority=10
    )
    cap_reg.register_handler(
        StandardActionType.EXECUTION_DISPATCH,
        execution_dispatch,
        priority=10
    )
    cap_reg.register_handler(
        StandardActionType.DISTURBANCE_DETECTION,
        disturbance_detection,
        priority=10
    )


def data_acquisition(ctx: DecisionContext, _params=None) -> DecisionContext:
    ctx.inputs["orders"] = [{"id": 1, "qty": 10}, {"id": 2, "qty": 5}]
    return ctx


def constraint_parsing(ctx: DecisionContext, _params=None) -> DecisionContext:
    ctx.constraints["max_capacity"] = 12
    return ctx


def objective_construction(ctx: DecisionContext, _params=None) -> DecisionContext:
    ctx.objective = {"type": "minimize_lateness"}
    return ctx


def solution_generation(ctx: DecisionContext, _params=None) -> DecisionContext:
    ctx.solutions.append({"plan": "A", "score": 0.8})
    ctx.solutions.append({"plan": "B", "score": 0.6})
    return ctx


def solution_selection(ctx: DecisionContext, _params=None) -> ActionResult:
    if not ctx.solutions:
        return ActionResult(
            ActionStatus.FAILED,
            ctx,
            error="no solution candidates"
        )
    ctx.best_solution = max(
        ctx.solutions, key=lambda item: item.get("score", 0)
    )
    return ActionResult.ok(ctx)


def execution_dispatch(ctx: DecisionContext, _params=None) -> DecisionContext:
    ctx.metadata["dispatched"] = ctx.best_solution
    return ctx


def disturbance_detection(ctx: DecisionContext, _params=None) -> DecisionContext:
    if ctx.metadata.get("simulate_disturbance"):
        ctx.disturbances.append({"type": "machine_down", "level": 2})
    return ctx
