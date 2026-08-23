# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Compatibility facade for canonical marginal_control capabilities."""

from __future__ import annotations

from marginal_control.capability import (
    marginal_control_boundary_control,
    marginal_control_impact_analysis,
    register_marginal_control_capabilities,
)


register_marginalization_capabilities = register_marginal_control_capabilities
marginalization_impact_analysis = marginal_control_impact_analysis
marginalization_boundary_exchange = marginal_control_boundary_control

__all__ = [
    "register_marginalization_capabilities",
    "marginalization_impact_analysis",
    "marginalization_boundary_exchange",
    "register_marginal_control_capabilities",
]
