# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Registry that orders and invokes capability handlers for each standard action."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from audit.logging import logger
from authorization_errors import match_gock_runtime_error, safe_error_detail
from core.context import DecisionContext
from core.exceptions import (
    CapabilityInvokeError,
    CapabilityNotFoundError
)
from core.result import ActionResult
from core.types import StandardActionType

CapabilityParams = dict[str, Any]
CapabilityHandler = Callable[
    [DecisionContext, CapabilityParams],
    DecisionContext | ActionResult
]


@dataclass
class CapabilityEntry:
    name: str                   # 能力唯一标识
    version: str                # 能力版本
    factory: Callable[[], CapabilityHandler]  # 能力实例化工厂
    priority: int = 0                         # 调用优先级
    tags: dict[str, str] = field(default_factory=dict)  # 业务/技术标签
    singleton: bool = True                              # 单利模式(重型求解器专用)
    enabled: bool = True        # 启用状态
    id: str = field(default_factory=lambda: str(uuid.uuid4()))  # 唯一ID

    _instance: CapabilityHandler | None = field(
        default=None, init=False, repr=False
    )
    _lock: threading.Lock = field(
        default_factory=threading.Lock, init=False, repr=False
    )

    def get_handler(self) -> CapabilityHandler:
        """
        双检锁单例获取能力实现
        动作层运行时按需调用，避免重复创建重型对象
        """

        if not self.singleton:
            return self.factory()
        if self._instance is None:
            with self._lock:
                if self._instance is None:
                    self._instance = self.factory()
                    logger.info(
                        "Capability initialized: %s@%s",
                        self.name,
                        self.version
                    )
        return self._instance


class CapabilityRegistry:
    """
    Capability registry with priority resolution and legacy handler registration.
    """

    def __init__(self) -> None:
        self._map: dict[str, list[CapabilityEntry]] = {}
        self._lock = threading.RLock()

    @staticmethod
    def normalize_name(name: str | StandardActionType) -> str:
        return name.value if isinstance(
            name, StandardActionType
        ) else str(name)

    def register(
            self,
            name: str | StandardActionType,
            entry: CapabilityEntry
    ) -> None:
        """ 注册能力实现，按优先级排序 """

        key = self.normalize_name(name)
        with self._lock:
            entries = self._map.setdefault(key, [])
            entries.append(entry)
            entries.sort(key=lambda item: -item.priority)

    def register_handler(
            self,
            name: str | StandardActionType,
            handler: Callable[..., DecisionContext | ActionResult],
            *,
            priority: int = 0,
            version: str = "v1.0",
            singleton: bool = True, tags: dict[str, str] | None = None
    ) -> CapabilityEntry:
        key = self.normalize_name(name)

        def factory() -> CapabilityHandler:
            def wrapped(
                    ctx: DecisionContext,
                    params: CapabilityParams
            ) -> DecisionContext | ActionResult:
                try:
                    return handler(ctx, params)
                except TypeError:
                    return handler(ctx)

            return wrapped

        entry = CapabilityEntry(
            key,
            version,
            factory,
            priority=priority,
            tags=tags or {},
            singleton=singleton
        )
        self.register(key, entry)

        return entry

    def resolve(
            self,
            name: str | StandardActionType,
            selector: Callable[
                [list[CapabilityEntry]], CapabilityEntry
            ] | None = None
    ) -> CapabilityEntry:
        """ 按策略选择可用能力，支持自定义选择器/降级逻辑 """

        key = self.normalize_name(name)
        with self._lock:
            entries = [
                entry for entry in self._map.get(key, []) if entry.enabled
            ]
            if not entries:
                raise CapabilityNotFoundError(
                    f"No enabled capability found: {key}"
                )
            return selector(entries) if selector else entries[0]

    def invoke(
            self,
            name: str | StandardActionType,
            context: DecisionContext,
            params: CapabilityParams | None = None
    ) -> tuple[ActionResult, CapabilityEntry]:
        """
        能力层标准调用入口
        动作层唯一调用能力的方式，强制返回上下文，保证数据流转一致性
        """

        entry = self.resolve(name)
        handler = entry.get_handler()
        try:
            raw = handler(context, params or {})
        except Exception as exc:
            if match_gock_runtime_error(exc):
                raise CapabilityInvokeError(safe_error_detail(exc)) from exc
            raise CapabilityInvokeError(
                f"Capability invocation failed: {entry.name}"
            ) from exc

        if isinstance(raw, ActionResult):
            return raw, entry

        if isinstance(raw, DecisionContext):
            return ActionResult.ok(raw), entry

        raise CapabilityInvokeError(
            f"Capability {entry.name} must return DecisionContext or ActionResult"
        )
