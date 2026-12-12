"""
blender_foot_lock.py - Blender 4.x, run headless:

    blender -b --factory-startup -P blender_foot_lock.py -- <in_dir> <out_dir>

For every *.fbx clip in <in_dir> (exported from Unreal, UEFN mannequin):
  1. imports it,
  2. finds frames where each foot is planted (ankle low and nearly still),
  3. pins the ankle to one spot for each planted span with an analytic
     two-bone solve on thigh+calf (blended over 2 frames at the span ends),
  4. keys thigh/calf/foot directly (foot keeps its orientation),
  5. exports <out_dir>/<same name>.fbx for re-import into Unreal.
Writes <out_dir>/foot_lock_report.txt with the planted spans and the slide
(cm) before and after for each foot.
"""

import math
import os
import shutil
import sys

import bpy
from mathutils import Matrix, Vector

FEET = {"l": ("calf_l", "foot_l"), "r": ("calf_r", "foot_r")}
LOW_M = 0.035        # ankle within 3.5 cm of its lowest point in the clip
STILL_M = 0.012      # and moving less than 1.2 cm per frame
MIN_SPAN = 3         # frames
MAX_LEG_DEG = 15.0   # keep the original if a leg bone turns more than this
WORSE_CM = 0.3       # keep the original clip if a foot slides more than this extra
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


def _rot_between(u, v):
    """Shortest rotation (Matrix 4x4) turning direction u into v."""
    return u.normalized().rotation_difference(v.normalized()).to_matrix().to_4x4()


def _about(point, rot):
    return Matrix.Translation(point) @ rot @ Matrix.Translation(-point)


def solve_leg(arm, side, target_arm):
    """Analytic two-bone IK in armature space, independent of bone axes.

    Moves thigh and calf so the ankle (head of the foot bone) reaches
    target_arm, keeps the knee in its current bend plane, and keeps the foot's
    orientation so the toe does not swing. Returns the remaining error (m)."""
    thigh, calf, foot = (arm.pose.bones[n + "_" + side] for n in ("thigh", "calf", "foot"))
    hip, knee, ankle = thigh.head.copy(), calf.head.copy(), foot.head.copy()
    foot_m = foot.matrix.copy()
    a, b = (knee - hip).length, (ankle - knee).length
    to_t = target_arm - hip
    d = max(min(to_t.length, (a + b) * 0.9995), abs(a - b) * 1.0005, 1e-6)
    u = to_t.normalized()
    n = (knee - hip).cross(ankle - knee)
    if n.length < 1e-6:  # straight leg: bend toward the side the knee already points
        n = (knee - hip).cross(ankle - hip + Vector((0, 0, 1e-3)))
    n.normalize()
    side_dir = n.cross(u).normalized()
    if side_dir.dot(knee - (hip + u * (knee - hip).dot(u))) < 0:
        side_dir = -side_dir
    cos_h = max(-1.0, min(1.0, (a * a + d * d - b * b) / (2 * a * d)))
    knee_new = hip + a * (u * cos_h + side_dir * math.sqrt(max(0.0, 1 - cos_h * cos_h)))
    r1 = _about(hip, _rot_between(knee - hip, knee_new - hip))
    thigh.matrix = r1 @ thigh.matrix
    bpy.context.view_layer.update()
    ankle1 = foot.head.copy()
    goal = hip + u * d
    r2 = _about(calf.head, _rot_between(ankle1 - calf.head, goal - calf.head))
    calf.matrix = r2 @ calf.matrix
    bpy.context.view_layer.update()
    foot_new = foot_m.copy()
    foot_new.translation = foot.head
    foot.matrix = foot_new
    bpy.context.view_layer.update()
    return (foot.head - target_arm).length


def add_lock(arm, side, pts, spans, f0):
    """Key thigh/calf/foot so the ankle holds one spot during each planted span."""
    n = len(pts)
    to_arm = arm.matrix_world.inverted()
    weights, locks = [0.0] * n, [None] * n
    for a, b in spans:
        # Pin only the ground-plane position. Each frame keeps its own ankle
        # height, so a heel lifting for a jump or push-off is not dragged down.
        lock = sum((pts[i] for i in range(a, b + 1)), Vector()) / (b - a + 1)
        for i in range(max(0, a - RAMP), min(n, b + RAMP + 1)):
            if a <= i <= b:
                w = 1.0
            elif i < a:
                w = 1.0 - (a - i) / (RAMP + 1.0)
            else:
                w = 1.0 - (i - b) / (RAMP + 1.0)
            if w > weights[i]:
                weights[i], locks[i] = w, lock
    bones = [arm.pose.bones[x + "_" + side] for x in ("thigh", "calf", "foot")]
    for pb in bones:
        pb.rotation_mode = "QUATERNION"
    worst = 0.0
    for i in range(n):
        if weights[i] <= 0.0:
            continue
        bpy.context.scene.frame_set(f0 + i)
        flat = Vector((locks[i].x, locks[i].y, pts[i].z))
        target = pts[i].lerp(flat, weights[i])
        worst = max(worst, solve_leg(arm, side, to_arm @ target))
        for pb in bones:
            pb.keyframe_insert("rotation_quaternion", frame=f0 + i)
            pb.keyframe_insert("location", frame=f0 + i)
    return worst


def export(arm, path):
    keep = arm.animation_data.action
    for act in list(bpy.data.actions):
        if act != keep:
            bpy.data.actions.remove(act)
    for o in bpy.context.scene.objects:
        o.select_set(o == arm)
    # Blender turns Unreal's "root" bone into the armature object; keep that
    # name so Unreal finds the root track (renaming it drops the root bone).
    arm.name = "root"
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE"},
                             add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True,
                             bake_anim_simplify_factor=0.0, armature_nodetype="NULL")


LEG_BONES = [b + "_" + s for s in FEET for b in ("thigh", "calf")]


def leg_rotations(arm, f0, f1):
    out = []
    for f in range(f0, f1 + 1):
        bpy.context.scene.frame_set(f)
        out.append({b: arm.pose.bones[b].matrix.to_quaternion() for b in LEG_BONES})
    return out


def max_leg_change(before, after):
    worst = 0.0
    for fa, fb in zip(before, after):
        for b in LEG_BONES:
            worst = max(worst, math.degrees(fa[b].rotation_difference(fb[b]).angle))
    return worst


def process(src, dst, log):
    reset_scene()
    arm, f0, f1 = import_clip(src)
    tracks, spans = {}, {}
    for side, (calf, foot) in FEET.items():
        tracks[side] = ankle_track(arm, foot, f0, f1)
        spans[side] = planted_spans(tracks[side])
    before = {s: slide_cm(tracks[s], spans[s]) for s in FEET}
    legs_before = leg_rotations(arm, f0, f1)
    for side in FEET:
        if spans[side]:
            add_lock(arm, side, tracks[side], spans[side], f0)
    after_tracks = {s: ankle_track(arm, FEET[s][1], f0, f1) for s in FEET}
    after = {s: slide_cm(after_tracks[s], spans[s]) for s in FEET}
    worse = [s for s in FEET if after[s] > before[s] + WORSE_CM]
    turn = max_leg_change(legs_before, leg_rotations(arm, f0, f1))
    if turn > MAX_LEG_DEG:
        worse.append("leg turn %.1f deg" % turn)
    if worse:
        shutil.copyfile(src, dst)  # never ship a clip the lock made worse
    else:
        export(arm, dst)
    log.write("%s frames %d-%d%s\n" % (os.path.basename(src), f0, f1,
                                        "  KEPT ORIGINAL (worse: %s)" % worse if worse else ""))
    for s in FEET:
        log.write("  %s spans %s slide before %.1f cm after %.1f cm\n" % (s, spans[s], before[s], after[s]))
    log.write("  max leg bone turn %.1f deg\n" % turn)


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
