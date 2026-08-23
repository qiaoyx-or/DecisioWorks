from __future__ import annotations

from typing import Any

from .models import (
    DecisionElement,
    DecisionFactor
)
from .operators import FirstOperator


class ConstraintRelaxer:
    """Hard-constraint softening helper for the objective-system framework."""

    def __init__(
            self,
            *,
            penalty_weight: float = 10000.0,
            slack_prefix: str = "slack"
    ) -> None:
        if penalty_weight < 0:
            raise ValueError("penalty_weight must be non-negative")

        self.penalty_weight = float(penalty_weight)
        self.slack_prefix = str(slack_prefix)

    def build_relaxation_record(
        self,
        constraint_id: str,
        lhs: Any,
        rhs: float,
        *,
        slack_variable: str | None = None,
        penalty_weight: float | None = None,
    ) -> dict[str, Any]:

        slack_var = slack_variable or f"{self.slack_prefix}_{constraint_id}"
        weight = self.penalty_weight if penalty_weight is None else float(
            penalty_weight
        )

        if weight < 0:
            raise ValueError("penalty_weight must be non-negative")

        return {
            "constraint_id": str(constraint_id),
            "lhs": lhs,
            "rhs": float(rhs),
            "slack_variable": slack_var,
            "penalty_weight": weight,
            "soft_constraint": {
                "type": "insufficient_constraint_relaxation",
                "expression": "lhs + slack >= rhs",
                "is_soft": True,
            },
        }

    def relax_insufficient_constraint(
        self,
        constraint_id: str,
        lhs: Any,
        rhs: float,
        *,
        slack_variable: str | None = None,
        penalty_weight: float | None = None,
    ) -> DecisionFactor:
        """Create a penalty factor for an insufficient hard constraint."""

        record = self.build_relaxation_record(
            constraint_id,
            lhs,
            rhs,
            slack_variable=slack_variable,
            penalty_weight=penalty_weight,
        )
        element = DecisionElement(
            id=f"slack_el_{constraint_id}",
            type="ShortfallPenalty",
            impact=1.0,
            variables=(record["slack_variable"],),
            metadata={"relaxation": record},
        )

        return FirstOperator.apply_sum(
            elements=[element],
            name=f"Penalty_for_{constraint_id}",
            weight=record["penalty_weight"],
            factor_id=f"penalty_{constraint_id}",
            constraints=(str(constraint_id),),
            metadata={"relaxation": record},
        )

    def build_relaxation_workflow(
            self,
            constraints: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Build auditable relaxation factors for infeasible constraints.

        Design alignment: this records the compensating path
        infeasible-constraint -> slack decision element -> penalty factor. It
        deliberately does not mutate a solver model; production flows can decide
        when to register these factors and re-run the solver.
        """

        factors: list[DecisionFactor] = []
        records: list[dict[str, Any]] = []
        for item in constraints:
            factor = self.relax_insufficient_constraint(
                constraint_id=str(item["constraint_id"]),
                lhs=item.get("lhs"),
                rhs=float(item.get("rhs", 0.0)),
                slack_variable=item.get("slack_variable"),
                penalty_weight=item.get("penalty_weight"),
            )
            factors.append(factor)
            records.append(dict(factor.metadata["relaxation"]))

        return {
            "workflow": "hard_constraint_softening",
            "factor_count": len(factors),
            "factors": [factor.to_dict() for factor in factors],
            "records": records,
        }
