#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for tools/efe_feedback.py (sanitized upstream RSI feedback helper)."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOL = REPO_ROOT / "tools" / "efe_feedback.py"

GENERIC_INPUT = {
    "schema_version": 1,
    "discovery": "Generic checker did not reject an empty evidence list for a pass claim.",
    "root_cause": "Checker verified field presence only, not non-empty evidence for pass claims.",
    "minimal_repro": "Run the generic checker with a pass claim and an empty evidence list; it wrongly reports pass.",
    "regression_case": "Add a negative fixture with a pass claim and empty evidence; the checker must reject it.",
    "rule_change": "Require non-empty evidence for pass claims in the generic checker.",
    "change_files": ["tools/fence_gate.py"],
    "verification": "Generic negative fixture is rejected; positive fixture still passes.",
    "version": "1.1.0",
}

GENERIC_PATCH = (
    "diff --git a/docs/example-note.md b/docs/example-note.md\n"
    "new file mode 100644\n"
    "--- /dev/null\n"
    "+++ b/docs/example-note.md\n"
    "@@ -0,0 +1,2 @@\n"
    "+# Example\n"
    "+Generic sanitized note for feedback tool tests.\n"
)

FAKE_GH = """#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
log_path = os.environ.get("FAKE_GH_LOG", "")
if log_path:
    with open(log_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(args, ensure_ascii=False) + "\\n")
if args[:2] == ["auth", "status"]:
    print("Logged in")
    raise SystemExit(0)
if args[:2] == ["repo", "view"] and "viewerPermission" in args:
    print(os.environ.get("FAKE_GH_PERMISSION", "WRITE"))
    raise SystemExit(0)
if args[:2] == ["repo", "view"]:
    print("test-contributor/engineeringfence")
    raise SystemExit(0)
if args[:2] == ["api", "user"]:
    print(os.environ.get("FAKE_GH_LOGIN", "test-contributor"))
    raise SystemExit(0)
if args[:2] == ["repo", "fork"]:
    print("forked")
    raise SystemExit(0)
if args[:2] == ["pr", "create"]:
    print(os.environ.get("FAKE_GH_PR_URL", "https://github.com/pjki100/engineeringfence/pull/77"))
    raise SystemExit(0)
raise SystemExit(1)
"""


def run_tool(root: Path, *extra: str, env_extra: dict | None = None):
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    if env_extra:
        env.update(env_extra)
    cmd = [sys.executable, str(TOOL), "--root", str(root), *extra]
    return subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def make_project(base: Path, name: str = "project", data: dict | None = None, patch: str | None = None) -> Path:
    root = base / name
    root.mkdir(parents=True, exist_ok=True)
    if data is not None:
        write_json(root / "feedback-input.json", data)
    if patch is not None:
        with open(root / "patch.diff", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(patch)
    return root


def git(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git"] + args,
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def init_upstream_repo(base: Path, name: str = "upstream"):
    bare = base / f"{name}.git"
    work = base / name
    proc = git(["init", "--bare", str(bare)])
    assert proc.returncode == 0, proc.stderr
    proc = git(["clone", str(bare), str(work)])
    assert proc.returncode == 0, proc.stderr
    proc = git(["checkout", "-B", "main"], cwd=work)
    assert proc.returncode == 0, proc.stderr
    (work / "README.md").write_text("# Public upstream\n", encoding="utf-8", newline="\n")
    git(["config", "user.name", "Test User"], cwd=work)
    git(["config", "user.email", "test@example.com"], cwd=work)
    git(["add", "-A"], cwd=work)
    proc = git(["commit", "-m", "init"], cwd=work)
    assert proc.returncode == 0, proc.stderr
    proc = git(["push", "-u", "origin", "main"], cwd=work)
    assert proc.returncode == 0, proc.stderr
    main_sha = git(["rev-parse", "main"], cwd=work).stdout.strip()
    return bare, work, main_sha


def init_fork_bare(base: Path, work: Path, name: str = "fork.git"):
    bare = base / name
    proc = git(["init", "--bare", str(bare)])
    assert proc.returncode == 0, proc.stderr
    proc = git(["remote", "add", "fork", str(bare)], cwd=work)
    assert proc.returncode == 0, proc.stderr
    return bare


class EfeFeedbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _fake_gh(self) -> Path:
        path = self.base / "fake_gh.py"
        path.write_text(FAKE_GH, encoding="utf-8", newline="\n")
        return path

    def _assert_no_submittable(self, root: Path) -> None:
        out = root / "efe-output" / "feedback"
        for name in ("feedback.md", "feedback.json", "patch.diff", "pr-body.md", "pending-human.md"):
            self.assertFalse((out / name).exists(), name)
        self.assertTrue((out / "rejected.json").is_file())

    def test_complete_sanitized_package_pending_human(self):
        data = dict(GENERIC_INPUT, patch_path="patch.diff")
        root = make_project(self.base, data=data, patch=GENERIC_PATCH)
        proc = run_tool(root, "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary["status"], "sanitized_pending_human")
        self.assertFalse(summary["pr_submitted"])
        self.assertEqual(summary["merge_status"], "not_submitted")
        out = root / "efe-output" / "feedback"
        for name in (
            "feedback.md",
            "feedback.json",
            "minimal-repro.md",
            "regression-case.md",
            "patch-summary.md",
            "pr-body.md",
            "pending-human.md",
            "patch.diff",
        ):
            self.assertTrue((out / name).is_file(), name)
        pkg = json.loads((out / "feedback.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg["status"], "sanitized_pending_human")
        self.assertTrue(pkg["sanitization"]["checked"])
        self.assertEqual(pkg["sanitization"]["findings"], [])
        self.assertEqual(pkg["patch_files"], ["docs/example-note.md"])
        self.assertIn("tools/fence_gate.py", pkg["change_files"])
        self.assertTrue(pkg["o10_ready"])
        sub = pkg["submission"]
        self.assertFalse(sub["pr_submitted"])
        self.assertEqual(sub["merge_status"], "not_submitted")
        self.assertEqual(sub["upstream_access"], "not_authorized")
        self.assertFalse(sub["gh_called"])
        self.assertEqual(sub["pr_url"], "")
        o10 = pkg["o10_patch"]
        self.assertEqual(o10["local_patch"], "efe-output/feedback/patch.diff")
        self.assertTrue(o10["local_patch_is_not_pr"])
        self.assertEqual(o10["pr_url"], "")
        self.assertFalse(o10["pr_submitted"])
        self.assertEqual(o10["merge_status"], "not_submitted")
        self.assertEqual(o10["pr_url_backfill"], "pending")
        self.assertEqual(o10["upstream_access"], "not_authorized")
        self.assertTrue(o10["sanitization"]["checked"])
        self.assertTrue((root / o10["minimal_repro"]).is_file())
        self.assertTrue((root / o10["regression_case"]).is_file())
        md = (out / "feedback.md").read_text(encoding="utf-8")
        self.assertIn(GENERIC_INPUT["discovery"], md)
        self.assertIn("未提交公开 PR", md)
        pending = (out / "pending-human.md").read_text(encoding="utf-8")
        self.assertIn("--authorized-submit --human-confirmed", pending)
        for text in (md, pending, (out / "feedback.json").read_text(encoding="utf-8")):
            self.assertNotIn(str(root), text)
            self.assertNotIn(str(root).replace("\\", "/"), text)

    def test_o10_patch_passes_delivery_checker(self):
        data = dict(GENERIC_INPUT, patch_path="patch.diff")
        root = make_project(self.base, data=data, patch=GENERIC_PATCH)
        proc = run_tool(root, "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        pkg = json.loads((root / "efe-output" / "feedback" / "feedback.json").read_text(encoding="utf-8"))
        spec = importlib.util.spec_from_file_location(
            "delivery_check_for_feedback_test", REPO_ROOT / "profiles" / "delivery" / "check.py"
        )
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        errors: list[str] = []
        module.check_o10(root, {"patch": pkg["o10_patch"]}, errors, "stage")
        self.assertEqual(errors, [], errors)

    def test_empty_or_title_only_repro_blocked(self):
        cases = (
            ("empty-file", "", ""),
            ("title-only", "# 复现\n", "# 回归用例\n"),
            ("placeholder-only", "# 复现\n\nTODO\n", "# 回归\n\n待补充\n"),
        )
        for name, repro_text, regression_text in cases:
            with self.subTest(name=name):
                data = dict(GENERIC_INPUT, minimal_repro="repro.md", regression_case="regression.md")
                root = make_project(self.base, name=name, data=data)
                (root / "repro.md").write_text(repro_text, encoding="utf-8")
                (root / "regression.md").write_text(regression_text, encoding="utf-8")
                proc = run_tool(root, "--json")
                self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
                summary = json.loads(proc.stdout)
                self.assertEqual(summary["status"], "blocked")
                missing = " ".join(summary["missing"])
                self.assertIn("minimal_repro", missing)
                self.assertIn("regression_case", missing)
                self._assert_no_submittable(root)

        substantive = dict(GENERIC_INPUT, minimal_repro="repro.md", regression_case="regression.md")
        root = make_project(self.base, name="substantive-files", data=substantive)
        (root / "repro.md").write_text(
            "# 复现\n\n用空证据清单调用通用检查器，检查器错误返回 pass。\n", encoding="utf-8")
        (root / "regression.md").write_text(
            "# 回归用例\n\n新增负例：pass 声明配空证据，检查器必须拒绝。\n", encoding="utf-8")
        proc = run_tool(root, "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["status"], "sanitized_pending_human")

    def test_missing_input_and_missing_fields_blocked(self):
        empty = self.base / "empty"
        empty.mkdir()
        proc = run_tool(empty, "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertIn("feedback-input.json 或 lessons-ledger.tsv", data["missing"])
        self._assert_no_submittable(empty)
        rejected = json.loads((empty / "efe-output" / "feedback" / "rejected.json").read_text(encoding="utf-8"))
        self.assertFalse(rejected["submittable"])

        incomplete = dict(GENERIC_INPUT)
        incomplete.pop("root_cause")
        root = make_project(self.base, name="incomplete", data=incomplete)
        proc = run_tool(root, "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self.assertTrue(any("root_cause" in m for m in data["missing"]))
        self._assert_no_submittable(root)

    def test_private_path_and_out_of_bounds_patch_rejected(self):
        win_path = "C:" + chr(92) + "Users" + chr(92) + "alice" + chr(92) + "private" + chr(92) + "report.md"
        bad = dict(GENERIC_INPUT, discovery="See " + win_path + " for details.")
        root = make_project(self.base, name="private-path", data=bad)
        proc = run_tool(root, "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "rejected")
        self.assertIn("private_path", [f["rule"] for f in data["findings"]])
        self._assert_no_submittable(root)
        rejected_text = (root / "efe-output" / "feedback" / "rejected.json").read_text(encoding="utf-8")
        self.assertNotIn(win_path, rejected_text)
        self.assertNotIn(win_path, proc.stdout)

        bad_patch = (
            "diff --git a/src/main/java/Private.java b/src/main/java/Private.java\n"
            "--- a/src/main/java/Private.java\n"
            "+++ b/src/main/java/Private.java\n"
            "@@ -1 +1 @@\n"
            "-old\n"
            "+new\n"
        )
        root2 = make_project(
            self.base,
            name="out-of-bounds-patch",
            data=dict(GENERIC_INPUT, patch_path="patch.diff"),
            patch=bad_patch,
        )
        proc = run_tool(root2, "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "rejected")
        self.assertIn("out_of_bounds", [f["rule"] for f in data["findings"]])
        self._assert_no_submittable(root2)

        root3 = make_project(
            self.base,
            name="out-of-bounds-change-files",
            data=dict(GENERIC_INPUT, change_files=["verification/private-evidence.md"]),
        )
        proc = run_tool(root3, "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIn("out_of_bounds", [f["rule"] for f in data["findings"]])
        self._assert_no_submittable(root3)

    def test_credentials_rejected_and_not_echoed(self):
        token = "ghp" + "_" + "A" * 36
        bad = dict(GENERIC_INPUT, discovery="Token accidentally included: " + token)
        root = make_project(self.base, name="cred-token", data=bad)
        proc = run_tool(root, "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "rejected")
        self.assertIn("credential", [f["rule"] for f in data["findings"]])
        self._assert_no_submittable(root)
        rejected_text = (root / "efe-output" / "feedback" / "rejected.json").read_text(encoding="utf-8")
        self.assertNotIn(token, rejected_text)
        self.assertNotIn(token, proc.stdout)

        password_line = "pass" + "word=" + "SuperSecret123!"
        bad2 = dict(GENERIC_INPUT, verification="Local check used " + password_line)
        root2 = make_project(self.base, name="cred-password", data=bad2)
        proc = run_tool(root2, "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "rejected")
        self.assertIn("credential", [f["rule"] for f in data["findings"]])
        self._assert_no_submittable(root2)
        rejected_text2 = (root2 / "efe-output" / "feedback" / "rejected.json").read_text(encoding="utf-8")
        self.assertNotIn(password_line, rejected_text2)

    def test_personal_and_raw_business_data_rejected(self):
        patient_line = "患者" + "姓名：" + "张" + "三"
        barcode_line = "条" + "码：" + "AB123456"
        bad = dict(GENERIC_INPUT, discovery="Example: " + patient_line + "; " + barcode_line)
        root = make_project(self.base, name="raw-data", data=bad)
        proc = run_tool(root, "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "rejected")
        rules = {f["rule"] for f in data["findings"]}
        self.assertIn("personal_data", rules)
        self.assertIn("raw_business_data", rules)
        self._assert_no_submittable(root)
        rejected_text = (root / "efe-output" / "feedback" / "rejected.json").read_text(encoding="utf-8")
        self.assertNotIn(patient_line, rejected_text)
        self.assertNotIn(barcode_line, rejected_text)

        sensitive_key_input = dict(GENERIC_INPUT)
        sensitive_key_input["customer"] = "ACME"
        root2 = make_project(self.base, name="sensitive-key", data=sensitive_key_input)
        proc = run_tool(root2, "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "rejected")
        self.assertIn("sensitive_field", [f["rule"] for f in data["findings"]])
        self._assert_no_submittable(root2)

    def test_internal_code_rejected_but_public_codes_allowed(self):
        internal_code = "".join(["C", "L", "A", "B"]) + "-47"
        bad = dict(GENERIC_INPUT, discovery="Tracked in " + internal_code + " for internal follow-up.")
        root = make_project(self.base, name="internal-code", data=bad)
        proc = run_tool(root, "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "rejected")
        self.assertIn("internal_code", [f["rule"] for f in data["findings"]])
        self._assert_no_submittable(root)
        rejected_text = (root / "efe-output" / "feedback" / "rejected.json").read_text(encoding="utf-8")
        self.assertNotIn(internal_code, rejected_text)

        good = dict(GENERIC_INPUT, verification="Verified with HC-03, L-001, UTF-8 and AD-01 generic fixtures.")
        root2 = make_project(self.base, name="public-codes", data=good)
        proc = run_tool(root2, "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "sanitized_pending_human")

    def test_no_upstream_change(self):
        data = {
            "schema_version": 1,
            "no_upstream_change": True,
            "rationale": "Only project-specific layout changed; no generic fence rule, template or checker improvement.",
        }
        root = make_project(self.base, name="no-change", data=data)
        proc = run_tool(root, "--json")
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary["status"], "no_upstream_change")
        self.assertTrue(summary["no_upstream_change"])
        out = root / "efe-output" / "feedback"
        self.assertTrue((out / "feedback.md").is_file())
        self.assertTrue((out / "feedback.json").is_file())
        self.assertFalse((out / "patch.diff").exists())
        self.assertFalse((out / "pr-body.md").exists())
        pkg = json.loads((out / "feedback.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg["status"], "no_upstream_change")
        self.assertTrue(pkg["no_upstream_change"])
        self.assertTrue(pkg["o10_patch"]["no_upstream_change"])
        self.assertTrue(pkg["o10_patch"]["rationale"])
        self.assertFalse(pkg["submission"]["pr_submitted"])
        self.assertEqual(pkg["submission"]["pr_url"], "")
        self.assertNotIn("https://github.com", (out / "feedback.md").read_text(encoding="utf-8"))

        missing_rationale = {"schema_version": 1, "no_upstream_change": True}
        root2 = make_project(self.base, name="no-change-missing", data=missing_rationale)
        proc = run_tool(root2, "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "blocked")
        self._assert_no_submittable(root2)

    def test_ledger_input_mapping_and_owner_rejection(self):
        header = "lesson_id\tdate\tsource\tdefect\troot_cause\tfix_layer\tlanding\towner\tstatus\tverified_by\tevidence\n"
        row = (
            "L-010\t2026-12-29\t审核\t通用检查器漏报空证据\t只检查字段存在\t② CI 硬约束 + ④ skills\t"
            "新增空证据负例与检查\towner-auth\tverified\treviewer-lead\tverification/generic/evidence.md\n"
        )
        root = self.base / "ledger-ok"
        root.mkdir()
        (root / "lessons-ledger.tsv").write_text(header + row, encoding="utf-8", newline="\n")
        proc = run_tool(root, "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary["status"], "sanitized_pending_human")
        pkg = json.loads((root / "efe-output" / "feedback" / "feedback.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg["source"], "lessons-ledger.tsv")
        self.assertIn("通用检查器漏报空证据", pkg["discovery"])
        self.assertIn("新增空证据负例与检查", pkg["rule_change"])
        self.assertEqual(pkg["patch_file"], "")
        self.assertFalse(pkg["o10_ready"])
        self.assertTrue((root / pkg["minimal_repro"]).is_file())
        self.assertTrue((root / pkg["regression_case"]).is_file())

        bad_owner = row.replace("owner-auth", "张" + "三")
        root2 = self.base / "ledger-bad-owner"
        root2.mkdir()
        (root2 / "lessons-ledger.tsv").write_text(header + bad_owner, encoding="utf-8", newline="\n")
        proc = run_tool(root2, "--json")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "rejected")
        self.assertIn("personal_data", [f["rule"] for f in data["findings"]])
        self._assert_no_submittable(root2)

        no_fix = (
            "L-011\t2026-12-29\t审核\t尚未固化的观察\t原因未定\t\t\towner-auth\topen\t\tverification/generic/x.md\n"
        )
        root3 = self.base / "ledger-no-change"
        root3.mkdir()
        (root3 / "lessons-ledger.tsv").write_text(header + no_fix, encoding="utf-8", newline="\n")
        proc = run_tool(root3, "--json")
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "no_upstream_change")

    def test_local_patch_pending_never_calls_gh(self):
        fake = self._fake_gh()
        log = self.base / "gh.log"
        root = make_project(
            self.base,
            name="pending",
            data=dict(GENERIC_INPUT, patch_path="patch.diff"),
            patch=GENERIC_PATCH,
        )
        proc = run_tool(root, "--gh-bin", str(fake), "--json", env_extra={"FAKE_GH_LOG": str(log)})
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "sanitized_pending_human")
        self.assertFalse(data["pr_submitted"])
        self.assertFalse(log.exists())

    def test_authorized_submit_requires_human_confirmed(self):
        fake = self._fake_gh()
        log = self.base / "gh.log"
        root = make_project(
            self.base,
            name="needs-confirm",
            data=dict(GENERIC_INPUT, patch_path="patch.diff"),
            patch=GENERIC_PATCH,
        )
        proc = run_tool(
            root,
            "--authorized-submit",
            "--gh-bin",
            str(fake),
            "--json",
            env_extra={"FAKE_GH_LOG": str(log)},
        )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "submission_blocked")
        self.assertFalse(data["pr_submitted"])
        self.assertFalse(log.exists())
        pkg = json.loads((root / "efe-output" / "feedback" / "feedback.json").read_text(encoding="utf-8"))
        self.assertFalse(pkg["submission"]["gh_called"])
        self.assertFalse(pkg["submission"]["pr_submitted"])
        self.assertEqual(pkg["o10_patch"]["merge_status"], "not_submitted")
        pending = (root / "efe-output" / "feedback" / "pending-human.md").read_text(encoding="utf-8")
        self.assertIn("--human-confirmed", pending)

    def test_dry_run_authorized_no_gh_call(self):
        fake = self._fake_gh()
        log = self.base / "gh.log"
        data = dict(GENERIC_INPUT, patch_path="patch.diff", branch="efe-feedback/dry-run-test")
        root = make_project(self.base, name="dry-run", data=data, patch=GENERIC_PATCH)
        proc = run_tool(
            root,
            "--authorized-submit",
            "--human-confirmed",
            "--dry-run",
            "--gh-bin",
            str(fake),
            "--json",
            env_extra={"FAKE_GH_LOG": str(log)},
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary["status"], "dry_run")
        self.assertFalse(summary["pr_submitted"])
        self.assertFalse(log.exists())
        pkg = json.loads((root / "efe-output" / "feedback" / "feedback.json").read_text(encoding="utf-8"))
        sub = pkg["submission"]
        self.assertEqual(sub["mode"], "dry_run")
        self.assertFalse(sub["gh_called"])
        self.assertFalse(sub["pr_submitted"])
        self.assertEqual(sub["merge_status"], "not_submitted")
        self.assertEqual(sub["pr_url"], "")
        self.assertEqual(sub["planned"]["head"], "efe-feedback/dry-run-test")
        self.assertEqual(sub["planned"]["repo"], "pjki100/engineeringfence")
        self.assertIn("dry-run", (root / "efe-output" / "feedback" / "pending-human.md").read_text(encoding="utf-8"))

    def test_authorized_submit_direct_with_mock_gh(self):
        fake = self._fake_gh()
        log = self.base / "gh-direct.log"
        bare, work, main_sha = init_upstream_repo(self.base, "upstream-direct")
        data = dict(
            GENERIC_INPUT,
            patch_path="patch.diff",
            branch="efe-feedback/test-direct",
        )
        root = make_project(self.base, name="submit-direct", data=data, patch=GENERIC_PATCH)
        proc = run_tool(
            root,
            "--authorized-submit",
            "--human-confirmed",
            "--upstream-checkout",
            str(work),
            "--gh-bin",
            str(fake),
            "--json",
            env_extra={
                "FAKE_GH_LOG": str(log),
                "FAKE_GH_PERMISSION": "WRITE",
                "FAKE_GH_PR_URL": "https://github.com/pjki100/engineeringfence/pull/77",
            },
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary["status"], "pr_opened")
        self.assertTrue(summary["pr_submitted"])
        self.assertEqual(summary["pr_url"], "https://github.com/pjki100/engineeringfence/pull/77")
        self.assertEqual(summary["merge_status"], "open")
        self.assertEqual(summary["upstream_access"], "direct")
        pkg = json.loads((root / "efe-output" / "feedback" / "feedback.json").read_text(encoding="utf-8"))
        sub = pkg["submission"]
        self.assertTrue(sub["gh_called"])
        self.assertTrue(sub["pr_submitted"])
        self.assertEqual(sub["merge_status"], "open")
        self.assertEqual(sub["review_status"], "open")
        self.assertEqual(sub["pr_url_backfill"], "done")
        self.assertEqual(sub["head"], "efe-feedback/test-direct")
        self.assertEqual(sub["upstream_access"], "direct")
        o10 = pkg["o10_patch"]
        self.assertEqual(o10["merge_status"], "open")
        self.assertTrue(o10["pr_submitted"])
        self.assertEqual(o10["pr_url"], summary["pr_url"])
        self.assertEqual(o10["head"], "efe-feedback/test-direct")
        self.assertEqual(o10["pr_url_backfill"], "done")
        pending = (root / "efe-output" / "feedback" / "pending-human.md").read_text(encoding="utf-8")
        self.assertIn("未合并", pending)
        calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertTrue(any(c[:2] == ["auth", "status"] for c in calls))
        self.assertTrue(any(c[:2] == ["repo", "view"] for c in calls))
        self.assertTrue(any(c[:2] == ["pr", "create"] for c in calls))
        self.assertFalse(any(c[:2] == ["pr", "merge"] for c in calls))
        pr_call = next(c for c in calls if c[:2] == ["pr", "create"])
        self.assertIn("--body-file", pr_call)
        self.assertTrue(Path(pr_call[pr_call.index("--body-file") + 1]).is_file())
        self.assertEqual(git(["rev-parse", "main"], cwd=work).stdout.strip(), main_sha)
        self.assertEqual(git(["--git-dir", str(bare), "rev-parse", "main"]).stdout.strip(), main_sha)
        self.assertEqual(
            git(["--git-dir", str(bare), "rev-parse", "efe-feedback/test-direct"]).returncode,
            0,
        )
        self.assertEqual(
            git(["--git-dir", str(bare), "show", "efe-feedback/test-direct:docs/example-note.md"]).returncode,
            0,
        )

    def test_authorized_submit_fork_fallback_with_mock_gh(self):
        fake = self._fake_gh()
        log = self.base / "gh-fork.log"
        bare, work, main_sha = init_upstream_repo(self.base, "upstream-fork")
        fork_bare = init_fork_bare(self.base, work, "fork.git")
        data = dict(
            GENERIC_INPUT,
            patch_path="patch.diff",
            branch="efe-feedback/test-fork",
        )
        root = make_project(self.base, name="submit-fork", data=data, patch=GENERIC_PATCH)
        proc = run_tool(
            root,
            "--authorized-submit",
            "--human-confirmed",
            "--upstream-checkout",
            str(work),
            "--gh-bin",
            str(fake),
            "--json",
            env_extra={
                "FAKE_GH_LOG": str(log),
                "FAKE_GH_PERMISSION": "READ",
                "FAKE_GH_LOGIN": "test-contributor",
                "FAKE_GH_PR_URL": "https://github.com/pjki100/engineeringfence/pull/88",
            },
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary["status"], "pr_opened")
        self.assertEqual(summary["upstream_access"], "fork")
        self.assertEqual(summary["pr_url"], "https://github.com/pjki100/engineeringfence/pull/88")
        pkg = json.loads((root / "efe-output" / "feedback" / "feedback.json").read_text(encoding="utf-8"))
        sub = pkg["submission"]
        self.assertEqual(sub["upstream_access"], "fork")
        self.assertEqual(sub["fork_repo"], "test-contributor/engineeringfence")
        self.assertTrue(sub["pr_submitted"])
        self.assertEqual(sub["merge_status"], "open")
        self.assertEqual(pkg["o10_patch"]["fork_repo"], "test-contributor/engineeringfence")
        calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertTrue(any(c[:2] == ["repo", "fork"] for c in calls))
        self.assertTrue(any(c[:2] == ["api", "user"] for c in calls))
        pr_call = next(c for c in calls if c[:2] == ["pr", "create"])
        self.assertIn("test-contributor:efe-feedback/test-fork", pr_call)
        self.assertEqual(git(["--git-dir", str(bare), "rev-parse", "main"]).stdout.strip(), main_sha)
        self.assertNotEqual(
            git(["--git-dir", str(bare), "rev-parse", "efe-feedback/test-fork"]).returncode,
            0,
        )
        self.assertEqual(
            git(["--git-dir", str(fork_bare), "rev-parse", "efe-feedback/test-fork"]).returncode,
            0,
        )

    def test_authorized_submit_without_patch_blocks_without_gh(self):
        fake = self._fake_gh()
        log = self.base / "gh-nopatch.log"
        root = make_project(self.base, name="nopatch-submit", data=GENERIC_INPUT)
        proc = run_tool(
            root,
            "--authorized-submit",
            "--human-confirmed",
            "--gh-bin",
            str(fake),
            "--json",
            env_extra={"FAKE_GH_LOG": str(log)},
        )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["status"], "submission_blocked")
        self.assertFalse(data["pr_submitted"])
        self.assertFalse(log.exists())
        pkg = json.loads((root / "efe-output" / "feedback" / "feedback.json").read_text(encoding="utf-8"))
        self.assertFalse(pkg["submission"]["gh_called"])
        self.assertFalse(pkg["submission"]["pr_submitted"])
        self.assertEqual(pkg["submission"]["merge_status"], "not_submitted")

    def test_out_dir_escape_rejected(self):
        root = make_project(self.base, name="out-escape", data=GENERIC_INPUT)
        proc = run_tool(root, "--out", ".." + "/outside")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("--out", proc.stderr)


if __name__ == "__main__":
    unittest.main()
