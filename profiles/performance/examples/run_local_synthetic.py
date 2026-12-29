#!/usr/bin/env python3
"""Run the offline gate against local synthetic fixtures only.

This script never starts a server, never opens a network connection, and never
generates real load. It copies the synthetic baseline example to a temporary
directory, runs check.py, then mutates one threshold to show a failing case.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE = HERE.parent
CHECK = MODULE / "check.py"
BASELINE = HERE / "baseline"


def run(root: Path) -> tuple[int, dict]:
    proc = subprocess.run(
        [sys.executable, str(CHECK), "--root", str(root), "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    return proc.returncode, json.loads(proc.stdout)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="perf-gate-synthetic-") as tmp:
        root = Path(tmp) / "project"
        shutil.copytree(BASELINE, root)
        code, payload = run(root)
        print("compliant baseline:", code, payload["status"], "checked=", payload["checked"])
        if code != 0:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 1

        plan_path = root / "performance" / "plan.json"
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        plan["thresholds"] = [
            {
                "id": "T1",
                "budget_id": "B1",
                "metric": "latency_ms",
                "stat": "p95",
                "op": "<=",
                "value": 90,
                "unit": "ms",
                "source": "team",
                "note": "合成示例：故意设置过严阈值以演示失败。",
            }
        ]
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        code, payload = run(root)
        print("violating threshold:", code, payload["status"], "expected=", payload.get("expected_conclusion"))
        for finding in payload.get("findings", []):
            print(f"  - {finding['rule']}: {finding['message']}")
        return 0 if code == 1 else 1


if __name__ == "__main__":
    raise SystemExit(main())
