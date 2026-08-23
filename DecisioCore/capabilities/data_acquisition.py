# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Data acquisition capability that exposes DecisioCore.data_layer through DATA_ACQUISITION."""

from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path
from typing import Any

from core.context import DecisionContext
from core.result import (
    ActionResult,
    ActionStatus
)
from core.types import StandardActionType
from registry.capability import CapabilityRegistry

# Private module name used only when loading a caller-supplied external
# data-layer path. Keep it project-branded to avoid legacy product naming.
EXTERNAL_DATA_LAYER_PACKAGE = "_decisioworks_external_data_layer"

# Internal DecisioCore data-layer package used by the default loader path.
DECISIOCORE_DATA_LAYER_PACKAGE = "data_layer"

# Public contract key consumed by production capabilities and examples.
# Keep the value stable unless all downstream ctx.derived["business_data"]
# readers are migrated together.
DEFAULT_BUSINESS_DATA_CONTRACT_KEY = "business_data"


def register_business_data_acquisition(
    cap_reg: CapabilityRegistry,
    *,
    action_type: StandardActionType = StandardActionType.DATA_ACQUISITION,
    priority: int = 100,
    version: str = "v1.0",
) -> None:
    """Register DecisioCore data layer as the data acquisition capability."""

    cap_reg.register_handler(
        action_type,
        business_data_acquisition_loader,
        priority=priority,
        version=version,
        singleton=True,
        tags={"layer": "data", "source": "DecisioCore.data_layer"},
    )


def business_data_acquisition_loader(
        ctx: DecisionContext,
        params: dict[str, Any] | None = None
) -> ActionResult:
    """Load standardized business data through DecisioCore.data_layer.

    Configuration can be supplied through params, ctx.inputs["data_acquisition"],
    ctx.metadata["data_acquisition"], or ctx.inputs/metadata["data_source"].
    Required field: source.
    Optional fields: source_type, data_layer_path, filter_by_demand, encoding,
    property_mappings, contract_key, validate.
    """

    params = params or {}
    config = _resolve_config(ctx, params)
    source = config.get("source")
    if not source:
        return ActionResult(
            ActionStatus.FAILED,
            ctx,
            error="DecisioCore data acquisition capability requires a data source",
        )

    try:
        repository = _load_data_repository(config.get("data_layer_path"))
        load_kwargs: dict[str, Any] = {}
        if "filter_by_demand" in config:
            load_kwargs["filter_by_demand"] = bool(config["filter_by_demand"])
        if "encoding" in config:
            load_kwargs["encoding"] = config["encoding"]
        if "property_mappings" in config:
            load_kwargs["property_mappings"] = config["property_mappings"]
        if "read_only" in config:
            load_kwargs["read_only"] = bool(config["read_only"])
        else:
            load_kwargs["read_only"] = True
        if "dataset_id" in config:
            load_kwargs["dataset_id"] = str(config["dataset_id"])
        load_kwargs["source_reference"] = str(source)
        if "dataset_manifest_path" in config:
            load_kwargs["dataset_manifest_path"] = str(
                config["dataset_manifest_path"]
            )

        business_data = repository.load_business_data(
            str(source),
            source_type=config.get("source_type"),
            **load_kwargs,
        )
    except Exception as exc:
        return ActionResult(ActionStatus.FAILED, ctx, error=str(exc))

    contract_key = config.get("contract_key", DEFAULT_BUSINESS_DATA_CONTRACT_KEY)
    ctx.derived[contract_key] = business_data
    ctx.metadata.setdefault("capability_outputs", {})[contract_key] = {
        "source": str(source),
        "source_type": config.get("source_type"),
        "provider": "DecisioCore.data_layer",
        "type": type(business_data).__name__,
        "dataset_id": getattr(business_data, "dataset_id", ""),
        "source_sha256": getattr(business_data, "source_sha256", ""),
        "read_only": getattr(business_data, "source_read_only", None),
        "source_reference": getattr(business_data, "source_reference", ""),
        "dataset_manifest_path": getattr(
            business_data, "dataset_manifest_path", ""
        ),
        "package_edition": getattr(business_data, "package_edition", ""),
        "encrypted_dataset_path": getattr(
            business_data, "encrypted_dataset_path", ""
        ),
        "encrypted_dataset_sha256": getattr(
            business_data, "encrypted_dataset_sha256", ""
        ),
    }

    summary = _summarize_business_data(business_data)
    if summary:
        summary.update({
            "dataset_id": getattr(business_data, "dataset_id", ""),
            "source_sha256": getattr(business_data, "source_sha256", ""),
            "read_only": getattr(business_data, "source_read_only", None),
            "source_reference": getattr(
                business_data, "source_reference", ""
            ),
            "dataset_manifest_path": getattr(
                business_data, "dataset_manifest_path", ""
            ),
            "package_edition": getattr(business_data, "package_edition", ""),
            "encrypted_dataset_path": getattr(
                business_data, "encrypted_dataset_path", ""
            ),
            "encrypted_dataset_sha256": getattr(
                business_data, "encrypted_dataset_sha256", ""
            ),
        })
        ctx.metadata.setdefault("data_contract", {})[contract_key] = summary

    validation_mode = _resolve_validation_mode(config)
    ctx.metadata.setdefault("data_validation", {})[contract_key] = {
        "mode": validation_mode,
        "status": "not_run" if validation_mode == "none" else "ok",
    }
    if validation_mode != "none":
        validation_error = _validate_business_data(
            business_data, validation_mode
        )
        if validation_error:
            ctx.metadata["data_validation"][contract_key]["status"] = "failed"
            return ActionResult(
                ActionStatus.FAILED, ctx, error=validation_error
            )

    return ActionResult.ok(
        ctx,
        output={
            "contract_key": contract_key,
            "summary": summary,
            "validation_mode": validation_mode,
        }
    )


def _resolve_config(
        ctx: DecisionContext,
        params: dict[str, Any]
) -> dict[str, Any]:
    config: dict[str, Any] = {}
    for container in (ctx.inputs, ctx.metadata):
        value = container.get("data_acquisition")
        if isinstance(value, dict):
            config.update(value)
        value = container.get("business_data_acquisition")
        if isinstance(value, dict):
            config.update(value)
        value = container.get("data_source")
        if isinstance(value, dict):
            config.update(value)
        elif value and "source" not in config:
            config["source"] = value
    config.update(params)
    return config


def _load_data_repository(
        data_layer_path: str | None = None
) -> types.ModuleType:
    if data_layer_path is None:
        return _internal_data_layer_module("repository")

    root = Path(data_layer_path).expanduser().resolve()
    if not root.exists():
        raise FileNotFoundError(
            f"External data layer path does not exist: {root}"
        )

    package_path = [str(root)]
    package = sys.modules.get(EXTERNAL_DATA_LAYER_PACKAGE)
    if package is None or list(getattr(package, "__path__", [])) != package_path:
        _purge_external_data_layer_modules()
        package = types.ModuleType(EXTERNAL_DATA_LAYER_PACKAGE)
        package.__file__ = str(root / "__init__.py")
        package.__path__ = package_path
        package.__package__ = EXTERNAL_DATA_LAYER_PACKAGE
        sys.modules[EXTERNAL_DATA_LAYER_PACKAGE] = package

    return importlib.import_module(
        f"{EXTERNAL_DATA_LAYER_PACKAGE}.repository"
    )


def _purge_external_data_layer_modules() -> None:
    """Drop cached modules for a caller-supplied data layer package."""

    prefix = f"{EXTERNAL_DATA_LAYER_PACKAGE}."
    for name in list(sys.modules):
        if name == EXTERNAL_DATA_LAYER_PACKAGE or name.startswith(prefix):
            del sys.modules[name]


def _internal_data_layer_module(module: str):
    return importlib.import_module(
        f"{DECISIOCORE_DATA_LAYER_PACKAGE}.{module}"
    )


def _default_data_layer_path() -> Path:
    return Path(__file__).resolve().parents[1] / "data_layer"


def _summarize_business_data(data: Any) -> dict[str, Any]:

    summary: dict[str, Any] = {}
    dataset_names = [
        "time_unit", "product", "workcenter", "material", "demand",
        "kitting", "bom", "capacity", "process",
    ]
    for name in dataset_names:
        value = getattr(data, name, None)
        shape = getattr(value, "shape", None)

        if shape is not None:
            summary[name] = {
                "rows": int(shape[0]),
                "columns": int(shape[1]) if len(shape) > 1 else 1
            }
    property_mappings = getattr(data, "property_mappings", None)
    if property_mappings:
        summary["property_mappings"] = {
            str(name): str(field)
            for name, field in property_mappings.items()
        }
    if isinstance(data, dict):
        summary["tables"] = sorted(data.keys())
        for name, value in data.items():
            shape = getattr(value, "shape", None)
            if shape is not None:
                summary[str(name)] = {
                    "rows": int(shape[0]),
                    "columns": int(shape[1]) if len(shape) > 1 else 1,
                }

    return summary


def _resolve_validation_mode(config: dict[str, Any]) -> str:
    """Resolve data validation level for the standardized data model.

    ``contract`` validates that the source can be loaded as a DecisioCore
    business-data contract. ``engine_ready`` additionally checks the non-empty
    tables required before a production engine can consume the data. Boolean
    ``validate=True`` remains backward-compatible and maps to ``engine_ready``.
    """

    raw = config.get(
        "validation_mode",
        config.get("validate_mode", config.get("validate", False)),
    )
    if config.get("contract_validate") and raw is False:
        raw = "contract"

    if isinstance(raw, bool):
        return "engine_ready" if raw else "none"

    mode = str(raw).strip().lower().replace("-", "_")
    aliases = {
        "": "none",
        "false": "none",
        "no": "none",
        "none": "none",
        "off": "none",
        "true": "engine_ready",
        "yes": "engine_ready",
        "engine": "engine_ready",
        "engine_ready": "engine_ready",
        "solver": "engine_ready",
        "solver_ready": "engine_ready",
        "contract": "contract",
        "data_contract": "contract",
    }
    if mode not in aliases:
        raise ValueError(f"unsupported data validation mode: {raw}")

    return aliases[mode]


def _validate_business_data(data: Any, mode: str = "engine_ready") -> str | None:

    if isinstance(data, dict):
        if not data:
            return "Business data contract contains no tables"
        empty_tables = [
            str(name) for name, value in data.items()
            if getattr(value, "empty", False)
        ]
        if mode == "contract":
            return None
        return (
            "Business data is a raw table contract, not engine-ready "
            f"BusinessDataWrapper; empty_tables={empty_tables}"
        )

    contract_required = [
        "time_unit", "product", "workcenter", "material", "demand",
        "kitting", "bom", "capacity", "process",
    ]
    missing = [
        name for name in contract_required if not hasattr(data, name)
    ]
    if missing:
        return f"Business data is missing contract datasets: {missing}"

    if mode == "contract":
        essentials = ["time_unit", "product", "workcenter"]
        empty_essentials = [
            name for name in essentials
            if getattr(getattr(data, name), "empty", False)
        ]
        if empty_essentials:
            return (
                "Business data contains empty contract essentials: "
                f"{empty_essentials}"
            )
        return None

    required = [
        "time_unit", "product", "workcenter", "demand", "capacity", "process"
    ]
    empty = []
    for name in required:
        value = getattr(data, name)
        if getattr(value, "empty", False):
            empty.append(name)

    if empty:
        return f"Business data contains empty engine-ready datasets: {empty}"

    return None
