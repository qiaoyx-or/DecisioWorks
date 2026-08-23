# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Objective construction capability facade for the canonical objective_system package."""

from __future__ import annotations

from core.types import StandardActionType
from registry.capability import CapabilityRegistry
from objective_system.capability import objective_system_construction


DEFAULT_OBJECTIVE_KEY = "objective_system"


def register_objective_system_capability(
    cap_reg: CapabilityRegistry,
    *,
    priority: int = 80,
    version: str = "v1.0",
) -> None:

    cap_reg.register_handler(
        StandardActionType.OBJECTIVE_CONSTRUCTION,
        objective_system_construction,
        priority=priority,
        version=version,
        singleton=True,
        tags={"layer": "objective_system", "source": "DecisioCore"},
    )
