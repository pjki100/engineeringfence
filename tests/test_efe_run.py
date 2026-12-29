#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for tools/efe_run.py (default EFE pipeline helper)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL = REPO_ROOT / "tools" / "efe_run.py"


def run_helper(root: Path, *extra: str):
    cmd = [sys.executable, str(TOOL), "--root", str(root), *extra]
    proc = subprocess.run(
        cmd, cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8",
    )
    return proc


class EfeRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_profiles_copy_writes_outputs_and_never_passes_draft_gate(self):
        target = self.base / "project"
        shutil.copytree(REPO_ROOT / "examples" / "all-profiles", target)
        proc = run_helper(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "pass")
        self.assertEqual(data["selected"], [
            "backend", "pc", "miniapp", "performance", "api_latency", "delivery", "ui_compare", "flow_verify",
        ])
        self.assertTrue(data["acceptance_required"])
        self.assertTrue(data["acceptance_satisfied"])
        self.assertEqual(data["production_acceptance"], "not_determined")
        self.assertFalse(data["manifest_generated"])
        for p in data["profiles"]:
            self.assertEqual(p["status"], "pass")
            self.assertGreater(p["checked"], 0)
        out = target / "efe-output"
        for name in ("efe-summary.md", "efe-results.json", "pending-human.md",
                     "delivery-outputs.draft.json", "QUALITY_GATE_DECISION.draft.json",
                     "QUALITY_GATE_REPORT.draft.md"):
            self.assertTrue((out / name).is_file(), name)
        qg = json.loads((out / "QUALITY_GATE_DECISION.draft.json").read_text(encoding="utf-8"))
        self.assertFalse(qg["pass"])
        self.assertEqual(qg["review_stage"], "draft")
        delivery = json.loads((out / "delivery-outputs.draft.json").read_text(encoding="utf-8"))
        self.assertTrue(delivery["draft"])
        self.assertEqual(len(delivery["items"]), 10)
        for item in delivery["items"]:
            self.assertEqual(item["status"], "not_run")
        for p in data["profiles"]:
            self.assertTrue((target / p["raw_path"]).is_file())

    def test_generated_manifest_for_synthetic_pc_project(self):
        target = self.base / "pc-demo"
        (target / "src").mkdir(parents=True)
        (target / "package.json").write_text(
            json.dumps({"name": "demo", "dependencies": {"vue": "^3.5.0"}}), encoding="utf-8"
        )
        (target / "src" / "App.vue").write_text(
            '<template><div>ok</div></template>\n<script setup lang="ts">const a = 1</script>\n<style scoped></style>\n',
            encoding="utf-8",
        )
        proc = run_helper(target, "--out", "efe-output", "--json")
        self.assertIn(proc.returncode, (0, 1, 2, 3), proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["manifest_generated"])
        self.assertIn("pc", data["selected"])
        self.assertTrue((target / "efe-output" / "fence-profiles.json").is_file())
        self.assertFalse(data["acceptance_satisfied"])
        self.assertEqual(data["production_acceptance"], "not_determined")
        qg = json.loads((target / "efe-output" / "QUALITY_GATE_DECISION.draft.json").read_text(encoding="utf-8"))
        self.assertFalse(qg["pass"])

    def test_empty_project_is_not_applicable_not_pass(self):
        target = self.base / "empty"
        target.mkdir()
        proc = run_helper(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "not_applicable")
        self.assertEqual(data["selected"], [])
        self.assertEqual(data["production_acceptance"], "not_determined")

    def test_out_dir_escape_rejected(self):
        target = self.base / "project"
        target.mkdir()
        proc = run_helper(target, "--out", "../outside")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--out", proc.stderr)

    def test_target_project_scripts_not_executed(self):
        target = self.base / "no-exec"
        (target / "src").mkdir(parents=True)
        (target / "package.json").write_text(
            json.dumps({"name": "demo", "scripts": {"test": "node write-marker.js"}, "dependencies": {"vue": "^3.5.0"}}),
            encoding="utf-8",
        )
        (target / "write-marker.js").write_text(
            "require('fs').writeFileSync('marker.txt','ran');\n", encoding="utf-8"
        )
        (target / "src" / "App.vue").write_text(
            '<template><div>ok</div></template>\n<script setup lang="ts">const a = 1</script>\n<style scoped></style>\n',
            encoding="utf-8",
        )
        run_helper(target, "--out", "efe-output")
        self.assertFalse((target / "marker.txt").exists())
        self.assertFalse((target / "node_modules").exists())


if __name__ == "__main__":
    unittest.main()
