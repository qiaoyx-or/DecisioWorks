# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""CSV writing helpers for data-layer export adapters."""

from pathlib import Path
from typing import Mapping

import pandas as pd


def export_csv_folder(
    tables: Mapping[str, pd.DataFrame],
    folder: str,
    *,
    encoding: str = "utf-8",
    index: bool = False,
) -> None:
    """Write a table-name keyed mapping of DataFrames to CSV files."""

    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(root / f"{name}.csv", encoding=encoding, index=index)
