"""Pure math for build_footballer.py (numpy only, no bpy), so it can be tested anywhere.

Coordinates are Blender world space of the rest (T) pose: metres, Z up, the
character faces -Y, its left side is +X.
"""
import math

import numpy as np

# ---------------------------------------------------------------- kit layout
# Heights (m) of kit edges in the rest pose, measured on the fitted body.
SHIRT_HEM_Z = 0.935        # shirt bottom edge (hangs over the shorts waist)
SLEEVE_END_X = 0.375       # short sleeve cuff, |x| in the T-pose
SHORTS_TOP_Z = 1.035       # shorts waist (hidden under the shirt)
SHORTS_HEM_Z = 0.615       # shorts hem, mid thigh
SOCK_TOP_Z = 0.475         # socks end just under the knee
SOCK_BOTTOM_Z = 0.07       # socks run into the boots
BOOT_TOP_Z = 0.112         # boot collar just above the ankle bone
SOLE_Z = 0.020             # boot faces below this read as the sole

# Shirt UV layout, Blender convention (origin bottom left, v up).
#   front panel : u 0.00-0.50, v 0.25-1.00  (planar, seen from the front)
#   back panel  : u 0.50-1.00, v 0.25-1.00  (planar, seen from behind, upright)
#   sleeves     : v 0.00-0.20 (left sleeve u<0.5, right sleeve u>0.5)
#   collar      : v 0.21-0.24
SHIRT_PANEL_HALF_W = 0.27  # |x| covered by a torso panel
SHIRT_PANEL_Z0 = 0.90      # z at v = 0.25
SHIRT_PANEL_Z1 = 1.58      # z at v = 1.00
PANEL_V0 = 0.25


def smoothstep(e0, e1, x):
    t = np.clip((np.asarray(x, dtype=float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


NECK_POINT = (0.0, -0.085, 1.462)   # throat point of the neckline
NECK_SLOPE = 0.47                    # neckline rises this much per metre towards the back
NECK_HALF_W = 0.045                  # beyond this |x| the neckline climbs away over the shoulders
BOOT_SLOPE = 0.25                    # boot collar is lower over the instep than at the heel


def neckline_z(y, x=0.0):
    """Shirt neckline: a plane tilted up towards the nape (low at the throat, -y)
    that bends up steeply past the neck so the shoulders stay covered."""
    return NECK_POINT[2] + NECK_SLOPE * (y - NECK_POINT[1]) + 8.0 * max(0.0, abs(x) - NECK_HALF_W) ** 2


def cut_fields(piece):
    """Scalar fields f(x, y, z) that trim a kit piece: the part where f > 0 is cut away."""
    return {
        "shirt": [lambda x, y, z: SHIRT_HEM_Z - z, lambda x, y, z: abs(x) - SLEEVE_END_X,
                  lambda x, y, z: z - neckline_z(y, x)],
        "shorts": [lambda x, y, z: z - SHORTS_TOP_Z, lambda x, y, z: SHORTS_HEM_Z - z],
        "socks": [lambda x, y, z: z - SOCK_TOP_Z, lambda x, y, z: SOCK_BOTTOM_Z - z],
        "boots": [lambda x, y, z: z - (BOOT_TOP_Z + BOOT_SLOPE * y)],
        "hair": [lambda x, y, z: hairline_z(x, y) - z],
    }.get(piece, [])


HEAD_CY = -0.01  # y of the head's vertical axis (fitted body)
# hairline height (m) by angle round the head from the face (deg): forehead, temple,
# sideburn in front of the ear, over the ear, behind it, nape
HAIRLINE = ((0, 1.758), (30, 1.752), (55, 1.735), (62, 1.700), (69, 1.702), (77, 1.744),
            (118, 1.744), (135, 1.695), (180, 1.625))


def head_angle(x, y):
    """Degrees round the head's vertical axis: 0 at the face, 180 at the nape."""
    return abs(math.degrees(math.atan2(x, -(y - HEAD_CY))))


def hairline_z(x, y):
    a, z = zip(*HAIRLINE)
    return float(np.interp(head_angle(x, y), a, z))


def region_of(c, arm_weight, head_weight):
    """Kit region of a face from its centre c (x, y, z) and limb weights at its corners.

    arm_weight: summed weight of the upper arm/forearm/hand bones (0-1)
    head_weight: weight of the Head/Neck bones (0-1)
    Returns one of 'hair', 'shirt', 'shorts', 'socks', 'boots', 'skin'.
    """
    x, y, z = c
    ax = abs(x)
    if head_weight > 0.5 and z > hairline_z(x, y):
        return 'hair'
    if z <= BOOT_TOP_Z + 0.02 and ax < 0.3:
        return 'boots'
    if SOCK_BOTTOM_Z < z <= SOCK_TOP_Z and ax < 0.3:
        return 'socks'
    if arm_weight > 0.5:
        return 'shirt' if ax < SLEEVE_END_X else 'skin'
    if SHIRT_HEM_Z < z < neckline_z(y, x) and ax < SLEEVE_END_X:
        return 'shirt'
    if SHORTS_HEM_Z < z < SHORTS_TOP_Z:
        return 'shorts'
    return 'skin'


def hidden_by_kit(c, arm_weight, head_weight):
    """True for body faces well inside a kit piece (deleted: never seen, saves triangles)."""
    x, y, z = c
    ax = abs(x)
    if z < BOOT_TOP_Z - 0.03 and ax < 0.3:
        return True
    if SOCK_BOTTOM_Z + 0.03 < z < SOCK_TOP_Z - 0.035 and ax < 0.3:
        return True
    if arm_weight > 0.5:
        return ax < SLEEVE_END_X - 0.09
    if SHIRT_HEM_Z + 0.02 < z < neckline_z(y, x) - 0.025 and ax < 0.14:  # keep the flanks: seen through the sleeves
        return True
    return SHORTS_HEM_Z + 0.035 < z < SHORTS_TOP_Z - 0.01


# ---------------------------------------------------------------- kit offsets
def shirt_offset(p, n):
    """Normal offset (m) of a shirt vertex: snug at the collar, looser at hem and cuffs."""
    x, y, z = p
    ax = abs(x)
    off = 0.006 + 0.005 * smoothstep(0.0, 0.07, neckline_z(y, x) - z)
    off += 0.007 * smoothstep(1.02, SHIRT_HEM_Z, z)            # loose at the hem
    off += 0.008 * smoothstep(SLEEVE_END_X - 0.09, SLEEVE_END_X, ax)  # sleeve flare
    return off


def shorts_offset(p, n):
    """Waist snug, then flaring out towards the hem (less on the inner thigh)."""
    x, y, z = p
    inner = max(0.0, -float(n[0]) * math.copysign(1.0, x))   # normal pointing at the other leg
    flare = smoothstep(0.86, SHORTS_HEM_Z, z) * (1.0 - 0.7 * inner)
    return 0.007 + 0.024 * flare


def sock_offset(p, n):
    z = p[2]
    return 0.0035 + 0.0035 * smoothstep(SOCK_TOP_Z - 0.04, SOCK_TOP_Z - 0.01, z)  # ribbed top band


def boot_offset(p, n):
    """Upper 5 mm proud of the foot; the underside stays on the ground."""
    down = smoothstep(-0.2, -0.75, float(n[2]))
    return 0.0055 * (1.0 - down)


# ---------------------------------------------------------------- shirt UVs
def shirt_panel_uv(p, back):
    """Planar UV of a torso point on the front or back panel (Blender convention)."""
    x, _, z = p
    s = float(np.clip(x / SHIRT_PANEL_HALF_W, -1.0, 1.0))
    v = PANEL_V0 + (1.0 - PANEL_V0) * float(np.clip((z - SHIRT_PANEL_Z0) / (SHIRT_PANEL_Z1 - SHIRT_PANEL_Z0), 0, 1))
    u = 0.75 - 0.25 * s if back else 0.25 + 0.25 * s
    return u, v


def back_rect_gltf(z_lo=1.16, z_hi=1.44, half_w=0.115):
    """Back-number rectangle in glTF / three.js UV space (origin top left, v down).

    Covers the upper back from z_lo to z_hi and |x| < half_w. Returns (u0, v0, u1, v1).
    """
    u0, vlo = shirt_panel_uv((half_w, 0, z_lo), back=True)
    u1, vhi = shirt_panel_uv((-half_w, 0, z_hi), back=True)
    return (round(u0, 4), round(1 - vhi, 4), round(u1, 4), round(1 - vlo, 4))


# ---------------------------------------------------------------- body fit
def segment_map(h_q, t_q, h_m, t_m, perp=1.0):
    """4x4 affine taking segment h_q->t_q onto h_m->t_m (minimal rotation),
    scaling along the segment by the length ratio and across it by `perp`."""
    h_q, t_q, h_m, t_m = (np.asarray(a, float) for a in (h_q, t_q, h_m, t_m))
    dq, dm = t_q - h_q, t_m - h_m
    lq, lm = np.linalg.norm(dq), np.linalg.norm(dm)
    a, b = dq / lq, dm / lm
    s = perp * np.eye(3) + (lm / lq - perp) * np.outer(a, a)
    r = rotation_between(a, b)
    m = np.eye(4)
    m[:3, :3] = r @ s
    m[:3, 3] = h_m - r @ s @ h_q
    return m


def rotation_between(a, b):
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v = np.cross(a, b)
    c = float(np.dot(a, b))
    if np.linalg.norm(v) < 1e-9:
        return np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k * (1.0 / (1.0 + c))


def torso_map(head, sx, sy, dy, dz=0.0):
    """Slim a torso bone's region about the body midline and move it along y."""
    m = np.eye(4)
    m[0, 0], m[1, 1] = sx, sy
    m[1, 3] = head[1] * (1 - sy) + dy
    m[2, 3] = dz
    return m


def translate(d):
    m = np.eye(4)
    m[:3, 3] = d
    return m


def blend_points(points, weights, mats):
    """Linear-blend warp: sum_b w_b * M_b @ p (weights renormalised; unweighted points stay)."""
    p = np.c_[points, np.ones(len(points))]
    out = np.zeros_like(points)
    tot = weights.sum(1)
    for j, m in enumerate(mats):
        w = weights[:, j]
        if not w.any():
            continue
        out += w[:, None] * (p @ m.T)[:, :3]
    keep = tot < 1e-6
    out[~keep] /= tot[~keep, None]
    out[keep] = points[keep]
    return out


# ---------------------------------------------------------------- GLB grafting
def read_glb(data):
    """(json dict, bin bytes) of a GLB file."""
    import json
    import struct
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2:
        raise ValueError("not a glTF 2 binary")
    off, js, bin_ = 12, None, b""
    while off < length:
        clen, ctype = struct.unpack_from("<I4s", data, off)
        chunk = data[off + 8:off + 8 + clen]
        if ctype == b"JSON":
            js = json.loads(chunk.decode("utf-8"))
        elif ctype == b"BIN\x00":
            bin_ = bytes(chunk)
        off += 8 + clen
    return js, bin_


def write_glb(js, bin_):
    import json
    import struct
    j = json.dumps(js, separators=(",", ":")).encode("utf-8")
    j += b" " * (-len(j) % 4)
    b = bytes(bin_) + b"\x00" * (-len(bin_) % 4)
    if js.get("buffers"):
        js["buffers"][0]["byteLength"] = len(bin_)
        j = json.dumps(js, separators=(",", ":")).encode("utf-8")
        j += b" " * (-len(j) % 4)
    total = 12 + 8 + len(j) + (8 + len(b) if b else 0)
    out = struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(j), b"JSON") + j
    if b:
        out += struct.pack("<I4s", len(b), b"BIN\x00") + b
    return out


def graft_rig_and_clips(dst, src):
    """Copy the source file's animations byte for byte into dst (matched by node
    name), and its joint node TRS, so the rig and the clips are exactly the original's.
    dst must have no animations of its own."""
    dj, db = read_glb(dst)
    sj, sb = read_glb(src)
    if dj.get("animations"):
        raise ValueError("destination already has animations")
    node_ix = {n.get("name"): i for i, n in enumerate(dj["nodes"])}
    for n in sj["nodes"]:  # identical rest pose: take the source joint transforms verbatim
        name = n.get("name", "")
        if name.startswith("mixamorig") and name in node_ix:
            d = dj["nodes"][node_ix[name]]
            for k in ("translation", "rotation", "scale"):
                d.pop(k, None)
                if k in n:
                    d[k] = n[k]
    out = bytearray(db)
    bv_map, acc_map = {}, {}

    def copy_accessor(ai):
        if ai in acc_map:
            return acc_map[ai]
        a = dict(sj["accessors"][ai])
        if "sparse" in a:
            raise ValueError("sparse animation accessors are not supported")
        bvi = a["bufferView"]
        if bvi not in bv_map:
            bv = dict(sj["bufferViews"][bvi])
            start = bv.get("byteOffset", 0)
            out.extend(b"\x00" * (-len(out) % 4))
            bv["byteOffset"], bv["buffer"] = len(out), 0
            out.extend(sb[start:start + bv["byteLength"]])
            dj.setdefault("bufferViews", []).append(bv)
            bv_map[bvi] = len(dj["bufferViews"]) - 1
        a["bufferView"] = bv_map[bvi]
        dj["accessors"].append(a)
        acc_map[ai] = len(dj["accessors"]) - 1
        return acc_map[ai]

    anims = []
    for an in sj.get("animations", []):
        samplers = [{"input": copy_accessor(s["input"]), "output": copy_accessor(s["output"]),
                     "interpolation": s.get("interpolation", "LINEAR")} for s in an["samplers"]]
        channels = []
        for c in an["channels"]:
            name = sj["nodes"][c["target"]["node"]].get("name")
            if name not in node_ix:
                raise ValueError(f"clip {an.get('name')} animates {name}, missing in the new file")
            channels.append({"sampler": c["sampler"], "target": {"node": node_ix[name], "path": c["target"]["path"]}})
        anims.append({"name": an.get("name"), "samplers": samplers, "channels": channels})
    dj["animations"] = anims
    return write_glb(dj, bytes(out))
