# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""JSON folder adapter."""

from __future__ import annotations

if __package__:
    from ..json_loader import import_json_folder
    from ..json_writer import export_json_folder
else:  # pragma: no cover - direct script support
    from data_layer.json_loader import import_json_folder
    from data_layer.json_writer import export_json_folder


class JSONFolderAdapter:
    def __init__(self, folder: str, *, encoding: str = "utf-8") -> None:
        self.folder = folder
        self.encoding = encoding

    def load(self, **_kwargs):
        return import_json_folder(self.folder, encoding=self.encoding)

    def save_result(self, data) -> None:
        export_json_folder(data, self.folder, encoding=self.encoding)
