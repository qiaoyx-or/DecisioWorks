"""Licensed worker used by run.py; not a public execution entry point."""

from __future__ import annotations

import importlib.metadata
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
import traceback

from starter_common import FORMAT, InputError, digest, load_json, merge_data_settings, output_manifest, project_analysis, save_json


def environment_report(root):
    checks, versions = [], {"python": sys.version.split()[0]}
    for line in (root / "requirements.txt").read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"([A-Za-z0-9_.-]+)(==|>=)([0-9]+(?:\.[0-9]+)*)", line)
        if not match:
            raise InputError("Unsupported requirement expression; use the matching release dependencies")
        package, operator, expected = match.groups()
        try:
            actual = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            actual = "missing"
        versions[package] = actual
        if operator == "==":
            ok = actual == expected
        else:
            ok = bool(re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", actual)) and (
                tuple(map(int, actual.split("."))) >= tuple(map(int, expected.split("."))))
        checks.append({"package": package, "required": operator + expected, "installed": actual,
                       "status": "passed" if ok else "failed"})
    # Fingerprint public integration code, not signing material or protected implementation.
    versions["core_api_files"] = {
        name: digest(root / "DecisioCore" / name) for name in (
            "toolkit.py", "capabilities/production.py", "capabilities/production_planning.py",
            "capabilities/production_scheduling.py", "analysis/result_analysis.py")}
    return {"schema": FORMAT, "python_executable": sys.executable, "dependencies": checks,
            "versions": versions, "license_file_present": (root / "license.rkey").is_file(),
            "runtime_import": "not_run", "solver_authorization": "checked_when_model_runs"}


def inspect_database(path):
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as connection:
        health = [row[0] for row in connection.execute("PRAGMA quick_check")]
        if health != ["ok"]:
            raise InputError("SQLite integrity check failed")
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        required = {"time_unit", "product", "workcenter", "process", "capacity", "order_item"}
        if required - set(tables):
            raise InputError("Missing required tables: " + ", ".join(sorted(required - set(tables))))
        counts = {name: connection.execute('SELECT COUNT(*) FROM "' + name.replace('"', '""') + '"').fetchone()[0]
                  for name in sorted(tables)}
        used_bad = connection.execute("SELECT COUNT(*) FROM capacity WHERE used IS NULL "
                                      "OR typeof(used) NOT IN ('integer', 'real') OR used < 0 OR used > 1").fetchone()[0]
        if used_bad:
            raise InputError("capacity.used must contain numeric proportions in [0, 1]")
    return {"sqlite_integrity": "ok", "table_rows": counts, "capacity_used_range": "passed",
            "data_layer_validation": "not_run", "solve_feasibility": "not_evaluated"}


def checkpoint(output, context, auditors, stage):
    save_json(output / "execution.json", {
        "schema": FORMAT, "last_recorded_stage": stage,
        "action_history": context.metadata.get("action_history", []),
        "production": context.metadata.get("production", {}),
        "errors": context.metadata.get("errors", []),
        "production_audit_records": auditors["production"].records,
        "extension_audit_records": {name: auditor.records for name, auditor in auditors.items() if name != "production"}})


def main():
    output, root = Path(sys.argv[1]), Path.cwd()
    request = load_json(output / "request.json")
    stage, started = "environment", time.monotonic()
    source = Path(request["source"]) if request.get("source") else None
    summary = {"schema": FORMAT, "run_id": request["run_id"], "execution_status": "error",
               "required_outputs_status": "incomplete", "business_acceptance": "not_evaluated"}
    try:
        environment = environment_report(root)
        save_json(output / "environment.json", environment)
        if any(item["status"] != "passed" for item in environment["dependencies"]):
            raise InputError("Dependency versions differ from requirements.txt; see environment.json")
        stage = "runtime_import"
        if not environment["license_file_present"]:
            raise InputError("Place your issued license.rkey in the selected product root")
        from standard_action_api import StandardActionType
        from toolkit import create_standard_engine
        from examples.recipe_loader import (
            load_recipe, register_recipe_capabilities, context_from_recipe, pipeline_from_recipe,
        )
        environment["runtime_import"] = "passed"
        save_json(output / "environment.json", environment)
        if request["command"] == "check":
            summary.update(execution_status="ok", required_outputs_status="complete",
                           check_scope="dependencies_and_runtime_import")
            return 0
        stage = "data_check"
        data_report = inspect_database(source)
        save_json(output / "data-report.json", data_report)
        config, scenario = request["config"], request["config"]["scenario"]
        recipe = load_recipe("production_" + scenario)
        recipe_hash = digest(Path(recipe["_recipe_path"]))
        inputs = recipe["context"]["inputs"]
        data = merge_data_settings(inputs["data_acquisition"], config.get("data", {}))
        inputs["data_acquisition"] = data
        data.update(source=str(source), source_type="sqlite", read_only=True, validation_mode="engine_ready")
        data.pop("validate", None)
        production = inputs["production"]
        production["source"] = str(source)
        settings = production[scenario]
        settings["solver"] = dict(config["solver"])
        settings["objective"] = dict(config["objective"])
        settings["iterations"] = 0
        settings.pop("initial_objective_overrides", None)
        settings["constraints"].update(config.get("constraints", {}))
        if scenario == "scheduling":
            settings.update(config.get("scheduling", {}))
            # Only the scenario-level flag is consumed by this scheduling adapter.
            settings["constraints"].pop("enable_inventory_cons", None)
            settings["constraints"].pop("enable_circular_capacity_cons", None)
            settings.setdefault("apply_inventory_cons", False)
        settings["dispatch"] = {"result_file": str(output / "production-result.json")}
        recorded = {k: v for k, v in settings.items() if k not in {"dispatch", "objective_candidate_bridge"}}
        save_json(output / "configuration.json", {"schema": FORMAT, "requested": config,
                                                  "resolved_source": str(source), "effective": recorded})
        engine, registry, _, auditor = create_standard_engine()
        auditors = {"production": auditor}
        register_recipe_capabilities(registry, recipe)
        context = context_from_recipe(recipe)
        stage = "data_loading"
        context = engine.execute_pipeline([StandardActionType.DATA_ACQUISITION], context)
        checkpoint(output, context, auditors, stage)
        if context.metadata.get("errors"):
            print(context.metadata["errors"], file=sys.stderr)
            raise RuntimeError("Data loading or validation failed")
        validation = context.metadata.get("data_validation", {}).get("business_data", {})
        if validation.get("status") != "ok":
            raise RuntimeError("Required data validation did not pass")
        data_report["data_layer_validation"] = validation
        save_json(output / "data-report.json", data_report)
        data_settings = {k: v for k, v in data.items() if k != "source"}
        summary.update(scenario=scenario, label=config["label"], input_sha256=request["source_sha256"],
                       time_unit_label=config["time_unit_label"], data_settings=data_settings,
                       engine_type=production["engine_type"], recipe_sha256=recipe_hash,
                       runtime_versions=environment["versions"])
        if request["validate_only"]:
            summary.update(execution_status="ok", required_outputs_status="complete",
                           kind="data_validation", solve_status="not_run")
            return 0
        stage = "production_pipeline"
        pipeline = pipeline_from_recipe(recipe)[1:]
        context = engine.execute_pipeline(pipeline, context)
        checkpoint(output, context, auditors, stage)
        history = context.metadata.get("action_history", [])
        if context.metadata.get("errors") or any(row["status"] != "ok" for row in history):
            print(context.metadata.get("errors", history), file=sys.stderr)
            raise RuntimeError("A required production action failed or was skipped")
        if context.best_solution is None or "production_analysis" not in context.derived:
            raise RuntimeError("Required production outputs are missing")
        if not (output / "production-result.json").is_file():
            raise RuntimeError("Result export is missing")
        stage = "result_projection"
        fields = ("workcenter", "time_unit", "process", "number", "value_1", "value_2", "value_3")
        rows = [{key: getattr(row, key) for key in fields} for row in context.derived["planning_result"]]
        if not rows:
            raise RuntimeError("No restored production records")
        save_json(output / "solution-rows.json", rows)
        analysis = context.derived["production_analysis"]
        report = analysis["planning"] if scenario == "planning" else analysis["changeovers"]
        save_json(output / "analysis.json", report)
        if scenario == "planning":
            for name in ("delivery_bias", "workload", "idletime"):
                analysis[name].to_csv(output / (name + ".csv"), index=True, index_label="time_unit")
            analysis["analyzer"].workload(waittime=False).to_csv(
                output / "processing-load.csv", index=True, index_label="time_unit")
            stage = "load_hotspots"
            from extensions.load_hotspots import register_load_hotspots
            extension_engine, extension_registry, _, extension_auditor = create_standard_engine()
            auditors["load_hotspots"] = extension_auditor
            register_load_hotspots(extension_registry)
            context.inputs["starter_hotspots"] = {
                "threshold": config.get("hotspot_threshold", 0.9), "time_unit_label": config["time_unit_label"]}
            context = extension_engine.execute_pipeline([StandardActionType.IMPACT_ANALYSIS], context)
            checkpoint(output, context, auditors, stage)
            if context.metadata.get("errors") or "starter_load_hotspots" not in context.derived:
                raise RuntimeError("Load inspection failed")
            save_json(output / "load-hotspots.json", context.derived["starter_load_hotspots"])
            if config.get("feedback"):
                stage = "planning_feedback"
                from planning_system.capability import register_planning_system_capabilities
                feedback_engine, feedback_registry, _, feedback_auditor = create_standard_engine()
                auditors["planning_feedback"] = feedback_auditor
                register_planning_system_capabilities(feedback_registry)
                context.inputs["planning_system"] = {"report_id": request["run_id"], "build_release_package": False}
                context = feedback_engine.execute_pipeline([StandardActionType.IMPACT_ANALYSIS], context)
                checkpoint(output, context, auditors, stage)
                if context.metadata.get("errors") or "planning_system" not in context.derived:
                    raise RuntimeError("Planning feedback failed")
                save_json(output / "planning-feedback.json", context.derived["planning_system"])
                summary["feedback"] = {"bias_count": len(context.derived["plan_biases"]),
                                       "signal_count": len(context.derived["plan_signals"]),
                                       "release_requested": False}
        stage = "result_projection"
        metrics, audit = project_analysis(scenario, report, config["time_unit_label"])
        checkpoint(output, context, auditors, "result_export")
        stage = "output_integrity"
        hashes = output_manifest(output, config)
        summary.update(execution_status="ok", required_outputs_status="complete", kind="production_run",
                       result_rows=len(rows), objective_audit_status=audit,
                       metrics=metrics,
                       output_sha256=hashes,
                       business_acceptance="review_required")
        return 0
    except Exception as exc:
        traceback.print_exc()
        summary.update(execution_status="error", required_outputs_status="incomplete", stage=stage,
                       error_code="STARTER_" + stage.upper() + "_FAILED",
                       message="Check the indicated stage and runtime.log; no complete result is available.",
                       business_acceptance="not_evaluated")
        return 1
    finally:
        unchanged = source is None or (source.is_file() and digest(source) == request["source_sha256"])
        summary["input_database_unchanged"] = unchanged
        if not unchanged:
            summary.update(execution_status="error", error_code="INPUT_CHANGED",
                           required_outputs_status="incomplete", business_acceptance="not_evaluated")
        summary["elapsed_seconds"] = round(time.monotonic() - started, 3)
        save_json(output / "summary.json", summary)


if __name__ == "__main__":
    raise SystemExit(main())
