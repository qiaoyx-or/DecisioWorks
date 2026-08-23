# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Local API for the DecisioWorks capability demo console."""

from __future__ import annotations

import argparse
import contextlib
import ipaddress
import importlib.util
import io
import json
import os
import sqlite3
import subprocess
import sys
import time
import uuid
import warnings
from copy import deepcopy
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = Path(__file__).resolve().parent
BUNDLE_PATH = WEB_ROOT / "data" / "dataset_bundle.json"
SCENARIO_CATALOG_PATH = WEB_ROOT / "scenario_lab" / "data" / "catalog.json"
DECISIOCORE_ROOT = ROOT / "DecisioCore"
EXAMPLES_ROOT = DECISIOCORE_ROOT / "examples"
RUNNABLE_STATUSES = {"demo_ready", "solver_ready"}
RUNNABLE_DEMO_SCRIPTS = {
    "DecisioCore/examples/planning_system_release_scheduling_chain_demo.py",
    "DecisioCore/examples/planning_system_automotive_release_scheduling_chain_demo.py",
    "DecisioCore/examples/planning_system_second_cycle_release_demo.py",
}
MAX_RUN_TIMEOUT_SECONDS = 7260
MAX_REQUEST_BODY_BYTES = 64 * 1024
MAX_SCENARIO_TABLE_PAGE_SIZE = 200
RESEARCH_TIME_VALIDATION_ERROR = "research license time validation failed"
RESEARCH_TIME_VALIDATION_RETRIES = 2
RESEARCH_TIME_VALIDATION_RETRY_DELAY_SECONDS = 1.5

EXECUTION_PROFILE_LIMITS = {
    "research": {
        "label": "研究版",
        "solver_time_limit": 300,
        "solver_threads": 10,
        "run_timeout_seconds": 360,
    },
    "basic": {
        "label": "商业基础版",
        "solver_time_limit": 1800,
        "solver_threads": 8,
        "run_timeout_seconds": 1860,
    },
    "professional": {
        "label": "商业专业版",
        "solver_time_limit": 1800,
        "solver_threads": 8,
        "run_timeout_seconds": 1860,
    },
    "enterprise": {
        "label": "商业企业版",
        "solver_time_limit": 7200,
        "solver_threads": 32,
        "run_timeout_seconds": 7260,
    },
    "platform": {
        "label": "商业平台版",
        "solver_time_limit": 7200,
        "solver_threads": 32,
        "run_timeout_seconds": 7260,
    },
}


class DemoApiError(ValueError):
    """Expected API failure with a stable public error contract."""

    def __init__(
        self,
        code: str,
        message: str,
        status: HTTPStatus = HTTPStatus.BAD_REQUEST,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


RUNTIME_ERROR_MESSAGES = {
    "RUNTIME_LICENSE_MISSING": "未检测到有效商业授权，请导入授权文件后重试。",
    "RUNTIME_LICENSE_EXPIRED": "当前商业授权已过期，请更新授权文件后重试。",
    "RUNTIME_LICENSE_HARDWARE_MISMATCH": "当前授权与本机硬件不匹配，请重新采集授权申请信息。",
    "RUNTIME_IMPORT_FAILED": "运行组件加载失败，请检查发行文件与运行环境是否完整。",
    "RUNTIME_RESPONSE_INVALID": "运行组件返回了无法识别的结果，请联系发行方并提供诊断编号。",
    "RUNTIME_EXECUTION_FAILED": "运行未完成，请检查授权、运行组件和场景配置。",
}


def diagnostic_id() -> str:
    return uuid.uuid4().hex[:16]


def api_error_payload(
    code: str,
    message: str,
    *,
    identifier: str | None = None,
) -> dict[str, Any]:
    return {
        "status": "error",
        "error_code": code,
        "error": message,
        "diagnostic_id": identifier or diagnostic_id(),
    }


def runtime_error_code(*values: Any) -> str:
    text = "\n".join(
        json.dumps(value, ensure_ascii=False, default=str)
        if isinstance(value, (dict, list, tuple))
        else str(value or "")
        for value in values
    ).lower()
    markers = (
        ("runtime_license_missing", "RUNTIME_LICENSE_MISSING"),
        ("license file is missing", "RUNTIME_LICENSE_MISSING"),
        ("runtime_license_expired", "RUNTIME_LICENSE_EXPIRED"),
        ("license expired", "RUNTIME_LICENSE_EXPIRED"),
        ("license hardware fingerprint mismatch", "RUNTIME_LICENSE_HARDWARE_MISMATCH"),
        ("runtime_license_hardware_mismatch", "RUNTIME_LICENSE_HARDWARE_MISMATCH"),
        ("runtime_import_failed", "RUNTIME_IMPORT_FAILED"),
        ("受控优化运行组件加载失败", "RUNTIME_IMPORT_FAILED"),
    )
    for marker, code in markers:
        if marker in text:
            return code
    return "RUNTIME_EXECUTION_FAILED"


def sanitized_runtime_failure(*values: Any) -> dict[str, Any]:
    code = runtime_error_code(*values)
    existing = next(
        (
            str(value.get("diagnostic_id"))
            for value in values
            if isinstance(value, dict) and value.get("diagnostic_id")
        ),
        None,
    )
    return api_error_payload(code, RUNTIME_ERROR_MESSAGES[code], identifier=existing)


def ensure_decisiocore_import_path() -> None:
    for path in (WEB_ROOT, DECISIOCORE_ROOT, EXAMPLES_ROOT, ROOT):
        value = str(path)
        if value not in sys.path:
            sys.path.insert(0, value)


def json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(item) for item in value]
    if hasattr(value, "tolist"):
        try:
            return json_safe(value.tolist())
        except Exception:
            return str(value)
    if hasattr(value, "item"):
        try:
            return json_safe(value.item())
        except Exception:
            return str(value)
    return str(value)


def load_bundle() -> dict[str, Any]:
    if not BUNDLE_PATH.exists():
        raise FileNotFoundError("dataset_bundle.json not found; run python3 web_cockpit/tools/build_bundle.py first")
    return json.loads(BUNDLE_PATH.read_text(encoding="utf-8"))


def load_scenario_catalog() -> dict[str, Any]:
    if not SCENARIO_CATALOG_PATH.exists():
        raise FileNotFoundError(
            "scenario_lab/data/catalog.json not found; run python3 web_cockpit/tools/build_scenario_lab.py first"
        )
    return json.loads(SCENARIO_CATALOG_PATH.read_text(encoding="utf-8"))


def resolve_scenario_database(scenario: dict[str, Any]) -> Path:
    source = Path(str(scenario.get("dataset_summary", {}).get("source") or ""))
    if not source.parts or source.is_absolute() or ".." in source.parts:
        raise ValueError("scenario database source is invalid")

    source_parts = list(source.parts)
    if source_parts and source_parts[0] == "DataSets":
        source_parts = source_parts[1:]
    encoded_parent = "__".join(source_parts[:-1])
    research_root = ROOT / "research_evidence" / "original_data"
    candidates = [
        ROOT / source,
        research_root / encoded_parent / source.name,
        research_root / source.parent.name / source.name,
    ]
    allowed_roots = [
        (ROOT / "DataSets").resolve(),
        research_root.resolve(),
    ]
    for candidate in candidates:
        resolved = candidate.resolve()
        if any(resolved.is_relative_to(root) for root in allowed_roots) and resolved.is_file():
            return resolved
    raise FileNotFoundError(f"scenario database not found for {scenario.get('id', '')}")


def load_scenario_table_page(
    scenario_id: str,
    table_name: str,
    offset: int = 0,
    limit: int = 50,
) -> dict[str, Any]:
    if offset < 0:
        raise ValueError("offset must be zero or greater")
    if limit < 1 or limit > MAX_SCENARIO_TABLE_PAGE_SIZE:
        raise ValueError(f"limit must be between 1 and {MAX_SCENARIO_TABLE_PAGE_SIZE}")

    catalog = load_scenario_catalog()
    scenario = next(
        (item for item in catalog.get("scenarios", []) if item.get("id") == scenario_id),
        None,
    )
    if scenario is None:
        raise ValueError("unknown scenario")
    table_metadata = scenario.get("tables", {}).get(table_name)
    if not isinstance(table_metadata, dict) or table_name == "planning_result":
        raise ValueError("table is not available for paged reading")

    database = resolve_scenario_database(scenario)
    with sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True) as connection:
        existing = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if table_name not in existing:
            raise ValueError("table is not present in scenario database")
        columns = [
            row[1]
            for row in connection.execute(f'PRAGMA table_info("{table_name}")')
        ]
        count = connection.execute(f'SELECT COUNT(*) FROM "{table_name}"').fetchone()[0]
        cursor = connection.execute(
            f'SELECT * FROM "{table_name}" ORDER BY rowid LIMIT ? OFFSET ?',
            (limit, offset),
        )
        rows = [
            {column: json_safe(value) for column, value in zip(columns, row)}
            for row in cursor.fetchall()
        ]
    return {
        "status": "ok",
        "scenario_id": scenario_id,
        "table": table_name,
        "offset": offset,
        "limit": limit,
        "count": count,
        "columns": columns,
        "rows": rows,
    }


def load_license_request_module():
    spec = importlib.util.spec_from_file_location(
        "web_cockpit_license_request",
        WEB_ROOT / "license_request.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load web_cockpit/license_request.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def license_request_schema_payload() -> dict[str, Any]:
    module = load_license_request_module()
    return {
        "status": "ok",
        "source": "local_customer_collector",
        "options": module.request_options(),
    }


def collect_license_request_payload(options: dict[str, Any]) -> dict[str, Any]:
    module = load_license_request_module()
    request = module.build_license_request(options)
    return {
        "status": "ok",
        "source": "local_customer_collector",
        "download_name": "license_request.json",
        "license_request": request,
    }


def is_trusted_same_origin(origin: str | None, host: str | None) -> bool:
    """Accept CLI requests without Origin and same-origin browser requests."""

    if not origin:
        return True
    parsed = urlparse(origin)
    return parsed.scheme in {"http", "https"} and parsed.netloc.lower() == str(host or "").lower()


def is_loopback_address(address: str) -> bool:
    try:
        return ipaddress.ip_address(address).is_loopback
    except ValueError:
        return address.lower() == "localhost"


def allow_local_proxy_requests() -> bool:
    """Allow an explicitly configured local container proxy to reach local-only APIs."""

    return os.environ.get("DECISIOWORKS_TRUST_LOCAL_PROXY", "").strip() == "1"


def is_loopback_host_header(host: str | None) -> bool:
    hostname = urlparse(f"//{host or ''}").hostname or ""
    return is_loopback_address(hostname)


def health_payload() -> dict[str, str]:
    """Return a public health response without exposing installation paths."""

    return {"status": "ok", "service": "demo_console_api"}


def runtime_license_mapping_payload() -> dict[str, Any]:
    """Read the current protected-runtime license summary at request time.

    The static bundle records a build-time snapshot. This endpoint lets the
    demo cockpit refresh the license display after a runtime key is replaced.
    """

    ensure_decisiocore_import_path()
    from runtime_license import refresh_license_mapping

    bundle = load_bundle()
    license_mapping = next(
        (
            section
            for section in bundle.get("site_sections", [])
            if section.get("id") == "license_mapping"
        ),
        None,
    )
    if not isinstance(license_mapping, dict):
        raise RuntimeError("dataset bundle does not contain license_mapping")
    return {
        "status": "ok",
        "source": "runtime_api",
        "license_mapping": refresh_license_mapping(license_mapping),
    }


def demo_console_section(bundle: dict[str, Any]) -> dict[str, Any]:
    for item in bundle.get("site_sections", []):
        if item.get("id") == "demo_console":
            return item
    return {"id": "demo_console", "tables": []}


def demo_console_tables(bundle: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {table.get("title", ""): table for table in demo_console_section(bundle).get("tables", [])}


def row_uses_runtime_script(row: dict[str, Any]) -> bool:
    """Return whether a console row is backed by a standalone demo script."""

    recipe = str(row.get("recipe") or "")
    demo = str(row.get("demo") or "")
    return not recipe.endswith((".yaml", ".yml")) and demo in RUNNABLE_DEMO_SCRIPTS


def row_data_source_exists(row: dict[str, Any]) -> bool:
    """Check ordinary file-backed demo data without blocking research datasets."""

    source = str(row.get("data_source") or "").strip()
    if not source:
        return False
    return (ROOT / source).exists()


def is_runnable_row(row: dict[str, Any]) -> bool:
    if str(row.get("status") or "") not in RUNNABLE_STATUSES:
        return False
    recipe = str(row.get("recipe") or "")
    if recipe.endswith((".yaml", ".yml")):
        return True
    if row_uses_runtime_script(row):
        return row_data_source_exists(row)
    return False


def read_release_manifest() -> dict[str, Any]:
    path = ROOT / "release_manifest.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def execution_profile() -> dict[str, Any]:
    manifest = read_release_manifest()
    edition = str(manifest.get("edition") or "").strip().lower()
    if edition == "research" or (ROOT / "research_evidence" / "original_data").is_dir():
        key = "research"
    else:
        level = ""
        try:
            ensure_decisiocore_import_path()
            from runtime_license import read_runtime_license_summary

            summary = read_runtime_license_summary()
            level = str(
                summary.get("level") or summary.get("license_level") or ""
            ).strip().lower()
        except Exception:
            level = ""
        if level not in {"basic", "professional", "enterprise", "platform"}:
            return {
                "key": "unlicensed",
                "label": "未授权",
                "licensed": False,
                **{
                    name: value
                    for name, value in EXECUTION_PROFILE_LIMITS["basic"].items()
                    if name != "label"
                },
            }
        key = level
    return {"key": key, "licensed": True, **EXECUTION_PROFILE_LIMITS[key]}


def recipe_defaults_for_row(row: dict[str, Any]) -> dict[str, Any]:
    recipe = str(row.get("recipe") or "")
    if not recipe.endswith((".yaml", ".yml")):
        return {}
    try:
        ensure_decisiocore_import_path()
        from recipe_loader import load_recipe

        payload = load_recipe(resolve_recipe_path(row))
        config, name = production_config_node(payload)
    except Exception:
        return {}
    solver = config.get("solver") if isinstance(config.get("solver"), dict) else {}
    objective = config.get("objective") if isinstance(config.get("objective"), dict) else {}
    result: dict[str, Any] = {
        "solver_time_limit": int(solver.get("time_limit", 60)),
        "solver_threads": int(solver.get("threads", 2)),
        "iterations": int(config.get("iterations", 0 if name == "scheduling" else 1)),
        "objective": {
            str(key): value
            for key, value in objective.items()
            if isinstance(value, (int, float))
        },
    }
    if name == "scheduling":
        result["sequence_length"] = int(config.get("sequence_length", 40))
        result["cycle_count"] = int(config.get("cycle_count", 3))
    return result


def base_config_for_row(row: dict[str, Any]) -> dict[str, Any]:
    engine_type = str(row.get("engine_type") or "")
    config: dict[str, Any] = {
        "run_timeout_seconds": 180 if engine_type == "planning_system_chain" else 120,
        "max_workers": 2,
        "solver_time_limit": 60,
        "solver_threads": 2,
        "iterations": 0 if engine_type == "circular_sequence" else 1,
        "objective": {},
    }
    config.update(recipe_defaults_for_row(row))
    if engine_type == "circular_sequence":
        config.setdefault("sequence_length", 40)
        config.setdefault("cycle_count", 3)
    return config


def control_policy_for_row(
    row: dict[str, Any],
    profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    profile = profile or execution_profile()
    defaults = base_config_for_row(row)
    has_recipe = str(row.get("recipe") or "").endswith((".yaml", ".yml"))
    is_circular = str(row.get("engine_type") or "") == "circular_sequence"
    objective_keys = list((defaults.get("objective") or {}).keys())
    use_profile_ceiling_as_default = profile.get("key") == "research"

    def licensed_default(name: str) -> int:
        maximum = int(profile[name])
        if use_profile_ceiling_as_default:
            return maximum
        return min(int(defaults[name]), maximum)

    def number_control(
        label: str,
        supported: bool,
        default: int,
        minimum: int,
        maximum: int,
        unit: str = "",
    ) -> dict[str, Any]:
        return {
            "label": label,
            "supported": supported,
            "default": default,
            "min": minimum,
            "max": maximum,
            "unit": unit,
            "reason": "该运行链路由系统固定管理" if not supported else "",
        }

    return {
        "profile": profile,
        "controls": {
            "run_timeout_seconds": number_control(
                "运行超时",
                True,
                licensed_default("run_timeout_seconds"),
                10,
                int(profile["run_timeout_seconds"]),
                "秒",
            ),
            "max_workers": {
                "label": "执行并发数",
                "supported": False,
                "fixed": 2,
                "default": 2,
                "reason": "由运行环境固定管理",
            },
            "solver_time_limit": number_control(
                "求解时限",
                has_recipe,
                licensed_default("solver_time_limit"),
                5,
                int(profile["solver_time_limit"]),
                "秒",
            ),
            "solver_threads": number_control(
                "求解线程",
                has_recipe,
                licensed_default("solver_threads"),
                1,
                int(profile["solver_threads"]),
            ),
            "iterations": number_control(
                "迭代次数", has_recipe, int(defaults["iterations"]), 0, 20
            ),
            "sequence_length": number_control(
                "序列长度",
                is_circular,
                int(defaults.get("sequence_length", 40)),
                1,
                500,
            ),
            "cycle_count": number_control(
                "循环次数",
                is_circular,
                int(defaults.get("cycle_count", 3)),
                1,
                50,
            ),
            "objective": {
                "label": "目标权重",
                "supported": bool(objective_keys),
                "keys": objective_keys,
                "default": defaults.get("objective", {}),
                "reason": "当前能力编排配方未声明可调目标权重" if not objective_keys else "",
            },
        },
    }


def default_config_for_row(row: dict[str, Any]) -> dict[str, Any]:
    policy = control_policy_for_row(row)
    config: dict[str, Any] = {}
    for key, control in policy["controls"].items():
        if key == "objective":
            config[key] = deepcopy(control.get("default") or {})
        elif control.get("supported"):
            config[key] = control.get("default")
        else:
            config[key] = control.get("fixed", control.get("default"))
    return config


def validate_console_overrides(
    row: dict[str, Any], overrides: dict[str, Any]
) -> dict[str, Any]:
    policy = control_policy_for_row(row)
    defaults = default_config_for_row(row)
    unknown = sorted(set(overrides) - set(policy["controls"]))
    if unknown:
        raise ValueError(f"不支持的运行参数：{', '.join(unknown)}")
    normalized: dict[str, Any] = {}
    for key, control in policy["controls"].items():
        if key == "objective":
            raw_objective = overrides.get(key, defaults.get(key, {}))
            if not isinstance(raw_objective, dict):
                raise ValueError("目标权重必须是键值对象")
            if not control.get("supported"):
                if raw_objective:
                    raise ValueError(control.get("reason") or "当前场景不支持调整目标权重")
                normalized[key] = {}
                continue
            disallowed = sorted(set(raw_objective) - set(control.get("keys") or []))
            if disallowed:
                raise ValueError(f"当前场景不支持目标项：{', '.join(disallowed)}")
            normalized[key] = {}
            for name, value in raw_objective.items():
                numeric = optional_float(value)
                if numeric is None:
                    raise ValueError(f"目标权重 {name} 必须是数值")
                normalized[key][name] = numeric
            continue

        raw = overrides.get(key, defaults.get(key))
        if not control.get("supported"):
            fixed = control.get("fixed", control.get("default"))
            if raw not in (None, "") and int(raw) != int(fixed):
                raise ValueError(
                    f"{control['label']}不可调整：{control.get('reason') or '由系统固定管理'}"
                )
            normalized[key] = fixed
            continue
        try:
            value = int(raw)
        except (TypeError, ValueError):
            raise ValueError(f"{control['label']}必须是整数") from None
        if value < int(control["min"]) or value > int(control["max"]):
            unit = control.get("unit") or ""
            raise ValueError(
                f"{control['label']}允许范围为 {control['min']} 至 {control['max']}{unit}"
            )
        normalized[key] = value
    return normalized


def console_dataset_rows(bundle: dict[str, Any]) -> list[dict[str, Any]]:
    table = demo_console_tables(bundle).get("可加载数据集与运行链路", {})
    rows = deepcopy(table.get("rows", []))
    profile = execution_profile()
    for row in rows:
        row["runnable"] = is_runnable_row(row)
        row["default_config"] = default_config_for_row(row)
        row["control_policy"] = control_policy_for_row(row, profile)
    return rows


def find_console_dataset(bundle: dict[str, Any], dataset_name: str) -> dict[str, Any]:
    if not dataset_name:
        raise DemoApiError("DATASET_REQUIRED", "请指定要运行的数据集。")
    for row in console_dataset_rows(bundle):
        if row.get("dataset") == dataset_name:
            return row
    raise DemoApiError(
        "DATASET_NOT_FOUND",
        "未找到指定的数据集，请刷新数据集列表后重试。",
    )


def clamp_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, parsed))


def optional_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def resolve_recipe_path(row: dict[str, Any]) -> Path:
    recipe_path = (ROOT / str(row.get("recipe") or "")).resolve()
    allowed_root = (ROOT / "DecisioCore" / "examples" / "agent_recipes").resolve()
    if allowed_root not in recipe_path.parents or recipe_path.suffix not in {".yaml", ".yml"}:
        raise DemoApiError("RECIPE_INVALID", "当前场景的能力编排配置无效。")
    if not recipe_path.exists():
        raise DemoApiError("RECIPE_NOT_FOUND", "当前场景缺少能力编排配置。")
    return recipe_path


def resolve_demo_script_path(row: dict[str, Any]) -> Path:
    demo = str(row.get("demo") or "")
    if demo not in RUNNABLE_DEMO_SCRIPTS:
        raise DemoApiError("DEMO_SCRIPT_INVALID", "当前场景的运行入口无效。")
    script_path = (ROOT / demo).resolve()
    allowed_root = (ROOT / "DecisioCore" / "examples").resolve()
    if allowed_root not in script_path.parents or script_path.suffix != ".py":
        raise DemoApiError("DEMO_SCRIPT_INVALID", "当前场景的运行入口无效。")
    if not script_path.exists():
        raise DemoApiError("DEMO_SCRIPT_NOT_FOUND", "当前场景缺少运行入口。")
    return script_path


def extract_json_payload(text: str) -> Any:
    decoder = json.JSONDecoder()
    for index, char in enumerate(text or ""):
        if char != "{":
            continue
        try:
            payload, _end = decoder.raw_decode(text[index:])
            return payload
        except json.JSONDecodeError:
            continue
    raise ValueError("demo script did not emit a JSON object")


def summarize_script_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"payload_type": type(payload).__name__}
    scenarios = payload.get("scenarios")
    if isinstance(scenarios, list):
        return json_safe({
            "schema": payload.get("schema"),
            "scenario_count": len(scenarios),
            "database_write": payload.get("database_write"),
            "scenarios": [
                {
                    "scenario": item.get("scenario"),
                    "scene_id": item.get("scene_id"),
                    "planning_solution_type": item.get("planning_solution_type"),
                    "scheduling_solution_type": item.get("scheduling_solution_type"),
                    "cycle_1_release": item.get("cycle_1_release"),
                    "cycle_2_release": item.get("cycle_2_release"),
                    "delta": item.get("delta"),
                }
                for item in scenarios[:6] if isinstance(item, dict)
            ],
        })
    return json_safe({
        "errors": payload.get("errors"),
        "planning_solution_type": payload.get("planning_solution_type"),
        "scheduling_solution_type": payload.get("scheduling_solution_type"),
        "release_package": payload.get("release_package"),
        "scheduling_feedback": payload.get("scheduling_feedback"),
        "next_cycle_release": payload.get("next_cycle_release"),
    })


def production_config_node(recipe: dict[str, Any]) -> tuple[dict[str, Any], str]:
    production = recipe.setdefault("context", {}).setdefault("inputs", {}).setdefault("production", {})
    for name in ("planning", "scheduling", "capacity_planning"):
        value = production.get(name)
        if isinstance(value, dict):
            return value, name
    raise ValueError("recipe.context.inputs.production does not contain a supported config node")


def apply_recipe_overrides(recipe: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Apply public demo-console overrides without modifying recipe files."""
    patched = deepcopy(recipe)
    config, config_name = production_config_node(patched)
    solver = config.setdefault("solver", {})
    solver["time_limit"] = clamp_int(
        overrides.get("solver_time_limit"),
        int(solver.get("time_limit", 60)),
        5,
        7200,
    )
    solver["threads"] = clamp_int(overrides.get("solver_threads"), int(solver.get("threads", 2)), 1, 32)
    config["iterations"] = clamp_int(overrides.get("iterations"), int(config.get("iterations", 0)), 0, 20)
    if config_name == "scheduling":
        config["sequence_length"] = clamp_int(overrides.get("sequence_length"), int(config.get("sequence_length", 40)), 1, 500)
        config["cycle_count"] = clamp_int(overrides.get("cycle_count"), int(config.get("cycle_count", 3)), 1, 50)
    objective = config.setdefault("objective", {})
    for key, raw_value in (overrides.get("objective") or {}).items():
        numeric = optional_float(raw_value)
        if numeric is not None:
            objective[str(key)] = numeric
    return patched


def summarize_best_solution(best_solution: dict[str, Any] | None) -> dict[str, Any] | None:
    if not best_solution:
        return None
    summary = {"type": best_solution.get("type"), "objective": best_solution.get("objective"), "status": best_solution.get("status")}
    for key in ("result", "solutions", "assignments", "plan"):
        value = best_solution.get(key)
        if hasattr(value, "shape"):
            summary[f"{key}_shape"] = list(value.shape)
        elif isinstance(value, (list, tuple)):
            summary[f"{key}_count"] = len(value)
        elif isinstance(value, dict):
            summary[f"{key}_keys"] = list(value.keys())[:20]
    return json_safe(summary)


def summarize_planning_result(ctx: Any) -> dict[str, Any]:
    """Return the restored plan records produced by the current solve."""

    fields = ("workcenter", "time_unit", "process", "number", "value_1", "value_2", "value_3")
    raw = ctx.derived.get("planning_result")
    if isinstance(raw, dict):
        records = raw.get("records") or raw.get("rows") or []
    elif isinstance(raw, (list, tuple)):
        records = raw
    else:
        records = []

    rows = []
    for index, record in enumerate(records, start=1):
        row = {"id": index}
        for field in fields:
            row[field] = record.get(field) if isinstance(record, dict) else getattr(record, field, None)
        rows.append(row)
    return {
        "source": "restored_solution",
        "count": len(rows),
        "columns": ["id", *fields],
        "rows": json_safe(rows),
    }


def summarize_production_analysis(ctx: Any) -> dict[str, Any]:
    analysis = ctx.derived.get("production_analysis") or {}
    summary: dict[str, Any] = {"available_sections": list(analysis.keys())}

    def bounded_rows(value: Any, limit: int) -> list[Any]:
        return list(value[:limit]) if isinstance(value, (list, tuple)) else []

    def bounded_mapping(value: Any, limit: int) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}
        return {
            str(key): item
            for key, item in list(value.items())[:limit]
        }

    planning = analysis.get("planning")
    if isinstance(planning, dict):
        demand = planning.get("demand") or {}
        capacity = planning.get("capacity") or {}
        capacity_profile = planning.get("capacity_profile") or {}
        shared_resource = planning.get("shared_resource") or {}
        window_bounds = planning.get("window_quantity_bounds") or {}
        summary["planning"] = {
            "objective_audit_status": planning.get("objective_audit_status"),
            "objective_audit_passed": planning.get("objective_audit_passed"),
            "demand": {key: demand.get(key) for key in ("total_demand", "total_output", "fulfilment_rate", "final_shortage_quantity", "final_surplus_quantity")},
            "capacity": {key: capacity.get(key) for key in ("available_capacity", "processing_load", "planned_load_with_setup_wait", "setup_wait_load_increment", "idle_capacity", "overload_quantity", "utilization")},
            "capacity_profile": {
                "by_workcenter": bounded_rows(
                    capacity_profile.get("by_workcenter"), 50
                ),
                "by_time_unit": bounded_rows(
                    capacity_profile.get("by_time_unit"), 100
                ),
                "hotspot_cells": bounded_rows(
                    capacity_profile.get("hotspot_cells"), 30
                ),
            },
            "shared_resource": {
                "summary": shared_resource.get("summary") or {},
                "by_resource": bounded_rows(
                    shared_resource.get("by_resource"), 50
                ),
                "hotspot_cells": bounded_rows(
                    shared_resource.get("hotspot_cells"), 30
                ),
            },
            "window_quantity_bounds": {
                "enabled": window_bounds.get("enabled"),
                "status": window_bounds.get("status"),
                "rule_count": window_bounds.get("rule_count"),
                "rules": bounded_rows(window_bounds.get("rules"), 50),
            },
            "objective_material_audit": bounded_mapping(
                planning.get("objective_material_audit"), 100
            ),
        }
    changeovers = analysis.get("changeovers")
    if isinstance(changeovers, dict):
        configured = changeovers.get("configured") or {}
        sequence = (configured.get("sequence") or {}).get("all_states") or {}
        circular = (configured.get("circular") or {}).get("all_states") or {}
        directions = []
        for direction in ("sequence", "circular"):
            item = configured.get(direction) or {}
            if not item:
                continue
            all_states = item.get("all_states") or {}
            product_only = item.get("product_only") or {}
            directions.append({
                "direction": direction,
                "property": item.get("property"),
                "material": item.get("material"),
                "mode": item.get("mode"),
                "changes": all_states.get("changes"),
                "objective_units": all_states.get("objective_units"),
                "product_to_product_changes": all_states.get(
                    "product_to_product_changes"
                ),
                "empty_transitions": all_states.get("empty_transitions"),
                "product_only_changes": product_only.get("changes"),
                "forbidden_violation_count": all_states.get(
                    "forbidden_violation_count"
                ),
                "examples": bounded_rows(all_states.get("examples"), 10),
            })
        summary["changeovers"] = {
            "direction_audit_status": changeovers.get("direction_audit_status"),
            "direction_audit_passed": changeovers.get("direction_audit_passed"),
            "estimated_weighted_changeover_cost": changeovers.get("estimated_weighted_changeover_cost"),
            "gock_weighted_changeover_cost": changeovers.get("gock_weighted_changeover_cost"),
            "sequence_changes": sequence.get("changes"),
            "circular_changes": circular.get("changes"),
            "directions": directions,
            "objective_material_audit": bounded_mapping(
                changeovers.get("objective_material_audit"), 50
            ),
        }
    planning_system = ctx.derived.get("planning_system")
    if isinstance(planning_system, dict):
        biases = ctx.derived.get("plan_biases") or planning_system.get("plan_biases") or []
        signals = ctx.derived.get("plan_signals") or planning_system.get("plan_signals") or []
        release_package = ctx.derived.get("planning_release_package") or planning_system.get("release_package") or {}
        consumption = ctx.derived.get("planning_system_consumption") or planning_system.get("consumption") or {}
        release_summary: dict[str, Any] = {}
        if isinstance(release_package, dict):
            release_summary = {
                key: release_package.get(key)
                for key in ("schema", "status", "package_id", "task_count", "release_policy")
                if key in release_package
            }
            validation = release_package.get("validation")
            if isinstance(validation, dict):
                release_summary["validation"] = {
                    key: validation.get(key)
                    for key in ("status", "error_count", "warning_count")
                    if key in validation
                }
        summary["planning_system"] = {
            "bias_count": len(biases) if isinstance(biases, (list, tuple)) else 0,
            "signal_count": len(signals) if isinstance(signals, (list, tuple)) else 0,
            "bias_examples": list(biases[:5]) if isinstance(biases, (list, tuple)) else [],
            "signal_examples": list(signals[:5]) if isinstance(signals, (list, tuple)) else [],
            "impact": planning_system.get("impact"),
            "release_package": release_summary,
            "consumption": consumption,
        }
    return json_safe(summary)


def child_runtime_env() -> dict[str, str]:
    """Preserve release-root import hooks in every child Python process."""
    inherited = [
        item
        for item in os.environ.get("PYTHONPATH", "").split(os.pathsep)
        if item
    ]
    python_paths = list(
        dict.fromkeys([str(ROOT), str(DECISIOCORE_ROOT), *inherited])
    )
    return {**os.environ, "PYTHONPATH": os.pathsep.join(python_paths)}


def run_demo_script_payload(
    payload: dict[str, Any],
    row: dict[str, Any],
    overrides: dict[str, Any],
) -> dict[str, Any]:
    script_path = resolve_demo_script_path(row)
    timeout = clamp_int(
        overrides.get("run_timeout_seconds"),
        int(default_config_for_row(row).get("run_timeout_seconds", 180)),
        10,
        MAX_RUN_TIMEOUT_SECONDS,
    )
    started = time.perf_counter()
    completed = subprocess.run(
        [sys.executable, str(script_path)],
        text=True,
        capture_output=True,
        cwd=str(ROOT),
        timeout=timeout,
        env=child_runtime_env(),
        check=False,
    )
    raw_payload = None
    errors: list[str] = []
    if completed.stdout:
        try:
            raw_payload = extract_json_payload(completed.stdout)
        except ValueError as exc:
            errors.append(str(exc))
    if completed.returncode != 0:
        errors.append(f"demo script returncode={completed.returncode}")
    if raw_payload is None:
        raw_payload = {}
    return {
        "status": "error" if errors else "ok",
        "dataset": row,
        "recipe": str(row.get("recipe") or ""),
        "demo_script": str(script_path.relative_to(ROOT)),
        "applied_overrides": json_safe(overrides),
        "elapsed_seconds": round(time.perf_counter() - started, 6),
        "pipeline": ["planning_system_chain_demo"],
        "action_events": [
            {
                "action": "planning_system_chain_demo",
                "status": "error" if errors else "ok",
                "at": round(time.perf_counter() - started, 6),
                "error": "; ".join(errors),
            }
        ],
        "action_history": [],
        "capability_history": [],
        "audit_records": [],
        "errors": errors,
        "request_id": "",
        "best_solution": None,
        "solution_count": len(raw_payload.get("scenarios", [])) if isinstance(raw_payload, dict) else 0,
        "derived_keys": [],
        "constraint_keys": [],
        "production_analysis": summarize_script_payload(raw_payload),
        "raw_summary": json_safe(raw_payload),
        "captured_stdout": completed.stdout.strip(),
        "captured_stderr": completed.stderr.strip(),
    }


def has_research_time_validation_error(errors: Any) -> bool:
    if not isinstance(errors, list):
        return False
    for error in errors:
        if isinstance(error, dict):
            message = str(error.get("error") or "")
        else:
            message = str(error)
        if RESEARCH_TIME_VALIDATION_ERROR in message:
            return True
    return False


def run_recipe_payload(payload: dict[str, Any]) -> dict[str, Any]:
    ensure_decisiocore_import_path()
    from recipe_loader import context_from_recipe, load_recipe, pipeline_from_recipe, register_recipe_capabilities
    from toolkit import create_standard_engine

    bundle = load_bundle()
    row = find_console_dataset(bundle, str(payload.get("dataset") or ""))
    if not is_runnable_row(row):
        raise DemoApiError(
            "DATASET_NOT_RUNNABLE",
            "当前数据集尚未形成完整的可运行链路。",
        )
    overrides = validate_console_overrides(
        row,
        payload.get("overrides") if isinstance(payload.get("overrides"), dict) else {},
    )
    if str(row.get("demo") or "") in RUNNABLE_DEMO_SCRIPTS and not str(row.get("recipe") or "").endswith((".yaml", ".yml")):
        return run_demo_script_payload(payload, row, overrides)
    recipe_path = resolve_recipe_path(row)
    recipe = apply_recipe_overrides(load_recipe(recipe_path), overrides)
    data_config = recipe.setdefault("context", {}).setdefault(
        "inputs", {}
    ).setdefault("data_acquisition", {})
    data_config.setdefault("dataset_id", str(row.get("dataset") or ""))
    data_config.setdefault("read_only", True)
    manifest_path = WEB_ROOT / "data" / "research_dataset_manifest.json"
    if manifest_path.exists():
        data_config.setdefault("dataset_manifest_path", str(manifest_path))
    max_workers = clamp_int(overrides.get("max_workers"), 2, 1, 8)

    started = time.perf_counter()
    action_events: list[dict[str, Any]] = []
    retry_events: list[dict[str, Any]] = []
    engine, cap_reg, _action_reg, auditor = create_standard_engine(max_workers=max_workers)
    register_recipe_capabilities(cap_reg, recipe)
    attempt_number = 1

    def on_start(action_type, context):
        action_events.append({
            "action": action_type.value,
            "status": "running",
            "request_id": context.request_id,
            "attempt": attempt_number,
            "at": round(time.perf_counter() - started, 6),
        })

    def on_end(action_type, result):
        action_events.append({
            "action": action_type.value,
            "status": result.status.value,
            "attempt": attempt_number,
            "at": round(time.perf_counter() - started, 6),
            "error": result.error,
        })

    engine.on_action_start = on_start
    engine.on_action_end = on_end
    engine.on_action_error = on_end

    captured_stdout = io.StringIO()
    captured_stderr = io.StringIO()
    pipeline = pipeline_from_recipe(recipe)
    ctx = None
    with contextlib.redirect_stdout(captured_stdout), contextlib.redirect_stderr(captured_stderr):
        for attempt_number in range(1, RESEARCH_TIME_VALIDATION_RETRIES + 2):
            ctx = context_from_recipe(recipe)
            # The protected kernel is pinned to pandas 2.x. Suppress this known
            # compatibility warning at the Web API boundary so runtime JSON stays clean.
            with warnings.catch_warnings():
                warnings.filterwarnings(
                    "ignore",
                    message="ChainedAssignmentError: behaviour will change in pandas 3.0!.*",
                    category=FutureWarning,
                )
                ctx = engine.execute_pipeline(pipeline, ctx)
            errors = ctx.metadata.get("errors") or []
            if not has_research_time_validation_error(errors):
                break
            if attempt_number > RESEARCH_TIME_VALIDATION_RETRIES:
                break
            retry_events.append({
                "attempt": attempt_number,
                "reason": "research_ntp_validation_transient_failure",
                "delay_seconds": RESEARCH_TIME_VALIDATION_RETRY_DELAY_SECONDS,
            })
            time.sleep(RESEARCH_TIME_VALIDATION_RETRY_DELAY_SECONDS)

    if ctx is None:
        raise RuntimeError("Pipeline did not execute")
    errors = ctx.metadata.get("errors") or []
    return {
        "status": "error" if errors else "ok",
        "dataset": row,
        "recipe": str(recipe_path.relative_to(ROOT)),
        "applied_overrides": json_safe(overrides),
        "elapsed_seconds": round(time.perf_counter() - started, 6),
        "pipeline": [item.value if hasattr(item, "value") else str(item) for item in pipeline],
        "action_events": json_safe(action_events),
        "action_history": json_safe(ctx.metadata.get("action_history", [])),
        "capability_history": json_safe(ctx.metadata.get("capability_history", [])),
        "audit_records": json_safe(auditor.records),
        "license_retry_events": json_safe(retry_events),
        "errors": json_safe(errors),
        "request_id": ctx.request_id,
        "best_solution": summarize_best_solution(ctx.best_solution),
        "solution_count": len(ctx.solutions),
        "derived_keys": list(ctx.derived.keys()),
        "constraint_keys": list(ctx.constraints.keys()),
        "planning_result": summarize_planning_result(ctx),
        "production_analysis": summarize_production_analysis(ctx),
        "captured_stdout": captured_stdout.getvalue().strip(),
        "captured_stderr": captured_stderr.getvalue().strip(),
    }

def run_payload_command() -> list[str]:
    """Build the command used by the local API to execute an isolated run.

    In source mode, the child process runs this API script with the current
    Python interpreter. In a PyInstaller package, sys.executable is already
    the frozen demo-console executable, so passing demo_console_api.py as an
    extra argument would be interpreted as an invalid CLI argument.
    """

    if getattr(sys, "frozen", False):
        return [sys.executable, "--run-json"]
    return [sys.executable, str(Path(__file__).resolve()), "--run-json"]


def run_payload_in_subprocess(payload: dict[str, Any]) -> dict[str, Any]:
    bundle = load_bundle()
    row = find_console_dataset(bundle, str(payload.get("dataset") or ""))
    overrides = validate_console_overrides(
        row,
        payload.get("overrides") if isinstance(payload.get("overrides"), dict) else {},
    )
    normalized_payload = {**payload, "overrides": overrides}
    timeout = int(overrides["run_timeout_seconds"])
    completed = subprocess.run(
        run_payload_command(),
        input=json.dumps(normalized_payload, ensure_ascii=False),
        text=True,
        capture_output=True,
        cwd=str(ROOT),
        timeout=timeout,
        env=child_runtime_env(),
        check=False,
    )
    if completed.returncode != 0:
        return sanitized_runtime_failure(completed.stdout, completed.stderr)
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return api_error_payload(
            "RUNTIME_RESPONSE_INVALID",
            RUNTIME_ERROR_MESSAGES["RUNTIME_RESPONSE_INVALID"],
        )
    if not isinstance(result, dict):
        return api_error_payload(
            "RUNTIME_RESPONSE_INVALID",
            RUNTIME_ERROR_MESSAGES["RUNTIME_RESPONSE_INVALID"],
        )
    if result.get("status") != "ok":
        return sanitized_runtime_failure(result)
    return result


class DemoConsoleHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_ROOT), **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        sys.stderr.write("[demo-console] " + format % args + "\n")

    def end_headers(self) -> None:
        # The cockpit is a local, frequently rebuilt application. Stale HTML or
        # JavaScript can leave the browser running an older data-table contract.
        if not urlparse(self.path).path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
        super().end_headers()

    def send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_api_error(
        self,
        code: str,
        message: str,
        status: HTTPStatus,
        *,
        identifier: str | None = None,
    ) -> None:
        self.send_json(
            api_error_payload(code, message, identifier=identifier),
            status,
        )

    def send_api_exception(self, exc: Exception) -> None:
        identifier = diagnostic_id()
        if isinstance(exc, DemoApiError):
            code, message, status = exc.code, exc.message, exc.status
        elif isinstance(exc, (json.JSONDecodeError, TypeError, ValueError)):
            code = "INVALID_REQUEST"
            message = "请求参数无效，请检查后重试。"
            status = HTTPStatus.BAD_REQUEST
        else:
            runtime_code = runtime_error_code(exc)
            if runtime_code != "RUNTIME_EXECUTION_FAILED":
                code = runtime_code
                message = RUNTIME_ERROR_MESSAGES[code]
                status = HTTPStatus.BAD_REQUEST
            else:
                code = "INTERNAL_ERROR"
                message = "服务处理失败，请联系发行方并提供诊断编号。"
                status = HTTPStatus.INTERNAL_SERVER_ERROR
        sys.stderr.write(
            f"[demo-console] api_error code={code} diagnostic_id={identifier} "
            f"exception={type(exc).__name__}\n"
        )
        self.send_api_error(code, message, status, identifier=identifier)

    def read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length > MAX_REQUEST_BODY_BYTES:
            raise ValueError(f"JSON body exceeds {MAX_REQUEST_BODY_BYTES} bytes")
        raw = self.rfile.read(length).decode("utf-8")
        value = json.loads(raw or "{}")
        if not isinstance(value, dict):
            raise ValueError("JSON body must be an object")
        return value

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def trusted_sensitive_request(self) -> bool:
        client_host = str(self.client_address[0] if self.client_address else "")
        return (
            (
                is_loopback_address(client_host) or allow_local_proxy_requests()
            ) and is_loopback_host_header(self.headers.get("Host"))
            and is_trusted_same_origin(
                self.headers.get("Origin"),
                self.headers.get("Host"),
            )
        )

    def do_GET(self) -> None:
        try:
            self._do_GET()
        except Exception as exc:
            self.send_api_exception(exc)

    def _do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self.send_json(health_payload())
            return
        if parsed.path == "/api/license":
            self.send_json(runtime_license_mapping_payload())
            return
        if parsed.path == "/api/license-request/schema":
            if not self.trusted_sensitive_request():
                self.send_json(
                    {"status": "error", "error": "license request endpoint only accepts local same-origin requests"},
                    HTTPStatus.FORBIDDEN,
                )
                return
            self.send_json(license_request_schema_payload())
            return
        if parsed.path == "/api/demo-console/datasets":
            self.send_json({"status": "ok", "datasets": console_dataset_rows(load_bundle())})
            return
        if parsed.path == "/api/demo-console/config-schema":
            dataset = (parse_qs(parsed.query).get("dataset") or [""])[0]
            row = find_console_dataset(load_bundle(), dataset)
            self.send_json({
                "status": "ok",
                "dataset": row,
                "default_config": default_config_for_row(row),
                "control_policy": control_policy_for_row(row),
            })
            return
        if parsed.path == "/api/scenario-lab/table":
            if not self.trusted_sensitive_request():
                self.send_json(
                    {"status": "error", "error": "scenario table endpoint only accepts local same-origin requests"},
                    HTTPStatus.FORBIDDEN,
                )
                return
            try:
                query = parse_qs(parsed.query)
                self.send_json(load_scenario_table_page(
                    (query.get("scenario") or [""])[0],
                    (query.get("table") or [""])[0],
                    int((query.get("offset") or ["0"])[0]),
                    int((query.get("limit") or ["50"])[0]),
                ))
            except (FileNotFoundError, TypeError, ValueError) as exc:
                self.send_api_exception(exc)
            return
        super().do_GET()

    def do_POST(self) -> None:
        try:
            self._do_POST()
        except subprocess.TimeoutExpired:
            self.send_api_error(
                "RUN_TIMEOUT",
                "运行超时，请缩小场景规模或调整授权范围内的求解时限。",
                HTTPStatus.REQUEST_TIMEOUT,
            )
        except Exception as exc:
            self.send_api_exception(exc)

    def _do_POST(self) -> None:
        path = urlparse(self.path).path
        if path not in {"/api/demo-console/run", "/api/license-request/collect"}:
            self.send_api_error("ENDPOINT_NOT_FOUND", "请求的接口不存在。", HTTPStatus.NOT_FOUND)
            return
        if path == "/api/license-request/collect":
            if not self.trusted_sensitive_request():
                self.send_json(
                    {"status": "error", "error": "license request endpoint only accepts local same-origin requests"},
                    HTTPStatus.FORBIDDEN,
                )
                return
            body = self.read_json_body()
            self.send_json(collect_license_request_payload(body))
            return
        body = self.read_json_body()
        result = run_payload_in_subprocess(body)
        self.send_json(
            result,
            HTTPStatus.OK if result.get("status") == "ok" else HTTPStatus.BAD_REQUEST,
        )


def serve(host: str, port: int) -> None:
    server = ThreadingHTTPServer((host, port), DemoConsoleHandler)
    print(f"DecisioWorks demo console API running at http://{host}:{port}/#section=demo_console")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping demo console API.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the DecisioWorks demo console API.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--run-json", action="store_true")
    args = parser.parse_args()
    if args.run_json:
        try:
            result = run_recipe_payload(json.loads(sys.stdin.read() or "{}"))
        except DemoApiError as exc:
            result = api_error_payload(exc.code, exc.message)
        except Exception as exc:
            result = sanitized_runtime_failure(exc)
        print(json.dumps(result, ensure_ascii=False))
        return
    serve(args.host, args.port)


if __name__ == "__main__":
    main()
