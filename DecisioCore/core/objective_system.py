# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Compatibility facade for the design-aligned objective system."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

try:
    from objective_system.system import ObjectiveSystem as _CanonicalObjectiveSystem
except ModuleNotFoundError:  # pragma: no cover - package import mode
    from ..objective_system.system import ObjectiveSystem as _CanonicalObjectiveSystem


@dataclass(frozen=True)
class ObjectiveTerm:
    """Legacy objective term kept for toolkit/API compatibility."""

    name: str
    weight: float = 1.0
    sense: str = "min"
    target: str | None = None
    normalization: str | None = None
    enabled: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def signed_weight(self) -> float:
        sense = self.sense.lower()
        if sense in {"max", "maximize", "profit", "reward"}:
            return -abs(float(self.weight))
        if sense in {"min", "minimize", "cost", "penalty"}:
            return abs(float(self.weight))
        raise ValueError(f"Unsupported objective sense: {self.sense}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "weight": self.weight,
            "sense": self.sense,
            "target": self.target,
            "normalization": self.normalization,
            "enabled": self.enabled,
            "metadata": dict(self.metadata),
        }


class ObjectiveSystem(_CanonicalObjectiveSystem):
    """
    Backward-compatible alias over `DecisioCore.objective_system.ObjectiveSystem`.
    """

    @classmethod
    def from_config(cls, config: Any) -> "ObjectiveSystem":

        if isinstance(config, cls):
            return config

        canonical = _CanonicalObjectiveSystem.from_config(
            _coerce_legacy_config(config)
        )
        canonical.__class__ = cls

        return canonical


def _coerce_legacy_config(config: Any) -> Any:
    if isinstance(config, ObjectiveTerm):
        return {"terms": [config.to_dict()]}

    if isinstance(config, dict):
        return config

    if isinstance(config, (list, tuple)):
        terms = [
            item.to_dict() if isinstance(
                item, ObjectiveTerm
            ) else item for item in config
        ]
        return {"terms": terms}

    return config
