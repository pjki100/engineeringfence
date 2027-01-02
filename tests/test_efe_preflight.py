#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for tools/efe_preflight.py (offline tool preflight check)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import efe_preflight  # noqa: E402

TOOL = TOOLS_DIR / "efe_preflight.py"
SENSITIVE_ENV_KEYS = ("LARK_APP_ID", "LARK_APP_SECRET", "FEISHU_APP_ID", "FEISHU_APP_SECRET")


def write_fake_bin(bin_dir: Path, name: str, output: str) -> None:
    bin_dir.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        p = bin_dir / ("%s.cmd" % name)
        p.write_text("@echo %s\r\n" % output, encoding="utf-8")
    else:
        p = bin_dir / name
        p.write_text("#!/bin/sh\necho '%s'\n" % output, encoding="utf-8")
        p.chmod(0o755)


def clean_env(bin_dir: Path, extra: dict | None = None) -> dict:
    env = os.environ.copy()
    env["PATH"] = str(bin_dir)
    if os.name == "nt":
        env["PATHEXT"] = ".COM;.EXE;.BAT;.CMD"
    for key in SENSITIVE_ENV_KEYS:
        env.pop(key, None)
    for key in ("WECHAT_DEVTOOLS_CLI", "WECHAT_DEVTOOLS_CLI_PATH"):
        env.pop(key, None)
    if extra:
        env.update(extra)
    return env


def run_tool(root: Path, *args: str, env: dict | None = None):
    return subprocess.run(
        [sys.executable, str(TOOL), "--root", str(root), *args],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )


class EfePreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.root = self.base / "project"
        self.root.mkdir()
        self.bin = self.base / "bin"
        self.bin.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_version(self):
        cases = {
            "Python 3.12.4": "3.12.4",
            "git version 2.51.1.windows.1": "2.51.1",
            "gh version 2.106.1 (2026-12-04)": "2.106.1",
            'java version "17.0.2" 2022-01-18 LTS': "17.0.2",
            'java version "1.8.0_392"': "1.8.0_392",
            "Apache Maven 3.9.9 (8dc5dd9)": "3.9.9",
            "k6 v0.49.0 (go1.21)": "0.49.0",
            "v22.22.0": "22.22.0",
            "no version here": "",
            "": "",
        }
        for text, expected in cases.items():
            self.assertEqual(efe_preflight.parse_version(text), expected, text)

    def test_detect_stack(self):
        (self.root / "pom.xml").write_text("<project/>", encoding="utf-8")
        profiles, signals = efe_preflight.detect_stack(self.root)
        self.assertIn("backend", profiles)
        self.assertIn("api_latency", profiles)
        self.assertIn("backend", signals["profile_roots"])
        pc_root = self.base / "pcproj"
        (pc_root / "src").mkdir(parents=True)
        (pc_root / "package.json").write_text('{"name":"synthetic-demo"}', encoding="utf-8")
        (pc_root / "src" / "App.vue").write_text("<template><div/></template>", encoding="utf-8")
        profiles, _ = efe_preflight.detect_stack(pc_root)
        self.assertIn("pc", profiles)
        empty = self.base / "empty"
        empty.mkdir()
        profiles, _ = efe_preflight.detect_stack(empty)
        self.assertEqual(profiles, [])

    def test_command_present_and_missing(self):
        write_fake_bin(self.bin, "git", "git version 9.9.9")
        env = clean_env(self.bin)
        proc = run_tool(self.root, "--stack", "none", "--no-write", "--json", env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        rows = {r["id"]: r for r in data["tools"]}
        self.assertEqual(rows["git"]["status"], "可用")
        self.assertEqual(rows["git"]["version"], "9.9.9")
        self.assertEqual(rows["python"]["status"], "可用")
        self.assertEqual(data["summary"]["missing_required"], [])
        self.assertFalse(data["business_failure"])

        empty_bin = self.base / "emptybin"
        empty_bin.mkdir()
        env_missing = clean_env(empty_bin)
        proc = run_tool(self.root, "--stack", "none", "--no-write", "--json", env=env_missing)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        rows = {r["id"]: r for r in data["tools"]}
        self.assertEqual(rows["git"]["status"], "不可用")
        self.assertEqual(rows["git"]["status_code"], "unavailable")
        self.assertTrue(rows["git"]["required_now"])
        self.assertEqual(data["summary"]["status"], "blocked")
        self.assertEqual([m["id"] for m in data["summary"]["missing_required"]], ["git"])
        self.assertFalse(data["business_failure"])

    def test_blocked_output_guides_env_setup_confirmation(self):
        empty_bin = self.base / "emptybin"
        empty_bin.mkdir()
        env_missing = clean_env(empty_bin)
        proc = run_tool(self.root, "--stack", "none", "--json", env=env_missing)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["summary"]["status"], "blocked")
        self.assertEqual(data["summary"]["exit_code"], 1)
        self.assertFalse(data["business_failure"])
        actions = "\n".join(data["summary"]["next_actions"])
        for needle in ("$efe-env-setup", "preflight.md/json", "确认", "重新运行", "复检", "不得静默安装", "BLOCKED_TOOL", "不伪造 PASS"):
            self.assertIn(needle, actions, needle)
        out = self.root / "efe-output"
        md = (out / "preflight.md").read_text(encoding="utf-8")
        for needle in ("$efe-env-setup", "确认", "复检", "不得静默安装", "BLOCKED_TOOL"):
            self.assertIn(needle, md, needle)
        # ready/degraded output keeps the same schema and exit code semantics
        bin_ok = self.base / "bin-ok"
        write_fake_bin(bin_ok, "git", "git version 9.9.9")
        proc_ok = run_tool(self.root, "--stack", "none", "--no-write", "--json", env=clean_env(bin_ok))
        self.assertEqual(proc_ok.returncode, 0, proc_ok.stdout + proc_ok.stderr)
        data_ok = json.loads(proc_ok.stdout)
        self.assertEqual(data_ok["schema_version"], 1)
        self.assertIn(data_ok["summary"]["status"], ("ready", "degraded"))
        self.assertEqual(data_ok["summary"]["exit_code"], 0)
        self.assertFalse(data_ok["business_failure"])

    def test_stack_required_tools(self):
        write_fake_bin(self.bin, "git", "git version 9.9.9")
        write_fake_bin(self.bin, "node", "v20.11.1")
        write_fake_bin(self.bin, "npm", "10.2.4")
        write_fake_bin(self.bin, "chrome", "fake chrome")
        env = clean_env(self.bin)
        proc = run_tool(self.root, "--stack", "pc", "--no-write", "--json", env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        rows = {r["id"]: r for r in data["tools"]}
        self.assertEqual(rows["node"]["status"], "可用")
        self.assertEqual(rows["node"]["version"], "20.11.1")
        self.assertTrue(rows["node"]["required_now"])
        self.assertEqual(rows["npm"]["status"], "可用")
        self.assertTrue(rows["npm"]["required_now"])
        self.assertEqual(rows["pnpm"]["status"], "未检测到")
        self.assertFalse(rows["pnpm"]["required_now"])
        self.assertEqual(rows["chrome"]["status"], "可用")
        self.assertEqual(data["summary"]["status"], "ready")
        self.assertEqual(data["stack"], ["pc"])
        self.assertEqual(data["stack_source"], "cli")

        only_git = self.base / "onlygit"
        write_fake_bin(only_git, "git", "git version 9.9.9")
        env2 = clean_env(only_git)
        proc = run_tool(self.root, "--stack", "pc", "--no-write", "--json", env=env2)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        rows = {r["id"]: r for r in data["tools"]}
        self.assertEqual(rows["node"]["status"], "不可用")
        self.assertEqual(rows["npm"]["status"], "不可用")
        self.assertFalse(rows["pnpm"]["required_now"])
        self.assertEqual(rows["pnpm"]["status"], "未检测到")
        missing_ids = {m["id"] for m in data["summary"]["missing_required"]}
        self.assertEqual(missing_ids, {"node", "npm"})
        self.assertEqual(data["summary"]["status"], "blocked")

    def test_backend_java_maven_detection(self):
        (self.root / "pom.xml").write_text("<project/>", encoding="utf-8")
        bin_java = self.base / "bin-java"
        write_fake_bin(bin_java, "git", "git version 9.9.9")
        write_fake_bin(bin_java, "java", 'java version "17.0.2"')
        proc = run_tool(self.root, "--no-write", "--json", env=clean_env(bin_java))
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        rows = {r["id"]: r for r in data["tools"]}
        self.assertEqual(rows["java"]["status"], "可用")
        self.assertEqual(rows["java"]["version"], "17.0.2")
        self.assertTrue(rows["java"]["required_now"])
        self.assertEqual(rows["mvn"]["status"], "不可用")
        self.assertTrue(rows["mvn"]["required_now"])
        self.assertFalse(rows["gradle"]["required_now"])
        self.assertIn("mvn", {m["id"] for m in data["summary"]["missing_required"]})

        write_fake_bin(bin_java, "mvn", "Apache Maven 3.9.9")
        proc = run_tool(self.root, "--no-write", "--json", env=clean_env(bin_java))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        rows = {r["id"]: r for r in data["tools"]}
        self.assertEqual(rows["mvn"]["status"], "可用")
        self.assertEqual(rows["mvn"]["version"], "3.9.9")
        self.assertEqual(data["summary"]["status"], "ready")

    def test_undetectable_and_platform_limits(self):
        write_fake_bin(self.bin, "git", "git version 9.9.9")
        proc = run_tool(self.root, "--stack", "none", "--no-write", "--json", env=clean_env(self.bin))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        rows = {r["id"]: r for r in data["tools"]}
        self.assertEqual(rows["computer_use"]["status"], "需平台/人工确认")
        self.assertEqual(rows["computer_use"]["status_code"], "manual_confirm")
        self.assertEqual(rows["computer_use"]["version"], "")
        self.assertEqual(rows["automation_channel"]["status"], "需平台/人工确认")
        self.assertEqual(rows["feishu_channel"]["status"], "未检测到")
        self.assertEqual(rows["mp_headless_runtime"]["status"], "未检测到")
        self.assertEqual(rows["playwright"]["status"], "未检测到")
        if sys.platform == "darwin":
            self.assertIn(rows["opensky_drive"]["status"], ("未检测到", "可选或平台限制"))
        else:
            self.assertEqual(rows["opensky_drive"]["status"], "可选或平台限制")
            self.assertEqual(rows["opensky_drive"]["status_code"], "platform_limited")
            self.assertIn("macOS", rows["opensky_drive"]["notes"])
        for row in data["tools"]:
            self.assertIn(row["status"], ("可用", "不可用", "未检测到", "可选或平台限制", "需平台/人工确认"))
            if row["id"] in ("computer_use", "automation_channel", "opensky_drive"):
                self.assertNotEqual(row["status"], "可用")

    def test_local_node_packages_detected(self):
        (self.root / "node_modules" / "playwright").mkdir(parents=True)
        (self.root / "node_modules" / "playwright" / "package.json").write_text(
            json.dumps({"name": "playwright", "version": "1.50.0"}), encoding="utf-8")
        (self.root / "node_modules" / "mp-headless-runtime").mkdir(parents=True)
        (self.root / "node_modules" / "mp-headless-runtime" / "package.json").write_text(
            json.dumps({"name": "mp-headless-runtime", "version": "1.6.0"}), encoding="utf-8")
        write_fake_bin(self.bin, "git", "git version 9.9.9")
        proc = run_tool(self.root, "--stack", "none", "--no-write", "--json", env=clean_env(self.bin))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        rows = {r["id"]: r for r in data["tools"]}
        self.assertEqual(rows["playwright"]["status"], "可用")
        self.assertEqual(rows["playwright"]["version"], "1.50.0")
        self.assertEqual(rows["mp_headless_runtime"]["status"], "可用")
        self.assertEqual(rows["mp_headless_runtime"]["version"], "1.6.0")

    def test_markdown_json_consistency_and_no_sensitive_info(self):
        write_fake_bin(self.bin, "git", "git version 9.9.9")
        secret = "super-secret-value-xyz"
        token = "token-abc-123"
        env = clean_env(self.bin, extra={"LARK_APP_SECRET": secret, "SOME_API_TOKEN": token})
        proc = run_tool(self.root, "--stack", "none", env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        out = self.root / "efe-output"
        md = (out / "preflight.md").read_text(encoding="utf-8")
        data = json.loads((out / "preflight.json").read_text(encoding="utf-8"))
        self.assertIn("| 工具 | 类别 | 必要性 | 检测方式 | 状态 | 版本 | 说明 | 缺失时影响 | 安装/替代建议 |", md)
        for row in data["tools"]:
            self.assertIn(row["name"], md)
            self.assertIn(row["status"], md)
        counts = data["summary"]["counts"]
        self.assertEqual(sum(counts.values()), len(data["tools"]))
        self.assertIn("共 %d 项" % len(data["tools"]), md)
        self.assertEqual(data["outputs"]["markdown"], "efe-output/preflight.md")
        self.assertEqual(data["outputs"]["json"], "efe-output/preflight.json")
        rows = {r["id"]: r for r in data["tools"]}
        self.assertEqual(rows["feishu_channel"]["status"], "可用")
        self.assertIn("LARK_APP_SECRET", rows["feishu_channel"]["notes"])
        for text in (proc.stdout, md, json.dumps(data, ensure_ascii=False)):
            self.assertNotIn(secret, text)
            self.assertNotIn(token, text)

        proc_json = run_tool(self.root, "--stack", "none", "--no-write", "--json", env=env)
        self.assertEqual(proc_json.returncode, 0, proc_json.stdout + proc_json.stderr)
        data2 = json.loads(proc_json.stdout)
        self.assertEqual([r["id"] for r in data["tools"]], [r["id"] for r in data2["tools"]])
        self.assertEqual([r["status"] for r in data["tools"]], [r["status"] for r in data2["tools"]])
        self.assertEqual([r["version"] for r in data["tools"]], [r["version"] for r in data2["tools"]])

    def test_out_dir_escape_rejected(self):
        proc = run_tool(self.root, "--out", "../outside", env=clean_env(self.bin))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--out", proc.stderr)

    def test_out_symlink_escape_rejected(self):
        outside = self.base / "outside"
        outside.mkdir()
        try:
            (self.root / "outdir").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlink not supported")
        proc = run_tool(self.root, "--out", "outdir", "--stack", "none", env=clean_env(self.bin))
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("--out", proc.stderr)
        self.assertFalse((outside / "preflight.json").exists())
        self.assertFalse((outside / "preflight.md").exists())
        nested = self.base / "nested-outside"
        nested.mkdir()
        try:
            (self.root / "linkdir").symlink_to(nested, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlink not supported")
        proc = run_tool(self.root, "--out", "linkdir/sub", "--stack", "none", env=clean_env(self.bin))
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("--out", proc.stderr)
        self.assertEqual(list(nested.iterdir()), [])

    def test_invalid_stack_rejected(self):
        proc = run_tool(self.root, "--stack", "unknown_profile", env=clean_env(self.bin))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--stack", proc.stderr)


if __name__ == "__main__":
    unittest.main()
