"""pytest test_stadium.py  (needs the bpy venv: python3.11 + bpy 4.4 + pillow)."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

import stadium_layout as L

HERE = Path(__file__).parent


def _build(tmp):
    subprocess.check_call([sys.executable, str(HERE / "build_stadium.py"), str(tmp), "--no-render"],
                          stdout=subprocess.DEVNULL)
    return json.loads((tmp / "stadium_report.json").read_text())


def test_pitch_texture_has_halfway_line_and_grass(tmp_path):
    subprocess.check_call([sys.executable, str(HERE / "stadium_textures.py"), str(tmp_path)],
                          stdout=subprocess.DEVNULL)
    img = np.asarray(Image.open(tmp_path / "T_FB_Pitch.png")).astype(int)
    h, w, _ = img.shape
    assert (w, h) == (2048, 1024)
    assert img[h // 4, w // 2].min() > 200                    # halfway line is white
    g = img[h // 4, w // 2 + 200]
    assert g[1] > g[0] and g[1] > g[2]                       # grass is green
    net = np.asarray(Image.open(tmp_path / "T_FB_Net.png"))
    assert net.shape[2] == 4 and 0 < (net[..., 3] > 128).mean() < 0.3


def test_meshes_match_game_dimensions(tmp_path):
    r = _build(tmp_path)["assets"]
    b = r["SM_FB_GoalFrame"]["bounds_m"]
    # posts: inner faces at +/-1.6 m -> outer at 1.6 + 2r; crossbar underside 1.6 m
    assert abs(b[1][1] - (L.GOAL_HALF_MOUTH + 2 * L.POST_R)) < 1e-3
    assert abs(b[2][1] - (L.GOAL_HEIGHT + 2 * L.POST_R)) < 1e-3
    p = r["SM_FB_Pitch"]["bounds_m"]
    assert p[0] == [-L.BOARD_X, L.BOARD_X] and p[1] == [-L.BOARD_Y, L.BOARD_Y] and p[2] == [0, 0]
    assert r["SM_FB_AdBoards"]["collision_boxes"] == 4
    assert r["SM_FB_GoalNet"]["materials"] == ["M_FB_Net"]
    assert r["SM_FB_Stands_LOD1"]["tris"] < r["SM_FB_Stands"]["tris"]
    for name in ("SM_FB_Pitch", "SM_FB_AdBoards", "SM_FB_GoalFrame", "SM_FB_Stands"):
        assert (tmp_path / f"{name}.fbx").stat().st_size > 1000
