"""End-to-end foot lock in real Blender (pip bpy). Skipped when bpy is missing.

CI installs bpy==4.4.0 on Python 3.11. Locally:
    python3.11 -m venv .venv && .venv/bin/pip install "numpy<2" bpy==4.4.0 pytest
"""
import json
import math
import os
import sys

import pytest

bpy = pytest.importorskip("bpy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import foot_lock  # noqa: E402


def make_sliding_clip(path, names):
    """Tiny UE-style leg rig whose root drifts 1 cm/frame, so planted feet slide."""
    calf_l, foot_l = names["l"]
    calf_r, foot_r = names["r"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    arm_d = bpy.data.armatures.new("A")
    arm = bpy.data.objects.new("root", arm_d)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_d.edit_bones

    def bone(n, h, t, p=None):
        e = eb.new(n)
        e.head, e.tail = h, t
        if p:
            e.parent = eb[p]
        return e

    bone("root", (0, 0, 0), (0, 0.1, 0))
    bone("pelvis", (0, 0, 0.95), (0, 0, 1.05), "root")
    for s, x, calf, foot in (("l", 0.1, calf_l, foot_l), ("r", -0.1, calf_r, foot_r)):
        bone("thigh_" + s, (x, 0, 0.95), (x, 0.01, 0.5), "pelvis")
        bone(calf, (x, 0.01, 0.5), (x, 0, 0.08), "thigh_" + s)
        bone(foot, (x, 0, 0.08), (x, -0.12, 0.02), calf)
    bpy.ops.object.mode_set(mode="POSE")
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 0, 30
    pb = arm.pose.bones
    for f in range(31):
        pb["root"].location = (0, 0.01 * f, 0)
        pb["root"].keyframe_insert("location", frame=f)
        for s in "lr":
            pb["thigh_" + s].rotation_mode = "XYZ"
            pb["thigh_" + s].rotation_euler = (0.05 * math.sin(f / 4), 0, 0)
            pb["thigh_" + s].keyframe_insert("rotation_euler", frame=f)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.export_scene.fbx(filepath=path, object_types={"ARMATURE"}, add_leaf_bones=False, bake_anim=True)


@pytest.mark.parametrize("rig", ["ue5", "mixamo"])
def test_foot_lock_removes_slide(tmp_path, rig):
    src, dst = tmp_path / "in", tmp_path / "out"
    src.mkdir()
    make_sliding_clip(str(src / "A_Test.fbx"), foot_lock.RIGS[rig])
    code = foot_lock.run([str(src), str(dst), "--still-cm", "1.5"])
    assert code == 0
    report = json.loads((dst / "foot_lock_report.json").read_text())
    clip = report["clips"][0]
    assert clip["rig"] == rig
    for side in ("l", "r"):
        d = clip["feet"][side]
        assert d["spans"], "no planted span found"
        assert d["slide_before_cm"] > 3.0
        assert d["slide_after_cm"] < 1.0
    assert (dst / "A_Test.fbx").stat().st_size > 0


def test_bad_file_is_reported_not_fatal(tmp_path):
    src, dst = tmp_path / "in", tmp_path / "out"
    src.mkdir()
    (src / "Broken.fbx").write_bytes(b"not an fbx")
    assert foot_lock.run([str(src), str(dst)]) == 1
    assert "FAILED" in (dst / "foot_lock_report.txt").read_text()
