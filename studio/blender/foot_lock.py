"""
foot_lock.py - remove foot sliding from game animation clips (Blender 4.x).

Headless, a whole folder of FBX clips:

    blender -b --factory-startup -P foot_lock.py -- <in_dir> <out_dir> [options]

Options (after the "--"):
    --rig ue5|mixamo|rigify|auto   bone names (default auto: detect per clip)
    --low-cm 3.5      ankle counts as planted within this height of its lowest point
    --still-cm 1.2    ... and moving less than this per frame
    --min-span 3      frames a plant must last
    --ramp 2          frames to blend the IK in and out
    --only NAME ...   process only these clip names (without .fbx)

For every *.fbx in <in_dir>:
  1. imports it,
  2. finds frames where each foot is planted (foot_lock_core.planted_spans),
  3. pins the ankle to one spot per planted span with a 2-bone IK on the
     lower leg (target empty, influence ramped at the span ends),
  4. bakes back to plain bone keys (visual keying, constraints removed),
  5. exports <out_dir>/<same name>.fbx for re-import into Unreal.

Writes <out_dir>/foot_lock_report.txt (human) and foot_lock_report.json
(machine: spans and slide before/after per foot). Exit code 1 if any clip failed.
"""

import argparse
import json
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import foot_lock_core as core  # noqa: E402
from rigs import RIGS, detect_rig  # noqa: E402


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_clip(path):
    bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False,
                             ignore_leaf_bones=False, use_anim=True)
    arm = next((o for o in bpy.context.scene.objects if o.type == "ARMATURE"), None)
    if arm is None:
        raise RuntimeError("no armature in " + path)
    act = arm.animation_data.action if arm.animation_data else None
    if act is None:
        raise RuntimeError("no action in " + path)
    f0, f1 = (int(round(v)) for v in act.frame_range)
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = f0, f1
    return arm, f0, f1


def ankle_track(arm, bone, f0, f1):
    pts = []
    for f in range(f0, f1 + 1):
        bpy.context.scene.frame_set(f)
        p = arm.matrix_world @ arm.pose.bones[bone].head
        pts.append((p.x, p.y, p.z))
    return pts


def add_lock(arm, side, lower_leg, pts, spans, f0, settings):
    tgt = bpy.data.objects.new("lock_" + side, None)
    bpy.context.scene.collection.objects.link(tgt)
    ik = arm.pose.bones[lower_leg].constraints.new("IK")
    ik.target, ik.chain_count, ik.use_tail = tgt, 2, True
    for i, (point, weight) in enumerate(core.lock_schedule(pts, spans, settings)):
        tgt.location = Vector(point)
        tgt.keyframe_insert("location", frame=f0 + i)
        ik.influence = weight
        ik.keyframe_insert("influence", frame=f0 + i)


def bake(arm, f0, f1):
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.select_all(action="SELECT")
    bpy.ops.nla.bake(frame_start=f0, frame_end=f1, only_selected=False, visual_keying=True,
                     clear_constraints=True, use_current_action=True, bake_types={"POSE"})
    bpy.ops.object.mode_set(mode="OBJECT")


def export(arm, path):
    for o in bpy.context.scene.objects:
        o.select_set(o == arm)
    arm.name = "Armature"  # Unreal skips an armature node named "Armature"
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE"},
                             add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True,
                             bake_anim_simplify_factor=0.0, armature_nodetype="NULL")


def resolve_rig(arm, rig):
    key = detect_rig([b.name for b in arm.pose.bones]) if rig == "auto" else rig
    if key is None or key not in RIGS:
        raise RuntimeError("unknown rig (bones not found); pass --rig")
    return key, RIGS[key]


def process(src, dst, settings=core.LockSettings(), rig="auto"):
    """Lock the feet of one clip. Returns a dict for the report."""
    reset_scene()
    arm, f0, f1 = import_clip(src)
    rig_key, feet = resolve_rig(arm, rig)
    tracks = {s: ankle_track(arm, ankle, f0, f1) for s, (_, ankle) in feet.items()}
    spans = {s: core.planted_spans(tracks[s], settings) for s in feet}
    before = {s: core.slide_cm(tracks[s], spans[s]) for s in feet}
    for side, (lower_leg, _) in feet.items():
        if spans[side]:
            add_lock(arm, side, lower_leg, tracks[side], spans[side], f0, settings)
    bake(arm, f0, f1)
    after = {s: core.slide_cm(ankle_track(arm, feet[s][1], f0, f1), spans[s]) for s in feet}
    export(arm, dst)
    return {"clip": os.path.basename(src), "rig": rig_key, "frames": [f0, f1],
            "feet": {s: {"spans": spans[s], "slide_before_cm": round(before[s], 2),
                         "slide_after_cm": round(after[s], 2)} for s in feet}}


def parse_args(argv):
    ap = argparse.ArgumentParser(prog="foot_lock.py")
    ap.add_argument("in_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--rig", default="auto", choices=["auto"] + sorted(RIGS))
    ap.add_argument("--low-cm", type=float, default=3.5)
    ap.add_argument("--still-cm", type=float, default=1.2)
    ap.add_argument("--min-span", type=int, default=3)
    ap.add_argument("--ramp", type=int, default=2)
    ap.add_argument("--only", nargs="*", default=None)
    return ap.parse_args(argv)


def run(argv):
    a = parse_args(argv)
    settings = core.LockSettings(low_m=a.low_cm / 100.0, still_m=a.still_cm / 100.0,
                                 min_span=a.min_span, ramp=a.ramp)
    os.makedirs(a.out_dir, exist_ok=True)
    results, failed = [], 0
    names = sorted(n for n in os.listdir(a.in_dir) if n.lower().endswith(".fbx"))
    if a.only:
        names = [n for n in names if n[:-4] in set(a.only)]
    with open(os.path.join(a.out_dir, "foot_lock_report.txt"), "w") as log:
        for name in names:
            try:
                r = process(os.path.join(a.in_dir, name), os.path.join(a.out_dir, name), settings, a.rig)
                results.append(r)
                log.write("%s [%s] frames %d-%d\n" % (name, r["rig"], r["frames"][0], r["frames"][1]))
                for s, d in r["feet"].items():
                    log.write("  %s spans %s slide before %.1f cm after %.1f cm\n"
                              % (s, d["spans"], d["slide_before_cm"], d["slide_after_cm"]))
            except Exception as exc:  # keep going with the other clips
                failed += 1
                results.append({"clip": name, "error": str(exc)})
                log.write("%s FAILED: %s\n" % (name, exc))
            log.flush()
    with open(os.path.join(a.out_dir, "foot_lock_report.json"), "w") as fh:
        json.dump({"settings": vars(a), "clips": results}, fh, indent=1)
    print("foot lock done: %d clips, %d failed -> %s" % (len(names), failed, a.out_dir))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
