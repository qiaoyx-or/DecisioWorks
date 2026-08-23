# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Report builders for planning-system linkage."""

from __future__ import annotations

from typing import Any, Mapping

from .feedback import feedback_from_planning_report
from .impact import summarize_bias_impact
from .models import PlanLinkageReport
from .router import PlanningSystemRouter


def build_linkage_report_from_planning_report(
        planning_report: Mapping[str, Any],
        *,
        report_id: str = "planning_system.linkage_report",
        metadata: Mapping[str, Any] | None = None,
) -> PlanLinkageReport:
    """Create a complete planning-system linkage report from MPS analysis."""

    feedback = feedback_from_planning_report(
        planning_report,
        metadata=metadata,
    )
    router = PlanningSystemRouter()
    return router.build_report(
        feedback,
        report_id=report_id,
        metadata=dict(metadata or {}),
    )


def linkage_report_to_dict(report: PlanLinkageReport) -> dict[str, Any]:
    """Serialize a report and attach compact impact metrics."""

    payload = report.to_dict()
    payload["schema"] = "DecisioCore.planning_system.linkage_report.v1"
    payload["impact"] = summarize_bias_impact(
        report.incoming_biases,
        report.generated_signals,
    )
    return payload
