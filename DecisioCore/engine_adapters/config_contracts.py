# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Public configuration contracts for GOCK engine adapters.

This module records the configuration surface that DecisioCore may expose to
recipes, AI agents, sample-sandbox profiles, and future objective-system
bridges. It is deliberately JSON-safe and does not import GOCK internals.

The contract separates two groups:
    - Engine / Model parameters: select or shape the GOCK engine and Form.
    - Solver parameters: control safe runtime execution.

The purpose is not to make every internal option configurable. New parameters
must first become explicit adapter contracts before they are forwarded to the
protected kernel.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AdapterParameter:
    """A JSON-safe description of one public adapter configuration parameter."""

    name: str
    group: str
    applies_to: tuple[str, ...]
    level: str
    status: str = "enabled"
    value_type: str = "any"
    default: Any = None
    description: str = ""
    source: str = ""
    safety_notes: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": self.name,
            "group": self.group,
            "applies_to": list(self.applies_to),
            "level": self.level,
            "status": self.status,
            "value_type": self.value_type,
            "default": self.default,
            "description": self.description,
        }
        if self.source:
            payload["source"] = self.source
        if self.safety_notes:
            payload["safety_notes"] = list(self.safety_notes)
        return payload


ENGINE_MODEL_PARAMETERS: tuple[AdapterParameter, ...] = (
    AdapterParameter(
        name="engine_type",
        group="engine_model",
        applies_to=("workshop", "circular_sequence"),
        level="basic",
        value_type="enum[workshop,circular_sequence]",
        default="workshop",
        description="Selects the GOCK engine adapter: workshop planning or circular-sequence scheduling.",
        source="capabilities.production_config.engine_type",
    ),
    AdapterParameter(
        name="business_data_key",
        group="engine_model",
        applies_to=("workshop", "circular_sequence"),
        level="basic",
        value_type="str",
        default="business_data",
        description="DecisionContext.derived key used to locate the standardized BusinessDataWrapper.",
        source="capabilities.production_config.business_data",
    ),
    AdapterParameter(
        name="constraints.enable_capacity_cons",
        group="engine_model",
        applies_to=("workshop", "circular_sequence"),
        level="basic",
        value_type="bool",
        default=True,
        description="Enables capacity constraints for the selected engine.",
        source="capabilities.production_planning / production_scheduling",
    ),
    AdapterParameter(
        name="constraints.capacity_soft",
        group="engine_model",
        applies_to=("workshop",),
        level="basic",
        value_type="bool",
        default=True,
        description="When true, workshop capacity uses wait/setup-time soft objective material; otherwise pure hard capacity.",
        source="capabilities.production_planning.build_workshop_constraints",
    ),
    AdapterParameter(
        name="constraints.enable_demand_cons",
        group="engine_model",
        applies_to=("workshop", "circular_sequence"),
        level="basic",
        value_type="bool",
        default=True,
        description="Enables demand constraints backed by GOCK job_bias slack variables.",
        source="create_demand_hard",
    ),
    AdapterParameter(
        name="constraints.demand_mode",
        group="engine_model",
        applies_to=("workshop", "circular_sequence"),
        level="basic",
        value_type="int[0,1,2,3]",
        default=0,
        description="Demand mode: 0 flexible, 1 non-increasing, 2 non-decreasing/capacity filling, 3 exact completion.",
        source="GOCK ProductionPlanning.create_demand_constraints",
        safety_notes=("Circular-sequence scheduling should normally use exact mode 3.",),
    ),
    AdapterParameter(
        name="constraints.enable_inventory_cons",
        group="engine_model",
        applies_to=("workshop", "circular_sequence"),
        level="professional",
        value_type="bool",
        default=False,
        description="Enables inventory upper-bound constraints when supported by the scenario.",
        source="create_inventory_hard",
        safety_notes=("Scheduling inventory behavior is preserved for compatibility and should be enabled cautiously.",),
    ),
    AdapterParameter(
        name="constraints.enable_kitting_cons",
        group="engine_model",
        applies_to=("workshop",),
        level="professional",
        value_type="bool",
        default=False,
        description="Enables kitting/material-availability constraints from ingredient and kitting data.",
        source="WorkshopEngine.create_kitting_hard",
    ),
    AdapterParameter(
        name="constraints.enable_shared_resource_cons",
        group="engine_model",
        applies_to=("workshop",),
        level="enterprise",
        value_type="bool",
        default=False,
        description="Enables hard constraints for shared bottleneck resources defined by the shared_resource table.",
        source="WorkshopEngine.create_shared_resource_hard",
        safety_notes=(
            "shared_resource.binding and shared_resource.to must both map to workcenter ids.",
            "The binding resource should have capacity rows in the standardized data interface.",
        ),
    ),
    AdapterParameter(
        name="constraints.shared_resource.strict",
        group="engine_model",
        applies_to=("workshop",),
        level="enterprise",
        value_type="bool",
        default=True,
        description="When true, missing shared-resource capacity or missing target workcenters fail constraint parsing.",
        source="WorkshopEngine.create_shared_resource_hard(strict)",
    ),
    AdapterParameter(
        name="constraints.enable_window_quantity_bounds",
        group="engine_model",
        applies_to=("workshop",),
        level="enterprise",
        value_type="bool",
        default=False,
        description="Enables planning-side quantity lower/upper bounds over workcenter time windows and selected products or product properties.",
        source="WorkshopEngine.create_window_quantity_bounds_hard",
        safety_notes=(
            "Use for planning windows, not circular-sequence local scheduling.",
            "Selectors must resolve to process ids within the selected workcenter.",
        ),
    ),
    AdapterParameter(
        name="constraints.window_quantity_bounds",
        group="engine_model",
        applies_to=("workshop",),
        level="enterprise",
        value_type="list[dict] | {strict: bool, rules: list[dict]}",
        default=[],
        description="Rules with workcenter, time_units or time_window, selector, lower and/or upper quantity bounds.",
        source="WorkshopEngine.create_window_quantity_bounds_hard(rules)",
    ),
    AdapterParameter(
        name="objective",
        group="engine_model",
        applies_to=("workshop", "circular_sequence"),
        level="basic",
        value_type="dict[str,float]",
        default={},
        description="Objective-weight dictionary governed by objective_system and mapped to objective materials created by enabled constraints.",
        source="objective_system -> engine_adapters.resolve_objective_weights -> EngineBase.create_objective",
        safety_notes=("Production objective config is treated as compatibility input and compiled through objective_system before adapter mapping.",),
    ),
    AdapterParameter(
        name="workcenter",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="basic",
        value_type="int",
        default=2,
        description="Target workcenter id for scheduling capacity and changeover constraints.",
        source="capabilities.production_scheduling",
    ),
    AdapterParameter(
        name="sequence_length",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="basic_limited",
        value_type="int",
        default=40,
        description="Sequence length, mapped to GOCK seq_len and capped by station_count.",
        source="CircularSequenceEngine.setup_parameters.seq_len",
        safety_notes=("Must be capped by workcenter station_count.",),
    ),
    AdapterParameter(
        name="cycle_count",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="basic_limited",
        value_type="int",
        default=3,
        description="Number of cycles, mapped to GOCK cyc_num.",
        source="CircularSequenceEngine.setup_parameters.cyc_num",
    ),
    AdapterParameter(
        name="setup_mode",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="professional",
        value_type="int",
        default=2,
        description="Scheduling setup mode; mode == 1 uses integer variables, otherwise boolean variables.",
        source="CircularSequenceEngine.setup_parameters.mode",
    ),
    AdapterParameter(
        name="setup_parameters",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="professional_enterprise",
        value_type="dict[int,{mode:int,seq_len:int,cyc_num:int}]",
        default={},
        description="Direct per-workcenter setup parameter map for circular-sequence Form construction.",
        source="CircularSequenceEngine.setup",
        safety_notes=("Sample sandbox profiles should lock this field.",),
    ),
    AdapterParameter(
        name="changeover.sequence",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="professional",
        value_type="dict",
        default={},
        description="Business-cost configuration for adjacent task changes within one processing sequence.",
        source="CircularSequenceEngine.create_changeover_soft",
    ),
    AdapterParameter(
        name="changeover.circular",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="professional",
        value_type="dict",
        default={},
        description="Business-cost configuration for state changes between adjacent reused-capacity cycles.",
        source="CircularSequenceEngine.create_changeover_soft",
    ),
    AdapterParameter(
        name="changeover.*.property",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="professional",
        value_type="str",
        default=None,
        description=(
            "Business property whose change matters, such as color, model, mold, "
            "material, or container type. The name must be defined by "
            "data_acquisition.property_mappings."
        ),
        source="data_layer.property_mapping -> CircularSequenceEngine.create_changeover_soft",
        safety_notes=("GOCK field_index is resolved internally and is not a public recipe parameter.",),
    ),
    AdapterParameter(
        name="changeover.*.ref_values",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="enterprise_controlled",
        value_type="array[[property_value,number]]",
        default=None,
        description="Known capacity state before scheduling, used to price the initial transition into the first processing cycle.",
        source="CircularSequenceEngine.create_changeover_soft",
        safety_notes=("Provide only from verified shop-floor state or a confirmed previous schedule; do not generate from candidate products.",),
    ),
    AdapterParameter(
        name="changeover.*.field_values",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="professional",
        value_type="array[property_value]",
        default=None,
        description="Optional property values included in the changeover material; unlisted values remain schedulable but are ignored by the selected property subspace.",
        source="CircularSequenceEngine.create_changeover_soft(field_values)",
    ),
    AdapterParameter(
        name="changeover.*.weights",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="enterprise_future",
        status="interface_ready_solver_pending",
        value_type="array[{from,to,weight}]",
        default=(),
        description="Pair-wise transition weight policy for business-specific changeover costs.",
        source="production_scheduling.normalize_changeover_transition_policy",
        safety_notes=("Current DecisioCore audits and forwards this policy; protected GOCK pair-wise material support is pending.",),
    ),
    AdapterParameter(
        name="changeover.*.default_weight",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="enterprise_future",
        status="interface_ready_solver_pending",
        value_type="float",
        default=1.0,
        description="Default business weight for unlisted non-empty property transitions.",
        source="production_scheduling.normalize_changeover_transition_policy",
    ),
    AdapterParameter(
        name="changeover.*.same_weight",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="enterprise_future",
        status="interface_ready_solver_pending",
        value_type="float",
        default=0.0,
        description="Business weight for same-state adjacent positions when a scenario intentionally prices continuity.",
        source="production_scheduling.normalize_changeover_transition_policy",
    ),
    AdapterParameter(
        name="changeover.*.empty_weight",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="enterprise_future",
        status="interface_ready_solver_pending",
        value_type="float",
        default=1.0,
        description="Business weight for product-to-empty or empty-to-product transitions.",
        source="production_scheduling.normalize_changeover_transition_policy",
    ),
    AdapterParameter(
        name="changeover.*.forbidden",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="enterprise_future",
        status="interface_ready_solver_pending",
        value_type="array[{from,to}]",
        default=(),
        description="Forbidden transition hard-constraint interface reserved for GOCK protected-kernel implementation.",
        source="CircularSequenceEngine.create_changeover_forbidden_hard (planned)",
        safety_notes=("The interface is stable, but current DecisioCore analysis marks it as pending until GOCK activates the hard constraint.",),
    ),
    AdapterParameter(
        name="preprocess",
        group="engine_model",
        applies_to=("circular_sequence",),
        level="basic",
        value_type="mapping",
        default=None,
        description=(
            "Configures the ordered data preprocessing pipeline for scenario-specific "
            "normalization and semantic validation; disabled by default."
        ),
        source="data_layer.preprocessing.run_preprocessing_pipeline",
        safety_notes=(
            "Enable only handlers required by the selected scenario or sample recipe.",
        ),
    ),
    AdapterParameter(
        name="filter_zero_values",
        group="engine_model",
        applies_to=("workshop", "circular_sequence"),
        level="basic",
        value_type="bool",
        default=True,
        description="Filters zero-valued records while restoring PlanningResult records before analysis or standalone result export.",
        source="restore_result / standalone result export",
    ),
)


SOLVER_PARAMETERS: tuple[AdapterParameter, ...] = (
    AdapterParameter(
        name="time_limit",
        group="solver",
        applies_to=("workshop", "circular_sequence"),
        level="basic_limited",
        value_type="int_seconds",
        default=60,
        description="Maximum solve time in seconds. GOCK currently consumes this directly.",
        source="GOCK Solver.run",
        safety_notes=("Must be capped by license edition or sample sandbox profile.",),
    ),
    AdapterParameter(
        name="threads",
        group="solver",
        applies_to=("workshop", "circular_sequence"),
        level="basic_limited",
        value_type="int",
        default=None,
        description="Maximum thread count. GOCK currently consumes this directly.",
        source="GOCK Solver.run",
        safety_notes=("Must be capped by license edition or sample sandbox profile.",),
    ),
    AdapterParameter(
        name="solver_type",
        group="solver",
        applies_to=("workshop", "circular_sequence"),
        level="professional_future",
        value_type="enum[default,cp_sat,highs,gscip,glop,pdlp,glpk,gurobi,osqp,ecos,scs,santorini]",
        default="cp_sat",
        description="Normalized GOCK solver profile alias. MIP-capable production recipes should keep cp_sat/highs/gscip unless a scenario explicitly validates another backend.",
        source="engine_adapters.solver_config.normalize_solver_config -> GOCK SolverProfile",
    ),
    AdapterParameter(
        name="enable_output",
        group="solver",
        applies_to=("workshop", "circular_sequence"),
        level="basic",
        value_type="bool",
        default=False,
        description="Controls solver logging intent when supported by the runtime profile.",
        source="engine_adapters.solver_config.normalize_solver_config",
    ),
    AdapterParameter(
        name="warm_start",
        group="solver",
        applies_to=("workshop", "circular_sequence"),
        level="professional_enterprise",
        value_type="bool",
        default=False,
        description="Warm-start intent related to history / hints. Sample sandbox and trial profiles should disable it.",
        source="EngineBase.run(history=...)",
        safety_notes=("Do not expose direct hints, basis, callback, or ModelSolveParameters through public config.",),
    ),
)


DISALLOWED_PUBLIC_PARAMETERS: tuple[AdapterParameter, ...] = (
    AdapterParameter(
        name="GOCK raw Form internals",
        group="blocked",
        applies_to=("workshop", "circular_sequence"),
        level="blocked",
        status="blocked",
        description="codes, codedict, slices, embedding matrices, padding jobs, uppers, integral, and ring internals are internal Model/Form details.",
    ),
    AdapterParameter(
        name="OR-Tools raw parameter objects",
        group="blocked",
        applies_to=("workshop", "circular_sequence"),
        level="blocked",
        status="blocked",
        description="Raw SolveParameters, ModelSolveParameters, callbacks, basis, and solution hints are not public adapter config.",
    ),
)


def engine_model_parameter_contracts() -> list[dict[str, Any]]:
    """Return public Engine / Model parameter contracts."""

    return [parameter.to_dict() for parameter in ENGINE_MODEL_PARAMETERS]


def solver_parameter_contracts() -> list[dict[str, Any]]:
    """Return public Solver parameter contracts."""

    return [parameter.to_dict() for parameter in SOLVER_PARAMETERS]


def blocked_parameter_contracts() -> list[dict[str, Any]]:
    """Return parameter surfaces that must not be exposed publicly."""

    return [parameter.to_dict() for parameter in DISALLOWED_PUBLIC_PARAMETERS]


def public_adapter_config_contract() -> dict[str, Any]:
    """Return the complete JSON-safe adapter configuration contract."""

    return {
        "version": 1,
        "top_level_logic": "Scene × Business × Model × Solver",
        "engine_model_parameters": engine_model_parameter_contracts(),
        "solver_parameters": solver_parameter_contracts(),
        "blocked_parameters": blocked_parameter_contracts(),
        "notes": [
            "Engine / Model parameters select or shape the GOCK adapter and Form through DecisioCore contracts.",
            "Solver parameters are intentionally small and must be capped by license or sample-sandbox profiles.",
            "Production objective fields are compatibility inputs compiled through objective_system and then mapped by engine_adapters.",
        ],
    }
