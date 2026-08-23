"""Factor-based objective-system framework for DecisioCore.

This package corresponds to the APS objective-system design layer and is the
canonical objective implementation for DecisioCore. It does not directly call
GOCK; compiled objectives are emitted as solver-agnostic payloads or delegated
to injected adapters.
"""

from .capability import objective_system_construction
from .evaluator import ResultEvaluator
from .governance import (
    normalize_weights,
    sensitivity_scan
)
from .manager import DecisionFactorManager
from .models import (
    DecisionElement,
    DecisionFactor,
    FactorSource,
    FactorStatus,
    ObjectiveTemplate,
    OptimizationDirection,
    SolverPayload,
)
from .operators import (
    FirstOperator,
    OperatorRegistry,
    SecondOperator
)
from .relaxer import ConstraintRelaxer
from .system import (
    ObjectiveSystem,
    ObjectiveTemplateManager
)

__all__ = [
    "ConstraintRelaxer",
    "DecisionElement",
    "DecisionFactor",
    "DecisionFactorManager",
    "FactorSource",
    "FactorStatus",
    "FirstOperator",
    "ObjectiveSystem",
    "ObjectiveTemplate",
    "ObjectiveTemplateManager",
    "OperatorRegistry",
    "OptimizationDirection",
    "ResultEvaluator",
    "SecondOperator",
    "SolverPayload",
    "normalize_weights",
    "objective_system_construction",
    "sensitivity_scan",
]
