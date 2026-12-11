"""clip_catalog.py - the football clip list as data the game can load, plus lint.

    python clip_catalog.py [OUT_DIR]      writes FB_ClipEvents.csv and fb_clips.json
    python clip_catalog.py --lint         checks football_poses.CLIPS only

Every gameplay timing (when the ball is hit, when the keeper catches...) comes
from the "events" frames in football_poses.CLIPS. This file turns them into:

- FB_ClipEvents.csv: one row per (clip, event), importable as an Unreal
  DataTable. Row struct (make it once in the editor as S_FB_ClipEvent):
      Clip (Name), Event (Name), Frame (Integer), Time (Float, seconds),
      Length (Float, seconds), Mirror (Boolean)
  Mirror rows are included for clips built with a _Mirror copy, with the same
  times, so gameplay can look up whichever clip it played.
- fb_clips.json: the same, grouped per clip, for tools and the preview page.

lint() catches what used to be found only in the editor: duplicate names,
events or keys outside the clip, a mirror flag on a clip that cannot mirror.
"""

import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import football_poses as P  # noqa: E402

FPS = 30
CSV_FIELDS = ["Name", "Clip", "Event", "Frame", "Time", "Length", "Mirror"]


def clip_names(spec):
    names = [spec["name"]]
    if spec.get("mirror"):
        names.append(spec["name"] + "_Mirror")
    return names


def lint(clips=None):
    """Return a list of problems (empty = OK)."""
    clips = P.CLIPS if clips is None else clips
    problems, seen = [], set()
    for spec in clips:
        name = spec.get("name", "?")
        for n in clip_names(spec):
            if n in seen:
                problems.append("%s: duplicate clip name" % n)
            seen.add(n)
        if not name.startswith("A_FB_"):
            problems.append("%s: name must start with A_FB_" % name)
        if spec.get("kind") not in ("oneshot", "dribble_loop"):
            problems.append("%s: unknown kind %r" % (name, spec.get("kind")))
            continue
        if spec["kind"] == "dribble_loop":
            continue  # length comes from the base run loop
        frames = spec.get("frames", 0)
        if frames <= 0:
            problems.append("%s: frames must be > 0" % name)
        keys = spec.get("keys") or {}
        if not keys:
            problems.append("%s: no keys" % name)
        for k in keys:
            if not 0 <= k <= frames:
                problems.append("%s: key frame %d outside 0..%d" % (name, k, frames))
        if keys and 0 not in keys:
            problems.append("%s: no key at frame 0" % name)
        for ev, f in spec.get("events", {}).items():
            if not isinstance(f, int) or not 0 <= f <= frames:
                problems.append("%s: event %s frame %r outside 0..%d" % (name, ev, f, frames))
        for f in spec.get("report", []):
            if not 0 <= f <= frames:
                problems.append("%s: report frame %d outside 0..%d" % (name, f, frames))
        if spec.get("mirror") and not name.endswith("R"):
            problems.append("%s: mirrored clips should end in R (mirror becomes the left side)" % name)
    return problems


def rows(clips=None):
    clips = P.CLIPS if clips is None else clips
    out = []
    for spec in clips:
        if spec["kind"] != "oneshot":
            continue
        length = round(spec["frames"] / float(FPS), 4)
        for clip in clip_names(spec):
            for ev, f in sorted(spec.get("events", {}).items(), key=lambda kv: kv[1]):
                out.append({"Name": "%s.%s" % (clip, ev), "Clip": clip, "Event": ev, "Frame": f,
                            "Time": round(f / float(FPS), 4), "Length": length,
                            "Mirror": clip.endswith("_Mirror")})
    return out


def catalog(clips=None):
    clips = P.CLIPS if clips is None else clips
    out = {}
    for spec in clips:
        for clip in clip_names(spec):
            entry = {"kind": spec["kind"], "mirror_of": spec["name"] if clip != spec["name"] else None,
                     "root_motion": bool(spec.get("root_motion"))}
            if spec["kind"] == "oneshot":
                entry["frames"] = spec["frames"]
                entry["length"] = round(spec["frames"] / float(FPS), 4)
                entry["events"] = {k: round(v / float(FPS), 4) for k, v in spec.get("events", {}).items()}
            out[clip] = entry
    return {"fps": FPS, "clips": out}


def write(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    csv_path = os.path.join(out_dir, "FB_ClipEvents.csv")
    with open(csv_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        w.writeheader()
        for r in rows():
            w.writerow(dict(r, Mirror="True" if r["Mirror"] else "False"))
    json_path = os.path.join(out_dir, "fb_clips.json")
    with open(json_path, "w") as fh:
        json.dump(catalog(), fh, indent=1)
    return csv_path, json_path


def main(argv):
    problems = lint()
    for p in problems:
        print("LINT:", p)
    if problems:
        return 1
    if "--lint" in argv:
        print("clips OK (%d specs)" % len(P.CLIPS))
        return 0
    out_dir = next((a for a in argv if not a.startswith("-")), ".")
    for path in write(out_dir):
        print("wrote", path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
