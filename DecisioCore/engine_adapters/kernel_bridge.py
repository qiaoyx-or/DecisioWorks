# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Compatibility bridge between DecisioCore and GOCK.

The original DecisionLayer modules rely on direct imports from the GOCK package
and several legacy enums. This bridge centralizes those imports so DecisioCore
capabilities can depend on ``engine_adapters`` instead of reaching into
``OptimizationCalculusKernel`` internals directly.

Only low-level adapter modules should import this bridge. Standard actions,
objective-system code, marginal-control code, and recipes should depend on the
facade/protocol exports from ``engine_adapters`` rather than importing GOCK or
solver internals.
"""

from enum import Enum
from pathlib import Path
import sys
from typing import Any

import pandas as pd

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DECISIOCORE_ROOT = Path(__file__).resolve().parents[1]
for path in (WORKSPACE_ROOT, DECISIOCORE_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from authorization_errors import (  # noqa: E402
    GOCKAuthorizationPrompt,
    GOCKRuntimeAuthorizationError,
    classify_gock_runtime_error,
    normalize_gock_runtime_error,
)


class GOCKModuleProxy:
    """Proxy GOCK lazy exports and normalize PyArmor/rkey failures.

    GOCK public classes are lazily imported from ``OptimizationCalculusKernel``.
    In encrypted customer packages the rkey failure can happen either when the
    package is imported or when attributes such as ``WorkshopEngine`` are first
    accessed. The proxy keeps both failure points on the same prompt path.
    """

    def __init__(self, module: Any):
        self._module = module

    def __getattr__(self, name: str) -> Any:
        try:
            return getattr(self._module, name)
        except AttributeError:
            raise
        except GOCKRuntimeAuthorizationError:
            raise
        except Exception as exc:
            raise normalize_gock_runtime_error(exc) from None

    def __repr__(self) -> str:
        return f"GOCKModuleProxy({self._module!r})"


try:
    import OptimizationCalculusKernel as _gock_module
except Exception as exc:  # pragma: no cover - depends on encrypted package state
    raise normalize_gock_runtime_error(exc) from None

GOCK = GOCKModuleProxy(_gock_module)


def read_config(file: str = 'conf.ini') -> dict:
    """Read a legacy GOCK ``conf.ini``-style configuration file."""

    from configparser import ConfigParser
    cfg = ConfigParser()
    cfg.read(file, encoding='utf-8')
    return cfg


def display_with_style(data: pd.DataFrame) -> None:
    """Print a DataFrame using the legacy DecisionLayer display defaults."""

    pd.set_eng_float_format(accuracy=4, use_eng_prefix=True)
    with pd.option_context(
            'display.max_rows', None,
            'display.max_columns', None,
            'display.width', 1000,
            'display.precision', 1,
            'display.html.table_schema', True,
            'display.colheader_justify', 'right'):
        print(data)


class VaribleType(Enum):
    """ 模型的变量类型 """

    kVaribleTypeInteger = 1     # 整型变量
    kVaribleTypeBoolean = 2     # 0-1变量
    kVaribleTypeNum = 3         # 连续变量


class ChangeoverType(Enum):
    """切换代价的业务边界。"""

    # 相邻产能循环之间，对应产能位置状态变化产生的代价。
    kChangeoverCircular = 1
    # 同一轮加工序列内，相邻任务变化产生的代价。
    kChangeoverSequence = 2


class ConstraintMode(Enum):
    """ 约束的模式：用于标记硬约束或软约束 """

    kConstraintHard = 1         # 硬约束, 默认模式
    kConstraintSoft = 2         # 软约束
