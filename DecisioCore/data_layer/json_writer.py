# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""JSON writing helpers for data-layer export adapters."""

import json
from pathlib import Path
from typing import Any, Mapping


def export_json_file(
        data: Any,
        file: str,
        *,
        encoding: str = "utf-8",
        indent: int = 2
) -> None:
    """Write a Python object to a JSON file."""

    path = Path(file)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding=encoding) as fh:
        json.dump(data, fh, ensure_ascii=False, indent=indent)


def export_json_folder(
        data: Mapping[str, Any],
        folder: str,
        *,
        encoding: str = "utf-8",
        indent: int = 2
) -> None:
    """Write a mapping to one JSON file per key."""

    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    for name, value in data.items():
        export_json_file(
            value,
            str(root / f"{name}.json"),
            encoding=encoding,
            indent=indent
        )
