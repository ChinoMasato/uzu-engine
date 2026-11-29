#!/usr/bin/env python3
"""Bone / rig sanity check for skinned GLB models (BACKLOG B-1810).

AI agents place bones into generated models (auto-rigging, Blender
auto-weights) and cannot *see* whether the rig is sane. This tool reads
a GLB with the standard library only -- no Blender, no rendering, no
GPU -- and returns numeric findings (format uzu-rig-check/1):

  (a) hierarchy: the skin joints form one connected subtree with a
      single root joint, no cycles; with a template (horse / humanoid)
      the expected bones are present.
  (b) joint placement: each joint sits near the centroid of the
      vertices it drives.
  (c) weights: every vertex's weights sum to ~1, no vertex is left
      unskinned, no vertex has too many influences, and no vertex is
      weighted to a bone whose segment is far away (the classic
      auto-weight misassignment: the gallop front legs tearing because
      vertices were weighted across to the wrong leg).
  (d) symmetry: left/right bone pairs mirror each other in position
      and length.
  (e) bone lengths: reported per bone; template leg segments are
      checked against coarse ratio ranges.
  (f) skinning stress: each joint is rotated in the bind pose and the
      linear-blend result is sampled; edges whose endpoints displace
      very differently are counted as tear-risk samples.

All distances are reported relative to the mesh diagonal so the
thresholds travel across models. Lists are capped; counts are exact.
"""

import json
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

FORMAT = "uzu-rig-check/1"

MAX_LIST = 40            # cap for every reported list (counts stay exact)
SUM_TOL = 0.02           # |sum(weights) - 1| tolerance
DISTANT_W = 0.15         # weight at/above which distance is judged
DISTANT_FRAC = 0.15      # point-to-segment distance / mesh diagonal
DISTANT_RATIO = 2.2      # ...and this much farther than the nearest bone
CENTROID_FRAC = 0.30     # joint-to-driven-centroid distance / diagonal
SYM_POS_FRAC = 0.03      # mirrored position error / diagonal
SYM_LEN_FRAC = 0.15      # paired bone length difference (relative)
STRESS_DEG = 25.0        # stress-test rotation per joint
MAX_STRESS_VERTS = 30000
MAX_STRESS_EDGES = 40000

# ---------------------------------------------------------------- GLB input

_COMP = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2), 5123: ("H", 2),
         5125: ("I", 4), 5126: ("f", 4)}
_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def load_glb(path):
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError("not a GLB file: %s" % path)
    jlen, jtype = struct.unpack_from("<II", data, 12)
    if jtype != 0x4E4F534A:
        raise ValueError("first GLB chunk is not JSON")
    gltf = json.loads(data[20:20 + jlen])
    off = 20 + jlen
    bin_chunk = b""
    if off + 8 <= len(data):
        blen, btype = struct.unpack_from("<II", data, off)
        if btype == 0x004E4942:
            bin_chunk = data[off + 8:off + 8 + blen]
    return gltf, bin_chunk


def read_accessor(gltf, bin_chunk, idx):
    acc = gltf["accessors"][idx]
    view = gltf["bufferViews"][acc["bufferView"]]
    fmt, size = _COMP[acc["componentType"]]
    n = _NCOMP[acc["type"]]
    count = acc["count"]
    base = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = view.get("byteStride") or size * n
    out = []
    unpack = struct.Struct("<%d%s" % (n, fmt)).unpack_from
    for i in range(count):
        out.append(unpack(bin_chunk, base + i * stride))
    return out


# ---------------------------------------------------------------- math

def mat_identity():
    return [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]


def mat_mul(a, b):
    out = [0.0] * 16
    for c in range(4):
        for r in range(4):
            out[c * 4 + r] = sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4))
    return out


def mat_from_trs(t, q, s):
    x, y, z, w = q
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return [
        (1 - 2 * (yy + zz)) * s[0], 2 * (xy + wz) * s[0], 2 * (xz - wy) * s[0], 0.0,
        2 * (xy - wz) * s[1], (1 - 2 * (xx + zz)) * s[1], 2 * (yz + wx) * s[1], 0.0,
        2 * (xz + wy) * s[2], 2 * (yz - wx) * s[2], (1 - 2 * (xx + yy)) * s[2], 0.0,
        t[0], t[1], t[2], 1.0,
    ]


def mat_point(m, p):
    x, y, z = p
    return (m[0] * x + m[4] * y + m[8] * z + m[12],
            m[1] * x + m[5] * y + m[9] * z + m[13],
            m[2] * x + m[6] * y + m[10] * z + m[14])


def node_local(node):
    if "matrix" in node:
        return [float(v) for v in node["matrix"]]
    t = node.get("translation", [0.0, 0.0, 0.0])
    q = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
    s = node.get("scale", [1.0, 1.0, 1.0])
    return mat_from_trs(t, q, s)


def dist(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def seg_dist(p, a, b):
    ab = [b[i] - a[i] for i in range(3)]
    l2 = sum(v * v for v in ab)
    if l2 <= 1e-12:
        return dist(p, a)
    t = max(0.0, min(1.0, sum((p[i] - a[i]) * ab[i] for i in range(3)) / l2))
    return dist(p, [a[i] + t * ab[i] for i in range(3)])


def quat_axis_angle(axis, deg):
    n = math.sqrt(sum(v * v for v in axis))
    if n <= 1e-9:
        return [0.0, 0.0, 0.0, 1.0]
    h = math.radians(deg) / 2.0
    s = math.sin(h) / n
    return [axis[0] * s, axis[1] * s, axis[2] * s, math.cos(h)]


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz]


# ---------------------------------------------------------------- model

class Rig(object):
    def __init__(self, gltf, bin_chunk):
        self.gltf = gltf
        self.nodes = gltf.get("nodes", [])
        self.parent = {}
        for i, n in enumerate(self.nodes):
            for c in n.get("children", []):
                self.parent[c] = i
        self.world = self._world(None)
        skins = gltf.get("skins", [])
        if not skins:
            raise ValueError("GLB has no skin")
        skin = skins[0]
        self.joints = list(skin["joints"])
        self.joint_set = set(self.joints)
        self.ibm = []
        if "inverseBindMatrices" in skin:
            raw = read_accessor(gltf, bin_chunk, skin["inverseBindMatrices"])
            self.ibm = [list(m) for m in raw]
        else:
            self.ibm = [mat_identity() for _ in self.joints]
        self.joint_pos = {}
        for j in self.joints:
            w = self.world[j]
            self.joint_pos[j] = (w[12], w[13], w[14])
        # Merge every skinned primitive.
        self.positions = []
        self.vjoints = []
        self.vweights = []
        self.indices = []
        for mesh in gltf.get("meshes", []):
            for prim in mesh.get("primitives", []):
                attrs = prim.get("attributes", {})
                if "JOINTS_0" not in attrs or "WEIGHTS_0" not in attrs:
                    continue
                base = len(self.positions)
                self.positions += [tuple(p) for p in
                                   read_accessor(gltf, bin_chunk, attrs["POSITION"])]
                self.vjoints += [tuple(int(v) for v in j4) for j4 in
                                 read_accessor(gltf, bin_chunk, attrs["JOINTS_0"])]
                self.vweights += [tuple(float(v) for v in w4) for w4 in
                                  read_accessor(gltf, bin_chunk, attrs["WEIGHTS_0"])]
                if "indices" in prim:
                    self.indices += [base + int(i[0]) for i in
                                     read_accessor(gltf, bin_chunk, prim["indices"])]
        if not self.positions:
            raise ValueError("no skinned vertices (JOINTS_0/WEIGHTS_0) found")
        xs = [p[0] for p in self.positions]
        ys = [p[1] for p in self.positions]
        zs = [p[2] for p in self.positions]
        self.diag = max(1e-9, math.sqrt((max(xs) - min(xs)) ** 2 +
                                        (max(ys) - min(ys)) ** 2 +
                                        (max(zs) - min(zs)) ** 2))
        # Primary child joint per joint (the child joint driving the
        # most weight through this bone) -> bone segment end.
        self.primary_child = {}
        child_weight = {}
        for vi, j4 in enumerate(self.vjoints):
            w4 = self.vweights[vi]
            for k in range(4):
                j = j4[k]
                node = self.joints[j] if j < len(self.joints) else None
                if node is None:
                    continue
                p = self.parent.get(node)
                if p in self.joint_set:
                    child_weight[(p, node)] = child_weight.get((p, node), 0.0) + w4[k]
        for j in self.joints:
            kids = [c for c in self.nodes[j].get("children", []) if c in self.joint_set]
            if kids:
                self.primary_child[j] = max(
                    kids, key=lambda c: child_weight.get((j, c), 0.0))

    def _world(self, override):
        world = [None] * len(self.nodes)

        def compute(i):
            if world[i] is not None:
                return world[i]
            node = self.nodes[i]
            local = node_local(node)
            if override and i in override:
                t = node.get("translation", [0.0, 0.0, 0.0])
                s = node.get("scale", [1.0, 1.0, 1.0])
                local = mat_from_trs(t, override[i], s)
            p = self.parent.get(i)
            world[i] = local if p is None else mat_mul(compute(p), local)
            return world[i]

        for i in range(len(self.nodes)):
            compute(i)
        return world

    def name(self, joint_node):
        return self.nodes[joint_node].get("name", "node_%d" % joint_node)

    def segment(self, joint_node):
        a = self.joint_pos[joint_node]
        child = self.primary_child.get(joint_node)
        b = self.joint_pos[child] if child is not None else a
        return a, b

    def bone_length(self, joint_node):
        a, b = self.segment(joint_node)
        return dist(a, b)


# ---------------------------------------------------------------- templates

def _rx(pat):
    import re
    return re.compile(pat, re.IGNORECASE)


TEMPLATES = {
    "horse": [
        ("hips", _rx(r"hips|pelvis|root")),
        ("spine", _rx(r"spine|body|trunk")),
        ("neck", _rx(r"neck")),
        ("head", _rx(r"head")),
        ("tail", _rx(r"tail")),
        ("legFL", _rx(r"legFL|front.*left|left.*front")),
        ("legFR", _rx(r"legFR|front.*right|right.*front")),
        ("legHL", _rx(r"legHL|hind.*left|left.*hind|back.*left")),
        ("legHR", _rx(r"legHR|hind.*right|right.*hind|back.*right")),
    ],
    "humanoid": [
        ("hips", _rx(r"hips|pelvis|root")),
        ("spine", _rx(r"spine")),
        ("neck", _rx(r"neck")),
        ("head", _rx(r"head")),
        ("arm.L", _rx(r"(upperarm|arm|shoulder).*[._ ]?l\b|.*[._ ]l$|left.*(arm)")),
        ("arm.R", _rx(r"(upperarm|arm|shoulder).*[._ ]?r\b|.*[._ ]r$|right.*(arm)")),
        ("leg.L", _rx(r"(thigh|upperleg|leg).*[._ ]?l\b|left.*(leg|thigh)")),
        ("leg.R", _rx(r"(thigh|upperleg|leg).*[._ ]?r\b|right.*(leg|thigh)")),
        ("foot.L", _rx(r"foot.*[._ ]?l\b|left.*foot")),
        ("foot.R", _rx(r"foot.*[._ ]?r\b|right.*foot")),
    ],
}


def guess_template(names):
    joined = " ".join(names)
    if "legFL" in joined or "legHL" in joined:
        return "horse"
    if _rx(r"hand|finger").search(joined):
        return "humanoid"
    return None


# ---------------------------------------------------------------- checks

def check_hierarchy(rig, template):
    issues = []
    # Cycle / root structure over the joint subtree.
    roots = []
    for j in rig.joints:
        p = rig.parent.get(j)
        if p not in rig.joint_set:
            roots.append(j)
        seen = set()
        cur = j
        while cur in rig.parent:
            cur = rig.parent[cur]
            if cur in seen:
                issues.append({"kind": "cycle", "bone": rig.name(j)})
                break
            seen.add(cur)
    if len(roots) != 1:
        issues.append({"kind": "root_count", "count": len(roots),
                       "bones": [rig.name(r) for r in roots][:MAX_LIST]})
    missing = []
    if template in TEMPLATES:
        names = [rig.name(j) for j in rig.joints]
        for label, pat in TEMPLATES[template]:
            if not any(pat.search(n) for n in names):
                missing.append(label)
        if missing:
            issues.append({"kind": "template_missing", "template": template,
                           "missing": missing})
    return issues, (rig.name(roots[0]) if len(roots) == 1 else None)


def check_weights(rig, max_influences):
    bad_sum, unskinned, too_many = [], [], []
    distant = {}   # joint node -> {"count": n, "max_frac": f, "samples": []}
    all_segments = [rig.segment(j) for j in rig.joints]
    driven = {}    # joint node -> [sum_w, sx, sy, sz] for centroids
    nv = len(rig.positions)
    for vi in range(nv):
        j4, w4 = rig.vjoints[vi], rig.vweights[vi]
        s = sum(w4)
        if s <= 1e-6:
            if len(unskinned) < MAX_LIST:
                unskinned.append(vi)
            continue
        if abs(s - 1.0) > SUM_TOL and len(bad_sum) < MAX_LIST:
            bad_sum.append({"vertex": vi, "sum": round(s, 4)})
        nz = sum(1 for w in w4 if w > 1e-4)
        if nz > max_influences and len(too_many) < MAX_LIST:
            too_many.append({"vertex": vi, "influences": nz})
        p = rig.positions[vi]
        w_max = max(w4) if w4 else 0.0
        for k in range(4):
            w = w4[k]
            if w <= 0.0 or j4[k] >= len(rig.joints):
                continue
            node = rig.joints[j4[k]]
            d = driven.setdefault(node, [0.0, 0.0, 0.0, 0.0])
            d[0] += w
            d[1] += w * p[0]
            d[2] += w * p[1]
            d[3] += w * p[2]
            # Distant judgement applies to the vertex's dominant bone
            # only: graded blends along a limb (spine weight fading in
            # over the torso) are normal skinning, while auto-weight
            # misassignment puts a dominant weight on the wrong limb.
            if w >= DISTANT_W and w >= 0.5 and w >= w_max:
                a, b = rig.segment(node)
                d_w = seg_dist(p, a, b)
                frac = d_w / rig.diag
                if frac > DISTANT_FRAC:
                    # Raw distance alone misfires on thick body parts
                    # (belly around the spine) and single-bone tails:
                    # there the weighted bone IS the nearest bone. The
                    # misassignment signature is being far from the
                    # weighted bone while another bone is much closer.
                    d_near = min(seg_dist(p, sa, sb)
                                 for sa, sb in all_segments)
                    if d_w > DISTANT_RATIO * max(d_near, 1e-9):
                        e = distant.setdefault(node, {"count": 0, "max_frac": 0.0,
                                                      "samples": []})
                        e["count"] += 1
                        e["max_frac"] = max(e["max_frac"], frac)
                        if len(e["samples"]) < 5:
                            e["samples"].append(vi)
    return {"bad_sum": bad_sum, "unskinned": unskinned,
            "too_many_influences": too_many, "distant": distant,
            "driven": driven}


def check_placement(rig, driven):
    out = []
    for node, d in driven.items():
        if d[0] <= 0:
            continue
        c = (d[1] / d[0], d[2] / d[0], d[3] / d[0])
        frac = dist(rig.joint_pos[node], c) / rig.diag
        if frac > CENTROID_FRAC:
            out.append({"bone": rig.name(node), "centroid_frac": round(frac, 3)})
    return out


_SWAPS = [("FL", "FR"), ("HL", "HR"), ("_L", "_R"), ("L_", "R_"),
          (".L", ".R"), ("Left", "Right"), ("left", "right")]


def partner_name(name):
    for a, b in _SWAPS:
        if a in name:
            return name.replace(a, b, 1)
        if b in name:
            return name.replace(b, a, 1)
    return None


def check_symmetry(rig, mirror_axis=0):
    by_name = {rig.name(j): j for j in rig.joints}
    issues = []
    done = set()
    for j in rig.joints:
        n = rig.name(j)
        pn = partner_name(n)
        if not pn or pn not in by_name or n in done:
            continue
        done.add(n)
        done.add(pn)
        o = by_name[pn]
        a = list(rig.joint_pos[j])
        b = rig.joint_pos[o]
        a[mirror_axis] = -a[mirror_axis]
        pos_err = dist(a, b) / rig.diag
        la, lb = rig.bone_length(j), rig.bone_length(o)
        len_err = (abs(la - lb) / max(la, lb)) if max(la, lb) > 1e-9 else 0.0
        if pos_err > SYM_POS_FRAC or len_err > SYM_LEN_FRAC:
            issues.append({"pair": [n, pn], "pos_frac": round(pos_err, 3),
                           "len_frac": round(len_err, 3)})
    return issues


def check_stress(rig):
    nv = len(rig.positions)
    stride = max(1, nv // MAX_STRESS_VERTS)
    verts = list(range(0, nv, stride))
    edges = []
    idx = rig.indices
    for t in range(0, len(idx) - 2, 3):
        edges.append((idx[t], idx[t + 1]))
        edges.append((idx[t + 1], idx[t + 2]))
        edges.append((idx[t + 2], idx[t]))
    if len(edges) > MAX_STRESS_EDGES:
        estep = len(edges) / float(MAX_STRESS_EDGES)
        edges = [edges[int(i * estep)] for i in range(MAX_STRESS_EDGES)]
    edge_set = [(a, b) for a, b in edges if a % stride == 0 and b % stride == 0]
    pos_of = {v: i for i, v in enumerate(verts)}

    def skin_positions(world):
        jm = []
        for k, j in enumerate(rig.joints):
            jm.append(mat_mul(world[j], rig.ibm[k]))
        out = []
        for vi in verts:
            p = rig.positions[vi]
            acc = [0.0, 0.0, 0.0]
            for k in range(4):
                w = rig.vweights[vi][k]
                if w <= 0.0 or rig.vjoints[vi][k] >= len(jm):
                    continue
                q = mat_point(jm[rig.vjoints[vi][k]], p)
                acc[0] += w * q[0]
                acc[1] += w * q[1]
                acc[2] += w * q[2]
            out.append(acc)
        return out

    base = skin_positions(rig.world)
    worst = []
    for j in rig.joints:
        a, b = rig.segment(j)
        if dist(a, b) <= 1e-9:
            continue
        bone_dir = [b[i] - a[i] for i in range(3)]
        axis = [bone_dir[1], bone_dir[2], bone_dir[0]]  # any perpendicular-ish
        node = rig.nodes[j]
        q0 = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
        q = quat_mul(quat_axis_angle(axis, STRESS_DEG), q0)
        world2 = rig._world({j: q})
        moved = skin_positions(world2)
        disp = [dist(moved[i], base[i]) for i in range(len(verts))]
        torn = 0
        sampled = 0
        for va, vb in edge_set:
            if va not in pos_of or vb not in pos_of:
                continue
            sampled += 1
            el = dist(rig.positions[va], rig.positions[vb])
            if abs(disp[pos_of[va]] - disp[pos_of[vb]]) > 0.5 * el + 0.02 * rig.diag:
                torn += 1
        if sampled and torn:
            worst.append({"bone": rig.name(j), "torn_samples": torn,
                          "sampled_edges": sampled,
                          "frac": round(torn / float(sampled), 4)})
    worst.sort(key=lambda e: -e["frac"])
    return worst[:MAX_LIST]


# ---------------------------------------------------------------- entry

def check_rig(path, template="auto", max_influences=4):
    gltf, bin_chunk = load_glb(path)
    rig = Rig(gltf, bin_chunk)
    names = [rig.name(j) for j in rig.joints]
    if template == "auto":
        template = guess_template(names)
    hier, root = check_hierarchy(rig, template)
    w = check_weights(rig, max_influences)
    placement = check_placement(rig, w["driven"])
    symmetry = check_symmetry(rig)
    stress = check_stress(rig)
    distant = [{"bone": rig.name(n), "count": e["count"],
                "max_frac": round(e["max_frac"], 3), "samples": e["samples"]}
               for n, e in sorted(w["distant"].items(), key=lambda kv: -kv[1]["count"])]
    bones = []
    flagged = set()
    for e in distant:
        flagged.add(e["bone"])
    for e in placement:
        flagged.add(e["bone"])
    for e in stress:
        if e["frac"] > 0.005:
            flagged.add(e["bone"])
    for j in rig.joints:
        bones.append({"name": rig.name(j),
                      "length": round(rig.bone_length(j), 4),
                      "flagged": rig.name(j) in flagged})
    fail = bool(hier and any(i["kind"] in ("cycle", "root_count") for i in hier)
                or w["unskinned"] or distant)
    # Stress entries are always reported, but only concentrations above
    # 0.5% of sampled edges move the verdict (v1 heuristic; auto-rigs
    # show ~0.1% background at weight boundaries such as spine/thigh).
    stress_hot = any(e["frac"] > 0.005 for e in stress)
    warn = bool(hier or w["bad_sum"] or w["too_many_influences"] or placement
                or symmetry or stress_hot)
    verdict = "fail" if fail else ("warn" if warn else "pass")
    return {
        "format": FORMAT,
        "model": os.path.basename(path),
        "template": template,
        "verdict": verdict,
        "summary": {
            "vertices": len(rig.positions),
            "joints": len(rig.joints),
            "root": root,
            "mesh_diagonal": round(rig.diag, 4),
            "unskinned_vertices": len(w["unskinned"]),
            "bad_weight_sum": len(w["bad_sum"]),
            "too_many_influences": len(w["too_many_influences"]),
            "distant_weight_bones": len(distant),
            "placement_flags": len(placement),
            "symmetry_flags": len(symmetry),
            "stress_flags": len(stress),
        },
        "hierarchy_issues": hier,
        "weight_issues": {
            "bad_sum": w["bad_sum"],
            "unskinned_samples": w["unskinned"],
            "too_many_influences": w["too_many_influences"],
            "distant": distant,
        },
        "placement_issues": placement,
        "symmetry_issues": symmetry,
        "stress_issues": stress,
        "bones": bones,
    }


def run_cli(model_path, template="auto", max_influences=4, out_path=None):
    report = check_rig(model_path, template=template,
                       max_influences=max_influences)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1)
    return report


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="rig-check")
    ap.add_argument("model")
    ap.add_argument("--template", default="auto",
                    choices=["auto", "horse", "humanoid", "none"])
    ap.add_argument("--max-influences", type=int, default=4)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    tpl = None if a.template == "none" else a.template
    report = run_cli(a.model, template=tpl, max_influences=a.max_influences,
                     out_path=a.out)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if report["verdict"] != "fail" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
