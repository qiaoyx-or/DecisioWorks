# Standard Actions and Execution Orchestration

Applies to version 1.4.0. Follow the environment setup in the [Developer Guide](README.md), run from the product root, and configure `PYTHONPATH`. The examples import `toolkit`, which requires matching runtime components and a valid license.

## 1. Purpose

DecisioCore divides production decisions into stable standard actions. The capability registry selects a concrete implementation for each action, allowing business processes, data integration, model capabilities, and solving implementations to evolve separately.

```text
Business input -> standardized data acquisition -> constraint parsing
-> objective construction -> candidate generation -> selection
-> result evaluation -> result export
```

Standard actions define what to do; capability handlers define how. Orchestration does not bind directly to business algorithms.

## 2. Core Runtime Objects

### 2.1 DecisionContext

| Field | Purpose | Write rule |
|---|---|---|
| `request_id` | request trace ID | generated or provided at creation |
| `inputs` | raw input and runtime configuration | input area; avoid arbitrary mutation |
| `derived` | reusable intermediate results | business objects, engines, and analysis reports |
| `constraints` | parsed constraints | structural and operational rule constraints |
| `objective` | current objective expression | written by objective or production capability |
| `solutions` | candidate list | appended by generation actions |
| `best_solution` | selected candidate | written by selection actions |
| `disturbances` | disturbance events | reserved for disturbance capabilities; standard detection is not yet available |
| `metadata` | audit, rules, and runtime metadata | do not store large business results |
| `history` | human-readable action history | appended automatically |

Standard actions clone the context. The default shallow copy creates new top-level containers, but nested dictionaries, lists, and business objects can still share references. For example, changing a value in `ctx.inputs["production"]["planning"]` can also change the original context's configuration. Create each independent comparison run from its own copy of the configuration.

Use `deep_clone` only with data that supports deep copying. Keep the default shallow copy when passing solver instances, and avoid mutating shared objects in place. DAG branch-copying requirements are described in section 6.

### 2.2 ActionResult

Handlers return `DecisionContext` or `ActionResult`; a context is normalized to success.

| Status | Meaning | Example |
|---|---|---|
| `ok` | completed | data loaded, solution generated |
| `skipped` | condition absent but not a failure | no result file, so export is skipped |
| `failed` | failed | contract error, solve failure, authorization error |

Return a structured failure for an expected business error. The following function-body fragment belongs inside the corresponding validation branch:

```text
from standard_action_api import ActionResult
return ActionResult.failed(ctx, "delivery-date field is missing")
```

## 3. Standard-Action Contracts

The machine-readable form is `DecisioCore/action_contracts.yaml`. Here, "available" refers to registrable handlers; supported inputs, outputs, and model behavior depend on the relevant business configuration.

| Action | Purpose | Main input | Main output | Status |
|---|---|---|---|---|
| `data_acquisition` | acquire and normalize data | source, source type, validation settings | `derived.business_data`, interface metadata | available |
| `constraint_parsing` | parse constraints and prepare the engine | business data, `engine_type`, constraint settings | production engine, constraints, rule-bridge metadata | available |
| `objective_construction` | construct governed objectives | objective terms, directions, weights, or production objectives | structured objectives, original weights, governed weights | available |
| `solution_generation` | generate candidates | prepared production engine and solver settings | plan result and candidates | available |
| `solution_selection` | select a candidate | candidate list | `best_solution` | available |
| `solution_evaluation` | evaluate business results | plan result and business data | production analysis | available |
| `execution_dispatch` | export results | optional separate result file | export metadata | available; skipped when unconfigured |
| `disturbance_detection` | detect disturbances | events or business-state changes | disturbance list | not yet available |
| `impact_analysis` | analyze impacts | rule, consensus, or planning reports | operational or planning-linkage analysis | available |
| `local_adjustment` | apply local adjustments | local rules, consensus, and business adjustments | solver-independent rule-control results; further model integration is required | available |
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

The executor stops after the first `failed` action and records the error in `metadata.errors`. A `skipped` action allows later actions to run. Return `failed` when required data, configuration, or acceptance checks cannot be completed. After execution, check required outputs as well as the error list.

```python
# api-example: orchestration-pipeline
from toolkit import create_standard_engine
from examples.recipe_loader import (
    load_recipe, context_from_recipe, pipeline_from_recipe,
    register_recipe_capabilities,
)

recipe = load_recipe("production_planning")
config = recipe["context"]["inputs"]["production"]["planning"]
config["solver"].update(threads=16, time_limit=60)
config["iterations"] = 0
config.pop("initial_objective_overrides", None)
engine, cap_reg, _action_reg, _auditor = create_standard_engine()
register_recipe_capabilities(cap_reg, recipe)
ctx = context_from_recipe(recipe)
result = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
if result.metadata.get("errors"):
    raise RuntimeError(result.metadata["errors"])
if result.best_solution is None or "production_analysis" not in result.derived:
    raise RuntimeError("Required production output is missing")
```

This uses the complete planning recipe so that data, constraints, objectives, and analysis remain consistent. Adjust threads and time limits to your license. Then check business metrics and audit status; successful execution alone does not complete business acceptance.

## 6. DAG

A directed acyclic graph supports independent analysis branches. This example calculates available time and required time separately, then reports the difference. Times are in minutes, and `used_ratio` is the occupied proportion of capacity.

```python
# api-example: orchestration-dag
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine

def load_capacity(ctx, params):
    ctx.derived["capacity_input"] = dict(ctx.inputs["capacity"])
    return ctx

def calculate_available(ctx, params):
    data = ctx.derived["capacity_input"]
    ctx.derived["available_minutes"] = data["duration_minutes"] * (1 - data["used_ratio"])
    return ctx

def calculate_required(ctx, params):
    ctx.derived["required_minutes"] = sum(ctx.derived["capacity_input"]["task_minutes"])
    return ctx

def evaluate_capacity(ctx, params):
    ctx.derived["capacity_report"] = {
        "available_minutes": ctx.derived["available_minutes"],
        "required_minutes": ctx.derived["required_minutes"],
        "shortfall_minutes": max(0, ctx.derived["required_minutes"] - ctx.derived["available_minutes"]),
    }
    return ctx

engine, cap_reg, _action_reg, _auditor = create_standard_engine()
for action, handler in (
    (StandardActionType.DATA_ACQUISITION, load_capacity),
    (StandardActionType.CONSTRAINT_PARSING, calculate_available),
    (StandardActionType.IMPACT_ANALYSIS, calculate_required),
    (StandardActionType.SOLUTION_EVALUATION, evaluate_capacity),
):
    cap_reg.register_handler(action, handler)
ctx = DecisionContext(inputs={"capacity": {
    "duration_minutes": 480, "used_ratio": 0.25, "task_minutes": [190, 210],
}})
dag_spec = {
    "load": {
        "action": "data_acquisition",
        "depends_on": [],
    },
    "available": {
        "action": "constraint_parsing",
        "depends_on": ["load"],
    },
    "required": {
        "action": "impact_analysis",
        "depends_on": ["load"],
    },
    "report": {
        "action": "solution_evaluation",
        "depends_on": ["available", "required"],
    },
}

result = engine.execute_dag(dag_spec, ctx)
if result.metadata.get("errors"):
    raise RuntimeError(result.metadata["errors"])
print(result.derived["capacity_report"])
```

The output is 360 available minutes, 400 required minutes, and a 40-minute shortfall. This demonstrates dependencies and result merging; it performs no production solve and does not model shared resources or other advanced capacity relationships.

The current DAG executor deep-copies branch contexts. Use copyable values such as dictionaries, lists, and numbers. Solver instances can contain native objects that cannot be copied; use Pipeline for production engine preparation and solving. Parallel branches should write distinct keys, and a reporting node should declare all the dependencies it reads.

A `skipped` DAG node counts as completed, so its dependent nodes can still run. When a failure is detected, the executor returns a context with errors, but other submitted branches may still finish. File writes and external calls are not rolled back. Prefer branches that calculate intermediate results, then export or write to external systems only after the caller has checked all required outputs. Context merging does not provide database transaction isolation.

## 7. FSM

A finite state machine supports event-driven transitions and bounded loops. Here the caller supplies an urgent-order event and registers rule-control handlers before running impact analysis and local adjustment. Replace the teaching identifier `job_1` with a real business object in your application. Standard disturbance detection has no shop-floor detection implementation in this release.

```python
# api-example: orchestration-fsm
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine
from marginal_control.capability import register_marginal_control_capabilities

engine, cap_reg, _action_reg, _auditor = create_standard_engine()
register_marginal_control_capabilities(cap_reg)
ctx = DecisionContext(
    inputs={"marginal_control": {
        "method": "boundary_control",
        "boundary": {"job_1": {"lower_bound": 0, "upper_bound": 1,
                               "variable_indices": [1]}},
    }},
    disturbances=[{"type": "urgent_order"}],
)

fsm_spec = {
    "monitoring": [(lambda c: not c.metadata.get("errors") and bool(c.disturbances), "analyzing", [StandardActionType.IMPACT_ANALYSIS])],
    "analyzing": [(lambda c: not c.metadata.get("errors") and bool(c.derived.get("marginal_control")), "adjusting", [StandardActionType.LOCAL_ADJUSTMENT])],
    "adjusting": [(lambda c: not c.metadata.get("errors"), "closed", None)],
}
result = engine.execute_fsm(fsm_spec, "monitoring", ctx, max_steps=10)
if result.metadata.get("errors"):
    raise RuntimeError(result.metadata["errors"])
if result.metadata.get("fsm_final_state") != "closed":
    raise RuntimeError("Response workflow did not reach its completion state")
required_actions = {"impact_analysis", "local_adjustment"}
completed_actions = {
    item["action"] for item in result.metadata.get("action_history", [])
    if item["status"] == "ok"
}
if not required_actions.issubset(completed_actions):
    raise RuntimeError("A required action did not complete successfully")
if "marginal_control" not in result.derived:
    raise RuntimeError("Required rule-control output is missing")
print(result.derived["marginal_control"])
```

The example checks errors in two places: each condition blocks further transitions after failure, and the caller checks errors, the final state, and required outputs. In a production application, rule-control results must also be connected to the model. Here, `closed` means the rule-analysis and adjustment workflow has ended; it does not mean rescheduling or shop-floor execution has completed.

| Condition | Current behavior | Caller responsibility |
|---|---|---|
| A condition raises an exception | Records the error and tries other conditions for that state | Check existing errors in conditions before allowing further business actions |
| An action in a transition's Pipeline fails | Stops that Pipeline, but the FSM can still evaluate the next state | Add error checks to subsequent transition conditions, as in the example |
| No condition matches | Returns the current state | Distinguish waiting for an event from completion |
| `max_steps` is reached | Returns the state at that point without adding a step-limit error | Use a positive integer and check the expected completion state |

`metadata.fsm_trace` records selected transitions; `metadata.fsm_final_state` records the final state. A transition is recorded before its actions execute, so reaching a state does not prove its actions succeeded. Read these fields together with `metadata.errors`, `metadata.action_history`, and required outputs. A nested Pipeline writes `pipeline` to `metadata.execution_mode`; use the dedicated FSM trace and state fields to identify the FSM workflow.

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

## 9. Result Export and Input Protection

`execution_dispatch` persists only to an explicitly configured separate result file; it does not write back to the standardized business database by default.

This is a configuration fragment under `context.inputs` in an existing planning recipe. For scheduling, replace `planning` with `scheduling`.

```yaml
production:
  planning:
    dispatch:
      result_file: "run_artifacts/selected_plan.json"
```

Relative `result_file` paths use the process working directory. In scripts, use `Path(...).resolve()` for an absolute path and a separate output file for each run.

Keep input databases read-only and write exports to separate files. Before sharing a recipe, remove license contents, raw hardware identifiers, and sensitive customer data. In the supplied production capability, `execution_dispatch` exports results; it does not send shop-floor tasks to an external system.

## 10. Regression Checks

Validate changes in an independent commercial-release copy with matching platform, Python, runtime components, and authorization:

```bash
python docs/developer-guides/examples/api_walkthrough.py --scenario planning --threads 16 --time-limit 60 --output-dir outputs/orchestration-check/planning
```

Adjust solver settings to your license and use a new output directory. When action mappings change, compare action history, candidates, the selected solution, and analysis results against business expectations. `best_solution` is the selected candidate, not proof of global optimality.
