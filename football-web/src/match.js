// Match simulation: players, ball touches, keepers, goals, clock.
// No rendering here, so the whole match runs headless in tests.

import * as AI from './ai.js';
import { createBall, resetBall, stepBall, kickBall, collidePlayer, goalSide } from './ball.js';
import { BALL, GOAL, MATCH, PITCH, PLAYER } from './consts.js';

const { add, sub, scale, dot, length, dist, clamp, safeNormal } = AI;
const AI_TICK = 0.1;

export function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const emptyInput = () => ({
  move: [0, 0],
  sprint: false,
  shootHeld: false,
  shootReleased: false,
  pass: false,
  lob: false,
  switchPlayer: false,
  tackle: false,
});

function makePlayer(id, team, slot, role) {
  return {
    id,
    team,
    slot,
    role,
    isAI: true,
    pos: [0, 0],
    vel: [0, 0],
    facing: team === 0 ? 0 : Math.PI,
    mem: AI.newMemory(),
    out: { target: [0, 0], speed: 0, state: AI.HOLD, kick: AI.KICK_NONE },
    nextThink: 0,
    lastTouch: -9,
    kickAnim: -9, // time of the last kick (for the leg swing)
    kickType: 'shoot',
    tackleUntil: -9,
    tackleDir: [1, 0],
    lastTackle: -9,
    stunUntil: -9,
    diveUntil: -9,
    diveDir: 0,
    holdSince: -9,
    runPhase: Math.random() * 6,
  };
}

export function createMatch(opts = {}) {
  const teamSize = clamp(opts.teamSize ?? 4, 2, 5);
  const m = {
    teamSize,
    difficulty: AI.DIFFICULTIES[opts.difficulty ?? 'Normal'] ?? AI.DIFFICULTIES.Normal,
    lengthSec: opts.lengthSec ?? MATCH.lengthSec,
    humanTeam: opts.humanTeam ?? 0, // -1: AI vs AI
    rng: mulberry32(opts.seed ?? Date.now()),
    time: 0,
    clock: 0,
    score: [0, 0],
    phase: 'kickoff',
    phaseUntil: MATCH.kickoffPause,
    kickoffTeam: 0,
    ball: createBall(),
    players: [],
    teamMem: [
      { chaserId: -1, since: 0 },
      { chaserId: -1, since: 0 },
    ],
    ctx: [
      { chaserId: -1, possTeam: -1, possId: -1 },
      { chaserId: -1, possTeam: -1, possId: -1 },
    ],
    controlledId: -1,
    shootCharge: 0,
    queuedKick: null,
    lastAutoSwitch: 0,
    lastScorer: -1,
    passTarget: -1,
    passTime: -9,
    input: emptyInput(),
    events: [],
    stats: { shots: [0, 0], kicks: 0 },
  };
  let id = 0;
  for (let team = 0; team < 2; team++) {
    const table = AI.FORMATIONS[teamSize];
    for (let slot = 0; slot < teamSize; slot++) m.players.push(makePlayer(id++, team, slot, table[slot][0]));
  }
  if (m.humanTeam >= 0) {
    const first = m.players.find((p) => p.team === m.humanTeam && p.role === AI.ATTACKER);
    setControlled(m, first.id);
  }
  setupKickoff(m, 0);
  return m;
}

function setControlled(m, id) {
  for (const p of m.players) p.isAI = p.id !== id;
  m.controlledId = id;
  m.shootCharge = 0;
  m.queuedKick = null;
}

function emit(m, type, data = {}) {
  m.events.push({ type, t: m.time, ...data });
}

export function setupKickoff(m, team) {
  m.kickoffTeam = team;
  resetBall(m.ball, 0, 0);
  for (const p of m.players) {
    const slot = AI.formationSlot(p.team, m.teamSize, p.slot, [0, 0]);
    const ad = AI.attackDir(p.team);
    let x = Math.min(slot[0] * ad, -1.5) * ad; // own half
    if (p.role !== AI.KEEPER && Math.abs(slot[1]) < PITCH.centreR && Math.abs(x) < PITCH.centreR + 0.5) {
      x = -(PITCH.centreR + 0.5) * ad;
    }
    p.pos = [x, slot[1]];
    p.vel = [0, 0];
    p.facing = ad > 0 ? 0 : Math.PI;
    p.mem = AI.newMemory();
    p.celebrate = false;
    p.stunUntil = -9;
    p.tackleUntil = -9;
    p.diveUntil = -9;
  }
  // kicker stands by the ball
  const kicker = m.players.find((p) => p.team === team && p.role === AI.ATTACKER);
  if (kicker) {
    const ad = AI.attackDir(team);
    kicker.pos = [-0.6 * ad, 0.15];
    if (m.humanTeam === team) setControlled(m, kicker.id);
  }
  m.teamMem = [
    { chaserId: -1, since: m.time },
    { chaserId: -1, since: m.time },
  ];
  m.phase = 'kickoff';
  m.phaseUntil = m.time + MATCH.kickoffPause;
}

function snapshot(m) {
  return {
    ballPos: [m.ball.p[0], m.ball.p[1]],
    ballVel: [m.ball.v[0], m.ball.v[1]],
    ballHeight: m.ball.p[2],
    time: m.time,
    players: m.players.map((p) => ({ id: p.id, team: p.team, pos: p.pos, vel: p.vel, isAI: p.isAI, slot: p.slot, role: p.role })),
  };
}

const ballFlat = (m) => [m.ball.p[0], m.ball.p[1]];
const dirOf = (a) => [Math.cos(a), Math.sin(a)];

function doKick(m, p, dir, speed, lift, kind, spin = 0) {
  kickBall(m.ball, dir, speed, lift, spin);
  m.ball.lastTouch = p.id;
  m.ball.lastTeam = p.team;
  p.lastTouch = m.time;
  p.kickAnim = m.time;
  p.kickType = kind;
  p.facing = Math.atan2(dir[1], dir[0]);
  m.stats.kicks += 1;
  if (kind === 'shoot') m.stats.shots[p.team] += 1;
  emit(m, 'kick', { kind, speed, team: p.team, id: p.id });
}

// ------------------------------------------------------------------ human
function bestPassTarget(m, p, dir) {
  let best = null;
  let bestScore = -1e9;
  const bp = ballFlat(m);
  for (const q of m.players) {
    if (q.team !== p.team || q.id === p.id) continue;
    const to = sub(q.pos, bp);
    const d = length(to);
    if (d < 2) continue;
    const align = dot(safeNormal(to), dir);
    if (align < 0.2) continue;
    const score = align * 3 - d * 0.06 - (q.role === AI.KEEPER ? 1.5 : 0);
    if (score > bestScore) {
      bestScore = score;
      best = q;
    }
  }
  return best;
}

function humanKick(m, p, kind) {
  const inDir = length(m.input.move) > 0.2 ? safeNormal(m.input.move) : dirOf(p.facing);
  if (kind === 'shoot') {
    const power = clamp(m.shootCharge, 0.15, 1);
    let dir = inDir;
    const toGoal = safeNormal(sub(AI.oppGoal(p.team), ballFlat(m)));
    // aim assist toward the goal when roughly facing it
    if (dot(dir, toGoal) > 0.55) dir = safeNormal(add(scale(dir, 0.55), scale(toGoal, 0.45)));
    const side = (m.input.move[0] * dir[1] - m.input.move[1] * dir[0]) * -6;
    doKick(m, p, dir, 11 + 17 * power, 0.04 + 0.22 * power, 'shoot', side);
    return;
  }
  const lob = kind === 'lob';
  const mate = bestPassTarget(m, p, inDir);
  if (mate) {
    const lead = AI.passLeadPoint(ballFlat(m), { pos: mate.pos, vel: mate.vel });
    const d = dist(lead, ballFlat(m));
    const dir = safeNormal(sub(lead, ballFlat(m)), inDir);
    if (lob) doKick(m, p, dir, clamp(5 + d * 0.62, 8, 19), 0.55, 'pass');
    if (lob) p.kickType = 'lob';
    else doKick(m, p, dir, clamp(5 + d * 0.75, 7, 19), 0.02, 'pass');
    m.passTarget = mate.id;
    m.passTime = m.time;
  } else {
    doKick(m, p, inDir, lob ? 14 : 12, lob ? 0.55 : 0.02, 'pass');
    if (lob) p.kickType = 'lob';
  }
}

function switchToBest(m, excludeCurrent) {
  const bp = ballFlat(m);
  let best = null;
  let bestD = 1e9;
  for (const p of m.players) {
    if (p.team !== m.humanTeam || p.role === AI.KEEPER) continue;
    if (excludeCurrent && p.id === m.controlledId) continue;
    const d = dist(p.pos, bp);
    if (d < bestD) {
      best = p;
      bestD = d;
    }
  }
  if (best) {
    setControlled(m, best.id);
    emit(m, 'switch', { id: best.id });
  }
}

function updateHuman(m, dt) {
  const p = m.players.find((q) => q.id === m.controlledId);
  if (!p) return;
  const inp = m.input;
  if (inp.switchPlayer) switchToBest(m, true);
  const cur = m.players.find((q) => q.id === m.controlledId);
  // auto switch: a pass reached a mate, or a mate is much closer to a loose ball
  if (m.passTarget >= 0 && m.time - m.passTime < 3) {
    const mate = m.players.find((q) => q.id === m.passTarget);
    if (mate && dist(mate.pos, ballFlat(m)) < 3.5 && m.ball.lastTeam === m.humanTeam) {
      setControlled(m, mate.id);
      m.passTarget = -1;
    }
  } else if (m.time - m.lastAutoSwitch > 0.8 && !inp.shootHeld) {
    m.lastAutoSwitch = m.time;
    const bp = ballFlat(m);
    const myD = dist(cur.pos, bp);
    const best = m.players
      .filter((q) => q.team === m.humanTeam && q.role !== AI.KEEPER)
      .reduce((a, q) => (dist(q.pos, bp) < dist(a.pos, bp) ? q : a), cur);
    if (best.id !== cur.id && dist(best.pos, bp) < myD - 5) setControlled(m, best.id);
  }
  const me = m.players.find((q) => q.id === m.controlledId);
  if (m.time < me.stunUntil || m.time < me.tackleUntil) return;
  const maxS = inp.sprint ? PLAYER.sprintSpeed : PLAYER.runSpeed;
  const mv = length(inp.move) > 1 ? safeNormal(inp.move) : inp.move;
  me.desired = scale(mv, maxS);
  if (inp.shootHeld) m.shootCharge = Math.min(1, m.shootCharge + dt / 0.9);
  const near = dist(me.pos, ballFlat(m)) <= PLAYER.kickReach && m.ball.p[2] < 1.2 && m.ball.held < 0;
  if (inp.shootReleased) {
    m.queuedKick = { kind: 'shoot', until: m.time + 0.3, charge: m.shootCharge };
  } else if (inp.pass) m.queuedKick = { kind: 'pass', until: m.time + 0.3 };
  else if (inp.lob) m.queuedKick = { kind: 'lob', until: m.time + 0.3 };
  if (m.queuedKick && m.time > m.queuedKick.until) {
    m.queuedKick = null;
    m.shootCharge = 0;
  }
  if (m.queuedKick && near && m.time - me.lastTouch > 0.12) {
    if (m.queuedKick.charge !== undefined) m.shootCharge = m.queuedKick.charge;
    humanKick(m, me, m.queuedKick.kind);
    m.queuedKick = null;
    m.shootCharge = 0;
  }
  if (inp.tackle && m.time - me.lastTackle > PLAYER.tackleCooldown) startTackle(m, me);
}

function startTackle(m, p) {
  p.lastTackle = m.time;
  p.tackleUntil = m.time + PLAYER.tackleTime;
  const toBall = sub(ballFlat(m), p.pos);
  const d = length(toBall) < 3 ? safeNormal(toBall, dirOf(p.facing)) : dirOf(p.facing);
  p.tackleDir = d;
  p.facing = Math.atan2(d[1], d[0]);
  p.vel = scale(d, PLAYER.tackleSpeed);
  emit(m, 'tackle', { id: p.id });
}

// ------------------------------------------------------------------ AI
function updateAI(m) {
  const world = snapshot(m);
  for (let team = 0; team < 2; team++) {
    const [mem, ctx] = AI.updateTeam(world, team, m.teamMem[team]);
    m.teamMem[team] = mem;
    m.ctx[team] = ctx;
  }
  for (const p of m.players) {
    if (!p.isAI) continue;
    if (m.time < p.nextThink) continue;
    p.nextThink = m.time + AI_TICK;
    if (m.ball.held === p.id) continue; // keeper distribution is separate
    const [mem, out] = AI.decide(p.id, world, m.ctx[p.team], p.mem, m.difficulty, m.rng);
    p.mem = mem;
    p.out = out;
    if (m.ball.held >= 0 && m.players[m.ball.held].team !== p.team) {
      // a keeper holds the ball: drop back into shape instead of pressing
      const slot = AI.formationSlot(p.team, m.teamSize, p.slot, world.ballPos);
      p.out = { target: slot, speed: PLAYER.jogSpeed, state: AI.HOLD, kick: AI.KICK_NONE };
      continue;
    }
    if (out.kick === AI.KICK_SHOOT || out.kick === AI.KICK_PASS) {
      const bp = ballFlat(m);
      if (m.ball.held < 0 && dist(p.pos, bp) <= PLAYER.kickReach && m.ball.p[2] < 1.0) {
        const shot = out.kick === AI.KICK_SHOOT;
        const d = shot ? 0 : dist(bp, out.mateId >= 0 ? m.players[out.mateId].pos : bp);
        const speed = shot ? PLAYER.shootSpeed * (0.75 + 0.25 * m.rng()) : clamp(5 + d * 0.75, 7, PLAYER.passSpeed + 4);
        const lift = shot ? 0.06 + 0.1 * m.rng() : 0.02;
        doKick(m, p, out.kickDir, speed, lift, shot ? 'shoot' : 'pass', shot ? (m.rng() - 0.5) * 8 : 0);
      }
    }
  }
}

function aiDesired(m, p) {
  if (m.time < p.diveUntil) return p.vel;
  const o = p.out;
  const steer = AI.steerInput(p.pos, o.target, o.speed, PLAYER.runSpeed);
  return scale(steer, PLAYER.runSpeed);
}

// ------------------------------------------------------------------ keepers
function inOwnBox(p, pos) {
  return AI.ballInOwnBox(pos, p.team);
}

function updateKeeper(m, p) {
  const ball = m.ball;
  if (ball.held === p.id) {
    const ad = AI.attackDir(p.team);
    ball.p = [p.pos[0] + 0.35 * ad, p.pos[1], 1.0];
    ball.v = [0, 0, 0];
    p.desired = [0, 0];
    if (m.time - p.holdSince > PLAYER.keeperHoldTime) distribute(m, p);
    return;
  }
  if (ball.held >= 0 || !inOwnBox(p, ballFlat(m))) return;
  // dive at a shot that will pass out of reach
  const v = ball.v;
  const g = AI.ownGoal(p.team);
  const toward = (g[0] - ball.p[0]) * v[0] > 0 && Math.hypot(v[0], v[1]) > 9;
  if (toward && m.time > p.diveUntil + 0.6) {
    const t = (p.pos[0] - ball.p[0]) / v[0];
    if (t > 0 && t < 0.6) {
      const y = ball.p[1] + v[1] * t;
      const dy = y - p.pos[1];
      if (Math.abs(dy) > 0.5 && Math.abs(dy) < 2.6) {
        p.diveUntil = m.time + 0.55;
        p.diveDir = Math.sign(dy);
        p.vel = [0, Math.sign(dy) * Math.min(7.5, Math.abs(dy) / Math.max(t, 0.15))];
        emit(m, 'dive', { id: p.id });
      }
    }
  }
  const reach = m.time < p.diveUntil ? PLAYER.keeperDiveReach : PLAYER.keeperReach;
  const d = dist(p.pos, ballFlat(m));
  const catchable = d < reach && ball.p[2] < 2.3 && m.time - p.lastTouch > 0.6;
  if (catchable && (ball.lastTeam !== p.team || Math.hypot(v[0], v[1]) < 4)) {
    const fast = Math.hypot(v[0], v[1], v[2]);
    // very hard shots can be parried instead of held
    if (fast > 22 && m.rng() < 0.45) {
      const ad = AI.attackDir(p.team);
      ball.v = [ad * 6, (m.rng() - 0.5) * 14, 3];
      ball.lastTeam = p.team;
      ball.lastTouch = p.id;
      emit(m, 'save', { id: p.id, parry: true });
      return;
    }
    ball.held = p.id;
    ball.lastTeam = p.team;
    ball.lastTouch = p.id;
    p.holdSince = m.time;
    emit(m, 'save', { id: p.id, parry: false });
  }
}

function distribute(m, p) {
  const world = snapshot(m);
  world.ballHeight = 0.11;
  let best = null;
  for (const mate of AI.matesOf(world, world.players[p.id])) {
    const [u, pt] = AI.scorePass(world.players[p.id], mate, world);
    if (u > 0 && (!best || u > best.u)) best = { u, pt };
  }
  m.ball.held = -1;
  m.ball.p[2] = 0.5;
  const ad = AI.attackDir(p.team);
  if (best) {
    const d = dist(best.pt, p.pos);
    doKick(m, p, safeNormal(sub(best.pt, ballFlat(m))), clamp(5 + d * 0.75, 7, 18), 0.05, 'pass');
  } else {
    doKick(m, p, [ad, (m.rng() - 0.5) * 0.8], 20, 0.45, 'pass');
  }
  p.mem = { ...p.mem, lastKickTime: m.time };
}

// ------------------------------------------------------------------ ball touches
function wantsBall(m, p) {
  if (!p.isAI) return true;
  return p.out.state === AI.CHASE || p.out.state === AI.PRESS;
}

function aiMayTouch(m, p) {
  if (!p.isAI) return true;
  const since = p.mem.inReachSince;
  return since >= 0 && m.time - since >= m.difficulty.reactionTime * 0.6;
}

function ballTouches(m) {
  const ball = m.ball;
  if (ball.held >= 0) return;
  const bp = ballFlat(m);
  for (const p of m.players) {
    if (m.time < p.stunUntil) continue;
    const toBall = sub(bp, p.pos);
    const d = length(toBall);
    // slide tackle: knock the ball away
    if (m.time < p.tackleUntil && d < PLAYER.tackleReach && ball.p[2] < 0.6) {
      const dir = safeNormal(add(p.tackleDir, scale(safeNormal(toBall), 0.5)), p.tackleDir);
      kickBall(ball, dir, 9 + m.rng() * 3, 0.08);
      ball.lastTouch = p.id;
      ball.lastTeam = p.team;
      p.lastTouch = m.time;
      for (const q of m.players) {
        if (q.team !== p.team && dist(q.pos, bp) < 1.3 && m.time - q.lastTouch < 0.8) {
          q.stunUntil = m.time + PLAYER.stunTime;
          emit(m, 'foul-free-tackle', { id: q.id });
        }
      }
      continue;
    }
    if (!wantsBall(m, p) || ball.p[2] > 0.6 || m.time - p.lastTouch < PLAYER.dribbleCooldown) continue;
    if (m.time - p.kickAnim < 0.25) continue;
    const rel = [ball.v[0] - p.vel[0], ball.v[1] - p.vel[1]];
    const relS = length(rel);
    // first touch: damp a fast ball coming at the player
    if (d < PLAYER.trapReach && relS > 4 && dot(rel, toBall) < 0 && aiMayTouch(m, p)) {
      ball.v[0] = p.vel[0] + rel[0] * 0.15;
      ball.v[1] = p.vel[1] + rel[1] * 0.15;
      ball.v[2] = Math.min(ball.v[2], 0);
      ball.lastTouch = p.id;
      ball.lastTeam = p.team;
      p.lastTouch = m.time;
      emit(m, 'trap', { id: p.id });
      continue;
    }
    // dribble: nudge the ball ahead in the move direction
    const sp = length(p.vel);
    if (d < PLAYER.dribbleReach && sp > 1.0 && relS < 7 && aiMayTouch(m, p)) {
      const mv = safeNormal(p.vel);
      if (dot(mv, safeNormal(toBall)) < -0.2) continue; // ball behind
      const touch = sp * 1.32 + 0.7;
      ball.v[0] = mv[0] * touch;
      ball.v[1] = mv[1] * touch;
      ball.lastTouch = p.id;
      ball.lastTeam = p.team;
      p.lastTouch = m.time;
      emit(m, 'dribble', { id: p.id });
    }
  }
}

// ------------------------------------------------------------------ movement
function movePlayers(m, dt) {
  for (const p of m.players) {
    let desired;
    if (m.time < p.stunUntil) desired = [0, 0];
    else if (m.time < p.tackleUntil) desired = scale(p.tackleDir, PLAYER.tackleSpeed * 0.6);
    else if (p.isAI) desired = aiDesired(m, p);
    else desired = p.desired ?? [0, 0];
    if (p.role === AI.KEEPER && p.isAI && m.ball.held === p.id) desired = [0, 0];
    if (m.time < p.diveUntil) {
      p.vel = scale(p.vel, Math.exp(-dt * 2.5));
    } else {
      const dv = sub(desired, p.vel);
      const dvl = length(dv);
      const maxDv = PLAYER.accel * dt;
      p.vel = dvl > maxDv ? add(p.vel, scale(dv, maxDv / dvl)) : desired;
    }
    p.pos = add(p.pos, scale(p.vel, dt));
    p.pos = [clamp(p.pos[0], -PITCH.boardX + 0.4, PITCH.boardX - 0.4), clamp(p.pos[1], -PITCH.boardY + 0.4, PITCH.boardY - 0.4)];
    p.pos = keepOutOfGoals(p.pos);
    const s = length(p.vel);
    if (m.time >= p.diveUntil && m.time >= p.tackleUntil) {
      let want = p.facing;
      if (s > 0.4) want = Math.atan2(p.vel[1], p.vel[0]);
      else if (dist(p.pos, ballFlat(m)) < 6) want = Math.atan2(m.ball.p[1] - p.pos[1], m.ball.p[0] - p.pos[0]);
      let da = want - p.facing;
      da = Math.atan2(Math.sin(da), Math.cos(da));
      p.facing += da * Math.min(1, dt * 10);
    }
    p.runPhase += dt * (2 + s * 1.9);
  }
  // keep players apart
  for (let i = 0; i < m.players.length; i++) {
    for (let j = i + 1; j < m.players.length; j++) {
      const a = m.players[i];
      const b = m.players[j];
      const d = sub(b.pos, a.pos);
      const L = length(d);
      const minD = PLAYER.radius * 2;
      if (L < minD && L > 1e-6) {
        const push = scale(d, (minD - L) / L / 2);
        a.pos = sub(a.pos, push);
        b.pos = add(b.pos, push);
      }
    }
  }
}

// players may stand in the goal mouth but not walk through the side or back nets
function keepOutOfGoals(pos) {
  const r = PLAYER.radius;
  const ax = Math.abs(pos[0]);
  const ay = Math.abs(pos[1]);
  const netY = GOAL.halfW + GOAL.postR;
  if (ax < PITCH.halfX - r || ax > PITCH.halfX + GOAL.depth + r || ay > netY + r) return pos;
  const sx = Math.sign(pos[0]);
  const insideMouth = ay < netY - r;
  if (insideMouth) return [sx * Math.min(ax, PITCH.halfX + GOAL.depth - r), pos[1]];
  // outside the side net: push sideways or back onto the pitch, whichever is shorter
  const outY = netY + r - ay;
  const outX = ax - (PITCH.halfX - r);
  return outY < outX ? [pos[0], Math.sign(pos[1]) * (netY + r)] : [sx * (PITCH.halfX - r), pos[1]];
}

function collideBallPlayers(m) {
  for (const p of m.players) {
    const h = m.time < p.diveUntil ? 0.8 : PLAYER.height;
    if (collidePlayer(m.ball, p.pos[0], p.pos[1], p.vel[0], p.vel[1], PLAYER.radius, h) && m.ball.lastTouch !== p.id) {
      m.ball.lastTouch = p.id;
      m.ball.lastTeam = p.team;
    }
  }
}

// ------------------------------------------------------------------ main step
export function stepMatch(m, dt, input = emptyInput()) {
  m.events = [];
  m.input = input;
  m.time += dt;
  if (m.phase === 'end') {
    stepBall(m.ball, dt);
    return m.events;
  }
  if (m.phase === 'kickoff') {
    if (m.time >= m.phaseUntil) {
      m.phase = 'play';
      emit(m, 'whistle', { kind: 'start' });
    } else {
      if (m.humanTeam >= 0 && input.shootHeld) m.shootCharge = 0;
      return m.events;
    }
  }
  if (m.phase === 'goal') {
    for (const ev of stepBall(m.ball, dt)) emit(m, ev.type, ev);
    celebrate(m);
    movePlayers(m, dt);
    if (m.time >= m.phaseUntil) {
      if (m.clock >= m.lengthSec) endMatch(m);
      else {
        setupKickoff(m, 1 - m.lastScorer);
        if (m.humanTeam >= 0) setControlled(m, m.players.find((p) => p.team === m.humanTeam && p.role === AI.ATTACKER).id);
      }
    }
    return m.events;
  }
  // play
  m.clock += dt;
  if (m.humanTeam >= 0) updateHuman(m, dt);
  updateAI(m);
  for (const p of m.players) if (p.role === AI.KEEPER && p.isAI) updateKeeper(m, p);
  movePlayers(m, dt);
  ballTouches(m);
  for (const ev of stepBall(m.ball, dt)) emit(m, ev.type, ev);
  collideBallPlayers(m);
  const side = goalSide(m.ball);
  if (side !== 0) {
    const team = side > 0 ? 0 : 1;
    m.score[team] += 1;
    m.lastScorer = team;
    m.goalScorer = m.ball.lastTeam === team ? m.ball.lastTouch : -1;
    m.goalTime = m.time;
    m.phase = 'goal';
    m.phaseUntil = m.time + MATCH.goalPause;
    m.ball.v = [m.ball.v[0] * 0.3, m.ball.v[1] * 0.3, m.ball.v[2] * 0.3];
    emit(m, 'goal', { team, scorer: m.ball.lastTeam === team ? m.ball.lastTouch : -1, own: m.ball.lastTeam !== team });
    return m.events;
  }
  if (m.clock >= m.lengthSec) endMatch(m);
  return m.events;
}

function celebrate(m) {
  const team = m.lastScorer;
  const ad = AI.attackDir(team);
  const scorer = m.players.find((p) => p.id === m.goalScorer) ?? m.players.find((p) => p.team === team && p.role === AI.ATTACKER);
  const corner = [ad * (PITCH.halfX - 1.5), (scorer.pos[1] >= 0 ? 1 : -1) * (PITCH.halfY - 1.5)];
  for (const p of m.players) {
    p.isAI = true;
    if (p.team === team && p.role !== AI.KEEPER) {
      const target = p.id === scorer.id ? corner : add(corner, scale(safeNormal(sub(p.pos, corner)), 1.6));
      p.out = { target, speed: p.id === scorer.id ? PLAYER.runSpeed : PLAYER.runSpeed * 0.95, state: AI.HOLD, kick: AI.KICK_NONE };
      p.celebrate = dist(p.pos, corner) < 4 || m.time - m.goalTime > 1.6;
    } else {
      p.out = { target: p.pos, speed: 0, state: AI.HOLD, kick: AI.KICK_NONE };
    }
  }
}

function endMatch(m) {
  m.phase = 'end';
  m.clock = m.lengthSec;
  emit(m, 'whistle', { kind: 'end' });
}

export { BALL };
