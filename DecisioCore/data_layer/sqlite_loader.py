# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""
SQLite business-data loader migrated from the original
Interface.ImportSqliteData module.
"""

import dataclasses
import hashlib
import sqlite3
from pathlib import Path

import pandas as pd

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session
# from sqlalchemy import select
# from sqlalchemy.schema import CreateSchema

# Keep the migrated SQLite loader usable both as a package module and as a direct script.
try:
    from . import sqlite_schema as idb
except ImportError:  # pragma: no cover - supports direct script execution
    import sqlite_schema as idb


def read_table(session, dtype) -> pd.DataFrame:
    """
      读取一张表，并处理为多重列表头
      [('tabname', 'field1'),
       ('tabname', 'field2'),
       ('tabname', 'field3'),
       ...
      ]
    """

    df = pd.DataFrame(session.query(dtype))

    fields = df.columns.to_list()
    tabname = [dtype.__tablename__ for i in fields]

    df.columns = pd.MultiIndex.from_tuples(
        list(zip(tabname, fields)),
        names=('Table', 'Field')
    )

    return df

def read_time_unit(session) -> pd.DataFrame:
    return read_table(session, idb.TimeUnit)

def read_all_properties(session):
    """ 读取所有属性表
    """

    engine = session.get_bind()
    inspector = inspect(engine)
    table_names = inspector.get_table_names()
    properties = sorted(
        name for name in table_names
        if name.startswith('property_') and name.split('_')[-1].isdigit()
    )

    classes = []
    for name in properties:
        cls = getattr(idb, f"Property_{name.split('_')[-1]}", None)
        if cls is not None:
            classes.append(cls)

    tables = [read_table(session, c) for c in classes]
    return list(filter(lambda t: t.size != 0, tables))

def read_product(session) -> pd.DataFrame:
    tab_prod = read_table(session, idb.Product)
    tab_props = read_all_properties(session)
    # fields = [('product', 'id')]
    fields = [('process', 'id')]
    for prop in tab_props:
        name = prop.columns.get_level_values('Table')[0]
        field = 'property_' + name.split('_')[-1]
        # 同一属性表中可能同时包含描述性默认值和业务关键值。
        # 例如注塑排程中，property_3 的默认 variant 不是关键字段，
        # 但显式导入的 container_capacity/cavity_count 可用于循环间切换约束。
        # 因此这里按“任一属性值为关键字段”判断是否加载该属性列，
        # 避免第一行默认值掩盖后续业务关键属性。
        if prop[(name, 'is_key')].astype(bool).any():
            fields.append((name, 'value'))

        tab_prod = pd.merge(
            tab_prod, prop, how='left',
            left_on=[(idb.Product.__tablename__, field)],
            right_on=[(name, 'id')],
            left_index=False, right_index=False,
            sort=False, copy=False,
            indicator=False, validate=None
        )

    return tab_prod, fields

def read_workcenter(session) -> pd.DataFrame:
    return read_table(session, idb.WorkCenter)

def read_material(session) -> pd.DataFrame:
    return read_table(session, idb.Material)

def read_inventory_limit(session) -> pd.DataFrame:
    return read_table(session, idb.InventoryLimit)

def read_shared_resource(session) -> pd.DataFrame:
    return read_table(session, idb.SharedResource)

def read_decision_node(session) -> pd.DataFrame:
    return read_table(session, idb.DecisionNode)


def validate_capacity_used(capacity: pd.DataFrame) -> pd.DataFrame:
    """Validate the canonical percentage contract before calendar assembly."""

    if capacity.empty:
        return capacity

    used_field = (idb.Capacity.__tablename__, 'used')
    id_field = (idb.Capacity.__tablename__, 'id')
    numeric = pd.to_numeric(capacity[used_field], errors='coerce')
    invalid = numeric.isna() | numeric.lt(0.0) | numeric.gt(1.0)
    if invalid.any():
        samples = [
            f"id={row_id}, used={value!r}"
            for row_id, value in zip(
                capacity.loc[invalid, id_field].head(5),
                capacity.loc[invalid, used_field].head(5),
            )
        ]
        raise ValueError(
            "[CAPACITY_USED_OUT_OF_RANGE] capacity.used must be an "
            "occupied/unavailable share in [0.0, 1.0]; invalid rows: "
            + "; ".join(samples)
        )
    return capacity


def validate_inventory_limits(inventory_limit: pd.DataFrame) -> pd.DataFrame:
    """Validate cumulative inventory bounds before they enter model adapters."""

    if inventory_limit.empty:
        return inventory_limit

    table = idb.InventoryLimit.__tablename__
    id_field = (table, 'id')
    lower_field = (table, 'lower_bound_acc')
    upper_field = (table, 'upper_bound_acc')
    lower = pd.to_numeric(inventory_limit[lower_field], errors='coerce')
    upper = pd.to_numeric(inventory_limit[upper_field], errors='coerce')
    lower_present = inventory_limit[lower_field].notna()
    upper_present = inventory_limit[upper_field].notna()

    invalid_numeric = (
        (lower_present & lower.isna())
        | (upper_present & upper.isna())
    )
    invalid_negative = lower.lt(0).fillna(False) | upper.lt(0).fillna(False)
    invalid_order = (
        lower_present & upper_present & lower.gt(upper)
    ).fillna(False)
    invalid = invalid_numeric | invalid_negative | invalid_order
    if invalid.any():
        samples = [
            (
                f"id={row_id}, lower_bound_acc={lower_value!r}, "
                f"upper_bound_acc={upper_value!r}"
            )
            for row_id, lower_value, upper_value in zip(
                inventory_limit.loc[invalid, id_field].head(5),
                inventory_limit.loc[invalid, lower_field].head(5),
                inventory_limit.loc[invalid, upper_field].head(5),
            )
        ]
        raise ValueError(
            "[INVENTORY_LIMIT_INVALID] inventory limits must be nonnegative "
            "numbers and lower_bound_acc must not exceed upper_bound_acc; "
            "invalid rows: " + "; ".join(samples)
        )
    return inventory_limit

def demand_information_assemble(
    order_item, order_info, time_unit, product
) -> pd.DataFrame:
    df = pd.merge(
        order_item, order_info, how='left',
        left_on=[(idb.OrderItem.__tablename__, 'information')],
        right_on=[(idb.OrderInformation.__tablename__, 'id')],
        left_index=False, right_index=False,
        sort=False, copy=False,
        indicator=False, validate=None
    )

    df = pd.merge(
        df, time_unit, how='left',
        left_on=[(idb.OrderItem.__tablename__, 'delivery_time')],
        right_on=[(idb.TimeUnit.__tablename__, 'id')],
        left_index=False, right_index=False,
        sort=False, copy=False,
        indicator=False, validate=None
    )

    df = pd.merge(
        df, product, how='left',
        left_on=[(idb.OrderItem.__tablename__, 'product')],
        right_on=[(idb.Product.__tablename__, 'id')],
        left_index=False, right_index=False,
        sort=False, copy=False,
        indicator=False, validate=None
    )

    return df

def kitting_information_assemble(
        kitting_information, time_unit, material
) -> pd.DataFrame:
    """ 齐套信息 """

    if kitting_information.empty:
        return pd.DataFrame()

    df = pd.merge(
        kitting_information, material, how='left',
        left_on=[(idb.KittingInformation.__tablename__, 'material')],
        right_on=[(idb.Material.__tablename__, 'id')],
        left_index=False, right_index=False,
        sort=False, copy=False,
        indicator=False, validate=None
    )

    df = pd.merge(
        df, time_unit, how='left',
        left_on=[(idb.KittingInformation.__tablename__, 'time_unit')],
        right_on=[(idb.TimeUnit.__tablename__, 'id')],
        left_index=False, right_index=False,
        sort=False, copy=False,
        indicator=False, validate=None
    )

    return df

def ingredient_assemble(
        ingredient, material, process
) -> pd.DataFrame:
    """ BOM 信息: 定义物料与产品间的对应关系 """

    df = pd.merge(
        ingredient, material, how='left',
        left_on=[(idb.Ingredient.__tablename__, 'material')],
        right_on=[(idb.Material.__tablename__, 'id')],
        left_index=False, right_index=False,
        sort=False, copy=False,
        indicator=False, validate=None
    )
    df = pd.merge(
        df, process, how='inner',
        left_on=[(idb.Ingredient.__tablename__, 'process')],
        right_on=[(idb.Process.__tablename__, 'id')],
        left_index=False, right_index=False,
        sort=False, copy=False,
        indicator=False, validate=None
    )

    return df

def capacity_information_assemble(
    capacity, time_unit, workcenter
) -> pd.DataFrame:

    df = pd.merge(
        capacity, time_unit, how='left',
        left_on=[(idb.Capacity.__tablename__, 'time_unit')],
        right_on=[(idb.TimeUnit.__tablename__, 'id')],
        left_index=False, right_index=False, sort=False, copy=False,
        indicator=False, validate=None
    )

    df = pd.merge(
        df, workcenter, how='left',
        left_on=[(idb.Capacity.__tablename__, 'workcenter')],
        right_on=[(idb.WorkCenter.__tablename__, 'id')],
        left_index=False, right_index=False, sort=False, copy=False,
        indicator=False, validate=None
    )

    return df

def process_information_assemble(
    process_item, process_route
) -> pd.DataFrame:
    """ 加工信息：产品与加工路径间的关系
      每个产品可以对应多条加工路径
    """

    df = pd.merge(
        process_item, process_route, how='left',
        left_on=[(idb.Process.__tablename__, 'route')],
        right_on=[(idb.ProcessRoute.__tablename__, 'id')],
        left_index=False, right_index=False, sort=False, copy=False,
        indicator=False, validate=None
    )

    return df

def process_route_assemble(
    # process_route_item, process_route, workcenter, product
    adaptor, process, route, workcenter, product
) -> pd.DataFrame:
    """ 工艺路径: 工艺路径中各工序的信息 """

    df = pd.merge(
        adaptor, process, how='left',
        left_on=[(idb.ProcessAdaptor.__tablename__, 'process')],
        right_on=[(idb.Process.__tablename__, 'id')],
        left_index=False, right_index=False, sort=False, copy=False,
        indicator=False, validate=None
    )

    df = pd.merge(
        df, route, how='left',
        left_on=[(idb.Process.__tablename__, 'route')],
        right_on=[(idb.ProcessRoute.__tablename__, 'id')],
        left_index=False, right_index=False, sort=False, copy=False,
        indicator=False, validate=None
    )

    df = pd.merge(
        df, workcenter, how='left',
        left_on=[(idb.ProcessAdaptor.__tablename__, 'workcenter')],
        right_on=[(idb.WorkCenter.__tablename__, 'id')],
        left_index=False, right_index=False, sort=False, copy=False,
        indicator=False, validate=None
    )

    df = pd.merge(
        df, product, how='left',
        left_on=[(idb.ProcessRoute.__tablename__, 'product')],
        right_on=[(idb.Product.__tablename__, 'id')],
        left_index=False, right_index=False, sort=False, copy=False,
        indicator=False, validate=None
    )

    return df


@dataclasses.dataclass(frozen=True)
class BusinessDataWrapper:
    """ 基础数据接口: 用于传入模型
    """

    time_unit: pd.DataFrame=dataclasses.field(default_factory=pd.DataFrame)
    product: pd.DataFrame=dataclasses.field(default_factory=pd.DataFrame)
    workcenter: pd.DataFrame=dataclasses.field(default_factory=pd.DataFrame)
    material: pd.DataFrame=dataclasses.field(default_factory=pd.DataFrame)
    demand: pd.DataFrame=dataclasses.field(default_factory=pd.DataFrame)
    kitting: pd.DataFrame=dataclasses.field(default_factory=pd.DataFrame)
    bom: pd.DataFrame=dataclasses.field(default_factory=pd.DataFrame)
    capacity: pd.DataFrame=dataclasses.field(default_factory=pd.DataFrame)
    inventory_limit: pd.DataFrame=dataclasses.field(default_factory=pd.DataFrame)
    shared_resource: pd.DataFrame=dataclasses.field(default_factory=pd.DataFrame)
    process: pd.DataFrame=dataclasses.field(default_factory=pd.DataFrame)

    workcenter_with_process: dict=dataclasses.field(default_factory=dict)

    # GOCK 内部使用的关键属性字段顺序。
    property_fields: list=dataclasses.field(default_factory=list)

    # 数据映射层定义的业务属性名称，例如 color -> ('property_1', 'value')。
    property_mappings: dict=dataclasses.field(default_factory=dict)

    # 数据源身份信息用于授权 gate、审计和研究版样例数据 hash 校验。
    dataset_id: str = ""
    source_path: str = ""
    source_sha256: str = ""
    source_read_only: bool = True
    source_reference: str = ""
    dataset_manifest_path: str = ""
    package_edition: str = ""
    encrypted_dataset_path: str = ""
    encrypted_dataset_sha256: str = ""

    # 维护表字段, 定义gock内部需要用到的所有字段
    product_field = ('product', 'id')
    number_field = ('order_item', 'number')
    process_field = ('process', 'id')

    # 从process_route中识别出job
    job_field = [
        ('process', 'route'),
        ('process_adaptor', 'operation_number')
    ]

    def display(self) -> dict[str, pd.DataFrame]:
        return {
            'time_unit': self.time_unit,
            'product': self.product,
            'workcenter': self.workcenter,
            'material': self.material,
            'demand': self.demand,
            'kitting': self.kitting,
            'bom': self.bom,
            'capacity': self.capacity,
            'inventory_limit': self.inventory_limit,
            'shared_resource': self.shared_resource,
            'process': self.process
        }


def import_business_data(
        db_file: str,
        filter_by_demand: bool=True,  # 通过需求过滤数据
        property_mappings: dict | None=None,
        read_only: bool=True,
        dataset_id: str="",
        source_reference: str="",
        dataset_manifest_path: str="",
) -> BusinessDataWrapper:
    """读取完整接口数据，并记录数据源身份。

    ``read_only=True`` 使用 SQLite URI 的只读模式打开 data.db。
    这不是 license 的唯一安全边界，但它能保证 DecisioCore 默认不把
    求解结果或运行态数据写回标准数据模型，并为 GOCK 研究版 hash gate
    提供 ``source_sha256`` 与 ``source_read_only`` 元数据。
    """

    db_path = Path(db_file).expanduser().resolve()
    research_payload = None
    if not db_path.exists():
        try:
            from .research_dataset import load_research_dataset_payload
        except ImportError:  # pragma: no cover - direct script support
            from data_layer.research_dataset import load_research_dataset_payload
        research_payload = load_research_dataset_payload(
            db_file,
            source_reference=source_reference,
            dataset_manifest_path=dataset_manifest_path,
        )

    if research_payload is None:
        source_sha256 = _sha256_file(db_path)
        engine = _create_sqlite_engine(db_path, read_only=read_only)
    else:
        source_sha256 = research_payload.source_sha256
        engine = _create_sqlite_memory_engine(research_payload.plaintext)

    with Session(engine) as session:
        # 先获取订单中出现的产品, 用于数据过滤
        order_item = read_table(session, idb.OrderItem)
        product_ids_in_demand = set(
            order_item[('order_item', 'product')]
        )

        # 0. 读取基础数据
        time_unit = read_time_unit(session)
        product, property_fields = read_product(session)
        if filter_by_demand:
            product = product[  # 过滤产品数据
                product[('product', 'id')].isin(
                    product_ids_in_demand
                )
            ]

        workcenter = read_workcenter(session)
        material = read_material(session)

        # 1. 读取需求信息
        order_info = read_table(session, idb.OrderInformation)
        demand_information = demand_information_assemble(
            order_item, order_info, time_unit, product
        )

        # 2. 读取齐套信息
        kitting = read_table(session, idb.KittingInformation)
        kitting_information = kitting_information_assemble(
            kitting, time_unit, material
        )

        # 3. 读取产能信息
        capacity = validate_capacity_used(read_table(session, idb.Capacity))
        capacity_information = capacity_information_assemble(
            capacity, time_unit, workcenter
        )

        inventory_limit = validate_inventory_limits(
            read_inventory_limit(session)
        )
        if filter_by_demand and not inventory_limit.empty:
            inventory_limit = inventory_limit[
                inventory_limit[('inventory_limit', 'product')].isin(
                    product_ids_in_demand
                )
            ]

        shared_resource = read_shared_resource(session)

        # 4. 读取工艺路径
        process = read_table(session, idb.Process)
        adaptor = read_table(session, idb.ProcessAdaptor)
        route = read_table(session, idb.ProcessRoute)
        process_information = process_route_assemble(
            adaptor, process, route, workcenter, product
        )
        if filter_by_demand:
            process_information = process_information[
                process_information[('product', 'id')].isin(
                    product_ids_in_demand
                )
            ]

        # 5. 读取bom信息
        ingredient = read_table(session, idb.Ingredient)
        bom_information = ingredient_assemble(
            ingredient, material, process_information
        )

    if research_payload is None:
        final_sha256 = _sha256_file(db_path)
        if final_sha256 != source_sha256:
            raise RuntimeError(
                f"SQLite data source changed while reading: {db_path}"
            )

    # 对工艺按工作中心进行分组。标准数据模型允许一个工艺通过
    # process_adaptor 对应多个兼容工作中心；部分 recipe 或局部模型
    # 入口可以在预处理阶段选择投影为主工作中心视图。该投影是
    # 接入/验证策略，不是 GOCK 或标准接口的全局硬约束。
    workcenter_with_process = {}
    grouped = process_information.groupby(
        ('workcenter', 'id'), as_index=False
    )
    for workcenter_id, recodes in grouped:
        workcenter_with_process[workcenter_id] = sorted(
            recodes[('process', 'id')].values
        )

    try:
        from .property_mapping import build_property_mappings
    except ImportError:  # pragma: no cover - direct script support
        from data_layer.property_mapping import build_property_mappings

    return BusinessDataWrapper(
        time_unit=time_unit,
        product=product,
        workcenter=workcenter,
        material=material,
        demand=demand_information,
        kitting=kitting_information,
        bom=bom_information,
        capacity=capacity_information,
        inventory_limit=inventory_limit,
        shared_resource=shared_resource,
        process=process_information,
        workcenter_with_process=workcenter_with_process,
        property_fields=property_fields,
        property_mappings=build_property_mappings(
            property_fields, property_mappings
        ),
        dataset_id=str(
            dataset_id
            or (research_payload.dataset_id if research_payload else "")
            or db_path.parent.name
        ),
        source_path=(
            str(db_path) if research_payload is None
            else f"research+encrypted:{research_payload.relative_path}"
        ),
        source_sha256=source_sha256,
        source_read_only=bool(read_only),
        source_reference=str(
            source_reference
            or (research_payload.relative_path if research_payload else "")
            or db_file
        ),
        dataset_manifest_path=str(
            dataset_manifest_path
            or (research_payload.manifest_path if research_payload else "")
            or ""
        ),
        package_edition=(
            "research" if research_payload or dataset_manifest_path else ""
        ),
        encrypted_dataset_path=(
            research_payload.encrypted_dataset_path if research_payload else ""
        ),
        encrypted_dataset_sha256=(
            research_payload.encrypted_dataset_sha256 if research_payload else ""
        ),
    )



def _create_sqlite_engine(db_path: Path, *, read_only: bool=True):
    if read_only:
        uri = f"file:{db_path.as_posix()}?mode=ro&immutable=1"
        return create_engine(
            "sqlite://",
            creator=lambda: sqlite3.connect(uri, uri=True),
        )
    return create_engine(f"sqlite:///{db_path}?charset=utf8")


def _create_sqlite_memory_engine(payload: bytes):
    try:
        from .research_dataset import sqlite_memory_connection
    except ImportError:  # pragma: no cover - direct script support
        from data_layer.research_dataset import sqlite_memory_connection
    return create_engine(
        "sqlite://",
        creator=lambda: sqlite_memory_connection(payload),
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def import_planning_result(
        dbfile: str
) -> pd.DataFrame:
    engine = create_engine(f'sqlite:///{dbfile}?charset=utf8')
    session = Session(engine)
    return session.query(idb.PlanningResult).all()

def save_planning_result(
        dbfile: str, recodes
) -> None:
    with Session(
            create_engine(f'sqlite:///{dbfile}?charset=utf8')
    ) as session:
        normalized = []
        valid_process_ids = {
            row[0] for row in session.query(idb.Process.id).all()
        }
        for recode in recodes:
            process_id = recode.process
            # GOCK circular-sequence output uses 10000000 for an empty slot.
            # The standard data contract represents an unbound slot as NULL.
            if process_id == 10000000:
                process_id = None
            elif process_id is not None and process_id not in valid_process_ids:
                raise ValueError(
                    "[PLANNING_RESULT_PROCESS_NOT_FOUND] "
                    f"planning_result.process={process_id!r} does not reference "
                    "an existing process"
                )
            normalized.append((recode, process_id))

        session.query(idb.PlanningResult).delete()  # 表覆盖
        # session.execute("TRUNCATE TABLE planning_result")

        for recode, process_id in normalized:
            item = idb.PlanningResult(
                workcenter=recode.workcenter,
                time_unit=recode.time_unit,
                process=process_id,
                number=recode.number,
                value_1=recode.value_1,
                value_2=recode.value_2,
                value_3=recode.value_3
            ); session.add(item)
        session.commit()
