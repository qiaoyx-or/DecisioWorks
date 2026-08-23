# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Public data models for the data layer.

This module keeps the data contract visible without duplicating the legacy
SQLite importer implementation.
"""

try:
    from .sqlite_loader import BusinessDataWrapper
except ImportError:  # pragma: no cover - supports direct module execution
    from data_layer.sqlite_loader import BusinessDataWrapper

__all__ = ["BusinessDataWrapper"]
