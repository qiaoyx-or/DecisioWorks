# DecisioWorks 商业版 v1.4.0

[English](README.md) | [简体中文](README.zh-CN.md)

DecisioWorks 是面向制造业生产决策的可运行工具包，覆盖标准化数据接入、业务建模、能力编排、目标治理、受控求解、结果分析与计划联动。商业版以目录形式交付，DecisioCore 与 Web 驾驶舱以源码提供，受保护计算内核以独立运行组件提供。

产品主页：[https://qiaoyx-or.github.io/production-decision-sandbox/](https://qiaoyx-or.github.io/production-decision-sandbox/)

## Wiki 文档中心

欢迎访问 [DecisioWorks Wiki](https://github.com/qiaoyx-or/DecisioWorks/wiki)。Wiki 集中介绍产品定位、制造业生产决策场景、标准化数据接口、能力链、接入思路、教学材料和工具包的评估方法。希望了解设计理念与应用背景时，可先阅读 Wiki；需要安装、授权和 API 细节时，再结合下面的发行文档使用。

## 快速入口

1. 准备 Linux x86_64、Python 3.11 或 3.12 环境，并安装 `requirements.txt`。
2. 在发行包根目录运行 `python3 web_cockpit/demo_console_api.py --host 127.0.0.1 --port 8765`。
3. 浏览器访问 `http://127.0.0.1:8765/`。首次申请授权时，按[快速使用](QUICK_START.md)通过 Web 驾驶舱生成申请文件。
4. 将收到的 `license.rkey` 放在发行包根目录，重启 Web 服务，检查授权状态并运行随包场景。Docker 部署的申请与挂载步骤见快速使用文档。

## 发行范围

- DecisioCore：数据接入、编排、目标、分析与计划联动源码。
- web_cockpit：能力展示与本地运行入口。
- 受保护计算内核及配套授权运行组件。
- 数据策略：`solver_ready`；随包数据：共 147 个完整 SolverReady 数据集，详见 Web 场景目录与发行清单。

详细步骤见 [QUICK_START.md](QUICK_START.md)，授权边界见 [COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md)，开发扩展见 [docs/README.md](docs/README.md)。
