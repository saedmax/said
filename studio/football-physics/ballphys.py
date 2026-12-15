"""Football ball physics: reference simulation (SI units, Z up).

This is the reference model. The UE C++ plugin (FootballBallSim.h/.cpp) and the
web preview (ball_preview.html) are line-for-line ports of it, so tests here
pin the behaviour of all three.

Model
- Flight: gravity + quadratic drag with drag crisis (Cd 0.45 -> 0.25) + Magnus lift
  (CL = k*S capped, S = r|w|/|v|) + exponential spin decay.
- Contacts (ground, player capsules, kicking foot, world): one impulse solver.
  Normal impulse with speed-dependent restitution, Coulomb friction on the
  contact point slip velocity, which couples linear velocity and spin
  (hollow shell, I = 2/3 m r^2). The other body can be moving and can have mass.
- Ground: bounce while impact speed > threshold, then rolling contact with
  sliding friction, rolling resistance and spin-about-normal decay; sleep.
- Players: capsules (bone pairs) with per-part material and per-end velocity,
  so a swinging foot hits harder than a planted leg. Hand/arm touches are tagged.
- Adaptive substeps: at most MAX_TRAVEL per substep, so no tunnelling.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import List, Optional, Tuple

Vec = Tuple[float, float, float]


# ---------------------------------------------------------------- vector math
def add(a: Vec, b: Vec) -> Vec: return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def sub(a: Vec, b: Vec) -> Vec: return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def mul(a: Vec, s: float) -> Vec: return (a[0] * s, a[1] * s, a[2] * s)
def dot(a: Vec, b: Vec) -> float: return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a: Vec, b: Vec) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def length(a: Vec) -> float: return math.sqrt(dot(a, a))
def norm(a: Vec) -> Vec:
    l = length(a)
    return (0.0, 0.0, 0.0) if l < 1e-9 else mul(a, 1.0 / l)
def lerp(a: Vec, b: Vec, t: float) -> Vec: return add(a, mul(sub(b, a), t))
def clamp(x: float, lo: float, hi: float) -> float: return lo if x < lo else hi if x > hi else x
def smoothstep(e0: float, e1: float, x: float) -> float:
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)

UP: Vec = (0.0, 0.0, 1.0)
ZERO: Vec = (0.0, 0.0, 0.0)


# ---------------------------------------------------------------- parameters
@dataclass(frozen=True)
class BallParams:
    mass: float = 0.43            # kg, FIFA size 5: 410-450 g
    radius: float = 0.11          # m, circumference 68-70 cm
    gravity: float = 9.81
    air_density: float = 1.2
    cd_low: float = 0.45          # below drag crisis
    cd_high: float = 0.25         # above drag crisis
    crisis_v0: float = 10.0       # m/s, blend start
    crisis_v1: float = 14.0       # m/s, blend end
    magnus_k: float = 1.0         # CL = k * S
    magnus_cl_max: float = 0.35
    spin_tau_air: float = 7.0     # s, e-folding time of spin in flight
    # ground: natural grass tuned to FIFA Quality Programme windows
    # (2 m drop rebound 0.6-1.0 m, angle-ball speed ratio 45-70 %, ramp roll 4-10 m)
    ground_e_lo: float = 0.70     # restitution at slow impacts
    ground_e_hi: float = 0.50     # restitution at fast impacts
    ground_e_v: float = 20.0      # impact speed where e reaches e_hi
    ground_mu: float = 0.55       # sliding friction while skidding on the ground
    ground_impact_mu: float = 0.85  # friction during a bounce (grass ploughing); FIFA angle-ball 45-70%
    rolling_mu: float = 0.08      # rolling resistance coefficient (decel = mu*g)
    rolling_lin: float = 0.10     # 1/s, grass drag growing with speed
    spin_z_tau_ground: float = 0.6  # s, decay of spin about the normal while rolling
    bounce_min_v: float = 0.6     # m/s, below this the ball stops bouncing and rolls
    sleep_v: float = 0.03         # m/s
    max_travel: float = 0.04      # m per substep (adaptive substeps)
    max_substeps: int = 64

    @property
    def area(self) -> float: return math.pi * self.radius ** 2
    @property
    def inertia(self) -> float: return (2.0 / 3.0) * self.mass * self.radius ** 2


@dataclass(frozen=True)
class Material:
    restitution: float
    friction: float


# per body part; e is low for chest (soft, players cushion) and high for the foot
PART_MATERIALS = {
    "foot": Material(0.60, 0.50),
    "leg": Material(0.45, 0.40),
    "body": Material(0.30, 0.40),
    "head": Material(0.55, 0.40),
    "arm": Material(0.35, 0.40),
    "post": Material(0.75, 0.20),
    "net": Material(0.05, 0.80),
    "wall": Material(0.60, 0.30),
}


@dataclass(frozen=True)
class Capsule:
    """Kinematic capsule: segment a-b, radius, velocity at each end (m/s)."""
    a: Vec
    b: Vec
    radius: float
    part: str = "body"
    owner: int = -1               # player id
    va: Vec = ZERO
    vb: Vec = ZERO
    inv_mass: float = 0.0         # 0 = immovable (player body); foot during kick ~1/1.5


@dataclass(frozen=True)
class BallState:
    p: Vec
    v: Vec = ZERO
    w: Vec = ZERO                 # angular velocity, rad/s
    grounded: bool = False
    asleep: bool = False


@dataclass(frozen=True)
class Contact:
    t: float
    kind: str                     # "ground" | "capsule"
    part: str
    owner: int
    point: Vec
    normal: Vec
    impulse: float                # N*s, normal impulse
    speed_in: float
    speed_out: float


# ---------------------------------------------------------------- forces
def drag_coefficient(speed: float, P: BallParams) -> float:
    return P.cd_low + (P.cd_high - P.cd_low) * smoothstep(P.crisis_v0, P.crisis_v1, speed)


def air_accel(v: Vec, w: Vec, P: BallParams) -> Vec:
    speed = length(v)
    if speed < 1e-6:
        return ZERO
    q = 0.5 * P.air_density * P.area * speed * speed   # dynamic pressure * area
    drag = mul(v, -q * drag_coefficient(speed, P) / (speed * P.mass))
    wmag = length(w)
    if wmag < 1e-6:
        return drag
    S = P.radius * wmag / speed
    cl = min(P.magnus_k * S, P.magnus_cl_max)
    lift_dir = norm(cross(w, v))
    return add(drag, mul(lift_dir, q * cl / P.mass))


# ---------------------------------------------------------------- contact solver
def resolve_contact(v: Vec, w: Vec, n: Vec, surf_v: Vec, mat: Material, P: BallParams,
                    other_inv_mass: float = 0.0, e_override: Optional[float] = None
                    ) -> Tuple[Vec, Vec, float]:
    """Impulse contact. n points from the surface to the ball centre.

    Returns (v', w', normal impulse). The surface moves with surf_v at the
    contact point. other_inv_mass > 0 lets a light body (a kicking foot) share
    the impulse instead of acting as an infinitely heavy wall.
    """
    r = mul(n, -P.radius)                       # centre -> contact point
    vc = add(v, cross(w, r))                    # ball contact point velocity
    rel = sub(vc, surf_v)
    vn = dot(rel, n)
    if vn >= 0.0:
        return v, w, 0.0
    e = mat.restitution if e_override is None else e_override
    inv_m = 1.0 / P.mass
    jn = -(1.0 + e) * vn / (inv_m + other_inv_mass)
    v2 = add(v, mul(n, jn * inv_m))
    # tangential slip after the normal impulse, then Coulomb-capped friction
    rel_t = sub(rel, mul(n, vn))
    slip = length(rel_t)
    if slip > 1e-6:
        # effective tangential mass of a hollow shell: 1/m + r^2/I = 2.5/m
        k_t = inv_m + P.radius * P.radius / P.inertia + other_inv_mass
        jt = min(mat.friction * jn, slip / k_t)
        t_dir = mul(rel_t, -1.0 / slip)
        J = mul(t_dir, jt)
        v2 = add(v2, mul(J, inv_m))
        w = add(w, mul(cross(r, J), 1.0 / P.inertia))
    return v2, w, jn


def ground_restitution(impact: float, P: BallParams) -> float:
    return P.ground_e_lo + (P.ground_e_hi - P.ground_e_lo) * clamp(impact / P.ground_e_v, 0.0, 1.0)


def closest_on_segment(a: Vec, b: Vec, p: Vec) -> Tuple[Vec, float]:
    ab = sub(b, a)
    d = dot(ab, ab)
    t = 0.0 if d < 1e-12 else clamp(dot(sub(p, a), ab) / d, 0.0, 1.0)
    return add(a, mul(ab, t)), t


# ---------------------------------------------------------------- simulation
@dataclass
class BallSim:
    params: BallParams = field(default_factory=BallParams)
    state: BallState = field(default_factory=lambda: BallState(p=(0.0, 0.0, 0.11)))
    time: float = 0.0
    ground_z: float = 0.0
    contacts: List[Contact] = field(default_factory=list)
    _cooldown: dict = field(default_factory=dict)   # (owner, part) -> time of last hit

    # ---- public API
    def kick(self, velocity: Vec, spin: Vec = ZERO) -> None:
        """Gameplay kick: set velocity and spin directly (what AC_Footballer does)."""
        self.state = replace(self.state, v=velocity, w=spin, grounded=False, asleep=False)

    def kick_with_foot(self, foot_v: Vec, hit_offset: Vec, foot_mass: float = 1.5,
                       mat: Material = PART_MATERIALS["foot"]) -> Contact:
        """Physical kick: a foot moving at foot_v strikes the ball at
        ball_centre + hit_offset. Off-centre strikes produce curl / top / back spin."""
        P = self.params
        n = norm(mul(hit_offset, -1.0))           # surface -> ball centre
        v_in = length(self.state.v)
        v, w, jn = resolve_contact(self.state.v, self.state.w, n, foot_v, mat, P,
                                   other_inv_mass=1.0 / foot_mass)
        self.state = replace(self.state, v=v, w=w, grounded=False, asleep=False)
        c = Contact(self.time, "capsule", "foot", -1, add(self.state.p, hit_offset), n, jn,
                    v_in, length(v))
        self.contacts.append(c)
        return c

    def step(self, dt: float, capsules: List[Capsule] = ()) -> None:
        P = self.params
        if self.state.asleep and not self._capsule_near(capsules):
            self.time += dt
            return
        travel = (length(self.state.v) + self._max_capsule_speed(capsules)) * dt
        n = int(clamp(math.ceil(travel / P.max_travel), 1, P.max_substeps))
        h = dt / n
        for i in range(n):
            # capsules given at end-of-frame pose; rewind them along their velocity
            caps = [replace(c, a=add(c.a, mul(c.va, h * (i + 1) - dt)),
                            b=add(c.b, mul(c.vb, h * (i + 1) - dt))) for c in capsules] \
                if capsules else []
            self._substep(h, caps)

    # ---- internals
    def _max_capsule_speed(self, caps) -> float:
        return max([max(length(c.va), length(c.vb)) for c in caps], default=0.0)

    def _capsule_near(self, caps) -> bool:
        p = self.state.p
        for c in caps:
            q, _ = closest_on_segment(c.a, c.b, p)
            if length(sub(p, q)) < c.radius + self.params.radius + 0.05:
                return True
        return False

    def _substep(self, h: float, caps: List[Capsule]) -> None:
        P = self.params
        s = self.state
        p, v, w = s.p, s.v, s.w
        rest_z = self.ground_z + P.radius
        on_ground = s.grounded and p[2] <= rest_z + 1e-4

        # --- integrate (semi-implicit Euler)
        a = add(air_accel(v, w, P), (0.0, 0.0, -P.gravity))
        if on_ground:
            a = (a[0], a[1], 0.0)                         # normal force cancels gravity
        v = add(v, mul(a, h))
        if not on_ground:
            w = mul(w, math.exp(-h / P.spin_tau_air))
        else:
            v, w = self._rolling(v, w, h)
        p = add(p, mul(v, h))

        # --- ground
        if p[2] < rest_z:
            p = (p[0], p[1], rest_z)
            impact = -v[2]
            if impact > P.bounce_min_v:
                e = ground_restitution(impact, P)
                v_in = length(v)
                v, w, jn = resolve_contact(v, w, UP, ZERO, Material(e, P.ground_impact_mu), P)
                self.contacts.append(Contact(self.time, "ground", "ground", -1,
                                             (p[0], p[1], self.ground_z), UP, jn, v_in, length(v)))
                on_ground = False
            else:
                v = (v[0], v[1], 0.0)
                on_ground = True
        elif p[2] > rest_z + 1e-3:
            on_ground = False

        # --- players
        for c in caps:
            q, t = closest_on_segment(c.a, c.b, p)
            d = sub(p, q)
            dist = length(d)
            min_d = c.radius + P.radius
            if dist >= min_d:
                continue
            nrm = norm(d) if dist > 1e-6 else norm(sub(v, lerp(c.va, c.vb, t))) or UP
            p = add(q, mul(nrm, min_d))                       # depenetrate
            surf_v = lerp(c.va, c.vb, t)
            mat = PART_MATERIALS.get(c.part, PART_MATERIALS["body"])
            v_in = length(v)
            v, w, jn = resolve_contact(v, w, nrm, surf_v, mat, P, c.inv_mass)
            if jn > 0.0:
                key = (c.owner, c.part)
                # one logged touch per body part per 0.1 s (resting contact would spam)
                if self.time - self._cooldown.get(key, -1.0) > 0.1:
                    self.contacts.append(Contact(self.time, "capsule", c.part, c.owner,
                                                 add(p, mul(nrm, -P.radius)), nrm, jn,
                                                 v_in, length(v)))
                self._cooldown[key] = self.time
                on_ground = on_ground and p[2] <= rest_z + 1e-4

        asleep = on_ground and length(v) < P.sleep_v and not caps
        if asleep:
            v, w = ZERO, ZERO
        self.state = BallState(p, v, w, on_ground, asleep)
        self.time += h

    def _rolling(self, v: Vec, w: Vec, h: float) -> Tuple[Vec, Vec]:
        """Ground contact while not bouncing: slide -> roll, rolling resistance."""
        P = self.params
        r = mul(UP, -P.radius)
        slip = add(v, cross(w, r))
        slip = (slip[0], slip[1], 0.0)
        sl = length(slip)
        k_t = 1.0 / P.mass + P.radius ** 2 / P.inertia
        if sl > 1e-3:
            # kinetic friction impulse this substep, capped at the impulse that stops slip
            jt = min(P.ground_mu * P.mass * P.gravity * h, sl / k_t)
            J = mul(slip, -jt / sl)
            v = add(v, mul(J, 1.0 / P.mass))
            w = add(w, mul(cross(r, J), 1.0 / P.inertia))
        else:
            # pure rolling: lock spin to velocity
            w = add(mul(cross(UP, v), 1.0 / P.radius), (0.0, 0.0, w[2]))
        # rolling resistance + grass drag, never reverses direction
        sp = math.hypot(v[0], v[1])
        if sp > 1e-6:
            dec = (P.rolling_mu * P.gravity + P.rolling_lin * sp) * h
            f = max(sp - dec, 0.0) / sp
            v = (v[0] * f, v[1] * f, v[2])
            if sl <= 1e-3:
                w = (w[0] * f, w[1] * f, w[2])
        w = (w[0], w[1], w[2] * math.exp(-h / P.spin_z_tau_ground))
        return v, w

    # ---------------------------------------------------------------- observing
    def predict(self, seconds: float, dt: float = 1.0 / 120.0) -> List[Vec]:
        """Future path with no players (for the debug trajectory line / AI)."""
        ghost = BallSim(self.params, self.state, self.time, self.ground_z)
        pts = [ghost.state.p]
        t = 0.0
        while t < seconds and not ghost.state.asleep:
            ghost.step(dt)
            pts.append(ghost.state.p)
            t += dt
        return pts


# ---------------------------------------------------------------- players
def player_capsules(pos: Vec, yaw: float = 0.0, vel: Vec = ZERO, owner: int = 0,
                    kick_foot_v: Optional[Vec] = None, foot_lift: float = 0.0) -> List[Capsule]:
    """Simple standing player (1.80 m) built from capsules. In UE these come from
    bone pairs on the skeletal mesh instead (see FootballBallComponent)."""
    c, s = math.cos(yaw), math.sin(yaw)
    def at(fwd: float, side: float, z: float) -> Vec:
        return (pos[0] + c * fwd - s * side, pos[1] + s * fwd + c * side, pos[2] + z)
    fv = kick_foot_v if kick_foot_v is not None else vel
    return [
        Capsule(at(0, 0, 1.00), at(0, 0, 1.45), 0.17, "body", owner, vel, vel),
        Capsule(at(0, 0, 1.65), at(0, 0, 1.65), 0.11, "head", owner, vel, vel),
        Capsule(at(0, 0.10, 0.50), at(0, 0.10, 0.95), 0.08, "leg", owner, vel, vel),
        Capsule(at(0, -0.10, 0.50), at(0, -0.10, 0.95), 0.08, "leg", owner, vel, vel),
        Capsule(at(0, 0.10, 0.10), at(0, 0.10, 0.50), 0.06, "leg", owner, vel, vel),
        Capsule(at(0.05 + foot_lift, -0.10, 0.06 + foot_lift * 0.5), at(0, -0.10, 0.50), 0.06,
                "leg", owner, fv, vel),
        Capsule(at(0.0, 0.10, 0.05), at(0.20, 0.10, 0.05), 0.05, "foot", owner, vel, vel),
        Capsule(at(0.0 + foot_lift, -0.10, 0.05 + foot_lift * 0.5),
                at(0.20 + foot_lift, -0.10, 0.05 + foot_lift * 0.5), 0.05, "foot", owner, fv, fv),
        Capsule(at(0, 0.24, 1.42), at(0, 0.26, 0.95), 0.05, "arm", owner, vel, vel),
        Capsule(at(0, -0.24, 1.42), at(0, -0.26, 0.95), 0.05, "arm", owner, vel, vel),
    ]


def simulate(sim: BallSim, seconds: float, dt: float = 1.0 / 60.0,
             capsules_fn=None) -> List[BallState]:
    out = [sim.state]
    t = 0.0
    while t < seconds - 1e-9:
        caps = capsules_fn(sim.time) if capsules_fn else []
        sim.step(dt, caps)
        out.append(sim.state)
        t += dt
    return out
