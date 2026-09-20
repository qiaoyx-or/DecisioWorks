# DecisioCore 结果与错误返回详解

[开发手册](api-development-guide.md) · [业务参数](api-business-parameters.md) · [接口索引](api-reference.md)

适用版本：1.4.0。本页区分 Python 原始结果、文件导出和 Agent 摘要，并说明读取字段后怎样判断业务含义。真实调用示例见 [api_walkthrough.py](examples/api_walkthrough.py)，字段取值可对照[实际运行数据摘录](examples/observed-api-results.json)。摘录省略诊断性 `note` 文本，数值、标识和状态保持原值；实际导出可能包含更多字段。

## 1. 先区分三种返回对象

| 调用 | 返回类型 | 首先检查 | 业务结果入口 |
|---|---|---|---|
| `action.execute(ctx)` | `ActionResult` | `status`：`ok`、`failed`、`skipped` | `result.context.derived`；`output` 是该动作自定义输出 |
| `engine.execute_pipeline(...)` | `DecisionContext` | `metadata.get("errors", [])` 和动作状态 | `derived`、`solutions`、`best_solution` |
| `engine.execute_dag(...)` | `DecisionContext` | 错误、必需输出；跳过节点仍满足依赖 | 合并后的 `derived` 等上下文字段 |
| `engine.execute_fsm(...)` | `DecisionContext` | 错误、预期终态、动作状态和必需输出 | `metadata.fsm_trace`、`metadata.fsm_final_state` 及业务结果 |
| `ai_toolkit.run_recipe(...)` | `dict` | `status`：`ok` 或 `error`，然后检查必需输出 | `outputs` 是摘要；完整明细另行获取 |

`ActionResult.output` 没有被执行器自动收集成统一业务表。需要下游复用的数据应由处理器写入上下文，执行完成后检查返回的 `result.context`，不要继续使用旧引用。

失败、跳过和正常返回都可能带有部分中间对象。应用按“执行状态 → 必需输出 → 业务验收”顺序判断。

### 判断编排是否完成

Pipeline 遇到 `failed` 停止，遇到 `skipped` 继续；DAG 的跳过节点也会解除下游依赖。因此，必需步骤无法完成时应返回失败，而可选导出未配置等情况才适合跳过。`metadata.action_history` 中的 `action`、`status`、`error` 可用于核对实际执行状态。

FSM 还需要检查 `metadata.fsm_final_state` 是否达到应用约定的终态。没有匹配条件或达到 `max_steps` 都会结束调用，后者不自动写入错误；转换轨迹也不等于动作成功记录。完整的失败阻断和终态检查示例见[执行编排手册](standard-actions-and-execution.md#7-fsm状态驱动的响应流程)。

使用新的上下文进行独立运行，避免旧结果被当作本次输出。执行器调用外层仍应捕获异常，例如上下文复制、回调或配置解析失败，未必会变成 `metadata.errors`。

## 2. 生产结果记录

### Python 位置与类型

内置计划和排程将恢复结果放入 `ctx.derived["planning_result"]`，同时写入场景专用键。当前两个正式样例返回 `list[ResultData]`，每行通过属性读取，不是字典下标。

| 字段 | 当前样例类型 | 含义 |
|---|---|---|
| `workcenter` | `int` | 工作中心标识，对应业务资源 |
| `time_unit` | `int` | 时间单元标识，不是持续分钟数 |
| `process` | `int` | 工序标识；排程还可能包含空位占位记录 |
| `number` | 数值，可能为 NumPy 标量 | 该行恢复数量；按数据接口的批量、出件率和制品关系解释 |
| `value_1` | 数值 | 循环序列样例用于循环编号；计划样例为 0 |
| `value_2` | 数值 | 循环序列样例用于位置编号；计划样例为 0 |
| `value_3` | 数值 | 当前两个样例为 0，不赋予未经约定的新业务含义 |

示例脚本通过明确字段投影生成 `solution-rows.json`。这份数组是示例定义的应用输出，不是新增的核心 API schema。

```python
rows = [
    {"workcenter": r.workcenter, "time_unit": r.time_unit,
     "process": r.process, "number": float(r.number),
     "value_1": r.value_1, "value_2": r.value_2, "value_3": r.value_3}
    for r in ctx.derived["planning_result"]
]
```

真实冲压运行中的一行：

```json
{"workcenter": 2, "time_unit": 1, "process": 10, "number": 4680.0,
 "value_1": 0, "value_2": 0, "value_3": 0}
```

不能跨所有工序简单求和 `number` 作为成品总产量，多道工序可能对应同一制品。排程中的空位也不能计为产出。优先使用业务分析中的制品产出与需求满足口径，并核对工序映射。

### 候选方案

`solutions` 是列表，生产候选含 `type`、`result`、`solver`、`iterations`。`best_solution` 在无候选时为 `None`；当前内置选择器选最后一个候选。`solver` 保存传入求解参数，不是完整求解状态对象；不能从 `time_limit` 推断本轮已经证明最优。

## 3. 生产计划分析

入口：`a = ctx.derived["production_analysis"]`。

| 键 | 类型 | 口径 |
|---|---|---|
| `delivery_bias` | `pandas.DataFrame` | 行为时间单元、列为制品；累计产出减累计需求，负数表示截至该时段欠产 |
| `workload` | `pandas.DataFrame` | 行为时间单元、列为工作中心；含设置/等待影响的计划占用 |
| `idletime` | `pandas.DataFrame` | 与负荷表同粒度；可用时间减计划占用，负数表示超载 |
| `analyzer` | 分析对象 | 可调用 `workload(waittime=False)` 取得纯加工负荷；不要直接序列化此对象 |
| `planning` | `dict` | 需求、产能、材料审计及规则分析汇总 |
| `capacity_indicators` | `list[dict]` | 带标识与说明的指标集合 |
| `capacity_profile` | `dict` | 总体、工作中心、时间单元和热点单元画像 |
| `shared_resource`、`window_quantity_bounds` | `dict` | 共享资源与窗口数量规则的分析；按是否启用及可用数据检查状态 |

### 需求指标 `planning.demand`

| 字段 | 类型 / 单位 | 解释 |
|---|---|---|
| `total_demand`、`total_output` | 数值 / 制品数量 | 本轮涉及制品在全时域的需求与产出；跨制品汇总需确认数量口径可比 |
| `fulfilled_quantity` | 数值 / 数量 | 每个制品按需求与产出较小值汇总，富余不能抵消另一制品短缺 |
| `fulfilment_rate` | `float` / 比例 | `fulfilled_quantity / total_demand`；零需求时定义为 1.0 |
| `final_shortage_quantity`、`final_surplus_quantity` | 数值 / 数量 | 最后一个时段的短缺与富余 |
| `period_product_shortage_cells` | `int` / 单元数 | 累计偏差为负的“时段 × 制品”单元数 |
| `cumulative_shortage_quantity` | 数值 / 跨期累计数量指标 | 每个时段的欠产累加；同一欠产可能跨期出现，不能解释成独立欠交件数 |
| `cumulative_surplus_quantity`、`absolute_cumulative_bias` | 数值 / 跨期累计指标 | 分别为各期正偏差累计和绝对偏差累计 |
| `objective_units` | 数值 / 有符号跨期累计指标 | 所有偏差求和，对应 `job_bias` 材料，不等于期末短缺 |
| `time_unit_count`、`product_count` | `int` | 本轮分析维度数量 |
| `final_exact_product_count`、`period_product_surplus_cells` | `int` | 期末刚好满足的制品数、跨期富余单元数 |

### 产能指标 `planning.capacity`

| 字段 | 类型 / 单位 | 解释 |
|---|---|---|
| `processing_load` | 数值 / 数据集基础时间单位 | 从数量、加工时间和出件率重建的纯加工负荷，并处理绑定去重 |
| `planned_load_with_setup_wait` | 数值 / 同上 | 每个有效加工项按 `max(加工时间, setup_time)` 汇总的计划占用，不是简单相加 |
| `setup_wait_load_increment` | 数值 / 同上 | 计划占用减纯加工负荷；不同于模型内 `waittime` 材料 |
| `available_capacity`、`signed_available_capacity` | 数值 / 同上 | 可用产能及保留符号的可用量统计；异常负值不能静默当正常产能 |
| `idle_capacity` | 数值 / 同上 | 正空闲量汇总 |
| `overload_quantity` | 数值 / 同上 | 负空闲量的绝对值汇总，不是超产件数 |
| `minimum_idle_capacity` | 数值 / 同上 | 最小空闲单元，可能为负 |
| `utilization` | `float` / 比例 | 计划占用除可用产能；可超过 1；分母为 0 时本函数返回 0，并不代表产能健康 |
| `overloaded_cells` | `int` | 超载的“时段 × 工作中心”单元数 |
| `first_active_time_unit`、`last_active_time_unit` | 标识或 `None` | 首末有生产占用的时段 |
| `makespan_time_units` | `int` / 时段个数 | 首末活跃时段之间的跨度，不是时段 ID 相减，也不是分钟 |
| `workcenter_count`、`time_unit_count`、`active_time_unit_count` | `int` | 分析维度与活跃时段数 |

**单位由数据定义，不由指标名称猜测。** 确认 `processing_time`、`setup_time`、`time_unit.scale` 等采用相同基础时间单位。若基础单位为秒，转换分钟除以 60；若已经是分钟则不转换。本 API 不提供可以替代数据单位说明的统一自动换算标志。

`capacity_profile.by_workcenter` 与 `by_time_unit` 提供分组统计；`hotspot_cells` 默认只保留 20 个热点，不能当作全量明细。需要完整细节，使用上述 DataFrame 的全部单元，并在导出时保留时间索引。示例脚本的 CSV 明确保留 `time_unit`。

### 目标审计

`planning.objective_material_audit` 按材料名称提供 `gock_material_value`、`weight`、`weighted_contribution`，以及适用时的 `observed_objective_units`、`reconstructable`、`matches`。`matches=None` 表示不能按当前业务重建口径严格对比，不应转换为“通过”。

同时检查 `missing_objective_materials`、`unverified_objective_materials`、`material_presence_complete`、`business_reconstruction_complete`、`verified_materials_passed`、`objective_audit_status` 和 `objective_audit_passed`。

冲压案例的状态为 `partial_verified`：需求偏差可以重建核对，负荷、空闲和等待的模型计算项与展示层业务指标则采用不同口径。读取结果时同时显示已核对项与未核对项，具体案例见[实际运行示例](api-worked-examples.md)。

## 4. 循环序列排程分析

入口：`report = ctx.derived["production_analysis"]["changeovers"]`。

| 键 | 类型 | 含义 |
|---|---|---|
| `grid` | `dict` | `records`、`workcenters`、`time_units`、`cycles`、`positions`，描述恢复结果网格 |
| `configured.sequence`、`configured.circular` | `dict`，禁用时可缺省 | 对应实际启用的两个切换方向 |
| `configured.<方向>.all_states` | `dict` | 包含空位转换的统计，序列方向包含配置口径下的初始状态 |
| `configured.<方向>.product_only` | `dict` | 排除空位比较的统计 |
| `cross_direction` | `dict` | 把同一属性放到另一方向观察，不是第三套求解目标 |
| `objective_material_audit` | `dict` | 各材料的恢复统计与求解材料对账 |
| `effective_objective`、`config_objective` | `dict[str, float]` | 有效权重与原配置权重，治理后可能不同 |
| `direction_audit_status` | `str` | `passed`、`missing_materials`、`mismatch` |
| `direction_audit_complete`、`direction_audit_passed` | `bool` | 材料是否齐全、是否逐项一致，两者都应检查 |
| `missing_objective_materials` | `list[str]` | 缺失材料，不能用 0 代替 |
| `estimated_weighted_changeover_cost`、`gock_weighted_changeover_cost` | 数值 | 恢复统计估计值与求解材料加权值，后者可能缺省；不是货币或分钟 |
| `audit_weighted_delta` | 数值 / 条件存在 | 上述两者差值 |
| `policy_status` | `str` | 原生材料或 `interface_ready_solver_pending` 等规则分析状态 |

切换统计中的 `changes` 是变化计数，`empty_transitions` 是涉及空位的变化，`product_to_product_changes` 是实际制品间变化。当前材料口径为：

```text
objective_units = 2 * product_to_product_changes + empty_transitions
```

因此 `changes`、`objective_units` 和加权贡献是三个不同数值。`candidate_pairs`、`comparable_pairs`、`same`、`ignored` 用于说明统计覆盖范围；`examples` 是有限的解释样例，不是全部切换对。

`policy_weighted_cost=None` 表示没有这套规则代价统计；`forbidden_status=not_configured` 表示没有配置禁用转换。出现规则分析报告不等于禁用转换已成为求解硬约束。

## 5. 独立文件与 Agent 摘要

### 内置结果导出

`production-result.json` 的 schema 为 `DecisioCore.production_result.v1`，包含 `engine_type`、`database_writeback`、`result`、`best_solution`、`analysis`、`metadata`。

`database_writeback` 在此格式中为字符串 `"disabled"`，表示未执行数据库回写；它不是布尔值。读取时按字段值判断，不要使用 `bool(value)`，因为非空字符串会被转换为 `True`。

**读取前先确认序列化形式。** DataFrame 转成 records 时不会保留未显式复位的索引；没有 `to_dict()` 的结果对象会回退为字符串。在配套样例中，内置导出的 `result` 行是 `ResultData(...)` 字符串。需要按字段读取时，请使用结构化投影，不使用 `eval` 解析字符串。

需要供另一系统读取的结构化表，请使用示例脚本生成的 `solution-rows.json` 和保留时间索引的 CSV；`analysis.json` 选择纯业务报告，不导出 `analyzer`。应用还应自行约定 schema 版本、单位与主键。此做法不改变内置导出格式，避免影响已有使用者。

### Agent 返回结构

`run_recipe` 返回目录无关的运行摘要。常见顶层键包括 `schema_version`、`run_id`、`request_id`、`started_at`、`completed_at`、`recipe`、`pipeline`、`status`、`errors`、`warnings`、`outputs`、`audit`、`context_summary`、`artifacts`。

| 字段 | 正常或动作执行路径 | 外层异常路径 |
|---|---|---|
| `status` | `ok` 或 `error` | `error` |
| `request_id` | 请求 UUID 字符串 | `None` |
| `errors` | 流水线通常为 `list[dict]` | `list[str]` |
| `outputs` | 选中结果摘要、候选数和结果键列表 | `{}` |
| `recipe` | 名称、路径、用途 | `name_or_path` |
| `debug` | 通常没有 | 可有调试堆栈，不直接作为客户端响应 |

其中 `outputs.best_solution` 可能只是对象摘要，不是完整结果。容器存在深度和条目数限制；`derived_keys` 只列名称，不包含全部数据。

`artifacts` 记录实际写出的文件清单。`run_id` 参数用于命名输出目录；当前摘要内生成的运行标识未必与该目录名相同，应使用返回的实际路径，不拼接猜测。导入失败、输出文件不可写等异常仍可能直接抛出，需要同时捕获异常。

## 6. 错误处理

普通流水线错误的例子：

```json
{"action": "data_acquisition", "error": "DecisioCore data acquisition capability requires a data source"}
```

授权相关错误还可能提供 `error_code`、`error_title`、`error_action`、`raw_error`。应用选择面向用户的说明，调试信息保留在自己的受控日志中。

下面将不同形状的错误整理为开发诊断消息。它保留原错误文本，适合受控日志；应用界面应另行选择错误码、用户说明与处理建议。

```python
def diagnostic_messages(summary):
    messages = []
    for item in summary.get("errors", []):
        if isinstance(item, dict):
            messages.append(str(item.get("error") or item.get("error_title") or "Action failed"))
        else:
            messages.append(str(item))
    return messages
```

`no feasible production solution available` 在当前生产能力层不能稳定区分“已证明不可行”和“限时内未找到可恢复的解”。应用应显示“本轮未取得可用结果”，结合诊断信息判断原因。统一候选结构不含完整的最优性、最优性间隙（gap）或终止原因字段；这些信息需从所用模型支持的诊断接口获取。

## 7. 接入验收清单

1. 动作失败、跳过、无候选和缺少导出文件分别处理。
2. 计划、排程使用各自结果结构，不假定分析键相同。
3. 原始数据库行数、载入对象数、恢复记录数与真实任务数分别计数。
4. 数据表保留对象标识和时间索引，不用字符串化对象做系统间接口。
5. 比例、件数、时间、跨期累计指标和加权材料分别展示。
6. 对比运行保留数据 hash、实际配置、审计状态和业务指标；不能只看总分。

实现依据：[生产结果与导出](../../DecisioCore/capabilities/production.py)、[分析实现](../../DecisioCore/analysis/result_analysis.py)、[Agent 摘要](../../DecisioCore/ai_toolkit.py)、[异常规范化](../../DecisioCore/authorization_errors.py)。
