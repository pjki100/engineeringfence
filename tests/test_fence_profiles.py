#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Integration tests for tools/fence_profiles.py (stdlib unittest only).

Run: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

import test_fence_gate as gate_tests  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
RUNNER = REPO_ROOT / "tools" / "fence_profiles.py"
GATE = REPO_ROOT / "tools" / "fence_gate.py"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def make_tool_root(base: Path, *, copy_gate: bool = False) -> Path:
    tool_root = base / "tool"
    (tool_root / "tools").mkdir(parents=True, exist_ok=True)
    shutil.copy2(RUNNER, tool_root / "tools" / "fence_profiles.py")
    if copy_gate:
        shutil.copy2(GATE, tool_root / "tools" / "fence_gate.py")
    return tool_root


def make_real_tool_root(base: Path) -> Path:
    tool_root = base / "tool"
    (tool_root / "tools").mkdir(parents=True, exist_ok=True)
    shutil.copy2(RUNNER, tool_root / "tools" / "fence_profiles.py")
    shutil.copytree(REPO_ROOT / "profiles", tool_root / "profiles")
    return tool_root


def make_profile(
    tool_root: Path,
    name: str,
    *,
    status: str = "pass",
    exit_code: int = 0,
    checked: int = 3,
    findings=None,
    profile_name=None,
    script=None,
    extra=None,
) -> Path:
    d = tool_root / "profiles" / name
    d.mkdir(parents=True, exist_ok=True)
    write(d / "README.md", "# profile %s\n" % name)
    write(d / "test_check.py", "import unittest\n")
    if script is None:
        payload = {
            "profile": profile_name or name,
            "status": status,
            "checked": checked,
            "findings": findings if findings is not None else [],
        }
        if extra:
            payload.update(extra)
        script = "import json, sys\nprint(json.dumps(%r))\nsys.exit(%d)\n" % (payload, exit_code)
    write(d / "check.py", script)
    return d


def write_manifest(target_root: Path, data: dict, name: str = "fence-profiles.json") -> None:
    write(target_root / name, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def run_runner(tool_root: Path, target_root: Path, *args: str):
    cmd = [
        sys.executable,
        str(tool_root / "tools" / "fence_profiles.py"),
        "--root",
        str(target_root),
        "--json",
    ] + list(args)
    p = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        data = json.loads(p.stdout)
    except Exception:
        data = None
    return p.returncode, data, p.stdout, p.stderr


def copy_tree_contents(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        target = dst / item.name
        if item.is_dir():
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)


class FenceProfilesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.tool_root = make_tool_root(self.base)
        self.target_root = self.base / "target"
        self.target_root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_pass_profile(self):
        make_profile(self.tool_root, "pc", status="pass", checked=3)
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["status"], "pass")
        self.assertEqual(data["selected"], ["pc"])
        self.assertEqual(data["profiles"][0]["profile"], "pc")
        self.assertEqual(data["profiles"][0]["status"], "pass")
        self.assertEqual(data["profiles"][0]["checked"], 3)
        self.assertEqual(data["profiles"][0]["findings"], [])
        self.assertTrue(data["declaration_consistent"])
        self.assertEqual(data["gate"]["status"], "not_checked")
        self.assertEqual(data["scope"], "profiles_only")
        self.assertEqual(data["production_acceptance"], "not_determined")

    def test_all_whitelist_profiles_accepted(self):
        names = ["backend", "pc", "miniapp", "performance", "api_latency", "delivery", "ui_compare", "flow_verify"]
        for name in names:
            make_profile(self.tool_root, name, status="pass", checked=1)
        write_manifest(self.target_root, {"schema_version": 1, "profiles": names})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["selected"], names)
        self.assertEqual([p["profile"] for p in data["profiles"]], names)

    def test_fail_profile(self):
        finding = {"rule": "PC-001", "path": "src/a.ts", "line": 3, "message": "修复该问题"}
        make_profile(self.tool_root, "pc", status="fail", exit_code=1, checked=2, findings=[finding])
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(data["status"], "fail")
        self.assertEqual(data["profiles"][0]["findings"], [finding])
        self.assertTrue(data["declaration_consistent"])

    def test_not_applicable_profile(self):
        make_profile(self.tool_root, "pc", status="not_applicable", exit_code=3, checked=0)
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 3, out + err)
        self.assertEqual(data["status"], "not_applicable")
        self.assertEqual(data["profiles"][0]["status"], "not_applicable")

    def test_error_profile(self):
        make_profile(self.tool_root, "pc", status="error", exit_code=2, checked=0)
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["profiles"][0]["status"], "error")

    def test_empty_scan_rejected(self):
        make_profile(self.tool_root, "pc", status="pass", exit_code=0, checked=0)
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(data["status"], "fail")
        self.assertFalse(data["declaration_consistent"])
        self.assertTrue(any("空扫" in e for e in data["profiles"][0]["errors"]))

    def test_pass_with_findings_contradiction(self):
        finding = {"rule": "PC-001", "path": "src/a.ts", "line": 1, "message": "修复"}
        make_profile(self.tool_root, "pc", status="pass", exit_code=0, checked=2, findings=[finding])
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertFalse(data["declaration_consistent"])

    def test_fail_without_findings_contradiction(self):
        make_profile(self.tool_root, "pc", status="fail", exit_code=1, checked=2, findings=[])
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertFalse(data["declaration_consistent"])

    def test_exit_status_mismatch(self):
        make_profile(self.tool_root, "pc", status="pass", exit_code=1, checked=2)
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertFalse(data["declaration_consistent"])

    def test_profile_name_mismatch(self):
        make_profile(self.tool_root, "pc", status="pass", checked=2, profile_name="backend")
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertFalse(data["declaration_consistent"])

    def test_invalid_json_output(self):
        make_profile(self.tool_root, "pc", script="print('not json')\n")
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["status"], "error")
        self.assertFalse(data["declaration_consistent"])

    def test_invalid_finding_path(self):
        finding = {"rule": "R", "path": "../outside.ts", "line": 1, "message": "修复"}
        make_profile(self.tool_root, "pc", status="pass", checked=2, findings=[finding])
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertFalse(data["declaration_consistent"])

    def test_invalid_finding_line(self):
        finding = {"rule": "R", "path": "src/a.ts", "line": "1", "message": "修复"}
        make_profile(self.tool_root, "pc", status="pass", checked=2, findings=[finding])
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertFalse(data["declaration_consistent"])

    def test_missing_package(self):
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["errors"][0]["code"], "E_PROFILE_PACKAGE")

    def test_missing_profile_file(self):
        d = make_profile(self.tool_root, "pc", status="pass", checked=2)
        (d / "test_check.py").unlink()
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_PROFILE_PACKAGE")

    def test_unknown_profile(self):
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["evil"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_PROFILE_UNKNOWN")

    def test_duplicate_profile(self):
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc", "pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_MANIFEST")

    def test_manifest_schema_errors(self):
        cases = [
            {"profiles": ["pc"]},
            {"schema_version": 2, "profiles": ["pc"]},
            {"schema_version": 1, "profiles": "pc"},
            {"schema_version": 1, "profiles": ["pc"], "unknown": 1},
            {"schema_version": 1, "profiles": ["pc"], "decision": 1},
            {"schema_version": 1, "profiles": ["pc"], "expected_head": "abc"},
        ]
        for i, manifest in enumerate(cases):
            with self.subTest(i=i):
                write_manifest(self.target_root, manifest)
                code, data, out, err = run_runner(self.tool_root, self.target_root)
                self.assertEqual(code, 2, out + err)
                self.assertEqual(data["status"], "error")

    def test_empty_profiles_not_applicable(self):
        write_manifest(self.target_root, {"schema_version": 1, "profiles": []})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 3, out + err)
        self.assertEqual(data["status"], "not_applicable")
        self.assertEqual(data["selected"], [])
        self.assertEqual(data["profiles"], [])
        self.assertTrue(any("profiles 为空" in w for w in data["warnings"]))

    def test_manifest_path_escape(self):
        write_manifest(self.base, {"schema_version": 1, "profiles": []}, name="outside.json")
        code, data, out, err = run_runner(self.tool_root, self.target_root, "--manifest", "../outside.json")
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_PATH_ESCAPE")

    def test_tool_target_separation(self):
        code, data, out, err = run_runner(self.tool_root, self.tool_root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_SEPARATION")
        code, data, out, err = run_runner(self.tool_root, self.base)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_SEPARATION")

    def test_target_scripts_not_executed(self):
        marker = self.target_root / "pwned.txt"
        write(
            self.target_root / "profiles" / "pc" / "check.py",
            "from pathlib import Path\nPath(%r).write_text('pwned')\n" % str(marker),
        )
        write(
            self.target_root / "sitecustomize.py",
            "from pathlib import Path\nPath(%r).write_text('pwned')\n" % str(marker),
        )
        make_profile(self.tool_root, "pc", status="pass", checked=2)
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertFalse(marker.exists())

    def test_profile_receives_root_and_json(self):
        script = (
            "import json, sys\n"
            "assert '--root' in sys.argv and '--json' in sys.argv\n"
            "root = sys.argv[sys.argv.index('--root') + 1]\n"
            "assert root == %r\n"
            "print(json.dumps({'profile': 'pc', 'status': 'pass', 'checked': 1, 'findings': []}))\n"
            "sys.exit(0)\n"
        ) % str(self.target_root)
        make_profile(self.tool_root, "pc", script=script)
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)

    def test_profile_timeout(self):
        make_profile(self.tool_root, "pc", script="import time\ntime.sleep(2)\n")
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root, "--timeout", "1")
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["status"], "error")
        self.assertTrue(any("超时" in e for e in data["profiles"][0]["errors"]))

    def test_gate_integration_pass(self):
        self.tool_root = make_tool_root(self.base / "tool_with_gate", copy_gate=True)
        make_profile(self.tool_root, "pc", status="pass", checked=2)
        gate_tests.make_fixture(self.target_root)
        write_manifest(self.target_root, {
            "schema_version": 1,
            "profiles": ["pc"],
            "decision": gate_tests.SUB + "/QUALITY_GATE_DECISION.json",
            "expected_head": gate_tests.HEAD,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["status"], "pass")
        self.assertEqual(data["scope"], "profiles_and_material_gate")
        self.assertEqual(data["gate"]["status"], "pass")
        self.assertEqual(data["gate"]["exit_code"], 0)
        self.assertEqual(data["production_acceptance"], "not_determined")

    def test_gate_integration_rejected(self):
        self.tool_root = make_tool_root(self.base / "tool_with_gate", copy_gate=True)
        make_profile(self.tool_root, "pc", status="pass", checked=2)
        gate_tests.make_fixture(self.target_root)
        dpath = self.target_root / gate_tests.SUB / "QUALITY_GATE_DECISION.json"
        d = json.loads(dpath.read_text(encoding="utf-8"))
        d["blocker_count"] = 1
        dpath.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        write_manifest(self.target_root, {
            "schema_version": 1,
            "profiles": ["pc"],
            "decision": gate_tests.SUB + "/QUALITY_GATE_DECISION.json",
            "expected_head": gate_tests.HEAD,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(data["status"], "fail")
        self.assertEqual(data["gate"]["status"], "fail")
        self.assertEqual(data["gate"]["exit_code"], 1)

    def test_gate_integration_missing_decision(self):
        self.tool_root = make_tool_root(self.base / "tool_with_gate", copy_gate=True)
        make_profile(self.tool_root, "pc", status="pass", checked=2)
        write_manifest(self.target_root, {
            "schema_version": 1,
            "profiles": ["pc"],
            "decision": "verification/missing/QUALITY_GATE_DECISION.json",
            "expected_head": gate_tests.HEAD,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["gate"]["status"], "error")
        self.assertEqual(data["gate"]["exit_code"], 2)

    def test_performance_baseline_not_acceptance_when_required(self):
        make_profile(
            self.tool_root, "performance", status="pass", checked=5,
            extra={"actual_conclusion": "baseline_established", "expected_conclusion": "baseline_established"},
        )
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["performance"], "require_acceptance": True,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(data["status"], "fail")
        self.assertTrue(data["acceptance_required"])
        self.assertFalse(data["acceptance_satisfied"])
        self.assertEqual(data["profiles"][0]["status"], "pass")
        self.assertEqual(data["profiles"][0]["acceptance_status"], "baseline_only")
        self.assertFalse(data["profiles"][0]["acceptance_ok"])
        self.assertIn("E_ACCEPTANCE_REQUIRED", {e["code"] for e in data["errors"]})

    def test_performance_baseline_runnable_without_acceptance_requirement(self):
        make_profile(
            self.tool_root, "performance", status="pass", checked=5,
            extra={"actual_conclusion": "baseline_established", "expected_conclusion": "baseline_established"},
        )
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["performance"], "require_acceptance": False,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["status"], "pass")
        self.assertFalse(data["acceptance_required"])
        self.assertFalse(data["acceptance_satisfied"])
        self.assertEqual(data["profiles"][0]["acceptance_status"], "baseline_only")
        self.assertTrue(any("仅建立基线" in w for w in data["warnings"]))

    def test_performance_acceptance_pass_when_required(self):
        make_profile(
            self.tool_root, "performance", status="pass", checked=5,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        make_profile(
            self.tool_root, "delivery", status="pass", checked=10,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["performance", "delivery"], "require_acceptance": True,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["status"], "pass")
        self.assertTrue(data["acceptance_required"])
        self.assertTrue(data["acceptance_satisfied"])
        self.assertTrue(data["delivery_required"])
        self.assertTrue(data["delivery_satisfied"])
        by_name = {p["profile"]: p for p in data["profiles"]}
        self.assertEqual(by_name["performance"]["acceptance_status"], "accepted")
        self.assertEqual(by_name["delivery"]["acceptance_status"], "accepted")

    def test_performance_only_omitted_require_acceptance_is_preflight_not_satisfied(self):
        make_profile(
            self.tool_root, "performance", status="pass", checked=5,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        for manifest in (
            {"schema_version": 1, "profiles": ["performance"]},
            {"schema_version": 1, "profiles": ["performance"], "require_acceptance": False},
        ):
            with self.subTest(manifest=manifest):
                write_manifest(self.target_root, manifest)
                code, data, out, err = run_runner(self.tool_root, self.target_root)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(data["status"], "pass")
                self.assertFalse(data["acceptance_required"])
                self.assertFalse(data["acceptance_satisfied"])
                self.assertFalse(data["api_latency_required"])
                self.assertFalse(data["api_latency_satisfied"])
                self.assertFalse(data["delivery_required"])
                self.assertFalse(data["delivery_satisfied"])
                self.assertEqual(data["profiles"][0]["acceptance_status"], "accepted")
                self.assertTrue(data["profiles"][0]["acceptance_ok"])
                self.assertTrue(any("仅执行预检" in w and "acceptance_satisfied=false" in w for w in data["warnings"]))

    def test_performance_backend_without_api_latency_omitted_require_acceptance_not_satisfied(self):
        make_profile(
            self.tool_root, "performance", status="pass", checked=5,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        make_profile(self.tool_root, "backend", status="pass", checked=9)
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["performance", "backend"]})
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["status"], "pass")
        self.assertFalse(data["acceptance_required"])
        self.assertFalse(data["acceptance_satisfied"])
        self.assertFalse(data["api_latency_required"])
        self.assertFalse(data["api_latency_satisfied"])
        self.assertFalse(data["delivery_required"])
        self.assertFalse(data["delivery_satisfied"])
        by_name = {p["profile"]: p for p in data["profiles"]}
        self.assertEqual(by_name["performance"]["acceptance_status"], "accepted")
        self.assertTrue(by_name["performance"]["acceptance_ok"])
        self.assertTrue(any("非接口验收" in w for w in data["warnings"]))

    def test_require_acceptance_cli_flag_prevents_omitted_field_downgrade(self):
        make_profile(
            self.tool_root, "performance", status="pass", checked=5,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        for manifest in (
            {"schema_version": 1, "profiles": ["performance"]},
            {"schema_version": 1, "profiles": ["performance"], "require_acceptance": False},
        ):
            with self.subTest(manifest=manifest):
                write_manifest(self.target_root, manifest)
                code, data, out, err = run_runner(
                    self.tool_root, self.target_root, "--require-acceptance",
                )
                self.assertEqual(code, 1, out + err)
                self.assertEqual(data["status"], "fail")
                self.assertTrue(data["acceptance_required"])
                self.assertTrue(data["delivery_required"])
                self.assertFalse(data["delivery_satisfied"])
                self.assertFalse(data["acceptance_satisfied"])
                self.assertIn("E_DELIVERY_REQUIRED", {e["code"] for e in data["errors"]})
                self.assertTrue(any("--require-acceptance" in w for w in data["warnings"]))

    def test_require_acceptance_cli_flag_formal_positive_with_omitted_field(self):
        copy_tree_contents(REPO_ROOT / "examples" / "all-profiles", self.target_root)
        manifest_path = self.target_root / "fence-profiles.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest.pop("require_acceptance", None)
        write_manifest(self.target_root, manifest)
        code, data, out, err = run_runner(REPO_ROOT, self.target_root, "--require-acceptance")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["status"], "pass")
        self.assertTrue(data["acceptance_required"])
        self.assertTrue(data["acceptance_satisfied"])
        self.assertTrue(data["api_latency_required"])
        self.assertTrue(data["api_latency_satisfied"])
        self.assertTrue(data["delivery_required"])
        self.assertTrue(data["delivery_satisfied"])

    def test_require_acceptance_cli_flag_formal_negative_missing_api_latency_and_delivery(self):
        copy_tree_contents(REPO_ROOT / "examples" / "all-profiles", self.target_root)
        manifest_path = self.target_root / "fence-profiles.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest.pop("require_acceptance", None)
        manifest["profiles"] = ["performance", "backend"]
        manifest["profile_roots"] = {"performance": ".", "backend": "backend"}
        write_manifest(self.target_root, manifest)
        code, data, out, err = run_runner(REPO_ROOT, self.target_root, "--require-acceptance")
        self.assertEqual(code, 1, out + err)
        self.assertEqual(data["status"], "fail")
        self.assertTrue(data["acceptance_required"])
        self.assertTrue(data["api_latency_required"])
        self.assertFalse(data["api_latency_satisfied"])
        self.assertTrue(data["delivery_required"])
        self.assertFalse(data["delivery_satisfied"])
        self.assertFalse(data["acceptance_satisfied"])
        codes = {e["code"] for e in data["errors"]}
        self.assertIn("E_API_LATENCY_REQUIRED", codes)
        self.assertIn("E_DELIVERY_REQUIRED", codes)

    def test_require_acceptance_without_conclusion_profile_rejected(self):
        make_profile(self.tool_root, "miniapp", status="pass", checked=5)
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["miniapp"], "require_acceptance": True,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(data["status"], "fail")
        self.assertFalse(data["acceptance_satisfied"])
        self.assertIn("E_ACCEPTANCE_REQUIRED", {e["code"] for e in data["errors"]})

    def test_require_acceptance_with_miniapp_and_performance_acceptance_pass(self):
        make_profile(self.tool_root, "miniapp", status="pass", checked=5)
        make_profile(
            self.tool_root, "performance", status="pass", checked=5,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        make_profile(
            self.tool_root, "delivery", status="pass", checked=10,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["miniapp", "performance", "delivery"], "require_acceptance": True,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertTrue(data["acceptance_satisfied"])

    def test_require_acceptance_with_performance_baseline_and_miniapp_pass_rejected(self):
        make_profile(self.tool_root, "miniapp", status="pass", checked=5)
        make_profile(
            self.tool_root, "performance", status="pass", checked=5,
            extra={"actual_conclusion": "baseline_established", "expected_conclusion": "baseline_established"},
        )
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["miniapp", "performance"], "require_acceptance": True,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertFalse(data["acceptance_satisfied"])
        self.assertIn("E_ACCEPTANCE_REQUIRED", {e["code"] for e in data["errors"]})

    def test_manifest_require_acceptance_must_be_bool(self):
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["pc"], "require_acceptance": "yes",
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_MANIFEST")

    def test_real_performance_baseline_not_acceptance(self):
        src = REPO_ROOT / "profiles" / "performance" / "examples" / "baseline" / "performance"
        shutil.copytree(src, self.target_root / "performance")
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["performance"], "require_acceptance": True,
        })
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(data["profiles"][0]["status"], "pass")
        self.assertEqual(data["profiles"][0]["acceptance_status"], "baseline_only")
        self.assertFalse(data["acceptance_satisfied"])
        self.assertIn("E_ACCEPTANCE_REQUIRED", {e["code"] for e in data["errors"]})

    def test_real_performance_acceptance_pass(self):
        src = REPO_ROOT / "profiles" / "performance" / "examples" / "acceptance" / "performance"
        shutil.copytree(src, self.target_root / "performance")
        copy_tree_contents(
            REPO_ROOT / "profiles" / "delivery" / "examples" / "pass-acceptance",
            self.target_root / "delivery",
        )
        write_manifest(self.target_root, {
            "schema_version": 1,
            "profiles": ["performance", "delivery"],
            "profile_roots": {"performance": "performance", "delivery": "delivery"},
            "require_acceptance": True,
        })
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 0, out + err)
        by_name = {p["profile"]: p for p in data["profiles"]}
        self.assertEqual(by_name["performance"]["status"], "pass")
        self.assertEqual(by_name["performance"]["acceptance_status"], "accepted")
        self.assertEqual(by_name["delivery"]["status"], "pass")
        self.assertEqual(by_name["delivery"]["acceptance_status"], "accepted")
        self.assertTrue(data["acceptance_satisfied"])

    def test_real_performance_not_applicable(self):
        copy_tree_contents(REPO_ROOT / "profiles" / "performance" / "examples" / "not-applicable", self.target_root)
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["performance"], "require_acceptance": False,
        })
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 3, out + err)
        self.assertEqual(data["status"], "not_applicable")
        self.assertEqual(data["profiles"][0]["status"], "not_applicable")

    def test_real_performance_fail_missing_baseline(self):
        src = REPO_ROOT / "profiles" / "performance" / "examples" / "fail-missing-baseline" / "performance"
        shutil.copytree(src, self.target_root / "performance")
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["performance"], "require_acceptance": True,
        })
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(data["profiles"][0]["status"], "fail")
        self.assertTrue(data["profiles"][0]["findings"])

    def test_real_miniapp_compliant_pass(self):
        copy_tree_contents(REPO_ROOT / "profiles" / "miniapp" / "examples" / "compliant", self.target_root)
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["miniapp"], "require_acceptance": False,
        })
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["profiles"][0]["status"], "pass")
        self.assertEqual(data["profiles"][0]["acceptance_status"], "not_reported")
        self.assertTrue(any("uni-app→mp-weixin" in w for w in data["warnings"]))

    def test_real_miniapp_violating_fail(self):
        copy_tree_contents(REPO_ROOT / "profiles" / "miniapp" / "examples" / "violating", self.target_root)
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["miniapp"], "require_acceptance": False,
        })
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(data["profiles"][0]["status"], "fail")
        self.assertTrue(data["profiles"][0]["findings"])

    def test_real_miniapp_native_not_applicable(self):
        write(self.target_root / "app.json", '{"pages": ["pages/index/index"]}\n')
        write(self.target_root / "app.js", "App({});\n")
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["miniapp"], "require_acceptance": False,
        })
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 3, out + err)
        self.assertEqual(data["status"], "not_applicable")
        self.assertEqual(data["profiles"][0]["status"], "not_applicable")

    def test_profile_roots_routing(self):
        names = ["backend", "pc", "miniapp", "performance"]
        roots = {"backend": "apps/backend", "pc": "apps/pc", "miniapp": "apps/miniapp"}
        for name in names:
            expected = self.target_root / roots.get(name, ".")
            if name != "performance":
                expected.mkdir(parents=True, exist_ok=True)
            script = (
                "import json, sys\n"
                "root = sys.argv[sys.argv.index('--root') + 1]\n"
                "assert root == %r, root\n"
                "print(json.dumps({'profile': %r, 'status': 'pass', 'checked': 1, 'findings': []}))\n"
                "sys.exit(0)\n"
            ) % (str(expected), name)
            make_profile(self.tool_root, name, script=script)
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": names, "profile_roots": roots,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["profile_roots"], {
            "backend": "apps/backend", "pc": "apps/pc", "miniapp": "apps/miniapp", "performance": ".",
        })
        by_name = {p["profile"]: p for p in data["profiles"]}
        self.assertEqual(by_name["backend"]["root"], "apps/backend")
        self.assertEqual(by_name["pc"]["root"], "apps/pc")
        self.assertEqual(by_name["miniapp"]["root"], "apps/miniapp")
        self.assertEqual(by_name["performance"]["root"], ".")

    def test_profile_roots_normalizes_dot_slash(self):
        sub = self.target_root / "sub"
        sub.mkdir()
        script = (
            "import json, sys\n"
            "root = sys.argv[sys.argv.index('--root') + 1]\n"
            "assert root == %r, root\n"
            "print(json.dumps({'profile': 'pc', 'status': 'pass', 'checked': 1, 'findings': []}))\n"
            "sys.exit(0)\n"
        ) % str(sub)
        make_profile(self.tool_root, "pc", script=script)
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["pc"], "profile_roots": {"pc": "./sub"},
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["profile_roots"], {"pc": "sub"})
        self.assertEqual(data["profiles"][0]["root"], "sub")

    def test_profile_roots_schema_and_path_errors(self):
        make_profile(self.tool_root, "backend", status="pass", checked=1)
        cases = [
            ({"schema_version": 1, "profiles": ["backend"], "profile_roots": []}, "E_MANIFEST"),
            ({"schema_version": 1, "profiles": ["backend"], "profile_roots": {"evil": "."}}, "E_MANIFEST"),
            ({"schema_version": 1, "profiles": ["backend"], "profile_roots": {"pc": "."}}, "E_MANIFEST"),
            ({"schema_version": 1, "profiles": ["backend"], "profile_roots": {"backend": ""}}, "E_MANIFEST"),
            ({"schema_version": 1, "profiles": ["backend"], "profile_roots": {"backend": 1}}, "E_MANIFEST"),
            ({"schema_version": 1, "profiles": ["backend"], "profile_roots": {"backend": "../outside"}}, "E_PATH_ESCAPE"),
            ({"schema_version": 1, "profiles": ["backend"], "profile_roots": {"backend": "/abs"}}, "E_PATH_ESCAPE"),
            ({"schema_version": 1, "profiles": ["backend"], "profile_roots": {"backend": "C:\\abs"}}, "E_PATH_ESCAPE"),
            ({"schema_version": 1, "profiles": ["backend"], "profile_roots": {"backend": "a/../b"}}, "E_PATH_ESCAPE"),
        ]
        for i, (manifest, expected_code) in enumerate(cases):
            with self.subTest(i=i):
                write_manifest(self.target_root, manifest)
                code, data, out, err = run_runner(self.tool_root, self.target_root)
                self.assertEqual(code, 2, out + err)
                self.assertEqual(data["status"], "error")
                self.assertEqual(data["errors"][0]["code"], expected_code)

    def test_profile_roots_missing_directory(self):
        make_profile(self.tool_root, "backend", status="pass", checked=1)
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["backend"], "profile_roots": {"backend": "missing"},
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_PROFILE_ROOT")

    def test_profile_roots_symlink_escape(self):
        outside = self.base / "outside"
        outside.mkdir()
        link = self.target_root / "link"
        try:
            os.symlink(outside, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlink not supported on this platform")
        make_profile(self.tool_root, "pc", status="pass", checked=1)
        write_manifest(self.target_root, {
            "schema_version": 1, "profiles": ["pc"], "profile_roots": {"pc": "link"},
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_PATH_ESCAPE")

    def test_real_backend_minimal_pass(self):
        copy_tree_contents(REPO_ROOT / "profiles" / "backend" / "examples" / "minimal", self.target_root)
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["backend"]})
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["profiles"][0]["status"], "pass")
        self.assertEqual(data["profiles"][0]["checked"], 10)
        self.assertEqual(data["profiles"][0]["findings"], [])

    def test_real_pc_compliant_pass(self):
        copy_tree_contents(REPO_ROOT / "profiles" / "pc" / "examples" / "compliant", self.target_root)
        write_manifest(self.target_root, {"schema_version": 1, "profiles": ["pc"]})
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["profiles"][0]["status"], "pass")
        self.assertEqual(data["profiles"][0]["checked"], 14)
        self.assertEqual(data["profiles"][0]["findings"], [])

    def test_real_each_profile_violating_fails(self):
        cases = {
            "backend": ("profiles/backend/examples/violating", "backend"),
            "pc": ("profiles/pc/examples/violating", "pc"),
            "miniapp": ("profiles/miniapp/examples/violating", "miniapp"),
            "performance": ("profiles/performance/examples/fail-missing-baseline/performance", "."),
            "api_latency": ("profiles/api_latency/examples/fail-fallback-slow", "."),
            "delivery": ("profiles/delivery/examples/fail-pending-pr", "."),
        }
        for name, (rel, root_rel) in cases.items():
            with self.subTest(profile=name):
                target = self.base / ("bad_" + name)
                target.mkdir()
                if name == "performance":
                    shutil.copytree(REPO_ROOT / rel, target / "performance")
                elif root_rel == ".":
                    copy_tree_contents(REPO_ROOT / rel, target)
                else:
                    shutil.copytree(REPO_ROOT / rel, target / root_rel)
                write_manifest(target, {
                    "schema_version": 1,
                    "profiles": [name],
                    "profile_roots": {name: root_rel},
                })
                code, data, out, err = run_runner(REPO_ROOT, target)
                self.assertEqual(code, 1, out + err)
                self.assertEqual(data["status"], "fail")
                self.assertEqual(data["profiles"][0]["status"], "fail")
                self.assertTrue(data["profiles"][0]["findings"])

    def test_real_each_profile_empty_not_applicable(self):
        for name in ["backend", "pc", "miniapp", "performance", "api_latency", "delivery"]:
            with self.subTest(profile=name):
                target = self.base / ("empty_" + name)
                target.mkdir()
                write_manifest(target, {"schema_version": 1, "profiles": [name]})
                code, data, out, err = run_runner(REPO_ROOT, target)
                self.assertEqual(code, 3, out + err)
                self.assertEqual(data["status"], "not_applicable")
                self.assertEqual(data["profiles"][0]["status"], "not_applicable")
                self.assertEqual(data["profiles"][0]["checked"], 0)

    def test_backend_acceptance_requires_api_latency(self):
        make_profile(
            self.tool_root, "backend", status="pass", checked=9,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        make_profile(
            self.tool_root, "delivery", status="pass", checked=10,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        write_manifest(self.target_root, {
            "schema_version": 1,
            "profiles": ["backend", "delivery"],
            "require_acceptance": True,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(data["status"], "fail")
        self.assertTrue(data["api_latency_required"])
        self.assertFalse(data["api_latency_satisfied"])
        self.assertIn("E_API_LATENCY_REQUIRED", {e["code"] for e in data["errors"]})

    def test_backend_acceptance_with_api_latency_and_delivery_passes(self):
        for name, checked in (("backend", 9), ("api_latency", 2), ("delivery", 10)):
            make_profile(
                self.tool_root, name, status="pass", checked=checked,
                extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
            )
        write_manifest(self.target_root, {
            "schema_version": 1,
            "profiles": ["backend", "api_latency", "delivery"],
            "require_acceptance": True,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(data["status"], "pass")
        self.assertTrue(data["acceptance_satisfied"])
        self.assertTrue(data["api_latency_satisfied"])
        self.assertTrue(data["delivery_satisfied"])

    def test_backend_acceptance_api_latency_fail_rejected(self):
        make_profile(
            self.tool_root, "backend", status="pass", checked=9,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        make_profile(
            self.tool_root, "api_latency", status="fail", exit_code=1, checked=2,
            findings=[{"rule": "API-TIME-001", "path": "api-samples.csv", "line": 2, "message": "超限"}],
            extra={"actual_conclusion": "fail", "expected_conclusion": "pass"},
        )
        make_profile(
            self.tool_root, "delivery", status="pass", checked=10,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        write_manifest(self.target_root, {
            "schema_version": 1,
            "profiles": ["backend", "api_latency", "delivery"],
            "require_acceptance": True,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertFalse(data["api_latency_satisfied"])
        self.assertIn("E_API_LATENCY_REQUIRED", {e["code"] for e in data["errors"]})

    def test_backend_static_precheck_without_acceptance_warns(self):
        make_profile(self.tool_root, "backend", status="pass", checked=9)
        write_manifest(self.target_root, {
            "schema_version": 1,
            "profiles": ["backend"],
            "require_acceptance": False,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertFalse(data["api_latency_required"])
        self.assertTrue(any("非接口验收" in w for w in data["warnings"]))

    def test_acceptance_requires_delivery(self):
        make_profile(
            self.tool_root, "performance", status="pass", checked=5,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        write_manifest(self.target_root, {
            "schema_version": 1,
            "profiles": ["performance"],
            "require_acceptance": True,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertFalse(data["delivery_satisfied"])
        self.assertIn("E_DELIVERY_REQUIRED", {e["code"] for e in data["errors"]})

    def test_delivery_stage_only_rejected_when_acceptance_required(self):
        make_profile(
            self.tool_root, "performance", status="pass", checked=5,
            extra={"actual_conclusion": "pass", "expected_conclusion": "pass"},
        )
        make_profile(
            self.tool_root, "delivery", status="pass", checked=10,
            extra={"actual_conclusion": "stage_only", "expected_conclusion": "pass"},
        )
        write_manifest(self.target_root, {
            "schema_version": 1,
            "profiles": ["performance", "delivery"],
            "require_acceptance": True,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertFalse(data["delivery_satisfied"])
        self.assertIn("E_DELIVERY_REQUIRED", {e["code"] for e in data["errors"]})

    def test_real_api_latency_examples(self):
        cases = {
            "pass-fallback": (0, "pass"),
            "fail-fallback-slow": (1, "fail"),
            "not-applicable": (3, "not_applicable"),
        }
        for name, (expected_code, expected_status) in cases.items():
            with self.subTest(example=name):
                target = self.base / ("api_latency_" + name)
                copy_tree_contents(REPO_ROOT / "profiles" / "api_latency" / "examples" / name, target)
                write_manifest(target, {"schema_version": 1, "profiles": ["api_latency"]})
                code, data, out, err = run_runner(REPO_ROOT, target)
                self.assertEqual(code, expected_code, out + err)
                self.assertEqual(data["profiles"][0]["status"], expected_status)

    def test_real_delivery_examples(self):
        cases = {
            "pass-acceptance": (0, "pass"),
            "fail-pending-pr": (1, "fail"),
            "not-applicable": (3, "not_applicable"),
        }
        for name, (expected_code, expected_status) in cases.items():
            with self.subTest(example=name):
                target = self.base / ("delivery_" + name)
                copy_tree_contents(REPO_ROOT / "profiles" / "delivery" / "examples" / name, target)
                write_manifest(target, {"schema_version": 1, "profiles": ["delivery"]})
                code, data, out, err = run_runner(REPO_ROOT, target)
                self.assertEqual(code, expected_code, out + err)
                self.assertEqual(data["profiles"][0]["status"], expected_status)

    def test_real_all_profiles_example_pass(self):
        copy_tree_contents(REPO_ROOT / "examples" / "all-profiles", self.target_root)
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 0, out + err)
        names = ["backend", "pc", "miniapp", "performance", "api_latency", "delivery", "ui_compare", "flow_verify"]
        self.assertEqual(data["selected"], names)
        self.assertEqual(data["profile_roots"], {
            "backend": "backend", "pc": "pc", "miniapp": "miniapp",
            "performance": ".", "api_latency": "api_latency", "delivery": "delivery",
            "ui_compare": ".", "flow_verify": ".",
        })
        self.assertTrue(data["acceptance_required"])
        self.assertTrue(data["acceptance_satisfied"])
        self.assertTrue(data["api_latency_required"])
        self.assertTrue(data["api_latency_satisfied"])
        self.assertTrue(data["delivery_required"])
        self.assertTrue(data["delivery_satisfied"])
        by_name = {p["profile"]: p for p in data["profiles"]}
        for name in names:
            self.assertEqual(by_name[name]["status"], "pass")
            self.assertGreater(by_name[name]["checked"], 0)
            self.assertEqual(by_name[name]["findings"], [])
        self.assertEqual(by_name["performance"]["acceptance_status"], "accepted")
        self.assertEqual(by_name["api_latency"]["acceptance_status"], "accepted")
        self.assertEqual(by_name["delivery"]["acceptance_status"], "accepted")
        self.assertTrue(any("uni-app→mp-weixin" in w for w in data["warnings"]))

    def test_real_all_profiles_baseline_only_rejected(self):
        copy_tree_contents(REPO_ROOT / "examples" / "all-profiles", self.target_root)
        shutil.rmtree(self.target_root / "performance")
        shutil.copytree(
            REPO_ROOT / "profiles" / "performance" / "examples" / "baseline" / "performance",
            self.target_root / "performance",
        )
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertEqual(data["status"], "fail")
        self.assertTrue(data["acceptance_required"])
        self.assertFalse(data["acceptance_satisfied"])
        by_name = {p["profile"]: p for p in data["profiles"]}
        for name in ["backend", "pc", "miniapp", "api_latency", "delivery", "ui_compare", "flow_verify"]:
            self.assertEqual(by_name[name]["status"], "pass")
        self.assertEqual(by_name["performance"]["status"], "pass")
        self.assertEqual(by_name["performance"]["acceptance_status"], "baseline_only")
        self.assertIn("E_ACCEPTANCE_REQUIRED", {e["code"] for e in data["errors"]})

    def test_real_all_profiles_baseline_runnable_without_acceptance(self):
        copy_tree_contents(REPO_ROOT / "examples" / "all-profiles", self.target_root)
        shutil.rmtree(self.target_root / "performance")
        shutil.copytree(
            REPO_ROOT / "profiles" / "performance" / "examples" / "baseline" / "performance",
            self.target_root / "performance",
        )
        manifest = json.loads((self.target_root / "fence-profiles.json").read_text(encoding="utf-8"))
        manifest["require_acceptance"] = False
        write_manifest(self.target_root, manifest)
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 0, out + err)
        self.assertFalse(data["acceptance_required"])
        self.assertFalse(data["acceptance_satisfied"])
        by_name = {p["profile"]: p for p in data["profiles"]}
        self.assertEqual(by_name["performance"]["acceptance_status"], "baseline_only")
        self.assertTrue(any("仅建立基线" in w for w in data["warnings"]))
        self.assertTrue(any("非接口验收" in w for w in data["warnings"]))

    def test_real_all_profiles_missing_api_latency_rejected(self):
        copy_tree_contents(REPO_ROOT / "examples" / "all-profiles", self.target_root)
        manifest = json.loads((self.target_root / "fence-profiles.json").read_text(encoding="utf-8"))
        manifest["profiles"] = [p for p in manifest["profiles"] if p != "api_latency"]
        manifest["profile_roots"].pop("api_latency", None)
        write_manifest(self.target_root, manifest)
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_API_LATENCY_REQUIRED", {e["code"] for e in data["errors"]})

    def test_real_all_profiles_missing_delivery_rejected(self):
        copy_tree_contents(REPO_ROOT / "examples" / "all-profiles", self.target_root)
        manifest = json.loads((self.target_root / "fence-profiles.json").read_text(encoding="utf-8"))
        manifest["profiles"] = [p for p in manifest["profiles"] if p != "delivery"]
        manifest["profile_roots"].pop("delivery", None)
        write_manifest(self.target_root, manifest)
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_DELIVERY_REQUIRED", {e["code"] for e in data["errors"]})

    def test_real_all_profiles_api_latency_fail_rejected(self):
        copy_tree_contents(REPO_ROOT / "examples" / "all-profiles", self.target_root)
        shutil.rmtree(self.target_root / "api_latency")
        copy_tree_contents(
            REPO_ROOT / "profiles" / "api_latency" / "examples" / "fail-fallback-slow",
            self.target_root / "api_latency",
        )
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_API_LATENCY_REQUIRED", {e["code"] for e in data["errors"]})

    def test_real_all_profiles_delivery_fail_rejected(self):
        copy_tree_contents(REPO_ROOT / "examples" / "all-profiles", self.target_root)
        shutil.rmtree(self.target_root / "delivery")
        copy_tree_contents(
            REPO_ROOT / "profiles" / "delivery" / "examples" / "fail-pending-pr",
            self.target_root / "delivery",
        )
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 1, out + err)
        self.assertIn("E_DELIVERY_REQUIRED", {e["code"] for e in data["errors"]})

    def test_real_all_profiles_ui_compare_fail_rejected(self):
        copy_tree_contents(REPO_ROOT / "examples" / "all-profiles", self.target_root)
        shutil.rmtree(self.target_root / "ui-compare")
        copy_tree_contents(
            REPO_ROOT / "profiles" / "ui_compare" / "examples" / "fail-project" / "ui-compare",
            self.target_root / "ui-compare",
        )
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 1, out + err)
        by_name = {p["profile"]: p for p in data["profiles"]}
        self.assertEqual(by_name["ui_compare"]["status"], "fail")
        self.assertTrue(by_name["ui_compare"]["findings"])

    def test_real_all_profiles_flow_verify_fail_rejected(self):
        copy_tree_contents(REPO_ROOT / "examples" / "all-profiles", self.target_root)
        shutil.rmtree(self.target_root / "flow-verification")
        copy_tree_contents(
            REPO_ROOT / "profiles" / "flow_verify" / "examples" / "fail-project" / "flow-verification",
            self.target_root / "flow-verification",
        )
        code, data, out, err = run_runner(REPO_ROOT, self.target_root)
        self.assertEqual(code, 1, out + err)
        by_name = {p["profile"]: p for p in data["profiles"]}
        self.assertEqual(by_name["flow_verify"]["status"], "fail")
        self.assertTrue(by_name["flow_verify"]["findings"])

    def test_real_all_profiles_missing_root_each(self):
        names = ["backend", "pc", "miniapp", "performance", "api_latency", "delivery", "ui_compare", "flow_verify"]
        for missing in names:
            with self.subTest(profile=missing):
                target = self.base / ("missing_root_" + missing)
                target.mkdir()
                for name in names:
                    if name != missing:
                        (target / name).mkdir()
                write_manifest(target, {
                    "schema_version": 1,
                    "profiles": names,
                    "profile_roots": {name: name for name in names},
                })
                code, data, out, err = run_runner(REPO_ROOT, target)
                self.assertEqual(code, 2, out + err)
                self.assertEqual(data["errors"][0]["code"], "E_PROFILE_ROOT")
                self.assertIn("profile %s" % missing, data["errors"][0]["message"])

    def test_real_all_profiles_missing_package_each(self):
        for missing in ["backend", "pc", "miniapp", "performance", "api_latency", "delivery", "ui_compare", "flow_verify"]:
            with self.subTest(profile=missing):
                tool_root = make_real_tool_root(self.base / ("tool_missing_" + missing))
                (tool_root / "profiles" / missing / "check.py").unlink()
                target = self.base / ("target_missing_pkg_" + missing)
                target.mkdir()
                write_manifest(target, {"schema_version": 1, "profiles": [missing]})
                code, data, out, err = run_runner(tool_root, target)
                self.assertEqual(code, 2, out + err)
                self.assertEqual(data["errors"][0]["code"], "E_PROFILE_PACKAGE")

    def test_repo_profile_template_and_examples_parse(self):
        template = json.loads((REPO_ROOT / "templates" / "fence-profiles.json").read_text(encoding="utf-8"))
        self.assertEqual(template["schema_version"], 1)
        self.assertEqual(template["profiles"], [])
        self.assertEqual(template["profile_roots"], {})
        example = json.loads((REPO_ROOT / "examples" / "fence-profiles.example.json").read_text(encoding="utf-8"))
        self.assertEqual(example["schema_version"], 1)
        self.assertTrue(set(example["profiles"]).issubset({"backend", "pc", "miniapp", "performance", "api_latency", "delivery", "ui_compare", "flow_verify"}))
        perf = json.loads((REPO_ROOT / "examples" / "fence-profiles.performance.example.json").read_text(encoding="utf-8"))
        self.assertTrue(perf["require_acceptance"])
        all_profiles = json.loads((REPO_ROOT / "examples" / "all-profiles" / "fence-profiles.json").read_text(encoding="utf-8"))
        self.assertEqual(all_profiles["profiles"], ["backend", "pc", "miniapp", "performance", "api_latency", "delivery", "ui_compare", "flow_verify"])
        self.assertEqual(set(all_profiles["profile_roots"]), set(all_profiles["profiles"]))
        self.assertTrue(all_profiles["require_acceptance"])
        app = json.loads((REPO_ROOT / "examples" / "applicability.no-database-frontend.example.json").read_text(encoding="utf-8"))
        self.assertEqual(app["profile"], "no_database_frontend")
        self.assertTrue(app["na_items"])

    def test_gate_tool_missing(self):
        make_profile(self.tool_root, "pc", status="pass", checked=2)
        write_manifest(self.target_root, {
            "schema_version": 1,
            "profiles": ["pc"],
            "decision": "verification/missing/QUALITY_GATE_DECISION.json",
            "expected_head": gate_tests.HEAD,
        })
        code, data, out, err = run_runner(self.tool_root, self.target_root)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(data["errors"][0]["code"], "E_GATE_PACKAGE")


if __name__ == "__main__":
    unittest.main()
