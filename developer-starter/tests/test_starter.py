from __future__ import annotations

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from extensions.load_hotspots import inspect_cells
from starter_common import (FORMAT, InputError, compare_runs, differences, load_json,
                            merge_data_settings, output_files, output_manifest, project_analysis, save_json, validate_config)
from worker import checkpoint


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.config = load_json(ROOT / "configs/planning-baseline.json")

    def test_supplied_configs(self):
        for path in (ROOT / "configs").glob("*.json"):
            with self.subTest(path=path.name):
                self.assertEqual(validate_config(load_json(path))["schema_version"], 1)

    def test_unknown_key(self):
        self.config["slvoer"] = {}
        with self.assertRaises(InputError):
            validate_config(self.config)

    def test_schema_version_requires_integer(self):
        for version in (True, 1.0, "1", 2):
            self.config["schema_version"] = version
            with self.subTest(version=version), self.assertRaises(InputError):
                validate_config(self.config)

    def test_boolean_as_thread_count(self):
        self.config["solver"]["threads"] = True
        with self.assertRaises(InputError):
            validate_config(self.config)

    def test_string_boolean(self):
        self.config["constraints"]["capacity_soft"] = "false"
        with self.assertRaises(InputError):
            validate_config(self.config)

    def test_unknown_objective(self):
        self.config["objective"]["invented_material"] = 1
        with self.assertRaises(InputError):
            validate_config(self.config)

    def test_infinite_weight(self):
        self.config["objective"]["waittime"] = float("inf")
        with self.assertRaises(InputError):
            validate_config(self.config)

    def test_zero_time_limit(self):
        self.config["solver"]["time_limit"] = 0
        with self.assertRaises(InputError):
            validate_config(self.config)

    def test_scheduling_on_planning(self):
        self.config["scheduling"] = {"workcenter": 2}
        with self.assertRaises(InputError):
            validate_config(self.config)

    def test_scheduling_feedback(self):
        value = load_json(ROOT / "configs/scheduling-baseline.json")
        value["feedback"] = True
        with self.assertRaises(InputError):
            validate_config(value)

    def test_scheduling_hotspot_setting_rejected(self):
        value = load_json(ROOT / "configs/scheduling-baseline.json")
        value["hotspot_threshold"] = 0.8
        with self.assertRaises(InputError):
            validate_config(value)

    def test_json_duplicate_and_nan(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            for text in ('{"x": 1, "x": 2}', '{"x": NaN}'):
                path.write_text(text)
                with self.assertRaises(InputError):
                    load_json(path)

    def test_top_level_list(self):
        with self.assertRaises(InputError):
            validate_config([])

    def test_unhashable_configuration_values(self):
        for key in ("scenario", "time_unit_label"):
            value = copy.deepcopy(self.config)
            value[key] = []
            with self.subTest(key=key), self.assertRaises(InputError):
                validate_config(value)

    def test_partial_property_mapping_keeps_defaults(self):
        defaults = {"filter_by_demand": True, "property_mappings": {"color": "property_1", "container_capacity": "property_3"}}
        original = copy.deepcopy(defaults)
        merged = merge_data_settings(defaults, {"property_mappings": {"color": "property_2"}})
        self.assertEqual(merged["property_mappings"], {"color": "property_2", "container_capacity": "property_3"})
        self.assertEqual(defaults, original)


class HotspotTests(unittest.TestCase):
    @staticmethod
    def cell(load, idle, identity=1):
        return {"workcenter": identity, "time_unit": 2, "planned_load": load, "signed_idle": idle}

    def test_minute_example(self):
        report = inspect_cells([self.cell(450, 30)], time_unit_label="minutes")
        self.assertEqual(report["cells"][0]["available_capacity"], 480)
        self.assertEqual(report["cells"][0]["utilization"], 0.9375)
        self.assertEqual(report["cells"][0]["status"], "hotspot")

    def test_overload(self):
        cell = inspect_cells([self.cell(500, -20)])["cells"][0]
        self.assertEqual(cell["status"], "overloaded")
        self.assertEqual(cell["overload"], 20)

    def test_zero_capacity_not_healthy_ratio(self):
        rows = inspect_cells([self.cell(0, 0), self.cell(20, -20, 2)])["cells"]
        self.assertEqual([r["status"] for r in rows], ["unavailable", "blocked"])
        self.assertTrue(all(r["utilization"] is None for r in rows))

    def test_exact_threshold(self):
        self.assertEqual(inspect_cells([self.cell(90, 10)])["cells"][0]["status"], "hotspot")

    def test_all_cells_retained(self):
        report = inspect_cells([self.cell(1, 99, i) for i in range(35)])
        self.assertEqual(report["cell_count"], 35)
        self.assertEqual(report["attention_count"], 0)

    def test_invalid_capacity(self):
        for cell in (self.cell(1, -2), self.cell(float("nan"), 1), self.cell(-1, 3)):
            with self.assertRaises(ValueError):
                inspect_cells([cell])

    def test_duplicate_cell(self):
        with self.assertRaises(ValueError):
            inspect_cells([self.cell(1, 2), self.cell(1, 2)])

    def test_empty_input(self):
        with self.assertRaises(ValueError):
            inspect_cells([])

    def test_bad_threshold(self):
        for threshold in (True, 0, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                inspect_cells([self.cell(1, 2)], threshold)


class CompareTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.left, self.right = (Path(self.temp.name) / x for x in ("before", "after"))
        self.left.mkdir()
        self.right.mkdir()
        self.record = {"schema": FORMAT, "kind": "production_run", "run_id": "sample",
                       "execution_status": "ok", "required_outputs_status": "complete",
                       "input_database_unchanged": True, "scenario": "planning", "input_sha256": "a" * 64,
                       "time_unit_label": "minutes", "data_settings": {}, "engine_type": "workshop",
                       "runtime_versions": {"python": "3.12.3"}, "recipe_sha256": "b" * 64,
                       "result_rows": 1, "objective_audit_status": "partial_verified"}
        self.analysis = {"objective_audit_status": "partial_verified",
                         "demand": {"fulfilment_rate": 1.0, "final_shortage_quantity": 0,
                                    "cumulative_shortage_quantity": 0},
                         "capacity": {"processing_load": 450, "overload_quantity": 0, "overloaded_cells": 0}}
        self.record["metrics"], _ = project_analysis("planning", self.analysis, "minutes")
        for path in (self.left, self.right):
            config = load_json(ROOT / "configs/planning-baseline.json")
            config["time_unit_label"] = "minutes"
            for name in output_files(config):
                if name.endswith(".json"):
                    save_json(path / name, {"fixture": True})
                else:
                    (path / name).write_text("time_unit,resource\n0,1\n")
            save_json(path / "solution-rows.json", [{"process": 1, "number": 1}])
            save_json(path / "analysis.json", self.analysis)
            save_json(path / "configuration.json", {"schema": FORMAT, "requested": config,
                                                     "effective": {"objective": {"waittime": 1}}})
            self.record["output_sha256"] = output_manifest(path, config)
            save_json(path / "summary.json", self.record)

    def refresh_manifest(self, folder):
        record = load_json(folder / "summary.json")
        config = load_json(folder / "configuration.json")["requested"]
        record["output_sha256"] = output_manifest(folder, config)
        save_json(folder / "summary.json", record)

    def change(self, **fields):
        value = copy.deepcopy(self.record)
        value.update(fields)
        save_json(self.right / "summary.json", value)

    def test_comparison_with_audit_preserved(self):
        analysis = copy.deepcopy(self.analysis)
        analysis["capacity"]["processing_load"] = 470
        save_json(self.right / "analysis.json", analysis)
        self.change(metrics=project_analysis("planning", analysis, "minutes")[0])
        self.refresh_manifest(self.right)
        result = compare_runs(self.left, self.right)
        load = next(row for row in result["metrics"] if row["metric"] == "processing_load")
        self.assertEqual(load["delta"], 20)
        self.assertEqual(result["audit_statuses"]["baseline"], "partial_verified")
        self.assertEqual(result["business_acceptance"], "review_required")

    def test_unsafe_comparisons_rejected(self):
        changes = [{"input_sha256": "different"}, {"time_unit_label": "seconds"},
                   {"data_settings": {"filter_by_demand": False}}, {"runtime_versions": {"python": "other"}},
                   {"recipe_sha256": "other"}, {"execution_status": "error"},
                   {"input_database_unchanged": False}, {"required_outputs_status": "incomplete"},
                   {"kind": "data_validation"}, {"scenario": "scheduling"}]
        for fields in changes:
            self.change(**fields)
            with self.subTest(fields=fields), self.assertRaises(InputError):
                compare_runs(self.left, self.right)

    def test_metric_unit_mismatch(self):
        self.change(metrics={"load": {"value": 450, "unit": "seconds"}})
        with self.assertRaises(InputError):
            compare_runs(self.left, self.right)

    def test_missing_comparison_identity_rejected(self):
        for field in ("input_sha256", "recipe_sha256", "runtime_versions", "data_settings"):
            value = copy.deepcopy(self.record)
            value.pop(field)
            for folder in (self.left, self.right):
                save_json(folder / "summary.json", value)
            with self.subTest(field=field), self.assertRaises(InputError):
                compare_runs(self.left, self.right)

    def test_empty_metric_sets_rejected(self):
        value = copy.deepcopy(self.record)
        value["metrics"] = {}
        for folder in (self.left, self.right):
            save_json(folder / "summary.json", value)
        with self.assertRaises(InputError):
            compare_runs(self.left, self.right)

    def test_truthy_readonly_value_rejected(self):
        self.change(input_database_unchanged="false")
        with self.assertRaises(InputError):
            compare_runs(self.left, self.right)

    def test_missing_result_file_rejected(self):
        (self.right / "analysis.json").unlink()
        with self.assertRaises(InputError):
            compare_runs(self.left, self.right)

    def test_changed_configuration(self):
        config = load_json(self.right / "configuration.json")
        config["effective"]["objective"]["waittime"] = 0.1
        save_json(self.right / "configuration.json", config)
        self.refresh_manifest(self.right)
        self.assertEqual(compare_runs(self.left, self.right)["configuration_changes"][0]["field"], "objective.waittime")

    def test_application_configuration_changes(self):
        config = load_json(self.right / "configuration.json")
        config["requested"].update(hotspot_threshold=0.7, feedback=False)
        save_json(self.right / "configuration.json", config)
        self.refresh_manifest(self.right)
        result = compare_runs(self.left, self.right)
        self.assertEqual(result["configuration_changes"], [])
        self.assertEqual({r["field"] for r in result["application_configuration_changes"]}, {"feedback", "hotspot_threshold"})

    def test_changed_output_rejected(self):
        save_json(self.right / "analysis.json", {"changed": True})
        with self.assertRaisesRegex(InputError, "integrity"):
            compare_runs(self.left, self.right)

    def test_summary_audit_must_match_analysis(self):
        self.change(objective_audit_status="passed")
        with self.assertRaises(InputError):
            compare_runs(self.left, self.right)

    def test_summary_metrics_must_match_analysis(self):
        metrics = copy.deepcopy(self.record["metrics"])
        metrics["fulfilment_rate"]["value"] = 0.123
        self.change(metrics=metrics)
        with self.assertRaisesRegex(InputError, "disagree"):
            compare_runs(self.left, self.right)

    def test_delta_overflow_is_rejected(self):
        for folder, value in ((self.left, -1e308), (self.right, 1e308)):
            analysis = copy.deepcopy(self.analysis)
            analysis["capacity"]["processing_load"] = value
            save_json(folder / "analysis.json", analysis)
            record = copy.deepcopy(self.record)
            record["metrics"], _ = project_analysis("planning", analysis, "minutes")
            save_json(folder / "summary.json", record)
            self.refresh_manifest(folder)
        with self.assertRaisesRegex(InputError, "delta.processing_load"):
            compare_runs(self.left, self.right)

    def test_legacy_report_without_manifest_rejected(self):
        value = copy.deepcopy(self.record)
        value.pop("output_sha256")
        save_json(self.right / "summary.json", value)
        with self.assertRaisesRegex(InputError, "rerun"):
            compare_runs(self.left, self.right)

    def test_invalid_manifest_cannot_read_external_path(self):
        self.change(output_sha256={"../outside": "c" * 64})
        with self.assertRaises(InputError):
            compare_runs(self.left, self.right)

    def test_row_count_mismatch_rejected(self):
        self.change(result_rows=2)
        with self.assertRaisesRegex(InputError, "row count"):
            compare_runs(self.left, self.right)

    def test_wrong_top_level_and_metric_shapes_rejected(self):
        for value in ([], None, {**self.record, "metrics": {"load": None}}):
            save_json(self.right / "summary.json", value)
            with self.subTest(value=value), self.assertRaises(InputError):
                compare_runs(self.left, self.right)

    def test_missing_execution_record_rejected(self):
        (self.right / "execution.json").unlink()
        with self.assertRaises(InputError):
            compare_runs(self.left, self.right)

    def test_cli_and_no_overwrite(self):
        output = Path(self.temp.name) / "comparison"
        command = [sys.executable, str(ROOT / "run.py"), "compare", "--baseline", str(self.left),
                   "--adjusted", str(self.right), "--output", str(output)]
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
        original = (output / "comparison.json").read_bytes()
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 2)
        self.assertEqual((output / "comparison.json").read_bytes(), original)

    def test_diff_handles_missing_field(self):
        self.assertEqual(differences({}, {"x": 1}), [{"field": "x", "baseline": None, "adjusted": 1}])


class CheckpointTests(unittest.TestCase):
    def test_failed_action_is_retained_with_extension_audits(self):
        context = SimpleNamespace(metadata={"action_history": [{"status": "failed"}],
                                             "errors": ["test diagnostic"]})
        auditors = {"production": SimpleNamespace(records=[{"action": "solve"}]),
                    "load_hotspots": SimpleNamespace(records=[{"action": "inspect"}])}
        with tempfile.TemporaryDirectory() as folder:
            checkpoint(Path(folder), context, auditors, "load_hotspots")
            report = load_json(Path(folder) / "execution.json")
        self.assertEqual(report["last_recorded_stage"], "load_hotspots")
        self.assertEqual(report["action_history"][0]["status"], "failed")
        self.assertEqual(report["errors"], ["test diagnostic"])
        self.assertEqual(report["extension_audit_records"]["load_hotspots"], auditors["load_hotspots"].records)


if __name__ == "__main__":
    unittest.main()
