"""Build the football-web footballer: a human body in a football kit, skinned to
the Mixamo X Bot skeleton so the game's existing idle/walk/run clips play on it.

Run headless with the pip bpy wheel (Blender 4.4) or Blender itself:

    /tmp/bpyenv/bin/python studio/blender/web/build_footballer.py -- \
        --xbot football-web/assets/player.json \
        --out football-web/assets/footballer.json \
        --preview /mnt/project-files/football-web/footballer_preview.png
    blender -b --factory-startup -P studio/blender/web/build_footballer.py -- (same args)

Inputs
  --xbot   The game's current asset (JSON {"data": base64 GLB} or a .glb): Mixamo
           X Bot, bones mixamorig:*, clips idle/walk/run/... Its armature, rest
           pose and clips are copied unchanged; its robot meshes are dropped.
  --base   Human base mesh. Default: Quaternius "Universal Base Characters -
           Standard", Superhero_Male_FullBody, CC0 1.0 (quaternius.itch.io/
           universal-base-characters), fetched from a pinned GitHub mirror and
           checked by SHA-256. That copy has its triangle winding reversed; the
           script flips it back.

What it does
  1. Fits the base mesh onto the X Bot skeleton: a linear-blend warp driven by
     the base mesh's own skin weights moves each limb so its joints land on the
     mixamorig joints, slims the superhero build and moves the body onto the
     X Bot's posture. Its weights are then renamed to mixamorig:* bones.
  2. Cuts kit shells out of the body surface (copies keep the skin weights, so
     they deform with the clips) and pushes them out along the normals:
     Shirt (collar, short flared sleeves, loose hem), Shorts (flared hem),
     Socks (to the knee, ribbed top), Boots (upper + white sole). A Hair shell
     is cut from the scalp. Body faces fully under the kit are deleted.
  3. Materials (exact names, the game recolours them): Shirt, Shorts, Socks,
     Skin, Hair (+ eyebrows), Boots (black upper, white sole texture) and Eyes.
  4. Exports GLB with the X Bot armature and all its clips, wraps it as
     {"format": "glb-base64", "data": ...}, writes a JSON report and, with
     --preview, renders the exported file in the run clip (Cycles CPU).

Shirt UVs (back number)
  Torso faces are planar-projected onto two panels; in glTF / three.js UV
  space (origin top left, as a canvas texture with flipY = false):
    front panel  u 0.00-0.50, v 0.00-0.75   (as seen from the front)
    back panel   u 0.50-1.00, v 0.00-0.75   (as seen from behind, upright:
                                             canvas x right = player's right)
    sleeves v 0.80-1.00, collar v 0.76-0.79
  Panel v maps linearly to height: v = 0 at z = 1.58 m, v = 0.75 at z = 0.90 m;
  u maps linearly to x over +-0.27 m. The upper-back number rectangle
  (z 1.16-1.44 m, |x| < 0.115 m) is stored on the Shirt material as
  extras.backNumberRect = [u0, v0, u1, v1] and in the report.
"""
import argparse
import base64
import hashlib
import json
import math
import os
import sys
import tempfile
import urllib.request

import bpy  # noqa: I001  (bpy first: the pip wheel registers bmesh/mathutils on import)
import bmesh
import mathutils
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import footballer_core as core  # noqa: E402

BASE_URL = ("https://raw.githubusercontent.com/looplj/reveric/"
            "d7d37832a7cc76c7c9d3add38bae62f333014ba5/assets/director/models/"
            "quaternius-standard-male.glb")
BASE_SHA256 = "ae824c673d2279094709a215578de3daa1966ebc580af52700dacfe945b480b5"
BASE_LICENSE = "CC0 1.0 - Quaternius, Universal Base Characters (Standard), Superhero_Male_FullBody"

KIT_MATERIALS = ("Shirt", "Shorts", "Socks", "Boots", "Skin", "Hair")
KEEP_CLIPS = ("idle", "walk", "run")
TRI_BUDGET = 25000

# preview kit colours (team 0 of the game) and material roughness
COLORS = {
    "Shirt": ((0.011, 0.093, 0.69), 0.85), "Shorts": ((0.9, 0.9, 0.9), 0.85),
    "Socks": ((0.011, 0.093, 0.69), 0.9), "Skin": ((0.75, 0.47, 0.33), 0.55),
    "Hair": ((0.012, 0.006, 0.004), 0.7), "Boots": ((1.0, 1.0, 1.0), 0.35),
    "Eyes": ((1.0, 1.0, 1.0), 0.2),
}

SIDES = {"l": "Left", "r": "Right"}
LIMB = {"clavicle": "Shoulder", "upperarm": "Arm", "lowerarm": "ForeArm", "hand": "Hand",
        "thigh": "UpLeg", "calf": "Leg", "foot": "Foot", "ball": "ToeBase", "ball_leaf": "Toe_End"}
TRUNK = {"root": "Hips", "pelvis": "Hips", "spine_01": "Spine", "spine_02": "Spine1",
         "spine_03": "Spine2", "neck_01": "Neck", "Head": "Head"}
FINGERS = {"thumb": "Thumb", "index": "Index", "middle": "Middle", "ring": "Ring", "pinky": "Pinky"}
ARM_BONES = ("Arm", "ForeArm", "Hand")


def log(*a):
    print("[footballer]", *a, flush=True)


def fail(msg):
    log("ERROR:", msg)
    sys.exit(1)


# ------------------------------------------------------------------ inputs
def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    here = os.path.dirname(os.path.abspath(__file__))
    repo = os.path.abspath(os.path.join(here, "..", "..", ".."))
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--xbot", default=os.path.join(repo, "football-web", "assets", "player.json"))
    p.add_argument("--base", default=None, help="base mesh GLB (default: download the pinned CC0 file)")
    p.add_argument("--cache", default=os.path.join(tempfile.gettempdir(), "footballer-cache"))
    p.add_argument("--out", default=os.path.join(repo, "football-web", "assets", "footballer.json"))
    p.add_argument("--report", default=None, help="report JSON (default: next to --out's work dir)")
    p.add_argument("--glb", default=None, help="also keep the raw .glb here")
    p.add_argument("--preview", default=None, help="render a 1280x720 PNG of the exported model")
    p.add_argument("--samples", type=int, default=48)
    return p.parse_args(argv)


def decode_xbot(path, work):
    if path.endswith(".glb"):
        return path
    with open(path) as f:
        data = json.load(f)["data"]
    out = os.path.join(work, "xbot.glb")
    with open(out, "wb") as f:
        f.write(base64.b64decode(data))
    return out


def fetch_base(path, cache):
    if path:
        return path
    os.makedirs(cache, exist_ok=True)
    out = os.path.join(cache, "quaternius-standard-male.glb")
    if not os.path.exists(out):
        log("downloading base mesh", BASE_URL)
        urllib.request.urlretrieve(BASE_URL, out)
    digest = hashlib.sha256(open(out, "rb").read()).hexdigest()
    if digest != BASE_SHA256:
        fail(f"base mesh checksum mismatch: {digest}")
    return out


def import_glb(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    for o in list(new):
        if o.type == "MESH" and o.name.startswith("Icosphere") and not o.vertex_groups:
            new.remove(o)  # the importer's bone display shape, not part of the file
            bpy.data.objects.remove(o)
    return new


# ------------------------------------------------------------------ helpers
def mixamo_name(q):
    if q in TRUNK:
        return "mixamorig:" + TRUNK[q]
    *stem, side = q.split("_")
    side = SIDES[side]
    stem = "_".join(stem)
    if stem in LIMB:
        return f"mixamorig:{side}{LIMB[stem]}"
    finger, idx = stem.split("_")[:2]
    return f"mixamorig:{side}Hand{FINGERS[finger]}{int(idx)}"


def joints(arm):
    mw = arm.matrix_world
    return {b.name.replace("mixamorig:", ""): np.array(mw @ b.head_local) for b in arm.data.bones}


def weights_matrix(obj, names):
    idx = {n: i for i, n in enumerate(names)}
    gname = {g.index: g.name for g in obj.vertex_groups}
    w = np.zeros((len(obj.data.vertices), len(names)))
    for v in obj.data.vertices:
        for g in v.groups:
            n = gname[g.group]
            if n in idx:
                w[v.index, idx[n]] += g.weight
    return w


def get_co(me):
    a = np.zeros(len(me.vertices) * 3)
    me.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def set_co(me, co):
    me.vertices.foreach_set("co", co.reshape(-1))
    me.update()


def fix_winding(obj):
    """The mirror reversed the winding; flip back when normals point inwards."""
    me = obj.data
    co = get_co(me)
    c = co.mean(0)
    score = sum(p.normal.dot(p.center - mathutils.Vector(c)) for p in me.polygons)
    if score < 0:
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
    bm = bmesh.new()  # glTF splits vertices on UV seams; weld them so offset shells stay closed
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bm.to_mesh(me)
    bm.free()
    if me.has_custom_normals:
        with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
    me.shade_smooth()
    while me.color_attributes:  # unused vertex colours: keep them out of the file (remove by name,
        me.color_attributes.remove(me.color_attributes[me.color_attributes[0].name])  # refs go stale)
    return score < 0


# ------------------------------------------------------------------ 1. fit
def fit_matrices(QJ, MJ):
    """Per base-mesh bone affine that carries its region onto the mixamorig joints."""
    lift = np.array([0, 0, 0.007])  # base mesh feet sit 1 cm under the X Bot's
    hip_dy = MJ["LeftUpLeg"][1] - QJ["thigh_l"][1]
    sh_dy = MJ["LeftArm"][1] - QJ["upperarm_l"][1]
    neck_dy = MJ["Neck"][1] - QJ["neck_01"][1]
    head_dy = MJ["Head"][1] - QJ["Head"][1]
    trunk = {  # name: (sx, sy, dy)
        "root": (0.95, 0.97, hip_dy), "pelvis": (0.95, 0.97, hip_dy),
        "spine_01": (0.93, 0.95, hip_dy * 0.65 + sh_dy * 0.35),
        "spine_02": (0.91, 0.95, hip_dy * 0.3 + sh_dy * 0.7),
        "spine_03": (0.9, 0.95, sh_dy), "neck_01": (0.88, 0.92, neck_dy), "Head": (1.0, 1.0, head_dy),
    }
    M = {n: core.torso_map(QJ[n], sx, sy, dy) for n, (sx, sy, dy) in trunk.items()}
    for s, side in SIDES.items():
        sign = 1.0 if s == "l" else -1.0
        q = lambda n: QJ[f"{n}_{s}"]  # noqa: E731
        m = lambda n: MJ[f"{side}{n}"]  # noqa: E731
        M[f"clavicle_{s}"] = core.torso_map(q("clavicle"), 0.9, 0.95, sh_dy)
        shoulder = np.array([sign * 0.175, m("Arm")[1], m("Arm")[2]])
        M[f"upperarm_{s}"] = core.segment_map(q("upperarm"), q("lowerarm"), shoulder, m("ForeArm"), 0.86)
        M[f"lowerarm_{s}"] = core.segment_map(q("lowerarm"), q("hand"), m("ForeArm"), m("Hand"), 0.92)
        M[f"hand_{s}"] = core.translate(m("Hand") - q("hand"))
        hip = np.array([sign * 0.098, m("UpLeg")[1], q("thigh")[2]])
        M[f"thigh_{s}"] = core.segment_map(q("thigh"), q("calf"), hip, m("Leg"), 0.9)
        M[f"calf_{s}"] = core.segment_map(q("calf"), q("foot"), m("Leg"), m("Foot") + lift, 0.93)
        for n in ("foot", "ball", "ball_leaf"):
            M[f"{n}_{s}"] = core.translate(m("Foot") + lift - q("foot"))
    return M


def fit_to_skeleton(meshes, qarm, xarm):
    QJ, MJ = joints(qarm), joints(xarm)
    M = fit_matrices(QJ, MJ)
    names = [b.name for b in qarm.data.bones]
    mats = [M.get(n) for n in names]
    for i, n in enumerate(names):  # fingers and anything else follow their hand / parent
        b = qarm.data.bones[n]
        while mats[i] is None:
            b = b.parent
            mats[i] = M.get(b.name) if b else np.eye(4)
    for o in meshes:
        w = weights_matrix(o, names)
        set_co(o.data, core.blend_points(get_co(o.data), w, mats))
        # rename weights to mixamorig bones (several base bones may merge into one)
        target = sorted({mixamo_name(n) for n in names})
        tix = {n: i for i, n in enumerate(target)}
        wm = np.zeros((w.shape[0], len(target)))
        for j, n in enumerate(names):
            wm[:, tix[mixamo_name(n)]] += w[:, j]
        o.vertex_groups.clear()
        for j, n in enumerate(target):
            if n not in xarm.data.bones:
                fail(f"no bone {n} on the X Bot")
            col = wm[:, j]
            nz = np.nonzero(col > 1e-4)[0]
            if len(nz) == 0:
                continue
            g = o.vertex_groups.new(name=n)
            for vi in nz:
                g.add([int(vi)], float(col[vi]), "REPLACE")
        o.parent = xarm
        o.matrix_parent_inverse = xarm.matrix_world.inverted()
        mod = next((m for m in o.modifiers if m.type == "ARMATURE"), None) or o.modifiers.new("Armature", "ARMATURE")
        mod.object = xarm


# ------------------------------------------------------------------ 2. kit
def vertex_bone_weight(obj, pred):
    w = np.zeros(len(obj.data.vertices))
    names = {g.index: g.name.replace("mixamorig:", "") for g in obj.vertex_groups}
    for v in obj.data.vertices:
        for g in v.groups:
            if pred(names[g.group]):
                w[v.index] += g.weight
    return w


def is_arm_bone(n):
    n = n.replace("Left", "").replace("Right", "")
    return n in ARM_BONES or n.startswith("Hand")


def classify_faces(body):
    """Per kit piece the body faces it starts from (any corner inside: the cut
    planes trim them later), the hair faces, and the body faces hidden by kit."""
    me = body.data
    arm_w = vertex_bone_weight(body, is_arm_bone)
    head_w = vertex_bone_weight(body, lambda n: n == "Head")
    vreg = [core.region_of(tuple(v.co), arm_w[v.index], head_w[v.index]) for v in me.vertices]
    pieces = {r: [] for r in ("shirt", "shorts", "socks", "boots", "hair")}
    hidden = []
    for p in me.polygons:
        vs = list(p.vertices)
        a, h = float(arm_w[vs].mean()), float(head_w[vs].mean())
        c = tuple(p.center)
        for r in {vreg[i] for i in vs} - {"skin"}:
            pieces[r].append(p.index)
        hidden.append(core.hidden_by_kit(c, a, h))
    return pieces, hidden


def new_object_like(src, name, mesh):
    o = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(o)
    o.parent = src.parent
    o.matrix_parent_inverse = src.matrix_parent_inverse.copy()
    o.matrix_world = src.matrix_world.copy()
    mod = o.modifiers.new("Armature", "ARMATURE")
    mod.object = src.modifiers["Armature"].object
    return o


def cut_by_field(bm, field):
    """Cut the mesh along field == 0 and delete the side where field > 0. New vertices
    get interpolated skin weights and UVs (bmesh edge split), so the edge stays clean."""
    val = {v: field(*v.co) for v in bm.verts}
    rim = []
    for e in list(bm.edges):
        a, b = e.verts
        fa, fb = val[a], val[b]
        if (fa > 0) != (fb > 0):
            t = min(max(fa / (fa - fb), 1e-3), 1 - 1e-3)
            _, nv = bmesh.utils.edge_split(e, a, t)
            val[nv] = 0.0
            rim.append(nv)
    if rim:
        bmesh.ops.connect_verts(bm, verts=rim)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if max(val[v] for v in f.verts) > 1e-9], context="FACES")


def taubin_smooth(bm, iterations=12, lam=0.5, mu=-0.53, pinned=()):
    """Shrink-free smoothing (Taubin): irons muscle detail out of the cloth."""
    verts = bm.verts[:]
    idx = {v: i for i, v in enumerate(verts)}
    co = np.array([v.co for v in verts])
    # inner vertices average all neighbours; rim vertices only their rim neighbours,
    # which evens out the cut edges (hems, neckline) without pulling them off the rim
    nbr = [[idx[e.other_vert(v)] for e in v.link_edges if not v.is_boundary or e.is_boundary]
           for v in verts]
    free = np.array([v not in pinned for v in verts])
    for it in range(iterations * 2):
        avg = np.array([co[n].mean(0) if n else co[i] for i, n in enumerate(nbr)])
        f = lam if it % 2 == 0 else mu
        co[free] += f * (avg[free] - co[free])
    for v, c in zip(verts, co):
        v.co = c


def cut_shell(body, name, keep_faces, offset_fn, fields=(), smooth=0):
    """Copy of the body faces in keep_faces, trimmed along the fields (clean hems),
    optionally smoothed into cloth, and pushed out along the vertex normals."""
    me = body.data.copy()
    me.name = name
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    keep = set(keep_faces)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in keep], context="FACES")
    for field in fields:
        cut_by_field(bm, field)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    if smooth:
        taubin_smooth(bm, smooth)
    bm.normal_update()
    moved = [(v, v.co + v.normal * offset_fn(tuple(v.co), tuple(v.normal))) for v in bm.verts]
    for v, co in moved:
        v.co = co
    bm.to_mesh(me)
    bm.free()
    return new_object_like(body, name, me)


def add_collar(shirt):
    """Rolled rib collar: the neckline edge goes up the neck, out, and folds down."""
    me = shirt.data
    bm = bmesh.new()
    bm.from_mesh(me)
    edges = [e for e in bm.edges if e.is_boundary and all(v.co.z > 1.40 and abs(v.co.x) < 0.16 for v in e.verts)]
    if not edges:
        bm.free()
        fail("shirt has no neckline edge")
    ring = sorted({v.index: v for e in edges for v in e.verts}.items())  # stable order
    ring = [v for _, v in ring]
    cx = sum(v.co.x for v in ring) / len(ring)
    cy = sum(v.co.y for v in ring) / len(ring)
    steps = ((0.0, 0.016, -0.002), (0.0, 0.0035, 0.0055), (0.0, -0.011, 0.003))  # (unused, up, out)
    collar_faces = []
    cur = edges
    for _, up, out in steps:
        ret = bmesh.ops.extrude_edge_only(bm, edges=cur)
        verts = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
        for v in verts:
            r = np.array([v.co.x - cx, v.co.y - cy])
            r /= max(np.linalg.norm(r), 1e-6)
            v.co.x += r[0] * out
            v.co.y += r[1] * out
            v.co.z += up
        cur = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMEdge) and all(v in verts for v in g.verts)]
        collar_faces += [g.index for g in ret["geom"] if isinstance(g, bmesh.types.BMFace)]
    for f in bm.faces:
        f.smooth = True
    n_collar = len(collar_faces)
    bm.to_mesh(me)
    bm.free()
    return n_collar


def sole_lip(boots):
    """Push the bottom rim of the boot out a little so the sole reads as a separate slab."""
    me = boots.data
    co = get_co(me)
    nrm = np.array([v.normal for v in me.vertices])
    lip = core.smoothstep(core.SOLE_Z + 0.006, core.SOLE_Z - 0.004, co[:, 2])
    h = nrm[:, :2]
    h /= np.maximum(np.linalg.norm(h, axis=1, keepdims=True), 1e-6)
    co[:, :2] += h * (0.003 * lip)[:, None]
    set_co(me, co)


def build_hair(body, faces):
    """Short haircut: scalp shell, thick on top with a little quiff at the front,
    feathered to a shaped hairline (sideburns, clear of the ears), small tufts."""
    def off(p, n):
        x, y, z = p
        above = z - core.hairline_z(x, y)
        front = 1.0 - float(core.smoothstep(25.0, 70.0, core.head_angle(x, y)))
        quiff = 0.007 * front * float(core.smoothstep(1.765, 1.80, z))
        tuft = 0.0015 * math.sin(x * 150.0) * math.sin(y * 130.0 + z * 90.0) * float(core.smoothstep(0.0, 0.03, above))
        return 0.0012 + 0.0105 * float(core.smoothstep(0.0, 0.04, above)) + quiff + tuft
    return cut_shell(body, "Hair", faces, off, core.cut_fields("hair"), smooth=3)


def delete_faces(obj, mask):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if mask[f.index]], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()


# ------------------------------------------------------------------ 3. UVs, materials
def only_uv(me, name="UVMap"):
    while len(me.uv_layers) > 1:
        me.uv_layers.remove(me.uv_layers[-1])
    if not me.uv_layers:
        me.uv_layers.new(name=name)
    layer = me.uv_layers[0]
    layer.name = name
    layer.active = True
    layer.active_render = True  # the glTF exporter writes the render UV map as TEXCOORD_0
    return layer


def shirt_uvs(shirt, rest_co, n_collar):
    """Front/back planar panels + sleeves + collar strip (layout in footballer_core)."""
    me = shirt.data
    uv = only_uv(me)
    arm_w = vertex_bone_weight(shirt, is_arm_bone)
    first_collar = len(me.polygons) - n_collar
    for p in me.polygons:
        vs = list(p.vertices)
        loops = list(p.loop_indices)
        if p.index >= first_collar:  # collar strip
            for li, vi in zip(loops, vs):
                c = me.vertices[vi].co
                a = math.atan2(c.x, -(c.y - 0.02)) / (2 * math.pi) + 0.5
                uv.data[li].uv = (a, 0.215 + 0.02 * min(max((c.z - 1.44) / 0.1, 0), 1))
            continue
        if arm_w[vs].mean() > 0.5:  # sleeve: planar on the arm, left sleeve u<0.5
            side = 0.0 if p.center.x > 0 else 0.5
            for li, vi in zip(loops, vs):
                c = me.vertices[vi].co
                u = side + 0.02 + 0.46 * min(max((c.z - 1.33) / 0.22, 0), 1)
                v = 0.01 + 0.18 * min(max((abs(c.x) - 0.15) / 0.25, 0), 1)
                uv.data[li].uv = (u, v)
            continue
        back = p.normal.y > 0  # the character faces -Y
        for li, vi in zip(loops, vs):
            uv.data[li].uv = core.shirt_panel_uv(rest_co[vi], back)


def spherical_uvs(obj, centre, z0, z1):
    me = obj.data
    uv = only_uv(me)
    for p in me.polygons:
        us = []
        for li, vi in zip(p.loop_indices, p.vertices):
            c = me.vertices[vi].co
            us.append((math.atan2(c.x - centre[0], -(c.y - centre[1])) / (2 * math.pi) + 0.5,
                       (c.z - z0) / (z1 - z0)))
        span = max(u for u, _ in us) - min(u for u, _ in us)
        for li, (u, v) in zip(p.loop_indices, us):
            uv.data[li].uv = (u + 1.0 if span > 0.5 and u < 0.5 else u, v)


def palette_uvs(obj, pick):
    """UV every face corner onto the centre of a palette texel chosen by pick(face, vert co)."""
    me = obj.data
    uv = only_uv(me)
    for p in me.polygons:
        for li, vi in zip(p.loop_indices, p.vertices):
            uv.data[li].uv = pick(p, me.vertices[vi].co)


def make_image(name, rgb):
    """rgb: (h, w, 3) float array in 0-1, row 0 at the bottom (Blender convention)."""
    h, w, _ = rgb.shape
    img = bpy.data.images.new(name, w, h, alpha=False)
    px = np.ones((h, w, 4), dtype=np.float32)
    px[..., :3] = rgb
    img.pixels.foreach_set(px.reshape(-1))
    img.file_format = "PNG"
    img.pack()
    return img


def hair_texture():
    rng = np.random.default_rng(7)
    u = np.linspace(0, 1, 128, endpoint=False)
    streak = np.zeros(128)
    for k in range(1, 40):
        streak += rng.normal() / k ** 0.6 * np.sin(2 * math.pi * (k * 3) * u + rng.uniform(0, 6.3))
    streak = 0.82 + 0.18 * streak / np.abs(streak).max()
    v = np.linspace(0, 1, 128)[:, None]
    val = streak[None, :] * (0.9 + 0.1 * v)
    return np.repeat(val[..., None], 3, axis=2)


def material(name, image=None, closest=False, double_sided=True, extras=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    col, rough = COLORS[name]
    bsdf.inputs["Base Color"].default_value = (*col, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    m.use_backface_culling = not double_sided
    if image is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        tex.interpolation = "Closest" if closest else "Linear"
        if all(c >= 0.999 for c in col):  # plain texture
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        else:  # texture x colour: exported as baseColorTexture * baseColorFactor
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs[7].default_value = (*col, 1.0)
            nt.links.new(tex.outputs["Color"], mix.inputs[6])
            nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    for k, v in (extras or {}).items():
        m[k] = v
    return m


def set_material(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)


# ------------------------------------------------------------------ build
def build(args, work):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    xbot_glb = decode_xbot(args.xbot, work)
    xobjs = import_glb(xbot_glb)
    xarm = next(o for o in xobjs if o.type == "ARMATURE")
    xarm.data.pose_position = "REST"
    hips_z = float((xarm.matrix_world @ xarm.data.bones["mixamorig:Hips"].head_local).z)
    for o in xobjs:
        if o.type == "MESH":
            bpy.data.objects.remove(o)

    qobjs = import_glb(fetch_base(args.base, args.cache))
    qarm = next(o for o in qobjs if o.type == "ARMATURE")
    qarm.data.pose_position = "REST"
    by_name = {o.name.split(".")[0]: o for o in qobjs if o.type == "MESH"}
    body, eyes, brows = by_name["SuperHero_Male"], by_name["Eyes"], by_name["Eyebrows"]
    for o, n in ((body, "Body"), (eyes, "Eyes"), (brows, "Brows")):
        o.name = n
        flipped = fix_winding(o)
        log(f"{n}: {len(o.data.vertices)} verts, winding flipped: {flipped}")
    fit_to_skeleton([body, eyes, brows], qarm, xarm)
    bpy.data.objects.remove(qarm)

    faces, hidden = classify_faces(body)
    shell = {}
    for piece, fn, smooth in (("shirt", core.shirt_offset, 10), ("shorts", core.shorts_offset, 6),
                              ("socks", core.sock_offset, 2), ("boots", core.boot_offset, 0)):
        shell[piece] = cut_shell(body, piece.capitalize(), faces[piece], fn, core.cut_fields(piece), smooth)
    shirt, shorts, socks, boots = (shell[k] for k in ("shirt", "shorts", "socks", "boots"))
    shirt_rest = get_co(shirt.data)  # panel UVs use the shell's own rest positions
    n_collar = add_collar(shirt)
    sole_lip(boots)
    hair = build_hair(body, faces["hair"])
    delete_faces(body, hidden)

    # UVs, textures, materials
    shirt_uvs(shirt, shirt_rest, n_collar)
    head_c = joints(xarm)["Head"]
    spherical_uvs(hair, head_c, 1.55, 1.85)
    for o in (body, shorts, socks, brows):
        only_uv(o.data)
    palette_uvs(boots, lambda p, c: (0.75, 0.5) if c.z < core.SOLE_Z else (0.25, 0.5))
    eye_c = {s: np.array([v.co for v in eyes.data.vertices if (v.co.x > 0) == (s > 0)]).mean(0) for s in (1, -1)}

    def eye_pick(p, c):
        e = eye_c[1 if p.center.x > 0 else -1]
        d = np.array(c) - e
        a = -d[1] / max(np.linalg.norm(d), 1e-6)  # how far round to the front (-Y)
        return ((0.833 if a > 0.95 else 0.5 if a > 0.82 else 0.167), 0.5)
    palette_uvs(eyes, eye_pick)

    boots_img = make_image("T_Footballer_Boots", np.array([[[0.02, 0.02, 0.022], [0.92, 0.92, 0.9]]]))
    eyes_img = make_image("T_Footballer_Eyes", np.array([[[0.93, 0.92, 0.9], [0.24, 0.14, 0.07], [0.01, 0.01, 0.01]]]))
    hair_img = make_image("T_Footballer_Hair", hair_texture())
    rect = core.back_rect_gltf()
    mats = {
        "Shirt": material("Shirt", extras={"backNumberRect": list(rect)}),
        "Shorts": material("Shorts"), "Socks": material("Socks"),
        "Boots": material("Boots", boots_img, closest=True, double_sided=False),
        "Skin": material("Skin", double_sided=False),
        "Hair": material("Hair", hair_img),
        "Eyes": material("Eyes", eyes_img, closest=True, double_sided=False),
    }
    for o, m in ((body, "Skin"), (shirt, "Shirt"), (shorts, "Shorts"), (socks, "Socks"),
                 (boots, "Boots"), (hair, "Hair"), (brows, "Hair"), (eyes, "Eyes")):
        set_material(o, mats[m])
    meshes = [body, eyes, brows, hair, shirt, shorts, socks, boots]
    for o in meshes:
        o.data.name = o.name
        canonical_order(o.data)
    return xarm, meshes, hips_z, rect


def canonical_order(me):
    """Sort vertices and faces by position: bmesh extrusion order depends on memory
    addresses, and the exporter writes element order as is; this makes the file
    byte-for-byte reproducible."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.index_update()
    vkey = {v.index: (round(v.co.z, 6), round(v.co.y, 6), round(v.co.x, 6)) for v in bm.verts}
    vrank = {i: r for r, i in enumerate(sorted(vkey, key=lambda i: (vkey[i], i)))}
    bm.verts.sort(key=lambda v: vrank[v.index])  # bmesh wants numeric keys: sort by rank
    bm.verts.index_update()
    bm.faces.index_update()
    fkey = {f.index: (sorted(v.index for v in f.verts), f.index) for f in bm.faces}
    frank = {i: r for r, i in enumerate(sorted(fkey, key=lambda i: fkey[i]))}
    bm.faces.sort(key=lambda f: frank[f.index])
    bm.to_mesh(me)
    bm.free()


def tri_count(o):
    o.data.calc_loop_triangles()
    return len(o.data.loop_triangles)


def export(xarm, meshes, path):
    """Meshes + skin + rest-pose armature only; the clips are grafted in afterwards."""
    xarm.data.pose_position = "REST"
    bpy.ops.object.select_all(action="DESELECT")
    for o in [xarm] + meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = xarm
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, export_yup=True,
        export_apply=False, export_skins=True, export_animations=False,
        export_extras=True, export_texcoords=True,
        export_normals=True, export_tangents=False, export_materials="EXPORT",
        export_image_format="AUTO", export_morph=False)


def assemble(new_glb, xbot_glb):
    """Graft the X Bot's clips (byte for byte) and joint transforms into the export.
    The extra mocap clips (agree, headShake, ...) are dropped if the JSON would pass 5 MB."""
    src = open(xbot_glb, "rb").read()
    raw = core.graft_rig_and_clips(open(new_glb, "rb").read(), src)
    if len(raw) * 4 / 3 > 4_900_000:
        sj, sb = core.read_glb(src)
        sj["animations"] = [a for a in sj["animations"] if a.get("name") in KEEP_CLIPS]
        raw = core.graft_rig_and_clips(open(new_glb, "rb").read(), core.write_glb(sj, sb))
    with open(new_glb, "wb") as f:
        f.write(raw)
    return raw


# ------------------------------------------------------------------ preview
def mid_stride_frame(arm, action):
    arm.animation_data.action = action
    best, frame = -1.0, int(action.frame_range[0])
    sc = bpy.context.scene
    for f in range(int(action.frame_range[0]), int(action.frame_range[1]) + 1):
        sc.frame_set(f)
        lf = arm.matrix_world @ arm.pose.bones["mixamorig:LeftFoot"].head
        rf = arm.matrix_world @ arm.pose.bones["mixamorig:RightFoot"].head
        if abs(lf.y - rf.y) > best:
            best, frame = abs(lf.y - rf.y), f
    return frame, best


def render_preview(glb, png, samples):
    from PIL import Image  # pillow ships with the bpy venv used here
    bpy.ops.wm.read_factory_settings(use_empty=True)
    objs = import_glb(glb)
    arm = next(o for o in objs if o.type == "ARMATURE")
    if arm.animation_data is None:
        arm.animation_data_create()
    for t in list(arm.animation_data.nla_tracks):
        arm.animation_data.nla_tracks.remove(t)
    frame, gap = mid_stride_frame(arm, bpy.data.actions["run"])
    sc = bpy.context.scene
    sc.frame_set(frame)
    log(f"preview: run frame {frame}, feet {gap:.2f} m apart")
    hips = arm.matrix_world @ arm.pose.bones["mixamorig:Hips"].head
    for o in objs:  # keep the runner on the spot (the game strips root motion too)
        if o.type == "ARMATURE":
            o.location.x -= hips.x
            o.location.y -= hips.y
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.view_settings.view_transform = "AgX"
    sc.render.resolution_x, sc.render.resolution_y = 640, 720
    world = bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.55, 0.65, 0.8, 1)
    bg.inputs[1].default_value = 0.6
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 4.0
    sun.data.angle = math.radians(8)
    sun.rotation_euler = (math.radians(50), 0, math.radians(-35))
    sc.collection.objects.link(sun)
    bpy.ops.mesh.primitive_plane_add(size=30)
    ground = bpy.context.active_object
    gm = bpy.data.materials.new("grass")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.07, 0.2, 0.05, 1)
    gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.95
    ground.data.materials.append(gm)
    for m in bpy.data.materials:  # glTF import keeps names: recolour like the game does
        if m.name in COLORS and m.node_tree and "Principled BSDF" in m.node_tree.nodes and m.name not in ("Boots", "Eyes"):
            b = m.node_tree.nodes["Principled BSDF"]
            if not b.inputs["Base Color"].is_linked:
                b.inputs["Base Color"].default_value = (*COLORS[m.name][0], 1)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.lens = 60
    target = mathutils.Vector((0, 0, 0.93))
    halves = []
    for i, (az, el) in enumerate(((0.0, 6.0), (-40.0, 6.0))):  # front, 3/4 front-left
        d = 4.3
        a, e = math.radians(az), math.radians(el)
        cam.location = target + mathutils.Vector((d * math.sin(a) * math.cos(e) * -1, -d * math.cos(a) * math.cos(e), d * math.sin(e)))
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        out = png + f".{i}.png"
        sc.render.filepath = out
        bpy.ops.render.render(write_still=True)
        halves.append(out)
    canvas = Image.new("RGB", (1280, 720))
    for i, h in enumerate(halves):
        canvas.paste(Image.open(h).convert("RGB"), (640 * i, 0))
        os.remove(h)
    canvas.paste((235, 235, 235), (639, 0, 641, 720))  # divider between the two views
    os.makedirs(os.path.dirname(png) or ".", exist_ok=True)
    canvas.save(png)
    return frame


# ------------------------------------------------------------------ main
def main():
    args = parse_args()
    work = tempfile.mkdtemp(prefix="footballer-")
    xarm, meshes, hips_z, rect = build(args, work)
    xbot_glb = decode_xbot(args.xbot, work)
    tris = {o.name: tri_count(o) for o in meshes}
    total = sum(tris.values())
    log("triangles", tris, "total", total)
    if total > TRI_BUDGET:
        fail(f"{total} triangles > budget {TRI_BUDGET}")
    glb = args.glb or os.path.join(work, "footballer.glb")
    export(xarm, meshes, glb)
    raw = assemble(glb, xbot_glb)
    payload = json.dumps({"format": "glb-base64", "data": base64.b64encode(raw).decode("ascii")})
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w") as f:
        f.write(payload)
    report = {
        "out": os.path.abspath(args.out), "json_bytes": len(payload), "glb_bytes": len(raw),
        "triangles": tris, "triangles_total": total, "hips_rest_z": round(hips_z, 4),
        "bones": [b.name for b in xarm.data.bones], "clips": [a.get("name") for a in core.read_glb(raw)[0]["animations"]],
        "materials": sorted({m.name for o in meshes for m in o.data.materials}),
        "shirt_back_number_rect_gltf_uv": rect, "base_mesh": BASE_LICENSE, "base_url": BASE_URL,
    }
    if args.preview:
        report["preview"] = os.path.abspath(args.preview)
        report["preview_run_frame"] = render_preview(glb, args.preview, args.samples)
    rpath = args.report or os.path.join(work, "footballer_report.json")
    with open(rpath, "w") as f:
        json.dump(report, f, indent=1)
    log("wrote", args.out, f"{len(payload) / 1e6:.2f} MB JSON,", total, "tris; report", rpath)


if __name__ == "__main__":
    main()
