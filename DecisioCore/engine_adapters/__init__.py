# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Production decision engine adapters.

This package is the protected-kernel boundary for DecisioCore. Upper layers
standardize decision work as actions, capabilities, objective systems, and
marginal-control payloads; this package translates those contracts to the
GOCK(OptimizationCalculusKernel) DecisionLayer surface.

Keep business orchestration and capability-facing semantics outside this package.
Adapter code should expose stable engine capabilities, normalize safe runtime
configuration, and preserve result formats consumed by DecisioCore data-layer
persistence helpers.
"""

from .capabilities import EngineCapability, ObjectiveTerm
from .config_contracts import (
    AdapterParameter,
    engine_model_parameter_contracts,
    public_adapter_config_contract,
    solver_parameter_contracts,
)
from .facades.base import (
    CapabilityAwareDecisionEngine,
    DecisionEngine
)
from .facades.workshop import WorkshopEngine
from .facades.circular_sequence import CircularSequenceEngine
from .kernel_bridge import (
    ChangeoverType,
    ConstraintMode,
    GOCKAuthorizationPrompt,
    GOCKRuntimeAuthorizationError,
    VaribleType,
    classify_gock_runtime_error,
    read_config
)

__all__ = [
    "CapabilityAwareDecisionEngine",
    "AdapterParameter",
    "DecisionEngine",
    "EngineCapability",
    "ObjectiveTerm",
    "WorkshopEngine",
    "CircularSequenceEngine",
    "ChangeoverType",
    "ConstraintMode",
    "GOCKAuthorizationPrompt",
    "GOCKRuntimeAuthorizationError",
    "VaribleType",
    "engine_model_parameter_contracts",
    "classify_gock_runtime_error",
    "public_adapter_config_contract",
    "read_config",
    "solver_parameter_contracts",
]
