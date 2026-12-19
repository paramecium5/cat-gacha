// The context is created on the first user gesture (`unlock`), never before, so the browser
// never blocks or warns.
let ctx = null;
let master = null;
let hall = null;
let bus = null;
let noiseBuffer = null;
let muted = false;

const VOLUME = 0.6;
const ROOT_HZ = 55;
const hz = (semitones) => ROOT_HZ * 2 ** (semitones / 12);

export function setMuted(value) {
  muted = value;
  if (master) master.gain.setTargetAtTime(muted ? 0 : VOLUME, ctx.currentTime, 0.02);
}

function impulse(seconds, decay) {
  const length = Math.round(ctx.sampleRate * seconds);
  const buffer = ctx.createBuffer(2, length, ctx.sampleRate);
  for (let channel = 0; channel < 2; channel++) {
    const data = buffer.getChannelData(channel);
    for (let i = 0; i < length; i++) data[i] = (Math.random() * 2 - 1) * (1 - i / length) ** decay;
  }
  return buffer;
}

export function unlock() {
  if (ctx) {
    if (ctx.state === 'suspended') ctx.resume();
    return;
  }
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) return;
  ctx = new AudioContextClass();
  const limiter = ctx.createDynamicsCompressor();
  limiter.threshold.value = -12;
  limiter.ratio.value = 6;
  limiter.connect(ctx.destination);
  master = ctx.createGain();
  master.gain.value = muted ? 0 : VOLUME;
  master.connect(limiter);
  const reverb = ctx.createConvolver();
  reverb.buffer = impulse(4.5, 3);
  hall = ctx.createGain();
  hall.gain.value = 0.55;
  hall.connect(reverb).connect(master);
  noiseBuffer = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate);
  const data = noiseBuffer.getChannelData(0);
  for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
  freshBus();
}

function freshBus() {
  bus = ctx.createGain();
  bus.connect(master);
  bus.connect(hall);
}

export function cut() {
  if (!ctx) return;
  const old = bus;
  old.gain.setTargetAtTime(0, ctx.currentTime, 0.08);
  setTimeout(() => old.disconnect(), 800);
  freshBus();
}

const ready = () => ctx && !muted;

function envelope(at, dur, gain, attack, release = dur - attack) {
  const t = ctx.currentTime + at;
  const env = ctx.createGain();
  env.gain.setValueAtTime(0.0001, t);
  env.gain.exponentialRampToValueAtTime(gain, t + attack);
  env.gain.setValueAtTime(gain, t + Math.max(attack, dur - release));
  env.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  return { env, t };
}

function tone(freq, at, dur, { type = 'sine', gain = 0.2, attack = 0.01, release, glide, detune = 0, out = bus } = {}) {
  const { env, t } = envelope(at, dur, gain, attack, release);
  const osc = ctx.createOscillator();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, t);
  osc.detune.value = detune;
  if (glide) osc.frequency.exponentialRampToValueAtTime(glide, t + dur);
  osc.connect(env).connect(out);
  osc.start(t);
  osc.stop(t + dur + 0.05);
}

function noise(at, dur, { gain = 0.2, type = 'lowpass', freq = 800, q = 0.7, sweep, attack = 0.005, release, out = bus } = {}) {
  const { env, t } = envelope(at, dur, gain, attack, release);
  const src = ctx.createBufferSource();
  src.buffer = noiseBuffer;
  src.loop = true;
  const filter = ctx.createBiquadFilter();
  filter.type = type;
  filter.frequency.setValueAtTime(freq, t);
  filter.Q.value = q;
  if (sweep) filter.frequency.exponentialRampToValueAtTime(sweep, t + dur);
  src.connect(filter).connect(env).connect(out);
  src.start(t, Math.random());
  src.stop(t + dur + 0.05);
}

// A low swell: detuned saws under a lowpass that opens as it grows.
function drone(at, dur, { note = 0, gain = 0.12, open = 600, attack = dur * 0.8, release = 0.3 } = {}) {
  const { env, t } = envelope(at, dur, gain, attack, release);
  const filter = ctx.createBiquadFilter();
  filter.type = 'lowpass';
  filter.Q.value = 2;
  filter.frequency.setValueAtTime(120, t);
  filter.frequency.exponentialRampToValueAtTime(open, t + attack);
  filter.connect(env).connect(bus);
  for (const [ratio, cents] of [[1, -9], [1, 7], [0.5, 0], [1.5, 4]]) {
    const osc = ctx.createOscillator();
    osc.type = 'sawtooth';
    osc.frequency.value = hz(note) * ratio;
    osc.detune.value = cents;
    osc.connect(filter);
    osc.start(t);
    osc.stop(t + dur + 0.05);
  }
}

function impact(at, gain = 0.6) {
  tone(90, at, 1.6, { gain, glide: 28, attack: 0.004 });
  tone(45, at, 2.2, { gain: gain * 0.7, glide: 24, attack: 0.01 });
  noise(at, 1.2, { gain: gain * 0.6, freq: 500, sweep: 60, attack: 0.003 });
}

// Detuned saws pushed through vowel formants read as distant voices.
const VOWELS = { a: [730, 1090, 2440], o: [570, 840, 2410] };
function choir(notes, at, dur, { gain = 0.05, vowel = 'a', attack = dur * 0.4, release = dur * 0.5 } = {}) {
  const { env, t } = envelope(at, dur, gain, attack, release);
  const voices = ctx.createGain();
  for (const [i, f] of VOWELS[vowel].entries()) {
    const band = ctx.createBiquadFilter();
    band.type = 'bandpass';
    band.frequency.value = f;
    band.Q.value = 9;
    const level = ctx.createGain();
    level.gain.value = [1, 0.6, 0.25][i] * 6;
    voices.connect(band).connect(level).connect(env);
  }
  env.connect(bus);
  for (const note of notes) {
    for (const cents of [-11, 0, 12]) {
      const osc = ctx.createOscillator();
      osc.type = 'sawtooth';
      osc.frequency.value = hz(note);
      osc.detune.value = cents;
      osc.connect(voices);
      osc.start(t);
      osc.stop(t + dur + 0.05);
    }
  }
}

function shimmer(at, { gain = 0.05, count = 14, span = 1.2, high = 48 } = {}) {
  noise(at, span + 0.6, { gain: gain * 0.8, type: 'highpass', freq: 6000, attack: span * 0.5 });
  for (let i = 0; i < count; i++) {
    const note = high + [0, 4, 7, 11, 12, 14, 16, 19][i % 8];
    tone(hz(note), at + (i / count) * span, 1.4, { gain, attack: 0.02, detune: Math.random() * 14 - 7 });
  }
}

function toll(at, note = 12, gain = 0.25) {
  for (const [ratio, g, d] of [[1, 1, 4], [2.01, 0.5, 2.6], [2.76, 0.35, 2], [5.4, 0.12, 1]]) {
    tone(hz(note) * ratio, at, d, { gain: gain * g, attack: 0.004 });
  }
}

// One chord per tell, from a hollow fifth for N to a wide major ninth for UR.
const TELL_CHORD = {
  N: [12, 19],
  R: [12, 15, 19],
  SR: [12, 15, 19, 24],
  SSR: [12, 16, 19, 24, 28],
  UR: [12, 19, 24, 28, 31, 38],
};

export const sfx = {
  tick() {
    if (ready()) tone(1800, 0, 0.05, { gain: 0.04, out: master });
  },
  summon(seconds, runeAt) {
    if (!ready()) return;
    const hush = seconds * 0.86;
    drone(0, hush, { note: 0, gain: 0.1, open: 900 });
    noise(0, hush, { gain: 0.08, type: 'bandpass', freq: 180, sweep: 1400, q: 1.2, attack: hush * 0.9, release: 0.2 });
    runeAt.forEach((share, k) => tone(hz(24 + [0, 3, 7, 10, 12, 15, 19, 22, 24][k]), seconds * share, 1.6, { gain: 0.035, attack: 0.03 }));
  },
  omen(best) {
    if (!ready()) return;
    const big = best === 'SSR' || best === 'UR';
    impact(0, { N: 0.3, R: 0.38, SR: 0.48, SSR: 0.6, UR: 0.7 }[best]);
    choir(TELL_CHORD[best], 0.05, 2.8, { gain: big ? 0.06 : 0.045, vowel: big ? 'a' : 'o', attack: 0.5 });
    if (best !== 'N' && best !== 'R') shimmer(0.25, { gain: big ? 0.05 : 0.03, count: big ? 18 : 10 });
    if (best === 'UR') shimmer(1.4, { gain: 0.05, count: 22, span: 1.4, high: 55 });
  },
  jackpot(rarity, seconds, beats) {
    if (!ready()) return;
    if (rarity === 'SSR') {
      const strike = seconds * beats.strike;
      tone(hz(0), 0, strike, { gain: 0.06, attack: strike * 0.9, release: 0.05 });
      impact(strike, 0.8);
      toll(strike + 0.05, 7, 0.22);
      choir([7, 14, 19, 23, 26], strike + 0.1, seconds * 0.9, { gain: 0.07, attack: 0.6 });
      shimmer(seconds * beats.tease, { gain: 0.045, count: 16 });
      return;
    }
    const wake = seconds * beats.wake;
    const burst = seconds * beats.burst;
    for (let t = wake; t < burst - 0.4; t += 0.9) {
      tone(hz(0), t, 0.5, { gain: 0.4, glide: hz(-5), attack: 0.02 });
      tone(hz(0), t + 0.22, 0.45, { gain: 0.28, glide: hz(-5), attack: 0.02 });
    }
    drone(wake, burst - wake, { note: 0, gain: 0.12, open: 400, attack: burst - wake - 0.3, release: 0.15 });
    impact(burst, 0.9);
    impact(burst + 0.06, 0.6);
    toll(burst + 0.1, 0, 0.28);
    choir([0, 7, 12, 16, 19, 26], burst + 0.15, seconds * 0.7, { gain: 0.08, attack: 0.4 });
    choir([24, 31, 36], burst + 0.6, seconds * 0.6, { gain: 0.035, attack: 0.8 });
    shimmer(burst + 0.1, { gain: 0.06, count: 26, span: 1.8, high: 55 });
    shimmer(seconds * beats.tease, { gain: 0.05, count: 18 });
  },
  reveal(rarity) {
    if (!ready()) return;
    noise(0, 0.5, { gain: 0.18, freq: 1200, sweep: 200 });
    if (rarity === 'N') tone(hz(12), 0.02, 0.9, { gain: 0.12, type: 'triangle' });
    if (rarity === 'R') toll(0.02, 19, 0.09);
    if (rarity === 'SR') {
      toll(0.02, 22, 0.1);
      choir([15, 19, 22], 0.05, 1.4, { gain: 0.035, vowel: 'o', attack: 0.2 });
      shimmer(0.05, { gain: 0.025, count: 8, span: 0.6 });
    }
    if (rarity === 'SSR' || rarity === 'UR') {
      impact(0, 0.5);
      choir(rarity === 'UR' ? [12, 19, 24, 28, 31] : [12, 16, 19, 24], 0.05, 3, { gain: 0.06, attack: 0.3 });
      shimmer(0.1, { gain: 0.045, count: rarity === 'UR' ? 22 : 14 });
    }
  },
  epithet(at) {
    if (ready()) toll(at, 0, 0.2);
  },
  results() {
    if (ready()) choir([12, 16, 19], 0, 2.4, { gain: 0.035, vowel: 'o', attack: 0.5 });
  },
};
