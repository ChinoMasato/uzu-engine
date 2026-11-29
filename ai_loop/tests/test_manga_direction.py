"""Tests for ai_loop/manga_direction.py (BACKLOG B-1808)."""

import binascii
import io
import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import manga_direction  # noqa: E402
import visual_check  # noqa: E402


def _seq(events, fps=60):
    return {"format": manga_direction.SPEC_FORMAT, "fps": fps,
            "events": events}


class CatalogTest(unittest.TestCase):
    def test_catalog_shape(self):
        for eid, effect in manga_direction.EFFECTS.items():
            self.assertIn("duration_frames", effect["params"], eid)
            self.assertIn(effect["disturbance"]["kind"],
                          ("flash", "flicker", "shake", "none"), eid)
            # every declared default must resolve cleanly
            manga_direction.resolve_params(eid, {})

    def test_required_effects_present(self):
        for eid in ("speed-lines", "impact-frame", "panel-transition",
                    "effect-lines", "onomatopoeia"):
            self.assertIn(eid, manga_direction.EFFECTS)


class ValidateTest(unittest.TestCase):
    def test_unknown_effect_and_param_range(self):
        with self.assertRaises(manga_direction.MangaError):
            manga_direction.validate_sequence(
                _seq([{"effect": "nope", "start_frame": 0}]))
        with self.assertRaises(manga_direction.MangaError):
            manga_direction.validate_sequence(_seq([
                {"effect": "speed-lines", "start_frame": 0,
                 "params": {"density": 2.0}}]))
        with self.assertRaises(manga_direction.MangaError):
            manga_direction.validate_sequence(_seq([
                {"effect": "speed-lines", "start_frame": -1}]))

    def test_fullscreen_overlap_warns_not_errors(self):
        _events, warnings = manga_direction.validate_sequence(_seq([
            {"effect": "impact-frame", "start_frame": 0,
             "params": {"duration_frames": 6}},
            {"effect": "panel-transition", "start_frame": 3}]))
        self.assertEqual(len(warnings), 1)


class PlanTest(unittest.TestCase):
    def test_plan_expands_frames_phases_and_hitstop(self):
        plan = manga_direction.build_plan(_seq([
            {"effect": "impact-frame", "start_frame": 10,
             "params": {"duration_frames": 3, "hitstop_frames": 4}}]))
        frames = [f["frame"] for f in plan["frames"]]
        self.assertEqual(frames, [10, 11, 12])
        phases = [f["effects"][0]["phase"] for f in plan["frames"]]
        self.assertEqual(phases, [round(1 / 3, 4), round(2 / 3, 4), 1.0])
        self.assertEqual(plan["hitstop_frames"], [10, 11, 12, 13])

    def test_exclude_rects_from_disturbances(self):
        seq = _seq([
            {"effect": "impact-frame", "start_frame": 0},
            {"effect": "speed-lines", "start_frame": 5,
             "params": {"region": [0.1, 0.1, 0.5, 0.5]}},
            {"effect": "onomatopoeia", "start_frame": 8},
            {"effect": "screen-shake", "start_frame": 9}])
        rects = manga_direction.exclude_rects(seq)
        # flash -> full frame; speed-lines -> its region;
        # onomatopoeia (none) and shake declare no rectangle
        self.assertEqual(rects, [{"x": 0.0, "y": 0.0, "w": 1.0,
                                  "h": 1.0},
                                 {"x": 0.1, "y": 0.1, "w": 0.5,
                                  "h": 0.5}])


def _png_bytes(width, height, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", binascii.crc32(tag + data)
                              & 0xFFFFFFFF))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b""
    row = bytes(rgb) * width
    for _y in range(height):
        raw += b"\x00" + row
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


class HandshakeTest(unittest.TestCase):
    """The B-1808 handshake: a declared flash must stop reading as
    flicker to visual-check, via the sequence's exclude rectangles."""

    def test_flash_detected_without_excludes_clean_with(self):
        tmp = tempfile.mkdtemp(prefix="uzu_manga_")
        paths = []
        for i in range(8):
            rgb = (255, 255, 255) if i % 2 == 0 else (0, 0, 0)
            path = os.path.join(tmp, "f%02d.png" % i)
            with open(path, "wb") as fh:
                fh.write(_png_bytes(64, 36, rgb))
            paths.append(path)
        bare = visual_check.check_frames(paths)
        self.assertGreater(bare["summary"]["flicker_cells"], 0)
        seq = _seq([{"effect": "impact-frame", "start_frame": 0,
                     "params": {"duration_frames": 2}}])
        excluded = visual_check.check_frames(
            paths, excludes=manga_direction.exclude_rects(seq))
        self.assertEqual(excluded["summary"]["flicker_cells"], 0)


class CliTest(unittest.TestCase):
    def test_list_and_plan_cli(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = manga_direction.main(["list"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertIn("impact-frame",
                      [e["id"] for e in data["effects"]])
        tmp = tempfile.mkdtemp(prefix="uzu_manga_cli_")
        seq_path = os.path.join(tmp, "seq.json")
        with open(seq_path, "w", encoding="utf-8") as fh:
            json.dump(_seq([{"effect": "speed-lines",
                             "start_frame": 0}]), fh)
        exclude_path = os.path.join(tmp, "rects.json")
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = manga_direction.main(
                ["plan", seq_path, "--exclude-out", exclude_path])
        self.assertEqual(code, 0)
        with open(exclude_path, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), [{"x": 0.0, "y": 0.0,
                                              "w": 1.0, "h": 1.0}])
        # and visual_check's own loader accepts the file as-is
        loaded = visual_check.load_excludes(exclude_path)
        self.assertEqual(len(loaded), 1)


if __name__ == "__main__":
    unittest.main()
