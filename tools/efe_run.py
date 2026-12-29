#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EFE default pipeline helper (Python standard library only).

Deterministic part of the ``$efe`` default workflow:
  detect project stack -> use/generate fence-profiles.json -> run trusted
  profile checks + unified runner -> write efe-output/ summary, results,
  raw profile outputs, delivery draft and quality-gate draft.

Safety boundaries:
- Only runs trusted scripts from this tool repository (tools/fence_profiles.py
  and profiles/<name>/check.py). It never executes target-project commands,
  scripts, package managers or browsers.
- Writes only inside <root>/<out> (default efe-output/).
- Never fabricates pass: quality-gate draft is pass=false; delivery draft is
  marked draft/not_run; production_acceptance is always not_determined.
- Automatic completion is not automatic approval; human review/approval is
  still required for acceptance, merge, release, credentials and external
  systems.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

TOOL_NAME = "efe_run"
TOOL_VERSION = "1.1.0"
TOOL_ROOT = Path(__file__).resolve().parent.parent
RUNNER = TOOL_ROOT / "tools" / "fence_profiles.py"
PREFLIGHT_TOOL = TOOL_ROOT / "tools" / "efe_preflight.py"
SOLUTION_TOOL = TOOL_ROOT / "tools" / "efe_solution_review.py"
PLAN_TOOL = TOOL_ROOT / "tools" / "efe_plan.py"
PROFILES_ROOT = TOOL_ROOT / "profiles"
PROFILE_ORDER = (
    "backend", "pc", "miniapp", "performance",
    "api_latency", "delivery", "ui_compare", "flow_verify",
)
SKIP_DIRS = {".git", "node_modules", "dist", "build", "efe-output", "verification", "results", "workers", "__pycache__"}


class EfeRunError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def sanitized_env() -> Dict[str, str]:
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP"):
        env.pop(key, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    return env


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve(strict=False).relative_to(parent.resolve(strict=False))
        return True
    except ValueError:
        return False


def normalize_out_arg(value: str) -> str:
    s = value.strip().replace("\\", "/")
    if not s or s.startswith("/") or re.match(r"^[A-Za-z]:", s) or s.startswith("//"):
        raise EfeRunError("E_OUT", "--out 必须是 --root 内的相对目录")
    parts = [p for p in s.split("/") if p not in ("", ".")]
    if not parts or ".." in parts:
        raise EfeRunError("E_OUT", "--out 必须是 --root 内的相对子目录（不允许 .. 或 .）")
    return "/".join(parts)


def top_dirs(root: Path) -> List[Path]:
    out: List[Path] = []
    try:
        entries = sorted(root.iterdir(), key=lambda p: p.name)
    except OSError:
        return out
    for p in entries:
        if p.is_dir() and p.name not in SKIP_DIRS and not p.name.startswith("."):
            out.append(p)
    return out


def candidate_dirs(root: Path) -> List[Path]:
    return [root] + top_dirs(root)


def has_vue_file(d: Path) -> bool:
    src = d / "src"
    if not src.is_dir():
        return False
    try:
        for p in src.rglob("*.vue"):
            if p.is_file():
                return True
    except OSError:
        return False
    return False


def detect_project(root: Path) -> Tuple[Dict[str, Optional[str]], Dict[str, Any]]:
    """Return (profile_roots, signals). Values are relative POSIX roots."""
    roots: Dict[str, Optional[str]] = {name: None for name in PROFILE_ORDER}
    signals: Dict[str, Any] = {}

    # miniapp: pages.json + manifest.json at dir or dir/src
    for d in candidate_dirs(root):
        if ((d / "pages.json").is_file() and (d / "manifest.json").is_file()) or (
            (d / "src" / "pages.json").is_file() and (d / "src" / "manifest.json").is_file()
        ):
            rel = "." if d == root else d.relative_to(root).as_posix()
            roots["miniapp"] = rel
            signals["miniapp"] = {"root": rel}
            break

    # backend: pom.xml or src/main/java
    for d in candidate_dirs(root):
        if (d / "pom.xml").is_file() or (d / "src" / "main" / "java").is_dir():
            rel = "." if d == root else d.relative_to(root).as_posix()
            roots["backend"] = rel
            signals["backend"] = {"root": rel, "pom": (d / "pom.xml").is_file()}
            break

    # pc: package.json + vue files (excluding miniapp roots)
    for d in candidate_dirs(root):
        rel = "." if d == root else d.relative_to(root).as_posix()
        if roots.get("miniapp") == rel:
            continue
        if (d / "package.json").is_file() and has_vue_file(d):
            roots["pc"] = rel
            signals["pc"] = {"root": rel}
            break

    # performance: <root>/performance/plan.json or budget.json
    for d in candidate_dirs(root):
        perf = d / "performance"
        if perf.is_dir() and ((perf / "plan.json").is_file() or (perf / "budget.json").is_file()):
            rel = "." if d == root else d.relative_to(root).as_posix()
            roots["performance"] = rel
            signals["performance"] = {"root": rel}
            break

    # api_latency: inventory/samples csv
    for d in candidate_dirs(root):
        if (d / "api-inventory.csv").is_file() or (d / "api-samples.csv").is_file():
            rel = "." if d == root else d.relative_to(root).as_posix()
            roots["api_latency"] = rel
            signals["api_latency"] = {"root": rel}
            break
    if roots["api_latency"] is None and roots["backend"] is not None:
        roots["api_latency"] = roots["backend"]
        signals["api_latency"] = {"root": roots["backend"], "inferred_from_backend": True}

    # delivery: delivery-outputs.json at dir
    for d in candidate_dirs(root):
        if (d / "delivery-outputs.json").is_file():
            rel = "." if d == root else d.relative_to(root).as_posix()
            roots["delivery"] = rel
            signals["delivery"] = {"root": rel}
            break

    # ui_compare / flow_verify: fixed manifest locations under root
    if (root / "ui-compare" / "manifest.json").is_file():
        roots["ui_compare"] = "."
        signals["ui_compare"] = {"manifest": "ui-compare/manifest.json"}
    if (root / "flow-verification" / "plan.json").is_file() or (
        root / "flow-verification" / "flow-evidence.json"
    ).is_file():
        roots["flow_verify"] = "."
        signals["flow_verify"] = {"manifest": "flow-verification/"}

    return roots, signals


def build_generated_manifest(roots: Dict[str, Optional[str]], require_acceptance: bool) -> Dict[str, Any]:
    selected = [name for name in PROFILE_ORDER if roots.get(name) is not None]
    if selected and "delivery" not in selected:
        roots = dict(roots)
        roots["delivery"] = "."
        selected = [name for name in PROFILE_ORDER if roots.get(name) is not None]
    return {
        "schema_version": 1,
        "profiles": selected,
        "profile_roots": {name: (roots.get(name) or ".") for name in selected},
        "require_acceptance": bool(require_acceptance),
        "notes": "Generated by tools/efe_run.py from detected project layout; review before formal acceptance.",
    }


def run_runner(
    root: Path,
    manifest: Path,
    require_acceptance: bool,
    decision: Optional[str],
    expected_head: Optional[str],
    timeout: int,
) -> Tuple[int, Dict[str, Any], str]:
    if not RUNNER.is_file():
        raise EfeRunError("E_TOOL", "缺少可信工具: tools/fence_profiles.py")
    cmd = [
        sys.executable, str(RUNNER),
        "--root", str(root),
        "--manifest", str(manifest),
        "--timeout", str(timeout),
        "--json",
    ]
    if require_acceptance:
        cmd.append("--require-acceptance")
    if decision:
        cmd += ["--decision", decision]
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
            timeout=max(timeout * 12, 180),
        )
    except subprocess.TimeoutExpired:
        return 2, {"status": "error", "errors": [{"code": "E_RUNNER_TIMEOUT", "message": "fence_profiles 执行超时"}]}, ""
    except OSError as exc:
        return 2, {"status": "error", "errors": [{"code": "E_RUNNER_EXEC", "message": str(exc)}]}, ""
    stderr = proc.stderr or ""
    try:
        data = json.loads(proc.stdout)
    except Exception as exc:
        return proc.returncode if proc.returncode in (0, 1, 2, 3) else 2, {
            "status": "error",
            "errors": [{"code": "E_RUNNER_OUTPUT", "message": "runner stdout 不是有效 JSON: %s" % exc}],
            "raw_stdout_head": (proc.stdout or "")[:500],
        }, stderr
    if not isinstance(data, dict):
        return 2, {"status": "error", "errors": [{"code": "E_RUNNER_OUTPUT", "message": "runner 输出顶层不是对象"}]}, stderr
    return proc.returncode, data, stderr


def run_helper_tool(script: Path, args: List[str], timeout: int = 180) -> Tuple[int, Dict[str, Any], str]:
    if not script.is_file():
        return 2, {"status": "error", "errors": [{"code": "E_TOOL", "message": "缺少可信工具: %s" % script.name}]}, ""
    try:
        proc = subprocess.run(
            [sys.executable, str(script)] + args,
            cwd=str(TOOL_ROOT),
            env=sanitized_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return 2, {"status": "error", "errors": [{"code": "E_TOOL_TIMEOUT", "message": "%s 执行超时" % script.name}]}, ""
    except OSError as exc:
        return 2, {"status": "error", "errors": [{"code": "E_TOOL_EXEC", "message": str(exc)}]}, ""
    stderr = proc.stderr or ""
    try:
        data = json.loads(proc.stdout)
        if not isinstance(data, dict):
            raise ValueError("顶层不是对象")
    except Exception as exc:
        return 2, {"status": "error", "errors": [{"code": "E_TOOL_OUTPUT", "message": "%s stdout 不是有效 JSON: %s" % (script.name, exc)}]}, stderr
    return proc.returncode, data, stderr


def make_preflight_summary(pf_exit: int, pf_data: Dict[str, Any], out_rel: str) -> Dict[str, Any]:
    outputs = {
        "markdown": (Path(out_rel) / "preflight.md").as_posix(),
        "json": (Path(out_rel) / "preflight.json").as_posix(),
    }
    if not isinstance(pf_data, dict) or pf_data.get("tool") != "efe_preflight":
        errs = pf_data.get("errors") if isinstance(pf_data, dict) else None
        return {
            "status": "error", "exit_code": pf_exit, "blocked": False, "degraded": False,
            "business_failure": False, "stack": [], "stack_source": "", "missing_required": [],
            "missing_optional": [], "platform_manual": [], "warnings": errs or ["preflight 未返回有效结果"],
            "next_actions": ["检查 tools/efe_preflight.py 是否可运行；工具检查失败不伪造 PASS"],
            "outputs": outputs,
        }
    s = pf_data.get("summary") if isinstance(pf_data.get("summary"), dict) else {}
    return {
        "status": pf_data.get("status") or s.get("status"),
        "exit_code": pf_exit,
        "blocked": (pf_data.get("status") == "blocked"),
        "degraded": (pf_data.get("status") == "degraded"),
        "business_failure": False,
        "stack": pf_data.get("stack") or [],
        "stack_source": pf_data.get("stack_source") or "",
        "missing_required": s.get("missing_required") or [],
        "missing_optional": s.get("missing_optional") or [],
        "platform_manual": s.get("platform_manual") or [],
        "warnings": s.get("warnings") or [],
        "next_actions": s.get("next_actions") or [],
        "outputs": outputs,
    }


def make_solution_summary(sol_exit: int, sol_data: Dict[str, Any], out_rel: str) -> Dict[str, Any]:
    outputs = {
        "markdown": (Path(out_rel) / "solution-review.md").as_posix(),
        "json": (Path(out_rel) / "solution-review.json").as_posix(),
        "draft": "",
    }
    if not isinstance(sol_data, dict) or sol_data.get("tool") != "efe_solution_review":
        errs = sol_data.get("errors") if isinstance(sol_data, dict) else None
        return {
            "source": "error", "solution_path": None, "draft_generated": False, "draft_path": "",
            "gate_status": "error", "conclusion_zh": "待补", "human_approved": False,
            "approved_by": "", "approval_source": "", "can_proceed_to_plan": False,
            "detected_profiles": [], "declared_profiles": [], "checklist": [],
            "findings": [{"code": "E_SOLUTION_TOOL", "severity": "high", "message": "; ".join(str(e) for e in (errs or ["solution review 未返回有效结果"]))}],
            "conflicts": [], "pending_questions": [], "next_action": "检查 tools/efe_solution_review.py 是否可运行；未通过门禁前不开始开发",
            "solution_sha256": "", "outputs": outputs,
        }
    draft_path = sol_data.get("draft_path") or ""
    if draft_path:
        outputs["draft"] = draft_path
    return {
        "source": sol_data.get("source"),
        "solution_path": sol_data.get("solution_path"),
        "draft_generated": bool(sol_data.get("draft_generated")),
        "draft_path": draft_path,
        "gate_status": sol_data.get("gate_status"),
        "conclusion_zh": sol_data.get("conclusion_zh"),
        "human_approved": bool(sol_data.get("human_approved")),
        "approved_by": sol_data.get("approved_by") or "",
        "approval_source": sol_data.get("approval_source") or "",
        "can_proceed_to_plan": bool(sol_data.get("can_proceed_to_plan")),
        "detected_profiles": sol_data.get("detected_profiles") or [],
        "declared_profiles": sol_data.get("declared_profiles") or [],
        "checklist": sol_data.get("checklist") or [],
        "findings": sol_data.get("findings") or [],
        "conflicts": sol_data.get("conflicts") or [],
        "pending_questions": sol_data.get("pending_questions") or [],
        "next_action": sol_data.get("next_action") or "",
        "solution_sha256": sol_data.get("solution_sha256") or "",
        "outputs": outputs,
    }


def make_plan_summary(plan_exit: int, plan_data: Dict[str, Any], out_rel: str) -> Dict[str, Any]:
    outputs = {
        "markdown": (Path(out_rel) / "worker-plan.md").as_posix(),
        "json": (Path(out_rel) / "worker-plan.json").as_posix(),
    }
    if not isinstance(plan_data, dict) or plan_data.get("tool") != "efe_plan":
        errs = plan_data.get("errors") if isinstance(plan_data, dict) else None
        return {
            "generated": False, "status": "error", "exit_code": plan_exit,
            "lanes_count": 0, "lanes": [], "waves": [], "suggested_max_parallel": 0,
            "auto_create_workers": False, "pending_inputs": [],
            "errors": errs or ["worker-plan 未返回有效结果"], "outputs": outputs,
        }
    lanes = plan_data.get("lanes") or []
    return {
        "generated": True,
        "status": plan_data.get("status"),
        "exit_code": plan_exit,
        "lanes_count": len(lanes),
        "lanes": [
            {"id": l.get("id"), "role": l.get("role"), "wave": l.get("wave"),
             "owns": l.get("owns") or [], "gates": l.get("gates") or []}
            for l in lanes if isinstance(l, dict)
        ],
        "waves": plan_data.get("waves") or [],
        "suggested_max_parallel": plan_data.get("suggested_max_parallel", 0),
        "auto_create_workers": False,
        "pending_inputs": plan_data.get("pending_inputs") or [],
        "parallelism": plan_data.get("parallelism") or {},
        "outputs": outputs,
    }


def run_raw_profile(name: str, profile_root: Path, timeout: int) -> Dict[str, Any]:
    check_py = PROFILES_ROOT / name / "check.py"
    if not check_py.is_file():
        return {"profile": name, "status": "error", "exit_code": 2, "checked": 0, "findings": [],
                "errors": ["缺少可信模块: profiles/%s/check.py" % name]}
    try:
        proc = subprocess.run(
            [sys.executable, str(check_py), "--root", str(profile_root), "--json"],
            cwd=str(PROFILES_ROOT / name),
            env=sanitized_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {"profile": name, "status": "error", "exit_code": 2, "checked": 0, "findings": [],
                "errors": ["profile %s 执行超时（>%ds）" % (name, timeout)]}
    except OSError as exc:
        return {"profile": name, "status": "error", "exit_code": 2, "checked": 0, "findings": [],
                "errors": ["profile %s 无法启动: %s" % (name, exc)]}
    try:
        obj = json.loads(proc.stdout)
        if not isinstance(obj, dict):
            raise ValueError("顶层不是对象")
    except Exception as exc:
        obj = {
            "profile": name, "status": "error", "exit_code": proc.returncode,
            "checked": 0, "findings": [],
            "errors": ["profile %s stdout 不是有效 JSON: %s" % (name, exc)],
        }
    obj["_exit_code"] = proc.returncode
    return obj


def collect_items(runner_data: Dict[str, Any], selected: List[str], signals: Dict[str, Any],
                  generated_manifest: bool, require_acceptance: bool, raw_runs: Dict[str, Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    blocked: List[Dict[str, Any]] = []
    pending: List[Dict[str, Any]] = []
    not_run: List[str] = []

    for err in runner_data.get("errors") or []:
        if isinstance(err, dict):
            blocked.append({"source": "runner", "code": err.get("code", "E_ERROR"), "message": err.get("message", "")})
        else:
            blocked.append({"source": "runner", "code": "E_ERROR", "message": str(err)})
    for prof in runner_data.get("profiles") or []:
        name = prof.get("profile")
        status = prof.get("status")
        if status != "pass":
            blocked.append({
                "source": "profile",
                "profile": name,
                "status": status,
                "exit_code": prof.get("exit_code"),
                "checked": prof.get("checked"),
                "errors": prof.get("errors") or [],
                "findings_count": len(prof.get("findings") or []),
                "findings": (prof.get("findings") or [])[:20],
            })

    if generated_manifest:
        pending.append({"item": "复核自动生成的 manifest", "reason": "efe-output/fence-profiles.json 由目录探测生成；确认适用 profile 与 profile_roots 后再作为正式验收依据"})
    if "ui_compare" not in selected:
        pending.append({"item": "UI 对比（O03）", "reason": "未发现 ui-compare/manifest.json；如需像素门禁，用 Ego/computer use 采集同状态截图并编写清单"})
    if "flow_verify" not in selected:
        pending.append({"item": "流程验证（O04）", "reason": "未发现 flow-verification/plan.json 或 flow-evidence.json；用执行器产出计划/结果/证据后复跑"})
    if "delivery" in selected:
        delivery = next((p for p in (runner_data.get("profiles") or []) if p.get("profile") == "delivery"), None)
        if delivery and delivery.get("status") != "pass":
            pending.append({"item": "O01–O10 交付输出", "reason": "delivery 未通过/缺失；按 docs/09 补齐 delivery-outputs.json 与真实证据（本工具只生成 draft，不填 pass）"})
    elif selected:
        pending.append({"item": "O01–O10 交付输出", "reason": "未发现 delivery-outputs.json；正式验收必须选择并通过 delivery"})
    api = next((p for p in (runner_data.get("profiles") or []) if p.get("profile") == "api_latency"), None)
    if api and api.get("status") != "pass":
        pending.append({"item": "接口测试与 API-3S（O02）", "reason": "补齐 api-inventory.csv / api-samples.csv / 适用性能方案或逐接口人类授权后复跑"})
    if signals.get("backend") and not signals.get("performance"):
        pending.append({"item": "性能测试（performance）", "reason": "未发现 performance/plan.json；如需性能验收，提供预算、计划、原始样本与结果"})

    pending.extend([
        {"item": "项目测试命令（由 Agent 在授权范围内执行）", "reason": "efe_run 不执行目标项目命令；需运行项目已有 typecheck / lint / 单测 / build / 浏览器回归等并留存证据"},
        {"item": "人工审核与验收", "reason": "8 条清单 + 独立视觉复审 + 人类验收；自动完成不等于自动审批"},
        {"item": "高风险动作审批", "reason": "凭据/TLS、全局变量、范围/基线变更、真实外部对接/设备、不可逆动作、合并/发布须人类确认"},
    ])
    if not require_acceptance:
        pending.append({"item": "正式验收开关", "reason": "如需正式验收，传 --require-acceptance 或在 manifest 设 require_acceptance=true（不能靠省略字段降级）"})

    not_run.extend([
        "目标项目的 typecheck / lint / 单元测试 / 构建 / 浏览器回归（由 Agent 在授权范围内执行，efe_run 不执行目标项目命令）",
        "真实接口联调、性能压测/发流量、真机/微信开发者工具验证（需要独立执行环境）",
        "合并与发布（需人类审批）",
    ])
    if not selected:
        not_run.append("未探测到适用 profile；请检查项目结构或提供 fence-profiles.json")
    return blocked, pending, not_run


def make_delivery_draft(selected: List[str], runner_data: Dict[str, Any], raw_runs: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    by_name = {p.get("profile"): p for p in (runner_data.get("profiles") or [])}
    def obs(name: str) -> Dict[str, Any]:
        p = by_name.get(name) or {}
        raw = raw_runs.get(name) or {}
        return {
            "profile": name,
            "status": p.get("status", "not_run"),
            "checked": p.get("checked", 0),
            "findings_count": len(p.get("findings") or []),
            "raw_summary_zh": raw.get("summary_zh", ""),
        }
    items = [
        ("O01", "系统模块功能（可运行模块本身）", "需提供版本、入口、复现命令、功能范围与运行证据", None),
        ("O02", "接口测试报告（API-3S）", "按适用性能方案优先/逐接口授权/3s 兜底；逐接口报告与缺测分列", "api_latency"),
        ("O03", "UI 原型/设计与实装对比报告", "同页签/同状态真实截图、布局实测与差异；未取证不判一致", "ui_compare"),
        ("O04", "流程验证测试报告", "前提/步骤/预期/实际/结果/证据/未验证环节", "flow_verify"),
        ("O05", "系统功能可用性评估报告", "以用户任务能否完成评估，不用 HTTP 200 替代", None),
        ("O06", "风险评估报告", "依据/影响/应对/负责人/复验", None),
        ("O07", "模型信任曲线成长评估", "样本量/趋势/升级依据；数据不足直说；不自动升权", None),
        ("O08", "工程围栏 RSI 自循环优化建议", "缺陷→根因→围栏改动→复验；区分建议/已落地/已验证", None),
        ("O09", "需要人类优化的建议", "原因/建议/待确认决定；不虚构人类意见", None),
        ("O10", "脱敏优化 patch 与上游公开 PR", "脱敏反例/回归→规则/模板/检查器→复验→patch+PR；未授权只留本地 patch", None),
    ]
    out_items = []
    for oid, title, reason, profile_name in items:
        entry: Dict[str, Any] = {
            "id": oid,
            "title": title,
            "status": "not_run",
            "reason": reason + "；efe_run 仅生成草稿，不判定通过",
        }
        if profile_name:
            entry["observed"] = obs(profile_name)
        out_items.append(entry)
    return {
        "schema_version": 1,
        "draft": True,
        "generated_by": "tools/efe_run.py",
        "report_stage": "stage",
        "review_status": "not_submitted",
        "selected_profiles": selected,
        "notes": "自动草稿：O01–O10 均为 not_run，需按 docs/09-delivery-outputs.md 填真实证据、独立审核与人类确认；不得把草稿当验收通过。",
        "items": out_items,
    }


def make_quality_gate_draft(blocked: List[Dict[str, Any]], pending: List[Dict[str, Any]],
                            expected_head: Optional[str], generated_at: str) -> Dict[str, Any]:
    return {
        "pass": False,
        "gate_list": "D1-D15",
        "review_stage": "draft",
        "blocker_count": 0,
        "major_count": 0,
        "minor_count": 0,
        "blocked_count": len(blocked),
        "evidence_paths": [],
        "timestamp": generated_at,
        "head": expected_head or "",
        "lane": "efe-auto",
        "slice": "draft",
        "contract": "",
        "reviewer": "",
        "trust_stage": "",
        "hard_constraints_green": False,
        "eval_paths": [],
        "notes": "efe_run.py draft only: pass=false by design; complete real evidence, D1-D15 self-check, three-way review and human approval before any acceptance.",
        "draft_pending_count": len(pending),
    }


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_summary(path: Path, results: Dict[str, Any]) -> None:
    lines: List[str] = []
    lines.append("# EFE 自动流水线结果（$efe）")
    lines.append("")
    lines.append("> 自动完成不等于自动审批；`production_acceptance` 固定为 `not_determined`，`pass` 仅为检查结果，不代表业务验收、合并或发布批准。")
    lines.append("")
    lines.append("## 结论")
    lines.append("")
    lines.append("- 状态：`%s`（退出码 `%s`）" % (results["status"], results["exit_code"]))
    lines.append("- 项目根：`%s`" % results["root"])
    lines.append("- manifest：`%s`%s" % (results["manifest"], "（自动生成，需复核）" if results["manifest_generated"] else ""))
    lines.append("- 正式验收开关：`%s`；acceptance_satisfied=`%s`；production_acceptance=`%s`" % (
        str(results["acceptance_required"]).lower(),
        str(results["acceptance_satisfied"]).lower(),
        results["production_acceptance"],
    ))
    lines.append("- 流水线状态（pipeline_status）：`%s`" % results.get("pipeline_status", ""))
    lines.append("")
    pf = results.get("preflight") or {}
    lines.append("## 工具前置检查（preflight）")
    lines.append("")
    lines.append("- 状态：`%s`（退出码 `%s`；工具缺失不是业务失败，`business_failure=false`）" % (
        pf.get("status", ""), pf.get("exit_code", "")))
    lines.append("- 识别技术栈：%s" % (", ".join("`%s`" % p for p in (pf.get("stack") or [])) or "（未探测到）"))
    if pf.get("missing_required"):
        lines.append("- **缺失必需/按栈需要工具（BLOCKED_TOOL / 降级）**：")
        for item in pf.get("missing_required") or []:
            lines.append("  - **%s**：%s；建议：%s" % (item.get("name"), item.get("impact", ""), item.get("suggestion", "")))
    else:
        lines.append("- 缺失必需/按栈需要工具：无")
    if pf.get("missing_optional"):
        lines.append("- 未检测到的可选/平台工具：%s" % "、".join(
            "%s" % item.get("name") for item in (pf.get("missing_optional") or [])[:12]))
    for warning in pf.get("warnings") or []:
        lines.append("- 提醒：%s" % warning)
    lines.append("- 完整表格：`%s`；JSON：`%s`" % (
        (pf.get("outputs") or {}).get("markdown", ""), (pf.get("outputs") or {}).get("json", "")))
    lines.append("")
    sol = results.get("solution_review") or {}
    lines.append("## 技术方案审核（solution-review）")
    lines.append("")
    lines.append("- 来源：`%s`；方案路径：`%s`" % (sol.get("source", ""), sol.get("solution_path") or "-"))
    lines.append("- AI 草案：`%s`；草案路径：`%s`" % (
        str(bool(sol.get("draft_generated"))).lower(), sol.get("draft_path") or "-"))
    lines.append("- 门禁结论：**%s**（`%s`）；human_approved=`%s`；可进入 worker-plan/开发：`%s`" % (
        sol.get("conclusion_zh", ""), sol.get("gate_status", ""),
        str(bool(sol.get("human_approved"))).lower(), str(bool(sol.get("can_proceed_to_plan"))).lower()))
    if sol.get("approved_by"):
        lines.append("- 确认人：%s（来源：%s）" % (sol.get("approved_by"), sol.get("approval_source") or "-"))
    if sol.get("findings") or sol.get("conflicts"):
        lines.append("- 问题/冲突：")
        for f in (sol.get("findings") or [])[:10]:
            lines.append("  - [%s] `%s` %s" % (f.get("severity", "high"), f.get("code", "E_FINDING"), f.get("message", "")))
        for c in (sol.get("conflicts") or [])[:10]:
            lines.append("  - [%s] `%s` %s" % (c.get("severity", "high"), c.get("code", "E_CONFLICT"), c.get("message", "")))
    if sol.get("pending_questions"):
        lines.append("- 待确认问题：%d 项（详见 solution-review.md）" % len(sol.get("pending_questions") or []))
    lines.append("- 下一步：%s" % (sol.get("next_action") or "-"))
    lines.append("- 报告：`%s`；JSON：`%s`" % (
        (sol.get("outputs") or {}).get("markdown", ""), (sol.get("outputs") or {}).get("json", "")))
    lines.append("")
    wp = results.get("worker_plan") or {}
    lines.append("## Worker 分工调度（worker-plan）")
    lines.append("")
    if wp.get("generated"):
        lines.append("- 状态：`%s`；lanes=%d；建议并行上限=%s；自动创建 worker=`%s`（默认不自动开线程/不消耗额度）" % (
            wp.get("status"), wp.get("lanes_count", 0), wp.get("suggested_max_parallel", 0),
            str(bool(wp.get("auto_create_workers"))).lower()))
        if wp.get("lanes"):
            lines.append("")
            lines.append("| lane | 角色 | 波次 | 必须 gate/profile |")
            lines.append("| --- | --- | --- | --- |")
            for lane in wp.get("lanes") or []:
                lines.append("| %s | %s | %s | %s |" % (
                    lane.get("id"), lane.get("role"), lane.get("wave"), ", ".join(lane.get("gates") or []) or "-"))
        if wp.get("pending_inputs"):
            lines.append("")
            lines.append("- 待补输入：")
            for item in wp.get("pending_inputs") or []:
                lines.append("  - **%s**：%s" % (item.get("item"), item.get("reason", "")))
        lines.append("- 方案：`%s`；JSON：`%s`" % (
            (wp.get("outputs") or {}).get("markdown", ""), (wp.get("outputs") or {}).get("json", "")))
    else:
        lines.append("- 未生成：需技术方案通过 solution-review 门禁且 human_approved=true 后才自动生成 worker-plan 并进入开发交付。")
    lines.append("")
    lines.append("## Profile 结果")
    lines.append("")
    if results["profiles"]:
        lines.append("| profile | root | 状态 | 退出码 | checked | findings | 原始输出 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for p in results["profiles"]:
            lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                p.get("profile"), p.get("root", "."), p.get("status"), p.get("exit_code"),
                p.get("checked"), p.get("findings_count", 0), p.get("raw_path", ""),
            ))
    else:
        lines.append("未选中任何 profile。")
    lines.append("")
    lines.append("## 失败 / 阻塞（%d）" % len(results["blocked"]))
    lines.append("")
    if results["blocked"]:
        for b in results["blocked"][:30]:
            if b.get("source") == "profile":
                lines.append("- `%s`：status=`%s`，findings=%s；%s" % (
                    b.get("profile"), b.get("status"), b.get("findings_count"),
                    "；".join((b.get("errors") or [])[:2]) or "见原始 profile JSON",
                ))
            else:
                lines.append("- `%s`：%s" % (b.get("code"), b.get("message")))
        if len(results["blocked"]) > 30:
            lines.append("- …（其余 %d 项见 efe-results.json）" % (len(results["blocked"]) - 30))
    else:
        lines.append("- 无")
    lines.append("")
    lines.append("## 未完成 / 待人工（%d）" % len(results["pending_human"]))
    lines.append("")
    for item in results["pending_human"]:
        lines.append("- **%s**：%s" % (item["item"], item["reason"]))
    lines.append("")
    lines.append("## 未运行（本工具不执行）")
    lines.append("")
    for item in results["not_run"]:
        lines.append("- %s" % item)
    lines.append("")
    lines.append("## 输出文件")
    lines.append("")
    for key, rel in results["outputs"].items():
        lines.append("- %s：`%s`" % (key, rel))
    lines.append("")
    lines.append("## 下一步")
    lines.append("")
    lines.append("1. 处理上面失败/阻塞项，补齐 `ui-compare/manifest.json`、`flow-verification/`、`api_latency/`、`performance/` 与 O01–O10 真实证据。")
    lines.append("2. 由 Agent 在授权环境执行项目测试命令（typecheck / lint / 单测 / build / 浏览器回归等）并留存证据。")
    lines.append("3. 完成 D1–D15 自检、三路审查、8 条清单 + 独立视觉复审与人类审批；正式验收显式传 `--require-acceptance`。")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="efe_run.py",
        description="EFE default pipeline helper: detect stack, run trusted profile checks, write efe-output/ (never executes target project commands).",
    )
    p.add_argument("--root", default=".", help="target project root (default: .); must be separate from tool root")
    p.add_argument("--out", default="efe-output", help="output directory relative to --root (default: efe-output)")
    p.add_argument("--manifest", default=None, help="manifest path inside --root (default: fence-profiles.json if present, else generated in <out>/fence-profiles.json)")
    p.add_argument("--solution", default=None, help="human technical solution path inside --root (default: technical-solution.md / solution/ / efe-input.json)")
    p.add_argument("--input", default=None, help="efe-input.json path relative to --root (default: efe-input.json if present)")
    p.add_argument("--human-approved", action="store_true", help="explicit human approval for the reviewed technical solution / AI draft (human_approved=true)")
    p.add_argument("--approved-by", default="", help="approver name for --human-approved")
    p.add_argument("--stack", default=None, help="comma-separated profiles overriding preflight/plan stack detection (or 'none')")
    p.add_argument("--trust-stage", default=None, help="trust stage for worker-plan parallelism cap (default: efe-input.json or Stage 1-2)")
    p.add_argument("--require-acceptance", action="store_true", help="run unified entry in formal acceptance mode")
    p.add_argument("--decision", default=None, help="optional material gate decision JSON path (relative to --root)")
    p.add_argument("--expected-head", default=None, help="optional tested head SHA for material gate / draft")
    p.add_argument("--timeout", type=int, default=120, help="per-profile timeout seconds (default: 120)")
    p.add_argument("--json", action="store_true", help="print efe-results.json to stdout")
    p.add_argument("--version", action="version", version="%s %s" % (TOOL_NAME, TOOL_VERSION))
    return p


def run(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    root = Path(args.root).resolve(strict=False)
    if not root.is_dir():
        print("[ERROR] --root 不是目录: %s" % args.root, file=sys.stderr)
        return 2
    try:
        out_rel = normalize_out_arg(args.out)
    except EfeRunError as exc:
        print("[ERROR] %s" % exc.message, file=sys.stderr)
        return 2
    out_dir = (root / out_rel).resolve(strict=False)
    if not is_within(out_dir, root):
        print("[ERROR] --out 越出 --root", file=sys.stderr)
        return 2

    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        # Step 0: tool preflight (never executes target project code; missing tools are NOT business failures)
        pf_args = ["--root", str(root), "--out", out_rel, "--json"]
        if args.stack:
            pf_args += ["--stack", args.stack]
        preflight_exit, preflight_data, _pf_stderr = run_helper_tool(
            PREFLIGHT_TOOL, pf_args, timeout=max(args.timeout * 2, 120),
        )
        preflight_summary = make_preflight_summary(preflight_exit, preflight_data, out_rel)

        # Step 1: technical solution review gate (human solution or AI draft from requirements)
        sol_args = ["--root", str(root), "--out", out_rel, "--json"]
        if args.solution:
            sol_args += ["--solution", args.solution]
        if args.input:
            sol_args += ["--input", args.input]
        if args.human_approved:
            sol_args.append("--human-approved")
        if args.approved_by:
            sol_args += ["--approved-by", args.approved_by]
        if args.stack:
            sol_args += ["--stack", args.stack]
        sol_exit, sol_data, _sol_stderr = run_helper_tool(SOLUTION_TOOL, sol_args, timeout=120)
        solution_summary = make_solution_summary(sol_exit, sol_data, out_rel)

        roots, signals = detect_project(root)
        generated_manifest = False
        if args.manifest:
            manifest_path = (root / args.manifest).resolve(strict=False)
            if not is_within(manifest_path, root) or not manifest_path.is_file():
                raise EfeRunError("E_MANIFEST", "指定的 manifest 不存在或越界: %s" % args.manifest)
            manifest_rel = manifest_path.relative_to(root).as_posix()
        elif (root / "fence-profiles.json").is_file():
            manifest_path = (root / "fence-profiles.json").resolve(strict=False)
            manifest_rel = "fence-profiles.json"
        else:
            out_dir.mkdir(parents=True, exist_ok=True)
            manifest_data = build_generated_manifest(roots, args.require_acceptance)
            manifest_path = out_dir / "fence-profiles.json"
            write_json(manifest_path, manifest_data)
            manifest_rel = manifest_path.relative_to(root).as_posix()
            generated_manifest = True

        out_dir.mkdir(parents=True, exist_ok=True)
        profiles_out = out_dir / "profiles"
        if profiles_out.exists():
            shutil.rmtree(profiles_out)
        profiles_out.mkdir(parents=True, exist_ok=True)

        exit_code, runner_data, runner_stderr = run_runner(
            root, manifest_path, args.require_acceptance, args.decision, args.expected_head, args.timeout,
        )
        selected = list(runner_data.get("selected") or [])
        profile_roots = runner_data.get("profile_roots") if isinstance(runner_data.get("profile_roots"), dict) else {}

        raw_runs: Dict[str, Dict[str, Any]] = {}
        raw_paths: Dict[str, str] = {}
        for name in selected:
            rel_root = profile_roots.get(name, ".")
            if rel_root == ".":
                proot = root
            else:
                proot = (root / rel_root).resolve(strict=False)
                if not is_within(proot, root):
                    raw_runs[name] = {"profile": name, "status": "error", "exit_code": 2, "checked": 0,
                                      "findings": [], "errors": ["profile root 越界"]}
                    raw_paths[name] = ""
                    continue
            raw = run_raw_profile(name, proot, args.timeout)
            raw_runs[name] = raw
            rp = profiles_out / ("%s.json" % name)
            write_json(rp, raw)
            raw_paths[name] = rp.relative_to(root).as_posix()

        blocked, pending, not_run = collect_items(
            runner_data, selected, signals, generated_manifest,
            args.require_acceptance or bool(runner_data.get("acceptance_required")), raw_runs,
        )
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

        if preflight_summary.get("blocked"):
            names = ", ".join(str(m.get("name", m.get("id", ""))) for m in (preflight_summary.get("missing_required") or []))
            pending.append({
                "item": "工具前置检查（BLOCKED_TOOL / 降级）",
                "reason": "缺失必需/按栈需要工具：%s；相关验证记 BLOCKED_TOOL/降级说明，工具缺失不是业务失败；请安装或使用替代工具（详见 %s）" % (
                    names or "见 preflight.md", (Path(out_rel) / "preflight.md").as_posix()),
            })
        elif preflight_summary.get("degraded"):
            names = ", ".join(str(m.get("name", m.get("id", ""))) for m in (preflight_summary.get("missing_optional") or [])[:8])
            pending.append({
                "item": "工具前置检查（降级说明）",
                "reason": "部分可选/按栈工具未检测到或平台限制：%s；按需安装或使用替代工具，详见 %s" % (
                    names or "preflight.md", (Path(out_rel) / "preflight.md").as_posix()),
            })

        if not solution_summary.get("can_proceed_to_plan"):
            pending.append({
                "item": "技术方案门禁 / 人类确认（solution-review）",
                "reason": "%s；结论=%s（%s）；详见 %s" % (
                    solution_summary.get("next_action") or "技术方案门禁未通过或未人工确认",
                    solution_summary.get("conclusion_zh"), solution_summary.get("gate_status"),
                    (Path(out_rel) / "solution-review.md").as_posix()),
            })

        plan_summary: Dict[str, Any] = {
            "generated": False, "status": "not_generated", "exit_code": None,
            "lanes_count": 0, "lanes": [], "waves": [], "suggested_max_parallel": 0,
            "auto_create_workers": False, "pending_inputs": [],
            "outputs": {
                "markdown": (Path(out_rel) / "worker-plan.md").as_posix(),
                "json": (Path(out_rel) / "worker-plan.json").as_posix(),
            },
        }
        plan_error = ""
        if solution_summary.get("can_proceed_to_plan"):
            plan_args = ["--root", str(root), "--out", out_rel, "--json"]
            if args.stack:
                plan_args += ["--stack", args.stack]
            if args.input:
                plan_args += ["--input", args.input]
            if args.trust_stage:
                plan_args += ["--trust-stage", args.trust_stage]
            plan_exit, plan_data, _plan_stderr = run_helper_tool(PLAN_TOOL, plan_args, timeout=120)
            plan_summary = make_plan_summary(plan_exit, plan_data, out_rel)
            if plan_summary.get("generated"):
                for item in plan_summary.get("pending_inputs") or []:
                    pending.append({
                        "item": "Worker 调度待补输入：%s" % item.get("item"),
                        "reason": item.get("reason", ""),
                    })
                pending.append({
                    "item": "创建 worker 线程（默认不自动）",
                    "reason": "worker-plan 已生成（%s）；默认不自动开线程/不消耗额度，需具备 Capy crew/thread 权限且用户明确确认后按方案创建" % (
                        (Path(out_rel) / "worker-plan.md").as_posix()),
                })
            else:
                plan_error = "; ".join(str(e.get("message", e)) for e in (plan_summary.get("errors") or ["worker-plan 生成失败"]))
                pending.append({
                    "item": "Worker 分工调度方案（worker-plan）",
                    "reason": "生成失败：%s" % plan_error,
                })
        else:
            pending.append({
                "item": "Worker 分工调度方案（worker-plan）",
                "reason": "未生成：需技术方案通过 solution-review 门禁且 human_approved=true 后才自动生成并进入开发交付",
            })

        if not solution_summary.get("can_proceed_to_plan"):
            pipeline_status = "blocked_pending_human"
        elif plan_summary.get("generated") and not plan_error:
            pipeline_status = "ready_for_development"
        else:
            pipeline_status = "blocked_pending_human"

        final_exit = exit_code if exit_code in (0, 1, 2, 3) else 2
        if final_exit == 2:
            pass
        elif not solution_summary.get("can_proceed_to_plan"):
            final_exit = 3 if not selected else 1
        elif plan_error:
            final_exit = 2

        profiles_summary: List[Dict[str, Any]] = []
        for prof in runner_data.get("profiles") or []:
            name = prof.get("profile")
            profiles_summary.append({
                "profile": name,
                "root": prof.get("root", "."),
                "status": prof.get("status"),
                "exit_code": prof.get("exit_code"),
                "checked": prof.get("checked"),
                "findings_count": len(prof.get("findings") or []),
                "findings": (prof.get("findings") or [])[:50],
                "errors": prof.get("errors") or [],
                "acceptance_status": prof.get("acceptance_status"),
                "consistent": prof.get("consistent"),
                "raw_path": raw_paths.get(name, ""),
            })

        delivery_draft = make_delivery_draft(selected, runner_data, raw_runs)
        qg_draft = make_quality_gate_draft(blocked, pending, args.expected_head, now)
        write_json(out_dir / "delivery-outputs.draft.json", delivery_draft)
        write_json(out_dir / "QUALITY_GATE_DECISION.draft.json", qg_draft)

        outputs = {
            "summary": (out_dir / "efe-summary.md").relative_to(root).as_posix(),
            "results": (out_dir / "efe-results.json").relative_to(root).as_posix(),
            "profiles_dir": profiles_out.relative_to(root).as_posix(),
            "pending_human": (out_dir / "pending-human.md").relative_to(root).as_posix(),
            "delivery_draft": (out_dir / "delivery-outputs.draft.json").relative_to(root).as_posix(),
            "quality_gate_draft": (out_dir / "QUALITY_GATE_DECISION.draft.json").relative_to(root).as_posix(),
            "quality_gate_report_draft": (out_dir / "QUALITY_GATE_REPORT.draft.md").relative_to(root).as_posix(),
            "preflight_markdown": (out_dir / "preflight.md").relative_to(root).as_posix(),
            "preflight_json": (out_dir / "preflight.json").relative_to(root).as_posix(),
            "solution_review_markdown": (out_dir / "solution-review.md").relative_to(root).as_posix(),
            "solution_review_json": (out_dir / "solution-review.json").relative_to(root).as_posix(),
        }
        if solution_summary.get("draft_generated"):
            outputs["solution_draft"] = (out_dir / "technical-solution.draft.md").relative_to(root).as_posix()
        if plan_summary.get("generated"):
            outputs["worker_plan_markdown"] = (out_dir / "worker-plan.md").relative_to(root).as_posix()
            outputs["worker_plan_json"] = (out_dir / "worker-plan.json").relative_to(root).as_posix()
        if generated_manifest:
            outputs["generated_manifest"] = manifest_rel

        status = runner_data.get("status") if runner_data.get("status") in ("pass", "fail", "error", "not_applicable") else "error"
        results: Dict[str, Any] = {
            "schema_version": 1,
            "entry": "efe_run",
            "tool": TOOL_NAME,
            "version": TOOL_VERSION,
            "root": str(root),
            "generated_at": now,
            "manifest": manifest_rel,
            "manifest_generated": generated_manifest,
            "detected": signals,
            "selected": selected,
            "profile_roots": profile_roots,
            "status": status,
            "exit_code": final_exit,
            "pipeline_status": pipeline_status,
            "preflight": preflight_summary,
            "solution_review": solution_summary,
            "worker_plan": plan_summary,
            "acceptance_required": bool(runner_data.get("acceptance_required", False)),
            "acceptance_satisfied": bool(runner_data.get("acceptance_satisfied", False)),
            "api_latency_required": bool(runner_data.get("api_latency_required", False)),
            "api_latency_satisfied": bool(runner_data.get("api_latency_satisfied", False)),
            "delivery_required": bool(runner_data.get("delivery_required", False)),
            "delivery_satisfied": bool(runner_data.get("delivery_satisfied", False)),
            "production_acceptance": "not_determined",
            "profiles": profiles_summary,
            "blocked": blocked,
            "pending_human": pending,
            "not_run": not_run,
            "outputs": outputs,
            "runner_errors": runner_data.get("errors") or [],
            "runner_warnings": runner_data.get("warnings") or [],
            "runner_stderr_tail": runner_stderr[-500:] if runner_stderr else "",
            "notes": "自动完成不等于自动审批；quality-gate draft 恒为 pass=false；production_acceptance=not_determined。",
        }
        write_json(out_dir / "efe-results.json", results)
        write_summary(out_dir / "efe-summary.md", results)

        pending_md = ["# 未完成 / 待人工清单", ""]
        pending_md.append("自动流水线不会自动审批、合并、发布或修改生产/数据库；以下事项需补齐或由人类确认：")
        pending_md.append("")
        for item in pending:
            pending_md.append("- **%s**：%s" % (item["item"], item["reason"]))
        pending_md.append("")
        pending_md.append("## 未运行项（本工具不执行目标项目命令）")
        pending_md.append("")
        for item in not_run:
            pending_md.append("- %s" % item)
        pending_md.append("")
        (out_dir / "pending-human.md").write_text("\n".join(pending_md), encoding="utf-8")

        report_md = [
            "# 交付质量门报告（efe_run 草稿）",
            "",
            "> 草稿：`pass=false`，仅汇总自动检查结果；需按 docs/03-three-gates.md 完成 S0–S8、D1–D15 自检、三路审查、8 条清单 + 独立视觉复审与人类验收。",
            "",
            "- 生成时间：%s" % now,
            "- 项目根：`%s`" % root,
            "- manifest：`%s`" % manifest_rel,
            "- 检查结论：`%s`（退出码 `%s`）；pipeline_status=`%s`；acceptance_satisfied=`%s`" % (
                status, final_exit, pipeline_status, str(results["acceptance_satisfied"]).lower()),
            "- 阻塞项：%d；待人工项：%d" % (len(blocked), len(pending)),
            "- 工具前置检查：`%s`；技术方案门禁：`%s`（human_approved=`%s`）；worker-plan：`%s`" % (
                preflight_summary.get("status"), solution_summary.get("gate_status"),
                str(bool(solution_summary.get("human_approved"))).lower(),
                "已生成" if plan_summary.get("generated") else "未生成"),
            "",
            "## D1–D15 自检",
            "",
            "草稿未完成 D1–D15 逐项自检，不得视为通过。",
            "",
            "## 证据索引",
            "",
            "- 结果：`%s`" % outputs["results"],
            "- 摘要：`%s`" % outputs["summary"],
            "- 待人工清单：`%s`" % outputs["pending_human"],
            "- Profile 原始输出：`%s`" % outputs["profiles_dir"],
            "- Delivery 草稿：`%s`" % outputs["delivery_draft"],
            "- 工具前置检查：`%s` / `%s`" % (outputs["preflight_markdown"], outputs["preflight_json"]),
            "- 技术方案审核：`%s` / `%s`" % (outputs["solution_review_markdown"], outputs["solution_review_json"]),
        ]
        if solution_summary.get("draft_generated"):
            report_md.append("- 技术方案 AI 草案：`%s`（需人类审核）" % outputs.get("solution_draft", ""))
        if plan_summary.get("generated"):
            report_md.append("- Worker 分工调度：`%s` / `%s`" % (outputs["worker_plan_markdown"], outputs["worker_plan_json"]))
        report_md.append("")
        (out_dir / "QUALITY_GATE_REPORT.draft.md").write_text("\n".join(report_md), encoding="utf-8")

        if args.json:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        else:
            print("EFE 自动流水线：%s (exit=%s)；pipeline_status=%s" % (status, final_exit, pipeline_status))
            print("preflight: %s" % preflight_summary.get("status"))
            if preflight_summary.get("missing_required"):
                print("[提醒] 缺失必需/按栈需要工具（BLOCKED_TOOL / 降级，不把工具缺失当业务失败）：")
                for item in preflight_summary.get("missing_required") or []:
                    print("  - %s：%s；建议：%s" % (item.get("name"), item.get("impact", ""), item.get("suggestion", "")))
            elif preflight_summary.get("missing_optional"):
                print("[提醒] 未检测到的可选/平台工具：%s" % ", ".join(
                    str(item.get("name")) for item in (preflight_summary.get("missing_optional") or [])[:8]))
            print("solution-review: %s（%s）；human_approved=%s；can_proceed_to_plan=%s" % (
                solution_summary.get("conclusion_zh"), solution_summary.get("gate_status"),
                str(bool(solution_summary.get("human_approved"))).lower(),
                str(bool(solution_summary.get("can_proceed_to_plan"))).lower()))
            if solution_summary.get("draft_generated"):
                print("AI 草案（需人类审核）：%s" % solution_summary.get("draft_path"))
            if plan_summary.get("generated"):
                print("worker-plan: status=%s；lanes=%d；建议并行上限=%s；auto_create_workers=false" % (
                    plan_summary.get("status"), plan_summary.get("lanes_count", 0),
                    plan_summary.get("suggested_max_parallel", 0)))
            else:
                print("worker-plan: 未生成（等待技术方案门禁通过且 human_approved=true）")
            print("selected: %s" % (", ".join(selected) or "(none)"))
            for p in profiles_summary:
                print("- %s: %s (checked=%s, findings=%s)" % (
                    p["profile"], p["status"], p["checked"], p["findings_count"]))
            print("blocked: %d; pending_human: %d" % (len(blocked), len(pending)))
            print("输出目录: %s" % out_dir)
            print("注意：自动完成 ≠ 自动审批；quality-gate draft 恒为 pass=false。")
        return final_exit
    except EfeRunError as exc:
        print("[ERROR] %s: %s" % (exc.code, exc.message), file=sys.stderr)
        return 2
    except OSError as exc:
        print("[ERROR] %s" % exc, file=sys.stderr)
        return 2


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
