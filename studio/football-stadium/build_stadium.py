"""Build a lightweight football stadium with bpy and export FBX files for UE.

Run (cloud, pip bpy 4.4 in a python3.11 venv):
    python build_stadium.py OUT_DIR [--no-render]
Run (PC Blender 4.4):
    blender -b --factory-startup -P build_stadium.py -- OUT_DIR

Expects the textures from stadium_textures.py in OUT_DIR/Textures (it runs it if missing).
Writes OUT_DIR/SM_FB_*.fbx, OUT_DIR/FB_Stadium.blend, OUT_DIR/stadium_report.json and
OUT_DIR/preview_*.png.
"""
import json
import math
import sys
from pathlib import Path

import bpy
import bmesh

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stadium_layout as L  # noqa: E402

MATS = ("M_FB_Pitch", "M_FB_Stadium", "M_FB_Crowd", "M_FB_Net")
TEX = {"M_FB_Pitch": "T_FB_Pitch.png", "M_FB_Stadium": "T_FB_Atlas.png",
       "M_FB_Crowd": "T_FB_Crowd.png", "M_FB_Net": "T_FB_Net.png"}
MASKED = {"M_FB_Crowd", "M_FB_Net"}


# ---------------------------------------------------------------- mesh builder
class MB:
    """Collects quads/tris with per-corner UVs and a material slot."""

    def __init__(self, name, mats):
        self.name = name
        self.mats = list(mats)
        self.verts, self.faces, self.uvs, self.mi = [], [], [], []

    def poly(self, pts, uvs, mat):
        base = len(self.verts)
        self.verts.extend(pts)
        self.faces.append(tuple(range(base, base + len(pts))))
        self.uvs.append(uvs)
        self.mi.append(self.mats.index(mat))

    def quad(self, a, b, c, d, rect, mat, two_sided=False):
        u0, v0, u1, v1 = rect
        uv = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        self.poly([a, b, c, d], uv, mat)
        if two_sided:
            self.poly([b, a, d, c], [uv[1], uv[0], uv[3], uv[2]], mat)

    def box(self, mn, mx, rect, mat, faces="all"):
        """Axis-aligned box; every face gets the same (solid-colour) rect."""
        x0, y0, z0 = mn
        x1, y1, z1 = mx
        P = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        F = {"-z": (0, 3, 2, 1), "+z": (4, 5, 6, 7), "-y": (0, 1, 5, 4),
             "+y": (2, 3, 7, 6), "-x": (3, 0, 4, 7), "+x": (1, 2, 6, 5)}
        for k, f in F.items():
            if faces != "all" and k not in faces:
                continue
            self.quad(*[P[i] for i in f], rect, mat)

    def beam(self, p0, p1, r, rect, mat, sides=8):
        """Cylinder between two points (open ends are capped)."""
        import mathutils as mu
        a, b = mu.Vector(p0), mu.Vector(p1)
        axis = (b - a).normalized()
        tmp = mu.Vector((0, 0, 1)) if abs(axis.z) < 0.9 else mu.Vector((1, 0, 0))
        u = axis.cross(tmp).normalized()
        v = axis.cross(u)
        ring = [u * math.cos(2 * math.pi * i / sides) * r + v * math.sin(2 * math.pi * i / sides) * r
                for i in range(sides)]
        u0, v0, u1, v1 = rect
        for i in range(sides):
            j = (i + 1) % sides
            self.quad(tuple(a + ring[i]), tuple(a + ring[j]), tuple(b + ring[j]), tuple(b + ring[i]),
                      rect, mat)
        cuv = [((u0 + u1) / 2, (v0 + v1) / 2)] * sides
        self.poly([tuple(a + ring[i]) for i in reversed(range(sides))], cuv, mat)
        self.poly([tuple(b + ring[i]) for i in range(sides)], cuv, mat)

    def build(self, collection):
        me = bpy.data.meshes.new(self.name)
        me.from_pydata(self.verts, [], self.faces)
        uvl = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for k, li in enumerate(poly.loop_indices):
                uvl.data[li].uv = self.uvs[poly.index][k]
            poly.material_index = self.mi[poly.index]
        for m in self.mats:
            me.materials.append(bpy.data.materials[m])
        me.validate()
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = False
        ob = bpy.data.objects.new(self.name, me)
        collection.objects.link(ob)
        return ob


def ucx(name, mn, mx, collection, index=0):
    """Box collision for UE: UCX_<mesh>_NN."""
    mb = MB(f"UCX_{name}_{index:02d}", [MATS[1]])
    mb.box(mn, mx, L.cell_uv("dark"), MATS[1])
    ob = mb.build(collection)
    ob.data.materials.clear()
    ob.display_type = "WIRE"
    ob.hide_render = True
    return ob


# ---------------------------------------------------------------- materials
def make_materials(tex_dir):
    for name in MATS:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        img = bpy.data.images.load(str(tex_dir / TEX[name]))
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img
        if name == "M_FB_Pitch":
            tn.interpolation = "Cubic"
        nt.links.new(tn.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.9 if name != "M_FB_Stadium" else 0.7
        if name in MASKED:
            nt.links.new(tn.outputs["Alpha"], bsdf.inputs["Alpha"])
            m.blend_method = "CLIP" if hasattr(m, "blend_method") else None
            m.surface_render_method = "DITHERED"
        if name == "M_FB_Net":
            m.use_backface_culling = False


# ---------------------------------------------------------------- pieces
def build_pitch(col):
    mb = MB("SM_FB_Pitch", [MATS[0]])
    hx, hy = L.TURF_LEN / 2, L.TURF_WID / 2
    # 8 x 4 grid so UE lightmaps/vertex lighting behave and LODs have something to work with
    nx, ny = 8, 4
    for i in range(nx):
        for j in range(ny):
            x0 = -hx + L.TURF_LEN * i / nx
            x1 = -hx + L.TURF_LEN * (i + 1) / nx
            y0 = -hy + L.TURF_WID * j / ny
            y1 = -hy + L.TURF_WID * (j + 1) / ny
            mb.quad((x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0),
                    (i / nx, j / ny, (i + 1) / nx, (j + 1) / ny), MATS[0])
    ob = mb.build(col)
    ucx("SM_FB_Pitch", (-hx - 1, -hy - 1, -0.5), (hx + 1, hy + 1, 0.0), col)
    return ob


def build_goal(col):
    """One goal, origin at goal-line centre, net behind toward +X."""
    frame = MB("SM_FB_GoalFrame", [MATS[1]])
    white = L.cell_uv("metal")
    r = L.POST_R
    yp = L.GOAL_HALF_MOUTH + r
    zt = L.GOAL_HEIGHT + r
    d, rd = L.GOAL_DEPTH, L.GOAL_ROOF_DEPTH
    for s in (-1, 1):
        frame.beam((0, s * yp, 0), (0, s * yp, zt + r), r, white, MATS[1])           # post
        frame.beam((0, s * yp, zt), (rd, s * yp, zt - 0.05), 0.025, white, MATS[1])  # roof stay
        frame.beam((rd, s * yp, zt - 0.05), (d, s * yp, 0.02), 0.025, white, MATS[1])
        frame.beam((0, s * yp, 0.02), (d, s * yp, 0.02), 0.025, white, MATS[1])     # ground side
    frame.beam((0, -yp - r, zt), (0, yp + r, zt), r, white, MATS[1])                 # crossbar
    frame.beam((d, -yp, 0.02), (d, yp, 0.02), 0.025, white, MATS[1])                 # ground back
    frame.beam((rd, -yp, zt - 0.05), (rd, yp, zt - 0.05), 0.025, white, MATS[1])     # roof back
    fo = frame.build(col)
    for k, s in enumerate((-1, 1)):
        ucx("SM_FB_GoalFrame", (-r, s * yp - r, 0), (r, s * yp + r, zt + r), col, k)
    ucx("SM_FB_GoalFrame", (-r, -yp - r, zt - r), (r, yp + r, zt + r), col, 2)

    net = MB("SM_FB_GoalNet", [MATS[3]])
    t = 4.0 / 0.48  # UV repeats: 4 cells per tile, 12 cm mesh -> tile = 0.48 m

    def nq(a, b, c, dd):
        # planar UV from the two longest axes
        import mathutils as mu
        pa, pb, pd = mu.Vector(a), mu.Vector(b), mu.Vector(dd)
        lu, lv = (pb - pa).length, (pd - pa).length
        net.quad(a, b, c, dd, (0, 0, lu / 0.48, lv / 0.48), MATS[3], two_sided=True)

    yi = L.GOAL_HALF_MOUTH
    zi = L.GOAL_HEIGHT
    x_back_top = rd
    # roof
    nq((0.05, -yi, zi), (0.05, yi, zi), (x_back_top, yi, zi - 0.05), (x_back_top, -yi, zi - 0.05))
    # back slope
    nq((x_back_top, -yi, zi - 0.05), (x_back_top, yi, zi - 0.05), (d, yi, 0.0), (d, -yi, 0.0))
    # sides (pentagon split into quad + tri)
    for s in (-1, 1):
        y = s * yi
        pts = [(0.05, y, 0.0), (d, y, 0.0), (x_back_top, y, zi - 0.05), (0.05, y, zi)]
        if s > 0:
            pts = [pts[1], pts[0], pts[3], pts[2]]
        uv = [((p[0]) / 0.48, p[2] / 0.48) for p in pts]
        net.poly(pts, uv, MATS[3])
        net.poly(list(reversed(pts)), list(reversed(uv)), MATS[3])
    no = net.build(col)
    # net collision: back, roof, two sides (thin boxes)
    ucx("SM_FB_GoalNet", (d - 0.35, -yi, 0), (d, yi, zi), col, 0)
    ucx("SM_FB_GoalNet", (0.1, -yi, zi - 0.05), (d, yi, zi + 0.02), col, 1)
    for k, s in enumerate((-1, 1)):
        y0, y1 = (s * yi, s * yi + 0.03) if s > 0 else (s * yi - 0.03, s * yi)
        ucx("SM_FB_GoalNet", (0.1, y0, 0), (d, y1, zi), col, 2 + k)
    return fo, no


def _segments(length, seg):
    n = max(1, round(length / seg))
    return [(-length / 2 + length * i / n, -length / 2 + length * (i + 1) / n) for i in range(n)]


def build_boards(col):
    mb = MB("SM_FB_AdBoards", [MATS[1]])
    h, t = L.BOARD_H, L.BOARD_T
    back = L.cell_uv("board_back")
    k = 0
    runs = [  # (axis, fixed coord, length, inward normal sign)
        ("x", -L.BOARD_Y, 2 * L.BOARD_X, +1), ("x", L.BOARD_Y, 2 * L.BOARD_X, -1),
        ("y", -L.BOARD_X, 2 * L.BOARD_Y, +1), ("y", L.BOARD_X, 2 * L.BOARD_Y, -1),
    ]
    for axis, c, length, n in runs:
        for a0, a1 in _segments(length, L.BOARD_SEG):
            u0, v0, u1, v1 = L.cell_uv(L.CELL["ad0"] + k % L.N_ADS)
            ad = (u1, v0, u0, v1)  # flipped U so the text reads correctly from the pitch
            k += 1
            ci, co = c, c - n * t  # inner face, outer face
            if axis == "x":
                P = lambda a, cc, z: (a, cc, z)  # noqa: E731
            else:
                P = lambda a, cc, z: (cc, a, z)  # noqa: E731
            # inner ad face must face the pitch: order depends on side
            if (axis == "x" and n > 0) or (axis == "y" and n < 0):
                mb.quad(P(a0, ci, 0), P(a1, ci, 0), P(a1, ci, h), P(a0, ci, h), ad, MATS[1])
                mb.quad(P(a1, co, 0), P(a0, co, 0), P(a0, co, h), P(a1, co, h), back, MATS[1])
            else:
                mb.quad(P(a1, ci, 0), P(a0, ci, 0), P(a0, ci, h), P(a1, ci, h), ad, MATS[1])
                mb.quad(P(a0, co, 0), P(a1, co, 0), P(a1, co, h), P(a0, co, h), back, MATS[1])
            lo, hi = sorted((ci, co))
            if axis == "x":
                mb.box((a0, lo, h), (a1, hi, h + 0.02), back, MATS[1], faces=("+z",))
            else:
                mb.box((lo, a0, h), (hi, a1, h + 0.02), back, MATS[1], faces=("+z",))
    ob = mb.build(col)
    W = L.INVISIBLE_WALL_H
    bx, by = L.BOARD_X, L.BOARD_Y
    ucx("SM_FB_AdBoards", (-bx, -by - 0.5, 0), (bx, -by, W), col, 0)
    ucx("SM_FB_AdBoards", (-bx, by, 0), (bx, by + 0.5, W), col, 1)
    ucx("SM_FB_AdBoards", (-bx - 0.5, -by, 0), (-bx, by, W), col, 2)
    ucx("SM_FB_AdBoards", (bx, -by, 0), (bx + 0.5, by, W), col, 3)
    return ob


def _stand(mb, length, tiers, front_dist, rot, crowd, lod, seat_cell, seed):
    """One stand along local X (length), rising away from the pitch along local +Y.

    rot maps local (x, y, z) -> world. Front wall at local y = front_dist.
    """
    conc = L.cell_uv("concrete")
    wall = L.cell_uv("wall")
    dark = L.cell_uv("dark")
    seats = L.cell_uv(seat_cell)
    hl = length / 2
    y = front_dist
    z = L.FRONT_WALL_H
    # front wall (red), facing the pitch (-Y local)
    mb.quad(rot(-hl, y, 0), rot(hl, y, 0), rot(hl, y, z), rot(-hl, y, z), wall, MATS[1])
    import random
    rnd = random.Random(seed)
    for t in range(tiers):
        y0, y1 = y + t * L.TIER_DEPTH, y + (t + 1) * L.TIER_DEPTH
        zt = z + t * L.TIER_RISE
        # tread
        mb.quad(rot(-hl, y0, zt), rot(hl, y0, zt), rot(hl, y1, zt), rot(-hl, y1, zt), conc, MATS[1])
        # riser to next tier (seat strip texture)
        mb.quad(rot(-hl, y1, zt), rot(hl, y1, zt), rot(hl, y1, zt + L.TIER_RISE),
                rot(-hl, y1, zt + L.TIER_RISE), seats if not lod else conc, MATS[1])
        if not crowd:
            continue
        # crowd strip standing in the middle of the tread, facing the pitch
        yc = (y0 + y1) / 2 + 0.1
        segs = _segments(length, L.CROWD_SEG) if not lod else _segments(length, length)
        for a0, a1 in segs:
            rect = L.crowd_uv(rnd.randrange(L.N_CROWD))
            if lod:
                n = max(1, round(length / L.CROWD_SEG))
                rect = (0, rect[1], n, rect[3])  # tile the row texture along the strip
            mb.quad(rot(a0, yc, zt), rot(a1, yc, zt), rot(a1, yc, zt + L.CROWD_H),
                    rot(a0, yc, zt + L.CROWD_H), rect, MATS[2])
    ytop = y + tiers * L.TIER_DEPTH
    ztop = z + tiers * L.TIER_RISE
    # back wall and side walls (closed so you never see through)
    hb = ztop + 3.0
    mb.quad(rot(-hl, ytop, 0), rot(hl, ytop, 0), rot(hl, ytop, hb), rot(-hl, ytop, hb), dark, MATS[1])
    mb.quad(rot(hl, ytop + 0.3, 0), rot(-hl, ytop + 0.3, 0), rot(-hl, ytop + 0.3, hb),
            rot(hl, ytop + 0.3, hb), conc, MATS[1])
    for s in (-1, 1):
        x = s * hl
        pts = [rot(x, y, 0), rot(x, ytop, 0), rot(x, ytop, hb), rot(x, y, z)]
        if s < 0:
            pts = [pts[1], pts[0], pts[3], pts[2]]
        mb.poly(pts, [(conc[0], conc[1]), (conc[2], conc[1]), (conc[2], conc[3]), (conc[0], conc[3])],
                MATS[1])
        mb.poly(list(reversed(pts)), [(conc[0], conc[1])] * 4, MATS[1])
    return ytop, ztop, hb


def build_stands(col, lod=False):
    name = "SM_FB_Stands" + ("_LOD1" if lod else "")
    mb = MB(name, [MATS[1], MATS[2]])
    side_front = L.BOARD_Y + L.BOARD_T + L.STAND_GAP
    end_front = L.BOARD_X + L.BOARD_T + L.STAND_GAP
    side_len = 2 * L.BOARD_X + 2.0
    end_len = 2 * L.BOARD_Y + 2.0
    roofs = []
    for s in (-1, 1):
        # side stands: local +Y -> world s*Y
        rot = (lambda s_: (lambda x, y, z: (x * s_, y * s_, z)))(s)
        ytop, ztop, hb = _stand(mb, side_len, L.SIDE_TIERS, side_front, rot, True, lod,
                                "seats_blue" if s > 0 else "seats_red", 10 + s)
        roofs.append((rot, side_len, side_front, ytop, hb))
        # end stands: local +Y -> world s*X
        rot2 = (lambda s_: (lambda x, y, z: (y * s_, -x * s_, z)))(s)
        _stand(mb, end_len, L.END_TIERS, end_front, rot2, True, lod,
               "seats_red" if s > 0 else "seats_blue", 20 + s)
    # roofs over the side stands (two-sided: grey underside, dark top)
    under, top = L.cell_uv("roof_under"), L.cell_uv("roof_top")
    for rot, length, yf, yb, hb in roofs:
        hl = length / 2
        y0 = yf - L.ROOF_OVERHANG
        z0, z1 = hb + 0.6, hb
        mb.quad(rot(-hl, y0, z0), rot(-hl, yb, z1), rot(hl, yb, z1), rot(hl, y0, z0), under, MATS[1])
        mb.quad(rot(hl, y0, z0 + 0.15), rot(hl, yb, z1 + 0.15), rot(-hl, yb, z1 + 0.15),
                rot(-hl, y0, z0 + 0.15), top, MATS[1])
        mb.quad(rot(-hl, y0, z0), rot(hl, y0, z0), rot(hl, y0, z0 + 0.15), rot(-hl, y0, z0 + 0.15),
                L.cell_uv("metal"), MATS[1])
        if not lod:
            for x in (-hl + 0.5, -hl / 3, hl / 3, hl - 0.5):  # slim columns at the back
                mb.box((x - 0.15, yb - 0.3, 0), (x + 0.15, yb, z1), L.cell_uv("metal"), MATS[1])
    # concrete apron: from boards out to the stands, ring around the turf (z = 0)
    conc = L.cell_uv("concrete")
    ox, oy = end_front + L.END_TIERS * L.TIER_DEPTH + 0.5, side_front + L.SIDE_TIERS * L.TIER_DEPTH + 0.5
    ix, iy = L.BOARD_X, L.BOARD_Y
    for a, b, c, d in [((-ox, -oy), (ox, -oy), (ox, -iy), (-ox, -iy)),
                       ((-ox, iy), (ox, iy), (ox, oy), (-ox, oy)),
                       ((-ox, -iy), (-ix, -iy), (-ix, iy), (-ox, iy)),
                       ((ix, -iy), (ox, -iy), (ox, iy), (ix, iy))]:
        mb.quad((*a, -0.005), (*b, -0.005), (*c, -0.005), (*d, -0.005), conc, MATS[1])
    # outer grass so the stadium does not float in the void (ring out to 70 x 60 m)
    g = L.cell_uv("grass_dark")
    gx, gy = 70.0, 60.0
    for a, b, c, d in [((-gx, -gy), (gx, -gy), (gx, -oy), (-gx, -oy)),
                       ((-gx, oy), (gx, oy), (gx, gy), (-gx, gy)),
                       ((-gx, -oy), (-ox, -oy), (-ox, oy), (-gx, oy)),
                       ((ox, -oy), (gx, -oy), (gx, oy), (ox, oy))]:
        mb.quad((*a, -0.01), (*b, -0.01), (*c, -0.01), (*d, -0.01), g, MATS[1])
    ob = mb.build(col)
    return ob


def build_floodlights(col):
    mb = MB("SM_FB_Floodlights", [MATS[1]])
    metal, light, dark = L.cell_uv("metal"), L.cell_uv("light"), L.cell_uv("dark")
    cx = L.BOARD_X + L.STAND_GAP + 2.5
    cy = L.BOARD_Y + L.STAND_GAP + 2.5
    H = 24.0
    import mathutils as mu
    for sx in (-1, 1):
        for sy in (-1, 1):
            base = mu.Vector((sx * cx, sy * cy, 0))
            mb.box(tuple(base + mu.Vector((-0.3, -0.3, 0))), tuple(base + mu.Vector((0.3, 0.3, H))),
                   metal, MATS[1])
            # head panel facing the pitch centre, tilted down 30 deg
            to_c = mu.Vector((-sx, -sy, 0)).normalized()
            right = mu.Vector((0, 0, 1)).cross(to_c).normalized()
            up = (to_c * -0.5 + mu.Vector((0, 0, 0.866))).normalized()
            c = base + mu.Vector((0, 0, H + 1.0)) + to_c * 0.4
            w, h = 2.4, 1.6
            p = [c - right * w - up * h, c + right * w - up * h, c + right * w + up * h, c - right * w + up * h]
            n = right.cross(up)
            if n.dot(to_c) < 0:
                p = [p[1], p[0], p[3], p[2]]
            mb.quad(*[tuple(v) for v in p], light, MATS[1])
            back = [v - to_c * 0.3 for v in p]
            mb.quad(*[tuple(v) for v in [back[1], back[0], back[3], back[2]]], dark, MATS[1])
    return mb.build(col)


# ---------------------------------------------------------------- export / render
def export_fbx(objs, path):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.fbx(
        filepath=str(path), use_selection=True, object_types={"MESH"},
        apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS", global_scale=1.0,
        axis_forward="-Y", axis_up="Z", bake_space_transform=False,
        mesh_smooth_type="FACE", use_tspace=False, add_leaf_bones=False,
        path_mode="COPY", embed_textures=False, use_mesh_modifiers=True)


def tri_count(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def setup_render(out, tex_dir):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 48
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 1600, 900
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    world = bpy.data.worlds.new("Sky")
    sc.world = world
    world.use_nodes = True
    sky = world.node_tree.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA" if hasattr(sky, "sky_type") else sky.sky_type
    sky.sun_elevation = math.radians(35)
    sky.sun_rotation = math.radians(140)
    world.node_tree.links.new(sky.outputs["Color"], world.node_tree.nodes["Background"].inputs["Color"])
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = 3.5
    sun.angle = math.radians(2)
    so = bpy.data.objects.new("Sun", sun)
    so.rotation_euler = (math.radians(50), 0, math.radians(140))
    sc.collection.objects.link(so)


def render(out, name, loc, target):
    import mathutils as mu
    sc = bpy.context.scene
    cam = bpy.data.objects.get("Cam")
    if cam is None:
        cd = bpy.data.cameras.new("Cam")
        cd.lens = 24
        cam = bpy.data.objects.new("Cam", cd)
        sc.collection.objects.link(cam)
    cam.location = loc
    d = mu.Vector(target) - mu.Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    sc.render.filepath = str(out / name)
    bpy.ops.render.render(write_still=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    out = Path(argv[0] if argv else "out").resolve()
    do_render = "--no-render" not in argv
    tex_dir = out / "Textures"
    if not (tex_dir / "T_FB_Pitch.png").exists():
        import subprocess
        subprocess.check_call([sys.executable, str(Path(__file__).parent / "stadium_textures.py"),
                               str(tex_dir)])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.scale_length = 1.0
    make_materials(tex_dir)
    col = bpy.context.scene.collection

    groups = {}

    def grab(fn, *a):
        before = set(bpy.data.objects)
        fn(*a)
        return [o for o in bpy.data.objects if o not in before]

    groups["SM_FB_Pitch"] = grab(build_pitch, col)
    goal_objs = grab(build_goal, col)
    groups["SM_FB_GoalFrame"] = [o for o in goal_objs if "GoalFrame" in o.name]
    groups["SM_FB_GoalNet"] = [o for o in goal_objs if "GoalNet" in o.name]
    groups["SM_FB_AdBoards"] = grab(build_boards, col)
    groups["SM_FB_Stands"] = grab(build_stands, col, False)
    groups["SM_FB_Stands_LOD1"] = grab(build_stands, col, True)
    groups["SM_FB_Floodlights"] = grab(build_floodlights, col)

    report = {"units": "metres in Blender, FBX exported in cm for UE", "assets": {}}
    for name, objs in groups.items():
        # render objs first in list so the visible mesh is the active one
        objs.sort(key=lambda o: o.name.startswith("UCX_"))
        export_fbx(objs, out / f"{name}.fbx")
        vis = objs[0]
        report["assets"][name] = {
            "tris": tri_count(vis), "materials": [m.name for m in vis.data.materials],
            "collision_boxes": sum(o.name.startswith("UCX_") for o in objs),
            "bounds_m": [list(map(lambda v: round(v, 3), (min(c[i] for c in [vv.co for vv in vis.data.vertices]),
                                                          max(c[i] for c in [vv.co for vv in vis.data.vertices]))))
                         for i in range(3)],
        }
    report["total_tris_lod0"] = sum(v["tris"] for k, v in report["assets"].items() if "LOD1" not in k) \
        + report["assets"]["SM_FB_GoalFrame"]["tris"] + report["assets"]["SM_FB_GoalNet"]["tris"]
    (out / "stadium_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))

    # second goal for the preview / .blend scene (UE places two actors of the same mesh)
    for o in groups["SM_FB_GoalFrame"] + groups["SM_FB_GoalNet"]:
        o.location.x = L.PITCH_LEN / 2
        if o.name.startswith("UCX_"):
            continue
        c = o.copy()
        c.location.x = -L.PITCH_LEN / 2
        c.rotation_euler.z = math.pi
        col.objects.link(c)
    for o in groups["SM_FB_Stands_LOD1"]:
        o.hide_render = True
        o.hide_set(True)
    for o in bpy.data.objects:
        if o.name.startswith("UCX_"):
            o.hide_render = True
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "FB_Stadium.blend"))

    if do_render:
        setup_render(out, tex_dir)
        render(out, "preview_overview.png", (-44, -6, 30), (2, 0, -2))
        render(out, "preview_tv.png", (0, -19.5, 6.2), (0, 2, 0))
        render(out, "preview_pitch.png", (-12, -6, 1.7), (16, 0, 1.0))
        render(out, "preview_goal.png", (9, 4, 2.2), (16.5, 0, 0.8))


if __name__ == "__main__":
    main()
