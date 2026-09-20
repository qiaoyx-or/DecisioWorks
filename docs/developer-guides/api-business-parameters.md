# DecisioCore 业务参数详解

[开发手册](api-development-guide.md) · [接口索引](api-reference.md) · [结果参考](api-results-and-errors.md)

适用版本：1.4.0。下面的“默认值”指 DecisioCore 调用层在字段缺省时的处理，配套 YAML 可以覆盖这些值。参数取值还应符合所用模型、求解器与授权的要求。

## 1. 配置放在哪里

建议每个业务域只保留一个配置来源：

```text
ctx.inputs.data_acquisition       数据读取
ctx.inputs.production.engine_type 模型类型
ctx.inputs.production.planning   workshop 参数
ctx.inputs.production.scheduling circular_sequence 参数
ctx.inputs.objective_system      通用目标治理
ctx.inputs.marginal_control       经验、规则与偏好
ctx.inputs.planning_system        计划反馈与释放
```

生产配置解析也接受 `metadata` 和单动作 `params`。同名来源的处理总体上是 `inputs` 后 `metadata` 后 `params`；此外，顶层场景别名可覆盖 `production` 中的场景配置。嵌套字典按整体替换处理，并非递归合并。应用只使用上面的推荐位置，可以避免难以追踪的覆盖关系。改权重时先复制完整的 `objective`，不要无意删除其他目标项。

使用嵌套的 `planning` 或 `scheduling` 后，`solver`、`objective`、`dispatch` 等场景字段均放在该子配置中。例如计划结果导出使用 `production.planning.dispatch.result_file`。同处于 `production` 下的平层场景字段不会自动补入已选定的子配置。

## 2. 数据读取

| 字段 | 类型 | 必填 / 默认 | 使用说明 |
|---|---|---|---|
| `source` | `str` | 必填 | SQLite 文件或数据层支持的数据源；推荐绝对路径 |
| `source_type` | `str` | 可选，由数据层识别 | SQLite 样例显式用 `sqlite`；其他来源需按数据层对应适配器配置 |
| `read_only` | `bool` | `True` | 示例保持只读；结果写到独立文件 |
| `filter_by_demand` | `bool` | 缺省交给数据层 | 是否按需求筛选；建议明确填写，不能拿筛选后行数代替源表行数 |
| `validation_mode` | `str` | `none` | 推荐显式用 `engine_ready` 或 `contract` |
| `validate` | `bool` | `False` | 简写；`True` 等价 `engine_ready`，`False` 等价 `none` |
| `property_mappings` | `dict[str, str]` | 可选 | 如 `{"color": "property_1"}`；业务属性名称供排程配置引用 |
| `contract_key` | `str` | `business_data` | `ctx.derived` 中的数据对象键，改名后同步 `production.business_data_key` |
| `encoding` | `str` | 缺省交给来源适配器 | 文本数据源编码；SQLite 不需要 |
| `dataset_id` | `str` | 可选 | 数据集身份信息，不决定是否可以求解 |
| `dataset_manifest_path` | `str` | 可选 | 数据清单路径；与来源及映射保持一致 |

必须使用真正的布尔值。Python 的 `bool("false")` 为真，不能把字符串 `"false"` 用作 `read_only` 或 `filter_by_demand`。

### 校验模式的含义

| 模式 | 当前调用层检查 | 适合用途 |
|---|---|---|
| `none` | 不执行此层校验，状态为 `not_run` | 明确自行负责校验的受控调用 |
| `contract` | 业务对象所需集合是否存在，核心集合是否为空；非空原始表字典也可通过 | 接入阶段检查数据表达 |
| `engine_ready` | 在对象结构基础上检查时间、制品、资源、需求、产能、工序等必要集合非空；原始表字典不能直接充当引擎业务对象 | 生产能力调用前检查 |

优先级为 `validation_mode` → `validate_mode` → `validate`；未设置前述值且启用 `contract_validate` 时采用 `contract`。新代码使用 `validation_mode` 即可，不必同时设置多个别名。

`engine_ready` 是这一校验函数的检查级别，不是可行性证明，也不能代替数据集的完整语义校验报告。读取失败或校验失败后，不应继续求解，即使 `derived.business_data` 已存在。

## 3. 两种生产模型的公共参数

下表除 `engine_type`、`business_data_key`、`source` 外，均放在选定的 `planning` 或 `scheduling` 中。

| 字段 | 类型 / 默认 | 约束与作用 |
|---|---|---|
| `engine_type` | `str` / `workshop` | 新代码明确填写 `workshop` 或 `circular_sequence` |
| `business_data_key` | `str` / `business_data` | 使用上游读取好的业务对象 |
| `source` | `str` / 可选 | 保持与数据读取来源相同；部分依赖既有计划的功能需要来源路径，不能靠此字段替代数据读取动作 |
| `solver.threads` | `int` / 无统一调用层默认值 | 显式提供正整数，不能超过所用模型、授权和运行环境允许值 |
| `solver.time_limit` | `int` / 无统一调用层默认值 | 单次求解秒数，建议显式提供正整数；不含前后处理的总耗时 |
| `iterations` | `int` / `0` | 建议非负；非 CSP 时额外运行次数，总求解次数为 `1 + iterations` |
| `constraints.CSP` | `bool` / `False` | 开启后走可行性路径，不应用通常的目标迭代逻辑 |
| `objective` | `dict[str, float]` / 空映射 | 名称必须对应当前模型已构建的目标材料 |
| `initial_objective_overrides` | `dict[str, float]` / 空映射 | 只覆盖首次求解权重；后续迭代恢复正式权重。`iterations=0` 时必须特别核对此项 |
| `filter_zero_values` | `bool` / `True` | 恢复结果时是否过滤零值；有记录不等于每行都是实际生产任务 |
| `preprocess` | `dict` / 默认不启用 | 场景预处理；示例注塑配方启用批量和出件率检查，新数据不要盲目照搬 |
| `dispatch.result_file` | `str` / 未配置 | 推荐独立 `.json` 绝对路径；不配置时结果导出动作返回 `SKIPPED` |

`solver` 中未列出的键会继续交给适配层处理，使用前需确认对应模型支持。线程数和时限上限以当前授权为准，示例值仅用于演示配置。`max_workers` 是 DAG 动作并发数，与求解线程数不同。

### 权重方向

内置生产路径最终按加权目标进行优化。简单数值配置中，正权重表达最小化对应材料，负权重表达偏向最大化对应材料。具体方向还必须结合材料的符号定义：`job_bias` 是累计产出减累计需求，负权重不是“负的欠交件数”。分析界面应显示实际量与审计后的有效权重，不能直接把加权分值当成业务 KPI。

## 4. 生产计划 `planning`

### 约束开关

| `constraints` 内字段 | 类型 / 默认 | 含义 |
|---|---|---|
| `enable_capacity_cons` | `bool` / `True` | 构建产能约束 |
| `capacity_soft` | `bool` / `True` | 选择软产能；设为 `False` 使用硬产能。软约束结果仍需检查超载 |
| `enable_demand_cons` | `bool` / `True` | 构建需求约束与对应偏差材料 |
| `demand_cons_mode` | `int` / `0` | `0` 总量可增减；`1` 总量不增；`2` 总量不减；`3` 总量刚好完成。总量满足不等于每个时段准时 |
| `enable_inventory_cons` | `bool` / `False` | 构建库存周转上限约束，需要对应数据 |
| `enable_kitting_cons` | `bool` / `False` | 构建工序级物料齐套约束 |
| `enable_shared_resource_cons` | `bool` / `False` | 启用共享资源约束，需要资源绑定和窗口数据 |
| `shared_resource.strict` | `bool` / `True` | 启用共享资源时使用的严格处理选项 |
| `enable_window_quantity_bounds` | `bool` / `False` | 启用指定对象、时间窗口的数量上下界 |
| `window_quantity_bounds` | `list` 或 `dict` / 空 | 规则必须包含可识别对象、窗口与数量限制；结构见适配层及配套样例 |
| `finetune.enabled` | `bool` / `False` | 围绕既有计划调整需求偏差 |
| `finetune.initial_values_from` | `str` / 空 | 使用 `planning_result` 从标准接口既有计划构造参考值 |
| `finetune.radius` | `int` / `-1` | 偏差调整半径，`-1` 表示最大半径；不是分钟数 |

FineTune 的参考来自输入中的既有计划，不会因为上一轮运行生成了文件，就自动使用该文件作为新基线。先核对 `metadata.production` 中的实际配置与运行证据，再判断该功能是否生效。

### 常用目标

| 名称 | 含义及使用条件 |
|---|---|
| `job_bias` | 累计需求偏差材料，需要需求构建；不能当作期末短缺量 |
| `waittime` | 模型等待材料；与从恢复计划重建的设置/等待增量分开解释 |
| 其他目标名称 | 由适配器已构建的材料及目标系统映射决定；应核对目标材料状态与结果审计，不靠任意命名新增能力 |

入门推荐保留 `production_planning.yaml` 的约束配置，仅修改目标权重和求解资源。共享资源、维护班制、窗口数量和 FineTune 应作为下一步专题接入，分别阅读 `example_shared_resource_planning`、`example_shift_maintenance_planning`、`example_finetune_planning` 等配方及相关模块文档。

## 5. 循环序列排程 `scheduling`

| 字段 | 类型 / 调用层默认 | 作用 |
|---|---|---|
| `workcenter` | `int` / `2` | 选择具有实际工序和产能的资源，不要把这个示例默认值当作本厂设备编码 |
| `sequence_length` | `int` / `40` | 每轮序列位置数 |
| `cycle_count` | `int` / `3` | 产能循环次数 |
| `setup_mode` | `int` / `1` | 变量模式枚举：1 整数，2 布尔，3 数值；示例采用 1，其他模式需确认模型与数据适用性 |
| `setup_parameters` | `dict` / 可选 | 高级初始化参数；存在时替代由上述字段构造的设置，入门不建议混用 |
| `constraints.enable_demand_cons` | `bool` / `True` | 需求约束 |
| `constraints.enable_capacity_cons` | `bool` / `True` | 指定资源的产能约束 |
| `constraints.enable_sequence_changeover_cons` | `bool` / `True` | 同一连续加工序列的相邻切换，跨显示循环边界仍按连续顺序解释 |
| `constraints.enable_circular_changeover_cons` | `bool` / `True` | 相邻产能循环对应位置的状态切换 |
| `apply_inventory_cons` | `bool` / `False` | 当前排程构建器实际读取的库存约束开关；放在 `scheduling` 中 |

**排程与计划使用不同的约束配置。** 排程库存约束使用 `scheduling.apply_inventory_cons`，而不是 `constraints.enable_inventory_cons`；当前排程构建器也不单独读取 `enable_circular_capacity_cons`。物料齐套在任务释放前由上游确认。

资源、位置数和循环数可能按可用数据归一化。运行后检查 `metadata.production.scheduling_setup_normalization` 中的 `requested_*`、`selected_*`、`eligible_workcenters` 和 `station_count`，展示实际生效参数。

### 切换参数

以下字段分别放在 `changeover.sequence` 和 `changeover.circular`。

| 字段 | 类型 / 默认 | 说明 |
|---|---|---|
| `property` | `str` / `color` 或 `container_capacity` | 数据读取阶段映射的业务属性 |
| `name` | `str` / `color` 或 `capacity` | 目标材料名称，与 `objective` 的键对应 |
| `field_values` | `list` / `None` | 限定哪些属性值计入材料；列表外对象仍可能被排程，不是生产白名单 |
| `ref_values` | 二维数值数组 / `None` | 形状 `(n, 2)`；表示真实初始资源状态，不从候选制品臆造 |
| `weights`、`forbidden` | 规则集合 / 空 | 成对切换代价与禁用关系的规则分析配置；状态 `interface_ready_solver_pending` 表示该规则尚未进入当前求解约束 |
| `directed` | `bool` / `True` | 是否区分切换方向 |
| `default_weight`、`same_weight`、`empty_weight` | `float` / `1`、`0`、`1` | 切换规则分析参数，与原生材料审计分开解释 |

## 6. 修改配置后的检查顺序

1. 校验数据来源、对象编码、比例和单位。
2. 核对参数在当前模型中的作用及运行记录，确认配置已经生效。
3. 使用全新配方、执行器和上下文运行。
4. 核对 `action_history`、实际归一化参数、有效权重和目标审计。
5. 按同口径比较数量、时段偏差、负荷或切换，而不是只比较加权总分。

实现依据：[数据读取](../../DecisioCore/capabilities/data_acquisition.py)、[配置解析](../../DecisioCore/capabilities/production_config.py)、[计划构建](../../DecisioCore/capabilities/production_planning.py)、[排程构建](../../DecisioCore/capabilities/production_scheduling.py)。
