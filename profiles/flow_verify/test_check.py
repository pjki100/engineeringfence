#!/usr/bin/env python3
"""flow_verify 模块自测：合成流程计划/结果/证据正反例，仅用标准库。"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK = HERE / "check.py"
sys.path.insert(0, str(HERE))
import check as fv  # noqa: E402


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def base_plan():
    return {
        "schema_version": 1,
        "project": "synthetic-demo",
        "flows": [
            {
                "id": "login",
                "title": "登录进入工作台",
                "required": True,
                "preconditions": ["测试服务已启动", "测试账号可用"],
                "steps": [
                    {"id": "open", "action": "打开登录页", "expected": "显示登录表单"},
                    {"id": "submit", "action": "提交凭据", "expected": "跳转工作台", "required": True},
                ],
            }
        ],
    }


def base_results():
    return {
        "schema_version": 1,
        "flows": [
            {
                "id": "login",
                "steps": [
                    {
                        "id": "open",
                        "actual": "登录页正常显示表单",
                        "status": "pass",
                        "evidence": "flow-verification/evidence/open.txt",
                    },
                    {
                        "id": "submit",
                        "actual": "提交后跳转到工作台首页",
                        "status": "pass",
                        "evidence": "flow-verification/evidence/submit.txt",
                    },
                ],
            }
        ],
    }


BASE_FILES = {
    "flow-verification/evidence/open.txt": "2026-12-29 10:00:01 登录页打开成功，标题=登录\n",
    "flow-verification/evidence/submit.txt": "2026-12-29 10:00:05 提交成功，跳转=/dashboard\n",
}


class FlowVerifyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def put(self, rel: str, data) -> Path:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            p.write_bytes(data)
        else:
            p.write_bytes(data.encode("utf-8"))
        return p

    def write_json(self, rel: str, obj) -> None:
        self.put(rel, json.dumps(obj, ensure_ascii=False, indent=2))

    def setup_project(self, plan=None, results=None, files=None):
        if plan is not None:
            self.write_json("flow-verification/plan.json", plan)
        if results is not None:
            self.write_json("flow-verification/results.json", results)
        merged = dict(BASE_FILES)
        if files is not None:
            merged.update(files)
        for rel, data in merged.items():
            if data is None:
                continue
            if not (self.root / rel).exists() or rel not in BASE_FILES:
                self.put(rel, data)
            elif files is not None and rel in files:
                self.put(rel, data)

    def run_cli(self, as_json: bool = True, root: Path | None = None):
        cmd = [sys.executable, str(CHECK), "--root", str(root or self.root)]
        if as_json:
            cmd.append("--json")
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)
        payload = None
        if as_json and proc.stdout.strip():
            payload = json.loads(proc.stdout)
        return proc, payload

    def all_codes(self, payload):
        codes = []
        for f in payload.get("flows", []):
            codes.extend(e["code"] for e in f.get("errors", []))
            for s in f.get("steps", []):
                codes.extend(e["code"] for e in s.get("errors", []))
        codes.extend(e["code"] for e in payload.get("gate_failures", []))
        codes.extend(e["code"] for e in payload.get("global_errors", []))
        return codes

    def step_refs(self, payload, bucket):
        return {(r.get("flow_id"), r.get("step_id")) for r in payload["breakdown"][bucket]}

    # ---------- 正例 ----------
    def test_basic_pass(self):
        self.setup_project(base_plan(), base_results())
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(data["passed"])
        self.assertEqual(data["mode"], "plan+results")
        self.assertEqual(data["summary"]["flows_total"], 1)
        self.assertEqual(data["summary"]["flows_passed"], 1)
        self.assertEqual(data["summary"]["steps_total"], 2)
        self.assertEqual(data["summary"]["steps_passed"], 2)
        self.assertEqual(data["breakdown"]["failed"], [])
        self.assertIn("通过", data["summary_zh"])
        self.assertIn("不执行目标项目代码", data["disclaimer_zh"])
        step = data["flows"][0]["steps"][0]
        self.assertEqual(step["status"], "pass")
        self.assertEqual(step["effective_status"], "pass")
        self.assertEqual(len(step["evidence"]), 1)
        self.assertTrue(step["evidence"][0]["valid"])
        self.assertEqual(step["evidence"][0]["sha256"], sha256_bytes(BASE_FILES["flow-verification/evidence/open.txt"].encode("utf-8")))

    def test_pass_with_declared_hash_size_and_step_hash(self):
        open_bytes = BASE_FILES["flow-verification/evidence/open.txt"].encode("utf-8")
        submit_bytes = BASE_FILES["flow-verification/evidence/submit.txt"].encode("utf-8")
        results = base_results()
        results["declared_result"] = "pass"
        results["flows"][0]["declared_status"] = "pass"
        results["flows"][0]["steps"][0]["evidence"] = {
            "path": "flow-verification/evidence/open.txt",
            "sha256": sha256_bytes(open_bytes),
            "size_bytes": len(open_bytes),
        }
        results["flows"][0]["steps"][1]["evidence_sha256"] = sha256_bytes(submit_bytes)
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertTrue(data["passed"])
        for step in data["flows"][0]["steps"]:
            self.assertTrue(step["evidence"][0]["hash_ok"])
            self.assertEqual(step["evidence"][0]["declared_sha256"] is not None, True)

    def test_preconditions_empty_list_allowed(self):
        plan = base_plan()
        plan["flows"][0]["preconditions"] = []
        self.setup_project(plan, base_results())
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertTrue(data["passed"])

    def test_binary_png_evidence_passes(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00\x01\x02\x03" * 16
        self.setup_project(base_plan(), base_results(), files={"flow-verification/evidence/open.txt": png})
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertTrue(data["passed"])

    def test_multiple_evidence_entries_pass(self):
        results = base_results()
        results["flows"][0]["steps"][0]["evidence"] = [
            "flow-verification/evidence/open.txt",
            {"path": "flow-verification/evidence/open2.txt"},
        ]
        self.setup_project(base_plan(), results, files={"flow-verification/evidence/open2.txt": "截图元数据：1920x1080\n"})
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(len(data["flows"][0]["steps"][0]["evidence"]), 2)

    def test_combined_single_file_passes(self):
        combined = {
            "schema_version": 1,
            "declared_result": "pass",
            "flows": [
                {
                    "id": "login",
                    "title": "登录进入工作台",
                    "required": True,
                    "preconditions": ["测试服务已启动"],
                    "steps": [
                        {
                            "id": "open",
                            "action": "打开登录页",
                            "expected": "显示登录表单",
                            "actual": "登录页正常显示表单",
                            "status": "pass",
                            "evidence": "flow-verification/evidence/open.txt",
                        },
                        {
                            "id": "submit",
                            "action": "提交凭据",
                            "expected": "跳转工作台",
                            "actual": "跳转工作台成功",
                            "status": "pass",
                            "evidence": "flow-verification/evidence/submit.txt",
                        },
                    ],
                }
            ],
        }
        self.write_json("flow-verification/flow-evidence.json", combined)
        for rel, data in BASE_FILES.items():
            self.put(rel, data)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertTrue(data["passed"])
        self.assertEqual(data["mode"], "combined")
        self.assertEqual(data["plan"], "flow-verification/flow-evidence.json")

    def test_combined_missing_action_fails(self):
        combined = {
            "flows": [
                {
                    "id": "login", "title": "登录", "required": True, "preconditions": ["服务可用"],
                    "steps": [
                        {
                            "id": "open", "expected": "显示登录表单", "actual": "正常",
                            "status": "pass", "evidence": "flow-verification/evidence/open.txt",
                        }
                    ],
                }
            ]
        }
        self.write_json("flow-verification/flow-evidence.json", combined)
        for rel, data in BASE_FILES.items():
            self.put(rel, data)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("missing_action", self.all_codes(data))

    def test_both_plan_and_combined_prefers_plan_with_warning(self):
        self.setup_project(base_plan(), base_results())
        self.write_json("flow-verification/flow-evidence.json", {"flows": []})
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(data["mode"], "plan+results")
        self.assertTrue(any("flow-evidence.json" in w for w in data["warnings"]))

    # ---------- 步骤/流程齐全性 ----------
    def test_missing_step_fails(self):
        results = base_results()
        del results["flows"][0]["steps"][1]
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(data["passed"])
        codes = self.all_codes(data)
        self.assertIn("missing_step", codes)
        self.assertIn(("login", "submit"), self.step_refs(data, "missing_steps"))
        self.assertIn(("login", "submit"), self.step_refs(data, "not_run"))
        self.assertEqual(data["flows"][0]["status"], "fail")

    def test_extra_step_fails(self):
        results = base_results()
        results["flows"][0]["steps"].append({
            "id": "extra", "actual": "额外步骤", "status": "pass",
            "evidence": "flow-verification/evidence/open.txt",
        })
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("unexpected_step", self.all_codes(data))
        self.assertIn(("login", "extra"), self.step_refs(data, "unexpected_steps"))

    def test_missing_flow_fails(self):
        results = {"flows": []}
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        codes = self.all_codes(data)
        self.assertIn("missing_flow", codes)
        self.assertIn("missing_step", codes)
        self.assertIn("login", [r["flow_id"] for r in data["breakdown"]["missing_flows"]])

    def test_extra_flow_fails(self):
        results = base_results()
        results["flows"].append({
            "id": "unknown-flow",
            "steps": [{"id": "x", "actual": "x", "status": "pass", "evidence": "flow-verification/evidence/open.txt"}],
        })
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("unexpected_flow", self.all_codes(data))
        self.assertIn("unexpected_flow", [e["code"] for e in data["global_errors"]])

    def test_duplicate_plan_flow_id_fails(self):
        plan = base_plan()
        plan["flows"].append(dict(plan["flows"][0]))
        self.setup_project(plan, base_results())
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("duplicate_flow_id", self.all_codes(data))

    def test_duplicate_plan_step_id_fails(self):
        plan = base_plan()
        plan["flows"][0]["steps"][1]["id"] = "open"
        self.setup_project(plan, base_results())
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("duplicate_step_id", self.all_codes(data))

    def test_duplicate_result_flow_id_fails(self):
        results = base_results()
        results["flows"].append(dict(results["flows"][0]))
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("duplicate_result_flow_id", [e["code"] for e in data["global_errors"]])

    def test_duplicate_result_step_id_fails(self):
        results = base_results()
        results["flows"][0]["steps"].append(dict(results["flows"][0]["steps"][0]))
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("duplicate_step_id", self.all_codes(data))

    # ---------- 状态分列 ----------
    def test_non_pass_statuses_fail_and_are_bucketed(self):
        for status in ("fail", "blocked", "skipped", "not_run"):
            with self.subTest(status=status):
                results = base_results()
                results["flows"][0]["steps"][1]["status"] = status
                self.setup_project(base_plan(), results)
                proc, data = self.run_cli()
                self.assertEqual(proc.returncode, 1)
                self.assertFalse(data["passed"])
                bucket = "failed" if status == "fail" else status
                self.assertIn(("login", "submit"), self.step_refs(data, bucket))
                self.assertIn(f"step_{status}", self.all_codes(data))
                self.assertEqual(data["flows"][0]["status"], "fail")
                summary_key = "steps_failed" if status == "fail" else f"steps_{status}"
                self.assertEqual(data["summary"][summary_key], 1)

    def test_optional_step_failure_still_blocks(self):
        plan = base_plan()
        plan["flows"][0]["steps"][1]["required"] = False
        results = base_results()
        results["flows"][0]["steps"][1]["status"] = "fail"
        self.setup_project(plan, results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(data["passed"])
        self.assertEqual(data["summary"]["steps_required"], 1)

    def test_optional_flow_failure_still_blocks_with_distinct_code(self):
        plan = base_plan()
        plan["flows"][0]["required"] = False
        results = base_results()
        results["flows"][0]["steps"][1]["status"] = "fail"
        self.setup_project(plan, results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("non_required_flow_not_passed", self.all_codes(data))

    def test_simulated_flag_and_status_fail(self):
        variants = [
            ("simulated_true", lambda r: r["flows"][0]["steps"][1].update({"simulated": True})),
            ("mock_true", lambda r: r["flows"][0]["steps"][1].update({"mock": True})),
            ("status_simulated", lambda r: r["flows"][0]["steps"][1].update({"status": "simulated"})),
        ]
        for name, mutate in variants:
            with self.subTest(name=name):
                results = base_results()
                mutate(results)
                self.setup_project(base_plan(), results)
                proc, data = self.run_cli()
                self.assertEqual(proc.returncode, 1)
                self.assertFalse(data["passed"])
                self.assertIn(("login", "submit"), self.step_refs(data, "simulated"))
                self.assertIn("simulated_step", self.all_codes(data))
                self.assertEqual(data["summary"]["steps_simulated"], 1)

    def test_unknown_status_fails(self):
        results = base_results()
        results["flows"][0]["steps"][1]["status"] = "ok"
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("invalid_status", self.all_codes(data))

    def test_missing_and_placeholder_actual_fail(self):
        results = base_results()
        del results["flows"][0]["steps"][0]["actual"]
        results["flows"][0]["steps"][1]["actual"] = "TODO"
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        codes = self.all_codes(data)
        self.assertIn("missing_actual", codes)
        self.assertIn("placeholder_actual", codes)

    # ---------- 证据 ----------
    def test_missing_evidence_file_fails(self):
        results = base_results()
        results["flows"][0]["steps"][0]["evidence"] = "flow-verification/evidence/nope.txt"
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("missing_evidence", self.all_codes(data))
        self.assertIn(("login", "open"), self.step_refs(data, "missing_evidence"))
        self.assertEqual(data["flows"][0]["steps"][0]["effective_status"], "fail")

    def test_empty_evidence_fails(self):
        self.setup_project(base_plan(), base_results(), files={"flow-verification/evidence/open.txt": b""})
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("empty_evidence", self.all_codes(data))

    def test_missing_evidence_field_fails(self):
        results = base_results()
        del results["flows"][0]["steps"][0]["evidence"]
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("missing_evidence_field", self.all_codes(data))

    def test_pass_without_evidence_path_fails(self):
        results = base_results()
        results["flows"][0]["steps"][0]["evidence"] = None
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("missing_evidence", self.all_codes(data))

    def test_placeholder_evidence_variants_fail(self):
        variants = [
            ("todo", "flow-verification/evidence/open.txt", "TODO"),
            ("tbd_line", "flow-verification/evidence/open.txt", "TBD\n"),
            ("placeholder_text", "flow-verification/evidence/open.txt", "placeholder evidence"),
            ("cn_placeholder", "flow-verification/evidence/open.txt", "占位证据，待补充"),
            ("template_name", "flow-verification/evidence/template.txt", "真实流程执行记录：打开登录页成功"),
            ("placeholder_name", "flow-verification/evidence/placeholder.txt", "真实流程执行记录：打开登录页成功"),
            ("angle_placeholder", "flow-verification/evidence/open.txt", "<placeholder>"),
            ("whitespace", "flow-verification/evidence/open.txt", "   \n\t "),
        ]
        for name, path, content in variants:
            with self.subTest(name=name):
                results = base_results()
                results["flows"][0]["steps"][0]["evidence"] = path
                files = {path: content}
                if path != "flow-verification/evidence/open.txt":
                    files["flow-verification/evidence/open.txt"] = BASE_FILES["flow-verification/evidence/open.txt"]
                self.setup_project(base_plan(), results, files=files)
                proc, data = self.run_cli()
                self.assertEqual(proc.returncode, 1, f"{name}: {proc.stdout}")
                codes = self.all_codes(data)
                self.assertTrue(
                    "placeholder_evidence" in codes or "empty_evidence" in codes,
                    f"{name}: {codes}",
                )

    def test_binary_placeholder_marker_fails(self):
        self.setup_project(
            base_plan(), base_results(),
            files={"flow-verification/evidence/open.txt": b"\x89PNG\r\n\x1a\nEVIDENCE_PLACEHOLDER\x00"},
        )
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("placeholder_evidence", self.all_codes(data))

    def test_evidence_path_traversal_and_absolute_fail(self):
        outside = Path(self.tmp.name).parent / "flow-outside-evidence.txt"
        outside.write_text("真实证据内容", encoding="utf-8")
        try:
            for bad in ("../flow-outside-evidence.txt", str(outside.resolve())):
                with self.subTest(bad=bad):
                    results = base_results()
                    results["flows"][0]["steps"][0]["evidence"] = bad
                    self.setup_project(base_plan(), results)
                    proc, data = self.run_cli()
                    self.assertEqual(proc.returncode, 1)
                    self.assertIn("path_outside_root", self.all_codes(data))
        finally:
            outside.unlink(missing_ok=True)

    def test_evidence_hash_mismatch_and_invalid_hash_fail(self):
        results = base_results()
        results["flows"][0]["steps"][0]["evidence_sha256"] = "0" * 64
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("evidence_hash_mismatch", self.all_codes(data))
        self.assertIn(("login", "open"), self.step_refs(data, "hash_mismatch"))

        results = base_results()
        results["flows"][0]["steps"][0]["evidence_sha256"] = "not-a-hash"
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("invalid_evidence_hash", self.all_codes(data))

    def test_evidence_size_mismatch_fails(self):
        results = base_results()
        results["flows"][0]["steps"][0]["evidence"] = {
            "path": "flow-verification/evidence/open.txt",
            "size_bytes": 999999,
        }
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("evidence_size_mismatch", self.all_codes(data))

    def test_non_pass_step_may_have_empty_evidence(self):
        results = base_results()
        results["flows"][0]["steps"][1]["status"] = "skipped"
        results["flows"][0]["steps"][1]["evidence"] = None
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        codes = self.all_codes(data)
        self.assertNotIn("missing_evidence", codes)
        self.assertIn("step_skipped", codes)

    # ---------- 声明/矛盾 ----------
    def test_flow_declared_status_mismatch_fails(self):
        results = base_results()
        results["flows"][0]["declared_status"] = "pass"
        results["flows"][0]["steps"][1]["status"] = "fail"
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("flow_declared_status_mismatch", self.all_codes(data))
        self.assertIn(("login", None), {(r.get("flow_id"), r.get("step_id")) for r in data["breakdown"]["contradictions"]})

        results = base_results()
        results["flows"][0]["declared_status"] = "fail"
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("flow_declared_status_mismatch", self.all_codes(data))

    def test_top_declared_result_mismatch_fails(self):
        results = base_results()
        results["declared_result"] = "pass"
        results["flows"][0]["steps"][1]["status"] = "fail"
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("declared_result_mismatch", self.all_codes(data))

        results = base_results()
        results["declared_result"] = "fail"
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("declared_result_mismatch", self.all_codes(data))

    def test_step_contradiction_action_and_expected_fails(self):
        results = base_results()
        results["flows"][0]["steps"][0]["action"] = "打开别的页面"
        results["flows"][0]["steps"][1]["expected"] = "留在登录页"
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("step_contradiction", self.all_codes(data))
        self.assertEqual(len([r for r in data["breakdown"]["contradictions"] if r["code"] == "step_contradiction"]), 2)

    def test_flow_title_mismatch_fails(self):
        results = base_results()
        results["flows"][0]["title"] = "另一个流程标题"
        self.setup_project(base_plan(), results)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("flow_title_mismatch", self.all_codes(data))

    # ---------- 计划结构 ----------
    def test_plan_missing_fields_fail(self):
        plan = {
            "flows": [
                {
                    "id": "login",
                    "preconditions": ["服务可用"],
                    "steps": [{"id": "open", "action": "打开登录页"}],
                }
            ]
        }
        self.setup_project(plan, base_results())
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        codes = self.all_codes(data)
        self.assertIn("missing_title", codes)
        self.assertIn("missing_required", codes)
        self.assertIn("missing_expected", codes)

    def test_plan_missing_preconditions_and_steps_fail(self):
        plan = {"flows": [{"id": "login", "title": "登录", "required": True}]}
        self.setup_project(plan, base_results())
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        codes = self.all_codes(data)
        self.assertIn("missing_preconditions", codes)
        self.assertIn("missing_steps", codes)

    def test_plan_missing_ids_fail(self):
        plan = {
            "flows": [
                {
                    "title": "登录", "required": True, "preconditions": ["服务可用"],
                    "steps": [{"action": "打开登录页", "expected": "显示登录表单"}],
                }
            ]
        }
        self.setup_project(plan, base_results())
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        codes = self.all_codes(data)
        self.assertIn("missing_flow_id", codes)
        self.assertIn("missing_step_id", codes)

    def test_empty_flows_fails(self):
        self.setup_project({"flows": []}, {"flows": []})
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("no_flows", [e["code"] for e in data["global_errors"]])

    # ---------- 配置/退出码 ----------
    def test_missing_plan_exit2(self):
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(data["fatal_error"]["code"], "plan_not_found")

    def test_plan_without_results_exit2(self):
        self.setup_project(base_plan(), None)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(data["fatal_error"]["code"], "results_not_found")

    def test_invalid_plan_json_exit2(self):
        self.put("flow-verification/plan.json", "{bad")
        self.put("flow-verification/results.json", json.dumps({"flows": []}))
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(data["fatal_error"]["code"], "plan_invalid_json")

    def test_invalid_results_json_exit2(self):
        self.put("flow-verification/plan.json", json.dumps(base_plan()))
        self.put("flow-verification/results.json", "not json")
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(data["fatal_error"]["code"], "results_invalid_json")

    def test_invalid_schema_exit2(self):
        self.put("flow-verification/plan.json", json.dumps({"flows": "oops"}))
        self.put("flow-verification/results.json", json.dumps({"flows": []}))
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(data["fatal_error"]["code"], "plan_invalid_schema")

    def test_missing_root_exit2(self):
        proc, data = self.run_cli(root=self.root / "missing-dir")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(data["fatal_error"]["code"], "root_not_found")

    def test_invalid_combined_json_exit2(self):
        self.put("flow-verification/flow-evidence.json", "{oops")
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(data["fatal_error"]["code"], "combined_invalid_json")

    # ---------- CLI/输出 ----------
    def test_human_output_contains_chinese_summary(self):
        self.setup_project(base_plan(), base_results())
        proc, _ = self.run_cli(as_json=False)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("通过", proc.stdout)
        self.assertIn("login/open", proc.stdout)
        self.assertIn("分类统计", proc.stdout)

    def test_human_failure_output_lists_breakdown(self):
        results = base_results()
        results["flows"][0]["steps"][1]["status"] = "blocked"
        self.setup_project(base_plan(), results)
        proc, _ = self.run_cli(as_json=False)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("未通过", proc.stdout)
        self.assertIn("阻塞 1", proc.stdout)

    def test_json_contract_keys(self):
        self.setup_project(base_plan(), base_results())
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0)
        for key in ("tool", "version", "root", "mode", "plan", "results", "passed",
                    "summary", "summary_zh", "breakdown", "flows", "gate_failures",
                    "global_errors", "evidence_policy_zh", "disclaimer_zh"):
            self.assertIn(key, data)
        for bucket in ("passed", "failed", "blocked", "skipped", "not_run", "simulated",
                       "missing_evidence", "invalid_evidence", "placeholder_evidence",
                       "hash_mismatch", "contradictions", "missing_steps", "unexpected_steps",
                       "missing_flows", "unexpected_flows"):
            self.assertIn(bucket, data["breakdown"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
