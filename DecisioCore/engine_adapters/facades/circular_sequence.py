# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Circular sequence engine facade."""

try:
    from ..circular_sequence_engine import CircularSequenceEngine
except ImportError:  # pragma: no cover
    from engine_adapters.circular_sequence_engine import CircularSequenceEngine

__all__ = ["CircularSequenceEngine"]
