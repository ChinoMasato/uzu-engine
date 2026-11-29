"""Unit tests for ai_loop/rig_check.py (B-1810).

Synthetic GLBs are built in-test: a small bone chain (hips -> spine,
plus a mirrored leg pair) and a strip of vertices. The good rig must
pass; each defect case mutates one thing and must be caught.
"""

import json
import os
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
AI_LOOP = os.path.dirname(HERE)
if AI_LOOP not in sys.path:
    sys.path.insert(0, AI_LOOP)

import rig_check


def _pack(fmt, values):
    return struct.pack("<%d%s" % (len(values), fmt), *values)


class GlbBuilder:
    def __init__(self):
        self.bin = bytearray()
        self.views = []
        self.accessors = []

    def add(self, payload, comp, typ, count):
        while len(self.bin) % 4:
            self.bin.append(0)
        off = len(self.bin)
        self.bin += payload
        self.views.append({"buffer": 0, "byteOffset": off, "byteLength": len(payload)})
        self.accessors.append({"bufferView": len(self.views) - 1,
                               "componentType": comp, "type": typ, "count": count})
        return len(self.accessors) - 1


def build_glb(path, bones, verts, weights, joints4, indices=None):
    """bones: [(name, parent_index_or_None, (tx, ty, tz))] translations only.
    verts: [(x, y, z)]; weights/joints4: per-vertex 4-tuples."""
    b = GlbBuilder()
    pos_acc = b.add(b"".join(_pack("f", list(v)) for v in verts), 5126, "VEC3", len(verts))
    j_acc = b.add(b"".join(_pack("B", list(j)) for j in joints4), 5121, "VEC4", len(verts))
    w_acc = b.add(b"".join(_pack("f", list(w)) for w in weights), 5126, "VEC4", len(verts))
    idx_acc = None
    if indices:
        idx_acc = b.add(_pack("H", indices), 5123, "SCALAR", len(indices))
    # World positions (translations compose additively in this fixture).
    world = []
    for i, (name, parent, t) in enumerate(bones):
        if parent is None:
            world.append(list(t))
        else:
            world.append([world[parent][k] + t[k] for k in range(3)])
    ibm_payload = b""
    for (x, y, z) in world:
        ibm_payload += _pack("f", [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -x, -y, -z, 1])
    ibm_acc = b.add(ibm_payload, 5126, "MAT4", len(bones))

    nodes = []
    for i, (name, parent, t) in enumerate(bones):
        node = {"name": name, "translation": list(t)}
        kids = [k for k, (_, p, _) in enumerate(bones) if p == i]
        if kids:
            node["children"] = kids
        nodes.append(node)
    prim = {"attributes": {"POSITION": pos_acc, "JOINTS_0": j_acc, "WEIGHTS_0": w_acc}}
    if idx_acc is not None:
        prim["indices"] = idx_acc
    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": nodes,
        "meshes": [{"primitives": [prim]}],
        "skins": [{"joints": list(range(len(bones))),
                   "inverseBindMatrices": ibm_acc, "skeleton": 0}],
        "bufferViews": b.views,
        "accessors": b.accessors,
        "buffers": [{"byteLength": len(b.bin)}],
    }
    js = json.dumps(gltf).encode("utf-8")
    while len(js) % 4:
        js += b" "
    bin_chunk = bytes(b.bin)
    while len(bin_chunk) % 4:
        bin_chunk += b"\0"
    total = 12 + 8 + len(js) + 8 + len(bin_chunk)
    out = struct.pack("<III", 0x46546C67, 2, total)
    out += struct.pack("<II", len(js), 0x4E4F534A) + js
    out += struct.pack("<II", len(bin_chunk), 0x004E4942) + bin_chunk
    with open(path, "wb") as f:
        f.write(out)


# Bone indices: 0 hips, 1 spine, 2 legL_upper, 3 legR_upper
BONES = [
    ("hips", None, (0.0, 1.0, 0.0)),
    ("spine", 0, (0.0, 0.3, 0.0)),
    ("legL_upper", 0, (0.15, -0.1, 0.0)),
    ("legR_upper", 0, (-0.15, -0.1, 0.0)),
]


def good_model():
    verts, weights, joints4, indices = [], [], [], []
    # Body strip around hips/spine (x +-0.05, y 0.95..1.55).
    # JOINTS_0 is (0,1,2,3) everywhere; weights are indexed by bone.
    for i, y in enumerate([0.95, 1.1, 1.25, 1.4, 1.55]):
        for x in (-0.05, 0.05):
            verts.append((x, y, 0.0))
            w_spine = min(1.0, max(0.0, (y - 1.0) / 0.5))
            weights.append((1.0 - w_spine, w_spine, 0.0, 0.0))
            joints4.append((0, 1, 2, 3))
    # Legs: short strips under each leg bone.
    for bone, x in ((2, 0.15), (3, -0.15)):
        for y in (0.85, 0.7):
            verts.append((x, y, 0.0))
            w = [0.0, 0.0, 0.0, 0.0]
            w[bone] = 1.0
            weights.append(tuple(w))
            joints4.append((0, 1, 2, 3))
    for t in range(0, len(verts) - 2):
        indices += [t, t + 1, t + 2]
    return verts, weights, joints4, indices


class RigCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def run_check(self, bones=BONES, model=None, **kw):
        verts, weights, joints4, indices = model or good_model()
        path = os.path.join(self.tmp, "m.glb")
        build_glb(path, bones, verts, weights, joints4, indices)
        return rig_check.check_rig(path, **kw)

    def test_good_rig_passes(self):
        r = self.run_check(template=None)
        self.assertEqual(r["verdict"], "pass", json.dumps(r, indent=1))
        self.assertEqual(r["summary"]["joints"], 4)
        self.assertEqual(r["summary"]["root"], "hips")

    def test_distant_weight_detected(self):
        verts, weights, joints4, indices = good_model()
        # Vertex 10 is on the left leg; weight it fully to the right leg
        # (bone index 3, JOINTS_0 is (0,1,2,3)).
        weights[10] = (0.0, 0.0, 0.0, 1.0)
        r = self.run_check(template=None, model=(verts, weights, joints4, indices))
        self.assertEqual(r["verdict"], "fail")
        bones = [e["bone"] for e in r["weight_issues"]["distant"]]
        self.assertIn("legR_upper", bones)

    def test_unskinned_vertex_detected(self):
        verts, weights, joints4, indices = good_model()
        weights[0] = (0.0, 0.0, 0.0, 0.0)
        r = self.run_check(template=None, model=(verts, weights, joints4, indices))
        self.assertEqual(r["verdict"], "fail")
        self.assertGreaterEqual(r["summary"]["unskinned_vertices"], 1)

    def test_bad_weight_sum_detected(self):
        verts, weights, joints4, indices = good_model()
        weights[1] = (0.3, 0.2, 0.0, 0.0)
        r = self.run_check(template=None, model=(verts, weights, joints4, indices))
        self.assertGreaterEqual(r["summary"]["bad_weight_sum"], 1)

    def test_too_many_influences_detected(self):
        verts, weights, joints4, indices = good_model()
        weights[2] = (0.4, 0.3, 0.3, 0.0)
        r = self.run_check(template=None, max_influences=2,
                           model=(verts, weights, joints4, indices))
        self.assertGreaterEqual(r["summary"]["too_many_influences"], 1)

    def test_asymmetry_detected(self):
        bones = [list(b) for b in BONES]
        bones[3] = ("legR_upper", 0, (-0.30, -0.1, 0.0))  # not mirrored
        bones = [tuple(b) for b in bones]
        r = self.run_check(bones=bones, template=None)
        self.assertGreaterEqual(r["summary"]["symmetry_flags"], 1)

    def test_template_missing_detected(self):
        r = self.run_check(template="horse")
        kinds = [i["kind"] for i in r["hierarchy_issues"]]
        self.assertIn("template_missing", kinds)


if __name__ == "__main__":
    unittest.main()
