"""Offline checks of the pose math in author_football_anims.py (no Unreal needed).

Run:  python3 test_pose_math.py
Builds a fake Manny-like right/left leg facing +Y (right = -X, like the UE5
mannequin mesh), with random bone-axis conventions, then checks that the
character-frame ops move the limbs the intended way.
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import author_football_anims as fa  # noqa: E402

random.seed(7)
PARENT = {"pelvis": None, "thigh_l": "pelvis", "calf_l": "thigh_l", "foot_l": "calf_l", "ball_l": "foot_l",
          "thigh_r": "pelvis", "calf_r": "thigh_r", "foot_r": "calf_r", "ball_r": "foot_r",
          "spine_01": "pelvis", "head": "spine_01"}
CS_POS = {"pelvis": (0, 0, 100), "spine_01": (0, 0, 110), "head": (0, 0, 165),
          "thigh_l": (10, 0, 95), "calf_l": (10, 0, 50), "foot_l": (10, 0, 8), "ball_l": (10, 13, 2),
          "thigh_r": (-10, 0, 95), "calf_r": (-10, 0, 50), "foot_r": (-10, 0, 8), "ball_r": (-10, 13, 2)}
ORDER = list(PARENT)


def rand_q():
    return fa.q_norm(tuple(random.uniform(-1, 1) for _ in range(4)))


CS_ROT = {b: rand_q() for b in ORDER}  # arbitrary bone axis conventions


def local(b):
    p = PARENT[b]
    if p is None:
        return CS_POS[b], CS_ROT[b]
    pinv = fa.q_inv(CS_ROT[p])
    return fa.q_rotate(pinv, fa.v_sub(CS_POS[b], CS_POS[p])), fa.q_mul(pinv, CS_ROT[b])


def fk(local_rot, local_pos):
    cs_r, cs_p = {}, {}
    for b in ORDER:
        p = PARENT[b]
        if p is None:
            cs_r[b], cs_p[b] = local_rot[b], local_pos[b]
        else:
            cs_r[b] = fa.q_mul(cs_r[p], local_rot[b])
            cs_p[b] = fa.v_add(cs_p[p], fa.q_rotate(cs_r[p], local_pos[b]))
    return cs_p, cs_r


def apply(pose_dict, shift=(0, 0, 0)):
    info = fa.CharFrame(CS_POS)
    deltas = {b: info.bone_delta(b, ops) for b, ops in pose_dict.items()}
    lr, lp = {}, {}
    for b in ORDER:
        p0, r0 = local(b)
        lr[b] = fa.new_local_rot(r0, CS_ROT[b], deltas[b]) if b in deltas else r0
        lp[b] = fa.new_pelvis_local_pos(p0, r0, CS_ROT[b], shift) if b == "pelvis" else p0
    return fk(lr, lp), deltas, info


def close(a, b, tol=1e-6):
    return all(abs(x - y) < tol for x, y in zip(a, b))


def test_frame():
    info = fa.CharFrame(CS_POS)
    assert close(info.dirs["F"], (0, 1, 0)) and close(info.dirs["R"], (-1, 0, 0)), info.dirs


def test_identity_roundtrip():
    (cp, _), _, _ = apply({})
    for b in ORDER:
        assert close(cp[b], CS_POS[b], 1e-6), b


def test_knee_bend_moves_foot_back_and_up():
    (cp, _), _, _ = apply({"calf_r": [("D", "B", 40)]})
    assert cp["foot_r"][1] < -20 and cp["foot_r"][2] > 8, cp["foot_r"]
    assert close(cp["foot_l"], CS_POS["foot_l"]), "left leg must not move"


def test_thigh_lift_moves_knee_forward():
    (cp, _), _, _ = apply({"thigh_r": [("D", "F", 30)]})
    assert cp["calf_r"][1] > 15, cp["calf_r"]


def test_toe_out_turns_right_foot_to_the_right():
    (cp, _), _, _ = apply({"thigh_r": [("F", "R", 60)]})
    toe = fa.v_sub(cp["ball_r"], cp["foot_r"])
    yaw = math.degrees(math.atan2(-toe[0], toe[1]))  # right is -X
    assert 55 < yaw < 65, yaw


def test_knee_bend_follows_turned_out_leg():
    (cp, _), _, _ = apply({"thigh_r": [("F", "R", 90)], "calf_r": [("D", "B", 40)]})
    # leg turned 90 deg out: knee bend now swings the foot toward the LEFT (+X)
    assert cp["foot_r"][0] > -10 + 20, cp["foot_r"]


def test_flat_keeps_sole_level():
    (cp, _), _, _ = apply({"thigh_l": [("D", "F", 15)], "calf_l": [("D", "B", 35)],
                           "foot_l": [fa.flat(15, 35)]})
    toe = fa.v_sub(cp["ball_l"], cp["foot_l"])
    base = fa.v_sub(CS_POS["ball_l"], CS_POS["foot_l"])
    assert abs(toe[2] - base[2]) < 1e-6, (toe, base)


def test_head_lean_forward():
    (cp, _), _, _ = apply({"spine_01": [("U", "F", 20)]})
    assert cp["head"][1] > 15, cp["head"]


def test_ground_fix_and_chain_fk_match():
    p = {"thigh_l": [("D", "F", 12)], "calf_l": [("D", "B", 30)], "pelvis": [("F", "R", 15)]}
    info = fa.CharFrame(CS_POS)
    deltas = {b: info.bone_delta(b, ops) for b, ops in p.items()}
    shift = fa.ground_fix(CS_POS, deltas, (0, 0, 0), ["l"], False)
    (cp, _), _, _ = apply(p, shift)
    assert abs(cp["foot_l"][2] - CS_POS["foot_l"][2]) < 1e-6, cp["foot_l"]
    assert close(fa.chain_foot_pos(fa.LEG_CHAIN["l"], CS_POS, deltas, shift), cp["foot_l"], 1e-6)


def test_receive_keys_contact_pose():
    info = fa.CharFrame(CS_POS)
    pa, pb, t = fa.resolve_keys(fa.RECEIVE_KEYS, 8)
    deltas, off, ground = fa.blend_deltas(info, pa, pb, t)
    shift = fa.ground_fix(CS_POS, deltas, fa.offset_cs(info, off), ground, False)
    key = pb if t == 1.0 else pa
    (cp, _), _, _ = apply({b: key.get(b, []) for b in key if not b.startswith("_")}, shift)
    toe = fa.v_sub(cp["ball_r"], cp["foot_r"])
    yaw = math.degrees(math.atan2(-toe[0], toe[1]))
    assert 60 < yaw < 95, yaw  # inside of the foot faces the ball
    assert cp["foot_r"][2] > CS_POS["foot_r"][2] + 3, cp["foot_r"]  # foot off the ground
    assert abs(cp["foot_l"][2] - CS_POS["foot_l"][2]) < 1e-6
    print("contact: toe yaw %.0f deg, right ankle %.1f cm, pelvis drop %.1f cm"
          % (yaw, cp["foot_r"][2], -shift[2]))


def test_mirror():
    m = fa.mirror_pose(fa.RECEIVE_KEYS[8])
    assert ("F", "L", 65) in m["thigh_l"] and m["_ground"] == ["r"]


def test_dribble_schedule():
    posture, (pa, pb, t), _ = fa.dribble_pose_at(10, 24, 10, 30.0, False)
    at_key = pb if t == 1.0 else pa
    assert ("D", "B", 20) in at_key["foot_r"] and t in (0.0, 1.0)
    posture, (pa, pb, t), _ = fa.dribble_pose_at(22, 24, 10, 30.0, False)
    assert pa == {} and pb == {}  # far from the touch: posture only


def test_detect_contact_picks_low_foot_before_plant():
    # foot_r swings forward (peak at frame 3) and lands at frame 6
    frames = []
    for i in range(10):
        fwd = [0, 10, 25, 40, 35, 25, 15, 5, -5, -10][i]
        hgt = [10, 25, 30, 25, 18, 12, 8, 8, 9, 10][i]
        d = {b: {"cp": CS_POS[b]} for b in CS_POS}
        d["foot_r"] = {"cp": (-12, fwd, hgt)}
        frames.append(d)
    assert fa.detect_contact(frames, "r") == 5  # first low frame 6, minus 1


def test_root_motion_moves_root_not_pelvis_sideways():
    names = ["root"] + ORDER
    base = {"root": {"lp": (0, 0, 0), "lr": fa.Q_ID, "ls": (1, 1, 1), "cp": (0, 0, 0), "cr": fa.Q_ID}}
    for b in ORDER:
        p0, r0 = local(b)
        base[b] = {"lp": p0, "lr": r0, "ls": (1, 1, 1), "cp": CS_POS[b], "cr": CS_ROT[b]}

    def deltas_for_frame(i, info):
        return {}, (0, 100, -20), []

    tr = fa.build_frames(names, [base], deltas_for_frame, False, root_motion=True)
    root_pos = tr["root"][0][0]
    assert abs(root_pos[0] - (-100)) < 1e-6 and abs(root_pos[2]) < 1e-6, root_pos  # right is -X here
    pel_cs = fa.q_rotate(CS_ROT["root"] if False else fa.Q_ID, tr["pelvis"][0][0])
    assert abs(pel_cs[0] - CS_POS["pelvis"][0]) < 1e-6 and abs(pel_cs[2] - 80) < 1e-6, pel_cs


def test_ankle_pin_reaches_target_and_mirrors():
    info = fa.CharFrame(CS_POS)
    key = {"thigh_r": [("D", "F", 30)], "calf_r": [("D", "B", 22)], "_ankle": {"r": 12.0}, "_ground": ["l"]}
    deltas, off, ground = fa.blend_deltas(info, key, key, 0.0)
    shift = fa.ground_fix(CS_POS, deltas, (0, 0, 0), ground)
    deltas = fa.pin_ankles(info, CS_POS, deltas, shift, ground["ankle"])
    z = fa.chain_foot_pos(fa.LEG_CHAIN["r"], CS_POS, deltas, shift)[2]
    assert abs(z - 12.0) < 0.6, z
    assert fa.mirror_pose(key)["_ankle"] == {"l": 12.0}


def test_toe_clamp_lifts_toe_above_floor():
    info = fa.CharFrame(CS_POS)
    deltas = {"foot_r": info.bone_delta("foot_r", [("D", "B", 40)])}  # toe stabbed down
    chain = fa.LEG_CHAIN["r"] + ["ball_r"]
    assert fa.chain_foot_pos(chain, CS_POS, deltas, (0, 0, 0))[2] < 0
    fixed = fa.clamp_toes(info, CS_POS, deltas, (0, 0, 0))
    assert fa.chain_foot_pos(chain, CS_POS, fixed, (0, 0, 0))[2] >= CS_POS["ball_r"][2] - 0.6


KNOWN_BONES = {"pelvis", "spine_01", "spine_03", "neck_01", "head", "upperarm_l", "upperarm_r",
               "lowerarm_l", "lowerarm_r", "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r"}


def test_every_clip_uses_known_bones_and_tokens():
    import football_poses as P
    info = fa.CharFrame(CS_POS)
    for spec in P.CLIPS:
        if spec["kind"] != "oneshot":
            continue
        assert 0 in spec["keys"] and max(spec["keys"]) == spec["frames"], spec["name"]
        for f, key in spec["keys"].items():
            for variant in (key, fa.mirror_pose(key)):
                for bone, ops in variant.items():
                    if bone.startswith("_"):
                        continue
                    assert bone in KNOWN_BONES, (spec["name"], f, bone)
                    info.bone_delta(bone, ops)  # raises on a bad token or a zero axis


def test_shoot_contact_matches_gameplay_timing():
    import football_poses as P
    shoot = [c for c in P.CLIPS if c["name"] == "A_FB_Shoot_R"][0]
    assert abs(shoot["events"]["contact"] / 30.0 - 0.333) < 0.01


if __name__ == "__main__":
    n = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            n += 1
            print("ok", name)
    print("%d tests passed" % n)
