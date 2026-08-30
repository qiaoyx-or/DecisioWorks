/* Copyright (C) 2024-2026 DecisioWorks (乔宇轩). All rights reserved. */

const state = {
  bundle: null,
  selectedSectionId: null,
  selectedDatasetId: null,
  selectedExampleTopicId: null,
  selectedDocumentPath: null,
  theme: localStorage.getItem("decisioworks-theme") || "light",
  demoConsole: {
    apiAvailable: false,
    selectedDataset: "",
    runtimeRows: null,
    configByDataset: {},
    runtimeConfigSignatureByDataset: {},
    running: false,
    runResult: null,
    error: "",
    lastApiStatus: "未连接本地 API",
    baselineByDataset: {},
  },
  licenseMapping: {
    loading: false,
    loaded: false,
    attempted: false,
    error: "",
    runtimeSection: null,
  },
  licenseRequest: {
    loading: false,
    schemaAttempted: false,
    options: null,
    error: "",
    result: null,
    form: {
      organization_type: "",
      organization_name: "",
      contact: "",
      role: "enterprise",
      level: "professional",
      valid_days: 365,
      valid_until: "",
      product_name: "DecisioWorks",
      product_version: "v1.4.0",
      notes: "",
    },
  },
};


const FALLBACK_EXAMPLE_TOPICS = [
  {
    "id": "shift_maintenance_planning",
    "topic_group": "标准数据接口专题",
    "topic": "生产班制调整与设备维护",
    "scenario_title": "生产班制调整与设备维护示例",
    "business_summary": "通过 time_unit.status 与 capacity.used 表达停机、减班和维护占用；加班形成的额外能力通过扩展时间单元、调整时间粒度或新版产能日历表达。planning engine 仍只消费标准产能、需求和目标配置。",
    "industry_context": "离散制造中班制变更、检修停机、临时降产通常先改变可用产能，而不是新增一类求解模型。",
    "data_semantics": "time_unit.status 表达停产窗口，capacity.used 表达维护、降班、半班等不可用比例。",
    "capability_focus": "advanced_calendar / capacity_hard / capacity_soft",
    "expected_analysis": "capacity_profile、workload、idletime、delivery_bias",
    "dataset": "DataSets/ExampleScenarioLibrary/shift_maintenance_planning_example/data.db",
    "dataset_dir": "DataSets/ExampleScenarioLibrary/shift_maintenance_planning_example",
    "recipe": "DecisioCore/examples/agent_recipes/example_shift_maintenance_planning.yaml",
    "demo": "DecisioCore/examples/important_examples_demo.py",
    "command": "python3 DecisioCore/examples/important_examples_demo.py --recipe example_shift_maintenance_planning",
    "domain": "master_production_plan",
    "scenario_type": "important_example",
    "status": "canonical_reference",
    "engine_type": "workshop",
    "data_db_exists": true,
    "manifest_exists": true,
    "mapping_report_exists": true,
    "recipe_exists": true,
    "demo_exists": true,
    "table_summary": "time_unit=6; product=2; workcenter=2; capacity=12; kitting_information=6; property_1=3; property_2=2; property_3=4",
    "mapping_notes": "time_unit.status: period 4 is closed by maintenance; capacity.used: shift reduction and maintenance downtime are represented as unavailable capacity ratio",
    "asset_ready": true,
    "asset_status": "工程资产就绪",
    "asset_status_detail": "required assets ready"
  },
  {
    "id": "shared_resource_planning",
    "topic_group": "规则约束专题",
    "topic": "共享资源计划层设置",
    "scenario_title": "共享资源计划层设置示例",
    "business_summary": "共享资源在 DecisioWorks 中定位于 planning 层治理：先由计划层显式处理共享瓶颈，再把释放后的任务交给局部排程。",
    "industry_context": "热处理炉、检具、模具、公共工装等共享瓶颈资源适合在计划层统一约束，避免局部排程吞掉跨工作中心矛盾。",
    "data_semantics": "shared_resource 表描述共享资源与目标工作中心绑定，capacity 表描述共享资源自身时段容量。",
    "capability_focus": "shared_resource_hard / shared_resource_load / shared_resource_idletime",
    "expected_analysis": "shared_resource.summary、by_resource、hotspot_cells、utilization",
    "dataset": "DataSets/ExampleScenarioLibrary/shared_resource_planning_example/data.db",
    "dataset_dir": "DataSets/ExampleScenarioLibrary/shared_resource_planning_example",
    "recipe": "DecisioCore/examples/agent_recipes/example_shared_resource_planning.yaml",
    "demo": "DecisioCore/examples/important_examples_demo.py",
    "command": "python3 DecisioCore/examples/important_examples_demo.py --recipe example_shared_resource_planning",
    "domain": "master_production_plan",
    "scenario_type": "important_example",
    "status": "canonical_reference",
    "engine_type": "workshop",
    "data_db_exists": true,
    "manifest_exists": true,
    "mapping_report_exists": true,
    "recipe_exists": true,
    "demo_exists": true,
    "table_summary": "time_unit=5; product=2; workcenter=3; shared_resource=2; capacity=15; kitting_information=5; property_1=3; property_2=2",
    "mapping_notes": "shared_resource.binding: the special workcenter representing the shared furnace; shared_resource.to: target workcenters whose load consumes shared furnace capacity",
    "asset_ready": true,
    "asset_status": "工程资产就绪",
    "asset_status_detail": "required assets ready"
  },
  {
    "id": "finetune_planning",
    "topic_group": "受控重计划专题",
    "topic": "FineTune 微调模式",
    "scenario_title": "FineTune 微调模式示例",
    "business_summary": "通过 planning_result 反推 job_bias initial_values，并通过 recipe 的 finetune.radius 控制调整窗口，体现滚动计划、局部微调和稳定性优先。",
    "industry_context": "滚动计划场景中企业通常不希望每次完全重排，而是围绕既有计划做受控调整，兼顾稳定性与变化响应。",
    "data_semantics": "planning_result 表表达既有计划，recipe 的 finetune.initial_values_from 与 radius 表达调整中心和允许偏移。",
    "capability_focus": "job_bias_finetune / demand_hard / controlled_replanning",
    "expected_analysis": "finetune.initial_shape、has_initial_values、delivery_bias、planning report",
    "dataset": "DataSets/ExampleScenarioLibrary/finetune_planning_example/data.db",
    "dataset_dir": "DataSets/ExampleScenarioLibrary/finetune_planning_example",
    "recipe": "DecisioCore/examples/agent_recipes/example_finetune_planning.yaml",
    "demo": "DecisioCore/examples/important_examples_demo.py",
    "command": "python3 DecisioCore/examples/important_examples_demo.py --recipe example_finetune_planning",
    "domain": "master_production_plan",
    "scenario_type": "important_example",
    "status": "canonical_reference",
    "engine_type": "workshop",
    "data_db_exists": true,
    "manifest_exists": true,
    "mapping_report_exists": true,
    "recipe_exists": true,
    "demo_exists": true,
    "table_summary": "time_unit=5; product=2; workcenter=2; capacity=10; kitting_information=5; planning_result=6; property_1=3; property_2=2",
    "mapping_notes": "planning_result: existing plan used to derive job_bias initial_values for finetune; constraints.finetune.radius: limits job_bias adjustment around current plan bias",
    "asset_ready": true,
    "asset_status": "工程资产就绪",
    "asset_status_detail": "required assets ready"
  },
  {
    "id": "data_layer_contract_validation",
    "topic_group": "标准数据接口专题",
    "topic": "标准数据接口与语义校验",
    "scenario_title": "标准化数据接口接入",
    "business_summary": "验证 data.db 是否可被标准数据接口读取、校验并转换为业务数据对象。",
    "industry_context": "生态伙伴首先需要判断客户数据能否进入标准业务对象，而不是直接进入求解器。",
    "data_semantics": "SQLite 标准数据合同经 data_acquisition 加载为 BusinessDataWrapper，并生成 data_contract/validation 摘要。",
    "capability_focus": "data_acquisition / BusinessDataWrapper / validation",
    "expected_analysis": "data_contract、business_data 类型、auditor records",
    "dataset": "DataSets/InjectionMoldingWorkshop/data.db",
    "dataset_dir": "",
    "recipe": "",
    "demo": "DecisioCore/examples/data_layer_demo.py",
    "command": "python3 DecisioCore/examples/data_layer_demo.py",
    "domain": "",
    "scenario_type": "",
    "status": "",
    "engine_type": "",
    "data_db_exists": true,
    "manifest_exists": false,
    "mapping_report_exists": false,
    "recipe_exists": false,
    "demo_exists": true,
    "table_summary": "data.db files=1",
    "mapping_notes": "",
    "asset_ready": true,
    "asset_status": "工程资产就绪",
    "asset_status_detail": "required assets ready"
  },
  {
    "id": "production_scheduling_changeover",
    "topic_group": "局部排程专题",
    "topic": "作业排程切换与循环切换",
    "scenario_title": "局部作业排程切换示例",
    "business_summary": "验证局部排程中的属性切换、循环切换和结果分析能否形成可解释链路。",
    "industry_context": "注塑、喷涂、包装等局部排程常同时关注序列内切换和产能循环间状态变化。",
    "data_semantics": "property_mappings 将颜色、容量类型等业务属性映射到标准属性列，recipe 通过属性名启用切换目标。",
    "capability_focus": "sequence_changeover / circular_changeover / property_mappings",
    "expected_analysis": "production_analysis.changeovers、direction_audit、sequence/circular changes",
    "dataset": "DataSets/InjectionMoldingWorkshop/data.db",
    "dataset_dir": "",
    "recipe": "DecisioCore/examples/agent_recipes/production_scheduling.yaml",
    "demo": "DecisioCore/examples/production_scheduling_demo.py",
    "command": "python3 DecisioCore/examples/production_scheduling_demo.py",
    "domain": "",
    "scenario_type": "",
    "status": "",
    "engine_type": "",
    "data_db_exists": true,
    "manifest_exists": false,
    "mapping_report_exists": false,
    "recipe_exists": true,
    "demo_exists": true,
    "table_summary": "data.db files=1",
    "mapping_notes": "",
    "asset_ready": true,
    "asset_status": "工程资产就绪",
    "asset_status_detail": "required assets ready"
  },
  {
    "id": "planning_system_second_cycle",
    "topic_group": "计划联动专题",
    "topic": "MPS 释放到排程反馈的二轮闭环",
    "scenario_title": "计划联动二轮闭环",
    "business_summary": "验证 MPS -> release -> scheduling -> feedback -> next release policy 的应用层闭合。",
    "industry_context": "主生产计划是计划变化的汇聚点，作业排程反馈应回到下一轮释放策略，而不是吞进局部排程黑箱。",
    "data_semantics": "PlanReleasePackage、SchedulingInputView、PlanBias、PlanSignal 均为运行态接口数据，不写回标准 data.db。",
    "capability_focus": "planning_system / release_policy / schedule_feedback",
    "expected_analysis": "cycle_1_release、cycle_2_release_policy、cycle_2_mps_rerun、delta",
    "dataset": "DataSets/ScenarioLibrary/planning_linkage_base/injection_molding_linkage_base/master_production_plan/baseline/data.db; DataSets/ScenarioLibrary/planning_linkage_base/automotive_parts_linkage_base/master_production_plan/baseline/data.db",
    "dataset_dir": "",
    "recipe": "DecisioCore/examples/agent_recipes/planning_system_injection_molding_linkage.yaml; DecisioCore/examples/agent_recipes/planning_system_automotive_linkage.yaml",
    "demo": "DecisioCore/examples/planning_system_second_cycle_release_demo.py",
    "command": "python3 DecisioCore/examples/planning_system_second_cycle_release_demo.py",
    "domain": "",
    "scenario_type": "",
    "status": "",
    "engine_type": "",
    "data_db_exists": true,
    "manifest_exists": false,
    "mapping_report_exists": false,
    "recipe_exists": true,
    "demo_exists": true,
    "table_summary": "data.db files=2",
    "mapping_notes": "",
    "asset_ready": true,
    "asset_status": "工程资产就绪",
    "asset_status_detail": "required assets ready"
  },
  {
    "id": "objective_sensitivity_analysis",
    "topic_group": "目标系统专题",
    "topic": "目标项颗粒度与敏感性分析",
    "scenario_title": "目标项有效性验证",
    "business_summary": "验证目标项权重变化后结果趋势是否与业务预期一致，重点排查语义到索引的错位风险。",
    "industry_context": "客户的成本、风险、偏好最终要落到可验证的目标材料上，不能只停留在概念层。",
    "data_semantics": "DecisioCore 先发现 GOCK 暴露的 objective materials，再由 objective_system 做可选治理和桥接。",
    "capability_focus": "objective_system / objective_material_status / governance",
    "expected_analysis": "effectiveness_counts、material creation、weight routing、bridge consistency",
    "dataset": "DataSets/StampingWorkshop/data.db; DataSets/InjectionMoldingWorkshop/data.db",
    "dataset_dir": "",
    "recipe": "DecisioCore/examples/agent_recipes/production_planning.yaml; DecisioCore/examples/agent_recipes/production_scheduling.yaml",
    "demo": "DecisioCore/examples/objective_sensitivity_analysis_demo.py",
    "command": "python3 DecisioCore/examples/objective_sensitivity_analysis_demo.py --scope all --max-profiles 8 --time-limit 30",
    "domain": "",
    "scenario_type": "",
    "status": "",
    "engine_type": "",
    "data_db_exists": true,
    "manifest_exists": false,
    "mapping_report_exists": false,
    "recipe_exists": true,
    "demo_exists": true,
    "table_summary": "data.db files=2",
    "mapping_notes": "",
    "asset_ready": true,
    "asset_status": "工程资产就绪",
    "asset_status_detail": "required assets ready"
  },
  {
    "id": "industry_case_workshop_matrix",
    "topic_group": "行业场景专题",
    "topic": "多行业主生产计划批量接入",
    "scenario_title": "行业场景矩阵验证",
    "business_summary": "批量验证多行业数据集的标准数据接口、能力绑定和求解分析是否保持一致。",
    "industry_context": "能力链可迁移到服装、电子、家电、冲压、车辆、新能源等行业场景，并保持一致的数据接入、能力组织和结果分析口径。",
    "data_semantics": "行业场景统一通过 data.db -> data_layer -> workshop capability -> standard actions -> evaluation 进入链路。",
    "capability_focus": "industry_case_library / workshop / production_analysis",
    "expected_analysis": "fulfilment_rate、utilization、objective_audit_status、table rows",
    "dataset": "DataSets/ScenarioLibrary/industry_case_library/apparel_textile/master_production_plan/baseline/data.db; DataSets/ScenarioLibrary/industry_case_library/home_appliance/master_production_plan/baseline/data.db; DataSets/ScenarioLibrary/industry_case_library/battery_cell_manufacturing/master_production_plan/baseline/data.db",
    "dataset_dir": "",
    "recipe": "",
    "demo": "DecisioCore/examples/industry_case_workshop_matrix_demo.py",
    "command": "python3 DecisioCore/examples/industry_case_workshop_matrix_demo.py --limit 6",
    "domain": "",
    "scenario_type": "",
    "status": "",
    "engine_type": "",
    "data_db_exists": true,
    "manifest_exists": false,
    "mapping_report_exists": false,
    "recipe_exists": false,
    "demo_exists": true,
    "table_summary": "data.db files=3",
    "mapping_notes": "",
    "asset_ready": true,
    "asset_status": "工程资产就绪",
    "asset_status_detail": "required assets ready"
  },
  {
    "id": "business_scenario_solver_trials",
    "topic_group": "业务语义专题",
    "topic": "业务场景样例到求解链路试运行",
    "scenario_title": "业务语义样例试运行",
    "business_summary": "验证复杂业务描述能否先被标准数据接口和标准动作链承接，并明确哪些内容仍属边界外。",
    "industry_context": "公开资料和业务构造数据常先验证“能否表达、能否进入链路”，再判断是否需要专用模型桥接。",
    "data_semantics": "已组装业务场景通过 solver_trial recipe 进入 workshop 或 projection 型标准动作链，边界信息保留在 capability_boundary。",
    "capability_focus": "business_scenario / data_contract / projection_trial",
    "expected_analysis": "capability_boundary、data_contract tables、analysis keys",
    "dataset": "DataSets/BusinessScenarioDataLibrary/assembled/aerospace_surface_treatment_sample/data.db; DataSets/BusinessScenarioDataLibrary/constructed/automotive_paint_shop_campaign_l3/data.db",
    "dataset_dir": "",
    "recipe": "",
    "demo": "DecisioCore/examples/business_scenario_solver_trial_demo.py",
    "command": "python3 DecisioCore/examples/business_scenario_solver_trial_demo.py --limit 6",
    "domain": "",
    "scenario_type": "",
    "status": "",
    "engine_type": "",
    "data_db_exists": true,
    "manifest_exists": false,
    "mapping_report_exists": false,
    "recipe_exists": false,
    "demo_exists": true,
    "table_summary": "data.db files=2",
    "mapping_notes": "",
    "asset_ready": true,
    "asset_status": "工程资产就绪",
    "asset_status_detail": "required assets ready"
  }
];

function sectionById(id) {
  return (state.bundle?.site_sections || []).find((section) => section.id === id) || {};
}

function tableRowsByTitle(section, title) {
  return ((section || {}).tables || []).find((table) => table.title === title)?.rows || [];
}

function topicKey(topic, index = 0) {
  return String(topic.topic || topic.dataset || topic.recipe || index);
}

function exampleTopicsForSection(section) {
  const direct = section.example_topics || [];
  if (direct.length) return direct;
  const tableRows = tableRowsByTitle(section, "重要示例清单");
  if (tableRows.length) return tableRows;
  return FALLBACK_EXAMPLE_TOPICS;
}

function dataContractIndexRows() {
  const section = sectionById("data_contracts");
  return tableRowsByTitle(section, "数据合同全量索引");
}

function synthesizeDatasetFromIndexRow(row) {
  const contractPath = row.path || row.data_contract || "";
  const dataDbPath = row.data_db_path || (contractPath ? `${String(contractPath).replace(/\/$/, "")}/data.db` : "");
  const validationStatus = row.validation || "unknown";
  const solverAccess = row.solver_access || row.status || "unknown";
  return {
    id: row.id || row.dataset || contractPath || "data_contract",
    synthesized_from_index: true,
    dataset: {
      name: row.id || row.dataset || contractPath || "data_contract",
      domain: row.domain || row.group || "数据合同",
      scenario_type: row.scenario_type || row.business_type || "业务场景",
      description: `${row.group || "数据合同"} / ${row.business_type || row.scenario_type || "业务类型"} / ${row.engine_type || "engine"}`,
    },
    group: row.group || "data_contract",
    group_label: row.group || "数据合同",
    business_type: row.business_type || row.scenario_type || "",
    contract_path: contractPath,
    data_db_path: dataDbPath,
    solver_access: solverAccess,
    recipe_binding: {},
    execution_contract: {
      canonical_format: "sqlite / research data route",
      sqlite: dataDbPath,
      loader: "DecisioCore.data_layer / research encrypted data route",
      wrapper: "BusinessDataWrapper",
      engine_type: row.engine_type || "",
      demo_recipe: row.recipe || "",
      demo_script: row.demo || "",
    },
    validation: {
      status: validationStatus,
      overall_status: validationStatus === "ok" ? "ok" : validationStatus,
      errors: [],
      warnings: [],
      engine_readiness: {},
      tables: [],
    },
    deliverables: [],
    mapping_report: {},
    ai_profile: {},
    stage_status: {
      scenario_confirmation: row.scenario_type || row.business_type ? "ok" : "unknown",
      data_mapping: contractPath ? "ok" : "unknown",
      capability_assembly: row.engine_type ? "ok" : "unknown",
      process_orchestration: ["demo_ready", "solver_ready"].includes(solverAccess) ? "ok" : "unknown",
      validation_delivery: validationStatus || "unknown",
    },
    progress: {
      completion_percent: ["demo_ready", "solver_ready"].includes(solverAccess) ? 100 : 70,
      overall_status: validationStatus === "ok" ? "ok" : validationStatus,
      error_count: 0,
      warning_count: 0,
    },
  };
}

function displayDatasets(bundle = state.bundle) {
  const base = bundle?.datasets || [];
  const rows = dataContractIndexRows();
  if (!rows.length || rows.length <= base.length) return base;
  const byId = new Map(base.map((item) => [item.id, item]));
  return rows.map((row) => byId.get(row.id) || synthesizeDatasetFromIndexRow(row));
}

const statusLabel = {
  ok: "通过",
  warning: "有提醒",
  error: "错误",
  unknown: "未知",
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function badge(text, status = "") {
  return `<span class="badge ${escapeHtml(status)}">${escapeHtml(text)}</span>`;
}

function shouldTruncateCell(column, value) {
  const text = String(value ?? "");
  const name = String(column ?? "").toLowerCase();
  if (text.length <= 28) return false;
  return [
    "path", "source", "target", "recipe", "demo", "command",
    "sqlite", "database", "file", "data_contract", "data_source",
  ].some((token) => name.includes(token)) || text.includes("/") || text.includes("\\");
}

function renderTruncatedText(value, className = "") {
  const text = String(value ?? "");
  return `<span class="cell-truncate ${escapeHtml(className)}" title="${escapeHtml(text)}">${escapeHtml(text)}</span>`;
}

function renderTableCell(column, value) {
  const compact = shouldTruncateCell(column, value);
  const className = compact ? "long-cell" : "";
  const body = compact ? renderTruncatedText(value) : escapeHtml(value);
  const title = compact ? ` title="${escapeHtml(value)}"` : "";
  return `<td class="${className}"${title}>${body}</td>`;
}

function sectionIdFromHash() {
  const raw = window.location.hash.replace(/^#/, "");
  if (!raw) return "";
  const params = new URLSearchParams(raw.includes("=") ? raw : `section=${raw}`);
  return params.get("section") || "";
}

function updateSectionHash(sectionId) {
  if (!sectionId) return;
  const next = `#section=${encodeURIComponent(sectionId)}`;
  if (window.location.hash !== next) {
    window.location.hash = next;
  }
}

function availableSectionId(bundle, requested) {
  const sections = bundle.site_sections || [];
  if (sections.some((item) => item.id === requested)) return requested;
  return sections[0]?.id || "overview";
}

function navigationGroups(bundle) {
  const sections = bundle.site_sections || [];
  const sectionIds = new Set(sections.map((item) => item.id));
  const configured = bundle.navigation_groups || [];
  return configured
    .map((group) => ({
      ...group,
      sections: (group.section_ids || [])
        .filter((id) => sectionIds.has(id))
        .map((id) => sections.find((section) => section.id === id)),
    }))
    .filter((group) => group.sections.length);
}

function renderSummary(bundle) {
  const target = document.querySelector("#summaryGrid");
  target.innerHTML = "";
  target.hidden = true;
}

function applyTheme(theme) {
  const nextTheme = ["light", "dark", "factory"].includes(theme) ? theme : "light";
  state.theme = nextTheme;
  document.documentElement.dataset.theme = nextTheme;
  localStorage.setItem("decisioworks-theme", nextTheme);
  document.querySelectorAll(".theme-button").forEach((button) => {
    button.classList.toggle("active", button.dataset.theme === nextTheme);
  });
}

function bindThemeSwitcher() {
  document.querySelectorAll(".theme-button").forEach((button) => {
    button.addEventListener("click", () => applyTheme(button.dataset.theme));
  });
  applyTheme(state.theme);
}

function isCommercialSection(section = selectedSection()) {
  return section?.kind === "demo_console";
}

function cockpitHomeSectionId() {
  const section = (state.bundle?.site_sections || []).find((item) => item.id !== "demo_console");
  return section?.id || "top_level_architecture";
}

function updateModeSwitcher() {
  const commercial = isCommercialSection();
  document.body.classList.toggle("commercial-mode", commercial);
  document.querySelector("#commercialModeButton")?.classList.toggle("active", commercial);
  document.querySelector("#cockpitModeButton")?.classList.toggle("active", !commercial);
}

function bindModeSwitcher() {
  document.querySelector("#commercialModeButton")?.addEventListener("click", () => {
    state.selectedSectionId = "demo_console";
    updateSectionHash(state.selectedSectionId);
    renderSiteNav(state.bundle);
    renderActiveSection();
  });
  document.querySelector("#cockpitModeButton")?.addEventListener("click", () => {
    if (isCommercialSection()) {
      state.selectedSectionId = cockpitHomeSectionId();
    }
    updateSectionHash(state.selectedSectionId);
    renderSiteNav(state.bundle);
    renderActiveSection();
  });
}

function renderSiteNav(bundle) {
  const configuredGroups = navigationGroups(bundle)
    .map((group) => ({
      ...group,
      sections: group.sections.filter((section) => section.id !== "demo_console"),
    }))
    .filter((group) => group.sections.length);
  const groups = [
    { id: "overview", label: "全局视图", sources: ["overview"] },
    { id: "scenario_data", label: "场景与数据", sources: ["demo", "scenario_data"] },
    { id: "capability_governance", label: "能力与治理", sources: ["capability_governance"] },
    { id: "evidence", label: "证据与授权", sources: ["commercial_evidence", "docs"] },
  ].map((definition) => ({
    ...definition,
    sections: configuredGroups
      .filter((group) => definition.sources.includes(group.id))
      .flatMap((group) => group.sections),
  })).filter((group) => group.sections.length);
  const activeGroup = groups.find((group) => group.sections.some((section) => section.id === state.selectedSectionId)) || groups[0];

  document.querySelector("#primaryNav").innerHTML = groups.map((group) => `
    <button class="primary-nav-button ${group.id === activeGroup?.id ? "active" : ""}" data-nav-group="${escapeHtml(group.id)}" type="button">${escapeHtml(group.label)}</button>
  `).join("");
  document.querySelector("#siteNav").innerHTML = activeGroup ? `
    <section class="nav-group">
      <span>${escapeHtml(activeGroup.label)}</span>
      <div>${activeGroup.sections.map((section) => {
        const active = section.id === state.selectedSectionId ? "active" : "";
        return `<button class="nav-button ${active}" data-section-id="${escapeHtml(section.id)}" title="${escapeHtml(section.title || section.label || section.id)}">${escapeHtml(section.label || section.title || section.id)}</button>`;
      }).join("")}</div>
    </section>` : "";

  document.querySelectorAll("[data-nav-group]").forEach((button) => {
    button.addEventListener("click", () => {
      const group = groups.find((item) => item.id === button.dataset.navGroup);
      if (!group?.sections?.length) return;
      state.selectedSectionId = group.sections[0].id;
      updateSectionHash(state.selectedSectionId);
      renderSiteNav(state.bundle);
      renderActiveSection();
    });
  });

  document.querySelectorAll(".nav-button").forEach((button) => {
    button.addEventListener("click", () => {
      state.selectedSectionId = button.dataset.sectionId;
      updateSectionHash(state.selectedSectionId);
      renderSiteNav(state.bundle);
      renderActiveSection();
    });
  });
}

function selectedSection() {
  return (state.bundle.site_sections || []).find((item) => item.id === state.selectedSectionId) || state.bundle.site_sections?.[0];
}

function renderSectionHeader(section) {
  return `
    <div class="section-heading">
      <div>
        <p class="eyebrow">${escapeHtml(section.kind || section.id)}</p>
        <h2>${escapeHtml(section.title || section.label || section.id)}</h2>
      </div>
      <p>${escapeHtml(section.description || "")}</p>
    </div>
  `;
}

function renderCardGrid(cards = []) {
  if (!cards.length) return "";
  return `
    <div class="card-grid">
      ${cards.map(renderInfoCard).join("")}
    </div>
  `;
}

function renderInfoCard(card) {
  return `
    <article class="info-card ${escapeHtml(card.status || "")}">
      <p class="eyebrow">${escapeHtml(card.title || "")}</p>
      <strong>${escapeHtml(card.value ?? "")}</strong>
      <p>${escapeHtml(card.description || "")}</p>
      <div class="badges">${(card.badges || []).map((item) => badge(item, card.status || "")).join("")}</div>
    </article>
  `;
}

function renderGenericTable(table) {
  const columns = table.columns || [];
  const rows = table.rows || [];
  if (!columns.length || !rows.length) return "";
  return `
    <article class="detail-card full table-card">
      <h3>${escapeHtml(table.title || "Table")}</h3>
      ${table.description ? `<p class="muted">${escapeHtml(table.description)}</p>` : ""}
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr>${columns.map((column) => `<th>${escapeHtml(column)}</th>`).join("")}</tr></thead>
          <tbody>
            ${rows.map((row) => `
              <tr>${columns.map((column) => renderTableCell(column, row[column])).join("")}</tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    </article>
  `;
}

function renderCommandList(commands = []) {
  if (!commands.length) return "";
  return `
    <article class="detail-card full">
      <h3>Commands</h3>
      <ul class="command-list">
        ${commands.map((command) => `<li><code title="${escapeHtml(command)}">${renderTruncatedText(command, "command-path")}</code></li>`).join("")}
      </ul>
    </article>
  `;
}

function renderSourceFiles(paths = []) {
  if (!paths.length) return "";
  return `
    <article class="detail-card full">
      <h3>Source Files</h3>
      <ul class="source-list">
        ${paths.map((path) => `<li title="${escapeHtml(path)}">${renderTruncatedText(path, "source-path")}</li>`).join("")}
      </ul>
    </article>
  `;
}

function renderCollapsiblePanel(summary, body = "", options = {}) {
  if (!String(body || "").trim()) return "";
  const className = options.className ? ` ${escapeHtml(options.className)}` : "";
  const open = options.open ? " open" : "";
  const caption = options.caption ? `<small>${escapeHtml(options.caption)}</small>` : "";
  return `
    <details class="collapsible-panel${className}"${open}>
      <summary>
        <span class="collapsible-summary-text">
          <span class="collapsible-title">${escapeHtml(summary)}</span>
          ${caption}
        </span>
        <span class="collapsible-state" aria-hidden="true">
          <span class="collapsible-icon"></span>
          <span class="collapsible-state-label state-closed">展开</span>
          <span class="collapsible-state-label state-open">收起</span>
        </span>
      </summary>
      <div class="collapsible-body">${body}</div>
    </details>
  `;
}

function renderFileInventory(files = []) {
  if (!files.length) return "";
  return renderGenericTable({
    title: "File Inventory",
    columns: ["name", "type", "size", "path"],
    rows: files,
  });
}

function renderStagesFromItems(stages = []) {
  return `
    <div class="stages">
      ${stages.map((stage, index) => `
        <article class="stage-card" data-index="${index + 1}">
          <p class="eyebrow">${escapeHtml(stage.english_name || stage.id)}</p>
          <h3>${escapeHtml(stage.name)}</h3>
          <p>${escapeHtml(stage.goal)}</p>
          <strong>关键任务</strong>
          <ul>${(stage.tasks || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
        </article>
      `).join("")}
    </div>
  `;
}

function renderInlineMarkdown(text = "") {
  return escapeHtml(text)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noreferrer">$1</a>');
}

function parseMarkdownTableRow(line) {
  let value = line.trim();
  if (!value.includes("|")) return [];
  if (value.startsWith("|")) value = value.slice(1);
  if (value.endsWith("|")) value = value.slice(0, -1);
  return value.split("|").map((cell) => cell.trim());
}

function isMarkdownTableSeparator(line) {
  const cells = parseMarkdownTableRow(line);
  return cells.length > 1 && cells.every((cell) => /^:?-{3,}:?$/.test(cell));
}

function renderMarkdownTable(rows = []) {
  const usableRows = rows.filter((row) => !isMarkdownTableSeparator(row));
  if (!usableRows.length) return "";
  const parsedRows = usableRows.map(parseMarkdownTableRow);
  const columnCount = Math.max(...parsedRows.map((row) => row.length));
  const normalizedRows = parsedRows.map((row) => Array.from({ length: columnCount }, (_, index) => row[index] || ""));
  const [header, ...bodyRows] = normalizedRows;
  const head = `<thead><tr>${header.map((cell) => `<th>${renderInlineMarkdown(cell)}</th>`).join("")}</tr></thead>`;
  const body = bodyRows.length
    ? `<tbody>${bodyRows.map((row) => `<tr>${row.map((cell) => `<td>${renderInlineMarkdown(cell)}</td>`).join("")}</tr>`).join("")}</tbody>`
    : "";
  return `<div class="markdown-table-wrapper"><table>${head}${body}</table></div>`;
}

function renderMarkdown(markdown = "") {
  const lines = String(markdown || "").replaceAll("\r\n", "\n").split("\n");
  const html = [];
  let inCode = false;
  let codeLines = [];
  let listItems = [];
  let tableLines = [];

  function flushList() {
    if (!listItems.length) return;
    html.push(`<ul>${listItems.map((item) => `<li>${renderInlineMarkdown(item)}</li>`).join("")}</ul>`);
    listItems = [];
  }

  function flushTable() {
    if (!tableLines.length) return;
    html.push(renderMarkdownTable(tableLines));
    tableLines = [];
  }

  function flushCode() {
    if (!inCode) return;
    html.push(`<pre><code>${escapeHtml(codeLines.join("\n"))}</code></pre>`);
    codeLines = [];
    inCode = false;
  }

  for (const line of lines) {
    const trimmed = line.trim();
    if (trimmed.startsWith("```")) {
      if (inCode) {
        flushCode();
      } else {
        flushList();
        flushTable();
        inCode = true;
        codeLines = [];
      }
      continue;
    }

    if (inCode) {
      codeLines.push(line);
      continue;
    }

    const tableCells = parseMarkdownTableRow(trimmed);
    if (tableCells.length > 1 && trimmed.includes("|")) {
      flushList();
      tableLines.push(trimmed);
      continue;
    }

    if (!trimmed) {
      flushList();
      flushTable();
      continue;
    }

    const heading = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (heading) {
      flushList();
      flushTable();
      const level = Math.min(heading[1].length + 1, 5);
      html.push(`<h${level}>${renderInlineMarkdown(heading[2])}</h${level}>`);
      continue;
    }

    const bullet = trimmed.match(/^[-*]\s+(.+)$/);
    if (bullet) {
      flushTable();
      listItems.push(bullet[1]);
      continue;
    }

    flushList();
    flushTable();
    html.push(`<p>${renderInlineMarkdown(trimmed)}</p>`);
  }
  flushList();
  flushTable();
  flushCode();
  return html.join("");
}

function renderStatusPillsFromRows(rows = [], key = "status") {
  const counts = rows.reduce((acc, item) => {
    const value = String(item[key] ?? "unknown");
    acc[value] = (acc[value] || 0) + 1;
    return acc;
  }, {});
  return Object.entries(counts)
    .map(([name, count]) => badge(`${name}: ${count}`, name.includes("待") || name.includes("pending") || name.includes("索引") ? "warning" : "ok"))
    .join("");
}


function renderGenericSection(section) {
  return `
    <section class="panel section-shell">
      ${renderSectionHeader(section)}
      ${section.safety_note ? `<p class="safety-note">${escapeHtml(section.safety_note)}</p>` : ""}
      ${renderCardGrid(section.cards || [])}
      ${renderCommandList(section.commands || [])}
      ${(section.tables || []).map(renderGenericTable).join("")}
      ${renderFileInventory(section.files || [])}
      ${renderSourceFiles(section.source_files || [])}
    </section>
  `;
}

function sectionTablesByTitle(section) {
  return Object.fromEntries((section.tables || []).map((item) => [item.title, item]));
}

function renderTopLevelArchitectureSection(section) {
  const tableByTitle = sectionTablesByTitle(section);
  const dimensions = tableByTitle["顶层组合维度"]?.rows || [];
  const relations = tableByTitle["组合关系与控制点"];
  const aiRows = tableByTitle["AI+ 三层含义"]?.rows || [];
  const aiInterface = tableByTitle["AI 工具接口"];
  const implementationRows = tableByTitle["实施路径"]?.rows || [];
  const detailBody = `
    ${renderGenericTable(tableByTitle["顶层组合维度"] || {})}
    ${renderGenericTable(relations || {})}
    ${renderSourceFiles(section.source_files || [])}
  `;
  const aiBody = `
    <div class="top-ai-grid">
      ${aiRows.map((row) => `
        <article class="top-ai-card">
          <span>${escapeHtml(row.layer)}</span>
          <strong>${escapeHtml(row.meaning)}</strong>
          <p>${escapeHtml(row.boundary)}</p>
        </article>
      `).join("")}
    </div>
    ${renderGenericTable(aiInterface || {})}
  `;
  const implementationBody = `
    <div class="top-stage-grid">
      ${implementationRows.map((row, index) => `
        <article class="top-stage-card" data-index="${index + 1}">
          <p class="eyebrow">${escapeHtml(row.id)}</p>
          <h3>${escapeHtml(row.name)}</h3>
          <p>${escapeHtml(row.goal)}</p>
          <small>${escapeHtml(row.completion_standard)}</small>
        </article>
      `).join("")}
    </div>
  `;
  return `
    <section class="panel section-shell top-architecture-section">
      ${renderSectionHeader(section)}
      <section class="top-architecture-lead">
        <div>
          <p class="eyebrow">Architecture Spine</p>
          <h3>先看主链路，再看增强层</h3>
          <p>DecisioWorks 面向客户与生态伙伴展示的是可验证的生产决策能力链。Scene、Business、Model、Solver 是主线；AI+ 与实施路径是帮助理解、操作和落地的增强栏目。</p>
        </div>
        <div class="top-architecture-badges">
          ${badge("数据即业务", "ok")}
          ${badge("能力可编排", "ok")}
          ${badge("结果可解释", "ok")}
          ${badge("授权有边界", "warning")}
        </div>
      </section>
      <div class="top-dimension-chain">
        ${dimensions.map((row, index) => `
          <article class="top-dimension-card" data-index="${index + 1}">
            <span>${escapeHtml(row.dimension)}</span>
            <strong>${escapeHtml(row.owner)}</strong>
            <p>${escapeHtml(row.meaning)}</p>
            <small>${escapeHtml(row.engineering)}</small>
          </article>
        `).join("")}
      </div>
      <div class="top-support-grid">
        <article class="top-support-card">
          <p class="eyebrow">AI+</p>
          <h3>Build / Operate / Decide</h3>
          <p>AI 是工具包的使用与解释增强层：辅助形成工程资产、按 discovery 与 recipe 操作工具包、参与场景理解和结果解释。</p>
        </article>
        <article class="top-support-card">
          <p class="eyebrow">Implementation</p>
          <h3>5 阶段实施主线</h3>
          <p>从场景确认、数据映射、能力组装、流程编排到验证交付，强调先把问题跑通，再进入持续演化。</p>
        </article>
      </div>
      ${renderCollapsiblePanel("查看 AI+ 接口与边界", aiBody, { caption: "Build / Operate / Decide 与 Agent 接口" })}
      ${renderCollapsiblePanel("查看实施路径", implementationBody, { caption: "场景确认到验证交付" })}
      ${renderCollapsiblePanel("查看顶层架构详细表", detailBody, { caption: "组合维度、控制点与源码入口" })}
    </section>
  `;
}

function renderExampleTopicCard(topic) {
  const ready = Boolean(topic.asset_ready);
  return `
    <article class="example-topic-card">
      <header>
        <p class="eyebrow">${escapeHtml(topic.topic_group || topic.scenario_type || "example")}</p>
        <h3>${escapeHtml(topic.topic)}</h3>
        <span>${badge(topic.asset_status || (ready ? "工程资产就绪" : "资产待补齐"), ready ? "ok" : "warning")}</span>
      </header>
      <p class="topic-summary">${escapeHtml(topic.business_summary || topic.scenario_title || "")}</p>
      <div class="topic-tags">
        ${badge(topic.engine_type || "engine", "")}
        ${badge(topic.capability_focus || "capability", "ok")}
      </div>
      <dl class="kv compact">
        <dt>行业语境</dt><dd>${escapeHtml(topic.industry_context || "")}</dd>
        <dt>数据语义</dt><dd>${escapeHtml(topic.data_semantics || "")}</dd>
        <dt>预期分析</dt><dd>${escapeHtml(topic.expected_analysis || "")}</dd>
        <dt>数据合同</dt><dd>${renderTruncatedText(topic.dataset || "", "kv-path")}</dd>
        <dt>Recipe</dt><dd>${renderTruncatedText(topic.recipe || "", "kv-path")}</dd>
        <dt>运行命令</dt><dd>${renderTruncatedText(topic.command || "", "kv-path")}</dd>
      </dl>
    </article>
  `;
}

function selectedExampleTopic(topics) {
  if (!topics.length) return null;
  const existing = topics.find((topic, index) => topicKey(topic, index) === state.selectedExampleTopicId);
  if (existing) return existing;
  state.selectedExampleTopicId = topicKey(topics[0], 0);
  return topics[0];
}

function renderExampleTopicSelector(topics) {
  if (!topics.length) return "";
  return `
    <div class="example-topic-selector">
      ${topics.map((topic, index) => {
        const key = topicKey(topic, index);
        const active = key === state.selectedExampleTopicId ? "active" : "";
        const title = [topic.business_summary, topic.data_semantics, topic.expected_analysis].filter(Boolean).join("\n");
        return `<button class="tab ${active}" data-topic-id="${escapeHtml(key)}" title="${escapeHtml(title || topic.topic || key)}">${escapeHtml(topic.topic || key)}</button>`;
      }).join("")}
    </div>
  `;
}

function renderExampleTopicDetail(topic) {
  if (!topic) return "";
  return `
    <article class="detail-card full example-topic-detail">
      <p class="eyebrow">${escapeHtml(topic.topic_group || "example topic")}</p>
      <h3>${escapeHtml(topic.topic || "示例专题")}</h3>
      <p class="muted">${escapeHtml(topic.business_summary || topic.scenario_title || "")}</p>
      <div class="topic-tags">
        ${badge(topic.asset_status || "工程资产", topic.asset_ready ? "ok" : "warning")}
        ${badge(topic.engine_type || "engine", "")}
        ${badge(topic.capability_focus || "capability", "ok")}
      </div>
      <dl class="kv">
        <dt>行业语境</dt><dd>${escapeHtml(topic.industry_context || "")}</dd>
        <dt>数据语义</dt><dd>${escapeHtml(topic.data_semantics || "")}</dd>
        <dt>预期分析</dt><dd>${escapeHtml(topic.expected_analysis || "")}</dd>
        <dt>数据合同</dt><dd>${renderTruncatedText(topic.dataset || "", "kv-path")}</dd>
        <dt>Recipe</dt><dd>${renderTruncatedText(topic.recipe || "", "kv-path")}</dd>
        <dt>Demo</dt><dd>${renderTruncatedText(topic.demo || "", "kv-path")}</dd>
        <dt>运行命令</dt><dd>${renderTruncatedText(topic.command || "", "kv-path")}</dd>
      </dl>
    </article>
  `;
}

function renderExampleTopicsSection(section) {
  const topics = exampleTopicsForSection(section);
  const selected = selectedExampleTopic(topics);
  const fallbackTable = topics.length
    ? renderGenericTable({
      title: "重要示例清单",
      columns: ["topic_group", "topic", "business_summary", "industry_context", "data_semantics", "capability_focus", "expected_analysis"],
      rows: topics,
      description: "汇总重要示例的场景、数据语义、能力焦点和运行入口。",
    })
    : "";
  const existingTables = (section.tables || []).map(renderGenericTable).join("");
  return `
    <section class="panel section-shell example-topics-section">
      ${renderSectionHeader(section)}
      ${renderCardGrid(section.cards || [])}
      ${renderExampleTopicSelector(topics)}
      ${renderExampleTopicDetail(selected)}
      ${renderCollapsiblePanel(
        "查看全部示例卡片",
        `<div class="example-topic-grid">${topics.map(renderExampleTopicCard).join("")}</div>`,
        { caption: "10 个示例专题的场景、数据语义、能力焦点和运行入口" },
      )}
      ${renderCollapsiblePanel(
        "查看示例工程资产与语义明细",
        `${existingTables || fallbackTable}${renderSourceFiles(section.source_files || [])}`,
        { caption: "资产状态、关键数据语义、语义分层和运行链路" },
      )}
    </section>
  `;
}

function bindExampleTopics(section) {
  const topics = exampleTopicsForSection(section);
  document.querySelectorAll(".example-topic-selector .tab").forEach((button) => {
    button.addEventListener("click", () => {
      state.selectedExampleTopicId = button.dataset.topicId;
      renderActiveSection();
    });
  });
}

function effectiveLicenseSection(section) {
  return state.licenseMapping.runtimeSection || section;
}

function renderPlanningSystemSection(section) {
  const tableByTitle = Object.fromEntries((section.tables || []).map((item) => [item.title, item]));
  const steps = section.closed_loop_steps || [];
  const policyRows = section.release_policy_rules || tableByTitle["第二轮 release policy 规则"]?.rows || [];
  const detailTables = `
    ${renderGenericTable(tableByTitle["计划联动四条流"] || {})}
    ${renderGenericTable(tableByTitle["PlanBias 业务语义"] || {})}
    ${renderGenericTable(tableByTitle["工程 Demo"] || {})}
    ${renderSourceFiles(section.source_files || [])}
  `;
  return `
    <main class="planning-system-shell">
      ${renderSectionHeader(section)}
      ${renderCardGrid(section.cards || [])}
      <section class="planning-loop-panel">
        <div class="commercial-chain-title">
          <p class="eyebrow">Planning Loop</p>
          <h3>从 MPS 到下一轮释放策略</h3>
        </div>
        <div class="planning-loop-track">
          ${steps.map((step) => `
            <article class="planning-loop-step">
              <span>${escapeHtml(step.step)}</span>
              <strong>${escapeHtml(step.name)}</strong>
              <p>${escapeHtml(step.business)}</p>
              <small>${escapeHtml(step.artifact)}</small>
            </article>
          `).join("")}
        </div>
      </section>
      <section class="planning-policy-grid">
        ${policyRows.map((row) => `
          <article class="planning-policy-card">
            <p class="eyebrow">${escapeHtml(row.policy)}</p>
            <h3>${escapeHtml(row.trigger)}</h3>
            <p>${escapeHtml(row.effect)}</p>
          </article>
        `).join("")}
      </section>
      ${renderCollapsiblePanel("查看计划联动流与工程证据", detailTables, { caption: "四条流、PlanBias 语义、工程 demo 和源码入口" })}
    </main>
  `;
}

function renderLicenseRuntimeNote() {
  if (state.licenseMapping.loaded) {
    return `<p class="safety-note">授权摘要已从本地 API 动态刷新；静态 bundle 仅作为回退。</p>`;
  }
  if (state.licenseMapping.loading) {
    return `<p class="safety-note">正在尝试从本地 API 刷新授权摘要...</p>`;
  }
  if (state.licenseMapping.error) {
    return `<p class="safety-note">未连接本地 API，当前展示静态 bundle 中的授权摘要。</p>`;
  }
  return `<p class="safety-note">当前展示静态 bundle 中的授权摘要；启动本地 API 后会自动刷新。</p>`;
}

async function refreshLicenseMapping(force = false) {
  if (state.licenseMapping.loading) return;
  if (!force && (state.licenseMapping.loaded || state.licenseMapping.attempted)) return;
  state.licenseMapping.loading = true;
  state.licenseMapping.error = "";
  state.licenseMapping.attempted = true;
  try {
    const response = await fetch("/api/license", { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const payload = await response.json();
    if (payload.status !== "ok" || !payload.license_mapping) {
      throw new Error(payload.error || "license endpoint returned no mapping");
    }
    state.licenseMapping.runtimeSection = payload.license_mapping;
    state.licenseMapping.loaded = true;
  } catch (error) {
    state.licenseMapping.error = error.message || String(error);
    state.licenseMapping.loaded = false;
    state.licenseMapping.runtimeSection = null;
  } finally {
    state.licenseMapping.loading = false;
    if (selectedSection()?.kind === "license_mapping") {
      renderActiveSection();
    }
  }
}

function renderLicenseRequestResult() {
  const request = state.licenseRequest.result?.license_request;
  if (state.licenseRequest.loading) {
    return `<p class="license-request-status">正在采集本机硬件信息并生成申请文件...</p>`;
  }
  if (state.licenseRequest.error) {
    return `<p class="license-request-status error">${escapeHtml(state.licenseRequest.error)}</p>`;
  }
  if (!request) {
    return `<p class="license-request-status">尚未生成申请文件。生成后请先审阅 JSON，再提交给授权发行方。</p>`;
  }
  const warnings = request.hardware?.warnings || [];
  return `
    <section class="license-request-summary">
      <dl class="kv compact">
        <dt>申请编号</dt><dd>${escapeHtml(request.request_id)}</dd>
        <dt>硬件指纹</dt><dd>${renderTruncatedText(request.hardware?.binding?.hardware_fingerprint || "-")}</dd>
        <dt>申请等级</dt><dd>${escapeHtml(request.authorization?.level || "-")}</dd>
        <dt>申请有效期</dt><dd>${escapeHtml(request.authorization?.valid_until || "-")}</dd>
      </dl>
      ${warnings.length ? `<p class="license-request-warning">${escapeHtml(warnings.join(" "))}</p>` : ""}
      <button class="primary-action" id="licenseRequestDownload" type="button">下载 license_request.json</button>
    </section>
  `;
}

function renderLicenseRequestPanel() {
  const form = state.licenseRequest.form;
  const roles = state.licenseRequest.options?.roles || ["enterprise", "personal", "education", "research", "trial"];
  const levels = state.licenseRequest.options?.levels || ["basic", "professional", "enterprise", "platform"];
  return `
    <article class="license-request-panel">
      <div class="license-request-intro">
        <div>
          <p class="eyebrow">License Request</p>
          <h3>生成授权申请文件</h3>
        </div>
        <p>本地采集硬件指纹并生成发行端可签发的申请文件。原始稳定硬件标识会先做 SHA-256 哈希；本地 API 不保存申请文件，也不包含签名私钥。</p>
      </div>
      <form class="license-request-form" id="licenseRequestForm">
        <label><span>组织名称（可选）</span><input name="organization_name" maxlength="200" value="${escapeHtml(form.organization_name)}"></label>
        <label><span>组织类型（可选）</span><input name="organization_type" maxlength="80" placeholder="company / personal / education" value="${escapeHtml(form.organization_type)}"></label>
        <label><span>联系方式（可选）</span><input name="contact" maxlength="200" value="${escapeHtml(form.contact)}"></label>
        <label><span>授权角色</span><select name="role">${roles.map((item) => `<option value="${item}" ${form.role === item ? "selected" : ""}>${item}</option>`).join("")}</select></label>
        <label><span>申请等级</span><select name="level">${levels.map((item) => `<option value="${item}" ${form.level === item ? "selected" : ""}>${item}</option>`).join("")}</select></label>
        <label><span>申请天数</span><input name="valid_days" type="number" min="1" max="3650" value="${escapeHtml(form.valid_days)}"></label>
        <label><span>指定到期日期（可选）</span><input name="valid_until" type="date" value="${escapeHtml(form.valid_until)}"></label>
        <label><span>受保护产品</span><input name="product_name" maxlength="120" value="${escapeHtml(form.product_name)}"></label>
        <label><span>产品版本</span><input name="product_version" maxlength="80" value="${escapeHtml(form.product_version)}"></label>
        <label class="license-request-notes"><span>申请备注（可选）</span><textarea name="notes" maxlength="1000" rows="3">${escapeHtml(form.notes)}</textarea></label>
        <div class="license-request-actions">
          <button class="primary-action" id="licenseRequestCollect" type="submit" ${state.licenseRequest.loading ? "disabled" : ""}>采集并生成</button>
          <span>采集仅由本机同源页面触发，下载前不会写入磁盘。</span>
        </div>
      </form>
      ${renderLicenseRequestResult()}
    </article>
  `;
}

function collectLicenseRequestForm() {
  const form = document.querySelector("#licenseRequestForm");
  if (!form) return state.licenseRequest.form;
  const values = Object.fromEntries(new FormData(form).entries());
  values.valid_days = Number(values.valid_days || 365);
  state.licenseRequest.form = values;
  return values;
}

function downloadJsonFile(payload, filename) {
  const blob = new Blob([`${JSON.stringify(payload, null, 2)}\n`], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

async function generateLicenseRequest() {
  state.licenseRequest.loading = true;
  state.licenseRequest.error = "";
  state.licenseRequest.result = null;
  const values = collectLicenseRequestForm();
  renderActiveSection();
  try {
    const response = await fetch("/api/license-request/collect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(values),
    });
    const data = await readJsonResponse(response, "授权申请文件生成接口");
    if (!response.ok || data.status !== "ok" || !data.license_request) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    state.licenseRequest.result = data;
  } catch (error) {
    state.licenseRequest.error = error.message || String(error);
  } finally {
    state.licenseRequest.loading = false;
    renderActiveSection();
  }
}

async function refreshLicenseRequestSchema() {
  if (state.licenseRequest.schemaAttempted) return;
  state.licenseRequest.schemaAttempted = true;
  try {
    const response = await fetch("/api/license-request/schema", { cache: "no-store" });
    const data = await readJsonResponse(response, "授权申请配置接口");
    if (response.ok && data.status === "ok" && data.options) {
      state.licenseRequest.options = data.options;
      if (selectedSection()?.kind === "license_mapping") renderActiveSection();
    }
  } catch (_error) {
    state.licenseRequest.options = null;
  }
}

function bindLicenseRequestPanel() {
  document.querySelectorAll("#licenseRequestForm input, #licenseRequestForm select, #licenseRequestForm textarea")
    .forEach((input) => input.addEventListener("input", collectLicenseRequestForm));
  document.querySelector("#licenseRequestForm")?.addEventListener("submit", (event) => {
    event.preventDefault();
    generateLicenseRequest();
  });
  document.querySelector("#licenseRequestDownload")?.addEventListener("click", () => {
    const result = state.licenseRequest.result;
    if (result?.license_request) {
      downloadJsonFile(result.license_request, result.download_name || "license_request.json");
    }
  });
}

function renderLicenseMapping(section) {
  const activeSection = effectiveLicenseSection(section);
  const tables = activeSection.tables || [];
  const visibleTitles = new Set(["当前授权摘要", "授权等级与运行边界"]);
  const visibleTables = tables.filter((table) => visibleTitles.has(table.title));
  const detailTables = tables.filter((table) => !visibleTitles.has(table.title) && table.title !== "授权技术支持信息");
  const supportTable = tables.find((table) => table.title === "授权技术支持信息");
  return `
    <section class="panel section-shell">
      ${renderSectionHeader(activeSection)}
      ${renderLicenseRuntimeNote()}
      ${activeSection.safety_note ? `<p class="safety-note">${escapeHtml(activeSection.safety_note)}</p>` : ""}
      ${renderLicenseRequestPanel()}
      ${renderCardGrid(activeSection.cards || [])}
      ${visibleTables.map(renderGenericTable).join("")}
      ${renderCollapsiblePanel(
        "查看授权能力矩阵与运行时 Gate",
        detailTables.map(renderGenericTable).join(""),
        { caption: "功能点授权矩阵、运行时 gate 和内部管控说明" },
      )}
      ${renderCollapsiblePanel(
        "查看授权技术支持信息",
        supportTable ? renderGenericTable(supportTable) : "",
        { caption: "硬件指纹摘要与非敏感诊断字段" },
      )}
      ${renderSourceFiles(activeSection.source_files || [])}
    </section>
  `;
}

function renderImplementation(section) {
  return `
    <section class="panel section-shell">
      ${renderSectionHeader(section)}
      ${renderStagesFromItems(section.stages || state.bundle.implementation_stages || [])}
      ${renderSourceFiles(section.source_files || [])}
    </section>
  `;
}

function renderDatasetsSection(section) {
  const indexTables = (section.tables || []).map(renderGenericTable).join("");
  return `
    <section class="panel section-shell dataset-panel">
      ${renderSectionHeader(section)}
      <article class="detail-card full dataset-control-card">
        <div>
          <p class="eyebrow">Contract Browser</p>
          <h3>数据合同浏览器</h3>
          <p class="muted">按实际接入状态选择数据合同，查看标准数据、recipe 绑定、engine readiness 和验证交付。</p>
        </div>
        <div class="dataset-picker-wrap" id="datasetPicker"></div>
      </article>
      ${renderCardGrid(section.cards || [])}
      <div id="datasetDetail"></div>
      ${renderCollapsiblePanel("查看数据集索引与接入状态表", indexTables, { caption: "场景资产矩阵、能力绑定和数据合同索引" })}
      ${renderSourceFiles(section.source_files || [])}
    </section>
  `;
}

function renderActiveSection() {
  const section = selectedSection();
  if (!section) return;
  updateModeSwitcher();
  const specialized = {
    top_level_architecture: renderTopLevelArchitectureSection,
    implementation: renderImplementation,
    datasets: renderDatasetsSection,
    demo_console: renderDemoConsoleSection,
    license_mapping: renderLicenseMapping,
    planning_system: renderPlanningSystemSection,
    example_topics: renderExampleTopicsSection,
  };
  const renderer = specialized[section.kind] || renderGenericSection;
  document.querySelector("#sectionContent").innerHTML = renderer(section);
  if (section.kind === "datasets") {
    renderDatasetPicker(state.bundle);
    renderDatasetDetail(selectedDataset());
  }
  if (section.kind === "demo_console") {
    bindDemoConsole(section);
  }
  if (section.kind === "license_mapping") {
    refreshLicenseMapping(false);
    refreshLicenseRequestSchema();
    bindLicenseRequestPanel();
  }
  if (section.kind === "example_topics") {
    bindExampleTopics(section);
  }
  if (section.kind === "documents") {
    document.querySelectorAll(".doc-button").forEach((button) => {
      button.addEventListener("click", () => {
        state.selectedDocumentPath = button.dataset.docPath;
        renderActiveSection();
      });
    });
  }
}

function datasetDisplayLabel(dataset) {
  const meta = dataset.dataset || {};
  const group = dataset.group_label || "数据合同";
  const business = dataset.business_type || meta.scenario_type || "business";
  return `${dataset.id} · ${group} · ${business}`;
}

function priorityDatasets(datasets = displayDatasets()) {
  return datasets
    .filter((item) => (
      item.group === "reference_sample"
      || item.solver_access === "solver_ready"
      || item.group === "planning_linkage"
      || item.group === "行业案例数据"
    ))
    .slice(0, 18);
}

function renderDatasetPicker(bundle) {
  const target = document.querySelector("#datasetPicker");
  if (!target) return;
  const datasets = displayDatasets(bundle);
  const selected = selectedDataset();
  const quickItems = priorityDatasets(datasets);
  target.innerHTML = `
    <label class="dataset-select-label">
      <span>选择数据合同</span>
      <select class="dataset-select" id="datasetSelect">
        ${datasets.map((item) => `
          <option value="${escapeHtml(item.id)}" ${item.id === selected?.id ? "selected" : ""}>${escapeHtml(datasetDisplayLabel(item))}</option>
        `).join("")}
      </select>
    </label>
    <div class="dataset-quick-tabs">
      ${quickItems.map((item) => {
        const active = item.id === selected?.id ? "active" : "";
        return `<button class="tab ${active}" data-dataset-id="${escapeHtml(item.id)}" title="${escapeHtml(datasetDisplayLabel(item))}">${escapeHtml(item.id)}</button>`;
      }).join("")}
    </div>
  `;

  document.querySelector("#datasetSelect")?.addEventListener("change", (event) => {
    state.selectedDatasetId = event.target.value;
    renderDatasetPicker(state.bundle);
    renderDatasetDetail(selectedDataset());
  });
  document.querySelectorAll(".dataset-quick-tabs .tab").forEach((button) => {
    button.addEventListener("click", () => {
      state.selectedDatasetId = button.dataset.datasetId;
      renderDatasetPicker(state.bundle);
      renderDatasetDetail(selectedDataset());
    });
  });
}

function selectedDataset() {
  const datasets = displayDatasets(state.bundle);
  return datasets.find((item) => item.id === state.selectedDatasetId) || datasets?.[0];
}

function renderStageBadges(dataset) {
  const stages = state.bundle.implementation_stages || [];
  const stageStatus = dataset.stage_status || {};
  return stages
    .map((stage) => {
      const status = stageStatus[stage.id] || "unknown";
      return badge(`${stage.name}: ${statusLabel[status] || status}`, status);
    })
    .join("");
}

function renderDatasetHeader(dataset) {
  const meta = dataset.dataset || {};
  const validation = dataset.validation || {};
  const progress = dataset.progress || {};
  const completion = progress.completion_percent ?? 0;
  return `
    <div class="dataset-header">
      <div>
        <p class="eyebrow">${escapeHtml(dataset.group_label || meta.domain || "data contract")}</p>
        <h2>${escapeHtml(meta.name || dataset.id)}</h2>
        <p>${escapeHtml(meta.description || "")}</p>
        <div class="badges">
          ${badge(meta.scenario_type || dataset.business_type || "scenario", "")}
          ${badge(`接入: ${dataset.solver_access || "unknown"}`, dataset.solver_access === "solver_ready" ? "ok" : "")}
          ${badge(`验证: ${validation.status || "unknown"}`, validation.overall_status || "unknown")}
          ${renderStageBadges(dataset)}
        </div>
      </div>
      <div class="progress-wrap">
        <div class="progress-label">实施完成度</div>
        <div class="progress-value">${escapeHtml(completion)}%</div>
        <div class="progress-bar"><span style="width:${Number(completion)}%"></span></div>
      </div>
    </div>
  `;
}


function renderDatasetBusinessSummary(dataset) {
  const meta = dataset.dataset || {};
  const contract = dataset.execution_contract || {};
  return `
    <article class="detail-card">
      <h3>场景与业务语义</h3>
      <dl class="kv">
        <dt>场景类型</dt><dd>${escapeHtml(meta.scenario_type || dataset.business_type || "")}</dd>
        <dt>业务类型</dt><dd>${escapeHtml(dataset.business_type || meta.scenario_type || "")}</dd>
        <dt>行业/分组</dt><dd>${escapeHtml(meta.domain || dataset.group_label || dataset.group || "")}</dd>
        <dt>Engine</dt><dd>${escapeHtml(contract.engine_type || "")}</dd>
        <dt>接入状态</dt><dd>${escapeHtml(dataset.solver_access || "")}</dd>
        <dt>说明</dt><dd>${escapeHtml(meta.description || "")}</dd>
      </dl>
    </article>
  `;
}

function renderContract(dataset) {
  const contract = dataset.execution_contract || {};
  const recipe = dataset.recipe_binding || {};
  return `
    <article class="detail-card">
      <h3>能力组装与流程编排</h3>
      <dl class="kv">
        <dt>contract path</dt><dd>${renderTruncatedText(dataset.contract_path || "", "kv-path")}</dd>
        <dt>data.db</dt><dd>${renderTruncatedText(dataset.data_db_path || contract.sqlite || "", "kv-path")}</dd>
        <dt>solver access</dt><dd>${escapeHtml(dataset.solver_access || "")}</dd>
        <dt>canonical format</dt><dd>${escapeHtml(contract.canonical_format)}</dd>
        <dt>loader</dt><dd>${escapeHtml(contract.loader)}</dd>
        <dt>wrapper</dt><dd>${escapeHtml(contract.wrapper)}</dd>
        <dt>engine type</dt><dd>${escapeHtml(contract.engine_type)}</dd>
        <dt>demo recipe</dt><dd>${renderTruncatedText(contract.demo_recipe || recipe.recipe_path || "", "kv-path")}</dd>
        <dt>demo script</dt><dd>${renderTruncatedText(contract.demo_script || recipe.demo_script || "", "kv-path")}</dd>
      </dl>
    </article>
  `;
}

function renderDeliverables(dataset) {
  return renderGenericTable({
    title: "阶段交付物",
    columns: ["name", "stage", "exists", "path", "description"],
    rows: (dataset.deliverables || []).map((item) => ({...item, exists: item.exists ? "存在" : "缺失"})),
  });
}

function renderMapping(dataset) {
  const mappings = dataset.mapping_report || {};
  const rows = Object.entries(mappings).map(([name, item]) => ({ name, source: item.source, target: item.target, notes: item.notes }));
  return renderGenericTable({ title: "数据映射明细", columns: ["name", "source", "target", "notes"], rows });
}

function renderAiProfile(dataset) {
  const profile = dataset.ai_profile || {};
  if (!Object.keys(profile).length) return "";
  return `
    <article class="detail-card full">
      <h3>AI Profile</h3>
      <dl class="kv">
        <dt>primary task</dt><dd>${escapeHtml(profile.primary_task || "")}</dd>
        <dt>default recipe</dt><dd>${escapeHtml(profile.default_recipe || "")}</dd>
        <dt>default command</dt><dd>${escapeHtml(profile.default_command || "")}</dd>
      </dl>
      <h4>Compatible capabilities</h4>
      <div class="badges">${(profile.compatible_capabilities || []).map((item) => badge(item, "")).join("")}</div>
      <div class="ai-profile-grid">
        <section><strong>Standard actions</strong><ul>${(profile.standard_actions || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul></section>
        <section><strong>Expected outputs</strong><ul>${(profile.expected_outputs || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul></section>
        <section><strong>Safety notes</strong><ul>${(profile.safety_notes || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul></section>
      </div>
    </article>
  `;
}

function renderValidation(dataset) {
  const validation = dataset.validation || {};
  const messages = [
    ...(validation.errors || []).map((text) => ({ text, kind: "error" })),
    ...(validation.warnings || []).map((text) => ({ text, kind: "warning" })),
  ];
  return `
    <article class="detail-card full">
      <h3>验证交付</h3>
      <div class="badges">
        ${badge(`status: ${validation.status || "unknown"}`, validation.overall_status || "unknown")}
        ${badge(`errors: ${(validation.errors || []).length}`, (validation.errors || []).length ? "error" : "ok")}
        ${badge(`warnings: ${(validation.warnings || []).length}`, (validation.warnings || []).length ? "warning" : "ok")}
      </div>
      <ul class="message-list">
        ${messages.length ? messages.map((item) => `<li class="${item.kind}">${escapeHtml(item.text)}</li>`).join("") : "<li>没有错误或提醒。</li>"}
      </ul>
      ${renderGenericTable({ title: "标准表", columns: ["name", "exists", "rows", "column_count"], rows: validation.tables || [] })}
    </article>
  `;
}

function renderReadiness(dataset) {
  const readiness = dataset.validation?.engine_readiness || {};
  return `
    <article class="detail-card">
      <h3>Engine Readiness</h3>
      <div class="badges">${Object.entries(readiness).map(([name, ready]) => badge(`${name}: ${ready}`, ready ? "ok" : "warning")).join("")}</div>
      <p class="muted">该状态来自 manifest/validation，用于说明当前数据集适配的决策能力。</p>
    </article>
  `;
}

function renderDatasetDetail(dataset) {
  const target = document.querySelector("#datasetDetail");
  if (!target) return;
  if (!dataset) {
    target.innerHTML = `<p>没有可展示的数据集。</p>`;
    return;
  }
  const detailBody = `
    ${renderDeliverables(dataset)}
    ${renderMapping(dataset)}
    ${renderAiProfile(dataset)}
    ${renderValidation(dataset)}
  `;
  target.innerHTML = `
    ${renderDatasetHeader(dataset)}
    <div class="detail-grid">
      ${renderDatasetBusinessSummary(dataset)}
      ${renderContract(dataset)}
      ${renderReadiness(dataset)}
    </div>
    ${renderCollapsiblePanel("查看数据映射、验证与交付明细", detailBody, { caption: "阶段交付物、字段映射、AI profile 和 validation 表" })}
  `;
}

async function boot() {
  try {
    const response = await fetch(`${window.DW_ASSET_BASE || ""}data/dataset_bundle.json`, { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    state.bundle = await response.json();
    state.selectedSectionId = availableSectionId(state.bundle, sectionIdFromHash());
    state.selectedDatasetId = displayDatasets(state.bundle)?.[0]?.id;
    bindThemeSwitcher();
    bindModeSwitcher();
    renderSummary(state.bundle);
    renderSiteNav(state.bundle);
    renderActiveSection();
  } catch (error) {
    document.body.innerHTML = `
      <main class="panel" style="margin: 3rem;">
        <h1>无法加载项目信息驾驶舱数据</h1>
        <p>请先运行 <code>python3 web_cockpit/tools/build_bundle.py</code>，并通过 HTTP 服务访问本页面。</p>
        <pre>${escapeHtml(error.message)}</pre>
      </main>
    `;
  }
}

window.addEventListener("hashchange", () => {
  if (!state.bundle) return;
  const nextSectionId = availableSectionId(state.bundle, sectionIdFromHash());
  if (nextSectionId === state.selectedSectionId) return;
  state.selectedSectionId = nextSectionId;
  renderSiteNav(state.bundle);
  renderActiveSection();
});


/* INTERACTIVE_DEMO_CONSOLE */
function demoConsoleTable(section, title) {
  return (section.tables || []).find((table) => table.title === title) || { rows: [] };
}

function demoConsoleRows(section) {
  const rows = state.demoConsole.runtimeRows
    || demoConsoleTable(section, "可加载数据集与运行链路").rows
    || [];
  return rows;
}

function isDemoConsoleRunnable(row) {
  if (typeof row?.runnable === "boolean") return row.runnable;
  const recipe = String(row?.recipe || "");
  const demo = String(row?.demo || "");
  return ["demo_ready", "solver_ready"].includes(row?.status)
    && (recipe.endsWith(".yaml") || (row?.engine_type === "planning_system_chain" && demo.endsWith(".py")));
}

function defaultConsoleConfig(row) {
  if (row?.default_config && typeof row.default_config === "object") {
    return JSON.parse(JSON.stringify(row.default_config));
  }
  const engine = row?.engine_type || "";
  const config = {
    run_timeout_seconds: engine === "planning_system_chain" ? 180 : 120,
    max_workers: 2,
    solver_time_limit: 60,
    solver_threads: 2,
    iterations: engine === "circular_sequence" ? 0 : 1,
    objective: {},
  };
  if (engine === "circular_sequence") {
    config.sequence_length = 40;
    config.cycle_count = 3;
  }
  return config;
}

function hydrateRuntimeConsoleRows(rows) {
  let configurationChanged = false;
  state.demoConsole.runtimeRows = rows;
  rows.forEach((row) => {
    const dataset = String(row?.dataset || "");
    if (!dataset) return;
    const signature = JSON.stringify({
      default_config: row?.default_config || null,
      control_policy: row?.control_policy || null,
    });
    if (state.demoConsole.runtimeConfigSignatureByDataset[dataset] === signature) return;
    state.demoConsole.configByDataset[dataset] = defaultConsoleConfig(row);
    state.demoConsole.runtimeConfigSignatureByDataset[dataset] = signature;
    configurationChanged = true;
  });
  return configurationChanged;
}

function selectedConsoleRow(section) {
  const rows = demoConsoleRows(section);
  const runnable = rows.filter(isDemoConsoleRunnable);
  const selected = rows.find((row) => row.dataset === state.demoConsole.selectedDataset)
    || runnable.find((row) => row.status === "demo_ready")
    || runnable[0]
    || rows[0];
  if (selected) {
    state.demoConsole.selectedDataset = selected.dataset;
    state.demoConsole.configByDataset[selected.dataset] ||= defaultConsoleConfig(selected);
  }
  return selected;
}

function consoleConfig(row) {
  if (!row) return {};
  state.demoConsole.configByDataset[row.dataset] ||= defaultConsoleConfig(row);
  return state.demoConsole.configByDataset[row.dataset];
}

function consoleControlPolicy(row) {
  return row?.control_policy || {
    profile: { key: "unlicensed", label: "未授权", licensed: false },
    controls: {
      run_timeout_seconds: { label: "运行超时", supported: true, min: 10, max: 1860, unit: "秒" },
      max_workers: { label: "执行并发数", supported: false, fixed: 2, reason: "由运行环境固定管理" },
      solver_time_limit: { label: "求解时限", supported: true, min: 5, max: 1800, unit: "秒" },
      solver_threads: { label: "求解线程", supported: true, min: 1, max: 8 },
      iterations: { label: "迭代次数", supported: true, min: 0, max: 20 },
      sequence_length: { label: "序列长度", supported: row?.engine_type === "circular_sequence", min: 1, max: 500 },
      cycle_count: { label: "循环次数", supported: row?.engine_type === "circular_sequence", min: 1, max: 50 },
      objective: { label: "目标权重", supported: Boolean(Object.keys(row?.default_config?.objective || {}).length), keys: Object.keys(row?.default_config?.objective || {}) },
    },
  };
}

function renderConsoleControl(row, config, key) {
  const control = consoleControlPolicy(row).controls?.[key];
  if (!control) return "";
  const value = config?.[key] ?? control.fixed ?? control.default ?? "";
  if (!control.supported) {
    return `<div class="console-control-readonly"><span>${escapeHtml(control.label)}</span><strong>${escapeHtml(value)}${control.unit ? ` ${escapeHtml(control.unit)}` : ""}</strong><small>${escapeHtml(control.reason || "当前运行链路不支持调整")}</small></div>`;
  }
  return `<label><span>${escapeHtml(control.label)}${control.unit ? `（${escapeHtml(control.unit)}）` : ""}</span><input type="number" min="${escapeHtml(control.min)}" max="${escapeHtml(control.max)}" data-config-path="${escapeHtml(key)}" value="${escapeHtml(value)}"><small class="console-control-range">允许范围：${escapeHtml(control.min)} - ${escapeHtml(control.max)}${escapeHtml(control.unit || "")}</small></label>`;
}

function renderConsoleObjectiveInputs(row, config) {
  const control = consoleControlPolicy(row).controls?.objective || {};
  const keys = control.keys || Object.keys(config.objective || {});
  if (!control.supported || !keys.length) {
    return `<div class="console-control-readonly console-objective-readonly"><span>目标策略</span><strong>使用能力编排配方中的目标配置</strong><small>${escapeHtml(control.reason || "当前场景未声明可调目标权重")}</small></div>`;
  }
  return keys.map((key) => `
    <label><span>目标权重 ${escapeHtml(key)}</span><input type="number" step="0.001" data-config-path="objective.${escapeHtml(key)}" value="${escapeHtml(config.objective?.[key] ?? "")}"><small class="console-control-range">仅调整已声明的目标项</small></label>
  `).join("");
}

function renderConsoleWorkbench(section) {
  const rows = demoConsoleRows(section);
  const selected = selectedConsoleRow(section);
  const config = consoleConfig(selected);
  const policy = consoleControlPolicy(selected);
  const runnable = selected && isDemoConsoleRunnable(selected);
  const apiBadge = state.demoConsole.apiAvailable ? badge("已连接本地 API", "ok") : badge(state.demoConsole.lastApiStatus, "warning");
  return `
    <article class="detail-card full console-workbench">
      <div class="console-workbench-head">
        <div>
          <p class="eyebrow">Interactive Runner</p>
          <h3>本地可运行演示工作台</h3>
          <p class="muted">选择场景，配置求解资源与目标偏好，运行能力编排配方（recipe），再查看可解释结果。</p>
        </div>
        <div class="badges">${apiBadge}${selected ? badge(selected.status_label, selected.status) : ""}</div>
      </div>
      <div class="console-runner-grid">
        <section class="console-form">
          <label><span>数据集</span><select id="demoDatasetSelect">
            ${rows.map((row) => `<option value="${escapeHtml(row.dataset)}" ${row.dataset === selected?.dataset ? "selected" : ""}>${escapeHtml(row.dataset)} · ${escapeHtml(row.status_label)}</option>`).join("")}
          </select></label>
          <dl class="kv compact console-dataset-kv">
            <dt>业务</dt><dd>${escapeHtml(selected?.business_type || "")}</dd>
            <dt>Engine</dt><dd>${escapeHtml(selected?.engine_type || "")}</dd>
          </dl>
          <details class="console-engine-details">
            <summary>查看技术详情</summary>
            <dl class="kv compact console-dataset-kv">
              <dt>数据</dt><dd>${renderTruncatedText(selected?.data_source || "", "kv-path")}</dd>
              <dt>能力编排配方</dt><dd>${renderTruncatedText(selected?.recipe || "", "kv-path")}</dd>
              <dt>运行入口</dt><dd>${renderTruncatedText(selected?.demo || "", "kv-path")}</dd>
            </dl>
          </details>
        </section>
        <section class="console-form">
          <h4 class="console-form-title">运行资源与目标策略</h4>
          <div class="console-policy-summary"><strong>${escapeHtml(policy.profile?.label || "当前授权档位")}</strong><span>页面只开放当前场景与授权档位允许调整的参数；只读项由运行环境固定管理。</span></div>
          <div class="console-form-grid">
            ${renderConsoleControl(selected, config, "run_timeout_seconds")}
            ${renderConsoleControl(selected, config, "max_workers")}
            ${renderConsoleControl(selected, config, "solver_time_limit")}
            ${renderConsoleControl(selected, config, "solver_threads")}
            ${renderConsoleControl(selected, config, "iterations")}
            ${selected?.engine_type === "circular_sequence" ? `${renderConsoleControl(selected, config, "sequence_length")}${renderConsoleControl(selected, config, "cycle_count")}` : ""}
            ${selected ? renderConsoleObjectiveInputs(selected, config) : ""}
          </div>
          <div class="console-actions">
            <button class="primary-action" id="demoRunButton" ${runnable && state.demoConsole.apiAvailable && !state.demoConsole.running ? "" : "disabled"}>${state.demoConsole.running ? "运行中..." : "运行解算"}</button>
            <button class="secondary-action" id="demoRefreshApiButton">刷新 API 状态</button>
          </div>
          <details class="console-engine-details console-api-hint">
            <summary>本地 API 启动方式</summary>
            <p class="muted">运行 <code>python3 web_cockpit/demo_console_api.py</code>，然后访问 <code>http://127.0.0.1:8765/#section=demo_console</code>。</p>
          </details>
          ${runnable && !state.demoConsole.apiAvailable ? `<p class="muted">当前未连接本地 API，运行解算已禁用。请启动 API 后点击“刷新 API 状态”。</p>` : ""}
          ${!runnable ? `<p class="muted">该数据集当前只展示接入状态，不开放求解。</p>` : ""}
        </section>
      </div>
    </article>
  `;
}

function setConsoleConfigValue(config, path, raw) {
  const value = raw === "" ? "" : Number(raw);
  if (path.startsWith("objective.")) {
    config.objective ||= {};
    config.objective[path.split(".")[1]] = value;
  } else {
    config[path] = value;
  }
}

function collectConsoleConfig() {
  const dataset = state.demoConsole.selectedDataset;
  const config = state.demoConsole.configByDataset[dataset] || {};
  document.querySelectorAll("[data-config-path]").forEach((input) => setConsoleConfigValue(config, input.dataset.configPath, input.value));
  state.demoConsole.configByDataset[dataset] = config;
  return config;
}

function validateConsoleConfig(row, config) {
  const controls = consoleControlPolicy(row).controls || {};
  Object.entries(controls).forEach(([key, control]) => {
    if (key === "objective" || !control.supported) return;
    const value = Number(config[key]);
    if (!Number.isInteger(value) || value < Number(control.min) || value > Number(control.max)) {
      throw new Error(`${control.label}允许范围为 ${control.min} 至 ${control.max}${control.unit || ""}`);
    }
  });
}

function renderConsoleEvents(events = []) {
  if (!events.length) return `<p class="muted">尚无流程事件。</p>`;
  return `<div class="console-event-list">${events.map((event) => `
    <div class="console-event ${escapeHtml(event.status || "")}">
      <strong>${escapeHtml(event.action)}</strong><span>${escapeHtml(event.status)}</span>${event.error ? `<small>${escapeHtml(event.error)}</small>` : ""}
    </div>`).join("")}</div>`;
}

function demoApiStartupMessage() {
  return "本地演示 API 未启动或当前页面由静态文件服务打开。请在 DecisioWorks 项目根目录运行 python3 web_cockpit/demo_console_api.py，然后访问 http://127.0.0.1:8765/#section=demo_console。";
}

async function readJsonResponse(response, context) {
  const contentType = response.headers?.get("Content-Type") || "";
  const bodyText = await response.text();
  if (!contentType.toLowerCase().includes("application/json")) {
    const trimmed = bodyText.trim();
    if (trimmed.startsWith("<!DOCTYPE") || trimmed.startsWith("<html") || trimmed.includes("<body")) {
      throw new Error(`${context} 未返回 JSON。${demoApiStartupMessage()}`);
    }
    throw new Error(`${context} 未返回 JSON：${trimmed.slice(0, 240) || "空响应"}`);
  }
  try {
    return JSON.parse(bodyText || "{}");
  } catch (error) {
    throw new Error(`${context} JSON 解析失败：${error.message || error}`);
  }
}

function collectConsoleMetrics(value, prefix = "", result = []) {
  if (!value || typeof value !== "object") return result;
  Object.entries(value).forEach(([key, item]) => {
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof item === "number" && Number.isFinite(item)) {
      result.push({ key: path, value: item });
    } else if (item && typeof item === "object" && !Array.isArray(item)) {
      collectConsoleMetrics(item, path, result);
    }
  });
  return result;
}

function consoleMetricKind(key) {
  return /(weighted|objective|bias|score|cost|penalty|delta)/i.test(key) ? "目标 / 加权值" : "业务实际值";
}

function renderConsoleComparison(result) {
  const dataset = state.demoConsole.selectedDataset;
  const baseline = state.demoConsole.baselineByDataset[dataset];
  if (!baseline || baseline === result) {
    return `
      <section class="console-comparison baseline">
        <div><p class="eyebrow">Baseline</p><h4>本次结果已设为对比基线</h4></div>
        <p>调整参数并再次运行后，这里将自动展示同名指标的变化方向与差值。</p>
      </section>`;
  }
  const baselineMetrics = new Map(collectConsoleMetrics({
    production_analysis: baseline.production_analysis,
    best_solution: baseline.best_solution,
    raw_summary: baseline.raw_summary,
  }).map((item) => [item.key, item.value]));
  const currentMetrics = collectConsoleMetrics({
    production_analysis: result.production_analysis,
    best_solution: result.best_solution,
    raw_summary: result.raw_summary,
  }).filter((item) => baselineMetrics.has(item.key)).slice(0, 12);
  if (!currentMetrics.length) {
    return `<section class="console-comparison baseline"><h4>基线对比</h4><p>本次结果没有可与基线直接对齐的数值指标，保留两次原始证据供复核。</p></section>`;
  }
  return `
    <section class="console-comparison">
      <div class="console-comparison-head">
        <div><p class="eyebrow">Baseline Comparison</p><h4>本次运行与首次基线</h4></div>
        <span>正值表示本次结果增加，负值表示减少</span>
      </div>
      <div class="console-comparison-table" role="table" aria-label="运行结果基线对比">
        <strong>指标</strong><strong>类型</strong><strong>基线</strong><strong>本次</strong><strong>变化</strong>
        ${currentMetrics.map((item) => {
          const previous = baselineMetrics.get(item.key);
          const delta = item.value - previous;
          return `<span title="${escapeHtml(item.key)}">${escapeHtml(item.key)}</span><span>${consoleMetricKind(item.key)}</span><span>${escapeHtml(previous)}</span><span>${escapeHtml(item.value)}</span><span class="${delta > 0 ? "up" : delta < 0 ? "down" : "flat"}">${delta > 0 ? "+" : ""}${escapeHtml(Number(delta.toFixed(6)))}</span>`;
        }).join("")}
      </div>
    </section>`;
}

function renderConsoleResult() {
  if (state.demoConsole.running) {
    return `<article class="detail-card full console-result"><h3>运行中</h3><p class="muted">正在执行 DecisioCore recipe pipeline。</p></article>`;
  }
  if (state.demoConsole.error) {
    return `<article class="detail-card full console-result error"><h3>运行失败</h3><pre>${escapeHtml(state.demoConsole.error)}</pre></article>`;
  }
  const result = state.demoConsole.runResult;
  if (!result) {
    return `<article class="detail-card full console-result empty"><h3>运行结果</h3><p class="muted">尚未运行。点击“运行解算”后，这里展示流程、结果、分析和原始证据。</p></article>`;
  }
  return `
    <article class="detail-card full console-result ${escapeHtml(result.status || "")}">
      <div class="console-result-head">
        <div><p class="eyebrow">Run Result</p><h3>${result.status === "ok" ? "运行成功" : "运行返回异常"}</h3></div>
        <div class="badges">${badge(`status: ${result.status}`, result.status === "ok" ? "ok" : "error")}${badge(`elapsed: ${result.elapsed_seconds ?? "-"}s`, "")}${badge(`solutions: ${result.solution_count ?? 0}`, "")}</div>
      </div>
      ${renderConsoleComparison(result)}
      <div class="console-result-grid">
        <section><h4>流程状态</h4>${renderConsoleEvents(result.action_events || [])}</section>
        <details class="console-result-detail" open><summary>业务实际量与解释</summary><pre>${escapeHtml(JSON.stringify(result.production_analysis || {}, null, 2))}</pre></details>
        <details class="console-result-detail"><summary>方案与目标加权值</summary><pre>${escapeHtml(JSON.stringify(result.best_solution || {}, null, 2))}</pre></details>
        <details class="console-result-detail"><summary>原始运行证据</summary><pre>${escapeHtml(JSON.stringify({ request_id: result.request_id, recipe: result.recipe, demo_script: result.demo_script, errors: result.errors, action_history: result.action_history, capability_history: result.capability_history }, null, 2))}</pre></details>
        ${result.raw_summary ? `<details class="console-result-detail"><summary>链路 JSON 摘要</summary><pre>${escapeHtml(JSON.stringify(result.raw_summary, null, 2))}</pre></details>` : ""}
      </div>
    </article>
  `;
}

async function refreshDemoConsoleApi(rerender = false) {
  const previousApiAvailable = state.demoConsole.apiAvailable;
  let configurationChanged = false;
  try {
    const response = await fetch("/api/health", { cache: "no-store" });
    const data = await readJsonResponse(response, "API 健康检查");
    state.demoConsole.apiAvailable = response.ok && data.status === "ok";
    state.demoConsole.lastApiStatus = state.demoConsole.apiAvailable ? "已连接本地 API" : "API 状态异常";
    if (state.demoConsole.apiAvailable) {
      const datasetsResponse = await fetch("/api/demo-console/datasets", { cache: "no-store" });
      const datasetsData = await readJsonResponse(datasetsResponse, "演示数据集列表");
      if (datasetsResponse.ok && Array.isArray(datasetsData.datasets)) {
        configurationChanged = hydrateRuntimeConsoleRows(datasetsData.datasets);
      }
    }
  } catch (_error) {
    state.demoConsole.apiAvailable = false;
    state.demoConsole.lastApiStatus = "本地 API 未启动";
  }
  if (rerender || previousApiAvailable !== state.demoConsole.apiAvailable || configurationChanged) {
    renderActiveSection();
  }
}

async function runSelectedDemoConsole(section) {
  const selected = selectedConsoleRow(section);
  if (!selected || !isDemoConsoleRunnable(selected)) return;
  if (!state.demoConsole.apiAvailable) {
    state.demoConsole.error = demoApiStartupMessage();
    state.demoConsole.lastApiStatus = "本地 API 未启动";
    renderActiveSection();
    return;
  }
  const overrides = collectConsoleConfig();
  try {
    validateConsoleConfig(selected, overrides);
  } catch (error) {
    state.demoConsole.error = error.message || String(error);
    renderActiveSection();
    return;
  }
  state.demoConsole.running = true;
  state.demoConsole.error = "";
  state.demoConsole.runResult = null;
  renderActiveSection();
  let reachedApi = false;
  try {
    const response = await fetch("/api/demo-console/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ dataset: selected.dataset, overrides }),
    });
    const data = await readJsonResponse(response, "运行接口");
    reachedApi = true;
    if (!response.ok || data.status === "error") throw new Error(JSON.stringify(data, null, 2));
    state.demoConsole.apiAvailable = true;
    state.demoConsole.lastApiStatus = "已连接本地 API";
    state.demoConsole.runResult = data;
    state.demoConsole.baselineByDataset[selected.dataset] ||= data;
  } catch (error) {
    state.demoConsole.error = error.message || String(error);
    state.demoConsole.apiAvailable = reachedApi;
    state.demoConsole.lastApiStatus = reachedApi ? "已连接本地 API，运行参数或求解返回异常" : "运行接口不可用";
  } finally {
    state.demoConsole.running = false;
    renderActiveSection();
  }
}

function bindDemoConsole(section) {
  selectedConsoleRow(section);
  if (state.demoConsole.lastApiStatus === "未连接本地 API") {
    refreshDemoConsoleApi(true);
  } else {
    refreshDemoConsoleApi(false);
  }
  document.querySelector("#demoDatasetSelect")?.addEventListener("change", (event) => {
    state.demoConsole.selectedDataset = event.target.value;
    state.demoConsole.runResult = null;
    state.demoConsole.error = "";
    renderActiveSection();
  });
  document.querySelectorAll("[data-commercial-dataset]").forEach((button) => {
    button.addEventListener("click", () => {
      state.demoConsole.selectedDataset = button.dataset.commercialDataset;
      state.demoConsole.runResult = null;
      state.demoConsole.error = "";
      renderActiveSection();
    });
  });
  document.querySelectorAll("[data-config-path]").forEach((input) => input.addEventListener("change", collectConsoleConfig));
  document.querySelector("#demoRunButton")?.addEventListener("click", () => runSelectedDemoConsole(section));
  document.querySelector("#demoRefreshApiButton")?.addEventListener("click", () => refreshDemoConsoleApi(true));
  collectConsoleConfig();
}

function demoRowPainPoints(row) {
  return Array.isArray(row?.business_pain_points) ? row.business_pain_points : [];
}

function datasetHoverSummary(row) {
  const painPoints = demoRowPainPoints(row).join("；");
  const chain = Array.isArray(row?.chain_nodes)
    ? row.chain_nodes.map((node) => `${node.node || ""}: ${node.title || ""}`).join(" / ")
    : "";
  return [
    `场景：${row?.scene_title || row?.dataset || ""}`,
    `业务：${row?.business_type || ""}`,
    `说明：${row?.business_summary || row?.scene_summary || ""}`,
    painPoints ? `痛点：${painPoints}` : "",
    `数据：${row?.data_source || ""}`,
    `Recipe：${row?.recipe || ""}`,
    chain ? `链路：${chain}` : "",
  ].filter(Boolean).join("\n");
}

function renderCommercialDemoHeader(section, selected) {
  return `
    <section class="commercial-demo-header">
      <div class="commercial-demo-heading">
        <p class="eyebrow">Capability Demo Workspace</p>
        <h2>${escapeHtml(section.title || "能力演示工作台")}</h2>
        <p>${escapeHtml(section.description || "")}</p>
      </div>
      <aside class="commercial-demo-focus" aria-label="当前演示上下文">
        <span>当前演示</span>
        <strong>${escapeHtml(selected?.scene_title || selected?.dataset || "请选择数据集")}</strong>
        <small>${escapeHtml(selected?.dataset || "尚未选择数据集")}</small>
        <div class="commercial-demo-status"><i aria-hidden="true"></i>${escapeHtml(selected?.status_label || "等待选择")}</div>
      </aside>
    </section>
  `;
}

function renderCommercialDemoJourney(selected) {
  const steps = [
    ["选择场景", selected?.scene_title || selected?.dataset || "从已接入数据集中选择"],
    ["配置决策", "检查约束并设置目标、时限与资源"],
    ["运行解算", "执行能力编排配方与受控求解"],
    ["解读结果", "查看流程、方案与业务分析"],
    ["对比反馈", "比较基线并形成下一轮调整依据"],
  ];
  return `
    <nav class="commercial-demo-journey" aria-label="能力演示主流程">
      ${steps.map((step, index) => `
        <article class="commercial-demo-journey-step ${index === 0 ? "active" : ""}">
          <span>${index + 1}</span>
          <div><strong>${escapeHtml(step[0])}</strong><small>${escapeHtml(step[1])}</small></div>
        </article>
      `).join("")}
    </nav>
  `;
}

function renderCommercialContextBar(selected) {
  const items = [
    ["场景", selected?.scene_title || selected?.dataset || "未选择"],
    ["业务", selected?.business_type || "-"],
    ["数据集", selected?.dataset || "-"],
    ["Engine", selected?.engine_type || "-"],
    ["运行状态", state.demoConsole.apiAvailable ? "本地 API 已连接" : state.demoConsole.lastApiStatus],
  ];
  return `
    <section class="commercial-context-bar" aria-label="当前运行上下文">
      ${items.map(([label, value]) => `<div><span>${escapeHtml(label)}</span><strong title="${escapeHtml(value)}">${escapeHtml(value)}</strong></div>`).join("")}
    </section>`;
}

function renderCommercialDatasetStory(row) {
  if (!row) return "";
  return `
    <section class="commercial-story-grid">
      <article class="commercial-story-card scene">
        <p class="eyebrow">Scene · 场景</p>
        <h3>${escapeHtml(row.scene_title || row.dataset)}</h3>
        <p>${escapeHtml(row.scene_summary || "该数据集尚未提供场景说明。")}</p>
        <dl class="kv compact">
          <dt>行业</dt><dd>${escapeHtml(row.industry || row.business_type || "-")}</dd>
          <dt>形态</dt><dd>${escapeHtml(row.industry_shape || "-")}</dd>
          <dt>来源</dt><dd>${row.story_source_label ? escapeHtml(row.story_source_label) : (row.story_source ? renderTruncatedText(row.story_source, "kv-path") : "-")}</dd>
        </dl>
      </article>
      <article class="commercial-story-card business">
        <p class="eyebrow">Business · 业务</p>
        <h3>${escapeHtml(row.business_type || "制造决策业务")}</h3>
        <p>${escapeHtml(row.business_summary || "该数据集尚未提供业务说明。")}</p>
        <div class="badges">${demoRowPainPoints(row).map((item) => badge(item, "warning")).join("")}</div>
      </article>
    </section>
  `;
}

function renderCommercialPlanningLinkage(section) {
  const linkage = section?.planning_linkage || {};
  const flows = Array.isArray(linkage.flows) ? linkage.flows : [];
  const steps = Array.isArray(linkage.closed_loop_steps) ? linkage.closed_loop_steps : [];
  const cards = Array.isArray(linkage.summary_cards) ? linkage.summary_cards : [];
  if (!flows.length && !steps.length && !cards.length) return "";
  const center = linkage.center || {};
  return `
    <div class="commercial-plan-linkage-body">
      <div class="commercial-collapsible-intro">
        <h3>${escapeHtml(linkage.title || "多计划联动")}</h3>
        <p>${escapeHtml(linkage.summary || "")}</p>
      </div>
      <div class="plan-linkage-layout">
        <article class="plan-linkage-hub">
          <span>${escapeHtml(center.name || "MPS")}</span>
          <strong>${escapeHtml(center.title || "主生产计划")}</strong>
          <p>${escapeHtml(center.description || "计划、变化与反馈的汇聚点。")}</p>
        </article>
        <div class="plan-linkage-card-grid">
          ${cards.map((item) => `
            <article class="plan-linkage-card">
              <span>${escapeHtml(item.label || "")}</span>
              <strong>${escapeHtml(item.value || "")}</strong>
              <p>${escapeHtml(item.meaning || "")}</p>
            </article>
          `).join("")}
        </div>
      </div>
      <div class="plan-flow-grid">
        ${flows.slice(0, 6).map((flow) => `
          <article class="plan-flow-card">
            <strong>${escapeHtml(flow.flow || "")}</strong>
            <p>${escapeHtml(flow.meaning || "")}</p>
            <small>${escapeHtml(flow.objects || "")}</small>
          </article>
        `).join("")}
      </div>
      <div class="plan-linkage-step-track">
        ${steps.map((step) => `
          <article class="plan-linkage-step">
            <span>${escapeHtml(step.step || "")}</span>
            <strong>${escapeHtml(step.name || "")}</strong>
            <p>${escapeHtml(step.business || "")}</p>
          </article>
        `).join("")}
      </div>
    </div>
  `;
}


function renderCommercialChain(row) {
  const nodes = Array.isArray(row?.chain_nodes) ? row.chain_nodes : [];
  if (!nodes.length) return "";
  return `
    <section class="commercial-chain">
      <div class="commercial-chain-title">
        <p class="eyebrow">Decision Link</p>
        <h3>Scene × Business × Model × Solver 链路</h3>
      </div>
      <div class="commercial-chain-rail">
        ${nodes.map((node, index) => `
          <article class="commercial-chain-node" data-index="${index + 1}">
            <span>${escapeHtml(node.node || "")}</span>
            <strong>${escapeHtml(node.title || "")}</strong>
            <p>${escapeHtml(node.description || "")}</p>
          </article>
        `).join("")}
      </div>
    </section>
  `;
}

function renderCommercialClosedLoop(row) {
  const steps = Array.isArray(row?.demo_flow_steps) ? row.demo_flow_steps : [];
  if (!steps.length) return "";
  return `
    <section class="commercial-closed-loop">
      <div class="commercial-chain-title">
        <p class="eyebrow">Closed Loop</p>
        <h3>MPS 到下一轮释放策略</h3>
      </div>
      <div class="closed-loop-track">
        ${steps.map((step) => `
          <article class="closed-loop-step">
            <span>${escapeHtml(step.step || "")}</span>
            <strong>${escapeHtml(step.name || "")}</strong>
            <p>${escapeHtml(step.meaning || "")}</p>
          </article>
        `).join("")}
      </div>
    </section>
  `;
}

function renderCommercialStepRail(interactionRows = []) {
  return `
    <section class="commercial-step-section">
      <div>
        <p class="eyebrow">Demo Steps</p>
        <h3>步骤清晰：从载入数据到结果解释</h3>
      </div>
      <div class="commercial-step-grid">
        ${interactionRows.map((row, index) => `
          <article class="commercial-step-card" data-index="${index + 1}">
            <strong>${escapeHtml(row.step)}</strong>
            <p>${escapeHtml(row.operator_action)}</p>
            <small>${escapeHtml(row.system_behavior)} → ${escapeHtml(row.visible_result)}</small>
          </article>
        `).join("")}
      </div>
    </section>
  `;
}

function renderCommercialDatasetBoard(rows = [], selected) {
  return `
    <div class="commercial-dataset-board-body">
      <div class="commercial-dataset-grid">
        ${rows.map((row) => {
          const hoverSummary = datasetHoverSummary(row);
          return `
          <button class="commercial-dataset-card ${row.dataset === selected?.dataset ? "active" : ""}" data-commercial-dataset="${escapeHtml(row.dataset)}" title="${escapeHtml(hoverSummary)}" data-tooltip="${escapeHtml(hoverSummary)}" type="button">
            <span>${escapeHtml(row.status_label || row.status)}</span>
            <strong>${escapeHtml(row.dataset)}</strong>
            <small>${escapeHtml(row.scene_title || row.business_type || "")}</small>
          </button>`;
        }).join("")}
      </div>
    </div>
  `;
}

function renderDemoConsoleSection(section) {
  const tableByTitle = Object.fromEntries((section.tables || []).map((item) => [item.title, item]));
  const statusRows = tableByTitle["控制台数据集状态分层"]?.rows || [];
  const rows = demoConsoleRows(section);
  const selected = selectedConsoleRow(section);
  const interactionRows = tableByTitle["交互闭环"]?.rows || [];
  const rolloutRows = tableByTitle["阶段演进"]?.rows || [];
  return `
    <main class="commercial-demo-shell">
      ${renderCommercialDemoHeader(section, selected)}
      ${renderCommercialDemoJourney(selected)}
      ${renderCommercialContextBar(selected)}
      ${renderCommercialDatasetStory(selected)}
      ${renderConsoleWorkbench(section)}
      ${renderConsoleResult()}
      <section class="commercial-demo-explanation" aria-label="运行链路与闭环说明">
        ${renderCommercialChain(selected)}
        ${renderCommercialClosedLoop(selected)}
      </section>
      ${renderCollapsiblePanel(
        "Planning Linkage · 计划联动",
        renderCommercialPlanningLinkage(section),
        { className: "commercial-secondary-drawer planning-linkage-drawer", caption: "MPS、计划流与跨层反馈" },
      )}
      ${renderCollapsiblePanel(
        "Dataset Pool · 数据集池",
        renderCommercialDatasetBoard(rows, selected),
        { className: "commercial-secondary-drawer dataset-pool-drawer", caption: `${rows.length} 个数据集，可按场景切换` },
      )}
      ${renderCollapsiblePanel(
        "演示步骤与接入阶段",
        `${renderCommercialStepRail(interactionRows)}<div class="status-layer-grid">${statusRows.map((row) => `
          <article class="status-layer-card ${escapeHtml(row.status)}"><p class="eyebrow">${escapeHtml(row.status)}</p><h3>${escapeHtml(row.label)}</h3><p>${escapeHtml(row.meaning)}</p><small>${escapeHtml(row.console_behavior)}</small></article>
        `).join("")}</div>${renderGenericTable({ title: "阶段演进", columns: ["phase", "scope", "dataset_policy", "run_policy"], rows: rolloutRows })}`,
        { className: "commercial-detail-drawer", caption: "操作步骤、状态定义与阶段策略" },
      )}
    </main>
  `;
}

boot();
