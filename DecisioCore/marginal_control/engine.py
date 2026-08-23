from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .boundary import (
    Boundary,
    BoundaryConstraint,
    Margin
)


@dataclass(frozen=True)
class BoundaryControlResult:
    """Result of compiling marginal-control outputs for adapter handoff."""

    objective_adjustments: dict[str, Any] = field(default_factory=dict)
    constraints: tuple[BoundaryConstraint, ...] = field(default_factory=tuple)
    applied: bool = False
    warnings: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:

        return {
            "objective_adjustments": dict(self.objective_adjustments),
            "constraints": [
                constraint.to_dict() for constraint in self.constraints
            ],
            "applied": self.applied,
            "warnings": list(self.warnings),
            "metadata": dict(self.metadata),
        }


class MarginalEngine:
    """Engine-agnostic utilities for margin and boundary operations."""

    def merge_margins(self, margin_a: Margin, margin_b: Margin) -> Margin:
        """Implement margin union with deterministic variable ordering."""

        new_vars = tuple(
            sorted(
                set(margin_a.variable_indices) | set(margin_b.variable_indices)
            )
        )

        return Margin(
            id=f"{margin_a.id}_OR_{margin_b.id}",
            variable_indices=new_vars,
            description=f"Merged Margin({margin_a.id}, {margin_b.id})",
            metadata={"sources": [margin_a.to_dict(), margin_b.to_dict()]},
        )

    def convert_boundary_to_constraint(
            self,
            boundary: Boundary,
            margin: Margin | None = None
    ) -> BoundaryConstraint:
        """Convert boundary settings into a solver-agnostic handoff payload.

        This conversion preserves the optimization boundary settings carried by
        ``lower_bound`` / ``upper_bound``. It does not mean the marginal-control
        Boundary has a direct GOCK constraint mapping.
        """

        expression = None
        variable_indices = margin.variable_indices if margin is not None else tuple(
            boundary.metadata.get("variable_indices", ())
        )
        if boundary.mapping_func is not None:
            try:
                expression = boundary.mapping_func(
                    boundary=boundary,
                    margin=margin
                )
            except TypeError:
                expression = boundary.mapping_func(boundary)
            except Exception as exc:
                raise ValueError(
                    f"Boundary mapping failed for {boundary.margin_id}: {exc}"
                ) from exc

        return BoundaryConstraint(
            margin_id=boundary.margin_id,
            variable_indices=tuple(variable_indices),
            lower_bound=boundary.lower_bound,
            upper_bound=boundary.upper_bound,
            is_soft=boundary.is_soft,
            penalty_weight=boundary.penalty_weight,
            expression=expression,
            reachability=str(boundary.metadata.get("reachability", "unknown")),
            metadata={
                **dict(boundary.metadata),
                "boundary_id": boundary.id,
                "expression_key": boundary.expression_key,
                "group_id": boundary.group_id,
            },
        )


class SpaceControl:
    """
    Fragmented subspace control without mutating the optimization model body.
    """

    def __init__(
            self,
            full_model: Any = None,
            *,
            engine: MarginalEngine | None = None
    ) -> None:
        self.full_model = full_model
        self.engine = engine or MarginalEngine()
        self.sub_spaces: dict[str, Boundary] = {}

    def apply_control(
        self,
        ctrl_comp_2: dict[str, Any] | None,
        ctrl_comp_3: list[Boundary] | tuple[Boundary, ...] | None,
    ) -> BoundaryControlResult:
        """
        Compile objective adjustments and optimization boundary-setting payloads.
        """

        objective_adjustments = dict(ctrl_comp_2 or {})
        boundaries = tuple(ctrl_comp_3 or ())
        constraints = tuple(
            self._translate_to_slack(boundary) for boundary in boundaries
        )
        warnings: list[str] = []
        applied = False

        if self.full_model is not None and objective_adjustments:
            if hasattr(self.full_model, "update_objective_weights"):
                self.full_model.update_objective_weights(objective_adjustments)
                applied = True
            else:
                warnings.append(
                    "full_model has no update_objective_weights; objective adjustments returned as payload"
                )

        if self.full_model is not None and constraints:
            if hasattr(self.full_model, "add_constraint"):
                for constraint in constraints:
                    self.full_model.add_constraint(constraint.to_dict())
                applied = True
            else:
                warnings.append(
                    "full_model has no add_constraint; constraints returned as payload"
                )

        for boundary in boundaries:
            self.sub_spaces[self._boundary_identity(boundary)] = boundary

        return BoundaryControlResult(
            objective_adjustments=objective_adjustments,
            constraints=constraints,
            applied=applied,
            warnings=tuple(warnings),
            metadata={
                "control_components": {
                    "component_2": "objective_adjustments",
                    "component_3": "boundary_controls",
                },
                "boundary_count": len(boundaries),
            },
        )

    def apply_behavior_control(
        self,
        ctrl_comp_1: dict[str, Any] | None = None,
        ctrl_comp_2: dict[str, Any] | None = None,
        ctrl_comp_3: list[Boundary] | tuple[Boundary, ...] | None = None,
        *,
        consensus: dict[str, Any] | None = None,
    ) -> BoundaryControlResult:
        """Apply three-component behavior control without rebuilding model body.

        Design alignment:
            The collaborative-decision design separates behavior control into
            business adjustment, objective adjustment and boundary control. This
            method preserves that separation while reusing ``apply_control`` for
            engine-facing objective and boundary payloads. Business adjustments
            are retained as metadata because they are normally handled by the
            business/data layer before a model is rebuilt.
        """

        result = self.apply_control(ctrl_comp_2, ctrl_comp_3)
        metadata = {
            **dict(result.metadata),
            "control_components": {
                "component_1": "business_adjustments",
                "component_2": "objective_adjustments",
                "component_3": "boundary_controls",
            },
            "business_adjustments": dict(ctrl_comp_1 or {}),
            "consensus": dict(consensus or {}),
            "model_body_mutated": bool(result.applied),
        }
        return BoundaryControlResult(
            objective_adjustments=result.objective_adjustments,
            constraints=result.constraints,
            applied=result.applied,
            warnings=result.warnings,
            metadata=metadata,
        )

    def _translate_to_slack(self, boundary: Boundary) -> BoundaryConstraint:
        """Prepare a soft boundary-setting payload without assuming GOCK mapping."""

        constraint = self.engine.convert_boundary_to_constraint(boundary)
        if not boundary.is_soft:
            return constraint

        metadata = dict(constraint.metadata)
        boundary_identity = self._boundary_identity(boundary)
        metadata.setdefault("optimization_boundary_setting", {
            "level": "optimization_parameter",
            "mapping_status": "solver_agnostic_not_direct_gock_mapping",
            "lower_bound": constraint.lower_bound,
            "upper_bound": constraint.upper_bound,
        })
        metadata.setdefault("slack", {
            "variable": f"slack_{boundary_identity}",
            "penalty_weight": boundary.penalty_weight,
            "expression": "lower <= margin_value + slack <= upper",
            "mapping_status": "illustrative_solver_agnostic_payload",
        })

        return BoundaryConstraint(
            margin_id=constraint.margin_id,
            variable_indices=constraint.variable_indices,
            lower_bound=constraint.lower_bound,
            upper_bound=constraint.upper_bound,
            is_soft=constraint.is_soft,
            penalty_weight=constraint.penalty_weight,
            expression=constraint.expression,
            reachability=constraint.reachability,
            metadata=metadata,
        )

    def _boundary_identity(self, boundary: Boundary) -> str:
        """Return a stable storage key for multiple boundaries on one Margin."""

        for key in (boundary.id, boundary.expression_key, boundary.group_id):
            if str(key).strip():
                return f"{boundary.margin_id}__{key}"

        return boundary.margin_id
