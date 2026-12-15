// Entry: renderer, lights, post-processing, cameras, match loop, replays, HUD.

import * as THREE from 'three';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { buildStadium } from './stadium.js';
import { createActors, updateActors } from './actors.js';
import { loadPlayerAsset, createPlayers, removePlayers, updatePlayers, KITS } from './players.js';
import { createMatch, stepMatch, emptyInput } from './match.js';
import { createInput, bindTouchControls } from './input.js';
import { createAudio } from './audio.js';
import { createConfetti, createRecorder, viewAt } from './effects.js';
import { PITCH } from './consts.js';

const STEP = 1 / 60;
const REPLAY_SPEED = 0.45;
const $ = (id) => document.getElementById(id);
const TEAM_NAMES = ['الأزرق', 'الأحمر'];
const DEMO = { teamSize: 4, difficulty: 'Normal', lengthSec: 600 };

function pickQuality() {
  const q = new URLSearchParams(window.location.search).get('q');
  if (q === 'low' || q === 'high') return q;
  return window.matchMedia('(pointer: coarse)').matches ? 'low' : 'high';
}

function createRenderer(canvas, quality) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, quality === 'high' ? 2 : 1.5));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.0;
  return renderer;
}

function addLights(scene, renderer, quality) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 0.25;
  scene.add(new THREE.HemisphereLight(0x9fb4e8, 0x1d3320, 0.4));
  // four floodlight masts: one casts the shadows, the others fill
  const masts = [
    [-30, 31, 24],
    [30, 31, 24],
    [-30, 31, -24],
    [30, 31, -24],
  ];
  masts.forEach(([x, y, z], i) => {
    const l = new THREE.DirectionalLight(0xfff3e2, i === 0 ? 1.7 : 0.45);
    l.position.set(x, y, z);
    if (i === 0) {
      l.castShadow = true;
      const size = quality === 'high' ? 4096 : 2048;
      l.shadow.mapSize.set(size, size);
      const s = l.shadow.camera;
      s.left = -26;
      s.right = 26;
      s.top = 22;
      s.bottom = -22;
      s.near = 10;
      s.far = 110;
      l.shadow.bias = -0.0004;
      l.shadow.normalBias = 0.03;
    }
    scene.add(l);
  });
  scene.fog = new THREE.Fog(0x0b1426, 90, 210);
}

function createComposer(renderer, scene, camera, quality) {
  if (quality !== 'high') return null;
  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  composer.addPass(new UnrealBloomPass(new THREE.Vector2(512, 512), 0.7, 0.5, 1.15));
  composer.addPass(new OutputPass());
  return composer;
}

// ------------------------------------------------------------------ cameras
const camTarget = new THREE.Vector3();
const camPos = new THREE.Vector3();
const lookAt = new THREE.Vector3();

function tvCamera(view, mode, aspect) {
  const b = view.ball.p;
  const narrow = aspect < 1.1;
  const bx = THREE.MathUtils.clamp(b[0], -PITCH.halfX + 2, PITCH.halfX - 2);
  const by = THREE.MathUtils.clamp(b[1], -PITCH.halfY, PITCH.halfY);
  if (mode === 'wide') {
    camTarget.set(bx * 0.5, 0, by * 0.15);
    camPos.set(bx * 0.45, narrow ? 34 : 22, narrow ? 34 : 31);
  } else if (mode === 'close') {
    camTarget.set(bx, 0.8, by * 0.9);
    camPos.set(bx * 0.9, narrow ? 12 : 7.5, by * 0.6 + (narrow ? 18 : 13));
  } else {
    camTarget.set(bx * 0.92, 0.5, by * 0.55);
    camPos.set(bx * 0.82, narrow ? 20 : 12, by * 0.3 + (narrow ? 25 : 18.5));
  }
}

function replayCamera(view, goalSide) {
  // low, behind and beside the goal the ball went into
  const b = view.ball.p;
  camTarget.set(b[0], Math.max(0.6, b[2]), b[1]);
  camPos.set(goalSide * (PITCH.halfX + 6), 2.4, b[1] * 0.4 + 7 * Math.sign(b[1] || 1));
}

function introCamera(k) {
  const a = -Math.PI * 0.85 + k * Math.PI * 0.75;
  const r = 34 - k * 10;
  camPos.set(Math.cos(a) * r, 18 - k * 4, Math.sin(a) * r * 0.8 + 6 * k);
  camTarget.set(0, 1, 0);
}

// ------------------------------------------------------------------ HUD
function fmtClock(sec, total) {
  const mins = Math.min(90, (sec / total) * 90);
  const m = Math.floor(mins);
  const s = Math.floor((mins - m) * 60);
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function drawRadar(ctx2d, view) {
  const W = ctx2d.canvas.width;
  const H = ctx2d.canvas.height;
  const sx = W / (PITCH.boardX * 2);
  const sy = H / (PITCH.boardY * 2);
  ctx2d.clearRect(0, 0, W, H);
  ctx2d.fillStyle = 'rgba(16,48,26,0.78)';
  ctx2d.fillRect(0, 0, W, H);
  ctx2d.strokeStyle = 'rgba(255,255,255,0.55)';
  const px = (x) => (x + PITCH.boardX) * sx;
  const py = (y) => (y + PITCH.boardY) * sy;
  ctx2d.strokeRect(px(-PITCH.halfX), py(-PITCH.halfY), PITCH.halfX * 2 * sx, PITCH.halfY * 2 * sy);
  ctx2d.beginPath();
  ctx2d.moveTo(px(0), py(-PITCH.halfY));
  ctx2d.lineTo(px(0), py(PITCH.halfY));
  ctx2d.stroke();
  for (const p of view.players) {
    const me = p.id === view.controlledId;
    ctx2d.fillStyle = me ? '#ffe14d' : p.team === 0 ? '#4d86ff' : '#ff4a3d';
    ctx2d.beginPath();
    ctx2d.arc(px(p.pos[0]), py(p.pos[1]), me ? 4.5 : 3.2, 0, Math.PI * 2);
    ctx2d.fill();
  }
  ctx2d.fillStyle = '#fff';
  ctx2d.beginPath();
  ctx2d.arc(px(view.ball.p[0]), py(view.ball.p[1]), 2.6, 0, Math.PI * 2);
  ctx2d.fill();
}

function showBanner(text, ms = 2000, big = false) {
  const el = $('banner');
  el.textContent = text;
  el.classList.toggle('big', big);
  el.classList.remove('show');
  void el.offsetWidth;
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

// ------------------------------------------------------------------ boot
async function boot() {
  const quality = pickQuality();
  const canvas = $('game');
  const renderer = createRenderer(canvas, quality);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x05080f);
  addLights(scene, renderer, quality);
  const stadium = buildStadium(scene, quality);
  const camera = new THREE.PerspectiveCamera(36, 16 / 9, 0.1, 500);
  camera.position.set(0, 16, 30);
  const composer = createComposer(renderer, scene, camera, quality);
  const input = createInput(canvas);
  const audio = createAudio();
  const confetti = createConfetti(scene);
  const recorder = createRecorder();
  const radar = $('radar').getContext('2d');
  bindTouchControls(input.touch, {
    stick: $('stick'),
    knob: $('knob'),
    buttons: { shoot: $('bShoot'), pass: $('bPass'), lob: $('bLob'), tackle: $('bTackle'), switchPlayer: $('bSwitch') },
  });

  $('loadText').textContent = 'تحميل اللاعبين… Loading players';
  await loadPlayerAsset();
  $('loading').classList.add('hidden');
  $('menu').classList.remove('hidden');

  const actors = createActors(scene);
  let match = null;
  let rigs = [];
  let paused = true;
  let camMode = 'tv';
  let acc = 0;
  let last = performance.now();
  let fps = { acc: 0, n: 0 };
  let intro = null;
  let replay = null;
  let shake = 0;
  let excite = 0.2;
  let goalSideLast = 1;

  function newMatch(opts, demo) {
    removePlayers(scene, rigs);
    match = createMatch({ ...opts, humanTeam: demo ? -1 : 0 });
    rigs = createPlayers(scene, match);
    recorder.clear();
    replay = null;
    document.body.classList.remove('replaying');
    window.__match = match;
  }
  newMatch(DEMO, true);

  function resize() {
    const w = window.innerWidth;
    const h = window.innerHeight;
    renderer.setSize(w, h, false);
    composer?.setSize(w, h);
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
    intro = { t: 0, dur: 3.4 };
    showBanner(`${TEAM_NAMES[0]}  ضد  ${TEAM_NAMES[1]}`, 3000, true);
  }
  $('startBtn').addEventListener('click', start);
  $('againBtn').addEventListener('click', start);
  $('menuBtn').addEventListener('click', () => {
    $('end').classList.add('hidden');
    $('menu').classList.remove('hidden');
    $('hud').classList.add('hidden');
    newMatch(DEMO, true);
    paused = true;
  });
  $('muteBtn').addEventListener('click', () => {
    audio.setMuted(!audio.isMuted());
    $('muteBtn').textContent = audio.isMuted() ? '🔇' : '🔊';
  });
  const cycleCam = () => {
    camMode = { tv: 'close', close: 'wide', wide: 'tv' }[camMode];
  };
  $('camBtn').addEventListener('click', cycleCam);
  $('pauseBtn').addEventListener('click', () => togglePause());
  function togglePause() {
    if (!$('menu').classList.contains('hidden') || match.humanTeam < 0 || match.phase === 'end') return;
    paused = !paused;
    $('pause').classList.toggle('hidden', !paused);
  }
  $('resumeBtn').addEventListener('click', () => togglePause());
  window.addEventListener('keydown', (e) => {
    if (e.code === 'Escape' || e.code === 'KeyP') togglePause();
    if (e.code === 'KeyC') cycleCam();
    if (e.code === 'Enter' && !$('menu').classList.contains('hidden')) start();
  });

  function handleEvents(events) {
    for (const ev of events) {
      audio.play(ev);
      if (ev.type === 'net') {
        const b = match.ball;
        stadium.netHit(Math.sign(b.p[0]), b.p[0], b.p[1], b.p[2], Math.hypot(b.v[0], b.v[1]) * 3 + 6);
      }
      if (ev.type === 'post') shake = Math.max(shake, 0.25);
      if (ev.type === 'kick' && ev.kind === 'shoot') shake = Math.max(shake, ev.speed > 20 ? 0.12 : 0.05);
      if (ev.type === 'goal') {
        goalSideLast = ev.team === 0 ? 1 : -1;
        excite = 1.6;
        shake = 0.4;
        confetti.burst(goalSideLast * (PITCH.halfX - 2), 0, KITS[ev.team].shirt);
        if (match.humanTeam >= 0) {
          showBanner(ev.own ? 'هدف عكسي!' : 'GOAL!  هدف', 2600, true);
          replay = { pending: true, at: match.time + 2.4, goalTime: match.time };
        }
      }
      if (match.humanTeam < 0) continue;
      if (ev.type === 'save' && !ev.parry) showBanner('تصدي!  SAVE', 1000);
      else if (ev.type === 'post') showBanner('القائم!  POST', 1000);
      else if (ev.type === 'whistle' && ev.kind === 'end') finish();
    }
  }

  function finish() {
    const [a, b] = match.score;
    $('endTitle').textContent = a > b ? 'فزت!  You win' : a < b ? 'خسرت  You lose' : 'تعادل  Draw';
    $('endScore').textContent = `${TEAM_NAMES[0]} ${a} - ${b} ${TEAM_NAMES[1]}`;
    $('endStats').textContent = `تسديدات Shots: ${match.stats.shots[0]} - ${match.stats.shots[1]}`;
    setTimeout(() => {
      $('end').classList.remove('hidden');
      $('hud').classList.add('hidden');
    }, 1800);
  }

  function updateHud(view) {
    $('scoreA').textContent = match.score[0];
    $('scoreB').textContent = match.score[1];
    $('clock').textContent = fmtClock(match.clock, match.lengthSec);
    $('power').style.transform = `scaleX(${match.shootCharge})`;
    $('powerWrap').classList.toggle('active', match.shootCharge > 0.02);
    drawRadar(radar, view);
  }

  function startReplay() {
    const frames = recorder.clip(replay.goalTime, 3.6, 0.9);
    if (frames.length < 10) {
      replay = null;
      return;
    }
    replay = { frames, t: frames[0].time, end: frames[frames.length - 1].time };
    document.body.classList.add('replaying');
  }

  function endReplay() {
    replay = null;
    document.body.classList.remove('replaying');
  }

  function simulate(dt, demo) {
    acc += dt;
    let n = 0;
    while (acc >= STEP && n < 5) {
      const inp = demo ? emptyInput() : input.poll();
      handleEvents(stepMatch(match, STEP, inp));
      recorder.record(match);
      acc -= STEP;
      n++;
    }
    if (n === 5) acc = 0;
    if (replay?.pending && match.time >= replay.at) startReplay();
    if (demo && match.phase === 'end') newMatch(DEMO, true);
  }

  function frame(now) {
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    fps.acc += dt;
    fps.n++;
    if (fps.acc > 1) {
      $('fps').textContent = `${Math.round(fps.n / fps.acc)} fps`;
      fps = { acc: 0, n: 0 };
    }
    const demo = match.humanTeam < 0;
    let view = match;
    let animDt = dt;
    if (replay && !replay.pending) {
      const inp = input.poll();
      replay.t += dt * REPLAY_SPEED;
      animDt = dt * REPLAY_SPEED;
      if (replay.t >= replay.end || inp.shootReleased || inp.pass) endReplay();
      else view = viewAt(replay.frames, replay.t);
    } else if (intro) {
      intro.t += dt;
      input.poll();
      if (intro.t >= intro.dur) intro = null;
    } else if (!paused || demo) {
      simulate(dt, demo);
    } else {
      input.poll();
    }
    const b = match.ball.p;
    excite = Math.max(Math.abs(b[0]) > 10 ? 0.5 : 0.25, excite - dt * 0.18);
    stadium.update(now / 1000, dt, Math.min(1, excite));
    confetti.update(dt);
    updatePlayers(rigs, view, animDt);
    updateActors(actors, view);
    if (view.replay) replayCamera(view, goalSideLast);
    else if (intro) introCamera(Math.min(1, intro.t / intro.dur));
    else tvCamera(view, demo ? 'wide' : camMode, camera.aspect);
    const snap = intro || view.replay ? 1 - Math.exp(-dt * 6) : 1 - Math.exp(-dt * 3.2);
    camera.position.lerp(camPos, snap);
    lookAt.lerp(camTarget, 1 - Math.exp(-dt * 5));
    shake = Math.max(0, shake - dt);
    camera.position.x += (Math.random() - 0.5) * shake * 0.6;
    camera.position.y += (Math.random() - 0.5) * shake * 0.6;
    camera.lookAt(lookAt);
    if (!demo) updateHud(view);
    if (composer) composer.render();
    else renderer.render(scene, camera);
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

boot().catch((e) => {
  $('loadText').textContent = `خطأ في التحميل: ${e.message}`;
});
