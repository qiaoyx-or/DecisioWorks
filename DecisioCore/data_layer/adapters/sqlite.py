# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""SQLite adapter for standardized OpenAPS business data."""

from __future__ import annotations

if __package__:
    from ..sqlite_loader import (
        import_business_data,
        import_planning_result,
        save_planning_result
    )
else:  # pragma: no cover - direct script support
    from data_layer.sqlite_loader import (
        import_business_data,
        import_planning_result,
        save_planning_result
    )


class SQLiteAdapter:
    def __init__(self, db_file: str) -> None:
        self.db_file = db_file

    def load(
        self,
        *,
        filter_by_demand: bool = True,
        property_mappings: dict | None = None,
        read_only: bool = True,
        dataset_id: str = "",
        source_reference: str = "",
        dataset_manifest_path: str = "",
    ):
        return import_business_data(
            self.db_file,
            filter_by_demand=filter_by_demand,
            property_mappings=property_mappings,
            read_only=read_only,
            dataset_id=dataset_id,
            source_reference=source_reference,
            dataset_manifest_path=dataset_manifest_path,
        )

    def load_result(self):
        return import_planning_result(self.db_file)

    def save_result(self, records) -> None:
        save_planning_result(self.db_file, records)
