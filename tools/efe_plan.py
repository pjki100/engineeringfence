#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EFE automatic multi-worker scheduling plan (Python 3.10+ standard library only).

Reads project structure/stack and optional inputs (requirements.md,
business-flows.md, environment.md, efe-input.json, technical solution,
solution-review.json, preflight.json) and writes:
  <root>/<out>/worker-plan.md
  <root>/<out>/worker-plan.json

The plan is generated automatically by ``$efe`` so users do not need to write a
worker scheduling plan by hand. It never executes target-project code, never
creates threads/workers, and never spends platform quota: creating workers
still requires Capy crew/thread permission and explicit user confirmation.

Exit codes:
  0  plan generated (may be draft/needs_input if inputs or gates are pending)
  2  usage / input error
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

TOOL_NAME = "efe_plan"
TOOL_VERSION = "1.0.0"

PROFILE_ORDER = (
    "backend", "pc", "miniapp", "performance",
    "api_latency", "delivery", "ui_compare", "flow_verify",
)
SKIP_DIRS = {".git", "node_modules", "dist", "build", "efe-output", "verification", "results", "workers", "__pycache__"}
SHARED_MANIFESTS = ("package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "pom.xml", "build.gradle", "build.gradle.kts")
ROOT_SHARED_PATTERNS = (
    "fence-profiles.json", "delivery-outputs.json", "delivery/**",
    "QUALITY_GATE_REPORT.md", "QUALITY_GATE_DECISION.json",
    "verification/**", "efe-output/**",
    "AGENTS.md", "CREW.md", "ownership.tsv", "feature-map.tsv", "lessons-ledger.tsv", "decision-log.tsv",
)


class PlanError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def normalize_rel_path(value: str, label: str = "路径") -> str:
    s = value.strip().replace("\\", "/")
    if not s or s.startswith("/") or re.match(r"^[A-Za-z]:", s) or s.startswith("//"):
        raise PlanError("E_PATH", "%s 必须是 --root 内的相对路径" % label)
    parts = [p for p in s.split("/") if p not in ("", ".")]
    if not parts or ".." in parts:
        raise PlanError("E_PATH", "%s 必须是 --root 内的相对路径（不允许 ..）" % label)
    return "/".join(parts)


def normalize_out_arg(value: str) -> str:
    return normalize_rel_path(value, "--out")


def parse_stack_arg(value: str) -> List[str]:
    names = [p.strip() for p in value.split(",") if p.strip()]
    if not names:
        raise PlanError("E_STACK", "--stack 不能为空；使用逗号分隔的 profile 名")
    if names == ["none"]:
        return []
    unknown = [n for n in names if n not in PROFILE_ORDER]
    if unknown:
        raise PlanError("E_STACK", "--stack 含未知 profile: %s；允许: %s 或 none" % (", ".join(unknown), ", ".join(PROFILE_ORDER)))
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


def load_json_file(path: Path) -> Tuple[Optional[Any], str]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), ""
    except Exception as exc:
        return None, str(exc)


def load_input_data(root: Path, input_arg: Optional[str]) -> Tuple[Optional[str], Dict[str, Any]]:
    if input_arg:
        rel = normalize_rel_path(input_arg, "--input")
        p = (root / rel).resolve(strict=False)
        if not is_within(p, root) or not p.is_file():
            raise PlanError("E_INPUT", "指定的 --input 不存在或越界: %s" % input_arg)
        data, err = load_json_file(p)
        if err or not isinstance(data, dict):
            raise PlanError("E_INPUT", "--input 不是有效 JSON 对象: %s" % (err or "顶层不是对象"))
        return rel, data
    default = root / "efe-input.json"
    if default.is_file():
        data, err = load_json_file(default)
        if err or not isinstance(data, dict):
            raise PlanError("E_INPUT", "efe-input.json 不是有效 JSON 对象: %s" % (err or "顶层不是对象"))
        return "efe-input.json", data
    return None, {}


def resolve_input_text(root: Path, value: Any) -> Tuple[Optional[str], str]:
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
    except PlanError:
        return None, value
    p = (root / rel).resolve(strict=False)
    if is_within(p, root) and p.is_file():
        return rel, read_text_file(p)
    if p.is_dir() and is_within(p, root):
        texts = []
        for child in sorted(p.rglob("*.md")) + sorted(p.rglob("*.txt")):
            if child.is_file():
                texts.append(read_text_file(child))
        if texts:
            return rel, "\n\n".join(texts)
    if "\n" in value or re.search(r"[\u4e00-\u9fff]", value) or len(value) > 80:
        return None, value
    return rel, ""


def discover_inputs(root: Path, out_rel: str, input_data: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    inputs: Dict[str, Dict[str, Any]] = {}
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
        inputs[key] = {"path": path, "present": bool(text.strip()), "source": source}

    sol_path: Optional[str] = None
    sol_draft = False
    declared = input_data.get("technical_solution") or input_data.get("technicalSolution")
    if isinstance(declared, str) and declared.strip():
        try:
            rel = normalize_rel_path(declared, "technical_solution")
            p = (root / rel).resolve(strict=False)
            if is_within(p, root) and (p.is_file() or p.is_dir()):
                sol_path = rel
        except PlanError:
            pass
    if sol_path is None:
        for name in ("technical-solution.md", "technical-solution.txt"):
            if (root / name).is_file():
                sol_path = name
                break
    if sol_path is None and (root / "solution").is_dir():
        if any(p.is_file() for p in (root / "solution").rglob("*") if p.suffix.lower() in (".md", ".txt")):
            sol_path = "solution/"
    if sol_path is None:
        draft_rel = (Path(out_rel) / "technical-solution.draft.md").as_posix()
        if (root / draft_rel).is_file():
            sol_path = draft_rel
            sol_draft = True
        elif (root / "technical-solution.draft.md").is_file():
            sol_path = "technical-solution.draft.md"
            sol_draft = True
    inputs["technical_solution"] = {"path": sol_path, "present": sol_path is not None, "draft": sol_draft}

    review_rel = (Path(out_rel) / "solution-review.json").as_posix()
    review_data: Optional[Dict[str, Any]] = None
    review_error = ""
    if (root / review_rel).is_file():
        data, err = load_json_file(root / review_rel)
        if err or not isinstance(data, dict):
            review_error = err or "顶层不是对象"
        else:
            review_data = data
    inputs["solution_review"] = {
        "path": review_rel if (root / review_rel).is_file() else None,
        "present": review_data is not None,
        "error": review_error,
        "gate_status": (review_data or {}).get("gate_status"),
        "conclusion_zh": (review_data or {}).get("conclusion_zh"),
        "human_approved": bool((review_data or {}).get("human_approved")),
        "can_proceed_to_plan": bool((review_data or {}).get("can_proceed_to_plan")),
        "source": (review_data or {}).get("source"),
        "pending_questions": list((review_data or {}).get("pending_questions") or []),
        "declared_profiles": list((review_data or {}).get("declared_profiles") or []),
    }

    pf_rel = (Path(out_rel) / "preflight.json").as_posix()
    pf_data: Optional[Dict[str, Any]] = None
    pf_error = ""
    if (root / pf_rel).is_file():
        data, err = load_json_file(root / pf_rel)
        if err or not isinstance(data, dict):
            pf_error = err or "顶层不是对象"
        else:
            pf_data = data
    pf_summary = (pf_data or {}).get("summary") if isinstance((pf_data or {}).get("summary"), dict) else {}
    inputs["preflight"] = {
        "path": pf_rel if (root / pf_rel).is_file() else None,
        "present": pf_data is not None,
        "error": pf_error,
        "status": pf_summary.get("status") or (pf_data or {}).get("status"),
        "missing_required": list(pf_summary.get("missing_required") or []),
        "missing_optional": list(pf_summary.get("missing_optional") or []),
        "warnings": list(pf_summary.get("warnings") or []),
    }
    return inputs


def parse_trust_stage(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value if value >= 1 else None
    if isinstance(value, str):
        m = re.search(r"(\d+)", value)
        if m:
            n = int(m.group(1))
            return n if n >= 1 else None
    return None


def parallelism_policy(input_data: Dict[str, Any], trust_stage_arg: Optional[str]) -> Dict[str, Any]:
    stage = parse_trust_stage(trust_stage_arg if trust_stage_arg is not None else input_data.get("trust_stage"))
    if stage is None:
        stage = 1
        stage_source = "default"
    else:
        stage_source = "input/cli"
    if stage <= 2:
        stage_cap = 3
        basis = "信任阶段 Stage 1–2：默认 2–3 个 worker，建议上限 3"
    elif stage == 3:
        stage_cap = 8
        basis = "信任阶段 Stage 3：可扩到 4–8 个 worker，建议上限 8"
    else:
        stage_cap = 8
        basis = "信任阶段 Stage 4/5：需人类批准，建议上限 8 且创建前须人工确认"
    cap = stage_cap
    raw_cap = input_data.get("parallelism_cap")
    if raw_cap is not None and raw_cap != "":
        if isinstance(raw_cap, bool):
            raise PlanError("E_INPUT", "efe-input.json parallelism_cap 必须为正整数")
        try:
            parsed_cap = int(raw_cap)
        except (TypeError, ValueError):
            raise PlanError("E_INPUT", "efe-input.json parallelism_cap 必须为正整数")
        if parsed_cap < 1:
            raise PlanError("E_INPUT", "efe-input.json parallelism_cap 必须 >= 1")
        cap = min(cap, parsed_cap)
        basis += "；输入 parallelism_cap=%d，取较小值" % parsed_cap
    return {"trust_stage": stage, "stage_source": stage_source, "stage_cap": stage_cap, "cap": cap, "basis": basis}


def profile_owns(profile: str, rel_root: str) -> List[str]:
    if rel_root and rel_root != ".":
        if profile in ("backend", "pc", "miniapp", "api_latency", "delivery"):
            return [rel_root + "/**"]
        if profile == "performance":
            return ["performance/**"]
    if profile == "backend":
        return ["sql/**", "src/main/java/**", "src/main/resources/**", "src/test/java/**"]
    if profile == "pc":
        return ["src/**", "index.html", "vite.config.*", "tsconfig*.json"]
    if profile == "miniapp":
        return ["src/**", "pages.json", "manifest.json", "project.config.json"]
    if profile == "performance":
        return ["performance/**"]
    if profile == "api_latency":
        return ["api-inventory.csv", "api-samples.csv", "api-latency-*.json", "api-latency-plans/**"]
    if profile == "ui_compare":
        return ["ui-compare/**"]
    if profile == "flow_verify":
        return ["flow-verification/**"]
    if profile == "delivery":
        return ["delivery/**"]
    return []


def add_ownership(ownership: List[Dict[str, str]], pattern: str, owner: str, note: str = "") -> None:
    pattern = pattern.replace("\\", "/")
    for item in ownership:
        if item["pattern"] == pattern:
            return
    ownership.append({"pattern": pattern, "owner": owner, "note": note})


def pattern_specificity(pattern: str) -> Tuple[int, int, int]:
    exact = 1 if ("*" not in pattern and "?" not in pattern) else 0
    literal = sum(1 for ch in pattern if ch not in "*?")
    return exact, literal, len(pattern)


def resolve_owner(rel_path: str, ownership: Iterable[Dict[str, str]]) -> Optional[str]:
    path = rel_path.replace("\\", "/").lstrip("./")
    matches = []
    for item in ownership:
        pattern = item["pattern"]
        if path == pattern or fnmatch.fnmatch(path, pattern):
            matches.append(item)
    if not matches:
        return None
    matches.sort(key=lambda it: pattern_specificity(it["pattern"]), reverse=True)
    return matches[0]["owner"]


def build_lanes(root: Path, effective_profiles: List[str], signals: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]]]:
    roots = signals.get("profile_roots") or {}
    lanes: List[Dict[str, Any]] = []
    ownership: List[Dict[str, str]] = []

    def profs(*names: str) -> List[str]:
        return [p for p in names if p in effective_profiles]

    impl_ids: List[str] = []
    verify_ids: List[str] = []

    if "backend" in effective_profiles:
        owns = profile_owns("backend", roots.get("backend", "."))
        for pat in owns:
            add_ownership(ownership, pat, "backend-dev", "后端模块实现")
        lanes.append({
            "id": "backend-dev", "role": "backend", "name": "后端实现 worker", "group": "implementation",
            "scope": "后端模块实现（Java / RuoYi 风格 MVC / Mapper XML / SQL 迁移）；SQL 只放 Mapper XML，禁止 DDL",
            "owns": owns, "depends_on": [], "gates": profs("backend"),
            "evidence": ["profiles/backend.json 静态检查输出", "项目 typecheck/lint/单测/build 日志（授权范围内）", "O01 可运行模块证据", "O02 接口测试报告（与 api-performance-verifier 协作）"],
            "review_owner": "independent-reviewer",
            "must_not_edit": ["efe-output/**", "fence-profiles.json", "delivery-outputs.json", "verification/review/**"],
            "notes": "一个文件同一时刻只有一个写入者；共享依赖清单/锁文件由 integrator 单写端协调",
        })
        impl_ids.append("backend-dev")

    if "pc" in effective_profiles:
        owns = profile_owns("pc", roots.get("pc", "."))
        for pat in owns:
            add_ownership(ownership, pat, "pc-dev", "PC 前端实现")
        lanes.append({
            "id": "pc-dev", "role": "pc", "name": "PC 前端实现 worker", "group": "implementation",
            "scope": "PC 前端实现（Vue 3 + TypeScript）；按 pc profile 规则与并行隔离规范",
            "owns": owns, "depends_on": [], "gates": profs("pc"),
            "evidence": ["profiles/pc.json 静态检查输出", "typecheck/lint/单测/build 日志（授权范围内）", "O03 UI 对比证据（与 test-verifier 协作）"],
            "review_owner": "independent-reviewer",
            "must_not_edit": ["efe-output/**", "fence-profiles.json", "delivery-outputs.json", "verification/review/**"],
            "notes": "独立 worktree/端口/缓存/浏览器会话；共享文件向 integrator 提变更请求",
        })
        impl_ids.append("pc-dev")

    if "miniapp" in effective_profiles:
        owns = profile_owns("miniapp", roots.get("miniapp", "."))
        for pat in owns:
            add_ownership(ownership, pat, "miniapp-dev", "小程序实现")
        lanes.append({
            "id": "miniapp-dev", "role": "miniapp", "name": "小程序实现 worker", "group": "implementation",
            "scope": "小程序实现（uni-app → mp-weixin）；不传 dist 时开发目录估算不等于真实包体",
            "owns": owns, "depends_on": [], "gates": profs("miniapp"),
            "evidence": ["profiles/miniapp.json 静态检查输出", "构建产物/包体说明", "微信开发者工具/真机验证记录（工具可用时；缺失记 BLOCKED_TOOL）"],
            "review_owner": "independent-reviewer",
            "must_not_edit": ["efe-output/**", "fence-profiles.json", "delivery-outputs.json", "verification/review/**"],
            "notes": "独立工作区/构建输出/无头运行时/登录态存储/网络 mock；汇合后重建同一版本交叉回归",
        })
        impl_ids.append("miniapp-dev")

    if any(p in effective_profiles for p in ("backend", "api_latency", "performance")):
        owns: List[str] = []
        for pname in ("api_latency", "performance"):
            if pname in effective_profiles:
                for pat in profile_owns(pname, roots.get(pname, ".")):
                    if pat not in owns:
                        owns.append(pat)
        for pat in owns:
            add_ownership(ownership, pat, "api-performance-verifier", "接口性能与压测证据")
        deps = [i for i in ("backend-dev",) if i in impl_ids]
        gates = profs("api_latency", "performance")
        lanes.append({
            "id": "api-performance-verifier", "role": "performance/API", "name": "接口性能/压测验证 worker", "group": "verification",
            "scope": "API-3S 逐接口报告、性能计划/预算/原始样本/结果与 O02 证据；不发请求、不发流量",
            "owns": owns, "depends_on": deps, "gates": gates,
            "evidence": ["profiles/api_latency.json", "profiles/performance.json（如适用）", "api-inventory.csv / api-samples.csv", "性能 plan/budget/raw/report", "O02 逐接口中文报告（方案优先 > 逐接口授权 > 3000ms 兜底）"],
            "review_owner": "independent-reviewer",
            "must_not_edit": ["backend/**", "pc/**", "miniapp/**", "efe-output/**", "verification/review/**"],
            "notes": "真实压测/发流量须人工授权与独立环境；缺失压测工具记 BLOCKED_TOOL 或使用已有合规样本",
        })
        verify_ids.append("api-performance-verifier")

    if any(p in effective_profiles for p in ("pc", "miniapp", "ui_compare", "flow_verify")):
        owns = []
        for pname in ("ui_compare", "flow_verify"):
            if pname in effective_profiles:
                for pat in profile_owns(pname, roots.get(pname, ".")):
                    if pat not in owns:
                        owns.append(pat)
        if "tests/**" not in owns:
            owns.append("tests/**")
        for pat in owns:
            add_ownership(ownership, pat, "test-verifier", "测试验证与 UI/流程证据")
        deps = [i for i in ("backend-dev", "pc-dev", "miniapp-dev") if i in impl_ids]
        gates = profs("ui_compare", "flow_verify", "delivery")
        lanes.append({
            "id": "test-verifier", "role": "test-verification", "name": "测试验证 worker", "group": "verification",
            "scope": "UI 同状态对比（O03）、流程验证（O04）与测试证据核对；不伪造截图/结果",
            "owns": owns, "depends_on": deps, "gates": gates,
            "evidence": ["ui-compare/manifest.json + 同页签/同状态真实截图（如适用）", "flow-verification/plan.json/results.json/evidence（如适用）", "O03/O04 报告", "项目测试命令输出（授权范围内）"],
            "review_owner": "independent-reviewer",
            "must_not_edit": ["backend/**", "pc/**", "miniapp/**", "efe-output/**", "verification/review/**"],
            "notes": "UI/流程真实执行由 Ego/Playwright/computer use/API 脚本完成；工具失败记 BLOCKED_TOOL",
        })
        verify_ids.append("test-verifier")

    if effective_profiles:
        shared_patterns = list(ROOT_SHARED_PATTERNS)
        # dependency manifests inside module roots are shared single-writer files
        for d in candidate_dirs(root):
            rel_prefix = "" if d == root else d.relative_to(root).as_posix() + "/"
            for fname in SHARED_MANIFESTS:
                if (d / fname).is_file():
                    shared_patterns.append(rel_prefix + fname)
        for pat in shared_patterns:
            add_ownership(ownership, pat, "integrator", "共享文件/交付汇总（单写端）")
        add_ownership(ownership, "verification/review/**", "independent-reviewer", "独立审核记录与缺陷单")
        add_ownership(ownership, "reports/**", "independent-reviewer", "独立审核/验收报告")

        all_prior = impl_ids + verify_ids
        lanes.append({
            "id": "integrator", "role": "integration", "name": "集成/协调 worker", "group": "integrate",
            "scope": "共享文件与交付汇总（fence-profiles.json、O01–O10、质量门、证据索引）、汇合交叉回归与协调",
            "owns": [p for p in shared_patterns if p not in ("verification/review/**", "reports/**")],
            "depends_on": all_prior, "gates": list(effective_profiles) + ["fence_gate", "fence_profiles"],
            "evidence": ["fence-profiles.json", "delivery-outputs.json（O01–O10）", "QUALITY_GATE_REPORT.md", "QUALITY_GATE_DECISION.json", "汇合交叉回归报告（重建同一版本跑全量 profiles 与 fence_gate/fence_profiles --require-acceptance）"],
            "review_owner": "independent-reviewer",
            "must_not_edit": ["verification/review/**", "reports/**"],
            "notes": "公共文件单写端；集成期间不并行重启服务或跑写用例；先提交被测代码得到被测 head 再提交报告/证据",
        })
        lanes.append({
            "id": "independent-reviewer", "role": "independent-review", "name": "独立审核 worker", "group": "review",
            "scope": "独立审核（8 条清单 + 视觉复审）、核对最新 head 与证据、写缺陷单；不修改实现/共享交付文件",
            "owns": ["verification/review/**", "reports/**"],
            "depends_on": ["integrator"], "gates": ["fence_gate", "fence_profiles"],
            "evidence": ["verification/review/review-report.md", "缺陷清单（defect_id/级别/状态/复验）", "审核轮次记录（审核者/时间/head/结论）"],
            "review_owner": "human",
            "must_not_edit": [p["pattern"] for p in ownership if p["owner"] != "independent-reviewer"],
            "notes": "实现与审核分离：不得审核自己的实现；优先不同模型/底座；零缺陷才提交人类验收",
        })

    for lane in lanes:
        lane.setdefault("branch_suggestion", "feat/" + lane["id"])
        lane.setdefault("worktree_suggestion", "../worktrees/" + lane["id"])
    return lanes, ownership


def assign_waves(lanes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not lanes:
        return []
    group_order = ["implementation", "verification", "integrate", "review"]
    group_names = {
        "implementation": "实现波次（可并行）",
        "verification": "验证波次（可并行）",
        "integrate": "集成波次（单协调者）",
        "review": "独立审核波次（与实现分离）",
    }
    waves: List[Dict[str, Any]] = []
    wave_no = 0
    for group in group_order:
        group_lanes = [l for l in lanes if l["group"] == group]
        if not group_lanes:
            continue
        wave_no += 1
        lane_ids = [l["id"] for l in group_lanes]
        deps: List[str] = []
        for l in group_lanes:
            l["wave"] = wave_no
            for d in l["depends_on"]:
                if d not in deps:
                    deps.append(d)
        waves.append({
            "wave": wave_no,
            "name": group_names[group],
            "parallel": len(group_lanes) > 1,
            "lanes": lane_ids,
            "depends_on": deps,
        })
    return waves


def build_plan(
    root: Path,
    out_rel: str,
    stack_arg: Optional[str],
    input_arg: Optional[str],
    trust_stage_arg: Optional[str],
) -> Dict[str, Any]:
    input_rel, input_data = load_input_data(root, input_arg)
    if stack_arg is not None:
        detected_profiles = parse_stack_arg(stack_arg)
        _det, signals = detect_stack(root)
    else:
        detected_profiles, signals = detect_stack(root)
    inputs = discover_inputs(root, out_rel, input_data)
    review = inputs["solution_review"]
    preflight = inputs["preflight"]

    declared = [p for p in (review.get("declared_profiles") or []) if p in PROFILE_ORDER]
    effective = [p for p in PROFILE_ORDER if p in set(detected_profiles) | set(declared)]
    if stack_arg is not None:
        effective = [p for p in PROFILE_ORDER if p in set(detected_profiles)]
        detected_profiles = list(effective)
    policy = parallelism_policy(input_data, trust_stage_arg)

    pending_inputs: List[Dict[str, Any]] = []
    if not inputs["requirements"]["present"]:
        pending_inputs.append({"item": "需求说明（requirements.md 或 efe-input.json）", "reason": "未提供需求输入；范围、验收标准与业务流程待补", "required": True})
    if not inputs["business_flows"]["present"]:
        pending_inputs.append({"item": "业务流程（business-flows.md）", "reason": "流程验证（O04）与 UI/流程用例待补；不阻塞静态检查", "required": False})
    if not inputs["environment"]["present"]:
        pending_inputs.append({"item": "环境说明（environment.md）", "reason": "依赖、端口、账号与工具环境待补；影响环境准备与预检对照", "required": False})
    if not inputs["technical_solution"]["present"]:
        pending_inputs.append({"item": "技术方案（technical-solution.md 或已审核草案）", "reason": "须先通过 solution-review 门禁与 human_approved 确认", "required": True})
    if not review["present"]:
        pending_inputs.append({"item": "技术方案审核结论（efe-output/solution-review.json）", "reason": "未提供审核结论；本计划为草案，须先运行 tools/efe_solution_review.py 并通过门禁/人工确认", "required": True})
    elif not review["can_proceed_to_plan"]:
        pending_inputs.append({
            "item": "技术方案门禁 / 人工确认",
            "reason": "gate_status=%s，human_approved=%s；未通过/未确认前不得开始开发" % (review.get("gate_status"), str(review.get("human_approved")).lower()),
            "required": True,
        })
    if not preflight["present"]:
        pending_inputs.append({"item": "工具前置检查（efe-output/preflight.json）", "reason": "建议先运行 tools/efe_preflight.py；缺失工具需安装或回退", "required": False})
    elif preflight.get("status") in ("blocked", "degraded"):
        miss_req = [m.get("name", m.get("id", "")) for m in (preflight.get("missing_required") or [])]
        miss_opt = [m.get("name", m.get("id", "")) for m in (preflight.get("missing_optional") or [])]
        detail = []
        if miss_req:
            detail.append("缺失必需/按栈需要工具：%s" % ", ".join(miss_req))
        if miss_opt:
            detail.append("未检测到可选工具：%s" % ", ".join(miss_opt[:8]))
        pending_inputs.append({
            "item": "工具前置检查缺失项（%s）" % preflight.get("status"),
            "reason": "；".join(detail) + "；相关验证记 BLOCKED_TOOL/降级说明，工具缺失不是业务失败",
            "required": False,
        })
    if not effective:
        pending_inputs.append({"item": "项目结构 / 技术栈", "reason": "未探测到适用 profiles；补充代码结构、fence-profiles.json 或技术方案中的适用 profiles", "required": True})

    lanes, ownership = build_lanes(root, effective, signals)
    waves = assign_waves(lanes)
    max_parallel = max((len(w["lanes"]) for w in waves), default=0)
    suggested_max = min(policy["cap"], max_parallel) if lanes else 0

    solution_gate_satisfied = bool(review["present"] and review["can_proceed_to_plan"])
    if not lanes:
        plan_status = "needs_input"
    elif solution_gate_satisfied:
        plan_status = "ready"
    else:
        plan_status = "draft"

    risks: List[Dict[str, str]] = []
    if review["present"] and not review["can_proceed_to_plan"]:
        risks.append({"risk": "技术方案门禁未通过或未人工确认", "mitigation": "先通过 solution-review 门禁并 human_approved=true，再生成正式计划/开始开发"})
    if not review["present"]:
        risks.append({"risk": "缺少技术方案审核结论", "mitigation": "先运行 tools/efe_solution_review.py；未通过门禁与人工确认前不开始实现"})
    if preflight["present"] and preflight.get("status") == "blocked":
        names = [m.get("name", m.get("id", "")) for m in (preflight.get("missing_required") or [])]
        risks.append({"risk": "关键工具缺失（%s）" % (", ".join(names) or "见 preflight.md"), "mitigation": "安装或回退；相关验证记 BLOCKED_TOOL/降级说明，不把工具缺失当业务失败，不伪造 PASS"})
    elif preflight["present"] and preflight.get("status") == "degraded":
        risks.append({"risk": "部分可选/按栈工具未检测到或平台限制", "mitigation": "按 preflight.md 安装或使用替代工具；无法补齐时记录未验证范围"})
    if not preflight["present"]:
        risks.append({"risk": "未运行工具前置检查", "mitigation": "先运行 tools/efe_preflight.py 并查看缺失工具提醒"})
    if review.get("pending_questions"):
        risks.append({"risk": "技术方案仍有 %d 项待确认问题" % len(review["pending_questions"]), "mitigation": "由人类确认后再进入实现；不得把草案/待确认项当已批准"})
    for item in pending_inputs:
        if item.get("required"):
            risks.append({"risk": "缺少必需输入：%s" % item["item"], "mitigation": item["reason"]})
    risks.append({"risk": "并行 worker 共享文件冲突", "mitigation": "共享依赖清单/锁文件/路由/公共配置由 integrator 单写端协调；一个文件一个 owner；跨 lane 改动向 integrator 提变更请求"})
    risks.append({"risk": "实现者自审导致假阳性", "mitigation": "independent-reviewer 不审核自己的实现、不修改实现文件；优先不同模型/底座；审核从零开始"})
    risks.append({"risk": "并行规模过大或跨过人工边界", "mitigation": "遵守建议并行上限与信任阶段；真实外部系统/凭据/不可逆动作/合并发布/创建 worker 线程须人工确认"})

    undetermined: List[str] = [item["item"] + "：" + item["reason"] for item in pending_inputs]
    undetermined.extend(review.get("pending_questions") or [])
    undetermined.extend(preflight.get("warnings") or [])
    # dedupe
    seen = set()
    undetermined = [u for u in undetermined if not (u in seen or seen.add(u))]

    human_approval_points = [
        {"point": "技术方案 / AI 草案确认（human_approved）", "reason": "未通过 solution-review 门禁与人类确认前，不生成正式 worker-plan、不开始开发实现"},
        {"point": "范围 / 基线 / 验收标准变更", "reason": "变更范围、基线 head、阈值或适用 profiles 须人类确认并留痕"},
        {"point": "凭据 / TLS 与真实外部系统 / 设备对接", "reason": "凭据、真实账号、真实外部系统或设备、模拟与真实切换须人类准备与确认"},
        {"point": "数据库写操作 / 迁移 / 不可逆动作", "reason": "写集、事务、迁移/回滚、删除白名单与不可逆操作须人类审批"},
        {"point": "合并 / 发布 / 生产变更", "reason": "自动完成不等于自动审批；合并、发布与生产变更须人类审批"},
        {"point": "信任阶段升级 / 超过建议并行上限 / 批量创建 worker 线程", "reason": "Stage 4/5 或扩大并行规模须人类批准；默认不自动开线程、不消耗额度"},
        {"point": "最终人类验收", "reason": "零缺陷且证据齐全后提交人类验收；机器退出码 0 不代表业务验收/生产放行"},
    ]

    convergence_owner = "integrator" if lanes else ""
    cross_regression: List[str] = []
    if effective:
        cross_regression.append("汇合后重建同一版本，跑全量适用 profiles：%s" % ", ".join(effective))
        cross_regression.append("运行 tools/fence_profiles.py --require-acceptance（显式开关）与 tools/fence_gate.py（材料门）")
        if any(p in effective for p in ("pc", "miniapp", "ui_compare")):
            cross_regression.append("同页签/同状态 UI 对比（O03）与独立视觉复审")
        if "flow_verify" in effective or "pc" in effective or "miniapp" in effective:
            cross_regression.append("关键业务流程交叉回归（O04）")
        if any(p in effective for p in ("backend", "api_latency", "performance")):
            cross_regression.append("接口/性能样本与逐接口报告复核（O02，API-3S）")
        cross_regression.append("O01–O10 交付输出与证据索引核对（delivery）")
    else:
        cross_regression.append("未探测到技术栈；补齐输入后再生成交叉回归清单")

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    outputs = {
        "worker_plan_markdown": (Path(out_rel) / "worker-plan.md").as_posix(),
        "worker_plan_json": (Path(out_rel) / "worker-plan.json").as_posix(),
    }
    plan: Dict[str, Any] = {
        "schema_version": 1,
        "tool": TOOL_NAME,
        "version": TOOL_VERSION,
        "generated_at": now,
        "root": str(root),
        "out_dir": out_rel,
        "status": plan_status,
        "solution_gate_satisfied": solution_gate_satisfied,
        "detected_profiles": detected_profiles,
        "declared_profiles": declared,
        "effective_profiles": effective,
        "signals": signals,
        "inputs": inputs,
        "pending_inputs": pending_inputs,
        "parallelism": {
            "trust_stage": policy["trust_stage"],
            "stage_source": policy["stage_source"],
            "stage_cap": policy["stage_cap"],
            "cap": policy["cap"],
            "basis": policy["basis"],
            "suggested_max_parallel": suggested_max,
        },
        "suggested_max_parallel": suggested_max,
        "auto_create_workers": False,
        "worker_creation_policy": "默认不自动创建 worker 线程、不消耗平台额度；仅当具备 Capy crew/thread 权限且用户明确确认后，才可按本方案创建 worker。",
        "lanes": lanes,
        "waves": waves,
        "ownership": ownership,
        "ownership_precedence": "most_specific_pattern_wins",
        "convergence": {
            "owner": convergence_owner,
            "cross_regression": cross_regression,
            "merge_policy": "集成由 integrator 单协调者执行；一个文件同一时刻只有一个写入者；集成期间不并行重启服务或跑写用例；合并/发布须人类审批",
        },
        "human_approval_points": human_approval_points,
        "risks": risks,
        "undetermined": undetermined,
        "outputs": outputs,
        "notes": "本计划由 $efe 自动生成，用户无需手写分工调度；默认不自动开线程/不消耗额度；不得把草案或未通过门禁的方案当作已批准。",
    }
    markdown = render_markdown(plan)
    plan["markdown"] = markdown
    return plan


def md_cell(value: Any) -> str:
    s = "" if value is None else str(value)
    s = s.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()
    return s or "-"


def render_markdown(plan: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# EFE 多 worker 分工调度方案（worker-plan）")
    lines.append("")
    lines.append("> 本方案由 `$efe` 自动生成，用户无需提前手写调度方案；默认**不自动创建线程/不消耗额度**。创建 worker 需具备 Capy crew/thread 权限且用户明确确认。")
    lines.append("")
    lines.append("- 生成时间：%s" % plan["generated_at"])
    lines.append("- 项目根：`%s`" % plan["root"])
    lines.append("- 计划状态：`%s`；技术方案门禁已满足：`%s`" % (plan["status"], str(plan["solution_gate_satisfied"]).lower()))
    lines.append("- 探测技术栈：%s" % (", ".join("`%s`" % p for p in plan["detected_profiles"]) or "（未探测到）"))
    lines.append("- 生效 profiles：%s" % (", ".join("`%s`" % p for p in plan["effective_profiles"]) or "（无）"))
    lines.append("- 建议并行上限：`%d`（%s）" % (plan["suggested_max_parallel"], plan["parallelism"]["basis"]))
    lines.append("- 自动创建 worker：`%s`（`auto_create_workers=%s`）；%s" % (
        str(plan["auto_create_workers"]).lower(), str(plan["auto_create_workers"]).lower(), plan["worker_creation_policy"]))
    lines.append("")
    lines.append("## 输入与待补项")
    lines.append("")
    lines.append("| 输入 | 路径 | 是否提供 | 说明 |")
    lines.append("| --- | --- | --- | --- |")
    inp = plan["inputs"]
    rows = [
        ("需求说明", inp["requirements"]["path"], inp["requirements"]["present"], "requirements.md / efe-input.json"),
        ("业务流程", inp["business_flows"]["path"], inp["business_flows"]["present"], "business-flows.md / efe-input.json"),
        ("环境说明", inp["environment"]["path"], inp["environment"]["present"], "environment.md / efe-input.json"),
        ("技术方案", inp["technical_solution"]["path"], inp["technical_solution"]["present"], "人类方案或 AI 草案（需人类审核确认）"),
        ("技术方案审核结论", inp["solution_review"]["path"], inp["solution_review"]["present"], "gate=%s；human_approved=%s" % (inp["solution_review"].get("gate_status") or "-", str(inp["solution_review"].get("human_approved")).lower())),
        ("工具前置检查", inp["preflight"]["path"], inp["preflight"]["present"], "status=%s" % (inp["preflight"].get("status") or "-")),
    ]
    for name, path, present, note in rows:
        lines.append("| %s | %s | %s | %s |" % (md_cell(name), md_cell(path or "-"), "是" if present else "否", md_cell(note)))
    lines.append("")
    lines.append("### 待补项（%d）" % len(plan["pending_inputs"]))
    lines.append("")
    if plan["pending_inputs"]:
        for item in plan["pending_inputs"]:
            lines.append("- **%s**：%s" % (item["item"], item["reason"]))
    else:
        lines.append("- 无")
    lines.append("")
    lines.append("## Worker 分工（lanes，%d）" % len(plan["lanes"]))
    lines.append("")
    if plan["lanes"]:
        lines.append("| lane | 角色 | 名称 | 波次 | 依赖 | 负责范围 | 必须运行的 gate/profile | 分支建议 | worktree 建议 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for l in plan["lanes"]:
            lines.append("| %s | %s | %s | %d | %s | %s | %s | `%s` | `%s` |" % (
                md_cell(l["id"]), md_cell(l["role"]), md_cell(l["name"]), l["wave"],
                md_cell(", ".join(l["depends_on"]) or "-"), md_cell(l["scope"]),
                md_cell(", ".join(l["gates"]) or "-"),
                md_cell(l.get("branch_suggestion", "feat/" + l["id"])),
                md_cell(l.get("worktree_suggestion", "../worktrees/" + l["id"])),
            ))
        lines.append("")
        lines.append("### 各 lane 文件所有权与证据")
        lines.append("")
        for l in plan["lanes"]:
            lines.append("#### `%s` — %s" % (l["id"], l["name"]))
            lines.append("")
            lines.append("- 角色/波次：`%s` / wave %d；依赖：%s" % (l["role"], l["wave"], ", ".join("`%s`" % d for d in l["depends_on"]) or "无"))
            lines.append("- 负责范围：%s" % l["scope"])
            lines.append("- 文件所有权：%s" % (", ".join("`%s`" % p for p in l["owns"]) or "（无）"))
            lines.append("- 必须运行的 gate/profile：%s" % (", ".join("`%s`" % g for g in l["gates"]) or "（无）"))
            lines.append("- 必须证据：%s" % "；".join(l["evidence"]))
            lines.append("- 审核 owner：`%s`" % l["review_owner"])
            lines.append("- 分支/worktree 建议：`%s` / `%s`（不自动创建）" % (l.get("branch_suggestion", "feat/" + l["id"]), l.get("worktree_suggestion", "../worktrees/" + l["id"])))
            lines.append("- 说明：%s" % l["notes"])
            lines.append("")
    else:
        lines.append("未探测到可用技术栈/实现 lane；先补齐需求、技术方案与项目结构，不创建 worker。")
        lines.append("")
    lines.append("## 依赖与并行波次（%d）" % len(plan["waves"]))
    lines.append("")
    if plan["waves"]:
        lines.append("| 波次 | 名称 | 可并行 | lanes | 依赖 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for w in plan["waves"]:
            lines.append("| %d | %s | %s | %s | %s |" % (
                w["wave"], md_cell(w["name"]), "是" if w["parallel"] else "否",
                md_cell(", ".join(w["lanes"])), md_cell(", ".join(w["depends_on"]) or "-")))
    else:
        lines.append("- 无（尚未生成 lane）")
    lines.append("")
    lines.append("## 文件所有权表（一个文件一个 owner；优先级：%s）" % plan["ownership_precedence"])
    lines.append("")
    if plan["ownership"]:
        lines.append("| 路径模式 | 唯一 owner | 说明 |")
        lines.append("| --- | --- | --- |")
        for o in plan["ownership"]:
            lines.append("| `%s` | `%s` | %s |" % (md_cell(o["pattern"]), md_cell(o["owner"]), md_cell(o["note"] or "-")))
    else:
        lines.append("- 无（尚未生成所有权）")
    lines.append("")
    lines.append("## 汇合与交叉回归")
    lines.append("")
    lines.append("- 汇合 owner：`%s`" % (plan["convergence"]["owner"] or "-"))
    lines.append("- 合并策略：%s" % plan["convergence"]["merge_policy"])
    for item in plan["convergence"]["cross_regression"]:
        lines.append("- 交叉回归：%s" % item)
    lines.append("")
    lines.append("## 人工审批点（%d）" % len(plan["human_approval_points"]))
    lines.append("")
    for item in plan["human_approval_points"]:
        lines.append("- **%s**：%s" % (item["point"], item["reason"]))
    lines.append("")
    lines.append("## 风险与未确定项")
    lines.append("")
    lines.append("### 风险（%d）" % len(plan["risks"]))
    lines.append("")
    for r in plan["risks"]:
        lines.append("- **%s**：%s" % (r["risk"], r["mitigation"]))
    lines.append("")
    lines.append("### 未确定项（%d）" % len(plan["undetermined"]))
    lines.append("")
    if plan["undetermined"]:
        for u in plan["undetermined"]:
            lines.append("- %s" % u)
    else:
        lines.append("- 无")
    lines.append("")
    lines.append("## 下一步")
    lines.append("")
    lines.append("1. 若计划状态为 `draft` / `needs_input`：先补齐待补项并通过 `tools/efe_solution_review.py` 门禁与 `human_approved` 确认。")
    lines.append("2. 按波次与文件所有权执行；实现与审核分离，一个文件同一时刻只有一个写入者；共享文件向 integrator 提变更请求。")
    lines.append("3. 每个 lane 运行必须的 gate/profile 并留存真实证据；失败/缺测/工具阻塞分别记录，不伪造 PASS。")
    lines.append("4. 汇合后由 integrator 做交叉回归，由 independent-reviewer 独立审核；零缺陷后提交人类验收。")
    lines.append("5. 如需创建 worker 线程：确认具备 Capy crew/thread 权限且用户明确同意后，再按本方案创建；默认不自动开线程/不消耗额度。")
    lines.append("")
    return "\n".join(lines)


def write_outputs(root: Path, out_rel: str, plan: Dict[str, Any], markdown: str) -> None:
    out_dir = root / out_rel
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = dict(plan)
    payload.pop("markdown", None)
    (out_dir / "worker-plan.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (out_dir / "worker-plan.md").write_text(markdown, encoding="utf-8", newline="\n")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="efe_plan.py",
        description="EFE automatic multi-worker scheduling plan: lanes, ownership, waves, gates/evidence, human approvals (never creates workers or executes target code).",
    )
    p.add_argument("--root", default=".", help="target project root (default: .)")
    p.add_argument("--out", default="efe-output", help="output directory relative to --root (default: efe-output)")
    p.add_argument("--stack", default=None, help="comma-separated profiles overriding auto-detection (or 'none')")
    p.add_argument("--input", default=None, help="efe-input.json path relative to --root (default: efe-input.json if present)")
    p.add_argument("--trust-stage", default=None, help="trust stage (e.g. 1/2/3/4) for parallelism cap")
    p.add_argument("--json", action="store_true", help="print plan JSON to stdout instead of Markdown")
    p.add_argument("--no-write", action="store_true", help="do not write worker-plan.md/json files")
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
        plan = build_plan(root, out_rel, args.stack, args.input, args.trust_stage)
        if not args.no_write:
            write_outputs(root, out_rel, plan, plan["markdown"])
    except PlanError as exc:
        print("[ERROR] %s: %s" % (exc.code, exc.message), file=sys.stderr)
        return 2
    except OSError as exc:
        print("[ERROR] 写入/读取失败: %s" % exc, file=sys.stderr)
        return 2

    if args.json:
        out = dict(plan)
        out.pop("markdown", None)
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(plan["markdown"])
        print("[worker-plan] status=%s；lanes=%d；建议并行上限=%d；auto_create_workers=false" % (
            plan["status"], len(plan["lanes"]), plan["suggested_max_parallel"]))
    return 0


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
