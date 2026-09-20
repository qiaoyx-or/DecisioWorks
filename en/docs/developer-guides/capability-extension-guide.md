# Capability Registration and Plug-in Extension Guide

Applies to version 1.4.0. Start with the environment setup in the [Developer Guide](README.md): use the product root, configure `PYTHONPATH`, and prepare matching dependencies, runtime components, and a valid license. The following application-defined module is created by the reader.

## 1. Extension Model

DecisioCore uses the capability registry to decouple standard actions from concrete implementations. Add an industry capability by registering a handler instead of modifying standard-action classes or calling algorithms directly from a process.

```text
Standard action
  -> CapabilityRegistry.resolve
  -> select the highest-priority enabled entry
  -> invoke the handler
  -> normalize to ActionResult
  -> record capability history and action audit
```

Multiple implementations may serve the same action, such as general data loading, industry-specific loading, or a controlled test implementation. Priority, enabled state, and optional selectors determine which entry runs.

## 2. Handler Contract

A handler accepts either signature:

```text
handler(ctx)
handler(ctx, params)
```

It must return one of the following types:

```text
DecisionContext
ActionResult
```

Invalid values become `CapabilityInvokeError`. Respect context partitions:

- raw business input: `ctx.inputs`
- reusable intermediate results: `ctx.derived`
- constraints: `ctx.constraints`
- objectives: `ctx.objective`
- candidate solutions: `ctx.solutions`
- selected solution: `ctx.best_solution`
- audit summaries and rule information: `ctx.metadata`

## 3. Register a Minimal Capability

Place the complete code below in `quality_extension.py` at the root of an independent product copy. The module belongs to your application; it does not require changes to `DecisioCore/capabilities`.

```python
from standard_action_api import DecisionContext, StandardActionType


def register_quality_risk_capability(cap_reg) -> None:
    def analyze_quality_risk(ctx: DecisionContext, params=None) -> DecisionContext:
        config = dict(ctx.inputs.get("quality") or {})
        config.update(params or {})
        threshold = float(config.get("threshold", 0.8))
        records = ctx.derived.get("business_data")
        if records is None:
            raise ValueError("business_data is required")

        ctx.derived["quality_risk"] = {
            "threshold": threshold,
            "candidates": [],
        }
        return ctx

    cap_reg.register_handler(
        StandardActionType.IMPACT_ANALYSIS,
        analyze_quality_risk,
        version="1.0",
        priority=20,
        tags={"domain": "quality", "purpose": "impact-analysis"},
    )
```

This example demonstrates registration, configuration, and result storage. Implement the candidate-selection logic in your application. Registration only installs the handler; data loading and external calls belong in its execution step.

## 4. Parameter Sources

`CapabilityAction` passes action `params` to the handler. Recipe-based business configuration should usually live under `ctx.inputs.<domain>`, while `params` remains a small execution override or test-injection surface.

```python
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine
from quality_extension import register_quality_risk_capability

engine, cap_reg, action_reg, auditor = create_standard_engine()
register_quality_risk_capability(cap_reg)
ctx = DecisionContext(inputs={"quality": {"threshold": 0.8}})
ctx.derived["business_data"] = {"orders": []}
action = action_reg.create(
    StandardActionType.IMPACT_ANALYSIS,
    {"params": {"threshold": 0.75}},
)
result = action.execute(ctx)
if result.status.value != "ok":
    raise RuntimeError(result.error)
assert result.context.derived["quality_risk"]["threshold"] == 0.75
```

Do not maintain the same parameter in `params`, `ctx.inputs`, and module constants. Prefer context for business configuration.

## 5. Version, Priority, and State

Each entry has `name`, `version`, `priority`, `tags`, `singleton`, `enabled`, and `id`. Resolution considers only enabled entries and selects the highest priority.

The following fragment disables an entry returned when registering an existing handler:

```text
entry = cap_reg.register_handler(
    "impact_analysis", handler, version="2.1", priority=50,
)
entry.enabled = False
```

Use stable medium priority for base implementations. Raise an industry implementation only when applicability is explicit. Register test doubles only in test scope. Keep migration notes when disabling an older implementation. Use `resolve(name, selector=...)` only when necessary; do not hide complex business decisions in selectors.

## 6. Singleton Capabilities

With `singleton=True`, a capability factory is lazily cached in a thread-safe way. This is suitable for expensive, thread-safe, stateless services. Do not use a singleton when request data is stored on the instance, the underlying client is not concurrent, or authorization and solver parameters require per-request isolation. Production solving objects should remain in `ctx.derived`.

## 7. Failure, Skip, and Authorization

Return structured expected outcomes. This pre-check treats the business domain as optional; section 3 instead uses default parameters. Choose the behavior that fits your application:

```python
from standard_action_api import ActionResult

def check_quality_input(ctx):
    if not ctx.inputs.get("quality"):
        return ActionResult.skipped(ctx, "quality input is not configured")
    if "business_data" not in ctx.derived:
        return ActionResult.failed(ctx, "business_data is required")
    return ActionResult.ok(ctx)
```

Recognized authorization errors during action execution are included in structured error records. Handle import-time exceptions at application startup as well. Stop subsequent solving on an authorization failure and prompt the user to check the license, runtime components, and working directory. Keep detailed diagnostics in access-controlled logs; remove license contents, raw hardware identifiers, and sensitive customer data before sharing logs.

## 8. Connect a Capability to a Recipe

With `quality_extension.py` from section 3 in the product root, place this complete recipe in `quality_check.yaml` in the same directory. It registers both data loading and the extension, with an explicit data source.

```yaml
recipe_version: "1.0"
name: "quality_check"
purpose: "Demonstrate data loading and an application-defined analysis handler."
register:
  - "capabilities.data_acquisition.register_business_data_acquisition"
  - "quality_extension.register_quality_risk_capability"
pipeline:
  - "data_acquisition"
  - "impact_analysis"
context:
  inputs:
    data_acquisition:
      source: "DataSets/StampingWorkshop/data.db"
      source_type: "sqlite"
      read_only: true
      filter_by_demand: true
      validation_mode: "engine_ready"
    quality:
      threshold: 0.8
```

Run the recipe and check the template output:

```python
from toolkit import create_standard_engine
from examples.recipe_loader import (
    load_recipe, context_from_recipe, pipeline_from_recipe,
    register_recipe_capabilities,
)

recipe = load_recipe("quality_check.yaml")
engine, cap_reg, _, _ = create_standard_engine()
register_recipe_capabilities(cap_reg, recipe)
ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), context_from_recipe(recipe))
if ctx.metadata.get("errors"):
    raise RuntimeError(ctx.metadata["errors"])
assert ctx.derived["quality_risk"] == {"threshold": 0.8, "candidates": []}
```

This verifies data loading, registration, and configuration. Implement quality-risk selection in your application. The general recipe loader imports the declared modules, so use trusted recipes. `ai_toolkit.run_recipe` has a separate registration allowlist and cannot execute arbitrary custom registration paths directly.

## 9. Update Machine-Readable Catalogs

Direct Python calls only require handler registration. To also make an extension discoverable through your application's capability catalog, maintain the following in your integration copy:

1. `DecisioCore/capabilities.yaml` for registration, action, inputs, outputs, and concepts.
2. `DecisioCore/action_contracts.yaml` only when a standard-action contract changes.
3. `DecisioCore/examples/agent_recipes/` with a minimal runnable recipe.
4. Your extension's test directory, covering registration, priority, return values, failures, and end-to-end execution.
5. Your extension's usage guide, covering inputs, outputs, configuration, and supported business conditions.

The catalog describes discoverable capabilities; the registry selects the implementation that runs. Configure both deliberately. Adding a catalog entry does not update the Agent registration allowlist. Confirm discovery, loading, and execution permissions together in your application.

## 10. Choose the Extension Layer

### 10.1 Data-integration extensions

Add source adapters, mappings, or validators here, but normalize their output to the shared `business_data` structure. Downstream capabilities should not have to maintain a separate industry-specific object model for each connector.

### 10.2 Operational-rule extensions

Use this layer for explicitly enabled industry rules, local limits, and strategy controls. Connect them to existing constraint-parsing, impact-analysis, or local-adjustment actions instead of hiding them in import-time logic.

### 10.3 Objective extensions

First confirm that the model provides the corresponding objective term. Then map its business name, direction, and weight in `objective_system`, and verify the effect in a real solve.

### 10.4 Analysis extensions

Compute stable, explainable indicators from business data and results, and store them in a dedicated `derived` area. Workload, idle time, waiting time, delivery deviation, and changeover indicators should remain traceable to the corresponding business objects.

### 10.5 Engine-adapter extensions

Enter `engine_adapters` only when connecting a new model or solving capability. The adapter maps parameters, objective material, rules, and results. It must not absorb unrelated business processing or expose kernel-specific types directly to recipes.

## 11. Test Template

```python
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine
from quality_extension import register_quality_risk_capability


def test_quality_risk_capability_contract():
    engine, cap_reg, _action_reg, _auditor = create_standard_engine()
    register_quality_risk_capability(cap_reg)
    ctx = DecisionContext()
    ctx.derived["business_data"] = {"orders": []}
    result = engine.execute_pipeline([StandardActionType.IMPACT_ANALYSIS], ctx)
    assert result.derived["quality_risk"]["threshold"] == 0.8
    assert result.metadata["capability_history"][-1]["action"] == "impact_analysis"
    assert not result.metadata.get("errors")
```

Cover normal input, missing required input, `skipped`, invalid return values, priority and disabled state, concurrency or singleton behavior, recipe registration and execution, and consistent authorization-error semantics.

## 12. Extension Acceptance

Before deployment, confirm that the extension has clear business semantics and I/O, uses the appropriate standard action, follows `ActionResult`, and includes a minimal recipe with positive and negative tests. Configure a capability catalog when discovery is needed, and confirm the registration policy when using an Agent. Verify the extension in its target environment, preserve license and input-protection controls, and keep its usage guide consistent with actual behavior.
