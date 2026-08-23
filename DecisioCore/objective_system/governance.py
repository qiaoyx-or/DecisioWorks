from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Literal

from .models import DecisionFactor


ZeroWeightPolicy = Literal["equal", "zero", "error"]


def normalize_weights(
    factors: list[DecisionFactor],
    *,
    zero_policy: ZeroWeightPolicy = "equal",
    lower_bounds: dict[str, float] | None = None,
    upper_bounds: dict[str, float] | None = None,
) -> list[DecisionFactor]:
    """Normalize enabled factor weights for objective reconstruction.

    Design alignment: this is the weight-governance gate before the second
    operator. It supports optional bound clipping, sum-to-one normalization,
    and deterministic
    equal allocation when all enabled weights collapse to zero.
    """

    enabled_factors = [
        factor for factor in factors if factor.is_enabled
    ]
    if not enabled_factors:
        return [
            replace(factor, normalized_weight=0.0) for factor in factors
        ]

    clipped_weights: dict[str, float] = {}
    for factor in enabled_factors:
        lower = _bound_for_factor(lower_bounds, factor, default=0.0)
        upper = _bound_for_factor(upper_bounds, factor, default=None)
        if upper is not None and upper < lower:
            raise ValueError(
                f"Weight upper bound is lower than lower bound for {factor.id}"
            )

        value = max(float(factor.weight), lower)
        if upper is not None:
            value = min(value, upper)
        clipped_weights[factor.id] = value

    total = sum(clipped_weights.values())
    if total <= 0:
        if zero_policy == "error":
            raise ValueError(
                "Cannot normalize enabled factors whose total weight is zero"
            )

        if zero_policy == "zero":
            return [
                replace(factor, normalized_weight=0.0) for factor in factors
            ]

        if zero_policy != "equal":
            raise ValueError(
                f"Unsupported zero weight policy: {zero_policy}"
            )

        equal_weight = 1.0 / len(enabled_factors)
        return [
            replace(
                factor,
                normalized_weight=equal_weight if factor.is_enabled else 0.0
            ) for factor in factors
        ]

    return [
        replace(
            factor,
            normalized_weight=(
                clipped_weights[factor.id] / total if factor.is_enabled else 0.0
            )
        ) for factor in factors
    ]


def _bound_for_factor(
    bounds: dict[str, float] | None,
    factor: DecisionFactor,
    *,
    default: float | None,
) -> float | None:
    if not bounds:
        return default

    for key in (factor.id, factor.name):
        if key in bounds:
            return float(bounds[key])

    return default


def sensitivity_scan(
    target_factor_id: str,
    factor_set: list[DecisionFactor],
    step_delta: float,
    lower_bound: float,
    upper_bound: float,
    solve_callback: Callable[[list[DecisionFactor]], dict[str, float]],
) -> list[dict[str, Any]]:
    """Scan target-factor weights and return deterministic trade-off data."""

    if step_delta <= 0:
        raise ValueError("step_delta must be positive")

    if lower_bound > upper_bound:
        raise ValueError("lower_bound must be less than or equal to upper_bound")

    if not any(factor.id == target_factor_id for factor in factor_set):
        raise ValueError(f"Target factor not found: {target_factor_id}")

    step_count = int((upper_bound - lower_bound) / step_delta) + 1
    candidate_values = [
        lower_bound + index * step_delta for index in range(step_count)
    ]
    if not candidate_values or candidate_values[-1] < upper_bound:
        candidate_values.append(upper_bound)

    results: list[dict[str, Any]] = []
    for value in candidate_values:
        target_weight = min(value, upper_bound)
        test_factors = [
            replace(
                factor,
                weight=target_weight
            ) if factor.id == target_factor_id else factor for factor in factor_set
        ]
        normalized_test_factors = normalize_weights(test_factors)
        kpis = solve_callback(normalized_test_factors)
        if not isinstance(kpis, dict):
            raise ValueError("solve_callback must return a KPI dictionary")

        results.append({
            "target_factor_id": target_factor_id,
            "target_weight": round(target_weight, 10),
            "normalized_weights": {
                factor.id: factor.normalized_weight for factor in normalized_test_factors
            },
            "kpis": dict(kpis),
        })

    return results
