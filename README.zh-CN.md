# DecisioWorks 商业版 v1.4.0

[English](README.md) | [简体中文](README.zh-CN.md)

DecisioWorks 是面向制造业生产决策的可运行工具包，覆盖标准化数据接入、业务建模、能力编排、目标治理、受控求解、结果分析与计划联动。商业版以目录形式交付，DecisioCore 与 Web 驾驶舱以源码提供，受保护计算内核以独立运行组件提供。

产品主页：[https://qiaoyx-or.github.io/production-decision-sandbox/](https://qiaoyx-or.github.io/production-decision-sandbox/)

## 快速入口

1. 准备 Linux x86_64、Python 3.11 或 3.12 环境，并安装 `requirements.txt`。
2. 将合法 `license.rkey` 放到发行目录根部，或按部署说明挂载到该位置。
3. 运行 `python3 web_cockpit/demo_console_api.py --host 127.0.0.1 --port 8765`。
4. 浏览器访问 `http://127.0.0.1:8765/`。

## 发行范围

- DecisioCore：数据接入、编排、目标、分析与计划联动源码。
- web_cockpit：能力展示与本地运行入口。
- 受保护计算内核及配套授权运行组件。
- 数据策略：`solver_ready`；随包数据：共 147 个完整 SolverReady 数据集，详见 Web 场景目录与发行清单。

详细步骤见 [QUICK_START.md](QUICK_START.md)，授权边界见 [COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md)，开发扩展见 [docs/README.md](docs/README.md)。
