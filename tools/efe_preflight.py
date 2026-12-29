#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EFE tool preflight check (Python 3.10+ standard library only).

Offline, read-only environment probe for the ``$efe`` default pipeline:
- Checks which required / stack-needed / optional tools are available.
- Never executes target-project code, scripts, package managers or installers.
- Never uses the network and never prints credential values.
- Writes a Markdown table and JSON report to <root>/<out>/preflight.md|json
  (default efe-output/), or prints them to stdout.

Exit codes:
  0  ready / degraded: no required tool is missing for the current stack
  1  blocked: a required/core or stack-required tool is missing. This is a
     tool-capability block (BLOCKED_TOOL / degradation note), NOT a business
     failure; offline checks may still run.
  2  usage / input error
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

TOOL_NAME = "efe_preflight"
TOOL_VERSION = "1.0.0"

PROFILE_ORDER = (
    "backend", "pc", "miniapp", "performance",
    "api_latency", "delivery", "ui_compare", "flow_verify",
)
SKIP_DIRS = {".git", "node_modules", "dist", "build", "efe-output", "verification", "results", "workers", "__pycache__"}

STATUS_AVAILABLE = "可用"
STATUS_UNAVAILABLE = "不可用"
STATUS_NOT_DETECTED = "未检测到"
STATUS_PLATFORM = "可选或平台限制"
STATUS_MANUAL = "需平台/人工确认"

STATUS_CODE = {
    STATUS_AVAILABLE: "available",
    STATUS_UNAVAILABLE: "unavailable",
    STATUS_NOT_DETECTED: "not_detected",
    STATUS_PLATFORM: "platform_limited",
    STATUS_MANUAL: "manual_confirm",
}

NECESSITY_LABEL = {
    "required": "必需",
    "stack": "按栈需要",
    "optional": "可选",
    "platform": "平台/人工确认",
}

_VERSION_RE = re.compile(r"(?<![\w.])v?(\d+(?:\.\d+){1,3}(?:[_\-+][0-9A-Za-z.\-]+)?)")
_SECRET_ENV_TOKENS = ("SECRET", "TOKEN", "PASSWORD", "PASSWD", "API_KEY", "PRIVATE_KEY", "CREDENTIAL", "AUTH_KEY")


class PreflightError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def parse_version(text: str) -> str:
    """Extract the first version-like token from safe --version output."""
    if not text:
        return ""
    match = _VERSION_RE.search(text)
    return match.group(1) if match else ""


def normalize_out_arg(value: str) -> str:
    s = value.strip().replace("\\", "/")
    if not s or s.startswith("/") or re.match(r"^[A-Za-z]:", s) or s.startswith("//"):
        raise PreflightError("E_OUT", "--out 必须是 --root 内的相对目录")
    parts = [p for p in s.split("/") if p not in ("", ".")]
    if not parts or ".." in parts:
        raise PreflightError("E_OUT", "--out 必须是 --root 内的相对子目录（不允许 .. 或 .）")
    return "/".join(parts)


def parse_stack_arg(value: str) -> List[str]:
    names = [p.strip() for p in value.split(",") if p.strip()]
    if not names:
        raise PreflightError("E_STACK", "--stack 不能为空；使用逗号分隔的 profile 名")
    if names == ["none"]:
        return []
    unknown = [n for n in names if n not in PROFILE_ORDER]
    if unknown:
        raise PreflightError("E_STACK", "--stack 含未知 profile: %s；允许: %s 或 none" % (", ".join(unknown), ", ".join(PROFILE_ORDER)))
    return [n for n in PROFILE_ORDER if n in names]


def probe_env() -> Dict[str, str]:
    """Environment for external version probes: no secret-looking values, no PYTHONPATH hijack."""
    env = os.environ.copy()
    for key in list(env):
        upper = key.upper()
        if upper in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP"):
            env.pop(key, None)
        elif any(tok in upper for tok in _SECRET_ENV_TOKENS):
            env.pop(key, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["NO_COLOR"] = "1"
    return env


def which_any(names: Iterable[str]) -> Optional[str]:
    for name in names:
        try:
            found = shutil.which(name)
        except OSError:
            found = None
        if found:
            return found
    return None


def run_version_probe(path: str, args: List[str], timeout: int = 4) -> Tuple[str, str]:
    """Run a safe --version probe; returns (parsed_version, error_code)."""
    try:
        proc = subprocess.run(
            [path] + args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(1, timeout),
            env=probe_env(),
        )
    except subprocess.TimeoutExpired:
        return "", "timeout"
    except OSError:
        return "", "os_error"
    return parse_version(proc.stdout or ""), ""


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
    signals: Dict[str, Any] = {"profile_roots": {}, "build_files": [], "lockfiles": [], "has_package_json": False}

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
            signals["has_package_json"] = True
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
        if (d / "package.json").is_file():
            signals["has_package_json"] = True

    selected = [n for n in PROFILE_ORDER if roots.get(n) is not None]
    signals["profile_roots"] = {n: roots[n] for n in selected}
    return selected, signals


def standard_install_paths(tool_id: str) -> List[str]:
    system = platform.system().lower()
    env = os.environ
    if tool_id == "chrome":
        if system == "windows":
            local = env.get("LOCALAPPDATA", "")
            paths = [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            ]
            if local:
                paths.append(os.path.join(local, "Google", "Chrome", "Application", "chrome.exe"))
            return paths
        if system == "darwin":
            return ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
        return [
            "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium", "/usr/bin/chromium-browser", "/snap/bin/chromium",
        ]
    if tool_id == "edge":
        if system == "windows":
            local = env.get("LOCALAPPDATA", "")
            paths = [
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            ]
            if local:
                paths.append(os.path.join(local, "Microsoft", "Edge", "Application", "msedge.exe"))
            return paths
        if system == "darwin":
            return ["/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
        return ["/usr/bin/microsoft-edge", "/usr/bin/microsoft-edge-stable", "/usr/bin/microsoft-edge-beta"]
    if tool_id == "wechat_devtools_cli":
        if system == "windows":
            paths = [
                r"C:\Program Files (x86)\Tencent\微信web开发者工具\cli.bat",
                r"C:\Program Files\Tencent\微信web开发者工具\cli.bat",
                r"C:\Program Files (x86)\Tencent\微信开发者工具\cli.bat",
                r"C:\Program Files\Tencent\微信开发者工具\cli.bat",
            ]
            local = env.get("LOCALAPPDATA", "")
            if local:
                paths.append(os.path.join(local, "微信开发者工具", "cli.bat"))
                paths.append(os.path.join(local, "Programs", "微信开发者工具", "cli.bat"))
            return paths
        if system == "darwin":
            return [
                "/Applications/wechatwebdevtools.app/Contents/MacOS/cli",
                "/Applications/微信开发者工具.app/Contents/MacOS/cli",
            ]
        return []
    return []


def first_existing_path(paths: Iterable[str]) -> Optional[str]:
    for p in paths:
        if p and os.path.isfile(p):
            return p
    return None


def find_local_package(root: Path, package_names: Iterable[str]) -> Tuple[Optional[Path], str]:
    """Find a local node_modules package without running npm or touching the network."""
    dirs = candidate_dirs(root)
    for pkg in package_names:
        for d in dirs:
            pj = d / "node_modules" / Path(*pkg.split("/")) / "package.json"
            if pj.is_file():
                version = ""
                try:
                    data = json.loads(pj.read_text(encoding="utf-8"))
                    if isinstance(data, dict) and isinstance(data.get("version"), str):
                        version = data["version"]
                except Exception:
                    version = ""
                return pj, version
    return None, ""


def env_presence(names: Iterable[str]) -> List[str]:
    return [name for name in names if os.environ.get(name)]


def make_row(
    tool_id: str,
    name: str,
    category: str,
    necessity: str,
    needed_for: List[str],
    description: str,
    detection: str,
    status: str,
    impact_if_missing: str,
    suggestion: str,
    *,
    version: str = "",
    notes: str = "",
    required_now: bool = False,
    detected_path: str = "",
) -> Dict[str, Any]:
    return {
        "id": tool_id,
        "name": name,
        "category": category,
        "necessity": necessity,
        "necessity_label": NECESSITY_LABEL.get(necessity, necessity),
        "needed_for": needed_for,
        "required_now": bool(required_now),
        "description": description,
        "detection": detection,
        "status": status,
        "status_code": STATUS_CODE.get(status, status),
        "version": version,
        "impact_if_missing": impact_if_missing,
        "suggestion": suggestion,
        "notes": notes,
        "detected_path": detected_path,
    }


def command_row(
    tool_id: str,
    name: str,
    category: str,
    necessity: str,
    needed_for: List[str],
    commands: List[str],
    version_args: List[str],
    description: str,
    impact: str,
    suggestion: str,
    *,
    required_now: bool = False,
    timeout: int = 4,
    note: str = "",
) -> Dict[str, Any]:
    path = which_any(commands)
    detection = "PATH 查找 `%s`" % "/".join(commands)
    if path:
        version = ""
        error = ""
        if version_args:
            version, error = run_version_probe(path, version_args, timeout)
            detection += " + `%s` 版本探测" % " ".join(version_args)
        notes = note
        if version_args and error:
            notes = (notes + "；" if notes else "") + "已找到可执行文件，但版本探测失败（%s），不视为不可用" % error
        return make_row(
            tool_id, name, category, necessity, needed_for, description, detection,
            STATUS_AVAILABLE, impact, suggestion, version=version, notes=notes,
            required_now=required_now, detected_path=path,
        )
    return make_row(
        tool_id, name, category, necessity, needed_for, description, detection,
        STATUS_UNAVAILABLE if required_now else STATUS_NOT_DETECTED,
        impact, suggestion, notes=note, required_now=required_now,
    )


def build_tools(root: Path, stack: List[str], signals: Dict[str, Any], timeout: int) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    frontend = any(p in stack for p in ("pc", "miniapp"))
    lockfiles = " ".join(signals.get("lockfiles") or [])
    if frontend:
        if "pnpm-lock.yaml" in lockfiles:
            pm = "pnpm"
        elif "yarn.lock" in lockfiles:
            pm = "yarn"
        else:
            pm = "npm"
    else:
        pm = ""
    build_files = " ".join(signals.get("build_files") or [])
    maven_required = "backend" in stack and "pom.xml" in build_files
    gradle_required = "backend" in stack and ("build.gradle" in build_files)
    backend_required = "backend" in stack
    miniapp_required = "miniapp" in stack

    # Core required
    rows.append(make_row(
        "python", "Python", "核心运行时", "required", ["all"],
        "运行 EFE 工具链（Python 3.10+ 标准库）",
        "当前解释器 sys.executable + platform.python_version()",
        STATUS_AVAILABLE, "EFE 工具无法运行；无法执行离线检查与汇总",
        "安装 Python 3.10+ 并确保 python3/python 在 PATH",
        version=platform.python_version(), detected_path=sys.executable,
        required_now=True, notes="EFE 工具自身运行环境；不执行目标项目代码",
    ))
    rows.append(command_row(
        "git", "git", "核心工具", "required", ["all"],
        ["git"], ["--version"],
        "版本控制、基线/被测 head 与 diff 证据",
        "无法核对 head/diff/文件所有权证据；开发交付应记 BLOCKED_TOOL",
        "安装 Git 并配置可用凭据；无 git 时仅能对现有文件做只读静态检查",
        required_now=True, timeout=timeout,
    ))
    rows.append(command_row(
        "gh", "GitHub CLI (gh)", "协作/上游回馈", "optional", ["delivery", "o10"],
        ["gh"], ["--version"],
        "创建/查看 PR、O10 上游回馈与 CI 状态",
        "无法自动创建/查询 PR；可人工创建 PR 或本地保留 patch",
        "安装 GitHub CLI 并登录；或由人工在网页创建 PR",
        required_now=False, timeout=timeout,
        note="O10 上游回馈需要；本地检查不依赖",
    ))

    # Node / frontend
    rows.append(command_row(
        "node", "Node.js", "前端/小程序运行时", "stack", ["pc", "miniapp"],
        ["node"], ["--version"],
        "PC 前端/小程序构建、typecheck、单测与浏览器自动化运行时",
        "PC/小程序无法构建与运行；静态 profile 仍可运行但真实开发/回归 BLOCKED",
        "安装 Node.js LTS（如 20/22）并确保 node 在 PATH",
        required_now=frontend, timeout=timeout,
    ))
    rows.append(command_row(
        "npm", "npm", "前端包管理", "stack", ["pc", "miniapp"],
        ["npm"], ["--version"],
        "安装依赖、运行项目测试/构建脚本（由 Agent 在授权范围内执行）",
        "无法安装依赖或运行 npm 脚本；可改用 pnpm/yarn（若项目匹配）",
        "随 Node.js 安装 npm；或按项目锁文件改用 pnpm/yarn",
        required_now=(pm == "npm"), timeout=timeout,
        note="按锁文件选择包管理器：当前默认 %s" % (pm or "无前端栈"),
    ))
    rows.append(command_row(
        "pnpm", "pnpm", "前端包管理", "stack", ["pc", "miniapp"],
        ["pnpm"], ["--version"],
        "pnpm 锁文件项目的依赖安装与脚本执行",
        "pnpm 项目无法安装依赖/运行脚本；可改用 npm/yarn（需人工确认）",
        "安装 pnpm（如 corepack enable pnpm）；或人工确认改用其他包管理器",
        required_now=(pm == "pnpm"), timeout=timeout,
        note="按锁文件选择包管理器：当前默认 %s" % (pm or "无前端栈"),
    ))
    rows.append(command_row(
        "yarn", "yarn", "前端包管理", "stack", ["pc", "miniapp"],
        ["yarn"], ["--version"],
        "yarn 锁文件项目的依赖安装与脚本执行",
        "yarn 项目无法安装依赖/运行脚本；可改用 npm/pnpm（需人工确认）",
        "安装 yarn；或人工确认改用其他包管理器",
        required_now=(pm == "yarn"), timeout=timeout,
        note="按锁文件选择包管理器：当前默认 %s" % (pm or "无前端栈"),
    ))

    # Backend / JVM
    rows.append(command_row(
        "java", "Java (JDK)", "后端运行时", "stack", ["backend"],
        ["java"], ["-version"],
        "后端 Java 编译、单测与运行",
        "后端无法构建/运行；backend 静态检查仍可运行但真实开发/接口测试 BLOCKED",
        "安装 JDK（按项目要求版本）并确保 java 在 PATH",
        required_now=backend_required, timeout=timeout,
    ))
    rows.append(command_row(
        "mvn", "Maven (mvn)", "后端构建", "stack", ["backend"],
        ["mvn"], ["-version"],
        "Maven 后端构建、依赖解析与单测",
        "Maven 项目无法构建/单测；可人工确认改用 Gradle 或提供已有构建产物",
        "安装 Maven 并确保 mvn 在 PATH；或在无网络环境准备本地仓库/构建产物",
        required_now=maven_required, timeout=timeout,
        note="仅在探测到 pom.xml 时按栈必需",
    ))
    rows.append(command_row(
        "gradle", "Gradle", "后端构建", "stack", ["backend"],
        ["gradle"], ["--version"],
        "Gradle 后端构建、依赖解析与单测",
        "Gradle 项目无法构建/单测；可人工确认改用 Maven 或提供已有构建产物",
        "安装 Gradle 或使用项目内 gradlew（由 Agent 在授权范围内执行）",
        required_now=gradle_required, timeout=timeout,
        note="仅在探测到 build.gradle/build.gradle.kts 时按栈必需",
    ))

    # Browsers
    chrome_path = which_any(["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"]) or first_existing_path(standard_install_paths("chrome"))
    rows.append(make_row(
        "chrome", "Google Chrome / Chromium", "浏览器", "optional", ["pc", "miniapp", "ui_compare", "flow_verify"],
        "真实 UI 截图、UI 对比（O03）与流程验证（O04）浏览器执行",
        "PATH 查找 chrome/google-chrome/chromium + 标准安装路径（仅检测路径，不启动浏览器）",
        STATUS_AVAILABLE if chrome_path else STATUS_NOT_DETECTED,
        "无法用 Chrome 采集真实 UI 截图/跑浏览器回归；可用 Edge/Playwright/Ego/computer use 替代",
        "安装 Chrome/Chromium，或准备 Edge/Playwright/Ego/computer use 之一",
        detected_path=chrome_path or "",
        notes="仅检测可执行文件，不自动启动浏览器、不自动下载浏览器",
    ))
    edge_path = which_any(["msedge", "microsoft-edge", "microsoft-edge-stable"]) or first_existing_path(standard_install_paths("edge"))
    rows.append(make_row(
        "edge", "Microsoft Edge", "浏览器", "optional", ["pc", "miniapp", "ui_compare", "flow_verify"],
        "真实 UI 截图、UI 对比（O03）与流程验证（O04）浏览器执行",
        "PATH 查找 msedge/microsoft-edge + 标准安装路径（仅检测路径，不启动浏览器）",
        STATUS_AVAILABLE if edge_path else STATUS_NOT_DETECTED,
        "无法用 Edge 采集真实 UI 截图/跑浏览器回归；可用 Chrome/Playwright/Ego/computer use 替代",
        "安装 Microsoft Edge，或准备 Chrome/Playwright/Ego/computer use 之一",
        detected_path=edge_path or "",
        notes="仅检测可执行文件，不自动启动浏览器",
    ))

    # Miniapp
    wechat_env = os.environ.get("WECHAT_DEVTOOLS_CLI") or os.environ.get("WECHAT_DEVTOOLS_CLI_PATH") or ""
    wechat_path = (
        wechat_env if wechat_env and os.path.isfile(wechat_env) else None
    ) or which_any(["wechat-devtools-cli", "wechatwebdevtools-cli", "wechatwebdevtools"]) or first_existing_path(standard_install_paths("wechat_devtools_cli"))
    rows.append(make_row(
        "wechat_devtools_cli", "微信开发者工具 CLI", "小程序", "stack", ["miniapp"],
        "小程序真机/开发者工具预览、构建与验收",
        "PATH 查找 wechat-devtools-cli + 标准安装路径 + 环境变量 WECHAT_DEVTOOLS_CLI（仅检测存在性）",
        STATUS_AVAILABLE if wechat_path else (STATUS_UNAVAILABLE if miniapp_required else STATUS_NOT_DETECTED),
        "小程序无法做微信开发者工具/真机验证；miniapp 静态检查仍可运行，真实验收应记 BLOCKED_TOOL",
        "安装微信开发者工具并开启 CLI/服务端口，或设置 WECHAT_DEVTOOLS_CLI；无工具时先做静态检查并明确未验证项",
        required_now=miniapp_required, detected_path=wechat_path or "",
        notes="仅检测路径，不启动微信开发者工具；静态 profile 不依赖它",
    ))
    mp_path, mp_version = find_local_package(root, ["mp-headless-runtime"])
    rows.append(make_row(
        "mp_headless_runtime", "mp-headless-runtime", "小程序", "optional", ["miniapp"],
        "可选无头小程序运行时（非微信官方），用于并行合成验证",
        "只读检查项目 node_modules/mp-headless-runtime/package.json（不自动安装）",
        STATUS_AVAILABLE if mp_path else STATUS_NOT_DETECTED,
        "无法运行无头小程序并行 PoC/自动化；不影响静态 profile，不替代真机/开发者工具",
        "如需无头验证，由人工在授权环境安装 mp-headless-runtime（非微信官方）；默认不自动安装",
        version=mp_version, detected_path=str(mp_path) if mp_path else "",
        notes="可选工具；无头结果不等于微信真机验收",
    ))
    pw_path = which_any(["playwright"])
    pw_version = ""
    pw_detection = "PATH 查找 playwright"
    if pw_path:
        pw_version, _err = run_version_probe(pw_path, ["--version"], timeout)
        pw_detection += " + `--version`"
    if not pw_path:
        pkg_path, pkg_version = find_local_package(root, ["playwright", "@playwright/test"])
        if pkg_path:
            pw_path = str(pkg_path)
            pw_version = pkg_version
            pw_detection = "只读检查项目 node_modules/playwright 或 @playwright/test（不自动安装）"
    rows.append(make_row(
        "playwright", "Playwright", "浏览器自动化", "optional", ["pc", "miniapp", "ui_compare", "flow_verify"],
        "浏览器自动化、UI 截图/流程验证执行",
        pw_detection,
        STATUS_AVAILABLE if pw_path else STATUS_NOT_DETECTED,
        "无法用 Playwright 跑浏览器回归/截图；可用 Chrome/Edge/Ego/computer use 替代",
        "由人工在项目或授权环境安装 Playwright 及浏览器；默认不自动安装/不联网下载",
        version=pw_version, detected_path=pw_path or "",
        notes="仅检测命令或本地包存在性；不自动下载浏览器二进制",
    ))

    # Performance tools (optional)
    rows.append(command_row(
        "k6", "Grafana k6", "性能压测（可选）", "optional", ["performance", "api_latency"],
        ["k6"], ["version"],
        "性能压测与开放/闭模型场景执行（由 Agent 在授权环境运行）",
        "无法用 k6 发压测流量；可改用 JMeter 或已有原始样本/结果离线判定",
        "安装 k6；或由人工提供合规压测工具/原始样本；不自动安装",
        required_now=False, timeout=timeout,
        note="可选工具；performance profile 只做离线预算/结果判定，不发流量",
    ))
    rows.append(command_row(
        "jmeter", "Apache JMeter", "性能压测（可选）", "optional", ["performance", "api_latency"],
        ["jmeter"], ["--version"],
        "性能压测（CLI 非 GUI 模式）",
        "无法用 JMeter 发压测流量；可改用 k6 或已有原始样本/结果离线判定",
        "安装 JMeter；或由人工提供合规压测工具/原始样本；不自动安装",
        required_now=False, timeout=timeout,
        note="可选工具；不自动安装",
    ))

    # Desktop / browser evidence tools
    rows.append(command_row(
        "ego_lite", "Ego Lite", "桌面/浏览器取证（可选）", "optional", ["pc", "miniapp", "ui_compare", "flow_verify"],
        ["ego", "ego-lite"], ["--version"],
        "浏览器自动化、截图、断言与视口/resize 实测",
        "无法使用 Ego Lite 取证；可用 Playwright/Chrome/Edge/computer use 替代，相关步骤记 BLOCKED_TOOL",
        "安装/启用 Ego Lite；或改用其他浏览器取证工具并保留证据",
        required_now=False, timeout=timeout,
        note="若为平台内置能力而非命令行工具，请以平台/人工确认为准；Ego 仅作浏览器工具",
    ))
    rows.append(command_row(
        "orca_cli", "Orca CLI", "桌面/浏览器取证（可选）", "optional", ["pc", "miniapp", "ui_compare", "flow_verify"],
        ["orca", "orca-cli"], ["--version"],
        "浏览器/桌面操作与取证",
        "无法使用 Orca CLI 取证；可用其他浏览器/桌面工具替代，相关步骤记 BLOCKED_TOOL",
        "安装/启用 Orca CLI；或改用其他取证工具并保留证据",
        required_now=False, timeout=timeout,
    ))
    if platform.system().lower() == "darwin":
        opensky_path = which_any(["opensky", "opensky-drive", "opensky_drive"])
        opensky_status = STATUS_AVAILABLE if opensky_path else STATUS_NOT_DETECTED
        opensky_detection = "PATH 查找 opensky/opensky-drive/opensky_drive"
        opensky_note = "macOS 实验性工具；不作为唯一取证路径；未验证能力如实标注"
    else:
        opensky_path = None
        opensky_status = STATUS_PLATFORM
        opensky_detection = "平台检查（OpenSkyDrive 为 macOS 实验性工具；当前平台 %s）" % platform.system()
        opensky_note = "OpenSkyDrive 标注为 macOS 实验性工具；当前平台不适用/未检测，不编造可用，也不作为唯一取证路径"
    rows.append(make_row(
        "opensky_drive", "OpenSkyDrive", "桌面/语音控制（实验性）", "platform", ["ui_compare", "flow_verify"],
        "开源语音 + 屏幕控制（macOS 实验性）",
        opensky_detection,
        opensky_status,
        "无法使用 OpenSkyDrive；属实验性可选工具，不影响主流程，可回退其他取证工具",
        "仅在 macOS 且需要时由人工安装/验证；默认不安装、不作为唯一取证路径",
        detected_path=opensky_path or "", notes=opensky_note,
    ))

    # Platform capabilities / channels
    rows.append(make_row(
        "computer_use", "computer use", "平台能力", "platform", ["pc", "miniapp", "ui_compare", "flow_verify"],
        "桌面截图/点击/键盘等真实界面取证",
        "Capy 平台能力，不通过命令行探测",
        STATUS_MANUAL,
        "无法用 computer use 做桌面取证；可回退 Ego/Playwright/Chrome/Edge 或人工截图，相关步骤记 BLOCKED_TOOL",
        "在具备桌面能力的平台/线程中由人工确认权限与窗口状态；无桌面会话时使用替代工具",
        notes="需平台/人工确认；本工具不探测、不假设可用",
    ))
    lark_cmds = which_any(["lark-cli", "lark", "feishu"])
    lark_env = env_presence(["LARK_APP_ID", "LARK_APP_SECRET", "FEISHU_APP_ID", "FEISHU_APP_SECRET"])
    lark_version = ""
    lark_detection = "PATH 查找 lark-cli/lark/feishu + 环境变量存在性（只判断是否设置，不输出值）"
    if lark_cmds:
        lark_version, _err = run_version_probe(lark_cmds, ["--version"], timeout)
    if lark_cmds or lark_env:
        feishu_status = STATUS_AVAILABLE
        feishu_path = lark_cmds or ""
        feishu_note = "只检测命令/环境变量存在性，不验证连通性；不输出凭据、敏感数据或私有网络地址"
        if lark_env and not lark_cmds:
            feishu_note += "；检测到环境变量：%s（值不输出）" % ", ".join(lark_env)
    else:
        feishu_status = STATUS_NOT_DETECTED
        feishu_path = ""
        feishu_note = "未检测到飞书 CLI/环境变量；属可选人机通道，可改用应用内消息或人工留痕"
    rows.append(make_row(
        "feishu_channel", "飞书 / Lark 人机通道", "可选通道", "optional", ["human_channel"],
        "决策、进度、验收清单与异常上报的人机通道",
        lark_detection, feishu_status,
        "无法通过飞书自动通知；可用应用内消息/人工通道，报告与 decision-log 留痕不变",
        "按团队通道配置 lark-cli/环境变量；只传脱敏摘要，不传凭据/敏感数据/私有网络地址",
        version=lark_version, detected_path=feishu_path, notes=feishu_note,
    ))
    rows.append(make_row(
        "automation_channel", "automation / incoming webhook", "可选通道/平台能力", "platform", ["automation", "human_channel"],
        "定时巡检、外部事件唤醒与机制评审提醒",
        "Capy 平台自动化/订阅能力，不通过命令行探测",
        STATUS_MANUAL,
        "无法自动定时巡检/外部唤醒；可人工触发或使用平台已确认能力；不得绕过门闸自动合并",
        "在 Capy 平台确认 automation/webhook 权限与边界；外部唤醒内容先核实再执行",
        notes="需平台/人工确认；不得绕过门闸自动合并、发布或放权",
    ))
    return rows


def summarize(root: Path, stack: List[str], stack_source: str, signals: Dict[str, Any], rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    missing_required = [r for r in rows if r["required_now"] and r["status"] == STATUS_UNAVAILABLE]
    missing_optional = [r for r in rows if not r["required_now"] and r["status"] in (STATUS_NOT_DETECTED, STATUS_PLATFORM)]
    platform_manual = [r for r in rows if r["status"] == STATUS_MANUAL]
    warnings: List[str] = []

    if not stack:
        warnings.append("未探测到技术栈；可使用 --root 指向项目或 --stack 指定 profiles，按栈需要的工具暂不判定为必需")
    if "backend" in stack:
        build_files = " ".join(signals.get("build_files") or [])
        if "pom.xml" not in build_files and "build.gradle" not in build_files:
            warnings.append("探测到 backend 但未发现 pom.xml/build.gradle，构建工具待人工确认")
    ui_stack = [p for p in stack if p in ("pc", "miniapp", "ui_compare", "flow_verify")]
    if ui_stack:
        ui_tools = {"chrome", "edge", "playwright", "ego_lite", "orca_cli"}
        available_ui = [r for r in rows if r["id"] in ui_tools and r["status"] == STATUS_AVAILABLE]
        if not available_ui:
            warnings.append("当前栈需要 UI/流程取证，但未检测到 Chrome/Edge/Playwright/Ego/Orca；可用 computer use（需人工确认）或安装其中一种，相关验证记 BLOCKED_TOOL")

    if missing_required:
        status = "blocked"
    elif warnings:
        status = "degraded"
    else:
        status = "ready"

    counts: Dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    next_actions: List[str] = []
    if missing_required:
        next_actions.append("先安装或回退缺失的必需/按栈需要工具；相关验证步骤明确标 BLOCKED_TOOL/降级说明，不把工具缺失当业务失败，不伪造 PASS")
        for r in missing_required:
            next_actions.append("缺失 %s：%s（建议：%s）" % (r["name"], r["impact_if_missing"], r["suggestion"]))
    if missing_optional:
        next_actions.append("可选/平台工具未检测到属正常情况：按需安装或使用替代工具；不阻塞离线静态检查")
    if not next_actions:
        next_actions.append("当前环境未发现必需工具缺失；继续 $efe 后续步骤（仍须人工审核与审批）")

    return {
        "status": status,
        "exit_code": 1 if status == "blocked" else 0,
        "business_failure": False,
        "stack": stack,
        "stack_source": stack_source,
        "stack_detected": bool(stack),
        "profile_roots": signals.get("profile_roots") or {},
        "counts": counts,
        "total": len(rows),
        "missing_required": [
            {"id": r["id"], "name": r["name"], "suggestion": r["suggestion"], "impact": r["impact_if_missing"]}
            for r in missing_required
        ],
        "missing_optional": [{"id": r["id"], "name": r["name"]} for r in missing_optional],
        "platform_manual": [{"id": r["id"], "name": r["name"]} for r in platform_manual],
        "warnings": warnings,
        "next_actions": next_actions,
    }


def md_cell(value: Any) -> str:
    s = "" if value is None else str(value)
    s = s.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()
    return s or "-"


def render_markdown(report: Dict[str, Any]) -> str:
    s = report["summary"]
    lines: List[str] = []
    lines.append("# EFE 工具前置检查（preflight）")
    lines.append("")
    lines.append("> 离线只读检查：不执行目标项目代码、不联网、不自动安装、不打印凭据。工具缺失不是业务失败；相关验证记 `BLOCKED_TOOL` / 降级说明，不伪造 PASS。")
    lines.append("")
    lines.append("- 生成时间：%s" % report["generated_at"])
    lines.append("- 项目根：`%s`" % report["root"])
    lines.append("- 识别技术栈：%s（来源：%s）" % (", ".join("`%s`" % p for p in s["stack"]) or "（未探测到）", s["stack_source"]))
    lines.append("- 结论：`%s`（退出码 `%s`）；业务失败：`%s`" % (s["status"], s["exit_code"], str(s["business_failure"]).lower()))
    lines.append("- 汇总：共 %d 项；%s" % (s["total"], "；".join("%s %d" % (k, v) for k, v in sorted(s["counts"].items()))))
    lines.append("")
    lines.append("## 缺失必需/按栈需要工具（%d）" % len(s["missing_required"]))
    lines.append("")
    if s["missing_required"]:
        for item in s["missing_required"]:
            lines.append("- **%s**：%s；建议：%s" % (item["name"], item["impact"], item["suggestion"]))
    else:
        lines.append("- 无")
    lines.append("")
    lines.append("## 提醒与下一步")
    lines.append("")
    for action in s["next_actions"]:
        lines.append("- %s" % action)
    for warning in s["warnings"]:
        lines.append("- 警告：%s" % warning)
    lines.append("")
    lines.append("## 工具检查表")
    lines.append("")
    lines.append("| 工具 | 类别 | 必要性 | 检测方式 | 状态 | 版本 | 说明 | 缺失时影响 | 安装/替代建议 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in report["tools"]:
        necessity = r["necessity_label"] + ("（当前需要）" if r["required_now"] else ("（当前不需要）" if r["necessity"] == "stack" else ""))
        notes = r["notes"]
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            md_cell(r["name"]), md_cell(r["category"]), md_cell(necessity), md_cell(r["detection"]),
            md_cell(r["status"]), md_cell(r["version"] or "-"), md_cell((r["description"] + ("；" + notes if notes else ""))),
            md_cell(r["impact_if_missing"]), md_cell(r["suggestion"]),
        ))
    lines.append("")
    lines.append("## 边界")
    lines.append("")
    lines.append("- 仅检测当前机器/当前会话可见的命令、标准安装路径与项目本地 node_modules；不验证账号登录、网络连通性或真实业务系统。")
    lines.append("- `computer use`、`automation` 等平台能力无法通过命令行确认，标为需平台/人工确认，不假设可用。")
    lines.append("- OpenSkyDrive 为 macOS 实验性工具；非 macOS 平台标为可选或平台限制，不编造可用。")
    lines.append("- 缺失工具时优先安装或使用替代工具；无法补齐时在交付/验收材料中明确 `BLOCKED_TOOL` 与未验证范围。")
    lines.append("")
    return "\n".join(lines)


def build_report(root: Path, stack: List[str], stack_source: str, signals: Dict[str, Any], rows: List[Dict[str, Any]], out_rel: str) -> Dict[str, Any]:
    summary = summarize(root, stack, stack_source, signals, rows)
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return {
        "schema_version": 1,
        "tool": TOOL_NAME,
        "version": TOOL_VERSION,
        "generated_at": now,
        "root": str(root),
        "out_dir": out_rel,
        "outputs": {
            "markdown": (Path(out_rel) / "preflight.md").as_posix(),
            "json": (Path(out_rel) / "preflight.json").as_posix(),
        },
        "summary": summary,
        "status": summary["status"],
        "exit_code": summary["exit_code"],
        "business_failure": False,
        "stack": stack,
        "stack_source": stack_source,
        "stack_detected": summary["stack_detected"],
        "signals": signals,
        "tools": rows,
    }


def write_outputs(root: Path, out_rel: str, report: Dict[str, Any], markdown: str) -> None:
    out_dir = root / out_rel
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "preflight.md").write_text(markdown, encoding="utf-8", newline="\n")
    (out_dir / "preflight.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="efe_preflight.py",
        description="EFE tool preflight check: offline/read-only tool availability table (Markdown + JSON); never installs or runs target-project code.",
    )
    p.add_argument("--root", default=".", help="target project root (default: .)")
    p.add_argument("--out", default="efe-output", help="output directory relative to --root (default: efe-output)")
    p.add_argument("--stack", default=None, help="comma-separated profiles overriding auto-detection (or 'none')")
    p.add_argument("--timeout", type=int, default=4, help="per-command version probe timeout seconds (default: 4)")
    p.add_argument("--json", action="store_true", help="print JSON report to stdout instead of Markdown")
    p.add_argument("--no-write", action="store_true", help="do not write preflight.md/json files")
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
        if args.stack is not None:
            stack = parse_stack_arg(args.stack)
            stack_source = "cli"
            _detected, signals = detect_stack(root)
        else:
            stack, signals = detect_stack(root)
            stack_source = "auto"
    except PreflightError as exc:
        print("[ERROR] %s: %s" % (exc.code, exc.message), file=sys.stderr)
        return 2

    rows = build_tools(root, stack, signals, max(1, args.timeout))
    report = build_report(root, stack, stack_source, signals, rows, out_rel)
    markdown = render_markdown(report)
    try:
        if not args.no_write:
            write_outputs(root, out_rel, report, markdown)
    except OSError as exc:
        print("[ERROR] 写入 preflight 输出失败: %s" % exc, file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(markdown)
        if report["summary"]["status"] == "blocked":
            print("[提醒] 缺失必需/按栈需要工具：%s" % ", ".join(i["name"] for i in report["summary"]["missing_required"]))
    return int(report["exit_code"])


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
