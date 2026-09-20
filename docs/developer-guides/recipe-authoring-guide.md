# 能力编排配方规范与编写手册

适用版本：1.4.0。先按 [API 开发手册](api-development-guide.md)准备环境，在产品根目录运行，并配置 `PYTHONPATH`。第 4～7 节提供完整配方；第 3 节是结构示意，第 8 节说明接入上游报告的位置。

## 1. 配方的定位

配方（recipe）是可执行的业务意图模板。它把“注册哪些能力、按什么顺序执行、输入什么场景配置、期望得到什么结果”放入一个可审计的 YAML 文件。

各部分的职责如下：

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

结构示意如下；空的 `register` 和 `pipeline` 需要按具体任务填写，完整示例见后文。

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

表示配方结构版本，与产品版本分开管理。本文示例使用当前加载器对应的 `1.0`；修改业务配置时保留此值。

### 3.2 name 与 purpose

- `name` 使用稳定、可搜索的英文标识。
- `purpose` 用一句话说明该配方处理的业务任务。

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
purpose: "加载业务数据并校验标准接口对象。"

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

该配方检查业务数据读取与必要集合，不执行求解。ContractReady 表示数据接口就绪，SolverReady 表示数据已通过相应求解链路验证；这里的 `validate: true` 只启用调用层的 `engine_ready` 检查，数据集是否达到 SolverReady 还需结合模型适配和实际求解验证。

## 5. 生产计划配方

计划配方使用 `workshop` 引擎类型。将下面的完整示例写入产品根目录的 `planning_example.yaml`，再按第 9 节运行。业务参数放入 `production.planning`。

```yaml
recipe_version: "1.0"
name: "planning_example"
purpose: "Run a production plan with explicit constraints and objective weights."
register:
  - "capabilities.data_acquisition.register_business_data_acquisition"
  - "capabilities.production.register_production_capabilities"
pipeline:
  - "data_acquisition"
  - "constraint_parsing"
  - "solution_generation"
  - "solution_selection"
  - "solution_evaluation"
context:
  inputs:
    data_acquisition:
      source: "DataSets/StampingWorkshop/data.db"
      source_type: "sqlite"
      read_only: true
      filter_by_demand: true
      validation_mode: "engine_ready"
    production:
      engine_type: "workshop"
      source: "DataSets/StampingWorkshop/data.db"
      planning:
        constraints:
          enable_demand_cons: true
          demand_cons_mode: 3
          enable_kitting_cons: true
          enable_capacity_cons: true
          capacity_soft: true
          CSP: false
        objective:
          job_bias: -0.001
          waittime: 1
        iterations: 0
        solver:
          threads: 4
          time_limit: 60
```

产能、工艺、日历、班制、物料、齐套、库存和批量等结构约束应来自数据接口。配方只启用相应能力或设置策略，不重复制造另一套业务事实。

## 6. 作业排程配方

排程配方使用 `circular_sequence`，处理已确认物料条件的任务在局部生产单元内的顺序。将完整示例写入 `scheduling_example.yaml`；其中预处理配置对应随包注塑数据，换用其他数据时应重新确认适用性。

```yaml
recipe_version: "1.0"
name: "scheduling_example"
purpose: "Run circular-sequence scheduling for the supplied injection-molding data."
register:
  - "capabilities.data_acquisition.register_business_data_acquisition"
  - "capabilities.production.register_production_capabilities"
pipeline:
  - "data_acquisition"
  - "constraint_parsing"
  - "solution_generation"
  - "solution_selection"
  - "solution_evaluation"
context:
  inputs:
    data_acquisition:
      source: "DataSets/InjectionMoldingWorkshop/data.db"
      source_type: "sqlite"
      read_only: true
      filter_by_demand: true
      validation_mode: "engine_ready"
      property_mappings:
        color: property_1
        cap_type: property_2
        container_capacity: property_3
    production:
      engine_type: "circular_sequence"
      source: "DataSets/InjectionMoldingWorkshop/data.db"
      scheduling:
        preprocess:
          enabled: true
          handlers:
            - normalize_capacity_integer_fields
            - validate_batch_productivity_multiple
            - validate_demand_batch_multiple
          failure_policy: error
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

通用目标配置进入 `objective_system`；按场景定义的规则、调整范围、瓶颈与协同要求进入 `marginal_control`。下面的配方只生成规则报告和目标权重；`workcenter_A` 为教学标识，接入实际模型时需要映射到业务对象。

```yaml
recipe_version: "1.0"
name: "objective_rule_example"
purpose: "Prepare an operational-rule report and objective weights."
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
      strategy: weighted_sum
      enable_governance: false
      terms:
        - name: waittime
          weight: 1
          sense: min
```

初次接入可保留不启用权重归一化的默认设置；启用前比较归一化前后的有效权重和结果变化。目标项名称及作用粒度应与能力目录和实际目标材料一致。

## 8. 计划联动配方

计划联动以主生产计划（MPS）分析结果为输入，将偏差转换为计划信号、目标调整、现场规则控制配置，并按配置生成释放包。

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

上面的空对象仅表示配置位置。运行时提供计划分析结果，或让上游生产计划动作写入 `derived.production_analysis.planning`。完整调用见[计划联动示例](api-module-recipes.md)。

## 9. 运行配方

以下代码运行第 5 节的完整计划配方。将文件名改为 `scheduling_example.yaml` 可运行第 6 节；两者都需要有效授权，资源设置应按当前授权调整。第 4 节的数据读取与第 7 节的规则准备不生成 `best_solution`，应分别检查业务数据或目标、规则报告。

```python
from toolkit import create_standard_engine
from examples.recipe_loader import (
    context_from_recipe,
    load_recipe,
    pipeline_from_recipe,
    register_recipe_capabilities,
)

recipe = load_recipe("planning_example.yaml")
engine, cap_reg, _action_reg, _auditor = create_standard_engine(max_workers=4)
register_recipe_capabilities(cap_reg, recipe)

ctx = context_from_recipe(recipe)
result = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
if result.metadata.get("errors"):
    raise RuntimeError(result.metadata["errors"])
if result.best_solution is None:
    raise RuntimeError("No selected production result")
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
- 线程数和求解时限是否符合所持授权的配置限制？
- 未配置独立结果文件时，结果导出动作是否允许 `skipped`？
- `expected_outputs` 是否有真实测试断言？

### 10.3 配方共享

- 是否包含部署主机绝对路径、原始硬件标识或授权文件内容？
- 是否把尚未开放的动作写成当前可用功能？
- 配方使用的能力是否在接收方环境中可用？
- 是否保持 `write_database: false` 或显式独立结果文件？

## 11. 测试

新增配方至少检查四件事：加载成功、能力注册成功、输入结构正确、关键输出符合预期。可以先在独立产品副本中运行标准样例，再执行自己的配方并比较差异：

```bash
python docs/developer-guides/examples/api_walkthrough.py --scenario planning --threads 16 --time-limit 60 --output-dir outputs/recipe-check/planning
```

运行前根据授权调整线程与时限，并选用新的输出目录。为自己的配方建立正常输入、缺失字段、错误规则和导出失败的测试，保留数据摘要、配置、结果及业务验收记录。
