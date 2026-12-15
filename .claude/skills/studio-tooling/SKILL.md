---
name: studio-tooling
description: How to test, package and ship the AI game studio's own tools in studio/ (studio.py check/package/preview/catalog, CI, PC package install). Use before changing or running anything under studio/.
---

# Studio tooling

Read `studio/README.md` for the full picture. Short version:

| Command | What it does |
|---|---|
| `python studio/tools/studio.py check` | All offline suites: ball physics, C++ vs Python (if g++), pose math, foot-lock core, Blender foot lock (if `bpy` importable, else SKIPPED) |
| `python studio/tools/studio.py package` | `dist/studio-pc.zip` + `MANIFEST.txt` (SHA-256 per file) |
| `python studio/tools/studio.py catalog` | Lint clips; write `FB_ClipEvents.csv`, `fb_clips.json`, `FB_PassTable.csv` |
| `python studio/tools/studio.py preview` | `dist/moves_preview.json` |

Real Blender tests locally:

```sh
python3.11 -m venv .venv && .venv/bin/pip install "numpy<2" bpy==4.4.0 pytest
.venv/bin/python studio/tools/studio.py check
```

On the PC (PowerShell, from the unzipped package):

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1            # -WithPlugin, -WhatIf
powershell -ExecutionPolicy Bypass -File foot_lock_pipeline.ps1 # -Step export|blender|import, -Only ...
```

Defaults: project `D:\AI-Game-Studio-UE\WaterBalloonUE2_Football`, engine
`D:\Epic\UE_5.9`, Blender on PATH or under `C:\Program Files\Blender Foundation\`.

## Adding a tool
1. Own folder under `studio/`; engine/Blender imports out of the math.
2. Tests next to it; add the folder to `testpaths` in `studio/pytest.ini`.
3. Runs on the PC? Add it to `PACKAGE` in `studio/tools/studio.py`.
4. "SKIPPED" is not "passed": say which suites skipped when reporting.
