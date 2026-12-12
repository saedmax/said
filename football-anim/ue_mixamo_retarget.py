"""
ue_mixamo_retarget.py - Unreal Editor Python (run with PIE off, or headless).

    UnrealEditor-Cmd.exe <project>.uproject -run=pythonscript
        -script="D:/AI-Game-Studio-UE/WaterBalloonUE2_Football/Scripts/ue_mixamo_retarget.py"

1. Imports every *.fbx in <Project>/Mixamo as an animation on the Raider
   skeleton (Mixamo bone names; the importer drops the "mixamorig:" prefix).
   Files that come "With Skin" are imported the same way (mesh skipped).
2. Retargets them to the UEFN mannequin with the project's existing
   RTG_RaiderUE_to_UEFN, into /Game/WaterBalloon/Football/Mocap as A_MC_<name>.
Re-running replaces earlier A_MC_* clips. Nothing else is touched.
"""

import os
import re

import unreal

PROJECT_DIR = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir())
SRC_DIR = os.path.join(PROJECT_DIR, "Mixamo")
RAIDER = "/Game/WaterBalloon/Characters/RaiderUE"
SRC_SKELETON = RAIDER + "/SKM_RaiderUE_Skeleton"
SRC_MESH_NAME = "SKM_RaiderUE"
TARGET_MESH_NAME = "SKM_UEFN_Mannequin"
RETARGETER = RAIDER + "/RTG_RaiderUE_to_UEFN"
RAW_FOLDER = "/Game/WaterBalloon/Football/Mocap/Raider"
OUT_FOLDER = "/Game/WaterBalloon/Football/Mocap"
PREFIX = "A_MC_"
LEGACY_FBX_CVAR = "Interchange.FeatureFlags.Import.FBX"


def log(msg):
    unreal.log("[Mocap] " + msg)


def clean_name(file_name):
    """'Goalkeeper Diving Save (1).fbx' -> 'Goalkeeper_Diving_Save_1'"""
    base = os.path.splitext(file_name)[0]
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9]+", "_", base)).strip("_")


def find_mesh(name):
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    for data in reg.get_assets_by_class(unreal.TopLevelAssetPath("/Script/Engine", "SkeletalMesh")):
        if str(data.asset_name) == name:
            return data.get_asset()
    raise RuntimeError("skeletal mesh not found: " + name)


def import_task(path, skeleton):
    ui = unreal.FbxImportUI()
    ui.set_editor_property("import_mesh", False)
    ui.set_editor_property("import_animations", True)
    ui.set_editor_property("import_as_skeletal", True)
    ui.set_editor_property("import_materials", False)
    ui.set_editor_property("import_textures", False)
    ui.set_editor_property("skeleton", skeleton)
    ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_ANIMATION)
    data = ui.anim_sequence_import_data
    data.set_editor_property("import_bone_tracks", True)
    data.set_editor_property("animation_length", unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
    t = unreal.AssetImportTask()
    t.filename = path
    t.destination_path = RAW_FOLDER
    t.destination_name = "A_Raider_" + clean_name(os.path.basename(path))
    t.automated = True
    t.replace_existing = True
    t.save = True
    t.options = ui
    return t


def import_all():
    if not os.path.isdir(SRC_DIR):
        raise RuntimeError("put the Mixamo FBX files in " + SRC_DIR)
    files = sorted(f for f in os.listdir(SRC_DIR) if f.lower().endswith(".fbx"))
    if not files:
        raise RuntimeError("no .fbx files in " + SRC_DIR)
    skeleton = unreal.load_asset(SRC_SKELETON)
    tasks = [import_task(os.path.join(SRC_DIR, f), skeleton) for f in files]
    unreal.SystemLibrary.execute_console_command(None, LEGACY_FBX_CVAR + " 0")
    try:
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    finally:
        unreal.SystemLibrary.execute_console_command(None, LEGACY_FBX_CVAR + " 1")
    seqs = []
    for t in tasks:
        got = [p for p in t.imported_object_paths
               if isinstance(unreal.load_asset(p), unreal.AnimSequence)]
        if not got:
            unreal.log_error("[Mocap] import FAILED " + t.filename)
        seqs += got
    log("imported %d clips from %d files" % (len(seqs), len(files)))
    return seqs


def retarget(seq_paths):
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    assets = [reg.get_asset_by_object_path(p) for p in seq_paths]
    inputs = unreal.IKRetargetBatchOperationInputs()
    inputs.set_editor_property("assets_to_retarget", assets)
    inputs.set_editor_property("source_mesh", find_mesh(SRC_MESH_NAME))
    inputs.set_editor_property("target_mesh", find_mesh(TARGET_MESH_NAME))
    inputs.set_editor_property("ik_retarget_asset", unreal.load_asset(RETARGETER))
    inputs.set_editor_property("search", "A_Raider_")
    inputs.set_editor_property("replace", PREFIX)
    inputs.set_editor_property("target_path", OUT_FOLDER)
    inputs.set_editor_property("include_referenced_assets", False)
    inputs.set_editor_property("overwrite_existing_files", True)
    results = unreal.IKRetargetBatchOperation.run_batch_retarget_with_results(inputs)
    ok = 0
    for r in results:
        line = str(r)
        if "Retargeted" in line:
            ok += 1
        else:
            unreal.log_warning("[Mocap] " + line)
    unreal.EditorAssetLibrary.save_directory(OUT_FOLDER, only_if_is_dirty=True, recursive=False)
    log("retargeted %d of %d into %s" % (ok, len(assets), OUT_FOLDER))


if __name__ == "__main__":
    retarget(import_all())
