// Keyboard, mouse, gamepad and touch input merged into one match input.
// Screen "up" is game -y because the TV camera looks across the pitch.

import { emptyInput } from './match.js';

const KEYS = {
  up: ['KeyW', 'ArrowUp'],
  down: ['KeyS', 'ArrowDown'],
  left: ['KeyA', 'ArrowLeft'],
  right: ['KeyD', 'ArrowRight'],
  sprint: ['ShiftLeft', 'ShiftRight'],
  shoot: ['Space', 'KeyJ'],
  pass: ['KeyK', 'KeyE'],
  lob: ['KeyL', 'KeyR'],
  tackle: ['KeyI', 'KeyF'],
  switchPlayer: ['KeyQ'],
};

export function createInput(root) {
  const down = new Set();
  const pressed = new Set();
  const touch = { move: [0, 0], shoot: false, pass: false, lob: false, tackle: false, switchPlayer: false };
  let mouseShoot = false;
  let mousePass = false;
  let prevShoot = false;
  let prevPad = {};

  const onKey = (e, isDown) => {
    const tracked = Object.values(KEYS).some((list) => list.includes(e.code));
    if (!tracked) return;
    e.preventDefault();
    if (isDown && !down.has(e.code)) pressed.add(e.code);
    if (isDown) down.add(e.code);
    else down.delete(e.code);
  };
  window.addEventListener('keydown', (e) => onKey(e, true));
  window.addEventListener('keyup', (e) => onKey(e, false));
  window.addEventListener('blur', () => down.clear());
  root.addEventListener('mousedown', (e) => {
    if (e.button === 0) mouseShoot = true;
    if (e.button === 2) mousePass = true;
  });
  window.addEventListener('mouseup', (e) => {
    if (e.button === 0) mouseShoot = false;
  });
  root.addEventListener('contextmenu', (e) => e.preventDefault());

  const any = (name) => KEYS[name].some((k) => down.has(k));
  const tapped = (name) => KEYS[name].some((k) => pressed.has(k));

  function readPad() {
    const pads = navigator.getGamepads ? navigator.getGamepads() : [];
    const pad = [...pads].find((p) => p && p.connected);
    if (!pad) return null;
    const btn = (i) => !!pad.buttons[i]?.pressed;
    const cur = { a: btn(0), b: btn(1), x: btn(2), y: btn(3), lb: btn(4) };
    const edge = (k) => cur[k] && !prevPad[k];
    const out = {
      move: [Math.abs(pad.axes[0]) > 0.15 ? pad.axes[0] : 0, Math.abs(pad.axes[1]) > 0.15 ? pad.axes[1] : 0],
      sprint: btn(7) || btn(5),
      shoot: cur.b,
      pass: edge('a'),
      lob: edge('y'),
      tackle: edge('x'),
      switchPlayer: edge('lb'),
    };
    prevPad = cur;
    return out;
  }

  /** Read and clear one frame of input. */
  function poll() {
    const inp = emptyInput();
    let mx = (any('right') ? 1 : 0) - (any('left') ? 1 : 0);
    let my = (any('down') ? 1 : 0) - (any('up') ? 1 : 0);
    mx += touch.move[0];
    my += touch.move[1];
    const pad = readPad();
    if (pad) {
      mx += pad.move[0];
      my += pad.move[1];
    }
    const l = Math.hypot(mx, my);
    inp.move = l > 1 ? [mx / l, my / l] : [mx, my];
    const touchFull = Math.hypot(touch.move[0], touch.move[1]) > 0.92;
    inp.sprint = any('sprint') || touchFull || !!pad?.sprint;
    const shootNow = any('shoot') || mouseShoot || touch.shoot || !!pad?.shoot;
    inp.shootHeld = shootNow;
    inp.shootReleased = prevShoot && !shootNow;
    prevShoot = shootNow;
    inp.pass = tapped('pass') || mousePass || touch.pass || !!pad?.pass;
    inp.lob = tapped('lob') || touch.lob || !!pad?.lob;
    inp.tackle = tapped('tackle') || touch.tackle || !!pad?.tackle;
    inp.switchPlayer = tapped('switchPlayer') || touch.switchPlayer || !!pad?.switchPlayer;
    pressed.clear();
    mousePass = false;
    touch.pass = false;
    touch.lob = false;
    touch.tackle = false;
    touch.switchPlayer = false;
    return inp;
  }

  return { poll, touch };
}

/** On-screen joystick and buttons for phones and tablets. */
export function bindTouchControls(touch, els) {
  const { stick, knob, buttons } = els;
  let stickId = null;
  let origin = [0, 0];
  const R = 55;
  const setKnob = (dx, dy) => {
    knob.style.transform = `translate(${dx}px, ${dy}px)`;
  };
  stick.addEventListener('pointerdown', (e) => {
    stickId = e.pointerId;
    stick.setPointerCapture(e.pointerId);
    const r = stick.getBoundingClientRect();
    origin = [r.left + r.width / 2, r.top + r.height / 2];
  });
  stick.addEventListener('pointermove', (e) => {
    if (e.pointerId !== stickId) return;
    let dx = e.clientX - origin[0];
    let dy = e.clientY - origin[1];
    const l = Math.hypot(dx, dy);
    if (l > R) {
      dx = (dx / l) * R;
      dy = (dy / l) * R;
    }
    setKnob(dx, dy);
    touch.move = [dx / R, dy / R];
  });
  const release = (e) => {
    if (e.pointerId !== stickId) return;
    stickId = null;
    setKnob(0, 0);
    touch.move = [0, 0];
  };
  stick.addEventListener('pointerup', release);
  stick.addEventListener('pointercancel', release);
  for (const [name, el] of Object.entries(buttons)) {
    el.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      el.classList.add('down');
      touch[name] = true;
    });
    const up = () => {
      el.classList.remove('down');
      if (name === 'shoot') touch.shoot = false;
    };
    el.addEventListener('pointerup', up);
    el.addEventListener('pointercancel', up);
    el.addEventListener('pointerleave', up);
  }
}
