// Footballers built by the studio's Blender agents:
// - assets/footballer.json: human body in a full kit (Shirt, Shorts, Socks,
//   Boots, Skin, Hair materials), skinned to the Mixamo skeleton, with the
//   idle/walk/run mocap (studio/blender/web/build_footballer.py)
// - assets/clips.json: football clips authored on the same skeleton
//   (shoot, pass, lob, slide_tackle, gk_dive_*, gk_catch, celebrate,
//   header, stumble; studio/blender/web/build_clips.py)
// Each frame the one-shot clip is placed at an exact time derived from the
// match state, so the same code poses the live match and replays.

import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';
import { KEEPER } from './ai.js';

export const KITS = [
  { shirt: 0x1c56d8, trim: 0xffffff, shorts: 0xf4f4f4, socks: 0x1c56d8, keeper: 0x19b85a },
  { shirt: 0xd8282b, trim: 0xffffff, shorts: 0x15151a, socks: 0xd8282b, keeper: 0xf0c419 },
];
const SKINS = [0xf1c6a5, 0xdcaa82, 0xc08660, 0x8a5638, 0x5e3b27, 0xe8b894];
const HAIR = [0x1b120c, 0x3a2414, 0x0c0c0c, 0x6f4f2c, 0x2a1a10];
const NUMBERS = [1, 4, 9, 10, 7, 8, 11];

// strike / contact time inside each clip (clips_meta.json)
const CLIP = {
  shoot: { strike: 0.3 },
  pass: { strike: 0.22 },
  lob: { strike: 0.25 },
  slide_tackle: { strike: 0.45 },
  gk_dive_left: { strike: 0.4 },
  gk_dive_right: { strike: 0.4 },
  gk_catch: { strike: 0.22 },
  stumble: { strike: 0 },
  celebrate: { strike: 0 },
};

let asset = null;
let clips = [];

export async function loadGlbJson(url) {
  // models ship as base64 GLB inside JSON, so hosts that only serve web
  // types (and pages that block data: fetches) can load them
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  const { data } = await res.json();
  const bin = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
  return new GLTFLoader().parseAsync(bin.buffer, '');
}

function pinHips(clip, toZero) {
  // the match moves the players; strip horizontal pelvis travel
  for (const t of clip.tracks) {
    if (!t.name.endsWith('Hips.position')) continue;
    const x0 = toZero ? 0 : t.values[0];
    const z0 = toZero ? 0 : t.values[2];
    for (let i = 0; i < t.values.length; i += 3) {
      t.values[i] = x0;
      t.values[i + 2] = z0;
    }
  }
  return clip;
}

export async function loadPlayerAsset() {
  const [body, moves] = await Promise.all([loadGlbJson('assets/footballer.json'), loadGlbJson('assets/clips.json')]);
  asset = body;
  for (const c of asset.animations) if (['idle', 'walk', 'run'].includes(c.name)) pinHips(c, true);
  clips = moves.animations.map((c) => pinHips(c, false));
  return asset;
}

function numberTexture(num, shirt, trim, rect) {
  const S = 512;
  const c = document.createElement('canvas');
  c.width = S;
  c.height = S;
  const g = c.getContext('2d');
  g.fillStyle = `#${new THREE.Color(shirt).getHexString()}`;
  g.fillRect(0, 0, S, S);
  const [u0, v0, u1, v1] = rect;
  const w = (u1 - u0) * S;
  const h = (v1 - v0) * S;
  g.fillStyle = `#${new THREE.Color(trim).getHexString()}`;
  g.font = `900 ${Math.round(h * 0.95)}px system-ui, Arial, sans-serif`;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(String(num), u0 * S + w / 2, v0 * S + h * 0.55, w);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.flipY = false;
  t.anisotropy = 4;
  return t;
}

function dressMaterials(model, p, index) {
  const kit = KITS[p.team];
  const keeper = p.role === KEEPER;
  const shirt = keeper ? kit.keeper : kit.shirt;
  const colors = {
    Shirt: shirt,
    Shorts: keeper ? 0x202024 : kit.shorts,
    Socks: keeper ? shirt : kit.socks,
    Skin: SKINS[(index * 5 + p.team * 2) % SKINS.length],
    Hair: HAIR[(index * 3) % HAIR.length],
  };
  const cache = new Map();
  model.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = true;
    o.receiveShadow = true;
    o.frustumCulled = false;
    const name = o.material.name;
    if (!cache.has(name)) {
      const m = o.material.clone();
      if (colors[name] !== undefined) m.color.setHex(colors[name]);
      if (name === 'Shirt') {
        const rect = o.material.userData?.backNumberRect ?? [0.6435, 0.1544, 0.8565, 0.4632];
        m.map = numberTexture(NUMBERS[p.slot] ?? p.slot + 1, shirt, keeper ? 0x111111 : kit.trim, rect);
        m.color.setHex(0xffffff);
        m.roughness = 0.75;
      }
      if (name === 'Skin') m.roughness = 0.6;
      cache.set(name, m);
    }
    o.material = cache.get(name);
  });
}

function makeRig(p, index) {
  const model = SkeletonUtils.clone(asset.scene);
  dressMaterials(model, p, index);
  model.rotation.y = Math.PI / 2; // asset faces +z, players face local +x
  model.scale.setScalar(0.97 + ((index * 37) % 7) * 0.01);
  const root = new THREE.Group();
  root.add(model);
  const mixer = new THREE.AnimationMixer(model);
  const find = (list, n) => THREE.AnimationClip.findByName(list, n);
  const loco = {
    idle: mixer.clipAction(find(asset.animations, 'idle')),
    walk: mixer.clipAction(find(asset.animations, 'walk')),
    run: mixer.clipAction(find(asset.animations, 'run')),
  };
  for (const a of Object.values(loco)) {
    a.play();
    a.setEffectiveWeight(0);
  }
  loco.idle.time = (index * 0.37) % loco.idle.getClip().duration;
  const shots = {};
  for (const c of clips) {
    const a = mixer.clipAction(c);
    a.setLoop(c.name === 'celebrate' ? THREE.LoopRepeat : THREE.LoopOnce, Infinity);
    a.clampWhenFinished = true;
    a.play();
    a.paused = true; // time is set by hand each frame
    a.setEffectiveWeight(0);
    shots[c.name] = a;
  }
  let neck = null;
  model.traverse((o) => {
    if (o.isBone && o.name.endsWith('Neck')) neck = o;
  });
  return { root, model, mixer, loco, shots, neck, speed: 0, catchStart: -1, celebT: 0 };
}

// ------------------------------------------------------------------ clip choice
const clamp01 = (x) => Math.max(0, Math.min(1, x));

/** The one-shot clip that should play now, with its local time. */
function pickShot(rig, p, view) {
  const t = view.time;
  const cands = [];
  const kickName = p.kickType === 'shoot' ? 'shoot' : p.kickType === 'lob' ? 'lob' : 'pass';
  cands.push({ name: kickName, start: p.kickAnim - CLIP[kickName].strike });
  cands.push({ name: 'slide_tackle', start: p.tackleUntil - 0.45 - 0.2 });
  const right = Math.cos(p.facing) * (p.diveDir || 1) > 0;
  cands.push({ name: right ? 'gk_dive_right' : 'gk_dive_left', start: p.diveUntil - 0.55 - 0.15 });
  cands.push({ name: 'stumble', start: p.stunUntil - 0.7 });
  if (view.ball.held === p.id) {
    if (rig.catchStart < 0 || rig.catchStart > t) rig.catchStart = t - CLIP.gk_catch.strike;
    cands.push({ name: 'gk_catch', start: rig.catchStart, hold: true });
  } else {
    rig.catchStart = -1;
  }
  let best = null;
  for (const c of cands) {
    const a = rig.shots[c.name];
    if (!a) continue;
    const dur = a.getClip().duration;
    const local = t - c.start;
    if (local < 0 || (!c.hold && local > dur)) continue;
    if (!best || c.start > best.start) best = { ...c, local: Math.min(local, dur), dur };
  }
  return best;
}

function blendLocomotion(rig, speed, dt, scale) {
  rig.speed += (speed - rig.speed) * Math.min(1, dt * 8);
  const s = rig.speed;
  const wIdle = clamp01(1 - s / 1.0);
  const wRun = clamp01((s - 2.0) / 1.8);
  const wWalk = Math.max(0, 1 - wIdle - wRun);
  rig.loco.idle.setEffectiveWeight(wIdle * scale);
  rig.loco.walk.setEffectiveWeight(wWalk * scale);
  rig.loco.run.setEffectiveWeight(wRun * scale);
  rig.loco.walk.timeScale = Math.max(0.6, s / 1.6);
  rig.loco.run.timeScale = Math.max(0.8, Math.min(1.6, s / 4.6));
}

const qLook = new THREE.Quaternion();
const UP = new THREE.Vector3(0, 1, 0);

function updateRig(rig, p, view, dt) {
  for (const a of Object.values(rig.shots)) a.setEffectiveWeight(0);
  let shot = pickShot(rig, p, view);
  let w = 0;
  if (shot) {
    const fadeOut = shot.hold ? 1 : clamp01((shot.dur - shot.local) / 0.18);
    w = Math.min(clamp01(shot.local / 0.08), fadeOut);
  } else if (p.celebrate && rig.shots.celebrate) {
    rig.celebT = (rig.celebT + dt) % rig.shots.celebrate.getClip().duration;
    shot = { name: 'celebrate', local: rig.celebT };
    w = 1;
  } else if (p.id === view.controlledId && view.shootCharge > 0.02) {
    // wind-up: scrub the shot towards the top of the backswing
    shot = { name: 'shoot', local: view.shootCharge * 0.18 };
    w = clamp01(view.shootCharge * 4);
  }
  if (shot) {
    const a = rig.shots[shot.name];
    a.time = shot.local;
    a.setEffectiveWeight(w);
  }
  blendLocomotion(rig, Math.hypot(p.vel[0], p.vel[1]), dt, 1 - w);
  rig.mixer.update(dt);
  // glance at the ball when no clip drives the upper body
  if (rig.neck && w < 0.5) {
    const dx = view.ball.p[0] - p.pos[0];
    const dy = view.ball.p[1] - p.pos[1];
    let rel = Math.atan2(dy, dx) - p.facing;
    rel = Math.atan2(Math.sin(rel), Math.cos(rel));
    qLook.setFromAxisAngle(UP, -Math.max(-0.8, Math.min(0.8, rel)) * 0.6 * (1 - w));
    rig.neck.quaternion.premultiply(qLook);
  }
}

export function createPlayers(scene, match) {
  return match.players.map((p, i) => {
    const rig = makeRig(p, i);
    scene.add(rig.root);
    return rig;
  });
}

export function removePlayers(scene, rigs) {
  for (const r of rigs) {
    scene.remove(r.root);
    r.mixer.stopAllAction();
  }
}

/** Pose every rig from a view (the live match or a replay frame). */
export function updatePlayers(rigs, view, dt) {
  view.players.forEach((p, i) => {
    const rig = rigs[i];
    rig.root.position.set(p.pos[0], 0, p.pos[1]);
    rig.root.rotation.y = -p.facing;
    updateRig(rig, p, view, dt);
  });
}
