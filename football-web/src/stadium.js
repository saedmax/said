// Night stadium: pitch, LED boards, goals with rippling nets, two-tier stands
// with a 3D crowd, roof, floodlight masts, corner flags, dugouts, sky.
// Game coords (x along the pitch, y across, z up) map to three as (x, z, y).

import * as THREE from 'three';
import { GOAL, PITCH } from './consts.js';
import { createCrowd } from './crowd.js';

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

function canvasTex(w, h, draw, srgb = true) {
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c);
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = THREE.RepeatWrapping;
  t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 8;
  return t;
}

// ------------------------------------------------------------------ pitch
function grassDetail() {
  return canvasTex(256, 256, (g, w, h) => {
    const img = g.createImageData(w, h);
    for (let i = 0; i < w * h; i++) {
      const v = 110 + Math.random() * 120;
      img.data[i * 4] = v;
      img.data[i * 4 + 1] = v;
      img.data[i * 4 + 2] = v;
      img.data[i * 4 + 3] = 255;
    }
    g.putImageData(img, 0, 0);
  }, false);
}

function addPitch(scene, loader) {
  const bump = grassDetail();
  bump.repeat.set(140, 90);
  const grass = new THREE.Mesh(
    new THREE.PlaneGeometry(TURF_LEN, TURF_WID),
    new THREE.MeshStandardMaterial({ map: loadTex(loader, 'assets/pitch.jpg'), roughness: 0.92, bumpMap: bump, bumpScale: 0.6 }),
  );
  grass.rotation.x = -Math.PI / 2;
  grass.receiveShadow = true;
  scene.add(grass);
  const apron = new THREE.Mesh(
    new THREE.PlaneGeometry(120, 90),
    new THREE.MeshStandardMaterial({ color: 0x1d3322, roughness: 1 }),
  );
  apron.rotation.x = -Math.PI / 2;
  apron.position.y = -0.01;
  apron.receiveShadow = true;
  scene.add(apron);
}

// ------------------------------------------------------------------ LED boards
const ADS = [
  ['MATCH DAY', '#0d1f66', '#ffd84a'],
  ['STRIKER ENERGY', '#111', '#7cff5a'],
  ['TOP BIN', '#d21f2a', '#fff'],
  ['GOAL!', '#ffd21f', '#111'],
  ['FOOTBALL WEB', '#1c56d8', '#fff'],
  ['NET RIPPLE', '#0a0a0a', '#36d6ff'],
];

function ledTexture() {
  const cell = 512;
  return canvasTex(cell * ADS.length, 64, (g, w, h) => {
    ADS.forEach(([text, bg, fg], i) => {
      g.fillStyle = bg;
      g.fillRect(i * cell, 0, cell, h);
      g.fillStyle = fg;
      g.font = 'italic 900 40px system-ui, Arial, sans-serif';
      g.textAlign = 'center';
      g.textBaseline = 'middle';
      g.fillText(text, i * cell + cell / 2, h / 2 + 2);
    });
    g.fillStyle = 'rgba(0,0,0,0.28)';
    for (let x = 0; x < w; x += 4) g.fillRect(x, 0, 1, h);
    for (let y = 0; y < h; y += 4) g.fillRect(0, y, w, 1);
  });
}

function addBoards(scene) {
  const tex = ledTexture();
  const led = new THREE.MeshStandardMaterial({ map: tex, emissive: 0xffffff, emissiveMap: tex, emissiveIntensity: 1.4, roughness: 0.5 });
  const back = new THREE.MeshStandardMaterial({ color: 0x0f1424, roughness: 0.8 });
  const h = PITCH.boardH;
  const place = (x, z, rotY, length) => {
    const geo = new THREE.BoxGeometry(length, h, 0.12);
    const uv = geo.getAttribute('uv');
    for (let i = 0; i < uv.count; i++) uv.setX(i, (uv.getX(i) * (length / 5)) / ADS.length);
    const b = new THREE.Mesh(geo, [back, back, back, back, led, back]);
    b.position.set(x, h / 2, z);
    b.rotation.y = rotY;
    b.castShadow = true;
    scene.add(b);
  };
  place(0, -PITCH.boardY - 0.06, 0, PITCH.boardX * 2);
  place(0, PITCH.boardY + 0.06, Math.PI, PITCH.boardX * 2);
  place(-PITCH.boardX - 0.06, 0, Math.PI / 2, PITCH.boardY * 2);
  place(PITCH.boardX + 0.06, 0, -Math.PI / 2, PITCH.boardY * 2);
  return (t) => {
    tex.offset.x = (t * 0.02) % 1;
  };
}

// ------------------------------------------------------------------ goals
function netMaterial(uniforms, repeat) {
  const tex = canvasTex(64, 64, (g) => {
    g.strokeStyle = 'rgba(255,255,255,1)';
    g.lineWidth = 3;
    g.beginPath();
    g.moveTo(0, 32);
    g.lineTo(32, 0);
    g.lineTo(64, 32);
    g.lineTo(32, 64);
    g.closePath();
    g.stroke();
  });
  tex.repeat.set(repeat[0], repeat[1]);
  const mat = new THREE.MeshStandardMaterial({ map: tex, transparent: true, alphaTest: 0.35, side: THREE.DoubleSide, roughness: 1 });
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, uniforms);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nuniform vec3 uHit; uniform float uHitAge, uHitAmp;')
      .replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
vec3 wp = (modelMatrix * vec4(position, 1.0)).xyz;
float d = distance(wp, uHit);
float ripple = uHitAmp * exp(-d * 1.6) * exp(-uHitAge * 3.0) * sin(d * 9.0 - uHitAge * 22.0 + 1.57);
transformed += normal * ripple;`,
      );
  };
  return mat;
}

function addGoal(scene, side) {
  const g = new THREE.Group();
  const white = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.25, metalness: 0.3 });
  const r = GOAL.postR;
  const h = GOAL.height + r;
  const hw = GOAL.halfW + r;
  const d = GOAL.depth;
  const post = new THREE.CylinderGeometry(r, r, h, 16);
  for (const s of [-1, 1]) {
    const p = new THREE.Mesh(post, white);
    p.position.set(0, h / 2, s * hw);
    p.castShadow = true;
    g.add(p);
    const stay = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, Math.hypot(d, h), 8), white);
    stay.position.set(d / 2, h / 2, s * hw);
    stay.rotation.z = Math.atan2(d, h);
    g.add(stay);
  }
  const bar = new THREE.Mesh(new THREE.CylinderGeometry(r, r, hw * 2 + r * 2, 16), white);
  bar.rotation.x = Math.PI / 2;
  bar.position.set(0, h, 0);
  bar.castShadow = true;
  g.add(bar);
  const uniforms = { uHit: { value: new THREE.Vector3(0, -99, 0) }, uHitAge: { value: 9 }, uHitAmp: { value: 0 } };
  const back = new THREE.Mesh(new THREE.PlaneGeometry(hw * 2, h, 24, 12), netMaterial(uniforms, [hw * 14, h * 7]));
  back.rotation.y = Math.PI / 2;
  back.position.set(d, h / 2, 0);
  g.add(back);
  for (const s of [-1, 1]) {
    const sn = new THREE.Mesh(new THREE.PlaneGeometry(d, h, 8, 12), netMaterial(uniforms, [d * 7, h * 7]));
    sn.position.set(d / 2, h / 2, s * hw);
    g.add(sn);
  }
  const roof = new THREE.Mesh(new THREE.PlaneGeometry(d, hw * 2, 8, 24), netMaterial(uniforms, [d * 7, hw * 14]));
  roof.rotation.x = Math.PI / 2;
  roof.position.set(d / 2, h, 0);
  g.add(roof);
  g.position.x = side * PITCH.halfX;
  if (side < 0) g.rotation.y = Math.PI;
  scene.add(g);
  return uniforms;
}

// ------------------------------------------------------------------ stands
function addStand(scene, ctx, x, z, rotY, length, opts) {
  const { loader, concrete, seatMat, roofMat, crowdRows } = ctx;
  const g = new THREE.Group();
  const tiers = opts.tiers;
  const td = 0.85;
  const tr = 0.42;
  const base = 1.3;
  const front = 2.0;
  for (let i = 0; i < tiers; i++) {
    const step = new THREE.Mesh(new THREE.BoxGeometry(length, base + tr * i, td), concrete);
    step.position.set(0, (base + tr * i) / 2, -front - td * i - td / 2);
    step.receiveShadow = true;
    g.add(step);
    const seat = new THREE.Mesh(new THREE.BoxGeometry(length, 0.12, 0.38), seatMat);
    seat.position.set(0, base + tr * i + 0.06, -front - td * i - 0.55);
    g.add(seat);
  }
  const wall = new THREE.Mesh(new THREE.BoxGeometry(length, base, 0.25), new THREE.MeshStandardMaterial({ color: 0x14204a, roughness: 0.7 }));
  wall.position.set(0, base / 2, -front + 0.12);
  g.add(wall);
  // upper tier: textured crowd on a steep slope
  const upDepth = opts.upper * td;
  const upRise = opts.upper * tr * 1.35;
  const up0 = base + tr * tiers + 1.6;
  const slope = Math.hypot(upDepth, upRise);
  const crowdTex = loadTex(loader, 'assets/crowd.jpg', { repeat: [length / 4.8, opts.upper / 4] });
  const upper = new THREE.Mesh(
    new THREE.PlaneGeometry(length, slope),
    new THREE.MeshStandardMaterial({ map: crowdTex, roughness: 1, emissive: 0xffffff, emissiveMap: crowdTex, emissiveIntensity: 0.12 }),
  );
  upper.rotation.x = -(Math.PI / 2 - Math.atan2(upRise, upDepth));
  upper.position.set(0, up0 + upRise / 2, -front - td * tiers - 0.8 - upDepth / 2);
  g.add(upper);
  const fascia = new THREE.Mesh(new THREE.BoxGeometry(length, 1.6, 0.3), new THREE.MeshStandardMaterial({ color: 0x0d1430, roughness: 0.6 }));
  fascia.position.set(0, up0 - 0.8, -front - td * tiers - 0.5);
  g.add(fascia);
  const stripTex = ledTexture();
  stripTex.repeat.set(length / 30, 1);
  const strip = new THREE.Mesh(new THREE.PlaneGeometry(length, 0.55), new THREE.MeshBasicMaterial({ map: stripTex, toneMapped: false }));
  strip.position.set(0, up0 - 0.8, -front - td * tiers - 0.34);
  g.add(strip);
  const backH = up0 + upRise + 6;
  const backZ = -front - td * tiers - 1.2 - upDepth;
  const back = new THREE.Mesh(new THREE.BoxGeometry(length + 2, backH, 0.5), concrete);
  back.position.set(0, backH / 2, backZ);
  g.add(back);
  const roofD = td * tiers + upDepth + 4;
  const roofY = backH - 0.3;
  const roofZ = backZ + roofD / 2 - 0.2;
  const roof = new THREE.Mesh(new THREE.BoxGeometry(length + 2, 0.3, roofD), roofMat);
  roof.position.set(0, roofY, roofZ);
  roof.rotation.x = 0.06;
  g.add(roof);
  const truss = new THREE.MeshStandardMaterial({ color: 0xc9ced6, metalness: 0.6, roughness: 0.35 });
  const nBeams = Math.max(2, Math.floor(length / 8));
  for (let i = 0; i <= nBeams; i++) {
    const beam = new THREE.Mesh(new THREE.BoxGeometry(0.25, 0.9, roofD), truss);
    beam.position.set(-length / 2 + (i * length) / nBeams, roofY - 0.55, roofZ);
    beam.rotation.x = 0.06;
    g.add(beam);
  }
  const edge = new THREE.Mesh(new THREE.BoxGeometry(length + 2, 0.18, 0.18), new THREE.MeshBasicMaterial({ color: new THREE.Color(0xfff3d6).multiplyScalar(3), toneMapped: false }));
  edge.position.set(0, roofY - 0.25 - Math.sin(0.06) * roofD * 0.5, roofZ + roofD / 2);
  g.add(edge);
  g.position.set(x, 0, z);
  g.rotation.y = rotY;
  scene.add(g);
  g.updateMatrixWorld(true);
  const dir = new THREE.Vector3(1, 0, 0).applyQuaternion(g.quaternion);
  for (let i = 0; i < tiers; i++) {
    const start = new THREE.Vector3(-length / 2 + 0.3, base + tr * i + 0.1, -front - td * i - 0.5).applyMatrix4(g.matrixWorld);
    crowdRows.push({ start, dir, length: length - 0.6, facing: rotY });
  }
}

function addFloodlights(scene) {
  const pole = new THREE.MeshStandardMaterial({ color: 0x8d949d, metalness: 0.7, roughness: 0.35 });
  const frame = new THREE.MeshStandardMaterial({ color: 0x30343a, metalness: 0.5, roughness: 0.5 });
  const lamp = new THREE.MeshBasicMaterial({ color: new THREE.Color(0xfff8e6).multiplyScalar(6), toneMapped: false });
  const lampGeo = new THREE.CircleGeometry(0.32, 12);
  for (const sx of [-1, 1]) {
    for (const sz of [-1, 1]) {
      const g = new THREE.Group();
      const p = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.55, 30, 10), pole);
      p.position.y = 15;
      g.add(p);
      const head = new THREE.Group();
      head.position.y = 30.5;
      head.add(new THREE.Mesh(new THREE.BoxGeometry(5.2, 3.2, 0.3), frame));
      for (let r = 0; r < 4; r++) {
        for (let c = 0; c < 7; c++) {
          const l = new THREE.Mesh(lampGeo, lamp);
          l.position.set(-2.1 + c * 0.7, -1.1 + r * 0.73, 0.16);
          head.add(l);
        }
      }
      g.add(head);
      g.position.set(sx * 30, 0, sz * 24);
      scene.add(g);
      g.updateMatrixWorld(true);
      head.lookAt(new THREE.Vector3(0, 0, 0));
    }
  }
}

function addFlags(scene) {
  const flags = [];
  const pole = new THREE.MeshStandardMaterial({ color: 0xffffff });
  const cloth = new THREE.MeshStandardMaterial({ color: 0xffd21f, side: THREE.DoubleSide, emissive: 0x332200 });
  for (const sx of [-1, 1]) {
    for (const sz of [-1, 1]) {
      const p = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 1.5, 6), pole);
      p.position.set(sx * PITCH.halfX, 0.75, sz * PITCH.halfY);
      p.castShadow = true;
      scene.add(p);
      const geo = new THREE.PlaneGeometry(0.4, 0.3, 6, 1);
      geo.translate(0.2, 0, 0);
      const f = new THREE.Mesh(geo, cloth);
      f.position.set(sx * PITCH.halfX, 1.33, sz * PITCH.halfY);
      scene.add(f);
      flags.push(f);
    }
  }
  return (t) => {
    flags.forEach((f, i) => {
      const pos = f.geometry.getAttribute('position');
      for (let k = 0; k < pos.count; k++) {
        const x = pos.getX(k);
        pos.setZ(k, Math.sin(t * 6 + x * 10 + i) * 0.05 * x * 2.5);
      }
      pos.needsUpdate = true;
      f.rotation.y = 0.6 + Math.sin(t * 0.7 + i) * 0.2;
    });
  };
}

function addDugouts(scene) {
  const glass = new THREE.MeshStandardMaterial({ color: 0x9fc4ff, transparent: true, opacity: 0.35, roughness: 0.1, metalness: 0.2, side: THREE.DoubleSide });
  const shell = new THREE.MeshStandardMaterial({ color: 0x1b1f2a, roughness: 0.6 });
  const seats = [new THREE.MeshStandardMaterial({ color: 0x1c56d8 }), new THREE.MeshStandardMaterial({ color: 0xd8282b })];
  [-1, 1].forEach((sx, k) => {
    const g = new THREE.Group();
    const base = new THREE.Mesh(new THREE.BoxGeometry(5, 0.1, 1.4), shell);
    base.position.y = 0.05;
    g.add(base);
    const back = new THREE.Mesh(new THREE.BoxGeometry(5, 1.6, 0.08), shell);
    back.position.set(0, 0.8, 0.7);
    g.add(back);
    const roof = new THREE.Mesh(new THREE.CylinderGeometry(1.5, 1.5, 5, 16, 1, true, 0, Math.PI / 2), glass);
    roof.rotation.z = Math.PI / 2;
    roof.position.set(0, 0.1, 0.7);
    g.add(roof);
    for (let i = 0; i < 7; i++) {
      const s = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.45, 0.45), seats[k]);
      s.position.set(-2.1 + i * 0.7, 0.3, 0.35);
      g.add(s);
    }
    g.position.set(sx * 5, 0, PITCH.boardY + 2.6);
    scene.add(g);
  });
}

function addSky(scene) {
  const tex = canvasTex(16, 256, (g, w, h) => {
    const grd = g.createLinearGradient(0, 0, 0, h);
    grd.addColorStop(0, '#02040b');
    grd.addColorStop(0.55, '#0b1838');
    grd.addColorStop(1, '#25335a');
    g.fillStyle = grd;
    g.fillRect(0, 0, w, h);
  });
  const sky = new THREE.Mesh(
    new THREE.SphereGeometry(200, 24, 16),
    new THREE.MeshBasicMaterial({ map: tex, side: THREE.BackSide, fog: false, depthWrite: false }),
  );
  sky.renderOrder = -1;
  scene.add(sky);
  const pts = [];
  for (let i = 0; i < 600; i++) {
    const a = Math.random() * Math.PI * 2;
    const e = 0.25 + Math.random() * 1.2;
    pts.push(Math.cos(a) * Math.cos(e) * 190, Math.sin(e) * 190, Math.sin(a) * Math.cos(e) * 190);
  }
  const stars = new THREE.BufferGeometry();
  stars.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3));
  scene.add(new THREE.Points(stars, new THREE.PointsMaterial({ color: 0xffffff, size: 0.7, fog: false })));
}

export function buildStadium(scene, quality = 'high') {
  const loader = new THREE.TextureLoader();
  addSky(scene);
  addPitch(scene, loader);
  const tickBoards = addBoards(scene);
  const nets = [addGoal(scene, 1), addGoal(scene, -1)];
  const ctx = {
    loader,
    concrete: new THREE.MeshStandardMaterial({ color: 0x6f727a, roughness: 0.95 }),
    seatMat: new THREE.MeshStandardMaterial({ color: 0x1840a8, roughness: 0.6 }),
    roofMat: new THREE.MeshStandardMaterial({ color: 0x2b2f38, roughness: 0.7, metalness: 0.3 }),
    crowdRows: [],
  };
  const by = PITCH.boardY;
  const bx = PITCH.boardX;
  // far long side faces the TV camera; the camera side stays open
  addStand(scene, ctx, 0, -by - 0.5, 0, bx * 2 + 6, { tiers: 8, upper: 9 });
  addStand(scene, ctx, -bx - 0.5, 0, Math.PI / 2, by * 2 + 1, { tiers: 6, upper: 7 });
  addStand(scene, ctx, bx + 0.5, 0, -Math.PI / 2, by * 2 + 1, { tiers: 6, upper: 7 });
  const crowd = createCrowd(scene, ctx.crowdRows, quality === 'low' ? 0.6 : 1);
  addFloodlights(scene);
  const tickFlags = addFlags(scene);
  addDugouts(scene);
  return {
    crowd,
    update(t, dt, excite) {
      tickBoards(t);
      tickFlags(t);
      crowd.update(t, excite);
      for (const n of nets) n.uHitAge.value += dt;
    },
    netHit(side, x, y, z, strength) {
      const n = nets[side > 0 ? 0 : 1];
      n.uHit.value.set(x, z, y);
      n.uHitAge.value = 0;
      n.uHitAmp.value = Math.min(0.35, 0.08 + strength * 0.012);
    },
  };
}
