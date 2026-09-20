# Capability-Orchestration Recipe Authoring Guide

Applies to version 1.4.0. Follow the environment setup in the [Developer Guide](README.md), run from the product root, and configure `PYTHONPATH`. Sections 4-7 contain complete recipes. Section 3 illustrates the schema; section 8 shows where an upstream analysis is supplied.

## 1. Role of a Recipe

A recipe is an executable business-intent template. It records which capabilities to register, execution order, scenario configuration, and expected results in an auditable YAML file.

The responsibilities are divided as follows:

- datasets and the standardized data interface carry business facts;
- standard actions express stable decision steps;
- recipes express scenario selection, rule activation, objective preferences, and runtime parameters;
- capability handlers translate recipe semantics into execution.

## 2. Location and Loading

Built-in recipes are stored in:

```text
DecisioCore/examples/agent_recipes/
```

Load a recipe by name or YAML path:

```python
from examples.recipe_loader import load_recipe

recipe = load_recipe("production_scheduling")
recipe = load_recipe("DecisioCore/examples/agent_recipes/production_scheduling.yaml")
```

Path fields such as `source`, `database`, `target`, `result_target`, and `data_layer_path` resolve relative to the DecisioWorks root. Use release-relative paths, not host-specific absolute paths.

## 3. Top-Level Structure

This is a schema illustration. Fill in `register` and `pipeline` for your task; complete recipes follow below.

```yaml
recipe_version: "1.0"
name: "production_scheduling"
purpose: "Run circular-sequence scheduling through standard actions."

register: []
pipeline: []

context:
  inputs: {}
  derived: {}
  constraints: {}
  metadata: {}

expected_outputs: []

safety:
  write_database: false
  note: "Results are written only to an explicitly configured separate file."
```

### 3.1 `recipe_version`

This is the recipe-schema version, separate from the product version. The examples use `1.0`, corresponding to the current loader. Keep this value when changing business configuration.

### 3.2 `name` and `purpose`

Use a stable, searchable English identifier for `name`. Write `purpose` as one sentence describing the business task.

### 3.3 `register`

`register` lists dotted paths to capability-registration functions. Each function must accept a `CapabilityRegistry` instance.

```yaml
register:
  - "capabilities.data_acquisition.register_business_data_acquisition"
  - "capabilities.production.register_production_capabilities"
```

The loader imports each module, locates the function, and invokes it. An invalid path, missing function, or import failure stops the run before the pipeline starts.

### 3.4 `pipeline`

`pipeline` lists standard actions in execution order; it is not a list of Python function names.

```yaml
pipeline:
  - "data_acquisition"
  - "constraint_parsing"
  - "solution_generation"
  - "solution_selection"
  - "solution_evaluation"
```

Each action must resolve through `StandardActionType`, and its implementation must already have been installed through `register`.

### 3.5 `context`

`context` builds the initial `DecisionContext`. It supports `inputs`, `derived`, `constraints`, `metadata`, `objective`, and `disturbances`. The first four fields must be YAML mappings. Business configuration normally belongs under `inputs`; precomputed reusable values belong under `derived` only when their provenance is clear.

### 3.6 `expected_outputs`

`expected_outputs` records acceptance expectations for developers, operators, and AI Agents. The loader does not execute these natural-language statements, so check each required output with an explicit assertion in your application or tests.

### 3.7 `safety`

`safety` documents persistence behavior, data boundaries, and runtime limits before execution. It improves reviewability but does not replace enforcement in code, deployment configuration, or authorization controls.

## 4. Minimal Runnable Recipe

```yaml
recipe_version: "1.0"
name: "data_contract_check"
purpose: "Load standardized business data and validate its interface contract."
register:
  - "capabilities.data_acquisition.register_business_data_acquisition"
pipeline:
  - "data_acquisition"
context:
  inputs:
    data_acquisition:
      source: "DataSets/InjectionMoldingWorkshop/data.db"
      source_type: "sqlite"
      filter_by_demand: true
      validate: true
expected_outputs:
  - "ctx.derived.business_data exists"
  - "ctx.metadata.data_contract exists"
safety:
  write_database: false
```

This checks data loading and required business-object collections without solving. `validate: true` selects the call-layer `engine_ready` check; it does not assign SolverReady status to a dataset. ContractReady refers to data-interface readiness, while SolverReady requires the relevant model integration and actual solving to be validated.

## 5. Production Planning Recipe

Planning uses the `workshop` engine. Place the complete example below in `planning_example.yaml` in the product root, then run it as shown in section 9. Business parameters belong under `production.planning`.

```yaml
recipe_version: "1.0"
name: "planning_example"
purpose: "Run a production plan with explicit constraints and objective weights."
register:
  - "capabilities.data_acquisition.register_business_data_acquisition"
  - "capabilities.production.register_production_capabilities"
pipeline:
  - "data_acquisition"
  - "constraint_parsing"
  - "solution_generation"
  - "solution_selection"
  - "solution_evaluation"
context:
  inputs:
    data_acquisition:
      source: "DataSets/StampingWorkshop/data.db"
      source_type: "sqlite"
      read_only: true
      filter_by_demand: true
      validation_mode: "engine_ready"
    production:
      engine_type: "workshop"
      source: "DataSets/StampingWorkshop/data.db"
      planning:
        constraints:
          enable_demand_cons: true
          demand_cons_mode: 3
          enable_kitting_cons: true
          enable_capacity_cons: true
          capacity_soft: true
          CSP: false
        objective:
          job_bias: -0.001
          waittime: 1
        iterations: 0
        solver:
          threads: 4
          time_limit: 60
```

Capacity, process, calendars, shifts, materials, kitting, inventory, and lot-size structural constraints come from the data interface. Recipes enable capabilities and strategies rather than recreating business facts.

## 6. Scheduling Recipe

Scheduling uses `circular_sequence` to sequence tasks whose material availability has been confirmed upstream. Place this complete example in `scheduling_example.yaml`. Its preprocessing configuration is specific to the supplied injection-molding data; review it when using another dataset.

```yaml
recipe_version: "1.0"
name: "scheduling_example"
purpose: "Run circular-sequence scheduling for the supplied injection-molding data."
register:
  - "capabilities.data_acquisition.register_business_data_acquisition"
  - "capabilities.production.register_production_capabilities"
pipeline:
  - "data_acquisition"
  - "constraint_parsing"
  - "solution_generation"
  - "solution_selection"
  - "solution_evaluation"
context:
  inputs:
    data_acquisition:
      source: "DataSets/InjectionMoldingWorkshop/data.db"
      source_type: "sqlite"
      read_only: true
      filter_by_demand: true
      validation_mode: "engine_ready"
      property_mappings:
        color: property_1
        cap_type: property_2
        container_capacity: property_3
    production:
      engine_type: "circular_sequence"
      source: "DataSets/InjectionMoldingWorkshop/data.db"
      scheduling:
        preprocess:
          enabled: true
          handlers:
            - normalize_capacity_integer_fields
            - validate_batch_productivity_multiple
            - validate_demand_batch_multiple
          failure_policy: error
        workcenter: 2
        sequence_length: 40
        cycle_count: 3
        constraints:
          enable_capacity_cons: true
          enable_demand_cons: true
          enable_sequence_changeover_cons: true
          enable_circular_changeover_cons: true
        objective:
          color: 0.1
          capacity: 1
        changeover:
          sequence: {property: color, name: color}
          circular: {property: container_capacity, name: capacity}
        solver: {threads: 4, time_limit: 60}
```

`property_mappings` maps business attributes to standard property fields. `color` is only an example; other scenarios can use model, tooling, product family, or other actual attributes.

## 7. Objectives and Operational Rules

Use `objective_system` for objective configuration and `marginal_control` for operational rules, adjustment limits, bottlenecks, and coordination requirements. The following recipe prepares a rule report and objective weights only. `workcenter_A` is a teaching identifier; map it to a real business object when integrating with a model.

```yaml
recipe_version: "1.0"
name: "objective_rule_example"
purpose: "Prepare an operational-rule report and objective weights."
register:
  - "capabilities.objective_system.register_objective_system_capability"
  - "marginal_control.capability.register_marginal_control_capabilities"
pipeline:
  - "impact_analysis"
  - "local_adjustment"
  - "objective_construction"
context:
  inputs:
    marginal_control:
      method: boundary_control
      boundary:
        workcenter_A: {lower_bound: 0, upper_bound: 12}
    objective_system:
      strategy: weighted_sum
      enable_governance: false
      terms:
        - {name: waittime, weight: 1, sense: min}
```

For initial integration, keep weight normalization disabled. Before enabling it, compare the effective weights and resulting plans with and without normalization. Objective names and scopes should match the capability catalog and the model's objective materials.

## 8. Planning Linkage

Planning linkage turns MPS analysis into planning signals, objective adjustments, rule controls, and release packages.

```yaml
register:
  - "capabilities.planning_system.register_planning_system_capabilities"
pipeline:
  - "impact_analysis"
context:
  inputs:
    planning_system:
      planning_report: {}
      extra_biases: []
```

The empty object above indicates where configuration belongs. At runtime, provide a planning analysis or use `derived.production_analysis.planning` from an upstream action. See the [complete linkage example (Chinese)](../../../docs/developer-guides/api-module-recipes.md) for the full call sequence.

## 9. Run a Recipe

This code runs the complete planning recipe from section 5. Use `scheduling_example.yaml` for section 6. Both require a valid license; adjust resource settings to its limits. Sections 4 and 7 do not produce `best_solution`: check the loaded business data or prepared objective and rule reports instead.

```python
from toolkit import create_standard_engine
from examples.recipe_loader import (
    context_from_recipe, load_recipe, pipeline_from_recipe,
    register_recipe_capabilities,
)

recipe = load_recipe("planning_example.yaml")
engine, cap_reg, _action_reg, _auditor = create_standard_engine(max_workers=4)
register_recipe_capabilities(cap_reg, recipe)
ctx = context_from_recipe(recipe)
result = engine.execute_pipeline(pipeline_from_recipe(recipe), ctx)
if result.metadata.get("errors"):
    raise RuntimeError(result.metadata["errors"])
if result.best_solution is None:
    raise RuntimeError("No selected production result")
```

AI Agents should read `capabilities.yaml` and existing recipes first, then modify only scenario data, property mappings, rule switches, and controlled parameters.

## 10. Authoring Checklist

### 10.1 Semantics

- State the business intent explicitly and use stable terminology.
- Keep structural constraints in standardized business data.
- Configure operational rules, preferences, and local limits explicitly.
- Ensure every output has a defined business meaning and consumer.

### 10.2 Runtime

- Ensure every action has a registration function and an available handler.
- Use release-relative paths only.
- Keep solver parameters within the active license profile.
- Write results only to an explicit output target; never overwrite `data.db`.
- Verify that failure and skipped states produce structured diagnostics.

### 10.3 Sharing a Recipe

- Convert every critical `expected_outputs` statement into executable validation.
- Test the recipe's input and output requirements, then run it end to end in an environment matching the intended deployment.
- Confirm that unavailable capabilities are excluded from default runnable recipes.
- Before sharing, remove sensitive customer data, license contents, raw hardware identifiers, and host-specific absolute paths.

## 11. Testing

Use an independent product copy with matching runtime components and a valid license. The following command runs the documented planning example and checks its required outputs:

```bash
python docs/developer-guides/examples/api_walkthrough.py --scenario planning --threads 16 --time-limit 60 --output-dir outputs/recipe-check/planning
```

Adjust solver settings to your license and choose a new output directory. Test each new recipe for loading, registration, valid inputs, required outputs, missing fields, invalid rules, and export failures. Keep the data digest, configuration, results, and business acceptance criteria together.
