from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable
import uuid

from .models import (
    DecisionElement,
    DecisionFactor,
    FactorSource,
    FactorStatus,
    OptimizationDirection,
    SolverPayload,
)


FirstOperatorFn = Callable[..., DecisionFactor]
SecondOperatorFn = Callable[..., SolverPayload]


class FirstOperator:
    """First operator: construct a decision factor from decision elements."""

    @staticmethod
    def apply_sum(
        elements: list[DecisionElement],
        name: str,
        weight: float = 1.0,
        *,
        factor_id: str | None = None,
        source: FactorSource = FactorSource.CONSTRUCTED,
        constraints: tuple[str, ...] = (),
        metadata: dict[str, Any] | None = None,
    ) -> DecisionFactor:
        return DecisionFactor(
            id=factor_id or f"factor_{uuid.uuid4().hex[:8]}",
            name=name,
            status=FactorStatus.ENABLED,
            weight=weight,
            source=source,
            elements=tuple(elements),
            constraints=constraints,
            metadata=metadata or {},
        )

    @staticmethod
    def apply_abs_sum(
        elements: list[DecisionElement],
        name: str,
        weight: float = 1.0,
        *,
        factor_id: str | None = None,
        source: FactorSource = FactorSource.CONSTRUCTED,
        constraints: tuple[str, ...] = (),
        metadata: dict[str, Any] | None = None,
    ) -> DecisionFactor:
        """Construct a factor after converting element impacts to absolutes."""

        normalized_elements = [
            replace(element, impact=abs(element.impact)) for element in elements
        ]
        return FirstOperator.apply_sum(
            normalized_elements,
            name,
            weight,
            factor_id=factor_id,
            source=source,
            constraints=constraints,
            metadata={**dict(metadata or {}), "first_operator": "abs_sum"},
        )


class SecondOperator:
    """Second operator: compile enabled factors into an objective payload."""

    @staticmethod
    def build_linear_objective(
        enabled_factors: list[DecisionFactor],
        solver_api: Any = None,
    ) -> Any:
        """Build a linear weighted-sum objective.

        Design alignment: this is the default second operator. It keeps the
        target-system layer solver-agnostic, while still allowing an injected
        adapter to translate terms into a concrete solver expression.
        """

        terms: list[dict[str, Any]] = []
        solver_terms: list[Any] = []
        for factor in enabled_factors:
            if factor.normalized_weight == 0:
                continue

            element_terms = []
            for element in factor.elements:
                variables = []
                resolved_variables = []
                for variable in element.variables:
                    variables.append(variable)
                    if solver_api is not None and hasattr(
                            solver_api, "resolve_variable"
                    ):
                        resolved_variables.append(
                            solver_api.resolve_variable(variable)
                        )
                    else:
                        resolved_variables.append(variable)

                element_term = {
                    "element_id": element.id,
                    "type": element.type,
                    "impact": element.impact,
                    "variables": list(variables),
                    "metadata": dict(element.metadata),
                }
                element_terms.append(element_term)
                solver_terms.append({
                    "coefficient": factor.normalized_weight * element.impact,
                    "variables": resolved_variables,
                    "factor_id": factor.id,
                    "element_id": element.id,
                })

            terms.append({
                "factor_id": factor.id,
                "factor_name": factor.name,
                "normalized_weight": factor.normalized_weight,
                "elements": element_terms,
            })

        expression = {
            "type": "linear_weighted_sum",
            "terms": terms,
        }
        if solver_api is not None and hasattr(solver_api, "linear_sum"):
            return solver_api.linear_sum(solver_terms)

        return expression

    @classmethod
    def compile_payload(
        cls,
        enabled_factors: list[DecisionFactor],
        solver_config: dict[str, Any] | None = None,
        solver_api: Any = None,
        direction: OptimizationDirection = OptimizationDirection.MINIMIZE,
    ) -> SolverPayload:
        expr = cls.build_linear_objective(enabled_factors, solver_api)
        metadata = {
            "enabled_factor_count": len(enabled_factors),
            "expression_backend": "solver_api" if solver_api is not None and hasattr(
                solver_api, "linear_sum"
            ) else "dict",
            "second_operator": "linear_weighted_sum",
            "zero_weight_factor_count": sum(1 for factor in enabled_factors if factor.normalized_weight == 0),
        }

        return SolverPayload(
            objective_expression=expr,
            direction=direction,
            solver_config=dict(solver_config or {}),
            metadata=metadata,
        )


class OperatorRegistry:
    """Registry for built-in and custom objective-system operators.

    Design alignment: the design describes default, selected built-in, and
    custom first/second operators. The registry keeps that extension point
    explicit without exposing GOCK internals.
    """

    def __init__(self) -> None:
        self._first: dict[str, FirstOperatorFn] = {
            "sum": FirstOperator.apply_sum,
            "abs_sum": FirstOperator.apply_abs_sum,
        }
        self._second: dict[str, SecondOperatorFn] = {
            "linear": SecondOperator.compile_payload,
            "linear_weighted_sum": SecondOperator.compile_payload,
            "weighted_sum": SecondOperator.compile_payload,
        }

    def register_first(self, name: str, operator: FirstOperatorFn) -> None:
        self._first[_normalize_operator_name(name)] = operator

    def register_second(self, name: str, operator: SecondOperatorFn) -> None:
        self._second[_normalize_operator_name(name)] = operator

    def first_names(self) -> list[str]:
        return sorted(self._first)

    def second_names(self) -> list[str]:
        return sorted(self._second)

    def apply_first(
            self,
            name: str,
            elements: list[DecisionElement],
            factor_name: str,
            weight: float = 1.0,
            **kwargs: Any,
    ) -> DecisionFactor:
        operator_name = _normalize_operator_name(name)
        try:
            operator = self._first[operator_name]
        except KeyError as exc:
            raise ValueError(f"Unsupported first operator: {name}") from exc

        return operator(elements, factor_name, weight, **kwargs)

    def compile_second(
            self,
            name: str,
            *,
            enabled_factors: list[DecisionFactor],
            solver_config: dict[str, Any] | None = None,
            solver_api: Any = None,
            direction: OptimizationDirection = OptimizationDirection.MINIMIZE,
    ) -> SolverPayload:
        operator_name = _normalize_operator_name(name)
        try:
            operator = self._second[operator_name]
        except KeyError as exc:
            raise ValueError(f"Unsupported second operator: {name}") from exc

        payload = operator(
            enabled_factors=enabled_factors,
            solver_config=solver_config,
            solver_api=solver_api,
            direction=direction,
        )
        payload.metadata.setdefault("second_operator", operator_name)
        return payload


def _normalize_operator_name(name: str) -> str:
    return str(name or "").strip().lower().replace("-", "_")
