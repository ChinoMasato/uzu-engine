"""B-1802: perceptual visual quality checks (ai_loop/visual_check.py).

Synthesizes PNG frames with a minimal in-test PNG writer and pins:
  * a static sequence passes clean,
  * a patch alternating black/white every frame is flagged as flicker,
  * an --exclude rectangle over that patch suppresses the finding
    (the B-1808 intentional-effects interface),
  * a slow linear brightness drift is NOT flagged as flicker
    (the detrending design),
  * a desaturated copy of a colourful reference scores lower,
  * erasing a bright region reports the missing grid cells,
  * a solid-colour frame warns as too flat.
"""

import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))
import visual_check  # noqa: E402

W, H = 160, 90


def _chunk(ctype, payload):
    return (struct.pack(">I", len(payload)) + ctype + payload
            + struct.pack(">I", zlib.crc32(ctype + payload) & 0xFFFFFFFF))


def write_png(path, width, height, rgb):
    """Minimal RGB PNG writer (filter 0 scanlines)."""
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(rgb[y * width * 3:(y + 1) * width * 3])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(bytes(raw)))
            + _chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(data)


def make_rgb(width, height, fn):
    out = bytearray(width * height * 3)
    for y in range(height):
        for x in range(width):
            i = (y * width + x) * 3
            out[i:i + 3] = bytes(fn(x, y))
    return bytes(out)


def blocky(x, y):
    """Four saturated quadrant blocks over a darker surround."""
    if x < W // 2 and y < H // 2:
        return (230, 40, 40)
    if x >= W // 2 and y < H // 2:
        return (40, 200, 60)
    if x < W // 2:
        return (50, 60, 220)
    return (230, 210, 40)


class VisualCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for name in os.listdir(self.tmp):
            os.unlink(os.path.join(self.tmp, name))
        os.rmdir(self.tmp)

    def _frames(self, images, prefix="f"):
        paths = []
        for i, rgb in enumerate(images):
            path = os.path.join(self.tmp, "%s%02d.png" % (prefix, i))
            write_png(path, W, H, rgb)
            paths.append(path)
        return paths

    def test_static_sequence_passes(self):
        img = make_rgb(W, H, blocky)
        report = visual_check.check_frames(self._frames([img] * 6))
        self.assertEqual(report["verdict"], "pass", json.dumps(report))
        self.assertEqual(report["findings"]["flicker"], [])
        self.assertEqual(report["findings"]["density"], [])

    def test_flicker_detected(self):
        base = make_rgb(W, H, blocky)
        images = []
        for t in range(8):
            patch = (255, 255, 255) if t % 2 else (0, 0, 0)
            frame = bytearray(base)
            for y in range(20, 30):          # flicker cell (3, 2)
                for x in range(30, 40):
                    i = (y * W + x) * 3
                    frame[i:i + 3] = bytes(patch)
            images.append(bytes(frame))
        report = visual_check.check_frames(self._frames(images))
        cells = [f["cell"] for f in report["findings"]["flicker"]]
        self.assertIn([3, 2], cells)
        self.assertEqual(report["verdict"], "fail")

    def test_exclude_rect_suppresses_flicker(self):
        base = make_rgb(W, H, blocky)
        images = []
        for t in range(8):
            patch = (255, 255, 255) if t % 2 else (0, 0, 0)
            frame = bytearray(base)
            for y in range(20, 30):
                for x in range(30, 40):
                    i = (y * W + x) * 3
                    frame[i:i + 3] = bytes(patch)
            images.append(bytes(frame))
        excludes = [{"x": 3 / 16, "y": 2 / 9, "w": 1 / 16, "h": 1 / 9}]
        report = visual_check.check_frames(self._frames(images),
                                           excludes=excludes)
        self.assertEqual(report["findings"]["flicker"], [])
        self.assertEqual(report["verdict"], "pass")

    def test_slow_drift_is_not_flicker(self):
        images = []
        for t in range(8):
            boost = 6 * t
            images.append(make_rgb(
                W, H, lambda x, y, b=boost: (40 + b + (x % 32),
                                             60 + b, 80 + b)))
        report = visual_check.check_frames(self._frames(images))
        self.assertEqual(report["findings"]["flicker"], [])

    def test_reference_self_similarity_is_one(self):
        img = make_rgb(W, H, blocky)
        paths = self._frames([img])
        report = visual_check.check_frames(paths, reference=paths[0])
        self.assertEqual(report["summary"]["similarity"], 1.0)
        self.assertEqual(report["summary"]["missing_cells"], 0)

    def test_reference_desaturation_lowers_similarity(self):
        def gray_of(fn):
            def wrapped(x, y):
                r, g, b = fn(x, y)
                lum = int(0.299 * r + 0.587 * g + 0.114 * b)
                return (lum, lum, lum)
            return wrapped
        ref_path = self._frames([make_rgb(W, H, blocky)], "ref")[0]
        cand = self._frames([make_rgb(W, H, gray_of(blocky))], "cand")
        report = visual_check.check_frames(cand, reference=ref_path)
        ref = report["findings"]["reference"]
        self.assertLess(ref["similarity"], 0.90)
        self.assertLess(ref["color_similarity"], ref["grid_similarity"])

    def test_reference_missing_region_cells(self):
        def with_block(x, y):
            if x < W // 2 and y < H // 2:
                return (240, 240, 240)
            return (30, 30, 30)
        ref_path = self._frames(
            [make_rgb(W, H, with_block)], "ref")[0]
        erased = make_rgb(W, H, lambda x, y: (30, 30, 30))
        report = visual_check.check_frames(self._frames([erased]),
                                           reference=ref_path)
        ref = report["findings"]["reference"]
        self.assertGreater(ref["missing_cell_count"], 100)
        self.assertTrue(any(c["cell"][0] < 16 and c["cell"][1] < 9
                            for c in ref["missing_cells"]))
        self.assertLess(ref["similarity"], 0.90)

    def test_flat_image_warns(self):
        img = make_rgb(W, H, lambda x, y: (128, 128, 128))
        report = visual_check.check_frames(self._frames([img] * 3))
        kinds = [f["kind"] for f in report["findings"]["density"]]
        self.assertIn("too_flat", kinds)
        self.assertEqual(report["verdict"], "warn")

    def test_cli_writes_report(self):
        img = make_rgb(W, H, blocky)
        paths = self._frames([img] * 4)
        out_path = os.path.join(self.tmp, "report.json")
        code = visual_check.main([paths[0], "--out", out_path])
        self.assertEqual(code, 0)
        with open(out_path, encoding="utf-8") as fh:
            report = json.load(fh)
        self.assertEqual(report["format"], "uzu-visual-check/1")
        self.assertEqual(report["verdict"], "pass")


if __name__ == "__main__":
    unittest.main()
