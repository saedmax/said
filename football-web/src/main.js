// Entry: renderer, TV camera, fixed-step match loop, HUD and menus.

import * as THREE from 'three';
import { buildStadium } from './stadium.js';
import { createActors, updateActors } from './actors.js';
import { createMatch, stepMatch, emptyInput } from './match.js';
import { createInput, bindTouchControls } from './input.js';
import { createAudio } from './audio.js';
import { PITCH } from './consts.js';

const STEP = 1 / 60;
const $ = (id) => document.getElementById(id);

const TEAM_NAMES = ['الأزرق', 'الأحمر'];

function createRenderer(canvas) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  return renderer;
}

function createScene() {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0b1426);
  scene.fog = new THREE.Fog(0x0b1426, 60, 140);
  scene.add(new THREE.HemisphereLight(0xbfd4ff, 0x2a3a22, 0.9));
  const sun = new THREE.DirectionalLight(0xfff4e0, 2.2);
  sun.position.set(-14, 30, 18);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  const s = sun.shadow.camera;
  s.left = -24;
  s.right = 24;
  s.top = 18;
  s.bottom = -18;
  s.near = 5;
  s.far = 80;
  sun.shadow.bias = -0.0005;
  sun.shadow.normalBias = 0.02;
  scene.add(sun);
  const fill = new THREE.DirectionalLight(0xdfe8ff, 0.6);
  fill.position.set(16, 22, -14);
  scene.add(fill);
  buildStadium(scene);
  return scene;
}

function createCamera() {
  const cam = new THREE.PerspectiveCamera(38, 16 / 9, 0.1, 300);
  cam.position.set(0, 14, 26);
  return cam;
}

const camTarget = new THREE.Vector3();
const camPos = new THREE.Vector3();

function updateCamera(cam, match, dt, mode) {
  const b = match.ball.p;
  const narrow = cam.aspect < 1.1;
  const bx = THREE.MathUtils.clamp(b[0], -PITCH.halfX + 2, PITCH.halfX - 2);
  const by = THREE.MathUtils.clamp(b[1], -PITCH.halfY, PITCH.halfY);
  if (mode === 'wide') {
    camTarget.set(bx * 0.5, 0, by * 0.15);
    camPos.set(bx * 0.45, narrow ? 34 : 24, narrow ? 34 : 32);
  } else {
    camTarget.set(bx * 0.92, 0.5, by * 0.55);
    camPos.set(bx * 0.82, narrow ? 21 : 13, by * 0.3 + (narrow ? 26 : 19));
  }
  const k = 1 - Math.exp(-dt * 3.2);
  cam.position.lerp(camPos, k);
  cam.userData.look = cam.userData.look ?? camTarget.clone();
  cam.userData.look.lerp(camTarget, 1 - Math.exp(-dt * 5));
  cam.lookAt(cam.userData.look);
}

function fmtClock(sec, total) {
  // show match time scaled to 90 minutes, like TV games
  const mins = Math.min(90, (sec / total) * 90);
  const m = Math.floor(mins);
  const s = Math.floor((mins - m) * 60);
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function drawRadar(ctx2d, match) {
  const W = ctx2d.canvas.width;
  const H = ctx2d.canvas.height;
  const sx = W / (PITCH.boardX * 2);
  const sy = H / (PITCH.boardY * 2);
  ctx2d.clearRect(0, 0, W, H);
  ctx2d.fillStyle = 'rgba(20,60,30,0.75)';
  ctx2d.fillRect(0, 0, W, H);
  ctx2d.strokeStyle = 'rgba(255,255,255,0.6)';
  ctx2d.lineWidth = 1;
  const px = (x) => (x + PITCH.boardX) * sx;
  const py = (y) => (y + PITCH.boardY) * sy;
  ctx2d.strokeRect(px(-PITCH.halfX), py(-PITCH.halfY), PITCH.halfX * 2 * sx, PITCH.halfY * 2 * sy);
  ctx2d.beginPath();
  ctx2d.moveTo(px(0), py(-PITCH.halfY));
  ctx2d.lineTo(px(0), py(PITCH.halfY));
  ctx2d.stroke();
  for (const p of match.players) {
    ctx2d.fillStyle = p.id === match.controlledId ? '#ffe14d' : p.team === 0 ? '#3d7bff' : '#ff4a3d';
    ctx2d.beginPath();
    ctx2d.arc(px(p.pos[0]), py(p.pos[1]), p.id === match.controlledId ? 4 : 3, 0, Math.PI * 2);
    ctx2d.fill();
  }
  ctx2d.fillStyle = '#fff';
  ctx2d.beginPath();
  ctx2d.arc(px(match.ball.p[0]), py(match.ball.p[1]), 2.5, 0, Math.PI * 2);
  ctx2d.fill();
}

function showBanner(text, ms = 2000) {
  const el = $('banner');
  el.textContent = text;
  el.classList.add('show');
  clearTimeout(showBanner.t);
  showBanner.t = setTimeout(() => el.classList.remove('show'), ms);
}

function readOptions() {
  const val = (name) => document.querySelector(`input[name="${name}"]:checked`)?.value;
  return {
    difficulty: val('difficulty') ?? 'Normal',
    teamSize: Number(val('size') ?? 4),
    lengthSec: Number(val('length') ?? 180),
  };
}

function boot() {
  const canvas = $('game');
  const renderer = createRenderer(canvas);
  const scene = createScene();
  const camera = createCamera();
  const input = createInput(canvas);
  const audio = createAudio();
  const radar = $('radar').getContext('2d');
  bindTouchControls(input.touch, {
    stick: $('stick'),
    knob: $('knob'),
    buttons: { shoot: $('bShoot'), pass: $('bPass'), lob: $('bLob'), tackle: $('bTackle'), switchPlayer: $('bSwitch') },
  });

  let match = null;
  let actors = null;
  let paused = true;
  let camMode = 'tv';
  let acc = 0;
  let last = performance.now();
  let fpsAcc = 0;
  let fpsFrames = 0;

  // idle demo behind the menu: AI vs AI
  function newMatch(opts, demo) {
    if (actors) {
      for (const m of actors.players) scene.remove(m.root);
      scene.remove(actors.ball, actors.ballShadow, actors.marker, actors.arrow);
    }
    match = createMatch({ ...opts, humanTeam: demo ? -1 : 0 });
    actors = createActors(scene, match);
    window.__match = match;
  }
  newMatch({ teamSize: 4, difficulty: 'Normal', lengthSec: 600 }, true);

  function resize() {
    const w = window.innerWidth;
    const h = window.innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  window.addEventListener('resize', resize);
  resize();

  function start() {
    audio.start();
    newMatch(readOptions(), false);
    $('menu').classList.add('hidden');
    $('end').classList.add('hidden');
    $('hud').classList.remove('hidden');
    paused = false;
    showBanner('ابدأ! Kick off', 1500);
  }
  $('startBtn').addEventListener('click', start);
  $('againBtn').addEventListener('click', start);
  $('menuBtn').addEventListener('click', () => {
    $('end').classList.add('hidden');
    $('menu').classList.remove('hidden');
    $('hud').classList.add('hidden');
    newMatch({ teamSize: 4, difficulty: 'Normal', lengthSec: 600 }, true);
    paused = true;
  });
  $('muteBtn').addEventListener('click', () => {
    audio.setMuted(!audio.isMuted());
    $('muteBtn').textContent = audio.isMuted() ? '🔇' : '🔊';
  });
  $('camBtn').addEventListener('click', () => {
    camMode = camMode === 'tv' ? 'wide' : 'tv';
  });
  $('pauseBtn').addEventListener('click', () => togglePause());
  function togglePause() {
    if (!$('menu').classList.contains('hidden') || match.humanTeam < 0 || match.phase === 'end') return;
    paused = !paused;
    $('pause').classList.toggle('hidden', !paused);
  }
  $('resumeBtn').addEventListener('click', () => togglePause());
  window.addEventListener('keydown', (e) => {
    if (e.code === 'Escape' || e.code === 'KeyP') togglePause();
    if (e.code === 'KeyC') camMode = camMode === 'tv' ? 'wide' : 'tv';
    if (e.code === 'Enter' && !$('menu').classList.contains('hidden')) start();
  });

  function handleEvents(events) {
    for (const ev of events) {
      audio.play(ev);
      if (match.humanTeam < 0) continue;
      if (ev.type === 'goal') {
        const name = TEAM_NAMES[ev.team];
        showBanner(ev.own ? `هدف عكسي! ${name}` : `⚽ هدف! GOAL ${name}`, 2600);
      } else if (ev.type === 'save' && !ev.parry) {
        showBanner('تصدي! Save', 900);
      } else if (ev.type === 'post') {
        showBanner('القائم! Post', 900);
      } else if (ev.type === 'whistle' && ev.kind === 'end') {
        finish();
      }
    }
  }

  function finish() {
    const [a, b] = match.score;
    const res = a > b ? 'فزت! You win' : a < b ? 'خسرت. You lose' : 'تعادل. Draw';
    $('endTitle').textContent = res;
    $('endScore').textContent = `${TEAM_NAMES[0]} ${a} - ${b} ${TEAM_NAMES[1]}`;
    $('endStats').textContent = `تسديدات Shots: ${match.stats.shots[0]} - ${match.stats.shots[1]}`;
    setTimeout(() => {
      $('end').classList.remove('hidden');
      $('hud').classList.add('hidden');
    }, 1800);
  }

  function updateHud() {
    $('scoreA').textContent = match.score[0];
    $('scoreB').textContent = match.score[1];
    $('clock').textContent = fmtClock(match.clock, match.lengthSec);
    const charge = match.shootCharge;
    $('power').style.transform = `scaleX(${charge})`;
    $('powerWrap').classList.toggle('active', charge > 0.02);
  }

  function frame(now) {
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    fpsAcc += dt;
    fpsFrames++;
    if (fpsAcc > 1) {
      $('fps').textContent = `${Math.round(fpsFrames / fpsAcc)} fps`;
      fpsAcc = 0;
      fpsFrames = 0;
    }
    const demo = match.humanTeam < 0;
    if (!paused || demo) {
      acc += dt;
      let n = 0;
      while (acc >= STEP && n < 5) {
        const inp = demo ? emptyInput() : input.poll();
        handleEvents(stepMatch(match, STEP, inp));
        acc -= STEP;
        n++;
      }
      if (n === 5) acc = 0;
      if (demo && match.phase === 'end') newMatch({ teamSize: 4, difficulty: 'Normal', lengthSec: 600 }, true);
    } else {
      input.poll();
    }
    updateActors(actors, match);
    updateCamera(camera, match, dt, demo ? 'wide' : camMode);
    if (!demo) {
      updateHud();
      drawRadar(radar, match);
    }
    renderer.render(scene, camera);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

boot();
