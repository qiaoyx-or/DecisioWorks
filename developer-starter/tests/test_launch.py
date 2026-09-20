from __future__ import annotations

from contextlib import redirect_stdout, redirect_stderr
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
import starter_common
from starter_common import FORMAT, InputError, load_json, number, save_json


class LauncherFaultTests(unittest.TestCase):
    """Unit fault injection only; these cases do not invoke a licensed model."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.product, self.output = root / "product", root / "output"
        (self.product / "DecisioCore").mkdir(parents=True)
        (self.product / "DecisioCore/toolkit.py").write_text("")
        (self.product / "requirements.txt").write_text("")
        self.args = ["check", "--product-root", str(self.product), "--output", str(self.output)]

    def invoke(self, worker_summary, exit_code=0):
        def fake_worker(*args, **kwargs):
            if isinstance(worker_summary, dict):
                worker_summary.setdefault("run_id", load_json(self.output / "request.json")["run_id"])
            save_json(self.output / "summary.json", worker_summary)
            return subprocess.CompletedProcess(args[0], exit_code)
        with patch.object(run.subprocess, "run", side_effect=fake_worker), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return run.main(self.args)

    def test_nonzero_process_cannot_leave_success_summary(self):
        status = self.invoke({"schema": FORMAT, "execution_status": "ok", "required_outputs_status": "complete"}, 7)
        self.assertEqual(status, 1)
        self.assertEqual(load_json(self.output / "summary.json")["execution_status"], "error")

    def test_malformed_worker_summary_is_runtime_error(self):
        self.assertEqual(self.invoke([]), 1)

    def test_failed_output_write_returns_error_without_traceback(self):
        with patch.object(run, "save_json", side_effect=OSError("test disk full")), redirect_stderr(io.StringIO()):
            self.assertNotEqual(run.main(self.args), 0)

    def test_huge_number_becomes_input_error(self):
        with self.assertRaises(InputError):
            number(10 ** 1000, "objective.waittime")

    def test_valid_environment_summary_succeeds(self):
        status = self.invoke({"schema": FORMAT, "execution_status": "ok", "required_outputs_status": "complete",
                              "input_database_unchanged": True})
        self.assertEqual(status, 0)

    def test_mismatched_run_id_rejected(self):
        self.assertEqual(self.invoke({"schema": FORMAT, "execution_status": "ok", "run_id": "different"}), 1)

    def test_incomplete_success_summary_rejected(self):
        self.assertEqual(self.invoke({"schema": FORMAT, "execution_status": "ok", "required_outputs_status": "incomplete"}), 1)

    def test_valid_worker_error_preserves_diagnostic(self):
        status = self.invoke({"schema": FORMAT, "execution_status": "error", "required_outputs_status": "incomplete",
                              "error_code": "STARTER_PRODUCTION_PIPELINE_FAILED"}, 1)
        self.assertEqual(status, 1)
        self.assertEqual(load_json(self.output / "summary.json")["error_code"], "STARTER_PRODUCTION_PIPELINE_FAILED")

    def test_existing_output_remains_unchanged(self):
        self.output.mkdir()
        path = self.output / "summary.json"
        save_json(path, {"existing": True})
        with redirect_stderr(io.StringIO()):
            self.assertEqual(run.main(self.args), 2)
        self.assertEqual(load_json(path), {"existing": True})

    def test_failed_atomic_replace_preserves_previous_json(self):
        path = Path(self.temp.name) / "record.json"
        save_json(path, {"version": 1})
        with patch.object(starter_common.os, "replace", side_effect=OSError("test replace failed")):
            with self.assertRaises(OSError):
                save_json(path, {"version": 2})
        self.assertEqual(load_json(path), {"version": 1})
        self.assertEqual(list(path.parent.glob(".record.json.*.tmp")), [])

    def test_nonfinite_write_preserves_previous_json(self):
        path = Path(self.temp.name) / "record.json"
        save_json(path, {"version": 1})
        with self.assertRaises(ValueError):
            save_json(path, {"bad": float("inf")})
        self.assertEqual(load_json(path), {"version": 1})


if __name__ == "__main__":
    unittest.main()
