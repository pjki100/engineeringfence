#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for tools/efe_plan.py (automatic multi-worker scheduling plan)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import efe_plan  # noqa: E402

TOOL = TOOLS_DIR / "efe_plan.py"


def make_pc_project(root: Path) -> None:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "package.json").write_text(
        json.dumps({"name": "synthetic-demo", "scripts": {"test": "node write-marker.js"}, "dependencies": {"vue": "^3.5.0"}}),
        encoding="utf-8",
    )
    (root / "src" / "App.vue").write_text(
        "<template><div>ok</div></template>\n<script setup lang=\"ts\">const a = 1</script>\n", encoding="utf-8")


def write_basic_inputs(root: Path) -> None:
    (root / "requirements.md").write_text("# 需求\n- 范围：用户管理列表\n- 验收标准：静态检查通过\n", encoding="utf-8")
    (root / "business-flows.md").write_text("# 业务流程\n1. 登录\n2. 查询订单\n", encoding="utf-8")
    (root / "environment.md").write_text("# 环境\n- Node 20+\n", encoding="utf-8")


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


class EfePlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.root = self.base / "project"
        self.root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_project_needs_input_no_fabricated_lanes(self):
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "needs_input")
        self.assertEqual(data["effective_profiles"], [])
        self.assertEqual(data["lanes"], [])
        self.assertEqual(data["waves"], [])
        self.assertEqual(data["suggested_max_parallel"], 0)
        self.assertFalse(data["auto_create_workers"])
        pending_items = " ".join(p["item"] for p in data["pending_inputs"])
        for needle in ("需求说明", "业务流程", "环境说明", "技术方案", "项目结构"):
            self.assertIn(needle, pending_items)
        out = self.root / "efe-output"
        self.assertTrue((out / "worker-plan.md").is_file())
        self.assertTrue((out / "worker-plan.json").is_file())
        md = (out / "worker-plan.md").read_text(encoding="utf-8")
        self.assertIn("未探测到可用技术栈/实现 lane", md)
        self.assertIn("不创建 worker", md)
        self.assertIn("auto_create_workers", md)

    def test_all_profiles_multistack_lanes_ownership_waves_and_consistency(self):
        target = self.base / "all-profiles"
        shutil.copytree(REPO_ROOT / "examples" / "all-profiles", target)
        proc = run_tool(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["effective_profiles"], [
            "backend", "pc", "miniapp", "performance", "api_latency", "delivery", "ui_compare", "flow_verify",
        ])
        self.assertEqual(data["status"], "draft")
        self.assertFalse(data["auto_create_workers"])
        lane_ids = [l["id"] for l in data["lanes"]]
        self.assertEqual(lane_ids, [
            "backend-dev", "pc-dev", "miniapp-dev", "api-performance-verifier",
            "test-verifier", "integrator", "independent-reviewer",
        ])
        for lane in data["lanes"]:
            self.assertTrue(lane["branch_suggestion"].startswith("feat/"))
            self.assertTrue(lane["worktree_suggestion"].startswith("../worktrees/"))
            self.assertTrue(lane["gates"] is not None)
            self.assertTrue(lane["evidence"])
        self.assertEqual(data["convergence"]["owner"], "integrator")
        self.assertEqual([w["lanes"] for w in data["waves"]], [
            ["backend-dev", "pc-dev", "miniapp-dev"],
            ["api-performance-verifier", "test-verifier"],
            ["integrator"],
            ["independent-reviewer"],
        ])
        self.assertEqual(data["waves"][1]["depends_on"], ["backend-dev", "pc-dev", "miniapp-dev"])
        self.assertEqual(data["suggested_max_parallel"], 3)
        self.assertEqual(data["parallelism"]["trust_stage"], 1)

        patterns = [o["pattern"] for o in data["ownership"]]
        self.assertEqual(len(patterns), len(set(patterns)), "ownership patterns must be unique")
        self.assertTrue(set(o["owner"] for o in data["ownership"]) <= set(lane_ids))
        ownership = data["ownership"]
        self.assertEqual(efe_plan.resolve_owner("backend/src/main/java/com/example/demo/controller/UserController.java", ownership), "backend-dev")
        self.assertEqual(efe_plan.resolve_owner("pc/src/App.vue", ownership), "pc-dev")
        self.assertEqual(efe_plan.resolve_owner("miniapp/src/App.vue", ownership), "miniapp-dev")
        self.assertEqual(efe_plan.resolve_owner("pc/package.json", ownership), "integrator")
        self.assertEqual(efe_plan.resolve_owner("backend/pom.xml", ownership), "integrator")
        self.assertEqual(efe_plan.resolve_owner("api_latency/api-inventory.csv", ownership), "api-performance-verifier")
        self.assertEqual(efe_plan.resolve_owner("performance/plan.json", ownership), "api-performance-verifier")
        self.assertEqual(efe_plan.resolve_owner("ui-compare/manifest.json", ownership), "test-verifier")
        self.assertEqual(efe_plan.resolve_owner("flow-verification/plan.json", ownership), "test-verifier")
        self.assertEqual(efe_plan.resolve_owner("delivery/delivery-outputs.json", ownership), "integrator")
        self.assertEqual(efe_plan.resolve_owner("fence-profiles.json", ownership), "integrator")
        self.assertEqual(efe_plan.resolve_owner("verification/review/report.md", ownership), "independent-reviewer")
        self.assertEqual(efe_plan.resolve_owner("verification/integration.md", ownership), "integrator")

        md = (target / "efe-output" / "worker-plan.md").read_text(encoding="utf-8")
        self.assertIn("| lane | 角色 | 名称 | 波次 | 依赖 | 负责范围 | 必须运行的 gate/profile | 分支建议 | worktree 建议 |", md)
        for lane in data["lanes"]:
            self.assertIn(lane["id"], md)
            self.assertIn(lane["name"], md)
        self.assertIn("建议并行上限：`3`", md)
        self.assertIn("自动创建 worker：`false`", md)
        for item in data["pending_inputs"]:
            self.assertIn(item["item"], md)
        self.assertIn("人工审批点", md)
        self.assertIn("风险与未确定项", md)
        self.assertIn("verification/review/**", md)
        saved = json.loads((target / "efe-output" / "worker-plan.json").read_text(encoding="utf-8"))
        self.assertNotIn("markdown", saved)
        self.assertEqual(saved["lanes"], data["lanes"])

    def test_single_stack_pc_and_trust_stage_cap(self):
        make_pc_project(self.root)
        write_basic_inputs(self.root)
        (self.root / "efe-input.json").write_text(
            json.dumps({"trust_stage": 1, "parallelism_cap": 5}), encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["effective_profiles"], ["pc"])
        self.assertEqual([l["id"] for l in data["lanes"]], ["pc-dev", "test-verifier", "integrator", "independent-reviewer"])
        self.assertEqual(data["parallelism"]["stage_cap"], 3)
        self.assertEqual(data["parallelism"]["cap"], 3)
        self.assertEqual(data["suggested_max_parallel"], 1)
        self.assertNotIn("backend-dev", [l["id"] for l in data["lanes"]])

        target = self.base / "all-profiles-cap"
        shutil.copytree(REPO_ROOT / "examples" / "all-profiles", target)
        proc = run_tool(target, "--out", "efe-output", "--trust-stage", "3", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["parallelism"]["trust_stage"], 3)
        self.assertEqual(data["parallelism"]["stage_cap"], 8)
        self.assertEqual(data["suggested_max_parallel"], 3)
        (target / "efe-input.json").write_text(json.dumps({"trust_stage": 3, "parallelism_cap": 2}), encoding="utf-8")
        proc = run_tool(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["parallelism"]["cap"], 2)
        self.assertEqual(data["suggested_max_parallel"], 2)

    def test_stack_override_without_code(self):
        write_basic_inputs(self.root)
        proc = run_tool(self.root, "--out", "efe-output", "--stack", "pc", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["effective_profiles"], ["pc"])
        self.assertEqual([l["id"] for l in data["lanes"]], ["pc-dev", "test-verifier", "integrator", "independent-reviewer"])
        pending = " ".join(p["item"] for p in data["pending_inputs"])
        self.assertIn("技术方案", pending)
        self.assertIn("技术方案审核结论", pending)

    def test_solution_review_and_preflight_inputs_integrate(self):
        make_pc_project(self.root)
        write_basic_inputs(self.root)
        (self.root / "technical-solution.md").write_text("# 技术方案\n## 范围\n用户管理列表\n", encoding="utf-8")
        out = self.root / "efe-output"
        out.mkdir(parents=True, exist_ok=True)
        (out / "solution-review.json").write_text(json.dumps({
            "tool": "efe_solution_review",
            "gate_status": "pass",
            "conclusion_zh": "通过",
            "human_approved": True,
            "can_proceed_to_plan": True,
            "source": "human",
            "declared_profiles": ["pc"],
            "pending_questions": ["待确认：验收阈值与统计口径"],
        }, ensure_ascii=False), encoding="utf-8")
        (out / "preflight.json").write_text(json.dumps({
            "tool": "efe_preflight",
            "status": "blocked",
            "summary": {
                "status": "blocked",
                "missing_required": [{"id": "node", "name": "Node.js", "suggestion": "安装 Node.js"}],
                "missing_optional": [{"id": "k6", "name": "Grafana k6"}],
                "warnings": [],
            },
        }, ensure_ascii=False), encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "ready")
        self.assertTrue(data["solution_gate_satisfied"])
        self.assertTrue(data["inputs"]["requirements"]["present"])
        self.assertTrue(data["inputs"]["business_flows"]["present"])
        self.assertTrue(data["inputs"]["environment"]["present"])
        self.assertTrue(data["inputs"]["technical_solution"]["present"])
        self.assertTrue(data["inputs"]["solution_review"]["present"])
        self.assertTrue(data["inputs"]["preflight"]["present"])
        pending = " ".join(p["item"] + " " + p["reason"] for p in data["pending_inputs"])
        self.assertIn("Node.js", pending)
        risks = " ".join(r["risk"] + " " + r["mitigation"] for r in data["risks"])
        self.assertIn("关键工具缺失", risks)
        self.assertIn("Node.js", risks)
        self.assertTrue(any("待确认：验收阈值" in u for u in data["undetermined"]))
        md = (out / "worker-plan.md").read_text(encoding="utf-8")
        self.assertIn("计划状态：`ready`", md)
        self.assertIn("Node.js", md)
        self.assertIn("待确认：验收阈值", md)

    def test_does_not_execute_target_scripts_or_leak_secrets(self):
        make_pc_project(self.root)
        (self.root / "write-marker.js").write_text(
            "require('fs').writeFileSync('marker.txt','ran');\n", encoding="utf-8")
        write_basic_inputs(self.root)
        secret = "plan-secret-value-xyz"
        (self.root / "efe-input.json").write_text(json.dumps({
            "requirements": "requirements.md",
            "unknown_secret_field": secret,
        }), encoding="utf-8")
        env = os.environ.copy()
        env["LARK_APP_SECRET"] = secret
        proc = run_tool(self.root, "--out", "efe-output", env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse((self.root / "marker.txt").exists())
        self.assertFalse((self.root / "node_modules").exists())
        out = self.root / "efe-output"
        for text in (proc.stdout,
                     (out / "worker-plan.md").read_text(encoding="utf-8"),
                     (out / "worker-plan.json").read_text(encoding="utf-8")):
            self.assertNotIn(secret, text)

    def test_out_escape_and_invalid_input(self):
        proc = run_tool(self.root, "--out", "../outside")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--out", proc.stderr)
        (self.root / "efe-input.json").write_text("{bad-json", encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("efe-input.json", proc.stderr)

    def test_out_symlink_escape_rejected(self):
        outside = self.base / "outside"
        outside.mkdir()
        try:
            (self.root / "outdir").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlink not supported")
        proc = run_tool(self.root, "--out", "outdir")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("--out", proc.stderr)
        self.assertEqual(list(outside.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
