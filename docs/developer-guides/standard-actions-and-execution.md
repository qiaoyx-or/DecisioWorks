# 标准动作与执行编排开发手册

适用版本：1.4.0。运行示例前，按 [API 开发手册](api-development-guide.md)准备环境，在产品根目录启动，并将 `DecisioCore` 加入 `PYTHONPATH`。示例中的 `toolkit` 导入需要匹配的运行组件和有效授权。

## 1. 目的

DecisioCore 将生产决策过程拆成稳定的标准动作，再由能力注册表为每个动作选择具体实现。这样，业务流程可以持续调整，数据接入、模型能力和求解实现也可以分别演进。

典型链路如下：

```text
业务输入
  -> 标准化数据采集
  -> 约束解析
  -> 目标构建
  -> 方案生成
  -> 方案选择
  -> 结果评估
  -> 结果导出
```

标准动作描述“要做什么”，能力处理器描述“怎样完成”。编排层不直接绑定业务算法。

## 2. 核心运行对象

### 2.1 DecisionContext

`DecisionContext` 是一次决策请求的共享上下文。

| 字段 | 用途 | 写入原则 |
|---|---|---|
| `request_id` | 请求追踪标识 | 创建上下文时自动生成或显式传入 |
| `inputs` | 原始输入和运行配置 | 视为输入区，动作不应随意改写 |
| `derived` | 可复用中间结果 | 标准业务对象、引擎实例、分析报告等写入此处 |
| `constraints` | 已解析约束 | 结构约束与现场规则控制配置写入此处 |
| `objective` | 当前目标表达 | 目标系统或生产能力写入 |
| `solutions` | 候选方案列表 | 方案生成动作追加 |
| `best_solution` | 当前选中方案 | 方案选择动作写入 |
| `disturbances` | 扰动事件 | 扰动识别能力使用；当前标准识别动作尚未开放 |
| `metadata` | 审计、规则和运行元数据 | 不承载大体量业务结果 |
| `history` | 面向人的动作历史 | 标准动作执行后自动追加 |

标准动作会克隆上下文。默认浅复制会新建顶层容器，但嵌套字典、列表和业务对象仍可能共享引用。例如，直接修改 `ctx.inputs["production"]["planning"]` 中的值，可能同时改变原上下文中的配置。独立方案比较应从各自的配置副本创建新上下文。

`deep_clone` 适用于可深复制的数据；包含求解器实例时保留默认浅复制，并避免原地改写共享对象。DAG 的分支复制要求见第 6 节。

### 2.2 ActionResult

能力处理器应返回 `DecisionContext` 或 `ActionResult`。框架会把 `DecisionContext` 统一包装为成功结果。

| 状态 | 含义 | 典型场景 |
|---|---|---|
| `ok` | 动作成功完成 | 数据加载完成、方案已生成 |
| `skipped` | 条件不满足但不构成失败 | 未配置结果文件，因此跳过导出 |
| `failed` | 动作失败 | 数据接口校验错误、求解失败、授权异常 |

对可预期的业务失败，处理器可以显式返回失败结果。以下是处理器函数体中的片段，需要由实际校验分支调用：

```text
from standard_action_api import ActionResult

return ActionResult.failed(ctx, "业务数据缺少交期字段")
```

## 3. 标准动作输入输出约定

机器可读定义位于 `DecisioCore/action_contracts.yaml`。表中的“已实现”指当前可注册的处理器；具体输入、输出和模型支持范围以相应业务配置为准。

| 标准动作 | 中文含义 | 主要输入 | 主要输出 | 当前状态 |
|---|---|---|---|---|
| `data_acquisition` | 数据采集与标准化 | 数据源、类型、校验配置 | `derived.business_data`、接口校验元数据 | 已实现 |
| `constraint_parsing` | 约束解析与引擎准备 | 业务数据、`engine_type`、约束配置 | 生产引擎、生产约束、规则映射信息 | 已实现 |
| `objective_construction` | 目标系统构建 | 目标项、方向、权重或生产目标 | 结构化目标、原始权重和治理后权重 | 已实现 |
| `solution_generation` | 候选方案生成 | 已准备的生产引擎、求解参数 | 计划结果、候选方案 | 已实现 |
| `solution_selection` | 候选方案选择 | 候选方案列表 | `best_solution` | 已实现 |
| `solution_evaluation` | 业务结果评估 | 计划结果、业务数据 | 生产分析结果 | 已实现 |
| `execution_dispatch` | 结果导出 | 可选的独立结果文件 | 导出元数据 | 已实现，未配置时跳过 |
| `disturbance_detection` | 扰动识别 | 事件或业务状态变化 | 扰动列表 | 尚未开放 |
| `impact_analysis` | 影响分析 | 规则、调整范围、共识或计划报告 | 规则分析或计划联动结果 | 已实现 |
| `local_adjustment` | 局部调整 | 调整范围、共识和业务调整 | 求解器无关的规则控制结果；需继续接入模型 | 已实现 |
| `collaborative_reconstruction` | 协同重构 | 局部决策或重构输入 | 协同候选方案 | 尚未开放 |

结构约束应优先由标准化数据接口进入 `business_data`，例如产能、日历、班制、工艺、物料、齐套和库存。切换策略、允许调整的范围和局部上下限等规则通过显式能力配置进入编排。

## 4. 标准动作执行生命周期

每个动作按统一顺序执行：

1. 克隆输入上下文。
2. 执行 `pre_check`。
3. 通过能力注册表解析当前动作对应的处理器。
4. 调用处理器并规范化返回值。
5. 记录能力版本和结果状态。
6. 写入动作耗时、动作历史和审计记录。
7. 将成功、跳过或失败结果交给执行器。

动作实现必须通过 `CapabilityRegistry.invoke` 调用能力，不应在动作类中硬编码行业逻辑或求解逻辑。

## 5. Pipeline：线性标准链路

Pipeline 适合动作顺序明确的计划、排程和数据验收流程。

执行器在首个 `failed` 动作后停止，并将错误记入 `metadata.errors`；`skipped` 则继续执行后续动作。因此，必需的数据、配置或验收步骤无法完成时，应返回 `failed`。调用结束后还要核对必需输出，不能只检查错误列表是否为空。

下面从完整的冲压配方开始，保留数据读取、目标配置与分析所需的参数。环境准备见 [API 开发手册](api-development-guide.md)。

```python
# api-example: orchestration-pipeline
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
engine, cap_reg, _action_reg, _auditor = create_standard_engine()
register_recipe_capabilities(cap_reg, recipe)
ctx = context_from_recipe(recipe)
result = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
if result.metadata.get("errors"):
    raise RuntimeError(result.metadata["errors"])
if result.best_solution is None or "production_analysis" not in result.derived:
    raise RuntimeError("Required production output is missing")
```

根据自己的授权调整线程与时限。继续按[结果参考](api-results-and-errors.md)核对需求、产能和审计状态。

## 6. DAG：有依赖关系的并行编排

DAG（有向无环图）适合独立的数据分析分支。下面分别计算可用时间与任务所需时间，再汇总差额；单位均为分钟，`used_ratio` 表示已占用比例。

```python
# api-example: orchestration-dag
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine

def load_capacity(ctx, params):
    ctx.derived["capacity_input"] = dict(ctx.inputs["capacity"])
    return ctx

def calculate_available(ctx, params):
    data = ctx.derived["capacity_input"]
    ctx.derived["available_minutes"] = data["duration_minutes"] * (1 - data["used_ratio"])
    return ctx

def calculate_required(ctx, params):
    ctx.derived["required_minutes"] = sum(ctx.derived["capacity_input"]["task_minutes"])
    return ctx

def evaluate_capacity(ctx, params):
    ctx.derived["capacity_report"] = {
        "available_minutes": ctx.derived["available_minutes"],
        "required_minutes": ctx.derived["required_minutes"],
        "shortfall_minutes": max(0, ctx.derived["required_minutes"] - ctx.derived["available_minutes"]),
    }
    return ctx

engine, cap_reg, _action_reg, _auditor = create_standard_engine()
for action, handler in (
    (StandardActionType.DATA_ACQUISITION, load_capacity),
    (StandardActionType.CONSTRAINT_PARSING, calculate_available),
    (StandardActionType.IMPACT_ANALYSIS, calculate_required),
    (StandardActionType.SOLUTION_EVALUATION, evaluate_capacity),
):
    cap_reg.register_handler(action, handler)
ctx = DecisionContext(inputs={"capacity": {
    "duration_minutes": 480, "used_ratio": 0.25, "task_minutes": [190, 210],
}})
dag_spec = {
    "load": {
        "action": "data_acquisition",
        "depends_on": [],
    },
    "available": {
        "action": "constraint_parsing",
        "depends_on": ["load"],
    },
    "required": {
        "action": "impact_analysis",
        "depends_on": ["load"],
    },
    "report": {
        "action": "solution_evaluation",
        "depends_on": ["available", "required"],
    },
}

result = engine.execute_dag(dag_spec, ctx)
if result.metadata.get("errors"):
    raise RuntimeError(result.metadata["errors"])
print(result.derived["capacity_report"])
```

输出为可用 360 分钟、需要 400 分钟、差额 40 分钟。这个示例说明并行依赖与结果合并，不进行生产求解，也未包含共享资源等复杂产能关系。

当前 DAG 会对分支上下文深复制，因此数据应由可复制的字典、列表和数值等对象组成。求解器实例可能包含不可复制的原生对象；真实生产求解采用前文的 Pipeline，在同一条顺序链中完成引擎准备与求解。并行分支写入不同的上下文键，并在汇总节点声明全部依赖。

DAG 将 `skipped` 节点视为已完成，依赖它的节点仍可运行。发现失败后，执行器返回带错误的上下文，但已经提交的其他分支仍可能完成；文件写入或外部调用不会自动回滚。建议分支只计算中间结果，待调用方确认全部必需结果后，再单独执行导出或外部写入。结果合并也不是数据库事务隔离。

## 7. FSM：状态驱动的响应流程

FSM（有限状态机）适合事件触发、状态转换和受限循环。下面由调用方提供一个插单事件，注册现场规则控制能力后，依次执行影响分析与局部调整。`job_1` 是教学标识，接入业务时需映射到实际对象。标准扰动识别动作尚未提供现场检测实现。

```python
# api-example: orchestration-fsm
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine
from marginal_control.capability import register_marginal_control_capabilities

engine, cap_reg, _action_reg, _auditor = create_standard_engine()
register_marginal_control_capabilities(cap_reg)
ctx = DecisionContext(
    inputs={"marginal_control": {
        "method": "boundary_control",
        "boundary": {"job_1": {"lower_bound": 0, "upper_bound": 1,
                               "variable_indices": [1]}},
    }},
    disturbances=[{"type": "urgent_order"}],
)

fsm_spec = {
    "monitoring": [
        (
            lambda current: not current.metadata.get("errors") and bool(current.disturbances),
            "analyzing",
            [StandardActionType.IMPACT_ANALYSIS],
        )
    ],
    "analyzing": [
        (
            lambda current: not current.metadata.get("errors") and bool(current.derived.get("marginal_control")),
            "adjusting",
            [StandardActionType.LOCAL_ADJUSTMENT],
        )
    ],
    "adjusting": [(lambda current: not current.metadata.get("errors"), "closed", None)],
}

result = engine.execute_fsm(
    fsm_spec,
    "monitoring",
    ctx,
    max_steps=10,
)
if result.metadata.get("errors"):
    raise RuntimeError(result.metadata["errors"])
if result.metadata.get("fsm_final_state") != "closed":
    raise RuntimeError("Response workflow did not reach its completion state")
required_actions = {"impact_analysis", "local_adjustment"}
completed_actions = {
    item["action"] for item in result.metadata.get("action_history", [])
    if item["status"] == "ok"
}
if not required_actions.issubset(completed_actions):
    raise RuntimeError("A required action did not complete successfully")
if "marginal_control" not in result.derived:
    raise RuntimeError("Required rule-control output is missing")
print(result.derived["marginal_control"])
```

本例中的错误检查有两处：每个状态条件先阻止失败后的继续转换；调用结束后再核对错误、终态和必需输出。具体业务还应确认规则结果已接入模型，本例的 `closed` 仅表示规则分析与调整流程结束，不表示已经完成重排或现场执行。

FSM 的返回行为如下：

| 情况 | 当前行为 | 调用方处理 |
|---|---|---|
| 状态条件抛出异常 | 记录错误，并继续尝试该状态的其他条件 | 条件中检查已有错误，避免进入后续业务动作 |
| 转换中的 Pipeline 动作失败 | 停止该 Pipeline，但 FSM 仍可继续判断下一状态 | 像示例一样为后续转换设置错误检查 |
| 没有条件匹配 | 返回当前状态 | 按业务区分等待事件与流程完成 |
| 达到 `max_steps` | 返回当时的状态，不额外添加超限错误 | 将 `max_steps` 设为正整数，并核对预期终态 |

`metadata.fsm_trace` 记录已选择的转换，`metadata.fsm_final_state` 记录最终所在状态。转换会先记入轨迹，再执行其动作，因此到达某个状态并不证明其动作成功。两者应结合 `metadata.errors`、`metadata.action_history` 和必需输出一起读取。嵌套 Pipeline 会把 `metadata.execution_mode` 写成 `pipeline`；识别 FSM 过程应使用专用的轨迹与状态字段。

## 8. 可观测性与审计

执行引擎支持三个回调：

```python
engine.on_action_start = lambda action, _ctx: print("start", action)
engine.on_action_end = lambda action, result: print("end", action, result.status)
engine.on_action_error = lambda action, result: print("error", action, result.error)
```

每个标准动作完成后，框架写入：

- `metadata.action_history`：动作、版本、耗时、状态和错误。
- `metadata.capability_history`：动作实际解析到的能力及版本。
- `Auditor.records`：请求标识、动作、版本、耗时、状态和时间戳。

这三类信息分别用于流程复盘、实现选择核对和审计留证。业务结果不应塞入审计记录。

## 9. 结果导出与输入保护

`execution_dispatch` 只在显式配置独立结果文件时持久化。默认不写回标准业务数据库。

以下是现有计划配方中的配置片段，放在 `context.inputs` 下；排程则将 `planning` 替换为 `scheduling`。

```yaml
production:
  planning:
    dispatch:
      result_file: "run_artifacts/selected_plan.json"
```

`result_file` 的相对路径按运行工作目录解释。脚本集成时可用 `Path(...).resolve()` 生成绝对路径；每轮使用独立文件，避免覆盖已有结果。

以下做法应拒绝：

- 把 `data.db` 配置为结果写回目标。
- 在能力处理器中直接修改只读输入数据库。
- 在共享配方中嵌入授权文件内容、原始硬件标识或客户敏感数据。

## 10. 回归检查

修改动作映射或编排后，在独立产品副本中运行相应场景，并为新增处理器补充输入缺失、失败、跳过和正常返回测试。以下命令演示完整计划流程的验证：

```bash
python docs/developer-guides/examples/api_walkthrough.py --scenario planning --threads 16 --time-limit 60 --output-dir outputs/orchestration-check/planning
```

根据授权调整求解参数，使用新的输出目录。比较动作历史、候选方案、选中方案和分析结果是否符合业务预期；`best_solution` 表示选中方案，不直接表示已证明全局最优。
