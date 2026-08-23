# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Workshop planning adapter for GOCK DecisionLayer.

This module is the DecisioCore-facing wrapper of ``GOCK.WorkshopEngine``.
It keeps production-planning calls compatible with the protected kernel while
making the adapter contract understandable to standard actions, recipes, and AI
agents.

Design boundary:
    - Data loading and schema mapping happen before this adapter in
      ``DecisioCore.data_layer``.
    - Constraint/objective orchestration happens above this adapter in
      capability modules.
    - This adapter translates named planning capabilities to GOCK methods,
      normalizes solver config, and preserves PlanningResult-compatible output.
"""

from pathlib import Path
from typing import Any, Optional
import pandas as pd
import numpy as np
try:
    from data_layer.sqlite_loader import BusinessDataWrapper, save_planning_result
    from .base_adapter import CapabilityAwareAdapterMixin
    from .capabilities import (
        ObjectiveTerm,
        WORKSHOP_CAPABILITIES,
        WORKSHOP_OBJECTIVE_TERMS,
    )
    from .kernel_bridge import GOCK
    from .form_views import unique_process_form_view
except ImportError:  # pragma: no cover - supports direct script execution
    from data_layer.sqlite_loader import BusinessDataWrapper, save_planning_result
    from engine_adapters.base_adapter import CapabilityAwareAdapterMixin
    from engine_adapters.capabilities import (
        ObjectiveTerm,
        WORKSHOP_CAPABILITIES,
        WORKSHOP_OBJECTIVE_TERMS,
    )
    from engine_adapters.kernel_bridge import GOCK
    from engine_adapters.form_views import unique_process_form_view


class WorkshopEngine(CapabilityAwareAdapterMixin, GOCK.WorkshopEngine):
    """DecisioCore facade over GOCK's workshop production-planning, scheduling
       or capacity planning engine.

    Public methods intentionally mirror recipe-level planning capabilities:
    demand, capacity, inventory, kitting, objective construction, run, and
    result export. Heavy model construction remains delegated to GOCK.
    """

    CAPABILITIES = WORKSHOP_CAPABILITIES
    OBJECTIVE_TERMS = WORKSHOP_OBJECTIVE_TERMS
    ENGINE_NAME = "WorkshopEngine"

    def __init__(
            self,
            business_data: BusinessDataWrapper
    ) -> None:
        """Create a planning adapter around standardized APS business data."""

        super().__init__(business_data)
        self._init_adapter_state()

    def setup(self) -> None:
        """安装引擎[必选]，将业务数据映射为 GOCK 模型。

        DecisionLayer 原始流程：
            1. 逐工作中心构建局部独立子问题。
            2. 创建场景，组装全局日历、工作中心与全局模型。
            3. 创建业务对象并安装业务约束上下文。

        Workshop 场景下，局部工作中心模型不启用变量积分；场景层
        模型启用变量积分，且场景层不需要输入整批数 weights。
        """

        super().setup()

    def _create_form(
            self,
            *,
            codes,
            uppers,
            nrows,
            ncols,
            vartype,
            integral: bool=False,
            weights=None,
    ):
        """Build a GOCK Form from a process-unique property view."""

        with unique_process_form_view(self):
            return super()._create_form(
                codes=codes,
                uppers=uppers,
                nrows=nrows,
                ncols=ncols,
                vartype=vartype,
                integral=integral,
                weights=weights,
            )

    @property
    def property_fields(self):
        """Return key product/process property fields used for GOCK embedding."""

        return self.business_data.property_fields

    def dynamic_objective_terms(self) -> tuple[ObjectiveTerm, ...]:
        """Expose runtime atomic materials created by GOCK.

        Dynamic materials are keyed by GOCK material names such as
        ``job_bias.by_product.<id>`` and ``waittime.by_workcenter.<code>``.
        Business-facing names remain aliases so objective_system /
        marginal_control can own the semantics.
        """

        materials = getattr(self, "objectives", {}) or {}
        specs = {
            "job_bias.by_product.": (
                ("demand_balance.by_product.",),
                "demand_hard",
                "Product-level signed job-bias material.",
            ),
            "job_bias.by_property.": (
                ("demand_balance.by_property.",),
                "demand_hard",
                "Product-property-level signed job-bias material.",
            ),
            "waittime.by_workcenter.": (
                ("capacity_wait_time.by_workcenter.",),
                "capacity_soft",
                "Workcenter-level capacity wait-time material.",
            ),
            "workload.by_workcenter.": (
                ("capacity_workload.by_workcenter.",),
                "capacity_hard",
                "Workcenter-level planned processing workload material.",
            ),
            "idletime.by_workcenter.": (
                ("capacity_idle_time.by_workcenter.",),
                "capacity_hard",
                "Workcenter-level remaining capacity material.",
            ),
            "shared_resource_load.by_resource.": (
                ("shared_resource_workload.by_resource.",),
                "shared_resource_hard",
                "Resource-level load imposed on a shared resource.",
            ),
            "shared_resource_idletime.by_resource.": (
                ("shared_resource_idle_time.by_resource.",),
                "shared_resource_hard",
                "Resource-level remaining capacity for a shared resource.",
            ),
        }
        terms: list[ObjectiveTerm] = []
        for material in sorted(str(name) for name in materials):
            for prefix, (
                    alias_prefixes,
                    source_capability,
                    description,
            ) in specs.items():
                if not material.startswith(prefix):
                    continue
                code = material[len(prefix):]
                terms.append(
                    ObjectiveTerm(
                        name=material,
                        material=material,
                        source_capability=source_capability,
                        description=description,
                        aliases=self._dynamic_objective_aliases(
                            material,
                            alias_prefixes,
                            code,
                        ),
                    )
                )
                break
        return tuple(terms)

    def _dynamic_objective_aliases(
            self,
            material: str,
            alias_prefixes: tuple[str, ...],
            code: str,
    ) -> tuple[str, ...]:
        aliases = {f"{prefix}{code}" for prefix in alias_prefixes}

        if material.startswith("job_bias.by_property."):
            parts = code.split(".", 1)
            if len(parts) == 2:
                field_key, value_key = parts
                data = getattr(self, "_business_data", None)
                mappings = dict(
                    getattr(data, "property_mappings", {}) or {}
                )
                for business_name, field in mappings.items():
                    if self._objective_field_key(field) == field_key:
                        business_key = (
                            f"{self._objective_key_part(business_name)}."
                            f"{value_key}"
                        )
                        aliases.add(f"job_bias.by_property.{business_key}")
                        for prefix in alias_prefixes:
                            aliases.add(f"{prefix}{business_key}")

        return tuple(sorted(aliases))

    @staticmethod
    def _objective_key_part(value) -> str:
        text = str(value).strip()
        if not text:
            return "_"
        return "".join(
            char if (char.isalnum() or char in {"_", "-"}) else "_"
            for char in text
        )

    @classmethod
    def _objective_field_key(cls, field) -> str:
        if isinstance(field, tuple) and field:
            return cls._objective_key_part(field[0])
        return cls._objective_key_part(field)

    def shared_resource_bindings(self) -> list[dict[str, object]]:
        """Return shared-resource bindings from standardized business data.

        ``shared_resource.binding`` is the resource workcenter whose capacity
        is consumed; ``shared_resource.to`` is the target workcenter whose load
        contributes to that shared resource. The resource itself does not need
        process routes, but it must have capacity rows when the hard constraint
        is enabled.
        """

        data = getattr(self.business_data, "shared_resource", pd.DataFrame())
        if data is None or data.empty:
            return []

        binding_col = ("shared_resource", "binding")
        target_col = ("shared_resource", "to")
        if binding_col not in data or target_col not in data:
            raise ValueError(
                "shared_resource requires binding and to columns"
            )

        grouped: dict[int, set[int]] = {}
        for _, row in data.iterrows():
            binding = row[binding_col]
            target = row[target_col]
            if pd.isna(binding) or pd.isna(target):
                continue
            grouped.setdefault(int(binding), set()).add(int(target))

        return [
            {"resource": resource, "targets": sorted(targets)}
            for resource, targets in sorted(grouped.items())
        ]

    def _record_shared_resource_license(self) -> None:
        """Record the shared-resource capability when GOCK license state exists."""

        if not hasattr(self, "_license_capabilities"):
            return

        self.record_license_capability("shared_resource")
        self.record_license_capability(
            "shared_resource_hard",
            custom_constraint=True,
        )
        self.require_current_execution_license()

    def _record_window_quantity_bounds_license(self) -> None:
        """Record time-window quantity-bound capability for GOCK policy."""

        if not hasattr(self, "_license_capabilities"):
            return

        self.record_license_capability(
            "window_quantity_bounds_hard",
            custom_constraint=True,
        )
        self.require_current_execution_license()

    def create_window_quantity_bounds_hard(
            self,
            rules: Any,
            *,
            strict: bool=True,
    ) -> dict[str, object]:
        """Build product/category quantity bounds in workcenter time windows.

        Business meaning:
            在指定工作中心与指定时间窗口内，某类或某几类制品对应的
            加工数量总和需要满足上限或下限。

        This is a planning-side rule constraint. GOCK already exposes the
        workcenter ``time x process`` expression through the Form ring; the
        adapter resolves business selectors and adds the corresponding linear
        constraints without changing GOCK's protected model construction.
        """

        normalized = self._normalize_window_quantity_bound_rules(rules)
        bridge: dict[str, object] = {
            "enabled": bool(normalized),
            "rule_count": len(normalized),
            "status": "not_configured" if not normalized else "applied",
            "rules": [],
        }
        if not normalized:
            self._window_quantity_bounds_bridge = bridge
            return bridge

        self._record_window_quantity_bounds_license()

        total_constraints = 0
        for index, rule in enumerate(normalized):
            name = str(rule.get("name") or f"rule_{index + 1}")
            workcenter_id = self._required_int(
                rule,
                ("workcenter", "workcenter_id"),
                f"window_quantity_bounds[{name}]",
            )
            workcenter = self.get_workcenter(workcenter_id)
            if workcenter is None:
                if strict:
                    raise ValueError(
                        f"window quantity bound {name!r} references unknown "
                        f"workcenter {workcenter_id}"
                    )
                continue

            lower = self._optional_float(rule.get("lower"))
            upper = self._optional_float(rule.get("upper"))
            if lower is None and upper is None:
                if strict:
                    raise ValueError(
                        f"window quantity bound {name!r} requires lower or upper"
                    )
                continue
            if lower is not None and upper is not None and lower > upper:
                raise ValueError(
                    f"window quantity bound {name!r} has lower > upper"
                )

            time_indices, time_units = self._resolve_window_bound_time_units(
                rule, workcenter, strict=strict, name=name
            )
            column_indices, processes = self._resolve_window_bound_columns(
                rule, workcenter, strict=strict, name=name
            )
            if not time_indices or not column_indices:
                bridge["rules"].append({
                    "name": name,
                    "workcenter": workcenter_id,
                    "time_units": time_units,
                    "selected_processes": processes,
                    "status": "empty_selection",
                    "constraint_count": 0,
                })
                continue

            expr = workcenter.form.ring.get_expr()
            total = None
            for row_index in time_indices:
                for column_index in column_indices:
                    item = expr[row_index, column_index]
                    total = item if total is None else total + item
            if total is None:
                total = 0.0

            constraint_count = 0
            if lower is not None:
                self.solver.add_linear_constraint(total >= lower)
                constraint_count += 1
            if upper is not None:
                self.solver.add_linear_constraint(total <= upper)
                constraint_count += 1
            total_constraints += constraint_count

            bridge["rules"].append({
                "name": name,
                "workcenter": workcenter_id,
                "time_units": time_units,
                "selected_processes": processes,
                "selected_columns": column_indices,
                "lower": lower,
                "upper": upper,
                "matched_cell_count": len(time_indices) * len(column_indices),
                "constraint_count": constraint_count,
                "status": "applied",
            })

        bridge["constraint_count"] = total_constraints
        self._window_quantity_bounds_bridge = bridge
        return bridge

    @staticmethod
    def _normalize_window_quantity_bound_rules(rules: Any) -> list[dict]:
        """Normalize recipe-style quantity-bound configuration."""

        if rules is None:
            return []
        if isinstance(rules, dict):
            if "rules" in rules:
                value = rules.get("rules") or []
            else:
                value = [rules]
        else:
            value = rules
        return [dict(item) for item in list(value or [])]

    def _resolve_window_bound_time_units(
            self,
            rule: dict,
            workcenter,
            *,
            strict: bool,
            name: str,
    ) -> tuple[list[int], list[int]]:
        calendar_units = list(getattr(workcenter.calendar, "units", []) or [])
        index_by_time_unit = {
            int(unit.identity): index
            for index, unit in enumerate(calendar_units)
        }
        selected = self._time_unit_ids_from_rule(rule, index_by_time_unit)
        missing = [item for item in selected if item not in index_by_time_unit]
        if missing and strict:
            raise ValueError(
                f"window quantity bound {name!r} references time units not "
                f"available for workcenter {workcenter.code}: {missing}"
            )

        valid = [item for item in selected if item in index_by_time_unit]
        return [index_by_time_unit[item] for item in valid], valid

    def _time_unit_ids_from_rule(
            self,
            rule: dict,
            index_by_time_unit: dict[int, int],
    ) -> list[int]:
        if "time_units" in rule:
            return [int(item) for item in self._as_list(rule.get("time_units"))]

        window = (
            rule.get("time_window")
            or rule.get("time_unit_window")
            or rule.get("window")
            or rule.get("time_unit_range")
        )
        if window is None:
            return sorted(index_by_time_unit)
        if isinstance(window, dict):
            start = int(window.get("start", window.get("from")))
            end = int(window.get("end", window.get("to")))
        else:
            values = self._as_list(window)
            if len(values) != 2:
                raise ValueError(
                    "time window must be [start, end] or a dict with start/end"
                )
            start, end = int(values[0]), int(values[1])
        if start > end:
            start, end = end, start
        return [
            item for item in sorted(index_by_time_unit)
            if start <= item <= end
        ]

    def _resolve_window_bound_columns(
            self,
            rule: dict,
            workcenter,
            *,
            strict: bool,
            name: str,
    ) -> tuple[list[int], list[int]]:
        codes = [int(item) for item in list(workcenter.form.codes)]
        process = getattr(self.business_data, "process", pd.DataFrame())
        process_field = self.business_data.process_field
        product_field = self.business_data.product_field
        workcenter_field = ("workcenter", "id")
        if process is None or process.empty or process_field not in process:
            if strict:
                raise ValueError("business process table is required")
            return [], []

        data = process[process[process_field].isin(codes)]
        if workcenter_field in data:
            data = data[data[workcenter_field] == workcenter.code]

        selector = dict(rule.get("selector") or {})
        matched = set(int(item) for item in data[process_field].dropna())

        process_ids = self._selector_values(rule, selector, "process_ids")
        if process_ids:
            matched &= {int(item) for item in process_ids}

        product_ids = self._selector_values(rule, selector, "product_ids")
        if product_ids:
            if product_field not in data:
                raise ValueError("product selector requires process.product field")
            selected = data[data[product_field].isin(
                [int(item) for item in product_ids]
            )]
            matched &= set(int(item) for item in selected[process_field])

        property_filters = self._selector_property_filters(selector)
        for property_name, values in property_filters:
            field = self._resolve_window_bound_property_field(property_name)
            if field not in data:
                raise ValueError(
                    f"property field {field!r} is not present in process data"
                )
            selected = data[
                data[field].apply(
                    lambda value: self._matches_any(value, values)
                )
            ]
            matched &= set(int(item) for item in selected[process_field])

        column_indices = [
            index for index, code in enumerate(codes)
            if code in matched
        ]
        selected_processes = [codes[index] for index in column_indices]
        if not selected_processes and strict:
            raise ValueError(
                f"window quantity bound {name!r} selector matched no process"
            )
        return column_indices, selected_processes

    @staticmethod
    def _selector_values(rule: dict, selector: dict, key: str) -> list:
        return WorkshopEngine._as_list(selector.get(key, rule.get(key)))

    @staticmethod
    def _selector_property_filters(selector: dict) -> list[tuple[Any, list]]:
        filters: list[tuple[Any, list]] = []
        if "property" in selector:
            values = selector.get("values", selector.get("value"))
            filters.append((selector["property"], WorkshopEngine._as_list(values)))
        for property_name, values in dict(selector.get("properties") or {}).items():
            filters.append((property_name, WorkshopEngine._as_list(values)))
        return filters

    def _resolve_window_bound_property_field(self, property_name: Any):
        if isinstance(property_name, (list, tuple)) and len(property_name) == 2:
            return tuple(property_name)

        text = str(property_name).strip()
        mappings = dict(getattr(self.business_data, "property_mappings", {}) or {})
        for name, field in mappings.items():
            if str(name).casefold() == text.casefold():
                return field

        for field in getattr(self.business_data, "property_fields", []) or []:
            if isinstance(field, tuple) and str(field[0]) == text:
                return field
            if str(field) == text:
                return field

        available = ", ".join(map(str, mappings)) or "<none>"
        raise KeyError(
            f"unknown product property {text!r}; define it in "
            f"data_acquisition.property_mappings. Available: {available}"
        )

    @staticmethod
    def _matches_any(value: Any, candidates: list) -> bool:
        if pd.isna(value):
            return False
        for candidate in candidates:
            if pd.isna(candidate):
                continue
            try:
                if float(value) == float(candidate):
                    return True
            except (TypeError, ValueError):
                pass
            if str(value).casefold() == str(candidate).casefold():
                return True
        return False

    @staticmethod
    def _as_list(value: Any) -> list:
        if value is None:
            return []
        if isinstance(value, (list, tuple, set)):
            return list(value)
        return [value]

    @staticmethod
    def _optional_float(value: Any) -> float | None:
        if value is None or value == "":
            return None
        return float(value)

    @staticmethod
    def _required_int(rule: dict, keys: tuple[str, ...], scope: str) -> int:
        for key in keys:
            if key in rule and rule[key] is not None:
                return int(rule[key])
        raise ValueError(f"{scope} requires one of {keys}")

    def create_capacity_hard(self) -> None:
        """逐工作中心构建产能硬约束。

        Adapter contract: recipe/capability callers request one logical
        ``capacity_hard`` capability; this method expands it over every GOCK
        workcenter in the scene.

        DecisionLayer 语义：每个时段内，总加工时间不能超过该工作中心
        局部产能日历中的可用时间，即 ``idletime >= 0``。
        """

        workcenters = self.get_workcenters()
        for workcenter in workcenters:
            super().create_capacity_hard(workcenter)

    def create_capacity_soft(
            self,
            *,
            name: str='waittime'
    ) -> None:
        """逐工作中心构建产能软约束。

        Attributes:
            :name: 自定义目标因子名称。

        DecisionLayer 语义：在产能硬约束基础上引入 waittime 目标项，
        用 setup_time/changeover 描述切换等待时间；当同时加工或无可用
        产能时，相关等待变量直接置零。该目标项通常由
        ``create_objective`` 统一加权。
        """

        workcenters = self.get_workcenters()
        for workcenter in workcenters:
            super().create_capacity_soft(
                name=name, workcenter=workcenter
            )

    def create_shared_resource_hard(
            self,
            *,
            strict: bool=True,
    ) -> dict[str, object]:
        """Build cross-workcenter shared-resource capacity constraints.

        A shared resource is modeled by the standardized data interface as a
        special workcenter with its own capacity calendar. Each bound target
        workcenter contributes its per-period processing load to that resource:

        ``sum(load(target_workcenter_i, t)) <= available(shared_resource, t)``

        The method stays in the adapter layer because GOCK currently exposes
        the target workcenter forms and solver, but not a named shared-resource
        DecisionLayer method.
        """

        bindings = self.shared_resource_bindings()
        bridge: dict[str, object] = {
            "enabled": bool(bindings),
            "binding_count": len(bindings),
            "resources": [],
            "status": "not_configured" if not bindings else "applied",
        }
        if not bindings:
            self._shared_resource_bridge = bridge
            return bridge

        self._record_shared_resource_license()

        global_calendar = self.global_calendar()
        target_index = {
            int(workcenter.code): workcenter
            for workcenter in self.get_workcenters()
        }
        capacity = getattr(self.business_data, "capacity", pd.DataFrame())
        capacity_field = ("workcenter", "id")

        total_constraints = 0
        for binding in bindings:
            resource_id = int(binding["resource"])
            targets = [int(item) for item in binding["targets"]]
            capacity_configured = (
                capacity is not None
                and not capacity.empty
                and capacity_field in capacity
                and resource_id in set(capacity[capacity_field].dropna())
            )
            if strict and not capacity_configured:
                raise ValueError(
                    "shared_resource binding workcenter "
                    f"{resource_id} has no capacity rows"
                )

            calendar = self.capacity_calendar(resource_id, global_calendar)
            availables = calendar.availables()
            loads: list[object | None] = [None for _ in range(len(availables))]
            missing_targets: list[int] = []
            active_targets: list[int] = []
            for target_id in targets:
                workcenter = target_index.get(target_id)
                if workcenter is None:
                    missing_targets.append(target_id)
                    continue

                active_targets.append(target_id)
                expr = workcenter.form.ring.get_expr()
                processing_times = np.asarray(
                    workcenter.data.processing_times,
                    dtype=float,
                )
                for row_index in range(len(availables)):
                    term = expr[row_index, :] @ processing_times
                    loads[row_index] = (
                        term if loads[row_index] is None
                        else loads[row_index] + term
                    )

            if strict and missing_targets:
                raise ValueError(
                    "shared_resource target workcenters are not part of the "
                    f"current workshop scene: {missing_targets}"
                )

            load_materials = []
            idle_materials = []
            for row_index, load in enumerate(loads):
                if load is None:
                    load = 0.0
                idle = float(availables[row_index]) - load
                self.solver.add_linear_constraint(idle >= 0)
                load_materials.append(load)
                idle_materials.append(idle)
                total_constraints += 1

            load_name = f"shared_resource_load.by_resource.{resource_id}"
            idle_name = f"shared_resource_idletime.by_resource.{resource_id}"
            self._add_objective_material(
                "shared_resource_load",
                sum(load_materials),
            )
            self._add_objective_material(load_name, sum(load_materials))
            self._add_objective_material(
                "shared_resource_idletime",
                sum(idle_materials),
            )
            self._add_objective_material(idle_name, sum(idle_materials))
            bridge["resources"].append({
                "resource": resource_id,
                "targets": targets,
                "active_targets": active_targets,
                "missing_targets": missing_targets,
                "capacity_configured": capacity_configured,
                "constraint_count": len(availables),
                "load_material": load_name,
                "idletime_material": idle_name,
            })

        bridge["constraint_count"] = total_constraints
        self._shared_resource_bridge = bridge
        return bridge

    def create_demand_hard(
            self,
            *,
            name: str='job_bias',
            mode: int=0,
            radius: int=-1,
            initial_values: Optional[np.ndarray]=None
    ) -> None:
        """构建需求硬约束，并把 job_bias 作为目标项材料。

        Attributes:
           :name: 自定义目标因子名称。
           :mode: 提供四种模式：
                0 需求总量可任意增减；
                1 需求总量不增；
                2 需求总量不减，即产能填充；
                3 需求总量刚好完成，不增加也不减少。
           :radius: FineTuneMode 窗口半径，-1 表示最大半径。
           :initial_values: 初始值 hints。

        DecisionLayer 语义：底层会创建 demand constraints，并将
        ``np.sum(self.business.job_bias)`` 注册到 ``self.objectives[name]``。
        """

        super().create_demand_hard(
            name=name, mode=mode, radius=radius,
            initial_values=initial_values
        )

    def create_inventory_hard(self) -> None:
        """库存周转上限约束。

        通过 GOCK 基类入口执行，确保 ``inventory_hard`` 能力被授权
        gate 记录并校验，而不是在 DecisioCore 适配层短路。
        """

        super().create_inventory_hard()

    def create_kitting_hard(self) -> None:
        """构建齐套约束。

        DecisionLayer 语义：``matA`` 描述指定工序所需物料数量，
        例如一辆汽车需要四个轮胎；``matB`` 描述按时段累计后的齐套数量。
        该调用经 GOCK 基类入口进入授权 gate。
        """

        super().create_kitting_hard()

    # def create_route_constraints(self):
    #     """ 构建工艺路径约束，适用于jobshop """
    #     self.business.create_route_constraints()

    def create_objective(self, kwargs) -> None:
        """构建目标函数。

        ``kwargs`` is the compiled objective-weight dictionary produced by
        DecisioCore objective-system or production capability configuration.

        DecisionLayer 语义：统一流程是计算 ``self.objectives`` 中各目标项
        的加权和，并调用 solver minimize。
        """

        resolved = self.resolve_objective_weights(kwargs)
        super().create_objective(resolved)

    def update_objective_weights(self, weights: dict[str, float]) -> None:
        """Rebuild the GOCK objective from DecisioCore-compiled weights."""

        self.create_objective(weights)

    def run(
            self,
            *,
            history=None, config: dict=None
    ):
        """运行求解器。

        DecisionLayer 语义：``history`` 可转换为 solution hints / basis，
        用于热启动；``config`` 是求解配置。适配层会先进行安全归一化，
        再交给 GOCK run。
        """

        solver_config = self.apply_solver_config(config)
        return super().run(history=history, config=solver_config)

    def result_frames(self) -> dict[str, pd.DataFrame]:
        """将 GOCK 计划结果转换为便于展示的 DataFrame 集合。

        DecisionLayer 语义：结果以场景 code / 工作中心 code 为键；
        工作中心结果的列顺序来自各自 form.codes。
        """

        scene = self.business.scene
        result = self.get_result()

        dfs = {}

        # Overall planning result for the scene.
        scene_data = result.get(scene.code)
        if scene_data is not None:
            dfs['workshop'] = pd.DataFrame(
                scene_data.astype(int), columns=scene.form.codes
            )

        # Planning result for each workcenter.
        for workcenter in scene.workcenters:
            code = workcenter.code
            data = result.get(code)
            if data is None:
                continue

            df = pd.DataFrame(
                data.astype(int),
                columns=workcenter.form.codes
            )
            dfs[f'workcenter {code}'] = df

        return dfs

    def show_result(self) -> dict[str, pd.DataFrame]:
        """Compatibility alias for older interface-style callers."""

        return self.result_frames()

    def store_result(
            self,
            file: str,
            filter_zero_values: bool=True
    ) -> None:
        """保存 PlanningResult 结果。

        DecisionLayer 语义：``restore_result`` 是运算层与应用层的纽带，
        将求解矩阵恢复为 ``(time_unit_id, job_id, number)`` 等应用层记录，
        从而保持运算与应用解耦。
        """

        recodes = super().restore_result(filter_zero_values)
        save_planning_result(file, recodes)

    def export_csv(self, folder: str) -> None:
        """
        Export raw result matrices for inspection without database writeback.
        """

        root = Path(folder)
        root.mkdir(parents=True, exist_ok=True)

        columns = {
            self.business.scene.code: list(self.business.scene.form.codes)
        }
        for workcenter in self.business.scene.workcenters:
            columns[workcenter.code] = list(workcenter.form.codes)

        result = self.get_result()
        for code, values in result.items():
            if values is None:
                continue

            indexes = [f'shift_{i + 1}' for i in range(values.shape[0])]
            df = pd.DataFrame(values, index=indexes, columns=columns.get(code))
            df.to_csv(root / f'workcenter_{code}.csv')
