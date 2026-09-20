# 能力注册与插件式扩展手册

适用版本：1.4.0。先按 [API 开发手册](api-development-guide.md)配置产品根目录、`PYTHONPATH`、依赖和授权。下例是应用自定义扩展，用于演示注册与调用；示例模块由使用者创建。

## 1. 扩展模型

DecisioCore 通过能力注册表把标准动作与具体实现解耦。新增行业能力时，优先注册处理器，而不是修改标准动作类或在流程中直接调用算法。

```text
标准动作
  -> CapabilityRegistry.resolve
  -> 选择已启用且优先级最高的能力条目
  -> 调用处理器
  -> 规范化为 ActionResult
  -> 写入能力历史与动作审计
```

这种结构允许同一标准动作存在多个实现，例如基础数据读取、行业数据读取或受控测试实现，并通过优先级、启用状态或选择器决定实际调用项。

## 2. 能力处理器输入输出约定

处理器必须接受以下任一签名：

```text
handler(ctx)
handler(ctx, params)
```

返回值必须是：

```text
DecisionContext
ActionResult
```

无效返回值会被包装为 `CapabilityInvokeError`。处理器应遵守上下文分区：

- 原始业务输入放在 `ctx.inputs`。
- 可复用中间结果放在 `ctx.derived`。
- 约束放在 `ctx.constraints`。
- 目标放在 `ctx.objective`。
- 候选方案追加到 `ctx.solutions`。
- 选中方案放在 `ctx.best_solution`。
- 审计摘要和规则信息放在 `ctx.metadata`。

## 3. 注册一个最小能力

将下面的完整代码放入独立产品副本根目录下的 `quality_extension.py`。它保留在应用侧，无需新增或修改 `DecisioCore/capabilities` 中的模块。

```python
from standard_action_api import DecisionContext, StandardActionType


def register_quality_risk_capability(cap_reg) -> None:
    def analyze_quality_risk(
        ctx: DecisionContext,
        params=None,
    ) -> DecisionContext:
        config = dict(ctx.inputs.get("quality") or {})
        config.update(params or {})
        threshold = float(config.get("threshold", 0.8))
        records = ctx.derived.get("business_data")
        if records is None:
            raise ValueError("business_data is required")

        ctx.derived["quality_risk"] = {
            "threshold": threshold,
            "candidates": [],
        }
        return ctx

    cap_reg.register_handler(
        StandardActionType.IMPACT_ANALYSIS,
        analyze_quality_risk,
        version="1.0",
        priority=20,
        tags={"domain": "quality", "purpose": "impact-analysis"},
    )
```

这个示例演示注册、配置读取和结果保存，`candidates` 的筛选逻辑需由应用实现。注册函数只负责注册处理器；业务数据读取和外部调用在执行阶段完成。

## 4. 参数从哪里来

标准动作的 `CapabilityAction` 会把动作配置中的 `params` 传给能力处理器。对于基于 recipe 的业务能力，更常见的做法是让处理器从 `ctx.inputs.<domain>` 读取业务配置，而把 `params` 用于执行层覆盖。以下示例在第 3 节文件已存在的产品根目录运行：

```python
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine
from quality_extension import register_quality_risk_capability

engine, cap_reg, action_reg, auditor = create_standard_engine()
register_quality_risk_capability(cap_reg)
ctx = DecisionContext(inputs={"quality": {"threshold": 0.8}})
ctx.derived["business_data"] = {"orders": []}
action = action_reg.create(
    StandardActionType.IMPACT_ANALYSIS,
    {"params": {"threshold": 0.75}},
)
result = action.execute(ctx)
if result.status.value != "ok":
    raise RuntimeError(result.error)
assert result.context.derived["quality_risk"]["threshold"] == 0.75
```

同一参数不要同时在 `params`、`ctx.inputs` 和模块常量中维护三份来源。业务配置优先进入上下文，执行器参数保持小而明确。

## 5. 版本、优先级和启用状态

每个能力条目包含：

- `name`
- `version`
- `priority`
- `tags`：用于记录能力的业务域、用途或技术属性，类型为 `dict[str, str]`
- `singleton`
- `enabled`
- `id`

默认解析规则是：只考虑 `enabled=True` 的条目，并选择优先级最高者。

下面的片段演示已有处理器如何禁用返回的注册项：

```text
entry = cap_reg.register_handler(
    "impact_analysis",
    handler,
    version="2.1",
    priority=50,
)

entry.enabled = False
```

建议：

1. 基础实现使用稳定的中等优先级。
2. 行业实现只有在适用条件明确时才提高优先级。
3. 测试替身只注册到测试专用的执行器，实际业务请求使用正式处理器。
4. 禁用旧实现时保留版本和迁移说明，避免静默切换。

需要自定义选择时，可以使用 `resolve(name, selector=...)`，但业务流程应优先依靠明确注册策略，不把复杂业务判断藏进选择器。

## 6. 单例能力

`singleton=True` 时，能力工厂生成的处理器会被线程安全地延迟缓存。适合初始化成本较高且本身线程安全的无状态服务。

不适合设为单例的情况：

- 处理器在实例字段中保存某次请求的数据。
- 底层客户端或模型实例不支持并发。
- 授权、线程数或求解器参数需要按请求隔离。

生产求解对象通常应放入 `ctx.derived`，与请求上下文一起管理，而不是成为全局单例。

## 7. 失败、跳过与授权异常

业务可预期失败应返回结构化结果。以下函数演示将该业务域设为可选输入时的前置检查；它与第 3 节采用默认参数的模板是两种不同策略，按应用需求选择：

```python
from standard_action_api import ActionResult

def check_quality_input(ctx):
    if not ctx.inputs.get("quality"):
        return ActionResult.skipped(ctx, "quality input is not configured")

    if "business_data" not in ctx.derived:
        return ActionResult.failed(ctx, "business_data is required")
    return ActionResult.ok(ctx)
```

动作执行阶段识别出的授权错误会进入结构化错误记录；导入阶段的异常还需要在应用启动处处理。遇到授权错误时停止后续求解，并提示用户检查授权、运行组件和工作目录。对外错误响应可保留错误码与处理建议，详细诊断放在访问受控的日志中；共享日志前移除授权文件内容、原始硬件标识和客户敏感数据。

## 8. 将能力接入配方

在产品根目录提供第 3 节的 `quality_extension.py` 后，将下面的完整配方写入同目录的 `quality_check.yaml`。数据读取和扩展处理分别注册，并显式提供数据源。

```yaml
recipe_version: "1.0"
name: "quality_check"
purpose: "Demonstrate data loading and an application-defined analysis handler."
register:
  - "capabilities.data_acquisition.register_business_data_acquisition"
  - "quality_extension.register_quality_risk_capability"

pipeline:
  - "data_acquisition"
  - "impact_analysis"

context:
  inputs:
    data_acquisition:
      source: "DataSets/StampingWorkshop/data.db"
      source_type: "sqlite"
      read_only: true
      filter_by_demand: true
      validation_mode: "engine_ready"
    quality:
      threshold: 0.8
```

运行配方并核对模板输出：

```python
from toolkit import create_standard_engine
from examples.recipe_loader import (
    load_recipe, context_from_recipe, pipeline_from_recipe,
    register_recipe_capabilities,
)

recipe = load_recipe("quality_check.yaml")
engine, cap_reg, _, _ = create_standard_engine()
register_recipe_capabilities(cap_reg, recipe)
ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), context_from_recipe(recipe))
if ctx.metadata.get("errors"):
    raise RuntimeError(ctx.metadata["errors"])
assert ctx.derived["quality_risk"] == {"threshold": 0.8, "candidates": []}
```

这里验证的是数据读取、扩展注册和配置传递；质量风险筛选逻辑仍由应用实现。此例使用通用配方加载器，它会导入配方中声明的模块，因此只运行可信配方。`ai_toolkit.run_recipe` 另有注册函数白名单，不能直接用它执行任意自定义注册路径。

## 9. 同步更新机器可读目录

直接 Python 调用只需注册处理器。希望扩展也能通过应用的能力目录被发现时，再在自己的集成副本中维护以下内容：

1. `DecisioCore/capabilities.yaml`：注册函数、动作、输入、输出和概念。
2. `DecisioCore/action_contracts.yaml`：只有新增或改变标准动作输入输出约定时更新。
3. `DecisioCore/examples/agent_recipes/`：提供最小可运行配方。
4. 扩展项目的测试目录：注册、优先级、返回值、失败和真实链路测试。
5. 扩展使用说明：输入输出、配置方法、业务语义和适用条件。

机器可读目录描述可发现的能力，注册表决定实际调用的实现；两者需要分别配置。`capabilities.yaml` 中增加条目不会自动修改 Agent 的注册白名单。扩展的目录、加载方式和执行权限应在集成应用中一起确认。

## 10. 扩展层级选择

### 10.1 数据接入扩展

适合新增数据源适配器、映射或校验器。输出应回到统一 `business_data`，不能让后续能力同时维护多套行业数据结构。

### 10.2 规则能力扩展

适合显式启用的行业规则、局部边界或策略控制。优先注册到 `impact_analysis`、`local_adjustment` 或现有约束解析动作。

### 10.3 目标能力扩展

先确认模型已有对应目标计算项，再在 `objective_system` 中增加业务名称、方向和权重映射，并通过实际求解核对生效情况。

### 10.4 分析能力扩展

分析指标应能从业务数据和结果稳定计算，并写入独立的 `derived` 区域。工作负荷、空闲和等待等结果指标适合在分析层形成可解释输出。

### 10.5 引擎适配扩展

只在需要连接新模型或求解能力时进入 `engine_adapters`。适配层负责参数和结果映射，不承担额外业务加工，也不把底层专用类型直接暴露给 recipe。

## 11. 测试模板

```python
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine
from quality_extension import register_quality_risk_capability


def test_quality_risk_capability_contract():
    engine, cap_reg, _action_reg, _auditor = create_standard_engine()
    register_quality_risk_capability(cap_reg)

    ctx = DecisionContext()
    ctx.derived["business_data"] = {"orders": []}

    result = engine.execute_pipeline(
        [StandardActionType.IMPACT_ANALYSIS],
        ctx,
    )

    assert result.derived["quality_risk"]["threshold"] == 0.8
    assert result.metadata["capability_history"][-1]["action"] == "impact_analysis"
    assert not result.metadata.get("errors")
```

至少覆盖：

- 正常输入。
- 缺失必填输入。
- 处理器返回 `skipped`。
- 无效返回值被拒绝。
- 多实现优先级与禁用状态。
- 并发或单例行为。
- recipe 注册和执行。
- 授权异常保持统一错误语义。

## 12. 扩展验收清单

将扩展接入实际业务前，逐项确认：

- 业务语义明确，输入输出可解释。
- 已注册到合适的标准动作。
- 返回值符合 `ActionResult` 约定。
- 若需要目录发现，已配置能力目录；若需要 Agent 调用，已确认其注册策略。
- 有最小 recipe 和正反例测试。
- 目标商业部署环境中可运行。
- 遵循授权、输入只读和独立结果导出设置。
- 使用说明中的参数、返回值和适用条件与实际行为一致。
