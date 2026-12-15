"""
build_clips.py - author the football clips for the Three.js game (football-web)
on the Mixamo X Bot skeleton, headless with the pip `bpy` (4.4) wheel.

    /tmp/bpyenv/bin/python studio/blender/web/build_clips.py            # everything
    /tmp/bpyenv/bin/python studio/blender/web/build_clips.py --no-render
    ... --only shoot pass --out-dir /tmp/clips-try                    # quick iteration

Re-runnable and deterministic. Steps:
  1. decode football-web/assets/player.json -> <work>/xbot.glb, import it;
     the base pose is frame 0 of the X Bot "idle" clip (so clips blend with it).
  2. for every clip in clip_poses.clips(), every frame at 30 fps:
       key-pose bone deltas (Catmull-Rom between keys) + pelvis offset,
       body kept above the floor, planted feet locked (2-bone IK, flat sole,
       pelvis lowered when a planted leg can't reach), free feet kept above the
       floor; pelvis XY pinned to the idle spot unless the clip travels (dives).
  3. converts the posed bones to glTF node rotations in the X Bot's own node
     frames (same nodes as player.json) and writes
       football-web/assets/clips.json       {"format":"glb-base64","data": ...}
       football-web/assets/clips_meta.json  durations, contact times, loop, travel, QA
  4. re-imports clips.json in a clean scene and measures every clip with bpy
     (skinned foot vertices, foot joints, plant slide, pelvis travel);
     the numbers go into clips_meta.json and <work>/clips_report.json.
  5. renders a Workbench contact sheet (needs a display: re-runs itself under
     xvfb-run when DISPLAY is unset).
Exit code 1 if a QA limit fails.
"""

import argparse
import base64
import json
import math
import os
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO_BLENDER = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(STUDIO_BLENDER))
for p in (HERE, STUDIO_BLENDER):
    if p not in sys.path:
        sys.path.insert(0, p)

import clip_core as core  # noqa: E402
import clip_poses  # noqa: E402
import foot_lock_core  # noqa: E402
import glb_io  # noqa: E402

PREFIX = "mixamorig:"
FPS = clip_poses.FPS
FOOT_CLEAR_CM = 0.05      # planted soles sit 0.5 mm above the floor
BODY_CLEAR_CM = 0.5       # lowest body point (rigid approximation) above the floor
RAMP_S = 2.0 / FPS        # IK blend in/out around plant spans
REACH = 0.999             # fraction of leg length a planted leg may stretch to
LIMITS = {"slide_cm": 1.0, "foot_min_mm": 0.0, "in_place_travel_mm": 1.0, "travel_m": 1.5}
# glTF Armature-local (Y up, cm) -> Blender armature data (Z up, cm)
A_G2B = np.array([[1.0, 0, 0, 0], [0, 0, -1.0, 0], [0, 1.0, 0, 0], [0, 0, 0, 1.0]])
FOOT_BONES = {s: [PREFIX + p + n for n in ("Foot", "ToeBase", "Toe_End")] for s, p in (("l", "Left"), ("r", "Right"))}
LEG = {s: (PREFIX + p + "UpLeg", PREFIX + p + "Leg", PREFIX + p + "Foot", PREFIX + p + "ToeBase")
       for s, p in (("l", "Left"), ("r", "Right"))}

SHEET = [  # contact sheet rows: clip, times, camera direction (from target), ortho scale, view centre z
    ("shoot", [0.0, 0.18, 0.25, 0.30, 0.42, 0.62], (-0.9, -0.45, 0.18), 2.4, 0.95),
    ("slide_tackle", [0.0, 0.12, 0.26, 0.40, 0.6, 0.9], (-1.0, -0.3, 0.25), 2.4, 0.95),
    ("gk_dive_left", [0.0, 0.1, 0.2, 0.4, 0.52, 0.9], (-0.05, -1.0, 0.12), 3.6, 1.35),
    ("celebrate", [0.0, 0.27, 0.5, 1.0, 1.27, 1.5], (-0.4, -1.0, 0.15), 2.9, 1.25),
]


def log(msg):
    print("[build_clips] " + msg, flush=True)


def parse_args(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--player", default=os.path.join(REPO, "football-web", "assets", "player.json"))
    ap.add_argument("--out-dir", default=os.path.join(REPO, "football-web", "assets"))
    ap.add_argument("--preview", default="/mnt/project-files/football-web/clips_preview.png")
    ap.add_argument("--work", default="/tmp/clips-work")
    ap.add_argument("--only", nargs="*", default=None, help="clip names (default: all)")
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--no-mesh", action="store_true", help="armature only in the GLB (smaller)")
    return ap.parse_args(argv)


# ======================================================== Blender scene ====
def bpy_mod():
    import bpy  # noqa: PLC0415 - imported late so --help works without bpy
    return bpy


def load_xbot(glb_path):
    bpy = bpy_mod()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.render.fps = FPS
    bpy.context.scene.render.fps_base = 1.0
    bpy.ops.import_scene.gltf(filepath=glb_path)
    for o in list(bpy.data.objects):
        if o.type == "MESH" and o.parent is None:  # importer's bone-shape icosphere
            bpy.data.objects.remove(o, do_unlink=True)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return arm, meshes


def assign_action(arm, act):
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = act
    if act is not None and hasattr(ad, "action_slot") and len(getattr(act, "slots", [])):
        ad.action_slot = act.slots[0]


def find_action(name):
    bpy = bpy_mod()
    if name in bpy.data.actions:
        return bpy.data.actions[name]
    for a in bpy.data.actions:
        if a.name.split("_Armature")[0] == name or a.name.startswith(name + "_"):
            return a
    raise KeyError("no action " + name)


class Rig:
    """Pose engine on the imported X Bot armature (Blender data space, cm)."""

    def __init__(self, arm, meshes):
        from mathutils import Matrix, Quaternion, Vector  # noqa: PLC0415
        self.M, self.Q, self.V = Matrix, Quaternion, Vector
        self.bpy = bpy_mod()
        self.arm, self.pb = arm, arm.pose.bones
        self.names = [b.name for b in arm.data.bones]
        self.rest = {b.name: np.array(b.matrix_local) for b in arm.data.bones}
        ad = arm.animation_data
        for tr in list(ad.nla_tracks):
            ad.nla_tracks.remove(tr)
        idle = find_action("idle")
        assign_action(arm, idle)
        self.bpy.context.scene.frame_set(int(round(idle.frame_range[0])))
        self.base = {n: (self.pb[n].location.copy(), self.pb[n].rotation_quaternion.copy()) for n in self.names}
        assign_action(arm, None)
        self.set_base()
        self.update()
        self.c_base = {n: self.pb[n].matrix.to_quaternion() @ self.base[n][1].inverted() for n in self.names}
        self.hips = PREFIX + "Hips"
        self.hips_rest_inv = self.arm.data.bones[self.hips].matrix_local.to_3x3().inverted()
        self.points = self._sample_points(meshes)
        self.leg_len = {}
        for s, (up, lo, ft, _toe) in LEG.items():
            self.leg_len[s] = ((self.pb[lo].head - self.pb[up].head).length
                               + (self.pb[ft].head - self.pb[lo].head).length)
        self.base_foot = {}
        for s, (_up, _lo, ft, toe) in LEG.items():
            sole = self.lowest(FOOT_BONES[s])
            ankle = self.pb[ft].head.copy()
            self.base_foot[s] = {
                "pos": ankle, "rot": self.pb[ft].matrix.to_quaternion(),
                "lock_z": ankle.z + (FOOT_CLEAR_CM - sole), "fwd": self._fwd(s), "sole": sole}
        for m in meshes:  # skinning is not needed while posing
            m.hide_viewport = True

    # -------------------------------------------------------------- basics
    def update(self):
        self.bpy.context.view_layer.update()

    def set_base(self):
        for n in self.names:
            loc, rot = self.base[n]
            pb = self.pb[n]
            pb.location, pb.rotation_quaternion, pb.scale = loc, rot, (1.0, 1.0, 1.0)

    def apply_world(self, name, d):
        """Rotate bone `name` by world (data-space) rotation d, children follow."""
        pb = self.pb[name]
        b = pb.rotation_quaternion.copy()
        c = pb.matrix.to_quaternion() @ b.inverted()
        pb.rotation_quaternion = (c.inverted() @ d @ c @ b).normalized()

    def head(self, name):
        return np.array(self.pb[name].head)

    def _fwd(self, s):
        v = self.pb[LEG[s][3]].head - self.pb[LEG[s][2]].head
        v.z = 0.0
        return v.normalized()

    # ---------------------------------------------------- floor samples
    def _sample_points(self, meshes):
        """Mesh vertices grouped by their strongest bone, in that bone's rest frame."""
        inv_arm = self.arm.matrix_world.inverted()
        by_bone = {}
        for m in meshes:
            to_data = inv_arm @ m.matrix_world
            gname = {g.index: g.name for g in m.vertex_groups}
            for v in m.data.vertices:
                if not v.groups:
                    continue
                g = max(v.groups, key=lambda e: e.weight)
                bone = gname.get(g.group)
                if bone not in self.rest:
                    continue
                by_bone.setdefault(bone, []).append(tuple(to_data @ v.co))
        for side_bones in FOOT_BONES.values():  # foot joints count as floor samples too
            for bone in side_bones:
                by_bone.setdefault(bone, []).append(tuple(self.arm.data.bones[bone].head_local))
        out = {}
        for bone, pts in by_bone.items():
            p = np.array(pts)
            is_foot = any(bone in fb for fb in FOOT_BONES.values())
            if not is_foot:
                p = p[::3]
            ph = np.concatenate([p, np.ones((len(p), 1))], axis=1)
            out[bone] = (np.linalg.inv(self.rest[bone]) @ ph.T)
        return out

    def lowest(self, bones=None, exclude=()):
        z = 1e9
        for bone, local in self.points.items():
            if (bones is not None and bone not in bones) or bone in exclude:
                continue
            m = np.array(self.pb[bone].matrix)
            z = min(z, float((m[2] @ local).min()))
        return z

    # --------------------------------------------------------- posing
    def move_hips(self, v):
        pb = self.pb[self.hips]
        pb.location = pb.location + self.hips_rest_inv @ self.V(tuple(v))

    def fk(self, clip, t):
        """Key-pose deltas + pelvis offset at time t (no IK).

        The body is lifted if it dips below the floor; shins and feet of legs
        that are (being) planted don't count - their IK bends them later.
        """
        loop, period = clip.get("loop", False), clip["duration"]
        excl = []
        for s in ("l", "r"):
            excl += FOOT_BONES[s]
            if core.plant_weight(clip.get("plant", {}).get(s, []), t, RAMP_S, loop, period) > 0:
                excl.append(LEG[s][1])
        self.set_base()
        deltas, off = core.pose_at(clip, t)
        for short, q in deltas.items():
            name = PREFIX + short
            c = self.c_base[name]
            b = self.base[name][1]
            self.pb[name].rotation_quaternion = (c.inverted() @ self.Q(tuple(q)) @ c @ b).normalized()
        v = core.offset_vector(off)
        if not clip.get("travel_axis"):
            v[0] = v[1] = 0.0
        self.move_hips(v)
        self.update()
        z = self.lowest(exclude=excl)
        if z < BODY_CLEAR_CM:
            self.move_hips((0.0, 0.0, BODY_CLEAR_CM - z))
            self.update()

    def ik(self, s, target, foot_rot=None):
        up, lo, ft, _toe = LEG[s]
        if foot_rot is None:
            foot_rot = self.pb[ft].matrix.to_quaternion()
        h, k, a = self.head(up), self.head(lo), self.head(ft)
        k_new, _ok = core.two_bone_knee(h, k, a, target)
        self.apply_world(up, self.V(tuple(k - h)).rotation_difference(self.V(tuple(k_new - h))))
        self.update()
        k1, a1 = self.head(lo), self.head(ft)
        self.apply_world(lo, self.V(tuple(a1 - k1)).rotation_difference(self.V(tuple(np.asarray(target) - k1))))
        self.update()
        self.apply_world(ft, foot_rot @ self.pb[ft].matrix.to_quaternion().inverted())
        self.update()

    def lock_for(self, clip, s, span):
        """(ankle position, foot rotation) a plant span locks the foot to."""
        bf = self.base_foot[s]
        if span[0] <= 1e-6 or clip.get("plant_at_base"):
            return np.array((bf["pos"].x, bf["pos"].y, bf["lock_z"])), bf["rot"]
        self.fk(clip, span[0])
        a = self.head(LEG[s][2])
        f = self._fwd(s)
        yaw = math.atan2(bf["fwd"].x * f.y - bf["fwd"].y * f.x, bf["fwd"].dot(f))
        rot = self.Q((0.0, 0.0, 1.0), yaw) @ bf["rot"]
        return np.array((a[0], a[1], bf["lock_z"])), rot

    def solve(self, clip, t, locks):
        self.fk(clip, t)
        loop, period = clip.get("loop", False), clip["duration"]
        plan = {}
        for s in ("l", "r"):
            spans = clip.get("plant", {}).get(s, [])
            w = core.plant_weight(spans, t, RAMP_S, loop, period)
            if w > 0:
                span = core.active_span(spans, t, RAMP_S, loop, period)
                lock_pos, lock_rot = locks[(s, span)]
                ft = LEG[s][2]
                fk_pos = self.head(ft)
                fk_rot = self.pb[ft].matrix.to_quaternion()
                target = fk_pos + (lock_pos - fk_pos) * w
                plan[s] = (target, fk_rot.slerp(lock_rot, w), w)
        drop = 0.0
        for s, (target, _r, _w) in plan.items():
            drop = max(drop, core.hip_drop_for_reach(self.head(LEG[s][0]), target, REACH * self.leg_len[s]))
        if drop > 0:
            self.move_hips((0.0, 0.0, -drop))
            self.update()
        for s, (target, rot, _w) in plan.items():
            self.ik(s, target, rot)
        for s in ("l", "r"):
            if s in plan and plan[s][2] >= 1.0:
                continue
            for _ in range(2):
                sole = self.lowest(FOOT_BONES[s])
                if sole >= FOOT_CLEAR_CM - 1e-4:
                    break
                lift = np.array((0.0, 0.0, FOOT_CLEAR_CM - sole + 0.01))
                self.ik(s, self.head(LEG[s][2]) + lift)
        return {n: np.array(self.pb[n].matrix) for n in self.names}


def author_clip(rig, clip):
    locks = {}
    for s, spans in clip.get("plant", {}).items():
        for span in spans:
            locks[(s, tuple(span))] = rig.lock_for(clip, s, span)
    frames = []
    for t in core.frame_times(clip["duration"], FPS):
        frames.append(rig.solve(clip, t, locks))
    if clip.get("loop"):
        frames[-1] = frames[0]  # exact seam
    return frames


# ============================================================ glTF out ====
class GltfConverter:
    """Blender pose matrices -> glTF node-local TRS in the X Bot's node frames."""

    def __init__(self, doc, binary, rig):
        self.skel = glb_io.Skeleton(doc, binary)
        world = self.skel.world(self.skel.rest)
        arm_i = self.skel.index["Armature"]
        inv_arm = np.linalg.inv(world[arm_i])
        self.names = rig.names
        self.rest_b = rig.rest
        self.node_rest = {n: inv_arm @ world[self.skel.index[n]] for n in self.names}
        self.parent = {}
        for n in self.names:
            p = self.skel.parent[self.skel.index[n]]
            self.parent[n] = self.skel.names[p] if self.skel.names[p] in self.node_rest else None
        self.a, self.a_inv = A_G2B, np.linalg.inv(A_G2B)

    def locals(self, mats):
        world = {}
        for n in self.names:
            d = mats[n] @ np.linalg.inv(self.rest_b[n])
            world[n] = self.a_inv @ d @ self.a @ self.node_rest[n]
        out = {}
        for n in self.names:
            p = self.parent[n]
            loc = world[n] if p is None else np.linalg.inv(world[p]) @ world[n]
            out[n] = glb_io.decompose(loc)
        return out

    def check_against(self, mats, anim, t, tol_deg=0.2):
        """Worst rotation error (deg) vs an original clip of the file at time t."""
        ref = self.skel.local_pose(anim, t)
        got = self.locals(mats)
        worst = 0.0
        for n in self.names:
            q_ref = glb_io.decompose(ref[self.skel.index[n]])[1]
            d = abs(float(np.dot(q_ref, got[n][1])))
            worst = max(worst, math.degrees(2 * math.acos(min(1.0, d))))
        return worst


def clip_channels(conv, frames, skel):
    per = [conv.locals(m) for m in frames]
    chans = []
    hips = PREFIX + "Hips"
    for n in conv.names:
        q = np.array([p[n][1] for p in per])
        for i in range(1, len(q)):
            if np.dot(q[i], q[i - 1]) < 0:
                q[i] = -q[i]
        node = skel.index[n]
        chans.append((node, "rotation", q))
        if n == hips:
            chans.append((node, "translation", np.array([p[n][0] for p in per])))
        else:  # bones are rigid: local offsets must stay the node's rest offsets
            rest_t = np.array(skel.nodes[node].get("translation", (0, 0, 0)))
            err = max(float(np.abs(p[n][0] - rest_t).max()) for p in per)
            if err > 1e-2:
                raise RuntimeError("bone %s moved off its rest offset by %.4f cm" % (n, err))
    return chans


def write_outputs(args, doc, binary, clips, frames_by_clip, conv):
    new_doc, new_bin = glb_io.strip_animations(doc, binary)
    if args.no_mesh:
        new_doc = strip_meshes(new_doc)
    skel = conv.skel
    for clip in clips:
        times = core.frame_times(clip["duration"], FPS)
        chans = clip_channels(conv, frames_by_clip[clip["name"]], skel)
        extras = {"contact_time": contact_time(clip), "loop": bool(clip.get("loop")), "events": clip["events"]}
        new_bin = glb_io.add_animation(new_doc, new_bin, clip["name"], times, chans, extras)
    new_doc.setdefault("asset", {})["generator"] = "studio/blender/web/build_clips.py"
    glb = glb_io.write_glb(new_doc, new_bin)
    os.makedirs(args.out_dir, exist_ok=True)
    path = os.path.join(args.out_dir, "clips.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"format": "glb-base64", "data": base64.b64encode(glb).decode("ascii")}, fh,
                  separators=(",", ":"))
    with open(os.path.join(args.work, "clips.glb"), "wb") as fh:
        fh.write(glb)
    return path, len(glb)


def strip_meshes(doc):
    doc = json.loads(json.dumps(doc))
    for n in doc["nodes"]:
        n.pop("mesh", None)
        n.pop("skin", None)
    doc["meshes"], doc["skins"], doc["materials"] = [], [], []
    return doc


def contact_time(clip):
    key = clip.get("contact")
    return None if key is None else float(clip["events"][key])


# ============================================================ measuring ====
def measure(glb_path, clips):
    """Import the delivered GLB in a clean scene and measure every clip (bpy)."""
    bpy = bpy_mod()
    arm, meshes = load_xbot(glb_path)
    ad = arm.animation_data or arm.animation_data_create()
    for tr in list(ad.nla_tracks):
        ad.nla_tracks.remove(tr)
    foot_idx = {}
    for m in meshes:
        names = {g.index: g.name for g in m.vertex_groups}
        idx = [v.index for v in m.data.vertices
               if sum(g.weight for g in v.groups if ("Foot" in names[g.group] or "Toe" in names[g.group])) >= 0.3]
        foot_idx[m.name] = np.array(idx, dtype=np.int64)
    sc = bpy.context.scene
    results = {}
    for clip in clips:
        act = find_action(clip["name"])
        assign_action(arm, act)
        f0 = int(round(act.frame_range[0]))
        n = int(round(clip["duration"] * FPS))
        tracks = {k: [] for k in ("hips", "l_ankle", "l_toe", "r_ankle", "r_toe", "head", "l_end", "r_end")}
        foot_min, body_min, joint_min = 1e9, 1e9, 1e9
        for f in range(n + 1):
            sc.frame_set(f0 + f)
            dg = bpy.context.evaluated_depsgraph_get()
            for m in meshes:
                ev = m.evaluated_get(dg)
                me = ev.to_mesh()
                co = np.empty(len(me.vertices) * 3)
                me.vertices.foreach_get("co", co)
                co = co.reshape(-1, 3)
                mw = np.array(ev.matrix_world)
                z = co @ mw[2, :3] + mw[2, 3]
                body_min = min(body_min, float(z.min()))
                if len(foot_idx[m.name]):
                    foot_min = min(foot_min, float(z[foot_idx[m.name]].min()))
                ev.to_mesh_clear()
            mw = arm.matrix_world

            def wpos(bone):
                return tuple(mw @ arm.pose.bones[PREFIX + bone].head)

            for key, bone in (("hips", "Hips"), ("l_ankle", "LeftFoot"), ("l_toe", "LeftToeBase"),
                              ("r_ankle", "RightFoot"), ("r_toe", "RightToeBase"), ("head", "Head"),
                              ("l_end", "LeftToe_End"), ("r_end", "RightToe_End")):
                tracks[key].append(wpos(bone))
            joint_min = min(joint_min, *(tracks[k][-1][2] for k in
                                         ("l_ankle", "l_toe", "r_ankle", "r_toe", "l_end", "r_end")))
        results[clip["name"]] = summarize(clip, tracks, foot_min, body_min, joint_min)
    return results, arm, meshes


def summarize(clip, tracks, foot_min, body_min, joint_min):
    tr = {k: np.array(v) for k, v in tracks.items()}
    n = len(tr["hips"])
    slides = []
    for s in ("l", "r"):
        for a, b in clip.get("plant", {}).get(s, []):
            fa, fb = int(math.ceil(a * FPS - 1e-6)), int(math.floor(b * FPS + 1e-6))
            fb = min(fb, n - 1)
            if fb <= fa:
                continue
            seg_a = tr[s + "_ankle"][fa:fb + 1] * 100.0
            seg_t = tr[s + "_toe"][fa:fb + 1] * 100.0
            slides.append({"foot": s, "span_s": [a, b], "frames": [fa, fb],
                           "ankle_slide_cm": round(core.horizontal_drift_cm(seg_a), 4),
                           "toe_slide_cm": round(core.horizontal_drift_cm(seg_t), 4)})
    auto = {}
    for s in ("l", "r"):
        pts = [tuple(p) for p in tr[s + "_ankle"]]
        spans = foot_lock_core.planted_spans(pts)
        auto[s] = {"spans": spans, "slide_cm": round(foot_lock_core.slide_cm(pts, spans), 4)}
    hips = tr["hips"]
    horiz = np.linalg.norm(hips[:, :2] - hips[0, :2], axis=1)
    ct = contact_time(clip)
    out = {
        "foot_mesh_min_z_mm": round(foot_min * 1000.0, 3),
        "foot_joint_min_z_mm": round(joint_min * 1000.0, 3),
        "body_mesh_min_z_mm": round(body_min * 1000.0, 3),
        "plant_slide_max_cm": round(max([max(x["ankle_slide_cm"], x["toe_slide_cm"]) for x in slides] or [0.0]), 4),
        "plants": slides,
        "auto_detected_plants": auto,
        "hips_start_z_m": round(float(hips[0, 2]), 4),
        "hips_min_z_m": round(float(hips[:, 2].min()), 4),
        "hips_drop_max_m": round(float(hips[0, 2] - hips[:, 2].min()), 4),
        "hips_travel_max_m": round(float(horiz.max()), 4),
        "hips_travel_end_m": round(float(horiz[-1]), 4),
        "hips_travel_end_vec_game": game_vec(hips[-1] - hips[0]),
    }
    if ct is not None:
        f = min(int(round(ct * FPS)), n - 1)
        spine = tr["head"][f] - hips[f]
        out["at_contact"] = {
            "frame": f, "hips_z_m": round(float(hips[f, 2]), 4),
            "body_pitch_from_horizontal_deg": round(math.degrees(math.asin(
                max(-1.0, min(1.0, spine[2] / np.linalg.norm(spine))))), 2)}
        side = clip.get("strike_foot")
        if side:
            ground0 = np.array([hips[0, 0], hips[0, 1], 0.0])
            out["at_contact"]["strike_toe_pos_game_m"] = game_vec(tr[side + "_toe"][f] - ground0)
            out["at_contact"]["strike_ankle_pos_game_m"] = game_vec(tr[side + "_ankle"][f] - ground0)
    return out


def game_vec(v):
    """Blender world (Z up, char faces -Y) -> game/glTF axes (Y up, faces +Z)."""
    return [round(float(v[0]), 4), round(float(v[2]), 4), round(float(-v[1]), 4)]


def qa_failures(clip, r):
    fails = []
    if r["foot_mesh_min_z_mm"] < LIMITS["foot_min_mm"] or r["foot_joint_min_z_mm"] < LIMITS["foot_min_mm"]:
        fails.append("foot below floor")
    if r["plant_slide_max_cm"] >= LIMITS["slide_cm"]:
        fails.append("planted foot slides")
    if not clip.get("travel_axis") and r["hips_travel_max_m"] * 1000.0 > LIMITS["in_place_travel_mm"]:
        fails.append("in-place clip travels")
    if r["hips_travel_max_m"] > LIMITS["travel_m"]:
        fails.append("travel over limit")
    return fails


def write_meta(args, clips, results, glb_size, json_size):
    meta = {
        "format": 1, "fps": FPS, "generator": "studio/blender/web/build_clips.py",
        "skeleton": "Mixamo X Bot (mixamorig:* nodes, same node frames as player.json)",
        "axes": "game/glTF: +Y up, character faces +Z, +X is the character's left; metres",
        "glb_bytes": glb_size, "json_bytes": json_size,
        "notes": [
            "Hips (pelvis) XY stays at the idle spot in every clip except gk_dive_left/right, "
            "which carry sideways root travel in Hips.position; loadPlayerAsset() zeroes Hips X/Z "
            "for player.json clips - do not do that for the dives, or move the root by root_travel instead.",
            "Clips start from idle frame 0; one-shots end near idle except slide_tackle, gk_dive_* "
            "(on the ground) and gk_catch (holding the ball).",
        ],
        "clips": [],
    }
    for clip in clips:
        r = results[clip["name"]]
        travel = None
        if clip.get("travel_axis"):
            travel = {"axis": clip["travel_axis"], "max_m": r["hips_travel_max_m"], "end_m": r["hips_travel_end_m"],
                      "end_vec_game_m": r["hips_travel_end_vec_game"]}
        meta["clips"].append({
            "name": clip["name"], "duration": clip["duration"],
            "frames": int(round(clip["duration"] * FPS)) + 1, "loop": bool(clip.get("loop")),
            "contact_time": contact_time(clip), "contact_event": clip.get("contact"),
            "events": clip["events"], "strike_foot": clip.get("strike_foot"),
            "in_place": not clip.get("travel_axis"), "root_travel": travel,
            "hips_drop_max_m": r["hips_drop_max_m"],
            "planted": {s: [list(sp) for sp in v] for s, v in clip.get("plant", {}).items()},
            "mirror_of": clip.get("mirror_of"),
            "qa": {k: r[k] for k in ("foot_mesh_min_z_mm", "foot_joint_min_z_mm", "body_mesh_min_z_mm",
                                     "plant_slide_max_cm", "hips_travel_max_m")},
            "at_contact": r.get("at_contact"),
        })
    path = os.path.join(args.out_dir, "clips_meta.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    return path


# ============================================================ rendering ====
def render_sheet(arm, meshes, clips_by_name, results, out_png, work, sheet_rows=None):
    bpy = bpy_mod()
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light, sh.color_type = "STUDIO", "MATERIAL"
    sh.show_shadows, sh.shadow_intensity = True, 0.45
    sh.show_cavity = True
    sc.display.light_direction = (0.35, -0.45, 0.82)
    world = bpy.data.worlds.new("bg")
    world.color = (0.86, 0.89, 0.93)
    sc.world = world
    cw, ch = 330, 380
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = cw, ch, 100
    sc.render.film_transparent = False
    colors = {"Beta_Joints_MAT": (0.12, 0.12, 0.14, 1.0)}
    for m in meshes:
        for slot in m.material_slots:
            if slot.material:
                slot.material.diffuse_color = colors.get(slot.material.name, (0.78, 0.45, 0.38, 1.0))
    floor_mat = bpy.data.materials.new("floor")
    floor_mat.diffuse_color = (0.42, 0.62, 0.40, 1.0)
    bpy.ops.mesh.primitive_plane_add(size=12.0, location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.data.materials.append(floor_mat)
    cam_d = bpy.data.cameras.new("cam")
    cam_d.type = "ORTHO"
    cam = bpy.data.objects.new("cam", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    txt_mat = bpy.data.materials.new("txt")
    txt_mat.diffuse_color = (0.05, 0.05, 0.08, 1.0)
    hot_mat = bpy.data.materials.new("hot")
    hot_mat.diffuse_color = (0.85, 0.1, 0.1, 1.0)
    font = bpy.data.curves.new("label", "FONT")
    label = bpy.data.objects.new("label", font)
    sc.collection.objects.link(label)
    label.parent = cam
    font.materials.append(txt_mat)
    tmp = os.path.join(work, "sheet")
    os.makedirs(tmp, exist_ok=True)
    rows = []
    for name, times, cdir, ortho, zc in (sheet_rows or SHEET):
        clip = clips_by_name[name]
        act = find_action(name)
        assign_action(arm, act)
        f0 = int(round(act.frame_range[0]))
        xs, ys = [], []
        for t in times:
            sc.frame_set(f0 + int(round(t * FPS)))
            h = arm.matrix_world @ arm.pose.bones[PREFIX + "Hips"].head
            xs.append(h.x)
            ys.append(h.y)
        target = np.array([(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, zc])
        d = np.array(cdir) / np.linalg.norm(cdir)
        place_camera(cam, target, d, ortho)
        cam_d.ortho_scale = ortho
        aspect = cw / ch
        label.location = (-ortho * aspect / 2 + 0.04 * ortho, ortho / 2 - 0.075 * ortho, -1.0)
        font.size = 0.052 * ortho
        cells = []
        ct = contact_time(clip)
        for t in times:
            sc.frame_set(f0 + int(round(t * FPS)))
            hit = ct is not None and abs(t - ct) < 1e-6
            font.body = "%s  %.2fs%s" % (name, t, "  CONTACT" if hit else "")
            font.materials[0] = hot_mat if hit else txt_mat
            path = os.path.join(tmp, "%s_%03d.png" % (name, int(round(t * 1000))))
            sc.render.filepath = path
            bpy.ops.render.render(write_still=True)
            cells.append(load_pixels(path))
        rows.append(np.concatenate(cells, axis=1))
    sheet = np.concatenate(rows[::-1], axis=0)  # Blender pixels are bottom-up
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    img = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0], alpha=True)
    img.pixels.foreach_set(sheet.astype(np.float32).ravel())
    img.filepath_raw = out_png
    img.file_format = "PNG"
    img.save()
    return out_png, sheet.shape[1], sheet.shape[0]


def place_camera(cam, target, d, ortho):
    from mathutils import Vector  # noqa: PLC0415
    loc = Vector(tuple(target + d * 12.0))
    cam.location = loc
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = (Vector(tuple(target)) - loc).to_track_quat("-Z", "Y")
    cam.data.clip_end = 40.0


def load_pixels(path):
    bpy = bpy_mod()
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, 4)


# ================================================================= main ====
def maybe_reexec_with_display(args):
    if args.no_render or os.environ.get("DISPLAY") or os.environ.get("BUILD_CLIPS_XVFB"):
        return
    xvfb = shutil.which("xvfb-run")
    if not xvfb:
        log("no DISPLAY and no xvfb-run: Workbench may fail to render (use --no-render)")
        return
    os.environ["BUILD_CLIPS_XVFB"] = "1"
    cmd = [xvfb, "-a", "-s", "-screen 0 1280x1024x24", sys.executable, os.path.abspath(__file__)] + sys.argv[1:]
    log("re-running under xvfb-run for the Workbench render")
    os.execv(xvfb, cmd)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    maybe_reexec_with_display(args)
    os.makedirs(args.work, exist_ok=True)
    glb_path = os.path.join(args.work, "xbot.glb")
    with open(args.player, encoding="utf-8") as fh:
        src = base64.b64decode(json.load(fh)["data"])
    with open(glb_path, "wb") as fh:
        fh.write(src)
    doc, binary = glb_io.read_glb(src)

    clips = clip_poses.clips()
    if args.only:
        clips = [c for c in clips if c["name"] in args.only]
    arm, meshes = load_xbot(glb_path)
    rig = Rig(arm, meshes)
    conv = GltfConverter(doc, binary, rig)
    err = conv.check_against({n: np.array(rig.pb[n].matrix) for n in rig.names}, "idle", 0.0)
    log("node-frame check vs player.json idle t=0: worst %.4f deg" % err)
    if err > 0.2:
        raise SystemExit("glTF conversion does not reproduce the idle clip (%.3f deg)" % err)

    frames_by_clip = {}
    for clip in clips:
        frames_by_clip[clip["name"]] = author_clip(rig, clip)
        log("authored %-14s %d frames" % (clip["name"], len(frames_by_clip[clip["name"]])))
    out_path, glb_size = write_outputs(args, doc, binary, clips, frames_by_clip, conv)
    json_size = os.path.getsize(out_path)
    log("wrote %s (GLB %.2f MB, JSON %.2f MB)" % (out_path, glb_size / 1e6, json_size / 1e6))

    results, arm2, meshes2 = measure(os.path.join(args.work, "clips.glb"), clips)
    meta_path = write_meta(args, clips, results, glb_size, json_size)
    failures = {}
    for clip in clips:
        r = results[clip["name"]]
        f = qa_failures(clip, r)
        if f:
            failures[clip["name"]] = f
        log("%-14s foot min %7.3f mm (joints %7.3f)  body min %7.1f mm  slide %.4f cm  hips drop %.3f m  "
            "travel %.3f m %s" % (clip["name"], r["foot_mesh_min_z_mm"], r["foot_joint_min_z_mm"],
                                  r["body_mesh_min_z_mm"], r["plant_slide_max_cm"], r["hips_drop_max_m"],
                                  r["hips_travel_max_m"], "FAIL " + ",".join(f) if f else "ok"))
    report = {"limits": LIMITS, "clips": results, "failures": failures,
              "clips_json": out_path, "meta": meta_path, "glb_bytes": glb_size, "json_bytes": json_size}
    if not args.no_render:
        names = {c["name"]: c for c in clips}
        if all(row[0] in names for row in SHEET):
            png, w, h = render_sheet(arm2, meshes2, names, results, args.preview, args.work)
            report["preview"] = {"path": png, "size": [w, h]}
            log("contact sheet %s (%dx%d)" % (png, w, h))
        else:
            log("contact sheet skipped (needs %s)" % ", ".join(r[0] for r in SHEET))
    with open(os.path.join(args.work, "clips_report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    if json_size >= 3 * 1000 * 1000:
        failures["_file"] = ["clips.json is %.2f MB (limit 3 MB)" % (json_size / 1e6)]
    if failures:
        log("QA FAILED: %s" % failures)
        sys.exit(1)
    log("QA ok")


if __name__ == "__main__":
    main()
