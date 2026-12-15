// Stadium scene: pitch, ad boards, goals with nets, stands with crowd,
// floodlights. Uses the textures made for the UE stadium (football-stadium/).
// Game coords (x along the pitch, y across, z up) map to three as (x, z, y).

import * as THREE from 'three';
import { GOAL, PITCH } from './consts.js';

const TURF_LEN = 36;
const TURF_WID = 23;

function loadTex(loader, url, opts = {}) {
  const t = loader.load(url);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  if (opts.repeat) {
    t.wrapS = THREE.RepeatWrapping;
    t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(opts.repeat[0], opts.repeat[1]);
  }
  return t;
}

function netTexture() {
  const c = document.createElement('canvas');
  c.width = 64;
  c.height = 64;
  const g = c.getContext('2d');
  g.clearRect(0, 0, 64, 64);
  g.strokeStyle = 'rgba(255,255,255,0.9)';
  g.lineWidth = 3;
  g.beginPath();
  g.moveTo(0, 32);
  g.lineTo(32, 0);
  g.lineTo(64, 32);
  g.lineTo(32, 64);
  g.closePath();
  g.stroke();
  const t = new THREE.CanvasTexture(c);
  t.wrapS = THREE.RepeatWrapping;
  t.wrapT = THREE.RepeatWrapping;
  return t;
}

function addPitch(scene, loader) {
  const grass = new THREE.Mesh(
    new THREE.PlaneGeometry(TURF_LEN, TURF_WID),
    new THREE.MeshStandardMaterial({ map: loadTex(loader, 'assets/pitch.jpg'), roughness: 0.95 }),
  );
  grass.rotation.x = -Math.PI / 2;
  grass.receiveShadow = true;
  scene.add(grass);
  const apron = new THREE.Mesh(
    new THREE.PlaneGeometry(90, 70),
    new THREE.MeshStandardMaterial({ color: 0x3b3f45, roughness: 1 }),
  );
  apron.rotation.x = -Math.PI / 2;
  apron.position.y = -0.02;
  apron.receiveShadow = true;
  scene.add(apron);
}

function addBoards(scene, loader) {
  const ads = [0, 1, 2, 3].map((i) => {
    const t = loadTex(loader, 'assets/atlas.jpg');
    const col = i % 2;
    const row = Math.floor(i / 2);
    t.repeat.set(0.5, 0.125);
    t.offset.set(col * 0.5, 1 - (row + 1) / 8);
    return new THREE.MeshStandardMaterial({ map: t, emissive: 0xffffff, emissiveMap: t, emissiveIntensity: 0.35, roughness: 0.6 });
  });
  const back = new THREE.MeshStandardMaterial({ color: 0x16224f, roughness: 0.8 });
  const seg = 3.6;
  let k = 0;
  const place = (x, z, rotY, length) => {
    const n = Math.max(1, Math.round(length / seg));
    const w = length / n;
    for (let i = 0; i < n; i++) {
      const mats = [back, back, back, back, ads[k++ % 4], back];
      const b = new THREE.Mesh(new THREE.BoxGeometry(w - 0.04, PITCH.boardH, 0.08), mats);
      const off = -length / 2 + w * (i + 0.5);
      b.position.set(x + Math.cos(rotY) * off, PITCH.boardH / 2, z - Math.sin(rotY) * off);
      b.rotation.y = rotY;
      b.castShadow = true;
      scene.add(b);
    }
  };
  // +z face of a box looks at the pitch after rotation
  place(0, -PITCH.boardY - 0.04, 0, PITCH.boardX * 2);
  place(0, PITCH.boardY + 0.04, Math.PI, PITCH.boardX * 2);
  place(-PITCH.boardX - 0.04, 0, Math.PI / 2, PITCH.boardY * 2);
  place(PITCH.boardX + 0.04, 0, -Math.PI / 2, PITCH.boardY * 2);
}

function addGoal(scene, side) {
  const g = new THREE.Group();
  const white = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.3, metalness: 0.2 });
  const r = GOAL.postR;
  const h = GOAL.height + r;
  const hw = GOAL.halfW + r;
  const post = new THREE.CylinderGeometry(r, r, h, 12);
  for (const s of [-1, 1]) {
    const p = new THREE.Mesh(post, white);
    p.position.set(0, h / 2, s * hw);
    p.castShadow = true;
    g.add(p);
  }
  const bar = new THREE.Mesh(new THREE.CylinderGeometry(r, r, hw * 2 + r * 2, 12), white);
  bar.rotation.x = Math.PI / 2;
  bar.position.set(0, h, 0);
  bar.castShadow = true;
  g.add(bar);
  // net
  const tex = netTexture();
  const mk = (w, hh, rx, ry) => {
    const t = tex.clone();
    t.needsUpdate = true;
    t.repeat.set(w * 6, hh * 6);
    return new THREE.MeshStandardMaterial({ map: t, transparent: true, alphaTest: 0.3, side: THREE.DoubleSide, roughness: 1 });
  };
  const d = GOAL.depth;
  const back = new THREE.Mesh(new THREE.PlaneGeometry(hw * 2, h), mk(hw * 2, h));
  back.rotation.y = Math.PI / 2;
  back.position.set(d, h / 2, 0);
  g.add(back);
  for (const s of [-1, 1]) {
    const sn = new THREE.Mesh(new THREE.PlaneGeometry(d, h), mk(d, h));
    sn.position.set(d / 2, h / 2, s * hw);
    g.add(sn);
  }
  const roof = new THREE.Mesh(new THREE.PlaneGeometry(d, hw * 2), mk(d, hw * 2));
  roof.rotation.x = Math.PI / 2;
  roof.position.set(d / 2, h, 0);
  g.add(roof);
  g.position.x = side * PITCH.halfX;
  if (side < 0) g.rotation.y = Math.PI;
  scene.add(g);
}

function addStand(scene, loader, roofMat, concrete, x, z, rotY, length, tiers) {
  const g = new THREE.Group();
  const depth = tiers * 0.85;
  const rise = tiers * 0.42;
  const slope = Math.hypot(depth, rise);
  const t = loadTex(loader, 'assets/crowd.jpg', { repeat: [length / 4.8, tiers / 4] });
  const crowd = new THREE.Mesh(
    new THREE.PlaneGeometry(length, slope),
    new THREE.MeshStandardMaterial({ map: t, roughness: 1, emissive: 0x222222 }),
  );
  crowd.rotation.x = -(Math.PI / 2 - Math.atan2(rise, depth));
  crowd.position.set(0, 1.1 + rise / 2, -1.8 - depth / 2);
  g.add(crowd);
  const wall = new THREE.Mesh(new THREE.BoxGeometry(length, 1.1, 0.3), new THREE.MeshStandardMaterial({ color: 0xb0322e }));
  wall.position.set(0, 0.55, -1.8);
  g.add(wall);
  const backWall = new THREE.Mesh(new THREE.BoxGeometry(length, rise + 5, 0.4), concrete);
  backWall.position.set(0, (rise + 5) / 2, -1.8 - depth - 0.3);
  g.add(backWall);
  const roof = new THREE.Mesh(new THREE.BoxGeometry(length + 0.5, 0.25, depth + 2.2), roofMat);
  roof.position.set(0, rise + 4.6, -1.8 - depth / 2 + 0.6);
  roof.rotation.x = -0.08;
  g.add(roof);
  g.position.set(x, 0, z);
  g.rotation.y = rotY;
  scene.add(g);
}

function addFloodlights(scene) {
  const pole = new THREE.MeshStandardMaterial({ color: 0x9aa0a8, metalness: 0.6, roughness: 0.4 });
  const lamp = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xfff6d8, emissiveIntensity: 2.5 });
  for (const sx of [-1, 1]) {
    for (const sz of [-1, 1]) {
      const g = new THREE.Group();
      const p = new THREE.Mesh(new THREE.CylinderGeometry(0.25, 0.4, 24, 8), pole);
      p.position.y = 12;
      g.add(p);
      const head = new THREE.Mesh(new THREE.BoxGeometry(3.2, 1.8, 0.4), lamp);
      head.position.y = 24.5;
      head.lookAt(new THREE.Vector3(-sx * 30, -10, -sz * 30));
      g.add(head);
      g.position.set(sx * 27, 0, sz * 21);
      scene.add(g);
    }
  }
}

export function buildStadium(scene) {
  const loader = new THREE.TextureLoader();
  addPitch(scene, loader);
  addBoards(scene, loader);
  addGoal(scene, 1);
  addGoal(scene, -1);
  const roofMat = new THREE.MeshStandardMaterial({ color: 0x5a6068, roughness: 0.8 });
  const concrete = new THREE.MeshStandardMaterial({ color: 0x8f8d88, roughness: 1 });
  const by = PITCH.boardY;
  const bx = PITCH.boardX;
  // far long side faces the TV camera
  addStand(scene, loader, roofMat, concrete, 0, -by, 0, bx * 2 + 4, 9);
  // no stand on the camera side, so it never blocks the TV view
  addStand(scene, loader, roofMat, concrete, -bx, 0, Math.PI / 2, by * 2, 6);
  addStand(scene, loader, roofMat, concrete, bx, 0, -Math.PI / 2, by * 2, 6);
  addFloodlights(scene);
}
