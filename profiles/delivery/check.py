#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Delivery outputs gate (profile=delivery, Python standard library only).

Offline, read-only material gate for the O01-O10 delivery output checklist.
It validates a structured `delivery-outputs.json` index and its evidence paths.
It does NOT prove that the underlying work, UI comparison, usability, risk
assessment, trust curve or public PR is truthful or complete; it only checks
that the required O01-O10 entries are present in order, separated by status,
backed by existing non-placeholder evidence, and internally consistent.

O01-O10 are a delivery checklist, NOT D16 and NOT a replacement for D1-D15.

Exit codes: 0 pass, 1 fail, 2 error, 3 not_applicable.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

PROFILE = "delivery"
VERSION = "1.0.0"
EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_ERROR = 2
EXIT_NOT_APPLICABLE = 3

OUTPUTS_FILE = "delivery-outputs.json"
OUTPUT_IDS = ["O%02d" % i for i in range(1, 11)]
OUTPUT_TITLES = {
    "O01": "系统模块功能（系统自身）",
    "O02": "接口测试报告",
    "O03": "UI 原型/设计或旧版界面对比测试报告",
    "O04": "流程验证测试报告",
    "O05": "系统功能可用性评估报告",
    "O06": "风险评估报告",
    "O07": "模型信任曲线成长评估",
    "O08": "工程围栏 RSI 自循环优化建议",
    "O09": "需要人类优化建议",
    "O10": "工程围栏优化 patch 补丁与公开仓 PR",
}
OUTPUT_STATUSES = {"pass", "fail", "blocked", "not_run", "simulated", "not_applicable"}
FLOW_RESULTS = {"pass", "fail", "blocked", "not_run", "simulated", "not_applicable"}
RSI_STATES = {"proposed", "landed", "verified"}
MERGE_STATUSES = {"not_submitted", "open", "merged", "closed"}
BACKFILL_STATUSES = {"not_needed", "pending", "done"}
REPORT_STAGES = {"stage", "acceptance"}
PLACEHOLDERS = {
    "",
    "tbd",
    "todo",
    "n/a",
    "na",
    "none",
    "null",
    "待定",
    "待补",
    "占位",
    "example",
    "sample",
    "示例",
}
SHA_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")
PR_URL_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)$"
)
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$")
FORBIDDEN_USABILITY_METHODS = {
    "http 200",
    "http200",
    "http 2xx",
    "页面有元素",
    "系统在线",
    "接口返回200",
    "接口返回 200",
    "200",
}
TOP_KEYS = {
    "schema_version",
    "version",
    "head",
    "generated_at",
    "owner",
    "reviewer",
    "reviewed_at",
    "review_status",
    "scope",
    "report_stage",
    "outputs",
    "notes",
}
REVIEW_STATUSES = {"pending", "approved", "rejected"}
OUTPUT_KEYS = {"id", "title", "status", "summary", "evidence", "details", "reason", "owner", "notes"}


class GateError(Exception):
    pass


class NotApplicable(Exception):
    pass


@dataclass
class Finding:
    rule: str
    path: str
    line: int
    message: str


@dataclass
class OutputCheck:
    output_id: str
    status: str = ""
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    evidence_count: int = 0
    details_ok: bool = False


def finding(rule: str, path: str, line: int, message: str) -> Dict[str, Any]:
    return {"rule": rule, "path": path, "line": int(line), "message": message}


def is_placeholder(value: Any) -> bool:
    if not isinstance(value, str):
        return True
    s = value.strip()
    if not s:
        return True
    if s.lower() in PLACEHOLDERS:
        return True
    if re.fullmatch(r"<[^>]+>", s):
        return True
    if s.startswith("${") and s.endswith("}"):
        return True
    return False


def require_text(value: Any, label: str, errors: List[str]) -> Optional[str]:
    if not isinstance(value, str) or is_placeholder(value):
        errors.append(f"{label} 必须是非占位字符串")
        return None
    return value.strip()


def require_bool(value: Any, label: str, errors: List[str], expected: Optional[bool] = None) -> Optional[bool]:
    if not isinstance(value, bool):
        errors.append(f"{label} 必须是布尔值")
        return None
    if expected is not None and value is not expected:
        errors.append(f"{label} 必须为 {str(expected).lower()}")
    return value


def require_list(value: Any, label: str, errors: List[str], non_empty: bool = False) -> List[Any]:
    if not isinstance(value, list):
        errors.append(f"{label} 必须是数组")
        return []
    if non_empty and not value:
        errors.append(f"{label} 不能为空")
    return value


def require_dict(value: Any, label: str, errors: List[str]) -> Dict[str, Any]:
    if not isinstance(value, dict):
        errors.append(f"{label} 必须是对象")
        return {}
    return value


def check_unknown_keys(obj: Dict[str, Any], allowed: set, label: str, errors: List[str]) -> None:
    unknown = set(obj.keys()) - allowed
    if unknown:
        errors.append(f"{label} 含未知字段: " + ", ".join(sorted(unknown)))


def normalize_rel_path(value: Any, label: str, errors: List[str]) -> Optional[str]:
    if not isinstance(value, str) or is_placeholder(value):
        errors.append(f"{label} 必须是非占位相对路径")
        return None
    s = value.strip().replace("\\", "/")
    if s.startswith("/") or re.match(r"^[A-Za-z]:", s) or s.startswith("//"):
        errors.append(f"{label} 不允许绝对路径/盘符/UNC: {value!r}")
        return None
    parts: List[str] = []
    for part in s.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            errors.append(f"{label} 不允许 .. 越界: {value!r}")
            return None
        parts.append(part)
    if not parts:
        errors.append(f"{label} 路径为空")
        return None
    return "/".join(parts)


def resolve_inside(root: Path, rel: str) -> Optional[Path]:
    cand = (root / rel).resolve(strict=False)
    try:
        cand.relative_to(root.resolve(strict=False))
    except ValueError:
        return None
    return cand


def file_is_placeholder(path: Path) -> bool:
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace").strip()
    except OSError:
        return True
    if not text:
        return True
    if len(text) < 400:
        low = text.lower()
        if any(tok in low for tok in ("<todo>", "<tbd>", "待补", "占位", "placeholder")):
            return True
    return False


RE_PLACEHOLDER_LINE = re.compile(
    r"^(?:<[^>]*>|\{[^}]*\}|todo\b.*|tbd\b.*|待补.*|待补充.*|待确认.*|占位.*|placeholder\b.*|n/?a|none|\.{3,}|…+)$",
    re.I,
)


def file_has_substantive_markdown(path: Path) -> bool:
    """Require real content beyond headings, quotes or placeholder lines."""
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return False
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith(("#", ">", "```", "<!--")):
            continue
        s = re.sub(r"^(?:[-*+]|\d+[.)])\s*", "", s).strip()
        if len(s) < 4:
            continue
        if RE_PLACEHOLDER_LINE.match(s):
            continue
        return True
    return False


def check_evidence_paths(
    root: Path,
    values: Any,
    label: str,
    errors: List[str],
    *,
    non_empty: bool = True,
    require_file: bool = False,
) -> int:
    items = require_list(values, label, errors, non_empty=non_empty)
    count = 0
    for i, item in enumerate(items):
        rel = normalize_rel_path(item, f"{label}[{i}]", errors)
        if rel is None:
            continue
        path = resolve_inside(root, rel)
        if path is None:
            errors.append(f"{label}[{i}] 路径越界: {rel}")
            continue
        if not path.exists():
            errors.append(f"{label}[{i}] 证据路径不存在: {rel}")
            continue
        if require_file and not path.is_file():
            errors.append(f"{label}[{i}] 必须是文件: {rel}")
            continue
        if path.is_file():
            if file_is_placeholder(path):
                errors.append(f"{label}[{i}] 证据文件为空或占位: {rel}")
                continue
        elif path.is_dir():
            if not any(path.iterdir()):
                errors.append(f"{label}[{i}] 证据目录为空: {rel}")
                continue
        count += 1
    return count


def parse_iso_datetime(value: Any, label: str, errors: List[str]) -> Optional[datetime]:
    if not isinstance(value, str) or not ISO_RE.fullmatch(value.strip()):
        errors.append(f"{label} 必须是带时区的 ISO8601 时间")
        return None
    s = value.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        errors.append(f"{label} 不是有效 ISO8601 时间")
        return None
    if dt.tzinfo is None:
        errors.append(f"{label} 必须带时区")
        return None
    return dt


def check_o01(root: Path, details: Dict[str, Any], errors: List[str]) -> None:
    check_unknown_keys(details, {"module"}, "O01.details", errors)
    module = require_dict(details.get("module"), "O01.details.module", errors)
    if not module:
        return
    check_unknown_keys(module, {"name", "version", "entry", "repro", "scope"}, "O01.details.module", errors)
    for key in ("name", "version", "entry", "repro", "scope"):
        require_text(module.get(key), f"O01.details.module.{key}", errors)


def check_o02(root: Path, details: Dict[str, Any], errors: List[str]) -> None:
    check_unknown_keys(details, {"api_latency"}, "O02.details", errors)
    api = require_dict(details.get("api_latency"), "O02.details.api_latency", errors)
    if not api:
        return
    check_unknown_keys(
        api,
        {"report_path", "status", "plan_priority", "fallback_3s", "per_interface", "human_approvals"},
        "O02.details.api_latency",
        errors,
    )
    report_rel = normalize_rel_path(api.get("report_path"), "O02.details.api_latency.report_path", errors)
    if report_rel:
        report_path = resolve_inside(root, report_rel)
        if report_path is None:
            errors.append(f"O02.details.api_latency.report_path 路径越界: {report_rel}")
        elif not report_path.is_file():
            errors.append(f"O02.details.api_latency.report_path 不存在或不是文件: {report_rel}")
        elif file_is_placeholder(report_path):
            errors.append(f"O02.details.api_latency.report_path 为空或占位: {report_rel}")
    status = api.get("status")
    if status not in OUTPUT_STATUSES:
        errors.append(f"O02.details.api_latency.status 必须为 {sorted(OUTPUT_STATUSES)}")
    require_bool(api.get("plan_priority"), "O02.details.api_latency.plan_priority", errors, True)
    require_bool(api.get("fallback_3s"), "O02.details.api_latency.fallback_3s", errors, True)
    require_bool(api.get("per_interface"), "O02.details.api_latency.per_interface", errors, True)
    if "human_approvals" in api:
        require_list(api.get("human_approvals"), "O02.details.api_latency.human_approvals", errors)


def check_o03(root: Path, details: Dict[str, Any], errors: List[str]) -> None:
    check_unknown_keys(details, {"ui_comparison"}, "O03.details", errors)
    ui = require_dict(details.get("ui_comparison"), "O03.details.ui_comparison", errors)
    if not ui:
        return
    check_unknown_keys(
        ui,
        {"baseline", "same_state", "screenshots", "differences", "unverified"},
        "O03.details.ui_comparison",
        errors,
    )
    require_text(ui.get("baseline"), "O03.details.ui_comparison.baseline", errors)
    require_bool(ui.get("same_state"), "O03.details.ui_comparison.same_state", errors, True)
    check_evidence_paths(
        root,
        ui.get("screenshots"),
        "O03.details.ui_comparison.screenshots",
        errors,
        non_empty=True,
        require_file=True,
    )
    differences = require_list(ui.get("differences"), "O03.details.ui_comparison.differences", errors)
    for i, item in enumerate(differences):
        d = require_dict(item, f"O03.details.ui_comparison.differences[{i}]", errors)
        if not d:
            continue
        check_unknown_keys(
            d,
            {"item", "severity", "evidence", "note"},
            f"O03.details.ui_comparison.differences[{i}]",
            errors,
        )
        require_text(d.get("item"), f"O03.details.ui_comparison.differences[{i}].item", errors)
        severity = d.get("severity")
        if severity not in {"blocker", "major", "minor", "none"}:
            errors.append(
                f"O03.details.ui_comparison.differences[{i}].severity 必须为 blocker/major/minor/none"
            )
        if "evidence" in d:
            check_evidence_paths(
                root,
                [d.get("evidence")],
                f"O03.details.ui_comparison.differences[{i}].evidence",
                errors,
                non_empty=True,
            )
    unverified = require_list(ui.get("unverified"), "O03.details.ui_comparison.unverified", errors)
    for i, item in enumerate(unverified):
        require_text(item, f"O03.details.ui_comparison.unverified[{i}]", errors)


def check_o04(root: Path, details: Dict[str, Any], errors: List[str]) -> None:
    check_unknown_keys(details, {"flows"}, "O04.details", errors)
    flows = require_list(details.get("flows"), "O04.details.flows", errors, non_empty=True)
    for i, item in enumerate(flows):
        flow = require_dict(item, f"O04.details.flows[{i}]", errors)
        if not flow:
            continue
        check_unknown_keys(
            flow,
            {"name", "preconditions", "steps", "expected", "actual", "result", "evidence", "unverified", "reason"},
            f"O04.details.flows[{i}]",
            errors,
        )
        require_text(flow.get("name"), f"O04.details.flows[{i}].name", errors)
        pre = flow.get("preconditions")
        if isinstance(pre, str):
            require_text(pre, f"O04.details.flows[{i}].preconditions", errors)
        elif isinstance(pre, list):
            if not pre:
                errors.append(f"O04.details.flows[{i}].preconditions 不能为空")
            for j, p in enumerate(pre):
                require_text(p, f"O04.details.flows[{i}].preconditions[{j}]", errors)
        else:
            errors.append(f"O04.details.flows[{i}].preconditions 必须是字符串或数组")
        steps = require_list(flow.get("steps"), f"O04.details.flows[{i}].steps", errors, non_empty=True)
        for j, step in enumerate(steps):
            require_text(step, f"O04.details.flows[{i}].steps[{j}]", errors)
        require_text(flow.get("expected"), f"O04.details.flows[{i}].expected", errors)
        require_text(flow.get("actual"), f"O04.details.flows[{i}].actual", errors)
        result = flow.get("result")
        if result not in FLOW_RESULTS:
            errors.append(f"O04.details.flows[{i}].result 必须为 {sorted(FLOW_RESULTS)}")
        if result != "pass":
            require_text(flow.get("reason"), f"O04.details.flows[{i}].reason", errors)
        check_evidence_paths(
            root,
            flow.get("evidence"),
            f"O04.details.flows[{i}].evidence",
            errors,
            non_empty=True,
        )
        unverified = require_list(
            flow.get("unverified"), f"O04.details.flows[{i}].unverified", errors
        )
        for j, u in enumerate(unverified):
            require_text(u, f"O04.details.flows[{i}].unverified[{j}]", errors)


def check_o05(root: Path, details: Dict[str, Any], errors: List[str]) -> None:
    check_unknown_keys(details, {"usability"}, "O05.details", errors)
    usability = require_dict(details.get("usability"), "O05.details.usability", errors)
    if not usability:
        return
    check_unknown_keys(
        usability,
        {"assessment_method", "user_tasks"},
        "O05.details.usability",
        errors,
    )
    method = require_text(
        usability.get("assessment_method"), "O05.details.usability.assessment_method", errors
    )
    if method is not None and method.strip().lower() in FORBIDDEN_USABILITY_METHODS:
        errors.append(
            "O05.details.usability.assessment_method 不能只用 HTTP 200 / 页面有元素 / 系统在线代替用户任务完成评估"
        )
    tasks = require_list(
        usability.get("user_tasks"), "O05.details.usability.user_tasks", errors, non_empty=True
    )
    for i, item in enumerate(tasks):
        task = require_dict(item, f"O05.details.usability.user_tasks[{i}]", errors)
        if not task:
            continue
        check_unknown_keys(
            task,
            {"task", "completed", "blockers", "limits", "evidence", "notes"},
            f"O05.details.usability.user_tasks[{i}]",
            errors,
        )
        require_text(task.get("task"), f"O05.details.usability.user_tasks[{i}].task", errors)
        require_bool(task.get("completed"), f"O05.details.usability.user_tasks[{i}].completed", errors)
        blockers = require_list(
            task.get("blockers"), f"O05.details.usability.user_tasks[{i}].blockers", errors
        )
        for j, b in enumerate(blockers):
            require_text(b, f"O05.details.usability.user_tasks[{i}].blockers[{j}]", errors)
        limits = require_list(
            task.get("limits"), f"O05.details.usability.user_tasks[{i}].limits", errors
        )
        for j, lim in enumerate(limits):
            require_text(lim, f"O05.details.usability.user_tasks[{i}].limits[{j}]", errors)
        check_evidence_paths(
            root,
            task.get("evidence"),
            f"O05.details.usability.user_tasks[{i}].evidence",
            errors,
            non_empty=True,
        )


def check_o06(root: Path, details: Dict[str, Any], errors: List[str]) -> None:
    check_unknown_keys(details, {"risks", "none_declared", "rationale"}, "O06.details", errors)
    risks = require_list(details.get("risks"), "O06.details.risks", errors)
    if not risks:
        require_bool(details.get("none_declared"), "O06.details.none_declared", errors, True)
        require_text(details.get("rationale"), "O06.details.rationale", errors)
        return
    for i, item in enumerate(risks):
        risk = require_dict(item, f"O06.details.risks[{i}]", errors)
        if not risk:
            continue
        check_unknown_keys(
            risk,
            {"risk", "basis", "impact", "mitigation", "owner", "retest", "severity"},
            f"O06.details.risks[{i}]",
            errors,
        )
        for key in ("risk", "basis", "impact", "mitigation", "owner", "retest"):
            require_text(risk.get(key), f"O06.details.risks[{i}].{key}", errors)
        if "severity" in risk and risk.get("severity") not in {"blocker", "major", "minor"}:
            errors.append(f"O06.details.risks[{i}].severity 必须为 blocker/major/minor")


def check_o07(root: Path, details: Dict[str, Any], errors: List[str]) -> None:
    check_unknown_keys(details, {"trust_curve"}, "O07.details", errors)
    tc = require_dict(details.get("trust_curve"), "O07.details.trust_curve", errors)
    if not tc:
        return
    check_unknown_keys(tc, {"models"}, "O07.details.trust_curve", errors)
    models = require_list(tc.get("models"), "O07.details.trust_curve.models", errors, non_empty=True)
    for i, item in enumerate(models):
        model = require_dict(item, f"O07.details.trust_curve.models[{i}]", errors)
        if not model:
            continue
        check_unknown_keys(
            model,
            {
                "model",
                "task",
                "stage",
                "sample_size",
                "data_sufficient",
                "trend",
                "upgrade_basis",
                "human_confirmed",
                "auto_privilege_change",
                "upgrade_applied",
                "insufficient_data_note",
                "score",
                "growth",
                "confidence_score",
                "confirmed_by",
            },
            f"O07.details.trust_curve.models[{i}]",
            errors,
        )
        for key in ("model", "task", "stage", "trend", "upgrade_basis"):
            require_text(model.get(key), f"O07.details.trust_curve.models[{i}].{key}", errors)
        sample_size = model.get("sample_size")
        if type(sample_size) is not int or sample_size < 0:
            errors.append(f"O07.details.trust_curve.models[{i}].sample_size 必须是非负整数")
        data_sufficient = require_bool(
            model.get("data_sufficient"),
            f"O07.details.trust_curve.models[{i}].data_sufficient",
            errors,
        )
        require_bool(
            model.get("auto_privilege_change"),
            f"O07.details.trust_curve.models[{i}].auto_privilege_change",
            errors,
            False,
        )
        human_confirmed = require_bool(
            model.get("human_confirmed"),
            f"O07.details.trust_curve.models[{i}].human_confirmed",
            errors,
        )
        upgrade_applied = model.get("upgrade_applied", False)
        require_bool(
            upgrade_applied,
            f"O07.details.trust_curve.models[{i}].upgrade_applied",
            errors,
        )
        if data_sufficient is True and type(sample_size) is int and sample_size < 1:
            errors.append(
                f"O07.details.trust_curve.models[{i}].sample_size 在 data_sufficient=true 时必须 >= 1"
            )
        if data_sufficient is False:
            require_text(
                model.get("insufficient_data_note"),
                f"O07.details.trust_curve.models[{i}].insufficient_data_note",
                errors,
            )
            for key in ("score", "growth", "confidence_score"):
                if key in model and model.get(key) is not None:
                    errors.append(
                        f"O07.details.trust_curve.models[{i}].{key} 在 data_sufficient=false 时不得填写（不得捏造分数/增长）"
                    )
        if upgrade_applied is True:
            if data_sufficient is not True:
                errors.append(
                    f"O07.details.trust_curve.models[{i}] 在数据不足时不得应用信任升级"
                )
            if human_confirmed is not True:
                errors.append(
                    f"O07.details.trust_curve.models[{i}] 应用信任升级必须有 human_confirmed=true（不得自动升权）"
                )
            require_text(
                model.get("confirmed_by"),
                f"O07.details.trust_curve.models[{i}].confirmed_by",
                errors,
            )


def check_o08(root: Path, details: Dict[str, Any], errors: List[str]) -> None:
    check_unknown_keys(details, {"rsi", "none_declared", "rationale"}, "O08.details", errors)
    items = require_list(details.get("rsi"), "O08.details.rsi", errors)
    if not items:
        require_bool(details.get("none_declared"), "O08.details.none_declared", errors, True)
        require_text(details.get("rationale"), "O08.details.rationale", errors)
        return
    for i, item in enumerate(items):
        rsi = require_dict(item, f"O08.details.rsi[{i}]", errors)
        if not rsi:
            continue
        check_unknown_keys(
            rsi,
            {"defect", "root_cause", "fence_change", "retest", "state", "evidence", "verified_by"},
            f"O08.details.rsi[{i}]",
            errors,
        )
        for key in ("defect", "root_cause", "fence_change", "retest"):
            require_text(rsi.get(key), f"O08.details.rsi[{i}].{key}", errors)
        state = rsi.get("state")
        if state not in RSI_STATES:
            errors.append(f"O08.details.rsi[{i}].state 必须为 proposed/landed/verified")
        check_evidence_paths(
            root,
            rsi.get("evidence"),
            f"O08.details.rsi[{i}].evidence",
            errors,
            non_empty=True,
        )
        if state == "verified":
            require_text(rsi.get("verified_by"), f"O08.details.rsi[{i}].verified_by", errors)


def check_o09(root: Path, details: Dict[str, Any], errors: List[str]) -> None:
    check_unknown_keys(details, {"human_actions", "none_declared", "rationale"}, "O09.details", errors)
    actions = require_list(details.get("human_actions"), "O09.details.human_actions", errors)
    if not actions:
        require_bool(details.get("none_declared"), "O09.details.none_declared", errors, True)
        require_text(details.get("rationale"), "O09.details.rationale", errors)
        return
    for i, item in enumerate(actions):
        action = require_dict(item, f"O09.details.human_actions[{i}]", errors)
        if not action:
            continue
        check_unknown_keys(
            action,
            {
                "reason",
                "suggestion",
                "decision_needed",
                "owner",
                "human_opinion",
                "human_confirmed",
                "confirmed_by",
            },
            f"O09.details.human_actions[{i}]",
            errors,
        )
        for key in ("reason", "suggestion", "decision_needed", "owner"):
            require_text(action.get(key), f"O09.details.human_actions[{i}].{key}", errors)
        has_opinion = "human_opinion" in action and action.get("human_opinion") is not None
        confirmed = action.get("human_confirmed", False)
        require_bool(
            confirmed,
            f"O09.details.human_actions[{i}].human_confirmed",
            errors,
        )
        if has_opinion:
            require_text(
                action.get("human_opinion"),
                f"O09.details.human_actions[{i}].human_opinion",
                errors,
            )
            if confirmed is not True:
                errors.append(
                    f"O09.details.human_actions[{i}].human_opinion 必须经 human_confirmed=true 才能填写（不得虚构人类意见）"
                )
            require_text(
                action.get("confirmed_by"),
                f"O09.details.human_actions[{i}].confirmed_by",
                errors,
            )
        elif confirmed is True:
            errors.append(
                f"O09.details.human_actions[{i}].human_confirmed=true 但缺少 human_opinion"
            )


def check_o10(root: Path, details: Dict[str, Any], errors: List[str], report_stage: str) -> None:
    check_unknown_keys(details, {"patch"}, "O10.details", errors)
    patch = require_dict(details.get("patch"), "O10.details.patch", errors)
    if not patch:
        return
    check_unknown_keys(
        patch,
        {
            "local_patch",
            "public_repo",
            "pr_url",
            "merge_status",
            "base",
            "head",
            "version",
            "verification",
            "merge_commit",
            "local_patch_is_not_pr",
            "pr_submitted",
            "pr_url_backfill",
            "sanitization",
            "discovery",
            "minimal_repro",
            "regression_case",
            "rule_change",
            "retest",
            "upstream_access",
            "fork_repo",
            "review_status",
            "absorption",
            "no_upstream_change",
            "rationale",
        },
        "O10.details.patch",
        errors,
    )
    local_rel = normalize_rel_path(
        patch.get("local_patch"), "O10.details.patch.local_patch", errors
    )
    if local_rel:
        local_path = resolve_inside(root, local_rel)
        if local_path is None:
            errors.append(f"O10.details.patch.local_patch 路径越界: {local_rel}")
        elif not local_path.is_file():
            errors.append(f"O10.details.patch.local_patch 不存在或不是文件: {local_rel}")
        elif file_is_placeholder(local_path):
            errors.append(f"O10.details.patch.local_patch 为空或占位: {local_rel}")
        else:
            try:
                patch_text = local_path.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                patch_text = ""
            if "diff --git" not in patch_text and not patch_text.startswith("From "):
                errors.append(
                    f"O10.details.patch.local_patch 不是可识别的 patch（需含 diff --git 或 git format-patch 头）: {local_rel}"
                )
    public_repo = require_text(
        patch.get("public_repo"), "O10.details.patch.public_repo", errors
    )
    if public_repo is not None and not REPO_RE.fullmatch(public_repo):
        errors.append("O10.details.patch.public_repo 必须为 owner/repo 格式")
    merge_status = patch.get("merge_status")
    if merge_status not in MERGE_STATUSES:
        errors.append(f"O10.details.patch.merge_status 必须为 {sorted(MERGE_STATUSES)}")
    pr_url = patch.get("pr_url")
    if not isinstance(pr_url, str):
        errors.append("O10.details.patch.pr_url 必须是字符串")
        pr_url = ""
    pr_url = pr_url.strip()
    if merge_status == "not_submitted":
        if pr_url:
            errors.append("O10.details.patch.merge_status=not_submitted 时 pr_url 必须为空（本地 patch 不是已提 PR）")
    else:
        m = PR_URL_RE.fullmatch(pr_url)
        if not m:
            errors.append(
                "O10.details.patch.pr_url 必须为公开 GitHub PR 链接 https://github.com/<owner>/<repo>/pull/<n>"
            )
        elif public_repo is not None and f"{m.group(1)}/{m.group(2)}".lower() != public_repo.lower():
            errors.append("O10.details.patch.pr_url 与 public_repo 不一致")
    require_bool(
        patch.get("local_patch_is_not_pr"),
        "O10.details.patch.local_patch_is_not_pr",
        errors,
        True,
    )
    pr_submitted = require_bool(
        patch.get("pr_submitted"), "O10.details.patch.pr_submitted", errors
    )
    if merge_status == "not_submitted" and pr_submitted is True:
        errors.append("O10.details.patch.merge_status=not_submitted 时 pr_submitted 必须为 false")
    if merge_status in {"open", "merged", "closed"} and pr_submitted is False:
        errors.append("O10.details.patch 已提交 PR 时 pr_submitted 必须为 true")
    backfill = patch.get("pr_url_backfill")
    if backfill not in BACKFILL_STATUSES:
        errors.append(f"O10.details.patch.pr_url_backfill 必须为 {sorted(BACKFILL_STATUSES)}")
    if merge_status == "not_submitted" and backfill == "done":
        errors.append("O10.details.patch.merge_status=not_submitted 时 pr_url_backfill 不能为 done")
    if merge_status in {"open", "merged", "closed"} and backfill != "done":
        errors.append("O10.details.patch 已提交 PR 时 pr_url_backfill 必须为 done")
    for key in ("base", "head", "version", "verification"):
        require_text(patch.get(key), f"O10.details.patch.{key}", errors)
    for key in ("discovery", "rule_change", "retest", "absorption", "review_status"):
        require_text(patch.get(key), f"O10.details.patch.{key}", errors)
    for key in ("minimal_repro", "regression_case"):
        rel = normalize_rel_path(patch.get(key), f"O10.details.patch.{key}", errors)
        if rel:
            p = resolve_inside(root, rel)
            if p is None:
                errors.append(f"O10.details.patch.{key} 路径越界: {rel}")
            elif not p.is_file():
                errors.append(f"O10.details.patch.{key} 不存在或不是文件: {rel}")
            elif file_is_placeholder(p):
                errors.append(f"O10.details.patch.{key} 为空或占位: {rel}")
            elif not file_has_substantive_markdown(p):
                errors.append(f"O10.details.patch.{key} 仅有标题或无实质复现/回归内容: {rel}")
    upstream_access = patch.get("upstream_access")
    if upstream_access not in {"direct", "fork", "not_authorized"}:
        errors.append("O10.details.patch.upstream_access 必须为 direct/fork/not_authorized")
    if upstream_access == "fork":
        fork_repo = require_text(patch.get("fork_repo"), "O10.details.patch.fork_repo", errors)
        if fork_repo is not None and not REPO_RE.fullmatch(fork_repo):
            errors.append("O10.details.patch.fork_repo 必须为 owner/repo 格式")
    if upstream_access == "not_authorized":
        if merge_status != "not_submitted":
            errors.append("O10.details.patch.upstream_access=not_authorized 时 merge_status 必须为 not_submitted")
        if pr_submitted is True:
            errors.append("O10.details.patch.upstream_access=not_authorized 时 pr_submitted 必须为 false")
    if merge_status == "merged":
        require_text(patch.get("merge_commit"), "O10.details.patch.merge_commit", errors)
    sanitization = require_dict(
        patch.get("sanitization"), "O10.details.patch.sanitization", errors
    )
    if sanitization:
        check_unknown_keys(
            sanitization,
            {"checked", "notes"},
            "O10.details.patch.sanitization",
            errors,
        )
        require_bool(
            sanitization.get("checked"),
            "O10.details.patch.sanitization.checked",
            errors,
            True,
        )
        require_text(
            sanitization.get("notes"),
            "O10.details.patch.sanitization.notes",
            errors,
        )
    if report_stage == "acceptance" and merge_status == "not_submitted":
        errors.append(
            "report_stage=acceptance 时 O10 必须已提交公开 PR（merge_status=open/merged/closed），不能把本地 patch 当已提 PR"
        )
    if merge_status == "not_submitted" and patch.get("no_upstream_change") is True:
        errors.append("O10.details.patch 同时声明 not_submitted 与 no_upstream_change 矛盾")
    if patch.get("no_upstream_change") is True and merge_status != "not_submitted":
        errors.append("O10.details.patch.no_upstream_change=true 时 merge_status 必须为 not_submitted")


def validate_output(
    root: Path,
    raw: Any,
    index: int,
    report_stage: str,
) -> Tuple[Optional[OutputCheck], List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    if not isinstance(raw, dict):
        return None, [f"outputs[{index}] 必须是对象"], warnings
    check_unknown_keys(raw, OUTPUT_KEYS, f"outputs[{index}]", errors)
    oid = raw.get("id")
    if oid not in OUTPUT_IDS:
        errors.append(f"outputs[{index}].id 必须为 O01–O10，实际为 {oid!r}")
        oid = OUTPUT_IDS[index] if index < len(OUTPUT_IDS) else f"O{index + 1:02d}"
    if oid != OUTPUT_IDS[index]:
        errors.append(f"outputs[{index}] 顺序错误：应为 {OUTPUT_IDS[index]}，实际为 {oid}")
    title = raw.get("title")
    if not isinstance(title, str) or is_placeholder(title):
        errors.append(f"{oid}.title 必须是非占位字符串")
    status = raw.get("status")
    if status not in OUTPUT_STATUSES:
        errors.append(f"{oid}.status 必须为 {sorted(OUTPUT_STATUSES)}")
        status = "fail"
    summary = raw.get("summary")
    if not isinstance(summary, str) or is_placeholder(summary):
        errors.append(f"{oid}.summary 必须是非占位字符串")
    if "owner" in raw:
        require_text(raw.get("owner"), f"{oid}.owner", errors)
    if "notes" in raw and not isinstance(raw.get("notes"), str):
        errors.append(f"{oid}.notes 必须是字符串")
    evidence_count = check_evidence_paths(
        root, raw.get("evidence"), f"{oid}.evidence", errors, non_empty=True
    )
    details = raw.get("details")
    if not isinstance(details, dict):
        errors.append(f"{oid}.details 必须是对象")
        details = {}
    if status == "not_applicable":
        require_text(raw.get("reason"), f"{oid}.reason", errors)
        if oid == "O01":
            errors.append("O01 系统模块必须交付，不能标记为 not_applicable")
        if oid == "O10":
            patch = details.get("patch") if isinstance(details.get("patch"), dict) else {}
            require_bool(
                patch.get("no_upstream_change"),
                "O10.details.patch.no_upstream_change",
                errors,
                True,
            )
            require_text(
                patch.get("rationale"),
                "O10.details.patch.rationale",
                errors,
            )
    elif status == "blocked":
        require_text(raw.get("reason"), f"{oid}.reason", errors)
        require_text(raw.get("owner"), f"{oid}.owner", errors)
    elif status == "fail":
        require_text(raw.get("reason"), f"{oid}.reason", errors)
    elif status == "not_run":
        require_text(raw.get("reason"), f"{oid}.reason", errors)
    elif status == "simulated":
        require_text(raw.get("reason"), f"{oid}.reason", errors)
    if status != "not_applicable":
        checker = {
            "O01": check_o01,
            "O02": check_o02,
            "O03": check_o03,
            "O04": check_o04,
            "O05": check_o05,
            "O06": check_o06,
            "O07": check_o07,
            "O08": check_o08,
            "O09": check_o09,
        }.get(oid)
        if checker is not None:
            checker(root, details, errors)
        elif oid == "O10":
            check_o10(root, details, errors, report_stage)
        if status == "pass":
            # Cross-field consistency checks for pass claims.
            if oid == "O02":
                api = details.get("api_latency") if isinstance(details.get("api_latency"), dict) else {}
                if api.get("status") != "pass":
                    errors.append("O02.status=pass 但 O02.details.api_latency.status 不是 pass")
            elif oid == "O03":
                ui = details.get("ui_comparison") if isinstance(details.get("ui_comparison"), dict) else {}
                if ui.get("same_state") is not True:
                    errors.append("O03.status=pass 但 ui_comparison.same_state 不是 true")
                unverified = ui.get("unverified") if isinstance(ui.get("unverified"), list) else []
                if unverified:
                    errors.append("O03.status=pass 但 ui_comparison.unverified 非空（未验证项必须分开）")
                differences = ui.get("differences") if isinstance(ui.get("differences"), list) else []
                if any(isinstance(d, dict) and d.get("severity") == "blocker" for d in differences):
                    errors.append("O03.status=pass 但存在 blocker 级 UI 差异")
            elif oid == "O04":
                flows = details.get("flows") if isinstance(details.get("flows"), list) else []
                if not flows:
                    errors.append("O04.status=pass 但 flows 为空")
                for i, flow in enumerate(flows):
                    if not isinstance(flow, dict):
                        continue
                    if flow.get("result") != "pass":
                        errors.append(f"O04.status=pass 但 flows[{i}].result 不是 pass")
                    unverified = flow.get("unverified") if isinstance(flow.get("unverified"), list) else []
                    if unverified:
                        errors.append(f"O04.status=pass 但 flows[{i}].unverified 非空")
            elif oid == "O05":
                usability = details.get("usability") if isinstance(details.get("usability"), dict) else {}
                tasks = usability.get("user_tasks") if isinstance(usability.get("user_tasks"), list) else []
                if not tasks:
                    errors.append("O05.status=pass 但 user_tasks 为空")
                for i, task in enumerate(tasks):
                    if not isinstance(task, dict):
                        continue
                    if task.get("completed") is not True:
                        errors.append(f"O05.status=pass 但 user_tasks[{i}].completed 不是 true")
                    blockers = task.get("blockers") if isinstance(task.get("blockers"), list) else []
                    if blockers:
                        errors.append(f"O05.status=pass 但 user_tasks[{i}].blockers 非空")
            elif oid == "O07":
                tc = details.get("trust_curve") if isinstance(details.get("trust_curve"), dict) else {}
                models = tc.get("models") if isinstance(tc.get("models"), list) else []
                for i, model in enumerate(models):
                    if not isinstance(model, dict):
                        continue
                    if model.get("data_sufficient") is False:
                        warnings.append(
                            f"O07 model[{i}] 数据不足，已如实标注；不得据此宣称信任升级"
                        )
            elif oid == "O10":
                patch = details.get("patch") if isinstance(details.get("patch"), dict) else {}
                if patch.get("merge_status") == "not_submitted":
                    errors.append("O10.status=pass 但 PR 未提交（本地 patch 不是已提 PR，不是完成）")
                if patch.get("upstream_access") == "not_authorized":
                    errors.append("O10.status=pass 但 upstream_access=not_authorized（未授权公开不是完成）")
                if report_stage == "acceptance" and patch.get("merge_status") == "not_submitted":
                    errors.append("O10.status=pass 但 report_stage=acceptance 且 PR 未提交")
    out = OutputCheck(output_id=oid, status=status, errors=errors, warnings=warnings, evidence_count=evidence_count)
    return out, errors, warnings


def evaluate(root: Path, data: Dict[str, Any]) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []
    findings: List[Dict[str, Any]] = []
    check_unknown_keys(data, TOP_KEYS, "delivery-outputs.json", errors)
    if type(data.get("schema_version")) is not int or data.get("schema_version") != 1:
        errors.append("schema_version 必须为整数 1")
    version = require_text(data.get("version"), "version", errors)
    head = require_text(data.get("head"), "head", errors)
    if head is not None and not SHA_RE.fullmatch(head):
        errors.append("head 必须为 7–64 位十六进制 commit SHA")
    generated_at = parse_iso_datetime(data.get("generated_at"), "generated_at", errors)
    if generated_at is not None and generated_at > datetime.now(timezone.utc):
        warnings.append("generated_at 晚于当前时间，请确认时钟/时区")
    owner = require_text(data.get("owner"), "owner", errors)
    reviewer = require_text(data.get("reviewer"), "reviewer", errors)
    if owner is not None and reviewer is not None and owner.lower() == reviewer.lower():
        errors.append("reviewer 不能与 owner 相同（自审不能作为独立审核）")
    reviewed_at = parse_iso_datetime(data.get("reviewed_at"), "reviewed_at", errors)
    if generated_at is not None and reviewed_at is not None and reviewed_at < generated_at:
        errors.append("reviewed_at 不能早于 generated_at")
    review_status = data.get("review_status")
    if review_status not in REVIEW_STATUSES:
        errors.append(f"review_status 必须为 {sorted(REVIEW_STATUSES)}")
    require_text(data.get("scope"), "scope", errors)
    report_stage = data.get("report_stage")
    if report_stage not in REPORT_STAGES:
        errors.append(f"report_stage 必须为 {sorted(REPORT_STAGES)}")
        report_stage = "acceptance"
    if "notes" in data and not isinstance(data.get("notes"), str):
        errors.append("notes 必须是字符串")
    outputs_raw = data.get("outputs")
    if not isinstance(outputs_raw, list):
        errors.append("outputs 必须是数组")
        outputs_raw = []
    if len(outputs_raw) != 10:
        errors.append(f"outputs 必须按 O01–O10 顺序包含 10 项，实际 {len(outputs_raw)} 项")

    output_results: List[Dict[str, Any]] = []
    total_evidence = 0
    for index in range(10):
        if index >= len(outputs_raw):
            break
        out, out_errors, out_warnings = validate_output(root, outputs_raw[index], index, report_stage)
        warnings.extend(out_warnings)
        if out is None:
            errors.extend(out_errors)
            continue
        total_evidence += out.evidence_count
        output_results.append(
            {
                "id": out.output_id,
                "title": outputs_raw[index].get("title", "") if isinstance(outputs_raw[index], dict) else "",
                "status": out.status,
                "summary": outputs_raw[index].get("summary", "") if isinstance(outputs_raw[index], dict) else "",
                "evidence_count": out.evidence_count,
                "errors": out.errors,
            }
        )
        for err in out.errors:
            errors.append(f"{out.output_id}: {err}")
        if out.status not in {"pass", "not_applicable"}:
            findings.append(
                finding(
                    "DELIVERY-STATUS-001",
                    OUTPUTS_FILE,
                    0,
                    f"{out.output_id} 状态为 {out.status}，不是 pass/not_applicable；不得宣称验收通过",
                )
            )
        if out.status == "not_applicable":
            warnings.append(f"{out.output_id} 标记为 not_applicable（已要求说明理由）")

    for err in errors:
        findings.append(finding("DELIVERY-SCHEMA-001", OUTPUTS_FILE, 0, err))

    outputs_pass = sum(1 for o in output_results if o["status"] == "pass")
    outputs_fail = sum(1 for o in output_results if o["status"] == "fail")
    outputs_blocked = sum(1 for o in output_results if o["status"] == "blocked")
    outputs_not_run = sum(1 for o in output_results if o["status"] == "not_run")
    outputs_simulated = sum(1 for o in output_results if o["status"] == "simulated")
    outputs_not_applicable = sum(1 for o in output_results if o["status"] == "not_applicable")

    o10 = next((o for o in output_results if o["id"] == "O10"), None)
    o10_status = o10["status"] if o10 else ""
    pr_status = ""
    o10_no_upstream_change = False
    if isinstance(outputs_raw, list) and len(outputs_raw) >= 10 and isinstance(outputs_raw[9], dict):
        details = outputs_raw[9].get("details")
        if isinstance(details, dict) and isinstance(details.get("patch"), dict):
            pr_status = str(details["patch"].get("merge_status", ""))
            o10_no_upstream_change = details["patch"].get("no_upstream_change") is True

    has_gap = bool(errors) or any(
        o["status"] not in {"pass", "not_applicable"} for o in output_results
    )
    if len(output_results) != 10:
        has_gap = True
    if review_status != "approved":
        has_gap = True
        findings.append(
            finding(
                "DELIVERY-REVIEW-001",
                OUTPUTS_FILE,
                0,
                f"review_status={review_status!r}，不是 approved；不能由接入者自填 pass 绕过独立审核",
            )
        )
    if o10_status == "not_applicable":
        if not o10_no_upstream_change:
            has_gap = True
            findings.append(
                finding(
                    "DELIVERY-O10-001",
                    OUTPUTS_FILE,
                    0,
                    "O10 标记 not_applicable 但未声明 no_upstream_change=true 与可复核理由",
                )
            )
    elif o10_status != "pass":
        has_gap = True
    if report_stage == "acceptance" and o10_status != "pass" and not o10_no_upstream_change:
        has_gap = True
    if report_stage == "acceptance" and pr_status == "not_submitted":
        has_gap = True
    if has_gap and not findings:
        findings.append(
            finding(
                "DELIVERY-GAP-001",
                OUTPUTS_FILE,
                0,
                "存在未关闭的交付缺口；不得宣称验收通过",
            )
        )

    status = "fail" if has_gap else "pass"
    if status == "pass" and report_stage == "stage":
        actual_conclusion = "stage_only"
        warnings.append("report_stage=stage：阶段报告材料自洽，但不是验收通过")
    elif status == "pass":
        actual_conclusion = "pass"
    else:
        actual_conclusion = "fail"

    summary = {
        "outputs_total": 10,
        "outputs_present": len(output_results),
        "outputs_pass": outputs_pass,
        "outputs_fail": outputs_fail,
        "outputs_blocked": outputs_blocked,
        "outputs_not_run": outputs_not_run,
        "outputs_simulated": outputs_simulated,
        "outputs_not_applicable": outputs_not_applicable,
        "evidence_count": total_evidence,
        "report_stage": report_stage,
        "review_status": review_status,
        "o10_status": o10_status,
        "o10_no_upstream_change": o10_no_upstream_change,
        "pr_status": pr_status,
    }
    return {
        "profile": PROFILE,
        "version": VERSION,
        "status": status,
        "checked": len(output_results),
        "findings": findings,
        "errors": [],
        "warnings": warnings,
        "summary": summary,
        "outputs": output_results,
        "actual_conclusion": actual_conclusion,
        "expected_conclusion": "pass",
    }


def empty_summary() -> Dict[str, Any]:
    return {
        "outputs_total": 10,
        "outputs_present": 0,
        "outputs_pass": 0,
        "outputs_fail": 0,
        "outputs_blocked": 0,
        "outputs_not_run": 0,
        "outputs_simulated": 0,
        "outputs_not_applicable": 0,
        "evidence_count": 0,
        "report_stage": "",
        "review_status": "",
        "o10_status": "",
        "o10_no_upstream_change": False,
        "pr_status": "",
    }


def error_result(message: str) -> Dict[str, Any]:
    return {
        "profile": PROFILE,
        "version": VERSION,
        "status": "error",
        "checked": 0,
        "findings": [],
        "errors": [message],
        "warnings": [],
        "summary": empty_summary(),
        "outputs": [],
        "actual_conclusion": "error",
        "expected_conclusion": "pass",
    }


def not_applicable_result(message: str) -> Dict[str, Any]:
    return {
        "profile": PROFILE,
        "version": VERSION,
        "status": "not_applicable",
        "checked": 0,
        "findings": [],
        "errors": [message],
        "warnings": [],
        "summary": empty_summary(),
        "outputs": [],
        "actual_conclusion": "not_applicable",
        "expected_conclusion": "pass",
    }


def run(root: Path) -> Dict[str, Any]:
    path = root / OUTPUTS_FILE
    if not path.exists():
        raise NotApplicable(f"未发现 {OUTPUTS_FILE}；无法核对 O01–O10 交付清单")
    if not path.is_file():
        raise GateError(f"{OUTPUTS_FILE} 不是文件")
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise GateError(f"无法读取 {OUTPUTS_FILE}: {exc}")
    try:
        data = json.loads(raw)
    except Exception as exc:
        raise GateError(f"{OUTPUTS_FILE} JSON 解析失败: {exc}")
    if not isinstance(data, dict):
        raise GateError(f"{OUTPUTS_FILE} 顶层必须是对象")
    return evaluate(root, data)


def md_cell(value: Any) -> str:
    s = str(value if value is not None else "")
    return s.replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def build_markdown(result: Dict[str, Any]) -> str:
    status = result.get("status", "error")
    lines: List[str] = ["# O01–O10 交付输出清单报告（profile=delivery）", ""]
    if status in ("error", "not_applicable"):
        lines.append(f"- 结论：{'错误' if status == 'error' else '不适用'}")
        for err in result.get("errors", []):
            lines.append(f"- 原因：{err}")
        lines.append(
            "- 说明：本模块只核对 O01–O10 交付索引与证据路径，不替代真实业务验收、UI 人工审核或公开 PR 审核。"
        )
        return "\n".join(lines) + "\n"
    summary = result.get("summary", {})
    lines.extend(
        [
            f"- 结论：{'通过' if status == 'pass' else '不通过'}（actual_conclusion={result.get('actual_conclusion')}）",
            f"- 报告阶段：{summary.get('report_stage', '')}（review_status={summary.get('review_status', '')}）",
            f"- 输出项：{summary.get('outputs_present', 0)}/{summary.get('outputs_total', 10)}（pass {summary.get('outputs_pass', 0)}，not_applicable {summary.get('outputs_not_applicable', 0)}，fail {summary.get('outputs_fail', 0)}，blocked {summary.get('outputs_blocked', 0)}，not_run {summary.get('outputs_not_run', 0)}，simulated {summary.get('outputs_simulated', 0)}）",
            f"- 证据路径数：{summary.get('evidence_count', 0)}",
            f"- O10 / PR 状态：{summary.get('o10_status', '')} / {summary.get('pr_status', '')}",
            "",
            "## 逐项结果",
            "",
            "| ID | 标题 | 状态 | 证据数 | 摘要 | 错误 |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for o in result.get("outputs", []):
        lines.append(
            "| "
            + " | ".join(
                md_cell(v)
                for v in [
                    o.get("id", ""),
                    o.get("title", ""),
                    o.get("status", ""),
                    o.get("evidence_count", 0),
                    o.get("summary", ""),
                    "；".join(o.get("errors", [])) or "无",
                ]
            )
            + " |"
        )
    lines.extend(["", "## 说明", ""])
    lines.append("- O01–O10 是交付输出清单，不是 D16，不替代 D1–D15。")
    lines.append("- 未测、模拟、不适用（说明理由）、失败与通过分列；有 fail/blocked/not_run/simulated 时不得宣称验收通过。")
    lines.append("- 本模块只核对索引结构、状态分列、证据路径存在性与内部一致性；不证明内容真实、完整或已获人工签认。")
    lines.append("- 公开 PR 链接可在 PR 创建后回填；本地 patch 不等于已提 PR，已提交 PR 不等于已合并。")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="check.py",
        description="O01–O10 交付输出清单离线门禁（profile=delivery）。",
    )
    p.add_argument("--root", required=True, help="包含 delivery-outputs.json 的目录")
    p.add_argument("--json", action="store_true", help="stdout 仅输出 JSON 对象")
    p.add_argument("--markdown", default=None, help="写出 Markdown 报告到指定路径；- 表示输出到 stdout")
    return p


def exit_code_for_status(status: str) -> int:
    if status == "pass":
        return EXIT_PASS
    if status == "fail":
        return EXIT_FAIL
    if status == "not_applicable":
        return EXIT_NOT_APPLICABLE
    return EXIT_ERROR


def main(argv: Optional[Sequence[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.markdown == "-" and args.json:
        result = error_result("--markdown - 不能与 --json 同时使用")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return EXIT_ERROR
    try:
        root = Path(args.root).resolve(strict=False)
        if not root.is_dir():
            raise GateError("--root 不存在或不是目录")
        result = run(root)
    except NotApplicable as exc:
        result = not_applicable_result(str(exc))
    except GateError as exc:
        result = error_result(str(exc))
    except Exception as exc:
        result = error_result(f"未预期异常: {exc}")

    markdown = build_markdown(result)
    if args.markdown and args.markdown != "-":
        try:
            out = Path(args.markdown)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(markdown, encoding="utf-8", newline="\n")
        except OSError as exc:
            result = error_result(f"无法写入 Markdown 报告: {exc}")
            markdown = build_markdown(result)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(markdown)
    return exit_code_for_status(result["status"])


if __name__ == "__main__":
    sys.exit(main())
