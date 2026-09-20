# Troubleshooting and Acceptance

[中文](troubleshooting.zh-CN.md) | [Starter](../README.md)

## Find the failing stage

| Symptom | Check | Action |
|---|---|---|
| No output directory | CLI stderr and exit code | Correct paths, JSON types, or unsupported fields; use a new output directory |
| `STARTER_ENVIRONMENT_FAILED` | `environment.json` when available | Select the intended interpreter and install the matching release requirements in that environment |
| `STARTER_RUNTIME_IMPORT_FAILED` | Selected product root and local log | Check the issued license, platform, Python version and runtime completeness; use the whole matching release |
| `STARTER_DATA_CHECK_FAILED` | SQLite snapshot and source schema | Verify required tables and numeric `capacity.used` proportions in `[0, 1]` |
| `STARTER_DATA_LOADING_FAILED` | Data mapping and runtime log | Check identifiers, collection contents, source selection and scenario assumptions |
| `STARTER_PRODUCTION_PIPELINE_FAILED` | Local action diagnostics | Check model authorization, solver limits, constraints and data feasibility |
| Result-projection or extension failure | Available result fields and matching analysis axes | Use compatible release/model outputs; investigate the extension's required data |
| `STARTER_OUTPUT_INTEGRITY_FAILED` | Required result files | Check output storage and permissions, then rerun in a new directory |
| `PROCESS_TIMEOUT` | Whole-run limit versus requested solve time | Allow time for initialization and reporting; keep partial results marked incomplete |
| `WORKER_EXITED` | Process exit and local log | Check runtime components and the cause of termination, then rerun in a new directory |
| `WORKER_RESULT_INVALID` | Summary structure, run ID and analysis records | Rerun with a complete matching starter; keep files from different runs separate |
| `STARTER_IO_ERROR` | Free space, directory permissions and storage state | Fix the storage problem and rerun; use the exit code and stderr if a summary cannot be saved |
| `INPUT_CHANGED` | Input file and concurrent activity | Create a consistent source snapshot and rerun; do not accept this run |
| Comparison rejected | Required metadata, file hashes, summary/analysis consistency, scenario, units, data settings and versions | Use complete, compatible successful run directories; rerun if results are missing or damaged |

The worker records a stage-level message in `summary.json`. After an action stage returns, `execution.json` preserves its action history, errors, and audits. An import failure or process timeout may leave only an earlier checkpoint, or no execution record yet. Detailed exceptions remain in `runtime.log`. Before sharing, review local paths, data values and diagnostics. A missing feasible result can mean either infeasibility or that no usable solution was obtained within the available time; use the model's diagnostics before choosing an explanation.

## Accept a run in three steps

1. **Execution:** zero exit code, `execution_status: ok`, complete required outputs, and unchanged input hash. A data-only check and a production run have different `kind` values.
2. **Result review:** inspect actual scheduling normalization, weights, objective audit, and time/resource detail. Review calculation definitions alongside the reported values; use the model's solver status when an optimality assessment is required.
3. **Business:** check due-date performance, overload, material assumptions and acceptable trade-offs against the application's criteria. The starter records `business_acceptance: review_required` for production results.

## Test an extension before use

Run unit tests, then the planning baseline with the extension enabled. Verify all load cells are retained, identifiers match the business data, time units are consistent, and zero availability is represented explicitly. Change the threshold and confirm that the report changes as expected without modifying the plan.

For new rule constraints, first show the mapping into the selected model, then compare a result with the rule disabled and enabled. An analysis report alone does not establish that a production rule has affected solving.

## Keep validation reproducible

Retain the complete configuration, input snapshot/hash, runtime versions, summary, analysis, execution metadata, and approved business acceptance result. Save each run separately. Start by reproducing the supplied scenarios, then change one data or configuration dimension at a time.
