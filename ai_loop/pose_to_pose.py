#!/usr/bin/env python3
"""Pose-to-pose animation builder (BACKLOG B-1805).

Turns a list of keyposes (joint rotations as quaternions, plus an
optional root position) into a baked animation clip appended to the
source GLB, standard library only -- no Blender, no engine:

  keyposes JSON --+--> per-bone squad (Catmull-Rom tangents on S^3)
                  |    for rotations, Catmull-Rom / Hermite for the
  rigged GLB -----+    root position, sampled once per frame
                  +--> new clip appended to a copy of the GLB
                       (mesh, skin and existing clips untouched)

Why squad and not slerp: plain slerp between keyposes is only C0 in
angular velocity -- the velocity *direction* kinks at every key, and
that kink is exactly the jerk spike B-1801's motion-check flags. The
animation-principles skill also bans linear-style interpolation for
character motion. Squad (spherical quadrangle interpolation) with
Catmull-Rom inner control points makes the angular velocity
continuous through the keys (C1), so easing emerges from the pose
spacing itself instead of a per-segment ease curve that would stop
the motion at every key. The root position uses the matching
Catmull-Rom spline (Hermite form, finite-difference tangents), so
translation has the same velocity continuity.

The output clip is baked: one key per frame at the keypose fps,
interpolation LINEAR (the curve lives in the baked values, as with
any DCC bake). Loop keyposes wrap: the segment from the last key
back to the first is interpolated too, with the cycle length taken
from "loop_frames" when given (else the wrap segment lasts as long
as the first segment), and the baked loop clip ends with a closing
key that repeats the first pose at t = period.

Keyposes JSON (uzu-pose-to-pose/1 input):

  {"fps": 24, "loop": true, "loop_frames": 16,
   "keyposes": [{"frame": 0,
                 "rotations": {"hips": [x, y, z, w], ...},
                 "root_pos": [x, y, z]},      <- optional, per key
                ...]}

Bone names are GLB node names. A bone missing from a keypose simply
has no key there (its own key list is interpolated); a bone missing
from every keypose keeps its rest pose. "root_pos" drives the
translation of the skeleton root joint (the joint with no joint
ancestor); keys without it are skipped in that bone's list too.
"""

import argparse
import copy
import json
import math
import os
import struct
import sys

FORMAT = "uzu-pose-to-pose/1"


class PoseToPoseError(Exception):
    pass


# ---------------------------------------------------------------- GLB

_COMPONENT = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2),
              5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
_TYPE_COUNT = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def load_glb(path):
    """Parse a binary glTF. Returns (gltf dict, bin chunk bytes)."""
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) < 12 or struct.unpack_from("<I", data, 0)[0] != 0x46546C67:
        raise PoseToPoseError("not a GLB file: %s" % path)
    offset = 12
    gltf = None
    bin_chunk = b""
    while offset + 8 <= len(data):
        length, ctype = struct.unpack_from("<II", data, offset)
        body = data[offset + 8: offset + 8 + length]
        if ctype == 0x4E4F534A:  # JSON
            gltf = json.loads(body.decode("utf-8"))
        elif ctype == 0x004E4942:  # BIN
            bin_chunk = body
        offset += 8 + length
    if gltf is None:
        raise PoseToPoseError("GLB has no JSON chunk: %s" % path)
    return gltf, bin_chunk


def write_glb(path, gltf, bin_chunk):
    """Serialize (gltf, bin) as a GLB: JSON chunk space-padded, BIN
    chunk zero-padded, both to 4-byte boundaries."""
    json_body = json.dumps(gltf, ensure_ascii=False,
                           separators=(",", ":")).encode("utf-8")
    json_body += b" " * (-len(json_body) % 4)
    bin_body = bin_chunk + b"\x00" * (-len(bin_chunk) % 4)
    total = 12 + 8 + len(json_body) + 8 + len(bin_body)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<III", 0x46546C67, 2, total))
        fh.write(struct.pack("<II", len(json_body), 0x4E4F534A))
        fh.write(json_body)
        fh.write(struct.pack("<II", len(bin_body), 0x004E4942))
        fh.write(bin_body)


class _BinBuilder:
    """Appends tightly packed float accessors to a copy of the BIN
    chunk, registering bufferViews / accessors in the glTF dict."""

    def __init__(self, gltf, bin_chunk):
        self.gltf = gltf
        self.data = bytearray(bin_chunk)
        gltf.setdefault("bufferViews", [])
        gltf.setdefault("accessors", [])

    def add_accessor(self, values, gl_type, with_minmax=False):
        """values: list of tuples. Returns the accessor index."""
        count = _TYPE_COUNT[gl_type]
        flat = []
        for value in values:
            flat.extend(value)
        raw = struct.pack("<%df" % len(flat), *flat)
        pad = -len(self.data) % 4
        if pad:
            self.data += b"\x00" * pad
        view_index = len(self.gltf["bufferViews"])
        self.gltf["bufferViews"].append({
            "buffer": 0, "byteOffset": len(self.data),
            "byteLength": len(raw)})
        self.data += raw
        accessor = {"bufferView": view_index, "componentType": 5126,
                    "count": len(values), "type": gl_type}
        if with_minmax:
            accessor["min"] = [min(v[i] for v in values)
                               for i in range(count)]
            accessor["max"] = [max(v[i] for v in values)
                               for i in range(count)]
        self.gltf["accessors"].append(accessor)
        return len(self.gltf["accessors"]) - 1


# ------------------------------------------------------------- math

def _q_normalize(q):
    n = math.sqrt(sum(c * c for c in q))
    if n < 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    return tuple(c / n for c in q)


def _q_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def _q_conj(q):
    return (-q[0], -q[1], -q[2], q[3])


def _q_log(q):
    """Log map of a unit quaternion -> rotation vector (axis * angle/2
    convention folded in: returns the vector part scaled so that
    _q_exp(_q_log(q)) == q)."""
    q = _q_normalize(q)
    if q[3] < 0.0:
        q = tuple(-c for c in q)
    v = q[:3]
    s = math.sqrt(sum(c * c for c in v))
    if s < 1e-9:
        return (0.0, 0.0, 0.0)
    angle = 2.0 * math.atan2(s, q[3])
    scale = (angle / 2.0) / s
    return tuple(c * scale for c in v)


def _q_exp(v):
    """Exp map: rotation vector (axis * angle/2) -> unit quaternion."""
    theta = math.sqrt(sum(c * c for c in v))  # = angle / 2
    if theta < 1e-9:
        return _q_normalize((v[0], v[1], v[2], 1.0))
    s = math.sin(theta) / theta
    return (v[0] * s, v[1] * s, v[2] * s, math.cos(theta))


def _q_slerp(a, b, u):
    dot = sum(x * y for x, y in zip(a, b))
    if dot < 0.0:
        b = tuple(-c for c in b)
        dot = -dot
    if dot > 0.9995:
        return _q_normalize(tuple(x + (y - x) * u for x, y in zip(a, b)))
    theta = math.acos(max(-1.0, min(1.0, dot)))
    sin_t = math.sin(theta)
    wa = math.sin((1.0 - u) * theta) / sin_t
    wb = math.sin(u * theta) / sin_t
    return tuple(wa * x + wb * y for x, y in zip(a, b))


def _q_squad(q0, q1, s0, s1, u):
    """Spherical quadrangle interpolation between q0 and q1 with
    inner control points s0 / s1."""
    inner = _q_slerp(q0, q1, u)
    outer = _q_slerp(s0, s1, u)
    return _q_slerp(inner, outer, 2.0 * u * (1.0 - u))


def _align_hemisphere(quats):
    """Flip signs so consecutive keys take the short arc. (The wrap
    segment of a looping track aligns its target on the fly in
    _BoneTrack.sample.)"""
    out = [tuple(quats[0])]
    for q in quats[1:]:
        if sum(a * b for a, b in zip(out[-1], q)) < 0.0:
            q = tuple(-c for c in q)
        out.append(tuple(q))
    return out


def _control_point(prev_q, q, next_q):
    """Catmull-Rom inner control point for squad at key q:
    s = q * exp( -(log(q^-1 * next) + log(q^-1 * prev)) / 4 )."""
    inv = _q_conj(q)
    log_next = _q_log(_q_mul(inv, next_q))
    log_prev = _q_log(_q_mul(inv, prev_q))
    avg = tuple(-(a + b) / 4.0 for a, b in zip(log_next, log_prev))
    return _q_mul(q, _q_exp(avg))


class _BoneTrack:
    """One bone's key list [(frame, quat)] with squad sampling.

    loop_period: cycle length in frames when looping, else None.
    Frames are absolute (the keypose frame numbers)."""

    def __init__(self, keys, loop_period=None):
        self.frames = [float(f) for f, _q in keys]
        self.quats = _align_hemisphere(
            [_q_normalize(q) for _f, q in keys])
        self.loop_period = loop_period
        n = len(keys)
        self.controls = []
        for i in range(n):
            if loop_period is not None:
                prev_q = self.quats[(i - 1) % n]
                next_q = self.quats[(i + 1) % n]
            else:
                prev_q = self.quats[max(0, i - 1)]
                next_q = self.quats[min(n - 1, i + 1)]
            self.controls.append(
                _control_point(prev_q, self.quats[i], next_q))

    def _segment(self, frame):
        """(i, u): segment index and local parameter for frame,
        assuming frame is inside the (possibly wrapped) key range."""
        frames = self.frames
        n = len(frames)
        if self.loop_period is not None:
            start = frames[0]
            rel = (frame - start) % self.loop_period
            frame = start + rel
            if frame >= frames[-1]:
                span = (frames[0] + self.loop_period) - frames[-1]
                u = (frame - frames[-1]) / span if span > 0 else 0.0
                return n - 1, u
        if frame <= frames[0]:
            return 0, 0.0
        if frame >= frames[-1]:
            return n - 2, 1.0
        for i in range(n - 1):
            if frames[i] <= frame <= frames[i + 1]:
                span = frames[i + 1] - frames[i]
                return i, (frame - frames[i]) / span if span > 0 else 0.0
        return n - 2, 1.0

    def sample(self, frame):
        n = len(self.quats)
        if n == 1:
            return self.quats[0]
        i, u = self._segment(float(frame))
        q0 = self.quats[i]
        s0 = self.controls[i]
        if self.loop_period is not None and i == n - 1:
            q1_raw = self.quats[0]
            q1 = (tuple(-c for c in q1_raw)
                  if sum(a * b for a, b in zip(q0, q1_raw)) < 0.0
                  else q1_raw)
            s1_raw = self.controls[0]
            s1 = (tuple(-c for c in s1_raw)
                  if sum(a * b for a, b in zip(q0, s1_raw)) < 0.0
                  else s1_raw)
        else:
            q1 = self.quats[i + 1]
            s1 = self.controls[i + 1]
        return _q_squad(q0, q1, s0, s1, u)


class _VecTrack:
    """Root position keys [(frame, vec3)] with Catmull-Rom (Hermite)
    sampling: tangents are finite differences over the neighbouring
    keys, so velocity is continuous through the keys like squad."""

    def __init__(self, keys, loop_period=None):
        self.frames = [float(f) for f, _v in keys]
        self.values = [tuple(float(c) for c in v) for _f, v in keys]
        self.loop_period = loop_period
        n = len(keys)
        ext_frames = list(self.frames)
        ext_values = list(self.values)
        if loop_period is not None and n > 1:
            ext_frames.append(self.frames[0] + loop_period)
            ext_values.append(self.values[0])
        self._ext_frames = ext_frames
        self._ext_values = ext_values
        self.tangents = []
        m = len(ext_frames)
        for i in range(m):
            if loop_period is not None:
                # Neighbour keys wrap; unwrap their frames around i.
                ip = (i - 1) % n
                inext = (i + 1) % n
                fi = ext_frames[i]
                fp = self.frames[ip]
                while fp > fi:
                    fp -= loop_period
                fn = self.frames[inext]
                while fn < fi:
                    fn += loop_period
                vp = self.values[ip]
                vn = self.values[inext]
            else:
                ip = max(0, i - 1)
                inext = min(m - 1, i + 1)
                fp = ext_frames[ip]
                fn = ext_frames[inext]
                vp = ext_values[ip]
                vn = ext_values[inext]
            span = fn - fp
            if span <= 0:
                self.tangents.append((0.0, 0.0, 0.0))
            else:
                self.tangents.append(tuple(
                    (vn[k] - vp[k]) / span for k in range(3)))

    def sample(self, frame):
        frames = self._ext_frames
        values = self._ext_values
        n = len(frames)
        if n == 1:
            return values[0]
        frame = float(frame)
        if self.loop_period is not None:
            start = frames[0]
            frame = start + (frame - start) % self.loop_period
        if frame <= frames[0]:
            return values[0]
        if frame >= frames[-1]:
            return values[-1]
        for i in range(n - 1):
            if frames[i] <= frame <= frames[i + 1]:
                dt = frames[i + 1] - frames[i]
                u = (frame - frames[i]) / dt if dt > 0 else 0.0
                u2, u3 = u * u, u * u * u
                h00 = 2 * u3 - 3 * u2 + 1
                h10 = u3 - 2 * u2 + u
                h01 = -2 * u3 + 3 * u2
                h11 = u3 - u2
                return tuple(
                    h00 * values[i][k] + h10 * dt * self.tangents[i][k]
                    + h01 * values[i + 1][k]
                    + h11 * dt * self.tangents[i + 1][k]
                    for k in range(3))
        return values[-1]


# ------------------------------------------------------------- input

def load_keyposes(path):
    """Read and validate a keyposes JSON file. Returns the dict with
    defaults filled (loop=False)."""
    with open(path, "r", encoding="utf-8") as fh:
        spec = json.load(fh)
    if not isinstance(spec, dict):
        raise PoseToPoseError("keyposes must be a JSON object")
    fps = spec.get("fps")
    if not isinstance(fps, (int, float)) or fps <= 0:
        raise PoseToPoseError("keyposes: 'fps' must be a positive number")
    keyposes = spec.get("keyposes")
    if not isinstance(keyposes, list) or len(keyposes) < 2:
        raise PoseToPoseError("keyposes: need at least 2 keyposes")
    frames = []
    for pose in keyposes:
        if not isinstance(pose, dict) or "frame" not in pose:
            raise PoseToPoseError("keyposes: every keypose needs 'frame'")
        frame = pose["frame"]
        if frames and frame <= frames[-1]:
            raise PoseToPoseError(
                "keyposes: frames must be strictly increasing")
        frames.append(frame)
        rotations = pose.get("rotations", {})
        if not isinstance(rotations, dict):
            raise PoseToPoseError("keyposes: 'rotations' must be an object")
        for bone, quat in rotations.items():
            if (not isinstance(quat, (list, tuple)) or len(quat) != 4
                    or math.sqrt(sum(float(c) ** 2 for c in quat)) < 1e-9):
                raise PoseToPoseError(
                    "keyposes: rotation for %r must be a nonzero "
                    "[x, y, z, w] quaternion" % bone)
        root = pose.get("root_pos")
        if root is not None and (not isinstance(root, (list, tuple))
                                 or len(root) != 3):
            raise PoseToPoseError(
                "keyposes: 'root_pos' must be [x, y, z]")
    loop = bool(spec.get("loop", False))
    if loop:
        period = spec.get("loop_frames")
        if period is not None and period <= frames[-1] - frames[0]:
            raise PoseToPoseError(
                "keyposes: 'loop_frames' must exceed the key span "
                "(%s)" % (frames[-1] - frames[0]))
    spec.setdefault("loop", False)
    return spec


def _node_index_by_name(gltf):
    index = {}
    for idx, node in enumerate(gltf.get("nodes", [])):
        name = node.get("name")
        if name is None:
            continue
        if name in index:
            raise PoseToPoseError("duplicate node name in GLB: %r" % name)
        index[name] = idx
    return index


def _skeleton_root(gltf, joint_nodes):
    """The joint with no joint ancestor (translation target for
    root_pos). Falls back to the first joint if the hierarchy is
    degenerate."""
    parents = {}
    for idx, node in enumerate(gltf.get("nodes", [])):
        for child in node.get("children", []):
            parents[child] = idx
    joints = set(joint_nodes)
    for node in joint_nodes:
        cursor = node
        is_root = True
        while cursor in parents:
            cursor = parents[cursor]
            if cursor in joints:
                is_root = False
                break
        if is_root:
            return node
    return joint_nodes[0]


# ------------------------------------------------------------- build

def build_animation(gltf, bin_chunk, spec, clip_name):
    """Append the baked clip described by spec to a copy of the GLB.
    Returns (new_gltf, new_bin_bytes, summary dict)."""
    name_to_node = _node_index_by_name(gltf)
    keyposes = spec["keyposes"]
    fps = float(spec["fps"])
    loop = bool(spec.get("loop", False))
    first_frame = float(keyposes[0]["frame"])
    last_frame = float(keyposes[-1]["frame"])
    if loop:
        loop_period = float(spec.get("loop_frames") or
                            (last_frame - first_frame) +
                            (float(keyposes[1]["frame"]) - first_frame))
    else:
        loop_period = None

    # Per-bone key lists (bones absent from a keypose skip that key).
    bone_keys = {}
    root_keys = []
    for pose in keyposes:
        for bone, quat in pose.get("rotations", {}).items():
            if bone not in name_to_node:
                raise PoseToPoseError(
                    "keyposes: no node named %r in the GLB "
                    "(%d named nodes)" % (bone, len(name_to_node)))
            bone_keys.setdefault(bone, []).append(
                (float(pose["frame"]), tuple(float(c) for c in quat)))
        if pose.get("root_pos") is not None:
            root_keys.append((float(pose["frame"]),
                              tuple(float(c) for c in pose["root_pos"])))
    if not bone_keys:
        raise PoseToPoseError("keyposes: no rotations at all")

    period = loop_period if loop else None
    tracks = {}
    for bone, keys in bone_keys.items():
        tracks[bone] = _BoneTrack(keys, period) if len(keys) > 1 else None
    root_track = _VecTrack(root_keys, period) if len(root_keys) > 1 else None

    # Bake range: every frame from the first key to the last. For a
    # loop, bake one full cycle PLUS the closing key (the first pose
    # again at t = period): that is how looping GLB clips are
    # conventionally authored (the source Gallop does the same --
    # 17 keys for a 16-frame cycle), and it makes the clip read as a
    # loop to any consumer that just plays first -> last.
    if loop:
        bake_frames = [first_frame + i
                       for i in range(int(round(loop_period)) + 1)]
    else:
        bake_frames = [first_frame + i
                       for i in range(int(round(last_frame - first_frame)) + 1)]
    times = [(f - first_frame) / fps for f in bake_frames]

    new_gltf = copy.deepcopy(gltf)
    builder = _BinBuilder(new_gltf, bin_chunk)
    time_acc = builder.add_accessor([(t,) for t in times], "SCALAR",
                                    with_minmax=True)
    samplers = []
    channels = []

    def add_channel(node, path, values, gl_type):
        acc = builder.add_accessor(values, gl_type)
        samplers.append({"input": time_acc, "output": acc,
                         "interpolation": "LINEAR"})
        channels.append({"sampler": len(samplers) - 1,
                         "target": {"node": node, "path": path}})

    animated = []
    for bone in sorted(bone_keys, key=lambda b: name_to_node[b]):
        node = name_to_node[bone]
        track = tracks[bone]
        if track is None:
            values = [bone_keys[bone][0][1]] * len(bake_frames)
            values = [_q_normalize(v) for v in values]
        else:
            values = [track.sample(f) for f in bake_frames]
        add_channel(node, "rotation", values, "VEC4")
        animated.append(bone)

    root_node = None
    if root_keys:
        # The root is the skeleton root of the model (from its
        # skins), not merely the topmost *keyed* bone.
        joint_nodes = sorted({j for skin in new_gltf.get("skins", [])
                              for j in skin.get("joints", [])})
        if not joint_nodes:
            joint_nodes = [name_to_node[b] for b in bone_keys]
        root_node = _skeleton_root(new_gltf, joint_nodes)
        if root_track is None:
            values = [root_keys[0][1]] * len(bake_frames)
        else:
            values = [root_track.sample(f) for f in bake_frames]
        add_channel(root_node, "translation", values, "VEC3")

    new_gltf.setdefault("animations", []).append(
        {"name": clip_name, "channels": channels, "samplers": samplers})
    if new_gltf.get("buffers"):
        new_gltf["buffers"][0]["byteLength"] = len(builder.data)

    summary = {
        "format": FORMAT,
        "clip": clip_name,
        "fps": fps,
        "loop": loop,
        "loop_frames": loop_period if loop else None,
        "keyposes": len(keyposes),
        "baked_keys": len(bake_frames),
        "duration_s": round(times[-1], 4) if times else 0.0,
        "bones": animated,
        "channels": len(channels),
        "interpolation": "squad-catmull-rom (rotations), "
                         "catmull-rom hermite (root_pos), baked LINEAR",
        "root_bone": (new_gltf["nodes"][root_node].get("name")
                      if root_node is not None else None),
    }
    return new_gltf, bytes(builder.data), summary


def pose_to_pose(in_path, keyposes_path, out_path, clip_name="PoseToPose"):
    """Full pipeline: GLB + keyposes JSON -> new GLB + summary."""
    spec = load_keyposes(keyposes_path)
    gltf, bin_chunk = load_glb(in_path)
    if not gltf.get("skins"):
        raise PoseToPoseError("GLB has no skins (not a rigged model): %s"
                              % in_path)
    new_gltf, new_bin, summary = build_animation(
        gltf, bin_chunk, spec, clip_name)
    write_glb(out_path, new_gltf, new_bin)
    summary["input"] = os.path.basename(in_path)
    summary["output"] = os.path.basename(out_path)
    summary["existing_clips"] = [a.get("name", "")
                                 for a in gltf.get("animations", [])]
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="pose_to_pose",
        description="Build an animation clip from keyposes "
                    "(B-1805, uzu-pose-to-pose/1): squad (Catmull-Rom) "
                    "interpolation baked into a new GLB clip.")
    parser.add_argument("glb", help="rigged source .glb")
    parser.add_argument("keyposes", help="keyposes JSON file")
    parser.add_argument("--out", required=True, help="output .glb path")
    parser.add_argument("--name", default="PoseToPose",
                        help="name for the new clip (default PoseToPose)")
    args = parser.parse_args(argv)
    try:
        summary = pose_to_pose(args.glb, args.keyposes, args.out, args.name)
    except (PoseToPoseError, OSError, KeyError, IndexError,
            struct.error, ValueError) as error:
        print("pose-to-pose: %s" % error, file=sys.stderr)
        return 2
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
