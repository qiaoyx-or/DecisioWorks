# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""JSON loading helpers for folder-based data-layer adapters."""

import json
from pathlib import Path
from typing import Any


def import_json_file(file: str, *, encoding: str = "utf-8") -> Any:
    """Read a JSON file and return the decoded Python object."""

    with Path(file).open("r", encoding=encoding) as fh:
        return json.load(fh)


def import_json_folder(
        folder: str,
        *,
        encoding: str = "utf-8"
) -> dict[str, Any]:
    """Read all JSON files in a folder as a file-stem keyed dictionary."""

    root = Path(folder)
    if not root.exists():
        raise FileNotFoundError(folder)

    return {
        path.stem: import_json_file(
            str(path), encoding=encoding
        ) for path in sorted(root.glob("*.json"))
    }
