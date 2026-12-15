// Football AI decision core: JS port of football-roadmap/ai/ai_brain.py
// (the reference for AC_FootballAI). Same functions, same rules, metres.
// Pure functions: they read a world snapshot and return new objects.

import { GOAL, PITCH, PLAYER } from './consts.js';

export const KEEPER = 'Keeper';
export const DEFENDER = 'Defender';
export const ATTACKER = 'Attacker';
export const CHASE = 'ChaseBall';
export const SUPPORT = 'SupportAttack';
export const HOLD = 'HoldShape';
export const PRESS = 'Press';
export const MARK = 'Mark';
export const KEEP = 'Keeper';
export const KICK_NONE = 'None';
export const KICK_SHOOT = 'Shoot';
export const KICK_PASS = 'Pass';
export const DRIBBLE = 'Dribble';

const C = Object.freeze({
  pitchMargin: 0.5,
  kickReach: PLAYER.kickReach,
  capsuleRadius: PLAYER.radius,
  ballRadius: 0.11,
  aerialHeight: 1.0,
  runSpeed: PLAYER.runSpeed,
  jogSpeed: PLAYER.jogSpeed,
  dribbleSpeed: PLAYER.dribbleSpeed,
  arriveRadius: 1.0,
  rollDecelConst: 0.785,
  rollDecelLin: 0.1,
  ballTimeStep: 0.05,
  ballTimeMax: 4.0,
  interceptStep: 0.1,
  interceptSteps: 25,
  chaseSwitchMargin: 0.35,
  chaseMinHold: 0.6,
  humanChaseBias: 0.8,
  approachBehind: 0.4,
  controlDist: 1.0,
  controlMaxRelSpeed: 4.5,
  shotRange: 14.0,
  shotMinAngleDeg: 8.0,
  shotAngleRefDeg: 40.0,
  shotAimInset: 0.3,
  shotAimSamples: 5,
  shotLaneMargin: 0.3,
  shootBase: 0.35,
  shootWRange: 0.45,
  shootWAngle: 0.2,
  passLaneMargin: 0.6,
  passLaneGrow: 0.1,
  passMin: 3.0,
  passMax: 18.0,
  passBase: 0.3,
  passWProgress: 0.35,
  passWOpen: 0.25,
  passWThreat: 0.2,
  passProgressRef: 8.0,
  passOpenRef: 5.0,
  dribbleBase: 0.45,
  dribbleAhead: 3.0,
  dribbleConeDot: 0.5,
  dribbleSpaceRef: 4.0,
  keeperDepth: 1.2,
  keeperYInset: 0.2,
  keeperBoxX: 5.0,
  keeperBoxY: 8.0,
  shotAlertSpeed: 12.0,
  shiftX: 0.35,
  shiftY: 0.25,
  slotMinX: -0.85,
  slotMaxX: 0.75,
  slotMaxY: 0.8,
  supportAhead: 3.0,
  supportWidth: 4.0,
  markDist: 1.5,
  pressDist: 0.8,
});
export const AI_CONST = C;

export const FORMATIONS = Object.freeze({
  1: [[ATTACKER, 0.0, 0.0]],
  2: [[KEEPER, -0.92, 0.0], [ATTACKER, 0.1, 0.0]],
  3: [[KEEPER, -0.92, 0.0], [DEFENDER, -0.45, 0.0], [ATTACKER, 0.2, 0.0]],
  4: [[KEEPER, -0.92, 0.0], [DEFENDER, -0.45, 0.0], [ATTACKER, 0.15, -0.45], [ATTACKER, 0.15, 0.45]],
  5: [[KEEPER, -0.92, 0.0], [DEFENDER, -0.5, -0.4], [DEFENDER, -0.5, 0.4], [ATTACKER, 0.1, -0.5], [ATTACKER, 0.2, 0.4]],
});

export const DIFFICULTIES = Object.freeze({
  Easy: { reactionTime: 0.45, aimErrorDeg: 8.0, speedScale: 0.8 },
  Normal: { reactionTime: 0.25, aimErrorDeg: 4.0, speedScale: 0.9 },
  Hard: { reactionTime: 0.1, aimErrorDeg: 1.5, speedScale: 1.0 },
});

// ------------------------------------------------------------- math helpers
export const add = (a, b) => [a[0] + b[0], a[1] + b[1]];
export const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
export const scale = (a, s) => [a[0] * s, a[1] * s];
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1];
export const length = (a) => Math.hypot(a[0], a[1]);
export const dist = (a, b) => length(sub(a, b));
export const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));

export function safeNormal(a, fallback = [0, 0]) {
  const n = length(a);
  if (!Number.isFinite(n) || n < 1e-5) return fallback;
  return [a[0] / n, a[1] / n];
}

export function clampToPitch(p) {
  // the arena is walled by the ad boards, so targets may go past the lines
  const hx = PITCH.boardX - C.pitchMargin;
  const hy = PITCH.boardY - C.pitchMargin;
  return [clamp(p[0], -hx, hx), clamp(p[1], -hy, hy)];
}

export const attackDir = (team) => (team === 0 ? 1 : -1);
export const ownGoal = (team) => [-attackDir(team) * PITCH.halfX, 0];
export const oppGoal = (team) => [attackDir(team) * PITCH.halfX, 0];
export const findPlayer = (world, id) => world.players.find((p) => p.id === id) ?? null;
export const opponentsOf = (world, team) => world.players.filter((p) => p.team !== team);
export const matesOf = (world, me) => world.players.filter((p) => p.team === me.team && p.id !== me.id);

// ------------------------------------------------------------- ball prediction
export function rollDistance(speed, t) {
  if (speed <= 0 || t <= 0) return 0;
  const k = C.rollDecelLin;
  const c = C.rollDecelConst;
  const tStop = Math.log((speed + c / k) / (c / k)) / k;
  const tt = Math.min(t, tStop);
  return ((speed + c / k) * (1 - Math.exp(-k * tt))) / k - (c * tt) / k;
}

export function ballTimeToDistance(speed, distance) {
  for (let t = 0; t < C.ballTimeMax; t += C.ballTimeStep) {
    if (rollDistance(speed, t) >= distance) return t;
  }
  return C.ballTimeMax;
}

export function predictBallPos(world, t) {
  const d = safeNormal(world.ballVel);
  return clampToPitch(add(world.ballPos, scale(d, rollDistance(length(world.ballVel), t))));
}

export const timeToReach = (pos, point, speed) => Math.max(0, dist(pos, point) - C.kickReach) / Math.max(speed, 0.01);

export function estimateIntercept(pos, speed, world) {
  let bp = world.ballPos;
  for (let i = 0; i <= C.interceptSteps; i++) {
    const t = i * C.interceptStep;
    bp = predictBallPos(world, t);
    if (timeToReach(pos, bp, speed) <= t) return [t, bp];
  }
  return [C.interceptSteps * C.interceptStep + timeToReach(pos, bp, speed), bp];
}

// ------------------------------------------------------------- team level
export function assignRoles(teamPlayers) {
  const ais = teamPlayers.filter((p) => p.isAI).sort((a, b) => a.id - b.id);
  const humans = teamPlayers.filter((p) => !p.isAI).sort((a, b) => a.id - b.id);
  const ordered = [...ais, ...humans];
  const table = FORMATIONS[ordered.length] ?? FORMATIONS[4];
  return ordered.map((p, i) => {
    const slot = Math.min(i, table.length - 1);
    return { ...p, slot, role: table[slot][0] };
  });
}

export function ballInOwnBox(ball, team) {
  const g = ownGoal(team);
  return Math.abs(ball[0] - g[0]) < C.keeperBoxX && Math.abs(ball[1]) < C.keeperBoxY;
}

export function chaseTime(p, world) {
  const [t] = estimateIntercept(p.pos, C.runSpeed, world);
  return p.isAI ? t : t * C.humanChaseBias;
}

export const isChaseCandidate = (p, world) => p.role !== KEEPER || ballInOwnBox(world.ballPos, p.team);

export function selectChaser(world, team, mem) {
  let bestId = -1;
  let bestT = 1e9;
  let curT = -1;
  for (const p of world.players) {
    if (p.team !== team || !isChaseCandidate(p, world)) continue;
    const t = chaseTime(p, world);
    if (t < bestT) {
      bestId = p.id;
      bestT = t;
    }
    if (p.id === mem.chaserId) curT = t;
  }
  if (bestId < 0) return { chaserId: -1, since: world.time };
  if (curT < 0) return { chaserId: bestId, since: world.time };
  const held = world.time - mem.since;
  if (bestId !== mem.chaserId && bestT < curT - C.chaseSwitchMargin && held >= C.chaseMinHold) {
    return { chaserId: bestId, since: world.time };
  }
  return mem;
}

export function computePossession(world) {
  let bestId = -1;
  let bestTeam = -1;
  let bestD = C.controlDist;
  for (const p of world.players) {
    const d = dist(p.pos, world.ballPos);
    const rel = length(sub(world.ballVel, p.vel));
    if (d <= bestD && rel < C.controlMaxRelSpeed) {
      bestId = p.id;
      bestTeam = p.team;
      bestD = d;
    }
  }
  return [bestTeam, bestId];
}

export function updateTeam(world, team, mem) {
  const newMem = selectChaser(world, team, mem);
  const [possTeam, possId] = computePossession(world);
  return [newMem, { chaserId: newMem.chaserId, possTeam, possId }];
}

// ------------------------------------------------------------- state machine
export function chooseState(me, ctx) {
  const oppHasBall = ctx.possTeam !== -1 && ctx.possTeam !== me.team;
  if (ctx.chaserId === me.id) return oppHasBall ? PRESS : CHASE;
  if (me.role === KEEPER) return KEEP;
  if (ctx.possTeam === me.team) return me.role === ATTACKER ? SUPPORT : HOLD;
  if (oppHasBall && me.role === DEFENDER) return MARK;
  return HOLD;
}

export function applyReaction(mem, wanted, now, reaction) {
  if (wanted === mem.state) return { ...mem, pending: wanted, pendingSince: now };
  let m = mem;
  if (wanted !== m.pending) m = { ...m, pending: wanted, pendingSince: now };
  if (now - m.pendingSince >= reaction) return { ...m, state: wanted };
  return m;
}

export const newMemory = () => ({ state: HOLD, pending: HOLD, pendingSince: 0, inReachSince: -1, lastKickTime: -99 });

// ------------------------------------------------------------- movement targets
export function formationSlot(team, teamSize, slot, ball) {
  const table = FORMATIONS[teamSize] ?? FORMATIONS[4];
  const [role, bx0, by0] = table[Math.min(slot, table.length - 1)];
  const ad = attackDir(team);
  let bx = bx0;
  let by = by0;
  if (role !== KEEPER) {
    bx = clamp(bx + ((ball[0] * ad) / PITCH.halfX) * C.shiftX, C.slotMinX, C.slotMaxX);
    by = clamp(by + ((ball[1] * ad) / PITCH.halfY) * C.shiftY, -C.slotMaxY, C.slotMaxY);
  }
  return clampToPitch([bx * ad * PITCH.halfX, by * ad * PITCH.halfY]);
}

export const teamSize = (world, team) => world.players.filter((p) => p.team === team).length;

export function chaseTarget(me, world) {
  const [, bp] = estimateIntercept(me.pos, C.runSpeed, world);
  const toGoal = safeNormal(sub(oppGoal(me.team), bp), [attackDir(me.team), 0]);
  return clampToPitch(sub(bp, scale(toGoal, C.approachBehind)));
}

export function pressTarget(me, world) {
  const toGoal = safeNormal(sub(ownGoal(me.team), world.ballPos), [-attackDir(me.team), 0]);
  return clampToPitch(add(world.ballPos, scale(toGoal, C.pressDist)));
}

export function supportTarget(me, world, slotPt) {
  const ad = attackDir(me.team);
  const x = Math.max(slotPt[0] * ad, world.ballPos[0] * ad + C.supportAhead) * ad;
  let y = slotPt[1];
  if (Math.abs(y - world.ballPos[1]) < C.supportWidth) {
    y = world.ballPos[1] + (world.ballPos[1] <= 0 ? C.supportWidth : -C.supportWidth);
  }
  return clampToPitch([x, y]);
}

export function markTarget(me, world, ctx, slotPt) {
  const goal = ownGoal(me.team);
  let best = null;
  let bestD = 1e9;
  for (const p of opponentsOf(world, me.team)) {
    if (p.id === ctx.possId || p.role === KEEPER) continue;
    const d = dist(p.pos, goal);
    if (d < bestD) {
      best = p;
      bestD = d;
    }
  }
  if (!best) return slotPt;
  const back = safeNormal(sub(goal, best.pos), [-attackDir(me.team), 0]);
  return clampToPitch(add(best.pos, scale(back, C.markDist)));
}

export function keeperTarget(me, world) {
  const g = ownGoal(me.team);
  const ad = attackDir(me.team);
  const yLim = GOAL.halfW - C.keeperYInset;
  const v = world.ballVel;
  const towardGoal = (g[0] - world.ballPos[0]) * v[0] > 0;
  if (length(v) > C.shotAlertSpeed && towardGoal && Math.abs(v[0]) > 0.01) {
    const y = world.ballPos[1] + (v[1] * (g[0] - world.ballPos[0])) / v[0];
    return [[g[0] + ad * C.keeperDepth * 0.5, clamp(y, -yLim, yLim)], C.runSpeed];
  }
  const d = safeNormal(sub(world.ballPos, g), [ad, 0]);
  const t = add(g, scale(d, C.keeperDepth));
  return [[t[0], clamp(t[1], -yLim, yLim)], C.jogSpeed];
}

// ------------------------------------------------------------- on-ball decision
export function isLaneBlocked(a, b, opps, margin, grow) {
  const ab = sub(b, a);
  const L = length(ab);
  if (L < 0.01) return false;
  const d = scale(ab, 1 / L);
  for (const p of opps) {
    const along = dot(sub(p.pos, a), d);
    if (along <= 0 || along > L + C.capsuleRadius) continue;
    const side = Math.abs(d[0] * (p.pos[1] - a[1]) - d[1] * (p.pos[0] - a[0]));
    if (side < C.capsuleRadius + C.ballRadius + margin + along * grow) return true;
  }
  return false;
}

export function goalOpenAngleDeg(pos, team) {
  const g = oppGoal(team);
  const a = safeNormal(sub([g[0], GOAL.halfW], pos));
  const b = safeNormal(sub([g[0], -GOAL.halfW], pos));
  return (Math.acos(clamp(dot(a, b), -1, 1)) * 180) / Math.PI;
}

export function scoreShoot(me, world) {
  const g = oppGoal(me.team);
  const d = dist(world.ballPos, g);
  const angle = goalOpenAngleDeg(world.ballPos, me.team);
  if (d > C.shotRange || angle < C.shotMinAngleDeg) return [0, g];
  const opps = opponentsOf(world, me.team);
  let bestPt = null;
  let bestGap = -1;
  for (let i = 0; i < C.shotAimSamples; i++) {
    const y = -GOAL.halfW + C.shotAimInset + (i * (2 * (GOAL.halfW - C.shotAimInset))) / (C.shotAimSamples - 1);
    const pt = [g[0], y];
    if (isLaneBlocked(world.ballPos, pt, opps, C.shotLaneMargin, 0)) continue;
    const gap = Math.min(...opps.map((p) => dist(pt, p.pos)), 1e6);
    if (gap > bestGap) {
      bestPt = pt;
      bestGap = gap;
    }
  }
  if (!bestPt) return [0, g];
  const u = C.shootBase + C.shootWRange * (1 - d / C.shotRange) + C.shootWAngle * clamp(angle / C.shotAngleRefDeg, 0, 1);
  return [u, bestPt];
}

export function passLeadPoint(fromPos, mate) {
  let lead = mate.pos;
  for (let i = 0; i < 2; i++) {
    const t = ballTimeToDistance(PLAYER.passSpeed, dist(fromPos, lead));
    lead = clampToPitch(add(mate.pos, scale(mate.vel, t)));
  }
  return lead;
}

export function scorePass(me, mate, world) {
  const lead = passLeadPoint(world.ballPos, mate);
  const L = dist(world.ballPos, lead);
  const opps = opponentsOf(world, me.team);
  if (L < C.passMin || L > C.passMax) return [0, lead];
  if (isLaneBlocked(world.ballPos, lead, opps, C.passLaneMargin, C.passLaneGrow)) return [0, lead];
  const ad = attackDir(me.team);
  const progress = clamp(((lead[0] - world.ballPos[0]) * ad) / C.passProgressRef, -1, 1);
  const openD = Math.min(...opps.map((p) => dist(lead, p.pos)), C.passOpenRef);
  const threat = clamp(1 - dist(lead, oppGoal(me.team)) / C.shotRange, 0, 1);
  const u = C.passBase + C.passWProgress * progress + C.passWOpen * clamp(openD / C.passOpenRef, 0, 1) + C.passWThreat * threat;
  return [Math.max(u, 0), lead];
}

export function scoreDribble(me, world) {
  const fwd = safeNormal(sub(oppGoal(me.team), world.ballPos), [attackDir(me.team), 0]);
  let space = C.dribbleSpaceRef;
  for (const p of opponentsOf(world, me.team)) {
    const rel = sub(p.pos, world.ballPos);
    if (dot(safeNormal(rel), fwd) > C.dribbleConeDot) space = Math.min(space, length(rel));
  }
  const target = clampToPitch(add(world.ballPos, scale(fwd, C.dribbleAhead)));
  return [C.dribbleBase * clamp(space / C.dribbleSpaceRef, 0, 1), target];
}

export function chooseOnBallAction(me, world) {
  let [u, pt] = scoreDribble(me, world);
  let best = { action: DRIBBLE, target: pt, utility: u, mateId: -1 };
  [u, pt] = scoreShoot(me, world);
  if (u > best.utility) best = { action: KICK_SHOOT, target: pt, utility: u, mateId: -1 };
  for (const mate of matesOf(world, me)) {
    [u, pt] = scorePass(me, mate, world);
    if (u > best.utility) best = { action: KICK_PASS, target: pt, utility: u, mateId: mate.id };
  }
  return best;
}

export function applyAimError(d, errorDeg, rng) {
  const a = ((rng() * 2 - 1) * errorDeg * Math.PI) / 180;
  const c = Math.cos(a);
  const s = Math.sin(a);
  return [d[0] * c - d[1] * s, d[0] * s + d[1] * c];
}

// ------------------------------------------------------------- per-AI decision (10 Hz)
export function updateReach(mem, me, world) {
  const near = dist(me.pos, world.ballPos) <= C.kickReach && world.ballHeight < C.aerialHeight;
  if (!near) return { ...mem, inReachSince: -1 };
  if (mem.inReachSince < 0) return { ...mem, inReachSince: world.time };
  return mem;
}

export function canActOnBall(mem, now, diff) {
  if ((mem.state !== CHASE && mem.state !== PRESS) || mem.inReachSince < 0) return false;
  return now - mem.inReachSince >= diff.reactionTime && now - mem.lastKickTime >= PLAYER.kickCooldown;
}

export function stateTarget(me, world, ctx, state) {
  const slotPt = formationSlot(me.team, teamSize(world, me.team), me.slot, world.ballPos);
  if (state === CHASE) return [chaseTarget(me, world), C.runSpeed];
  if (state === PRESS) return [pressTarget(me, world), C.runSpeed];
  if (state === KEEP) return keeperTarget(me, world);
  if (state === SUPPORT) return [supportTarget(me, world, slotPt), C.runSpeed];
  if (state === MARK) return [markTarget(me, world, ctx, slotPt), C.runSpeed];
  return [slotPt, C.jogSpeed];
}

export function decide(meId, world, ctx, mem0, diff, rng) {
  const me = findPlayer(world, meId);
  if (!me) return [mem0, { target: [0, 0], speed: 0, state: mem0.state, kick: KICK_NONE }];
  const now = world.time;
  let mem = applyReaction(mem0, chooseState(me, ctx), now, diff.reactionTime);
  mem = updateReach(mem, me, world);
  if (canActOnBall(mem, now, diff)) {
    const choice = chooseOnBallAction(me, world);
    if (choice.action === KICK_SHOOT || choice.action === KICK_PASS) {
      let aim = safeNormal(sub(choice.target, world.ballPos), [attackDir(me.team), 0]);
      aim = applyAimError(aim, diff.aimErrorDeg, rng);
      const power = choice.action === KICK_SHOOT ? PLAYER.shootSpeed : PLAYER.passSpeed;
      const out = { target: world.ballPos, speed: 0, state: mem.state, kick: choice.action, kickDir: aim, kickPower: power, mateId: choice.mateId };
      return [{ ...mem, lastKickTime: now }, out];
    }
    return [mem, { target: choice.target, speed: C.dribbleSpeed * diff.speedScale, state: mem.state, kick: KICK_NONE }];
  }
  const [target, speed] = stateTarget(me, world, ctx, mem.state);
  return [mem, { target, speed: speed * diff.speedScale, state: mem.state, kick: KICK_NONE }];
}

/** Move input (length 0..1); slows inside the arrive radius. */
export function steerInput(pos, target, speed, maxSpeed) {
  const delta = sub(target, pos);
  const d = length(delta);
  if (d < 0.05 || maxSpeed <= 0) return [0, 0];
  const mag = clamp(speed / maxSpeed, 0, 1) * Math.min(1, d / C.arriveRadius);
  return scale(safeNormal(delta), mag);
}
