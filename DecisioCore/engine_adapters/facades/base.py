# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Common decision engine protocol.

The protocol mirrors the stable surface of GOCK DecisionLayer engines while
keeping DecisioCore callers independent from concrete GOCK classes.

Use this protocol at capability/orchestration boundaries when code needs an
engine-like object but should not depend on ``OptimizationCalculusKernel``. The
methods here are intentionally narrower than GOCK internals: prepare model,
build objectives, run, read results, and persist restored records.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class DecisionEngine(Protocol):
    """Minimal engine surface shared by planning and scheduling adapters."""

    def setup(self, *args, **kwargs) -> None:
        """Prepare the solver model by mapping business data into model."""

    def create_objective(self, kwargs) -> None:
        """Create the weighted objective from objective terms built by constraints."""

    def run(self, *, history=None, config: dict | None = None) -> None:
        """Run the configured decision engine, optionally using history as hints."""

    def get_result(self):
        """Return planning result matrices keyed by scene/workcenter code."""

    def store_result(self, file: str, filter_zero_values: bool = True) -> None:
        """Persist restored PlanningResult records for application-layer use."""


@runtime_checkable
class AdaptiveDecisionEngine(DecisionEngine, Protocol):
    """Engine surface for objective/boundary updates after initial setup."""

    def update_objective_weights(self, weights: dict[str, float]) -> None:
        """Update or rebuild objective weights without changing engine identity."""

    def add_constraint(self, payload: dict[str, Any]) -> None:
        """Apply a single solver-agnostic constraint payload when supported."""

    def apply_constraint_payload(self, payload: dict[str, Any]) -> None:
        """Apply a batch or structured constraint payload when supported."""

    def apply_boundary_constraints(self, boundaries: Any) -> dict[str, Any]:
        """Apply marginal-control boundary payloads when supported."""

    def apply_solver_config(self, config: dict[str, Any]) -> dict[str, Any]:
        """Normalize and store solver config before run when supported."""


@runtime_checkable
class CapabilityAwareDecisionEngine(AdaptiveDecisionEngine, Protocol):
    """Engine surface that can explain its supported adapter capabilities."""

    def list_capabilities(self) -> list[dict[str, Any]]:
        """Return JSON-safe capability metadata."""

    def capability_map(self) -> dict[str, dict[str, Any]]:
        """Return JSON-safe capability metadata keyed by capability name."""

    def has_capability(self, name: str) -> bool:
        """Return whether the adapter advertises an enabled capability."""

    def require_capability(self, name: str) -> dict[str, Any]:
        """Return capability metadata or raise when unsupported."""
