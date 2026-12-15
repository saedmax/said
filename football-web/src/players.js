// Skinned, mocap-animated footballers. The mesh and idle/walk/run clips are
// the Mixamo X Bot (assets/player.json). A kit shader paints shirt, shorts,
// socks, boots and skin from the bind pose, so one asset serves both teams.
// Kicks, slide tackles, keeper dives and celebrations are layered on top of
// the mocap as bone rotations.

import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import * as SkeletonUtils from 'three/examples/jsm/utils/SkeletonUtils.js';
import { KEEPER } from './ai.js';

export const KITS = [
  { shirt: 0x1c56d8, trim: 0xffffff, shorts: 0xffffff, socks: 0x1c56d8, keeper: 0x19b85a },
  { shirt: 0xd8282b, trim: 0x111111, shorts: 0x15151a, socks: 0xd8282b, keeper: 0xf0c419 },
];
const SKINS = [0xf1c6a5, 0xdcaa82, 0xc08660, 0x8a5638, 0x5e3b27];
const HAIR = [0x1b120c, 0x3a2414, 0x0c0c0c, 0x6f4f2c];

let asset = null;

export async function loadPlayerAsset(url = 'assets/player.json') {
  // the model ships as base64 GLB inside JSON, so static hosts that only
  // serve web types (and pages that block data: fetches) can load it
  const res = await fetch(url);
  if (!res.ok) throw new Error(`player model: HTTP ${res.status}`);
  const { data } = await res.json();
  const bin = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
  const gltf = await new GLTFLoader().parseAsync(bin.buffer, '');
  // keep the clips in place: the match moves the players
  for (const clip of gltf.animations) {
    for (const t of clip.tracks) {
      if (t.name.endsWith('Hips.position')) {
        for (let i = 0; i < t.values.length; i += 3) {
          t.values[i] = 0;
          t.values[i + 2] = 0;
        }
      }
    }
  }
  asset = gltf;
  return gltf;
}

function kitMaterial(kit, shirtColor, skin, hair) {
  const mat = new THREE.MeshStandardMaterial({ roughness: 0.72, metalness: 0.0 });
  const u = {
    cShirt: { value: new THREE.Color(shirtColor) },
    cTrim: { value: new THREE.Color(kit.trim) },
    cShorts: { value: new THREE.Color(kit.shorts) },
    cSocks: { value: new THREE.Color(kit.socks) },
    cSkin: { value: new THREE.Color(skin) },
    cHair: { value: new THREE.Color(hair) },
  };
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, u);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vBind;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvBind = position;');
    sh.fragmentShader = sh.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
varying vec3 vBind;
uniform vec3 cShirt, cTrim, cShorts, cSocks, cSkin, cHair;
vec3 kitColor(vec3 p, out float rough) {
  float ax = abs(p.x);
  rough = 0.75;
  if (p.y < 0.075) { rough = 0.35; return vec3(0.03); }                 // boots
  if (ax > 0.24 && p.y > 1.2) {                                           // arms
    if (ax > 0.47) return cSkin;
    if (ax > 0.44) return cTrim;
    return cShirt;
  }
  if (p.y > 1.69) return cHair;
  if (p.y > 1.47) { rough = 0.6; return cSkin; }                          // head, neck
  if (p.y > 1.43) return cTrim;                                           // collar
  if (p.y > 0.93) {                                                       // shirt
    float stripe = step(0.12, ax) * step(ax, 0.14);
    return mix(cShirt, cTrim, stripe * 0.8);
  }
  if (p.y > 0.6) return cShorts;
  if (p.y > 0.5) return cSkin;                                            // knees
  if (p.y > 0.47) return cTrim;
  return cSocks;
}
`,
      )
      .replace(
        'vec4 diffuseColor = vec4( diffuse, opacity );',
        'float kitRough; vec4 diffuseColor = vec4( kitColor(vBind, kitRough), opacity );',
      )
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = kitRough;');
  };
  mat.customProgramCacheKey = () => 'kit';
  return mat;
}

function findBones(root) {
  const b = {};
  root.traverse((o) => {
    if (o.isBone) b[o.name.replace('mixamorig:', '')] = o;
  });
  return b;
}

function makeRig(p, index) {
  const kit = KITS[p.team];
  const shirt = p.role === KEEPER ? kit.keeper : kit.shirt;
  const mat = kitMaterial(kit, shirt, SKINS[(index * 7 + 3) % SKINS.length], HAIR[index % HAIR.length]);
  const model = SkeletonUtils.clone(asset.scene);
  model.traverse((o) => {
    if (o.isMesh) {
      o.material = mat;
      o.castShadow = true;
      o.receiveShadow = true;
      o.frustumCulled = false;
    }
  });
  model.rotation.y = Math.PI / 2; // asset faces +z, players face local +x
  const scale = 0.97 + ((index * 37) % 7) * 0.012;
  model.scale.setScalar(scale);
  const root = new THREE.Group();
  const tilt = new THREE.Group();
  root.add(tilt);
  tilt.add(model);
  const mixer = new THREE.AnimationMixer(model);
  const clip = (n) => THREE.AnimationClip.findByName(asset.animations, n);
  const actions = {
    idle: mixer.clipAction(clip('idle')),
    walk: mixer.clipAction(clip('walk')),
    run: mixer.clipAction(clip('run')),
  };
  for (const a of Object.values(actions)) {
    a.play();
    a.setEffectiveWeight(0);
  }
  actions.idle.time = (index * 0.37) % actions.idle.getClip().duration;
  return { root, tilt, model, mixer, actions, bones: findBones(model), speed: 0 };
}

// ------------------------------------------------------------------ procedural layer
const qp = new THREE.Quaternion();
const qa = new THREE.Quaternion();
const ax = new THREE.Vector3();

function rotWorld(bone, axis, angle) {
  if (!bone || Math.abs(angle) < 1e-4) return;
  bone.parent.getWorldQuaternion(qp);
  ax.copy(axis).applyQuaternion(qp.invert());
  qa.setFromAxisAngle(ax, angle);
  bone.quaternion.premultiply(qa);
  bone.updateMatrixWorld(true);
}

const smooth = (x) => x * x * (3 - 2 * x);
const clamp01 = (x) => Math.max(0, Math.min(1, x));

function kickCurve(k, power) {
  // leg angle (+ forward) over time since the strike, strike at k = 0.05
  if (k < 0.05) return -0.25 + smooth(k / 0.05) * 1.25 * power;
  if (k < 0.18) return 1.0 * power + smooth((k - 0.05) / 0.13) * 0.45 * power;
  return 1.45 * power * (1 - smooth(clamp01((k - 0.18) / 0.3)));
}

const F = new THREE.Vector3();
const S = new THREE.Vector3();
const UP = new THREE.Vector3(0, 1, 0);

function layer(rig, p, view) {
  const t = view.time;
  const b = rig.bones;
  F.set(Math.cos(p.facing), 0, Math.sin(p.facing));
  S.set(-F.z, 0, F.x); // right side; +angle about S swings a leg forward
  rig.root.updateMatrixWorld(true);
  // shot wind-up of the controlled player
  if (p.id === view.controlledId && view.shootCharge > 0.02) {
    const c = view.shootCharge;
    rotWorld(b.RightUpLeg, S, -0.9 * c);
    rotWorld(b.RightLeg, S, -1.2 * c);
    rotWorld(b.Spine1, S, 0.12 * c);
    rotWorld(b.LeftArm, F, 0.7 * c);
  }
  const k = t - p.kickAnim;
  if (k >= 0 && k < 0.5) {
    const shoot = p.kickType === 'shoot';
    const leg = kickCurve(k, shoot ? 1 : 0.6);
    rotWorld(b.RightUpLeg, S, leg);
    rotWorld(b.RightLeg, S, -Math.max(0, 0.9 - leg) * (shoot ? 1 : 0.5));
    if (!shoot) rotWorld(b.RightUpLeg, UP, -0.5 * clamp01(1 - k / 0.4)); // side foot
    rotWorld(b.Spine, S, (shoot ? 0.22 : 0.1) * clamp01(1 - k / 0.4));
    rotWorld(b.LeftArm, F, 0.9 * clamp01(1 - k / 0.45));
    rotWorld(b.RightArm, F, -0.4 * clamp01(1 - k / 0.45));
  }
  if (t < p.tackleUntil) {
    rotWorld(b.RightUpLeg, S, 1.3);
    rotWorld(b.RightLeg, S, 0.1);
    rotWorld(b.LeftUpLeg, S, 0.5);
    rotWorld(b.LeftLeg, S, -1.4);
    rotWorld(b.LeftArm, F, 0.6);
  }
  if (t < p.diveUntil || view.ball.held === p.id) {
    rotWorld(b.LeftArm, F, 2.4);
    rotWorld(b.RightArm, F, -2.4);
  }
  if (p.celebrate) {
    const w = 0.15 * Math.sin(t * 9 + p.id);
    rotWorld(b.LeftArm, F, 2.5 + w);
    rotWorld(b.RightArm, F, -2.5 - w);
    rotWorld(b.Spine1, S, 0.15);
  }
  // look at the ball
  if (b.Neck) {
    const dx = view.ball.p[0] - p.pos[0];
    const dy = view.ball.p[1] - p.pos[1];
    let rel = Math.atan2(dy, dx) - p.facing;
    rel = Math.atan2(Math.sin(rel), Math.cos(rel));
    rotWorld(b.Neck, UP, -Math.max(-0.9, Math.min(0.9, rel)) * 0.7);
  }
}

function blendLocomotion(rig, speed, dt) {
  rig.speed += (speed - rig.speed) * Math.min(1, dt * 8);
  const s = rig.speed;
  const wIdle = clamp01(1 - s / 1.0);
  const wRun = clamp01((s - 2.0) / 1.8);
  const wWalk = Math.max(0, 1 - wIdle - wRun);
  const { idle, walk, run } = rig.actions;
  idle.setEffectiveWeight(wIdle);
  walk.setEffectiveWeight(wWalk);
  run.setEffectiveWeight(wRun);
  walk.timeScale = Math.max(0.6, s / 1.6);
  run.timeScale = Math.max(0.8, Math.min(1.6, s / 4.6));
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
  const t = view.time;
  view.players.forEach((p, i) => {
    const rig = rigs[i];
    const speed = Math.hypot(p.vel[0], p.vel[1]);
    rig.root.position.set(p.pos[0], 0, p.pos[1]);
    rig.root.rotation.y = -p.facing;
    rig.tilt.rotation.set(0, 0, 0);
    rig.tilt.position.set(0, 0, 0);
    const busy = t < p.diveUntil || t < p.tackleUntil;
    blendLocomotion(rig, busy ? 0 : speed, dt);
    rig.mixer.update(dt);
    if (t < p.diveUntil) {
      const k = 1 - (p.diveUntil - t) / 0.55;
      const right = Math.sign(Math.cos(p.facing) * p.diveDir) || 1;
      rig.tilt.rotation.x = right * Math.min(1.35, k * 3.2);
      rig.tilt.position.y = Math.sin(Math.min(1, k * 1.6) * Math.PI) * 0.35;
    } else if (t < p.tackleUntil) {
      rig.tilt.rotation.z = 1.05;
      rig.tilt.position.y = 0.12;
    } else if (t < p.stunUntil) {
      rig.tilt.rotation.z = -0.35;
    }
    layer(rig, p, view);
  });
}
