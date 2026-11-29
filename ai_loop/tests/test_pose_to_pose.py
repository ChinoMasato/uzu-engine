"""B-1805: pose-to-pose animation builder (ai_loop/pose_to_pose.py).

Pins the pipeline contract:
  * squad interpolation passes exactly through the keyposes,
  * squad keeps angular velocity continuous through a key where
    plain slerp kinks (the B-1801 jerk mechanism),
  * a looping track wraps: sample(period) == sample(0) and the
    motion is continuous across the wrap,
  * the output GLB keeps nodes / meshes / skins / existing clips and
    gains the baked clip, whose keys reproduce the keyposes,
  * unknown bone names are rejected,
  * root_pos writes a translation channel on the skeleton root only
    when present,
  * a bone keyed in only some keyposes still gets its own track.
Synthetic GLBs are built in-memory; the real horse GLB lives outside
the repo and is exercised manually (see the iteration record).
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
import pose_to_pose  # noqa: E402
from pose_to_pose import PoseToPoseError, _BoneTrack  # noqa: E402

HIPS, LEG, FOOT = 0, 1, 2

# Tolerance for angles read back from a GLB: quaternions are stored
# as float32, and the angle's acos amplifies a ~2e-8 component error
# into ~0.025 degrees near a key. In-memory track sampling is exact
# and tested at 1e-4; GLB round-trips get 0.05.
GLB_ANGLE_TOL = 0.05


def _rz(deg):
    a = math.radians(deg) / 2.0
    return (0.0, 0.0, math.sin(a), math.cos(a))


def _angle(a, b):
    return math.degrees(motion_check._q_angle(a, b))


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


def build_glb_bytes():
    """hips -> leg -> foot chain, one skin, one tiny mesh, and an
    existing clip 'Orig' rotating the leg."""
    nodes = [
        {"name": "hips", "translation": [0.0, 1.0, 0.0], "children": [LEG]},
        {"name": "leg", "translation": [0.0, -0.5, 0.0], "children": [FOOT]},
        {"name": "foot", "translation": [0.0, -0.5, 0.0]},
    ]
    parts, views, accessors = [], [], []
    ibm = _pack_accessor(parts, views, accessors,
                         [tuple(1.0 if r == c else 0.0
                                for c in range(4) for r in range(4))] * 3,
                         "MAT4")
    pos = _pack_accessor(parts, views, accessors,
                         [(0.0, 0.0, 0.0), (0.1, 0.0, 0.0), (0.0, 0.1, 0.0)],
                         "VEC3")
    times = _pack_accessor(parts, views, accessors, [(0.0,), (0.5,)], "SCALAR")
    rots = _pack_accessor(parts, views, accessors, [_rz(0), _rz(30)], "VEC4")
    bin_chunk = b"".join(parts)
    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [HIPS]}],
        "nodes": nodes,
        "skins": [{"joints": [HIPS, LEG, FOOT],
                   "inverseBindMatrices": ibm, "skeleton": HIPS}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": pos}}]}],
        "animations": [{
            "name": "Orig",
            "samplers": [{"input": times, "output": rots,
                          "interpolation": "LINEAR"}],
            "channels": [{"sampler": 0,
                          "target": {"node": LEG, "path": "rotation"}}]}],
        "buffers": [{"byteLength": len(bin_chunk)}],
        "bufferViews": views,
        "accessors": accessors,
    }
    json_body = json.dumps(gltf).encode("utf-8")
    json_body += b" " * (-len(json_body) % 4)
    bin_body = bin_chunk + b"\x00" * (-len(bin_chunk) % 4)
    total = 12 + 8 + len(json_body) + 8 + len(bin_body)
    return (struct.pack("<III", 0x46546C67, 2, total)
            + struct.pack("<II", len(json_body), 0x4E4F534A) + json_body
            + struct.pack("<II", len(bin_body), 0x004E4942) + bin_body)


def _write(tmp, name, data, mode="wb"):
    path = os.path.join(tmp, name)
    with open(path, mode) as fh:
        fh.write(data)
    return path


def _keyposes(tmp, spec):
    return _write(tmp, "keyposes.json", json.dumps(spec), "w")


def _slerp_track_sample(keys, frame):
    """Plain per-segment slerp over [(frame, quat)] -- the baseline
    squad must beat on velocity continuity."""
    for i in range(len(keys) - 1):
        f0, q0 = keys[i]
        f1, q1 = keys[i + 1]
        if f0 <= frame <= f1:
            u = (frame - f0) / (f1 - f0) if f1 > f0 else 0.0
            return pose_to_pose._q_slerp(q0, q1, u)
    return keys[-1][1]


def _omega(sample_fn, frame, eps=0.01):
    """Angular speed (deg/frame) at a frame, by finite difference."""
    a = sample_fn(frame - eps)
    b = sample_fn(frame + eps)
    return _angle(a, b) / (2.0 * eps)


class SquadTest(unittest.TestCase):
    def test_passes_through_keys(self):
        keys = [(0, _rz(0)), (10, _rz(70)), (20, _rz(-30)), (30, _rz(45))]
        track = _BoneTrack(keys)
        for frame, quat in keys:
            self.assertLess(_angle(track.sample(frame), quat), 1e-4)

    def test_velocity_continuity_beats_slerp(self):
        # Fast swing then a near stop: slerp's velocity jumps at the
        # middle key; squad's must be much smaller.
        keys = [(0, _rz(0)), (10, _rz(80)), (20, _rz(90))]
        track = _BoneTrack(keys)
        eps = 0.05
        squad_jump = abs(_omega(track.sample, 10 - 2 * eps)
                         - _omega(track.sample, 10 + 2 * eps))
        slerp_jump = abs(_omega(lambda f: _slerp_track_sample(keys, f),
                                10 - 2 * eps)
                         - _omega(lambda f: _slerp_track_sample(keys, f),
                                  10 + 2 * eps))
        self.assertGreater(slerp_jump, 1.0)   # the kink is real
        self.assertLess(squad_jump, 0.5 * slerp_jump)

    def test_loop_wrap_is_continuous(self):
        keys = [(0, _rz(0)), (4, _rz(60)), (8, _rz(-40)), (12, _rz(20))]
        track = _BoneTrack(keys, loop_period=16.0)
        self.assertLess(_angle(track.sample(16.0), track.sample(0.0)), 1e-4)
        self.assertLess(_angle(track.sample(15.99), track.sample(0.01)), 2.0)
        for frame, quat in keys:
            self.assertLess(_angle(track.sample(frame), quat), 1e-4)


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="uzu_p2p_")
        self.src = _write(self.tmp, "src.glb", build_glb_bytes())

    def _run(self, spec, name="New"):
        kp = _keyposes(self.tmp, spec)
        out = os.path.join(self.tmp, "out.glb")
        summary = pose_to_pose.pose_to_pose(self.src, kp, out, name)
        return out, summary

    def test_roundtrip_preserves_source_and_adds_clip(self):
        spec = {"fps": 10, "loop": False, "keyposes": [
            {"frame": 0, "rotations": {"leg": list(_rz(0)),
                                       "foot": list(_rz(10))}},
            {"frame": 10, "rotations": {"leg": list(_rz(50)),
                                        "foot": list(_rz(-20))}},
            {"frame": 20, "rotations": {"leg": list(_rz(20)),
                                        "foot": list(_rz(0))}}]}
        out, summary = self._run(spec)
        src_gltf, _ = motion_check.load_glb(self.src)
        new_gltf, new_bin = motion_check.load_glb(out)
        self.assertEqual(new_gltf["nodes"], src_gltf["nodes"])
        self.assertEqual(new_gltf["meshes"], src_gltf["meshes"])
        self.assertEqual(new_gltf["skins"], src_gltf["skins"])
        self.assertEqual([a["name"] for a in new_gltf["animations"]],
                         ["Orig", "New"])
        self.assertEqual(new_gltf["buffers"][0]["byteLength"], len(new_bin))
        self.assertEqual(summary["existing_clips"], ["Orig"])
        # The baked keys reproduce the keyposes (frame == baked index
        # here because the first key is frame 0 and baking is 1/frame).
        anim = new_gltf["animations"][1]
        leg_chan = next(c for c in anim["channels"]
                        if c["target"] == {"node": LEG, "path": "rotation"})
        values = motion_check.read_accessor(
            new_gltf, new_bin,
            anim["samplers"][leg_chan["sampler"]]["output"])
        self.assertEqual(len(values), 21)
        self.assertLess(_angle(values[0], _rz(0)), GLB_ANGLE_TOL)
        self.assertLess(_angle(values[10], _rz(50)), GLB_ANGLE_TOL)
        self.assertLess(_angle(values[20], _rz(20)), GLB_ANGLE_TOL)
        # And motion_check can sample the new clip end to end.
        clip = motion_check.Clip(out, anim_name="New", fps=10)
        self.assertEqual(clip.frame_count, 21)

    def test_unknown_bone_rejected(self):
        spec = {"fps": 10, "keyposes": [
            {"frame": 0, "rotations": {"wing": list(_rz(0))}},
            {"frame": 10, "rotations": {"wing": list(_rz(10))}}]}
        with self.assertRaises(PoseToPoseError):
            self._run(spec)

    def test_root_pos_channel_only_when_present(self):
        base = [
            {"frame": 0, "rotations": {"leg": list(_rz(0))}},
            {"frame": 10, "rotations": {"leg": list(_rz(40))}}]
        out, summary = self._run({"fps": 10, "keyposes": base})
        gltf, _ = motion_check.load_glb(out)
        paths = [c["target"]["path"] for c in gltf["animations"][1]["channels"]]
        self.assertNotIn("translation", paths)
        self.assertIsNone(summary["root_bone"])

        with_root = [dict(p, root_pos=[0.0, 1.0 + 0.01 * p["frame"], 0.0])
                     for p in base]
        out, summary = self._run({"fps": 10, "keyposes": with_root})
        gltf, _ = motion_check.load_glb(out)
        trans = [c for c in gltf["animations"][1]["channels"]
                 if c["target"]["path"] == "translation"]
        self.assertEqual(len(trans), 1)
        self.assertEqual(trans[0]["target"]["node"], HIPS)
        self.assertEqual(summary["root_bone"], "hips")

    def test_sparse_bone_keys_get_own_track(self):
        spec = {"fps": 10, "keyposes": [
            {"frame": 0, "rotations": {"leg": list(_rz(0)),
                                       "foot": list(_rz(0))}},
            {"frame": 10, "rotations": {"leg": list(_rz(30))}},
            {"frame": 20, "rotations": {"leg": list(_rz(60)),
                                        "foot": list(_rz(90))}}]}
        out, _summary = self._run(spec)
        gltf, bin_chunk = motion_check.load_glb(out)
        anim = gltf["animations"][1]
        foot_chan = next(c for c in anim["channels"]
                         if c["target"] == {"node": FOOT, "path": "rotation"})
        values = motion_check.read_accessor(
            gltf, bin_chunk,
            anim["samplers"][foot_chan["sampler"]]["output"])
        self.assertLess(_angle(values[0], _rz(0)), GLB_ANGLE_TOL)
        self.assertLess(_angle(values[20], _rz(90)), GLB_ANGLE_TOL)
        mid = _angle(values[10], _rz(45))
        self.assertLess(mid, 20.0)  # interpolating, not held at an end

    def test_loop_clip_seam_is_closed(self):
        spec = {"fps": 10, "loop": True, "loop_frames": 16, "keyposes": [
            {"frame": f, "rotations": {"leg": list(_rz(a))}}
            for f, a in ((0, 0), (4, 60), (8, -40), (12, 20))]}
        out, summary = self._run(spec)
        self.assertEqual(summary["baked_keys"], 17)  # cycle + closing key
        clip = motion_check.Clip(out, anim_name="New", fps=10)
        seam, _max_deg = motion_check.check_loop_seam(
            clip, motion_check.target_nodes(clip.gltf, clip))
        self.assertLess(seam["max_rot_diff_deg"], 1.0)


if __name__ == "__main__":
    unittest.main()
