"""Import the Blender football stadium into UE 5.9 and (optionally) place it in L_Football.

Run inside the editor (Output Log -> Python, or Tools -> Execute Python Script):
    py "D:/AI-Game-Studio-UE/WaterBalloonUE2_Football/Import/FootballStadium/ue_import_stadium.py"
Options (pass after the path, e.g. via unreal.PythonScriptLibrary or edit the defaults below):
    --src DIR        folder with SM_FB_*.fbx and Textures/ (default: this file's folder)
    --place          also open L_Football and spawn/replace the stadium actors
    --hide-old       hide old visual actors (FB_Line_*, and labels containing Wall/Floor)
    --z CM           height of the turf top (default 0)

What it does:
  1. Imports the 4 PNGs as textures and builds 4 simple materials (no Nanite, no WPO):
     M_FB_Pitch, M_FB_Stadium (opaque), M_FB_Crowd (masked), M_FB_Net (masked, two-sided).
  2. Imports SM_FB_*.fbx as static meshes with their UCX collision, Nanite off,
     lightmap UVs on, no auto collision. Adds SM_FB_Stands_LOD1 as LOD1 of SM_FB_Stands.
  3. With --place: spawns FB_Stadium_* actors (static), two goals at X = +/-1600 cm with
     tags Post (frame) and Net (net), and stands/floodlights with no collision.
"""
import os
import sys

import unreal

DEST = "/Game/WaterBalloon/Football/Stadium"
MAP = "/Game/WaterBalloon/Maps/L_Football"
GOAL_X = 1600.0
MESHES = ["SM_FB_Pitch", "SM_FB_AdBoards", "SM_FB_GoalFrame", "SM_FB_GoalNet",
          "SM_FB_Stands", "SM_FB_Floodlights"]
TEXTURES = {"M_FB_Pitch": "T_FB_Pitch", "M_FB_Stadium": "T_FB_Atlas",
            "M_FB_Crowd": "T_FB_Crowd", "M_FB_Net": "T_FB_Net"}
MASKED = {"M_FB_Crowd", "M_FB_Net"}
NO_COLLISION = {"SM_FB_Stands", "SM_FB_Floodlights"}

ATL = unreal.AssetToolsHelpers.get_asset_tools()
EAL = unreal.EditorAssetLibrary
MEL = unreal.MaterialEditingLibrary


def log(msg):
    unreal.log(f"[Stadium] {msg}")


def parse_args(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    a = {"src": here, "place": False, "hide_old": False, "z": 0.0}
    i = 0
    while i < len(argv):
        k = argv[i]
        if k == "--src":
            a["src"] = argv[i + 1]
            i += 1
        elif k == "--z":
            a["z"] = float(argv[i + 1])
            i += 1
        elif k == "--place":
            a["place"] = True
        elif k == "--hide-old":
            a["hide_old"] = True
        i += 1
    return a


def import_files(files, dest, options=None):
    tasks = []
    for f in files:
        t = unreal.AssetImportTask()
        t.filename = f
        t.destination_path = dest
        t.automated = True
        t.replace_existing = True
        t.save = True
        if options is not None:
            t.options = options
        tasks.append(t)
    ATL.import_asset_tasks(tasks)
    return [p for t in tasks for p in t.imported_object_paths]


def fbx_options():
    ui = unreal.FbxImportUI()
    ui.import_mesh = True
    ui.import_as_skeletal = False
    ui.import_animations = False
    ui.import_materials = False
    ui.import_textures = False
    ui.mesh_type_to_import = unreal.FBXImportType.FBXIT_STATIC_MESH
    sm = ui.static_mesh_import_data
    sm.combine_meshes = True
    sm.auto_generate_collision = False
    sm.generate_lightmap_u_vs = True
    sm.remove_degenerates = True
    sm.normal_import_method = unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS
    try:
        sm.build_nanite = False
    except Exception:  # property name differs between versions
        pass
    return ui


def make_material(name, tex):
    path = f"{DEST}/Materials/{name}"
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    mat = ATL.create_asset(name, f"{DEST}/Materials", unreal.Material, unreal.MaterialFactoryNew())
    ts = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -400, 0)
    ts.texture = tex
    MEL.connect_material_property(ts, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    rough = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant, -400, 250)
    rough.r = 0.9 if name != "M_FB_Stadium" else 0.7
    MEL.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    if name in MASKED:
        mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        mat.set_editor_property("opacity_mask_clip_value", 0.4)
        MEL.connect_material_property(ts, "A", unreal.MaterialProperty.MP_OPACITY_MASK)
    if name == "M_FB_Net":
        mat.set_editor_property("two_sided", True)
    MEL.recompile_material(mat)
    EAL.save_loaded_asset(mat)
    return mat


def setup_mesh(mesh, mats, src):
    name = mesh.get_name()
    for i, slot in enumerate(mesh.static_materials):
        m = mats.get(str(slot.material_slot_name))
        if m:
            mesh.set_material(i, m)
    try:
        ns = mesh.get_editor_property("nanite_settings")
        ns.enabled = False
        mesh.set_editor_property("nanite_settings", ns)
    except Exception as e:  # noqa: BLE001
        log(f"nanite flag not set on {name}: {e}")
    if name == "SM_FB_Stands":
        lod = os.path.join(src, "SM_FB_Stands_LOD1.fbx")
        try:
            ses = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
            ses.import_lod(mesh, 1, lod)
            ses.set_lod_screen_sizes(mesh, [1.0, 0.25]) if hasattr(ses, "set_lod_screen_sizes") else None
            log("LOD1 added to SM_FB_Stands")
        except Exception as e:  # noqa: BLE001
            log(f"LOD1 import failed ({e}); add it by hand: Static Mesh editor -> LOD Import -> LOD 1")
    EAL.save_loaded_asset(mesh)


def spawn(mesh, label, loc, yaw=0.0, tags=(), collide=True):
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in eas.get_all_level_actors():
        if a.get_actor_label() == label:
            eas.destroy_actor(a)
    actor = eas.spawn_actor_from_object(mesh, unreal.Vector(*loc), unreal.Rotator(0, 0, yaw))
    actor.set_actor_label(label)
    comp = actor.static_mesh_component
    comp.set_mobility(unreal.ComponentMobility.STATIC)
    if not collide:
        comp.set_collision_profile_name("NoCollision")
        comp.set_editor_property("cast_shadow", label.endswith("Stands"))
    else:
        comp.set_collision_profile_name("BlockAll")
    actor.tags = [unreal.Name(t) for t in tags]
    if tags:
        comp.component_tags = [unreal.Name(t) for t in tags]
    return actor


def place(meshes, z, hide_old):
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.load_level(MAP)
    spawn(meshes["SM_FB_Pitch"], "FB_Stadium_Pitch", (0, 0, z))
    spawn(meshes["SM_FB_AdBoards"], "FB_Stadium_Boards", (0, 0, z))
    spawn(meshes["SM_FB_Stands"], "FB_Stadium_Stands", (0, 0, z), collide=False)
    spawn(meshes["SM_FB_Floodlights"], "FB_Stadium_Floodlights", (0, 0, z), collide=False)
    for side, x, yaw in (("East", GOAL_X, 0.0), ("West", -GOAL_X, 180.0)):
        spawn(meshes["SM_FB_GoalFrame"], f"FB_Stadium_Goal{side}_Frame", (x, 0, z), yaw, tags=("Post",))
        spawn(meshes["SM_FB_GoalNet"], f"FB_Stadium_Goal{side}_Net", (x, 0, z), yaw, tags=("Net",))
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    old = []
    for a in eas.get_all_level_actors():
        lab = a.get_actor_label()
        if lab.startswith("FB_Stadium_"):
            continue
        if lab.startswith("FB_Line_") or (lab.startswith("FB_") and any(k in lab for k in ("Wall", "Floor"))):
            old.append(a)
    for a in old:
        log(f"old visual actor: {a.get_actor_label()}" + (" -> hidden" if hide_old else ""))
        if hide_old:
            a.set_actor_hidden_in_game(True)
            a.set_is_temporarily_hidden_in_editor(True)
            comp = a.get_component_by_class(unreal.PrimitiveComponent)
            if comp and "Line" in a.get_actor_label():
                comp.set_collision_profile_name("NoCollision")
    les.save_current_level()
    log("placed and saved L_Football")


def main(argv):
    args = parse_args(argv)
    src = args["src"]
    tex_paths = import_files([os.path.join(src, "Textures", f"{t}.png") for t in TEXTURES.values()],
                             f"{DEST}/Textures")
    log(f"textures: {tex_paths}")
    mats = {}
    for mname, tname in TEXTURES.items():
        tex = unreal.load_asset(f"{DEST}/Textures/{tname}")
        if tname == "T_FB_Pitch":
            tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD)
            tex.set_editor_property("max_texture_size", 2048)
        mats[mname] = make_material(mname, tex)
    paths = import_files([os.path.join(src, f"{m}.fbx") for m in MESHES], DEST, fbx_options())
    log(f"meshes: {paths}")
    meshes = {}
    for m in MESHES:
        mesh = unreal.load_asset(f"{DEST}/{m}")
        if mesh is None:
            raise RuntimeError(f"{m} did not import; check the Output Log for FBX errors")
        setup_mesh(mesh, mats, src)
        meshes[m] = mesh
    if args["place"]:
        place(meshes, args["z"], args["hide_old"])
    log("done")


if __name__ == "__main__":
    main(sys.argv[1:])
