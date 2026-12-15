"""Pure pose math for the web football clips (no Blender; numpy only).

A key pose is {bone: [op, ...], "_off": (forward, right, up) cm}. Bone names
are Mixamo names without the "mixamorig:" prefix. An op (A, B, deg) turns the
bone so its A direction swings `deg` toward B, in the character frame
(F/B forward/back, U/D up/down, L/R, OUT/IN away from / toward the midline for
that bone's side) - the same convention as studio/football-anim/football_poses.py.
Like there, a bone's ops are applied in its parent's posed frame, so a rolled
pelvis carries the spine, arms and legs with it.

Directions are given in the X Bot armature data space (Blender, Z up,
character faces -Y, its left is +X).
"""

import math

import numpy as np

DIRS = {"F": (0.0, -1.0, 0.0), "B": (0.0, 1.0, 0.0), "U": (0.0, 0.0, 1.0), "D": (0.0, 0.0, -1.0),
        "L": (1.0, 0.0, 0.0), "R": (-1.0, 0.0, 0.0)}
Q_ID = np.array([1.0, 0.0, 0.0, 0.0])  # (w, x, y, z), the mathutils order


# ------------------------------------------------------------ quaternions ----
def q_mul(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return np.array([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
                     w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
                     w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2])


def q_axis_angle(axis, deg):
    axis = np.asarray(axis, dtype=np.float64)
    n = np.linalg.norm(axis)
    if n < 1e-9:
        return Q_ID.copy()
    h = math.radians(deg) * 0.5
    return np.concatenate([[math.cos(h)], axis / n * math.sin(h)])


def q_log(q):
    """Unit quaternion -> rotation vector (radians * axis), shortest arc."""
    q = np.asarray(q, dtype=np.float64)
    if q[0] < 0:
        q = -q
    v = q[1:]
    s = np.linalg.norm(v)
    if s < 1e-12:
        return np.zeros(3)
    return v / s * 2.0 * math.atan2(s, q[0])


def q_exp(rv):
    rv = np.asarray(rv, dtype=np.float64)
    a = np.linalg.norm(rv)
    if a < 1e-12:
        return Q_ID.copy()
    return np.concatenate([[math.cos(a * 0.5)], rv / a * math.sin(a * 0.5)])


# ---------------------------------------------------------------- ops ----
def side_of(bone):
    if bone.startswith("Left"):
        return "L"
    if bone.startswith("Right"):
        return "R"
    return None


def resolve(token, bone):
    if token in ("OUT", "IN"):
        side = side_of(bone)
        if side is None:
            raise ValueError("OUT/IN used on a centre bone: " + bone)
        if token == "IN":
            side = "L" if side == "R" else "R"
        token = side
    return np.array(DIRS[token])


def op_quat(bone, op):
    a, b, deg = op
    return q_axis_angle(np.cross(resolve(a, bone), resolve(b, bone)), deg)


def bone_delta(bone, ops):
    q = Q_ID.copy()
    for op in ops:  # later ops are applied after earlier ones
        q = q_mul(op_quat(bone, op), q)
    return q


# ------------------------------------------------------------- mirror ----
def mirror_name(bone):
    if bone.startswith("Left"):
        return "Right" + bone[4:]
    if bone.startswith("Right"):
        return "Left" + bone[5:]
    return bone


def mirror_pose(p):
    swap = {"L": "R", "R": "L"}
    out = {}
    for name, val in p.items():
        if name == "_off":
            out[name] = (val[0], -val[1], val[2])
        elif name.startswith("_"):
            out[name] = val
        else:
            out[mirror_name(name)] = [(swap.get(a, a), swap.get(b, b), d) for a, b, d in val]
    return out


def mirror_clip(clip, name):
    out = dict(clip)
    out["name"] = name
    out["mirror_of"] = clip["name"]
    out["keys"] = {t: mirror_pose(p) for t, p in clip["keys"].items()}
    out["plant"] = {("r" if s == "l" else "l"): spans for s, spans in clip.get("plant", {}).items()}
    if "strike_foot" in clip:
        out["strike_foot"] = "r" if clip["strike_foot"] == "l" else "l"
    if clip.get("travel_axis") == "right":
        out["travel_axis"] = "left"
    elif clip.get("travel_axis") == "left":
        out["travel_axis"] = "right"
    return out


# ------------------------------------------------------ interpolation ----
def _hermite(p0, p1, m0, m1, s, h):
    s2, s3 = s * s, s * s * s
    return ((2 * s3 - 3 * s2 + 1) * p0 + (s3 - 2 * s2 + s) * h * m0
            + (-2 * s3 + 3 * s2) * p1 + (s3 - s2) * h * m1)


def spline(times, values, t, loop=False, period=None):
    """Non-uniform Catmull-Rom through (times, values); flat ends unless loop.

    For a loop the last key must repeat the first (same value at t = period).
    """
    times = list(times)
    vals = [np.asarray(v, dtype=np.float64) for v in values]
    n = len(times)
    if n == 1:
        return vals[0]
    if loop:
        t = t % period if t != period else period
    if t <= times[0]:
        return vals[0]
    if t >= times[-1]:
        return vals[-1]

    def tangent(i):
        if 0 < i < n - 1:
            return (vals[i + 1] - vals[i - 1]) / (times[i + 1] - times[i - 1])
        if loop:  # wrap: key n-1 == key 0
            prev_t, prev_v = times[n - 2] - period, vals[n - 2]
            next_t, next_v = times[1], vals[1]
            return (next_v - prev_v) / (next_t - prev_t)
        return np.zeros_like(vals[i])

    for i in range(n - 1):
        if times[i] <= t <= times[i + 1]:
            h = times[i + 1] - times[i]
            return _hermite(vals[i], vals[i + 1], tangent(i), tangent(i + 1), (t - times[i]) / h, h)
    return vals[-1]


def pose_at(clip, t):
    """({bone: quat (w, x, y, z)}, offset (forward, right, up) cm) at time t."""
    keys = clip["keys"]
    times = sorted(keys)
    bones = sorted({b for p in keys.values() for b in p if not b.startswith("_")})
    loop = clip.get("loop", False)
    period = clip["duration"]
    deltas = {}
    for bone in bones:
        rvs = [q_log(bone_delta(bone, keys[k].get(bone, []))) for k in times]
        # keep successive rotation vectors on the same branch
        for i in range(1, len(rvs)):
            a = np.linalg.norm(rvs[i])
            if a > 1e-9 and np.dot(rvs[i], rvs[i - 1]) < 0 and a > math.pi * 0.9:
                rvs[i] = rvs[i] - rvs[i] / a * 2 * math.pi
        deltas[bone] = q_exp(spline(times, rvs, t, loop, period))
    offs = [np.asarray(keys[k].get("_off", (0.0, 0.0, 0.0)), dtype=np.float64) for k in times]
    off = spline(times, offs, t, loop, period)
    return deltas, off


def offset_vector(off):
    """(forward, right, up) cm -> data-space vector (cm)."""
    f, r, u = off
    return np.array(DIRS["F"]) * f + np.array(DIRS["R"]) * r + np.array(DIRS["U"]) * u


# -------------------------------------------------------------- plants ----
def plant_weight(spans, t, ramp, loop=False, period=None):
    """IK weight of a foot at time t: 1 inside a span, linear ramp outside."""
    w = 0.0
    for a, b in spans:
        cands = [t]
        if loop:
            cands += [t - period, t + period]
        for tt in cands:
            if a <= tt <= b:
                return 1.0
            d = a - tt if tt < a else tt - b
            w = max(w, 1.0 - d / ramp) if ramp > 0 else w
    return max(0.0, w)


def active_span(spans, t, ramp, loop=False, period=None):
    """The span (a, b) nearest to t within the ramp, else None."""
    best, best_d = None, None
    for a, b in spans:
        cands = [t] + ([t - period, t + period] if loop else [])
        for tt in cands:
            d = 0.0 if a <= tt <= b else (a - tt if tt < a else tt - b)
            if d <= ramp and (best_d is None or d < best_d):
                best, best_d = (a, b), d
    return best


def frame_times(duration, fps):
    n = int(round(duration * fps))
    return [i / float(fps) for i in range(n + 1)]


# -------------------------------------------------------------- 2-bone IK ----
def two_bone_knee(hip, knee, ankle, target):
    """New knee position for a 2-bone chain reaching `target`, keeping the bend
    plane of the current pose. Returns (knee_new, reached_target)."""
    hip, knee, ankle, target = (np.asarray(v, dtype=np.float64) for v in (hip, knee, ankle, target))
    l1, l2 = np.linalg.norm(knee - hip), np.linalg.norm(ankle - knee)
    to_t = target - hip
    d = np.linalg.norm(to_t)
    u = to_t / d
    dc = min(max(d, abs(l1 - l2) + 1e-6), l1 + l2 - 1e-6)
    bend = (knee - hip) - np.dot(knee - hip, u) * u
    if np.linalg.norm(bend) < 1e-6:
        bend = np.array(DIRS["F"]) - np.dot(DIRS["F"], u) * u
    bend /= np.linalg.norm(bend)
    cos_a = (l1 * l1 + dc * dc - l2 * l2) / (2 * l1 * dc)
    cos_a = min(1.0, max(-1.0, cos_a))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))
    return hip + l1 * (cos_a * u + sin_a * bend), abs(d - dc) < 1e-4


def hip_drop_for_reach(hip, target, reach):
    """How far (>= 0) the hip must drop straight down for target to be in reach."""
    hip, target = np.asarray(hip, dtype=np.float64), np.asarray(target, dtype=np.float64)
    h2 = (hip[0] - target[0]) ** 2 + (hip[1] - target[1]) ** 2
    if h2 >= reach * reach:
        raise ValueError("target out of reach horizontally")
    v = math.sqrt(reach * reach - h2)
    return max(0.0, (hip[2] - target[2]) - v)


def horizontal_drift_cm(points_cm):
    """Worst horizontal distance (cm) of a track from its first point."""
    p = np.asarray(points_cm, dtype=np.float64)
    if len(p) == 0:
        return 0.0
    return float(np.max(np.linalg.norm(p[:, :2] - p[0, :2], axis=1)))
