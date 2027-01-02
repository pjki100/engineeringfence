#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for EFE lifecycle auto-trigger: activation, stage detection, hooks, rules, docs."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
sys.path.insert(0, str(TOOLS_DIR))
import efe_activate  # noqa: E402

ACTIVATE_TOOL = TOOLS_DIR / "efe_activate.py"
RUN_TOOL = TOOLS_DIR / "efe_run.py"
O_IDS = ["O01", "O02", "O03", "O04", "O05", "O06", "O07", "O08", "O09", "O10"]
ALL_PROFILES = ["backend", "pc", "miniapp", "performance", "api_latency", "delivery", "ui_compare", "flow_verify"]


def run_activate(root: Path, *args: str):
    return subprocess.run(
        [sys.executable, str(ACTIVATE_TOOL), "--root", str(root), *args],
        cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8",
    )


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path: Path, data) -> None:
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def add_marker(root: Path, active=True) -> None:
    write_json(root / "efe-output" / "efe-active.json", {
        "schema_version": 1,
        "kind": "efe-activation",
        "active": active,
        "tool": "efe",
        "tool_version": "1.0.0",
        "activated_at": "2027-01-01T00:00:00+00:00",
        "notes": "test marker; no secrets",
    })


def add_preflight(root: Path, status="ready") -> None:
    write_json(root / "efe-output" / "preflight.json", {"status": status, "business_failure": False})


def add_solution_review(root: Path, gate="pass", approved=True, can_proceed=True, stale=False) -> None:
    write_json(root / "efe-output" / "solution-review.json", {
        "gate_status": gate,
        "human_approved": approved,
        "can_proceed_to_plan": can_proceed,
        "approval_stale": stale,
    })


def add_worker_plan(root: Path, status="ready", gate_ok=True) -> None:
    write_json(root / "efe-output" / "worker-plan.json", {
        "status": status,
        "solution_gate_satisfied": gate_ok,
    })


def add_swarm(root: Path, status="ready", report_paths=None) -> None:
    paths = report_paths if report_paths is not None else ["workers/dev-a/report.md", "workers/dev-b/report.md"]
    write_json(root / "efe-output" / "swarm-dispatch.json", {
        "status": status,
        "dispatch_ready": status == "ready",
        "workers": [{"lane_id": "lane-%d" % i, "report_path": p} for i, p in enumerate(paths)],
    })


def add_verify_setup(root: Path) -> None:
    write_text(root / ".agents" / "skills" / "verify-demo" / "SKILL.md",
               "---\nname: verify-demo\ndescription: demo\n---\n\n# verify-demo\n")
    write_text(root / "features" / "README.md", "# features\n")


def add_manifest(root: Path, profiles=("pc", "ui_compare", "flow_verify", "performance", "api_latency", "delivery"),
                 profile_roots=None, decision=None) -> None:
    data = {"schema_version": 1, "profiles": list(profiles)}
    if profile_roots:
        data["profile_roots"] = profile_roots
    if decision:
        data["decision"] = decision
    write_json(root / "fence-profiles.json", data)


def add_evidence(root: Path, profiles) -> None:
    profiles = set(profiles)
    if "ui_compare" in profiles:
        write_text(root / "ui-compare" / "manifest.json", "{}\n")
    if "flow_verify" in profiles:
        write_text(root / "flow-verification" / "plan.json", "{}\n")
        write_text(root / "flow-verification" / "results.json", "{}\n")
    if "performance" in profiles:
        write_text(root / "performance" / "plan.json", "{}\n")
        write_text(root / "performance" / "result.json", "{}\n")
    if "api_latency" in profiles:
        write_text(root / "api-inventory.csv", "method,route\n")
        write_text(root / "api-samples.csv", "sample_id\n")


def add_delivery(root: Path, report_stage="acceptance", review_status="approved",
                 statuses=None, o10_merge="not_submitted", no_upstream=False, rel="delivery-outputs.json") -> None:
    if statuses is None:
        statuses = {oid: "pass" for oid in O_IDS}
    outputs = []
    for oid in O_IDS:
        item = {"id": oid, "status": statuses.get(oid, "not_run")}
        if oid == "O10":
            item["details"] = {"patch": {"merge_status": o10_merge, "no_upstream_change": no_upstream}}
        outputs.append(item)
    write_json(root / rel, {"report_stage": report_stage, "review_status": review_status, "outputs": outputs})


def add_feedback(root: Path, status: str) -> None:
    write_json(root / "efe-output" / "feedback" / "feedback.json", {
        "status": status,
        "submission": {"pr_submitted": status == "pr_opened", "merge_status": "open" if status == "pr_opened" else "not_submitted"},
    })


def add_quality_gate(root: Path, passed=True, blockers=0, majors=0, rel="QUALITY_GATE_DECISION.json") -> None:
    write_json(root / rel, {"pass": passed, "blocker_count": blockers, "major_count": majors})
    report_rel = (rel.rsplit("/", 1)[0] + "/QUALITY_GATE_REPORT.md") if "/" in rel else "QUALITY_GATE_REPORT.md"
    write_text(root / report_rel, "# report\n")


def base_to_worker_plan_ready(root: Path) -> None:
    add_marker(root)
    add_preflight(root, "ready")
    add_solution_review(root, "pass", True, True)
    add_worker_plan(root, "ready", True)


def base_to_swarm_ready(root: Path) -> None:
    base_to_worker_plan_ready(root)
    add_swarm(root, "ready")


def base_to_delivery_complete(root: Path, o10_status="not_applicable", o10_merge="not_submitted", no_upstream=True) -> None:
    base_to_worker_plan_ready(root)
    add_swarm(root, "ready")
    for rel in ("workers/dev-a/report.md", "workers/dev-b/report.md", "verification/integration/report.md"):
        write_text(root / rel, "# report\n")
    add_verify_setup(root)
    add_manifest(root)
    add_evidence(root, ALL_PROFILES)
    statuses = {oid: "pass" for oid in O_IDS}
    statuses["O10"] = o10_status
    add_delivery(root, statuses=statuses, o10_merge=o10_merge, no_upstream=no_upstream)


def build_stage_fixture(root: Path, name: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    if name == "inactive":
        return
    if name == "non_efe":
        write_text(root / "package.json", json.dumps({"name": "demo", "dependencies": {"vue": "^3.5.0"}}))
        write_text(root / "src" / "App.vue", "<template><div>ok</div></template>\n")
        return
    if name == "preflight_pending":
        add_marker(root)
        return
    if name == "preflight_blocked":
        add_marker(root)
        add_preflight(root, "blocked")
        return
    if name == "solution_input_missing":
        add_marker(root)
        add_preflight(root, "ready")
        return
    if name == "solution_draft_pending":
        add_marker(root)
        add_preflight(root, "ready")
        write_text(root / "requirements.md", "# req\n")
        return
    if name == "solution_review_pending":
        add_marker(root)
        add_preflight(root, "ready")
        write_text(root / "technical-solution.md", "# solution\n")
        return
    if name == "solution_review_failed":
        add_marker(root)
        add_preflight(root, "ready")
        add_solution_review(root, "fail", False, False)
        return
    if name == "awaiting_solution_approval":
        add_marker(root)
        add_preflight(root, "ready")
        add_solution_review(root, "pending_human", False, False)
        return
    if name == "awaiting_solution_approval_stale":
        add_marker(root)
        add_preflight(root, "ready")
        add_solution_review(root, "pending_human", False, False, stale=True)
        return
    if name == "worker_plan_pending":
        add_marker(root)
        add_preflight(root, "ready")
        add_solution_review(root, "pass", True, True)
        return
    if name == "worker_plan_needs_input":
        add_marker(root)
        add_preflight(root, "ready")
        add_solution_review(root, "pass", True, True)
        add_worker_plan(root, "needs_input", False)
        return
    if name == "swarm_dispatch_pending":
        base_to_worker_plan_ready(root)
        return
    if name == "swarm_blocked":
        base_to_worker_plan_ready(root)
        add_swarm(root, "blocked")
        return
    if name == "awaiting_swarm_approval":
        base_to_worker_plan_ready(root)
        add_swarm(root, "pending_human")
        return
    if name == "awaiting_dispatch_confirmation":
        base_to_swarm_ready(root)
        return
    if name == "parallel_development":
        base_to_swarm_ready(root)
        write_text(root / "workers" / "dev-a" / "report.md", "# report\n")
        return
    if name == "parallel_convergence":
        base_to_swarm_ready(root)
        write_text(root / "workers" / "dev-a" / "report.md", "# report\n")
        write_text(root / "workers" / "dev-b" / "report.md", "# report\n")
        return
    if name == "verification_setup":
        base_to_swarm_ready(root)
        write_text(root / "workers" / "dev-a" / "report.md", "# report\n")
        write_text(root / "workers" / "dev-b" / "report.md", "# report\n")
        write_text(root / "verification" / "integration" / "report.md", "# integration\n")
        return
    if name == "verification_evidence_pending":
        build_stage_fixture(root, "verification_setup")
        add_verify_setup(root)
        add_manifest(root)
        return
    if name == "delivery_outputs_pending":
        build_stage_fixture(root, "verification_setup")
        add_verify_setup(root)
        add_manifest(root)
        add_evidence(root, ALL_PROFILES)
        return
    if name == "delivery_outputs_incomplete":
        build_stage_fixture(root, "verification_setup")
        add_verify_setup(root)
        add_manifest(root)
        add_evidence(root, ALL_PROFILES)
        statuses = {oid: "pass" for oid in O_IDS}
        statuses["O04"] = "not_run"
        add_delivery(root, statuses=statuses)
        return
    if name == "upstream_feedback_pending":
        base_to_delivery_complete(root, o10_status="blocked", no_upstream=False)
        return
    if name == "awaiting_feedback_authorization":
        base_to_delivery_complete(root, o10_status="blocked", no_upstream=False)
        add_feedback(root, "sanitized_pending_human")
        return
    if name == "feedback_blocked":
        base_to_delivery_complete(root, o10_status="blocked", no_upstream=False)
        write_json(root / "efe-output" / "feedback" / "rejected.json", {"error": "blocked"})
        return
    if name == "feedback_submission_blocked":
        base_to_delivery_complete(root, o10_status="blocked", no_upstream=False)
        add_feedback(root, "submission_blocked")
        return
    if name == "feedback_pr_opened_incomplete":
        base_to_delivery_complete(root, o10_status="blocked", no_upstream=False)
        add_feedback(root, "pr_opened")
        return
    if name == "quality_gate_pending":
        base_to_delivery_complete(root)
        return
    if name == "quality_gate_failed":
        base_to_delivery_complete(root)
        add_quality_gate(root, passed=False, blockers=1)
        return
    if name == "independent_review_pending":
        base_to_delivery_complete(root)
        add_quality_gate(root, passed=True)
        return
    if name == "rsi_learning_loop_pending":
        base_to_delivery_complete(root)
        add_quality_gate(root, passed=True)
        write_text(root / "verification" / "review" / "review-report.md", "# review\n")
        return
    if name == "awaiting_human_acceptance":
        base_to_delivery_complete(root)
        add_quality_gate(root, passed=True)
        write_text(root / "verification" / "review" / "review-report.md", "# review\n")
        write_text(root / "lessons-ledger.tsv", "id\tsummary\n")
        return
    if name == "awaiting_human_acceptance_pr_open":
        base_to_delivery_complete(root, o10_status="pass", o10_merge="open", no_upstream=False)
        add_feedback(root, "pr_opened")
        add_quality_gate(root, passed=True)
        write_text(root / "verification" / "review" / "review-report.md", "# review\n")
        write_text(root / "lessons-ledger.tsv", "id\tsummary\n")
        return
    if name == "marker_disabled":
        build_stage_fixture(root, "preflight_blocked")
        add_marker(root, active=False)
        return
    if name == "marker_malformed_with_artifacts":
        write_text(root / "efe-output" / "efe-active.json", "{not-json")
        add_preflight(root, "ready")
        return
    if name == "preflight_degraded_note":
        add_marker(root)
        add_preflight(root, "degraded")
        return
    if name == "manifest_profile_roots":
        base_to_delivery_complete(root)
        # relocate delivery outputs to profile root 'delivery' and declare decision path
        (root / "delivery-outputs.json").unlink()
        add_delivery(root, rel="delivery/delivery-outputs.json")
        add_manifest(root, profile_roots={"delivery": "delivery"}, decision="verification/gate/QUALITY_GATE_DECISION.json")
        add_quality_gate(root, passed=True, rel="verification/gate/QUALITY_GATE_DECISION.json")
        write_text(root / "verification" / "review" / "review-report.md", "# review\n")
        write_text(root / "lessons-ledger.tsv", "id\tsummary\n")
        return
    raise AssertionError("unknown fixture " + name)


STAGE_FIXTURES = {
    "inactive": "inactive",
    "non_efe": "inactive",
    "preflight_pending": "preflight_pending",
    "preflight_blocked": "preflight_blocked",
    "preflight_degraded_note": "solution_input_missing",
    "solution_input_missing": "solution_input_missing",
    "solution_draft_pending": "solution_draft_pending",
    "solution_review_pending": "solution_review_pending",
    "solution_review_failed": "solution_review_failed",
    "awaiting_solution_approval": "awaiting_solution_approval",
    "awaiting_solution_approval_stale": "awaiting_solution_approval",
    "worker_plan_pending": "worker_plan_pending",
    "worker_plan_needs_input": "worker_plan_needs_input",
    "swarm_dispatch_pending": "swarm_dispatch_pending",
    "swarm_blocked": "swarm_blocked",
    "awaiting_swarm_approval": "awaiting_swarm_approval",
    "awaiting_dispatch_confirmation": "awaiting_dispatch_confirmation",
    "parallel_development": "parallel_development",
    "parallel_convergence": "parallel_convergence",
    "verification_setup": "verification_setup",
    "verification_evidence_pending": "verification_evidence_pending",
    "delivery_outputs_pending": "delivery_outputs_pending",
    "delivery_outputs_incomplete": "delivery_outputs_incomplete",
    "upstream_feedback_pending": "upstream_feedback_pending",
    "awaiting_feedback_authorization": "awaiting_feedback_authorization",
    "feedback_blocked": "feedback_blocked",
    "feedback_submission_blocked": "feedback_blocked",
    "feedback_pr_opened_incomplete": "delivery_outputs_incomplete",
    "quality_gate_pending": "quality_gate_pending",
    "quality_gate_failed": "quality_gate_failed",
    "independent_review_pending": "independent_review_pending",
    "rsi_learning_loop_pending": "rsi_learning_loop_pending",
    "awaiting_human_acceptance": "awaiting_human_acceptance",
    "awaiting_human_acceptance_pr_open": "awaiting_human_acceptance",
    "marker_disabled": "inactive",
    "marker_malformed_with_artifacts": "solution_input_missing",
    "manifest_profile_roots": "awaiting_human_acceptance",
}


class TestActivationTool(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_marker_creation_idempotent_and_no_sensitive_data(self):
        target = self.base / "proj"
        target.mkdir()
        write_text(target / "package.json", '{"name":"demo"}')
        proc = run_activate(target, "--no-rules", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "created")
        marker_path = target / "efe-output" / "efe-active.json"
        self.assertTrue(marker_path.is_file())
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
        self.assertEqual(marker["kind"], "efe-activation")
        self.assertIs(marker["active"], True)
        self.assertEqual(marker["schema_version"], 1)
        raw = marker_path.read_text(encoding="utf-8")
        self.assertNotIn(str(target), raw)
        self.assertNotIn("token", raw.lower())
        self.assertNotIn("password", raw.lower())
        self.assertNotIn("secret", raw.lower())
        first_bytes = marker_path.read_bytes()
        first_mtime = marker_path.stat().st_mtime_ns
        proc2 = run_activate(target, "--no-rules", "--json")
        self.assertEqual(proc2.returncode, 0, proc2.stdout + proc2.stderr)
        data2 = json.loads(proc2.stdout)
        self.assertEqual(data2["status"], "unchanged")
        self.assertFalse(data2["activation"]["marker_written"])
        self.assertEqual(marker_path.read_bytes(), first_bytes)
        self.assertEqual(marker_path.stat().st_mtime_ns, first_mtime)

    def test_marker_conflict_and_disabled_not_overwritten(self):
        target = self.base / "conflict"
        target.mkdir()
        marker_path = target / "efe-output" / "efe-active.json"
        write_text(marker_path, '{"user":"keep-me"}\n')
        proc = run_activate(target, "--no-rules", "--json")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertEqual(marker_path.read_text(encoding="utf-8"), '{"user":"keep-me"}\n')
        write_text(marker_path, "{broken")
        proc = run_activate(target, "--no-rules", "--json")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(marker_path.read_text(encoding="utf-8"), "{broken")
        # valid disabled marker: respected, never rewritten, overrides artifacts
        add_marker(target, active=False)
        add_preflight(target, "ready")
        before = marker_path.read_bytes()
        proc = run_activate(target, "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "disabled")
        self.assertEqual(marker_path.read_bytes(), before)
        self.assertFalse((target / ".capy" / "rules" / "efe-guard.md").exists())
        self.assertFalse((target / "AGENTS.md").exists())
        stage = efe_activate.detect_stage(target)
        self.assertFalse(stage["active"])
        self.assertEqual(stage["stage"], "inactive")

    def test_activation_signal_detection(self):
        cases = {
            "empty": (False, None),
            "package": (False, None),
            "efe_output": (True, "artifacts"),
            "manifest": (True, "artifacts"),
            "input": (True, "artifacts"),
            "approval": (True, "artifacts"),
        }
        for name, (expected_active, expected_source) in cases.items():
            root = self.base / name
            root.mkdir()
            if name == "package":
                write_text(root / "package.json", "{}")
            elif name == "efe_output":
                (root / "efe-output").mkdir()
            elif name == "manifest":
                write_text(root / "fence-profiles.json", "{}")
            elif name == "input":
                write_text(root / "efe-input.json", "{}")
            elif name == "approval":
                write_text(root / "solution-approval.json", "{}")
            act = efe_activate.detect_activation(root)
            self.assertEqual(act["active"], expected_active, name)
            if expected_source:
                self.assertEqual(act["source"], expected_source, name)

    def test_root_safety_and_invalid_args(self):
        proc = run_activate(REPO_ROOT, "--no-rules", "--json")
        self.assertEqual(proc.returncode, 2)
        self.assertFalse((REPO_ROOT / "efe-output" / "efe-active.json").exists())
        proc = run_activate(self.base / "missing", "--no-rules")
        self.assertEqual(proc.returncode, 2)
        target = self.base / "proj"
        target.mkdir()
        proc = run_activate(target, "--targets", "unknown", "--json")
        self.assertEqual(proc.returncode, 2)
        self.assertFalse((target / "efe-output" / "efe-active.json").exists())

    def test_status_is_readonly(self):
        target = self.base / "proj"
        target.mkdir()
        proc = run_activate(target, "--status", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["stage"]["stage"], "inactive")
        self.assertEqual(list(target.iterdir()), [])
        add_marker(target)
        before = sorted(p.relative_to(target).as_posix() for p in target.rglob("*"))
        proc = run_activate(target, "--status", "--json")
        self.assertEqual(proc.returncode, 0)
        after = sorted(p.relative_to(target).as_posix() for p in target.rglob("*"))
        self.assertEqual(before, after)
        data = json.loads(proc.stdout)
        self.assertEqual(data["stage"]["stage"], "preflight_pending")
        self.assertNotIn(str(target), json.dumps(data, ensure_ascii=False))

    def test_rules_install_idempotent_and_preserves_user_content(self):
        target = self.base / "proj"
        target.mkdir()
        agents_user = "# My Agents\n\nKeep this line.\n"
        claude_user = "# My Claude\n\nKeep this line too.\n"
        write_text(target / "AGENTS.md", agents_user)
        write_text(target / "CLAUDE.md", claude_user)
        proc = run_activate(target, "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "created")
        paths = [f["path"] for f in data["rules"]["files"]]
        for rel in (".capy/rules/efe-guard.md", ".cursor/rules/efe-guard.mdc", "AGENTS.md", "CLAUDE.md"):
            self.assertIn(rel, paths)
        capy = (target / ".capy" / "rules" / "efe-guard.md").read_text(encoding="utf-8")
        cursor = (target / ".cursor" / "rules" / "efe-guard.mdc").read_text(encoding="utf-8")
        for text in (capy, cursor):
            self.assertIn("alwaysApply: true", text)
            self.assertIn("<!-- efe-guard:start -->", text)
            self.assertIn("<!-- efe-guard:end -->", text)
            self.assertIn("human_approved=true", text)
            self.assertIn("BLOCKED_TOOL", text)
            self.assertNotIn(str(target), text)
        self.assertIn("globs:", cursor)
        agents = (target / "AGENTS.md").read_text(encoding="utf-8")
        claude = (target / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn(agents_user.strip(), agents)
        self.assertIn(claude_user.strip(), claude)
        self.assertEqual(agents.count("<!-- efe-guard:start -->"), 1)
        self.assertEqual(claude.count("<!-- efe-guard:start -->"), 1)
        snapshot = {p.relative_to(target).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
                    for p in target.rglob("*") if p.is_file()}
        proc2 = run_activate(target, "--json")
        self.assertEqual(proc2.returncode, 0)
        data2 = json.loads(proc2.stdout)
        self.assertEqual(data2["status"], "unchanged")
        for item in data2["rules"]["files"]:
            self.assertEqual(item["status"], "unchanged")
        for rel, (content, mtime) in snapshot.items():
            p = target / rel
            self.assertEqual(p.read_bytes(), content, rel)
            self.assertEqual(p.stat().st_mtime_ns, mtime, rel)

    def test_rules_target_selection_and_claude_import(self):
        # only AGENTS.md exists: all keeps single source via CLAUDE.md @AGENTS.md import
        target = self.base / "agents_only"
        target.mkdir()
        write_text(target / "AGENTS.md", "# Agents\n")
        proc = run_activate(target, "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("<!-- efe-guard:start -->", (target / "AGENTS.md").read_text(encoding="utf-8"))
        claude = (target / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("<!-- efe-guard:import:AGENTS.md -->", claude)
        self.assertIn("@AGENTS.md", claude)
        self.assertNotIn("<!-- efe-guard:start -->", claude)
        # only CLAUDE.md exists: all must not create AGENTS.md (avoid shadowing Capy fallback)
        target2 = self.base / "claude_only"
        target2.mkdir()
        write_text(target2 / "CLAUDE.md", "# Claude\n")
        proc = run_activate(target2, "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertFalse((target2 / "AGENTS.md").exists())
        self.assertIn("<!-- efe-guard:start -->", (target2 / "CLAUDE.md").read_text(encoding="utf-8"))
        # explicit targets
        target3 = self.base / "explicit"
        target3.mkdir()
        proc = run_activate(target3, "--install-rules", "--targets", "cursor", "--json")
        self.assertEqual(proc.returncode, 0)
        self.assertTrue((target3 / ".cursor" / "rules" / "efe-guard.mdc").is_file())
        self.assertFalse((target3 / ".capy" / "rules" / "efe-guard.md").exists())
        self.assertFalse((target3 / "AGENTS.md").exists())
        self.assertFalse((target3 / "CLAUDE.md").exists())
        proc = run_activate(target3, "--install-rules", "--targets", "agents", "--json")
        self.assertEqual(proc.returncode, 0)
        self.assertTrue((target3 / "AGENTS.md").is_file())
        self.assertFalse((target3 / "CLAUDE.md").exists())
        proc = run_activate(target3, "--install-rules", "--targets", "claude", "--json")
        self.assertEqual(proc.returncode, 0)
        self.assertTrue((target3 / "CLAUDE.md").is_file())

    def test_rules_conflicts_do_not_overwrite(self):
        target = self.base / "conflict_rules"
        target.mkdir()
        write_text(target / ".capy" / "rules" / "efe-guard.md", "# user owned rule\n")
        proc = run_activate(target, "--install-rules", "--targets", "capy,cursor", "--json")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertEqual((target / ".capy" / "rules" / "efe-guard.md").read_text(encoding="utf-8"), "# user owned rule\n")
        self.assertFalse((target / ".cursor" / "rules" / "efe-guard.mdc").exists())
        # partial marker conflict
        target2 = self.base / "partial"
        target2.mkdir()
        write_text(target2 / "AGENTS.md", "user\n<!-- efe-guard:start -->\npartial\n")
        proc = run_activate(target2, "--install-rules", "--targets", "agents", "--json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("partial", (target2 / "AGENTS.md").read_text(encoding="utf-8"))

    def test_rules_update_marked_block_in_place(self):
        target = self.base / "update"
        target.mkdir()
        write_text(target / "AGENTS.md", "# Top\n\n<!-- efe-guard:start -->\nold body\n<!-- efe-guard:end -->\n\n# Bottom\n")
        proc = run_activate(target, "--install-rules", "--targets", "agents", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        text = (target / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("# Top", text)
        self.assertIn("# Bottom", text)
        self.assertNotIn("old body", text)
        self.assertIn("EFE 工程围栏（已激活项目）", text)
        self.assertEqual(text.count("<!-- efe-guard:start -->"), 1)

    def test_template_matches_guard_body(self):
        template = (REPO_ROOT / "templates" / "efe-guard.md").read_text(encoding="utf-8")
        start = template.index("<!-- efe-guard:start -->") + len("<!-- efe-guard:start -->\n")
        end = template.index("<!-- efe-guard:end -->")
        self.assertEqual(template[start:end], efe_activate.GUARD_BODY)

    def test_symlink_rejected_when_supported(self):
        target = self.base / "symlink_proj"
        target.mkdir()
        outside = self.base / "outside.md"
        write_text(outside, "outside\n")
        try:
            os.symlink(str(outside), str(target / "AGENTS.md"))
        except (OSError, NotImplementedError):
            self.skipTest("symlink not supported on this machine")
        proc = run_activate(target, "--install-rules", "--targets", "agents", "--json")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(outside.read_text(encoding="utf-8"), "outside\n")

    def test_efe_run_writes_marker_and_keeps_exit_codes(self):
        target = self.base / "empty"
        target.mkdir()
        proc = subprocess.run(
            [sys.executable, str(RUN_TOOL), "--root", str(target), "--out", "efe-output", "--json"],
            cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIn("activation", data)
        self.assertEqual(data["activation"]["marker_status"], "active")
        self.assertTrue((target / "efe-output" / "efe-active.json").is_file())
        self.assertTrue((target / ".capy" / "rules" / "efe-guard.md").is_file())
        self.assertTrue((target / "AGENTS.md").is_file())
        self.assertEqual(data["outputs"].get("activation_marker"), "efe-output/efe-active.json")
        # --no-rules skips rule files but still writes marker
        target2 = self.base / "no_rules"
        target2.mkdir()
        proc = subprocess.run(
            [sys.executable, str(RUN_TOOL), "--root", str(target2), "--no-rules", "--json"],
            cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 3)
        self.assertTrue((target2 / "efe-output" / "efe-active.json").is_file())
        self.assertFalse((target2 / "AGENTS.md").exists())
        # custom --out still writes canonical marker for hooks
        target3 = self.base / "custom_out"
        target3.mkdir()
        proc = subprocess.run(
            [sys.executable, str(RUN_TOOL), "--root", str(target3), "--out", "custom-out", "--no-rules", "--json"],
            cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 3)
        self.assertTrue((target3 / "efe-output" / "efe-active.json").is_file())
        self.assertTrue((target3 / "custom-out" / "efe-results.json").is_file())
        # invalid out still exits 2 and writes no marker
        target4 = self.base / "bad_out"
        target4.mkdir()
        proc = subprocess.run(
            [sys.executable, str(RUN_TOOL), "--root", str(target4), "--out", "../outside", "--json"],
            cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 2)
        self.assertFalse((target4 / "efe-output").exists())

    def test_efe_run_continues_on_rule_conflict(self):
        target = self.base / "rule_conflict"
        target.mkdir()
        write_text(target / ".capy" / "rules" / "efe-guard.md", "# user file\n")
        proc = subprocess.run(
            [sys.executable, str(RUN_TOOL), "--root", str(target), "--json"],
            cwd=str(REPO_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertEqual((target / ".capy" / "rules" / "efe-guard.md").read_text(encoding="utf-8"), "# user file\n")
        data = json.loads(proc.stdout)
        self.assertEqual(data["activation"]["status"], "rules_conflict")
        self.assertTrue((target / "efe-output" / "efe-active.json").is_file())


class TestLifecycleStages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.fixtures = {}
        for name in STAGE_FIXTURES:
            root = self.base / name
            build_stage_fixture(root, name)
            self.fixtures[name] = root

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_stage_fixtures(self):
        for name, expected in STAGE_FIXTURES.items():
            root = self.fixtures[name]
            stage = efe_activate.detect_stage(root)
            self.assertEqual(stage["stage"], expected, "%s -> %s" % (name, stage["stage"]))
            serialized = json.dumps(stage, ensure_ascii=False)
            self.assertNotIn(str(root), serialized, name)
            if expected == "inactive":
                self.assertFalse(stage["active"], name)
                self.assertEqual(stage["skills"], [], name)
                self.assertEqual(stage["next_action"], "", name)
            else:
                self.assertTrue(stage["active"], name)
                self.assertTrue(stage["stage_label"].startswith("阶段"), name)
                self.assertTrue(stage["next_action"], name)
                self.assertTrue(stage["skills"], name)
                self.assertIn(stage["stage"], efe_activate.STAGE_DEFS, name)

    def test_stage_specific_signals_and_gates(self):
        def stage_of(name):
            return efe_activate.detect_stage(self.fixtures[name])

        s = stage_of("preflight_pending")
        self.assertIn("$efe-env-setup", s["skills"])
        s = stage_of("preflight_blocked")
        self.assertIn("BLOCKED_TOOL", s["next_action"] + " ".join(s["notes"]))
        self.assertIn("$efe-env-setup", s["skills"])
        self.assertIn("$efe-env-setup", s["next_action"])
        self.assertIn("取得确认", s["next_action"])
        self.assertIn("不静默安装", s["next_action"])
        self.assertFalse(s["human_gate"])
        s = stage_of("preflight_degraded_note")
        self.assertEqual(s["preflight_status"], "degraded")
        self.assertTrue(any("degraded" in n for n in s["notes"]))

        s = stage_of("awaiting_solution_approval")
        self.assertTrue(s["human_gate"])
        self.assertIn("human_approved=true", s["next_action"])
        s = stage_of("awaiting_solution_approval_stale")
        self.assertTrue(any("过期" in n for n in s["notes"]))
        s = stage_of("solution_review_failed")
        self.assertFalse(s["human_gate"])
        self.assertIn("solution-review", s["next_action"])

        s = stage_of("swarm_blocked")
        self.assertEqual(s["stage"], "swarm_blocked")
        s = stage_of("awaiting_swarm_approval")
        self.assertTrue(s["human_gate"])
        s = stage_of("awaiting_dispatch_confirmation")
        self.assertTrue(s["human_gate"])
        self.assertIn("人类明确确认", s["next_action"])
        self.assertIn("不自动开线程", s["next_action"])
        s = stage_of("parallel_development")
        self.assertFalse(s["human_gate"])
        self.assertIn("workers/<lane>/report.md", s["next_action"])
        s = stage_of("parallel_convergence")
        self.assertIn("verification/integration/report.md", s["next_action"])

        s = stage_of("verification_setup")
        self.assertEqual(len(s["missing_evidence"]), 2)
        self.assertIn("$efe-verify", s["skills"])
        s = stage_of("verification_evidence_pending")
        missing = " ".join(s["missing_evidence"])
        for needle in ("ui_compare", "flow_verify", "performance", "api_latency"):
            self.assertIn(needle, missing)
        self.assertIn("$efe-testing", s["skills"])
        self.assertIn("$efe-api-performance", s["skills"])
        self.assertIn("3s", s["next_action"])

        s = stage_of("upstream_feedback_pending")
        self.assertIn("$efe-feedback", s["skills"])
        s = stage_of("awaiting_feedback_authorization")
        self.assertTrue(s["human_gate"])
        self.assertIn("授权", s["next_action"])
        s = stage_of("feedback_blocked")
        self.assertIn("$efe-feedback", s["skills"])
        s = stage_of("feedback_pr_opened_incomplete")
        self.assertEqual(s["stage"], "delivery_outputs_incomplete")
        self.assertTrue(any("PR open" in n for n in s["notes"]))

        s = stage_of("quality_gate_pending")
        self.assertIn("$efe-delivery", s["skills"])
        self.assertIn("$efe-review", s["skills"])
        self.assertIn("--require-acceptance", s["next_action"])
        s = stage_of("quality_gate_failed")
        self.assertFalse(s["human_gate"])
        self.assertIn("不伪造 pass", s["next_action"])
        self.assertIn("$efe-review", s["skills"])
        s = stage_of("independent_review_pending")
        self.assertIn("$efe-review", s["skills"])
        self.assertNotIn("$efe-rsi", s["skills"])
        self.assertIn("8 条清单", s["next_action"])
        s = stage_of("rsi_learning_loop_pending")
        self.assertIn("$efe-rsi", s["skills"])
        self.assertNotIn("$efe-review", s["skills"])
        self.assertIn("lessons-ledger.tsv", s["next_action"])
        self.assertIn("不自动升权", s["next_action"])
        s = stage_of("awaiting_human_acceptance")
        self.assertTrue(s["human_gate"])
        self.assertIn("合并", s["next_action"])
        self.assertIn("不自动合并", s["next_action"])
        self.assertIn("$efe-review", s["skills"])
        self.assertIn("$efe-rsi", s["skills"])
        s = stage_of("delivery_outputs_pending")
        self.assertIn("$efe-review", s["skills"])
        self.assertIn("$efe-rsi", s["skills"])
        s = stage_of("verification_evidence_pending")
        self.assertIn("$efe-review", s["skills"])
        s = stage_of("awaiting_human_acceptance_pr_open")
        self.assertTrue(any("open ≠ merged" in n for n in s["notes"]))

        s = stage_of("marker_disabled")
        self.assertFalse(s["active"])
        s = stage_of("marker_malformed_with_artifacts")
        self.assertTrue(s["active"])
        self.assertEqual(s["activation"]["source"], "artifacts")
        s = stage_of("manifest_profile_roots")
        self.assertEqual(s["stage"], "awaiting_human_acceptance")

    def test_stage_progression_without_missing_triggers(self):
        root = self.base / "progression"
        root.mkdir()
        expected = []

        def check(stage_id):
            actual = efe_activate.detect_stage(root)["stage"]
            self.assertEqual(actual, stage_id, "expected %s got %s" % (stage_id, actual))
            expected.append(stage_id)

        add_marker(root)
        check("preflight_pending")
        add_preflight(root, "ready")
        check("solution_input_missing")
        write_text(root / "requirements.md", "# req\n")
        check("solution_draft_pending")
        write_text(root / "technical-solution.md", "# solution\n")
        check("solution_review_pending")
        add_solution_review(root, "pending_human", False, False)
        check("awaiting_solution_approval")
        add_solution_review(root, "pass", True, True)
        check("worker_plan_pending")
        add_worker_plan(root, "ready", True)
        check("swarm_dispatch_pending")
        add_swarm(root, "ready")
        check("awaiting_dispatch_confirmation")
        write_text(root / "workers" / "dev-a" / "report.md", "# report\n")
        check("parallel_development")
        write_text(root / "workers" / "dev-b" / "report.md", "# report\n")
        check("parallel_convergence")
        write_text(root / "verification" / "integration" / "report.md", "# integration\n")
        check("verification_setup")
        add_verify_setup(root)
        add_manifest(root)
        check("verification_evidence_pending")
        add_evidence(root, ALL_PROFILES)
        check("delivery_outputs_pending")
        statuses = {oid: "pass" for oid in O_IDS}
        statuses["O10"] = "blocked"
        add_delivery(root, statuses=statuses, no_upstream=False)
        check("upstream_feedback_pending")
        add_feedback(root, "sanitized_pending_human")
        check("awaiting_feedback_authorization")
        add_feedback(root, "pr_opened")
        check("delivery_outputs_incomplete")
        statuses["O10"] = "pass"
        add_delivery(root, statuses=statuses, o10_merge="open", no_upstream=False)
        check("quality_gate_pending")
        add_quality_gate(root, passed=True)
        check("independent_review_pending")
        write_text(root / "verification" / "review" / "review-report.md", "# review\n")
        check("rsi_learning_loop_pending")
        write_text(root / "lessons-ledger.tsv", "id\tsummary\n")
        check("awaiting_human_acceptance")
        self.assertEqual(len(expected), len(set(expected)))
        self.assertGreaterEqual(len(expected), 20)

    def test_stage_ids_covered_in_docs_matrix(self):
        doc = (REPO_ROOT / "docs" / "11-auto-trigger-matrix.md").read_text(encoding="utf-8")
        for stage_id in efe_activate.STAGE_IDS:
            if stage_id == "inactive":
                continue
            self.assertIn(stage_id, doc, stage_id)
        for needle in (
            "preflight", "技术方案", "worker-plan", "swarm", "并行", "验证 skill", "feature map",
            "UI 对比", "视觉复审", "流程验证", "API-3S", "性能", "O01–O10", "质量门", "独立审核",
            "RSI", "上游回馈", "人类验收", "合并", "发布", "生产写入", "凭据", "human_approved=true",
            "不自动合并", "BLOCKED_TOOL", "lessons-ledger.tsv", "review-report.md",
        ):
            self.assertIn(needle, doc, needle)


def node_available() -> bool:
    return shutil.which("node") is not None


class TestHookCoreAndEntry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmp.name)
        cls.kit = cls.base / "js-kit"
        cls.kit.mkdir()
        write_text(cls.kit / "package.json", '{"type":"module"}\n')
        shutil.copy(REPO_ROOT / "hooks" / "efe-auto-trigger-core.js", cls.kit / "efe-auto-trigger-core.js")
        entry = (REPO_ROOT / "hooks" / "efe-auto-trigger.js").read_text(encoding="utf-8")
        entry = entry.replace('from "@capy/plugin-sdk"', 'from "./sdk-stub.js"')
        write_text(cls.kit / "entry.js", entry)
        write_text(cls.kit / "sdk-stub.js", "export function definePlugin(plugin) { return plugin; }\nexport default { definePlugin };\n")
        runner = r'''
import fs from "node:fs";
import * as core from "./efe-auto-trigger-core.js";
import plugin from "./entry.js";
const input = JSON.parse(fs.readFileSync(0, "utf8"));
const fixtures = {};
for (const [name, dir] of Object.entries(input.fixtures || {})) {
  const prompts = {};
  for (const [pname, text] of Object.entries(input.prompts || {})) {
    prompts[pname] = {
      route: core.routePrompt(text),
      promptContext: core.buildPromptContext(dir, text),
    };
  }
  fixtures[name] = {
    activation: core.detectActivation(dir),
    stage: core.detectStage(dir),
    session: core.buildSessionContext(dir),
    compact: core.buildCompactContext(dir),
    prompts,
    entry: {
      session: plugin.hooks.sessionStart[0].run({ source: "start" }, { repoDir: dir }),
      prompt: plugin.hooks.userPrompt[0].run({ text: "继续做前端" }, { repoDir: dir }),
      compact: plugin.hooks.beforeCompact[0].run({ trigger: "soft" }, { repoDir: dir }),
    },
  };
}
const routes = {};
for (const [name, text] of Object.entries(input.routes || {})) routes[name] = core.routePrompt(text);
const invalid = {
  session: plugin.hooks.sessionStart[0].run({ source: "start" }, { repoDir: input.badDir }),
  prompt: plugin.hooks.userPrompt[0].run({ text: "修 bug" }, { repoDir: input.badDir }),
  compact: plugin.hooks.beforeCompact[0].run({ trigger: "soft" }, { repoDir: input.badDir }),
  noCtx: plugin.hooks.sessionStart[0].run({ source: "start" }, {}),
  fileAsDir: core.detectStage(input.fileDir),
  activationBad: core.detectActivation(null),
  sessionBad: core.buildSessionContext(null),
};
console.log(JSON.stringify({
  stageDefs: core.STAGE_DEFS,
  stageIds: core.STAGE_IDS,
  routes,
  fixtures,
  invalid,
}));
'''
        write_text(cls.kit / "runner.mjs", runner)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_node(self, payload):
        proc = subprocess.run(
            ["node", str(self.kit / "runner.mjs")],
            input=json.dumps(payload, ensure_ascii=False),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", cwd=str(self.kit),
        )
        if proc.returncode != 0:
            self.fail("node runner failed: %s\n%s" % (proc.returncode, proc.stderr[-2000:]))
        return json.loads(proc.stdout)

    def test_static_hook_contract(self):
        plugin = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
        hooks_rel = plugin["extensions"]["ai.capy"].get("hooks")
        self.assertEqual(hooks_rel, "./hooks/efe-auto-trigger.js")
        entry_path = REPO_ROOT / hooks_rel[2:]
        self.assertTrue(entry_path.is_file())
        core_path = REPO_ROOT / "hooks" / "efe-auto-trigger-core.js"
        self.assertTrue(core_path.is_file())
        entry = entry_path.read_text(encoding="utf-8")
        core = core_path.read_text(encoding="utf-8")
        entry_imports = re.findall(r'from\s+["\']([^"\']+)["\']', entry)
        self.assertEqual(sorted(entry_imports), ["./efe-auto-trigger-core.js", "@capy/plugin-sdk"])
        core_imports = re.findall(r'from\s+["\']([^"\']+)["\']', core)
        self.assertEqual(sorted(core_imports), ["node:fs", "node:path"])
        for text, name in ((entry, "entry"), (core, "core")):
            for forbidden in ("child_process", "fetch(", "XMLHttpRequest", "process.env", "eval(", "http://", "https://"):
                self.assertNotIn(forbidden, text, "%s contains %s" % (name, forbidden))
        self.assertNotIn("...", entry)
        self.assertNotIn('onFailure: "block"', entry)
        self.assertNotIn("onFailure: 'block'", entry)
        self.assertNotIn("return { block", entry)
        self.assertNotIn("block:", entry)
        for event in ("sessionStart", "userPrompt", "beforeCompact"):
            self.assertIn(event + ": [", entry)
        timeouts = [int(x) for x in re.findall(r"timeoutSeconds:\s*(\d+)", entry)]
        self.assertEqual(timeouts, [10, 10, 10])
        self.assertTrue(all(0 < t <= 60 for t in timeouts))
        for hook_id in ("efe-active-session-context", "efe-active-prompt-router", "efe-active-compact-preserve"):
            self.assertIn(hook_id, entry)

    @unittest.skipUnless(node_available(), "node not available")
    def test_stage_defs_parity_and_all_fixtures(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            fixtures = {}
            for name in STAGE_FIXTURES:
                root = base / name
                build_stage_fixture(root, name)
                fixtures[name] = str(root)
            bad_dir = str(base / "does-not-exist")
            file_dir = str(base / "a-file")
            write_text(Path(file_dir), "x")
            prompts = {
                "continue": "继续做前端",
                "bug": "修一下这个 bug",
                "explicit_efe": "$efe 继续",
                "explicit_skill": "用 $efe-playbooks 继续",
                "chat": "你好",
                "plain": "今天天气怎么样",
                "secret": "修一下这个 bug，密钥 my-secret-token-123",
            }
            data = self.run_node({
                "fixtures": fixtures,
                "prompts": prompts,
                "routes": {},
                "badDir": bad_dir,
                "fileDir": file_dir,
            })
            self.assertEqual(data["stageDefs"], efe_activate.STAGE_DEFS)
            self.assertEqual(data["stageIds"], list(efe_activate.STAGE_IDS))
            for name, expected in STAGE_FIXTURES.items():
                fx = data["fixtures"][name]
                py_stage = efe_activate.detect_stage(Path(fixtures[name]))
                js_stage = fx["stage"]
                self.assertEqual(js_stage["stage"], expected, "%s js stage" % name)
                for key in ("stage", "stage_label", "stage_order", "next_action", "skills", "human_gate",
                            "missing_evidence", "preflight_status", "profiles", "active"):
                    self.assertEqual(js_stage[key], py_stage[key], "%s key %s" % (name, key))
                self.assertEqual(js_stage["activation"]["active"], py_stage["activation"]["active"], name)
                self.assertEqual(js_stage["activation"]["source"], py_stage["activation"]["source"], name)
                self.assertEqual(fx["activation"], js_stage["activation"], name)
                entry_res = fx["entry"]
                self.assertEqual(fx["session"], entry_res.get("session", {}).get("context"), name)
                self.assertEqual(fx["compact"], entry_res.get("compact", {}).get("context"), name)
                if expected == "inactive":
                    self.assertIsNone(fx["session"], name)
                    self.assertIsNone(fx["compact"], name)
                    self.assertIsNone(entry_res.get("session"), name)
                    self.assertIsNone(entry_res.get("prompt"), name)
                    self.assertIsNone(entry_res.get("compact"), name)
                    self.assertIsNone(fx["prompts"]["continue"]["promptContext"], name)
                else:
                    self.assertIsInstance(fx["session"], str, name)
                    self.assertIn(py_stage["stage_label"], fx["session"], name)
                    self.assertIn("$efe", fx["session"], name)
                    self.assertNotIn(fixtures[name], fx["session"], name)
                    self.assertLessEqual(len(fx["session"]), 1200, name)
                    self.assertIsInstance(fx["compact"], str, name)
                    self.assertLessEqual(len(fx["compact"]), 600, name)
                    self.assertIn(py_stage["stage_label"], fx["compact"], name)
                    # explicit $efe and trivial chat skip userPrompt injection
                    self.assertIsNone(fx["prompts"]["explicit_efe"]["promptContext"], name)
                    self.assertIsNone(fx["prompts"]["explicit_skill"]["promptContext"], name)
                    self.assertIsNone(fx["prompts"]["chat"]["promptContext"], name)
                    self.assertIsNone(fx["prompts"]["plain"]["promptContext"], name)
                    # keyword route includes current stage and gate awareness
                    ctx = fx["prompts"]["continue"]["promptContext"]
                    self.assertIsInstance(ctx, str, name)
                    self.assertIn("前端/PC", ctx, name)
                    self.assertIn("$efe-pc-parallel", ctx, name)
                    self.assertIn(py_stage["stage_label"], ctx, name)
                    self.assertLessEqual(len(ctx), 1100, name)
                    self.assertNotIn(fixtures[name], ctx, name)
                    # secret prompt text is not echoed
                    secret_ctx = fx["prompts"]["secret"]["promptContext"]
                    self.assertIsInstance(secret_ctx, str, name)
                    self.assertNotIn("my-secret-token-123", secret_ctx, name)
                    self.assertIn("$efe-playbooks", secret_ctx, name)
                    # entry handler never blocks and returns context object/undefined
                    for key in ("session", "prompt", "compact"):
                        res = entry_res.get(key)
                        if res is not None:
                            self.assertIn("context", res, "%s entry %s" % (name, key))
                            self.assertNotIn("block", res, "%s entry %s" % (name, key))
            # invalid inputs fail open
            self.assertIsNone(data["invalid"].get("session"))
            self.assertIsNone(data["invalid"].get("prompt"))
            self.assertIsNone(data["invalid"].get("compact"))
            self.assertIsNone(data["invalid"].get("noCtx"))
            self.assertEqual(data["invalid"]["fileAsDir"]["stage"], "inactive")
            self.assertFalse(data["invalid"]["activationBad"]["active"])
            self.assertIsNone(data["invalid"]["sessionBad"])

    @unittest.skipUnless(node_available(), "node not available")
    def test_prompt_routing_matrix(self):
        routes = {
            "continue_frontend": "继续做前端",
            "continue_only": "继续",
            "bug": "修一下这个 bug",
            "bug_frontend": "修一下前端的 bug",
            "investigate": "排查一下为什么报错",
            "refactor": "重构这段代码",
            "test": "跑测试",
            "ui_test": "做 UI 对比和流程验证",
            "accept": "验收一下",
            "review": "审查交付物",
            "rsi": "复盘一下学习循环",
            "env_setup": "缺失工具，做环境补齐",
            "pr": "提交 PR",
            "miniapp": "小程序页面怎么改",
            "backend": "后端接口加字段",
            "perf": "接口性能太慢，看下 p95",
            "swarm": "并行派发 worker",
            "verify": "更新验证 skill 和 feature map",
            "how": "这段代码怎么工作",
            "plan": "继续做技术方案",
            "feedback": "做上游回馈 O10",
            "tools": "用浏览器截图",
            "profiles": "跑静态检查",
            "explicit_efe": "$efe 开始",
            "explicit_efe_sub": "用 $efe-verify 检查",
            "explicit_slash": "/efe 继续",
            "explicit_skill": "用 $gh-stack 拆 PR",
            "slash_skill": "/plan 一下",
            "path_api": "修一下 /api/users 这个接口",
            "path_login": "帮我看看 /login 页面为什么白屏",
            "chat_hi": "你好",
            "chat_thanks": "谢谢",
            "chat_ok": "OK",
            "empty": "   ",
            "plain": "今天天气怎么样",
        }
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "proj"
            root.mkdir()
            add_marker(root)
            add_preflight(root, "ready")
            add_solution_review(root, "pass", True, True)
            add_worker_plan(root, "ready", True)
            data = self.run_node({"fixtures": {"p": str(root)}, "prompts": {}, "routes": routes, "badDir": "", "fileDir": ""})
            r = data["routes"]
            self.assertFalse(r["continue_frontend"]["skip"])
            self.assertEqual([s["id"] for s in r["continue_frontend"]["scenarios"]], ["frontend"])
            self.assertTrue(r["continue_frontend"]["continue_hint"])
            self.assertIn("$efe-pc-parallel", r["continue_frontend"]["skills"])
            self.assertEqual([s["id"] for s in r["continue_only"]["scenarios"]], ["session_pickup"])
            self.assertEqual(r["bug"]["scenarios"][0]["id"], "bug-fix")
            self.assertIn("$efe-playbooks", r["bug"]["skills"])
            self.assertEqual({s["id"] for s in r["bug_frontend"]["scenarios"]}, {"bug-fix", "frontend"})
            self.assertEqual(r["investigate"]["scenarios"][0]["id"], "investigation")
            self.assertIn("$efe-how", r["investigate"]["skills"])
            self.assertEqual(r["refactor"]["scenarios"][0]["id"], "refactor")
            self.assertIn("$efe-adversarial", r["refactor"]["skills"])
            self.assertIn("testing", [s["id"] for s in r["test"]["scenarios"]])
            self.assertIn("$efe-testing", r["test"]["skills"])
            self.assertEqual([s["id"] for s in r["ui_test"]["scenarios"]], ["testing"])
            self.assertIn("$efe-verify", r["ui_test"]["skills"])
            self.assertEqual(r["accept"]["scenarios"][0]["id"], "delivery")
            self.assertIn("$efe-delivery", r["accept"]["skills"])
            self.assertIn("$efe-review", r["accept"]["skills"])
            self.assertEqual(r["review"]["scenarios"][0]["id"], "review")
            self.assertIn("$efe-review", r["review"]["skills"])
            self.assertNotIn("$efe-rsi", r["review"]["skills"])
            self.assertEqual(r["rsi"]["scenarios"][0]["id"], "rsi")
            self.assertIn("$efe-rsi", r["rsi"]["skills"])
            self.assertIn("$efe-feedback", r["rsi"]["skills"])
            self.assertNotIn("$efe-review", r["rsi"]["skills"])
            self.assertEqual(r["env_setup"]["scenarios"][0]["id"], "env-setup")
            self.assertIn("$efe-env-setup", r["env_setup"]["skills"])
            self.assertEqual(r["pr"]["scenarios"][0]["id"], "pr")
            self.assertIn("$efe-playbooks", r["pr"]["skills"])
            self.assertEqual([s["id"] for s in r["miniapp"]["scenarios"]], ["miniapp"])
            self.assertIn("$efe-miniapp-parallel", r["miniapp"]["skills"])
            self.assertEqual(r["backend"]["scenarios"][0]["id"], "backend")
            self.assertIn("$efe-api-performance", r["backend"]["skills"])
            self.assertEqual(r["perf"]["scenarios"][0]["id"], "performance")
            self.assertIn("$efe-api-performance", r["perf"]["skills"])
            self.assertEqual(r["swarm"]["scenarios"][0]["id"], "swarm")
            self.assertIn("$efe-swarm", r["swarm"]["skills"])
            self.assertEqual(r["verify"]["scenarios"][0]["id"], "verify")
            self.assertIn("$efe-verify", r["verify"]["skills"])
            self.assertEqual(r["how"]["scenarios"][0]["id"], "how")
            self.assertIn("$efe-how", r["how"]["skills"])
            self.assertIn("$efe-delivery", r["plan"]["skills"])
            self.assertEqual(r["feedback"]["scenarios"][0]["id"], "feedback")
            self.assertIn("$efe-feedback", r["feedback"]["skills"])
            self.assertIn("$efe-tools", r["tools"]["skills"])
            self.assertIn("$efe-profiles", r["profiles"]["skills"])
            for key in ("explicit_efe", "explicit_efe_sub", "explicit_slash"):
                self.assertTrue(r[key]["skip"], key)
                self.assertEqual(r[key]["reason"], "explicit_efe", key)
            for key in ("explicit_skill", "slash_skill"):
                self.assertTrue(r[key]["skip"], key)
                self.assertEqual(r[key]["reason"], "explicit_skill", key)
            for key in ("path_api", "path_login"):
                self.assertFalse(r[key]["skip"], key)
                self.assertNotEqual(r[key]["reason"], "explicit_skill", key)
                self.assertTrue(r[key]["scenarios"], key)
            self.assertIn("backend", [s["id"] for s in r["path_api"]["scenarios"]])
            self.assertIn("frontend", [s["id"] for s in r["path_login"]["scenarios"]])
            for key in ("chat_hi", "chat_thanks", "chat_ok"):
                self.assertTrue(r[key]["skip"], key)
                self.assertEqual(r[key]["reason"], "trivial_chat", key)
            self.assertTrue(r["empty"]["skip"])
            self.assertFalse(r["plain"]["skip"])
            self.assertEqual(r["plain"]["scenarios"], [])
            for item in r.values():
                self.assertLessEqual(len(item["skills"]), 4)
                self.assertLessEqual(len(item["scenarios"]), 2)


class TestSkillDescriptionsAndDocs(unittest.TestCase):
    def test_skill_descriptions_length_triggers_and_frontmatter(self):
        skills = sorted(p for p in (REPO_ROOT / "skills").iterdir()
                        if p.is_dir() and re.fullmatch(r"efe(-[a-z0-9-]+)?", p.name))
        self.assertEqual(len(skills), 17)
        for d in skills:
            text = (d / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"), d.name)
            end = text.find("\n---\n", 4)
            self.assertGreater(end, 0, d.name)
            front = text[4:end]
            m_name = re.search(r"^name:\s*(.+)$", front, re.M)
            m_desc = re.search(r"^description:\s*(.+)$", front, re.M)
            self.assertIsNotNone(m_name, d.name)
            self.assertIsNotNone(m_desc, d.name)
            self.assertEqual(m_name.group(1).strip(), d.name)
            raw_desc = m_desc.group(1).strip()
            self.assertTrue(raw_desc.startswith('"') and raw_desc.endswith('"'), d.name)
            desc = json.loads(raw_desc)
            self.assertLessEqual(len(desc), 1024, "%s description %d > 1024" % (d.name, len(desc)))
            self.assertGreaterEqual(len(desc), 40, d.name)
            self.assertIn("已激活", desc, d.name)
            self.assertIn("无需再次", desc, d.name)
            self.assertIn("$efe", desc, d.name)
            body = text[end + 5:]
            if d.name != "efe":
                self.assertIn("已激活项目自动接续", body, d.name)
                self.assertIn("docs/11-auto-trigger-matrix.md", body, d.name)
        efe_desc = json.loads(re.search(r"^description:\s*(.+)$", (REPO_ROOT / "skills" / "efe" / "SKILL.md").read_text(encoding="utf-8"), re.M).group(1))
        for needle in ("继续做前端", "修一下这个 bug", "跑测试", "验收", "审查", "提交 PR", "重构", "无需再次输入 $efe", "自动接续"):
            self.assertIn(needle, efe_desc, needle)
        for skill in ("efe-playbooks", "efe-verify", "efe-testing", "efe-delivery", "efe-review", "efe-rsi", "efe-env-setup", "efe-swarm"):
            desc = json.loads(re.search(r"^description:\s*(.+)$", (REPO_ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8"), re.M).group(1))
            for needle in ("已激活 EFE", "无需再次 $efe"):
                self.assertIn(needle, desc, "%s missing %s" % (skill, needle))
        for skill, triggers in {
            "efe-review": ("审核", "复审", "视觉", "验收"),
            "efe-rsi": ("RSI", "复盘", "学习循环", "纠正固化", "信任曲线"),
            "efe-env-setup": ("环境补齐", "缺失工具", "安装", "确认", "preflight"),
        }.items():
            desc = json.loads(re.search(r"^description:\s*(.+)$", (REPO_ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8"), re.M).group(1))
            self.assertLessEqual(len(desc), 1024, skill)
            for trigger in triggers:
                self.assertIn(trigger, desc, "%s missing trigger %s" % (skill, trigger))

    def test_efe_skill_body_and_plugin_metadata(self):
        efe = (REPO_ROOT / "skills" / "efe" / "SKILL.md").read_text(encoding="utf-8")
        for needle in (
            "efe-output/efe-active.json", "efe_activate.py", "--install-rules", "--status",
            "sessionStart", "userPrompt", "beforeCompact", "docs/11-auto-trigger-matrix.md",
            "human_approved=true", "不自动合并", "BLOCKED_TOOL", "Cursor", "Claude Code", "Codex",
            "AGENTS.md", "CLAUDE.md", "人工审批", "lessons-ledger.tsv",
            "$efe-review", "$efe-rsi", "$efe-env-setup", "不静默安装", "v1.7.0",
        ):
            self.assertIn(needle, efe, needle)
        plugin = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
        parts = [int(x) for x in plugin["version"].split(".")]
        self.assertGreaterEqual(tuple(parts), (1, 7, 0))
        self.assertEqual(plugin["extensions"]["ai.capy"]["hooks"], "./hooks/efe-auto-trigger.js")
        self.assertEqual(plugin["extensions"]["ai.capy"]["displayName"], "EFE · Engineering Fence")
        desc = plugin["description"]
        for needle in (
            "v1.6.0", "v1.7.0", "efe-active.json", "hooks/efe-auto-trigger.js", "sessionStart", "userPrompt",
            "beforeCompact", "tools/efe_activate.py", "--install-rules", ".capy/rules/efe-guard.md",
            ".cursor/rules/efe-guard.mdc", "AGENTS.md", "CLAUDE.md", "never auto-merges",
            "human_approved=true", "no secrets", "$efe-review", "$efe-rsi", "$efe-env-setup",
            "never silently installs or changes global environments", "no auto privilege escalation",
            "17 efe* skills",
        ):
            self.assertIn(needle, desc, needle)
        for kw in ("auto-trigger", "auto-continuation", "lifecycle-hooks", "session-start", "user-prompt",
                   "activation-marker", "portable-rules", "cursor-rules", "agents-md", "claude-md", "lifecycle-matrix",
                   "review-gate", "rsi", "env-setup", "environment-setup", "tool-install", "human-confirmation", "trust-curve"):
            self.assertIn(kw, plugin["keywords"], kw)

    def test_docs_consistency_and_harness_coverage(self):
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        d05 = (REPO_ROOT / "docs" / "05-agent-invocation.md").read_text(encoding="utf-8")
        d07 = (REPO_ROOT / "docs" / "07-how-to-use.md").read_text(encoding="utf-8")
        d08 = (REPO_ROOT / "docs" / "08-profile-entry.md").read_text(encoding="utf-8")
        d11 = (REPO_ROOT / "docs" / "11-auto-trigger-matrix.md").read_text(encoding="utf-8")
        for path, text in (("README", readme), ("docs/05", d05), ("docs/07", d07), ("docs/08", d08), ("docs/11", d11)):
            for needle in ("efe-active.json", "efe_activate.py", "--install-rules", "--status"):
                self.assertIn(needle, text, "%s missing %s" % (path, needle))
        for path, text in (("README", readme), ("docs/05", d05), ("docs/07", d07), ("docs/11", d11)):
            for needle in (
                ".capy/rules/efe-guard.md", ".cursor/rules/efe-guard.mdc", "AGENTS.md", "CLAUDE.md",
                "sessionStart", "userPrompt", "beforeCompact", "Cursor", "Claude Code", "Codex",
                "human_approved", "人工", "不自动合并", "不自动发布", "11-auto-trigger-matrix.md",
                "$efe-review", "$efe-rsi", "$efe-env-setup",
            ):
                self.assertIn(needle, text, "%s missing %s" % (path, needle))
        for needle in (
            "preflight", "技术方案", "worker-plan", "swarm", "并行", "验证 skill", "feature map",
            "UI 对比", "视觉复审", "流程验证", "API-3S", "性能", "O01–O10", "质量门", "独立审核",
            "RSI", "上游回馈", "人类验收", "不自动合并", "不自动发布", "不自动写生产", "伪造 PASS",
            "配对设备", "重新批准", "fail-open", "不 block", "AGENTS.md", "CLAUDE.md",
            "Cursor", "Claude Code", "Codex", "不夸大",
            "$efe-review", "$efe-rsi", "$efe-env-setup", "17 个", "v1.7.0", "不静默安装",
        ):
            self.assertIn(needle, d11, needle)
        self.assertIn("docs/11-auto-trigger-matrix.md", readme)
        self.assertIn("11-auto-trigger-matrix.md", d05)
        self.assertIn("11-auto-trigger-matrix.md", d07)
        self.assertIn("11-auto-trigger-matrix.md", d08)
        self.assertIn("不改变 profile 语义", d08)
        self.assertIn("Q28", d07)
        for path, text in (("docs/07", d07), ("docs/08", d08)):
            for needle in ("$efe-env-setup", "先向用户说明", "确认", "复检", "不静默安装"):
                self.assertIn(needle, text, "%s missing %s" % (path, needle))
        d09 = (REPO_ROOT / "docs" / "09-delivery-outputs.md").read_text(encoding="utf-8")
        for needle in ("$efe-review", "$efe-rsi", "$efe-env-setup", "不静默安装"):
            self.assertIn(needle, d09, needle)
        template = (REPO_ROOT / "templates" / "efe-guard.md").read_text(encoding="utf-8")
        self.assertIn("<!-- efe-guard:start -->", template)
        self.assertIn("<!-- efe-guard:end -->", template)
        self.assertIn("human_approved=true", template)
        self.assertIn("不自动合并", template)
        self.assertIn("$efe-env-setup", template)
        self.assertIn("$efe-review", template)
        self.assertIn("$efe-rsi", template)
        self.assertIn("不静默安装", template)
        self.assertNotIn("http://", template)
        self.assertNotIn("https://", template)

    def test_no_external_deps_or_network_in_new_code(self):
        activate = (REPO_ROOT / "tools" / "efe_activate.py").read_text(encoding="utf-8")
        for forbidden in ("import requests", "import urllib", "import http", "import socket",
                          "import subprocess", "os.system(", "urlopen(", "eval(", "exec("):
            self.assertNotIn(forbidden, activate, forbidden)
        core = (REPO_ROOT / "hooks" / "efe-auto-trigger-core.js").read_text(encoding="utf-8")
        entry = (REPO_ROOT / "hooks" / "efe-auto-trigger.js").read_text(encoding="utf-8")
        for text, name in ((core, "core"), (entry, "entry")):
            for forbidden in ("http://", "https://", "fetch(", "WebSocket", "child_process", "process.env"):
                self.assertNotIn(forbidden, text, "%s %s" % (name, forbidden))


if __name__ == "__main__":
    unittest.main()
