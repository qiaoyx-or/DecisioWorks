# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Workshop production-planning capability."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd

from core.context import DecisionContext

from capabilities.production_config import (
    as_bool,
    as_int,
    business_data
)
from analysis.result_analysis import PlanningResultAnalysis
from data_layer.preprocessing import run_preprocessing_pipeline
from engine_adapters.workshop_engine import WorkshopEngine


def ensure_workshop_engine(
        ctx: DecisionContext,
        config: dict[str, Any]
):
    data, preprocess_report = run_preprocessing_pipeline(
        business_data(ctx, config),
        config.get("preprocess"),
    )
    _attach_finetune_business_data(config, data)
    ctx.derived[config.get("business_data_key", "business_data")] = data
    ctx.metadata.setdefault("data_preprocessing", {})[
        "workshop"
    ] = preprocess_report

    engine = WorkshopEngine(data)
    engine.setup()

    return engine


def _attach_finetune_business_data(config: dict[str, Any], data: Any) -> None:
    """Attach loaded business data to finetune config for local conversion.

    The public recipe declares ``initial_values_from: planning_result``. The loaded
    ``BusinessDataWrapper`` is attached internally so the bridge can derive
    GOCK-shaped initial values without exposing implementation indexes to the
    recipe author.
    """

    constraints = config.get("constraints") or {}
    finetune = constraints.get("finetune") or constraints.get("fine_tune")
    if isinstance(finetune, dict):
        finetune["business_data"] = data
        source_path = config.get("source") or config.get("db_file")
        if source_path:
            finetune["data_source_path"] = source_path


def finetune_config(constraints: dict[str, Any]) -> dict[str, Any]:
    """Resolve job-bias FineTune settings from planning constraints.

    FineTune mode is intentionally modeled as a demand-bias control instead of
    a separate planning model. When ``initial_values_from=planning_result`` is enabled, the
    existing plan is converted into the same cumulative bias matrix used by
    GOCK ``job_bias``. The ``radius`` then limits the next plan around that
    business-visible center.
    """

    raw = constraints.get("finetune") or constraints.get("fine_tune") or {}
    if not isinstance(raw, dict) or not as_bool(raw.get("enabled"), False):
        return {
            "enabled": False,
            "source": "",
            "radius": -1,
            "initial_values": None,
            "initial_shape": None,
        }

    radius = as_int(
        raw.get(
            "radius",
            constraints.get("demand_cons_radius", constraints.get("radius")),
        ),
        -1,
    )
    initial_values = None
    source = str(raw.get("initial_values_from", raw.get("source", ""))).strip()
    if source == "planning_result":
        initial_values = _planning_result_job_bias_initial_values(
            raw.get("business_data"),
            raw.get("data_source_path"),
        )

    return {
        "enabled": True,
        "source": source,
        "radius": radius,
        "initial_values": initial_values,
        "initial_shape": list(initial_values.shape)
        if initial_values is not None else None,
    }


def _planning_result_job_bias_initial_values(
        data: Any,
        data_source_path: str | None=None,
) -> np.ndarray | None:
    """Convert standardized ``planning_result`` rows into job_bias hints.

    The standardized data interface stores the current plan as rows of
    ``time_unit, process, number``. Analysis already knows how to compare such
    output against demand, so the bridge reuses ``PlanningResultAnalysis``
    rather than inventing another bias convention.
    """

    if data is None:
        return None

    planning_result = getattr(data, "planning_result", None)
    if planning_result is None and data_source_path:
        planning_result = _read_planning_result_table(data_source_path)
    if planning_result is None or not isinstance(planning_result, pd.DataFrame):
        return None
    if planning_result.empty:
        return None

    required = [
        ("time_unit", "id"),
        ("process", "id"),
        ("planning_result", "number"),
    ]
    if any(column not in planning_result.columns for column in required):
        return None

    records = [
        SimpleNamespace(
            time_unit=int(row[("time_unit", "id")]),
            process=int(row[("process", "id")]),
            number=int(row[("planning_result", "number")]),
        )
        for _, row in planning_result.iterrows()
    ]
    if not records:
        return None

    bias = PlanningResultAnalysis(records, data).delivery_bias()
    return bias.to_numpy(dtype=float)


def _read_planning_result_table(db_file: str) -> pd.DataFrame | None:
    """Read current-plan rows from the standardized SQLite data model."""

    path = Path(str(db_file)).expanduser()
    if not path.exists():
        return None

    try:
        import sqlite3

        with sqlite3.connect(path) as connection:
            rows = connection.execute(
                """
                SELECT time_unit, process, number
                FROM planning_result
                WHERE process IS NOT NULL AND number IS NOT NULL
                """
            ).fetchall()
    except Exception:
        return None

    if not rows:
        return None

    return pd.DataFrame(
        {
            ("time_unit", "id"): [int(row[0]) for row in rows],
            ("process", "id"): [int(row[1]) for row in rows],
            ("planning_result", "number"): [int(row[2]) for row in rows],
        }
    )


def build_workshop_constraints(
        engine,
        config: dict[str, Any],
        constraints: dict[str, Any]
) -> None:
    """Build planning constraints from business-facing configuration.

    Planning answers two connected questions:

    1. When should each product be completed so cumulative output follows
       cumulative demand?
    2. Can each workcenter carry the resulting load in every time bucket?

    Inventory and kitting constraints further restrict when apparently
    available capacity can actually be used.
    """

    if as_bool(constraints.get("enable_capacity_cons"), True):
        capacity_soft = constraints.get(
            "capacity_soft",
            constraints.get("soft_capacity", True)
        )
        if as_bool(capacity_soft, True):
            engine.create_capacity_soft()
        else:
            engine.create_capacity_hard()

    if as_bool(constraints.get("enable_demand_cons"), True):
        mode = as_int(
            constraints.get(
                "demand_cons_mode",
                constraints.get("demand_mode")
            ), 0
        )
        finetune = finetune_config(constraints)
        if finetune.get("enabled"):
            engine._finetune_bridge = {
                "enabled": True,
                "source": finetune.get("source"),
                "radius": finetune.get("radius"),
                "initial_shape": finetune.get("initial_shape"),
                "has_initial_values": finetune.get("initial_values") is not None,
            }
        engine.create_demand_hard(
            mode=mode,
            radius=as_int(finetune.get("radius"), -1),
            initial_values=finetune.get("initial_values"),
        )

    if as_bool(constraints.get("enable_inventory_cons"), False):
        engine.create_inventory_hard()

    kitting_enabled = constraints.get(
        "enable_kitting_cons", constraints.get("use_kitting", False)
    )
    if as_bool(kitting_enabled, False):
        engine.create_kitting_hard()

    shared_resource_enabled = constraints.get(
        "enable_shared_resource_cons",
        constraints.get("use_shared_resource", False),
    )
    if as_bool(shared_resource_enabled, False):
        shared_resource = constraints.get("shared_resource", {}) or {}
        engine.create_shared_resource_hard(
            strict=as_bool(shared_resource.get("strict", True), True),
        )

    window_bounds_enabled = constraints.get(
        "enable_window_quantity_bounds",
        constraints.get("enable_containment_cons", False),
    )
    if as_bool(window_bounds_enabled, False):
        window_bounds = constraints.get(
            "window_quantity_bounds",
            constraints.get("containment", []),
        )
        window_strict = True
        if isinstance(window_bounds, dict):
            window_strict = as_bool(window_bounds.get("strict", True), True)
        else:
            window_strict = as_bool(
                constraints.get("window_quantity_bounds_strict", True),
                True,
            )
        engine.create_window_quantity_bounds_hard(
            window_bounds,
            strict=window_strict,
        )


def evaluate_workshop_solution(
        result,
        data,
        config: dict[str, Any],
        *,
        objective_material_values: dict[str, Any] | None=None,
) -> dict[str, Any]:
    """Evaluate demand fulfilment, capacity load and objective materials."""

    analyzer = PlanningResultAnalysis(result, data)
    delivery_bias = analyzer.delivery_bias()
    workload = analyzer.workload(waittime=True)
    idletime = analyzer.idletime()
    planning = analyzer.planning_report(
        config,
        objective_material_values=objective_material_values,
    )

    return {
        "analyzer": analyzer,
        # Preserve the original tables for callers that already consume them.
        "delivery_bias": delivery_bias,
        "workload": workload,
        "idletime": idletime,
        "capacity_indicators": planning.get("capacity_indicators", []),
        "capacity_profile": planning.get("capacity_profile", {}),
        "shared_resource": planning.get("shared_resource", {}),
        "window_quantity_bounds": planning.get("window_quantity_bounds", {}),
        "planning": planning,
    }
