# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Contracts for the DecisioCore planning-system linkage layer.

The planning system is the migration target of the legacy GOCK
``PlanningSystem`` idea.  It does not build solver variables and it does
not call GOCK directly.  Its job is to keep the manufacturing planning
nodes linked through runtime business objects:

``planning analysis -> PlanBias -> PlanSignal -> PlanLinkageReport``.

``PlanBias`` deliberately stays outside the standardized APS database.
It represents a runtime deviation, influence or feedback item produced
by one plan node and consumed by another plan node or recipe step.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable


class PlanNode(str, Enum):
    """Business nodes in the MPS-centered planning system."""

    DEMAND_PLANNING = "demand_planning"
    MASTER_PRODUCTION_PLAN = "master_production_plan"
    KITTING_ANALYSIS = "kitting_analysis"
    PROCUREMENT_LINKAGE = "procurement_linkage"
    CAPACITY_PLANNING = "capacity_planning"
    PRODUCTION_SCHEDULING = "production_scheduling"
    PRODUCTION_EXECUTION = "production_execution"
    INVENTORY_REPLENISHMENT = "inventory_replenishment"
    DISTURBANCE_RESPONSE = "disturbance_response"
    OBJECTIVE_SYSTEM = "objective_system"
    MARGINAL_CONTROL = "marginal_control"


class PlanBiasType(str, Enum):
    """Types of runtime planning deviation or influence."""

    DEMAND_CHANGE = "demand_change"
    DEMAND_SHORTAGE = "demand_shortage"
    DEMAND_SURPLUS = "demand_surplus"
    CUMULATIVE_SHORTAGE = "cumulative_shortage"
    CUMULATIVE_SURPLUS = "cumulative_surplus"
    DEMAND_COMMITMENT_RISK = "demand_commitment_risk"
    MATERIAL_SHORTAGE = "material_shortage"
    MATERIAL_GAP = "material_gap"
    KITTING_RISK = "kitting_risk"
    CAPACITY_OVERLOAD = "capacity_overload"
    CAPACITY_IDLE = "capacity_idle"
    CAPACITY_DEVIATION = "capacity_deviation"
    CAPACITY_BOTTLENECK = "capacity_bottleneck"
    LOAD_IMBALANCE = "load_imbalance"
    INVENTORY_PRESSURE = "inventory_pressure"
    EXECUTION_DEVIATION = "execution_deviation"
    RELEASE_SIGNAL = "release_signal"
    RELEASE_CANDIDATE = "release_candidate"
    SCHEDULE_FEEDBACK = "schedule_feedback"
    EMERGENCY_TASK = "emergency_task"
    OBJECTIVE_AUDIT_GAP = "objective_audit_gap"


class PlanSeverity(str, Enum):
    """Planning-system severity for routing and display."""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class PlanSignalType(str, Enum):
    """Signal categories emitted by the planning-system router."""

    DATA_FLOW = "data_flow"
    CONSTRAINT_FLOW = "constraint_flow"
    IMPACT_FLOW = "impact_flow"
    FEEDBACK_FLOW = "feedback_flow"
    ACTION_HINT = "action_hint"


def normalize_plan_node(value: PlanNode | str) -> PlanNode:
    """Normalize external strings into a canonical plan node."""

    if isinstance(value, PlanNode):
        return value
    return PlanNode(str(value))


def normalize_bias_type(value: PlanBiasType | str) -> PlanBiasType:
    """Normalize external strings into a canonical bias type."""

    if isinstance(value, PlanBiasType):
        return value
    return PlanBiasType(str(value))


def normalize_severity(value: PlanSeverity | str) -> PlanSeverity:
    """Normalize external strings into a canonical severity."""

    if isinstance(value, PlanSeverity):
        return value
    return PlanSeverity(str(value).lower())


def normalize_signal_type(value: PlanSignalType | str) -> PlanSignalType:
    """Normalize external strings into a canonical signal type."""

    if isinstance(value, PlanSignalType):
        return value
    return PlanSignalType(str(value))


def _tuple_of_strings(values: Iterable[Any] | None) -> tuple[str, ...]:
    return tuple(str(item) for item in (values or ()))


@dataclass(frozen=True)
class PlanBias:
    """Runtime deviation/influence item exchanged between plan nodes.

    Business meaning:
        MPS is the coordination center.  It may observe shortage, surplus,
        overload, idle capacity, audit gaps or execution deviation.  Those
        observations should not be written back into the standardized data
        tables as if they were master data.  They are runtime linkage
        information, so they are represented here as ``PlanBias``.
    """

    id: str
    bias_type: PlanBiasType | str
    source_node: PlanNode | str = PlanNode.MASTER_PRODUCTION_PLAN
    severity: PlanSeverity | str = PlanSeverity.INFO
    description: str = ""
    affected_objects: tuple[str, ...] = field(default_factory=tuple)
    candidate_targets: tuple[PlanNode | str, ...] = field(default_factory=tuple)
    metrics: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not str(self.id).strip():
            raise ValueError("PlanBias.id must not be empty")

        object.__setattr__(self, "id", str(self.id))
        object.__setattr__(self, "bias_type", normalize_bias_type(self.bias_type))
        object.__setattr__(self, "source_node", normalize_plan_node(self.source_node))
        object.__setattr__(self, "severity", normalize_severity(self.severity))
        object.__setattr__(self, "description", str(self.description or ""))
        object.__setattr__(
            self,
            "affected_objects",
            _tuple_of_strings(self.affected_objects),
        )
        object.__setattr__(
            self,
            "candidate_targets",
            tuple(normalize_plan_node(node) for node in self.candidate_targets),
        )
        object.__setattr__(self, "metrics", dict(self.metrics or {}))
        object.__setattr__(self, "evidence", dict(self.evidence or {}))
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    @classmethod
    def from_config(cls, config: Any) -> "PlanBias":
        if isinstance(config, PlanBias):
            return config
        if not isinstance(config, dict):
            raise TypeError(f"Unsupported PlanBias config: {config!r}")

        return cls(
            id=str(
                    config.get("id")
                    or config.get("name")
                    or config.get("bias_type")
                    or config.get("type")
                ),
            bias_type=config.get("bias_type", config.get("type")),
            source_node=config.get(
                "source_node",
                PlanNode.MASTER_PRODUCTION_PLAN,
            ),
            severity=config.get("severity", PlanSeverity.INFO),
            description=str(config.get("description", "")),
            affected_objects=tuple(config.get("affected_objects", ())),
            candidate_targets=tuple(config.get("candidate_targets", ())),
            metrics=dict(config.get("metrics", {}) or {}),
            evidence=dict(config.get("evidence", {}) or {}),
            metadata={
                key: value for key, value in config.items()
                if key not in {
                    "id",
                    "name",
                    "bias_type",
                    "type",
                    "source_node",
                    "severity",
                    "description",
                    "affected_objects",
                    "candidate_targets",
                    "metrics",
                    "evidence",
                    "metadata",
                }
            } | dict(config.get("metadata", {}) or {}),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "bias_type": self.bias_type.value,
            "source_node": self.source_node.value,
            "severity": self.severity.value,
            "description": self.description,
            "affected_objects": list(self.affected_objects),
            "candidate_targets": [
                node.value for node in self.candidate_targets
            ],
            "metrics": _json_safe(self.metrics),
            "evidence": _json_safe(self.evidence),
            "metadata": _json_safe(self.metadata),
        }


@dataclass(frozen=True)
class PlanSignal:
    """Routed business signal between two planning nodes."""

    id: str
    source_node: PlanNode | str
    target_node: PlanNode | str
    signal_type: PlanSignalType | str
    description: str
    bias_ids: tuple[str, ...] = field(default_factory=tuple)
    standard_objects: tuple[str, ...] = field(default_factory=tuple)
    recommended_action: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not str(self.id).strip():
            raise ValueError("PlanSignal.id must not be empty")

        object.__setattr__(self, "id", str(self.id))
        object.__setattr__(self, "source_node", normalize_plan_node(self.source_node))
        object.__setattr__(self, "target_node", normalize_plan_node(self.target_node))
        object.__setattr__(
            self,
            "signal_type",
            normalize_signal_type(self.signal_type),
        )
        object.__setattr__(self, "description", str(self.description or ""))
        object.__setattr__(self, "bias_ids", _tuple_of_strings(self.bias_ids))
        object.__setattr__(
            self,
            "standard_objects",
            _tuple_of_strings(self.standard_objects),
        )
        object.__setattr__(
            self,
            "recommended_action",
            str(self.recommended_action or ""),
        )
        object.__setattr__(self, "metrics", dict(self.metrics or {}))
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source_node": self.source_node.value,
            "target_node": self.target_node.value,
            "signal_type": self.signal_type.value,
            "description": self.description,
            "bias_ids": list(self.bias_ids),
            "standard_objects": list(self.standard_objects),
            "recommended_action": self.recommended_action,
            "metrics": _json_safe(self.metrics),
            "metadata": _json_safe(self.metadata),
        }


@dataclass(frozen=True)
class PlanFeedback:
    """Analysis feedback generated by a planning or scheduling run."""

    id: str
    source_node: PlanNode | str
    report_type: str
    metrics: dict[str, Any] = field(default_factory=dict)
    biases: tuple[PlanBias, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not str(self.id).strip():
            raise ValueError("PlanFeedback.id must not be empty")

        object.__setattr__(self, "id", str(self.id))
        object.__setattr__(self, "source_node", normalize_plan_node(self.source_node))
        object.__setattr__(self, "report_type", str(self.report_type))
        object.__setattr__(self, "metrics", dict(self.metrics or {}))
        object.__setattr__(
            self,
            "biases",
            tuple(PlanBias.from_config(bias) for bias in self.biases),
        )
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source_node": self.source_node.value,
            "report_type": self.report_type,
            "metrics": _json_safe(self.metrics),
            "biases": [bias.to_dict() for bias in self.biases],
            "metadata": _json_safe(self.metadata),
        }


@dataclass(frozen=True)
class PlanLinkageReport:
    """End-to-end planning-system report for recipes, web and audit."""

    id: str
    anchor_node: PlanNode | str = PlanNode.MASTER_PRODUCTION_PLAN
    feedback: PlanFeedback | None = None
    incoming_biases: tuple[PlanBias, ...] = field(default_factory=tuple)
    generated_signals: tuple[PlanSignal, ...] = field(default_factory=tuple)
    affected_nodes: tuple[PlanNode | str, ...] = field(default_factory=tuple)
    recommended_next_steps: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not str(self.id).strip():
            raise ValueError("PlanLinkageReport.id must not be empty")

        object.__setattr__(self, "id", str(self.id))
        object.__setattr__(self, "anchor_node", normalize_plan_node(self.anchor_node))
        if self.feedback is not None and not isinstance(self.feedback, PlanFeedback):
            object.__setattr__(self, "feedback", PlanFeedback(**self.feedback))
        object.__setattr__(
            self,
            "incoming_biases",
            tuple(PlanBias.from_config(bias) for bias in self.incoming_biases),
        )
        object.__setattr__(
            self,
            "generated_signals",
            tuple(signal if isinstance(signal, PlanSignal) else PlanSignal(**signal)
                  for signal in self.generated_signals),
        )
        object.__setattr__(
            self,
            "affected_nodes",
            tuple(normalize_plan_node(node) for node in self.affected_nodes),
        )
        object.__setattr__(
            self,
            "recommended_next_steps",
            _tuple_of_strings(self.recommended_next_steps),
        )
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "anchor_node": self.anchor_node.value,
            "feedback": self.feedback.to_dict() if self.feedback else None,
            "incoming_biases": [
                bias.to_dict() for bias in self.incoming_biases
            ],
            "generated_signals": [
                signal.to_dict() for signal in self.generated_signals
            ],
            "affected_nodes": [node.value for node in self.affected_nodes],
            "recommended_next_steps": list(self.recommended_next_steps),
            "metadata": _json_safe(self.metadata),
        }


def _json_safe(value: Any) -> Any:
    """Recursively normalize runtime planning payloads for JSON boundaries."""

    if isinstance(value, Mapping):
        return {str(_json_safe(key)): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    return value
