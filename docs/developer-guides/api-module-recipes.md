# DecisioCore 目标、规则与计划联动调用示例

[开发手册](api-development-guide.md) · [业务参数](api-business-parameters.md) · [结果参考](api-results-and-errors.md)

适用版本：1.4.0。以下示例从业务任务出发：先生成可检查的目标权重，再表达现场规则，最后将真实生产计划的分析结果转为反馈信号。运行前采用开发手册中的环境准备方式。

## 1. 把管理偏好编译为目标权重

任务：分别配置累计需求偏差和等待材料的方向与权重，并检查编译结果。这里演示目标准备，尚未执行生产求解。

```python
# api-example: objective-system
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine, register_objective_system_capability

engine, registry, _, _ = create_standard_engine()
register_objective_system_capability(registry)
ctx = engine.execute_pipeline(
    [StandardActionType.OBJECTIVE_CONSTRUCTION],
    DecisionContext(inputs={"objective_system": {"terms": [
        {"name": "job_bias", "weight": 0.001, "sense": "max"},
        {"name": "waittime", "weight": 1.0, "sense": "min"},
    ]}}),
)
if ctx.metadata.get("errors"):
    raise RuntimeError(ctx.metadata["errors"])
print(ctx.derived["objective_weights"])
print(ctx.metadata["objective_system"]["enabled_factor_count"])
```

本例输出 `{"job_bias": -0.001, "waittime": 1.0}`，启用目标项为 2。这个映射是供适配层消费的权重，不是求解后的绩效分数。

### 简化目标项怎么填

以下字段填写在 `terms` 的每个对象中。

| 字段 | 类型 / 默认 | 填写方法 |
|---|---|---|
| `name` | `str` / 应显式填写 | 目标材料名称，如 `job_bias`、`waittime` |
| `weight` | 非负数 / `1.0` | 偏好的强度；在 `terms` 中用 `sense` 表达方向，不写负权重 |
| `sense` | `str` / `min` | 明确用 `min` 或 `max`；编译后可能得到带符号权重 |
| `enabled` | `bool` / `True` | 是否参与目标编译；使用真正的布尔值 |
| `impact` | 数值 / `1.0` | 自动生成目标要素时的影响系数；与权重分开管理 |
| `variables` | 序列 / 空 | 显式关联的变量；模型能否消费取决于相应适配实现 |
| `elements` | 列表 / 自动生成一个要素 | 需要多个要素时显式填写 `id`、`type`、`impact`、`variables` |

初次使用保留 `enable_governance=False` 的默认设置，即按配置权重编译。开启权重治理时，检查 `objective_raw_weights` 与 `objective_weights` 的差异，并配置归一化上下界或零权重策略。同名简化目标会映射到同一个因子标识，不应把多个同名对象误认为可以自动累加；需要区分多个来源时，使用正式 `factors` 配置与不同的 `id`，详见目标系统文档和类型定义。

`strategy` 控制目标因子的组合方式，默认 `weighted_sum`；`enable_governance` 控制是否对权重进行治理。这两个选项分别设置。按原配置权重求解时，使用 `strategy: weighted_sum` 和 `enable_governance: false`。

### 输入和返回

| 位置 | 类型与用途 |
|---|---|
| `inputs.objective_system.terms` | 目标项列表，每项至少明确名称、权重与方向；名称必须能映射到目标模型材料 |
| `ctx.objective` | 目标配置的结构化表达，供后续能力使用 |
| `derived.objective_raw_weights` | 治理前编译权重 |
| `derived.objective_weights` | 治理后权重，调用方核对实际采用值 |
| `derived.objective_solver_payload` | 可交给适配层的目标载荷字典 |
| `metadata.objective_system` | 方向、目标项数量、启用数量、权重与治理信息 |

单独构建目标可以成功，但材料是否存在由目标模型决定。接入生产能力后，再核对 `production_analysis` 的材料审计。需要在同一个 `objective_construction` 动作注册多个实现时，明确优先级：目标系统默认 80，生产能力默认 100，注册并不会让二者自动依次执行。

目标函数最终汇总方向与每个业务偏好的方向要分开理解。`job_bias` 是有符号累计偏差，示例用 `sense=max` 不代表所有企业都应提前生产；业务选择应结合库存、交付和稳定性要求。

## 2. 表达经验、规则与偏好

任务：将一条“指定对象允许变化范围”的规则变成可检查的控制报告。下例是独立规则分析示例，`job_1` 与 `[1]` 是教学标识；接入真实生产必须映射到真实业务对象，不能原样充当工厂规则。

```python
# api-example: marginal-control
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine
from marginal_control.capability import register_marginal_control_capabilities

engine, registry, _, _ = create_standard_engine()
register_marginal_control_capabilities(registry)
ctx = engine.execute_pipeline(
    [StandardActionType.IMPACT_ANALYSIS],
    DecisionContext(inputs={"marginal_control": {
        "method": "boundary_control",
        "boundary": {"job_1": {
            "lower_bound": 0, "upper_bound": 1,
            "variable_indices": [1], "disturbance": "urgent_order",
        }},
    }}),
)
if ctx.metadata.get("errors"):
    raise RuntimeError(ctx.metadata["errors"])
report = ctx.derived["marginal_control"]
print(report["boundary"])
print(report["balance"])
print(report["bottlenecks"])
```

### 输入和返回

| 位置 | 类型与用途 |
|---|---|
| `inputs.marginal_control.boundary` | 按标识组织的规则对象；上下界、作用对象与扰动信息 |
| `inputs.marginal_control.consensus` | 可选的规则片段与合并策略，具体形式按模块定义 |
| `inputs.marginal_control.objective_adjustments` | 可选目标调整，需明确目标名、作用范围和调整方式 |
| `derived.marginal_control` | 包含 `schema`、`method`、`boundary`、`balance`、`bottlenecks`、`consensus` 和目标调整的字典 |
| `derived.marginal_control_report` | 规则分析报告 |
| `derived.marginal_objective_adjustments` | 可供目标系统继续处理的调整列表 |
| `metadata.marginal_control` | 本轮方法与调整信息 |

该注册函数绑定 `impact_analysis` 与 `local_adjustment`。前者进行影响与规则分析，后者进行规则控制处理。两者都需进一步核对目标或约束载荷是否被后续模型消费。

验收时依次检查：规则表达是否正确、规则是否已传入后续模型，以及求解结果是否满足规则。规则报告用于第一步检查，模型调用记录与结果用于后两步。

## 3. 将真实计划结果转成下一轮信号

任务：生产求解与分析完成后，把偏差转成 `PlanBias` 和 `PlanSignal`，查看哪些内容进入目标或规则处理。

```bash
python docs/developer-guides/examples/api_walkthrough.py --scenario planning --threads 16 --time-limit 60 --linkage --output-dir outputs/api/planning-linkage
```

脚本在生产流程中把 `impact_analysis` 放在结果分析之后，并注册 `planning_system.capability.register_planning_system_capabilities`。它读取同一次运行的 `derived.production_analysis.planning`，使反馈信号可以追溯到具体计划结果。

额外生成 `planning-linkage.json`，`summary.json` 包含偏差数与信号数。

### 输入选项

| `inputs.planning_system` 字段 | 默认与含义 |
|---|---|
| `report_id` | 可选报告标识 |
| `planning_report` | 显式提供分析报告；通常直接复用上下文中的本轮分析即可 |
| `extra_biases` | 可选的额外偏差列表；需保留来源和作用对象 |
| `consume_bridge_payloads` | 默认 `True`，是否继续消费目标与规则载荷 |
| `consume_marginal_control`、`consume_objective_system` | 默认 `True`，分别控制两类后续消费 |
| `build_release_package` | 默认 `True`；本入门示例显式设为 `False`，专注反馈信号 |

### 返回对象

| `derived` 中的键 | 用途 |
|---|---|
| `planning_system` | 总体载荷，schema 为 `DecisioCore.planning_system.v1` |
| `plan_biases`、`plan_signals` | 偏差与信号字典列表，数量可以为 0 |
| `planning_linkage_report` | 联动报告与影响说明 |
| `planning_objective_adjustments` | 下一步目标调整 |
| `planning_marginal_control` | 下一步规则控制载荷 |
| `planning_system_consumption` | 目标、规则载荷的实际处理状态；按条目检查，不只看是否存在 |
| `planning_release_package` | 计划释放包或未请求/不可用状态 |
| `scheduling_input_view`、`scheduling_recipe_binding` | 排程输入视图与配方绑定，需释放条件和对象映射支持 |

### 偏差与信号的字段

`plan_biases` 的每项包含 `id`、`bias_type`、`source_node`、`severity`、`description`、`affected_objects`、`candidate_targets`、`metrics`、`evidence`、`metadata`。其中对象列表可以为空；`metrics` 随偏差类型变化，读取数值时同时核对 `bias_type`，不能给所有 `quantity` 指定相同业务含义。

`plan_signals` 的每项包含 `id`、`source_node`、`target_node`、`signal_type`、`description`、`bias_ids`、`standard_objects`、`recommended_action`、`metrics` 和 `metadata`。`bias_ids` 用于追溯来源，`standard_objects` 指出涉及的数据对象；`recommended_action` 是处理建议，并不表示对应外部系统已经执行。

配套冲压案例生成 6 个偏差和 14 个信号。其中 `mps.cumulative_shortage` 对应跨期欠产指标 2104。虽然期末需求已全部满足，阶段性欠产仍会形成面向齐套、产能和释放节奏的处理信号。

开启计划释放时，应继续使用配套 `planning_system_*_release_scheduling` 场景，核对释放窗口、齐套、任务数量与排程绑定；一个非空字典不是释放成功的证明。本示例没有启动下一轮排程，也没有下发到现场系统。

计划系统和规则控制都可以注册 `impact_analysis`。一个动作每次解析到一个实现；需要按顺序完成多个业务处理时，明确设计配方或复合能力，不依赖注册顺序。

## 4. 把这些例子接入自己的程序

1. 先固定输入对象与字段，确认数据层能表达实际业务。
2. 选择已有能力与模型，保留该场景的必要约束。
3. 用目标系统管理取舍，用规则控制表达现场经验。
4. 运行、分析并核对实际量与规则消费记录。
5. 将反馈存入独立运行记录，明确下一轮如何读取和应用。

配置变更、报告生成、求解执行和现场下发各有独立结果。将这些状态清楚呈现在自己的应用中，使用者才能判断“刚才改了什么、哪些部分生效、还需要确认什么”。

进阶阅读：[目标系统配置](../commercial-edition/objective-and-marginal-control.md)、[目标因子与载荷类型](../../DecisioCore/objective_system/models.py)。

实现依据：[目标能力](../../DecisioCore/objective_system/capability.py)、[规则能力](../../DecisioCore/marginal_control/capability.py)、[计划联动能力](../../DecisioCore/planning_system/capability.py)。
