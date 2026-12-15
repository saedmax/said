// Night stadium built by the studio's Blender agents
// (studio/blender/web/build_web_stadium.py -> assets/stadium.json), plus the
// live parts: scrolling LED boards, rippling nets, waving corner flags,
// a cheering crowd and the night sky.
// Game coords (x along the pitch, y across, z up) map to three as (x, z, y).

import * as THREE from 'three';
import { loadGlbJson } from './players.js';

function patchNet(mat, uniforms) {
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
  mat.needsUpdate = true;
}

function patchCrowd(mat, uniforms) {
  // fans bounce in clusters; more of them and higher when excited
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, uniforms);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nuniform float uTime, uExcite;\nfloat chash(vec2 p){return fract(sin(dot(p, vec2(12.9898,78.233))) * 43758.5453);}')
      .replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
vec3 cw = (modelMatrix * vec4(position, 1.0)).xyz;
float seed = chash(floor(cw.xz * 1.6));
float on = step(1.0 - uExcite, seed);
transformed.y += on * max(0.0, sin(uTime * (7.0 + seed * 4.0) + seed * 30.0)) * 0.18;`,
      );
  };
  mat.needsUpdate = true;
}

function addSky(scene) {
  const c = document.createElement('canvas');
  c.width = 16;
  c.height = 256;
  const g = c.getContext('2d');
  const grd = g.createLinearGradient(0, 0, 0, 256);
  grd.addColorStop(0, '#02040b');
  grd.addColorStop(0.55, '#0b1838');
  grd.addColorStop(1, '#25335a');
  g.fillStyle = grd;
  g.fillRect(0, 0, 16, 256);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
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

export async function buildStadium(scene) {
  addSky(scene);
  const gltf = await loadGlbJson('assets/stadium.json');
  const root = gltf.scene;
  const nets = {};
  const flags = [];
  const crowdU = { uTime: { value: 0 }, uExcite: { value: 0.2 } };
  let ads = null;
  const done = new Set();
  root.traverse((o) => {
    if (o.name.startsWith('CornerFlag_')) flags.push(o);
    if (!o.isMesh) return;
    o.receiveShadow = true;
    o.castShadow = !/Pitch|Ground|Net|Stand|Roof/.test(o.name);
    const m = o.material;
    if (m.map) m.map.anisotropy = 8;
    if (m.name === 'M_Ads' && !ads) ads = m;
    if (m.name === 'M_Crowd' && !done.has(m)) {
      patchCrowd(m, crowdU);
      done.add(m);
    }
    if (o.name === 'NetPlusX' || o.name === 'NetMinusX') {
      const u = { uHit: { value: new THREE.Vector3(0, -99, 0) }, uHitAge: { value: 9 }, uHitAmp: { value: 0 } };
      o.material = m.clone();
      patchNet(o.material, u);
      nets[o.name] = u;
    }
    if (m.name === 'Lamp') m.toneMapped = false;
  });
  scene.add(root);
  const adTex = ads?.map;
  if (adTex) adTex.wrapS = THREE.RepeatWrapping;
  if (ads?.emissiveMap) ads.emissiveMap.wrapS = THREE.RepeatWrapping;
  const base = flags.map((f) => f.rotation.y);
  return {
    update(t, dt, excite) {
      if (adTex) adTex.offset.x = (t * 0.02) % 1;
      if (ads?.emissiveMap && ads.emissiveMap !== adTex) ads.emissiveMap.offset.x = (t * 0.02) % 1;
      flags.forEach((f, i) => {
        f.rotation.y = base[i] + Math.sin(t * 2.3 + i) * 0.35;
      });
      crowdU.uTime.value = t;
      crowdU.uExcite.value += (excite - crowdU.uExcite.value) * Math.min(1, dt * 2);
      for (const n of Object.values(nets)) n.uHitAge.value += dt;
    },
    netHit(side, x, y, z, strength) {
      const n = nets[side > 0 ? 'NetPlusX' : 'NetMinusX'];
      if (!n) return;
      n.uHit.value.set(x, z, y);
      n.uHitAge.value = 0;
      n.uHitAmp.value = Math.min(0.35, 0.08 + strength * 0.012);
    },
  };
}
