// Ball physics: a JS port of the reference model in football-physics/ballphys.py
// (SI units, Z up). Flight: gravity, quadratic drag with drag crisis, Magnus
// lift, spin decay. Ground: speed-dependent restitution, Coulomb friction that
// couples spin and velocity (hollow shell, I = 2/3 m r^2), rolling resistance.
// World: ad boards, goal posts, crossbar and net. Adaptive substeps.
//
// The ball is a hot per-frame object, so step() updates it in place.

import { BALL, GOAL, PITCH } from './consts.js';

const R = BALL.radius;
const AREA = Math.PI * R * R;
const DRAG_K = (0.5 * BALL.airDensity * AREA) / BALL.mass;

const clamp = (x, lo, hi) => (x < lo ? lo : x > hi ? hi : x);
const smoothstep = (e0, e1, x) => {
  const t = clamp((x - e0) / (e1 - e0), 0, 1);
  return t * t * (3 - 2 * t);
};
const len3 = (v) => Math.hypot(v[0], v[1], v[2]);

export function createBall(x = 0, y = 0) {
  return { p: [x, y, R], v: [0, 0, 0], w: [0, 0, 0], held: -1, lastTouch: -1, lastTeam: -1 };
}

export function resetBall(ball, x = 0, y = 0) {
  ball.p = [x, y, R];
  ball.v = [0, 0, 0];
  ball.w = [0, 0, 0];
  ball.held = -1;
}

/** Drag coefficient with the drag crisis between crisisV0 and crisisV1. */
export function dragCoeff(speed) {
  return BALL.cdLow + (BALL.cdHigh - BALL.cdLow) * smoothstep(BALL.crisisV0, BALL.crisisV1, speed);
}

function airAccel(v, w) {
  const s = len3(v);
  const a = [0, 0, -BALL.gravity];
  if (s < 1e-6) return a;
  const drag = DRAG_K * dragCoeff(s) * s;
  a[0] -= drag * v[0];
  a[1] -= drag * v[1];
  a[2] -= drag * v[2];
  const ws = len3(w);
  if (ws > 1e-3) {
    const cl = Math.min((BALL.magnusK * R * ws) / s, BALL.magnusClMax);
    // direction w x v, magnitude 0.5 rho A CL v^2 / m
    const c = [w[1] * v[2] - w[2] * v[1], w[2] * v[0] - w[0] * v[2], w[0] * v[1] - w[1] * v[0]];
    const cn = len3(c);
    if (cn > 1e-9) {
      const m = (DRAG_K * cl * s * s) / cn;
      a[0] += c[0] * m;
      a[1] += c[1] * m;
      a[2] += c[2] * m;
    }
  }
  return a;
}

function groundImpact(ball) {
  const v = ball.v;
  const w = ball.w;
  const vn = -v[2];
  const e = BALL.groundELo + (BALL.groundEHi - BALL.groundELo) * clamp(vn / BALL.groundEV, 0, 1);
  const jn = (1 + e) * vn; // normal impulse per unit mass
  v[2] = e * vn;
  // contact point slip: v + w x (-R z) = (vx - R wy, vy + R wx)
  const ux = v[0] - R * w[1];
  const uy = v[1] + R * w[0];
  const u = Math.hypot(ux, uy);
  if (u > 1e-6) {
    // hollow shell: removing slip u needs a tangential dv of 0.4 u
    const dv = Math.min(BALL.groundImpactMu * jn, 0.4 * u);
    const dx = (-ux / u) * dv;
    const dy = (-uy / u) * dv;
    v[0] += dx;
    v[1] += dy;
    // dw = 1.5/R * (-z x dv) = 1.5/R * (dy, -dx, 0)
    w[0] += (1.5 / R) * dy;
    w[1] += (1.5 / R) * -dx;
  }
}

function roll(ball, dt) {
  const v = ball.v;
  const w = ball.w;
  v[2] = 0;
  ball.p[2] = R;
  const s = Math.hypot(v[0], v[1]);
  if (s < BALL.sleepV) {
    v[0] = 0;
    v[1] = 0;
    w[0] = 0;
    w[1] = 0;
  } else {
    const decel = BALL.rollingMu * BALL.gravity + BALL.rollingLin * s;
    const ns = Math.max(0, s - decel * dt);
    v[0] *= ns / s;
    v[1] *= ns / s;
    // rolling without slipping: w = z x v / R
    w[0] = -v[1] / R;
    w[1] = v[0] / R;
  }
  w[2] *= Math.exp(-dt / BALL.spinZTauGround);
}

function reflectAxis(ball, axis, wallPos, sign, e) {
  // keep the ball on the side given by sign (-1: below wallPos, +1: above)
  const p = ball.p;
  const v = ball.v;
  if (sign < 0 && p[axis] > wallPos - R) {
    p[axis] = wallPos - R;
    if (v[axis] > 0) v[axis] = -v[axis] * e;
    return true;
  }
  if (sign > 0 && p[axis] < wallPos + R) {
    p[axis] = wallPos + R;
    if (v[axis] < 0) v[axis] = -v[axis] * e;
    return true;
  }
  return false;
}

function collideCylinder(ball, cx, cy, r, axisZ, e) {
  // vertical post (axisZ) in XY, or crossbar along Y (circle in XZ)
  const p = ball.p;
  const v = ball.v;
  const a = 0;
  const b = axisZ ? 1 : 2;
  const dx = p[a] - cx;
  const dy = p[b] - cy;
  const d = Math.hypot(dx, dy);
  const minD = r + R;
  if (d >= minD || d < 1e-6) return false;
  const nx = dx / d;
  const ny = dy / d;
  p[a] = cx + nx * minD;
  p[b] = cy + ny * minD;
  const vn = v[a] * nx + v[b] * ny;
  if (vn < 0) {
    v[a] -= (1 + e) * vn * nx;
    v[b] -= (1 + e) * vn * ny;
  }
  return true;
}

function collideGoal(ball, side, events) {
  // side = +1 for the +X goal, -1 for the -X goal
  const p = ball.p;
  const gx = side * PITCH.halfX;
  const postY = GOAL.halfW + GOAL.postR;
  const barZ = GOAL.height + GOAL.postR;
  const lx = (p[0] - gx) * side; // >0 behind the goal line
  if (lx < -0.5 || lx > GOAL.depth + 0.5) return;
  let hit = false;
  if (p[2] < barZ + R) {
    hit = collideCylinder(ball, gx, postY, GOAL.postR, true, BALL.postE) || hit;
    hit = collideCylinder(ball, gx, -postY, GOAL.postR, true, BALL.postE) || hit;
  }
  if (Math.abs(p[1]) < postY + R) hit = collideCylinder(ball, gx, barZ, GOAL.postR, false, BALL.postE) || hit;
  if (hit) events.push({ type: 'post' });
  // net box: x in (goal line, goal line + depth), |y| < postY, z < barZ
  if (lx > 0 && lx < GOAL.depth + R) {
    const inside = Math.abs(p[1]) < postY && p[2] < barZ;
    if (inside) {
      // back of the net, side nets and roof: soft
      let netHit = reflectAxis(ball, 0, gx + side * GOAL.depth, side < 0 ? 1 : -1, BALL.netE);
      netHit = reflectAxis(ball, 1, postY, -1, BALL.netE) || netHit;
      netHit = reflectAxis(ball, 1, -postY, 1, BALL.netE) || netHit;
      netHit = reflectAxis(ball, 2, barZ, -1, BALL.netE) || netHit;
      if (netHit) {
        ball.v[0] *= 0.5;
        ball.v[1] *= 0.5;
        events.push({ type: 'net' });
      }
    } else if (Math.abs(p[1]) < postY + R && p[2] < barZ + R) {
      // outside of the net: push the ball off the side nets / roof
      if (p[2] >= barZ) reflectAxis(ball, 2, barZ, 1, BALL.netE);
      else if (p[1] > 0) reflectAxis(ball, 1, postY, 1, BALL.netE);
      else reflectAxis(ball, 1, -postY, -1, BALL.netE);
    }
  }
}

function collideWorld(ball, events) {
  const before = Math.hypot(ball.v[0], ball.v[1]);
  let board = false;
  board = reflectAxis(ball, 0, PITCH.boardX, -1, BALL.boardE) || board;
  board = reflectAxis(ball, 0, -PITCH.boardX, 1, BALL.boardE) || board;
  board = reflectAxis(ball, 1, PITCH.boardY, -1, BALL.boardE) || board;
  board = reflectAxis(ball, 1, -PITCH.boardY, 1, BALL.boardE) || board;
  if (board && before > 3) events.push({ type: 'board' });
  collideGoal(ball, 1, events);
  collideGoal(ball, -1, events);
}

/** True while the ball has fully crossed the goal line between the posts. */
export function goalSide(ball) {
  const p = ball.p;
  if (Math.abs(p[1]) >= GOAL.halfW || p[2] >= GOAL.height) return 0;
  if (p[0] > PITCH.halfX + R) return 1;
  if (p[0] < -PITCH.halfX - R) return -1;
  return 0;
}

/**
 * Advance the ball by dt seconds. Returns events: bounce, board, post, net.
 * A held ball (keeper) is moved by the match, not here.
 */
export function stepBall(ball, dt) {
  const events = [];
  if (ball.held >= 0) return events;
  const speed = len3(ball.v);
  const n = clamp(Math.ceil((speed * dt) / BALL.maxTravel), 1, BALL.maxSubsteps);
  const h = dt / n;
  for (let i = 0; i < n; i++) {
    const onGround = ball.p[2] <= R + 1e-4 && Math.abs(ball.v[2]) < BALL.bounceMinV;
    if (onGround) {
      roll(ball, h);
    } else {
      const a = airAccel(ball.v, ball.w);
      ball.v[0] += a[0] * h;
      ball.v[1] += a[1] * h;
      ball.v[2] += a[2] * h;
      const decay = Math.exp(-h / BALL.spinTauAir);
      ball.w[0] *= decay;
      ball.w[1] *= decay;
      ball.w[2] *= decay;
    }
    ball.p[0] += ball.v[0] * h;
    ball.p[1] += ball.v[1] * h;
    ball.p[2] += ball.v[2] * h;
    if (ball.p[2] < R) {
      ball.p[2] = R;
      if (ball.v[2] < -BALL.bounceMinV) {
        const impact = -ball.v[2];
        groundImpact(ball);
        if (impact > 2) events.push({ type: 'bounce', speed: impact });
      } else if (ball.v[2] < 0) {
        ball.v[2] = 0;
      }
    }
    collideWorld(ball, events);
  }
  return events;
}

/** Kick: set velocity from a 2D direction, speed and lift (0..1 of speed upward). */
export function kickBall(ball, dir, speed, lift, sideSpin = 0) {
  const d = Math.hypot(dir[0], dir[1]) || 1;
  const dx = dir[0] / d;
  const dy = dir[1] / d;
  const up = clamp(lift, 0, 0.9);
  const flat = Math.sqrt(1 - up * up);
  ball.held = -1;
  ball.v = [dx * speed * flat, dy * speed * flat, speed * up];
  // backspin on lofted balls, plus optional side spin (rad/s, + curls left)
  const back = up > 0.1 ? 8 * up : 0;
  ball.w = [dy * back, -dx * back, sideSpin];
  if (ball.p[2] < R + 0.01) ball.p[2] = R + 0.01;
}

/** Push the ball out of a player cylinder and bounce it off (players are mass-heavy). */
export function collidePlayer(ball, px, py, pvx, pvy, radius, height, e = 0.35) {
  if (ball.held >= 0 || ball.p[2] > height) return false;
  const dx = ball.p[0] - px;
  const dy = ball.p[1] - py;
  const d = Math.hypot(dx, dy);
  const minD = radius + R;
  if (d >= minD || d < 1e-6) return false;
  const nx = dx / d;
  const ny = dy / d;
  ball.p[0] = px + nx * minD;
  ball.p[1] = py + ny * minD;
  const rvx = ball.v[0] - pvx;
  const rvy = ball.v[1] - pvy;
  const vn = rvx * nx + rvy * ny;
  if (vn < 0) {
    ball.v[0] -= (1 + e) * vn * nx;
    ball.v[1] -= (1 + e) * vn * ny;
  }
  return true;
}
