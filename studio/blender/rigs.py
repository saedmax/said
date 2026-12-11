"""Bone-name presets for the rigs the studio uses.

Each preset maps a side ("l" / "r") to (lower-leg bone, ankle bone). The IK
chain is two bones ending at the lower-leg bone's tail, so the lower-leg bone
must be the direct parent of the ankle bone.
"""

RIGS = {
    # UE5 / UEFN mannequin (Manny, Quinn, SK_UEFN_Mannequin).
    "ue5": {"l": ("calf_l", "foot_l"), "r": ("calf_r", "foot_r")},
    # Mixamo characters (Raider mesh, most marketplace downloads).
    "mixamo": {"l": ("mixamorig:LeftLeg", "mixamorig:LeftFoot"),
               "r": ("mixamorig:RightLeg", "mixamorig:RightFoot")},
    # Rigify DEF bones (Blender's own human metarig).
    "rigify": {"l": ("DEF-shin.L", "DEF-foot.L"), "r": ("DEF-shin.R", "DEF-foot.R")},
}


def detect_rig(bone_names):
    """Return the first preset whose four bones all exist, else None."""
    names = set(bone_names)
    for key, sides in RIGS.items():
        if all(b in names for pair in sides.values() for b in pair):
            return key
    # Mixamo exports sometimes drop the "mixamorig:" prefix.
    if {"LeftLeg", "LeftFoot", "RightLeg", "RightFoot"} <= names:
        return "mixamo_noprefix"
    return None


RIGS["mixamo_noprefix"] = {"l": ("LeftLeg", "LeftFoot"), "r": ("RightLeg", "RightFoot")}
