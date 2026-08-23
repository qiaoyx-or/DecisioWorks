# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Safe solver-configuration helpers for GOCK engine adapters.

GOCK DecisionLayer ``EngineBase.run`` accepts solver config and documents it as
solver configuration information.

The adapter layer keeps that external surface small and safe so business callers
cannot pass arbitrary third-party solver internals through DecisioCore.

The intent is not to hide every solver option forever; it is to make new options
explicit adapter contracts. Unknown keys are preserved under
``_ignored_solver_config`` for auditability instead of being forwarded silently.
"""

from __future__ import annotations

from typing import Any

_ALLOWED_SOLVER_KEYS = {
    "time_limit",
    "time_limit_seconds",
    "max_solve_seconds",
    "threads",
    "num_threads",
    "max_threads",
    "solver",
    "solver_type",
    "enable_output",
    "warm_start",
}

_SOLVER_TYPE_ALIASES = {
    "default": "default",
    "or_tools": "ortools",
    "or-tools": "ortools",
    "mathopt": "ortools",
    "math_opt": "ortools",
    "cp-sat": "cp_sat",
    "cpsat": "cp_sat",
    "cp_sat": "cp_sat",
    "sat": "cp_sat",
    "scip": "gscip",
    "gscip": "gscip",
    "highs": "highs",
    "glop": "glop",
    "pdlp": "pdlp",
    "glpk": "glpk",
    "gurobi": "gurobi",
    "osqp": "osqp",
    "ecos": "ecos",
    "scs": "scs",
    "santorini": "santorini",
}


def normalize_solver_config(config: dict[str, Any] | None) -> dict[str, Any]:
    """Return a conservative solver config accepted by adapter callers.

    Public callers may use friendly aliases such as ``cp-sat`` or ``scip``.
    The adapter normalizes them to GOCK profile names and forwards only
    JSON-safe scalar values. Direct solver objects, callbacks, raw hints, and
    native MathOpt parameter objects remain blocked surfaces.
    """

    if not config:
        return {}

    normalized: dict[str, Any] = {}
    ignored: dict[str, Any] = {}
    for key, value in dict(config).items():
        key = str(key)
        if key not in _ALLOWED_SOLVER_KEYS:
            ignored[key] = value
            continue

        if key in {"time_limit", "time_limit_seconds", "max_solve_seconds"}:
            normalized["time_limit"] = int(value)
        elif key in {"threads", "num_threads", "max_threads"}:
            normalized["threads"] = int(value)
        elif key in {"solver", "solver_type"}:
            normalized["solver_type"] = _normalize_solver_type(value)
        elif key in {"enable_output", "warm_start"}:
            normalized[key] = _as_bool(value)
        else:
            normalized[key] = value

    if ignored:
        normalized["_ignored_solver_config"] = ignored

    return normalized


def supported_solver_types() -> tuple[str, ...]:
    return tuple(dict.fromkeys(_SOLVER_TYPE_ALIASES.values()))


def _normalize_solver_type(value: Any) -> str:
    solver_type = str(value).strip().lower().replace(" ", "_")
    return _SOLVER_TYPE_ALIASES.get(solver_type, solver_type)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value

    if value is None:
        return False

    return str(value).strip().lower() in {"1", "true", "yes", "on"}
