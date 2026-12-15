"""Clip catalog: lint, DataTable rows, and the wiring spec staying in sync."""
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_catalog as cc  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


def test_shipped_clips_pass_lint():
    assert cc.lint() == []


def test_lint_catches_event_outside_clip():
    bad = [{"name": "A_FB_X_R", "kind": "oneshot", "frames": 10, "keys": {0: {}, 10: {}},
            "events": {"contact": 12}}]
    assert any("event contact" in p for p in cc.lint(bad))


def test_lint_catches_duplicate_and_mirror_name_clash():
    bad = [{"name": "A_FB_A_R", "kind": "oneshot", "frames": 5, "keys": {0: {}}, "mirror": True},
           {"name": "A_FB_A_R_Mirror", "kind": "oneshot", "frames": 5, "keys": {0: {}}}]
    assert any("duplicate" in p for p in cc.lint(bad))


def test_lint_catches_missing_frame_zero_key():
    bad = [{"name": "A_FB_B", "kind": "oneshot", "frames": 5, "keys": {3: {}}}]
    assert any("no key at frame 0" in p for p in cc.lint(bad))


def test_shoot_contact_row_matches_gameplay_time():
    r = {x["Name"]: x for x in cc.rows()}
    assert r["A_FB_Shoot_R.contact"]["Time"] == round(10 / 30, 4)
    assert r["A_FB_Shoot_R_Mirror.contact"]["Mirror"] is True


def test_row_names_are_unique_for_the_datatable():
    names = [x["Name"] for x in cc.rows()]
    assert len(names) == len(set(names))


def test_csv_is_datatable_shaped(tmp_path):
    csv_path, json_path = cc.write(str(tmp_path))
    with open(csv_path) as fh:
        rows = list(csv.DictReader(fh))
    assert list(rows[0]) == cc.CSV_FIELDS
    assert {r["Mirror"] for r in rows} == {"True", "False"}
    assert os.path.getsize(json_path) > 0


def test_wiring_spec_times_match_clip_events():
    """Every x.xxx s in a wiring_spec line that names clips must be an event time of one of them."""
    cat = cc.catalog()["clips"]
    clip_re = re.compile(r"A_FB_\w+")
    bad = []
    for line in open(os.path.join(HERE, "wiring_spec.md"), encoding="utf-8"):
        clips = [c for c in clip_re.findall(line) if c in cat and "events" in cat[c]]
        if not clips:
            continue
        allowed = {round(t, 3) for c in clips for t in list(cat[c]["events"].values()) + [cat[c]["length"]]}
        for t in re.findall(r"(\d\.\d{3}) s", line):
            if round(float(t), 3) not in allowed:
                bad.append("%s s in: %s" % (t, line.strip()[:80]))
    assert bad == [], "\n".join(bad)
