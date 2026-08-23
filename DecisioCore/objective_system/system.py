from __future__ import annotations

from dataclasses import replace
from typing import Any

from .evaluator import ResultEvaluator
from .governance import normalize_weights
from .manager import DecisionFactorManager
from .models import (
    DecisionElement,
    DecisionFactor,
    FactorStatus,
    ObjectiveTemplate,
    OptimizationDirection,
    SolverPayload
)
from .operators import OperatorRegistry


_OBJECTIVE_CONFIG_KEYS = {
    "contract_key",
    "decision_factors",
    "direction",
    "factors",
    "governance",
    "marginal_adjustments",
    "enable_governance",
    "engine_type",
    "governance_enabled",
    "objective",
    "objectives",
    "optimization_direction",
    "publish_to_objective",
    "solver_config",
    "strategy",
    "target_engine_key",
    "template",
    "templates",
    "terms",
    "weight_bounds",
    "zero_weight_policy",
}


class ObjectiveTemplateManager:
    """Template helper for objective-system presets and user templates."""

    def __init__(self, templates: dict[str, Any] | None = None) -> None:
        self._templates: dict[str, ObjectiveTemplate] = {}
        for template_config in _builtin_template_configs():
            self.register_template(template_config)
        for template_config in (templates or {}).values():
            self.register_template(template_config)

    def register_template(
            self,
            template: ObjectiveTemplate | dict[str, Any]
    ) -> ObjectiveTemplate:
        objective_template = ObjectiveTemplate.from_config(template)
        self._templates[objective_template.id] = objective_template
        self._templates[objective_template.name] = objective_template

        return objective_template

    def list_templates(self) -> list[dict[str, Any]]:
        seen: set[str] = set()
        templates = []
        for template in self._templates.values():
            if template.id in seen:
                continue

            seen.add(template.id)
            templates.append(template.to_dict())

        return templates

    def load_template(
            self,
            template_name: str,
            manager: DecisionFactorManager
    ) -> ObjectiveTemplate:
        template_key = str(template_name).strip()
        if not template_key:
            raise ValueError("template_name must not be empty")

        template = self._templates.get(template_key)
        if template is None:
            template = self._templates.get(template_key.lower())

        if template is None:
            raise ValueError(f"Unsupported objective template: {template_name}")

        # Importing a template is intentionally manager-mediated so the audit log
        # records the business switch rather than silently mutating raw weights.
        for factor in template.factors:
            manager.register(
                factor,
                on_conflict="replace",
                actor="template",
                reason=f"load_template:{template.id}",
            )

        return template


class ObjectiveSystem:
    """Design-aligned objective system based on decision factors."""

    schema = "DecisioCore.objective_system.v1"

    def __init__(
        self,
        *,
        manager: DecisionFactorManager | None = None,
        templates: ObjectiveTemplateManager | None = None,
        evaluator: ResultEvaluator | None = None,
        direction: OptimizationDirection = OptimizationDirection.MINIMIZE,
        strategy: str = "weighted_sum",
        weight_bounds: dict[str, dict[str, float]] | None = None,
        zero_weight_policy: str = "equal",
        enable_governance: bool = False,
        operator_registry: OperatorRegistry | None = None,
        active_template: ObjectiveTemplate | None = None,
        legacy: dict[str, Any] | None = None,
    ) -> None:
        self.manager = manager or DecisionFactorManager()
        self.templates = templates or ObjectiveTemplateManager()
        self.evaluator = evaluator or ResultEvaluator(self.manager)
        self.direction = direction if isinstance(direction, OptimizationDirection) else OptimizationDirection(str(direction).lower())
        self.strategy = str(strategy or "weighted_sum")
        self.weight_bounds = _normalize_weight_bounds(weight_bounds)
        self.zero_weight_policy = str(zero_weight_policy or "equal")
        self.enable_governance = bool(enable_governance)
        self.operator_registry = operator_registry or OperatorRegistry()
        self.active_template = active_template
        self.legacy = dict(legacy or {})

    @classmethod
    def from_config(cls, config: Any) -> "ObjectiveSystem":
        if isinstance(config, ObjectiveSystem):
            return config

        config = config or {}
        if not isinstance(config, dict):
            system = cls(legacy={"source": "sequence_terms"})
            for factor_config in _legacy_terms_to_factors(config):
                system.manager.register(DecisionFactor.from_config(factor_config))
            return system

        direction = config.get(
            "direction",
            config.get("optimization_direction", OptimizationDirection.MINIMIZE)
        )
        strategy = str(config.get("strategy", "weighted_sum"))
        governance = config.get("governance", {})
        if not isinstance(governance, dict):
            governance = {}

        system = cls(
            direction=direction,
            strategy=strategy,
            templates=ObjectiveTemplateManager(config.get("templates")),
            weight_bounds=config.get(
                "weight_bounds",
                governance.get("weight_bounds")
            ),
            zero_weight_policy=config.get(
                "zero_weight_policy",
                governance.get("zero_weight_policy", "equal")
            ),
            enable_governance=_as_bool(
                config.get(
                    "enable_governance",
                    config.get(
                        "governance_enabled",
                        governance.get(
                            "enabled",
                            governance.get("enable", False)
                        )
                    )
                )
            ),
            legacy={"source": _detect_source(config)}
        )

        factors = _extract_factor_configs(config)
        for factor_config in factors:
            system.manager.register(
                DecisionFactor.from_config(factor_config),
                on_conflict="replace"
            )

        template = config.get("template")
        if template:
            system.active_template = system.templates.load_template(
                str(template), system.manager
            )
            engine_key = _normalize_engine_key(config.get("engine_type", ""))
            if engine_key and not _template_applies_to(
                    system.active_template, engine_key
            ):
                raise ValueError(
                    f"Objective template {system.active_template.id!r} does not apply to engine_type {engine_key!r}"
                )
            system.direction = system.active_template.direction

        return system

    def prepare_solver_payload(
        self,
        solver_api: Any = None,
        solver_config: dict[str, Any] | None = None,
        *,
        direction: OptimizationDirection | None = None,
    ) -> SolverPayload:
        factors = self.manager.query_all()
        if self.enable_governance:
            normalized_factors = normalize_weights(
                factors,
                zero_policy=self.zero_weight_policy,
                lower_bounds=self.weight_bounds.get("lower"),
                upper_bounds=self.weight_bounds.get("upper"),
            )
        else:
            normalized_factors = [
                replace(
                    factor,
                    normalized_weight=(
                        float(factor.weight) if factor.is_enabled else 0.0
                    )
                )
                for factor in factors
            ]
        self.manager.apply_normalization(
            normalized_factors,
            reason=(
                "weight_governance"
                if self.enable_governance
                else "raw_weight_pass_through"
            ),
        )
        enabled_factors = self.manager.query_by_status(FactorStatus.ENABLED)

        merged_solver_config = {}
        if self.active_template is not None:
            merged_solver_config.update(self.active_template.solver_config)
        merged_solver_config.update(solver_config or {})

        payload = self.operator_registry.compile_second(
            self.strategy,
            enabled_factors=enabled_factors,
            solver_config=merged_solver_config,
            solver_api=solver_api,
            direction=direction or self.direction,
        )
        payload.metadata[
            "available_second_operators"
        ] = self.operator_registry.second_names()
        payload.metadata["governance_enabled"] = self.enable_governance
        if self.active_template is not None:
            payload.metadata["template"] = self.active_template.id

        return payload

    def compile_weights(self) -> dict[str, float]:
        """Compile legacy engine weights from enabled decision factors."""

        weights: dict[str, float] = {}
        for factor in self.manager.query_enabled():
            sense = str(factor.metadata.get("sense", "min")).lower()
            signed_weight = -abs(factor.weight) if sense in {
                "max", "maximize", "profit", "reward"
            } else abs(factor.weight)
            weights[factor.name] = weights.get(factor.name, 0.0) + signed_weight

        return weights

    def compile_governed_weights(self) -> dict[str, float]:
        """Compile engine weights from the solver-facing factor weight.

        ``prepare_solver_payload()`` writes the weight used by the second
        operator to ``DecisionFactor.normalized_weight``. When governance is
        disabled, that value is the raw configured weight; when governance is
        enabled, it is the clipped/normalized governance result.
        ``compile_weights()`` remains the raw-weight view.
        """

        weights: dict[str, float] = {}
        for factor in self.manager.query_enabled():
            sense = str(factor.metadata.get("sense", "min")).lower()
            governed_weight = factor.normalized_weight
            if governed_weight == 0 and factor.weight != 0:
                governed_weight = factor.weight
            signed_weight = -abs(governed_weight) if sense in {
                "max", "maximize", "profit", "reward"
            } else abs(governed_weight)

            weights[factor.name] = weights.get(factor.name, 0.0) + signed_weight

        return weights

    def evaluate(self, solve_result: Any) -> dict[str, Any]:
        return self.evaluator.evaluate(solve_result)

    def snapshot(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "direction": self.direction.value,
            "strategy": self.strategy,
            "weight_bounds": dict(self.weight_bounds),
            "zero_weight_policy": self.zero_weight_policy,
            "governance_enabled": self.enable_governance,
            "active_template": self.active_template.to_dict() if self.active_template is not None else None,
            "available_templates": self.templates.list_templates(),
            "available_first_operators": self.operator_registry.first_names(),
            "available_second_operators": self.operator_registry.second_names(),
            "legacy": dict(self.legacy),
            "manager": self.manager.snapshot(),
        }

    def to_objective_contract(
            self,
            payload: SolverPayload | None = None
    ) -> dict[str, Any]:

        return {
            "schema": self.schema,
            "direction": self.direction.value,
            "strategy": self.strategy,
            "template": self.active_template.to_dict() if self.active_template is not None else None,
            "factors": [factor.to_dict() for factor in self.manager.query_all()],
            "solver_payload": payload.to_dict() if payload is not None else None,
            "weights": self.compile_weights(),
            "governed_weights": self.compile_governed_weights(),
            "governance": {
                "enabled": self.enable_governance,
                "weight_bounds": dict(self.weight_bounds),
                "zero_weight_policy": self.zero_weight_policy,
                "audit_log": self.manager.audit_log(limit=20),
            },
            "operators": {
                "first": self.operator_registry.first_names(),
                "second": self.operator_registry.second_names(),
            },
            "legacy": dict(self.legacy),
        }

    def to_dict(self) -> dict[str, Any]:
        contract = self.to_objective_contract()
        # Keep legacy shape discoverable for older callers.
        contract["terms"] = [
            {
                "name": factor.name,
                "weight": factor.weight,
                "sense": factor.metadata.get("sense", "min"),
                "enabled": factor.is_enabled,
                "metadata": dict(factor.metadata),
            }
            for factor in self.manager.query_all()
        ]

        return contract


def _detect_source(config: dict[str, Any]) -> str:
    if "factors" in config or "decision_factors" in config:
        return "decision_factors"

    if "terms" in config or "objectives" in config:
        return "legacy_terms"

    if "objective" in config:
        return "legacy_objective"

    return "legacy_weight_dict"


def _extract_factor_configs(
        config: dict[str, Any]
) -> list[dict[str, Any]]:
    marginal_adjustments = _marginal_adjustment_factor_configs(
        config.get("marginal_adjustments")
    )

    if "factors" in config or "decision_factors" in config:
        factors = config.get("factors", config.get("decision_factors", ()))
        if isinstance(factors, dict):
            base_factors = [
                _factor_from_weight_or_dict(key, value)
                for key, value in factors.items()
            ]
            return base_factors + marginal_adjustments

        base_factors = [
            dict(factor) if isinstance(
                factor, dict
            ) else _factor_from_weight_or_dict(
                str(factor), 1.0
            ) for factor in factors
        ]
        return base_factors + marginal_adjustments

    terms = config.get(
        "terms",
        config.get("objectives", config.get("objective"))
    )
    if terms is not None:
        return _legacy_terms_to_factors(terms) + marginal_adjustments

    legacy_weights = {
        key: value for key, value in config.items()
        if key not in _OBJECTIVE_CONFIG_KEYS and _looks_like_objective_value(value)
    }

    return _legacy_terms_to_factors(legacy_weights) + marginal_adjustments


def _legacy_terms_to_factors(terms: Any) -> list[dict[str, Any]]:
    if terms is None:
        return []

    if isinstance(terms, dict):
        return [
            _factor_from_weight_or_dict(
                key, value
            ) for key, value in terms.items()
        ]

    factors = []
    for index, term in enumerate(terms):
        if isinstance(term, DecisionFactor):
            factors.append(term.to_dict())
        elif isinstance(term, dict):
            name = term.get(
                "name"
            ) or term.get(
                "objective"
            ) or term.get(
                "target"
            ) or f"objective_{index}"
            factors.append(_factor_from_weight_or_dict(str(name), term))
        else:
            name, weight = term if isinstance(
                term, tuple
            ) and len(term) >= 2 else (str(term), 1.0)
            factors.append(_factor_from_weight_or_dict(str(name), weight))

    return factors


def _marginal_adjustment_factor_configs(
        adjustments: Any
) -> list[dict[str, Any]]:
    """Return DecisionFactor configs generated by marginal_control.

    These factors intentionally keep unique ``id`` values while sharing the
    canonical objective-system ``name``. That lets compile_weights aggregate
    multiple boundary-origin adjustments without replacing the base factor.
    """

    if adjustments is None:
        return []

    if isinstance(adjustments, dict):
        raw_items = [
            {
                "name": str(name),
                "weight": value,
            }
            for name, value in adjustments.items()
        ]
    elif isinstance(adjustments, (list, tuple)):
        raw_items = list(adjustments)
    else:
        raise ValueError(
            "marginal_adjustments must be a dictionary or list of factor configs"
        )

    factors: list[dict[str, Any]] = []
    for index, item in enumerate(raw_items):
        if not isinstance(item, dict):
            raise ValueError(
                "marginal_adjustments list items must be dictionaries"
            )

        name = str(item.get(
            "name"
        ) or item.get(
            "objective"
        ) or item.get(
            "target"
        ) or "").strip()
        if not name:
            raise ValueError(
                "marginal adjustment requires name/objective/target"
            )

        raw_weight = float(
            item.get("weight", item.get("objective_weight", 1.0))
        )
        sense = str(item.get("sense", "max" if raw_weight < 0 else "min"))
        metadata = {
            **dict(item.get("metadata", {}) or {}),
            **{
                key: value for key, value in item.items()
                if key not in {
                    "id",
                    "name",
                    "objective",
                    "target",
                    "weight",
                    "objective_weight",
                    "sense",
                    "metadata",
                    "elements",
                    "source",
                    "created_by",
                }
            },
            "sense": sense,
            "source": "marginal_control",
        }
        factors.append({
            "id": str(item.get("id") or f"marginal_control:{index}:{name}"),
            "name": name,
            "status": item.get("status", "ENABLED"),
            "weight": abs(raw_weight),
            "source": item.get("source", "CONSTRUCTED"),
            "created_by": item.get("created_by", "marginal_control"),
            "elements": item.get("elements") or [
                {
                    "id": f"{name}_marginal_adjustment",
                    "type": name,
                    "impact": 1.0,
                    "metadata": {
                        "source": "marginal_control",
                    },
                }
            ],
            "metadata": metadata,
        })

    return factors


def _factor_from_weight_or_dict(name: str, value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        weight = float(value.get("weight", 1.0))
        sense = str(value.get("sense", "min"))
        enabled = bool(value.get("enabled", True))
        elements = value.get("elements") or [{
            "id": f"{name}_element",
            "type": value.get("target", name),
            "impact": float(value.get("impact", 1.0)),
            "variables": tuple(value.get("variables", ())),
        }]
        metadata = {
            key: item for key, item in value.items()
            if key not in {
                    "id", "name", "objective", "target", "weight",
                    "sense", "enabled", "elements", "impact", "variables"
            }
        }
    else:
        weight = float(value)
        sense = "min"
        enabled = True
        elements = [{"id": f"{name}_element", "type": name, "impact": 1.0}]
        metadata = {}

    metadata["sense"] = sense
    factor_config = {
        "id": str(name),
        "name": str(name),
        "status": "ENABLED" if enabled else "DISABLED",
        "weight": weight,
        "source": "PRESET",
        "elements": elements,
        "metadata": metadata,
    }
    factor_config.update(metadata)

    return factor_config


def _looks_like_objective_value(value: Any) -> bool:
    if isinstance(value, (int, float)):
        return True

    return isinstance(value, dict) and (
        "weight" in value or "sense" in value or "target" in value
    )


def _normalize_weight_bounds(
        bounds: dict[str, Any] | None
) -> dict[str, dict[str, float]]:
    normalized = {"lower": {}, "upper": {}}
    if not isinstance(bounds, dict):
        return normalized

    for bound_key in ("lower", "upper"):
        raw = bounds.get(bound_key, {})
        if isinstance(raw, dict):
            normalized[bound_key] = {
                str(key): float(value) for key, value in raw.items()
            }

    for factor_name, raw in bounds.items():
        if factor_name in {"lower", "upper"} or not isinstance(raw, dict):
            continue

        if "lower" in raw:
            normalized["lower"][str(factor_name)] = float(raw["lower"])
        if "upper" in raw:
            normalized["upper"][str(factor_name)] = float(raw["upper"])

    return normalized


def _template_applies_to(template: ObjectiveTemplate, engine_key: str) -> bool:
    if not template.applies_to:
        return True
    return _normalize_engine_key(engine_key) in template.applies_to


def _normalize_engine_key(value: Any) -> str:
    return str(value).strip().lower().replace("-", "_")


def _builtin_template_configs() -> list[dict[str, Any]]:
    return [
        {
            "id": "delivery_first",
            "name": "交期优先",
            "direction": "minimize",
            "applies_to": ("workshop",),
            "factors": [
                {"id": "demand_balance", "name": "demand_balance", "weight": 3.0},
                {"id": "capacity_wait_time", "name": "capacity_wait_time", "weight": 1.0},
            ],
            "solver_config": {"template": "delivery_first"},
        },
        {
            "id": "capacity_first",
            "name": "产能优先",
            "direction": "minimize",
            "applies_to": ("workshop",),
            "factors": [
                {"id": "capacity_wait_time", "name": "capacity_wait_time", "weight": 3.0},
                {"id": "demand_balance", "name": "demand_balance", "weight": 1.0},
            ],
            "solver_config": {"template": "capacity_first"},
        },
        {
            "id": "changeover_first",
            "name": "切换优先",
            "direction": "minimize",
            "applies_to": ("circular_sequence",),
            "factors": [
                {"id": "changeover_color", "name": "changeover_color", "weight": 2.0},
                {"id": "changeover_capacity", "name": "changeover_capacity", "weight": 2.0},
                {"id": "demand_balance", "name": "demand_balance", "weight": 1.0},
            ],
            "solver_config": {"template": "changeover_first"},
            "metadata": {
                "business_semantics": (
                    "Suppress or price sequence/circular changeover through "
                    "objective-system factors while keeping pair-wise policy "
                    "details in the scheduling changeover interface."
                ),
                "changeover_policy_route": (
                    "production.scheduling.changeover.* -> "
                    "engine_adapters.CircularSequenceEngine"
                ),
                "supported_policy_fields": (
                    "field_values",
                    "weights",
                    "default_weight",
                    "same_weight",
                    "empty_weight",
                    "forbidden",
                    "directed",
                ),
                "solver_policy_status": "interface_ready_solver_pending",
            },
        },
    ]


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "on"}
