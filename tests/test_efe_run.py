#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for tools/efe_run.py (default EFE pipeline helper)."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL = REPO_ROOT / "tools" / "efe_run.py"
ALL_PROFILES = [
    "backend", "pc", "miniapp", "performance",
    "api_latency", "delivery", "ui_compare", "flow_verify",
]


def run_helper(root: Path, *extra: str):
    cmd = [sys.executable, str(TOOL), "--root", str(root), *extra]
    proc = subprocess.run(
        cmd, cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8",
    )
    return proc


def complete_solution(profiles=ALL_PROFILES, omit=(), extra="") -> str:
    sections = [
        ("范围", "实现用户管理列表与订单查询；范围以需求文档与验收合同为准。"),
        ("非目标", "不包含支付、报表导出、生产数据迁移与未列出的功能。"),
        ("架构与模块边界", "按页面/组件/API/工具层划分模块；共享路由与请求层由协调者单写端维护。"),
        ("数据与接口", "接口：GET /api/orders、GET /api/users；字段：id、status、name；错误码与权限按项目规范。"),
        ("测试与验收标准", "静态 profile 全绿；typecheck/lint/单测/build 通过；接口单次 <= 3000ms；UI 同状态截图对比；流程验证证据一致。"),
        ("风险", "外部系统依赖、浏览器/小程序工具缺失、并行共享文件冲突；逐项给出回退与人工确认。"),
        ("适用 profiles", "适用 profiles：" + ", ".join(profiles) + "。"),
        ("依赖和环境要求", "Node.js 20+、npm；浏览器用于 UI 取证；环境变量仅使用脱敏配置。"),
        ("迁移/回滚", "无数据库迁移；如涉及配置变更，提供回滚步骤、备份与审计记录。"),
        ("人工审批点", "技术方案确认、凭据/真实外部系统、不可逆动作、合并/发布须人类审批。"),
    ]
    lines = ["# 技术方案", ""]
    for title, content in sections:
        if title in omit:
            continue
        lines += ["## " + title, "", content, ""]
    if extra:
        lines += [extra, ""]
    return "\n".join(lines)


def make_pc_project(root: Path) -> None:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "package.json").write_text(
        json.dumps({"name": "synthetic-demo", "dependencies": {"vue": "^3.5.0"}}), encoding="utf-8")
    (root / "src" / "App.vue").write_text(
        '<template><div>ok</div></template>\n<script setup lang="ts">const a = 1</script>\n<style scoped></style>\n',
        encoding="utf-8")


class EfeRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_profiles_copy_writes_outputs_and_never_passes_draft_gate(self):
        target = self.base / "project"
        shutil.copytree(REPO_ROOT / "examples" / "all-profiles", target)
        solution = complete_solution()
        (target / "technical-solution.md").write_text(solution, encoding="utf-8")
        (target / "efe-input.json").write_text(
            json.dumps({"human_approved": True, "approved_by": "synthetic-human"}), encoding="utf-8")
        proc = run_helper(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "pass")
        self.assertEqual(data["exit_code"], 0)
        self.assertEqual(data["pipeline_status"], "ready_for_development")
        self.assertEqual(data["selected"], ALL_PROFILES)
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
                     "QUALITY_GATE_REPORT.draft.md", "preflight.md", "preflight.json",
                     "solution-review.md", "solution-review.json",
                     "worker-plan.md", "worker-plan.json"):
            self.assertTrue((out / name).is_file(), name)
        self.assertEqual((target / "technical-solution.md").read_text(encoding="utf-8"), solution)

        self.assertIn(data["preflight"]["status"], ("ready", "degraded", "blocked"))
        self.assertFalse(data["preflight"]["business_failure"])
        self.assertEqual(data["solution_review"]["gate_status"], "pass")
        self.assertEqual(data["solution_review"]["conclusion_zh"], "通过")
        self.assertTrue(data["solution_review"]["human_approved"])
        self.assertTrue(data["solution_review"]["can_proceed_to_plan"])
        self.assertTrue(data["worker_plan"]["generated"])
        self.assertEqual(data["worker_plan"]["lanes_count"], 7)
        self.assertFalse(data["worker_plan"]["auto_create_workers"])
        self.assertEqual(data["worker_plan"]["suggested_max_parallel"], 3)

        summary = (out / "efe-summary.md").read_text(encoding="utf-8")
        self.assertIn("工具前置检查（preflight）", summary)
        self.assertIn("技术方案审核（solution-review）", summary)
        self.assertIn("Worker 分工调度（worker-plan）", summary)
        self.assertIn("pipeline_status", summary)
        pending_md = (out / "pending-human.md").read_text(encoding="utf-8")
        if data["preflight"]["status"] == "blocked":
            self.assertIn("工具前置检查（BLOCKED_TOOL / 降级）", pending_md)
            for item in data["preflight"]["missing_required"]:
                self.assertIn(item["name"], summary)
        self.assertIn("创建 worker 线程（默认不自动）", pending_md)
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
        make_pc_project(target)
        proc = run_helper(target, "--out", "efe-output", "--json")
        self.assertIn(proc.returncode, (0, 1, 2, 3), proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["manifest_generated"])
        self.assertIn("pc", data["selected"])
        self.assertTrue((target / "efe-output" / "fence-profiles.json").is_file())
        self.assertFalse(data["acceptance_satisfied"])
        self.assertEqual(data["production_acceptance"], "not_determined")
        self.assertEqual(data["pipeline_status"], "blocked_pending_human")
        self.assertEqual(data["solution_review"]["gate_status"], "missing")
        self.assertFalse(data["worker_plan"]["generated"])
        self.assertTrue((target / "efe-output" / "preflight.json").is_file())
        self.assertTrue((target / "efe-output" / "solution-review.json").is_file())
        self.assertFalse((target / "efe-output" / "worker-plan.json").exists())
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
        self.assertEqual(data["pipeline_status"], "blocked_pending_human")
        self.assertEqual(data["solution_review"]["gate_status"], "missing")
        self.assertFalse(data["worker_plan"]["generated"])
        self.assertTrue((target / "efe-output" / "preflight.md").is_file())
        self.assertTrue((target / "efe-output" / "solution-review.md").is_file())
        self.assertFalse((target / "efe-output" / "worker-plan.md").exists())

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

    def test_requirements_only_generates_draft_and_blocks_until_approved(self):
        target = self.base / "req-only"
        shutil.copytree(REPO_ROOT / "examples" / "all-profiles", target)
        (target / "requirements.md").write_text(
            "# 需求\n- 范围：用户管理列表与订单查询\n- 验收标准：静态检查通过，接口单次 <= 3000ms\n- 风险：外部系统需模拟\n",
            encoding="utf-8",
        )
        (target / "business-flows.md").write_text("# 业务流程\n1. 登录\n2. 查询订单\n", encoding="utf-8")
        (target / "environment.md").write_text("# 环境\n- Node 20+, Java 17\n", encoding="utf-8")

        proc = run_helper(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["pipeline_status"], "blocked_pending_human")
        self.assertEqual(data["solution_review"]["source"], "draft")
        self.assertTrue(data["solution_review"]["draft_generated"])
        self.assertEqual(data["solution_review"]["gate_status"], "pending_human")
        self.assertFalse(data["solution_review"]["human_approved"])
        self.assertFalse(data["solution_review"]["can_proceed_to_plan"])
        self.assertFalse(data["worker_plan"]["generated"])
        out = target / "efe-output"
        draft = out / "technical-solution.draft.md"
        self.assertTrue(draft.is_file())
        self.assertIn("AI 草案，需人类审核", draft.read_text(encoding="utf-8"))
        self.assertFalse((out / "worker-plan.md").exists())
        pending_md = (out / "pending-human.md").read_text(encoding="utf-8")
        self.assertIn("技术方案门禁 / 人类确认", pending_md)
        self.assertIn("Worker 分工调度方案（worker-plan）", pending_md)
        summary = (out / "efe-summary.md").read_text(encoding="utf-8")
        self.assertIn("technical-solution.draft.md", summary)

        proc = run_helper(target, "--out", "efe-output", "--human-approved", "--approved-by", "synthetic-human", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["pipeline_status"], "ready_for_development")
        self.assertEqual(data["solution_review"]["gate_status"], "pass")
        self.assertTrue(data["solution_review"]["human_approved"])
        self.assertTrue(data["solution_review"]["can_proceed_to_plan"])
        self.assertTrue(data["worker_plan"]["generated"])
        self.assertEqual(data["worker_plan"]["lanes_count"], 7)
        self.assertTrue((out / "worker-plan.md").is_file())
        self.assertTrue((out / "worker-plan.json").is_file())
        pending_md = (out / "pending-human.md").read_text(encoding="utf-8")
        self.assertIn("创建 worker 线程（默认不自动）", pending_md)

    def test_incomplete_human_solution_blocks_before_plan(self):
        target = self.base / "incomplete"
        make_pc_project(target)
        (target / "technical-solution.md").write_text(
            complete_solution(profiles=("pc",), omit=("非目标", "测试与验收标准", "风险")), encoding="utf-8")
        proc = run_helper(target, "--out", "efe-output", "--human-approved", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["pipeline_status"], "blocked_pending_human")
        self.assertEqual(data["solution_review"]["gate_status"], "fail")
        self.assertEqual(data["solution_review"]["conclusion_zh"], "不通过")
        self.assertFalse(data["solution_review"]["can_proceed_to_plan"])
        self.assertFalse(data["worker_plan"]["generated"])
        missing_ids = {f.get("item") for f in data["solution_review"]["findings"] if f.get("code") == "E_SECTION_MISSING"}
        self.assertEqual(missing_ids, {"S2", "S5", "S6"})
        out = target / "efe-output"
        self.assertFalse((out / "worker-plan.md").exists())
        pending_md = (out / "pending-human.md").read_text(encoding="utf-8")
        self.assertIn("不通过", pending_md)

    def test_human_solution_without_approval_blocks_plan(self):
        target = self.base / "unapproved"
        make_pc_project(target)
        (target / "technical-solution.md").write_text(complete_solution(profiles=("pc",)), encoding="utf-8")
        proc = run_helper(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["solution_review"]["gate_status"], "pending_human")
        self.assertFalse(data["solution_review"]["human_approved"])
        self.assertFalse(data["solution_review"]["can_proceed_to_plan"])
        self.assertFalse(data["worker_plan"]["generated"])
        self.assertFalse((target / "efe-output" / "worker-plan.md").exists())

    def test_human_solution_approved_keeps_solution_and_generates_plan(self):
        target = self.base / "approved"
        shutil.copytree(REPO_ROOT / "examples" / "all-profiles", target)
        solution = complete_solution()
        sol_path = target / "technical-solution.md"
        sol_path.write_text(solution, encoding="utf-8")
        (target / "solution-approval.json").write_text(json.dumps({
            "human_approved": True,
            "approved_by": "synthetic-human",
            "solution_sha256": hashlib.sha256(solution.encode("utf-8")).hexdigest(),
        }), encoding="utf-8")
        proc = run_helper(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["pipeline_status"], "ready_for_development")
        self.assertEqual(data["solution_review"]["source"], "human")
        self.assertEqual(data["solution_review"]["gate_status"], "pass")
        self.assertEqual(data["solution_review"]["approval_source"], "solution-approval.json")
        self.assertTrue(data["solution_review"]["human_approved"])
        self.assertTrue(data["worker_plan"]["generated"])
        self.assertEqual(sol_path.read_text(encoding="utf-8"), solution)
        out = target / "efe-output"
        self.assertTrue((out / "preflight.md").is_file())
        self.assertTrue((out / "preflight.json").is_file())
        self.assertTrue((out / "solution-review.md").is_file())
        self.assertTrue((out / "worker-plan.md").is_file())
        summary = (out / "efe-summary.md").read_text(encoding="utf-8")
        self.assertIn("工具前置检查（preflight）", summary)
        self.assertIn("技术方案审核（solution-review）", summary)
        self.assertIn("Worker 分工调度（worker-plan）", summary)
        if data["preflight"]["status"] == "blocked":
            for item in data["preflight"]["missing_required"]:
                self.assertIn(item["name"], summary)

    def test_declared_missing_solution_path_blocks_pipeline(self):
        target = self.base / "declared-missing"
        shutil.copytree(REPO_ROOT / "examples" / "all-profiles", target)
        (target / "requirements.md").write_text(
            "# 需求\n- 范围：用户管理列表与订单查询\n- 验收标准：静态检查通过，接口单次 <= 3000ms\n",
            encoding="utf-8",
        )
        (target / "efe-input.json").write_text(json.dumps({
            "technical_solution": "missing-solution.md",
            "requirements": "requirements.md",
            "human_approved": True,
            "approved_by": "synthetic-human",
        }), encoding="utf-8")
        proc = run_helper(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["solution_review"]["gate_status"], "fail")
        self.assertFalse(data["solution_review"]["can_proceed_to_plan"])
        self.assertTrue(any(
            f.get("code") == "E_SOLUTION_PATH_MISSING"
            for f in data["solution_review"]["findings"]))
        self.assertFalse(data["worker_plan"]["generated"])
        self.assertEqual(data["pipeline_status"], "blocked_pending_human")
        self.assertFalse((target / "efe-output" / "worker-plan.md").exists())

    def test_pipeline_status_not_ready_without_plan_lanes_or_selected_profiles(self):
        no_plan = self.base / "no-lanes"
        no_plan.mkdir()
        (no_plan / "technical-solution.md").write_text(complete_solution(profiles=()), encoding="utf-8")
        (no_plan / "efe-input.json").write_text(
            json.dumps({"human_approved": True, "approved_by": "synthetic-human"}), encoding="utf-8")
        proc = run_helper(no_plan, "--out", "efe-output", "--json")
        data = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertTrue(data["worker_plan"]["generated"])
        self.assertEqual(data["worker_plan"]["status"], "needs_input")
        self.assertEqual(data["worker_plan"]["lanes_count"], 0)
        self.assertEqual(data["selected"], [])
        self.assertEqual(data["pipeline_status"], "blocked_needs_input")

        no_profiles = self.base / "no-profiles"
        no_profiles.mkdir()
        (no_profiles / "technical-solution.md").write_text(complete_solution(profiles=("delivery",)), encoding="utf-8")
        (no_profiles / "efe-input.json").write_text(
            json.dumps({"human_approved": True, "approved_by": "synthetic-human"}), encoding="utf-8")
        proc = run_helper(no_profiles, "--out", "efe-output", "--json")
        data = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertEqual(data["selected"], [])
        self.assertGreater(data["worker_plan"]["lanes_count"], 0)
        self.assertEqual(data["pipeline_status"], "blocked_pending_human")

    def test_not_applicable_profile_is_not_counted_as_blocked(self):
        target = self.base / "na-profile"
        target.mkdir()
        (target / "fence-profiles.json").write_text(
            json.dumps({"schema_version": 1, "profiles": ["delivery"]}), encoding="utf-8")
        proc = run_helper(target, "--out", "efe-output", "--json")
        self.assertIn(proc.returncode, (1, 3), proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "not_applicable")
        self.assertEqual([p["profile"] for p in data["profiles"]], ["delivery"])
        self.assertEqual(data["profiles"][0]["status"], "not_applicable")
        self.assertEqual(data["blocked"], [])


if __name__ == "__main__":
    unittest.main()
