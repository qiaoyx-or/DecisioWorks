const LESSONS = [
  ["scene", "场景定位", "先理解业务问题"],
  ["data", "数据与关系", "查看真实表和关系"],
  ["constraints", "约束与目标", "理解进入求解的语义"],
  ["baseline", "基线求解", "运行原始配置"],
  ["adjust", "调整与重解算", "改变权重并再次运行"],
  ["compare", "对比与联动", "解释变化和反馈"],
];

const METRICS = {
  fulfilment_rate: ["需求满足率", "%", true],
  final_shortage_quantity: ["期末欠产量", "", false],
  utilization: ["产能利用率", "%", true],
  processing_load: ["实际加工负荷", "分钟", true],
  planned_load_with_setup_wait: ["实际计划占用", "分钟", true],
  setup_wait_load_increment: ["切换与等待增量", "分钟", false],
  idle_capacity: ["实际空闲产能", "分钟", false],
  bias_count: ["PlanBias 数量", "", false],
  signal_count: ["PlanSignal 数量", "", false],
  sequence_changes: ["序列切换次数", "", false],
  circular_changes: ["循环切换次数", "", false],
  estimated_weighted_changeover_cost: ["估算加权切换目标值", "加权值", false],
  gock_weighted_changeover_cost: ["内核加权切换目标值", "加权值", false],
  objective: ["加权目标函数值", "加权值", false],
  elapsed_seconds: ["端到端耗时", "秒", false],
  solution_count: ["候选方案数", "", true],
};

const state = {
  catalog: null,
  scenarioIndex: 0,
  lesson: "scene",
  table: null,
  apiAvailable: false,
  baseline: null,
  adjusted: null,
  loading: null,
  evidence: null,
  adjustments: {},
  planningResult: null,
  tablePages: {},
  tableCounts: {},
  tableOffset: 0,
  tableLimit: 50,
  tableLoading: null,
  tableError: null,
  controlPolicy: null,
  policyLoading: null,
  policyError: null,
};

const $ = (selector) => document.querySelector(selector);
const esc = (value) => String(value ?? "").replace(/[&<>'"]/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'"':"&quot;"}[char]));

function scenario() { return state.catalog.scenarios[state.scenarioIndex]; }
function isPlanningScenario(item = scenario()) { return item.analysis_mode === "planning"; }
function scenarioModeLabel(item) { return isPlanningScenario(item) ? "计划" : "排程"; }
function number(value) { const parsed = Number(value); return Number.isFinite(parsed) ? parsed : null; }

function formatValue(value, key = "") {
  const parsed = number(value);
  if (parsed === null) return value === null || value === undefined ? "—" : String(value);
  if (["fulfilment_rate", "utilization"].includes(key)) {
    const percent = Math.abs(parsed) <= 1.5 ? parsed * 100 : parsed;
    return `${percent.toFixed(1)}%`;
  }
  if (Number.isInteger(parsed)) return parsed.toLocaleString("zh-CN");
  if (Math.abs(parsed) >= 1000) return parsed.toLocaleString("zh-CN", {maximumFractionDigits: 2});
  return parsed.toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
}

const MINUTE_METRICS = new Set(["available_capacity", "processing_load", "planned_load_with_setup_wait", "setup_wait_load_increment", "idle_capacity", "overload_quantity"]);

function formatMetricValue(value, key = "") {
  const parsed = number(value);
  if (parsed !== null && MINUTE_METRICS.has(key)) return formatValue(parsed / 60);
  return formatValue(value, key);
}

function hideFieldTooltip() {
  const tooltip = $("#fieldTooltip");
  if (!tooltip) return;
  tooltip.hidden = true;
  tooltip.setAttribute("aria-hidden", "true");
}

function positionFieldTooltip(target) {
  const tooltip = $("#fieldTooltip");
  if (!tooltip || tooltip.hidden) return;
  const rect = target.getBoundingClientRect();
  const margin = 12;
  const gap = 9;
  const width = tooltip.offsetWidth;
  const height = tooltip.offsetHeight;
  const maxLeft = Math.max(margin, window.innerWidth - width - margin);
  const left = Math.min(Math.max(rect.left, margin), maxLeft);
  const below = rect.bottom + gap;
  const top = below + height <= window.innerHeight - margin
    ? below
    : Math.max(margin, rect.top - height - gap);
  tooltip.style.left = `${Math.round(left)}px`;
  tooltip.style.top = `${Math.round(top)}px`;
}

function showFieldTooltip(target) {
  const tooltip = $("#fieldTooltip");
  if (!tooltip) return;
  tooltip.innerHTML = `<strong>${esc(target.dataset.fieldName)}</strong><span>${esc(target.dataset.fieldHelp)}</span><small>标准数据接口字段说明</small>`;
  tooltip.hidden = false;
  tooltip.setAttribute("aria-hidden", "false");
  positionFieldTooltip(target);
}

function bindFieldHelp() {
  document.querySelectorAll("[data-field-help]").forEach((header) => {
    header.addEventListener("mouseenter", () => showFieldTooltip(header));
    header.addEventListener("mouseleave", hideFieldTooltip);
    header.addEventListener("focus", () => showFieldTooltip(header));
    header.addEventListener("blur", hideFieldTooltip);
  });
}

function toast(message) {
  const node = $("#toast");
  node.textContent = message;
  node.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => node.classList.remove("show"), 2600);
}

async function readJson(response, label) {
  const text = await response.text();
  try { return JSON.parse(text); }
  catch { throw new Error(`${label}未返回 JSON，请确认本地 API 已启动。`); }
}

function setLesson(id) {
  state.lesson = id;
  renderLessonNav();
  renderLesson();
}

function renderScenarioSwitch() {
  $("#scenarioSwitch").innerHTML = state.catalog.scenarios.map((item, index) => `
    <button class="scenario-button ${index === state.scenarioIndex ? "active" : ""}" type="button" data-scenario="${index}" title="${esc(`${item.title}：${item.business_question}`)}">
      <span>${esc(item.short_title)}</span><small>${esc(scenarioModeLabel(item))}</small>
    <\/button>
  `).join("");
  document.querySelectorAll("[data-scenario]").forEach((button) => button.addEventListener("click", () => {
    state.scenarioIndex = Number(button.dataset.scenario);
    state.table = null;
    state.baseline = null;
    state.adjusted = null;
    state.evidence = null;
    state.planningResult = null;
    state.tableOffset = 0;
    state.tableLoading = null;
    state.tableError = null;
    state.controlPolicy = null;
    state.policyError = null;
    state.lesson = "scene";
    render();
    void loadControlPolicy();
  }));
}

function renderLessonNav() {
  const activeIndex = LESSONS.findIndex(([id]) => id === state.lesson);
  $("#lessonProgress").textContent = `${activeIndex + 1} / ${LESSONS.length}`;
  $("#lessonNav").innerHTML = LESSONS.map(([id, title, subtitle], index) => `
    <button class="lesson-button ${id === state.lesson ? "active" : ""}" type="button" data-lesson="${id}">
      <span class="lesson-index">${index + 1}</span>
      <span class="lesson-copy"><strong>${esc(title)}</strong><small>${esc(subtitle)}</small></span>
    <\/button>
  `).join("");
  document.querySelectorAll("[data-lesson]").forEach((button) => button.addEventListener("click", () => setLesson(button.dataset.lesson)));
}

function renderBanner() {
  const item = scenario();
  $("#sceneBanner").className = `scene-banner ${item.accent === "orange" ? "orange" : ""}`;
  $("#sceneBanner").innerHTML = `
    <div><p class="kicker">${esc(item.kicker)}</p><h1>${esc(item.title)}</h1><p>${esc(item.summary)}</p></div>
    <div class="scene-facts">
      <div class="scene-fact"><span>业务表</span><strong>${item.dataset_summary.table_count}</strong></div>
      <div class="scene-fact"><span>输入记录</span><strong>${item.dataset_summary.row_count.toLocaleString("zh-CN")}</strong></div>
      <div class="scene-fact"><span>结构约束</span><strong>${item.constraints.filter((x) => x.kind === "结构约束").length}</strong></div>
      <div class="scene-fact"><span>目标材料</span><strong>${item.objectives.length}</strong></div>
    </div>`;
}

function sectionHeading(title, description, action = "") {
  return `<div class="section-heading"><div><h2>${esc(title)}</h2><p>${esc(description)}</p></div>${action}</div>`;
}

function renderScene() {
  const item = scenario();
  return `${sectionHeading("先把业务问题说清楚", "教学从业务对象与决策边界开始，而不是从求解器参数开始。")}
    <div class="overview-grid">
      <article class="panel question-panel"><span>本次实验回答</span><h2>${esc(item.business_question)}</h2><p>${esc(item.summary)}</p></article>
      <article class="panel"><div class="panel-header"><h3>实验闭环</h3><span class="count-badge">6 个阶段</span></div><div class="stage-list">
        ${LESSONS.map(([id, title, subtitle], index) => `<button class="stage-row" type="button" data-jump="${id}"><span>0${index + 1}</span><strong>${esc(title)} · ${esc(subtitle)}</strong></button>`).join("")}
      </div></article>
    </div>`;
}

function relationHtml(item) {
  return `<div class="relation-stack">${item.relation_chains.map((chain) => `
    <div class="relation-chain"><strong>${esc(chain.title)}</strong><div class="relation-nodes">${chain.nodes.map((node) => `<span class="relation-node">${esc(node)}</span>`).join("")}</div></div>
  `).join("")}</div>`;
}

function tableBrowser(item) {
  const existingNames = Object.keys(item.tables);
  if (!state.table || !item.tables[state.table]) state.table = existingNames[0];
  const sourceTable = item.tables[state.table];
  const isPlanningResult = state.table === "planning_result";
  const runtimeResult = isPlanningResult ? state.planningResult : null;
  const tableIdentity = `${item.id}:${state.table}`;
  const pageKey = `${item.id}:${state.table}:${state.tableOffset}:${state.tableLimit}`;
  const page = state.tablePages[pageKey];
  const authoritativeCount = state.tableCounts[tableIdentity];
  const isLoading = state.tableLoading === pageKey;
  const table = isPlanningResult ? {
    ...sourceTable,
    count: runtimeResult?.count || 0,
    preview: runtimeResult?.rows || [],
    description: runtimeResult?.count
      ? "本表来自当前最近一次成功求解后恢复的计划结果；再次求解后会自动更新。"
      : "本表是运行态输出，解算前为空；完成基线求解或重解算后自动更新。",
  } : {
    ...sourceTable,
    count: page?.count ?? authoritativeCount ?? sourceTable.count,
    preview: page?.rows ?? (!state.apiAvailable ? sourceTable.preview : []),
  };
  const headers = table.columns;
  const totalPages = Math.max(1, Math.ceil(table.count / state.tableLimit));
  const currentPage = Math.min(totalPages, Math.floor(state.tableOffset / state.tableLimit) + 1);
  const firstRow = table.count ? state.tableOffset + 1 : 0;
  const lastRow = Math.min(state.tableOffset + table.preview.length, table.count);
  const emptyMessage = isPlanningResult
    ? "尚未运行求解；计划结果将在求解成功后更新"
    : isLoading
      ? "正在读取完整数据…"
      : state.tableError
        ? state.tableError
        : state.apiAvailable
          ? "当前页无记录"
          : "求解服务未连接，当前仅显示目录中的 5 条样例记录";
  const canPaginate = !isPlanningResult && state.apiAvailable && !state.tableError;
  const pagination = canPaginate && table.count ? `<div class="table-pagination">
    <span>第 ${currentPage} / ${totalPages} 页 · 当前 ${firstRow.toLocaleString("zh-CN")}-${lastRow.toLocaleString("zh-CN")} / ${table.count.toLocaleString("zh-CN")} 条</span>
    <div><button type="button" data-table-offset="${Math.max(0, state.tableOffset - state.tableLimit)}" ${state.tableOffset <= 0 || isLoading ? "disabled" : ""} aria-label="上一页">‹</button><button type="button" data-table-offset="${state.tableOffset + state.tableLimit}" ${state.tableOffset + state.tableLimit >= table.count || isLoading ? "disabled" : ""} aria-label="下一页">›</button></div>
  </div>` : "";
  const countLabel = !isPlanningResult && !state.apiAvailable
    ? `目录 ${sourceTable.count.toLocaleString("zh-CN")} 行 · 当前预览 ${table.preview.length} 行`
    : `${table.count.toLocaleString("zh-CN")} 行`;
  return `<div class="data-layout">
    <aside class="panel data-groups">${item.table_groups.map((group) => `<div class="group-title">${esc(group.title)}</div>${group.tables.filter((name) => item.tables[name]).map((name) => {
      const identity = `${item.id}:${name}`;
      const count = name === "planning_result" ? state.planningResult?.count || 0 : state.tableCounts[identity] ?? item.tables[name].count;
      return `<button class="table-button ${name === state.table ? "active" : ""}" type="button" data-table="${esc(name)}"><span>${esc(item.tables[name].label)}</span><small>${count}</small></button>`;
    }).join("")}`).join("")}</aside>
    <article class="panel"><div class="panel-body">
      <div class="table-meta"><div><h3>${esc(table.label)} <code>${esc(table.name)}</code></h3><p>${esc(table.description)}</p></div><span class="count-badge">${esc(countLabel)}</span></div>
      <div class="table-scroll"><table><thead><tr>${headers.map((column) => {
        const help = table.column_help?.[column] || `标准数据接口字段 ${column}`;
        return `<th class="field-header" tabindex="0" data-field-name="${esc(column)}" data-field-help="${esc(help)}" title="${esc(help)}" aria-label="${esc(column)}：${esc(help)}"><span>${esc(column)}</span><i class="field-help-icon" aria-hidden="true">i</i></th>`;
      }).join("")}</tr></thead><tbody>
        ${table.preview.map((row) => `<tr>${headers.map((column) => `<td>${esc(row[column])}</td>`).join("")}</tr>`).join("") || `<tr><td class="table-empty" colspan="${headers.length}">${esc(emptyMessage)}</td></tr>`}
      </tbody></table></div>${pagination}
    </div></article></div>`;
}

async function loadCurrentTablePage() {
  if (!state.apiAvailable || state.lesson !== "data" || !state.table || state.table === "planning_result") return;
  const item = scenario();
  const tableIdentity = `${item.id}:${state.table}`;
  const pageKey = `${item.id}:${state.table}:${state.tableOffset}:${state.tableLimit}`;
  if (state.tablePages[pageKey] || state.tableLoading === pageKey) return;
  state.tableLoading = pageKey;
  state.tableError = null;
  renderLesson();
  try {
    const params = new URLSearchParams({
      scenario: item.id,
      table: state.table,
      offset: String(state.tableOffset),
      limit: String(state.tableLimit),
    });
    const response = await fetch(`/api/scenario-lab/table?${params}`, {cache: "no-store"});
    const payload = await readJson(response, "数据表分页接口");
    if (!response.ok || payload.status !== "ok") throw new Error(payload.error || "数据表读取失败");
    state.tablePages[pageKey] = payload;
    state.tableCounts[tableIdentity] = payload.count;
    if (payload.count > 0 && state.tableOffset >= payload.count) {
      state.tableOffset = Math.floor((payload.count - 1) / state.tableLimit) * state.tableLimit;
    }
  } catch (error) {
    state.tableError = String(error.message || error);
  } finally {
    if (state.tableLoading === pageKey) state.tableLoading = null;
    renderLesson();
  }
}

function renderData() {
  const item = scenario();
  return `${sectionHeading("数据不是清单，而是业务关系", "先看字段如何连接时间、制品、工艺、资源和物料，再查看每张真实数据表。")}${relationHtml(item)}${tableBrowser(item)}`;
}

function renderConstraints() {
  const item = scenario();
  return `${sectionHeading("约束进入模型，目标决定取舍", "结构约束由标准数据接口承载；规则约束和目标材料由能力编排显式启用。")}
    <div class="constraint-grid">${item.constraints.map((constraint) => `<article class="constraint-card ${constraint.kind === "规则约束" ? "rule" : constraint.kind === "求解配置" ? "config" : ""}"><div class="constraint-top"><div><h3>${esc(constraint.name)}</h3><span class="constraint-source">${esc(constraint.kind)} · ${esc(constraint.source)}</span></div><span class="status-pill ${constraint.value ? "" : "off"}">${constraint.value ? "启用" : "关闭"}</span></div><p>${esc(constraint.meaning)}</p></article>`).join("")}</div>
    ${objectivePanel()}`;
}

function adjustedValue(objective) {
  const values = state.adjustments[scenario().id] || {};
  return Object.prototype.hasOwnProperty.call(values, objective.key) ? values[objective.key] : objective.adjusted;
}

function control(name) {
  return state.controlPolicy?.controls?.[name] || null;
}

function supportedObjectives() {
  const policy = control("objective");
  if (!policy?.supported) return [];
  const allowed = new Set(policy.keys || []);
  return scenario().objectives.filter((objective) => allowed.has(objective.key));
}

function boundedControlValue(name, requested) {
  const policy = control(name);
  if (!policy) return requested;
  if (!policy.supported) return policy.fixed ?? policy.default;
  const parsed = Number(requested ?? policy.default);
  if (!Number.isFinite(parsed)) return policy.default;
  return Math.min(Number(policy.max), Math.max(Number(policy.min), parsed));
}

function objectivePanel() {
  const item = scenario();
  const policy = control("objective");
  if (!state.controlPolicy) {
    return `<article class="panel objective-panel"><div class="panel-header"><h3>目标材料权重与 A/B 配置</h3><span class="count-badge">${state.policyError ? "策略加载失败" : "正在读取运行策略"}</span></div><p class="semantic-note">${esc(state.policyError || "正在核对当前场景与授权等级实际支持的目标项。")}</p></article>`;
  }
  const objectives = supportedObjectives();
  if (!policy?.supported || !objectives.length) {
    return `<article class="panel objective-panel"><div class="panel-header"><h3>目标材料权重与 A/B 配置</h3><span class="count-badge">当前场景固定</span></div><p class="semantic-note">${esc(policy?.reason || "当前能力编排未声明可调整的目标材料，运行时沿用场景内置目标配置。")}</p></article>`;
  }
  return `<article class="panel objective-panel"><div class="panel-header"><h3>目标材料权重与 A/B 配置</h3><span class="count-badge">可直接调整 B 方案权重</span></div>
    <p class="semantic-note">这里配置的是目标材料权重，不是计划偏差量、等待分钟数或加工负荷的实际值。实际业务指标由 analysis 根据求解后的计划记录反向统计。</p>
    ${objectives.map((objective) => `<div class="objective-row"><div><strong>${esc(objective.name)}</strong><p><code>${esc(objective.key)}</code></p></div><div><p>${esc(objective.meaning)}</p></div><div class="objective-value"><label>基线权重 A</label><input value="${objective.baseline}" disabled></div><div class="objective-value"><label for="objective-${esc(objective.key)}">调整权重 B</label><input id="objective-${esc(objective.key)}" data-objective="${esc(objective.key)}" type="number" step="0.001" value="${adjustedValue(objective)}"></div></div>`).join("")}
  </article>`;
}

function currentOverrides(mode) {
  const item = scenario();
  const solver = {...item.solver[mode]};
  if (!state.controlPolicy) return {};
  const overrides = {};
  const useProfileCeiling = state.controlPolicy?.profile?.key === "research";
  ["solver_time_limit", "solver_threads", "iterations", "sequence_length", "cycle_count"].forEach((name) => {
    if (!control(name)?.supported) return;
    const requested = useProfileCeiling && ["solver_time_limit", "solver_threads"].includes(name)
      ? control(name).max
      : solver[name];
    overrides[name] = boundedControlValue(name, requested);
  });
  if (control("run_timeout_seconds")?.supported) {
    overrides.run_timeout_seconds = boundedControlValue("run_timeout_seconds", control("run_timeout_seconds").default);
  }
  const objective = {};
  supportedObjectives().forEach((entry) => {
    if (mode === "baseline") objective[entry.key] = entry.baseline;
    else objective[entry.key] = Number(adjustedValue(entry));
  });
  if (control("objective")?.supported) overrides.objective = objective;
  return overrides;
}

function resultMetricMap(result) {
  if (!result) return {};
  const analysis = result.production_analysis || {};
  const planning = analysis.planning || {};
  const demand = planning.demand || {};
  const capacity = planning.capacity || {};
  const changeovers = analysis.changeovers || {};
  const linkage = analysis.planning_system || {};
  return {
    ...demand,
    ...capacity,
    ...changeovers,
    bias_count: linkage.bias_count,
    signal_count: linkage.signal_count,
    objective: result.best_solution?.objective,
    elapsed_seconds: result.elapsed_seconds,
    solution_count: result.solution_count,
  };
}

function metricCards(result) {
  const values = resultMetricMap(result);
  return `<div class="metric-grid">${scenario().metric_order.map((key) => {
    const [label, unit] = METRICS[key] || [key, ""];
    return `<div class="metric-card"><span>${esc(label)}</span><strong>${esc(formatMetricValue(values[key], key))}</strong><small>${esc(unit || key)}</small></div>`;
  }).join("")}</div>`;
}

function detailTable(columns, rows, emptyMessage = "\u5f53\u524d\u7ed3\u679c\u672a\u8fd4\u56de\u8be5\u7c92\u5ea6\u660e\u7ec6") {
  if (!rows.length) return `<div class="analysis-empty">${esc(emptyMessage)}</div>`;
  return `<div class="analysis-table-scroll"><table class="analysis-table"><thead><tr>${columns.map((column) => `<th>${esc(column.label)}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${columns.map((column) => {
    const raw = typeof column.value === "function" ? column.value(row) : row[column.key];
    const value = column.metric ? formatMetricValue(raw, column.metric) : formatValue(raw, column.key || "");
    return `<td>${esc(value)}</td>`;
  }).join("")}</tr>`).join("")}</tbody></table></div>`;
}

function auditReference(item) {
  const candidates = [
    ["display_processing_load", "processing_load"],
    ["display_idle_after_solver_waittime", "idle_capacity"],
    ["observed_setup_wait_load_increment", "setup_wait_load_increment"],
    ["observed_processing_load", "processing_load"],
    ["observed_signed_idle_capacity", "idle_capacity"],
    ["observed_objective_units", ""],
  ];
  const found = candidates.find(([key]) => number(item[key]) !== null);
  if (!found) return "\u2014";
  const [key, metric] = found;
  return formatMetricValue(item[key], metric);
}

function auditStatus(item) {
  if (item.matches === true) return "\u6838\u9a8c\u4e00\u81f4";
  if (item.matches === false) return "\u5b58\u5728\u5dee\u5f02";
  if (item.reconstructable === false) return "\u89e3\u91ca\u6027\u5bf9\u7167";
  return "\u5f85\u6838\u9a8c";
}

function auditMode(item) {
  if (item.reconstructable === true || item.matches !== null && item.matches !== undefined) return "\u4e25\u683c\u6838\u9a8c";
  if (item.reconstructable === false) return "\u89e3\u91ca\u6027\u5bf9\u7167";
  return "\u5f85\u6838\u9a8c";
}

function analysisDisclosure(title, scope, content, open = false) {
  return `<details class="analysis-disclosure" ${open ? "open" : ""}><summary><span>${esc(title)}</span><small>${esc(scope)}</small></summary>${content}</details>`;
}

function planningAnalysisDetail(result) {
  const planning = result?.production_analysis?.planning || {};
  const profile = planning.capacity_profile || {};
  const workcenters = profile.by_workcenter || [];
  const timeUnits = profile.by_time_unit || [];
  const hotspots = profile.hotspot_cells || [];
  const audit = Object.entries(planning.objective_material_audit || {}).map(([material, item]) => ({material, ...item}));
  const sharedRows = planning.shared_resource?.by_resource || [];
  const windowRules = planning.window_quantity_bounds?.rules || [];
  if (!workcenters.length && !timeUnits.length && !hotspots.length && !audit.length && !sharedRows.length && !windowRules.length) return `<div class="analysis-empty">\u5f53\u524d\u8fd0\u884c\u672a\u8fd4\u56de\u7ec6\u5206\u5206\u6790\u6570\u636e</div>`;

  const capacityColumns = [
    {key: "workcenter", label: "\u5de5\u4f5c\u4e2d\u5fc3"},
    {key: "available_capacity", label: "\u53ef\u7528\u4ea7\u80fd\uff08\u5206\u949f\uff09", metric: "available_capacity"},
    {key: "processing_load", label: "\u52a0\u5de5\u8d1f\u8377\uff08\u5206\u949f\uff09", metric: "processing_load"},
    {key: "planned_load_with_setup_wait", label: "\u8ba1\u5212\u5360\u7528\uff08\u5206\u949f\uff09", metric: "planned_load_with_setup_wait"},
    {key: "idle_capacity", label: "\u7a7a\u95f2\uff08\u5206\u949f\uff09", metric: "idle_capacity"},
    {key: "overload_quantity", label: "\u8d85\u8f7d\uff08\u5206\u949f\uff09", metric: "overload_quantity"},
    {key: "utilization", label: "\u5229\u7528\u7387", metric: "utilization"},
  ];
  const timeColumns = capacityColumns.map((column) => column.key === "workcenter" ? {key: "time_unit", label: "\u65f6\u95f4\u5355\u5143"} : column);
  const hotspotColumns = [{key: "time_unit", label: "\u65f6\u95f4\u5355\u5143"}, ...capacityColumns];
  const auditColumns = [
    {key: "material", label: "\u76ee\u6807\u6750\u6599"},
    {value: (row) => row.workcenter ?? row.product ?? row.property_scope ?? row.resource ?? "\u603b\u4f53", label: "\u4f5c\u7528\u5bf9\u8c61"},
    {key: "gock_material_value", label: "\u5185\u6838\u76ee\u6807\u6750\u6599\u503c"},
    {key: "weight", label: "\u6743\u91cd"},
    {key: "weighted_contribution", label: "\u52a0\u6743\u8d21\u732e"},
    {value: auditReference, label: "\u4e1a\u52a1\u89e3\u91ca\u503c"},
    {value: auditMode, label: "\u6838\u9a8c\u65b9\u5f0f"},
    {value: auditStatus, label: "\u5ba1\u8ba1\u72b6\u6001"},
  ];
  const blocks = [
    analysisDisclosure("\u5de5\u4f5c\u4e2d\u5fc3\u7ea7\u4ea7\u80fd", "\u4e0e workload / idletime / waittime.by_workcenter.* \u7c92\u5ea6\u4e00\u81f4", detailTable(capacityColumns, workcenters), true),
    analysisDisclosure("\u65f6\u95f4\u5355\u5143\u7ea7\u4ea7\u80fd", "\u6309\u8ba1\u5212\u65f6\u95f4\u8f74\u5c55\u5f00", detailTable(timeColumns, timeUnits)),
    analysisDisclosure("\u4ea7\u80fd\u70ed\u70b9\u5355\u5143", "\u5de5\u4f5c\u4e2d\u5fc3 x \u65f6\u95f4\u5355\u5143", detailTable(hotspotColumns, hotspots)),
    analysisDisclosure("\u76ee\u6807\u6750\u6599\u5ba1\u8ba1", "\u53ef\u91cd\u5efa\u6750\u6599\u4e25\u683c\u6838\u9a8c\uff1b\u5185\u6838\u6750\u6599\u4ec5\u4f5c\u89e3\u91ca\u6027\u5bf9\u7167", detailTable(auditColumns, audit)),
  ];
  if (sharedRows.length) blocks.push(analysisDisclosure("\u5171\u4eab\u8d44\u6e90\u660e\u7ec6", "\u6309\u5171\u4eab\u8d44\u6e90\u7ea6\u675f\u5bf9\u8c61\u5c55\u5f00", detailTable([
    {key: "resource", label: "\u5171\u4eab\u8d44\u6e90"},
    {key: "available_capacity", label: "\u53ef\u7528\u4ea7\u80fd\uff08\u5206\u949f\uff09", metric: "available_capacity"},
    {key: "processing_load", label: "\u52a0\u5de5\u8d1f\u8377\uff08\u5206\u949f\uff09", metric: "processing_load"},
    {key: "violation_quantity", label: "\u51b2\u7a81\u91cf\uff08\u5206\u949f\uff09", metric: "overload_quantity"},
    {key: "utilization", label: "\u5229\u7528\u7387", metric: "utilization"},
  ], sharedRows)));
  if (windowRules.length) blocks.push(analysisDisclosure("\u65f6\u95f4\u7a97\u53e3\u6570\u91cf\u7ea6\u675f", "\u6309\u89c4\u5219\u3001\u5de5\u4f5c\u4e2d\u5fc3\u548c\u8fde\u7eed\u65f6\u95f4\u5355\u5143\u5c55\u5f00", detailTable([
    {key: "name", label: "\u89c4\u5219"},
    {key: "workcenter", label: "\u5de5\u4f5c\u4e2d\u5fc3"},
    {value: (row) => (row.time_units || []).join("\u3001"), label: "\u65f6\u95f4\u5355\u5143"},
    {key: "actual_quantity", label: "\u5b9e\u9645\u6570\u91cf"},
    {key: "lower", label: "\u4e0b\u9650"},
    {key: "upper", label: "\u4e0a\u9650"},
    {value: (row) => row.passed ? "\u901a\u8fc7" : "\u672a\u901a\u8fc7", label: "\u72b6\u6001"},
  ], windowRules)));
  return `<div class="analysis-detail-stack">${blocks.join("")}</div>`;
}

function schedulingAnalysisDetail(result) {
  const changeovers = result?.production_analysis?.changeovers || {};
  const directions = changeovers.directions || [];
  const audit = Object.entries(changeovers.objective_material_audit || {}).map(([material, item]) => ({material, ...item}));
  if (!directions.length && !audit.length) return `<div class="analysis-empty">\u5f53\u524d\u8fd0\u884c\u672a\u8fd4\u56de\u5207\u6362\u7c92\u5ea6\u660e\u7ec6</div>`;
  return `<div class="analysis-detail-stack">${analysisDisclosure("\u5207\u6362\u65b9\u5411\u660e\u7ec6", "\u4e0e sequence / circular \u7ea6\u675f\u65b9\u5411\u4e00\u81f4", detailTable([
    {value: (row) => row.direction === "sequence" ? "\u5e8f\u5217\u5207\u6362" : "\u5faa\u73af\u5207\u6362", label: "\u5207\u6362\u65b9\u5411"},
    {key: "property", label: "\u4e1a\u52a1\u5c5e\u6027"},
    {key: "material", label: "\u76ee\u6807\u6750\u6599"},
    {key: "changes", label: "\u603b\u5207\u6362\u6b21\u6570"},
    {key: "product_to_product_changes", label: "\u5236\u54c1\u95f4\u5207\u6362"},
    {key: "empty_transitions", label: "\u7a7a\u72b6\u6001\u5207\u6362"},
    {key: "objective_units", label: "\u76ee\u6807\u5355\u4f4d"},
    {key: "forbidden_violation_count", label: "\u7981\u6b62\u5207\u6362\u8fdd\u53cd"},
  ], directions), true)}${analysisDisclosure("\u5207\u6362\u76ee\u6807\u6750\u6599\u5ba1\u8ba1", "\u6309\u5c5e\u6027\u4e0e\u76ee\u6807\u6750\u6599\u9010\u9879\u6838\u5bf9", detailTable([
    {key: "material", label: "\u76ee\u6807\u6750\u6599"},
    {value: (row) => row.direction === "sequence" ? "\u5e8f\u5217\u5207\u6362" : "\u5faa\u73af\u5207\u6362", label: "\u5207\u6362\u65b9\u5411"},
    {key: "property", label: "\u4e1a\u52a1\u5c5e\u6027"},
    {key: "observed_objective_units", label: "\u7ed3\u679c\u7edf\u8ba1\u5355\u4f4d"},
    {key: "gock_material_value", label: "\u5185\u6838\u76ee\u6807\u6750\u6599\u503c"},
    {key: "weight", label: "\u6743\u91cd"},
    {key: "weighted_contribution", label: "\u52a0\u6743\u8d21\u732e"},
    {value: auditStatus, label: "\u5ba1\u8ba1\u72b6\u6001"},
  ], audit))}</div>`;
}

function analysisDetail(result) {
  return isPlanningScenario() ? planningAnalysisDetail(result) : schedulingAnalysisDetail(result);
}

function runConfig(mode) {
  const overrides = mode === "baseline" ? currentOverrides("baseline") : currentOverrides("adjusted");
  const title = mode === "baseline" ? "基线方案 A" : "调整方案 B";
  const objectives = supportedObjectives();
  const objectiveRows = objectives.map((entry) => `<div class="config-item"><span>${esc(entry.name)}</span><strong>${esc(formatValue(overrides.objective?.[entry.key]))}</strong></div>`).join("");
  const solverTime = overrides.solver_time_limit ?? control("solver_time_limit")?.fixed ?? control("solver_time_limit")?.default ?? "—";
  const solverThreads = overrides.solver_threads ?? control("solver_threads")?.fixed ?? control("solver_threads")?.default ?? "—";
  const policyNote = state.controlPolicy
    ? `当前 ${esc(state.controlPolicy.profile?.label || "授权")}：求解时限上限 ${esc(control("solver_time_limit")?.max ?? "固定")} 秒，线程上限 ${esc(control("solver_threads")?.max ?? "固定")}。`
    : esc(state.policyError || "正在读取当前场景与授权等级的运行限制。");
  const adjustedBlocked = mode === "adjusted" && state.baseline?.status !== "ok";
  return `<article class="panel run-config"><h3>${title}</h3><p class="semantic-note">${policyNote}</p><div class="config-list">${objectiveRows || `<div class="config-item"><span>目标策略</span><strong>沿用场景配置</strong></div>`}<div class="config-item"><span>求解时限</span><strong>${solverTime} 秒</strong></div><div class="config-item"><span>求解线程</span><strong>${solverThreads}</strong></div><div class="config-item"><span>执行并发数</span><strong>${esc(control("max_workers")?.fixed ?? 2)} · 系统固定</strong></div><div class="config-item"><span>数据写回</span><strong>关闭 · 只读实验</strong></div></div><button class="primary-button" type="button" data-run="${mode}" ${!state.apiAvailable || !state.controlPolicy || state.loading || adjustedBlocked ? "disabled" : ""}>${state.loading === mode ? "正在运行…" : mode === "baseline" ? "运行基线方案" : "应用调整并重解算"}</button></article>`;
}

function resultPanel(mode) {
  const result = state[mode];
  if (state.loading === mode) return `<article class="panel run-placeholder"><div><div class="pulse"></div><h3>真实求解正在进行</h3><p>本地 API 正在执行数据获取、约束解析、求解、方案选择、结果分析${isPlanningScenario() ? "与影响分析" : ""}。</p></div></article>`;
  if (!result) {
    const baselineReady = mode === "adjusted" && state.baseline?.status === "ok";
    const waitingTitle = baselineReady ? "基线已完成，等待调整后重解算" : "等待运行";
    const waitingText = baselineReady
      ? "调整目标权重或运行参数后，点击“应用调整并重解算”，这里将展示方案 B 与基线 A 的同口径结果。"
      : "运行后将在这里显示真实指标；右侧保留标准动作与运行证据。";
    return `<article class="panel run-placeholder"><div><h3>${state.apiAvailable ? waitingTitle : "求解服务未连接"}</h3><p>${state.apiAvailable ? waitingText : "请从项目根目录启动 python3 web_cockpit/demo_console_api.py。静态数据与关系仍可浏览。"}</p></div></article>`;
  }
  return `<article class="panel"><div class="panel-header"><h3>${mode === "baseline" ? "基线结果 A" : "调整结果 B"}</h3><span class="status-pill ${result.status === "ok" ? "" : "off"}">${result.status === "ok" ? "运行完成" : "运行异常"}</span></div><div class="panel-body">${metricCards(result)}</div></article>`;
}

function resultPanelDetailed(mode) {
  const result = state[mode];
  if (state.loading === mode || !result) return resultPanel(mode);
  return `<article class="panel result-panel"><div class="panel-header"><div><h3>${mode === "baseline" ? "\u57fa\u7ebf\u7ed3\u679c A" : "\u8c03\u6574\u7ed3\u679c B"}</h3><small class="panel-scope">\u603b\u4f53\u5224\u65ad + \u7ea6\u675f\u7c92\u5ea6\u660e\u7ec6</small></div><span class="status-pill ${result.status === "ok" ? "" : "off"}">${result.status === "ok" ? "\u8fd0\u884c\u5b8c\u6210" : "\u8fd0\u884c\u5f02\u5e38"}</span></div><div class="panel-body"><div class="analysis-layer-heading"><strong>\u603b\u4f53\u6307\u6807</strong><span>\u7528\u4e8e\u5feb\u901f\u5224\u65ad\u65b9\u6848\u72b6\u6001</span></div>${metricCards(result)}<div class="analysis-layer-heading detail"><strong>\u7ea6\u675f\u7c92\u5ea6\u660e\u7ec6</strong><span>\u5b9a\u4f4d\u5de5\u4f5c\u4e2d\u5fc3\u3001\u65f6\u95f4\u5355\u5143\u3001\u5207\u6362\u65b9\u5411\u548c\u76ee\u6807\u6750\u6599</span></div>${analysisDetail(result)}</div></article>`;
}

function renderRun(mode) {
  const isBaseline = mode === "baseline";
  return `${sectionHeading(isBaseline ? "运行原始配置，建立比较基准" : "改变目标权重，重新求解", isBaseline ? "基线不是预设结论，而是 A/B 对比中可复核的第一组真实结果。" : "只改变明确展示的目标材料，保持数据和约束边界不变，观察结果趋势。")}
    ${!isBaseline ? objectivePanel() : ""}
    <div class="run-board">${runConfig(mode)}${resultPanelDetailed(mode)}</div>`;
}

function compareRows() {
  if (!state.baseline || !state.adjusted) return `<div class="empty-state"><strong>需要两组运行结果</strong><p>先完成基线 A 和调整 B，系统才会计算同口径差异。</p></div>`;
  const a = resultMetricMap(state.baseline);
  const b = resultMetricMap(state.adjusted);
  return `<div class="compare-list">${scenario().metric_order.map((key) => {
    const av = number(a[key]); const bv = number(b[key]);
    const [label] = METRICS[key] || [key];
    const scale = Math.max(Math.abs(av || 0), Math.abs(bv || 0), 1);
    const delta = av === null || bv === null ? null : bv - av;
    const deltaClass = delta === null || Math.abs(delta) < 1e-9 ? "flat" : delta > 0 ? "up" : "down";
    const unit = (METRICS[key] || ["", ""])[1];
    return `<div class="compare-row"><div class="compare-name"><strong>${esc(label)}</strong><small>${esc(formatMetricValue(av, key))} → ${esc(formatMetricValue(bv, key))}${unit ? ` ${esc(unit)}` : ""}</small></div><div class="bar-pair"><div class="bar-track"><div class="bar-fill a" style="width:${Math.max(2, Math.abs(av || 0) / scale * 100)}%"></div></div><div class="bar-track"><div class="bar-fill b" style="width:${Math.max(2, Math.abs(bv || 0) / scale * 100)}%"></div></div></div><div class="delta ${deltaClass}">${delta === null ? "—" : `${delta > 0 ? "+" : ""}${formatMetricValue(delta, key)}`}</div></div>`;
  }).join("")}</div>`;
}

function granularCompare() {
  if (!state.baseline || !state.adjusted) return "";
  if (isPlanningScenario()) {
    const aRows = state.baseline.production_analysis?.planning?.capacity_profile?.by_workcenter || [];
    const bRows = state.adjusted.production_analysis?.planning?.capacity_profile?.by_workcenter || [];
    const aMap = new Map(aRows.map((row) => [String(row.workcenter), row]));
    const bMap = new Map(bRows.map((row) => [String(row.workcenter), row]));
    const rows = [...new Set([...aMap.keys(), ...bMap.keys()])].map((workcenter) => {
      const a = aMap.get(workcenter) || {};
      const b = bMap.get(workcenter) || {};
      return {
        workcenter,
        a_processing: a.processing_load,
        b_processing: b.processing_load,
        delta_processing: number(b.processing_load) !== null && number(a.processing_load) !== null ? b.processing_load - a.processing_load : null,
        a_utilization: a.utilization,
        b_utilization: b.utilization,
        a_idle: a.idle_capacity,
        b_idle: b.idle_capacity,
        a_overload: a.overload_quantity,
        b_overload: b.overload_quantity,
      };
    });
    return analysisDisclosure("\u5de5\u4f5c\u4e2d\u5fc3\u7ea7 A/B \u5bf9\u6bd4", "\u4e0e\u4ea7\u80fd\u7ea6\u675f\u4f5c\u7528\u5bf9\u8c61\u4fdd\u6301\u4e00\u81f4", detailTable([
      {key: "workcenter", label: "\u5de5\u4f5c\u4e2d\u5fc3"},
      {key: "a_processing", label: "A \u52a0\u5de5\u8d1f\u8377\uff08\u5206\u949f\uff09", metric: "processing_load"},
      {key: "b_processing", label: "B \u52a0\u5de5\u8d1f\u8377\uff08\u5206\u949f\uff09", metric: "processing_load"},
      {key: "delta_processing", label: "\u8d1f\u8377\u53d8\u5316\uff08\u5206\u949f\uff09", metric: "processing_load"},
      {key: "a_utilization", label: "A \u5229\u7528\u7387", metric: "utilization"},
      {key: "b_utilization", label: "B \u5229\u7528\u7387", metric: "utilization"},
      {key: "a_idle", label: "A \u7a7a\u95f2\uff08\u5206\u949f\uff09", metric: "idle_capacity"},
      {key: "b_idle", label: "B \u7a7a\u95f2\uff08\u5206\u949f\uff09", metric: "idle_capacity"},
      {key: "a_overload", label: "A \u8d85\u8f7d\uff08\u5206\u949f\uff09", metric: "overload_quantity"},
      {key: "b_overload", label: "B \u8d85\u8f7d\uff08\u5206\u949f\uff09", metric: "overload_quantity"},
    ], rows), true);
  }
  const aRows = state.baseline.production_analysis?.changeovers?.directions || [];
  const bRows = state.adjusted.production_analysis?.changeovers?.directions || [];
  const aMap = new Map(aRows.map((row) => [row.direction, row]));
  const bMap = new Map(bRows.map((row) => [row.direction, row]));
  const rows = [...new Set([...aMap.keys(), ...bMap.keys()])].map((direction) => {
    const a = aMap.get(direction) || {};
    const b = bMap.get(direction) || {};
    return {
      direction: direction === "sequence" ? "\u5e8f\u5217\u5207\u6362" : "\u5faa\u73af\u5207\u6362",
      property: b.property ?? a.property,
      material: b.material ?? a.material,
      a_changes: a.changes,
      b_changes: b.changes,
      delta_changes: number(b.changes) !== null && number(a.changes) !== null ? b.changes - a.changes : null,
      a_units: a.objective_units,
      b_units: b.objective_units,
    };
  });
  return analysisDisclosure("\u5207\u6362\u65b9\u5411\u7ea7 A/B \u5bf9\u6bd4", "\u4e0e sequence / circular \u7ea6\u675f\u65b9\u5411\u4fdd\u6301\u4e00\u81f4", detailTable([
    {key: "direction", label: "\u5207\u6362\u65b9\u5411"},
    {key: "property", label: "\u4e1a\u52a1\u5c5e\u6027"},
    {key: "material", label: "\u76ee\u6807\u6750\u6599"},
    {key: "a_changes", label: "A \u5207\u6362\u6b21\u6570"},
    {key: "b_changes", label: "B \u5207\u6362\u6b21\u6570"},
    {key: "delta_changes", label: "\u6b21\u6570\u53d8\u5316"},
    {key: "a_units", label: "A \u76ee\u6807\u5355\u4f4d"},
    {key: "b_units", label: "B \u76ee\u6807\u5355\u4f4d"},
  ], rows), true);
}

function renderCompareDetailed() {
  const item = scenario();
  return `${sectionHeading("\u540c\u53e3\u5f84\u6bd4\u8f83\u7ed3\u679c\uff0c\u518d\u89e3\u91ca\u8054\u52a8", "\u603b\u4f53\u6307\u6807\u5224\u65ad\u8d8b\u52bf\uff0c\u7ec6\u8282\u6307\u6807\u5b9a\u4f4d\u7ea6\u675f\u4f5c\u7528\u5bf9\u8c61\u3002")}
    <article class="panel"><div class="panel-header"><div><h3>A/B \u6307\u6807\u53d8\u5316</h3><small class="panel-scope">\u5148\u770b\u603b\u4f53\u8d8b\u52bf\uff0c\u518d\u4e0b\u94bb\u5230\u7ea6\u675f\u4f5c\u7528\u5bf9\u8c61</small></div><div class="compare-legend"><span><i class="legend-dot a"></i>\u57fa\u7ebf A</span><span><i class="legend-dot b"></i>\u8c03\u6574 B</span></div></div><div class="panel-body"><div class="analysis-layer-heading"><strong>\u603b\u4f53\u5bf9\u6bd4</strong><span>\u540c\u53e3\u5f84\u5173\u952e\u6307\u6807</span></div>${compareRows()}<div class="analysis-layer-heading detail"><strong>\u7ec6\u8282\u5bf9\u6bd4</strong><span>\u4e0e\u7ea6\u675f\u5143\u7d20\u4fdd\u6301\u540c\u4e00\u7c92\u5ea6</span></div>${granularCompare()}</div></article>
    <article class="panel" style="margin-top:16px"><div class="panel-header"><h3>${isPlanningScenario(item) ? "MPS \u8ba1\u5212\u8054\u52a8\u94fe" : "\u5c40\u90e8\u6392\u7a0b\u53cd\u9988\u94fe"}</h3><span class="count-badge">${isPlanningScenario(item) ? "\u6574\u4f53\u63a7\u5236 \u00b7 \u5c40\u90e8\u6267\u884c" : "\u4fdd\u6301\u5c40\u90e8\u8fb9\u754c"}</span></div><div class="panel-body"><div class="linkage-flow">${item.linkage.map((step) => `<div class="linkage-step"><strong>${esc(step.name)}</strong><small>${esc(step.detail)}</small></div>`).join("")}</div></div></article>`;
}

function renderCompare() {
  const item = scenario();
  return `${sectionHeading("同口径比较结果，再解释联动", "比较只说明发生了什么；联动链说明变化如何回到下一轮决策。")}
    <article class="panel"><div class="panel-header"><h3>A/B 指标变化</h3><div class="compare-legend"><span><i class="legend-dot a"></i>基线 A</span><span><i class="legend-dot b"></i>调整 B</span></div></div><div class="panel-body">${compareRows()}</div></article>
    <article class="panel" style="margin-top:16px"><div class="panel-header"><h3>${isPlanningScenario(item) ? "MPS 计划联动链" : "局部排程反馈链"}</h3><span class="count-badge">${isPlanningScenario(item) ? "整体控制 · 局部执行" : "保持局部边界"}</span></div><div class="panel-body"><div class="linkage-flow">${item.linkage.map((step) => `<div class="linkage-step"><strong>${esc(step.name)}</strong><small>${esc(step.detail)}</small></div>`).join("")}</div></div></article>`;
}

function renderLesson() {
  const renderers = {scene: renderScene, data: renderData, constraints: renderConstraints, baseline: () => renderRun("baseline"), adjust: () => renderRun("adjusted"), compare: renderCompareDetailed};
  $("#lessonContent").innerHTML = renderers[state.lesson]();
  document.querySelectorAll("[data-jump]").forEach((button) => button.addEventListener("click", () => setLesson(button.dataset.jump)));
  document.querySelectorAll("[data-table]").forEach((button) => button.addEventListener("click", () => {
    state.table = button.dataset.table;
    state.tableOffset = 0;
    state.tableError = null;
    renderLesson();
  }));
  document.querySelectorAll("[data-table-offset]").forEach((button) => button.addEventListener("click", () => {
    state.tableOffset = Number(button.dataset.tableOffset);
    state.tableError = null;
    renderLesson();
  }));
  document.querySelectorAll("[data-objective]").forEach((input) => input.addEventListener("input", () => {
    const values = state.adjustments[scenario().id] || {};
    values[input.dataset.objective] = input.value;
    state.adjustments[scenario().id] = values;
  }));
  document.querySelectorAll("[data-run]").forEach((button) => button.addEventListener("click", () => runScenario(button.dataset.run)));
  bindFieldHelp();
  void loadCurrentTablePage();
}

function renderEvidence() {
  const result = state.evidence;
  const title = $("#evidenceTitle");
  const badge = $("#evidenceBadge");
  if (!result) {
    title.textContent = "尚未运行";
    badge.textContent = "WAITING";
    badge.className = "evidence-badge";
    $("#evidenceBody").innerHTML = `<div class="empty-state compact"><strong>先运行基线方案</strong><p>这里将显示标准动作、运行时间、求解摘要、联动信号和原始证据入口。</p></div>`;
    return;
  }
  title.textContent = result.dataset?.dataset || scenario().dataset;
  badge.textContent = result.status === "ok" ? "VERIFIED" : "ERROR";
  badge.className = `evidence-badge ${result.status === "ok" ? "ok" : "error"}`;
  const events = result.action_events || [];
  const linkage = result.production_analysis?.planning_system || {};
  const runtimeMessage = result.error || summarizeErrors(result.errors) || summarizeStderr(result.stderr);
  $("#evidenceBody").innerHTML = `
    <section class="evidence-section"><h3>运行摘要</h3><div class="evidence-list">
      <div class="evidence-item"><i></i><span>耗时 ${esc(formatValue(result.elapsed_seconds))} 秒</span></div>
      <div class="evidence-item"><i></i><span>候选方案 ${esc(result.solution_count ?? "—")}</span></div>
      <div class="evidence-item"><i></i><span>请求 ${esc(result.request_id || "本地独立运行")}</span></div>
      ${linkage.bias_count !== undefined ? `<div class="evidence-item"><i></i><span>PlanBias ${esc(linkage.bias_count)} · PlanSignal ${esc(linkage.signal_count)}</span></div>` : ""}
    </div></section>
    <section class="evidence-section"><h3>标准动作轨迹</h3><div class="evidence-list">${events.map((event) => `<div class="evidence-item"><i></i><span>${esc(event.action)} · ${esc(event.status)} · ${esc(event.at)}s</span></div>`).join("") || '<div class="evidence-item"><i></i><span>未返回动作事件</span></div>'}</div></section>
    ${runtimeMessage ? `<section class="evidence-section"><h3>运行提示</h3><div class="runtime-message">${esc(runtimeMessage)}</div></section>` : ""}
    <section class="evidence-section"><h3>配置与证据</h3><pre class="evidence-code">${esc(JSON.stringify({applied_overrides: result.applied_overrides, best_solution: result.best_solution, production_analysis: result.production_analysis, errors: result.errors}, null, 2))}</pre></section>`;
}

function summarizeStderr(stderr) {
  if (!stderr) return "";
  const marker = "GOCKRuntimeAuthorizationError:";
  const tail = String(stderr).includes(marker) ? String(stderr).split(marker).pop() : String(stderr);
  return tail
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith("底层提示："))
    .slice(0, 3)
    .join(" ");
}

function summarizeErrors(errors) {
  if (!Array.isArray(errors)) return errors ? String(errors) : "";
  return errors
    .map((entry) => {
      if (typeof entry === "string") return entry;
      if (!entry || typeof entry !== "object") return String(entry || "");
      const message = entry.error || entry.message || entry.detail || "运行异常";
      return entry.action ? entry.action + "：" + message : String(message);
    })
    .filter(Boolean)
    .join("；");
}

async function runScenario(mode) {
  if (!state.apiAvailable || !state.controlPolicy || state.loading) return;
  if (mode === "adjusted" && state.baseline?.status !== "ok") {
    toast("请先完成一次成功的基线求解");
    return;
  }
  state.loading = mode;
  renderLesson();
  try {
    const response = await fetch("/api/demo-console/run", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({dataset: scenario().dataset, overrides: currentOverrides(mode)})});
    const result = await readJson(response, "运行接口");
    state[mode] = result;
    state.evidence = result;
    if (result.status === "ok" && window.innerWidth > 1020) {
      document.body.classList.remove("evidence-collapsed");
      $("#evidenceToggle").setAttribute("aria-expanded", "true");
    }
    if (result.status === "ok" && result.planning_result) state.planningResult = result.planning_result;
    const runtimeMessage = result.error || summarizeErrors(result.errors) || summarizeStderr(result.stderr);
    toast(result.status === "ok" ? `${mode === "baseline" ? "基线 A" : "调整 B"} 已完成真实求解` : `运行返回异常：${runtimeMessage || "请查看证据抽屉"}`);
  } catch (error) {
    state[mode] = {status: "error", errors: [String(error.message || error)]};
    state.evidence = state[mode];
    toast(String(error.message || error));
  } finally {
    state.loading = null;
    renderLesson();
    renderEvidence();
  }
}

async function detectApi() {
  try {
    const response = await fetch("/api/health", {cache: "no-store"});
    const payload = await readJson(response, "健康检查");
    state.apiAvailable = response.ok && payload.status === "ok";
  } catch { state.apiAvailable = false; }
  const node = $("#apiState");
  node.className = `api-state ${state.apiAvailable ? "online" : "offline"}`;
  node.innerHTML = `<i></i>${state.apiAvailable ? "求解服务已连接" : "求解服务未连接"}`;
  renderLesson();
}

async function loadControlPolicy() {
  if (!state.apiAvailable) return;
  const dataset = scenario().dataset;
  state.policyLoading = dataset;
  state.policyError = null;
  try {
    const response = await fetch(`/api/demo-console/config-schema?dataset=${encodeURIComponent(dataset)}`, {cache: "no-store"});
    const payload = await readJson(response, "运行策略");
    if (!response.ok || payload.status !== "ok") throw new Error(payload.error || "运行策略加载失败");
    if (scenario().dataset === dataset) state.controlPolicy = payload.control_policy;
  } catch (error) {
    if (scenario().dataset === dataset) {
      state.controlPolicy = null;
      state.policyError = String(error.message || error);
    }
  } finally {
    if (state.policyLoading === dataset) state.policyLoading = null;
    renderLesson();
  }
}

function render() {
  renderScenarioSwitch();
  renderLessonNav();
  renderBanner();
  renderLesson();
  renderEvidence();
}

async function init() {
  const evidenceExpanded = !document.body.classList.contains("evidence-collapsed");
  $("#evidenceToggle").setAttribute("aria-expanded", String(evidenceExpanded));
  $("#lessonToggle").setAttribute("aria-expanded", String(!document.body.classList.contains("lesson-collapsed")));
  if (window.matchMedia("(max-width: 1020px)").matches) {
    document.body.classList.add("evidence-collapsed");
    $("#evidenceToggle").setAttribute("aria-expanded", "false");
  }
  try {
    const response = await fetch(`${window.DW_ASSET_BASE || ""}data/catalog.json`, {cache: "no-store"});
    state.catalog = await readJson(response, "场景目录");
    render();
    await detectApi();
    await loadControlPolicy();
  } catch (error) {
    $("#lessonContent").innerHTML = `<div class="empty-state"><strong>场景目录加载失败</strong><p>${esc(error.message || error)}</p></div>`;
  }
}

function toggleEvidence() {
  document.body.classList.toggle("evidence-collapsed");
  const expanded = !document.body.classList.contains("evidence-collapsed");
  $("#evidenceToggle").setAttribute("aria-expanded", String(expanded));
}

function toggleLesson() {
  document.body.classList.toggle("lesson-collapsed");
  const expanded = !document.body.classList.contains("lesson-collapsed");
  $("#lessonToggle").setAttribute("aria-expanded", String(expanded));
}

$("#lessonToggle").addEventListener("click", toggleLesson);
$("#evidenceToggle").addEventListener("click", toggleEvidence);
$("#evidenceClose").addEventListener("click", toggleEvidence);
window.addEventListener("resize", hideFieldTooltip);
document.addEventListener("scroll", hideFieldTooltip, true);

init();
