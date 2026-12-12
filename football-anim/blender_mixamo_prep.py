"""
blender_mixamo_prep.py - Blender 4.x/5.x, headless:

    blender -b --factory-startup -P blender_mixamo_prep.py -- <in_dir> <out_dir> [--root-motion]

Makes Mixamo FBX files match the project's Raider skeleton
(/Game/WaterBalloon/Characters/RaiderUE/SKM_RaiderUE_Skeleton):
  * drops the "mixamorig:" prefix from bone names,
  * adds a "Root" bone at the floor above "Hips" (Unreal refuses clips
    without the Root track: "animation doesn't contain the root track"),
  * drops any mesh ("With Skin" downloads become plain animations),
  * with --root-motion, moves the hips' ground travel (X/Y) onto Root, so
    Unreal can use root motion instead of the body running off and snapping
    back. Without it Root stays still and Hips keep all motion.
Writes <out_dir>/<name>.fbx and prints one line per file.
"""

import os
import sys

import bpy
from mathutils import Matrix, Vector

PREFIX = "mixamorig:"
ROOT = "Root"
HIPS = "Hips"


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def load(path):
    bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False,
                             ignore_leaf_bones=False, use_anim=True)
    arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    for o in list(bpy.context.scene.objects):
        if o.type == "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    act = arm.animation_data.action
    f0, f1 = (int(round(v)) for v in act.frame_range)
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = f0, f1
    return arm, act, f0, f1


def action_fcurves(act):
    """F-curves of an action in Blender 4.x (act.fcurves) and 5.x (channel bags)."""
    if hasattr(act, "layers") and act.layers:
        return [fc for layer in act.layers for strip in layer.strips
                for bag in strip.channelbags for fc in bag.fcurves]
    return list(act.fcurves)


def strip_prefix(arm):
    for b in arm.data.bones:
        if b.name.startswith(PREFIX):
            b.name = b.name[len(PREFIX):]
    # Renaming a bone does not always rename its F-curves; do it explicitly.
    for fc in action_fcurves(arm.animation_data.action):
        if PREFIX in fc.data_path:
            fc.data_path = fc.data_path.replace(PREFIX, "")


def hips_track(arm, f0, f1):
    """Hips head in armature space, per frame."""
    out = []
    for f in range(f0, f1 + 1):
        bpy.context.scene.frame_set(f)
        out.append(arm.pose.bones[HIPS].head.copy())
    return out


def add_root(arm):
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    hips = eb[HIPS]
    root = eb.new(ROOT)
    root.head = Vector((0, 0, 0))
    # Same axes as Hips' parent space (the armature), pointing up.
    root.tail = Vector((0, 0, hips.length or 10.0))
    root.roll = 0.0
    hips.parent = root
    hips.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")


def move_travel_to_root(arm, before, f0, f1):
    """Key Root with the hips' ground travel and pull Hips back by the same."""
    root, hips = arm.pose.bones[ROOT], arm.pose.bones[HIPS]
    start = before[0]
    for i, f in enumerate(range(f0, f1 + 1)):
        bpy.context.scene.frame_set(f)
        travel = Vector((before[i].x - start.x, before[i].y - start.y, 0.0))
        root.matrix = Matrix.Translation(travel) @ root.bone.matrix_local
        root.keyframe_insert("location", frame=f)
        bpy.context.view_layer.update()
        m = hips.matrix.copy()
        m.translation = before[i]
        hips.matrix = m
        hips.keyframe_insert("location", frame=f)
        bpy.context.view_layer.update()


def check_hips(arm, before, f0, f1):
    worst = 0.0
    for i, f in enumerate(range(f0, f1 + 1)):
        bpy.context.scene.frame_set(f)
        worst = max(worst, (arm.pose.bones[HIPS].head - before[i]).length)
    return worst


def export(arm, path):
    # The exporter takes the bind pose from the current frame: use the first.
    bpy.context.scene.frame_set(bpy.context.scene.frame_start)
    for o in bpy.context.scene.objects:
        o.select_set(o == arm)
    keep = arm.animation_data.action
    for act in list(bpy.data.actions):
        if act != keep:
            bpy.data.actions.remove(act)
    arm.name = "Armature"  # Unreal skips this node; "Root" bone becomes the root
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE"},
                             add_leaf_bones=False, bake_anim=True, bake_anim_use_all_actions=False,
                             bake_anim_use_nla_strips=False, bake_anim_force_startend_keying=True,
                             bake_anim_simplify_factor=0.0, armature_nodetype="NULL")


def process(src, dst, root_motion):
    reset()
    arm, act, f0, f1 = load(src)
    strip_prefix(arm)
    before = hips_track(arm, f0, f1)
    add_root(arm)
    if root_motion:
        move_travel_to_root(arm, before, f0, f1)
    err = check_hips(arm, before, f0, f1)
    travel = (Vector((before[-1].x, before[-1].y, 0)) - Vector((before[0].x, before[0].y, 0))).length
    export(arm, dst)
    scale = arm.matrix_world.to_scale().x
    print("[prep] %s frames %d-%d bones %d travel %.0f cm hips error %.2f cm%s" % (
        os.path.basename(src), f0, f1, len(arm.data.bones), travel * scale * 100,
        err * scale * 100, " root-motion" if root_motion else ""))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    root_motion = "--root-motion" in argv
    argv = [a for a in argv if a != "--root-motion"]
    if len(argv) < 2:
        raise SystemExit("usage: blender -b -P blender_mixamo_prep.py -- <in_dir> <out_dir> [--root-motion]")
    src_dir, dst_dir = argv[0], argv[1]
    os.makedirs(dst_dir, exist_ok=True)
    for name in sorted(os.listdir(src_dir)):
        if name.lower().endswith(".fbx"):
            try:
                process(os.path.join(src_dir, name), os.path.join(dst_dir, name), root_motion)
            except Exception as exc:
                print("[prep] %s FAILED: %s" % (name, exc))


if __name__ == "__main__":
    main()
