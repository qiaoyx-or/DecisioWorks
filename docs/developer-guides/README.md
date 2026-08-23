# DecisioWorks 开发手册导航

本目录面向需要接入、编排或扩展 DecisioWorks 的开发者、实施伙伴与 AI Agent。手册以 DecisioCore 当前实现为准，说明如何把业务数据、标准动作、能力节点和执行模式组织为可运行的生产决策链路。

## 1. 阅读路径

| 目标 | 建议先读 | 继续阅读 |
|---|---|---|
| 理解一条决策链怎样运行 | `standard-actions-and-execution.md` | `recipe-authoring-guide.md` |
| 编写或修改 YAML 配方 | `recipe-authoring-guide.md` | `standard-actions-and-execution.md` |
| 新增行业能力或替换实现 | `capability-extension-guide.md` | `standard-actions-and-execution.md` |
| 接入业务数据 | `recipe-authoring-guide.md` 的“最小可运行配方” | `../../DecisioCore/examples/agent_recipes/` |
| 配置生产计划或作业排程 | `recipe-authoring-guide.md` | `../../DecisioCore/examples/agent_recipes/` |
| 理解目标和现场规则控制 | `recipe-authoring-guide.md` 的“目标配置” | `capability-extension-guide.md` |

## 2. 三份核心手册

### 2.1 标准动作与执行编排开发手册

说明 `DecisionContext`、`ActionResult`、标准动作契约，以及 Pipeline、DAG、FSM 三种执行模式。适合先建立整体运行模型。

### 2.2 能力编排配方规范与编写手册

说明 recipe 的 `register`、`pipeline`、`context`、`expected_outputs` 和 `safety`，并给出计划、排程和联动配方的编写与验收方法。

### 2.3 能力注册与插件式扩展手册

说明能力处理器如何注册到标准动作、如何按优先级选择实现、如何返回结构化结果，以及怎样为新能力补充契约、目录、配方和测试。

## 3. 开发入口

稳定导入面：

```python
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine
```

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
- `随包样例与 Web 健康检查/`：接口行为和回归测试。

## 4. 统一边界

1. 业务编排只调用标准动作和能力注册表，不直接调用底层求解实现。
2. 可复用中间数据写入 `ctx.derived`；约束写入 `ctx.constraints`；候选解写入 `ctx.solutions`。
3. 能力失败应返回 `ActionResult.failed`，由执行器形成统一错误记录。
4. 数据库结果回写默认关闭；需要持久化时，只能显式配置独立结果文件。
5. `disturbance_detection` 与 `collaborative_reconstruction` 当前仍是规划动作，不能作为已实现能力写入交付配方。
6. 标准化数据接口承载结构约束；显式编排承载规则约束和策略控制，避免在 recipe 中重复定义稳定业务事实。

## 5. 最小验证命令

请在商业版发行目录的独立副本中完成扩展与验证，并确认操作系统、CPU 架构、Python 版本、运行组件和授权相互匹配。不要直接在正在运行的生产部署目录中开发或测试。验证命令应从副本根目录运行：

```bash
python3 -m compileall -q DecisioCore web_cockpit
python3 web_cockpit/demo_console_api.py --host 127.0.0.1 --port 8765
```

配方涉及真实求解时，还应在目标部署环境中使用有效商业授权执行目标 recipe，并检查 `best_solution`、分析结果、动作历史和授权状态。验证通过后，再将已确认的扩展内容部署到生产环境。
