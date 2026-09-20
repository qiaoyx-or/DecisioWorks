# Capability Registration and Plug-in Extension Guide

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

```python
handler(ctx)
handler(ctx, params)
```

It must return one of the following types:

```python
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
action = action_reg.create(
    StandardActionType.IMPACT_ANALYSIS,
    {"params": {"threshold": 0.75}},
)
result = action.execute(ctx)
```

Do not maintain the same parameter in `params`, `ctx.inputs`, and module constants. Prefer context for business configuration.

## 5. Version, Priority, and State

Each entry has `name`, `version`, `priority`, `tags`, `singleton`, `enabled`, and `id`. Resolution considers only enabled entries and selects the highest priority.

```python
entry = cap_reg.register_handler(
    "impact_analysis", handler, version="2.1", priority=50,
)
entry.enabled = False
```

Use stable medium priority for base implementations. Raise an industry implementation only when applicability is explicit. Register test doubles only in test scope. Keep migration notes when disabling an older implementation. Use `resolve(name, selector=...)` only when necessary; do not hide complex business decisions in selectors.

## 6. Singleton Capabilities

With `singleton=True`, a capability factory is lazily cached in a thread-safe way. This is suitable for expensive, thread-safe, stateless services. Do not use a singleton when request data is stored on the instance, the underlying client is not concurrent, or authorization and solver parameters require per-request isolation. Production solving objects should remain in `ctx.derived`.

## 7. Failure, Skip, and Authorization

Return structured expected outcomes:

```python
from standard_action_api import ActionResult

if not ctx.inputs.get("quality"):
    return ActionResult.skipped(ctx, "quality input is not configured")
if "business_data" not in ctx.derived:
    return ActionResult.failed(ctx, "business_data is required")
```

Recognized authorization errors during action execution are included in structured error records. Handle import-time exceptions at application startup as well. Stop subsequent solving on an authorization failure and prompt the user to check the license, runtime components, and working directory. Keep detailed diagnostics in access-controlled logs; remove license contents, raw hardware identifiers, and sensitive customer data before sharing logs.

## 8. Connect a Capability to a Recipe

First, expose a public registration function:

```python
def register_quality_risk_capability(cap_reg) -> None:
    ...
```

Then reference it in the recipe:

```yaml
register:
  - "capabilities.quality_risk.register_quality_risk_capability"
pipeline:
  - "data_acquisition"
  - "impact_analysis"
context:
  inputs:
    quality:
      threshold: 0.8
```

Finally, read configuration from `ctx.inputs.quality` in the handler and write the result to `ctx.derived.quality_risk`.

## 9. Update Machine-Readable Catalogs

A production capability requires more than a Python file. Update at least:

1. `DecisioCore/capabilities.yaml` for registration, action, inputs, outputs, and concepts.
2. `DecisioCore/action_contracts.yaml` only when a standard-action contract changes.
3. `DecisioCore/examples/agent_recipes/` with a minimal runnable recipe.
4. Your extension's test directory, covering registration, priority, return values, failures, and real-chain execution.
5. Your extension's usage guide, covering inputs, outputs, configuration, and supported business conditions.

Catalogs describe currently available capabilities. Mark unavailable capabilities explicitly and exclude them from default runnable recipes.

## 10. Choose the Extension Layer

### 10.1 Data-integration extensions

Add source adapters, mappings, or validators here, but normalize their output to the shared `business_data` structure. Downstream capabilities should not have to maintain a separate industry-specific object model for each connector.

### 10.2 Operational-rule extensions

Use this layer for explicitly enabled industry rules, local limits, and strategy controls. Connect them to existing constraint-parsing, impact-analysis, or local-adjustment actions instead of hiding them in import-time logic.

### 10.3 Objective extensions

First confirm that the protected kernel exposes real objective material. Then add the business-language mapping and governance metadata in `objective_system`. A label without a real solving target is not a usable objective capability.

### 10.4 Analysis extensions

Compute stable, explainable indicators from business data and results, and store them in a dedicated `derived` area. Workload, idle time, waiting time, delivery deviation, and changeover indicators should remain traceable to the corresponding business objects.

### 10.5 Engine-adapter extensions

Enter `engine_adapters` only when connecting a new model or solving capability. The adapter maps parameters, objective material, rules, and results. It must not absorb unrelated business processing or expose kernel-specific types directly to recipes.

## 11. Test Template

```python
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine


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

A capability is complete only when its business semantics and I/O are explainable; it is registered to the correct standard action; it follows `ActionResult`; it appears in `capabilities.yaml`; it has a minimal recipe and positive/negative tests; it runs in the target commercial environment; it does not bypass authorization, read-only data, or dispatch rules; and documentation does not represent unavailable functionality as available.
