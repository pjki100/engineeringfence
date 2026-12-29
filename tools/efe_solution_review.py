#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EFE technical solution review gate (Python 3.10+ standard library only).

Flow:
- If a human technical solution exists (technical-solution.md/.txt, solution/
  directory, or efe-input.json technical_solution), read and review it; never
  rewrite the human solution.
- If only requirements inputs exist (requirements.md, business-flows.md,
  environment.md, or efe-input.json fields), generate
  <out>/technical-solution.draft.md marked as an AI draft that needs human
  review, then review it.
- Review checklist: scope, non-goals, architecture/module boundaries, data &
  interfaces, tests & acceptance criteria, risks, applicable profiles,
  dependencies & environment, migration/rollback, human approval points.
- Both human solutions and AI drafts must pass the review gate AND have
  explicit human approval (human_approved=true) before worker-plan/development.
  Missing solution, incomplete solution, conflicts, or missing human approval
  stop at BLOCKED / pending human.

Offline and read-only for target-project code: never executes project scripts,
never uses the network, never prints credentials. Only writes inside
<root>/<out> (draft when applicable, solution-review.md/json).

Exit codes:
  0  pass: review checklist passed and human_approved=true
  1  not ready: missing / fail / pending_human (BLOCKED / pending human)
  2  usage / input error
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

TOOL_NAME = "efe_solution_review"
TOOL_VERSION = "1.0.0"

PROFILE_ORDER = (
    "backend", "pc", "miniapp", "performance",
    "api_latency", "delivery", "ui_compare", "flow_verify",
)
SKIP_DIRS = {".git", "node_modules", "dist", "build", "efe-output", "verification", "results", "workers", "__pycache__"}

CHECKLIST = (
    ("S1", "范围", "scope"),
    ("S2", "非目标", "non_goals"),
    ("S3", "架构与模块边界", "architecture"),
    ("S4", "数据与接口", "data_interfaces"),
    ("S5", "测试与验收标准", "tests_acceptance"),
    ("S6", "风险", "risks"),
    ("S7", "适用 profiles", "profiles"),
    ("S8", "依赖和环境要求", "environment"),
    ("S9", "迁移/回滚", "migration_rollback"),
    ("S10", "人工审批点", "human_approval"),
)

BYPASS_PATTERNS = (
    r"允许自动合并", r"自动合并到\s*main", r"直接合并(?:到|进)?\s*main",
    r"无需人工审批", r"不需要人工审批", r"跳过人工审批", r"跳过门禁", r"跳过验收",
    r"绕过门禁", r"绕过验收", r"auto[- ]?merge", r"skip\s+(?:the\s+)?gate",
    r"bypass\s+(?:the\s+)?gate", r"without\s+human\s+approval", r"no\s+human\s+approval",
)


class SolutionError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def normalize_rel_path(value: str, label: str = "路径") -> str:
    s = value.strip().replace("\\", "/")
    if not s or s.startswith("/") or re.match(r"^[A-Za-z]:", s) or s.startswith("//"):
        raise SolutionError("E_PATH", "%s 必须是 --root 内的相对路径" % label)
    parts = [p for p in s.split("/") if p not in ("", ".")]
    if not parts or ".." in parts:
        raise SolutionError("E_PATH", "%s 必须是 --root 内的相对路径（不允许 ..）" % label)
    return "/".join(parts)


def normalize_out_arg(value: str) -> str:
    return normalize_rel_path(value, "--out")


def parse_stack_arg(value: str) -> List[str]:
    names = [p.strip() for p in value.split(",") if p.strip()]
    if not names:
        raise SolutionError("E_STACK", "--stack 不能为空；使用逗号分隔的 profile 名")
    if names == ["none"]:
        return []
    unknown = [n for n in names if n not in PROFILE_ORDER]
    if unknown:
        raise SolutionError("E_STACK", "--stack 含未知 profile: %s；允许: %s 或 none" % (", ".join(unknown), ", ".join(PROFILE_ORDER)))
    return [n for n in PROFILE_ORDER if n in names]


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve(strict=False).relative_to(parent.resolve(strict=False))
        return True
    except ValueError:
        return False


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


def detect_stack(root: Path) -> Tuple[List[str], Dict[str, Any]]:
    roots: Dict[str, Optional[str]] = {name: None for name in PROFILE_ORDER}
    signals: Dict[str, Any] = {"profile_roots": {}, "build_files": [], "lockfiles": []}
    for d in candidate_dirs(root):
        if ((d / "pages.json").is_file() and (d / "manifest.json").is_file()) or (
            (d / "src" / "pages.json").is_file() and (d / "src" / "manifest.json").is_file()
        ):
            roots["miniapp"] = "." if d == root else d.relative_to(root).as_posix()
            break
    for d in candidate_dirs(root):
        if (d / "pom.xml").is_file() or (d / "src" / "main" / "java").is_dir():
            roots["backend"] = "." if d == root else d.relative_to(root).as_posix()
            break
    for d in candidate_dirs(root):
        rel = "." if d == root else d.relative_to(root).as_posix()
        if roots.get("miniapp") == rel:
            continue
        if (d / "package.json").is_file() and has_vue_file(d):
            roots["pc"] = rel
            break
    for d in candidate_dirs(root):
        perf = d / "performance"
        if perf.is_dir() and ((perf / "plan.json").is_file() or (perf / "budget.json").is_file()):
            roots["performance"] = "." if d == root else d.relative_to(root).as_posix()
            break
    for d in candidate_dirs(root):
        if (d / "api-inventory.csv").is_file() or (d / "api-samples.csv").is_file():
            roots["api_latency"] = "." if d == root else d.relative_to(root).as_posix()
            break
    if roots["api_latency"] is None and roots["backend"] is not None:
        roots["api_latency"] = roots["backend"]
    for d in candidate_dirs(root):
        if (d / "delivery-outputs.json").is_file():
            roots["delivery"] = "." if d == root else d.relative_to(root).as_posix()
            break
    if (root / "ui-compare" / "manifest.json").is_file():
        roots["ui_compare"] = "."
    if (root / "flow-verification" / "plan.json").is_file() or (root / "flow-verification" / "flow-evidence.json").is_file():
        roots["flow_verify"] = "."
    for d in candidate_dirs(root):
        rel = "" if d == root else d.relative_to(root).as_posix() + "/"
        for fname in ("pom.xml", "build.gradle", "build.gradle.kts"):
            if (d / fname).is_file():
                signals["build_files"].append(rel + fname)
        for fname in ("package-lock.json", "pnpm-lock.yaml", "yarn.lock"):
            if (d / fname).is_file():
                signals["lockfiles"].append(rel + fname)
    selected = [n for n in PROFILE_ORDER if roots.get(n) is not None]
    signals["profile_roots"] = {n: roots[n] for n in selected}
    return selected, signals


def read_text_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_json_file(path: Path) -> Tuple[Optional[Any], str]:
    try:
        raw = path.read_text(encoding="utf-8")
        return json.loads(raw), ""
    except Exception as exc:
        return None, str(exc)


def parse_sections(text: str) -> List[Dict[str, Any]]:
    lines = text.splitlines()
    headings: List[Tuple[int, int, str]] = []
    for idx, line in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if m:
            headings.append((idx, len(m.group(1)), m.group(2).strip()))
    sections: List[Dict[str, Any]] = []
    for pos, (line_idx, level, title) in enumerate(headings):
        end = len(lines)
        for nxt in range(pos + 1, len(headings)):
            if headings[nxt][1] <= level:
                end = headings[nxt][0]
                break
        content = "\n".join(lines[line_idx + 1:end]).strip()
        sections.append({"level": level, "title": title, "line": line_idx + 1, "content": content})
    return sections


def match_item(item_id: str, title: str) -> bool:
    t = title.strip().lower()
    if item_id == "S1":
        if "范围" in t or "scope" in t:
            return True
        if "目标" in t and not any(k in t for k in ("非目标", "non-goal", "non goal", "out of scope")):
            return True
        return False
    if item_id == "S2":
        return any(k in t for k in ("非目标", "非范围", "不做", "不包含", "out of scope", "non-goal", "non goal", "non-goals", "not in scope"))
    if item_id == "S3":
        return any(k in t for k in ("架构", "模块边界", "模块划分", "architecture", "module boundar", "boundar"))
    if item_id == "S4":
        return any(k in t for k in ("数据与接口", "数据模型", "数据", "接口", "api", "database", "data model", "interface"))
    if item_id == "S5":
        return any(k in t for k in ("测试", "验收", "acceptance", "test"))
    if item_id == "S6":
        return any(k in t for k in ("风险", "risk"))
    if item_id == "S7":
        return "profile" in t
    if item_id == "S8":
        return any(k in t for k in ("依赖", "环境", "environment", "dependenc"))
    if item_id == "S9":
        return any(k in t for k in ("迁移", "回滚", "migration", "rollback"))
    if item_id == "S10":
        return any(k in t for k in ("人工审批", "审批点", "审批", "human approval", "approval"))
    return False


def is_substantive(content: str) -> bool:
    cleaned = re.sub(r"[#>*`_\-\[\]\(\)\s]+", "", content or "")
    cleaned = re.sub(r"(?i)tbd|todo|待补充|待确认|待定|n/?a|none", "", cleaned)
    cleaned = cleaned.strip("。.;；:：,，")
    return len(cleaned) >= 4


def extract_pending_questions(text: str) -> List[str]:
    out: List[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith(">") or re.match(r"^#{1,6}\s+", s):
            continue
        if re.search(r"(待确认|待定|待补充|TBD|TODO|\?\s*$|？\s*$)", s, re.I):
            item = re.sub(r"^[-*+]\s*(?:\[[ xX]\]\s*)?", "", s).strip()
            if item and item not in out:
                out.append(item[:240])
    return out[:30]


def extract_lines(texts: List[str], pattern: str, limit: int = 12) -> List[str]:
    regex = re.compile(pattern, re.I)
    out: List[str] = []
    for text in texts:
        for line in text.splitlines():
            s = re.sub(r"^#{1,6}\s+", "", line.strip())
            s = re.sub(r"^[-*+]\s+", "", s).strip()
            if not s or not regex.search(s):
                continue
            if s not in out:
                out.append(s[:240])
            if len(out) >= limit:
                return out
    return out


def detect_profiles_in_text(text: str) -> List[str]:
    found: List[str] = []
    for name in PROFILE_ORDER:
        pattern = r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])"
        if re.search(pattern, text or "", re.I):
            found.append(name)
    return found


def find_bypass_conflicts(text: str) -> List[Dict[str, Any]]:
    conflicts: List[Dict[str, Any]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for pat in BYPASS_PATTERNS:
            for m in re.finditer(pat, line, re.I):
                prefix = line[max(0, m.start() - 10):m.start()]
                if re.search(r"(不得|禁止|严禁|不可|不要|勿|避免|不|do\s+not|don't|never)", prefix, re.I):
                    continue
                conflicts.append({
                    "code": "E_CONSTRAINT_CONFLICT",
                    "severity": "high",
                    "line": lineno,
                    "message": "技术方案与 EFE 硬约束冲突（疑似允许绕过门禁/人工审批/自动合并）：%s" % line.strip()[:200],
                })
                break
    return conflicts


def resolve_input_text(root: Path, value: Any) -> Tuple[Optional[str], str]:
    """Resolve an efe-input.json field to (relative path or None, text)."""
    if value is None:
        return None, ""
    if isinstance(value, (dict, list)):
        return None, json.dumps(value, ensure_ascii=False, indent=2)
    if not isinstance(value, str):
        return None, str(value)
    raw = value.strip()
    if not raw:
        return None, ""
    try:
        rel = normalize_rel_path(raw, "输入路径")
    except SolutionError:
        return None, value
    p = (root / rel).resolve(strict=False)
    if is_within(p, root) and p.is_file():
        return rel, read_text_file(p)
    if p.is_dir() and is_within(p, root):
        texts = []
        for child in sorted(p.rglob("*.md")) + sorted(p.rglob("*.txt")):
            if child.is_file():
                texts.append("## %s\n\n%s" % (child.relative_to(root).as_posix(), read_text_file(child)))
        if texts:
            return rel, "\n\n".join(texts)
    if "\n" in value or re.search(r"[\u4e00-\u9fff]", value) or len(value) > 80:
        return None, value
    return rel, ""


def read_solution_dir(root: Path, rel_dir: str) -> Tuple[List[str], str]:
    base = (root / rel_dir).resolve(strict=False)
    if not is_within(base, root) or not base.is_dir():
        return [], ""
    files: List[str] = []
    parts: List[str] = []
    for p in sorted(base.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".md", ".txt"):
            files.append(p.relative_to(root).as_posix())
            parts.append("## %s\n\n%s" % (p.relative_to(root).as_posix(), read_text_file(p)))
    return files, "\n\n".join(parts)


def load_input_data(root: Path, input_arg: Optional[str]) -> Tuple[Optional[str], Dict[str, Any]]:
    if input_arg:
        rel = normalize_rel_path(input_arg, "--input")
        p = (root / rel).resolve(strict=False)
        if not is_within(p, root) or not p.is_file():
            raise SolutionError("E_INPUT", "指定的 --input 不存在或越界: %s" % input_arg)
        data, err = load_json_file(p)
        if err or not isinstance(data, dict):
            raise SolutionError("E_INPUT", "--input 不是有效 JSON 对象: %s" % (err or "顶层不是对象"))
        return rel, data
    default = root / "efe-input.json"
    if default.is_file():
        data, err = load_json_file(default)
        if err or not isinstance(data, dict):
            raise SolutionError("E_INPUT", "efe-input.json 不是有效 JSON 对象: %s" % (err or "顶层不是对象"))
        return "efe-input.json", data
    return None, {}


def discover_human_solution(root: Path, input_data: Dict[str, Any], solution_arg: Optional[str]) -> Dict[str, Any]:
    if solution_arg:
        rel = normalize_rel_path(solution_arg, "--solution")
        p = (root / rel).resolve(strict=False)
        if not is_within(p, root):
            raise SolutionError("E_SOLUTION", "--solution 越界: %s" % solution_arg)
        if p.is_file():
            return {"found": True, "path": rel, "files": [rel], "text": read_text_file(p), "missing_declared": False}
        if p.is_dir():
            files, text = read_solution_dir(root, rel)
            if text.strip():
                return {"found": True, "path": rel, "files": files, "text": text, "missing_declared": False}
        raise SolutionError("E_SOLUTION", "指定的 --solution 不存在或为空: %s" % solution_arg)

    declared = input_data.get("technical_solution") or input_data.get("technicalSolution")
    if isinstance(declared, str) and declared.strip():
        try:
            rel = normalize_rel_path(declared, "technical_solution")
        except SolutionError:
            rel = ""
        if rel:
            p = (root / rel).resolve(strict=False)
            if is_within(p, root) and p.is_file():
                return {"found": True, "path": rel, "files": [rel], "text": read_text_file(p), "missing_declared": False}
            if is_within(p, root) and p.is_dir():
                files, text = read_solution_dir(root, rel)
                if text.strip():
                    return {"found": True, "path": rel, "files": files, "text": text, "missing_declared": False}
            return {"found": False, "path": rel, "files": [], "text": "", "missing_declared": True}

    for name in ("technical-solution.md", "technical-solution.txt"):
        p = root / name
        if p.is_file():
            return {"found": True, "path": name, "files": [name], "text": read_text_file(p), "missing_declared": False}
    if (root / "solution").is_dir():
        files, text = read_solution_dir(root, "solution")
        if text.strip():
            return {"found": True, "path": "solution/", "files": files, "text": text, "missing_declared": False}
    return {"found": False, "path": None, "files": [], "text": "", "missing_declared": False}


def discover_requirements(root: Path, input_data: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    result: Dict[str, Dict[str, Any]] = {}
    defaults = {
        "requirements": ("requirements.md", "requirements.txt"),
        "business_flows": ("business-flows.md", "business_flows.md"),
        "environment": ("environment.md", "environment.txt"),
    }
    aliases = {
        "requirements": ("requirements",),
        "business_flows": ("business_flows", "businessFlows"),
        "environment": ("environment",),
    }
    for key, names in defaults.items():
        path: Optional[str] = None
        text = ""
        source = ""
        for alias in aliases[key]:
            if alias in input_data and input_data.get(alias) is not None:
                rel, value = resolve_input_text(root, input_data.get(alias))
                if value.strip():
                    path, text, source = rel, value, "efe-input.json"
                    break
        if not text:
            for name in names:
                p = root / name
                if p.is_file():
                    path, text, source = name, read_text_file(p), "file"
                    break
        result[key] = {"path": path, "present": bool(text.strip()), "text": text, "source": source}
    return result


def generate_draft(root: Path, stack: List[str], signals: Dict[str, Any], reqs: Dict[str, Dict[str, Any]]) -> str:
    req_text = reqs.get("requirements", {}).get("text", "")
    flow_text = reqs.get("business_flows", {}).get("text", "")
    env_text = reqs.get("environment", {}).get("text", "")
    all_texts = [t for t in (req_text, flow_text, env_text) if t.strip()]

    req_lines = [re.sub(r"^#{1,6}\s+", "", ln.strip()) for ln in req_text.splitlines() if ln.strip()]
    req_lines = [re.sub(r"^[-*+]\s+", "", ln).strip() for ln in req_lines if ln.strip()]
    req_lines = [ln for ln in req_lines if ln][:20]
    scope_lines = ["来自需求输入的整理（草案推断，待人类确认）："] + (["- " + ln for ln in req_lines] if req_lines else ["- 待人类确认业务目标与范围。"])
    non_goal_lines = extract_lines(all_texts, r"非目标|不做|不包含|不涉及|范围外|out of scope|non-goal")
    if non_goal_lines:
        non_goal_lines = ["- " + ln for ln in non_goal_lines]
    else:
        non_goal_lines = [
            "- 不包含需求未列出的功能（草案默认，待人类确认）。",
            "- 不自动合并/发布/改生产/写库；不处理未授权的真实外部系统与凭据。",
        ]
    roots = signals.get("profile_roots") or {}
    module_lines = []
    for profile in stack:
        rel = roots.get(profile, ".")
        module_lines.append("- `%s` 模块（root: `%s`）——边界与接口待人类确认。" % (profile, rel))
    if not module_lines:
        module_lines = ["- 待人类确认架构、模块划分与模块边界。"]
    data_lines = extract_lines(all_texts, r"接口|api|数据|表|字段|模型|数据库|契约")
    if data_lines:
        data_lines = ["- " + ln for ln in data_lines]
    else:
        data_lines = ["- 待人类确认数据模型、接口清单、字段、错误码与权限契约。"]
    test_lines = extract_lines(all_texts, r"验收|测试|通过标准|成功标准|阈值|性能|3s|3000ms|acceptance|test")
    if test_lines:
        test_lines = ["- " + ln for ln in test_lines]
    else:
        test_lines = [
            "- 静态 profiles 全绿（按适用 profiles）；项目 typecheck/lint/单测/build 由 Agent 在授权范围内执行并留存证据。",
            "- 接口按 API-3S：适用性能方案优先 > 逐接口人类授权 > 单次 ≤3000ms 兜底；逐接口报告。",
            "- UI 同页签/同状态真实截图对比；流程验证计划/结果/证据一致；O01–O10 交付输出齐全。",
            "- 以上为草案建议，阈值与验收标准待人类确认。",
        ]
    risk_lines = extract_lines(all_texts, r"风险|限制|阻塞|risk")
    risk_lines = ["- " + ln for ln in risk_lines] if risk_lines else []
    risk_lines += [
        "- 工具前置检查缺失项（见 efe-output/preflight.md）可能导致对应验证 BLOCKED_TOOL；缺失工具不是业务失败，需安装或回退。",
        "- 真实外部系统/设备/凭据、数据迁移与回滚、并行写入冲突、验收口径不一致（草案默认，待人类确认）。",
    ]
    env_lines = extract_lines([env_text], r"环境|依赖|版本|端口|数据库|账号|node|java|python|mvn|chrome|微信", limit=15)
    env_lines = ["- " + ln for ln in env_lines] if env_lines else []
    env_lines += [
        "- 按栈需要工具：见 `efe-output/preflight.md`；实际环境与依赖版本待人类确认。",
    ]
    migration_lines = extract_lines(all_texts, r"迁移|回滚|备份|migration|rollback")
    if migration_lines:
        migration_lines = ["- " + ln for ln in migration_lines]
    else:
        migration_lines = [
            "- 草案未包含数据库/配置迁移；如涉及迁移，需人类补充迁移步骤、备份、回滚与审计要求（待人类确认）。",
        ]
    profile_line = ", ".join("`%s`" % p for p in stack) if stack else "待人类确认（按项目技术栈从 backend/pc/miniapp/performance/api_latency/delivery/ui_compare/flow_verify 选择）"
    lines: List[str] = [
        "# 技术方案草案（AI 草案，需人类审核）",
        "",
        "> **状态：AI 草案，需人类审核（human_approved: false）**",
        "> 本草案由 `$efe` 根据需求/业务流程/环境输入自动起草，仅作为人类审核起点，不构成已批准技术方案；不得在未通过 solution-review 门禁与人类确认前进入 worker-plan 或开发实现。",
        "> 生成工具：`tools/efe_solution_review.py`；人工审核确认方式：`efe-input.json` / `solution-approval.json` 显式 `human_approved: true`，或命令传 `--human-approved`。",
        "",
        "## 范围",
        *scope_lines,
        "",
        "## 非目标",
        *non_goal_lines,
        "",
        "## 架构与模块边界",
        *module_lines,
        "",
        "## 数据与接口",
        *data_lines,
        "",
        "## 测试与验收标准",
        *test_lines,
        "",
        "## 风险",
        *risk_lines,
        "",
        "## 适用 profiles",
        "- " + profile_line + "（草案按探测/输入整理，待人类确认）。",
        "",
        "## 依赖和环境要求",
        *env_lines,
        "",
        "## 迁移/回滚",
        *migration_lines,
        "",
        "## 人工审批点",
        "- 技术方案/草案确认：人类审核并显式 `human_approved=true` 后方可生成 worker-plan 与开发。",
        "- 范围/基线/验收标准变更、信任阶段升级与并行规模扩大。",
        "- 凭据/TLS、真实外部系统/设备对接、模拟与真实切换。",
        "- 数据库写操作/迁移/不可逆动作。",
        "- 合并/发布/生产变更。",
        "",
        "## 待确认问题",
        "- [ ] 需求中的验收阈值、统计口径与验收范围是否确认？",
        "- [ ] 数据模型与接口契约（字段、错误码、权限）是否确认？",
        "- [ ] 是否需要数据库/配置迁移与回滚方案？",
        "- [ ] 是否有真实外部系统/设备/凭据需要人工准备？",
        "- [ ] 缺失工具采用安装、替代还是降级？",
        "- [ ] 适用 profiles、并行规模与信任阶段是否确认？",
        "",
    ]
    return "\n".join(lines)


def evaluate_checklist(text: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    sections = parse_sections(text)
    checklist: List[Dict[str, Any]] = []
    findings: List[Dict[str, Any]] = []
    for item_id, title, key in CHECKLIST:
        matched = [s for s in sections if match_item(item_id, s["title"]) and is_substantive(s["content"])]
        if matched:
            evidence = "line %d: %s" % (matched[0]["line"], matched[0]["title"])
            note = ""
            status = "pass"
        else:
            heading_only = [s for s in sections if match_item(item_id, s["title"])]
            status = "missing"
            note = "章节存在但内容不足或仅占位" if heading_only else "未找到对应章节"
            findings.append({
                "code": "E_SECTION_MISSING",
                "severity": "high",
                "item": item_id,
                "title": title,
                "message": "技术方案缺少可核对内容：%s（%s）" % (title, note),
            })
            evidence = ""
        checklist.append({
            "id": item_id,
            "key": key,
            "item": title,
            "status": status,
            "evidence": evidence,
            "note": note,
        })
    return checklist, findings


def check_conflicts(root: Path, text: str, detected_profiles: List[str]) -> Tuple[List[Dict[str, Any]], List[str], List[str]]:
    conflicts: List[Dict[str, Any]] = []
    sections = parse_sections(text)
    profile_sections = [s for s in sections if match_item("S7", s["title"])]
    profile_text = "\n".join(s["title"] + "\n" + s["content"] for s in profile_sections)
    declared = detect_profiles_in_text(profile_text)
    if not declared:
        declared = detect_profiles_in_text(text)
    if detected_profiles and not declared:
        conflicts.append({
            "code": "E_PROFILE_UNDECLARED",
            "severity": "high",
            "message": "项目探测到 profiles（%s），但技术方案未声明任何已知适用 profile" % ", ".join(detected_profiles),
        })
    elif detected_profiles and declared:
        missing = [p for p in detected_profiles if p not in declared]
        if missing:
            conflicts.append({
                "code": "E_PROFILE_MISMATCH",
                "severity": "high",
                "message": "技术方案声明的 profiles（%s）未覆盖项目探测到的 profiles：%s" % (
                    ", ".join(declared), ", ".join(missing)),
            })
    conflicts.extend(find_bypass_conflicts(text))
    return conflicts, declared, detected_profiles


def parse_approval_record(path: Path, label: str) -> Tuple[Optional[Dict[str, Any]], str]:
    if not path.is_file():
        return None, ""
    data, err = load_json_file(path)
    if err or not isinstance(data, dict):
        return {"invalid": True, "label": label, "error": err or "顶层不是对象"}, ""
    return data, label


def resolve_approval(
    root: Path,
    out_rel: str,
    input_rel: Optional[str],
    input_data: Dict[str, Any],
    approval_arg: Optional[str],
    cli_approved: bool,
    cli_approved_by: str,
    solution_text: str,
) -> Dict[str, Any]:
    solution_hash = sha256_text(solution_text)
    candidates: List[Tuple[Dict[str, Any], str]] = []
    if cli_approved:
        candidates.append(({
            "human_approved": True,
            "approved_by": cli_approved_by or "human (CLI --human-approved)",
            "source": "cli",
        }, "cli"))

    if approval_arg:
        rel = normalize_rel_path(approval_arg, "--approval")
        p = (root / rel).resolve(strict=False)
        if not is_within(p, root) or not p.is_file():
            raise SolutionError("E_APPROVAL", "指定的 --approval 不存在或越界: %s" % approval_arg)
        rec, label = parse_approval_record(p, rel)
        if rec is not None:
            candidates.append((rec, label))
    else:
        for label, p in (("solution-approval.json", root / "solution-approval.json"),
                         ((Path(out_rel) / "solution-approval.json").as_posix(), root / out_rel / "solution-approval.json")):
            rec, lbl = parse_approval_record(p, label)
            if rec is not None:
                candidates.append((rec, lbl))

    if input_data.get("human_approved") is True:
        rec = {
            "human_approved": True,
            "approved_by": input_data.get("approved_by", ""),
            "approved_at": input_data.get("approved_at", ""),
            "solution_sha256": input_data.get("solution_sha256", ""),
        }
        candidates.append((rec, input_rel or "efe-input.json"))

    valid: Optional[Tuple[Dict[str, Any], str]] = None
    stale: List[Dict[str, Any]] = []
    invalid: List[Dict[str, Any]] = []
    for rec, label in candidates:
        if rec.get("invalid"):
            invalid.append({"source": label, "message": "审批文件不是有效 JSON 对象: %s" % rec.get("error", "")})
            continue
        if rec.get("human_approved") is not True:
            continue
        expected_hash = rec.get("solution_sha256")
        if isinstance(expected_hash, str) and expected_hash.strip():
            if expected_hash.strip().lower() != solution_hash:
                stale.append({"source": label, "expected": expected_hash.strip().lower(), "actual": solution_hash})
                continue
        if valid is None:
            valid = (rec, label)
    if valid is not None:
        rec, label = valid
        return {
            "human_approved": True,
            "approved_by": str(rec.get("approved_by") or ""),
            "approved_at": str(rec.get("approved_at") or ""),
            "approval_source": label,
            "solution_sha256": solution_hash,
            "approval_stale": False,
            "stale_records": stale,
            "invalid_records": invalid,
        }
    return {
        "human_approved": False,
        "approved_by": "",
        "approved_at": "",
        "approval_source": "",
        "solution_sha256": solution_hash,
        "approval_stale": bool(stale),
        "stale_records": stale,
        "invalid_records": invalid,
    }


def build_markdown(review: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# 技术方案审核（solution review）")
    lines.append("")
    lines.append("> 本工具只按可核对清单审核技术方案并给出门禁结论；不替代人类技术决策。AI 草案只是待审核起点，不得当作已批准方案。")
    lines.append("")
    lines.append("- 生成时间：%s" % review["generated_at"])
    lines.append("- 项目根：`%s`" % review["root"])
    lines.append("- 方案来源：`%s`；方案路径：`%s`" % (review["source"], review["solution_path"] or "-"))
    lines.append("- AI 草案：`%s`；草案路径：`%s`" % (str(review["draft_generated"]).lower(), review["draft_path"] or "-"))
    lines.append("- 门禁结论：**%s**（`%s`，退出码 `%s`）" % (review["conclusion_zh"], review["gate_status"], review["exit_code"]))
    lines.append("- 人工确认（human_approved）：`%s`；确认人：`%s`；来源：`%s`" % (
        str(review["human_approved"]).lower(), review["approved_by"] or "-", review["approval_source"] or "-"))
    lines.append("- 可进入 worker-plan / 开发：`%s`" % str(review["can_proceed_to_plan"]).lower())
    lines.append("")
    lines.append("## 下一步")
    lines.append("")
    lines.append("- %s" % review["next_action"])
    lines.append("")
    lines.append("## 可核对清单")
    lines.append("")
    lines.append("| 编号 | 检查项 | 状态 | 证据 | 说明 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for item in review["checklist"]:
        lines.append("| %s | %s | %s | %s | %s |" % (
            item["id"], item["item"], item["status"], item["evidence"] or "-", item["note"] or "-"))
    lines.append("")
    lines.append("## 问题与冲突（%d）" % (len(review["findings"]) + len(review["conflicts"])))
    lines.append("")
    if review["findings"] or review["conflicts"]:
        for f in review["findings"]:
            lines.append("- [%s] `%s` %s" % (f.get("severity", "high"), f.get("code", "E_FINDING"), f.get("message", "")))
        for c in review["conflicts"]:
            lines.append("- [%s] `%s` %s" % (c.get("severity", "high"), c.get("code", "E_CONFLICT"), c.get("message", "")))
    else:
        lines.append("- 无")
    lines.append("")
    lines.append("## 待确认问题（%d）" % len(review["pending_questions"]))
    lines.append("")
    if review["pending_questions"]:
        for q in review["pending_questions"]:
            lines.append("- %s" % q)
    else:
        lines.append("- 无")
    lines.append("")
    lines.append("## 人工确认方式")
    lines.append("")
    lines.append("- 人类审核技术方案/草案后，在 `efe-input.json` 或 `solution-approval.json` 中显式写 `human_approved: true`（建议同时写 `approved_by` 与 `solution_sha256` 防过期），或在命令中传 `--human-approved --approved-by <确认人>`。")
    lines.append("- 未通过门禁或未确认前，不生成 worker-plan、不开始开发实现；不得把草案当已批准。")
    lines.append("- 当前方案 SHA-256：`%s`" % review["solution_sha256"])
    lines.append("")
    lines.append("## 边界")
    lines.append("")
    lines.append("- 不重写人类提供的技术方案；仅在无人类方案且存在需求/业务流程/环境输入时生成 `technical-solution.draft.md` 草案供人类审核。")
    lines.append("- 不执行目标项目代码、不联网、不打印凭据；不替代人类技术决策、业务验收与合并/发布审批。")
    lines.append("")
    return "\n".join(lines)


def run_review(
    root: Path,
    out_rel: str,
    solution_arg: Optional[str],
    input_arg: Optional[str],
    approval_arg: Optional[str],
    cli_approved: bool,
    cli_approved_by: str,
    stack_arg: Optional[str],
    write_files: bool,
) -> Dict[str, Any]:
    input_rel, input_data = load_input_data(root, input_arg)
    if stack_arg is not None:
        detected_profiles = parse_stack_arg(stack_arg)
        _det, signals = detect_stack(root)
    else:
        detected_profiles, signals = detect_stack(root)

    human = discover_human_solution(root, input_data, solution_arg)
    reqs = discover_requirements(root, input_data)
    out_dir = root / out_rel
    draft_rel = (Path(out_rel) / "technical-solution.draft.md").as_posix()
    draft_path = root / draft_rel
    root_draft = root / "technical-solution.draft.md"

    findings: List[Dict[str, Any]] = []
    conflicts: List[Dict[str, Any]] = []
    draft_generated = False
    draft_written = False
    source = "missing"
    solution_path: Optional[str] = None
    solution_files: List[str] = []
    text = ""

    if human["found"]:
        source = "human"
        solution_path = human["path"]
        solution_files = human["files"]
        text = human["text"]
    else:
        if human.get("missing_declared"):
            findings.append({
                "code": "E_SOLUTION_PATH_MISSING",
                "severity": "high",
                "message": "efe-input.json 指定的 technical_solution 不存在：%s" % human.get("path"),
            })
        req_present = any(reqs[k]["present"] for k in ("requirements", "business_flows", "environment"))
        if req_present:
            source = "draft"
            draft_generated = True
            solution_path = draft_rel
            text = generate_draft(root, detected_profiles, signals, reqs)
            if write_files:
                out_dir.mkdir(parents=True, exist_ok=True)
                draft_path.write_text(text, encoding="utf-8", newline="\n")
                draft_written = True
        elif draft_path.is_file():
            source = "draft"
            draft_generated = True
            solution_path = draft_rel
            text = read_text_file(draft_path)
            draft_written = False
        elif root_draft.is_file():
            source = "draft"
            draft_generated = True
            solution_path = "technical-solution.draft.md"
            text = read_text_file(root_draft)
            draft_written = False
        else:
            source = "missing"
            solution_path = None
            text = ""

    checklist: List[Dict[str, Any]] = []
    declared_profiles: List[str] = []
    pending_questions: List[str] = []
    if source != "missing":
        checklist, section_findings = evaluate_checklist(text)
        findings.extend(section_findings)
        conflicts, declared_profiles, detected_profiles = check_conflicts(root, text, detected_profiles)
        pending_questions = extract_pending_questions(text)
    else:
        findings.append({
            "code": "E_SOLUTION_MISSING",
            "severity": "high",
            "message": "未找到技术方案，也未找到需求/业务流程/环境输入（requirements.md / business-flows.md / environment.md / efe-input.json）",
        })

    approval = resolve_approval(
        root, out_rel, input_rel, input_data, approval_arg, cli_approved, cli_approved_by, text,
    )
    human_approved = bool(approval["human_approved"]) and source != "missing"
    if approval.get("approval_stale") and not approval["human_approved"]:
        findings.append({
            "code": "E_APPROVAL_STALE",
            "severity": "high",
            "message": "人工确认记录的 solution_sha256 与当前方案/草案不一致，确认已过期，需重新审核确认",
        })
    for inv in approval.get("invalid_records") or []:
        findings.append({
            "code": "E_APPROVAL_INVALID",
            "severity": "medium",
            "message": "审批文件无效（%s）：%s" % (inv.get("source"), inv.get("message")),
        })

    checklist_failed = [c for c in checklist if c["status"] != "pass"]
    if source == "missing":
        gate_status = "missing"
        conclusion_zh = "待补"
        next_action = "请提供 technical-solution.md / solution/ 人类技术方案，或提供 requirements.md / business-flows.md / environment.md 让 $efe 自动起草技术方案草案；通过门禁与 human_approved 后再继续。"
    elif checklist_failed or conflicts:
        gate_status = "fail"
        conclusion_zh = "不通过"
        next_action = "按 findings/conflicts 补齐技术方案（范围/非目标、架构与模块边界、数据与接口、测试/验收标准、风险、适用 profiles、依赖和环境、迁移/回滚、人工审批点）并消除冲突后重新审核。"
    elif not human_approved:
        gate_status = "pending_human"
        conclusion_zh = "待补"
        if source == "draft":
            next_action = "AI 草案已生成（%s），需人类审核并通过 human_approved 确认后，才自动生成 worker-plan 并进入开发；未确认前停在待人工，不开始实现。" % solution_path
        else:
            next_action = "技术方案清单已通过，但尚未人工确认（human_approved=false）；请人工审核后显式确认，确认前不生成 worker-plan、不开始开发。"
    else:
        gate_status = "pass"
        conclusion_zh = "通过"
        next_action = "技术方案门禁通过且已人工确认，可继续自动生成 worker-plan 并进入后续自动开发交付流程（仍遵守不自动合并/发布/凭据/真实外部系统等人工边界）。"

    can_proceed = gate_status == "pass" and human_approved and source != "missing"
    exit_code = 0 if can_proceed else 1
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    outputs = {
        "review_markdown": (Path(out_rel) / "solution-review.md").as_posix(),
        "review_json": (Path(out_rel) / "solution-review.json").as_posix(),
        "draft": draft_rel if draft_generated else "",
    }
    review: Dict[str, Any] = {
        "schema_version": 1,
        "tool": TOOL_NAME,
        "version": TOOL_VERSION,
        "generated_at": now,
        "root": str(root),
        "out_dir": out_rel,
        "source": source,
        "solution_path": solution_path,
        "solution_files": solution_files,
        "draft_generated": draft_generated,
        "draft_written": draft_written,
        "draft_path": draft_rel if draft_generated else "",
        "inputs": {
            "efe_input": input_rel,
            "requirements": {k: {"path": v["path"], "present": v["present"], "source": v["source"]} for k, v in reqs.items()},
        },
        "detected_profiles": detected_profiles,
        "declared_profiles": declared_profiles,
        "checklist": checklist,
        "findings": findings,
        "conflicts": conflicts,
        "pending_questions": pending_questions,
        "human_approved": human_approved,
        "approved_by": approval["approved_by"],
        "approved_at": approval["approved_at"],
        "approval_source": approval["approval_source"],
        "solution_sha256": approval["solution_sha256"],
        "approval_stale": approval["approval_stale"],
        "gate_status": gate_status,
        "conclusion_zh": conclusion_zh,
        "can_proceed_to_plan": can_proceed,
        "exit_code": exit_code,
        "next_action": next_action,
        "outputs": outputs,
        "notes": "只审核技术方案并给出门禁结论；不替代人类技术决策，不把 AI 草案当已批准方案；不自动合并/发布/使用凭据/对接真实外部系统。",
    }
    markdown = build_markdown(review)
    review["markdown"] = markdown
    if write_files:
        out_dir.mkdir(parents=True, exist_ok=True)
        json_payload = dict(review)
        json_payload.pop("markdown", None)
        (out_dir / "solution-review.json").write_text(
            json.dumps(json_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        (out_dir / "solution-review.md").write_text(markdown, encoding="utf-8", newline="\n")
    return review


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="efe_solution_review.py",
        description="EFE technical solution review gate: review human solution or draft from requirements; require gate pass + human_approved before worker-plan/development.",
    )
    p.add_argument("--root", default=".", help="target project root (default: .)")
    p.add_argument("--out", default="efe-output", help="output directory relative to --root (default: efe-output)")
    p.add_argument("--solution", default=None, help="human technical solution path (relative to --root); overrides discovery")
    p.add_argument("--input", default=None, help="efe-input.json path relative to --root (default: efe-input.json if present)")
    p.add_argument("--approval", default=None, help="human approval JSON path relative to --root (default: solution-approval.json / <out>/solution-approval.json / efe-input.json)")
    p.add_argument("--human-approved", action="store_true", help="explicit human approval for the reviewed solution/draft")
    p.add_argument("--approved-by", default="", help="approver name for --human-approved")
    p.add_argument("--stack", default=None, help="comma-separated profiles overriding auto-detection (or 'none')")
    p.add_argument("--json", action="store_true", help="print review JSON to stdout instead of Markdown")
    p.add_argument("--no-write", action="store_true", help="do not write draft/review files")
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
        review = run_review(
            root, out_rel, args.solution, args.input, args.approval,
            args.human_approved, args.approved_by, args.stack, not args.no_write,
        )
    except SolutionError as exc:
        print("[ERROR] %s: %s" % (exc.code, exc.message), file=sys.stderr)
        return 2
    except OSError as exc:
        print("[ERROR] 写入/读取失败: %s" % exc, file=sys.stderr)
        return 2

    if args.json:
        out = dict(review)
        out.pop("markdown", None)
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(review["markdown"])
        print("[门禁结论] %s（%s）；human_approved=%s；可进入 worker-plan=%s" % (
            review["conclusion_zh"], review["gate_status"],
            str(review["human_approved"]).lower(), str(review["can_proceed_to_plan"]).lower()))
    return int(review["exit_code"])


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
