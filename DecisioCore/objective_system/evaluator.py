from __future__ import annotations

from typing import Any

from .manager import DecisionFactorManager


class ResultEvaluator:
    """
    Post-solve evaluator for KPI extraction and factor contribution analysis.
    """

    def __init__(self, manager: DecisionFactorManager):
        self.manager = manager

    def evaluate(self, solve_result: Any) -> dict[str, Any]:
        warnings: list[str] = []
        kpis = self._extract_kpis(solve_result, warnings)
        contributions = self._analyze_factors(solve_result, warnings)

        return {
            "quantification": kpis,
            "factor_contributions": contributions,
            "objective_summary": {
                "factor_count": len(self.manager.query_all()),
                "enabled_factor_count": len(self.manager.query_enabled()),
                "total_contribution": sum(contributions.values()),
            },
            "warnings": warnings,
        }

    def _coerce_result(self, solve_result: Any) -> dict[str, Any]:
        if solve_result is None:
            return {}

        if isinstance(solve_result, dict):
            return dict(solve_result)

        if hasattr(solve_result, "to_dict"):
            value = solve_result.to_dict()
            if isinstance(value, dict):
                return value

        result: dict[str, Any] = {}
        for attr in ("kpis", "metrics", "objective_value", "values", "variables"):
            if hasattr(solve_result, attr):
                result[attr] = getattr(solve_result, attr)

        return result

    def _extract_kpis(
            self,
            solve_result: Any, warnings: list[str] | None = None
    ) -> dict[str, float]:
        data = self._coerce_result(solve_result)
        raw = data.get("kpis", data.get("metrics", {}))
        if not isinstance(raw, dict):
            if warnings is not None:
                warnings.append(
                    "solve_result kpis/metrics is not a dictionary"
                )
            return {}

        kpis: dict[str, float] = {}
        for key, value in raw.items():
            try:
                kpis[str(key)] = float(value)
            except (TypeError, ValueError):
                if warnings is not None:
                    warnings.append(
                        f"KPI {key!r} is not numeric and was skipped"
                    )

        return kpis

    def _analyze_factors(
            self,
            solve_result: Any, warnings: list[str] | None = None
    ) -> dict[str, float]:
        data = self._coerce_result(solve_result)
        values = data.get("values", data.get("variables", {}))
        if not isinstance(values, dict):
            values = {}

        contributions: dict[str, float] = {}
        for factor in self.manager.query_enabled():
            contribution = 0.0
            for element in factor.elements:
                variable_multiplier = 1.0
                if element.variables:
                    variable_multiplier = 0.0
                    for variable in element.variables:
                        try:
                            variable_multiplier += float(values.get(variable, 1.0))
                        except (TypeError, ValueError):
                            variable_multiplier += 1.0
                            if warnings is not None:
                                warnings.append(
                                    f"Variable {variable!r} is not numeric and defaulted to 1.0"
                                )

                contribution += factor.normalized_weight * element.impact * variable_multiplier

            contributions[factor.id] = contribution

        return contributions
