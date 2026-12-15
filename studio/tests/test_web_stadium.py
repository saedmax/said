"""Checks the exported web stadium (football-web/assets/stadium.json) without Blender.

The GLB is parsed with the standard library only, so this runs on any Python.
It checks what the game depends on: named meshes, goal posts / crossbar / net
where src/consts.js and ball.js expect them, boards and pitch extents, the
emissive Lamp material, the open camera side, budgets and texture formats.

Rebuild the asset with:
    python studio/blender/web/build_web_stadium.py football-web/assets/stadium.json
"""
import base64
import json
import os
import struct

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ASSET = os.path.join(ROOT, "football-web", "assets", "stadium.json")

# football-web/src/consts.js
HALF_X, HALF_Y = 16.0, 10.0
BOARD_X, BOARD_Y, BOARD_H = 18.0, 11.5, 0.9
GOAL_HALF_W, GOAL_H, POST_R, GOAL_DEPTH = 1.6, 1.6, 0.06, 1.3
EPS = 0.01
COMPONENTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
FMT = {5126: "f", 5125: "I", 5123: "H", 5121: "B"}

pytestmark = pytest.mark.skipif(not os.path.exists(ASSET), reason="stadium.json not built")


class Glb:
    def __init__(self, data):
        magic, version, _length = struct.unpack_from("<4sII", data, 0)
        assert magic == b"glTF" and version == 2
        off, self.json, self.bin = 12, None, b""
        while off < len(data):
            clen, ctype = struct.unpack_from("<II", data, off)
            chunk = data[off + 8: off + 8 + clen]
            if ctype == 0x4E4F534A:
                self.json = json.loads(chunk)
            elif ctype == 0x004E4942:
                self.bin = chunk
            off += 8 + clen

    def accessor(self, i):
        acc = self.json["accessors"][i]
        view = self.json["bufferViews"][acc["bufferView"]]
        n = COMPONENTS[acc["type"]]
        fmt = FMT[acc["componentType"]]
        size = struct.calcsize(fmt)
        stride = view.get("byteStride", size * n)
        start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        return [struct.unpack_from("<" + fmt * n, self.bin, start + k * stride) for k in range(acc["count"])]

    def node(self, name):
        for n in self.json["nodes"]:
            if n.get("name") == name:
                return n
        raise KeyError(name)

    def world_positions(self, name):
        """Vertex positions of a top-level node's mesh, in world (three.js) coordinates."""
        n = self.node(name)
        t = n.get("translation", [0, 0, 0])
        q = n.get("rotation", [0, 0, 0, 1])
        s = n.get("scale", [1, 1, 1])
        pts = []
        for prim in self.json["meshes"][n["mesh"]]["primitives"]:
            for p in self.accessor(prim["attributes"]["POSITION"]):
                v = rotate(q, (p[0] * s[0], p[1] * s[1], p[2] * s[2]))
                pts.append((v[0] + t[0], v[1] + t[1], v[2] + t[2]))
        return pts

    def triangles(self):
        tris = 0
        for n in self.json["nodes"]:
            if "mesh" not in n:
                continue
            for prim in self.json["meshes"][n["mesh"]]["primitives"]:
                acc = prim.get("indices", prim["attributes"]["POSITION"])
                tris += self.json["accessors"][acc]["count"] // 3
        return tris


def rotate(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    # v + 2w(q x v) + 2 q x (q x v)
    cx, cy, cz = y * vz - z * vy, z * vx - x * vz, x * vy - y * vx
    cx2, cy2, cz2 = y * cz - z * cy, z * cx - x * cz, x * cy - y * cx
    return (vx + 2 * (w * cx + cx2), vy + 2 * (w * cy + cy2), vz + 2 * (w * cz + cz2))


def bounds(pts):
    return [(min(p[i] for p in pts), max(p[i] for p in pts)) for i in range(3)]


def image_size(blob, mime):
    if mime == "image/png":
        return struct.unpack(">II", blob[16:24])
    i = 2
    while i < len(blob):
        marker, length = blob[i + 1], struct.unpack(">H", blob[i + 2:i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", blob[i + 5:i + 9])
            return w, h
        i += 2 + length
    raise ValueError("no JPEG SOF marker")


@pytest.fixture(scope="module")
def glb():
    with open(ASSET, encoding="utf-8") as f:
        doc = json.load(f)
    assert doc["format"] == "glb-base64"
    return Glb(base64.b64decode(doc["data"]))


def test_json_under_size_budget():
    assert os.path.getsize(ASSET) <= 6 * 1024 * 1024


def test_named_meshes_exist(glb):
    names = {n.get("name") for n in glb.json["nodes"]}
    meshes = {m.get("name") for m in glb.json["meshes"]}
    for want in ("Pitch", "Boards", "NetPlusX", "NetMinusX", "GoalPlusX", "GoalMinusX", "Floodlights"):
        assert want in names and want in meshes, want


def test_triangle_budget(glb):
    assert glb.triangles() < 150_000


@pytest.mark.parametrize("name,side", [("GoalPlusX", 1), ("GoalMinusX", -1)])
def test_goal_posts_and_crossbar_match_consts(glb, name, side):
    pts = glb.world_positions(name)
    line = [p for p in pts if abs(p[0] - side * HALF_X) <= POST_R + EPS]
    # posts (above the ground sleeve) and the rounded top corners
    posts = [p for p in line if 0.06 < p[1] and abs(p[2]) > GOAL_HALF_W - 0.05]
    assert posts, "no post vertices on the goal line"
    # posts: inner face at |z| = 1.6, outer face at 1.66 + 0.06 (three z = game y)
    assert min(abs(p[2]) for p in posts) == pytest.approx(GOAL_HALF_W, abs=EPS)
    assert max(abs(p[2]) for p in posts) == pytest.approx(GOAL_HALF_W + 2 * POST_R, abs=EPS)
    for s in (-1, 1):
        cz = [p[2] for p in posts if p[2] * s > 0]
        assert (min(cz) + max(cz)) / 2 == pytest.approx(s * (GOAL_HALF_W + POST_R), abs=EPS)
    # crossbar underside at 1.6, top at 1.72
    bar = [p for p in line if abs(p[2]) < GOAL_HALF_W - 0.1]
    assert min(p[1] for p in bar) == pytest.approx(GOAL_H, abs=EPS)
    assert max(p[1] for p in bar) == pytest.approx(GOAL_H + 2 * POST_R, abs=EPS)
    # nothing pokes out in front of the posts (the 5 cm ground collar is 1.35x the post radius)
    assert min(p[0] * side for p in pts) >= HALF_X - 1.4 * POST_R


@pytest.mark.parametrize("name,side", [("NetPlusX", 1), ("NetMinusX", -1)])
def test_nets_fill_the_physics_box(glb, name, side):
    (x0, x1), (y0, y1), (z0, z1) = bounds(glb.world_positions(name))
    lo, hi = sorted((side * HALF_X, side * (HALF_X + GOAL_DEPTH)))
    assert lo - EPS <= x0 and x1 <= hi + EPS
    assert abs(x1 - x0) > GOAL_DEPTH - 0.1
    assert y0 >= -EPS and y1 <= GOAL_H + POST_R + EPS
    assert z1 <= GOAL_HALF_W + POST_R + EPS and z0 >= -(GOAL_HALF_W + POST_R) - EPS
    assert len(glb.world_positions(name)) > 500  # dense enough to ripple


def test_boards_and_pitch_extents(glb):
    (x0, x1), (y0, y1), (z0, z1) = bounds(glb.world_positions("Pitch"))
    assert (x0, x1) == (pytest.approx(-BOARD_X), pytest.approx(BOARD_X))
    assert (z0, z1) == (pytest.approx(-BOARD_Y), pytest.approx(BOARD_Y))
    assert y0 == pytest.approx(0) and y1 == pytest.approx(0)
    pts = glb.world_positions("Boards")
    (bx0, bx1), (by0, by1), _ = bounds([p for p in pts if p[1] > 0.3])
    assert by1 == pytest.approx(BOARD_H, abs=EPS)
    # nothing of the boards inside the playing area
    inner = [p for p in pts if abs(p[0]) < BOARD_X - EPS and abs(p[2]) < BOARD_Y - EPS]
    assert not inner
    assert bx1 == pytest.approx(-bx0) and bx1 < BOARD_X + 0.3


def test_camera_side_is_open(glb):
    """No stand or roof on the TV camera side (three +z); far stand beyond the far boards."""
    for n in glb.json["nodes"]:
        name = n.get("name", "")
        if not name.startswith(("Stand_", "Roof_")):
            continue
        (x0, x1), _, (z0, z1) = bounds(glb.world_positions(name))
        if name.endswith("_Far"):
            assert z1 < -BOARD_Y
        else:  # end stands stay behind the goal-end boards
            assert min(abs(x0), abs(x1)) > BOARD_X
        assert z1 < 16.0, f"{name} reaches toward the TV camera"


def test_lamp_material_is_emissive_and_used(glb):
    mats = glb.json["materials"]
    idx = [i for i, m in enumerate(mats) if m.get("name") == "Lamp"]
    assert idx, "no Lamp material"
    lamp = mats[idx[0]]
    assert min(lamp.get("emissiveFactor", [0, 0, 0])) > 0.5
    fl = glb.json["meshes"][glb.node("Floodlights")["mesh"]]
    assert any(p.get("material") == idx[0] for p in fl["primitives"])


def test_net_material_is_masked_and_double_sided(glb):
    mats = {m["name"]: m for m in glb.json["materials"]}
    assert mats["M_Net"]["alphaMode"] == "MASK" and mats["M_Net"]["doubleSided"]
    assert mats["M_Crowd"]["alphaMode"] == "MASK"


def test_textures_are_jpeg_unless_alpha_and_at_most_2048(glb):
    alpha_images = set()
    for m in glb.json["materials"]:
        if m.get("alphaMode") in ("MASK", "BLEND"):
            tex = m["pbrMetallicRoughness"]["baseColorTexture"]["index"]
            alpha_images.add(glb.json["textures"][tex]["source"])
    for i, im in enumerate(glb.json["images"]):
        view = glb.json["bufferViews"][im["bufferView"]]
        blob = glb.bin[view.get("byteOffset", 0): view.get("byteOffset", 0) + view["byteLength"]]
        if i not in alpha_images:
            assert im["mimeType"] == "image/jpeg", im.get("name")
        w, h = image_size(blob, im["mimeType"])
        assert max(w, h) <= 2048 and w & (w - 1) == 0 and h & (h - 1) == 0, (im.get("name"), w, h)
