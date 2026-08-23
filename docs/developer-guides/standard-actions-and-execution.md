# 标准动作与执行编排开发手册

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
  -> 结果派发
```

标准动作描述“要做什么”，能力处理器描述“怎样完成”。编排层不直接绑定业务算法。

## 2. 核心运行对象

### 2.1 DecisionContext

`DecisionContext` 是一次决策请求的共享上下文。

| 字段 | 用途 | 写入原则 |
|---|---|---|
| `request_id` | 请求追踪标识 | 创建上下文时自动生成或显式传入 |
| `inputs` | 原始输入和运行配置 | 视为输入区，动作不应随意改写 |
| `derived` | 可复用中间结果 | 数据合同、引擎实例、分析报告等写入此处 |
| `constraints` | 已解析约束 | 结构化约束和边缘控制约束写入此处 |
| `objective` | 当前目标表达 | 目标系统或生产能力写入 |
| `solutions` | 候选方案列表 | 方案生成动作追加 |
| `best_solution` | 当前选中方案 | 方案选择动作写入 |
| `disturbances` | 扰动事件 | 扰动识别能力使用；当前标准识别动作尚未开放 |
| `metadata` | 审计、边界和运行元数据 | 不承载大体量业务结果 |
| `history` | 面向人的动作历史 | 标准动作执行后自动追加 |

执行器会克隆上下文。需要隔离嵌套对象时，可在动作配置中开启 `deep_clone`；常规流程使用轻量克隆以减少复制成本。

### 2.2 ActionResult

能力处理器应返回 `DecisionContext` 或 `ActionResult`。框架会把 `DecisionContext` 统一包装为成功结果。

| 状态 | 含义 | 典型场景 |
|---|---|---|
| `ok` | 动作成功完成 | 数据加载完成、方案已生成 |
| `skipped` | 条件不满足但不构成失败 | 未配置结果文件，因此跳过派发 |
| `failed` | 动作失败 | 数据契约错误、求解失败、授权异常 |

动作失败不应通过未处理异常穿透整个链路。能力处理器可以显式返回：

```python
from standard_action_api import ActionResult

return ActionResult.failed(ctx, "业务数据缺少交期字段")
```

## 3. 标准动作契约

契约的机器可读版本位于 `DecisioCore/action_contracts.yaml`。

| 标准动作 | 中文含义 | 主要输入 | 主要输出 | 当前状态 |
|---|---|---|---|---|
| `data_acquisition` | 数据采集与标准化 | 数据源、类型、校验配置 | `derived.business_data`、数据合同元数据 | 已实现 |
| `constraint_parsing` | 约束解析与引擎准备 | 业务数据、`engine_type`、约束配置 | 生产引擎、生产约束、边界桥接信息 | 已实现 |
| `objective_construction` | 目标系统构建 | 目标项、方向、权重或生产目标 | 结构化目标、原始权重和治理后权重 | 已实现 |
| `solution_generation` | 候选方案生成 | 已准备的生产引擎、求解参数 | 计划结果、候选方案 | 已实现 |
| `solution_selection` | 候选方案选择 | 候选方案列表 | `best_solution` | 已实现 |
| `solution_evaluation` | 业务结果评估 | 计划结果、业务数据 | 生产分析结果 | 已实现 |
| `execution_dispatch` | 结果派发 | 可选的独立结果文件 | 派发元数据 | 已实现，未配置时跳过 |
| `disturbance_detection` | 扰动识别 | 事件或业务状态变化 | 扰动列表 | 尚未开放 |
| `impact_analysis` | 影响分析 | 边界、共识或计划报告 | 边缘分析或计划联动结果 | 已实现 |
| `local_adjustment` | 局部调整 | 边界、共识和业务调整 | 求解器无关的局部约束 | 已实现 |
| `collaborative_reconstruction` | 协同重构 | 局部决策或重构输入 | 协同候选方案 | 尚未开放 |

结构约束应优先由标准化数据接口进入 `business_data`，例如产能、日历、班制、工艺、物料、齐套和库存。切换策略、边界、局部上下限等规则约束才通过显式能力配置进入编排。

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

```python
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine
from capabilities.data_acquisition import register_business_data_acquisition
from capabilities.production import register_production_capabilities

engine, cap_reg, _action_reg, _auditor = create_standard_engine()
register_business_data_acquisition(cap_reg)
register_production_capabilities(cap_reg)

ctx = DecisionContext()
ctx.inputs["data_acquisition"] = {
    "source": "DataSets/InjectionMoldingWorkshop/data.db",
    "source_type": "sqlite",
    "validate": True,
}
ctx.inputs["production"] = {
    "engine_type": "circular_sequence",
    "scheduling": {
        "constraints": {
            "enable_capacity_cons": True,
            "enable_demand_cons": True,
        },
        "objective": {"color": 0.1, "capacity": 1},
        "solver": {"threads": 2, "time_limit": 60},
    },
}

result = engine.execute_pipeline(
    [
        StandardActionType.DATA_ACQUISITION,
        StandardActionType.CONSTRAINT_PARSING,
        StandardActionType.SOLUTION_GENERATION,
        StandardActionType.SOLUTION_SELECTION,
        StandardActionType.SOLUTION_EVALUATION,
    ],
    ctx,
)
```

验收时至少检查：

```python
assert result.derived.get("business_data") is not None
assert result.best_solution is not None
assert result.derived.get("production_analysis") is not None
assert not result.metadata.get("errors")
```

## 6. DAG：有依赖关系的并行编排

DAG（有向无环图）适合多个分析分支可以并行、但下游动作需要等待依赖完成的场景。

```python
dag_spec = {
    "load": {
        "action": "data_acquisition",
        "depends_on": [],
    },
    "constraints": {
        "action": "constraint_parsing",
        "depends_on": ["load"],
    },
    "objectives": {
        "action": "objective_construction",
        "depends_on": ["load"],
    },
    "solve": {
        "action": "solution_generation",
        "depends_on": ["constraints", "objectives"],
    },
}

result = engine.execute_dag(dag_spec, ctx)
```

执行器会校验缺失依赖、缺失动作和环路，并在 `metadata` 中记录执行模式及上下文合并来源。并行分支应写入不同的上下文键，避免合并时产生含义冲突。

## 7. FSM：状态驱动的响应流程

FSM（有限状态机）适合事件触发、状态转换和受限循环。当前可用于组织已有的影响分析和局部调整能力；标准扰动识别动作仍处于规划状态，不应假设其已具备完整现场检测能力。

```python
fsm_spec = {
    "monitoring": [
        (
            lambda current: bool(current.disturbances),
            "analyzing",
            [StandardActionType.IMPACT_ANALYSIS],
        )
    ],
    "analyzing": [
        (
            lambda current: bool(current.derived.get("marginal_control")),
            "adjusting",
            [StandardActionType.LOCAL_ADJUSTMENT],
        )
    ],
    "adjusting": [(lambda _current: True, "closed", None)],
}

result = engine.execute_fsm(
    fsm_spec,
    "monitoring",
    ctx,
    max_steps=10,
)
```

状态谓词异常会写入 `metadata.errors`；`max_steps` 用于限制自循环，避免响应流程失控。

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

## 9. 派发与安全边界

`execution_dispatch` 只在显式配置独立结果文件时持久化。默认不写回标准业务数据库。

```yaml
production:
  dispatch:
    result_file: "run_artifacts/selected_plan.json"
```

以下做法应拒绝：

- 把 `data.db` 配置为结果写回目标。
- 在能力处理器中绕开派发动作直接修改输入数据库。
- 在 recipe 中写入发行端密钥、客户授权文件或本机硬件标识。

## 10. 回归检查

修改标准动作、执行器或上下文合并规则后，应在商业版发行目录的独立副本中验证，并确认平台、Python 版本、运行组件和授权相互匹配，再至少运行：

```bash
python3 -m compileall -q DecisioCore web_cockpit
python3 web_cockpit/demo_console_api.py --host 127.0.0.1 --port 8765
```

若修改了生产动作映射，还需运行对应计划、排程 recipe，并比较动作历史、候选解、最优解和分析结果是否仍符合业务语义。验证通过后，再将已确认的扩展内容部署到目标商业环境。
