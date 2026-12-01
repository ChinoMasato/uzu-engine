"""Unit tests for the pixel-art uniformity check (B-1212).

A clean nearest-neighbour upscale must pass; the two ways pixel
art actually breaks -- filtering blur inside the scaled blocks
and a fractional (non-integer) scale -- must each be caught by
their own item.
"""

import json
import os
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pixel_check  # noqa: E402


def _chunk(ctype, payload):
    return (struct.pack(">I", len(payload)) + ctype + payload
            + struct.pack(">I", zlib.crc32(ctype + payload) & 0xFFFFFFFF))


def write_png(path, width, height, rgb):
    raw = b""
    for y in range(height):
        raw += b"\x00" + bytes(rgb[y * width * 3:(y + 1) * width * 3])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    data = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(data)


BASE_W, BASE_H = 8, 4
COLOURS = [(220, 60, 50), (60, 200, 90), (70, 90, 220),
           (240, 220, 90)]


def base_pixels():
    px = []
    for y in range(BASE_H):
        for x in range(BASE_W):
            px.append(COLOURS[(x // 2 + y) % len(COLOURS)])
    return px


def upscale(px, kw, kh, blur=False):
    """kw/kh: output size multipliers as (num, den) rationals is
    overkill; tests use integer k for upscale and a wider canvas
    for the fractional case."""
    out_w, out_h = BASE_W * kw, BASE_H * kw
    out = []
    for y in range(out_h):
        for x in range(out_w):
            sx, sy = x // kw, y // kw
            c = px[sy * BASE_W + sx]
            if blur and 0 < sx < BASE_W - 1:
                left = px[sy * BASE_W + sx - 1]
                frac = (x % kw) / kw
                if frac:
                    c = tuple(int(a + (b - a) * frac)
                              for a, b in zip(left, c))
            out.append(c)
    return out_w, out_h, out


class PixelCheckTest(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp(prefix="uzu_pixel_check_")

    def spec(self, name, w, h, px, base=(BASE_W, BASE_H), crop=None):
        path = os.path.join(self.work, name)
        flat = bytearray()
        for c in px:
            flat += bytes(c)
        write_png(path, w, h, bytes(flat))
        spec = {"image": path, "base": list(base)}
        if crop:
            spec["crop"] = crop
        return spec

    def test_clean_integer_upscale_passes(self):
        w, h, px = upscale(base_pixels(), 3, 3)
        report = pixel_check.check_spec(self.spec("clean.png", w, h, px))
        self.assertEqual(report["verdict"], "pass", report)
        self.assertEqual(
            report["checks"]["block_uniformity"]["score"], 1.0)

    def test_blur_is_detected(self):
        w, h, px = upscale(base_pixels(), 3, 3, blur=True)
        report = pixel_check.check_spec(self.spec("blur.png", w, h, px))
        self.assertEqual(
            report["checks"]["block_uniformity"]["level"], "fail")
        self.assertEqual(report["verdict"], "fail")

    def test_fractional_scale_is_detected(self):
        # A 672-wide frame against a 160 base is the sample's
        # pre-preset state in miniature: 8 -> 10 px is 1.25x.
        w, h, px = upscale(base_pixels(), 3, 3)
        report = pixel_check.check_spec(
            self.spec("frac.png", w, h, px, base=(10, 5)))
        self.assertEqual(
            report["checks"]["integer_scale"]["level"], "fail")
        self.assertEqual(
            report["checks"]["block_uniformity"]["level"], "not_run")

    def test_crop_excludes_letterbox(self):
        w, h, px = upscale(base_pixels(), 2, 2)
        # Pad with 4 black rows top and bottom (letterbox).
        full_w, full_h = w, h + 8
        full = [(0, 0, 0)] * (full_w * 4) + px + [(0, 0, 0)] * (full_w * 4)
        report = pixel_check.check_spec(self.spec(
            "boxed.png", full_w, full_h, full,
            crop=[0, 4, w, h]))
        self.assertEqual(report["verdict"], "pass", report)

    def test_load_spec_rejects_garbage(self):
        path = os.path.join(self.work, "bad.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"image": "x.png"}))
        with self.assertRaises(pixel_check.PixelCheckError):
            pixel_check.load_spec(path)


if __name__ == "__main__":
    unittest.main()
