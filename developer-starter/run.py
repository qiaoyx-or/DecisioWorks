"""Developer Starter CLI. Runtime calls execute in an isolated process."""

from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path
import subprocess
import sys
import uuid

from starter_common import FORMAT, InputError, compare_runs, digest, integer, load_json, read_run, save_json, validate_config

HERE = Path(__file__).resolve().parent


def failure_summary(output, request, code, message, **details):
    summary = {"schema": FORMAT, "run_id": request.get("run_id"), "execution_status": "error",
               "required_outputs_status": "incomplete", "error_code": code, "message": message,
               "business_acceptance": "not_evaluated", **details}
    try:
        save_json(output / "summary.json", summary)
    except OSError as exc:
        print("Could not save failure summary; the nonzero exit code is authoritative: " + str(exc), file=sys.stderr)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("check", "run"):
        sub = commands.add_parser(command)
        sub.add_argument("--product-root", type=Path, required=True, help="DecisioWorks release root")
        sub.add_argument("--output", type=Path, required=True, help="New directory; never overwritten")
        sub.add_argument("--timeout", type=int, default=240, help="Whole-process timeout in seconds")
        if command == "run":
            sub.add_argument("--config", type=Path, required=True)
            sub.add_argument("--source", type=Path, help="Override the SQLite source; relative to current directory")
            sub.add_argument("--threads", type=int)
            sub.add_argument("--time-limit", type=int)
            sub.add_argument("--validate-only", action="store_true", help="Load and validate data without solving")
    compare = commands.add_parser("compare")
    compare.add_argument("--baseline", type=Path, required=True)
    compare.add_argument("--adjusted", type=Path, required=True)
    compare.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    output = args.output.expanduser().resolve()
    created = False
    worker_started = False
    request = {}
    try:
        if output.exists():
            raise InputError("Output directory already exists; choose a new directory")
        if args.command == "compare":
            report = compare_runs(args.baseline, args.adjusted)
            output.mkdir(parents=True, exist_ok=False, mode=0o700)
            created = True
            save_json(output / "comparison.json", report)
            with (output / "comparison.csv").open("w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.DictWriter(stream, fieldnames=["metric", "unit", "baseline", "adjusted", "delta"])
                writer.writeheader()
                writer.writerows(report["metrics"])
            print("Comparison saved: " + str(output))
            return 0
        integer(args.timeout, "timeout")
        root = args.product_root.expanduser().resolve()
        if not (root / "DecisioCore/toolkit.py").is_file() or not (root / "requirements.txt").is_file():
            raise InputError("product-root must contain DecisioCore and requirements.txt")
        if output == root or output.is_relative_to((root / "DecisioCore").resolve()) or output.is_relative_to((root / "DataSets").resolve()):
            raise InputError("Use a separate output directory outside DecisioCore and DataSets")
        config, source, before = None, None, None
        if args.command == "run":
            config = load_json(args.config)
            validate_config(config)
            if args.threads is not None:
                config.setdefault("solver", {})["threads"] = args.threads
            if args.time_limit is not None:
                config.setdefault("solver", {})["time_limit"] = args.time_limit
            validate_config(config)
            source = args.source.expanduser().resolve() if args.source else (root / config["source"]).resolve()
            if not source.is_file() or source.suffix.lower() != ".db":
                raise InputError("Source must be an existing SQLite .db file")
            if Path(str(source) + "-wal").exists():
                raise InputError("Source has a WAL file; provide a consistent SQLite backup first")
            before = digest(source)
        output.mkdir(parents=True, exist_ok=False, mode=0o700)
        created = True
        request = {"schema": FORMAT, "run_id": str(uuid.uuid4()), "command": args.command,
                   "config": config, "source": str(source) if source else None,
                   "source_sha256": before, "validate_only": getattr(args, "validate_only", False)}
        save_json(output / "request.json", request)
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(root / "DecisioCore"), str(root)]),
                   PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        timed_out = False
        with (output / "runtime.log").open("w", encoding="utf-8") as log:
            try:
                worker_started = True
                proc = subprocess.run([sys.executable, str(HERE / "worker.py"), str(output)],
                                      cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT,
                                      timeout=args.timeout, check=False)
                return_code = proc.returncode
            except subprocess.TimeoutExpired:
                timed_out, return_code = True, 1
        unchanged = source is None or (source.is_file() and digest(source) == before
                                       and not Path(str(source) + "-wal").exists())
        summary_path = output / "summary.json"
        if timed_out or not summary_path.exists() or not unchanged:
            code = "PROCESS_TIMEOUT" if timed_out else "WORKER_EXITED"
            if not unchanged:
                code = "INPUT_CHANGED"
            failure_summary(output, request, code, "Run incomplete. Review runtime.log and the input snapshot.",
                            input_database_unchanged=unchanged, process_exit_code=return_code)
            return 1
        summary = load_json(summary_path)
        if (not isinstance(summary, dict) or summary.get("schema") != FORMAT
                or summary.get("run_id") != request["run_id"]
                or summary.get("execution_status") not in ("ok", "error")):
            raise InputError("Worker returned a missing, malformed or mismatched summary")
        if return_code != 0 and summary["execution_status"] == "ok":
            failure_summary(output, request, "WORKER_EXITED", "Worker exited abnormally; this run is incomplete.",
                            input_database_unchanged=unchanged, process_exit_code=return_code)
            return 1
        if summary["execution_status"] == "ok":
            if summary.get("required_outputs_status") != "complete" or summary.get("input_database_unchanged") is not True:
                raise InputError("Worker reported success with incomplete output or input checks")
            if args.command == "run" and not args.validate_only:
                read_run(output)
        print("Result: " + summary["execution_status"] + " | " + str(summary_path))
        return 0 if return_code == 0 and summary["execution_status"] == "ok" else 1
    except (InputError, OSError, ValueError, KeyError, TypeError) as exc:
        runtime_error = worker_started or (created and isinstance(exc, OSError))
        code = ("STARTER_IO_ERROR" if isinstance(exc, OSError) and created
                else "WORKER_RESULT_INVALID" if worker_started else "STARTER_INPUT_ERROR")
        if created:
            failure_summary(output, request, code, str(exc))
        print("Starter error [" + code + "]: " + str(exc), file=sys.stderr)
        return 1 if runtime_error else 2


if __name__ == "__main__":
    raise SystemExit(main())
