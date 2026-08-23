# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Demo for capability-oriented objective and marginal-control capability modules."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from toolkit import (
    DecisionContext,
    StandardActionType,
    create_standard_engine,
    register_marginal_control_capabilities,
    register_objective_system_capability,
)


engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
register_objective_system_capability(cap_reg)
register_marginal_control_capabilities(cap_reg)

ctx = DecisionContext()
ctx.inputs["objective_system"] = {
    "strategy": "weighted_sum",
    "terms": [
        {"name": "delivery_bias", "weight": 1, "sense": "min"},
        {"name": "workload_balance", "weight": 0.2, "sense": "min"},
        {"name": "throughput", "weight": 0.5, "sense": "max"},
    ],
}
ctx.inputs["marginal_control"] = {
    "method": "boundary_control",
    "objective_adjustments": {"delivery_bias": 0.5},
    "boundary": {
        "job_1": {
            "lower_bound": 0,
            "upper_bound": 0,
            "variable_indices": [1],
            "disturbance": "urgent_order",
        }
    },
}

ctx = engine.execute_pipeline([
    StandardActionType.OBJECTIVE_CONSTRUCTION,
    StandardActionType.IMPACT_ANALYSIS,
    StandardActionType.LOCAL_ADJUSTMENT,
], ctx)

print(ctx.objective["weights"])
print(ctx.derived["marginal_control_report"])
print(ctx.constraints["marginal_control"])
print(len(auditor.records))

