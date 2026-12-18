import { rgbToHsv, findMarker, smooth, toStrokes, pointsUntil, bounds, fitPoints } from "./tracker.js";
import { guessWriting, getSampler, guessWithSampler } from "./guess.js";

const PROC_W = 160;
const PROC_H = 120;
const MIN_PIXELS = 6;
const TRACE_WINDOW_S = 2;
const KEY_STORE = "hw-replay-api-key";

const $ = (id) => document.getElementById(id);
const el = {
  video: $("video"), overlay: $("overlay"), trace: $("traceCanvas"), writing: $("writingCanvas"),
  scrub: $("scrub"), tNow: $("tNow"), tEnd: $("tEnd"), playBtn: $("playBtn"),
  camBtn: $("camBtn"), fileInput: $("fileInput"), recordInput: $("recordInput"), keyRow: $("keyRow"), demoBtn: $("demoBtn"),
  recBtn: $("recBtn"), clearBtn: $("clearBtn"), guessBtn: $("guessBtn"),
  flipX: $("flipX"), flipY: $("flipY"), tol: $("tol"), smoothing: $("smoothing"), swatch: $("swatch"),
  apiKey: $("apiKey"), rememberKey: $("rememberKey"), status: $("status"),
  sourceName: $("sourceName"), fps: $("fps"), camHint: $("camHint"),
  guessText: $("guessText"), guessAlt: $("guessAlt"),
};

const proc = document.createElement("canvas");
proc.width = PROC_W;
proc.height = PROC_H;
const procCtx = proc.getContext("2d", { willReadFrequently: true });

const state = {
  source: null, // "camera" | "file" | "demo"
  stream: null,
  mirror: false,
  target: rgbToHsv(47, 109, 246),
  points: [],
  recording: false,
  recStart: 0,
  live: null, // latest tracked point (raw normalized coords)
  smoothed: null,
  lostLastFrame: true,
  viewTime: 0,
  playing: false,
  frames: 0,
  fpsAt: performance.now(),
};

// ---------- helpers ----------
function setStatus(msg, isError = false) {
  el.status.textContent = msg;
  el.status.classList.toggle("error", isError);
}

function fmt(t) {
  const m = Math.floor(t / 60);
  const s = (t % 60).toFixed(2).padStart(5, "0");
  return `${String(m).padStart(2, "0")}:${s}`;
}

function fitCanvas(canvas) {
  const dpr = window.devicePixelRatio || 1;
  const w = Math.round(canvas.clientWidth * dpr);
  const h = Math.round(canvas.clientHeight * dpr);
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  return { ctx: canvas.getContext("2d"), w, h, dpr };
}

function duration() {
  return state.points.length ? state.points[state.points.length - 1].t : 0;
}

function setTimeline(t) {
  state.viewTime = t;
  el.scrub.max = String(duration());
  el.scrub.value = String(t);
  el.tNow.textContent = fmt(t);
  el.tEnd.textContent = fmt(duration());
}

// ---------- sources ----------
function stopStream() {
  state.stream?.getTracks().forEach((track) => track.stop());
  state.stream = null;
  el.video.pause();
  el.video.removeAttribute("src");
  el.video.srcObject = null;
}

function useSource(kind, label, mirror) {
  state.source = kind;
  state.mirror = mirror;
  el.flipX.checked = kind === "camera";
  el.sourceName.textContent = label;
  state.smoothed = null;
  state.live = null;
}

async function startCamera() {
  if (!navigator.mediaDevices?.getUserMedia) {
    setStatus("Camera not supported in this browser.", true);
    return;
  }
  try {
    stopStream();
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    });
    state.stream = stream;
    el.video.srcObject = stream;
    await el.video.play();
    useSource("camera", "LIVE CAMERA", true);
    el.camHint.textContent = "Tap the pen cap to lock its color.";
    setStatus("Camera on. Tap pen cap, then Record.");
  } catch (err) {
    setStatus(`Camera blocked: ${err.message}`, true);
  }
}

async function loadFile(file) {
  if (!file) return;
  if (!file.type.startsWith("video/")) {
    setStatus("Choose a video file.", true);
    return;
  }
  stopStream();
  el.video.src = URL.createObjectURL(file);
  el.video.loop = false;
  useSource("file", file.name.slice(0, 24).toUpperCase(), false);
  el.camHint.textContent = "Pause, tap the pen cap, then Record + play.";
  try {
    await el.video.play();
  } catch {
    setStatus("Press Record to start playback.");
  }
}

function startDemo() {
  stopStream();
  useSource("demo", "MOUSE DEMO", false);
  el.camHint.textContent = "Draw here with mouse or finger.";
  setStatus("Demo: press Record, then write in the left panel.");
}

// ---------- recording ----------
function toggleRecord() {
  if (!state.source) {
    setStatus("Pick a source first.", true);
    return;
  }
  state.recording = !state.recording;
  el.recBtn.classList.toggle("on", state.recording);
  el.recBtn.textContent = state.recording ? "■ Stop" : "● Record";
  if (state.recording) {
    state.points = [];
    state.recStart = performance.now();
    state.lostLastFrame = true;
    el.guessText.textContent = "—";
    el.guessAlt.textContent = "";
    if (state.source === "file") el.video.play().catch(() => {});
    setStatus("Recording…");
  } else {
    setStatus(`Captured ${state.points.length} points. Replay or Guess.`);
  }
}

function addPoint(p, gap) {
  if (!state.recording) return;
  const t = (performance.now() - state.recStart) / 1000;
  state.points.push({ x: p.x, y: p.y, t, gap });
  setTimeline(t);
}

function clearAll() {
  state.points = [];
  setTimeline(0);
  el.guessText.textContent = "—";
  el.guessAlt.textContent = "";
  setStatus("Cleared.");
}

// ---------- tracking ----------
function trackFrame() {
  const v = el.video;
  if (state.source === "demo" || v.readyState < 2 || !v.videoWidth) return;
  procCtx.drawImage(v, 0, 0, PROC_W, PROC_H);
  const { data } = procCtx.getImageData(0, 0, PROC_W, PROC_H);
  const hit = findMarker(data, PROC_W, PROC_H, state.target, Number(el.tol.value), MIN_PIXELS);
  if (!hit) {
    state.live = null;
    state.lostLastFrame = true;
    return;
  }
  const alpha = 1 - Number(el.smoothing.value) / 11;
  state.smoothed = state.lostLastFrame ? { ...hit } : smooth(state.smoothed, hit, alpha);
  state.live = state.smoothed;
  addPoint(state.smoothed, state.lostLastFrame);
  state.lostLastFrame = false;
}

function pickColor(nx, ny) {
  const x = Math.min(PROC_W - 2, Math.max(1, Math.round(nx * PROC_W)));
  const y = Math.min(PROC_H - 2, Math.max(1, Math.round(ny * PROC_H)));
  const { data } = procCtx.getImageData(x - 1, y - 1, 3, 3);
  let r = 0;
  let g = 0;
  let b = 0;
  for (let i = 0; i < data.length; i += 4) {
    r += data[i];
    g += data[i + 1];
    b += data[i + 2];
  }
  r /= 9;
  g /= 9;
  b /= 9;
  const hsv = rgbToHsv(r, g, b);
  if (hsv.s < 0.3) {
    setStatus("Color too gray. Tap a colored part (cap/clip).", true);
    return;
  }
  state.target = hsv;
  el.swatch.style.background = `rgb(${r | 0}, ${g | 0}, ${b | 0})`;
  setStatus(`Tracking hue ${Math.round(hsv.h)}°.`);
}

// ---------- pointer input on camera panel ----------
function eventToRaw(e) {
  const rect = el.overlay.getBoundingClientRect();
  const dx = (e.clientX - rect.left) / rect.width;
  const dy = (e.clientY - rect.top) / rect.height;
  return { x: state.mirror ? 1 - dx : dx, y: dy };
}

let drawing = false;
el.overlay.addEventListener("pointerdown", (e) => {
  const p = eventToRaw(e);
  if (state.source === "demo") {
    drawing = true;
    el.overlay.setPointerCapture(e.pointerId);
    state.live = p;
    addPoint(p, true);
  } else if (state.source) {
    pickColor(p.x, p.y);
  }
});
el.overlay.addEventListener("pointermove", (e) => {
  if (!drawing) return;
  state.live = eventToRaw(e);
  addPoint(state.live, false);
});
const endDraw = () => {
  drawing = false;
};
el.overlay.addEventListener("pointerup", endDraw);
el.overlay.addEventListener("pointercancel", endDraw);

// ---------- rendering ----------
function drawCamera() {
  const { ctx, w, h } = fitCanvas(el.overlay);
  ctx.fillStyle = state.source === "demo" ? "#1a2238" : "#000";
  ctx.fillRect(0, 0, w, h);
  const v = el.video;
  if (state.source !== "demo" && v.readyState >= 2) {
    ctx.save();
    if (state.mirror) {
      ctx.translate(w, 0);
      ctx.scale(-1, 1);
    }
    ctx.drawImage(v, 0, 0, w, h);
    ctx.restore();
  }
  if (state.source === "demo") drawDemoInk(ctx, w, h);
  if (state.live) drawCrosshair(ctx, w, h, state.live);
}

function drawDemoInk(ctx, w, h) {
  ctx.strokeStyle = "rgba(94, 200, 192, 0.6)";
  ctx.lineWidth = 3;
  for (const s of toStrokes(state.points)) {
    ctx.beginPath();
    s.forEach((p, i) => (i ? ctx.lineTo(p.x * w, p.y * h) : ctx.moveTo(p.x * w, p.y * h)));
    ctx.stroke();
  }
}

function drawCrosshair(ctx, w, h, p) {
  const x = (state.mirror ? 1 - p.x : p.x) * w;
  const y = p.y * h;
  const r = Math.max(10, w * 0.04);
  ctx.strokeStyle = "#3d7bff";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.moveTo(x - r * 1.5, y);
  ctx.lineTo(x + r * 1.5, y);
  ctx.moveTo(x, y - r * 1.5);
  ctx.lineTo(x, y + r * 1.5);
  ctx.stroke();
  ctx.fillStyle = "#3d7bff";
  ctx.beginPath();
  ctx.arc(x, y, r * 0.3, 0, Math.PI * 2);
  ctx.fill();
}

function strokePath(ctx, pts, style) {
  for (const s of toStrokes(pts)) {
    ctx.beginPath();
    s.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
    ctx.strokeStyle = style;
    ctx.stroke();
  }
}

function drawTrace(time) {
  const { ctx, w, h, dpr } = fitCanvas(el.trace);
  ctx.clearRect(0, 0, w, h);
  const all = state.points;
  if (!all.length) return;
  const shown = pointsUntil(all, time).filter((p) => p.t >= time - TRACE_WINDOW_S);
  if (!shown.length) return;
  const fitted = fitPoints(shown, bounds(all), w, h, 30 * dpr, el.flipX.checked, el.flipY.checked);
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (let i = 1; i < fitted.length; i += 1) {
    if (fitted[i].gap) continue;
    const age = (time - fitted[i].t) / TRACE_WINDOW_S;
    ctx.strokeStyle = `rgba(42, 79, 168, ${Math.max(0.08, 1 - age)})`;
    ctx.lineWidth = 2.4 * dpr;
    ctx.beginPath();
    ctx.moveTo(fitted[i - 1].x, fitted[i - 1].y);
    ctx.lineTo(fitted[i].x, fitted[i].y);
    ctx.stroke();
  }
  const last = fitted[fitted.length - 1];
  ctx.strokeStyle = "#1d2433";
  ctx.lineWidth = 2 * dpr;
  ctx.beginPath();
  ctx.arc(last.x, last.y, 6 * dpr, 0, Math.PI * 2);
  ctx.stroke();
}

function drawWriting(time) {
  const { ctx, w, h, dpr } = fitCanvas(el.writing);
  ctx.clearRect(0, 0, w, h);
  const pts = pointsUntil(state.points, time);
  if (!pts.length) return;
  const fitted = fitPoints(pts, bounds(state.points), w, h, 14 * dpr, el.flipX.checked, el.flipY.checked);
  ctx.lineWidth = 2.2 * dpr;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  strokePath(ctx, fitted, "#d9f2ff");
}

function countFps(now) {
  state.frames += 1;
  if (now - state.fpsAt >= 1000) {
    el.fps.textContent = String(state.frames);
    state.frames = 0;
    state.fpsAt = now;
  }
}

let lastTick = performance.now();
function loop(now) {
  const dt = (now - lastTick) / 1000;
  lastTick = now;
  trackFrame();
  if (state.playing) {
    const t = Math.min(state.viewTime + dt, duration());
    setTimeline(t);
    if (t >= duration()) stopPlay();
  }
  drawCamera();
  drawTrace(state.viewTime);
  drawWriting(state.viewTime);
  countFps(now);
  requestAnimationFrame(loop);
}

// ---------- replay ----------
function stopPlay() {
  state.playing = false;
  el.playBtn.textContent = "▶";
}

function togglePlay() {
  if (state.recording || !state.points.length) return;
  if (state.playing) {
    stopPlay();
    return;
  }
  if (state.viewTime >= duration()) setTimeline(0);
  state.playing = true;
  el.playBtn.textContent = "❚❚";
}

// ---------- guessing ----------
let sampler = null;

function renderCanvasForModel() {
  const c = document.createElement("canvas");
  c.width = 1200;
  c.height = 320;
  const ctx = c.getContext("2d");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, c.width, c.height);
  const fitted = fitPoints(state.points, bounds(state.points), c.width, c.height, 24, el.flipX.checked, el.flipY.checked);
  ctx.lineWidth = 5;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  strokePath(ctx, fitted, "#000");
  return c;
}

const renderForModel = () => renderCanvasForModel().toDataURL("image/png").split(",")[1];
const renderBlobForModel = () => new Promise((resolve) => renderCanvasForModel().toBlob(resolve, "image/png"));

function askClaude() {
  if (sampler) return renderBlobForModel().then((blob) => guessWithSampler(sampler, blob));
  return guessWriting(el.apiKey.value.trim(), renderForModel());
}

async function runGuess() {
  if (!sampler && !el.apiKey.value.trim()) {
    setStatus("Enter an Anthropic API key first.", true);
    return;
  }
  if (state.points.length < 10) {
    setStatus("Record some writing first.", true);
    return;
  }
  el.guessBtn.disabled = true;
  el.guessText.textContent = "…";
  setStatus("Asking Claude…");
  try {
    const result = await askClaude();
    el.guessText.textContent = result.guess || "(no guess)";
    const conf = result.confidence == null ? "" : ` · confidence ${Math.round(result.confidence * 100)}%`;
    el.guessAlt.textContent = result.alternatives.length ? `Also: ${result.alternatives.join(" / ")}${conf}` : conf;
    setStatus("Done.");
  } catch (err) {
    el.guessText.textContent = "—";
    setStatus(`Guess failed: ${err.message}`, true);
  } finally {
    el.guessBtn.disabled = false;
  }
}

// ---------- wiring ----------
el.camBtn.addEventListener("click", startCamera);
el.fileInput.addEventListener("change", (e) => loadFile(e.target.files?.[0]));
el.recordInput.addEventListener("change", (e) => loadFile(e.target.files?.[0]));
el.demoBtn.addEventListener("click", startDemo);
el.recBtn.addEventListener("click", toggleRecord);
el.clearBtn.addEventListener("click", clearAll);
el.guessBtn.addEventListener("click", runGuess);
el.playBtn.addEventListener("click", togglePlay);
el.scrub.addEventListener("input", () => {
  stopPlay();
  setTimeline(Number(el.scrub.value));
});
el.video.addEventListener("ended", () => {
  if (state.recording) toggleRecord();
});

el.apiKey.value = localStorage.getItem(KEY_STORE) || "";
el.rememberKey.checked = Boolean(el.apiKey.value);
const saveKey = () => {
  if (el.rememberKey.checked && el.apiKey.value.trim()) localStorage.setItem(KEY_STORE, el.apiKey.value.trim());
  else localStorage.removeItem(KEY_STORE);
};
el.apiKey.addEventListener("change", saveKey);
el.rememberKey.addEventListener("change", saveKey);

getSampler().then((s) => {
  if (!s) return;
  sampler = s;
  el.keyRow.hidden = true;
  el.camBtn.hidden = true; // artifact frames refuse getUserMedia; "Film video" uses the phone camera app
});

setTimeline(0);
requestAnimationFrame(loop);
