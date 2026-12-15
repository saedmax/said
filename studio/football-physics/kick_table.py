"""kick_table.py - how hard to kick so a pass arrives right (from the real ball model).

    python kick_table.py [OUT_DIR]     writes FB_PassTable.csv (Unreal DataTable / curve source)

Gameplay passes with UFootballBallComponent::KickToward(Dir, SpeedKmh, LiftDeg,
Curl, Topspin). A fixed 47 km/h pass is too hard at 5 m and dies before 30 m.
This solves, with the same simulation the plugin runs:

- ground pass: launch speed so the ball reaches the target at ARRIVE_MS
  (easy to receive), with the pass lift and topspin the game uses;
- lofted pass: launch speed at LOFT_DEG so the first bounce lands on the target.

Row per distance (m): ground speed km/h + travel time, lofted speed km/h +
flight time + apex height. Look up by distance and lerp between rows.
"""

import csv
import math
import os
import sys
from dataclasses import dataclass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ballphys import BallSim, BallState  # noqa: E402

DT = 1.0 / 120.0
GROUND_LIFT_DEG = 2.0
GROUND_TOPSPIN = 5.0       # rad/s, as in the README's pass call
ARRIVE_MS = 4.0            # arrival speed a player can control (~14 km/h)
LOFT_DEG = 30.0
MAX_KMH = 130.0
DISTANCES = [3, 5, 8, 10, 12, 15, 18, 20, 25, 30, 35, 40, 50]
CSV_FIELDS = ["Name", "DistanceM", "GroundKmh", "GroundTimeS", "LoftKmh", "LoftTimeS", "LoftApexM"]


@dataclass(frozen=True)
class Flight:
    reached: bool
    speed_at: float = 0.0   # m/s when crossing the distance
    time: float = 0.0
    apex: float = 0.0
    land_x: float = 0.0     # first ground contact (lofted)


def _kick(speed_kmh, lift_deg, topspin=0.0, curl=0.0):
    """Mirror of KickToward for direction +X."""
    sim = BallSim(state=BallState(p=(0.0, 0.0, 0.11), grounded=True))
    lift = math.radians(lift_deg)
    s = speed_kmh / 3.6
    sim.kick((s * math.cos(lift), 0.0, s * math.sin(lift)), (0.0, topspin, curl))
    return sim


def fly(speed_kmh, lift_deg, distance, topspin=0.0, max_t=8.0):
    """Roll/fly along +X until x >= distance, the ball sleeps, or max_t."""
    sim = _kick(speed_kmh, lift_deg, topspin)
    apex, land_x, was_air = 0.0, None, True
    while sim.time < max_t:
        prev = sim.state
        sim.step(DT)
        st = sim.state
        apex = max(apex, st.p[2])
        if land_x is None and _bounced(prev, st):
            land_x = st.p[0]
        if st.p[0] >= distance:
            # interpolate the crossing inside this step
            f = (distance - prev.p[0]) / max(1e-9, st.p[0] - prev.p[0])
            sp = math.hypot(*prev.v) + f * (math.hypot(*st.v) - math.hypot(*prev.v))
            return Flight(True, sp, sim.time - DT * (1 - f), apex, land_x if land_x is not None else st.p[0])
        if st.asleep:
            break
    return Flight(False, 0.0, sim.time, apex, land_x if land_x is not None else sim.state.p[0])


def _bounced(prev, st):
    """First ground contact: the ball was falling and now is not (bounce or roll)."""
    return prev.v[2] < -0.05 and (st.v[2] >= 0.0 or st.grounded)


def _bisect(fn, lo, hi, iters=40):
    """Smallest x in [lo, hi] with fn(x) True (fn monotone False->True)."""
    if not fn(hi):
        return None
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        if fn(mid):
            hi = mid
        else:
            lo = mid
    return hi


def ground_pass(distance, arrive=ARRIVE_MS):
    def ok(kmh):
        f = fly(kmh, GROUND_LIFT_DEG, distance, GROUND_TOPSPIN)
        return f.reached and f.speed_at >= arrive
    kmh = _bisect(ok, 1.0, MAX_KMH)
    return (kmh, fly(kmh, GROUND_LIFT_DEG, distance, GROUND_TOPSPIN)) if kmh else (None, None)


def lofted_pass(distance, lift_deg=LOFT_DEG):
    def ok(kmh):
        f = fly(kmh, lift_deg, distance + 50.0, 0.0)
        return f.land_x >= distance
    kmh = _bisect(ok, 1.0, MAX_KMH)
    if not kmh:
        return None, None
    sim, t, apex = _kick(kmh, lift_deg), 0.0, 0.0
    while True:
        prev = sim.state
        sim.step(DT)
        apex = max(apex, sim.state.p[2])
        if _bounced(prev, sim.state) or sim.time > 10:
            return kmh, Flight(True, math.hypot(*sim.state.v), sim.time, apex, sim.state.p[0])


def table(distances=DISTANCES):
    rows = []
    for d in distances:
        gk, gf = ground_pass(d)
        lk, lf = lofted_pass(d)
        rows.append({"Name": "D%02d" % d, "DistanceM": d,
                     "GroundKmh": round(gk, 1) if gk else "", "GroundTimeS": round(gf.time, 2) if gf else "",
                     "LoftKmh": round(lk, 1) if lk else "", "LoftTimeS": round(lf.time, 2) if lf else "",
                     "LoftApexM": round(lf.apex, 2) if lf else ""})
    return rows


def write(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "FB_PassTable.csv")
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(table())
    return path


if __name__ == "__main__":
    p = write(sys.argv[1] if len(sys.argv) > 1 else ".")
    print(open(p).read())
