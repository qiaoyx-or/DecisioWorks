# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

Label = int | str


@dataclass(frozen=True)
class MarginalizationReport:
    """Boundary-control report for marginal-control actions.

    The former matrix-embedding report fields have been removed. The current
    marginal-control layer only reports explicit boundary payloads and metadata,
    which keeps the public shape aligned with Margin / Boundary semantics.
    """

    method: str
    boundary: dict[Label, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "boundary": dict(self.boundary),
            "metadata": dict(self.metadata),
        }


class BoundaryExchange:
    """Compatibility boundary exchange report builder."""

    def freeze(self, boundary: dict[Label, Any]) -> MarginalizationReport:
        return MarginalizationReport(
            method="boundary_control",
            boundary=dict(boundary),
            metadata={"source": "marginal_control.boundary_payload"},
        )


BoundaryControl = BoundaryExchange
