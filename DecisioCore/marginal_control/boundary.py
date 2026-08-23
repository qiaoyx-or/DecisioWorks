from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass(frozen=True)
class Margin:
    """
    Margin channel for exchanging information with an optimization model.

    Design alignment:
        The collaborative-optimization design describes 边缘 as the channel
        between an optimization model and external decision consensus, business
        preference, decision experience, or other focused significant features.
        DecisioCore uses ``Margin`` as the canonical API name for this concept.
    """

    id: str
    variable_indices: tuple[int, ...]
    description: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not str(self.id).strip():
            raise ValueError("Margin.id must not be empty")

        indices = tuple(int(index) for index in self.variable_indices)
        if any(index < 0 for index in indices):
            raise ValueError("Margin.variable_indices must be non-negative")

        object.__setattr__(self, "id", str(self.id))
        object.__setattr__(self, "variable_indices", indices)
        object.__setattr__(self, "description", str(self.description))
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "variable_indices": list(self.variable_indices),
            "description": self.description,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class Boundary:
    """
    Boundary that carries preference, state, or constraint information on a Margin.

    Design alignment:
        A boundary is the information carrier on a Margin. It can express
        a preference, an expert-control range, a consensus fragment, or a
        risk-control rule. ``lower_bound`` and ``upper_bound`` are optimization
        boundary-setting fields carried by this payload; they are not the
        semantic meaning of marginal_control itself, and they do not imply a
        direct mapping to GOCK variables or constraints.
    """

    margin_id: str
    lower_bound: float
    upper_bound: float
    mapping_func: Callable[..., Any] | None = None
    is_soft: bool = True
    penalty_weight: float = 1.0
    target_value: float | None = None
    kind: str = "control"
    metadata: dict[str, Any] = field(default_factory=dict)
    id: str = ""
    expression_key: str = ""
    group_id: str = ""

    def __post_init__(self) -> None:
        if not str(self.margin_id).strip():
            raise ValueError("Boundary.margin_id must not be empty")

        lower = float(self.lower_bound)
        upper = float(self.upper_bound)
        if lower > upper:
            raise ValueError("Boundary.lower_bound must be <= upper_bound")

        penalty = float(self.penalty_weight)
        if penalty < 0:
            raise ValueError("Boundary.penalty_weight must be non-negative")

        object.__setattr__(self, "margin_id", str(self.margin_id))
        object.__setattr__(self, "lower_bound", lower)
        object.__setattr__(self, "upper_bound", upper)
        object.__setattr__(self, "penalty_weight", penalty)
        object.__setattr__(self, "kind", str(self.kind or "control"))
        object.__setattr__(self, "metadata", dict(self.metadata or {}))
        object.__setattr__(self, "id", str(self.id or ""))
        object.__setattr__(self, "expression_key", str(self.expression_key or ""))
        object.__setattr__(self, "group_id", str(self.group_id or ""))

    def to_dict(self) -> dict[str, Any]:
        return {
            "margin_id": self.margin_id,
            "lower_bound": self.lower_bound,
            "upper_bound": self.upper_bound,
            "is_soft": self.is_soft,
            "penalty_weight": self.penalty_weight,
            "target_value": self.target_value,
            "kind": self.kind,
            "metadata": dict(self.metadata),
            "id": self.id,
            "expression_key": self.expression_key,
            "group_id": self.group_id,
        }


@dataclass(frozen=True)
class BoundaryConstraint:
    """Solver-agnostic optimization boundary-setting payload.

    The name is kept for API compatibility. The payload records optimization
    boundary settings and adapter handoff data; it is not evidence that a
    marginal-control Boundary has been directly translated into a GOCK
    constraint.
    """

    margin_id: str
    variable_indices: tuple[int, ...]
    lower_bound: float
    upper_bound: float
    is_soft: bool
    penalty_weight: float
    expression: Any | None = None
    reachability: str = "unknown"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "boundary_constraint",
            "margin_id": self.margin_id,
            "variable_indices": list(self.variable_indices),
            "lower_bound": self.lower_bound,
            "upper_bound": self.upper_bound,
            "is_soft": self.is_soft,
            "penalty_weight": self.penalty_weight,
            "expression": self.expression,
            "reachability": self.reachability,
            "metadata": dict(self.metadata),
        }
