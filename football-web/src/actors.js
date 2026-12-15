// Ball, ball shadow and the controlled-player marker.

import * as THREE from 'three';
import { BALL } from './consts.js';

// Classic 32-panel ball: 12 black pentagons, 20 white hexagons, dark seams.
// Panels are the Voronoi cells of the icosahedron + dodecahedron directions.
function ballMaterial() {
  const ico = new THREE.IcosahedronGeometry(1, 0);
  const dirs = [];
  const pos = ico.getAttribute('position');
  const seen = new Set();
  for (let i = 0; i < pos.count; i++) {
    const v = new THREE.Vector3().fromBufferAttribute(pos, i).normalize();
    const key = v.toArray().map((x) => x.toFixed(3)).join();
    if (!seen.has(key)) {
      seen.add(key);
      dirs.push(v);
    }
  }
  const penta = dirs.length; // 12
  for (let i = 0; i < pos.count; i += 3) {
    const c = new THREE.Vector3();
    for (let j = 0; j < 3; j++) c.add(new THREE.Vector3().fromBufferAttribute(pos, i + j));
    dirs.push(c.normalize());
  }
  const mat = new THREE.MeshStandardMaterial({ roughness: 0.38, metalness: 0 });
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.uDirs = { value: dirs };
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vObjN;')
      .replace('#include <beginnormal_vertex>', '#include <beginnormal_vertex>\nvObjN = normal;');
    sh.fragmentShader = sh.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
varying vec3 vObjN;
uniform vec3 uDirs[${dirs.length}];`,
      )
      .replace(
        'vec4 diffuseColor = vec4( diffuse, opacity );',
        `vec3 n = normalize(vObjN);
float best = -2.0, second = -2.0; int bi = 0;
for (int i = 0; i < ${dirs.length}; i++) {
  float d = dot(n, uDirs[i]);
  if (d > best) { second = best; best = d; bi = i; } else if (d > second) { second = d; }
}
vec3 panel = bi < ${penta} ? vec3(0.04, 0.045, 0.06) : vec3(0.93);
float seam = 1.0 - smoothstep(0.004, 0.012, best - second);
vec4 diffuseColor = vec4(mix(panel, vec3(0.25), seam * 0.8), opacity);`,
      );
  };
  return mat;
}

export function createActors(scene) {
  const ball = new THREE.Mesh(
    new THREE.SphereGeometry(BALL.radius, 32, 20),
    ballMaterial(),
  );
  ball.castShadow = true;
  scene.add(ball);
  const ballShadow = new THREE.Mesh(
    new THREE.CircleGeometry(0.16, 20),
    new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.35, depthWrite: false }),
  );
  ballShadow.rotation.x = -Math.PI / 2;
  scene.add(ballShadow);
  const marker = new THREE.Mesh(
    new THREE.RingGeometry(0.46, 0.56, 6, 1, 0, Math.PI * 1.7),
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
  return { ball, ballShadow, marker, arrow };
}

const AXIS = new THREE.Vector3();
const Q = new THREE.Quaternion();
const PREV = new THREE.Vector3();

/** Ball, its contact shadow and the controlled-player marker, from a view. */
export function updateActors(actors, view) {
  const t = view.time;
  const b = view.ball;
  const bm = actors.ball;
  PREV.copy(bm.position);
  bm.position.set(b.p[0], b.p[2], b.p[1]);
  const mx = bm.position.x - PREV.x;
  const mz = bm.position.z - PREV.z;
  const d = Math.hypot(mx, mz);
  if (d > 1e-5 && d < 2) {
    AXIS.set(mz, 0, -mx).normalize();
    Q.setFromAxisAngle(AXIS, d / BALL.radius);
    bm.quaternion.premultiply(Q);
  }
  actors.ballShadow.position.set(b.p[0], 0.012, b.p[1]);
  const h = b.p[2];
  actors.ballShadow.scale.setScalar(1 + h * 0.25);
  actors.ballShadow.material.opacity = Math.max(0.05, 0.45 - h * 0.1);
  const c = view.players.find((p) => p.id === view.controlledId);
  actors.marker.visible = !!c && !view.replay;
  actors.arrow.visible = !!c && !view.replay;
  if (c) {
    actors.marker.position.set(c.pos[0], 0.02, c.pos[1]);
    actors.marker.rotation.z = t * 1.5;
    actors.arrow.position.set(c.pos[0], 2.35 + Math.sin(t * 6) * 0.06, c.pos[1]);
  }
}
