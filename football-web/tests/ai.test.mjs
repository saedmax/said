import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as AI from '../src/ai.js';

const P = (id, team, pos, extra = {}) => ({ id, team, pos, vel: [0, 0], isAI: true, slot: 0, role: AI.ATTACKER, ...extra });
const W = (players, ballPos = [0, 0], ballVel = [0, 0], time = 0) => ({ ballPos, ballVel, ballHeight: 0.11, time, players });

test('roll distance matches the closed form and stops', () => {
  assert.equal(AI.rollDistance(0, 1), 0);
  const far = AI.rollDistance(10, 100);
  assert.ok(Math.abs(far - AI.rollDistance(10, 200)) < 1e-9, 'ball stops');
  assert.ok(AI.rollDistance(10, 1) < 10);
});

test('roles: keeper first for AIs, humans take the back slots', () => {
  const out = AI.assignRoles([P(3, 0, [0, 0], { isAI: false }), P(1, 0, [0, 0]), P(2, 0, [0, 0]), P(4, 0, [0, 0])]);
  assert.equal(out[0].id, 1);
  assert.equal(out[0].role, AI.KEEPER);
  assert.equal(out[3].id, 3);
});

test('chaser holds the job unless a mate is clearly faster', () => {
  const players = [P(0, 0, [-2, 0]), P(1, 0, [-2.2, 0])];
  let mem = AI.selectChaser(W(players), 0, { chaserId: -1, since: 0 });
  assert.equal(mem.chaserId, 0);
  mem = AI.selectChaser(W([P(0, 0, [-2.3, 0]), P(1, 0, [-2.0, 0])], [0, 0], [0, 0], 1), 0, mem);
  assert.equal(mem.chaserId, 0, 'small margin: keep chaser');
});

test('state machine: press when the opponent has the ball, keeper keeps', () => {
  const me = P(1, 0, [0, 0]);
  assert.equal(AI.chooseState(me, { chaserId: 1, possTeam: 1, possId: 5 }), AI.PRESS);
  assert.equal(AI.chooseState(me, { chaserId: 1, possTeam: -1, possId: -1 }), AI.CHASE);
  assert.equal(AI.chooseState({ ...me, role: AI.KEEPER }, { chaserId: 2, possTeam: 1, possId: 5 }), AI.KEEP);
  assert.equal(AI.chooseState({ ...me, role: AI.DEFENDER }, { chaserId: 2, possTeam: 1, possId: 5 }), AI.MARK);
});

test('keeper moves to the crossing point of a shot', () => {
  const k = P(0, 0, [-15, 0], { role: AI.KEEPER });
  const [t, speed] = AI.keeperTarget(k, W([k], [-8, 0], [-20, -2]));
  assert.ok(t[1] < 0 && t[1] > -1.6);
  assert.equal(speed, AI.AI_CONST.runSpeed);
});

test('lane is blocked by an opponent on the line only', () => {
  assert.ok(AI.isLaneBlocked([0, 0], [10, 0], [P(9, 1, [5, 0.2])], 0.3, 0));
  assert.ok(!AI.isLaneBlocked([0, 0], [10, 0], [P(9, 1, [5, 3])], 0.3, 0));
  assert.ok(!AI.isLaneBlocked([0, 0], [10, 0], [P(9, 1, [-2, 0])], 0.3, 0));
});

test('attacker close to an open goal chooses to shoot', () => {
  const me = P(0, 0, [11, 0]);
  const choice = AI.chooseOnBallAction(me, W([me, P(5, 1, [15.5, 0], { role: AI.KEEPER })], [11.5, 0]));
  assert.equal(choice.action, AI.KICK_SHOOT);
});
