# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Circular-sequence scheduling capability."""

from __future__ import annotations

from typing import Any

from core.context import DecisionContext

from capabilities.production_config import (
    as_bool,
    as_int,
    business_data,
    section
)
from analysis.result_analysis import SchedulingResultAnalysis
from data_layer.preprocessing import run_preprocessing_pipeline
from engine_adapters.circular_sequence_engine import CircularSequenceEngine
from engine_adapters.kernel_bridge import (
    ChangeoverType,
    VaribleType
)


def ensure_circular_sequence_engine(
        ctx: DecisionContext,
        config: dict[str, Any]
):
    data, preprocess_report = run_preprocessing_pipeline(
        business_data(ctx, config),
        config.get("preprocess"),
    )
    ctx.derived[config.get("business_data_key", "business_data")] = data
    ctx.metadata.setdefault("data_preprocessing", {})[
        "circular_sequence"
    ] = preprocess_report
    ctx.metadata.setdefault("production", {})[
        "scheduling_setup_normalization"
    ] = normalize_circular_sequence_config(config, data)

    engine = CircularSequenceEngine(data)
    engine.setup(circular_setup_parameters(config))

    return engine


def build_circular_sequence_constraints(
        engine,
        ctx: DecisionContext,
        config: dict[str, Any]
) -> None:
    # Scheduling is a local precise sequencing step. By default, material
    # Scheduling focuses on local sequence feasibility, capacity circulation,
    # and changeover objectives. Material availability belongs to planning or
    # procurement flows.
    # Demand and capacity define whether the local schedule is executable.
    # Changeover objectives describe business costs: sequence changeover follows
    # the continuous processing order, including adjacent cycle-display
    # boundaries; circular changeover covers
    # state changes when reused capacity enters the next processing round.

    constraints = section(config, "constraints")
    workcenter = as_int(
        config.get("workcenter"),
        as_int(constraints.get("workcenter"), 2)
    )

    if as_bool(constraints.get("enable_demand_cons"), True):
        engine.create_demand_hard()
    if as_bool(constraints.get("enable_capacity_cons"), True):
        engine.create_capacity_hard(workcenter=workcenter)

    # The legacy CircularSequence demo keeps enable_inventory_cons in conf.ini,
    # but the actual call is commented out. Preserve that behavior: record the
    # flag in ctx.constraints while avoiding an unintended inventory constraint.
    if as_bool(config.get("apply_inventory_cons"), False):
        engine.create_inventory_hard()

    changeover = config.get("changeover", {})
    changeover_interfaces = []
    if as_bool(constraints.get("enable_sequence_changeover_cons"), True):
        changeover_interfaces.append(create_changeover(
            engine,
            config,
            changeover.get("sequence", {}),
            default_name="color",
            default_property="color",
            mode=ChangeoverType.kChangeoverSequence,
        ))

    if as_bool(constraints.get("enable_circular_changeover_cons"), True):
        changeover_interfaces.append(create_changeover(
            engine,
            config,
            changeover.get("circular", {}),
            default_name="capacity",
            default_property="container_capacity",
            mode=ChangeoverType.kChangeoverCircular,
        ))

    ctx.metadata.setdefault("production", {})[
        "changeover_interfaces"
    ] = [item for item in changeover_interfaces if item]


def evaluate_circular_sequence_solution(
        result,
        data,
        config: dict[str, Any],
        *,
        objective_material_values: dict[str, Any] | None=None,
        objective_weights: dict[str, float] | None=None,
) -> dict[str, Any]:
    """Evaluate schedule output and audit both changeover directions."""

    analyzer = SchedulingResultAnalysis(result, data)

    return {
        "analyzer": analyzer,
        "changeovers": analyzer.changeover_report(
            config,
            objective_material_values=objective_material_values,
            objective_weights=objective_weights,
        ),
    }


def create_changeover(
    engine,
    config: dict[str, Any],
    item: dict[str, Any],
    *,
    default_name: str,
    default_property: str,
    mode: ChangeoverType,
) -> dict[str, Any]:
    constraints = section(config, "constraints")
    workcenter = as_int(
        config.get("workcenter"),
        as_int(constraints.get("workcenter"), 2)
    )
    property_name = str(item.get("property", default_property))
    field_values = normalize_changeover_field_values(
        item.get("field_values", item.get("values"))
    )
    transition_policy = normalize_changeover_transition_policy(item)

    # ref_values describes the real capacity state before this schedule starts.
    # It is scenario input, not a default generated from candidate products.
    ref_values = item.get("ref_values")
    if ref_values is not None:
        import numpy as np

        ref_values = np.asarray(ref_values, dtype=float)
        if ref_values.ndim != 2 or ref_values.shape[1] != 2:
            raise ValueError("changeover ref_values must have shape (n, 2)")

    engine.create_changeover_soft(
        workcenter=workcenter,
        name=item.get("name", default_name),
        mode=int(mode.value),
        property_name=property_name,
        field_values=field_values,
        ref_values=ref_values,
        transition_weights=transition_policy["weights"],
        default_weight=transition_policy["default_weight"],
        same_weight=transition_policy["same_weight"],
        empty_weight=transition_policy["empty_weight"],
        forbidden_transitions=transition_policy["forbidden"],
        directed=transition_policy["directed"],
    )

    return {
        "direction": (
            "circular" if mode == ChangeoverType.kChangeoverCircular
            else "sequence"
        ),
        "name": item.get("name", default_name),
        "property": property_name,
        "field_values": field_values,
        "transition_policy": transition_policy,
        "solver_status": "interface_ready_solver_pending"
        if transition_policy["has_policy"] else "native_material_units",
    }


def normalize_changeover_field_values(value: Any) -> list[Any] | None:
    """Normalize business-facing field-value filters for GOCK changeover.

    ``field_values`` means: only these mapped property values contribute to the
    changeover material. Values outside the list are still schedulable, but the
    selected property subspace treats them as an untracked/empty state.
    """

    if value is None:
        return None
    if isinstance(value, (list, tuple, set)):
        return list(value)
    return [value]


def normalize_changeover_transition_policy(
        item: dict[str, Any]
) -> dict[str, Any]:
    """Normalize weighted/forbidden transition policy config.

    The current GOCK material remains the aggregate changeover material. This
    policy is passed through the adapter interface and audited in analysis so
    the public contract stays stable while pair-wise solver support is filled
    in at the protected-kernel layer.
    """

    weights = item.get("weights", item.get("transition_weights", ()))
    forbidden = item.get(
        "forbidden", item.get("forbidden_transitions", ())
    )
    policy = {
        "directed": bool(item.get("directed", True)),
        "default_weight": float(item.get("default_weight", 1.0)),
        "same_weight": float(item.get("same_weight", 0.0)),
        "empty_weight": float(item.get("empty_weight", 1.0)),
        "weights": _normalize_transition_pairs(weights, require_weight=True),
        "forbidden": _normalize_transition_pairs(
            forbidden, require_weight=False
        ),
    }
    policy["has_policy"] = bool(
        policy["weights"]
        or policy["forbidden"]
        or policy["default_weight"] != 1.0
        or policy["same_weight"] != 0.0
        or policy["empty_weight"] != 1.0
    )
    policy["solver_status"] = (
        "interface_ready_solver_pending"
        if policy["has_policy"] else "native_material_units"
    )
    return policy


def _normalize_transition_pairs(
        raw: Any,
        *,
        require_weight: bool,
) -> list[dict[str, Any]]:
    if raw is None:
        return []

    if isinstance(raw, dict):
        items = []
        for key, value in raw.items():
            if isinstance(key, str) and "->" in key:
                left, right = key.split("->", 1)
            elif isinstance(key, str) and "," in key:
                left, right = key.split(",", 1)
            elif isinstance(key, (tuple, list)) and len(key) >= 2:
                left, right = key[0], key[1]
            else:
                raise ValueError(
                    "changeover transition pair key must be 'from->to' "
                    "or a two-item pair"
                )
            item = {"from": left, "to": right}
            if require_weight:
                item["weight"] = float(value)
            items.append(item)
        return items

    if not isinstance(raw, (list, tuple, set)):
        raise ValueError("changeover transition pairs must be a list or dict")

    normalized = []
    for entry in raw:
        if isinstance(entry, dict):
            if "from" not in entry or "to" not in entry:
                raise ValueError(
                    "changeover transition pair requires from and to fields"
                )
            item = {"from": entry["from"], "to": entry["to"]}
            if require_weight:
                item["weight"] = float(entry.get("weight", 1.0))
            normalized.append(item)
            continue

        if isinstance(entry, (list, tuple)) and len(entry) >= 2:
            item = {"from": entry[0], "to": entry[1]}
            if require_weight:
                if len(entry) < 3:
                    raise ValueError(
                        "weighted changeover transition tuple requires "
                        "from, to and weight"
                    )
                item["weight"] = float(entry[2])
            normalized.append(item)
            continue

        raise ValueError(
            "changeover transition pair must be a dict or tuple/list"
        )

    return normalized


def normalize_circular_sequence_config(
        config: dict[str, Any],
        data: Any,
) -> dict[str, Any]:
    """Align scheduling setup config with the mapped business-data view.

    Generated industry scheduling datasets may expose a Business-layer view
    where parent workcenters describe business areas while leaf workcenters
    carry concrete process/capacity rows. GOCK CircularSequence setup needs a
    concrete workcenter id. This normalization keeps recipe wording simple
    while preventing the action chain from entering the model with an invalid
    parent workcenter or a sequence length larger than the selected capacity.
    """

    if "setup_parameters" in config:
        return {
            "status": "explicit_setup_parameters",
            "note": "setup_parameters supplied by recipe; no automatic normalization",
        }

    eligible = _eligible_workcenters(data)
    if not eligible:
        return {
            "status": "no_eligible_workcenter",
            "note": "business data exposes no workcenter_with_process rows",
        }

    constraints = section(config, "constraints")
    requested = as_int(
        config.get("workcenter"),
        as_int(constraints.get("workcenter"), eligible[0]),
    )
    selected = requested if requested in eligible else eligible[0]

    station_count = _workcenter_station_count(data, selected)
    requested_sequence_length = as_int(
        config.get("sequence_length"),
        station_count or 1,
    )
    normalized_sequence_length = max(1, requested_sequence_length)
    if station_count > 0:
        normalized_sequence_length = min(
            normalized_sequence_length,
            station_count,
        )

    requested_cycle_count = as_int(config.get("cycle_count"), 1)
    normalized_cycle_count = max(1, requested_cycle_count)

    config["workcenter"] = selected
    config["sequence_length"] = normalized_sequence_length
    config["cycle_count"] = normalized_cycle_count
    constraints["workcenter"] = selected
    config["constraints"] = constraints

    return {
        "status": "ok",
        "requested_workcenter": requested,
        "selected_workcenter": selected,
        "eligible_workcenters": eligible,
        "requested_sequence_length": requested_sequence_length,
        "selected_sequence_length": normalized_sequence_length,
        "station_count": station_count,
        "requested_cycle_count": requested_cycle_count,
        "selected_cycle_count": normalized_cycle_count,
    }


def _eligible_workcenters(data: Any) -> list[int]:
    """Return concrete workcenters that have at least one mapped process."""

    mapping = getattr(data, "workcenter_with_process", {}) or {}
    eligible: list[int] = []
    for workcenter, processes in mapping.items():
        if not processes:
            continue
        try:
            eligible.append(int(workcenter))
        except (TypeError, ValueError):
            continue

    return sorted(set(eligible))


def _workcenter_station_count(data: Any, workcenter: int) -> int:
    """Read station_count for a concrete workcenter from standardized data."""

    workcenters = getattr(data, "workcenter", None)
    if workcenters is None or getattr(workcenters, "empty", True):
        return 0

    id_field = ("workcenter", "id")
    station_field = ("workcenter", "station_count")
    if id_field not in workcenters or station_field not in workcenters:
        return 0

    records = workcenters[workcenters[id_field] == workcenter]
    if records.empty:
        return 0

    value = records[station_field].values[0]
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def circular_setup_parameters(
        config: dict[str, Any]
) -> dict[int, dict[str, Any]]:
    if "setup_parameters" in config:
        return config["setup_parameters"]

    constraints = section(config, "constraints")
    workcenter = as_int(
        config.get("workcenter"),
        as_int(constraints.get("workcenter"), 2)
    )
    setup_mode = as_int(
        config.get("setup_mode"),
        as_int(
            constraints.get("setup_mode"),
            VaribleType.kVaribleTypeInteger.value
        )
    )
    return {
        workcenter: {
            "mode": setup_mode,
            "seq_len": as_int(config.get("sequence_length"), 40),
            "cyc_num": as_int(config.get("cycle_count"), 3),
        }
    }
