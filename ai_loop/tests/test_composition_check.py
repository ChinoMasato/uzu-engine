"""B-1809: camera composition checks (ai_loop/composition_check.py).

Synthesizes PNGs with the same minimal in-test PNG writer as
test_visual_check.py (pure standard library) and pins:
  * a well-composed frame (subject on a thirds point, sane occupancy
    and headroom, bright subject on a dark ground) passes,
  * a subject clipped by the frame edge is caught by edge_cut
    (touching = warn, overflowing = fail),
  * a tiny subject is penalized by occupancy,
  * the frame centre scores worse on thirds than a thirds point,
  * roll_deg = 10 fails tilt, and a missing roll_deg is "unknown"
    and stays out of the verdict,
  * a subject at the background luminance is penalized by separation,
  * lookroom rewards facing the open side of the frame,
  * the CLI --out writes the report JSON.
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
import composition_check  # noqa: E402

W, H = 320, 180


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


def scene_with_block(bbox, bg=(40, 45, 70), fg=(170, 160, 120)):
    """Dark ground with one bright block exactly inside bbox
    (normalized coordinates)."""
    x0, y0 = int(bbox[0] * W), int(bbox[1] * H)
    x1, y1 = int((bbox[0] + bbox[2]) * W), int((bbox[1] + bbox[3]) * H)

    def fn(x, y):
        if x0 <= x < x1 and y0 <= y < y1:
            return fg
        return bg
    return make_rgb(W, H, fn)


# Subject centred on the (1/3, 1/3) power point: bbox top at 0.108
# (headroom inside the ideal band), area 0.25 * 0.45 = 0.1125.
GOOD_BBOX = [1.0 / 3.0 - 0.125, 1.0 / 3.0 - 0.225, 0.25, 0.45]
GOOD_CENTER = [1.0 / 3.0, 1.0 / 3.0]


class CompositionCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for name in os.listdir(self.tmp):
            os.unlink(os.path.join(self.tmp, name))
        os.rmdir(self.tmp)

    def _run(self, rgb, bbox, center=None, **extra):
        path = os.path.join(self.tmp, "frame.png")
        write_png(path, W, H, rgb)
        spec = {"image": path,
                "subject": {"bbox": bbox,
                            "center": center or [bbox[0] + bbox[2] / 2.0,
                                                 bbox[1] + bbox[3] / 2.0]}}
        spec.update(extra)
        return composition_check.check_spec(
            composition_check.load_spec(self._write_spec(spec)))

    def _write_spec(self, spec):
        path = os.path.join(self.tmp, "spec.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(spec, fh)
        return path

    def test_good_composition_passes(self):
        report = self._run(scene_with_block(GOOD_BBOX), GOOD_BBOX,
                           center=GOOD_CENTER, roll_deg=0.0)
        self.assertEqual(report["format"], "uzu-composition-check/1")
        for name in ("thirds", "occupancy", "headroom", "tilt",
                     "edge_cut", "separation"):
            self.assertEqual(report["checks"][name]["level"], "pass",
                             "%s: %s" % (name, report["checks"][name]))
        self.assertEqual(report["verdict"], "pass")

    def test_edge_cut_detected(self):
        touching = [0.75, 0.3, 0.25, 0.4]     # right margin exactly 0
        report = self._run(scene_with_block(touching), touching)
        self.assertEqual(report["checks"]["edge_cut"]["level"], "warn")
        overflowing = [0.8, 0.3, 0.3, 0.4]    # right margin -0.1
        report = self._run(scene_with_block(overflowing), overflowing)
        self.assertEqual(report["checks"]["edge_cut"]["level"], "fail")
        self.assertEqual(report["checks"]["edge_cut"]["score"], 0.0)

    def test_tiny_subject_occupancy_penalized(self):
        tiny = [0.45, 0.45, 0.045, 0.045]     # area ~0.002
        report = self._run(scene_with_block(tiny), tiny)
        occ = report["checks"]["occupancy"]
        self.assertLess(occ["score"], 0.4)
        self.assertEqual(occ["level"], "fail")

    def test_center_composition_is_a_valid_pattern(self):
        # Calibration 2026-11-30 (B-1807 frame validation): a
        # deliberately centred subject is a classical pattern of its
        # own and passes; the previous thirds-only doctrine failed
        # every cine template, all of which declare u = 0.5 exactly.
        rgb = scene_with_block(GOOD_BBOX)
        on_point = self._run(rgb, GOOD_BBOX, center=GOOD_CENTER)
        centred = self._run(rgb, GOOD_BBOX, center=[0.5, 0.5])
        self.assertGreaterEqual(on_point["checks"]["thirds"]["score"],
                                centred["checks"]["thirds"]["score"])
        self.assertEqual(centred["checks"]["thirds"]["level"], "pass")
        self.assertEqual(
            centred["checks"]["thirds"]["nearest"]["kind"], "center")

    def test_sloppy_position_still_scores_low(self):
        # Neither on a thirds line nor centred: still penalised.
        rgb = scene_with_block(GOOD_BBOX)
        sloppy = self._run(rgb, GOOD_BBOX, center=[0.42, 0.5])
        self.assertNotEqual(sloppy["checks"]["thirds"]["level"], "pass")

    def test_roll_fail_and_unknown(self):
        rgb = scene_with_block(GOOD_BBOX)
        tilted = self._run(rgb, GOOD_BBOX, center=GOOD_CENTER,
                           roll_deg=10.0)
        self.assertEqual(tilted["checks"]["tilt"]["level"], "fail")
        self.assertEqual(tilted["verdict"], "fail")
        level = self._run(rgb, GOOD_BBOX, center=GOOD_CENTER,
                          roll_deg=3.0)
        self.assertEqual(level["checks"]["tilt"]["level"], "warn")
        no_roll = self._run(rgb, GOOD_BBOX, center=GOOD_CENTER)
        self.assertEqual(no_roll["checks"]["tilt"]["level"], "unknown")
        self.assertIsNone(no_roll["checks"]["tilt"]["score"])
        self.assertEqual(no_roll["verdict"], "pass")

    def test_no_separation_penalized(self):
        flat = make_rgb(W, H, lambda x, y: (120, 120, 120))
        report = self._run(flat, GOOD_BBOX, center=GOOD_CENTER)
        sep = report["checks"]["separation"]
        self.assertEqual(sep["score"], 0.0)
        self.assertEqual(sep["level"], "fail")
        self.assertEqual(sep["diff"], 0.0)

    def test_lookroom_rewards_facing_open_side(self):
        rgb = scene_with_block([0.25, 0.3, 0.2, 0.4])
        bbox = [0.25, 0.3, 0.2, 0.4]
        facing_open = self._run(rgb, bbox, look_dir=[1, 0])
        facing_wall = self._run(rgb, bbox, look_dir=[-1, 0])
        self.assertGreater(
            facing_open["checks"]["headroom"]["look"]["score"],
            facing_wall["checks"]["headroom"]["look"]["score"])

    def test_cli_out_writes_report(self):
        path = os.path.join(self.tmp, "frame.png")
        write_png(path, W, H, scene_with_block(GOOD_BBOX))
        spec_path = self._write_spec(
            {"image": path,
             "subject": {"bbox": GOOD_BBOX, "center": GOOD_CENTER},
             "roll_deg": 0.0})
        out_path = os.path.join(self.tmp, "report.json")
        code = composition_check.main([spec_path, "--out", out_path])
        self.assertEqual(code, 0)
        with open(out_path, "r", encoding="utf-8") as fh:
            report = json.load(fh)
        self.assertEqual(report["format"], "uzu-composition-check/1")
        self.assertEqual(report["verdict"], "pass")
        self.assertIn("thirds", report["checks"])


if __name__ == "__main__":
    unittest.main()
