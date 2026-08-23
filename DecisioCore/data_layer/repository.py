# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""High-level loading and saving facade for business data."""

from __future__ import annotations

from pathlib import Path
from typing import Any

if __package__:
    from .adapters.sqlite import SQLiteAdapter
    from .adapters.csv import CSVFolderAdapter
    from .adapters.json import JSONFolderAdapter
else:  # pragma: no cover - direct script support
    from adapters.sqlite import SQLiteAdapter
    from adapters.csv import CSVFolderAdapter
    from adapters.json import JSONFolderAdapter


def _detect_source_type(source: str) -> str:
    path = Path(source)
    if path.is_dir():
        csv_files = list(path.glob("*.csv"))
        json_files = list(path.glob("*.json"))
        if csv_files and not json_files:
            return "csv"
        if json_files and not csv_files:
            return "json"
        return "folder"
    return path.suffix.lower().lstrip(".")


def load_business_data(
        source: str,
        *,
        source_type: str | None = None,
        **kwargs: Any
):
    source_type = (source_type or _detect_source_type(source)).lower()

    if source_type in {"db", "sqlite", "sqlite3"}:
        return SQLiteAdapter(source).load(**kwargs)
    if source_type in {"csv", "csv_folder"}:
        return CSVFolderAdapter(
            source,
            encoding=kwargs.get("encoding", "utf-8")
        ).load()
    if source_type in {"json", "json_folder"}:
        return JSONFolderAdapter(
            source,
            encoding=kwargs.get("encoding", "utf-8")
        ).load()
    raise ValueError(
        f"Unsupported business data source type: {source_type}"
    )


def save_planning_result(
        target: str,
        records,
        *,
        target_type: str | None = None,
        **kwargs: Any
) -> None:
    target_type = (
        target_type or Path(target).suffix.lower().lstrip(".")
    ).lower()

    if target_type in {"db", "sqlite", "sqlite3"}:
        SQLiteAdapter(target).save_result(records)
        return

    if target_type in {"csv", "csv_folder"}:
        CSVFolderAdapter(
            target,
            encoding=kwargs.get("encoding", "utf-8")
        ).save_result(records)
        return

    if target_type in {"json", "json_folder"}:
        JSONFolderAdapter(
            target,
            encoding=kwargs.get("encoding", "utf-8")
        ).save_result(records)
        return

    raise ValueError(f"Unsupported planning result target type: {target_type}")
