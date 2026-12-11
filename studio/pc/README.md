# Studio package for the PC

Built by `python studio/tools/studio.py package` from the repo. Unzip anywhere, then:

```powershell
# 1. Copy scripts into the project (replaced files are backed up to Saved\StudioBackup\<time>)
powershell -ExecutionPolicy Bypass -File install.ps1
#    add -WithPlugin to also copy the FootballBallPhysics source (rebuild it afterwards)
#    add -WhatIf to only list what would be copied

# 2. Remove foot sliding from the A_FB_* clips (editor CLOSED)
powershell -ExecutionPolicy Bypass -File foot_lock_pipeline.ps1
#    one step only:   -Step export | blender | import
#    some clips only: -Step blender -Only A_FB_Receive_R A_FB_Pass_R
```

Defaults: project `D:\AI-Game-Studio-UE\WaterBalloonUE2_Football`, engine `D:\Epic\UE_5.9`,
Blender found on PATH or under `C:\Program Files\Blender Foundation\`. Override with
`-Project`, `-Engine`, `-Blender`.

`MANIFEST.txt` lists every file with its SHA-256, so you can tell which build is installed.
