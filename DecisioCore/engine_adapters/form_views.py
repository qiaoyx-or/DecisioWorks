# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Model-entry views for GOCK Form construction.

The standardized data interface may keep several ``process_adaptor`` rows for
one logical process when the process can run on compatible workcenters. GOCK's
DecisionLayer consumes that business meaning through ``workcenter_with_process``
and per-workcenter process rows.

Form embedding, however, needs one property vector per logical process id. This
module creates that temporary property view at the adapter boundary without
changing the source ``data.db`` or the runtime business-data object.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
from typing import Iterator

import pandas as pd


MULTI_WORKCENTER_PROCESS_VIEW_CAPABILITY = "multi_workcenter_process_view"


def process_form_property_view(data):
    """Return a business-data copy whose process table is unique by process id.

    The returned object is only for GOCK Form property embedding. It preserves
    the original ``workcenter_with_process`` and all other tables, so resource
    compatibility remains available to the DecisionLayer setup flow.
    """

    process = getattr(data, "process", None)
    process_field = getattr(data, "process_field", ("process", "id"))
    if process is None or getattr(process, "empty", True):
        return data
    if process_field not in process:
        return data
    if not process[process_field].duplicated().any():
        return data

    property_fields = [
        field for field in getattr(data, "property_fields", [])
        if field in process and field != process_field
    ]
    _validate_duplicate_process_properties(
        process,
        process_field,
        property_fields,
    )
    form_process = process.drop_duplicates(
        subset=[process_field],
        keep="first",
    ).copy()
    return replace(data, process=form_process)


@contextmanager
def unique_process_form_view(engine) -> Iterator[None]:
    """Temporarily expose a process-unique view while GOCK builds a Form."""

    original = engine.business_data
    view = process_form_property_view(original)
    if view is original:
        yield
        return

    _record_multi_workcenter_process_view(engine)
    engine._business_data = view
    try:
        yield
    finally:
        engine._business_data = original


def _record_multi_workcenter_process_view(engine) -> None:
    """Record and gate the multi-workcenter Form view when it is actually used."""

    recorder = getattr(engine, "record_license_capability", None)
    if callable(recorder):
        recorder(MULTI_WORKCENTER_PROCESS_VIEW_CAPABILITY)

    gate = getattr(engine, "require_current_execution_license", None)
    if callable(gate):
        gate()


def _validate_duplicate_process_properties(
    process: pd.DataFrame,
    process_field,
    property_fields: list,
) -> None:
    """Reject contradictory property rows for the same process id."""

    if not property_fields:
        return

    fields = [process_field] + property_fields
    unique_property_rows = process[fields].drop_duplicates()
    counts = unique_property_rows.groupby(process_field).size()
    conflicts = counts[counts > 1]
    if conflicts.empty:
        return

    conflict_ids = [int(value) for value in conflicts.index[:10]]
    raise ValueError(
        "Process property view is ambiguous: the same process id has different "
        "property values across compatible workcenter rows. Use one logical "
        "process id for identical business properties, or create separate "
        f"process ids for different operations. process_ids={conflict_ids}"
    )
