// Player and ball meshes, and their per-frame pose from the match state.
// Players are simple jointed figures: hips, knees, shoulders animate from
// run phase, kick, slide tackle and keeper dive.

import * as THREE from 'three';
import { BALL } from './consts.js';
import { KEEPER } from './ai.js';

const TEAM_COLORS = [
  { shirt: 0x1f5fd6, shorts: 0xf2f2f2, socks: 0x1f5fd6, keeper: 0x22c25a },
  { shirt: 0xd23a2f, shorts: 0x1b1b1f, socks: 0xd23a2f, keeper: 0xf2c218 },
];
const SKINS = [0xf1c2a0, 0xe0ac80, 0xc6865a, 0x8d5536, 0x5f3c28];

function numberTexture(num, color) {
  const c = document.createElement('canvas');
  c.width = 64;
  c.height = 64;
  const g = c.getContext('2d');
  g.fillStyle = `#${color.toString(16).padStart(6, '0')}`;
  g.fillRect(0, 0, 64, 64);
  g.fillStyle = '#ffffff';
  g.font = 'bold 40px system-ui, sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(String(num), 32, 34);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function limb(len, w, mat) {
  // pivot at the top, hangs down along -y
  const pivot = new THREE.Group();
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, len, w), mat);
  m.position.y = -len / 2;
  m.castShadow = true;
  pivot.add(m);
  return pivot;
}

function makePlayerMesh(p, index) {
  const col = TEAM_COLORS[p.team];
  const shirtColor = p.role === KEEPER ? col.keeper : col.shirt;
  const shirt = new THREE.MeshStandardMaterial({ color: shirtColor, roughness: 0.7 });
  const shorts = new THREE.MeshStandardMaterial({ color: col.shorts, roughness: 0.8 });
  const socks = new THREE.MeshStandardMaterial({ color: col.socks, roughness: 0.8 });
  const skin = new THREE.MeshStandardMaterial({ color: SKINS[(index * 3 + p.team) % SKINS.length], roughness: 0.8 });
  const boot = new THREE.MeshStandardMaterial({ color: 0x111111, roughness: 0.5 });
  const hair = new THREE.MeshStandardMaterial({ color: [0x1a120c, 0x3b2616, 0x0d0d0d, 0x7a5a30][index % 4], roughness: 0.9 });

  const root = new THREE.Group(); // on the ground, rotates to facing
  const body = new THREE.Group(); // leans for dive / tackle
  root.add(body);
  const hips = new THREE.Group();
  hips.position.y = 0.95;
  body.add(hips);

  const pelvis = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.2, 0.36), shorts);
  pelvis.castShadow = true;
  hips.add(pelvis);
  const torsoMats = [shirt, shirt, shirt, shirt, shirt, new THREE.MeshStandardMaterial({ map: numberTexture([1, 4, 9, 10, 7][p.slot] ?? p.slot + 1, shirtColor) })];
  const torso = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.55, 0.24), torsoMats);
  torso.position.y = 0.37;
  torso.castShadow = true;
  // the number goes on the back: -x local (player faces +x)
  torso.rotation.y = Math.PI / 2;
  hips.add(torso);
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.13, 14, 10), skin);
  head.position.y = 0.8;
  head.castShadow = true;
  hips.add(head);
  const hairCap = new THREE.Mesh(new THREE.SphereGeometry(0.135, 14, 8, 0, Math.PI * 2, 0, Math.PI / 2), hair);
  hairCap.position.y = 0.82;
  hairCap.rotation.z = 0.2;
  hips.add(hairCap);

  const legs = [];
  for (const s of [-1, 1]) {
    const thigh = limb(0.45, 0.14, shorts);
    thigh.position.set(0, -0.05, s * 0.1);
    hips.add(thigh);
    const shin = limb(0.45, 0.11, socks);
    shin.position.y = -0.45;
    thigh.add(shin);
    const foot = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.07, 0.1), boot);
    foot.position.set(0.06, -0.47, 0);
    foot.castShadow = true;
    shin.add(foot);
    legs.push({ thigh, shin });
  }
  const arms = [];
  for (const s of [-1, 1]) {
    const upper = limb(0.3, 0.09, shirt);
    upper.position.set(0, 0.6, s * 0.27);
    hips.add(upper);
    const fore = limb(0.28, 0.08, p.role === KEEPER ? shirt : skin);
    fore.position.y = -0.3;
    upper.add(fore);
    arms.push({ upper, fore });
  }
  return { root, body, hips, legs, arms };
}

function ballTexture() {
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 128;
  const g = c.getContext('2d');
  g.fillStyle = '#f7f7f7';
  g.fillRect(0, 0, 256, 128);
  g.fillStyle = '#151515';
  const spots = [
    [32, 20], [96, 20], [160, 20], [224, 20],
    [0, 64], [64, 64], [128, 64], [192, 64], [256, 64],
    [32, 108], [96, 108], [160, 108], [224, 108],
  ];
  for (const [x, y] of spots) {
    g.beginPath();
    for (let i = 0; i < 5; i++) {
      const a = (i / 5) * Math.PI * 2 - Math.PI / 2;
      g.lineTo(x + Math.cos(a) * 13, y + Math.sin(a) * 11);
    }
    g.closePath();
    g.fill();
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

export function createActors(scene, match) {
  const players = match.players.map((p, i) => {
    const mesh = makePlayerMesh(p, i);
    scene.add(mesh.root);
    return mesh;
  });
  const ball = new THREE.Mesh(
    new THREE.SphereGeometry(BALL.radius, 20, 14),
    new THREE.MeshStandardMaterial({ map: ballTexture(), roughness: 0.4 }),
  );
  ball.castShadow = true;
  scene.add(ball);
  const ballShadow = new THREE.Mesh(
    new THREE.CircleGeometry(0.14, 16),
    new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.35, depthWrite: false }),
  );
  ballShadow.rotation.x = -Math.PI / 2;
  scene.add(ballShadow);
  const marker = new THREE.Mesh(
    new THREE.RingGeometry(0.42, 0.55, 28),
    new THREE.MeshBasicMaterial({ color: 0xffe14d, transparent: true, opacity: 0.9, depthWrite: false }),
  );
  marker.rotation.x = -Math.PI / 2;
  scene.add(marker);
  const arrow = new THREE.Mesh(
    new THREE.ConeGeometry(0.16, 0.3, 3),
    new THREE.MeshBasicMaterial({ color: 0xffe14d }),
  );
  arrow.rotation.x = Math.PI;
  scene.add(arrow);
  return { players, ball, ballShadow, marker, arrow, ballQuat: new THREE.Quaternion() };
}

const AXIS = new THREE.Vector3();
const Q = new THREE.Quaternion();

function poseLegs(mesh, p, t, speed) {
  const amp = Math.min(1, speed / 5) * 0.85;
  const ph = p.runPhase;
  const [l, r] = mesh.legs;
  l.thigh.rotation.z = Math.sin(ph) * amp;
  r.thigh.rotation.z = -Math.sin(ph) * amp;
  l.shin.rotation.z = -Math.max(0, -Math.cos(ph)) * amp * 1.4;
  r.shin.rotation.z = -Math.max(0, Math.cos(ph)) * amp * 1.4;
  const [la, ra] = mesh.arms;
  la.upper.rotation.z = -Math.sin(ph) * amp * 0.9;
  ra.upper.rotation.z = Math.sin(ph) * amp * 0.9;
  la.fore.rotation.z = 0.5 * amp + 0.15;
  ra.fore.rotation.z = 0.5 * amp + 0.15;
  la.upper.rotation.x = 0.08;
  ra.upper.rotation.x = -0.08;
  mesh.hips.position.y = 0.95 + Math.abs(Math.sin(ph)) * 0.05 * amp;
  // kick: right leg swings back then through the ball
  const k = t - p.kickAnim;
  if (k >= 0 && k < 0.4) {
    const back = k < 0.08 ? k / 0.08 : 1 - (k - 0.08) / 0.32;
    const swing = k < 0.08 ? -0.9 * back : -0.9 + 2.3 * Math.min(1, (k - 0.08) / 0.12);
    const s = p.kickType === 'shoot' ? 1 : 0.65;
    r.thigh.rotation.z = Math.max(-1.2, swing * s);
    r.shin.rotation.z = k < 0.12 ? -1.2 * s : -0.2;
    la.upper.rotation.x = 0.7;
  }
}

export function updateActors(actors, match, alpha = 1) {
  const t = match.time;
  match.players.forEach((p, i) => {
    const mesh = actors.players[i];
    const speed = Math.hypot(p.vel[0], p.vel[1]);
    mesh.root.position.set(p.pos[0], 0, p.pos[1]);
    mesh.root.rotation.y = -p.facing;
    mesh.body.rotation.set(0, 0, 0);
    mesh.body.position.set(0, 0, 0);
    poseLegs(mesh, p, t, speed);
    if (t < p.diveUntil) {
      // dive sideways: in local space the side is +-z
      const k = 1 - (p.diveUntil - t) / 0.55;
      const side = p.diveDir * Math.sign(Math.cos(p.facing) || 1);
      mesh.body.rotation.x = side * Math.min(1.3, k * 3);
      mesh.body.position.y = -Math.min(0.5, k * 1.5);
      mesh.arms[0].upper.rotation.x = 2.6;
      mesh.arms[1].upper.rotation.x = -2.6;
    } else if (t < p.tackleUntil) {
      mesh.body.rotation.z = 1.1;
      mesh.body.position.y = -0.35;
      mesh.legs[1].thigh.rotation.z = 1.2;
      mesh.legs[1].shin.rotation.z = 0;
    } else if (t < p.stunUntil) {
      mesh.body.rotation.z = -0.5;
      mesh.body.position.y = -0.2;
    } else if (match.ball.held === p.id) {
      mesh.arms[0].upper.rotation.z = 1.2;
      mesh.arms[1].upper.rotation.z = 1.2;
    }
  });
  // ball
  const b = match.ball;
  const bm = actors.ball;
  const prev = bm.position.clone();
  bm.position.set(b.p[0], b.p[2], b.p[1]);
  const moved = bm.position.clone().sub(prev);
  moved.y = 0;
  const d = moved.length();
  if (d > 1e-5 && d < 2) {
    AXIS.set(moved.z, 0, -moved.x).normalize();
    Q.setFromAxisAngle(AXIS, d / BALL.radius);
    bm.quaternion.premultiply(Q);
  }
  actors.ballShadow.position.set(b.p[0], 0.01, b.p[1]);
  actors.ballShadow.material.opacity = Math.max(0.08, 0.4 - b.p[2] * 0.08);
  const c = match.players.find((p) => p.id === match.controlledId);
  actors.marker.visible = !!c;
  actors.arrow.visible = !!c;
  if (c) {
    actors.marker.position.set(c.pos[0], 0.02, c.pos[1]);
    actors.arrow.position.set(c.pos[0], 2.25 + Math.sin(t * 6) * 0.06, c.pos[1]);
  }
}
