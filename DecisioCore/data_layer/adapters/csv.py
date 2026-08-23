# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""CSV folder adapter."""

from __future__ import annotations

if __package__:
    from ..csv_loader import import_csv_folder
    from ..csv_writer import export_csv_folder
else:  # pragma: no cover - direct script support
    from data_layer.csv_loader import import_csv_folder
    from data_layer.csv_writer import export_csv_folder


class CSVFolderAdapter:
    def __init__(self, folder: str, *, encoding: str = "utf-8") -> None:
        self.folder = folder
        self.encoding = encoding

    def load(self, **_kwargs):
        return import_csv_folder(self.folder, encoding=self.encoding)

    def save_result(self, tables) -> None:
        export_csv_folder(tables, self.folder, encoding=self.encoding)
