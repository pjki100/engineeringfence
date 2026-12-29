#!/usr/bin/env python3
"""ui_compare 模块自测：合成 PNG 正反例，仅用标准库。"""
from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK = HERE / "check.py"
sys.path.insert(0, str(HERE))
import check as uic  # noqa: E402

PNG_SIG = b"\x89PNG\r\n\x1a\n"


def _chunk(ctype: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _apply_filter(row: bytes, prev: bytes, bpp: int, ft: int) -> bytes:
    out = bytearray(len(row))
    for i in range(len(row)):
        a = row[i - bpp] if i >= bpp else 0
        b = prev[i]
        c = prev[i - bpp] if i >= bpp else 0
        if ft == 0:
            pred = 0
        elif ft == 1:
            pred = a
        elif ft == 2:
            pred = b
        elif ft == 3:
            pred = (a + b) // 2
        elif ft == 4:
            pred = _paeth(a, b, c)
        else:
            raise ValueError(ft)
        out[i] = (row[i] - pred) & 0xFF
    return bytes(out)


def make_png(width: int, height: int, pixels: bytes, color_type: int = 6, filter_type: int = 0,
             bit_depth: int = 8, interlace: int = 0) -> bytes:
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
    stride = width * bpp
    assert len(pixels) == stride * height
    raw = bytearray()
    prev = bytes(stride)
    for y in range(height):
        row = bytes(pixels[y * stride:(y + 1) * stride])
        ft = filter_type if filter_type in (0, 1, 2, 3, 4) else filter_type % 5
        raw.append(ft)
        raw.extend(_apply_filter(row, prev, bpp, ft))
        prev = row
    ihdr = struct.pack(">IIBBBBB", width, height, bit_depth, color_type, 0, 0, interlace)
    return PNG_SIG + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(raw))) + _chunk(b"IEND", b"")


def solid_rgba(width: int, height: int, color=(20, 40, 60, 255)) -> bytearray:
    return bytearray(bytes(color) * (width * height))


def solid_rgb(width: int, height: int, color=(20, 40, 60)) -> bytearray:
    return bytearray(bytes(color) * (width * height))


def set_pixel_rgba(buf: bytearray, width: int, x: int, y: int, color) -> None:
    i = (y * width + x) * 4
    buf[i:i + 4] = bytes(color)


def set_rect_rgba(buf: bytearray, width: int, x0: int, y0: int, w: int, h: int, color) -> None:
    for y in range(y0, y0 + h):
        for x in range(x0, x0 + w):
            set_pixel_rgba(buf, width, x, y, color)


def approval(**overrides):
    base = {
        "id": "AD-01",
        "region": [20, 30, 10, 10],
        "reason": "字体抗锯齿差异，经人工核对可接受",
        "approved_by": "审核人甲",
        "approved_at": "2026-12-28",
        "ticket": "SYN-UI-01",
    }
    base.update(overrides)
    return base


class UICheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "ui-compare" / "reference").mkdir(parents=True)
        (self.root / "ui-compare" / "actual").mkdir(parents=True)
        (self.root / "ui-compare" / "approvals").mkdir(parents=True)
        (self.root / "ui-compare" / "approvals" / "AD-01.txt").write_text(
            "人工复核记录：差异区域为字体抗锯齿，业务布局一致。\n", encoding="utf-8"
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def put(self, rel: str, data) -> Path:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes):
            p.write_bytes(data)
        else:
            p.write_text(data, encoding="utf-8")
        return p

    def write_manifest(self, cases, defaults=None) -> None:
        manifest = {"schema_version": 1, "project": "synthetic-demo", "cases": cases}
        if defaults is not None:
            manifest["defaults"] = defaults
        self.put("ui-compare/manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))

    def run_cli(self, as_json: bool = True, root: Path | None = None):
        cmd = [sys.executable, str(CHECK), "--root", str(root or self.root)]
        if as_json:
            cmd.append("--json")
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)
        payload = None
        if as_json and proc.stdout.strip():
            payload = json.loads(proc.stdout)
        return proc, payload

    def base_case(self, cid="case-1", **overrides):
        case = {
            "id": cid,
            "title": "首页默认态",
            "reference": "ui-compare/reference/home.png",
            "actual": "ui-compare/actual/home.png",
            "state": "登录后首页 / 默认页签",
            "viewport": "1440x900",
            "max_diff_ratio": 0.0,
        }
        case.update(overrides)
        return case

    # ---------- 正例 ----------
    def test_identical_rgb_png_passes(self):
        w, h = 24, 16
        png = make_png(w, h, bytes(solid_rgb(w, h)), color_type=2)
        self.put("ui-compare/reference/home.png", png)
        self.put("ui-compare/actual/home.png", png)
        self.write_manifest([self.base_case()])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertTrue(data["passed"])
        case = data["cases"][0]
        self.assertEqual(case["status"], "pass")
        self.assertEqual(case["raw_diff_pixels"], 0)
        self.assertEqual(case["raw_diff_ratio"], 0.0)
        self.assertEqual(case["dimensions"], {"reference": "24x16", "actual": "24x16"})
        self.assertIn("PASS", case["summary_zh"])
        self.assertIn("不等于业务流程", data["disclaimer_zh"])

    def test_identical_rgba_png_passes(self):
        w, h = 24, 16
        png = make_png(w, h, bytes(solid_rgba(w, h)), color_type=6)
        self.put("ui-compare/reference/home.png", png)
        self.put("ui-compare/actual/home.png", png)
        self.write_manifest([self.base_case(max_diff_ratio=0.001)])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(data["cases"][0]["status"], "pass")

    def test_rgb_vs_rgba_normalized_equal_passes(self):
        w, h = 8, 8
        self.put("ui-compare/reference/home.png", make_png(w, h, bytes(solid_rgb(w, h)), color_type=2))
        self.put("ui-compare/actual/home.png", make_png(w, h, bytes(solid_rgba(w, h)), color_type=6))
        self.write_manifest([self.base_case()])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(data["cases"][0]["raw_diff_pixels"], 0)

    def test_grayscale_png_supported(self):
        w, h = 8, 8
        png = make_png(w, h, bytes([128] * (w * h)), color_type=0)
        self.put("ui-compare/reference/home.png", png)
        self.put("ui-compare/actual/home.png", png)
        self.write_manifest([self.base_case()])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(data["cases"][0]["status"], "pass")

    def test_all_png_filters_decode(self):
        w, h = 13, 7
        buf = solid_rgba(w, h)
        set_rect_rgba(buf, w, 2, 1, 4, 3, (200, 10, 10, 255))
        ref = uic.decode_png_bytes(make_png(w, h, bytes(buf), filter_type=0))
        for ft in (1, 2, 3, 4):
            img = uic.decode_png_bytes(make_png(w, h, bytes(buf), filter_type=ft))
            self.assertEqual(img.rgba, ref.rgba, f"filter {ft} decode mismatch")
        self.put("ui-compare/reference/home.png", make_png(w, h, bytes(buf), filter_type=0))
        self.put("ui-compare/actual/home.png", make_png(w, h, bytes(buf), filter_type=4))
        self.write_manifest([self.base_case()])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_pixel_diff_within_threshold_passes(self):
        w, h = 100, 100
        ref = solid_rgba(w, h)
        act = solid_rgba(w, h)
        set_pixel_rgba(act, w, 5, 5, (255, 255, 255, 255))
        self.put("ui-compare/reference/home.png", make_png(w, h, bytes(ref)))
        self.put("ui-compare/actual/home.png", make_png(w, h, bytes(act)))
        self.write_manifest([self.base_case(max_diff_ratio=0.001)])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        case = data["cases"][0]
        self.assertEqual(case["raw_diff_pixels"], 1)
        self.assertAlmostEqual(case["raw_diff_ratio"], 0.0001)
        self.assertEqual(case["status"], "pass")

    def test_diff_equal_threshold_passes(self):
        w, h = 100, 100
        ref = solid_rgba(w, h)
        act = solid_rgba(w, h)
        set_rect_rgba(act, w, 0, 0, 10, 10, (1, 2, 3, 4))
        self.put("ui-compare/reference/home.png", make_png(w, h, bytes(ref)))
        self.put("ui-compare/actual/home.png", make_png(w, h, bytes(act)))
        self.write_manifest([self.base_case(max_diff_ratio=0.01)])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertAlmostEqual(data["cases"][0]["raw_diff_ratio"], 0.01)

    def test_alpha_only_diff_is_counted(self):
        w, h = 10, 10
        ref = solid_rgba(w, h, (10, 20, 30, 255))
        act = solid_rgba(w, h, (10, 20, 30, 128))
        self.put("ui-compare/reference/home.png", make_png(w, h, bytes(ref)))
        self.put("ui-compare/actual/home.png", make_png(w, h, bytes(act)))
        self.write_manifest([self.base_case(max_diff_ratio=0.5)])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(data["cases"][0]["raw_diff_ratio"], 1.0)

    # ---------- 负例：像素/尺寸/缺图 ----------
    def test_pixel_diff_exceeds_threshold_fails(self):
        w, h = 10, 10
        ref = solid_rgba(w, h)
        act = solid_rgba(w, h)
        set_pixel_rgba(act, w, 0, 0, (255, 0, 0, 255))
        set_pixel_rgba(act, w, 1, 0, (0, 255, 0, 255))
        self.put("ui-compare/reference/home.png", make_png(w, h, bytes(ref)))
        self.put("ui-compare/actual/home.png", make_png(w, h, bytes(act)))
        self.write_manifest([self.base_case(max_diff_ratio=0.01)])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(data["passed"])
        case = data["cases"][0]
        self.assertEqual(case["status"], "fail")
        self.assertIn("diff_exceeds_threshold", [e["code"] for e in case["errors"]])
        self.assertAlmostEqual(case["raw_diff_ratio"], 0.02)

    def test_dimension_mismatch_fails(self):
        self.put("ui-compare/reference/home.png", make_png(10, 10, bytes(solid_rgba(10, 10))))
        self.put("ui-compare/actual/home.png", make_png(10, 11, bytes(solid_rgba(10, 11))))
        self.write_manifest([self.base_case(max_diff_ratio=0.5)])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        case = data["cases"][0]
        self.assertEqual(case["status"], "fail")
        self.assertIn("dimension_mismatch", [e["code"] for e in case["errors"]])
        self.assertEqual(case["raw_diff_ratio"], None)

    def test_missing_reference_blocked(self):
        self.put("ui-compare/actual/home.png", make_png(10, 10, bytes(solid_rgba(10, 10))))
        self.write_manifest([self.base_case()])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        case = data["cases"][0]
        self.assertEqual(case["status"], "blocked")
        self.assertIn("missing_reference", [e["code"] for e in case["errors"]])

    def test_missing_actual_blocked(self):
        self.put("ui-compare/reference/home.png", make_png(10, 10, bytes(solid_rgba(10, 10))))
        self.write_manifest([self.base_case()])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(data["cases"][0]["status"], "blocked")
        self.assertIn("missing_actual", [e["code"] for e in data["cases"][0]["errors"]])

    def test_empty_image_blocked(self):
        self.put("ui-compare/reference/home.png", make_png(10, 10, bytes(solid_rgba(10, 10))))
        self.put("ui-compare/actual/home.png", b"")
        self.write_manifest([self.base_case()])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(data["cases"][0]["status"], "blocked")
        self.assertIn("empty_actual", [e["code"] for e in data["cases"][0]["errors"]])

    def test_path_outside_root_blocked(self):
        outside = Path(self.tmp.name).parent / "outside-ui-compare.png"
        outside.write_bytes(make_png(10, 10, bytes(solid_rgba(10, 10))))
        try:
            self.put("ui-compare/actual/home.png", make_png(10, 10, bytes(solid_rgba(10, 10))))
            self.write_manifest([self.base_case(reference="../outside-ui-compare.png")])
            proc, data = self.run_cli()
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(data["cases"][0]["status"], "blocked")
            self.assertIn("invalid_reference_path", [e["code"] for e in data["cases"][0]["errors"]])
        finally:
            outside.unlink(missing_ok=True)

    def test_absolute_path_rejected(self):
        p = self.put("ui-compare/reference/home.png", make_png(10, 10, bytes(solid_rgba(10, 10))))
        self.put("ui-compare/actual/home.png", make_png(10, 10, bytes(solid_rgba(10, 10))))
        self.write_manifest([self.base_case(reference=str(p.resolve()))])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(data["cases"][0]["status"], "blocked")

    # ---------- 负例：格式不支持/损坏 ----------
    def _assert_blocked_for_actual_bytes(self, payload: bytes):
        self.put("ui-compare/reference/home.png", make_png(10, 10, bytes(solid_rgba(10, 10))))
        self.put("ui-compare/actual/home.png", payload)
        self.write_manifest([self.base_case()])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        case = data["cases"][0]
        self.assertEqual(case["status"], "blocked", case)
        self.assertFalse(data["passed"])
        return case

    def test_jpeg_rejected_not_green(self):
        case = self._assert_blocked_for_actual_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 64)
        self.assertIn("unsupported_actual_image", [e["code"] for e in case["errors"]])

    def test_palette_png_rejected(self):
        ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 3, 0, 0, 0)
        png = PNG_SIG + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00")) + _chunk(b"IEND", b"")
        case = self._assert_blocked_for_actual_bytes(png)
        self.assertIn("color type 3", case["errors"][0]["message"])

    def test_16bit_png_rejected(self):
        ihdr = struct.pack(">IIBBBBB", 1, 1, 16, 2, 0, 0, 0)
        png = PNG_SIG + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(b"\x00" * 10)) + _chunk(b"IEND", b"")
        case = self._assert_blocked_for_actual_bytes(png)
        self.assertIn("位深", case["errors"][0]["message"])

    def test_interlaced_png_rejected(self):
        png = make_png(4, 4, bytes(solid_rgba(4, 4)), interlace=1)
        case = self._assert_blocked_for_actual_bytes(png)
        self.assertIn("隔行", case["errors"][0]["message"])

    def test_corrupt_crc_png_rejected(self):
        png = bytearray(make_png(4, 4, bytes(solid_rgba(4, 4))))
        # 破坏 IDAT 数据区一个字节（同时触发 CRC 失败）
        png[40] ^= 0xFF
        case = self._assert_blocked_for_actual_bytes(bytes(png))
        self.assertIn("CRC", case["errors"][0]["message"])

    def test_truncated_png_rejected(self):
        png = make_png(4, 4, bytes(solid_rgba(4, 4)))[:24]
        self._assert_blocked_for_actual_bytes(png)

    def test_trailing_bytes_after_iend_rejected(self):
        png = make_png(4, 4, bytes(solid_rgba(4, 4))) + b"garbage"
        self._assert_blocked_for_actual_bytes(png)

    # ---------- 负例：字段/阈值/声明 ----------
    def test_missing_state_fails(self):
        png = make_png(8, 8, bytes(solid_rgba(8, 8)))
        self.put("ui-compare/reference/home.png", png)
        self.put("ui-compare/actual/home.png", png)
        case = self.base_case()
        del case["state"]
        self.write_manifest([case])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(data["cases"][0]["status"], "fail")
        self.assertIn("missing_state", [e["code"] for e in data["cases"][0]["errors"]])

    def test_missing_viewport_fails(self):
        png = make_png(8, 8, bytes(solid_rgba(8, 8)))
        self.put("ui-compare/reference/home.png", png)
        self.put("ui-compare/actual/home.png", png)
        self.write_manifest([self.base_case(viewport="")])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("missing_viewport", [e["code"] for e in data["cases"][0]["errors"]])

    def test_missing_threshold_fails(self):
        png = make_png(8, 8, bytes(solid_rgba(8, 8)))
        self.put("ui-compare/reference/home.png", png)
        self.put("ui-compare/actual/home.png", png)
        case = self.base_case()
        del case["max_diff_ratio"]
        self.write_manifest([case])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(data["passed"])
        self.assertEqual(data["cases"][0]["status"], "fail")
        self.assertIn("missing_threshold", [e["code"] for e in data["cases"][0]["errors"]])

    def test_default_threshold_used_and_case_override(self):
        png = make_png(8, 8, bytes(solid_rgba(8, 8)))
        self.put("ui-compare/reference/home.png", png)
        self.put("ui-compare/actual/home.png", png)
        case = self.base_case()
        del case["max_diff_ratio"]
        self.write_manifest([case], defaults={"max_diff_ratio": 0.01})
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(data["cases"][0]["threshold_source"], "defaults.max_diff_ratio")
        self.assertEqual(data["cases"][0]["max_diff_ratio"], 0.01)

    def test_invalid_threshold_values_fail(self):
        png = make_png(8, 8, bytes(solid_rgba(8, 8)))
        self.put("ui-compare/reference/home.png", png)
        self.put("ui-compare/actual/home.png", png)
        for bad in (-0.1, 1.1, "0.1", True, None):
            with self.subTest(bad=bad):
                self.write_manifest([self.base_case(max_diff_ratio=bad)])
                proc, data = self.run_cli()
                self.assertEqual(proc.returncode, 1)
                codes = [e["code"] for e in data["cases"][0]["errors"]]
                expected_code = "missing_threshold" if bad is None else "invalid_threshold"
                self.assertIn(expected_code, codes)

    def test_declared_result_mismatch_both_directions(self):
        w, h = 10, 10
        ref = solid_rgba(w, h)
        act = solid_rgba(w, h)
        set_pixel_rgba(act, w, 0, 0, (255, 255, 255, 255))
        self.put("ui-compare/reference/home.png", make_png(w, h, bytes(ref)))
        self.put("ui-compare/actual/home.png", make_png(w, h, bytes(act)))
        self.write_manifest([self.base_case(max_diff_ratio=0.001, declared_result="pass")])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("declared_result_mismatch", [e["code"] for e in data["cases"][0]["errors"]])

        self.put("ui-compare/actual/home.png", make_png(w, h, bytes(ref)))
        self.write_manifest([self.base_case(max_diff_ratio=0.001, declared_result="fail")])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("declared_result_mismatch", [e["code"] for e in data["cases"][0]["errors"]])

    def test_declared_result_consistent_passes(self):
        png = make_png(8, 8, bytes(solid_rgba(8, 8)))
        self.put("ui-compare/reference/home.png", png)
        self.put("ui-compare/actual/home.png", png)
        self.write_manifest([self.base_case(declared_result="pass")])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_declared_diff_ratio_mismatch_and_match(self):
        w, h = 100, 100
        ref = solid_rgba(w, h)
        act = solid_rgba(w, h)
        set_rect_rgba(act, w, 0, 0, 10, 10, (255, 255, 255, 255))
        self.put("ui-compare/reference/home.png", make_png(w, h, bytes(ref)))
        self.put("ui-compare/actual/home.png", make_png(w, h, bytes(act)))
        self.write_manifest([self.base_case(max_diff_ratio=0.05, declared_diff_ratio=0.0)])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("declared_diff_ratio_mismatch", [e["code"] for e in data["cases"][0]["errors"]])

        self.write_manifest([self.base_case(max_diff_ratio=0.05, declared_diff_ratio=0.01)])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)

    # ---------- 签认差异：正例与“伪批准” ----------
    def _setup_approved_project(self, approval_obj, *, max_ratio=0.001):
        w, h = 100, 100
        ref = solid_rgba(w, h)
        act = solid_rgba(w, h)
        set_rect_rgba(act, w, 20, 30, 10, 10, (250, 250, 250, 255))
        self.put("ui-compare/reference/home.png", make_png(w, h, bytes(ref)))
        self.put("ui-compare/actual/home.png", make_png(w, h, bytes(act)))
        self.write_manifest([self.base_case(
            max_diff_ratio=max_ratio,
            approved_differences=[approval_obj],
        )])

    def test_valid_approved_difference_passes_and_is_traceable(self):
        self._setup_approved_project(approval(evidence="ui-compare/approvals/AD-01.txt"))
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)
        case = data["cases"][0]
        self.assertEqual(case["status"], "pass")
        self.assertAlmostEqual(case["raw_diff_ratio"], 0.01)
        self.assertAlmostEqual(case["approved_diff_ratio"], 0.01)
        self.assertAlmostEqual(case["unapproved_diff_ratio"], 0.0)
        rec = case["approved_differences"][0]
        self.assertEqual(rec["id"], "AD-01")
        self.assertEqual(rec["approved_by"], "审核人甲")
        self.assertEqual(rec["approved_at"], "2026-12-28")
        self.assertEqual(rec["diff_pixels_covered"], 100)
        self.assertTrue(rec["valid"])
        self.assertIn("签认", case["summary_zh"])

    def test_approved_region_dict_form_passes(self):
        self._setup_approved_project(approval(region={"x": 20, "y": 30, "width": 10, "height": 10}))
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_approval_not_covering_diff_fails(self):
        self._setup_approved_project(approval(region=[0, 0, 5, 5]))
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        case = data["cases"][0]
        self.assertIn("diff_exceeds_threshold", [e["code"] for e in case["errors"]])
        self.assertIn("approval_unused", [w["code"] for w in case["warnings"]])

    def test_fake_approvals_rejected(self):
        bad_variants = [
            ("missing_approver", approval(approved_by="")),
            ("placeholder_approver", approval(approved_by="TODO")),
            ("missing_reason", approval(reason="  ")),
            ("placeholder_reason", approval(reason="占位")),
            ("missing_date", approval(approved_at="")),
            ("invalid_date", approval(approved_at="2026-13-40")),
            ("date_not_iso", approval(approved_at="2026/12/28")),
            ("missing_id", approval(id="")),
            ("region_zero", approval(region=[20, 30, 0, 10])),
            ("region_negative", approval(region=[-1, 30, 10, 10])),
            ("region_out_of_bounds", approval(region=[95, 95, 10, 10])),
            ("region_bad_type", approval(region=["20", 30, 10, 10])),
            ("whole_image", approval(region=[0, 0, 100, 100])),
            ("missing_evidence_file", approval(evidence="ui-compare/approvals/nope.txt")),
            ("evidence_traversal", approval(evidence="../outside.txt")),
            ("placeholder_ticket", approval(ticket="TBD")),
        ]
        for name, bad in bad_variants:
            with self.subTest(name=name):
                self._setup_approved_project(bad)
                proc, data = self.run_cli()
                self.assertEqual(proc.returncode, 1, f"{name} should fail: {proc.stdout}")
                self.assertFalse(data["passed"], name)
                self.assertEqual(data["cases"][0]["status"], "fail", name)

    def test_split_approvals_covering_whole_image_rejected(self):
        w, h = 100, 100
        ref = solid_rgba(w, h)
        act = solid_rgba(w, h)
        set_rect_rgba(act, w, 20, 30, 10, 10, (250, 250, 250, 255))
        self.put("ui-compare/reference/home.png", make_png(w, h, bytes(ref)))
        self.put("ui-compare/actual/home.png", make_png(w, h, bytes(act)))
        a1 = approval(id="AD-1", region=[0, 0, 50, 100])
        a2 = approval(id="AD-2", region=[50, 0, 50, 100])
        self.write_manifest([self.base_case(max_diff_ratio=0.001, approved_differences=[a1, a2])])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("approvals_cover_whole_image", [e["code"] for e in data["cases"][0]["errors"]])

    def test_duplicate_approval_ids_rejected(self):
        w, h = 100, 100
        ref = solid_rgba(w, h)
        act = solid_rgba(w, h)
        set_rect_rgba(act, w, 20, 30, 10, 10, (250, 250, 250, 255))
        self.put("ui-compare/reference/home.png", make_png(w, h, bytes(ref)))
        self.put("ui-compare/actual/home.png", make_png(w, h, bytes(act)))
        a1 = approval(id="AD-1", region=[20, 30, 10, 10])
        a2 = approval(id="AD-1", region=[20, 30, 10, 10])
        self.write_manifest([self.base_case(max_diff_ratio=0.001, approved_differences=[a1, a2])])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("duplicate_approval_id", [e["code"] for e in data["cases"][0]["errors"]])

    # ---------- 结构/全局/退出码 ----------
    def test_duplicate_case_ids_fail(self):
        png = make_png(8, 8, bytes(solid_rgba(8, 8)))
        self.put("ui-compare/reference/home.png", png)
        self.put("ui-compare/actual/home.png", png)
        self.write_manifest([self.base_case("dup"), self.base_case("dup")])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(data["passed"])
        self.assertIn("duplicate_case_id", [e["code"] for e in data["global_errors"]])

    def test_missing_case_id_fails(self):
        png = make_png(8, 8, bytes(solid_rgba(8, 8)))
        self.put("ui-compare/reference/home.png", png)
        self.put("ui-compare/actual/home.png", png)
        case = self.base_case()
        del case["id"]
        self.write_manifest([case])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("missing_id", [e["code"] for e in data["cases"][0]["errors"]])

    def test_empty_cases_fails(self):
        self.write_manifest([])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(data["passed"])
        self.assertIn("no_cases", [e["code"] for e in data["global_errors"]])

    def test_missing_manifest_exit2(self):
        (self.root / "ui-compare" / "manifest.json").unlink(missing_ok=True)
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(data["fatal_error"]["code"], "manifest_not_found")

    def test_invalid_json_exit2(self):
        self.put("ui-compare/manifest.json", "{not json")
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(data["fatal_error"]["code"], "manifest_invalid_json")

    def test_invalid_manifest_schema_exit2(self):
        self.put("ui-compare/manifest.json", json.dumps({"cases": "oops"}))
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(data["fatal_error"]["code"], "manifest_invalid_schema")

    def test_missing_root_exit2(self):
        proc, data = self.run_cli(root=self.root / "does-not-exist")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(data["fatal_error"]["code"], "root_not_found")

    def test_human_output_contains_chinese_summary(self):
        png = make_png(8, 8, bytes(solid_rgba(8, 8)))
        self.put("ui-compare/reference/home.png", png)
        self.put("ui-compare/actual/home.png", png)
        self.write_manifest([self.base_case()])
        proc, _ = self.run_cli(as_json=False)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("通过", proc.stdout)
        self.assertIn("case-1", proc.stdout)

    def test_declared_diff_ratio_unverifiable_when_image_missing(self):
        self.put("ui-compare/actual/home.png", make_png(8, 8, bytes(solid_rgba(8, 8))))
        self.write_manifest([self.base_case(declared_diff_ratio=0.0)])
        proc, data = self.run_cli()
        self.assertEqual(proc.returncode, 1)
        codes = [e["code"] for e in data["cases"][0]["errors"]]
        self.assertIn("declared_diff_ratio_unverifiable", codes)
        self.assertEqual(data["cases"][0]["status"], "blocked")


if __name__ == "__main__":
    unittest.main(verbosity=2)
