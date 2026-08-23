# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Runtime-only license display helpers for the public Web API."""

from __future__ import annotations

import datetime as dt
import importlib
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DECISIOCORE_ROOT = ROOT / "DecisioCore"
for path in (ROOT, DECISIOCORE_ROOT):
    value = str(path)
    if value not in sys.path:
        sys.path.insert(0, value)

from authorization_errors import classify_gock_runtime_error, safe_error_detail  # noqa: E402


LICENSE_DISPLAY_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("".join(("Optimization", "Calculus", "Kernel")), "受控优化运行组件"),
    ("GOCK_", "RUNTIME_"),
    ("GOCK 商业内核", "受控优化运行组件"),
    ("GOCK 商业授权文件", "授权文件"),
    ("GOCK 商业包", "受控运行包"),
    ("GOCK 加密包", "受控运行包"),
    ("GOCK policy", "授权策略"),
    ("GOCK LicenseControl", "授权控制"),
    ("GOCK DecisionLayer Engine setup", "受控模型初始化"),
    ("GOCK EngineBase accumulated execution profile", "受控执行画像"),
    ("GOCK license.get_license_summary()", "授权摘要接口"),
    ("license.get_license_summary()", "授权摘要接口"),
    ("GOCK 内部", "受控运行组件"),
    ("GOCK", "受控运行组件"),
    ("PyArmor runtime", "运行时组件"),
    ("pyarmor_runtime", "运行时组件"),
    ("license.rkey", "授权文件"),
)


def _nested_value(data: dict[str, Any], path: tuple[str, ...]) -> Any:
    current: Any = data
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _iso_from_epoch(value: Any) -> str:
    try:
        return dt.datetime.fromtimestamp(int(value), tz=dt.timezone.utc).isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError, OSError):
        return ""


def _display_expires_at(summary: dict[str, Any]) -> str:
    for path in (
        ("valid_until_iso",),
        ("assets", "valid_until_iso"),
        ("expires_at_iso",),
        ("valid_until",),
        ("assets", "valid_until"),
        ("expires_at",),
    ):
        value = _nested_value(summary, path)
        if not value:
            continue
        if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
            return _iso_from_epoch(value)
        return str(value)
    return ""


def public_license_text(value: Any) -> str:
    text = str(value)
    for old, new in LICENSE_DISPLAY_REPLACEMENTS:
        text = text.replace(old, new)
    return text


def read_runtime_license_summary() -> dict[str, Any]:
    """Read the current protected-runtime license without build-time tools."""

    try:
        runtime = importlib.import_module("".join(("Optimization", "Calculus", "Kernel")))
        summary = dict(runtime.get_license_summary())
    except Exception as exc:  # pragma: no cover - depends on packaged runtime
        prompt = classify_gock_runtime_error(exc)
        return {
            "available": False,
            "status": "unavailable",
            "error_code": prompt.code,
            "error_title": public_license_text(prompt.title),
            "error": public_license_text(prompt.message),
            "error_action": public_license_text(prompt.action),
            "raw_error": public_license_text(safe_error_detail(exc)),
            "display_expires_at_iso": "",
        }
    summary["available"] = True
    summary["status"] = "expired" if summary.get("expired") else "active"
    summary["display_expires_at_iso"] = _display_expires_at(summary)
    summary.setdefault("summary_source", "受控运行组件授权摘要接口")
    return summary


def _join_values(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set)):
        return "; ".join(str(item) for item in value)
    if isinstance(value, dict):
        return "; ".join(
            f"{key}={item}"
            for key, item in value.items()
            if item not in (None, "", [], {})
        )
    return str(value)


def runtime_license_summary_rows(summary: dict[str, Any]) -> list[dict[str, Any]]:
    if not summary.get("available"):
        return [
            {
                "field": "license_status",
                "value": public_license_text(summary.get("error_code", "unavailable")),
                "meaning": public_license_text(
                    summary.get("error_title", "当前运行包未提供可读取的授权摘要。")
                ),
            },
            {
                "field": "license_action",
                "value": public_license_text(
                    summary.get("error_action", "请检查授权文件与当前运行环境。")
                ),
                "meaning": "授权异常处理建议",
            },
        ]

    customer = summary.get("customer") or {}
    product = summary.get("product") or {}
    assets = summary.get("assets") or {}
    issuance = assets.get("issuance") or {}
    rows = [
        ("license_id", summary.get("license_id"), "授权编号"),
        ("status", summary.get("status"), "授权运行状态"),
        ("level", summary.get("level"), "授权等级"),
        ("role", summary.get("role"), "授权角色/用途"),
        ("modules", summary.get("modules"), "已开放能力模块"),
        ("customer.name", customer.get("name"), "客户或组织名称"),
        ("product.name", product.get("name"), "授权产品"),
        ("product.version", product.get("version"), "授权产品版本"),
        ("expires_at", summary.get("display_expires_at_iso"), "到期时间"),
        ("issuance.sku_id", issuance.get("sku_id"), "购买/授权规格"),
        ("issuance.order_id", issuance.get("order_id"), "订单编号"),
    ]
    return [
        {
            "field": field,
            "value": public_license_text(_join_values(value)),
            "meaning": meaning,
        }
        for field, value, meaning in rows
        if _join_values(value)
    ]


def runtime_license_support_rows(summary: dict[str, Any]) -> list[dict[str, Any]]:
    if not summary.get("available"):
        reason = public_license_text(
            summary.get("error_title") or summary.get("error") or "当前运行包未提供可读取的授权摘要。"
        )
        return [
            {
                "field": "hardware.hardware_fingerprint",
                "value": "未读取",
                "meaning": f"硬件绑定指纹；当前授权摘要不可用：{reason}",
            },
            {
                "field": "license_error_code",
                "value": public_license_text(summary.get("error_code", "unavailable")),
                "meaning": "稳定授权异常代码",
            },
            {
                "field": "license_error_detail",
                "value": "运行组件不可用或未加载",
                "meaning": "授权摘要不可用原因",
            },
            {"field": "summary_source", "value": "unavailable", "meaning": "授权摘要读取来源"},
        ]

    customer = summary.get("customer") or {}
    hardware = summary.get("hardware") or {}
    assets = summary.get("assets") or {}
    issuance = assets.get("issuance") or {}
    rows = [
        ("customer.type", customer.get("type"), "客户类型"),
        ("issued_at", summary.get("issued_at_iso"), "签发时间"),
        ("hardware.hardware_fingerprint", hardware.get("hardware_fingerprint"), "硬件绑定指纹"),
        ("hardware.fingerprint_algorithm", hardware.get("fingerprint_algorithm"), "硬件指纹算法"),
        (
            "hardware.stable_identifier_counts",
            hardware.get("stable_identifier_counts") or {},
            "硬件稳定标识数量，不展示原始标识",
        ),
        ("hardware.host", hardware.get("host") or {}, "授权请求中的主机信息"),
        ("hardware.platform", hardware.get("platform") or {}, "授权请求中的平台信息"),
        ("assets.issuer", assets.get("issuer"), "授权签发方"),
        ("assets.request_id", assets.get("request_id"), "授权请求编号"),
        ("assets.issued_at_iso", assets.get("issued_at_iso"), "授权文件签发时间"),
        ("assets.valid_from_iso", assets.get("valid_from_iso"), "授权生效时间"),
        ("assets.valid_until_iso", assets.get("valid_until_iso"), "授权有效期截止"),
        ("summary_source", summary.get("summary_source"), "授权摘要读取来源"),
        ("issuance.payment_id", issuance.get("payment_id"), "支付编号"),
        ("issuance.customer_account_id", issuance.get("customer_account_id"), "客户账户编号"),
    ]
    return [
        {
            "field": field,
            "value": public_license_text(_join_values(value)),
            "meaning": meaning,
        }
        for field, value, meaning in rows
        if _join_values(value)
    ]


def refresh_license_mapping(section: dict[str, Any]) -> dict[str, Any]:
    """Refresh build-time license rows while preserving the public matrix."""

    result = deepcopy(section)
    summary = read_runtime_license_summary()
    current_level = summary.get("level", "unavailable") if summary.get("available") else "unavailable"
    expires_at = (
        summary.get("display_expires_at_iso", "未读取")
        if summary.get("available")
        else "未读取"
    )

    for card in result.get("cards", []):
        if card.get("title") == "Current Level":
            card["value"] = current_level
            card["status"] = summary.get("status", "unavailable")
        elif card.get("title") == "Expires":
            card["value"] = expires_at or "长期有效"

    replacement_rows = {
        "当前授权摘要": runtime_license_summary_rows(summary),
        "授权技术支持信息": runtime_license_support_rows(summary),
    }
    for table in result.get("tables", []):
        title = table.get("title")
        if title in replacement_rows:
            table["rows"] = replacement_rows[title]
    return result
