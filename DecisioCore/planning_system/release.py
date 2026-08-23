# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Runtime release package from MPS result to scheduling input view.

The planning system treats MPS as the coordination center.  A workshop
planning result does not directly become a new scheduling database.  It first
becomes a runtime release package:

``planning_result -> PlanReleasePackage -> SchedulingInputView -> SchedulingRecipeBinding``

Business meaning:
    MPS decides what should be produced in each time bucket and workcenter.
    Scheduling decides the local execution order after tasks are released and
    material readiness has been confirmed by the planning layer.  This module
    keeps that handoff explicit, read-only and configurable.

The package is intentionally JSON-safe and database-free.  Release filtering
only affects the runtime package; it never mutates the standardized APS data
contract.  If evidence is needed, callers may persist ``to_dict()`` output as
an independent record.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_SCHEDULING_BINDINGS: dict[str, dict[str, Any]] = {
    "injection_molding_linkage_base": {
        "recipe_name": "planning_system_injection_molding_release_scheduling",
        "recipe_path": (
            "DecisioCore/examples/agent_recipes/"
            "planning_system_injection_molding_release_scheduling.yaml"
        ),
        "data_source": (
            "DataSets/ScenarioLibrary/planning_linkage_base/"
            "injection_molding_linkage_base/job_scheduling/baseline/data.db"
        ),
        "demo_script": "DecisioCore/examples/planning_system_release_scheduling_chain_demo.py",
        "engine_type": "circular_sequence",
        "business_type": "job_scheduling",
    },
    "automotive_parts_linkage_base": {
        "recipe_name": "planning_system_automotive_release_scheduling",
        "recipe_path": (
            "DecisioCore/examples/agent_recipes/"
            "planning_system_automotive_release_scheduling.yaml"
        ),
        "data_source": (
            "DataSets/ScenarioLibrary/planning_linkage_base/"
            "automotive_parts_linkage_base/job_scheduling/baseline/data.db"
        ),
        "demo_script": (
            "DecisioCore/examples/"
            "planning_system_automotive_release_scheduling_chain_demo.py"
        ),
        "engine_type": "circular_sequence",
        "business_type": "job_scheduling",
    },
}


@dataclass(frozen=True)
class ReleasedTask:
    """A single MPS output item released toward local scheduling.

    ``product`` and ``process`` come from the standardized data interface.
    ``quantity`` comes from restored MPS output.  The task is not yet a
    scheduled operation sequence; it is a release candidate that scheduling can
    consume after local assumptions are satisfied.
    """

    id: str
    scene_id: str
    product_id: Any
    process_id: Any
    workcenter_id: Any
    time_unit: Any
    quantity: float
    priority: int
    release_reason: str = "mps_planning_result"
    kitting_assumption: str = "confirmed_by_planning_layer_or_release_gate"
    capacity_assumption: str = "checked_by_mps_capacity_view"
    source_record: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "scene_id": self.scene_id,
            "product_id": _json_safe(self.product_id),
            "process_id": _json_safe(self.process_id),
            "workcenter_id": _json_safe(self.workcenter_id),
            "time_unit": _json_safe(self.time_unit),
            "quantity": float(self.quantity),
            "priority": int(self.priority),
            "release_reason": self.release_reason,
            "kitting_assumption": self.kitting_assumption,
            "capacity_assumption": self.capacity_assumption,
            "source_record": _json_safe(self.source_record),
            "metadata": _json_safe(self.metadata),
        }


@dataclass(frozen=True)
class ReleaseValidationReport:
    """Validation summary for MPS-to-scheduling release handoff."""

    status: str
    task_count: int
    total_quantity: float
    zero_quantity_records: int = 0
    negative_quantity_records: int = 0
    filtered_records: int = 0
    missing_process_ids: tuple[Any, ...] = field(default_factory=tuple)
    missing_product_mappings: tuple[Any, ...] = field(default_factory=tuple)
    missing_workcenter_mappings: tuple[Any, ...] = field(default_factory=tuple)
    filter_policy: dict[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = field(default_factory=tuple)
    errors: tuple[str, ...] = field(default_factory=tuple)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "DecisioCore.planning_system.release_validation.v1",
            "status": self.status,
            "task_count": int(self.task_count),
            "total_quantity": float(self.total_quantity),
            "zero_quantity_records": int(self.zero_quantity_records),
            "negative_quantity_records": int(self.negative_quantity_records),
            "filtered_records": int(self.filtered_records),
            "missing_process_ids": _sorted_json_values(self.missing_process_ids),
            "missing_product_mappings": _sorted_json_values(self.missing_product_mappings),
            "missing_workcenter_mappings": _sorted_json_values(self.missing_workcenter_mappings),
            "filter_policy": _json_safe(self.filter_policy),
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "metadata": _json_safe(self.metadata),
        }


@dataclass(frozen=True)
class PlanReleasePackage:
    """Runtime package that releases MPS output to a scheduling-facing view."""

    id: str
    scene_id: str
    source: str
    tasks: tuple[ReleasedTask, ...] = field(default_factory=tuple)
    validation: ReleaseValidationReport | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "DecisioCore.planning_system.release_package.v1",
            "id": self.id,
            "scene_id": self.scene_id,
            "source": self.source,
            "policy": {
                "database_write": False,
                "storage": "runtime_interface_data",
                "handoff": "MPS planning_result -> scheduling input view",
            },
            "tasks": [task.to_dict() for task in self.tasks],
            "task_count": len(self.tasks),
            "total_quantity": float(sum(task.quantity for task in self.tasks)),
            "validation": (
                self.validation.to_dict() if self.validation else None
            ),
            "metadata": _json_safe(self.metadata),
        }


@dataclass(frozen=True)
class SchedulingInputView:
    """Scheduling-facing projection of a release package.

    It names the released tasks and the business objects required by a later
    scheduling recipe.  It deliberately does not claim that a new scheduling
    ``data.db`` has been built.
    """

    id: str
    scene_id: str
    source_release_package_id: str
    tasks: tuple[ReleasedTask, ...] = field(default_factory=tuple)
    required_objects: dict[str, list[Any]] = field(default_factory=dict)
    validation: ReleaseValidationReport | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "DecisioCore.planning_system.scheduling_input_view.v1",
            "id": self.id,
            "scene_id": self.scene_id,
            "source_release_package_id": self.source_release_package_id,
            "policy": {
                "database_write": False,
                "meaning": "runtime view for scheduling handoff",
                "next_step": "bind to a concrete scheduling recipe/data view before solving",
            },
            "required_objects": _json_safe(self.required_objects),
            "tasks": [task.to_dict() for task in self.tasks],
            "task_count": len(self.tasks),
            "validation": (
                self.validation.to_dict() if self.validation else None
            ),
            "metadata": _json_safe(self.metadata),
        }


@dataclass(frozen=True)
class SchedulingRecipeBinding:
    """Concrete scheduling recipe selected for a runtime release view.

    The binding closes the engineering gap between an MPS release view and a
    runnable local scheduling flow.  It is still runtime interface data: the
    original MPS database and the scheduling database stay read-only.
    """

    id: str
    scene_id: str
    source_release_package_id: str
    recipe_name: str = ""
    recipe_path: str = ""
    data_source: str = ""
    demo_script: str = ""
    engine_type: str = ""
    status: str = "unbound"
    required_objects: dict[str, list[Any]] = field(default_factory=dict)
    validation: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "DecisioCore.planning_system.scheduling_recipe_binding.v1",
            "id": self.id,
            "scene_id": self.scene_id,
            "source_release_package_id": self.source_release_package_id,
            "recipe_name": self.recipe_name,
            "recipe_path": self.recipe_path,
            "data_source": self.data_source,
            "demo_script": self.demo_script,
            "engine_type": self.engine_type,
            "status": self.status,
            "required_objects": _json_safe(self.required_objects),
            "validation": _json_safe(self.validation),
            "metadata": _json_safe(self.metadata),
        }


def build_release_package(
    planning_result: Iterable[Any],
    business_data: Any,
    *,
    scene_id: str = "",
    package_id: str = "",
    source: str = "ctx.derived.planning_result:workshop",
    release_policy: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> PlanReleasePackage:
    """Build a runtime release package from restored MPS result records.

    ``release_policy`` may narrow the runtime handoff by product, process,
    workcenter, time bucket or minimum quantity.  It represents a business
    release gate, not a database transformation.
    """

    scene = str(scene_id or "unknown_scene")
    policy = _normalize_release_policy(release_policy)
    pid_to_info = _process_lookup(business_data)
    missing_process_ids: set[Any] = set()
    missing_product_mappings: set[Any] = set()
    missing_workcenter_mappings: set[Any] = set()
    zero_quantity_records = 0
    negative_quantity_records = 0
    filtered_records = 0
    tasks: list[ReleasedTask] = []

    for _index, record in enumerate(planning_result or ()):
        process_id = _record_value(record, "process")
        quantity = _as_float(_record_value(record, "number", 0.0), 0.0)
        if quantity == 0:
            zero_quantity_records += 1
            continue
        if quantity < 0:
            negative_quantity_records += 1
            continue

        info = pid_to_info.get(_hashable_key(process_id))
        if info is None:
            missing_process_ids.add(process_id)
            continue

        product_id = info.get("product_id")
        if product_id is None:
            missing_product_mappings.add(process_id)

        workcenter_id = _record_value(record, "workcenter", info.get("workcenter_id"))
        if workcenter_id is None:
            missing_workcenter_mappings.add(process_id)

        time_unit = _record_value(record, "time_unit")
        task = ReleasedTask(
            id=_release_task_id(scene, len(tasks), process_id, workcenter_id, time_unit),
            scene_id=scene,
            product_id=product_id,
            process_id=process_id,
            workcenter_id=workcenter_id,
            time_unit=time_unit,
            quantity=quantity,
            priority=len(tasks) + 1,
            source_record={
                "process": process_id,
                "workcenter": workcenter_id,
                "time_unit": time_unit,
                "number": quantity,
                "value_1": _record_value(record, "value_1", None),
                "value_2": _record_value(record, "value_2", None),
                "value_3": _record_value(record, "value_3", None),
            },
            metadata={
                "product_name": info.get("product_name"),
                "workcenter_name": info.get("workcenter_name"),
                "operation_number": info.get("operation_number"),
            },
        )
        if not _task_matches_release_policy(task, policy):
            filtered_records += 1
            continue
        max_tasks = policy.get("max_tasks")
        if max_tasks is not None and len(tasks) >= int(max_tasks):
            filtered_records += 1
            continue
        tasks.append(task)

    errors: list[str] = []
    warnings: list[str] = []
    if missing_process_ids:
        errors.append("some MPS result process ids are not present in business_data.process")
    if missing_product_mappings:
        errors.append("some process rows do not map to a product id")
    if missing_workcenter_mappings:
        warnings.append("some process rows do not map to a workcenter id")
    if zero_quantity_records:
        warnings.append("zero-quantity MPS result records were ignored")
    if negative_quantity_records:
        warnings.append("negative-quantity MPS result records were ignored")
    if filtered_records:
        warnings.append("some MPS result records were filtered by release_policy")
    if not tasks and not errors:
        warnings.append("no positive MPS release task was generated")

    status = "error" if errors else ("warning" if warnings else "ok")
    validation = ReleaseValidationReport(
        status=status,
        task_count=len(tasks),
        total_quantity=sum(task.quantity for task in tasks),
        zero_quantity_records=zero_quantity_records,
        negative_quantity_records=negative_quantity_records,
        filtered_records=filtered_records,
        missing_process_ids=tuple(missing_process_ids),
        missing_product_mappings=tuple(missing_product_mappings),
        missing_workcenter_mappings=tuple(missing_workcenter_mappings),
        filter_policy=policy,
        warnings=tuple(warnings),
        errors=tuple(errors),
        metadata={
            "business_data_type": type(business_data).__name__,
            "source": source,
            "release_policy_active": bool(policy),
        },
    )
    return PlanReleasePackage(
        id=package_id or f"{scene}.mps_release",
        scene_id=scene,
        source=source,
        tasks=tuple(tasks),
        validation=validation,
        metadata=dict(metadata or {}),
    )


def build_scheduling_input_view(
    release_package: PlanReleasePackage,
    *,
    view_id: str = "",
    metadata: Mapping[str, Any] | None = None,
) -> SchedulingInputView:
    """Project a release package into a scheduling-facing runtime view."""

    tasks = release_package.tasks
    required_objects = {
        "product_ids": _sorted_json_values(
            task.product_id for task in tasks if task.product_id is not None
        ),
        "process_ids": _sorted_json_values(
            task.process_id for task in tasks if task.process_id is not None
        ),
        "workcenter_ids": _sorted_json_values(
            task.workcenter_id for task in tasks if task.workcenter_id is not None
        ),
        "time_units": _sorted_json_values(
            task.time_unit for task in tasks if task.time_unit is not None
        ),
    }
    return SchedulingInputView(
        id=view_id or f"{release_package.id}.scheduling_view",
        scene_id=release_package.scene_id,
        source_release_package_id=release_package.id,
        tasks=tasks,
        required_objects=required_objects,
        validation=release_package.validation,
        metadata={
            "source": "PlanReleasePackage",
            "scheduling_boundary": (
                "scheduling consumes released, locally ready tasks; "
                "material readiness is governed before release"
            ),
            **dict(metadata or {}),
        },
    )





def validate_scheduling_semantic_consistency(
    scheduling_input_view: SchedulingInputView | Mapping[str, Any],
    scheduling_business_data: Any,
    *,
    strict: bool = False,
    coverage_policy: str = "local_subset_expected",
    dimension_policies: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Validate semantic coverage between release view and scheduling data.

    Industry calibration:
        MPS is the cross-plan coordination center. Detailed scheduling usually
        consumes a released, locally executable subset of MPS tasks rather than
        a full copy of the MPS universe. Therefore partial coverage is reported
        as an explicit business state instead of being treated as a generic
        defect. Use ``strict=True`` when the business flow requires the
        concrete scheduling view to fully cover the released package.

        ``dimension_policies`` lets a scenario explicitly say which dimensions
        may be partial local views and which dimensions must be fully covered.
        For example, product/time may be required while process/workcenter may
        intentionally stay local for a short-horizon scheduling view.
    """

    required = _view_required_objects(scheduling_input_view)
    available = {
        "product_ids": _business_frame_values(
            scheduling_business_data,
            "product",
            getattr(scheduling_business_data, "product_field", None),
            ("product", "id"),
        ),
        "process_ids": _business_frame_values(
            scheduling_business_data,
            "process",
            getattr(scheduling_business_data, "process_field", None),
            ("process", "id"),
        ),
        "workcenter_ids": _business_frame_values(
            scheduling_business_data,
            "workcenter",
            ("workcenter", "id"),
            ("process_adaptor", "workcenter"),
            ("capacity", "workcenter"),
        ),
        "time_units": _business_frame_values(
            scheduling_business_data,
            "capacity",
            ("time_unit", "id"),
            ("capacity", "time_unit"),
        ),
    }

    checks: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    warnings: list[str] = []
    notes: list[str] = []
    for key, label in (
        ("product_ids", "product"),
        ("process_ids", "process"),
        ("workcenter_ids", "workcenter"),
        ("time_units", "time_unit"),
    ):
        required_values = _sorted_json_values(required.get(key, []) or [])
        available_values = _sorted_json_values(available.get(key, []) or [])
        missing = _values_not_in(required_values, available_values)
        overlap = _values_overlap(required_values, available_values)
        coverage_status = _semantic_coverage_status(
            required_values,
            available_values,
            missing,
            overlap,
        )
        dimension_policy = _semantic_dimension_policy(
            key,
            coverage_policy,
            dimension_policies,
        )
        status = _semantic_check_status(
            coverage_status,
            strict,
            dimension_policy,
        )
        message = _semantic_coverage_message(label, coverage_status)
        if status == "error":
            errors.append(message)
        elif status == "warning":
            warnings.append(message)
        elif message:
            notes.append(message)
        checks[key] = {
            "status": status,
            "coverage_status": coverage_status,
            "coverage_policy": coverage_policy,
            "dimension_policy": dimension_policy,
            "required_count": len(required_values),
            "available_count": len(available_values),
            "overlap_count": len(overlap),
            "missing_count": len(missing),
            "required_sample": required_values[:12],
            "available_sample": available_values[:12],
            "overlap_sample": overlap[:12],
            "missing": missing[:20],
            "business_interpretation": _semantic_business_interpretation(
                label,
                coverage_status,
                dimension_policy,
            ),
            "recommended_action": _semantic_recommended_action(
                label,
                coverage_status,
                dimension_policy,
            ),
        }

    status = "error" if errors else ("warning" if warnings else "ok")
    return {
        "schema": "DecisioCore.planning_system.semantic_consistency.v1",
        "status": status,
        "strict": bool(strict),
        "coverage_policy": coverage_policy,
        "dimension_policies": {
            key: _semantic_dimension_policy(key, coverage_policy, dimension_policies)
            for key in ("product_ids", "process_ids", "workcenter_ids", "time_units")
        },
        "meaning": (
            "audit release-view objects against the concrete scheduling data "
            "view before treating local scheduling as the next executable step"
        ),
        "industry_calibration": (
            "MPS coordinates demand, capacity, material readiness and plan "
            "feedback; local scheduling consumes released short-horizon tasks "
            "and may intentionally cover only a subset of the MPS result."
        ),
        "checks": checks,
        "notes": notes,
        "warnings": warnings,
        "errors": errors,
    }


def build_next_release_policy_from_scheduling_feedback(
    feedback: Any,
    scheduling_input_view: SchedulingInputView | Mapping[str, Any] | None = None,
    *,
    base_policy: Mapping[str, Any] | None = None,
    max_tasks: int | None = None,
) -> dict[str, Any]:
    """Derive a next-cycle release policy from scheduling feedback.

    Business meaning:
        Local scheduling is not allowed to rewrite MPS data.  It can, however,
        report sequence/circular changeover pressure back to the MPS center.
        This function converts that runtime feedback into a candidate release
        policy for the next cycle.  The policy can be passed to
        ``build_release_package`` and remains runtime interface data.
    """

    biases = _feedback_biases(feedback)
    schedule_biases = [
        bias for bias in biases
        if _bias_type_value(_record_value(bias, "bias_type", "")) == "schedule_feedback"
    ]
    metrics = _aggregate_schedule_feedback_metrics(schedule_biases)
    view_objects = _view_required_objects(scheduling_input_view)
    task_count = _view_task_count(scheduling_input_view)

    weighted_cost = _as_float(metrics.get("weighted_changeover_cost"), 0.0)
    strategy = (
        "staged_by_time_window"
        if weighted_cost > 0
        else "keep_current_release"
    )
    policy: dict[str, Any] = dict(base_policy or {})
    policy.update(
        {
            "reason": "next-cycle release policy derived from scheduling feedback",
            "release_strategy": strategy,
            "source_feedback_id": _feedback_id(feedback),
            "feedback_metrics": metrics,
        }
    )

    workcenter_ids = list(view_objects.get("workcenter_ids") or [])
    if workcenter_ids:
        policy["workcenter_ids"] = workcenter_ids

    # A high changeover signal usually means the next release should be staged
    # instead of pushing the entire MPS bucket into the local sequence at once.
    time_units = list(view_objects.get("time_units") or [])
    if strategy == "staged_by_time_window" and time_units:
        policy["time_units"] = time_units[:2]

    if strategy == "staged_by_time_window" and task_count > 0:
        limit = max_tasks if max_tasks is not None else 12
        policy["max_tasks"] = max(1, min(int(limit), int(task_count)))
    elif max_tasks is not None:
        policy["max_tasks"] = int(max_tasks)

    return _normalize_release_policy(policy)


def build_release_policy_candidates_from_scheduling_feedback(
    feedback: Any,
    scheduling_input_view: SchedulingInputView | Mapping[str, Any] | None = None,
    *,
    base_policy: Mapping[str, Any] | None = None,
    max_tasks: int | None = None,
) -> dict[str, Any]:
    """Build a strategy family for the next MPS release cycle.

    The selected policy keeps the deterministic behavior of
    ``build_next_release_policy_from_scheduling_feedback``. Additional
    candidates expose business alternatives that a later recipe, web demo or
    human planner can choose from: staged release, changeover suppression,
    bottleneck priority, small-batch probing and emergency insertion.
    """

    base = dict(base_policy or {})
    selected = build_next_release_policy_from_scheduling_feedback(
        feedback,
        scheduling_input_view,
        base_policy=base,
        max_tasks=max_tasks,
    )
    biases = _feedback_biases(feedback)
    schedule_biases = [
        bias for bias in biases
        if _bias_type_value(_record_value(bias, "bias_type", "")) == "schedule_feedback"
    ]
    metrics = _aggregate_schedule_feedback_metrics(schedule_biases)
    view_objects = _view_required_objects(scheduling_input_view)
    task_count = _view_task_count(scheduling_input_view)
    weighted_cost = _as_float(metrics.get("weighted_changeover_cost"), 0.0)
    time_units = list(view_objects.get("time_units") or [])
    workcenter_ids = list(view_objects.get("workcenter_ids") or [])

    def limit(default: int) -> int:
        requested = int(max_tasks) if max_tasks is not None else int(default)
        if task_count <= 0:
            return max(1, requested)
        return max(1, min(requested, int(task_count)))

    candidates = [
        _release_policy_candidate(
            "selected_next_cycle",
            "当前推荐策略",
            "沿用系统当前推荐的下一轮释放策略，适合作为默认二轮联动入口。",
            selected,
            True,
            "generated_by_build_next_release_policy_from_scheduling_feedback",
            priority=1,
        )
    ]

    staged = {
        **base,
        "reason": "stage release by early time buckets after scheduling feedback",
        "release_strategy": "staged_by_time_window",
        "source_feedback_id": _feedback_id(feedback),
        "feedback_metrics": metrics,
        "time_units": time_units[:2] if time_units else [],
        "workcenter_ids": workcenter_ids,
        "max_tasks": limit(12),
    }
    candidates.append(_release_policy_candidate(
        "staged_by_time_window",
        "按时间窗分段释放",
        "先释放靠前时间桶，降低一次性下发任务过多造成的局部切换压力。",
        staged,
        bool(time_units and task_count),
        "requires time bucket information from the release view",
        priority=2,
    ))

    suppression = {
        **base,
        "reason": "suppress local changeover pressure by narrowing the next release",
        "release_strategy": "changeover_suppression",
        "source_feedback_id": _feedback_id(feedback),
        "feedback_metrics": metrics,
        "time_units": time_units[:1] if time_units else [],
        "workcenter_ids": workcenter_ids,
        "max_tasks": limit(8),
    }
    candidates.append(_release_policy_candidate(
        "changeover_suppression",
        "切换抑制释放",
        "当排程反馈显示切换代价较高时，缩小下一轮释放包，优先稳定局部序列。",
        suppression,
        bool(weighted_cost > 0 and task_count),
        "requires positive sequence or circular changeover feedback",
        priority=3,
    ))

    bottleneck = {
        **base,
        "reason": "prioritize released tasks on observed workcenter scope",
        "release_strategy": "bottleneck_priority",
        "source_feedback_id": _feedback_id(feedback),
        "feedback_metrics": metrics,
        "workcenter_ids": workcenter_ids,
        "max_tasks": limit(12),
    }
    candidates.append(_release_policy_candidate(
        "bottleneck_priority",
        "瓶颈/工作中心优先",
        "围绕释放视图中的工作中心范围组织下一轮任务，便于后续叠加瓶颈识别与负荷平衡。",
        bottleneck,
        bool(workcenter_ids and task_count),
        "requires workcenter coverage in the scheduling input view",
        priority=4,
    ))

    probe = {
        **base,
        "reason": "small batch probe before wider release",
        "release_strategy": "small_batch_probe",
        "source_feedback_id": _feedback_id(feedback),
        "feedback_metrics": metrics,
        "time_units": time_units[:1] if time_units else [],
        "workcenter_ids": workcenter_ids,
        "max_tasks": limit(4),
    }
    candidates.append(_release_policy_candidate(
        "small_batch_probe",
        "小批量试探释放",
        "在反馈不确定或约束较紧时先下发少量任务，观察排程反馈后再扩大释放范围。",
        probe,
        bool(task_count),
        "requires at least one released task",
        priority=5,
    ))

    emergency_product_ids = list(base.get("emergency_product_ids") or [])
    emergency_process_ids = list(base.get("emergency_process_ids") or [])
    emergency = {
        **base,
        "reason": "insert emergency tasks into the next release package",
        "release_strategy": "emergency_insertion",
        "source_feedback_id": _feedback_id(feedback),
        "feedback_metrics": metrics,
        "product_ids": emergency_product_ids or base.get("product_ids") or [],
        "process_ids": emergency_process_ids or base.get("process_ids") or [],
        "max_tasks": limit(6),
    }
    candidates.append(_release_policy_candidate(
        "emergency_insertion",
        "紧急任务插入",
        "当外部输入指定紧急制品或工艺时，将紧急对象映射为下一轮释放过滤条件。",
        emergency,
        bool(emergency_product_ids or emergency_process_ids),
        "requires emergency_product_ids or emergency_process_ids in base_policy",
        priority=6,
    ))

    return {
        "schema": "DecisioCore.planning_system.release_policy_candidates.v1",
        "source_feedback_id": _feedback_id(feedback),
        "selected": selected,
        "candidate_count": len(candidates),
        "applicable_candidate_count": sum(1 for item in candidates if item["applicable"]),
        "feedback_metrics": metrics,
        "view_summary": {
            "task_count": task_count,
            "workcenter_ids": _sorted_json_values(workcenter_ids),
            "time_units": _sorted_json_values(time_units),
        },
        "candidates": candidates,
    }


def build_scheduling_recipe_binding(
    scheduling_input_view: SchedulingInputView,
    *,
    config: Mapping[str, Any] | None = None,
) -> SchedulingRecipeBinding:
    """Bind a scheduling input view to a concrete recipe/data source."""

    config = dict(config or {})
    override = dict(config.get("scheduling_binding", {}) or {})
    scene_id = scheduling_input_view.scene_id
    base = dict(DEFAULT_SCHEDULING_BINDINGS.get(scene_id, {}) or {})
    base.update(override)
    if not base:
        return SchedulingRecipeBinding(
            id=f"{scheduling_input_view.id}.binding",
            scene_id=scene_id,
            source_release_package_id=scheduling_input_view.source_release_package_id,
            status="unbound",
            required_objects=scheduling_input_view.required_objects,
            validation={
                "status": "unbound",
                "warnings": [
                    "no scheduling recipe binding is configured for this scene"
                ],
                "errors": [],
            },
            metadata={"default_binding_available": False},
        )

    warnings: list[str] = []
    errors: list[str] = []
    recipe_path = str(base.get("recipe_path") or "")
    data_source = str(base.get("data_source") or "")
    demo_script = str(base.get("demo_script") or "")
    if recipe_path and not _project_relative_path_exists(recipe_path):
        errors.append(f"scheduling recipe does not exist: {recipe_path}")
    if data_source and not _project_relative_path_exists(data_source):
        errors.append(f"scheduling data source does not exist: {data_source}")
    if demo_script and not _project_relative_path_exists(demo_script):
        warnings.append(f"scheduling demo script does not exist yet: {demo_script}")
    if not scheduling_input_view.tasks:
        warnings.append("scheduling input view has no released tasks")
    status = "error" if errors else ("warning" if warnings else "ok")

    return SchedulingRecipeBinding(
        id=str(base.get("id") or f"{scheduling_input_view.id}.binding"),
        scene_id=scene_id,
        source_release_package_id=scheduling_input_view.source_release_package_id,
        recipe_name=str(base.get("recipe_name") or ""),
        recipe_path=recipe_path,
        data_source=data_source,
        demo_script=demo_script,
        engine_type=str(base.get("engine_type") or ""),
        status=status,
        required_objects=scheduling_input_view.required_objects,
        validation={
            "status": status,
            "warnings": warnings,
            "errors": errors,
            "release_task_count": len(scheduling_input_view.tasks),
        },
        metadata={
            "default_binding_available": scene_id in DEFAULT_SCHEDULING_BINDINGS,
            "business_type": base.get("business_type"),
            **dict(base.get("metadata", {}) or {}),
        },
    )


def build_release_outputs_from_context(
    ctx: Any,
    config: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Build JSON-safe release outputs from a DecisionContext.

    Missing ``planning_result`` or ``business_data`` is not fatal for
    ``impact_analysis`` because callers may only want linkage signals from an
    explicit planning report.  In that case this function returns an
    unavailable payload instead of raising.
    """

    config = dict(config or {})
    scene_id = _scene_id_from_context(ctx, config)
    result_key, planning_result = _planning_result_from_context(ctx)
    business_data = getattr(ctx, "derived", {}).get("business_data")
    if planning_result is None or business_data is None:
        reason = []
        if planning_result is None:
            reason.append("planning_result is missing")
        if business_data is None:
            reason.append("business_data is missing")
        unavailable = {
            "schema": "DecisioCore.planning_system.release_package.v1",
            "status": "unavailable",
            "scene_id": scene_id,
            "reason": "; ".join(reason),
            "policy": {"database_write": False, "storage": "runtime_interface_data"},
        }
        scheduling_view = {
            "schema": "DecisioCore.planning_system.scheduling_input_view.v1",
            "status": "unavailable",
            "scene_id": scene_id,
            "reason": unavailable["reason"],
            "policy": {"database_write": False, "storage": "runtime_interface_data"},
        }
        binding = {
            "schema": "DecisioCore.planning_system.scheduling_recipe_binding.v1",
            "status": "unavailable",
            "scene_id": scene_id,
            "reason": unavailable["reason"],
        }
        return unavailable, scheduling_view, binding

    package = build_release_package(
        planning_result,
        business_data,
        scene_id=scene_id,
        package_id=str(config.get("release_package_id") or ""),
        source=f"ctx.derived.{result_key}",
        release_policy=config.get("release_policy"),
        metadata={
            "request_id": getattr(ctx, "request_id", ""),
            "source_action": "planning_system.impact_analysis",
        },
    )
    view = build_scheduling_input_view(package)
    binding = build_scheduling_recipe_binding(view, config=config)
    return package.to_dict(), view.to_dict(), binding.to_dict()




def _release_policy_candidate(
    candidate_id: str,
    label: str,
    business_meaning: str,
    policy: Mapping[str, Any],
    applicable: bool,
    reason: str,
    *,
    priority: int,
) -> dict[str, Any]:
    normalized = _normalize_release_policy(policy)
    return {
        "id": candidate_id,
        "label": label,
        "priority": int(priority),
        "applicable": bool(applicable),
        "status": "applicable" if applicable else "not_applicable",
        "business_meaning": business_meaning,
        "applicability_reason": reason,
        "policy": normalized if applicable else {},
    }


def _business_frame_values(
    business_data: Any,
    frame_name: str,
    *candidate_fields: tuple[str, str] | None,
) -> list[Any]:
    frame = getattr(business_data, frame_name, None)
    if frame is None or getattr(frame, "empty", True):
        return []
    for field in candidate_fields:
        if not field:
            continue
        try:
            if field in frame.columns:
                values = [
                    _json_safe(value)
                    for value in frame[field].tolist()
                    if not _is_missing(value)
                ]
                if values:
                    return _sorted_json_values(values)
        except Exception:
            continue
    return []


def _values_not_in(required: Iterable[Any], available: Iterable[Any]) -> list[Any]:
    available_keys = {str(_json_safe(value)) for value in available}
    return [
        _json_safe(value)
        for value in required
        if str(_json_safe(value)) not in available_keys
    ]


def _values_overlap(required: Iterable[Any], available: Iterable[Any]) -> list[Any]:
    available_keys = {str(_json_safe(value)): _json_safe(value) for value in available}
    return [
        available_keys[str(_json_safe(value))]
        for value in required
        if str(_json_safe(value)) in available_keys
    ]


def _semantic_coverage_status(
    required_values: list[Any],
    available_values: list[Any],
    missing: list[Any],
    overlap: list[Any],
) -> str:
    if not required_values:
        return "not_required"
    if not available_values:
        return "no_scheduling_data"
    if not missing:
        return "full_coverage"
    if overlap:
        return "partial_local_view"
    return "coverage_gap"


def _semantic_dimension_policy(
    key: str,
    default_policy: str,
    dimension_policies: Mapping[str, str] | None,
) -> str:
    if not dimension_policies:
        return str(default_policy or "local_subset_expected")
    return str(
        dimension_policies.get(key)
        or dimension_policies.get(key.removesuffix("_ids"))
        or default_policy
        or "local_subset_expected"
    )


def _semantic_check_status(
    coverage_status: str,
    strict: bool,
    dimension_policy: str = "local_subset_expected",
) -> str:
    if coverage_status in {"not_required", "full_coverage"}:
        return "ok"
    policy = str(dimension_policy or "").lower()
    if policy in {
        "full_required",
        "full_coverage_required",
        "strict_full_coverage",
        "must_cover",
    }:
        return "error"
    if strict:
        return "error"
    return "warning"


def _semantic_coverage_message(label: str, coverage_status: str) -> str:
    if coverage_status == "not_required":
        return f"{label} is not required by the current release view"
    if coverage_status == "full_coverage":
        return ""
    if coverage_status == "partial_local_view":
        return (
            f"{label} values from release view are partially covered by "
            "scheduling data; this may be a valid local scheduling subset"
        )
    if coverage_status == "no_scheduling_data":
        return f"scheduling data has no available {label} values for semantic audit"
    return f"{label} values from release view do not overlap scheduling data"


def _semantic_business_interpretation(
    label: str,
    coverage_status: str,
    coverage_policy: str,
) -> str:
    if coverage_status == "not_required":
        return f"当前释放包没有要求 {label} 维度；无需补充排程数据视图。"
    if coverage_status == "full_coverage":
        return f"排程数据视图完整覆盖当前释放包的 {label} 维度，可以作为下一步局部排程输入。"
    if coverage_status == "partial_local_view":
        policy = str(coverage_policy or "").lower()
        if policy in {
            "full_required",
            "full_coverage_required",
            "strict_full_coverage",
            "must_cover",
        }:
            return (
                f"排程数据视图只覆盖部分 {label}，但当前场景声明该维度必须全覆盖；"
                "这通常表示 scheduling 数据视图尚未补齐，或 release_policy 过宽。"
            )
        return (
            f"排程数据视图只覆盖部分 {label}。如果 release_policy 的业务含义是"
            "短周期、局部产线、局部工作中心或分批释放，则这是合理的局部排程视图；"
            "如果业务要求全量释放任务一次性进入排程，则需要补齐该维度。"
        )
    if coverage_status == "no_scheduling_data":
        return (
            f"排程数据中没有可用于审计的 {label} 值。此时无法证明 MPS 释放包"
            "已经绑定到具体作业计划数据视图。"
        )
    return (
        f"释放包要求的 {label} 与当前排程数据完全无重叠，通常表示编码映射、"
        "时间粒度、场景绑定或数据视图选择存在偏差。"
    )


def _semantic_recommended_action(
    label: str,
    coverage_status: str,
    coverage_policy: str,
) -> str:
    if coverage_status in {"not_required", "full_coverage"}:
        return "保持当前绑定；如进入能力演示，可在说明中标注该维度已覆盖。"
    if coverage_status == "partial_local_view":
        policy = str(coverage_policy or "").lower()
        if policy in {
            "full_required",
            "full_coverage_required",
            "strict_full_coverage",
            "must_cover",
        }:
            return (
                f"补齐 scheduling 数据视图中的 {label}，或收窄 release_policy；"
                "当前维度已被场景规则声明为必须全覆盖。"
            )
        return (
            "先做业务判断：若当前排程只负责已释放的局部任务，则保留 warning 并"
            "在演示/报告中说明局部视图边界；若要求全量覆盖，则补齐 scheduling "
            f"数据视图中的 {label} 或收窄 release_policy。"
        )
    if coverage_status == "no_scheduling_data":
        return (
            f"补充 scheduling 数据视图的 {label} 字段，或确认该场景暂不进入"
            "作业排程求解。"
        )
    return (
        f"优先检查 {label} 编码映射、业务场景绑定和 MPS/scheduling 时间粒度；"
        "确认无误后再补齐 scheduling 数据视图。"
    )


def _feedback_biases(feedback: Any) -> list[Any]:
    if feedback is None:
        return []
    if hasattr(feedback, "biases"):
        return list(getattr(feedback, "biases") or [])
    if isinstance(feedback, Mapping):
        biases = feedback.get("biases")
        if biases is None:
            biases = feedback.get("plan_biases")
        return list(biases or [])
    return []


def _bias_type_value(value: Any) -> str:
    if hasattr(value, "value"):
        return str(value.value)
    return str(value)


def _feedback_id(feedback: Any) -> str:
    if hasattr(feedback, "id"):
        return str(getattr(feedback, "id"))
    if isinstance(feedback, Mapping):
        return str(
            feedback.get("id")
            or feedback.get("feedback_id")
            or "scheduling.changeover_report"
        )
    return "scheduling.changeover_report"


def _aggregate_schedule_feedback_metrics(biases: Iterable[Any]) -> dict[str, Any]:
    weighted_changeover_cost = 0.0
    sequence_objective_units = 0.0
    circular_objective_units = 0.0
    audit_gap = 0.0
    bias_count = 0
    for bias in biases:
        bias_count += 1
        metrics = dict(_record_value(bias, "metrics", {}) or {})
        weighted_changeover_cost += _first_numeric(
            metrics,
            "weighted_changeover_cost",
            "estimated_weighted_changeover_cost",
            "gock_weighted_changeover_cost",
        )
        sequence_objective_units += _first_numeric(
            metrics,
            "sequence_objective_units",
            "sequence_units",
        )
        circular_objective_units += _first_numeric(
            metrics,
            "circular_objective_units",
            "circular_units",
        )
        audit_gap += abs(_first_numeric(metrics, "audit_weighted_delta", "weighted_delta"))
    return {
        "schedule_feedback_bias_count": bias_count,
        "weighted_changeover_cost": weighted_changeover_cost,
        "sequence_objective_units": sequence_objective_units,
        "circular_objective_units": circular_objective_units,
        "audit_gap": audit_gap,
    }


def _first_numeric(mapping: Mapping[str, Any], *keys: str) -> float:
    for key in keys:
        if key in mapping:
            value = _as_float(mapping.get(key), 0.0)
            if value != 0:
                return value
    return 0.0


def _view_required_objects(
    view: SchedulingInputView | Mapping[str, Any] | None,
) -> dict[str, list[Any]]:
    if view is None:
        return {}
    if isinstance(view, Mapping):
        return dict(view.get("required_objects", {}) or {})
    return dict(getattr(view, "required_objects", {}) or {})


def _view_task_count(view: SchedulingInputView | Mapping[str, Any] | None) -> int:
    if view is None:
        return 0
    if isinstance(view, Mapping):
        return int(view.get("task_count") or len(view.get("tasks", []) or []))
    return int(len(getattr(view, "tasks", ()) or ()))


def _scene_id_from_context(ctx: Any, config: Mapping[str, Any]) -> str:
    metadata = dict(config.get("metadata", {}) or {})
    if metadata.get("scene_id"):
        return str(metadata["scene_id"])
    for container_name in ("inputs", "metadata"):
        container = getattr(ctx, container_name, {})
        planning_system = container.get("planning_system") if isinstance(container, dict) else None
        if isinstance(planning_system, Mapping):
            nested = dict(planning_system.get("metadata", {}) or {})
            if nested.get("scene_id"):
                return str(nested["scene_id"])
    return str(config.get("scene_id") or "unknown_scene")


def _planning_result_from_context(ctx: Any) -> tuple[str, Any]:
    derived = getattr(ctx, "derived", {})
    for key in (
        "planning_result:workshop",
        "planning_result",
        "production_planning_result",
    ):
        value = derived.get(key)
        if value is not None:
            return key, value
    return "planning_result", None


def _process_lookup(business_data: Any) -> dict[Any, dict[str, Any]]:
    process = getattr(business_data, "process", None)
    if process is None or getattr(process, "empty", True):
        return {}

    process_field = getattr(business_data, "process_field", ("process", "id"))
    lookup: dict[Any, dict[str, Any]] = {}
    for _, row in process.iterrows():
        process_id = _row_value(row, process_field)
        lookup[_hashable_key(process_id)] = {
            "process_id": process_id,
            "product_id": _row_value(row, ("product", "id")),
            "product_name": _first_existing_row_value(
                row,
                (("product", "name"), ("product", "code"), ("product", "label")),
            ),
            "workcenter_id": _row_value(row, ("workcenter", "id")),
            "workcenter_name": _first_existing_row_value(
                row,
                (("workcenter", "name"), ("workcenter", "code"), ("workcenter", "label")),
            ),
            "operation_number": _row_value(row, ("process_adaptor", "operation_number")),
        }
    return lookup


def _normalize_release_policy(policy: Mapping[str, Any] | None) -> dict[str, Any]:
    raw = dict(policy or {})
    normalized: dict[str, Any] = {}
    for key in ("product_ids", "process_ids", "workcenter_ids", "time_units"):
        values = raw.get(key)
        if values is None:
            continue
        if isinstance(values, (str, bytes)) or not isinstance(values, Iterable):
            values = [values]
        cleaned = [_json_safe(value) for value in values]
        if cleaned:
            normalized[key] = _sorted_json_values(cleaned)
    for key in ("min_quantity", "max_quantity"):
        if key in raw and raw[key] is not None:
            normalized[key] = _as_float(raw[key], 0.0)
    if raw.get("max_tasks") is not None:
        normalized["max_tasks"] = int(raw["max_tasks"])
    for key in ("reason", "release_strategy", "source_feedback_id"):
        if raw.get(key):
            normalized[key] = str(raw[key])
    if raw.get("feedback_metrics") is not None:
        normalized["feedback_metrics"] = _json_safe(raw["feedback_metrics"])
    return normalized


def _task_matches_release_policy(
    task: ReleasedTask,
    policy: Mapping[str, Any],
) -> bool:
    if not policy:
        return True
    checks = {
        "product_ids": task.product_id,
        "process_ids": task.process_id,
        "workcenter_ids": task.workcenter_id,
        "time_units": task.time_unit,
    }
    for key, value in checks.items():
        allowed = policy.get(key)
        if allowed and not _value_in_policy(value, allowed):
            return False
    if "min_quantity" in policy and task.quantity < float(policy["min_quantity"]):
        return False
    if "max_quantity" in policy and task.quantity > float(policy["max_quantity"]):
        return False
    return True


def _value_in_policy(value: Any, allowed: Iterable[Any]) -> bool:
    target = str(_json_safe(value))
    return target in {str(_json_safe(item)) for item in allowed}


def _project_relative_path_exists(path: str) -> bool:
    if not path:
        return False
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    return candidate.exists()


def _record_value(record: Any, name: str, default: Any = None) -> Any:
    if hasattr(record, name):
        return getattr(record, name)
    if isinstance(record, Mapping):
        return record.get(name, default)
    return default


def _row_value(row: Any, key: tuple[str, str], default: Any = None) -> Any:
    try:
        value = row[key]
    except Exception:
        return default
    return None if _is_missing(value) else _json_safe(value)


def _first_existing_row_value(row: Any, keys: Iterable[tuple[str, str]]) -> Any:
    for key in keys:
        value = _row_value(row, key, None)
        if value is not None:
            return value
    return None


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _release_task_id(
    scene_id: str,
    index: int,
    process_id: Any,
    workcenter_id: Any,
    time_unit: Any,
) -> str:
    return (
        f"{scene_id}.release.{index + 1:04d}"
        f".p{_safe_id(process_id)}"
        f".w{_safe_id(workcenter_id)}"
        f".t{_safe_id(time_unit)}"
    )


def _safe_id(value: Any) -> str:
    return str(_json_safe(value)).replace(" ", "_").replace("/", "_")


def _hashable_key(value: Any) -> Any:
    value = _json_safe(value)
    try:
        hash(value)
        return value
    except TypeError:
        return str(value)


def _sorted_json_values(values: Iterable[Any]) -> list[Any]:
    normalized = [_json_safe(value) for value in values]
    unique = {str(value): value for value in normalized}
    return sorted(unique.values(), key=_natural_json_sort_key)


def _natural_json_sort_key(value: Any) -> tuple[int, float, str]:
    if isinstance(value, bool):
        return (2, 0.0, str(value))
    if isinstance(value, (int, float)):
        return (0, float(value), str(value))
    return (1, 0.0, str(value))


def _is_missing(value: Any) -> bool:
    try:
        return bool(value != value)
    except Exception:
        return value is None


def _json_safe(value: Any) -> Any:
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            pass
    if isinstance(value, dict):
        return {str(_json_safe(key)): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    return value
