"""Run a documented production recipe and export explicit business rows.

Run from the product root with its matching runtime and license.rkey.
This example does not issue licenses or modify the input database.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time


def positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return value


def result_rows(result) -> list[dict]:
    fields = ("workcenter", "time_unit", "process", "number", "value_1", "value_2", "value_3")
    return [{field: getattr(record, field) for field in fields} for record in result]


def json_default(value):
    if hasattr(value, "item"):
        return value.item()
    raise TypeError(f"Unsupported JSON value: {type(value).__name__}")


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2,
                               allow_nan=False, default=json_default), encoding="utf-8")


def execute_example(root: Path, output: Path, scenario: str, variant: str,
                    threads: int, time_limit: int, linkage: bool = False) -> dict:
    if Path.cwd().resolve() != root.resolve():
        raise ValueError("Run this example from the DecisioWorks product root")
    if linkage and scenario != "planning":
        raise ValueError("--linkage requires --scenario planning")
    sys.path[:0] = [str(root / "DecisioCore"), str(root)]
    from toolkit import create_standard_engine
    from examples.recipe_loader import (
        context_from_recipe, load_recipe, pipeline_from_recipe,
        register_recipe_capabilities,
    )

    recipe = load_recipe("production_" + scenario)
    production = recipe["context"]["inputs"]["production"]
    config = production[scenario]
    config["solver"].update(threads=threads, time_limit=time_limit)
    config["iterations"] = 0
    # Use the configured objective weights from the first solve.
    config.pop("initial_objective_overrides", None)
    if variant == "adjusted":
        config["objective"] = (
            {"job_bias": -0.001, "waittime": 0.1} if scenario == "planning"
            else {"color": 1.0, "capacity": 0.1}
        )
    config["dispatch"] = {"result_file": str(output / "production-result.json")}
    if linkage:
        recipe["register"].append("planning_system.capability.register_planning_system_capabilities")
        recipe["pipeline"].insert(-1, "impact_analysis")
        recipe["context"]["inputs"]["planning_system"] = {
            "report_id": "api-example-linkage",
            "build_release_package": False,
        }
    source = Path(recipe["context"]["inputs"]["data_acquisition"]["source"])
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "configuration.json", {
        "scenario": scenario, "variant": variant,
        "source": str(source.relative_to(root)),
        "constraints": config["constraints"], "objective": config["objective"],
        "solver": config["solver"], "iterations": config["iterations"],
    })
    started = time.monotonic()
    engine, registry, _, auditor = create_standard_engine()
    register_recipe_capabilities(registry, recipe)
    ctx = engine.execute_pipeline(pipeline_from_recipe(recipe), context_from_recipe(recipe))
    unchanged = hashlib.sha256(source.read_bytes()).hexdigest() == before
    if not unchanged:
        raise RuntimeError("Input database changed during execution")
    if ctx.metadata.get("errors"):
        raise RuntimeError(ctx.metadata["errors"])
    if ctx.best_solution is None or "production_analysis" not in ctx.derived:
        raise RuntimeError("Selected result or production analysis is missing")
    rows = result_rows(ctx.derived["planning_result"])
    if not (output / "production-result.json").is_file():
        raise RuntimeError("Result dispatch did not create the expected file")
    write_json(output / "solution-rows.json", rows)
    analysis = ctx.derived["production_analysis"]
    if scenario == "planning":
        report = analysis["planning"]
        for name in ("delivery_bias", "workload", "idletime"):
            analysis[name].to_csv(output / (name + ".csv"), index=True, index_label="time_unit")
        # Keep actual processing time distinct from load including setup/wait.
        analysis["analyzer"].workload(waittime=False).to_csv(
            output / "processing-load.csv", index=True, index_label="time_unit")
        audit_status = report["objective_audit_status"]
    else:
        report = analysis["changeovers"]
        audit_status = report["direction_audit_status"]
    write_json(output / "analysis.json", report)
    summary = {
        "execution_status": "ok", "scenario": scenario, "variant": variant,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "result_rows": len(rows), "input_database_unchanged": unchanged,
        "objective_audit_status": audit_status,
        "business_acceptance": "review_required",
        "data_validation": ctx.metadata.get("data_validation", {}),
        "action_statuses": [r["status"] for r in ctx.metadata.get("action_history", [])],
        "audit_record_count": len(auditor.records),
    }
    if linkage:
        write_json(output / "planning-linkage.json", ctx.derived["planning_system"])
        summary["plan_bias_count"] = len(ctx.derived["plan_biases"])
        summary["plan_signal_count"] = len(ctx.derived["plan_signals"])
        summary["release_package_requested"] = False
    write_json(output / "summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=("planning", "scheduling"), required=True)
    parser.add_argument("--variant", choices=("baseline", "adjusted"), default="baseline")
    parser.add_argument("--threads", type=positive_int, required=True,
                        help="Choose a value supported by your license and model")
    parser.add_argument("--time-limit", type=positive_int, default=60, help="Seconds per solve")
    parser.add_argument("--output-dir", type=Path, required=True, help="A new output directory")
    parser.add_argument("--linkage", action="store_true", help="Build feedback signals after planning")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    try:
        summary = execute_example(root, args.output_dir.resolve(), args.scenario,
                                  args.variant, args.threads, args.time_limit, args.linkage)
    except Exception as exc:
        print(f"API example failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
