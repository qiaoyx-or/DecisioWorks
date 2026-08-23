# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""CSV loading helpers for folder-based data-layer adapters."""

from pathlib import Path
from typing import Mapping

import pandas as pd


def import_csv_folder(
        folder: str,
        *,
        encoding: str = "utf-8"
) -> dict[str, pd.DataFrame]:
    """Read all CSV files in a folder as a table-name keyed dictionary."""

    root = Path(folder)
    if not root.exists():
        raise FileNotFoundError(folder)

    return {
        path.stem: pd.read_csv(
            path, encoding=encoding
        ) for path in sorted(root.glob("*.csv"))
    }


def import_csv_files(
        files: Mapping[str, str],
        *,
        encoding: str = "utf-8"
) -> dict[str, pd.DataFrame]:
    """Read explicitly named CSV files as a table-name keyed dictionary."""

    return {
        name: pd.read_csv(
            path, encoding=encoding
        ) for name, path in files.items()
    }
