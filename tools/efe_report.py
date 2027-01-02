#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""EFE human-readable report generator and validator (Python standard library only).

Builds a single-file, self-contained, offline-openable HTML report from existing
machine evidence:

- delivery-outputs.json (or the efe_run draft) -> O01-O10 status, details, evidence
- ui-compare/manifest.json (+ optional ui_compare result JSON) -> side-by-side images
- flow-verification/plan.json + results.json (or flow-evidence.json) -> flow steps
- profile result JSONs (efe-output/profiles/*.json) -> gate verdicts
- report-manifest.json -> custom sections/figures/tables beyond built-in
  evidence (for example a UI compare summary)

Human-facing rules enforced by this tool:
- screenshots are embedded as base64 data URIs with captions and click-to-zoom;
- missing/unreadable/oversized images render explicit "缺失 / 未采集" (or
  "无法内嵌") placeholders, never broken relative links;
- statuses are shown as text badges and separate buckets (pass/fail/blocked/
  not_run/simulated/not_applicable/pending);
- no absolute paths are written into the report; evidence paths are relative
  to --root and only shown as traceability next to rendered content.

The ``--check-report`` mode validates an existing human report (HTML or
Markdown) and fails (exit 1) on non-embedded <img> sources, broken image links,
or bare image paths that are not backed by a rendered image.

Exit codes:
  0  report generated (or check passed)
  1  report generated with --strict and missing evidence (or check found issues)
  2  usage / IO / JSON / path-security error
"""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import html
import json
import re
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

TOOL_NAME = "efe_report"
TOOL_VERSION = "1.0.0"

EXIT_OK = 0
EXIT_ISSUES = 1
EXIT_ERROR = 2

DEFAULT_OUT = "efe-output/human-report.html"
DEFAULT_MAX_IMAGE_BYTES = 4_000_000
DEFAULT_MAX_TOTAL_BYTES = 40_000_000
MAX_TEXT_READ = 65_536
MAX_TEXT_PREVIEW = 4_000
MAX_JSON_READ = 2_000_000
MAX_REPORT_BYTES = 64 * 1024 * 1024

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
TEXT_EXTS = {
    ".md", ".markdown", ".txt", ".log", ".csv", ".tsv", ".json",
    ".diff", ".patch", ".yaml", ".yml", ".xml", ".ini", ".conf", ".sql",
}
IMAGE_TOKEN_RE = re.compile(
    r"[A-Za-z0-9_.\-/\\]+\.(?:png|jpe?g|gif|webp|bmp|svg)(?![A-Za-z0-9_])",
    re.IGNORECASE,
)
MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
MD_LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}

SENSITIVE_PATTERNS: Sequence[Tuple[str, re.Pattern]] = (
    ("private_key", re.compile(r"BEGIN [A-Z ]*PRIVATE KEY")),
    ("bearer_token", re.compile(r"Authorization\s*:\s*Bearer\s+\S+", re.IGNORECASE)),
    ("password_assignment", re.compile(r"\b(?:password|passwd|pwd)\s*[:=]\s*\S+", re.IGNORECASE)),
    ("secret_assignment", re.compile(
        r"\b(?:access_token|api_key|apikey|client_secret|secret|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-.]{8,}",
        re.IGNORECASE,
    )),
    ("private_ip", re.compile(
        r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b"
    )),
    ("jdbc_url", re.compile(r"jdbc:[a-z0-9]+://", re.IGNORECASE)),
)

STATUS_META: Dict[str, Tuple[str, str, str]] = {
    "pass": ("通过", "✓", "pass"),
    "fail": ("失败", "✕", "fail"),
    "blocked": ("阻塞", "■", "blocked"),
    "not_run": ("未测", "○", "not_run"),
    "simulated": ("模拟", "◐", "simulated"),
    "not_applicable": ("不适用", "—", "na"),
    "pending": ("待判定", "?", "pending"),
    "partial": ("部分完成", "◑", "fail"),
    "unknown": ("未知", "·", "unknown"),
}
STATUS_ORDER = ["pass", "fail", "blocked", "not_run", "simulated", "not_applicable", "pending", "partial", "unknown"]


class ReportError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def join_base(base: str, rel: Any) -> Any:
    """Join a delivery-relative evidence path with the delivery profile root."""
    if not isinstance(rel, str) or not rel.strip():
        return rel
    s = rel.strip()
    if not base:
        return s
    return base.rstrip("/") + "/" + s.lstrip("/")


def esc_marked(value: Any) -> str:
    """Escape text and wrap image-path tokens as traceability (data-evidence-path)."""
    s = str(value if value is not None else "")
    out: List[str] = []
    last = 0
    for m in IMAGE_TOKEN_RE.finditer(s):
        out.append(html.escape(s[last:m.start()], quote=True))
        out.append(
            '<span data-evidence-path="1"><code>%s</code></span>'
            % html.escape(m.group(0), quote=True)
        )
        last = m.end()
    out.append(html.escape(s[last:], quote=True))
    return "".join(out)


def status_key(raw: Any) -> str:
    s = str(raw if raw is not None else "").strip().lower().replace("-", "_").replace(" ", "_")
    if s in ("pass", "passed", "ok", "通过", "成功"):
        return "pass"
    if s in ("fail", "failed", "error", "不通过", "失败"):
        return "fail"
    if s in ("blocked", "block", "blocked_tool", "阻塞"):
        return "blocked"
    if s in ("not_run", "notrun", "skipped", "skip", "未测", "未执行", "not_started"):
        return "not_run"
    if s in ("simulated", "mock", "模拟"):
        return "simulated"
    if s in ("not_applicable", "n/a", "na", "不适用"):
        return "not_applicable"
    if s in ("pending", "not_evaluated", "待判定", "未判定", "draft", "待补", "pending_human"):
        return "pending"
    if s in ("partial", "部分完成", "部分"):
        return "partial"
    return "unknown"


def badge_html(raw: Any, label_override: Optional[str] = None) -> str:
    key = status_key(raw)
    label, symbol, cls = STATUS_META[key]
    label = label_override or label
    return (
        '<span class="badge badge-%s"><span class="badge-symbol" aria-hidden="true">%s</span>%s</span>'
        % (esc(cls), esc(symbol), esc(label))
    )


def custom_badge(label: str, cls: str, symbol: str = "•") -> str:
    return (
        '<span class="badge badge-%s"><span class="badge-symbol" aria-hidden="true">%s</span>%s</span>'
        % (esc(cls), esc(symbol), esc(label))
    )


def image_mime(data: bytes) -> Optional[str]:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve(strict=False).relative_to(parent.resolve(strict=False))
        return True
    except ValueError:
        return False


def normalize_rel(value: Any, label: str = "路径") -> str:
    if not isinstance(value, str):
        raise ReportError("E_PATH", "%s 必须是字符串" % label)
    s = value.strip()
    if not s:
        raise ReportError("E_PATH", "%s 为空" % label)
    if any(ch in s for ch in ("\x00", "\n", "\r")):
        raise ReportError("E_PATH_ESCAPE", "%s 含非法字符" % label)
    if s.startswith("\\\\") or s.startswith("//"):
        raise ReportError("E_PATH_ESCAPE", "%s 不允许 UNC/绝对路径: %s" % (label, s))
    if re.match(r"^[A-Za-z]:", s):
        raise ReportError("E_PATH_ESCAPE", "%s 不允许盘符路径: %s" % (label, s))
    s = s.replace("\\", "/")
    if s.startswith("/"):
        raise ReportError("E_PATH_ESCAPE", "%s 不允许绝对路径: %s" % (label, s))
    parts: List[str] = []
    for part in s.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ReportError("E_PATH_ESCAPE", "%s 不允许 .. 越界: %s" % (label, s))
        parts.append(part)
    if not parts:
        raise ReportError("E_PATH", "%s 为空" % label)
    return "/".join(parts)


def resolve_inside(root: Path, rel: str, label: str = "路径") -> Tuple[Path, str]:
    norm = normalize_rel(rel, label)
    cand = (root / norm).resolve(strict=False)
    if not is_within(cand, root):
        raise ReportError("E_PATH_ESCAPE", "%s 解析后越出 --root: %s" % (label, rel))
    return cand, norm


def resolve_cli_inside(root: Path, arg: str, label: str) -> Tuple[Path, str]:
    raw = Path(arg)
    if raw.is_absolute():
        cand = raw.resolve(strict=False)
        if not is_within(cand, root):
            raise ReportError("E_PATH_ESCAPE", "%s 越出 --root: %s" % (label, arg))
        rel = cand.relative_to(root.resolve(strict=False)).as_posix()
        return cand, rel
    return resolve_inside(root, arg, label)


def read_json(path: Path, label: str, max_bytes: int = MAX_JSON_READ) -> Any:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ReportError("E_IO", "无法读取 %s: %s" % (label, exc.__class__.__name__))
    if size > max_bytes:
        raise ReportError("E_IO", "%s 过大（%d 字节，上限 %d）" % (label, size, max_bytes))
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise ReportError("E_JSON", "无法读取 %s: %s" % (label, exc.__class__.__name__))
    try:
        return json.loads(text)
    except Exception as exc:
        raise ReportError("E_JSON", "%s JSON 解析失败: %s" % (label, exc))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1_048_576), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan_sensitive(text: str) -> List[str]:
    hits: List[str] = []
    for name, pattern in SENSITIVE_PATTERNS:
        if pattern.search(text):
            hits.append(name)
    return hits


def md_cell(value: Any) -> str:
    return str(value if value is not None else "").replace("|", "\\|").replace("\n", " ")


CSS = """
:root{
  --bg:#f4f6fa;--card:#ffffff;--ink:#1b2330;--muted:#5b6778;--line:#d9e0ea;
  --pass:#17692f;--pass-bg:#e8f5ec;--fail:#b42318;--fail-bg:#fdecea;
  --blocked:#8a4b08;--blocked-bg:#fff3e0;--notrun:#475467;--notrun-bg:#eef1f5;
  --sim:#6b21a8;--sim-bg:#f3e8ff;--na:#475467;--na-bg:#eef1f5;
  --pending:#0b5cad;--pending-bg:#e7f0fb;--warn:#8a4b08;--warn-bg:#fff7e6;
  --accent:#1f4f8f;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif}
body.no-scroll{overflow:hidden}
a{color:var(--accent)}
.wrap{max-width:1180px;margin:0 auto;padding:24px 20px 64px}
header.report-header{background:linear-gradient(135deg,#17325c,#1f4f8f);color:#fff;border-radius:14px;padding:26px 28px;box-shadow:0 6px 20px rgba(20,40,80,.16)}
header.report-header .eyebrow{font-size:12px;letter-spacing:.12em;text-transform:uppercase;opacity:.82}
header.report-header h1{margin:8px 0 6px;font-size:27px;line-height:1.3}
header.report-header .subtitle{opacity:.92;margin:0 0 14px}
.meta-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px 18px;margin-top:14px}
.meta-item{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);border-radius:9px;padding:8px 11px}
.meta-item .k{font-size:11px;opacity:.8;letter-spacing:.04em}
.meta-item .v{font-size:14px;word-break:break-all;margin-top:2px}
.meta-item .v code{color:#fff;background:rgba(0,0,0,.2)}
nav.toc{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 16px;margin:18px 0;display:flex;flex-wrap:wrap;gap:8px 16px;font-size:14px}
nav.toc a{text-decoration:none;padding:3px 8px;border-radius:6px}
nav.toc a:hover{background:#eef3fb}
section.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px 22px;margin:18px 0;box-shadow:0 2px 8px rgba(25,45,80,.05)}
section.card>h2{margin:0 0 6px;font-size:20px;border-bottom:2px solid #edf1f7;padding-bottom:8px}
section.card>h3{margin:20px 0 8px;font-size:16px}
.lead{color:var(--muted);margin:6px 0 12px}
.badge{display:inline-flex;align-items:center;gap:5px;border-radius:999px;padding:2px 10px;font-size:12.5px;font-weight:600;line-height:1.7;white-space:nowrap;border:1px solid transparent}
.badge-symbol{font-size:11px}
.badge-pass{background:var(--pass-bg);color:var(--pass);border-color:#bfe3c9}
.badge-fail{background:var(--fail-bg);color:var(--fail);border-color:#f3c1bb}
.badge-blocked{background:var(--blocked-bg);color:var(--blocked);border-color:#f0d2a4}
.badge-not_run{background:var(--notrun-bg);color:var(--notrun);border-color:#d3dae4}
.badge-simulated{background:var(--sim-bg);color:var(--sim);border-color:#dcc7f5}
.badge-na{background:var(--na-bg);color:var(--na);border-color:#d3dae4}
.badge-pending{background:var(--pending-bg);color:var(--pending);border-color:#bcd4f2}
.badge-unknown{background:#eef1f5;color:#475467;border-color:#d3dae4}
.badge-missing{background:var(--fail-bg);color:var(--fail);border-color:#f3c1bb}
.badge-neutral{background:#eef1f5;color:#475467;border-color:#d3dae4}
.banner{border-radius:11px;padding:12px 15px;margin:12px 0;border:1px solid var(--line);background:#f8fafc}
.banner-fail{background:var(--fail-bg);border-color:#f3c1bb}
.banner-pass{background:var(--pass-bg);border-color:#bfe3c9}
.banner-pending{background:var(--pending-bg);border-color:#bcd4f2}
.banner-warn{background:var(--warn-bg);border-color:#f0d2a4}
.banner strong{display:block;font-size:15px}
.counts{display:grid;grid-template-columns:repeat(auto-fit,minmax(128px,1fr));gap:10px;margin:12px 0}
.count-card{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:#fbfcfe}
.count-card .n{font-size:22px;font-weight:700;line-height:1.2}
.count-card .l{font-size:12px;color:var(--muted)}
table{width:100%;border-collapse:collapse;margin:10px 0 14px;font-size:13.5px}
th,td{border:1px solid var(--line);padding:7px 9px;vertical-align:top;text-align:left}
th{background:#f1f5fb;font-weight:600}
tr:nth-child(even) td{background:#fafcff}
.table-wrap{overflow-x:auto}
code,pre,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace}
code{background:#eef2f8;padding:1px 5px;border-radius:4px;font-size:12.5px;word-break:break-all}
pre{background:#0f1b2d;color:#e6edf7;border-radius:9px;padding:12px 14px;overflow:auto;font-size:12.5px;line-height:1.55;max-height:420px}
details{border:1px solid var(--line);border-radius:9px;padding:8px 11px;margin:8px 0;background:#fbfcfe}
details>summary{cursor:pointer;font-weight:600}
.evidence-source{font-size:12px;color:var(--muted);word-break:break-all}
.evidence-source code{background:#eef2f8}
.evidence-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;margin:12px 0}
figure.evidence-figure{margin:0;border:1px solid var(--line);border-radius:11px;overflow:hidden;background:#fbfcfe}
figure.evidence-figure img{display:block;width:100%;height:auto;cursor:zoom-in;background:#fff}
figure.evidence-figure figcaption{padding:9px 12px;font-size:12.5px;color:var(--muted);border-top:1px solid var(--line);background:#fff}
figure.evidence-figure figcaption strong{color:var(--ink)}
figure.evidence-figure .figure-note{display:block;margin-top:3px;color:var(--muted)}
figure.evidence-figure.missing{border-style:dashed;border-color:#e2a49d;background:#fff8f7}
.placeholder{padding:22px 16px;text-align:center}
.placeholder .ph-title{font-weight:700;margin:9px 0 4px;color:var(--fail)}
.placeholder .ph-detail{font-size:12.5px;color:var(--muted);margin:3px 0}
.evidence-text summary{font-size:13.5px}
.binary-evidence{border:1px dashed var(--line);border-radius:9px;padding:9px 11px;margin:8px 0;font-size:13px;background:#fbfcfe}
.section-head{display:flex;flex-wrap:wrap;align-items:center;gap:10px;justify-content:space-between}
.item-card{border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:14px 0;background:#fcfdff}
.item-card h3{margin:0 0 4px;font-size:16px}
.item-card .item-meta{color:var(--muted);font-size:12.5px;margin:2px 0 8px}
.kv{display:grid;grid-template-columns:minmax(130px,200px) 1fr;gap:4px 14px;font-size:13.5px;margin:8px 0}
.kv dt{color:var(--muted);font-weight:600}
.kv dd{margin:0;word-break:break-word}
.kv-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px;margin:10px 0}
.kv-card{border:1px solid var(--line);border-radius:9px;padding:9px 11px;background:#fbfcfe;font-size:13px}
.kv-card .k{font-size:11.5px;color:var(--muted)}
.kv-card .v{word-break:break-word;margin-top:2px}
.flow-card{border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:14px 0;background:#fcfdff}
.step-card{border:1px solid var(--line);border-left:4px solid #cbd5e3;border-radius:9px;padding:10px 12px;margin:10px 0;background:#fff}
.step-card.step-pass{border-left-color:#2f9e54}
.step-card.step-fail{border-left-color:#d92d20}
.step-card.step-blocked{border-left-color:#d97706}
.step-card.step-not_run{border-left-color:#98a2b3}
.step-card.step-simulated{border-left-color:#9333ea}
.step-head{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:6px}
.step-head .sid{font-weight:700}
.step-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:8px 14px;font-size:13.5px;margin:6px 0}
.step-grid .k{font-size:11.5px;color:var(--muted)}
.evidence-list{margin:8px 0 0;padding:0;list-style:none}
.evidence-list li{margin:6px 0}
.bullet-list{margin:6px 0 10px;padding-left:20px}
.note{font-size:12.5px;color:var(--muted);margin:6px 0}
.warn-list{color:var(--blocked)}
.lightbox{display:none;position:fixed;inset:0;z-index:999;background:rgba(9,16,28,.9);align-items:center;justify-content:center;flex-direction:column;padding:26px}
.lightbox.open{display:flex}
.lightbox img{max-width:94vw;max-height:82vh;border-radius:8px;box-shadow:0 12px 40px rgba(0,0,0,.45);background:#fff}
.lightbox-caption{color:#fff;margin-top:12px;font-size:14px;max-width:900px;text-align:center}
.lightbox-close{position:absolute;top:16px;right:20px;background:#fff;border:none;border-radius:8px;padding:7px 12px;cursor:pointer;font-weight:700}
footer.report-footer{margin-top:22px;color:var(--muted);font-size:12.5px;border-top:1px solid var(--line);padding-top:12px}
@media print{
  body{background:#fff}
  .wrap{max-width:none;padding:0}
  header.report-header{box-shadow:none;background:#17325c !important;-webkit-print-color-adjust:exact;print-color-adjust:exact}
  nav.toc,.lightbox{display:none !important}
  section.card{break-inside:avoid-page;box-shadow:none}
  figure.evidence-figure{break-inside:avoid}
  details{display:block}
  details>summary{list-style:none}
  details:not([open])>pre{display:block}
}
"""

JS = """
(function(){
  var overlay=document.getElementById('lightbox');
  if(!overlay){return;}
  var img=overlay.querySelector('img');
  var cap=overlay.querySelector('.lightbox-caption');
  function closeBox(){
    overlay.classList.remove('open');
    img.removeAttribute('src');
    cap.textContent='';
    document.body.classList.remove('no-scroll');
  }
  document.addEventListener('click',function(e){
    var t=e.target;
    if(t&&t.classList&&t.classList.contains('zoomable')){
      img.src=t.src;
      img.alt=t.getAttribute('alt')||'';
      cap.textContent=t.getAttribute('alt')||'';
      overlay.classList.add('open');
      document.body.classList.add('no-scroll');
      return;
    }
    if(t===overlay||(t&&t.id==='lightbox-close')){closeBox();}
  });
  document.addEventListener('keydown',function(e){if(e.key==='Escape'){closeBox();}});
})();
"""


def page_head(title: str) -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="zh-CN">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>%s</title>\n"
        "<style>%s</style>\n"
        "</head>\n"
        "<body>\n" % (esc(title), CSS)
    )


class ReportBuilder:
    def __init__(self, root: Path, args: argparse.Namespace):
        self.root = root
        self.args = args
        self.max_image_bytes = max(1, int(args.max_image_bytes))
        self.max_total_bytes = max(1, int(args.max_total_bytes))
        self.total_embedded_bytes = 0
        self.embedded_images = 0
        self.text_evidence_count = 0
        self.figure_seq = 0
        self.media_cache: Dict[str, Tuple[str, Any]] = {}
        self.evidence_index: Dict[str, Dict[str, Any]] = {}
        self.missing: List[Dict[str, str]] = []
        self.not_embedded: List[Dict[str, str]] = []
        self.warnings: List[str] = []
        self.sanitization: List[Dict[str, str]] = []
        self._san_seen: set = set()
        self.sources: Dict[str, Any] = {}

    # ---- metadata / evidence helpers -------------------------------------
    def add_warning(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)

    def register_evidence(self, rel: str, kind: str, state: str, detail: str = "") -> None:
        entry = self.evidence_index.get(rel)
        if entry is None:
            self.evidence_index[rel] = {"path": rel, "kind": kind, "state": state, "detail": detail}
            return
        if entry["state"] == state:
            if detail and detail not in entry["detail"]:
                entry["detail"] = (entry["detail"] + "；" + detail).strip("；")
            return
        priority = {"embedded": 4, "text": 3, "binary": 2, "not_embedded": 2, "missing": 1}
        if priority.get(state, 0) > priority.get(entry["state"], 0):
            entry["state"] = state
            entry["detail"] = detail or entry["detail"]
        entry["kind"] = kind or entry["kind"]

    def record_missing(self, rel: str, reason: str, caption: str = "") -> None:
        item = {"path": rel, "reason": reason}
        if caption:
            item["caption"] = caption
        if item not in self.missing:
            self.missing.append(item)
        self.add_warning("证据缺失：%s（%s）" % (rel, reason))

    def record_not_embedded(self, rel: str, reason: str) -> None:
        item = {"path": rel, "reason": reason}
        if item not in self.not_embedded:
            self.not_embedded.append(item)
        self.add_warning("证据未内嵌：%s（%s）" % (rel, reason))

    def scan_and_record(self, rel: str, text: str) -> None:
        for rule in scan_sensitive(text):
            key = (rel, rule)
            if key in self._san_seen:
                continue
            self._san_seen.add(key)
            self.sanitization.append({"path": rel, "rule": rule})
            self.add_warning("脱敏提醒：%s 文本证据命中敏感模式 %s（已转义显示，请人工复核后再分享）" % (rel, rule))

    def placeholder_html(self, rel: str, caption: str, reason: str, badge_label: str = "缺失 / 未采集") -> str:
        title = caption or "截图缺失"
        return (
            '<figure class="evidence-figure missing" data-missing="1" data-expected-path="%s">'
            '<div class="placeholder">'
            '<span class="badge badge-missing">%s</span>'
            '<p class="ph-title">%s</p>'
            '<p class="ph-detail">期望路径：<span class="evidence-source" data-evidence-path="1"><code>%s</code></span></p>'
            '<p class="ph-detail">%s（不生成坏链接；请补采或更新证据清单）</p>'
            "</div>"
            "<figcaption><strong>%s</strong></figcaption>"
            "</figure>"
            % (esc(rel), esc(badge_label), esc_marked(title), esc(rel), esc_marked(reason), esc_marked(caption or "缺失 / 未采集证据"))
        )

    def render_media(
        self,
        raw_path: Any,
        caption: str = "",
        note: str = "",
        label: str = "证据路径",
    ) -> str:
        rel = normalize_rel(raw_path, label)
        path, rel = resolve_inside(self.root, rel, label)
        if not path.is_file():
            self.register_evidence(rel, "unknown", "missing", "文件不存在")
            self.record_missing(rel, "文件不存在", caption)
            return self.placeholder_html(rel, caption, "文件不存在或尚未采集")
        try:
            size = path.stat().st_size
        except OSError:
            self.register_evidence(rel, "unknown", "missing", "无法读取")
            self.record_missing(rel, "无法读取", caption)
            return self.placeholder_html(rel, caption, "文件无法读取")
        if size == 0:
            self.register_evidence(rel, "unknown", "missing", "空文件")
            self.record_missing(rel, "空文件（0 字节）", caption)
            return self.placeholder_html(rel, caption, "证据文件为空（0 字节）")

        ext = path.suffix.lower()
        cached = self.media_cache.get(rel)
        if cached is not None:
            kind = cached[0]
            if kind == "image":
                mime, b64 = cached[1]
                self.figure_seq += 1
                self.register_evidence(rel, "image", "embedded", "已内嵌 base64 data URI")
                return self._figure_html(rel, mime, b64, caption, note)
            if kind == "text":
                preview = cached[1]
                self.register_evidence(rel, "text", "text", "已展示转义文本摘要")
                return self._text_html(rel, preview, caption)
            if kind == "missing":
                reason = cached[1]
                self.register_evidence(rel, "unknown", "missing", reason)
                self.record_missing(rel, reason, caption)
                return self.placeholder_html(rel, caption, reason)
            if kind == "not_embedded":
                reason = cached[1]
                self.register_evidence(rel, "image", "not_embedded", reason)
                self.record_not_embedded(rel, reason)
                return self.placeholder_html(rel, caption, reason, "无法内嵌")
            if kind == "binary":
                digest = cached[1]
                self.register_evidence(rel, "binary", "binary", "二进制证据（非图片，未内嵌）")
                return self._binary_html(rel, size, digest, caption)

        if ext in IMAGE_EXTS or self._looks_like_image(path):
            if size > self.max_image_bytes:
                reason = "文件过大（%d 字节，单图上限 %d 字节）" % (size, self.max_image_bytes)
                self.media_cache[rel] = ("not_embedded", reason)
                self.register_evidence(rel, "image", "not_embedded", reason)
                self.record_not_embedded(rel, reason)
                return self.placeholder_html(rel, caption, reason, "无法内嵌")
            if self.total_embedded_bytes + size > self.max_total_bytes:
                reason = "报告内嵌总大小超出上限（%d 字节）" % self.max_total_bytes
                self.media_cache[rel] = ("not_embedded", reason)
                self.register_evidence(rel, "image", "not_embedded", reason)
                self.record_not_embedded(rel, reason)
                return self.placeholder_html(rel, caption, reason, "无法内嵌")
            try:
                data = path.read_bytes()
            except OSError:
                reason = "无法读取"
                self.media_cache[rel] = ("missing", reason)
                self.register_evidence(rel, "image", "missing", reason)
                self.record_missing(rel, reason, caption)
                return self.placeholder_html(rel, caption, reason)
            mime = image_mime(data)
            if mime is None:
                reason = "图片格式不受支持（仅支持 PNG/JPEG/GIF/WebP）"
                self.media_cache[rel] = ("missing", reason)
                self.register_evidence(rel, "image", "missing", reason)
                self.record_missing(rel, reason, caption)
                return self.placeholder_html(rel, caption, reason)
            b64 = base64.b64encode(data).decode("ascii")
            self.media_cache[rel] = ("image", (mime, b64))
            self.total_embedded_bytes += size
            self.embedded_images += 1
            self.register_evidence(rel, "image", "embedded", "已内嵌 base64 data URI（%d 字节）" % size)
            self.figure_seq += 1
            return self._figure_html(rel, mime, b64, caption, note)

        if ext in TEXT_EXTS or self._looks_like_text(path):
            try:
                with path.open("rb") as fh:
                    raw = fh.read(MAX_TEXT_READ + 1)
            except OSError:
                reason = "无法读取"
                self.media_cache[rel] = ("missing", reason)
                self.register_evidence(rel, "text", "missing", reason)
                self.record_missing(rel, reason, caption)
                return self.placeholder_html(rel, caption, reason)
            truncated = len(raw) > MAX_TEXT_READ
            text = raw[:MAX_TEXT_READ].decode("utf-8", errors="replace")
            self.scan_and_record(rel, text)
            preview = text[:MAX_TEXT_PREVIEW]
            if truncated or len(text) > MAX_TEXT_PREVIEW:
                preview += "\n…（已截断显示；文件共 %d 字节）" % size
            self.media_cache[rel] = ("text", preview)
            self.text_evidence_count += 1
            self.register_evidence(rel, "text", "text", "已展示转义文本摘要（%d 字节）" % size)
            return self._text_html(rel, preview, caption)

        try:
            digest = sha256_file(path)
        except OSError:
            reason = "无法读取"
            self.media_cache[rel] = ("missing", reason)
            self.register_evidence(rel, "binary", "missing", reason)
            self.record_missing(rel, reason, caption)
            return self.placeholder_html(rel, caption, reason)
        self.media_cache[rel] = ("binary", digest)
        self.register_evidence(rel, "binary", "binary", "二进制证据（非图片，未内嵌，%d 字节）" % size)
        return self._binary_html(rel, size, digest, caption)

    def _looks_like_image(self, path: Path) -> bool:
        try:
            with path.open("rb") as fh:
                head = fh.read(16)
            return image_mime(head) is not None
        except OSError:
            return False

    def _looks_like_text(self, path: Path) -> bool:
        try:
            with path.open("rb") as fh:
                head = fh.read(1024)
        except OSError:
            return False
        if b"\x00" in head:
            return False
        try:
            head.decode("utf-8")
            return True
        except UnicodeDecodeError:
            return False

    def _figure_html(self, rel: str, mime: str, b64: str, caption: str, note: str) -> str:
        alt = caption or rel
        note_html = '<span class="figure-note">%s</span>' % esc_marked(note) if note else ""
        return (
            '<figure class="evidence-figure" data-figure="%d">'
            '<img class="zoomable" src="data:%s;base64,%s" alt="%s" data-source="%s" loading="lazy">'
            "<figcaption><strong>图 %d</strong> %s%s"
            '<span class="evidence-source">来源（可追溯）：<span data-evidence-path="1"><code>%s</code></span></span>'
            "</figcaption>"
            "</figure>"
            % (
                self.figure_seq,
                esc(mime),
                b64,
                esc(alt),
                esc(rel),
                self.figure_seq,
                esc_marked(caption or rel),
                note_html,
                esc(rel),
            )
        )

    def _text_html(self, rel: str, preview: str, caption: str) -> str:
        return (
            '<details class="evidence-text" data-evidence-path="1">'
            "<summary>文本证据：%s <span class=\"evidence-source\" data-evidence-path=\"1\"><code>%s</code></span></summary>"
            "<pre>%s</pre>"
            "</details>"
            % (esc_marked(caption or rel), esc(rel), esc(preview))
        )

    def _binary_html(self, rel: str, size: int, digest: str, caption: str) -> str:
        return (
            '<div class="binary-evidence">%s '
            "<strong>%s</strong> · %d 字节 · SHA-256 <code>%s…</code> · "
            '路径（可追溯）：<span data-evidence-path="1"><code>%s</code></span>'
            "</div>"
            % (
                custom_badge("二进制证据（未内嵌）", "neutral", "▣"),
                esc(caption or rel),
                size,
                esc(digest[:16]),
                esc(rel),
            )
        )


# ---------------------------------------------------------------------------
# Input loaders
# ---------------------------------------------------------------------------

def detect_inputs(root: Path, args: argparse.Namespace) -> Dict[str, Any]:
    found: Dict[str, Any] = {}
    delivery_rel = args.delivery
    if delivery_rel:
        path, rel = resolve_cli_inside(root, delivery_rel, "--delivery")
        if not path.is_file():
            raise ReportError("E_INPUT", "--delivery 不存在: %s" % delivery_rel)
        found["delivery"] = rel
    else:
        for cand in ("delivery-outputs.json", "delivery/delivery-outputs.json", "efe-output/delivery-outputs.draft.json"):
            if (root / cand).is_file():
                found["delivery"] = cand
                break

    ui_rel = args.ui_compare
    if ui_rel:
        path, rel = resolve_cli_inside(root, ui_rel, "--ui-compare")
        if not path.is_file():
            raise ReportError("E_INPUT", "--ui-compare 不存在: %s" % ui_rel)
        found["ui_compare"] = rel
    elif (root / "ui-compare/manifest.json").is_file():
        found["ui_compare"] = "ui-compare/manifest.json"

    if args.ui_result:
        path, rel = resolve_cli_inside(root, args.ui_result, "--ui-result")
        if not path.is_file():
            raise ReportError("E_INPUT", "--ui-result 不存在: %s" % args.ui_result)
        found["ui_result"] = rel
    else:
        for cand in ("efe-output/profiles/ui_compare.json", "ui-compare/result.json"):
            if (root / cand).is_file():
                found["ui_result"] = cand
                break

    flow_arg = args.flow_verification
    if flow_arg:
        path, rel = resolve_cli_inside(root, flow_arg, "--flow-verification")
        if not path.exists():
            raise ReportError("E_INPUT", "--flow-verification 不存在: %s" % flow_arg)
        found["flow"] = rel
    else:
        flow_dir = root / "flow-verification"
        if (flow_dir / "plan.json").is_file() or (flow_dir / "flow-evidence.json").is_file():
            found["flow"] = "flow-verification"

    if args.profile_results:
        path, rel = resolve_cli_inside(root, args.profile_results, "--profile-results")
        if not path.exists():
            raise ReportError("E_INPUT", "--profile-results 不存在: %s" % args.profile_results)
        found["profile_results"] = rel
    elif (root / "efe-output/profiles").is_dir():
        found["profile_results"] = "efe-output/profiles"

    manifests: List[str] = []
    if args.manifest:
        for item in args.manifest:
            path, rel = resolve_cli_inside(root, item, "--manifest")
            if not path.is_file():
                raise ReportError("E_INPUT", "--manifest 不存在: %s" % item)
            manifests.append(rel)
    else:
        for cand in ("report-manifest.json", "human-report-manifest.json"):
            if (root / cand).is_file():
                manifests.append(cand)
                break
    found["manifests"] = manifests
    return found


def load_delivery(root: Path, rel: str) -> Dict[str, Any]:
    path, rel = resolve_inside(root, rel, "--delivery")
    data = read_json(path, rel)
    if not isinstance(data, dict):
        raise ReportError("E_DELIVERY", "%s 顶层必须是对象" % rel)
    items = data.get("outputs")
    mode = "delivery"
    if not isinstance(items, list):
        items = data.get("items")
        mode = "draft"
    if not isinstance(items, list):
        raise ReportError("E_DELIVERY", "%s 缺少 outputs/items 数组" % rel)
    return {
        "path": rel,
        "base": (Path(rel).parent.as_posix() if Path(rel).parent.as_posix() != "." else ""),
        "mode": mode,
        "meta": {
            "version": data.get("version"),
            "head": data.get("head"),
            "generated_at": data.get("generated_at"),
            "owner": data.get("owner"),
            "reviewer": data.get("reviewer"),
            "reviewed_at": data.get("reviewed_at"),
            "review_status": data.get("review_status"),
            "scope": data.get("scope"),
            "report_stage": data.get("report_stage"),
            "notes": data.get("notes"),
        },
        "items": [item for item in items if isinstance(item, dict)],
        "raw": data,
    }


def load_ui_compare(root: Path, manifest_rel: str, result_rel: Optional[str]) -> Dict[str, Any]:
    mpath, manifest_rel = resolve_inside(root, manifest_rel, "--ui-compare")
    manifest = read_json(mpath, manifest_rel)
    if not isinstance(manifest, dict):
        raise ReportError("E_UI_COMPARE", "%s 顶层必须是对象" % manifest_rel)
    cases = manifest.get("cases")
    if not isinstance(cases, list):
        raise ReportError("E_UI_COMPARE", "%s 缺少 cases 数组" % manifest_rel)
    result = None
    result_meta: Dict[str, Any] = {}
    if result_rel:
        rpath, result_rel = resolve_inside(root, result_rel, "--ui-result")
        raw = read_json(rpath, result_rel)
        if not isinstance(raw, dict):
            raise ReportError("E_UI_COMPARE", "%s 顶层必须是对象" % result_rel)
        by_id: Dict[str, Dict[str, Any]] = {}
        for c in raw.get("cases") or []:
            if isinstance(c, dict) and c.get("id"):
                by_id[str(c["id"])] = c
        result = by_id
        result_meta = {
            "path": result_rel,
            "passed": raw.get("passed"),
            "status": raw.get("status"),
            "summary_zh": raw.get("summary_zh") or "",
            "global_errors": raw.get("global_errors") or [],
        }
    return {
        "path": manifest_rel,
        "project": manifest.get("project") or "",
        "defaults": manifest.get("defaults") if isinstance(manifest.get("defaults"), dict) else {},
        "cases": [c for c in cases if isinstance(c, dict)],
        "result": result,
        "result_meta": result_meta,
    }


def load_flow_verification(root: Path, rel: str) -> Dict[str, Any]:
    path, rel = resolve_inside(root, rel, "--flow-verification")
    if path.is_dir():
        plan_path = path / "plan.json"
        results_path = path / "results.json"
        combined_path = path / "flow-evidence.json"
        if plan_path.is_file():
            plan = read_json(plan_path, (Path(rel) / "plan.json").as_posix())
            if not results_path.is_file():
                raise ReportError("E_FLOW", "缺少 %s/results.json" % rel)
            results = read_json(results_path, (Path(rel) / "results.json").as_posix())
            mode = "plan+results"
            plan_rel = (Path(rel) / "plan.json").as_posix()
            results_rel = (Path(rel) / "results.json").as_posix()
        elif combined_path.is_file():
            combined = read_json(combined_path, (Path(rel) / "flow-evidence.json").as_posix())
            plan, results = combined, combined
            mode = "combined"
            plan_rel = results_rel = (Path(rel) / "flow-evidence.json").as_posix()
        else:
            raise ReportError("E_FLOW", "%s 下缺少 plan.json+results.json 或 flow-evidence.json" % rel)
    elif path.suffix.lower() == ".json":
        data = read_json(path, rel)
        if isinstance(data, dict) and isinstance(data.get("flows"), list) and "declared_result" in data:
            plan, results = data, data
            mode = "combined"
            plan_rel = results_rel = rel
        elif isinstance(data, dict) and isinstance(data.get("flows"), list):
            plan = data
            sibling = (path.parent / "results.json")
            if not sibling.is_file():
                raise ReportError("E_FLOW", "缺少同级 results.json")
            results = read_json(sibling, (Path(rel).parent / "results.json").as_posix())
            mode = "plan+results"
            plan_rel = rel
            results_rel = (Path(rel).parent / "results.json").as_posix()
        else:
            raise ReportError("E_FLOW", "%s 不是有效的流程计划/证据文件" % rel)
    else:
        raise ReportError("E_FLOW", "--flow-verification 必须是目录或 JSON 文件")

    if not isinstance(plan, dict) or not isinstance(plan.get("flows"), list):
        raise ReportError("E_FLOW", "流程计划缺少 flows 数组")
    if not isinstance(results, dict) or not isinstance(results.get("flows"), list):
        raise ReportError("E_FLOW", "流程结果缺少 flows 数组")
    return {
        "path": rel,
        "mode": mode,
        "plan_path": plan_rel,
        "results_path": results_rel,
        "project": plan.get("project") or "",
        "plan": plan,
        "results": results,
    }


def load_profile_results(root: Path, rel: str) -> List[Dict[str, Any]]:
    path, rel = resolve_inside(root, rel, "--profile-results")
    entries: List[Dict[str, Any]] = []
    files: List[Tuple[str, Path]] = []
    if path.is_dir():
        for child in sorted(path.glob("*.json")):
            if child.is_file():
                files.append(((Path(rel) / child.name).as_posix(), child))
    elif path.is_file():
        files.append((rel, path))
    else:
        raise ReportError("E_INPUT", "--profile-results 不存在: %s" % rel)
    for file_rel, file_path in files:
        try:
            raw = read_json(file_path, file_rel, max_bytes=1_000_000)
        except ReportError:
            continue
        if not isinstance(raw, dict):
            continue
        if not any(k in raw for k in ("profile", "tool", "status", "passed")):
            continue
        entries.append({"path": file_rel, "data": raw})
    return entries


def load_manifest(root: Path, rel: str) -> Dict[str, Any]:
    path, rel = resolve_inside(root, rel, "--manifest")
    data = read_json(path, rel)
    if not isinstance(data, dict):
        raise ReportError("E_MANIFEST", "%s 顶层必须是对象" % rel)
    sections = data.get("sections")
    if sections is None:
        sections = []
    if not isinstance(sections, list):
        raise ReportError("E_MANIFEST", "%s 的 sections 必须是数组" % rel)
    clean_sections: List[Dict[str, Any]] = []
    for idx, sec in enumerate(sections):
        if not isinstance(sec, dict):
            raise ReportError("E_MANIFEST", "%s sections[%d] 必须是对象" % (rel, idx))
        clean_sections.append(sec)
    notes = data.get("notes")
    if isinstance(notes, str):
        notes = [notes]
    if notes is not None and not isinstance(notes, list):
        raise ReportError("E_MANIFEST", "%s 的 notes 必须是字符串或数组" % rel)
    return {
        "path": rel,
        "title": data.get("title") or "",
        "subtitle": data.get("subtitle") or "",
        "project": data.get("project") or "",
        "version": data.get("version") or "",
        "head": data.get("head") or "",
        "generated_at": data.get("generated_at") or "",
        "owner": data.get("owner") or "",
        "reviewer": data.get("reviewer") or "",
        "scope": data.get("scope") or "",
        "source": data.get("source") or "",
        "notes": [str(n) for n in (notes or [])],
        "sections": clean_sections,
    }


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------

def kv_table(rows: Sequence[Tuple[str, str]]) -> str:
    if not rows:
        return ""
    body = "".join("<tr><th>%s</th><td>%s</td></tr>" % (esc(k), v) for k, v in rows)
    return '<div class="table-wrap"><table class="kv-table"><tbody>%s</tbody></table></div>' % body


def grid_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    if not headers:
        return ""
    head = "".join("<th>%s</th>" % esc(h) for h in headers)
    if not rows:
        return '<div class="table-wrap"><table><thead><tr>%s</tr></thead><tbody><tr><td colspan="%d">无数据</td></tr></tbody></table></div>' % (head, len(headers))
    body_rows = []
    for row in rows:
        cells = []
        for cell in list(row) + [""] * max(0, len(headers) - len(row)):
            if isinstance(cell, dict) and "__html__" in cell:
                cells.append("<td>%s</td>" % cell["__html__"])
            else:
                cells.append("<td>%s</td>" % esc(cell))
        body_rows.append("<tr>%s</tr>" % "".join(cells))
    return '<div class="table-wrap"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (
        head,
        "".join(body_rows),
    )


def bullets(items: Sequence[Any]) -> str:
    if not items:
        return ""
    lis = "".join("<li>%s</li>" % esc_marked(item) for item in items)
    return '<ul class="bullet-list">%s</ul>' % lis


def bullets_marked(items: Sequence[Any]) -> str:
    if not items:
        return ""
    lis = "".join("<li>%s</li>" % esc_marked(item) for item in items)
    return '<ul class="bullet-list">%s</ul>' % lis


def yes_no_badge(value: Any, true_label: str = "是", false_label: str = "否") -> str:
    if value is True:
        return badge_html("pass", true_label)
    if value is False:
        return badge_html("fail", false_label)
    return badge_html("pending", "未填写")


def counts_from_statuses(statuses: Sequence[Any]) -> Dict[str, int]:
    counts = {k: 0 for k in STATUS_ORDER}
    for raw in statuses:
        key = status_key(raw)
        counts[key] = counts.get(key, 0) + 1
    return counts


def overall_from_delivery(delivery: Dict[str, Any], counts: Dict[str, int]) -> Tuple[str, str, str]:
    meta = delivery["meta"]
    bad = counts.get("fail", 0) + counts.get("blocked", 0) + counts.get("not_run", 0) + counts.get("simulated", 0) + counts.get("unknown", 0) + counts.get("partial", 0)
    if bad > 0:
        return (
            "fail",
            "存在失败 / 阻塞 / 未测 / 模拟 / 待判定项（不得宣称验收通过）",
            "有 %d 项不是通过/不适用；请查看下方分列与原因。" % bad,
        )
    review_status = str(meta.get("review_status") or "").strip().lower()
    report_stage = str(meta.get("report_stage") or "").strip().lower()
    if review_status == "rejected":
        return ("fail", "审核已拒绝（不得宣称验收通过）", "review_status=rejected。")
    if review_status != "approved":
        return (
            "pending",
            "阶段报告 / 待独立审核（非验收通过）",
            "review_status=%s；机器材料自洽不等于业务验收。" % (review_status or "未填写"),
        )
    if report_stage == "acceptance":
        return (
            "pass",
            "交付材料自洽（仍需人工验收与合并审批）",
            "O01–O10 为 pass/not_applicable 且 review_status=approved；机器校验不代表业务验收、合并批准或生产放行。",
        )
    return (
        "pending",
        "阶段报告（stage_only，非验收通过）",
        "report_stage=%s；正式验收需 report_stage=acceptance 与完整证据。" % (report_stage or "未填写"),
    )


def render_delivery_details(builder: ReportBuilder, oid: str, details: Dict[str, Any], shown_images: set, base: str = "") -> str:
    parts: List[str] = []
    if not isinstance(details, dict):
        return ""
    consumed = set()

    if isinstance(details.get("module"), dict):
        consumed.add("module")
        mod = details["module"]
        rows = [
            ("模块名称", esc(mod.get("name", ""))),
            ("版本", esc(mod.get("version", ""))),
            ("入口", "<code>%s</code>" % esc(mod.get("entry", ""))),
            ("复现命令", "<code>%s</code>" % esc(mod.get("repro", ""))),
            ("功能范围", esc(mod.get("scope", ""))),
        ]
        parts.append("<h4>系统模块</h4>" + kv_table(rows))

    if isinstance(details.get("api_latency"), dict):
        consumed.add("api_latency")
        api = details["api_latency"]
        approvals = api.get("human_approvals") if isinstance(api.get("human_approvals"), list) else []
        rows = [
            ("报告路径（机器证据）", "<code>%s</code>" % esc(api.get("report_path", ""))),
            ("状态", badge_html(api.get("status"))),
            ("适用性能方案优先", yes_no_badge(api.get("plan_priority"))),
            ("3s 兜底", yes_no_badge(api.get("fallback_3s"))),
            ("逐接口报告", yes_no_badge(api.get("per_interface"))),
            ("人类逐接口授权数", esc(len(approvals))),
        ]
        parts.append("<h4>接口测试（O02 / API-3S）</h4>" + kv_table(rows))
        parts.append('<p class="note">判定优先级：适用生效性能方案 &gt; 人类逐接口授权 &gt; 单次端到端 ≤3000ms 兜底；原始失败不得被均值/P95/重跑抵消。</p>')

    if isinstance(details.get("ui_comparison"), dict):
        consumed.add("ui_comparison")
        ui = details["ui_comparison"]
        rows = [
            ("对比基线", esc_marked(ui.get("baseline", ""))),
            ("是否同状态", yes_no_badge(ui.get("same_state"))),
            ("未验证项", esc(len(ui.get("unverified") or []))),
        ]
        parts.append("<h4>UI 对比（O03）</h4>" + kv_table(rows))
        screens = ui.get("screenshots") if isinstance(ui.get("screenshots"), list) else []
        if screens:
            figs = []
            for idx, shot in enumerate(screens, 1):
                try:
                    rel = normalize_rel(join_base(base, shot), "O03 截图")
                except ReportError as exc:
                    builder.add_warning("O03 截图路径非法：%s" % exc.message)
                    figs.append('<div class="binary-evidence">%s 路径非法：<code>%s</code></div>' % (custom_badge("路径非法", "fail", "✕"), esc(str(shot))))
                    continue
                shown_images.add(rel)
                figs.append(builder.render_media(rel, "O03 截图 %d：%s" % (idx, ui.get("baseline") or "对比基线"), label="O03 截图"))
            parts.append('<div class="evidence-grid">%s</div>' % "".join(figs))
        diffs = ui.get("differences")
        if isinstance(diffs, list) and diffs:
            if all(isinstance(d, dict) for d in diffs):
                rows_d = []
                for d in diffs:
                    rows_d.append([
                        d.get("item") or d.get("id") or "",
                        badge_html(d.get("severity")) if d.get("severity") else "",
                        d.get("note") or d.get("description") or "",
                        str(d.get("evidence") or ""),
                    ])
                parts.append("<h4>差异清单</h4>" + grid_table(["项", "级别", "说明", "证据"], rows_d))
            else:
                parts.append("<h4>差异清单</h4>" + bullets([str(x) for x in diffs]))
        else:
            parts.append('<p class="note">差异清单：无（仍需人工核对布局与业务含义）。</p>')
        unverified = ui.get("unverified")
        if isinstance(unverified, list) and unverified:
            parts.append("<h4>未验证项</h4>" + bullets([str(x) for x in unverified]))

    if isinstance(details.get("flows"), list):
        consumed.add("flows")
        rows = []
        for idx, flow in enumerate(details["flows"]):
            if not isinstance(flow, dict):
                continue
            ev_html = []
            for ev in (flow.get("evidence") or []) if isinstance(flow.get("evidence"), list) else []:
                try:
                    rel = normalize_rel(join_base(base, ev), "O04 证据")
                except ReportError:
                    continue
                if rel.lower().endswith(tuple(IMAGE_EXTS)):
                    shown_images.add(rel)
                ev_html.append(builder.render_media(rel, "O04 证据：%s" % (flow.get("name") or ""), label="O04 证据"))
            rows.append([
                flow.get("name") or "",
                badge_html(flow.get("result")),
                "、".join(str(x) for x in (flow.get("steps") or [])) if isinstance(flow.get("steps"), list) else str(flow.get("steps") or ""),
                flow.get("expected") or "",
                flow.get("actual") or "",
                "".join(ev_html) or "—",
                "、".join(str(x) for x in (flow.get("unverified") or [])) if isinstance(flow.get("unverified"), list) and flow.get("unverified") else "无",
            ])
        if rows:
            parts.append(
                "<h4>流程验证（O04）</h4>"
                + grid_table(["流程", "结果", "步骤", "预期", "实际", "证据", "未验证环节"], rows)
            )

    if isinstance(details.get("usability"), dict):
        consumed.add("usability")
        us = details["usability"]
        parts.append("<h4>可用性评估（O05）</h4>")
        parts.append(kv_table([("评估方法", esc(us.get("assessment_method", "")))]))
        tasks = us.get("user_tasks") if isinstance(us.get("user_tasks"), list) else []
        rows = []
        for task in tasks:
            if not isinstance(task, dict):
                continue
            ev_html = []
            for ev in (task.get("evidence") or []) if isinstance(task.get("evidence"), list) else []:
                try:
                    rel = normalize_rel(join_base(base, ev), "O05 证据")
                except ReportError:
                    continue
                ev_html.append(builder.render_media(rel, "O05 证据", label="O05 证据"))
            rows.append([
                task.get("task") or "",
                yes_no_badge(task.get("completed"), "已完成", "未完成"),
                "、".join(str(x) for x in (task.get("blockers") or [])) or "无",
                "、".join(str(x) for x in (task.get("limits") or [])) or "无",
                "".join(ev_html) or "—",
            ])
        if rows:
            parts.append(grid_table(["用户任务", "是否完成", "阻塞", "限制", "证据"], rows))

    if isinstance(details.get("risks"), list):
        consumed.add("risks")
        rows = []
        for risk in details["risks"]:
            if isinstance(risk, dict):
                rows.append([
                    risk.get("risk") or "",
                    risk.get("basis") or "",
                    risk.get("impact") or "",
                    risk.get("mitigation") or "",
                    risk.get("owner") or "",
                    risk.get("retest") or "",
                ])
        if rows:
            parts.append("<h4>风险评估（O06）</h4>" + grid_table(["风险", "依据", "影响", "应对", "负责人", "复验"], rows))
    if details.get("none_declared") is True:
        consumed.add("none_declared")
        parts.append("<h4>无风险声明</h4>" + kv_table([("理由", esc(details.get("rationale", "")))]))

    if isinstance(details.get("trust_curve"), dict):
        consumed.add("trust_curve")
        models = details["trust_curve"].get("models") if isinstance(details["trust_curve"].get("models"), list) else []
        rows = []
        for m in models:
            if not isinstance(m, dict):
                continue
            rows.append([
                m.get("model") or "",
                m.get("task") or "",
                m.get("stage") or "",
                m.get("sample_size", ""),
                yes_no_badge(m.get("data_sufficient")),
                m.get("trend") or "",
                m.get("upgrade_basis") or "",
                yes_no_badge(m.get("human_confirmed")),
                yes_no_badge(m.get("auto_privilege_change")),
                m.get("insufficient_data_note") or "",
            ])
        if rows:
            parts.append(
                "<h4>模型信任曲线（O07）</h4>"
                + grid_table(
                    ["模型", "任务", "阶段", "样本量", "数据充分", "趋势", "升级依据", "人类确认", "自动升权", "缺数据说明"],
                    rows,
                )
            )

    if isinstance(details.get("rsi"), list):
        consumed.add("rsi")
        state_labels = {"proposed": ("待落地", "pending", "○"), "landed": ("已落地", "pending", "◐"), "verified": ("已验证", "pass", "✓")}
        rows = []
        for item in details["rsi"]:
            if not isinstance(item, dict):
                continue
            state = str(item.get("state") or "")
            label, cls, sym = state_labels.get(state, (state or "未知", "unknown", "·"))
            ev_html = []
            for ev in (item.get("evidence") or []) if isinstance(item.get("evidence"), list) else []:
                try:
                    rel = normalize_rel(join_base(base, ev), "O08 证据")
                except ReportError:
                    continue
                ev_html.append(builder.render_media(rel, "O08 证据", label="O08 证据"))
            rows.append([
                item.get("defect") or "",
                item.get("root_cause") or "",
                item.get("fence_change") or "",
                item.get("retest") or "",
                custom_badge(label, cls, sym),
                item.get("verified_by") or "—",
                "".join(ev_html) or "—",
            ])
        if rows:
            parts.append(
                "<h4>RSI 自循环优化建议（O08）</h4>"
                + grid_table(["缺陷", "根因", "围栏改动", "复验", "状态", "验证人", "证据"], rows)
            )

    if isinstance(details.get("human_actions"), list):
        consumed.add("human_actions")
        rows = []
        for action in details["human_actions"]:
            if not isinstance(action, dict):
                continue
            rows.append([
                action.get("reason") or "",
                action.get("suggestion") or "",
                action.get("decision_needed") or "",
                action.get("owner") or "",
                yes_no_badge(action.get("human_confirmed")),
                action.get("human_opinion") or "—",
                action.get("confirmed_by") or "—",
            ])
        if rows:
            parts.append(
                "<h4>需要人类优化建议（O09）</h4>"
                + grid_table(["原因", "建议", "待确认决定", "owner", "人类确认", "人类意见", "确认人"], rows)
            )

    if isinstance(details.get("patch"), dict):
        consumed.add("patch")
        patch = details["patch"]
        rows: List[Tuple[str, str]] = []
        for key, label in (
            ("discovery", "本项目发现"),
            ("minimal_repro", "脱敏最小反例"),
            ("regression_case", "回归用例"),
            ("rule_change", "规则/模板/检查器改动"),
            ("retest", "复验"),
            ("local_patch", "本地 patch"),
            ("public_repo", "公开仓"),
            ("pr_url", "PR 链接"),
            ("merge_status", "合并状态"),
            ("base", "base"),
            ("head", "head"),
            ("version", "版本"),
            ("review_status", "审核状态"),
            ("upstream_access", "上游访问路径"),
            ("absorption", "后续吸收"),
        ):
            val = patch.get(key)
            if val in (None, ""):
                continue
            if key in ("merge_status", "review_status", "upstream_access"):
                rows.append((label, badge_html(val, str(val))))
            elif key == "pr_url" and isinstance(val, str) and val.startswith("https://"):
                rows.append((label, '<a href="%s" rel="noopener noreferrer">%s</a>' % (esc(val), esc(val))))
            elif key in ("minimal_repro", "regression_case", "local_patch"):
                rows.append((label, "<code>%s</code>" % esc(val)))
            else:
                rows.append((label, esc(val)))
        rows.append(("local_patch_is_not_pr", yes_no_badge(patch.get("local_patch_is_not_pr"))))
        rows.append(("pr_submitted", yes_no_badge(patch.get("pr_submitted"))))
        rows.append(("pr_url_backfill", esc(patch.get("pr_url_backfill", ""))))
        san = patch.get("sanitization") if isinstance(patch.get("sanitization"), dict) else {}
        rows.append(("脱敏核对", "%s %s" % (yes_no_badge(san.get("checked")), esc(san.get("notes", "")))))
        parts.append("<h4>上游回馈 patch / PR（O10）</h4>" + kv_table(rows))

    if isinstance(details.get("observed"), dict):
        consumed.add("observed")
        obs = details["observed"]
        rows = [
            ("profile", esc(obs.get("profile", ""))),
            ("状态", badge_html(obs.get("status"))),
            ("checked", esc(obs.get("checked", ""))),
            ("findings", esc(obs.get("findings_count", ""))),
            ("摘要", esc(obs.get("raw_summary_zh", ""))),
        ]
        parts.append("<h4>观察到的 profile 结果（草稿）</h4>" + kv_table(rows))

    leftovers = {k: v for k, v in details.items() if k not in consumed}
    if leftovers:
        parts.append(
            '<details><summary>其他结构化字段（JSON）</summary><pre data-evidence-path="1">%s</pre></details>'
            % esc(json.dumps(leftovers, ensure_ascii=False, indent=2))
        )
    return "".join(parts)


def render_delivery_section(builder: ReportBuilder, delivery: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    items = delivery["items"]
    counts = counts_from_statuses([item.get("status") for item in items])
    rows = []
    for item in items:
        oid = str(item.get("id") or "")
        reason = str(item.get("reason") or "")
        owner = str(item.get("owner") or "")
        reason_text = reason
        if owner:
            reason_text = (reason_text + "；" if reason_text else "") + "owner：%s" % owner
        if not reason_text:
            reason_text = "—"
        rows.append([
            oid,
            item.get("title") or "",
            {"__html__": badge_html(item.get("status"))},
            {"__html__": esc_marked(item.get("summary") or "")},
            {"__html__": esc_marked(reason_text)},
        ])
    out = ['<section class="card" id="delivery">']
    out.append('<div class="section-head"><h2>O01–O10 交付输出（人类可读视图）</h2>%s</div>' % badge_html("pass" if counts["fail"] == 0 and counts["blocked"] == 0 and counts["not_run"] == 0 and counts["simulated"] == 0 else "fail", "分列统计"))
    out.append('<p class="lead">机器索引保持原样（<code>%s</code>）；本节是人类阅读视图：状态徽标分列、摘要、原因/owner 与证据渲染。</p>' % esc(delivery["path"]))
    if delivery["mode"] == "draft":
        out.append('<div class="banner banner-warn"><strong>自动草稿（draft）</strong>本文件由 efe_run 生成，O01–O10 均为 not_run；不得当作验收通过。</div>')
    out.append(grid_table(["ID", "交付输出", "状态", "摘要", "原因 / 缺口 / owner"], rows))
    for item in items:
        oid = str(item.get("id") or "")
        out.append('<div class="item-card" id="item-%s">' % esc(oid))
        out.append('<div class="section-head"><h3>%s %s</h3>%s</div>' % (esc(oid), esc(item.get("title") or ""), badge_html(item.get("status"))))
        if item.get("summary"):
            out.append('<p class="lead">%s</p>' % esc_marked(item.get("summary")))
        meta_bits = []
        if item.get("reason"):
            meta_bits.append("原因 / 缺口：%s" % esc_marked(item.get("reason")))
        if item.get("owner"):
            meta_bits.append("owner：%s" % esc_marked(item.get("owner")))
        if meta_bits:
            out.append('<p class="item-meta">%s</p>' % "；".join(meta_bits))
        shown_images: set = set()
        details_html = render_delivery_details(builder, oid, item.get("details") or {}, shown_images, base=delivery.get("base", ""))
        if details_html:
            out.append(details_html)
        evidence = item.get("evidence")
        if isinstance(evidence, str):
            evidence = [evidence]
        if isinstance(evidence, list) and evidence:
            out.append("<h4>证据（人类可读渲染）</h4>")
            ev_parts = []
            for ev in evidence:
                try:
                    rel = normalize_rel(join_base(delivery.get("base", ""), ev), "%s.evidence" % oid)
                except ReportError as exc:
                    builder.add_warning("%s 证据路径非法：%s" % (oid, exc.message))
                    ev_parts.append('<div class="binary-evidence">%s 路径非法：<code>%s</code></div>' % (custom_badge("路径非法", "fail", "✕"), esc(str(ev))))
                    continue
                if rel in shown_images:
                    continue
                ev_parts.append(builder.render_media(rel, "%s 证据" % oid, label="%s.evidence" % oid))
            if ev_parts:
                out.append("".join(ev_parts))
        out.append("</div>")
    out.append("</section>")
    return "".join(out), {"counts": counts, "total": len(items)}


def render_ui_section(builder: ReportBuilder, ui: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    cases = ui["cases"]
    result = ui["result"]
    meta = ui["result_meta"]
    case_statuses: List[Any] = []
    for c in cases:
        cid = str(c.get("id") or "")
        if result is not None:
            r = result.get(cid)
            case_statuses.append(r.get("status") if isinstance(r, dict) else "unknown")
        else:
            case_statuses.append("pending")
    counts = counts_from_statuses(case_statuses)
    gate_status = "pending"
    if result is not None:
        passed = meta.get("passed")
        if passed is True:
            gate_status = "pass"
        elif passed is False:
            gate_status = "fail"
        elif meta.get("status"):
            gate_status = meta.get("status")
    out = ['<section class="card" id="ui-compare">']
    out.append('<div class="section-head"><h2>UI 对比（O03 · 同状态参考图 vs 实装图）</h2>%s</div>' % badge_html(gate_status, "门禁通过" if gate_status == "pass" else ("门禁未通过" if gate_status == "fail" else "待判定")))
    out.append('<p class="lead">清单：<code>%s</code>；%s 个用例。参考图与实装图均内嵌渲染，缺失显示明确占位；像素一致不等于业务流程、交互或权限通过。</p>' % (esc(ui["path"]), esc(len(cases))))
    if result is not None:
        out.append('<div class="banner banner-%s"><strong>ui_compare 门禁结果：%s</strong>%s</div>' % (
            "pass" if gate_status == "pass" else ("fail" if gate_status == "fail" else "pending"),
            esc_marked(meta.get("summary_zh") or ("通过" if gate_status == "pass" else "未通过" if gate_status == "fail" else "待判定")),
            ("；全局错误：" + "；".join(esc_marked(e) for e in (meta.get("global_errors") or []))) if meta.get("global_errors") else "",
        ))
    else:
        out.append('<div class="banner banner-pending"><strong>未提供 ui_compare 门禁结果</strong>本节只展示清单与图片；状态显示“待判定”，不得据此宣称通过。运行 <code>python3 profiles/ui_compare/check.py --root &lt;项目根&gt; --json</code> 后可提供结果 JSON。</div>')
    out.append(
        '<div class="counts">%s</div>'
        % "".join(
            '<div class="count-card"><div class="n">%d</div><div class="l">%s</div></div>' % (counts[k], STATUS_META[k][0])
            for k in ("pass", "fail", "blocked", "pending")
        )
    )
    defaults = ui.get("defaults") or {}
    for c in cases:
        cid = str(c.get("id") or "")
        title = c.get("title") or cid
        r = result.get(cid) if isinstance(result, dict) else None
        cstatus = (r or {}).get("status") if isinstance(r, dict) else "pending"
        out.append('<div class="item-card" id="ui-case-%s">' % esc(cid))
        out.append('<div class="section-head"><h3>%s <span class="evidence-source"><code>%s</code></span></h3>%s</div>' % (esc(title), esc(cid), badge_html(cstatus)))
        threshold = c.get("max_diff_ratio", defaults.get("max_diff_ratio"))
        rows = [
            ("状态说明", esc(c.get("state") or "")),
            ("视口", esc(c.get("viewport") or "")),
            ("阈值 max_diff_ratio", esc(threshold) if threshold is not None else "缺失（无显式阈值）"),
        ]
        if isinstance(r, dict):
            for key, label in (("raw_diff_ratio", "原始差异比例"), ("approved_diff_ratio", "已签认差异比例"), ("unapproved_diff_ratio", "未签认差异比例")):
                if r.get(key) is not None:
                    try:
                        rows.append((label, "%.6f（%.4f%%）" % (float(r[key]), float(r[key]) * 100)))
                    except (TypeError, ValueError):
                        rows.append((label, esc(r[key])))
            dims = r.get("dimensions")
            if isinstance(dims, dict):
                rows.append(("图片尺寸", "参考 %s / 实装 %s" % (esc(dims.get("reference", "")), esc(dims.get("actual", "")))))
            if r.get("errors"):
                rows.append(("错误", "；".join(esc_marked(e) for e in r.get("errors"))))
            if r.get("warnings"):
                rows.append(("提醒", "；".join(esc_marked(e) for e in r.get("warnings"))))
            if r.get("summary_zh"):
                rows.append(("工具摘要", esc_marked(r.get("summary_zh"))))
        out.append(kv_table(rows))
        pair = []
        for key, label, caption in (
            ("reference", "基线参考图", "参考图（基线）"),
            ("actual", "实装截图", "实装图（新端）"),
        ):
            val = c.get(key)
            if val:
                pair.append(builder.render_media(val, "%s · %s · %s · %s" % (caption, title, c.get("state") or "", c.get("viewport") or ""), label="ui-compare.%s" % key))
            else:
                pair.append(builder.placeholder_html("（未填写 %s 路径）" % key, "%s · %s" % (caption, title), "清单缺少 %s 字段" % key))
        out.append('<div class="evidence-grid">%s</div>' % "".join(pair))
        approvals = c.get("approved_differences")
        if isinstance(approvals, list) and approvals:
            arows = []
            for a in approvals:
                if not isinstance(a, dict):
                    continue
                region = a.get("region")
                region_text = json.dumps(region, ensure_ascii=False) if not isinstance(region, str) else region
                arows.append([
                    a.get("id") or "",
                    region_text,
                    a.get("reason") or "",
                    a.get("approved_by") or "",
                    a.get("approved_at") or "",
                    a.get("ticket") or "—",
                    a.get("evidence") or "—",
                ])
            out.append("<h4>人工签认差异</h4>" + grid_table(["id", "区域", "理由", "签认人", "签认时间", "工单", "证据"], arows))
            ev_paths = [a.get("evidence") for a in approvals if isinstance(a, dict) and a.get("evidence")]
            for ev in ev_paths:
                try:
                    out.append(builder.render_media(ev, "签认证据", label="ui-compare.approval.evidence"))
                except ReportError as exc:
                    builder.add_warning("签认证据路径非法：%s" % exc.message)
        out.append('<p class="note">注意：图片对比只验证视觉像素一致性与签认差异可追溯，不等于业务流程、交互、权限或可用性通过；布局与业务含义仍需人工/独立视觉复审。</p>')
        out.append("</div>")
    out.append("</section>")
    return "".join(out), {"counts": counts, "total": len(cases), "gate_status": gate_status}


def render_flow_section(builder: ReportBuilder, flow: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    plan_flows = [f for f in flow["plan"].get("flows", []) if isinstance(f, dict)]
    result_flows = [f for f in flow["results"].get("flows", []) if isinstance(f, dict)]
    results_by_id = {str(f.get("id") or ""): f for f in result_flows}
    plan_ids = {str(f.get("id") or "") for f in plan_flows}
    step_statuses: List[Any] = []
    out = ['<section class="card" id="flow-verification">']
    out.append('<div class="section-head"><h2>流程验证（O04 · 计划 / 结果 / 证据）</h2>%s</div>' % badge_html("pending", "证据展示"))
    out.append('<p class="lead">计划：<code>%s</code>；结果：<code>%s</code>（模式：%s）。逐步展示动作、预期、实际、状态徽标与证据渲染；缺失证据显示明确占位。</p>' % (
        esc(flow["plan_path"]), esc(flow["results_path"]), esc(flow["mode"])
    ))
    for pf in plan_flows:
        fid = str(pf.get("id") or "")
        title = pf.get("title") or fid
        rf = results_by_id.get(fid) or {}
        rsteps = {str(s.get("id") or ""): s for s in (rf.get("steps") or []) if isinstance(s, dict)}
        psteps = [s for s in (pf.get("steps") or []) if isinstance(s, dict)]
        flow_statuses = []
        for ps in psteps:
            sid = str(ps.get("id") or "")
            rs = rsteps.get(sid)
            if rs is None:
                flow_statuses.append("not_run")
            elif rs.get("simulated") is True or rs.get("mock") is True or status_key(rs.get("status")) == "simulated":
                flow_statuses.append("simulated")
            else:
                flow_statuses.append(status_key(rs.get("status")))
        step_statuses.extend(flow_statuses)
        if not psteps:
            flow_key = status_key(rf.get("declared_status") or rf.get("status") or "not_run")
        elif any(s == "fail" for s in flow_statuses):
            flow_key = "fail"
        elif any(s == "blocked" for s in flow_statuses):
            flow_key = "blocked"
        elif any(s == "simulated" for s in flow_statuses):
            flow_key = "simulated"
        elif any(s in ("not_run", "pending", "unknown") for s in flow_statuses):
            flow_key = "not_run"
        else:
            flow_key = "pass"
        if rf.get("declared_status") and status_key(rf.get("declared_status")) != flow_key:
            flow_note = "声明状态 %s 与实际步骤分列不一致" % rf.get("declared_status")
        else:
            flow_note = ""
        out.append('<div class="flow-card" id="flow-%s">' % esc(fid))
        out.append('<div class="section-head"><h3>%s <span class="evidence-source"><code>%s</code></span></h3>%s</div>' % (
            esc(title), esc(fid), badge_html(flow_key)
        ))
        meta_rows = [
            ("必需流程", yes_no_badge(pf.get("required", True))),
            ("前提条件", esc("；".join(str(x) for x in (pf.get("preconditions") or [])) or "无")),
        ]
        if flow_note:
            meta_rows.append(("提示", esc_marked(flow_note)))
        out.append(kv_table(meta_rows))
        if not rf:
            out.append('<div class="banner banner-warn"><strong>结果文件缺少该流程</strong>按未测处理；请补执行并写入 results.json。</div>')
        for ps in psteps:
            sid = str(ps.get("id") or "")
            rs = rsteps.get(sid) or {}
            raw_status = rs.get("status") if rs else None
            if rs.get("simulated") is True or rs.get("mock") is True or status_key(raw_status) == "simulated":
                skey = "simulated"
            else:
                skey = status_key(raw_status) if rs else "not_run"
            out.append('<div class="step-card step-%s" id="flow-%s-step-%s">' % (esc(skey), esc(fid), esc(sid)))
            out.append('<div class="step-head"><span class="sid">%s</span>%s%s</div>' % (
                esc(sid), badge_html(skey), (custom_badge("必需", "neutral", "•") if ps.get("required", True) else custom_badge("可选", "neutral", "•"))
            ))
            out.append(
                '<div class="step-grid">'
                '<div><div class="k">动作</div><div>%s</div></div>'
                '<div><div class="k">预期</div><div>%s</div></div>'
                '<div><div class="k">实际</div><div>%s</div></div>'
                "</div>"
                % (
                    esc(ps.get("action") or ""),
                    esc(ps.get("expected") or ""),
                    esc(rs.get("actual") or ("（结果缺失，未测）" if not rs else "—")),
                )
            )
            ev_list = []
            ev = rs.get("evidence")
            items: List[Any] = []
            if isinstance(ev, list):
                items = ev
            elif isinstance(ev, dict):
                items = [ev]
            elif isinstance(ev, str) and ev.strip():
                items = [ev]
            if items:
                out.append('<div class="k">证据（人类可读渲染）</div>')
                for item in items:
                    path_val = item.get("path") if isinstance(item, dict) else item
                    if not isinstance(path_val, str) or not path_val.strip():
                        continue
                    try:
                        rel = normalize_rel(path_val, "flow 证据")
                    except ReportError as exc:
                        builder.add_warning("流程证据路径非法：%s" % exc.message)
                        ev_list.append('<div class="binary-evidence">%s 路径非法：<code>%s</code></div>' % (custom_badge("路径非法", "fail", "✕"), esc(str(path_val))))
                        continue
                    ev_list.append(builder.render_media(rel, "流程 %s / 步骤 %s 证据" % (fid, sid), label="flow.evidence"))
            else:
                if rs and skey == "pass":
                    ev_list.append('<div class="binary-evidence">%s 该步骤声明 pass 但未提供证据路径；flow_verify 会判定不通过。</div>' % custom_badge("缺少证据", "fail", "✕"))
                else:
                    ev_list.append('<p class="note">该步骤未提供证据路径。</p>')
            out.append("".join(ev_list))
            out.append("</div>")
        out.append("</div>")
    extra_flows = [rf for rf in result_flows if str(rf.get("id") or "") not in plan_ids]
    for rf in extra_flows:
        fid = str(rf.get("id") or "")
        out.append('<div class="flow-card"><div class="section-head"><h3>计划外流程 <span class="evidence-source"><code>%s</code></span></h3>%s</div><p class="note">该流程出现在 results 中但不在 plan 中；flow_verify 会报 unexpected_flow。</p></div>' % (esc(fid), badge_html(rf.get("declared_status") or rf.get("status") or "unknown")))
    if not plan_flows:
        out.append('<p class="note">计划中没有任何流程。</p>')
    counts = counts_from_statuses(step_statuses)
    out.append('<div class="counts">%s</div>' % "".join(
        '<div class="count-card"><div class="n">%d</div><div class="l">%s</div></div>' % (counts[k], STATUS_META[k][0])
        for k in ("pass", "fail", "blocked", "not_run", "simulated")
    ))
    out.append('<p class="note">注意：本报告只展示计划/结果/证据；流程覆盖是否充分、证据业务含义是否真实仍需人工审核（可配合 <code>profiles/flow_verify/check.py</code> 门禁结果）。</p>')
    out.append("</section>")
    return "".join(out), {"counts": counts, "total": len(plan_flows)}


def render_profiles_section(builder: ReportBuilder, entries: List[Dict[str, Any]]) -> Tuple[str, Dict[str, Any]]:
    out = ['<section class="card" id="profiles">']
    out.append('<div class="section-head"><h2>Profile 门禁结果</h2>%s</div>' % badge_html("pending", "机器结果"))
    out.append('<p class="lead">来自已保存的 profile 结果 JSON（机器判定保持原样）；本节把状态、摘要与 findings 转成人类可读表格。</p>')
    rows = []
    statuses = []
    for entry in entries:
        d = entry["data"]
        name = str(d.get("profile") or d.get("tool") or entry["path"])
        status = d.get("status") if d.get("status") is not None else ("pass" if d.get("passed") is True else "fail" if d.get("passed") is False else "unknown")
        statuses.append(status)
        findings = d.get("findings") if isinstance(d.get("findings"), list) else []
        summary = d.get("summary_zh") or d.get("summary", "")
        if isinstance(summary, dict):
            summary = json.dumps(summary, ensure_ascii=False)
        rows.append([
            name,
            {"__html__": badge_html(status)},
            d.get("checked", "—"),
            len(findings),
            summary or "—",
            entry["path"],
        ])
    if rows:
        out.append(grid_table(["profile / 工具", "状态", "checked", "findings 数", "中文摘要", "结果文件"], rows))
    else:
        out.append('<p class="note">未发现可用的 profile 结果 JSON。</p>')
    for entry in entries:
        d = entry["data"]
        name = str(d.get("profile") or d.get("tool") or entry["path"])
        findings = d.get("findings") if isinstance(d.get("findings"), list) else []
        errors = d.get("errors") if isinstance(d.get("errors"), list) else []
        if findings or errors or d.get("summary_zh"):
            out.append('<details><summary>%s 详情（%s）</summary>' % (esc(name), esc(entry["path"])))
            if d.get("summary_zh"):
                out.append("<p>%s</p>" % esc(d.get("summary_zh")))
            if errors:
                out.append("<p><strong>errors：</strong></p>" + bullets([str(e) for e in errors[:20]]))
            if findings:
                out.append("<pre>%s</pre>" % esc(json.dumps(findings[:20], ensure_ascii=False, indent=2)))
            out.append("</details>")
    out.append("</section>")
    counts = counts_from_statuses(statuses)
    return "".join(out), {"counts": counts, "total": len(entries)}


def render_manifest_sections(builder: ReportBuilder, manifests: List[Dict[str, Any]]) -> Tuple[str, Dict[str, Any], Dict[str, int]]:
    out: List[str] = []
    all_statuses: List[Any] = []
    for manifest in manifests:
        out.append('<section class="card" id="manifest-%s">' % esc(re.sub(r"[^a-zA-Z0-9_-]+", "-", Path(manifest["path"]).stem)))
        out.append('<div class="section-head"><h2>%s</h2>%s</div>' % (
            esc(manifest["title"] or "自定义报告章节（report-manifest.json 输入）"),
            badge_html("pending", "输入清单"),
        ))
        lead = []
        if manifest["subtitle"]:
            lead.append(esc(manifest["subtitle"]))
        if manifest["source"]:
            lead.append("来源：%s" % esc(manifest["source"]))
        lead.append("清单：<code>%s</code>" % esc(manifest["path"]))
        out.append('<p class="lead">%s</p>' % "；".join(lead))
        if manifest["notes"]:
            out.append('<div class="banner banner-pending"><strong>说明</strong>%s</div>' % bullets(manifest["notes"]))
        for sidx, sec in enumerate(manifest["sections"]):
            sid = str(sec.get("id") or "section-%d" % (sidx + 1))
            st = sec.get("status")
            all_statuses.append(st if st is not None else "unknown")
            out.append('<div class="item-card" id="manifest-section-%s">' % esc(sid))
            out.append('<div class="section-head"><h3>%s <span class="evidence-source"><code>%s</code></span></h3>%s</div>' % (
                esc(sec.get("title") or sid), esc(sid), badge_html(st if st is not None else "unknown")
            ))
            if sec.get("summary"):
                out.append('<p class="lead">%s</p>' % esc(sec.get("summary")))
            notes = sec.get("notes")
            if isinstance(notes, str):
                notes = [notes]
            if isinstance(notes, list) and notes:
                out.append(bullets([str(n) for n in notes]))
            checks = sec.get("checks")
            if isinstance(checks, list) and checks:
                rows = []
                for chk in checks:
                    if isinstance(chk, dict):
                        rows.append([
                            chk.get("name") or chk.get("id") or "",
                            {"__html__": badge_html(chk.get("status"))},
                            chk.get("detail") or chk.get("note") or "",
                        ])
                if rows:
                    out.append("<h4>检查项</h4>" + grid_table(["检查项", "状态", "说明"], rows))
            tables = sec.get("tables")
            if isinstance(tables, list):
                for table in tables:
                    if not isinstance(table, dict):
                        continue
                    if table.get("title"):
                        out.append("<h4>%s</h4>" % esc(table["title"]))
                    headers = table.get("headers") if isinstance(table.get("headers"), list) else []
                    rows = table.get("rows") if isinstance(table.get("rows"), list) else []
                    if headers:
                        out.append(grid_table([str(h) for h in headers], rows if isinstance(rows, list) else []))
                    if table.get("caption"):
                        out.append('<p class="note">%s</p>' % esc(table["caption"]))
            figures = sec.get("figures")
            if isinstance(figures, list) and figures:
                fig_html = []
                for fig in figures:
                    if isinstance(fig, str):
                        fig = {"path": fig}
                    if not isinstance(fig, dict):
                        continue
                    raw_path = fig.get("path")
                    caption = str(fig.get("caption") or "")
                    note = str(fig.get("note") or "")
                    if not raw_path:
                        fig_html.append(builder.placeholder_html("（未填写路径）", caption or "图缺失", "清单缺少 path 字段"))
                        continue
                    try:
                        fig_html.append(builder.render_media(raw_path, caption or str(raw_path), note, label="manifest.figure"))
                    except ReportError as exc:
                        builder.add_warning("manifest 图片路径非法：%s" % exc.message)
                        fig_html.append('<div class="binary-evidence">%s 路径非法：<code>%s</code></div>' % (custom_badge("路径非法", "fail", "✕"), esc(str(raw_path))))
                out.append('<div class="evidence-grid">%s</div>' % "".join(fig_html))
            ev = sec.get("evidence")
            if isinstance(ev, str):
                ev = [ev]
            if isinstance(ev, list) and ev:
                ev_html = []
                for item in ev:
                    if not isinstance(item, str):
                        continue
                    try:
                        ev_html.append(builder.render_media(item, "章节证据", label="manifest.evidence"))
                    except ReportError as exc:
                        builder.add_warning("manifest 证据路径非法：%s" % exc.message)
                        ev_html.append('<div class="binary-evidence">%s 路径非法：<code>%s</code></div>' % (custom_badge("路径非法", "fail", "✕"), esc(str(item))))
                if ev_html:
                    out.append("<h4>证据</h4>" + "".join(ev_html))
            out.append("</div>")
        out.append("</section>")
    counts = counts_from_statuses(all_statuses)
    return "".join(out), {"counts": counts, "total": len(all_statuses)}, counts


def render_evidence_index(builder: ReportBuilder) -> str:
    entries = [builder.evidence_index[k] for k in sorted(builder.evidence_index.keys())]
    out = ['<section class="card" id="evidence-index">']
    out.append('<div class="section-head"><h2>证据索引（可追溯）</h2>%s</div>' % badge_html("pending", "路径仅作追溯"))
    out.append('<p class="lead">路径只作可追溯，不代替人类可读渲染；已内嵌的图片以 base64 data URI 写入本 HTML，缺失项显示明确占位。</p>')
    if not entries:
        out.append('<p class="note">本报告未引用任何证据文件。</p>')
        out.append("</section>")
        return "".join(out)
    state_badges = {
        "embedded": ("已内嵌", "pass", "✓"),
        "text": ("文本摘要", "pending", "≡"),
        "binary": ("二进制未内嵌", "neutral", "▣"),
        "missing": ("缺失 / 未采集", "fail", "✕"),
        "not_embedded": ("无法内嵌（过大）", "blocked", "!"),
    }
    rows = []
    for entry in entries:
        label, cls, sym = state_badges.get(entry["state"], (entry["state"], "unknown", "·"))
        kind_label = {"image": "图片", "text": "文本", "binary": "二进制"}.get(entry["kind"], "未知")
        rows.append([
            {"__html__": '<span data-evidence-path="1"><code>%s</code></span>' % esc(entry["path"])},
            kind_label,
            {"__html__": custom_badge(label, cls, sym)},
            entry["detail"] or "—",
        ])
    out.append(grid_table(["路径（可追溯）", "类型", "状态", "说明"], rows))
    out.append("</section>")
    return "".join(out)


def build_report(root: Path, args: argparse.Namespace) -> Tuple[str, Dict[str, Any]]:
    inputs = detect_inputs(root, args)
    builder = ReportBuilder(root, args)

    delivery = load_delivery(root, inputs["delivery"]) if inputs.get("delivery") else None
    ui = load_ui_compare(root, inputs["ui_compare"], inputs.get("ui_result")) if inputs.get("ui_compare") else None
    flow = load_flow_verification(root, inputs["flow"]) if inputs.get("flow") else None
    profiles = load_profile_results(root, inputs["profile_results"]) if inputs.get("profile_results") else []
    manifests = [load_manifest(root, rel) for rel in inputs.get("manifests") or []]

    meta: Dict[str, Any] = {
        "project": "",
        "version": "",
        "head": "",
        "generated_at": "",
        "owner": "",
        "reviewer": "",
        "scope": "",
        "report_stage": "",
        "review_status": "",
        "title": "",
        "subtitle": "",
        "source": "",
    }
    notes: List[str] = []
    if delivery:
        dmeta = delivery["meta"]
        for key in ("version", "head", "generated_at", "owner", "reviewer", "scope", "report_stage", "review_status"):
            if dmeta.get(key):
                meta[key] = dmeta[key]
        if dmeta.get("notes"):
            notes.append(str(dmeta["notes"]))
    for manifest in manifests:
        for key in ("project", "version", "head", "generated_at", "owner", "reviewer", "scope", "source"):
            if manifest.get(key) and not meta.get(key):
                meta[key] = manifest[key]
        if manifest.get("title") and not meta["title"]:
            meta["title"] = manifest["title"]
        if manifest.get("subtitle") and not meta["subtitle"]:
            meta["subtitle"] = manifest["subtitle"]
        notes.extend(manifest.get("notes") or [])
    if not meta["project"]:
        meta["project"] = root.name or "project"
    for key, attr in (("title", "title"), ("project", "project"), ("head", "head"), ("generated_at", "generated_at"), ("owner", "owner"), ("reviewer", "reviewer")):
        val = getattr(args, attr, None)
        if val:
            meta[key] = val
    if not meta["generated_at"]:
        meta["generated_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    if not meta["title"]:
        meta["title"] = "%s 交付与测试报告（人类可读）" % meta["project"]
    if not meta["subtitle"]:
        meta["subtitle"] = meta.get("scope") or ""

    section_html: List[str] = []
    section_meta: List[Dict[str, Any]] = []
    delivery_counts: Optional[Dict[str, int]] = None
    delivery_overall: Optional[Tuple[str, str, str]] = None

    if delivery:
        html_part, info = render_delivery_section(builder, delivery)
        section_html.append(html_part)
        section_meta.append({"id": "delivery", "title": "O01–O10 交付输出", **info})
        delivery_counts = info["counts"]
        delivery_overall = overall_from_delivery(delivery, delivery_counts)

    if ui:
        html_part, info = render_ui_section(builder, ui)
        section_html.append(html_part)
        section_meta.append({"id": "ui-compare", "title": "UI 对比", **info})

    if flow:
        html_part, info = render_flow_section(builder, flow)
        section_html.append(html_part)
        section_meta.append({"id": "flow-verification", "title": "流程验证", **info})

    if profiles:
        html_part, info = render_profiles_section(builder, profiles)
        section_html.append(html_part)
        section_meta.append({"id": "profiles", "title": "Profile 门禁结果", **info})

    if manifests:
        html_part, info, _ = render_manifest_sections(builder, manifests)
        section_html.append(html_part)
        section_meta.append({"id": "manifest", "title": "自定义报告章节", **info})

    # Overall status and counts
    if delivery_counts is not None and delivery_overall is not None:
        counts = delivery_counts
        overall_cls, overall_title, overall_detail = delivery_overall
    else:
        aggregated: List[Any] = []
        if ui:
            aggregated.extend(
                (ui["result"].get(str(c.get("id") or ""), {}) or {}).get("status", "pending") if ui["result"] is not None else "pending"
                for c in ui["cases"]
            )
        if flow:
            for pf in flow["plan"].get("flows", []):
                if not isinstance(pf, dict):
                    continue
                rf = next((f for f in flow["results"].get("flows", []) if isinstance(f, dict) and str(f.get("id")) == str(pf.get("id"))), None)
                if not rf:
                    aggregated.append("not_run")
                    continue
                for st in rf.get("steps") or []:
                    if isinstance(st, dict):
                        aggregated.append("simulated" if (st.get("simulated") is True or st.get("mock") is True) else st.get("status"))
        if profiles:
            for entry in profiles:
                d = entry["data"]
                aggregated.append(d.get("status") if d.get("status") is not None else ("pass" if d.get("passed") is True else "fail" if d.get("passed") is False else "unknown"))
        if manifests:
            for manifest in manifests:
                for sec in manifest["sections"]:
                    aggregated.append(sec.get("status") if sec.get("status") is not None else "unknown")
        counts = counts_from_statuses(aggregated)
        bad = counts["fail"] + counts["blocked"] + counts["not_run"] + counts["simulated"] + counts["unknown"] + counts["partial"]
        if bad > 0:
            overall_cls, overall_title, overall_detail = "fail", "存在失败 / 阻塞 / 未测 / 模拟 / 待判定项（不得宣称验收通过）", "共 %d 项需要处理或补证。" % bad
        elif counts["pending"] > 0:
            overall_cls, overall_title, overall_detail = "pending", "部分项目待判定（非验收通过）", "共 %d 项待判定。" % counts["pending"]
        elif sum(counts.values()) > 0:
            overall_cls, overall_title, overall_detail = "pass", "所列检查通过（仍需人工审核）", "机器/工具输出通过不等于业务验收、合并批准或生产放行。"
        else:
            overall_cls, overall_title, overall_detail = "pending", "信息报告（无交付/检查状态）", "仅展示清单与证据。"
        if ui:
            info = next((s for s in section_meta if s["id"] == "ui-compare"), None)
            if info:
                info["gate_status"] = info.get("gate_status", "pending")

    sources: Dict[str, Any] = {}
    if delivery:
        sources["delivery"] = delivery["path"]
    if ui:
        sources["ui_compare"] = ui["path"]
        if ui["result_meta"]:
            sources["ui_result"] = ui["result_meta"].get("path")
    if flow:
        sources["flow_verification"] = flow["path"]
    if profiles:
        sources["profile_results"] = [e["path"] for e in profiles]
    if manifests:
        sources["manifests"] = [m["path"] for m in manifests]

    # Header
    head_parts: List[str] = []
    head_parts.append('<header class="report-header">')
    head_parts.append('<div class="eyebrow">EFE 人类可读报告 · 单文件自包含 HTML（离线可打开）</div>')
    head_parts.append("<h1>%s</h1>" % esc(meta["title"]))
    if meta.get("subtitle"):
        head_parts.append('<p class="subtitle">%s</p>' % esc(meta["subtitle"]))
    meta_items = [
        ("项目", meta.get("project") or "—"),
        ("版本", meta.get("version") or "—"),
        ("被测 HEAD", meta.get("head") or "—"),
        ("生成时间", meta.get("generated_at") or "—"),
        ("owner", meta.get("owner") or "—"),
        ("独立审核者", meta.get("reviewer") or "—"),
    ]
    if meta.get("report_stage"):
        meta_items.append(("报告阶段", meta.get("report_stage")))
    if meta.get("review_status"):
        meta_items.append(("审核状态", meta.get("review_status")))
    if meta.get("source"):
        meta_items.append(("来源", meta.get("source")))
    head_parts.append('<div class="meta-grid">%s</div>' % "".join(
        '<div class="meta-item"><div class="k">%s</div><div class="v">%s</div></div>' % (esc(k), esc(v))
        for k, v in meta_items
    ))
    head_parts.append("</header>")

    # TOC
    toc_links = ['<a href="#overview">结论摘要</a>']
    if delivery:
        toc_links.append('<a href="#delivery">O01–O10 交付输出</a>')
    if ui:
        toc_links.append('<a href="#ui-compare">UI 对比</a>')
    if flow:
        toc_links.append('<a href="#flow-verification">流程验证</a>')
    if profiles:
        toc_links.append('<a href="#profiles">Profile 门禁结果</a>')
    if manifests:
        toc_links.append('<a href="#manifest-%s">自定义报告章节</a>' % esc(re.sub(r"[^a-zA-Z0-9_-]+", "-", Path(manifests[0]["path"]).stem)))
    toc_links.append('<a href="#evidence-index">证据索引</a>')
    toc_links.append('<a href="#boundaries">边界与重新生成</a>')

    overview: List[str] = ['<section class="card" id="overview">']
    overview.append("<h2>结论摘要</h2>")
    overview.append('<div class="banner banner-%s"><strong>%s</strong>%s</div>' % (esc(overall_cls), esc(overall_title), esc(overall_detail)))
    overview.append('<div class="counts">%s</div>' % "".join(
        '<div class="count-card"><div class="n">%d</div><div class="l">%s</div></div>' % (counts.get(k, 0), STATUS_META[k][0])
        for k in ("pass", "fail", "blocked", "not_run", "simulated", "not_applicable", "pending")
    ))
    overview.append(
        '<p class="note">分列规则：通过 / 失败 / 阻塞 / 未测 / 模拟 / 不适用 / 待判定 分开显示；有失败、阻塞、未测或模拟时不得宣称验收通过。'
        "本报告是展示层，机器判定以 <code>delivery-outputs.json</code>、profile 结果 JSON、<code>ui-compare/manifest.json</code> 与 <code>flow-verification/</code> 为准。</p>"
    )
    overview.append('<div class="banner banner-warn"><strong>脱敏提醒</strong>本报告内嵌证据文本与图片；对外分享前请人工确认已脱敏（无真实姓名、证件/业务标识明文、凭据、内网地址等）。文本证据命中常见敏感模式时会列出提醒，但图片内容无法自动扫描。</div>')
    if builder.sanitization:
        overview.append('<div class="banner banner-fail"><strong>文本证据脱敏提醒（请人工复核）</strong>%s</div>' % bullets([
            "%s：命中 %s（原值不回显）" % (item["path"], item["rule"]) for item in builder.sanitization
        ]))
    if builder.missing:
        overview.append('<div class="banner banner-fail"><strong>缺失 / 未采集证据（%d）</strong>%s</div>' % (
            len(builder.missing),
            bullets(["%s：%s" % (m["path"], m["reason"]) for m in builder.missing]),
        ))
    if builder.not_embedded:
        overview.append('<div class="banner banner-warn"><strong>未内嵌证据（%d）</strong>%s</div>' % (
            len(builder.not_embedded),
            bullets(["%s：%s" % (m["path"], m["reason"]) for m in builder.not_embedded]),
        ))
    if builder.warnings and not builder.missing and not builder.not_embedded:
        overview.append('<div class="banner banner-warn"><strong>提醒（%d）</strong>%s</div>' % (len(builder.warnings), bullets(builder.warnings[:20])))
    overview.append("<h3>数据来源</h3>")
    src_rows = []
    if delivery:
        src_rows.append(("O01–O10 交付索引", "<code>%s</code>%s" % (esc(delivery["path"]), "（草稿）" if delivery["mode"] == "draft" else "")))
    if ui:
        src_rows.append(("UI 对比清单", "<code>%s</code>" % esc(ui["path"])))
        if ui["result_meta"]:
            src_rows.append(("UI 对比门禁结果", "<code>%s</code>" % esc(ui["result_meta"].get("path", ""))))
    if flow:
        src_rows.append(("流程验证", "<code>%s</code>（%s）" % (esc(flow["plan_path"]), esc(flow["mode"]))))
    if profiles:
        src_rows.append(("Profile 结果", "、".join("<code>%s</code>" % esc(e["path"]) for e in profiles)))
    if manifests:
        src_rows.append(("自定义报告清单", "、".join("<code>%s</code>" % esc(m["path"]) for m in manifests)))
    if src_rows:
        overview.append(kv_table([(k, v) for k, v in src_rows]))
    if notes:
        overview.append("<h3>补充说明</h3>" + bullets(notes))
    overview.append("</section>")

    # Evidence index (render after all media processed)
    evidence_index_html = render_evidence_index(builder)

    boundaries = [
        '<section class="card" id="boundaries">',
        "<h2>边界与重新生成</h2>",
        '<ul class="bullet-list">',
        "<li><strong>展示层 ≠ 机器判定</strong>：机器索引与门禁结果保持原样；本报告只负责把证据显性渲染成人类可读形式，不重新判定通过/失败，不替代人工验收、独立审核或合并/发布审批。</li>",
        "<li><strong>人类报告 vs 机器 JSON 分离</strong>：给人看的交付物必须截图显性渲染、状态分列、缺失明确占位；禁止只给相对/绝对路径或裸 Markdown 图片链接。agent 使用的 JSON 字段与证据路径保持不变。</li>",
        "<li><strong>缺失与未内嵌</strong>：缺失/未采集图片显示“缺失 / 未采集”占位；过大或无法读取的图片显示“无法内嵌”占位并列出原因，不生成坏链接。</li>",
        "<li><strong>脱敏</strong>：只使用脱敏证据；对外分享前人工复核截图与文本，凭据/真实个人信息/内网地址不得进入报告或公开 PR。</li>",
        "<li><strong>校验</strong>：生成后运行 <code>python3 tools/efe_report.py --check-report &lt;报告路径&gt;</code>，检查 HTML/Markdown 中不存在未内嵌图片或裸路径代替图。</li>",
        "<li><strong>重新生成</strong>：<code>python3 tools/efe_report.py --root &lt;项目根&gt; --out efe-output/human-report.html</code>；可加 <code>--delivery</code> / <code>--ui-compare</code> / <code>--flow-verification</code> / <code>--manifest</code> / <code>--profile-results</code> 指定输入。</li>",
        "</ul>",
        '<p class="note">生成工具：%s %s；离线、只读输入、不执行目标项目代码、不联网。约束见 docs/12-human-readable-reports.md 与 templates/REPORT-CONVENTIONS.md。</p>' % (esc(TOOL_NAME), esc(TOOL_VERSION)),
        "</section>",
    ]

    html_parts = [
        page_head(meta["title"]),
        '<div class="wrap">',
        "".join(head_parts),
        '<nav class="toc">%s</nav>' % "".join(toc_links),
        "".join(overview),
        "".join(section_html),
        evidence_index_html,
        "".join(boundaries),
        '<footer class="report-footer">EFE 人类可读报告 · 自包含单文件 HTML（无外部依赖，可离线打开） · 生成工具 %s %s · 生成时间 %s</footer>' % (
            esc(TOOL_NAME), esc(TOOL_VERSION), esc(meta["generated_at"])
        ),
        "</div>",
        '<div id="lightbox" class="lightbox" role="dialog" aria-modal="true" aria-label="图片放大预览">'
        '<button type="button" id="lightbox-close" class="lightbox-close" aria-label="关闭">✕ 关闭</button>'
        '<img alt="" src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"><div class="lightbox-caption"></div></div>',
        "<script>%s</script>" % JS,
        "</body>",
        "</html>",
        "",
    ]
    html_text = "\n".join(html_parts)
    summary = {
        "tool": TOOL_NAME,
        "version": TOOL_VERSION,
        "mode": "build",
        "status": "warnings" if (builder.missing or builder.not_embedded or builder.warnings) else "ok",
        "out": "",
        "title": meta["title"],
        "generated_at": meta["generated_at"],
        "sources": sources,
        "counts": counts,
        "overall": {"key": overall_cls, "title": overall_title, "detail": overall_detail},
        "embedded_images": builder.embedded_images,
        "text_evidence": builder.text_evidence_count,
        "missing_evidence": builder.missing,
        "not_embedded": builder.not_embedded,
        "warnings": builder.warnings,
        "sanitization_warnings": builder.sanitization,
        "sections": section_meta,
        "bytes": len(html_text.encode("utf-8")),
    }
    return html_text, summary


# ---------------------------------------------------------------------------
# Report validator (--check-report)
# ---------------------------------------------------------------------------

class ReportHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: List[Tuple[str, bool, bool]] = []  # (tag, skip_text, missing_root)
        self.images: List[Dict[str, Any]] = []
        self.links: List[Dict[str, Any]] = []
        self.text_tokens: List[Dict[str, Any]] = []
        self.missing_texts: List[str] = []
        self._missing_buffers: List[List[str]] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        attr = {k.lower(): (v if v is not None else "") for k, v in attrs}
        skip = ("data-evidence-path" in attr) or tag in ("script", "style")
        is_missing = "data-missing" in attr
        if tag == "img":
            self.images.append({
                "src": attr.get("src", ""),
                "source": attr.get("data-source", ""),
                "alt": attr.get("alt", ""),
                "line": self.getpos()[0],
            })
        if tag == "a":
            self.links.append({"href": attr.get("href", ""), "line": self.getpos()[0]})
        if tag in VOID_TAGS:
            return
        self.stack.append((tag, skip, is_missing))
        if is_missing:
            self._missing_buffers.append([])

    def handle_startendtag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        attr = {k.lower(): (v if v is not None else "") for k, v in attrs}
        if tag == "img":
            self.images.append({
                "src": attr.get("src", ""),
                "source": attr.get("data-source", ""),
                "alt": attr.get("alt", ""),
                "line": self.getpos()[0],
            })
        if tag == "a":
            self.links.append({"href": attr.get("href", ""), "line": self.getpos()[0]})

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in VOID_TAGS:
            return
        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx][0] == tag:
                popped = self.stack[idx:]
                del self.stack[idx:]
                for (_, _, is_missing) in reversed(popped):
                    if is_missing and self._missing_buffers:
                        buf = self._missing_buffers.pop()
                        self.missing_texts.append("".join(buf))
                return

    def handle_data(self, data: str) -> None:
        if self._missing_buffers:
            self._missing_buffers[-1].append(data)
        skip = any(entry[1] for entry in self.stack)
        if skip:
            return
        line = self.getpos()[0]
        for m in IMAGE_TOKEN_RE.finditer(data):
            self.text_tokens.append({"token": m.group(0), "line": line, "context": data[max(0, m.start() - 30):m.end() + 30]})


def validate_data_uri(src: str) -> Optional[str]:
    if not src.startswith("data:image/"):
        return "不是 data:image/ 内嵌图片"
    if ";base64," not in src:
        return "data URI 缺少 ;base64,"
    header, b64 = src.split(";base64,", 1)
    if not b64:
        return "data URI 内容为空"
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        return "base64 解码失败"
    if not raw:
        return "data URI 解码为空"
    if image_mime(raw) is None:
        return "解码内容不是受支持的图片格式"
    return None


def normalize_token_path(token: str) -> str:
    t = token.strip().replace("\\", "/")
    while t.startswith("./"):
        t = t[2:]
    return t


def token_backed_by_embedded(token: str, embedded_sources: Sequence[str]) -> bool:
    norm = normalize_token_path(token)
    for src in embedded_sources:
        s = normalize_token_path(src)
        if not s:
            continue
        if norm == s or s.endswith("/" + norm) or norm.endswith("/" + s):
            return True
    return False


def check_html_report(text: str, report_path: Optional[Path] = None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    parser = ReportHTMLParser()
    parser.feed(text)
    parser.close()
    issues: List[Dict[str, Any]] = []
    embedded_sources: List[str] = []
    for img in parser.images:
        src = img["src"]
        if not src:
            issues.append({"code": "E_IMG_NOT_EMBEDDED", "line": img["line"], "message": "<img> 缺少 src"})
            continue
        if not src.startswith("data:image/"):
            issues.append({
                "code": "E_IMG_NOT_EMBEDDED",
                "line": img["line"],
                "message": "<img src=\"%s\"> 不是 data URI，常见阅读器/离线打开无法渲染" % src[:120],
            })
            continue
        err = validate_data_uri(src)
        if err:
            issues.append({"code": "E_IMG_INVALID_DATA", "line": img["line"], "message": "内嵌图片无效：%s" % err})
            continue
        if img.get("source"):
            embedded_sources.append(img["source"])
    base = report_path.parent if report_path is not None else None
    checked_links = 0
    for link in parser.links:
        href = link["href"].strip()
        if not href or href.startswith(("#", "data:", "http://", "https://", "mailto:")):
            continue
        if IMAGE_TOKEN_RE.search(href) or Path(href.split("?")[0]).suffix.lower() in IMAGE_EXTS:
            if not token_backed_by_embedded(href, embedded_sources):
                issues.append({
                    "code": "E_LINK_IMAGE_NOT_EMBEDDED",
                    "line": link["line"],
                    "message": "链接指向图片路径但未以 data URI 内嵌渲染：%s" % href[:120],
                })
            continue
        if base is None:
            continue
        target = normalize_token_path(href.split("#", 1)[0].split("?", 1)[0])
        if not target:
            continue
        if href.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", href) or href.startswith("//") or ".." in target.split("/"):
            issues.append({
                "code": "E_LINK_PATH_ESCAPE",
                "line": link["line"],
                "message": "相对链接使用绝对路径或越出报告目录：%s" % href[:120],
            })
            continue
        checked_links += 1
        candidate = (base / target).resolve(strict=False)
        if not is_within(candidate, base):
            issues.append({
                "code": "E_LINK_PATH_ESCAPE",
                "line": link["line"],
                "message": "相对链接越出报告目录：%s" % href[:120],
            })
        elif not candidate.exists():
            issues.append({
                "code": "E_LINK_MISSING",
                "line": link["line"],
                "message": "相对链接目标不存在（坏链）：%s" % href[:120],
            })
    for tok in parser.text_tokens:
        if not token_backed_by_embedded(tok["token"], embedded_sources):
            issues.append({
                "code": "E_BARE_IMAGE_PATH",
                "line": tok["line"],
                "message": "正文出现裸图片路径 %s，但没有对应的内嵌渲染图（路径仅可作为 data-evidence-path 追溯或配图注）" % tok["token"],
                "snippet": tok["context"].strip()[:140],
            })
    for idx, mtext in enumerate(parser.missing_texts, 1):
        if not any(word in mtext for word in ("缺失", "未采集", "未提供", "无法", "未内嵌")):
            issues.append({
                "code": "E_MISSING_PLACEHOLDER_UNCLEAR",
                "message": "第 %d 个缺失占位块缺少明确说明（应含 缺失/未采集/无法/未提供 等字样）" % idx,
            })
    meta = {
        "format": "html",
        "embedded_images": len(embedded_sources),
        "checked_image_refs": len(parser.images),
        "checked_links": checked_links,
        "missing_placeholders": len(parser.missing_texts),
    }
    return issues, meta


def check_markdown_report(text: str, report_path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    rendered_targets: List[str] = []
    ref_count = 0
    base = report_path.parent
    for lineno, line in enumerate(text.splitlines(), 1):
        for m in MD_IMAGE_RE.finditer(line):
            target = m.group(2).strip()
            ref_count += 1
            if target.startswith("data:image/"):
                err = validate_data_uri(target)
                if err:
                    issues.append({"code": "E_IMG_INVALID_DATA", "line": lineno, "message": "内嵌图片无效：%s" % err})
                else:
                    rendered_targets.append(target)
                continue
            if target.startswith(("http://", "https://")):
                issues.append({"code": "E_IMG_EXTERNAL", "line": lineno, "message": "Markdown 图片引用外部 URL（%s），非自包含离线报告" % target[:100]})
                continue
            if target.startswith("/") or re.match(r"^[A-Za-z]:", target) or target.startswith("\\\\"):
                issues.append({"code": "E_IMG_PATH_ESCAPE", "line": lineno, "message": "Markdown 图片使用绝对路径（%s），换机/阅读器不可用" % target[:100]})
                continue
            norm = normalize_token_path(target.split("#", 1)[0])
            if ".." in norm.split("/"):
                issues.append({"code": "E_IMG_PATH_ESCAPE", "line": lineno, "message": "Markdown 图片路径越界（%s）" % target[:100]})
                continue
            candidate = (base / norm).resolve(strict=False)
            if not is_within(candidate, base):
                issues.append({"code": "E_IMG_PATH_ESCAPE", "line": lineno, "message": "Markdown 图片路径越出报告目录（%s）" % target[:100]})
                continue
            if not candidate.is_file():
                issues.append({"code": "E_IMG_MISSING", "line": lineno, "message": "Markdown 图片文件不存在：%s（应随附图片或用 data URI 内嵌）" % norm})
                continue
            try:
                head = candidate.read_bytes()[:32]
            except OSError:
                issues.append({"code": "E_IMG_MISSING", "line": lineno, "message": "Markdown 图片无法读取：%s" % norm})
                continue
            if image_mime(head) is None:
                issues.append({"code": "E_IMG_NOT_IMAGE", "line": lineno, "message": "Markdown 图片目标不是受支持的图片格式：%s" % norm})
                continue
            rendered_targets.append(norm)
        # non-image link pointing to an image path
        for m in MD_LINK_RE.finditer(line):
            target = m.group(2).strip()
            if target.startswith(("http://", "https://", "mailto:", "#", "data:")):
                continue
            if IMAGE_TOKEN_RE.search(target) or Path(target.split("?")[0]).suffix.lower() in IMAGE_EXTS:
                if not token_backed_by_embedded(target, rendered_targets):
                    issues.append({"code": "E_LINK_IMAGE_NOT_EMBEDDED", "line": lineno, "message": "Markdown 链接指向图片路径但未以 ![]() 渲染：%s" % target[:100]})

    stripped = MD_IMAGE_RE.sub(" ", text)
    for lineno, line in enumerate(stripped.splitlines(), 1):
        for m in IMAGE_TOKEN_RE.finditer(line):
            token = m.group(0)
            if token_backed_by_embedded(token, rendered_targets):
                continue
            issues.append({
                "code": "E_BARE_IMAGE_PATH",
                "line": lineno,
                "message": "Markdown 正文出现裸图片路径 %s，但没有对应的可渲染图片引用（![](...) 或 data URI）" % token,
                "snippet": line.strip()[:140],
            })
    meta = {
        "format": "markdown",
        "embedded_images": sum(1 for t in rendered_targets if t.startswith("data:image/")),
        "checked_image_refs": ref_count,
        "relative_images": sum(1 for t in rendered_targets if not t.startswith("data:image/")),
    }
    return issues, meta


def run_check_report(path_arg: str) -> Tuple[int, Dict[str, Any]]:
    path = Path(path_arg)
    result: Dict[str, Any] = {
        "tool": TOOL_NAME,
        "version": TOOL_VERSION,
        "mode": "check",
        "path": path_arg,
        "ok": False,
        "format": "",
        "issues": [],
        "exit_code": EXIT_ERROR,
    }
    if not path.is_file():
        result["fatal_error"] = {"code": "E_NOT_FOUND", "message": "报告文件不存在: %s" % path_arg}
        return EXIT_ERROR, result
    try:
        size = path.stat().st_size
    except OSError as exc:
        result["fatal_error"] = {"code": "E_IO", "message": "无法读取报告: %s" % exc.__class__.__name__}
        return EXIT_ERROR, result
    if size > MAX_REPORT_BYTES:
        result["fatal_error"] = {
            "code": "E_TOO_LARGE",
            "message": "报告文件过大（%d 字节，上限 %d 字节）" % (size, MAX_REPORT_BYTES),
        }
        return EXIT_ERROR, result
    try:
        raw = path.read_bytes()
    except OSError as exc:
        result["fatal_error"] = {"code": "E_IO", "message": "无法读取报告: %s" % exc.__class__.__name__}
        return EXIT_ERROR, result
    if b"\x00" in raw[:2048]:
        result["fatal_error"] = {"code": "E_FORMAT", "message": "报告是二进制文件，不支持校验"}
        return EXIT_ERROR, result
    text = raw.decode("utf-8-sig", errors="replace")
    ext = path.suffix.lower()
    stripped = text.lstrip().lower()
    if ext in (".html", ".htm") or stripped.startswith("<!doctype html") or stripped.startswith("<html"):
        fmt = "html"
        issues, meta = check_html_report(text, path)
    elif ext in (".md", ".markdown") or not stripped.startswith("<"):
        fmt = "markdown"
        issues, meta = check_markdown_report(text, path)
    else:
        result["fatal_error"] = {"code": "E_FORMAT", "message": "不支持的報告格式（仅支持 .html/.htm/.md/.markdown）"}
        return EXIT_ERROR, result
    result["format"] = fmt
    result.update(meta)
    result["issues"] = issues
    result["ok"] = not issues
    result["exit_code"] = EXIT_OK if not issues else EXIT_ISSUES
    return result["exit_code"], result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="efe_report.py",
        description="EFE human-readable report generator (self-contained HTML with embedded screenshots) and report validator.",
    )
    p.add_argument("--root", default=".", help="project/evidence root (default: .)")
    p.add_argument("--out", default=DEFAULT_OUT, help="output HTML path inside --root (default: efe-output/human-report.html)")
    p.add_argument("--delivery", default=None, help="delivery-outputs.json (or draft) path inside --root")
    p.add_argument("--ui-compare", default=None, help="ui-compare/manifest.json path inside --root")
    p.add_argument("--ui-result", default=None, help="ui_compare result JSON path inside --root (optional)")
    p.add_argument("--flow-verification", default=None, help="flow-verification dir or plan JSON inside --root")
    p.add_argument("--profile-results", default=None, help="profile result JSON file or directory inside --root")
    p.add_argument("--manifest", action="append", default=None, help="custom report-manifest.json path inside --root (repeatable)")
    p.add_argument("--title", default="", help="override report title")
    p.add_argument("--project", default="", help="override project name")
    p.add_argument("--head", default="", help="override tested head SHA")
    p.add_argument("--generated-at", default="", help="override generated_at timestamp (ISO8601; for deterministic output)")
    p.add_argument("--owner", default="", help="override owner")
    p.add_argument("--reviewer", default="", help="override reviewer")
    p.add_argument("--max-image-bytes", type=int, default=DEFAULT_MAX_IMAGE_BYTES, help="per-image embed limit (default 4MB)")
    p.add_argument("--max-total-bytes", type=int, default=DEFAULT_MAX_TOTAL_BYTES, help="total embed limit (default 40MB)")
    p.add_argument("--strict", action="store_true", help="exit 1 when report is generated with missing/not-embedded evidence")
    p.add_argument("--check-report", default=None, metavar="PATH", help="validate an existing human report (HTML/Markdown) instead of generating")
    p.add_argument("--json", action="store_true", help="print JSON summary to stdout")
    p.add_argument("--version", action="version", version="%s %s" % (TOOL_NAME, TOOL_VERSION))
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.check_report:
        code, result = run_check_report(args.check_report)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            if result.get("fatal_error"):
                print("[ERROR] %s: %s" % (result["fatal_error"]["code"], result["fatal_error"]["message"]))
            elif result["ok"]:
                print("报告校验通过：%s（格式 %s；内嵌图片 %d；图片引用 %d；缺失占位 %d）" % (
                    result["path"], result["format"], result.get("embedded_images", 0),
                    result.get("checked_image_refs", 0), result.get("missing_placeholders", 0),
                ))
            else:
                print("报告校验未通过：%s（%d 个问题）" % (result["path"], len(result["issues"])))
                for issue in result["issues"]:
                    loc = ("第 %s 行" % issue["line"]) if issue.get("line") else "-"
                    print("  [%s] %s：%s" % (issue["code"], loc, issue["message"]))
        return code

    try:
        root = Path(args.root).resolve(strict=False)
        if not root.is_dir():
            raise ReportError("E_ROOT", "--root 不存在或不是目录: %s" % args.root)
        out_path, out_rel = resolve_cli_inside(root, args.out, "--out")
        html_text, summary = build_report(root, args)
        try:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(html_text, encoding="utf-8", newline="\n")
        except OSError as exc:
            raise ReportError("E_IO", "无法写入报告: %s" % exc.__class__.__name__)
        summary["out"] = out_rel
        warnings_exit = EXIT_ISSUES if args.strict and (summary["missing_evidence"] or summary["not_embedded"]) else EXIT_OK
        summary["exit_code"] = warnings_exit
        if args.json:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            print("人类可读报告已生成：%s（%d 字节；内嵌图片 %d；文本证据 %d；缺失 %d；未内嵌 %d）" % (
                out_rel, summary["bytes"], summary["embedded_images"], summary["text_evidence"],
                len(summary["missing_evidence"]), len(summary["not_embedded"]),
            ))
            print("总体状态：%s" % summary["overall"]["title"])
            for warn in summary["warnings"][:10]:
                print("[提醒] %s" % warn)
            print("校验命令：python3 tools/efe_report.py --check-report %s" % out_rel)
        return warnings_exit
    except ReportError as exc:
        payload = {"tool": TOOL_NAME, "version": TOOL_VERSION, "mode": "build", "status": "error",
                   "exit_code": EXIT_ERROR, "fatal_error": {"code": exc.code, "message": exc.message}}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("[ERROR] %s: %s" % (exc.code, exc.message), file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
