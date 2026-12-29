#!/usr/bin/env python3
"""PC Web frontend convention gate (profile: pc).

Self-contained, offline, Python 3.10+ standard library only.
Scans a Vue 3 + TypeScript PC Web project (or a parent directory containing
such projects) and reports objective convention violations.

Exit codes:
  0  pass (files were checked and no findings)
  1  fail (one or more findings)
  2  error (bad arguments, unreadable/malformed configuration, parse failure)
  3  not_applicable (no PC Web project / unsupported stack / nothing to check)
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

PROFILE = "pc"
VERSION = "1.0.0"

RULES: dict[str, dict[str, str]] = {
    "PC-API-001": {
        "title": "页面/组件禁止直接发起 HTTP 请求",
        "message": "页面/组件/布局/组合式函数应通过 src/api 接口模块调用后端，不要直接使用 axios、fetch 或 XMLHttpRequest",
    },
    "PC-API-002": {
        "title": "API 模块必须使用统一请求封装",
        "message": "src/api 下的接口模块应统一从 @/utils/request 引入 request 封装，不要直接使用 axios/fetch/XMLHttpRequest，也不要未导入就调用 request",
    },
    "PC-API-003": {
        "title": "页面/组件禁止直接引入 request 封装",
        "message": "页面/组件/布局/组合式函数应调用 src/api 下导出的接口函数，不要直接 import request from '@/utils/request'",
    },
    "PC-VUE-001": {
        "title": "SFC 脚本块必须使用 TypeScript",
        "message": 'SFC 的 <script> 块应声明 lang="ts" 或 lang="tsx"，与项目 TypeScript 技术栈一致',
    },
    "PC-VUE-002": {
        "title": "SFC 样式块必须 scoped",
        "message": "页面/组件样式块应使用 <style scoped>（或 module），避免全局样式污染；全局样式仅放在 App.vue/layouts/style 入口",
    },
    "PC-VUE-003": {
        "title": "v-for 必须提供 key",
        "message": "v-for 元素必须提供 :key（稳定唯一值），避免复用错误和渲染性能问题",
    },
    "PC-VUE-004": {
        "title": "禁止 v-if 与 v-for 同元素",
        "message": "不要在同一元素上同时使用 v-if 与 v-for；请改用 computed 过滤或外层容器控制显示",
    },
    "PC-PERF-001": {
        "title": "路由页面必须懒加载",
        "message": "路由/权限模块应使用 () => import(...) 或非 eager 的 import.meta.glob 懒加载页面组件，避免首屏打包全部页面",
    },
    "PC-PERF-002": {
        "title": "定时器与全局事件监听必须清理",
        "message": "使用 setInterval 时需在同一文件调用 clearInterval；window/document 事件监听需调用 removeEventListener",
    },
    "PC-PERF-003": {
        "title": "ECharts 禁止整包引入",
        "message": "ECharts 应从 echarts/core 按需引入并注册所需图表/组件，不要 import * as echarts from 'echarts' 或默认导入整包",
    },
    "PC-PERF-004": {
        "title": "Lodash 禁止整包引入",
        "message": "Lodash 应按方法路径引入（如 lodash/merge）或使用 lodash-es 按需导入，避免整包进入产物",
    },
    "PC-SEC-001": {
        "title": "禁止动态执行与直接 HTML 注入",
        "message": "禁止使用 eval、new Function、document.write、直接赋值 innerHTML/outerHTML 或 insertAdjacentHTML 等动态执行/HTML 注入写法",
    },
    "PC-TS-001": {
        "title": "禁止 @ts-nocheck",
        "message": "禁止使用 @ts-nocheck 整文件跳过类型检查；请修复类型或使用局部 @ts-expect-error 并说明原因",
    },
    "PC-PERM-001": {
        "title": "权限指令必须传入非空权限数组",
        "message": "v-hasPermi/v-hasRole 必须传入非空权限标识数组，例如 v-hasPermi=\"['system:user:add']\"",
    },
}

IGNORED_DIRS = {
    "node_modules",
    "dist",
    "build",
    "coverage",
    ".nyc_output",
    ".git",
    ".svn",
    ".hg",
    ".idea",
    ".vscode",
    ".cache",
    ".vite",
    ".turbo",
    ".nuxt",
    ".output",
    "public",
    "static",
    "mock",
    "docs",
    "__tests__",
    "tests",
    "test",
    "e2e",
    "cypress",
    "playwright",
}

CODE_EXTS = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
MAX_FILE_BYTES = 2 * 1024 * 1024

SCRIPT_TAG_RE = re.compile(r"<script\b([^>]*)>", re.I)
SCRIPT_BLOCK_RE = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.I | re.S)
STYLE_TAG_RE = re.compile(r"<style\b([^>]*)>", re.I)
TEMPLATE_OPEN_RE = re.compile(r"<template\b[^>]*>", re.I)
TAG_RE = re.compile(
    r"<([A-Za-z][\w\-.:]*)\b((?:[^<>\"']|\"[^\"]*\"|'[^']*')*?)(/?)>",
    re.S,
)
V_FOR_RE = re.compile(r"(?:^|\s)v-for\s*=")
V_IF_RE = re.compile(r"(?:^|\s)v-if\s*=")
KEY_RE = re.compile(r"(?:^|\s)(?::key|v-bind:key|key)\s*=")
LANG_TS_RE = re.compile(r"(?:^|\s)lang\s*=\s*[\"'](ts|tsx)[\"']", re.I)
SCOPED_RE = re.compile(r"(?:^|\s)(?:scoped|module)(?=\s|=|$)", re.I)
PERM_ATTR_RE = re.compile(r"(?:^|\s)(v-has(?:Permi|Role))(?=\s|=|$)")

IMPORT_AXIOS_RE = re.compile(
    r"(?m)^[ \t]*import\s+(?!type\b)(?:[^;]*?)\bfrom\s+['\"]axios['\"]"
)
IMPORT_AXIOS_SIDE_EFFECT_RE = re.compile(r"(?m)^[ \t]*import\s+['\"]axios['\"]")
REQUIRE_AXIOS_RE = re.compile(r"\brequire\s*\(\s*['\"]axios['\"]\s*\)")
AXIOS_CALL_RE = re.compile(r"(?<![\w.$])axios\s*\.")
FETCH_CALL_RE = re.compile(r"(?<![\w.$])fetch\s*\(")
WINDOW_FETCH_RE = re.compile(r"(?:window|globalThis|self)\.fetch\s*\(")
XHR_RE = re.compile(r"\bnew\s+XMLHttpRequest\s*\(")

IMPORT_REQUEST_RE = re.compile(
    r"(?m)^[ \t]*import\s+(?!type\b)(?:[^;]*?)\brequest\b[^;]*?\bfrom\s+['\"](?:@/utils/request(?:/index)?|(?:\.\.?/)+[^'\"]*request(?:/index)?)['\"]"
)
IMPORT_REQUEST_DEFAULT_RE = re.compile(
    r"(?m)^[ \t]*import\s+request\s+from\s+['\"](?:@/utils/request(?:/index)?|(?:\.\.?/)+[^'\"]*request(?:/index)?)['\"]"
)
IMPORT_REQUEST_NS_RE = re.compile(
    r"(?m)^[ \t]*import\s+\*\s+as\s+request\s+from\s+['\"](?:@/utils/request(?:/index)?|(?:\.\.?/)+[^'\"]*request(?:/index)?)['\"]"
)
REQUEST_USE_RE = re.compile(
    r"(?<![\w.$])request\s*(?:\.\s*(?:get|post|put|delete|patch|request|upload)\b|\()"
)

IMPORT_ECHARTS_FULL_RE = re.compile(
    r"(?m)^[ \t]*import\s+(?!type\b)(?:\*\s+as\s+\w+|\w+(?:\s*,\s*\{[^}]*\})?)\s+from\s+['\"]echarts['\"]"
)
IMPORT_ECHARTS_SIDE_EFFECT_RE = re.compile(r"(?m)^[ \t]*import\s+['\"]echarts['\"]")
IMPORT_LODASH_FULL_RE = re.compile(
    r"(?m)^[ \t]*import\s+(?!type\b)(?:[^;]*?)\bfrom\s+['\"]lodash['\"]"
)
IMPORT_LODASH_SIDE_EFFECT_RE = re.compile(r"(?m)^[ \t]*import\s+['\"]lodash['\"]")
REQUIRE_LODASH_RE = re.compile(r"\brequire\s*\(\s*['\"]lodash['\"]\s*\)")

EVAL_RE = re.compile(r"(?<![\w.$])eval\s*\(")
NEW_FUNCTION_RE = re.compile(r"\bnew\s+Function\s*\(")
DOC_WRITE_RE = re.compile(r"\bdocument\.write\s*\(")
HTML_ASSIGN_RE = re.compile(r"\.(?:inner|outer)HTML\s*=(?!=)")
INSERT_HTML_RE = re.compile(r"\.insertAdjacentHTML\s*\(")

SET_INTERVAL_RE = re.compile(r"(?:(?<![\w.$])setInterval|(?:window|globalThis)\.setInterval)\s*\(")
CLEAR_INTERVAL_RE = re.compile(r"(?:(?<![\w.$])clearInterval|(?:window|globalThis)\.clearInterval)\s*\(")
ADD_LISTENER_RE = re.compile(r"(?:window|document|globalThis|self)\.addEventListener\s*\(")
REMOVE_LISTENER_RE = re.compile(
    r"(?:window|document|globalThis|self)\.removeEventListener\s*\("
)

STATIC_IMPORT_RE = re.compile(
    r"(?m)^[ \t]*import\s+(?!type\b)(?:[^;]*?)\bfrom\s+['\"]([^'\"]+)['\"]", re.S
)
STATIC_IMPORT_SIDE_EFFECT_RE = re.compile(
    r"(?m)^[ \t]*import\s+['\"]([^'\"]+)['\"]"
)
GLOB_RE = re.compile(
    r"import\.meta\.glob\s*\(\s*(\[[^\]]*\]|['\"][^'\"]+['\"])\s*,\s*\{([^}]*)\}", re.S
)
GLOB_EAGER_RE = re.compile(
    r"import\.meta\.globEager\s*\(\s*(\[[^\]]*\]|['\"][^'\"]+['\"])"
)
TS_NOCHECK_RE = re.compile(r"(?m)^[ \t]*//[ \t]*@ts-nocheck\b")
TS_NOCHECK_BLOCK_RE = re.compile(r"(?m)^[ \t]*/\*[ \t]*@ts-nocheck\b")


class CheckError(Exception):
    """Configuration or parse error (exit code 2)."""


class NotApplicable(Exception):
    """No applicable PC Web target (exit code 3)."""


@dataclass
class Stack:
    framework: str = "vue3"
    bundler: str = "unknown"
    typescript: bool = False
    ui: str = "unknown"
    router: bool = False
    state: str = "unknown"

    def as_dict(self) -> dict[str, object]:
        return {
            "framework": self.framework,
            "bundler": self.bundler,
            "typescript": self.typescript,
            "ui": self.ui,
            "router": self.router,
            "state": self.state,
        }


@dataclass
class Project:
    abs_path: Path
    rel_path: str
    stack: Stack


@dataclass
class ScriptUnit:
    content: str
    line_offset: int  # add to 1-based line inside content to get file line


@dataclass
class SourceFile:
    abs_path: Path
    rel_path: str  # relative to --root, POSIX
    project_rel: str  # relative to project root, POSIX
    kind: str  # "vue" or "code"
    text: str
    script_units: list[ScriptUnit] = field(default_factory=list)
    template: Optional[str] = None
    template_line_offset: int = 0
    style_tags: list[tuple[str, int]] = field(default_factory=list)
    script_tags: list[tuple[str, int]] = field(default_factory=list)


def line_at(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _regex_can_start(prev_sig: str) -> bool:
    if not prev_sig:
        return True
    return prev_sig in "=(:,[!&|?{};+-*%^~<>"


def mask_code(text: str, mask_strings: bool = True) -> str:
    """Mask comments (and optionally strings/regex literals) with spaces.

    Newlines are preserved so line numbers stay valid. This is a lightweight
    lexer, not a full JavaScript parser; it is intentionally conservative for
    the patterns used by this gate.
    """
    out: list[str] = []
    i = 0
    n = len(text)
    state = "normal"
    prev_sig = ""
    while i < n:
        c = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if state == "normal":
            if c == "/" and nxt == "/":
                state = "line_comment"
                out.append("  ")
                i += 2
                continue
            if c == "/" and nxt == "*":
                state = "block_comment"
                out.append("  ")
                i += 2
                continue
            if c in ("'", '"'):
                state = c
                out.append(" " if mask_strings else c)
                i += 1
                continue
            if c == "`":
                state = "`"
                out.append(" " if mask_strings else c)
                i += 1
                continue
            if c == "/" and _regex_can_start(prev_sig):
                state = "regex"
                out.append(" ")
                i += 1
                continue
            out.append(c)
            if not c.isspace():
                prev_sig = c
            i += 1
            continue
        if state == "line_comment":
            if c == "\n":
                state = "normal"
                out.append("\n")
            elif c == "\r":
                out.append("\r")
            else:
                out.append(" ")
            i += 1
            continue
        if state == "block_comment":
            if c == "*" and nxt == "/":
                state = "normal"
                out.append("  ")
                i += 2
            else:
                out.append(c if c in "\r\n" else " ")
                i += 1
            continue
        if state in ("'", '"', "`"):
            if c == "\\":
                if mask_strings:
                    out.append(" ")
                    i += 1
                    if i < n:
                        out.append(text[i] if text[i] in "\r\n" else " ")
                        i += 1
                else:
                    out.append(c)
                    i += 1
                    if i < n:
                        out.append(text[i])
                        i += 1
                continue
            if c == state:
                state = "normal"
                out.append(" " if mask_strings else c)
                prev_sig = ")"
                i += 1
                continue
            if c == "\n" and state != "`":
                state = "normal"
                out.append("\n")
                prev_sig = ")"
                i += 1
                continue
            out.append(c if (not mask_strings or c in "\r\n") else " ")
            i += 1
            continue
        if state == "regex":
            if c == "\\":
                out.append(" ")
                i += 1
                if i < n:
                    out.append(text[i] if text[i] in "\r\n" else " ")
                    i += 1
                continue
            if c == "[":
                out.append(" ")
                i += 1
                while i < n and text[i] != "]":
                    if text[i] == "\\" and i + 1 < n:
                        out.append(" ")
                        i += 1
                    out.append(text[i] if text[i] in "\r\n" else " ")
                    i += 1
                if i < n:
                    out.append(" ")
                    i += 1
                continue
            if c == "/":
                state = "normal"
                out.append(" ")
                i += 1
                while i < n and text[i].isalpha():
                    out.append(" ")
                    i += 1
                prev_sig = ")"
                continue
            if c == "\n":
                state = "normal"
                out.append("\n")
                prev_sig = ")"
                i += 1
                continue
            out.append(" ")
            i += 1
            continue
    return "".join(out)


def mask_html_comments(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        return re.sub(r"[^\r\n]", " ", m.group(0))

    return re.sub(r"<!--.*?-->", repl, text, flags=re.S)


def parse_vue_file(path: Path, rel_path: str, project_rel: str, text: str) -> SourceFile:
    sf = SourceFile(
        abs_path=path,
        rel_path=rel_path,
        project_rel=project_rel,
        kind="vue",
        text=text,
    )
    masked = mask_html_comments(text)
    for m in SCRIPT_TAG_RE.finditer(masked):
        sf.script_tags.append((m.group(1), line_at(text, m.start())))
    for m in SCRIPT_BLOCK_RE.finditer(masked):
        content = text[m.start(2) : m.end(2)]
        start_line = line_at(text, m.start(2))
        sf.script_units.append(ScriptUnit(content=content, line_offset=start_line - 1))
    for m in STYLE_TAG_RE.finditer(masked):
        sf.style_tags.append((m.group(1), line_at(text, m.start())))
    tm = TEMPLATE_OPEN_RE.search(masked)
    if tm:
        end = masked.rfind("</template>")
        if end > tm.end():
            sf.template = text[tm.end() : end]
            sf.template_line_offset = line_at(text, tm.end()) - 1
    return sf


def parse_code_file(path: Path, rel_path: str, project_rel: str, text: str) -> SourceFile:
    return SourceFile(
        abs_path=path,
        rel_path=rel_path,
        project_rel=project_rel,
        kind="code",
        text=text,
        script_units=[ScriptUnit(content=text, line_offset=0)],
    )


def iter_script_units(sf: SourceFile) -> Iterable[ScriptUnit]:
    return sf.script_units


def _has_vue_files(src_dir: Path) -> bool:
    if not src_dir.is_dir():
        return False
    for dp, dns, fns in os.walk(src_dir, followlinks=False):
        dns[:] = [
            d
            for d in dns
            if d not in IGNORED_DIRS and not os.path.islink(os.path.join(dp, d))
        ]
        for fn in fns:
            if fn.endswith(".vue"):
                return True
    return False


def _parse_major(version: object) -> Optional[int]:
    m = re.search(r"(\d+)", str(version))
    return int(m.group(1)) if m else None


def _read_package_json(d: Path) -> dict:
    pkg_path = d / "package.json"
    if not pkg_path.is_file():
        raise FileNotFoundError("package.json")
    try:
        raw = pkg_path.read_text(encoding="utf-8-sig")
        data = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CheckError(f"无法解析 package.json: {exc}") from exc
    if not isinstance(data, dict):
        raise CheckError("package.json 顶层必须是 JSON 对象")
    return data


def inspect_dir(d: Path) -> tuple[str, Optional[Stack], str]:
    """Return (status, stack, detail).

    status: "pc" | "miniapp" | "vue2" | "no_package" | "no_src" | "no_vue" |
            "no_vue_dep" | "bad_package"
    """
    try:
        pkg = _read_package_json(d)
    except FileNotFoundError:
        return ("no_package", None, "缺少 package.json")
    except CheckError as exc:
        return ("bad_package", None, str(exc))

    deps: dict[str, object] = {}
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        val = pkg.get(key)
        if isinstance(val, dict):
            deps.update(val)
    scripts = pkg.get("scripts") if isinstance(pkg.get("scripts"), dict) else {}
    script_text = " ".join(str(v) for v in scripts.values())

    is_miniapp = any(
        str(k).startswith("@dcloudio/uni-") or str(k) == "uni-app" for k in deps
    ) or any(
        token in script_text
        for token in ("uni-build", "uniapp-cli", "mp-weixin", "mp-alipay")
    )
    if not is_miniapp:
        for candidate in (d, d / "src"):
            if (candidate / "manifest.json").is_file() and (
                candidate / "pages.json"
            ).is_file():
                is_miniapp = True
                break
    if is_miniapp:
        return ("miniapp", None, "检测到 uni-app/小程序工程")

    src_dir = d / "src"
    if not src_dir.is_dir():
        return ("no_src", None, "缺少 src/ 目录")
    if not _has_vue_files(src_dir):
        return ("no_vue", None, "src/ 下没有 .vue 文件")

    if "vue" not in deps:
        return ("no_vue_dep", None, "package.json 未声明 vue 依赖")
    major = _parse_major(deps.get("vue"))
    if major == 2:
        return ("vue2", None, "检测到 Vue 2 工程")
    if major != 3:
        return ("no_vue_dep", None, "无法识别 Vue 主版本")

    bundler = "unknown"
    if "vite" in deps:
        bundler = "vite"
    elif "webpack" in deps or "vue-cli-service" in script_text:
        bundler = "webpack"
    ui = "unknown"
    for name in (
        "tdesign-vue-next",
        "element-plus",
        "ant-design-vue",
        "naive-ui",
        "arco-design-vue",
    ):
        if name in deps:
            ui = name
            break
    state = "unknown"
    if "pinia" in deps:
        state = "pinia"
    elif "vuex" in deps:
        state = "vuex"
    stack = Stack(
        framework="vue3",
        bundler=bundler,
        typescript="typescript" in deps,
        ui=ui,
        router="vue-router" in deps,
        state=state,
    )
    return ("pc", stack, "")


def discover_projects(root: Path) -> list[Project]:
    status, stack, detail = inspect_dir(root)
    if status == "pc":
        return [Project(abs_path=root, rel_path=".", stack=stack or Stack())]
    if status == "bad_package":
        raise CheckError(f"根目录 package.json 解析失败: {detail}")
    if status in ("miniapp", "vue2"):
        raise NotApplicable(detail)
    if status in ("no_package", "no_src", "no_vue", "no_vue_dep"):
        # If the root itself looks like a frontend project but is unsupported,
        # report why instead of silently scanning children. A monorepo root
        # package.json without src/ is allowed to fall through to child discovery.
        if (root / "src").is_dir() and _has_vue_files(root / "src"):
            raise NotApplicable(f"根目录不是可检查的 Vue 3 PC 工程：{detail}")

    projects: list[Project] = []
    notes: list[str] = []

    def scan(base: Path, depth: int) -> None:
        try:
            children = sorted(
                [p for p in base.iterdir() if p.is_dir() and not p.is_symlink()],
                key=lambda p: p.name.lower(),
            )
        except OSError as exc:
            raise CheckError(f"无法读取目录 {base.name}: {exc}") from exc
        for child in children:
            if child.name in IGNORED_DIRS or child.name.startswith("."):
                continue
            c_status, c_stack, c_detail = inspect_dir(child)
            if c_status == "pc":
                projects.append(
                    Project(
                        abs_path=child,
                        rel_path=child.relative_to(root).as_posix(),
                        stack=c_stack or Stack(),
                    )
                )
            elif c_status == "bad_package":
                if (child / "src").is_dir() and _has_vue_files(child / "src"):
                    raise CheckError(
                        f"{child.relative_to(root).as_posix()}/package.json 解析失败: {c_detail}"
                    )
            elif c_status in ("miniapp", "vue2"):
                notes.append(f"{child.relative_to(root).as_posix()}: {c_detail}")
            elif c_status == "no_package" and (child / "src").is_dir() and _has_vue_files(
                child / "src"
            ):
                notes.append(f"{child.relative_to(root).as_posix()}: 缺少 package.json")
            elif depth > 0:
                scan(child, depth - 1)

    scan(root, 1)
    if projects:
        return projects
    if notes:
        raise NotApplicable("；".join(notes))
    raise NotApplicable(
        "未找到 PC Web 前端工程（需包含 package.json、src/ 与 .vue 文件）"
    )


def collect_files(root: Path, project: Project) -> tuple[list[SourceFile], int]:
    src_dir = project.abs_path / "src"
    files: list[SourceFile] = []
    skipped = 0
    for dp, dns, fns in os.walk(src_dir, followlinks=False):
        dns[:] = sorted(
            [
                d
                for d in dns
                if d not in IGNORED_DIRS and not os.path.islink(os.path.join(dp, d))
            ]
        )
        for fn in sorted(fns):
            p = Path(dp) / fn
            if p.is_symlink():
                skipped += 1
                continue
            lower = fn.lower()
            if lower.endswith(".d.ts") or ".min." in lower:
                continue
            if re.search(r"\.(spec|test)\.[^.]+$", lower):
                continue
            is_vue = lower.endswith(".vue")
            is_code = p.suffix.lower() in CODE_EXTS
            if not (is_vue or is_code):
                continue
            try:
                if p.stat().st_size > MAX_FILE_BYTES:
                    skipped += 1
                    continue
                data = p.read_bytes()
            except OSError as exc:
                raise CheckError(f"无法读取文件 {p.relative_to(root).as_posix()}: {exc}") from exc
            if b"\x00" in data[:8192]:
                skipped += 1
                continue
            text = data.decode("utf-8-sig", errors="replace")
            rel_path = p.relative_to(root).as_posix()
            project_rel = p.relative_to(project.abs_path).as_posix()
            if is_vue:
                files.append(parse_vue_file(p, rel_path, project_rel, text))
            else:
                files.append(parse_code_file(p, rel_path, project_rel, text))
    return files, skipped


def _in_scope(project_rel: str, prefixes: tuple[str, ...]) -> bool:
    return project_rel.startswith(prefixes)


PAGE_SCOPE = (
    "src/pages/",
    "src/components/",
    "src/layouts/",
    "src/views/",
    "src/hooks/",
    "src/composables/",
)


def _find_direct_http(content: str) -> list[tuple[int, str]]:
    """Find direct axios/fetch/XMLHttpRequest usage in a script unit."""
    masked_comments = mask_code(content, mask_strings=False)
    masked = mask_code(content, mask_strings=True)
    hits: list[tuple[int, str]] = []
    for regex, label in (
        (IMPORT_AXIOS_RE, "axios import"),
        (IMPORT_AXIOS_SIDE_EFFECT_RE, "axios import"),
        (REQUIRE_AXIOS_RE, "axios require"),
    ):
        for m in regex.finditer(masked_comments):
            hits.append((line_at(content, m.start()), label))
    for m in AXIOS_CALL_RE.finditer(masked):
        hits.append((line_at(content, m.start()), "axios call"))
    for m in FETCH_CALL_RE.finditer(masked):
        prefix = masked[max(0, m.start() - 24) : m.start()]
        if re.search(r"function\s+$", prefix):
            continue
        hits.append((line_at(content, m.start()), "fetch call"))
    for m in WINDOW_FETCH_RE.finditer(masked):
        hits.append((line_at(content, m.start()), "fetch call"))
    for m in XHR_RE.finditer(masked):
        hits.append((line_at(content, m.start()), "XMLHttpRequest"))
    return hits


def _has_request_import(content: str) -> bool:
    masked_comments = mask_code(content, mask_strings=False)
    return bool(
        IMPORT_REQUEST_RE.search(masked_comments)
        or IMPORT_REQUEST_DEFAULT_RE.search(masked_comments)
        or IMPORT_REQUEST_NS_RE.search(masked_comments)
    )


def _is_global_style_exception(project_rel: str) -> bool:
    return (
        project_rel == "src/App.vue"
        or project_rel.startswith("src/layouts/")
        or project_rel.startswith("src/views/layouts/")
        or project_rel.startswith("src/style/")
        or project_rel.startswith("src/styles/")
    )


def _is_router_or_store(project_rel: str) -> bool:
    return (
        project_rel.startswith("src/router/")
        or project_rel.startswith("src/store/")
        or project_rel.startswith("src/stores/")
        or project_rel == "src/permission.ts"
    )


def _path_is_page_like(path: str) -> bool:
    return bool(re.search(r"(?:^|/)(?:pages|views)/", path))


def _template_tags(sf: SourceFile) -> Iterable[tuple[str, str, int]]:
    if sf.template is None:
        return
    tpl = mask_html_comments(sf.template)
    for m in TAG_RE.finditer(tpl):
        tag = m.group(1)
        attrs = m.group(2)
        line = sf.template_line_offset + line_at(tpl, m.start())
        yield tag, attrs, line


def _add_finding(
    findings: list[dict[str, object]],
    rule: str,
    sf: SourceFile,
    line: int,
    message: Optional[str] = None,
) -> None:
    findings.append(
        {
            "rule": rule,
            "path": sf.rel_path,
            "line": max(1, int(line)),
            "message": message or RULES[rule]["message"],
        }
    )


def run_rules(files: list[SourceFile], active_rules: set[str]) -> list[dict[str, object]]:
    findings: list[dict[str, object]] = []

    for sf in files:
        # ---- Vue SFC structural rules ----
        if sf.kind == "vue":
            if "PC-VUE-001" in active_rules:
                for attrs, line in sf.script_tags:
                    if not LANG_TS_RE.search(attrs):
                        _add_finding(findings, "PC-VUE-001", sf, line)
            if "PC-VUE-002" in active_rules and not _is_global_style_exception(
                sf.project_rel
            ):
                for attrs, line in sf.style_tags:
                    if not SCOPED_RE.search(attrs):
                        _add_finding(findings, "PC-VUE-002", sf, line)
            if "PC-VUE-003" in active_rules or "PC-VUE-004" in active_rules or "PC-PERM-001" in active_rules:
                for tag, attrs, line in _template_tags(sf):
                    has_v_for = bool(V_FOR_RE.search(attrs))
                    has_v_if = bool(V_IF_RE.search(attrs))
                    if "PC-VUE-003" in active_rules and has_v_for and tag.lower() != "template":
                        if not KEY_RE.search(attrs):
                            _add_finding(findings, "PC-VUE-003", sf, line)
                    if "PC-VUE-004" in active_rules and has_v_for and has_v_if:
                        _add_finding(findings, "PC-VUE-004", sf, line)
                    if "PC-PERM-001" in active_rules:
                        for pm in PERM_ATTR_RE.finditer(attrs):
                            rest = attrs[pm.end() :]
                            vm = re.match(
                                r"\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", rest
                            )
                            bad = False
                            if not vm:
                                bad = True
                            else:
                                val = (
                                    vm.group(1)
                                    if vm.group(1) is not None
                                    else vm.group(2)
                                )
                                val = (val or "").strip()
                                if (
                                    not val
                                    or re.fullmatch(r"\[\s*\]", val)
                                    or not val.startswith("[")
                                ):
                                    bad = True
                            if bad:
                                _add_finding(findings, "PC-PERM-001", sf, line)

        # ---- Script-level rules ----
        for unit in iter_script_units(sf):
            content = unit.content
            offset = unit.line_offset
            masked_comments = mask_code(content, mask_strings=False)
            masked = mask_code(content, mask_strings=True)

            if "PC-API-001" in active_rules and _in_scope(
                sf.project_rel, PAGE_SCOPE
            ):
                for ln, _label in _find_direct_http(content):
                    _add_finding(findings, "PC-API-001", sf, offset + ln)

            if "PC-API-002" in active_rules and sf.project_rel.startswith("src/api/"):
                for ln, _label in _find_direct_http(content):
                    _add_finding(findings, "PC-API-002", sf, offset + ln)
                if REQUEST_USE_RE.search(masked) and not _has_request_import(content):
                    m = REQUEST_USE_RE.search(masked)
                    if m:
                        _add_finding(
                            findings, "PC-API-002", sf, offset + line_at(content, m.start())
                        )

            if "PC-API-003" in active_rules and _in_scope(
                sf.project_rel, PAGE_SCOPE
            ):
                if IMPORT_REQUEST_RE.search(masked_comments) or IMPORT_REQUEST_DEFAULT_RE.search(
                    masked_comments
                ) or IMPORT_REQUEST_NS_RE.search(masked_comments):
                    m = (
                        IMPORT_REQUEST_RE.search(masked_comments)
                        or IMPORT_REQUEST_DEFAULT_RE.search(masked_comments)
                        or IMPORT_REQUEST_NS_RE.search(masked_comments)
                    )
                    if m:
                        _add_finding(
                            findings, "PC-API-003", sf, offset + line_at(content, m.start())
                        )

            if "PC-PERF-003" in active_rules:
                for regex in (IMPORT_ECHARTS_FULL_RE, IMPORT_ECHARTS_SIDE_EFFECT_RE):
                    for m in regex.finditer(masked_comments):
                        _add_finding(
                            findings, "PC-PERF-003", sf, offset + line_at(content, m.start())
                        )

            if "PC-PERF-004" in active_rules:
                for regex in (
                    IMPORT_LODASH_FULL_RE,
                    IMPORT_LODASH_SIDE_EFFECT_RE,
                    REQUIRE_LODASH_RE,
                ):
                    for m in regex.finditer(masked_comments):
                        _add_finding(
                            findings, "PC-PERF-004", sf, offset + line_at(content, m.start())
                        )

            if "PC-SEC-001" in active_rules:
                for regex in (
                    EVAL_RE,
                    NEW_FUNCTION_RE,
                    DOC_WRITE_RE,
                    HTML_ASSIGN_RE,
                    INSERT_HTML_RE,
                ):
                    for m in regex.finditer(masked):
                        _add_finding(
                            findings, "PC-SEC-001", sf, offset + line_at(content, m.start())
                        )

            if "PC-TS-001" in active_rules:
                for regex in (TS_NOCHECK_RE, TS_NOCHECK_BLOCK_RE):
                    for m in regex.finditer(content):
                        _add_finding(
                            findings, "PC-TS-001", sf, offset + line_at(content, m.start())
                        )

            if "PC-PERF-001" in active_rules and _is_router_or_store(sf.project_rel):
                for regex in (STATIC_IMPORT_RE, STATIC_IMPORT_SIDE_EFFECT_RE):
                    for m in regex.finditer(masked_comments):
                        if _path_is_page_like(m.group(1)):
                            _add_finding(
                                findings,
                                "PC-PERF-001",
                                sf,
                                offset + line_at(content, m.start()),
                            )
                for m in GLOB_RE.finditer(masked_comments):
                    if _path_is_page_like(m.group(1)) and re.search(
                        r"eager\s*:\s*true", m.group(2)
                    ):
                        _add_finding(
                            findings,
                            "PC-PERF-001",
                            sf,
                            offset + line_at(content, m.start()),
                        )
                for m in GLOB_EAGER_RE.finditer(masked_comments):
                    if _path_is_page_like(m.group(1)):
                        _add_finding(
                            findings,
                            "PC-PERF-001",
                            sf,
                            offset + line_at(content, m.start()),
                        )

        # ---- Per-file cleanup rule (aggregate all script blocks) ----
        if "PC-PERF-002" in active_rules:
            first_set_interval: Optional[int] = None
            has_clear_interval = False
            first_add_listener: Optional[int] = None
            has_remove_listener = False
            for unit in iter_script_units(sf):
                masked = mask_code(unit.content, mask_strings=True)
                m = SET_INTERVAL_RE.search(masked)
                if m and first_set_interval is None:
                    first_set_interval = unit.line_offset + line_at(unit.content, m.start())
                if CLEAR_INTERVAL_RE.search(masked):
                    has_clear_interval = True
                m = ADD_LISTENER_RE.search(masked)
                if m and first_add_listener is None:
                    first_add_listener = unit.line_offset + line_at(unit.content, m.start())
                if REMOVE_LISTENER_RE.search(masked):
                    has_remove_listener = True
            if first_set_interval is not None and not has_clear_interval:
                _add_finding(findings, "PC-PERF-002", sf, first_set_interval)
            if first_add_listener is not None and not has_remove_listener:
                _add_finding(findings, "PC-PERF-002", sf, first_add_listener)

    # Deduplicate exact findings, then sort deterministically.
    seen: set[tuple[str, str, int, str]] = set()
    unique: list[dict[str, object]] = []
    for f in findings:
        key = (str(f["rule"]), str(f["path"]), int(f["line"]), str(f["message"]))
        if key not in seen:
            seen.add(key)
            unique.append(f)
    unique.sort(key=lambda f: (str(f["path"]), int(f["line"]), str(f["rule"])))
    return unique


def load_baseline(path: Path) -> dict[tuple[str, str], int]:
    try:
        raw = path.read_text(encoding="utf-8-sig")
        data = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CheckError(f"无法读取 baseline 文件: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("suppress"), list):
        raise CheckError('baseline 格式应为 {"suppress": [{"rule": "...", "path": "...", "count": N}]}')
    result: dict[tuple[str, str], int] = {}
    for item in data["suppress"]:
        if not isinstance(item, dict):
            raise CheckError("baseline.suppress 的每一项必须是对象")
        rule = item.get("rule")
        rel = item.get("path")
        count = item.get("count")
        if not isinstance(rule, str) or not rule:
            raise CheckError("baseline 项缺少 rule")
        if not isinstance(rel, str) or not rel:
            raise CheckError("baseline 项缺少 path")
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise CheckError("baseline 项的 count 必须是非负整数")
        rel = rel.replace("\\", "/")
        result[(rule, rel)] = result.get((rule, rel), 0) + count
    return result


def apply_baseline(
    findings: list[dict[str, object]], baseline: dict[tuple[str, str], int]
) -> tuple[list[dict[str, object]], int]:
    remaining = dict(baseline)
    kept: list[dict[str, object]] = []
    suppressed = 0
    for f in findings:
        key = (str(f["rule"]), str(f["path"]))
        if remaining.get(key, 0) > 0:
            remaining[key] -= 1
            suppressed += 1
        else:
            kept.append(f)
    return kept, suppressed


def parse_args(argv: list[str]) -> dict[str, object]:
    opts: dict[str, object] = {
        "root": None,
        "json": False,
        "baseline": None,
        "rules": None,
        "help": False,
    }
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            opts["help"] = True
            i += 1
        elif arg == "--json":
            opts["json"] = True
            i += 1
        elif arg == "--root":
            if i + 1 >= len(argv):
                raise CheckError("--root 需要一个目录参数")
            opts["root"] = argv[i + 1]
            i += 2
        elif arg.startswith("--root="):
            opts["root"] = arg.split("=", 1)[1]
            i += 1
        elif arg == "--baseline":
            if i + 1 >= len(argv):
                raise CheckError("--baseline 需要一个文件参数")
            opts["baseline"] = argv[i + 1]
            i += 2
        elif arg.startswith("--baseline="):
            opts["baseline"] = arg.split("=", 1)[1]
            i += 1
        elif arg == "--rules":
            if i + 1 >= len(argv):
                raise CheckError("--rules 需要逗号分隔的规则编号")
            opts["rules"] = argv[i + 1]
            i += 2
        elif arg.startswith("--rules="):
            opts["rules"] = arg.split("=", 1)[1]
            i += 1
        else:
            raise CheckError(f"未知参数: {arg}")
    return opts


def usage() -> str:
    return (
        "用法: python check.py --root <PC前端工程根目录> [--json] "
        "[--baseline <baseline.json>] [--rules <PC-API-001,PC-VUE-001,...>]\n"
        "\n"
        "  --root       PC Web 前端工程根目录（含 package.json 与 src/），"
        "或包含多个 PC 子工程的父目录\n"
        "  --json       stdout 只输出一个 JSON 对象\n"
        "  --baseline   冻结存量违规（按 rule+path 计数抑制）\n"
        "  --rules      只运行指定规则（逗号分隔）\n"
        "\n"
        "退出码: 0 通过, 1 发现违规, 2 配置/解析错误, 3 不适用/无可检查目标\n"
    )


def _emit_json(result: dict[str, object]) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    sys.stdout.flush()


def _emit_text(result: dict[str, object]) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    lines = [
        f"profile: {result.get('profile', PROFILE)}",
        f"status: {result.get('status')}",
        f"checked: {result.get('checked', 0)}",
    ]
    if result.get("message"):
        lines.append(f"message: {result['message']}")
    projects = result.get("projects") or []
    if projects:
        lines.append("projects:")
        for p in projects:
            if isinstance(p, dict):
                lines.append(
                    f"  - {p.get('path')} ({p.get('framework')}, {p.get('bundler')}, "
                    f"ts={p.get('typescript')}, ui={p.get('ui')})"
                )
    findings = result.get("findings") or []
    if findings:
        lines.append("findings:")
        for f in findings:
            if isinstance(f, dict):
                lines.append(
                    f"  {f.get('path')}:{f.get('line')}: {f.get('rule')} {f.get('message')}"
                )
    lines.append(
        f"summary: {len(findings)} finding(s), {result.get('suppressed', 0)} suppressed, "
        f"{result.get('rules_checked', 0)} rule(s)"
    )
    sys.stdout.write("\n".join(lines) + "\n")
    sys.stdout.flush()


def _error_result(message: str) -> dict[str, object]:
    return {
        "profile": PROFILE,
        "version": VERSION,
        "status": "error",
        "checked": 0,
        "findings": [],
        "rules_checked": 0,
        "suppressed": 0,
        "projects": [],
        "message": message,
    }


def _not_applicable_result(message: str) -> dict[str, object]:
    return {
        "profile": PROFILE,
        "version": VERSION,
        "status": "not_applicable",
        "checked": 0,
        "findings": [],
        "rules_checked": 0,
        "suppressed": 0,
        "projects": [],
        "message": message,
    }


def run(argv: list[str]) -> tuple[int, dict[str, object]]:
    opts = parse_args(argv)
    if opts["help"]:
        return 0, {"help": usage()}
    root_arg = opts["root"]
    if not root_arg:
        raise CheckError("缺少 --root 参数")
    root = Path(str(root_arg))
    if not root.exists():
        raise CheckError("--root 指定的目录不存在")
    if not root.is_dir():
        raise CheckError("--root 必须是目录")
    root = root.resolve()

    active_rules = set(RULES.keys())
    if opts["rules"] is not None:
        raw_rules = str(opts["rules"])
        selected = [r.strip() for r in raw_rules.split(",") if r.strip()]
        if not selected:
            raise CheckError("--rules 不能为空")
        unknown = [r for r in selected if r not in RULES]
        if unknown:
            raise CheckError(f"未知规则编号: {', '.join(unknown)}")
        active_rules = set(selected)

    baseline: dict[tuple[str, str], int] = {}
    if opts["baseline"] is not None:
        baseline = load_baseline(Path(str(opts["baseline"])))

    projects = discover_projects(root)
    all_files: list[SourceFile] = []
    skipped_total = 0
    for project in projects:
        files, skipped = collect_files(root, project)
        all_files.extend(files)
        skipped_total += skipped
    if not all_files:
        raise NotApplicable("没有可检查的源码文件（.vue/.ts/.tsx/.js/.jsx）")

    findings = run_rules(all_files, active_rules)
    findings, suppressed = apply_baseline(findings, baseline)
    status = "fail" if findings else "pass"
    result: dict[str, object] = {
        "profile": PROFILE,
        "version": VERSION,
        "status": status,
        "checked": len(all_files),
        "findings": findings,
        "rules_checked": len(active_rules),
        "suppressed": suppressed,
        "skipped": skipped_total,
        "projects": [
            {
                "path": p.rel_path,
                **p.stack.as_dict(),
            }
            for p in projects
        ],
    }
    if findings:
        result["message"] = f"发现 {len(findings)} 项违规"
    else:
        result["message"] = "PC 前端规范检查通过"
    return (1 if findings else 0), result


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def main(argv: Optional[list[str]] = None) -> int:
    _configure_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    json_mode = "--json" in args
    try:
        code, result = run(args)
        if "help" in result:
            sys.stdout.write(str(result["help"]))
            return 0
        if json_mode:
            _emit_json(result)
        else:
            _emit_text(result)
        return code
    except NotApplicable as exc:
        result = _not_applicable_result(str(exc))
        if json_mode:
            _emit_json(result)
        else:
            _emit_text(result)
        return 3
    except CheckError as exc:
        result = _error_result(str(exc))
        if json_mode:
            _emit_json(result)
        else:
            sys.stderr.write(f"error: {exc}\n")
        return 2
    except Exception as exc:  # defensive: never leak a traceback to stdout
        result = _error_result(f"内部错误: {exc}")
        if json_mode:
            _emit_json(result)
        else:
            sys.stderr.write(f"error: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
