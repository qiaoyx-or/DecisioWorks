# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Impact summaries for planning-system reports."""

from __future__ import annotations

from collections import Counter
from typing import Any, Iterable

from .models import PlanBias, PlanSignal


def summarize_bias_impact(
        biases: Iterable[PlanBias],
        signals: Iterable[PlanSignal] = (),
) -> dict[str, Any]:
    """Return JSON-safe counts for web cards and audit records."""

    normalized_biases = [PlanBias.from_config(bias) for bias in biases]
    normalized_signals = [
        signal if isinstance(signal, PlanSignal) else PlanSignal(**signal)
        for signal in signals
    ]
    severity_counts = Counter(bias.severity.value for bias in normalized_biases)
    bias_type_counts = Counter(bias.bias_type.value for bias in normalized_biases)
    target_counts = Counter(signal.target_node.value for signal in normalized_signals)

    return {
        "schema": "DecisioCore.planning_system.impact.v1",
        "bias_count": len(normalized_biases),
        "signal_count": len(normalized_signals),
        "severity_counts": dict(sorted(severity_counts.items())),
        "bias_type_counts": dict(sorted(bias_type_counts.items())),
        "target_node_counts": dict(sorted(target_counts.items())),
        "has_critical_bias": any(
            bias.severity.value == "critical"
            for bias in normalized_biases
        ),
    }
