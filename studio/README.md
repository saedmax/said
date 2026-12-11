# AI Game Studio tooling

Everything the studio uses to build game content outside the engine, kept under
version control and tested on every push. (The rest of this repo is the unrelated
Sentence Builder web app.)

| Folder | What it does |
|---|---|
| `football-physics/` | Football ball model: Python reference (`ballphys.py`), UE plugin `FootballBallPhysics`, interactive lab `ball_preview.html`, C++ vs Python check. See its README. |
| `football-anim/` | Unreal editor Python that authors the `A_FB_*` football clips from pose data (`football_poses.py`), the FBX round trip to Blender (`ue_fbx_roundtrip.py`), design notes and the gameplay wiring spec. |
| `blender/` | Reusable Blender tools. `foot_lock.py` removes foot sliding from any FBX clip (UE5, Mixamo or Rigify rig). |
| `pc/` | PowerShell for the Windows PC: `install.ps1` (copy into the project with backup) and `foot_lock_pipeline.ps1` (Unreal → Blender → Unreal in one command). |
| `tools/studio.py` | One entry point: `check`, `package`, `preview`, `catalog`. |

## Daily use

```sh
python studio/tools/studio.py check      # all offline tests (+ C++ check if g++ exists)
python studio/tools/studio.py package    # dist/studio-pc.zip for the PC
python studio/tools/studio.py preview    # dist/moves_preview.json (data for the moves preview page)
python studio/tools/studio.py catalog    # dist/data/*.csv: gameplay DataTables (below)
```

## Gameplay data from one source

Timings and kick strengths used to be typed into Blueprints by hand (0.333 s, 1300 cm/s...).
Now they are generated and shipped in the package under `Data/`:

| File | Made by | What gameplay reads from it |
|---|---|---|
| `FB_ClipEvents.csv` | `football-anim/clip_catalog.py` from `football_poses.CLIPS` | Row `<Clip>.<Event>` (e.g. `A_FB_Shoot_R.contact`) → `Time` in seconds, for `_Mirror` clips too |
| `fb_clips.json` | same | Per clip: length, events, root motion, mirror source |
| `FB_PassTable.csv` | `football-physics/kick_table.py` with the real ball model | Per distance: ground pass speed (arrives at 4 m/s, easy to trap), lofted pass speed at 30° that lands on the target, flight time, apex |

`Scripts/ue_import_data_tables.py` loads them into `DT_FB_ClipEvents` and `DT_FB_PassTable`
(create the two row structs once; the script header lists their members).

Guard rails: `clip_catalog.lint()` rejects events or keys outside a clip and duplicate names;
`test_clip_catalog.py` fails if any `x.xxx s` time in `wiring_spec.md` no longer matches a clip
event, so the spec and the clips cannot drift apart silently.

The Blender suite needs Python 3.11 with the `bpy` wheel; without it `check` says SKIPPED:

```sh
python3.11 -m venv .venv && .venv/bin/pip install "numpy<2" bpy==4.4.0 pytest
.venv/bin/python studio/tools/studio.py check
```

CI (`.github/workflows/studio.yml`) runs both: the offline suites on Python 3.12, and the real
Blender foot lock on 3.11. It also uploads `studio-pc.zip` as a build artifact.

## Foot lock

```sh
blender -b --factory-startup -P studio/blender/foot_lock.py -- IN_DIR OUT_DIR [--rig auto|ue5|mixamo|rigify]
        [--low-cm 3.5] [--still-cm 1.2] [--min-span 3] [--ramp 2] [--only CLIP ...]
```

A foot counts as planted when the ankle is within `--low-cm` of its lowest point and moves less
than `--still-cm` per frame for at least `--min-span` frames. Each plant is pinned with a 2-bone
IK, baked to keys, and exported. `foot_lock_report.json` gives the slide in cm before and after
per foot, so a regression is a number, not a feeling. The detection math lives in
`foot_lock_core.py` (plain Python, unit-tested); `rigs.py` holds bone-name presets. To support a
new rig, add its lower-leg and ankle bones there.

## Adding a new tool

1. Put the code in its own folder under `studio/` and keep engine/Blender imports out of the
   math so it can be tested offline.
2. Add tests next to it and add the folder to `testpaths` in `studio/pytest.ini`.
3. If it must run on the PC, add it to `PACKAGE` in `tools/studio.py`.

## Not verified yet

- `ue_import_data_tables.py` has not run in the editor yet (needs the two structs).

- `foot_lock_pipeline.ps1` has not been run on the PC. The commandlet call
  (`UnrealEditor-Cmd -run=pythonscript -script="... export"`) is the documented form, but
  how `ue_fbx_roundtrip.py` receives `export`/`import` under the commandlet needs a first run.
- The PowerShell scripts were written without a Windows shell to test them.
