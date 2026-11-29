"""B-1806: camera-work checks (ai_loop/camera_check.py).

Synthesizes trajectory JSON in-test and pins:
  * a static, well-framed camera passes clean,
  * a smooth constant-rate pan passes (no rotation / shake flags),
  * a target leaving the frustum yields the exact lost interval,
  * a camera path through an AABB is flagged as penetration,
  * a collider between camera and target is flagged as occlusion,
  * a fast spin is flagged as excessive rotation (fail),
  * a per-frame yaw jitter is flagged as shake (warn),
  * a CLI run writes the report JSON via --out.
"""

import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))
import camera_check  # noqa: E402


def look_frame(cam, target, radius=0.5):
    """A frame at cam looking straight at target."""
    f = [target[k] - cam[k] for k in range(3)]
    n = math.sqrt(sum(v * v for v in f))
    fwd = [v / n for v in f]
    return {"camera_pos": list(cam), "camera_forward": fwd,
            "target_pos": list(target), "target_radius": radius}


def orbit_frame(angle_deg, radius=8.0, target=(0.0, 1.0, 0.0)):
    """A frame on a horizontal orbit around the target, looking at it."""
    a = math.radians(angle_deg)
    cam = (target[0] + radius * math.sin(a), target[1] + 1.5,
           target[2] + radius * math.cos(a))
    return look_frame(cam, target)


def write_traj(frames, colliders=None, fps=60.0, fov_deg=60.0,
               aspect=16.0 / 9.0):
    data = {"fps": fps, "fov_deg": fov_deg, "aspect": aspect,
            "frames": frames}
    if colliders is not None:
        data["colliders"] = colliders
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    return path


def run(frames, **kw):
    path = write_traj(frames, **kw)
    try:
        return camera_check.check_file(path)
    finally:
        os.unlink(path)


class TestCameraCheck(unittest.TestCase):

    def test_static_camera_passes(self):
        frames = [look_frame((0.0, 2.0, 8.0), (0.0, 1.0, 0.0))
                  for _ in range(60)]
        report = run(frames)
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["summary"]["lost_frames"], 0)
        self.assertEqual(report["summary"]["max_ang_vel_deg_s"], 0.0)
        occ = report["summary"]["min_occupancy"]
        self.assertGreaterEqual(occ, camera_check.OCCUPANCY_MIN)
        self.assertLessEqual(occ, camera_check.OCCUPANCY_MAX)

    def test_smooth_pan_passes(self):
        # 0.5 deg per frame at 60 fps = a steady 30 deg/s pan.
        frames = [orbit_frame(i * 0.5) for i in range(60)]
        report = run(frames)
        self.assertEqual(report["verdict"], "pass")
        self.assertAlmostEqual(report["summary"]["max_ang_vel_deg_s"],
                               30.0, delta=1.0)
        self.assertEqual(report["summary"]["yaw_reversals"], 0)

    def test_target_lost_interval(self):
        frames = []
        for i in range(60):
            if 20 <= i < 30:
                # Target swings behind the camera for 10 frames.
                frames.append({"camera_pos": [0.0, 2.0, 8.0],
                               "camera_forward": [0.0, 0.0, -1.0],
                               "target_pos": [0.0, 1.0, 20.0],
                               "target_radius": 0.5})
            else:
                frames.append(look_frame((0.0, 2.0, 8.0), (0.0, 1.0, 0.0)))
        report = run(frames)
        lost = report["findings"]["target_lost"]
        self.assertEqual(len(lost), 1)
        self.assertEqual(lost[0]["start_frame"], 20)
        self.assertEqual(lost[0]["end_frame"], 29)
        self.assertEqual(lost[0]["frame_count"], 10)
        self.assertEqual(report["summary"]["lost_frames"], 10)
        self.assertNotEqual(report["verdict"], "pass")

    def test_penetration_detected(self):
        # Camera dolly along +x straight through a wall box at x=0.
        frames = [look_frame((-5.0 + 0.2 * i, 1.5, 0.0), (10.0, 1.5, 0.0))
                  for i in range(51)]
        wall = [{"aabb": [0.0, 1.5, 0.0, 1.0, 3.0, 3.0]}]
        report = run(frames, colliders=wall)
        pen = report["findings"]["penetration"]
        self.assertEqual(len(pen), 1)
        self.assertEqual(pen[0]["collider"], 0)
        # Box spans x in [-0.5, 0.5], grown by 0.3 -> [-0.8, 0.8];
        # camera x = -5 + 0.2 i is inside for i in 21..28 (at i=29,
        # x = 0.8000...07 in float, just past the grown face).
        self.assertEqual(pen[0]["frames"], [[21, 28]])
        self.assertEqual(report["verdict"], "fail")

    def test_occlusion_detected(self):
        frames = [look_frame((0.0, 1.5, 8.0), (0.0, 1.5, 0.0))
                  for _ in range(30)]
        blocker = [{"aabb": [0.0, 1.5, 4.0, 2.0, 3.0, 1.0]}]
        report = run(frames, colliders=blocker)
        occ = report["findings"]["occlusion"]
        self.assertEqual(len(occ), 1)
        self.assertEqual(occ[0]["frame_count"], 30)
        self.assertEqual(report["summary"]["penetration_frames"], 0)
        self.assertEqual(report["verdict"], "warn")

    def test_fast_spin_flagged(self):
        # 10 deg per frame at 60 fps = 600 deg/s: a whip pan.
        frames = [orbit_frame(i * 10.0) for i in range(36)]
        report = run(frames)
        rot = report["findings"]["rotation"]
        self.assertEqual(len(rot), 1)
        self.assertEqual(rot[0]["level"], "fail")
        self.assertGreater(report["summary"]["max_ang_vel_deg_s"], 360.0)
        self.assertEqual(report["verdict"], "fail")

    def test_jitter_flagged_as_shake(self):
        # Forward yaw oscillates +-0.5 deg every frame: 60 deg/s steps
        # reversing every frame -- judder, not a spin.
        frames = []
        for i in range(60):
            a = math.radians(0.5 if i % 2 == 0 else -0.5)
            fwd = [math.sin(a), 0.0, -math.cos(a)]
            frames.append({"camera_pos": [0.0, 2.0, 8.0],
                           "camera_forward": fwd,
                           "target_pos": [0.0, 1.0, 0.0],
                           "target_radius": 0.5})
        report = run(frames)
        shake = report["findings"]["shake"]
        self.assertEqual(len(shake), 1)
        self.assertEqual(shake[0]["axis"], "yaw")
        self.assertGreaterEqual(shake[0]["reversals"],
                                camera_check.SHAKE_MIN_REVERSALS)
        self.assertEqual(report["findings"]["rotation"], [])
        self.assertEqual(report["verdict"], "warn")

    def test_cli_out_writes_report(self):
        frames = [look_frame((0.0, 2.0, 8.0), (0.0, 1.0, 0.0))
                  for _ in range(10)]
        path = write_traj(frames)
        out = path + ".report"
        try:
            code = camera_check.main([path, "--out", out])
            self.assertEqual(code, 0)
            with open(out, encoding="utf-8") as fh:
                report = json.load(fh)
            self.assertEqual(report["format"], "uzu-camera-check/1")
            self.assertEqual(report["verdict"], "pass")
        finally:
            os.unlink(path)
            if os.path.exists(out):
                os.unlink(out)


if __name__ == "__main__":
    unittest.main()
