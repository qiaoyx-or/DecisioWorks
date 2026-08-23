# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Validation helpers for standardized business data packages."""

from __future__ import annotations

from typing import Iterable

import pandas as pd

try:
    from .contracts import REQUIRED_BUSINESS_DATASETS
    from .models import BusinessDataWrapper
except ImportError:  # pragma: no cover
    from data_layer.contracts import REQUIRED_BUSINESS_DATASETS
    from data_layer.models import BusinessDataWrapper


class DataValidationError(ValueError):
    """Raised when a business data package violates the interface contract."""


def require_columns(
        df: pd.DataFrame,
        columns: Iterable[tuple[str, str]],
        *,
        name: str
) -> None:
    missing = [
        column for column in columns if column not in df.columns
    ]

    if missing:
        raise DataValidationError(
            f"{name} is missing required columns: {missing}"
        )


def validate_business_data(data: BusinessDataWrapper) -> None:
    """Validate that the standard datasets exist and are DataFrames."""

    for name in REQUIRED_BUSINESS_DATASETS:
        value = getattr(data, name, None)
        if not isinstance(value, pd.DataFrame):
            raise DataValidationError(
                f"{name} must be a pandas DataFrame"
            )
