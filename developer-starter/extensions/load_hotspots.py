"""Application-side load inspection using complete time/resource cells."""

from __future__ import annotations

import math


def inspect_cells(cells, threshold=0.9, time_unit_label="dataset_base_time"):
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 < threshold <= 1:
        raise ValueError("threshold must be greater than 0 and at most 1")
    rows = []
    seen = set()
    for cell in cells:
        key = (str(cell["time_unit"]), str(cell["workcenter"]))
        if key in seen:
            raise ValueError("Duplicate time/resource cell")
        seen.add(key)
        load, idle = float(cell["planned_load"]), float(cell["signed_idle"])
        available = load + idle
        if not all(math.isfinite(v) for v in (load, idle, available)) or load < 0 or available < -1e-8:
            raise ValueError("Invalid capacity or load value")
        available = max(available, 0.0)
        ratio = load / available if available > 0 else None
        if available == 0:
            status = "blocked" if load > 0 else "unavailable"
        elif idle < -1e-8:
            status = "overloaded"
        else:
            status = "hotspot" if ratio >= threshold else "within_threshold"
        rows.append({"time_unit": cell["time_unit"], "workcenter": cell["workcenter"],
                     "planned_load": load, "available_capacity": available, "signed_idle": idle,
                     "overload": max(0.0, -idle), "utilization": ratio, "status": status})
    if not rows:
        raise ValueError("Load inspection requires at least one cell")
    return {"schema": "DecisioWorks.starter.load_hotspots.v1", "threshold": threshold,
            "time_unit_label": time_unit_label, "cell_count": len(rows),
            "attention_count": sum(row["status"] in {"blocked", "overloaded", "hotspot"} for row in rows),
            "cells": rows}


def register_load_hotspots(registry):
    from standard_action_api import ActionResult, StandardActionType

    def handler(ctx, params):
        analysis = ctx.derived.get("production_analysis", {})
        if "workload" not in analysis or "idletime" not in analysis:
            return ActionResult.failed(ctx, "Planning workload and idletime are required")
        load, idle = analysis["workload"], analysis["idletime"]
        if not load.index.equals(idle.index) or not load.columns.equals(idle.columns):
            return ActionResult.failed(ctx, "Workload and idletime axes differ")
        settings = ctx.inputs["starter_hotspots"]
        cells = [{"time_unit": t, "workcenter": w, "planned_load": load.at[t, w],
                  "signed_idle": idle.at[t, w]} for t in load.index for w in load.columns]
        ctx.derived["starter_load_hotspots"] = inspect_cells(cells, **settings)
        return ctx

    registry.register_handler(StandardActionType.IMPACT_ANALYSIS, handler,
                              version="1.0", tags={"application": "developer-starter"})
