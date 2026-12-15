"""Unit tests for foot_lock_core and rigs (plain Python, no Blender)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import foot_lock_core as core  # noqa: E402
from rigs import RIGS, detect_rig  # noqa: E402


def walk_track(slide_per_frame=0.005):
    """Ankle: planted 0-9 (slowly sliding), swing 10-14, planted 15-24."""
    pts = []
    for i in range(25):
        if i < 10:
            pts.append((0.0, i * slide_per_frame, 0.08))
        elif i < 15:
            pts.append((0.0, 0.05 + (i - 9) * 0.08, 0.08 + 0.1 * (1 - abs(i - 12) / 3)))
        else:
            pts.append((0.0, 0.5 + (i - 15) * slide_per_frame, 0.08))
    return pts


def test_finds_both_planted_spans():
    spans = core.planted_spans(walk_track())
    # frame 15 still moves 5 cm from the swing frame, so the plant starts at 16
    assert spans == [(0, 9), (16, 24)]


def test_swing_frames_are_not_planted():
    flags = core.planted_flags(walk_track())
    assert not any(flags[10:15])


def test_short_plant_below_min_span_is_ignored():
    pts = [(0, 0, 0.3)] * 5 + [(0, 0, 0.0)] * 2 + [(0, 0, 0.3)] * 5
    assert core.planted_spans(pts, core.LockSettings(min_span=3)) == []
    assert core.planted_spans(pts, core.LockSettings(min_span=2)) == [(5, 6)]


def test_slide_measures_worst_drift_in_cm():
    pts = walk_track(0.005)
    assert abs(core.slide_cm(pts, [(0, 9)]) - 4.5) < 1e-6


def test_lock_point_is_mean_xy_and_lowest_z():
    pts = [(0, 0, 0.1), (0.02, 0, 0.09), (0.04, 0, 0.11)]
    assert core.lock_point(pts, (0, 2)) == (0.02, 0.0, 0.09)


def test_ik_weight_ramps_linearly_outside_span():
    assert core.ik_weight(5, (5, 8), 2) == 1.0
    assert abs(core.ik_weight(4, (5, 8), 2) - 2 / 3) < 1e-9
    assert abs(core.ik_weight(10, (5, 8), 2) - 1 / 3) < 1e-9
    assert core.ik_weight(12, (5, 8), 2) == 0.0


def test_schedule_pins_target_inside_span_and_follows_outside():
    pts = walk_track()
    sched = core.lock_schedule(pts, core.planted_spans(pts))
    pinned = {sched[i][0] for i in range(0, 10)}
    assert len(pinned) == 1 and all(sched[i][1] == 1.0 for i in range(10))
    assert sched[13] == (pts[13], 0.0)


def test_overlapping_ramps_keep_the_stronger_weight():
    pts = [(0, 0, 0)] * 12
    sched = core.lock_schedule(pts, [(0, 3), (6, 9)], core.LockSettings(ramp=2))
    assert sched[4][1] == max(core.ik_weight(4, (0, 3), 2), core.ik_weight(4, (6, 9), 2))


def test_too_short_track_has_no_spans():
    assert core.planted_spans([(0, 0, 0)]) == []


def test_detect_rig_presets():
    for key, sides in RIGS.items():
        bones = [b for pair in sides.values() for b in pair] + ["pelvis"]
        assert detect_rig(bones) == key
    assert detect_rig(["root", "spine"]) is None
