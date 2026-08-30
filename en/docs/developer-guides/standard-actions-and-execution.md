# Standard Actions and Execution Orchestration

## 1. Purpose

DecisioCore divides production decisions into stable standard actions. The capability registry selects a concrete implementation for each action, allowing business processes, data integration, model capabilities, and solving implementations to evolve separately.

```text
Business input -> standardized data acquisition -> constraint parsing
-> objective construction -> candidate generation -> selection
-> result evaluation -> dispatch
```

Standard actions define what to do; capability handlers define how. Orchestration does not bind directly to business algorithms.

## 2. Core Runtime Objects

### 2.1 DecisionContext

| Field | Purpose | Write rule |
|---|---|---|
| `request_id` | request trace ID | generated or provided at creation |
| `inputs` | raw input and runtime configuration | input area; avoid arbitrary mutation |
| `derived` | reusable intermediate results | contracts, engines, and analysis reports |
| `constraints` | parsed constraints | structural and operational rule constraints |
| `objective` | current objective expression | written by objective or production capability |
| `solutions` | candidate list | appended by generation actions |
| `best_solution` | selected candidate | written by selection actions |
| `disturbances` | disturbance events | reserved for disturbance capabilities; standard detection is not yet available |
| `metadata` | audit, rules, and runtime metadata | do not store large business results |
| `history` | human-readable action history | appended automatically |

The executor clones context. Enable `deep_clone` when nested objects require isolation; normal processes use a lightweight clone.

### 2.2 ActionResult

Handlers return `DecisionContext` or `ActionResult`; a context is normalized to success.

| Status | Meaning | Example |
|---|---|---|
| `ok` | completed | data loaded, solution generated |
| `skipped` | condition absent but not a failure | no result file, so dispatch is skipped |
| `failed` | failed | contract error, solve failure, authorization error |

Expected failures should not escape as unhandled exceptions:

```python
from standard_action_api import ActionResult
return ActionResult.failed(ctx, "delivery-date field is missing")
```

## 3. Standard-Action Contracts

The machine-readable form is `DecisioCore/action_contracts.yaml`.

| Action | Purpose | Main input | Main output | Status |
|---|---|---|---|---|
| `data_acquisition` | acquire and normalize data | source, source type, validation settings | `derived.business_data`, interface metadata | available |
| `constraint_parsing` | parse constraints and prepare the engine | business data, `engine_type`, constraint settings | production engine, constraints, rule-bridge metadata | available |
| `objective_construction` | construct governed objectives | objective terms, directions, weights, or production objectives | structured objectives, original weights, governed weights | available |
| `solution_generation` | generate candidates | prepared production engine and solver settings | plan result and candidates | available |
| `solution_selection` | select a candidate | candidate list | `best_solution` | available |
| `solution_evaluation` | evaluate business results | plan result and business data | production analysis | available |
| `execution_dispatch` | dispatch results | optional separate result file | dispatch metadata | available; skipped when unconfigured |
| `disturbance_detection` | detect disturbances | events or business-state changes | disturbance list | not yet available |
| `impact_analysis` | analyze impacts | rule, consensus, or planning reports | operational or planning-linkage analysis | available |
| `local_adjustment` | apply local adjustments | local rules, consensus, and business adjustments | solver-independent local constraints | available |
| `collaborative_reconstruction` | reconstruct a coordinated candidate | local decisions or reconstruction input | coordinated candidates | not yet available |

Structural constraints such as capacity, calendars, shifts, processes, materials, kitting, and inventory should enter through standardized business data. Explicit configuration is for changeover strategies, local limits, and other operational rules.

## 4. Action Lifecycle

Every action follows the same lifecycle:

1. Clone the input context.
2. Run `pre_check`.
3. Resolve the handler through the capability registry.
4. Invoke the handler and normalize its return value.
5. Record the selected capability version and result status.
6. Write duration, action history, and audit records.
7. Return a success, skipped, or failed result to the executor.

Action classes must invoke implementations through `CapabilityRegistry.invoke` rather than hard-code industry or solving logic. This keeps orchestration stable while implementations evolve independently.

## 5. Pipeline

Pipeline is suitable for planning, scheduling, and data acceptance with a clear sequence.

```python
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine
from capabilities.data_acquisition import register_business_data_acquisition
from capabilities.production import register_production_capabilities

engine, cap_reg, _action_reg, _auditor = create_standard_engine()
register_business_data_acquisition(cap_reg)
register_production_capabilities(cap_reg)

ctx = DecisionContext()
ctx.inputs["data_acquisition"] = {
    "source": "DataSets/InjectionMoldingWorkshop/data.db",
    "source_type": "sqlite", "validate": True,
}
ctx.inputs["production"] = {
    "engine_type": "circular_sequence",
    "scheduling": {
        "constraints": {"enable_capacity_cons": True, "enable_demand_cons": True},
        "objective": {"color": 0.1, "capacity": 1},
        "solver": {"threads": 2, "time_limit": 60},
    },
}
result = engine.execute_pipeline([
    StandardActionType.DATA_ACQUISITION,
    StandardActionType.CONSTRAINT_PARSING,
    StandardActionType.SOLUTION_GENERATION,
    StandardActionType.SOLUTION_SELECTION,
    StandardActionType.SOLUTION_EVALUATION,
], ctx)
```

At minimum, verify the data, selected solution, analysis, and error state:

```python
assert result.derived.get("business_data") is not None
assert result.best_solution is not None
assert result.derived.get("production_analysis") is not None
assert not result.metadata.get("errors")
```

## 6. DAG

A directed acyclic graph supports parallel branches with explicit downstream dependencies.

```python
dag_spec = {
    "load": {"action": "data_acquisition", "depends_on": []},
    "constraints": {"action": "constraint_parsing", "depends_on": ["load"]},
    "objectives": {"action": "objective_construction", "depends_on": ["load"]},
    "solve": {"action": "solution_generation", "depends_on": ["constraints", "objectives"]},
}
result = engine.execute_dag(dag_spec, ctx)
```

The executor rejects missing dependencies, actions, and cycles, and records mode and merge sources in metadata. Parallel branches should write distinct context keys.

## 7. FSM

A finite state machine supports event-driven transitions and bounded loops. It can orchestrate available impact-analysis and local-adjustment capabilities. Do not assume the planned standard disturbance-detection action is available.

```python
fsm_spec = {
    "monitoring": [(lambda c: bool(c.disturbances), "analyzing", [StandardActionType.IMPACT_ANALYSIS])],
    "analyzing": [(lambda c: bool(c.derived.get("marginal_control")), "adjusting", [StandardActionType.LOCAL_ADJUSTMENT])],
    "adjusting": [(lambda _c: True, "closed", None)],
}
result = engine.execute_fsm(fsm_spec, "monitoring", ctx, max_steps=10)
```

Predicate errors enter `metadata.errors`; `max_steps` bounds self-loops.

## 8. Observability and Audit

```python
engine.on_action_start = lambda action, _ctx: print("start", action)
engine.on_action_end = lambda action, result: print("end", action, result.status)
engine.on_action_error = lambda action, result: print("error", action, result.error)
```

After every standard action, the framework writes:

- `metadata.action_history`: action, version, duration, status, and error details.
- `metadata.capability_history`: the implementation and version actually selected for each action.
- `Auditor.records`: request ID, action, version, duration, status, and timestamp.

These records support process review, implementation verification, and audit evidence respectively. Keep full business results out of audit records.

## 9. Dispatch and Safety

`execution_dispatch` persists only to an explicitly configured separate result file; it does not write back to the standardized business database by default.

```yaml
production:
  dispatch:
    result_file: "run_artifacts/selected_plan.json"
```

Reject configurations that write to `data.db`, handlers that modify input databases directly, and recipes containing issuer keys, customer license files, or local hardware identifiers.

## 10. Regression Checks

Validate changes in an independent commercial-release copy with matching platform, Python, runtime components, and authorization:

```bash
python3 -m compileall -q DecisioCore web_cockpit
python3 web_cockpit/demo_console_api.py --host 127.0.0.1 --port 8765
```

When production-action mappings change, run the related planning and scheduling recipes and compare action history, candidates, selected solution, and analysis semantics before deploying to the target commercial environment.
