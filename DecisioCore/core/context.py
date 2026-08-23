# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""
Decision context object that carries inputs, derived data,
constraints, objective, and outputs.
"""

from __future__ import annotations

import time
import uuid
from copy import copy, deepcopy
from dataclasses import dataclass, field
from typing import Any


@dataclass
class DecisionContext:
    """ Data bus shared by business orchestration, actions, and capabilities.

    Attributes:
        request_id (str): 全局唯一请求标识，用于追踪与事务合并。
        inputs (dict): 原始输入数据（只读语义，Handler 不应直接覆盖）。
        derived (dict): 各 Handler 派生的数据（支持并行写入，合并策略见 ExecutionEngine）。
        constraints (dict): 解析后的约束集合（例如容量 capacity, 时间窗 time windows）。
        objective (dict): 结构化目标模型描述。
        solutions (list[dict]): 候选解列表，每个解包含完整的元数据。
        best_solution (dict): 最终选中的全局最优解。
        disturbances (list[dict]): 识别到的产线实时扰动事件列表。
        metadata (dict): 运行时元数据（包含详细日志、时间戳、分布式 Trace）。
        history (list[dict]): 节点执行历史履历，用于系统合规审计。

    Contract Provisions:
        - **inputs**: 外部数据源注入后严格只读。若需变更，必须写入 `derived` 或通过显式事务合并。
        - **derived**: 并行节点写入的首选缓冲区，由统一合并器负责将其增量合并回主 Context。
        - **solutions**: 允许各 Handler 追加局部解，合并器在框架层负责冲突去重与分级合并策略。
        - **metadata**: 强制记录每个 Action 的执行耗时、版本、Handler 标识与底层 Metrics，支撑全链路追踪。

    Note:
        - 贯穿 "业务 → 动作 → 能力" 全流程的核心数据对象
"""

    request_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    inputs: dict[str, Any] = field(default_factory=dict)
    derived: dict[str, Any] = field(default_factory=dict)
    constraints: dict[str, Any] = field(default_factory=dict)
    objective: dict[str, Any] | None = None
    solutions: list[dict[str, Any]] = field(default_factory=list)
    best_solution: dict[str, Any] | None = None
    disturbances: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(
        default_factory=lambda: {"created_at": time.time()}
    )
    history: list[str] = field(default_factory=list)

    def clone(self, *, deep: bool = False) -> "DecisionContext":
        copier = deepcopy if deep else copy
        new_ctx = DecisionContext(
            request_id=self.request_id,
            objective=copier(self.objective),
            best_solution=copier(self.best_solution),
            metadata=copier(self.metadata),
        )
        new_ctx.inputs = copier(self.inputs)
        new_ctx.derived = copier(self.derived)
        new_ctx.constraints = copier(self.constraints)
        new_ctx.solutions = copier(self.solutions)
        new_ctx.disturbances = copier(self.disturbances)
        new_ctx.history = copier(self.history)
        return new_ctx

    def lightweight_clone(self) -> "DecisionContext":
        """轻量级上下文克隆。

        替代传统的深拷贝（deepcopy），避免大数据对象（如原始输入、大矩阵约束）在复制时
        带来的内存暴涨与性能损耗。在 Pipeline 中的每个 Action 执行前强制调用此方法，
        以确保并发或串行节点之间的上下文隔离。

        此机制是支撑分支决策（What-If 模拟分析）与增量事务合并的核心底层设计。它在
        保留原始数据（inputs）只读引用的同时，为派生数据（derived）开辟新的隔离缓冲区。

        Returns:
            DecisionContext: 一个全新的、外壳隔离但保留大数据对象只读引用的上下文对象。

        Notes:
            - 克隆后的上下文修改必须严格限制在 `derived` 域或局部变量中。
            - 绝对禁止直接修改克隆后对象的 `inputs` 引用地址，否则将破坏只读语义契约。
        """

        return self.clone(deep=False)
