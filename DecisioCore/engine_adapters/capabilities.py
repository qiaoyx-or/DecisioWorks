# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Capability metadata for DecisioCore engine adapters.

The metadata in this module describes adapter-facing GOCK capabilities without
exposing solver internals. It is intentionally JSON-safe so capability catalogs
can be surfaced through DecisioCore contexts, recipes, and AI toolkit summaries.

Each capability entry is a contract between capability-facing DecisioCore modules
and a concrete DecisionLayer method. ``required_fields`` documents the business
schema expected by that method; ``status`` documents limited support explicitly
instead of hiding it behind silent adapter behavior.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class EngineCapability:
    """A JSON-safe description of one adapter capability.

    The structure is deliberately plain so it can be copied into audit records,
    recipe discovery output, and agent-facing summaries without importing GOCK
    types or solver objects.
    """

    name: str
    kind: str
    status: str = "enabled"
    method: str | None = None
    description: str = ""
    required_fields: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": self.name,
            "kind": self.kind,
            "status": self.status,
            "required_fields": list(self.required_fields),
        }
        if self.method:
            payload["method"] = self.method

        if self.description:
            payload["description"] = self.description

        return payload


@dataclass(frozen=True)
class ObjectiveTerm:
    """GOCK objective material exposed by an engine adapter.

    ``name`` is the adapter-facing atomic material name. ``material`` is the
    GOCK objective material key created by constraints before objective
    construction. Business names such as ``demand_balance`` are aliases owned by
    objective_system / marginal_control, not extra processing performed here.
    """

    name: str
    material: str
    source_capability: str
    description: str = ""
    aliases: tuple[str, ...] = field(default_factory=tuple)
    status: str = "enabled"

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": self.name,
            "material": self.material,
            "source_capability": self.source_capability,
            "aliases": list(self.aliases),
            "status": self.status,
        }
        if self.description:
            payload["description"] = self.description
        return payload



def capability_map(
        capabilities: tuple[EngineCapability, ...]
) -> dict[str, EngineCapability]:
    """Return a name-indexed capability map."""

    return {capability.name: capability for capability in capabilities}


PROCESS_ADAPTOR_FIELDS = (
    "process_adaptor.batch_size",
    "process_adaptor.binding",
    "process_adaptor.processing_time",
    "process_adaptor.productivity",
    "process_adaptor.setup_time",
)


WORKSHOP_OBJECTIVE_TERMS: tuple[ObjectiveTerm, ...] = (
    ObjectiveTerm(
        name="job_bias",
        material="job_bias",
        source_capability="demand_hard",
        description="Signed cumulative output-minus-demand objective material; upper layers decide whether it represents demand balance, shortage preference or early-production preference.",
        aliases=("demand_balance",),
    ),
    ObjectiveTerm(
        name="waittime",
        material="waittime",
        source_capability="capacity_soft",
        description=(
            "Solver-internal capacity waiting material created by workshop "
            "soft capacity constraints; due/makespan pressure maps to this "
            "capacity_wait_time semantic target."
        ),
        aliases=("capacity_wait_time",),
    ),
    ObjectiveTerm(
        name="workload",
        material="workload",
        source_capability="capacity_hard",
        description="Total planned processing workload material across all workshop workcenters and time buckets.",
        aliases=("capacity_workload",),
    ),
    ObjectiveTerm(
        name="idletime",
        material="idletime",
        source_capability="capacity_hard",
        description="Total remaining capacity material after planned workload and soft-capacity wait time.",
        aliases=("capacity_idle_time",),
    ),
    ObjectiveTerm(
        name="shared_resource_load",
        material="shared_resource_load",
        source_capability="shared_resource_hard",
        description="Total load imposed on shared resources by their bound target workcenters.",
        aliases=("shared_resource_workload",),
    ),
    ObjectiveTerm(
        name="shared_resource_idletime",
        material="shared_resource_idletime",
        source_capability="shared_resource_hard",
        description="Remaining shared-resource capacity after bound target workcenter load.",
        aliases=("shared_resource_idle_time",),
    ),
)


CIRCULAR_SEQUENCE_OBJECTIVE_TERMS: tuple[ObjectiveTerm, ...] = (
    ObjectiveTerm(
        name="job_bias",
        material="job_bias",
        source_capability="demand_hard",
        description="Scheduling demand fulfilment/deviation material created by demand constraints; business meaning is assigned above the adapter.",
        aliases=("demand_balance",),
    ),
    ObjectiveTerm(
        name="color",
        material="color",
        source_capability="changeover_soft",
        description="Example objective material for changes between adjacent tasks in one processing sequence; the selected business property is scenario-defined.",
        aliases=("changeover_color",),
    ),
    ObjectiveTerm(
        name="capacity",
        material="capacity",
        source_capability="changeover_soft",
        description="Example objective material for state changes between adjacent reused-capacity cycles; the selected business property is scenario-defined.",
        aliases=("changeover_capacity",),
    ),
)



WORKSHOP_CAPABILITIES: tuple[EngineCapability, ...] = (
    EngineCapability(
        name="demand_hard",
        kind="hard_constraint",
        method="create_demand_hard",
        description="Demand constraints backed by GOCK job_bias slack variables.",
    ),
    EngineCapability(
        name="capacity_hard",
        kind="hard_constraint",
        method="create_capacity_hard",
        description="Per-workcenter workload must not exceed available calendar capacity.",
        required_fields=PROCESS_ADAPTOR_FIELDS,
    ),
    EngineCapability(
        name="capacity_soft",
        kind="soft_constraint",
        method="create_capacity_soft",
        description="Workshop wait/setup-time soft capacity objective material.",
        required_fields=PROCESS_ADAPTOR_FIELDS,
    ),
    EngineCapability(
        name="inventory_hard",
        kind="hard_constraint",
        method="create_inventory_hard",
        description="Inventory upper-bound constraint hook provided by GOCK ProductionPlanning.",
    ),
    EngineCapability(
        name="kitting_hard",
        kind="hard_constraint",
        method="create_kitting_hard",
        description="Kitting/material-availability constraint hook provided by GOCK ProductionPlanning.",
    ),
    EngineCapability(
        name="shared_resource_hard",
        kind="hard_constraint",
        method="create_shared_resource_hard",
        description="Cross-workcenter shared-resource load must not exceed the bound resource workcenter capacity.",
        required_fields=(
            "shared_resource.binding",
            "shared_resource.to",
            "capacity.workcenter",
        ),
    ),
    EngineCapability(
        name="window_quantity_bounds_hard",
        kind="hard_constraint",
        method="create_window_quantity_bounds_hard",
        description="Planning-side quantity lower/upper bounds for product or product-property groups in workcenter time windows.",
        required_fields=(
            "time_unit.id",
            "workcenter.id",
            "process.id",
            "product.id or product property",
        ),
    ),
    EngineCapability(
        name="objective_weights",
        kind="objective",
        method="create_objective",
        description="Weighted objective construction from GOCK objective terms.",
    ),
    EngineCapability(
        name="solver_config",
        kind="configuration",
        method="apply_solver_config",
        description="Safe DecisioCore solver config normalization before GOCK run().",
    ),
    EngineCapability(
        name="boundary_constraints",
        kind="boundary_payload",
        method="apply_boundary_constraints",
        description="Accepts marginal-control boundary payloads for metadata/storage; not applied to GOCK internals yet.",
        status="accepted_metadata_only",
    ),
)


CIRCULAR_SEQUENCE_CAPABILITIES: tuple[EngineCapability, ...] = (
    EngineCapability(
        name="demand_hard",
        kind="hard_constraint",
        method="create_demand_hard",
        description="Scheduling demand constraint backed by GOCK job_bias slack variables.",
    ),
    EngineCapability(
        name="capacity_hard",
        kind="hard_constraint",
        method="create_capacity_hard",
        description="Circular-sequence station/cycle capacity constraint.",
        required_fields=PROCESS_ADAPTOR_FIELDS,
    ),
    EngineCapability(
        name="changeover_soft",
        kind="soft_constraint",
        method="create_changeover_soft",
        description="Business cost of task changes within a processing sequence or state changes between reused-capacity cycles.",
        required_fields=(
            "business_data.property_fields",
            "business_data.property_mappings",
            "process_adaptor.setup_time",
        ),
    ),
    EngineCapability(
        name="changeover_weighted_soft",
        kind="soft_constraint",
        method="create_changeover_soft",
        description="Pair-wise/default transition-weight interface for business-specific changeover preferences.",
        required_fields=(
            "business_data.property_fields",
            "business_data.property_mappings",
        ),
        status="interface_ready_solver_pending",
    ),
    EngineCapability(
        name="changeover_forbidden",
        kind="hard_constraint",
        method="create_changeover_forbidden_hard",
        description="Forbidden transition interface reserved for protected-kernel hard-constraint implementation.",
        required_fields=(
            "business_data.property_fields",
            "business_data.property_mappings",
        ),
        status="interface_ready_solver_pending",
    ),
    EngineCapability(
        name="inventory_hard",
        kind="hard_constraint",
        method="create_inventory_hard",
        description="Inventory upper-bound constraint hook preserved for compatibility.",
    ),
    EngineCapability(
        name="objective_weights",
        kind="objective",
        method="create_objective",
        description="Weighted objective construction from GOCK objective terms.",
    ),
    EngineCapability(
        name="solver_config",
        kind="configuration",
        method="apply_solver_config",
        description="Safe DecisioCore solver config normalization before GOCK run().",
    ),
    EngineCapability(
        name="boundary_constraints",
        kind="boundary_payload",
        method="apply_boundary_constraints",
        description="Accepts marginal-control boundary payloads for metadata/storage; not applied to GOCK internals yet.",
        status="accepted_metadata_only",
    ),
)
