#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unified profile entry for Engineering Fence (Python standard library only).

Reads a project manifest that explicitly declares applicable profiles and
optional per-profile relative roots (profile_roots), runs only trusted profile
modules under <tool-root>/profiles/<name>/check.py, and optionally runs the
material-only gate tools/fence_gate.py.

Safety boundaries:
- Never executes commands or scripts from the target project.
- The tool root and the scanned target root must be separate (neither may
  contain the other).
- Profile names are a fixed whitelist: backend, pc, miniapp, performance,
  api_latency, delivery, ui_compare, flow_verify.
- Each selected profile directory must contain check.py, test_check.py and
  README.md; check.py is invoked as:
      python check.py --root <profile-root> --json
- Read-only and offline; no network access is performed by this runner.

Exit codes:
  0  pass: all selected profiles pass and the material gate (if configured) passes
  1  fail: selected profile fail / empty scan / declaration-result contradiction /
     invalid output, or material gate rejected/closed
  2  error: input/config/security error, missing trusted profile package,
     missing profile root, or material gate input error
  3  not_applicable: no applicable profiles declared, or a selected profile
     returned not_applicable
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

PROFILE_WHITELIST = ("backend", "pc", "miniapp", "performance", "api_latency", "delivery", "ui_compare", "flow_verify")
PROFILE_STATUS_EXIT = {"pass": 0, "fail": 1, "error": 2, "not_applicable": 3}
EXIT_STATUS = {0: "pass", 1: "fail", 2: "error", 3: "not_applicable"}
PROFILE_FILES = ("check.py", "test_check.py", "README.md")
MANIFEST_KEYS = {"schema_version", "profiles", "profile_roots", "decision", "expected_head", "require_acceptance", "notes"}
TOOL_ROOT = Path(__file__).resolve().parent.parent
PROFILES_ROOT = TOOL_ROOT / "profiles"
GATE_TOOL = TOOL_ROOT / "tools" / "fence_gate.py"
DEFAULT_TIMEOUT = 120


class RunnerError(Exception):
    def __init__(self, code: str, message: str, path: Optional[str] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.path = path


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def normalize_rel_path(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("路径必须为字符串")
    s = value.strip()
    if not s:
        raise ValueError("路径为空")
    if any(ch in s for ch in ("\x00", "\n", "\r")):
        raise ValueError("路径含非法字符")
    if s.startswith("\\\\") or s.startswith("//"):
        raise ValueError("不允许 UNC/绝对路径")
    if re.match(r"^[A-Za-z]:", s):
        raise ValueError("不允许盘符路径")
    s = s.replace("\\", "/")
    if s.startswith("/"):
        raise ValueError("不允许绝对路径")
    parts: List[str] = []
    for part in s.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ValueError("路径越界（含 ..）")
        parts.append(part)
    if not parts:
        raise ValueError("路径为空")
    return "/".join(parts)


def normalize_profile_root(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("路径必须为字符串")
    s = value.strip()
    if not s:
        raise ValueError("路径为空")
    if s in (".", "./"):
        return "."
    return normalize_rel_path(s)


def resolve_target_root(arg: str) -> Path:
    root = Path(arg).resolve(strict=False)
    if not root.is_dir():
        raise RunnerError("E_INPUT", "--root 不是目录: %s" % root)
    return root


def resolve_manifest_path(root: Path, arg: str) -> Path:
    raw = Path(arg)
    cand = raw.resolve(strict=False) if raw.is_absolute() else (root / raw).resolve(strict=False)
    if not is_within(cand, root):
        raise RunnerError("E_PATH_ESCAPE", "manifest 路径越界: %s" % arg)
    if not cand.is_file():
        raise RunnerError("E_MANIFEST", "manifest 文件不存在: %s" % arg)
    return cand


def check_separation(tool_root: Path, target_root: Path) -> None:
    if is_within(target_root, tool_root) or is_within(tool_root, target_root):
        raise RunnerError(
            "E_SEPARATION",
            "工具自身与被扫根必须分离（不得互相包含）: tool=%s target=%s" % (tool_root, target_root),
        )


def resolve_profile_roots(
    target_root: Path, selected: Sequence[str], manifest_roots: Dict[str, str]
) -> Dict[str, Path]:
    resolved: Dict[str, Path] = {}
    for name in selected:
        rel = manifest_roots.get(name, ".")
        cand = target_root if rel == "." else (target_root / rel).resolve(strict=False)
        if not is_within(cand, target_root):
            raise RunnerError("E_PATH_ESCAPE", "profile %s 的 root 越界: %s" % (name, rel))
        if not cand.is_dir():
            raise RunnerError("E_PROFILE_ROOT", "profile %s 的 root 不存在或不是目录: %s" % (name, rel))
        check_separation(TOOL_ROOT, cand)
        resolved[name] = cand
    return resolved


def load_manifest(path: Path) -> Dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise RunnerError("E_MANIFEST", "无法读取 manifest: %s" % exc, str(path))
    try:
        data = json.loads(raw)
    except Exception as exc:
        raise RunnerError("E_MANIFEST", "manifest JSON 解析失败: %s" % exc, str(path))
    if not isinstance(data, dict):
        raise RunnerError("E_MANIFEST", "manifest 顶层必须是对象", str(path))
    unknown = set(data.keys()) - MANIFEST_KEYS
    if unknown:
        raise RunnerError("E_MANIFEST", "manifest 含未知字段: %s" % ", ".join(sorted(unknown)), str(path))
    if type(data.get("schema_version")) is not int or data.get("schema_version") != 1:
        raise RunnerError("E_MANIFEST", "manifest.schema_version 必须为整数 1", str(path))
    profiles = data.get("profiles")
    if not isinstance(profiles, list):
        raise RunnerError("E_MANIFEST", "manifest.profiles 必须是数组", str(path))
    seen = set()
    clean_profiles: List[str] = []
    for i, item in enumerate(profiles):
        if not isinstance(item, str) or not item.strip():
            raise RunnerError("E_MANIFEST", "manifest.profiles[%d] 必须是非空字符串" % i, str(path))
        name = item.strip()
        if name not in PROFILE_WHITELIST:
            raise RunnerError(
                "E_PROFILE_UNKNOWN",
                "manifest.profiles[%d] 不在可信白名单 %s 中: %r" % (i, "/".join(PROFILE_WHITELIST), name),
                str(path),
            )
        if name in seen:
            raise RunnerError("E_MANIFEST", "manifest.profiles 重复项: %s" % name, str(path))
        seen.add(name)
        clean_profiles.append(name)
    raw_roots = data.get("profile_roots", {})
    if not isinstance(raw_roots, dict):
        raise RunnerError("E_MANIFEST", "manifest.profile_roots 必须是对象", str(path))
    clean_roots: Dict[str, str] = {}
    for key, value in raw_roots.items():
        if not isinstance(key, str) or key not in PROFILE_WHITELIST:
            raise RunnerError("E_MANIFEST", "manifest.profile_roots 含未知 profile: %r" % (key,), str(path))
        if key not in seen:
            raise RunnerError("E_MANIFEST", "manifest.profile_roots 含未选中 profile: %s" % key, str(path))
        if not isinstance(value, str) or not value.strip():
            raise RunnerError("E_MANIFEST", "manifest.profile_roots.%s 必须是非空相对路径" % key, str(path))
        try:
            clean_roots[key] = normalize_profile_root(value)
        except ValueError as exc:
            raise RunnerError("E_PATH_ESCAPE", "manifest.profile_roots.%s 无效: %s" % (key, exc), str(path))
    data["profile_roots"] = clean_roots
    for key in ("decision", "expected_head", "notes"):
        if key in data and not isinstance(data.get(key), str):
            raise RunnerError("E_MANIFEST", "manifest.%s 必须是字符串" % key, str(path))
    if "require_acceptance" in data and not isinstance(data.get("require_acceptance"), bool):
        raise RunnerError("E_MANIFEST", "manifest.require_acceptance 必须是布尔值", str(path))
    if "decision" in data and not data["decision"].strip():
        raise RunnerError("E_MANIFEST", "manifest.decision 不能为空字符串", str(path))
    if "expected_head" in data and not data["expected_head"].strip():
        raise RunnerError("E_MANIFEST", "manifest.expected_head 不能为空字符串", str(path))
    data["profiles"] = clean_profiles
    return data


def sanitized_env() -> Dict[str, str]:
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP"):
        env.pop(key, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    return env


def validate_finding(raw: Any, index: int) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    errors: List[str] = []
    if not isinstance(raw, dict):
        return None, ["findings[%d] 必须是对象" % index]
    rule = raw.get("rule")
    path = raw.get("path")
    line = raw.get("line")
    message = raw.get("message")
    if not isinstance(rule, str) or not rule.strip():
        errors.append("findings[%d].rule 必须是非空字符串" % index)
    if not isinstance(path, str) or not path.strip():
        errors.append("findings[%d].path 必须是非空相对路径" % index)
    else:
        try:
            path = normalize_rel_path(path)
        except ValueError as exc:
            errors.append("findings[%d].path 无效: %s" % (index, exc))
    if not isinstance(line, int) or isinstance(line, bool) or line < 0:
        errors.append("findings[%d].line 必须是非负整数" % index)
    if not isinstance(message, str) or not message.strip():
        errors.append("findings[%d].message 必须是非空修复建议" % index)
    if errors:
        return None, errors
    return {
        "rule": rule.strip(),
        "path": path,
        "line": line,
        "message": message.strip(),
    }, []


def run_profile(
    name: str, profile_root: Path, target_root: Path, timeout: int, require_acceptance: bool = False
) -> Dict[str, Any]:
    root_label = "." if profile_root == target_root else profile_root.relative_to(target_root).as_posix()
    profile_dir = (PROFILES_ROOT / name).resolve(strict=False)
    if not is_within(profile_dir, PROFILES_ROOT) or not profile_dir.is_dir():
        raise RunnerError(
            "E_PROFILE_PACKAGE",
            "缺少可信 profile 包目录: profiles/%s（需含 %s）" % (name, " / ".join(PROFILE_FILES)),
        )
    for fname in PROFILE_FILES:
        fp = (profile_dir / fname).resolve(strict=False)
        if not is_within(fp, profile_dir) or not fp.is_file():
            raise RunnerError(
                "E_PROFILE_PACKAGE",
                "profile %s 缺少可信文件: profiles/%s/%s" % (name, name, fname),
            )
    check_py = (profile_dir / "check.py").resolve(strict=False)
    cmd = [sys.executable, str(check_py), "--root", str(profile_root), "--json"]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(profile_dir),
            env=sanitized_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {
            "profile": name,
            "root": root_label,
            "status": "error",
            "exit_code": 2,
            "checked": 0,
            "findings": [],
            "consistent": False,
            "errors": ["profile %s 执行超时（>%ds）" % (name, timeout)],
            "acceptance_ok": None,
            "acceptance_status": "not_reported",
            "acceptance_errors": [],
        }
    except OSError as exc:
        return {
            "profile": name,
            "root": root_label,
            "status": "error",
            "exit_code": 2,
            "checked": 0,
            "findings": [],
            "consistent": False,
            "errors": ["profile %s 无法启动: %s" % (name, exc)],
            "acceptance_ok": None,
            "acceptance_status": "not_reported",
            "acceptance_errors": [],
        }

    errors: List[str] = []
    try:
        obj = json.loads(proc.stdout)
    except Exception as exc:
        return {
            "profile": name,
            "root": root_label,
            "status": "error",
            "exit_code": proc.returncode if proc.returncode in (0, 1, 2, 3) else 2,
            "checked": 0,
            "findings": [],
            "consistent": False,
            "errors": ["profile %s stdout 不是有效 JSON: %s" % (name, exc)],
            "acceptance_ok": None,
            "acceptance_status": "not_reported",
            "acceptance_errors": [],
        }
    if not isinstance(obj, dict):
        return {
            "profile": name,
            "root": root_label,
            "status": "error",
            "exit_code": proc.returncode if proc.returncode in (0, 1, 2, 3) else 2,
            "checked": 0,
            "findings": [],
            "consistent": False,
            "errors": ["profile %s 输出顶层必须是对象" % name],
            "acceptance_ok": None,
            "acceptance_status": "not_reported",
            "acceptance_errors": [],
        }

    declared_profile = obj.get("profile")
    status = obj.get("status")
    checked = obj.get("checked")
    findings_raw = obj.get("findings")
    if not isinstance(declared_profile, str) or declared_profile != name:
        errors.append("profile 字段应为 %r，实际为 %r" % (name, declared_profile))
    if not isinstance(status, str) or status not in PROFILE_STATUS_EXIT:
        errors.append("status 必须为 pass/fail/error/not_applicable，实际为 %r" % (status,))
        status = "error"
    if not isinstance(checked, int) or isinstance(checked, bool) or checked < 0:
        errors.append("checked 必须是非负整数，实际为 %r" % (checked,))
        checked = 0
    findings: List[Dict[str, Any]] = []
    if not isinstance(findings_raw, list):
        errors.append("findings 必须是数组")
    else:
        for i, item in enumerate(findings_raw):
            finding, ferrs = validate_finding(item, i)
            if ferrs:
                errors.extend(ferrs)
            elif finding is not None:
                findings.append(finding)

    if proc.returncode not in (0, 1, 2, 3):
        errors.append("退出码必须在 0–3，实际为 %d" % proc.returncode)
    elif status in PROFILE_STATUS_EXIT and proc.returncode != PROFILE_STATUS_EXIT[status]:
        errors.append(
            "退出码 %d 与 status=%s 不一致（应为 %d）"
            % (proc.returncode, status, PROFILE_STATUS_EXIT[status])
        )
    if status == "pass":
        if checked == 0:
            errors.append("空扫：status=pass 但 checked=0")
        if findings:
            errors.append("声明与结果矛盾：status=pass 但 findings 非空")
    elif status == "fail":
        if checked == 0:
            errors.append("空扫：status=fail 但 checked=0")
        if not findings:
            errors.append("声明与结果矛盾：status=fail 但 findings 为空")
    elif status == "not_applicable":
        if findings:
            errors.append("声明与结果矛盾：status=not_applicable 但 findings 非空")

    has_conclusion = ("actual_conclusion" in obj) or ("expected_conclusion" in obj) or name == "performance"
    acceptance_ok: Optional[bool] = None
    acceptance_status = "not_reported"
    acceptance_errors: List[str] = []
    if has_conclusion:
        actual = obj.get("actual_conclusion")
        expected = obj.get("expected_conclusion")
        if actual is not None and not isinstance(actual, str):
            errors.append("actual_conclusion 必须是字符串")
        if expected is not None and not isinstance(expected, str):
            errors.append("expected_conclusion 必须是字符串")
        if actual == "pass" and expected == "pass":
            acceptance_ok = True
            acceptance_status = "accepted"
        elif actual == "baseline_established":
            acceptance_ok = False
            acceptance_status = "baseline_only"
        elif actual is None:
            acceptance_ok = False
            acceptance_status = "missing"
        else:
            acceptance_ok = False
            acceptance_status = "not_accepted"
        if require_acceptance and not acceptance_ok:
            if acceptance_status == "baseline_only":
                acceptance_errors.append(
                    "require_acceptance=true 但 actual_conclusion=baseline_established（仅建立基线，不是验收通过）"
                )
            elif acceptance_status == "missing":
                acceptance_errors.append(
                    "require_acceptance=true 但缺少 actual_conclusion/expected_conclusion，无法证明 acceptance 预算与达标结果"
                )
            else:
                acceptance_errors.append(
                    "require_acceptance=true 但 actual_conclusion=%r / expected_conclusion=%r，不是 acceptance 达标通过"
                    % (actual, expected)
                )

    return {
        "profile": name,
        "root": root_label,
        "status": status,
        "exit_code": proc.returncode,
        "checked": checked,
        "findings": findings,
        "consistent": not errors,
        "errors": errors,
        "acceptance_ok": acceptance_ok,
        "acceptance_status": acceptance_status,
        "acceptance_errors": acceptance_errors,
    }


def run_gate(target_root: Path, decision: str, expected_head: Optional[str], timeout: int) -> Dict[str, Any]:
    if not GATE_TOOL.is_file():
        raise RunnerError("E_GATE_PACKAGE", "缺少可信材料门工具: tools/fence_gate.py")
    cmd = [sys.executable, str(GATE_TOOL), "--root", str(target_root), "--decision", decision, "--json"]
    if expected_head:
        cmd += ["--expected-head", expected_head]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(TOOL_ROOT),
            env=sanitized_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {
            "status": "error",
            "exit_code": 2,
            "gate_pass": None,
            "errors": [{"code": "E_GATE_TIMEOUT", "message": "材料门执行超时（>%ds）" % timeout}],
            "warnings": [],
            "decision": decision,
        }
    except OSError as exc:
        return {
            "status": "error",
            "exit_code": 2,
            "gate_pass": None,
            "errors": [{"code": "E_GATE_EXEC", "message": "材料门无法启动: %s" % exc}],
            "warnings": [],
            "decision": decision,
        }
    try:
        data = json.loads(proc.stdout)
    except Exception as exc:
        return {
            "status": "error",
            "exit_code": 2,
            "gate_pass": None,
            "errors": [{"code": "E_GATE_OUTPUT", "message": "材料门 stdout 不是有效 JSON: %s" % exc}],
            "warnings": [],
            "decision": decision,
        }
    if not isinstance(data, dict):
        return {
            "status": "error",
            "exit_code": 2,
            "gate_pass": None,
            "errors": [{"code": "E_GATE_OUTPUT", "message": "材料门输出顶层必须是对象"}],
            "warnings": [],
            "decision": decision,
        }
    code = proc.returncode
    if code == 0:
        gate_status = "pass"
    elif code == 1:
        gate_status = "fail"
    elif code == 2:
        gate_status = "error"
    elif code == 3:
        gate_status = "closed"
    else:
        gate_status = "error"
        code = 2
    return {
        "status": gate_status,
        "exit_code": code,
        "gate_pass": data.get("gate_pass"),
        "review_stage": data.get("review_stage"),
        "business_acceptance": data.get("business_acceptance", "not_determined"),
        "errors": data.get("errors", []),
        "warnings": data.get("warnings", []),
        "decision": decision,
        **({"expected_head": expected_head} if expected_head else {}),
    }


def overall_exit(
    profile_results: Sequence[Dict[str, Any]],
    gate: Dict[str, Any],
    selected: Sequence[str],
    require_acceptance: bool = False,
    acceptance_satisfied: bool = False,
) -> int:
    if any(r.get("status") == "fail" for r in profile_results):
        return 1
    if any(r.get("status") == "error" for r in profile_results):
        return 2
    if any(not r.get("consistent", True) for r in profile_results):
        return 1
    if gate.get("status") in ("fail", "closed"):
        return 1
    if gate.get("status") == "error":
        return 2
    if require_acceptance and not acceptance_satisfied:
        return 1
    if any(r.get("status") == "not_applicable" for r in profile_results):
        return 3
    if not selected:
        return 3
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="fence_profiles.py",
        description="Engineering Fence unified profile entry (stdlib only; never executes target project scripts).",
    )
    p.add_argument("--root", default=".", help="target project root (default: .); must be separate from tool root")
    p.add_argument("--manifest", default="fence-profiles.json", help="project manifest path inside --root (default: fence-profiles.json)")
    p.add_argument("--decision", default=None, help="optional material gate decision JSON path (overrides manifest.decision)")
    p.add_argument("--expected-head", default=None, help="optional expected tested head SHA for material gate (overrides manifest.expected_head)")
    p.add_argument("--require-acceptance", action="store_true", dest="require_acceptance", help="force formal acceptance mode (overrides manifest.require_acceptance; cannot be downgraded by omitting it)")
    p.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="per-profile/gate timeout seconds (default: %d)" % DEFAULT_TIMEOUT)
    p.add_argument("--json", action="store_true", dest="json_output", help="print machine-readable JSON")
    return p


def emit(payload: Dict[str, Any], json_output: bool) -> None:
    if json_output:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    print("结论: %s" % payload.get("status", "error").upper())
    print("scope: %s" % payload.get("scope", "unknown"))
    print("selected: %s" % (", ".join(payload.get("selected", [])) or "(none)"))
    for r in payload.get("profiles", []):
        print(
            "- profile %s (root=%s): %s (checked=%s, findings=%d, consistent=%s)"
            % (
                r.get("profile"),
                r.get("root", "."),
                r.get("status"),
                r.get("checked"),
                len(r.get("findings", [])),
                str(r.get("consistent", True)).lower(),
            )
        )
        for err in r.get("errors", []):
            print("  - %s" % err)
    gate = payload.get("gate", {})
    print("gate: %s" % gate.get("status", "not_checked"))
    for err in gate.get("errors", []):
        if isinstance(err, dict):
            print("  - [%s] %s" % (err.get("code", "E_GATE"), err.get("message", "")))
        else:
            print("  - %s" % err)
    print("acceptance_required: %s" % str(bool(payload.get("acceptance_required", False))).lower())
    print("acceptance_satisfied: %s" % str(bool(payload.get("acceptance_satisfied", False))).lower())
    print("api_latency: required=%s satisfied=%s" % (
        str(bool(payload.get("api_latency_required", False))).lower(),
        str(bool(payload.get("api_latency_satisfied", False))).lower(),
    ))
    print("delivery: required=%s satisfied=%s" % (
        str(bool(payload.get("delivery_required", False))).lower(),
        str(bool(payload.get("delivery_satisfied", False))).lower(),
    ))
    print("production_acceptance: %s" % payload.get("production_acceptance", "not_determined"))
    for err in payload.get("errors", []):
        if isinstance(err, dict):
            print("- [%s] %s" % (err.get("code", "E_ERROR"), err.get("message", "")))
        else:
            print("- %s" % err)
    for warning in payload.get("warnings", []):
        print("warning: %s" % warning)


def error_payload(
    *,
    root: str,
    manifest: str,
    code: str,
    message: str,
    path: Optional[str] = None,
    json_output: bool,
    selected: Optional[Sequence[str]] = None,
    profile_roots: Optional[Dict[str, str]] = None,
    profiles: Optional[Sequence[Dict[str, Any]]] = None,
    gate: Optional[Dict[str, Any]] = None,
    scope: str = "unknown",
    warnings: Optional[Sequence[str]] = None,
    declaration_consistent: bool = False,
) -> int:
    payload = {
        "schema_version": 1,
        "entry": "fence_profiles",
        "root": root,
        "manifest": manifest,
        "selected": list(selected or []),
        "profile_roots": dict(profile_roots or {}),
        "profiles": list(profiles or []),
        "gate": gate or {"status": "not_checked", "exit_code": None, "errors": [], "warnings": []},
        "declaration_consistent": declaration_consistent,
        "status": "error",
        "exit_code": 2,
        "production_acceptance": "not_determined",
        "scope": scope,
        "acceptance_required": False,
        "acceptance_satisfied": False,
        "api_latency_required": False,
        "api_latency_satisfied": False,
        "delivery_required": False,
        "delivery_satisfied": False,
        "errors": [{"code": code, "message": message, **({"path": path} if path else {})}],
        "warnings": list(warnings or []),
    }
    emit(payload, json_output)
    return 2


def main(argv: Optional[Sequence[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        return error_payload(
            root=args.root,
            manifest=args.manifest,
            code="E_INPUT",
            message="--timeout 必须为正整数",
            json_output=args.json_output,
        )
    try:
        target_root = resolve_target_root(args.root)
        check_separation(TOOL_ROOT, target_root)
        manifest_path = resolve_manifest_path(target_root, args.manifest)
        manifest = load_manifest(manifest_path)
        manifest_rel = manifest_path.relative_to(target_root).as_posix()
        selected = list(manifest.get("profiles", []))
        manifest_roots = manifest.get("profile_roots", {})
        profile_roots_rel = {name: manifest_roots.get(name, ".") for name in selected}
        warnings: List[str] = []
        manifest_require_acceptance = bool(manifest.get("require_acceptance", False))
        acceptance_required = manifest_require_acceptance or bool(args.require_acceptance)
        if args.require_acceptance and not manifest_require_acceptance:
            if "require_acceptance" in manifest:
                warnings.append("manifest.require_acceptance=false 被 --require-acceptance 覆盖为正式验收")
            else:
                warnings.append("manifest 未设置 require_acceptance，按 --require-acceptance 启用正式验收")
        decision = args.decision if args.decision is not None else manifest.get("decision")
        expected_head = args.expected_head if args.expected_head is not None else manifest.get("expected_head")
        if args.decision is not None and manifest.get("decision") and args.decision != manifest.get("decision"):
            warnings.append("manifest.decision 被 --decision 覆盖")
        if args.expected_head is not None and manifest.get("expected_head") and args.expected_head != manifest.get("expected_head"):
            warnings.append("manifest.expected_head 被 --expected-head 覆盖")
        if expected_head and not decision:
            raise RunnerError("E_INPUT", "提供 expected_head 需要同时提供 decision（manifest 或 --decision）")
        if not selected:
            warnings.append("manifest.profiles 为空，未执行任何必跑 profile；不能记为通过")
        if not decision:
            warnings.append("未配置 decision，仅执行 profile 检查，未校验材料门；不能据此声称材料门通过")

        profile_results: List[Dict[str, Any]] = []
        gate: Dict[str, Any] = {"status": "not_checked", "exit_code": None, "errors": [], "warnings": []}
        scope = "profiles_and_material_gate" if decision else "profiles_only"
        try:
            resolved_roots = resolve_profile_roots(target_root, selected, manifest_roots)
            for name in selected:
                profile_results.append(
                    run_profile(name, resolved_roots[name], target_root, args.timeout, acceptance_required)
                )
            if decision:
                gate = run_gate(target_root, decision, expected_head, args.timeout)
        except RunnerError as exc:
            return error_payload(
                root=str(target_root),
                manifest=manifest_rel,
                code=exc.code,
                message=exc.message,
                path=exc.path,
                json_output=args.json_output,
                selected=selected,
                profile_roots=profile_roots_rel,
                profiles=profile_results,
                gate=gate,
                scope=scope,
                warnings=warnings,
                declaration_consistent=False,
            )

        conclusion_results = [r for r in profile_results if r.get("acceptance_status") != "not_reported"]
        base_acceptance_satisfied = bool(conclusion_results) and all(r.get("acceptance_ok") is True for r in conclusion_results)
        api_latency_required = acceptance_required and "backend" in selected
        delivery_required = acceptance_required
        api_latency_result = next((r for r in profile_results if r.get("profile") == "api_latency"), None)
        delivery_result = next((r for r in profile_results if r.get("profile") == "delivery"), None)
        api_latency_ok = (not api_latency_required) or (
            api_latency_result is not None
            and api_latency_result.get("status") == "pass"
            and api_latency_result.get("consistent", True)
            and api_latency_result.get("acceptance_ok") is True
        )
        delivery_ok = (not delivery_required) or (
            delivery_result is not None
            and delivery_result.get("status") == "pass"
            and delivery_result.get("consistent", True)
            and delivery_result.get("acceptance_ok") is True
        )
        api_latency_satisfied = bool(api_latency_required and api_latency_ok)
        delivery_satisfied = bool(delivery_required and delivery_ok)
        acceptance_satisfied = bool(
            acceptance_required and base_acceptance_satisfied and api_latency_ok and delivery_ok
        )
        errors: List[Dict[str, Any]] = []
        for r in profile_results:
            for err in r.get("errors", []):
                errors.append({"code": "E_PROFILE_RESULT", "message": "profile %s: %s" % (r.get("profile"), err)})
        if acceptance_required:
            if not selected:
                errors.append({"code": "E_ACCEPTANCE_REQUIRED", "message": "require_acceptance=true 但未选择任何 profile"})
            elif not any(r.get("acceptance_ok") is True for r in profile_results):
                errors.append({
                    "code": "E_ACCEPTANCE_REQUIRED",
                    "message": "require_acceptance=true 但没有 profile 提供 acceptance 预算与达标结果（actual_conclusion=pass）",
                })
            if api_latency_required and not api_latency_satisfied:
                if api_latency_result is None:
                    errors.append({
                        "code": "E_API_LATENCY_REQUIRED",
                        "message": "require_acceptance=true 且选择 backend 时必须同时选择并通过 api_latency（API-3S / 适用性能方案优先）；不得因未配置或只交分位数/baseline 放行",
                    })
                else:
                    errors.append({
                        "code": "E_API_LATENCY_REQUIRED",
                        "message": "require_acceptance=true 且选择 backend 时 api_latency 必须通过（当前 status=%s, acceptance_status=%s）；不得因未配置或只交分位数/baseline 放行"
                        % (api_latency_result.get("status"), api_latency_result.get("acceptance_status")),
                    })
            if delivery_required and not delivery_satisfied:
                if delivery_result is None:
                    errors.append({
                        "code": "E_DELIVERY_REQUIRED",
                        "message": "require_acceptance=true 时必须同时选择并通过 delivery（O01–O10 交付输出清单）；不能以漏项/空模板/自填 pass 绕过",
                    })
                else:
                    errors.append({
                        "code": "E_DELIVERY_REQUIRED",
                        "message": "require_acceptance=true 时 delivery 必须通过（当前 status=%s, acceptance_status=%s）；O01–O10 不得漏项或自填 pass"
                        % (delivery_result.get("status"), delivery_result.get("acceptance_status")),
                    })
            for r in profile_results:
                for err in r.get("acceptance_errors", []):
                    errors.append({"code": "E_ACCEPTANCE_REQUIRED", "message": "profile %s: %s" % (r.get("profile"), err)})
        else:
            warnings.append("未开启 require_acceptance：仅执行预检，acceptance_satisfied=false；正式验收必须设置 require_acceptance=true 或使用 --require-acceptance，并同时选择并通过 delivery（选择 backend 时还需 api_latency）")
            for r in profile_results:
                if r.get("acceptance_status") == "baseline_only":
                    warnings.append("profile %s 仅建立基线（actual_conclusion=baseline_established），不是验收通过" % r.get("profile"))
                elif r.get("acceptance_status") == "missing":
                    warnings.append("profile %s 缺少 actual_conclusion，无法判断是否验收通过" % r.get("profile"))
                elif r.get("profile") == "delivery" and r.get("acceptance_status") == "not_accepted":
                    warnings.append("profile delivery 未达到验收通过（如 stage_only 或存在缺口）；阶段报告不能当作完整验收")
            if "backend" in selected:
                warnings.append("profile backend 在 require_acceptance=false 下仅执行代码静态预检，属于非接口验收；正式接口验收需 require_acceptance=true 且同时选择并通过 api_latency")
        for r in profile_results:
            if r.get("profile") == "miniapp" and r.get("status") == "pass":
                warnings.append("profile miniapp 仅适用 uni-app→mp-weixin 静态检查；未提供 --dist 时开发目录估算不能当作真实发布包体积")
        if gate.get("status") in ("fail", "closed", "error"):
            errors.append({
                "code": "E_GATE",
                "message": "材料门状态: %s (exit %s)" % (gate.get("status"), gate.get("exit_code")),
            })
        exit_code = overall_exit(profile_results, gate, selected, acceptance_required, acceptance_satisfied)
        status = EXIT_STATUS[exit_code]
        declaration_consistent = all(r.get("consistent", True) for r in profile_results)
        payload = {
            "schema_version": 1,
            "entry": "fence_profiles",
            "root": str(target_root),
            "manifest": manifest_rel,
            "selected": selected,
            "profile_roots": profile_roots_rel,
            "profiles": profile_results,
            "gate": gate,
            "declaration_consistent": declaration_consistent,
            "status": status,
            "exit_code": exit_code,
            "production_acceptance": "not_determined",
            "scope": scope,
            "acceptance_required": acceptance_required,
            "acceptance_satisfied": acceptance_satisfied,
            "api_latency_required": api_latency_required,
            "api_latency_satisfied": api_latency_satisfied,
            "delivery_required": delivery_required,
            "delivery_satisfied": delivery_satisfied,
            "errors": errors,
            "warnings": warnings,
        }
        emit(payload, args.json_output)
        return exit_code
    except RunnerError as exc:
        return error_payload(
            root=str(Path(args.root).resolve(strict=False)),
            manifest=args.manifest,
            code=exc.code,
            message=exc.message,
            path=exc.path,
            json_output=args.json_output,
        )
    except Exception as exc:
        return error_payload(
            root=str(Path(args.root).resolve(strict=False)),
            manifest=args.manifest,
            code="E_INTERNAL",
            message="未预期异常: %s" % exc,
            json_output=args.json_output,
        )


if __name__ == "__main__":
    sys.exit(main())
