---
name: fbx-to-unreal
description: Export settings and naming rules for moving meshes, skeletal meshes and animations from Blender to Unreal Engine 5 as FBX, plus the import checks. Use whenever an asset or clip crosses from Blender to Unreal or back.
---

# Blender -> Unreal (FBX)

## Naming
| Kind | Name |
|---|---|
| Static mesh | `SM_<Name>`, LODs `SM_<Name>_LOD1`, collision `UCX_SM_<Name>_00` |
| Skeletal mesh | `SK_<Name>` |
| Animation | `A_<Set>_<Move>[_R|_L][_Mirror]` (football: `A_FB_*`) |
| Material / texture | `M_<Name>` / `T_<Name>_BC`, `_N`, `_ORM` |
| Blender-cleaned clip re-imported | original name + `_BL` |

## Export (Blender 4.4 FBX exporter)
- Apply all transforms first (Ctrl+A); armature object scale 1.0.
- Scale 1.0, "Apply Scalings: FBX Units Scale".
- Axes: exporter defaults. If an asset imports rotated, fix the source or
  record the override here (do not guess per asset).
- Static: Smoothing "Face", Tangent Space on, include `UCX_` meshes.
- Skeletal: Add Leaf Bones **off**, Only Deform Bones **on**, Bake Animation
  **on**, NLA strips/All Actions **off** unless exporting several actions on purpose.
- Headless: `bpy.ops.export_scene.fbx(filepath=..., use_selection=True, add_leaf_bones=False, use_armature_deform_only=True, bake_anim=True, bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False)`

## Import (Unreal)
- Animations: import onto the existing skeleton `SK_UEFN_Mannequin`; never
  create a new skeleton for clips.
- Football clips from the round trip land in `/Game/WaterBalloon/Football/AnimsBlender`.
- Check after import: no "bone not found" warnings; frame count and length
  equal the source; root motion flag matches `fb_clips.json`.
- Normal maps from Blender are OpenGL; enable "Flip Green Channel" on the texture.

## Round trip for football clips
`studio/pc/foot_lock_pipeline.ps1` (editor closed) = `ue_fbx_roundtrip.py export`
-> `studio/blender/foot_lock.py` -> `ue_fbx_roundtrip.py import`.
