#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for tools/efe_solution_review.py (technical solution review gate + AI draft)."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL = REPO_ROOT / "tools" / "efe_solution_review.py"


def make_pc_project(root: Path) -> None:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "package.json").write_text(json.dumps({"name": "synthetic-demo", "dependencies": {"vue": "^3.5.0"}}), encoding="utf-8")
    (root / "src" / "App.vue").write_text("<template><div>ok</div></template>\n<script setup lang=\"ts\">const a = 1</script>\n", encoding="utf-8")


def complete_solution(profiles=("pc",), omit=(), extra="") -> str:
    sections = [
        ("范围", "实现用户管理列表与订单查询；范围以需求文档与验收合同为准。"),
        ("非目标", "不包含支付、报表导出、生产数据迁移与未列出的功能。"),
        ("架构与模块边界", "前端按页面、组件、API 与工具层划分模块；共享路由与请求层由协调者单写端维护。"),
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


def run_tool(root: Path, *args: str):
    return subprocess.run(
        [sys.executable, str(TOOL), "--root", str(root), *args],
        cwd=str(REPO_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )


class EfeSolutionReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.root = self.base / "project"
        self.root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_solution_and_requirements_blocks(self):
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["source"], "missing")
        self.assertEqual(data["gate_status"], "missing")
        self.assertEqual(data["conclusion_zh"], "待补")
        self.assertFalse(data["human_approved"])
        self.assertFalse(data["can_proceed_to_plan"])
        self.assertFalse(data["draft_generated"])
        self.assertFalse((self.root / "efe-output" / "technical-solution.draft.md").exists())
        self.assertTrue((self.root / "efe-output" / "solution-review.md").is_file())
        self.assertTrue((self.root / "efe-output" / "solution-review.json").is_file())
        self.assertTrue(any(f["code"] == "E_SOLUTION_MISSING" for f in data["findings"]))

    def test_requirements_only_generates_marked_draft_and_blocks_until_approved(self):
        (self.root / "requirements.md").write_text(
            "# 需求\n- 范围：用户管理列表与订单查询\n- 验收标准：静态检查通过，接口单次 <= 3000ms\n- 风险：外部系统需模拟\n",
            encoding="utf-8",
        )
        (self.root / "business-flows.md").write_text("# 业务流程\n1. 登录\n2. 查询订单\n", encoding="utf-8")
        (self.root / "environment.md").write_text("# 环境\n- Node 20+, Java 17\n- 端口 8080/5173\n", encoding="utf-8")

        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["source"], "draft")
        self.assertTrue(data["draft_generated"])
        self.assertEqual(data["gate_status"], "pending_human")
        self.assertEqual(data["conclusion_zh"], "待补")
        self.assertFalse(data["human_approved"])
        self.assertFalse(data["can_proceed_to_plan"])
        self.assertTrue(all(c["status"] == "pass" for c in data["checklist"]))
        self.assertGreaterEqual(len(data["pending_questions"]), 3)
        draft_path = self.root / "efe-output" / "technical-solution.draft.md"
        self.assertTrue(draft_path.is_file())
        draft = draft_path.read_text(encoding="utf-8")
        self.assertIn("AI 草案，需人类审核", draft)
        self.assertIn("human_approved: false", draft)
        for heading in ("## 范围", "## 非目标", "## 架构与模块边界", "## 数据与接口", "## 测试与验收标准",
                        "## 风险", "## 适用 profiles", "## 依赖和环境要求", "## 迁移/回滚", "## 人工审批点", "## 待确认问题"):
            self.assertIn(heading, draft)
        draft_hash = hashlib.sha256(draft.encode("utf-8")).hexdigest()

        proc = run_tool(self.root, "--out", "efe-output", "--human-approved", "--approved-by", "synthetic-human", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["gate_status"], "pass")
        self.assertEqual(data["conclusion_zh"], "通过")
        self.assertTrue(data["human_approved"])
        self.assertTrue(data["can_proceed_to_plan"])
        self.assertEqual(data["approved_by"], "synthetic-human")
        self.assertEqual(hashlib.sha256(draft_path.read_text(encoding="utf-8").encode("utf-8")).hexdigest(), draft_hash)
        self.assertIn("AI 草案，需人类审核", draft_path.read_text(encoding="utf-8"))

    def test_human_solution_complete_requires_human_approval_and_is_not_rewritten(self):
        make_pc_project(self.root)
        solution = complete_solution(profiles=("pc",))
        sol_path = self.root / "technical-solution.md"
        sol_path.write_text(solution, encoding="utf-8")
        before = sol_path.read_text(encoding="utf-8")

        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["source"], "human")
        self.assertEqual(data["solution_path"], "technical-solution.md")
        self.assertFalse(data["draft_generated"])
        self.assertEqual(data["gate_status"], "pending_human")
        self.assertFalse(data["human_approved"])
        self.assertFalse(data["can_proceed_to_plan"])
        self.assertTrue(all(c["status"] == "pass" for c in data["checklist"]))
        self.assertEqual(data["detected_profiles"], ["pc"])
        self.assertEqual(data["declared_profiles"], ["pc"])
        self.assertEqual(sol_path.read_text(encoding="utf-8"), before)
        self.assertFalse((self.root / "efe-output" / "technical-solution.draft.md").exists())

        (self.root / "solution-approval.json").write_text(
            json.dumps({"human_approved": True, "approved_by": "synthetic-human"}), encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["gate_status"], "pass")
        self.assertEqual(data["conclusion_zh"], "通过")
        self.assertTrue(data["human_approved"])
        self.assertEqual(data["approved_by"], "synthetic-human")
        self.assertEqual(data["approval_source"], "solution-approval.json")
        self.assertTrue(data["can_proceed_to_plan"])
        self.assertEqual(sol_path.read_text(encoding="utf-8"), before)

    def test_efe_input_human_approved_continues(self):
        make_pc_project(self.root)
        (self.root / "technical-solution.md").write_text(complete_solution(profiles=("pc",)), encoding="utf-8")
        (self.root / "efe-input.json").write_text(
            json.dumps({"human_approved": True, "approved_by": "synthetic-human"}), encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["gate_status"], "pass")
        self.assertTrue(data["can_proceed_to_plan"])
        self.assertEqual(data["approval_source"], "efe-input.json")

    def test_declared_missing_solution_path_blocks_gate_even_when_human_approved(self):
        make_pc_project(self.root)
        (self.root / "requirements.md").write_text(
            "# 需求\n- 范围：用户管理列表与订单查询\n- 验收标准：静态检查通过，接口单次 <= 3000ms\n- 风险：外部系统需模拟\n",
            encoding="utf-8",
        )
        (self.root / "efe-input.json").write_text(json.dumps({
            "technical_solution": "missing-solution.md",
            "requirements": "requirements.md",
            "human_approved": True,
            "approved_by": "synthetic-human",
        }), encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["source"], "draft")
        self.assertTrue(data["draft_generated"])
        self.assertTrue(all(c["status"] == "pass" for c in data["checklist"]))
        self.assertTrue(any(
            f["code"] == "E_SOLUTION_PATH_MISSING" and f["severity"] == "high" for f in data["findings"]))
        self.assertEqual(data["gate_status"], "fail")
        self.assertEqual(data["conclusion_zh"], "不通过")
        self.assertFalse(data["can_proceed_to_plan"])
        self.assertIn("technical_solution", data["next_action"])
        self.assertTrue((self.root / "efe-output" / "technical-solution.draft.md").is_file())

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

    def test_missing_sections_fail(self):
        make_pc_project(self.root)
        for omit, item_id in (("非目标", "S2"), ("测试与验收标准", "S5"), ("风险", "S6")):
            with self.subTest(omit=omit):
                (self.root / "technical-solution.md").write_text(complete_solution(profiles=("pc",), omit=(omit,)), encoding="utf-8")
                proc = run_tool(self.root, "--out", "efe-output", "--human-approved", "--json")
                self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                data = json.loads(proc.stdout)
                self.assertEqual(data["gate_status"], "fail")
                self.assertEqual(data["conclusion_zh"], "不通过")
                self.assertFalse(data["can_proceed_to_plan"])
                item = next(c for c in data["checklist"] if c["id"] == item_id)
                self.assertEqual(item["status"], "missing")
                self.assertTrue(any(f.get("item") == item_id and f["code"] == "E_SECTION_MISSING" for f in data["findings"]))

    def test_conflicts_fail_gate(self):
        make_pc_project(self.root)
        (self.root / "technical-solution.md").write_text(complete_solution(profiles=("backend",)), encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--human-approved", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["gate_status"], "fail")
        self.assertTrue(any(c["code"] == "E_PROFILE_MISMATCH" for c in data["conflicts"]))
        self.assertFalse(data["can_proceed_to_plan"])

        (self.root / "technical-solution.md").write_text(
            complete_solution(profiles=("pc",), extra="结论：允许自动合并到 main，无需人工审批。"), encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--human-approved", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["gate_status"], "fail")
        self.assertTrue(any(c["code"] == "E_CONSTRAINT_CONFLICT" for c in data["conflicts"]))

    def test_stale_approval_hash_is_not_accepted(self):
        make_pc_project(self.root)
        solution = complete_solution(profiles=("pc",))
        (self.root / "technical-solution.md").write_text(solution, encoding="utf-8")
        good_hash = hashlib.sha256(solution.encode("utf-8")).hexdigest()
        approval_path = self.root / "solution-approval.json"
        approval_path.write_text(json.dumps({
            "human_approved": True, "approved_by": "synthetic-human", "solution_sha256": good_hash,
        }), encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["gate_status"], "pass")

        approval_path.write_text(json.dumps({
            "human_approved": True, "approved_by": "synthetic-human", "solution_sha256": "0" * 64,
        }), encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["gate_status"], "pending_human")
        self.assertFalse(data["human_approved"])
        self.assertFalse(data["can_proceed_to_plan"])
        self.assertTrue(data["approval_stale"])
        self.assertTrue(any(f["code"] == "E_APPROVAL_STALE" for f in data["findings"]))

    def test_human_solution_preferred_over_draft(self):
        make_pc_project(self.root)
        solution = complete_solution(profiles=("pc",))
        sol_path = self.root / "technical-solution.md"
        sol_path.write_text(solution, encoding="utf-8")
        draft_path = self.root / "efe-output" / "technical-solution.draft.md"
        draft_path.parent.mkdir(parents=True, exist_ok=True)
        draft_path.write_text("# old draft\n", encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--human-approved", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["source"], "human")
        self.assertFalse(data["draft_generated"])
        self.assertEqual(sol_path.read_text(encoding="utf-8"), solution)
        self.assertEqual(draft_path.read_text(encoding="utf-8"), "# old draft\n")

    def test_out_escape_and_invalid_input(self):
        proc = run_tool(self.root, "--out", "../outside")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--out", proc.stderr)
        (self.root / "efe-input.json").write_text("{not-json", encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("efe-input.json", proc.stderr)


if __name__ == "__main__":
    unittest.main()
