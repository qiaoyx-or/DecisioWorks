# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Circular/sequence scheduling adapter for GOCK DecisionLayer.

This module wraps ``GOCK.CircularSequenceEngine`` for DecisioCore.
It keeps scheduling recipes and capabilities independent from
GOCK internals while documenting the sequence/circular concepts that affect the
public adapter contract.

Design boundary:
    - Data loading and schema mapping happen before this adapter in
      ``DecisioCore.data_layer``.
    - Scheduling orchestration chooses setup parameters and named capabilities
      above this adapter.
    - This adapter forwards those named capabilities to GOCK, normalizes solver
      config, and preserves PlanningResult-compatible scheduling coordinates.
"""

from typing import Optional, List
import numpy as np

from data_layer.property_mapping import resolve_property_field

try:
    from data_layer.sqlite_loader import BusinessDataWrapper, save_planning_result
    from .base_adapter import CapabilityAwareAdapterMixin
    from .capabilities import (
        CIRCULAR_SEQUENCE_CAPABILITIES,
        CIRCULAR_SEQUENCE_OBJECTIVE_TERMS,
        ObjectiveTerm,
    )
    from .kernel_bridge import GOCK, ChangeoverType
    from .form_views import unique_process_form_view
except ImportError:  # pragma: no cover - supports direct script execution
    from data_layer.sqlite_loader import BusinessDataWrapper, save_planning_result
    from engine_adapters.base_adapter import CapabilityAwareAdapterMixin
    from engine_adapters.capabilities import (
        CIRCULAR_SEQUENCE_CAPABILITIES,
        CIRCULAR_SEQUENCE_OBJECTIVE_TERMS,
        ObjectiveTerm,
    )
    from engine_adapters.kernel_bridge import GOCK, ChangeoverType
    from engine_adapters.form_views import unique_process_form_view


class CircularSequenceEngine(CapabilityAwareAdapterMixin, GOCK.CircularSequenceEngine):
    """面向循环利用产能的作业排程适配器。

    多数排程关注一轮加工序列内相邻任务的切换；注塑、喷涂等场景还可能
    关注相邻产能循环之间的状态变化。引擎同时支持这两类业务代价，但
    是否启用循环间切换应由场景决定，而不是因为产能会循环使用就默认启用。
    """

    CAPABILITIES = CIRCULAR_SEQUENCE_CAPABILITIES
    OBJECTIVE_TERMS = CIRCULAR_SEQUENCE_OBJECTIVE_TERMS
    ENGINE_NAME = "CircularSequenceEngine"

    def __init__(
            self,
            business_data: BusinessDataWrapper
    ) -> None:
        """Create a scheduling adapter around standardized APS business data."""

        super().__init__(business_data)
        self._init_adapter_state()

    def setup(self, setup_parameters) -> None:
        """配置循环产能排程的基本结构。

        业务含义：
            - ``seq_len``：一轮加工序列可安排的产能位置数量；
            - ``cyc_num``：规划范围内连续安排多少轮产能循环；
            - ``mode``：决定同一产能位置是否允许承载整数数量或仅表示占用。

        产能资源会被循环利用，但 ``cyc_num`` 只描述排程展开多少轮，并不
        自动启用循环间切换代价。是否关注相邻循环之间的状态变化，应通过
        circular changeover 配置单独决定。

        ``setup_parameters`` 结构：

        ``{workcenter_id: {"seq_len": 序列长度, "cyc_num": 循环数, "mode": 变量模式}}``

        GOCK 会基于这些参数为各工作中心建立局部排程结构，并在需求、产能
        与切换约束中使用。``seq_len`` 不超过该工作中心的 ``station_count``。
        """

        super().setup(setup_parameters=setup_parameters)

    def dynamic_objective_terms(self) -> tuple[ObjectiveTerm, ...]:
        """Expose runtime objective materials created by enabled constraints.

        Scheduling recipes may name changeover materials according to business
        semantics, for example ``primary_attribute_changeover`` instead of the
        built-in sample name ``color``. Once ``create_changeover_soft`` has
        created such a material in GOCK, objective_system must be able to route
        either the raw material name or a semantic alias to that exact material.
        """

        materials = getattr(self, "objectives", {}) or {}
        static_materials = {
            term.material for term in self.OBJECTIVE_TERMS
        } | {
            term.name for term in self.OBJECTIVE_TERMS
        }
        specs = {
            "job_bias.by_product.": (
                ("demand_balance.by_product.",),
                "demand_hard",
                "Product-level signed scheduling job-bias material.",
            ),
            "job_bias.by_property.": (
                ("demand_balance.by_property.",),
                "demand_hard",
                "Product-property-level signed scheduling job-bias material.",
            ),
        }
        terms: list[ObjectiveTerm] = []
        for material in sorted(str(name) for name in materials):
            matched = False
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
                matched = True
                break

            if matched or material in static_materials:
                continue

            terms.append(
                ObjectiveTerm(
                    name=material,
                    material=material,
                    source_capability="changeover_soft",
                    description=(
                        "Runtime scheduling changeover material created by "
                        "recipe-defined business-property configuration."
                    ),
                    aliases=self._dynamic_changeover_aliases(material),
                )
            )

        return tuple(terms)

    @staticmethod
    def _dynamic_changeover_aliases(material: str) -> tuple[str, ...]:
        """Return objective-system aliases for recipe-defined changeovers."""

        aliases = {
            f"changeover_{material}",
            f"sequence_changeover.{material}",
        }
        if material.endswith("_changeover"):
            base = material[:-len("_changeover")]
            if base:
                aliases.add(f"changeover_{base}")
                aliases.add(f"sequence_changeover.{base}")
        return tuple(sorted(aliases))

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

    def _create_form(
            self,
            *,
            codes,
            uppers,
            nrows,
            cyc_num,
            vartype,
            weights=None,
            integral=False,
    ):
        """Build a GOCK Form from a process-unique property view.

        Standard data keeps every compatible process-workcenter row. The Form
        embedding must still be one vector per logical process id, so the adapter
        temporarily exposes a deduplicated property view while GOCK constructs
        the Form. Resource compatibility remains in the original business data.
        """

        with unique_process_form_view(self):
            return super()._create_form(
                codes=codes,
                uppers=uppers,
                nrows=nrows,
                cyc_num=cyc_num,
                vartype=vartype,
                weights=weights,
                integral=integral,
            )

    def create_changeover_soft(
            self,
            *,
            workcenter: int=0,
            name: str='',
            mode=ChangeoverType.kChangeoverSequence.value,
            property_name: str,
            field_values: List[int]=None,
            ref_values: np.ndarray=None,
            transition_weights: list[dict]=None,
            default_weight: float=1.0,
            same_weight: float=0.0,
            empty_weight: float=1.0,
            forbidden_transitions: list[dict]=None,
            directed: bool=True,
    ) -> None:
        """创建切换代价目标材料。

        业务语义：
            - sequence：沿完整加工序列，相邻任务发生换模、换色、换料等
              变化时产生的代价，例如 ``A -> A -> B -> C`` 中 A/B、B/C
              之间的横向切换。循环只是结果展示坐标，不会切断加工顺序，
              因此前一循环末位到下一循环首位也属于序列相邻关系。
            - circular：产能完成一轮加工并进入下一轮时，相同产能位置的
              状态发生变化所产生的代价，例如：

              ``循环 1：A  B  C  D``
              ``       ↓  ↓  ↓  ↓``
              ``循环 2：A  C  C  B``

              其中位置 2 和位置 4 发生纵向循环间切换；常见于注塑、喷涂
              和循环输送场景。

        参数：
            workcenter：应用切换代价的工作中心。
            name：供 objective_system 配置权重的目标材料名称。
            mode：切换业务类型；``kChangeoverSequence`` 表示序列内切换，
                ``kChangeoverCircular`` 表示相邻产能循环之间的切换。
            property_name：需要关注的业务属性名称，例如 ``color``、
                ``model``、``mold`` 或 ``container_capacity``。该名称必须已
                在数据映射的 ``property_mappings`` 中定义。
            field_values：参与切换代价计算的属性值范围；未提供时自动从
                标准化业务数据中提取。
            ref_values：排程开始前各产能位置的既有状态，结构为
                ``[[属性值, 数量或权重], ...]``。它用于计算既有状态进入
                第一轮排程时的初始切换代价；``nan`` 表示开始前为空置。
            transition_weights / default_weight / same_weight / empty_weight：
                面向业务偏好的 pair-wise 切换权重接口。当前作为稳定接口
                透传给 GOCK；在 GOCK 内核补齐 pair-wise 材料前，分析层
                会先以 ``interface_ready_solver_pending`` 方式审计。
            forbidden_transitions：禁止切换的接口预留。该能力由 GOCK 内核
                后续补齐，当前 DecisioCore 只负责传递与结果审计。
            directed：是否区分 ``A -> B`` 与 ``B -> A``。

        ``ref_values`` 必须来自现场状态、上一期已执行计划或明确场景输入。
        未提供时不虚构初始状态，也不计算对应的初始切换代价。

        适配器会把 ``property_name`` 自动解析为 GOCK 内部需要的字段索引；
        该索引属于实现细节，不进入公开 recipe 或业务配置。
        """

        # Resolve the business-facing name at the adapter boundary. GOCK
        # still receives its compact field index, but callers never need to
        # know or depend on the standardized table's physical column order.
        field_index, field = resolve_property_field(
            self.business_data, property_name
        )
        if field_values is None:
            field_values = sorted(
                self.business_data.product[field].unique()
            )

        super().create_changeover_soft(
            workcenter=workcenter,
            name=name,
            mode=mode,
            field_index=field_index,
            field_values=field_values,
            ref_values=ref_values,
            transition_weights=transition_weights,
            default_weight=default_weight,
            same_weight=same_weight,
            empty_weight=empty_weight,
            forbidden_transitions=forbidden_transitions,
            directed=directed,
        )

    def create_capacity_hard(
            self,
            *,
            workcenter: int=0
    ) -> None:
        """创建循环产能硬约束。

        DecisionLayer 语义：按 ``cyc_num`` 将局部模型切成多个循环，
        每个循环内已占用工位数不能超过 ``station_count``。
        """

        super().create_capacity_hard(workcenter)

    def create_demand_hard(
            self,
            name: str='job_bias',
            mode: int=3,
            radius: int=-1,
            initial_values: Optional[np.ndarray]=None
    ) -> None:
        """构建需求硬约束，并把 job_bias 作为目标项材料。

        ``mode`` 的语义继承自 GOCK：
        0 表示需求总量可任意增减，
        1 表示不增，
        2 表示不减/产能填充，
        3 表示刚好完成。
        CircularSequenceEngine 默认使用 3，更贴合作业排程的刚性需求。
        """

        super().create_demand_hard(
            name=name, mode=mode, radius=radius,
            initial_values=initial_values
        )

    def create_objective(self, kwargs) -> None:
        """构建目标函数。

        ``kwargs`` is the compiled objective-weight dictionary produced by
        DecisioCore objective-system or production scheduling configuration.

        DecisionLayer 语义：统一流程是计算 ``self.objectives`` 中各目标项
        的加权和，并调用 solver minimize。
        """

        resolved = self.resolve_objective_weights(kwargs)
        super().create_objective(resolved)

    def update_objective_weights(self, weights: dict[str, float]) -> None:
        """Rebuild the GOCK objective from DecisioCore-compiled weights."""

        self.create_objective(weights)

    def create_inventory_hard(self) -> None:
        """库存周转上限约束。

        通过 GOCK 基类入口执行，确保 ``inventory_hard`` 能力被授权
        gate 记录并校验，而不是在 DecisioCore 适配层短路。
        """

        super().create_inventory_hard()

    def run(
            self,
            *,
            history=None,
            config: dict=None
    ):
        """运行求解器。

        DecisionLayer 语义：``history`` 可转换为 solution hints / basis，
        用于热启动；``config`` 是求解配置。适配层会先进行安全归一化，
        再交给 GOCK run。
        """

        solver_config = self.apply_solver_config(config)
        return super().run(history=history, config=solver_config)

    def store_result(
            self, file: str, filter_zero_values: bool=True
    ) -> None:
        """保存 PlanningResult 结果。

        GOCK 语义：CircularSequenceEngine 会在恢复结果时把
        ``value_1`` 写为循环序号，把 ``value_2`` 写为序列位置；这使
        作业计划结果能同时保留循环与序列坐标。
        """

        recodes = super().restore_result(filter_zero_values)
        save_planning_result(file, recodes)

