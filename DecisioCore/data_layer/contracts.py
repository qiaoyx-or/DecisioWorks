# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""Field contracts for the OpenAPS data layer."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TableNames:
    time_unit: str = "time_unit"
    product: str = "product"
    workcenter: str = "workcenter"
    material: str = "material"
    order_item: str = "order_item"
    capacity: str = "capacity"
    process: str = "process"
    process_adaptor: str = "process_adaptor"
    planning_result: str = "planning_result"


TABLES = TableNames()

PRODUCT_FIELD = (TABLES.product, "id")
NUMBER_FIELD = (TABLES.order_item, "number")
PROCESS_FIELD = (TABLES.process, "id")
JOB_FIELDS = [
    (TABLES.process, "route"),
    (TABLES.process_adaptor, "operation_number"),
]

REQUIRED_BUSINESS_DATASETS = [
    "time_unit",
    "product",
    "workcenter",
    "material",
    "demand",
    "kitting",
    "bom",
    "capacity",
    "process",
]
