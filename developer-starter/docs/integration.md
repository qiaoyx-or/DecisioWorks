# Integrate and Extend

[中文](integration.zh-CN.md) | [Starter](../README.md) | [Reference](reference.md)

## From configuration to results

1. `run.py` validates a JSON configuration and resolves product, source, and output paths.
2. It creates a new run directory and launches `worker.py` with the product root as that child process's working directory. The host application's directory and import path remain unchanged.
3. The worker checks the selected release's dependencies, license-file presence, and `toolkit` import. It checks SQLite integrity, source-table counts, and the `capacity.used` proportion range.
4. The existing `production_planning` or `production_scheduling` recipe supplies the registered production capabilities. The starter applies explicit data, solver, objective, and supported constraint settings, then reads and validates business data through `data_acquisition`.
5. The worker runs constraint preparation, generation, selection, evaluation, and export through the standard Pipeline. Each independent run gets a new process, engine, registry, recipe, and context.
6. Planning additionally runs the load-hotspot extension. When `feedback` is true, it creates planning signals from the same plan analysis. These two capabilities use separate registries so they do not compete for `impact_analysis`.
7. After each action stage returns, execution records are updated with errors and production/extension audits. The application writes structured rows, analysis, and a summary, then hashes the result files. Before reporting success, the launcher checks the input hash, process exit, and consistency between the summary and analysis.

The starter fixes extra optimization iterations at zero and removes the recipe's initial objective override, so the supplied weights apply from the first solve. The planning and scheduling models retain their own configuration structure. The scheduling starter records its effective inventory flag as `scheduling.apply_inventory_cons`.

## Call from another application

Use [call_from_app.py](../examples/call_from_app.py) with the same Python environment you use for the product:

```bash
python examples/call_from_app.py --product-root .. --config configs/planning-baseline.json --output outputs/from-application
```

The `run_case` function returns the summary and field-based result rows. Inspect the audit status and business metrics before accepting or applying the plan. Store the run identifier in your own application when associating a result with a business request.

The wrapper is a synchronous local integration example. Your application decides how to queue requests, identify users, approve changes, and deliver plans to other systems. Use a worker process per run as the initial isolation model; increase concurrent runs only after checking authorization, memory, and solver resource consumption.

## A complete application-side capability

[load_hotspots.py](../extensions/load_hotspots.py) provides configurable load inspection using the planning analysis's complete `workload` and `idletime` tables with matching time/resource axes.

For each cell, `available_capacity = planned_load + signed_idle`. Utilization is `planned_load / available_capacity` when availability is positive. The input load includes the planning analysis's setup/wait interpretation; pure processing load is exported separately.

| Status | Meaning |
|---|---|
| `within_threshold` | Positive available capacity and utilization below the configured threshold |
| `hotspot` | Utilization meets the threshold without a negative idle balance |
| `overloaded` | Planned load exceeds positive available capacity |
| `unavailable` | Both available capacity and planned load are zero |
| `blocked` | Planned load is positive while available capacity is zero |

Zero-capacity utilization is `null`, rather than a misleading zero. Invalid or duplicate cells fail inspection. Every cell is retained; `attention_count` includes hotspots, overloads, and blocked cells.

The handler reads its application settings from `ctx.inputs.starter_hotspots`, stores its report in `ctx.derived.starter_load_hotspots`, and registers under `impact_analysis` in a dedicated registry. It analyzes the selected plan; it does not change production constraints or recompute the plan.

To add another capability, keep its implementation in your application, define required inputs and meaningful outputs, register it explicitly, and test normal, missing-input, and boundary cases. If it changes production rules, separately verify that the model consumes those rules and that the result respects them.

## Planning feedback

`feedback: true` registers the existing planning-system capability after planning analysis. Read `planning-feedback.json` and the summary's bias/signal counts. `build_release_package` remains false in this starter: it creates traceable feedback, while a subsequent scheduling run or external task dispatch requires an explicit application workflow.

## Upgrade without mixing versions

Keep configuration and application extensions under your own version control. When upgrading DecisioWorks, select a complete matching release, rerun environment checks, both scenarios, the extension tests, and a configuration comparison. Do not overwrite your application code with runtime components or assume every new field is supported by this starter's configuration format.
