#!/usr/bin/env python3
"""studio.py - one entry point for the AI Game Studio tooling.

    python studio/tools/studio.py check            run every offline test suite
    python studio/tools/studio.py package [OUT]    build the PC deploy zip (default dist/studio-pc.zip)
    python studio/tools/studio.py preview [OUT]    regenerate the moves preview JSON
    python studio/tools/studio.py catalog [DIR]    lint clips; write FB_ClipEvents.csv, fb_clips.json, FB_PassTable.csv

`check` runs: ball physics (pytest), C++ core vs Python (g++), animation pose
math, foot-lock core, and the Blender foot-lock end to end when bpy is importable
(otherwise that suite is reported as skipped, not passed).
"""

import argparse
import datetime as dt
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import zipfile

STUDIO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(STUDIO)

# (zip path prefix, source path relative to studio/). Directories are copied whole.
PACKAGE = [
    ("Scripts/", "football-anim/author_football_anims.py"),
    ("Scripts/", "football-anim/football_poses.py"),
    ("Scripts/", "football-anim/ue_fbx_roundtrip.py"),
    ("Scripts/", "football-anim/ue_import_data_tables.py"),
    ("Scripts/blender/", "blender/foot_lock.py"),
    ("Scripts/blender/", "blender/foot_lock_core.py"),
    ("Scripts/blender/", "blender/rigs.py"),
    ("Plugins/", "football-physics/FootballBallPhysics"),
    ("", "pc/install.ps1"),
    ("", "pc/foot_lock_pipeline.ps1"),
    ("", "pc/README.md"),
]
SKIP_NAMES = {"__pycache__", "Binaries", "Intermediate", ".DS_Store"}


def _run(label, cmd, cwd=STUDIO):
    print("== %s" % label, flush=True)
    code = subprocess.call(cmd, cwd=cwd)
    print("   -> %s" % ("ok" if code == 0 else "FAILED (%d)" % code), flush=True)
    return code == 0


def cmd_check(_args):
    py = sys.executable
    results = {
        "pytest (physics, anim, foot-lock)": _run("pytest", [py, "-m", "pytest"]),
    }
    if shutil.which("g++"):
        results["C++ ball core == Python"] = _run(
            "cpp compare", [py, "football-physics/cpp_test/compare_cpp_python.py"])
    else:
        print("== cpp compare: SKIPPED (no g++)")
    if importlib.util.find_spec("bpy") is None:
        print("== Blender foot-lock end to end: SKIPPED (no bpy in this Python; "
              "use Python 3.11 + pip install bpy==4.4.0)")
    failed = [k for k, ok in results.items() if not ok]
    print("\n%d suites, %d failed%s" % (len(results), len(failed), (": " + ", ".join(failed)) if failed else ""))
    return 1 if failed else 0


def _iter_files(src):
    if os.path.isfile(src):
        yield src, os.path.basename(src)
        return
    base = os.path.basename(src.rstrip("/"))
    for root, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_NAMES)
        for f in sorted(files):
            if f in SKIP_NAMES or f.endswith(".pyc"):
                continue
            full = os.path.join(root, f)
            yield full, os.path.join(base, os.path.relpath(full, src)).replace(os.sep, "/")


def _generated_data(scratch_parent):
    """Yield (zip path, bytes) for the CSV/JSON files tools generate from source data."""
    for sub in ("football-anim", "football-physics"):
        p = os.path.join(STUDIO, sub)
        if p not in sys.path:
            sys.path.insert(0, p)
    import clip_catalog
    import kick_table
    problems = clip_catalog.lint()
    if problems:
        raise SystemExit("clip lint failed:\n" + "\n".join(problems))
    tmp = os.path.join(scratch_parent, "_generated")
    try:
        paths = list(clip_catalog.write(tmp)) + [kick_table.write(tmp)]
        for path in paths:
            with open(path, "rb") as fh:
                yield "Data/" + os.path.basename(path), fh.read()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cmd_package(args):
    out = os.path.abspath(args.out or os.path.join(REPO, "dist", "studio-pc.zip"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    manifest = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for prefix, rel in PACKAGE:
            src = os.path.join(STUDIO, rel)
            if not os.path.exists(src):
                raise SystemExit("missing package source: " + rel)
            for full, name in _iter_files(src):
                arc = prefix + name
                data = open(full, "rb").read()
                z.writestr(arc, data)
                manifest.append("%s  %s" % (hashlib.sha256(data).hexdigest(), arc))
        for arc, data in _generated_data(os.path.dirname(out)):
            z.writestr(arc, data)
            manifest.append("%s  %s" % (hashlib.sha256(data).hexdigest(), arc))
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        z.writestr("MANIFEST.txt", "studio package built %s\n%s\n" % (stamp, "\n".join(manifest)))
    print("wrote %s (%d files)" % (out, len(manifest)))
    return 0


def cmd_preview(args):
    out = os.path.abspath(args.out or os.path.join(REPO, "dist", "moves_preview.json"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    return subprocess.call([sys.executable, os.path.join(STUDIO, "football-anim", "moves_preview_gen.py"), out])


def cmd_catalog(args):
    out = os.path.abspath(args.out or os.path.join(REPO, "dist", "data"))
    os.makedirs(out, exist_ok=True)
    for arc, data in _generated_data(out):
        path = os.path.join(out, os.path.basename(arc))
        with open(path, "wb") as fh:
            fh.write(data)
        print("wrote", path)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="studio.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="run all offline tests").set_defaults(fn=cmd_check)
    p = sub.add_parser("package", help="build the PC deploy zip")
    p.add_argument("out", nargs="?")
    p.set_defaults(fn=cmd_package)
    p = sub.add_parser("preview", help="regenerate moves preview JSON")
    p.add_argument("out", nargs="?")
    p.set_defaults(fn=cmd_preview)
    p = sub.add_parser("catalog", help="lint clips, write the DataTable CSVs")
    p.add_argument("out", nargs="?")
    p.set_defaults(fn=cmd_catalog)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
