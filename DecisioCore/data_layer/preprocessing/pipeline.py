# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Configuration normalization and execution for data preprocessing."""

from __future__ import annotations

from typing import Any

from .handlers import register_builtin_preprocessors
from .registry import PreprocessorRegistry


DEFAULT_LEGACY_CIRCULAR_HANDLERS = [
    "normalize_capacity_integer_fields",
    "validate_batch_productivity_multiple",
    "validate_demand_batch_multiple",
]
VALID_FAILURE_POLICIES = {"error", "warn", "skip"}


def normalize_preprocess_config(config: Any) -> dict[str, Any]:
    """Normalize disabled, legacy boolean, list, or mapping configuration."""

    if config in (None, False):
        return {
            "enabled": False,
            "handlers": [],
            "failure_policy": "error",
        }
    if config is True:
        return {
            "enabled": True,
            "handlers": list(DEFAULT_LEGACY_CIRCULAR_HANDLERS),
            "failure_policy": "error",
        }
    if isinstance(config, list):
        return {
            "enabled": True,
            "handlers": list(config),
            "failure_policy": "error",
        }
    if not isinstance(config, dict):
        raise TypeError("preprocess config must be bool, list, mapping, or null")

    normalized = dict(config)
    normalized["enabled"] = bool(normalized.get("enabled", True))
    normalized["handlers"] = list(normalized.get("handlers", []) or [])
    failure_policy = str(normalized.get("failure_policy", "error")).lower()
    if failure_policy not in VALID_FAILURE_POLICIES:
        raise ValueError(
            f"unsupported preprocess failure_policy: {failure_policy}"
        )
    normalized["failure_policy"] = failure_policy
    return normalized


def run_preprocessing_pipeline(
    data: Any,
    config: Any = None,
    *,
    registry: PreprocessorRegistry | None = None,
) -> tuple[Any, dict[str, Any]]:
    """Run configured preprocessors and return transformed data plus report."""

    normalized = normalize_preprocess_config(config)
    report = {
        "enabled": normalized["enabled"],
        "status": "disabled" if not normalized["enabled"] else "ok",
        "failure_policy": normalized["failure_policy"],
        "handlers": [],
    }
    if not normalized["enabled"]:
        return data, report

    active_registry = registry or PreprocessorRegistry()
    if registry is None:
        register_builtin_preprocessors(active_registry)

    current = data
    for item in normalized["handlers"]:
        spec = {"name": item} if isinstance(item, str) else dict(item)
        name = str(spec.pop("name", "")).strip()
        if not name:
            raise ValueError("preprocess handler name is required")
        enabled = bool(spec.pop("enabled", True))
        handler_report = {"name": name, "status": "ok"}
        if not enabled:
            handler_report["status"] = "disabled"
            report["handlers"].append(handler_report)
            continue
        params = dict(spec.pop("params", {}) or {})
        params.update(spec)
        try:
            result = active_registry.resolve(name)(current, params)
            if result is not None:
                current = result
        except Exception as exc:
            handler_report.update({
                "status": "failed",
                "error": str(exc),
                "error_type": type(exc).__name__,
            })
            report["handlers"].append(handler_report)
            report["status"] = "failed"
            if normalized["failure_policy"] == "error":
                raise
            continue
        report["handlers"].append(handler_report)

    if report["status"] == "failed" and normalized["failure_policy"] == "warn":
        report["status"] = "warning"
    if report["status"] == "failed" and normalized["failure_policy"] == "skip":
        report["status"] = "skipped_failures"
    return current, report
