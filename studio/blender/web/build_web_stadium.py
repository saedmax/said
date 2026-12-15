"""Build the web stadium for football-web (three.js) and export it as base64 GLB in JSON.

Run headless (pip bpy 4.4 in a python3.11 venv, or a Blender 4.4 install):
    python build_web_stadium.py OUT_JSON [--preview PNG] [--blend FILE] [--glb FILE] [--samples N]
    blender -b --factory-startup -P build_web_stadium.py -- OUT_JSON [--preview PNG]

OUT_JSON gets {"format": "glb-base64", "data": "<base64 GLB>"} like assets/player.json.
Options: --report FILE (tri counts, mesh names), --glb FILE (keep the raw GLB),
--tex DIR (texture output dir), --blend FILE, --preview PNG [--samples N] [--cam x,y,z]
(Cycles CPU render; the pip bpy wheel has no EGL for Eevee/Workbench).

Coordinates. Blender works Z-up; the glTF exporter turns Blender (x, y, z) into
glTF/three (x, z, -y). The game maps game (x, y, z-up) to three (x, z, y), so
game y = -Blender y. Here everything is modelled in Blender space:
  - pitch centre at the origin, goals at x = +/-16, touch lines at y = +/-10
  - the TV camera (three (0, 12, 19)) sits at Blender (0, -19, 12), so the
    camera-side long stand (Blender -Y) is left out.
All sizes come from football-web/src/consts.js (PITCH, GOAL) so physics lines up.

Named nodes the game relies on: Pitch, Boards, NetPlusX, NetMinusX,
GoalPlusX, GoalMinusX, material Lamp (emissive floodlight faces).
"""
import base64
import json
import math
import random
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import web_stadium_textures as T  # noqa: E402

# ---------------------------------------------------------------- layout (consts.js)
HALF_X, HALF_Y = 16.0, 10.0        # goal lines / touch lines
BOARD_X, BOARD_Y = 18.0, 11.5      # inner face of the ad boards
BOARD_H, BOARD_T = 0.9, 0.16
GOAL_HALF_W, GOAL_H = 1.6, 1.6     # inner face of posts / underside of bar
POST_R, GOAL_DEPTH = 0.06, 1.3
POST_C = GOAL_HALF_W + POST_R      # post centre |y| = 1.66
BAR_C = GOAL_H + POST_R            # crossbar centre z = 1.66
TURF_LEN, TURF_WID = T.TURF_LEN, T.TURF_WID

# stands (local frame: x along the stand, +y away from the pitch, z up)
WALL_T, WALL_H = 0.25, 1.35
TREAD, RISE_LO, RISE_UP = 0.8, 0.38, 0.55
SEAT_PITCH = 0.48
BLOCK_LEN, AISLE = 7.2, 1.0
FASCIA_H = 2.4
ROOF_CLEAR = 2.6                    # back wall above the last upper row
TRUSS_STEP = 6.0
STANDS = (  # name, front distance from the centre line, length, lower rows, upper rows, seat material, angle
    ("Stand_Far", BOARD_Y + BOARD_T + 2.0, 46.0, 12, 10, "M_SeatBlue", 0.0),
    ("Stand_EndPlusX", BOARD_X + BOARD_T + 2.2, 28.0, 9, 7, "M_SeatRed", -90.0),
    ("Stand_EndMinusX", BOARD_X + BOARD_T + 2.2, 28.0, 9, 7, "M_SeatRed", 90.0),
)
MASTS = ((28.0, 24.0), (-28.0, 24.0), (28.0, -24.0), (-28.0, -24.0))
MAST_H = 32.0
TV_CAMERA = (0.0, -19.0, 12.0)      # three (0, 12, 19)

TEXTURES = {
    "M_Pitch": "T_Pitch.jpg", "M_Ads": "T_Ads.jpg", "M_Concrete": "T_Concrete.jpg",
    "M_Crowd": "T_Crowd.png", "M_Net": "T_Net.png",
}


# ---------------------------------------------------------------- mesh builder
class MB:
    """Indexed vertices, faces with per-corner UVs, material and smooth flag.

    Points are given in a local frame; `self.m` (a 4x4 Matrix) places them.
    Auto UVs are planar projections of the *local* points scaled by `tile` metres.
    """

    def __init__(self, name):
        self.name = name
        self.m = Matrix.Identity(4)
        self.verts, self.faces, self.uvs, self.mats, self.smooth = [], [], [], [], []
        self.mat_names = []

    def v(self, p):
        self.verts.append(tuple(self.m @ Vector(p)))
        return len(self.verts) - 1

    def face(self, idx, uvs, mat, smooth=False):
        if mat not in self.mat_names:
            self.mat_names.append(mat)
        self.faces.append(tuple(idx))
        self.uvs.append(list(uvs))
        self.mats.append(self.mat_names.index(mat))
        self.smooth.append(smooth)

    def poly(self, pts, mat, uvs=None, tile=1.0, smooth=False):
        if uvs is None:
            uvs = planar_uv(pts, tile)
        self.face([self.v(p) for p in pts], uvs, mat, smooth)

    def box(self, mn, mx, mat, tile=1.0, skip=()):
        x0, y0, z0 = mn
        x1, y1, z1 = mx
        p = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        sides = {"-z": (0, 3, 2, 1), "+z": (4, 5, 6, 7), "-y": (0, 1, 5, 4),
                 "+y": (2, 3, 7, 6), "-x": (3, 0, 4, 7), "+x": (1, 2, 6, 5)}
        for k, f in sides.items():
            if k not in skip:
                self.poly([p[i] for i in f], mat, tile=tile)

    def tube(self, a, b, r, mat, sides=8, caps=True, smooth=True, r2=None):
        """Cylinder (or cone with r2) from a to b, shared ring verts for smooth shading."""
        a, b = Vector(a), Vector(b)
        axis = (b - a).normalized()
        tmp = Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((1, 0, 0))
        u = axis.cross(tmp).normalized()
        w = axis.cross(u)
        r2 = r if r2 is None else r2
        ring = [(math.cos(2 * math.pi * i / sides), math.sin(2 * math.pi * i / sides)) for i in range(sides + 1)]
        ia = [self.v(a + (u * c + w * s) * r) for c, s in ring]
        ib = [self.v(b + (u * c + w * s) * r2) for c, s in ring]
        length = (b - a).length
        for i in range(sides):
            self.face((ia[i], ia[i + 1], ib[i + 1], ib[i]),
                      [(i / sides, 0), ((i + 1) / sides, 0), ((i + 1) / sides, length), (i / sides, length)],
                      mat, smooth)
        if caps:
            uv0 = [(0.5, 0.5)] * sides
            self.face([self.v(a + (u * c + w * s) * r) for c, s in reversed(ring[:sides])], uv0, mat)
            self.face([self.v(b + (u * c + w * s) * r2) for c, s in ring[:sides]], uv0, mat)

    def sphere(self, c, r, mat, seg=12, rings=6):
        c = Vector(c)
        grid = [[self.v(c + Vector((math.sin(math.pi * j / rings) * math.cos(2 * math.pi * i / seg),
                                    math.sin(math.pi * j / rings) * math.sin(2 * math.pi * i / seg),
                                    math.cos(math.pi * j / rings))) * r)
                 for i in range(seg + 1)] for j in range(rings + 1)]
        for j in range(rings):
            for i in range(seg):
                self.face((grid[j][i], grid[j + 1][i], grid[j + 1][i + 1], grid[j][i + 1]),
                          [(0.5, 0.5)] * 4, mat, True)

    def beam(self, a, b, s, mat):
        """Square steel member of side s from a to b (4 sides, no caps)."""
        self.tube(a, b, s * 0.7071, mat, sides=4, caps=False, smooth=False)

    def build(self, collection, origin=(0, 0, 0)):
        o = Vector(origin)
        me = bpy.data.meshes.new(self.name)
        me.from_pydata([tuple(Vector(p) - o) for p in self.verts], [], self.faces)
        uvl = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for k, li in enumerate(poly.loop_indices):
                uvl.data[li].uv = self.uvs[poly.index][k]
            poly.material_index = self.mats[poly.index]
            poly.use_smooth = self.smooth[poly.index]
        for name in self.mat_names:
            me.materials.append(bpy.data.materials[name])
        me.validate(clean_customdata=False)
        ob = bpy.data.objects.new(self.name, me)
        ob.location = o
        collection.objects.link(ob)
        return ob


def planar_uv(pts, tile):
    """Project onto the plane most facing the polygon normal, in tile units."""
    p = [Vector(q) for q in pts]
    n = Vector((0, 0, 0))
    for i in range(len(p)):
        n += p[i].cross(p[(i + 1) % len(p)])
    ax = max(range(3), key=lambda i: abs(n[i]))
    a, b = [(1, 2), (0, 2), (0, 1)][ax]
    return [(q[a] / tile, q[b] / tile) for q in p]


# ---------------------------------------------------------------- materials
def material(name, color=(0.8, 0.8, 0.8), rough=0.8, metal=0.0, image=None, alpha=False,
             emission=None, strength=1.0, emit_from_image=False, double=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if image:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = image
        nt.links.new(tn.outputs["Color"], bsdf.inputs["Base Color"])
        if alpha:
            # Round -> glTF alphaMode MASK (cutoff 0.5) with the 4.x exporter
            rnd = nt.nodes.new("ShaderNodeMath")
            rnd.operation = "ROUND"
            nt.links.new(tn.outputs["Alpha"], rnd.inputs[0])
            nt.links.new(rnd.outputs[0], bsdf.inputs["Alpha"])
        if emit_from_image:
            nt.links.new(tn.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = strength
    if alpha:
        m.surface_render_method = "DITHERED"
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1)
        bsdf.inputs["Emission Strength"].default_value = strength
    m.use_backface_culling = not double
    return m


def make_materials(tex_dir):
    img = {}
    for mat, fn in TEXTURES.items():
        im = bpy.data.images.load(str(tex_dir / fn))
        im.name = fn.rsplit(".", 1)[0]
        if fn.endswith(".png"):
            im.alpha_mode = "STRAIGHT"
        img[mat] = im
    material("M_Pitch", rough=0.95, image=img["M_Pitch"])
    material("M_Ads", rough=0.45, image=img["M_Ads"], emit_from_image=True, strength=1.2)
    material("M_BoardBack", (0.02, 0.03, 0.08), rough=0.6)
    material("M_Concrete", rough=0.95, image=img["M_Concrete"])
    material("M_StandWall", (0.03, 0.06, 0.2), rough=0.6)
    material("M_SeatBlue", (0.04, 0.16, 0.6), rough=0.45)
    material("M_SeatRed", (0.6, 0.04, 0.05), rough=0.45)
    material("M_Crowd", rough=1.0, image=img["M_Crowd"], alpha=True)
    material("M_Steel", (0.72, 0.74, 0.78), rough=0.35, metal=0.7)
    material("M_RoofTop", (0.18, 0.2, 0.23), rough=0.6, metal=0.3)
    material("M_RoofUnder", (0.55, 0.57, 0.6), rough=0.7, metal=0.2)
    material("M_GoalWhite", (0.95, 0.95, 0.95), rough=0.25, metal=0.1)
    material("M_Net", rough=1.0, image=img["M_Net"], alpha=True, double=True)
    material("Lamp", (1.0, 0.98, 0.92), rough=0.3, emission=(1.0, 0.97, 0.9), strength=8.0)
    material("M_Flag", (1.0, 0.75, 0.05), rough=0.8, double=True)
    material("M_Dark", (0.04, 0.045, 0.05), rough=0.6, metal=0.3)
    material("M_Ground", (0.05, 0.055, 0.06), rough=0.95)
    material("M_Grass", (0.03, 0.09, 0.03), rough=1.0)
    material("M_Plexi", (0.12, 0.2, 0.3), rough=0.1, metal=0.2)


# ---------------------------------------------------------------- pitch, ground
def build_pitch(col):
    mb = MB("Pitch")
    hx, hy, nx, ny = TURF_LEN / 2, TURF_WID / 2, 12, 6
    grid = [[mb.v((-hx + TURF_LEN * i / nx, -hy + TURF_WID * j / ny, 0)) for i in range(nx + 1)] for j in range(ny + 1)]
    for j in range(ny):
        for i in range(nx):
            mb.face((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]),
                    [(i / nx, j / ny), ((i + 1) / nx, j / ny), ((i + 1) / nx, (j + 1) / ny), (i / nx, (j + 1) / ny)],
                    "M_Pitch")
    return mb.build(col)


def build_ground(col):
    mb = MB("Ground")
    # concrete concourse ring between the turf and the stands, dark grass outside
    ox, oy = 45.0, 40.0
    ix, iy = TURF_LEN / 2, TURF_WID / 2
    z = -0.01
    for a, b in (((-ox, -oy), (ox, -iy)), ((-ox, iy), (ox, oy)), ((-ox, -iy), (-ix, iy)), ((ix, -iy), (ox, iy))):
        mb.poly([(a[0], a[1], z), (b[0], a[1], z), (b[0], b[1], z), (a[0], b[1], z)], "M_Ground", tile=2.0)
    gx, gy = 140.0, 120.0
    for a, b in (((-gx, -gy), (gx, -oy)), ((-gx, oy), (gx, gy)), ((-gx, -oy), (-ox, oy)), ((ox, -oy), (gx, oy))):
        mb.poly([(a[0], a[1], z - 0.01), (b[0], a[1], z - 0.01), (b[0], b[1], z - 0.01), (a[0], b[1], z - 0.01)],
                "M_Grass", tile=4.0)
    return mb.build(col)


# ---------------------------------------------------------------- ad boards
def build_boards(col):
    mb = MB("Boards")
    h, t = BOARD_H, BOARD_T
    period = T.AD_CELL_M * T.ADS_PER_STRIP
    # (start, end, inward normal): inner face corners in reading order (left -> right seen from the pitch)
    runs = [
        ((-BOARD_X - t, BOARD_Y), (BOARD_X + t, BOARD_Y), (0, -1)),    # far side
        ((BOARD_X + t, -BOARD_Y), (-BOARD_X - t, -BOARD_Y), (0, 1)),   # camera side
        ((BOARD_X, BOARD_Y), (BOARD_X, -BOARD_Y), (-1, 0)),            # +X end
        ((-BOARD_X, -BOARD_Y), (-BOARD_X, BOARD_Y), (1, 0)),           # -X end
    ]
    for k, (a, b, n) in enumerate(runs):
        a, b, n = Vector((*a, 0)), Vector((*b, 0)), Vector((*n, 0))
        off = -n * t
        length = (b - a).length
        u0 = k * 0.37  # different ad phase per side
        u1 = u0 + length / period
        up = Vector((0, 0, h))
        # LED face toward the pitch; CCW seen from the pitch
        mb.poly([a, b, b + up, a + up], "M_Ads", uvs=[(u0, 0), (u1, 0), (u1, 1), (u0, 1)])
        mb.poly([b + off, a + off, a + off + up, b + off + up], "M_BoardBack", tile=1.0)
        mb.poly([a + up, b + up, b + off + up, a + off + up], "M_BoardBack", tile=1.0)
        mb.poly([a + off, a, a + up, a + off + up], "M_BoardBack")
        mb.poly([b, b + off, b + off + up, b + up], "M_BoardBack")
        # little support struts behind every 3.6 m
        steps = int(length // T.AD_CELL_M)
        d = (b - a).normalized()
        for i in range(1, steps + 1):
            p = a + d * (i * length / (steps + 1)) + off
            mb.beam(p + Vector((0, 0, h * 0.85)), p - n * 0.45 + Vector((0, 0, 0.0)), 0.04, "M_Dark")
    ob = mb.build(col)
    bev = ob.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.012
    bev.segments = 1
    bev.limit_method = "ANGLE"
    bev.harden_normals = True
    return ob


# ---------------------------------------------------------------- goals and nets
def build_goal(col, side):
    """Frame with smooth round posts, rounded corner joints and a back frame. Origin on the goal line."""
    name = "GoalPlusX" if side > 0 else "GoalMinusX"
    mb = MB(name)
    gx = side * HALF_X
    mb.m = Matrix.Translation((gx, 0, 0)) @ Matrix.Rotation(0 if side > 0 else math.pi, 4, "Z")
    w, r = "M_GoalWhite", POST_R
    for s in (-1, 1):
        y = s * POST_C
        mb.tube((0, y, 0), (0, y, BAR_C), r, w, sides=24, caps=False)
        mb.sphere((0, y, BAR_C), r, w, seg=24, rings=10)                # rounded corner
        mb.tube((0, y, -0.02), (0, y, 0.05), r * 1.35, w, sides=24)     # ground sleeve (bevelled collar)
        # back frame: thin tubes
        mb.tube((0.05, y, BAR_C), (GOAL_DEPTH, y, BAR_C), 0.022, w, sides=8, caps=False)
        mb.tube((GOAL_DEPTH, y, 0.02), (GOAL_DEPTH, y, BAR_C), 0.022, w, sides=8, caps=False)
        mb.tube((0.05, y, 0.022), (GOAL_DEPTH, y, 0.022), 0.022, w, sides=8, caps=False)
        mb.sphere((GOAL_DEPTH, y, BAR_C), 0.022, w, seg=8, rings=4)
        # diagonal stay
        mb.tube((0.04, y, BAR_C - 0.1), (GOAL_DEPTH * 0.6, y, 0.022), 0.018, w, sides=8, caps=False)
    for k in range(4):  # crossbar in 4 pieces (extra rings help vertex lighting)
        ya, yb = -POST_C + 2 * POST_C * k / 4, -POST_C + 2 * POST_C * (k + 1) / 4
        mb.tube((0, ya, BAR_C), (0, yb, BAR_C), r, w, sides=24, caps=False)
    mb.tube((GOAL_DEPTH, -POST_C, BAR_C), (GOAL_DEPTH, POST_C, BAR_C), 0.022, w, sides=8, caps=False)
    mb.tube((GOAL_DEPTH, -POST_C, 0.022), (GOAL_DEPTH, POST_C, 0.022), 0.022, w, sides=8, caps=False)
    return mb.build(col, origin=(gx, 0, 0))


def build_net(col, side):
    """Box net matching ball.js: back at depth 1.3, sides at |y| = 1.66, roof at z = 1.66.

    Dense grid (about 11 cm) so the game can ripple the vertices along the normal.
    """
    name = "NetPlusX" if side > 0 else "NetMinusX"
    mb = MB(name)
    gx = side * HALF_X
    mb.m = Matrix.Translation((gx, 0, 0)) @ Matrix.Rotation(0 if side > 0 else math.pi, 4, "Z")
    tile = T.NET_TILE_M
    d, yi, zi = GOAL_DEPTH - 0.02, POST_C - 0.02, BAR_C - 0.02
    x0 = 0.04

    def grid(o, eu, ev, nu, nv):
        o, eu, ev = Vector(o), Vector(eu), Vector(ev)
        idx = [[mb.v(o + eu * (i / nu) + ev * (j / nv)) for i in range(nu + 1)] for j in range(nv + 1)]
        lu, lv = eu.length / tile, ev.length / tile
        for j in range(nv):
            for i in range(nu):
                mb.face((idx[j][i], idx[j][i + 1], idx[j + 1][i + 1], idx[j + 1][i]),
                        [(lu * i / nu, lv * j / nv), (lu * (i + 1) / nu, lv * j / nv),
                         (lu * (i + 1) / nu, lv * (j + 1) / nv), (lu * i / nu, lv * (j + 1) / nv)], "M_Net", True)

    nz, ny, nx = 15, 30, 12
    grid((d, -yi, 0), (0, 2 * yi, 0), (0, 0, zi), ny, nz)          # back, faces the pitch
    grid((x0, -yi, 0), (d - x0, 0, 0), (0, 0, zi), nx, nz)         # side -y
    grid((d, yi, 0), (x0 - d, 0, 0), (0, 0, zi), nx, nz)           # side +y
    grid((x0, -yi, zi), (0, 2 * yi, 0), (d - x0, 0, 0), ny, nx)    # roof, faces down
    return mb.build(col, origin=(gx, 0, 0))


# ---------------------------------------------------------------- stands
def stand_profile(lower, upper):
    """Section of a stand in (y, z): front wall, lower tier, fascia, upper tier, back wall.

    Returns the profile points and the rows as (y_front, z_tread, rise_to_next).
    """
    pts = [(0.0, 0.0), (0.0, WALL_H), (WALL_T, WALL_H)]
    rows = []
    y, z = WALL_T, 0.45
    pts.append((y, z))
    for i in range(lower):
        rows.append((y, z, "lower"))
        y += TREAD
        pts.append((y, z))
        z += RISE_LO
        if i < lower - 1:
            pts.append((y, z))
    z_f = z + FASCIA_H
    fascia = (y, z - RISE_LO, z_f)
    pts += [(y, z_f), (y + 0.3, z_f)]
    y += 0.3
    z = z_f - 1.0
    pts.append((y, z))
    for i in range(upper):
        rows.append((y, z, "upper"))
        y += TREAD
        pts.append((y, z))
        z += RISE_UP
        if i < upper - 1:
            pts.append((y, z))
    z_back = z - RISE_UP + ROOF_CLEAR
    pts += [(y, z_back), (y + 0.4, z_back), (y + 0.4, 0.0)]
    return pts, rows, fascia, (y, z_back)


def build_stand(col, spec, rng):
    name, front, length, lower, upper, seat_mat, angle = spec
    mb = MB(name)
    mb.m = Matrix.Rotation(math.radians(angle), 4, "Z") @ Matrix.Translation((0, front, 0))
    hl = length / 2
    pts, rows, fascia, back = stand_profile(lower, upper)
    # extrude the stepped section along x
    for (y0, z0), (y1, z1) in zip(pts, pts[1:]):
        mat = "M_StandWall" if (y0 == 0.0 and y1 == 0.0) else "M_Concrete"
        mb.poly([(-hl, y0, z0), (hl, y0, z0), (hl, y1, z1), (-hl, y1, z1)], mat, tile=2.0)
    # end caps: one column per horizontal run of the profile
    for (y0, z0), (y1, z1) in zip(pts, pts[1:]):
        if y1 - y0 < 1e-6:
            continue
        zt = max(z0, z1)
        mb.poly([(hl, y0, 0), (hl, y1, 0), (hl, y1, zt), (hl, y0, zt)], "M_Concrete", tile=2.0)
        mb.poly([(-hl, y1, 0), (-hl, y0, 0), (-hl, y0, zt), (-hl, y1, zt)], "M_Concrete", tile=2.0)
    # fascia LED strip in front of the upper tier
    fy, fz0, fz1 = fascia
    zc = (fz0 + RISE_LO + fz1) / 2
    period = T.AD_CELL_M * T.ADS_PER_STRIP
    mb.poly([(-hl, fy - 0.03, zc - 0.35), (hl, fy - 0.03, zc - 0.35), (hl, fy - 0.03, zc + 0.35), (-hl, fy - 0.03, zc + 0.35)],
            "M_Ads", uvs=[(0, 0), (length / period * 1.29, 0), (length / period * 1.29, 1), (0, 1)])
    # seat blocks separated by aisles; seats + one crowd card per block row
    n_blocks = max(1, round(length / (BLOCK_LEN + AISLE)))
    block = (length - (n_blocks + 1) * AISLE) / n_blocks
    seats = 0
    crowd_rows = []
    for (ry, rz, tier) in rows:
        rise = RISE_LO if tier == "lower" else RISE_UP
        for b in range(n_blocks + 1):  # half steps in the aisles
            ax0 = -hl + b * (block + AISLE)
            mb.box((ax0 + 0.05, ry + TREAD / 2, rz), (ax0 + AISLE - 0.05, ry + TREAD, rz + rise / 2), "M_Concrete",
                   tile=2.0, skip=("-z", "+y"))
        for b in range(n_blocks):
            bx0 = -hl + AISLE + b * (block + AISLE)
            n = int(block // SEAT_PITCH)
            for i in range(n):
                sx = bx0 + (i + 0.5) * block / n
                add_seat(mb, sx, ry + 0.12, rz, seat_mat)
                seats += 1
            # crowd card standing over the seats, facing the pitch
            cv = rng.randrange(4)
            v0, v1 = 1 - (cv + 1) / 4, 1 - cv / 4
            u0 = rng.random()
            u1 = u0 + block / T.CROWD_TILE_M[0]
            cy = ry + 0.36
            mb.poly([(bx0, cy, rz), (bx0 + block, cy, rz), (bx0 + block, cy, rz + T.CROWD_TILE_M[1]),
                     (bx0, cy, rz + T.CROWD_TILE_M[1])], "M_Crowd", uvs=[(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
            crowd_rows.append([tuple(mb.m @ Vector((bx0, ry + 0.3, rz))), tuple(mb.m @ Vector((bx0 + block, ry + 0.3, rz)))])
    ob = mb.build(col)
    ob["crowdRows"] = json.dumps([[to_three(a), to_three(b)] for a, b in crowd_rows])
    ob["seats"] = seats
    roof = build_roof(col, name.replace("Stand_", "Roof_"), mb.m, length, back, rows)
    return ob, roof


def to_three(p):
    return [round(p[0], 3), round(p[2], 3), round(-p[1], 3)]


def add_seat(mb, x, y, z, mat):
    """Seat pan + back (4 tris), shared verts along the hinge."""
    hw = 0.2
    pan_z, back_z = z + 0.42, z + 0.82
    yf, yh, yb = y, y + 0.36, y + 0.42
    a = [mb.v(p) for p in ((x - hw, yf, pan_z), (x + hw, yf, pan_z), (x + hw, yh, pan_z + 0.02), (x - hw, yh, pan_z + 0.02),
                           (x + hw, yb, back_z), (x - hw, yb, back_z))]
    mb.face((a[0], a[1], a[2], a[3]), [(0, 0), (1, 0), (1, 1), (0, 1)], mat)
    mb.face((a[3], a[2], a[4], a[5]), [(0, 0), (1, 0), (1, 1), (0, 1)], mat)


def build_roof(col, name, m, length, back, rows):
    """Cantilever roof over a stand: slab, front lamp strip, trusses under it, back columns."""
    mb = MB(name)
    mb.m = m
    yb, zb = back
    hl = length / 2 + 0.5
    y_front = rows[0][0] + 1.5             # reaches out over the front rows
    z_back, z_front = zb + 0.6, zb + 2.4   # rises toward the pitch
    th = 0.35
    # slab (top, underside, front fascia, back, sides)
    tb, tf = (yb + 0.6, z_back), (y_front, z_front)
    mb.poly([(-hl, tf[0], tf[1] + th), (hl, tf[0], tf[1] + th), (hl, tb[0], tb[1] + th), (-hl, tb[0], tb[1] + th)], "M_RoofTop", tile=4.0)
    mb.poly([(-hl, tb[0], tb[1]), (hl, tb[0], tb[1]), (hl, tf[0], tf[1]), (-hl, tf[0], tf[1])], "M_RoofUnder", tile=4.0)
    mb.poly([(-hl, tf[0], tf[1]), (hl, tf[0], tf[1]), (hl, tf[0], tf[1] + th), (-hl, tf[0], tf[1] + th)], "M_Steel")
    mb.poly([(hl, tb[0], tb[1]), (-hl, tb[0], tb[1]), (-hl, tb[0], tb[1] + th), (hl, tb[0], tb[1] + th)], "M_RoofTop")
    for s in (-1, 1):
        q = [(s * hl, tb[0], tb[1]), (s * hl, tf[0], tf[1]), (s * hl, tf[0], tf[1] + th), (s * hl, tb[0], tb[1] + th)]
        mb.poly(q[::-1] if s > 0 else q, "M_RoofTop")
    # lamp strip under the front edge
    zl = tf[1] - 0.12
    mb.poly([(-hl + 0.5, tf[0] + 0.1, zl), (hl - 0.5, tf[0] + 0.1, zl),
             (hl - 0.5, tf[0] + 0.5, zl), (-hl + 0.5, tf[0] + 0.5, zl)][::-1], "Lamp")
    # cantilever trusses: top chord under the slab, bottom chord, zigzag web
    n = max(2, round(length / TRUSS_STEP))
    depth_back = 2.4
    for i in range(n + 1):
        x = -length / 2 + length * i / n
        top0, top1 = Vector((x, tb[0], tb[1] - 0.12)), Vector((x, tf[0] + 0.3, tf[1] - 0.12))
        bot0, bot1 = Vector((x, tb[0], tb[1] - depth_back)), Vector((x, tf[0] + 0.3, tf[1] - 0.5))
        mb.beam(top0, top1, 0.16, "M_Steel")
        mb.beam(bot0, bot1, 0.18, "M_Steel")
        k = 7
        for j in range(k):
            ta = top0.lerp(top1, j / k)
            bb = bot0.lerp(bot1, (j + 0.5) / k)
            tc = top0.lerp(top1, (j + 1) / k)
            mb.beam(ta, bb, 0.08, "M_Steel")
            mb.beam(bb, tc, 0.08, "M_Steel")
        # column at the back of the stand down to the ground
        mb.beam((x, yb + 0.6, 0), (x, yb + 0.6, tb[1] + th), 0.45, "M_Steel")
    # longitudinal front truss along the roof edge
    zt, zl, yy = tf[1] - 0.12, tf[1] - 1.0, tf[0] + 0.3
    mb.beam((-hl, yy, zt), (hl, yy, zt), 0.14, "M_Steel")
    mb.beam((-hl, yy, zl), (hl, yy, zl), 0.14, "M_Steel")
    m_seg = max(4, round(length / 2.0))
    for j in range(m_seg):
        xa = -hl + 2 * hl * j / m_seg
        xb = -hl + 2 * hl * (j + 1) / m_seg
        if j % 2 == 0:
            mb.beam((xa, yy, zt), (xb, yy, zl), 0.06, "M_Steel")
        else:
            mb.beam((xa, yy, zl), (xb, yy, zt), 0.06, "M_Steel")
    return mb.build(col)


# ---------------------------------------------------------------- floodlights
def build_floodlights(col):
    mb = MB("Floodlights")
    for mx, my in MASTS:
        base = Vector((mx, my, 0))
        mb.tube(base, base + Vector((0, 0, MAST_H)), 0.7, "M_Steel", sides=10, r2=0.32, caps=False)
        mb.tube(base, base + Vector((0, 0, 0.6)), 1.1, "M_Concrete", sides=10)  # plinth
        # head frame facing the centre spot, tilted down
        top = base + Vector((0, 0, MAST_H + 1.6))
        aim = (Vector((0, 0, 0)) - top).normalized()
        rot = aim.to_track_quat("-Y", "Z").to_matrix().to_4x4()   # local -Y toward the pitch
        m = Matrix.Translation(top) @ rot
        mb.m = m
        cols, rws, pitch_x, pitch_z = 7, 4, 0.82, 0.82
        wf, hf = cols * pitch_x + 0.5, rws * pitch_z + 0.5
        mb.box((-wf / 2, 0.0, -hf / 2), (wf / 2, 0.35, hf / 2), "M_Dark")          # back panel
        mb.box((-wf / 2 - 0.1, -0.05, -hf / 2 - 0.25), (wf / 2 + 0.1, 0.4, -hf / 2), "M_Steel")  # catwalk
        for rr in range(rws):
            for cc in range(cols):
                cx = (cc - (cols - 1) / 2) * pitch_x
                cz = (rr - (rws - 1) / 2) * pitch_z
                mb.box((cx - 0.34, -0.3, cz - 0.34), (cx + 0.34, 0.0, cz + 0.34), "M_Dark", skip=("+y",))
                ring = [(cx + 0.29 * math.cos(2 * math.pi * k / 10), -0.31, cz + 0.29 * math.sin(2 * math.pi * k / 10))
                        for k in range(10)]
                mb.poly(ring, "Lamp", uvs=[(0.5, 0.5)] * 10)
        mb.m = Matrix.Identity(4)
        # bracket from mast to head
        mb.beam(base + Vector((0, 0, MAST_H - 0.3)), top + aim * 0.3, 0.35, "M_Steel")
    return mb.build(col)


# ---------------------------------------------------------------- flags, dugouts
def build_flags(col):
    poles = MB("CornerPoles")
    flags = []
    for i, (sx, sy) in enumerate(((1, 1), (1, -1), (-1, 1), (-1, -1))):
        p = (sx * HALF_X, sy * HALF_Y, 0)
        poles.tube(p, (p[0], p[1], 1.5), 0.02, "M_GoalWhite", sides=8)
        fb = MB(f"CornerFlag_{'P' if sx > 0 else 'M'}X{'P' if sy > 0 else 'M'}Y")
        top = Vector((p[0], p[1], 1.48))
        nu = 6
        idx = [[fb.v(top + Vector((0.4 * i_ / nu, 0, -0.3 * j))) for i_ in range(nu + 1)] for j in range(2)]
        for k in range(nu):
            fb.face((idx[1][k], idx[1][k + 1], idx[0][k + 1], idx[0][k]),
                    [(k / nu, 0), ((k + 1) / nu, 0), ((k + 1) / nu, 1), (k / nu, 1)], "M_Flag")
        ob = fb.build(col, origin=tuple(top))
        ob.rotation_euler.z = math.atan2(sy, sx)  # flag points away from the pitch
        flags.append(ob)
    return [poles.build(col)] + flags


def build_dugouts(col):
    """Two low team shelters on the camera side (they sit below the TV camera's view line)."""
    mb = MB("Dugouts")
    y0 = -(BOARD_Y + BOARD_T + 1.2)
    for sx, seat in ((-1, "M_SeatBlue"), (1, "M_SeatRed")):
        cx = sx * 5.0
        mb.m = Matrix.Translation((cx, y0, 0))
        mb.box((-2.6, -1.6, 0), (2.6, 0, 0.12), "M_Dark")
        mb.box((-2.6, -1.6, 0.12), (2.6, -1.5, 1.7), "M_Dark")
        for s in (-1, 1):
            mb.box((s * 2.6 - 0.05, -1.6, 0.12), (s * 2.6 + 0.05, 0, 1.6), "M_Dark")
        # curved plexi roof (quarter cylinder) toward the pitch
        n = 8
        arc = [(-1.5 + 1.5 * math.sin(math.pi / 2 * k / n), 0.2 + 1.5 * math.cos(math.pi / 2 * k / n)) for k in range(n + 1)]
        for (ya, za), (yb, zb) in zip(arc, arc[1:]):
            mb.poly([(-2.6, ya, za), (-2.6, yb, zb), (2.6, yb, zb), (2.6, ya, za)][::-1], "M_Plexi")
        mb.m = Matrix.Translation((cx, y0, 0)) @ Matrix.Rotation(math.pi, 4, "Z")  # seats face the pitch (+y)
        for i in range(8):
            add_seat(mb, -2.2 + i * 0.63, 0.95, 0.12, seat)
    mb.m = Matrix.Identity(4)
    return mb.build(col)


# ---------------------------------------------------------------- export, report, preview
def tri_count(ob):
    me = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    n = sum(len(p.vertices) - 2 for p in me.polygons)
    ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()
    return n


def export_glb(objs, path):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_selection=True, export_yup=True,
        export_apply=True, export_image_format="AUTO", export_materials="EXPORT",
        export_texcoords=True, export_normals=True, export_tangents=False,
        export_cameras=False, export_lights=False, export_extras=True,
        export_animations=False, export_skins=False, export_morph=False)


def setup_preview(samples, cam_loc=TV_CAMERA):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    world = bpy.data.worlds.new("NightSky")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.012, 0.02, 0.05, 1)
    bg.inputs["Strength"].default_value = 1.0
    extra = []
    # floodlight beams from the mast heads (spots aimed at the pitch) + soft moon fill
    for mx, my in MASTS:
        L = bpy.data.lights.new(f"Spot{mx}{my}", "SPOT")
        L.energy = 1.1e5
        L.spot_size = math.radians(70)
        L.spot_blend = 0.6
        L.shadow_soft_size = 1.5
        o = bpy.data.objects.new(L.name, L)
        o.location = (mx * 0.95, my * 0.95, MAST_H + 1.0)
        o.rotation_euler = (Vector((0, 0, 0)) - o.location).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(o)
        extra.append(o)
    sun = bpy.data.lights.new("Moon", "SUN")
    sun.energy = 0.25
    so = bpy.data.objects.new("Moon", sun)
    so.rotation_euler = (math.radians(40), 0, math.radians(200))
    sc.collection.objects.link(so)
    cd = bpy.data.cameras.new("TVCam")
    cd.lens = 24
    cam = bpy.data.objects.new("TVCam", cd)
    cam.location = cam_loc
    cam.rotation_euler = (Vector((0, 0, 0)) - Vector(cam_loc)).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(cam)
    sc.camera = cam
    return extra + [so, cam]


def parse_args(argv):
    opts = {"out": None, "preview": None, "cam": None, "blend": None, "glb": None, "report": None, "samples": 48, "tex": None}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            key = a[2:]
            opts[key] = int(argv[i + 1]) if key == "samples" else argv[i + 1]
            i += 2
        else:
            opts["out"] = a
            i += 1
    if not opts["out"]:
        print(__doc__)
        sys.exit(2)
    return opts


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    opts = parse_args(argv)
    out = Path(opts["out"]).resolve()
    work = Path(tempfile.mkdtemp(prefix="web_stadium_"))  # textures + GLB unless --tex / --glb
    tex_dir = Path(opts["tex"]) if opts["tex"] else work / "textures"
    T.make_all(tex_dir)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    make_materials(tex_dir)
    col = bpy.context.scene.collection
    rng = random.Random(11)

    objs = [build_pitch(col), build_ground(col), build_boards(col)]
    for side in (1, -1):
        objs += [build_goal(col, side), build_net(col, side)]
    for spec in STANDS:
        objs += list(build_stand(col, spec, rng))
    objs.append(build_floodlights(col))
    objs += build_flags(col)
    objs.append(build_dugouts(col))
    for o in objs:
        o.data.name = o.name  # glTF mesh name == node name

    glb = Path(opts["glb"]) if opts["glb"] else work / "stadium.glb"
    glb.parent.mkdir(parents=True, exist_ok=True)
    export_glb(objs, glb)
    data = glb.read_bytes()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"format": "glb-base64", "data": base64.b64encode(data).decode("ascii")}))

    report = {
        "glb_bytes": len(data), "json_bytes": out.stat().st_size,
        "meshes": {o.name: tri_count(o) for o in objs},
        "materials": sorted({m.name for o in objs for m in o.data.materials}),
        "seats": sum(int(o.get("seats", 0)) for o in objs),
    }
    report["total_tris"] = sum(report["meshes"].values())
    print(json.dumps(report, indent=1))
    if opts["report"]:
        Path(opts["report"]).write_text(json.dumps(report, indent=1))
    if opts["blend"]:
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(opts["blend"]).resolve()))
    if opts["preview"]:
        cam = tuple(float(c) for c in opts["cam"].split(",")) if opts["cam"] else TV_CAMERA
        setup_preview(opts["samples"], cam)
        bpy.context.scene.render.filepath = str(Path(opts["preview"]).resolve())
        bpy.ops.render.render(write_still=True)
        print("preview written to", opts["preview"])


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # non-zero exit so CI sees the failure
        import traceback
        traceback.print_exc()
        print("build_web_stadium failed:", exc)
        sys.exit(1)
