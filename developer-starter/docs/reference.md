# Configuration and Results

[中文](reference.zh-CN.md) | [Starter](../README.md)

## Configuration format 1

Configurations are JSON objects. Unknown fields, duplicate keys, non-finite numbers, and string values used as booleans are rejected before running the product. The starter supports the model settings listed below; additional capabilities are available through the full DecisioCore API.

| Field | Required / default | Meaning |
|---|---|---|
| `schema_version` | Required: `1` | Starter configuration version |
| `scenario` | Required | `planning` or `scheduling` |
| `label` | Required string | Human-readable run label |
| `source` | Required string | SQLite `.db`; relative paths start at the selected product root |
| `time_unit_label` | Required | `dataset_base_time`, `seconds`, `minutes`, or `hours`; describes input units, does not convert values |
| `solver.threads` | Required positive integer | Solver threads within your model/license limits |
| `solver.time_limit` | Required positive integer | Seconds per solve, excluding setup and analysis |
| `objective` | Required non-empty object | Complete replacement weights: `job_bias`/`waittime` for planning, `color`/`capacity` for scheduling |
| `constraints` | Optional object | Overrides the selected recipe's supported constraint switches |
| `data.filter_by_demand` | Recipe default | Boolean; changes business-data selection, not source-table counts |
| `data.property_mappings` | Scheduling recipe default | Overrides mappings to `property_1`, `property_2`, `property_3` by property name; unspecified mappings keep recipe defaults |
| `scheduling` | Scheduling only | Positive integer `workcenter`, `sequence_length`, `cycle_count`; boolean `apply_inventory_cons` |
| `hotspot_threshold` | Planning default `0.9` | Planning utilization threshold in `(0, 1]`; not accepted in scheduling configurations |
| `feedback` | `false` | Planning signals from the same result; supplied planning configs enable it |

Planning constraint overrides: `enable_capacity_cons`, `capacity_soft`, `enable_demand_cons`, `demand_cons_mode` (integer 0..3), `enable_kitting_cons`, `enable_inventory_cons`. Scheduling overrides: `enable_capacity_cons`, `enable_demand_cons`, `enable_sequence_changeover_cons`, `enable_circular_changeover_cons`. All switches use JSON booleans. Scheduling inventory uses `scheduling.apply_inventory_cons`.

Weights refer to existing model materials. `job_bias` is a signed cumulative demand difference, not final shortage. A negative weight changes the optimization direction; it is not a negative quantity. Changing a weight does not necessarily change the resulting plan.

For planning, `capacity_soft: true` uses soft capacity constraints, so results still need an overload check; `false` uses hard capacity. `demand_cons_mode` sets the total-quantity relation: `0` permits increases and decreases, `1` permits no increase, `2` permits no decrease, and `3` requires the exact total. Meeting that total does not imply on-time delivery in every period. `enable_kitting_cons` controls operation-level material availability, and `enable_inventory_cons` controls inventory-turnover limits; each requires corresponding input data.

For scheduling, `workcenter` selects the resource, `sequence_length` sets positions per sequence, and `cycle_count` sets the number of cycles. Sequence changes compare adjacent positions in the continuous processing order; circular changes compare corresponding positions in adjacent cycles. In the supplied example, the objective name `capacity` refers to container-capacity attribute changes, not workcenter load. The recipe's `changeover` settings and data mappings determine the actual properties.

The starter inherits scenario preprocessing from the supplied recipe. The injection-molding recipe checks batch/productivity and demand/batch relationships. For new data, review those assumptions along with property mappings, resource, positions, and cycles. Unlisted advanced recipe settings are not accepted as arbitrary configuration keys.

## Paths and process limits

- Run commands from the starter directory, or use absolute paths to `run.py` and configuration files.
- `--product-root`, `--config`, `--output`, and `--source` are resolved from the caller's current directory. A relative `source` inside a JSON file is resolved from the product root, not the configuration directory.
- `--source` overrides the data source. Read `request.json.source` or `configuration.json.resolved_source` for the final path; `requested.source` retains the configuration file's source for traceability. `--threads` and `--time-limit` override solver settings, and the merged values are recorded.
- Each output directory must be new. Output under `DecisioCore` or `DataSets` is rejected. Use `outputs/` or an application-owned directory.
- The launcher starts a child process using the same Python interpreter. `--timeout` limits its whole run and defaults to 240 seconds. A timeout is a failed run with incomplete output, even if intermediate files exist.
- Provide a consistent SQLite snapshot. Databases with an existing WAL sidecar are rejected; prepare a SQLite backup rather than copying a live database incompletely.

## Output files

| File | Contents / availability |
|---|---|
| `request.json` | Run ID, merged starter configuration and selected local source path |
| `environment.json` | Dependency requirements/versions, public API fingerprints, runtime-import result |
| `data-report.json` | SQLite integrity, complete source-table counts, `capacity.used` check, data-layer validation |
| `configuration.json` | `requested` starter settings, `resolved_source` actual database path, and `effective` merged model configuration |
| `summary.json` | Run outcome, required-output status, audit status, metrics, input hash, read-only check, and result-file hashes in `output_sha256` |
| `solution-rows.json` | Explicit field-based result records |
| `analysis.json` | Planning or changeover business report |
| `production-result.json` | DecisioCore's native export; not the same format as `solution-rows.json` |
| `execution.json` | Last recorded stage, action history, production metadata, errors, and production/extension audit records; updated after each stage returns |
| `delivery_bias.csv` | Planning cumulative output minus demand; rows are time units, columns are products |
| `workload.csv`, `idletime.csv` | Planning occupied time and signed idle time by time/resource |
| `processing-load.csv` | Planning pure processing load; separate from setup/wait interpretation |
| `load-hotspots.json` | Planning extension result, all time/resource cells |
| `planning-feedback.json` | Planning signals when requested; no release or subsequent solve |
| `runtime.log` | Local detailed runtime diagnostics |

`effective` means the configuration passed after merging the recipe and starter settings. The engine may further normalize scheduling resource, positions, and cycles; read `execution.json` for `production.scheduling_setup_normalization` before presenting requested values as applied values.

Starter summaries use schema `DecisioWorks.starter.v1`. This is an application output format, separate from DecisioCore's own schemas. Result-row fields are `workcenter`, `time_unit`, `process`, `number`, `value_1`, `value_2`, and `value_3`. A time-unit ID is not a duration; a restored scheduling row can be an empty position. Explain quantities using product/process mappings rather than summing all rows indiscriminately.

## Status and acceptance

`check` validates environment/imports. `run --validate-only` loads and validates input but does not solve. Only `kind: production_run` can be compared as a production result.

Successful production execution requires all standard production actions to complete, a selected plan, restored rows, analysis, and the expected export. Read `execution_status` and `required_outputs_status` first, then `objective_audit_status`, metrics, and `business_acceptance`. Use the detailed analysis to review each objective's values and calculation basis. Business acceptance remains `review_required` until your application evaluates its own criteria.

Exit codes: `0` for the requested operation's success; `1` for worker/runtime failure, timeout, input mutation, or a failure to read or write run records; `2` for invocation, configuration, or comparison rejection. For a failure before output-directory creation, read stderr. For a created run, read `summary.json` and the local log. Parser usage errors also return `2`.

The launcher checks the worker's exit code, run ID, summary structure, and production results together. An abnormal exit is marked as failed even if a success summary was left behind. JSON records written by the starter use a temporary file followed by replacement. If a storage error also prevents saving a failure summary, use the nonzero exit code and stderr; leftover files do not establish success.

## Comparison rules

Comparison requires successful, complete production runs with the same scenario, input hash, data-selection/mapping settings, unit label, model type, recipe hash, and recorded runtime/API versions. Different goals or constraint settings are permitted and appear in `configuration_changes`.

Before comparison, the starter checks required metadata, non-empty metrics, explicit boolean status, and result files against `output_sha256`. Restored row counts must also match the summary. For missing or modified files, or older records without output hashes, preserve the original records and rerun with the current starter rather than manually marking them as passed.

Summary metrics and audit status are also checked against `analysis.json`. Numeric values must be finite and representable. A comparison whose difference overflows is rejected rather than exporting infinity.

`application_configuration_changes` separately lists changes to the planning load threshold and feedback switch. These affect analysis and feedback, not the production model's constraints or objectives. `output_integrity: verified` confirms the file checks; business acceptance still requires review.

The report preserves each metric's unit and both audit statuses. `delta = adjusted - baseline`; it does not automatically label every negative change as an improvement. `quantity_period_sum` sums shortages across periods and can count a continuing shortage more than once. Scheduling change counts include separate empty-transition and product-to-product counts. No weighted objective score is presented as money, time saved, or ROI.

File hashes detect missing output and accidental changes; they are not digital signatures. Preserve input snapshots, configuration, logs and output together when using results for acceptance decisions.
