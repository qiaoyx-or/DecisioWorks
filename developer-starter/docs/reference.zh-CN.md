# 配置与结果参考

[English](reference.md) | [接入包入口](../README.zh-CN.md)

## 配置格式 1

配置使用 JSON 对象。未知字段、重复键、非有限数值和用字符串填写布尔值等情况会在运行产品前被拒绝。接入包提供明确范围的模型设置，其他已支持能力可通过完整 DecisioCore API 接入。

| 字段 | 必填 / 默认 | 含义 |
|---|---|---|
| `schema_version` | 必填：`1` | 接入包配置格式版本 |
| `scenario` | 必填 | `planning` 或 `scheduling` |
| `label` | 必填字符串 | 人可读的运行名称 |
| `source` | 必填字符串 | SQLite `.db`；相对路径从所选产品根目录计算 |
| `time_unit_label` | 必填 | `dataset_base_time`、`seconds`、`minutes`、`hours`；说明数据单位，不执行数值换算 |
| `solver.threads` | 必填正整数 | 求解线程数，应符合模型和授权范围 |
| `solver.time_limit` | 必填正整数 | 单次求解秒数，不含准备和分析 |
| `objective` | 必填非空对象 | 完整替换目标权重；计划使用 `job_bias`/`waittime`，排程使用 `color`/`capacity` |
| `constraints` | 可选对象 | 覆盖所选配方中已支持的约束开关 |
| `data.filter_by_demand` | 配方默认值 | 布尔值；影响业务数据选择，不改变源表行数统计 |
| `data.property_mappings` | 排程配方默认值 | 按属性名覆盖到 `property_1`、`property_2`、`property_3` 的映射，未指定项保留配方默认值 |
| `scheduling` | 仅排程 | 正整数 `workcenter`、`sequence_length`、`cycle_count`；布尔值 `apply_inventory_cons` |
| `hotspot_threshold` | 计划默认 `0.9` | 计划负荷检查阈值，范围 `(0, 1]`；排程配置不接受此字段 |
| `feedback` | `false` | 从同一计划结果生成反馈信号；随包计划配置启用 |

计划约束可覆盖：`enable_capacity_cons`、`capacity_soft`、`enable_demand_cons`、`demand_cons_mode`（整数 0..3）、`enable_kitting_cons`、`enable_inventory_cons`。排程可覆盖：`enable_capacity_cons`、`enable_demand_cons`、`enable_sequence_changeover_cons`、`enable_circular_changeover_cons`。开关使用 JSON 布尔值，排程库存使用 `scheduling.apply_inventory_cons`。

目标权重对应模型已有材料。`job_bias` 是有符号的累计需求偏差，不是期末短缺。负权重改变优化方向，不表示负的业务数量；权重变化也不必然导致计划变化。

计划配置中，`capacity_soft: true` 使用软产能，仍需检查结果是否超载；设为 `false` 使用硬产能。`demand_cons_mode` 定义总量关系：`0` 可增减、`1` 不增、`2` 不减、`3` 刚好完成；总量完成不等于每期准时。`enable_kitting_cons` 控制工序级齐套约束，`enable_inventory_cons` 控制库存周转上限，均需相应输入数据。

排程配置中，`workcenter` 选择资源，`sequence_length` 表示每轮序列位置数，`cycle_count` 表示循环次数。序列方向切换检查连续加工的相邻位置，循环方向切换检查相邻循环的对应位置。随包示例中的目标名 `capacity` 对应容积属性切换，不是工作中心负荷；具体属性由配方的 `changeover` 与数据映射确定。

接入包沿用场景配方中的预处理。注塑配方会检查批量/出件率及需求/批量关系。接入新数据时，需一起核对这些条件、属性映射、资源、位置数和循环数。未列出的高级配方参数不能作为任意配置键传入。

## 路径与进程时限

- 从接入包目录执行命令，或对 `run.py` 和配置文件使用绝对路径。
- `--product-root`、`--config`、`--output`、`--source` 从调用方当前目录解析。JSON 内相对 `source` 从产品根目录解析，不从配置文件目录解析。
- `--source` 覆盖数据源；最终路径见 `request.json.source` 和 `configuration.json.resolved_source`。`requested.source` 保留配置文件中的来源，便于追溯。`--threads`、`--time-limit` 覆盖求解参数，记录中保留合并后的值。
- 每次使用新的输出目录，不能写入 `DecisioCore` 或 `DataSets`。可使用 `outputs/` 或自己的应用输出目录。
- 启动器使用同一 Python 解释器创建子进程，`--timeout` 限制整个运行，默认 240 秒。超时表示失败且输出不完整，即使已经存在部分文件。
- 输入应为一致的 SQLite 快照。存在 WAL 伴随文件的数据库会被拒绝，应先通过 SQLite 备份取得完整副本，避免直接复制运行中的数据库主文件。

## 输出文件

| 文件 | 内容 / 适用范围 |
|---|---|
| `request.json` | 运行 ID、合并后的接入配置和本地数据源路径 |
| `environment.json` | 依赖要求及版本、公开 API 指纹、运行组件导入结果 |
| `data-report.json` | SQLite 完整性、源表完整行数、`capacity.used` 检查和数据层校验 |
| `configuration.json` | `requested` 接入设置、`resolved_source` 实际数据库路径与 `effective` 合并后的模型配置 |
| `summary.json` | 执行状态、必需输出状态、审计、指标、输入哈希、只读检查和结果文件哈希 `output_sha256` |
| `solution-rows.json` | 按明确字段组织的结果记录 |
| `analysis.json` | 计划或切换分析报告 |
| `production-result.json` | DecisioCore 原生导出，与 `solution-rows.json` 格式不同 |
| `execution.json` | 最近记录阶段、动作历史、生产元数据、错误与生产/扩展审计记录；每阶段返回后更新 |
| `delivery_bias.csv` | 计划累计产出减需求，行为时段、列为制品 |
| `workload.csv`、`idletime.csv` | 时段/资源粒度的计划占用与有符号空闲量 |
| `processing-load.csv` | 纯加工负荷，与设置/等待口径分开 |
| `load-hotspots.json` | 计划负荷扩展结果，包含全部时段/资源单元 |
| `planning-feedback.json` | 启用时生成计划信号，不包含释放或下一轮求解 |
| `runtime.log` | 本地详细运行诊断 |

`effective` 表示配方与接入设置合并后传入的配置。引擎仍可能归一化排程资源、位置数和循环数，应查看 `execution.json` 中的 `production.scheduling_setup_normalization`，再判断实际采用值，不能把请求值直接当作生效值。

接入包摘要使用 `DecisioWorks.starter.v1`，属于应用输出格式，与核心自身的 schema 分开。结果行字段为 `workcenter`、`time_unit`、`process`、`number`、`value_1`、`value_2`、`value_3`。时间单元 ID 不是持续时间，排程恢复行也可能代表空位。数量应通过制品/工序关系解释，不应不加区分地把全部记录求和。

## 状态与验收

`check` 检查环境与导入；`run --validate-only` 加载并检查输入，不执行求解。只有 `kind: production_run` 可以作为生产结果参与比较。

生产运行成功要求全部标准生产动作完成、存在选中方案、恢复记录、分析及预期导出。先读 `execution_status` 和 `required_outputs_status`，再读 `objective_audit_status`、指标和 `business_acceptance`。结合分析明细核对各目标的取值与计算口径；业务验收保持 `review_required`，由应用根据实际标准复核。

退出码：`0` 表示所请求操作完成；`1` 表示子进程/运行失败、超时、输入被改变或运行记录读写失败；`2` 表示调用、配置或比较条件被拒绝。输出目录创建前失败时查看标准错误输出；已经创建运行目录时查看 `summary.json` 和本地日志。命令参数解析错误也返回 `2`。

启动器同时检查子进程退出码、运行 ID、摘要结构和生产结果。异常退出即使留下成功摘要，也会被标记为失败。接入包自身的 JSON 记录先写入临时文件，再替换目标文件；若存储错误导致连失败摘要也无法保存，应以非零退出码和标准错误为准，不使用残留文件判断成功。

## 比较条件

比较要求两轮生产运行成功且输出完整，并具有相同场景、输入哈希、数据筛选/映射设置、单位标签、模型类型、配方哈希和记录的运行环境/API 版本。目标或约束可以不同，其差异记录在 `configuration_changes` 中。

比较前会检查必需元数据、非空指标、明确的布尔状态，以及结果文件是否与 `output_sha256` 一致；恢复记录数也必须与摘要一致。缺文件、文件被修改或旧记录没有结果哈希时，请保留原记录并用当前接入包重新运行，不手工补写“通过”。

摘要的指标与审计状态还会与 `analysis.json` 交叉核对。结果数值必须在可表示的有限范围内，比较差值溢出时会明确拒绝，不输出无穷大。

`application_configuration_changes` 单独列出计划负荷阈值与反馈开关的变化。这些设置影响分析和反馈，不表示生产模型的约束或目标改变。`output_integrity: verified` 表示文件核对通过，不代替业务验收。

报告保留各指标单位与两轮审计状态，`delta = 调整后 - 基线`，不会把所有负变化都自动标成改善。`quantity_period_sum` 累加各期欠产，同一欠产可能跨期重复出现。排程分别列出空位转换和制品间变化，不把加权目标值解释成金额、节省时间或 ROI。

文件哈希用于发现结果缺失和意外修改，不属于数字签名。用于验收时，请一并保存输入快照、配置、日志和输出。
