#!/usr/bin/env python3
"""Animation quality checks on a GLB clip (BACKLOG B-1801).

Reads a .glb directly (standard library only -- no Blender, no engine,
no numpy) and returns numeric findings in the uzu-motion-check/1
format, so an AI agent can judge an animation without watching it:

  (a) jerk        -- per-joint angular jerk outliers (median + sigma
                     threshold): frames where the rotation snaps
                     instead of easing (the visible "kachin" hitch);
  (b) foot slide  -- foot bones (name match foot/hoof/toe/ankle/...)
                     that keep moving horizontally while they are in
                     their contact phase (near their lowest height);
  (c) loop seam   -- pose difference (rotation angle) and angular
                     velocity difference between the last and first
                     frame, per joint: a looping clip must match;
  (d) penetration -- foot bones dipping below the ground level. The
                     ground defaults to the highest floor any foot
                     establishes (max of the per-foot minimum Y), so
                     one hoof sinking through the floor the others
                     stand on is detected; --ground overrides it.

Motivating case (BACKLOG B-1801): the horse gallop C clip whose loop
seam "stands up" for a frame and whose airborne hind leg hangs --
(c) and (a) are the checks meant to catch that class of defect.

Sampling is at a fixed fps (default 30) over the clip; channels are
interpolated per glTF (STEP / LINEAR / CUBICSPLINE -- for quaternions
CUBICSPLINE falls back to slerp between the key values). World
transforms are recomputed per frame through the node hierarchy.
Checked nodes are the skin joints when the model has skins, otherwise
every node the animation targets.
"""

import argparse
import bisect
import json
import math
import os
import re
import struct
import sys

FORMAT = "uzu-motion-check/1"

DEFAULT_FPS = 30.0
DEFAULT_CONTACT_BAND = 0.05      # m above a foot's own minimum = contact
DEFAULT_SLIDE_SPEED = 0.15       # m/s horizontal speed tolerated in contact
DEFAULT_GROUND_EPS = 0.01        # m below ground before it counts
DEFAULT_SEAM_WARN_DEG = 5.0
DEFAULT_SEAM_FAIL_DEG = 20.0
DEFAULT_SLIDE_WARN_M = 0.02
DEFAULT_SLIDE_FAIL_M = 0.25
DEFAULT_PENETRATION_FAIL_M = 0.03
JERK_SIGMA = 5.0                 # threshold = median + JERK_SIGMA * sigma
JERK_FLOOR = 100.0               # rad/s^3, absolute floor for (a)

MAX_FINDINGS = 20                # per category, token efficiency
MAX_RANGES = 10                  # frame ranges per finding

FEET_RE = re.compile(r"foot|hoof|toe|ankle|足", re.IGNORECASE)


class MotionCheckError(Exception):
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
        raise MotionCheckError("not a GLB file: %s" % path)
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
        raise MotionCheckError("GLB has no JSON chunk: %s" % path)
    return gltf, bin_chunk


def read_accessor(gltf, bin_chunk, index):
    """Return an accessor's data as a list of tuples (floats/ints)."""
    accessor = gltf["accessors"][index]
    if "sparse" in accessor:
        raise MotionCheckError("sparse accessors are not supported")
    view = gltf["bufferViews"][accessor["bufferView"]]
    if view.get("buffer", 0) != 0:
        raise MotionCheckError("only buffer 0 (the BIN chunk) is supported")
    fmt, comp_size = _COMPONENT[accessor["componentType"]]
    count = _TYPE_COUNT[accessor["type"]]
    elem_size = comp_size * count
    stride = view.get("byteStride", elem_size)
    base = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    out = []
    for i in range(accessor["count"]):
        values = struct.unpack_from("<" + fmt * count, bin_chunk,
                                    base + i * stride)
        out.append(values)
    return out


# ------------------------------------------------------------- math

def _q_normalize(q):
    n = math.sqrt(sum(c * c for c in q))
    if n < 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    return tuple(c / n for c in q)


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


def _q_angle(a, b):
    """Smallest rotation angle (rad) between two unit quaternions."""
    dot = abs(sum(x * y for x, y in zip(a, b)))
    return 2.0 * math.acos(max(-1.0, min(1.0, dot)))


def _q_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def _q_step_vector(a, b):
    """Rotation vector (axis * angle, angle in [0, pi]) taking a to b.

    Differentiating the *magnitude* of the angular velocity instead
    would spike at every direction reversal (the speed's V-shape), so
    the jerk check works on these signed vectors, which stay
    continuous through a reversal."""
    dq = _q_mul(b, (-a[0], -a[1], -a[2], a[3]))
    dq = _q_normalize(dq)
    if dq[3] < 0.0:
        dq = tuple(-c for c in dq)
    w = max(-1.0, min(1.0, dq[3]))
    angle = 2.0 * math.acos(w)
    s = math.sqrt(max(0.0, 1.0 - w * w))
    if s < 1e-6:
        return (2.0 * dq[0], 2.0 * dq[1], 2.0 * dq[2])
    return (dq[0] / s * angle, dq[1] / s * angle, dq[2] / s * angle)


def _lerp_vec(a, b, u):
    return tuple(x + (y - x) * u for x, y in zip(a, b))


def _mat_from_trs(t, q, s):
    """Row-major 4x4 from translation, quaternion (x,y,z,w), scale."""
    x, y, z, w = _q_normalize(q)
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    r = ((1 - 2 * (yy + zz), 2 * (xy - wz), 2 * (xz + wy)),
         (2 * (xy + wz), 1 - 2 * (xx + zz), 2 * (yz - wx)),
         (2 * (xz - wy), 2 * (yz + wx), 1 - 2 * (xx + yy)))
    return (r[0][0] * s[0], r[0][1] * s[1], r[0][2] * s[2], t[0],
            r[1][0] * s[0], r[1][1] * s[1], r[1][2] * s[2], t[1],
            r[2][0] * s[0], r[2][1] * s[1], r[2][2] * s[2], t[2],
            0.0, 0.0, 0.0, 1.0)


def _mat_mul(a, b):
    out = [0.0] * 16
    for r in range(4):
        for c in range(4):
            out[r * 4 + c] = sum(a[r * 4 + k] * b[k * 4 + c] for k in range(4))
    return tuple(out)


def _mat_quat(m):
    """Quaternion of a row-major 4x4's rotation part (scale removed)."""
    cols = []
    for c in range(3):
        v = (m[c], m[4 + c], m[8 + c])
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        cols.append(tuple(x / n for x in v))
    r = ((cols[0][0], cols[1][0], cols[2][0]),
         (cols[0][1], cols[1][1], cols[2][1]),
         (cols[0][2], cols[1][2], cols[2][2]))
    trace = r[0][0] + r[1][1] + r[2][2]
    if trace > 0.0:
        s = math.sqrt(trace + 1.0) * 2.0
        q = ((r[2][1] - r[1][2]) / s, (r[0][2] - r[2][0]) / s,
             (r[1][0] - r[0][1]) / s, 0.25 * s)
    elif r[0][0] > r[1][1] and r[0][0] > r[2][2]:
        s = math.sqrt(1.0 + r[0][0] - r[1][1] - r[2][2]) * 2.0
        q = (0.25 * s, (r[0][1] + r[1][0]) / s, (r[0][2] + r[2][0]) / s,
             (r[2][1] - r[1][2]) / s)
    elif r[1][1] > r[2][2]:
        s = math.sqrt(1.0 + r[1][1] - r[0][0] - r[2][2]) * 2.0
        q = ((r[0][1] + r[1][0]) / s, 0.25 * s, (r[1][2] + r[2][1]) / s,
             (r[0][2] - r[2][0]) / s)
    else:
        s = math.sqrt(1.0 + r[2][2] - r[0][0] - r[1][1]) * 2.0
        q = ((r[0][2] + r[2][0]) / s, (r[1][2] + r[2][1]) / s, 0.25 * s,
             (r[1][0] - r[0][1]) / s)
    return _q_normalize(q)


def _decompose_matrix(m):
    """Split a glTF node matrix (column-major 16) into TRS."""
    t = (m[12], m[13], m[14])
    s = tuple(math.sqrt(m[c * 4] ** 2 + m[c * 4 + 1] ** 2 + m[c * 4 + 2] ** 2)
              for c in range(3))
    row_major = tuple(m[c * 4 + r] for r in range(4) for c in range(4))
    return t, _mat_quat(row_major), s


# --------------------------------------------------------- sampling

def _sample_channel(times, values, interp, t, is_quat, cubic_values=None):
    """Interpolate one channel at time t. values are per-key tuples;
    for CUBICSPLINE, cubic_values is the per-key *value* list and
    values holds the raw (in, value, out) triples."""
    if t <= times[0]:
        return (cubic_values or values)[0]
    if t >= times[-1]:
        return (cubic_values or values)[-1]
    i = bisect.bisect_right(times, t) - 1
    dt = times[i + 1] - times[i]
    u = (t - times[i]) / dt if dt > 0 else 0.0
    if interp == "STEP":
        return (cubic_values or values)[i]
    if interp == "CUBICSPLINE":
        if is_quat:
            return _q_slerp(cubic_values[i], cubic_values[i + 1], u)
        v0, v1 = cubic_values[i], cubic_values[i + 1]
        m0 = values[i * 3 + 2]      # out tangent of key i
        m1 = values[(i + 1) * 3]    # in tangent of key i+1
        u2, u3 = u * u, u * u * u
        h00, h10 = 2 * u3 - 3 * u2 + 1, u3 - 2 * u2 + u
        h01, h11 = -2 * u3 + 3 * u2, u3 - u2
        return tuple(h00 * a + h10 * dt * b + h01 * c + h11 * dt * d
                     for a, b, c, d in zip(v0, m0, v1, m1))
    if is_quat:
        return _q_slerp(values[i], values[i + 1], u)
    return _lerp_vec(values[i], values[i + 1], u)


class Clip:
    """A GLB sampled at a fixed fps: per-frame world positions and
    world quaternions for every node."""

    def __init__(self, path, anim_index=0, anim_name=None, fps=DEFAULT_FPS):
        self.gltf, self.bin_chunk = load_glb(path)
        self.fps = float(fps)
        self.nodes = self.gltf.get("nodes", [])
        self.parents = {}
        for idx, node in enumerate(self.nodes):
            for child in node.get("children", []):
                self.parents[child] = idx
        self.rest = []
        for node in self.nodes:
            if "matrix" in node:
                self.rest.append(_decompose_matrix(node["matrix"]))
            else:
                self.rest.append((
                    tuple(node.get("translation", (0.0, 0.0, 0.0))),
                    tuple(node.get("rotation", (0.0, 0.0, 0.0, 1.0))),
                    tuple(node.get("scale", (1.0, 1.0, 1.0)))))
        animations = self.gltf.get("animations", [])
        if not animations:
            raise MotionCheckError("GLB has no animations: %s" % path)
        if anim_name is not None:
            matches = [a for a in animations if a.get("name") == anim_name]
            if not matches:
                raise MotionCheckError("no animation named %r" % anim_name)
            self.animation = matches[0]
        else:
            if not 0 <= anim_index < len(animations):
                raise MotionCheckError("animation index %d out of range"
                                       % anim_index)
            self.animation = animations[anim_index]
        self.anim_name = self.animation.get("name", "")
        self._channels = {}   # (node, path) -> sampler record
        duration = 0.0
        for channel in self.animation.get("channels", []):
            sampler = self.animation["samplers"][channel["sampler"]]
            times = [v[0] for v in read_accessor(
                self.gltf, self.bin_chunk, sampler["input"])]
            values = read_accessor(self.gltf, self.bin_chunk, sampler["output"])
            interp = sampler.get("interpolation", "LINEAR")
            cubic_values = None
            if interp == "CUBICSPLINE":
                cubic_values = [values[i * 3 + 1]
                                for i in range(len(values) // 3)]
            target = channel["target"]
            self._channels[(target["node"], target["path"])] = {
                "times": times, "values": values, "interp": interp,
                "cubic_values": cubic_values}
            if times:
                duration = max(duration, times[-1])
        self.duration = duration
        self.frame_count = int(duration * self.fps) + 1
        self.animated_nodes = sorted({n for (n, _p) in self._channels})
        self.positions = []   # per frame: {node: (x, y, z)}
        self.quats = []       # per frame: {node: (x, y, z, w)}
        for frame in range(self.frame_count):
            t = min(frame / self.fps, duration)
            pos, quat = self._world_at(t)
            self.positions.append(pos)
            self.quats.append(quat)

    def node_name(self, idx):
        return self.nodes[idx].get("name", "node_%d" % idx)

    def _local_trs(self, idx, t):
        t_rest, q_rest, s_rest = self.rest[idx]
        out = {}
        for path, rest in (("translation", t_rest), ("rotation", q_rest),
                           ("scale", s_rest)):
            chan = self._channels.get((idx, path))
            if chan is None:
                out[path] = rest
            else:
                out[path] = _sample_channel(
                    chan["times"], chan["values"], chan["interp"], t,
                    is_quat=(path == "rotation"),
                    cubic_values=chan["cubic_values"])
        return out["translation"], out["rotation"], out["scale"]

    def _world_at(self, t):
        world = {}

        def compute(idx):
            if idx in world:
                return world[idx]
            trs = self._local_trs(idx, t)
            local = _mat_from_trs(*trs)
            parent = self.parents.get(idx)
            mat = local if parent is None else _mat_mul(compute(parent), local)
            world[idx] = mat
            return mat

        positions, quats = {}, {}
        for idx in range(len(self.nodes)):
            mat = compute(idx)
            positions[idx] = (mat[3], mat[7], mat[11])
            quats[idx] = _mat_quat(mat)
        return positions, quats


def target_nodes(gltf, clip):
    """Skin joints if the model has skins, else the animated nodes."""
    joints = set()
    for skin in gltf.get("skins", []):
        joints.update(skin.get("joints", []))
    if joints:
        return sorted(joints)
    return list(clip.animated_nodes)


def find_feet(gltf, names=None):
    """Foot nodes, searched across *all* nodes (not just the checked
    joints): a foot the clip does not animate still establishes the
    floor the other feet are measured against. Explicit names
    (substring, case insensitive) if given, else the FEET_RE pattern."""
    feet = []
    for idx, node in enumerate(gltf.get("nodes", [])):
        name = node.get("name", "")
        if names:
            hit = any(n.lower() in name.lower() for n in names)
        else:
            hit = bool(FEET_RE.search(name))
        if hit:
            feet.append(idx)
    return feet


# ----------------------------------------------------------- checks

def _median(values):
    if not values:
        return 0.0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return 0.5 * (ordered[mid - 1] + ordered[mid])


def _frame_ranges(frames):
    """Collapse sorted frame indices into [start, end] ranges, capped."""
    ranges = []
    for frame in frames:
        if ranges and frame == ranges[-1][1] + 1:
            ranges[-1][1] = frame
        elif len(ranges) < MAX_RANGES:
            ranges.append([frame, frame])
    return ranges


def check_jerk(clip, targets):
    """(a) Angular jerk outliers per joint (world orientation)."""
    findings = []
    max_jerk = 0.0
    fps = clip.fps
    for idx in targets:
        quats = [clip.quats[f][idx] for f in range(clip.frame_count)]
        steps = [_q_step_vector(quats[f], quats[f + 1])
                 for f in range(len(quats) - 1)]
        omega = [tuple(c * fps for c in step) for step in steps]
        alpha = [tuple((omega[f + 1][k] - omega[f][k]) * fps
                       for k in range(3))
                 for f in range(len(omega) - 1)]
        jerk = [math.sqrt(sum(c * c for c in
                              tuple((alpha[f + 1][k] - alpha[f][k]) * fps
                                    for k in range(3))))
                for f in range(len(alpha) - 1)]
        if not jerk:
            continue
        max_jerk = max(max_jerk, max(jerk))
        med = _median(jerk)
        mad = _median([abs(v - med) for v in jerk])
        sigma = 1.4826 * mad
        if sigma < 1e-9:
            mean = sum(jerk) / len(jerk)
            sigma = math.sqrt(sum((v - mean) ** 2 for v in jerk)
                              / len(jerk)) / 3.0
        threshold = max(med + JERK_SIGMA * sigma, JERK_FLOOR)
        bad = [f for f, v in enumerate(jerk) if v > threshold]
        if bad and len(findings) < MAX_FINDINGS:
            findings.append({
                "joint": clip.node_name(idx), "node": idx,
                "frames": _frame_ranges(bad),
                "max_jerk_rad_s3": round(max(jerk[f] for f in bad), 2),
                "threshold_rad_s3": round(threshold, 2)})
    return findings, max_jerk


def check_foot_slide(clip, feet, contact_band, slide_speed):
    """(b) Foot skating: irregular horizontal movement while in contact.

    Raw contact travel cannot be the metric: in an in-place locomotion
    cycle a planted foot sweeps backward at the treadmill (belt) speed
    by design, and in a root-motion clip it should not move at all.
    Both cases are captured by measuring the deviation from the foot's
    own reference velocity -- the component-wise median of its contact
    step velocities (near zero for root motion, the belt velocity for
    in-place cycles). One exception: a foot in contact for ~the whole
    clip has no gait cycle, so sustained translation is a drag and the
    reference is zero.
    """
    findings = []
    total_slide = 0.0
    total_travel = 0.0
    fps = clip.fps
    steps_total = max(1, clip.frame_count - 1)
    for idx in feet:
        ys = [clip.positions[f][idx][1] for f in range(clip.frame_count)]
        floor = min(ys)
        steps = []   # (frame, dx, dz) for steps fully inside the band
        for f in range(clip.frame_count - 1):
            if ys[f] > floor + contact_band or ys[f + 1] > floor + contact_band:
                continue
            x0, _y0, z0 = clip.positions[f][idx]
            x1, _y1, z1 = clip.positions[f + 1][idx]
            steps.append((f, x1 - x0, z1 - z0))
        if not steps:
            continue
        travel = sum(math.hypot(dx, dz) for _f, dx, dz in steps)
        total_travel += travel
        if len(steps) >= 0.85 * steps_total:
            ref = (0.0, 0.0)
        else:
            ref = (_median([dx * fps for _f, dx, _dz in steps]),
                   _median([dz * fps for _f, _dx, dz in steps]))
        slide = 0.0
        max_dev_speed = 0.0
        bad_frames = []
        for f, dx, dz in steps:
            dev = math.hypot(dx - ref[0] / fps, dz - ref[1] / fps)
            dev_speed = dev * fps
            max_dev_speed = max(max_dev_speed, dev_speed)
            if dev_speed > slide_speed:
                slide += dev
                bad_frames.append(f)
        total_slide += slide
        if slide > 0.0 and len(findings) < MAX_FINDINGS:
            findings.append({
                "foot": clip.node_name(idx), "node": idx,
                "slide_m": round(slide, 4),
                "contact_travel_m": round(travel, 4),
                "ref_speed_m_s": round(math.hypot(ref[0], ref[1]), 3),
                "max_dev_speed_m_s": round(max_dev_speed, 3),
                "frames": _frame_ranges(bad_frames)})
    return findings, total_slide, total_travel


def check_loop_seam(clip, targets):
    """(c) First vs last frame: rotation and angular-velocity gaps."""
    if clip.frame_count < 2:
        return {"max_rot_diff_deg": 0.0, "mean_rot_diff_deg": 0.0,
                "max_vel_diff_deg_s": 0.0, "worst_joint": None}, 0.0
    fps = clip.fps
    diffs = []
    vel_diffs = []
    worst = None
    worst_diff = -1.0
    for idx in targets:
        q_first = clip.quats[0][idx]
        q_last = clip.quats[-1][idx]
        diff = math.degrees(_q_angle(q_first, q_last))
        diffs.append(diff)
        if diff > worst_diff:
            worst_diff = diff
            worst = clip.node_name(idx)
        omega_first = _q_angle(q_first, clip.quats[1][idx]) * fps
        omega_last = _q_angle(clip.quats[-2][idx], q_last) * fps
        vel_diffs.append(abs(math.degrees(omega_last - omega_first)))
    report = {
        "max_rot_diff_deg": round(max(diffs), 3) if diffs else 0.0,
        "mean_rot_diff_deg": round(sum(diffs) / len(diffs), 3) if diffs else 0.0,
        "max_vel_diff_deg_s": round(max(vel_diffs), 3) if vel_diffs else 0.0,
        "worst_joint": worst}
    return report, report["max_rot_diff_deg"]


def resolve_ground(clip, feet, ground):
    """Ground level for (d): explicit value, else the highest floor
    any foot establishes (max of per-foot minimum Y); a single foot
    can only establish its own floor, so nothing can dip below it."""
    if ground is not None:
        return float(ground)
    if not feet:
        return None
    floors = [min(clip.positions[f][idx][1] for f in range(clip.frame_count))
              for idx in feet]
    return max(floors)


def check_penetration(clip, feet, ground, eps):
    """(d) Foot bones below the ground level by more than eps."""
    findings = []
    max_depth = 0.0
    if ground is None:
        return findings, max_depth
    for idx in feet:
        bad = []
        depth = 0.0
        for f in range(clip.frame_count):
            y = clip.positions[f][idx][1]
            if y < ground - eps:
                bad.append(f)
                depth = max(depth, ground - y)
        max_depth = max(max_depth, depth)
        if bad and len(findings) < MAX_FINDINGS:
            findings.append({
                "foot": clip.node_name(idx), "node": idx,
                "frames": _frame_ranges(bad),
                "max_depth_m": round(depth, 4)})
    return findings, max_depth


# ----------------------------------------------------------- report

def check_glb(path, anim_index=0, anim_name=None, fps=DEFAULT_FPS,
              feet_names=None, ground=None,
              contact_band=DEFAULT_CONTACT_BAND,
              slide_speed=DEFAULT_SLIDE_SPEED,
              ground_eps=DEFAULT_GROUND_EPS):
    """Run all checks on one animation of a GLB. Returns the
    uzu-motion-check/1 report dict."""
    clip = Clip(path, anim_index=anim_index, anim_name=anim_name, fps=fps)
    targets = target_nodes(clip.gltf, clip)
    feet = find_feet(clip.gltf, feet_names)

    jerk_findings, max_jerk = check_jerk(clip, targets)
    slide_findings, total_slide, total_travel = check_foot_slide(
        clip, feet, contact_band, slide_speed)
    seam, seam_max_deg = check_loop_seam(clip, targets)
    ground_level = resolve_ground(clip, feet, ground)
    pen_findings, max_depth = check_penetration(
        clip, feet, ground_level, ground_eps)

    slide_worst = max((f["slide_m"] for f in slide_findings), default=0.0)
    fail = (max_depth > DEFAULT_PENETRATION_FAIL_M
            or seam_max_deg > DEFAULT_SEAM_FAIL_DEG
            or slide_worst > DEFAULT_SLIDE_FAIL_M)
    warn = (bool(jerk_findings) or bool(pen_findings)
            or seam_max_deg > DEFAULT_SEAM_WARN_DEG
            or slide_worst > DEFAULT_SLIDE_WARN_M)
    verdict = "fail" if fail else ("warn" if warn else "pass")

    return {
        "format": FORMAT,
        "file": os.path.basename(path),
        "animation": clip.anim_name,
        "fps": clip.fps,
        "frames": clip.frame_count,
        "duration_s": round(clip.duration, 3),
        "joints": [clip.node_name(i) for i in targets],
        "feet": [clip.node_name(i) for i in feet],
        "ground_y": None if ground_level is None else round(ground_level, 4),
        "findings": {
            "jerk": jerk_findings,
            "foot_slide": slide_findings,
            "loop_seam": seam,
            "penetration": pen_findings},
        "summary": {
            "max_jerk_rad_s3": round(max_jerk, 2),
            "total_slide_m": round(total_slide, 4),
            "total_contact_travel_m": round(total_travel, 4),
            "max_seam_rot_diff_deg": seam_max_deg,
            "max_penetration_m": round(max_depth, 4)},
        "verdict": verdict}


def format_summary(report):
    lines = [
        "motion-check %s (%s) -- %d frames @ %g fps, verdict: %s"
        % (report["file"], report["animation"] or "unnamed",
           report["frames"], report["fps"], report["verdict"].upper()),
        "  joints: %d, feet: %s, ground_y: %s"
        % (len(report["joints"]), ", ".join(report["feet"]) or "-",
           report["ground_y"]),
        "  max jerk %.1f rad/s^3 (%d joints flagged), slide %.3f m, "
        "seam %.2f deg, penetration %.3f m"
        % (report["summary"]["max_jerk_rad_s3"],
           len(report["findings"]["jerk"]),
           report["summary"]["total_slide_m"],
           report["summary"]["max_seam_rot_diff_deg"],
           report["summary"]["max_penetration_m"])]
    for finding in report["findings"]["jerk"]:
        lines.append("  jerk: %s frames %s (max %.0f > %.0f rad/s^3)"
                     % (finding["joint"], finding["frames"],
                        finding["max_jerk_rad_s3"],
                        finding["threshold_rad_s3"]))
    for finding in report["findings"]["foot_slide"]:
        lines.append("  slide: %s %.3f m deviation (contact travel %.3f m, "
                     "ref %.2f m/s) frames %s"
                     % (finding["foot"], finding["slide_m"],
                        finding["contact_travel_m"], finding["ref_speed_m_s"],
                        finding["frames"]))
    for finding in report["findings"]["penetration"]:
        lines.append("  penetration: %s %.3f m deep, frames %s"
                     % (finding["foot"], finding["max_depth_m"],
                        finding["frames"]))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="uzu.py motion-check",
        description="Animation quality checks for a GLB clip (B-1801): "
                    "jerk, foot slide, loop seam, ground penetration.")
    parser.add_argument("file", help="the .glb file to inspect")
    parser.add_argument("--fps", type=float, default=DEFAULT_FPS,
                        help="sampling rate (default %g)" % DEFAULT_FPS)
    parser.add_argument("--feet",
                        help="comma-separated foot bone names "
                             "(default: name pattern foot/hoof/toe/ankle)")
    parser.add_argument("--anim", help="animation name (default: first)")
    parser.add_argument("--anim-index", type=int, default=0,
                        help="animation index when --anim is not given")
    parser.add_argument("--ground", type=float,
                        help="ground Y (default: highest floor the feet "
                             "establish)")
    parser.add_argument("--json", action="store_true",
                        help="print the full report as JSON")
    parser.add_argument("--out", help="also write the report JSON here")
    args = parser.parse_args(argv)
    feet_names = ([s.strip() for s in args.feet.split(",") if s.strip()]
                  if args.feet else None)
    try:
        report = check_glb(args.file, anim_index=args.anim_index,
                           anim_name=args.anim, fps=args.fps,
                           feet_names=feet_names, ground=args.ground)
    except (MotionCheckError, OSError, KeyError, IndexError,
            struct.error) as error:
        print("motion-check: %s" % error, file=sys.stderr)
        return 2
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_summary(report))
    return 0 if report["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
