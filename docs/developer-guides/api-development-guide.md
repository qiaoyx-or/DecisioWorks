# DecisioCore API 开发手册

[开发手册导航](README.md) · [接口索引](api-reference.md) · [业务参数](api-business-parameters.md) · [结果与错误](api-results-and-errors.md)

适用版本：DecisioCore 1.4.0。本手册介绍如何在自己的程序中读取业务数据、配置并执行求解、提取结果和调整后重算，以及如何接入目标治理、现场规则控制与计划联动。

## 1. 选择你的接入路径

DecisioCore 是可以调用和扩展的生产决策参考实现。使用既有能力时，从配方和标准动作开始；扩展业务规则时，再编写处理器并注册。应用无需拼装底层求解器。

| 任务 | 推荐入口 | 继续阅读 |
|---|---|---|
| 运行已有计划或排程场景 | 配方加载 + `execute_pipeline` | 本文第 3～6 节 |
| 单独读取数据或调用一个动作 | `ActionResult` / `DecisionContext` | 第 4 节、接口索引 |
| 配置目标、经验规则和反馈 | 对应业务能力注册函数 | [模块调用示例](api-module-recipes.md) |
| 让 Agent 发现与执行能力 | `ai_toolkit` | 第 7 节 |
| 实现自己的检查、规则或分析 | `CapabilityRegistry` | 第 8 节、能力扩展指南 |

本手册的 API 指进程内 Python 接口。配方是调用配置，CLI 是命令行入口。Web 应用的 HTTP 接口另有请求、任务和权限规则，不与 Python API 混用。

## 2. 准备环境

准备与操作系统、处理器、Python 版本匹配的发行包、项目依赖和有效授权。按发行包指南安装依赖，将客户授权 `license.rkey` 放在产品根目录。**从产品根目录启动 Python**，只配置 `PYTHONPATH` 不能替代正确的工作目录。

Linux / WSL，在产品根目录执行：

```bash
export PYTHONPATH="$PWD/DecisioCore${PYTHONPATH:+:$PYTHONPATH}"
python -c "from toolkit import create_standard_engine; print('DecisioCore ready')"
```

Windows PowerShell，在产品根目录执行：

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'DecisioCore')
python -c "from toolkit import create_standard_engine; print('DecisioCore ready')"
```

该检查同时覆盖主要入口与受控运行组件的导入。`toolkit`、内置业务能力、`ai_toolkit` 都可能在导入阶段加载运行组件，错误应按发行包、依赖、Python ABI、授权和工作目录逐项排查。

当前模块使用 `from core...` 等顶层导入，统一将 `DecisioCore` 加入路径，避免混合 `core` 与 `DecisioCore.core` 两套模块身份。仅学习轻量编排时，保留 `standard_action_api` 在 `execution.engine` 之前的导入顺序；此版本反向导入可能触发循环依赖。

## 3. 首次使用：直接运行已有能力

配套脚本 [api_walkthrough.py](examples/api_walkthrough.py) 包含完整调用，不需要先开发自己的处理器。以下命令在 Linux 和 PowerShell 中均可使用。

以下命令使用 16 个求解线程、单次求解时限 60 秒。请根据自己的授权和运行环境调整这两个参数；求解所需时间还取决于数据规模与约束组合。

```bash
python docs/developer-guides/examples/api_walkthrough.py --scenario planning --threads 16 --time-limit 60 --output-dir outputs/api/planning-baseline
python docs/developer-guides/examples/api_walkthrough.py --scenario planning --variant adjusted --threads 16 --time-limit 60 --output-dir outputs/api/planning-adjusted
python docs/developer-guides/examples/api_walkthrough.py --scenario scheduling --threads 16 --time-limit 60 --output-dir outputs/api/scheduling-baseline
python docs/developer-guides/examples/api_walkthrough.py --scenario scheduling --variant adjusted --threads 16 --time-limit 60 --output-dir outputs/api/scheduling-adjusted
```

输出目录必须是新的目录，避免上一轮结果被覆盖或被误当作本轮结果。脚本只读取输入数据库，并比较运行前后 SHA-256。

| 文件 | 怎么使用 |
|---|---|
| `configuration.json` | 本轮数据来源、约束、目标、求解参数 |
| `summary.json` | 执行状态、结果行数、审计状态和只读检查 |
| `solution-rows.json` | 明确投影为字段字典的结果行，可供应用读取 |
| `analysis.json` | 计划分析或排程切换分析 |
| `delivery_bias.csv` | 计划专有：时段 × 制品的累计偏差 |
| `workload.csv`、`processing-load.csv`、`idletime.csv` | 计划专有：含设置/等待的占用、纯加工负荷、空闲；均保留时间索引 |
| `production-result.json` | 内置结果导出格式；各字段的序列化形式见结果参考 |

脚本退出码 0 表示这次示例的执行、必需输出和只读检查完成，`business_acceptance` 仍为 `review_required`。需求满足、负荷和目标审计应按本次业务要求进一步复核。

运行前可先看[实际运行示例](api-worked-examples.md)：包含输入规模、基线与重算的真实结果，以及如何解释“期末满足但中途欠产”和不同切换方向之间的取舍。

## 4. 在自己的程序中读取数据

只运行数据动作时不求解，但导入环境仍需要满足第 2 节。

```python
# api-example: read-data
from pathlib import Path
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine, register_business_data_acquisition

engine, registry, _, auditor = create_standard_engine()
register_business_data_acquisition(registry)
ctx = engine.execute_pipeline(
    [StandardActionType.DATA_ACQUISITION],
    DecisionContext(inputs={"data_acquisition": {
        "source": str(Path("DataSets/StampingWorkshop/data.db").resolve()),
        "source_type": "sqlite", "read_only": True,
        "filter_by_demand": True, "validation_mode": "engine_ready",
    }}),
)
if ctx.metadata.get("errors"):
    raise RuntimeError(ctx.metadata["errors"])
data = ctx.derived["business_data"]
print(ctx.metadata["data_validation"]["business_data"])
print(ctx.metadata["data_contract"]["business_data"])
```

`business_data` 是业务对象，不是原始 SQL 行或 JSON。`filter_by_demand` 会影响读取范围。原始表行数、映射后对象数与输出结果行数分别统计，不直接比较成“丢数据”。校验失败时对象也可能已经存在，必须先检查错误。

## 5. 从配方到求解与结果

下面是示例脚本的核心调用路径。实际应用在这段代码之外加入配置校验、运行 ID、结果文件管理和自己的业务验收。

```python
# api-example: production-recipe
from pathlib import Path
from toolkit import create_standard_engine
from examples.recipe_loader import (
    load_recipe, context_from_recipe, pipeline_from_recipe,
    register_recipe_capabilities,
)

recipe = load_recipe("production_planning")
config = recipe["context"]["inputs"]["production"]["planning"]
config["solver"].update(threads=16, time_limit=60)
config["iterations"] = 0
config.pop("initial_objective_overrides", None)
output = Path("outputs/api-direct/planning-result.json").resolve()
config["dispatch"] = {"result_file": str(output)}
engine, registry, _, auditor = create_standard_engine()
register_recipe_capabilities(registry, recipe)
ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), context_from_recipe(recipe))
if ctx.metadata.get("errors"):
    raise RuntimeError(ctx.metadata["errors"])
if ctx.best_solution is None or "production_analysis" not in ctx.derived:
    raise RuntimeError("Required production output is missing")
if not output.is_file():
    raise RuntimeError("Result export is missing")
print(ctx.derived["production_analysis"]["planning"]["demand"])
```

排程改用 `production_scheduling` 和 `production["scheduling"]`，读取 `production_analysis.changeovers`。核对属性映射、实际资源、位置数、循环数和切换方向，不能仅凭名称把任意 Jobshop 数据交给循环序列模型。

**首次权重覆盖要显式处理。** 内置冲压配方带有 `initial_objective_overrides`。以上代码将额外迭代设为 0，同时移除首次覆盖，确保本轮直接使用展示的目标权重。保留首次覆盖是另一种运行策略，不应无意沿用。

`time_limit` 是每次求解的秒数，初始化、分析和导出另需时间；`iterations=N` 在非 CSP 路径增加 N 次求解。`create_standard_engine(max_workers=...)` 控制 DAG 动作并发，与求解线程不同。

数据源保持只读。导出不自动改变现场任务，也不下发 MES。内置导出文件可覆盖同名文件，完整示例因此要求每次使用新输出目录。

## 6. 调整后重算与结果验收

每轮重新 `load_recipe`、创建执行器和上下文。`clone()` 默认浅复制，不能用来保证引擎、嵌套配置和候选列表互相隔离。

配套示例只调整目标权重：计划将 `waittime` 从 1.0 改为 0.1；排程将 `color/capacity` 从 0.1/1.0 改为 1.0/0.1。相同数据和相同指标口径下比较两个输出目录。

按以下顺序验收：

1. `metadata.errors` 为空，所需动作完成；必需导出不能是 `SKIPPED`。
2. 数据 hash 一致，配置差异正是本轮想比较的项目。
3. 结果记录与分析存在，实际归一化参数和目标权重符合预期。
4. 分别检查期末满足、逐期偏差、超载、空闲或切换方向。
5. 检查审计状态，保留未验证项，不把部分通过显示为全部通过。

权重变化不保证计划一定变化：可能原计划仍合适，也可能被调整的材料本轮为 0。不同权重下的加权总分不能直接当作同口径收益比较。有限时长也不能自动作为全局最优证明。

## 7. Agent 与命令行

```python
# api-example: discovery
from ai_toolkit import build_discovery
catalog = build_discovery()
print(catalog["schema_version"])
print([card["name"] for card in catalog["tool_cards"]])
```

```python
# api-example: agent-recipe
from ai_toolkit import run_recipe
summary = run_recipe(
    "production_planning", artifact_dir="outputs/agent-runs",
    run_id="planning-example-001", include_audit_records=True,
)
if summary["status"] != "ok":
    raise RuntimeError(summary["errors"])
if not summary["outputs"].get("best_solution"):
    raise RuntimeError("No selected solution in the summary")
print(summary["artifacts"])
```

这段直接执行原配方的资源和迭代配置；需要调整时，先把可信配方保存为自己的 YAML，再传入文件路径。`run_recipe` 接收名称或路径，不接收配方字典。

摘要不是完整结果表。`outputs.best_solution` 可能是对象描述，嵌套容器可能截断；错误列表也有字典与字符串两种路径。详见[结果与错误返回](api-results-and-errors.md)。捕获文件写入等直接异常，避免向客户端原样转发调试字段。

`expected_outputs` 是配方的验收说明，加载器不自动执行自由文本断言。`safety` 不能替代实际校验。`run_recipe` 使用注册函数白名单；通用配方加载器则会动态导入声明的函数，只运行可信配方。

## 8. 扩展自己的业务能力

先决定业务动作的输入与输出，再编写 `(ctx, params) -> ActionResult` 处理器，注册到标准动作。单动作检查 `result.status`，流水线检查返回上下文中的错误。需要下游复用的对象写入 `derived`。

例如自定义资源占用检查可以接收 `duration_minutes=480`、`used_ratio=0.25`，输出 `available_minutes=360`。这类小任务适合学习扩展；完整产能计算仍需处理共享资源、绑定与重复占用。

可直接使用[能力注册与扩展](capability-extension-guide.md)中的处理器和测试模板。`CapabilityEntry` 显式工厂适合需要清楚控制实例和参数的实现；`register_handler` 的 TypeError 重试行为、单例和并发注意事项见接口索引。

目标系统、现场规则控制和反馈联动的可运行配置见[模块调用示例](api-module-recipes.md)。扩展时应核对规则是否已传入对应模型，并用求解结果验证规则效果。

## 9. 测试、版本与应用集成

把输入示例、所用发行版本、配置、输出字段和断言一起保存在集成项目中。升级时检查参数、动作注册优先级、结果结构、单位、模型支持范围和授权要求。应用优先使用本手册列出的入口；直接使用其他辅助函数时，需要自行检查版本兼容性。

服务集成还应加入请求校验、独立任务上下文、超时与取消策略、结果保留策略和业务权限。当前 Python API 采用同步调用；异步任务管理由应用层负责。取消操作、最优性和求解终止原因需按所用模型的接口分别处理。

两个样例的运行环境、输入规模、结果和字段解释见[完整案例](api-worked-examples.md)。跨平台部署时，使用与目标平台匹配的发行组件，并重新运行所需场景。
