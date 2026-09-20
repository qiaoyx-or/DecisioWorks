# DecisioWorks Developer Starter

[中文](README.zh-CN.md) | [Integration guide](docs/integration.md) | [Configuration and results](docs/reference.md) | [Troubleshooting](docs/troubleshooting.md)

Build your first production-decision integration with two complete scenarios: workshop planning and circular-sequence scheduling. Each example reads a standard SQLite database, runs through DecisioCore standard actions, and exports business results that your application can inspect.

The starter includes four editable configurations, baseline-versus-adjusted comparisons, a working load-hotspot extension, planning feedback, and automated checks. Application code stays outside DecisioCore.

## 1. Prepare a product environment

Use a complete DecisioWorks release with matching platform/Python runtime components and your issued `license.rkey` in its product root. Activate a Python environment with that release's `requirements.txt` dependencies. The starter uses the same interpreter as its launcher and does not install packages automatically.

The commands below run from `developer-starter/` inside a complete release, so `--product-root ..` selects that release. If you obtained the starter separately or from a source checkout, replace `..` with the path to your installed product. Use runtime components from the same matching release. See [runtime environment and example results](docs/compatibility.md).

```bash
python run.py check --product-root .. --output outputs/environment
```

Read `environment.json` and `summary.json`. This check verifies dependencies, the presence of the license file, and runtime imports. Model-specific authorization and solver limits are enforced when the model runs.

## 2. Validate and run workshop planning

```bash
python run.py run --product-root .. --config configs/planning-baseline.json --validate-only --output outputs/planning-data
python run.py run --product-root .. --config configs/planning-baseline.json --output outputs/planning-baseline
```

The supplied planning data represents a stamping workshop. Read `data-report.json` for source-table row counts and data-layer validation. After solving, inspect the plan rows, demand and capacity metrics, time/resource CSV tables, and `load-hotspots.json`.

The configurations use 16 solver threads and a 60-second single-solve limit. Set values supported by your license and environment, either in the configuration or with `--threads` and `--time-limit`. The default whole-process timeout is 240 seconds; change it with `--timeout` when necessary. Initialization, analysis, and export take additional time beyond the solver limit.

## 3. Adjust and compare

```bash
python run.py run --product-root .. --config configs/planning-adjusted.json --output outputs/planning-adjusted
python run.py compare --baseline outputs/planning-baseline --adjusted outputs/planning-adjusted --output outputs/planning-comparison
```

The adjusted planning configuration changes `waittime` from 1.0 to 0.1. `comparison.json` lists effective configuration changes, metric differences, and both audit statuses. `comparison.csv` is a flat metric table. A different weight can still produce the same plan; review the actual material values and business metrics.

Each output directory must be new. Repeated calls never overwrite an earlier run. The input database is read-only, and its hash is checked before and after execution. Comparison also checks result-file integrity, so keep the complete run directory. Changes to the load threshold and feedback switch appear separately in `application_configuration_changes`.

## 4. Run circular-sequence scheduling

```bash
python run.py run --product-root .. --config configs/scheduling-baseline.json --output outputs/scheduling-baseline
python run.py run --product-root .. --config configs/scheduling-adjusted.json --output outputs/scheduling-adjusted
python run.py compare --baseline outputs/scheduling-baseline --adjusted outputs/scheduling-adjusted --output outputs/scheduling-comparison
```

The injection-molding example compares color changes along the sequence with container-capacity changes between cycles. The adjusted weights favor the former. This model expects compatible cyclic production semantics, property mappings, and resource settings. Select it by those properties, rather than by the industry label alone.

## 5. Use your own input

```bash
python run.py run --product-root .. --config configs/planning-baseline.json --source /path/to/your/data.db --validate-only --output outputs/my-data-check
```

On Windows, pass a Windows path and quote paths containing spaces. `--source` overrides the configuration's source. Review [data mapping](mappings/README.md) before solving: units, identifiers, routes, capacity, and material availability must match the selected model. A successful input check does not establish schedule feasibility.

## 6. Integrate and extend

- [Application example](examples/call_from_app.py): invoke a run from another Python program without changing the host process's working directory or import paths.
- [Load-hotspot extension](extensions/load_hotspots.py): inspect every planning time/resource cell, including zero-capacity and overload cases.
- [Integration guide](docs/integration.md): follow the actual call sequence and register your own application capability.
- [Reference](docs/reference.md): supported configuration fields, output files, status handling, units, and comparison rules.

Linux launcher: `sh start.sh --help`. PowerShell launcher: `./start.ps1 --help`. Both forward the same CLI arguments. Set the `PYTHON` environment variable to select an interpreter, or use `python run.py` directly.

## 7. Acceptance and tests

```bash
python -m unittest discover -s tests -v
```

These tests cover configuration, the extension's calculations, and comparison behavior; they do not run the production solver. Run both scenarios with their baseline and adjusted configurations, four solves in total, for end-to-end acceptance. Check execution status, required outputs, audit results, and business criteria separately. `business_acceptance: review_required` calls for your application's business review.

Input data, local logs, and generated results remain in your environment. Review them before sharing. This starter accompanies DecisioWorks and follows the applicable product license; installing it does not issue or extend a runtime authorization.
