// Synthesised sound: crowd bed, kicks, whistle, net, post, goal roar.
// No audio files, so the game stays small. Starts on the first user gesture.

export function createAudio() {
  let ctx = null;
  let master = null;
  let crowdGain = null;
  let muted = false;

  function noiseBuffer(seconds) {
    const len = Math.floor(ctx.sampleRate * seconds);
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const d = buf.getChannelData(0);
    let last = 0;
    for (let i = 0; i < len; i++) {
      // brown-ish noise
      last = (last + 0.02 * (Math.random() * 2 - 1)) / 1.02;
      d[i] = last * 3.5;
    }
    return buf;
  }

  function start() {
    if (ctx) {
      if (ctx.state === 'suspended') ctx.resume();
      return;
    }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    ctx = new AC();
    master = ctx.createGain();
    master.gain.value = muted ? 0 : 0.8;
    master.connect(ctx.destination);
    const src = ctx.createBufferSource();
    src.buffer = noiseBuffer(4);
    src.loop = true;
    const bp = ctx.createBiquadFilter();
    bp.type = 'bandpass';
    bp.frequency.value = 700;
    bp.Q.value = 0.6;
    crowdGain = ctx.createGain();
    crowdGain.gain.value = 0.12;
    src.connect(bp).connect(crowdGain).connect(master);
    src.start();
  }

  function env(node, peak, attack, decay) {
    const t = ctx.currentTime;
    node.gain.setValueAtTime(0.0001, t);
    node.gain.exponentialRampToValueAtTime(peak, t + attack);
    node.gain.exponentialRampToValueAtTime(0.0001, t + attack + decay);
  }

  function kick(strength) {
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.type = 'sine';
    const t = ctx.currentTime;
    o.frequency.setValueAtTime(180, t);
    o.frequency.exponentialRampToValueAtTime(55, t + 0.12);
    env(g, 0.35 + strength * 0.5, 0.004, 0.16);
    o.connect(g).connect(master);
    o.start();
    o.stop(t + 0.25);
  }

  function tone(freq, type, peak, decay) {
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.type = type;
    o.frequency.value = freq;
    env(g, peak, 0.005, decay);
    o.connect(g).connect(master);
    o.start();
    o.stop(ctx.currentTime + decay + 0.05);
  }

  function whistle(long) {
    const t = ctx.currentTime;
    const dur = long ? 0.9 : 0.35;
    const o = ctx.createOscillator();
    const lfo = ctx.createOscillator();
    const lg = ctx.createGain();
    const g = ctx.createGain();
    o.type = 'square';
    o.frequency.value = 2600;
    lfo.frequency.value = 28;
    lg.gain.value = 120;
    lfo.connect(lg).connect(o.frequency);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.08, t + 0.02);
    g.gain.setValueAtTime(0.08, t + dur - 0.05);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g).connect(master);
    o.start();
    lfo.start();
    o.stop(t + dur + 0.05);
    lfo.stop(t + dur + 0.05);
  }

  function roar(level, seconds) {
    const t = ctx.currentTime;
    crowdGain.gain.cancelScheduledValues(t);
    crowdGain.gain.setValueAtTime(crowdGain.gain.value, t);
    crowdGain.gain.linearRampToValueAtTime(level, t + 0.25);
    crowdGain.gain.linearRampToValueAtTime(0.12, t + seconds);
  }

  function play(ev) {
    if (!ctx || muted) return;
    switch (ev.type) {
      case 'kick':
        kick(Math.min(1, ev.speed / 26));
        break;
      case 'dribble':
      case 'trap':
        kick(0.05);
        break;
      case 'post':
        tone(1250, 'triangle', 0.3, 0.6);
        tone(1870, 'sine', 0.15, 0.4);
        break;
      case 'board':
        tone(120, 'square', 0.12, 0.08);
        break;
      case 'net':
        tone(300, 'sawtooth', 0.04, 0.15);
        break;
      case 'whistle':
        whistle(ev.kind === 'end');
        if (ev.kind === 'end') roar(0.5, 4);
        break;
      case 'goal':
        roar(0.9, 4.5);
        whistle(false);
        break;
      case 'save':
        roar(0.35, 1.5);
        break;
      default:
        break;
    }
  }

  function setMuted(m) {
    muted = m;
    if (master) master.gain.value = m ? 0 : 0.8;
  }

  return { start, play, setMuted, isMuted: () => muted };
}
