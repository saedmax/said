"""Offline checks for the Unreal editor scripts (no editor needed).

1. Every script compiles.
2. The small scripts run end to end against a mock `unreal` module, which
   catches NameErrors, bad imports and broken control flow before a PC run.
3. If the engine's generated API stub is present at studio/ue_stub/unreal.py
   (copy it from <Project>/Intermediate/PythonStub/unreal.py), every
   `unreal.<Name>` the scripts use must exist in it. Skipped otherwise.
"""
import ast
import glob
import os
import runpy
import sys
import types
from unittest import mock

import pytest

STUDIO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UE_SCRIPTS = sorted(glob.glob(os.path.join(STUDIO, "football-anim", "*.py")))
UE_SCRIPTS = [p for p in UE_SCRIPTS if "import unreal" in open(p, encoding="utf-8").read()]
STUB = os.path.join(STUDIO, "ue_stub", "unreal.py")


def test_found_the_unreal_scripts():
    names = {os.path.basename(p) for p in UE_SCRIPTS}
    assert {"author_football_anims.py", "ue_fbx_roundtrip.py", "ue_import_data_tables.py"} <= names


@pytest.mark.parametrize("path", UE_SCRIPTS, ids=os.path.basename)
def test_script_compiles(path):
    compile(open(path, encoding="utf-8").read(), path, "exec")


def fake_unreal(project_saved):
    u = mock.MagicMock(name="unreal")
    u.Paths.project_saved_dir.return_value = project_saved
    u.EditorAssetLibrary.list_assets.return_value = [
        "/Game/WaterBalloon/Football/Anims/A_FB_Receive_R.A_FB_Receive_R",
        "/Game/WaterBalloon/Football/Anims/A_FB_Dribble_R.A_FB_Dribble_R",
    ]
    u.AnimSequence = type("AnimSequence", (), {})
    u.load_asset.side_effect = lambda p: u.AnimSequence() if "/Anims/" in p else mock.MagicMock()
    u.Exporter.run_asset_export_task.return_value = True
    return u


def run_script(name, argv, u):
    with mock.patch.dict(sys.modules, {"unreal": u}), mock.patch.object(sys, "argv", argv):
        runpy.run_path(os.path.join(STUDIO, "football-anim", name), run_name="__main__")


def test_fbx_roundtrip_export_skips_run_loop(tmp_path):
    u = fake_unreal(str(tmp_path))
    run_script("ue_fbx_roundtrip.py", ["x", "export"], u)
    # Dribble_R is in SKIP, so only Receive_R is exported.
    assert u.Exporter.run_asset_export_task.call_count == 1
    logged = " ".join(c.args[0] for c in u.log.call_args_list)
    assert "exported 1 clips" in logged


def test_fbx_roundtrip_import_builds_one_task_per_fbx(tmp_path):
    out = tmp_path / "FBAnimFBX" / "out"
    out.mkdir(parents=True)
    for n in ("A_FB_Receive_R.fbx", "A_FB_Pass_R.fbx", "foot_lock_report.txt"):
        (out / n).write_text("x")
    u = fake_unreal(str(tmp_path))
    run_script("ue_fbx_roundtrip.py", ["x", "import"], u)
    tasks = u.AssetToolsHelpers.get_asset_tools.return_value.import_asset_tasks.call_args.args[0]
    assert len(tasks) == 2


def test_import_data_tables_reports_missing_csv(tmp_path):
    u = fake_unreal(str(tmp_path))
    run_script("ue_import_data_tables.py", ["x"], u)
    logged = " ".join(c.args[0] for c in u.log.call_args_list)
    assert "DT_FB_ClipEvents" in logged and "DT_FB_PassTable" in logged


def _unreal_attrs(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    return {n.attr for n in ast.walk(tree)
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "unreal"}


@pytest.mark.skipif(not os.path.exists(STUB), reason="no UE API stub at studio/ue_stub/unreal.py")
@pytest.mark.parametrize("path", UE_SCRIPTS, ids=os.path.basename)
def test_unreal_names_exist_in_engine_stub(path):
    stub = ast.parse(open(STUB, encoding="utf-8").read())
    defined = {n.name for n in stub.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
    defined |= {t.id for n in stub.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    missing = sorted(_unreal_attrs(path) - defined)
    assert missing == [], "not in UE API: %s" % missing
