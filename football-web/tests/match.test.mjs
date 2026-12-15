import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createMatch, stepMatch, emptyInput } from '../src/match.js';

const DT = 1 / 60;

function runUntil(m, pred, maxSec, inputFn = () => emptyInput()) {
  const events = [];
  for (let i = 0; i < maxSec / DT; i++) {
    events.push(...stepMatch(m, DT, inputFn(m)));
    if (pred(m, events)) break;
  }
  return events;
}

test('AI vs AI matches finish with finite state and goals scored', () => {
  let goals = 0;
  for (const seed of [1, 2, 3, 4]) {
    const m = createMatch({ humanTeam: -1, seed, lengthSec: 180 });
    runUntil(m, (mm) => mm.phase === 'end', 400);
    assert.equal(m.phase, 'end');
    assert.ok(m.ball.p.every(Number.isFinite));
    assert.ok(m.stats.kicks > 20, `seed ${seed}: only ${m.stats.kicks} kicks`);
    goals += m.score[0] + m.score[1];
  }
  assert.ok(goals >= 2, `only ${goals} goals in 4 matches`);
});

test('kick-off waits, then the whistle starts play', () => {
  const m = createMatch({ humanTeam: 0, seed: 7 });
  assert.equal(m.phase, 'kickoff');
  const ev = runUntil(m, (mm) => mm.phase === 'play', 3);
  assert.ok(ev.some((e) => e.type === 'whistle' && e.kind === 'start'));
  assert.deepEqual(m.ball.p.slice(0, 2), [0, 0]);
});

test('human can run to the ball and shoot it into an open goal', () => {
  const m = createMatch({ humanTeam: 0, seed: 3, difficulty: 'Easy' });
  // clear the way: send the red team off the pitch area
  for (const p of m.players) if (p.team === 1) p.pos = [10 * (p.slot - 2), -11];
  runUntil(m, (mm) => mm.phase === 'play', 3);
  for (const p of m.players) if (p.team === 1) { p.isAI = false; p.desired = [0, 0]; }
  let charged = 0;
  const ev = runUntil(m, (mm, evs) => evs.some((e) => e.type === 'goal'), 12, (mm) => {
    const me = mm.players[mm.controlledId];
    const inp = emptyInput();
    const bx = mm.ball.p[0];
    const by = mm.ball.p[1];
    const d = Math.hypot(bx - me.pos[0], by - me.pos[1]);
    inp.move = [(bx - 0.4 - me.pos[0]), by - me.pos[1]];
    if (bx > 9 && d < 1.2) {
      inp.move = [16 - bx, -by];
      if (charged < 30) { inp.shootHeld = true; charged++; } else if (charged === 30) { inp.shootReleased = true; charged++; }
    }
    return inp;
  });
  assert.ok(ev.some((e) => e.type === 'kick' && e.kind === 'shoot'), 'no shot');
  assert.equal(m.score[0], 1);
});

test('pass goes to a teammate and control switches to them', () => {
  const m = createMatch({ humanTeam: 0, seed: 5 });
  runUntil(m, (mm) => mm.phase === 'play', 3);
  const startId = m.controlledId;
  let sent = false;
  const ev = runUntil(m, (mm) => mm.controlledId !== startId, 4, (mm) => {
    const inp = emptyInput();
    const me = mm.players[mm.controlledId];
    if (!sent && Math.hypot(mm.ball.p[0] - me.pos[0], mm.ball.p[1] - me.pos[1]) < 1.2) {
      inp.pass = true;
      inp.move = [0, 1];
      sent = true;
    }
    return inp;
  });
  assert.ok(sent);
  assert.ok(ev.some((e) => e.type === 'kick' && e.kind === 'pass'), 'no pass kick');
  assert.notEqual(m.controlledId, startId);
  assert.equal(m.players[m.controlledId].team, 0);
});
