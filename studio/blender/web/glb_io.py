"""Minimal GLB (glTF 2.0 binary) reader/writer plus a numpy skeleton sampler.

No Blender needed: build_clips.py uses it to write the clip GLB, and the
pytest suite uses it to check the delivered clips (forward kinematics and
linear-blend skinning of the X Bot feet straight from the file).
"""

import base64
import json
import struct

import numpy as np

GLB_MAGIC, CHUNK_JSON, CHUNK_BIN = 0x46546C67, 0x4E4F534A, 0x004E4942
COMP = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


# ------------------------------------------------------------------ I/O ----
def read_glb(data):
    magic, _ver, _length = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC:
        raise ValueError("not a GLB")
    off, doc, binary = 12, None, b""
    while off < len(data):
        clen, ctype = struct.unpack_from("<II", data, off)
        chunk = data[off + 8: off + 8 + clen]
        if ctype == CHUNK_JSON:
            doc = json.loads(chunk.decode("utf-8"))
        elif ctype == CHUNK_BIN:
            binary = bytes(chunk)
        off += 8 + clen
    return doc, binary


def write_glb(doc, binary):
    doc = dict(doc)
    doc["buffers"] = [{"byteLength": len(binary)}]
    js = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    js += b" " * (-len(js) % 4)
    binary = binary + b"\0" * (-len(binary) % 4)
    total = 12 + 8 + len(js) + 8 + len(binary)
    return (struct.pack("<III", GLB_MAGIC, 2, total) + struct.pack("<II", len(js), CHUNK_JSON) + js
            + struct.pack("<II", len(binary), CHUNK_BIN) + binary)


def load_json_glb(path):
    """{"data": base64 GLB} file (player.json / clips.json) -> (doc, bin)."""
    with open(path, encoding="utf-8") as fh:
        wrapper = json.load(fh)
    return read_glb(base64.b64decode(wrapper["data"]))


def accessor(doc, binary, idx):
    acc = doc["accessors"][idx]
    bv = doc["bufferViews"][acc["bufferView"]]
    n = NCOMP[acc["type"]]
    dtype = np.dtype(COMP[acc["componentType"]])
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride", 0)
    count = acc["count"]
    if stride and stride != n * dtype.itemsize:
        raw = np.frombuffer(binary, np.uint8, count * stride, start).reshape(count, stride)
        arr = raw[:, : n * dtype.itemsize].copy().view(dtype)
    else:
        arr = np.frombuffer(binary, dtype, count * n, start).copy()
    arr = arr.reshape(count, n) if n > 1 else arr
    if acc.get("normalized"):
        arr = arr.astype(np.float64) / np.iinfo(dtype).max
    return arr


# ---------------------------------------------------- strip / append ----
def strip_animations(doc, binary):
    """Copy of the document without animations (and without their data)."""
    keep_acc = set()
    for mesh in doc.get("meshes", []):
        for prim in mesh["primitives"]:
            keep_acc |= set(prim["attributes"].values())
            if "indices" in prim:
                keep_acc.add(prim["indices"])
            for tgt in prim.get("targets", []):
                keep_acc |= set(tgt.values())
    for skin in doc.get("skins", []):
        if "inverseBindMatrices" in skin:
            keep_acc.add(skin["inverseBindMatrices"])
    keep_acc = sorted(keep_acc)
    new = {k: v for k, v in doc.items() if k not in ("animations", "accessors", "bufferViews", "buffers")}
    new = json.loads(json.dumps(new))
    out, bviews, accs, acc_map = bytearray(), [], [], {}
    for old in keep_acc:
        acc = dict(doc["accessors"][old])
        bv = doc["bufferViews"][acc["bufferView"]]
        out += b"\0" * (-len(out) % 4)
        nbv = {"buffer": 0, "byteOffset": len(out), "byteLength": bv["byteLength"]}
        for key in ("byteStride", "target"):
            if key in bv:
                nbv[key] = bv[key]
        s = bv.get("byteOffset", 0)
        out += binary[s: s + bv["byteLength"]]
        acc["bufferView"] = len(bviews)
        bviews.append(nbv)
        acc_map[old] = len(accs)
        accs.append(acc)
    for mesh in new.get("meshes", []):
        for prim in mesh["primitives"]:
            prim["attributes"] = {k: acc_map[v] for k, v in prim["attributes"].items()}
            if "indices" in prim:
                prim["indices"] = acc_map[prim["indices"]]
            prim["targets"] = [{k: acc_map[v] for k, v in t.items()} for t in prim.get("targets", [])]
            if not prim["targets"]:
                del prim["targets"]
    for skin in new.get("skins", []):
        if "inverseBindMatrices" in skin:
            skin["inverseBindMatrices"] = acc_map[skin["inverseBindMatrices"]]
    new["accessors"], new["bufferViews"], new["animations"] = accs, bviews, []
    return new, bytes(out)


def _push(doc, out, arr, gltf_type, minmax=False):
    arr = np.ascontiguousarray(arr, dtype=np.float32)
    out += b"\0" * (-len(out) % 4)
    doc["bufferViews"].append({"buffer": 0, "byteOffset": len(out), "byteLength": arr.nbytes})
    out += arr.tobytes()
    acc = {"bufferView": len(doc["bufferViews"]) - 1, "componentType": 5126,
           "count": int(arr.shape[0]), "type": gltf_type}
    if minmax:
        acc["min"] = [float(arr.min())]
        acc["max"] = [float(arr.max())]
    doc["accessors"].append(acc)
    return len(doc["accessors"]) - 1


def add_animation(doc, binary, name, times, channels, extras=None):
    """channels: [(node_index, "rotation"|"translation"|"scale", values (n, k))].

    A channel whose values never change is stored as a single key, which glTF
    and three.js treat as a constant (keeps the file small).
    """
    out = bytearray(binary)
    times = np.asarray(times, dtype=np.float32)
    t_full = _push(doc, out, times, "SCALAR", True)
    t_one = _push(doc, out, times[:1], "SCALAR", True)
    anim = {"name": name, "channels": [], "samplers": []}
    for node, path, values in channels:
        values = np.asarray(values, dtype=np.float64)
        const = np.allclose(values, values[0], atol=1e-6)
        vals = values[:1] if const else values
        out_idx = _push(doc, out, vals, "VEC4" if path == "rotation" else "VEC3")
        anim["samplers"].append({"input": t_one if const else t_full, "output": out_idx,
                                 "interpolation": "LINEAR"})
        anim["channels"].append({"sampler": len(anim["samplers"]) - 1,
                                 "target": {"node": node, "path": path}})
    if extras:
        anim["extras"] = extras
    doc["animations"].append(anim)
    return bytes(out)


# ------------------------------------------------------------ math ----
def quat_to_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def mat_to_quat(m):
    """3x3 rotation -> (x, y, z, w), w >= 0."""
    t = np.trace(m)
    if t > 0:
        s = np.sqrt(t + 1.0) * 2
        q = [(m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, 0.25 * s]
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = np.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = [0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[2, 1] - m[1, 2]) / s]
    elif m[1, 1] > m[2, 2]:
        s = np.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = [(m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s, (m[0, 2] - m[2, 0]) / s]
    else:
        s = np.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = [(m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s, (m[1, 0] - m[0, 1]) / s]
    q = np.array(q)
    q /= np.linalg.norm(q)
    return q if q[3] >= 0 else -q


def trs_matrix(t=None, r=None, s=None):
    m = np.eye(4)
    rot = quat_to_mat(r) if r is not None else np.eye(3)
    sc = np.asarray(s if s is not None else (1, 1, 1), dtype=np.float64)
    m[:3, :3] = rot * sc
    if t is not None:
        m[:3, 3] = t
    return m


def node_local(node):
    if "matrix" in node:
        return np.array(node["matrix"], dtype=np.float64).reshape(4, 4).T
    return trs_matrix(node.get("translation"), node.get("rotation"), node.get("scale"))


def decompose(m):
    """4x4 -> translation, quaternion (x, y, z, w), scale."""
    t = m[:3, 3].copy()
    s = np.linalg.norm(m[:3, :3], axis=0)
    return t, mat_to_quat(m[:3, :3] / s), s


# ------------------------------------------------------ skeleton sampler ----
class Skeleton:
    """Forward kinematics of a glTF node tree, metres, glTF axes (Y up)."""

    def __init__(self, doc, binary):
        self.doc, self.bin = doc, binary
        self.nodes = doc["nodes"]
        self.names = [n.get("name", str(i)) for i, n in enumerate(self.nodes)]
        self.index = {n: i for i, n in enumerate(self.names)}
        self.parent = [-1] * len(self.nodes)
        for i, n in enumerate(self.nodes):
            for c in n.get("children", []):
                self.parent[c] = i
        self.order, seen = [], set()

        def visit(i):
            if i in seen:
                return
            if self.parent[i] >= 0:
                visit(self.parent[i])
            seen.add(i)
            self.order.append(i)

        for i in range(len(self.nodes)):
            visit(i)
        self.rest = [node_local(n) for n in self.nodes]
        self.anims = {a["name"]: a for a in doc.get("animations", [])}

    def duration(self, name):
        anim = self.anims[name]
        return max(float(accessor(self.doc, self.bin, s["input"]).max()) for s in anim["samplers"])

    def times(self, name):
        anim = self.anims[name]
        return max((accessor(self.doc, self.bin, s["input"]) for s in anim["samplers"]), key=len)

    def local_pose(self, name, t):
        """Per-node local 4x4 matrices of clip `name` at time t (linear/slerp)."""
        trs = {i: [n.get("translation"), n.get("rotation"), n.get("scale")] for i, n in enumerate(self.nodes)
               if "matrix" not in n}
        anim = self.anims[name] if name else {"channels": [], "samplers": []}
        for ch in anim["channels"]:
            smp = anim["samplers"][ch["sampler"]]
            ts = accessor(self.doc, self.bin, smp["input"])
            vs = accessor(self.doc, self.bin, smp["output"]).astype(np.float64)
            vs = vs.reshape(len(ts), -1)
            if len(ts) == 1 or t <= ts[0]:
                v = vs[0]
            elif t >= ts[-1]:
                v = vs[-1]
            else:
                k = int(np.searchsorted(ts, t) - 1)
                a = (t - ts[k]) / (ts[k + 1] - ts[k])
                v0, v1 = vs[k], vs[k + 1]
                if ch["target"]["path"] == "rotation":
                    if np.dot(v0, v1) < 0:
                        v1 = -v1
                    v = v0 + (v1 - v0) * a
                    v /= np.linalg.norm(v)
                else:
                    v = v0 + (v1 - v0) * a
            slot = {"translation": 0, "rotation": 1, "scale": 2}[ch["target"]["path"]]
            trs[ch["target"]["node"]][slot] = v
        out = list(self.rest)
        out = [trs_matrix(*trs[i]) if i in trs else self.rest[i] for i in range(len(self.nodes))]
        return out

    def world(self, local):
        w = [None] * len(self.nodes)
        for i in self.order:
            p = self.parent[i]
            w[i] = local[i] if p < 0 else w[p] @ local[i]
        return w

    def world_pose(self, name, t):
        return self.world(self.local_pose(name, t))


def foot_vertices(doc, binary, skel, bone_keys=("Foot", "Toe"), min_weight=0.3):
    """Skinned foot vertices of every skinned mesh: list of (positions, joints, weights, skin)."""
    out = []
    for ni, node in enumerate(doc["nodes"]):
        if "mesh" not in node or "skin" not in node:
            continue
        skin = doc["skins"][node["skin"]]
        jnames = [skel.names[j] for j in skin["joints"]]
        foot_j = [k for k, n in enumerate(jnames) if any(b in n for b in bone_keys)]
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            pos = accessor(doc, binary, prim["attributes"]["POSITION"]).astype(np.float64)
            jo = accessor(doc, binary, prim["attributes"]["JOINTS_0"]).astype(np.int64)
            we = accessor(doc, binary, prim["attributes"]["WEIGHTS_0"]).astype(np.float64)
            fw = np.zeros(len(pos))
            for k in foot_j:
                fw += np.where(jo == k, we, 0).sum(axis=1)
            sel = fw >= min_weight
            out.append((ni, pos[sel], jo[sel], we[sel], skin))
    return out


def skin_positions(doc, binary, skel, world, verts):
    """Linear-blend-skinned world positions (metres, glTF axes) of `verts`."""
    res = []
    for ni, pos, jo, we, skin in verts:
        ibm = accessor(doc, binary, skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
        mesh_w = world[ni]
        jm = np.stack([world[j] for j in skin["joints"]]) @ ibm  # joint matrices in world
        inv_mesh = np.linalg.inv(mesh_w)
        jm = np.einsum("ij,njk->nik", inv_mesh, jm)  # glTF: joint matrices relative to mesh node
        ph = np.concatenate([pos, np.ones((len(pos), 1))], axis=1)
        acc = np.zeros_like(ph)
        for k in range(4):
            acc += we[:, k:k + 1] * np.einsum("nij,nj->ni", jm[jo[:, k]], ph)
        res.append((mesh_w @ acc.T).T[:, :3])
    return np.concatenate(res) if res else np.zeros((0, 3))
