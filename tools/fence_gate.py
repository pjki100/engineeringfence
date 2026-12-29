#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Engineering Fence gate validator (Python standard library only).

Checks machine-judgeable facts in a delivery submission:
decision JSON, quality-gate report, acceptance contract, worker handoff,
decision log, lessons ledger, ownership table, evidence files and git head.

It never executes commands found in input files and never reads outside --root.
Exit codes:
  0  materials consistent and declared pass=true (eligible for human review only)
  1  gate rejected (contradiction, missing/placeholder/empty/stale evidence, etc.)
  2  input / usage / path-security error
  3  declared pass=false and materials are structurally consistent
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

GATE_LIST = "D1-D15"
S_IDS = ["S%d" % i for i in range(9)]
D_IDS = ["D%d" % i for i in range(1, 16)]
DELIVERABLES = ["RUN", "RESULT", "VISUAL", "DOC", "MODEL", "PACKAGE"]
REVIEW_PATHS = ["一致性", "完整性", "展示质量"]
DEFECT_LEVELS = {"BLOCKER", "MAJOR", "MINOR", "BLOCKED"}
DEFECT_STATUSES = {"open", "fixed", "verified", "closed"}
BASE_REQUIRED_CONTRACT_ROWS = {
    "BLOCKER", "MAJOR", "覆盖率", "构建 / 单测", "写集 / 事务 / 回读",
    "DELETE 白名单", "模拟标记", "脱敏", "硬约束 HC-01～HC-14", "feature map 覆盖",
}
REQUIRED_CONTRACT_ROWS = BASE_REQUIRED_CONTRACT_ROWS
ALLOWED_NA_BY_PROFILE = {
    "strict": set(),
    "generic": {"硬约束 HC-01～HC-14"},
    "no_database_frontend": {
        "写集 / 事务 / 回读", "DELETE 白名单", "模拟标记", "硬约束 HC-01～HC-14",
    },
}
NO_DB_SCOPE_RE = re.compile(r"无\s*数据库|无\s*DB|不连接数据库|不涉及数据库|不访问数据库", re.IGNORECASE)
LEDGER_HEADER = [
    "lesson_id", "date", "source", "defect", "root_cause", "fix_layer",
    "landing", "owner", "status", "verified_by", "evidence",
]
DECISION_LOG_HEADER = ["ts", "phase", "decision", "why", "evidence", "result"]
OWNERSHIP_HEADER = ["path_pattern", "owner", "kind", "notes"]

PLACEHOLDER_RE = re.compile(
    r"<[^>\n]+>|\{\{[^}]+\}\}|(?:^|\b)(?:TODO|TBD|FIXME)(?:\b|$)|待填|占位",
    re.IGNORECASE,
)
ISO_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SHA_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")
STAGE_RE = re.compile(r"^Stage\s*([0-5])$", re.IGNORECASE)
NA_TOKENS = {"不适用", "N/A", "n/a", "NA"}
NONE_TOKENS = {"无", "暂无", "没有"}
EMPTY_TOKENS = {"", "-", "—", "–", "略", "同上", "未命中", "通过", "是", "否"}
PATH_TOKEN_RE = re.compile(r"[A-Za-z0-9_.\-/\\]+\.(?:tsv|md|json|txt|log|png|jpg|jpeg|html)")


class InputError(Exception):
    def __init__(self, code: str, message: str, path: Optional[str] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.path = path


def has_placeholder(value: str) -> bool:
    return bool(PLACEHOLDER_RE.search(value or ""))


def normalize_rel_path(value: str) -> str:
    if not isinstance(value, str):
        raise InputError("E_INPUT", "路径必须为字符串")
    s = value.strip()
    if not s:
        raise InputError("E_INPUT", "路径为空")
    if any(ch in s for ch in ("\x00", "\n", "\r")):
        raise InputError("E_PATH_ESCAPE", "路径含非法字符: %r" % value)
    if s.startswith("\\\\") or s.startswith("//"):
        raise InputError("E_PATH_ESCAPE", "不允许 UNC/绝对路径: %s" % value)
    if re.match(r"^[A-Za-z]:", s):
        raise InputError("E_PATH_ESCAPE", "不允许盘符路径: %s" % value)
    s = s.replace("\\", "/")
    if s.startswith("/"):
        raise InputError("E_PATH_ESCAPE", "不允许绝对路径: %s" % value)
    parts: List[str] = []
    for part in s.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise InputError("E_PATH_ESCAPE", "路径越界（含 ..）: %s" % value)
        parts.append(part)
    if not parts:
        raise InputError("E_INPUT", "路径为空: %s" % value)
    return "/".join(parts)


def resolve_rel_inside(root: Path, rel: str) -> Path:
    norm = normalize_rel_path(rel)
    cand = (root / norm).resolve(strict=False)
    try:
        cand.relative_to(root)
    except ValueError:
        raise InputError("E_PATH_ESCAPE", "路径越界（解析后）: %s" % rel)
    return cand


def resolve_cli_path(root: Path, arg: str) -> Path:
    raw = Path(arg)
    if raw.is_absolute():
        cand = raw.resolve(strict=False)
        try:
            cand.relative_to(root)
        except ValueError:
            raise InputError("E_PATH_ESCAPE", "路径越界: %s" % arg)
        return cand
    return resolve_rel_inside(root, arg)


def read_text_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="replace")


def file_is_placeholder(path: Path) -> bool:
    try:
        data = path.read_bytes()
    except OSError:
        return False
    if not data.strip():
        return True
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    s = text.strip()
    if not s:
        return True
    if re.fullmatch(r"<[^>\n]+>", s):
        return True
    if re.fullmatch(r"(?:TODO|TBD|FIXME|待填|占位)[:：]?", s, re.IGNORECASE):
        return True
    return False


def parse_iso8601(value: str) -> Optional[datetime]:
    s = (value or "").strip()
    if has_placeholder(s) or not ISO_RE.match(s):
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt


def parse_flexible_dt(value: str) -> Optional[datetime]:
    s = (value or "").strip()
    if has_placeholder(s):
        return None
    if DATE_RE.match(s):
        try:
            return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return parse_iso8601(s)


def parse_sha(value: str) -> Optional[str]:
    s = (value or "").strip()
    if has_placeholder(s) or not SHA_RE.match(s):
        return None
    return s.lower()


def sha_match(a: Optional[str], b: Optional[str]) -> bool:
    if not a or not b:
        return False
    a = a.lower()
    b = b.lower()
    if a == b:
        return True
    if len(a) >= 7 and len(b) >= 7:
        return a.startswith(b) or b.startswith(a)
    return False


def parse_conclusion(value: str) -> Optional[bool]:
    s = (value or "").strip().strip("`").strip()
    if not s or has_placeholder(s):
        return None
    if s.startswith("不通过") or s.startswith("未通过") or s.upper().startswith("FAIL"):
        return False
    if s.startswith("命中") or s.upper().startswith("HIT"):
        return False
    if s.startswith("通过") or s.startswith("未命中") or s.upper().startswith("PASS"):
        return True
    return None


def parse_verdict(value: str) -> Optional[str]:
    s = (value or "").strip().strip("`").strip()
    if not s or has_placeholder(s):
        return None
    if s.startswith("不通过") or s.startswith("未通过") or s.upper().startswith("FAIL"):
        return "fail"
    if s.startswith("通过") or s.upper().startswith("PASS"):
        return "pass"
    if s.upper().startswith("BLOCKED"):
        return "blocked"
    if s.upper() in {"N/A", "NA"} or s.startswith("不适用"):
        return "na"
    if s.upper().startswith("NOT_RUN") or s.upper().startswith("SKIP"):
        return "not_run"
    if s.startswith("是") or s.startswith("否"):
        return "ambiguous"
    return None


def parse_int_cell(value: str) -> Optional[int]:
    s = (value or "").strip().strip("`").strip()
    if not s or has_placeholder(s):
        return None
    s = re.sub(r"^(?:≤|<=|≥|>=|=|约)\s*", "", s)
    m = re.fullmatch(r"(\d+)(?:\s*(?:个|条|项))?", s)
    if m:
        return int(m.group(1))
    m = re.match(r"^(\d+)(?!\d)", s)
    if m and not re.search(r"\d", s[m.end():]):
        return int(m.group(1))
    return None


NEGATIVE_ACTUAL_WORDS = (
    "未达", "未到", "低于", "不足", "失败", "不通过", "未通过", "缺失",
    "未取证", "BLOCKED", "超阈值", "有假阳性", "存在假阳性", "有假阴性", "存在假阴性",
)


def parse_percent_value(value: str) -> Optional[float]:
    s = (value or "").replace("％", "%")
    if any(w in s for w in NEGATIVE_ACTUAL_WORDS):
        return None
    matches = re.findall(r"(\d+(?:\.\d+)?)\s*%", s)
    if len(matches) != 1:
        return None
    try:
        return float(matches[0])
    except ValueError:
        return None


def parse_fraction_value(value: str) -> Optional[Tuple[int, int]]:
    s = value or ""
    if any(w in s for w in NEGATIVE_ACTUAL_WORDS):
        return None
    matches = re.findall(r"(\d+)\s*/\s*(\d+)", s)
    if len(matches) != 1:
        return None
    return int(matches[0][0]), int(matches[0][1])


def parse_stage(value: str) -> Optional[str]:
    s = (value or "").strip().strip("`").strip()
    if not s or has_placeholder(s):
        return None
    m = STAGE_RE.match(s)
    if not m:
        return None
    return "Stage %s" % m.group(1)


def normalize_scope_text(value: Optional[str]) -> str:
    s = (value or "").strip().strip("`").strip()
    return re.sub(r"\s+", " ", s)


def has_no_db_scope(value: Optional[str]) -> bool:
    return bool(NO_DB_SCOPE_RE.search(value or ""))


def parse_gate_conclusion(value: str) -> Optional[Dict[str, Any]]:
    s = (value or "").strip()
    if not s or has_placeholder(s):
        return None
    m_pass = re.search(r"pass\s*=\s*(true|false)", s, re.IGNORECASE)
    m_b = re.search(r"BLOCKER\s*=\s*(\d+)", s, re.IGNORECASE)
    m_m = re.search(r"MAJOR\s*=\s*(\d+)", s, re.IGNORECASE)
    m_bl = re.search(r"BLOCKED\s*=\s*(\d+)", s, re.IGNORECASE)
    if not (m_pass and m_b and m_m and m_bl):
        return None
    return {
        "pass": m_pass.group(1).lower() == "true",
        "blocker_count": int(m_b.group(1)),
        "major_count": int(m_m.group(1)),
        "blocked_count": int(m_bl.group(1)),
    }


def split_sections(text: str) -> List[Tuple[str, List[str]]]:
    sections: List[Tuple[str, List[str]]] = []
    heading = "_preamble"
    lines: List[str] = []
    for line in text.splitlines():
        if re.match(r"^##\s+", line):
            sections.append((heading, lines))
            heading = line.strip()
            lines = []
        else:
            lines.append(line)
    sections.append((heading, lines))
    return sections


def find_section(sections: Sequence[Tuple[str, List[str]]], *keywords: str) -> Tuple[Optional[str], Optional[List[str]]]:
    for heading, lines in sections:
        if all(k in heading for k in keywords):
            return heading, lines
    return None, None


def parse_md_tables(lines: Sequence[str]) -> List[List[List[str]]]:
    tables: List[List[List[str]]] = []
    cur: List[str] = []
    for line in lines:
        if line.strip().startswith("|"):
            cur.append(line.strip())
        else:
            if cur:
                tables.append(cur)
                cur = []
    if cur:
        tables.append(cur)
    out: List[List[List[str]]] = []
    for tbl in tables:
        rows: List[List[str]] = []
        for line in tbl:
            raw = line.strip()
            if raw.startswith("|"):
                raw = raw[1:]
            if raw.endswith("|"):
                raw = raw[:-1]
            cells = [c.strip() for c in raw.split("|")]
            if cells and all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c != ""):
                continue
            rows.append(cells)
        if rows:
            out.append(rows)
    return out


def find_table(tables: Sequence[List[List[str]]], pred) -> Tuple[Optional[List[str]], Optional[List[List[str]]]]:
    for rows in tables:
        if not rows:
            continue
        header = rows[0]
        if pred(header):
            return header, rows[1:]
    return None, None


def norm_key(s: str) -> str:
    return re.sub(r"\s+", "", (s or "").strip().strip("`"))


def table_to_kv(rows: Sequence[Sequence[str]]) -> Dict[str, str]:
    d: Dict[str, str] = {}
    for row in rows:
        if not row:
            continue
        key = (row[0] or "").strip().strip("`").strip()
        val = (row[1] or "").strip() if len(row) > 1 else ""
        if key:
            d[key] = val
    return d


def kv_get(d: Dict[str, str], *names: str) -> Optional[str]:
    nd = {norm_key(k): v for k, v in d.items()}
    for n in names:
        if norm_key(n) in nd:
            return nd[norm_key(n)]
    for k, v in nd.items():
        for n in names:
            if norm_key(n) in k:
                return v
    return None


def extract_code_block(lines: Sequence[str]) -> List[str]:
    in_block = False
    buf: List[str] = []
    for line in lines:
        if line.strip().startswith("```"):
            if in_block:
                break
            in_block = True
            continue
        if in_block:
            buf.append(line)
    return buf


def extract_path_token(value: str, suffix: Optional[str] = None) -> Optional[str]:
    s = (value or "").strip().strip("`").strip()
    if not s or has_placeholder(s):
        return None
    if not re.search(r"\s", s) and ("/" in s or "." in s):
        if suffix is None or s.lower().endswith(suffix.lower()):
            return s
    for m in PATH_TOKEN_RE.finditer(s):
        tok = m.group(0)
        if suffix is None or tok.lower().endswith(suffix.lower()):
            return tok
    return None


def glob_to_regex(pattern: str) -> re.Pattern:
    p = pattern.replace("\\", "/")
    i = 0
    out = ["^"]
    while i < len(p):
        c = p[i]
        if c == "*":
            if i + 1 < len(p) and p[i + 1] == "*":
                if i + 2 < len(p) and p[i + 2] == "/":
                    out.append("(?:.*/)?")
                    i += 3
                    continue
                out.append(".*")
                i += 2
                continue
            out.append("[^/]*")
            i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(c))
            i += 1
    out.append("$")
    return re.compile("".join(out))


def run_git(root: Path, args: Sequence[str]) -> Optional[subprocess.CompletedProcess]:
    try:
        return subprocess.run(
            ["git", "-C", str(root), "-c", "core.quotepath=false"] + list(args),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def git_rev_parse(root: Path, ref: str) -> Optional[str]:
    p = run_git(root, ["rev-parse", "--verify", ref])
    if p is None or p.returncode != 0:
        return None
    out = p.stdout.strip().splitlines()
    return out[0].strip() if out else None


def git_commit_exists(root: Path, sha: str) -> bool:
    p = run_git(root, ["rev-parse", "--verify", "%s^{commit}" % sha])
    return p is not None and p.returncode == 0


def git_commit_time(root: Path, sha: str) -> Optional[datetime]:
    p = run_git(root, ["show", "-s", "--format=%cI", sha])
    if p is None or p.returncode != 0:
        return None
    return parse_iso8601(p.stdout.strip())


def git_tracked_at_head(root: Path, head: str, rel: str) -> Optional[bool]:
    p = run_git(root, ["ls-tree", "-r", "--name-only", head, "--", rel])
    if p is None or p.returncode != 0:
        return None
    return bool(p.stdout.strip())


def git_diff_names(root: Path, baseline: str, head: str) -> Optional[List[str]]:
    p = run_git(root, ["diff", "--name-only", "--no-renames", "%s..%s" % (baseline, head)])
    if p is None or p.returncode != 0:
        return None
    return [line.strip() for line in p.stdout.splitlines() if line.strip()]


class Validator:
    def __init__(self, root: Path, args: argparse.Namespace):
        self.root = root
        self.args = args
        self.errors: List[Dict[str, str]] = []
        self._error_keys = set()
        self.warnings: List[str] = []
        self._warning_keys = set()
        self.checked: Dict[str, Any] = {}
        self.decision: Dict[str, Any] = {}
        self.decision_path: Optional[Path] = None
        self.report_path: Optional[Path] = None
        self.contract_path: Optional[Path] = None
        self.handoff_path: Optional[Path] = None
        self.decision_log_path: Optional[Path] = None
        self.ledger_path: Optional[Path] = None
        self.ownership_path: Optional[Path] = None
        self.expected_head: Optional[str] = None
        self.head_source: Optional[str] = None
        self.git_repo = False
        self.actual_head: Optional[str] = None
        self.review_stage: str = "acceptance"
        self.trust_stage: Optional[str] = None
        self.report_owner: Optional[str] = None
        self.report_baseline_head: Optional[str] = None
        self.report_delivery_head: Optional[str] = None
        self.report_reviewer: Optional[str] = None
        self.report_time: Optional[datetime] = None
        self.contract_time: Optional[datetime] = None
        self.handoff_time: Optional[datetime] = None
        self.decision_time: Optional[datetime] = None
        self.defect_counts: Dict[str, int] = {"BLOCKER": 0, "MAJOR": 0, "MINOR": 0, "BLOCKED": 0}
        self.defect_rows = 0
        self.resolved_rows = 0
        self.changed_files: List[str] = []
        self.gate_artifact_files: List[str] = []
        self.ledger_rows = 0
        self.ownership_rows = 0
        self.evidence_resolved: List[Tuple[str, Path]] = []
        self.report_ledger_ref: Optional[str] = None
        self.report_feature_map_ref: Optional[str] = None
        self.report_hc_ref: Optional[str] = None
        self.report_eval_ref: Optional[str] = None
        self.report_gardener_ref: Optional[str] = None
        self.report_s_fail = False
        self.report_d_fail = False
        self.report_contract_fail = False
        self.report_deliverable_missing = False
        self.report_review_fail = False
        self.report_review_round_fail = False
        self.report_blocked_count = 0
        self.report_pass: Optional[bool] = None
        self.report_counts: Dict[str, Optional[int]] = {}
        self.report_review_stage: Optional[str] = None
        self.report_trust_stage: Optional[str] = None
        self.report_contract_ref: Optional[str] = None
        self.report_scope: Optional[Tuple[str, str]] = None
        self.handoff_scope: Optional[Tuple[str, str]] = None
        self.handoff_owner: Optional[str] = None
        self.handoff_baseline_head: Optional[str] = None
        self.handoff_delivery_head: Optional[str] = None
        self.handoff_review_stage: Optional[str] = None
        self.handoff_gate: Optional[Dict[str, Any]] = None
        self.handoff_decision_log_ref: Optional[str] = None
        self.contract_owner: Optional[str] = None
        self.contract_reviewer: Optional[str] = None
        self.contract_baseline_head: Optional[str] = None
        self.contract_scope: Optional[Tuple[str, str]] = None
        self.contract_auth: Dict[str, str] = {}
        self.contract_auth_present = False
        self.contract_out_of_scope: List[Tuple[str, str, str]] = []
        self.blocked_non_required: List[Tuple[str, str, str]] = []
        self.defect_rule_counts: Dict[str, int] = {}
        self.decision_review_stage: Optional[str] = None
        self.decision_trust_stage: Optional[str] = None
        self.decision_eval_paths: List[str] = []
        self.decision_evidence_paths: List[str] = []
        self.decision_hard_constraints_green: Optional[bool] = None
        self.applicability_declared = False
        self.applicability_profile = "strict"
        self.applicability_scope: Optional[str] = None
        self.applicability_na: Dict[str, str] = {}
        self.contract_applicability_present = False
        self.contract_applicability_profile: Optional[str] = None
        self.contract_applicability_scope: Optional[str] = None
        self.contract_applicability_na: Dict[str, str] = {}

    def err(self, code: str, message: str, path: Optional[str] = None) -> None:
        key = (code, message, path or "")
        if key in self._error_keys:
            return
        self._error_keys.add(key)
        item = {"code": code, "message": message}
        if path:
            item["path"] = path
        self.errors.append(item)

    def warn(self, message: str) -> None:
        if message in self._warning_keys:
            return
        self._warning_keys.add(message)
        self.warnings.append(message)

    def require_text(
        self,
        value: Optional[str],
        field: str,
        path: Optional[str] = None,
        *,
        allow_na: bool = False,
        allow_none: bool = False,
        code: str = "E_BLANK",
    ) -> Optional[str]:
        s = (value or "").strip().strip("`").strip()
        if not s:
            self.err(code, "缺少必填内容: %s" % field, path)
            return None
        if has_placeholder(s):
            self.err("E_PLACEHOLDER", "仍为占位内容: %s = %r" % (field, s), path)
            return None
        if s in EMPTY_TOKENS:
            self.err(code, "内容为空/无效: %s = %r" % (field, s), path)
            return None
        if s in NA_TOKENS and not allow_na:
            self.err(code, "不允许填不适用: %s" % field, path)
            return None
        if s in NONE_TOKENS and not allow_none:
            self.err(code, "不允许填无: %s" % field, path)
            return None
        return s

    def require_sha(self, value: Optional[str], field: str, path: Optional[str] = None) -> Optional[str]:
        s = (value or "").strip().strip("`").strip()
        if not s:
            self.err("E_BLANK", "缺少必填内容: %s" % field, path)
            return None
        if has_placeholder(s):
            self.err("E_PLACEHOLDER", "仍为占位内容: %s = %r" % (field, s), path)
            return None
        sha = parse_sha(s)
        if not sha:
            self.err("E_SCHEMA", "不是有效 commit SHA: %s = %r" % (field, s), path)
            return None
        return sha

    def require_time(self, value: Optional[str], field: str, path: Optional[str] = None) -> Optional[datetime]:
        s = (value or "").strip().strip("`").strip()
        if not s:
            self.err("E_BLANK", "缺少必填时间: %s" % field, path)
            return None
        if has_placeholder(s):
            self.err("E_PLACEHOLDER", "仍为占位时间: %s = %r" % (field, s), path)
            return None
        dt = parse_iso8601(s)
        if dt is None:
            self.err("E_SCHEMA", "不是带时区的 ISO8601 时间: %s = %r" % (field, s), path)
            return None
        return dt

    def resolve_json_path(self, rel: Optional[str], field: str, path: Optional[str] = None) -> Optional[Path]:
        if rel is None:
            return None
        s = (rel or "").strip().strip("`").strip()
        if not s:
            self.err("E_BLANK", "缺少路径: %s" % field, path)
            return None
        if has_placeholder(s):
            self.err("E_PLACEHOLDER", "路径仍为占位: %s = %r" % (field, s), path)
            return None
        try:
            return resolve_rel_inside(self.root, s)
        except InputError:
            raise

    def check_evidence_path(self, rel: str, label: str) -> Optional[Path]:
        s = (rel or "").strip()
        if not s:
            self.err("E_EVIDENCE_MISSING", "证据路径为空: %s" % label)
            return None
        if has_placeholder(s):
            self.err("E_EVIDENCE_PLACEHOLDER", "证据路径仍为占位: %s" % s, s)
            return None
        try:
            resolved = resolve_rel_inside(self.root, s)
        except InputError:
            raise
        norm = normalize_rel_path(s)
        if norm.startswith("templates/") or norm.startswith("examples/"):
            self.err("E_EVIDENCE_TEMPLATE", "不能把模板/示例当作生产证据: %s" % s, s)
            return resolved
        if self.decision_path is not None and resolved == self.decision_path:
            self.err("E_EVIDENCE_MISSING", "decision JSON 自身不能作为证据: %s" % s, s)
            return resolved
        if not resolved.exists():
            self.err("E_EVIDENCE_MISSING", "证据路径不存在: %s" % s, s)
            return resolved
        if resolved.is_file():
            if resolved.stat().st_size == 0:
                self.err("E_EVIDENCE_EMPTY", "证据文件为空: %s" % s, s)
            elif file_is_placeholder(resolved):
                self.err("E_EVIDENCE_PLACEHOLDER", "证据文件仍是占位/空白: %s" % s, s)
        elif resolved.is_dir():
            files = []
            for dirpath, dirnames, filenames in os.walk(resolved, followlinks=False):
                dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__")]
                for fn in filenames:
                    fp = Path(dirpath) / fn
                    try:
                        fp.resolve(strict=False).relative_to(self.root)
                    except ValueError:
                        raise InputError("E_PATH_ESCAPE", "证据目录含越界符号链接: %s" % fp)
                    if fn.startswith("."):
                        continue
                    files.append(fp)
            if not files:
                self.err("E_EVIDENCE_EMPTY", "证据目录为空: %s" % s, s)
            else:
                for fp in files:
                    try:
                        size = fp.stat().st_size
                    except OSError:
                        self.err("E_EVIDENCE_MISSING", "证据文件不可读: %s" % fp, s)
                        continue
                    if size == 0:
                        self.err("E_EVIDENCE_EMPTY", "证据目录含空文件: %s" % fp.relative_to(self.root).as_posix(), s)
                    elif file_is_placeholder(fp):
                        self.err("E_EVIDENCE_PLACEHOLDER", "证据目录含占位文件: %s" % fp.relative_to(self.root).as_posix(), s)
        else:
            self.err("E_EVIDENCE_MISSING", "证据路径不是普通文件/目录: %s" % s, s)
        return resolved

    def resolve_evidence_path(self, tok: str) -> Path:
        p = resolve_rel_inside(self.root, tok)
        if p.exists():
            return p
        if self.decision_path is not None:
            try:
                p2 = (self.decision_path.parent / normalize_rel_path(tok)).resolve(strict=False)
                p2.relative_to(self.root)
                if p2.exists():
                    return p2
            except (InputError, ValueError):
                pass
        return p

    def required_contract_rows(self) -> set:
        allowed = ALLOWED_NA_BY_PROFILE.get(self.applicability_profile, set())
        declared = set(self.applicability_na) & allowed
        return set(BASE_REQUIRED_CONTRACT_ROWS) - declared

    def _parse_decision_applicability(self, data: Dict[str, Any], dpath: str) -> None:
        if "applicability" not in data:
            return
        self.applicability_declared = True
        app = data.get("applicability")
        if not isinstance(app, dict):
            self.err("E_APPLICABILITY", "decision.applicability 必须是对象", dpath)
            return
        unknown = set(app.keys()) - {"profile", "scope", "na_items"}
        if unknown:
            self.err("E_APPLICABILITY", "decision.applicability 含未知字段: %s" % ", ".join(sorted(unknown)), dpath)
        profile_raw = self.require_text(app.get("profile"), "decision.applicability.profile", dpath, code="E_APPLICABILITY")
        if profile_raw is None:
            return
        profile = profile_raw.strip().lower()
        if profile not in ALLOWED_NA_BY_PROFILE:
            self.err("E_APPLICABILITY", "decision.applicability.profile 只允许 %s，实际为 %r" % ("/".join(sorted(ALLOWED_NA_BY_PROFILE)), profile_raw), dpath)
            return
        self.applicability_profile = profile
        scope = self.require_text(app.get("scope"), "decision.applicability.scope", dpath, code="E_APPLICABILITY")
        if scope is not None:
            self.applicability_scope = scope
            if profile == "no_database_frontend" and not has_no_db_scope(scope):
                self.err("E_APPLICABILITY", "no_database_frontend 的 applicability.scope 必须明确说明无数据库/无 DB 范围", dpath)
        na_items = app.get("na_items")
        if not isinstance(na_items, list):
            self.err("E_APPLICABILITY", "decision.applicability.na_items 必须是数组", dpath)
            return
        allowed = ALLOWED_NA_BY_PROFILE[profile]
        if profile == "strict" and na_items:
            self.err("E_APPLICABILITY", "strict 模式不允许声明不适用项（na_items 必须为空）", dpath)
        if profile != "strict" and not na_items:
            self.err("E_APPLICABILITY", "%s 模式必须至少声明 1 个不适用项" % profile, dpath)
        for i, item in enumerate(na_items):
            if not isinstance(item, dict):
                self.err("E_APPLICABILITY", "decision.applicability.na_items[%d] 必须是对象" % i, dpath)
                continue
            unknown_item = set(item.keys()) - {"item", "reason"}
            if unknown_item:
                self.err("E_APPLICABILITY", "decision.applicability.na_items[%d] 含未知字段: %s" % (i, ", ".join(sorted(unknown_item))), dpath)
            name = self.require_text(item.get("item"), "decision.applicability.na_items[%d].item" % i, dpath, code="E_APPLICABILITY")
            reason = self.require_text(item.get("reason"), "decision.applicability.na_items[%d].reason" % i, dpath, code="E_APPLICABILITY")
            if name is None:
                continue
            if name not in allowed:
                self.err("E_APPLICABILITY", "%s 模式不允许将 %r 声明为 N/A（允许: %s）" % (profile, name, ", ".join(sorted(allowed)) or "无"), dpath)
                continue
            if name in self.applicability_na:
                self.err("E_APPLICABILITY", "decision.applicability.na_items 重复项: %s" % name, dpath)
                continue
            if reason is not None:
                self.applicability_na[name] = reason
        if profile == "no_database_frontend":
            db_domain = {"写集 / 事务 / 回读", "DELETE 白名单", "模拟标记"}
            if not (set(self.applicability_na) & db_domain):
                self.err("E_APPLICABILITY", "no_database_frontend 至少需声明一个无数据库领域项（写集/事务/回读、DELETE 白名单、模拟标记）为 N/A", dpath)

    def validate_decision(self) -> None:
        if not self.args.decision:
            raise InputError("E_INPUT", "缺少 --decision")
        self.decision_path = resolve_cli_path(self.root, self.args.decision)
        if not self.decision_path.is_file():
            raise InputError("E_INPUT", "decision 文件不存在: %s" % self.decision_path, str(self.decision_path))
        try:
            raw = self.decision_path.read_text(encoding="utf-8-sig")
            data = json.loads(raw)
        except Exception as exc:
            raise InputError("E_INPUT", "decision JSON 解析失败: %s" % exc, str(self.decision_path))
        if not isinstance(data, dict):
            raise InputError("E_INPUT", "decision JSON 顶层必须是对象", str(self.decision_path))
        self.decision = data
        dpath = str(self.decision_path.relative_to(self.root).as_posix())
        self.checked["decision"] = dpath

        required = [
            "pass", "gate_list", "blocker_count", "major_count", "minor_count",
            "blocked_count", "evidence_paths", "timestamp", "head", "lane",
            "slice", "contract", "reviewer",
        ]
        for key in required:
            if key not in data:
                self.err("E_SCHEMA", "decision 缺少字段: %s" % key, dpath)

        if "pass" in data and not isinstance(data.get("pass"), bool):
            self.err("E_SCHEMA", "decision.pass 必须是布尔值", dpath)
        if data.get("gate_list") != GATE_LIST:
            self.err("E_GATE_LIST", "gate_list 必须为 %s，实际为 %r" % (GATE_LIST, data.get("gate_list")), dpath)

        for key in ("blocker_count", "major_count", "minor_count", "blocked_count"):
            val = data.get(key)
            if type(val) is not int or val < 0:
                self.err("E_SCHEMA", "decision.%s 必须是非负整数" % key, dpath)

        self.decision_time = self.require_time(data.get("timestamp"), "decision.timestamp", dpath)
        decision_head = self.require_sha(data.get("head"), "decision.head", dpath)
        self.decision_lane = self.require_text(data.get("lane"), "decision.lane", dpath)
        self.decision_slice = self.require_text(data.get("slice"), "decision.slice", dpath)
        self.decision_reviewer = self.require_text(data.get("reviewer"), "decision.reviewer", dpath)
        self.decision_contract_ref = self.require_text(data.get("contract"), "decision.contract", dpath)

        self._parse_decision_applicability(data, dpath)

        if "review_stage" in data:
            rs = self.require_text(data.get("review_stage"), "decision.review_stage", dpath)
            if rs is not None:
                rs_norm = rs.strip().lower()
                if rs_norm not in ("handoff", "acceptance"):
                    self.err("E_SCHEMA", "decision.review_stage 必须是 handoff 或 acceptance，实际为 %r" % rs, dpath)
                else:
                    self.decision_review_stage = rs_norm

        if "trust_stage" in data:
            ts = self.require_text(data.get("trust_stage"), "decision.trust_stage", dpath)
            if ts is not None:
                stage = parse_stage(ts)
                if stage is None:
                    self.err("E_STAGE", "decision.trust_stage 必须是 Stage 0–5，实际为 %r" % ts, dpath)
                else:
                    self.decision_trust_stage = stage

        if "hard_constraints_green" in data:
            hc = data.get("hard_constraints_green")
            if not isinstance(hc, bool):
                self.err("E_SCHEMA", "decision.hard_constraints_green 必须是布尔值", dpath)
            else:
                self.decision_hard_constraints_green = hc
        if data.get("pass") is True and "硬约束 HC-01～HC-14" not in self.applicability_na:
            if self.decision_hard_constraints_green is not True:
                self.err("E_HARD_CONSTRAINTS", "pass=true 时 hard_constraints_green 必须为 true（HC-01～HC-14 全绿）", dpath)

        ev = data.get("evidence_paths")
        if not isinstance(ev, list) or not ev:
            self.err("E_EVIDENCE_MISSING", "decision.evidence_paths 必须是非空数组", dpath)
        else:
            for i, item in enumerate(ev):
                if not isinstance(item, str) or not item.strip():
                    self.err("E_EVIDENCE_MISSING", "decision.evidence_paths[%d] 必须是非空字符串" % i, dpath)
                    continue
                self.decision_evidence_paths.append(item)
                resolved = self.check_evidence_path(item, "evidence_paths[%d]" % i)
                if resolved is not None:
                    self.evidence_resolved.append((item, resolved))

        ep = data.get("eval_paths")
        if ep is not None:
            if not isinstance(ep, list):
                self.err("E_SCHEMA", "decision.eval_paths 必须是数组", dpath)
            else:
                for i, item in enumerate(ep):
                    if not isinstance(item, str) or not item.strip():
                        self.err("E_SCHEMA", "decision.eval_paths[%d] 必须是非空字符串" % i, dpath)
                        continue
                    if has_placeholder(item):
                        self.err("E_PLACEHOLDER", "eval_paths 仍为占位: %s" % item, dpath)
                        continue
                    resolved = resolve_rel_inside(self.root, item)
                    norm = normalize_rel_path(item)
                    if norm.startswith("templates/") or norm.startswith("examples/"):
                        self.err("E_EVIDENCE_TEMPLATE", "eval 路径不能指向模板/示例: %s" % item, dpath)
                        continue
                    if not resolved.exists():
                        self.err("E_EVIDENCE_MISSING", "eval 路径不存在: %s" % item, dpath)
                    elif resolved.is_file() and (resolved.stat().st_size == 0 or file_is_placeholder(resolved)):
                        self.err("E_EVIDENCE_EMPTY", "eval 文件为空/占位: %s" % item, dpath)
                    self.decision_eval_paths.append(item)

        if "notes" in data and not isinstance(data.get("notes"), str):
            self.err("E_SCHEMA", "decision.notes 必须是字符串", dpath)

        # head resolution: decision.head is the tested subject head; git HEAD may be a later report/evidence commit.
        self.git_repo = (self.root / ".git").exists()
        self.actual_head = git_rev_parse(self.root, "HEAD") if self.git_repo else None
        self.decision_head = decision_head
        if self.args.expected_head:
            exp = parse_sha(self.args.expected_head)
            if not exp:
                raise InputError("E_INPUT", "--expected-head 不是有效 SHA: %r" % self.args.expected_head)
            self.expected_head = exp
            self.head_source = "--expected-head"
            if decision_head and not sha_match(decision_head, exp):
                self.err("E_HEAD_MISMATCH", "decision.head 与 --expected-head 不一致: %s vs %s" % (decision_head, exp), dpath)
        elif self.git_repo:
            if not self.actual_head:
                raise InputError("E_INPUT", "无法读取 git HEAD；请提供 --expected-head")
            self.expected_head = decision_head
            self.head_source = "decision.head (git)"
        else:
            raise InputError("E_INPUT", "无法核对 head：请提供 --expected-head 或在 git 仓库内运行")

        if self.decision_contract_ref:
            try:
                self.contract_path = resolve_rel_inside(self.root, self.decision_contract_ref)
            except InputError:
                raise
            self.checked["contract"] = self.contract_path.relative_to(self.root).as_posix()

        self.checked["expected_head"] = self.expected_head
        self.checked["head_source"] = self.head_source
        self.checked["git_checks"] = False

    def validate_report(self) -> None:
        if self.decision_path is None:
            return
        self.report_path = self.decision_path.parent / "QUALITY_GATE_REPORT.md"
        rpath = self.report_path.relative_to(self.root).as_posix()
        self.checked["report"] = rpath
        if not self.report_path.is_file():
            self.err("E_MISSING", "缺少门控报告: %s" % rpath, rpath)
            return
        text = read_text_file(self.report_path)
        if not text.strip():
            self.err("E_BLANK", "门控报告为空: %s" % rpath, rpath)
            return
        if file_is_placeholder(self.report_path):
            self.err("E_PLACEHOLDER", "门控报告仍是占位模板: %s" % rpath, rpath)
        sections = split_sections(text)

        # 1. basic info
        _, lines = find_section(sections, "基本信息")
        if lines is None:
            self.err("E_REPORT_SECTION", "报告缺少「基本信息」章节", rpath)
        else:
            tables = parse_md_tables(lines)
            header, rows = find_table(tables, lambda h: len(h) >= 2 and (any("字段" in c for c in h) or len(h) == 2))
            if rows is None:
                self.err("E_REPORT_SECTION", "报告「基本信息」缺少表格", rpath)
            else:
                kv = table_to_kv(rows)
                ls = self.require_text(kv_get(kv, "lane / slice", "lane/slice"), "报告 lane / slice", rpath)
                if ls:
                    parts = re.split(r"\s*/\s*", ls, maxsplit=1)
                    if len(parts) != 2:
                        self.err("E_SCOPE_MISMATCH", "报告 lane / slice 格式应为 lane / slice: %r" % ls, rpath)
                    else:
                        self.report_scope = (parts[0].strip().strip("`").strip(), parts[1].strip().strip("`").strip())
                        if self.decision_lane and self.decision_slice and self.report_scope != (self.decision_lane, self.decision_slice):
                            self.err("E_SCOPE_MISMATCH", "报告 lane/slice 与 decision 不一致: %r vs %r" % (self.report_scope, (self.decision_lane, self.decision_slice)), rpath)
                self.report_owner = self.require_text(kv_get(kv, "owner"), "报告 owner", rpath)
                self.report_baseline_head = self.require_sha(kv_get(kv, "基线 head"), "报告 基线 head", rpath)
                self.report_delivery_head = self.require_sha(kv_get(kv, "交付 head"), "报告 交付 head", rpath)
                self.require_text(kv_get(kv, "分支 / worktree", "分支/worktree"), "报告 分支 / worktree", rpath, allow_na=True, allow_none=True)
                self.require_text(kv_get(kv, "构建指纹"), "报告 构建指纹", rpath, allow_na=True, allow_none=True)
                self.report_contract_ref = self.require_text(kv_get(kv, "验收合同"), "报告 验收合同", rpath)
                self.report_reviewer = self.require_text(kv_get(kv, "审核者"), "报告 审核者", rpath)
                stage_raw = self.require_text(kv_get(kv, "信任阶梯阶段"), "报告 信任阶梯阶段", rpath)
                if stage_raw:
                    stage = parse_stage(stage_raw)
                    if stage is None:
                        self.err("E_STAGE", "报告 信任阶梯阶段 必须是 Stage 0–5，实际为 %r" % stage_raw, rpath)
                    else:
                        self.report_trust_stage = stage
                self.report_time = self.require_time(kv_get(kv, "时间"), "报告 时间", rpath)

                if self.report_delivery_head and self.decision_head and not sha_match(self.report_delivery_head, self.decision_head):
                    self.err("E_HEAD_MISMATCH", "报告 交付 head 与 decision.head 不一致: %s vs %s" % (self.report_delivery_head, self.decision_head), rpath)
                if self.report_contract_ref and self.contract_path is not None:
                    try:
                        ref_path = resolve_rel_inside(self.root, self.report_contract_ref)
                        if ref_path != self.contract_path:
                            self.err("E_SCOPE_MISMATCH", "报告 验收合同路径与 decision.contract 不一致: %s vs %s" % (self.report_contract_ref, self.decision_contract_ref), rpath)
                    except InputError:
                        raise
                if self.report_reviewer and self.decision_reviewer and self.report_reviewer.strip().lower() != self.decision_reviewer.strip().lower():
                    self.err("E_SCOPE_MISMATCH", "报告 审核者 与 decision.reviewer 不一致: %r vs %r" % (self.report_reviewer, self.decision_reviewer), rpath)
                if self.report_reviewer and self.report_owner and self.report_reviewer.strip().lower() == self.report_owner.strip().lower():
                    self.err("E_REVIEWER_INDEPENDENCE", "审核者不得与 owner 相同（实现与审核分离）: %r" % self.report_reviewer, rpath)
                if self.report_trust_stage and self.decision_trust_stage and self.report_trust_stage != self.decision_trust_stage:
                    self.err("E_STAGE", "报告 信任阶梯阶段 与 decision.trust_stage 不一致: %s vs %s" % (self.report_trust_stage, self.decision_trust_stage), rpath)
                self.trust_stage = self.decision_trust_stage or self.report_trust_stage

        # 2. S0-S8
        _, lines = find_section(sections, "S0", "S8")
        if lines is None:
            _, lines = find_section(sections, "第一道闸")
        if lines is None:
            self.err("E_REPORT_SECTION", "报告缺少 S0–S8 章节", rpath)
        else:
            self._validate_gate_table(lines, S_IDS, "S", rpath)

        # 3. D1-D15
        _, lines = find_section(sections, "D1", "D15")
        if lines is None:
            _, lines = find_section(sections, "第二道闸")
        if lines is None:
            self.err("E_REPORT_SECTION", "报告缺少 D1–D15 章节", rpath)
        else:
            self._validate_gate_table(lines, D_IDS, "D", rpath)

        # 4. acceptance contract comparison
        _, lines = find_section(sections, "验收合同对照")
        if lines is None:
            self.err("E_REPORT_SECTION", "报告缺少「验收合同对照」章节", rpath)
        else:
            self._validate_contract_comparison(lines, rpath)

        # 5. deliverables
        _, lines = find_section(sections, "交付物清单")
        if lines is None:
            self.err("E_REPORT_SECTION", "报告缺少「交付物清单」章节", rpath)
        else:
            self._validate_deliverables(lines, rpath)

        # 6. three review paths
        _, lines = find_section(sections, "三路审查")
        if lines is None:
            self.err("E_REPORT_SECTION", "报告缺少「三路审查」章节", rpath)
        else:
            self._validate_review_paths(lines, rpath)

        # 7. defects and review rounds
        _, lines = find_section(sections, "问题清单")
        if lines is None:
            self.err("E_REPORT_SECTION", "报告缺少「问题清单」章节", rpath)
        else:
            self._validate_defects(lines, rpath)

        # 7.1 hard constraints and solidification
        _, lines = find_section(sections, "硬约束与固化")
        if lines is None:
            self.err("E_REPORT_SECTION", "报告缺少「硬约束与固化」章节", rpath)
        else:
            self._validate_hard_constraints(lines, rpath)

        # 8. gate conclusion
        _, lines = find_section(sections, "门控结论")
        if lines is None:
            self.err("E_REPORT_SECTION", "报告缺少「门控结论」章节", rpath)
        else:
            self._validate_gate_conclusion(lines, rpath)

        # review stage resolution
        if self.decision_review_stage and self.report_review_stage and self.decision_review_stage != self.report_review_stage:
            self.err("E_REVIEW_STAGE", "decision.review_stage 与报告 §8 不一致: %s vs %s" % (self.decision_review_stage, self.report_review_stage), rpath)
        if self.decision_review_stage:
            self.review_stage = self.decision_review_stage
        elif self.report_review_stage:
            self.review_stage = self.report_review_stage
            self.warn("decision.review_stage 缺失，按报告 §8 的 %s 处理" % self.review_stage)
        else:
            self.review_stage = "acceptance"
            self.warn("decision.review_stage 与报告 §8 均缺失，按更严格的 acceptance 处理")

        # cross checks after all report parts
        pass_decl = self.decision.get("pass") is True
        if pass_decl:
            if self.report_s_fail or self.report_d_fail:
                self.err("E_CONCLUSION_FAIL", "pass=true 但 S0–S8 或 D1–D15 存在「不通过」", rpath)
            if self.report_contract_fail:
                self.err("E_CONTRACT_ROW", "pass=true 但验收合同对照存在不通过/BLOCKED/NOT_RUN/SKIP", rpath)
            if self.report_deliverable_missing:
                self.err("E_DELIVERABLE_MISSING", "pass=true 但六类交付物未全部齐全", rpath)
            if self.report_review_fail:
                self.err("E_REVIEW_PATH", "pass=true 但三路审查存在不通过/未审/待审/缺失/BLOCKED", rpath)
            if self.report_review_round_fail:
                self.err("E_REVIEW_ROUND", "pass=true 但最后一轮修复-复审结论为不通过", rpath)
            if self.defect_counts["BLOCKER"] > 0:
                self.err("E_BLOCKER", "pass=true 但存在未关闭 BLOCKER: %d" % self.defect_counts["BLOCKER"], rpath)
            if self.review_stage == "acceptance" and self.defect_counts["MAJOR"] > 0:
                self.err("E_MAJOR_THRESHOLD", "acceptance 下 pass=true 要求 MAJOR=0，实际未关闭 MAJOR=%d" % self.defect_counts["MAJOR"], rpath)
            if self.review_stage == "handoff" and self.defect_counts["MAJOR"] > 2:
                self.err("E_MAJOR_THRESHOLD", "handoff 下 pass=true 要求 MAJOR≤2，实际未关闭 MAJOR=%d" % self.defect_counts["MAJOR"], rpath)
            if self.trust_stage and self.trust_stage in ("Stage 3", "Stage 4", "Stage 5") and not self.decision_eval_paths:
                self.err("E_STAGE", "%s 且 pass=true 时 eval_paths 必须非空" % self.trust_stage, rpath)
            if self.defect_rows > 0 and not self.report_ledger_ref:
                self.err("E_LEDGER_MISSING", "存在缺陷记录但报告 §7.1 未给出 lessons-ledger.tsv 路径", rpath)

    def _validate_gate_table(self, lines: Sequence[str], expected_ids: Sequence[str], prefix: str, rpath: str) -> None:
        tables = parse_md_tables(lines)
        header, rows = find_table(tables, lambda h: any(c.strip().strip("`") == "ID" for c in h) and any("结论" in c for c in h))
        if rows is None:
            self.err("E_REPORT_SECTION", "报告 %s 表缺少表头（ID/结论/证据）" % prefix, rpath)
            return
        id_idx = next(i for i, c in enumerate(header) if c.strip().strip("`") == "ID")
        concl_idx = next(i for i, c in enumerate(header) if "结论" in c)
        ev_idx = next((i for i, c in enumerate(header) if "证据" in c or "说明" in c), None)
        if ev_idx is None:
            self.err("E_REPORT_SECTION", "报告 %s 表缺少证据/说明列" % prefix, rpath)
            return
        seen: Dict[str, int] = {}
        for row in rows:
            if not any((c or "").strip() for c in row):
                continue
            if len(row) < len(header):
                row = list(row) + [""] * (len(header) - len(row))
            rid = (row[id_idx] or "").strip().strip("`").strip()
            if not rid:
                continue
            if rid not in expected_ids:
                self.err("E_GATE_ROWS", "报告 %s 表出现非预期检查项: %s（只允许 %s–%s）" % (prefix, rid, expected_ids[0], expected_ids[-1]), rpath)
                continue
            if rid in seen:
                self.err("E_GATE_ROWS", "报告 %s 表重复行: %s" % (prefix, rid), rpath)
                continue
            seen[rid] = 1
            concl = parse_conclusion(row[concl_idx])
            if concl is None:
                self.err("E_CONCLUSION_INVALID", "%s 结论只接受 通过/不通过（或 未命中/命中），不接受 是/否 或空值: %r" % (rid, row[concl_idx]), rpath)
            elif concl is False:
                if prefix == "S":
                    self.report_s_fail = True
                else:
                    self.report_d_fail = True
            self.require_text(row[ev_idx], "%s 证据/说明" % rid, rpath, allow_na=False, allow_none=False)
        for rid in expected_ids:
            if rid not in seen:
                self.err("E_GATE_ROWS", "报告 %s 表缺少检查项: %s" % (prefix, rid), rpath)

    def _validate_contract_comparison(self, lines: Sequence[str], rpath: str) -> None:
        tables = parse_md_tables(lines)
        header, rows = find_table(tables, lambda h: any("指标" in c for c in h) and any("判定" in c for c in h))
        if rows is None:
            self.err("E_REPORT_SECTION", "报告「验收合同对照」缺少表头（指标/阈值/实际值/判定/证据）", rpath)
            return
        idx = {}
        for key, needle in (("metric", "指标"), ("threshold", "阈值"), ("actual", "实际值"), ("verdict", "判定"), ("evidence", "证据")):
            idx[key] = next((i for i, c in enumerate(header) if needle in c), None)
        if any(v is None for v in idx.values()):
            self.err("E_REPORT_SECTION", "报告「验收合同对照」表头缺列", rpath)
            return
        matchers = [
            ("BLOCKER", lambda s: "BLOCKER" in s),
            ("MAJOR", lambda s: "MAJOR" in s),
            ("覆盖率", lambda s: "覆盖率" in s),
            ("构建 / 单测", lambda s: "构建" in s and "单测" in s),
            ("前端 / 客户端构建", lambda s: ("前端" in s or "客户端" in s) and "构建" in s),
            ("写集 / 事务 / 回读", lambda s: "写集" in s or "事务" in s or "写动作" in s),
            ("DELETE 白名单", lambda s: "DELETE" in s.upper()),
            ("模拟标记", lambda s: "模拟" in s),
            ("UI 对比卡", lambda s: "UI" in s.upper() or "对比卡" in s),
            ("脱敏", lambda s: "脱敏" in s),
            ("硬约束 HC-01～HC-14", lambda s: "硬约束" in s or "HC-01" in s),
            ("feature map 覆盖", lambda s: "feature map" in s.lower()),
            ("skill / CLI eval", lambda s: "eval" in s.lower() or "skill" in s.lower()),
        ]
        found = {}
        for row in rows:
            if not any((c or "").strip() for c in row):
                continue
            if len(row) < len(header):
                row = list(row) + [""] * (len(header) - len(row))
            metric = (row[idx["metric"]] or "").strip()
            for name, pred in matchers:
                if name not in found and pred(metric):
                    found[name] = row
                    break
        for name, _ in matchers:
            if name not in found:
                self.err("E_CONTRACT_ROW", "报告「验收合同对照」缺少指标行: %s" % name, rpath)
        pass_decl = self.decision.get("pass") is True
        required_rows = self.required_contract_rows()
        for name, row in found.items():
            threshold = (row[idx["threshold"]] or "").strip()
            verdict_raw = (row[idx["verdict"]] or "").strip()
            verdict = parse_verdict(verdict_raw)
            if verdict is None:
                self.err("E_CONTRACT_ROW", "验收合同对照 %s 判定无效: %r（只接受 通过/不通过/BLOCKED/N/A）" % (name, verdict_raw), rpath)
                continue
            if verdict == "ambiguous":
                self.err("E_CONTRACT_ROW", "验收合同对照 %s 判定不能用 是/否，请用 通过/不通过/BLOCKED/N/A" % name, rpath)
                continue
            allow_na = verdict == "na"
            actual = self.require_text(row[idx["actual"]], "验收合同对照 %s 实际值" % name, rpath, allow_na=allow_na)
            evidence = self.require_text(row[idx["evidence"]], "验收合同对照 %s 证据" % name, rpath, allow_na=allow_na)
            if evidence:
                tok = extract_path_token(evidence)
                if tok:
                    resolved = self.resolve_evidence_path(tok)
                    if not resolved.exists():
                        self.err("E_EVIDENCE_MISSING", "验收合同对照 %s 证据路径不存在: %s" % (name, tok), rpath)
                    elif resolved.is_file() and (resolved.stat().st_size == 0 or file_is_placeholder(resolved)):
                        self.err("E_EVIDENCE_EMPTY", "验收合同对照 %s 证据为空/占位: %s" % (name, tok), rpath)
            if verdict == "na" and evidence is not None and (evidence in NA_TOKENS or evidence in NONE_TOKENS):
                self.err("E_CONTRACT_ROW", "N/A 指标 %s 的证据必须写明范围/理由，不能只填 %r" % (name, evidence), rpath)
            if name in self.applicability_na and verdict != "na":
                self.err("E_CONTRACT_ROW", "decision.applicability 声明 %s 不适用，但报告判定不是 N/A: %r" % (name, verdict_raw), rpath)
            if pass_decl and verdict in ("fail", "blocked", "not_run"):
                self.report_contract_fail = True
            if pass_decl and verdict == "na" and name in required_rows:
                self.report_contract_fail = True
                self.err("E_CONTRACT_ROW", "必需指标不得以 N/A 作为通过: %s" % name, rpath)
            if name in ("BLOCKER", "MAJOR") and actual is not None:
                n = parse_int_cell(actual)
                if n is None:
                    self.err("E_COUNT_MISMATCH", "验收合同对照 %s 实际值必须是数字: %r" % (name, actual), rpath)
                else:
                    key = "blocker_count" if name == "BLOCKER" else "major_count"
                    if isinstance(self.decision.get(key), int) and n != self.decision.get(key):
                        self.err("E_COUNT_MISMATCH", "验收合同对照 %s 实际值 %d 与 decision.%s=%r 不一致" % (name, n, key, self.decision.get(key)), rpath)
            if pass_decl and verdict == "pass":
                if "100%" in threshold.replace(" ", "") and actual is not None:
                    pct = parse_percent_value(actual)
                    if pct is None or abs(pct - 100.0) > 1e-9:
                        self.err("E_THRESHOLD", "验收合同对照 %s 阈值含 100%%，实际值不是数值 100%%: %r" % (name, actual), rpath)
                if "10/10" in threshold.replace(" ", "") and actual is not None:
                    frac = parse_fraction_value(actual)
                    if frac != (10, 10):
                        self.err("E_THRESHOLD", "验收合同对照 %s 阈值含 10/10，实际值不是数值 10/10: %r" % (name, actual), rpath)

    def _validate_deliverables(self, lines: Sequence[str], rpath: str) -> None:
        tables = parse_md_tables(lines)
        header, rows = find_table(tables, lambda h: any("类别" in c for c in h) and any("路径" in c for c in h))
        if rows is None:
            self.err("E_REPORT_SECTION", "报告「交付物清单」缺少表头（类别/路径/状态）", rpath)
            return
        cat_idx = next(i for i, c in enumerate(header) if "类别" in c)
        path_idx = next(i for i, c in enumerate(header) if "路径" in c)
        status_idx = next((i for i, c in enumerate(header) if "状态" in c), None)
        if status_idx is None:
            self.err("E_REPORT_SECTION", "报告「交付物清单」缺少状态列", rpath)
            return
        found = {}
        for row in rows:
            if not any((c or "").strip() for c in row):
                continue
            if len(row) < len(header):
                row = list(row) + [""] * (len(header) - len(row))
            cat = (row[cat_idx] or "").strip().strip("`").upper()
            if cat in DELIVERABLES:
                found[cat] = row
        pass_decl = self.decision.get("pass") is True
        for cat in DELIVERABLES:
            if cat not in found:
                self.err("E_DELIVERABLE_MISSING", "报告「交付物清单」缺少类别: %s" % cat, rpath)
                continue
            row = found[cat]
            p = self.require_text(row[path_idx], "交付物 %s 路径" % cat, rpath)
            status = self.require_text(row[status_idx], "交付物 %s 状态" % cat, rpath)
            if status is not None and status not in ("齐全", "缺失"):
                self.err("E_DELIVERABLE_MISSING", "交付物 %s 状态只能是 齐全/缺失，实际为 %r" % (cat, status), rpath)
            if pass_decl and status == "缺失":
                self.report_deliverable_missing = True
            if p:
                tok = extract_path_token(p)
                if tok:
                    try:
                        resolved = self.resolve_evidence_path(tok)
                    except InputError:
                        raise
                    if not resolved.exists():
                        self.err("E_DELIVERABLE_MISSING", "交付物 %s 路径不存在: %s" % (cat, tok), rpath)

    def _validate_review_paths(self, lines: Sequence[str], rpath: str) -> None:
        tables = parse_md_tables(lines)
        header, rows = find_table(tables, lambda h: any("审查路" in c for c in h) and any("结果" in c for c in h))
        if rows is None:
            self.err("E_REPORT_SECTION", "报告「三路审查」缺少表头（审查路/审查者/结果/问题清单）", rpath)
            return
        path_idx = next(i for i, c in enumerate(header) if "审查路" in c)
        reviewer_idx = next((i for i, c in enumerate(header) if "审查者" in c), None)
        result_idx = next(i for i, c in enumerate(header) if "结果" in c)
        issues_idx = next((i for i, c in enumerate(header) if "问题清单" in c), None)
        if reviewer_idx is None or issues_idx is None:
            self.err("E_REPORT_SECTION", "报告「三路审查」表头缺列", rpath)
            return
        found = {}
        for row in rows:
            if not any((c or "").strip() for c in row):
                continue
            if len(row) < len(header):
                row = list(row) + [""] * (len(header) - len(row))
            name = (row[path_idx] or "").strip()
            for rp in REVIEW_PATHS:
                if rp in name:
                    found[rp] = row
                    break
        pass_decl = self.decision.get("pass") is True
        for rp in REVIEW_PATHS:
            if rp not in found:
                self.err("E_REVIEW_PATH", "报告「三路审查」缺少审查路: %s" % rp, rpath)
                continue
            row = found[rp]
            self.require_text(row[reviewer_idx], "三路审查 %s 审查者" % rp, rpath)
            result_raw = (row[result_idx] or "").strip()
            result = None
            if not result_raw:
                self.err("E_BLANK", "缺少必填内容: 三路审查 %s 结果" % rp, rpath)
            elif has_placeholder(result_raw):
                self.err("E_PLACEHOLDER", "仍为占位内容: 三路审查 %s 结果 = %r" % (rp, result_raw), rpath)
            elif result_raw in ("-", "—", "–", "略", "同上"):
                self.err("E_BLANK", "内容为空/无效: 三路审查 %s 结果 = %r" % (rp, result_raw), rpath)
            else:
                result = result_raw
            issues_raw = (row[issues_idx] or "").strip()
            if issues_raw not in ("-", "—", "–"):
                self.require_text(issues_raw, "三路审查 %s 问题清单" % rp, rpath, allow_none=True)
            if pass_decl and result:
                up = result.upper()
                if any(tok in result for tok in ("不通过", "未通过", "未审", "待审", "缺失")) or "BLOCKED" in up or "FAIL" in up:
                    self.report_review_fail = True

    def _validate_defects(self, lines: Sequence[str], rpath: str) -> None:
        tables = parse_md_tables(lines)
        header, rows = find_table(tables, lambda h: any("defect_id" in c for c in h))
        if rows is None:
            self.err("E_REPORT_SECTION", "报告「问题清单」缺少缺陷表（defect_id 表头）", rpath)
        else:
            idx = {}
            for key, needle in (
                ("id", "defect_id"), ("card", "卡片"), ("rule", "规则"), ("level", "级别"),
                ("required", "是否必需"), ("location", "位置"), ("problem", "问题"),
                ("expected", "期望"), ("actual", "实际"), ("evidence", "所需证据"),
                ("plan", "修复计划"), ("owner", "负责人"), ("status", "状态"),
            ):
                idx[key] = next((i for i, c in enumerate(header) if needle in c), None)
            missing_cols = [k for k, v in idx.items() if v is None]
            if missing_cols:
                self.err("E_REPORT_SECTION", "报告缺陷表缺少列: %s" % ", ".join(missing_cols), rpath)
            else:
                seen_ids = set()
                for row in rows:
                    if not any((c or "").strip() for c in row):
                        continue
                    if all((c or "").strip() in ("", "-", "—", "–") for c in row):
                        continue
                    if len(row) < len(header):
                        row = list(row) + [""] * (len(header) - len(row))
                    did = self.require_text(row[idx["id"]], "缺陷 defect_id", rpath)
                    if did:
                        if did in seen_ids:
                            self.err("E_REPORT_SECTION", "缺陷 defect_id 重复: %s" % did, rpath)
                        seen_ids.add(did)
                    level_raw = (row[idx["level"]] or "").strip().strip("`").upper()
                    if level_raw not in DEFECT_LEVELS:
                        self.err("E_REPORT_SECTION", "缺陷 %s 级别无效: %r（只接受 BLOCKER/MAJOR/MINOR/BLOCKED）" % (did or "?", row[idx["level"]]), rpath)
                        continue
                    card = (row[idx["card"]] or "").strip()
                    rule = (row[idx["rule"]] or "").strip()
                    required_raw = (row[idx["required"]] or "").strip().strip("`").strip()
                    if required_raw not in ("", "是", "否"):
                        self.err("E_REPORT_SECTION", "缺陷 %s 是否必需只能是 是/否，实际为 %r" % (did or "?", row[idx["required"]]), rpath)
                    if level_raw == "BLOCKED" and required_raw not in ("是", "否"):
                        self.err("E_REPORT_SECTION", "BLOCKED 缺陷 %s 必须填写是否必需（是/否）" % (did or "?"), rpath)
                    self.require_text(row[idx["location"]], "缺陷 %s 位置 / 复现条件" % (did or "?"), rpath)
                    self.require_text(row[idx["problem"]], "缺陷 %s 问题" % (did or "?"), rpath)
                    self.require_text(row[idx["expected"]], "缺陷 %s 期望" % (did or "?"), rpath)
                    self.require_text(row[idx["actual"]], "缺陷 %s 实际" % (did or "?"), rpath)
                    evidence = self.require_text(row[idx["evidence"]], "缺陷 %s 所需证据" % (did or "?"), rpath)
                    owner = self.require_text(row[idx["owner"]], "缺陷 %s 负责人" % (did or "?"), rpath)
                    status_raw = (row[idx["status"]] or "").strip().strip("`").lower()
                    if status_raw not in DEFECT_STATUSES:
                        self.err("E_REPORT_SECTION", "缺陷 %s 状态无效: %r（只接受 open/fixed/verified/closed）" % (did or "?", row[idx["status"]]), rpath)
                        continue
                    plan_raw = (row[idx["plan"]] or "").strip()
                    if level_raw in ("MAJOR", "BLOCKED") or (level_raw in ("BLOCKER", "MAJOR", "BLOCKED") and status_raw in ("fixed", "verified", "closed")):
                        self.require_text(plan_raw, "缺陷 %s 修复计划" % (did or "?"), rpath)
                    if status_raw in ("verified", "closed") and evidence:
                        tok = extract_path_token(evidence)
                        if tok:
                            try:
                                resolved = self.resolve_evidence_path(tok)
                            except InputError:
                                raise
                            if not resolved.exists():
                                self.err("E_EVIDENCE_MISSING", "缺陷 %s 已关闭但证据路径不存在: %s" % (did or "?", tok), rpath)
                            elif resolved.is_file() and (resolved.stat().st_size == 0 or file_is_placeholder(resolved)):
                                self.err("E_EVIDENCE_EMPTY", "缺陷 %s 已关闭但证据为空/占位: %s" % (did or "?", tok), rpath)
                    if rule:
                        self.defect_rule_counts[rule] = self.defect_rule_counts.get(rule, 0) + 1
                    if level_raw == "BLOCKED" and status_raw in ("open", "fixed"):
                        if required_raw == "是" and self.decision.get("pass") is True:
                            self.err("E_REQUIRED_BLOCKED", "必需项被阻断，pass 不能为 true: %s" % (did or "?"), rpath)
                        elif required_raw == "否":
                            self.blocked_non_required.append((did or "?", card, rpath))
                    self.defect_rows += 1
                    if status_raw in ("open", "fixed"):
                        self.defect_counts[level_raw] += 1
                    else:
                        self.resolved_rows += 1
                for key, code in (("blocker_count", "BLOCKER"), ("major_count", "MAJOR"), ("minor_count", "MINOR"), ("blocked_count", "BLOCKED")):
                    if isinstance(self.decision.get(key), int) and self.defect_counts[code] != self.decision.get(key):
                        self.err("E_COUNT_MISMATCH", "decision.%s=%d 与报告未关闭 %s 行数 %d 不一致" % (key, self.decision.get(key), code, self.defect_counts[code]), rpath)
                for rule, cnt in self.defect_rule_counts.items():
                    if cnt >= 2 and self.decision.get("pass") is True:
                        self.warn("同一规则/检查项重复命中 %d 次，请回到对应检查并登记固化: %s" % (cnt, rule))

        # review rounds table
        rheader, rrows = find_table(tables, lambda h: any("轮次" in c for c in h))
        if rrows is None:
            if self.resolved_rows > 0:
                self.err("E_REVIEW_ROUND", "存在已修复/已验证/已关闭缺陷，但缺少修复-复审轮次表", rpath)
            return
        ridx = {}
        for key, needle in (("round", "轮次"), ("time", "时间"), ("head", "提交 head"), ("fix", "修复项"), ("conclusion", "复审结论"), ("reviewer", "审核者")):
            ridx[key] = next((i for i, c in enumerate(rheader) if needle in c), None)
        if any(v is None for v in ridx.values()):
            self.err("E_REPORT_SECTION", "修复-复审轮次表缺列", rpath)
            return
        rounds = 0
        last_conclusion = None
        for row in rrows:
            if not any((c or "").strip() for c in row):
                continue
            if all((c or "").strip() in ("", "-", "—", "–") for c in row):
                continue
            if len(row) < len(rheader):
                row = list(row) + [""] * (len(rheader) - len(row))
            rounds += 1
            self.require_text(row[ridx["round"]], "修复-复审 轮次", rpath)
            self.require_time(row[ridx["time"]], "修复-复审 时间", rpath)
            self.require_sha(row[ridx["head"]], "修复-复审 提交 head", rpath)
            self.require_text(row[ridx["fix"]], "修复-复审 修复项", rpath)
            concl = self.require_text(row[ridx["conclusion"]], "修复-复审 复审结论", rpath)
            self.require_text(row[ridx["reviewer"]], "修复-复审 审核者", rpath)
            last_conclusion = concl
        if self.resolved_rows > 0 and rounds == 0:
            self.err("E_REVIEW_ROUND", "存在已修复/已验证/已关闭缺陷，但修复-复审轮次表为空", rpath)
        if self.decision.get("pass") is True and last_conclusion:
            if any(tok in last_conclusion for tok in ("不通过", "未通过")) or last_conclusion.upper().startswith("FAIL"):
                self.report_review_round_fail = True

    def _validate_hard_constraints(self, lines: Sequence[str], rpath: str) -> None:
        tables = parse_md_tables(lines)
        header, rows = find_table(tables, lambda h: len(h) >= 2 and (any("项" in c for c in h) or any("结果" in c for c in h)))
        if rows is None:
            self.err("E_REPORT_SECTION", "报告「硬约束与固化」缺少表格", rpath)
            return
        kv = table_to_kv(rows)
        hc_na = "硬约束 HC-01～HC-14" in self.applicability_na
        hc = kv_get(kv, "HC-01", "检查输出")
        self.report_hc_ref = self.require_text(hc, "HC-01～HC-14 检查输出", rpath, allow_na=hc_na, allow_none=hc_na)
        if self.report_hc_ref:
            if hc_na and (self.report_hc_ref in NA_TOKENS or self.report_hc_ref in NONE_TOKENS):
                self.err("E_CONTRACT_ROW", "HC-01～HC-14 声明不适用时，报告 §7.1 需写明范围/理由，不能只填「不适用」/「无」", rpath)
            tok = extract_path_token(self.report_hc_ref)
            if tok:
                resolved = self.resolve_evidence_path(tok)
                if not resolved.exists():
                    self.err("E_EVIDENCE_MISSING", "HC 检查输出路径不存在: %s" % tok, rpath)
                elif resolved.is_file() and (resolved.stat().st_size == 0 or file_is_placeholder(resolved)):
                    self.err("E_EVIDENCE_EMPTY", "HC 检查输出为空/占位: %s" % tok, rpath)
        fm = kv_get(kv, "feature map")
        self.report_feature_map_ref = self.require_text(fm, "feature map 更新", rpath, allow_na=True, allow_none=True)
        if self.report_feature_map_ref:
            tok = extract_path_token(self.report_feature_map_ref, ".tsv")
            if tok:
                resolved = self.resolve_evidence_path(tok)
                if not resolved.exists():
                    self.err("E_FEATURE_MAP", "feature map 路径不存在: %s" % tok, rpath)
                elif resolved.is_file():
                    self._validate_feature_map_file(resolved, rpath)
        ev = kv_get(kv, "eval")
        self.report_eval_ref = self.require_text(ev, "skill / CLI eval 记录", rpath, allow_na=True, allow_none=True)
        if self.report_eval_ref:
            tok = extract_path_token(self.report_eval_ref)
            if tok:
                resolved = self.resolve_evidence_path(tok)
                if not resolved.exists():
                    self.err("E_EVIDENCE_MISSING", "eval 记录路径不存在: %s" % tok, rpath)
                elif resolved.is_file() and (resolved.stat().st_size == 0 or file_is_placeholder(resolved)):
                    self.err("E_EVIDENCE_EMPTY", "eval 记录为空/占位: %s" % tok, rpath)
        ledger_val = kv_get(kv, "lessons-ledger", "固化落点")
        ledger_text = self.require_text(ledger_val, "纠正→固化落点（lessons-ledger.tsv）", rpath, allow_na=True, allow_none=True)
        if ledger_text:
            if ledger_text in NONE_TOKENS or ledger_text in NA_TOKENS:
                if self.defect_rows > 0:
                    self.err("E_LEDGER_MISSING", "存在缺陷记录但报告 §7.1 未给出 lessons-ledger.tsv 路径", rpath)
            else:
                tok = extract_path_token(ledger_text, ".tsv")
                if not tok:
                    self.err("E_LEDGER_MISSING", "报告 §7.1 纠正→固化落点需填写 lessons-ledger.tsv 路径或「无」: %r" % ledger_text, rpath)
                else:
                    self.report_ledger_ref = tok
        verify_val = kv_get(kv, "verify", "可复用")
        verify_text = self.require_text(verify_val, "可复用 verify 步骤（正常 + 故意失败样例）", rpath, allow_na=True, allow_none=True)
        if verify_text:
            if self.decision.get("pass") is True and (verify_text in NA_TOKENS or verify_text in NONE_TOKENS):
                self.err("E_CONTRACT_ROW", "pass=true 时报告 §7.1 必须给出可复用 verify 步骤（正常 + 故意失败样例）", rpath)
            tok = extract_path_token(verify_text)
            if tok:
                resolved = self.resolve_evidence_path(tok)
                if not resolved.exists():
                    self.err("E_EVIDENCE_MISSING", "verify 步骤证据路径不存在: %s" % tok, rpath)
                elif resolved.is_file() and (resolved.stat().st_size == 0 or file_is_placeholder(resolved)):
                    self.err("E_EVIDENCE_EMPTY", "verify 步骤证据为空/占位: %s" % tok, rpath)
        gardener = kv_get(kv, "园丁")
        self.report_gardener_ref = self.require_text(gardener, "园丁复核", rpath, allow_na=True, allow_none=True)
        if self.report_gardener_ref:
            if "待复核" in self.report_gardener_ref or "未复核" in self.report_gardener_ref:
                self.warn("园丁复核尚未完成: %s" % self.report_gardener_ref)
            tok = extract_path_token(self.report_gardener_ref)
            if tok:
                resolved = self.resolve_evidence_path(tok)
                if not resolved.exists():
                    self.err("E_EVIDENCE_MISSING", "园丁复核路径不存在: %s" % tok, rpath)

    def _validate_feature_map_file(self, path: Path, rpath: str) -> None:
        try:
            text = read_text_file(path)
        except OSError as exc:
            self.err("E_FEATURE_MAP", "无法读取 feature map: %s" % exc, rpath)
            return
        lines = [ln for ln in text.splitlines() if ln.strip()]
        if not lines:
            self.err("E_FEATURE_MAP", "feature map 为空: %s" % path.relative_to(self.root).as_posix(), rpath)
            return
        header = [c.strip() for c in lines[0].split("\t")]
        if "feature_id" not in header:
            self.err("E_FEATURE_MAP", "feature map 缺少 feature_id 表头: %s" % path.relative_to(self.root).as_posix(), rpath)
            return
        data_rows = lines[1:]
        if not data_rows:
            self.err("E_FEATURE_MAP", "feature map 没有数据行: %s" % path.relative_to(self.root).as_posix(), rpath)
            return
        for i, ln in enumerate(data_rows, start=2):
            if has_placeholder(ln):
                self.err("E_PLACEHOLDER", "feature map 第 %d 行仍为占位: %s" % (i, path.relative_to(self.root).as_posix()), rpath)
                break

    def _validate_gate_conclusion(self, lines: Sequence[str], rpath: str) -> None:
        tables = parse_md_tables(lines)
        header, rows = find_table(tables, lambda h: len(h) >= 2 and (any("字段" in c for c in h) or len(h) == 2))
        if rows is None:
            self.err("E_REPORT_SECTION", "报告「门控结论」缺少表格", rpath)
            return
        kv = table_to_kv(rows)
        pass_raw = (kv_get(kv, "pass") or "").strip().strip("`").strip().lower()
        if pass_raw not in ("true", "false"):
            self.err("E_PASS_MISMATCH", "报告 §8 pass 必须是 true/false，实际为 %r" % kv_get(kv, "pass"), rpath)
        else:
            self.report_pass = pass_raw == "true"
            if isinstance(self.decision.get("pass"), bool) and self.report_pass != self.decision.get("pass"):
                self.err("E_PASS_MISMATCH", "报告 §8 pass=%s 与 decision.pass=%s 不一致" % (pass_raw, str(self.decision.get("pass")).lower()), rpath)
        rs = self.require_text(kv_get(kv, "review_stage"), "报告 §8 review_stage", rpath)
        if rs:
            rs_norm = rs.strip().lower()
            if rs_norm not in ("handoff", "acceptance"):
                self.err("E_REVIEW_STAGE", "报告 §8 review_stage 必须是 handoff 或 acceptance，实际为 %r" % rs, rpath)
            else:
                self.report_review_stage = rs_norm
        for key, label in (("blocker_count", "blocker_count"), ("major_count", "major_count"), ("minor_count", "minor_count"), ("blocked_count", "blocked_count")):
            raw = kv_get(kv, key)
            n = parse_int_cell(raw or "")
            self.report_counts[key] = n
            if n is None:
                self.err("E_COUNT_MISMATCH", "报告 §8 %s 必须是非负整数，实际为 %r" % (label, raw), rpath)
            elif isinstance(self.decision.get(key), int) and n != self.decision.get(key):
                self.err("E_COUNT_MISMATCH", "报告 §8 %s=%d 与 decision.%s=%d 不一致" % (label, n, key, self.decision.get(key)), rpath)
        self.require_text(kv_get(kv, "证据路径"), "报告 §8 证据路径", rpath)
        self.require_text(kv_get(kv, "已知缺口"), "报告 §8 已知缺口", rpath, allow_none=True)
        needs_human = self.require_text(kv_get(kv, "需人工事项"), "报告 §8 需人工事项", rpath, allow_none=True)
        self.require_text(kv_get(kv, "结论说明"), "报告 §8 结论说明", rpath)
        blocked_count = self.decision.get("blocked_count")
        if isinstance(blocked_count, int) and blocked_count > 0 and needs_human in NONE_TOKENS:
            self.err("E_BLANK", "blocked_count>0 时报告 §8 需人工事项不能为「无」", rpath)

    def _parse_contract_applicability(self, scope_text: str, cpath: str) -> None:
        m_type = re.search(r"[-*][ \t]*项目类型[^：:\n]*[:：][ \t]*(.*)", scope_text)
        m_scope = re.search(r"[-*][ \t]*适用范围[^：:\n]*[:：][ \t]*(.*)", scope_text)
        tables = parse_md_tables(scope_text.splitlines())
        header, rows = find_table(tables, lambda h: any("不适用项" in c for c in h) and any("理由" in c for c in h))
        if m_type is None and m_scope is None and rows is None:
            return
        self.contract_applicability_present = True
        if m_type is None:
            self.err("E_APPLICABILITY", "验收合同 §2.4 缺少「项目类型」条目", cpath)
            return
        if m_scope is None:
            self.err("E_APPLICABILITY", "验收合同 §2.4 缺少「适用范围」条目", cpath)
            return
        profile_raw = self.require_text(m_type.group(1), "合同 §2.4 项目类型", cpath, code="E_APPLICABILITY")
        scope = self.require_text(m_scope.group(1), "合同 §2.4 适用范围", cpath, code="E_APPLICABILITY")
        if profile_raw is None:
            return
        profile = profile_raw.strip().strip("`").strip().lower()
        if profile not in ALLOWED_NA_BY_PROFILE:
            self.err("E_APPLICABILITY", "合同 §2.4 项目类型只允许 %s，实际为 %r" % ("/".join(sorted(ALLOWED_NA_BY_PROFILE)), profile_raw), cpath)
            return
        self.contract_applicability_profile = profile
        if scope is not None:
            self.contract_applicability_scope = scope
            if profile == "no_database_frontend" and not has_no_db_scope(scope):
                self.err("E_APPLICABILITY", "合同 §2.4 no_database_frontend 的适用范围必须明确说明无数据库/无 DB 范围", cpath)
        if rows is None:
            self.err("E_APPLICABILITY", "验收合同 §2.4 缺少「不适用项 / 理由」表格", cpath)
            return
        item_idx = next(i for i, c in enumerate(header) if "不适用项" in c)
        reason_idx = next(i for i, c in enumerate(header) if "理由" in c)
        allowed = ALLOWED_NA_BY_PROFILE[profile]
        for row in rows:
            if not any((c or "").strip() for c in row):
                continue
            if all((c or "").strip() in ("", "-", "—", "–") for c in row):
                continue
            if len(row) < len(header):
                row = list(row) + [""] * (len(header) - len(row))
            name = self.require_text(row[item_idx], "合同 §2.4 不适用项", cpath, code="E_APPLICABILITY")
            reason = self.require_text(row[reason_idx], "合同 §2.4 理由", cpath, code="E_APPLICABILITY")
            if name is None:
                continue
            if name not in allowed:
                self.err("E_APPLICABILITY", "合同 §2.4 %s 模式不允许将 %r 声明为 N/A（允许: %s）" % (profile, name, ", ".join(sorted(allowed)) or "无"), cpath)
                continue
            if name in self.contract_applicability_na:
                self.err("E_APPLICABILITY", "合同 §2.4 不适用项重复: %s" % name, cpath)
                continue
            if reason is not None:
                self.contract_applicability_na[name] = reason
        if profile == "strict" and self.contract_applicability_na:
            self.err("E_APPLICABILITY", "合同 §2.4 strict 模式不允许声明不适用项", cpath)
        if profile != "strict" and not self.contract_applicability_na:
            self.err("E_APPLICABILITY", "合同 §2.4 %s 模式必须至少声明 1 个不适用项" % profile, cpath)
        if profile == "no_database_frontend":
            db_domain = {"写集 / 事务 / 回读", "DELETE 白名单", "模拟标记"}
            if not (set(self.contract_applicability_na) & db_domain):
                self.err("E_APPLICABILITY", "合同 §2.4 no_database_frontend 至少需声明一个无数据库领域项为 N/A", cpath)

    def validate_applicability_consistency(self) -> None:
        dpath = self.checked.get("decision")
        cpath = self.checked.get("contract")
        if self.applicability_declared and not self.contract_applicability_present:
            self.err("E_APPLICABILITY", "decision 声明 applicability，但验收合同缺少 §2.4 适用性与不适用项", cpath)
            return
        if self.contract_applicability_present and not self.applicability_declared:
            if self.contract_applicability_profile != "strict":
                self.err("E_APPLICABILITY", "验收合同 §2.4 声明 %s，但 decision 缺少 applicability" % self.contract_applicability_profile, dpath)
            return
        if not self.applicability_declared and not self.contract_applicability_present:
            return
        if self.applicability_profile != self.contract_applicability_profile:
            self.err("E_APPLICABILITY", "decision.applicability.profile 与合同 §2.4 项目类型不一致: %s vs %s" % (self.applicability_profile, self.contract_applicability_profile), dpath)
            return
        if normalize_scope_text(self.applicability_scope) != normalize_scope_text(self.contract_applicability_scope):
            self.err("E_APPLICABILITY", "decision.applicability.scope 与合同 §2.4 适用范围不一致", dpath)
        d_items = set(self.applicability_na)
        c_items = set(self.contract_applicability_na)
        if d_items != c_items:
            missing = sorted(c_items - d_items)
            extra = sorted(d_items - c_items)
            msg = "decision.applicability.na_items 与合同 §2.4 不适用项不一致"
            if missing:
                msg += "；合同多: %s" % ", ".join(missing)
            if extra:
                msg += "；decision 多: %s" % ", ".join(extra)
            self.err("E_APPLICABILITY", msg, dpath)
        for name in sorted(d_items & c_items):
            if normalize_scope_text(self.applicability_na[name]) != normalize_scope_text(self.contract_applicability_na[name]):
                self.err("E_APPLICABILITY", "不适用项 %s 的理由在 decision 与合同 §2.4 不一致" % name, dpath)

    def validate_contract(self) -> None:
        if self.contract_path is None:
            return
        cpath = self.contract_path.relative_to(self.root).as_posix()
        if not self.contract_path.is_file():
            self.err("E_MISSING", "缺少验收合同: %s" % cpath, cpath)
            return
        text = read_text_file(self.contract_path)
        if not text.strip():
            self.err("E_BLANK", "验收合同为空: %s" % cpath, cpath)
            return
        if file_is_placeholder(self.contract_path):
            self.err("E_PLACEHOLDER", "验收合同仍是占位模板: %s" % cpath, cpath)
        sections = split_sections(text)

        _, lines = find_section(sections, "基本信息")
        if lines is None:
            self.err("E_CONTRACT_ROW", "验收合同缺少「基本信息」章节", cpath)
        else:
            tables = parse_md_tables(lines)
            _, rows = find_table(tables, lambda h: len(h) >= 2 and (any("字段" in c for c in h) or len(h) == 2))
            if rows is None:
                self.err("E_CONTRACT_ROW", "验收合同「基本信息」缺少表格", cpath)
            else:
                kv = table_to_kv(rows)
                self.require_text(kv_get(kv, "合同 ID"), "合同 ID", cpath)
                self.require_text(kv_get(kv, "版本"), "合同 版本", cpath)
                ls = self.require_text(kv_get(kv, "lane / slice", "lane/slice"), "合同 lane / slice", cpath)
                if ls:
                    parts = re.split(r"\s*/\s*", ls, maxsplit=1)
                    if len(parts) != 2:
                        self.err("E_SCOPE_MISMATCH", "合同 lane / slice 格式应为 lane / slice: %r" % ls, cpath)
                    else:
                        self.contract_scope = (parts[0].strip().strip("`").strip(), parts[1].strip().strip("`").strip())
                        if self.decision_lane and self.decision_slice and self.contract_scope != (self.decision_lane, self.decision_slice):
                            self.err("E_SCOPE_MISMATCH", "合同 lane/slice 与 decision 不一致: %r vs %r" % (self.contract_scope, (self.decision_lane, self.decision_slice)), cpath)
                self.contract_owner = self.require_text(kv_get(kv, "owner"), "合同 owner", cpath)
                self.contract_baseline_head = self.require_sha(kv_get(kv, "基线 head"), "合同 基线 head", cpath)
                self.contract_time = self.require_time(kv_get(kv, "创建时间"), "合同 创建时间", cpath)
                self.require_text(kv_get(kv, "关联文档"), "合同 关联文档", cpath)
                if self.contract_owner and self.report_owner and self.contract_owner.strip().lower() != self.report_owner.strip().lower():
                    self.err("E_SCOPE_MISMATCH", "合同 owner 与报告 owner 不一致: %r vs %r" % (self.contract_owner, self.report_owner), cpath)
                if self.contract_baseline_head and self.report_baseline_head and not sha_match(self.contract_baseline_head, self.report_baseline_head):
                    self.err("E_HEAD_MISMATCH", "合同 基线 head 与报告 基线 head 不一致: %s vs %s" % (self.contract_baseline_head, self.report_baseline_head), cpath)
                if self.contract_time and self.decision_time and self.contract_time > self.decision_time:
                    self.err("E_TIME_ORDER", "验收合同创建时间晚于 decision.timestamp", cpath)

        _, lines = find_section(sections, "范围")
        if lines is None:
            self.err("E_CONTRACT_ROW", "验收合同缺少「范围」章节", cpath)
        else:
            scope_text = "\n".join(lines)
            for label in ("模块 / 页签 / 动作", "用例 ID 清单", "交付物路径"):
                m = re.search(r"[-*][ \t]*%s[ \t]*[:：][ \t]*(.*)" % re.escape(label), scope_text)
                if not m:
                    self.err("E_CONTRACT_ROW", "验收合同 In scope 缺少条目: %s" % label, cpath)
                else:
                    self.require_text(m.group(1), "合同 In scope %s" % label, cpath)
            tables = parse_md_tables(lines)
            _, rows = find_table(tables, lambda h: any("排除项" in c for c in h))
            if rows:
                for row in rows:
                    if not any((c or "").strip() for c in row):
                        continue
                    if all((c or "").strip() in ("", "-", "—", "–") for c in row):
                        continue
                    if len(row) < 3:
                        row = list(row) + [""] * (3 - len(row))
                    vals = []
                    for i, cell in enumerate(row[:3]):
                        v = self.require_text(cell, "合同 Out of scope 第 %d 列" % (i + 1), cpath)
                        vals.append(v or "")
                    if vals[0]:
                        self.contract_out_of_scope.append((vals[0], vals[1], vals[2]))
            # S0/S6: non-goals and necessary boundaries
            for label in ("非目标", "必要边界"):
                m = re.search(r"[-*][ \t]*%s[^：:\n]*[:：][ \t]*(.*)" % re.escape(label), scope_text)
                if not m:
                    self.err("E_CONTRACT_ROW", "验收合同 §2.3 缺少条目: %s" % label, cpath)
                else:
                    self.require_text(m.group(1), "合同 %s" % label, cpath, code="E_CONTRACT_ROW")
            self._parse_contract_applicability(scope_text, cpath)

        _, lines = find_section(sections, "指标与阈值")
        if lines is None:
            self.err("E_CONTRACT_ROW", "验收合同缺少「指标与阈值」章节", cpath)
        else:
            tables = parse_md_tables(lines)
            header, rows = find_table(tables, lambda h: any("指标" in c for c in h) and any("阈值" in c for c in h))
            if rows is None:
                self.err("E_CONTRACT_ROW", "验收合同「指标与阈值」缺少表格", cpath)
            else:
                metric_idx = next(i for i, c in enumerate(header) if "指标" in c)
                threshold_idx = next(i for i, c in enumerate(header) if "阈值" in c)
                matchers = [
                    ("BLOCKER", lambda s: "BLOCKER" in s),
                    ("MAJOR", lambda s: "MAJOR" in s),
                    ("覆盖率", lambda s: "覆盖率" in s),
                    ("构建 / 单测", lambda s: "构建" in s and "单测" in s),
                    ("前端 / 客户端构建", lambda s: ("前端" in s or "客户端" in s) and "构建" in s),
                    ("写集 / 事务 / 回读", lambda s: "写集" in s or "事务" in s or "写动作" in s),
                    ("DELETE 白名单", lambda s: "DELETE" in s.upper()),
                    ("模拟标记", lambda s: "模拟" in s),
                    ("UI 对比卡", lambda s: "UI" in s.upper() or "对比卡" in s),
                    ("脱敏", lambda s: "脱敏" in s),
                    ("硬约束 HC-01～HC-14", lambda s: "硬约束" in s or "HC-01" in s),
                    ("feature map 覆盖", lambda s: "feature map" in s.lower()),
                    ("skill / CLI eval", lambda s: "eval" in s.lower() or "skill" in s.lower()),
                ]
                found = set()
                for row in rows:
                    if not any((c or "").strip() for c in row):
                        continue
                    if len(row) < len(header):
                        row = list(row) + [""] * (len(header) - len(row))
                    metric = (row[metric_idx] or "").strip()
                    for name, pred in matchers:
                        if name not in found and pred(metric):
                            found.add(name)
                            self.require_text(row[metric_idx], "合同指标 %s" % name, cpath)
                            self.require_text(row[threshold_idx], "合同阈值 %s" % name, cpath)
                            break
                for name, _ in matchers:
                    if name not in found:
                        self.err("E_CONTRACT_ROW", "验收合同「指标与阈值」缺少指标行: %s" % name, cpath)
            # S7: goal + signal source + threshold + frequency (same ## 3 section)
            theader, trows = find_table(tables, lambda h: any("目标" in c for c in h) and any("信号源" in c for c in h))
            if trows is None:
                self.err("E_CONTRACT_ROW", "验收合同缺少「目标与信号」表格（S7：目标 / 信号源 / 阈值 / 频率）", cpath)
            else:
                tidx = {}
                for key, needle in (("goal", "目标"), ("signal", "信号源"), ("threshold", "阈值"), ("freq", "频率")):
                    tidx[key] = next((i for i, c in enumerate(theader) if needle in c), None)
                if any(v is None for v in tidx.values()):
                    self.err("E_CONTRACT_ROW", "验收合同「目标与信号」表头缺列", cpath)
                else:
                    valid_rows = 0
                    for row in trows:
                        if not any((c or "").strip() for c in row):
                            continue
                        if all((c or "").strip() in ("", "-", "—", "–") for c in row):
                            continue
                        if len(row) < len(theader):
                            row = list(row) + [""] * (len(theader) - len(row))
                        ok = True
                        for key in ("goal", "signal", "threshold", "freq"):
                            if self.require_text(row[tidx[key]], "合同 目标与信号 %s" % key, cpath) is None:
                                ok = False
                        if ok:
                            valid_rows += 1
                    if valid_rows < 1:
                        self.err("E_CONTRACT_ROW", "验收合同「目标与信号」至少需要 1 行有效记录", cpath)

        _, lines = find_section(sections, "证据来源")
        if lines is None:
            self.err("E_CONTRACT_ROW", "验收合同缺少「证据来源」章节", cpath)
        else:
            tables = parse_md_tables(lines)
            header, rows = find_table(tables, lambda h: any("证据来源" in c for c in h))
            if rows is None:
                self.err("E_CONTRACT_ROW", "验收合同「证据来源」缺少表格", cpath)
            else:
                src_idx = next(i for i, c in enumerate(header) if "证据来源" in c)
                collector_idx = next((i for i, c in enumerate(header) if "采集者" in c), None)
                count = 0
                for row in rows:
                    if not any((c or "").strip() for c in row):
                        continue
                    if len(row) < len(header):
                        row = list(row) + [""] * (len(header) - len(row))
                    src_val = self.require_text(row[src_idx], "合同 证据来源", cpath, allow_na=True, allow_none=True)
                    if collector_idx is not None:
                        self.require_text(row[collector_idx], "合同 采集者", cpath, allow_na=True, allow_none=True)
                    if src_val:
                        tok = extract_path_token(src_val)
                        if tok:
                            resolved = self.resolve_evidence_path(tok)
                            if not resolved.exists():
                                self.err("E_EVIDENCE_MISSING", "合同 证据来源路径不存在: %s" % tok, cpath)
                            elif resolved.is_file() and (resolved.stat().st_size == 0 or file_is_placeholder(resolved)):
                                self.err("E_EVIDENCE_EMPTY", "合同 证据来源为空/占位: %s" % tok, cpath)
                    count += 1
                if count < 3:
                    self.err("E_CONTRACT_ROW", "验收合同「证据来源」至少需要 3 行有效记录", cpath)

        _, lines = find_section(sections, "判定规则")
        if lines is None:
            self.err("E_CONTRACT_ROW", "验收合同缺少「判定规则」章节", cpath)
        else:
            rules = "\n".join(lines)
            for token in ("BLOCKER", "MAJOR", "BLOCKED", "N/A"):
                if token not in rules:
                    self.err("E_CONTRACT_ROW", "验收合同判定规则缺少口径: %s" % token, cpath)
            if not (("通过" in rules or "PASS" in rules) and ("不通过" in rules or "FAIL" in rules)):
                self.err("E_CONTRACT_ROW", "验收合同判定规则缺少 通过/不通过（PASS/FAIL）口径", cpath)

        _, lines = find_section(sections, "交付物清单")
        if lines is None:
            self.err("E_CONTRACT_ROW", "验收合同缺少「交付物清单」章节", cpath)
        else:
            tables = parse_md_tables(lines)
            header, rows = find_table(tables, lambda h: any("类别" in c for c in h) and any("路径" in c for c in h))
            if rows is None:
                self.err("E_CONTRACT_ROW", "验收合同「交付物清单」缺少表格", cpath)
            else:
                cat_idx = next(i for i, c in enumerate(header) if "类别" in c)
                path_idx = next(i for i, c in enumerate(header) if "路径" in c)
                found = set()
                for row in rows:
                    if not any((c or "").strip() for c in row):
                        continue
                    if len(row) < len(header):
                        row = list(row) + [""] * (len(header) - len(row))
                    cat = (row[cat_idx] or "").strip().strip("`").upper()
                    if cat in DELIVERABLES:
                        found.add(cat)
                        self.require_text(row[path_idx], "合同交付物 %s 路径" % cat, cpath)
                for cat in DELIVERABLES:
                    if cat not in found:
                        self.err("E_CONTRACT_ROW", "验收合同「交付物清单」缺少类别: %s" % cat, cpath)

        _, lines = find_section(sections, "签认")
        if lines is None:
            self.err("E_CONTRACT_ROW", "验收合同缺少「签认」章节", cpath)
        else:
            tables = parse_md_tables(lines)
            header, rows = find_table(tables, lambda h: any("角色" in c for c in h))
            if rows is None:
                self.err("E_CONTRACT_ROW", "验收合同「签认」缺少表格", cpath)
            else:
                role_idx = next(i for i, c in enumerate(header) if "角色" in c)
                name_idx = next((i for i, c in enumerate(header) if "姓名" in c or "agent" in c.lower()), None)
                if name_idx is None:
                    self.err("E_CONTRACT_ROW", "验收合同「签认」缺少姓名/agent 列", cpath)
                else:
                    found = {}
                    for row in rows:
                        if not any((c or "").strip() for c in row):
                            continue
                        if len(row) < len(header):
                            row = list(row) + [""] * (len(header) - len(row))
                        role = (row[role_idx] or "").strip()
                        if "合同 owner" in role:
                            found["owner"] = row[name_idx]
                        elif "独立审核者" in role:
                            found["reviewer"] = row[name_idx]
                        elif "人类验收人" in role:
                            found["human"] = row[name_idx]
                    owner = self.require_text(found.get("owner"), "合同签认 合同 owner", cpath)
                    reviewer = self.require_text(found.get("reviewer"), "合同签认 独立审核者", cpath)
                    if owner and self.report_owner and owner.strip().lower() != self.report_owner.strip().lower():
                        self.err("E_SCOPE_MISMATCH", "合同签认 owner 与报告 owner 不一致: %r vs %r" % (owner, self.report_owner), cpath)
                    if reviewer and owner and reviewer.strip().lower() == owner.strip().lower():
                        self.err("E_REVIEWER_INDEPENDENCE", "合同独立审核者不得与合同 owner 相同: %r" % reviewer, cpath)
                    self.contract_reviewer = reviewer
                    if "human" not in found:
                        self.err("E_CONTRACT_ROW", "验收合同「签认」缺少人类验收人（如适用）行", cpath)

        _, lines = find_section(sections, "交接例外授权")
        if lines is not None:
            tables = parse_md_tables(lines)
            _, rows = find_table(tables, lambda h: len(h) >= 2 and (any("字段" in c for c in h) or len(h) == 2))
            if rows is not None:
                self.contract_auth = table_to_kv(rows)
                self.contract_auth_present = True
        if self.review_stage == "handoff" and self.defect_counts["MAJOR"] > 0 and self.decision.get("pass") is True:
            if not self.contract_auth_present:
                self.err("E_HANDOFF_AUTH", "handoff 且 MAJOR>0 时验收合同缺少 §8 交接例外授权", cpath)
            else:
                auth = self.contract_auth
                authorizer = self.require_text(kv_get(auth, "授权人"), "交接授权 授权人", cpath, code="E_HANDOFF_AUTH")
                if authorizer and self.report_owner and authorizer.strip().lower() == self.report_owner.strip().lower():
                    self.err("E_HANDOFF_AUTH", "交接授权人不得与 owner 相同（需明确授权）: %r" % authorizer, cpath)
                at = kv_get(auth, "授权时间")
                due = kv_get(auth, "到期时间")
                dt_at = parse_flexible_dt(at or "")
                dt_due = parse_flexible_dt(due or "")
                if dt_at is None:
                    self.err("E_HANDOFF_AUTH", "交接授权 授权时间无效或为空: %r" % at, cpath)
                if dt_due is None:
                    self.err("E_HANDOFF_AUTH", "交接授权 到期时间无效或为空: %r" % due, cpath)
                if dt_at and dt_due and dt_due < dt_at:
                    self.err("E_HANDOFF_AUTH", "交接授权 到期时间早于授权时间", cpath)
                limit_raw = kv_get(auth, "MAJOR 上限", "MAJOR上限")
                limit = parse_int_cell(limit_raw or "")
                if limit is None or limit < 1 or limit > 2:
                    self.err("E_HANDOFF_AUTH", "交接授权 MAJOR 上限必须是 1–2，实际为 %r" % limit_raw, cpath)
                elif self.defect_counts["MAJOR"] > limit:
                    self.err("E_HANDOFF_AUTH", "未关闭 MAJOR=%d 超过交接授权上限 %d" % (self.defect_counts["MAJOR"], limit), cpath)
                self.require_text(kv_get(auth, "总体 owner", "总体owner"), "交接授权 总体 owner", cpath, code="E_HANDOFF_AUTH")
                self.require_text(kv_get(auth, "修复计划"), "交接授权 修复计划", cpath, code="E_HANDOFF_AUTH")

    def validate_blocked_out_of_scope(self) -> None:
        for did, card, rpath in self.blocked_non_required:
            matched = False
            for oos in self.contract_out_of_scope:
                if (card and (card in oos[0] or oos[0] in card)) or (did and did in oos[0]):
                    matched = True
                    break
            if not matched:
                self.err("E_REQUIRED_BLOCKED", "BLOCKED 缺陷 %s 标为非必需，但未在验收合同 Out of scope 列出" % did, rpath)

    def validate_handoff(self) -> None:
        if self.decision_path is None:
            return
        self.handoff_path = self.decision_path.parent / "handoff.md"
        hpath = self.handoff_path.relative_to(self.root).as_posix()
        self.checked["handoff"] = hpath
        if not self.handoff_path.is_file():
            self.err("E_MISSING", "缺少交接文档: %s" % hpath, hpath)
            return
        text = read_text_file(self.handoff_path)
        if not text.strip():
            self.err("E_BLANK", "交接文档为空: %s" % hpath, hpath)
            return
        if file_is_placeholder(self.handoff_path):
            self.err("E_PLACEHOLDER", "交接文档仍是占位模板: %s" % hpath, hpath)
        sections = split_sections(text)

        _, lines = find_section(sections, "基本信息")
        if lines is None:
            self.err("E_MISSING", "交接文档缺少「基本信息」章节", hpath)
        else:
            tables = parse_md_tables(lines)
            _, rows = find_table(tables, lambda h: len(h) >= 2 and (any("字段" in c for c in h) or len(h) == 2))
            if rows is None:
                self.err("E_MISSING", "交接文档「基本信息」缺少表格", hpath)
            else:
                kv = table_to_kv(rows)
                ls = self.require_text(kv_get(kv, "lane / slice", "lane/slice"), "交接 lane / slice", hpath)
                if ls:
                    parts = re.split(r"\s*/\s*", ls, maxsplit=1)
                    if len(parts) != 2:
                        self.err("E_SCOPE_MISMATCH", "交接 lane / slice 格式应为 lane / slice: %r" % ls, hpath)
                    else:
                        self.handoff_scope = (parts[0].strip().strip("`").strip(), parts[1].strip().strip("`").strip())
                        if self.decision_lane and self.decision_slice and self.handoff_scope != (self.decision_lane, self.decision_slice):
                            self.err("E_SCOPE_MISMATCH", "交接 lane/slice 与 decision 不一致: %r vs %r" % (self.handoff_scope, (self.decision_lane, self.decision_slice)), hpath)
                self.handoff_owner = self.require_text(kv_get(kv, "owner"), "交接 owner", hpath)
                self.handoff_baseline_head = self.require_sha(kv_get(kv, "基线 head"), "交接 基线 head", hpath)
                self.handoff_delivery_head = self.require_sha(kv_get(kv, "交付 head"), "交接 交付 head", hpath)
                self.require_text(kv_get(kv, "分支 / worktree", "分支/worktree"), "交接 分支 / worktree", hpath, allow_na=True)
                self.handoff_time = self.require_time(kv_get(kv, "交接时间"), "交接 交接时间", hpath)
                rs = self.require_text(kv_get(kv, "评审阶段"), "交接 评审阶段", hpath)
                if rs:
                    rs_norm = rs.strip().lower()
                    if rs_norm not in ("handoff", "acceptance"):
                        self.err("E_REVIEW_STAGE", "交接 评审阶段 必须是 handoff 或 acceptance，实际为 %r" % rs, hpath)
                    else:
                        self.handoff_review_stage = rs_norm
                gate = parse_gate_conclusion(kv_get(kv, "门控结论") or "")
                if gate is None:
                    self.err("E_PASS_MISMATCH", "交接 门控结论 无法解析（需 pass=...，BLOCKER=...，MAJOR=...，BLOCKED=...）: %r" % kv_get(kv, "门控结论"), hpath)
                else:
                    self.handoff_gate = gate
                    if isinstance(self.decision.get("pass"), bool) and gate["pass"] != self.decision.get("pass"):
                        self.err("E_PASS_MISMATCH", "交接 门控结论 pass 与 decision.pass 不一致", hpath)
                    for key in ("blocker_count", "major_count", "blocked_count"):
                        if isinstance(self.decision.get(key), int) and gate[key] != self.decision.get(key):
                            self.err("E_COUNT_MISMATCH", "交接 门控结论 %s=%d 与 decision.%s=%d 不一致" % (key, gate[key], key, self.decision.get(key)), hpath)
                if self.handoff_owner and self.report_owner and self.handoff_owner.strip().lower() != self.report_owner.strip().lower():
                    self.err("E_SCOPE_MISMATCH", "交接 owner 与报告 owner 不一致: %r vs %r" % (self.handoff_owner, self.report_owner), hpath)
                if self.handoff_baseline_head and self.report_baseline_head and not sha_match(self.handoff_baseline_head, self.report_baseline_head):
                    self.err("E_HEAD_MISMATCH", "交接 基线 head 与报告 基线 head 不一致: %s vs %s" % (self.handoff_baseline_head, self.report_baseline_head), hpath)
                if self.handoff_delivery_head and self.decision_head and not sha_match(self.handoff_delivery_head, self.decision_head):
                    self.err("E_HEAD_MISMATCH", "交接 交付 head 与 decision.head 不一致: %s vs %s" % (self.handoff_delivery_head, self.decision_head), hpath)
                if self.handoff_time and self.decision_time and self.handoff_time < self.decision_time:
                    self.err("E_TIME_ORDER", "交接时间早于 decision.timestamp", hpath)
                if self.handoff_review_stage and self.decision_review_stage and self.handoff_review_stage != self.decision_review_stage:
                    self.err("E_REVIEW_STAGE", "交接 评审阶段 与 decision.review_stage 不一致: %s vs %s" % (self.handoff_review_stage, self.decision_review_stage), hpath)

        _, lines = find_section(sections, "改动文件")
        if lines is None:
            self.err("E_CHANGED_FILES", "交接文档缺少「改动文件」章节", hpath)
        else:
            block = extract_code_block(lines)
            files: List[str] = []
            for line in block:
                s = line.strip()
                if not s:
                    continue
                if has_placeholder(s):
                    self.err("E_PLACEHOLDER", "交接 改动文件 仍为占位: %r" % s, hpath)
                    continue
                norm = normalize_rel_path(s)
                resolve_rel_inside(self.root, norm)
                files.append(norm)
            # dedupe preserving order
            seen = set()
            self.changed_files = [f for f in files if not (f in seen or seen.add(f))]
            if self.decision.get("pass") is True and not self.changed_files:
                self.err("E_CHANGED_FILES", "pass=true 但交接 改动文件 为空", hpath)

        _, lines = find_section(sections, "决策日志")
        if lines is None:
            self.err("E_MISSING", "交接文档缺少「决策日志」章节", hpath)
        else:
            text_block = "\n".join(lines)
            tok = extract_path_token(text_block, ".tsv")
            if not tok:
                self.err("E_MISSING", "交接 §7 决策日志 未给出 decision-log.tsv 路径", hpath)
            else:
                self.handoff_decision_log_ref = tok

    def validate_decision_log(self) -> None:
        if self.decision_path is None:
            return
        self.decision_log_path = self.decision_path.parent / "decision-log.tsv"
        dpath = self.decision_log_path.relative_to(self.root).as_posix()
        self.checked["decision_log"] = dpath
        if not self.decision_log_path.is_file():
            self.err("E_MISSING", "缺少决策日志: %s" % dpath, dpath)
            return
        text = read_text_file(self.decision_log_path)
        if not text.strip():
            self.err("E_BLANK", "决策日志为空: %s" % dpath, dpath)
            return
        if file_is_placeholder(self.decision_log_path):
            self.err("E_PLACEHOLDER", "决策日志仍是占位模板: %s" % dpath, dpath)
        lines = [ln for ln in text.splitlines() if ln.strip()]
        header = [c.strip() for c in lines[0].split("\t")]
        if header != DECISION_LOG_HEADER:
            self.err("E_SCHEMA", "决策日志表头应为 %s，实际为 %s" % (DECISION_LOG_HEADER, header), dpath)
            return
        if len(lines) < 2:
            self.err("E_BLANK", "决策日志没有数据行", dpath)
            return
        for i, ln in enumerate(lines[1:], start=2):
            cols = ln.split("\t")
            if len(cols) != len(DECISION_LOG_HEADER):
                self.err("E_SCHEMA", "决策日志第 %d 行列数应为 %d，实际为 %d" % (i, len(DECISION_LOG_HEADER), len(cols)), dpath)
                continue
            ts = self.require_time(cols[0], "决策日志第 %d 行 ts" % i, dpath)
            for j, name in enumerate(DECISION_LOG_HEADER[1:], start=1):
                self.require_text(cols[j], "决策日志第 %d 行 %s" % (i, name), dpath)
            tok = extract_path_token(cols[4])
            if tok:
                resolved = self.resolve_evidence_path(tok)
                if not resolved.exists():
                    self.err("E_EVIDENCE_MISSING", "决策日志第 %d 行 evidence 路径不存在: %s" % (i, tok), dpath)
                elif resolved.is_file() and (resolved.stat().st_size == 0 or file_is_placeholder(resolved)):
                    self.err("E_EVIDENCE_EMPTY", "决策日志第 %d 行 evidence 为空/占位: %s" % (i, tok), dpath)
        if self.handoff_decision_log_ref:
            try:
                ref = resolve_rel_inside(self.root, self.handoff_decision_log_ref)
                if ref != self.decision_log_path:
                    self.err("E_SCOPE_MISMATCH", "交接 §7 决策日志路径与同目录 decision-log.tsv 不一致: %s" % self.handoff_decision_log_ref, dpath)
            except InputError:
                raise

    def validate_ledger(self) -> None:
        if self.args.ledger:
            self.ledger_path = resolve_cli_path(self.root, self.args.ledger)
        elif self.report_ledger_ref:
            self.ledger_path = resolve_rel_inside(self.root, self.report_ledger_ref)
        if self.ledger_path is None:
            if self.decision.get("pass") is True and self.defect_rows > 0:
                self.err("E_LEDGER_MISSING", "存在缺陷记录但未提供 lessons-ledger.tsv")
            else:
                self.warn("未提供 lessons-ledger.tsv，跳过复发闭环校验")
            return
        lpath = self.ledger_path.relative_to(self.root).as_posix()
        self.checked["ledger"] = lpath
        if not self.ledger_path.is_file():
            self.err("E_MISSING", "缺少 lessons-ledger.tsv: %s" % lpath, lpath)
            return
        text = read_text_file(self.ledger_path)
        if not text.strip():
            self.err("E_BLANK", "lessons-ledger.tsv 为空: %s" % lpath, lpath)
            return
        if file_is_placeholder(self.ledger_path):
            self.err("E_PLACEHOLDER", "lessons-ledger.tsv 仍是占位模板: %s" % lpath, lpath)
        lines = [ln for ln in text.splitlines() if ln.strip()]
        header = [c.strip() for c in lines[0].split("\t")]
        if header != LEDGER_HEADER:
            self.err("E_LEDGER_HEADER", "lessons-ledger.tsv 表头应为 %s，实际为 %s" % (LEDGER_HEADER, header), lpath)
            return
        if len(lines) < 2:
            self.err("E_LEDGER_ROW", "lessons-ledger.tsv 没有数据行", lpath)
            return
        seen_ids = set()
        rows = []
        for i, ln in enumerate(lines[1:], start=2):
            cols = ln.split("\t")
            if len(cols) != len(LEDGER_HEADER):
                self.err("E_LEDGER_ROW", "lessons-ledger.tsv 第 %d 行列数应为 %d，实际为 %d" % (i, len(LEDGER_HEADER), len(cols)), lpath)
                continue
            row = dict(zip(LEDGER_HEADER, cols))
            rows.append((i, row))
            lid = self.require_text(row["lesson_id"], "ledger 第 %d 行 lesson_id" % i, lpath)
            if lid:
                if lid in seen_ids:
                    self.err("E_LEDGER_ROW", "lessons-ledger.tsv lesson_id 重复: %s" % lid, lpath)
                seen_ids.add(lid)
            date_s = (row["date"] or "").strip()
            if not DATE_RE.match(date_s):
                self.err("E_LEDGER_ROW", "lessons-ledger.tsv 第 %d 行 date 应为 YYYY-MM-DD: %r" % (i, date_s), lpath)
            else:
                try:
                    datetime.strptime(date_s, "%Y-%m-%d")
                except ValueError:
                    self.err("E_LEDGER_ROW", "lessons-ledger.tsv 第 %d 行 date 无效: %r" % (i, date_s), lpath)
            for field in ("source", "defect", "root_cause", "fix_layer", "landing", "owner"):
                self.require_text(row[field], "ledger 第 %d 行 %s" % (i, field), lpath)
            status = (row["status"] or "").strip().lower()
            if status not in ("open", "in-progress", "done", "verified"):
                self.err("E_LEDGER_ROW", "lessons-ledger.tsv 第 %d 行 status 无效: %r" % (i, row["status"]), lpath)
                continue
            fix_layer = row["fix_layer"] or ""
            if not re.search(r"[①②③④⑤]", fix_layer):
                self.err("E_LEDGER_ROW", "lessons-ledger.tsv 第 %d 行 fix_layer 需含 ①–⑤ 固化落点: %r" % (i, fix_layer), lpath)
            verified_by = (row["verified_by"] or "").strip()
            evidence = (row["evidence"] or "").strip()
            if status in ("verified", "done"):
                if not verified_by or has_placeholder(verified_by):
                    self.err("E_LEDGER_UNVERIFIED", "lessons-ledger.tsv 第 %d 行 %s 缺少有效 verified_by" % (i, status), lpath)
                if not evidence or has_placeholder(evidence):
                    self.err("E_LEDGER_UNVERIFIED", "lessons-ledger.tsv 第 %d 行 %s 缺少有效 evidence" % (i, status), lpath)
                if not re.search(r"[①②]", fix_layer):
                    self.err("E_LEDGER_LAYER", "lessons-ledger.tsv 第 %d 行 %s 的 fix_layer 未落 ①代码库结构/②CI 硬约束（只写 rules/skills/模板不算固化完成）: %r" % (i, status, fix_layer), lpath)
                tok = extract_path_token(evidence)
                if tok:
                    resolved = self.resolve_evidence_path(tok)
                    if not resolved.exists():
                        self.err("E_EVIDENCE_MISSING", "lessons-ledger.tsv 第 %d 行 evidence 路径不存在: %s" % (i, tok), lpath)
                    elif resolved.is_file() and (resolved.stat().st_size == 0 or file_is_placeholder(resolved)):
                        self.err("E_EVIDENCE_EMPTY", "lessons-ledger.tsv 第 %d 行 evidence 为空/占位: %s" % (i, tok), lpath)
            else:
                if verified_by and has_placeholder(verified_by):
                    self.err("E_PLACEHOLDER", "lessons-ledger.tsv 第 %d 行 verified_by 仍为占位" % i, lpath)
                if evidence and has_placeholder(evidence):
                    self.err("E_PLACEHOLDER", "lessons-ledger.tsv 第 %d 行 evidence 仍为占位" % i, lpath)
        self.ledger_rows = len(rows)
        # recurrence: same root_cause repeated, no hard layer, at least one unresolved
        groups: Dict[str, List[Tuple[int, Dict[str, str]]]] = {}
        for i, row in rows:
            key = re.sub(r"\s+", "", (row.get("root_cause") or "").strip().lower())
            if key:
                groups.setdefault(key, []).append((i, row))
        for key, items in groups.items():
            if len(items) < 2:
                continue
            hard = any(re.search(r"[①②]", (r.get("fix_layer") or "")) for _, r in items)
            unresolved = any((r.get("status") or "").strip().lower() in ("open", "in-progress", "done") for _, r in items)
            if not hard and unresolved:
                ids = ", ".join((r.get("lesson_id") or "?").strip() for _, r in items)
                self.err("E_LEDGER_RECURRENCE", "同一 root_cause 重复出现且未落 ①/② 硬约束: %s" % ids, lpath)

    def validate_ownership(self) -> None:
        if self.args.ownership:
            self.ownership_path = resolve_cli_path(self.root, self.args.ownership)
        else:
            self.ownership_path = resolve_rel_inside(self.root, "ownership.tsv")
        if not self.ownership_path.is_file():
            if self.decision.get("pass") is True:
                self.err("E_OWNERSHIP_MISSING", "pass=true 但缺少所有权表 ownership.tsv（或 --ownership）")
            else:
                self.warn("未提供 ownership.tsv，跳过改动文件所有权校验")
            return
        opath = self.ownership_path.relative_to(self.root).as_posix()
        self.checked["ownership"] = opath
        text = read_text_file(self.ownership_path)
        if not text.strip():
            self.err("E_OWNERSHIP_TABLE", "ownership.tsv 为空: %s" % opath, opath)
            return
        if file_is_placeholder(self.ownership_path):
            self.err("E_PLACEHOLDER", "ownership.tsv 仍是占位模板: %s" % opath, opath)
        lines = [ln for ln in text.splitlines() if ln.strip()]
        header = [c.strip() for c in lines[0].split("\t")]
        if header[:3] != OWNERSHIP_HEADER[:3]:
            self.err("E_OWNERSHIP_TABLE", "ownership.tsv 表头应含 %s，实际为 %s" % (OWNERSHIP_HEADER[:3], header), opath)
            return
        patterns = []
        seen_patterns = set()
        for i, ln in enumerate(lines[1:], start=2):
            cols = ln.split("\t")
            if len(cols) < 3:
                self.err("E_OWNERSHIP_TABLE", "ownership.tsv 第 %d 行列数不足" % i, opath)
                continue
            pat_raw = (cols[0] or "").strip()
            if has_placeholder(pat_raw):
                self.err("E_PLACEHOLDER", "ownership.tsv 第 %d 行 path_pattern 仍为占位: %r" % (i, pat_raw), opath)
                continue
            pat = normalize_rel_path(pat_raw)
            if pat in seen_patterns:
                self.err("E_OWNERSHIP_TABLE", "ownership.tsv 第 %d 行 path_pattern 重复: %s" % (i, pat), opath)
                continue
            seen_patterns.add(pat)
            owner = self.require_text(cols[1], "ownership.tsv 第 %d 行 owner" % i, opath)
            kind = (cols[2] or "").strip().lower()
            if kind not in ("lane", "public"):
                self.err("E_OWNERSHIP_TABLE", "ownership.tsv 第 %d 行 kind 必须是 lane/public，实际为 %r" % (i, cols[2]), opath)
                continue
            if owner:
                patterns.append((pat, owner, kind, glob_to_regex(pat)))
        self.ownership_rows = len(patterns)
        if not patterns:
            self.err("E_OWNERSHIP_TABLE", "ownership.tsv 没有有效所有权行", opath)
            return
        targets: List[str] = []
        for f in list(self.changed_files) + list(self.gate_artifact_files):
            if f not in targets:
                targets.append(f)
        for p in (self.decision_path, self.report_path, self.contract_path, self.handoff_path, self.decision_log_path):
            if p is not None and p.exists():
                rel = p.relative_to(self.root).as_posix()
                if rel not in targets:
                    targets.append(rel)
        for _, resolved in self.evidence_resolved:
            if resolved.exists():
                rel = resolved.relative_to(self.root).as_posix()
                if rel not in targets:
                    targets.append(rel)
        for f in targets:
            matches = [p for p in patterns if p[3].match(f)]
            if not matches:
                self.err("E_OWNERSHIP_UNCLAIMED", "改动/交付文件未匹配任何所有权模式: %s" % f, opath)
                continue
            if len(matches) > 1:
                owners = ", ".join("%s(%s)" % (m[1], m[0]) for m in matches)
                self.err("E_OWNERSHIP_CONFLICT", "改动/交付文件匹配多个所有权模式（多人同路径冲突）: %s -> %s" % (f, owners), opath)
                continue
            pat, owner, kind, _ = matches[0]
            if self.report_owner and owner.strip().lower() != self.report_owner.strip().lower():
                self.err("E_OWNERSHIP_OUT_OF_LANE", "改动/交付文件 %s 属于 %s（%s），但报告 owner 是 %s" % (f, owner, kind, self.report_owner), opath)

    def _allowed_gate_artifact_paths(self) -> List[str]:
        allowed: List[str] = []
        if self.decision_path is not None:
            try:
                allowed.append(self.decision_path.parent.relative_to(self.root).as_posix() + "/")
            except ValueError:
                pass
        for p in (self.ledger_path, self.ownership_path):
            if p is not None:
                try:
                    allowed.append(p.relative_to(self.root).as_posix())
                except ValueError:
                    pass
        if self.report_feature_map_ref:
            tok = extract_path_token(self.report_feature_map_ref, ".tsv")
            if tok:
                allowed.append(normalize_rel_path(tok))
        return allowed

    def _is_allowed_gate_artifact(self, rel: str, allowed: Sequence[str]) -> bool:
        for a in allowed:
            if a.endswith("/") and rel.startswith(a):
                return True
            if rel == a:
                return True
        return False

    def validate_git_checks(self) -> None:
        if not self.git_repo:
            self.warn("未检测到 .git，跳过提交跟踪/真实 diff/提交时间核对（head 仅按 --expected-head 核对）")
            return
        repo_head = self.actual_head or git_rev_parse(self.root, "HEAD")
        if not repo_head:
            self.warn("无法读取 git HEAD，跳过提交跟踪/真实 diff/提交时间核对")
            return
        subject = self.decision_head
        if not subject:
            return
        if not git_commit_exists(self.root, subject):
            self.err("E_HEAD_MISMATCH", "decision.head 不是本仓提交: %s" % subject, str(self.decision_path))
            return
        p = run_git(self.root, ["merge-base", "--is-ancestor", subject, repo_head])
        if p is None or p.returncode != 0:
            self.err("E_HEAD_MISMATCH", "decision.head 不在当前提交历史中（不是 HEAD 的祖先）: %s" % subject, str(self.decision_path))
            return
        if sha_match(subject, repo_head):
            self.err("E_HEAD_CIRCULAR", "decision.head 等于包含报告的当前提交 %s；报告不能引用自身提交 SHA，请先提交被测版本，再提交报告/证据并引用被测 head" % repo_head, str(self.decision_path))
        else:
            diff = git_diff_names(self.root, subject, repo_head)
            if diff is not None:
                allowed = self._allowed_gate_artifact_paths()
                bad = [f for f in diff if not self._is_allowed_gate_artifact(f, allowed)]
                if bad:
                    self.err("E_STALE", "被测 head 之后还有非报告/证据改动，需重新测试并更新 head: %s" % ", ".join(bad[:5]), str(self.decision_path))
                self.gate_artifact_files = diff
        self.checked["git_checks"] = True
        # tracked files at the report/evidence commit (repo HEAD)
        tracked_targets: List[Tuple[str, Path]] = []
        if self.decision_path:
            tracked_targets.append(("decision", self.decision_path))
        if self.report_path:
            tracked_targets.append(("report", self.report_path))
        if self.contract_path:
            tracked_targets.append(("contract", self.contract_path))
        if self.handoff_path:
            tracked_targets.append(("handoff", self.handoff_path))
        if self.decision_log_path:
            tracked_targets.append(("decision_log", self.decision_log_path))
        if self.ledger_path:
            tracked_targets.append(("ledger", self.ledger_path))
        if self.ownership_path:
            tracked_targets.append(("ownership", self.ownership_path))
        for rel, resolved in self.evidence_resolved:
            tracked_targets.append(("evidence", resolved))
        if self.report_feature_map_ref:
            tok = extract_path_token(self.report_feature_map_ref, ".tsv")
            if tok:
                try:
                    fp = self.resolve_evidence_path(tok)
                    if fp.exists():
                        tracked_targets.append(("feature_map", fp))
                except InputError:
                    pass
        seen = set()
        for label, resolved in tracked_targets:
            if not resolved.exists():
                continue
            rel = resolved.relative_to(self.root).as_posix()
            if rel in seen:
                continue
            seen.add(rel)
            tracked = git_tracked_at_head(self.root, repo_head, rel)
            if tracked is False:
                self.err("E_EVIDENCE_UNTRACKED", "%s 未包含在 head 提交中: %s" % (label, rel), rel)
            elif tracked is None:
                self.warn("无法核对 %s 是否在 head 提交中: %s" % (label, rel))
        # commit time vs decision timestamp (tested subject commit)
        ctime = git_commit_time(self.root, subject)
        if ctime and self.decision_time:
            if (ctime - self.decision_time).total_seconds() > 300:
                self.err("E_STALE", "decision.timestamp 早于被测 head 提交时间超过 5 分钟（疑似旧决定复用）", str(self.decision_path))
        # git diff vs handoff changed files (baseline..subject)
        baseline = self.report_baseline_head or self.handoff_baseline_head or self.contract_baseline_head
        if baseline and git_commit_exists(self.root, baseline):
            diff = git_diff_names(self.root, baseline, subject)
            if diff is not None:
                diff_set = set(diff)
                hand_set = set(self.changed_files)
                if diff_set != hand_set:
                    missing = sorted(diff_set - hand_set)
                    extra = sorted(hand_set - diff_set)
                    msg = "交接改动文件与 git diff 不一致"
                    if missing:
                        msg += "；漏列: %s" % ", ".join(missing[:5])
                    if extra:
                        msg += "；多列: %s" % ", ".join(extra[:5])
                    self.err("E_CHANGED_FILES_MISMATCH", msg, str(self.handoff_path))
        else:
            self.warn("无法核对 git diff（基线 head 不是本仓提交）")

    def run(self) -> int:
        self.validate_decision()
        self.validate_report()
        self.validate_contract()
        self.validate_applicability_consistency()
        self.validate_blocked_out_of_scope()
        self.validate_handoff()
        self.validate_decision_log()
        self.validate_ledger()
        self.validate_ownership()
        self.validate_git_checks()
        # final cross checks
        if self.report_reviewer and self.report_owner and self.report_reviewer.strip().lower() == self.report_owner.strip().lower():
            self.err("E_REVIEWER_INDEPENDENCE", "审核者不得与 owner 相同")
        if self.decision.get("pass") is True:
            if self.report_pass is False:
                self.err("E_PASS_MISMATCH", "decision.pass=true 但报告 §8 pass=false")
            if "硬约束 HC-01～HC-14" not in self.applicability_na and self.decision_hard_constraints_green is not True:
                self.err("E_HARD_CONSTRAINTS", "pass=true 时 hard_constraints_green 必须为 true")
        if self.errors:
            return 1
        if self.decision.get("pass") is False:
            return 3
        return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="fence_gate.py",
        description="Engineering Fence gate validator (stdlib only; never executes input commands).",
    )
    p.add_argument("--root", default=".", help="project root (default: .)")
    p.add_argument("--decision", required=True, help="path to QUALITY_GATE_DECISION.json (relative to root or inside root)")
    p.add_argument("--expected-head", default=None, help="expected delivery head SHA (default: git HEAD)")
    p.add_argument("--ledger", default=None, help="path to lessons-ledger.tsv (default: report §7.1)")
    p.add_argument("--ownership", default=None, help="path to ownership.tsv (default: <root>/ownership.tsv)")
    p.add_argument("--json", action="store_true", dest="json_output", help="print machine-readable JSON")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args(argv)
    root = Path(args.root).resolve(strict=False)
    if not root.is_dir():
        print("输入错误: --root 不是目录: %s" % root, file=sys.stderr)
        return 2
    validator = Validator(root, args)
    try:
        code = validator.run()
    except InputError as exc:
        payload = {
            "ok": False,
            "exit_code": 2,
            "gate_pass": None,
            "review_stage": None,
            "business_acceptance": "not_determined",
            "errors": [{"code": exc.code, "message": exc.message, **({"path": exc.path} if exc.path else {})}],
            "warnings": [],
            "checked": {},
        }
        if args.json_output:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("结论: INPUT_ERROR（输入/用法/安全错误）")
            print("business_acceptance: not_determined")
            print("- [%s] %s%s" % (exc.code, exc.message, (" (%s)" % exc.path) if exc.path else ""))
        return 2
    gate_pass = validator.decision.get("pass") if isinstance(validator.decision.get("pass"), bool) else None
    payload = {
        "ok": code == 0,
        "exit_code": code,
        "gate_pass": gate_pass,
        "review_stage": validator.review_stage,
        "business_acceptance": "not_determined",
        "errors": validator.errors,
        "warnings": validator.warnings,
        "checked": validator.checked,
    }
    if args.json_output:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if code == 0:
            print("结论: MATERIALS_OK（材料自洽且声明 pass=true；仅表示可进入人工审核，不代表业务验收/合并批准）")
        elif code == 3:
            print("结论: GATE_CLOSED（声明 pass=false 且材料结构自洽；需修复后重审）")
        else:
            print("结论: GATE_REJECTED（门禁拒绝）")
        print("gate_pass: %s" % str(gate_pass).lower())
        print("review_stage: %s" % validator.review_stage)
        print("business_acceptance: not_determined（机器校验不等于业务验收/合并批准）")
        if validator.errors:
            print("errors:")
            for e in validator.errors:
                print("- [%s] %s%s" % (e["code"], e["message"], (" (%s)" % e["path"]) if e.get("path") else ""))
        if validator.warnings:
            print("warnings:")
            for w in validator.warnings:
                print("- %s" % w)
    return code


if __name__ == "__main__":
    sys.exit(main())
