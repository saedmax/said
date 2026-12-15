"""
football_poses.py - key poses for every football clip (data only).

Read by author_football_anims.py. Each op ("D", "F", 20) rotates a bone so its
D direction swings 20 deg toward F, in the character frame (F/B forward/back,
U/D up/down, L/R, OUT/IN away from / toward the midline for that bone's side).
"_off" = pelvis offset in cm (forward, right, up).
"_ground" = legs whose ankle is kept at base height (pelvis z auto-fix).
Frame numbers are at 30 fps.
"""


def flat(thigh_fwd, calf_back):
    """Ankle op that keeps the sole level for a given thigh/knee angle."""
    return ("D", "F", calf_back - thigh_fwd)


def pose(*bases, **bones):
    out = {}
    for b in bases:
        for k, v in b.items():
            out[k] = dict(v) if isinstance(v, dict) else list(v)
    for name, ops in bones.items():
        out[name] = dict(ops) if isinstance(ops, dict) else list(ops)
    return out


def legs(l_thigh, l_calf, r_thigh, r_calf):
    """Both legs bent with flat feet (simple stance helper)."""
    return {"thigh_l": [("D", "F", l_thigh)], "calf_l": [("D", "B", l_calf)], "foot_l": [flat(l_thigh, l_calf)],
            "thigh_r": [("D", "F", r_thigh)], "calf_r": [("D", "B", r_calf)], "foot_r": [flat(r_thigh, r_calf)]}


ARMS_LOOSE = {"upperarm_l": [("D", "OUT", 12)], "upperarm_r": [("D", "OUT", 12)]}
ARMS_BALANCE = {"upperarm_l": [("D", "OUT", 35), ("D", "F", 10)], "upperarm_r": [("D", "OUT", 30)],
                "lowerarm_l": [("D", "F", 15)], "lowerarm_r": [("D", "F", 12)]}
LOOK_BALL = {"spine_01": [("U", "F", 6)], "spine_03": [("U", "F", 4)],
             "neck_01": [("U", "F", 6)], "head": [("U", "F", 12)]}
READY = pose(legs(8, 16, 8, 16), ARMS_LOOSE, spine_01=[("U", "F", 5)], head=[("U", "F", 10)],
             _ground=["l", "r"])
NEUTRAL = pose(_ground=["l", "r"])

# ------------------------------------------------------------- RECEIVE ----
FOCUS_UPPER = pose(LOOK_BALL, ARMS_BALANCE)

RECEIVE_KEYS = {
    0: READY,
    # OPEN: hips side-on, weight on the left leg, right foot turned out.
    4: pose(FOCUS_UPPER,
            pelvis=[("F", "R", 12)], spine_01=[("U", "F", 8)], spine_03=[("F", "L", 8), ("U", "F", 5)],
            thigh_l=[("F", "L", 12), ("D", "F", 16)], calf_l=[("D", "B", 34)], foot_l=[flat(16, 34)],
            thigh_r=[("F", "R", 45), ("D", "F", 20)], calf_r=[("D", "B", 40)], foot_r=[("D", "F", 26)],
            _off=(0, -2, 0), _ground=["l"]),
    # CONTACT 0.27 s: ankle locked toe-up, inside of foot faces the ball.
    8: pose(FOCUS_UPPER,
            pelvis=[("F", "R", 15)], spine_01=[("U", "F", 10)], spine_03=[("F", "L", 10), ("U", "F", 6)],
            head=[("U", "F", 16)],
            thigh_l=[("F", "L", 15), ("D", "F", 18)], calf_l=[("D", "B", 40)], foot_l=[flat(18, 40)],
            thigh_r=[("F", "R", 65), ("D", "F", 26)], calf_r=[("D", "B", 38)], foot_r=[("D", "F", 30)],
            upperarm_l=[("D", "OUT", 40), ("D", "F", 12)], upperarm_r=[("D", "OUT", 32)],
            _off=(0, -2, 0), _ground=["l"]),
    # CUSHION 0.40 s: foot pulled back with the ball.
    12: pose(FOCUS_UPPER,
             pelvis=[("F", "R", 15)], spine_01=[("U", "F", 12)], spine_03=[("F", "L", 10), ("U", "F", 6)],
             head=[("U", "F", 18)],
             thigh_l=[("F", "L", 15), ("D", "F", 20)], calf_l=[("D", "B", 44)], foot_l=[flat(20, 44)],
             thigh_r=[("F", "R", 65), ("D", "F", 12)], calf_r=[("D", "B", 34)], foot_r=[("D", "F", 20)],
             upperarm_l=[("D", "OUT", 38), ("D", "F", 12)], upperarm_r=[("D", "OUT", 30)],
             _off=(0, -2, 0), _ground=["l"]),
    # FIRST TOUCH 0.57 s: push forward-left into space, head up.
    17: pose(FOCUS_UPPER,
             pelvis=[("F", "R", 10)], spine_01=[("U", "F", 8)], spine_03=[("F", "L", 6), ("U", "F", 4)],
             head=[("U", "F", 4)], neck_01=[("U", "F", 3)],
             thigh_l=[("F", "L", 10), ("D", "F", 14)], calf_l=[("D", "B", 30)], foot_l=[flat(14, 30)],
             thigh_r=[("F", "R", 55), ("D", "F", 26), ("D", "IN", 6)], calf_r=[("D", "B", 24)],
             foot_r=[("D", "F", 18)], _off=(2, -1, 0), _ground=["l"]),
    23: pose(legs(8, 18, 8, 18), ARMS_LOOSE, pelvis=[("F", "R", 4)], thigh_l=[("F", "L", 4), ("D", "F", 8)],
             thigh_r=[("F", "R", 20), ("D", "F", 8)], spine_01=[("U", "F", 4)], head=[("U", "F", 4)],
             _ground=["l", "r"]),
    30: NEUTRAL,
}

# --------------------------------------------------------- DRIBBLE LOOP ----
DRIBBLE_POSTURE = {
    "spine_01": [("U", "F", 6)], "spine_03": [("U", "F", 4)], "neck_01": [("U", "F", 4)],
    "upperarm_l": [("D", "OUT", 12)], "upperarm_r": [("D", "OUT", 12)],
    "lowerarm_l": [("D", "F", 8)], "lowerarm_r": [("D", "F", 8)],
}
DRIBBLE_TOUCH_KEYS = {  # frames relative to the touch (2 frames before the right foot lands)
    -6: {},
    -3: {"foot_r": [("D", "B", 12)]},
    # front-outside of the boot: toe down and turned in at the ankle
    0: {"foot_r": [("D", "B", 20), ("F", "IN", 15)]},
    3: {"foot_r": [("D", "B", 10)]},
    6: {},
}
# eyes up: ball kept in the lower edge of vision, head lifts to scan between touches
DRIBBLE_HEAD_KEYS = {0.0: 8, 0.25: 2, 0.5: -6, 0.75: 2, 1.0: 8}

# --------------------------------------------------------- SKILL MOVES ----
# STEP-OVER: right leg circles over the ball (inside to outside), plants wide
# right to sell the fake, then the outside of the left foot takes it left.
STEPOVER_KEYS = {
    0: READY,
    5: pose(LOOK_BALL, ARMS_BALANCE, pelvis=[("F", "L", 8)],
            thigh_l=[("D", "F", 14)], calf_l=[("D", "B", 30)], foot_l=[flat(14, 30)],
            thigh_r=[("D", "F", 35), ("D", "IN", 10)], calf_r=[("D", "B", 50)], foot_r=[("D", "F", 10)],
            _ground=["l"]),
    9: pose(LOOK_BALL, pelvis=[("F", "R", 10)], spine_01=[("U", "R", 6), ("U", "F", 6)],
            upperarm_l=[("D", "OUT", 50)], upperarm_r=[("D", "OUT", 25)],
            thigh_l=[("D", "F", 16)], calf_l=[("D", "B", 34)], foot_l=[flat(16, 34)],
            thigh_r=[("D", "F", 30), ("D", "OUT", 25)], calf_r=[("D", "B", 45)], foot_r=[("D", "F", 10)],
            _off=(0, 3, 0), _ground=["l"]),
    13: pose(LOOK_BALL, pelvis=[("F", "R", 12)], spine_01=[("U", "R", 12), ("U", "F", 6)],
             upperarm_l=[("D", "OUT", 45)], upperarm_r=[("D", "OUT", 20)],
             thigh_l=[("D", "F", 8), ("D", "IN", 6)], calf_l=[("D", "B", 24)], foot_l=[flat(8, 24)],
             thigh_r=[("D", "OUT", 20), ("D", "F", 10)], calf_r=[("D", "B", 26)], foot_r=[flat(10, 26)],
             _off=(0, 8, 0), _ground=["r"]),
    17: pose(LOOK_BALL, pelvis=[("F", "L", 6)], spine_01=[("U", "L", 8), ("U", "F", 6)],
             upperarm_l=[("D", "OUT", 25)], upperarm_r=[("D", "OUT", 45)],
             thigh_r=[("D", "F", 10)], calf_r=[("D", "B", 30)], foot_r=[flat(10, 30)],
             thigh_l=[("D", "F", 20), ("F", "R", 20)], calf_l=[("D", "B", 28)], foot_l=[("D", "B", 10)],
             _off=(0, 2, 0), _ground=["r"]),
    21: pose(legs(10, 20, 6, 16), ARMS_LOOSE, spine_01=[("U", "F", 5)], _off=(0, -2, 0), _ground=["l", "r"]),
    24: NEUTRAL,
}

# DRAG-BACK: sole on the ball, roll it back under the body, step back.
DRAGBACK_KEYS = {
    0: READY,
    5: pose(ARMS_BALANCE, spine_01=[("U", "F", 3)], head=[("U", "F", 16)],
            thigh_l=[("D", "F", 16)], calf_l=[("D", "B", 32)], foot_l=[flat(16, 32)],
            thigh_r=[("D", "F", 30)], calf_r=[("D", "B", 45)], foot_r=[("D", "F", 10)],
            _ground=["l"]),
    10: pose(ARMS_BALANCE, spine_01=[("U", "B", 4)], head=[("U", "F", 16)],
             thigh_l=[("D", "F", 20)], calf_l=[("D", "B", 38)], foot_l=[flat(20, 38)],
             thigh_r=[("D", "F", 6)], calf_r=[("D", "B", 40)], foot_r=[("D", "F", 14)],
             _off=(-3, 0, 0), _ground=["l"]),
    14: pose(ARMS_BALANCE, spine_01=[("U", "B", 2)], head=[("U", "F", 10)],
             thigh_l=[("D", "F", 24)], calf_l=[("D", "B", 34)], foot_l=[flat(24, 34)],
             thigh_r=[("D", "B", 14)], calf_r=[("D", "B", 22)], foot_r=[flat(-14, 22)],
             _off=(-8, 0, 0), _ground=["l", "r"]),
    21: NEUTRAL,
}

# CUT INSIDE: drop the shoulder, inside of the right foot chops the ball
# across the body to the left.
CUT_KEYS = {
    0: READY,
    4: pose(LOOK_BALL, ARMS_BALANCE, pelvis=[("F", "L", 15)], spine_01=[("U", "L", 10), ("U", "F", 6)],
            thigh_l=[("D", "F", 16)], calf_l=[("D", "B", 36)], foot_l=[flat(16, 36)],
            thigh_r=[("F", "R", 30), ("D", "F", 20)], calf_r=[("D", "B", 30)], foot_r=[("D", "F", 12)],
            _ground=["l"]),
    8: pose(LOOK_BALL, ARMS_BALANCE, pelvis=[("F", "L", 25)], spine_01=[("U", "L", 12), ("U", "F", 6)],
            spine_03=[("F", "L", 10)],
            thigh_l=[("D", "F", 18)], calf_l=[("D", "B", 40)], foot_l=[flat(18, 40)],
            thigh_r=[("F", "R", 40), ("D", "F", 22), ("D", "IN", 18)], calf_r=[("D", "B", 25)],
            foot_r=[("D", "F", 15)], _off=(0, -3, 0), _ground=["l"]),
    12: pose(LOOK_BALL, ARMS_LOOSE, pelvis=[("F", "L", 20)], spine_01=[("U", "L", 6), ("U", "F", 6)],
             thigh_l=[("D", "F", 10)], calf_l=[("D", "B", 26)], foot_l=[flat(10, 26)],
             thigh_r=[("D", "IN", 10), ("D", "F", 6)], calf_r=[("D", "B", 15)], foot_r=[flat(6, 15)],
             _off=(0, -6, 0), _ground=["r"]),
    18: NEUTRAL,
}

# OUTSIDE TAP: toe turned in, outside of the right foot pushes the ball right.
OUTSIDE_KEYS = {
    0: READY,
    4: pose(LOOK_BALL, ARMS_BALANCE, spine_01=[("U", "R", 6), ("U", "F", 6)],
            thigh_l=[("D", "F", 14)], calf_l=[("D", "B", 30)], foot_l=[flat(14, 30)],
            thigh_r=[("F", "L", 20), ("D", "F", 15)], calf_r=[("D", "B", 30)], foot_r=[("D", "B", 10)],
            _ground=["l"]),
    7: pose(LOOK_BALL, ARMS_BALANCE, pelvis=[("F", "R", 8)], spine_01=[("U", "R", 8), ("U", "F", 6)],
            thigh_l=[("D", "F", 16)], calf_l=[("D", "B", 32)], foot_l=[flat(16, 32)],
            thigh_r=[("F", "L", 25), ("D", "F", 20), ("D", "OUT", 12)], calf_r=[("D", "B", 20)],
            foot_r=[("D", "B", 15)], _off=(0, 2, 0), _ground=["l"]),
    11: pose(legs(10, 22, 8, 18), ARMS_LOOSE, pelvis=[("F", "R", 5)], spine_01=[("U", "F", 5)],
             _off=(0, 4, 0), _ground=["l", "r"]),
    15: NEUTRAL,
}

# --------------------------------------------------- CLOSE CONTROL SET ----
# From coaching drills: knees bent, ball kept close, passed between the
# insides of both feet; body between defender and ball; sole roll across.


def _mirror(p):
    swap = {"L": "R", "R": "L"}
    out = {}
    for name, val in p.items():
        if name == "_off":
            out[name] = (val[0], -val[1], val[2])
        elif name == "_ground":
            out[name] = ["r" if g == "l" else "l" for g in val]
        elif name == "_ankle":
            out[name] = {("r" if k == "l" else "l"): z for k, z in val.items()}
        elif name.startswith("_"):
            out[name] = val
        else:
            side = {"_l": "_r", "_r": "_l"}.get(name[-2:])
            out[name[:-2] + side if side else name] = [(swap.get(a, a), swap.get(b, b), d) for a, b, d in val]
    return out


LOW = pose(legs(14, 30, 14, 30), spine_01=[("U", "F", 8)], head=[("U", "F", 8)],
           upperarm_l=[("D", "OUT", 20)], upperarm_r=[("D", "OUT", 20)], _ground=["l", "r"])
INSIDE_TOUCH_R = pose(spine_01=[("U", "F", 8)], head=[("U", "F", 10)],
                      upperarm_l=[("D", "OUT", 25)], upperarm_r=[("D", "OUT", 15)],
                      thigh_l=[("D", "F", 16)], calf_l=[("D", "B", 34)], foot_l=[flat(16, 34)],
                      thigh_r=[("F", "R", 35), ("D", "F", 10), ("D", "IN", 10)], calf_r=[("D", "B", 30)],
                      foot_r=[("D", "F", 10)], _off=(0, -2, 0), _ground=["l"])
LOW_R = pose(LOW, _off=(0, 2, 0))

# CLOSE CONTROL loop: right inside touch, left inside touch (two per 0.67 s).
CLOSE_KEYS = {0: LOW, 3: INSIDE_TOUCH_R, 6: _mirror(LOW_R), 10: LOW,
              13: _mirror(INSIDE_TOUCH_R), 16: LOW_R, 20: LOW}

SHIELD = pose(ARMS_BALANCE, legs(18, 38, 18, 38),
              pelvis=[("F", "R", 30)], spine_01=[("U", "F", 10)], spine_03=[("F", "L", 10)],
              upperarm_l=[("D", "OUT", 60), ("D", "B", 15)], lowerarm_l=[("D", "F", 20)],
              thigh_l=[("F", "L", 30), ("D", "F", 18)],
              thigh_r=[("F", "L", 20), ("D", "F", 22), ("D", "OUT", 10)], calf_r=[("D", "B", 40)],
              foot_r=[("D", "F", 14)], _off=(0, -4, 0), _ground=["l"])
# SHIELD loop: body between defender (on the left) and ball, sole on the ball,
# left arm out to hold space, head checks over the left shoulder mid-loop.
SHIELD_KEYS = {0: SHIELD,
               15: pose(SHIELD, head=[("F", "L", 35), ("U", "F", 4)], _off=(0, -6, 0)),
               30: SHIELD}

# SOLE ROLL: sole rolls the ball across the front, inside of the left foot catches and pushes on.
SOLEROLL_KEYS = {
    0: READY,
    5: pose(LOOK_BALL, ARMS_BALANCE,
            thigh_l=[("D", "F", 16)], calf_l=[("D", "B", 32)], foot_l=[flat(16, 32)],
            thigh_r=[("D", "F", 28)], calf_r=[("D", "B", 44)], foot_r=[("D", "F", 10)], _ground=["l"]),
    10: pose(LOOK_BALL, ARMS_BALANCE, pelvis=[("F", "L", 10)],
             thigh_l=[("D", "F", 18)], calf_l=[("D", "B", 36)], foot_l=[flat(18, 36)],
             thigh_r=[("D", "F", 22), ("D", "IN", 18)], calf_r=[("D", "B", 40)], foot_r=[("D", "F", 12)],
             _ground=["l"]),
    14: pose(LOOK_BALL, ARMS_BALANCE, pelvis=[("F", "L", 10)],
             thigh_r=[("D", "IN", 8), ("D", "F", 6)], calf_r=[("D", "B", 16)], foot_r=[flat(6, 16)],
             thigh_l=[("D", "F", 14), ("D", "OUT", 12)], calf_l=[("D", "B", 30)], foot_l=[("D", "F", 10)],
             _off=(0, -5, 0), _ground=["r"]),
    18: pose(LOOK_BALL, ARMS_LOOSE, pelvis=[("F", "L", 6)],
             thigh_r=[("D", "F", 8)], calf_r=[("D", "B", 20)], foot_r=[flat(8, 20)],
             thigh_l=[("F", "L", 20), ("D", "F", 22)], calf_l=[("D", "B", 26)], foot_l=[("D", "F", 8)],
             _off=(0, -6, 0), _ground=["r"]),
    21: NEUTRAL,
}

# ---------------------------------------------------- PASS / HEADER / CHEST ----
# INSIDE-FOOT PASS: foot turned out 70 deg, ankle locked toe-up, short swing
# through the middle of the ball. Contact at 0.233 s like the current pass.
PASS_KEYS = {
    0: READY,
    3: pose(LOOK_BALL, ARMS_BALANCE, pelvis=[("F", "R", 10)],
            thigh_l=[("D", "F", 14)], calf_l=[("D", "B", 30)], foot_l=[flat(14, 30)],
            thigh_r=[("F", "R", 70), ("D", "B", 18)], calf_r=[("D", "B", 40)], foot_r=[("D", "F", 15)],
            _ground=["l"]),
    7: pose(LOOK_BALL, ARMS_BALANCE, pelvis=[("F", "R", 5)], spine_01=[("U", "F", 8)],
            thigh_l=[("D", "F", 16)], calf_l=[("D", "B", 32)], foot_l=[flat(16, 32)],
            thigh_r=[("F", "R", 70), ("D", "F", 14)], calf_r=[("D", "B", 16)], foot_r=[("D", "F", 20)],
            _ankle={"r": 10.0}, _ground=["l"]),
    11: pose(ARMS_LOOSE, spine_01=[("U", "F", 4)], head=[("U", "F", 4)],
             thigh_l=[("D", "F", 12)], calf_l=[("D", "B", 26)], foot_l=[flat(12, 26)],
             thigh_r=[("F", "R", 60), ("D", "F", 32)], calf_r=[("D", "B", 12)], foot_r=[("D", "F", 15)],
             _ground=["l"]),
    16: pose(legs(8, 16, 10, 20), ARMS_LOOSE, _off=(4, 0, 0), _ground=["l", "r"]),
    22: NEUTRAL,
}

# STANDING HEADER: load, jump, arch back, snap the forehead through the ball,
# land on both feet. Eyes open on the ball, arms up for height and balance.
HEADER_KEYS = {
    0: READY,
    5: pose(legs(30, 60, 30, 60), spine_01=[("U", "F", 15)], head=[("U", "B", 10)],
            upperarm_l=[("D", "B", 30)], upperarm_r=[("D", "B", 30)], _ground=["l", "r"]),
    10: pose(spine_01=[("U", "B", 6)], head=[("U", "B", 20)],
             upperarm_l=[("D", "F", 70), ("D", "OUT", 30)], upperarm_r=[("D", "F", 70), ("D", "OUT", 30)],
             lowerarm_l=[("D", "F", 40)], lowerarm_r=[("D", "F", 40)],
             thigh_l=[("D", "F", 4)], calf_l=[("D", "B", 8)], foot_l=[("D", "B", 25)],
             thigh_r=[("D", "F", 4)], calf_r=[("D", "B", 8)], foot_r=[("D", "B", 25)],
             _off=(0, 0, 25)),
    14: pose(spine_01=[("U", "B", 14)], spine_03=[("U", "B", 8)], head=[("U", "B", 15)],
             upperarm_l=[("D", "F", 80), ("D", "OUT", 40)], upperarm_r=[("D", "F", 80), ("D", "OUT", 40)],
             lowerarm_l=[("D", "F", 50)], lowerarm_r=[("D", "F", 50)],
             thigh_l=[("D", "B", 5)], calf_l=[("D", "B", 40)], foot_l=[("D", "B", 20)],
             thigh_r=[("D", "B", 5)], calf_r=[("D", "B", 40)], foot_r=[("D", "B", 20)],
             _off=(0, 0, 35)),
    17: pose(spine_01=[("U", "F", 14)], spine_03=[("U", "F", 8)], head=[("U", "F", 12)],
             upperarm_l=[("D", "OUT", 45), ("D", "B", 10)], upperarm_r=[("D", "OUT", 45), ("D", "B", 10)],
             thigh_l=[("D", "F", 15)], calf_l=[("D", "B", 30)], foot_l=[("D", "B", 15)],
             thigh_r=[("D", "F", 15)], calf_r=[("D", "B", 30)], foot_r=[("D", "B", 15)],
             _off=(0, 0, 30)),
    22: pose(legs(24, 50, 24, 50), ARMS_BALANCE, spine_01=[("U", "F", 12)], _ground=["l", "r"]),
    28: NEUTRAL,
}

# CHEST CONTROL: lean back, chest out, arms wide; the chest gives with the ball,
# then the body comes forward and the eyes follow the drop.
CHEST_KEYS = {
    0: READY,
    5: pose(legs(14, 28, 14, 28), spine_01=[("U", "B", 10)], spine_03=[("U", "B", 10)], head=[("U", "F", 14)],
            upperarm_l=[("D", "OUT", 50), ("D", "B", 10)], upperarm_r=[("D", "OUT", 50), ("D", "B", 10)],
            lowerarm_l=[("D", "F", 20)], lowerarm_r=[("D", "F", 20)], _ground=["l", "r"]),
    9: pose(legs(20, 40, 20, 40), spine_01=[("U", "B", 16)], spine_03=[("U", "B", 14)], head=[("U", "F", 20)],
            upperarm_l=[("D", "OUT", 55), ("D", "B", 15)], upperarm_r=[("D", "OUT", 55), ("D", "B", 15)],
            lowerarm_l=[("D", "F", 20)], lowerarm_r=[("D", "F", 20)], _off=(-3, 0, 0), _ground=["l", "r"]),
    14: pose(legs(16, 32, 16, 32), spine_01=[("U", "F", 6)], head=[("U", "F", 25)],
             upperarm_l=[("D", "OUT", 30)], upperarm_r=[("D", "OUT", 30)], _ground=["l", "r"]),
    20: NEUTRAL,
}

# ---------------------------------------------------------------- SHOOT ----
# Instep drive with the right foot. Contact at frame 10 = 0.333 s, the same
# time AC_Footballer already uses for the shoot impulse.
SHOOT_KEYS = {
    # v7 timing from kicking biomechanics: hip extension ~29 deg at the end of
    # the backswing, leg swing from max knee flexion to impact ~0.1 s (knee
    # extends at 1000-1800 deg/s), hip flexion ~20 deg at impact, ankle locked,
    # support foot 5-10 cm behind and beside the ball, diagonal (~45 deg) approach.
    0: pose(legs(10, 20, 10, 20), ARMS_LOOSE, LOOK_BALL, pelvis=[("F", "R", 10)], _ground=["l", "r"]),
    # LAST STRIDE: long step onto the support foot, kicking leg starts to trail.
    3: pose(LOOK_BALL, pelvis=[("F", "R", 14)], spine_01=[("U", "L", 4)], head=[("U", "F", 14)],
            upperarm_l=[("D", "OUT", 45), ("D", "F", 15)], upperarm_r=[("D", "B", 20)],
            thigh_l=[("D", "F", 22)], calf_l=[("D", "B", 26)], foot_l=[flat(22, 26)],
            thigh_r=[("D", "B", 15)], calf_r=[("D", "B", 50)], foot_r=[("D", "B", 20)],
            _ground=["l"]),
    # TOP OF BACKSWING (0.2 s): hip extended 29, knee ~95, left arm wide, hips wound.
    6: pose(LOOK_BALL, pelvis=[("F", "R", 18)], spine_01=[("U", "L", 6), ("U", "B", 3)], head=[("U", "F", 16)],
            upperarm_l=[("D", "OUT", 75), ("D", "F", 20)], upperarm_r=[("D", "B", 30), ("D", "OUT", 15)],
            lowerarm_l=[("D", "F", 20)],
            thigh_l=[("D", "F", 16)], calf_l=[("D", "B", 30)], foot_l=[flat(16, 30)],
            thigh_r=[("D", "B", 29)], calf_r=[("D", "B", 95)], foot_r=[("D", "B", 30)],
            _ground=["l"]),
    # DOWNSWING: thigh leads, knee still bent, hips turning through.
    8: pose(LOOK_BALL, pelvis=[("F", "L", 2)], spine_01=[("U", "L", 6), ("U", "F", 4)], head=[("U", "F", 16)],
            upperarm_l=[("D", "OUT", 65), ("D", "F", 10)], upperarm_r=[("D", "OUT", 20)],
            thigh_l=[("D", "F", 18)], calf_l=[("D", "B", 32)], foot_l=[flat(18, 32)],
            thigh_r=[("D", "F", 12)], calf_r=[("D", "B", 75)], foot_r=[("D", "B", 38)],
            _ground=["l"]),
    # CONTACT 0.333 s: hip flexed ~20, knee almost straight, laces through the ball.
    10: pose(LOOK_BALL, pelvis=[("F", "L", 20)], spine_01=[("U", "F", 10)], head=[("U", "F", 18)],
             upperarm_l=[("D", "OUT", 50), ("D", "B", 10)], upperarm_r=[("D", "OUT", 30), ("D", "F", 10)],
             thigh_l=[("D", "F", 18)], calf_l=[("D", "B", 30)], foot_l=[flat(18, 30)],
             thigh_r=[("D", "F", 22)], calf_r=[("D", "B", 18)], foot_r=[("D", "B", 32)],
             _ankle={"r": 9.0}, _ground=["l"]),
    # FOLLOW-THROUGH: leg carries on high toward the target, support heel rises.
    14: pose(pelvis=[("F", "L", 30)], spine_01=[("U", "F", 5)], head=[("U", "F", 6)],
             upperarm_l=[("D", "OUT", 40), ("D", "B", 20)], upperarm_r=[("D", "OUT", 35), ("D", "F", 25)],
             thigh_l=[("D", "F", 10)], calf_l=[("D", "B", 22)], foot_l=[("D", "B", 6)],
             thigh_r=[("D", "F", 60)], calf_r=[("D", "B", 15)], foot_r=[("D", "B", 40)],
             _off=(4, 0, 0), _ground=["l"]),
    # LAND on the kicking foot.
    19: pose(ARMS_LOOSE, pelvis=[("F", "L", 15)], spine_01=[("U", "F", 6)],
             thigh_r=[("D", "F", 20)], calf_r=[("D", "B", 25)], foot_r=[flat(20, 25)],
             thigh_l=[("D", "B", 15)], calf_l=[("D", "B", 40)], foot_l=[("D", "F", 10)],
             _off=(12, 0, 0), _ground=["r"]),
    24: pose(legs(8, 16, 8, 16), ARMS_LOOSE, _off=(6, 0, 0), _ground=["l", "r"]),
    30: NEUTRAL,
}

# ----------------------------------------------------------- GOALKEEPER ----
GK_HANDS = {"upperarm_l": [("D", "F", 40), ("D", "OUT", 30)], "upperarm_r": [("D", "F", 40), ("D", "OUT", 30)],
            "lowerarm_l": [("D", "F", 50)], "lowerarm_r": [("D", "F", 50)]}


def gk_stance(knee=50):
    return pose(GK_HANDS, spine_01=[("U", "F", 12)], spine_03=[("U", "F", 8)], head=[("U", "B", 12)],
                thigh_l=[("D", "F", 25), ("D", "OUT", 8)], calf_l=[("D", "B", knee)], foot_l=[flat(25, knee)],
                thigh_r=[("D", "F", 25), ("D", "OUT", 8)], calf_r=[("D", "B", knee)], foot_r=[flat(25, knee)],
                _ground=["l", "r"])


# READY loop: low, wide, hands up, small bounce on the balls of the feet.
GK_READY_KEYS = {0: gk_stance(50), 15: gk_stance(56), 30: gk_stance(50)}

# DIVE RIGHT: load, push off the left leg, full stretch, land on the side.
GK_DIVE_KEYS = {
    0: gk_stance(50),
    5: pose(GK_HANDS, pelvis=[("U", "R", 10)], spine_01=[("U", "F", 10)], head=[("U", "B", 10)],
            thigh_l=[("D", "F", 30)], calf_l=[("D", "B", 60)], foot_l=[flat(30, 60)],
            thigh_r=[("D", "F", 24), ("D", "OUT", 4)], calf_r=[("D", "B", 50)], foot_r=[flat(24, 50)],
            _off=(0, 15, 0), _ground=["l", "r"]),
    10: pose(pelvis=[("U", "R", 45)], spine_01=[("U", "R", 10)], head=[("U", "R", 10)],
             upperarm_l=[("D", "OUT", 160)], upperarm_r=[("D", "OUT", 160)],
             thigh_l=[("D", "B", 5)], calf_l=[("D", "B", 5)], foot_l=[("D", "B", 20)],
             thigh_r=[("D", "F", 35), ("D", "IN", 25)], calf_r=[("D", "B", 70)],
             _off=(0, 45, 0), _ground=["l"]),
    16: pose(pelvis=[("U", "R", 80)], spine_01=[("U", "R", 10)], head=[("U", "R", 5)],
             upperarm_l=[("D", "OUT", 170)], upperarm_r=[("D", "OUT", 170)],
             thigh_l=[("D", "B", 5)], calf_l=[("D", "B", 10)], foot_l=[("D", "B", 20)],
             thigh_r=[("D", "F", 15)], calf_r=[("D", "B", 30)],
             _off=(0, 140, 0)),
    22: pose(pelvis=[("U", "R", 88)], head=[("U", "L", 10)],
             upperarm_l=[("D", "OUT", 150)], upperarm_r=[("D", "OUT", 150)],
             lowerarm_l=[("D", "F", 30)], lowerarm_r=[("D", "F", 30)],
             thigh_l=[("D", "F", 10)], calf_l=[("D", "B", 20)],
             thigh_r=[("D", "F", 20)], calf_r=[("D", "B", 30)],
             _off=(0, 170, -56)),
    30: pose(pelvis=[("U", "R", 88)], spine_01=[("U", "F", 15)], head=[("U", "F", 20)],
             upperarm_l=[("D", "F", 60)], upperarm_r=[("D", "F", 60)],
             lowerarm_l=[("D", "F", 90)], lowerarm_r=[("D", "F", 90)],
             thigh_l=[("D", "F", 35)], calf_l=[("D", "B", 45)],
             thigh_r=[("D", "F", 45)], calf_r=[("D", "B", 55)],
             _off=(0, 175, -60)),
    36: pose(pelvis=[("U", "R", 88)], spine_01=[("U", "F", 15)], head=[("U", "F", 20)],
             upperarm_l=[("D", "F", 60)], upperarm_r=[("D", "F", 60)],
             lowerarm_l=[("D", "F", 90)], lowerarm_r=[("D", "F", 90)],
             thigh_l=[("D", "F", 35)], calf_l=[("D", "B", 45)],
             thigh_r=[("D", "F", 45)], calf_r=[("D", "B", 55)],
             _off=(0, 175, -60)),
}

# GET UP after a dive to the right (starts from the dive's last pose, with the
# sideways travel already in the root, so the pelvis offset is only vertical).
GK_GETUP_KEYS = {
    0: pose(pelvis=[("U", "R", 88)], spine_01=[("U", "F", 15)], head=[("U", "F", 20)],
            upperarm_l=[("D", "F", 60)], upperarm_r=[("D", "F", 60)],
            lowerarm_l=[("D", "F", 90)], lowerarm_r=[("D", "F", 90)],
            thigh_l=[("D", "F", 35)], calf_l=[("D", "B", 45)],
            thigh_r=[("D", "F", 45)], calf_r=[("D", "B", 55)],
            _off=(0, 0, -60)),
    8: pose(pelvis=[("U", "R", 60)], spine_01=[("U", "F", 20)], head=[("U", "L", 20)],
            upperarm_r=[("D", "F", 30), ("D", "OUT", 20)], lowerarm_r=[("D", "F", 15)],
            upperarm_l=[("D", "F", 50)], lowerarm_l=[("D", "F", 80)],
            thigh_l=[("D", "F", 60)], calf_l=[("D", "B", 90)], foot_l=[flat(60, 90)],
            thigh_r=[("D", "F", 55)], calf_r=[("D", "B", 95)],
            _off=(0, 0, -48)),
    16: pose(pelvis=[("U", "R", 15)], spine_01=[("U", "F", 25)], head=[("U", "B", 10)],
             upperarm_l=[("D", "F", 40)], upperarm_r=[("D", "F", 40)],
             lowerarm_l=[("D", "F", 60)], lowerarm_r=[("D", "F", 60)],
             thigh_l=[("D", "F", 70)], calf_l=[("D", "B", 110)], foot_l=[flat(70, 110)],
             thigh_r=[("D", "F", 70)], calf_r=[("D", "B", 110)], foot_r=[flat(70, 110)],
             _ground=["l", "r"]),
    24: gk_stance(70),
    30: gk_stance(50),
}

# CATCH HIGH: jump straight up, catch above the head, pull the ball to the chest.
GK_CATCH_KEYS = {
    0: gk_stance(50),
    5: gk_stance(70),
    10: pose(spine_01=[("U", "B", 4)], head=[("U", "B", 20)],
             upperarm_l=[("D", "F", 160)], upperarm_r=[("D", "F", 160)],
             lowerarm_l=[("D", "F", 20)], lowerarm_r=[("D", "F", 20)],
             thigh_l=[("D", "F", 2)], calf_l=[("D", "B", 4)], foot_l=[("D", "B", 25)],
             thigh_r=[("D", "F", 2)], calf_r=[("D", "B", 4)], foot_r=[("D", "B", 25)],
             _off=(0, 0, 30)),
    14: pose(spine_01=[("U", "B", 4)], head=[("U", "B", 25)],
             upperarm_l=[("D", "F", 165)], upperarm_r=[("D", "F", 165)],
             lowerarm_l=[("D", "F", 25)], lowerarm_r=[("D", "F", 25)],
             thigh_l=[("D", "F", 5)], calf_l=[("D", "B", 10)], foot_l=[("D", "B", 20)],
             thigh_r=[("D", "F", 50)], calf_r=[("D", "B", 70)], foot_r=[("D", "B", 15)],
             _off=(0, 0, 45)),
    19: pose(spine_01=[("U", "F", 15)], head=[("U", "F", 10)],
             upperarm_l=[("D", "F", 60)], upperarm_r=[("D", "F", 60)],
             lowerarm_l=[("D", "F", 110)], lowerarm_r=[("D", "F", 110)],
             thigh_l=[("D", "F", 15)], calf_l=[("D", "B", 32)], foot_l=[flat(15, 32)],
             thigh_r=[("D", "F", 15)], calf_r=[("D", "B", 32)], foot_r=[flat(15, 32)],
             _ground=["l", "r"]),
    24: gk_stance(50),
}

# ---------------------------------------------------------------- CLIPS ----
# kind "oneshot": keys over a fixed length, base sampled from the "base" clip.
# kind "dribble_loop": overlay on a run loop (keeps its length).
# "mirror": also build a left-side copy named <name>_Mirror.
# "events": seconds the gameplay code should use (printed after the build).
CLIPS = [
    {"name": "A_FB_Receive_R", "kind": "oneshot", "base": "idle", "frames": 30, "keys": RECEIVE_KEYS,
     "mirror": True, "report": [8, 12], "events": {"contact": 8, "cushion": 12, "first_touch": 17}},
    {"name": "A_FB_Dribble_R", "kind": "dribble_loop", "base": "run", "mirror": True},
    {"name": "A_FB_StepOver_R", "kind": "oneshot", "base": "idle", "frames": 24, "keys": STEPOVER_KEYS,
     "mirror": True, "report": [9, 17], "events": {"fake_plant": 13, "take_away_touch": 17}},
    {"name": "A_FB_DragBack_R", "kind": "oneshot", "base": "idle", "frames": 21, "keys": DRAGBACK_KEYS,
     "mirror": True, "report": [5, 10], "events": {"sole_on_ball": 5, "roll_back": 10}},
    {"name": "A_FB_CutInside_R", "kind": "oneshot", "base": "idle", "frames": 18, "keys": CUT_KEYS,
     "mirror": True, "report": [8], "events": {"chop_touch": 8}},
    {"name": "A_FB_OutsideTap_R", "kind": "oneshot", "base": "idle", "frames": 15, "keys": OUTSIDE_KEYS,
     "mirror": True, "report": [7], "events": {"touch": 7}},
    {"name": "A_FB_CloseControl", "kind": "oneshot", "base": "idle", "frames": 20, "keys": CLOSE_KEYS,
     "mirror": False, "report": [3, 13], "events": {"touch_right": 3, "touch_left": 13}},
    {"name": "A_FB_Shield_R", "kind": "oneshot", "base": "idle", "frames": 30, "keys": SHIELD_KEYS,
     "mirror": True, "report": [0], "events": {"shoulder_check": 15}},
    {"name": "A_FB_SoleRoll_R", "kind": "oneshot", "base": "idle", "frames": 21, "keys": SOLEROLL_KEYS,
     "mirror": True, "report": [10, 18], "events": {"roll": 10, "catch": 14, "push": 18}},
    {"name": "A_FB_Shoot_R", "kind": "oneshot", "base": "idle", "frames": 30, "keys": SHOOT_KEYS,
     "mirror": True, "report": [6, 10, 14], "events": {"backswing_top": 6, "contact": 10}},
    {"name": "A_FB_Pass_R", "kind": "oneshot", "base": "idle", "frames": 22, "keys": PASS_KEYS,
     "mirror": True, "report": [7], "events": {"contact": 7}},
    {"name": "A_FB_Header", "kind": "oneshot", "base": "idle", "frames": 28, "keys": HEADER_KEYS,
     "mirror": False, "report": [14, 17], "events": {"takeoff": 10, "contact": 17, "land": 22}},
    {"name": "A_FB_ChestControl", "kind": "oneshot", "base": "idle", "frames": 20, "keys": CHEST_KEYS,
     "mirror": False, "report": [9], "events": {"contact": 9, "drop": 14}},
    {"name": "A_FB_GK_Ready", "kind": "oneshot", "base": "idle", "frames": 30, "keys": GK_READY_KEYS,
     "mirror": False, "report": [], "events": {}},
    {"name": "A_FB_GK_DiveR", "kind": "oneshot", "base": "idle", "frames": 36, "keys": GK_DIVE_KEYS,
     "mirror": True, "root_motion": True, "report": [16],
     "events": {"takeoff": 10, "full_stretch": 16, "land": 22}},
    {"name": "A_FB_GK_GetUpR", "kind": "oneshot", "base": "idle", "frames": 30, "keys": GK_GETUP_KEYS,
     "mirror": True, "report": [16], "events": {"on_feet": 24}},
    {"name": "A_FB_GK_CatchHigh", "kind": "oneshot", "base": "idle", "frames": 24, "keys": GK_CATCH_KEYS,
     "mirror": False, "report": [14], "events": {"catch": 14}},
]
