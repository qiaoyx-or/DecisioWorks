# 能力编排配方规范与编写手册

## 1. 配方的定位

配方（recipe）是可执行的业务意图模板。它把“注册哪些能力、按什么顺序执行、输入什么场景配置、期望得到什么结果”放入一个可审计的 YAML 文件。

配方不是算法脚本，也不是数据副本。它应保持以下边界：

- 数据事实由标准化数据接口和数据集承载。
- 标准动作表达稳定的决策步骤。
- 配方表达场景选择、规则启用、目标偏好和运行参数。
- 能力处理器负责把配方语义转换为实际执行。

## 2. 文件位置与加载规则

内置配方位于：

```text
DecisioCore/examples/agent_recipes/
```

加载器支持配方名称或 YAML 路径：

```python
from examples.recipe_loader import load_recipe

recipe = load_recipe("production_scheduling")
recipe = load_recipe("DecisioCore/examples/agent_recipes/production_scheduling.yaml")
```

`source`、`database`、`target`、`result_target` 和 `data_layer_path` 等路径字段，会相对于 DecisioWorks 根目录解析为绝对路径。配方文件中应使用发行目录相对路径，避免绑定某台部署主机的绝对路径。

## 3. 顶层结构

推荐结构如下：

```yaml
recipe_version: "1.0"
name: "production_scheduling"
purpose: "通过标准动作运行循环序列作业排程。"

register: []
pipeline: []

context:
  inputs: {}
  derived: {}
  constraints: {}
  metadata: {}

expected_outputs: []

safety:
  write_database: false
  note: "结果只写入显式配置的独立文件。"
```

### 3.1 recipe_version

表示配方结构版本，不表示产品版本。当前使用 `1.0`。结构发生不兼容变化时才提升该版本。

### 3.2 name 与 purpose

- `name` 使用稳定、可搜索的英文标识。
- `purpose` 用一句话描述业务意图，不写内部开发过程。

### 3.3 register

`register` 是能力注册函数的点分路径列表。每个函数必须接收一个 `CapabilityRegistry`。

```yaml
register:
  - "capabilities.data_acquisition.register_business_data_acquisition"
  - "capabilities.production.register_production_capabilities"
```

加载器会导入模块、查找函数并执行注册。路径格式错误、函数不存在或导入失败都会阻止运行。

### 3.4 pipeline

`pipeline` 是标准动作顺序，而不是 Python 函数名列表。

```yaml
pipeline:
  - "data_acquisition"
  - "constraint_parsing"
  - "solution_generation"
  - "solution_selection"
  - "solution_evaluation"
```

每个动作必须能在 `StandardActionType` 中解析，并且已通过 `register` 安装对应能力。

### 3.5 context

`context` 用于构建 `DecisionContext`。当前支持：

- `inputs`
- `derived`
- `constraints`
- `metadata`
- `objective`
- `disturbances`

除 `objective` 和 `disturbances` 外，以上字段必须是 YAML 映射。

### 3.6 expected_outputs

`expected_outputs` 是面向人和 Agent 的验收声明。加载器不会自动执行这些自然语言断言，因此对应条件必须在测试或运行验证脚本中真正检查。

### 3.7 safety

`safety` 记录持久化、数据边界和运行限制。它不能替代代码中的安全控制，但应让使用者在运行前看见关键边界。

## 4. 最小可运行配方

```yaml
recipe_version: "1.0"
name: "data_contract_check"
purpose: "加载标准业务数据并检查数据合同。"

register:
  - "capabilities.data_acquisition.register_business_data_acquisition"

pipeline:
  - "data_acquisition"

context:
  inputs:
    data_acquisition:
      source: "DataSets/InjectionMoldingWorkshop/data.db"
      source_type: "sqlite"
      filter_by_demand: true
      validate: true

expected_outputs:
  - "ctx.derived.business_data exists"
  - "ctx.metadata.data_contract exists"

safety:
  write_database: false
```

该配方只验证数据进入标准业务对象，不进入求解。它适合把 ContractReady（数据合同就绪）与 SolverReady（求解链路就绪）分开验收。

## 5. 生产计划配方

计划配方使用 `workshop` 引擎类型。业务参数应放入 `production.planning`，不要与排程参数混在同一扁平结构中。

```yaml
context:
  inputs:
    data_acquisition:
      source: "DataSets/StampingWorkshop/data.db"
      source_type: "sqlite"
      validate: true
    production:
      engine_type: "workshop"
      source: "DataSets/StampingWorkshop/data.db"
      planning:
        constraints:
          demand_mode: 3
          use_kitting: true
          soft_capacity: true
          CSP: false
        objective:
          job_bias: -0.001
          waittime: 1
        iterations: 1
        solver:
          threads: 4
          time_limit: 60
```

产能、工艺、日历、班制、物料、齐套、库存和批量等结构约束应来自数据接口。配方只启用相应能力或设置策略，不重复制造另一套业务事实。

## 6. 作业排程配方

排程配方使用 `circular_sequence`。它关注已释放任务包在局部生产单元内的精确顺序。

```yaml
context:
  inputs:
    data_acquisition:
      source: "DataSets/InjectionMoldingWorkshop/data.db"
      source_type: "sqlite"
      validate: true
      property_mappings:
        color: property_1
        cap_type: property_2
        container_capacity: property_3
    production:
      engine_type: "circular_sequence"
      scheduling:
        workcenter: 2
        sequence_length: 40
        cycle_count: 3
        constraints:
          enable_capacity_cons: true
          enable_demand_cons: true
          enable_sequence_changeover_cons: true
          enable_circular_changeover_cons: true
        objective:
          color: 0.1
          capacity: 1
        changeover:
          sequence:
            property: color
            name: color
          circular:
            property: container_capacity
            name: capacity
        solver:
          threads: 4
          time_limit: 60
```

业务属性通过 `property_mappings` 映射到标准属性字段。`color` 只是样例业务属性，不是固定字段；其他场景可使用型号、模具、产品族等实际属性。

## 7. 目标系统与现场规则控制

系统预置目标优先进入 `objective_system`；客户按场景定义的边界、瓶颈、共识和平衡信号进入 `marginal_control`。

```yaml
register:
  - "capabilities.objective_system.register_objective_system_capability"
  - "marginal_control.capability.register_marginal_control_capabilities"

pipeline:
  - "impact_analysis"
  - "local_adjustment"
  - "objective_construction"

context:
  inputs:
    marginal_control:
      method: boundary_control
      boundary:
        workcenter_A:
          lower_bound: 0
          upper_bound: 12
    objective_system:
      strategy: raw
      terms:
        - name: waittime
          weight: 1
          sense: min
```

默认不要启用权重治理归一化；只有业务明确要求并经过敏感性验证后才配置相应策略。颗粒度目标名应与能力目录和实际目标材料一致。

## 8. 计划联动配方

计划联动以 MPS 分析结果为输入，将偏差转换为计划信号、目标调整、边缘控制和释放包。

```yaml
register:
  - "capabilities.planning_system.register_planning_system_capabilities"

pipeline:
  - "impact_analysis"

context:
  inputs:
    planning_system:
      planning_report: {}
      extra_biases: []
```

实际配方应提供真实的计划分析结果或由上游生产计划动作写入 `derived.production_analysis.planning`。不要为了让流程“能跑”而构造与业务无关的空偏差。

## 9. 运行配方

```python
from toolkit import create_standard_engine
from examples.recipe_loader import (
    context_from_recipe,
    load_recipe,
    pipeline_from_recipe,
    register_recipe_capabilities,
)

recipe = load_recipe("production_scheduling")
engine, cap_reg, _action_reg, _auditor = create_standard_engine(max_workers=4)
register_recipe_capabilities(cap_reg, recipe)

ctx = context_from_recipe(recipe)
result = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
```

AI Agent 可优先读取 `capabilities.yaml` 和配方目录，选择已有模板后只修改场景数据、属性映射、规则开关和受控参数。

## 10. 编写检查表

### 10.1 语义

- 配方名称和用途能否准确说明业务场景？
- 结构约束是否已由标准数据接口表达？
- 规则约束是否确实需要显式启用？
- 目标项是否能映射到已开放的目标材料？
- planning 与 scheduling 的边界是否清楚？

### 10.2 运行

- 每个 pipeline 动作是否有已注册处理器？
- 数据源路径是否为发行目录相对路径？
- 线程数和时间限制是否符合授权 profile？
- 未配置独立结果文件时，派发动作是否允许 `skipped`？
- `expected_outputs` 是否有真实测试断言？

### 10.3 发布

- 是否包含部署主机绝对路径、原始硬件标识或授权文件内容？
- 是否把尚未开放的动作写成当前可用功能？
- 是否暴露受保护组件的实现细节？
- 是否保持 `write_database: false` 或显式独立结果文件？

## 11. 测试

以下测试应在商业版发行目录的独立副本中执行；运行环境需具备匹配平台、CPU 架构和 Python 版本的运行组件，并配置有效商业授权：

```bash
python3 -m compileall -q DecisioCore web_cockpit
python3 web_cockpit/demo_console_api.py --host 127.0.0.1 --port 8765
```

新增配方至少增加四类测试：加载成功、能力注册成功、输入结构正确、关键输出可验证。求解型配方还应在目标商业环境中执行一次真实链路，并保留结果摘要。
