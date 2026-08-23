# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Built-in preprocessing handlers.

These handlers are optional business-semantic checks or model-entry
preparations. They are not universal data-mapping rules.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .registry import PreprocessorRegistry


def normalize_capacity_integer_fields(data: Any, _params: dict[str, Any]) -> Any:
    """Normalize selected capacity fields used by the legacy sample."""

    for field in [
        ("workcenter", "equipping_time"),
        ("workcenter", "parallelism"),
        ("workcenter", "station_count"),
    ]:
        if field in data.capacity:
            data.capacity[field] = data.capacity[field].map(int).astype(object)
    return data


def validate_batch_productivity_multiple(data: Any, _params: dict[str, Any]) -> Any:
    """Require lot-size batches to align with one-cycle output.

    Business meaning:
        ``batch_size`` is the minimum/integral lot quantity accepted by the
        planning model, while ``productivity`` is the output of one processing
        cycle. If a batch cannot be represented as an integer number of cycles,
        the model entry is semantically inconsistent before solving starts.
    """

    process = data.process
    batch_size = process[("process_adaptor", "batch_size")].values
    productivity = process[("process_adaptor", "productivity")].values
    errors = []
    for index in range(batch_size.shape[0]):
        batch, productivity_item = batch_size[index], productivity[index]
        process_code = _record_label(process, index)
        if productivity_item <= 0:
            errors.append(
                f"{process_code}: productivity must be positive, got {productivity_item}"
            )
            continue
        multiplier = int(np.ceil(batch * 1.0 / productivity_item))
        residue = productivity_item * multiplier - batch
        if residue != 0:
            errors.append(
                f"{process_code}: batch_size={batch} is not an integer multiple "
                f"of productivity={productivity_item}; nearest feasible upper "
                f"batch is {productivity_item * multiplier}, surplus={residue}"
            )
    if errors:
        raise ValueError(
            "Lot-size validation failed before solver entry. "
            "Each process_adaptor.batch_size must be representable as whole "
            "processing cycles. " + " | ".join(errors)
        )
    return data


def validate_demand_batch_multiple(data: Any, _params: dict[str, Any]) -> Any:
    """Require each demand quantity to align with the product lot-size.

    Business meaning:
        This is an optional semantic gate for scenarios that require exact
        integral lots. It should be enabled only when the business wants to
        reject non-multiple demand before optimization. For exploratory lot-size
        planning, recipe constraints may instead allow surplus/shortage and let
        objective_system decide the preferred trade-off.
    """

    process = data.process
    products = data.demand[("product", "id")].values
    quantities = data.demand[("order_item", "number")].values
    errors = []
    for index in range(products.shape[0]):
        records = process[process[("product", "id")] == products[index]]
        product_code = _demand_label(data.demand, index)
        if records.empty:
            errors.append(f"{product_code}: no process_adaptor rows found")
            continue
        batch = records[("process_adaptor", "batch_size")].values[0]
        if batch <= 0:
            errors.append(f"{product_code}: batch_size must be positive, got {batch}")
            continue
        multiplier = int(np.ceil(quantities[index] / batch))
        residue = multiplier * batch - quantities[index]
        if residue != 0:
            errors.append(
                f"{product_code}: demand={quantities[index]} is not an integer "
                f"multiple of batch_size={batch}; nearest feasible upper demand "
                f"is {multiplier * batch}, surplus={residue}"
            )
    if errors:
        raise ValueError(
            "Demand lot-size validation failed before solver entry. "
            "Enable a relaxed demand mode or correct the input demand when "
            "non-multiple lots are allowed operationally. " + " | ".join(errors)
        )
    return data


def register_builtin_preprocessors(registry: PreprocessorRegistry) -> None:
    """Register DecisioCore built-in preprocessing handlers."""

    registry.register("normalize_capacity_integer_fields", normalize_capacity_integer_fields)
    registry.register("validate_batch_productivity_multiple", validate_batch_productivity_multiple)
    registry.register("validate_demand_batch_multiple", validate_demand_batch_multiple)
    registry.register("project_primary_workcenter_per_process", project_primary_workcenter_per_process)
    registry.register("project_demand_to_batch_multiple", project_demand_to_batch_multiple)


def _record_label(frame: Any, index: int) -> str:
    """Return a compact process label for diagnostics."""

    for field in (
        ("process", "code"),
        ("process", "name"),
        ("process_adaptor", "id"),
        ("product", "code"),
        ("product", "name"),
    ):
        if field in frame:
            return f"{field[0]}.{field[1]}={frame[field].values[index]}"
    return f"process_row={index}"


def _demand_label(frame: Any, index: int) -> str:
    """Return a compact demand/product label for diagnostics."""

    for field in (
        ("order_item", "id"),
        ("product", "code"),
        ("product", "name"),
        ("product", "id"),
    ):
        if field in frame:
            return f"{field[0]}.{field[1]}={frame[field].values[index]}"
    return f"demand_row={index}"


def project_primary_workcenter_per_process(data: Any, params: dict[str, Any]) -> Any:
    """Project alternative resource compatibility to one model-entry route.

    Business meaning:
        Standard business data may say that the same process/product can be
        handled by multiple compatible workcenters. GOCK DecisionLayer accepts
        that standardized interface semantics through ``workcenter_with_process``.
        This handler is only a recipe-level projection for demos or local model
        views that intentionally select one primary workcenter per process. It
        does not change the source CSV or data.db, and it must not be understood
        as a global GOCK interface limitation.

    Selection strategy:
        ``priority_then_productivity`` respects the business priority carried by
        process_adaptor.priority first, then chooses higher productivity and
        lower setup time as tie-breakers. ``max_productivity`` keeps the previous
        technical shortcut. ``first`` preserves the current row order. The
        resulting BusinessDataWrapper is still immutable from the caller's
        perspective; a replaced wrapper is returned.
    """

    import dataclasses

    process = data.process
    if process.empty:
        return data

    process_id_field = ("process", "id")
    adaptor_id_field = ("process_adaptor", "id")
    workcenter_id_field = ("workcenter", "id")
    priority_field = ("process_adaptor", "priority")
    productivity_field = ("process_adaptor", "productivity")
    setup_field = ("process_adaptor", "setup_time")

    required = {process_id_field, workcenter_id_field}
    missing = [field for field in required if field not in process]
    if missing:
        raise ValueError(
            "Primary-workcenter projection requires process/workcenter fields; "
            f"missing={missing}"
        )

    strategy = str(params.get("strategy", "priority_then_productivity"))
    working = process.copy()
    working["__source_order"] = range(len(working))

    if strategy == "priority_then_productivity":
        priority = working[priority_field] if priority_field in working else 0
        productivity = (
            working[productivity_field]
            if productivity_field in working else 0
        )
        setup = working[setup_field] if setup_field in working else 0
        working["__rank_priority"] = priority
        working["__rank_productivity"] = productivity
        working["__rank_setup"] = setup
        working = working.sort_values(
            by=[
                process_id_field,
                "__rank_priority",
                "__rank_productivity",
                "__rank_setup",
                "__source_order",
            ],
            ascending=[True, True, False, True, True],
            kind="mergesort",
        )
    elif strategy == "max_productivity":
        productivity = (
            working[productivity_field]
            if productivity_field in working else 0
        )
        setup = working[setup_field] if setup_field in working else 0
        working["__rank_productivity"] = productivity
        working["__rank_setup"] = setup
        working = working.sort_values(
            by=[process_id_field, "__rank_productivity", "__rank_setup", "__source_order"],
            ascending=[True, False, True, True],
            kind="mergesort",
        )
    elif strategy == "first":
        working = working.sort_values(
            by=[process_id_field, "__source_order"],
            ascending=[True, True],
            kind="mergesort",
        )
    else:
        raise ValueError(f"unsupported primary workcenter projection strategy: {strategy}")

    selected = working.drop_duplicates(subset=[process_id_field], keep="first")
    selected_adaptors = set(selected[adaptor_id_field].tolist()) if adaptor_id_field in selected else set()
    selected_processes = set(selected[process_id_field].tolist())
    selected = selected.drop(
        columns=[column for column in selected.columns if isinstance(column, str) and column.startswith("__")]
    )

    grouped = selected.groupby(workcenter_id_field, as_index=False)
    workcenter_with_process = {
        workcenter_id: sorted(records[process_id_field].values)
        for workcenter_id, records in grouped
    }

    bom = data.bom
    if not bom.empty:
        if adaptor_id_field in bom and selected_adaptors:
            bom = bom[bom[adaptor_id_field].isin(selected_adaptors)].copy()
        elif process_id_field in bom:
            bom = bom[bom[process_id_field].isin(selected_processes)].copy()
        dedupe_fields = [field for field in [process_id_field, ("material", "id")] if field in bom]
        if dedupe_fields:
            bom = bom.drop_duplicates(subset=dedupe_fields, keep="first")

    return dataclasses.replace(
        data,
        process=selected.reset_index(drop=True),
        bom=bom.reset_index(drop=True),
        workcenter_with_process=workcenter_with_process,
    )

def project_demand_to_batch_multiple(data: Any, params: dict[str, Any]) -> Any:
    """Project demand quantities to feasible lot multiples.

    Business meaning:
        Manufacturing plans often need whole lots, containers or package
        multiples. Real demand does not always arrive in exact multiples. This
        handler creates a model-entry projection by rounding demand quantities
        to the nearest feasible lot multiple while leaving the source data.db
        untouched. The resulting surplus should be interpreted by downstream
        analysis as inventory, over-production or manual adjustment pressure.
    """

    import dataclasses

    demand = data.demand
    process = data.process
    if demand.empty or process.empty:
        return data

    product_field = ("product", "id")
    quantity_field = ("order_item", "number")
    batch_field = ("process_adaptor", "batch_size")
    if product_field not in demand or quantity_field not in demand:
        raise ValueError("Demand batch projection requires product id and demand quantity fields")
    if product_field not in process or batch_field not in process:
        raise ValueError("Demand batch projection requires process product id and batch_size fields")

    mode = str(params.get("mode", "ceil"))
    if mode != "ceil":
        raise ValueError(f"unsupported demand batch projection mode: {mode}")

    batch_by_product = {}
    for product_id, records in process.groupby(product_field, as_index=False):
        batches = [int(value) for value in records[batch_field].values if int(value) > 0]
        if batches:
            batch_by_product[product_id] = min(batches)

    projected = demand.copy()
    for index, row in projected.iterrows():
        product_id = row[product_field]
        batch = batch_by_product.get(product_id)
        if not batch:
            continue
        quantity = int(row[quantity_field])
        projected.at[index, quantity_field] = int(np.ceil(quantity / batch) * batch)

    return dataclasses.replace(data, demand=projected)