import sys, types, math
sys.modules["unreal"] = u = types.SimpleNamespace()
u.log = print; u.log_error = print; u.log_warning = print
u.Paths = types.SimpleNamespace(project_saved_dir=lambda: "/tmp")
class Seq:
    def __init__(s, name, n, lag): s.name, s.n, s.lag = name, n, lag
assets = {"/Game/WaterBalloon/Football/Anims/A_FB_X": Seq("orig", 22, 0),
          "/Game/WaterBalloon/Football/AnimsBlender/_raw/A_FB_X_BLraw.A_FB_X_BLraw": Seq("raw", 23, 1)}
u.load_asset = lambda p: assets[p]
u.AnimationLibrary = types.SimpleNamespace(get_num_frames=lambda s: s.n)
deleted = []
u.EditorAssetLibrary = types.SimpleNamespace(does_asset_exist=lambda p: False, delete_asset=deleted.append)
A = types.ModuleType("author_football_anims")
def sample_base(seq, f):
    k = max(0, f - seq.lag)  # raw lags the original by one frame
    q = (0, 0, math.sin(k * 0.1), math.cos(k * 0.1))
    d = {b: {"lp": (k, 0, 0), "lr": q, "ls": (1, 1, 1)} for b in ("pelvis", "head", "foot_l")}
    return list(d), d
A.sample_base = sample_base
A.clip_info = lambda s: (s.n, 30.0)
out = {}
A.write_clip = lambda base, path, tracks, fps, n, ch: out.update(base=base, path=path, tracks=tracks, n=n)
sys.modules["author_football_anims"] = A
sys.path.insert(0, "/mnt/project-files/football-anim")
import ue_fbx_roundtrip as R
name = R.rebuild_on_original("A_FB_X", "/Game/WaterBalloon/Football/AnimsBlender/_raw/A_FB_X_BLraw.A_FB_X_BLraw")
pos = out["tracks"]["pelvis"][0]
assert name == "A_FB_X_BL" and out["n"] == 22 and len(pos) == 23, (name, out["n"], len(pos))
assert [p[0] for p in pos] == list(range(23)), pos[:4]
assert out["base"].endswith("/Anims/A_FB_X")
print("rebuild test ok: shift found, 23 keys aligned to original")
