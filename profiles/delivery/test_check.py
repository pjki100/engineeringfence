#!/usr/bin/env python3
"""Self-contained tests for the O01-O10 delivery outputs gate."""

from __future__ import annotations

import contextlib
import copy
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import check

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE / "examples"
REPO_ROOT = HERE.parents[1]


def run_gate(root: Path, *extra: str) -> tuple[int, dict]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = check.main(["--root", str(root), "--json", *extra])
    return code, json.loads(buffer.getvalue())


def rules(payload: dict) -> set[str]:
    return {item["rule"] for item in payload.get("findings", [])}


def copy_example(name: str, tmp: Path) -> Path:
    target = tmp / name
    shutil.copytree(EXAMPLES / name, target)
    return target


def load_doc(root: Path) -> dict:
    return json.loads((root / "delivery-outputs.json").read_text(encoding="utf-8"))


def save_doc(root: Path, doc: dict) -> None:
    (root / "delivery-outputs.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def write_text(root: Path, rel: str, text: str = "synthetic evidence\n") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class ExampleTests(unittest.TestCase):
    def test_pass_acceptance_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "pass-acceptance")
        self.assertEqual(code, 0)
        self.assertEqual(payload["profile"], "delivery")
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["checked"], 10)
        self.assertEqual(payload["findings"], [])
        self.assertEqual(payload["actual_conclusion"], "pass")
        self.assertEqual(payload["expected_conclusion"], "pass")
        self.assertEqual(payload["summary"]["outputs_pass"], 10)
        self.assertEqual(payload["summary"]["pr_status"], "open")

    def test_fail_pending_pr_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-pending-pr")
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")
        self.assertIn("DELIVERY-STATUS-001", rules(payload))
        self.assertEqual(payload["summary"]["o10_status"], "blocked")
        self.assertEqual(payload["summary"]["pr_status"], "not_submitted")
        self.assertEqual(payload["actual_conclusion"], "fail")

    def test_fail_missing_output_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-missing-output")
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")
        self.assertEqual(payload["checked"], 9)
        self.assertTrue(any("10 项" in f["message"] for f in payload["findings"]))

    def test_fail_o10_local_patch_as_pr_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-o10-local-patch-as-pr")
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")
        self.assertTrue(any("PR 未提交" in f["message"] for f in payload["findings"]))

    def test_fail_o07_fabricated_score_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-o07-fabricated-score")
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")
        self.assertTrue(any("不得捏造分数" in f["message"] for f in payload["findings"]))

    def test_fail_o05_http_only_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-o05-http-only")
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")
        self.assertTrue(any("HTTP 200" in f["message"] for f in payload["findings"]))

    def test_fail_self_review_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "fail-self-review")
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")
        self.assertTrue(any("reviewer 不能与 owner 相同" in f["message"] for f in payload["findings"]))

    def test_not_applicable_example(self) -> None:
        code, payload = run_gate(EXAMPLES / "not-applicable")
        self.assertEqual(code, 3)
        self.assertEqual(payload["status"], "not_applicable")
        self.assertEqual(payload["checked"], 0)


class SchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="delivery-gate-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_missing_file_not_applicable(self) -> None:
        root = self.tmp / "empty"
        root.mkdir()
        code, payload = run_gate(root)
        self.assertEqual(code, 3)
        self.assertEqual(payload["status"], "not_applicable")

    def test_invalid_json_error(self) -> None:
        root = copy_example("pass-acceptance", self.tmp)
        (root / "delivery-outputs.json").write_text("{bad", encoding="utf-8")
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")

    def test_top_level_not_object_error(self) -> None:
        root = copy_example("pass-acceptance", self.tmp)
        (root / "delivery-outputs.json").write_text("[]", encoding="utf-8")
        code, payload = run_gate(root)
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")

    def test_root_missing_error(self) -> None:
        code, payload = run_gate(self.tmp / "missing")
        self.assertEqual(code, 2)
        self.assertEqual(payload["status"], "error")

    def test_blank_template_rejected(self) -> None:
        root = self.tmp / "blank-template"
        root.mkdir()
        shutil.copy2(REPO_ROOT / "templates" / "delivery-outputs.json", root / "delivery-outputs.json")
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")
        self.assertTrue(payload["findings"])

    def test_schema_version_and_required_fields(self) -> None:
        cases = {
            "schema_version": lambda d: d.update({"schema_version": 2}),
            "missing_version": lambda d: d.pop("version"),
            "missing_head": lambda d: d.pop("head"),
            "bad_head": lambda d: d.update({"head": "not-a-sha"}),
            "missing_generated_at": lambda d: d.pop("generated_at"),
            "bad_generated_at": lambda d: d.update({"generated_at": "2026-01-01T00:00:00"}),
            "missing_owner": lambda d: d.pop("owner"),
            "missing_reviewer": lambda d: d.pop("reviewer"),
            "missing_reviewed_at": lambda d: d.pop("reviewed_at"),
            "missing_review_status": lambda d: d.pop("review_status"),
            "bad_review_status": lambda d: d.update({"review_status": "done"}),
            "missing_scope": lambda d: d.pop("scope"),
            "bad_report_stage": lambda d: d.update({"report_stage": "final"}),
            "unknown_top_field": lambda d: d.update({"extra": "x"}),
            "notes_not_string": lambda d: d.update({"notes": 1}),
        }
        for name, mutate in cases.items():
            with self.subTest(name=name):
                root = copy_example("pass-acceptance", self.tmp / name)
                doc = load_doc(root)
                mutate(doc)
                save_doc(root, doc)
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertEqual(payload["status"], "fail")

    def test_outputs_count_and_order(self) -> None:
        cases = {
            "nine": lambda d: d.update({"outputs": d["outputs"][:9]}),
            "eleven": lambda d: d["outputs"].append(copy.deepcopy(d["outputs"][9])),
            "swapped": lambda d: d["outputs"].__setitem__(slice(0, 2), [d["outputs"][1], d["outputs"][0]]),
            "duplicate": lambda d: d["outputs"].__setitem__(1, copy.deepcopy(d["outputs"][0])),
            "unknown_id": lambda d: d["outputs"][0].update({"id": "O11"}),
            "not_object": lambda d: d["outputs"].__setitem__(0, "O01"),
        }
        for name, mutate in cases.items():
            with self.subTest(name=name):
                root = copy_example("pass-acceptance", self.tmp / name)
                doc = load_doc(root)
                mutate(doc)
                save_doc(root, doc)
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertEqual(payload["status"], "fail")

    def test_output_common_fields(self) -> None:
        cases = {
            "bad_status": lambda d: d["outputs"][0].update({"status": "done"}),
            "empty_summary": lambda d: d["outputs"][0].update({"summary": ""}),
            "placeholder_title": lambda d: d["outputs"][0].update({"title": "TBD"}),
            "empty_evidence": lambda d: d["outputs"][0].update({"evidence": []}),
            "missing_evidence_path": lambda d: d["outputs"][0].update({"evidence": ["evidence/missing.md"]}),
            "absolute_evidence": lambda d: d["outputs"][0].update({"evidence": ["/etc/passwd"]}),
            "escape_evidence": lambda d: d["outputs"][0].update({"evidence": ["../outside.md"]}),
            "unknown_output_field": lambda d: d["outputs"][0].update({"extra": "x"}),
            "details_not_object": lambda d: d["outputs"][0].update({"details": []}),
            "fail_without_reason": lambda d: d["outputs"][0].update({"status": "fail"}),
            "blocked_without_owner": lambda d: d["outputs"][0].update({"status": "blocked", "reason": "blocked"}),
            "not_run_without_reason": lambda d: d["outputs"][0].update({"status": "not_run"}),
            "simulated_without_reason": lambda d: d["outputs"][0].update({"status": "simulated"}),
        }
        for name, mutate in cases.items():
            with self.subTest(name=name):
                root = copy_example("pass-acceptance", self.tmp / name)
                doc = load_doc(root)
                mutate(doc)
                save_doc(root, doc)
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertEqual(payload["status"], "fail")

    def test_placeholder_evidence_file_rejected(self) -> None:
        root = copy_example("pass-acceptance", self.tmp)
        write_text(root, "evidence/o01.md", "<TODO>\n")
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")

    def test_empty_evidence_directory_rejected(self) -> None:
        root = copy_example("pass-acceptance", self.tmp)
        (root / "evidence" / "empty-dir").mkdir()
        doc = load_doc(root)
        doc["outputs"][0]["evidence"] = ["evidence/empty-dir"]
        save_doc(root, doc)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")

    def test_review_independence_and_status(self) -> None:
        cases = {
            "self_review": lambda d: d.update({"reviewer": "owner-a"}),
            "pending": lambda d: d.update({"review_status": "pending"}),
            "rejected": lambda d: d.update({"review_status": "rejected"}),
            "reviewed_before_generated": lambda d: d.update({"reviewed_at": "2025-12-31T00:00:00+00:00"}),
        }
        for name, mutate in cases.items():
            with self.subTest(name=name):
                root = copy_example("pass-acceptance", self.tmp / name)
                doc = load_doc(root)
                mutate(doc)
                save_doc(root, doc)
                code, payload = run_gate(root)
                self.assertEqual(code, 1)
                self.assertEqual(payload["status"], "fail")

    def test_not_applicable_requires_reason_and_evidence(self) -> None:
        root = copy_example("pass-acceptance", self.tmp)
        doc = load_doc(root)
        doc["outputs"][2]["status"] = "not_applicable"
        doc["outputs"][2].pop("reason", None)
        save_doc(root, doc)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")

    def test_not_applicable_with_reason_and_evidence_allowed(self) -> None:
        root = copy_example("pass-acceptance", self.tmp)
        doc = load_doc(root)
        doc["outputs"][2]["status"] = "not_applicable"
        doc["outputs"][2]["reason"] = "本项目无 UI 界面，依据见证据"
        save_doc(root, doc)
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["summary"]["outputs_not_applicable"], 1)


class OutputTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="delivery-output-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def mutate(self, name: str, fn) -> tuple[int, dict]:
        root = copy_example("pass-acceptance", self.tmp / name)
        doc = load_doc(root)
        fn(doc, root)
        save_doc(root, doc)
        return run_gate(root)

    def test_o01_required_and_not_na(self) -> None:
        code, payload = self.mutate("o01-missing", lambda d, r: d["outputs"][0]["details"]["module"].pop("repro"))
        self.assertEqual(code, 1)
        code, payload = self.mutate("o01-na", lambda d, r: d["outputs"][0].update({"status": "not_applicable", "reason": "no"}))
        self.assertEqual(code, 1)
        self.assertTrue(any("O01" in f["message"] for f in payload["findings"]))

    def test_o02_consistency_and_flags(self) -> None:
        cases = {
            "api_status_fail": lambda d, r: d["outputs"][1]["details"]["api_latency"].update({"status": "fail"}),
            "plan_priority_false": lambda d, r: d["outputs"][1]["details"]["api_latency"].update({"plan_priority": False}),
            "fallback_false": lambda d, r: d["outputs"][1]["details"]["api_latency"].update({"fallback_3s": False}),
            "per_interface_false": lambda d, r: d["outputs"][1]["details"]["api_latency"].update({"per_interface": False}),
            "missing_report": lambda d, r: d["outputs"][1]["details"]["api_latency"].update({"report_path": "evidence/missing.md"}),
            "placeholder_report": lambda d, r: write_text(r, "evidence/o02-report.md", "<TODO>\n"),
        }
        for name, fn in cases.items():
            with self.subTest(name=name):
                code, payload = self.mutate("o02-" + name, fn)
                self.assertEqual(code, 1)
                self.assertEqual(payload["status"], "fail")

    def test_o03_ui_comparison(self) -> None:
        cases = {
            "same_state_false": lambda d, r: d["outputs"][2]["details"]["ui_comparison"].update({"same_state": False}),
            "no_screenshots": lambda d, r: d["outputs"][2]["details"]["ui_comparison"].update({"screenshots": []}),
            "unverified_nonempty": lambda d, r: d["outputs"][2]["details"]["ui_comparison"].update({"unverified": ["未取证页面"]}),
            "blocker_difference": lambda d, r: d["outputs"][2]["details"]["ui_comparison"].update({"differences": [{"item": "布局", "severity": "blocker"}]}),
            "placeholder_baseline": lambda d, r: d["outputs"][2]["details"]["ui_comparison"].update({"baseline": "TBD"}),
            "bad_difference": lambda d, r: d["outputs"][2]["details"]["ui_comparison"].update({"differences": [{"item": "x", "severity": "huge"}]}),
        }
        for name, fn in cases.items():
            with self.subTest(name=name):
                code, payload = self.mutate("o03-" + name, fn)
                self.assertEqual(code, 1)
                self.assertEqual(payload["status"], "fail")

    def test_o04_flows(self) -> None:
        cases = {
            "empty_flows": lambda d, r: d["outputs"][3]["details"].update({"flows": []}),
            "flow_fail_but_o04_pass": lambda d, r: d["outputs"][3]["details"]["flows"][0].update({"result": "fail", "reason": "失败"}),
            "unverified_nonempty": lambda d, r: d["outputs"][3]["details"]["flows"][0].update({"unverified": ["未验证分支"]}),
            "missing_steps": lambda d, r: d["outputs"][3]["details"]["flows"][0].update({"steps": []}),
            "missing_evidence": lambda d, r: d["outputs"][3]["details"]["flows"][0].update({"evidence": ["evidence/missing.md"]}),
            "bad_result": lambda d, r: d["outputs"][3]["details"]["flows"][0].update({"result": "ok"}),
        }
        for name, fn in cases.items():
            with self.subTest(name=name):
                code, payload = self.mutate("o04-" + name, fn)
                self.assertEqual(code, 1)
                self.assertEqual(payload["status"], "fail")

    def test_o05_usability(self) -> None:
        cases = {
            "http_only": lambda d, r: d["outputs"][4]["details"]["usability"].update({"assessment_method": "HTTP 200"}),
            "page_only": lambda d, r: d["outputs"][4]["details"]["usability"].update({"assessment_method": "页面有元素"}),
            "online_only": lambda d, r: d["outputs"][4]["details"]["usability"].update({"assessment_method": "系统在线"}),
            "task_incomplete": lambda d, r: d["outputs"][4]["details"]["usability"]["user_tasks"][0].update({"completed": False}),
            "blockers_nonempty": lambda d, r: d["outputs"][4]["details"]["usability"]["user_tasks"][0].update({"blockers": ["无法提交"]}),
            "empty_tasks": lambda d, r: d["outputs"][4]["details"]["usability"].update({"user_tasks": []}),
            "missing_evidence": lambda d, r: d["outputs"][4]["details"]["usability"]["user_tasks"][0].update({"evidence": ["evidence/missing.md"]}),
        }
        for name, fn in cases.items():
            with self.subTest(name=name):
                code, payload = self.mutate("o05-" + name, fn)
                self.assertEqual(code, 1)
                self.assertEqual(payload["status"], "fail")

    def test_o06_risks(self) -> None:
        code, payload = self.mutate("o06-empty", lambda d, r: d["outputs"][5]["details"].update({"risks": []}))
        self.assertEqual(code, 1)
        code, payload = self.mutate(
            "o06-none",
            lambda d, r: d["outputs"][5]["details"].update({"risks": [], "none_declared": True, "rationale": "已评估，无已知风险"}),
        )
        self.assertEqual(code, 0)
        code, payload = self.mutate("o06-missing-field", lambda d, r: d["outputs"][5]["details"]["risks"][0].pop("mitigation"))
        self.assertEqual(code, 1)
        code, payload = self.mutate("o06-bad-severity", lambda d, r: d["outputs"][5]["details"]["risks"][0].update({"severity": "huge"}))
        self.assertEqual(code, 1)

    def test_o07_trust_curve(self) -> None:
        cases = {
            "insufficient_without_note": lambda d, r: d["outputs"][6]["details"]["trust_curve"]["models"][0].update({"data_sufficient": False}),
            "insufficient_with_score": lambda d, r: d["outputs"][6]["details"]["trust_curve"]["models"][0].update({"data_sufficient": False, "insufficient_data_note": "数据不足", "score": 90}),
            "insufficient_with_growth": lambda d, r: d["outputs"][6]["details"]["trust_curve"]["models"][0].update({"data_sufficient": False, "insufficient_data_note": "数据不足", "growth": 0.2}),
            "auto_privilege": lambda d, r: d["outputs"][6]["details"]["trust_curve"]["models"][0].update({"auto_privilege_change": True}),
            "upgrade_without_human": lambda d, r: d["outputs"][6]["details"]["trust_curve"]["models"][0].update({"upgrade_applied": True}),
            "upgrade_without_confirmed_by": lambda d, r: d["outputs"][6]["details"]["trust_curve"]["models"][0].update({"upgrade_applied": True, "human_confirmed": True}),
            "sample_zero_sufficient": lambda d, r: d["outputs"][6]["details"]["trust_curve"]["models"][0].update({"sample_size": 0}),
            "empty_models": lambda d, r: d["outputs"][6]["details"]["trust_curve"].update({"models": []}),
        }
        for name, fn in cases.items():
            with self.subTest(name=name):
                code, payload = self.mutate("o07-" + name, fn)
                self.assertEqual(code, 1)
                self.assertEqual(payload["status"], "fail")

    def test_o07_insufficient_data_honest_passes_with_warning(self) -> None:
        code, payload = self.mutate(
            "o07-insufficient-honest",
            lambda d, r: d["outputs"][6]["details"]["trust_curve"]["models"][0].update(
                {"data_sufficient": False, "sample_size": 0, "insufficient_data_note": "样本不足，暂不评估增长"}
            ),
        )
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")
        self.assertTrue(any("数据不足" in w for w in payload["warnings"]))

    def test_o07_upgrade_with_human_confirmation_passes(self) -> None:
        code, payload = self.mutate(
            "o07-upgrade-human",
            lambda d, r: d["outputs"][6]["details"]["trust_curve"]["models"][0].update(
                {"upgrade_applied": True, "human_confirmed": True, "confirmed_by": "reviewer-b"}
            ),
        )
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")

    def test_o08_rsi(self) -> None:
        cases = {
            "empty": lambda d, r: d["outputs"][7]["details"].update({"rsi": []}),
            "bad_state": lambda d, r: d["outputs"][7]["details"]["rsi"][0].update({"state": "done"}),
            "verified_without_verifier": lambda d, r: d["outputs"][7]["details"]["rsi"][0].pop("verified_by"),
            "missing_evidence": lambda d, r: d["outputs"][7]["details"]["rsi"][0].update({"evidence": ["evidence/missing.md"]}),
            "missing_retest": lambda d, r: d["outputs"][7]["details"]["rsi"][0].pop("retest"),
        }
        for name, fn in cases.items():
            with self.subTest(name=name):
                code, payload = self.mutate("o08-" + name, fn)
                self.assertEqual(code, 1)
                self.assertEqual(payload["status"], "fail")
        code, payload = self.mutate(
            "o08-none",
            lambda d, r: d["outputs"][7]["details"].update({"rsi": [], "none_declared": True, "rationale": "本轮无新增围栏改进建议"}),
        )
        self.assertEqual(code, 0)

    def test_o09_human_actions(self) -> None:
        cases = {
            "empty": lambda d, r: d["outputs"][8]["details"].update({"human_actions": []}),
            "opinion_without_confirmation": lambda d, r: d["outputs"][8]["details"]["human_actions"][0].update({"human_opinion": "同意"}),
            "confirmed_without_opinion": lambda d, r: d["outputs"][8]["details"]["human_actions"][0].update({"human_confirmed": True}),
            "missing_decision": lambda d, r: d["outputs"][8]["details"]["human_actions"][0].pop("decision_needed"),
        }
        for name, fn in cases.items():
            with self.subTest(name=name):
                code, payload = self.mutate("o09-" + name, fn)
                self.assertEqual(code, 1)
                self.assertEqual(payload["status"], "fail")
        code, payload = self.mutate(
            "o09-confirmed",
            lambda d, r: d["outputs"][8]["details"]["human_actions"][0].update(
                {"human_opinion": "同意", "human_confirmed": True, "confirmed_by": "reviewer-b"}
            ),
        )
        self.assertEqual(code, 0)
        code, payload = self.mutate(
            "o09-none",
            lambda d, r: d["outputs"][8]["details"].update({"human_actions": [], "none_declared": True, "rationale": "无需人类决策事项"}),
        )
        self.assertEqual(code, 0)

    def test_o10_pr_and_upstream_flow(self) -> None:
        cases = {
            "not_submitted_but_pass": lambda d, r: d["outputs"][9]["details"]["patch"].update({"merge_status": "not_submitted", "pr_url": "", "pr_submitted": False, "pr_url_backfill": "pending"}),
            "not_submitted_with_url": lambda d, r: d["outputs"][9]["details"]["patch"].update({"merge_status": "not_submitted", "pr_submitted": False, "pr_url_backfill": "pending"}),
            "open_without_url": lambda d, r: d["outputs"][9]["details"]["patch"].update({"pr_url": ""}),
            "wrong_repo_url": lambda d, r: d["outputs"][9]["details"]["patch"].update({"pr_url": "https://github.com/other/repo/pull/1"}),
            "merged_without_commit": lambda d, r: d["outputs"][9]["details"]["patch"].update({"merge_status": "merged"}),
            "fork_without_repo": lambda d, r: d["outputs"][9]["details"]["patch"].update({"upstream_access": "fork"}),
            "not_authorized_open": lambda d, r: d["outputs"][9]["details"]["patch"].update({"upstream_access": "not_authorized"}),
            "missing_local_patch": lambda d, r: d["outputs"][9]["details"]["patch"].update({"local_patch": "missing.diff"}),
            "not_a_patch": lambda d, r: write_text(r, "patch.diff", "not a patch\n"),
            "missing_minimal_repro": lambda d, r: d["outputs"][9]["details"]["patch"].update({"minimal_repro": "evidence/missing.md"}),
            "missing_regression_case": lambda d, r: d["outputs"][9]["details"]["patch"].update({"regression_case": "evidence/missing.md"}),
            "title_only_minimal_repro": lambda d, r: write_text(r, "evidence/minimal-repro.md", "# 最小反例\n"),
            "title_only_regression_case": lambda d, r: write_text(r, "evidence/regression-case.md", "# 回归用例\n"),
            "sanitization_false": lambda d, r: d["outputs"][9]["details"]["patch"]["sanitization"].update({"checked": False}),
            "local_patch_is_pr": lambda d, r: d["outputs"][9]["details"]["patch"].update({"local_patch_is_not_pr": False}),
            "pr_submitted_false_open": lambda d, r: d["outputs"][9]["details"]["patch"].update({"pr_submitted": False}),
            "pr_submitted_true_not_submitted": lambda d, r: d["outputs"][9]["details"]["patch"].update({"merge_status": "not_submitted", "pr_url": "", "pr_url_backfill": "pending"}),
            "backfill_pending_open": lambda d, r: d["outputs"][9]["details"]["patch"].update({"pr_url_backfill": "pending"}),
            "backfill_done_not_submitted": lambda d, r: d["outputs"][9]["details"]["patch"].update({"merge_status": "not_submitted", "pr_url": "", "pr_submitted": False}),
            "missing_discovery": lambda d, r: d["outputs"][9]["details"]["patch"].pop("discovery"),
            "missing_rule_change": lambda d, r: d["outputs"][9]["details"]["patch"].pop("rule_change"),
            "missing_absorption": lambda d, r: d["outputs"][9]["details"]["patch"].pop("absorption"),
            "bad_upstream_access": lambda d, r: d["outputs"][9]["details"]["patch"].update({"upstream_access": "magic"}),
        }
        for name, fn in cases.items():
            with self.subTest(name=name):
                code, payload = self.mutate("o10-" + name, fn)
                self.assertEqual(code, 1)
                self.assertEqual(payload["status"], "fail")

    def test_o10_merged_and_fork_pass(self) -> None:
        code, payload = self.mutate(
            "o10-merged",
            lambda d, r: d["outputs"][9]["details"]["patch"].update(
                {"merge_status": "merged", "merge_commit": "deadbeef", "review_status": "merged"}
            ),
        )
        self.assertEqual(code, 0)
        code, payload = self.mutate(
            "o10-fork",
            lambda d, r: d["outputs"][9]["details"]["patch"].update(
                {"upstream_access": "fork", "fork_repo": "contributor/example-repo"}
            ),
        )
        self.assertEqual(code, 0)

    def test_o10_not_applicable_no_upstream_change(self) -> None:
        code, payload = self.mutate(
            "o10-na",
            lambda d, r: d["outputs"][9].update(
                {
                    "status": "not_applicable",
                    "reason": "本项目未发现可回馈上游的通用改进",
                    "details": {"patch": {"no_upstream_change": True, "rationale": "已核对，无通用改进"}},
                }
            ),
        )
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["summary"]["o10_no_upstream_change"], True)
        code, payload = self.mutate(
            "o10-na-without-flag",
            lambda d, r: d["outputs"][9].update(
                {"status": "not_applicable", "reason": "不想提交 PR", "details": {"patch": {}}}
            ),
        )
        self.assertEqual(code, 1)

    def test_report_stage_acceptance_requires_submitted_pr(self) -> None:
        root = copy_example("pass-acceptance", self.tmp / "stage-acceptance")
        doc = load_doc(root)
        doc["outputs"][9]["status"] = "blocked"
        doc["outputs"][9]["reason"] = "未授权公开，待提交"
        doc["outputs"][9]["owner"] = "owner-a"
        patch = doc["outputs"][9]["details"]["patch"]
        patch.update({"merge_status": "not_submitted", "pr_url": "", "pr_submitted": False, "pr_url_backfill": "pending", "upstream_access": "not_authorized"})
        save_doc(root, doc)
        code, payload = run_gate(root)
        self.assertEqual(code, 1)
        self.assertEqual(payload["status"], "fail")

    def test_report_stage_stage_with_submitted_pr_is_stage_only(self) -> None:
        root = copy_example("pass-acceptance", self.tmp / "stage-only")
        doc = load_doc(root)
        doc["report_stage"] = "stage"
        save_doc(root, doc)
        code, payload = run_gate(root)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["actual_conclusion"], "stage_only")
        self.assertTrue(any("不是验收通过" in w for w in payload["warnings"]))


class ReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="delivery-report-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_json_contract(self) -> None:
        code, payload = run_gate(EXAMPLES / "pass-acceptance")
        self.assertEqual(code, 0)
        for key in (
            "profile",
            "version",
            "status",
            "checked",
            "findings",
            "errors",
            "warnings",
            "summary",
            "outputs",
            "actual_conclusion",
            "expected_conclusion",
        ):
            self.assertIn(key, payload)
        self.assertEqual(payload["profile"], "delivery")
        self.assertEqual(payload["checked"], 10)
        for item in payload["findings"]:
            self.assertEqual(set(item.keys()), {"rule", "path", "line", "message"})
            self.assertIsInstance(item["line"], int)

    def test_markdown_report(self) -> None:
        out = self.tmp / "report.md"
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(EXAMPLES / "pass-acceptance"), "--markdown", str(out)])
        self.assertEqual(code, 0)
        text = out.read_text(encoding="utf-8")
        self.assertIn("# O01–O10 交付输出清单报告", text)
        self.assertIn("结论：通过", text)
        self.assertIn("review_status=approved", text)
        self.assertIn("O01", text)
        self.assertIn("O10", text)
        self.assertIn("open", text)
        self.assertIn("不是 D16", text)

    def test_markdown_stdout_and_json_conflict(self) -> None:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(EXAMPLES / "pass-acceptance"), "--markdown", "-"])
        self.assertEqual(code, 0)
        self.assertIn("# O01–O10 交付输出清单报告", buffer.getvalue())
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(EXAMPLES / "pass-acceptance"), "--markdown", "-", "--json"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(buffer.getvalue())["status"], "error")

    def test_markdown_error_and_not_applicable(self) -> None:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(EXAMPLES / "not-applicable")])
        self.assertEqual(code, 3)
        self.assertIn("不适用", buffer.getvalue())
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(self.tmp / "missing")])
        self.assertEqual(code, 2)
        self.assertIn("错误", buffer.getvalue())

    def test_markdown_write_failure_is_error(self) -> None:
        bad_out = self.tmp / "dir-as-file"
        bad_out.mkdir()
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = check.main(["--root", str(EXAMPLES / "pass-acceptance"), "--markdown", str(bad_out)])
        self.assertEqual(code, 2)
        self.assertIn("无法写入 Markdown 报告", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
