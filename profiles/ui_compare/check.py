#!/usr/bin/env python3
"""UI 对比测试门禁（ui_compare）。

用法:
    python check.py --root <项目根> [--json]

读取 <项目根>/ui-compare/manifest.json，真实解码 PNG 并逐像素比较
reference 与 actual，按项目显式阈值判定，输出中文摘要与 JSON。
退出码: 0 全部通过; 1 门禁未通过; 2 用法/配置/IO 错误（无法评估）。

仅使用 Python 3.10+ 标准库。图片相同不等于业务流程通过。
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import re
import struct
import sys
import zlib
from pathlib import Path
from typing import Any

TOOL_NAME = "ui_compare"
TOOL_VERSION = "1.0.0"
MANIFEST_REL = ("ui-compare", "manifest.json")
DECLARED_RATIO_TOLERANCE = 1e-4
SUPPORTED_COLOR_TYPES = {0: 1, 2: 3, 4: 2, 6: 4}  # color_type -> bytes per pixel (8-bit)
_COLOR_NAMES = {0: "灰度", 2: "RGB", 4: "灰度+Alpha", 6: "RGBA"}

PLACEHOLDER_EXACT = {
    "todo", "tbd", "placeholder", "占位", "占位符", "模板", "模板占位",
    "待补", "待补充", "待定", "待填", "待填写", "n/a", "na", "none",
    "null", "unknown", "-", "—", "...", "…",
}
PLACEHOLDER_SUBSTR = (
    "占位证据", "占位符", "模板占位", "模板证据", "待补充证据", "待填写",
    "evidence_placeholder", "template_evidence", "todo_evidence", "<placeholder>",
)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")


class PNGError(Exception):
    """PNG 解码/格式错误。"""


class ImageData:
    __slots__ = ("width", "height", "color_type", "rgba")

    def __init__(self, width: int, height: int, color_type: int, rgba: bytes) -> None:
        self.width = width
        self.height = height
        self.color_type = color_type
        self.rgba = rgba


def _read_chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    if len(data) < 8 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise PNGError("不是 PNG 文件（缺少 PNG 签名）")
    pos = 8
    chunks: list[tuple[bytes, bytes]] = []
    seen_iend = False
    while pos < len(data):
        if pos + 8 > len(data):
            raise PNGError("PNG 数据截断（chunk 头不完整）")
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        pos += 8
        if length > 0x7FFFFFFF:
            raise PNGError("PNG chunk 长度非法")
        end = pos + length
        if end + 4 > len(data):
            raise PNGError(f"PNG 数据截断（chunk {ctype.decode('latin1', 'replace')} 不完整）")
        cdata = data[pos:end]
        crc_decl = struct.unpack(">I", data[end:end + 4])[0]
        pos = end + 4
        crc_calc = zlib.crc32(ctype + cdata) & 0xFFFFFFFF
        if crc_calc != crc_decl:
            raise PNGError(f"PNG chunk {ctype.decode('latin1', 'replace')} CRC 校验失败")
        if ctype == b"IEND":
            if length != 0:
                raise PNGError("PNG IEND chunk 必须为空")
            if pos != len(data):
                raise PNGError("PNG IEND 之后存在多余数据")
            seen_iend = True
            break
        chunks.append((ctype, cdata))
    if not seen_iend:
        raise PNGError("PNG 缺少 IEND chunk")
    return chunks


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _unfilter(data: bytes, width: int, height: int, bpp: int) -> bytearray:
    stride = width * bpp
    out = bytearray(height * stride)
    prev = bytearray(stride)
    pos = 0
    for y in range(height):
        ftype = data[pos]
        pos += 1
        line = bytearray(data[pos:pos + stride])
        pos += stride
        if ftype == 0:
            pass
        elif ftype == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + _paeth(a, b, c)) & 0xFF
        else:
            raise PNGError(f"PNG 第 {y} 条扫描线使用未知过滤器类型 {ftype}")
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return out


def _to_rgba(pixels: bytearray, width: int, height: int, color_type: int) -> bytes:
    if color_type == 6:
        return bytes(pixels)
    n = width * height
    out = bytearray(n * 4)
    if color_type == 2:
        for i in range(n):
            src = i * 3
            dst = i * 4
            out[dst:dst + 3] = pixels[src:src + 3]
            out[dst + 3] = 255
    elif color_type == 0:
        for i in range(n):
            g = pixels[i]
            dst = i * 4
            out[dst] = g
            out[dst + 1] = g
            out[dst + 2] = g
            out[dst + 3] = 255
    elif color_type == 4:
        for i in range(n):
            g = pixels[i * 2]
            a = pixels[i * 2 + 1]
            dst = i * 4
            out[dst] = g
            out[dst + 1] = g
            out[dst + 2] = g
            out[dst + 3] = a
    return bytes(out)


def decode_png_bytes(raw: bytes) -> ImageData:
    chunks = _read_chunks(raw)
    ihdr: tuple[int, ...] | None = None
    idat_parts: list[bytes] = []
    for ctype, cdata in chunks:
        if ctype == b"IHDR":
            if ihdr is not None:
                raise PNGError("PNG 存在多个 IHDR chunk")
            if len(cdata) != 13:
                raise PNGError("PNG IHDR 长度非法")
            ihdr = struct.unpack(">IIBBBBB", cdata)
        elif ctype == b"IDAT":
            if ihdr is None:
                raise PNGError("PNG IDAT 出现在 IHDR 之前")
            idat_parts.append(cdata)
        elif ctype == b"IEND":
            continue
    if ihdr is None:
        raise PNGError("PNG 缺少 IHDR chunk")
    if not idat_parts:
        raise PNGError("PNG 缺少 IDAT chunk")
    width, height, bit_depth, color_type, compression, filter_method, interlace = ihdr
    if width == 0 or height == 0:
        raise PNGError("PNG 尺寸非法（宽或高为 0）")
    if width > 100000 or height > 100000:
        raise PNGError(f"PNG 尺寸过大（{width}x{height}）")
    if color_type == 3:
        raise PNGError("不支持的 PNG 格式：索引色（color type 3）；仅支持 8-bit RGB/RGBA/灰度 PNG")
    if color_type not in SUPPORTED_COLOR_TYPES:
        raise PNGError(f"不支持的 PNG color type={color_type}；仅支持 8-bit RGB/RGBA/灰度 PNG")
    if bit_depth != 8:
        raise PNGError(f"不支持的 PNG 位深={bit_depth}；仅支持 8-bit")
    if compression != 0 or filter_method != 0:
        raise PNGError("不支持的 PNG 压缩/过滤方法")
    if interlace != 0:
        raise PNGError("不支持的 PNG 隔行（Adam7）；请使用非隔行 PNG")
    bpp = SUPPORTED_COLOR_TYPES[color_type]
    stride = width * bpp
    expected = height * (stride + 1)
    try:
        decompressor = zlib.decompressobj()
        decompressed = decompressor.decompress(b"".join(idat_parts), expected + 1)
    except zlib.error as exc:
        raise PNGError(f"PNG IDAT 解压失败：{exc}") from exc
    if len(decompressed) != expected:
        actual = f">{expected}" if len(decompressed) > expected else str(len(decompressed))
        raise PNGError(f"PNG 解压后数据长度不符：期望 {expected} 字节，实际 {actual} 字节")
    pixels = _unfilter(decompressed, width, height, bpp)
    rgba = _to_rgba(pixels, width, height, color_type)
    return ImageData(width, height, color_type, rgba)


MAX_PNG_FILE_BYTES = 64 * 1024 * 1024


def decode_png_file(path: Path) -> ImageData:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise PNGError(f"无法读取图片：{exc}") from exc
    if size > MAX_PNG_FILE_BYTES:
        raise PNGError(f"图片文件过大（{size} 字节，上限 {MAX_PNG_FILE_BYTES} 字节）")
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise PNGError(f"无法读取图片：{exc}") from exc
    if not raw:
        raise PNGError("图片文件为空（0 字节）")
    return decode_png_bytes(raw)


def _looks_placeholder(text: str) -> bool:
    t = text.strip().lower()
    if not t:
        return True
    if t in PLACEHOLDER_EXACT:
        return True
    core = t.strip(" .!！。:：;；-—_")
    if core in PLACEHOLDER_EXACT:
        return True
    if core.startswith("todo:") or core.startswith("todo：") or core.startswith("tbd:"):
        return True
    if any(token in t for token in PLACEHOLDER_SUBSTR):
        return True
    if t.startswith("<") and t.endswith(">") and len(t) <= 40:
        return True
    return False


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _validate_ratio(value: Any) -> tuple[float | None, str | None]:
    if not _is_number(value):
        return None, "必须为数字"
    f = float(value)
    if not math.isfinite(f):
        return None, "必须为有限数字"
    if f < 0.0 or f > 1.0:
        return None, "必须在 0 到 1 之间"
    return f, None


def _resolve_under_root(root: Path, rel: Any, field: str) -> tuple[Path | None, str | None]:
    if not isinstance(rel, str) or not rel.strip():
        return None, f"{field} 必须是非空路径字符串"
    rel = rel.strip()
    if os.path.isabs(rel) or _DRIVE_RE.match(rel) or rel.startswith("\\\\"):
        return None, f"{field} 必须是相对 --root 的路径，禁止绝对路径：{rel}"
    try:
        candidate = (root / rel).resolve()
        root_res = root.resolve()
        common = os.path.commonpath([str(root_res), str(candidate)])
    except (OSError, ValueError):
        return None, f"{field} 路径非法：{rel}"
    if os.path.normcase(common) != os.path.normcase(str(root_res)):
        return None, f"{field} 路径越出 --root 范围：{rel}"
    return candidate, None


def _parse_region(raw: Any) -> tuple[tuple[int, int, int, int] | None, str | None]:
    if isinstance(raw, (list, tuple)):
        if len(raw) != 4 or not all(isinstance(v, int) and not isinstance(v, bool) for v in raw):
            return None, "region 列表必须为 4 个整数 [x, y, w, h]"
        x, y, w, h = raw
    elif isinstance(raw, dict):
        try:
            x = raw["x"]
            y = raw["y"]
            w = raw["width"] if "width" in raw else raw["w"]
            h = raw["height"] if "height" in raw else raw["h"]
        except KeyError:
            return None, "region 对象必须包含 x, y, width/height（或 w/h）"
        if not all(isinstance(v, int) and not isinstance(v, bool) for v in (x, y, w, h)):
            return None, "region 对象的 x, y, width, height 必须为整数"
    else:
        return None, "region 必须为 [x, y, w, h] 或 {x, y, width, height}"
    if w <= 0 or h <= 0:
        return None, "region 的宽高必须大于 0"
    if x < 0 or y < 0:
        return None, "region 的 x/y 不能为负"
    return (x, y, w, h), None


def _union_coverage(boxes: list[tuple[int, int, int, int]]) -> int:
    rows: dict[int, list[tuple[int, int]]] = {}
    for x, y, w, h in boxes:
        for yy in range(y, y + h):
            rows.setdefault(yy, []).append((x, x + w))
    covered = 0
    for intervals in rows.values():
        intervals.sort()
        cur_s, cur_e = intervals[0]
        for s, e in intervals[1:]:
            if s <= cur_e:
                if e > cur_e:
                    cur_e = e
            else:
                covered += cur_e - cur_s
                cur_s, cur_e = s, e
        covered += cur_e - cur_s
    return covered


def _validate_approvals(
    raw: Any,
    root: Path,
    width: int | None,
    height: int | None,
) -> tuple[list[dict[str, Any]], list[tuple[int, int, int, int]], list[dict[str, str]], list[dict[str, str]]]:
    records: list[dict[str, Any]] = []
    boxes: list[tuple[int, int, int, int]] = []
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    if raw is None:
        return records, boxes, errors, warnings
    if not isinstance(raw, list):
        errors.append({"code": "invalid_approved_differences", "message": "approved_differences 必须为数组"})
        return records, boxes, errors, warnings
    seen_ids: set[str] = set()
    for idx, item in enumerate(raw):
        prefix = f"approved_differences[{idx}]"
        if not isinstance(item, dict):
            errors.append({"code": "invalid_approval", "message": f"{prefix} 必须为对象"})
            continue
        rec: dict[str, Any] = {"index": idx, "valid": True}
        item_errors: list[dict[str, str]] = []

        aid = item.get("id")
        if not isinstance(aid, str) or not aid.strip():
            item_errors.append({"code": "approval_missing_id", "message": f"{prefix} 缺少非空 id"})
            rec["id"] = None
        else:
            aid = aid.strip()
            rec["id"] = aid
            if aid in seen_ids:
                item_errors.append({"code": "duplicate_approval_id", "message": f"签认差异 id 重复：{aid}"})
            seen_ids.add(aid)

        region, region_err = _parse_region(item.get("region"))
        rec["region"] = list(region) if region else None
        if region_err:
            item_errors.append({"code": "invalid_approval_region", "message": f"{prefix} {region_err}"})
        elif region is not None and width is not None and height is not None:
            x, y, w, h = region
            if x + w > width or y + h > height:
                item_errors.append({
                    "code": "approval_region_out_of_bounds",
                    "message": f"{prefix} region {list(region)} 超出图片尺寸 {width}x{height}",
                })
            elif x == 0 and y == 0 and w == width and h == height:
                item_errors.append({
                    "code": "approval_covers_whole_image",
                    "message": f"{prefix} region 覆盖整张图片，禁止整图豁免",
                })

        reason = item.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            item_errors.append({"code": "untraceable_approval", "message": f"{prefix} 缺少签认原因 reason"})
            rec["reason"] = None
        else:
            reason = reason.strip()
            rec["reason"] = reason
            if _looks_placeholder(reason):
                item_errors.append({"code": "untraceable_approval", "message": f"{prefix} reason 为模板/占位文本"})

        approver = item.get("approved_by")
        if not isinstance(approver, str) or not approver.strip():
            item_errors.append({"code": "untraceable_approval", "message": f"{prefix} 缺少签认人 approved_by"})
            rec["approved_by"] = None
        else:
            approver = approver.strip()
            rec["approved_by"] = approver
            if _looks_placeholder(approver):
                item_errors.append({"code": "untraceable_approval", "message": f"{prefix} approved_by 为模板/占位文本"})

        approved_at = item.get("approved_at")
        if not isinstance(approved_at, str) or not _DATE_RE.match(approved_at.strip()):
            item_errors.append({
                "code": "untraceable_approval",
                "message": f"{prefix} approved_at 必须为 YYYY-MM-DD 日期",
            })
            rec["approved_at"] = None
        else:
            approved_at = approved_at.strip()
            try:
                datetime.date.fromisoformat(approved_at)
                rec["approved_at"] = approved_at
            except ValueError:
                item_errors.append({
                    "code": "untraceable_approval",
                    "message": f"{prefix} approved_at 不是有效日期：{approved_at}",
                })
                rec["approved_at"] = None

        ticket = item.get("ticket")
        if ticket is not None:
            if not isinstance(ticket, str) or not ticket.strip() or _looks_placeholder(ticket):
                item_errors.append({"code": "untraceable_approval", "message": f"{prefix} ticket 无效"})
                rec["ticket"] = None
            else:
                rec["ticket"] = ticket.strip()
        else:
            rec["ticket"] = None

        evidence = item.get("evidence")
        if evidence is not None:
            ev_path, ev_err = _resolve_under_root(root, evidence, f"{prefix}.evidence")
            rec["evidence"] = evidence if isinstance(evidence, str) else None
            if ev_err:
                item_errors.append({"code": "approval_evidence_invalid", "message": ev_err})
            elif ev_path is not None:
                if not ev_path.is_file():
                    item_errors.append({
                        "code": "approval_evidence_missing",
                        "message": f"{prefix} 签认证据文件不存在：{evidence}",
                    })
                elif ev_path.stat().st_size == 0:
                    item_errors.append({
                        "code": "approval_evidence_empty",
                        "message": f"{prefix} 签认证据文件为空：{evidence}",
                    })
        else:
            rec["evidence"] = None

        rec["errors"] = item_errors
        if item_errors:
            rec["valid"] = False
            errors.extend(item_errors)
        elif region is not None:
            boxes.append(region)
        records.append(rec)

    if width is not None and height is not None and boxes:
        if _union_coverage(boxes) >= width * height:
            errors.append({
                "code": "approvals_cover_whole_image",
                "message": "所有签认区域合并后覆盖整张图片，禁止整图豁免",
            })
            for rec in records:
                if rec.get("valid"):
                    rec["valid"] = False
    return records, boxes, errors, warnings


def _compare_rgba(
    ref: bytes,
    act: bytes,
    width: int,
    height: int,
    boxes: list[tuple[int, int, int, int]],
) -> tuple[int, int, int, int]:
    total = width * height
    raw_diff = 0
    approved_diff = 0
    rows_intervals: dict[int, list[tuple[int, int]]] = {}
    for x, y, w, h in boxes:
        for yy in range(y, y + h):
            rows_intervals.setdefault(yy, []).append((x, x + w))
    row_bytes = width * 4
    for y in range(height):
        base = y * row_bytes
        row_ref = ref[base:base + row_bytes]
        row_act = act[base:base + row_bytes]
        if row_ref == row_act:
            continue
        intervals = rows_intervals.get(y)
        for x in range(width):
            i = x * 4
            if row_ref[i:i + 4] != row_act[i:i + 4]:
                raw_diff += 1
                if intervals:
                    for x0, x1 in intervals:
                        if x0 <= x < x1:
                            approved_diff += 1
                            break
    unapproved = raw_diff - approved_diff
    return total, raw_diff, approved_diff, unapproved


def _fmt_pct(ratio: float | None) -> str:
    if ratio is None:
        return "N/A"
    return f"{ratio * 100:.4f}%"


def _add_error(errors: list[dict[str, str]], code: str, message: str) -> None:
    errors.append({"code": code, "message": message})


def evaluate_case(
    case: Any,
    index: int,
    root: Path,
    default_threshold: float | None,
    default_threshold_error: str | None,
) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    blocked_errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    checks: list[dict[str, Any]] = []

    def check(code: str, ok: bool, message: str) -> None:
        checks.append({"code": code, "ok": bool(ok), "message": message})

    result: dict[str, Any] = {
        "id": None,
        "title": None,
        "status": "fail",
        "reference": None,
        "actual": None,
        "state": None,
        "viewport": None,
        "max_diff_ratio": None,
        "threshold_source": None,
        "dimensions": {"reference": None, "actual": None},
        "total_pixels": None,
        "raw_diff_pixels": None,
        "approved_diff_pixels": None,
        "unapproved_diff_pixels": None,
        "raw_diff_ratio": None,
        "approved_diff_ratio": None,
        "unapproved_diff_ratio": None,
        "approved_differences": [],
        "declared_result": None,
        "declared_diff_ratio": None,
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
        "summary_zh": "",
    }

    if not isinstance(case, dict):
        _add_error(errors, "invalid_case", f"第 {index + 1} 个用例不是对象")
        result["summary_zh"] = f"[FAIL] <case #{index + 1}>：用例结构非法（必须为对象）。"
        return result

    raw_id = case.get("id")
    if not isinstance(raw_id, str) or not raw_id.strip():
        cid = f"<case #{index + 1}>"
        _add_error(errors, "missing_id", f"第 {index + 1} 个用例缺少非空 id")
        result["id"] = cid
    else:
        cid = raw_id.strip()
        result["id"] = cid
    title = case.get("title")
    if isinstance(title, str) and title.strip():
        result["title"] = title.strip()

    state = case.get("state")
    if not isinstance(state, str) or not state.strip() or _looks_placeholder(state):
        _add_error(errors, "missing_state", "缺少有效的 state（界面状态/页签/弹窗状态）")
        check("state_present", False, "state 缺失或为占位文本")
    else:
        result["state"] = state.strip()
        check("state_present", True, f"state 已声明：{result['state']}")

    viewport = case.get("viewport")
    if not isinstance(viewport, str) or not viewport.strip() or _looks_placeholder(viewport):
        _add_error(errors, "missing_viewport", "缺少有效的 viewport（视口尺寸/设备）")
        check("viewport_present", False, "viewport 缺失或为占位文本")
    else:
        result["viewport"] = viewport.strip()
        check("viewport_present", True, f"viewport 已声明：{result['viewport']}")

    threshold: float | None = None
    if "max_diff_ratio" in case and case.get("max_diff_ratio") is not None:
        threshold, terr = _validate_ratio(case.get("max_diff_ratio"))
        if terr:
            _add_error(errors, "invalid_threshold", f"max_diff_ratio 无效：{terr}")
            check("threshold_valid", False, f"max_diff_ratio 无效：{terr}")
        else:
            result["threshold_source"] = "case.max_diff_ratio"
    elif default_threshold_error is not None:
        _add_error(errors, "invalid_threshold", f"defaults.max_diff_ratio 无效：{default_threshold_error}")
        check("threshold_valid", False, f"defaults.max_diff_ratio 无效：{default_threshold_error}")
    elif default_threshold is not None:
        threshold = default_threshold
        result["threshold_source"] = "defaults.max_diff_ratio"
    else:
        _add_error(errors, "missing_threshold", "缺少显式阈值 max_diff_ratio（用例与 defaults 均未声明）")
        check("threshold_present", False, "缺少显式 max_diff_ratio 阈值，不得默认放行")
    if threshold is not None:
        result["max_diff_ratio"] = threshold
        check("threshold_valid", True, f"显式阈值 {_fmt_pct(threshold)}（来源：{result['threshold_source']}）")

    images: dict[str, ImageData] = {}
    for key, label in (("reference", "reference"), ("actual", "actual")):
        raw_path = case.get(key)
        result[key] = raw_path if isinstance(raw_path, str) else None
        if not isinstance(raw_path, str) or not raw_path.strip():
            _add_error(blocked_errors, f"missing_{label}_path", f"缺少 {label} 图片路径")
            check(f"{label}_valid", False, f"{label} 路径缺失")
            continue
        path, perr = _resolve_under_root(root, raw_path, label)
        if perr:
            _add_error(blocked_errors, f"invalid_{label}_path", perr)
            check(f"{label}_valid", False, perr)
            continue
        if not path.exists():
            _add_error(blocked_errors, f"missing_{label}", f"{label} 图片不存在：{raw_path}")
            check(f"{label}_valid", False, f"{label} 图片不存在：{raw_path}")
            continue
        if not path.is_file():
            _add_error(blocked_errors, f"invalid_{label}", f"{label} 路径不是文件：{raw_path}")
            check(f"{label}_valid", False, f"{label} 路径不是文件：{raw_path}")
            continue
        try:
            size = path.stat().st_size
        except OSError as exc:
            _add_error(blocked_errors, f"unreadable_{label}", f"{label} 无法读取：{exc}")
            check(f"{label}_valid", False, f"{label} 无法读取")
            continue
        if size == 0:
            _add_error(blocked_errors, f"empty_{label}", f"{label} 图片为空（0 字节）：{raw_path}")
            check(f"{label}_valid", False, f"{label} 图片为空")
            continue
        try:
            img = decode_png_file(path)
        except PNGError as exc:
            _add_error(blocked_errors, f"unsupported_{label}_image", f"{label} 图片无法解码：{exc}")
            check(f"{label}_valid", False, f"{label} 图片无法解码：{exc}")
            continue
        images[key] = img
        result["dimensions"][key] = f"{img.width}x{img.height}"
        check(
            f"{label}_valid",
            True,
            f"{label} 图片有效：{img.width}x{img.height}，{_COLOR_NAMES[img.color_type]} 8-bit PNG",
        )

    ref_img = images.get("reference")
    act_img = images.get("actual")
    dims_ok = False
    if ref_img is not None and act_img is not None:
        if (ref_img.width, ref_img.height) != (act_img.width, act_img.height):
            _add_error(
                errors,
                "dimension_mismatch",
                f"尺寸不一致：reference {ref_img.width}x{ref_img.height}，actual {act_img.width}x{act_img.height}",
            )
            check("dimensions_match", False, "reference 与 actual 尺寸不一致")
        else:
            dims_ok = True
            check("dimensions_match", True, f"尺寸一致：{ref_img.width}x{ref_img.height}")

    approvals_raw = case.get("approved_differences")
    width = ref_img.width if dims_ok and ref_img else None
    height = ref_img.height if dims_ok and ref_img else None
    approval_records, boxes, approval_errors, approval_warnings = _validate_approvals(
        approvals_raw, root, width, height
    )
    errors.extend(approval_errors)
    warnings.extend(approval_warnings)
    result["approved_differences"] = approval_records
    if approvals_raw is not None:
        check(
            "approved_differences_valid",
            not approval_errors,
            "签认差异可追溯且区域合法" if not approval_errors else f"签认差异存在 {len(approval_errors)} 项问题",
        )

    computed_ratio: float | None = None
    if dims_ok and ref_img is not None and act_img is not None:
        total, raw_diff, approved_diff, unapproved = _compare_rgba(
            ref_img.rgba, act_img.rgba, ref_img.width, ref_img.height, boxes
        )
        raw_ratio = raw_diff / total if total else 0.0
        approved_ratio = approved_diff / total if total else 0.0
        unapproved_ratio = unapproved / total if total else 0.0
        computed_ratio = unapproved_ratio
        result.update({
            "total_pixels": total,
            "raw_diff_pixels": raw_diff,
            "approved_diff_pixels": approved_diff,
            "unapproved_diff_pixels": unapproved,
            "raw_diff_ratio": raw_ratio,
            "approved_diff_ratio": approved_ratio,
            "unapproved_diff_ratio": unapproved_ratio,
        })
        # 记录每个签认区域实际覆盖的差异像素数，便于追溯
        for rec in approval_records:
            region = rec.get("region")
            if not region or not rec.get("valid"):
                rec["diff_pixels_covered"] = None
                continue
            x, y, w, h = region
            covered = 0
            for yy in range(y, y + h):
                base = yy * ref_img.width * 4
                for xx in range(x, x + w):
                    i = base + xx * 4
                    if ref_img.rgba[i:i + 4] != act_img.rgba[i:i + 4]:
                        covered += 1
            rec["diff_pixels_covered"] = covered
            if covered == 0:
                warnings.append({
                    "code": "approval_unused",
                    "message": f"签认区域 {rec.get('id')} 内没有像素差异（可能已过期或区域错误）",
                })
        check("pixel_diff_computed", True, f"逐像素比较完成：原始差异 {raw_diff}/{total} 像素")
        if threshold is not None:
            if unapproved_ratio <= threshold:
                check(
                    "diff_within_threshold",
                    True,
                    f"未豁免差异 {_fmt_pct(unapproved_ratio)} <= 阈值 {_fmt_pct(threshold)}",
                )
            else:
                _add_error(
                    errors,
                    "diff_exceeds_threshold",
                    f"未豁免差异 {_fmt_pct(unapproved_ratio)} 超过阈值 {_fmt_pct(threshold)}"
                    f"（差异像素 {unapproved}/{total}）",
                )
                check(
                    "diff_within_threshold",
                    False,
                    f"未豁免差异 {_fmt_pct(unapproved_ratio)} 超过阈值 {_fmt_pct(threshold)}",
                )
        if boxes and raw_diff > 0:
            used = [r.get("id") for r in approval_records if (r.get("diff_pixels_covered") or 0) > 0]
            if used:
                result["passed_with_approved_differences"] = True

    # 声明与结果一致性（声明字段不参与“实质结果”的计算）
    substantive_errors = list(blocked_errors) + list(errors)
    substantive_pass = not substantive_errors

    declared_result = case.get("declared_result")
    if declared_result is not None:
        result["declared_result"] = declared_result
        if declared_result not in ("pass", "fail"):
            _add_error(errors, "invalid_declared_result", "declared_result 只能为 \"pass\" 或 \"fail\"")
            check("declared_result_consistent", False, "declared_result 取值非法")
        else:
            expected_decl = "pass" if substantive_pass else "fail"
            if declared_result != expected_decl:
                _add_error(
                    errors,
                    "declared_result_mismatch",
                    f"声明结果 {declared_result} 与实际校验结果 {expected_decl} 矛盾",
                )
                check("declared_result_consistent", False, "声明结果与实际校验结果矛盾")
            else:
                check("declared_result_consistent", True, f"声明结果与实际一致：{declared_result}")

    declared_ratio = case.get("declared_diff_ratio")
    if declared_ratio is not None:
        result["declared_diff_ratio"] = declared_ratio
        dval, derr = _validate_ratio(declared_ratio)
        if derr:
            _add_error(errors, "invalid_declared_diff_ratio", f"declared_diff_ratio 无效：{derr}")
            check("declared_diff_ratio_consistent", False, "declared_diff_ratio 取值非法")
        elif computed_ratio is None:
            _add_error(
                errors,
                "declared_diff_ratio_unverifiable",
                "声明了 declared_diff_ratio，但图片不可比较，无法核实",
            )
            check("declared_diff_ratio_consistent", False, "无法核实声明的差异比例")
        elif dval is not None and abs(dval - computed_ratio) > DECLARED_RATIO_TOLERANCE:
            _add_error(
                errors,
                "declared_diff_ratio_mismatch",
                f"声明差异比例 {_fmt_pct(dval)} 与实际未豁免差异 {_fmt_pct(computed_ratio)} 不一致",
            )
            check("declared_diff_ratio_consistent", False, "声明差异比例与实际不一致")
        else:
            check("declared_diff_ratio_consistent", True, "声明差异比例与实际一致")

    result["errors"] = blocked_errors + errors
    if blocked_errors:
        result["status"] = "blocked"
    elif errors:
        result["status"] = "fail"
    else:
        result["status"] = "pass"

    # 中文摘要
    label = cid if title is None else f"{cid}（{result['title']}）"
    if result["status"] == "pass":
        parts = [f"[PASS] {label}"]
        if dims_ok and ref_img is not None and act_img is not None:
            parts.append(f"尺寸 {ref_img.width}x{ref_img.height}")
            if result["raw_diff_ratio"] is not None:
                if result["approved_diff_pixels"]:
                    parts.append(
                        f"原始差异 {_fmt_pct(result['raw_diff_ratio'])}，"
                        f"已签认豁免 {_fmt_pct(result['approved_diff_ratio'])}"
                        f"（{len([r for r in approval_records if r.get('valid')])} 处），"
                        f"未豁免 {_fmt_pct(result['unapproved_diff_ratio'])}"
                    )
                else:
                    parts.append(f"未豁免差异 {_fmt_pct(result['unapproved_diff_ratio'])}")
            parts.append(f"阈值 {_fmt_pct(threshold)}")
        result["summary_zh"] = "，".join(parts) + "，通过；注意：图片对比通过不等于业务流程通过。"
    elif result["status"] == "blocked":
        msgs = "；".join(e["message"] for e in result["errors"][:4])
        result["summary_zh"] = f"[BLOCKED] {label}：{msgs}；证据不足，不通过。"
    else:
        msgs = "；".join(e["message"] for e in result["errors"][:4])
        result["summary_zh"] = f"[FAIL] {label}：{msgs}；不通过。"
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ui_compare/check.py",
        description="UI 对比测试门禁：真实 PNG 像素对比 + 显式阈值 + 可追溯签认差异。",
    )
    parser.add_argument("--root", default=".", help="项目根目录（默认当前目录）")
    parser.add_argument("--json", action="store_true", help="仅输出 JSON（含逐用例中文摘要 summary_zh）")
    parser.add_argument("--version", action="version", version=f"{TOOL_NAME} {TOOL_VERSION}")
    return parser


def _emit_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _is_safe_rel_path(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    s = value.strip().replace("\\", "/")
    if not s or s.startswith("/") or s.startswith("//") or _DRIVE_RE.match(s):
        return False
    parts = [p for p in s.split("/") if p not in ("", ".")]
    return bool(parts) and ".." not in parts


def _contract_findings(
    results: list[dict[str, Any]], global_errors: list[dict[str, Any]], summary_zh: str
) -> list[dict[str, Any]]:
    manifest_path = "/".join(MANIFEST_REL)
    findings: list[dict[str, Any]] = []
    for cr in results:
        if cr.get("status") == "pass":
            continue
        path = cr.get("actual") or cr.get("reference") or ""
        if not _is_safe_rel_path(path):
            path = manifest_path
        errs = cr.get("errors") or []
        rule = "ui_case_failed"
        if errs and isinstance(errs[0], dict) and errs[0].get("code"):
            rule = str(errs[0]["code"])
        message = cr.get("summary_zh") or summary_zh or "UI 对比用例未通过"
        findings.append({"rule": rule, "path": str(path), "line": 0, "message": str(message)})
    for ge in global_errors or []:
        if isinstance(ge, dict):
            findings.append({
                "rule": str(ge.get("code") or "global_error"),
                "path": manifest_path,
                "line": 0,
                "message": str(ge.get("message") or "全局错误"),
            })
    if not findings:
        findings.append({
            "rule": "ui_compare_failed",
            "path": manifest_path,
            "line": 0,
            "message": str(summary_zh or "UI 对比未通过"),
        })
    return findings


def _fatal(root_arg: str, manifest_arg: str, code: str, message: str, as_json: bool) -> int:
    payload = {
        "tool": TOOL_NAME,
        "profile": TOOL_NAME,
        "status": "error",
        "checked": 0,
        "findings": [],
        "version": TOOL_VERSION,
        "root": root_arg,
        "manifest": manifest_arg,
        "passed": False,
        "fatal_error": {"code": code, "message": message},
        "summary_zh": f"[ERROR] {message}",
        "cases": [],
        "global_errors": [],
    }
    if as_json:
        _emit_json(payload)
    else:
        print(f"[ERROR] {message}", file=sys.stderr)
    return 2


def run(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    root_arg = args.root
    root = Path(root_arg)
    manifest_path = root.joinpath(*MANIFEST_REL)
    manifest_display = "/".join(MANIFEST_REL)
    if not root.exists() or not root.is_dir():
        return _fatal(root_arg, manifest_display, "root_not_found", f"--root 目录不存在：{root_arg}", args.json)
    if not manifest_path.is_file():
        return _fatal(
            root_arg, manifest_display, "manifest_not_found",
            f"清单文件不存在：{manifest_display}（相对于 --root）", args.json,
        )
    try:
        manifest_text = manifest_path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        return _fatal(root_arg, manifest_display, "manifest_unreadable", f"无法读取清单：{exc}", args.json)
    try:
        manifest = json.loads(manifest_text)
    except json.JSONDecodeError as exc:
        return _fatal(
            root_arg, manifest_display, "manifest_invalid_json",
            f"清单 JSON 解析失败：第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}", args.json,
        )
    if not isinstance(manifest, dict):
        return _fatal(root_arg, manifest_display, "manifest_invalid_schema", "清单顶层必须为 JSON 对象", args.json)
    if "cases" not in manifest or not isinstance(manifest.get("cases"), list):
        return _fatal(
            root_arg, manifest_display, "manifest_invalid_schema",
            "清单必须包含数组字段 cases", args.json,
        )

    defaults = manifest.get("defaults")
    default_threshold: float | None = None
    default_threshold_error: str | None = None
    if defaults is not None:
        if not isinstance(defaults, dict):
            return _fatal(
                root_arg, manifest_display, "manifest_invalid_schema",
                "defaults 必须为 JSON 对象", args.json,
            )
        if "max_diff_ratio" in defaults and defaults.get("max_diff_ratio") is not None:
            default_threshold, default_threshold_error = _validate_ratio(defaults.get("max_diff_ratio"))

    global_errors: list[dict[str, str]] = []
    cases = manifest["cases"]
    if not cases:
        global_errors.append({"code": "no_cases", "message": "manifest.cases 为空，没有任何 UI 对比用例，不得放行"})

    results: list[dict[str, Any]] = []
    seen_case_ids: set[str] = set()
    duplicate_case_ids: set[str] = set()
    for idx, case in enumerate(cases):
        case_result = evaluate_case(case, idx, root, default_threshold, default_threshold_error)
        cid = case_result.get("id")
        if isinstance(cid, str) and not cid.startswith("<case #"):
            if cid in seen_case_ids:
                duplicate_case_ids.add(cid)
            seen_case_ids.add(cid)
        results.append(case_result)

    if duplicate_case_ids:
        for cid in sorted(duplicate_case_ids):
            global_errors.append({"code": "duplicate_case_id", "message": f"用例 id 重复：{cid}"})
        for cr in results:
            if cr.get("id") in duplicate_case_ids:
                cr["errors"].append({"code": "duplicate_case_id", "message": f"用例 id 重复：{cr['id']}"})
                if cr["status"] == "blocked":
                    cr["summary_zh"] = f"[BLOCKED] {cr['id']}：用例 id 重复；{cr['summary_zh']}"
                else:
                    cr["status"] = "fail"
                    cr["summary_zh"] = f"[FAIL] {cr['id']}：用例 id 重复：{cr['id']}；不通过。"

    summary = {
        "total": len(results),
        "passed": sum(1 for r in results if r["status"] == "pass"),
        "failed": sum(1 for r in results if r["status"] == "fail"),
        "blocked": sum(1 for r in results if r["status"] == "blocked"),
    }
    passed = not global_errors and summary["total"] > 0 and summary["passed"] == summary["total"]

    if passed:
        summary_zh = (
            f"通过：{summary['passed']}/{summary['total']} 个 UI 对比用例满足显式阈值与证据要求。"
            "注意：图片对比通过不等于业务流程通过。"
        )
    else:
        parts = [f"未通过：{summary['passed']}/{summary['total']} 通过，{summary['failed']} 失败，{summary['blocked']} 阻塞"]
        if global_errors:
            parts.append(f"全局问题 {len(global_errors)} 项")
        summary_zh = "；".join(parts) + "。"

    payload = {
        "tool": TOOL_NAME,
        "profile": TOOL_NAME,
        "status": "pass" if passed else "fail",
        "checked": summary["total"],
        "findings": [] if passed else _contract_findings(results, global_errors, summary_zh),
        "version": TOOL_VERSION,
        "root": root_arg,
        "manifest": manifest_display,
        "passed": passed,
        "summary": summary,
        "summary_zh": summary_zh,
        "threshold_policy": "explicit_only_no_default_fallback",
        "disclaimer_zh": "图片对比仅验证视觉像素一致性与签认差异可追溯，不等于业务流程、交互或可用性通过。",
        "global_errors": global_errors,
        "cases": results,
    }

    if args.json:
        _emit_json(payload)
    else:
        for cr in results:
            print(cr["summary_zh"])
            for w in cr["warnings"]:
                print(f"  提示：{w['message']}")
        for ge in global_errors:
            print(f"[FAIL] 全局：{ge['message']}")
        print(summary_zh)
    return 0 if passed else 1


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
