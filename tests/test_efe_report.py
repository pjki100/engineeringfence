#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for tools/efe_report.py (human-readable report generator and validator)."""
from __future__ import annotations

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = REPO_ROOT / "tools" / "efe_report.py"

spec = importlib.util.spec_from_file_location("efe_report", TOOL_PATH)
efe_report = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(efe_report)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def run_cli(*args: str):
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = efe_report.main(list(args))
    return code, buf.getvalue()


class ReportTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def build_minimal_delivery(self, target=None, statuses=None, review_status="approved", report_stage="acceptance"):
        target = target or self.root
        target.mkdir(parents=True, exist_ok=True)
        statuses = statuses or {f"O{i:02d}": "pass" for i in range(1, 11)}
        outputs = []
        for oid, status in statuses.items():
            outputs.append({
                "id": oid,
                "title": f"{oid} 标题",
                "status": status,
                "summary": f"{oid} 摘要",
                "evidence": ["evidence/note.md"],
                "reason": "" if status == "pass" else "未完成原因",
                "details": {},
            })
        write(target / "delivery" / "evidence" / "note.md", "# 证据\n合成证据文本。\n")
        write_json(target / "delivery" / "delivery-outputs.json", {
            "schema_version": 1,
            "version": "1.0.0",
            "head": "abcdef1",
            "generated_at": "2026-01-01T00:00:00+00:00",
            "owner": "owner-a",
            "reviewer": "reviewer-b",
            "reviewed_at": "2026-01-02T00:00:00+00:00",
            "review_status": review_status,
            "scope": "合成范围",
            "report_stage": report_stage,
            "outputs": outputs,
        })


class BuildReportTests(ReportTestBase):
    def test_build_embeds_images_and_validates(self):
        target = self.root / "proj"
        shutil.copytree(REPO_ROOT / "examples" / "all-profiles", target)
        code, out = run_cli("--root", str(target), "--out", "efe-output/human-report.html", "--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(data["status"], "ok")
        self.assertGreaterEqual(data["embedded_images"], 4)
        html_path = target / "efe-output" / "human-report.html"
        text = html_path.read_text(encoding="utf-8")
        self.assertIn("data:image/png;base64,", text)
        self.assertNotIn(str(target), text)
        check_code, check_out = run_cli("--check-report", str(html_path), "--json")
        self.assertEqual(check_code, 0, check_out)
        self.assertTrue(json.loads(check_out)["ok"])

    def test_missing_screenshot_renders_placeholder_not_link(self):
        target = self.root / "miss"
        target.mkdir(parents=True, exist_ok=True)
        write_json(target / "ui-compare" / "manifest.json", {
            "schema_version": 1,
            "project": "demo",
            "defaults": {"max_diff_ratio": 0.0},
            "cases": [{
                "id": "home",
                "title": "首页",
                "reference": "ui-compare/reference/home.png",
                "actual": "ui-compare/actual/home.png",
                "state": "默认态",
                "viewport": "1440x900",
            }],
        })
        code, out = run_cli("--root", str(target), "--out", "report.html", "--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(len(data["missing_evidence"]), 2)
        text = (target / "report.html").read_text(encoding="utf-8")
        self.assertIn("data-missing=\"1\"", text)
        self.assertIn("缺失 / 未采集", text)
        self.assertNotIn('src="ui-compare/', text)
        check_code, _ = run_cli("--check-report", str(target / "report.html"))
        self.assertEqual(check_code, 0)

    def test_missing_image_placeholder_fails_strict(self):
        target = self.root / "strict"
        target.mkdir(parents=True, exist_ok=True)
        write_json(target / "ui-compare" / "manifest.json", {
            "schema_version": 1,
            "project": "demo",
            "defaults": {"max_diff_ratio": 0.0},
            "cases": [{
                "id": "home",
                "title": "首页",
                "reference": "ui-compare/reference/home.png",
                "actual": "ui-compare/actual/home.png",
                "state": "默认态",
                "viewport": "1440x900",
            }],
        })
        code, out = run_cli("--root", str(target), "--out", "report.html", "--strict", "--json")
        self.assertEqual(code, 1, out)
        self.assertTrue(json.loads(out)["missing_evidence"])

    def test_status_buckets_and_overall(self):
        target = self.root / "buckets"
        statuses = {
            "O01": "pass", "O02": "fail", "O03": "blocked", "O04": "not_run",
            "O05": "simulated", "O06": "not_applicable", "O07": "pass", "O08": "pass",
            "O09": "pass", "O10": "pass",
        }
        self.build_minimal_delivery(target, statuses=statuses)
        code, out = run_cli("--root", str(target), "--out", "report.html", "--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        counts = data["counts"]
        self.assertEqual(counts["pass"], 5)
        self.assertEqual(counts["fail"], 1)
        self.assertEqual(counts["blocked"], 1)
        self.assertEqual(counts["not_run"], 1)
        self.assertEqual(counts["simulated"], 1)
        self.assertEqual(counts["not_applicable"], 1)
        self.assertEqual(data["overall"]["key"], "fail")
        text = (target / "report.html").read_text(encoding="utf-8")
        for label in ("通过", "失败", "阻塞", "未测", "模拟", "不适用"):
            self.assertIn(label, text)

    def test_stage_only_not_reported_as_acceptance(self):
        target = self.root / "stage"
        self.build_minimal_delivery(target, report_stage="stage", review_status="approved")
        code, out = run_cli("--root", str(target), "--out", "report.html", "--json")
        data = json.loads(out)
        self.assertEqual(data["overall"]["key"], "pending")
        self.assertIn("非验收通过", data["overall"]["title"])

    def test_ui_compare_with_result_json(self):
        target = self.root / "ui"
        shutil.copytree(REPO_ROOT / "examples" / "all-profiles", target)
        write_json(target / "ui-compare" / "result.json", {
            "tool": "ui_compare",
            "status": "pass",
            "passed": True,
            "summary_zh": "通过：2/2 个 UI 对比用例满足显式阈值与证据要求。",
            "cases": [{"id": "home-default", "status": "pass"}, {"id": "orders-approved-diff", "status": "pass"}],
        })
        code, out = run_cli("--root", str(target), "--out", "efe-output/human-report.html", "--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertIn("ui_result", data["sources"])
        text = (target / "efe-output" / "human-report.html").read_text(encoding="utf-8")
        self.assertIn("ui_compare 门禁结果", text)
        self.assertIn("通过：2/2", text)

    def test_flow_verification_section_shows_steps_and_results(self):
        target = self.root / "flow"
        shutil.copytree(REPO_ROOT / "examples" / "all-profiles", target)
        (target / "ui-compare").exists()
        code, out = run_cli("--root", str(target), "--out", "efe-output/human-report.html", "--json")
        self.assertEqual(code, 0, out)
        text = (target / "efe-output" / "human-report.html").read_text(encoding="utf-8")
        self.assertIn("流程验证（O04", text)
        self.assertIn("打开登录页", text)
        self.assertIn("登录页正常显示表单", text)
        self.assertIn("data:image/png;base64,", text)

    def test_manifest_sections_support_custom_report(self):
        target = self.root / "ext"
        (target / "shots").mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO_ROOT / "examples" / "all-profiles" / "ui-compare" / "actual" / "home.png", target / "shots" / "home.png")
        write_json(target / "report-manifest.json", {
            "schema_version": 1,
            "title": "UI 对比汇总报告（report-manifest 适配）",
            "source": "ui-compare-summary",
            "notes": ["本清单为通用输入规范示例，不代表真实集成。"],
            "sections": [
                {
                    "id": "home",
                    "title": "首页视觉回归",
                    "status": "pass",
                    "summary": "同状态截图对齐",
                    "checks": [{"name": "像素差异", "status": "pass", "detail": "0.0%"}],
                    "tables": [{"title": "指标", "headers": ["项", "值"], "rows": [["首屏", "1.1s"]]}],
                    "figures": [
                        {"path": "shots/home.png", "caption": "首页默认态"},
                        {"path": "shots/missing.png", "caption": "缺失图占位"},
                    ],
                }
            ],
        })
        code, out = run_cli("--root", str(target), "--out", "report.html", "--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(data["embedded_images"], 1)
        self.assertEqual(len(data["missing_evidence"]), 1)
        text = (target / "report.html").read_text(encoding="utf-8")
        self.assertIn("UI 对比汇总报告", text)
        self.assertIn("首页默认态", text)
        self.assertIn("缺失 / 未采集", text)
        check_code, check_out = run_cli("--check-report", str(target / "report.html"), "--json")
        self.assertEqual(check_code, 0, check_out)

    def test_text_evidence_sensitive_scan_flags_without_echo(self):
        target = self.root / "secret"
        write(target / "delivery" / "evidence" / "note.md", "password: SuperSecret123\n")
        write_json(target / "delivery" / "delivery-outputs.json", {
            "schema_version": 1,
            "version": "1.0.0",
            "head": "abcdef1",
            "generated_at": "2026-01-01T00:00:00+00:00",
            "owner": "owner-a",
            "reviewer": "reviewer-b",
            "review_status": "approved",
            "report_stage": "acceptance",
            "outputs": [
                {"id": f"O{i:02d}", "title": "t", "status": "pass", "summary": "s",
                 "evidence": ["evidence/note.md"], "details": {}}
                for i in range(1, 11)
            ],
        })
        code, out = run_cli("--root", str(target), "--out", "report.html", "--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertTrue(data["sanitization_warnings"])
        self.assertEqual(data["sanitization_warnings"][0]["rule"], "password_assignment")
        self.assertNotIn("SuperSecret123", out)

    def test_out_path_escape_rejected(self):
        code, _ = run_cli("--root", str(self.root), "--out", "../evil.html")
        self.assertEqual(code, 2)

    def test_deterministic_generated_at(self):
        target = self.root / "det"
        self.build_minimal_delivery(target)
        args = ["--root", str(target), "--out", "report.html", "--generated-at", "2026-01-01T00:00:00+00:00"]
        self.assertEqual(run_cli(*args)[0], 0)
        first = (target / "report.html").read_bytes()
        self.assertEqual(run_cli(*args)[0], 0)
        self.assertEqual(first, (target / "report.html").read_bytes())


class CheckReportTests(ReportTestBase):
    def test_html_with_relative_img_is_flagged(self):
        p = self.root / "bad.html"
        write(p, '<!doctype html><html><body><img src="shots/a.png" alt="x"></body></html>')
        code, out = run_cli("--check-report", str(p), "--json")
        self.assertEqual(code, 1)
        codes = {i["code"] for i in json.loads(out)["issues"]}
        self.assertIn("E_IMG_NOT_EMBEDDED", codes)

    def test_html_relative_link_missing_and_escape_flagged(self):
        p = self.root / "links.html"
        write(p, '<!doctype html><html><body>'
                 '<a href="#overview">内锚点</a>'
                 '<a href="https://example.invalid/x">外链</a>'
                 '<a href="docs/missing.md">坏链</a>'
                 '<a href="../outside.md">越界</a>'
                 '</body></html>')
        code, out = run_cli("--check-report", str(p), "--json")
        self.assertEqual(code, 1)
        data = json.loads(out)
        codes = {i["code"] for i in data["issues"]}
        self.assertIn("E_LINK_MISSING", codes)
        self.assertIn("E_LINK_PATH_ESCAPE", codes)
        self.assertEqual(data["checked_links"], 1)

        write(self.root / "docs" / "note.md", "# 证据\n")
        p2 = self.root / "links-ok.html"
        write(p2, '<!doctype html><html><body><a href="docs/note.md">证据</a></body></html>')
        code, _ = run_cli("--check-report", str(p2), "--json")
        self.assertEqual(code, 0)

    def test_html_bare_path_without_embedded_image_flagged(self):
        p = self.root / "bare.html"
        write(p, '<!doctype html><html><body><p>截图：shots/home.png</p></body></html>')
        code, out = run_cli("--check-report", str(p), "--json")
        self.assertEqual(code, 1)
        codes = {i["code"] for i in json.loads(out)["issues"]}
        self.assertIn("E_BARE_IMAGE_PATH", codes)

    def test_html_missing_placeholder_requires_clear_label(self):
        p = self.root / "ph.html"
        write(p, '<!doctype html><html><body><div data-missing="1"><p>占位</p></div></body></html>')
        code, out = run_cli("--check-report", str(p), "--json")
        self.assertEqual(code, 1)
        codes = {i["code"] for i in json.loads(out)["issues"]}
        self.assertIn("E_MISSING_PLACEHOLDER_UNCLEAR", codes)

    def test_markdown_relative_image_missing_flagged(self):
        p = self.root / "rep.md"
        write(p, "# 报告\n\n![首页](shots/home.png)\n")
        code, out = run_cli("--check-report", str(p), "--json")
        self.assertEqual(code, 1)
        codes = {i["code"] for i in json.loads(out)["issues"]}
        self.assertIn("E_IMG_MISSING", codes)

    def test_markdown_relative_image_present_passes(self):
        p = self.root / "rep.md"
        write(p, "# 报告\n\n![首页](shots/home.png)\n")
        (self.root / "shots").mkdir()
        shutil.copy(REPO_ROOT / "examples" / "all-profiles" / "ui-compare" / "actual" / "home.png",
                    self.root / "shots" / "home.png")
        code, out = run_cli("--check-report", str(p), "--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertEqual(data["relative_images"], 1)

    def test_markdown_absolute_and_external_images_flagged(self):
        p = self.root / "rep.md"
        write(p, "# 报告\n\n![a](/tmp/a.png)\n![b](https://example.invalid/b.png)\n")
        code, out = run_cli("--check-report", str(p), "--json")
        self.assertEqual(code, 1)
        codes = {i["code"] for i in json.loads(out)["issues"]}
        self.assertIn("E_IMG_PATH_ESCAPE", codes)
        self.assertIn("E_IMG_EXTERNAL", codes)

    def test_markdown_bare_path_without_image_flagged(self):
        p = self.root / "rep.md"
        write(p, "# 报告\n\n截图路径：`shots/home.png`\n")
        code, out = run_cli("--check-report", str(p), "--json")
        self.assertEqual(code, 1)
        codes = {i["code"] for i in json.loads(out)["issues"]}
        self.assertIn("E_BARE_IMAGE_PATH", codes)

    def test_markdown_non_image_path_is_not_flagged(self):
        p = self.root / "rep.md"
        write(p, "# 报告\n\n证据说明：verification/reports/notes.md\n")
        code, out = run_cli("--check-report", str(p), "--json")
        self.assertEqual(code, 0, out)


class ConventionTests(unittest.TestCase):
    def test_report_conventions_doc_exists(self):
        doc = (REPO_ROOT / "templates" / "REPORT-CONVENTIONS.md").read_text(encoding="utf-8")
        for needle in ("人类报告", "机器 JSON", "data:image", "缺失", "脱敏", "分列", "裸路径"):
            self.assertIn(needle, doc)

    def test_docs_human_readable_report_exists(self):
        doc = (REPO_ROOT / "docs" / "12-human-readable-reports.md").read_text(encoding="utf-8")
        for needle in ("efe_report.py", "human-report.html", "data:image", "check-report", "O03", "O04", "流程验证", "UI 对比"):
            self.assertIn(needle, doc)

    def test_report_manifest_template_exists(self):
        data = json.loads((REPO_ROOT / "templates" / "report-manifest.json").read_text(encoding="utf-8"))
        self.assertIn("sections", data)
        self.assertIn("figures", json.dumps(data, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
