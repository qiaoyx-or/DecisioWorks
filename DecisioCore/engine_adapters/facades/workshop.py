# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Workshop planning engine facade."""

try:
    from ..workshop_engine import WorkshopEngine
except ImportError:  # pragma: no cover
    from engine_adapters.workshop_engine import WorkshopEngine

__all__ = ["WorkshopEngine"]
