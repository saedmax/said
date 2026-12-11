"""
blender_foot_lock.py - Blender 4.x, run headless:

    blender -b --factory-startup -P blender_foot_lock.py -- <in_dir> <out_dir>

For every *.fbx clip in <in_dir> (exported from Unreal, UEFN mannequin):
  1. imports it,
  2. finds frames where each foot is planted (ankle low and nearly still),
  3. pins the ankle to one spot for each planted span with a 2-bone IK on the
     calf (target empty, influence ramped over 2 frames at the span ends),
  4. bakes the result back to plain bone keys (visual keying, constraints off),
  5. exports <out_dir>/<same name>.fbx for re-import into Unreal.
Writes <out_dir>/foot_lock_report.txt with the planted spans and the slide
(cm) before and after for each foot.
"""

import math
import os
import sys

import bpy
from mathutils import Vector

FEET = {"l": ("calf_l", "foot_l"), "r": ("calf_r", "foot_r")}
LOW_M = 0.035        # ankle within 3.5 cm of its lowest point in the clip
STILL_M = 0.012      # and moving less than 1.2 cm per frame
MIN_SPAN = 3         # frames
RAMP = 2             # frames to blend the IK in and out


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_clip(path):
    bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False,
                             ignore_leaf_bones=False, use_anim=True)
    arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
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
        pts.append((arm.matrix_world @ arm.pose.bones[bone].head).copy())
    return pts


def planted_spans(pts):
    low = min(p.z for p in pts)
    flags = []
    for i, p in enumerate(pts):
        prev = pts[i - 1] if i else pts[i + 1]
        speed = (Vector((p.x, p.y, 0)) - Vector((prev.x, prev.y, 0))).length
        flags.append(p.z <= low + LOW_M and speed <= STILL_M)
    spans, start = [], None
    for i, on in enumerate(flags + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            if i - start >= MIN_SPAN:
                spans.append((start, i - 1))
            start = None
    return spans


def slide_cm(pts, spans):
    worst = 0.0
    for a, b in spans:
        ref = pts[a]
        for p in pts[a:b + 1]:
            worst = max(worst, (Vector((p.x, p.y, 0)) - Vector((ref.x, ref.y, 0))).length * 100)
    return worst


def add_lock(arm, side, pts, spans, f0):
    calf, foot = FEET[side]
    tgt = bpy.data.objects.new("lock_" + side, None)
    bpy.context.scene.collection.objects.link(tgt)
    pb = arm.pose.bones[calf]
    ik = pb.constraints.new("IK")
    ik.target, ik.chain_count, ik.use_tail = tgt, 2, True
    n = len(pts)
    for i in range(n):
        tgt.location = pts[i]
        tgt.keyframe_insert("location", frame=f0 + i)
        ik.influence = 0.0
        ik.keyframe_insert("influence", frame=f0 + i)
    for a, b in spans:
        lock = sum((pts[i] for i in range(a, b + 1)), Vector()) / (b - a + 1)
        lock.z = min(pts[i].z for i in range(a, b + 1))
        for i in range(max(0, a - RAMP), min(n, b + RAMP + 1)):
            tgt.location = lock
            tgt.keyframe_insert("location", frame=f0 + i)
            if a <= i <= b:
                w = 1.0
            elif i < a:
                w = 1.0 - (a - i) / (RAMP + 1.0)
            else:
                w = 1.0 - (i - b) / (RAMP + 1.0)
            ik.influence = w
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


def process(src, dst, log):
    reset_scene()
    arm, f0, f1 = import_clip(src)
    tracks, spans = {}, {}
    for side, (calf, foot) in FEET.items():
        tracks[side] = ankle_track(arm, foot, f0, f1)
        spans[side] = planted_spans(tracks[side])
    before = {s: slide_cm(tracks[s], spans[s]) for s in FEET}
    for side in FEET:
        if spans[side]:
            add_lock(arm, side, tracks[side], spans[side], f0)
    bake(arm, f0, f1)
    after_tracks = {s: ankle_track(arm, FEET[s][1], f0, f1) for s in FEET}
    after = {s: slide_cm(after_tracks[s], spans[s]) for s in FEET}
    export(arm, dst)
    log.write("%s frames %d-%d\n" % (os.path.basename(src), f0, f1))
    for s in FEET:
        log.write("  %s spans %s slide before %.1f cm after %.1f cm\n" % (s, spans[s], before[s], after[s]))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) < 2:
        raise SystemExit("usage: blender -b -P blender_foot_lock.py -- <in_dir> <out_dir>")
    src_dir, dst_dir = argv[0], argv[1]
    os.makedirs(dst_dir, exist_ok=True)
    with open(os.path.join(dst_dir, "foot_lock_report.txt"), "w") as log:
        for name in sorted(os.listdir(src_dir)):
            if not name.lower().endswith(".fbx"):
                continue
            try:
                process(os.path.join(src_dir, name), os.path.join(dst_dir, name), log)
            except Exception as exc:  # keep going with the other clips
                log.write("%s FAILED: %s\n" % (name, exc))
            log.flush()
    print("foot lock done ->", dst_dir)


if __name__ == "__main__":
    main()
