"""Pure-Python foot-lock math (no Blender), shared by foot_lock.py and the tests.

Points are (x, y, z) tuples in metres, Z up, one per frame.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class LockSettings:
    low_m: float = 0.035    # ankle within this height of its lowest point in the clip
    still_m: float = 0.012  # and moving less than this per frame (horizontal)
    min_span: int = 3       # frames a plant must last to be locked
    ramp: int = 2           # frames to blend the IK in and out at span ends


def _hdist(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def planted_flags(pts, s=LockSettings()):
    """One bool per frame: is the ankle low and nearly still?"""
    if len(pts) < 2:
        return [False] * len(pts)
    low = min(p[2] for p in pts)
    flags = []
    for i, p in enumerate(pts):
        prev = pts[i - 1] if i else pts[i + 1]
        flags.append(p[2] <= low + s.low_m and _hdist(p, prev) <= s.still_m)
    return flags


def planted_spans(pts, s=LockSettings()):
    """Inclusive (first, last) frame index pairs where the foot is planted."""
    spans, start = [], None
    for i, on in enumerate(planted_flags(pts, s) + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            if i - start >= s.min_span:
                spans.append((start, i - 1))
            start = None
    return spans


def slide_cm(pts, spans):
    """Worst horizontal drift (cm) from the first frame of each span."""
    worst = 0.0
    for a, b in spans:
        ref = pts[a]
        for p in pts[a:b + 1]:
            worst = max(worst, _hdist(p, ref) * 100.0)
    return worst


def lock_point(pts, span):
    """Mean XY over the span, lowest Z (keeps the sole on the floor)."""
    a, b = span
    n = b - a + 1
    seg = pts[a:b + 1]
    return (sum(p[0] for p in seg) / n, sum(p[1] for p in seg) / n, min(p[2] for p in seg))


def ik_weight(i, span, ramp):
    """IK influence at frame index i for one span: 1 inside, linear ramp outside."""
    a, b = span
    if a <= i <= b:
        return 1.0
    d = a - i if i < a else i - b
    return max(0.0, 1.0 - d / (ramp + 1.0))


def lock_schedule(pts, spans, s=LockSettings()):
    """Per-frame (target_point, influence). Outside spans the target follows the ankle."""
    out = [(tuple(p), 0.0) for p in pts]
    for span in spans:
        lp = lock_point(pts, span)
        a, b = span
        for i in range(max(0, a - s.ramp), min(len(pts), b + s.ramp + 1)):
            w = ik_weight(i, span, s.ramp)
            if w >= out[i][1]:
                out[i] = (lp, w)
    return out
