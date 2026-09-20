"""Run from a host application using its selected Python environment."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def run_case(product_root, config, output, source=None):
    starter = Path(__file__).resolve().parents[1]
    output = Path(output).resolve()
    command = [sys.executable, str(starter / "run.py"), "run", "--product-root", str(Path(product_root).resolve()),
               "--config", str(Path(config).resolve()), "--output", str(output)]
    if source is not None:
        command.extend(["--source", str(Path(source).resolve())])
    completed = subprocess.run(command, check=False, text=True, encoding="utf-8", capture_output=True,
                               env=dict(os.environ, PYTHONUTF8="1"))
    if completed.returncode:
        raise RuntimeError("Decision run failed; review the selected output directory and invocation arguments")
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    if summary.get("execution_status") != "ok" or summary.get("required_outputs_status") != "complete":
        raise RuntimeError("Required decision output is incomplete")
    rows = json.loads((output / "solution-rows.json").read_text(encoding="utf-8"))
    return summary, rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product-root", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--source")
    args = parser.parse_args()
    summary, rows = run_case(args.product_root, args.config, args.output, args.source)
    print(json.dumps({"run_id": summary["run_id"], "result_rows": len(rows),
                      "business_acceptance": summary["business_acceptance"]}, indent=2))
