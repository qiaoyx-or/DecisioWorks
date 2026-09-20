# DecisioWorks 开发手册导航

本目录面向需要接入、编排或扩展 DecisioWorks 的开发者、实施伙伴与 AI Agent。手册以 DecisioCore 当前实现为准，说明如何把业务数据、标准动作、能力节点和执行模式组织为可运行的生产决策链路。

## 1. 阅读路径

| 目标 | 建议先读 | 继续阅读 |
|---|---|---|
| 从完整应用示例开始接入 | [开发者接入包](../../developer-starter/README.zh-CN.md) | [配置、结果与比较](../../developer-starter/docs/reference.zh-CN.md) |
| 从自己的程序调用 DecisioCore | [API 开发手册](api-development-guide.md) | [API 参数与返回值参考](api-reference.md) |
| 查询入口、参数、输出与异常 | [API 参数与返回值参考](api-reference.md) | [业务参数详解](api-business-parameters.md)、[结果与错误详解](api-results-and-errors.md) |
| 从目标、规则到反馈联动 | [模块调用示例](api-module-recipes.md) | [可执行场景示例](examples/api_walkthrough.py) |
| 理解一条决策链怎样运行 | [标准动作与执行编排](standard-actions-and-execution.md) | [配方编写](recipe-authoring-guide.md) |
| 编写或修改 YAML 配方 | [配方编写](recipe-authoring-guide.md) | [标准动作与执行编排](standard-actions-and-execution.md) |
| 新增行业能力或替换实现 | [能力扩展](capability-extension-guide.md) | [标准动作与执行编排](standard-actions-and-execution.md) |
| 接入业务数据 | [数据读取参数](api-business-parameters.md) | [场景配方](../../DecisioCore/examples/agent_recipes/) |
| 配置生产计划或作业排程 | [业务参数详解](api-business-parameters.md) | [场景配方](../../DecisioCore/examples/agent_recipes/) |
| 理解目标和规则控制 | [模块调用示例](api-module-recipes.md) | [能力扩展](capability-extension-guide.md) |

## 2. API 手册与专题指南

### API 开发手册与参数参考

[API 开发手册](api-development-guide.md)按环境准备、第一次调用、业务数据读取、生产求解、结果获取和能力扩展组织，说明 Python API、配方、CLI 与 Web HTTP 接口的区别。

[API 参数与返回值参考](api-reference.md)提供执行器、上下文、动作结果、能力注册、生产配置、配方与 Agent 入口的索引。首次接入先运行已有业务能力，再学习扩展处理器。

- [业务参数详解](api-business-parameters.md)：类型、必填项、默认值、校验模式、约束与模型适用范围。
- [结果与错误详解](api-results-and-errors.md)：结果记录、需求与产能指标、切换审计、JSON 导出和错误解析。
- [模块调用示例](api-module-recipes.md)：目标治理、规则分析和生产结果到反馈的调用。
- [真实调用脚本](examples/api_walkthrough.py)：冲压、注塑、调整后重算、结果投影和只读检查。
- [实际运行示例](api-worked-examples.md)：输入规模、真实业务结果、目标取舍和反馈信号解读。

### 2.1 标准动作与执行编排开发手册

说明 `DecisionContext`、`ActionResult`、标准动作的输入输出约定，以及 Pipeline、DAG、FSM 三种执行模式。适合先建立整体运行模型。

### 2.2 能力编排配方规范与编写手册

说明 recipe 的 `register`、`pipeline`、`context`、`expected_outputs` 和 `safety`，并给出计划、排程和联动配方的编写与验收方法。

### 2.3 能力注册与插件式扩展手册

说明能力处理器如何注册到标准动作、如何按优先级选择实现、如何返回结构化结果，以及怎样为扩展提供输入输出说明、能力目录、配方和测试。

## 3. 开发入口

常用导入入口：

```python
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine
```

运行前应在产品根目录启动，并将 `DecisioCore` 加入 `PYTHONPATH`。当前 `toolkit` 导入链会加载受控运行组件，因此应先准备匹配的运行环境与授权。仅学习动作与能力注册时，使用[能力扩展指南](capability-extension-guide.md)中的处理器示例，并遵循 API 手册的导入说明。

配方入口：

```python
from examples.recipe_loader import (
    context_from_recipe,
    load_recipe,
    pipeline_from_recipe,
    register_recipe_capabilities,
)
```

能力目录：

- `DecisioCore/action_contracts.yaml`：标准动作输入、输出和失败条件。
- `DecisioCore/capabilities.yaml`：可注册能力、动作映射和概念目录。
- `DecisioCore/examples/agent_recipes/`：可执行意图模板。
- [配套调用脚本](examples/api_walkthrough.py)：运行场景、导出结果并检查输入数据保持不变。

## 4. 使用约定

1. 业务编排只调用标准动作和能力注册表，不直接调用底层求解实现。
2. 可复用中间数据写入 `ctx.derived`；约束写入 `ctx.constraints`；候选解写入 `ctx.solutions`。
3. 能力失败应返回 `ActionResult.failed`，由执行器形成统一错误记录。
4. 数据库结果回写默认关闭；需要持久化时，只能显式配置独立结果文件。
5. `disturbance_detection` 与 `collaborative_reconstruction` 尚无随包可调用实现；编写配方时请选择已有能力，或注册自己的处理器。
6. 标准化数据接口承载结构约束；显式编排承载规则约束和策略控制，避免在 recipe 中重复定义稳定业务事实。

## 5. 最小验证命令

开发扩展时使用独立的产品副本，并确认操作系统、CPU 架构、Python 版本、运行组件和授权相互匹配。在该副本的根目录查看示例参数：

```bash
python docs/developer-guides/examples/api_walkthrough.py --help
```

然后按 [API 开发手册](api-development-guide.md)运行冲压或注塑案例，检查 `best_solution`、分析结果、动作历史和授权状态。将实际输出与业务验收条件逐项比较后，再部署扩展。

## 6. 常用术语

| 术语 | 本手册中的含义 |
|---|---|
| 能力编排配方（recipe） | 指定能力、执行顺序、输入配置与预期输出的 YAML 文件 |
| 标准动作 | 数据读取、方案生成等统一的执行步骤；由注册的处理器完成 |
| 数据接口约定 | 数据对象、字段、类型和关系的表达规则；`contract`、`data_contract` 保留原 API 名称 |
| 目标材料 | 参与目标函数计算的项，如累计需求偏差或切换量；其加权贡献与业务实际量分别解释 |
| 现场规则控制（`marginal_control`） | 表达业务规则、允许调整的范围、瓶颈与共识 |
| 载荷（payload） | 传递给后续模块的数据结构；处理状态说明接收模块是否已经读取并处理，配置是否进入求解还需核对模型与结果 |
| 结果导出（`execution_dispatch`） | 将结果写入显式指定的独立文件；现场任务下发由应用另行实现 |
| 审计 | 按记录和统一口径核对配置、执行过程或计算结果 |
