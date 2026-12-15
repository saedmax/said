---
name: blender-headless
description: Run Blender Python (bpy) scripts headless from the command line or with the pip bpy wheel, pass arguments, read reports, and write new headless tools. Use for any batch Blender job (foot lock, retarget, bake, export) instead of clicking in the UI.
---

# Blender headless

## Run a script
```sh
blender -b --factory-startup -P studio/blender/foot_lock.py -- IN_DIR OUT_DIR --rig auto
blender -b scene.blend -P bake.py -- --size 2048        # open a .blend first
blender -b --factory-startup --python-expr "import bpy; print(bpy.app.version_string)"
```
- `-b` = no UI. `--factory-startup` = ignore user prefs/add-ons (reproducible).
- Everything after `--` belongs to the script:
  `argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []`
- Exit with `sys.exit(1)` on failure so CI and PowerShell see it.

## Without a Blender install (cloud, CI)
```sh
python3.11 -m venv .venv && .venv/bin/pip install "numpy<2" bpy==4.4.0
.venv/bin/python -c "import bpy; print(bpy.app.version_string)"
```
`bpy` 4.4 wheels need Python 3.11. On Ubuntu install
`libxrender1 libxi6 libxkbcommon0 libsm6 libgl1 libxxf86vm1 libxfixes3`.
Cloud sessions cannot reach download.blender.org; the PC has Blender 4.4.

## Writing a new tool
- Pure math in `<tool>_core.py` (no `bpy`), tested on any Python.
- `bpy` driver: import -> process -> export, one clip/asset at a time,
  `bpy.ops.wm.read_factory_settings(use_empty=True)` between files.
- Write `<out>/<tool>_report.json` with numbers QA can check.
- Real-`bpy` test builds its own tiny fixture (no binary files in git).

## Common bpy gotchas
- `bpy.ops` needs the right context/mode; prefer data API (`obj.data`, `action.fcurves`).
- Visual-keying bake: `bpy.ops.nla.bake(..., visual_keying=True, clear_constraints=True)`.
- Units: Blender metres; Unreal centimetres (FBX export handles scale).
