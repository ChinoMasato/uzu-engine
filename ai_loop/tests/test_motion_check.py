"""B-1801: animation quality checks (ai_loop/motion_check.py).

Builds minimal GLBs in-memory (a Root with two feet and one arm) and
pins the four checks:
  * a smooth sinusoidal swing passes clean,
  * (a) a one-frame rotation snap is flagged as a jerk outlier,
  * (c) a clip that does not return to its first pose is flagged at
        the loop seam,
  * (b) a foot sliding horizontally while in contact is measured,
  * (d) a foot dipping below the floor the other foot establishes is
        flagged as penetration.
The real horse GLB is deliberately not referenced (outside the repo);
the gallop defects are reproduced synthetically here.
"""

import json
import math
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))
import motion_check  # noqa: E402

ROOT, FOOT_L, FOOT_R, ARM = 0, 1, 2, 3
FPS = 30


def _rz(angle):
    return (0.0, 0.0, math.sin(angle / 2.0), math.cos(angle / 2.0))


def _pack_accessor(parts, views, accessors, values, gl_type):
    flat = []
    for value in values:
        if isinstance(value, (list, tuple)):
            flat.extend(value)
        else:
            flat.append(value)
    raw = struct.pack("<%df" % len(flat), *flat)
    offset = sum(len(p) for p in parts)
    views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(raw)})
    accessors.append({"bufferView": len(views) - 1, "componentType": 5126,
                      "count": len(values), "type": gl_type})
    parts.append(raw)
    pad = (-len(raw)) % 4
    if pad:
        parts.append(b"\x00" * pad)
    return len(accessors) - 1


def build_glb(channels):
    """channels: list of (node, path, times, values). Returns GLB bytes
    for Root(y=1) with FootL/FootR hanging at world y=0 and an Arm."""
    nodes = [
        {"name": "Root", "translation": [0.0, 1.0, 0.0],
         "children": [FOOT_L, FOOT_R, ARM]},
        {"name": "FootL", "translation": [-0.2, -1.0, 0.0]},
        {"name": "FootR", "translation": [0.2, -1.0, 0.0]},
        {"name": "Arm", "translation": [0.0, 0.3, 0.0]},
    ]
    parts, views, accessors = [], [], []
    samplers, gltf_channels = [], []
    for node, path, times, values in channels:
        input_acc = _pack_accessor(parts, views, accessors,
                                   [(t,) for t in times], "SCALAR")
        gl_type = "VEC4" if path == "rotation" else "VEC3"
        output_acc = _pack_accessor(parts, views, accessors, values, gl_type)
        samplers.append({"input": input_acc, "output": output_acc,
                         "interpolation": "LINEAR"})
        gltf_channels.append({"sampler": len(samplers) - 1,
                              "target": {"node": node, "path": path}})
    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [ROOT]}],
        "nodes": nodes,
        "bufferViews": views,
        "accessors": accessors,
        "buffers": [{"byteLength": sum(len(p) for p in parts)}],
        "animations": [{"name": "clip", "samplers": samplers,
                        "channels": gltf_channels}],
    }
    json_raw = json.dumps(gltf).encode("utf-8")
    json_raw += b" " * ((-len(json_raw)) % 4)
    bin_raw = b"".join(parts)
    bin_raw += b"\x00" * ((-len(bin_raw)) % 4)
    total = 12 + 8 + len(json_raw) + 8 + len(bin_raw)
    out = [struct.pack("<III", 0x46546C67, 2, total),
           struct.pack("<II", len(json_raw), 0x4E4F534A), json_raw,
           struct.pack("<II", len(bin_raw), 0x004E4942), bin_raw]
    return b"".join(out)


class MotionCheckTest(unittest.TestCase):
    def _check(self, channels):
        fd, path = tempfile.mkstemp(suffix=".glb")
        with os.fdopen(fd, "wb") as fh:
            fh.write(build_glb(channels))
        self.addCleanup(os.unlink, path)
        return motion_check.check_glb(path, fps=FPS)

    def test_smooth_swing_passes(self):
        times = [k / FPS for k in range(FPS + 1)]
        values = [_rz(0.5 * math.sin(2 * math.pi * t)) for t in times]
        report = self._check([(ARM, "rotation", times, values)])
        self.assertEqual(report["format"], "uzu-motion-check/1")
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["findings"]["jerk"], [])
        self.assertEqual(report["findings"]["foot_slide"], [])
        self.assertEqual(report["findings"]["penetration"], [])
        self.assertLess(report["findings"]["loop_seam"]["max_rot_diff_deg"],
                        5.0)
        self.assertEqual(report["feet"], ["FootL", "FootR"])

    def test_jerk_snap_detected(self):
        times = [0.0, 14 / FPS, 15 / FPS, 1.0]
        values = [_rz(0.0), _rz(0.0), _rz(1.2), _rz(1.2)]
        report = self._check([(ARM, "rotation", times, values)])
        joints = [f["joint"] for f in report["findings"]["jerk"]]
        self.assertIn("Arm", joints)
        self.assertNotEqual(report["verdict"], "pass")

    def test_loop_seam_detected(self):
        times = [0.0, 1.0]
        values = [_rz(0.0), _rz(0.9)]
        report = self._check([(ARM, "rotation", times, values)])
        seam = report["findings"]["loop_seam"]
        self.assertGreater(seam["max_rot_diff_deg"], 40.0)
        self.assertEqual(seam["worst_joint"], "Arm")
        self.assertEqual(report["verdict"], "fail")

    def test_foot_slide_detected(self):
        times = [0.0, 1.0]
        values = [(-0.2, -1.0, 0.0), (0.4, -1.0, 0.0)]
        report = self._check([(FOOT_L, "translation", times, values)])
        slides = {f["foot"]: f for f in report["findings"]["foot_slide"]}
        self.assertIn("FootL", slides)
        self.assertGreater(slides["FootL"]["slide_m"], 0.3)
        self.assertNotIn("FootR", slides)
        self.assertEqual(report["verdict"], "fail")

    def test_penetration_detected(self):
        times = [0.0, 0.5, 1.0]
        values = [(0.2, -1.0, 0.0), (0.2, -1.08, 0.0), (0.2, -1.0, 0.0)]
        report = self._check([(FOOT_R, "translation", times, values)])
        pens = {f["foot"]: f for f in report["findings"]["penetration"]}
        self.assertIn("FootR", pens)
        self.assertAlmostEqual(pens["FootR"]["max_depth_m"], 0.08, places=3)
        self.assertEqual(report["ground_y"], 0.0)
        self.assertEqual(report["verdict"], "fail")

    def test_cli_writes_report(self):
        times = [k / FPS for k in range(FPS + 1)]
        values = [_rz(0.5 * math.sin(2 * math.pi * t)) for t in times]
        fd, glb_path = tempfile.mkstemp(suffix=".glb")
        with os.fdopen(fd, "wb") as fh:
            fh.write(build_glb([(ARM, "rotation", times, values)]))
        self.addCleanup(os.unlink, glb_path)
        out_path = glb_path + ".json"
        self.addCleanup(lambda: os.path.exists(out_path) and os.unlink(out_path))
        code = motion_check.main([glb_path, "--out", out_path])
        self.assertEqual(code, 0)
        with open(out_path, encoding="utf-8") as fh:
            report = json.load(fh)
        self.assertEqual(report["verdict"], "pass")


if __name__ == "__main__":
    unittest.main()
