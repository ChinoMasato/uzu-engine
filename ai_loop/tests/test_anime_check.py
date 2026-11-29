"""Unit tests for the retro-anime look check (B-1905).

The broken-sample cases are the point: each deliberate break
(a smooth-gradient cel, a shadow-casting cel, smooth 60fps
motion under a stepped declaration, light-tracking paint,
wobble advancing while still) must be caught by its own item,
and the healthy sample must pass everything it measures.
PNGs are written with the same minimal encoder the composition
tests use (the check itself only decodes, via visual_check).
"""

import json
import os
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import anime_check  # noqa: E402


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


def toon_image(width=60, height=40):
    """Three flat luminance bands: the cel look."""
    rgb = bytearray()
    for y in range(height):
        for x in range(width):
            if x < width // 3:
                rgb += bytes((70, 60, 90))
            elif x < 2 * width // 3:
                rgb += bytes((150, 140, 120))
            else:
                rgb += bytes((235, 225, 200))
    return bytes(rgb)


def gradient_image(width=60, height=40):
    """A smooth horizontal ramp: the broken cel."""
    rgb = bytearray()
    for y in range(height):
        for x in range(width):
            v = int(30 + 200 * x / max(1, width - 1))
            rgb += bytes((v, v - 5 if v >= 5 else 0, v))
    return bytes(rgb)


def shifted_toon_image(width=60, height=40):
    """The same three bands, shifted: paint under a moved camera
    keeps its palette."""
    rgb = bytearray()
    for y in range(height):
        for x in range(width):
            xx = (x + 7) % width
            if xx < width // 3:
                rgb += bytes((70, 60, 90))
            elif xx < 2 * width // 3:
                rgb += bytes((150, 140, 120))
            else:
                rgb += bytes((235, 225, 200))
    return bytes(rgb)


class AnimeCheckTest(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp(prefix="uzu_anime_check_")
        self.toon = os.path.join(self.work, "toon.png")
        self.toon2 = os.path.join(self.work, "toon2.png")
        self.grad = os.path.join(self.work, "grad.png")
        write_png(self.toon, 60, 40, toon_image())
        write_png(self.toon2, 60, 40, shifted_toon_image())
        write_png(self.grad, 60, 40, gradient_image())

    def healthy_state(self):
        return {"cel_cast_shadow": False,
                "stepped": {"measured_fps": 24.0, "declared_fps": 24},
                "wobble": {"phase": [0, 1, 1, 2, 2],
                           "moved": [True, True, False, True, False]}}

    def test_healthy_sample_passes(self):
        spec = {"frames": [self.toon, self.toon2],
                "cel_region": [0.0, 0.0, 1.0, 1.0],
                "paint_region": [0.0, 0.0, 1.0, 1.0],
                "camera_moved": True,
                "state": self.healthy_state()}
        report = anime_check.check_spec(spec)
        self.assertEqual(report["format"], "uzu-anime-check/1")
        self.assertEqual(report["verdict"], "pass", report)
        for name, item in report["checks"].items():
            self.assertEqual(item["level"], "pass", (name, item))

    def test_gradient_cel_is_detected(self):
        spec = {"frames": [self.grad],
                "cel_region": [0.0, 0.0, 1.0, 1.0],
                "state": self.healthy_state()}
        report = anime_check.check_spec(spec)
        self.assertEqual(
            report["checks"]["shading_quantization"]["level"], "fail")
        self.assertEqual(report["verdict"], "fail")

    def test_shadow_casting_cel_is_detected(self):
        state = self.healthy_state()
        state["cel_cast_shadow"] = True
        spec = {"frames": [self.toon],
                "cel_region": [0.0, 0.0, 1.0, 1.0], "state": state}
        report = anime_check.check_spec(spec)
        self.assertEqual(report["checks"]["cel_shadow"]["level"], "fail")

    def test_smooth_motion_under_stepped_declaration_is_detected(self):
        state = self.healthy_state()
        state["stepped"] = {"measured_fps": 60.0, "declared_fps": 24}
        spec = {"frames": [self.toon],
                "cel_region": [0.0, 0.0, 1.0, 1.0], "state": state}
        report = anime_check.check_spec(spec)
        self.assertEqual(
            report["checks"]["stepped_motion"]["level"], "fail")

    def test_light_tracking_paint_is_detected(self):
        # The paint region's palette itself changes between frames
        # (toon -> gradient): lighting is not fixed.
        spec = {"frames": [self.toon, self.grad],
                "paint_region": [0.0, 0.0, 1.0, 1.0],
                "camera_moved": True,
                "state": self.healthy_state()}
        report = anime_check.check_spec(spec)
        self.assertEqual(report["checks"]["paint_fixed"]["level"], "fail")

    def test_wobble_advancing_while_still_is_detected(self):
        state = self.healthy_state()
        state["wobble"] = {"phase": [0, 1, 2, 3],
                           "moved": [True, False, False, False]}
        spec = {"frames": [self.toon],
                "cel_region": [0.0, 0.0, 1.0, 1.0], "state": state}
        report = anime_check.check_spec(spec)
        self.assertEqual(report["checks"]["wobble"]["level"], "fail")

    def test_missing_inputs_are_not_run_not_failed(self):
        report = anime_check.check_spec({"frames": [self.toon]})
        self.assertEqual(report["summary"]["measured"], 0)
        self.assertEqual(report["verdict"], "warn")
        for item in report["checks"].values():
            self.assertEqual(item["level"], "not_run")

    def test_load_spec_rejects_garbage(self):
        path = os.path.join(self.work, "bad.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"frames": []}))
        with self.assertRaises(anime_check.AnimeCheckError):
            anime_check.load_spec(path)


if __name__ == "__main__":
    unittest.main()
