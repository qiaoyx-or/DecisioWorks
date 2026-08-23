# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Demo for loading standardized business data through the data acquisition capability."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from toolkit import (
    DecisionContext,
    StandardActionType,
    create_standard_engine
)
from capabilities.data_acquisition import register_business_data_acquisition

workspace = Path(__file__).resolve().parents[2]
source = workspace / "DataSets" / "InjectionMoldingWorkshop" / "data.db"

engine, cap_reg, action_reg, auditor = create_standard_engine(max_workers=2)
register_business_data_acquisition(cap_reg)

ctx = DecisionContext()
ctx.inputs["data_acquisition"] = {
    "source": str(source),
    "source_type": "sqlite",
    "filter_by_demand": True,
    "validate": True,
}

ctx = engine.execute_pipeline([StandardActionType.DATA_ACQUISITION], ctx)
if ctx.metadata.get("errors"):
    print("errors", ctx.metadata["errors"])
else:
    print(ctx.metadata.get("data_contract", {}))
    print(type(ctx.derived.get("business_data")).__name__)

print(len(auditor.records))
