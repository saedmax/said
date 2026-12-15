import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createBall, stepBall, kickBall, goalSide, dragCoeff } from '../src/ball.js';

const run = (b, sec) => { const ev = []; for (let i = 0; i < sec * 60; i++) ev.push(...stepBall(b, 1 / 60)); return ev; };

test('drag crisis lowers drag at speed', () => {
  assert.equal(dragCoeff(5), 0.45);
  assert.equal(dragCoeff(20), 0.25);
});

test('2 m drop rebounds within the FIFA 0.6-1.0 m window', () => {
  const b = createBall();
  b.p = [0, 0, 2];
  let peak = 0;
  let bounced = false;
  for (let i = 0; i < 240; i++) {
    stepBall(b, 1 / 240);
    if (b.v[2] > 0) bounced = true;
    if (bounced) peak = Math.max(peak, b.p[2]);
  }
  assert.ok(peak > 0.6 && peak < 1.0, `peak ${peak}`);
});

test('rolling ball slows and stops on grass', () => {
  const b = createBall();
  kickBall(b, [1, 0], 9, 0);
  run(b, 1);
  const s1 = Math.hypot(b.v[0], b.v[1]);
  assert.ok(s1 < 9 && s1 > 5, `after 1 s ${s1}`);
  run(b, 12);
  assert.equal(Math.hypot(b.v[0], b.v[1]), 0);
});

test('ball bounces off the ad boards and stays in the arena', () => {
  const b = createBall(10, 0);
  kickBall(b, [0, 1], 20, 0);
  run(b, 3);
  assert.ok(Math.abs(b.p[1]) < 11.5);
});

test('a shot along the ground into the goal is detected', () => {
  const b = createBall(10, 0);
  kickBall(b, [1, 0], 20, 0.05);
  let side = 0;
  for (let i = 0; i < 120 && !side; i++) { stepBall(b, 1 / 60); side = goalSide(b); }
  assert.equal(side, 1);
});

test('a shot over the bar is not a goal and the ball does not pass the board', () => {
  const b = createBall(10, 0);
  kickBall(b, [1, 0], 22, 0.5);
  let side = 0;
  for (let i = 0; i < 180; i++) { stepBall(b, 1 / 60); side = side || goalSide(b); }
  assert.equal(side, 0);
  assert.ok(b.p[0] < 18);
});

test('a shot at the post bounces back out', () => {
  const b = createBall(10, 1.66);
  kickBall(b, [1, 0], 18, 0.03);
  const ev = run(b, 1);
  assert.ok(ev.some((e) => e.type === 'post'));
  assert.equal(goalSide(b), 0);
});
