#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EFE swarm dispatch manifest (Python 3.10+ standard library only).

The execution layer after a technical solution passes the solution-review gate
AND has explicit human approval (human_approved=true) AND worker-plan.json was
generated as ready. It reads:
  <root>/<out>/solution-review.json
  <root>/<out>/worker-plan.json
and writes:
  <root>/<out>/swarm-dispatch.md
  <root>/<out>/swarm-dispatch.json

Strict gate:
- solution-review must exist, be produced by efe_solution_review, have
  gate_status=pass, human_approved=true, can_proceed_to_plan=true, no stale
  approval and a matching solution SHA-256 when recorded.
- worker-plan must exist, be produced by efe_plan, have status=ready and
  solution_gate_satisfied=true, and pass structural checks (lanes, ownership,
  waves, dependencies, implementation/test/review separation, parallelism cap).
- Missing any condition stops at pending_human/BLOCKED and produces no worker
  briefs; this tool never generates or approves a technical solution/plan.

Harness-neutral / portable boundary:
- Offline, read-only for target-project code: never executes project scripts,
  never uses the network, never calls platform APIs, never creates threads or
  spends quota, never launches external CLIs/agents, never prints credentials.
- Only writes inside <root>/<out>/: swarm-dispatch.md/json and, when ready,
  one self-contained worker brief per lane under <out>/swarm-workers/<lane>.md.
- Three execution modes are always described in the output: Capy native
  dispatch (tools.thread.create + tools.message.agent, only after explicit user
  confirmation and with crew/thread permission), generic agent harness
  (hand each worker brief file to any harness's fresh agent/session/task), and
  manual/single-agent serial execution (same batch/run order, truthfully
  labeled). No Capy tool is required outside Capy; workers are never
  fabricated and no mode may claim threads/workers were created.

Exit codes:
  0  dispatch ready (status=ready)
  1  not ready: pending_human / blocked (manifest written, no worker briefs)
  2  usage / input error
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

TOOL_NAME = "efe_swarm"
TOOL_VERSION = "1.1.0"

if __package__:
    from .efe_layout import resolve_output_dir
else:
    from efe_layout import resolve_output_dir

WORKER_BRIEFS_DIRNAME = "swarm-workers"
WORKER_BRIEF_MARKER_PREFIX = "<!-- efe-swarm-worker-brief:"
WORKER_BRIEF_MARKER_VERSION = "v1"

HARNESS_ALIASES = {
    "auto": "auto",
    "capy": "capy",
    "capy-native": "capy",
    "capy_native": "capy",
    "generic": "generic",
    "generic-harness": "generic",
    "generic_harness": "generic",
    "harness": "generic",
    "manual": "manual",
    "manual-serial": "manual",
    "manual_serial": "manual",
    "serial": "manual",
}

HARNESS_MODE_IDS = {
    "capy": "capy_native",
    "generic": "generic_harness",
    "manual": "manual_serial",
}

HARNESS_MODE_LABELS = {
    "capy_native": "Capy 原生派发（Captain + crew 线程）",
    "generic_harness": "通用 agent harness 派发（Cursor / Claude Code / Codex / 其他 agent 工具）",
    "manual_serial": "人工 / 单 agent 串行执行",
}

# Only environment variable *names* are inspected; values are never printed.
HARNESS_ENV_SIGNALS = (
    ("capy_native", "capy", "CAPY_THREAD_ID"),
    ("capy_native", "capy", "CAPY_JAM_ID"),
    ("capy_native", "capy", "CAPY_AGENT_ID"),
    ("capy_native", "capy", "CAPY_MACHINE_ID"),
    ("capy_native", "capy", "CAPY_APP"),
    ("capy_native", "capy", "CAPY_GIT_CO_AUTHOR"),
    ("generic_harness", "claude-code", "CLAUDECODE"),
    ("generic_harness", "claude-code", "CLAUDE_CODE_ENTRYPOINT"),
    ("generic_harness", "claude-code", "CLAUDE_CODE_SSE_PORT"),
    ("generic_harness", "cursor", "CURSOR_TRACE_ID"),
    ("generic_harness", "cursor", "CURSOR_SESSION_ID"),
    ("generic_harness", "cursor", "CURSOR_AGENT"),
    ("generic_harness", "codex", "CODEX_SANDBOX"),
    ("generic_harness", "codex", "CODEX_HOME"),
    ("generic_harness", "codex", "CODEX_SESSION_ID"),
)

PORTABLE_STOP_CONDITIONS = [
    "完成 owns 范围内改动、真实运行验收命令、按 report_path 写报告与证据后停止并交回；不继续改其他 lane 或扩大范围。",
    "依赖 lane 报告缺失/失败/未测/partial/BLOCKED_TOOL 或门禁未通过时停止并标 BLOCKED/pending，不提前开始、不声称完成。",
    "需要修改 owns 之外文件、共享文件、技术方案、solution-review.json、worker-plan.json 或审批记录时停止，向 integrator 提变更请求或上报人类。",
    "缺工具/权限/凭据/真实外部系统/需人类审批（合并/发布/生产/迁移/不可逆动作）时停止，记 BLOCKED_TOOL/BLOCKED 并写明已尝试什么/缺什么/需要人做什么。",
    "同一错误连续两次无新信息，或同一 lane 重试达到 2 次上限时停止并升级 BLOCKED，不无限重试。",
    "不得伪造 PASS/worker 线程/执行日志/截图/命令输出；不自动合并/发布/写生产/写库。",
]

PORTABLE_COLLECT_CHECKS = [
    "报告存在且可读：按 report_path 读取（dev/test: workers/<lane>/report.md；integrator: verification/integration/report.md；review: verification/review/review-report.md）。",
    "必填字段齐全：lane, worker_type, status, tested_head, changed_files, commands, evidence_paths, unfinished, blocked, needs_human。",
    "status 判定：pass / fail / blocked / partial / 未测 / BLOCKED_TOOL；缺失、失败、未测、partial、BLOCKED_TOOL 均不得当作完成或 PASS。",
    "文件范围：changed_files 必须在 worker.owns + report_path 内；跨 lane/共享文件改动视为越界，打回或升级。",
    "证据核对：命令、版本、退出码与原始输出真实；evidence_paths 指向的文件真实存在且可打开；被测 head 与集成/审核对象一致；截图/证据已脱敏。",
    "分列要求：已通过、失败、未测、模拟、待人工分列；证据不足判未测/待补，不判通过。",
    "放行条件：当前 batch/wave 的依赖 lane 全部报告齐全且核对通过后，才放行下一批/波；不要求整批同时完成，槽位释放后按 dispatch_batches 顺序补位。",
]

PORTABLE_BOUNDARIES = [
    "不调用外部平台 API、不自动启动任何外部 CLI/agent；generic_harness 的分发由用户或外部 orchestrator 手工执行。",
    "不自动创建线程/worker、不消耗平台额度；无 Capy 权限时绝不声称已创建线程/worker/派发消息。",
    "不伪造 worker、执行日志、截图、命令输出、证据或 PASS；报告缺失/失败/未测/partial/BLOCKED_TOOL 不得当作完成。",
    "一个文件一个 owner；实现与测试/审核分离；测试 worker 独立于实现 worker；实现者不得审核自己的实现；共享文件由 integrator 单写端维护。",
    "汇合后由 integrator 重建同一版本跑交叉回归，independent-reviewer 独立审核；零缺陷才提交人类验收。",
    "不自动合并、不自动发布、不自动写生产/写库；合并/发布/生产变更/凭据/真实外部系统/信任升级/最终验收须人类审批。",
]

PROFILE_ORDER = (
    "backend", "pc", "miniapp", "performance",
    "api_latency", "delivery", "ui_compare", "flow_verify",
)

GROUP_TO_TYPE = {
    "implementation": "dev",
    "verification": "test",
    "integrate": "integration",
    "review": "review",
}

TYPE_LABELS = {
    "dev": "开发 worker（实现）",
    "test": "测试/验证 worker（独立于实现）",
    "review": "独立审核 worker",
    "integration": "集成/协调 worker（汇合与交叉回归）",
}

REPORT_REQUIRED_FIELDS = (
    "lane", "worker_type", "status", "tested_head", "changed_files",
    "commands", "evidence_paths", "unfinished", "blocked", "needs_human",
)

RETRY_POLICY = {
    "max_retries_per_lane": 2,
    "retryable": [
        "工具/环境暂时失败（超时、构建缓存、服务未就绪）",
        "平台排队/额度暂时不可用",
    ],
    "non_retryable": [
        "方案/范围冲突或需人类确认",
        "权限/凭据/真实外部系统缺失",
        "测试断言失败且原因未定位（先修复再重跑，不盲目重试）",
    ],
    "on_failure": "记录失败原因、原始日志、已尝试次数与证据；同一 lane 重试不超过 2 次；仍失败标 BLOCKED 并上报人类，不伪造 PASS、不跳过验收、不把下游依赖 lane 当作已完成。",
}

DEFAULT_HUMAN_APPROVAL_POINTS = [
    {"point": "技术方案 / AI 草案确认（human_approved）", "reason": "未通过 solution-review 门禁与人类确认前，不生成正式 worker-plan、不开始开发实现"},
    {"point": "范围 / 基线 / 验收标准变更", "reason": "变更范围、基线 head、阈值或适用 profiles 须人类确认并留痕"},
    {"point": "凭据 / TLS 与真实外部系统 / 设备对接", "reason": "凭据、真实账号、真实外部系统或设备、模拟与真实切换须人类准备与确认"},
    {"point": "数据库写操作 / 迁移 / 不可逆动作", "reason": "写集、事务、迁移/回滚、删除白名单与不可逆操作须人类审批"},
    {"point": "合并 / 发布 / 生产变更", "reason": "自动完成不等于自动审批；合并、发布与生产变更须人类审批"},
    {"point": "信任阶段升级 / 超过建议并行上限 / 批量创建 worker 线程", "reason": "Stage 4/5 或扩大并行规模须人类批准；默认不自动开线程、不消耗额度"},
    {"point": "最终人类验收", "reason": "零缺陷且证据齐全后提交人类验收；机器退出码 0 不代表业务验收/生产放行"},
]


class SwarmError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def blocker(code: str, message: str, severity: str = "high") -> Dict[str, str]:
    return {"code": code, "severity": severity, "message": message}


def normalize_rel_path(value: str, label: str = "路径") -> str:
    s = value.strip().replace("\\", "/")
    if not s or s.startswith("/") or re.match(r"^[A-Za-z]:", s) or s.startswith("//"):
        raise SwarmError("E_PATH", "%s 必须是 --root 内的相对路径" % label)
    parts = [p for p in s.split("/") if p not in ("", ".")]
    if not parts or ".." in parts:
        raise SwarmError("E_PATH", "%s 必须是 --root 内的相对路径（不允许 ..）" % label)
    return "/".join(parts)


def normalize_out_arg(value: str) -> str:
    return normalize_rel_path(value, "--out")


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve(strict=False).relative_to(parent.resolve(strict=False))
        return True
    except ValueError:
        return False


def read_text_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_harness_arg(value: str) -> str:
    key = (value or "").strip().lower()
    if key not in HARNESS_ALIASES:
        raise SwarmError(
            "E_HARNESS",
            "--harness 取值无效：%r；可用 auto / capy / generic / manual" % value,
        )
    return HARNESS_ALIASES[key]


def detect_harness_signals(env: Dict[str, str]) -> Dict[str, Any]:
    detected: List[Dict[str, str]] = []
    for mode_id, harness, var in HARNESS_ENV_SIGNALS:
        val = env.get(var)
        if isinstance(val, str) and val.strip():
            detected.append({"mode": mode_id, "harness": harness, "env_var": var})
    return {
        "signals": detected,
        "env_var_names": [d["env_var"] for d in detected],
        "harnesses": list(dict.fromkeys(d["harness"] for d in detected)),
        "modes": list(dict.fromkeys(d["mode"] for d in detected)),
    }


def select_execution_mode(requested: str, env: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    env_map = env if isinstance(env, dict) else os.environ
    normalized = normalize_harness_arg(requested or "auto")
    warnings: List[str] = []
    env_choice = (env_map.get("EFE_HARNESS") or "").strip()
    env_mode = ""
    if env_choice:
        key = env_choice.lower()
        if key in HARNESS_ALIASES:
            env_mode = HARNESS_ALIASES[key]
        else:
            warnings.append("环境变量 EFE_HARNESS=%r 无效，已忽略；可用 auto / capy / generic / manual" % env_choice)
    detected = detect_harness_signals(env_map)
    source = ""
    selected_key = ""
    basis = ""
    if normalized != "auto":
        selected_key = normalized
        source = "cli"
        basis = "--harness %s 显式选择" % normalized
    elif env_mode and env_mode != "auto":
        selected_key = env_mode
        source = "env"
        basis = "环境变量 EFE_HARNESS=%s 显式选择" % env_mode
    if not selected_key:
        if "capy_native" in detected["modes"]:
            selected_key = "capy"
            source = "auto_detect"
            capy_vars = [d["env_var"] for d in detected["signals"] if d["mode"] == "capy_native"]
            basis = "检测到 Capy 环境变量名（%s）；仅表示可能在 Capy 中，不确认 crew/thread 权限，也不代表已创建线程/worker" % (
                ", ".join(capy_vars))
        elif "generic_harness" in detected["modes"]:
            selected_key = "generic"
            source = "auto_detect"
            generic_vars = [d["env_var"] for d in detected["signals"] if d["mode"] == "generic_harness"]
            basis = "检测到 agent harness 环境变量名（%s）；具体并行/子任务能力由该 harness 决定，未确认" % (
                ", ".join(generic_vars))
        else:
            selected_key = "generic"
            source = "default"
            basis = "未检测到 Capy 或已知 harness 环境信号；默认推荐通用 agent harness 协议（不依赖 Capy）；若当前环境无并行/fresh agent 能力，按 manual_serial 串行执行并如实标注"
    return {
        "requested": normalized,
        "selected": selected_key,
        "selected_mode": HARNESS_MODE_IDS[selected_key],
        "selected_label": HARNESS_MODE_LABELS[HARNESS_MODE_IDS[selected_key]],
        "source": source,
        "basis": basis,
        "capability_confirmed": False,
        "requires_capy_tools": False,
        "detected_signals": detected["signals"],
        "detected_env_vars": detected["env_var_names"],
        "detected_harnesses": detected["harnesses"],
        "warnings": warnings,
        "note": "本工具只做显式选择或环境变量名提示，不探测权限、不调用平台 API、不创建线程/worker、不自动启动外部 CLI/agent；任何模式下都需用户确认派发且不得声称已创建 worker。",
    }


def safe_brief_filename(lane_id: str) -> str:
    raw = str(lane_id or "").strip()
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", raw).strip("._")
    if not slug:
        slug = "lane"
    return slug + ".md"


def assign_brief_filenames(lane_ids: Iterable[str]) -> Dict[str, str]:
    used: Set[str] = set()
    out: Dict[str, str] = {}
    for lane_id in lane_ids:
        base = safe_brief_filename(lane_id)
        stem = base[:-3] if base.endswith(".md") else base
        name = base
        n = 2
        while name.lower() in used:
            name = "%s-%d.md" % (stem, n)
            n += 1
        used.add(name.lower())
        out[lane_id] = name
    return out


def build_brief_file_content(lane_id: str, brief: str) -> str:
    marker_lane = safe_brief_filename(lane_id)[:-3]
    marker = "%s %s lane=%s -->" % (WORKER_BRIEF_MARKER_PREFIX, WORKER_BRIEF_MARKER_VERSION, marker_lane)
    return marker + "\n\n" + brief.rstrip() + "\n"


def is_generated_brief_file(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return text.startswith(WORKER_BRIEF_MARKER_PREFIX)


def cleanup_stale_briefs(briefs_dir: Path, keep_names: Set[str]) -> List[str]:
    removed: List[str] = []
    if not briefs_dir.is_dir():
        return removed
    for child in sorted(briefs_dir.iterdir()):
        if not child.is_file():
            continue
        if child.name in keep_names:
            continue
        if child.suffix.lower() != ".md":
            continue
        if not is_generated_brief_file(child):
            continue
        try:
            child.unlink()
            removed.append(child.name)
        except OSError:
            pass
    try:
        if not any(briefs_dir.iterdir()):
            briefs_dir.rmdir()
    except OSError:
        pass
    return removed


def load_json_file(path: Path) -> Tuple[Optional[Any], str]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), ""
    except Exception as exc:
        return None, str(exc)


def solution_hash_for_path(root: Path, rel_value: str) -> Tuple[Optional[str], str]:
    try:
        rel = normalize_rel_path(rel_value, "solution_path")
    except SwarmError:
        return None, "路径越界或非法"
    p = (root / rel).resolve(strict=False)
    if not is_within(p, root):
        return None, "路径越界"
    if p.is_file():
        return sha256_text(read_text_file(p)), ""
    if p.is_dir():
        parts: List[str] = []
        for child in sorted(p.rglob("*")):
            if child.is_file() and child.suffix.lower() in (".md", ".txt"):
                parts.append("## %s\n\n%s" % (child.relative_to(root).as_posix(), read_text_file(child)))
        if not parts:
            return None, "目录内没有 .md/.txt 方案文件"
        return sha256_text("\n\n".join(parts)), ""
    return None, "文件不存在"


def pattern_specificity(pattern: str) -> Tuple[int, int, int]:
    exact = 1 if ("*" not in pattern and "?" not in pattern) else 0
    literal = sum(1 for ch in pattern if ch not in "*?")
    return exact, literal, len(pattern)


def resolve_owner(rel_path: str, ownership: Iterable[Dict[str, Any]]) -> Optional[str]:
    path = rel_path.replace("\\", "/").lstrip("./")
    matches = []
    for item in ownership:
        pattern = item.get("pattern", "")
        if not pattern:
            continue
        if path == pattern or fnmatch.fnmatch(path, pattern):
            matches.append(item)
    if not matches:
        return None
    matches.sort(key=lambda it: pattern_specificity(it["pattern"]), reverse=True)
    return matches[0].get("owner")


def _pattern_literal_prefix(pattern: str) -> str:
    idx = len(pattern)
    for i, ch in enumerate(pattern):
        if ch in "*?[":
            idx = i
            break
    return pattern[:idx]


def patterns_overlap(a: str, b: str) -> bool:
    if a == b:
        return True
    if a.endswith("/**"):
        base = a[:-3]
        if b == base or b.startswith(base + "/"):
            return True
    if b.endswith("/**"):
        base = b[:-3]
        if a == base or a.startswith(base + "/"):
            return True
    if "*" not in a and "?" not in a and fnmatch.fnmatch(a, b):
        return True
    if "*" not in b and "?" not in b and fnmatch.fnmatch(b, a):
        return True
    pa = _pattern_literal_prefix(a)
    pb = _pattern_literal_prefix(b)
    if pa and pb:
        if pa == pb:
            return True
        if pa.endswith("/") and pb.startswith(pa):
            return True
        if pb.endswith("/") and pa.startswith(pb):
            return True
    return False


def evaluate_review(root: Path, review_rel: str) -> Dict[str, Any]:
    blockers: List[Dict[str, str]] = []
    pending: List[Dict[str, str]] = []
    path = root / review_rel
    info: Dict[str, Any] = {
        "path": review_rel,
        "present": path.is_file(),
        "valid": False,
        "tool": None,
        "gate_status": None,
        "conclusion_zh": "",
        "human_approved": False,
        "approved_by": "",
        "approved_at": "",
        "approval_source": "",
        "can_proceed_to_plan": False,
        "solution_path": None,
        "solution_sha256": "",
        "hash_verified": None,
        "hash_actual": "",
        "approval_stale": False,
        "findings_count": 0,
        "conflicts_count": 0,
    }
    if not path.is_file():
        blockers.append(blocker(
            "E_REVIEW_MISSING",
            "未找到技术方案审核结论 %s；须先运行 tools/efe_solution_review.py 并通过门禁且 human_approved=true" % review_rel,
        ))
        return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending}

    data, err = load_json_file(path)
    if err or not isinstance(data, dict):
        blockers.append(blocker("E_REVIEW_INVALID", "%s 不是有效 JSON 对象: %s" % (review_rel, err or "顶层不是对象")))
        return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending}

    info["valid"] = True
    info["tool"] = data.get("tool")
    if data.get("tool") != "efe_solution_review":
        blockers.append(blocker(
            "E_REVIEW_INVALID",
            "%s 的 tool=%r 不是 efe_solution_review；拒绝将非门禁文件当作方案审批" % (review_rel, data.get("tool")),
        ))
        return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending}

    findings = data.get("findings") if isinstance(data.get("findings"), list) else []
    conflicts = data.get("conflicts") if isinstance(data.get("conflicts"), list) else []
    gate = data.get("gate_status")
    human_approved = data.get("human_approved") is True
    can_proceed = data.get("can_proceed_to_plan") is True
    info.update({
        "gate_status": gate,
        "conclusion_zh": str(data.get("conclusion_zh") or ""),
        "human_approved": human_approved,
        "approved_by": str(data.get("approved_by") or ""),
        "approved_at": str(data.get("approved_at") or ""),
        "approval_source": str(data.get("approval_source") or ""),
        "can_proceed_to_plan": can_proceed,
        "solution_path": data.get("solution_path"),
        "solution_sha256": str(data.get("solution_sha256") or ""),
        "approval_stale": bool(data.get("approval_stale")),
        "findings_count": len(findings),
        "conflicts_count": len(conflicts),
    })

    if gate == "pending_human":
        if human_approved:
            blockers.append(blocker(
                "E_REVIEW_INCONSISTENT",
                "solution-review gate_status=pending_human 但 human_approved=true，状态矛盾；请重新运行 tools/efe_solution_review.py",
            ))
            return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending}
        pending.append({
            "item": "技术方案人工确认（human_approved）",
            "reason": "solution-review gate_status=pending_human（待补）：技术方案清单已通过但尚未获得人类确认；请人类审核技术方案/草案，并在 efe-input.json 或 solution-approval.json 显式写 human_approved: true（建议同时写 approved_by 与 solution_sha256），或运行 tools/efe_solution_review.py 时传 --human-approved --approved-by <确认人>；确认前不生成 worker brief、不创建 worker、不开始实现。",
            "action": "human_approve_solution",
        })
        return {"info": info, "state": "pending_human", "blockers": blockers, "pending": pending}

    if gate in ("fail", "missing", None, ""):
        blockers.append(blocker(
            "E_REVIEW_GATE_FAILED" if gate == "fail" else "E_REVIEW_MISSING_GATE",
            "solution-review 门禁未通过（gate_status=%s，结论=%s）；不得进入 swarm 调度，请先补齐/修正技术方案并重新运行 tools/efe_solution_review.py" % (
                gate or "missing", info["conclusion_zh"] or "-"),
        ))
        return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending}

    if gate != "pass":
        blockers.append(blocker("E_REVIEW_INVALID", "未知 gate_status=%r；拒绝派发" % gate))
        return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending}

    if not human_approved:
        pending.append({
            "item": "技术方案人工确认（human_approved）",
            "reason": "solution-review 门禁清单已通过，但 human_approved=false；请人类审核技术方案/草案并在 efe-input.json 或 solution-approval.json 显式写 human_approved: true（建议带 approved_by 与 solution_sha256），或运行 tools/efe_solution_review.py 时传 --human-approved --approved-by <确认人>；确认前不生成 worker brief、不创建 worker、不开始实现。",
            "action": "human_approve_solution",
        })
        return {"info": info, "state": "pending_human", "blockers": blockers, "pending": pending}

    if not can_proceed:
        blockers.append(blocker(
            "E_REVIEW_INCONSISTENT",
            "solution-review gate_status=pass 且 human_approved=true，但 can_proceed_to_plan=false；拒绝派发",
        ))
    if info["approval_stale"]:
        blockers.append(blocker(
            "E_APPROVAL_STALE",
            "solution-review 标记 approval_stale=true：人工确认的 solution_sha256 与当前方案不一致，需重新审核确认",
        ))
    high = [
        f for f in (findings + conflicts)
        if isinstance(f, dict) and str(f.get("severity", "high")).lower() in ("high", "blocker", "critical")
    ]
    if high:
        blockers.append(blocker(
            "E_REVIEW_INCONSISTENT",
            "solution-review gate_status=pass 但仍有 %d 条 high 级别 findings/conflicts；拒绝派发" % len(high),
        ))

    sol_path = info.get("solution_path")
    expected_hash = info.get("solution_sha256")
    if isinstance(sol_path, str) and sol_path.strip() and isinstance(expected_hash, str) and expected_hash.strip():
        actual, why = solution_hash_for_path(root, sol_path)
        info["hash_actual"] = actual or ""
        if actual is None:
            info["hash_verified"] = False
            blockers.append(blocker(
                "E_SOLUTION_UNVERIFIABLE",
                "无法核对已批准方案 %s（%s）；不能确认 human_approved 仍对应当前方案" % (sol_path, why),
            ))
        elif actual.lower() != expected_hash.strip().lower():
            info["hash_verified"] = False
            blockers.append(blocker(
                "E_APPROVAL_STALE",
                "当前方案 %s 的 SHA-256 与 solution-review 记录不一致（expected=%s actual=%s）；人工确认已过期，需重新审核确认" % (
                    sol_path, expected_hash.strip().lower(), actual),
            ))
        else:
            info["hash_verified"] = True
    elif isinstance(sol_path, str) and sol_path.strip():
        info["hash_verified"] = None

    if blockers:
        return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending}
    return {"info": info, "state": "ok", "blockers": blockers, "pending": pending}


def _valid_pos_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def validate_plan(plan: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, str]]]:
    blockers: List[Dict[str, str]] = []
    lanes_raw = plan.get("lanes")
    if not isinstance(lanes_raw, list) or not lanes_raw:
        blockers.append(blocker("E_PLAN_NO_LANES", "worker-plan 未包含任何 lane；不生成 worker brief"))
        return None, blockers

    lanes: List[Dict[str, Any]] = []
    lane_map: Dict[str, Dict[str, Any]] = {}
    for idx, raw in enumerate(lanes_raw):
        if not isinstance(raw, dict):
            blockers.append(blocker("E_PLAN_INVALID_LANE", "worker-plan lanes[%d] 不是对象" % idx))
            continue
        lid = raw.get("id")
        if not isinstance(lid, str) or not lid.strip():
            blockers.append(blocker("E_PLAN_INVALID_LANE", "worker-plan lanes[%d] 缺少有效 id" % idx))
            continue
        lid = lid.strip()
        if lid in lane_map:
            blockers.append(blocker("E_PLAN_INVALID_LANE", "worker-plan lane id 重复: %s" % lid))
            continue
        group = raw.get("group")
        if group not in GROUP_TO_TYPE:
            blockers.append(blocker(
                "E_PLAN_INVALID_LANE",
                "lane %s 的 group=%r 不在 implementation/verification/integrate/review 中" % (lid, group),
            ))
            continue
        wave = raw.get("wave")
        if isinstance(wave, bool) or not isinstance(wave, int) or wave < 1:
            blockers.append(blocker("E_PLAN_INVALID_LANE", "lane %s 的 wave 必须是 >=1 的整数" % lid))
            continue
        owns_raw = raw.get("owns")
        if not isinstance(owns_raw, list):
            blockers.append(blocker("E_PLAN_INVALID_LANE", "lane %s 缺少 owns 列表" % lid))
            continue
        owns: List[str] = []
        for pat in owns_raw:
            if not isinstance(pat, str) or not pat.strip():
                blockers.append(blocker("E_PLAN_INVALID_LANE", "lane %s 的 owns 含空/非字符串模式" % lid))
                continue
            p = pat.strip().replace("\\", "/")
            if p not in owns:
                owns.append(p)
        if not owns:
            blockers.append(blocker("E_LANE_NO_OWNERSHIP", "lane %s 没有独占文件范围（owns 为空）" % lid))
        deps_raw = raw.get("depends_on")
        if deps_raw is None:
            deps_raw = []
        if not isinstance(deps_raw, list) or any(not isinstance(d, str) or not d.strip() for d in deps_raw):
            blockers.append(blocker("E_PLAN_INVALID_LANE", "lane %s 的 depends_on 必须是字符串列表" % lid))
            deps: List[str] = []
        else:
            deps = [d.strip() for d in deps_raw]
        gates_raw = raw.get("gates")
        if gates_raw is None:
            gates_raw = []
        if not isinstance(gates_raw, list) or any(not isinstance(g, str) for g in gates_raw):
            blockers.append(blocker("E_PLAN_INVALID_LANE", "lane %s 的 gates 必须是字符串列表" % lid))
            gates: List[str] = []
        else:
            gates = [g.strip() for g in gates_raw if g.strip()]
        evidence_raw = raw.get("evidence")
        if not isinstance(evidence_raw, list):
            blockers.append(blocker("E_LANE_NO_EVIDENCE", "lane %s 缺少必须证据（evidence 为空）" % lid))
            evidence: List[str] = []
        else:
            evidence = [e.strip() for e in evidence_raw if isinstance(e, str) and e.strip()]
            if not evidence:
                blockers.append(blocker("E_LANE_NO_EVIDENCE", "lane %s 缺少必须证据（evidence 为空）" % lid))
        must_not_edit_raw = raw.get("must_not_edit")
        if must_not_edit_raw is None:
            must_not_edit_raw = []
        if not isinstance(must_not_edit_raw, list):
            must_not_edit: List[str] = []
        else:
            must_not_edit = [x.strip() for x in must_not_edit_raw if isinstance(x, str) and x.strip()]
        lane = {
            "id": lid,
            "group": group,
            "worker_type": GROUP_TO_TYPE[group],
            "role": str(raw.get("role") or group),
            "name": str(raw.get("name") or lid),
            "scope": str(raw.get("scope") or ""),
            "wave": wave,
            "depends_on": deps,
            "owns": owns,
            "gates": gates,
            "evidence": evidence,
            "must_not_edit": must_not_edit,
            "review_owner": str(raw.get("review_owner") or ""),
            "branch_suggestion": str(raw.get("branch_suggestion") or ("feat/" + lid)),
            "worktree_suggestion": str(raw.get("worktree_suggestion") or ("../worktrees/" + lid)),
            "_index": idx,
        }
        lanes.append(lane)
        lane_map[lid] = lane

    if blockers:
        return None, blockers

    for lane in lanes:
        for dep in lane["depends_on"]:
            if dep == lane["id"]:
                blockers.append(blocker("E_PLAN_DEPENDENCY_SELF", "lane %s 依赖自身" % lane["id"]))
            elif dep not in lane_map:
                blockers.append(blocker("E_PLAN_DEPENDENCY_UNKNOWN", "lane %s 依赖未知 lane: %s" % (lane["id"], dep)))
            elif lane_map[dep]["wave"] >= lane["wave"]:
                blockers.append(blocker(
                    "E_PLAN_DEPENDENCY_WAVE",
                    "lane %s（wave %d）依赖 %s（wave %d）：依赖必须位于更早波次" % (
                        lane["id"], lane["wave"], dep, lane_map[dep]["wave"]),
                ))

    def find_cycle() -> Optional[List[str]]:
        state: Dict[str, int] = {}
        stack: List[str] = []

        def dfs(node: str) -> Optional[List[str]]:
            state[node] = 1
            stack.append(node)
            for dep in lane_map[node]["depends_on"]:
                if dep not in lane_map:
                    continue
                if state.get(dep) == 1:
                    return stack[stack.index(dep):] + [dep]
                if state.get(dep, 0) == 0:
                    res = dfs(dep)
                    if res:
                        return res
            stack.pop()
            state[node] = 2
            return None

        for node in lane_map:
            if state.get(node, 0) == 0:
                res = dfs(node)
                if res:
                    return res
        return None

    cycle = find_cycle()
    if cycle:
        blockers.append(blocker("E_PLAN_DEPENDENCY_CYCLE", "lane 依赖存在环: %s" % " -> ".join(cycle)))

    waves_raw = plan.get("waves")
    waves: List[Dict[str, Any]] = []
    if not isinstance(waves_raw, list) or not waves_raw:
        blockers.append(blocker("E_PLAN_INVALID_WAVES", "worker-plan 缺少 waves 列表"))
    else:
        seen_wave_nums: Set[int] = set()
        covered: Set[str] = set()
        for widx, raw_wave in enumerate(waves_raw):
            if not isinstance(raw_wave, dict):
                blockers.append(blocker("E_PLAN_INVALID_WAVES", "waves[%d] 不是对象" % widx))
                continue
            wno = raw_wave.get("wave")
            if isinstance(wno, bool) or not isinstance(wno, int) or wno < 1:
                blockers.append(blocker("E_PLAN_INVALID_WAVES", "waves[%d] 缺少有效 wave 编号" % widx))
                continue
            if wno in seen_wave_nums:
                blockers.append(blocker("E_PLAN_INVALID_WAVES", "waves 中 wave %d 重复" % wno))
                continue
            seen_wave_nums.add(wno)
            wlanes = raw_wave.get("lanes")
            if not isinstance(wlanes, list) or not wlanes:
                blockers.append(blocker("E_PLAN_INVALID_WAVES", "wave %d 缺少 lanes" % wno))
                continue
            clean_lanes: List[str] = []
            for lid in wlanes:
                if not isinstance(lid, str) or lid not in lane_map:
                    blockers.append(blocker("E_PLAN_INVALID_WAVES", "wave %d 引用未知 lane: %r" % (wno, lid)))
                    continue
                if lid in covered:
                    blockers.append(blocker("E_PLAN_INVALID_WAVES", "lane %s 在 waves 中出现多次" % lid))
                    continue
                if lane_map[lid]["wave"] != wno:
                    blockers.append(blocker(
                        "E_PLAN_INVALID_WAVES",
                        "lane %s 的 wave=%d 与所在 wave %d 不一致" % (lid, lane_map[lid]["wave"], wno),
                    ))
                covered.add(lid)
                clean_lanes.append(lid)
            wdeps_raw = raw_wave.get("depends_on")
            if wdeps_raw is None:
                wdeps_raw = []
            if not isinstance(wdeps_raw, list) or any(not isinstance(d, str) for d in wdeps_raw):
                blockers.append(blocker("E_PLAN_INVALID_WAVES", "wave %d 的 depends_on 必须是字符串列表" % wno))
                wdeps: List[str] = []
            else:
                wdeps = [d.strip() for d in wdeps_raw if d.strip()]
            for dep in wdeps:
                if dep not in lane_map:
                    blockers.append(blocker("E_PLAN_INVALID_WAVES", "wave %d 依赖未知 lane: %s" % (wno, dep)))
                elif lane_map[dep]["wave"] >= wno:
                    blockers.append(blocker(
                        "E_PLAN_INVALID_WAVES",
                        "wave %d 依赖 %s（wave %d）：依赖必须位于更早波次" % (wno, dep, lane_map[dep]["wave"]),
                    ))
            waves.append({
                "wave": wno,
                "name": str(raw_wave.get("name") or ("Wave %d" % wno)),
                "parallel": bool(raw_wave.get("parallel", len(clean_lanes) > 1)),
                "lanes": clean_lanes,
                "depends_on": list(dict.fromkeys(wdeps)),
            })
        for lane in lanes:
            if lane["id"] not in covered:
                blockers.append(blocker("E_PLAN_INVALID_WAVES", "lane %s 未出现在 waves 中" % lane["id"]))
        waves.sort(key=lambda x: x["wave"])

    ownership_raw = plan.get("ownership")
    ownership: List[Dict[str, str]] = []
    if not isinstance(ownership_raw, list) or not ownership_raw:
        blockers.append(blocker("E_OWNERSHIP_MISSING", "worker-plan 缺少 ownership 文件所有权表"))
    else:
        seen_pat: Dict[str, str] = {}
        for oidx, raw_o in enumerate(ownership_raw):
            if not isinstance(raw_o, dict):
                blockers.append(blocker("E_OWNERSHIP_INVALID", "ownership[%d] 不是对象" % oidx))
                continue
            pat = raw_o.get("pattern")
            owner = raw_o.get("owner")
            if not isinstance(pat, str) or not pat.strip():
                blockers.append(blocker("E_OWNERSHIP_INVALID", "ownership[%d] 缺少有效 pattern" % oidx))
                continue
            if not isinstance(owner, str) or not owner.strip():
                blockers.append(blocker("E_OWNERSHIP_INVALID", "ownership[%d] 缺少有效 owner" % oidx))
                continue
            pat = pat.strip().replace("\\", "/")
            owner = owner.strip()
            if pat in seen_pat:
                if seen_pat[pat] != owner:
                    blockers.append(blocker(
                        "E_OWNERSHIP_CONFLICT",
                        "文件所有权冲突：%s 同时归属 %s 与 %s（一个文件只能有一个 owner）" % (pat, seen_pat[pat], owner),
                    ))
                continue
            seen_pat[pat] = owner
            ownership.append({"pattern": pat, "owner": owner, "note": str(raw_o.get("note") or "")})
        lane_ids = set(lane_map.keys())
        for o in ownership:
            if o["owner"] not in lane_ids:
                blockers.append(blocker(
                    "E_OWNERSHIP_UNKNOWN_OWNER",
                    "ownership 模式 %s 的 owner=%s 不是有效 lane" % (o["pattern"], o["owner"]),
                ))
        owner_map = {o["pattern"]: o["owner"] for o in ownership}
        for lane in lanes:
            for pat in lane["owns"]:
                if pat not in owner_map:
                    blockers.append(blocker(
                        "E_OWNERSHIP_MISSING",
                        "lane %s 的 owns 模式 %s 未在 ownership 表登记" % (lane["id"], pat),
                    ))
                elif owner_map[pat] != lane["id"]:
                    blockers.append(blocker(
                        "E_OWNERSHIP_CONFLICT",
                        "lane %s 声明 owns %s，但 ownership 表归属 %s" % (lane["id"], pat, owner_map[pat]),
                    ))

    def ancestors(lid: str) -> Set[str]:
        out: Set[str] = set()
        stack = list(lane_map[lid]["depends_on"]) if lid in lane_map else []
        while stack:
            dep = stack.pop()
            if dep in out or dep not in lane_map:
                continue
            out.add(dep)
            stack.extend(lane_map[dep]["depends_on"])
        return out

    dev_lanes = [l for l in lanes if l["group"] == "implementation"]
    test_lanes = [l for l in lanes if l["group"] == "verification"]
    review_lanes = [l for l in lanes if l["group"] == "review"]
    integrate_lanes = [l for l in lanes if l["group"] == "integrate"]
    if dev_lanes and not test_lanes:
        blockers.append(blocker("E_TEST_WORKER_MISSING", "存在开发 lane 但缺少独立测试/验证 worker（实现与测试分离）"))
    if not review_lanes:
        blockers.append(blocker("E_REVIEW_WORKER_MISSING", "缺少独立审核 worker（实现与审核分离）"))
    if not integrate_lanes:
        blockers.append(blocker("E_INTEGRATION_WORKER_MISSING", "缺少集成/汇合 worker（交叉回归 owner）"))

    conv_raw = plan.get("convergence")
    convergence = conv_raw if isinstance(conv_raw, dict) else {}
    conv_owner = convergence.get("owner") if isinstance(convergence.get("owner"), str) else ""
    conv_owner = conv_owner.strip()
    if not conv_owner or conv_owner not in lane_map:
        blockers.append(blocker("E_CONVERGENCE_OWNER_MISSING", "worker-plan convergence.owner 缺失或不是有效 lane"))
    elif integrate_lanes and lane_map[conv_owner]["group"] != "integrate":
        blockers.append(blocker("E_CONVERGENCE_OWNER_INVALID", "convergence.owner=%s 不是集成/汇合 lane" % conv_owner))

    if conv_owner in lane_map:
        conv_anc = ancestors(conv_owner)
        for lane in dev_lanes + test_lanes:
            if lane["id"] not in conv_anc:
                blockers.append(blocker(
                    "E_INTEGRATION_DEPENDENCY_MISSING",
                    "汇合 owner %s 必须（直接或间接）依赖 %s 完成后才能集成" % (conv_owner, lane["id"]),
                ))
    if dev_lanes:
        for lane in test_lanes:
            anc = ancestors(lane["id"])
            if not any(d["id"] in anc for d in dev_lanes):
                blockers.append(blocker(
                    "E_TEST_DEPENDENCY_MISSING",
                    "测试 worker %s 必须依赖至少一个开发 lane（在实现完成后测试）" % lane["id"],
                ))
    if conv_owner in lane_map:
        for lane in review_lanes:
            if conv_owner not in ancestors(lane["id"]):
                blockers.append(blocker(
                    "E_REVIEW_DEPENDENCY_MISSING",
                    "审核 worker %s 必须依赖汇合 owner %s（汇合后独立审核）" % (lane["id"], conv_owner),
                ))

    for lane in lanes:
        if lane["group"] == "review":
            continue
        ro = lane["review_owner"]
        if not ro:
            blockers.append(blocker("E_REVIEW_OWNER_MISSING", "lane %s 缺少 review_owner（须独立审核）" % lane["id"]))
        elif ro == lane["id"]:
            blockers.append(blocker("E_SELF_REVIEW", "lane %s 的 review_owner 指向自身：实现/集成者不得审核自己" % lane["id"]))
        elif ro in lane_map and lane_map[ro]["group"] != "review":
            blockers.append(blocker("E_REVIEW_OWNER_INVALID", "lane %s 的 review_owner=%s 不是独立审核 lane" % (lane["id"], ro)))

    for i in range(len(lanes)):
        for j in range(i + 1, len(lanes)):
            a, b = lanes[i], lanes[j]
            groups = {a["group"], b["group"]}
            if groups == {"integrate", "review"}:
                continue
            separation_overlap: List[Tuple[str, str]] = []
            equal_overlap: List[Tuple[str, str]] = []
            for pa in a["owns"]:
                for pb in b["owns"]:
                    if not patterns_overlap(pa, pb):
                        continue
                    if "implementation" in groups and ({"verification", "review"} & groups):
                        separation_overlap.append((pa, pb))
                    elif pattern_specificity(pa) == pattern_specificity(pb):
                        equal_overlap.append((pa, pb))
            if separation_overlap:
                detail = ", ".join("%s <-> %s" % x for x in separation_overlap[:3])
                blockers.append(blocker(
                    "E_IMPL_SEPARATION_OVERLAP",
                    "实现 lane %s 与 %s 的文件范围重叠：%s；实现与测试/审核必须分离且一个文件一个 owner" % (
                        a["id"], b["id"], detail),
                ))
            if equal_overlap:
                detail = ", ".join("%s <-> %s" % x for x in equal_overlap[:3])
                blockers.append(blocker(
                    "E_LANE_OWNERSHIP_OVERLAP",
                    "lane %s 与 %s 的文件范围同等优先级重叠：%s；一个文件只能有一个 owner" % (a["id"], b["id"], detail),
                ))

    parallelism_raw = plan.get("parallelism") if isinstance(plan.get("parallelism"), dict) else {}
    suggested = plan.get("suggested_max_parallel")
    policy_cap = parallelism_raw.get("cap")
    caps = [v for v in (suggested, policy_cap) if _valid_pos_int(v)]
    if not caps:
        blockers.append(blocker(
            "E_PLAN_INVALID_PARALLELISM",
            "worker-plan 缺少有效并行上限（suggested_max_parallel / parallelism.cap 必须 >=1）",
        ))
        max_active = 0
    else:
        max_active = min(caps)

    addendum: List[Dict[str, str]] = []
    for lane in lanes:
        addendum.append({
            "pattern": "workers/%s/**" % lane["id"],
            "owner": lane["id"],
            "note": "swarm worker 报告/日志独占目录（swarm 调度附加所有权）",
        })
    owner_map = {o["pattern"]: o["owner"] for o in ownership}
    for a in addendum:
        if a["pattern"] in owner_map and owner_map[a["pattern"]] != a["owner"]:
            blockers.append(blocker(
                "E_REPORT_PATH_CONFLICT",
                "swarm 报告目录 %s 与 worker-plan ownership 冲突（owner=%s）" % (a["pattern"], owner_map[a["pattern"]]),
            ))
    combined_ownership = list(ownership) + [a for a in addendum if a["pattern"] not in owner_map]

    report_paths: Dict[str, str] = {}
    for lane in lanes:
        if lane["group"] == "review":
            candidates = ["verification/review/review-report.md", "reports/review-report.md"]
        elif lane["group"] == "integrate":
            candidates = ["verification/integration/report.md", "reports/integration-report.md"]
        else:
            candidates = []
        chosen = ""
        for cand in candidates:
            if resolve_owner(cand, combined_ownership) == lane["id"]:
                chosen = cand
                break
        if not chosen:
            chosen = "workers/%s/report.md" % lane["id"]
        owner = resolve_owner(chosen, combined_ownership)
        if owner != lane["id"]:
            blockers.append(blocker(
                "E_REPORT_PATH_CONFLICT",
                "lane %s 的报告路径 %s 归属 %s，不是本 lane；一个文件一个 owner" % (lane["id"], chosen, owner),
            ))
        report_paths[lane["id"]] = chosen

    if blockers:
        return None, blockers

    validated = {
        "lanes": lanes,
        "lane_map": lane_map,
        "waves": waves,
        "ownership": ownership,
        "ownership_addendum": addendum,
        "combined_ownership": combined_ownership,
        "convergence": convergence,
        "convergence_owner": conv_owner,
        "report_paths": report_paths,
        "max_active_workers": max_active,
        "parallelism_raw": parallelism_raw,
        "suggested_max_parallel": suggested if _valid_pos_int(suggested) else max_active,
        "policy_cap": policy_cap if _valid_pos_int(policy_cap) else None,
        "trust_stage": parallelism_raw.get("trust_stage"),
        "stage_cap": parallelism_raw.get("stage_cap"),
        "basis": str(parallelism_raw.get("basis") or ""),
    }
    return validated, blockers


def evaluate_plan(
    root: Path,
    plan_rel: str,
    review_state: str,
) -> Dict[str, Any]:
    blockers: List[Dict[str, str]] = []
    pending: List[Dict[str, str]] = []
    path = root / plan_rel
    info: Dict[str, Any] = {
        "path": plan_rel,
        "present": path.is_file(),
        "valid": False,
        "tool": None,
        "status": None,
        "solution_gate_satisfied": False,
        "lanes_count": 0,
        "waves_count": 0,
        "effective_profiles": [],
        "suggested_max_parallel": 0,
    }
    if not path.is_file():
        blockers.append(blocker(
            "E_PLAN_MISSING",
            "未找到 worker-plan %s；须在 solution-review 通过且 human_approved=true 后运行 tools/efe_plan.py 生成" % plan_rel,
        ))
        return {"info": info, "state": "missing", "blockers": blockers, "pending": pending, "plan": None, "validated": None}

    data, err = load_json_file(path)
    if err or not isinstance(data, dict):
        blockers.append(blocker("E_PLAN_INVALID", "%s 不是有效 JSON 对象: %s" % (plan_rel, err or "顶层不是对象")))
        return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending, "plan": None, "validated": None}

    info["valid"] = True
    info["tool"] = data.get("tool")
    if data.get("tool") != "efe_plan":
        blockers.append(blocker(
            "E_PLAN_INVALID",
            "%s 的 tool=%r 不是 efe_plan；拒绝将非调度计划文件当作 worker-plan" % (plan_rel, data.get("tool")),
        ))
        return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending, "plan": None, "validated": None}

    status = data.get("status")
    info["status"] = status
    lanes_raw = data.get("lanes") if isinstance(data.get("lanes"), list) else []
    waves_raw = data.get("waves") if isinstance(data.get("waves"), list) else []
    info["lanes_count"] = len(lanes_raw)
    info["waves_count"] = len(waves_raw)
    info["solution_gate_satisfied"] = data.get("solution_gate_satisfied") is True
    info["effective_profiles"] = [p for p in (data.get("effective_profiles") or []) if isinstance(p, str)]
    info["suggested_max_parallel"] = data.get("suggested_max_parallel") if _valid_pos_int(data.get("suggested_max_parallel")) else 0

    if status != "ready":
        blockers.append(blocker(
            "E_PLAN_NOT_READY",
            "worker-plan status=%s（非 ready）；须先补齐待补项并通过 solution-review 门禁+human_approved 后重新运行 tools/efe_plan.py" % status,
        ))
        return {"info": info, "state": "not_ready", "blockers": blockers, "pending": pending, "plan": data, "validated": None}

    if data.get("solution_gate_satisfied") is not True:
        blockers.append(blocker(
            "E_PLAN_GATE_NOT_SATISFIED",
            "worker-plan solution_gate_satisfied=false；该计划不是基于已通过且人工确认的技术方案生成",
        ))
        return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending, "plan": data, "validated": None}

    inputs = data.get("inputs") if isinstance(data.get("inputs"), dict) else {}
    plan_review = inputs.get("solution_review") if isinstance(inputs.get("solution_review"), dict) else None
    if plan_review is not None:
        if (plan_review.get("present") is False
                or plan_review.get("gate_status") != "pass"
                or plan_review.get("human_approved") is not True
                or plan_review.get("can_proceed_to_plan") is not True):
            blockers.append(blocker(
                "E_PLAN_GATE_MISMATCH",
                "worker-plan 记录的 solution_review 状态不一致（gate_status=%s，human_approved=%s，can_proceed_to_plan=%s）；须在门禁通过且 human_approved=true 后重新生成 worker-plan" % (
                    plan_review.get("gate_status"),
                    str(plan_review.get("human_approved")).lower(),
                    str(plan_review.get("can_proceed_to_plan")).lower(),
                ),
            ))
            return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending, "plan": data, "validated": None}

    if review_state != "ok":
        blockers.append(blocker(
            "E_PLAN_GATE_MISMATCH",
            "worker-plan status=ready 但当前 solution-review 未满足门禁+人工确认（state=%s）；拒绝派发" % review_state,
        ))
        return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending, "plan": data, "validated": None}

    validated, v_blockers = validate_plan(data)
    if v_blockers or validated is None:
        blockers.extend(v_blockers or [blocker("E_PLAN_INVALID", "worker-plan 结构校验失败")])
        return {"info": info, "state": "blocked", "blockers": blockers, "pending": pending, "plan": data, "validated": None}

    info["lanes_count"] = len(validated["lanes"])
    info["waves_count"] = len(validated["waves"])
    info["suggested_max_parallel"] = validated["suggested_max_parallel"]
    return {"info": info, "state": "ok", "blockers": [], "pending": pending, "plan": data, "validated": validated}


def summarize_preflight(root: Path, out_rel: str, plan: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    path_rel = (Path(out_rel) / "preflight.json").as_posix()
    data: Optional[Dict[str, Any]] = None
    source = ""
    if (root / path_rel).is_file():
        loaded, _err = load_json_file(root / path_rel)
        if isinstance(loaded, dict) and loaded.get("tool") == "efe_preflight":
            data = loaded
            source = path_rel
    if data is None and isinstance(plan, dict):
        inputs = plan.get("inputs") if isinstance(plan.get("inputs"), dict) else {}
        pf = inputs.get("preflight") if isinstance(inputs.get("preflight"), dict) else None
        if pf and pf.get("present"):
            data = {
                "status": pf.get("status"),
                "summary": {
                    "missing_required": pf.get("missing_required") or [],
                    "missing_optional": pf.get("missing_optional") or [],
                    "warnings": pf.get("warnings") or [],
                },
            }
            source = str(pf.get("path") or "worker-plan.inputs.preflight")
    if data is None:
        return {
            "present": False,
            "path": path_rel,
            "source": "",
            "status": "",
            "missing_required": [],
            "missing_optional": [],
            "warnings": ["未发现 preflight.json；缺失工具时记 BLOCKED_TOOL/降级说明，不伪造 PASS"],
            "note": "未运行工具前置检查（建议先运行 tools/efe_preflight.py）",
        }
    summary = data.get("summary") if isinstance(data.get("summary"), dict) else {}

    def names(items: Any) -> List[str]:
        out: List[str] = []
        if not isinstance(items, list):
            return out
        for item in items:
            if isinstance(item, dict):
                n = item.get("name") or item.get("id")
                if n:
                    out.append(str(n))
            elif isinstance(item, str) and item.strip():
                out.append(item.strip())
        return out

    status = str(data.get("status") or summary.get("status") or "")
    req = names(summary.get("missing_required"))
    opt = names(summary.get("missing_optional"))
    raw_warnings = summary.get("warnings") or data.get("warnings") or []
    warnings = [
        w if isinstance(w, str) else json.dumps(w, ensure_ascii=False)
        for w in (raw_warnings if isinstance(raw_warnings, list) else [raw_warnings])
    ]
    note = ""
    if status == "blocked":
        note = "preflight 状态 blocked：缺失必需/按栈需要工具（%s）；相关验证记 BLOCKED_TOOL/降级说明，不把工具缺失当业务失败、不伪造 PASS" % (
            ", ".join(req) or "见 preflight.md")
    elif status == "degraded":
        note = "preflight 状态 degraded：未检测到可选/按栈需要工具（%s）；按需安装或使用替代工具，缺失项记 BLOCKED_TOOL/降级说明" % (
            ", ".join(opt[:8]) or "见 preflight.md")
    elif status == "ready":
        note = "preflight 状态 ready；仍需对缺失/平台限制工具按 BLOCKED_TOOL/降级说明处理"
    return {
        "present": True,
        "path": path_rel,
        "source": source,
        "status": status,
        "missing_required": req,
        "missing_optional": opt,
        "warnings": warnings,
        "note": note,
    }


def profile_root_for(plan: Dict[str, Any], gate: str) -> str:
    signals = plan.get("signals") if isinstance(plan.get("signals"), dict) else {}
    roots = signals.get("profile_roots") if isinstance(signals.get("profile_roots"), dict) else {}
    rel = roots.get(gate)
    if isinstance(rel, str) and rel.strip() and rel.strip() != ".":
        return rel.strip().replace("\\", "/")
    return "."


def build_acceptance_commands(lane: Dict[str, Any], plan: Dict[str, Any], validated: Dict[str, Any]) -> List[Dict[str, Any]]:
    cmds: List[Dict[str, Any]] = []
    seen: Set[str] = set()

    def add(kind: str, command: str, required: bool, note: str) -> None:
        if command in seen:
            return
        seen.add(command)
        cmds.append({"kind": kind, "command": command, "required": required, "note": note})

    gates = lane.get("gates") or []
    for gate in gates:
        if gate in PROFILE_ORDER:
            rel = profile_root_for(plan, gate)
            add(
                "profile",
                "python3 profiles/%s/check.py --root %s --json" % (gate, rel),
                True,
                "在 EFE 工具仓运行该 profile 检查（按实际安装位置替换 profiles/ 路径）；目标 profile root=`%s`" % rel,
            )
    if "fence_profiles" in gates:
        if lane["group"] in ("integrate", "review") or lane["id"] == validated["convergence_owner"]:
            add(
                "fence_profiles",
                "python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --expected-head <被测 head SHA> --json",
                True,
                "统一 profile 入口正式验收（显式 --require-acceptance）；退出码 0 仅表示材料/必跑项通过，仍须独立审核与人类验收",
            )
        else:
            add(
                "fence_profiles",
                "python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --json",
                True,
                "统一 profile 入口预检（不启用 --require-acceptance）；用于本 lane 自检，不替代汇合后的正式验收",
            )
    if "fence_gate" in gates:
        add(
            "fence_gate",
            "python3 tools/fence_gate.py --root . --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --expected-head <被测 head SHA> --json",
            True,
            "材料门校验（只看材料，不执行必跑项）；退出码 0 不等于业务验收/合并批准",
        )
    add(
        "project",
        "<项目已有且授权的 typecheck/lint/单测/build 命令；记录命令、版本、被测 head 与原始输出>",
        True,
        "仅运行项目已有且授权的本地只读/安全命令；不执行未知脚本；无法运行时记 BLOCKED/未测，不伪造 PASS",
    )
    return cmds


def build_cross_regression_commands(plan: Dict[str, Any], effective_profiles: List[str]) -> List[str]:
    cmds: List[str] = [
        "python3 tools/fence_profiles.py --root . --manifest fence-profiles.json --require-acceptance --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --expected-head <被测 head SHA> --json",
        "python3 tools/fence_gate.py --root . --decision verification/<lane>/<slice>/QUALITY_GATE_DECISION.json --expected-head <被测 head SHA> --json",
    ]
    for prof in effective_profiles:
        if prof in PROFILE_ORDER:
            rel = profile_root_for(plan, prof)
            cmd = "python3 profiles/%s/check.py --root %s --json" % (prof, rel)
            if cmd not in cmds:
                cmds.append(cmd)
    return cmds


def build_human_approval_points(plan: Optional[Dict[str, Any]]) -> List[Dict[str, str]]:
    pts: List[Dict[str, str]] = []
    if isinstance(plan, dict) and isinstance(plan.get("human_approval_points"), list):
        for p in plan["human_approval_points"]:
            if isinstance(p, dict) and p.get("point"):
                pts.append({"point": str(p["point"]), "reason": str(p.get("reason") or "")})
    for p in DEFAULT_HUMAN_APPROVAL_POINTS:
        if not any(x["point"] == p["point"] for x in pts):
            pts.append(dict(p))
    if not any("swarm 派发确认" in x["point"] for x in pts):
        pts.append({
            "point": "创建 worker 线程（swarm 派发确认）",
            "reason": "swarm-dispatch 只生成调度清单；Captain 须在具备 Capy crew/thread 权限且用户明确确认后，按波次/批次用 tools.thread.create 创建 worker，并用 tools.message.agent 派发 brief；默认不自动开线程、不消耗额度。",
        })
    if not any("合并" in x["point"] and "发布" in x["point"] for x in pts):
        pts.append({
            "point": "合并 / 发布 / 生产变更（人类审批）",
            "reason": "swarm 不自动合并/发布/写生产/写库；集成与交叉回归后由人类审批合并与发布。",
        })
    return pts


def build_risks(plan: Optional[Dict[str, Any]], preflight: Dict[str, Any]) -> List[Dict[str, str]]:
    risks: List[Dict[str, str]] = []
    if isinstance(plan, dict) and isinstance(plan.get("risks"), list):
        for r in plan["risks"]:
            if isinstance(r, dict) and r.get("risk"):
                risks.append({"risk": str(r["risk"]), "mitigation": str(r.get("mitigation") or "")})
    if preflight.get("present") and preflight.get("status") in ("blocked", "degraded"):
        names = preflight.get("missing_required") or preflight.get("missing_optional")[:8]
        risks.append({
            "risk": "工具前置检查 %s：%s" % (preflight.get("status"), ", ".join(names) or "见 preflight.md"),
            "mitigation": preflight.get("note") or "缺失工具记 BLOCKED_TOOL/降级，不伪造 PASS",
        })
    risks.extend([
        {
            "risk": "worker 线程排队/并发超限或平台额度不足",
            "mitigation": "按波次/批次与并行上限派发；排队时等待回收，不重复创建、不伪造完成；非 Capy 环境按同一 dispatch_batches 顺序分发或串行执行；失败按重试策略处理，仍失败 BLOCKED 上报人类",
        },
        {
            "risk": "worker 失败/缺证被误当通过",
            "mitigation": "每个 worker 按 report_path 回报原始命令/退出码/证据路径/被测 head；报告缺失/失败/未测/partial/BLOCKED_TOOL 不得当作完成；integrator 汇合重建同一版本跑交叉回归；independent-reviewer 独立复核；失败/未测/模拟/待人工分列，不伪造 PASS",
        },
        {
            "risk": "共享文件或报告路径冲突",
            "mitigation": "一个文件一个 owner；dev/test 报告写 workers/<lane>/（swarm 附加独占所有权）；integrator 单写端维护 verification/** 与交付汇总；跨 lane 改动向 integrator 提变更请求",
        },
        {
            "risk": "非 Capy 环境误以为已派发/并行执行",
            "mitigation": "使用 swarm-workers/<lane>.md 自包含 brief 与 dispatch_batches 手工/外部 orchestrator 分发；无并行能力时按 run_order 串行执行并如实标注；不依赖 Capy 工具名、不伪造 worker/线程/执行结果；无 Capy 权限绝不声称已创建 worker",
        },
        {
            "risk": "swarm 被误解为自动合并/发布",
            "mitigation": "swarm 只产出调度清单与 brief 文件，不调用平台 API、不自动启动外部 CLI/agent、不自动合并/发布/写生产；Capy 创建 worker 需用户明确确认与权限；合并/发布/生产变更/凭据/真实外部系统须人类审批",
        },
    ])
    out: List[Dict[str, str]] = []
    seen: Set[str] = set()
    for r in risks:
        if r["risk"] in seen:
            continue
        seen.add(r["risk"])
        out.append(r)
    return out


def build_undetermined(plan: Optional[Dict[str, Any]], preflight: Dict[str, Any]) -> List[str]:
    items: List[str] = []
    if isinstance(plan, dict) and isinstance(plan.get("undetermined"), list):
        items.extend(str(u) for u in plan["undetermined"] if u)
    for w in preflight.get("warnings") or []:
        if w and w not in items:
            items.append(w)
    out: List[str] = []
    seen: Set[str] = set()
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def build_worker_brief(worker: Dict[str, Any], ctx: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# EFE swarm worker brief — %s" % worker["lane_id"])
    lines.append("")
    lines.append("> 自包含 worker brief（harness-neutral）：可交给 Capy 原生线程、通用 agent harness（Cursor / Claude Code / Codex / 其他）或人工/单 agent 串行执行；**不依赖 Capy 专属工具**，完成后按 `report_path` 写报告与证据即可回收。")
    lines.append("")
    lines.append("- worker 类型：%s（`%s`）；lane：`%s`；wave：%d；依赖：%s" % (
        worker["worker_type_label"], worker["worker_type"], worker["lane_id"], worker["wave"],
        ", ".join("`%s`" % d for d in worker["depends_on"]) or "无",
    ))
    lines.append("- 角色：%s；名称：%s" % (worker["role"], worker["name"]))
    lines.append("- 技术方案门禁：solution-review gate_status=pass 且 human_approved=true（确认人：%s）；worker-plan 状态=ready" % (
        ctx["approved_by"] or "-"))
    lines.append("- 分支/worktree 建议：`%s` / `%s`（不自动创建）" % (
        worker["branch_suggestion"], worker["worktree_suggestion"]))
    lines.append("- 执行位置：wave %d；batch %d；顺序 #%d / %d；派发模式：Capy 原生 / 通用 agent harness / 人工串行（本 brief 自包含，不依赖额外上下文）" % (
        worker["wave"], ctx["batch"], ctx["run_order"], ctx["run_total"]))
    lines.append("- brief 文件：`%s`；调度清单：`%s/swarm-dispatch.md` / `%s/swarm-dispatch.json`" % (
        ctx["brief_path"], ctx["out_rel"], ctx["out_rel"]))
    lines.append("")
    lines.append("## 目标与范围")
    lines.append(worker["scope"] or worker["name"])
    lines.append("")
    lines.append("## 独占文件范围（一个文件一个 owner）")
    for pat in worker["owns"]:
        lines.append("- 可修改：`%s`" % pat)
    lines.append("- 报告/交接路径：`%s`（仅你可写；报告目录 `workers/%s/**` 为 swarm 附加独占所有权）" % (
        worker["report_path"], worker["lane_id"]))
    lines.append("")
    lines.append("## 禁止修改项（must not edit）")
    if worker["must_not_edit"]:
        lines.append("- 明确禁止修改：%s" % ", ".join("`%s`" % p for p in worker["must_not_edit"]))
    lines.append("- 不得修改其他 lane 的文件、技术方案、`solution-review.json`、`worker-plan.json`、审批记录；跨 lane/共享文件改动向 `%s` 提变更请求，由单写端处理。" % (
        ctx["convergence_owner"]))
    lines.append("- 不执行未授权命令、不联网业务、不写生产库、不改 main；合并/发布/生产变更须人类审批。")
    lines.append("")
    lines.append("## 依赖与波次")
    lines.append("- 所属波次：wave %d；batch %d；依赖：%s" % (
        worker["wave"], ctx["batch"], ", ".join("`%s`" % d for d in worker["depends_on"]) or "无"))
    lines.append("- 必须等依赖 lane 完成、按 report_path 回收报告且证据核对通过后再开始/合并；按并行上限 `%d` 分波次/批次执行；排队时等待，不重复创建；无并行能力时按同一 dispatch_batches/run_order 串行执行并如实标注“串行执行（无并行）”。" % (
        ctx["max_active_workers"]))
    lines.append("")
    lines.append("## 验收命令（必须真实运行并保留命令、版本、退出码与原始输出）")
    for c in worker["acceptance_commands"]:
        note = (" — " + c["note"]) if c.get("note") else ""
        lines.append("- [%s] `%s`%s" % (c["kind"], c["command"], note))
    lines.append("")
    lines.append("## 必须证据")
    for e in worker["evidence"]:
        lines.append("- %s" % e)
    lines.append("")
    lines.append("## 报告与回收")
    lines.append("- 完成后在 `%s` 写报告；在 Capy 原生模式可同时向 Captain 回报（`tools.message.agent`）；在通用 harness / 人工串行模式无需任何 Capy 工具，直接按 `report_path` 落盘报告与证据即可回收。" % (
        worker["report_path"]))
    lines.append("- 报告字段：%s。" % ", ".join(REPORT_REQUIRED_FIELDS))
    lines.append("- 状态取值：pass / fail / blocked / partial / 未测 / BLOCKED_TOOL；缺证据不得写 pass，失败/未测/模拟/待人工分列。")
    lines.append("- 证据要求：引用被测 head、真实命令与退出码、证据路径（文件真实存在）；改动文件必须在 owns + report_path 内；不伪造 PASS/截图/命令输出。")
    lines.append("- 审核 owner：`%s`；实现/测试/审核分离：不得审核自己的实现，测试 worker 不修改实现文件，审核 worker 只写审核记录/缺陷单，集成/共享文件由 integrator 单写端。" % (
        worker["review_owner"] or "-"))
    lines.append("")
    lines.append("## 停止条件（满足任一即停止并交回/上报）")
    for item in ctx.get("stop_conditions") or PORTABLE_STOP_CONDITIONS:
        lines.append("- %s" % item)
    lines.append("")
    lines.append("## 人工审批边界")
    lines.append("- 方案/范围/基线/验收标准变更须人类确认（human_approved）；确认过期须重新审核确认。")
    lines.append("- 凭据/TLS、真实外部系统/设备、数据库写操作/迁移/不可逆动作须人类准备与审批。")
    lines.append("- 合并/发布/生产变更、信任阶段升级、超过并行上限/批量创建 worker 须人类审批。")
    lines.append("- 最终人类验收：零缺陷且证据齐全后提交人类验收；机器退出码 0 不代表业务验收/生产放行；完整审批点见 `swarm-dispatch.md`「人工审批点」/ `swarm-dispatch.json` `human_approval_points`。")
    lines.append("")
    lines.append("## 硬边界")
    lines.append("- 不自动合并/发布/改生产/写库；不处理未授权凭据、真实外部系统/设备；方案/范围变更须人类重新确认。")
    lines.append("- 不伪造 PASS：失败/缺测/模拟/待人工分列；工具失败记 `BLOCKED_TOOL` 与已尝试/缺什么/需要人做什么，不把工具缺失当业务失败。")
    lines.append("- 同一 lane 失败最多重试 2 次（记录原始日志与重试次数）；仍失败标 `BLOCKED` 上报人类，不跳过验收、不把下游 lane 当作已完成。")
    lines.append("- 合并/发布/生产变更/凭据/真实外部系统由人类审批；swarm 只做调度与证据汇总。")
    if ctx.get("preflight_note"):
        lines.append("- 工具前置检查：%s" % ctx["preflight_note"])
    lines.append("")
    return "\n".join(lines)


def build_evidence_aggregation() -> Dict[str, Any]:
    return {
        "report_root": "workers/",
        "worker_report_pattern": "workers/<lane>/report.md",
        "integrator_report": "verification/integration/report.md",
        "reviewer_report": "verification/review/review-report.md",
        "required_report_fields": list(REPORT_REQUIRED_FIELDS),
        "rules": [
            "每个 worker 完成后在各自报告路径写报告；Capy 原生模式可同时向 Captain 回报（tools.message.agent），通用 harness / 人工串行模式无需 Capy 工具，直接按 report_path 落盘即可回收；报告必须引用被测 head、真实命令与退出码、证据路径。",
            "状态分列：pass / fail / blocked / partial / 未测 / 模拟；工具失败记 BLOCKED_TOOL，不伪造 PASS。",
            "integrator 在汇合时重建同一版本、跑交叉回归并汇总所有 worker 报告到 verification/** 与 O01–O10 交付证据；不覆盖/篡改 worker 原始报告。",
            "independent-reviewer 独立审核最新被测 head 与证据，写缺陷单与审核轮次；实现者不得审核自己的实现。",
            "人类负责方案确认、合并与发布审批；swarm 不自动合并/发布/写生产。",
            "非 Capy 环境（无 Capy crew/thread 权限或用户选择通用 harness / 人工串行）按 swarm-dispatch.json 的 dispatch_batches / workers[].brief_path / run_order 执行与回收；报告缺失、失败、未测、partial、BLOCKED_TOOL 均不得当作完成或 PASS；无并行能力时按同顺序串行并如实标注。",
        ],
        "note": "仅在 status=ready 后适用；未就绪时不生成 worker 报告要求，也不生成 worker brief 文件。",
    }


def build_capy_swarm_block(
    ready: bool,
    wave_order: List[int],
    max_active: int,
    queue_policy: str,
) -> Dict[str, Any]:
    return {
        "create_workers_tool": "tools.thread.create",
        "dispatch_tool": "tools.message.agent",
        "collect": [
            "worker 回报（tools.message.agent 回复 Captain）",
            "tools.thread.get（只读查看线程状态/结果）",
            "wait / subscribe（等待 worker 完成或外部事件）",
        ],
        "when": "仅在 Capy 原生模式、status=ready、用户明确确认创建 worker、且 Captain 具备 Capy crew/thread 权限时，由 Captain 按波次与批次用 tools.thread.create 创建 worker 线程，并用 tools.message.agent 将对应 worker.brief 派发给线程 code/id；本工具不调用平台 API、不创建线程、不消耗额度。无 Capy 权限时改用 generic_harness 或 manual_serial，不得声称已创建线程/worker。",
        "requires_capy_permission": True,
        "fallback_modes": ["generic_harness", "manual_serial"],
        "wave_order": wave_order if ready else [],
        "max_active_workers": max_active if ready else 0,
        "queue_policy": queue_policy,
        "retry_policy": dict(RETRY_POLICY),
        "ordinary_environment_policy": "普通环境（无 Capy crew/thread 权限、用户未确认或离线）不得伪造 worker 线程、派发记录、执行结果或证据；只产出调度清单与 swarm-workers/<lane>.md 自包含 brief，改用通用 agent harness 或人工串行按 dispatch_batches 执行，并如实标注串行；不依赖 Capy 专属工具名。",
    }


def build_portable_block(
    selected: Dict[str, Any],
    ready: bool,
    max_active: int,
    queue_policy: str,
    workers: List[Dict[str, Any]],
    dispatch_batches: List[Dict[str, Any]],
    wave_order: List[int],
    briefs_enabled: bool,
    will_write: bool,
    briefs_dir: str = "",
) -> Dict[str, Any]:
    brief_files: List[Dict[str, Any]] = []
    if ready and briefs_enabled:
        for w in workers:
            brief_files.append({
                "lane_id": w["lane_id"],
                "path": w["brief_path"],
                "sha256": w["brief_sha256"],
                "written": bool(will_write),
            })
    written = bool(ready and briefs_enabled and will_write)
    if not ready:
        brief_note = "未就绪：不生成任何 worker brief 文件、不派发 worker。"
    elif not briefs_enabled:
        brief_note = "已通过 --no-worker-briefs 跳过写出；worker.brief 仍在 swarm-dispatch.md/json 中，派发前可从清单复制或去掉该选项重跑。"
    elif not will_write:
        brief_note = "已通过 --no-write 跳过写出；以下为计划路径，实际文件未写入磁盘。"
    else:
        brief_note = "每个 worker 的 brief 已写出为自包含 Markdown，可交给任意 harness 的 fresh agent/会话/任务或人工串行执行；worker 按 report_path 写报告与证据即可回收。"

    modes = [
        {
            "id": "capy_native",
            "label": HARNESS_MODE_LABELS["capy_native"],
            "requires_capy": True,
            "requires_capy_tools": True,
            "capy_tools": ["tools.thread.create", "tools.message.agent", "wait", "subscribe", "tools.thread.get"],
            "available_when": [
                "status=ready",
                "用户明确确认创建 worker",
                "Captain 具备 Capy crew/thread 权限",
            ],
            "dispatch": "由 Captain 按 dispatch_batches 分波次/批次用 tools.thread.create 创建 worker 线程（标题取 suggested_thread_title），用 tools.message.agent 发送对应 worker.brief；每批同时运行不超过 parallelism.max_active_workers。",
            "collect": "worker 完成后按 report_path 写报告，并可用 tools.message.agent 回复 Captain；Captain 用 wait/subscribe/tools.thread.get 回收，核对证据后再放行下一批。",
            "when_unavailable": "改用 generic_harness 或 manual_serial；不得声称已创建线程/worker，不得依赖 Capy 工具名继续。",
        },
        {
            "id": "generic_harness",
            "label": HARNESS_MODE_LABELS["generic_harness"],
            "requires_capy": False,
            "requires_capy_tools": False,
            "capy_tools": [],
            "available_when": [
                "status=ready",
                "可把单个 worker brief 交给独立 agent/会话/子任务（或由外部 orchestrator 分发）",
                "遵守波次/批次与并行上限",
            ],
            "dispatch": "按 dispatch_batches 顺序，把 <out>/swarm-workers/<lane>.md（或 worker.brief）完整交给一个 fresh agent/会话/子任务（不依赖 Capy 工具）；不混入其他 lane brief；依赖完成并核对报告后才放行下一批。",
            "collect": "worker 按 report_path 写报告与证据；外部 orchestrator 或人读取 report_path，核对 status/被测 head/改动文件/命令退出码/证据路径/未完成/阻塞/需人工；不依赖 tools.message.agent。",
            "examples": [
                "Cursor：新建独立会话/子任务，把单个 brief 文件内容作为任务说明，使用独立 worktree/分支",
                "Claude Code：用独立会话或子代理（若可用）执行单个 brief；无子代理时一次只执行一个并如实标注串行",
                "Codex / 其他 CLI agent：把 brief 文件作为单次任务输入，在独立会话执行",
                "外部 orchestrator：读取 swarm-dispatch.json 的 dispatch_batches / workers[].brief_path 逐个分发（本工具不启动任何外部 CLI/agent）",
            ],
            "when_unavailable": "退回 manual_serial：按同一 dispatch_batches/run_order 串行执行并如实标注“串行执行（无并行）”；不得伪造 worker 或并行结果。",
        },
        {
            "id": "manual_serial",
            "label": HARNESS_MODE_LABELS["manual_serial"],
            "requires_capy": False,
            "requires_capy_tools": False,
            "capy_tools": [],
            "available_when": [
                "status=ready",
                "无并行 agent 能力，或用户选择串行",
            ],
            "dispatch": "按 dispatch_batches 与 workers[].run_order 一次只执行一个 worker brief（不依赖 Capy 工具）；每个完成后先核对报告与证据，再进入下一个；不跳过依赖。",
            "collect": "读取 report_path 报告与证据；缺失/失败/未测/partial/BLOCKED_TOOL 不得当作完成；核对通过后才进入下一波/下一 lane。",
            "truthful_labeling": "必须如实标注“串行执行（无并行）”；不得声称创建了多个 worker 或并行运行；实现/测试/审核仍须分离（fresh 会话/独立 agent 或人工审核；无法独立审核时标 needs_human/BLOCKED，不伪造独立审核）。",
        },
    ]

    steps = [
        "1. 确认 status=ready（退出码 0）、人类已确认方案（human_approved=true）并确认开始派发；不满足时不派发、不生成 worker brief。",
        "2. 选择执行模式：Capy 原生（需权限+用户确认）或通用 agent harness / 人工串行（不依赖 Capy 工具）；无 Capy 权限时不得声称已创建线程/worker。",
        "3. 按 dispatch_batches 顺序分波次/批次执行：先 wave 1 batch 1；同批同时运行数不超过 parallelism.max_active_workers；超过上限的 lane 在后续 batch 排队，任一 active worker 完成并核对报告后释放槽位补位（不要求整批完成）。",
        "4. 每个 worker 只接收自己的 brief（worker.brief 或 swarm-workers/<lane>.md），不混入其他 lane brief；只写 owns + report_path；共享文件/跨 lane 改动向 integrator 提变更请求，由单写端处理。",
        "5. 回收：按 report_path 读取报告（dev/test: workers/<lane>/report.md；integrator: verification/integration/report.md；review: verification/review/review-report.md）；报告缺失、失败、未测、partial、BLOCKED_TOOL 均不得当作完成或通过。",
        "6. 核对证据：changed_files 是否都在 owns + report_path 内；是否给出被测 head、真实命令与退出码、证据路径且文件存在；失败/未测/模拟/待人工是否分列；证据不足不判通过。",
        "7. 放行：当前 batch/wave 的依赖 lane 全部报告齐全且核对通过后才放行下一批/波；无并行能力时按 workers[].run_order 同顺序串行执行并如实标注“串行执行（无并行）”。",
        "8. 失败处理：同一 lane 最多重试 2 次（fresh worker 优先，记录失败原因/原始日志/重试次数）；仍失败标 BLOCKED 上报人类，不跳过验收、不把下游 lane 当作已完成。",
        "9. 汇合：integrator 收集全部 worker 报告，在集成分支重建同一版本跑交叉回归（cross_regression_commands）；集成期间单写端，不并行重启服务或跑写用例。",
        "10. 独立审核：independent-reviewer 审核最新被测 head 与证据，写缺陷单；有缺陷打回 owner，零缺陷才提交人类验收。",
        "11. 人类验收与审批：合并/发布/生产变更/凭据/真实外部系统/信任升级须人类审批；swarm 不自动合并/发布/写生产。",
    ]

    batches_summary = [
        {
            "wave": b.get("wave"),
            "batch": b.get("batch"),
            "lanes": list(b.get("lanes") or []),
            "active_limit": b.get("active_limit"),
            "depends_on": list(b.get("depends_on") or []),
            "queue_after": list(b.get("queue_after") or []),
        }
        for b in dispatch_batches
    ]

    return {
        "schema_version": 1,
        "harness_neutral": True,
        "requires_capy_tools": False,
        "selected_mode": selected["selected_mode"],
        "selected_mode_label": selected["selected_label"],
        "capability_confirmed": False,
        "selection": {
            "requested": selected["requested"],
            "source": selected["source"],
            "basis": selected["basis"],
            "detected_env_vars": list(selected["detected_env_vars"]),
            "detected_harnesses": list(selected["detected_harnesses"]),
            "detected_signals": list(selected["detected_signals"]),
            "warnings": list(selected["warnings"]),
            "capability_confirmed": False,
            "note": selected["note"],
        },
        "modes": modes,
        "worker_briefs": {
            "dir": briefs_dir or (Path(".") / WORKER_BRIEFS_DIRNAME).as_posix(),
            "dir_relative_to_out": WORKER_BRIEFS_DIRNAME,
            "file_pattern": "<lane>.md",
            "enabled": bool(briefs_enabled),
            "written": written,
            "count": len(brief_files),
            "defined_count": len(workers) if ready else 0,
            "files": brief_files,
            "note": brief_note,
        },
        "runbook": {
            "wave_order": list(wave_order) if ready else [],
            "serial_order": [w["lane_id"] for w in workers] if ready else [],
            "dispatch_batches": batches_summary,
            "concurrency": {
                "max_active_workers": max_active if ready else 0,
                "queue_policy": queue_policy,
                "no_parallel_fallback": "无并行能力（或手动模式）时按 dispatch_batches 与 workers[].run_order 同顺序串行执行，并如实标注“串行执行（无并行）”；不得伪造并行 worker 或结果；实现/测试/审核分离与独立审核仍须保留（fresh 会话/独立 agent 或人工审核，无法独立审核时标 needs_human/BLOCKED）。",
            },
            "steps": steps,
            "status_values": ["pass", "fail", "blocked", "partial", "未测", "BLOCKED_TOOL"],
            "required_report_fields": list(REPORT_REQUIRED_FIELDS),
            "collect_checks": list(PORTABLE_COLLECT_CHECKS),
            "evidence_rule": "报告缺失/失败/未测/partial/BLOCKED_TOOL/证据不足均不得当作完成或 PASS；缺证记未测/待补，工具失败记 BLOCKED_TOOL；已通过、失败、未测、模拟、待人工必须分列。",
            "retry_policy": dict(RETRY_POLICY),
            "stop_conditions": list(PORTABLE_STOP_CONDITIONS),
            "boundaries": list(PORTABLE_BOUNDARIES),
            "external_execution": "本工具不调用外部平台 API、不自动启动任何外部 CLI/agent、不自动合并/发布/写生产；generic_harness 的分发由用户或外部 orchestrator 手工执行。",
        },
        "no_capy_claims": "无 Capy crew/thread 权限、用户未确认或离线时，绝不声称已创建线程/worker/派发消息；改用通用 agent harness 或人工串行，按 report_path 回收；不得伪造 worker、执行日志、截图、命令输出或 PASS。",
    }


def build_dispatch(
    root: Path,
    out_rel: str,
    review_rel: str,
    plan_rel: str,
    harness: str = "auto",
    write_briefs: bool = True,
    will_write: bool = True,
    env: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    selection = select_execution_mode(harness, env)
    briefs_dir_rel = (Path(out_rel) / WORKER_BRIEFS_DIRNAME).as_posix()
    review_res = evaluate_review(root, review_rel)
    review_info = review_res["info"]
    plan_res = evaluate_plan(root, plan_rel, review_res["state"])
    plan_info = plan_res["info"]
    plan_data = plan_res["plan"]
    validated = plan_res["validated"]

    blockers: List[Dict[str, str]] = list(review_res["blockers"])
    pending: List[Dict[str, str]] = list(review_res["pending"])
    plan_state = plan_res["state"]
    if review_res["state"] == "pending_human" and plan_state in ("missing", "not_ready"):
        pending.append({
            "item": "worker-plan 生成（人工确认后）",
            "reason": "worker-plan 尚未生成/未就绪；需先 human_approved=true 并通过 solution-review，再运行 tools/efe_plan.py；本工具不自动生成或批准方案。",
            "action": "generate_worker_plan_after_approval",
        })
    else:
        blockers.extend(plan_res["blockers"])

    if blockers:
        status = "blocked"
    elif review_res["state"] == "pending_human":
        status = "pending_human"
    elif plan_state == "ok":
        status = "ready"
    else:
        status = "blocked"
        blockers.append(blocker("E_PLAN_NOT_READY", "worker-plan 未就绪（state=%s）" % plan_state))

    ready = status == "ready"
    preflight = summarize_preflight(root, out_rel, plan_data)

    checks: List[Dict[str, Any]] = []
    g1_status = "pass" if (review_info["valid"] and review_info["gate_status"] == "pass") else (
        "pending" if review_info["gate_status"] == "pending_human" else "fail")
    checks.append({
        "id": "G1",
        "name": "solution-review 门禁通过（gate_status=pass）",
        "status": g1_status,
        "evidence": review_rel if review_info["present"] else "-",
        "detail": "gate_status=%s；结论=%s" % (review_info["gate_status"] or "-", review_info["conclusion_zh"] or "-"),
    })
    if any(b["code"] in ("E_APPROVAL_STALE", "E_SOLUTION_UNVERIFIABLE", "E_REVIEW_INCONSISTENT", "E_REVIEW_INVALID") for b in review_res["blockers"]):
        g2_status = "fail"
    elif review_res["state"] == "pending_human":
        g2_status = "pending"
    elif review_info["human_approved"] and not review_info["approval_stale"]:
        g2_status = "pass"
    else:
        g2_status = "fail"
    checks.append({
        "id": "G2",
        "name": "人工确认 human_approved=true（确认未过期且与方案哈希一致）",
        "status": g2_status,
        "evidence": review_info["approval_source"] or "-",
        "detail": "human_approved=%s；approved_by=%s；hash_verified=%s" % (
            str(review_info["human_approved"]).lower(), review_info["approved_by"] or "-",
            str(review_info["hash_verified"]).lower() if review_info["hash_verified"] is not None else "not_available"),
    })
    if plan_res["state"] == "ok":
        g3_status = "pass"
    elif review_res["state"] == "pending_human" and plan_state in ("missing", "not_ready"):
        g3_status = "pending"
    else:
        g3_status = "fail"
    checks.append({
        "id": "G3",
        "name": "worker-plan 已生成且就绪（status=ready、solution_gate_satisfied=true）",
        "status": g3_status,
        "evidence": plan_rel if plan_info["present"] else "-",
        "detail": "status=%s；solution_gate_satisfied=%s；lanes=%d；waves=%d" % (
            plan_info["status"] or "-", str(plan_info["solution_gate_satisfied"]).lower(),
            plan_info["lanes_count"], plan_info["waves_count"]),
    })
    if plan_res["state"] == "ok":
        g4_status = "pass"
    elif review_res["state"] == "pending_human" and plan_state in ("missing", "not_ready"):
        g4_status = "pending"
    else:
        g4_status = "fail"
    checks.append({
        "id": "G4",
        "name": "worker-plan 结构校验（lanes/所有权/波次/实现-测试-审核分离/并行上限）",
        "status": g4_status,
        "evidence": plan_rel if plan_info["present"] else "-",
        "detail": "通过" if g4_status == "pass" else ("待 worker-plan 生成/就绪" if g4_status == "pending" else "存在结构阻塞项，见 blockers"),
    })

    gate = {
        "satisfied": ready,
        "solution_review": review_info,
        "worker_plan": plan_info,
        "checks": checks,
    }
    human_approval_points = build_human_approval_points(plan_data)
    brief_files_map: Dict[str, str] = {}

    if ready and validated is not None and isinstance(plan_data, dict):
        effective = plan_info["effective_profiles"]
        max_active = validated["max_active_workers"]
        convergence = validated["convergence"]
        conv_owner = validated["convergence_owner"]
        report_paths = validated["report_paths"]
        approved_by = review_info["approved_by"]
        preflight_note = preflight.get("note") or ""

        waves_out: List[Dict[str, Any]] = []
        dispatch_batches: List[Dict[str, Any]] = []
        for wave in validated["waves"]:
            lane_ids = list(wave["lanes"])
            batches: List[List[str]] = []
            for i in range(0, len(lane_ids), max_active):
                batches.append(lane_ids[i:i + max_active])
            type_counts: Dict[str, int] = {}
            for lid in lane_ids:
                wt = validated["lane_map"][lid]["worker_type"]
                type_counts[wt] = type_counts.get(wt, 0) + 1
            waves_out.append({
                "wave": wave["wave"],
                "name": wave["name"],
                "parallel": wave["parallel"],
                "lanes": lane_ids,
                "depends_on": list(wave["depends_on"]),
                "batches": batches,
                "batches_count": len(batches),
                "active_limit": min(max_active, len(lane_ids)) if lane_ids else 0,
                "worker_types": type_counts,
            })
            for bidx, batch in enumerate(batches):
                dispatch_batches.append({
                    "wave": wave["wave"],
                    "batch": bidx + 1,
                    "lanes": list(batch),
                    "active_limit": min(max_active, len(batch)),
                    "depends_on": list(wave["depends_on"]),
                    "queue_after": list(batches[bidx - 1]) if bidx > 0 else [],
                    "note": "排队：按顺序派发；等任一 active worker 完成并回收报告释放槽位后派发下一批（不要求整批完成）。" if bidx > 0 else "本波首批；须等 depends_on 波次完成并回收报告。",
                })

        sorted_lanes = sorted(validated["lanes"], key=lambda l: (l["wave"], l["_index"]))
        brief_names = assign_brief_filenames([l["id"] for l in sorted_lanes])
        batch_by_lane: Dict[str, int] = {}
        for batch in dispatch_batches:
            for lid in batch["lanes"]:
                batch_by_lane[lid] = batch["batch"]
        workers: List[Dict[str, Any]] = []
        brief_written = bool(write_briefs and will_write)
        for idx, lane in enumerate(sorted_lanes):
            ownership_patterns = [
                {"pattern": o["pattern"], "note": o["note"]}
                for o in validated["combined_ownership"]
                if o["owner"] == lane["id"]
            ]
            brief_path = (Path(briefs_dir_rel) / brief_names[lane["id"]]).as_posix()
            brief_file = (Path(WORKER_BRIEFS_DIRNAME) / brief_names[lane["id"]]).as_posix()
            run_order = idx + 1
            batch_no = batch_by_lane.get(lane["id"], 1)
            worker: Dict[str, Any] = {
                "lane_id": lane["id"],
                "worker_type": lane["worker_type"],
                "worker_type_label": TYPE_LABELS[lane["worker_type"]],
                "group": lane["group"],
                "role": lane["role"],
                "name": lane["name"],
                "wave": lane["wave"],
                "depends_on": list(lane["depends_on"]),
                "scope": lane["scope"],
                "owns": list(lane["owns"]),
                "exclusive_files": list(lane["owns"]),
                "must_not_edit": list(lane["must_not_edit"]),
                "ownership_patterns": ownership_patterns,
                "report_path": report_paths[lane["id"]],
                "report_owned_by_lane": True,
                "branch_suggestion": lane["branch_suggestion"],
                "worktree_suggestion": lane["worktree_suggestion"],
                "review_owner": lane["review_owner"],
                "gates": list(lane["gates"]),
                "evidence": list(lane["evidence"]),
                "acceptance_commands": build_acceptance_commands(lane, plan_data, validated),
                "suggested_thread_title": "EFE worker · %s · wave %d" % (lane["id"], lane["wave"]),
                "dispatch_via": "tools.message.agent",
                "dispatch_via_modes": {
                    "capy_native": "tools.message.agent（Captain 创建线程后派发；需权限+用户确认）",
                    "generic_harness": "将 brief_path 文件内容交给任一 harness 的 fresh agent/会话/任务（无需 Capy 工具）",
                    "manual_serial": "人工/单 agent 按 run_order 串行执行 brief_path（如实标注串行）",
                },
                "dispatch_batch": batch_no,
                "run_order": run_order,
                "run_total": len(sorted_lanes),
                "brief_path": brief_path,
                "brief_file": brief_file,
                "brief_sha256": "",
                "brief_written": brief_written,
                "requires_capy_tools": False,
                "execution_modes": ["capy_native", "generic_harness", "manual_serial"],
                "stop_conditions": list(PORTABLE_STOP_CONDITIONS),
                "brief": "",
            }
            worker["brief"] = build_worker_brief(worker, {
                "approved_by": approved_by,
                "convergence_owner": conv_owner,
                "max_active_workers": max_active,
                "preflight_note": preflight_note,
                "brief_path": brief_path,
                "out_rel": out_rel,
                "batch": batch_no,
                "run_order": run_order,
                "run_total": len(sorted_lanes),
                "stop_conditions": PORTABLE_STOP_CONDITIONS,
            })
            content = build_brief_file_content(lane["id"], worker["brief"])
            worker["brief_sha256"] = sha256_text(content)
            if write_briefs:
                brief_files_map[brief_path] = content
            workers.append(worker)

        cross_regression = []
        if isinstance(convergence.get("cross_regression"), list):
            cross_regression = [str(x) for x in convergence["cross_regression"] if x]
        if not cross_regression:
            cross_regression = [
                "汇合后重建同一版本，跑全量适用 profiles：%s" % (", ".join(effective) or "（未记录）"),
                "运行 tools/fence_profiles.py --require-acceptance 与 tools/fence_gate.py",
            ]
        review_lanes = [l["id"] for l in validated["lanes"] if l["group"] == "review"]
        convergence_out = {
            "owner": conv_owner,
            "cross_regression": cross_regression,
            "cross_regression_commands": build_cross_regression_commands(plan_data, effective),
            "merge_policy": str(convergence.get("merge_policy") or "集成由 integrator 单协调者执行；一个文件同一时刻只有一个写入者；集成期间不并行重启服务或跑写用例；合并/发布须人类审批"),
            "review_owner": ", ".join(review_lanes) if review_lanes else "independent-reviewer",
            "human_approval": "合并/发布/生产变更须人类审批；swarm 不自动合并/发布/写生产/写库",
            "sequence": [
                "各 lane 按波次/批次执行并在各自报告路径写报告；Capy 原生可同时向 Captain 回报，非 Capy 直接按 report_path 落盘回收；未就绪/未确认时不派发。",
                "integrator 收集所有 worker 报告，在集成分支重建同一版本并运行交叉回归命令。",
                "independent-reviewer 独立审核最新被测 head 与证据，写缺陷单；有缺陷打回 owner，零缺陷才提交人类验收。",
                "人类确认验收并审批合并/发布；swarm 不自动合并/发布/写生产。",
            ],
        }

        queue_policy = (
            "按波次串行推进；同一波次内最多 %d 个 worker 同时运行；超过上限的 lane 拆成批次排队，等任一 active worker 完成并回收报告后再派发下一批；"
            "Capy 线程排队/额度限制时由 Captain 等待或重试派发，不重复创建、不伪造完成；非 Capy 环境按同一 dispatch_batches 顺序由外部 orchestrator/人分发或串行执行，报告缺失/失败/未测不得当作完成。" % max_active
        )
        parallelism_out = {
            "trust_stage": validated["trust_stage"],
            "stage_cap": validated["stage_cap"],
            "cap": validated["policy_cap"] if validated["policy_cap"] is not None else max_active,
            "suggested_max_parallel": validated["suggested_max_parallel"],
            "max_active_workers": max_active,
            "basis": validated["basis"] or "取自 worker-plan suggested_max_parallel / parallelism.cap",
            "queue_policy": queue_policy,
        }
        next_action = (
            "调度清单与可移植 worker brief 包已就绪（swarm-dispatch.md/json + %s/<lane>.md）；请确认执行模式：Capy 原生需用户明确确认且 Captain 具备 crew/thread 权限后按波次/批次用 tools.thread.create + tools.message.agent 派发；"
            "非 Capy 用通用 agent harness 或人工串行按 dispatch_batches 把单个 brief 交给 fresh agent/会话/任务，按 report_path 回收并核对证据后再放行下一批；不得自动合并/发布/写生产。" % briefs_dir_rel
        )
    else:
        waves_out = []
        dispatch_batches = []
        workers = []
        convergence_out = {}
        effective = plan_info.get("effective_profiles") or []
        max_active = 0
        queue_policy = "未就绪：不派发 worker、不生成 worker brief 文件；补齐门禁/人工确认/worker-plan 后重新运行 tools/efe_swarm.py。"
        parallelism_out = {
            "trust_stage": None,
            "stage_cap": None,
            "cap": 0,
            "suggested_max_parallel": plan_info.get("suggested_max_parallel") or 0,
            "max_active_workers": 0,
            "basis": "未就绪：无有效 worker-plan",
            "queue_policy": queue_policy,
        }
        if status == "pending_human":
            next_action = (
                "技术方案尚未获得人类确认（human_approved=false）或门禁待补；请人类审核技术方案/草案并在 efe-input.json / solution-approval.json 显式写 "
                "human_approved: true（或运行 tools/efe_solution_review.py 时传 --human-approved --approved-by <确认人>），通过后重新运行 "
                "tools/efe_solution_review.py → tools/efe_plan.py → tools/efe_swarm.py；确认前不生成 worker brief、不创建 worker、不开始实现。"
            )
        elif status == "blocked":
            next_action = (
                "存在阻塞项（见 blockers）：请先解决；不得跳过门禁、不得手改 solution-review.json / worker-plan.json 伪造 ready；"
                "补齐后重新运行 tools/efe_solution_review.py → tools/efe_plan.py → tools/efe_swarm.py。"
            )
        else:
            next_action = "状态异常：请检查 blockers。"

    risks = build_risks(plan_data, preflight)
    undetermined = build_undetermined(plan_data, preflight)
    portable = build_portable_block(
        selection, ready, max_active, queue_policy, workers, dispatch_batches,
        [w["wave"] for w in waves_out], write_briefs, will_write, briefs_dir_rel,
    )
    outputs = {
        "dispatch_markdown": (Path(out_rel) / "swarm-dispatch.md").as_posix(),
        "dispatch_json": (Path(out_rel) / "swarm-dispatch.json").as_posix(),
        "worker_briefs_dir": briefs_dir_rel,
        "worker_brief_files": [w["brief_path"] for w in workers] if (ready and write_briefs) else [],
    }
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    dispatch: Dict[str, Any] = {
        "schema_version": 1,
        "tool": TOOL_NAME,
        "version": TOOL_VERSION,
        "generated_at": now,
        "root": str(root),
        "out_dir": out_rel,
        "status": status,
        "dispatch_ready": ready,
        "exit_code": 0 if ready else 1,
        "execution_mode": selection["selected_mode"],
        "harness_neutral": True,
        "gate": gate,
        "blockers": blockers,
        "pending_human": pending,
        "next_action": next_action,
        "parallelism": parallelism_out,
        "auto_create_workers": False,
        "spawn_confirmation_required": True,
        "worker_creation_policy": "默认不自动创建 worker 线程、不消耗平台额度、不自动启动外部 CLI/agent；Capy 原生模式仅在 status=ready、具备 Capy crew/thread 权限且用户明确确认后，才由 Captain 按波次/批次用 tools.thread.create 创建 worker，并用 tools.message.agent 派发 brief；非 Capy 模式使用 swarm-workers/<lane>.md 自包含 brief，由通用 agent harness 或人工串行执行与回收，不依赖 Capy 工具；本工具不调用平台 API。",
        "capy_swarm": build_capy_swarm_block(ready, [w["wave"] for w in waves_out], max_active, queue_policy),
        "portable": portable,
        "waves": waves_out,
        "dispatch_batches": dispatch_batches,
        "workers": workers,
        "ownership": validated["ownership"] if (ready and validated) else [],
        "ownership_addendum": validated["ownership_addendum"] if (ready and validated) else [],
        "ownership_precedence": "most_specific_pattern_wins",
        "convergence": convergence_out,
        "human_approval_points": human_approval_points,
        "environment": preflight,
        "evidence_aggregation": build_evidence_aggregation(),
        "risks": risks,
        "undetermined": undetermined,
        "outputs": outputs,
        "notes": "本清单由 tools/efe_swarm.py 离线只读生成，只做调度清单与门禁核对；不调用平台 API、不创建线程、不消耗额度、不执行目标项目代码、不联网、不自动启动外部 CLI/agent、不打印凭据；不自动生成或批准技术方案，不自动合并/发布/写生产；harness-neutral：Capy 原生 / 通用 agent harness / 人工串行三种模式均不伪造 worker 或执行结果，无 Capy 权限时绝不声称已创建线程/worker。",
    }
    markdown = render_markdown(dispatch)
    dispatch["markdown"] = markdown
    dispatch["_brief_files"] = brief_files_map
    return dispatch


def md_cell(value: Any) -> str:
    s = "" if value is None else str(value)
    s = s.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()
    return s or "-"


def render_markdown(dispatch: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# EFE swarm 调度清单（swarm-dispatch）")
    lines.append("")
    lines.append("> 本清单由 `tools/efe_swarm.py` 离线只读生成；**不调用平台 API、不创建 worker 线程、不消耗额度、不执行目标项目代码、不自动启动外部 CLI/agent**。执行模式为 harness-neutral：Capy 原生（仅当 `status=ready`、用户明确确认且 Captain 具备 Capy crew/thread 权限时，才由 Captain 用 `tools.thread.create` 创建 worker、用 `tools.message.agent` 派发 `worker.brief`）、通用 agent harness（把 `swarm-workers/<lane>.md` 交给任意 harness 的 fresh agent/会话/任务）、人工/单 agent 串行（按 `dispatch_batches`/`run_order` 执行并如实标注）。非 Capy 模式不依赖 Capy 专属工具名。")
    lines.append("")
    port = dispatch.get("portable") or {}
    sel = port.get("selection") or {}
    wb = port.get("worker_briefs") or {}
    lines.append("- 生成时间：%s" % dispatch["generated_at"])
    lines.append("- 项目根：`%s`；输出目录：`%s`" % (dispatch["root"], dispatch["out_dir"]))
    lines.append("- 调度状态：**%s**（`dispatch_ready=%s`，退出码 `%s`）" % (
        dispatch["status"], str(dispatch["dispatch_ready"]).lower(), dispatch["exit_code"]))
    lines.append("- 执行模式（推荐/选择）：`%s`（%s）；requested=`%s`；source=`%s`；能力确认=`false`" % (
        port.get("selected_mode") or "-", port.get("selected_mode_label") or "-",
        sel.get("requested") or "-", sel.get("source") or "-"))
    lines.append("- worker brief 包：`%s`（written=`%s`，count=`%s`）；不依赖 Capy 工具：`requires_capy_tools=false`" % (
        wb.get("dir") or "-", str(wb.get("written")).lower(), wb.get("count", 0)))
    lines.append("- 自动创建 worker：`%s`（`auto_create_workers=false`）；创建前需用户确认：`%s`" % (
        str(dispatch["auto_create_workers"]).lower(), str(dispatch["spawn_confirmation_required"]).lower()))
    lines.append("- 下一步：%s" % dispatch["next_action"])
    lines.append("")

    lines.append("## 门禁检查（solution-review + human_approved + worker-plan）")
    lines.append("")
    lines.append("| 编号 | 检查项 | 状态 | 证据 | 说明 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for c in dispatch["gate"]["checks"]:
        lines.append("| %s | %s | %s | %s | %s |" % (
            c["id"], md_cell(c["name"]), c["status"], md_cell(c["evidence"]), md_cell(c["detail"])))
    lines.append("")
    rv = dispatch["gate"]["solution_review"]
    wp = dispatch["gate"]["worker_plan"]
    lines.append("- solution-review：路径 `%s`；gate_status=`%s`；结论=%s；human_approved=`%s`；approved_by=`%s`；approval_source=`%s`；can_proceed_to_plan=`%s`；hash_verified=`%s`；solution_sha256=`%s`" % (
        rv["path"], rv["gate_status"] or "-", rv["conclusion_zh"] or "-", str(rv["human_approved"]).lower(),
        rv["approved_by"] or "-", rv["approval_source"] or "-", str(rv["can_proceed_to_plan"]).lower(),
        str(rv["hash_verified"]).lower() if rv["hash_verified"] is not None else "not_available",
        rv["solution_sha256"] or "-"))
    lines.append("- worker-plan：路径 `%s`；status=`%s`；solution_gate_satisfied=`%s`；lanes=%d；waves=%d；effective_profiles=%s" % (
        wp["path"], wp["status"] or "-", str(wp["solution_gate_satisfied"]).lower(),
        wp["lanes_count"], wp["waves_count"], ", ".join(wp["effective_profiles"]) or "-"))
    lines.append("")

    lines.append("## 阻塞项（blockers，%d）" % len(dispatch["blockers"]))
    lines.append("")
    if dispatch["blockers"]:
        for b in dispatch["blockers"]:
            lines.append("- [%s] `%s` %s" % (b.get("severity", "high"), b.get("code", "E_BLOCKED"), b.get("message", "")))
    else:
        lines.append("- 无")
    lines.append("")

    lines.append("## 待人工（pending_human，%d）" % len(dispatch["pending_human"]))
    lines.append("")
    if dispatch["pending_human"]:
        for p in dispatch["pending_human"]:
            lines.append("- **%s**：%s" % (p.get("item", "待人工"), p.get("reason", "")))
    else:
        lines.append("- 无")
    lines.append("")

    par = dispatch["parallelism"]
    lines.append("## 并行上限与派发策略")
    lines.append("")
    lines.append("- 信任阶段：`%s`；stage_cap=`%s`；policy cap=`%s`；worker-plan 建议并行上限=`%s`；本次最大同时运行 worker=`%s`" % (
        par.get("trust_stage") if par.get("trust_stage") is not None else "-",
        par.get("stage_cap") if par.get("stage_cap") is not None else "-",
        par.get("cap"), par.get("suggested_max_parallel"), par.get("max_active_workers")))
    lines.append("- 依据：%s" % (par.get("basis") or "-"))
    lines.append("- 排队/并发策略：%s" % (par.get("queue_policy") or "-"))
    lines.append("- 自动创建 worker：`false`；创建前需用户明确确认：`true`；%s" % dispatch["worker_creation_policy"])
    lines.append("- 重试策略：同一 lane 最多重试 `%s` 次；可重试：%s；不可盲目重试：%s；%s" % (
        RETRY_POLICY["max_retries_per_lane"], "；".join(RETRY_POLICY["retryable"]),
        "；".join(RETRY_POLICY["non_retryable"]), RETRY_POLICY["on_failure"]))
    lines.append("")

    if port:
        lines.append("## 执行模式与能力选择（harness-neutral）")
        lines.append("")
        lines.append("- 当前选择：`%s`（%s）；requested=`%s`；source=`%s`；capability_confirmed=`false`" % (
            port.get("selected_mode") or "-", port.get("selected_mode_label") or "-",
            sel.get("requested") or "-", sel.get("source") or "-"))
        lines.append("- 选择依据：%s" % (sel.get("basis") or "-"))
        lines.append("- 能力确认：`false`（本工具只做显式选择/环境变量名提示，不确认权限、不探测平台能力、不创建线程/worker、不调用外部 CLI/agent）")
        if sel.get("detected_env_vars"):
            lines.append("- 检测到的环境变量名（不读取/不打印值）：%s" % ", ".join("`%s`" % v for v in sel["detected_env_vars"]))
        for warning in sel.get("warnings") or []:
            lines.append("- 选择警告：%s" % warning)
        lines.append("- 不依赖 Capy 工具：`requires_capy_tools=false`；任何模式下都不得伪造 worker/线程/执行结果。")
        lines.append("- 无 Capy 权限时：%s" % port.get("no_capy_claims"))
        lines.append("")
        lines.append("| 模式 | 适用环境 | 依赖 Capy 工具 | 派发 / 回收 | 不可用时 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for m in port.get("modes") or []:
            capy_dep = ("是：" + ", ".join(m.get("capy_tools") or [])) if m.get("requires_capy") else "否（无 Capy 工具也可继续）"
            fallback = m.get("when_unavailable") or m.get("truthful_labeling") or "-"
            lines.append("| `%s`（%s） | %s | %s | 派发：%s；回收：%s | %s |" % (
                m["id"], md_cell(m.get("label") or "-"), md_cell("；".join(m.get("available_when") or [])),
                md_cell(capy_dep), md_cell(m.get("dispatch") or "-"), md_cell(m.get("collect") or "-"),
                md_cell(fallback)))
        lines.append("")
        lines.append("### 可移植 worker 派发包")
        lines.append("")
        lines.append("- 目录：`%s`（相对输出目录：`%s`）；文件模式：`%s`；enabled=`%s`；written=`%s`；count=`%s`" % (
            wb.get("dir") or "-", wb.get("dir_relative_to_out") or "-", wb.get("file_pattern") or "-",
            str(wb.get("enabled")).lower(), str(wb.get("written")).lower(), wb.get("count", 0)))
        lines.append("- 说明：%s" % (wb.get("note") or "-"))
        if wb.get("files"):
            lines.append("")
            lines.append("| lane | brief 文件 | sha256 | 已写出 |")
            lines.append("| --- | --- | --- | --- |")
            for f in wb["files"]:
                lines.append("| `%s` | `%s` | `%s` | %s |" % (
                    md_cell(f["lane_id"]), md_cell(f["path"]), md_cell(f.get("sha256") or "-"),
                    "是" if f.get("written") else "否"))
        lines.append("")
        lines.append("确定性命令示例（不自动启动任何外部 CLI/agent；仅生成派发包，由人/外部 orchestrator 分发）：")
        lines.append("")
        lines.append("```bash")
        lines.append("# 生成调度清单 + 每个 worker 的自包含 brief 文件（默认写出 <out>/swarm-workers/<lane>.md）")
        lines.append("python3 tools/efe_swarm.py --root <项目根> --out %s --harness generic --json" % dispatch["out_dir"])
        lines.append("# 人工/单 agent 串行模式（同一波次/批次顺序执行并如实标注串行）")
        lines.append("python3 tools/efe_swarm.py --root <项目根> --out %s --harness manual --json" % dispatch["out_dir"])
        lines.append("# 只生成调度清单、不写出 swarm-workers/*.md")
        lines.append("python3 tools/efe_swarm.py --root <项目根> --out %s --no-worker-briefs --json" % dispatch["out_dir"])
        lines.append("# 通用 harness 派发：读取 dispatch_batches / workers[].brief_path，把单个 brief 文件内容交给任一 harness 的 fresh agent/会话/任务；")
        lines.append("# worker 按 report_path 写报告与证据；orchestrator/人核对证据后再放行下一批；不依赖 tools.message.agent。")
        lines.append("```")
        lines.append("")

    if not dispatch["dispatch_ready"]:
        lines.append("## 不可派发（无 worker brief）")
        lines.append("")
        lines.append("- 当前状态为 `%s`：**不生成任何 worker brief、不创建 worker 线程、不消耗额度**。" % dispatch["status"])
        lines.append("- 不写出 `swarm-workers/*.md`；在写出模式下会清理此前由本工具生成的过期 brief 文件（保留非本工具生成的文件；`--no-write` 时不改动磁盘）。")
        lines.append("- 缺任一条件（solution-review 通过且 human_approved=true、worker-plan 已生成且就绪）时停在 `pending_human`/`BLOCKED`；本工具不会自动生成或批准技术方案，也不会手改门禁产物。")
        lines.append("- 解决 blockers / pending_human 后，重新运行 `python3 tools/efe_solution_review.py` → `python3 tools/efe_plan.py` → `python3 tools/efe_swarm.py --root <项目根> --out efe-output --json`。")
        lines.append("")

    if dispatch["dispatch_ready"]:
        lines.append("## 波次与批次（waves，%d；dispatch_batches，%d）" % (len(dispatch["waves"]), len(dispatch["dispatch_batches"])))
        lines.append("")
        lines.append("| 波次 | 名称 | 可并行 | lanes | 依赖 | active_limit | batches |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for w in dispatch["waves"]:
            lines.append("| %d | %s | %s | %s | %s | %d | %s |" % (
                w["wave"], md_cell(w["name"]), "是" if w["parallel"] else "否",
                md_cell(", ".join(w["lanes"])), md_cell(", ".join(w["depends_on"]) or "-"),
                w["active_limit"], md_cell("; ".join(",".join(b) for b in w["batches"]))))
        lines.append("")
        lines.append("### 派发批次")
        lines.append("")
        lines.append("| wave | batch | lanes | active_limit | 依赖 | 排队说明 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for b in dispatch["dispatch_batches"]:
            lines.append("| %d | %d | %s | %d | %s | %s |" % (
                b["wave"], b["batch"], md_cell(", ".join(b["lanes"])), b["active_limit"],
                md_cell(", ".join(b["depends_on"]) or "-"), md_cell(b.get("note") or "-")))
        lines.append("")

        lines.append("## Worker 派发清单（%d）" % len(dispatch["workers"]))
        lines.append("")
        lines.append("| lane | 类型 | 波次 | batch / 顺序 | 依赖 | 独占文件范围 | brief 文件 | 报告路径 | 审核 owner | 分支 / worktree |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for w in dispatch["workers"]:
            lines.append("| %s | %s（%s） | %d | %d / #%d | %s | %s | `%s` | `%s` | %s | `%s` / `%s` |" % (
                md_cell(w["lane_id"]), md_cell(w["worker_type_label"]), w["worker_type"], w["wave"],
                w.get("dispatch_batch", 1), w.get("run_order", 0),
                md_cell(", ".join(w["depends_on"]) or "-"), md_cell(", ".join(w["owns"])),
                md_cell(w.get("brief_path") or "-"),
                md_cell(w["report_path"]), md_cell(w["review_owner"] or "-"),
                md_cell(w["branch_suggestion"]), md_cell(w["worktree_suggestion"])))
        lines.append("")
        lines.append("### 各 worker brief 与验收命令")
        lines.append("")
        for w in dispatch["workers"]:
            lines.append("#### `%s` — %s（wave %d）" % (w["lane_id"], w["name"], w["wave"]))
            lines.append("")
            lines.append("- 类型：`%s`（%s）；建议线程标题：`%s`；Capy 派发通道：`%s`；非 Capy：`%s`（不依赖 Capy 工具）" % (
                w["worker_type"], w["worker_type_label"], w["suggested_thread_title"],
                w["dispatch_via"], w.get("brief_path") or "-"))
            lines.append("- 执行位置：wave %d；batch %d；顺序 #%d / %d" % (
                w["wave"], w.get("dispatch_batch", 1), w.get("run_order", 0), w.get("run_total", len(dispatch["workers"]))))
            lines.append("- brief 文件：`%s`（sha256=`%s`；written=`%s`）" % (
                w.get("brief_path") or "-", w.get("brief_sha256") or "-", str(w.get("brief_written")).lower()))
            lines.append("- 独占文件范围：%s" % ", ".join("`%s`" % p for p in w["owns"]))
            lines.append("- 报告路径：`%s`（仅本 lane 可写）" % w["report_path"])
            lines.append("- 验收命令：")
            for c in w["acceptance_commands"]:
                lines.append("  - [%s] `%s`%s" % (c["kind"], c["command"], (" — " + c["note"]) if c.get("note") else ""))
            lines.append("- 必须证据：%s" % "；".join(w["evidence"]))
            lines.append("")
            lines.append("```text")
            lines.append(w["brief"].rstrip())
            lines.append("```")
            lines.append("")

        lines.append("## 文件所有权（一个文件一个 owner；优先级：%s）" % dispatch["ownership_precedence"])
        lines.append("")
        lines.append("| 路径模式 | 唯一 owner | 说明 |")
        lines.append("| --- | --- | --- |")
        for o in dispatch["ownership"]:
            lines.append("| `%s` | `%s` | %s |" % (md_cell(o["pattern"]), md_cell(o["owner"]), md_cell(o["note"] or "-")))
        for o in dispatch["ownership_addendum"]:
            lines.append("| `%s` | `%s` | %s |" % (md_cell(o["pattern"]), md_cell(o["owner"]), md_cell(o["note"] or "-")))
        lines.append("")

        conv = dispatch["convergence"]
        lines.append("## 汇合、交叉回归与证据汇总")
        lines.append("")
        lines.append("- 汇合 owner：`%s`；审核 owner：`%s`" % (conv.get("owner") or "-", conv.get("review_owner") or "-"))
        lines.append("- 合并策略：%s" % (conv.get("merge_policy") or "-"))
        lines.append("- 人类审批边界：%s" % (conv.get("human_approval") or "-"))
        for item in conv.get("sequence") or []:
            lines.append("- 顺序：%s" % item)
        for item in conv.get("cross_regression") or []:
            lines.append("- 交叉回归：%s" % item)
        for cmd in conv.get("cross_regression_commands") or []:
            lines.append("- 交叉回归命令：`%s`" % cmd)
        lines.append("")
        ev = dispatch["evidence_aggregation"]
        lines.append("### 证据汇总要求")
        lines.append("")
        lines.append("- 报告目录：`%s`；worker 报告模式：`%s`；集成报告：`%s`；审核报告：`%s`" % (
            ev["report_root"], ev["worker_report_pattern"], ev["integrator_report"], ev["reviewer_report"]))
        lines.append("- 必需字段：%s" % ", ".join(ev["required_report_fields"]))
        for rule in ev["rules"]:
            lines.append("- %s" % rule)
        lines.append("")

    lines.append("## Capy /swarm 派发协议")
    lines.append("")
    cs = dispatch["capy_swarm"]
    lines.append("- 何时创建：%s" % cs["when"])
    lines.append("- 创建 worker 工具：`%s`；派发/回收消息：`%s`；回收/观察：%s" % (
        cs["create_workers_tool"], cs["dispatch_tool"], "；".join(cs["collect"])))
    lines.append("- 波次顺序：%s；最大同时运行 worker：`%s`" % (
        ", ".join(str(w) for w in cs["wave_order"]) or "-", cs["max_active_workers"]))
    lines.append("- 排队/并发：%s" % cs["queue_policy"])
    lines.append("- 失败重试：同一 lane 最多重试 `%s` 次；%s" % (
        RETRY_POLICY["max_retries_per_lane"], RETRY_POLICY["on_failure"]))
    lines.append("- 普通环境：%s" % cs["ordinary_environment_policy"])
    lines.append("- 不伪造：不得伪造 worker 线程、派发记录、执行结果、截图、命令输出或证据；缺证记未测/待补，工具失败记 `BLOCKED_TOOL`。")
    lines.append("")

    rb = port.get("runbook") or {}
    if rb:
        lines.append("## 非 Capy 执行手册（通用 harness / 人工串行）")
        lines.append("")
        if not dispatch["dispatch_ready"]:
            lines.append("- 当前状态为 `%s`：**不派发 worker、不生成 worker brief 文件**；补齐门禁/人工确认/worker-plan 后重跑。" % dispatch["status"])
            lines.append("")
        lines.append("### 波次/批次顺序与并发")
        lines.append("")
        lines.append("- 波次顺序：%s；串行顺序（无并行时）：%s；最大同时运行 worker：`%s`" % (
            ", ".join(str(w) for w in rb.get("wave_order") or []) or "-",
            " → ".join(rb.get("serial_order") or []) or "-",
            (rb.get("concurrency") or {}).get("max_active_workers", 0)))
        lines.append("- 并发/排队：%s" % ((rb.get("concurrency") or {}).get("queue_policy") or "-"))
        lines.append("- 无并行能力回退：%s" % ((rb.get("concurrency") or {}).get("no_parallel_fallback") or "-"))
        batches = rb.get("dispatch_batches") or []
        if batches:
            lines.append("")
            lines.append("| wave | batch | lanes | active_limit | 依赖 |")
            lines.append("| --- | --- | --- | --- | --- |")
            for b in batches:
                lines.append("| %d | %d | %s | %d | %s |" % (
                    b["wave"], b["batch"], md_cell(", ".join(b["lanes"])), b["active_limit"],
                    md_cell(", ".join(b.get("depends_on") or []) or "-")))
        lines.append("")
        lines.append("### 运行步骤")
        lines.append("")
        for step in rb.get("steps") or []:
            lines.append("- %s" % step)
        lines.append("")
        lines.append("### 回收与证据核对")
        lines.append("")
        lines.append("- 状态取值：%s" % ", ".join(rb.get("status_values") or []))
        lines.append("- 必填报告字段：%s" % ", ".join(rb.get("required_report_fields") or []))
        lines.append("- 证据规则：%s" % (rb.get("evidence_rule") or "-"))
        for chk in rb.get("collect_checks") or []:
            lines.append("- %s" % chk)
        lines.append("")
        lines.append("### 停止条件与边界")
        lines.append("")
        for sc in rb.get("stop_conditions") or []:
            lines.append("- %s" % sc)
        for bd in rb.get("boundaries") or []:
            lines.append("- %s" % bd)
        lines.append("- 外部执行：%s" % (rb.get("external_execution") or "-"))
        lines.append("")
        for m in port.get("modes") or []:
            for example in m.get("examples") or []:
                lines.append("- 通用 harness 示例：%s" % example)
        if any(m.get("examples") for m in port.get("modes") or []):
            lines.append("")

    lines.append("## 人工审批点（%d）" % len(dispatch["human_approval_points"]))
    lines.append("")
    for p in dispatch["human_approval_points"]:
        lines.append("- **%s**：%s" % (p["point"], p["reason"]))
    lines.append("")

    env = dispatch["environment"]
    lines.append("## 工具前置检查与环境")
    lines.append("")
    if env.get("present"):
        lines.append("- preflight：`%s`（来源 `%s`）；状态=`%s`" % (
            env.get("path") or "-", env.get("source") or "-", env.get("status") or "-"))
        lines.append("- 缺失必需/按栈需要工具：%s" % (", ".join(env.get("missing_required") or []) or "无"))
        lines.append("- 未检测到可选工具：%s" % (", ".join(env.get("missing_optional") or []) or "无"))
        if env.get("note"):
            lines.append("- 说明：%s" % env["note"])
    else:
        lines.append("- 未发现 `preflight.json`；建议先运行 `tools/efe_preflight.py`；缺失工具记 `BLOCKED_TOOL`/降级说明，不把工具缺失当业务失败、不伪造 PASS。")
    for w in env.get("warnings") or []:
        lines.append("- 警告：%s" % w)
    lines.append("")

    lines.append("## 风险与未确定项")
    lines.append("")
    lines.append("### 风险（%d）" % len(dispatch["risks"]))
    lines.append("")
    for r in dispatch["risks"]:
        lines.append("- **%s**：%s" % (r["risk"], r["mitigation"]))
    lines.append("")
    lines.append("### 未确定项（%d）" % len(dispatch["undetermined"]))
    lines.append("")
    if dispatch["undetermined"]:
        for u in dispatch["undetermined"]:
            lines.append("- %s" % u)
    else:
        lines.append("- 无")
    lines.append("")

    lines.append("## 下一步")
    lines.append("")
    if dispatch["dispatch_ready"]:
        lines.append("1. 选择执行模式并确认派发（方案确认与派发确认是两件事；不得把方案已确认当作已授权创建 worker）：Capy 原生需用户明确确认且 Captain 具备 crew/thread 权限；非 Capy 使用通用 agent harness 或人工串行，不依赖 Capy 工具。")
        lines.append("2. Capy 原生：Captain 具备 Capy crew/thread 权限且用户明确确认后，按波次/批次用 `tools.thread.create` 创建 worker，并用 `tools.message.agent` 派发对应 `worker.brief`；每批不超过并行上限 `%s`。" % par.get("max_active_workers"))
        lines.append("3. 非 Capy（通用 harness / 人工串行）：按 `dispatch_batches` 与 `workers[].run_order`，把单个 `swarm-workers/<lane>.md` 交给任一 harness 的 fresh agent/会话/任务或人工执行；每批不超过并行上限 `%s`；无并行能力时按同顺序串行执行并如实标注“串行执行（无并行）”。" % par.get("max_active_workers"))
        lines.append("4. 回收每个 worker 的报告（`workers/<lane>/report.md`、`verification/integration/report.md`、`verification/review/review-report.md`）；核对报告字段、文件范围、命令退出码、证据路径与被测 head；缺失、失败、未测、partial、BLOCKED_TOOL 不得当作完成；失败按重试策略处理，仍失败标 `BLOCKED` 上报人类。")
        lines.append("5. 汇合后由 integrator 重建同一版本跑交叉回归，independent-reviewer 独立审核；零缺陷才提交人类验收。")
        lines.append("6. 合并/发布/生产变更/凭据/真实外部系统由人类审批；swarm 不自动合并/发布/写生产，不自动启动外部 CLI/agent。")
    else:
        lines.append("1. 按 blockers / pending_human 解决门禁或人工确认问题；不得跳过门禁或伪造 ready。")
        lines.append("2. 重新运行 `tools/efe_solution_review.py` → `tools/efe_plan.py` → `tools/efe_swarm.py`，直到 `status=ready`。")
        lines.append("3. 就绪后选择执行模式：Capy 原生需用户明确确认且 Captain 具备权限，才可用 `tools.thread.create` / `tools.message.agent` 分波次派发；非 Capy 使用 `swarm-workers/<lane>.md`（通用 harness / 人工串行），不得伪造 worker 或线程。")
    lines.append("")
    return "\n".join(lines)


def write_outputs(root: Path, out_rel: str, dispatch: Dict[str, Any], markdown: str) -> None:
    out_dir = root / out_rel
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = dict(dispatch)
    payload.pop("markdown", None)
    payload.pop("_brief_files", None)
    (out_dir / "swarm-dispatch.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (out_dir / "swarm-dispatch.md").write_text(markdown, encoding="utf-8", newline="\n")
    briefs = dispatch.get("_brief_files") if isinstance(dispatch.get("_brief_files"), dict) else {}
    briefs_dir = out_dir / WORKER_BRIEFS_DIRNAME
    keep_names: Set[str] = set()
    if dispatch.get("dispatch_ready") and briefs:
        briefs_dir.mkdir(parents=True, exist_ok=True)
        for rel_path, content in sorted(briefs.items()):
            rel = normalize_rel_path(rel_path, "worker brief")
            target = (root / rel).resolve(strict=False)
            if not is_within(target, out_dir):
                raise SwarmError("E_PATH", "worker brief 路径越界: %s" % rel_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
            keep_names.add(target.name)
    cleanup_stale_briefs(briefs_dir, keep_names)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="efe_swarm.py",
        description="EFE swarm dispatch manifest: strict gate (solution-review pass + human_approved + ready worker-plan), per-worker self-contained briefs under <out>/swarm-workers/, ownership, acceptance commands, waves, parallelism cap, and harness-neutral dispatch protocols (Capy native / generic agent harness / manual serial). Offline; never calls platform APIs, never creates workers, never launches external CLIs/agents, never executes target code.",
    )
    p.add_argument("--root", default=".", help="target project root (default: .)")
    p.add_argument("--out", default="efe-output", help="output directory relative to --root (default: efe-output)")
    p.add_argument("--review", default=None, help="solution-review.json path relative to --root (default: <out>/solution-review.json)")
    p.add_argument("--plan", default=None, help="worker-plan.json path relative to --root (default: <out>/worker-plan.json)")
    p.add_argument("--harness", default="auto", help="dispatch protocol preference: auto | capy | generic | manual (default: auto; all harness-neutral modes are always described; never auto-creates workers)")
    p.add_argument("--no-worker-briefs", action="store_true", help="do not write per-worker brief files under <out>/swarm-workers/ (worker.brief stays in swarm-dispatch.md/json; stale generated brief files are removed)")
    p.add_argument("--json", action="store_true", help="print dispatch JSON to stdout instead of Markdown")
    p.add_argument("--no-write", action="store_true", help="do not write swarm-dispatch.md/json or worker brief files")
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
        try:
            resolve_output_dir(root, out_rel)
        except ValueError as exc:
            raise SwarmError("E_OUT", str(exc)) from exc
        review_rel = normalize_rel_path(args.review, "--review") if args.review else (Path(out_rel) / "solution-review.json").as_posix()
        plan_rel = normalize_rel_path(args.plan, "--plan") if args.plan else (Path(out_rel) / "worker-plan.json").as_posix()
        harness = normalize_harness_arg(args.harness)
        dispatch = build_dispatch(
            root, out_rel, review_rel, plan_rel,
            harness=harness,
            write_briefs=not args.no_worker_briefs,
            will_write=not args.no_write,
        )
        if not args.no_write:
            write_outputs(root, out_rel, dispatch, dispatch["markdown"])
    except SwarmError as exc:
        print("[ERROR] %s: %s" % (exc.code, exc.message), file=sys.stderr)
        return 2
    except OSError as exc:
        print("[ERROR] 写入/读取失败: %s" % exc, file=sys.stderr)
        return 2

    if args.json:
        out = dict(dispatch)
        out.pop("markdown", None)
        out.pop("_brief_files", None)
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(dispatch["markdown"])
        print("[swarm] status=%s；workers=%d；waves=%d；并行上限=%s；auto_create_workers=false；harness=%s；worker_briefs=%d" % (
            dispatch["status"], len(dispatch["workers"]), len(dispatch["waves"]),
            dispatch["parallelism"].get("max_active_workers", 0),
            dispatch.get("execution_mode", "-"),
            (dispatch.get("portable") or {}).get("worker_briefs", {}).get("count", 0)))
    return 0 if dispatch["dispatch_ready"] else 1


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
