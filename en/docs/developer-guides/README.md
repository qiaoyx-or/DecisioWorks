# DecisioWorks Developer Guide

This directory is for developers, implementation partners, and AI Agents that integrate, orchestrate, or extend DecisioWorks. The guides follow the current DecisioCore implementation and explain how business data, standard actions, capability nodes, and execution modes form a runnable production-decision chain.

## 1. Reading Path

| Goal | Start with | Continue with |
|---|---|---|
| Start with a complete integration example | [Developer Starter](../../../developer-starter/README.md) | [Configuration, Results, and Comparison](../../../developer-starter/docs/reference.md) |
| Call DecisioCore from a Python application | [API Development Guide (Chinese)](../../../docs/developer-guides/api-development-guide.md) | [Parameters and Return Values (Chinese)](../../../docs/developer-guides/api-reference.md) |
| Look up business parameters and output fields | [Business Parameters (Chinese)](../../../docs/developer-guides/api-business-parameters.md) | [Results and Errors (Chinese)](../../../docs/developer-guides/api-results-and-errors.md) |
| Configure objectives, operational rules and feedback | [Module Examples (Chinese)](../../../docs/developer-guides/api-module-recipes.md) | [Runnable Python Script](../../../docs/developer-guides/examples/api_walkthrough.py) |
| Run and compare complete business examples | [Planning and Scheduling Examples (Chinese)](../../../docs/developer-guides/api-worked-examples.md) | [Runnable Python Script](../../../docs/developer-guides/examples/api_walkthrough.py) |
| Understand how a decision chain runs | [Standard Actions](standard-actions-and-execution.md) | [Recipe Authoring](recipe-authoring-guide.md) |
| Write or modify a YAML recipe | [Recipe Authoring](recipe-authoring-guide.md) | [Standard Actions](standard-actions-and-execution.md) |
| Add an industry capability or replace an implementation | [Capability Extensions](capability-extension-guide.md) | [Standard Actions](standard-actions-and-execution.md) |
| Integrate business data | [Minimal Data Recipe](recipe-authoring-guide.md#4-minimal-runnable-recipe) | [Supplied Recipes](../../../DecisioCore/examples/agent_recipes/) |
| Configure production planning or scheduling | [Recipe Authoring](recipe-authoring-guide.md) | [Supplied Recipes](../../../DecisioCore/examples/agent_recipes/) |
| Understand objectives and operational rules | [Objective Configuration](recipe-authoring-guide.md#7-objectives-and-operational-rules) | [Capability Extensions](capability-extension-guide.md) |

## 2. Core Guides

### API Manuals and References

The [Developer Starter](../../../developer-starter/README.md) provides an English-language path from environment setup to baseline runs, adjusted runs and result comparison. Its [configuration reference](../../../developer-starter/docs/reference.md) explains required fields, defaults, outputs and status handling.

For direct Python integration, the following detailed references are available in Chinese:

- [API Development Guide](../../../docs/developer-guides/api-development-guide.md): environment setup, data loading, solving, result access and extension.
- [Parameters and Return Values](../../../docs/developer-guides/api-reference.md): executors, context, actions, registration, recipes and Agent entry points.
- [Business Parameters](../../../docs/developer-guides/api-business-parameters.md): types, defaults, validation modes, constraints and model-specific settings.
- [Results and Errors](../../../docs/developer-guides/api-results-and-errors.md): result rows, demand and capacity metrics, changeovers, exports and error handling.
- [Module Examples](../../../docs/developer-guides/api-module-recipes.md): objective weights, operational rules and planning feedback.
- [Worked Examples](../../../docs/developer-guides/api-worked-examples.md): input scale, plan comparisons and feedback signals from sample runs.

### 2.1 Standard Actions and Execution Orchestration

Describes `DecisionContext`, `ActionResult`, standard-action contracts, and Pipeline, DAG, and FSM execution modes.

### 2.2 Capability-Orchestration Recipe Authoring

Describes recipe fields including `register`, `pipeline`, `context`, `expected_outputs`, and `safety`, with acceptance methods for planning, scheduling, and linkage recipes.

### 2.3 Capability Registration and Plug-in Extension

Describes how handlers register to standard actions, how implementations are selected by priority, how structured results are returned, and which catalogs, recipes, contracts, and tests must accompany a capability.

## 3. Development Entry Points

Prepare the environment using [Quick Start](../../QUICK_START.md). Run from the product root with matching dependencies, runtime components, and a valid license. Add `DecisioCore` to the Python module search path before using these imports.

Linux / WSL:

```bash
export PYTHONPATH="$PWD/DecisioCore${PYTHONPATH:+:$PYTHONPATH}"
```

Windows PowerShell:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'DecisioCore')
```

`toolkit` imports production capabilities and may load protected runtime components during import. For lightweight orchestration, use the documented import order: `standard_action_api` before `execution.engine`.

Common imports:

```python
from standard_action_api import DecisionContext, StandardActionType
from toolkit import create_standard_engine
```

Recipe entry points:

```python
from examples.recipe_loader import (
    context_from_recipe,
    load_recipe,
    pipeline_from_recipe,
    register_recipe_capabilities,
)
```

Machine-readable catalogs:

- `DecisioCore/action_contracts.yaml`: standard-action inputs, outputs, and failure conditions.
- `DecisioCore/capabilities.yaml`: registrable capabilities, action mappings, and concepts.
- `DecisioCore/examples/agent_recipes/`: executable intent templates.
- [Runnable API example](../../../docs/developer-guides/examples/api_walkthrough.py): execute a scenario, export results, and check that input data remains unchanged.

## 4. Usage Conventions

1. Business orchestration calls standard actions and the capability registry, not underlying solver implementations directly.
2. Write reusable intermediate data to `ctx.derived`, constraints to `ctx.constraints`, and candidates to `ctx.solutions`.
3. Capability failures return `ActionResult.failed`; executors produce the unified error record.
4. Database write-back is disabled by default. Persistence requires an explicitly configured, separate result file.
5. `disturbance_detection` and `collaborative_reconstruction` have no callable implementation in this release. Use an available capability or register your own handler.
6. The standardized data interface carries structural constraints. Explicit orchestration carries rule constraints and strategy controls; do not duplicate stable business facts in recipes.

## 5. Minimum Validation

Develop and validate in an independent copy of the commercial release. Confirm that the operating system, CPU architecture, Python version, runtime components, and license match. Do not test directly in a running production deployment.

```bash
python docs/developer-guides/examples/api_walkthrough.py --help
```

Then run the planning or scheduling example using the [API Development Guide (Chinese)](../../../docs/developer-guides/api-development-guide.md). Adjust threads and time limits to your license and use a new output directory for each run. Check `best_solution`, analysis results, and action history against your business acceptance criteria before deploying an extension.

## 6. Terminology

| Term | Meaning in these guides |
|---|---|
| Capability-orchestration recipe | A YAML file specifying capabilities, execution order, input configuration and expected outputs |
| Standard action | A named execution step, such as data acquisition or solution generation, performed by a registered handler |
| Data-interface rules | Definitions of business objects, fields, types and relationships; `contract` and `data_contract` retain their API names |
| Objective material | A quantity used by the objective function, such as cumulative demand bias or changeovers; its weighted contribution is distinct from the underlying business measure |
| Operational rule control (`marginal_control`) | Business rules, permitted adjustment ranges, bottlenecks and coordination requirements |
| Payload | A data structure passed to another module; consumption status indicates whether the recipient read and processed it, while model configuration and results show its effect on solving |
| Result export (`execution_dispatch`) | Writing results to an explicitly selected file; dispatch to shop-floor systems is implemented by the application |
| Audit | Checking configuration, execution or calculated results against recorded information and defined calculation rules |
