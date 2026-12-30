#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline static gate for uni-app (Vue 2/3) projects targeting WeChat Mini Program.

Profile: miniapp
Standard library only; Python 3.10+.
Read-only: never executes scanned files, never touches the network, never writes
inside --root. Output never includes source snippets or secret values.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

PROFILE = "miniapp"
VERSION = "1.0.0"

EXIT_PASS = 0
EXIT_FINDINGS = 1
EXIT_ERROR = 2
EXIT_NOT_APPLICABLE = 3

VENDOR_DIRS = {
    "node_modules",
    "uni_modules",
    "wxcomponents",
    "dist",
    "unpackage",
    "miniprogram_npm",
    ".git",
    ".hbuilderx",
    ".idea",
    ".vscode",
}

SKIP_FILE_SUFFIXES = (
    ".min.js",
    ".umd.js",
    ".umd.min.js",
    ".bundle.js",
    ".min.css",
    ".d.ts",
)

ASSET_EXTS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".bmp",
    ".ico",
    ".mp3",
    ".mp4",
    ".wav",
    ".aac",
    ".ttf",
    ".otf",
    ".woff",
    ".woff2",
    ".eot",
}

SENSITIVE_FILE_NAMES = {
    "project.private.config.json",
}

SENSITIVE_FILE_SUFFIXES = (
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".keystore",
    ".jks",
    ".cer",
    ".crt",
)

MAX_TEXT_BYTES = 5 * 1024 * 1024

LOCATION_APIS = (
    "getFuzzyLocation",
    "getLocation",
    "onLocationChange",
    "startLocationUpdate",
    "startLocationUpdateBackground",
    "chooseLocation",
    "choosePoi",
    "chooseAddress",
)

SCOPE_FOR_API = {
    "getLocation": "scope.userLocation",
    "chooseLocation": "scope.userLocation",
    "onLocationChange": "scope.userLocation",
    "startLocationUpdate": "scope.userLocation",
    "choosePoi": "scope.userLocation",
    "getFuzzyLocation": "scope.userFuzzyLocation",
    "startLocationUpdateBackground": "scope.userLocationBackground",
}

MANUAL_CHECKS = [
    "MANUAL-01 登录与授权：uni.login 换取服务端会话、token 过期/失效处理、拒绝授权后的降级提示（需结合真实接口与真机验证）。",
    "MANUAL-02 请求封装：统一 baseURL、超时、鉴权头、错误提示、重复请求取消；确认所有页面请求均走封装（需代码走查与联调）。",
    "MANUAL-03 隐私合规：小程序后台《用户隐私保护指引》、隐私弹窗与接口调用时机；requiredPrivateInfos 仅覆盖位置/地址接口。",
    "MANUAL-04 包体实测：构建后主包/单个分包 <= 2MB、总包 <= 30MB（服务商代开发 20MB）；可用 --dist 复跑或微信开发者工具静态依赖分析。",
    "MANUAL-05 启动性能：按需注入、分包预下载、避免非必要全局自定义组件/插件；关注 globalStyle.usingComponents 数量与体积。",
    "MANUAL-06 渲染性能：长列表分页/虚拟列表、图片懒加载与压缩、避免模板复杂表达式与高频 setData。",
    "MANUAL-07 错误处理：网络失败/超时/登录过期/授权拒绝（fail 回调）均有用户可感知提示与重试路径。",
    "MANUAL-08 真机兼容：iOS/Android/PC 微信基础库差异、wx.* 与 uni.* 跨端差异、条件编译 #ifdef MP-WEIXIN 是否完整。",
    "MANUAL-09 代码卫生：清理生产代码 console.log、未清理的 setInterval/setTimeout、未使用页面/组件/静态资源。",
    "MANUAL-10 发布设置：project.config.json 的 urlCheck=false 仅用于开发；发布前关闭跳过域名校验并核对 HTTPS 合法域名。",
]


class GateError(Exception):
    """Configuration, parsing, or usage error (exit 2)."""


class NotApplicable(Exception):
    """Target is not an adapted uni-app mp-weixin project (exit 3)."""


class JStr(str):
    def __new__(cls, value, line):
        obj = super().__new__(cls, value)
        obj.line = line
        return obj


class JList(list):
    def __init__(self, line):
        super().__init__()
        self.line = line


class JDict(dict):
    def __init__(self, line):
        super().__init__()
        self.line = line
        self.key_lines = {}

    def key_line(self, key, default=None):
        return self.key_lines.get(key, default if default is not None else self.line)


class JsoncParser:
    """Small JSON-with-comments parser that keeps 1-based line numbers."""

    def __init__(self, text, filename):
        self.s = text.lstrip("\ufeff")
        self.i = 0
        self.n = len(self.s)
        self.line = 1
        self.filename = filename

    def error(self, message):
        raise GateError(f"{self.filename} 解析失败（第 {self.line} 行）：{message}")

    def skip_ws(self):
        while self.i < self.n:
            c = self.s[self.i]
            if c in " \t\r\n":
                if c == "\n":
                    self.line += 1
                self.i += 1
            elif c == "/" and self.i + 1 < self.n and self.s[self.i + 1] == "/":
                self.i += 2
                while self.i < self.n and self.s[self.i] not in "\r\n":
                    self.i += 1
            elif c == "/" and self.i + 1 < self.n and self.s[self.i + 1] == "*":
                self.i += 2
                closed = False
                while self.i < self.n:
                    if self.s[self.i] == "*" and self.i + 1 < self.n and self.s[self.i + 1] == "/":
                        self.i += 2
                        closed = True
                        break
                    if self.s[self.i] == "\n":
                        self.line += 1
                    self.i += 1
                if not closed:
                    self.error("块注释未闭合")
            else:
                break

    def parse(self):
        self.skip_ws()
        if self.i >= self.n:
            self.error("文件为空")
        value = self.parse_value()
        self.skip_ws()
        if self.i < self.n:
            self.error("存在多余内容")
        return value

    def parse_value(self):
        self.skip_ws()
        if self.i >= self.n:
            self.error("意外结束")
        c = self.s[self.i]
        if c == "{":
            return self.parse_object()
        if c == "[":
            return self.parse_array()
        if c == '"':
            return self.parse_string()
        if c == "-" or c.isdigit():
            return self.parse_number()
        if self.s.startswith("true", self.i):
            self.i += 4
            return True
        if self.s.startswith("false", self.i):
            self.i += 5
            return False
        if self.s.startswith("null", self.i):
            self.i += 4
            return None
        self.error("非法字符")

    def parse_string(self):
        start_line = self.line
        start = self.i
        self.i += 1
        escaped = False
        while self.i < self.n:
            c = self.s[self.i]
            if escaped:
                escaped = False
                self.i += 1
                continue
            if c == "\\":
                escaped = True
                self.i += 1
                continue
            if c == '"':
                self.i += 1
                raw = self.s[start:self.i]
                try:
                    value = json.loads(raw)
                except Exception:
                    self.error("字符串转义非法")
                return JStr(value, start_line)
            if c in "\r\n":
                self.error("字符串未闭合")
            self.i += 1
        self.error("字符串未闭合")

    def parse_number(self):
        m = re.match(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?", self.s[self.i:])
        if not m:
            self.error("数字格式非法")
        raw = m.group(0)
        self.i += len(raw)
        if "." in raw or "e" in raw or "E" in raw:
            return float(raw)
        return int(raw)

    def parse_object(self):
        obj = JDict(self.line)
        self.i += 1
        self.skip_ws()
        if self.i < self.n and self.s[self.i] == "}":
            self.i += 1
            return obj
        while True:
            self.skip_ws()
            if self.i >= self.n:
                self.error("对象未闭合")
            if self.s[self.i] != '"':
                self.error("对象键必须是字符串")
            key_line = self.line
            key = str(self.parse_string())
            self.skip_ws()
            if self.i >= self.n or self.s[self.i] != ":":
                self.error("缺少冒号")
            self.i += 1
            value = self.parse_value()
            obj[key] = value
            obj.key_lines[key] = key_line
            self.skip_ws()
            if self.i >= self.n:
                self.error("对象未闭合")
            c = self.s[self.i]
            if c == ",":
                self.i += 1
                self.skip_ws()
                if self.i < self.n and self.s[self.i] == "}":
                    self.i += 1
                    return obj
                continue
            if c == "}":
                self.i += 1
                return obj
            self.error("期望 ',' 或 '}'")

    def parse_array(self):
        arr = JList(self.line)
        self.i += 1
        self.skip_ws()
        if self.i < self.n and self.s[self.i] == "]":
            self.i += 1
            return arr
        while True:
            value = self.parse_value()
            arr.append(value)
            self.skip_ws()
            if self.i >= self.n:
                self.error("数组未闭合")
            c = self.s[self.i]
            if c == ",":
                self.i += 1
                self.skip_ws()
                if self.i < self.n and self.s[self.i] == "]":
                    self.i += 1
                    return arr
                continue
            if c == "]":
                self.i += 1
                return arr
            self.error("期望 ',' 或 ']'")


def read_text(path, strict=False):
    try:
        with open(path, "r", encoding="utf-8-sig", errors="strict" if strict else "replace", newline="") as f:
            return f.read()
    except UnicodeDecodeError:
        raise GateError(f"文件不是有效 UTF-8：{path.name}")
    except OSError as exc:
        raise GateError(f"无法读取文件：{path.name}（{type(exc).__name__}）")


def load_jsonc(path, label):
    if not path.is_file():
        raise GateError(f"缺少 {label}")
    text = read_text(path, strict=True)
    return JsoncParser(text, label).parse()


def rel_posix(path, base):
    return os.path.relpath(str(path), str(base)).replace("\\", "/")


def is_within(child, parent):
    try:
        c = os.path.normcase(os.path.realpath(str(child)))
        p = os.path.normcase(os.path.realpath(str(parent)))
        return os.path.commonpath([c, p]) == p
    except (ValueError, OSError):
        return False


def line_of(text, offset):
    return text.count("\n", 0, offset) + 1


def preserve_newlines(text):
    return "".join("\n" if ch == "\n" else " " for ch in text)


def strip_comment_markers(line):
    s = line.strip()
    s = re.sub(r"^(?://|/\*|<!--)\s*", "", s)
    s = re.sub(r"\s*(?:\*/|-->)\s*$", "", s)
    return s.strip()


def eval_platform_atom(atom, vue_major):
    atom = atom.strip()
    neg = False
    while atom.startswith("!"):
        neg = not neg
        atom = atom[1:].strip()
    token = atom.upper()
    if token in ("MP-WEIXIN", "MP"):
        value = True
    elif token in ("VUE2",):
        value = vue_major in ("2", "unknown")
    elif token in ("VUE3",):
        value = vue_major in ("3", "unknown")
    elif token in ("VUE3-VAPOR",):
        value = False
    else:
        value = False
    return (not value) if neg else value


def eval_platform_expr(expr, vue_major):
    for or_part in re.split(r"\s*\|\|\s*", expr.strip()):
        and_parts = re.split(r"\s*&&\s*", or_part)
        if all(eval_platform_atom(part, vue_major) for part in and_parts):
            return True
    return False


def conditional_active(lines, vue_major):
    active = [True] * len(lines)
    stack = []
    current = True
    for idx, line in enumerate(lines):
        s = strip_comment_markers(line)
        m = re.match(r"#(ifdef|ifndef)\s+(.+)$", s)
        if m:
            kind, expr = m.group(1), m.group(2).strip()
            cond = eval_platform_expr(expr, vue_major)
            if kind == "ifndef":
                cond = not cond
            stack.append((current, cond))
            current = current and cond
            active[idx] = current
            continue
        if re.match(r"#endif\b", s):
            if stack:
                parent, _ = stack.pop()
                current = parent
            active[idx] = current
            continue
        active[idx] = current
    return active


def _regex_allowed(out):
    tail = "".join(out[-200:])
    stripped = tail.rstrip()
    if not stripped:
        return True
    last_char = stripped[-1]
    if last_char in "([{:;,=!&|?+-*%^~<>":
        return True
    m = re.search(r"([A-Za-z_$][\w$]*)\s*$", tail)
    last_word = m.group(1) if m else ""
    return last_word in (
        "return",
        "case",
        "throw",
        "typeof",
        "void",
        "delete",
        "in",
        "of",
        "instanceof",
        "new",
        "yield",
        "await",
    )


def mask_js(text, keep_strings=False):
    out = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            out.append("  ")
            i += 2
            while i < n and text[i] not in "\r\n":
                out.append(" ")
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            out.append("  ")
            i += 2
            while i < n:
                if text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    out.append("  ")
                    i += 2
                    break
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            continue
        if c == "/" and _regex_allowed(out):
            out.append("/")
            i += 1
            in_class = False
            while i < n:
                ch = text[i]
                if ch == "\\":
                    out.append(" ")
                    if i + 1 < n:
                        out.append("\n" if text[i + 1] == "\n" else " ")
                        i += 2
                    else:
                        i += 1
                    continue
                if ch == "[":
                    in_class = True
                    out.append(" ")
                    i += 1
                    continue
                if ch == "]":
                    in_class = False
                    out.append(" ")
                    i += 1
                    continue
                if ch == "/" and not in_class:
                    out.append("/")
                    i += 1
                    while i < n and text[i].isalpha():
                        out.append(" ")
                        i += 1
                    break
                if ch == "\n":
                    out.append("\n")
                    i += 1
                    break
                out.append(" ")
                i += 1
            continue
        if c in ('"', "'", "`"):
            quote = c
            out.append(quote)
            i += 1
            while i < n:
                ch = text[i]
                if ch == "\\":
                    if keep_strings:
                        out.append(ch)
                        if i + 1 < n:
                            out.append(text[i + 1])
                            i += 2
                        else:
                            i += 1
                    else:
                        out.append(" ")
                        if i + 1 < n:
                            out.append("\n" if text[i + 1] == "\n" else " ")
                            i += 2
                        else:
                            i += 1
                    continue
                if ch == quote:
                    out.append(ch)
                    i += 1
                    break
                if ch == "\n":
                    out.append("\n")
                    i += 1
                    if quote != "`":
                        break
                    continue
                out.append(ch if keep_strings else " ")
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def mask_css(text):
    out = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "/" and i + 1 < n and text[i + 1] == "*":
            out.append("  ")
            i += 2
            while i < n:
                if text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    out.append("  ")
                    i += 2
                    break
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            continue
        out.append(text[i])
        i += 1
    s = "".join(out)
    lines = s.splitlines(keepends=True)
    result = []
    for ln in lines:
        if re.match(r"^\s*//", ln):
            nl = "\n" if ln.endswith("\n") else ""
            result.append(" " * (len(ln) - len(nl)) + nl)
        else:
            result.append(ln)
    return "".join(result)


def mask_html_comments(text):
    return re.sub(
        r"<!--.*?-->",
        lambda m: preserve_newlines(m.group(0)),
        text,
        flags=re.S,
    )


def extract_vue_sections(text):
    """Return list of (kind, start_line, content, attrs)."""
    sections = []
    for m in re.finditer(r"<script\b([^>]*)>(.*?)</script>", text, flags=re.S | re.I):
        attrs = m.group(1) or ""
        if "renderjs" in attrs.lower():
            continue
        start_line = line_of(text, m.start(2))
        sections.append(("script", start_line, m.group(2), attrs))
    for m in re.finditer(r"<style\b([^>]*)>(.*?)</style>", text, flags=re.S | re.I):
        start_line = line_of(text, m.start(2))
        sections.append(("style", start_line, m.group(2), m.group(1) or ""))
    template = extract_template(text)
    if template is not None:
        content, start_line = template
        sections.append(("template", start_line, content, ""))
    return sections


def extract_template(text):
    masked = re.sub(
        r"<script\b[^>]*>.*?</script>",
        lambda m: preserve_newlines(m.group(0)),
        text,
        flags=re.S | re.I,
    )
    masked = re.sub(
        r"<style\b[^>]*>.*?</style>",
        lambda m: preserve_newlines(m.group(0)),
        masked,
        flags=re.S | re.I,
    )
    m = re.search(r"<template\b[^>]*>", masked, flags=re.I)
    if not m:
        return None
    start = m.end()
    depth = 1
    pos = start
    tag_re = re.compile(r"<(/?)template\b[^>]*>", re.I)
    while depth > 0:
        tm = tag_re.search(masked, pos)
        if not tm:
            break
        if tm.group(1) == "/":
            depth -= 1
            if depth == 0:
                return masked[start:tm.start()], line_of(text, m.start())
        else:
            depth += 1
        pos = tm.end()
    return masked[start:], line_of(text, m.start())


def iter_source_files(src_root, root):
    for dirpath, dirnames, filenames in os.walk(str(src_root), followlinks=False):
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in VENDOR_DIRS and not os.path.islink(os.path.join(dirpath, d))
        )
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if os.path.islink(path):
                continue
            if not is_within(path, root):
                continue
            if name in SENSITIVE_FILE_NAMES or name.startswith(".env"):
                continue
            if name.lower().endswith(SENSITIVE_FILE_SUFFIXES):
                continue
            if name.lower().endswith(SKIP_FILE_SUFFIXES):
                continue
            yield path, rel_posix(path, src_root)


def parse_tag_attrs(tag):
    m = re.match(r"<\s*[A-Za-z][\w-]*", tag)
    if not m:
        return []
    i = m.end()
    n = len(tag)
    attrs = []
    while i < n:
        while i < n and tag[i] in " \t\r\n":
            i += 1
        if i >= n or tag[i] in ">/":
            break
        start = i
        while i < n and tag[i] not in " \t\r\n=/>":
            i += 1
        name = tag[start:i]
        if not name:
            i += 1
            continue
        attrs.append(name)
        while i < n and tag[i] in " \t\r\n":
            i += 1
        if i < n and tag[i] == "=":
            i += 1
            while i < n and tag[i] in " \t\r\n":
                i += 1
            if i < n and tag[i] in ('"', "'"):
                quote = tag[i]
                i += 1
                while i < n and tag[i] != quote:
                    i += 1
                if i < n:
                    i += 1
            else:
                while i < n and tag[i] not in " \t\r\n>":
                    i += 1
    return attrs


class Context:
    def __init__(self, root, src_root, pages_path, manifest_path, pages, manifest, project_config, vue_major, options):
        self.root = root
        self.src_root = src_root
        self.pages_path = pages_path
        self.manifest_path = manifest_path
        self.pages = pages
        self.manifest = manifest
        self.project_config = project_config
        self.vue_major = vue_major
        self.options = options
        self.pages_rel = rel_posix(pages_path, root)
        self.manifest_rel = rel_posix(manifest_path, root)
        self.findings = []
        self.rules_run = []
        self.warnings = []
        self._scanned_files = set()
        self.manual_checks = list(MANUAL_CHECKS)
        self._seen = set()
        self._source_cache = {}

    @property
    def files_scanned(self):
        return len(self._scanned_files)

    def add(self, rule, path, line, message):
        try:
            line = int(line)
        except Exception:
            line = 1
        if line < 1:
            line = 1
        key = (rule, path, line, message)
        if key in self._seen:
            return
        self._seen.add(key)
        self.findings.append({"rule": rule, "path": path, "line": line, "message": message})

    def mark_rule(self, rule):
        if rule not in self.rules_run:
            self.rules_run.append(rule)

    def read_source(self, path):
        key = str(path)
        if key in self._source_cache:
            return self._source_cache[key]
        try:
            size = path.stat().st_size
        except OSError:
            self.warnings.append(f"无法读取源码文件：{rel_posix(path, self.root)}")
            return None
        if size > MAX_TEXT_BYTES:
            self.warnings.append(
                f"跳过超大源码文件（>{MAX_TEXT_BYTES // (1024 * 1024)}MB）：{rel_posix(path, self.root)}"
            )
            return None
        text = read_text(path, strict=False)
        self._source_cache[key] = text
        self._scanned_files.add(key)
        return text

    def iter_scan_files(self, exts):
        for path, rel in iter_source_files(self.src_root, self.root):
            if path.suffix.lower() in exts:
                yield path, rel

    def iter_script_blocks(self, path, rel):
        """Yield (start_line, original_text, masked_text, active_flags, lines, masked_lines)."""
        text = self.read_source(path)
        if text is None:
            return
        suffix = path.suffix.lower()
        if suffix == ".vue":
            for kind, start_line, content, _attrs in extract_vue_sections(text):
                if kind != "script":
                    continue
                lines = content.splitlines()
                active = conditional_active(lines, self.vue_major)
                masked = mask_js(content, keep_strings=False)
                yield start_line, content, masked, active, lines, masked.splitlines()
        elif suffix in (".js", ".ts"):
            lines = text.splitlines()
            active = conditional_active(lines, self.vue_major)
            masked = mask_js(text, keep_strings=False)
            yield 1, text, masked, active, lines, masked.splitlines()


def check_routes(ctx):
    ctx.mark_rule("MINI-ROUTE-01")
    ctx.mark_rule("MINI-ROUTE-02")
    ctx.mark_rule("MINI-ROUTE-03")
    ctx.mark_rule("MINI-ROUTE-04")
    ctx.mark_rule("MINI-ROUTE-05")
    ctx.mark_rule("MINI-ROUTE-06")

    pages = ctx.pages
    if not isinstance(pages, dict):
        raise GateError("pages.json 顶层必须是对象")
    pages_list = pages.get("pages")
    if not isinstance(pages_list, list) or not pages_list:
        raise GateError("pages.json 缺少有效的 pages 数组")

    main_pages = []
    for item in pages_list:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            raise GateError("pages.json 的 pages 项缺少 path")
        p = str(item["path"]).strip().strip("/")
        if not p:
            raise GateError("pages.json 的 pages 项 path 为空")
        main_pages.append((p, getattr(item["path"], "line", item.line), item))

    subs_raw = pages.get("subPackages")
    if subs_raw is None:
        subs_raw = pages.get("subpackages")
    subs = []
    if subs_raw is not None:
        if not isinstance(subs_raw, list):
            raise GateError("pages.json 的 subPackages 必须是数组")
        for sp in subs_raw:
            if not isinstance(sp, dict):
                raise GateError("pages.json 的 subPackages 项必须是对象")
            root_val = sp.get("root")
            if not isinstance(root_val, str) or not root_val.strip():
                ctx.add("MINI-ROUTE-04", ctx.pages_rel, getattr(sp, "line", 1), "分包 root 为空或非法")
                continue
            root_s = str(root_val).strip().strip("/")
            root_line = getattr(root_val, "line", getattr(sp, "line", 1))
            if not root_s or root_s.startswith("/") or ".." in root_s.split("/") or "\\" in root_s:
                ctx.add("MINI-ROUTE-04", ctx.pages_rel, root_line, f"分包 root 非法：{root_s}")
                continue
            sp_pages = sp.get("pages")
            if not isinstance(sp_pages, list) or not sp_pages:
                ctx.add("MINI-ROUTE-04", ctx.pages_rel, root_line, f"分包 {root_s} 缺少 pages")
                continue
            page_entries = []
            for item in sp_pages:
                if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                    raise GateError("pages.json 分包 pages 项缺少 path")
                p = str(item["path"]).strip().strip("/")
                if not p:
                    raise GateError("pages.json 分包 pages 项 path 为空")
                page_entries.append((p, getattr(item["path"], "line", item.line), item))
            name_val = sp.get("name")
            subs.append(
                {
                    "root": root_s,
                    "line": root_line,
                    "pages": page_entries,
                    "name": str(name_val) if isinstance(name_val, str) else None,
                    "raw": sp,
                }
            )

    main_paths = [p for p, _, _ in main_pages]
    main_set = set(main_paths)

    sub_roots = [s["root"] for s in subs]
    for i, s in enumerate(subs):
        for j, other in enumerate(subs):
            if i == j:
                continue
            if s["root"] == other["root"]:
                if i < j:
                    ctx.add("MINI-ROUTE-04", ctx.pages_rel, other["line"], f"分包 root 重复：{other['root']}")
            elif s["root"].startswith(other["root"] + "/"):
                ctx.add("MINI-ROUTE-04", ctx.pages_rel, s["line"], f"分包 root 不能是另一个分包的子目录：{s['root']}（父分包 {other['root']}）")

    for p, line, _ in main_pages:
        for root_s in sub_roots:
            if p == root_s or p.startswith(root_s + "/"):
                ctx.add("MINI-ROUTE-04", ctx.pages_rel, line, f"主包页面位于分包 root 内：{p}（root={root_s}）")
                break

    all_full_paths = {}
    for p, line, _ in main_pages:
        all_full_paths.setdefault(p, []).append((line, "main"))
    for s in subs:
        for p, line, _ in s["pages"]:
            full = s["root"] + "/" + p
            all_full_paths.setdefault(full, []).append((line, s["root"]))
    for full, entries in all_full_paths.items():
        if len(entries) > 1:
            for line, _ in entries[1:]:
                ctx.add("MINI-ROUTE-04", ctx.pages_rel, line, f"页面路径重复：{full}")

    def page_file_exists(base_dir, page_path):
        p = page_path
        if p.lower().endswith(".vue"):
            return (base_dir / p).is_file()
        return (base_dir / (p + ".vue")).is_file()

    for p, line, _ in main_pages:
        if not page_file_exists(ctx.src_root, p):
            expected = rel_posix(ctx.src_root / (p if p.lower().endswith(".vue") else p + ".vue"), ctx.root)
            ctx.add("MINI-ROUTE-01", ctx.pages_rel, line, f"页面文件不存在：{expected}；请补齐 .vue 文件或修正 pages.json 路径")
    for s in subs:
        for p, line, _ in s["pages"]:
            base = ctx.src_root / s["root"]
            if not page_file_exists(base, p):
                expected = rel_posix(base / (p if p.lower().endswith(".vue") else p + ".vue"), ctx.root)
                ctx.add("MINI-ROUTE-01", ctx.pages_rel, line, f"页面文件不存在：{expected}；请补齐 .vue 文件或修正 pages.json 路径")

    tabbar = pages.get("tabBar")
    if isinstance(tabbar, dict):
        items = tabbar.get("list")
        if not isinstance(items, list):
            ctx.add("MINI-ROUTE-02", ctx.pages_rel, getattr(tabbar, "line", 1), "tabBar.list 缺失或不是数组")
        if isinstance(items, list):
            if not (2 <= len(items) <= 5):
                ctx.add("MINI-ROUTE-02", ctx.pages_rel, getattr(tabbar, "line", 1), f"tabBar.list 需配置 2–5 项（当前 {len(items)} 项）")
            for item in items:
                if not isinstance(item, dict):
                    continue
                pp = item.get("pagePath")
                if isinstance(pp, str):
                    pp_s = str(pp).strip().strip("/")
                    if pp_s not in main_set:
                        ctx.add("MINI-ROUTE-02", ctx.pages_rel, getattr(pp, "line", item.line), f"tabBar 页面必须位于主包 pages 中：{pp_s}")
                for key in ("iconPath", "selectedIconPath"):
                    icon = item.get(key)
                    if isinstance(icon, str) and icon.strip():
                        icon_s = str(icon).strip()
                        icon_line = getattr(icon, "line", item.line)
                        if icon_s.startswith(("http://", "https://")):
                            ctx.add("MINI-ROUTE-06", ctx.pages_rel, icon_line, f"tabBar 图标不支持网络地址：{key}")
                        else:
                            icon_path = ctx.src_root / icon_s.lstrip("/")
                            if not is_within(icon_path, ctx.src_root) or not icon_path.is_file():
                                ctx.add("MINI-ROUTE-06", ctx.pages_rel, icon_line, f"tabBar 图标文件不存在：{icon_s}")
                            else:
                                size = icon_path.stat().st_size
                                if size > 40 * 1024:
                                    ctx.add("MINI-ROUTE-06", ctx.pages_rel, icon_line, f"tabBar 图标超过 40KB：{icon_s}（约 {size / 1024:.1f} KB）")

    preload = pages.get("preloadRule")
    if isinstance(preload, dict):
        valid_pages = set(main_paths)
        for s in subs:
            for p, _, _ in s["pages"]:
                valid_pages.add(s["root"] + "/" + p)
        valid_packages = set(sub_roots)
        for s in subs:
            if s.get("name"):
                valid_packages.add(s["name"])
        for key, val in preload.items():
            key_line = preload.key_line(key)
            if key not in valid_pages:
                ctx.add("MINI-ROUTE-03", ctx.pages_rel, key_line, f"preloadRule 页面不存在：{key}")
            if isinstance(val, dict):
                net = val.get("network")
                if net is not None and str(net) not in ("all", "wifi"):
                    ctx.add("MINI-ROUTE-03", ctx.pages_rel, getattr(net, "line", val.line), f"preloadRule.network 仅支持 all 或 wifi：{net}")
                pkgs = val.get("packages")
                if isinstance(pkgs, list):
                    for pkg in pkgs:
                        if isinstance(pkg, str) and pkg != "__APP__" and pkg not in valid_packages:
                            ctx.add("MINI-ROUTE-03", ctx.pages_rel, getattr(pkg, "line", val.line), f"preloadRule 引用了未知分包：{pkg}")

    uc_entries = []
    gs = pages.get("globalStyle")
    if isinstance(gs, dict):
        uc = gs.get("usingComponents")
        if isinstance(uc, dict):
            for name, path_val in uc.items():
                uc_entries.append((name, path_val, getattr(path_val, "line", gs.line), ctx.src_root))
    for p, line, item in main_pages:
        page_dir = (ctx.src_root / p).parent
        for container in (item, item.get("style") if isinstance(item.get("style"), dict) else None):
            if isinstance(container, dict):
                uc = container.get("usingComponents")
                if isinstance(uc, dict):
                    for name, path_val in uc.items():
                        uc_entries.append((name, path_val, getattr(path_val, "line", container.line), page_dir))
    for s in subs:
        for p, line, item in s["pages"]:
            page_dir = (ctx.src_root / s["root"] / p).parent
            for container in (item, item.get("style") if isinstance(item.get("style"), dict) else None):
                if isinstance(container, dict):
                    uc = container.get("usingComponents")
                    if isinstance(uc, dict):
                        for name, path_val in uc.items():
                            uc_entries.append((name, path_val, getattr(path_val, "line", container.line), page_dir))

    for name, path_val, line, page_dir in uc_entries:
        if not isinstance(path_val, str):
            continue
        raw = str(path_val).strip()
        if not raw or raw.startswith("plugin://") or raw.startswith(("http://", "https://")):
            continue
        if not (raw.startswith("/") or raw.startswith("./") or raw.startswith("../") or raw.startswith("@/")):
            continue
        if raw.startswith("/"):
            bases = [ctx.src_root / raw.lstrip("/")]
        elif raw.startswith("@/"):
            bases = [ctx.src_root / raw[2:]]
        else:
            bases = [page_dir / raw, ctx.src_root / raw]
        candidates = []
        for base in bases:
            base = Path(os.path.normpath(str(base)))
            if not is_within(base, ctx.src_root):
                continue
            if base.suffix.lower() in (".json", ".js", ".vue", ".wxml", ".ts"):
                candidates.append(base)
            else:
                for ext in (".json", ".js", ".vue", ".wxml", ".ts"):
                    candidates.append(Path(str(base) + ext))
                for ext in (".json", ".js", ".vue", ".wxml", ".ts"):
                    candidates.append(base / ("index" + ext))
        if not any(c.is_file() for c in candidates):
            ctx.add("MINI-ROUTE-05", ctx.pages_rel, line, f"usingComponents 组件文件不存在：{name} -> {raw}")


def check_config(ctx):
    ctx.mark_rule("MINI-CONFIG-01")
    mp = ctx.manifest.get("mp-weixin") if isinstance(ctx.manifest, dict) else None
    manifest_appid = ""
    if isinstance(mp, dict):
        appid = mp.get("appid")
        if isinstance(appid, str):
            manifest_appid = appid.strip()
    pc_appid = ""
    if isinstance(ctx.project_config, dict):
        appid = ctx.project_config.get("appid")
        if isinstance(appid, str):
            pc_appid = appid.strip()
    if not manifest_appid and not pc_appid:
        line = getattr(mp, "line", 1) if isinstance(mp, dict) else 1
        ctx.add(
            "MINI-CONFIG-01",
            ctx.manifest_rel,
            line,
            "未配置微信小程序 appid（manifest.json mp-weixin.appid 或 project.config.json appid）",
        )


def scan_location_apis(ctx):
    pattern = re.compile(
        r"(?<![\w.$])(?:uni|wx)\.(" + "|".join(LOCATION_APIS) + r")\s*\("
    )
    used = {}
    for path, rel in ctx.iter_scan_files({".js", ".ts", ".vue"}):
        for start_line, _content, _masked, active, _lines, masked_lines in ctx.iter_script_blocks(path, rel):
            for idx, line in enumerate(masked_lines):
                if idx >= len(active) or not active[idx]:
                    continue
                for m in pattern.finditer(line):
                    api = m.group(1)
                    if api not in used:
                        used[api] = (rel_posix(path, ctx.root), start_line + idx)
    return used


def check_privacy(ctx):
    ctx.mark_rule("MINI-PRIVACY-01")
    ctx.mark_rule("MINI-PRIVACY-02")
    ctx.mark_rule("MINI-PRIVACY-03")
    used = scan_location_apis(ctx)
    if not used:
        return
    mp = ctx.manifest.get("mp-weixin") if isinstance(ctx.manifest, dict) else None
    mp = mp if isinstance(mp, dict) else {}
    declared = mp.get("requiredPrivateInfos")
    declared_set = set()
    if isinstance(declared, list):
        for item in declared:
            if isinstance(item, str):
                declared_set.add(str(item))
    for api in LOCATION_APIS:
        if api in used and api not in declared_set:
            path, line = used[api]
            ctx.add(
                "MINI-PRIVACY-01",
                path,
                line,
                f"调用了 {api}，须在 manifest.json 的 mp-weixin.requiredPrivateInfos 中声明",
            )

    permission = mp.get("permission")
    permission = permission if isinstance(permission, dict) else {}
    required_scopes = {}
    for api, scope in SCOPE_FOR_API.items():
        if api in used:
            required_scopes.setdefault(scope, []).append(api)
    for scope, apis in required_scopes.items():
        entry = permission.get(scope)
        desc = None
        desc_line = getattr(mp, "line", 1)
        if isinstance(entry, dict):
            desc = entry.get("desc")
            desc_line = getattr(desc, "line", entry.line)
        if not isinstance(desc, str) or not desc.strip():
            ctx.add(
                "MINI-PRIVACY-02",
                ctx.manifest_rel,
                desc_line,
                f"使用 {'/'.join(apis)} 时须配置 mp-weixin.permission.{scope}.desc（非空且不超过 30 字符）",
            )
        elif len(desc.strip()) > 30:
            ctx.add(
                "MINI-PRIVACY-02",
                ctx.manifest_rel,
                desc_line,
                f"权限用途说明 {scope}.desc 超过 30 字符（当前 {len(desc.strip())} 字符）",
            )
    if "startLocationUpdateBackground" in used:
        modes = mp.get("requiredBackgroundModes")
        ok = isinstance(modes, list) and any(isinstance(x, str) and x == "location" for x in modes)
        if not ok:
            path, line = used["startLocationUpdateBackground"]
            ctx.add(
                "MINI-PRIVACY-03",
                path,
                line,
                "调用了 startLocationUpdateBackground，须在 manifest.json 的 mp-weixin.requiredBackgroundModes 中声明 location",
            )


DOM_PATTERNS = [
    ("document", re.compile(r"(?<![\w.$])document\s*\."), "DOM API document"),
    ("window", re.compile(r"(?<![\w.$])window\s*\."), "BOM API window"),
    ("localStorage", re.compile(r"(?<![\w.$])localStorage\b"), "localStorage"),
    ("sessionStorage", re.compile(r"(?<![\w.$])sessionStorage\b"), "sessionStorage"),
    ("navigator", re.compile(r"(?<![\w.$])navigator\s*\."), "BOM API navigator"),
    ("alert", re.compile(r"(?<![\w.$])alert\s*\("), "浏览器 alert"),
    ("XMLHttpRequest", re.compile(r"(?<![\w.$])XMLHttpRequest\b"), "XMLHttpRequest"),
]

H5_GUARD_RE = re.compile(
    r"(?:\bif\b|\belse\s+if\b)[^{]*?(?:\bH5\b|\bisH5\b|['\"][Hh]5['\"]|platform\s*===?\s*['\"][Hh]5['\"]|typeof\s+(?:window|document)\s*!==?\s*['\"]undefined['\"])[^{]*\{"
)


def check_dom_bom(ctx):
    ctx.mark_rule("MINI-API-01")
    for path, rel in ctx.iter_scan_files({".js", ".ts", ".vue"}):
        for start_line, _content, _masked, active, lines, masked_lines in ctx.iter_script_blocks(path, rel):
            depth = 0
            guards = []
            for idx, masked_line in enumerate(masked_lines):
                if idx >= len(active) or not active[idx]:
                    continue
                orig_line = lines[idx] if idx < len(lines) else ""
                opens = masked_line.count("{")
                closes = masked_line.count("}")
                depth_before = depth
                depth_after = depth_before + opens - closes
                depth_at_last_open = None
                scan_depth = depth_before
                for ch in masked_line:
                    if ch == "{":
                        scan_depth += 1
                        depth_at_last_open = scan_depth
                    elif ch == "}":
                        scan_depth -= 1
                guard_line = mask_js(orig_line, keep_strings=True)
                is_guard_header = bool(H5_GUARD_RE.search(guard_line))
                if is_guard_header and depth_at_last_open is not None:
                    guards.append(depth_at_last_open)
                while guards and depth_after < guards[-1]:
                    guards.pop()
                guarded = bool(guards) or is_guard_header
                depth = depth_after
                if guarded:
                    continue
                if re.search(r"\btypeof\s+(?:window|document|localStorage|sessionStorage|navigator)\b", masked_line):
                    continue
                for name, regex, label in DOM_PATTERNS:
                    if not regex.search(masked_line):
                        continue
                    if name == "alert":
                        am = regex.search(masked_line)
                        if am and re.match(r"(?:static\s+|async\s+)?alert\s*\([^)]*\)\s*\{", orig_line[am.start():]):
                            continue
                        if "static alert(" in orig_line or "function alert(" in orig_line:
                            continue
                    if name in ("localStorage", "sessionStorage"):
                        hint = "请改用 uni.setStorageSync/uni.getStorageSync"
                    elif name == "alert":
                        hint = "请改用 uni.showModal/uni.showToast"
                    elif name == "XMLHttpRequest":
                        hint = "请改用 uni.request 并统一走请求封装"
                    else:
                        hint = "请改用 uni.* API，或使用条件编译 #ifdef H5 隔离 H5 代码"
                    ctx.add(
                        "MINI-API-01",
                        rel_posix(path, ctx.root),
                        start_line + idx,
                        f"小程序逻辑层不支持 {label}；{hint}",
                    )


EVAL_RE = re.compile(r"(?<![\w.$])eval\s*\(")
NEW_FUNC_RE = re.compile(r"\bnew\s+Function\s*\(")


def check_dynamic_code(ctx):
    ctx.mark_rule("MINI-API-02")
    for path, rel in ctx.iter_scan_files({".js", ".ts", ".vue"}):
        for start_line, _content, _masked, active, lines, masked_lines in ctx.iter_script_blocks(path, rel):
            for idx, masked_line in enumerate(masked_lines):
                if idx >= len(active) or not active[idx]:
                    continue
                orig_line = lines[idx] if idx < len(lines) else ""
                if EVAL_RE.search(masked_line):
                    em = EVAL_RE.search(masked_line)
                    if re.match(r"(?:async\s+)?eval\s*\([^)]*\)\s*\{", orig_line[em.start():]):
                        continue
                    ctx.add(
                        "MINI-API-02",
                        rel_posix(path, ctx.root),
                        start_line + idx,
                        "小程序禁止动态执行 JS（eval）；请改为静态代码或服务端计算",
                    )
                if NEW_FUNC_RE.search(masked_line):
                    if re.search(r"new\s+Function\s*\(\s*(['\"])return this\1\s*\)", orig_line):
                        continue
                    ctx.add(
                        "MINI-API-02",
                        rel_posix(path, ctx.root),
                        start_line + idx,
                        "小程序禁止动态执行 JS（new Function）；请改为静态代码或服务端计算",
                    )


NETWORK_RE = re.compile(
    r"(?<![\w.$])(?:uni|wx)\.(request|uploadFile|downloadFile)\s*(?:<[^;\n]+?>\s*)?\(|"
    r"(?<![\w.$])fetch\s*\(|"
    r"\bnew\s+XMLHttpRequest\b|"
    r"(?<![\w.$])axios\s*\."
)


def check_request_boundary(ctx):
    ctx.mark_rule("MINI-REQ-01")
    allowed = set(ctx.options.allow_network_dirs)
    for path, rel in ctx.iter_scan_files({".js", ".ts", ".vue"}):
        if ctx.stack.get("scaffold") == "unibest" and rel in ("http/http.ts", "http/httpRequest.ts"):
            continue
        parts = rel.split("/")
        dirs = parts[:-1]
        stem = Path(parts[-1]).stem
        if any(part in allowed for part in dirs) or stem in allowed:
            continue
        for start_line, _content, _masked, active, lines, masked_lines in ctx.iter_script_blocks(path, rel):
            for idx, masked_line in enumerate(masked_lines):
                if idx >= len(active) or not active[idx]:
                    continue
                orig_line = lines[idx] if idx < len(lines) else ""
                m = NETWORK_RE.search(masked_line)
                if not m:
                    continue
                if m.group(0).startswith("fetch") and re.match(r"(?:async\s+)?fetch\s*\([^)]*\)\s*\{", orig_line[m.start():]):
                    continue
                ctx.add(
                    "MINI-REQ-01",
                    rel_posix(path, ctx.root),
                    start_line + idx,
                    "页面/组件中直接发起网络请求；请统一走 api/ 请求封装（unibest 由 src/http/ 处理鉴权、超时和错误）",
                )


HTTP_RE = re.compile(r"(?<!\\)http://([^\s\"'<>`)]*)", re.I)
ALLOWED_HTTP_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "[::1]", "www.w3.org"}


def http_host_allowed(host):
    host = host.lower()
    if host in ALLOWED_HTTP_HOSTS:
        return True
    if host.startswith("10.") or host.startswith("192.168."):
        return True
    if host.startswith("172."):
        parts = host.split(".")
        if len(parts) >= 2 and parts[1].isdigit() and 16 <= int(parts[1]) <= 31:
            return True
    return False


def scan_http_lines(ctx, path, rel, start_line, content, active, mode):
    if mode == "js":
        masked = mask_js(content, keep_strings=True)
    elif mode == "css":
        masked = mask_css(content)
    else:
        masked = mask_html_comments(content)
    lines = masked.splitlines()
    for idx, line in enumerate(lines):
        if idx >= len(active) or not active[idx]:
            continue
        for m in HTTP_RE.finditer(line):
            rest = m.group(1)
            host = rest.split("/")[0].split(":")[0].strip()
            if http_host_allowed(host):
                continue
            ctx.add(
                "MINI-REQ-02",
                rel_posix(path, ctx.root),
                start_line + idx,
                "存在明文 http:// 地址；小程序正式环境要求 HTTPS，请改为 https:// 或集中配置",
            )
            break


def check_http_urls(ctx):
    ctx.mark_rule("MINI-REQ-02")
    for path, rel in ctx.iter_scan_files({".js", ".ts", ".vue", ".scss", ".css"}):
        text = ctx.read_source(path)
        if text is None:
            continue
        suffix = path.suffix.lower()
        if suffix == ".vue":
            for kind, start_line, content, _attrs in extract_vue_sections(text):
                lines = content.splitlines()
                active = conditional_active(lines, ctx.vue_major)
                if kind == "script":
                    scan_http_lines(ctx, path, rel, start_line, content, active, "js")
                elif kind == "style":
                    scan_http_lines(ctx, path, rel, start_line, content, active, "css")
                else:
                    scan_http_lines(ctx, path, rel, start_line, content, active, "html")
        elif suffix in (".js", ".ts"):
            lines = text.splitlines()
            active = conditional_active(lines, ctx.vue_major)
            scan_http_lines(ctx, path, rel, 1, text, active, "js")
        else:
            lines = text.splitlines()
            active = conditional_active(lines, ctx.vue_major)
            scan_http_lines(ctx, path, rel, 1, text, active, "css")


PEM_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
PRIVATE_KEY_RE = re.compile(r"(?<![\w.$])(?:privateKeys?|private_keys?)\b", re.I)
LONG_B64_RE = re.compile(r"['\"]([A-Za-z0-9+/=\s]{80,})['\"]")
APP_SECRET_RE = re.compile(r"\b(?:appSecret|app_secret)\b\s*[:=]\s*['\"]([A-Za-z0-9_-]{16,})['\"]")


def check_secrets(ctx):
    ctx.mark_rule("MINI-SEC-01")
    for path, rel in ctx.iter_scan_files({".js", ".ts", ".vue", ".json"}):
        if path.name in ("pages.json", "manifest.json", "package.json", "package-lock.json", "project.config.json"):
            continue
        text = ctx.read_source(path)
        if text is None:
            continue
        suffix = path.suffix.lower()
        blocks = []
        if suffix == ".vue":
            for kind, start_line, content, _attrs in extract_vue_sections(text):
                if kind == "script":
                    blocks.append((start_line, content))
        else:
            blocks.append((1, text))
        for start_line, content in blocks:
            masked = mask_js(content, keep_strings=True)
            masked_no_strings = mask_js(content, keep_strings=False)
            for m in PEM_RE.finditer(masked):
                ctx.add(
                    "MINI-SEC-01",
                    rel_posix(path, ctx.root),
                    start_line + line_of(masked, m.start()) - 1,
                    "疑似硬编码私钥材料；请移至服务端或安全配置注入，禁止进入小程序包",
                )
            for m in PRIVATE_KEY_RE.finditer(masked_no_strings):
                after = masked_no_strings[m.end(): m.end() + 40].lstrip()
                if not (after.startswith(":") or after.startswith("=")):
                    continue
                rest = after[1:].lstrip()
                if rest.startswith(("(", "function", "async", "[", "global.")):
                    continue
                window = masked[m.start(): m.start() + 4000]
                if LONG_B64_RE.search(window):
                    ctx.add(
                        "MINI-SEC-01",
                        rel_posix(path, ctx.root),
                        start_line + line_of(masked, m.start()) - 1,
                        "疑似硬编码私钥材料；请移至服务端或安全配置注入，禁止进入小程序包",
                    )
            for m in APP_SECRET_RE.finditer(masked):
                ctx.add(
                    "MINI-SEC-01",
                    rel_posix(path, ctx.root),
                    start_line + line_of(masked, m.start()) - 1,
                    "疑似硬编码 AppSecret；请移至服务端，禁止进入小程序包",
                )


def get_subpackage_roots(pages):
    subs_raw = pages.get("subPackages")
    if subs_raw is None:
        subs_raw = pages.get("subpackages")
    roots = []
    if isinstance(subs_raw, list):
        for sp in subs_raw:
            if isinstance(sp, dict) and isinstance(sp.get("root"), str):
                root_s = str(sp["root"]).strip().strip("/")
                if root_s:
                    roots.append((root_s, getattr(sp["root"], "line", getattr(sp, "line", 1))))
    return roots


def check_source_asset_size(ctx):
    ctx.mark_rule("MINI-RES-01")
    max_bytes = int(ctx.options.max_package_mb * 1024 * 1024)
    sub_roots = get_subpackage_roots(ctx.pages)
    main_bytes = 0
    sub_bytes = {root: 0 for root, _ in sub_roots}
    for dirpath, dirnames, filenames in os.walk(str(ctx.src_root), followlinks=False):
        dirnames[:] = sorted(
            d for d in dirnames if d not in VENDOR_DIRS and not os.path.islink(os.path.join(dirpath, d))
        )
        for name in filenames:
            path = Path(dirpath) / name
            if os.path.islink(path) or path.suffix.lower() not in ASSET_EXTS:
                continue
            if not is_within(path, ctx.root):
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            rel = rel_posix(path, ctx.src_root)
            hit = None
            for root_s, _ in sub_roots:
                if rel == root_s or rel.startswith(root_s + "/"):
                    hit = root_s
                    break
            if hit:
                sub_bytes[hit] += size
            else:
                main_bytes += size
    if main_bytes > max_bytes:
        ctx.add(
            "MINI-RES-01",
            ctx.pages_rel,
            getattr(ctx.pages, "line", 1),
            f"主包静态资源约 {main_bytes / 1048576:.2f} MB，超过单包 {ctx.options.max_package_mb:g}MB 上限（仅统计源码静态资源，未含 JS/CSS/组件库）；请压缩或移入分包/CDN",
        )
    for root_s, line in sub_roots:
        if sub_bytes.get(root_s, 0) > max_bytes:
            ctx.add(
                "MINI-RES-01",
                ctx.pages_rel,
                line,
                f"分包 {root_s} 静态资源约 {sub_bytes[root_s] / 1048576:.2f} MB，超过单包 {ctx.options.max_package_mb:g}MB 上限；请压缩或移出分包",
            )


BASE64_RE = re.compile(r"data:image/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=]+")


def check_inline_base64(ctx):
    ctx.mark_rule("MINI-RES-02")
    threshold = int(ctx.options.max_inline_base64_kb * 1024)
    for path, rel in ctx.iter_scan_files({".vue", ".js", ".ts", ".scss", ".css", ".json"}):
        if path.name in ("pages.json", "manifest.json", "package.json", "package-lock.json", "project.config.json"):
            continue
        text = ctx.read_source(path)
        if text is None:
            continue
        for m in BASE64_RE.finditer(text):
            if len(m.group(0)) <= threshold:
                continue
            ctx.add(
                "MINI-RES-02",
                rel_posix(path, ctx.root),
                line_of(text, m.start()),
                f"内联 base64 图片约 {len(m.group(0)) / 1024:.1f} KB，超过阈值 {ctx.options.max_inline_base64_kb:g} KB；请改为静态资源或 CDN URL",
            )


def check_dist_size(ctx):
    if not ctx.options.dist:
        ctx.manual_checks.append("MANUAL-11 构建产物包体大小未测量（未提供 --dist）；构建后使用 --dist <dist/build/mp-weixin> 复跑 MINI-RES-03。")
        return
    ctx.mark_rule("MINI-RES-03")
    dist = ctx.options.dist_path
    if not dist.is_dir():
        raise GateError("--dist 目录不存在")
    app_json = dist / "app.json"
    if not app_json.is_file():
        raise GateError("--dist 目录缺少 app.json（应指向 mp-weixin 构建产物目录）")
    app = load_jsonc(app_json, rel_posix(app_json, ctx.root))
    if not isinstance(app, dict):
        raise GateError("--dist app.json 顶层必须是对象")
    sub_roots = get_subpackage_roots(app)
    max_bytes = int(ctx.options.max_package_mb * 1024 * 1024)
    main_bytes = 0
    sub_bytes = {root: 0 for root, _ in sub_roots}
    for dirpath, dirnames, filenames in os.walk(str(dist), followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not os.path.islink(os.path.join(dirpath, d)))
        for name in filenames:
            path = Path(dirpath) / name
            if os.path.islink(path) or not is_within(path, ctx.root):
                continue
            if rel_posix(path, dist) in ("project.config.json", "project.private.config.json"):
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            rel = rel_posix(path, dist)
            hit = None
            for root_s, _ in sub_roots:
                if rel == root_s or rel.startswith(root_s + "/"):
                    hit = root_s
                    break
            if hit:
                sub_bytes[hit] += size
            else:
                main_bytes += size
    app_rel = rel_posix(app_json, ctx.root)
    if main_bytes > max_bytes:
        ctx.add(
            "MINI-RES-03",
            app_rel,
            1,
            f"构建产物主包约 {main_bytes / 1048576:.2f} MB，超过单包 {ctx.options.max_package_mb:g}MB 上限；请压缩资源、拆分分包或减少全局组件/插件",
        )
    for root_s, line in sub_roots:
        if sub_bytes.get(root_s, 0) > max_bytes:
            ctx.add(
                "MINI-RES-03",
                app_rel,
                line,
                f"构建产物分包 {root_s} 约 {sub_bytes[root_s] / 1048576:.2f} MB，超过单包 {ctx.options.max_package_mb:g}MB 上限",
            )


def check_v_for_key(ctx):
    ctx.mark_rule("MINI-VUE-01")
    for path, rel in ctx.iter_scan_files({".vue"}):
        text = ctx.read_source(path)
        if text is None:
            continue
        template = extract_template(text)
        if template is None:
            continue
        content, start_line = template
        lines = content.splitlines()
        active = conditional_active(lines, ctx.vue_major)
        masked = mask_html_comments(content)
        masked_lines = masked.splitlines()
        adjusted = []
        for idx, line in enumerate(masked_lines):
            adjusted.append(line if idx < len(active) and active[idx] else " " * len(line))
        scan_text = "\n".join(adjusted)
        i = 0
        n = len(scan_text)
        while i < n:
            if scan_text[i] == "<" and i + 1 < n and scan_text[i + 1].isalpha():
                j = i + 1
                quote = None
                while j < n:
                    ch = scan_text[j]
                    if quote:
                        if ch == quote:
                            quote = None
                    else:
                        if ch in ('"', "'"):
                            quote = ch
                        elif ch == ">":
                            break
                    j += 1
                if j >= n:
                    break
                tag = scan_text[i:j + 1]
                tag_name_m = re.match(r"<\s*([A-Za-z][\w-]*)", tag)
                tag_name = tag_name_m.group(1).lower() if tag_name_m else ""
                if tag_name not in ("template", "block"):
                    attrs = parse_tag_attrs(tag)
                    if "v-for" in attrs:
                        has_key = any(a in (":key", "v-bind:key", "key") for a in attrs)
                        if not has_key:
                            tag_line = start_line + scan_text.count("\n", 0, i)
                            ctx.add(
                                "MINI-VUE-01",
                                rel_posix(path, ctx.root),
                                tag_line,
                                "v-for 列表缺少 :key；请使用稳定唯一键值（避免使用 index 作为 key）",
                            )
                i = j + 1
            else:
                i += 1


def detect_vue_major(root, src_root, manifest):
    candidates = [root / "package.json", src_root / "package.json"]
    for pkg_path in candidates:
        if not pkg_path.is_file():
            continue
        try:
            data = json.loads(read_text(pkg_path, strict=True))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        for section in ("dependencies", "devDependencies"):
            deps = data.get(section)
            if isinstance(deps, dict):
                ver = deps.get("vue")
                if isinstance(ver, str):
                    m = re.search(r"(\d+)", ver)
                    if m and m.group(1) in ("2", "3"):
                        return m.group(1)
    if isinstance(manifest, dict):
        ver = manifest.get("vueVersion")
        if isinstance(ver, str) and ver.strip() in ("2", "3"):
            return ver.strip()
    return "unknown"


def detect_mp_weixin_target(root, src_root, manifest):
    if isinstance(manifest, dict) and isinstance(manifest.get("mp-weixin"), dict):
        return True
    for pkg_path in (root / "package.json", src_root / "package.json"):
        if pkg_path.is_file():
            try:
                data = json.loads(read_text(pkg_path, strict=True))
            except Exception:
                continue
            if isinstance(data, dict) and isinstance(data.get("scripts"), dict):
                for value in data["scripts"].values():
                    if isinstance(value, str) and "mp-weixin" in value:
                        return True
    if (root / "project.config.json").is_file() or (src_root / "project.config.json").is_file():
        return True
    return False


def unibest_layout(root):
    if not all((root / name).is_file() for name in ("pages.config.ts", "manifest.config.ts", "package.json")):
        return False
    try:
        package = json.loads(read_text(root / "package.json", strict=True))
    except (GateError, ValueError, OSError):
        return False
    if not isinstance(package, dict):
        return False
    deps = set()
    for key in ("dependencies", "devDependencies"):
        if isinstance(package.get(key), dict):
            deps.update(package[key])
    return "@dcloudio/uni-app" in deps and (
        package.get("name") == "unibest" or "@uni-helper/vite-plugin-uni-pages" in deps
    )


def detect_layout(root, src_arg, unibest):
    if src_arg:
        src = Path(src_arg)
        if not src.is_absolute():
            src = root / src
        src = Path(os.path.normpath(str(src)))
        if not is_within(src, root):
            raise GateError("--src 必须位于 --root 内")
        if not src.is_dir():
            raise GateError("--src 目录不存在")
        if src == root / "src" and unibest and not any((src / n).exists() for n in ("pages.json", "manifest.json")):
            return src, "generated"
        if not (src / "pages.json").is_file():
            raise GateError("--src 目录缺少 pages.json")
        if not (src / "manifest.json").is_file():
            raise GateError("--src 目录缺少 manifest.json")
        return src, "explicit"

    src_candidate = root / "src"
    if (src_candidate / "pages.json").is_file() or (src_candidate / "manifest.json").is_file():
        if not (src_candidate / "pages.json").is_file():
            raise GateError("src 目录缺少 pages.json")
        if not (src_candidate / "manifest.json").is_file():
            raise GateError("src 目录缺少 manifest.json")
        return src_candidate, "src"

    if (root / "pages.json").is_file() or (root / "manifest.json").is_file():
        if not (root / "pages.json").is_file():
            raise GateError("缺少 pages.json")
        if not (root / "manifest.json").is_file():
            raise GateError("缺少 manifest.json")
        return root, "root"

    if unibest and src_candidate.is_dir():
        return src_candidate, "generated"
    if (root / "app.json").is_file() or (root / "app.js").is_file():
        raise NotApplicable("检测到微信原生小程序（app.json/app.js），本 profile 仅适配 uni-app（Vue 2/3）mp-weixin 工程")
    if (root / "project.config.json").is_file():
        raise NotApplicable("检测到 project.config.json 但缺少 pages.json/manifest.json，可能是微信原生或其他小程序栈；本 profile 仅适配 uni-app mp-weixin")
    raise NotApplicable("未识别到 uni-app 小程序工程（缺少 pages.json 与 manifest.json）")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="check.py",
        description="miniapp profile gate for uni-app (Vue 2/3) projects targeting WeChat Mini Program (mp-weixin).",
    )
    parser.add_argument("--root", required=True, help="uni-app 项目根目录（unibest 的配置源或常规 pages.json 所在工程）")
    parser.add_argument("--json", action="store_true", help="仅向 stdout 输出 JSON 对象")
    parser.add_argument("--src", default=None, help="可选：源码根目录（相对 --root 或位于 --root 内），默认自动识别 src/ 或根目录")
    parser.add_argument("--dist", default=None, help="可选：已构建的 mp-weixin 产物目录（相对 --root 或位于 --root 内），用于 MINI-RES-03 包体检查")
    parser.add_argument("--max-package-mb", type=float, default=2.0, help="单包体积上限 MB（默认 2.0，微信官方限制）")
    parser.add_argument("--max-inline-base64-kb", type=float, default=10.0, help="内联 base64 图片阈值 KB（默认 10，对齐微信性能诊断标准）")
    parser.add_argument(
        "--allow-network-dirs",
        default="utils,api,store",
        help="允许直接发起网络请求的目录名（逗号分隔，默认 utils,api,store）",
    )
    return parser


def make_result(status, checked, findings, errors=None, warnings=None, manual_checks=None, rules_run=None, files_scanned=0, stack=None):
    return {
        "profile": PROFILE,
        "version": VERSION,
        "status": status,
        "checked": int(checked),
        "findings": findings or [],
        "errors": errors or [],
        "warnings": warnings or [],
        "manual_checks": manual_checks or [],
        "rules_run": rules_run or [],
        "files_scanned": int(files_scanned),
        "stack": stack or {},
    }


def emit(result, as_json):
    if as_json:
        sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        return
    status = result["status"]
    if status == "error":
        print(f"[miniapp] 错误：{'; '.join(result.get('errors') or ['未知错误'])}")
        return
    if status == "not_applicable":
        print(f"[miniapp] 不适用：{'; '.join(result.get('errors') or ['未识别到适配目标'])}")
        return
    findings = result.get("findings") or []
    print(f"[miniapp] status={status} checked={result['checked']} findings={len(findings)} files_scanned={result['files_scanned']}")
    stack = result.get("stack") or {}
    if stack:
        print(f"[miniapp] stack={stack.get('framework')} target={stack.get('target')} vue={stack.get('vue')} source_root={stack.get('source_root')}")
    for item in findings:
        print(f"{item['path']}:{item['line']} [{item['rule']}] {item['message']}")
    if result.get("manual_checks"):
        print("[miniapp] 人工/实测项（不计入 findings）：")
        for item in result["manual_checks"]:
            print(f"  - {item}")


def run(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    root = Path(args.root)
    if not root.exists() or not root.is_dir():
        raise GateError("--root 不存在或不是目录")
    root = Path(os.path.realpath(str(root)))

    unibest = unibest_layout(root)
    src_root, layout = detect_layout(root, args.src, unibest)
    if not is_within(src_root, root):
        raise GateError("源码目录必须位于 --root 内")

    pages_path = src_root / "pages.json"
    manifest_path = src_root / "manifest.json"
    pending_config = layout == "generated"
    pages = {} if pending_config else load_jsonc(pages_path, rel_posix(pages_path, root))
    manifest = {} if pending_config else load_jsonc(manifest_path, rel_posix(manifest_path, root))
    if not isinstance(manifest, dict):
        raise GateError("manifest.json 顶层必须是对象")

    if not detect_mp_weixin_target(root, src_root, manifest):
        raise NotApplicable("未检测到 mp-weixin 目标配置（manifest.json 缺少 mp-weixin 且 package.json 无 mp-weixin 脚本）")

    project_config = {}
    pc_path = None
    for candidate in (root / "project.config.json", src_root / "project.config.json"):
        if candidate.is_file():
            pc_path = candidate
            try:
                project_config = JsoncParser(read_text(candidate, strict=True), rel_posix(candidate, root)).parse()
            except Exception:
                project_config = {}
            break

    vue_major = detect_vue_major(root, src_root, manifest)

    dist_path = None
    if args.dist:
        dist_path = Path(args.dist)
        if not dist_path.is_absolute():
            dist_path = root / dist_path
        dist_path = Path(os.path.normpath(str(dist_path)))
        if not is_within(dist_path, root):
            raise GateError("--dist 必须位于 --root 内")

    if args.max_package_mb <= 0:
        raise GateError("--max-package-mb 必须大于 0")
    if args.max_inline_base64_kb <= 0:
        raise GateError("--max-inline-base64-kb 必须大于 0")
    allow_dirs = [x.strip() for x in args.allow_network_dirs.split(",") if x.strip()]
    args.allow_network_dirs = allow_dirs
    args.dist_path = dist_path

    ctx = Context(root, src_root, pages_path, manifest_path, pages, manifest, project_config, vue_major, args)
    ctx.stack = {
        "framework": "uni-app",
        "target": "mp-weixin",
        "vue": vue_major,
        "source_root": rel_posix(src_root, root) if src_root != root else ".",
        "layout": layout,
    }

    if src_root == root / "src" and unibest:
        ctx.stack["scaffold"] = "unibest"
        ctx.stack["config_source"] = "typescript"
    if pending_config:
        ctx.mark_rule("MINI-GEN-01")
        ctx.add("MINI-GEN-01", "pages.config.ts", 1,
                "缺少 src/pages.json、src/manifest.json；授权构建 mp-weixin 后重跑。路由、配置、隐私与分包资源尚未验证。")
    else:
        check_routes(ctx)
        check_config(ctx)
        check_privacy(ctx)
    check_dom_bom(ctx)
    check_dynamic_code(ctx)
    check_request_boundary(ctx)
    check_http_urls(ctx)
    check_secrets(ctx)
    if not pending_config:
        check_source_asset_size(ctx)
    check_inline_base64(ctx)
    check_dist_size(ctx)
    check_v_for_key(ctx)

    findings = sorted(ctx.findings, key=lambda x: (x["path"], x["line"], x["rule"], x["message"]))
    status = "fail" if findings else "pass"
    checked = len(ctx.rules_run)
    if status == "pass" and checked == 0:
        raise GateError("没有执行任何规则检查")
    result = make_result(
        status=status,
        checked=checked,
        findings=findings,
        warnings=ctx.warnings,
        manual_checks=ctx.manual_checks,
        rules_run=ctx.rules_run,
        files_scanned=ctx.files_scanned,
        stack=ctx.stack,
    )
    emit(result, args.json)
    return EXIT_FINDINGS if findings else EXIT_PASS


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    as_json = False
    if argv is None:
        argv = sys.argv[1:]
    as_json = "--json" in argv
    try:
        return run(argv)
    except NotApplicable as exc:
        result = make_result("not_applicable", 0, [], errors=[str(exc)])
        emit(result, as_json)
        return EXIT_NOT_APPLICABLE
    except GateError as exc:
        result = make_result("error", 0, [], errors=[str(exc)])
        emit(result, as_json)
        return EXIT_ERROR
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else EXIT_ERROR
        if code == 0:
            return 0
        if as_json:
            result = make_result("error", 0, [], errors=["命令行参数错误"])
            emit(result, True)
        return EXIT_ERROR
    except Exception as exc:
        result = make_result("error", 0, [], errors=[f"内部错误：{type(exc).__name__}"])
        emit(result, as_json)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
