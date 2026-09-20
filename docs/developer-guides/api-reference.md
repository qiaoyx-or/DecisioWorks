# DecisioCore API 参数与返回值参考

[开发手册导航](README.md) · [API 开发手册](api-development-guide.md) · [业务参数详解](api-business-parameters.md) · [结果与错误详解](api-results-and-errors.md)

本参考覆盖 DecisioCore 1.4.0 的应用入口、标准动作和主要场景配置。字段语义以配套标准化数据接口文档为准。下文签名块用于查询参数与返回类型，可执行示例见开发手册。

## 1. API 分层

| 层次 | 入口 | 适用对象 |
|---|---|---|
| 应用编排 | `toolkit.create_standard_engine`、`ExecutionEngine` | Python 应用、业务服务 |
| 类型与状态 | `standard_action_api` | 业务调用与能力扩展 |
| 配方组装 | `examples.recipe_loader` | 复用和调整场景配置 |
| Agent / CLI | `ai_toolkit` | 能力发现与摘要级运行 |
| 业务注册 | `capabilities.*`、各子模块 `capability.py` | 注册数据、计划、目标、规则和联动能力 |
| 进阶扩展 | `registry`、`actions`、`core` | 自定义处理器与执行流程 |

仅涉及动作编排的示例先导入 `standard_action_api`，再从 `execution.engine` 导入工厂；它与 `toolkit` 导出的工厂实现相同。`toolkit` 会额外导入生产能力，需要准备完整发行包、匹配的运行组件与有效授权。

## 2. 执行器

```text
create_standard_engine(*, max_workers: int = 4)
engine.execute_pipeline(action_chain, initial_context=None)
engine.execute_dag(dag_spec, initial_context=None)
engine.execute_fsm(fsm_spec, start_state, initial_context=None, max_steps=20)
```

| 接口 | 输入 | 返回 | 使用注意 |
|---|---|---|---|
| `create_standard_engine` | `max_workers`：DAG 并发工作线程配置 | 四元组 `(engine, cap_reg, action_reg, auditor)` | 注册标准动作，但不自动注册全部业务能力 |
| `execute_pipeline` | 枚举或动作值字符串组成的序列、上下文 | `DecisionContext` | 首个 `failed` 后停止；`skipped` 继续；字符串使用动作值，例如 `data_acquisition` |
| `execute_dag` | DAG 节点、依赖与上下文 | `DecisionContext` | 分支上下文会深复制；`skipped` 仍满足依赖；失败不回滚外部操作；求解器实例使用 Pipeline 传递 |
| `execute_fsm` | 状态配置、起点、上下文、最大步数 | `DecisionContext` | 以状态条件控制失败后的流转；`max_steps` 到达上限不自动报错，需核对终态和必需输出 |

`execute_pipeline("production_planning", ctx)` 无效；配方名先由 `load_recipe` 加载，再通过 `pipeline_from_recipe` 转成动作序列。

回调接口：`on_action_start(action_type, ctx)`、`on_action_end(action_type, result)`、`on_action_error(action_type, result)`。流水线中失败动作调用 error 回调，不调用 end 回调。回调内异常、动作名转换错误等仍可能向调用者抛出；业务处理器失败通常记录到上下文。

FSM 使用 `metadata.fsm_trace` 和 `metadata.fsm_final_state` 表达转换过程；状态转换先记录、动作随后执行。返回某个状态或空错误列表都不能单独证明流程完成。完整示例及各类停止条件见[标准动作与执行编排](standard-actions-and-execution.md#7-fsm状态驱动的响应流程)。

## 3. DecisionContext

```text
DecisionContext(
    request_id=..., inputs=..., derived=..., constraints=...,
    objective=..., solutions=..., best_solution=...,
    disturbances=..., metadata=..., history=...,
)
```

所有字段均有默认值；`request_id` 默认生成 UUID。

| 字段 | 类型 / 默认 | 用途 |
|---|---|---|
| `inputs` | `dict` / `{}` | 调用者输入，按只读约定使用 |
| `derived` | `dict` / `{}` | 业务对象、中间结果、结果分析 |
| `constraints` | `dict` / `{}` | 已解析约束 |
| `objective` | `dict \| None` / `None` | 结构化目标信息 |
| `solutions` | `list[dict]` / `[]` | 候选方案 |
| `best_solution` | `dict \| None` / `None` | 被选择的候选，不自动代表全局最优 |
| `disturbances` | `list[dict]` / `[]` | 显式传入或能力形成的扰动记录 |
| `metadata` | `dict` / 含创建时间 | 错误、动作记录、输出元信息 |
| `history` | `list[str]` / `[]` | 文本执行历史 |

`clone(*, deep=False)` 默认浅复制；`lightweight_clone()` 同样浅复制。顶层容器被复制，嵌套配置和业务对象仍可能共享引用。`inputs` 只读是开发约定，不是冻结字典；不要依赖它阻止错误写入。独立方案比较应使用独立配置创建新上下文，而不只是浅复制已有上下文。

## 4. ActionResult 与单动作调用

```text
ActionResult.ok(context, *, output=None, metrics=None)
ActionResult.failed(context, error: str)
ActionResult.skipped(context, reason: str | None = None)
action_reg.create(action_type).execute(context)
```

| 属性 | 含义 |
|---|---|
| `status` | `ActionStatus.OK`、`FAILED` 或 `SKIPPED`；字符串值分别为 `ok`、`failed`、`skipped` |
| `context` | 本次执行后的上下文，调用者应接续这个对象 |
| `output` | 可选动作级输出；持久使用的派生数据应另存到 `context.derived` |
| `error` | 失败原因，或跳过原因 |
| `metrics` | 处理器提供的数值指标；框架耗时另见动作历史 |

返回对象不可重新赋值其属性，不等于其中的上下文和嵌套数据不可变。单动作执行不会像流水线一样自动生成 `metadata.errors` 条目，应直接检查 `result.status`。

## 5. 能力注册

```text
cap_reg.register(name, entry)  # -> None
cap_reg.register_handler(
    name, handler, *, priority=0, version="v1.0",
    singleton=True, tags=None,
)  # -> CapabilityEntry
cap_reg.resolve(name, selector=None)  # -> CapabilityEntry
cap_reg.invoke(name, context, params=None)  # -> (ActionResult, CapabilityEntry)
```

`name` 使用动作枚举或动作值。注册项默认按优先级从高到低排列，解析时忽略 `enabled=False` 的项；注册不会自动替换同名旧项。不同实现的选择方式应明确，避免依赖同优先级的偶然注册顺序。

`CapabilityEntry` 必填 `name`、`version`、`factory`；可选 `priority=0`、`tags={}`、`singleton=True`、`enabled=True`、`id`。`factory()` 返回签名为 `(ctx, params)` 的处理器，处理器返回 `ActionResult` 或 `DecisionContext`。

`register_handler` 是便捷接口。本版本会在双参数调用产生 `TypeError` 时尝试单参数调用；含副作用的处理器宜采用显式 `CapabilityEntry`，避免将业务内部的 `TypeError` 误认为签名不匹配。单例缓存处理器不代表处理器本身是线程安全的。

直接 `invoke` 返回动作结果与选中的注册项，但不经过完整动作审计流程。业务应用优先调用标准动作或流水线；直接调用适合能力级测试和明确设计的扩展。

## 6. 内置能力注册入口

| 导入路径 | 主要动作或用途 |
|---|---|
| `capabilities.data_acquisition.register_business_data_acquisition` | 数据读取与校验 |
| `capabilities.production.register_production_capabilities` | 约束、目标、生成、选择、评估和执行输出 |
| `capabilities.objective_system.register_objective_system_capability` | 目标系统构建 |
| `marginal_control.capability.register_marginal_control_capabilities` | 规则控制能力，结合配套配方使用 |
| `capabilities.planning_system.register_planning_system_capabilities` | 计划影响与联动能力，结合配套配方使用 |

前三项均接收 `cap_reg`，并支持关键字 `priority`、`version`；数据读取还支持 `action_type`。默认优先级分别为 100、100、80。多个注册函数可能绑定同一动作，例如目标构建；注册并不表示所有处理器会依次执行，需核对最终解析到的实现。

完整的目标、规则与计划反馈调用见[模块调用示例](api-module-recipes.md)。扩展注册规则见[能力扩展手册](capability-extension-guide.md)与[能力目录](../../DecisioCore/capabilities.yaml)。

## 7. 数据读取配置

推荐只在 `ctx.inputs["data_acquisition"]` 提供业务配置，避免同时在多处定义同名参数。

| 字段 | 必填性 / 默认 | 说明 |
|---|---|---|
| `source` | 必填 | 数据源路径或受支持的来源引用 |
| `source_type` | 可选 | 显式指定 `sqlite` 等受支持来源类型 |
| `read_only` | 可选 / `True` | 按只读方式读取输入 |
| `filter_by_demand` | 可选 | 是否按需求过滤，由加载器落实 |
| `validation_mode` | 可选 / `none` | 推荐显式选择 `none`、`contract`、`engine_ready` |
| `validate` | 可选 / `False` | 布尔简写；`True` 对应 `engine_ready`；显式 `validation_mode` 优先 |
| `property_mappings` | 可选 | 将业务属性名映射到模板属性，例如 `color: property_1` |
| `contract_key` | 可选 / `business_data` | 写入 `ctx.derived` 的键；改变后须同步下游 `business_data_key` |
| `encoding` | 可选 | 文本来源使用的编码 |
| `dataset_id`、`dataset_manifest_path` | 可选 | 数据集身份与清单路径 |

正常输出包括 `derived.business_data`、`metadata.data_contract`、`metadata.data_validation`。校验不会证明某个模型一定能求得可行解；应继续检查模型适配与真实求解状态。

模式的具体检查范围、字段类型和布尔值要求见[数据读取参数](api-business-parameters.md)。`engine_ready` 不能代替完整业务语义验收。

## 8. 生产配置与结果

推荐配置层级：

```text
ctx.inputs.production
  engine_type: workshop | circular_sequence
  source: 与数据读取相同的数据源
  planning: 生产计划配置
  scheduling: 循环序列排程配置
```

按 `engine_type` 使用对应子配置；不要把计划与排程参数混在同一平层。

| 子配置字段 | 用途 |
|---|---|
| `constraints` | 显式启用约束及其模式，按模型支持范围设置 |
| `objective` | 目标材料与权重；不是所有模型共享同一目标名称 |
| `solver.threads` | 求解线程数，受运行授权和模型支持限制 |
| `solver.time_limit` | 单次求解时限，单位秒；不是整个流程总时限 |
| `iterations` | 非 CSP 路径上的额外求解次数，默认 0 |
| `dispatch.result_file` | 独立 JSON 结果文件路径 |
| `workcenter`、`sequence_length`、`cycle_count`、`changeover` | 排程场景参数，按配套样例确认 |

本版本配置合并不保证深度合并嵌套字典。修改 `solver`、`constraints` 或 `objective` 时，应保留所需原字段，或明确提供完整替代配置。

| 结果位置 | 内容 |
|---|---|
| `ctx.solutions` | 候选字典列表，内置生产项包含 `type`、`result`、`solver`、`iterations` |
| `ctx.best_solution` | 选中的候选字典 |
| `ctx.derived["planning_result"]` | 本次生产结果，计划与排程均使用这个通用键 |
| `ctx.derived["planning_result:workshop"]` | 按生产计划场景缓存的结果 |
| `ctx.derived["planning_result:circular_sequence"]` | 按循环序列场景缓存的结果 |
| `ctx.derived["production_analysis"]` | 计划含 `planning`、偏差与负荷表；排程含 `changeovers`；结构见结果详解 |
| `ctx.metadata["dispatch"]` | 文件导出状态与路径 |

独立结果文件的 `schema` 为 `DecisioCore.production_result.v1`，主要字段为 `engine_type`、`database_writeback`、`result`、`best_solution`、`analysis`、`metadata`。配置数据库后缀作为输出目标会被拒绝；未指定文件后缀时，将目标视为目录并写入其中的 `production_result.json`。

当前导出会将没有 `to_dict()` 的结果对象转为字符串；DataFrame 转 records 时也未自动保留索引。需要可直接消费的结果表，使用[完整示例](examples/api_walkthrough.py)中的字段投影和保留时间索引的 CSV，不能假定内置文件已是统一业务表 schema。

约束开关、需求模式、初始化覆盖和排程开关实际支持情况见[业务参数详解](api-business-parameters.md)。数量、时间单位、分析粒度、空位记录和审计状态见[结果与错误详解](api-results-and-errors.md)。

## 9. 配方 API

```text
load_recipe(recipe_name_or_path)                 # -> dict
context_from_recipe(recipe)                     # -> DecisionContext
pipeline_from_recipe(recipe)                    # -> list[StandardActionType]
register_recipe_capabilities(cap_reg, recipe)    # -> list[str]
resolve_recipe_paths(recipe, workspace=...)      # -> dict
```

以上函数位于 `examples.recipe_loader`。无扩展名的配方名从 `examples/agent_recipes` 查找；显式相对配方文件路径按当前工作目录查找。

`load_recipe` 将配方中的 `source`、`database`、`target`、`result_target`、`data_layer_path` 相对路径解析到项目根目录，**不是配方所在目录**。`result_file` 不在该自动解析列表中，因此示例使用绝对输出路径。

`context_from_recipe` 复制 `inputs`、`derived`、`constraints`、`metadata`，并处理 `objective` 与 `disturbances`；不是把 YAML 中任意字段原样注入上下文。`expected_outputs` 不会自动变成测试断言。

## 10. Agent API 与 CLI

```text
build_discovery()  # -> dict
run_recipe(recipe_name_or_path, *, artifact_dir=None,
           run_id=None, include_audit_records=False)  # -> dict
summarize_context(ctx)  # -> dict
```

入口位于 `ai_toolkit`。目录主要包含 `schema_version`、`standard_actions`、`capability_groups`、`tool_cards`、`recipes`、`datasets`。目录声明、注册可用、数据适配与运行成功应分别检查。

运行摘要主要包含 `status`、`request_id`、`pipeline`、`errors`、`warnings`、`outputs`、`audit`、`context_summary` 和 `artifacts`。`status="ok"` 表示摘要未记录执行错误，不是结果完整性或业务验收证明。异常路径的 `outputs` 可能为空。

流水线错误通常为 `list[dict]`，外层异常的错误为 `list[str]`、`request_id=None`。摘要、完整上下文和独立导出有不同形状；[结果与错误详解](api-results-and-errors.md)提供字段表和统一读取方法。

```bash
python -m ai_toolkit discover --pretty
python -m ai_toolkit run-recipe production_planning --pretty --include-audit-records
```

配方 CLI 正常摘要返回退出码 0，错误摘要返回 1；导入阶段或命令解析失败另由 Python/参数解析器报告。`run_id` 用于输出目录命名，应由应用生成安全的唯一名称，不接受未经校验的路径输入。

## 11. 异常与状态处理

| 情况 | 调用者如何处理 |
|---|---|
| `ModuleNotFoundError` | 核对 `PYTHONPATH`、依赖和发行包完整性 |
| `RUNTIME_LICENSE_MISSING` 等运行组件错误 | 核对匹配的组件与有效授权，可能在导入阶段出现 |
| 未知动作值或错误的流水线参数 | 捕获 `ValueError` / `TypeError`，修正调用配置 |
| `CapabilityNotFoundError` | 为该动作注册可用处理器；也可能被动作层转换为失败结果 |
| `CapabilityInvokeError` | 检查处理器输入、实现与返回类型 |
| `ActionStatus.FAILED` | 单动作停止业务后续步骤；流水线检查 `metadata.errors` |
| `ActionStatus.SKIPPED` | 按本任务是否必需该输出判断，不能一概视为成功或失败 |
| `DagValidationError` | 修正 DAG 结构与依赖 |
| 没有可行生产结果 | 当前统一错误可能合并不可行与限时未取得结果；显示“本轮未取得可用结果”，保留诊断后再判断，不能据此宣称已证明无解 |

本参考没有将 Python 接口包装为 HTTP 状态码。需要提供服务时，由服务层统一映射错误、设置请求 ID，并选择可对外展示的诊断内容。

## 12. 对照源码与进阶资料

- [类型入口](../../DecisioCore/standard_action_api.py)、[上下文](../../DecisioCore/core/context.py)、[动作结果](../../DecisioCore/core/result.py)。
- [执行器](../../DecisioCore/execution/engine.py)、[流水线](../../DecisioCore/execution/pipeline.py)、[能力注册](../../DecisioCore/registry/capability.py)。
- [数据读取](../../DecisioCore/capabilities/data_acquisition.py)、[生产配置](../../DecisioCore/capabilities/production_config.py)、[生产能力](../../DecisioCore/capabilities/production.py)。
- [配方加载器](../../DecisioCore/examples/recipe_loader.py)、[Agent 入口](../../DecisioCore/ai_toolkit.py)。
- [计划样例](../../DecisioCore/examples/agent_recipes/production_planning.yaml)、[排程样例](../../DecisioCore/examples/agent_recipes/production_scheduling.yaml)。
- [标准动作执行](standard-actions-and-execution.md)、[配方编写](recipe-authoring-guide.md)、[能力扩展](capability-extension-guide.md)。
