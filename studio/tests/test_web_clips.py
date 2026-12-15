"""Checks for the Three.js football clips built by studio/blender/web/build_clips.py.

The delivered football-web/assets/clips.json is checked with plain numpy
(forward kinematics + linear-blend skinning of the X Bot feet straight from
the GLB), so these run on any Python with numpy. The last test re-measures
with real Blender when the `bpy` wheel is importable (skipped otherwise):
    /tmp/bpyenv/bin/python -m pytest studio/tests/test_web_clips.py
Rebuild the clips with:
    /tmp/bpyenv/bin/python studio/blender/web/build_clips.py
"""
import json
import math
import os
import sys

import pytest

np = pytest.importorskip("numpy")

STUDIO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(STUDIO, "blender", "web")
sys.path.insert(0, WEB)
import clip_core as core  # noqa: E402
import clip_poses  # noqa: E402
import glb_io  # noqa: E402

ASSETS = os.path.join(os.path.dirname(STUDIO), "football-web", "assets")
CLIPS_JSON = os.path.join(ASSETS, "clips.json")
META_JSON = os.path.join(ASSETS, "clips_meta.json")
PLAYER_JSON = os.path.join(ASSETS, "footballer.json")
FPS = 30
NAMES = set(clip_poses.EXPECTED)

needs_clips = pytest.mark.skipif(not os.path.exists(CLIPS_JSON), reason="clips.json not built")


@pytest.fixture(scope="module")
def delivered():
    doc, binary = glb_io.load_json_glb(CLIPS_JSON)
    return doc, binary, glb_io.Skeleton(doc, binary)


@pytest.fixture(scope="module")
def meta():
    with open(META_JSON, encoding="utf-8") as fh:
        return {c["name"]: c for c in json.load(fh)["clips"]}


@pytest.fixture(scope="module")
def sampled(delivered):
    """Per clip: per frame foot joints, Hips and skinned foot vertices (metres, Y up)."""
    doc, binary, skel = delivered
    verts = glb_io.foot_vertices(doc, binary, skel)
    out = {}
    for name in NAMES:
        n = int(round(skel.duration(name) * FPS))
        rows = []
        for f in range(n + 1):
            w = skel.world_pose(name, f / FPS)
            joints = {k: w[skel.index["mixamorig:" + k]][:3, 3] for k in
                      ("Hips", "LeftFoot", "LeftToeBase", "LeftToe_End", "RightFoot", "RightToeBase", "RightToe_End")}
            feet = glb_io.skin_positions(doc, binary, skel, w, verts)
            rows.append((joints, float(feet[:, 1].min())))
        out[name] = rows
    return out


# ------------------------------------------------------------ pure math ----
def test_op_swings_direction_toward_target():
    q = core.bone_delta("LeftUpLeg", [("D", "F", 90)])
    m = glb_io.quat_to_mat(np.array([q[1], q[2], q[3], q[0]]))
    np.testing.assert_allclose(m @ np.array(core.DIRS["D"]), core.DIRS["F"], atol=1e-9)


def test_mirror_swaps_sides_and_offsets():
    p = {"LeftArm": [("D", "OUT", 30), ("U", "L", 5)], "_off": (1, 20, -3)}
    m = core.mirror_pose(p)
    assert m["RightArm"] == [("D", "OUT", 30), ("U", "R", 5)]
    assert m["_off"] == (1, -20, -3)


def test_spline_hits_keys_and_loops():
    times, vals = [0.0, 0.5, 1.0], [np.array([0.0]), np.array([2.0]), np.array([0.0])]
    assert core.spline(times, vals, 0.5)[0] == pytest.approx(2.0)
    assert core.spline(times, vals, 1.0, loop=True, period=1.0)[0] == pytest.approx(0.0)


def test_two_bone_knee_reaches_target():
    hip, knee, ankle = np.array([0, 0, 90.0]), np.array([0, -2, 48.0]), np.array([0, 0, 8.0])
    target = np.array([5.0, -10.0, 20.0])
    k, ok = core.two_bone_knee(hip, knee, ankle, target)
    assert ok
    assert np.linalg.norm(k - hip) == pytest.approx(np.linalg.norm(knee - hip))
    assert np.linalg.norm(target - k) == pytest.approx(np.linalg.norm(ankle - knee), abs=1e-6)


def test_pose_data_covers_every_clip():
    clips = {c["name"]: c for c in clip_poses.clips()}
    assert set(clips) == NAMES
    for name, (dur, contact, loop) in clip_poses.EXPECTED.items():
        c = clips[name]
        assert c["duration"] == pytest.approx(dur)
        assert max(c["keys"]) == pytest.approx(dur)
        assert bool(c.get("loop")) == loop
        ct = None if c.get("contact") is None else c["events"][c["contact"]]
        assert ct == (None if contact is None else pytest.approx(contact))


# -------------------------------------------------------- delivered file ----
@needs_clips
def test_file_format_and_size():
    with open(CLIPS_JSON, encoding="utf-8") as fh:
        wrapper = json.load(fh)
    assert wrapper["format"] == "glb-base64"
    assert os.path.getsize(CLIPS_JSON) < 3 * 1000 * 1000


@needs_clips
def test_clip_names_durations_and_meta(delivered, meta):
    _doc, _bin, skel = delivered
    assert set(skel.anims) == NAMES
    assert set(meta) == NAMES
    for name, (dur, contact, loop) in clip_poses.EXPECTED.items():
        assert skel.duration(name) == pytest.approx(dur, abs=1e-4), name
        assert meta[name]["duration"] == pytest.approx(dur)
        assert meta[name]["loop"] is loop
        if contact is None:
            assert meta[name]["contact_time"] is None
        else:
            assert meta[name]["contact_time"] == pytest.approx(contact)
        assert skel.anims[name]["extras"]["loop"] is loop


@needs_clips
def test_clips_bind_to_the_game_model(delivered):
    """Every animated node exists in player.json with the same rest transform."""
    doc, _bin, skel = delivered
    pdoc, _pbin = glb_io.load_json_glb(PLAYER_JSON)
    pnodes = {n["name"]: n for n in pdoc["nodes"]}
    for anim in doc["animations"]:
        for ch in anim["channels"]:
            node = doc["nodes"][ch["target"]["node"]]
            ref = pnodes[node["name"]]
            for key in ("translation", "rotation"):
                np.testing.assert_allclose(node.get(key, [0] * 3), ref.get(key, [0] * 3), atol=1e-5)


@needs_clips
@pytest.mark.parametrize("name", sorted(NAMES))
def test_no_ground_penetration(sampled, name):
    rows = sampled[name]
    foot_mesh = min(r[1] for r in rows)
    joints = min(min(v[1] for k, v in r[0].items() if k != "Hips") for r in rows)
    assert foot_mesh >= -1e-4, "%s: foot mesh %.2f mm below the floor" % (name, foot_mesh * 1000)
    assert joints >= 0.0, "%s: foot joint %.2f mm below the floor" % (name, joints * 1000)


@needs_clips
@pytest.mark.parametrize("name", sorted(NAMES))
def test_planted_feet_do_not_slide(sampled, meta, name):
    rows = sampled[name]
    for side, spans in meta[name]["planted"].items():
        bones = ("LeftFoot", "LeftToeBase") if side == "l" else ("RightFoot", "RightToeBase")
        for a, b in spans:
            fa, fb = math.ceil(a * FPS - 1e-6), min(math.floor(b * FPS + 1e-6), len(rows) - 1)
            for bone in bones:
                pts = np.array([rows[f][0][bone] for f in range(fa, fb + 1)])
                drift = np.linalg.norm(pts[:, [0, 2]] - pts[0, [0, 2]], axis=1).max() * 100.0
                assert drift < 1.0, "%s %s slides %.3f cm in %s" % (name, bone, drift, (a, b))


@needs_clips
@pytest.mark.parametrize("name", sorted(NAMES))
def test_root_travel(sampled, meta, name):
    hips = np.array([r[0]["Hips"] for r in sampled[name]])
    horiz = np.linalg.norm(hips[:, [0, 2]] - hips[0, [0, 2]], axis=1)
    if meta[name]["in_place"]:
        assert horiz.max() < 1e-3, "%s: pelvis moves %.1f mm" % (name, horiz.max() * 1000)
    else:
        assert 1.0 < horiz.max() <= 1.5
        side = hips[-1, 0] - hips[0, 0]  # glTF +X is the character's left
        assert (side > 0) == (meta[name]["root_travel"]["axis"] == "left")


@needs_clips
def test_specific_shapes(sampled, meta):
    def hips_y(name):
        return np.array([r[0]["Hips"][1] for r in sampled[name]])

    assert hips_y("slide_tackle")[0] - hips_y("slide_tackle").min() == pytest.approx(0.7, abs=0.08)
    for dive in ("gk_dive_left", "gk_dive_right"):
        f = int(round(meta[dive]["contact_time"] * FPS))
        assert hips_y(dive)[f] == pytest.approx(0.6, abs=0.08)
        assert abs(meta[dive]["at_contact"]["body_pitch_from_horizontal_deg"]) < 15
    assert hips_y("header")[9] > hips_y("header")[0] + 0.1  # airborne at the strike
    cel = sampled["celebrate"]
    for k in cel[0][0]:
        np.testing.assert_allclose(cel[0][0][k], cel[-1][0][k], atol=1e-5)


# ------------------------------------------------------------ real bpy ----
@needs_clips
def test_bpy_measurement_matches_limits(tmp_path):
    pytest.importorskip("bpy")
    import base64  # noqa: PLC0415
    import build_clips  # noqa: PLC0415
    with open(CLIPS_JSON, encoding="utf-8") as fh:
        glb = base64.b64decode(json.load(fh)["data"])
    path = tmp_path / "clips.glb"
    path.write_bytes(glb)
    clips = clip_poses.clips()
    results, _arm, _meshes = build_clips.measure(str(path), clips)
    for clip in clips:
        assert build_clips.qa_failures(clip, results[clip["name"]]) == [], clip["name"]
