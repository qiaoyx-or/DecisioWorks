# DecisioWorks 开发者接入包

[English](README.md) | [接入与扩展](docs/integration.zh-CN.md) | [配置与结果参考](docs/reference.zh-CN.md) | [故障处理](docs/troubleshooting.zh-CN.md)

从两个完整场景开始接入生产决策能力：车间生产计划和循环序列排程。每个示例读取标准 SQLite 数据，通过 DecisioCore 标准动作运行，并导出可供应用检查的业务结果。

接入包包含四份可修改配置、基线与调整方案对比、实际计算负荷热点的扩展、计划反馈，以及自动化检查。应用代码与 DecisioCore 保持分离。

## 1. 准备产品环境

使用完整的 DecisioWorks 发行包，操作系统、Python 与运行组件应匹配，并将已签发的 `license.rkey` 放在产品根目录。激活已安装该发行包 `requirements.txt` 依赖的 Python 环境。接入包沿用启动器所用解释器，不会自动安装依赖。

下面的命令在完整发行包内的 `developer-starter/` 目录执行，`--product-root ..` 指向该发行包。若接入包来自源码工程或独立下载，将 `..` 替换为已安装产品的实际路径。运行组件应使用同一匹配发行版本，准备步骤与结果示例见[运行环境与示例结果](docs/compatibility.zh-CN.md)。

```bash
python run.py check --product-root .. --output outputs/environment
```

查看 `environment.json` 与 `summary.json`。该检查覆盖依赖、授权文件是否存在和运行组件导入；具体模型授权与求解资源上限由正式运行组件在模型运行时检查。

## 2. 检查数据并运行生产计划

```bash
python run.py run --product-root .. --config configs/planning-baseline.json --validate-only --output outputs/planning-data
python run.py run --product-root .. --config configs/planning-baseline.json --output outputs/planning-baseline
```

随包计划数据描述冲压车间。`data-report.json` 展示源表完整行数和数据层校验状态。求解后查看计划记录、需求与产能指标、时段/资源 CSV 明细，以及 `load-hotspots.json` 中的负荷热点。

配置示例采用 16 个求解线程、单次求解 60 秒。请按授权与运行环境设置，也可通过 `--threads` 和 `--time-limit` 覆盖。整个子进程默认超时为 240 秒，可通过 `--timeout` 调整；初始化、分析和导出另需时间。

## 3. 调整并比较结果

```bash
python run.py run --product-root .. --config configs/planning-adjusted.json --output outputs/planning-adjusted
python run.py compare --baseline outputs/planning-baseline --adjusted outputs/planning-adjusted --output outputs/planning-comparison
```

调整配置将 `waittime` 从 1.0 改为 0.1。`comparison.json` 列出实际配置变化、指标差值及两轮审计状态，`comparison.csv` 提供平面指标表。改变权重仍可能得到同一计划，需要结合有效材料和实际业务指标解释。

每次运行使用新的输出目录，重复调用不会覆盖已有结果。输入数据库只读，并核对运行前后的哈希。比较前还会检查结果文件完整性；请保留完整运行目录。负荷阈值和反馈开关的变化单独列在 `application_configuration_changes` 中。

## 4. 运行循环序列排程

```bash
python run.py run --product-root .. --config configs/scheduling-baseline.json --output outputs/scheduling-baseline
python run.py run --product-root .. --config configs/scheduling-adjusted.json --output outputs/scheduling-adjusted
python run.py compare --baseline outputs/scheduling-baseline --adjusted outputs/scheduling-adjusted --output outputs/scheduling-comparison
```

注塑示例比较序列方向的颜色变化与循环方向的容积属性变化，调整后更重视前者。该模型要求匹配的循环生产语义、属性映射与资源设置。应根据这些数据属性选择模型，而不只根据行业名称选择。

## 5. 使用自己的数据

```bash
python run.py run --product-root .. --config configs/planning-baseline.json --source /path/to/your/data.db --validate-only --output outputs/my-data-check
```

Windows 下使用 Windows 路径，包含空格时加引号。`--source` 覆盖配置中的来源。求解前按[数据映射说明](mappings/README.zh-CN.md)检查单位、编码、工艺、产能与齐套是否符合所选模型；输入检查通过后，还需通过求解确认可行性。

## 6. 接入和扩展

- [应用调用示例](examples/call_from_app.py)：从另一个 Python 程序发起运行，不改变宿主进程工作目录和导入路径。
- [负荷热点扩展](extensions/load_hotspots.py)：逐个检查计划时段/资源单元，处理零产能和超载。
- [接入与扩展指南](docs/integration.zh-CN.md)：说明实际调用顺序与应用能力注册方法。
- [配置与结果参考](docs/reference.zh-CN.md)：查询配置字段、输出文件、状态处理、单位和比较条件。

Linux 启动入口：`sh start.sh --help`；PowerShell：`./start.ps1 --help`。两个脚本转发相同的 CLI 参数，可用 `PYTHON` 环境变量指定解释器，也可直接执行 `python run.py`。

## 7. 验收与测试

```bash
python -m unittest discover -s tests -v
```

这些测试检查配置、扩展计算和结果比较，不运行生产求解器。端到端验收请执行两个场景各自的基线与调整配置，共四轮求解，分别确认执行状态、必需输出、审计结果和业务指标。`business_acceptance: review_required` 表示仍需应用侧业务复核。

输入数据、本地日志和生成结果保留在使用环境中，共享前请检查其中内容。接入包遵循适用的 DecisioWorks 产品许可；安装接入包不会签发或延长运行授权。
