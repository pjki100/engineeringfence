#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for tools/efe_swarm.py (strict-gate swarm dispatch manifest)."""
from __future__ import annotations

import hashlib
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

import efe_swarm  # noqa: E402

TOOL = TOOLS_DIR / "efe_swarm.py"
SOLUTION_TOOL = TOOLS_DIR / "efe_solution_review.py"
PLAN_TOOL = TOOLS_DIR / "efe_plan.py"
SKILL = REPO_ROOT / "skills" / "efe-swarm" / "SKILL.md"
ALL_PROFILES = (
    "backend", "pc", "miniapp", "performance",
    "api_latency", "delivery", "ui_compare", "flow_verify",
)


def make_pc_project(root: Path) -> None:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "package.json").write_text(
        json.dumps({"name": "synthetic-demo", "scripts": {"test": "node write-marker.js"}, "dependencies": {"vue": "^3.5.0"}}),
        encoding="utf-8",
    )
    (root / "src" / "App.vue").write_text(
        "<template><div>ok</div></template>\n<script setup lang=\"ts\">const a = 1</script>\n",
        encoding="utf-8",
    )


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


def write_solution(root: Path, profiles=("pc",)) -> None:
    (root / "technical-solution.md").write_text(complete_solution(profiles=profiles), encoding="utf-8")


def run_script(script: Path, root: Path, *args: str, env: dict | None = None):
    return subprocess.run(
        [sys.executable, str(script), "--root", str(root), *args],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )


def run_tool(root: Path, *args: str, env: dict | None = None):
    return run_script(TOOL, root, *args, env=env)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def approve_and_plan(root: Path, profiles=("pc",), plan_args=()):
    write_solution(root, profiles=profiles)
    review_proc = run_script(
        SOLUTION_TOOL, root, "--out", "efe-output", "--human-approved", "--approved-by", "synthetic-human", "--json")
    if review_proc.returncode != 0:
        raise AssertionError("solution review failed: %s\n%s" % (review_proc.stdout, review_proc.stderr))
    plan_proc = run_script(PLAN_TOOL, root, "--out", "efe-output", "--json", *plan_args)
    if plan_proc.returncode != 0:
        raise AssertionError("plan failed: %s\n%s" % (plan_proc.stdout, plan_proc.stderr))
    return json.loads(review_proc.stdout), json.loads(plan_proc.stdout)


def blocker_codes(data) -> set:
    return {b.get("code") for b in data.get("blockers", [])}


class EfeSwarmTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.root = self.base / "project"
        self.root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_gate_artifacts_blocks_and_writes_no_workers(self):
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertFalse(data["dispatch_ready"])
        self.assertEqual(data["workers"], [])
        self.assertEqual(data["waves"], [])
        self.assertEqual(data["dispatch_batches"], [])
        self.assertFalse(data["gate"]["satisfied"])
        self.assertFalse(data["auto_create_workers"])
        self.assertTrue(data["spawn_confirmation_required"])
        codes = blocker_codes(data)
        self.assertIn("E_REVIEW_MISSING", codes)
        self.assertIn("E_PLAN_MISSING", codes)
        out = self.root / "efe-output"
        self.assertTrue((out / "swarm-dispatch.md").is_file())
        self.assertTrue((out / "swarm-dispatch.json").is_file())
        saved = load_json(out / "swarm-dispatch.json")
        self.assertNotIn("markdown", saved)
        self.assertEqual(saved["workers"], [])
        md = (out / "swarm-dispatch.md").read_text(encoding="utf-8")
        self.assertIn("不可派发（无 worker brief）", md)
        self.assertIn("E_REVIEW_MISSING", md)
        self.assertIn("不生成任何 worker brief", md)

    def test_solution_review_pending_human_blocks_without_auto_approval(self):
        make_pc_project(self.root)
        write_solution(self.root, profiles=("pc",))
        review_proc = run_script(SOLUTION_TOOL, self.root, "--out", "efe-output", "--json")
        self.assertEqual(review_proc.returncode, 1, review_proc.stdout + review_proc.stderr)
        review = json.loads(review_proc.stdout)
        self.assertEqual(review["gate_status"], "pending_human")
        self.assertFalse(review["human_approved"])
        review_path = self.root / "efe-output" / "solution-review.json"
        solution_path = self.root / "technical-solution.md"
        review_before = file_sha(review_path)
        solution_before = file_sha(solution_path)

        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "pending_human")
        self.assertFalse(data["dispatch_ready"])
        self.assertEqual(data["workers"], [])
        self.assertEqual(data["blockers"], [])
        self.assertTrue(data["pending_human"])
        pending_text = " ".join(p.get("item", "") + " " + p.get("reason", "") for p in data["pending_human"])
        self.assertIn("human_approved", pending_text)
        self.assertIn("不生成 worker brief", pending_text)
        self.assertIn("human_approve_solution", {p.get("action") for p in data["pending_human"]})
        self.assertFalse((self.root / "efe-output" / "worker-plan.json").exists())
        self.assertEqual(file_sha(review_path), review_before)
        self.assertEqual(file_sha(solution_path), solution_before)
        md = (self.root / "efe-output" / "swarm-dispatch.md").read_text(encoding="utf-8")
        self.assertIn("pending_human", md)
        self.assertIn("human_approved", md)
        self.assertIn("不可派发", md)

    def test_solution_review_fail_or_missing_gate_blocks(self):
        make_pc_project(self.root)
        (self.root / "technical-solution.md").write_text(
            complete_solution(profiles=("pc",), omit=("非目标",)), encoding="utf-8")
        review_proc = run_script(
            SOLUTION_TOOL, self.root, "--out", "efe-output", "--human-approved", "--json")
        self.assertEqual(review_proc.returncode, 1, review_proc.stdout + review_proc.stderr)
        self.assertEqual(json.loads(review_proc.stdout)["gate_status"], "fail")
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertIn("E_REVIEW_GATE_FAILED", blocker_codes(data))
        self.assertEqual(data["workers"], [])

        empty_root = self.base / "empty-project"
        empty_root.mkdir()
        review_proc = run_script(SOLUTION_TOOL, empty_root, "--out", "efe-output", "--json")
        self.assertEqual(review_proc.returncode, 1, review_proc.stdout + review_proc.stderr)
        self.assertEqual(json.loads(review_proc.stdout)["gate_status"], "missing")
        proc = run_tool(empty_root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertIn("E_REVIEW_MISSING_GATE", blocker_codes(data))
        self.assertEqual(data["workers"], [])

    def test_approved_review_but_plan_missing_or_draft_blocks(self):
        make_pc_project(self.root)
        write_solution(self.root, profiles=("pc",))
        review_proc = run_script(
            SOLUTION_TOOL, self.root, "--out", "efe-output", "--human-approved", "--approved-by", "synthetic-human", "--json")
        self.assertEqual(review_proc.returncode, 0, review_proc.stdout + review_proc.stderr)
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertIn("E_PLAN_MISSING", blocker_codes(data))
        self.assertEqual(data["workers"], [])

        target = self.base / "draft-plan"
        target.mkdir()
        make_pc_project(target)
        approve_and_plan(target)
        plan_path = target / "efe-output" / "worker-plan.json"
        plan = load_json(plan_path)
        plan["status"] = "draft"
        write_json(plan_path, plan)
        proc = run_tool(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertIn("E_PLAN_NOT_READY", blocker_codes(data))
        self.assertEqual(data["workers"], [])

    def test_stale_or_unverifiable_approval_blocks(self):
        make_pc_project(self.root)
        approve_and_plan(self.root)
        solution_path = self.root / "technical-solution.md"
        solution_path.write_text(solution_path.read_text(encoding="utf-8") + "\n<!-- changed after approval -->\n", encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertIn("E_APPROVAL_STALE", blocker_codes(data))
        self.assertEqual(data["workers"], [])

        target = self.base / "stale-flag"
        target.mkdir()
        make_pc_project(target)
        approve_and_plan(target)
        review_path = target / "efe-output" / "solution-review.json"
        review = load_json(review_path)
        review["approval_stale"] = True
        write_json(review_path, review)
        proc = run_tool(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("E_APPROVAL_STALE", blocker_codes(json.loads(proc.stdout)))

        target2 = self.base / "missing-solution-file"
        target2.mkdir()
        make_pc_project(target2)
        approve_and_plan(target2)
        (target2 / "technical-solution.md").unlink()
        proc = run_tool(target2, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertIn("E_SOLUTION_UNVERIFIABLE", blocker_codes(data))
        self.assertEqual(data["workers"], [])

    def test_plan_gate_mismatch_blocks(self):
        make_pc_project(self.root)
        approve_and_plan(self.root)
        plan_path = self.root / "efe-output" / "worker-plan.json"
        review_path = self.root / "efe-output" / "solution-review.json"
        base_plan = load_json(plan_path)
        base_review = load_json(review_path)

        plan = json.loads(json.dumps(base_plan))
        plan["inputs"]["solution_review"]["human_approved"] = False
        write_json(plan_path, plan)
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertIn("E_PLAN_GATE_MISMATCH", blocker_codes(data))
        self.assertEqual(data["workers"], [])

        plan = json.loads(json.dumps(base_plan))
        plan["solution_gate_satisfied"] = False
        write_json(plan_path, plan)
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("E_PLAN_GATE_NOT_SATISFIED", blocker_codes(json.loads(proc.stdout)))

        write_json(plan_path, base_plan)
        review = json.loads(json.dumps(base_review))
        review["human_approved"] = False
        review["can_proceed_to_plan"] = False
        write_json(review_path, review)
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertIn("E_PLAN_GATE_MISMATCH", blocker_codes(data))
        self.assertEqual(data["workers"], [])

    def test_approved_pc_project_ready_dispatch_contract(self):
        make_pc_project(self.root)
        approve_and_plan(self.root)
        out = self.root / "efe-output"
        review_before = file_sha(out / "solution-review.json")
        plan_before = file_sha(out / "worker-plan.json")
        solution_before = file_sha(self.root / "technical-solution.md")

        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "ready")
        self.assertTrue(data["dispatch_ready"])
        self.assertEqual(data["exit_code"], 0)
        self.assertTrue(data["gate"]["satisfied"])
        self.assertEqual([c["status"] for c in data["gate"]["checks"]], ["pass", "pass", "pass", "pass"])
        self.assertEqual(data["blockers"], [])
        self.assertEqual(data["pending_human"], [])

        lane_ids = [w["lane_id"] for w in data["workers"]]
        self.assertEqual(lane_ids, ["pc-dev", "test-verifier", "integrator", "independent-reviewer"])
        self.assertEqual([w["worker_type"] for w in data["workers"]], ["dev", "test", "integration", "review"])
        self.assertEqual([w["wave"] for w in data["workers"]], [1, 2, 3, 4])
        self.assertEqual(data["waves"][0]["lanes"], ["pc-dev"])
        self.assertEqual(data["parallelism"]["max_active_workers"], 1)
        self.assertEqual(data["convergence"]["owner"], "integrator")

        dev_worker, test_worker, integrator, reviewer = data["workers"]
        self.assertNotEqual(dev_worker["lane_id"], test_worker["lane_id"])
        self.assertFalse(any(
            efe_swarm.patterns_overlap(a, b) for a in dev_worker["owns"] for b in test_worker["owns"]))
        self.assertFalse(any(
            efe_swarm.patterns_overlap(a, b) for a in dev_worker["owns"] for b in reviewer["owns"]))
        self.assertEqual(test_worker["review_owner"], "independent-reviewer")
        self.assertEqual(reviewer["review_owner"], "human")

        combined = data["ownership"] + data["ownership_addendum"]
        report_paths = [w["report_path"] for w in data["workers"]]
        self.assertEqual(len(report_paths), len(set(report_paths)))
        for worker in data["workers"]:
            self.assertTrue(worker["brief"])
            for needle in ("独占文件范围", "验收命令", "报告与回收", "硬边界", "不自动合并/发布/改生产/写库", "BLOCKED_TOOL"):
                self.assertIn(needle, worker["brief"])
            self.assertTrue(worker["owns"])
            self.assertTrue(worker["exclusive_files"])
            self.assertTrue(worker["evidence"])
            self.assertTrue(worker["acceptance_commands"])
            self.assertTrue(worker["branch_suggestion"].startswith("feat/"))
            self.assertTrue(worker["worktree_suggestion"].startswith("../worktrees/"))
            self.assertEqual(efe_swarm.resolve_owner(worker["report_path"], combined), worker["lane_id"])
            self.assertIn("workers/%s/**" % worker["lane_id"], [o["pattern"] for o in data["ownership_addendum"]])
            kinds = {c["kind"] for c in worker["acceptance_commands"]}
            self.assertIn("project", kinds)
        self.assertIn("python3 profiles/pc/check.py --root . --json", [c["command"] for c in dev_worker["acceptance_commands"]])
        integrator_cmds = " ".join(c["command"] for c in integrator["acceptance_commands"])
        self.assertIn("tools/fence_profiles.py", integrator_cmds)
        self.assertIn("--require-acceptance", integrator_cmds)
        self.assertIn("tools/fence_gate.py", integrator_cmds)
        self.assertIn("tools/fence_profiles.py", " ".join(c["command"] for c in reviewer["acceptance_commands"]))

        patterns = [o["pattern"] for o in data["ownership"]]
        self.assertEqual(len(patterns), len(set(patterns)))
        self.assertTrue(set(o["owner"] for o in data["ownership"]) <= set(lane_ids))
        self.assertTrue(any("swarm 派发确认" in p["point"] for p in data["human_approval_points"]))
        self.assertTrue(any("合并" in p["point"] and "发布" in p["point"] for p in data["human_approval_points"]))
        risk_text = " ".join(r["risk"] + " " + r["mitigation"] for r in data["risks"])
        self.assertIn("排队", risk_text)
        self.assertIn("重试", risk_text)
        self.assertIn("不伪造 PASS", risk_text)
        self.assertIn("不自动合并/发布", risk_text)
        self.assertEqual(data["capy_swarm"]["create_workers_tool"], "tools.thread.create")
        self.assertEqual(data["capy_swarm"]["dispatch_tool"], "tools.message.agent")
        self.assertIn("不得伪造 worker", data["capy_swarm"]["ordinary_environment_policy"])
        self.assertIn("tools/fence_profiles.py", " ".join(data["convergence"]["cross_regression_commands"]))
        self.assertIn("tools/fence_gate.py", " ".join(data["convergence"]["cross_regression_commands"]))
        self.assertIn("lane", data["evidence_aggregation"]["required_report_fields"])

        saved = load_json(out / "swarm-dispatch.json")
        self.assertNotIn("markdown", saved)
        self.assertEqual(saved["workers"], data["workers"])
        md = (out / "swarm-dispatch.md").read_text(encoding="utf-8")
        for heading in ("## 门禁检查", "## 并行上限与派发策略", "## 波次与批次", "## Worker 派发清单",
                        "## 文件所有权", "## 汇合、交叉回归与证据汇总", "## Capy /swarm 派发协议",
                        "## 人工审批点", "## 工具前置检查与环境", "## 风险与未确定项"):
            self.assertIn(heading, md)
        for needle in ("tools.thread.create", "tools.message.agent", "workers/pc-dev/report.md",
                       "verification/integration/report.md", "verification/review/review-report.md",
                       "不自动合并/发布", "BLOCKED_TOOL"):
            self.assertIn(needle, md)
        self.assertEqual(file_sha(out / "solution-review.json"), review_before)
        self.assertEqual(file_sha(out / "worker-plan.json"), plan_before)
        self.assertEqual(file_sha(self.root / "technical-solution.md"), solution_before)

    def test_all_profiles_workers_waves_batches_and_separation(self):
        target = self.base / "all-profiles"
        shutil.copytree(REPO_ROOT / "examples" / "all-profiles", target)
        review, plan = approve_and_plan(target, profiles=ALL_PROFILES)
        self.assertEqual(review["gate_status"], "pass")
        self.assertTrue(review["human_approved"])
        self.assertEqual(plan["status"], "ready")
        self.assertEqual(plan["suggested_max_parallel"], 3)

        proc = run_tool(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "ready")
        workers = {w["lane_id"]: w for w in data["workers"]}
        self.assertEqual(list(workers), [
            "backend-dev", "pc-dev", "miniapp-dev", "api-performance-verifier",
            "test-verifier", "integrator", "independent-reviewer",
        ])
        self.assertEqual(workers["backend-dev"]["worker_type"], "dev")
        self.assertEqual(workers["pc-dev"]["worker_type"], "dev")
        self.assertEqual(workers["miniapp-dev"]["worker_type"], "dev")
        self.assertEqual(workers["api-performance-verifier"]["worker_type"], "test")
        self.assertEqual(workers["test-verifier"]["worker_type"], "test")
        self.assertEqual(workers["integrator"]["worker_type"], "integration")
        self.assertEqual(workers["independent-reviewer"]["worker_type"], "review")
        self.assertEqual(data["parallelism"]["max_active_workers"], 3)
        self.assertEqual([w["lanes"] for w in data["waves"]], [
            ["backend-dev", "pc-dev", "miniapp-dev"],
            ["api-performance-verifier", "test-verifier"],
            ["integrator"],
            ["independent-reviewer"],
        ])
        self.assertEqual(data["waves"][0]["batches"], [["backend-dev", "pc-dev", "miniapp-dev"]])
        self.assertEqual([b["lanes"] for b in data["dispatch_batches"]], [
            ["backend-dev", "pc-dev", "miniapp-dev"],
            ["api-performance-verifier", "test-verifier"],
            ["integrator"],
            ["independent-reviewer"],
        ])

        dev_ids = [w["lane_id"] for w in data["workers"] if w["worker_type"] == "dev"]
        test_ids = [w["lane_id"] for w in data["workers"] if w["worker_type"] == "test"]
        review_ids = [w["lane_id"] for w in data["workers"] if w["worker_type"] == "review"]
        self.assertTrue(set(dev_ids).isdisjoint(test_ids))
        for dev_id in dev_ids:
            for test_id in test_ids:
                self.assertFalse(any(
                    efe_swarm.patterns_overlap(a, b)
                    for a in workers[dev_id]["owns"] for b in workers[test_id]["owns"]
                ), "%s and %s must have disjoint file scopes" % (dev_id, test_id))
            for rev_id in review_ids:
                self.assertFalse(any(
                    efe_swarm.patterns_overlap(a, b)
                    for a in workers[dev_id]["owns"] for b in workers[rev_id]["owns"]
                ))
        for test_id in test_ids:
            self.assertEqual(workers[test_id]["review_owner"], "independent-reviewer")
            self.assertIn("独立于实现", workers[test_id]["brief"])
            self.assertIn("独立于实现", workers[test_id]["worker_type_label"])
        self.assertEqual(workers["independent-reviewer"]["review_owner"], "human")
        self.assertIn("独立审核", workers["independent-reviewer"]["brief"])
        self.assertIn("独立于实现", workers["test-verifier"]["brief"])

        ownership = data["ownership"]
        self.assertEqual(efe_swarm.resolve_owner("backend/src/main/java/com/example/demo/controller/UserController.java", ownership), "backend-dev")
        self.assertEqual(efe_swarm.resolve_owner("backend/pom.xml", ownership), "integrator")
        self.assertEqual(efe_swarm.resolve_owner("pc/src/App.vue", ownership), "pc-dev")
        self.assertEqual(efe_swarm.resolve_owner("pc/package.json", ownership), "integrator")
        self.assertEqual(efe_swarm.resolve_owner("miniapp/src/App.vue", ownership), "miniapp-dev")
        self.assertEqual(efe_swarm.resolve_owner("miniapp/package.json", ownership), "integrator")
        self.assertEqual(efe_swarm.resolve_owner("api_latency/api-inventory.csv", ownership), "api-performance-verifier")
        self.assertEqual(efe_swarm.resolve_owner("performance/plan.json", ownership), "api-performance-verifier")
        self.assertEqual(efe_swarm.resolve_owner("ui-compare/manifest.json", ownership), "test-verifier")
        self.assertEqual(efe_swarm.resolve_owner("flow-verification/plan.json", ownership), "test-verifier")
        self.assertEqual(efe_swarm.resolve_owner("delivery/delivery-outputs.json", ownership), "integrator")
        self.assertEqual(efe_swarm.resolve_owner("verification/review/report.md", ownership), "independent-reviewer")
        self.assertEqual(efe_swarm.resolve_owner("verification/integration/report.md", ownership), "integrator")
        self.assertEqual(efe_swarm.resolve_owner("workers/backend-dev/report.md", data["ownership"] + data["ownership_addendum"]), "backend-dev")

        cross = " ".join(data["convergence"]["cross_regression_commands"])
        self.assertIn("tools/fence_profiles.py", cross)
        self.assertIn("tools/fence_gate.py", cross)
        for profile in ALL_PROFILES:
            self.assertIn("profiles/%s/check.py" % profile, cross)
        self.assertEqual(workers["integrator"]["report_path"], "verification/integration/report.md")
        self.assertEqual(workers["independent-reviewer"]["report_path"], "verification/review/review-report.md")
        self.assertIn("backend/check.py --root backend --json", " ".join(c["command"] for c in workers["backend-dev"]["acceptance_commands"]))
        self.assertIn("profiles/api_latency/check.py", " ".join(c["command"] for c in workers["api-performance-verifier"]["acceptance_commands"]))
        md = (target / "efe-output" / "swarm-dispatch.md").read_text(encoding="utf-8")
        for lane_id in workers:
            self.assertIn(lane_id, md)
            self.assertIn("workers/%s/report.md" % lane_id if lane_id not in ("integrator", "independent-reviewer") else lane_id, md)

    def test_parallel_cap_splits_wave_into_batches(self):
        target = self.base / "all-profiles-cap"
        shutil.copytree(REPO_ROOT / "examples" / "all-profiles", target)
        write_json(target / "efe-input.json", {"parallelism_cap": 2})
        review, plan = approve_and_plan(target, profiles=ALL_PROFILES)
        self.assertTrue(review["human_approved"])
        self.assertEqual(plan["suggested_max_parallel"], 2)
        proc = run_tool(target, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "ready")
        self.assertEqual(data["parallelism"]["max_active_workers"], 2)
        self.assertEqual(data["waves"][0]["batches"], [["backend-dev", "pc-dev"], ["miniapp-dev"]])
        self.assertEqual(data["waves"][0]["active_limit"], 2)
        self.assertEqual(data["dispatch_batches"][0]["lanes"], ["backend-dev", "pc-dev"])
        self.assertEqual(data["dispatch_batches"][1]["lanes"], ["miniapp-dev"])
        self.assertEqual(data["dispatch_batches"][1]["queue_after"], ["backend-dev", "pc-dev"])
        self.assertIn("排队", data["dispatch_batches"][1]["note"])
        self.assertTrue(all(len(b["lanes"]) <= 2 for b in data["dispatch_batches"]))
        md = (target / "efe-output" / "swarm-dispatch.md").read_text(encoding="utf-8")
        self.assertIn("并行上限", md)
        self.assertIn("排队", md)

    def test_plan_ownership_conflicts_block(self):
        make_pc_project(self.root)
        approve_and_plan(self.root)
        plan_path = self.root / "efe-output" / "worker-plan.json"
        base_plan = load_json(plan_path)

        def assert_blocked(mutator, expected_code):
            plan = json.loads(json.dumps(base_plan))
            mutator(plan)
            write_json(plan_path, plan)
            proc = run_tool(self.root, "--out", "efe-output", "--json")
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(data["status"], "blocked")
            self.assertEqual(data["workers"], [])
            self.assertIn(expected_code, blocker_codes(data), data["blockers"])

        def duplicate_pattern(plan):
            plan["ownership"].append({"pattern": "src/**", "owner": "test-verifier", "note": "conflict"})
        assert_blocked(duplicate_pattern, "E_OWNERSHIP_CONFLICT")

        def overlap_test_with_impl(plan):
            for lane in plan["lanes"]:
                if lane["id"] == "test-verifier":
                    lane["owns"].append("src/components/**")
            plan["ownership"].append({"pattern": "src/components/**", "owner": "test-verifier", "note": "overlap"})
        assert_blocked(overlap_test_with_impl, "E_IMPL_SEPARATION_OVERLAP")

        def unknown_owner(plan):
            plan["ownership"].append({"pattern": "extra/**", "owner": "ghost-worker", "note": "unknown"})
        assert_blocked(unknown_owner, "E_OWNERSHIP_UNKNOWN_OWNER")

        def lane_claims_other_pattern(plan):
            for lane in plan["lanes"]:
                if lane["id"] == "test-verifier":
                    lane["owns"].append("src/**")
        assert_blocked(lane_claims_other_pattern, "E_OWNERSHIP_CONFLICT")

    def test_plan_role_separation_and_dependency_validation_blocks(self):
        make_pc_project(self.root)
        approve_and_plan(self.root)
        plan_path = self.root / "efe-output" / "worker-plan.json"
        base_plan = load_json(plan_path)

        def assert_blocked(mutator, expected_code):
            plan = json.loads(json.dumps(base_plan))
            mutator(plan)
            write_json(plan_path, plan)
            proc = run_tool(self.root, "--out", "efe-output", "--json")
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(data["status"], "blocked")
            self.assertEqual(data["workers"], [])
            self.assertIn(expected_code, blocker_codes(data), data["blockers"])

        def set_group(lane_id, group):
            def mutate(plan):
                for lane in plan["lanes"]:
                    if lane["id"] == lane_id:
                        lane["group"] = group
            return mutate
        assert_blocked(set_group("test-verifier", "implementation"), "E_TEST_WORKER_MISSING")
        assert_blocked(set_group("independent-reviewer", "verification"), "E_REVIEW_WORKER_MISSING")
        assert_blocked(set_group("integrator", "verification"), "E_INTEGRATION_WORKER_MISSING")

        def self_review(plan):
            for lane in plan["lanes"]:
                if lane["id"] == "pc-dev":
                    lane["review_owner"] = "pc-dev"
        assert_blocked(self_review, "E_SELF_REVIEW")

        def invalid_review_owner(plan):
            for lane in plan["lanes"]:
                if lane["id"] == "pc-dev":
                    lane["review_owner"] = "integrator"
        assert_blocked(invalid_review_owner, "E_REVIEW_OWNER_INVALID")

        def missing_convergence_owner(plan):
            plan["convergence"]["owner"] = ""
        assert_blocked(missing_convergence_owner, "E_CONVERGENCE_OWNER_MISSING")

        def invalid_convergence_owner(plan):
            plan["convergence"]["owner"] = "pc-dev"
        assert_blocked(invalid_convergence_owner, "E_CONVERGENCE_OWNER_INVALID")

        def unknown_dependency(plan):
            for lane in plan["lanes"]:
                if lane["id"] == "test-verifier":
                    lane["depends_on"].append("missing-lane")
        assert_blocked(unknown_dependency, "E_PLAN_DEPENDENCY_UNKNOWN")

        def dependency_wave_cycle(plan):
            for lane in plan["lanes"]:
                if lane["id"] == "pc-dev":
                    lane["depends_on"].append("test-verifier")
        assert_blocked(dependency_wave_cycle, "E_PLAN_DEPENDENCY_WAVE")

        def wave_mismatch(plan):
            plan["waves"][0]["lanes"].append("test-verifier")
        assert_blocked(wave_mismatch, "E_PLAN_INVALID_WAVES")

        def missing_test_dependency(plan):
            for lane in plan["lanes"]:
                if lane["id"] == "test-verifier":
                    lane["depends_on"] = []
            for wave in plan["waves"]:
                if wave["wave"] == 2:
                    wave["depends_on"] = []
        assert_blocked(missing_test_dependency, "E_TEST_DEPENDENCY_MISSING")

        def missing_integration_dependency(plan):
            for lane in plan["lanes"]:
                if lane["id"] == "integrator":
                    lane["depends_on"] = [d for d in lane["depends_on"] if d != "test-verifier"]
            for wave in plan["waves"]:
                if wave["wave"] == 3:
                    wave["depends_on"] = [d for d in wave["depends_on"] if d != "test-verifier"]
        assert_blocked(missing_integration_dependency, "E_INTEGRATION_DEPENDENCY_MISSING")

        def missing_review_dependency(plan):
            for lane in plan["lanes"]:
                if lane["id"] == "independent-reviewer":
                    lane["depends_on"] = []
            for wave in plan["waves"]:
                if wave["wave"] == 4:
                    wave["depends_on"] = []
        assert_blocked(missing_review_dependency, "E_REVIEW_DEPENDENCY_MISSING")

        def invalid_parallelism(plan):
            plan["suggested_max_parallel"] = 0
            plan["parallelism"]["cap"] = 0
        assert_blocked(invalid_parallelism, "E_PLAN_INVALID_PARALLELISM")

        def empty_lanes(plan):
            plan["lanes"] = []
        assert_blocked(empty_lanes, "E_PLAN_NO_LANES")

    def test_invalid_json_and_wrong_tool_block(self):
        make_pc_project(self.root)
        approve_and_plan(self.root)
        out = self.root / "efe-output"
        review_path = out / "solution-review.json"
        plan_path = out / "worker-plan.json"
        base_review = review_path.read_text(encoding="utf-8")
        base_plan = plan_path.read_text(encoding="utf-8")

        review_path.write_text("{bad-json", encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertIn("E_REVIEW_INVALID", blocker_codes(data))
        self.assertEqual(data["workers"], [])

        review_path.write_text(base_review, encoding="utf-8")
        plan_path.write_text("{bad-json", encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertIn("E_PLAN_INVALID", blocker_codes(data))
        self.assertEqual(data["workers"], [])

        review = json.loads(base_review)
        review["tool"] = "not_a_gate_tool"
        write_json(review_path, review)
        plan_path.write_text(base_plan, encoding="utf-8")
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("E_REVIEW_INVALID", blocker_codes(json.loads(proc.stdout)))

        write_json(review_path, json.loads(base_review))
        plan = json.loads(base_plan)
        plan["tool"] = "not_a_plan_tool"
        write_json(plan_path, plan)
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("E_PLAN_INVALID", blocker_codes(json.loads(proc.stdout)))

    def test_offline_no_target_execution_no_secret_leak(self):
        make_pc_project(self.root)
        (self.root / "write-marker.js").write_text(
            "require('fs').writeFileSync('marker.txt','ran');\n", encoding="utf-8")
        secret = "swarm-secret-value-xyz"
        write_json(self.root / "efe-input.json", {"unknown_secret_field": secret})
        approve_and_plan(self.root)
        env = os.environ.copy()
        env["EFE_SWARM_TEST_SECRET"] = secret
        proc = run_tool(self.root, "--out", "efe-output", "--json", env=env)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "ready")
        self.assertFalse((self.root / "marker.txt").exists())
        self.assertFalse((self.root / "node_modules").exists())
        out = self.root / "efe-output"
        for text in (
            proc.stdout,
            proc.stderr,
            (out / "swarm-dispatch.md").read_text(encoding="utf-8"),
            (out / "swarm-dispatch.json").read_text(encoding="utf-8"),
        ):
            self.assertNotIn(secret, text)
        self.assertFalse(data["auto_create_workers"])
        self.assertTrue(data["spawn_confirmation_required"])
        source = TOOL.read_text(encoding="utf-8")
        for forbidden in ("import subprocess", "import socket", "import urllib", "import requests", "http.client", "import httpx"):
            self.assertNotIn(forbidden, source)

    def test_no_write_out_escape_custom_paths_and_bad_root(self):
        make_pc_project(self.root)
        approve_and_plan(self.root)
        out = self.root / "efe-output"
        for name in ("swarm-dispatch.md", "swarm-dispatch.json"):
            if (out / name).exists():
                (out / name).unlink()
        proc = run_tool(self.root, "--out", "efe-output", "--no-write", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["status"], "ready")
        self.assertFalse((out / "swarm-dispatch.md").exists())
        self.assertFalse((out / "swarm-dispatch.json").exists())

        proc = run_tool(self.root, "--out", "../outside")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--out", proc.stderr)
        proc = run_tool(self.root, "--plan", "../evil.json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--plan", proc.stderr)
        proc = run_tool(self.root, "--review", "../evil.json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--review", proc.stderr)
        missing = self.base / "does-not-exist"
        proc = run_tool(missing, "--out", "efe-output")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("--root", proc.stderr)

        shutil.copyfile(out / "solution-review.json", self.root / "custom-review.json")
        shutil.copyfile(out / "worker-plan.json", self.root / "custom-plan.json")
        proc = run_tool(
            self.root, "--out", "efe-output", "--review", "custom-review.json",
            "--plan", "custom-plan.json", "--no-write", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "ready")
        self.assertEqual(data["gate"]["solution_review"]["path"], "custom-review.json")
        self.assertEqual(data["gate"]["worker_plan"]["path"], "custom-plan.json")

    def test_preflight_blocked_is_surfaced_not_hard_block(self):
        make_pc_project(self.root)
        approve_and_plan(self.root)
        write_json(self.root / "efe-output" / "preflight.json", {
            "tool": "efe_preflight",
            "status": "blocked",
            "summary": {
                "status": "blocked",
                "missing_required": [{"id": "node", "name": "Node.js", "suggestion": "安装 Node.js"}],
                "missing_optional": [{"id": "k6", "name": "Grafana k6"}],
                "warnings": ["stack tool missing"],
            },
        })
        proc = run_tool(self.root, "--out", "efe-output", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "ready")
        env = data["environment"]
        self.assertTrue(env["present"])
        self.assertEqual(env["status"], "blocked")
        self.assertEqual(env["missing_required"], ["Node.js"])
        self.assertEqual(env["missing_optional"], ["Grafana k6"])
        self.assertIn("BLOCKED_TOOL", env["note"])
        risk_text = " ".join(r["risk"] + " " + r["mitigation"] for r in data["risks"])
        self.assertIn("Node.js", risk_text)
        self.assertIn("BLOCKED_TOOL", risk_text)
        for worker in data["workers"]:
            self.assertIn("Node.js", worker["brief"])
            self.assertIn("BLOCKED_TOOL", worker["brief"])
        md = (self.root / "efe-output" / "swarm-dispatch.md").read_text(encoding="utf-8")
        self.assertIn("Node.js", md)
        self.assertIn("BLOCKED_TOOL", md)

    def test_skill_contract_document(self):
        self.assertTrue(SKILL.is_file())
        text = SKILL.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: efe-swarm\n"))
        for needle in (
            "$efe-swarm", "tools/efe_swarm.py", "tools.thread.create", "tools.message.agent",
            "solution-review", "human_approved=true", "worker-plan.json", "swarm-dispatch.md",
            "pending_human", "BLOCKED", "BLOCKED_TOOL", "不自动合并", "不自动发布",
            "独立于实现", "交叉回归", "排队", "重试", "证据汇总", "普通环境", "不伪造",
            "一个文件一个 owner", "human_approved", "swarm-dispatch.json",
        ):
            self.assertIn(needle, text)

    def test_helper_functions_ownership_and_overlap(self):
        ownership = [
            {"pattern": "backend/**", "owner": "backend-dev"},
            {"pattern": "backend/pom.xml", "owner": "integrator"},
            {"pattern": "verification/**", "owner": "integrator"},
            {"pattern": "verification/review/**", "owner": "independent-reviewer"},
        ]
        self.assertEqual(efe_swarm.resolve_owner("backend/src/main/java/A.java", ownership), "backend-dev")
        self.assertEqual(efe_swarm.resolve_owner("backend/pom.xml", ownership), "integrator")
        self.assertEqual(efe_swarm.resolve_owner("verification/review/x.md", ownership), "independent-reviewer")
        self.assertEqual(efe_swarm.resolve_owner("verification/integration/report.md", ownership), "integrator")
        self.assertIsNone(efe_swarm.resolve_owner("unknown/file.txt", ownership))
        self.assertTrue(efe_swarm.patterns_overlap("backend/**", "backend/pom.xml"))
        self.assertTrue(efe_swarm.patterns_overlap("verification/**", "verification/review/**"))
        self.assertFalse(efe_swarm.patterns_overlap("src/**", "tests/**"))
        self.assertGreater(efe_swarm.pattern_specificity("backend/pom.xml"), efe_swarm.pattern_specificity("backend/**"))


if __name__ == "__main__":
    unittest.main()
