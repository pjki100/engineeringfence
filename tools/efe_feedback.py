#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EFE sanitized upstream RSI feedback helper (Python 3.10+ standard library only).

Purpose
-------
Any project using Engineering Fence (EFE) can package a generic, sanitized
improvement discovered in that project and feed it back to the public upstream
repository ``pjki100/engineeringfence`` (O10). The tool is offline-first and
does NOT contact the network by default.

Default behavior
----------------
1. Read ``feedback-input.json`` or ``lessons-ledger.tsv`` from the project root
   (or an explicit project-relative path).
2. Validate required fields and run strict sanitization/boundary checks:
   private/absolute paths, internal codes, real project/customer/person data,
   credentials, raw business data and out-of-bounds patch paths are rejected.
3. Write a sanitized review package to ``efe-output/feedback/``:
   ``feedback.md``, ``feedback.json``, ``minimal-repro.md``,
   ``regression-case.md``, ``patch-summary.md``, ``pr-body.md``,
   ``pending-human.md`` and optional ``patch.diff``.
4. Stop at human review by default: no git push, no PR, no merge, no main
   change. Only when a human explicitly passes ``--authorized-submit`` and
   ``--human-confirmed`` may the tool call the logged-in ``gh`` CLI to open a
   public PR against ``pjki100/engineeringfence`` (fork fallback when the
   account has no write permission; local patch + pending status otherwise).

Exit codes
----------
0  sanitized package generated (pending human), dry-run plan, or PR opened
1  rejected / blocked (sanitization failure, missing input/fields, submission
   blocked; no submittable content is left behind)
2  usage / IO / invalid JSON / output path escape
3  no_upstream_change (nothing to submit; no patch/PR fabricated)
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

TOOL_NAME = "efe_feedback"
TOOL_VERSION = "1.0.0"
UPSTREAM_REPO = "pjki100/engineeringfence"
DEFAULT_BASE = "main"
DEFAULT_OUT = "efe-output/feedback"
DEFAULT_GH = "gh"

EXIT_OK = 0
EXIT_BLOCKED = 1
EXIT_ERROR = 2
EXIT_NO_CHANGE = 3

OUTPUT_FILES = (
    "feedback.md",
    "feedback.json",
    "patch.diff",
    "patch-summary.md",
    "minimal-repro.md",
    "regression-case.md",
    "pr-body.md",
    "pending-human.md",
)
STALE_FILES = OUTPUT_FILES + ("rejected.json",)

MAX_TEXT_BYTES = 128 * 1024
MAX_PATCH_BYTES = 512 * 1024

ALLOWED_TOP_DIRS = {
    "tools",
    "profiles",
    "skills",
    "templates",
    "docs",
    "tests",
    "examples",
    ".github",
}
ALLOWED_ROOT_FILES = {
    "plugin.json",
    "README.md",
    "LICENSE",
    ".gitattributes",
    "fence-diagram.html",
}
FORBIDDEN_PREFIXES = ("skills/workbuddy/",)

ALLOWED_CODE_PREFIXES = {
    "UTF",
    "ISO",
    "SHA",
    "AES",
    "RSA",
    "TLS",
    "HTTP",
    "API",
    "EFE",
    "HC",
    "AD",
    "SIM",
    "L",
    "O",
    "D",
    "G",
    "S",
    "P",
    "UI",
    "PC",
    "CI",
    "SQL",
    "JSON",
    "YAML",
    "CSV",
    "TSV",
    "PNG",
    "JPG",
    "GIF",
    "MP",
    "JS",
    "TS",
    "PY",
    "ID",
    "OA",
    "DB",
    "OS",
}

ALLOWED_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "example.invalid",
}

ALLOWED_INPUT_KEYS = {
    "schema_version",
    "discovery",
    "root_cause",
    "minimal_repro",
    "regression_case",
    "rule_change",
    "verification",
    "retest",
    "patch_path",
    "patch_summary",
    "change_files",
    "no_upstream_change",
    "rationale",
    "absorption",
    "version",
    "sanitization_notes",
    "lessons",
    "lesson_id",
    "branch",
}

SENSITIVE_INPUT_KEYS = {
    "owner",
    "author",
    "reviewer",
    "verified_by",
    "customer",
    "client",
    "patient",
    "patient_name",
    "employee",
    "real_name",
    "name",
    "company",
    "project",
    "project_name",
    "email",
    "phone",
    "mobile",
    "id_card",
    "address",
    "barcode",
    "token",
    "password",
    "secret",
    "api_key",
    "apikey",
    "credential",
    "credentials",
    "private_key",
    "access_key",
    "cookie",
    "authorization",
    "raw_data",
    "business_data",
    "dataset",
    "samples",
    "rows",
    "records",
    "database_url",
    "connection_string",
    "internal_code",
    "codename",
    "source_path",
    "root_path",
}

LEDGER_REQUIRED_COLUMNS = {
    "lesson_id",
    "defect",
    "root_cause",
    "fix_layer",
    "landing",
    "status",
}

DEFAULT_ABSORPTION = (
    "上游合并后随插件/模板版本吸收；接入项目升级后复跑相关检查与回归用例。"
)
DEFAULT_SANITIZATION_NOTE = (
    "自动扫描通过：私有路径、内部代号、真实项目/客户/人员数据、凭据、"
    "原始业务数据、越界改动路径与二进制 patch 规则均未命中；仍需人工复核确认。"
)
DEFAULT_RULES_CHECKED = [
    "private_path",
    "private_network",
    "internal_code",
    "credential",
    "personal_data",
    "raw_business_data",
    "sensitive_field",
    "out_of_bounds",
    "invalid_patch",
    "binary_patch",
]

PLACEHOLDER_VALUES = {
    "",
    "tbd",
    "todo",
    "n/a",
    "na",
    "none",
    "null",
    "undefined",
    "true",
    "false",
    "example",
    "sample",
    "demo",
    "test",
    "placeholder",
    "owner",
    "reviewer",
    "owner-auth",
    "reviewer-lead",
    "ci-fixture",
    "redacted",
    "xxx",
    "待定",
    "待补",
    "占位",
    "示例",
    "示例项目",
    "示例客户",
    "某某",
}
PLACEHOLDER_PREFIXES = ("示例", "example", "demo", "placeholder", "sample")
SAFE_ROLE_WORDS = {"负责人", "审核人", "开发", "测试", "owner", "reviewer"}

RE_DRIVE_PATH = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/](?![\\/])")
RE_UNC_PATH = re.compile(r"\\\\[A-Za-z0-9_.-]+\\[A-Za-z0-9_.$-]+")
RE_UNIX_PRIVATE_PATH = re.compile(
    r"(?<![\w.-])/(?:home|Users|root|mnt|Volumes|private)/[\w.-]+"
)
RE_TILDE_PATH = re.compile(r"(?<![\w.-])~[/][\w.-]+")
RE_PARENT_TRAVERSAL = re.compile(r"(?m)(?:^|[\s\"'=,:])\.\.[\\/]")
RE_FILE_URI = re.compile(r"(?i)\bfile:[/]{2}")
RE_SENSITIVE_SYSTEM_PATH = re.compile(
    r"(?i)(?:AppData[\\/]|Documents\s+and\s+Settings|\.ssh[\\/]|\.aws[\\/]|id[_]rsa\b)"
)

RE_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
RE_PHONE_CN = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
RE_ID_CN = re.compile(
    r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)"
)
RE_LONG_DIGITS = re.compile(r"(?<![\w.-])\d{11,}(?![\w.-])")
RE_PRIVATE_IP = re.compile(
    r"(?<!\d)(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|"
    r"172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|169\.254\.\d{1,3}\.\d{1,3})(?!\d)"
)
RE_INTERNAL_HOST = re.compile(
    r"(?i)\b[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.(?:internal|local|corp|lan|intra|home)\b"
)

RE_SECRET_PREFIX = re.compile(
    r"(?i)\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}|"
    r"AIza[0-9A-Za-z_-]{30,}|xox[baprs]-[A-Za-z0-9-]{10,})\b"
)
RE_PRIVATE_KEY_BLOCK = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
RE_JWT = re.compile(
    r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"
)
RE_URL_CREDENTIALS = re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:[^/\s@]+@")
RE_BEARER = re.compile(r"(?i)\b(?:Bearer|Basic)\s+[A-Za-z0-9._+/=-]{12,}")
RE_LABELED_SECRET_KEY = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|apikey|"
    r"access[_-]?key|secret[_-]?key|private[_-]?key|client[_-]?secret|"
    r"auth[_-]?token|authorization|cookie)\b[ \t]*[:=][ \t]*"
)
RE_SAFE_SECRET_VALUES = {
    "application/json",
    "text/plain",
    "utf-8",
    "bearer",
    "basic",
    "true",
    "false",
    "none",
    "null",
}

RE_INTERNAL_CODE = re.compile(
    r"(?<![A-Za-z0-9_])[A-Z]{2,}[A-Z0-9]{0,8}-\d{1,6}(?![A-Za-z0-9_])"
)
RE_CAPY_ID = re.compile(r"\b(?:jam|user|subagent|thread)_[A-Za-z0-9]{10,}\b")
RE_CODENAME_LABEL = re.compile(
    r"(?i)(?:内部代号|项目代号|代号|codename|project\s+code|internal\s+code)\s*[:：=]\s*([^\s,，;；]+)"
)
RE_PERSON_LABEL = re.compile(
    r"(?i)(患者姓名|患者|姓名|客户名称|客户|联系人|负责人|审核人|医生|员工姓名|真实姓名|"
    r"company|customer|patient|client)\s*[:：=]\s*([^\s,，;；]+)"
)
RE_BUSINESS_LABEL = re.compile(
    r"(?i)(条码|病历号|住院号|门诊号|就诊卡号|身份证号?|银行卡号?|订单号|流水号|处方号|"
    r"患者ID|患者编号|barcode|medical\s+record(?:\s+no)?|patient\s+id|order\s+id|"
    r"invoice(?:\s+no)?)\s*[:：=]\s*([A-Za-z0-9-]{3,})"
)

RE_BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{2,80}$")
RE_REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
RE_GH_LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
RE_PR_URL = re.compile(
    r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)"
)
RE_PATCH_DIFF_GIT = re.compile(r"^diff --git a/(.+?) b/(.+)$", re.MULTILINE)
RE_PATCH_OLD = re.compile(r"^--- (?:a/)?(.+)$", re.MULTILINE)
RE_PATCH_NEW = re.compile(r"^\+\+\+ (?:b/)?(.+)$", re.MULTILINE)
RE_PATCH_RENAME = re.compile(r"^(?:rename|copy) (?:from|to) (.+)$", re.MULTILINE)
RE_LESSON_ID = re.compile(r"^L-\d{1,6}$")


class FeedbackError(Exception):
    def __init__(self, code: str, message: str, exit_code: int = EXIT_ERROR):
        super().__init__(message)
        self.code = code
        self.message = message
        self.exit_code = exit_code


@dataclass
class Finding:
    rule: str
    field: str
    message: str

    def to_dict(self) -> Dict[str, str]:
        return {"rule": self.rule, "field": self.field, "message": self.message}


@dataclass
class PatchInfo:
    text: str
    files: List[str] = field(default_factory=list)
    added_lines: int = 0
    removed_lines: int = 0


@dataclass
class SubmissionResult:
    ok: bool
    status: str
    error: str = ""
    gh_called: bool = False
    upstream_access: str = "not_authorized"
    fork_repo: str = ""
    pr_url: str = ""
    head: str = ""
    branch_pushed: bool = False
    title: str = ""
    checkout_mode: str = ""


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")


def write_text_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def write_json_lf(path: Path, data: Any) -> None:
    write_text_lf(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve(strict=False).relative_to(parent.resolve(strict=False))
        return True
    except ValueError:
        return False


def normalize_out_arg(value: str) -> str:
    s = value.strip().replace("\\", "/")
    if not s or s.startswith("/") or re.match(r"^[A-Za-z]:", s) or s.startswith("//"):
        raise FeedbackError("E_OUT", "--out 必须是 --root 内的相对目录")
    parts = [p for p in s.split("/") if p not in ("", ".")]
    if not parts or ".." in parts:
        raise FeedbackError("E_OUT", "--out 必须是 --root 内的相对子目录（不允许 .. 或 .）")
    return "/".join(parts)


def safe_rel_path(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    s = value.strip().replace("\\", "/")
    if not s or s.startswith("/") or re.match(r"^[A-Za-z]:", s) or s.startswith("//"):
        return None
    parts = [p for p in s.split("/") if p not in ("", ".")]
    if not parts or ".." in parts:
        return None
    return "/".join(parts)


def is_placeholder_value(value: Any) -> bool:
    if not isinstance(value, str):
        return True
    v = value.strip().strip("\"'").lower()
    if not v:
        return True
    if v in PLACEHOLDER_VALUES:
        return True
    if v.startswith("<") and v.endswith(">"):
        return True
    if v.startswith("${") and v.endswith("}"):
        return True
    if v.startswith("{{") and v.endswith("}}"):
        return True
    if set(v) <= {"*"}:
        return True
    if v.startswith("$"):
        return True
    if any(v.startswith(prefix) for prefix in PLACEHOLDER_PREFIXES):
        return True
    return False


def is_public_upstream_path(path: str) -> bool:
    p = path.strip().replace("\\", "/")
    if not p or p.startswith("/") or re.match(r"^[A-Za-z]:", p) or p.startswith("//"):
        return False
    if ".." in p.split("/"):
        return False
    for prefix in FORBIDDEN_PREFIXES:
        if p.startswith(prefix):
            return False
    if "/" not in p:
        return p in ALLOWED_ROOT_FILES
    top = p.split("/", 1)[0]
    return top in ALLOWED_TOP_DIRS


def read_limited_text(path: Path, limit: int, label: str) -> str:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise FeedbackError("E_IO", f"无法读取 {label}: {exc}") from exc
    if size > limit:
        raise FeedbackError(
            "E_TOO_LARGE",
            f"{label} 超过大小限制（{size} > {limit} 字节）；请提供最小化脱敏内容",
            EXIT_BLOCKED,
        )
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise FeedbackError("E_IO", f"无法读取 {label}: {exc}") from exc
    if b"\x00" in raw:
        raise FeedbackError("E_BINARY", f"{label} 含二进制内容，已拒绝", EXIT_BLOCKED)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FeedbackError("E_ENCODING", f"{label} 不是 UTF-8 文本", EXIT_BLOCKED) from exc
    return text.replace("\r\n", "\n").replace("\r", "\n")


def resolve_project_file(root: Path, value: str, field_name: str) -> Path:
    rel = safe_rel_path(value)
    if rel is None:
        raise FeedbackError(
            "E_PATH", f"{field_name} 必须是项目根内的相对路径（不允许绝对路径/..）", EXIT_BLOCKED
        )
    candidate = root / rel
    if not is_within(candidate, root):
        raise FeedbackError("E_PATH", f"{field_name} 路径越界", EXIT_BLOCKED)
    if not candidate.is_file():
        raise FeedbackError("E_MISSING_FILE", f"{field_name} 指向的文件不存在", EXIT_BLOCKED)
    return candidate


def looks_like_file_ref(value: str) -> bool:
    if not isinstance(value, str):
        return False
    v = value.strip()
    if not v or "\n" in v or "\r" in v or len(v) > 240:
        return False
    if re.match(r"^[A-Za-z]:[\\/]", v) or v.startswith(("/", "\\", "~")):
        return True
    if v.endswith((".md", ".txt", ".json", ".diff", ".patch", ".log", ".csv")):
        return True
    if "/" in v and " " not in v and not re.search(r"[\u4e00-\u9fff]", v):
        return True
    return False


def _add_finding(findings: List[Finding], rule: str, field_name: str, message: str) -> None:
    for existing in findings:
        if existing.rule == rule and existing.field == field_name:
            return
    findings.append(Finding(rule=rule, field=field_name, message=message))


def looks_like_raw_table(text: str) -> bool:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 5:
        return False
    data_lines = 0
    for line in lines:
        if (line.count(",") >= 2 or line.count("\t") >= 2 or line.count("|") >= 2) and re.search(r"\d", line):
            data_lines += 1
    return data_lines >= 5


def scan_content(
    text: str,
    field_name: str,
    findings: List[Finding],
    *,
    check_raw_table: bool = True,
) -> None:
    if not isinstance(text, str) or not text:
        return

    # 1) private / absolute paths, traversal, internal system paths
    if (
        RE_DRIVE_PATH.search(text)
        or RE_UNC_PATH.search(text)
        or RE_UNIX_PRIVATE_PATH.search(text)
        or RE_TILDE_PATH.search(text)
        or RE_PARENT_TRAVERSAL.search(text)
        or RE_FILE_URI.search(text)
        or RE_SENSITIVE_SYSTEM_PATH.search(text)
    ):
        _add_finding(
            findings,
            "private_path",
            field_name,
            "检测到私有/绝对路径、路径穿越或内部系统路径（已隐去原值）",
        )

    # 2) internal codes / codenames / Capy ids
    for match in RE_INTERNAL_CODE.finditer(text):
        prefix = match.group(0).split("-", 1)[0]
        if prefix not in ALLOWED_CODE_PREFIXES:
            _add_finding(
                findings,
                "internal_code",
                field_name,
                "检测到疑似内部编号/内部代号（已隐去原值）",
            )
            break
    if RE_CAPY_ID.search(text):
        _add_finding(
            findings,
            "internal_code",
            field_name,
            "检测到疑似内部线程/用户标识（已隐去原值）",
        )
    for match in RE_CODENAME_LABEL.finditer(text):
        value = match.group(1).strip()
        if not is_placeholder_value(value):
            _add_finding(
                findings,
                "internal_code",
                field_name,
                "检测到内部代号/项目代号标注（已隐去原值）",
            )
            break

    # 3) credentials
    if (
        RE_SECRET_PREFIX.search(text)
        or RE_PRIVATE_KEY_BLOCK.search(text)
        or RE_JWT.search(text)
        or RE_URL_CREDENTIALS.search(text)
        or RE_BEARER.search(text)
    ):
        _add_finding(
            findings,
            "credential",
            field_name,
            "检测到疑似凭据/令牌/私钥/带口令 URL（已隐去原值）",
        )
    else:
        for match in RE_LABELED_SECRET_KEY.finditer(text):
            key = match.group(1).lower()
            rest = text[match.end():]
            if not rest:
                continue
            first = rest[0]
            value = ""
            if first in "\"'":
                quote = first
                end = rest.find(quote, 1)
                if end == -1:
                    continue
                value = rest[1:end]
            else:
                if first in "([{":
                    continue
                token_match = re.match(r"[^\s,;]+", rest)
                if not token_match:
                    continue
                raw_value = token_match.group(0).rstrip(".,;)")
                if "(" in raw_value or ")" in raw_value:
                    continue
                if re.match(
                    r"^(?:os\.environ|process\.env|System\.getenv|ENV\[|getenv|sys\.argv)",
                    raw_value,
                ):
                    continue
                if raw_value.lower() == key:
                    continue
                if not re.search(r"\d", raw_value) and not re.fullmatch(
                    r"[A-Za-z0-9+/=_-]{16,}", raw_value
                ):
                    continue
                value = raw_value
            if is_placeholder_value(value):
                continue
            if value.strip().lower() in RE_SAFE_SECRET_VALUES:
                continue
            if len(value.strip()) < 4:
                continue
            _add_finding(
                findings,
                "credential",
                field_name,
                "检测到疑似凭据/口令赋值（已隐去原值）",
            )
            break

    # 4) personal / customer data
    for match in RE_EMAIL.finditer(text):
        domain = match.group(0).rsplit("@", 1)[-1].lower()
        if domain not in ALLOWED_EMAIL_DOMAINS and not domain.endswith(".example"):
            _add_finding(
                findings,
                "personal_data",
                field_name,
                "检测到疑似真实邮箱地址（已隐去原值）",
            )
            break
    phone_spans: List[Tuple[int, int]] = []
    id_spans: List[Tuple[int, int]] = []
    for match in RE_PHONE_CN.finditer(text):
        phone_spans.append(match.span())
    for match in RE_ID_CN.finditer(text):
        id_spans.append(match.span())
    if phone_spans or id_spans:
        _add_finding(
            findings,
            "personal_data",
            field_name,
            "检测到疑似手机号/身份证件号等人员数据（已隐去原值）",
        )
    for match in RE_LONG_DIGITS.finditer(text):
        start, end = match.span()
        if any(start < e and end > s for s, e in phone_spans + id_spans):
            continue
        _add_finding(
            findings,
            "raw_business_data",
            field_name,
            "检测到疑似业务单号/长数字原始数据（已隐去原值）",
        )
        break
    for match in RE_PERSON_LABEL.finditer(text):
        value = match.group(2).strip()
        if not is_placeholder_value(value) and value not in SAFE_ROLE_WORDS:
            _add_finding(
                findings,
                "personal_data",
                field_name,
                "检测到疑似真实项目/客户/人员标注（已隐去原值）",
            )
            break
    for match in RE_BUSINESS_LABEL.finditer(text):
        value = match.group(2).strip()
        if not is_placeholder_value(value):
            _add_finding(
                findings,
                "raw_business_data",
                field_name,
                "检测到疑似条码/病历号/订单号等原始业务标识（已隐去原值）",
            )
            break

    # 5) private network identifiers
    if RE_PRIVATE_IP.search(text) or RE_INTERNAL_HOST.search(text):
        _add_finding(
            findings,
            "private_network",
            field_name,
            "检测到疑似内网 IP 或内部主机名（已隐去原值）",
        )

    # 6) raw table-like business data
    if check_raw_table and looks_like_raw_table(text):
        _add_finding(
            findings,
            "raw_business_data",
            field_name,
            "检测到疑似多行原始业务数据表（已隐去内容）",
        )


def analyze_patch(text: str, findings: List[Finding]) -> Optional[PatchInfo]:
    if "\x00" in text:
        _add_finding(findings, "binary_patch", "patch", "patch 含二进制内容，已拒绝")
        return None
    if re.search(r"^GIT binary patch$", text, re.MULTILINE) or re.search(
        r"^Binary files .+ differ$", text, re.MULTILINE
    ):
        _add_finding(findings, "binary_patch", "patch", "不接受二进制 patch")
        return None
    if "diff --git " not in text:
        _add_finding(
            findings,
            "invalid_patch",
            "patch",
            "patch 不是可识别的 git diff（需含 diff --git 头）",
        )
        return None
    paths: List[str] = []
    for match in RE_PATCH_DIFF_GIT.finditer(text):
        paths.extend([match.group(1).strip(), match.group(2).strip()])
    for match in RE_PATCH_OLD.finditer(text):
        p = match.group(1).strip()
        if p != "/dev/null":
            paths.append(p)
    for match in RE_PATCH_NEW.finditer(text):
        p = match.group(1).strip()
        if p != "/dev/null":
            paths.append(p)
    for match in RE_PATCH_RENAME.finditer(text):
        paths.append(match.group(1).strip())
    normalized: List[str] = []
    for raw_path in paths:
        p = raw_path.strip().strip('"').replace("\\", "/")
        if p.startswith(("a/", "b/")):
            p = p[2:]
        if not p or p == "/dev/null":
            continue
        if not is_public_upstream_path(p):
            _add_finding(
                findings,
                "out_of_bounds",
                "patch",
                "patch 触及非通用公开仓允许路径或私有路径（已隐去原路径）",
            )
            return None
        normalized.append(p)
    files = sorted(set(normalized))
    if not files:
        _add_finding(findings, "invalid_patch", "patch", "patch 未解析到任何改动文件")
        return None
    added = 0
    removed = 0
    for line in text.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
    scan_content(text, "patch", findings, check_raw_table=False)
    return PatchInfo(text=text, files=files, added_lines=added, removed_lines=removed)


def parse_input_json(root: Path, path: Path) -> Dict[str, Any]:
    text = read_limited_text(path, MAX_TEXT_BYTES, "feedback-input.json")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise FeedbackError("E_JSON", f"feedback-input.json 不是有效 JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise FeedbackError("E_JSON", "feedback-input.json 顶层必须是对象")
    return data


def parse_ledger(root: Path, path: Path, lesson_id: Optional[str]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    text = read_limited_text(path, MAX_TEXT_BYTES, "lessons-ledger.tsv")
    rows_raw = list(csv.reader(io.StringIO(text), delimiter="\t"))
    rows = [[c.strip() for c in row] for row in rows_raw if any(c.strip() for c in row)]
    if not rows:
        raise FeedbackError("E_LEDGER", "lessons-ledger.tsv 为空", EXIT_BLOCKED)
    header = rows[0]
    missing_cols = sorted(LEDGER_REQUIRED_COLUMNS - set(header))
    if missing_cols:
        raise FeedbackError(
            "E_LEDGER",
            "lessons-ledger.tsv 缺少列: " + ", ".join(missing_cols),
            EXIT_BLOCKED,
        )
    records: List[Dict[str, str]] = []
    for row in rows[1:]:
        padded = row + [""] * (len(header) - len(row))
        records.append({header[i]: padded[i] for i in range(len(header))})
    selected: Optional[Dict[str, str]] = None
    if lesson_id:
        for rec in records:
            if rec.get("lesson_id", "").strip() == lesson_id:
                selected = rec
                break
        if selected is None:
            raise FeedbackError("E_LEDGER", f"lessons-ledger.tsv 未找到 lesson_id={lesson_id}", EXIT_BLOCKED)
    else:
        candidates = [
            rec
            for rec in records
            if (rec.get("landing", "").strip() or rec.get("fix_layer", "").strip())
            and rec.get("status", "").strip().lower() in {"verified", "landed", "in-progress"}
        ]
        if not candidates:
            return None, "lessons-ledger 中未找到已落地/可通用化的围栏改动（需 fix_layer/landing 与 verified/landed/in-progress 状态）"
        selected = candidates[-1]
    defect = selected.get("defect", "").strip()
    root_cause = selected.get("root_cause", "").strip()
    fix_layer = selected.get("fix_layer", "").strip()
    landing = selected.get("landing", "").strip()
    rule_change = selected.get("rule_change", "").strip() or (
        f"{fix_layer}：{landing}" if fix_layer and landing else (landing or fix_layer)
    )
    verification = selected.get("verification", "").strip() or (
        f"台账状态：{selected.get('status', '').strip()}"
    )
    minimal_repro = selected.get("minimal_repro", "").strip() or (
        f"最小反例（由通用 lessons-ledger 派生）：{defect}；触发条件：{root_cause}"
    )
    regression_case = selected.get("regression_case", "").strip() or (
        f"回归用例（由通用 lessons-ledger 派生）：当出现「{defect}」时，"
        f"通用围栏必须按「{landing or rule_change}」拦截或提示；预期结果：同类缺陷不再漏检。"
    )
    mapped: Dict[str, Any] = {
        "schema_version": 1,
        "discovery": defect,
        "root_cause": root_cause,
        "minimal_repro": minimal_repro,
        "regression_case": regression_case,
        "rule_change": rule_change,
        "verification": verification,
        "patch_path": selected.get("patch_path", "").strip(),
        "patch_summary": selected.get("patch_summary", "").strip(),
        "absorption": selected.get("absorption", "").strip(),
        "version": selected.get("version", "").strip() or "unreleased",
        "sanitization_notes": selected.get("sanitization_notes", "").strip(),
        "no_upstream_change": False,
    }
    if selected.get("lesson_id", "").strip():
        mapped["lesson_id"] = selected["lesson_id"].strip()
    if selected.get("branch", "").strip():
        mapped["branch"] = selected["branch"].strip()
    mapped["_ledger_owner"] = selected.get("owner", "").strip()
    mapped["_ledger_verified_by"] = selected.get("verified_by", "").strip()
    return mapped, None


def validate_input_schema(data: Dict[str, Any], findings: List[Finding]) -> None:
    for key in sorted(data.keys()):
        if key.startswith("_"):
            continue
        if key not in ALLOWED_INPUT_KEYS:
            if key.lower() in SENSITIVE_INPUT_KEYS:
                _add_finding(
                    findings,
                    "sensitive_field",
                    key,
                    "输入包含不允许的敏感字段（已拒绝，不生成可提交内容）",
                )
            else:
                raise FeedbackError(
                    "E_SCHEMA", f"feedback-input.json 包含未知字段: {key}", EXIT_BLOCKED
                )
    if "schema_version" in data and data.get("schema_version") != 1:
        raise FeedbackError("E_SCHEMA", "schema_version 必须为整数 1", EXIT_BLOCKED)
    for key in (
        "discovery",
        "root_cause",
        "minimal_repro",
        "regression_case",
        "rule_change",
        "verification",
        "retest",
        "patch_path",
        "patch_summary",
        "rationale",
        "absorption",
        "version",
        "sanitization_notes",
        "lesson_id",
        "branch",
    ):
        if key in data and data[key] is not None and not isinstance(data[key], str):
            raise FeedbackError("E_SCHEMA", f"{key} 必须是字符串", EXIT_BLOCKED)
    if "change_files" in data:
        if not isinstance(data["change_files"], list) or not all(
            isinstance(x, str) for x in data["change_files"]
        ):
            raise FeedbackError("E_SCHEMA", "change_files 必须是字符串数组", EXIT_BLOCKED)
    if "lessons" in data:
        if not isinstance(data["lessons"], list) or not all(
            isinstance(x, str) for x in data["lessons"]
        ):
            raise FeedbackError("E_SCHEMA", "lessons 必须是字符串数组", EXIT_BLOCKED)
    if "no_upstream_change" in data and not isinstance(data["no_upstream_change"], bool):
        raise FeedbackError("E_SCHEMA", "no_upstream_change 必须是布尔值", EXIT_BLOCKED)


def validate_branch(value: str) -> str:
    branch = value.strip()
    if (
        not RE_BRANCH.fullmatch(branch)
        or ".." in branch
        or branch.endswith("/")
        or branch in {"main", "master"}
        or branch.startswith("-")
    ):
        raise FeedbackError(
            "E_BRANCH",
            "branch 必须是安全的分支名（非 main/master，不含 ..，建议以 efe-feedback/ 开头）",
        )
    return branch


RE_PLACEHOLDER_LINE = re.compile(
    r"^(?:<[^>]*>|\{[^}]*\}|todo\b.*|tbd\b.*|待补.*|待补充.*|待确认.*|占位.*|placeholder\b.*|n/?a|none|\.{3,}|…+)$",
    re.I,
)


def has_substantive_repro_content(text: str) -> bool:
    """Require real repro/regression content beyond a heading, quote or placeholder line."""
    for line in (text or "").splitlines():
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


def read_repro_field(
    root: Path,
    data: Dict[str, Any],
    key: str,
    findings: List[Finding],
    missing: List[str],
) -> Tuple[str, str]:
    raw = (data.get(key) or "").strip()
    if not raw:
        missing.append(key)
        return "", ""
    if looks_like_file_ref(raw):
        try:
            path = resolve_project_file(root, raw, key)
            content = read_limited_text(path, MAX_TEXT_BYTES, key)
        except FeedbackError as exc:
            if exc.code == "E_PATH":
                _add_finding(findings, "private_path", key, "最小复现/回归用例引用路径越界或为绝对路径（已拒绝）")
            else:
                missing.append(f"{key}（{exc.message}）")
            return "", ""
        scan_content(content, key, findings, check_raw_table=True)
        if not has_substantive_repro_content(content):
            missing.append(f"{key}（内容为空或仅标题，需有实质复现/回归内容）")
            return "", ""
        return content.strip(), "file"
    scan_content(raw, key, findings, check_raw_table=True)
    if not has_substantive_repro_content(raw):
        missing.append(f"{key}（内容为空或仅标题，需有实质复现/回归内容）")
        return "", ""
    return raw, "inline"


def build_slug(data: Dict[str, Any]) -> str:
    raw = ""
    if isinstance(data.get("lesson_id"), str):
        raw = data["lesson_id"]
    elif isinstance(data.get("lessons"), list) and data["lessons"]:
        raw = str(data["lessons"][0])
    if not raw:
        raw = "feedback"
    s = re.sub(r"[^A-Za-z0-9]+", "-", raw.lower()).strip("-")
    if len(s) < 3:
        s = "feedback"
    return s[:32]


def build_pr_title(rule_change: str) -> str:
    first = " ".join((rule_change or "").split())
    if not first:
        first = "sanitized upstream RSI feedback"
    if len(first) > 60:
        first = first[:60].rstrip()
    return f"feat(fence): {first}"


def make_patch_summary(patch_info: Optional[PatchInfo], rule_change: str, change_files: List[str], input_summary: str) -> str:
    if input_summary.strip():
        return input_summary.strip()
    files = patch_info.files if patch_info else change_files
    parts: List[str] = []
    if files:
        parts.append("涉及通用公开仓文件：" + "、".join(f"`{f}`" for f in files))
    if patch_info:
        parts.append(
            f"patch 统计：{len(patch_info.files)} 个文件，+{patch_info.added_lines} / -{patch_info.removed_lines} 行"
        )
    parts.append("改动说明：" + " ".join(rule_change.split()))
    return "；".join(parts)


def render_minimal_repro(content: str, source: str) -> str:
    return (
        "# 最小复现（已脱敏）\n\n"
        f"> 来源：{source}；仅保留通用复现信息，不含私有实现、报告或原始业务数据。\n\n"
        f"{content.strip()}\n"
    )


def render_regression_case(content: str, source: str) -> str:
    return (
        "# 回归用例（已脱敏）\n\n"
        f"> 来源：{source}；用于上游通用检查器/模板/规则的回归验证。\n\n"
        f"{content.strip()}\n"
    )


def render_patch_summary_md(
    patch_info: Optional[PatchInfo],
    patch_summary: str,
    rule_change: str,
    change_files: List[str],
    version: str,
) -> str:
    lines = ["# Patch 摘要（已脱敏）", ""]
    lines.append(f"- 目标版本：`{version}`")
    lines.append(f"- 本地 patch：{'`patch.diff`（未提交，不是 PR）' if patch_info else '未提供；仅保留改动说明与待人工清单'}")
    lines.append(f"- 改动文件：{('、'.join(f'`{f}`' for f in (patch_info.files if patch_info else change_files)) or '未提供')}")
    if patch_info:
        lines.append(f"- 统计：{len(patch_info.files)} 个文件，+{patch_info.added_lines} / -{patch_info.removed_lines} 行")
    lines.append("")
    lines.append("## 摘要")
    lines.append("")
    lines.append(patch_summary.strip())
    lines.append("")
    lines.append("## 通用围栏改动")
    lines.append("")
    lines.append(rule_change.strip())
    lines.append("")
    return "\n".join(lines)


def render_pr_body(pkg: Dict[str, Any], repro_content: str, regression_content: str) -> str:
    lines = [
        "## 本项目发现（已脱敏）",
        "",
        pkg["discovery"].strip(),
        "",
        "## 根因",
        "",
        pkg["root_cause"].strip(),
        "",
        "## 最小复现",
        "",
        repro_content.strip(),
        "",
        "## 回归用例",
        "",
        regression_content.strip(),
        "",
        "## 通用围栏改动",
        "",
        pkg["rule_change"].strip(),
        "",
        f"- 改动文件：{('、'.join(f'`{f}`' for f in pkg['change_files']) or '见 patch')}",
        f"- 目标版本：`{pkg['version']}`",
        "",
        "## 验证结果",
        "",
        pkg["verification"].strip(),
        "",
        "## 脱敏声明",
        "",
        "本 PR 仅包含通用脱敏内容，不含私有路径、内部代号、真实项目/客户/人员数据、凭据或原始业务数据。",
        "",
    ]
    return "\n".join(lines)


def submission_status_lines(pkg: Dict[str, Any]) -> List[str]:
    sub = pkg["submission"]
    status = pkg["status"]
    lines: List[str] = []
    if status == "pr_opened":
        lines.append(f"- 状态：`pr_opened`（已提交公开 PR，**未合并**；PR 已提交 ≠ 已合并）")
        lines.append(f"- PR：{sub.get('pr_url', '')}")
        lines.append(f"- 仓库/分支：`{sub.get('repo', UPSTREAM_REPO)}` base=`{sub.get('base', DEFAULT_BASE)}` head=`{sub.get('head', '')}`")
        lines.append(f"- 访问方式：`{sub.get('upstream_access', '')}`" + (f"（fork: `{sub.get('fork_repo')}`）" if sub.get("fork_repo") else ""))
        lines.append("- 合并需人类审批；本工具不会自动合并、不会改 main。")
    elif status == "dry_run":
        planned = sub.get("planned") or {}
        lines.append("- 状态：`dry_run`（仅演练，**未调用 gh、未 push、未开 PR**）")
        lines.append(f"- 计划：repo=`{planned.get('repo', UPSTREAM_REPO)}` base=`{planned.get('base', DEFAULT_BASE)}` head=`{planned.get('head', '')}`")
        lines.append("- 本地 patch 不是 PR；需去掉 `--dry-run` 后由人类确认提交。")
    elif status == "submission_blocked":
        lines.append("- 状态：`submission_blocked`（提交未完成；**未提交公开 PR**）")
        lines.append(f"- 原因：{sub.get('error', '未知阻塞')}")
        lines.append("- 本地 patch 保留并标待提交；不得把待提交写成已提交。")
    else:
        lines.append("- 状态：`sanitized_pending_human`（脱敏包已生成，**未提交公开 PR**）")
        lines.append("- 本地 patch 不是 PR；`pr_submitted=false`，`merge_status=not_submitted`。")
        lines.append("- 默认不自动 push/开 PR/合并/改 main；提交前须人工确认脱敏并授权。")
    return lines


def render_feedback_md(pkg: Dict[str, Any], repro_content: str, regression_content: str) -> str:
    lines: List[str] = []
    lines.append("# EFE 上游回馈包（脱敏）")
    lines.append("")
    lines.append("> 本文件由 `tools/efe_feedback.py` 生成；仅含通用脱敏内容，用于人工复核与 O10 上游回馈。")
    lines.append("")
    lines.append(f"- 工具：`{TOOL_NAME}` v{TOOL_VERSION}")
    lines.append(f"- 目标仓库：`{pkg['submission'].get('repo', UPSTREAM_REPO)}`")
    lines.append(f"- 生成时间：`{pkg['generated_at']}`")
    lines.append(f"- 输入来源：`{pkg['source']}`")
    lines.append("")
    lines.append("## 1. 本项目发现（已脱敏）")
    lines.append("")
    lines.append(pkg["discovery"].strip())
    lines.append("")
    lines.append("## 2. 根因")
    lines.append("")
    lines.append(pkg["root_cause"].strip())
    lines.append("")
    lines.append("## 3. 最小复现")
    lines.append("")
    lines.append(repro_content.strip())
    lines.append("")
    lines.append("## 4. 回归用例")
    lines.append("")
    lines.append(regression_content.strip())
    lines.append("")
    lines.append("## 5. 通用围栏改动")
    lines.append("")
    lines.append(pkg["rule_change"].strip())
    lines.append("")
    lines.append(f"- 改动文件：{('、'.join(f'`{f}`' for f in pkg['change_files']) or '未提供')}")
    lines.append(f"- Patch 摘要：{pkg['patch_summary'].strip()}")
    lines.append(f"- 本地 patch：{('`' + pkg['patch_file'] + '`（本地文件，不是 PR）') if pkg.get('patch_file') else '未提供'}")
    lines.append("")
    lines.append("## 6. 验证结果")
    lines.append("")
    lines.append(pkg["verification"].strip())
    lines.append("")
    lines.append("## 7. 脱敏与边界检查")
    lines.append("")
    lines.append("- 已自动检查：私有路径/路径穿越、内网地址、内部编号/代号、真实项目/客户/人员数据、凭据/令牌/私钥、原始业务数据、越界改动路径、二进制/无效 patch。")
    lines.append("- 检查结论：自动扫描未命中（`sanitization.checked=true`）；**仍需人工复核确认**后方可提交。")
    lines.append(f"- 说明：{pkg['sanitization']['notes']}")
    lines.append("")
    lines.append("## 8. 后续吸收")
    lines.append("")
    lines.append(pkg["absorption"].strip())
    lines.append("")
    lines.append("## 9. 提交状态与待人工")
    lines.append("")
    lines.extend(submission_status_lines(pkg))
    lines.append("- 待人工清单见 `pending-human.md`；O10 字段映射见 `feedback.json` 的 `o10_patch`。")
    lines.append("")
    return "\n".join(lines)


def render_no_change_md(pkg: Dict[str, Any]) -> str:
    lines = [
        "# EFE 上游回馈结论：无改动可回馈",
        "",
        "> 本结论由 `tools/efe_feedback.py` 生成；不会伪造 patch、分支或 PR。",
        "",
        f"- 状态：`no_upstream_change`",
        f"- 目标仓库：`{pkg['submission'].get('repo', UPSTREAM_REPO)}`",
        f"- 生成时间：`{pkg['generated_at']}`",
        f"- 输入来源：`{pkg['source']}`",
        "",
        "## 理由（rationale）",
        "",
        pkg["rationale"].strip(),
        "",
        "## 边界",
        "",
        "- 未生成 `patch.diff`，未调用 `gh`，未推送分支，未创建 PR，未修改 main。",
        "- 如后续发现可通用化的围栏改动，请提供脱敏 `feedback-input.json` 后重新运行。",
        "",
    ]
    return "\n".join(lines)


def pending_items_for(pkg: Dict[str, Any]) -> List[str]:
    items: List[str] = []
    status = pkg["status"]
    sub = pkg["submission"]
    if status == "pr_opened":
        items.append("人工复核公开 PR 内容与 CI 结果；PR 当前为 open，未合并。")
        items.append("合并、版本吸收与后续发布需人类审批；本工具不会自动合并或修改 main。")
        items.append("PR 合并后按新版本更新项目侧 O10 吸收记录（merge_commit/version）。")
        return items
    if status == "dry_run":
        items.append("复核 feedback.md、pr-body.md 与 patch.diff 的脱敏与通用性。")
        items.append("确认后去掉 --dry-run，重新运行并保留 --authorized-submit --human-confirmed。")
        items.append("合并/发布仍需人类审批；本工具不自动合并、不改 main。")
        return items
    if status == "submission_blocked":
        items.append("查看阻塞原因并补齐条件（gh 登录、权限、分支、patch 应用等）后重试。")
        items.append("本地 patch 与脱敏包保留；当前未提交公开 PR，不得写成已提交。")
        items.append("合并/发布仍需人类审批；本工具不自动合并、不改 main。")
        return items
    items.append("人工复核 feedback.md、pr-body.md、minimal-repro.md、regression-case.md、patch.diff（如存在），确认完全脱敏：无私有路径、内部代号、真实项目/客户/人员数据、凭据、原始业务数据或私有实现/报告。")
    items.append("确认改动仅涉及通用规则/模板/检查器与通用公开仓允许路径（tools/profiles/skills/templates/docs/tests/examples/.github 或根清单文件）。")
    items.append("确认上游版本与吸收方式（version / absorption）。")
    if not pkg.get("patch_file"):
        items.append("当前未提供可应用的通用 patch.diff；如需公开 PR，请先提供脱敏 patch 并复跑。")
    items.append("人类确认脱敏并授权公开提交后，复跑：`python3 tools/efe_feedback.py --root <project-root> --authorized-submit --human-confirmed`；或手动 fork/提交 patch 到公开仓。")
    items.append("若 `gh auth status` 未登录，先由人类登录；无主仓写权限时走 fork，或保留本地 patch 并标待提交。")
    items.append("合并/发布需人类审批；本工具不自动合并、不改 main。")
    return items


def render_pending_human_md(pkg: Dict[str, Any]) -> str:
    lines = [
        "# 待人工清单（RSI 上游回馈）",
        "",
        f"- 当前状态：`{pkg['status']}`",
        f"- 目标仓库：`{pkg['submission'].get('repo', UPSTREAM_REPO)}`",
        f"- 本地 patch 不是 PR：`pr_submitted={str(pkg['submission'].get('pr_submitted', False)).lower()}`，`merge_status={pkg['submission'].get('merge_status', 'not_submitted')}`",
        "",
        "## 必做事项",
        "",
    ]
    for item in pending_items_for(pkg):
        lines.append(f"- [ ] {item}")
    if pkg["submission"].get("error"):
        lines.append("")
        lines.append("## 阻塞原因")
        lines.append("")
        lines.append(pkg["submission"]["error"])
    lines.append("")
    return "\n".join(lines)


def write_package(
    out_dir: Path,
    root: Path,
    pkg: Dict[str, Any],
    repro_content: str,
    regression_content: str,
    patch_info: Optional[PatchInfo],
    repro_source: str,
    regression_source: str,
) -> None:
    write_text_lf(out_dir / "minimal-repro.md", render_minimal_repro(repro_content, repro_source))
    write_text_lf(out_dir / "regression-case.md", render_regression_case(regression_content, regression_source))
    write_text_lf(
        out_dir / "patch-summary.md",
        render_patch_summary_md(
            patch_info,
            pkg["patch_summary"],
            pkg["rule_change"],
            pkg["change_files"],
            pkg["version"],
        ),
    )
    if patch_info is not None:
        write_text_lf(out_dir / "patch.diff", patch_info.text if patch_info.text.endswith("\n") else patch_info.text + "\n")
    write_text_lf(out_dir / "pr-body.md", render_pr_body(pkg, repro_content, regression_content))
    write_text_lf(out_dir / "feedback.md", render_feedback_md(pkg, repro_content, regression_content))
    write_text_lf(out_dir / "pending-human.md", render_pending_human_md(pkg))
    write_json_lf(out_dir / "feedback.json", pkg)


def clean_outputs(out_dir: Path, keep: Tuple[str, ...] = ()) -> None:
    if not out_dir.is_dir():
        return
    for name in STALE_FILES:
        if name in keep:
            continue
        target = out_dir / name
        if target.is_file():
            try:
                target.unlink()
            except OSError:
                pass


def write_rejected(out_dir: Path, payload: Dict[str, Any]) -> None:
    clean_outputs(out_dir, keep=("rejected.json",))
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json_lf(out_dir / "rejected.json", payload)


def make_o10_patch(pkg: Dict[str, Any]) -> Dict[str, Any]:
    sub = pkg["submission"]
    patch: Dict[str, Any] = {
        "local_patch": pkg.get("patch_file", ""),
        "public_repo": sub.get("repo", UPSTREAM_REPO),
        "pr_url": sub.get("pr_url", "") if sub.get("pr_submitted") else "",
        "merge_status": sub.get("merge_status", "not_submitted"),
        "base": sub.get("base", DEFAULT_BASE),
        "head": sub.get("head", "") if sub.get("pr_submitted") else "local-patch",
        "version": pkg.get("version", "unreleased"),
        "verification": pkg.get("verification", ""),
        "local_patch_is_not_pr": True,
        "pr_submitted": bool(sub.get("pr_submitted", False)),
        "pr_url_backfill": "done" if sub.get("pr_submitted") else "pending",
        "sanitization": {
            "checked": bool(pkg.get("sanitization", {}).get("checked", False)),
            "notes": pkg.get("sanitization", {}).get("notes", DEFAULT_SANITIZATION_NOTE),
        },
        "discovery": pkg.get("discovery", ""),
        "minimal_repro": pkg.get("minimal_repro", ""),
        "regression_case": pkg.get("regression_case", ""),
        "rule_change": pkg.get("rule_change", ""),
        "retest": pkg.get("retest", pkg.get("verification", "")),
        "upstream_access": sub.get("upstream_access", "not_authorized"),
        "review_status": sub.get("review_status", "not_submitted"),
        "absorption": pkg.get("absorption", DEFAULT_ABSORPTION),
    }
    if sub.get("fork_repo"):
        patch["fork_repo"] = sub["fork_repo"]
    return patch


def make_no_change_pkg(
    source: str,
    rationale: str,
    repo: str,
    base: str,
    generated_at: str,
    sanitization_notes: str,
) -> Dict[str, Any]:
    pkg: Dict[str, Any] = {
        "schema_version": 1,
        "tool": TOOL_NAME,
        "tool_version": TOOL_VERSION,
        "generated_at": generated_at,
        "status": "no_upstream_change",
        "source": source,
        "no_upstream_change": True,
        "rationale": rationale,
        "sanitization": {
            "checked": True,
            "rules_checked": DEFAULT_RULES_CHECKED,
            "notes": sanitization_notes or DEFAULT_SANITIZATION_NOTE,
            "findings": [],
        },
        "submission": {
            "mode": "not_requested",
            "authorized": False,
            "human_confirmed": False,
            "gh_called": False,
            "repo": repo,
            "base": base,
            "head": "",
            "upstream_access": "not_authorized",
            "fork_repo": "",
            "pr_url": "",
            "pr_submitted": False,
            "merge_status": "not_submitted",
            "review_status": "not_submitted",
            "pr_url_backfill": "not_needed",
            "error": "",
        },
        "o10_patch": {
            "public_repo": repo,
            "no_upstream_change": True,
            "rationale": rationale,
            "merge_status": "not_submitted",
            "pr_url": "",
            "pr_submitted": False,
            "local_patch_is_not_pr": True,
            "pr_url_backfill": "not_needed",
            "sanitization": {
                "checked": True,
                "notes": sanitization_notes or DEFAULT_SANITIZATION_NOTE,
            },
        },
        "o10_ready": False,
        "pending_human": [],
    }
    return pkg


def sanitized_env() -> Dict[str, str]:
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP"):
        env.pop(key, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["GH_PROMPT_DISABLED"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["NO_COLOR"] = "1"
    return env


def run_cmd(cmd: List[str], cwd: Optional[Path] = None, timeout: int = 180) -> Tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            env=sanitized_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except OSError as exc:
        return 127, "", str(exc)


def gh_command(gh_bin: str, args: List[str]) -> List[str]:
    if gh_bin.lower().endswith(".py"):
        return [sys.executable, gh_bin] + args
    return [gh_bin] + args


def git_command(checkout: Path, args: List[str]) -> Tuple[int, str, str]:
    return run_cmd(["git", "-C", str(checkout)] + args)


def parse_pr_url(output: str, repo: str) -> str:
    target = repo.lower()
    for match in RE_PR_URL.finditer(output or ""):
        found = f"{match.group(1)}/{match.group(2)}"
        if found.lower() == target:
            return match.group(0)
    return ""


def submit_pr(
    *,
    repo: str,
    base: str,
    branch: str,
    title: str,
    body_file: Path,
    patch_file: Path,
    gh_bin: str,
    upstream_checkout: Optional[Path],
) -> SubmissionResult:
    result = SubmissionResult(ok=False, status="blocked", title=title, head=branch)
    if branch in {"main", "master", base}:
        result.error = "目标分支不能是 main/master/base；已阻止提交"
        return result

    rc, _, _ = run_cmd(gh_command(gh_bin, ["auth", "status"]))
    result.gh_called = True
    if rc != 0:
        result.error = "gh 未登录或认证失败；请人类先登录 gh（gh auth login）后重试"
        return result

    rc, out, _ = run_cmd(
        gh_command(
            gh_bin,
            ["repo", "view", repo, "--json", "viewerPermission", "--jq", ".viewerPermission"],
        )
    )
    if rc != 0:
        result.error = "无法读取公开仓权限（gh repo view 失败）；未提交"
        return result
    permission = (out or "").strip().upper()
    direct = permission in {"ADMIN", "MAINTAIN", "WRITE"}
    fork_repo = ""
    login = ""
    if not direct:
        rc, out, _ = run_cmd(gh_command(gh_bin, ["api", "user", "--jq", ".login"]))
        if rc != 0 or not RE_GH_LOGIN.fullmatch((out or "").strip()):
            result.error = "无主仓写权限且无法获取 gh 登录账号以创建 fork；本地 patch 保留，标待提交"
            return result
        login = out.strip()
        repo_name = repo.split("/", 1)[1]
        fork_repo = f"{login}/{repo_name}"
        result.upstream_access = "fork"
        result.fork_repo = fork_repo
        rc, _, _ = run_cmd(
            gh_command(gh_bin, ["repo", "fork", repo, "--clone=false", "--remote=false"])
        )
        if rc != 0:
            rc2, _, _ = run_cmd(
                gh_command(gh_bin, ["repo", "view", fork_repo, "--json", "nameWithOwner"])
            )
            if rc2 != 0:
                result.error = "创建/确认 fork 失败；本地 patch 保留，标待提交"
                return result
    else:
        result.upstream_access = "direct"

    temp_ctx: Optional[tempfile.TemporaryDirectory] = None
    checkout: Optional[Path] = None
    push_remote = "origin"
    try:
        if upstream_checkout is not None:
            checkout = upstream_checkout
            rc, out, _ = git_command(checkout, ["rev-parse", "--is-inside-work-tree"])
            if rc != 0 or out.strip().lower() != "true":
                result.error = "--upstream-checkout 不是有效的 git 工作区；未提交"
                return result
            rc, out, _ = git_command(checkout, ["status", "--porcelain"])
            if rc != 0 or out.strip():
                result.error = "--upstream-checkout 有未提交改动或状态异常，停止以免覆盖；未提交"
                return result
            result.checkout_mode = "provided_checkout"
            rc, _, _ = git_command(checkout, ["fetch", "origin", base])
            if rc == 0:
                base_ref = f"origin/{base}"
            else:
                rc2, _, _ = git_command(checkout, ["rev-parse", "--verify", base])
                if rc2 != 0:
                    result.error = f"上游检出缺少 base 分支 `{base}`；未提交"
                    return result
                base_ref = base
            if fork_repo:
                rc, _, _ = git_command(checkout, ["remote", "get-url", "fork"])
                if rc == 0:
                    push_remote = "fork"
                else:
                    rc_origin, origin_url, _ = git_command(checkout, ["remote", "get-url", "origin"])
                    if rc_origin == 0 and fork_repo.lower() in (origin_url or "").lower():
                        push_remote = "origin"
                    else:
                        rc_add, _, _ = git_command(
                            checkout,
                            ["remote", "add", "fork", f"https://github.com/{fork_repo}.git"],
                        )
                        if rc_add != 0:
                            result.error = "无法添加上游 fork remote；本地 patch 保留，标待提交"
                            return result
                        push_remote = "fork"
            else:
                push_remote = "origin"
        else:
            temp_ctx = tempfile.TemporaryDirectory(prefix="efe-feedback-")
            clone_dir = Path(temp_ctx.name) / "repo"
            clone_repo = fork_repo if fork_repo else repo
            rc, _, _ = run_cmd(
                gh_command(gh_bin, ["repo", "clone", clone_repo, str(clone_dir)])
            )
            if rc != 0 or not (clone_dir / ".git").exists():
                result.error = "克隆上游仓库失败（gh repo clone）；本地 patch 保留，标待提交"
                return result
            checkout = clone_dir
            result.checkout_mode = "temp_clone"
            base_ref = f"origin/{base}"
            rc, _, _ = git_command(checkout, ["rev-parse", "--verify", base_ref])
            if rc != 0:
                result.error = f"上游仓库缺少 base 分支 `{base}`；未提交"
                return result
            push_remote = "origin"

        rc, _, _ = git_command(checkout, ["checkout", "-b", branch, base_ref])
        if rc != 0:
            result.error = "创建本地提交分支失败（分支可能已存在或检出状态异常）；未提交"
            return result
        rc, _, _ = git_command(checkout, ["apply", "--check", str(patch_file)])
        if rc != 0:
            result.error = "patch 无法干净应用到上游 base；请更新 patch 后重试，未提交"
            return result
        rc, _, _ = git_command(checkout, ["apply", str(patch_file)])
        if rc != 0:
            result.error = "应用 patch 失败；未提交"
            return result
        rc, out, _ = git_command(checkout, ["status", "--porcelain"])
        if rc != 0 or not (out or "").strip():
            result.error = "patch 未产生任何改动；未提交"
            return result
        rc, _, _ = git_command(checkout, ["add", "-A"])
        if rc != 0:
            result.error = "git add 失败；未提交"
            return result
        commit_msg = (
            f"{title}\n\n"
            "Sanitized upstream RSI feedback generated by tools/efe_feedback.py; "
            "human-confirmed submission."
        )
        rc, _, _ = git_command(checkout, ["commit", "-m", commit_msg])
        if rc != 0:
            result.error = "git commit 失败（请检查 git 身份配置）；未提交"
            return result
        rc, _, _ = git_command(checkout, ["push", "-u", push_remote, branch])
        if rc != 0:
            result.error = "推送分支失败（无权限/网络/分支已存在）；本地 patch 保留，标待提交"
            return result
        result.branch_pushed = True
        head = f"{login}:{branch}" if fork_repo else branch
        rc, out, _ = run_cmd(
            gh_command(
                gh_bin,
                [
                    "pr",
                    "create",
                    "--repo",
                    repo,
                    "--base",
                    base,
                    "--head",
                    head,
                    "--title",
                    title,
                    "--body-file",
                    str(body_file),
                ],
            )
        )
        if rc != 0:
            result.error = "gh pr create 失败；分支可能已推送但 PR 未创建，请人工核对/补开或删除分支"
            return result
        pr_url = parse_pr_url(out, repo)
        if not pr_url:
            result.error = "gh pr create 未返回可识别的 PR 链接；不得记为已提交，请人工核对"
            return result
        result.ok = True
        result.status = "pr_opened"
        result.pr_url = pr_url
        result.head = branch
        return result
    finally:
        if temp_ctx is not None:
            temp_ctx.cleanup()


def update_submission_fields(pkg: Dict[str, Any], result: SubmissionResult, *, mode: str) -> None:
    sub = pkg["submission"]
    sub["mode"] = mode
    sub["gh_called"] = bool(result.gh_called)
    sub["head"] = result.head
    sub["error"] = result.error
    if result.upstream_access in {"direct", "fork"}:
        sub["upstream_access"] = result.upstream_access
    if result.fork_repo:
        sub["fork_repo"] = result.fork_repo
    if result.ok:
        sub["pr_url"] = result.pr_url
        sub["pr_submitted"] = True
        sub["merge_status"] = "open"
        sub["review_status"] = "open"
        sub["pr_url_backfill"] = "done"
        pkg["status"] = "pr_opened"
    else:
        sub["pr_url"] = ""
        sub["pr_submitted"] = False
        sub["merge_status"] = "not_submitted"
        sub["review_status"] = "not_submitted"
        sub["pr_url_backfill"] = "pending"
        pkg["status"] = "submission_blocked"
    pkg["o10_patch"] = make_o10_patch(pkg)


def build_summary_output(
    *,
    status: str,
    exit_code: int,
    out_rel: str,
    files: List[str],
    pkg: Optional[Dict[str, Any]] = None,
    findings: Optional[List[Finding]] = None,
    missing: Optional[List[str]] = None,
    message: str = "",
) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "schema_version": 1,
        "tool": TOOL_NAME,
        "tool_version": TOOL_VERSION,
        "status": status,
        "exit_code": exit_code,
        "out_dir": out_rel,
        "files": files,
    }
    if message:
        data["message"] = message
    if findings:
        data["findings"] = [f.to_dict() for f in findings]
    if missing:
        data["missing"] = missing
    if pkg is not None:
        data["no_upstream_change"] = bool(pkg.get("no_upstream_change"))
        data["o10_ready"] = bool(pkg.get("o10_ready"))
        data["pr_submitted"] = bool(pkg["submission"].get("pr_submitted"))
        data["pr_url"] = pkg["submission"].get("pr_url", "")
        data["merge_status"] = pkg["submission"].get("merge_status", "not_submitted")
        data["upstream_access"] = pkg["submission"].get("upstream_access", "not_authorized")
    return data


def print_result(data: Dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    print(f"[efe_feedback] status={data.get('status')} exit={data.get('exit_code')} out={data.get('out_dir')}")
    if data.get("message"):
        print(data["message"])
    if data.get("findings"):
        for item in data["findings"]:
            print(f"- {item['rule']} @ {item['field']}: {item['message']}")
    if data.get("missing"):
        print("缺失输入: " + "; ".join(data["missing"]))
    if data.get("files"):
        print("输出文件: " + ", ".join(data["files"]))


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="EFE sanitized upstream RSI feedback helper (offline-first; no PR by default)."
    )
    parser.add_argument("--root", default=".", help="project root directory (default: .)")
    parser.add_argument("--out", default=DEFAULT_OUT, help="output dir inside root (default: efe-output/feedback)")
    parser.add_argument("--input", default="", help="project-relative feedback-input.json (or .tsv) path")
    parser.add_argument("--ledger", default="", help="project-relative lessons-ledger.tsv path")
    parser.add_argument("--lesson-id", default="", help="select a specific lesson_id from lessons-ledger.tsv")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON to stdout")
    parser.add_argument("--authorized-submit", action="store_true", help="human-authorized public PR submission")
    parser.add_argument("--human-confirmed", action="store_true", help="human confirmed sanitization + public submission")
    parser.add_argument("--dry-run", action="store_true", help="simulate authorized submission without gh/git push")
    parser.add_argument("--gh-bin", default=DEFAULT_GH, help="gh executable (default: gh; .py path for tests)")
    parser.add_argument("--upstream-checkout", default="", help="optional local clean clone of upstream for submission")
    parser.add_argument("--repo", default=UPSTREAM_REPO, help="upstream public repository (default: pjki100/engineeringfence)")
    parser.add_argument("--base", default=DEFAULT_BASE, help="upstream base branch (default: main)")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = parse_args(argv)
    as_json = bool(args.json)
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"[efe_feedback] --root 不存在或不是目录", file=sys.stderr)
        return EXIT_ERROR
    try:
        out_rel = normalize_out_arg(args.out)
    except FeedbackError as exc:
        print(f"[efe_feedback] {exc.message}", file=sys.stderr)
        return exc.exit_code
    out_dir = root / out_rel
    if not is_within(out_dir, root):
        print("[efe_feedback] --out 路径越界", file=sys.stderr)
        return EXIT_ERROR
    repo = (args.repo or UPSTREAM_REPO).strip()
    if not RE_REPO.fullmatch(repo):
        print("[efe_feedback] --repo 必须为 owner/repo 格式", file=sys.stderr)
        return EXIT_ERROR
    base = (args.base or DEFAULT_BASE).strip()
    if not RE_BRANCH.fullmatch(base) or ".." in base or base.endswith("/"):
        print("[efe_feedback] --base 分支名不合法", file=sys.stderr)
        return EXIT_ERROR
    if args.input and args.ledger:
        print("[efe_feedback] --input 与 --ledger 不能同时指定", file=sys.stderr)
        return EXIT_ERROR
    upstream_checkout: Optional[Path] = None
    if args.upstream_checkout:
        upstream_checkout = Path(args.upstream_checkout).expanduser().resolve()
        if not upstream_checkout.is_dir():
            print("[efe_feedback] --upstream-checkout 目录不存在", file=sys.stderr)
            return EXIT_ERROR

    generated_at = now_utc()
    findings: List[Finding] = []
    missing: List[str] = []

    def fail_rejected(status: str, code: str, message: str, exit_code: int = EXIT_BLOCKED, missing_items: Optional[List[str]] = None) -> int:
        payload: Dict[str, Any] = {
            "schema_version": 1,
            "tool": TOOL_NAME,
            "tool_version": TOOL_VERSION,
            "generated_at": generated_at,
            "status": status,
            "code": code,
            "message": message,
            "submittable": False,
            "out_dir": out_rel,
            "findings": [f.to_dict() for f in findings],
            "missing": missing_items if missing_items is not None else missing,
        }
        write_rejected(out_dir, payload)
        summary = build_summary_output(
            status=status,
            exit_code=exit_code,
            out_rel=out_rel,
            files=["rejected.json"],
            findings=findings,
            missing=payload["missing"],
            message=message,
        )
        print_result(summary, as_json)
        return exit_code

    # 1) discover input
    source = ""
    input_path: Optional[Path] = None
    ledger_path: Optional[Path] = None
    try:
        if args.input:
            rel = safe_rel_path(args.input)
            if rel is None:
                raise FeedbackError("E_PATH", "--input 必须是项目根内的相对路径", EXIT_BLOCKED)
            input_path = resolve_project_file(root, rel, "--input")
            if input_path.suffix.lower() == ".tsv":
                ledger_path = input_path
                input_path = None
        elif args.ledger:
            ledger_path = resolve_project_file(root, args.ledger, "--ledger")
        else:
            default_json = root / "feedback-input.json"
            default_ledger = root / "lessons-ledger.tsv"
            if default_json.is_file():
                input_path = default_json
            elif default_ledger.is_file():
                ledger_path = default_ledger
            else:
                return fail_rejected(
                    "blocked",
                    "E_NO_INPUT",
                    "缺少输入：未找到 feedback-input.json 或 lessons-ledger.tsv；请提供脱敏输入后重试",
                    EXIT_BLOCKED,
                    missing_items=["feedback-input.json 或 lessons-ledger.tsv"],
                )
    except FeedbackError as exc:
        return fail_rejected("blocked", exc.code, exc.message, exc.exit_code)

    data: Dict[str, Any] = {}
    try:
        if ledger_path is not None:
            source = ledger_path.name
            mapped, no_change_reason = parse_ledger(root, ledger_path, args.lesson_id.strip() or None)
            if mapped is None:
                rationale = no_change_reason or "lessons-ledger 中无可通用化围栏改动"
                scan_content(rationale, "rationale", findings)
                if findings:
                    return fail_rejected("rejected", "E_SANITIZATION", "脱敏/边界检查未通过，已拒绝生成可提交内容", EXIT_BLOCKED)
                pkg = make_no_change_pkg(
                    source, rationale, repo, base, generated_at, ""
                )
                clean_outputs(out_dir)
                out_dir.mkdir(parents=True, exist_ok=True)
                write_text_lf(out_dir / "feedback.md", render_no_change_md(pkg))
                write_json_lf(out_dir / "feedback.json", pkg)
                summary = build_summary_output(
                    status="no_upstream_change",
                    exit_code=EXIT_NO_CHANGE,
                    out_rel=out_rel,
                    files=["feedback.md", "feedback.json"],
                    pkg=pkg,
                    message="无改动可回馈：已输出 no_upstream_change + rationale，未生成 patch/PR",
                )
                print_result(summary, as_json)
                return EXIT_NO_CHANGE
            data = mapped
        else:
            assert input_path is not None
            source = input_path.name
            data = parse_input_json(root, input_path)
    except FeedbackError as exc:
        return fail_rejected("blocked", exc.code, exc.message, exc.exit_code)

    # 2) schema validation
    try:
        validate_input_schema(data, findings)
    except FeedbackError as exc:
        return fail_rejected("blocked", exc.code, exc.message, exc.exit_code)

    # scan non-public ledger metadata (owner/verified_by)
    for col in ("_ledger_owner", "_ledger_verified_by"):
        val = data.get(col, "")
        if isinstance(val, str) and val:
            if re.search(r"[\u4e00-\u9fff]", val) and val not in SAFE_ROLE_WORDS:
                _add_finding(
                    findings,
                    "personal_data",
                    col.lstrip("_"),
                    "lessons-ledger 的 owner/verified_by 含疑似真实人员姓名（已隐去原值）；请改用角色占位或脱敏",
                )
            else:
                scan_content(val, col.lstrip("_"), findings, check_raw_table=False)

    # 3) no_upstream_change
    no_change = bool(data.get("no_upstream_change") is True)
    if no_change:
        rationale = (data.get("rationale") or "").strip()
        if not rationale:
            missing.append("rationale")
        for conflicting in ("patch_path", "change_files", "rule_change", "patch_summary"):
            value = data.get(conflicting)
            if value:
                missing.append(f"{conflicting}（no_upstream_change=true 时不得同时提供改动/patch）")
        if findings:
            return fail_rejected("rejected", "E_SANITIZATION", "脱敏/边界检查未通过，已拒绝生成可提交内容", EXIT_BLOCKED)
        if missing:
            return fail_rejected(
                "blocked",
                "E_MISSING_FIELDS",
                "no_upstream_change=true 需要非空 rationale，且不得同时提供改动/patch",
                EXIT_BLOCKED,
            )
        scan_content(rationale, "rationale", findings)
        for key in ("discovery", "root_cause", "sanitization_notes", "absorption", "version"):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                scan_content(val, key, findings)
        if findings:
            return fail_rejected("rejected", "E_SANITIZATION", "脱敏/边界检查未通过，已拒绝生成可提交内容", EXIT_BLOCKED)
        pkg = make_no_change_pkg(
            source,
            rationale,
            repo,
            base,
            generated_at,
            (data.get("sanitization_notes") or "").strip(),
        )
        clean_outputs(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        write_text_lf(out_dir / "feedback.md", render_no_change_md(pkg))
        write_json_lf(out_dir / "feedback.json", pkg)
        summary = build_summary_output(
            status="no_upstream_change",
            exit_code=EXIT_NO_CHANGE,
            out_rel=out_rel,
            files=["feedback.md", "feedback.json"],
            pkg=pkg,
            message="无改动可回馈：已输出 no_upstream_change + rationale，未生成 patch/PR",
        )
        print_result(summary, as_json)
        return EXIT_NO_CHANGE

    # 4) required fields and content scanning
    discovery = (data.get("discovery") or "").strip()
    root_cause = (data.get("root_cause") or "").strip()
    rule_change = (data.get("rule_change") or "").strip()
    verification = (data.get("verification") or data.get("retest") or "").strip()
    retest = (data.get("retest") or verification).strip()
    if not discovery:
        missing.append("discovery")
    if not root_cause:
        missing.append("root_cause")
    if not rule_change:
        missing.append("rule_change")
    if not verification:
        missing.append("verification/retest")
    for key, value in (
        ("discovery", discovery),
        ("root_cause", root_cause),
        ("rule_change", rule_change),
        ("verification", verification),
        ("retest", retest),
    ):
        if value:
            scan_content(value, key, findings, check_raw_table=True)

    repro_content, repro_source = read_repro_field(root, data, "minimal_repro", findings, missing)
    regression_content, regression_source = read_repro_field(root, data, "regression_case", findings, missing)

    # 5) change_files
    change_files: List[str] = []
    raw_change_files = data.get("change_files") or []
    for item in raw_change_files:
        p = item.strip().replace("\\", "/")
        if not is_public_upstream_path(p):
            _add_finding(
                findings,
                "out_of_bounds",
                "change_files",
                "change_files 含非通用公开仓允许路径或私有路径（已隐去原路径）",
            )
            continue
        scan_content(p, "change_files", findings, check_raw_table=False)
        change_files.append(p)

    # 6) patch
    patch_info: Optional[PatchInfo] = None
    patch_path_value = (data.get("patch_path") or "").strip()
    if patch_path_value:
        try:
            patch_path = resolve_project_file(root, patch_path_value, "patch_path")
            patch_text = read_limited_text(patch_path, MAX_PATCH_BYTES, "patch")
        except FeedbackError as exc:
            if exc.code in {"E_PATH"}:
                _add_finding(findings, "private_path", "patch_path", "patch_path 越界或为绝对路径（已拒绝）")
            elif exc.code == "E_TOO_LARGE":
                _add_finding(findings, "raw_business_data", "patch", "patch 过大，疑似非最小通用改动")
            else:
                missing.append(f"patch_path（{exc.message}）")
        else:
            patch_info = analyze_patch(patch_text, findings)
    if patch_info is not None:
        for p in patch_info.files:
            if p not in change_files:
                change_files.append(p)
    change_files = sorted(set(change_files))

    # 7) optional metadata
    version = (data.get("version") or "unreleased").strip() or "unreleased"
    if is_placeholder_value(version) and version.lower() != "unreleased":
        missing.append("version（不得为占位值）")
    absorption = (data.get("absorption") or DEFAULT_ABSORPTION).strip() or DEFAULT_ABSORPTION
    sanitization_notes = (data.get("sanitization_notes") or DEFAULT_SANITIZATION_NOTE).strip()
    input_patch_summary = (data.get("patch_summary") or "").strip()
    for key, value in (
        ("version", version),
        ("absorption", absorption),
        ("sanitization_notes", sanitization_notes),
        ("patch_summary", input_patch_summary),
    ):
        if value:
            scan_content(value, key, findings, check_raw_table=False)
    if data.get("lesson_id"):
        lid = str(data["lesson_id"]).strip()
        if lid and not RE_LESSON_ID.fullmatch(lid):
            _add_finding(findings, "internal_code", "lesson_id", "lesson_id 非通用 L-xxx 形式（已拒绝）")
    for lid in data.get("lessons") or []:
        lid = str(lid).strip()
        if lid and not RE_LESSON_ID.fullmatch(lid):
            _add_finding(findings, "internal_code", "lessons", "lessons 含非通用编号（已拒绝）")
            break

    branch = ""
    if (data.get("branch") or "").strip():
        try:
            branch = validate_branch(data["branch"].strip())
        except FeedbackError as exc:
            return fail_rejected("blocked", exc.code, exc.message, exc.exit_code)
        scan_content(branch, "branch", findings, check_raw_table=False)
    else:
        branch = f"efe-feedback/{build_slug(data)}-{utc_stamp()}"

    if findings:
        return fail_rejected("rejected", "E_SANITIZATION", "脱敏/边界检查未通过，已拒绝生成可提交内容", EXIT_BLOCKED)
    if missing:
        return fail_rejected(
            "blocked",
            "E_MISSING_FIELDS",
            "输入不完整，已停在待人工；未生成可提交内容",
            EXIT_BLOCKED,
            missing_items=missing,
        )

    patch_summary = make_patch_summary(patch_info, rule_change, change_files, input_patch_summary)
    minimal_repro_rel = f"{out_rel}/minimal-repro.md"
    regression_case_rel = f"{out_rel}/regression-case.md"
    patch_file_rel = f"{out_rel}/patch.diff" if patch_info else ""

    sub: Dict[str, Any] = {
        "mode": "not_requested",
        "authorized": bool(args.authorized_submit),
        "human_confirmed": bool(args.human_confirmed),
        "gh_called": False,
        "repo": repo,
        "base": base,
        "head": "",
        "upstream_access": "not_authorized",
        "fork_repo": "",
        "pr_url": "",
        "pr_submitted": False,
        "merge_status": "not_submitted",
        "review_status": "not_submitted",
        "pr_url_backfill": "pending",
        "error": "",
        "planned": {},
    }
    pkg: Dict[str, Any] = {
        "schema_version": 1,
        "tool": TOOL_NAME,
        "tool_version": TOOL_VERSION,
        "generated_at": generated_at,
        "status": "sanitized_pending_human",
        "source": source,
        "no_upstream_change": False,
        "rationale": "",
        "discovery": discovery,
        "root_cause": root_cause,
        "minimal_repro": minimal_repro_rel,
        "regression_case": regression_case_rel,
        "rule_change": rule_change,
        "change_files": change_files,
        "patch_summary": patch_summary,
        "patch_file": patch_file_rel,
        "patch_files": patch_info.files if patch_info else [],
        "patch_stats": {
            "files": len(patch_info.files) if patch_info else 0,
            "added_lines": patch_info.added_lines if patch_info else 0,
            "removed_lines": patch_info.removed_lines if patch_info else 0,
        },
        "verification": verification,
        "retest": retest,
        "absorption": absorption,
        "version": version,
        "sanitization": {
            "checked": True,
            "rules_checked": DEFAULT_RULES_CHECKED,
            "notes": sanitization_notes,
            "findings": [],
        },
        "submission": sub,
        "o10_patch": {},
        "o10_ready": bool(patch_info),
        "pending_human": [],
    }
    pkg["o10_patch"] = make_o10_patch(pkg)

    # 8) dry-run / pending package write
    authorized_flags = bool(args.authorized_submit and args.human_confirmed)
    if args.dry_run and args.authorized_submit and args.human_confirmed:
        sub["mode"] = "dry_run"
        sub["planned"] = {
            "repo": repo,
            "base": base,
            "head": branch,
            "title": build_pr_title(rule_change),
            "patch_files": patch_info.files if patch_info else [],
            "has_patch": bool(patch_info),
            "human_confirmed": True,
            "authorized": True,
            "note": "dry-run: no gh call, no git push, no PR; permission/fork not checked",
        }
        pkg["status"] = "dry_run"
        pkg["o10_patch"] = make_o10_patch(pkg)
    elif args.authorized_submit and not args.human_confirmed:
        sub["mode"] = "authorized"
        sub["error"] = "需要人类确认脱敏并显式传入 --human-confirmed 后才能提交；未调用 gh"
        pkg["status"] = "submission_blocked"
        pkg["o10_patch"] = make_o10_patch(pkg)

    pkg["pending_human"] = pending_items_for(pkg)
    clean_outputs(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_package(
        out_dir,
        root,
        pkg,
        repro_content,
        regression_content,
        patch_info,
        repro_source,
        regression_source,
    )

    # 9) authorized submission (only after package exists and flags present)
    if args.authorized_submit and args.human_confirmed and not args.dry_run:
        if not patch_info:
            res = SubmissionResult(ok=False, status="blocked", error="缺少可应用的通用 patch.diff；未调用 gh，未提交")
            update_submission_fields(pkg, res, mode="authorized")
            pkg["pending_human"] = pending_items_for(pkg)
            write_package(out_dir, root, pkg, repro_content, regression_content, patch_info, repro_source, regression_source)
        else:
            title = build_pr_title(rule_change)
            res = submit_pr(
                repo=repo,
                base=base,
                branch=branch,
                title=title,
                body_file=out_dir / "pr-body.md",
                patch_file=out_dir / "patch.diff",
                gh_bin=args.gh_bin,
                upstream_checkout=upstream_checkout,
            )
            update_submission_fields(pkg, res, mode="authorized")
            pkg["pending_human"] = pending_items_for(pkg)
            write_package(out_dir, root, pkg, repro_content, regression_content, patch_info, repro_source, regression_source)
            if not res.ok:
                summary = build_summary_output(
                    status=pkg["status"],
                    exit_code=EXIT_BLOCKED,
                    out_rel=out_rel,
                    files=[f for f in OUTPUT_FILES if (out_dir / f).is_file()],
                    pkg=pkg,
                    message=res.error or "提交未完成",
                )
                print_result(summary, as_json)
                return EXIT_BLOCKED

    final_status = pkg["status"]
    if final_status == "submission_blocked":
        exit_code = EXIT_BLOCKED
    else:
        exit_code = EXIT_OK
    files = [f for f in OUTPUT_FILES if (out_dir / f).is_file()]
    summary = build_summary_output(
        status=final_status,
        exit_code=exit_code,
        out_rel=out_rel,
        files=files,
        pkg=pkg,
        message=(
            "公开 PR 已创建（open，未合并）；本地 patch 不是 PR"
            if final_status == "pr_opened"
            else (
                "dry-run 完成：未调用 gh、未 push、未开 PR"
                if final_status == "dry_run"
                else (
                    "脱敏回馈包已生成，停在待人工复核；未提交公开 PR"
                    if final_status == "sanitized_pending_human"
                    else pkg["submission"].get("error", "")
                )
            )
        ),
    )
    print_result(summary, as_json)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
