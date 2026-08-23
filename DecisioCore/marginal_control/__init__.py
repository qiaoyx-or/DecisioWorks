"""Marginal-control framework for collaborative optimization boundaries.

This package corresponds to the marginalization method in the collaborative
optimization design. It keeps margin/boundary/control semantics solver-agnostic and
therefore does not directly call GOCK.
"""

from .boundary import (
    Boundary,
    BoundaryConstraint,
    Margin
)
from .capability import (
    marginal_control_boundary_control,
    marginal_control_impact_analysis,
    register_marginal_control_capabilities,
)
from .consensus import (
    BalanceAssessment,
    ConsensusFragment,
    ConsensusManager,
)
from .report import (
    BoundaryControl,
    BoundaryExchange,
    MarginalizationReport,
)
from .engine import (
    BoundaryControlResult,
    MarginalEngine,
    SpaceControl
)

__all__ = [
    "Boundary",
    "BoundaryConstraint",
    "BoundaryControl",
    "BoundaryControlResult",
    "BoundaryExchange",
    "BalanceAssessment",
    "ConsensusFragment",
    "ConsensusManager",
    "Margin",
    "MarginalEngine",
    "MarginalizationReport",
    "SpaceControl",
    "marginal_control_boundary_control",
    "marginal_control_impact_analysis",
    "register_marginal_control_capabilities",
]
