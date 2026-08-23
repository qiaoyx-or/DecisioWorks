# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Result analysis migrated from the original Interface.Analysis module."""

import numpy as np
import pandas as pd

try:
    from engine_adapters.kernel_bridge import GOCK
    from data_layer.sqlite_loader import BusinessDataWrapper
except ImportError:  # pragma: no cover - supports direct script execution
    from engine_adapters.kernel_bridge import GOCK
    from data_layer.sqlite_loader import BusinessDataWrapper


class ResultAnanlysis:

    def __init__(
            self,
            result,             # 计划结果
            business_data: BusinessDataWrapper  # 基础业务数据
    ) -> None:
        self.result = result
        self.business_data = business_data

        self.calendar = self.global_calendar()
        self.products = self.get_product_ids()
        self.shape = (self.calendar.length, len(self.products))

        self.pid2index = {
            self.products[i]: i for i in range(self.shape[1])
        }

        self.time_units = [tu.identity for tu in self.calendar.units]

    def global_calendar(self) -> GOCK.ICalendar:
        """ 从数据中提取全局日历 """

        tablename = 'time_unit'
        def func(grouped) -> GOCK.TimeUnit:
            """ 将一条记录转换为类对象 """

            recode = grouped[1].iloc[0]  # 选一条代表记录就可
            return GOCK.TimeUnit(             # 构造时间单元对象
                int(recode[(tablename, 'id')]),
                int(recode[(tablename, 'offset')]),
                int(recode[(tablename, 'scale')]),
                int(recode[(tablename, 'status')]),
                float(0.)       # used field default value 0.
            )

        grouped = self.business_data.time_unit.groupby(
            (tablename, 'offset')
        )

        return GOCK.ICalendar([func(g) for g in grouped])

    def capacity_calendar(
            self,
            workcenter_id: int,
            global_calendar: GOCK.ICalendar
    ) -> GOCK.ICalendar:
        """ 基于全局日历，生成局部的产能日历
        """

        cap = self.business_data.capacity
        cal = global_calendar.copy()
        df = cap.loc[cap[('workcenter', 'id')] == workcenter_id]
        for _, row in df.iterrows():
            cal.set_used_by_id(  # 局部产能日历覆盖全局日历
                row[('time_unit', 'id')], row[('capacity', 'used')]
            )

        return cal

    def get_product_ids(self):
        product_ids = self.business_data.product[
            self.business_data.product_field
        ].to_list()

        return sorted(product_ids)

    def get_demand_quantity(self) -> np.ndarray:
        """ 获取需求数量: (时间单元, 产品, 数量) """

        quantity = np.zeros(self.shape, dtype=int)
        sorted_demand = self.business_data.demand.sort_values(
            by=('order_item', 'delivery_time'), inplace=False
        )
        grouped_by_time = sorted_demand.groupby(
            ('order_item', 'delivery_time'), as_index=False
        )

        for t, demand in grouped_by_time:
            grouped_by_prod = demand.groupby(
                self.business_data.product_field, as_index=False
            )
            statistic = grouped_by_prod[
                [self.business_data.number_field]
            ].sum()

            # 注: 统计数据要按 product.id 排序 —— 必要
            statistic.sort_values(
                by=self.business_data.product_field, inplace=True
            )

            r = self.calendar.get_index(t)
            for _, row in statistic.iterrows():
                pid = row[self.business_data.product_field]
                c = self.pid2index[pid]
                n = row[('order_item', 'number')]
                quantity[r,c] += n

        return quantity

    def get_output_quantity(self) -> np.ndarray:
        """ 统计计划产出量: (时间单元, 产品, 数量) """

        jobids = self.business_data.process[
            self.business_data.process_field
        ].values
        jobids = set(jobids)

        output_quantity = np.zeros(self.shape, dtype=int)
        for recode in self.result:
            if recode.process not in jobids:
                continue

            t = self.calendar.get_index(recode.time_unit)
            pid = self.business_data.process.loc[
                self.business_data.process[
                    self.business_data.process_field
                ] == recode.process
            ][('product', 'id')].values[0]
            p = self.pid2index[pid]
            output_quantity[t,p] += recode.number

        return output_quantity


class PlanningResultAnanlysis(ResultAnanlysis):
    """解释主生产计划中的需求节奏、产能负荷与目标材料。

    计划分析首先比较每个时段的累计需求与累计产出：

    ``时间：     T1      T2      T3``
    ``累计需求： 100     180     260``
    ``累计产出：  90     190     260``
    ``偏差：     -10     +10       0``
    ``           欠产    提前生产   最终满足``

    负偏差表示截至当前时段仍有需求未完成；正偏差表示为后续需求提前生产。
    GOCK ``job_bias`` 的目标材料正是全部时段、全部产品累计偏差的有符号
    总和，因此可以由恢复后的计划结果严格复核。

    产能分析则把可用产能拆为加工负荷、换型/等待占用与空闲产能：

    ``可用产能：██████████``
    ``计划负荷：████████``
    ``空闲产能：        ██``

    GOCK ``waittime`` 是求解模型内部的软产能目标材料，其语义不等同于
    展示层根据恢复结果计算的换型/等待负荷增量。分析层会展示其权威求解值，
    但不会把近似业务指标冒充为可严格重建的目标材料。
    """

    def __init__(
            self,
            result,
            business_data: BusinessDataWrapper
    ) -> None:
        super().__init__(result, business_data)

    def delivery_bias(self) -> pd.DataFrame:
        """统计累计需求满足偏差：累计产出减累计需求。"""

        output_quantity = self.get_output_quantity()
        output_quantity_acc = np.cumsum(output_quantity, axis=0)
        demand_quantity = self.get_demand_quantity()
        demand_quantity_acc = np.cumsum(demand_quantity, axis=0)
        bias = output_quantity_acc - demand_quantity_acc

        return pd.DataFrame(
            bias,
            index=self.time_units,
            columns=self.products
        )

    def demand_fulfilment_statistics(self) -> dict:
        """生成需求满足统计，并重建 ``job_bias`` 目标材料。

        ``objective_units`` 保留偏差符号：提前生产为正、欠产为负。这一口径
        与 GOCK ``job_bias`` 一致；绝对偏差、累计欠产等指标用于业务解释，
        不能替代目标材料。
        """

        demand = self.get_demand_quantity()
        output = self.get_output_quantity()
        cumulative_demand = np.cumsum(demand, axis=0)
        cumulative_output = np.cumsum(output, axis=0)
        bias = cumulative_output - cumulative_demand
        final_bias = bias[-1] if bias.size else np.array([], dtype=float)
        final_demand = (
            cumulative_demand[-1]
            if cumulative_demand.size else np.array([], dtype=float)
        )
        final_output = (
            cumulative_output[-1]
            if cumulative_output.size else np.array([], dtype=float)
        )
        total_demand = float(final_demand.sum())
        fulfilled = float(np.minimum(final_demand, final_output).sum())

        return {
            "time_unit_count": int(self.shape[0]),
            "product_count": int(self.shape[1]),
            "total_demand": total_demand,
            "total_output": float(final_output.sum()),
            "fulfilled_quantity": fulfilled,
            "fulfilment_rate": (
                fulfilled / total_demand if total_demand else 1.0
            ),
            "final_shortage_quantity": float(-final_bias[final_bias < 0].sum()),
            "final_surplus_quantity": float(final_bias[final_bias > 0].sum()),
            "final_exact_product_count": int(np.count_nonzero(final_bias == 0)),
            "period_product_shortage_cells": int(np.count_nonzero(bias < 0)),
            "period_product_surplus_cells": int(np.count_nonzero(bias > 0)),
            "cumulative_shortage_quantity": float(-bias[bias < 0].sum()),
            "cumulative_surplus_quantity": float(bias[bias > 0].sum()),
            "absolute_cumulative_bias": float(np.abs(bias).sum()),
            # Exact reconstruction of GOCK job_bias material.
            "objective_units": float(bias.sum()),
        }

    def material_requirements_planning(self):
        """基于生产计划推演物料需求计划（预留能力，尚未实现）。"""
        # 返回各时段的物料需求量: 变化的部分为配料表！—— 结果不唯一
        pass

    def workload(self, *, waittime: bool=False) -> pd.DataFrame:
        """统计各工作中心的工作负载。

        ``waittime=False`` 只统计加工时间；``waittime=True`` 时，每个有效
        加工批次按 ``max(加工时间, setup_time)`` 统计计划占用时间，用于
        从业务角度观察换型/等待对产能的影响。
        """

        jobset = list(set([recode.process for recode in self.result]))
        process = self.business_data.process[
            self.business_data.process[
                self.business_data.process_field
            ].isin(jobset)
        ]

        grouped = process.groupby(('workcenter', 'id'))
        workload = np.zeros(
            (self.calendar.length, len(grouped)), dtype=float
        )

        columns = [g[0] for g in grouped]
        wid2index = {columns[i]: i for i in range(len(columns))}
        for workcenter, jobs in grouped:
            calendar = self.capacity_calendar(workcenter, self.calendar)
            jobids = jobs[self.business_data.process_field].values
            jid2index = {jobids[i]: i for i in range(len(jobids))}
            pts = jobs[('process_adaptor', 'processing_time')].values
            rates = jobs[('process_adaptor', 'productivity')].values
            changeovers = jobs[
                ('process_adaptor', 'setup_time')
            ].values
            syncs = jobs[('process_adaptor', 'binding')].values
            mask = np.zeros(syncs.shape, dtype=int)
            bindings = {}

            for i in range(syncs.shape[0]):
                binding = syncs[i]

                if binding is None:
                    mask[i] = 1
                    continue

                if binding not in bindings:
                    bindings[binding] = i
                    mask[i] = 1

            c = wid2index[workcenter]
            for record in self.result:
                if record.process not in jid2index:
                    continue
                i = jid2index[record.process]
                r = calendar.get_index(record.time_unit)
                n = record.number * mask[i]

                process_time = n * pts[i] / rates[i]
                if waittime:
                    load_time = 0
                    if process_time != 0:
                        load_time = max(process_time, changeovers[i])
                    workload[r, c] += load_time
                else:
                    workload[r, c] += process_time

        return pd.DataFrame(
            workload, index=self.time_units, columns=columns
        )

    def idletime(self) -> pd.DataFrame:
        """统计各工作中心的空闲时间；负值表示计划负荷超过可用产能。"""

        workload = self.workload(waittime=True)
        idles = np.zeros(workload.shape)
        workcenters = workload.columns.to_list()
        for c in range(workload.shape[1]):
            workcenter = workcenters[c]
            calendar = self.capacity_calendar(workcenter, self.calendar)
            availables = calendar.availables()
            for r in range(workload.shape[0]):
                idles[r, c] = availables[r] - workload.iloc[r, c]

        return pd.DataFrame(
            idles,
            index=workload.index,
            columns=workload.columns
        )

    @staticmethod
    def _safe_ratio(numerator: float, denominator: float) -> float:
        """Return a stable ratio value for display-layer metrics."""

        return numerator / denominator if denominator else 0.0

    @staticmethod
    def _metric_item(
            name: str,
            label: str,
            value: float | int | str | None,
            *,
            scope: str,
            unit: str,
            description: str,
            dimensions: dict | None=None,
    ) -> dict:
        """Build a JSON-safe analysis metric item.

        指标项是面向外部解释的稳定载荷，不等同于 GOCK 内部线性表达。
        GOCK 后续可以直接暴露同口径的 capacity profile；当前由 analysis
        基于恢复后的计划结果重建。
        """

        return {
            "name": name,
            "label": label,
            "value": value,
            "scope": scope,
            "unit": unit,
            "description": description,
            "dimensions": dict(dimensions or {}),
        }

    def _capacity_axis_metrics(
            self,
            processing: pd.DataFrame,
            planned: pd.DataFrame,
            idle: pd.DataFrame,
            available: pd.DataFrame,
            *,
            axis: str,
    ) -> list[dict]:
        """Aggregate capacity metrics by workcenter or time unit."""

        if axis == "workcenter":
            labels = planned.columns.to_list()
            iterator = enumerate(labels)
            selector = lambda frame, i: frame.iloc[:, i].to_numpy()
        elif axis == "time_unit":
            labels = planned.index.to_list()
            iterator = enumerate(labels)
            selector = lambda frame, i: frame.iloc[i, :].to_numpy()
        else:
            raise ValueError("axis must be 'workcenter' or 'time_unit'")

        rows = []
        for i, label in iterator:
            processing_values = selector(processing, i)
            planned_values = selector(planned, i)
            idle_values = selector(idle, i)
            available_values = selector(available, i)
            available_total = float(available_values.sum())
            workload_total = float(planned_values.sum())
            idle_positive = float(idle_values[idle_values > 0].sum())
            overload = float(-idle_values[idle_values < 0].sum())
            rows.append({
                axis: label,
                "available_capacity": available_total,
                "processing_load": float(processing_values.sum()),
                "planned_load_with_setup_wait": workload_total,
                "idle_capacity": idle_positive,
                "overload_quantity": overload,
                "overloaded_cells": int(np.count_nonzero(idle_values < 0)),
                "minimum_idle_capacity": (
                    float(idle_values.min()) if idle_values.size else 0.0
                ),
                "utilization": self._safe_ratio(
                    workload_total, available_total
                ),
            })
        return rows

    def _capacity_cell_metrics(
            self,
            processing: pd.DataFrame,
            planned: pd.DataFrame,
            idle: pd.DataFrame,
            available: pd.DataFrame,
            *,
            limit: int,
    ) -> list[dict]:
        """Return bounded cell-level capacity metrics for explainability."""

        rows = []
        for r, time_unit in enumerate(planned.index):
            for c, workcenter in enumerate(planned.columns):
                workload_value = float(planned.iloc[r, c])
                idle_value = float(idle.iloc[r, c])
                available_value = float(available.iloc[r, c])
                rows.append({
                    "time_unit": time_unit,
                    "workcenter": workcenter,
                    "available_capacity": available_value,
                    "processing_load": float(processing.iloc[r, c]),
                    "planned_load_with_setup_wait": workload_value,
                    "idle_capacity": max(0.0, idle_value),
                    "overload_quantity": max(0.0, -idle_value),
                    "minimum_idle_capacity": idle_value,
                    "utilization": self._safe_ratio(
                        workload_value, available_value
                    ),
                })

        rows.sort(
            key=lambda row: (
                -row["overload_quantity"],
                row["minimum_idle_capacity"],
                -row["utilization"],
            )
        )
        return rows[:max(0, limit)]

    def capacity_statistics(self) -> dict:
        """生成产能负荷、空闲、超载和计划活跃时间窗统计。"""

        processing = self.workload(waittime=False)
        planned = self.workload(waittime=True)
        idle = self.idletime()
        signed_available = planned + idle
        # ``idletime`` may be negative when a plan overloads capacity. That
        # negative part is an overload signal, not negative physical capacity.
        # Keep overload on ``idle`` while exposing non-negative available
        # capacity in business-facing analysis and Web summaries.
        available = signed_available.clip(lower=0)
        processing_values = processing.to_numpy()
        planned_values = planned.to_numpy()
        idle_values = idle.to_numpy()
        signed_available_total = float(signed_available.to_numpy().sum())
        available_total = float(available.to_numpy().sum())
        planned_total = float(planned_values.sum())

        row_load = (
            planned_values.sum(axis=1)
            if planned_values.size else np.array([], dtype=float)
        )
        active_positions = np.flatnonzero(row_load > 0)
        if active_positions.size:
            first_active_index = int(active_positions[0])
            last_active_index = int(active_positions[-1])
            first_active_time_unit = self.time_units[first_active_index]
            last_active_time_unit = self.time_units[last_active_index]
            makespan_time_units = last_active_index - first_active_index + 1
        else:
            first_active_time_unit = None
            last_active_time_unit = None
            makespan_time_units = 0

        return {
            "workcenter_count": int(planned.shape[1]),
            "time_unit_count": int(planned.shape[0]),
            "available_capacity": available_total,
            "signed_available_capacity": signed_available_total,
            "processing_load": float(processing_values.sum()),
            "planned_load_with_setup_wait": planned_total,
            "setup_wait_load_increment": float(
                (planned - processing).to_numpy().sum()
            ),
            "idle_capacity": float(idle_values[idle_values > 0].sum()),
            "overload_quantity": max(
                0.0, float(-idle_values[idle_values < 0].sum())
            ),
            "overloaded_cells": int(np.count_nonzero(idle_values < 0)),
            "minimum_idle_capacity": (
                float(idle_values.min()) if idle_values.size else 0.0
            ),
            "utilization": (
                planned_total / available_total if available_total else 0.0
            ),
            "active_time_unit_count": int(active_positions.size),
            "first_active_time_unit": first_active_time_unit,
            "last_active_time_unit": last_active_time_unit,
            "makespan_time_units": int(makespan_time_units),
        }

    def capacity_indicator_items(self) -> list[dict]:
        """Return workload/idletime as stable business metric items.

        ``workload`` 和 ``idletime`` 在 GOCK 内部是产能约束构建过程中的
        表达式；这里暴露的是求解结果恢复后的业务指标，可用于报告、Web
        展示、计划联动反馈和后续目标治理。
        """

        capacity = self.capacity_statistics()
        return [
            self._metric_item(
                "capacity.available_capacity",
                "可用产能",
                capacity["available_capacity"],
                scope="global",
                unit="time",
                description="计划周期内全部工作中心的可用产能总量。",
            ),
            self._metric_item(
                "capacity.workload",
                "计划负荷",
                capacity["planned_load_with_setup_wait"],
                scope="global",
                unit="time",
                description=(
                    "按计划结果重建的产能占用，包含 setup/wait 对计划"
                    "占用时间的影响。"
                ),
            ),
            self._metric_item(
                "capacity.processing_load",
                "加工负荷",
                capacity["processing_load"],
                scope="global",
                unit="time",
                description="仅按加工时间统计的基础产能占用。",
            ),
            self._metric_item(
                "capacity.idletime",
                "空闲产能",
                capacity["idle_capacity"],
                scope="global",
                unit="time",
                description=(
                    "可用产能扣除计划负荷后的正向剩余产能；它可能是"
                    "浪费，也可能是业务主动保留的缓冲。"
                ),
            ),
            self._metric_item(
                "capacity.overload_quantity",
                "超载量",
                capacity["overload_quantity"],
                scope="global",
                unit="time",
                description="负向 idletime 的绝对值汇总，用于识别产能越界。",
            ),
            self._metric_item(
                "capacity.utilization",
                "产能利用率",
                capacity["utilization"],
                scope="global",
                unit="ratio",
                description="计划负荷除以可用产能。",
            ),
            self._metric_item(
                "capacity.minimum_idle_capacity",
                "最小空闲产能",
                capacity["minimum_idle_capacity"],
                scope="global",
                unit="time",
                description=(
                    "所有工作中心-时间单元中的最小 idletime；小于 0 "
                    "表示存在局部超载。"
                ),
            ),
        ]

    def capacity_profile(self, *, cell_limit: int=20) -> dict:
        """Return structured workload/idletime metrics by dimension.

        该 profile 是 GOCK 暴露 workload/idletime 的推荐外部口径：
        GOCK 只需要提供结果层 capacity profile 或足够的恢复数据；
        DecisioCore analysis 负责把它解释为业务指标、维度汇总和热点 cell。
        """

        processing = self.workload(waittime=False)
        planned = self.workload(waittime=True)
        idle = self.idletime()
        available = planned + idle
        return {
            "summary": self.capacity_statistics(),
            "indicators": self.capacity_indicator_items(),
            "by_workcenter": self._capacity_axis_metrics(
                processing, planned, idle, available, axis="workcenter"
            ),
            "by_time_unit": self._capacity_axis_metrics(
                processing, planned, idle, available, axis="time_unit"
            ),
            "hotspot_cells": self._capacity_cell_metrics(
                processing, planned, idle, available, limit=cell_limit
            ),
            "gock_exposure_policy": {
                "recommended_boundary": "result_capacity_profile",
                "do_not_expose": "solver_linear_expr_or_internal_variables",
                "source": "restored_solution_and_standard_data_interface",
            },
        }

    def window_quantity_bounds_profile(self, rules_config) -> dict:
        """Evaluate configured time-window quantity bounds from results."""

        rules = self._normalize_window_quantity_bound_rules(rules_config)
        if not rules:
            return {
                "enabled": False,
                "rule_count": 0,
                "status": "not_configured",
                "rules": [],
            }

        rows = []
        for index, rule in enumerate(rules):
            name = str(rule.get("name") or f"rule_{index + 1}")
            try:
                workcenter = int(
                    rule.get("workcenter", rule.get("workcenter_id"))
                )
                time_units = self._analysis_time_units_from_rule(rule)
                processes = self._analysis_processes_from_rule(rule, workcenter)
                actual = self._window_quantity_actual(
                    workcenter=workcenter,
                    time_units=set(time_units),
                    processes=set(processes),
                )
                lower = self._optional_float(rule.get("lower"))
                upper = self._optional_float(rule.get("upper"))
                lower_gap = (
                    max(0.0, lower - actual) if lower is not None else 0.0
                )
                upper_excess = (
                    max(0.0, actual - upper) if upper is not None else 0.0
                )
                passed = lower_gap == 0.0 and upper_excess == 0.0
                rows.append({
                    "name": name,
                    "workcenter": workcenter,
                    "time_units": time_units,
                    "selected_processes": processes,
                    "actual_quantity": actual,
                    "lower": lower,
                    "upper": upper,
                    "lower_gap": lower_gap,
                    "upper_excess": upper_excess,
                    "passed": passed,
                    "status": "passed" if passed else "violated",
                })
            except Exception as exc:  # analysis should report, not hide
                rows.append({
                    "name": name,
                    "status": "error",
                    "error": str(exc),
                    "passed": False,
                })

        violations = [
            row for row in rows
            if row.get("status") in {"violated", "error"}
        ]
        return {
            "enabled": True,
            "rule_count": len(rows),
            "status": "violated" if violations else "passed",
            "violation_count": len(violations),
            "rules": rows,
        }

    @staticmethod
    def _normalize_window_quantity_bound_rules(rules_config) -> list[dict]:
        if rules_config is None:
            return []
        if isinstance(rules_config, dict):
            if "rules" in rules_config:
                value = rules_config.get("rules") or []
            else:
                value = [rules_config]
        else:
            value = rules_config
        return [dict(item) for item in list(value or [])]

    def _analysis_time_units_from_rule(self, rule: dict) -> list[int]:
        available = sorted(int(item) for item in self.time_units)
        if "time_units" in rule:
            return [int(item) for item in self._as_list(rule.get("time_units"))]
        window = (
            rule.get("time_window")
            or rule.get("time_unit_window")
            or rule.get("window")
            or rule.get("time_unit_range")
        )
        if window is None:
            return available
        if isinstance(window, dict):
            start = int(window.get("start", window.get("from")))
            end = int(window.get("end", window.get("to")))
        else:
            values = self._as_list(window)
            start, end = int(values[0]), int(values[1])
        if start > end:
            start, end = end, start
        return [item for item in available if start <= item <= end]

    def _analysis_processes_from_rule(
            self, rule: dict, workcenter: int
    ) -> list[int]:
        process = self.business_data.process
        process_field = self.business_data.process_field
        product_field = self.business_data.product_field
        workcenter_field = ("workcenter", "id")
        data = process[process[workcenter_field] == workcenter]
        selector = dict(rule.get("selector") or {})
        matched = set(int(item) for item in data[process_field].dropna())

        process_ids = self._selector_values(rule, selector, "process_ids")
        if process_ids:
            matched &= {int(item) for item in process_ids}

        product_ids = self._selector_values(rule, selector, "product_ids")
        if product_ids:
            selected = data[data[product_field].isin(
                [int(item) for item in product_ids]
            )]
            matched &= set(int(item) for item in selected[process_field])

        for property_name, values in self._selector_property_filters(selector):
            field = self._analysis_property_field(property_name)
            selected = data[
                data[field].apply(lambda value: self._matches_any(value, values))
            ]
            matched &= set(int(item) for item in selected[process_field])

        return sorted(matched)

    def _window_quantity_actual(
            self,
            *,
            workcenter: int,
            time_units: set[int],
            processes: set[int],
    ) -> float:
        total = 0.0
        for record in self.result:
            if int(getattr(record, "workcenter", -1)) != workcenter:
                continue
            if int(record.time_unit) not in time_units:
                continue
            if int(record.process) not in processes:
                continue
            total += float(record.number)
        return total

    def _analysis_property_field(self, property_name):
        if isinstance(property_name, (list, tuple)) and len(property_name) == 2:
            return tuple(property_name)
        text = str(property_name).strip()
        for name, field in dict(
                getattr(self.business_data, "property_mappings", {}) or {}
        ).items():
            if str(name).casefold() == text.casefold():
                return field
        for field in getattr(self.business_data, "property_fields", []) or []:
            if isinstance(field, tuple) and str(field[0]) == text:
                return field
            if str(field) == text:
                return field
        raise KeyError(f"unknown product property {text!r}")

    @staticmethod
    def _selector_values(rule: dict, selector: dict, key: str) -> list:
        return PlanningResultAnanlysis._as_list(selector.get(key, rule.get(key)))

    @staticmethod
    def _selector_property_filters(selector: dict) -> list[tuple[object, list]]:
        filters: list[tuple[object, list]] = []
        if "property" in selector:
            values = selector.get("values", selector.get("value"))
            filters.append((selector["property"], PlanningResultAnanlysis._as_list(values)))
        for property_name, values in dict(selector.get("properties") or {}).items():
            filters.append((property_name, PlanningResultAnanlysis._as_list(values)))
        return filters

    @staticmethod
    def _matches_any(value, candidates: list) -> bool:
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
    def _as_list(value) -> list:
        if value is None:
            return []
        if isinstance(value, (list, tuple, set)):
            return list(value)
        return [value]

    @staticmethod
    def _optional_float(value) -> float | None:
        if value is None or value == "":
            return None
        return float(value)

    def _shared_resource_bindings(self) -> list[dict]:
        """Return shared-resource bindings from the standardized data table."""

        data = getattr(self.business_data, "shared_resource", pd.DataFrame())
        if data is None or data.empty:
            return []

        binding_col = ("shared_resource", "binding")
        target_col = ("shared_resource", "to")
        if binding_col not in data or target_col not in data:
            return []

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

    def shared_resource_profile(self, *, cell_limit: int=20) -> dict:
        """Evaluate shared-resource load against resource capacity.

        Shared-resource constraints consume the resource workcenter capacity by
        summing the processing load of all bound target workcenters in the same
        time bucket. This report is the restored-result counterpart of the
        adapter-side hard constraint.
        """

        bindings = self._shared_resource_bindings()
        if not bindings:
            return {
                "enabled": False,
                "binding_count": 0,
                "status": "not_configured",
                "summary": {},
                "by_resource": [],
                "hotspot_cells": [],
            }

        workload = self.workload(waittime=False)
        by_resource = []
        cells = []
        for binding in bindings:
            resource = int(binding["resource"])
            targets = [int(item) for item in binding["targets"]]
            calendar = self.capacity_calendar(resource, self.calendar)
            availables = calendar.availables()
            resource_loads = []
            resource_idles = []
            for row_index, time_unit in enumerate(self.time_units):
                load = 0.0
                active_targets = []
                missing_targets = []
                for target in targets:
                    if target not in workload.columns:
                        missing_targets.append(target)
                        continue

                    value = float(workload.at[time_unit, target])
                    load += value
                    if value:
                        active_targets.append(target)

                available = float(availables[row_index])
                idle = available - load
                resource_loads.append(load)
                resource_idles.append(idle)
                cells.append({
                    "resource": resource,
                    "time_unit": time_unit,
                    "targets": targets,
                    "active_targets": active_targets,
                    "missing_targets": missing_targets,
                    "available_capacity": available,
                    "processing_load": load,
                    "signed_idle_capacity": idle,
                    "idle_capacity": max(0.0, idle),
                    "violation_quantity": max(0.0, -idle),
                    "utilization": (
                        load / available if available else 0.0
                    ),
                })

            load_total = float(sum(resource_loads))
            idle_values = np.asarray(resource_idles, dtype=float)
            available_total = float(sum(availables))
            by_resource.append({
                "resource": resource,
                "targets": targets,
                "available_capacity": available_total,
                "processing_load": load_total,
                "signed_idle_capacity": float(idle_values.sum()),
                "idle_capacity": float(
                    idle_values[idle_values > 0].sum()
                ),
                "violation_quantity": float(
                    -idle_values[idle_values < 0].sum()
                ),
                "violation_cells": int(np.count_nonzero(idle_values < 0)),
                "minimum_idle_capacity": (
                    float(idle_values.min()) if idle_values.size else 0.0
                ),
                "utilization": self._safe_ratio(load_total, available_total),
            })

        cells.sort(
            key=lambda row: (
                -row["violation_quantity"],
                row["signed_idle_capacity"],
                -row["utilization"],
            )
        )
        total_available = float(
            sum(item["available_capacity"] for item in by_resource)
        )
        total_load = float(sum(item["processing_load"] for item in by_resource))
        total_violation = float(
            sum(item["violation_quantity"] for item in by_resource)
        )
        signed_idle = float(
            sum(item["signed_idle_capacity"] for item in by_resource)
        )
        return {
            "enabled": True,
            "binding_count": len(bindings),
            "status": "violated" if total_violation else "passed",
            "summary": {
                "available_capacity": total_available,
                "processing_load": total_load,
                "signed_idle_capacity": signed_idle,
                "idle_capacity": float(
                    sum(item["idle_capacity"] for item in by_resource)
                ),
                "violation_quantity": total_violation,
                "violation_cells": int(
                    sum(item["violation_cells"] for item in by_resource)
                ),
                "minimum_idle_capacity": (
                    min(
                        item["minimum_idle_capacity"]
                        for item in by_resource
                    ) if by_resource else 0.0
                ),
                "utilization": self._safe_ratio(total_load, total_available),
            },
            "by_resource": by_resource,
            "hotspot_cells": cells[:max(0, cell_limit)],
        }

    def planning_report(
            self,
            config: dict,
            *,
            objective_material_values: dict | None=None,
    ) -> dict:
        """生成计划业务统计与 GOCK 目标材料审计报告。"""

        constraints = dict(config.get("constraints", {}) or {})
        objective = dict(config.get("objective", {}) or {})
        demand = self.demand_fulfilment_statistics()
        capacity = self.capacity_statistics()
        capacity_profile = self.capacity_profile()
        shared_resource = self.shared_resource_profile()
        window_bounds_enabled = self._as_bool(
            constraints.get(
                "enable_window_quantity_bounds",
                constraints.get("enable_containment_cons", False),
            ),
            False,
        )
        window_quantity_bounds = (
            self.window_quantity_bounds_profile(
                constraints.get(
                    "window_quantity_bounds",
                    constraints.get("containment", []),
                )
            )
            if window_bounds_enabled
            else self.window_quantity_bounds_profile([])
        )

        materials = dict(objective_material_values or {})
        expected = []

        def add_expected(name: str) -> None:
            if name not in expected:
                expected.append(name)

        if self._as_bool(constraints.get("enable_demand_cons"), True):
            add_expected("job_bias")
        capacity_enabled = self._as_bool(
            constraints.get("enable_capacity_cons"), True
        )
        capacity_soft = self._as_bool(
            constraints.get(
                "capacity_soft",
                constraints.get("soft_capacity", True)
            ),
            True,
        )
        if capacity_enabled:
            add_expected("workload")
            add_expected("idletime")
        if capacity_enabled and capacity_soft:
            add_expected("waittime")
        if self._as_bool(
            constraints.get(
                "enable_shared_resource_cons",
                constraints.get("use_shared_resource", False)
            ),
            False,
        ):
            add_expected("shared_resource_load")
            add_expected("shared_resource_idletime")

        demand_material_prefixes = (
            "job_bias.by_product.",
            "job_bias.by_property.",
        )
        capacity_material_prefixes = (
            "workload.by_workcenter.",
            "idletime.by_workcenter.",
            "waittime.by_workcenter.",
        )
        shared_resource_prefixes = (
            "shared_resource_load.by_resource.",
            "shared_resource_idletime.by_resource.",
        )
        for material in sorted(materials):
            if material in {
                "workload",
                "idletime",
                "waittime",
                "shared_resource_load",
                "shared_resource_idletime",
            }:
                add_expected(material)
            elif material.startswith(demand_material_prefixes):
                add_expected(material)
            elif material.startswith(capacity_material_prefixes):
                add_expected(material)
            elif material.startswith(shared_resource_prefixes):
                add_expected(material)

        by_workcenter = {
            str(row["workcenter"]): row
            for row in capacity_profile.get("by_workcenter", [])
        }
        by_shared_resource = {
            str(row["resource"]): row
            for row in shared_resource.get("by_resource", [])
        }
        delivery_bias = self.delivery_bias()
        product_bias = {
            str(product_id): float(delivery_bias[product_id].sum())
            for product_id in delivery_bias.columns
        }
        property_bias = self._delivery_bias_by_property(delivery_bias)

        def material_value(name: str) -> float | None:
            raw_item = materials.get(name)
            if raw_item is None:
                return None
            value_item = (
                raw_item.get("sum") if isinstance(raw_item, dict)
                else raw_item
            )
            return None if value_item is None else float(value_item)

        def material_weight(name: str, raw_item) -> float:
            if isinstance(raw_item, dict) and "weight" in raw_item:
                return float(raw_item.get("weight") or 0.0)
            return float(objective.get(name, 0.0))

        def workcenter_code(name: str, prefix: str) -> str:
            return name[len(prefix):]

        def waittime_for_scope(name: str | None=None) -> float:
            if name is None:
                return material_value("waittime") or 0.0
            return material_value(f"waittime.by_workcenter.{name}") or 0.0

        material_audit = {}
        for material in expected:
            raw = materials.get(material)
            if raw is None:
                continue
            value = material_value(material)
            if value is None:
                continue
            weight = material_weight(material, raw)
            item = {
                "gock_material_value": value,
                "weight": weight,
                "weighted_contribution": value * weight,
            }
            if material == "job_bias":
                demand_mode = int(
                    constraints.get(
                        "demand_cons_mode",
                        constraints.get("demand_mode", 0)
                    ) or 0
                )
                observed = float(demand["objective_units"])
                if demand_mode == 3:
                    item.update({
                        "business_metric": "signed_cumulative_delivery_bias",
                        "observed_objective_units": observed,
                        "reconstructable": True,
                        "matches": abs(observed - value) < 1e-6,
                    })
                else:
                    item.update({
                        "business_metric": "solver_internal_demand_bias",
                        "observed_signed_cumulative_delivery_bias": observed,
                        "reconstructable": False,
                        "matches": None,
                        "note": (
                            "GOCK job_bias has mode-specific internal "
                            "semantics. In flexible MPS demand modes, the "
                            "business layer reports fulfilment/shortage/"
                            "surplus metrics but does not claim strict "
                            "equality with the solver material."
                        ),
                    })
            elif material.startswith("job_bias.by_product."):
                product_key = material[len("job_bias.by_product."):]
                observed = product_bias.get(product_key)
                item.update({
                    "business_metric": "signed_cumulative_delivery_bias",
                    "product": product_key,
                    "observed_objective_units": observed,
                    "reconstructable": observed is not None,
                    "matches": (
                        abs(observed - value) < 1e-6
                        if observed is not None else None
                    ),
                })
            elif material.startswith("job_bias.by_property."):
                property_key = material[len("job_bias.by_property."):]
                observed = property_bias.get(property_key)
                item.update({
                    "business_metric": "signed_cumulative_delivery_bias",
                    "property_scope": property_key,
                    "observed_objective_units": observed,
                    "reconstructable": observed is not None,
                    "matches": (
                        abs(observed - value) < 1e-6
                        if observed is not None else None
                    ),
                })
            elif material == "workload":
                observed = float(capacity["processing_load"])
                item.update({
                    "business_metric": "solver_internal_capacity_workload",
                    "display_processing_load": observed,
                    "display_delta": value - observed,
                    "display_matches_solver_material": abs(
                        observed - value
                    ) < 1e-6,
                    "reconstructable": False,
                    "matches": None,
                    "note": (
                        "GOCK workload is an internal capacity material built "
                        "from model-side process expressions. Display-layer "
                        "processing_load is reconstructed from restored "
                        "results and may use a different business explanation "
                        "口径。"
                    ),
                })
            elif material.startswith("workload.by_workcenter."):
                code = workcenter_code(material, "workload.by_workcenter.")
                row = by_workcenter.get(str(code))
                observed = (
                    float(row["processing_load"]) if row is not None
                    else None
                )
                item.update({
                    "business_metric": "solver_internal_capacity_workload",
                    "workcenter": code,
                    "display_processing_load": observed,
                    "display_delta": (
                        value - observed if observed is not None else None
                    ),
                    "display_matches_solver_material": (
                        abs(observed - value) < 1e-6
                        if observed is not None else None
                    ),
                    "reconstructable": False,
                    "matches": None,
                    "note": (
                        "Workcenter-level workload material is solver-side; "
                        "display processing load is an explanatory metric."
                    ),
                })
            elif material == "idletime":
                observed = (
                    float(capacity["available_capacity"])
                    - float(capacity["processing_load"])
                    - waittime_for_scope()
                )
                item.update({
                    "business_metric": "solver_internal_capacity_idletime",
                    "display_idle_after_solver_waittime": observed,
                    "display_delta": value - observed,
                    "display_matches_solver_material": abs(
                        observed - value
                    ) < 1e-6,
                    "reconstructable": False,
                    "matches": None,
                    "note": (
                        "GOCK idletime is an internal capacity material. "
                        "Display-layer idle capacity remains an explanatory "
                        "metric and is not used as strict objective-material "
                        "reconstruction."
                    ),
                })
            elif material.startswith("idletime.by_workcenter."):
                code = workcenter_code(material, "idletime.by_workcenter.")
                row = by_workcenter.get(str(code))
                observed = None
                if row is not None:
                    observed = (
                        float(row["available_capacity"])
                        - float(row["processing_load"])
                        - waittime_for_scope(code)
                    )
                item.update({
                    "business_metric": "solver_internal_capacity_idletime",
                    "workcenter": code,
                    "display_idle_after_solver_waittime": observed,
                    "display_delta": (
                        value - observed if observed is not None else None
                    ),
                    "display_matches_solver_material": (
                        abs(observed - value) < 1e-6
                        if observed is not None else None
                    ),
                    "reconstructable": False,
                    "matches": None,
                    "note": (
                        "Workcenter-level idletime material is solver-side; "
                        "display idle capacity is an explanatory metric."
                    ),
                })
            elif material == "waittime" or material.startswith(
                    "waittime.by_workcenter."
            ):
                code = None
                if material.startswith("waittime.by_workcenter."):
                    code = workcenter_code(
                        material, "waittime.by_workcenter."
                    )
                item.update({
                    "business_metric": "solver_internal_capacity_wait_time",
                    "workcenter": code,
                    "observed_setup_wait_load_increment": capacity[
                        "setup_wait_load_increment"
                    ],
                    "reconstructable": False,
                    "matches": None,
                    "note": (
                        "GOCK waittime is an internal soft-capacity material; "
                        "it is not equivalent to the display-layer setup/wait "
                        "load increment reconstructed from restored results."
                    ),
                })
            elif material == "shared_resource_load":
                observed = shared_resource.get("summary", {}).get(
                    "processing_load"
                )
                item.update({
                    "business_metric": "shared_resource_processing_load",
                    "observed_processing_load": observed,
                    "display_delta": (
                        value - observed if observed is not None else None
                    ),
                    "display_matches_solver_material": (
                        abs(observed - value) < 1e-6
                        if observed is not None else None
                    ),
                    "reconstructable": False,
                    "matches": None,
                })
            elif material == "shared_resource_idletime":
                observed = shared_resource.get("summary", {}).get(
                    "signed_idle_capacity"
                )
                item.update({
                    "business_metric": "shared_resource_signed_idle_capacity",
                    "observed_signed_idle_capacity": observed,
                    "display_delta": (
                        value - observed if observed is not None else None
                    ),
                    "display_matches_solver_material": (
                        abs(observed - value) < 1e-6
                        if observed is not None else None
                    ),
                    "reconstructable": False,
                    "matches": None,
                })
            elif material.startswith("shared_resource_load.by_resource."):
                resource = workcenter_code(
                    material,
                    "shared_resource_load.by_resource.",
                )
                row = by_shared_resource.get(str(resource))
                observed = (
                    float(row["processing_load"]) if row is not None
                    else None
                )
                item.update({
                    "business_metric": "shared_resource_processing_load",
                    "resource": resource,
                    "observed_processing_load": observed,
                    "display_delta": (
                        value - observed if observed is not None else None
                    ),
                    "display_matches_solver_material": (
                        abs(observed - value) < 1e-6
                        if observed is not None else None
                    ),
                    "reconstructable": False,
                    "matches": None,
                })
            elif material.startswith(
                    "shared_resource_idletime.by_resource."
            ):
                resource = workcenter_code(
                    material,
                    "shared_resource_idletime.by_resource.",
                )
                row = by_shared_resource.get(str(resource))
                observed = (
                    float(row["signed_idle_capacity"]) if row is not None
                    else None
                )
                item.update({
                    "business_metric": "shared_resource_signed_idle_capacity",
                    "resource": resource,
                    "observed_signed_idle_capacity": observed,
                    "display_delta": (
                        value - observed if observed is not None else None
                    ),
                    "display_matches_solver_material": (
                        abs(observed - value) < 1e-6
                        if observed is not None else None
                    ),
                    "reconstructable": False,
                    "matches": None,
                })
            material_audit[material] = item

        present = set(material_audit)
        missing = sorted(set(expected) - present)
        unverified = sorted(
            name for name, item in material_audit.items()
            if not item["reconstructable"]
        )
        comparable = [
            item for item in material_audit.values()
            if item["reconstructable"]
        ]
        verified_materials_passed = all(
            item["matches"] for item in comparable
        )
        strict_audit_passed = (
            not missing
            and not unverified
            and verified_materials_passed
        )
        if missing or not verified_materials_passed:
            audit_status = "failed"
        elif unverified:
            audit_status = "partial_verified"
        else:
            audit_status = "passed"

        return {
            "demand": demand,
            "capacity": capacity,
            "capacity_indicators": capacity_profile["indicators"],
            "capacity_profile": capacity_profile,
            "shared_resource": shared_resource,
            "window_quantity_bounds": window_quantity_bounds,
            "objective_material_audit": material_audit,
            "expected_objective_materials": expected,
            "missing_objective_materials": missing,
            "unverified_objective_materials": unverified,
            "material_presence_complete": not missing,
            "business_reconstruction_complete": not missing and not unverified,
            "verified_materials_passed": verified_materials_passed,
            "objective_audit_status": audit_status,
            "objective_audit_passed": strict_audit_passed,
            "gock_weighted_objective": sum(
                item["weighted_contribution"]
                for item in material_audit.values()
            ),
        }

    def _delivery_bias_by_property(
            self,
            delivery_bias: pd.DataFrame,
    ) -> dict[str, float]:
        product_rows = {
            row[self.business_data.product_field]: row
            for _, row in self.business_data.product.iterrows()
        }
        result: dict[str, float] = {}
        for product_id in delivery_bias.columns:
            row = product_rows.get(product_id)
            if row is None:
                continue

            value = float(delivery_bias[product_id].sum())
            for field in getattr(self.business_data, "property_fields", []) or []:
                if field == self.business_data.product_field:
                    continue
                if field not in self.business_data.product:
                    continue

                property_value = row[field]
                if pd.isna(property_value):
                    continue

                key = (
                    f"{self._objective_field_key(field)}."
                    f"{self._objective_key_part(property_value)}"
                )
                result[key] = result.get(key, 0.0) + value

        return result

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

    @staticmethod
    def _as_bool(value, default: bool) -> bool:
        if value is None:
            return default
        if isinstance(value, str):
            return value.strip().lower() in {"1", "true", "yes", "on"}
        return bool(value)


class SchedulingResultAnanlysis(ResultAnanlysis):
    """解释循环序列排程结果中的两类切换。

    序列切换沿完整加工顺序横向观察，循环展示边界不会切断顺序：

    ``循环 1：A -> A -> B -> C -> 循环 2 首位``

    循环切换沿相邻循环的相同产能位置纵向观察：

    ``循环 1：A  B  C  D``
    ``          ↓  ↓  ↓  ↓``
    ``循环 2：A  C  C  B``

    分析同时区分产品之间的切换和产品/空产能位置之间的状态变化。后者在
    GOCK 切换目标材料中同样可能产生代价，不能因为结果中没有对应产品属性
    就直接忽略。
    """

    EMPTY_STATE = "<EMPTY>"

    def __init__(
            self,
            result,
            business_data: BusinessDataWrapper
    ) -> None:
        super().__init__(result, business_data)
        self._process_to_product = {
            row[self.business_data.process_field]: row[('product', 'id')]
            for _, row in self.business_data.process.iterrows()
        }
        self._product_rows = {
            row[self.business_data.product_field]: row
            for _, row in self.business_data.product.iterrows()
        }

    def changeover_statistics(
            self,
            property_name: str,
            direction: str,
            *,
            include_empty: bool=True,
            include_initial_state: bool=False,
            example_limit: int=5,
            field_values: list | None=None,
            transition_policy: dict | None=None,
    ) -> dict:
        """统计指定业务属性在序列方向或循环方向上的切换。

        ``field_values`` 与 GOCK changeover 的字段过滤语义一致：不在
        过滤集合内的属性值仍可排程，但在被统计的属性子空间中视为空状态。
        ``transition_policy`` 用于审计 pair-wise 权重、default 权重以及
        forbidden 切换接口；在 GOCK 内核补齐前，它是接口级审计，不改变
        当前 GOCK 目标材料的整体单位口径。
        """

        if direction not in {"sequence", "circular"}:
            raise ValueError(
                "changeover direction must be 'sequence' or 'circular'"
            )
        if property_name not in self.business_data.property_mappings:
            available = ", ".join(sorted(self.business_data.property_mappings))
            raise KeyError(
                f"unknown business property {property_name!r}; "
                f"available properties: {available or '<none>'}"
            )

        tracked_keys = None
        if field_values is not None:
            tracked_keys = {self._value_key(value) for value in field_values}
        policy = self._normalize_transition_policy(transition_policy)

        candidate_pairs = 0
        comparable_pairs = 0
        changes = 0
        same = 0
        ignored = 0
        empty_transitions = 0
        forbidden_violations = 0
        policy_weighted_cost = 0.0
        examples = []

        groups: dict[tuple[int, int], list] = {}
        for record in self.result:
            groups.setdefault(
                (int(record.workcenter), int(record.time_unit)), []
            ).append(record)

        for records in groups.values():
            grid = {
                (int(record.value_1), int(record.value_2)): record
                for record in records
            }
            cycles = sorted({key[0] for key in grid})
            positions = sorted({key[1] for key in grid})
            pairs = []
            if direction == "sequence":
                ordered = [grid[key] for key in sorted(grid)]
                pairs = list(zip(ordered, ordered[1:]))
                if include_initial_state and ordered:
                    pairs.insert(0, (None, ordered[0]))
            else:
                pairs = [
                    (grid[(upper, position)], grid[(lower, position)])
                    for upper, lower in zip(cycles, cycles[1:])
                    for position in positions
                    if (upper, position) in grid and (lower, position) in grid
                ]

            candidate_pairs += len(pairs)
            for left, right in pairs:
                left_value = (
                    self.EMPTY_STATE if left is None
                    else self._property_value(left.process, property_name)
                )
                right_value = (
                    self.EMPTY_STATE if right is None
                    else self._property_value(right.process, property_name)
                )
                left_value = self._tracked_or_empty(left_value, tracked_keys)
                right_value = self._tracked_or_empty(right_value, tracked_keys)
                has_empty = (
                    left_value == self.EMPTY_STATE
                    or right_value == self.EMPTY_STATE
                )
                if has_empty and not include_empty:
                    ignored += 1
                    continue

                comparable_pairs += 1
                pair_weight = self._transition_weight(
                    left_value, right_value, policy
                )
                is_forbidden = self._is_forbidden_transition(
                    left_value, right_value, policy
                )
                if is_forbidden:
                    forbidden_violations += 1

                if self._value_key(left_value) == self._value_key(right_value):
                    same += 1
                    if policy["has_policy"]:
                        policy_weighted_cost += pair_weight
                    continue

                changes += 1
                if has_empty:
                    empty_transitions += 1
                if policy["has_policy"]:
                    policy_weighted_cost += pair_weight
                if len(examples) < example_limit:
                    examples.append({
                        "from": self._transition_endpoint(
                            left, left_value
                        ),
                        "to": self._transition_endpoint(
                            right, right_value
                        ),
                        "forbidden": is_forbidden,
                        "policy_weight": pair_weight
                        if policy["has_policy"] else None,
                    })

        return {
            "property": property_name,
            "direction": direction,
            "include_empty": include_empty,
            "field_values": list(field_values) if field_values is not None else None,
            "candidate_pairs": candidate_pairs,
            "comparable_pairs": comparable_pairs,
            "changes": changes,
            "same": same,
            "ignored": ignored,
            "empty_transitions": empty_transitions,
            "product_to_product_changes": changes - empty_transitions,
            "objective_units": (
                2 * (changes - empty_transitions) + empty_transitions
            ),
            "transition_policy": policy,
            "policy_weighted_cost": (
                policy_weighted_cost if policy["has_policy"] else None
            ),
            "forbidden_violation_count": forbidden_violations,
            "forbidden_status": (
                "interface_ready_solver_pending"
                if policy["forbidden"] else "not_configured"
            ),
            "examples": examples,
        }

    def changeover_report(
            self,
            config: dict,
            *,
            objective_material_values: dict | None=None,
            objective_weights: dict | None=None,
    ) -> dict:
        """按当前排程配置生成切换方向与目标材料审计报告。"""

        constraints = dict(config.get("constraints", {}) or {})
        changeover = dict(config.get("changeover", {}) or {})
        objective = dict(config.get("objective", {}) or {})
        effective_objective = dict(objective)
        effective_objective.update(dict(objective_weights or {}))

        sequence_item = dict(changeover.get("sequence", {}) or {})
        circular_item = dict(changeover.get("circular", {}) or {})
        definitions = {
            "sequence": {
                "enabled": bool(
                    constraints.get("enable_sequence_changeover_cons", True)
                ),
                "property": sequence_item.get("property", "color"),
                "material": sequence_item.get("name", "color"),
                "mode": 2,
                "field_values": sequence_item.get(
                    "field_values", sequence_item.get("values")
                ),
                "transition_policy": self._transition_policy_from_config(
                    sequence_item
                ),
            },
            "circular": {
                "enabled": bool(
                    constraints.get("enable_circular_changeover_cons", True)
                ),
                "property": circular_item.get(
                    "property", "container_capacity"
                ),
                "material": circular_item.get("name", "capacity"),
                "mode": 1,
                "field_values": circular_item.get(
                    "field_values", circular_item.get("values")
                ),
                "transition_policy": self._transition_policy_from_config(
                    circular_item
                ),
            },
        }

        configured = {}
        cross_direction = {}
        estimated_contributions = {}
        policy_estimated_contributions = {}
        for direction, definition in definitions.items():
            if not definition["enabled"]:
                continue
            property_name = definition["property"]
            configured[direction] = {
                **definition,
                "all_states": self.changeover_statistics(
                    property_name,
                    direction,
                    include_empty=True,
                    include_initial_state=(direction == "sequence"),
                    field_values=definition["field_values"],
                    transition_policy=definition["transition_policy"],
                ),
                "product_only": self.changeover_statistics(
                    property_name,
                    direction,
                    include_empty=False,
                    include_initial_state=(direction == "sequence"),
                    field_values=definition["field_values"],
                    transition_policy=definition["transition_policy"],
                ),
            }
            opposite = "circular" if direction == "sequence" else "sequence"
            cross_direction[f"{direction}_property_on_{opposite}"] = (
                self.changeover_statistics(
                    property_name,
                    opposite,
                    include_empty=True,
                    field_values=definition["field_values"],
                    transition_policy=definition["transition_policy"],
                )
            )
            material = definition["material"]
            weight = float(effective_objective.get(material, 0.0))
            estimated_contributions[material] = (
                configured[direction]["all_states"]["objective_units"] * weight
            )
            policy_cost = configured[direction]["all_states"].get(
                "policy_weighted_cost"
            )
            if policy_cost is not None:
                policy_estimated_contributions[material] = (
                    float(policy_cost) * weight
                )

        material_audit = {}
        objective_material_values = dict(objective_material_values or {})
        for direction, item in configured.items():
            material = item["material"]
            raw_value = objective_material_values.get(material)
            value = raw_value
            if isinstance(value, dict):
                value = value.get("sum")
            if value is None:
                continue
            if isinstance(raw_value, dict) and "weight" in raw_value:
                weight = float(raw_value["weight"])
                weight_source = "objective_material_values"
            elif material in effective_objective:
                weight = float(effective_objective.get(material, 0.0))
                weight_source = "governed_objective_weights" if material in dict(
                    objective_weights or {}
                ) else "config_objective"
            else:
                weight = 0.0
                weight_source = "missing"
            observed_units = float(item["all_states"]["objective_units"])
            gock_value = float(value)
            observed_delta = gock_value - observed_units
            material_audit[material] = {
                "direction": direction,
                "property": item["property"],
                "observed_changes_including_empty": item[
                    "all_states"
                ]["changes"],
                "observed_objective_units": observed_units,
                "gock_material_value": gock_value,
                "observed_delta": observed_delta,
                "matches": abs(observed_delta) < 1e-9,
                "weight": weight,
                "weight_source": weight_source,
                "config_weight": float(objective.get(material, 0.0)),
                "weighted_contribution": gock_value * weight,
                "weighted_delta": observed_delta * weight,
                "transition_policy_status": item[
                    "transition_policy"
                ]["solver_status"],
            }

        report = {
            "grid": self._grid_summary(),
            "configured": configured,
            "cross_direction": cross_direction,
            "estimated_weighted_changeover_cost": sum(
                estimated_contributions.values()
            ),
            "estimated_contributions": estimated_contributions,
            "estimated_policy_changeover_cost": (
                sum(policy_estimated_contributions.values())
                if policy_estimated_contributions else None
            ),
            "policy_estimated_contributions": policy_estimated_contributions,
            "policy_status": (
                "interface_ready_solver_pending"
                if policy_estimated_contributions else "native_material_units"
            ),
            "objective_material_audit": material_audit,
            "effective_objective": effective_objective,
            "config_objective": objective,
        }
        expected_materials = {
            item["material"] for item in configured.values()
        }
        audited_materials = set(material_audit)
        missing_materials = sorted(expected_materials - audited_materials)
        report["missing_objective_materials"] = missing_materials
        report["direction_audit_complete"] = not missing_materials
        if material_audit:
            report["gock_weighted_changeover_cost"] = sum(
                item["weighted_contribution"]
                for item in material_audit.values()
            )
            report["audit_weighted_delta"] = (
                report["gock_weighted_changeover_cost"]
                - report["estimated_weighted_changeover_cost"]
            )
        if missing_materials:
            report["direction_audit_status"] = "missing_materials"
        elif all(item["matches"] for item in material_audit.values()):
            report["direction_audit_status"] = "passed"
        else:
            report["direction_audit_status"] = "mismatch"
        report["direction_audit_passed"] = (
            report["direction_audit_complete"]
            and all(item["matches"] for item in material_audit.values())
        )
        return report

    def _transition_policy_from_config(self, item: dict) -> dict:
        return self._normalize_transition_policy({
            "directed": bool(item.get("directed", True)),
            "default_weight": item.get("default_weight", 1.0),
            "same_weight": item.get("same_weight", 0.0),
            "empty_weight": item.get("empty_weight", 1.0),
            "weights": item.get("weights", item.get("transition_weights", ())),
            "forbidden": item.get(
                "forbidden", item.get("forbidden_transitions", ())
            ),
        })

    def _normalize_transition_policy(self, policy: dict | None) -> dict:
        policy = dict(policy or {})
        normalized = {
            "directed": bool(policy.get("directed", True)),
            "default_weight": float(policy.get("default_weight", 1.0)),
            "same_weight": float(policy.get("same_weight", 0.0)),
            "empty_weight": float(policy.get("empty_weight", 1.0)),
            "weights": self._normalize_transition_pairs(
                policy.get("weights", ()), require_weight=True
            ),
            "forbidden": self._normalize_transition_pairs(
                policy.get("forbidden", ()), require_weight=False
            ),
        }
        normalized["has_policy"] = bool(
            normalized["weights"]
            or normalized["forbidden"]
            or normalized["default_weight"] != 1.0
            or normalized["same_weight"] != 0.0
            or normalized["empty_weight"] != 1.0
        )
        normalized["solver_status"] = (
            "interface_ready_solver_pending"
            if normalized["has_policy"] else "native_material_units"
        )
        return normalized

    def _normalize_transition_pairs(
            self,
            raw,
            *,
            require_weight: bool,
    ) -> list[dict]:
        if raw is None:
            return []
        if isinstance(raw, dict):
            pairs = []
            for key, value in raw.items():
                if isinstance(key, str) and "->" in key:
                    left, right = key.split("->", 1)
                elif isinstance(key, str) and "," in key:
                    left, right = key.split(",", 1)
                else:
                    continue
                item = {"from": left, "to": right}
                if require_weight:
                    item["weight"] = float(value)
                pairs.append(item)
            return pairs
        pairs = []
        for item in raw if isinstance(raw, (list, tuple, set)) else ():
            if not isinstance(item, dict):
                continue
            if "from" not in item or "to" not in item:
                continue
            pair = {"from": item["from"], "to": item["to"]}
            if require_weight:
                pair["weight"] = float(item.get("weight", 1.0))
            pairs.append(pair)
        return pairs

    def _transition_weight(self, left, right, policy: dict) -> float:
        explicit = self._explicit_transition_weight(left, right, policy)
        if explicit is not None:
            return explicit
        if self._value_key(left) == self._value_key(right):
            return float(policy["same_weight"])
        if left == self.EMPTY_STATE or right == self.EMPTY_STATE:
            return float(policy["empty_weight"])
        return float(policy["default_weight"])

    def _explicit_transition_weight(self, left, right, policy: dict):
        left_key = self._value_key(left)
        right_key = self._value_key(right)
        for item in policy.get("weights", ()):
            item_left = self._value_key(item.get("from"))
            item_right = self._value_key(item.get("to"))
            if item_left == left_key and item_right == right_key:
                return float(item.get("weight", 1.0))
            if (
                    not policy.get("directed", True)
                    and item_left == right_key
                    and item_right == left_key
            ):
                return float(item.get("weight", 1.0))
        return None

    def _is_forbidden_transition(self, left, right, policy: dict) -> bool:
        left_key = self._value_key(left)
        right_key = self._value_key(right)
        for item in policy.get("forbidden", ()):
            item_left = self._value_key(item.get("from"))
            item_right = self._value_key(item.get("to"))
            if item_left == left_key and item_right == right_key:
                return True
            if (
                    not policy.get("directed", True)
                    and item_left == right_key
                    and item_right == left_key
            ):
                return True
        return False

    def _tracked_or_empty(self, value, tracked_keys):
        if tracked_keys is None:
            return value
        return value if self._value_key(value) in tracked_keys else self.EMPTY_STATE

    def _value_key(self, value) -> str:
        if value == self.EMPTY_STATE:
            return self.EMPTY_STATE
        try:
            if pd.isna(value):
                return self.EMPTY_STATE
        except (TypeError, ValueError):
            pass
        if hasattr(value, "item"):
            value = value.item()
        return str(value).strip()

    def _property_value(self, process, property_name):
        product_id = self._process_to_product.get(process)
        product = self._product_rows.get(product_id)
        if product is None:
            return self.EMPTY_STATE
        value = product[self.business_data.property_mappings[property_name]]
        if pd.isna(value):
            return self.EMPTY_STATE
        return value.item() if hasattr(value, "item") else value

    def _transition_endpoint(self, record, value) -> dict:
        if record is None:
            return {
                "workcenter": None,
                "time_unit": None,
                "cycle": None,
                "position": None,
                "process": None,
                "property_value": value,
                "state": "initial_empty",
            }
        return {
            "workcenter": int(record.workcenter),
            "time_unit": int(record.time_unit),
            "cycle": int(record.value_1),
            "position": int(record.value_2),
            "process": int(record.process),
            "property_value": value,
        }

    def _grid_summary(self) -> dict:
        return {
            "records": len(self.result),
            "workcenters": sorted({
                int(record.workcenter) for record in self.result
            }),
            "time_units": sorted({
                int(record.time_unit) for record in self.result
            }),
            "cycles": sorted({
                int(record.value_1) for record in self.result
            }),
            "positions": sorted({
                int(record.value_2) for record in self.result
            }),
        }


ResultAnalysis = ResultAnanlysis
PlanningResultAnalysis = PlanningResultAnanlysis
SchedulingResultAnalysis = SchedulingResultAnanlysis
