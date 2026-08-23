# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Minimal pipeline example showing the standard execution engine."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from toolkit import StandardActionType, create_standard_engine
from examples.demo_capabilities import register_demo_capabilities

engine, cap_reg, action_reg, auditor = create_standard_engine(max_workers=2)
register_demo_capabilities(cap_reg)

pipeline = [
    StandardActionType.DATA_ACQUISITION,
    StandardActionType.CONSTRAINT_PARSING,
    StandardActionType.OBJECTIVE_CONSTRUCTION,
    StandardActionType.SOLUTION_GENERATION,
    StandardActionType.SOLUTION_SELECTION,
    StandardActionType.EXECUTION_DISPATCH,
]

ctx = engine.execute_pipeline(pipeline)
print(ctx.best_solution)
print(ctx.metadata.get("dispatched"))
print(len(auditor.records))
