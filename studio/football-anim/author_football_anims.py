"""
author_football_anims.py - Unreal Engine 5.x editor Python script.

Builds the football clips listed in football_poses.CLIPS by keyframing bones
directly in Unreal (no Blender needed): receive, dribble loop, step-over,
drag-back, cut inside, outside tap, shoot, and goalkeeper ready / dive / catch.
Every "mirror" clip also gets a left-side copy named <name>_Mirror.

How it works
  1. Duplicates a BASE clip (idle for one-shots, run loop for the dribble).
  2. Samples every bone of the base clip (local + component space).
  3. Adds the key-pose rotation offsets from football_poses.py, interpolated
     with ease-in/out, and keeps planted ankles at base height.
  4. Writes the bone tracks with the AnimDataController and saves.

Run inside the editor (NOT while Play-In-Editor is running, asset saves fail):
    py "D:/AI-Game-Studio-UE/WaterBalloonUE2_Football/Scripts/author_football_anims.py"
Keep football_poses.py in the same folder. Re-running overwrites the clips.
"""

import math
import os
import sys
import warnings

try:
    import unreal  # only available inside the editor
except ImportError:  # allows the pure-math tests to import this file
    unreal = None

_HERE = os.path.dirname(os.path.abspath(globals().get("__file__", ""))) if globals().get("__file__") else \
    "D:/AI-Game-Studio-UE/WaterBalloonUE2_Football/Scripts"
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import importlib  # noqa: E402
import football_poses as P  # noqa: E402
importlib.reload(P)  # pick up edits when re-run in the same editor session


# ============================== CONFIG ======================================

CONFIG = {
    "skeleton": "/Game/Characters/UEFN_Mannequin/Meshes/SK_UEFN_Mannequin",
    "out_folder": "/Game/WaterBalloon/Football/Anims",
    "bases": {
        "idle": "/Game/Characters/UEFN_Mannequin/Animations/Idle/M_Neutral_Stand_Idle_Loop.M_Neutral_Stand_Idle_Loop",
        "run": "/Game/Characters/UEFN_Mannequin/Animations/Run/M_Neutral_Run_Loop_F.M_Neutral_Run_Loop_F",
    },
    "fps": 30,
    # None = every clip in football_poses.CLIPS, or a list of names to build.
    "only": None,
    # Build the left-side copies of clips marked "mirror".
    "mirrors": True,
    # True = compute and print everything, write nothing.
    "dry_run": False,
}

REQUIRED_BONES = ["pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r",
                  "foot_l", "foot_r", "ball_l", "ball_r"]
LEG_CHAIN = {"l": ["pelvis", "thigh_l", "calf_l", "foot_l"],
             "r": ["pelvis", "thigh_r", "calf_r", "foot_r"]}

# Kept as names here so the offline tests can reach the data through this module.
flat = P.flat
RECEIVE_KEYS = P.RECEIVE_KEYS
DRIBBLE_POSTURE = P.DRIBBLE_POSTURE
DRIBBLE_TOUCH_KEYS = P.DRIBBLE_TOUCH_KEYS
DRIBBLE_HEAD_KEYS = P.DRIBBLE_HEAD_KEYS

# ============================ VECTOR / QUAT MATH =============================
# Quaternions are (x, y, z, w), Hamilton product, same algebra as FQuat.


def v_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_scale(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def v_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def v_norm(a):
    n = math.sqrt(v_dot(a, a))
    if n < 1e-9:
        raise ValueError("zero-length vector")
    return v_scale(a, 1.0 / n)


Q_ID = (0.0, 0.0, 0.0, 1.0)


def q_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def q_inv(q):
    return (-q[0], -q[1], -q[2], q[3])


def q_norm(q):
    n = math.sqrt(sum(c * c for c in q))
    return tuple(c / n for c in q)


def q_axis_angle(axis, deg):
    axis = v_norm(axis)
    h = math.radians(deg) * 0.5
    s = math.sin(h)
    return (axis[0] * s, axis[1] * s, axis[2] * s, math.cos(h))


def q_rotate(q, v):
    p = q_mul(q_mul(q, (v[0], v[1], v[2], 0.0)), q_inv(q))
    return (p[0], p[1], p[2])


def q_slerp(a, b, t):
    d = sum(x * y for x, y in zip(a, b))
    if d < 0.0:
        b, d = tuple(-c for c in b), -d
    if d > 0.9995:
        return q_norm(tuple(x + (y - x) * t for x, y in zip(a, b)))
    th = math.acos(d)
    sa, sb = math.sin((1 - t) * th) / math.sin(th), math.sin(t * th) / math.sin(th)
    return tuple(x * sa + y * sb for x, y in zip(a, b))


def ease(t):
    return t * t * (3.0 - 2.0 * t)


# ============================ POSE ENGINE ====================================


class CharFrame:
    """Character directions in component space, measured from the base pose."""

    def __init__(self, cs_pos):
        up = (0.0, 0.0, 1.0)
        right = v_sub(cs_pos["thigh_r"], cs_pos["thigh_l"])
        right = v_norm((right[0], right[1], 0.0))
        fwd = v_add(v_sub(cs_pos["ball_r"], cs_pos["foot_r"]),
                    v_sub(cs_pos["ball_l"], cs_pos["foot_l"]))
        fwd = (fwd[0], fwd[1], 0.0)
        fwd = v_norm(v_sub(fwd, v_scale(right, v_dot(fwd, right))))
        self.dirs = {"F": fwd, "B": v_scale(fwd, -1), "U": up, "D": v_scale(up, -1),
                     "R": right, "L": v_scale(right, -1)}

    def resolve(self, token, bone):
        if token in ("OUT", "IN"):
            side = "R" if bone.endswith("_r") else "L"
            if token == "IN":
                side = "L" if side == "R" else "R"
            token = side
        return self.dirs[token]

    def op_quat(self, bone, op):
        a, b, deg = op
        va, vb = self.resolve(a, bone), self.resolve(b, bone)
        return q_axis_angle(v_cross(va, vb), deg)

    def bone_delta(self, bone, ops):
        q = Q_ID
        for op in ops:  # later ops are applied after earlier ones
            q = q_mul(self.op_quat(bone, op), q)
        return q


def mirror_pose(p):
    swap = {"L": "R", "R": "L"}
    out = {}
    for name, val in p.items():
        if name.startswith("_"):
            if name == "_off":
                val = (val[0], -val[1], val[2])
            elif name == "_ground":
                val = ["r" if s == "l" else "l" for s in val]
            elif name == "_ankle":
                val = {("r" if k == "l" else "l"): z for k, z in val.items()}
            out[name] = val
            continue
        new = name[:-2] + ("_r" if name.endswith("_l") else "_l") if name[-2:] in ("_l", "_r") else name
        out[new] = [(swap.get(a, a), swap.get(b, b), d) for a, b, d in val]
    return out


def resolve_keys(keys, frame, frame_ids=None):
    """Return (pose_a, pose_b, t) bracketing `frame` in a {frame: pose} dict."""
    ids = sorted(frame_ids or keys.keys())
    if frame <= ids[0]:
        return keys[ids[0]], keys[ids[0]], 0.0
    for a, b in zip(ids, ids[1:]):
        if a <= frame <= b:
            return keys[a], keys[b], ease((frame - a) / float(b - a))
    return keys[ids[-1]], keys[ids[-1]], 0.0


def blend_deltas(frame_info, pa, pb, t):
    """Per-bone delta quats and pelvis offset blended between two key poses."""
    bones = {k for k in list(pa) + list(pb) if not k.startswith("_")}
    deltas = {}
    for bone in bones:
        qa = frame_info.bone_delta(bone, pa.get(bone, []))
        qb = frame_info.bone_delta(bone, pb.get(bone, []))
        deltas[bone] = q_slerp(qa, qb, t)
    oa, ob = pa.get("_off", (0, 0, 0)), pb.get("_off", (0, 0, 0))
    off = tuple(x + (y - x) * t for x, y in zip(oa, ob))
    # planted legs of both keys, blended by t so the pelvis never pops
    ground = {"a": pa.get("_ground", []), "b": pb.get("_ground", []), "t": t, "ankle": {}}
    # "_ankle": {"r": z_cm} pins a free foot's ankle height at that key
    aa, ab = pa.get("_ankle", {}), pb.get("_ankle", {})
    for side in set(aa) | set(ab):
        if side in aa and side in ab:
            ground["ankle"][side] = (aa[side] + (ab[side] - aa[side]) * t, 1.0)
        elif side in aa:
            ground["ankle"][side] = (aa[side], 1.0 - t)
        else:
            ground["ankle"][side] = (ab[side], t)
    return deltas, off, ground


def offset_cs(frame_info, off):
    d = frame_info.dirs
    return v_add(v_add(v_scale(d["F"], off[0]), v_scale(d["R"], off[1])), v_scale(d["U"], off[2]))


def chain_foot_pos(chain, cs_pos, deltas, pelvis_shift):
    """FK of pelvis->thigh->calf->foot with deltas applied (positions only)."""
    acc = Q_ID
    pos = v_add(cs_pos[chain[0]], pelvis_shift)
    for parent, child in zip(chain, chain[1:]):
        acc = q_mul(acc, deltas.get(parent, Q_ID))
        pos = v_add(pos, q_rotate(acc, v_sub(cs_pos[child], cs_pos[parent])))
    return pos


def _bisect(f, lo, hi, goal, steps=24):
    """Angle in [lo, hi] where the increasing function f reaches goal (clamped)."""
    if f(lo) >= goal:
        return lo
    if f(hi) <= goal:
        return hi
    for _ in range(steps):
        mid = (lo + hi) * 0.5
        if f(mid) < goal:
            lo = mid
        else:
            hi = mid
    return (lo + hi) * 0.5


def _with_extra(deltas, bone, q):
    out = dict(deltas)
    out[bone] = q_mul(q, deltas.get(bone, Q_ID))
    return out


def pin_ankles(info, cs_pos, deltas, shift, ankle):
    """Bend the knee (and, if needed, swing the thigh) of a free leg so its
    ankle reaches the key's "_ankle" height."""
    for side, (target, w) in ankle.items():
        if w <= 1e-3:
            continue
        chain, calf, thigh = LEG_CHAIN[side], "calf_" + side, "thigh_" + side
        z0 = chain_foot_pos(chain, cs_pos, deltas, shift)[2]
        goal = z0 + (target - z0) * w

        def apply(th, kn, d0=deltas, calf=calf, thigh=thigh):
            d = _with_extra(d0, thigh, info.op_quat(thigh, ("D", "F", th))) if th else d0
            return _with_extra(d, calf, info.op_quat(calf, ("D", "B", kn)))

        def err(th, kn, chain=chain):
            return abs(chain_foot_pos(chain, cs_pos, apply(th, kn), shift)[2] - goal)

        # ankle height is not monotonic in knee angle (lowest when the shin is
        # vertical), so search the range and keep the closest, smallest change
        best = min(((0.0, x * 0.5) for x in range(-40, 121)),
                   key=lambda p: (round(err(*p), 1), abs(p[1])))
        if err(*best) > 0.5:  # knee alone can't reach: also swing the thigh
            grid = [(float(th), float(kn)) for th in range(-20, 21, 2) for kn in range(-20, 61, 2)]
            best = min(grid, key=lambda p: (round(err(*p), 1), abs(p[0]) + abs(p[1])))
        deltas = apply(*best)
    return deltas


TOE_FLOOR_CM = 3.0


def clamp_toes(info, cs_pos, deltas, shift):
    """Tilt a foot toe-up just enough that its toe bone stays above the floor."""
    for side in ("l", "r"):
        chain, foot = LEG_CHAIN[side] + ["ball_" + side], "foot_" + side
        if chain[-1] not in cs_pos:
            continue
        floor = min(cs_pos[chain[-1]][2], TOE_FLOOR_CM)

        def toe_z(a, chain=chain, foot=foot):
            d = _with_extra(deltas, foot, info.op_quat(foot, ("D", "F", a)))
            return chain_foot_pos(chain, cs_pos, d, shift)[2]

        if toe_z(0.0) >= floor - 0.5:
            continue
        a = _bisect(toe_z, 0.0, 60.0, floor)
        deltas = _with_extra(deltas, foot, info.op_quat(foot, ("D", "F", a)))
    return deltas


def _ground_err(cs_pos, deltas, shift, sides):
    if not sides:
        return 0.0
    errs = []
    for side in sides:
        chain = LEG_CHAIN[side]
        new = chain_foot_pos(chain, cs_pos, deltas, shift)
        errs.append(cs_pos[chain[-1]][2] - new[2])
    return sum(errs) / len(errs)


def ground_fix(cs_pos, deltas, shift, ground, mirror=False):
    """Pelvis z correction so planted ankles stay at their base height.

    `ground` is a list of planted sides, or the dict from blend_deltas
    ({"a": sides, "b": sides, "t": t}) whose two corrections are blended.
    A key with no planted side (a jump or a dive) adds no correction.
    """
    if isinstance(ground, dict):
        za = _ground_err(cs_pos, deltas, shift, ground["a"])
        zb = _ground_err(cs_pos, deltas, shift, ground["b"])
        t = ground["t"]
        if not ground["a"]:
            za = 0.0
        if not ground["b"]:
            zb = 0.0
        z = za + (zb - za) * t
    else:
        z = _ground_err(cs_pos, deltas, shift, ground)
    return (shift[0], shift[1], shift[2] + z)


def new_local_rot(local_rot, cs_rot, delta):
    """L' = L * B^-1 * D * B  (D in component space, inherited by children)."""
    return q_norm(q_mul(q_mul(q_mul(local_rot, q_inv(cs_rot)), delta), cs_rot))


def new_pelvis_local_pos(local_pos, local_rot, cs_rot, shift_cs):
    parent_rot = q_mul(cs_rot, q_inv(local_rot))
    return v_add(local_pos, q_rotate(q_inv(parent_rot), shift_cs))


# ============================ UNREAL I/O =====================================


def log(msg):
    if unreal:
        unreal.log("[FBAnim] " + msg)
    else:
        print("[FBAnim] " + msg)


def _q(t):
    r = t.rotation
    return (r.x, r.y, r.z, r.w)


def _v(v):
    return (v.x, v.y, v.z)


def sample_base(seq, frame):
    opts = unreal.AnimPoseEvaluationOptions()
    try:
        opts.set_editor_property("evaluation_type", unreal.AnimDataEvalType.SOURCE)
    except Exception:
        pass
    ape = unreal.AnimPoseExtensions
    pose_ = ape.get_anim_pose_at_frame(seq, frame, opts)
    names = [str(n) for n in ape.get_bone_names(pose_)]
    data = {}
    for n in names:
        lt = ape.get_bone_pose(pose_, n, unreal.AnimPoseSpaces.LOCAL)
        wt = ape.get_bone_pose(pose_, n, unreal.AnimPoseSpaces.WORLD)
        data[n] = {"lp": _v(lt.translation), "lr": _q(lt), "ls": _v(lt.scale3d),
                   "cp": _v(wt.translation), "cr": _q(wt)}
    return names, data


def clip_info(seq):
    n = unreal.AnimationLibrary.get_num_frames(seq)
    length = unreal.AnimationLibrary.get_sequence_length(seq)
    fps = n / length if length > 0 else 30.0
    return n, fps


def build_frames(names, base_frames, deltas_for_frame, mirror, root_motion=False):
    """Return {bone: (pos[], rot[], scl[])} for every output frame.

    With root_motion, the horizontal part of the pelvis offset moves the root
    bone instead, so "Enable Root Motion" carries the capsule (GK dive).
    """
    tracks = {n: ([], [], []) for n in names}
    info = CharFrame({n: base_frames[0][n]["cp"] for n in names})
    for i, base in enumerate(base_frames):
        cs_pos = {n: base[n]["cp"] for n in names}
        deltas, off, ground = deltas_for_frame(i, info)
        shift = ground_fix(cs_pos, deltas, offset_cs(info, off), ground, mirror)
        if isinstance(ground, dict) and ground.get("ankle"):
            deltas = pin_ankles(info, cs_pos, deltas, shift, ground["ankle"])
        deltas = clamp_toes(info, cs_pos, deltas, shift)
        root_shift = (0.0, 0.0, 0.0)
        if root_motion and "root" in names:
            root_shift, shift = (shift[0], shift[1], 0.0), (0.0, 0.0, shift[2])
        for n in names:
            b = base[n]
            rot = new_local_rot(b["lr"], b["cr"], deltas[n]) if n in deltas else b["lr"]
            if n == "pelvis":
                pos = new_pelvis_local_pos(b["lp"], b["lr"], b["cr"], shift)
            elif n == "root":
                pos = v_add(b["lp"], root_shift)
            else:
                pos = b["lp"]
            tracks[n][0].append(pos)
            tracks[n][1].append(rot)
            tracks[n][2].append(b["ls"])
    return tracks


def write_clip(base_path, out_path, tracks, fps, frames, change_length):
    if CONFIG["dry_run"]:
        log("dry run: would write %s (%d keys)" % (out_path, frames + 1))
        return None
    eal = unreal.EditorAssetLibrary
    if not eal.does_asset_exist(out_path):
        if not eal.duplicate_asset(base_path, out_path):
            raise RuntimeError("could not duplicate %s to %s" % (base_path, out_path))
    seq = unreal.load_asset(out_path)
    ctrl = seq.get_editor_property("controller")
    ctrl.open_bracket(unreal.Text("Author football anim"))
    try:
        if change_length:
            ctrl.set_frame_rate(unreal.FrameRate(int(round(fps)), 1))
            ctrl.set_number_of_frames(unreal.FrameNumber(frames))
        for bone, (pos, rot, scl) in tracks.items():
            with warnings.catch_warnings():  # "Track already exists" for bones copied from the base
                warnings.simplefilter("ignore")
                ctrl.add_bone_curve(bone)
            ok = ctrl.set_bone_track_keys(
                bone,
                [unreal.Vector(*p) for p in pos],
                [unreal.Quat(*r) for r in rot],
                [unreal.Vector(*s) for s in scl])
            if not ok:
                log("WARNING: set_bone_track_keys failed for %s" % bone)
    finally:
        ctrl.close_bracket()
    eal.save_asset(out_path)
    log("saved %s" % out_path)
    return seq


def report(seq, frame, label, side="r"):
    """Log ankle heights, toe direction and the lowest bone (ground check)."""
    if seq is None:
        return
    try:
        names, data = sample_base(seq, frame)
        foot, ball = "foot_" + side, "ball_" + side
        toe = v_sub(data[ball]["cp"], data[foot]["cp"])
        yaw = math.degrees(math.atan2(toe[0], toe[1]))
        low = min(names, key=lambda n: data[n]["cp"][2])
        log("%s: %s ankle %.1f cm, other ankle %.1f cm, toe dir %.0f deg in mesh XY, "
            "pelvis %.1f cm, lowest bone %s at %.1f cm"
            % (label, side, data[foot]["cp"][2], data["foot_" + ("l" if side == "r" else "r")]["cp"][2],
               yaw, data["pelvis"]["cp"][2], low, data[low]["cp"][2]))
    except Exception as exc:  # reporting must never break a build
        log("%s: report skipped (%s)" % (label, exc))


# ============================ BUILDERS =======================================


def check_bones(names):
    missing = [b for b in REQUIRED_BONES if b not in names]
    if missing:
        raise RuntimeError("skeleton lacks %s; bones are: %s" % (missing, ", ".join(names)))


def load_base(kind):
    path = CONFIG["bases"][kind]
    seq = unreal.load_asset(path)
    if seq is None:
        raise RuntimeError("base clip not found: %s" % path)
    return path, seq


def out_path(name, mirror):
    return CONFIG["out_folder"] + "/" + name + ("_Mirror" if mirror else "")


def build_oneshot(spec, mirror):
    base_path, base = load_base(spec["base"])
    n_base, fps_base = clip_info(base)
    fps, frames = CONFIG["fps"], spec["frames"]
    keys = {f: (mirror_pose(p) if mirror else p) for f, p in spec["keys"].items()}
    base_frames, names = [], None
    for i in range(frames + 1):
        bf = int(round(i / float(fps) * fps_base)) % max(n_base, 1)
        names, data = sample_base(base, bf)
        base_frames.append(data)
    check_bones(names)

    def deltas_for_frame(i, info):
        pa, pb, t = resolve_keys(keys, i)
        return blend_deltas(info, pa, pb, t)

    root_motion = spec.get("root_motion", False)
    tracks = build_frames(names, base_frames, deltas_for_frame, mirror, root_motion)
    out = out_path(spec["name"], mirror)
    seq = write_clip(base_path, out, tracks, fps, frames, True)
    if seq is not None:
        seq.set_editor_property("enable_root_motion", bool(root_motion))
        unreal.EditorAssetLibrary.save_asset(out)
    side = "l" if mirror else "r"
    for f in spec.get("report", []):
        report(seq, f, "%s f%d" % (spec["name"], f), side)
    ev = ", ".join("%s %.3f s" % (k, v / float(fps)) for k, v in spec.get("events", {}).items())
    log("%s: length %.2f s; %s" % (out.split("/")[-1], frames / float(fps), ev or "no events"))

def detect_contact(base_frames, side):
    """Touch frame: just before the touching foot lands, after its forward swing.

    v1 used the furthest-forward frame, which is mid-swing with the ankle about
    25 cm up. v2 walks on from there to the first frame where the ankle is
    within 3 cm of its lowest height, then steps back 1 frame.
    """
    foot = "foot_" + side
    n = len(base_frames)
    info = CharFrame({k: base_frames[0][k]["cp"] for k in base_frames[0]})
    fwd = [v_dot(v_sub(d[foot]["cp"], d["pelvis"]["cp"]), info.dirs["F"]) for d in base_frames]
    hgt = [d[foot]["cp"][2] for d in base_frames]
    peak = max(range(n), key=lambda i: fwd[i])
    low = min(hgt)
    for k in range(n):
        i = (peak + k) % n
        if hgt[i] <= low + 3.0:
            return (i - 1) % n
    return peak


def dribble_pose_at(i, n, contact, fps, mirror):
    scale = fps / 30.0
    d = ((i - contact + n // 2) % n) - n // 2
    touch_keys = {int(round(k * scale)): (mirror_pose(v) if mirror else v)
                  for k, v in DRIBBLE_TOUCH_KEYS.items()}
    pa, pb, t = resolve_keys(touch_keys, d)
    posture = mirror_pose(DRIBBLE_POSTURE) if mirror else DRIBBLE_POSTURE
    phase = ((i - contact) % n) / float(n)
    head_keys = {k: {"head": [("U", "F", v)]} for k, v in DRIBBLE_HEAD_KEYS.items()}
    ha, hb, ht = resolve_keys(head_keys, phase)
    return posture, (pa, pb, t), (ha, hb, ht)


def build_dribble(spec, mirror):
    base_path, base = load_base(spec["base"])
    n, fps = clip_info(base)
    log("dribble base %s (%d frames @ %.1f fps)" % (base_path, n, fps))
    base_frames, names = [], None
    for i in range(n + 1):
        names, data = sample_base(base, i)
        base_frames.append(data)
    check_bones(names)
    side = "l" if mirror else "r"
    contact = detect_contact(base_frames[:n], side)

    def deltas_for_frame(i, info):
        posture, (pa, pb, t), (ha, hb, ht) = dribble_pose_at(i, n, contact, fps, mirror)
        touch, _, _ = blend_deltas(info, pa, pb, t)
        head, _, _ = blend_deltas(info, ha, hb, ht)
        deltas = {b: info.bone_delta(b, ops) for b, ops in posture.items()}
        for b, q in list(touch.items()) + list(head.items()):
            deltas[b] = q_mul(q, deltas.get(b, Q_ID))
        return deltas, (0, 0, 0), []

    touched = set(DRIBBLE_POSTURE) | {"head"} | {b for p in DRIBBLE_TOUCH_KEYS.values() for b in p}
    if mirror:
        touched = set(mirror_pose({b: [] for b in touched}))
    tracks = build_frames(names, base_frames, deltas_for_frame, mirror)
    tracks = {b: v for b, v in tracks.items() if b in touched}
    out = out_path(spec["name"], mirror)
    seq = write_clip(base_path, out, tracks, fps, n, False)
    report(seq, contact, "dribble touch", side)
    log("dribble: touch at frame %d = %.3f s of %.3f s loop" % (contact, contact / fps, n / fps))


def selected_clips():
    only = CONFIG["only"]
    for spec in P.CLIPS:
        if only and spec["name"] not in only:
            continue
        yield spec, False
        if spec.get("mirror") and CONFIG["mirrors"]:
            yield spec, True


def main():
    if unreal is None:
        raise SystemExit("run this inside the Unreal Editor")
    done, failed = [], []
    for spec, mirror in selected_clips():
        label = spec["name"] + ("_Mirror" if mirror else "")
        try:
            if spec["kind"] == "dribble_loop":
                build_dribble(spec, mirror)
            else:
                build_oneshot(spec, mirror)
            done.append(label)
        except Exception as exc:  # report and continue with the other clips
            failed.append(label)
            unreal.log_error("[FBAnim] %s failed: %s" % (label, exc))
    log("built %d clips: %s" % (len(done), ", ".join(done)))
    if failed:
        log("FAILED %d: %s" % (len(failed), ", ".join(failed)))


if __name__ == "__main__":
    main()
