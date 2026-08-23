# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Runtime auditor for recording action execution events and outcomes."""

from __future__ import annotations

import threading
from typing import Any


class Auditor:
    """Thread-safe audit record collector."""

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def record(self, record: dict[str, Any]) -> None:
        with self._lock:
            self.records.append(record)

    def clear(self) -> None:
        with self._lock:
            self.records.clear()
