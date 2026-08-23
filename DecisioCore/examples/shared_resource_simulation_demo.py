# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Shared-resource semantic simulation without invoking GOCK solving.

The demo constructs a small restored planning result and validates how a
shared bottleneck resource is consumed by one bound workcenter.

Scenario:
    - Workcenter 7 produces two processes in two time buckets.
    - Shared resource 99 is bound to workcenter 7.
    - Resource 99 has only 5 units of total capacity, while workcenter 7's
      processing load is 7.

Expected result:
    shared_resource.status == "violated"
    shared_resource.summary.violation_quantity == 2
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis.result_metrics import PlanningResultAnalysis


def record(time_unit: int, process: int, number: int) -> SimpleNamespace:
    return SimpleNamespace(
        time_unit=time_unit,
        process=process,
        number=number,
    )


def business_data() -> SimpleNamespace:
    return SimpleNamespace(
        time_unit=pd.DataFrame({
            ("time_unit", "id"): [1, 2],
            ("time_unit", "offset"): [0, 1],
            ("time_unit", "scale"): [10, 10],
            ("time_unit", "status"): [1, 1],
        }),
        product=pd.DataFrame({
            ("product", "id"): [1, 2],
        }),
        process=pd.DataFrame({
            ("process", "id"): [11, 22],
            ("product", "id"): [1, 2],
            ("workcenter", "id"): [7, 7],
            ("process_adaptor", "processing_time"): [1.0, 1.0],
            ("process_adaptor", "productivity"): [1.0, 1.0],
            ("process_adaptor", "setup_time"): [1.0, 1.0],
            ("process_adaptor", "binding"): [None, None],
        }),
        demand=pd.DataFrame({
            ("order_item", "delivery_time"): [1, 2],
            ("product", "id"): [1, 2],
            ("order_item", "number"): [4, 3],
        }),
        capacity=pd.DataFrame({
            ("workcenter", "id"): [7, 7, 99, 99],
            ("time_unit", "id"): [1, 2, 1, 2],
            # Workcenter 7 remains unconstrained in this simulation; resource
            # 99 is the shared bottleneck with 4 + 1 available capacity.
            ("capacity", "used"): [0.0, 0.0, 0.6, 0.9],
        }),
        shared_resource=pd.DataFrame({
            ("shared_resource", "binding"): [99],
            ("shared_resource", "to"): [7],
        }),
        product_field=("product", "id"),
        process_field=("process", "id"),
        number_field=("order_item", "number"),
        property_fields=[],
    )


def planning_result() -> list[SimpleNamespace]:
    return [
        record(1, 11, 3),
        record(1, 22, 2),
        record(2, 11, 1),
        record(2, 22, 1),
    ]


def main() -> None:
    analyzer = PlanningResultAnalysis(planning_result(), business_data())
    profile = analyzer.shared_resource_profile()
    print(json.dumps(profile, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
