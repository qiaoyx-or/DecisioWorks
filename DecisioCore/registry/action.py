# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Registry that maps standard action types to executable action objects."""

from __future__ import annotations

import threading
from typing import Any, Callable, Type

from audit.auditor import Auditor
from actions.base import IActionBase
from core.types import StandardActionType
from registry.capability import CapabilityRegistry


# ============================================================
# 动作注册中心 (使用装饰器模式)
# 业务层与动作层的桥梁：根据业务编排的动作类型，创建动作实例
# 全局依赖注入（能力中心+审计器），支持多场景/多工厂隔离
# ============================================================
class ActionRegistry:
    """Factory and registry for standard action classes."""

    def __init__(
            self,
            capability_registry: CapabilityRegistry,
            auditor: Auditor | None = None,
            default_config: dict[str, Any] | None = None
    ) -> None:
        # 注册器内保存的是类(Type[IActionBase])而不是通过 lambda 实例化对象，
        # 然后在 create 阶段进行实例化。以此保证在并发场景下，pipeline 中的
        # 每个 action 实例都是干净的，避免了状态残留污染。
        self._registry: dict[StandardActionType, Type[IActionBase]] = {}
        self._lock = threading.Lock()

        # 全局依赖注入：所有动作共享同一能力中心+审计器
        self.cap_reg = capability_registry
        self.auditor = auditor
        self.default_config = default_config or {}

    def register(
            self,
            action_type: StandardActionType
    ) -> Callable[[Type[IActionBase]], Type[IActionBase]]:
        """ 装饰器: 注册动作实现类 """

        def wrapper(cls: Type[IActionBase]) -> Type[IActionBase]:
            with self._lock:
                cls.action_type = action_type
                self._registry[action_type] = cls
            return cls
        return wrapper

    def create(
            self,
            action_type: StandardActionType | str,
            config: dict[str, Any] | None = None
    ) -> IActionBase:
        """
        业务层调用：根据动作类型创建实例
        对应流程：业务编排 → 动作实例化
        """

        normalized = action_type if isinstance(
            action_type, StandardActionType
        ) else StandardActionType(action_type)
        with self._lock:
            cls = self._registry.get(normalized)

        if cls is None:
            raise KeyError(f"Unregistered action: {normalized.value}")

        final_config = {**self.default_config, **(config or {})}

        # 依赖注入: 注入 CapabilityRegistry、Auditor、可选 config，
        # 使 action 内部通过 self.capability_registry.invoke(...) 调用能力
        return cls(self.cap_reg, self.auditor, final_config)
