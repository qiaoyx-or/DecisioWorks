(() => {
  "use strict";

  const exact = new Map(Object.entries({
    "能力演示": "Capability Demo",
    "工程驾驶舱": "Engineering Cockpit",
    "场景实验台": "Scenario Lab",
    "显示风格": "Display",
    "浅色": "Light",
    "深色": "Dark",
    "工业": "Industrial",
    "总览": "Overview",
    "顶层架构": "Architecture",
    "能力总览": "Capabilities",
    "示例专题": "Scenario Demos",
    "场景矩阵": "Scenario Matrix",
    "数据合同": "Data Interfaces",
    "能力编排": "Orchestration",
    "目标系统": "Objective System",
    "边缘控制": "Rule Control",
    "计划联动": "Planning Linkage",
    "授权映射": "License Mapping",
    "运行证据": "Run Evidence",
    "实施路径": "Implementation",
    "设计原则": "Design Principles",
    "能力路线图": "Capability Roadmap",
    "场景与数据": "Scenarios and Data",
    "能力与治理": "Capabilities and Governance",
    "演示闭环": "Demo Loop",
    "数据集池": "Dataset Pool",
    "演示步骤与接入阶段": "Demo Steps and Adoption Stages",
    "阶段演进": "Stage Evolution",
    "运行链路与闭环说明": "Run Chain and Closed-loop Notes",
    "步骤清晰：从载入数据到结果解释": "A clear path from data loading to result interpretation",
    "尚未运行": "Not run yet",
    "先运行基线方案": "Run the baseline first",
    "检测求解服务": "Checking solver service",
    "求解服务已连接": "Solver service connected",
    "求解服务未连接": "Solver service disconnected",
    "教学路径": "Learning Path",
    "真实链路": "Production Path",
    "选择教学场景": "Select a learning scenario",
    "收起或展开教学路径": "Collapse or expand the learning path",
    "展开或收起运行证据": "Expand or collapse run evidence",
    "返回能力驾驶舱": "Back to Capability Cockpit",
    "收起运行证据": "Collapse run evidence",
    "场景目录加载失败": "Failed to load scenario catalog",
    "健康检查": "Health check",
    "运行策略": "Run policy",
    "运行策略加载失败": "Failed to load run policy",
    "基线方案": "Baseline",
    "调整与重解算": "Adjust and Re-solve",
    "联动解释": "Linkage Explanation",
    "数据表": "Data Tables",
    "输入数据": "Input Data",
    "约束配置": "Constraint Configuration",
    "处理流程": "Execution Flow",
    "计划结果": "Planning Results",
    "结果分析": "Result Analysis",
    "运行基线方案": "Run Baseline",
    "运行调整方案": "Run Adjusted Plan",
    "等待运行": "Waiting",
    "运行中": "Running",
    "运行成功": "Completed",
    "运行失败": "Failed",
    "刷新": "Refresh",
    "上一页": "Previous",
    "下一页": "Next",
    "首页": "First",
    "末页": "Last",
    "共": "Total",
    "行": "rows",
    "页": "pages",
    "当前页": "Current page",
    "求解时间": "Solve time",
    "线程数": "Threads",
    "最大解算时间": "Maximum solve time",
    "时间单位": "Time unit",
    "分钟": "minutes",
    "目标材料审计": "Objective Material Audit",
    "审计状态": "Audit status",
    "一致": "Aligned",
    "存在差异": "Differences found",
    "未授权": "Unlicensed",
    "商业基础版": "Commercial Basic",
    "商业专业版": "Commercial Professional",
    "商业企业版": "Commercial Enterprise",
    "求解链路就绪": "Solver chain ready",
    "运行接口不可用或返回异常": "Run API is unavailable or returned an error",
    "当前数据集": "Current dataset",
    "当前状态": "Current status",
    "可运行链路": "Runnable chains",
    "场景": "Scene",
    "业务": "Business",
    "数据": "Data",
    "目标": "Objectives",
    "规则": "Rules",
    "求解": "Solve",
    "反馈": "Feedback",
    "说明": "Description",
    "状态": "Status",
    "名称": "Name",
    "数量": "Count",
    "类型": "Type",
    "来源": "Source",
    "作用": "Purpose",
    "能力点": "Capability",
    "已接入": "Integrated",
    "已验证": "Validated",
    "可运行": "Runnable",
    "不可运行": "Unavailable",
    "已完成": "Completed",
    "进行中": "In progress",
    "计划时间单元": "Planning time unit",
    "订单明细": "Order items",
    "制品": "Product",
    "工艺路线": "Process route",
    "工序": "Process",
    "工作中心": "Work center",
    "产能日历": "Capacity calendar",
    "物料": "Material",
    "齐套信息": "Kitting information",
    "库存": "Inventory",
    "生产班制": "Shift calendar",
    "设备维护": "Maintenance plan",
    "全局视图": "Global View",
    "证据与授权": "Evidence and Licensing",
    "中": "ZH",
    "先看主链路，再看增强层": "Start with the core chain, then explore the supporting layers",
    "数据即业务": "Data represents business",
    "能力可编排": "Composable capabilities",
    "结果可解释": "Explainable results",
    "授权有边界": "Governed licensing",
    "最终客户 / 场景库": "Customer scenarios / scenario library",
    "5 阶段实施主线": "Five-stage implementation path",
    "查看 AI+ 接口与边界": "Explore AI interfaces and operating rules",
    "Build / Operate / Decide 与 Agent 接口": "Build / Operate / Decide and Agent interfaces",
    "展开": "Expand",
    "收起": "Collapse",
    "AI 工具接口": "AI tool interfaces",
    "查看实施路径": "View implementation path",
    "场景确认到验证交付": "From scenario confirmation to validated delivery",
    "场景确认": "Scenario confirmation",
    "数据映射": "Data mapping",
    "能力组装": "Capability assembly",
    "流程编排": "Workflow orchestration",
    "验证交付": "Validated delivery",
    "查看顶层架构详细表": "View architecture details",
    "组合维度、控制点与源码入口": "Composition dimensions, control points, and source entry points",
    "顶层组合维度": "Architecture dimensions",
    "组合关系与控制点": "Composition and control points",
    "冲压计划": "Stamping planning",
    "注塑排程": "Injection-molding scheduling",
    "排程": "Scheduling",
    "家电混流": "Mixed-model appliance assembly",
    "汽车涂装": "Automotive paint-shop scheduling",
    "冲压班制": "Stamping shift planning",
    "注塑多属性": "Multi-attribute injection molding",
    "场景定位": "Scenario context",
    "先理解业务问题": "Understand the business problem first",
    "数据与关系": "Data and relationships",
    "查看真实表和关系": "Inspect real tables and relationships",
    "约束与目标": "Constraints and objectives",
    "理解进入求解的语义": "Understand the semantics entering the solver",
    "基线求解": "Baseline solve",
    "运行原始配置": "Run the original configuration",
    "改变权重并再次运行": "Change weights and run again",
    "对比与联动": "Comparison and linkage",
    "解释变化和反馈": "Explain changes and feedback",
    "业务表": "Business tables",
    "输入记录": "Input records",
    "结构约束": "Structural constraints",
    "目标材料": "Objective materials",
    "先把业务问题说清楚": "Clarify the business problem first",
    "本次实验回答": "Question answered by this lab",
    "实验闭环": "Experiment loop",
    "6 个阶段": "Six stages"
    ,"DataSets/ScenarioLibrary、参考 db、scenario.md、实施说明": "DataSets/ScenarioLibrary, reference databases, scenario documentation, and implementation notes"
    ,"受控优化运行组件、WorkshopEngine、CircularSequenceEngine": "Governed optimization runtime, WorkshopEngine, and CircularSequenceEngine"
    ,"AI 是工具包的使用与解释增强层：辅助形成工程资产、按 discovery 与 recipe 操作工具包、参与场景理解和结果解释。": "AI enhances toolkit use and explanation by helping create engineering assets, operate through discovery and recipes, understand scenarios, and explain results."
    ,"从场景确认、数据映射、能力组装、流程编排到验证交付，强调先把问题跑通，再进入持续演化。": "Move from scenario confirmation and data mapping through capability assembly, workflow orchestration, and validated delivery, then continue evolving the solution."
    ,"AI 辅助需求、架构、代码、测试、数据和文档形成工程资产。": "AI assists requirements, architecture, code, testing, data, and documentation to form reusable engineering assets."
    ,"AI 是工程资产形成助手，不替代 GOCK、标准数据接口或确定性求解能力。": "AI supports engineering work while GOCK, standardized data interfaces, and deterministic optimization remain the execution foundation."
    ,"AI Agent 通过 JSON discovery、recipe 和 validation 使用工具包。": "AI Agents use the toolkit through JSON discovery, recipes, and validation."
    ,"AI 使用标准动作入口，不绕过数据合同、engine adapter、License 或受控运行入口。": "AI uses standard action entry points and follows data interfaces, engine adapters, licensing, and governed runtime controls."
    ,"AI 进入场景理解、数据映射、约束抽取、目标构建和结果解释环节。": "AI participates in scenario understanding, data mapping, constraint extraction, objective construction, and result explanation."
    ,"AI 辅助决策理解与解释，不替代业务确认、确定性求解器和商业秘密能力。": "AI supports decision understanding and explanation while business confirmation, deterministic solvers, and protected capabilities remain governed."
    ,"让 Agent 读取能力目录、标准动作和可用 recipe。": "Let Agents read the capability catalog, standard actions, and available recipes."
    ,"让 Agent 按 recipe 执行标准动作链。": "Let Agents execute standard action chains according to recipes."
    ,"为外部调用方提供标准动作入口。": "Provide standard action entry points for external callers."
    ,"为人和系统提供更高层工具包入口。": "Provide higher-level toolkit entry points for people and systems."
    ,"可解释的决策流程结果": "Explainable decision workflow results"
    ,"明确客户要解决的制造决策问题、实施范围和验收目标。": "Define the manufacturing decision problem, implementation scope, and acceptance objectives."
    ,"客户与实施团队对问题边界、输入数据和预期输出达成一致。": "Align the customer and implementation team on operating rules, input data, and expected outputs."
    ,"把客户原始数据映射为 DecisioWorks 标准化数据合同。": "Map customer source data to DecisioWorks standardized data interfaces."
    ,"标准数据合同可加载、可验证，validate_dataset 返回 status=ok。": "The standardized interface can be loaded and validated, with validate_dataset returning status=ok."
    ,"根据场景选择 DecisioCore 能力并绑定对应 engine adapter。": "Select DecisioCore capabilities for the scenario and bind the corresponding engine adapter."
    ,"数据集明确绑定 engine type、recipe 和 demo script。": "Each dataset explicitly binds an engine type, recipe, and demo script."
    ,"把数据入口、能力调用、结果分析和业务闭环组织为可运行流程。": "Organize data entry, capability calls, result analysis, and the business loop into a runnable workflow."
    ,"能够从数据入口运行到决策结果输出，并解释每个流程节点。": "Run from data input to decision output and explain every workflow stage."
    ,"用可见证据证明数据、能力、流程和结果均可交付。": "Use visible evidence to demonstrate deliverable data, capabilities, workflows, and results."
    ,"客户能看到数据已映射、能力已装配、流程已跑通、风险可见。": "Customers can see mapped data, assembled capabilities, completed workflows, and visible risks."
    ,"场景矩阵 / 实施路径": "Scenario matrix / implementation path"
    ,"数据合同 / 数据映射 / 验证交付": "Data interfaces / data mapping / validated delivery"
    ,"能力编排 / Engine Adapter 能力": "Capability orchestration / Engine Adapter capabilities"
    ,"运行证据 / License 边界": "Run evidence / licensing controls"
    ,"客户场景不能直接进入求解器，必须先映射为标准业务数据。": "Customer scenarios enter the solver only after mapping to standardized business data."
    ,"标准业务对象经能力节点和 adapter 进入 GOCK 沉淀能力。": "Standard business objects flow through capability nodes and adapters into reusable GOCK capabilities."
    ,"模型求解由显式 solver profile 和参数白名单控制。": "Model solving is governed by explicit solver profiles and parameter allowlists."
    ,"结果应回到分析、planning_result、验证报告和审计证据。": "Results return to analysis, planning_result, validation reports, and audit evidence."
    ,"DataSets/APS标准化数据接口数据映射说明.md": "DataSets/APS-standardized-data-interface-mapping.md"
    ,"计划": "Planning"
    ,"MPS · 数据、约束、求解与反馈": "MPS · Data, constraints, solving, and feedback"
    ,"冲压车间主生产计划与联动": "Stamping workshop master production planning and linkage"
  }));

  const phrases = [
    [/个数据集，可按场景切换/g, " datasets available for scenario switching"],
    [/数据来源/g, "Data sources"],
    [/能力主线/g, "Capability chain"],
    [/从业务问题进入可运行、可解释、可复盘的生产决策链/g, "Move from a business problem to a runnable, explainable, and reviewable production-decision chain"],
    [/MPS、计划流与跨层反馈/g, "MPS, planning flow, and cross-layer feedback"],
    [/操作步骤、状态定义与阶段策略/g, "Operating steps, status definitions, and stage policies"],
    [/页面数据来自样例 data\.db；运行结果来自本地 DecisioCore recipe pipeline。/g, "Page data comes from the sample data.db; results are produced by the local DecisioCore orchestration pipeline."],
    [/这里将显示标准动作、运行时间、求解摘要、联动信号和原始证据入口。/g, "Standard actions, runtime, solve summary, linkage signals, and raw evidence links will appear here."],
    [/DecisioWorks 的顶层组合逻辑：场景适配进入标准化数据接口，形成业务表达，GOCK 沉淀模型能力，求解器按灵活适配参数执行。/g, "DecisioWorks follows a clear architecture: scenarios enter standardized data interfaces, become computable business expressions, use GOCK model capabilities, and run through configurable solvers."],
    [/DecisioWorks 面向客户与生态伙伴展示的是可验证的生产决策能力链。Scene、Business、Model、Solver 是主线；AI\+ 与实施路径是帮助理解、操作和落地的增强栏目。/g, "DecisioWorks presents customers and ecosystem partners with a verifiable production-decision capability chain. Scene, Business, Model, and Solver form the core path; AI and implementation guidance support understanding, operation, and adoption."],
    [/真实制造场景、行业环境、业务边界、资源结构、约束和 KPI。/g, "Real manufacturing scenarios, operating environments, business rules, resource structures, constraints, and KPIs."],
    [/标准化数据接口处理后的业务表达，即数据即业务。/g, "Business expressions produced through standardized data interfaces: data represents business."],
    [/GOCK 沉淀的模型形态、变量结构、约束结构和目标材料。/g, "Reusable GOCK model forms, variable structures, constraint structures, and objective materials."],
    [/灵活适配的求解器与参数组合，包括最大时长、线程、solver 类型和输出边界。/g, "Configurable solvers and parameter profiles, including time limits, threads, solver types, and output controls."],
    [/以订单、工作日历、产能与工序级物料齐套为输入，先形成主生产计划，再把偏差转成计划信号和下一轮协同材料。/g, "Use orders, work calendars, capacity, and operation-level material readiness to create a master production plan, then convert deviations into planning signals for the next coordination cycle."],
    [/教学从业务对象与决策边界开始，而不是从求解器参数开始。/g, "Learning starts with business objects and decision rules before solver parameters."],
    [/在需求、产能和物料同时受限时，如何形成可执行计划，并让偏差进入下一轮决策？/g, "How can an executable plan be formed when demand, capacity, and materials are all constrained, while carrying deviations into the next decision cycle?"],
    [/场景定位 · 先理解业务问题/g, "Scenario context · Understand the business problem first"],
    [/数据与关系 · 查看真实表和关系/g, "Data and relationships · Inspect real tables and relationships"],
    [/约束与目标 · 理解进入求解的语义/g, "Constraints and objectives · Understand the semantics entering the solver"],
    [/基线求解 · 运行原始配置/g, "Baseline solve · Run the original configuration"],
    [/调整与重解算 · 改变权重并再次运行/g, "Adjust and re-solve · Change weights and run again"],
    [/对比与联动 · 解释变化和反馈/g, "Comparison and linkage · Explain changes and feedback"]
  ];

  function translate(value) {
    if (!value || !/[\u3400-\u9fff]/.test(value)) return value;
    const trimmed = value.trim();
    if (exact.has(trimmed)) return value.replace(trimmed, exact.get(trimmed));
    let translated = value;
    for (const [pattern, replacement] of phrases) translated = translated.replace(pattern, replacement);
    return translated;
  }

  function translateNode(root) {
    if (!root || root.nodeType !== Node.ELEMENT_NODE) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      if (node.parentElement?.closest("script, style, code, pre")) continue;
      node.nodeValue = translate(node.nodeValue);
    }
    for (const element of [root, ...root.querySelectorAll("[title], [aria-label], [placeholder]")]) {
      for (const attribute of ["title", "aria-label", "placeholder"]) {
        if (element.hasAttribute?.(attribute)) element.setAttribute(attribute, translate(element.getAttribute(attribute)));
      }
    }
  }

  const observer = new MutationObserver((records) => {
    for (const record of records) {
      for (const node of record.addedNodes) {
        if (node.nodeType === Node.TEXT_NODE) node.nodeValue = translate(node.nodeValue);
        else translateNode(node);
      }
    }
  });

  document.addEventListener("DOMContentLoaded", () => {
    translateNode(document.body);
    observer.observe(document.body, {childList: true, subtree: true});
  });
})();
