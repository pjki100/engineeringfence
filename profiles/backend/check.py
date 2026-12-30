#!/usr/bin/env python3
"""Backend MVC / Mapper SQL / database design static gate (profile=backend).

Standard library only. Read-only: never executes scanned files, never connects
to a database, never follows symlinks outside --root.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional
from xml.parsers import expat

PROFILE = "backend"

SKIP_DIRS = {
    ".git", ".svn", ".hg", ".idea", ".vscode", ".gradle", ".mvn",
    "target", "build", "out", "bin", "obj", "node_modules", "dist",
    "coverage", "__pycache__", "vendor", "generated-sources",
    "generated-test-sources", ".next", ".nuxt", ".cache",
}

JAVA_MODIFIERS = {
    "public", "protected", "private", "static", "final", "abstract",
    "synchronized", "native", "default", "strictfp", "transient",
    "volatile", "sealed", "non-sealed",
}

VALIDATION_ANNOTATIONS = {
    "NotNull", "NotBlank", "NotEmpty", "Size", "Pattern", "Email",
    "Min", "Max", "DecimalMin", "DecimalMax", "Digits", "Positive",
    "PositiveOrZero", "Negative", "NegativeOrZero", "AssertTrue",
    "AssertFalse", "Future", "FutureOrPresent", "Past", "PastOrPresent",
    "Range", "Length", "Valid", "Xss",
}

DATA_ACCESS_TYPES = {
    "JdbcTemplate", "NamedParameterJdbcTemplate", "JdbcOperations",
    "SqlSessionTemplate", "SqlSession", "LambdaQueryWrapper",
    "QueryWrapper", "LambdaUpdateWrapper", "UpdateWrapper", "Wrappers",
    "QueryBuilder", "LambdaQueryChainWrapper", "LambdaCrudChainWrapper",
    "MPJLambdaWrapper", "MPJQueryWrapper", "MPJBaseMapper",
}

AUTH_ANNOTATIONS = {
    "SaCheckPermission", "SaCheckRole", "SaCheckLogin", "SaIgnore",
    "SaCheckSafe", "SaCheckDisable", "SaCheckOr",
}

ALLOWED_RETURN_TYPES = {
    "R", "AjaxResult", "Result", "TableDataInfo", "PageResult",
    "PageInfo", "ResponseEntity", "SseEmitter", "ModelAndView",
    "StreamingResponseBody", "void", "Void", "byte", "Mono", "Flux",
    "String",
}

SQL_ANNOTATIONS = {
    "Select", "Update", "Insert", "Delete",
    "SelectProvider", "UpdateProvider", "InsertProvider", "DeleteProvider",
}
SQL_PROVIDER_ANNOTATIONS = {
    "SelectProvider", "UpdateProvider", "InsertProvider", "DeleteProvider",
}

BUILTIN_MAPPER_METHODS = {
    "insert", "delete", "deleteById", "deleteByIds", "deleteByMap",
    "deleteBatchIds", "update", "updateById", "selectById", "selectByIds",
    "selectBatchIds", "selectByMap", "selectOne", "selectCount", "selectList",
    "selectMaps", "selectObjs", "selectPage", "selectMapsPage",
    "selectVoById", "selectVoByIds", "selectVoByMap", "selectVoOne",
    "selectVoList", "selectVoPage", "selectVoMaps", "selectVoObjs",
    "insertBatch", "insertOrUpdateBatch", "updateBatchById",
    "selectJoinList", "selectJoinPage", "selectJoinMaps", "selectJoinMapsPage",
    "exists", "lambdaQuery", "lambdaUpdate",
}

SERVICE_UNQUALIFIED_WRITE_METHODS = {
    "save", "saveBatch", "saveOrUpdate", "saveOrUpdateBatch", "update",
    "updateById", "updateBatchById", "remove", "removeById", "removeByIds",
    "removeByMap",
}

WRAPPER_CONSTRUCTORS = {
    "QueryWrapper", "LambdaQueryWrapper", "UpdateWrapper", "LambdaUpdateWrapper",
}

WRAPPER_CONDITION_METHODS = {
    "eq", "ne", "gt", "ge", "lt", "le", "between", "notBetween",
    "like", "notLike", "likeLeft", "likeRight", "notLikeLeft", "notLikeRight",
    "isNull", "isNotNull", "in", "notIn", "inSql", "notInSql",
    "exists", "notExists", "apply", "eqSql", "gtSql", "geSql", "ltSql",
    "leSql", "neSql", "allEq",
}

SQL_XML_ALLOWLIST = {
    "ew.customSqlSegment", "ew.sqlSegment", "ew.getCustomSqlSegment",
    "ew.sqlSelect", "ew.sqlSet",
}

WRITE_SPECIFIC_METHODS = {
    "insertBatch", "insertOrUpdateBatch", "updateById", "updateBatchById",
    "deleteById", "deleteBatchIds", "saveBatch", "saveOrUpdate",
    "saveOrUpdateBatch", "removeById", "removeByIds", "removeByMap",
    "insertSelective", "updateByPrimaryKey", "updateByPrimaryKeySelective",
    "deleteByPrimaryKey",
}
WRITE_GENERIC_METHODS = {"insert", "update", "delete", "save", "remove"}
WRITE_RECEIVER_HINTS = (
    "mapper", "Mapper", "dao", "Dao", "repository", "Repository",
    "baseMapper", "this", "super", "service", "Service",
    "wrapper", "Wrapper", "updateWrapper", "UpdateWrapper",
)

AUDIT_FIELDS = ["create_dept", "create_by", "create_time", "update_by", "update_time"]

MONEY_WORDS = {
    "amount", "money", "price", "fee", "balance", "cost", "salary",
    "refund", "pay", "payment", "discount", "commission", "deposit",
    "receivable", "payable",
}
MONEY_EXCLUDE_SUFFIXES = (
    "_type", "_status", "_time", "_date", "_no", "_sn", "_id", "_name",
    "_code", "_flag", "_count", "_num", "_qty", "_quantity", "_days",
    "_way", "_method", "_channel", "_mode", "_rate", "_ratio", "_desc",
)

MULTI_OPS = (
    ">>>=", "<<=", ">>=", "...", "->", "::", "==", "!=", "<=", ">=",
    "&&", "||", "++", "--", "+=", "-=", "*=", "/=", "%=", "&=", "|=",
    "^=", "<<", ">>", ">>>",
)

SQL_STRING_RE = re.compile(
    r"""(?ix)
    (?:^|[\s;(])
    (?:
        select\s+.+?\s+from\s+[`"]?[A-Za-z_][\w.]*[`"]?
      | insert\s+into\s+[`"]?[A-Za-z_][\w.]*[`"]?
      | update\s+[`"]?[A-Za-z_][\w.]*[`"]?\s+set\s+
      | delete\s+from\s+(?:[`"][^`"]+[`"]|[A-Za-z_]\w*_[A-Za-z0-9_]*)(?:\s+where\b)?
      | replace\s+into\s+[`"]?[A-Za-z_][\w.]*[`"]?
      | truncate\s+table\s+[`"]?[A-Za-z_][\w.]*[`"]?
      | create\s+(?:temporary\s+)?table\s+[`"]?[A-Za-z_][\w.]*[`"]?
      | alter\s+table\s+[`"]?[A-Za-z_][\w.]*[`"]?
      | drop\s+(?:temporary\s+)?table\s+[`"]?[A-Za-z_][\w.]*[`"]?
    )
    """
)

SQL_ISH_RE = re.compile(
    r"(?i)(?:`|'|\bselect\b|\bwhere\b|\band\b|\bor\b|\blike\b|\bin\s*\(|"
    r"\bfind_in_set\b|\bdate_format\b|\bifnull\b|\bconcat\b|"
    r"\bjson_extract\b|\bexists\b|\bcase\b|\bwhen\b|=|\s%[sd]\b)"
)

PERMISSION_CODE_RE = re.compile(r"^[A-Za-z0-9_*-]+(?::[A-Za-z0-9_*-]+){2}$")

SELECT_STAR_RE = re.compile(
    r"(?is)\bselect\s+(?:distinct\s+)?(?:[`\"]?[A-Za-z_]\w*[`\"]?\s*\.\s*)?\*"
)

SQL_INTERP_RE = re.compile(r"\$\{([^}]*)\}")

XML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)


class GateError(Exception):
    """Configuration or parse error (exit code 2)."""


@dataclass
class Finding:
    rule: str
    path: str
    line: int
    message: str

    def to_dict(self) -> dict:
        return {
            "rule": self.rule,
            "path": self.path,
            "line": int(self.line),
            "message": self.message,
        }


@dataclass
class Tok:
    kind: str
    value: str
    line: int
    pos: int


@dataclass
class Annotation:
    name: str
    simple: str
    args: list[Tok]
    line: int


@dataclass
class JavaField:
    name: str
    type: str
    annotations: list[Annotation]
    modifiers: set[str]
    line: int


@dataclass
class JavaParam:
    name: str
    type: str
    annotations: list[Annotation]
    line: int


@dataclass
class JavaMethod:
    name: str
    return_type: str
    params: list[JavaParam]
    annotations: list[Annotation]
    modifiers: set[str]
    line: int
    body: Optional[list[Tok]]
    is_constructor: bool


@dataclass
class JavaClass:
    name: str
    kind: str
    package: str
    imports: list[tuple[str, int]]
    annotations: list[Annotation]
    extends: list[str]
    implements: list[str]
    fields: list[JavaField]
    methods: list[JavaMethod]
    line: int
    path: str
    body_tokens: list[Tok]


@dataclass
class JavaFile:
    path: str
    package: str
    imports: list[tuple[str, int]]
    classes: list[JavaClass]
    ann_indices: set[int]
    tokens: list[Tok]


@dataclass
class XmlNode:
    tag: str
    attrs: dict[str, str]
    line: int
    children: list["XmlNode"] = field(default_factory=list)
    text_parts: list[str] = field(default_factory=list)

    def text(self) -> str:
        parts = list(self.text_parts)
        for child in self.children:
            parts.append(child.text())
        return "".join(parts)


@dataclass
class SqlColumn:
    name: str
    type_base: str
    type_args: str
    raw: str
    line: int
    has_comment: bool
    has_default: bool
    default_value: Optional[str]
    not_null: bool
    primary_key: bool
    auto_increment: bool


@dataclass
class SqlTable:
    name: str
    line: int
    columns: list[SqlColumn]
    pk_columns: list[str]
    table_comment: Optional[str]
    charset: Optional[str]
    engine: Optional[str]
    ctas: bool
    like: bool
    index_refs: list[tuple[str, int]] = field(default_factory=list)


@dataclass
class SqlStatement:
    kind: str
    text: str
    line: int


# ---------------------------------------------------------------------------
# Java tokenizer / lightweight parser
# ---------------------------------------------------------------------------


def tokenize_java(text: str) -> list[Tok]:
    toks: list[Tok] = []
    i = 0
    n = len(text)
    line = 1
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
            continue
        if c in " \t\r\f\v":
            i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] == "\n":
                    line += 1
                i += 1
            i += 2
            continue
        if c == '"':
            start_line = line
            if text.startswith('"""', i):
                i += 3
                buf: list[str] = []
                while i < n and not text.startswith('"""', i):
                    if text[i] == "\\" and i + 1 < n:
                        buf.append(text[i])
                        buf.append(text[i + 1])
                        if text[i + 1] == "\n":
                            line += 1
                        i += 2
                        continue
                    if text[i] == "\n":
                        line += 1
                    buf.append(text[i])
                    i += 1
                i += 3
                toks.append(Tok("str", "".join(buf), start_line, i))
                continue
            i += 1
            buf = []
            while i < n:
                ch = text[i]
                if ch == "\\" and i + 1 < n:
                    buf.append(ch)
                    buf.append(text[i + 1])
                    if text[i + 1] == "\n":
                        line += 1
                    i += 2
                    continue
                if ch == '"':
                    i += 1
                    break
                if ch == "\n":
                    line += 1
                buf.append(ch)
                i += 1
            toks.append(Tok("str", "".join(buf), start_line, i))
            continue
        if c == "'":
            start_line = line
            i += 1
            buf = []
            while i < n:
                ch = text[i]
                if ch == "\\" and i + 1 < n:
                    buf.append(ch)
                    buf.append(text[i + 1])
                    i += 2
                    continue
                if ch == "'":
                    i += 1
                    break
                if ch == "\n":
                    line += 1
                buf.append(ch)
                i += 1
            toks.append(Tok("char", "".join(buf), start_line, i))
            continue
        if c.isalpha() or c in "_$" or ord(c) > 127:
            start = i
            start_line = line
            i += 1
            while i < n and (text[i].isalnum() or text[i] in "_$" or ord(text[i]) > 127):
                i += 1
            toks.append(Tok("id", text[start:i], start_line, start))
            continue
        if c.isdigit():
            start = i
            start_line = line
            i += 1
            while i < n and (text[i].isalnum() or text[i] in "._"):
                i += 1
            toks.append(Tok("num", text[start:i], start_line, start))
            continue
        matched = None
        for op in MULTI_OPS:
            if text.startswith(op, i):
                matched = op
                break
        if matched:
            toks.append(Tok("op", matched, line, i))
            i += len(matched)
            continue
        toks.append(Tok("op", c, line, i))
        i += 1
    return toks


class JavaParser:
    def __init__(self, toks: list[Tok], path: str):
        self.toks = toks
        self.path = path
        self.ann_indices: set[int] = set()

    def _match(self, i: int, open_ch: str, close_ch: str) -> int:
        toks = self.toks
        depth = 0
        j = i
        while j < len(toks):
            if toks[j].kind == "op":
                if toks[j].value == open_ch:
                    depth += 1
                elif toks[j].value == close_ch:
                    depth -= 1
                    if depth == 0:
                        return j
            j += 1
        raise ValueError(f"unbalanced {open_ch}{close_ch}")

    def parse_annotation(self, i: int) -> tuple[Annotation, int]:
        toks = self.toks
        n = len(toks)
        line = toks[i].line
        i += 1
        if i >= n or toks[i].kind != "id":
            return Annotation("", "", [], line), i
        name = toks[i].value
        i += 1
        while i + 1 < n and toks[i].value == "." and toks[i + 1].kind == "id":
            name += "." + toks[i + 1].value
            i += 2
        args: list[Tok] = []
        if i < n and toks[i].value == "(":
            close = self._match(i, "(", ")")
            args = toks[i + 1:close]
            for k in range(i + 1, close):
                self.ann_indices.add(k)
            i = close + 1
        return Annotation(name, name.split(".")[-1], args, line), i

    def _skip_type_decl(self, i: int) -> int:
        toks = self.toks
        n = len(toks)
        while i < n and toks[i].value != "{":
            i += 1
        if i >= n:
            return n
        close = self._match(i, "{", "}")
        return close + 1

    def parse_type_decl(
        self, i: int, annotations: list[Annotation], package: str,
        imports: list[tuple[str, int]],
    ) -> tuple[JavaClass, int]:
        toks = self.toks
        n = len(toks)
        kind = toks[i].value
        line = toks[i].line
        i += 1
        if i >= n or toks[i].kind != "id":
            raise ValueError("missing type name")
        name = toks[i].value
        i += 1
        if kind == "record" and i < n and toks[i].value == "(":
            i = self._match(i, "(", ")") + 1
        extends: list[str] = []
        implements: list[str] = []
        mode = None
        while i < n and toks[i].value != "{":
            t = toks[i]
            if t.kind == "id" and t.value == "extends":
                mode = "extends"
                i += 1
                continue
            if t.kind == "id" and t.value == "implements":
                mode = "implements"
                i += 1
                continue
            if t.kind == "id" and mode == "extends":
                extends.append(t.value)
            elif t.kind == "id" and mode == "implements":
                implements.append(t.value)
            i += 1
        if i >= n:
            raise ValueError("missing type body")
        close = self._match(i, "{", "}")
        body_start = i + 1
        body_end = close
        fields, methods = self.parse_class_body(body_start, body_end, name)
        cls = JavaClass(
            name=name,
            kind=kind,
            package=package,
            imports=imports,
            annotations=annotations,
            extends=extends,
            implements=implements,
            fields=fields,
            methods=methods,
            line=line,
            path=self.path,
            body_tokens=toks[body_start:body_end],
        )
        return cls, close + 1

    def _split_top_level(self, start: int, end: int, sep: str = ",") -> list[tuple[int, int]]:
        toks = self.toks
        parts: list[tuple[int, int]] = []
        seg_start = start
        paren = bracket = brace = angle = 0
        i = start
        while i < end:
            t = toks[i]
            if t.kind == "op":
                v = t.value
                if v == "(":
                    paren += 1
                elif v == ")":
                    paren = max(0, paren - 1)
                elif v == "[":
                    bracket += 1
                elif v == "]":
                    bracket = max(0, bracket - 1)
                elif v == "{":
                    brace += 1
                elif v == "}":
                    brace = max(0, brace - 1)
                elif v == "<":
                    angle += 1
                elif v == ">":
                    angle = max(0, angle - 1)
                elif v == ">>":
                    angle = max(0, angle - 2)
                elif v == ">>>":
                    angle = max(0, angle - 3)
                elif v == sep and paren == 0 and bracket == 0 and brace == 0 and angle == 0:
                    parts.append((seg_start, i))
                    seg_start = i + 1
            i += 1
        if seg_start < end:
            parts.append((seg_start, end))
        return parts

    def parse_params(self, start: int, end: int) -> list[JavaParam]:
        toks = self.toks
        params: list[JavaParam] = []
        for s, e in self._split_top_level(start, end, ","):
            if s >= e:
                continue
            p = s
            anns: list[Annotation] = []
            while p < e and toks[p].kind == "op" and toks[p].value == "@":
                ann, p = self.parse_annotation(p)
                anns.append(ann)
            while p < e and toks[p].kind == "id" and toks[p].value in ("final",):
                p += 1
            if p >= e:
                continue
            line = toks[s].line
            name_idx = None
            for k in range(e - 1, p - 1, -1):
                if toks[k].kind == "id":
                    name_idx = k
                    break
            if name_idx is None:
                continue
            name = toks[name_idx].value
            type_str = "".join(t.value for t in toks[p:name_idx]).strip()
            params.append(JavaParam(name=name, type=type_str, annotations=anns, line=line))
        return params

    def _extract_return_type(self, start: int, end: int) -> str:
        toks = self.toks
        i = start
        # strip leading generic method type parameters <...>
        if i < end and toks[i].value == "<":
            depth = 0
            while i < end:
                if toks[i].value == "<":
                    depth += 1
                elif toks[i].value == ">":
                    depth -= 1
                elif toks[i].value == ">>":
                    depth -= 2
                elif toks[i].value == ">>>":
                    depth -= 3
                i += 1
                if depth <= 0:
                    break
        return "".join(t.value for t in toks[i:end]).strip()

    def parse_class_body(self, start: int, end: int, class_name: str) -> tuple[list[JavaField], list[JavaMethod]]:
        toks = self.toks
        fields: list[JavaField] = []
        methods: list[JavaMethod] = []
        j = start
        while j < end:
            anns: list[Annotation] = []
            while j < end and toks[j].kind == "op" and toks[j].value == "@":
                if j + 1 < end and toks[j + 1].kind == "id" and toks[j + 1].value == "interface":
                    j = self._skip_type_decl(j + 1)
                    anns = []
                    break
                ann, j = self.parse_annotation(j)
                anns.append(ann)
            if j >= end:
                break
            mods: set[str] = set()
            while j < end and toks[j].kind == "id" and toks[j].value in JAVA_MODIFIERS:
                mods.add(toks[j].value)
                j += 1
            if j >= end:
                break
            if toks[j].kind == "op" and toks[j].value == ";":
                j += 1
                continue
            if toks[j].kind == "op" and toks[j].value == "{":
                j = self._match(j, "{", "}") + 1
                continue
            if toks[j].kind == "id" and toks[j].value in ("class", "interface", "enum", "record"):
                _, j = self.parse_type_decl(j, anns, "", [])
                continue
            decl_start = j
            k = j
            paren = bracket = brace = 0
            stop = None
            while k < end:
                t = toks[k]
                if t.kind == "op":
                    v = t.value
                    if v == "(" and paren == 0 and bracket == 0 and brace == 0:
                        stop = "method"
                        break
                    if v == "=" and paren == 0 and bracket == 0 and brace == 0:
                        stop = "field"
                        break
                    if v == ";" and paren == 0 and bracket == 0 and brace == 0:
                        stop = "field"
                        break
                    if v == "{" and paren == 0 and bracket == 0 and brace == 0:
                        stop = "brace"
                        break
                    if v == "(":
                        paren += 1
                    elif v == ")":
                        paren = max(0, paren - 1)
                    elif v == "[":
                        bracket += 1
                    elif v == "]":
                        bracket = max(0, bracket - 1)
                    elif v == "{":
                        brace += 1
                    elif v == "}":
                        brace = max(0, brace - 1)
                k += 1
            if stop == "method":
                open_paren = k
                close_paren = self._match(open_paren, "(", ")")
                name_idx = None
                for q in range(open_paren - 1, decl_start - 1, -1):
                    if toks[q].kind == "id":
                        name_idx = q
                        break
                if name_idx is None:
                    j = close_paren + 1
                    continue
                mname = toks[name_idx].value
                is_ctor = (mname == class_name)
                rtype = "" if is_ctor else self._extract_return_type(decl_start, name_idx)
                params = self.parse_params(open_paren + 1, close_paren)
                m = close_paren + 1
                body: Optional[list[Tok]] = None
                while m < end:
                    if toks[m].kind == "op" and toks[m].value == "{":
                        bclose = self._match(m, "{", "}")
                        body = toks[m + 1:bclose]
                        m = bclose + 1
                        break
                    if toks[m].kind == "op" and toks[m].value == ";":
                        m += 1
                        break
                    m += 1
                methods.append(JavaMethod(
                    name=mname, return_type=rtype, params=params,
                    annotations=anns, modifiers=mods, line=toks[decl_start].line,
                    body=body, is_constructor=is_ctor,
                ))
                j = m
                continue
            if stop == "brace":
                j = self._match(k, "{", "}") + 1
                continue
            # field declaration (stop == "field" or end)
            decl_end = k
            if k < end and toks[k].kind == "op" and toks[k].value == "=":
                q = k + 1
                paren = bracket = brace = 0
                while q < end:
                    t = toks[q]
                    if t.kind == "op":
                        v = t.value
                        if v == "(":
                            paren += 1
                        elif v == ")":
                            paren = max(0, paren - 1)
                        elif v == "[":
                            bracket += 1
                        elif v == "]":
                            bracket = max(0, bracket - 1)
                        elif v == "{":
                            brace += 1
                        elif v == "}":
                            brace = max(0, brace - 1)
                        elif v == ";" and paren == 0 and bracket == 0 and brace == 0:
                            break
                    q += 1
                next_j = q + 1 if q < end else end
            elif k < end and toks[k].kind == "op" and toks[k].value == ";":
                next_j = k + 1
            else:
                next_j = end
            if decl_end > decl_start:
                segs = self._split_top_level(decl_start, decl_end, ",")
                first_type = ""
                for idx, (s, e) in enumerate(segs):
                    if s >= e:
                        continue
                    name_idx = None
                    for q in range(e - 1, s - 1, -1):
                        if toks[q].kind == "id":
                            name_idx = q
                            break
                    if name_idx is None:
                        continue
                    fname = toks[name_idx].value
                    if idx == 0:
                        first_type = "".join(t.value for t in toks[s:name_idx]).strip()
                        ftype = first_type
                    else:
                        ftype = first_type
                    fields.append(JavaField(
                        name=fname, type=ftype, annotations=anns,
                        modifiers=mods, line=toks[s].line,
                    ))
            j = next_j
        return fields, methods

    def parse(self) -> JavaFile:
        toks = self.toks
        n = len(toks)
        i = 0
        package = ""
        imports: list[tuple[str, int]] = []
        classes: list[JavaClass] = []
        pending: list[Annotation] = []
        while i < n:
            t = toks[i]
            if t.kind == "id" and t.value == "package":
                j = i + 1
                parts: list[str] = []
                while j < n and toks[j].value != ";":
                    parts.append(toks[j].value)
                    j += 1
                package = "".join(parts)
                i = j + 1
                continue
            if t.kind == "id" and t.value == "import":
                j = i + 1
                parts = []
                line = t.line
                while j < n and toks[j].value != ";":
                    parts.append(toks[j].value)
                    j += 1
                imp = "".join(parts)
                if imp.startswith("static "):
                    imp = imp[len("static "):]
                imports.append((imp, line))
                i = j + 1
                continue
            if t.kind == "op" and t.value == "@":
                if i + 1 < n and toks[i + 1].kind == "id" and toks[i + 1].value == "interface":
                    i = self._skip_type_decl(i + 1)
                    pending = []
                    continue
                ann, ni = self.parse_annotation(i)
                pending.append(ann)
                i = ni
                continue
            if t.kind == "id" and t.value in JAVA_MODIFIERS:
                i += 1
                continue
            if t.kind == "id" and t.value in ("class", "interface", "enum", "record"):
                cls, ni = self.parse_type_decl(i, pending, package, imports)
                classes.append(cls)
                pending = []
                i = ni
                continue
            i += 1
        return JavaFile(path=self.path, package=package, imports=imports,
                        classes=classes, ann_indices=self.ann_indices, tokens=toks)


def parse_java(rel: str, text: str) -> JavaFile:
    toks = tokenize_java(text)
    try:
        return JavaParser(toks, rel).parse()
    except ValueError as exc:
        raise GateError(f"Java 解析失败: {rel}: {exc}") from exc


# ---------------------------------------------------------------------------
# Java helpers
# ---------------------------------------------------------------------------


def ann_simple_names(anns: Iterable[Annotation]) -> set[str]:
    return {a.simple for a in anns if a.simple}


def has_ann(anns: Iterable[Annotation], names: set[str]) -> bool:
    return bool(ann_simple_names(anns) & names)


def get_anns(anns: Iterable[Annotation], names: set[str]) -> list[Annotation]:
    return [a for a in anns if a.simple in names]


def ann_string_literals(ann: Annotation) -> list[str]:
    return [t.value for t in ann.args if t.kind == "str"]


def ann_has_arg(ann: Annotation, key: str) -> bool:
    for i, t in enumerate(ann.args):
        if t.kind == "id" and t.value == key:
            if i + 1 < len(ann.args) and ann.args[i + 1].value == "=":
                return True
    return False


def ann_arg_value_tokens(ann: Annotation, key: str) -> list[Tok]:
    out: list[Tok] = []
    toks = ann.args
    i = 0
    while i < len(toks):
        if toks[i].kind == "id" and toks[i].value == key and i + 1 < len(toks) and toks[i + 1].value == "=":
            j = i + 2
            depth = 0
            while j < len(toks):
                v = toks[j].value
                if v in ("(", "[", "{"):
                    depth += 1
                elif v in (")", "]", "}"):
                    depth = max(0, depth - 1)
                if depth == 0 and toks[j].kind == "op" and v == ",":
                    break
                if depth == 0 and toks[j].kind == "id" and j + 1 < len(toks) and toks[j + 1].value == "=":
                    break
                out.append(toks[j])
                j += 1
            return out
        i += 1
    return out


def extract_permission_codes(ann: Annotation) -> list[str]:
    toks = ann.args
    if not toks:
        return []
    if toks[0].kind == "str":
        return [toks[0].value]
    val = ann_arg_value_tokens(ann, "value")
    return [t.value for t in val if t.kind == "str"]


def strip_generics(type_str: str) -> str:
    out: list[str] = []
    depth = 0
    for ch in type_str:
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def base_type(type_str: str) -> str:
    s = strip_generics(type_str).strip()
    s = s.replace("...", " ").replace("[]", " ")
    s = s.strip()
    if not s:
        return ""
    # remove annotations/modifiers that might remain
    s = re.sub(r"@\w+(?:\([^)]*\))?", " ", s)
    s = re.sub(r"\b(?:final|volatile|transient)\b", " ", s)
    parts = re.findall(r"[A-Za-z_$][\w$]*", s)
    return parts[-1] if parts else ""


def type_identifiers(type_str: str) -> set[str]:
    return set(re.findall(r"[A-Za-z_$][\w$]*", type_str))


def import_matches(imports: Iterable[tuple[str, int]], pattern: str) -> Optional[int]:
    rx = re.compile(pattern)
    for imp, line in imports:
        if rx.search(imp):
            return line
    return None


def class_is_controller(cls: JavaClass) -> bool:
    names = ann_simple_names(cls.annotations)
    if "RestController" in names or "Controller" in names:
        if "RestControllerAdvice" in names or "ControllerAdvice" in names:
            return False
        return True
    if cls.name.endswith("Controller"):
        if has_ann(cls.annotations, {"RequestMapping"}) or any(
            ann_simple_names(m.annotations) & {"GetMapping", "PostMapping", "PutMapping", "DeleteMapping", "PatchMapping", "RequestMapping"}
            for m in cls.methods
        ):
            return True
    return False


def class_is_service(cls: JavaClass) -> bool:
    names = ann_simple_names(cls.annotations)
    if "Service" in names:
        return True
    return cls.name.endswith("ServiceImpl") or cls.name.endswith("Service")


def class_is_mapper(cls: JavaClass) -> bool:
    if cls.kind != "interface":
        return False
    if cls.name.endswith("Mapper"):
        return True
    if has_ann(cls.annotations, {"Mapper"}):
        return True
    if any(x in ("BaseMapper", "BaseMapperPlus", "MPJBaseMapper") for x in cls.extends + cls.implements):
        return True
    if ".mapper" in cls.package:
        return True
    return False


def class_is_entity(cls: JavaClass) -> bool:
    return has_ann(cls.annotations, {"TableName"})


def mapping_methods(method: JavaMethod) -> set[str]:
    out: set[str] = set()
    for ann in method.annotations:
        s = ann.simple
        if s == "GetMapping":
            out.add("GET")
        elif s == "PostMapping":
            out.add("POST")
        elif s == "PutMapping":
            out.add("PUT")
        elif s == "DeleteMapping":
            out.add("DELETE")
        elif s == "PatchMapping":
            out.add("PATCH")
        elif s == "RequestMapping":
            for t in ann.args:
                if t.kind == "id" and t.value.upper() in ("GET", "POST", "PUT", "DELETE", "PATCH"):
                    out.add(t.value.upper())
            for t in ann.args:
                if t.kind == "id" and t.value == "RequestMethod":
                    pass
            # RequestMethod.POST token sequence
            for i, t in enumerate(ann.args):
                if t.kind == "id" and t.value == "RequestMethod" and i + 2 < len(ann.args) and ann.args[i + 1].value == ".":
                    out.add(ann.args[i + 2].value.upper())
    return out


def is_write_method(method: JavaMethod) -> bool:
    return bool(mapping_methods(method) & {"POST", "PUT", "PATCH", "DELETE"})


def is_body_write_method(method: JavaMethod) -> bool:
    return bool(mapping_methods(method) & {"POST", "PUT", "PATCH"})


def is_read_like_method(method: JavaMethod) -> bool:
    name = method.name.lower()
    prefixes = (
        "list", "query", "page", "search", "select", "get", "find",
        "count", "export", "download", "tree", "detail", "info", "view",
    )
    return name.startswith(prefixes)


def has_auth(anns: Iterable[Annotation]) -> bool:
    for a in anns:
        if a.simple in AUTH_ANNOTATIONS or a.simple.startswith("SaCheck"):
            return True
    return False


def annotation_line(anns: Iterable[Annotation], names: set[str]) -> Optional[int]:
    for a in anns:
        if a.simple in names:
            return a.line
    return None


def token_sequence_has(tokens: list[Tok], seq: list[str]) -> Optional[int]:
    n = len(tokens)
    m = len(seq)
    for i in range(0, n - m + 1):
        ok = True
        for k in range(m):
            if tokens[i + k].value != seq[k]:
                ok = False
                break
        if ok:
            return i
    return None


def find_call_first_arg(tokens: list[Tok], open_idx: int) -> list[Tok]:
    depth = 0
    out: list[Tok] = []
    i = open_idx + 1
    while i < len(tokens):
        t = tokens[i]
        if t.kind == "op":
            v = t.value
            if v in ("(", "[", "{"):
                depth += 1
            elif v in (")", "]", "}"):
                if depth == 0 and v == ")":
                    break
                depth = max(0, depth - 1)
            elif v == "," and depth == 0:
                break
        out.append(t)
        i += 1
    return out


def first_arg_is_string(arg_tokens: list[Tok]) -> Optional[str]:
    if not arg_tokens:
        return None
    if arg_tokens[0].kind == "str":
        parts = [arg_tokens[0].value]
        i = 1
        while i + 1 < len(arg_tokens) and arg_tokens[i].value == "+" and arg_tokens[i + 1].kind == "str":
            parts.append(arg_tokens[i + 1].value)
            i += 2
        return " ".join(parts)
    return None


def find_matching_token(tokens: list[Tok], open_idx: int) -> int:
    depth = 0
    for i in range(open_idx, len(tokens)):
        value = tokens[i].value
        if value in ("(", "[", "{"):
            depth += 1
        elif value in (")", "]", "}"):
            depth -= 1
            if depth == 0:
                return i
    return -1


def split_call_args(tokens: list[Tok], open_idx: int) -> list[list[Tok]]:
    args: list[list[Tok]] = []
    cur: list[Tok] = []
    depth = 0
    i = open_idx + 1
    while i < len(tokens):
        t = tokens[i]
        if t.value in ("(", "[", "{"):
            depth += 1
        elif t.value in (")", "]", "}"):
            if depth == 0 and t.value == ")":
                break
            depth = max(0, depth - 1)
        elif t.value == "," and depth == 0:
            args.append(cur)
            cur = []
            i += 1
            continue
        cur.append(t)
        i += 1
    args.append(cur)
    return args


def wrapper_expr_has_condition(arg_tokens: list[Tok]) -> bool:
    return any(t.kind == "id" and t.value in WRAPPER_CONDITION_METHODS for t in arg_tokens)


def arg_is_empty_wrapper(arg_tokens: list[Tok]) -> bool:
    if not arg_tokens:
        return False
    if len(arg_tokens) == 1 and arg_tokens[0].value == "null":
        return True
    ids = {t.value for t in arg_tokens if t.kind == "id"}
    has_wrapper_ctor = "new" in ids and bool(ids & WRAPPER_CONSTRUCTORS)
    has_wrappers_factory = bool(ids & {"Wrappers", "lambdaQuery", "lambdaUpdate", "emptyWrapper"})
    if not (has_wrapper_ctor or has_wrappers_factory):
        return False
    return not wrapper_expr_has_condition(arg_tokens)


# ---------------------------------------------------------------------------
# XML parsing
# ---------------------------------------------------------------------------


def parse_mapper_xml(rel: str, raw: bytes, text: str) -> XmlNode:
    def build():
        parser = expat.ParserCreate()
        stack: list[XmlNode] = []
        root_holder: list[XmlNode] = []

        def start(name: str, attrs: dict[str, str]) -> None:
            node = XmlNode(tag=name, attrs=dict(attrs), line=parser.CurrentLineNumber)
            if stack:
                stack[-1].children.append(node)
            else:
                root_holder.append(node)
            stack.append(node)

        def end(name: str) -> None:
            if stack:
                stack.pop()

        def data(chunk: str) -> None:
            if stack:
                stack[-1].text_parts.append(chunk)

        parser.StartElementHandler = start
        parser.EndElementHandler = end
        parser.CharacterDataHandler = data
        return parser, root_holder

    parser, root_holder = build()
    try:
        parser.Parse(raw, True)
    except expat.ExpatError as exc1:
        try:
            parser, root_holder = build()
            parser.Parse(text.encode("utf-8"), True)
        except expat.ExpatError as exc2:
            raise GateError(
                f"Mapper XML 解析失败: {rel}:{exc2.lineno}: {expat.ErrorString(exc2.code)}"
            ) from exc2
    if not root_holder:
        raise GateError(f"Mapper XML 解析失败: {rel}: 缺少根元素")
    return root_holder[0]


def iter_xml_nodes(node: XmlNode) -> Iterable[XmlNode]:
    yield node
    for child in node.children:
        yield from iter_xml_nodes(child)


def mask_xml_comments(text: str) -> str:
    def repl(m: re.Match) -> str:
        return "".join("\n" if ch == "\n" else " " for ch in m.group(0))
    return XML_COMMENT_RE.sub(repl, text)


# ---------------------------------------------------------------------------
# SQL parsing
# ---------------------------------------------------------------------------


def mask_sql_comments(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c in ("'", '"', "`"):
            quote = c
            out.append(c)
            i += 1
            while i < n:
                ch = text[i]
                out.append(ch)
                if ch == "\\" and quote != "`" and i + 1 < n:
                    out.append(text[i + 1])
                    i += 2
                    continue
                if ch == quote:
                    if i + 1 < n and text[i + 1] == quote:
                        out.append(text[i + 1])
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            continue
        if c == "-" and i + 1 < n and text[i + 1] == "-":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if c == "#":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            out.append(" ")
            out.append(" ")
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            if i + 1 < n:
                out.append(" ")
                out.append(" ")
                i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def mask_delimiter_blocks(clean: str) -> str:
    lines = clean.splitlines(keepends=True)
    out: list[str] = []
    in_block = False
    for line in lines:
        stripped = line.strip()
        if stripped.upper().startswith("DELIMITER"):
            parts = stripped.split()
            if len(parts) >= 2 and parts[1] != ";":
                in_block = True
            else:
                in_block = False
            out.append("".join("\n" if ch == "\n" else " " for ch in line))
            continue
        if in_block:
            out.append("".join("\n" if ch == "\n" else " " for ch in line))
        else:
            out.append(line)
    return "".join(out)


def split_sql_statements(text: str) -> list[SqlStatement]:
    clean = mask_delimiter_blocks(mask_sql_comments(text))
    stmts: list[SqlStatement] = []
    n = len(clean)
    start = 0
    i = 0
    quote: Optional[str] = None
    while i < n:
        c = clean[i]
        if quote:
            if c == "\\" and quote != "`" and i + 1 < n:
                i += 2
                continue
            if c == quote:
                if i + 1 < n and clean[i + 1] == quote:
                    i += 2
                    continue
                quote = None
            i += 1
            continue
        if c in ("'", '"', "`"):
            quote = c
            i += 1
            continue
        if c == ";":
            raw = clean[start:i]
            lead = len(raw) - len(raw.lstrip())
            body = raw.strip()
            if body:
                line = clean[:start + lead].count("\n") + 1
                stmts.append(SqlStatement(kind="", text=body, line=line))
            start = i + 1
            i += 1
            continue
        i += 1
    raw = clean[start:]
    lead = len(raw) - len(raw.lstrip())
    body = raw.strip()
    if body:
        line = clean[:start + lead].count("\n") + 1
        stmts.append(SqlStatement(kind="", text=body, line=line))
    return stmts


def split_top_level_sql(text: str, sep: str = ",") -> list[tuple[int, int]]:
    parts: list[tuple[int, int]] = []
    start = 0
    depth = 0
    quote: Optional[str] = None
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if quote:
            if c == "\\" and quote != "`" and i + 1 < n:
                i += 2
                continue
            if c == quote:
                if i + 1 < n and text[i + 1] == quote:
                    i += 2
                    continue
                quote = None
            i += 1
            continue
        if c in ("'", '"', "`"):
            quote = c
            i += 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth = max(0, depth - 1)
        elif c == sep and depth == 0:
            parts.append((start, i))
            start = i + 1
        i += 1
    parts.append((start, n))
    return parts


def find_matching_paren(text: str, open_idx: int) -> int:
    depth = 0
    quote: Optional[str] = None
    i = open_idx
    n = len(text)
    while i < n:
        c = text[i]
        if quote:
            if c == "\\" and quote != "`" and i + 1 < n:
                i += 2
                continue
            if c == quote:
                if i + 1 < n and text[i + 1] == quote:
                    i += 2
                    continue
                quote = None
            i += 1
            continue
        if c in ("'", '"', "`"):
            quote = c
            i += 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def strip_ident(name: str) -> str:
    return name.strip().strip("`").strip('"').strip()


def mask_quoted_literals(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c in ("'", '"'):
            quote = c
            out.append(" ")
            i += 1
            while i < n:
                ch = text[i]
                if ch == "\\" and i + 1 < n:
                    out.append("  ")
                    i += 2
                    continue
                if ch == quote:
                    if i + 1 < n and text[i + 1] == quote:
                        out.append("  ")
                        i += 2
                        continue
                    out.append(" ")
                    i += 1
                    break
                out.append("\n" if ch == "\n" else " ")
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def parse_default_value(rest: str) -> Optional[str]:
    masked = mask_quoted_literals(rest)
    m = re.search(r"(?is)\bDEFAULT\b", masked)
    if not m:
        return None
    tail = rest[m.end():]
    vm = re.match(r"(?is)\s*('(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.)*\"|[^\s,]+)", tail)
    return vm.group(1) if vm else None


def detect_sql_dialect(text: str, rel: str = "") -> str:
    layout = re.search(r"(?:^|/)script/sql/(?:update/)?(mysql|postgres|oracle)/", rel.lower())
    if layout:
        return layout.group(1)
    clean = mask_quoted_literals(mask_sql_comments(text))
    if re.search(r"(?i)\b(?:VARCHAR2|NVARCHAR2|NUMBER\s*\(|SYSDATE\b(?!\s*\()|NVL\s*\()", clean):
        return "oracle"
    if re.search(
        r"(?i)\b(?:BIGSERIAL|SERIAL|TIMESTAMPTZ|JSONB|GENERATED\s+(?:ALWAYS|BY\s+DEFAULT)\s+AS\s+IDENTITY)\b|::[A-Za-z_]",
        clean,
    ):
        return "postgres"
    if re.search(r"(?i)\b(?:NVARCHAR\s*\(|IDENTITY\s*\(|DATETIME2|UNIQUEIDENTIFIER)\b", clean):
        return "sqlserver"
    return "mysql"


def parse_index_columns(cols_text: str) -> list[str]:
    out: list[str] = []
    for part in cols_text.split(","):
        s = part.strip()
        if not s:
            continue
        s = re.sub(r"(?i)\s+(?:ASC|DESC)\s*$", "", s).strip()
        m = re.match(r"^(`[^`]+`|[\w$]+)\s*\(\s*\d+\s*\)$", s)
        if m:
            out.append(strip_ident(m.group(1)))
            continue
        if re.match(r"^(`[^`]+`|[\w$]+)$", s):
            out.append(strip_ident(s))
    return out


def parse_create_table(stmt: SqlStatement) -> Optional[SqlTable]:
    text = stmt.text
    m = re.match(
        r"(?is)^CREATE\s+(?:TEMPORARY\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?"
        r"((?:`[^`]+`|[\w$]+)(?:\s*\.\s*(?:`[^`]+`|[\w$]+))?)",
        text,
    )
    if not m:
        return None
    raw_name = m.group(1)
    name = strip_ident(re.split(r"\s*\.\s*", raw_name)[-1])
    after_name_idx = m.end()
    after_name = text[after_name_idx:]
    after_name_masked = mask_quoted_literals(after_name)
    ctas = bool(re.search(r"(?is)\bAS\s*\(?\s*SELECT\b", after_name_masked)) or bool(
        re.match(r"(?is)^\s*SELECT\b", after_name_masked)
    ) or bool(re.search(r"(?is)\)\s*SELECT\b", after_name_masked))
    like = bool(re.match(r"(?is)^\s*LIKE\b", after_name_masked))
    open_idx = text.find("(", after_name_idx)
    if open_idx < 0:
        return SqlTable(
            name=name, line=stmt.line, columns=[], pk_columns=[],
            table_comment=None, charset=None, engine=None, ctas=ctas, like=like,
        )
    close_idx = find_matching_paren(text, open_idx)
    if close_idx < 0:
        raise ValueError("unbalanced parentheses in CREATE TABLE")
    inner = text[open_idx + 1:close_idx]
    rest = text[close_idx + 1:]
    prefix = text[:open_idx]
    columns: list[SqlColumn] = []
    pk_cols: list[str] = []
    index_refs: list[tuple[str, int]] = []
    for s, e in split_top_level_sql(inner, ","):
        seg = inner[s:e]
        seg_stripped = seg.strip()
        if not seg_stripped:
            continue
        seg_lead = len(seg) - len(seg.lstrip())
        seg_line = stmt.line + text[:open_idx + 1 + s + seg_lead].count("\n")
        upper = seg_stripped.upper()
        if re.match(r"^(?:CONSTRAINT\b|PRIMARY\s+KEY\b|UNIQUE\b|KEY\b|INDEX\b|FULLTEXT\b|SPATIAL\b|FOREIGN\s+KEY\b|CHECK\b)", upper):
            if "PRIMARY KEY" in upper:
                pm = re.search(r"(?is)PRIMARY\s+KEY\s*(?:USING\s+\w+\s*)?\(([^)]*)\)", seg_stripped)
                if pm:
                    for col in parse_index_columns(pm.group(1)):
                        pk_cols.append(col)
                        index_refs.append((col, seg_line))
            elif re.match(r"^(?:CONSTRAINT\b.*?\b)?(?:UNIQUE|KEY|INDEX|FULLTEXT|SPATIAL|FOREIGN\s+KEY)\b", upper, re.S):
                im = re.search(r"(?is)\(([^()]*(?:\([^()]*\)[^()]*)*)\)", seg_stripped)
                if im:
                    for col in parse_index_columns(im.group(1)):
                        index_refs.append((col, seg_line))
            continue
        cm = re.match(r"^(`[^`]+`|[\w$]+)\s+(.+)$", seg_stripped, re.S)
        if not cm:
            continue
        col_name = strip_ident(cm.group(1))
        rest_def = cm.group(2).strip()
        tm = re.match(r"^([A-Za-z]+)(?:\s*\(([^)]*)\))?", rest_def)
        if not tm:
            continue
        type_base = tm.group(1).lower()
        type_args = (tm.group(2) or "").strip()
        attrs = rest_def[tm.end():]
        attrs_masked = mask_quoted_literals(attrs)
        has_comment = bool(re.search(r"(?is)\bCOMMENT\b", attrs_masked))
        has_default = bool(re.search(r"(?is)\bDEFAULT\b", attrs_masked))
        default_value = parse_default_value(attrs)
        not_null = bool(re.search(r"(?is)\bNOT\s+NULL\b", attrs_masked))
        primary_key = bool(re.search(r"(?is)\bPRIMARY\s+KEY\b", attrs_masked))
        auto_increment = bool(re.search(r"(?is)\bAUTO_INCREMENT\b", attrs_masked))
        columns.append(SqlColumn(
            name=col_name, type_base=type_base, type_args=type_args,
            raw=seg_stripped, line=seg_line, has_comment=has_comment,
            has_default=has_default, default_value=default_value,
            not_null=not_null, primary_key=primary_key,
            auto_increment=auto_increment,
        ))
    for col in columns:
        if col.primary_key and col.name not in pk_cols:
            pk_cols.append(col.name)
    options = prefix + " " + rest
    options_no_strings = mask_quoted_literals(options)
    cm = re.search(r"(?is)\bCOMMENT\s*=?\s*('(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.)*\")", options)
    table_comment = cm.group(1) if cm else None
    chm = re.search(r"(?is)\b(?:DEFAULT\s+)?(?:CHARSET|CHARACTER\s+SET)\s*=?\s*([A-Za-z0-9_]+)", options_no_strings)
    charset = chm.group(1) if chm else None
    em = re.search(r"(?is)\bENGINE\s*=?\s*([A-Za-z0-9_]+)", options_no_strings)
    engine = em.group(1) if em else None
    return SqlTable(
        name=name, line=stmt.line, columns=columns, pk_columns=pk_cols,
        table_comment=table_comment, charset=charset, engine=engine,
        ctas=ctas, like=like, index_refs=index_refs,
    )


def is_money_column(name: str) -> bool:
    low = name.lower()
    if any(low.endswith(suf) for suf in MONEY_EXCLUDE_SUFFIXES):
        return False
    if low in MONEY_WORDS:
        return True
    for w in MONEY_WORDS:
        if low.endswith("_" + w):
            return True
    return False


# ---------------------------------------------------------------------------
# Scanner / gate
# ---------------------------------------------------------------------------


class BackendGate:
    def __init__(
        self,
        root: Path,
        db_mode: str = "auto",
        require_tenant: bool = True,
        excludes: Optional[list[str]] = None,
        max_file_bytes: int = 2_000_000,
    ):
        self.root = root
        self.db_mode_arg = db_mode
        self.require_tenant = require_tenant
        self.excludes = [e.replace("\\", "/") for e in (excludes or [])]
        self.max_file_bytes = max_file_bytes
        self.findings: list[Finding] = []
        self.java_files: list[JavaFile] = []
        self.xml_files: list[tuple[str, str, XmlNode]] = []
        self.sql_files: list[tuple[str, str]] = []
        self.file_counts = {"java": 0, "mapper_xml": 0, "sql": 0}
        self.rules_evaluated: set[str] = set()
        self.rules_skipped: dict[str, str] = {}
        self.uses_satoken = False
        self.uses_mybatis_plus = False
        self.uses_ruoyi = False
        self.db_mode = "new"
        self.db_dialect = "none"
        self.applicable = False
        self._seen_findings: set[tuple[str, str, int, str]] = set()

    def add(self, rule: str, path: str, line: int, message: str) -> None:
        key = (rule, path, int(line), message)
        if key in self._seen_findings:
            return
        self._seen_findings.add(key)
        self.findings.append(Finding(rule=rule, path=path, line=max(1, int(line)), message=message))

    def evaluate(self, rule: str) -> None:
        self.rules_evaluated.add(rule)

    def skip(self, rule: str, reason: str) -> None:
        self.rules_skipped[rule] = reason

    def is_excluded(self, rel: str) -> bool:
        rel = rel.replace("\\", "/")
        for pat in self.excludes:
            if fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(rel + "/", pat):
                return True
            parts = rel.split("/")
            for i in range(1, len(parts)):
                parent = "/".join(parts[:i])
                if fnmatch.fnmatch(parent, pat) or fnmatch.fnmatch(parent + "/", pat):
                    return True
            if "/" not in pat and fnmatch.fnmatch(parts[-1], pat):
                return True
        return False

    def read_text(self, path: Path, rel: str) -> tuple[bytes, str]:
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise GateError(f"无法读取文件: {rel}") from exc
        if size > self.max_file_bytes:
            raise GateError(f"文件超过大小上限({self.max_file_bytes} bytes): {rel}")
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise GateError(f"无法读取文件: {rel}") from exc
        for enc in ("utf-8-sig", "gb18030"):
            try:
                return raw, raw.decode(enc)
            except UnicodeDecodeError:
                continue
        raise GateError(f"无法解码文件(UTF-8/GB18030): {rel}")

    def collect(self) -> None:
        root_str = str(self.root)
        is_junction = getattr(os.path, "isjunction", lambda _p: False)
        for dirpath, dirnames, filenames in os.walk(root_str, followlinks=False):
            dirnames[:] = sorted(
                d for d in dirnames
                if d not in SKIP_DIRS
                and not os.path.islink(os.path.join(dirpath, d))
                and not is_junction(os.path.join(dirpath, d))
                and not self.is_excluded(os.path.relpath(os.path.join(dirpath, d), root_str).replace("\\", "/"))
            )
            for fname in sorted(filenames):
                full = os.path.join(dirpath, fname)
                if os.path.islink(full) or is_junction(full):
                    continue
                rel = os.path.relpath(full, root_str).replace("\\", "/")
                if self.is_excluded(rel):
                    continue
                low = fname.lower()
                rel_low = rel.lower()
                if "/src/test/" in "/" + rel_low or rel_low.startswith("src/test/"):
                    continue
                if low.endswith(".java"):
                    raw, text = self.read_text(Path(full), rel)
                    self.java_files.append(parse_java(rel, text))
                    self.file_counts["java"] += 1
                elif low.endswith(".xml") and (low.endswith("mapper.xml") or "/mapper/" in "/" + rel_low):
                    raw, text = self.read_text(Path(full), rel)
                    node = parse_mapper_xml(rel, raw, text)
                    self.xml_files.append((rel, text, node))
                    self.file_counts["mapper_xml"] += 1
                elif low.endswith(".sql"):
                    raw, text = self.read_text(Path(full), rel)
                    self.sql_files.append((rel, text))
                    self.file_counts["sql"] += 1

    def detect_stack(self) -> None:
        for jf in self.java_files:
            for imp, _ in jf.imports:
                if "cn.dev33.satoken" in imp:
                    self.uses_satoken = True
                if "com.baomidou.mybatisplus" in imp:
                    self.uses_mybatis_plus = True
                if "org.dromara" in imp or "com.ruoyi" in imp:
                    self.uses_ruoyi = True
            for cls in jf.classes:
                for ann in cls.annotations:
                    if ann.simple.startswith("SaCheck") or ann.simple == "SaIgnore":
                        self.uses_satoken = True
                for m in cls.methods:
                    for ann in m.annotations:
                        if ann.simple.startswith("SaCheck") or ann.simple == "SaIgnore":
                            self.uses_satoken = True
        # pom/build dependency hints (read-only, no secrets)
        for name in ("pom.xml", "build.gradle", "build.gradle.kts"):
            p = self.root / name
            if p.is_file() and not p.is_symlink():
                try:
                    txt = p.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                if "sa-token" in txt:
                    self.uses_satoken = True
                if "mybatis-plus" in txt:
                    self.uses_mybatis_plus = True
                if "org.dromara" in txt or "ruoyi" in txt.lower():
                    self.uses_ruoyi = True
        if self.db_mode_arg != "auto":
            self.db_mode = self.db_mode_arg
        else:
            legacy = False
            for rel, text in self.sql_files:
                if detect_sql_dialect(text, rel) != "mysql":
                    continue
                if re.search(r"(?i)\bALTER\s+TABLE\b", mask_sql_comments(text)):
                    legacy = True
                    break
            self.db_mode = "legacy" if legacy else "new"

    # -- Java checks --------------------------------------------------------

    def check_java(self) -> None:
        if not self.java_files:
            return
        self.evaluate("BE-SQL-001")
        self.evaluate("BE-SQL-003")
        if self.uses_mybatis_plus:
            self.evaluate("BE-SQL-002")
        else:
            self.skip("BE-SQL-002", "未检测到 MyBatis-Plus")
        self.evaluate("BE-PAGE-001")
        self.evaluate("BE-TX-002")
        self.evaluate("BE-TX-003")

        classes_by_name: dict[str, list[JavaClass]] = {}
        for jf in self.java_files:
            for cls in jf.classes:
                classes_by_name.setdefault(cls.name, []).append(cls)
        entity_names = {cls.name for jf in self.java_files for cls in jf.classes if class_is_entity(cls)}

        controllers = [cls for jf in self.java_files for cls in jf.classes if class_is_controller(cls)]
        services = [cls for jf in self.java_files for cls in jf.classes if class_is_service(cls)]
        mappers = [cls for jf in self.java_files for cls in jf.classes if class_is_mapper(cls)]
        entities = [cls for jf in self.java_files for cls in jf.classes if class_is_entity(cls)]

        if controllers or services or mappers or entities:
            self.applicable = True
        if controllers:
            for r in ("BE-LAYER-001", "BE-LAYER-002", "BE-LAYER-006", "BE-LAYER-007",
                      "BE-LAYER-008", "BE-VAL-001", "BE-VAL-002", "BE-VAL-003", "BE-RESP-001"):
                self.evaluate(r)
            if self.uses_satoken:
                self.evaluate("BE-AUTH-001")
                self.evaluate("BE-AUTH-002")
            else:
                self.skip("BE-AUTH-001", "未检测到 Sa-Token")
                self.skip("BE-AUTH-002", "未检测到 Sa-Token")
        if services:
            self.evaluate("BE-LAYER-003")
            self.evaluate("BE-TX-001")
        if mappers:
            self.evaluate("BE-LAYER-004")
        if entities:
            self.evaluate("BE-LAYER-005")
            self.evaluate("BE-ENTITY-001")

        for cls in controllers:
            self._check_controller(cls, classes_by_name, entity_names)
        for cls in services:
            self._check_service(cls)
        for cls in mappers:
            self._check_mapper(cls)
        for cls in entities:
            self._check_entity(cls)
        for jf in self.java_files:
            self._check_java_sql(jf)
            self._check_pagehelper(jf)
            for cls in jf.classes:
                self._check_transaction_annotations(cls)
                if self.uses_satoken:
                    self._check_permission_codes(cls)

    def _check_controller(
        self, cls: JavaClass, classes_by_name: dict[str, list[JavaClass]],
        entity_names: set[str],
    ) -> None:
        # BE-LAYER-001: controller -> mapper
        line = import_matches(cls.imports, r"(?:^|\.)mapper\.")
        if line is None:
            for f in cls.fields:
                if any(x.endswith("Mapper") for x in type_identifiers(f.type)):
                    line = f.line
                    break
        if line is None:
            for m in cls.methods:
                for p in m.params:
                    if any(x.endswith("Mapper") for x in type_identifiers(p.type)):
                        line = p.line
                        break
                if line is not None:
                    break
                if any(x.endswith("Mapper") for x in type_identifiers(m.return_type)):
                    line = m.line
                    break
        if line is not None:
            self.add("BE-LAYER-001", cls.path, line,
                     "Controller 不得直接依赖 Mapper；请通过 Service 接口访问数据层。")

        # BE-LAYER-002: controller contains data access logic
        for tok in cls.body_tokens:
            if tok.kind == "id" and tok.value in DATA_ACCESS_TYPES:
                self.add("BE-LAYER-002", cls.path, tok.line,
                         "Controller 不得包含数据访问逻辑（Wrapper/JdbcTemplate/QueryBuilder）；请下沉到 Service/Mapper。")
                break

        # BE-LAYER-008: controller -> service implementation
        impl_line = import_matches(cls.imports, r"(?:^|\.)service\.impl\.")
        if impl_line is None:
            for f in cls.fields:
                if any(x.endswith("ServiceImpl") for x in type_identifiers(f.type)):
                    impl_line = f.line
                    break
        if impl_line is None:
            for m in cls.methods:
                for p in m.params:
                    if any(x.endswith("ServiceImpl") for x in type_identifiers(p.type)):
                        impl_line = p.line
                        break
                if impl_line is not None:
                    break
                if any(x.endswith("ServiceImpl") for x in type_identifiers(m.return_type)):
                    impl_line = m.line
                    break
        if impl_line is not None:
            self.add("BE-LAYER-008", cls.path, impl_line,
                     "Controller 不得依赖 Service 实现类；请注入 Service 接口（Controller -> Service 接口 -> ServiceImpl）。")

        # BE-LAYER-007: controller transaction
        tline = annotation_line(cls.annotations, {"Transactional", "DSTransactional"})
        if tline is not None:
            self.add("BE-LAYER-007", cls.path, tline,
                     "事务注解应放在 Service 层，Controller 不得声明 @Transactional/@DSTransactional。")
        for m in cls.methods:
            tline = annotation_line(m.annotations, {"Transactional", "DSTransactional"})
            if tline is not None:
                self.add("BE-LAYER-007", cls.path, tline,
                         "事务注解应放在 Service 层，Controller 不得声明 @Transactional/@DSTransactional。")

        for m in cls.methods:
            if m.is_constructor:
                continue
            mappings = mapping_methods(m)
            if not mappings:
                continue
            # BE-LAYER-006: entity exposure
            exposed = False
            for p in m.params:
                if type_identifiers(p.type) & entity_names:
                    exposed = True
                    break
            if not exposed and (type_identifiers(m.return_type) & entity_names):
                exposed = True
            if exposed:
                self.add("BE-LAYER-006", cls.path, m.line,
                         "Controller 入参/返回值不得直接暴露实体类；请使用 BO/VO/DTO 隔离。")

            # BE-RESP-001: unified response
            rt = base_type(m.return_type)
            if rt and rt not in ALLOWED_RETURN_TYPES and not rt.endswith(("Result", "Response", "Resp")):
                self.add("BE-RESP-001", cls.path, m.line,
                         "Controller 返回值应统一为 R/TableDataInfo/PageResult（或 void/ResponseEntity 等流式响应），不得直接返回裸类型。")

            # write endpoints
            if is_write_method(m):
                if self.uses_satoken and not (has_auth(cls.annotations) or has_auth(m.annotations)):
                    self.add("BE-AUTH-001", cls.path, m.line,
                             "写接口缺少鉴权注解；请添加 @SaCheckPermission/@SaCheckRole/@SaCheckLogin，公开接口显式标注 @SaIgnore。")
                if is_read_like_method(m):
                    continue
                for p in m.params:
                    if not has_ann(p.annotations, {"RequestBody"}):
                        continue
                    if is_body_write_method(m) and not has_ann(p.annotations, {"Valid", "Validated"}):
                        self.add("BE-VAL-001", cls.path, p.line,
                                 "@RequestBody 写接口参数缺少 @Valid/@Validated；请启用 Bean Validation 并配合分组校验。")
                    pt = base_type(p.type)
                    if pt in ("Map", "HashMap", "Object", "JsonNode", "String", "JSONObject"):
                        self.add("BE-VAL-003", cls.path, p.line,
                                 "@RequestBody 不得使用 Map/Object/String 等无类型入参；请定义 BO/DTO 并声明校验约束。")
                    elif pt not in entity_names:
                        candidates: list[JavaClass] = []
                        for ident in type_identifiers(p.type):
                            candidates.extend(classes_by_name.get(ident, []))
                        if candidates:
                            has_constraint = False
                            for c in candidates:
                                for f in c.fields:
                                    if has_ann(f.annotations, VALIDATION_ANNOTATIONS):
                                        has_constraint = True
                                        break
                                if has_constraint:
                                    break
                            if not has_constraint:
                                self.add("BE-VAL-002", cls.path, p.line,
                                         "请求 BO/DTO 未声明任何 Bean Validation 约束；请在字段上添加 @NotBlank/@NotNull/@Size 等。")

    def _check_service(self, cls: JavaClass) -> None:
        # BE-LAYER-003: service -> controller
        line = import_matches(cls.imports, r"(?:^|\.)controller\.")
        if line is None:
            for f in cls.fields:
                if any(x.endswith("Controller") for x in type_identifiers(f.type)):
                    line = f.line
                    break
        if line is None:
            for m in cls.methods:
                for p in m.params:
                    if any(x.endswith("Controller") for x in type_identifiers(p.type)):
                        line = p.line
                        break
                if line is not None:
                    break
                if any(x.endswith("Controller") for x in type_identifiers(m.return_type)):
                    line = m.line
                    break
        if line is not None:
            self.add("BE-LAYER-003", cls.path, line,
                     "Service 不得依赖 Controller；请保持 Controller -> Service -> Mapper 单向依赖。")

        class_tx = has_ann(cls.annotations, {"Transactional", "DSTransactional"})
        service_impl = (
            any(x in ("IService", "ServiceImpl") for x in cls.extends + cls.implements)
            or any(x.endswith("ServiceImpl") for x in cls.extends)
        )
        for m in cls.methods:
            if m.is_constructor or m.body is None:
                continue
            if "static" in m.modifiers or "private" in m.modifiers:
                continue
            if class_tx or has_ann(m.annotations, {"Transactional", "DSTransactional"}):
                continue
            writes = self._count_write_calls(m.body, service_impl)
            if writes >= 2:
                self.add("BE-TX-001", cls.path, m.line,
                         "Service 方法包含多次写操作但未声明事务；请添加 @Transactional(rollbackFor = Exception.class) 或 @DSTransactional。")

    def _count_write_calls(self, body: list[Tok], service_impl: bool = False) -> int:
        count = 0
        n = len(body)
        for i, t in enumerate(body):
            if t.kind != "id":
                continue
            name = t.value
            if i + 1 >= n or body[i + 1].value != "(":
                continue
            if name in WRITE_SPECIFIC_METHODS:
                count += 1
                continue
            if name in WRITE_GENERIC_METHODS:
                # require receiver hint: previous token '.' and identifier before it
                if i >= 2 and body[i - 1].value == "." and body[i - 2].kind == "id":
                    recv = body[i - 2].value
                    if any(h in recv for h in WRITE_RECEIVER_HINTS):
                        count += 1
                elif service_impl and name in SERVICE_UNQUALIFIED_WRITE_METHODS:
                    count += 1
                continue
            if service_impl and name in SERVICE_UNQUALIFIED_WRITE_METHODS:
                if not (i >= 1 and body[i - 1].value == "."):
                    count += 1
                continue
            if re.match(r"^(?:insert|update|delete|remove|save|restore)[A-Z_]", name):
                if i >= 2 and body[i - 1].value == "." and body[i - 2].kind == "id":
                    recv = body[i - 2].value
                    if any(h in recv for h in WRITE_RECEIVER_HINTS):
                        count += 1
        return count

    def _check_mapper(self, cls: JavaClass) -> None:
        line = import_matches(cls.imports, r"(?:^|\.)(?:service|controller)\.")
        if line is None:
            for m in cls.methods:
                for p in m.params:
                    if any(x.endswith(("Service", "ServiceImpl", "Controller")) for x in type_identifiers(p.type)):
                        line = p.line
                        break
                if line is not None:
                    break
                if any(x.endswith(("Service", "ServiceImpl", "Controller")) for x in type_identifiers(m.return_type)):
                    line = m.line
                    break
        if line is not None:
            self.add("BE-LAYER-004", cls.path, line,
                     "Mapper 不得依赖 Service/Controller；Mapper 只负责数据访问。")

    def _check_entity(self, cls: JavaClass) -> None:
        line = import_matches(
            cls.imports,
            r"(?:^|\.)(?:mapper|service|controller)\.|org\.springframework\.web|jakarta\.servlet|javax\.servlet",
        )
        if line is None:
            for f in cls.fields:
                if any(x.endswith(("Mapper", "Service", "ServiceImpl", "Controller")) for x in type_identifiers(f.type)):
                    line = f.line
                    break
        if line is not None:
            self.add("BE-LAYER-005", cls.path, line,
                     "实体类不得依赖 Web/Service/Mapper 层；实体只表达表结构。")
        has_table_id = any(has_ann(f.annotations, {"TableId"}) for f in cls.fields)
        has_id_field = any(f.name.lower() == "id" for f in cls.fields)
        has_audit = any(f.name in ("createBy", "createTime") for f in cls.fields)
        extends_base = any(x in ("BaseEntity", "TenantEntity") for x in cls.extends)
        if not has_table_id and not has_id_field and (has_audit or extends_base):
            self.add("BE-ENTITY-001", cls.path, cls.line,
                     "@TableName 实体缺少主键（@TableId 或 id 字段）；请标注主键字段。")

    def _check_transaction_annotations(self, cls: JavaClass) -> None:
        for ann in cls.annotations:
            if ann.simple == "Transactional":
                self._check_transactional_ann(cls.path, ann)
        for m in cls.methods:
            for ann in m.annotations:
                if ann.simple == "Transactional":
                    self._check_transactional_ann(cls.path, ann)
                if ann.simple in ("Transactional", "DSTransactional"):
                    if "private" in m.modifiers or "static" in m.modifiers or "final" in m.modifiers:
                        self.add("BE-TX-003", cls.path, ann.line,
                                 "事务注解不能用于 private/static/final 方法（代理不生效）；请改为 public 实例方法。")

    def _check_transactional_ann(self, path: str, ann: Annotation) -> None:
        if ann_has_arg(ann, "rollbackFor") or ann_has_arg(ann, "rollbackForClassName"):
            return
        ro = ann_arg_value_tokens(ann, "readOnly")
        if ro and any(t.value == "true" for t in ro):
            return
        self.add("BE-TX-002", path, ann.line,
                 "@Transactional 建议显式声明 rollbackFor = Exception.class（只读事务可用 readOnly = true）。")

    def _check_permission_codes(self, cls: JavaClass) -> None:
        anns = list(cls.annotations)
        for m in cls.methods:
            anns.extend(m.annotations)
        for ann in anns:
            if ann.simple != "SaCheckPermission":
                continue
            for code in extract_permission_codes(ann):
                if not PERMISSION_CODE_RE.match(code):
                    self.add("BE-AUTH-002", cls.path, ann.line,
                             "权限标识格式应为 module:business:action（小写，三段，允许 * 通配）。")

    def _check_java_sql(self, jf: JavaFile) -> None:
        ann_token_ids = {id(jf.tokens[i]) for i in jf.ann_indices if i < len(jf.tokens)}

        # BE-SQL-001: JDBC / SqlSession
        jdbc_line = None
        for imp, line in jf.imports:
            if any(x in imp for x in ("JdbcTemplate", "JdbcOperations", "SqlSession")):
                jdbc_line = line
                break
        if jdbc_line is None:
            for tok in jf.tokens:
                if tok.kind == "id" and tok.value in ("JdbcTemplate", "NamedParameterJdbcTemplate", "JdbcOperations", "SqlSessionTemplate", "SqlSession"):
                    jdbc_line = tok.line
                    break
        if jdbc_line is not None:
            has_sql_use = any(
                tok.kind == "id" and tok.value in (
                    "queryForObject", "queryForList", "queryForMap", "queryForRowSet",
                    "query", "batchUpdate", "execute", "selectOne", "selectList",
                    "selectMap", "selectCursor", "select", "insert", "update", "delete",
                )
                for tok in jf.tokens
            ) or any(
                tok.kind == "str" and i not in jf.ann_indices and SQL_STRING_RE.search(tok.value)
                for i, tok in enumerate(jf.tokens)
            )
            if has_sql_use:
                self.add("BE-SQL-001", jf.path, jdbc_line,
                         "手写 SQL 必须写在 Mapper XML；禁止在 Java 中使用 JdbcTemplate/SqlSession 执行 SQL。")

        # BE-SQL-001: MyBatis annotation SQL / Provider
        mybatis_import = any("org.apache.ibatis.annotations" in imp for imp, _ in jf.imports)
        for cls in jf.classes:
            is_mapper = class_is_mapper(cls)
            for ann in list(cls.annotations) + [a for m in cls.methods for a in m.annotations]:
                if ann.simple not in SQL_ANNOTATIONS:
                    continue
                lits = ann_string_literals(ann)
                sql_like = any(SQL_STRING_RE.search(s) for s in lits)
                if ann.simple in SQL_PROVIDER_ANNOTATIONS or mybatis_import or is_mapper or sql_like:
                    self.add("BE-SQL-001", jf.path, ann.line,
                             "手写 SQL 必须写在 Mapper XML；禁止使用 MyBatis 注解 SQL/Provider（@Select/@Update/@Insert/@Delete/@*Provider）。")

        # BE-SQL-001: SQL string literals in Java (skip annotation args)
        toks = jf.tokens
        i = 0
        n = len(toks)
        while i < n:
            t = toks[i]
            if t.kind == "str" and i not in jf.ann_indices:
                parts = [t.value]
                j = i + 1
                while j + 1 < n and toks[j].value == "+" and toks[j + 1].kind == "str" and (j + 1) not in jf.ann_indices:
                    parts.append(toks[j + 1].value)
                    j += 2
                joined = " ".join(parts)
                if SQL_STRING_RE.search(joined):
                    self.add("BE-SQL-001", jf.path, t.line,
                             "手写 SQL 必须写在 Mapper XML；禁止在 Java 字符串中拼接 SQL。")
                i = j
                continue
            i += 1

        # BE-SQL-002: raw SQL fragments in MyBatis-Plus wrappers
        if self.uses_mybatis_plus:
            for i, t in enumerate(toks):
                if t.kind != "id" or t.value not in ("last", "apply", "inSql", "notInSql", "exists", "notExists", "having", "setSql"):
                    continue
                if i == 0 or toks[i - 1].value != ".":
                    continue
                if i + 1 >= n or toks[i + 1].value != "(":
                    continue
                args = split_call_args(toks, i + 1)
                name = t.value
                flagged = False
                if name in ("last", "having", "setSql"):
                    s = first_arg_is_string(args[0]) if args else None
                    flagged = s is not None
                elif name in ("inSql", "notInSql"):
                    s = first_arg_is_string(args[1]) if len(args) >= 2 else None
                    flagged = s is not None
                else:
                    for arg in args:
                        s = first_arg_is_string(arg)
                        if s is not None and SQL_ISH_RE.search(s):
                            flagged = True
                            break
                if flagged:
                    self.add("BE-SQL-002", jf.path, t.line,
                             "禁止在 Wrapper 中拼接原始 SQL 片段（last/apply/inSql/notInSql/exists/having/setSql）；复杂或自定义 SQL 请写 Mapper XML 并使用 #{} 参数。")

        # BE-SQL-003: unconditional wrapper / built-in update or delete
        self._check_unconditional_writes(jf, ann_token_ids)

    def _resolve_mp_receiver(self, recv_tok: Tok, var_types: dict[str, str], is_service_class: bool) -> str:
        if recv_tok.kind != "id":
            return ""
        if recv_tok.value in ("this", "super"):
            return "SERVICE" if is_service_class else ""
        t = var_types.get(recv_tok.value, "")
        if t:
            idents = type_identifiers(t)
            if any(x in ("BaseMapper", "BaseMapperPlus", "MPJBaseMapper") for x in idents) or any(x.endswith("Mapper") for x in idents):
                return "MAPPER"
            if any(x in ("IService", "ServiceImpl") for x in idents) or any(x.endswith(("Service", "ServiceImpl")) for x in idents):
                return "SERVICE"
            if any(x.endswith("Wrapper") or x == "Wrappers" for x in idents):
                return "WRAPPER"
        name = recv_tok.value
        if name in ("baseMapper", "mapper") or name.endswith("Mapper") or "Mapper" in name:
            return "MAPPER"
        if name in ("service", "baseService") or name.endswith(("Service", "ServiceImpl")) or "Service" in name:
            return "SERVICE"
        if "wrapper" in name.lower() or "Wrapper" in name:
            return "WRAPPER"
        return ""

    def _check_unconditional_writes(self, jf: JavaFile, ann_token_ids: set[int]) -> None:
        for cls in jf.classes:
            field_types = {f.name: f.type for f in cls.fields}
            is_service_class = (
                any(x in ("ServiceImpl", "IService") for x in cls.extends + cls.implements)
                or cls.name.endswith(("ServiceImpl", "Service"))
            )
            for m in cls.methods:
                if m.body is None:
                    continue
                body = m.body
                var_types = dict(field_types)
                for p in m.params:
                    var_types[p.name] = p.type
                for i in range(len(body) - 1):
                    if body[i].kind == "id" and body[i + 1].kind == "id":
                        prev = body[i - 1].value if i > 0 else None
                        if prev in (None, ";", "{", "}", "(", ",", "final"):
                            if body[i].value not in (
                                "return", "throw", "else", "case", "new", "instanceof",
                                "public", "private", "protected", "static", "final",
                            ):
                                var_types.setdefault(body[i + 1].value, body[i].value)
                n = len(body)
                i = 0
                while i < n:
                    t = body[i]
                    if id(t) in ann_token_ids or t.kind != "id" or t.value not in ("delete", "remove", "update"):
                        i += 1
                        continue
                    if i + 1 >= n or body[i + 1].value != "(":
                        i += 1
                        continue
                    method = t.value
                    prev = body[i - 1] if i > 0 else None
                    kind = ""
                    if prev is not None and prev.value == ".":
                        if i >= 2 and body[i - 2].kind == "id":
                            kind = self._resolve_mp_receiver(body[i - 2], var_types, is_service_class)
                    elif is_service_class and method in ("remove", "update"):
                        kind = "SERVICE"
                    if not kind:
                        i += 1
                        continue
                    if method == "remove" and kind != "SERVICE":
                        i += 1
                        continue
                    if method == "update" and kind not in ("MAPPER", "SERVICE"):
                        i += 1
                        continue
                    if method == "delete" and kind not in ("MAPPER", "SERVICE"):
                        i += 1
                        continue
                    args = split_call_args(body, i + 1)
                    wrapper_arg: Optional[list[Tok]] = None
                    if method in ("delete", "remove"):
                        if len(args) == 1:
                            wrapper_arg = args[0]
                    elif method == "update":
                        if len(args) == 2:
                            wrapper_arg = args[1]
                        elif len(args) == 1:
                            wrapper_arg = args[0]
                    if wrapper_arg is not None and arg_is_empty_wrapper(wrapper_arg):
                        self.add("BE-SQL-003", jf.path, t.line,
                                 "禁止无条件的 Wrapper/内置更新或删除（delete/remove/update 传入 null 或空 Wrapper）；请补业务键、租户和前置状态条件，或改为 Mapper XML 显式 WHERE。")
                    i += 1

                # chained lambdaUpdate()/lambdaQuery() ... .update()/.remove()/.delete() without condition
                i = 0
                while i < n:
                    t = body[i]
                    if id(t) in ann_token_ids or t.kind != "id" or t.value not in ("lambdaUpdate", "lambdaQuery"):
                        i += 1
                        continue
                    if i + 1 >= n or body[i + 1].value != "(":
                        i += 1
                        continue
                    close = find_matching_token(body, i + 1)
                    if close < 0:
                        break
                    has_condition = False
                    write_tok: Optional[Tok] = None
                    j = close + 1
                    while j + 2 < n and body[j].value == "." and body[j + 1].kind == "id" and body[j + 2].value == "(":
                        mname = body[j + 1].value
                        mclose = find_matching_token(body, j + 2)
                        if mclose < 0:
                            break
                        if mname in WRAPPER_CONDITION_METHODS:
                            has_condition = True
                        if mname in ("update", "remove", "delete"):
                            write_tok = body[j + 1]
                            break
                        j = mclose + 1
                    if write_tok is not None and not has_condition:
                        self.add("BE-SQL-003", jf.path, write_tok.line,
                                 "禁止无条件的 Wrapper/内置更新或删除（lambdaUpdate()/lambdaQuery() 链未加条件就 update/remove）；请补业务键、租户和前置状态条件，或改为 Mapper XML 显式 WHERE。")
                    i = close + 1

    def _check_pagehelper(self, jf: JavaFile) -> None:
        for cls in jf.classes:
            if cls.name in ("PageQuery", "PageHelper", "PageUtils", "PageUtil") or cls.package.endswith(".core.page"):
                continue
            idx = token_sequence_has(cls.body_tokens, ["PageHelper", ".", "startPage", "("])
            if idx is not None:
                self.add("BE-PAGE-001", jf.path, cls.body_tokens[idx].line,
                         "禁止使用 PageHelper.startPage；请统一使用 PageQuery/Page 分页并返回 TableDataInfo/PageResult。")

    # -- XML checks ---------------------------------------------------------

    def check_xml(self) -> None:
        mapper_interfaces = [
            cls for jf in self.java_files for cls in jf.classes
            if cls.kind == "interface" and class_is_mapper(cls)
        ]
        if not self.xml_files and not mapper_interfaces:
            return
        if self.xml_files:
            self.applicable = True
            for r in ("SQL-XML-001", "SQL-XML-002", "SQL-XML-003", "SQL-XML-004", "SQL-XML-005"):
                self.evaluate(r)
        else:
            for r in ("SQL-XML-001", "SQL-XML-002", "SQL-XML-003", "SQL-XML-004", "SQL-XML-005"):
                self.skip(r, "未扫描到 Mapper XML 文件")
        java_fqns = {f"{cls.package}.{cls.name}": cls for jf in self.java_files for cls in jf.classes}
        has_java = bool(self.java_files)
        xml_ids_by_ns: dict[str, set[str]] = {}
        for rel, text, root in self.xml_files:
            masked = mask_xml_comments(text)
            # SQL-XML-001: ${}
            for m in SQL_INTERP_RE.finditer(masked):
                expr = m.group(1).strip()
                if expr in SQL_XML_ALLOWLIST:
                    continue
                line = masked[:m.start()].count("\n") + 1
                self.add("SQL-XML-001", rel, line,
                         "Mapper XML 禁止使用 ${} 拼接（MyBatis-Plus ew 安全片段除外）；请改用 #{} 绑定参数或白名单校验。")
            # SQL-XML-002: SELECT *
            for m in SELECT_STAR_RE.finditer(masked):
                line = masked[:m.start()].count("\n") + 1
                self.add("SQL-XML-002", rel, line,
                         "Mapper XML 避免 SELECT *；请显式列出所需列，减少 IO 并避免表结构变更影响。")
            # SQL-XML-005: DDL in mapper XML
            ddl_masked = mask_quoted_literals(masked)
            ddl_re = re.compile(
                r"(?is)\b(?:CREATE\s+(?:TEMPORARY\s+)?(?:TABLE|DATABASE|SCHEMA|INDEX|VIEW|PROCEDURE|FUNCTION|TRIGGER|EVENT)|"
                r"ALTER\s+TABLE|DROP\s+(?:TEMPORARY\s+)?(?:TABLE|DATABASE|SCHEMA|INDEX|VIEW|PROCEDURE|FUNCTION|TRIGGER|EVENT)|"
                r"TRUNCATE\s+(?:TABLE\s+)?)\b"
            )
            dm = ddl_re.search(ddl_masked)
            if dm:
                line = ddl_masked[:dm.start()].count("\n") + 1
                self.add("SQL-XML-005", rel, line,
                         "Mapper XML 只允许应用 DML（SELECT/INSERT/UPDATE/DELETE）；DDL/迁移脚本必须放在 script/sql 并按迁移规范评审。")
            # SQL-XML-003: update/delete without WHERE
            for node in iter_xml_nodes(root):
                tag = node.tag.lower()
                if tag not in ("update", "delete"):
                    continue
                body = node.text()
                body_no_comments = re.sub(r"(?s)/\*.*?\*/", " ", body)
                body_no_comments = re.sub(r"--[^\n]*", " ", body_no_comments)
                if (node.attrs.get("statementType") or "").upper() == "CALLABLE":
                    continue
                if re.match(r"(?is)^\s*\{?\s*call\b", body_no_comments):
                    continue
                has_where = bool(re.search(r"(?i)\bwhere\b", mask_quoted_literals(body_no_comments)))
                if not has_where:
                    has_where = any(c.tag.lower() == "where" for c in node.children)
                if not has_where:
                    self.add("SQL-XML-003", rel, node.line,
                             "Mapper XML 的 update/delete 必须包含 WHERE 条件，禁止全表更新/删除。")
            # SQL-XML-004: namespace
            if root.tag.lower() != "mapper":
                self.add("SQL-XML-004", rel, root.line,
                         "Mapper XML 根元素必须是 <mapper>。")
                continue
            ns = (root.attrs.get("namespace") or "").strip()
            xml_ids_by_ns.setdefault(ns, set())
            for child in root.children:
                if child.tag.lower() in ("select", "insert", "update", "delete"):
                    sid = (child.attrs.get("id") or "").strip()
                    if sid:
                        xml_ids_by_ns[ns].add(sid)
            if not ns:
                self.add("SQL-XML-004", rel, root.line,
                         "Mapper XML 缺少 namespace；请填写对应 Mapper 接口全限定名。")
            elif has_java:
                target = java_fqns.get(ns)
                if target is None:
                    self.add("SQL-XML-004", rel, root.line,
                             "Mapper XML namespace 未匹配到任何 Java 接口；请核对全限定名。")
                elif target.kind != "interface":
                    self.add("SQL-XML-004", rel, root.line,
                             "Mapper XML namespace 必须指向 Mapper 接口（interface）。")
            else:
                self.skip("SQL-XML-004", "未扫描到 Java 文件，无法核对 namespace")
        # SQL-XML-006: every declared Mapper interface method must have an XML statement
        if has_java:
            self.evaluate("SQL-XML-006")
            for cls in mapper_interfaces:
                fqn = f"{cls.package}.{cls.name}"
                declared = [
                    m for m in cls.methods
                    if m.body is None and not m.is_constructor
                    and not (m.modifiers & {"static", "default", "private"})
                    and m.name not in BUILTIN_MAPPER_METHODS
                ]
                if not declared:
                    continue
                if fqn not in xml_ids_by_ns:
                    self.add("SQL-XML-006", cls.path, cls.line,
                             "Mapper 接口声明了手写 SQL 方法但未找到对应 Mapper XML；手写/自定义 SQL 必须在 Mapper XML 中实现（继承自 BaseMapperPlus 的内置方法除外）。")
                    continue
                ids = xml_ids_by_ns[fqn]
                for m in declared:
                    if m.name not in ids:
                        self.add("SQL-XML-006", cls.path, m.line,
                                 f"Mapper 接口手写方法 {m.name} 未在 Mapper XML 中定义对应语句；自定义/复杂 SQL 必须在 Mapper XML 中实现（继承自 BaseMapperPlus 的内置方法除外）。")
        else:
            self.skip("SQL-XML-006", "未扫描到 Java 文件，无法核对 Mapper 方法覆盖")

    # -- SQL checks ---------------------------------------------------------

    def check_sql(self) -> None:
        if not self.sql_files:
            return
        # Parse statements once; MySQL DDL rules only apply to MySQL-dialect files.
        parsed: list[tuple[str, list[SqlStatement]]] = []
        skipped_dialects: set[str] = set()
        for rel, text in self.sql_files:
            dialect = detect_sql_dialect(text, rel)
            if dialect != "mysql":
                skipped_dialects.add(dialect)
                continue
            stmts = split_sql_statements(text)
            parsed.append((rel, stmts))
        if skipped_dialects:
            self.skip("DB-DIALECT", "跳过非 MySQL 方言 SQL 文件: " + ",".join(sorted(skipped_dialects)))
        if parsed and skipped_dialects:
            self.db_dialect = "mixed"
        elif parsed:
            self.db_dialect = "mysql"
        elif skipped_dialects:
            self.db_dialect = "other"
        create_files = {
            rel for rel, stmts in parsed
            if any(re.match(r"(?is)^CREATE\s+(?:TEMPORARY\s+)?TABLE\b", s.text) for s in stmts)
        }
        has_mig = any(
            re.match(r"(?is)^(?:ALTER\s+TABLE|DROP\s+(?:TEMPORARY\s+)?TABLE|DROP\s+(?:DATABASE|SCHEMA)|TRUNCATE\s+TABLE|DELETE\s+FROM|UPDATE\s+)", s.text)
            for _, stmts in parsed for s in stmts
        )
        if create_files or has_mig:
            self.applicable = True
        design_rules = (
            "DB-DDL-001", "DB-DDL-002", "DB-DDL-003", "DB-DDL-004",
            "DB-DDL-005", "DB-DDL-006", "DB-DDL-007", "DB-DDL-008",
            "DB-DDL-009", "DB-DDL-010", "DB-DDL-012", "DB-DDL-013",
            "DB-DDL-014", "DB-DDL-015",
        )
        if any(self.check_table_design(rel) for rel in create_files):
            for r in design_rules:
                self.evaluate(r)
            if self.require_tenant:
                self.evaluate("DB-DDL-011")
            else:
                self.skip("DB-DDL-011", "已显式 --allow-non-tenant（非租户表例外，需人工确认）")
        elif self.db_mode == "legacy" and create_files:
            for r in design_rules + ("DB-DDL-011",):
                self.skip(r, "legacy 模式跳过历史表结构设计规则")
        if has_mig:
            for r in ("DB-MIG-001", "DB-MIG-002", "DB-MIG-003"):
                self.evaluate(r)

        for rel, stmts in parsed:
            for stmt in stmts:
                self._check_sql_statement(rel, stmt)

    def check_table_design(self, rel: str) -> bool:
        return self.db_mode == "new" or (
            self.db_mode_arg == "auto" and "/script/sql/update/mysql/" in "/" + rel.lower()
        )

    def _check_sql_statement(self, rel: str, stmt: SqlStatement) -> None:
        text = stmt.text
        upper = text.lstrip().upper()
        if upper.startswith("CREATE") and re.match(r"(?is)^CREATE\s+(?:TEMPORARY\s+)?TABLE\b", text):
            try:
                table = parse_create_table(stmt)
            except ValueError:
                self.add("DB-SQL-001", rel, stmt.line,
                         "SQL 语句括号不配对，无法静态检查；请先修正语法。")
                return
            if table is None:
                return
            if self.check_table_design(rel):
                self._check_new_table(rel, table)
            return
        if upper.startswith("ALTER") and re.match(r"(?is)^ALTER\s+TABLE\b", text):
            self._check_alter_table(rel, stmt)
            return
        if re.match(r"(?is)^DROP\s+(?:TEMPORARY\s+)?TABLE\b", text) or re.match(r"(?is)^DROP\s+(?:DATABASE|SCHEMA)\b", text):
            self.add("DB-MIG-003", rel, stmt.line,
                     "禁止在迁移/脚本中直接 DROP TABLE/DATABASE/SCHEMA；请先确认数据归档与回滚方案，或排除历史初始化脚本。")
            return
        if re.match(r"(?is)^TRUNCATE\s+(?:TABLE\s+)?", text):
            self.add("DB-MIG-002", rel, stmt.line,
                     "禁止无条件 TRUNCATE TABLE；请改为带 WHERE 的分批清理并保留审计/回滚方案。")
            return
        if re.match(r"(?is)^DELETE\s+FROM\b", text):
            if not re.search(r"(?i)\bWHERE\b", mask_quoted_literals(text)):
                self.add("DB-MIG-002", rel, stmt.line,
                         "DELETE 必须带 WHERE 条件，禁止无条件删除全表数据。")
            return
        if re.match(r"(?is)^UPDATE\b", text):
            if not re.search(r"(?i)\bWHERE\b", mask_quoted_literals(text)):
                self.add("DB-MIG-002", rel, stmt.line,
                         "UPDATE 必须带 WHERE 条件，禁止无条件更新全表数据。")
            return

    def _check_new_table(self, rel: str, table: SqlTable) -> None:
        if table.like:
            return
        if table.ctas:
            self.add("DB-DDL-010", rel, table.line,
                     "禁止使用 CREATE TABLE ... AS SELECT 直接建表；请显式定义主键、字段、注释与索引。")
            return
        col_names = {c.name.lower() for c in table.columns}
        seen_cols: set[str] = set()
        dup_cols: list[str] = []
        for c in table.columns:
            low = c.name.lower()
            if low in seen_cols and c.name not in dup_cols:
                dup_cols.append(c.name)
            seen_cols.add(low)
        if dup_cols:
            self.add("DB-DDL-013", rel, table.line,
                     "新建表存在重复列名：" + ", ".join(dup_cols[:12]))
        for ref, ref_line in table.index_refs:
            if ref.lower() not in col_names:
                self.add("DB-DDL-012", rel, ref_line,
                         "索引/主键/外键引用了不存在的列：" + ref)
        if not table.pk_columns:
            self.add("DB-DDL-001", rel, table.line,
                     "新建表必须定义 PRIMARY KEY（建议 bigint 雪花主键）。")
        missing_audit = [f for f in AUDIT_FIELDS if f not in col_names]
        if missing_audit:
            self.add("DB-DDL-002", rel, table.line,
                     "新建业务表缺少审计字段：" + ", ".join(missing_audit) + "（统一八字段见 database.md）。")
        # DB-DDL-014: unified common field id
        id_cols = [c for c in table.columns if c.name.lower() == "id"]
        if not id_cols:
            self.add("DB-DDL-014", rel, table.line,
                     "新建业务表缺少通用字段 id（bigint NOT NULL，主键，注释按实体语义填写，如“阅读记录标识”）。")
        else:
            id_col = id_cols[0]
            if id_col.type_base != "bigint":
                self.add("DB-DDL-014", rel, id_col.line,
                         "通用字段 id 必须为 bigint NOT NULL；请按统一字段约定修正。")
            if not id_col.not_null:
                self.add("DB-DDL-014", rel, id_col.line,
                         "通用字段 id 必须为 NOT NULL。")
            if id_col.auto_increment:
                self.add("DB-DDL-014", rel, id_col.line,
                         "id 使用项目雪花 ID 策略（ASSIGN_ID），不得叠加 AUTO_INCREMENT。")
            if table.pk_columns and "id" not in [p.lower() for p in table.pk_columns]:
                self.add("DB-DDL-014", rel, id_col.line,
                         "新建业务表主键应为 id（PRIMARY KEY (id)）。")
        # DB-DDL-015: audit field types
        audit_types = {
            "create_dept": "bigint", "create_by": "bigint", "update_by": "bigint",
            "create_time": "datetime", "update_time": "datetime",
        }
        for fname, expected_type in audit_types.items():
            matches = [c for c in table.columns if c.name.lower() == fname]
            if not matches:
                continue
            col = matches[0]
            if col.type_base != expected_type and col.type_base != "timestamp":
                self.add("DB-DDL-015", rel, col.line,
                         f"审计字段 {fname} 类型应为 {expected_type}（统一字段约定）。")
        if not table.table_comment:
            self.add("DB-DDL-003", rel, table.line,
                     "新建表缺少表 COMMENT；请补充表用途说明。")
        missing_comments = [c.name for c in table.columns if not c.has_comment]
        if missing_comments:
            self.add("DB-DDL-004", rel, table.line,
                     "以下列缺少 COMMENT：" + ", ".join(missing_comments[:12]) +
                     (" 等" if len(missing_comments) > 12 else ""))
        for col in table.columns:
            if is_money_column(col.name):
                if col.type_base in ("float", "double"):
                    self.add("DB-DDL-005", rel, col.line,
                             "金额/费用类字段应使用 decimal(p,2) 及以上精度，禁止 float/double。")
                elif col.type_base in ("decimal", "numeric", "dec", "fixed"):
                    scale = 0
                    if col.type_args:
                        parts = [p.strip() for p in col.type_args.split(",")]
                        if len(parts) >= 2:
                            try:
                                scale = int(parts[1])
                            except ValueError:
                                scale = 0
                    if scale < 2:
                        self.add("DB-DDL-005", rel, col.line,
                                 "金额/费用类字段 decimal 精度不足（scale < 2）；请使用 decimal(p,2) 及以上。")
            if col.type_base == "timestamp":
                self.add("DB-DDL-006", rel, col.line,
                         "时间字段使用 datetime（避免 timestamp 时区转换与 2038 上限）；时区在连接/应用层统一。")
        if table.charset and table.charset.lower() != "utf8mb4":
            self.add("DB-DDL-007", rel, table.line,
                     "新建表字符集应为 utf8mb4（当前：" + table.charset + "）。")
        if table.engine and table.engine.lower() != "innodb":
            self.add("DB-DDL-007", rel, table.line,
                     "新建表存储引擎应为 InnoDB（当前：" + table.engine + "）。")
        if len(table.pk_columns) == 1:
            pk = table.pk_columns[0].lower()
            for col in table.columns:
                if col.name.lower() == pk and col.type_base in ("int", "integer", "mediumint", "smallint", "tinyint"):
                    self.add("DB-DDL-008", rel, col.line,
                             "主键使用 bigint（雪花 ID），避免 int 溢出。")
        del_cols = [c for c in table.columns if c.name.lower() == "del_flag"]
        if not del_cols:
            self.add("DB-DDL-009", rel, table.line,
                     "新建业务表缺少通用字段 del_flag（char(1) NOT NULL DEFAULT '0'，0存在/1删除）。")
        else:
            col = del_cols[0]
            if col.type_base != "char" or col.type_args.replace(" ", "") != "1":
                self.add("DB-DDL-009", rel, col.line,
                         "del_flag 类型应为 char(1)（0存在/1删除），与脚手架和统一字段约定一致。")
            if not col.has_default:
                self.add("DB-DDL-009", rel, col.line,
                         "del_flag 应设置默认值 '0'（逻辑删除默认未删除）。")
            elif col.default_value is not None:
                dv = col.default_value.strip()
                if dv.lower().startswith(("b'", 'b"')):
                    dv = dv[1:]
                dv = dv.strip("'\"")
                if dv.lower() != "0":
                    self.add("DB-DDL-009", rel, col.line,
                             "del_flag 默认值应为 '0'（逻辑删除默认未删除）。")
            if not col.not_null:
                self.add("DB-DDL-009", rel, col.line,
                         "del_flag 应为 NOT NULL，避免出现未定义删除状态。")
        if self.require_tenant:
            tenant_cols = [c for c in table.columns if c.name.lower() == "tenant_id"]
            if not tenant_cols:
                self.add("DB-DDL-011", rel, table.line,
                         "新建业务表必须包含 tenant_id varchar(20) NOT NULL COMMENT '租户编号'；非租户全局表需显式 --allow-non-tenant 并人工确认。")
            else:
                tc = tenant_cols[0]
                if tc.type_base != "varchar" or tc.type_args.replace(" ", "") != "20":
                    self.add("DB-DDL-011", rel, tc.line,
                             "tenant_id 类型必须为 varchar(20) NOT NULL（统一字段约定）。")
                if not tc.not_null:
                    self.add("DB-DDL-011", rel, tc.line,
                             "tenant_id 必须为 NOT NULL，不得写成可选。")

    def _check_alter_table(self, rel: str, stmt: SqlStatement) -> None:
        text = stmt.text
        m = re.match(
            r"(?is)^ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?"
            r"((?:`[^`]+`|[\w$]+)(?:\s*\.\s*(?:`[^`]+`|[\w$]+))?)\s+(.+)$",
            text,
        )
        if not m:
            return
        actions_text = m.group(2)
        base_offset = m.start(2)
        for s, e in split_top_level_sql(actions_text, ","):
            action = actions_text[s:e].strip()
            if not action:
                continue
            action_line = stmt.line + text[:base_offset + s].count("\n")
            upper = action.upper()
            action_masked = mask_quoted_literals(action)
            if re.match(r"^ADD\s+(?:COLUMN\s+)?(?:`[^`]+`|[\w$]+)\s+", action, re.I):
                if re.match(r"^ADD\s+(?:CONSTRAINT|PRIMARY\s+KEY|UNIQUE|INDEX|KEY|FULLTEXT|SPATIAL|FOREIGN\s+KEY|CHECK|PARTITION)\b", upper):
                    continue
                if re.search(r"(?i)\bNOT\s+NULL\b", action_masked) and not re.search(r"(?i)\bDEFAULT\b", action_masked) and not re.search(r"(?i)\bAUTO_INCREMENT\b", action_masked):
                    self.add("DB-MIG-001", rel, action_line,
                             "ALTER TABLE 新增 NOT NULL 列必须提供 DEFAULT（或先加可空列、回填后再改 NOT NULL），避免历史数据/在线变更失败。")
            elif re.match(r"^DROP\s+(?:COLUMN\s+)?(?:`[^`]+`|[\w$]+)\b", action, re.I):
                if re.match(r"^DROP\s+(?:INDEX|KEY|PRIMARY\s+KEY|FOREIGN\s+KEY|CONSTRAINT|PARTITION|CHECK)\b", upper):
                    continue
                self.add("DB-MIG-003", rel, action_line,
                         "禁止在迁移中直接 DROP COLUMN；请先确认数据归档、兼容窗口与回滚方案。")

    # -- result -------------------------------------------------------------

    def run(self) -> dict:
        self.collect()
        self.detect_stack()
        self.check_java()
        self.check_xml()
        self.check_sql()
        self.findings.sort(key=lambda f: (f.path, f.line, f.rule, f.message))
        checked = sum(self.file_counts.values())
        if self.findings:
            status = "fail"
            exit_code = 1
        elif checked == 0 or not self.applicable or not self.rules_evaluated:
            status = "not_applicable"
            exit_code = 3
        else:
            status = "pass"
            exit_code = 0
        result = {
            "profile": PROFILE,
            "status": status,
            "checked": checked,
            "findings": [f.to_dict() for f in self.findings],
            "db_mode": self.db_mode,
            "db_dialect": self.db_dialect,
            "stack": {
                "java": bool(self.java_files),
                "mybatis_plus": self.uses_mybatis_plus,
                "satoken": self.uses_satoken,
                "ruoyi": self.uses_ruoyi,
            },
            "files": dict(self.file_counts),
            "rules_evaluated": sorted(self.rules_evaluated),
            "rules_skipped": dict(sorted(self.rules_skipped.items())),
            "manual_checks": [
                {"id": "MANUAL-01", "item": "Controller/Service 业务边界、跨 Service 事务、自调用失效、幂等/重试语义"},
                {"id": "MANUAL-02", "item": "权限码与菜单/前端按钮一致性、数据权限（@DataPermission）与租户拦截器实际 SQL"},
                {"id": "MANUAL-03", "item": "SQL 索引命中、EXPLAIN、慢查询、N+1、深分页、LIKE 前导模糊与排序白名单"},
                {"id": "MANUAL-04", "item": "数据库时区/排序规则、历史表兼容、逻辑删除/恢复与唯一键冲突、物理删除白名单、迁移回滚与数据归档方案"},
                {"id": "MANUAL-05", "item": "性能基准/并发/容量/回归阈值按独立性能测试规范实测，不在本静态门禁内"},
                {"id": "MANUAL-06", "item": "非 MySQL 方言（Oracle/PostgreSQL 等）DDL、类型与迁移等价性需对应方言人工评审与隔离库演练"},
            ],
        }
        return {"result": result, "exit_code": exit_code}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


class GateArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise GateError(f"参数错误: {message}")


def build_parser() -> GateArgumentParser:
    p = GateArgumentParser(
        prog="check.py",
        description="Backend MVC / Mapper SQL / database design static gate (profile=backend).",
    )
    p.add_argument("--root", required=True, help="后端工程根目录（只读扫描；建议指向包含 pom.xml/build.gradle 的模块或仓库根）")
    p.add_argument("--json", action="store_true", help="stdout 仅输出 JSON 对象")
    p.add_argument("--db-mode", choices=["auto", "new", "legacy"], default="auto",
                   help="数据库检查模式：auto/new/legacy（默认 auto）")
    p.add_argument("--require-tenant", action="store_true",
                   help="兼容旧参数：新建业务表要求 tenant_id（默认已启用）")
    p.add_argument("--allow-non-tenant", action="store_true",
                   help="显式允许非租户全局表不含 tenant_id（例外需人工确认；默认不允许）")
    p.add_argument("--exclude", action="append", default=[],
                   help="排除相对路径 glob（可重复，如 legacy/** 或 **/generated/**）")
    p.add_argument("--max-file-bytes", type=int, default=2_000_000,
                   help="单文件大小上限（默认 2000000 bytes）")
    p.add_argument("--debug", action="store_true", help="异常时向 stderr 输出堆栈")
    return p


def error_result(message: str) -> dict:
    return {
        "profile": PROFILE,
        "status": "error",
        "checked": 0,
        "findings": [],
        "message": message,
    }


def print_human(result: dict) -> None:
    print(f"profile={result.get('profile')} status={result.get('status')} checked={result.get('checked')}")
    if result.get("status") == "error":
        print(f"error: {result.get('message', '')}")
        return
    if result.get("status") == "not_applicable":
        print("not_applicable: 未发现可检查的后端 Java/Mapper XML/SQL DDL 目标")
        return
    print(f"db_mode={result.get('db_mode')} files={result.get('files')}")
    print("rules_evaluated=" + ",".join(result.get("rules_evaluated", [])))
    findings = result.get("findings", [])
    print(f"findings={len(findings)}")
    for f in findings:
        print(f"[{f['rule']}] {f['path']}:{f['line']} {f['message']}")


def main(argv: Optional[list[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    argv = list(sys.argv[1:] if argv is None else argv)
    want_json = "--json" in argv
    debug = "--debug" in argv
    try:
        args = build_parser().parse_args(argv)
        want_json = bool(args.json)
        debug = bool(args.debug)
        root = Path(args.root)
        if not root.exists() or not root.is_dir():
            raise GateError("--root 不存在或不是目录")
        root = root.resolve()
        if args.require_tenant and args.allow_non_tenant:
            raise GateError("--require-tenant 与 --allow-non-tenant 不能同时使用")
        gate = BackendGate(
            root=root,
            db_mode=args.db_mode,
            require_tenant=not args.allow_non_tenant,
            excludes=args.exclude,
            max_file_bytes=args.max_file_bytes,
        )
        out = gate.run()
        result = out["result"]
        code = out["exit_code"]
        if want_json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print_human(result)
        return code
    except GateError as exc:
        result = error_result(str(exc))
        if want_json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # pragma: no cover - defensive
        if debug:
            traceback.print_exc(file=sys.stderr)
        result = error_result(f"内部错误: {type(exc).__name__}")
        if want_json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"error: {type(exc).__name__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
