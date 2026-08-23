# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Production decision data layer.

This package implements the standardized business-data contract used by
DecisioCore capabilities.
"""

from .models import BusinessDataWrapper
from .property_mapping import build_property_mappings, resolve_property_field
from .repository import (
    load_business_data,
    save_planning_result
)
from .adapters import (
    DataAdapter,
    SQLiteAdapter,
    CSVFolderAdapter,
    JSONFolderAdapter
)
from .validators import (
    DataValidationError,
    validate_business_data
)

__all__ = [
    "build_property_mappings",
    "resolve_property_field",
    "BusinessDataWrapper",
    "load_business_data",
    "save_planning_result",
    "DataAdapter",
    "SQLiteAdapter",
    "CSVFolderAdapter",
    "JSONFolderAdapter",
    "DataValidationError",
    "validate_business_data",
]
