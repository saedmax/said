"""Checks on football-web/assets/footballer.json (built by studio/blender/web/build_footballer.py).

Standard library only for the asset checks (the GLB is parsed by hand), so they run
on any Python; the footballer_core unit checks need numpy.
"""
import base64
import json
import os
import struct
import sys

import pytest

STUDIO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(os.path.dirname(STUDIO), "football-web", "assets")
FOOTBALLER = os.path.join(ASSETS, "footballer.json")
XBOT = os.path.join(ASSETS, "player.json")

KIT_MATERIALS = {"Shirt", "Shorts", "Socks", "Boots", "Skin", "Hair"}
CLIPS = {"idle", "walk", "run"}
TRI_BUDGET = 25000
MAX_JSON_BYTES = 5_000_000

pytestmark = pytest.mark.skipif(not os.path.exists(FOOTBALLER), reason="footballer.json not built")


def load_glb(path):
    with open(path) as f:
        doc = json.load(f)
    data = base64.b64decode(doc["data"])
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    assert magic == b"glTF" and version == 2 and length == len(data)
    off, js, blob = 12, None, b""
    while off < length:
        clen, ctype = struct.unpack_from("<I4s", data, off)
        chunk = data[off + 8:off + 8 + clen]
        if ctype == b"JSON":
            js = json.loads(chunk)
        elif ctype == b"BIN\x00":
            blob = chunk
        off += 8 + clen
    return doc, js, blob


@pytest.fixture(scope="module")
def foot():
    return load_glb(FOOTBALLER)


@pytest.fixture(scope="module")
def xbot():
    if not os.path.exists(XBOT):
        pytest.skip("player.json missing")
    return load_glb(XBOT)


def joint_names(js):
    return [js["nodes"][j]["name"] for j in js["skins"][0]["joints"]]


def clip_durations(js):
    return {a["name"]: max(js["accessors"][s["input"]]["max"][0] for s in a["samplers"])
            for a in js.get("animations", [])}


def test_wrapper_format_and_size(foot):
    doc = foot[0]
    assert doc["format"] == "glb-base64"
    assert os.path.getsize(FOOTBALLER) < MAX_JSON_BYTES


def test_same_mixamo_bones_as_the_x_bot(foot, xbot):
    names = joint_names(foot[1])
    assert all(n.startswith("mixamorig:") for n in names)
    assert set(names) == set(joint_names(xbot[1]))
    assert len(foot[1]["skins"]) == 1


def test_same_rest_pose_and_hips_height(foot, xbot):
    def trs(js):
        return {n["name"]: (n.get("translation"), n.get("rotation"), n.get("scale"))
                for n in js["nodes"] if n.get("name", "").startswith("mixamorig:")}
    a, b = trs(foot[1]), trs(xbot[1])
    for name, t in b.items():  # joint transforms are copied verbatim from the X Bot
        assert a[name] == t, name
    arm = lambda js: next(n for n in js["nodes"] if n.get("name") == "Armature")  # noqa: E731
    assert arm(foot[1]).get("scale") == arm(xbot[1]).get("scale")


def test_kit_material_names(foot):
    names = {m["name"] for m in foot[1]["materials"]}
    assert KIT_MATERIALS <= names
    used = {foot[1]["materials"][p["material"]]["name"] for m in foot[1]["meshes"] for p in m["primitives"]}
    assert KIT_MATERIALS <= used


def test_original_clips_kept(foot, xbot):
    got, want = clip_durations(foot[1]), clip_durations(xbot[1])
    assert CLIPS <= set(got)
    for c in CLIPS:
        assert got[c] == pytest.approx(want[c], abs=1e-6), c


def test_triangle_budget(foot):
    js = foot[1]
    tris = 0
    for m in js["meshes"]:
        for p in m["primitives"]:
            assert p.get("mode", 4) == 4
            tris += js["accessors"][p["indices"]]["count"] // 3
    assert 5000 < tris < TRI_BUDGET


def test_every_mesh_is_skinned_with_uvs(foot):
    js = foot[1]
    skinned_nodes = [n for n in js["nodes"] if "mesh" in n]
    assert skinned_nodes and all("skin" in n for n in skinned_nodes)
    for m in js["meshes"]:
        for p in m["primitives"]:
            a = p["attributes"]
            assert {"POSITION", "NORMAL", "TEXCOORD_0", "JOINTS_0", "WEIGHTS_0"} <= set(a), m["name"]


def test_shirt_back_number_rect_is_on_the_back_panel(foot):
    shirt = next(m for m in foot[1]["materials"] if m["name"] == "Shirt")
    u0, v0, u1, v1 = shirt["extras"]["backNumberRect"]
    assert 0.5 <= u0 < u1 <= 1.0 and 0.0 <= v0 < v1 <= 0.75


# ------------------------------------------------------------ footballer_core
@pytest.fixture(scope="module")
def core():
    pytest.importorskip("numpy")
    sys.path.insert(0, os.path.join(STUDIO, "blender", "web"))
    import footballer_core
    return footballer_core


def test_back_panel_reads_upright_from_behind(core):
    # seen from behind, the player's right (-x) is on the viewer's right: larger u
    u_left, _ = core.shirt_panel_uv((0.1, 0.1, 1.3), back=True)
    u_right, _ = core.shirt_panel_uv((-0.1, 0.1, 1.3), back=True)
    _, v_low = core.shirt_panel_uv((0.0, 0.1, 1.0), back=True)
    _, v_high = core.shirt_panel_uv((0.0, 0.1, 1.4), back=True)
    assert 0.5 <= u_left < u_right <= 1.0 and v_low < v_high


def test_segment_map_carries_joints(core):
    import numpy as np
    m = core.segment_map((0, 0, 1), (0, 0, 0.5), (0.1, 0, 1.1), (0.2, 0, 0.5), perp=0.9)
    for src, dst in (((0, 0, 1), (0.1, 0, 1.1)), ((0, 0, 0.5), (0.2, 0, 0.5))):
        assert np.allclose((m @ np.r_[src, 1])[:3], dst)


def test_kit_regions(core):
    assert core.region_of((0.0, -0.1, 1.2), 0.0, 0.0) == "shirt"
    assert core.region_of((0.1, 0.0, 0.8), 0.0, 0.0) == "shorts"
    assert core.region_of((0.08, 0.0, 0.3), 0.0, 0.0) == "socks"
    assert core.region_of((0.08, -0.1, 0.03), 0.0, 0.0) == "boots"
    assert core.region_of((0.6, 0.05, 1.44), 1.0, 0.0) == "skin"      # forearm below the sleeve
    assert core.region_of((0.0, 0.0, 1.80), 0.0, 1.0) == "hair"
    assert core.region_of((0.0, -0.11, 1.70), 0.0, 1.0) == "skin"     # face
