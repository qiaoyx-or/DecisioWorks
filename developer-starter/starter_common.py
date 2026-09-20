"""Application-side configuration, reports, and comparison helpers."""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile

FORMAT = "DecisioWorks.starter.v1"
TIME_UNITS = {"dataset_base_time", "seconds", "minutes", "hours"}


class InputError(ValueError):
    pass


def load_json(path):
    def reject(value):
        raise InputError("JSON numbers must be finite")

    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise InputError("Duplicate JSON key: " + key)
            result[key] = value
        return result

    return json.loads(Path(path).read_text(encoding="utf-8-sig"),
                      parse_constant=reject, object_pairs_hook=unique_pairs)


def json_value(value):
    if hasattr(value, "item"):
        return value.item()
    raise TypeError("Unsupported JSON value: " + type(value).__name__)


def save_json(path, value):
    path = Path(path)
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False, default=json_value) + "\n"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix="." + path.name + ".", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def digest(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def allowed_keys(value, keys, label):
    if not isinstance(value, dict):
        raise InputError(label + " must be an object")
    extra = set(value) - set(keys)
    if extra:
        raise InputError(label + " has unsupported fields: " + ", ".join(sorted(extra)))


def integer(value, label, minimum=1):
    if type(value) is not int or value < minimum:
        raise InputError(label + " must be an integer >= " + str(minimum))
    return value


def number(value, label):
    if type(value) not in (int, float):
        raise InputError(label + " must be a finite number")
    try:
        result = float(value)
    except OverflowError as exc:
        raise InputError(label + " exceeds the supported numeric range") from exc
    if not math.isfinite(result):
        raise InputError(label + " must be a finite number")
    return result


def project_analysis(scenario, report, unit):
    if not isinstance(report, dict):
        raise InputError("Analysis must be an object")
    try:
        if scenario == "planning":
            fields = [("demand", "fulfilment_rate", "ratio"),
                      ("demand", "final_shortage_quantity", "quantity"),
                      ("demand", "cumulative_shortage_quantity", "quantity_period_sum"),
                      ("capacity", "processing_load", unit),
                      ("capacity", "overload_quantity", unit),
                      ("capacity", "overloaded_cells", "cells")]
            metrics = {key: {"value": report[group][key], "unit": label} for group, key, label in fields}
            audit = report["objective_audit_status"]
        else:
            metrics = {}
            for direction in ("sequence", "circular"):
                configured = report.get("configured", {}).get(direction)
                if configured is not None:
                    for key in ("changes", "product_to_product_changes", "empty_transitions"):
                        metrics[direction + "_" + key] = {"value": configured["all_states"][key], "unit": "count"}
            audit = report["direction_audit_status"]
    except (KeyError, TypeError, AttributeError) as exc:
        raise InputError("Required analysis fields are missing or invalid") from exc
    if not metrics or not isinstance(audit, str) or not audit.strip():
        raise InputError("Analysis requires metrics and an audit status")
    for name, item in metrics.items():
        if hasattr(item["value"], "item"):
            item["value"] = item["value"].item()
        number(item["value"], name)
    return metrics, audit


def validate_config(config):
    allowed_keys(config, {"schema_version", "scenario", "label", "source", "time_unit_label",
                          "solver", "objective", "constraints", "scheduling", "data",
                          "hotspot_threshold", "feedback"}, "configuration")
    if type(config.get("schema_version")) is not int or config["schema_version"] != 1:
        raise InputError("schema_version must be 1")
    scenario = config.get("scenario")
    if not isinstance(scenario, str) or scenario not in {"planning", "scheduling"}:
        raise InputError("scenario must be planning or scheduling")
    for key in ("source", "label"):
        if not isinstance(config.get(key), str) or not config[key].strip():
            raise InputError(key + " must be a non-empty string")
    if not isinstance(config.get("time_unit_label"), str) or config["time_unit_label"] not in TIME_UNITS:
        raise InputError("Specify time_unit_label: dataset_base_time, seconds, minutes, or hours")
    solver = config.get("solver")
    allowed_keys(solver, {"threads", "time_limit"}, "solver")
    integer(solver.get("threads"), "solver.threads")
    integer(solver.get("time_limit"), "solver.time_limit")
    objectives = config.get("objective")
    allowed_keys(objectives, {"job_bias", "waittime"} if scenario == "planning"
                 else {"color", "capacity"}, "objective")
    if not objectives:
        raise InputError("objective must contain at least one supported material")
    for key, value in objectives.items():
        number(value, "objective." + key)
    constraints = config.get("constraints", {})
    keys = ({"enable_capacity_cons", "capacity_soft", "enable_demand_cons", "demand_cons_mode",
             "enable_kitting_cons", "enable_inventory_cons"} if scenario == "planning"
            else {"enable_capacity_cons", "enable_demand_cons", "enable_sequence_changeover_cons",
                  "enable_circular_changeover_cons"})
    allowed_keys(constraints, keys, "constraints")
    for key, value in constraints.items():
        if key == "demand_cons_mode":
            integer(value, key, 0)
            if value > 3:
                raise InputError("demand_cons_mode must be in 0..3")
        elif type(value) is not bool:
            raise InputError(key + " must be a JSON boolean, not a string")
    data = config.get("data", {})
    allowed_keys(data, {"filter_by_demand", "property_mappings"}, "data")
    if "filter_by_demand" in data and type(data["filter_by_demand"]) is not bool:
        raise InputError("filter_by_demand must be a JSON boolean")
    if "property_mappings" in data:
        mapping = data["property_mappings"]
        allowed_keys(mapping, {"color", "cap_type", "container_capacity"}, "property_mappings")
        if scenario != "scheduling" or any(not isinstance(v, str) or v not in {"property_1", "property_2", "property_3"}
                                             for v in mapping.values()):
            raise InputError("Use scheduling property mappings to property_1, property_2, or property_3")
    setup = config.get("scheduling", {})
    allowed_keys(setup, {"workcenter", "sequence_length", "cycle_count", "apply_inventory_cons"}, "scheduling")
    if setup and scenario != "scheduling":
        raise InputError("scheduling settings require the scheduling scenario")
    for key, value in setup.items():
        if key == "apply_inventory_cons":
            if type(value) is not bool:
                raise InputError(key + " must be a JSON boolean")
        else:
            integer(value, "scheduling." + key)
    threshold = number(config.get("hotspot_threshold", 0.9), "hotspot_threshold")
    if not 0 < threshold <= 1:
        raise InputError("hotspot_threshold must be greater than 0 and at most 1")
    if type(config.get("feedback", False)) is not bool:
        raise InputError("feedback must be a JSON boolean")
    if config.get("feedback") and scenario != "planning":
        raise InputError("feedback is available for planning in this starter")
    if "hotspot_threshold" in config and scenario != "planning":
        raise InputError("hotspot_threshold is available for planning in this starter")
    return config


def merge_data_settings(defaults, overrides):
    merged = {**defaults, **overrides}
    if "property_mappings" in overrides:
        merged["property_mappings"] = {**defaults.get("property_mappings", {}), **overrides["property_mappings"]}
    return merged


def output_files(config):
    names = ["configuration.json", "solution-rows.json", "analysis.json", "production-result.json", "execution.json"]
    if config["scenario"] == "planning":
        names.extend(["delivery_bias.csv", "workload.csv", "idletime.csv", "processing-load.csv", "load-hotspots.json"])
        if config.get("feedback", False):
            names.append("planning-feedback.json")
    return names


def output_manifest(folder, config):
    hashes = {}
    for name in output_files(config):
        path = Path(folder) / name
        if not path.is_file() or path.is_symlink():
            raise InputError("Required output file is missing or is a symbolic link: " + name)
        hashes[name] = digest(path)
    return hashes


def differences(before, after, prefix=""):
    result = []
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(set(before) | set(after)):
            path = prefix + "." + key if prefix else key
            if key not in before or key not in after:
                result.append({"field": path, "baseline": before.get(key), "adjusted": after.get(key)})
            else:
                result.extend(differences(before[key], after[key], path))
    elif before != after:
        result.append({"field": prefix, "baseline": before, "adjusted": after})
    return result


def read_run(folder):
    record = load_json(folder / "summary.json")
    if not isinstance(record, dict) or record.get("schema") != FORMAT or record.get("execution_status") != "ok":
        raise InputError("Comparison requires two successful starter runs")
    if record.get("kind") != "production_run":
        raise InputError("Comparison requires production results, not environment or data checks")
    if record.get("required_outputs_status") != "complete" or record.get("input_database_unchanged") is not True:
        raise InputError("Comparison requires complete outputs and unchanged input data")
    for key in ("run_id", "scenario", "time_unit_label", "engine_type", "objective_audit_status"):
        if not isinstance(record.get(key), str) or not record[key].strip():
            raise InputError("Missing or invalid run field: " + key)
    if record["scenario"] not in {"planning", "scheduling"} or record["time_unit_label"] not in TIME_UNITS:
        raise InputError("Unknown scenario or time-unit label")
    for key in ("input_sha256", "recipe_sha256"):
        if not isinstance(record.get(key), str) or not re.fullmatch(r"[0-9a-f]{64}", record[key]):
            raise InputError("Missing or invalid run hash: " + key)
    for key in ("data_settings", "runtime_versions", "metrics"):
        if not isinstance(record.get(key), dict):
            raise InputError("Missing or invalid run mapping: " + key)
    if not record["runtime_versions"] or not record["metrics"]:
        raise InputError("Runtime versions and metrics must not be empty")
    for key, metric in record["metrics"].items():
        if not isinstance(metric, dict) or not isinstance(metric.get("unit"), str) or not metric["unit"].strip():
            raise InputError("Missing or invalid metric unit: " + key)
        number(metric.get("value"), key)
    integer(record.get("result_rows"), "result_rows")
    configuration = load_json(folder / "configuration.json")
    if not isinstance(configuration, dict) or configuration.get("schema") != FORMAT:
        raise InputError("Invalid configuration record")
    requested = validate_config(configuration.get("requested"))
    if not isinstance(configuration.get("effective"), dict) or not configuration["effective"]:
        raise InputError("Merged model configuration must not be empty")
    if requested["scenario"] != record["scenario"] or requested["time_unit_label"] != record["time_unit_label"]:
        raise InputError("Configuration and summary disagree")
    if record.get("output_sha256") != output_manifest(folder, requested):
        raise InputError("Output integrity check failed; preserve the complete run or rerun with the current starter")
    rows = load_json(folder / "solution-rows.json")
    if not isinstance(rows, list) or len(rows) != record["result_rows"]:
        raise InputError("Restored row count differs from the summary")
    metrics, audit = project_analysis(record["scenario"], load_json(folder / "analysis.json"), record["time_unit_label"])
    if record["metrics"] != metrics or record["objective_audit_status"] != audit:
        raise InputError("Summary metrics or audit status disagree with analysis.json")
    return record, configuration


def application_settings(config):
    return ({"hotspot_threshold": config.get("hotspot_threshold", 0.9), "feedback": config.get("feedback", False)}
            if config["scenario"] == "planning" else {})


def compare_runs(baseline, adjusted):
    a, ac = read_run(Path(baseline))
    b, bc = read_run(Path(adjusted))
    for key in ("scenario", "input_sha256", "time_unit_label", "data_settings", "engine_type",
                "runtime_versions", "recipe_sha256"):
        if a.get(key) != b.get(key):
            raise InputError("Runs are not comparable: " + key)
    if set(a["metrics"]) != set(b["metrics"]):
        raise InputError("Metric sets differ")
    metrics = []
    for key in sorted(a["metrics"]):
        x, y = a["metrics"][key], b["metrics"][key]
        if x["unit"] != y["unit"]:
            raise InputError("Metric units differ: " + key)
        av, bv = number(x["value"], key), number(y["value"], key)
        delta = number(bv - av, "delta." + key)
        metrics.append({"metric": key, "unit": x["unit"], "baseline": av,
                        "adjusted": bv, "delta": delta})
    return {"schema": FORMAT, "kind": "comparison", "scenario": a["scenario"],
            "baseline_run_id": a["run_id"], "adjusted_run_id": b["run_id"],
            "configuration_changes": differences(ac["effective"], bc["effective"]),
            "application_configuration_changes": differences(application_settings(ac["requested"]),
                                                              application_settings(bc["requested"])),
            "output_integrity": "verified",
            "metrics": metrics, "audit_statuses": {"baseline": a["objective_audit_status"],
                                                     "adjusted": b["objective_audit_status"]},
            "business_acceptance": "review_required"}
