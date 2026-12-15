// 3D crowd: one InstancedMesh of low-poly fans, animated in the vertex shader.
// uExcite (0..1) makes them bounce and wave; goals push it up.

import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

const SHIRTS = [0x1c56d8, 0x1c56d8, 0x2f6ff0, 0xd8282b, 0xd8282b, 0xb81f22, 0xffffff, 0xf2c419, 0x202024, 0x2d8a4a];
const SKIN = [0xf1c6a5, 0xdcaa82, 0xc08660, 0x8a5638, 0x5e3b27];

function fanGeometry() {
  const body = new THREE.BoxGeometry(0.36, 0.5, 0.24);
  body.translate(0, 0.25, 0);
  const head = new THREE.SphereGeometry(0.11, 8, 6);
  head.translate(0, 0.63, 0);
  const armL = new THREE.BoxGeometry(0.09, 0.38, 0.09);
  armL.translate(-0.23, 0.33, 0);
  const armR = armL.clone();
  armR.translate(0.46, 0, 0);
  // part id in uv.x: 0 body, 1 head, 2 left arm, 3 right arm
  const tag = (g, id) => {
    const uv = g.getAttribute('uv');
    for (let i = 0; i < uv.count; i++) uv.setXY(i, id, uv.getY(i));
    return g;
  };
  return mergeGeometries([tag(body, 0), tag(head, 1), tag(armL, 2), tag(armR, 3)]);
}

/**
 * rows: array of { start: Vector3, dir: Vector3 (along the row), length,
 * facing: angle (radians, about y) }
 */
export function createCrowd(scene, rows, density = 1) {
  const seats = [];
  for (const r of rows) {
    const n = Math.floor((r.length / 0.56) * density);
    for (let i = 0; i < n; i++) {
      if (Math.random() < 0.08) continue; // empty seat
      const along = (i + 0.5 + (Math.random() - 0.5) * 0.25) * (r.length / n);
      seats.push({ x: r.start.x + r.dir.x * along, y: r.start.y, z: r.start.z + r.dir.z * along, rot: r.facing });
    }
  }
  const mat = new THREE.MeshLambertMaterial({ vertexColors: false });
  const uniforms = { uTime: { value: 0 }, uExcite: { value: 0.15 } };
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, uniforms);
    sh.vertexShader = sh.vertexShader
      .replace(
        '#include <common>',
        `#include <common>
uniform float uTime, uExcite;
varying float vPart;
float hash(float n) { return fract(sin(n) * 43758.5453); }`,
      )
      .replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
vPart = uv.x;
float seed = hash(instanceMatrix[3].x * 12.9898 + instanceMatrix[3].z * 78.233);
float hype = clamp(uExcite + (seed - 0.5) * 0.4, 0.0, 1.0);
float jump = max(0.0, sin(uTime * (6.0 + seed * 4.0) + seed * 40.0)) * 0.22 * smoothstep(0.45, 1.0, hype);
float sway = sin(uTime * (1.3 + seed) + seed * 20.0) * 0.04;
if (uv.x > 1.5) {
  // arms: hang, or wave above the head when excited
  float up = smoothstep(0.3, 0.9, hype + 0.25 * sin(uTime * 2.0 + seed * 9.0));
  float side = uv.x < 2.5 ? -1.0 : 1.0;
  vec3 sh = vec3(side * 0.23, 0.52, 0.0);
  vec3 rel = transformed - sh;
  float a = up * 2.8 * side + sin(uTime * 8.0 + seed * 7.0) * 0.25 * up;
  float c = cos(a), s = sin(a);
  rel = vec3(c * rel.x - s * rel.y, s * rel.x + c * rel.y, rel.z);
  transformed = sh + rel;
}
transformed.y += jump;
transformed.x += sway;`,
      );
  };
  const mesh = new THREE.InstancedMesh(fanGeometry(), mat, seats.length);
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const col = new THREE.Color();
  seats.forEach((s, i) => {
    q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), s.rot);
    const sc = 0.9 + Math.random() * 0.2;
    m.compose(new THREE.Vector3(s.x, s.y, s.z), q, new THREE.Vector3(sc, sc, sc));
    mesh.setMatrixAt(i, m);
    col.setHex(SHIRTS[Math.floor(Math.random() * SHIRTS.length)]);
    mesh.setColorAt(i, col);
  });
  // heads in skin tone: a second instanced mesh would double draw calls, so
  // the fragment shader swaps head colour by part id
  mat.onBeforeCompile = ((prev) => (sh) => {
    prev(sh);
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying float vPart;')
      .replace(
        '#include <color_fragment>',
        `#include <color_fragment>
if (vPart > 0.5 && vPart < 1.5) diffuseColor.rgb = vec3(0.78, 0.55, 0.4);`,
      );
  })(mat.onBeforeCompile);
  mesh.instanceMatrix.needsUpdate = true;
  mesh.frustumCulled = false;
  scene.add(mesh);
  return {
    mesh,
    count: seats.length,
    update(t, excite) {
      uniforms.uTime.value = t;
      uniforms.uExcite.value += (excite - uniforms.uExcite.value) * 0.03;
    },
  };
}

export { SKIN };
