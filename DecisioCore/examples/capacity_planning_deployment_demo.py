# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Deployment demo for ScenarioLibrary capacity planning.

This demo uses the ScenarioLibrary/capacity_planning CSV dataset to simulate
DecisioWorks implementation stages without touching GOCK internals.  Data intake
runs through the existing DecisioCore data-acquisition capability; the capacity
planning calculation is a deterministic RCCP/CRP-style demonstration based on
ScenarioLibrary business rules.
"""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

import pandas as pd
from pandas.testing import assert_frame_equal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from toolkit import (
    DecisionContext,
    StandardActionType,
    create_standard_engine
)
from capabilities.data_acquisition import register_business_data_acquisition


REQUIRED_DATA_FILES = (
    "periods.csv",
    "workcenters.csv",
    "demand_plan.csv",
    "workcenter_capacity.csv",
    "product_capacity_load.csv",
)
OPTIONAL_DATA_FILES = (
    "shift_plan.csv",
    "capacity_expansion_options.csv",
    "outsourcing_options.csv",
)
OUTPUT_COLUMNS = [
    "period_id",
    "workcenter_id",
    "required_hours",
    "available_hours",
    "gap_hours",
    "utilization",
    "suggested_action",
]
NUMERIC_COLUMNS = [
    "required_hours", "available_hours", "gap_hours", "utilization"
]


def workspace_root() -> Path:
    return Path(__file__).resolve().parents[2]


def scenario_paths() -> dict[str, Path]:
    root = workspace_root()
    scenario_dir = root / "DataSets" / "ScenarioLibrary" / "capacity_planning"
    return {
        "workspace": root,
        "scenario_dir": scenario_dir,
        "data_dir": scenario_dir / "data",
        "expected": scenario_dir / "expected" / "capacity_plan_baseline.csv",
        "scenario_doc": scenario_dir / "scenario.md",
        "business_rules": scenario_dir / "business_rules.md",
        "expected_outputs": scenario_dir / "expected_outputs.md",
    }


def confirm_scenario(paths: dict[str, Path]) -> dict[str, Any]:
    docs = ["scenario_doc", "business_rules", "expected_outputs"]
    required = [paths["data_dir"] / name for name in REQUIRED_DATA_FILES]
    optional = [paths["data_dir"] / name for name in OPTIONAL_DATA_FILES]
    missing = [
        str(path) for path in [
            paths["scenario_dir"],
            paths["data_dir"],
            paths["expected"],
            *[paths[key] for key in docs], *required
        ] if not path.exists()
    ]

    return {
        "scenario": "capacity_planning",
        "dataset_path": str(paths["scenario_dir"]),
        "docs": {key: paths[key].exists() for key in docs},
        "required_files": {path.name: path.exists() for path in required},
        "optional_files": {path.name: path.exists() for path in optional},
        "status": "ok" if not missing else "error",
        "missing": missing,
    }


def load_dataset(paths: dict[str, Path]):
    engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=2)
    register_business_data_acquisition(cap_reg)

    ctx = DecisionContext()
    ctx.inputs["data_acquisition"] = {
        "source": str(paths["data_dir"]),
        "source_type": "csv_folder",
        "validate": False,
    }
    ctx = engine.execute_pipeline([StandardActionType.DATA_ACQUISITION], ctx)
    if ctx.metadata.get("errors"):
        raise RuntimeError(ctx.metadata["errors"])

    tables = ctx.derived.get("business_data")
    if not isinstance(tables, dict):
        raise TypeError(
            f"expected csv_folder business_data dict, got {type(tables).__name__}"
        )

    return ctx, tables, auditor


def summarize_tables(
        tables: dict[str, pd.DataFrame]
) -> dict[str, dict[str, Any]]:
    return {
        name: {"rows": int(frame.shape[0]), "columns": list(frame.columns)}
        for name, frame in sorted(tables.items())
    }


def calculate_capacity_plan(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    demand = tables["demand_plan"].copy()
    load = tables["product_capacity_load"].copy()
    capacity = tables["workcenter_capacity"].copy()
    periods = tables.get(
        "periods",
        pd.DataFrame(columns=["period_id", "sequence_no"])
    )
    workcenters = tables.get(
        "workcenters", pd.DataFrame(columns=["workcenter_id"])
    )

    expanded = demand.merge(
        load,
        on="product_id",
        how="left",
        validate="many_to_many"
    )
    if expanded["hours_per_unit"].isna().any():
        missing = sorted(
            expanded.loc[expanded["hours_per_unit"].isna(), "product_id"].unique()
        )
        raise ValueError(f"missing product capacity load for products: {missing}")

    expanded["required_hours"] = expanded[
        "planned_quantity"
    ] * expanded[
        "hours_per_unit"
    ]

    required = (
        expanded.groupby(
            ["period_id", "workcenter_id"],
            as_index=False
        )["required_hours"].sum()
    )
    planned = required.merge(
        capacity,
        on=["period_id", "workcenter_id"],
        how="left",
        validate="one_to_one"
    )
    missing_capacity = planned["regular_hours"].isna()
    if missing_capacity.any():
        missing_keys = planned.loc[
            missing_capacity, ["period_id", "workcenter_id"]
        ].to_dict(orient="records")

        raise ValueError(
            f"missing workcenter capacity rows: {missing_keys[:10]}"
        )

    planned["available_hours"] = (
        planned["regular_hours"] + planned["overtime_hours"]
    ) * planned["efficiency"]
    planned["gap_hours"] = planned["required_hours"] - planned["available_hours"]
    planned["utilization"] = planned["required_hours"] / planned["available_hours"]
    planned["suggested_action"] = planned.apply(_suggested_action, axis=1)

    sort_columns = []
    if "sequence_no" in periods.columns:
        planned = planned.merge(
            periods[["period_id", "sequence_no"]], on="period_id", how="left"
        )
        sort_columns.append("sequence_no")
    else:
        sort_columns.append("period_id")

    if "workcenter_id" in workcenters.columns:
        workcenter_order = workcenters[
            ["workcenter_id"]
        ].drop_duplicates().reset_index(drop=True)
        workcenter_order["workcenter_sequence"] = workcenter_order.index
        planned = planned.merge(workcenter_order, on="workcenter_id", how="left")
        sort_columns.append("workcenter_sequence")
    else:
        sort_columns.append("workcenter_id")

    planned = planned.sort_values(sort_columns, kind="stable")

    result = planned[OUTPUT_COLUMNS].copy()
    result["required_hours"] = result["required_hours"].round(2)
    result["available_hours"] = result["available_hours"].round(2)
    result["gap_hours"] = result["gap_hours"].round(2)
    result["utilization"] = result["utilization"].round(3)

    return result.reset_index(drop=True)


def compare_with_expected(
        actual: pd.DataFrame,
        expected: pd.DataFrame
) -> dict[str, Any]:
    actual_norm = actual[OUTPUT_COLUMNS].copy().reset_index(drop=True)
    expected_norm = expected[OUTPUT_COLUMNS].copy().reset_index(drop=True)
    for column in NUMERIC_COLUMNS:
        actual_norm[column] = pd.to_numeric(
            actual_norm[column]
        ).round(3 if column == "utilization" else 2)
        expected_norm[column] = pd.to_numeric(
            expected_norm[column]
        ).round(3 if column == "utilization" else 2)

    result: dict[str, Any] = {
        "status": "pass",
        "actual_rows": int(len(actual_norm)),
        "expected_rows": int(len(expected_norm)),
        "mismatches": [],
    }
    try:
        assert_frame_equal(
            actual_norm, expected_norm, check_dtype=False, atol=1e-3, rtol=0
        )
    except AssertionError as exc:
        result["status"] = "fail"
        result["mismatches"].append(str(exc).splitlines()[0])

    return result


def peak_utilization(
        actual: pd.DataFrame,
        limit: int = 5
) -> list[dict[str, Any]]:
    return (
        actual.sort_values("utilization", ascending=False)
        .head(limit)[
            ["period_id", "workcenter_id", "utilization", "suggested_action"]
        ].to_dict(orient="records")
    )


def bottleneck_summary(
        actual: pd.DataFrame,
        tables: dict[str, pd.DataFrame]
) -> list[dict[str, Any]]:
    workcenters = tables.get("workcenters", pd.DataFrame())
    if "bottleneck_candidate" not in workcenters.columns:
        return []

    candidates = workcenters.loc[
        workcenters["bottleneck_candidate"].astype(str).str.upper() == "Y",
        "workcenter_id"
    ]
    selected = actual[actual["workcenter_id"].isin(candidates)]

    return (
        selected.groupby("workcenter_id", as_index=False).agg(
            peak_utilization=("utilization", "max"),
            max_gap_hours=("gap_hours", "max")
        ).round(
            {"peak_utilization": 3, "max_gap_hours": 2}
        ).to_dict(orient="records")
    )


def _suggested_action(row: pd.Series) -> str:
    if row["gap_hours"] > 0:
        return "add_overtime_or_outsource"

    if row["utilization"] > 0.85:
        return "monitor_bottleneck"

    return "normal"


def print_stage(title: str, payload: Any) -> None:
    print(f"\n=== {title} ===")
    if isinstance(payload, dict):
        for key, value in payload.items():
            print(f"{key}: {value}")
    else:
        print(payload)


def main() -> int:
    print("=== Capacity Planning Deployment Demo ===")
    paths = scenario_paths()

    confirmation = confirm_scenario(paths)
    print_stage("Stage 1/5 Scenario confirmation", confirmation)
    if confirmation["status"] != "ok":
        return 1

    ctx, tables, auditor = load_dataset(paths)
    table_summary = summarize_tables(tables)
    print_stage("Stage 2/5 Data mapping", {
        "loaded_tables": sorted(tables.keys()),
        "table_rows": {
            name: summary["rows"] for name, summary in table_summary.items()
        },
        "data_contract": ctx.metadata.get("data_contract", {}),
    })

    print_stage("Stage 3/5 Capability assembly", {
        "capabilities": [
            "data_acquisition",
            "capacity_load_calculation",
            "baseline_validation",
            "validation_delivery_summary",
        ],
        "engine_boundary": "No GOCK call; deterministic ScenarioLibrary RCCP/CRP calculation.",
    })

    actual = calculate_capacity_plan(tables)
    print_stage("Stage 4/5 Process orchestration", {
        "capacity_plan_rows": len(actual),
        "peak_utilization": peak_utilization(actual),
        "bottleneck_candidates": bottleneck_summary(actual, tables),
    })

    expected = pd.read_csv(paths["expected"])
    validation = compare_with_expected(actual, expected)
    print_stage("Stage 5/5 Validation delivery", {
        "baseline_comparison": validation["status"].upper(),
        "actual_rows": validation["actual_rows"],
        "expected_rows": validation["expected_rows"],
        "mismatches": validation["mismatches"],
        "auditor_records": len(auditor.records),
    })

    print("\nDeployment simulation completed." if validation["status"] == "pass" else "\nDeployment simulation completed with validation mismatches.")

    return 0 if validation["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
