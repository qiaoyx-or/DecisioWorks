# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Adapter protocol for external data sources."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class DataAdapter(Protocol):
    def load(self, **kwargs):
        """Load external data into the standard interface representation."""

    def save_result(self, records) -> None:
        """Persist planning records back to the external data source."""
