"""Tests for ballphys.py. Run: python -m pytest test_ballphys.py -q"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from ballphys import (BallParams, BallSim, BallState, Capsule, PART_MATERIALS, air_accel,
                      drag_coefficient, length, player_capsules, resolve_contact, simulate)

DT = 1.0 / 60.0
NO_AIR = BallParams(air_density=0.0)


def launch(speed, deg, spin=(0.0, 0.0, 0.0), params=None):
    s = BallSim(params or BallParams())
    a = math.radians(deg)
    s.kick((speed * math.cos(a), 0.0, speed * math.sin(a)), spin)
    return s


def first_ground(sim):
    return next(c for c in sim.contacts if c.kind == "ground")


def energy(sim):
    P, st = sim.params, sim.state
    return (0.5 * P.mass * length(st.v) ** 2 + 0.5 * P.inertia * length(st.w) ** 2
            + P.mass * P.gravity * st.p[2])


# ------------------------------------------------------------------ flight
def test_vacuum_flight_matches_projectile_formula():
    s = launch(20.0, 45.0, params=NO_AIR)
    simulate(s, 3.5)
    x = first_ground(s).point[0]
    expected = 20.0 ** 2 / 9.81  # range at 45 deg; ball starts and lands at z=r
    assert x == pytest.approx(expected, rel=0.01)


def test_drag_shortens_range_to_realistic_values():
    s = launch(30.0, 25.0)
    simulate(s, 4.0)
    x = first_ground(s).point[0]
    assert 38.0 < x < 55.0  # 108 km/h struck at 25 deg carries ~40-55 m


def test_drag_crisis_blend():
    P = BallParams()
    assert drag_coefficient(5.0, P) == pytest.approx(P.cd_low)
    assert drag_coefficient(25.0, P) == pytest.approx(P.cd_high)
    assert P.cd_high < drag_coefficient(12.0, P) < P.cd_low


def test_backspin_lifts_topspin_dips():
    flat = launch(25.0, 15.0); simulate(flat, 3.0)
    back = launch(25.0, 15.0, spin=(0.0, -40.0, 0.0)); simulate(back, 3.0)   # w x v points up
    top = launch(25.0, 15.0, spin=(0.0, 40.0, 0.0)); simulate(top, 3.0)
    assert first_ground(back).point[0] > first_ground(flat).point[0] > first_ground(top).point[0]


def test_sidespin_curves_left_for_positive_z_spin():
    s = launch(25.0, 10.0, spin=(0.0, 0.0, 50.0))
    simulate(s, 1.0)
    assert s.state.p[1] > 1.0  # w=+z, v=+x  ->  w x v = +y


def test_magnus_lift_is_capped():
    P = BallParams()
    a = air_accel((10.0, 0.0, 0.0), (0.0, 0.0, 1000.0), P)
    q = 0.5 * P.air_density * P.area * 100.0
    assert a[1] == pytest.approx(q * P.magnus_cl_max / P.mass)


def test_spin_decays_in_flight():
    s = BallSim(state=BallState(p=(0.0, 0.0, 50.0), w=(0.0, 0.0, 60.0)))
    simulate(s, 1.0)
    assert s.state.w[2] == pytest.approx(60.0 * math.exp(-1.0 / s.params.spin_tau_air), rel=1e-3)


# ------------------------------------------------------------------ ground
def test_drop_bounce_height_follows_restitution():
    s = BallSim(BallParams(air_density=0.0), BallState(p=(0.0, 0.0, 2.0)))
    states = simulate(s, 2.0, dt=1.0 / 240.0)
    c = first_ground(s)
    i_bounce = int(c.t * 240) + 2
    apex = max(st.p[2] for st in states[i_bounce:i_bounce + 240])
    e = c.speed_out / c.speed_in
    P = s.params
    assert e == pytest.approx(P.ground_e_lo + (P.ground_e_hi - P.ground_e_lo) * c.speed_in / P.ground_e_v, abs=0.02)
    assert apex - 0.11 == pytest.approx(e * e * (2.0 - 0.11), rel=0.05)


def test_backspin_kills_forward_speed_on_bounce_topspin_keeps_it():
    def vx_after(wy):
        s = BallSim(NO_AIR, BallState(p=(0.0, 0.0, 0.11 + 1e-3), v=(10.0, 0.0, -5.0), w=(0.0, wy, 0.0)))
        s.step(1.0 / 240.0)
        return s.state.v[0]
    assert vx_after(-60.0) < vx_after(0.0) < vx_after(60.0)


def test_ground_contacts_never_add_energy():
    s = launch(25.0, 30.0, spin=(0.0, -30.0, 20.0))
    prev = energy(s)
    for _ in range(600):
        s.step(DT)
        e = energy(s)
        assert e <= prev + 1e-6
        prev = e


def test_rolling_ball_reaches_pure_roll_and_stops():
    s = BallSim()
    s.kick((10.0, 0.0, 0.0))
    states = simulate(s, 40.0)
    st = states[int(2.0 / DT)]
    assert st.grounded
    assert st.w[1] == pytest.approx(st.v[0] / s.params.radius, rel=0.02)  # no slip
    assert s.state.asleep
    assert 15.0 < s.state.p[0] < 35.0  # 36 km/h pass rolls 15-35 m on grass


# FIFA Quality Programme windows (Handbook of Requirements 2015; natural pitch rating system)
def test_fifa_vertical_rebound_from_2m():
    s = BallSim(state=BallState(p=(0.0, 0.0, 2.0 + 0.11)))
    peak, hit = 0.0, False
    for _ in range(4000):
        s.step(1.0 / 1000.0)
        hit = hit or bool(s.contacts)
        if hit:
            peak = max(peak, s.state.p[2] - 0.11)
            if s.state.v[2] < 0.0 and peak > 0.0:
                break
    assert 0.60 <= peak <= 0.85          # FIFA Quality Pro 0.60-0.85 m (Quality 0.60-1.00)


def test_fifa_angle_ball_ratio():
    v, a = 50.0 / 3.6, math.radians(15.0)
    s = BallSim(state=BallState(p=(0.0, 0.0, 0.111), v=(v * math.cos(a), 0.0, -v * math.sin(a))))
    s.step(1.0 / 1000.0)
    c = first_ground(s)
    assert 0.45 <= c.speed_out / c.speed_in <= 0.70   # FIFA Quality 45-70 %


def test_fifa_ball_roll_window():
    v0 = 3.43   # rolling ball off the 1 m test ramp: sqrt(2gh / (1 + 2/3))
    s = BallSim(state=BallState(p=(0.0, 0.0, 0.11), v=(v0, 0.0, 0.0), w=(0.0, v0 / 0.11, 0.0), grounded=True))
    simulate(s, 30.0)
    assert s.state.asleep
    assert 4.0 <= s.state.p[0] <= 10.0   # FIFA Quality 4-10 m (Pro 4-8 m)


# ------------------------------------------------------------------ players
def test_static_torso_rebound_uses_body_restitution():
    s = BallSim(NO_AIR, BallState(p=(-1.0, 0.0, 1.2), v=(15.0, 0.0, 0.0)))
    torso = [Capsule((0.0, 0.0, 1.0), (0.0, 0.0, 1.45), 0.17, "body", 7)]
    for _ in range(30):
        s.step(1.0 / 240.0, torso)
    c = next(c for c in s.contacts if c.kind == "capsule")
    assert c.part == "body" and c.owner == 7
    assert s.state.v[0] == pytest.approx(-15.0 * PART_MATERIALS["body"].restitution, rel=0.03)


def test_moving_foot_adds_speed():
    v_ball = (-5.0, 0.0, 0.0)
    foot_v = (8.0, 0.0, 0.0)
    v, _, _ = resolve_contact(v_ball, (0, 0, 0), (1.0, 0.0, 0.0), foot_v,
                              PART_MATERIALS["foot"], BallParams())
    # 1D, infinite mass: v' = u + e*(u - v)
    assert v[0] == pytest.approx(8.0 + 0.6 * 13.0)


def test_glancing_hit_deflects_and_spins():
    s = BallSim(NO_AIR, BallState(p=(-1.0, 0.22, 1.2), v=(15.0, 0.0, 0.0)))
    torso = [Capsule((0.0, 0.0, 1.0), (0.0, 0.0, 1.45), 0.17, "body")]
    for _ in range(60):
        s.step(1.0 / 240.0, torso)
    assert s.state.v[1] > 2.0        # pushed out to +y side
    assert s.state.v[0] > 0.0        # carried on past the player
    assert abs(s.state.w[2]) > 1.0   # friction put spin on it


def test_no_tunnelling_through_thin_shin_at_40_ms():
    s = BallSim(NO_AIR, BallState(p=(-1.0, 0.0, 0.3), v=(40.0, 0.0, 0.0)))
    shin = [Capsule((0.0, 0.0, 0.1), (0.0, 0.0, 0.5), 0.05, "leg")]
    s.step(1.0 / 30.0, shin)     # one big frame, 1.33 m of travel
    s.step(1.0 / 30.0, shin)
    assert s.state.p[0] < 0.0 and s.state.v[0] < 0.0


def test_moving_player_runs_into_still_ball():
    s = BallSim(state=BallState(p=(0.5, -0.10, 0.11), grounded=True, asleep=True))
    def caps(t):
        x = -0.5 + 5.0 * t
        return player_capsules((x, 0.0, 0.0), 0.0, (5.0, 0.0, 0.0))
    simulate(s, 0.5, capsules_fn=caps)
    assert s.state.v[0] > 4.0 or s.state.p[0] > 2.0
    assert any(c.kind == "capsule" and c.part in ("foot", "leg") for c in s.contacts)


def test_hand_touch_is_reported_as_arm():
    s = BallSim(NO_AIR, BallState(p=(-1.0, 0.25, 1.2), v=(12.0, 0.0, 0.0)))
    simulate(s, 0.3, dt=1.0 / 120.0, capsules_fn=lambda t: player_capsules((0.0, 0.0, 0.0)))
    assert any(c.part == "arm" for c in s.contacts)


# ------------------------------------------------------------------ kick model
def test_foot_kick_speed_is_realistic():
    s = BallSim(state=BallState(p=(0.0, 0.0, 0.11), grounded=True))
    s.kick_with_foot((20.0, 0.0, 0.0), (-0.11, 0.0, 0.0))
    # measured instep kicks: ball/foot speed ratio ~1.15-1.35 (foot 20 m/s -> ~25 m/s)
    assert 1.15 < length(s.state.v) / 20.0 < 1.35


def test_off_centre_kick_makes_curl():
    s = BallSim(state=BallState(p=(0.0, 0.0, 0.11), grounded=True))
    # strike the right side of the ball (-y side relative to +x travel), foot sweeping across
    s.kick_with_foot((18.0, 3.0, 2.0), (-0.09, -0.06, 0.0))
    assert s.state.w[2] != 0.0
    states = simulate(s, 1.5)
    assert len(states) > 1


def test_predict_matches_simulation_without_players():
    s = launch(25.0, 20.0, spin=(0.0, -20.0, 15.0))
    pts = s.predict(1.0, dt=DT)
    simulate(s, 1.0)
    assert length(tuple(a - b for a, b in zip(pts[-1], s.state.p))) < 1e-6


def test_deterministic():
    a = launch(27.0, 18.0, spin=(3.0, -10.0, 25.0)); simulate(a, 5.0)
    b = launch(27.0, 18.0, spin=(3.0, -10.0, 25.0)); simulate(b, 5.0)
    assert a.state == b.state
