from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class FactorStatus(str, Enum):
    ENABLED = "ENABLED"
    DISABLED = "DISABLED"


class FactorSource(str, Enum):
    PRESET = "PRESET"
    CONSTRUCTED = "CONSTRUCTED"


class OptimizationDirection(str, Enum):
    MINIMIZE = "minimize"
    MAXIMIZE = "maximize"


@dataclass(frozen=True)
class DecisionElement:
    """Atomic decision information used to construct a decision factor."""

    id: str
    type: str
    impact: float
    variables: tuple[Any, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not str(self.id).strip():
            raise ValueError("DecisionElement.id must not be empty")

        if not str(self.type).strip():
            raise ValueError("DecisionElement.type must not be empty")

        object.__setattr__(self, "id", str(self.id))
        object.__setattr__(self, "type", str(self.type))
        object.__setattr__(self, "impact", float(self.impact))
        object.__setattr__(self, "variables", tuple(self.variables or ()))
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    @classmethod
    def from_config(cls, config: Any) -> "DecisionElement":
        if isinstance(config, DecisionElement):
            return config

        if isinstance(config, dict):
            return cls(
                id=str(
                    config.get("id") or config.get("name") or config.get("type")
                ),
                type=str(
                    config.get("type", config.get("kind", "DecisionElement"))
                ),
                impact=float(config.get("impact", config.get("weight", 1.0))),
                variables=tuple(config.get("variables", ())),
                metadata={
                    key: value for key, value in config.items()
                    if key not in {
                            "id",
                            "name",
                            "type",
                            "kind",
                            "impact",
                            "weight",
                            "variables"
                    }
                },
            )

        raise TypeError(f"Unsupported decision element config: {config!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "impact": self.impact,
            "variables": list(self.variables),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class DecisionFactor:
    """
    Immutable decision-factor contract aligned with the objective-system design.
    """

    id: str
    name: str
    status: FactorStatus
    weight: float
    source: FactorSource
    normalized_weight: float = 0.0
    elements: tuple[DecisionElement, ...] = field(default_factory=tuple)
    constraints: tuple[str, ...] = field(default_factory=tuple)
    created_by: str = "system"
    version: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not str(self.id).strip():
            raise ValueError("DecisionFactor.id must not be empty")

        if not str(self.name).strip():
            raise ValueError("DecisionFactor.name must not be empty")

        weight = float(self.weight)
        normalized_weight = float(self.normalized_weight)
        if weight < 0:
            raise ValueError("DecisionFactor.weight must be non-negative")

        if normalized_weight < 0:
            raise ValueError(
                "DecisionFactor.normalized_weight must be non-negative"
            )

        status = self.status if isinstance(
            self.status, FactorStatus
        ) else FactorStatus(str(self.status).upper())
        source = self.source if isinstance(
            self.source, FactorSource
        ) else FactorSource(str(self.source).upper())

        object.__setattr__(self, "id", str(self.id))
        object.__setattr__(self, "name", str(self.name))
        object.__setattr__(self, "status", status)
        object.__setattr__(self, "source", source)
        object.__setattr__(self, "weight", weight)
        object.__setattr__(self, "normalized_weight", normalized_weight)
        object.__setattr__(
            self,
            "elements",
            tuple(DecisionElement.from_config(el) for el in self.elements)
        )
        object.__setattr__(
            self, "constraints", tuple(str(item) for item in self.constraints)
        )
        object.__setattr__(self, "created_by", str(self.created_by))
        object.__setattr__(self, "version", int(self.version))
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    @property
    def is_enabled(self) -> bool:
        return self.status == FactorStatus.ENABLED

    @classmethod
    def from_config(cls, config: Any) -> "DecisionFactor":

        if isinstance(config, DecisionFactor):
            return config

        if not isinstance(config, dict):
            raise TypeError(
                f"Unsupported decision factor config: {config!r}"
            )

        name = str(
            config.get("name") or config.get("id") or config.get("factor")
        )
        factor_id = str(config.get("id") or name)

        return cls(
            id=factor_id,
            name=name,
            status=config.get("status", FactorStatus.ENABLED),
            weight=float(config.get("weight", 1.0)),
            source=config.get("source", FactorSource.PRESET),
            normalized_weight=float(config.get("normalized_weight", 0.0)),
            elements=tuple(
                DecisionElement.from_config(el) for el in config.get(
                    "elements", ()
                )
            ),
            constraints=tuple(config.get("constraints", ())),
            created_by=str(config.get("created_by", "system")),
            version=int(config.get("version", 1)),
            metadata={
                **dict(config.get("metadata", {}) or {}),
                **{
                    key: value for key, value in config.items()
                    if key not in {
                        "id", "name", "factor", "status", "weight",
                        "source", "normalized_weight",
                        "elements", "constraints", "created_by",
                        "version", "metadata",
                    }
                },
            },
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status.value,
            "weight": self.weight,
            "source": self.source.value,
            "normalized_weight": self.normalized_weight,
            "elements": [element.to_dict() for element in self.elements],
            "constraints": list(self.constraints),
            "created_by": self.created_by,
            "version": self.version,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class ObjectiveTemplate:
    """Reusable objective preference profile.

    Design alignment: templates carry factor sets, weights, optimization
    direction, and solver parameters so users can switch business priorities
    without rewriting solver-layer code.
    """

    id: str
    name: str
    factors: tuple[DecisionFactor, ...] = field(default_factory=tuple)
    direction: OptimizationDirection = OptimizationDirection.MINIMIZE
    solver_config: dict[str, Any] = field(default_factory=dict)
    applies_to: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not str(self.id).strip():
            raise ValueError("ObjectiveTemplate.id must not be empty")
        if not str(self.name).strip():
            raise ValueError("ObjectiveTemplate.name must not be empty")

        direction = self.direction if isinstance(
            self.direction, OptimizationDirection
        ) else OptimizationDirection(str(self.direction).lower())

        object.__setattr__(self, "id", str(self.id))
        object.__setattr__(self, "name", str(self.name))
        object.__setattr__(
            self,
            "factors",
            tuple(DecisionFactor.from_config(factor) for factor in self.factors)
        )
        object.__setattr__(self, "direction", direction)
        object.__setattr__(self, "solver_config", dict(self.solver_config or {}))
        object.__setattr__(
            self,
            "applies_to",
            _normalize_engine_keys(self.applies_to)
        )
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    @classmethod
    def from_config(cls, config: Any) -> "ObjectiveTemplate":
        if isinstance(config, ObjectiveTemplate):
            return config
        if not isinstance(config, dict):
            raise TypeError(f"Unsupported objective template config: {config!r}")

        template_id = str(config.get("id") or config.get("name"))
        return cls(
            id=template_id,
            name=str(config.get("name") or template_id),
            factors=tuple(
                DecisionFactor.from_config(factor)
                for factor in config.get("factors", ())
            ),
            direction=config.get(
                "direction",
                config.get("optimization_direction", OptimizationDirection.MINIMIZE)
            ),
            solver_config=dict(config.get("solver_config", {}) or {}),
            applies_to=config.get("applies_to", config.get("engine_type", ())),
            metadata={
                **dict(config.get("metadata", {}) or {}),
                **{
                    key: value for key, value in config.items()
                    if key not in {
                        "id", "name", "factors", "direction",
                        "optimization_direction", "solver_config",
                        "applies_to", "engine_type", "metadata",
                    }
                },
            },
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "factors": [factor.to_dict() for factor in self.factors],
            "direction": self.direction.value,
            "solver_config": dict(self.solver_config),
            "applies_to": list(self.applies_to),
            "metadata": dict(self.metadata),
        }


def _normalize_engine_keys(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        raw_items = (value,)
    else:
        raw_items = tuple(value)
    return tuple(
        _normalize_engine_key(item) for item in raw_items
        if str(item).strip()
    )


def _normalize_engine_key(value: Any) -> str:
    return str(value).strip().lower().replace("-", "_")


@dataclass(frozen=True)
class SolverPayload:
    """
    Solver-agnostic request payload produced by the objective system.
    """

    objective_expression: Any
    direction: OptimizationDirection
    solver_config: dict[str, Any]
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        direction = self.direction if isinstance(
            self.direction, OptimizationDirection
        ) else OptimizationDirection(str(self.direction).lower())

        object.__setattr__(self, "direction", direction)
        object.__setattr__(self, "solver_config", dict(self.solver_config or {}))
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "objective_expression": self.objective_expression,
            "direction": self.direction.value,
            "solver_config": dict(self.solver_config),
            "metadata": dict(self.metadata),
        }
