# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Registry for named business-data preprocessors."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


Preprocessor = Callable[[Any, dict[str, Any]], Any]


class PreprocessorRegistry:
    """Register and resolve named preprocessing handlers."""

    def __init__(self) -> None:
        self._handlers: dict[str, Preprocessor] = {}

    def register(
        self,
        name: str,
        handler: Preprocessor,
        *,
        replace: bool = False,
    ) -> None:
        key = str(name).strip()
        if not key:
            raise ValueError("preprocessor name is required")
        if key in self._handlers and not replace:
            raise ValueError(f"preprocessor already registered: {key}")
        self._handlers[key] = handler

    def resolve(self, name: str) -> Preprocessor:
        key = str(name).strip()
        try:
            return self._handlers[key]
        except KeyError as exc:
            raise KeyError(f"unknown preprocessor: {key}") from exc

    def names(self) -> list[str]:
        return sorted(self._handlers)
