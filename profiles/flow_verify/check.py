#!/usr/bin/env python3
"""流程验证测试门禁（flow_verify）。

用法:
    python check.py --root <项目根> [--json]

读取 <项目根>/flow-verification/plan.json 与 results.json
（或单一文件 flow-verification/flow-evidence.json），校验流程/步骤齐全、
required 步骤全部 pass、无 fail/blocked/skipped/not_run/模拟、证据真实有效、
声明 hash/结果与明细一致，并分列失败/未测/阻塞/跳过/模拟。

本工具只校验证据与步骤门禁，不执行目标项目代码；真实流程执行由
Ego / Playwright / computer use / API 脚本完成。
退出码: 0 全部通过; 1 门禁未通过; 2 用法/配置/IO 错误（无法评估）。
仅使用 Python 3.10+ 标准库。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

TOOL_NAME = "flow_verify"
TOOL_VERSION = "1.0.0"
PLAN_REL = ("flow-verification", "plan.json")
RESULTS_REL = ("flow-verification", "results.json")
COMBINED_REL = ("flow-verification", "flow-evidence.json")

VALID_STATUSES = ("pass", "fail", "blocked", "skipped", "not_run", "simulated")
PASS_LIKE_STATUSES = {"pass", "fail", "blocked", "skipped", "not_run"}
_HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")

PLACEHOLDER_EXACT = {
    "todo", "tbd", "placeholder", "占位", "占位符", "模板", "模板占位",
    "待补", "待补充", "待定", "待填", "待填写", "n/a", "na", "none",
    "null", "unknown", "-", "—", "...", "…",
}
PLACEHOLDER_SUBSTR = (
    "占位证据", "占位符", "模板占位", "模板证据", "待补充证据", "待填写",
    "evidence_placeholder", "template_evidence", "todo_evidence", "<placeholder>",
)
FILENAME_PLACEHOLDER_TOKENS = ("placeholder", "template", "占位", "模板", ".gitkeep")
STRONG_PLACEHOLDER_MARKERS = (
    "占位证据", "占位符", "模板证据", "待补充证据", "evidence_placeholder",
    "template_evidence", "todo_evidence", "<placeholder>",
)
BINARY_PLACEHOLDER_MARKERS = (b"EVIDENCE_PLACEHOLDER", b"TEMPLATE_EVIDENCE", b"TODO_EVIDENCE")


class FatalError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _looks_placeholder(text: str) -> bool:
    t = text.strip().lower()
    if not t:
        return True
    if t in PLACEHOLDER_EXACT:
        return True
    core = t.strip(" .!！。:：;；-—_")
    if core in PLACEHOLDER_EXACT:
        return True
    if core.startswith("todo:") or core.startswith("todo：") or core.startswith("tbd:"):
        return True
    if any(token in t for token in PLACEHOLDER_SUBSTR):
        return True
    if t.startswith("<") and t.endswith(">") and len(t) <= 40:
        return True
    return False


def _resolve_under_root(root: Path, rel: Any, field: str) -> tuple[Path | None, str | None, str]:
    """返回 (解析路径, 错误消息, 错误码)。"""
    if not isinstance(rel, str) or not rel.strip():
        return None, f"{field} 必须是非空路径字符串", "invalid_evidence_path"
    rel = rel.strip()
    if os.path.isabs(rel) or _DRIVE_RE.match(rel) or rel.startswith("\\\\"):
        return None, f"{field} 必须是相对 --root 的路径，禁止绝对路径：{rel}", "path_outside_root"
    try:
        candidate = (root / rel).resolve()
        root_res = root.resolve()
        common = os.path.commonpath([str(root_res), str(candidate)])
    except (OSError, ValueError):
        return None, f"{field} 路径非法：{rel}", "invalid_evidence_path"
    if os.path.normcase(common) != os.path.normcase(str(root_res)):
        return None, f"{field} 路径越出 --root 范围：{rel}", "path_outside_root"
    return candidate, None, ""


def _check_placeholder_evidence(path: Path, data: bytes) -> tuple[bool, str]:
    name = path.name.lower()
    for token in FILENAME_PLACEHOLDER_TOKENS:
        if token in name:
            return True, f"文件名包含模板/占位标记（{token}）"
    if not data.strip():
        return True, "证据内容为空或仅空白"
    text: str | None
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = None
    if text is None:
        head = data[:65536]
        for marker in BINARY_PLACEHOLDER_MARKERS:
            if marker in head:
                return True, f"二进制证据包含占位标记 {marker.decode('ascii')}"
        return False, ""
    t = text.strip()
    if not t:
        return True, "证据内容为空白"
    if len(t) <= 200 and _looks_placeholder(t):
        return True, "证据内容是模板/占位文本"
    lowered = t.lower()
    for marker in STRONG_PLACEHOLDER_MARKERS:
        if marker in lowered:
            return True, f"证据内容包含占位标记 {marker}"
    if "placeholder" in lowered:
        return True, "证据内容包含占位标记 placeholder"
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    if lines and all(_looks_placeholder(ln) for ln in lines):
        return True, "证据所有行均为模板/占位文本"
    return False, ""


def _err(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _parse_plan_flow(raw: Any, index: int) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    if not isinstance(raw, dict):
        return {
            "id": f"<flow #{index + 1}>", "raw_id": None, "title": None, "required": None,
            "preconditions": [], "steps": [],
            "errors": [_err("invalid_flow", f"plan 第 {index + 1} 个流程不是对象")],
        }
    raw_id = raw.get("id")
    if not isinstance(raw_id, str) or not raw_id.strip():
        flow_id = f"<flow #{index + 1}>"
        raw_id_clean = None
        errors.append(_err("missing_flow_id", f"plan 第 {index + 1} 个流程缺少非空 id"))
    else:
        flow_id = raw_id.strip()
        raw_id_clean = flow_id

    raw_title = raw.get("title")
    if not isinstance(raw_title, str) or not raw_title.strip() or _looks_placeholder(raw_title):
        title = None
        errors.append(_err("missing_title", f"流程 {flow_id} 缺少有效 title"))
    else:
        title = raw_title.strip()

    if "required" not in raw:
        required = None
        errors.append(_err("missing_required", f"流程 {flow_id} 缺少 required 布尔字段"))
    elif not isinstance(raw.get("required"), bool):
        required = None
        errors.append(_err("invalid_required", f"流程 {flow_id} 的 required 必须为布尔值"))
    else:
        required = raw["required"]

    preconditions: list[str] = []
    if "preconditions" not in raw:
        errors.append(_err("missing_preconditions", f"流程 {flow_id} 缺少 preconditions 前提列表"))
    elif not isinstance(raw.get("preconditions"), list):
        errors.append(_err("invalid_preconditions", f"流程 {flow_id} 的 preconditions 必须为数组"))
    else:
        for k, pre in enumerate(raw["preconditions"]):
            if not isinstance(pre, str) or not pre.strip() or _looks_placeholder(pre):
                errors.append(_err("invalid_precondition", f"流程 {flow_id} 第 {k + 1} 个前提为空或为占位文本"))
            else:
                preconditions.append(pre.strip())

    steps: list[dict[str, Any]] = []
    raw_steps = raw.get("steps")
    if "steps" not in raw or raw_steps is None:
        errors.append(_err("missing_steps", f"流程 {flow_id} 缺少 steps 步骤列表"))
        raw_steps = []
    elif not isinstance(raw_steps, list):
        errors.append(_err("invalid_steps", f"流程 {flow_id} 的 steps 必须为数组"))
        raw_steps = []
    elif not raw_steps:
        errors.append(_err("empty_steps", f"流程 {flow_id} 的 steps 为空"))

    seen_step_ids: set[str] = set()
    for j, raw_step in enumerate(raw_steps):
        if not isinstance(raw_step, dict):
            steps.append({
                "id": f"<step #{j + 1}>", "raw_id": None, "action": None, "expected": None,
                "required": True, "errors": [_err("invalid_step", f"流程 {flow_id} 第 {j + 1} 个步骤不是对象")],
            })
            continue
        step_errors: list[dict[str, str]] = []
        sid_raw = raw_step.get("id")
        if not isinstance(sid_raw, str) or not sid_raw.strip():
            sid = f"<step #{j + 1}>"
            sid_clean = None
            step_errors.append(_err("missing_step_id", f"流程 {flow_id} 第 {j + 1} 个步骤缺少非空 id"))
        else:
            sid = sid_raw.strip()
            sid_clean = sid
            if sid in seen_step_ids:
                step_errors.append(_err("duplicate_step_id", f"流程 {flow_id} 步骤 id 重复：{sid}"))
            seen_step_ids.add(sid)

        action = raw_step.get("action")
        if not isinstance(action, str) or not action.strip() or _looks_placeholder(action):
            action_val = None
            step_errors.append(_err("missing_action", f"步骤 {flow_id}/{sid} 缺少有效 action"))
        else:
            action_val = action.strip()

        expected = raw_step.get("expected")
        if not isinstance(expected, str) or not expected.strip() or _looks_placeholder(expected):
            expected_val = None
            step_errors.append(_err("missing_expected", f"步骤 {flow_id}/{sid} 缺少有效 expected"))
        else:
            expected_val = expected.strip()

        step_required = True
        if "required" in raw_step:
            if not isinstance(raw_step.get("required"), bool):
                step_errors.append(_err("invalid_step_required", f"步骤 {flow_id}/{sid} 的 required 必须为布尔值"))
            else:
                step_required = raw_step["required"]
        steps.append({
            "id": sid, "raw_id": sid_clean, "action": action_val, "expected": expected_val,
            "required": step_required, "errors": step_errors,
        })

    return {
        "id": flow_id, "raw_id": raw_id_clean, "title": title, "required": required,
        "preconditions": preconditions, "steps": steps, "errors": errors,
    }


def _evaluate_evidence(
    rs: dict[str, Any],
    root: Path,
    flow_id: str,
    step_id: str,
    declared_status: str | None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    errors: list[dict[str, str]] = []
    records: list[dict[str, Any]] = []
    if "evidence" not in rs:
        errors.append(_err("missing_evidence_field", f"步骤 {flow_id}/{step_id} 缺少 evidence 字段"))
        return records, errors
    raw = rs.get("evidence")
    entries: list[dict[str, Any]] = []
    if raw is None or raw == "" or raw == []:
        entries = []
    elif isinstance(raw, str):
        entries = [{"path": raw}]
    elif isinstance(raw, dict):
        entries = [raw]
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                entries.append({"path": item})
            elif isinstance(item, dict):
                entries.append(item)
            else:
                errors.append(_err("invalid_evidence", "evidence 数组元素必须为路径字符串或对象"))
    else:
        errors.append(_err("invalid_evidence", "evidence 必须为路径字符串、对象或数组"))

    if not entries:
        if declared_status == "pass":
            errors.append(_err("missing_evidence", f"步骤 {flow_id}/{step_id} 状态为 pass 但未提供证据路径"))
        return records, errors

    step_level_hash = None
    if "evidence_sha256" in rs:
        step_level_hash = rs.get("evidence_sha256")
    elif "sha256" in rs:
        step_level_hash = rs.get("sha256")

    for k, entry in enumerate(entries):
        prefix = f"步骤 {flow_id}/{step_id} 证据[{k}]"
        rec: dict[str, Any] = {
            "path": entry.get("path") if isinstance(entry.get("path"), str) else None,
            "exists": False,
            "size_bytes": None,
            "sha256": None,
            "declared_sha256": None,
            "hash_ok": None,
            "placeholder": False,
            "valid": False,
            "errors": [],
        }
        ev_errors: list[dict[str, str]] = []
        raw_path = entry.get("path")
        if not isinstance(raw_path, str) or not raw_path.strip():
            ev_errors.append(_err("invalid_evidence_path", f"{prefix} 缺少非空 path"))
        else:
            path, perr, pcode = _resolve_under_root(root, raw_path, f"{prefix}.path")
            if perr:
                ev_errors.append(_err(pcode or "invalid_evidence_path", perr))
            elif path is not None:
                if not path.exists():
                    ev_errors.append(_err("missing_evidence", f"{prefix} 证据文件不存在：{raw_path}"))
                elif not path.is_file():
                    ev_errors.append(_err("invalid_evidence", f"{prefix} 证据路径不是文件：{raw_path}"))
                else:
                    try:
                        data = path.read_bytes()
                    except OSError as exc:
                        ev_errors.append(_err("unreadable_evidence", f"{prefix} 无法读取证据：{exc}"))
                        data = None
                    if data is not None:
                        rec["exists"] = True
                        rec["size_bytes"] = len(data)
                        if len(data) == 0:
                            ev_errors.append(_err("empty_evidence", f"{prefix} 证据文件为空（0 字节）：{raw_path}"))
                        else:
                            is_ph, ph_reason = _check_placeholder_evidence(path, data)
                            if is_ph:
                                rec["placeholder"] = True
                                ev_errors.append(_err("placeholder_evidence", f"{prefix} 证据是模板/占位：{ph_reason}"))
                            digest = hashlib.sha256(data).hexdigest()
                            rec["sha256"] = digest
                            declared_hash = None
                            if "sha256" in entry and entry.get("sha256") is not None:
                                declared_hash = entry.get("sha256")
                            elif len(entries) == 1 and step_level_hash is not None:
                                declared_hash = step_level_hash
                            if declared_hash is not None:
                                rec["declared_sha256"] = declared_hash
                                if not isinstance(declared_hash, str) or not _HEX64_RE.match(declared_hash.strip()):
                                    ev_errors.append(_err(
                                        "invalid_evidence_hash",
                                        f"{prefix} 声明的 sha256 不是 64 位十六进制字符串",
                                    ))
                                    rec["hash_ok"] = False
                                elif declared_hash.strip().lower() != digest:
                                    ev_errors.append(_err(
                                        "evidence_hash_mismatch",
                                        f"{prefix} 声明 sha256 与实际文件不一致",
                                    ))
                                    rec["hash_ok"] = False
                                else:
                                    rec["hash_ok"] = True
                            if "size_bytes" in entry and entry.get("size_bytes") is not None:
                                declared_size = entry.get("size_bytes")
                                if not isinstance(declared_size, int) or isinstance(declared_size, bool) or declared_size < 0:
                                    ev_errors.append(_err("invalid_evidence_size", f"{prefix} 声明的 size_bytes 非法"))
                                elif declared_size != len(data):
                                    ev_errors.append(_err(
                                        "evidence_size_mismatch",
                                        f"{prefix} 声明 size_bytes={declared_size} 与实际 {len(data)} 不一致",
                                    ))
        rec["errors"] = ev_errors
        rec["valid"] = not ev_errors
        errors.extend(ev_errors)
        records.append(rec)
    return records, errors


def _evaluate_step(
    plan_flow: dict[str, Any],
    ps: dict[str, Any],
    rs: dict[str, Any] | None,
    root: Path,
    breakdown: dict[str, list[dict[str, Any]]],
    gate_failures: list[dict[str, Any]],
) -> dict[str, Any]:
    flow_id = plan_flow["id"]
    step_id = ps["id"]
    errors: list[dict[str, str]] = list(ps.get("errors", []))
    evidence_records: list[dict[str, Any]] = []
    actual: str | None = None
    declared_status: str | None = None
    simulated = False
    effective_status = "not_run"

    if rs is None:
        errors.append(_err("missing_step", f"results 缺少步骤 {flow_id}/{step_id}"))
        breakdown["missing_steps"].append({"flow_id": flow_id, "step_id": step_id, "code": "missing_step"})
        effective_status = "not_run"
    else:
        raw_actual = rs.get("actual")
        if not isinstance(raw_actual, str) or not raw_actual.strip():
            errors.append(_err("missing_actual", f"步骤 {flow_id}/{step_id} 缺少非空 actual"))
        elif _looks_placeholder(raw_actual):
            errors.append(_err("placeholder_actual", f"步骤 {flow_id}/{step_id} 的 actual 为模板/占位文本"))
        else:
            actual = raw_actual.strip()

        for key in ("action", "expected"):
            if key in rs and ps.get(key) is not None:
                rv = rs.get(key)
                if not isinstance(rv, str) or rv.strip() != ps[key]:
                    msg = f"步骤 {flow_id}/{step_id} 的 {key} 与 plan 声明不一致"
                    errors.append(_err("step_contradiction", msg))
                    breakdown["contradictions"].append({
                        "flow_id": flow_id, "step_id": step_id, "code": "step_contradiction", "message": msg,
                    })

        raw_status = rs.get("status")
        status_norm: str | None = None
        if isinstance(raw_status, str):
            status_norm = raw_status.strip().lower().replace("-", "_").replace(" ", "_")
            if status_norm == "notrun":
                status_norm = "not_run"
        declared_status = status_norm if status_norm in VALID_STATUSES else (
            raw_status if isinstance(raw_status, str) else None
        )
        if status_norm not in VALID_STATUSES:
            errors.append(_err(
                "invalid_status",
                f"步骤 {flow_id}/{step_id} 的 status 非法：{raw_status!r}（允许：pass/fail/blocked/skipped/not_run/simulated）",
            ))

        sim_flag = False
        for flag_key in ("simulated", "mock"):
            if flag_key in rs and rs.get(flag_key) is not None:
                if not isinstance(rs.get(flag_key), bool):
                    errors.append(_err("invalid_simulated_flag", f"步骤 {flow_id}/{step_id} 的 {flag_key} 必须为布尔值"))
                elif rs.get(flag_key):
                    sim_flag = True
        simulated = sim_flag or status_norm == "simulated"

        ev_records, ev_errors = _evaluate_evidence(rs, root, flow_id, step_id, status_norm)
        evidence_records = ev_records
        errors.extend(ev_errors)

        if simulated:
            effective_status = "simulated"
        elif status_norm == "pass":
            effective_status = "fail" if errors else "pass"
        elif status_norm in ("fail", "blocked", "skipped", "not_run"):
            effective_status = status_norm
        else:
            effective_status = "fail"

    bucket = {"pass": "passed", "fail": "failed"}.get(effective_status, effective_status)
    if bucket not in breakdown:
        bucket = "failed"
    breakdown[bucket].append({
        "flow_id": flow_id,
        "step_id": step_id,
        "required": ps["required"],
        "declared_status": declared_status,
        "effective_status": effective_status,
        "errors": [e["code"] for e in errors],
    })

    for e in errors:
        code = e["code"]
        gate_failures.append({
            "code": code, "flow_id": flow_id, "step_id": step_id, "message": e["message"],
        })
        ref = {"flow_id": flow_id, "step_id": step_id, "code": code, "message": e["message"]}
        if code in ("missing_evidence", "empty_evidence", "missing_evidence_field"):
            breakdown["missing_evidence"].append(ref)
        elif code == "placeholder_evidence":
            breakdown["placeholder_evidence"].append(ref)
            breakdown["invalid_evidence"].append(ref)
        elif code in ("evidence_hash_mismatch", "invalid_evidence_hash"):
            breakdown["hash_mismatch"].append(ref)
        elif code in (
            "invalid_evidence", "invalid_evidence_path", "path_outside_root",
            "unreadable_evidence", "invalid_evidence_size", "evidence_size_mismatch",
        ):
            breakdown["invalid_evidence"].append(ref)
        elif code in ("step_contradiction",):
            pass  # 已在上面写入 contradictions

    if effective_status != "pass":
        if simulated:
            gate_failures.append({
                "code": "simulated_step", "flow_id": flow_id, "step_id": step_id,
                "message": f"步骤 {flow_id}/{step_id} 为模拟/非真实执行，不得整体放行",
            })
        elif effective_status in ("fail", "blocked", "skipped", "not_run"):
            gate_failures.append({
                "code": f"step_{effective_status}", "flow_id": flow_id, "step_id": step_id,
                "message": f"步骤 {flow_id}/{step_id} 状态为 {effective_status}，不得放行",
            })

    status_label = {
        "pass": "PASS", "fail": "FAIL", "blocked": "BLOCKED",
        "skipped": "SKIPPED", "not_run": "NOT_RUN", "simulated": "SIMULATED",
    }.get(effective_status, effective_status.upper())
    if effective_status == "pass":
        ev_ok = sum(1 for r in evidence_records if r.get("valid"))
        actual_short = (actual or "")[:60]
        summary = f"[PASS] {flow_id}/{step_id}：实际：{actual_short}；证据 {ev_ok} 个有效。"
    else:
        reason = errors[0]["message"] if errors else f"状态为 {effective_status}"
        summary = f"[{status_label}] {flow_id}/{step_id}：{reason}；不通过。"

    return {
        "id": step_id,
        "action": ps.get("action"),
        "expected": ps.get("expected"),
        "required": ps["required"],
        "actual": actual,
        "status": declared_status,
        "effective_status": effective_status,
        "simulated": simulated,
        "evidence": evidence_records,
        "errors": errors,
        "summary_zh": summary,
    }


def _new_breakdown() -> dict[str, list[dict[str, Any]]]:
    return {
        "passed": [], "failed": [], "blocked": [], "skipped": [], "not_run": [], "simulated": [],
        "missing_evidence": [], "invalid_evidence": [], "placeholder_evidence": [], "hash_mismatch": [],
        "contradictions": [], "missing_steps": [], "unexpected_steps": [],
        "missing_flows": [], "unexpected_flows": [],
    }


def evaluate(plan_obj: dict[str, Any], results_obj: dict[str, Any], root: Path) -> dict[str, Any]:
    plan_flows_raw = plan_obj.get("flows")
    results_flows_raw = results_obj.get("flows")
    if not isinstance(plan_flows_raw, list):
        raise FatalError("plan_invalid_schema", "plan 必须包含数组字段 flows")
    if not isinstance(results_flows_raw, list):
        raise FatalError("results_invalid_schema", "results 必须包含数组字段 flows")

    breakdown = _new_breakdown()
    gate_failures: list[dict[str, Any]] = []
    global_errors: list[dict[str, str]] = []

    plan_flows: list[dict[str, Any]] = []
    seen_flow_ids: set[str] = set()
    for idx, raw_flow in enumerate(plan_flows_raw):
        pf = _parse_plan_flow(raw_flow, idx)
        if pf["raw_id"] is not None:
            if pf["raw_id"] in seen_flow_ids:
                pf["errors"].append(_err("duplicate_flow_id", f"plan 流程 id 重复：{pf['raw_id']}"))
            seen_flow_ids.add(pf["raw_id"])
        plan_flows.append(pf)

    if not plan_flows:
        global_errors.append(_err("no_flows", "plan.flows 为空，没有任何流程，不得放行"))

    result_flow_map: dict[str, dict[str, Any]] = {}
    seen_result_flow_ids: set[str] = set()
    for idx, rf in enumerate(results_flows_raw):
        if not isinstance(rf, dict):
            global_errors.append(_err("invalid_result_flow", f"results 第 {idx + 1} 个流程不是对象"))
            continue
        rid_raw = rf.get("id")
        if not isinstance(rid_raw, str) or not rid_raw.strip():
            global_errors.append(_err("missing_result_flow_id", f"results 第 {idx + 1} 个流程缺少非空 id"))
            continue
        rid = rid_raw.strip()
        if rid in seen_result_flow_ids:
            global_errors.append(_err("duplicate_result_flow_id", f"results 流程 id 重复：{rid}"))
            continue
        seen_result_flow_ids.add(rid)
        result_flow_map[rid] = rf

    plan_flow_ids = {pf["raw_id"] for pf in plan_flows if pf["raw_id"] is not None}
    for rid in sorted(set(result_flow_map) - plan_flow_ids):
        msg = f"results 包含计划外流程：{rid}"
        global_errors.append(_err("unexpected_flow", msg))
        breakdown["unexpected_flows"].append({"flow_id": rid, "code": "unexpected_flow", "message": msg})
        gate_failures.append({"code": "unexpected_flow", "flow_id": rid, "step_id": None, "message": msg})

    flows_out: list[dict[str, Any]] = []
    for pf in plan_flows:
        flow_id = pf["id"]
        flow_errors: list[dict[str, str]] = list(pf["errors"])
        rf = result_flow_map.get(pf["raw_id"]) if pf["raw_id"] is not None else None
        declared_status_raw: Any = None
        result_steps_map: dict[str, dict[str, Any]] = {}
        if rf is None:
            msg = f"results 缺少流程：{flow_id}"
            flow_errors.append(_err("missing_flow", msg))
            breakdown["missing_flows"].append({"flow_id": flow_id, "code": "missing_flow", "message": msg})
        else:
            if "title" in rf and rf.get("title") is not None:
                rtitle = rf.get("title")
                if not isinstance(rtitle, str) or not rtitle.strip():
                    flow_errors.append(_err("invalid_result_flow_title", f"results 流程 {flow_id} 的 title 非法"))
                elif pf["title"] is not None and rtitle.strip() != pf["title"]:
                    msg = f"results 流程 {flow_id} 的 title 与 plan 不一致"
                    flow_errors.append(_err("flow_title_mismatch", msg))
                    breakdown["contradictions"].append({
                        "flow_id": flow_id, "step_id": None, "code": "flow_title_mismatch", "message": msg,
                    })
            if "declared_status" in rf:
                declared_status_raw = rf.get("declared_status")
            elif "status" in rf:
                declared_status_raw = rf.get("status")
            raw_steps = rf.get("steps")
            if not isinstance(raw_steps, list):
                flow_errors.append(_err("missing_result_steps", f"results 流程 {flow_id} 缺少数组字段 steps"))
                raw_steps = []
            for j, rs in enumerate(raw_steps):
                if not isinstance(rs, dict):
                    flow_errors.append(_err("invalid_result_step", f"results 流程 {flow_id} 第 {j + 1} 个步骤不是对象"))
                    continue
                sid = rs.get("id")
                if not isinstance(sid, str) or not sid.strip():
                    flow_errors.append(_err(
                        "missing_result_step_id", f"results 流程 {flow_id} 第 {j + 1} 个步骤缺少非空 id",
                    ))
                    continue
                sid = sid.strip()
                if sid in result_steps_map:
                    flow_errors.append(_err("duplicate_step_id", f"results 流程 {flow_id} 步骤 id 重复：{sid}"))
                    continue
                result_steps_map[sid] = rs

        plan_step_ids: set[str] = set()
        steps_out: list[dict[str, Any]] = []
        for ps in pf["steps"]:
            plan_step_ids.add(ps["id"])
            rs = result_steps_map.get(ps["id"])
            steps_out.append(_evaluate_step(pf, ps, rs, root, breakdown, gate_failures))

        for sid in result_steps_map:
            if sid not in plan_step_ids:
                msg = f"results 流程 {flow_id} 包含计划外步骤：{sid}"
                flow_errors.append(_err("unexpected_step", msg))
                breakdown["unexpected_steps"].append({
                    "flow_id": flow_id, "step_id": sid, "code": "unexpected_step", "message": msg,
                })

        flow_pass = not flow_errors and bool(pf["steps"]) and all(
            s["effective_status"] == "pass" and not s["errors"] for s in steps_out
        )

        declared_status_out = None
        if declared_status_raw is not None:
            if not isinstance(declared_status_raw, str) or not declared_status_raw.strip():
                flow_errors.append(_err("invalid_declared_status", f"results 流程 {flow_id} 的 declared_status 非法"))
                flow_pass = False
            else:
                declared_status_out = declared_status_raw.strip()
                computed_flow_status = "pass" if flow_pass else "fail"
                if declared_status_out.lower() != computed_flow_status:
                    msg = (
                        f"results 流程 {flow_id} 声明状态 {declared_status_out} "
                        f"与实际校验结果 {computed_flow_status} 矛盾"
                    )
                    flow_errors.append(_err("flow_declared_status_mismatch", msg))
                    breakdown["contradictions"].append({
                        "flow_id": flow_id, "step_id": None, "code": "flow_declared_status_mismatch", "message": msg,
                    })
                    flow_pass = False

        for e in flow_errors:
            gate_failures.append({"code": e["code"], "flow_id": flow_id, "step_id": None, "message": e["message"]})
        if not flow_pass:
            if pf["required"] is False:
                gate_failures.append({
                    "code": "non_required_flow_not_passed", "flow_id": flow_id, "step_id": None,
                    "message": f"非 required 流程 {flow_id} 未通过，仍不得整体放行",
                })
            elif pf["required"] is True:
                gate_failures.append({
                    "code": "required_flow_failed", "flow_id": flow_id, "step_id": None,
                    "message": f"required 流程 {flow_id} 未通过",
                })
            else:
                gate_failures.append({
                    "code": "flow_not_passed", "flow_id": flow_id, "step_id": None,
                    "message": f"流程 {flow_id} 未通过",
                })

        if flow_pass:
            flow_summary = (
                f"[PASS] 流程 {flow_id}（{pf['title']}）："
                f"{sum(1 for s in steps_out if s['effective_status'] == 'pass')}/{len(steps_out)} 步骤通过。"
            )
        else:
            reasons = "；".join(e["message"] for e in flow_errors[:3])
            if not reasons:
                nonpass = [f"{s['id']}={s['effective_status']}" for s in steps_out if s["effective_status"] != "pass"]
                reasons = "步骤未通过：" + ", ".join(nonpass[:6])
            flow_summary = f"[FAIL] 流程 {flow_id}（{pf['title']}）：{reasons}；不通过。"

        flows_out.append({
            "id": flow_id,
            "title": pf["title"],
            "required": pf["required"],
            "preconditions": pf["preconditions"],
            "status": "pass" if flow_pass else "fail",
            "declared_status": declared_status_out,
            "steps": steps_out,
            "errors": flow_errors,
            "summary_zh": flow_summary,
        })

    # 顶层声明结果与实际一致性
    substantive_passed = (
        bool(plan_flows)
        and not global_errors
        and not gate_failures
        and all(f["status"] == "pass" for f in flows_out)
    )
    declared_result = results_obj.get("declared_result")
    declaration_mismatch = False
    if declared_result is not None:
        if declared_result not in ("pass", "fail"):
            msg = "results.declared_result 只能为 \"pass\" 或 \"fail\""
            global_errors.append(_err("invalid_declared_result", msg))
            declaration_mismatch = True
        else:
            computed_overall = "pass" if substantive_passed else "fail"
            if declared_result != computed_overall:
                msg = f"results 顶层声明结果 {declared_result} 与实际校验结果 {computed_overall} 矛盾"
                gate_failures.append({
                    "code": "declared_result_mismatch", "flow_id": None, "step_id": None, "message": msg,
                })
                breakdown["contradictions"].append({
                    "flow_id": None, "step_id": None, "code": "declared_result_mismatch", "message": msg,
                })
                declaration_mismatch = True

    passed = substantive_passed and not declaration_mismatch

    all_steps = [s for f in flows_out for s in f["steps"]]
    summary = {
        "flows_total": len(flows_out),
        "flows_required": sum(1 for f in flows_out if f["required"] is True),
        "flows_passed": sum(1 for f in flows_out if f["status"] == "pass"),
        "flows_failed": sum(1 for f in flows_out if f["status"] != "pass"),
        "steps_total": len(all_steps),
        "steps_required": sum(1 for s in all_steps if s["required"]),
        "steps_passed": sum(1 for s in all_steps if s["effective_status"] == "pass"),
        "steps_failed": sum(1 for s in all_steps if s["effective_status"] == "fail"),
        "steps_blocked": sum(1 for s in all_steps if s["effective_status"] == "blocked"),
        "steps_skipped": sum(1 for s in all_steps if s["effective_status"] == "skipped"),
        "steps_not_run": sum(1 for s in all_steps if s["effective_status"] == "not_run"),
        "steps_simulated": sum(1 for s in all_steps if s["effective_status"] == "simulated"),
    }
    if passed:
        summary_zh = (
            f"通过：流程 {summary['flows_passed']}/{summary['flows_total']} 全部 pass，"
            f"步骤 {summary['steps_passed']}/{summary['steps_total']} 全部 pass，"
            "证据有效，无失败/阻塞/跳过/未测/模拟。"
        )
    else:
        summary_zh = (
            f"未通过：流程 {summary['flows_passed']}/{summary['flows_total']} 通过；"
            f"步骤 {summary['steps_passed']}/{summary['steps_total']} 通过；"
            f"失败 {summary['steps_failed']}、阻塞 {summary['steps_blocked']}、"
            f"跳过 {summary['steps_skipped']}、未测 {summary['steps_not_run']}、"
            f"模拟 {summary['steps_simulated']}；"
            f"缺失步骤 {len(breakdown['missing_steps'])}、缺失证据 {len(breakdown['missing_evidence'])}、"
            f"占位证据 {len(breakdown['placeholder_evidence'])}、hash 不一致 {len(breakdown['hash_mismatch'])}、"
            f"矛盾 {len(breakdown['contradictions'])}、全局问题 {len(global_errors)}。"
        )

    return {
        "passed": passed,
        "summary": summary,
        "summary_zh": summary_zh,
        "breakdown": breakdown,
        "flows": flows_out,
        "gate_failures": gate_failures,
        "global_errors": global_errors,
    }


def _split_combined(combined: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    raw_flows = combined.get("flows")
    if not isinstance(raw_flows, list):
        raise FatalError("combined_invalid_schema", "flow-evidence.json 必须包含数组字段 flows")
    plan_flows: list[Any] = []
    result_flows: list[Any] = []
    for flow in raw_flows:
        if not isinstance(flow, dict):
            plan_flows.append(flow)
            result_flows.append(flow)
            continue
        pf: dict[str, Any] = {k: flow[k] for k in ("id", "title", "required", "preconditions") if k in flow}
        rf: dict[str, Any] = {}
        if "id" in flow:
            rf["id"] = flow["id"]
        if "title" in flow:
            rf["title"] = flow["title"]
        if "declared_status" in flow:
            rf["declared_status"] = flow["declared_status"]
        elif "status" in flow:
            rf["declared_status"] = flow["status"]
        pf_steps: list[Any] = []
        rf_steps: list[Any] = []
        raw_steps = flow.get("steps")
        if isinstance(raw_steps, list):
            for step in raw_steps:
                if not isinstance(step, dict):
                    pf_steps.append(step)
                    rf_steps.append(step)
                    continue
                ps = {k: step[k] for k in ("id", "action", "expected", "required") if k in step}
                rs = {
                    k: step[k]
                    for k in ("id", "actual", "status", "evidence", "simulated", "mock",
                              "evidence_sha256", "sha256", "size_bytes", "action", "expected")
                    if k in step
                }
                pf_steps.append(ps)
                rf_steps.append(rs)
        else:
            pf["steps"] = raw_steps
            rf["steps"] = raw_steps
        if isinstance(raw_steps, list):
            pf["steps"] = pf_steps
            rf["steps"] = rf_steps
        plan_flows.append(pf)
        result_flows.append(rf)
    plan_obj: dict[str, Any] = {"flows": plan_flows}
    results_obj: dict[str, Any] = {"flows": result_flows}
    if "declared_result" in combined:
        results_obj["declared_result"] = combined.get("declared_result")
    return plan_obj, results_obj


def _load_json(path: Path, code: str, label: str) -> Any:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise FatalError("file_unreadable", f"无法读取 {label}：{exc}") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise FatalError(code, f"{label} JSON 解析失败：第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}") from exc


def _contract_findings(payload: dict[str, Any]) -> list[dict[str, Any]]:
    plan_path = "/".join(PLAN_REL)
    results_path = "/".join(RESULTS_REL)
    findings: list[dict[str, Any]] = []
    for gf in payload.get("gate_failures") or []:
        if not isinstance(gf, dict):
            continue
        scope = "/".join(x for x in (gf.get("flow_id"), gf.get("step_id")) if x)
        msg = str(gf.get("message") or "流程验证未通过")
        if scope:
            msg = f"{scope}: {msg}"
        findings.append({
            "rule": str(gf.get("code") or "flow_gate_failure"),
            "path": results_path,
            "line": 0,
            "message": msg,
        })
    for ge in payload.get("global_errors") or []:
        if isinstance(ge, dict):
            findings.append({
                "rule": str(ge.get("code") or "global_error"),
                "path": plan_path,
                "line": 0,
                "message": str(ge.get("message") or "全局错误"),
            })
    if not findings:
        findings.append({
            "rule": "flow_verify_failed",
            "path": plan_path,
            "line": 0,
            "message": str(payload.get("summary_zh") or "流程验证未通过"),
        })
    return findings


def _fatal_payload(root_arg: str, code: str, message: str) -> dict[str, Any]:
    return {
        "tool": TOOL_NAME,
        "profile": TOOL_NAME,
        "status": "error",
        "checked": 0,
        "findings": [],
        "version": TOOL_VERSION,
        "root": root_arg,
        "passed": False,
        "fatal_error": {"code": code, "message": message},
        "summary_zh": f"[ERROR] {message}",
        "flows": [],
        "gate_failures": [],
        "global_errors": [],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flow_verify/check.py",
        description="流程验证测试门禁：校验 plan/results/证据与声明一致性，不执行目标项目代码。",
    )
    parser.add_argument("--root", default=".", help="项目根目录（默认当前目录）")
    parser.add_argument("--json", action="store_true", help="仅输出 JSON（含中文摘要 summary_zh）")
    parser.add_argument("--version", action="version", version=f"{TOOL_NAME} {TOOL_VERSION}")
    return parser


def run(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    root_arg = args.root
    root = Path(root_arg)
    plan_display = "/".join(PLAN_REL)
    results_display = "/".join(RESULTS_REL)
    combined_display = "/".join(COMBINED_REL)

    def fatal(code: str, message: str) -> int:
        if args.json:
            print(json.dumps(_fatal_payload(root_arg, code, message), ensure_ascii=False, indent=2))
        else:
            print(f"[ERROR] {message}", file=sys.stderr)
        return 2

    try:
        if not root.exists() or not root.is_dir():
            return fatal("root_not_found", f"--root 目录不存在：{root_arg}")
        plan_path = root.joinpath(*PLAN_REL)
        results_path = root.joinpath(*RESULTS_REL)
        combined_path = root.joinpath(*COMBINED_REL)
        warnings: list[str] = []
        if plan_path.is_file():
            mode = "plan+results"
            if not results_path.is_file():
                return fatal("results_not_found", f"plan 存在但缺少结果文件：{results_display}")
            plan_obj = _load_json(plan_path, "plan_invalid_json", plan_display)
            results_obj = _load_json(results_path, "results_invalid_json", results_display)
            if not isinstance(plan_obj, dict):
                return fatal("plan_invalid_schema", "plan 顶层必须为 JSON 对象")
            if not isinstance(results_obj, dict):
                return fatal("results_invalid_schema", "results 顶层必须为 JSON 对象")
            if combined_path.is_file():
                warnings.append(f"同时存在 {combined_display}，已优先使用 plan.json + results.json")
        elif combined_path.is_file():
            mode = "combined"
            combined_obj = _load_json(combined_path, "combined_invalid_json", combined_display)
            if not isinstance(combined_obj, dict):
                return fatal("combined_invalid_schema", "flow-evidence.json 顶层必须为 JSON 对象")
            plan_obj, results_obj = _split_combined(combined_obj)
        else:
            return fatal(
                "plan_not_found",
                f"缺少流程验证计划：{plan_display}（或单一证据文件 {combined_display}）",
            )

        evaluated = evaluate(plan_obj, results_obj, root)
    except FatalError as exc:
        return fatal(exc.code, exc.message)

    payload = {
        "tool": TOOL_NAME,
        "version": TOOL_VERSION,
        "root": root_arg,
        "mode": mode,
        "plan": plan_display if mode == "plan+results" else combined_display,
        "results": results_display if mode == "plan+results" else combined_display,
        "warnings": warnings,
        "evidence_policy_zh": "证据必须为 --root 内真实存在的非空文件，不得为模板/占位；声明 sha256/size_bytes 必须与实际一致。",
        "disclaimer_zh": (
            "工具校验证据与步骤门禁；真实流程执行由 Ego/Playwright/computer use/API 脚本完成，"
            "本工具不执行目标项目代码。"
        ),
        **evaluated,
    }
    passed = bool(payload.get("passed"))
    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    checked = summary.get("steps_total")
    if not isinstance(checked, int) or isinstance(checked, bool) or checked < 0:
        checked = 0
    payload.update({
        "profile": TOOL_NAME,
        "status": "pass" if passed else "fail",
        "checked": checked,
        "findings": [] if passed else _contract_findings(payload),
    })

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for w in warnings:
            print(f"提示：{w}")
        for flow in payload["flows"]:
            print(flow["summary_zh"])
            for step in flow["steps"]:
                print(f"  {step['summary_zh']}")
            for e in flow["errors"]:
                if e["code"] not in ("required_flow_failed", "non_required_flow_not_passed"):
                    print(f"  流程问题：{e['message']}")
        b = payload["breakdown"]
        print(
            f"分类统计：失败 {len(b['failed'])}，阻塞 {len(b['blocked'])}，跳过 {len(b['skipped'])}，"
            f"未测 {len(b['not_run'])}，模拟 {len(b['simulated'])}，缺失步骤 {len(b['missing_steps'])}，"
            f"缺失证据 {len(b['missing_evidence'])}，占位证据 {len(b['placeholder_evidence'])}，"
            f"hash 不一致 {len(b['hash_mismatch'])}，矛盾 {len(b['contradictions'])}。"
        )
        for ge in payload["global_errors"]:
            print(f"[FAIL] 全局：{ge['message']}")
        print(payload["summary_zh"])
    return 0 if payload["passed"] else 1


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
