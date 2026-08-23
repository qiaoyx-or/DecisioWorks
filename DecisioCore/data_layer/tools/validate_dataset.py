from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any

import yaml

try:
    from data_layer.repository import load_business_data
except ModuleNotFoundError:  # pragma: no cover - package import mode
    from ..repository import load_business_data


REQUIRED_TABLES = (
    "time_unit",
    "product",
    "workcenter",
    "material",
    "demand",
    "kitting",
    "bom",
    "capacity",
    "process",
)
RUNTIME_REQUIRED_TABLES = {
    "time_unit", "product", "workcenter", "demand", "capacity", "process"
}
BASE_SQLITE_TABLES = (
    "time_unit",
    "product",
    "workcenter",
    "material",
    "order_info",
    "order_item",
    "process_route",
    "process",
    "process_adaptor",
    "ingredient",
    "kitting_information",
    "capacity",
)
FOREIGN_KEYS = {
    "product.property_1": ("property_1", "id"),
    "product.property_2": ("property_2", "id"),
    "product.property_3": ("property_3", "id"),
    "order_item.product": ("product", "id"),
    "order_item.information": ("order_info", "id"),
    "order_item.delivery_time": ("time_unit", "id"),
    "process_route.product": ("product", "id"),
    "process.route": ("process_route", "id"),
    "process_adaptor.process": ("process", "id"),
    "process_adaptor.workcenter": ("workcenter", "id"),
    "ingredient.process": ("process", "id"),
    "ingredient.material": ("material", "id"),
    "kitting_information.time_unit": ("time_unit", "id"),
    "kitting_information.material": ("material", "id"),
    "capacity.time_unit": ("time_unit", "id"),
    "capacity.workcenter": ("workcenter", "id"),
}


def validate_manifest(
        manifest_path: str | Path,
        *,
        write: bool = True
) -> dict[str, Any]:
    manifest_path = Path(manifest_path).resolve()
    manifest = yaml.safe_load(
        manifest_path.read_text(encoding="utf-8")
    ) or {}
    contract = manifest.get("execution_contract", {})
    sqlite_name = contract.get("sqlite")

    if not sqlite_name:
        raise ValueError(
            f"manifest missing execution_contract.sqlite: {manifest_path}"
        )
    if str(contract.get("canonical_format", "sqlite")).lower() != "sqlite":
        raise ValueError(
            "dataset execution_contract.canonical_format must be sqlite"
        )

    sqlite_path = (manifest_path.parent / sqlite_name).resolve()
    data = load_business_data(
        str(sqlite_path),
        source_type="sqlite",
        filter_by_demand=bool(
            manifest.get("validation", {}).get("filter_by_demand", True)
        ),
    )

    errors: list[str] = []
    warnings: list[str] = []
    table_summary = _business_wrapper_summary(data, errors, warnings)
    sqlite_summary, fk_summary, sqlite_warnings, sqlite_errors = _sqlite_contract_summary(sqlite_path)
    warnings.extend(sqlite_warnings)
    errors.extend(sqlite_errors)

    workcenter_with_process = getattr(data, "workcenter_with_process", {}) or {}
    property_fields = getattr(data, "property_fields", []) or []
    if not workcenter_with_process:
        errors.append("workcenter_with_process is empty")
    if not property_fields:
        warnings.append("property_fields is empty")

    engine_ready = dict(
        manifest.get("validation", {}).get("expected_engine_ready", {})
    )
    report = {
        "schema_version": "1.0",
        "dataset": manifest.get("dataset", {}),
        "manifest": str(manifest_path),
        "sqlite": str(sqlite_path),
        "canonical_format": "sqlite",
        "status": "error" if errors else "ok",
        "errors": errors,
        "warnings": warnings,
        "table_summary": table_summary,
        "sqlite_summary": sqlite_summary,
        "foreign_key_summary": fk_summary,
        "derived_summary": {
            "workcenter_with_process": {
                str(key): [_json_scalar(item) for item in value]
                for key, value in workcenter_with_process.items()
            },
            "property_fields": [str(field) for field in property_fields],
        },
        "engine_readiness": engine_ready,
    }

    if write:
        output = manifest_path.parent / "validation_report.json"
        output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
    return report


def _business_wrapper_summary(
        data: Any,
        errors: list[str],
        warnings: list[str]
) -> dict[str, dict[str, Any]]:

    table_summary: dict[str, dict[str, Any]] = {}
    for name in REQUIRED_TABLES:
        table = getattr(data, name, None)
        if table is None:
            errors.append(f"missing table: {name}")
            table_summary[name] = {"exists": False, "rows": 0, "columns": []}
            continue

        rows = int(getattr(table, "shape", (0, 0))[0])
        columns = [str(col) for col in getattr(table, "columns", [])]
        table_summary[name] = {
            "exists": True, "rows": rows, "columns": columns
        }
        if rows == 0 and name in RUNTIME_REQUIRED_TABLES:
            errors.append(f"required runtime table is empty: {name}")
        elif rows == 0:
            warnings.append(f"optional planning table is empty: {name}")

    return table_summary


def _sqlite_contract_summary(
        sqlite_path: Path
) -> tuple[dict[str, Any], dict[str, Any], list[str], list[str]]:
    warnings: list[str] = []
    errors: list[str] = []
    summary: dict[str, Any] = {}
    fk_summary: dict[str, Any] = {}
    with sqlite3.connect(sqlite_path) as conn:
        available = _table_names(conn)

        for table in BASE_SQLITE_TABLES:
            if table not in available:
                errors.append(f"sqlite table missing: {table}")
                summary[table] = {
                    "exists": False, "rows": 0, "primary_key_unique": False
                }
                continue

            rows = _count(conn, table)
            ids = _column_values(conn, table, "id")
            primary_key_unique = len(ids) == len(set(ids))
            if not primary_key_unique:
                errors.append(
                    f"duplicate primary keys in sqlite table: {table}"
                )
            summary[table] = {
                "exists": True,
                "rows": rows,
                "primary_key_unique": primary_key_unique,
            }

        offsets = _column_values(
            conn, "time_unit", "offset"
        ) if "time_unit" in available else []
        summary.setdefault("time_unit", {})["offsets_sorted_unique"] = offsets == sorted(set(offsets))

        if offsets and offsets != sorted(set(offsets)):
            errors.append("time_unit.offset must be sorted and unique")

        for source, target in FOREIGN_KEYS.items():
            table, column = source.split(".")
            target_table, target_column = target
            if table not in available or target_table not in available:
                continue

            missing = _missing_foreign_keys(
                conn, table, column, target_table, target_column
            )
            fk_summary[source] = {
                "target": f"{target_table}.{target_column}",
                "missing_count": len(missing),
                "missing_values": missing[:20],
            }
            if missing:
                errors.append(
                    f"foreign key mismatch: {source} -> {target_table}.{target_column} missing {missing[:5]}"
                )

        if "process_adaptor" in available:
            invalid_batch = _invalid_batch_productivity(conn)
            summary["process_adaptor"][
                "invalid_batch_productivity_rows"
            ] = invalid_batch
            if invalid_batch:
                errors.append(
                    "process_adaptor has rows with non-positive batch_size/productivity"
                )
    return summary, fk_summary, warnings, errors


def _table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "select name from sqlite_master where type='table'"
    ).fetchall()
    return {str(row[0]) for row in rows}


def _count(conn: sqlite3.Connection, table: str) -> int:
    return int(conn.execute(f"select count(*) from {table}").fetchone()[0])


def _column_values(
        conn: sqlite3.Connection,
        table: str,
        column: str
) -> list[Any]:
    try:
        rows = conn.execute(
            f"select {column} from {table} where {column} is not null"
        ).fetchall()
    except sqlite3.OperationalError:
        return []

    return [_json_scalar(row[0]) for row in rows]


def _missing_foreign_keys(
    conn: sqlite3.Connection,
    table: str,
    column: str,
    target_table: str,
    target_column: str,
) -> list[Any]:
    try:
        rows = conn.execute(
            f"""
            select distinct src.{column}
            from {table} src
            left join {target_table} tgt on src.{column} = tgt.{target_column}
            where src.{column} is not null and tgt.{target_column} is null
            """
        ).fetchall()
    except sqlite3.OperationalError:
        return []

    return [_json_scalar(row[0]) for row in rows]


def _invalid_batch_productivity(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        """
        select count(*)
        from process_adaptor
        where batch_size <= 0 or productivity <= 0
        """
    ).fetchone()

    return int(row[0])


def _json_scalar(value: Any) -> Any:
    return value.item() if hasattr(value, "item") else value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a DecisioWorks dataset manifest against the canonical SQLite contract."
    )
    parser.add_argument("manifest", help="Path to dataset manifest.yaml")
    parser.add_argument(
        "--no-write",
        action="store_true",
        help="Do not write validation_report.json"
    )
    args = parser.parse_args(argv)

    report = validate_manifest(args.manifest, write=not args.no_write)
    print(json.dumps({
        "dataset": report["dataset"].get("name"),
        "status": report["status"],
        "errors": report["errors"],
        "warnings": report["warnings"],
    }, ensure_ascii=False, indent=2))

    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
