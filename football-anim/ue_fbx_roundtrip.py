"""
ue_fbx_roundtrip.py - Unreal Editor Python (run with PIE off).

    py "D:/AI-Game-Studio-UE/WaterBalloonUE2_Football/Scripts/ue_fbx_roundtrip.py" export
    py "D:/AI-Game-Studio-UE/WaterBalloonUE2_Football/Scripts/ue_fbx_roundtrip.py" import

export: writes the A_FB_* clips that have planted feet to Saved/FBAnimFBX/in/*.fbx
import: brings Saved/FBAnimFBX/out/*.fbx back as NEW assets <name>_BL in
        /Game/WaterBalloon/Football/AnimsBlender (the originals stay untouched).
"""

import os
import sys

import unreal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SRC_FOLDER = "/Game/WaterBalloon/Football/Anims"
DST_FOLDER = "/Game/WaterBalloon/Football/AnimsBlender"
RAW_FOLDER = DST_FOLDER + "/_raw"
# Upper-body bones the foot lock never touches: used to line up frames.
ALIGN_BONES = ("pelvis", "spine_03", "head", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r")
MAX_SHIFT = 2  # frames the FBX round trip may add at the start
SKELETON = "/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin.SK_UEFN_Mannequin"
ROOT = os.path.join(unreal.Paths.project_saved_dir(), "FBAnimFBX")
# The in-place run loop must keep its feet moving backwards, so it is skipped.
# Every other clip goes through; Blender keeps the original if locking is worse.
SKIP = ("A_FB_Dribble_R",)


def log(msg):
    unreal.log("[FBX] " + msg)


def export_all(only=None):
    out = os.path.join(ROOT, "in")
    os.makedirs(out, exist_ok=True)
    names = unreal.EditorAssetLibrary.list_assets(SRC_FOLDER, recursive=False)
    n = 0
    for path in names:
        name = path.split(".")[-1]
        if any(name.startswith(s) for s in SKIP):
            continue
        if only and not any(name.startswith(o) for o in only):
            continue
        seq = unreal.load_asset(path)
        if not isinstance(seq, unreal.AnimSequence):
            continue
        task = unreal.AssetExportTask()
        task.object = seq
        task.filename = os.path.join(out, name + ".fbx")
        task.automated = True
        task.replace_identical = True
        task.prompt = False
        opts = unreal.FbxExportOption()
        opts.set_editor_property("collision", False)
        task.options = opts
        if unreal.Exporter.run_asset_export_task(task):
            n += 1
        else:
            log("export FAILED " + name)
    log("exported %d clips to %s" % (n, out))


# UE 5.5+ routes FBX through Interchange, which ignores FbxImportUI and splits
# each file into several "<name>Scene*" clips. Force the legacy FBX importer.
LEGACY_FBX_CVAR = "Interchange.FeatureFlags.Import.FBX"


def _console(cmd):
    unreal.SystemLibrary.execute_console_command(None, cmd)


def clear_output_folder():
    """Remove earlier *_BL imports; only touches this script's own folder."""
    if unreal.EditorAssetLibrary.does_directory_exist(DST_FOLDER):
        unreal.EditorAssetLibrary.delete_directory(DST_FOLDER)
        log("cleared " + DST_FOLDER)


def import_all():
    clear_output_folder()
    _console(LEGACY_FBX_CVAR + " 0")
    try:
        _import_all()
    finally:
        _console(LEGACY_FBX_CVAR + " 1")


def _import_all():
    src = os.path.join(ROOT, "out")
    skel = unreal.load_asset(SKELETON)
    tasks = []
    for f in sorted(os.listdir(src)):
        if not f.lower().endswith(".fbx"):
            continue
        ui = unreal.FbxImportUI()
        ui.set_editor_property("import_mesh", False)
        ui.set_editor_property("import_animations", True)
        ui.set_editor_property("import_as_skeletal", True)
        ui.set_editor_property("skeleton", skel)
        ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_ANIMATION)
        ui.anim_sequence_import_data.set_editor_property("import_bone_tracks", True)
        ui.anim_sequence_import_data.set_editor_property(
            "animation_length", unreal.FBXAnimationLengthImportType.FBXALIT_ANIMATED_KEY)
        t = unreal.AssetImportTask()
        t.filename = os.path.join(src, f)
        t.destination_path = RAW_FOLDER
        t.destination_name = f[:-4] + "_BLraw"
        t.automated = True
        t.replace_existing = True
        t.save = True
        t.options = ui
        tasks.append(t)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    ok = [p for t in tasks for p in t.imported_object_paths]
    seqs = [p for p in ok if isinstance(unreal.load_asset(p), unreal.AnimSequence)]
    log("imported %d anim clips from %d files: %s" % (
        len(seqs), len(tasks), ", ".join(p.split(".")[-1] for p in seqs)))
    if len(seqs) != len(tasks):
        unreal.log_warning("[FBX] expected one clip per file; check the importer")
    built = []
    for raw_path in seqs:
        name = raw_path.split(".")[-1][:-len("_BLraw")]
        try:
            built.append(rebuild_on_original(name, raw_path))
        except Exception as exc:  # keep going with the other clips
            unreal.log_error("[FBX] rebuild FAILED %s: %s" % (name, exc))
    unreal.EditorAssetLibrary.delete_directory(RAW_FOLDER)
    log("built %d _BL clips: %s" % (len(built), ", ".join(built)))


def _align_error(A, orig, raw, shift, n):
    err = 0.0
    for f in range(0, n + 1, max(1, n // 6)):
        g = f + shift
        if g < 0:
            continue
        _, a = A.sample_base(orig, f)
        _, b = A.sample_base(raw, g)
        for bone in ALIGN_BONES:
            if bone in a and bone in b:
                qa, qb = a[bone]["lr"], b[bone]["lr"]
                err += 1.0 - abs(sum(x * y for x, y in zip(qa, qb)))
    return err


def rebuild_on_original(name, raw_path):
    """Copy the original clip (keeps notifies, curves, root-motion flag) and
    write the foot-locked bone tracks into it, lined up frame by frame.

    The FBX round trip can add a frame at the start, so the shift that best
    matches the untouched upper body is found first."""
    import author_football_anims as A
    orig_path = SRC_FOLDER + "/" + name
    out_path = DST_FOLDER + "/" + name + "_BL"
    orig, raw = unreal.load_asset(orig_path), unreal.load_asset(raw_path)
    n, fps = A.clip_info(orig)
    n_raw = unreal.AnimationLibrary.get_num_frames(raw)
    shifts = [s for s in range(0, MAX_SHIFT + 1) if s + n <= n_raw] or [0]
    shift = min(shifts, key=lambda s: _align_error(A, orig, raw, s, n))
    tracks = None
    for f in range(n + 1):
        names, data = A.sample_base(raw, min(f + shift, n_raw))
        if tracks is None:
            tracks = {b: ([], [], []) for b in names}
        for b in names:
            tracks[b][0].append(data[b]["lp"])
            tracks[b][1].append(data[b]["lr"])
            tracks[b][2].append(data[b]["ls"])
    if unreal.EditorAssetLibrary.does_asset_exist(out_path):
        unreal.EditorAssetLibrary.delete_asset(out_path)
    A.write_clip(orig_path, out_path, tracks, fps, n, False)
    log("%s: %d frames (raw %d), shift %d" % (name + "_BL", n, n_raw, shift))
    return name + "_BL"


if __name__ == "__main__":
    args = sys.argv[1:]
    mode = args[0] if args else "export"
    if mode == "import":
        import_all()
    else:
        export_all(args[1:] or None)  # optional name prefixes to export
