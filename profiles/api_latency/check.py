#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""API latency gate (profile=api_latency, Python standard library only).

Offline, read-only gate for backend API latency evidence. It reads:
  - api-inventory.csv: method,route,owner
  - api-samples.csv: method,route,sample_id,elapsed_ms,http_status,business_ok,timed_out
  - optional api-latency-plan.json / api-latency-plans/*.json
  - optional api-latency-approvals.json

Default fallback: every sample must be <= 3000 ms end-to-end (raw decimal
precision; exactly 3000 ms passes). An effective, verifiable, applicable
performance test plan takes precedence over the fallback and is applied with
its own scope, threshold, comparator, statistic and conditions. A human
per-interface approval may relax time only for the exact method+route, never
business correctness, HTTP 2xx or timeout failures.

Exit codes: 0 pass, 1 fail, 2 error, 3 not_applicable.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

PROFILE = "api_latency"
VERSION = "1.0.0"
EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_ERROR = 2
EXIT_NOT_APPLICABLE = 3

DEFAULT_LIMIT_MS = Decimal("3000")
INVENTORY_FILE = "api-inventory.csv"
SAMPLES_FILE = "api-samples.csv"
PLAN_FILE = "api-latency-plan.json"
PLANS_DIR = "api-latency-plans"
APPROVALS_FILE = "api-latency-approvals.json"

INVENTORY_HEADER = ["method", "route", "owner"]
SAMPLES_HEADER = [
    "method",
    "route",
    "sample_id",
    "elapsed_ms",
    "http_status",
    "business_ok",
    "timed_out",
]
PLAN_KEYS = {
    "schema_version",
    "plan_id",
    "version",
    "status",
    "source",
    "approved_by",
    "approved_at",
    "expires_at",
    "scope",
    "response_time",
    "notes",
}
APPROVAL_KEYS = {
    "method",
    "route",
    "approver",
    "basis",
    "approved_at",
    "expires_at",
    "max_ms",
    "notes",
}
NON_EFFECTIVE_STATUSES = {"draft", "superseded", "example", "revoked"}
NON_HUMAN_APPROVERS = {
    "worker",
    "agent",
    "bot",
    "ai",
    "self",
    "owner",
    "example",
    "sample",
    "test",
    "tbd",
    "todo",
    "n/a",
    "na",
    "待定",
    "占位",
}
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


class GateError(Exception):
    pass


class NotApplicable(Exception):
    pass


@dataclass
class Interface:
    method: str
    route: str
    owner: str
    line: int


@dataclass
class Sample:
    method: str
    route: str
    sample_id: str
    elapsed_raw: str
    elapsed_ms: Decimal
    http_status: Optional[int]
    business_ok: bool
    timed_out: bool
    line: int


@dataclass
class Plan:
    path: str
    status: str = ""
    effective: bool = False
    ignored: bool = False
    invalid: bool = False
    valid: bool = False
    errors: List[str] = field(default_factory=list)
    plan_id: str = ""
    version: str = ""
    source: str = ""
    approved_by: str = ""
    approved_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    interfaces: List[Tuple[str, str]] = field(default_factory=list)
    scope_known: bool = False
    response_time: Optional[Dict[str, Any]] = None


@dataclass
class Approval:
    path: str
    method: str = ""
    route: str = ""
    approver: str = ""
    basis: str = ""
    approved_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    max_ms: Optional[Decimal] = None
    max_raw: Optional[str] = None
    valid: bool = False
    errors: List[str] = field(default_factory=list)


def rel_posix(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.name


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


def is_non_human_approver(value: str) -> bool:
    return value.strip().lower() in NON_HUMAN_APPROVERS


def canonical_method(value: Any) -> str:
    s = str(value).strip()
    if not s or not re.fullmatch(r"[A-Z]+", s):
        raise ValueError("method 必须为大写 HTTP 方法（如 GET/POST）")
    return s


def canonical_route(value: Any) -> str:
    s = str(value).strip()
    if not s:
        raise ValueError("route 为空")
    if any(ch.isspace() for ch in s):
        raise ValueError("route 不能含空白")
    if not s.startswith("/"):
        raise ValueError("route 必须以 / 开头")
    if "?" in s or "#" in s:
        raise ValueError("route 不能含查询参数或片段（?/#）")
    if "*" in s:
        raise ValueError("route 不允许通配符 *")
    if any(ord(ch) < 32 for ch in s):
        raise ValueError("route 含控制字符")
    return s


def parse_decimal_ms(value: Any, field_name: str) -> Decimal:
    s = str(value).strip()
    if not s:
        raise ValueError(f"{field_name} 为空")
    if s.lower() in {
        "nan",
        "+nan",
        "-nan",
        "inf",
        "+inf",
        "-inf",
        "infinity",
        "+infinity",
        "-infinity",
    }:
        raise ValueError(f"{field_name} 必须为有限十进制数")
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"{field_name} 必须为十进制毫秒数")
    if not d.is_finite():
        raise ValueError(f"{field_name} 必须为有限十进制数")
    if d < 0:
        raise ValueError(f"{field_name} 不能为负")
    return d


def parse_positive_decimal(value: Any, field_name: str) -> Decimal:
    d = parse_decimal_ms(value, field_name)
    if d <= 0:
        raise ValueError(f"{field_name} 必须大于 0")
    return d


def parse_bool(value: Any, field_name: str) -> bool:
    s = str(value).strip()
    if s == "true":
        return True
    if s == "false":
        return False
    raise ValueError(f"{field_name} 必须为 true/false")


def parse_http_status(value: Any, timed_out: bool) -> Optional[int]:
    s = str(value).strip()
    if not s:
        if timed_out:
            return None
        raise ValueError("非超时样本 http_status 不能为空")
    if not re.fullmatch(r"\d{3}", s):
        raise ValueError("http_status 必须为 3 位整数，或超时时留空")
    n = int(s)
    if n < 100 or n > 599:
        raise ValueError("http_status 必须在 100–599")
    return n


def parse_iso_datetime(value: Any, field_name: str) -> datetime:
    s = str(value).strip()
    if not s:
        raise ValueError(f"{field_name} 为空")
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        raise ValueError(f"{field_name} 必须为 ISO8601 时间")
    if dt.tzinfo is None:
        raise ValueError(f"{field_name} 必须带时区")
    return dt


def fmt_decimal(value: Decimal) -> str:
    s = format(value, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


def fmt_computed(value: Decimal) -> str:
    return fmt_decimal(value)


def compare_value(value: Decimal, threshold: Decimal, comparator: str) -> bool:
    if comparator == "<=":
        return value <= threshold
    if comparator == "<":
        return value < threshold
    raise ValueError(f"不支持的比较符: {comparator}")


def percentile_nearest_rank(values: Sequence[Decimal], p: int) -> Decimal:
    if not values:
        raise ValueError("没有样本，无法计算分位数")
    ordered = sorted(values)
    rank = (p * len(ordered) + 99) // 100
    if rank < 1:
        rank = 1
    if rank > len(ordered):
        rank = len(ordered)
    return ordered[rank - 1]


def read_json(path: Path, root: Path) -> Any:
    rel = rel_posix(path, root)
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise GateError(f"无法读取 {rel}: {exc}")
    try:
        return json.loads(raw)
    except Exception as exc:
        raise GateError(f"{rel} JSON 解析失败: {exc}")


def read_csv_rows(path: Path, expected_header: Sequence[str], root: Path) -> List[Tuple[int, Dict[str, str]]]:
    rel = rel_posix(path, root)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise GateError(f"无法读取 {rel}: {exc}")
    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration:
        raise GateError(f"{rel} 为空，缺少表头")
    header = [h.strip() for h in header]
    if header != list(expected_header):
        raise GateError(
            f"{rel} 表头必须为 {','.join(expected_header)}，实际为 {','.join(header)}"
        )
    rows: List[Tuple[int, Dict[str, str]]] = []
    for row in reader:
        line = reader.line_num
        if not row or all(not str(cell).strip() for cell in row):
            continue
        if len(row) != len(expected_header):
            raise GateError(
                f"{rel}:{line} 列数应为 {len(expected_header)}，实际为 {len(row)}"
            )
        rows.append((line, {k: str(v).strip() for k, v in zip(expected_header, row)}))
    return rows


def load_inventory(root: Path) -> List[Interface]:
    path = root / INVENTORY_FILE
    rows = read_csv_rows(path, INVENTORY_HEADER, root)
    if not rows:
        raise GateError(f"{INVENTORY_FILE} 没有接口行")
    interfaces: List[Interface] = []
    seen = set()
    for line, row in rows:
        try:
            method = canonical_method(row["method"])
            route = canonical_route(row["route"])
        except ValueError as exc:
            raise GateError(f"{INVENTORY_FILE}:{line} {exc}")
        owner = row["owner"].strip()
        if not owner:
            raise GateError(f"{INVENTORY_FILE}:{line} owner 不能为空")
        if any(ord(ch) < 32 for ch in owner):
            raise GateError(f"{INVENTORY_FILE}:{line} owner 含控制字符")
        key = (method, route)
        if key in seen:
            raise GateError(f"{INVENTORY_FILE}:{line} 重复接口: {method} {route}")
        seen.add(key)
        interfaces.append(Interface(method=method, route=route, owner=owner, line=line))
    return interfaces


def load_samples(root: Path, inventory_map: Dict[Tuple[str, str], Interface]) -> List[Sample]:
    path = root / SAMPLES_FILE
    rows = read_csv_rows(path, SAMPLES_HEADER, root)
    samples: List[Sample] = []
    seen_ids = set()
    for line, row in rows:
        try:
            method = canonical_method(row["method"])
            route = canonical_route(row["route"])
            sample_id = row["sample_id"].strip()
            if not sample_id:
                raise ValueError("sample_id 为空")
            if any(ord(ch) < 32 for ch in sample_id):
                raise ValueError("sample_id 含控制字符")
            elapsed_raw = row["elapsed_ms"].strip()
            elapsed_ms = parse_decimal_ms(elapsed_raw, "elapsed_ms")
            business_ok = parse_bool(row["business_ok"], "business_ok")
            timed_out = parse_bool(row["timed_out"], "timed_out")
            http_status = parse_http_status(row["http_status"], timed_out)
        except ValueError as exc:
            raise GateError(f"{SAMPLES_FILE}:{line} {exc}")
        if sample_id in seen_ids:
            raise GateError(f"{SAMPLES_FILE}:{line} sample_id 重复: {sample_id}")
        seen_ids.add(sample_id)
        key = (method, route)
        if key not in inventory_map:
            raise GateError(
                f"{SAMPLES_FILE}:{line} 样本接口不在 {INVENTORY_FILE}: {method} {route}"
            )
        samples.append(
            Sample(
                method=method,
                route=route,
                sample_id=sample_id,
                elapsed_raw=elapsed_raw,
                elapsed_ms=elapsed_ms,
                http_status=http_status,
                business_ok=business_ok,
                timed_out=timed_out,
                line=line,
            )
        )
    return samples


def load_plan_files(root: Path) -> List[Path]:
    files: List[Path] = []
    single = root / PLAN_FILE
    if single.exists():
        if not single.is_file():
            raise GateError(f"{PLAN_FILE} 不是文件")
        files.append(single)
    pdir = root / PLANS_DIR
    if pdir.exists():
        if not pdir.is_dir():
            raise GateError(f"{PLANS_DIR} 不是目录")
        for p in sorted(pdir.glob("*.json")):
            if p.is_file():
                files.append(p)
    return files


def parse_scope(raw_scope: Any) -> Tuple[List[Tuple[str, str]], List[str], bool]:
    if not isinstance(raw_scope, dict):
        return [], ["scope 必须是对象"], False
    errors: List[str] = []
    unknown = set(raw_scope.keys()) - {"interfaces"}
    if unknown:
        errors.append("scope 含未知字段: " + ", ".join(sorted(unknown)))
    items = raw_scope.get("interfaces")
    if not isinstance(items, list) or not items:
        return [], errors + ["scope.interfaces 必须是非空数组"], False
    interfaces: List[Tuple[str, str]] = []
    seen = set()
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"scope.interfaces[{i}] 必须是对象")
            continue
        try:
            method = canonical_method(item.get("method", ""))
            route = canonical_route(item.get("route", ""))
        except ValueError as exc:
            errors.append(f"scope.interfaces[{i}] {exc}")
            continue
        key = (method, route)
        if key in seen:
            errors.append(f"scope.interfaces[{i}] 重复接口: {method} {route}")
            continue
        seen.add(key)
        interfaces.append(key)
    if errors:
        return interfaces, errors, False
    return interfaces, [], True


def parse_conditions(raw_conditions: Any) -> Tuple[Dict[str, Any], List[str]]:
    if raw_conditions is None:
        return {}, []
    if not isinstance(raw_conditions, dict):
        return {}, ["conditions 必须是对象"]
    errors: List[str] = []
    clean: Dict[str, Any] = {}
    for key, value in raw_conditions.items():
        if key == "min_samples":
            if type(value) is not int or value < 1:
                errors.append("conditions.min_samples 必须是正整数")
            else:
                clean[key] = value
        elif key in ("require_http_2xx", "require_business_ok", "require_no_timeout"):
            if value is not True:
                errors.append(f"conditions.{key} 只能为 true（不能放宽 HTTP/业务/超时正确性）")
            else:
                clean[key] = True
        else:
            errors.append(f"conditions.{key} 无法自动验证（不支持的条件）")
    return clean, errors


def parse_response_time(raw_rt: Any) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    if raw_rt is None:
        return None, []
    if not isinstance(raw_rt, dict):
        return None, ["response_time 必须是对象"]
    errors: List[str] = []
    unknown = set(raw_rt.keys()) - {"threshold_ms", "comparator", "statistic", "conditions"}
    if unknown:
        errors.append("response_time 含未知字段: " + ", ".join(sorted(unknown)))
    threshold_raw = raw_rt.get("threshold_ms")
    threshold: Optional[Decimal] = None
    try:
        threshold = parse_positive_decimal(threshold_raw, "response_time.threshold_ms")
    except ValueError as exc:
        errors.append(str(exc))
    comparator = raw_rt.get("comparator")
    if comparator in ("<=", "≤"):
        comparator = "<="
    elif comparator == "<":
        comparator = "<"
    else:
        errors.append("response_time.comparator 只支持 <= 或 <")
        comparator = None
    statistic = raw_rt.get("statistic")
    if not isinstance(statistic, str) or not re.fullmatch(
        r"(per_sample|max|mean|p(?:[1-9]|[1-9][0-9]))", statistic
    ):
        errors.append("response_time.statistic 只支持 per_sample/max/mean/p1–p99")
        statistic = None
    conditions, cond_errors = parse_conditions(raw_rt.get("conditions"))
    errors.extend(cond_errors)
    if errors:
        return None, errors
    return {
        "threshold_ms": threshold,
        "threshold_raw": str(threshold_raw).strip(),
        "comparator": comparator,
        "statistic": statistic,
        "conditions": conditions,
    }, []


def parse_plan(
    path: Path,
    root: Path,
    inventory_map: Dict[Tuple[str, str], Interface],
    now: datetime,
) -> Plan:
    rel = rel_posix(path, root)
    raw = read_json(path, root)
    if not isinstance(raw, dict):
        raise GateError(f"{rel} 顶层必须是对象")
    plan = Plan(path=rel)
    status = raw.get("status")
    if status in NON_EFFECTIVE_STATUSES:
        plan.status = str(status)
        plan.ignored = True
        plan.effective = False
        plan.valid = True
        return plan
    if status != "effective":
        plan.status = str(status) if status is not None else ""
        plan.effective = False
        plan.invalid = True
        plan.valid = False
        plan.errors.append("status 必须为 effective（或 draft/superseded/example/revoked）")
        interfaces, _, scope_known = parse_scope(raw.get("scope"))
        plan.interfaces = interfaces
        plan.scope_known = scope_known
        return plan

    plan.status = "effective"
    plan.effective = True
    errors: List[str] = []
    unknown = set(raw.keys()) - PLAN_KEYS
    if unknown:
        errors.append("未知字段: " + ", ".join(sorted(unknown)))
    if type(raw.get("schema_version")) is not int or raw.get("schema_version") != 1:
        errors.append("schema_version 必须为整数 1")

    for field_name in ("plan_id", "version", "source", "approved_by"):
        value = raw.get(field_name)
        if not isinstance(value, str) or is_placeholder(value):
            errors.append(f"{field_name} 必须是非占位字符串")
        else:
            setattr(plan, field_name, value.strip())
    if plan.approved_by and is_non_human_approver(plan.approved_by):
        errors.append("approved_by 不能是 worker/agent/bot/self 等非人类审批标记")

    try:
        plan.approved_at = parse_iso_datetime(raw.get("approved_at"), "approved_at")
    except ValueError as exc:
        errors.append(str(exc))
    try:
        plan.expires_at = parse_iso_datetime(raw.get("expires_at"), "expires_at")
    except ValueError as exc:
        errors.append(str(exc))
    if plan.approved_at is not None and plan.approved_at > now:
        errors.append("approved_at 不能晚于当前时间")
    if plan.expires_at is not None and plan.expires_at <= now:
        errors.append("方案已过期")
    if plan.approved_at is not None and plan.expires_at is not None and plan.expires_at <= plan.approved_at:
        errors.append("expires_at 必须晚于 approved_at")

    interfaces, scope_errors, scope_known = parse_scope(raw.get("scope"))
    plan.interfaces = interfaces
    plan.scope_known = scope_known
    errors.extend(scope_errors)
    for method, route in interfaces:
        if (method, route) not in inventory_map:
            errors.append(f"scope 接口不在 {INVENTORY_FILE}: {method} {route}")

    response_time, rt_errors = parse_response_time(raw.get("response_time"))
    plan.response_time = response_time
    errors.extend(rt_errors)

    if plan.approved_by:
        for method, route in plan.interfaces:
            iface = inventory_map.get((method, route))
            if iface is not None and plan.approved_by.lower() == iface.owner.lower():
                errors.append(
                    f"approved_by 与接口 {method} {route} 的 owner 相同（owner 自批）"
                )

    plan.errors = errors
    plan.valid = not errors
    return plan


def load_plans(
    root: Path,
    inventory_map: Dict[Tuple[str, str], Interface],
    now: datetime,
) -> List[Plan]:
    plans: List[Plan] = []
    for path in load_plan_files(root):
        plans.append(parse_plan(path, root, inventory_map, now))
    return plans


def parse_approval(
    raw: Any,
    index: int,
    path_rel: str,
    inventory_map: Dict[Tuple[str, str], Interface],
    now: datetime,
    seen: set,
) -> Approval:
    approval = Approval(path=path_rel)
    if not isinstance(raw, dict):
        approval.errors.append(f"approvals[{index}] 必须是对象")
        return approval
    errors: List[str] = []
    unknown = set(raw.keys()) - APPROVAL_KEYS
    if unknown:
        errors.append("未知字段: " + ", ".join(sorted(unknown)))
    try:
        approval.method = canonical_method(raw.get("method", ""))
    except ValueError as exc:
        errors.append(str(exc))
    try:
        approval.route = canonical_route(raw.get("route", ""))
    except ValueError as exc:
        errors.append(str(exc))
    approver = raw.get("approver")
    if not isinstance(approver, str) or is_placeholder(approver):
        errors.append("approver 必须是非占位字符串")
    else:
        approval.approver = approver.strip()
        if is_non_human_approver(approval.approver):
            errors.append("approver 不能是 worker/agent/bot/self 等非人类审批标记")
    basis = raw.get("basis")
    if not isinstance(basis, str) or is_placeholder(basis):
        errors.append("basis 必须是非占位人审依据")
    else:
        approval.basis = basis.strip()
    try:
        approval.approved_at = parse_iso_datetime(raw.get("approved_at"), "approved_at")
    except ValueError as exc:
        errors.append(str(exc))
    try:
        approval.expires_at = parse_iso_datetime(raw.get("expires_at"), "expires_at")
    except ValueError as exc:
        errors.append(str(exc))
    if approval.approved_at is not None and approval.approved_at > now:
        errors.append("approved_at 不能晚于当前时间")
    if approval.expires_at is not None and approval.expires_at <= now:
        errors.append("授权已过期")
    if (
        approval.approved_at is not None
        and approval.expires_at is not None
        and approval.expires_at <= approval.approved_at
    ):
        errors.append("expires_at 必须晚于 approved_at")
    if "max_ms" in raw and raw.get("max_ms") is not None:
        try:
            approval.max_ms = parse_positive_decimal(raw.get("max_ms"), "max_ms")
            approval.max_raw = str(raw.get("max_ms")).strip()
        except ValueError as exc:
            errors.append(str(exc))
    if approval.method and approval.route:
        key = (approval.method, approval.route)
        iface = inventory_map.get(key)
        if iface is None:
            errors.append(f"接口不在 {INVENTORY_FILE}: {approval.method} {approval.route}")
        else:
            if approval.approver and approval.approver.lower() == iface.owner.lower():
                errors.append("approver 与接口 owner 相同（owner 自批）")
        if key in seen:
            errors.append("同一 method+route 重复授权")
        else:
            seen.add(key)
    approval.errors = errors
    approval.valid = not errors
    return approval


def load_approvals(
    root: Path,
    inventory_map: Dict[Tuple[str, str], Interface],
    now: datetime,
) -> List[Approval]:
    path = root / APPROVALS_FILE
    if not path.exists():
        return []
    if not path.is_file():
        raise GateError(f"{APPROVALS_FILE} 不是文件")
    raw = read_json(path, root)
    if not isinstance(raw, dict):
        raise GateError(f"{APPROVALS_FILE} 顶层必须是对象")
    unknown = set(raw.keys()) - {"schema_version", "approvals"}
    if unknown:
        raise GateError(f"{APPROVALS_FILE} 含未知字段: " + ", ".join(sorted(unknown)))
    if type(raw.get("schema_version")) is not int or raw.get("schema_version") != 1:
        raise GateError(f"{APPROVALS_FILE} schema_version 必须为整数 1")
    approvals_raw = raw.get("approvals")
    if not isinstance(approvals_raw, list):
        raise GateError(f"{APPROVALS_FILE} approvals 必须是数组")
    approvals: List[Approval] = []
    seen: set = set()
    for index, item in enumerate(approvals_raw):
        approvals.append(parse_approval(item, index, APPROVALS_FILE, inventory_map, now, seen))
    return approvals


def has_backend_indicators(root: Path) -> bool:
    for name in ("pom.xml", "build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"):
        if (root / name).is_file():
            return True
    for base in (root, root / "backend"):
        if (base / "src" / "main" / "java").is_dir():
            return True
    for dirpath, dirnames, filenames in os.walk(root):
        rel = Path(dirpath).relative_to(root)
        if len(rel.parts) > 2:
            dirnames[:] = []
            continue
        dirnames[:] = [
            d
            for d in dirnames
            if d not in {"node_modules", ".git", "dist", "build", "target", ".venv", "venv"}
        ]
        if any(name in filenames for name in ("pom.xml", "build.gradle", "build.gradle.kts")):
            return True
    return False


def plan_to_dict(plan: Plan) -> Dict[str, Any]:
    rt = None
    if plan.response_time is not None:
        rt = {
            "threshold_ms": plan.response_time["threshold_raw"],
            "comparator": plan.response_time["comparator"],
            "statistic": plan.response_time["statistic"],
            "conditions": plan.response_time["conditions"],
        }
    return {
        "path": plan.path,
        "status": plan.status,
        "effective": plan.effective,
        "ignored": plan.ignored,
        "invalid": plan.invalid,
        "valid": plan.valid,
        "errors": list(plan.errors),
        "plan_id": plan.plan_id,
        "version": plan.version,
        "source": plan.source,
        "approved_by": plan.approved_by,
        "approved_at": plan.approved_at.isoformat() if plan.approved_at else "",
        "expires_at": plan.expires_at.isoformat() if plan.expires_at else "",
        "scope": [{"method": m, "route": r} for m, r in plan.interfaces],
        "response_time": rt,
    }


def approval_to_dict(approval: Approval) -> Dict[str, Any]:
    return {
        "path": approval.path,
        "method": approval.method,
        "route": approval.route,
        "approver": approval.approver,
        "basis": approval.basis,
        "approved_at": approval.approved_at.isoformat() if approval.approved_at else "",
        "expires_at": approval.expires_at.isoformat() if approval.expires_at else "",
        "max_ms": approval.max_raw or "",
        "valid": approval.valid,
        "errors": list(approval.errors),
    }


def retest_requirement(plan_used: bool) -> str:
    if plan_used:
        return (
            "按适用性能方案的范围、阈值、比较符、统计口径与条件复测；"
            "保留原始失败样本，不得用均值/P95/P99、预热、剔除失败或重跑覆盖；"
            "HTTP 2xx 与业务断言必须通过；复测报告列出具体请求、owner 与原始结果。"
        )
    return (
        "修复后在同一 method+route、同一场景/环境与数据条件下重跑；"
        "保留原始失败样本，不得用均值/P95/P99、预热、剔除失败或重跑覆盖；"
        "逐次端到端耗时按原始精度比较适用阈值，HTTP 2xx 与业务断言必须通过；"
        "复测报告列出具体请求、owner 与原始结果。"
    )


def evaluate(
    root: Path,
    interfaces: List[Interface],
    samples: Optional[List[Sample]],
    plans: List[Plan],
    approvals: List[Approval],
    now: datetime,
) -> Dict[str, Any]:
    del now
    sample_list = samples or []
    inventory_map = {(i.method, i.route): i for i in interfaces}
    findings: List[Dict[str, Any]] = []
    warnings: List[str] = []

    effective_valid_plans = [p for p in plans if p.effective and p.valid]
    effective_invalid_plans = [p for p in plans if (p.effective and not p.valid) or p.invalid]
    ignored_plans = [p for p in plans if p.ignored]
    for p in ignored_plans:
        warnings.append(
            f"方案 {p.path} 状态为 {p.status}，非生效方案，已忽略；按适用方案/人类授权/默认兜底判定"
        )
    for p in effective_invalid_plans:
        findings.append(
            finding(
                "API-PLAN-001",
                p.path,
                0,
                "适用性能方案无效/无法自动验证: " + "；".join(p.errors),
            )
        )

    valid_approvals = [a for a in approvals if a.valid]
    invalid_approvals = [a for a in approvals if not a.valid]
    for a in invalid_approvals:
        findings.append(
            finding(
                "API-APPROVAL-001",
                a.path,
                0,
                f"人类授权无效（{a.method or '?'} {a.route or '?'}）: " + "；".join(a.errors),
            )
        )
    approval_map = {(a.method, a.route): a for a in valid_approvals}
    invalid_approval_map: Dict[Tuple[str, str], List[Approval]] = {}
    for a in invalid_approvals:
        if a.method and a.route:
            invalid_approval_map.setdefault((a.method, a.route), []).append(a)

    for p in effective_valid_plans:
        if p.response_time is None:
            warnings.append(
                f"方案 {p.path} 未规定响应时间要求；适用接口按人类授权或默认兜底 3s 判定"
            )
        covered = [key for key in p.interfaces if key in inventory_map]
        if not covered:
            warnings.append(f"方案 {p.path} 的 scope.interfaces 未匹配到 api-inventory.csv 中的接口")

    interface_results: List[Dict[str, Any]] = []
    conflicts_count = 0
    total_timeouts = 0
    total_http_failures = 0
    total_business_failures = 0
    total_over_limit = 0
    total_time_failures = 0
    exceptions_used = 0
    failing_sample_ids = set()

    for iface in sorted(interfaces, key=lambda x: (x.method, x.route)):
        key = (iface.method, iface.route)
        iface_samples = [s for s in sample_list if (s.method, s.route) == key]
        missing = len(iface_samples) == 0

        invalid_covering = [
            p for p in effective_invalid_plans if (not p.scope_known) or (key in p.interfaces)
        ]
        applicable_valid = [p for p in effective_valid_plans if key in p.interfaces]
        if len(applicable_valid) > 1:
            conflicts_count += 1

        pending_reasons: List[str] = []
        if invalid_covering:
            pending_reasons.append(
                "适用性能方案无效/无法自动验证: "
                + "；".join(f"{p.path}: {'; '.join(p.errors)}" for p in invalid_covering)
            )
        if len(applicable_valid) > 1:
            pending_reasons.append(
                "多个生效性能方案同时适用于该接口，要求冲突: "
                + ", ".join(p.path for p in applicable_valid)
            )
        if key in invalid_approval_map:
            pending_reasons.append(
                "人类授权无效: "
                + "；".join(
                    f"{a.path}: {'; '.join(a.errors)}" for a in invalid_approval_map[key]
                )
            )

        plan = applicable_valid[0] if len(applicable_valid) == 1 else None
        approval = approval_map.get(key)
        plan_used = False
        approval_used = False
        basis = ""
        basis_type = ""
        threshold: Optional[Decimal] = None
        threshold_raw = ""
        comparator = ""
        statistic = ""
        conditions: Dict[str, Any] = {}

        if pending_reasons:
            basis = "待核实"
            basis_type = "pending"
        elif plan is not None:
            if plan.response_time is None:
                if approval is not None:
                    approval_used = True
                    basis_type = "approval"
                    basis = f"人类逐接口授权（{approval.approver}）"
                    if approval.max_ms is not None:
                        threshold = approval.max_ms
                        threshold_raw = approval.max_raw or fmt_decimal(approval.max_ms)
                        comparator = "<="
                        statistic = "per_sample"
                    else:
                        basis_type = "approval_no_limit"
                        basis = f"人类逐接口授权（{approval.approver}，未设新上限）"
                else:
                    basis_type = "fallback"
                    basis = "默认兜底 3s（方案未规定响应时间）"
                    threshold = DEFAULT_LIMIT_MS
                    threshold_raw = "3000"
                    comparator = "<="
                    statistic = "per_sample"
            else:
                plan_used = True
                basis_type = "plan"
                basis = f"性能方案 {plan.plan_id}@{plan.version}（{plan.source}）"
                threshold = plan.response_time["threshold_ms"]
                threshold_raw = plan.response_time["threshold_raw"]
                comparator = plan.response_time["comparator"]
                statistic = plan.response_time["statistic"]
                conditions = dict(plan.response_time["conditions"])
                if approval is not None:
                    warnings.append(
                        f"接口 {iface.method} {iface.route} 同时存在人类授权，但适用性能方案已规定响应时间，按方案判定"
                    )
        else:
            if approval is not None:
                approval_used = True
                basis_type = "approval"
                basis = f"人类逐接口授权（{approval.approver}）"
                if approval.max_ms is not None:
                    threshold = approval.max_ms
                    threshold_raw = approval.max_raw or fmt_decimal(approval.max_ms)
                    comparator = "<="
                    statistic = "per_sample"
                else:
                    basis_type = "approval_no_limit"
                    basis = f"人类逐接口授权（{approval.approver}，未设新上限）"
            else:
                basis_type = "fallback"
                basis = "默认兜底 3s"
                threshold = DEFAULT_LIMIT_MS
                threshold_raw = "3000"
                comparator = "<="
                statistic = "per_sample"

        timeout_count = 0
        http_failure_count = 0
        business_failure_count = 0
        over_limit_count = 0
        time_failure = False
        time_status = "not_evaluated"
        statistic_value: Optional[Decimal] = None
        time_failing_samples: List[Sample] = []

        for s in iface_samples:
            if s.timed_out:
                timeout_count += 1
            elif s.http_status is None or not (200 <= s.http_status <= 299):
                http_failure_count += 1
            if not s.business_ok:
                business_failure_count += 1

        if pending_reasons:
            time_status = "pending_verification"
        elif missing:
            time_status = "missing"
        elif basis_type == "approval_no_limit":
            time_status = "exception_no_limit"
        else:
            if plan_used and conditions.get("min_samples") and len(iface_samples) < conditions["min_samples"]:
                pending_reasons.append(
                    f"方案要求至少 {conditions['min_samples']} 个样本，实际 {len(iface_samples)} 个（证据不足）"
                )
                time_status = "pending_verification"
                basis_type = "pending"
                basis = "待核实"
            else:
                values = [s.elapsed_ms for s in iface_samples]
                if statistic == "per_sample":
                    failing = [
                        s for s in iface_samples if not compare_value(s.elapsed_ms, threshold, comparator)
                    ]
                    over_limit_count = len(failing)
                    time_failure = bool(failing)
                    statistic_value = max(values) if values else None
                    time_failing_samples = failing if time_failure else []
                elif statistic == "max":
                    value = max(values)
                    statistic_value = value
                    time_failure = not compare_value(value, threshold, comparator)
                    over_limit_count = sum(
                        1 for s in iface_samples if not compare_value(s.elapsed_ms, threshold, comparator)
                    )
                    if time_failure:
                        time_failing_samples = [
                            s for s in iface_samples if not compare_value(s.elapsed_ms, threshold, comparator)
                        ]
                elif statistic == "mean":
                    value = sum(values, Decimal(0)) / Decimal(len(values))
                    statistic_value = value
                    time_failure = not compare_value(value, threshold, comparator)
                    over_limit_count = sum(
                        1 for s in iface_samples if not compare_value(s.elapsed_ms, threshold, comparator)
                    )
                    if time_failure:
                        time_failing_samples = [
                            s for s in iface_samples if not compare_value(s.elapsed_ms, threshold, comparator)
                        ]
                elif statistic.startswith("p"):
                    p = int(statistic[1:])
                    value = percentile_nearest_rank(values, p)
                    statistic_value = value
                    time_failure = not compare_value(value, threshold, comparator)
                    over_limit_count = sum(
                        1 for s in iface_samples if not compare_value(s.elapsed_ms, threshold, comparator)
                    )
                    if time_failure:
                        time_failing_samples = [
                            s for s in iface_samples if not compare_value(s.elapsed_ms, threshold, comparator)
                        ]
                else:
                    pending_reasons.append(f"不支持的统计口径: {statistic}")
                    time_status = "pending_verification"
                    basis_type = "pending"
                    basis = "待核实"
                if time_status != "pending_verification":
                    time_status = "fail" if time_failure else "pass"

        time_failing_ids = {s.sample_id for s in time_failing_samples}
        failing_samples: List[Dict[str, Any]] = []
        for s in iface_samples:
            reasons: List[str] = []
            if s.timed_out:
                reasons.append("超时")
            elif s.http_status is None or not (200 <= s.http_status <= 299):
                reasons.append(f"HTTP {s.http_status if s.http_status is not None else '空'} 非 2xx")
            if not s.business_ok:
                reasons.append("业务断言失败")
            if s.sample_id in time_failing_ids:
                reasons.append(
                    f"耗时 {s.elapsed_raw}ms 超过阈值 {threshold_raw}ms（{comparator}）"
                )
            if reasons:
                failing_samples.append(
                    {
                        "sample_id": s.sample_id,
                        "elapsed_ms": s.elapsed_raw,
                        "http_status": s.http_status,
                        "business_ok": s.business_ok,
                        "timed_out": s.timed_out,
                        "reasons": reasons,
                        "line": s.line,
                    }
                )
                failing_sample_ids.add(s.sample_id)

        if pending_reasons:
            status = "pending_verification"
        elif missing:
            status = "missing"
        elif failing_samples or time_failure:
            status = "fail"
        else:
            status = "pass"

        if missing:
            findings.append(
                finding(
                    "API-MISSING-001",
                    INVENTORY_FILE,
                    iface.line,
                    f"接口 {iface.method} {iface.route}（owner: {iface.owner}）漏测：{SAMPLES_FILE} 无样本",
                )
            )
        for reason in pending_reasons:
            findings.append(
                finding(
                    "API-PENDING-001",
                    plan.path if plan is not None else APPROVALS_FILE,
                    0,
                    f"接口 {iface.method} {iface.route}（owner: {iface.owner}）待核实：{reason}",
                )
            )
        for fs in failing_samples:
            if any("耗时" in r for r in fs["reasons"]):
                rule = "API-TIME-001"
            elif fs["timed_out"]:
                rule = "API-TIMEOUT-001"
            elif any("HTTP" in r for r in fs["reasons"]):
                rule = "API-HTTP-001"
            else:
                rule = "API-BUSINESS-001"
            findings.append(
                finding(
                    rule,
                    SAMPLES_FILE,
                    fs["line"],
                    f"接口 {iface.method} {iface.route}（owner: {iface.owner}）样本 {fs['sample_id']} 不合格: "
                    + "；".join(fs["reasons"]),
                )
            )

        max_sample = max(iface_samples, key=lambda s: s.elapsed_ms) if iface_samples else None
        max_raw = max_sample.elapsed_raw if max_sample else ""
        if missing:
            rejection_reason = "漏测：无样本"
        elif pending_reasons:
            rejection_reason = "待核实：" + "；".join(pending_reasons)
        elif status == "fail":
            reason_parts: List[str] = []
            if timeout_count:
                reason_parts.append(f"超时样本 {timeout_count}")
            if http_failure_count:
                reason_parts.append(f"HTTP 非 2xx 样本 {http_failure_count}")
            if business_failure_count:
                reason_parts.append(f"业务断言失败样本 {business_failure_count}")
            if time_failure:
                reason_parts.append(
                    f"时间判定不通过（{statistic} {comparator} {threshold_raw}ms，实际 {fmt_computed(statistic_value) if statistic_value is not None else '?'}ms）"
                )
            rejection_reason = "；".join(reason_parts) or "存在不合格样本"
        else:
            rejection_reason = ""

        if status == "pass":
            retest = ""
        else:
            retest = retest_requirement(plan_used)

        if time_status == "pass" and (
            statistic in ("mean", "max") or statistic.startswith("p")
        ):
            actual_result = f"max={max_raw}ms; {statistic}={fmt_computed(statistic_value)}ms"
        elif time_status == "exception_no_limit":
            actual_result = f"max={max_raw}ms; 人类授权未设新上限"
        elif time_status == "pending_verification":
            actual_result = f"max={max_raw}ms; 待核实" if max_raw else "无样本; 待核实"
        elif missing:
            actual_result = "无样本"
        else:
            actual_result = f"max={max_raw}ms"

        if time_failure:
            total_time_failures += 1
        total_timeouts += timeout_count
        total_http_failures += http_failure_count
        total_business_failures += business_failure_count
        total_over_limit += over_limit_count
        if approval_used:
            exceptions_used += 1

        interface_results.append(
            {
                "method": iface.method,
                "route": iface.route,
                "owner": iface.owner,
                "samples": len(iface_samples),
                "max_elapsed_ms": max_raw,
                "basis": basis,
                "basis_type": basis_type,
                "plan": plan_to_dict(plan) if plan_used and plan is not None else None,
                "approval": approval_to_dict(approval) if approval_used and approval is not None else None,
                "threshold_ms": threshold_raw,
                "comparator": comparator,
                "statistic": statistic,
                "statistic_value_ms": fmt_computed(statistic_value) if statistic_value is not None else "",
                "actual_result": actual_result,
                "time_status": time_status,
                "over_limit_count": over_limit_count,
                "timeout_count": timeout_count,
                "http_failure_count": http_failure_count,
                "business_failure_count": business_failure_count,
                "missing": missing,
                "exception": approval_to_dict(approval) if approval_used and approval is not None else None,
                "status": status,
                "rejection_reason": rejection_reason,
                "retest_requirement": retest,
                "failing_samples": failing_samples,
                "pending_reasons": pending_reasons,
            }
        )

    global_max_sample = max(sample_list, key=lambda s: s.elapsed_ms) if sample_list else None
    global_max_raw = global_max_sample.elapsed_raw if global_max_sample else ""
    global_max_iface = (
        f"{global_max_sample.method} {global_max_sample.route}" if global_max_sample else ""
    )

    interfaces_total = len(interfaces)
    interfaces_covered = sum(1 for ir in interface_results if ir["samples"] > 0)
    interfaces_missing = sum(1 for ir in interface_results if ir["missing"])
    interfaces_passed = sum(1 for ir in interface_results if ir["status"] == "pass")
    interfaces_failed = sum(1 for ir in interface_results if ir["status"] == "fail")
    interfaces_pending = sum(1 for ir in interface_results if ir["status"] == "pending_verification")
    rejections = sum(1 for ir in interface_results if ir["status"] != "pass")

    summary = {
        "interfaces_total": interfaces_total,
        "interfaces_covered": interfaces_covered,
        "interfaces_missing": interfaces_missing,
        "interfaces_passed": interfaces_passed,
        "interfaces_failed": interfaces_failed,
        "interfaces_pending": interfaces_pending,
        "samples_total": len(sample_list),
        "samples_valid": len(sample_list),
        "samples_failed": len(failing_sample_ids),
        "samples_timeout": total_timeouts,
        "samples_http_failed": total_http_failures,
        "samples_business_failed": total_business_failures,
        "samples_over_limit": total_over_limit,
        "time_failures": total_time_failures,
        "missing_tests": interfaces_missing,
        "exceptions": len(valid_approvals),
        "exceptions_used": exceptions_used,
        "invalid_exceptions": len(invalid_approvals),
        "pending_verification": interfaces_pending,
        "rejections": rejections,
        "max_elapsed_ms": global_max_raw,
        "max_elapsed_interface": global_max_iface,
        "plans_total": len(plans),
        "plans_effective": sum(1 for p in plans if p.effective),
        "plans_invalid": len(effective_invalid_plans),
        "plans_ignored": len(ignored_plans),
        "plans_conflicting": conflicts_count,
    }

    overall_status = "fail" if (findings or any(ir["status"] != "pass" for ir in interface_results)) else "pass"
    return {
        "profile": PROFILE,
        "version": VERSION,
        "status": overall_status,
        "checked": interfaces_total,
        "findings": findings,
        "errors": [],
        "warnings": warnings,
        "summary": summary,
        "interfaces": interface_results,
        "exceptions": [approval_to_dict(a) for a in valid_approvals],
        "invalid_exceptions": [approval_to_dict(a) for a in invalid_approvals],
        "plans": [plan_to_dict(p) for p in plans],
        "actual_conclusion": "pass" if overall_status == "pass" else "fail",
        "expected_conclusion": "pass",
    }


def empty_summary() -> Dict[str, Any]:
    return {
        "interfaces_total": 0,
        "interfaces_covered": 0,
        "interfaces_missing": 0,
        "interfaces_passed": 0,
        "interfaces_failed": 0,
        "interfaces_pending": 0,
        "samples_total": 0,
        "samples_valid": 0,
        "samples_failed": 0,
        "samples_timeout": 0,
        "samples_http_failed": 0,
        "samples_business_failed": 0,
        "samples_over_limit": 0,
        "time_failures": 0,
        "missing_tests": 0,
        "exceptions": 0,
        "exceptions_used": 0,
        "invalid_exceptions": 0,
        "pending_verification": 0,
        "rejections": 0,
        "max_elapsed_ms": "",
        "max_elapsed_interface": "",
        "plans_total": 0,
        "plans_effective": 0,
        "plans_invalid": 0,
        "plans_ignored": 0,
        "plans_conflicting": 0,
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
        "interfaces": [],
        "exceptions": [],
        "invalid_exceptions": [],
        "plans": [],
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
        "interfaces": [],
        "exceptions": [],
        "invalid_exceptions": [],
        "plans": [],
        "actual_conclusion": "not_applicable",
        "expected_conclusion": "pass",
    }


def run(root: Path) -> Dict[str, Any]:
    inv_path = root / INVENTORY_FILE
    samples_path = root / SAMPLES_FILE
    if not inv_path.is_file() and not samples_path.is_file():
        if has_backend_indicators(root):
            raise GateError(
                f"检测到后端工程但缺少 {INVENTORY_FILE} 与 {SAMPLES_FILE}；不能以静态预检代替接口测试"
            )
        raise NotApplicable(
            f"未发现 {INVENTORY_FILE}/{SAMPLES_FILE}，且未检测到后端工程；非后端接口验收目标"
        )
    if not inv_path.is_file():
        raise GateError(f"缺少 {INVENTORY_FILE}")
    interfaces = load_inventory(root)
    inventory_map = {(i.method, i.route): i for i in interfaces}
    samples = load_samples(root, inventory_map) if samples_path.is_file() else None
    now = datetime.now(timezone.utc)
    plans = load_plans(root, inventory_map, now)
    approvals = load_approvals(root, inventory_map, now)
    return evaluate(root, interfaces, samples, plans, approvals, now)


def md_cell(value: Any) -> str:
    s = str(value if value is not None else "")
    return s.replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def build_markdown(result: Dict[str, Any]) -> str:
    status = result.get("status", "error")
    lines: List[str] = ["# 后端接口性能门禁报告（API-3S / 适用性能方案优先）", ""]
    if status in ("error", "not_applicable"):
        lines.append(f"- 结论：{'错误' if status == 'error' else '不适用'}")
        for err in result.get("errors", []):
            lines.append(f"- 原因：{err}")
        lines.append(
            "- 说明：本模块只做离线证据判定，不发起请求、不连接数据库/网络；"
            "无后端接口证据时不能记为通过。"
        )
        return "\n".join(lines) + "\n"

    summary = result.get("summary", {})
    lines.extend(
        [
            f"- 结论：{'通过' if status == 'pass' else '不通过'}",
            f"- 范围总数：{summary.get('interfaces_total', 0)} 个接口",
            f"- 覆盖：{summary.get('interfaces_covered', 0)}/{summary.get('interfaces_total', 0)}（漏测 {summary.get('interfaces_missing', 0)}）",
            f"- 样本：{summary.get('samples_total', 0)}（有效 {summary.get('samples_valid', 0)}，失败样本 {summary.get('samples_failed', 0)}）",
            f"- 最大值：{summary.get('max_elapsed_ms', '') or '无'} ms（{summary.get('max_elapsed_interface', '') or '无'}）",
            f"- 超限次数：{summary.get('samples_over_limit', 0)}（原始样本超过适用阈值；时间判定不通过接口 {summary.get('time_failures', 0)}）",
            f"- 失败：接口 {summary.get('interfaces_failed', 0)}（超时样本 {summary.get('samples_timeout', 0)}、HTTP 失败 {summary.get('samples_http_failed', 0)}、业务失败 {summary.get('samples_business_failed', 0)}）",
            f"- 漏测：{summary.get('interfaces_missing', 0)}",
            f"- 例外：{summary.get('exceptions', 0)}（已使用 {summary.get('exceptions_used', 0)}；无效授权 {summary.get('invalid_exceptions', 0)}）",
            f"- 待核实：{summary.get('interfaces_pending', 0)}",
            f"- 不通过打回：{summary.get('rejections', 0)} 个接口（owner 见逐接口表与明细）",
            "",
            "## 判定依据",
            "",
            "- 默认兜底：单次端到端 ≤3000ms（原始精度十进制毫秒；恰好 3000ms 通过；>3000ms 不通过）。",
            "- 适用性能方案优先：已生效、可核对且适用于该接口/场景的方案按其范围、阈值、比较符、统计口径与条件判定；更严或更宽均照办（例如方案明确只按 P95 验收时，不再按逐次 3s 否决）。",
            "- 方案未规定响应时间且无人类逐接口授权时，才回退默认 3s。",
            "- 放宽须有可追溯的人类确认方案或逐接口人类授权；不能由 worker 自填或把示例当批准；业务正确性、HTTP 2xx、超时与漏测不能放宽。",
            "- 适用方案无法验证、证据不足或要求冲突时列待核实，不退回 3s 判通过。",
            "- 超限次数统计原始样本超过适用阈值的数量；方案按统计口径判定时，单次超阈值不必然判失败，但原始样本与失败记录保留。",
            "",
            "## 逐接口结果",
            "",
            "| method | route | owner | 样本 | 最大值ms | 判定依据 | 阈值/统计口径 | 实际结果 | 超限 | 失败 | 漏测 | 例外 | 状态 | 打回/复测要求 |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for ir in result.get("interfaces", []):
        threshold_text = ""
        if ir.get("threshold_ms"):
            threshold_text = f"{ir.get('comparator', '')}{ir.get('threshold_ms')}ms {ir.get('statistic', '')}".strip()
        elif ir.get("basis_type") == "approval_no_limit":
            threshold_text = "无上限（人类授权）"
        elif ir.get("basis_type") == "pending":
            threshold_text = "待核实"
        exception_text = ir.get("exception", {}).get("approver", "") if ir.get("exception") else ""
        lines.append(
            "| "
            + " | ".join(
                md_cell(v)
                for v in [
                    ir.get("method", ""),
                    ir.get("route", ""),
                    ir.get("owner", ""),
                    ir.get("samples", 0),
                    ir.get("max_elapsed_ms", "") or "无",
                    ir.get("basis", ""),
                    threshold_text,
                    ir.get("actual_result", ""),
                    ir.get("over_limit_count", 0),
                    ir.get("timeout_count", 0)
                    + ir.get("http_failure_count", 0)
                    + ir.get("business_failure_count", 0),
                    "是" if ir.get("missing") else "否",
                    exception_text or "无",
                    ir.get("status", ""),
                    ir.get("retest_requirement", "") or "无",
                ]
            )
            + " |"
        )

    lines.extend(["", "## 不通过明细（打回 owner）", ""])
    rejected = [ir for ir in result.get("interfaces", []) if ir.get("status") != "pass"]
    if not rejected:
        lines.append("无。")
    for ir in rejected:
        lines.append(f"### {ir.get('method')} {ir.get('route')}（owner: {ir.get('owner')}）")
        lines.append("")
        lines.append(f"- 状态：{ir.get('status')}")
        lines.append(f"- 判定依据：{ir.get('basis')}")
        lines.append(f"- 打回理由：{ir.get('rejection_reason')}")
        if ir.get("failing_samples"):
            lines.append("- 具体请求（原始失败保留）：")
            for fs in ir["failing_samples"]:
                lines.append(
                    f"  - sample_id={fs.get('sample_id')}；elapsed_ms={fs.get('elapsed_ms')}；"
                    f"http_status={fs.get('http_status') if fs.get('http_status') is not None else '空'}；"
                    f"business_ok={str(fs.get('business_ok')).lower()}；"
                    f"timed_out={str(fs.get('timed_out')).lower()}；"
                    f"原因：{'；'.join(fs.get('reasons', []))}"
                )
        elif ir.get("missing"):
            lines.append("- 具体请求：无样本（漏测）")
        elif ir.get("pending_reasons"):
            lines.append("- 具体请求：待核实（见待核实原因）")
        lines.append(f"- 同场景复测要求：{ir.get('retest_requirement')}")
        lines.append("")

    lines.extend(["## 漏测接口", ""])
    missing = [ir for ir in result.get("interfaces", []) if ir.get("missing")]
    if not missing:
        lines.append("无。")
    for ir in missing:
        lines.append(
            f"- {ir.get('method')} {ir.get('route')}（owner: {ir.get('owner')}）：无样本，需补齐同场景接口测试并保留原始样本。"
        )

    lines.extend(["", "## 例外与授权", ""])
    exceptions = result.get("exceptions", [])
    if not exceptions:
        lines.append("无有效人类逐接口授权（默认空）。")
    else:
        lines.append("| method | route | approver | basis | approved_at | expires_at | max_ms |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for a in exceptions:
            lines.append(
                "| "
                + " | ".join(
                    md_cell(v)
                    for v in [
                        a.get("method", ""),
                        a.get("route", ""),
                        a.get("approver", ""),
                        a.get("basis", ""),
                        a.get("approved_at", ""),
                        a.get("expires_at", ""),
                        a.get("max_ms", "") or "未设新上限",
                    ]
                )
                + " |"
            )
    invalid = result.get("invalid_exceptions", [])
    if invalid:
        lines.append("")
        lines.append("无效授权（不生效，且整体不通过）：")
        for a in invalid:
            lines.append(
                f"- {a.get('method') or '?'} {a.get('route') or '?'}（approver: {a.get('approver') or '?'}）："
                + "；".join(a.get("errors", []))
            )

    lines.extend(["", "## 适用性能方案", ""])
    plans = result.get("plans", [])
    if not plans:
        lines.append("未提供适用性能方案；按人类逐接口授权或默认兜底 3s 判定。")
    else:
        lines.append("| 文件 | status | effective | valid | plan_id | version | source | approved_by | expires_at | 范围 | 响应时间要求 | 错误 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for p in plans:
            rt = p.get("response_time")
            if rt:
                rt_text = f"{rt.get('comparator')}{rt.get('threshold_ms')}ms {rt.get('statistic')} conditions={rt.get('conditions')}"
            else:
                rt_text = "未规定响应时间"
            scope_text = ", ".join(f"{x.get('method')} {x.get('route')}" for x in p.get("scope", [])) or "无"
            lines.append(
                "| "
                + " | ".join(
                    md_cell(v)
                    for v in [
                        p.get("path", ""),
                        p.get("status", ""),
                        str(p.get("effective")).lower(),
                        str(p.get("valid")).lower(),
                        p.get("plan_id", ""),
                        p.get("version", ""),
                        p.get("source", ""),
                        p.get("approved_by", ""),
                        p.get("expires_at", ""),
                        scope_text,
                        rt_text,
                        "；".join(p.get("errors", [])) or "无",
                    ]
                )
                + " |"
            )

    lines.extend(["", "## 待核实", ""])
    pending = [ir for ir in result.get("interfaces", []) if ir.get("status") == "pending_verification"]
    if not pending:
        lines.append("无。")
    for ir in pending:
        lines.append(
            f"- {ir.get('method')} {ir.get('route')}（owner: {ir.get('owner')}）："
            + "；".join(ir.get("pending_reasons", []))
        )

    lines.extend(
        [
            "",
            "## 说明",
            "",
            "- 本报告只使用脱敏 CSV/JSON 中的 method、route、owner、sample_id、elapsed_ms、http_status、business_ok、timed_out 与方案/授权元数据；不包含令牌、具体查询参数或业务数据。",
            "- 原始失败样本保留；不得用均值/P95/P99、预热、剔除失败或重跑覆盖原始失败。",
            "- 机器只校验授权文件的结构、独立性与时间边界，不能证明审批人身份；授权文件必须由独立审批人维护并受仓库权限/CODEOWNERS/CI 保护。",
        ]
    )
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="check.py",
        description="API-3S / 适用性能方案优先的后端接口延迟离线门禁（profile=api_latency）。",
    )
    p.add_argument("--root", required=True, help="包含 api-inventory.csv / api-samples.csv 的目录")
    p.add_argument("--json", action="store_true", help="stdout 仅输出 JSON 对象")
    p.add_argument(
        "--markdown",
        default=None,
        help="写出中文 Markdown 逐接口报告到指定路径；- 表示输出到 stdout（不能与 --json 同用）",
    )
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
