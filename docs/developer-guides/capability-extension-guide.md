# 能力注册与插件式扩展手册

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

## 2. 能力处理器契约

处理器必须接受以下任一签名：

```python
handler(ctx)
handler(ctx, params)
```

返回值必须是：

```python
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
- 审计摘要和边界信息放在 `ctx.metadata`。

## 3. 注册一个最小能力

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

标准动作的 `CapabilityAction` 会把动作配置中的 `params` 传给能力处理器。对于基于 recipe 的业务能力，更常见的做法是让处理器从 `ctx.inputs.<domain>` 读取业务配置，而把 `params` 用于执行层覆盖或测试注入。

```python
action = action_reg.create(
    StandardActionType.IMPACT_ANALYSIS,
    {"params": {"threshold": 0.75}},
)
result = action.execute(ctx)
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

```python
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

业务可预期失败应返回结构化结果：

```python
from standard_action_api import ActionResult

if not ctx.inputs.get("quality"):
    return ActionResult.skipped(ctx, "quality input is not configured")

if "business_data" not in ctx.derived:
    return ActionResult.failed(ctx, "business_data is required")
```

动作执行阶段识别出的授权错误会进入结构化错误记录；导入阶段的异常还需要在应用启动处处理。遇到授权错误时停止后续求解，并提示用户检查授权、运行组件和工作目录。对外错误响应可保留错误码与处理建议，详细诊断放在访问受控的日志中；共享日志前移除授权文件内容、原始硬件标识和客户敏感数据。

## 8. 将能力接入配方

首先提供公开注册函数：

```python
def register_quality_risk_capability(cap_reg) -> None:
    ...
```

然后在 recipe 中声明：

```yaml
register:
  - "capabilities.quality_risk.register_quality_risk_capability"

pipeline:
  - "data_acquisition"
  - "impact_analysis"

context:
  inputs:
    quality:
      threshold: 0.8
```

最后在处理器中从 `ctx.inputs.quality` 读取配置，并将结果写入 `ctx.derived.quality_risk`。

## 9. 同步更新机器可读目录

让自己的扩展可被程序和 Agent 发现时，一并提供以下内容：

1. `DecisioCore/capabilities.yaml`：注册函数、动作、输入、输出和概念。
2. `DecisioCore/action_contracts.yaml`：只有新增或改变标准动作契约时更新。
3. `DecisioCore/examples/agent_recipes/`：提供最小可运行配方。
4. 扩展项目的测试目录：注册、优先级、返回值、失败和真实链路测试。
5. 扩展使用说明：输入输出、配置方法、业务语义和适用条件。

机器可读目录应描述当前可用能力。尚未开放的能力必须显式标注状态，不能进入默认可运行配方。

## 10. 扩展层级选择

### 10.1 数据接入扩展

适合新增数据源适配器、映射或校验器。输出应回到统一 `business_data`，不能让后续能力同时维护多套行业数据结构。

### 10.2 规则能力扩展

适合显式启用的行业规则、局部边界或策略控制。优先注册到 `impact_analysis`、`local_adjustment` 或现有约束解析动作。

### 10.3 目标能力扩展

先确认底层已存在真实目标材料，再在 `objective_system` 中增加语义映射。不能只增加名称而没有实际求解落点。

### 10.4 分析能力扩展

分析指标应能从业务数据和结果稳定计算，并写入独立的 `derived` 区域。工作负荷、空闲和等待等结果指标适合在分析层形成可解释输出。

### 10.5 引擎适配扩展

只在需要连接新模型或求解能力时进入 `engine_adapters`。适配层负责参数和结果映射，不承担额外业务加工，也不把底层专用类型直接暴露给 recipe。

## 11. 测试模板

```python
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine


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
- 返回值符合 `ActionResult` 契约。
- 已进入 `capabilities.yaml`。
- 有最小 recipe 和正反例测试。
- 目标商业部署环境中可运行。
- 不绕开授权、数据只读和派发边界。
- 使用说明中的参数、返回值和适用条件与实际行为一致。
