# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Context merge helpers for combining action outputs and execution branches."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from core.context import DecisionContext


class ContextMerger:
    """
    Merge branch contexts back into a base context with deterministic rules.
    """

    def merge(
            self,
            base: DecisionContext,
            other: DecisionContext,
            *,
            source: str | None = None
    ) -> DecisionContext:

        base.inputs = self._merge_dict(
            base.inputs, other.inputs, overwrite=False
        )
        base.derived = self._merge_dict(
            base.derived, other.derived, overwrite=True
        )
        base.constraints = self._merge_dict(
            base.constraints, other.constraints, overwrite=True
        )
        base.solutions = self._extend_unique(base.solutions, other.solutions)
        base.disturbances = self._extend_unique(
            base.disturbances, other.disturbances
        )
        base.history = self._extend_unique(base.history, other.history)
        base.metadata = self._merge_metadata(base.metadata, other.metadata)
        if other.objective is not None:
            base.objective = deepcopy(other.objective)

        if other.best_solution is not None:
            base.best_solution = deepcopy(other.best_solution)

        if source:
            base.metadata.setdefault("merge_sources", []).append(source)

        return base

    def merge_many(
            self,
            base: DecisionContext,
            contexts: list[DecisionContext]
    ) -> DecisionContext:
        for index, ctx in enumerate(contexts):
            self.merge(base, ctx, source=f"branch_{index}")
        return base

    def _merge_metadata(
            self,
            base: dict[str, Any],
            other: dict[str, Any]
    ) -> dict[str, Any]:
        result = deepcopy(base)
        for key, value in other.items():
            if key in {"created_at", "execution_mode"} and key in result:
                continue
            if key in {
                    "action_history",
                    "capability_history",
                    "errors",
                    "fsm_trace",
                    "merge_sources"
            }:
                result[key] = self._extend_unique(
                    result.get(key, []), value or []
                )
            else:
                result[key] = self._merge_value(
                    result.get(key), value, overwrite=True
                )

        return result

    def _merge_dict(
            self,
            base: dict[str, Any],
            other: dict[str, Any],
            *,
            overwrite: bool
    ) -> dict[str, Any]:
        result = deepcopy(base)
        for key, value in other.items():
            result[key] = self._merge_value(
                result.get(key), value, overwrite=overwrite
            )

        return result

    def _merge_value(self, base: Any, other: Any, *, overwrite: bool) -> Any:
        if base is None:
            return deepcopy(other)

        if isinstance(base, dict) and isinstance(other, dict):
            return self._merge_dict(base, other, overwrite=overwrite)

        if isinstance(base, list) and isinstance(other, list):
            return self._extend_unique(base, other)

        return deepcopy(other) if overwrite else deepcopy(base)

    def _extend_unique(self, base: list[Any], other: list[Any]) -> list[Any]:
        result = deepcopy(base)
        for item in other:
            if item not in result:
                result.append(deepcopy(item))

        return result
