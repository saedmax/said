"""Key poses for the Three.js football clips on the Mixamo X Bot (data only).

Times are seconds (sampled at 30 fps). Op convention: see clip_core.py and
studio/football-anim/football_poses.py (shoot / pass / header / keeper poses
here are adapted from the UE pose data there, retimed to the web clip lengths).

Per clip:
  keys        {time: pose}; a pose is {bone: [(A, B, deg), ...], "_off": (fwd, right, up) cm}
  plant       {"l"/"r": [(t0, t1), ...]} spans where that foot is locked to the floor
              (2-bone IK + flat sole); planted legs bend through the pelvis height,
              so a planted leg's thigh/knee ops only set the knee direction.
  events      gameplay times in seconds; "contact" names the main one.
  travel_axis None = in place (pelvis XY fixed to the idle pose); "right"/"left" =
              pelvis may travel that way (keeper dives).
  loop        True = last key equals the first (seamless loop).
  plant_at_base  True = every plant locks at the idle foot spot (loops).
"""

from clip_core import mirror_clip

FPS = 30

ARMS_LOOSE = {"LeftArm": [("D", "OUT", 8)], "RightArm": [("D", "OUT", 8)]}
ARMS_BALANCE = {"LeftArm": [("D", "OUT", 35), ("D", "F", 10)], "RightArm": [("D", "OUT", 30)],
                "LeftForeArm": [("D", "F", 15)], "RightForeArm": [("D", "F", 12)]}
LOOK_BALL = {"Spine": [("U", "F", 6)], "Spine2": [("U", "F", 4)], "Neck": [("U", "F", 6)],
             "Head": [("U", "F", 10)]}


def pose(*bases, **bones):
    out = {}
    for b in bases:
        for k, v in b.items():
            out[k] = tuple(v) if k == "_off" else list(v)
    for name, ops in bones.items():
        out[name] = tuple(ops) if name == "_off" else list(ops)
    return out


def down(cm):
    return (0.0, 0.0, -cm)


# ----------------------------------------------------------------- SHOOT ----
# Instep drive, right foot. Left foot planted beside the ball the whole clip,
# backswing top 0.18 s, strike 0.30 s (laces, ankle locked toe-down), high
# follow-through, kicking foot lands back under the body at ~0.6 s.
SHOOT = {
    "name": "shoot", "duration": 0.9, "events": {"backswing_top": 0.18, "strike": 0.30, "land": 0.62},
    "contact": "strike", "strike_foot": "r",
    "plant": {"l": [(0.0, 0.9)], "r": [(0.0, 0.03), (0.62, 0.9)]},
    "keys": {
        0.0: pose(),
        0.08: pose(LOOK_BALL, Hips=[("F", "R", 10)], Spine=[("U", "L", 4), ("U", "F", 6)],
                   LeftArm=[("D", "OUT", 45), ("D", "F", 15)], RightArm=[("D", "B", 20)],
                   RightUpLeg=[("D", "B", 15)], RightLeg=[("D", "B", 50)], RightFoot=[("D", "B", 20)],
                   LeftUpLeg=[("D", "F", 10)], LeftLeg=[("D", "B", 20)], _off=down(4)),
        0.18: pose(LOOK_BALL, Hips=[("F", "R", 18)], Spine=[("U", "L", 6), ("U", "B", 3)],
                   Head=[("U", "F", 14)],
                   LeftArm=[("D", "OUT", 75), ("D", "F", 20)], LeftForeArm=[("D", "F", 20)],
                   RightArm=[("D", "B", 30), ("D", "OUT", 15)],
                   RightUpLeg=[("D", "B", 29)], RightLeg=[("D", "B", 95)], RightFoot=[("D", "B", 30)],
                   LeftUpLeg=[("D", "F", 12)], LeftLeg=[("D", "B", 25)], _off=down(7)),
        0.25: pose(LOOK_BALL, Hips=[("F", "L", 2)], Spine=[("U", "L", 6), ("U", "F", 8)],
                   Head=[("U", "F", 14)],
                   LeftArm=[("D", "OUT", 65), ("D", "F", 10)], RightArm=[("D", "OUT", 20)],
                   RightUpLeg=[("D", "F", 12)], RightLeg=[("D", "B", 75)], RightFoot=[("D", "B", 38)],
                   LeftUpLeg=[("D", "F", 12)], LeftLeg=[("D", "B", 25)], _off=down(8)),
        0.30: pose(LOOK_BALL, Hips=[("F", "L", 20)], Spine=[("U", "F", 12)], Head=[("U", "F", 16)],
                   LeftArm=[("D", "OUT", 50), ("D", "B", 10)], RightArm=[("D", "OUT", 30), ("D", "F", 10)],
                   RightUpLeg=[("D", "F", 26)], RightLeg=[("D", "B", 18)], RightFoot=[("D", "B", 32)],
                   LeftUpLeg=[("D", "F", 12)], LeftLeg=[("D", "B", 25)], _off=down(8)),
        0.42: pose(Hips=[("F", "L", 28)], Spine=[("U", "F", 6)], Head=[("U", "F", 6)],
                   LeftArm=[("D", "OUT", 40), ("D", "B", 20)], RightArm=[("D", "OUT", 35), ("D", "F", 25)],
                   RightUpLeg=[("D", "F", 62)], RightLeg=[("D", "B", 15)], RightFoot=[("D", "B", 40)],
                   _off=down(5)),
        0.56: pose(ARMS_LOOSE, Hips=[("F", "L", 12)], Spine=[("U", "F", 6)],
                   RightUpLeg=[("D", "F", 14)], RightLeg=[("D", "B", 18)], RightFoot=[("D", "F", 4)],
                   _off=down(4)),
        0.72: pose(ARMS_LOOSE, Hips=[("F", "L", 4)], Spine=[("U", "F", 3)], _off=down(2)),
        0.9: pose(),
    },
}

# ------------------------------------------------------------------ PASS ----
# Inside-foot side pass: right thigh turned out ~70 deg, ankle locked toe-up,
# short swing through the middle of the ball; strike 0.22 s.
PASS = {
    "name": "pass", "duration": 0.7, "events": {"strike": 0.22, "land": 0.5},
    "contact": "strike", "strike_foot": "r",
    "plant": {"l": [(0.0, 0.7)], "r": [(0.0, 0.03), (0.5, 0.7)]},
    "keys": {
        0.0: pose(),
        0.1: pose(LOOK_BALL, ARMS_BALANCE, Hips=[("F", "R", 10)],
                  RightUpLeg=[("F", "R", 60), ("D", "B", 18)], RightLeg=[("D", "B", 40)],
                  RightFoot=[("D", "F", 15)], LeftLeg=[("D", "B", 15)], _off=down(4)),
        0.22: pose(LOOK_BALL, ARMS_BALANCE, Hips=[("F", "R", 5)], Spine=[("U", "F", 10)],
                   RightUpLeg=[("F", "R", 65), ("D", "F", 16)], RightLeg=[("D", "B", 16)],
                   RightFoot=[("D", "F", 20)], _off=down(5)),
        0.34: pose(ARMS_LOOSE, Spine=[("U", "F", 5)], Head=[("U", "F", 4)],
                   RightUpLeg=[("F", "R", 55), ("D", "F", 32)], RightLeg=[("D", "B", 12)],
                   RightFoot=[("D", "F", 15)], _off=down(4)),
        0.47: pose(ARMS_LOOSE, RightUpLeg=[("F", "R", 10), ("D", "F", 6)], RightLeg=[("D", "B", 12)],
                   RightFoot=[("D", "F", 5)], _off=down(2)),
        0.7: pose(),
    },
}

# ------------------------------------------------------------------- LOB ----
# Chip / lob: like the shot but leaning back, foot gets under the ball
# (strike 0.25 s), long high follow-through.
LOB = {
    "name": "lob", "duration": 0.8, "events": {"strike": 0.25, "land": 0.58},
    "contact": "strike", "strike_foot": "r",
    "plant": {"l": [(0.0, 0.8)], "r": [(0.0, 0.03), (0.58, 0.8)]},
    "keys": {
        0.0: pose(),
        0.08: pose(Hips=[("F", "R", 10)], Spine=[("U", "B", 4)], Head=[("U", "F", 12)],
                   LeftArm=[("D", "OUT", 40), ("D", "F", 10)], RightArm=[("D", "B", 15)],
                   RightUpLeg=[("D", "B", 15)], RightLeg=[("D", "B", 50)], RightFoot=[("D", "B", 15)],
                   _off=down(4)),
        0.16: pose(Hips=[("F", "R", 15)], Spine=[("U", "B", 8)], Spine1=[("U", "B", 4)], Head=[("U", "F", 18)],
                   LeftArm=[("D", "OUT", 70), ("D", "F", 15)], LeftForeArm=[("D", "F", 15)],
                   RightArm=[("D", "OUT", 25), ("D", "B", 20)],
                   RightUpLeg=[("D", "B", 25)], RightLeg=[("D", "B", 85)], RightFoot=[("D", "B", 20)],
                   _off=down(7)),
        0.25: pose(Hips=[("F", "L", 14)], Spine=[("U", "B", 14)], Spine1=[("U", "B", 6)], Head=[("U", "F", 22)],
                   LeftArm=[("D", "OUT", 60), ("D", "B", 10)], RightArm=[("D", "OUT", 40), ("D", "F", 10)],
                   RightUpLeg=[("D", "F", 30)], RightLeg=[("D", "B", 25)], RightFoot=[("D", "B", 12)],
                   _off=down(9)),
        0.38: pose(Hips=[("F", "L", 20)], Spine=[("U", "B", 12)], Spine1=[("U", "B", 4)], Head=[("U", "F", 12)],
                   LeftArm=[("D", "OUT", 50), ("D", "B", 15)], RightArm=[("D", "OUT", 40), ("D", "F", 20)],
                   RightUpLeg=[("D", "F", 72)], RightLeg=[("D", "B", 10)], RightFoot=[("D", "B", 25)],
                   _off=down(7)),
        0.55: pose(ARMS_LOOSE, Hips=[("F", "L", 8)], Spine=[("U", "B", 3)],
                   RightUpLeg=[("D", "F", 10)], RightLeg=[("D", "B", 14)], RightFoot=[("D", "F", 4)],
                   _off=down(3)),
        0.8: pose(),
    },
}

# ---------------------------------------------------------- SLIDE TACKLE ----
# Drop onto the left hip: left leg folds under, right leg shoots out straight,
# torso leans back, left hand reaches back to the grass, right arm up. Ends on
# the ground (the game moves the body along; chain a get-up after it).
_SLIDE_FULL = dict(
    Hips=[("U", "B", 40), ("U", "L", 34)], Spine=[("U", "F", 8)], Spine1=[("U", "R", 12), ("U", "F", 4)],
    Spine2=[("U", "R", 6)], Neck=[("U", "F", 10)], Head=[("U", "F", 22), ("U", "R", 6)],
    RightUpLeg=[("D", "F", 45)], RightLeg=[("D", "B", 4)], RightFoot=[("D", "F", 15)],
    LeftUpLeg=[("D", "F", 45), ("D", "OUT", 48)], LeftLeg=[("D", "B", 135)], LeftFoot=[("D", "B", 20)],
    LeftArm=[("D", "OUT", 60), ("D", "B", 12)], LeftForeArm=[("D", "F", 20)],
    RightArm=[("D", "OUT", 80), ("D", "F", 20)], RightForeArm=[("D", "F", 25)],
)
SLIDE_TACKLE = {
    "name": "slide_tackle", "duration": 0.9, "events": {"ground": 0.36, "contact": 0.45},
    "contact": "contact", "strike_foot": "r",
    "plant": {"l": [(0.0, 0.05)], "r": [(0.0, 0.05)]},
    "keys": {
        0.0: pose(),
        0.12: pose(Spine=[("U", "B", 5)], Head=[("U", "F", 8)],
                   LeftUpLeg=[("D", "F", 30)], LeftLeg=[("D", "B", 70)], LeftFoot=[("D", "B", 10)],
                   RightUpLeg=[("D", "F", 35)], RightLeg=[("D", "B", 25)],
                   LeftArm=[("D", "OUT", 30)], RightArm=[("D", "OUT", 40)], _off=down(28)),
        0.26: pose(Hips=[("U", "B", 22), ("U", "L", 18)], Spine=[("U", "F", 4)], Spine1=[("U", "R", 8)],
                   Head=[("U", "F", 20)],
                   RightUpLeg=[("D", "F", 55)], RightLeg=[("D", "B", 10)], RightFoot=[("D", "F", 10)],
                   LeftUpLeg=[("D", "F", 45), ("D", "OUT", 18)], LeftLeg=[("D", "B", 95)], LeftFoot=[("D", "B", 20)],
                   LeftArm=[("D", "OUT", 35), ("D", "B", 10)], RightArm=[("D", "OUT", 65), ("D", "F", 10)],
                   _off=down(58)),
        0.4: pose(_SLIDE_FULL, _off=down(72)),
        0.6: pose(_SLIDE_FULL, RightUpLeg=[("D", "F", 42)], RightArm=[("D", "OUT", 75), ("D", "F", 20)],
                  _off=down(72)),
        0.9: pose(_SLIDE_FULL, RightUpLeg=[("D", "F", 38)], RightLeg=[("D", "B", 8)], Head=[("U", "F", 18)],
                  _off=down(72)),
    },
}

# ------------------------------------------------------ KEEPER DIVE RIGHT ----
# Load, push off, launch sideways, full stretch with the body horizontal at
# ~0.6 m (0.40 s), land on the side and smother the ball. The pelvis travels
# up to ~1.45 m to the keeper's right (root travel, flagged in the meta).
GK_HANDS = {"LeftArm": [("D", "F", 40), ("D", "OUT", 30)], "RightArm": [("D", "F", 40), ("D", "OUT", 30)],
            "LeftForeArm": [("D", "F", 50)], "RightForeArm": [("D", "F", 50)]}
GK_DIVE_RIGHT = {
    "name": "gk_dive_right", "duration": 0.9, "travel_axis": "right",
    "events": {"takeoff": 0.2, "full_stretch": 0.4, "land": 0.62}, "contact": "full_stretch",
    "plant": {"l": [(0.0, 0.2)], "r": [(0.0, 0.14)]},
    "keys": {
        0.0: pose(),
        0.1: pose(GK_HANDS, Spine=[("U", "F", 12)], Head=[("U", "B", 8)], _off=(0, 10, -20)),
        0.2: pose(Hips=[("U", "R", 30)], Spine=[("U", "R", 6)], Head=[("U", "R", 6)],
                  LeftArm=[("D", "OUT", 130)], RightArm=[("D", "OUT", 140)],
                  LeftUpLeg=[("D", "B", 4)], LeftLeg=[("D", "B", 6)], LeftFoot=[("D", "B", 25)],
                  RightUpLeg=[("D", "F", 35), ("D", "IN", 15)], RightLeg=[("D", "B", 60)],
                  _off=(0, 38, -6)),
        0.4: pose(Hips=[("U", "R", 86)], Spine=[("U", "R", 4)], Head=[("U", "R", 6)],
                  LeftArm=[("D", "OUT", 172)], RightArm=[("D", "OUT", 168)],
                  LeftHand=[("D", "OUT", 10)], RightHand=[("D", "OUT", 10)],
                  LeftUpLeg=[("D", "B", 4)], LeftLeg=[("D", "B", 8)], LeftFoot=[("D", "B", 25)],
                  RightUpLeg=[("D", "F", 15)], RightLeg=[("D", "B", 25)], RightFoot=[("D", "B", 20)],
                  _off=(0, 105, -45)),
        0.52: pose(Hips=[("U", "R", 88)], Spine=[("U", "R", 2)], Head=[("U", "R", 4)],
                   LeftArm=[("D", "OUT", 165)], RightArm=[("D", "OUT", 160)],
                   LeftForeArm=[("D", "F", 15)], RightForeArm=[("D", "F", 15)],
                   LeftUpLeg=[("D", "F", 5)], LeftLeg=[("D", "B", 15)],
                   RightUpLeg=[("D", "F", 15)], RightLeg=[("D", "B", 25)],
                   _off=(0, 130, -62)),
        0.66: pose(Hips=[("U", "R", 88)], Spine=[("U", "F", 6)], Head=[("U", "F", 10)],
                   LeftArm=[("D", "OUT", 140), ("D", "F", 10)], RightArm=[("D", "OUT", 140), ("D", "F", 10)],
                   LeftForeArm=[("D", "F", 40)], RightForeArm=[("D", "F", 40)],
                   LeftUpLeg=[("D", "F", 20)], LeftLeg=[("D", "B", 30)],
                   RightUpLeg=[("D", "F", 30)], RightLeg=[("D", "B", 40)],
                   _off=(0, 140, -85)),
        0.9: pose(Hips=[("U", "R", 88)], Spine=[("U", "F", 15)], Head=[("U", "F", 20)],
                  LeftArm=[("D", "F", 60)], RightArm=[("D", "F", 60)],
                  LeftForeArm=[("D", "F", 90)], RightForeArm=[("D", "F", 90)],
                  LeftUpLeg=[("D", "F", 35)], LeftLeg=[("D", "B", 45)],
                  RightUpLeg=[("D", "F", 45)], RightLeg=[("D", "B", 55)],
                  _off=(0, 145, -90)),
    },
}

# ------------------------------------------------------------- GK CATCH ----
# Standing catch: hands out to meet the ball (0.22 s), then scoop it in to the
# chest and curl over it. Both feet stay planted; ends holding the ball.
GK_CATCH = {
    "name": "gk_catch", "duration": 0.6, "events": {"catch": 0.22, "secured": 0.4}, "contact": "catch",
    "plant": {"l": [(0.0, 0.6)], "r": [(0.0, 0.6)]},
    "keys": {
        0.0: pose(),
        0.12: pose(Spine=[("U", "F", 10)], Head=[("U", "F", 6)],
                   LeftArm=[("D", "F", 60), ("D", "IN", 5)], RightArm=[("D", "F", 60), ("D", "IN", 5)],
                   LeftForeArm=[("D", "F", 30)], RightForeArm=[("D", "F", 30)], _off=down(6)),
        0.22: pose(Spine=[("U", "F", 14)], Head=[("U", "F", 10)],
                   LeftArm=[("D", "F", 72), ("D", "IN", 6)], RightArm=[("D", "F", 72), ("D", "IN", 6)],
                   LeftForeArm=[("D", "F", 22)], RightForeArm=[("D", "F", 22)], _off=down(8)),
        0.4: pose(Spine=[("U", "F", 18)], Spine1=[("U", "F", 6)], Head=[("U", "F", 18)],
                  LeftArm=[("D", "F", 35), ("D", "IN", 12)], RightArm=[("D", "F", 35), ("D", "IN", 12)],
                  LeftForeArm=[("D", "F", 120)], RightForeArm=[("D", "F", 120)], _off=down(10)),
        0.6: pose(Spine=[("U", "F", 10)], Spine1=[("U", "F", 4)], Head=[("U", "F", 10)],
                  LeftArm=[("D", "F", 28), ("D", "IN", 12)], RightArm=[("D", "F", 28), ("D", "IN", 12)],
                  LeftForeArm=[("D", "F", 125)], RightForeArm=[("D", "F", 125)], _off=down(5)),
    },
}

# ------------------------------------------------------------ CELEBRATE ----
# 2 s loop: two jumps with the arms thrown up and a fist pump on each landing.
_CEL_LOAD = pose(Spine=[("U", "F", 10)], Head=[("U", "B", 6)],
                 LeftArm=[("D", "OUT", 120), ("D", "F", 15)], RightArm=[("D", "OUT", 120), ("D", "F", 15)],
                 LeftForeArm=[("D", "F", 60)], RightForeArm=[("D", "F", 60)], _off=down(14))
_CEL_AIR = pose(Spine=[("U", "B", 10)], Spine2=[("U", "B", 4)], Head=[("U", "B", 22)],
                LeftArm=[("D", "OUT", 168)], RightArm=[("D", "OUT", 168)],
                LeftForeArm=[("D", "F", 6)], RightForeArm=[("D", "F", 6)],
                LeftUpLeg=[("D", "B", 4)], LeftLeg=[("D", "B", 35)], LeftFoot=[("D", "B", 30)],
                RightUpLeg=[("D", "B", 4)], RightLeg=[("D", "B", 35)], RightFoot=[("D", "B", 30)],
                _off=(0, 0, 14))
_CEL_TUCK = pose(_CEL_AIR, LeftUpLeg=[("D", "F", 25)], LeftLeg=[("D", "B", 70)],
                 RightUpLeg=[("D", "F", 25)], RightLeg=[("D", "B", 70)], _off=(0, 0, 18))
_CEL_PUMP = pose(Spine=[("U", "F", 14)], Head=[("U", "F", 4)],
                 LeftArm=[("D", "OUT", 70), ("D", "F", 25)], RightArm=[("D", "OUT", 70), ("D", "F", 25)],
                 LeftForeArm=[("D", "F", 115)], RightForeArm=[("D", "F", 115)], _off=down(16))
_CEL_RISE = pose(Spine=[("U", "B", 4)], Head=[("U", "B", 12)],
                 LeftArm=[("D", "OUT", 145)], RightArm=[("D", "OUT", 145)],
                 LeftForeArm=[("D", "F", 30)], RightForeArm=[("D", "F", 30)], _off=down(6))
CELEBRATE = {
    "name": "celebrate", "duration": 2.0, "loop": True, "plant_at_base": True,
    "events": {"takeoff": 0.12, "land": 0.42, "takeoff_2": 1.12, "land_2": 1.42}, "contact": None,
    "plant": {"l": [(0.0, 0.12), (0.42, 1.12), (1.42, 2.0)], "r": [(0.0, 0.12), (0.42, 1.12), (1.42, 2.0)]},
    "keys": {0.0: _CEL_LOAD, 0.27: _CEL_AIR, 0.5: _CEL_PUMP, 0.78: _CEL_RISE,
             1.0: _CEL_LOAD, 1.27: _CEL_TUCK, 1.5: _CEL_PUMP, 1.78: _CEL_RISE, 2.0: _CEL_LOAD},
}

# --------------------------------------------------------------- HEADER ----
# Load, jump, arch back, snap the forehead through the ball at 0.30 s, land on
# both feet. Arms up for height and balance.
HEADER = {
    "name": "header", "duration": 0.6, "events": {"takeoff": 0.17, "strike": 0.3, "land": 0.45},
    "contact": "strike",
    "plant": {"l": [(0.0, 0.17), (0.45, 0.6)], "r": [(0.0, 0.17), (0.45, 0.6)]},
    "keys": {
        0.0: pose(),
        0.1: pose(Spine=[("U", "F", 15)], Head=[("U", "B", 10)],
                  LeftArm=[("D", "B", 30)], RightArm=[("D", "B", 30)], _off=down(16)),
        0.2: pose(Spine=[("U", "B", 4)], Head=[("U", "B", 18)],
                  LeftArm=[("D", "F", 70), ("D", "OUT", 30)], RightArm=[("D", "F", 70), ("D", "OUT", 30)],
                  LeftForeArm=[("D", "F", 40)], RightForeArm=[("D", "F", 40)],
                  LeftFoot=[("D", "B", 25)], RightFoot=[("D", "B", 25)], _off=(0, 0, 6)),
        0.26: pose(Spine=[("U", "B", 14)], Spine1=[("U", "B", 8)], Head=[("U", "B", 15)],
                   LeftArm=[("D", "F", 80), ("D", "OUT", 40)], RightArm=[("D", "F", 80), ("D", "OUT", 40)],
                   LeftForeArm=[("D", "F", 50)], RightForeArm=[("D", "F", 50)],
                   LeftUpLeg=[("D", "B", 5)], LeftLeg=[("D", "B", 40)], LeftFoot=[("D", "B", 20)],
                   RightUpLeg=[("D", "B", 5)], RightLeg=[("D", "B", 40)], RightFoot=[("D", "B", 20)],
                   _off=(0, 0, 14)),
        0.3: pose(Spine=[("U", "F", 10)], Spine1=[("U", "F", 6)], Head=[("U", "F", 14)],
                  LeftArm=[("D", "OUT", 50), ("D", "B", 10)], RightArm=[("D", "OUT", 50), ("D", "B", 10)],
                  LeftUpLeg=[("D", "F", 5)], LeftLeg=[("D", "B", 35)], LeftFoot=[("D", "B", 15)],
                  RightUpLeg=[("D", "F", 5)], RightLeg=[("D", "B", 35)], RightFoot=[("D", "B", 15)],
                  _off=(0, 0, 15)),
        0.38: pose(Spine=[("U", "F", 14)], Head=[("U", "F", 10)],
                   LeftArm=[("D", "OUT", 45)], RightArm=[("D", "OUT", 45)],
                   LeftUpLeg=[("D", "F", 15)], LeftLeg=[("D", "B", 30)],
                   RightUpLeg=[("D", "F", 15)], RightLeg=[("D", "B", 30)], _off=(0, 0, 6)),
        0.47: pose(ARMS_BALANCE, Spine=[("U", "F", 12)], _off=down(12)),
        0.6: pose(_off=down(2)),
    },
}

# -------------------------------------------------------------- STUMBLE ----
# Knocked off balance from the left at the start: torso whips right, arms fly
# out, the right foot steps wide to catch the fall, then recover.
STUMBLE = {
    "name": "stumble", "duration": 0.7, "events": {"impact": 0.0, "catch_step": 0.34}, "contact": "impact",
    "plant": {"l": [(0.0, 0.7)], "r": [(0.0, 0.08), (0.34, 0.7)]},
    "keys": {
        0.0: pose(),
        0.08: pose(Hips=[("U", "R", 8)], Spine=[("U", "R", 12), ("U", "B", 6)], Head=[("U", "L", 14)],
                   LeftArm=[("D", "OUT", 60), ("D", "F", 20)], RightArm=[("D", "OUT", 50), ("D", "B", 15)],
                   _off=down(3)),
        0.2: pose(Hips=[("U", "R", 12)], Spine=[("U", "R", 14)], Spine1=[("U", "F", 10)], Head=[("U", "L", 8)],
                  LeftArm=[("D", "OUT", 95), ("D", "F", 30)], LeftForeArm=[("D", "F", 40)],
                  RightArm=[("D", "OUT", 70), ("D", "B", 25)], RightForeArm=[("D", "F", 20)],
                  RightUpLeg=[("D", "F", 18), ("D", "OUT", 22)], RightLeg=[("D", "B", 45)],
                  _off=down(6)),
        0.34: pose(Hips=[("U", "R", 6)], Spine=[("U", "R", 6), ("U", "F", 12)],
                   LeftArm=[("D", "OUT", 70), ("D", "F", 20)], LeftForeArm=[("D", "F", 30)],
                   RightArm=[("D", "OUT", 55)], RightForeArm=[("D", "F", 20)],
                   RightUpLeg=[("D", "OUT", 18), ("D", "F", 4)], RightLeg=[("D", "B", 10)],
                   _off=down(10)),
        0.5: pose(ARMS_BALANCE, Hips=[("U", "R", 2)], Spine=[("U", "F", 8)], _off=down(6)),
        0.7: pose(_off=down(2)),
    },
}


def clips():
    """Every clip, mirrors included, in export order."""
    return [SHOOT, PASS, LOB, SLIDE_TACKLE,
            mirror_clip(GK_DIVE_RIGHT, "gk_dive_left"), GK_DIVE_RIGHT,
            GK_CATCH, CELEBRATE, HEADER, STUMBLE]


EXPECTED = {  # name: (duration s, contact time s or None, loop)
    "shoot": (0.9, 0.30, False), "pass": (0.7, 0.22, False), "lob": (0.8, 0.25, False),
    "slide_tackle": (0.9, 0.45, False), "gk_dive_left": (0.9, 0.40, False),
    "gk_dive_right": (0.9, 0.40, False), "gk_catch": (0.6, 0.22, False),
    "celebrate": (2.0, None, True), "header": (0.6, 0.30, False), "stumble": (0.7, 0.0, False),
}
