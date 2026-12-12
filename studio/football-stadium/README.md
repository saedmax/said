# Football stadium: import and placement (UE 5.9)

Project: `D:\AI-Game-Studio-UE\WaterBalloonUE2_Football`, map `/Game/WaterBalloon/Maps/L_Football`.
Built headless with Blender 4.4 (`src/build_stadium.py`). Previews: `preview_*.png`.

## What is in the folder

| File | What | Tris | Collision |
|---|---|---|---|
| SM_FB_Pitch.fbx | 36 x 23 m turf, all markings baked in the texture | 64 | 1 box, top at Z 0 |
| SM_FB_AdBoards.fbx | 0.9 m ad boards at X ±18 m, Y ±11.5 m | ~190 | 4 invisible 4 m walls (replace the old blue walls) |
| SM_FB_GoalFrame.fbx | one goal: posts 12 cm, mouth 3.2 m, crossbar underside 1.6 m | ~310 | 3 boxes (posts, bar) → tag `Post` |
| SM_FB_GoalNet.fbx | net, masked texture | 8 (two-sided material) | 4 thin boxes → tag `Net` |
| SM_FB_Stands.fbx (+ _LOD1) | 4 stands, crowd strips, 2 roofs, apron, outer grass | ~640 / 250 | none |
| SM_FB_Floodlights.fbx | 4 corner towers 24 m | 64 | none |
| Textures/ | T_FB_Pitch 2048x1024, T_FB_Atlas 2048², T_FB_Crowd 1024² (alpha), T_FB_Net 256² (alpha) | | |

Total about 1,600 triangles, 4 materials, 4 textures. No Nanite, no WPO, no translucency (masked only).

Units: Blender metres, FBX in cm. Pivot of every mesh is the pitch centre on the turf, except the
goal meshes, whose pivot is the goal-line centre on the ground with the net toward +X.

## Fast way (script)

1. Copy this whole folder to `D:\AI-Game-Studio-UE\WaterBalloonUE2_Football\Import\FootballStadium\`.
2. In the editor Output Log (Python):
   ```
   py "D:/AI-Game-Studio-UE/WaterBalloonUE2_Football/Import/FootballStadium/ue_import_stadium.py" --place
   ```
   It imports textures, makes the 4 materials, imports the meshes (Nanite off, UCX collision,
   LOD1 for the stands), opens L_Football, spawns `FB_Stadium_*` actors and saves the level.
   It only *lists* old actors (`FB_Line_*`, `FB_*Wall*`, `FB_*Floor*`). Add `--hide-old` to hide them.
3. Check, then delete the old floor, blue walls, old goals and `FB_Line_*` by hand if all looks right.

The script was not run in UE yet (written in the cloud). If an API call fails, the log line
`[Stadium] ...` says which step; do that step by hand as below.

## By hand

1. Import the 4 PNGs to `/Game/WaterBalloon/Football/Stadium/Textures`.
2. Materials in `/Game/WaterBalloon/Football/Stadium/Materials`: TextureSample → Base Color, Roughness 0.9.
   - `M_FB_Crowd`: Blend Mode Masked, alpha → Opacity Mask (clip 0.4).
   - `M_FB_Net`: same plus Two Sided.
3. Import the FBX files (Static Mesh, Combine Meshes on, Auto Generate Collision **off**, Import Materials off,
   Generate Lightmap UVs on, Build Nanite **off**). Assign the materials by slot name.
4. SM_FB_Stands → Static Mesh editor → LOD Import → LOD 1 → `SM_FB_Stands_LOD1.fbx`, screen size 0.25.
5. Place at the world origin (turf top must sit on the current floor top, normally Z 0):
   - Pitch, AdBoards, Stands, Floodlights at (0, 0, 0).
   - GoalFrame + GoalNet at (1600, 0, 0) yaw 0 and (-1600, 0, 0) yaw 180.
   - Actor tags: frames `Post`, nets `Net` (the ball plugin reads them).
   - Stands and Floodlights: Collision preset NoCollision. Others: BlockAll. All Static mobility.
6. Remove or hide the old floor, blue walls, old goals and `FB_Line_*` (the lines are in the turf texture now).
   Keep BP_FootballMatch, the goal triggers, player starts and the ball.

## Lighting for the low preset

- One Directional Light (Stationary, intensity ~6 lux, pitch -45°, yaw 140°), Sky Light (Stationary,
  real-time capture off), Sky Atmosphere. No Lumen needed: the scene is lit with the sky light.
- Do not add point/spot lights for the floodlight heads; they are just white panels.
- Crowd strips cast shadows only through the Stands actor; turn Cast Shadow off on it if shadows cost too much.

## Things to check in PIE

- Ball hits the posts and net as before (goal mouth is the same: 3.2 m x 1.6 m at X ±1600).
- Ball and players stay inside (invisible 4 m walls on the boards, like the old walls).
- The goal trigger in BP_FootballMatch still lines up with the new goal (same position as the old one).
- FPS with `stat unit` before and after (the stadium should cost well under 1 ms).
