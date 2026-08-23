# Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved.
# DecisioWorks - openaps@163.com

"""
SQLite schema definitions migrated from the original Interface.IDataBase module.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from sqlalchemy import (
    # func,
    Identity,
    ForeignKey,
    Integer,
    # Float,
    # String,
    # DateTime
)
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    registry,
    relationship,
    # DeclarativeBase,
    declarative_mixin
)


# Schema version for the standardized data-layer contract.
schema_version = "1.0.0"        # 数据接口的版本
reg = registry()


@reg.mapped_as_dataclass(unsafe_hash=True)
class TimeUnit:
    """ 离散时间单元

    Attributes:
        :id:
        :offset: 表示时间单元的顺序
        :scale: e.g. 8*60*60 seconds
        :status: in (-1, 0, 1), 1表示正常，0表示不可用，-1为特殊情形
    """

    __tablename__ = "time_unit"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    offset: Mapped[int] = mapped_column(nullable=False, default=0)
    scale: Mapped[int] = mapped_column(nullable=False, default=8*60*60)
    status: Mapped[int] = mapped_column(nullable=False, default=1)


@dataclass
@declarative_mixin
class Property:
    """ 预留属性字段基类(所有扩展属性的基类)

    Attributes:
        :name: 扩展属性名称, 如: 颜色
        :code: 扩展属性唯一编码(用于属性分类), 如:
               1 表示产品型号; 2 表示产品配置; 3 表示颜色等
        :value: 扩展属性值，如: 红色
        :is_key: 是否为关键字段(在需求中描述一个产品的必要字段)
    """

    name: Mapped[str] = mapped_column(nullable=False, default='')
    code: Mapped[Optional[str]] = mapped_column(default='')
    value: Mapped[Optional[float]] = mapped_column(default=None)

    is_key: Mapped[bool] = mapped_column(
        nullable=False, default=False
    )


@reg.mapped_as_dataclass(unsafe_hash=True)
class Property_1(Property):
    __tablename__ = "property_1"
    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )


@reg.mapped_as_dataclass(unsafe_hash=True)
class Property_2(Property):
    __tablename__ = "property_2"
    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )


@reg.mapped_as_dataclass(unsafe_hash=True)
class Property_3(Property):
    __tablename__ = "property_3"
    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )


# @reg.mapped_as_dataclass(unsafe_hash=True)
# class Property_inventory(Property):
#     """ 库存信息

#     Attributes:
#         :capacity: 库存容量
#         :safty_inventory: 安全库存
#         :binding: 库存共用表示, 默认 None 表示不共用
#     """

#     __tablename__ = "property_inventory"
#     id: Mapped[int] = mapped_column(
#         Integer, Identity(), init=False, primary_key=True
#     )

#     safty_inventory: Mapped[int] = mapped_column(nullable=False, default=0)
#     capacity: Mapped[int] = mapped_column(nullable=True, default=None)
#     binding: Mapped[int] = mapped_column(nullable=True, default=None)


# 根据具体情况，自定义属性字段
# @reg.mapped_as_dataclass(unsafe_hash=True)
# class Property_n(Property):
#     __tablename__ = "property_n"


@reg.mapped_as_dataclass(unsafe_hash=True)
class Product:
    """ 制品/零部件信息

    Attributes:
        :id: 数据库表索引
        :name: 制品/零部件名称
        :code: 制品/零部件唯一编码
        :vin:  所属成品的唯一编码
        :prop_i: 第i个扩展属性信息
    """

    __tablename__ = "product"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    # 制品名称
    name: Mapped[str] = mapped_column(nullable=False, default='')
    # 制品/零部件的唯一编码
    code: Mapped[str] = mapped_column(default='')
    # 所属成品的唯一编码，通常对应交付品(多个零部件经过组装形成)的编码
    vin:  Mapped[Optional[str]] = mapped_column(
        default=''
        # nullable=True, default=None
        # default=str(uuid.uuid4())
        # default_factory=uuid.uuid4
    )

    property_1: Mapped[Optional[int]] = mapped_column(
        ForeignKey("property_1.id"), default=None
    )
    property_2: Mapped[Optional[int]] = mapped_column(
        ForeignKey("property_2.id"), default=None
    )
    property_3: Mapped[Optional[int]] = mapped_column(
        ForeignKey("property_3.id"), default=None
    )
    # 用户自定义扩展属性字段
    # property_n: Mapped[Optional[int]] = mapped_column(
    #     ForeignKey("property_n.id"), default=None
    # )

    def __eq__(self, other):
        if not isinstance(other, Product):
            return NotImplemented
        return other.code == self.code


@reg.mapped_as_dataclass(unsafe_hash=True)
class InventoryLimit:
    """ 库存限制条件

    Attributes:
        :product: 对应的产品
        :time_unit: 对应的时间单元
        :binding: 值相同表示库存共用, 为None时表示不存在共用情况
        :upper_bound_acc: 产品在对应时间单元的累加生产数量上限
        :lower_bound_acc: 产品在对应时间单元的累加生产数量下限
        :urgency: 紧迫性程度

    Notes:
        1. 考虑库存容量限制时，可根据当前库存量、库存最大容量、出库计划以及
           入库计划计算出对应各时段的 upper_bound_acc 值
        2. 安全库存、最低补库要求等业务边界可折算为 lower_bound_acc
        3. 当考虑库存周转率时，可根据库存情况设定 urgency 值
    """

    __tablename__ = "inventory_limit"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    product: Mapped[int] = mapped_column(
        ForeignKey("product.id"), nullable=False
    )
    time_unit: Mapped[int] = mapped_column(
        ForeignKey("time_unit.id"), nullable=False
    )

    binding: Mapped[int] = mapped_column(nullable=True, default=None)
    upper_bound_acc: Mapped[int] = mapped_column(nullable=True, default=None)
    lower_bound_acc: Mapped[int] = mapped_column(nullable=True, default=None)
    urgency: Mapped[float] = mapped_column(default=0.)



@reg.mapped_as_dataclass(unsafe_hash=True)
class OrderInformation:
    """ 订单(头)信息

    Attributes:
        :id: 数据库表索引
        :description: 订单描述
        :priority: (保证交付)优先级
        :code: 订单的唯一编码[可选]
        :create_at: 创建时间[可选]
    """

    __tablename__ = "order_info"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    description: Mapped[str] = mapped_column(default='')
    priority: Mapped[int] = mapped_column(default=0)

    code: Mapped[Optional[str]] = mapped_column(default='')
    created_at: Mapped[Optional[datetime]] = mapped_column(
        # insert_default=func.utc_timestamp(),
        default=None
    )


@reg.mapped_as_dataclass(unsafe_hash=True)
class OrderItem:
    """ 订单内容信息: 一个订单可包含多个订单条目

    Attributes:
        :id: 数据库表索引
        :product: 所属订单中包含的具体制品信息
        :information: 所属订单
        :delivery_time: 交付时间
        :number: 交付数量
    """

    __tablename__ = "order_item"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    product: Mapped[int] = mapped_column(
        ForeignKey("product.id"), nullable=False
    )
    information: Mapped[int] = mapped_column(
        ForeignKey("order_info.id"), nullable=False
    )

    delivery_time: Mapped[int] = mapped_column(
        Integer, ForeignKey("time_unit.id"),
        nullable=True, default=None
    )

    # delivery_time: Mapped[Optional[datetime]] = mapped_column(
    #     DateTime,
    #     # insert_default=func.utc_timestamp(),
    #     default=None
    # )

    number: Mapped[int] = mapped_column(default=0)


@reg.mapped_as_dataclass(unsafe_hash=True)
class WorkCenter:
    """ 工作中心

    Attributes:
        :type: 工作中心的类型(用户自定义)，注: 叶子节点为0, 否则非0
        :station_count: 工位数量, 默认为1
             如冲压产线、循环产能、热处理加工等，
             产线具有固定的工位数，而每个工位可以配置
             不同的产能。优化就是得到最优产能配置
        :equippint_time: 配置时长
        :parallelism: 设备并行数
        :parent_id: 父工作中心 id
        :children: 子工作中心 id list
    """

    __tablename__ = "workcenter"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    name: Mapped[str] = mapped_column(default='')
    code: Mapped[Optional[str]] = mapped_column(default='')
    type: Mapped[int] = mapped_column(default=0)
    parallelism: Mapped[int] = mapped_column(default=1)
    station_count: Mapped[int] = mapped_column(default=1)
    equipping_time: Mapped[float] = mapped_column(default=0)

    parent_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("workcenter.id"), default=None
    )
    # Relationship to itself for the hierarchical structure
    children = relationship(
        "WorkCenter", backref="parent", remote_side=[id]
    )


@reg.mapped_as_dataclass(unsafe_hash=True)
class SharedResource:
    """ 共享资源

    Attributes:
       :binding: 待绑定共享资源
       :to: 绑定到工作中心

    Notes:
       共享资源同样表示为工作中心, 其可使用情况表示为产能
    """

    __tablename__ = "shared_resource"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    binding: Mapped[Optional[int]] = mapped_column(
        ForeignKey("workcenter.id"), default=None
    )
    to: Mapped[Optional[int]] = mapped_column(
        ForeignKey("workcenter.id"), default=None
    )


@reg.mapped_as_dataclass(unsafe_hash=True)
class ProcessRoute:
    """ 工艺路径: 一个product成品需要的所有加工工序

    Attributes:
      :priority: 优先级
    
    Notes:
        product (1) <- -> (n) route
        不存在两个 product 对应同一个 route!
    """
    __tablename__ = "process_route"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    product: Mapped[int] = mapped_column(
        Integer, ForeignKey("product.id")
    )
    name: Mapped[str] = mapped_column(default='')
    code: Mapped[str] = mapped_column(default='')
    priority: Mapped[int] = mapped_column(default=0)
    description: Mapped[str] = mapped_column(nullable=True, default='')

@reg.mapped_as_dataclass(unsafe_hash=True)
class Process:
    """ 工序/工步

    Attributes:
        :id: 数据库表索引
        :route: 所属工艺路径
        :name: 工序名称
        :code: 工序编码
        :operation_number: 表示该job在所属工艺路径中的工序
            在相同的工艺路径以及工作中心条件下，具有唯一性(不存在重复情形)
        :seqno: 加工顺序[相同顺序数的多个工序表示无序列要求——可并行加工]
            Example: [1,2,3,3,3,4,5,6,6,7,8,...]
    """
    __tablename__ = "process"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    # 指定route的同时，也唯一指定了product
    route: Mapped[int] = mapped_column(ForeignKey("process_route.id"))

    name: Mapped[str] = mapped_column(default='')
    code: Mapped[str] = mapped_column(nullable=True, default='')

    # 工序数表示该工艺在所属路径中的唯一编号
    operation_number: Mapped[int] = mapped_column(
        nullable=False, default=1
    )
    # 加工顺序表示在所属工艺路径中的加工顺序
    seqno: Mapped[int] = mapped_column(nullable=False, default=1)


@reg.mapped_as_dataclass(unsafe_hash=True)
class ProcessAdaptor:
    """ 工序适配器: 将工序绑定到具体的工作中心(可绑定多个工作中心)

    Attributes:
        :id: 数据库表索引
        :process: 待绑定工序 id
        :workcenter: 要绑定到的工作中心 id
        :priority: 优先级
        :wip_buffer_size: 对应的在制品缓存区的容量[可选]
        :productivity: 一次加工的出件率，如: 一次冲压可以出多个零件
        :processing_time: 一次加工需要花费的时间(默认以秒为单位)
            生产节拍需要转化为加工时长
        :setup_time: 工艺切换时长
        :batch_size: 单次加工的整批量/倍数加工
             需要保持为 :productivity: 的整数倍
        :OEE: Overall Equipment Effectiveness
        :binding: 并行加工标识
            binding值相同的jobs，表示它们一起加工
            binding值唯一或为None时，表示非一起加工
    """
    __tablename__ = "process_adaptor"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    process: Mapped[Optional[int]] = mapped_column(
        ForeignKey("process.id"), default=None
    )

    workcenter: Mapped[Optional[int]] = mapped_column(
        ForeignKey("workcenter.id"), default=None
    )

    priority: Mapped[int] = mapped_column(default=0)

    # WIP buffer size (在制品缓存容量)
    wip_buffer_size: Mapped[int] = mapped_column(default=0)

    # 单次加工的出件数量
    productivity: Mapped[int] = mapped_column(
        nullable=False, default=1
    )

    # 单次加工的时长，生产节拍需要转换为加工时长
    processing_time: Mapped[float] = mapped_column(
        nullable=False, default=0.0
    )

    # 工艺切换时长
    setup_time: Mapped[float] = mapped_column(
        nullable=False, default=0.0
    )

    # 单次加工的整批量/倍数加工
    batch_size: Mapped[int] = mapped_column(nullable=False, default=1)

    # Overall Equipment Effectiveness
    OEE: Mapped[int] = mapped_column(nullable=False, default=100)

    # binding值相同，则同步加工; binding值为None时，表示非同步加工
    binding: Mapped[int] = mapped_column(nullable=True, default=None)


@reg.mapped_as_dataclass(unsafe_hash=True)
class Material:
    """ 物料信息

    notes: 具有配套策略时，此处表示配套后的物料
        此处不处理物料的配套逻辑
    """

    __tablename__ = "material"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    code: Mapped[str] = mapped_column(default='')
    name: Mapped[str] = mapped_column(default='')

    # 供应商编码
    vendor: Mapped[str] = mapped_column(default='')

    # 可替换物料间具有相同的substitute值
    substitute: Mapped[int] = mapped_column(nullable=True, default=None)
    # 相关联物料
    binding: Mapped[int] = mapped_column(nullable=True, default=None)

    # 预留扩展字段，用于扩展外键——用于应对物料管理的复杂性
    extend: Mapped[int] = mapped_column(
        nullable=True, default=None
    )


@reg.mapped_as_dataclass(unsafe_hash=True)
class Ingredient:
    """ 配料(BOM)信息
    ProcessRouteItem 与 Material 的对应关系(many to many)

    Attributes:
        :id: 数据库表索引
        :process: 加工工序
        :material: 制品所需的物料信息
        :number: 该制品所需该物料的数量
        :priority: 配套优先级
    """

    __tablename__ = "ingredient"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    # 特别注意: bom信息是直接与加工工艺/工序相关联的
    process: Mapped[int] = mapped_column(
        Integer, ForeignKey("process.id")
    )
    material: Mapped[int] = mapped_column(
        Integer, ForeignKey("material.id")
    )
    number: Mapped[int] = mapped_column(default=0)
    priority: Mapped[int] = mapped_column(default=0)


@reg.mapped_as_dataclass(unsafe_hash=True)
class KittingInformation:
    """ 齐套信息: 在 time_unit 代表的时间, material 已备好的数量 number

    Attributes:
        :id: 数据库表索引
        :time_unit: 对应的时间单元
        :material: 对应的物料
        :number: 已备好的数量
    """

    __tablename__ = "kitting_information"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    time_unit: Mapped[int] = mapped_column(
        Integer, ForeignKey("time_unit.id")
    )
    material: Mapped[int] = mapped_column(
        Integer, ForeignKey("material.id")
    )
    number: Mapped[int] = mapped_column(Integer, default=0)


@reg.mapped_as_dataclass(unsafe_hash=True)
class Capacity:
    """产能日历：通常只需要保存 ``used`` 不为零的记录。

    Attributes:
        :id: 数据库表索引
        :workcenter: 针对某个工作中心
        :time_unit: 在指定的时间单元内
        :used: 该时间单元内已占用/不可用的产能比例，取值范围为 [0.0, 1.0]
    """
    __tablename__ = "capacity"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    time_unit: Mapped[int] = mapped_column(
        Integer, ForeignKey("time_unit.id")
    )
    # scale: Mapped[int] = mapped_column(default=8*60*60)
    # status: Mapped[int] = mapped_column(default=1)
    used: Mapped[float] = mapped_column(default=0.)

    # 如果设备或产线的生产日历与全局生产日历不一致，则设置对应设备或产线的可用情况
    workcenter: Mapped[Optional[int]] = mapped_column(
        ForeignKey("workcenter.id"), default=None
    )


@reg.mapped_as_dataclass(unsafe_hash=True)
class DecisionNode:
    """ 决策节点, 构成树形决策结构的元素

    Attributes:
        :name: 决策节点名称
        :code: 决策节点编码
        :parent_id: 父节点id
        :children: 子节点id列表
    """

    __tablename__ = "decision_node"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    name: Mapped[str] = mapped_column(default='')
    code: Mapped[Optional[str]] = mapped_column(default='')
    parent_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("decision_node.id"), default=None
    )
    # Relationship to itself for the hierarchical structure
    children = relationship(
        "DecisionNode", backref="parent", remote_side=[id]
    )


@reg.mapped_as_dataclass(unsafe_hash=True)
class PlanningResult:
    """ 规划结果的标准化模版

    Attributes:
        :id: 数据库表索引
        :workcenter: 工作中心id (针对一个工作中心的计划结果)
        :time_unit: 在指定的时间单元内
        :process: 对应的工艺/工序
        :number: 完成的加工数量(注: 加工次数 * 出件率 = 产出数量)
    """

    __tablename__ = "planning_result"

    id: Mapped[int] = mapped_column(
        Integer, Identity(), init=False, primary_key=True
    )

    workcenter: Mapped[Optional[int]] = mapped_column(
        ForeignKey("workcenter.id"), default=None
    )
    time_unit: Mapped[int] = mapped_column(
        ForeignKey("time_unit.id"), default=None
    )
    process: Mapped[Optional[int]] = mapped_column(
        ForeignKey("process.id"), default=None
    )
    number: Mapped[int] = mapped_column(default=0)

    # 保留字段
    value_1: Mapped[int] = mapped_column(default=0)
    value_2: Mapped[int] = mapped_column(default=0)
    value_3: Mapped[int] = mapped_column(default=0)
