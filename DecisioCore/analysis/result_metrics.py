# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Public aliases for production result analysis classes."""

try:
    from .result_analysis import (
        ResultAnanlysis,
        PlanningResultAnanlysis,
        SchedulingResultAnanlysis,
    )
except ImportError:  # pragma: no cover - direct script support
    from result_analysis import (
        ResultAnanlysis,
        PlanningResultAnanlysis,
        SchedulingResultAnanlysis,
    )

ResultAnalysis = ResultAnanlysis
PlanningResultAnalysis = PlanningResultAnanlysis
SchedulingResultAnalysis = SchedulingResultAnanlysis

__all__ = [
    "ResultAnalysis",
    "PlanningResultAnalysis",
    "SchedulingResultAnalysis",
    "ResultAnanlysis",
    "PlanningResultAnanlysis",
    "SchedulingResultAnanlysis",
]
