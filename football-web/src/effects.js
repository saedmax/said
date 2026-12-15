// Goal confetti, replay recording and playback views.

import * as THREE from 'three';

// ------------------------------------------------------------------ confetti
export function createConfetti(scene, count = 900) {
  const geo = new THREE.PlaneGeometry(0.09, 0.05);
  const mat = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, toneMapped: false });
  const mesh = new THREE.InstancedMesh(geo, mat, count);
  mesh.frustumCulled = false;
  const colors = [0xffd21f, 0xffffff, 0x1c56d8, 0xd8282b, 0x36d6ff, 0x7cff5a];
  const parts = [];
  const col = new THREE.Color();
  for (let i = 0; i < count; i++) {
    col.setHex(colors[i % colors.length]);
    mesh.setColorAt(i, col);
    parts.push({ p: new THREE.Vector3(0, -50, 0), v: new THREE.Vector3(), r: new THREE.Euler(), w: new THREE.Vector3() });
  }
  mesh.visible = false;
  scene.add(mesh);
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const one = new THREE.Vector3(1, 1, 1);
  let alive = 0;
  return {
    burst(x, z, color) {
      mesh.visible = true;
      alive = 6;
      parts.forEach((pt, i) => {
        pt.p.set(x + (Math.random() - 0.5) * 3, 0.3 + Math.random() * 2, z + (Math.random() - 0.5) * 6);
        const a = Math.random() * Math.PI * 2;
        const s = 2 + Math.random() * 6;
        pt.v.set(Math.cos(a) * s * 0.6, 7 + Math.random() * 9, Math.sin(a) * s);
        pt.w.set(Math.random() * 10, Math.random() * 10, Math.random() * 10);
        if (color !== undefined && i % 2 === 0) {
          col.setHex(color);
          mesh.setColorAt(i, col);
        }
      });
      mesh.instanceColor.needsUpdate = true;
    },
    update(dt) {
      if (!mesh.visible) return;
      alive -= dt;
      if (alive <= 0) {
        mesh.visible = false;
        return;
      }
      parts.forEach((pt, i) => {
        pt.v.y -= 9.8 * dt;
        pt.v.multiplyScalar(1 - dt * 1.8);
        if (pt.v.y < -1.2) pt.v.y = -1.2; // flutter
        pt.p.addScaledVector(pt.v, dt);
        pt.p.x += Math.sin(pt.r.x) * dt * 0.6;
        pt.r.x += pt.w.x * dt;
        pt.r.y += pt.w.y * dt;
        pt.r.z += pt.w.z * dt;
        if (pt.p.y < 0.02) pt.p.y = 0.02;
        q.setFromEuler(pt.r);
        m.compose(pt.p, q, one);
        mesh.setMatrixAt(i, m);
      });
      mesh.instanceMatrix.needsUpdate = true;
    },
  };
}

// ------------------------------------------------------------------ replay
const KEEP = 6.0; // seconds of history

function snapPlayer(p) {
  return {
    id: p.id,
    team: p.team,
    role: p.role,
    pos: [p.pos[0], p.pos[1]],
    vel: [p.vel[0], p.vel[1]],
    facing: p.facing,
    kickAnim: p.kickAnim,
    kickType: p.kickType,
    tackleUntil: p.tackleUntil,
    diveUntil: p.diveUntil,
    diveDir: p.diveDir,
    stunUntil: p.stunUntil,
    celebrate: !!p.celebrate,
  };
}

export function snapshotView(m) {
  return {
    time: m.time,
    controlledId: m.controlledId,
    shootCharge: m.shootCharge,
    ball: { p: [...m.ball.p], held: m.ball.held },
    players: m.players.map(snapPlayer),
  };
}

export function createRecorder() {
  let frames = [];
  return {
    record(m) {
      frames.push(snapshotView(m));
      const cut = m.time - KEEP;
      while (frames.length && frames[0].time < cut) frames.shift();
    },
    clear() {
      frames = [];
    },
    /** Frames from `before` seconds ahead of the goal to `after` after it. */
    clip(goalTime, before, after) {
      return frames.filter((f) => f.time >= goalTime - before && f.time <= goalTime + after);
    },
  };
}

/** Interpolated view at playback time t within a clip. */
export function viewAt(frames, t) {
  if (!frames.length) return null;
  let i = 0;
  while (i < frames.length - 1 && frames[i + 1].time < t) i++;
  const a = frames[i];
  const b = frames[Math.min(i + 1, frames.length - 1)];
  const k = b.time > a.time ? Math.max(0, Math.min(1, (t - a.time) / (b.time - a.time))) : 0;
  const lerp = (x, y) => x + (y - x) * k;
  return {
    ...a,
    time: lerp(a.time, b.time),
    replay: true,
    ball: { p: a.ball.p.map((v, j) => lerp(v, b.ball.p[j])), held: a.ball.held },
    players: a.players.map((p, j) => ({
      ...p,
      pos: [lerp(p.pos[0], b.players[j].pos[0]), lerp(p.pos[1], b.players[j].pos[1])],
    })),
  };
}
