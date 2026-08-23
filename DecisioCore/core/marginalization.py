# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Compatibility facade for canonical marginal_control implementations."""

from __future__ import annotations

try:
    from marginal_control.report import (
        BoundaryControl,
        BoundaryExchange,
        Label,
        MarginalizationReport,
    )
except ModuleNotFoundError:  # pragma: no cover - package import mode
    from ..marginal_control.report import (
        BoundaryControl,
        BoundaryExchange,
        Label,
        MarginalizationReport,
    )

__all__ = [
    "BoundaryControl",
    "BoundaryExchange",
    "Label",
    "MarginalizationReport",
]
