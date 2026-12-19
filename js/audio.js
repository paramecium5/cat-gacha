// Every sound is synthesized with the Web Audio API. The context is created on the first
// user gesture (`unlock`), never before, so the browser never blocks or warns.
let ctx = null;
let master = null;
let bus = null; // sequence sounds go here so a skip can silence them at once
let noiseBuffer = null;
let muted = false;

const VOLUME = 0.55;

export function setMuted(value) {
  muted = value;
  if (master) master.gain.setTargetAtTime(muted ? 0 : VOLUME, ctx.currentTime, 0.02);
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
  limiter.threshold.value = -10;
  limiter.ratio.value = 8;
  limiter.connect(ctx.destination);
  master = ctx.createGain();
  master.gain.value = muted ? 0 : VOLUME;
  master.connect(limiter);
  noiseBuffer = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate);
  const data = noiseBuffer.getChannelData(0);
  for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
  freshBus();
}

function freshBus() {
  bus = ctx.createGain();
  bus.connect(master);
}

// Silences everything the running sequence scheduled.
export function cut() {
  if (!ctx) return;
  const old = bus;
  old.gain.setTargetAtTime(0, ctx.currentTime, 0.03);
  setTimeout(() => old.disconnect(), 400);
  freshBus();
}

const ready = () => ctx && !muted;

function tone(freq, at, dur, { type = 'sine', gain = 0.3, attack = 0.005, glide, detune = 0, out = bus } = {}) {
  const t = ctx.currentTime + at;
  const osc = ctx.createOscillator();
  const env = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, t);
  osc.detune.value = detune;
  if (glide) osc.frequency.exponentialRampToValueAtTime(glide, t + dur);
  env.gain.setValueAtTime(0.0001, t);
  env.gain.exponentialRampToValueAtTime(gain, t + attack);
  env.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  osc.connect(env).connect(out);
  osc.start(t);
  osc.stop(t + dur + 0.05);
}

function noise(at, dur, { gain = 0.3, type = 'bandpass', freq = 1500, q = 1, sweep, attack = 0.002, out = bus } = {}) {
  const t = ctx.currentTime + at;
  const src = ctx.createBufferSource();
  src.buffer = noiseBuffer;
  src.loop = true;
  const filter = ctx.createBiquadFilter();
  filter.type = type;
  filter.frequency.setValueAtTime(freq, t);
  filter.Q.value = q;
  if (sweep) filter.frequency.exponentialRampToValueAtTime(sweep, t + dur);
  const env = ctx.createGain();
  env.gain.setValueAtTime(0.0001, t);
  env.gain.exponentialRampToValueAtTime(gain, t + attack);
  env.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  src.connect(filter).connect(env).connect(out);
  src.start(t, Math.random() * 0.5);
  src.stop(t + dur + 0.05);
}

const NOTE = (semitones) => 523.25 * 2 ** (semitones / 12); // C5 = 0

function bell(freq, at, dur = 1.2, gain = 0.25) {
  tone(freq, at, dur, { gain });
  tone(freq * 2.76, at, dur * 0.5, { gain: gain * 0.35 });
  tone(freq * 5.4, at, dur * 0.25, { gain: gain * 0.15 });
}

function gong(at, gain = 0.5) {
  for (const [ratio, g, d] of [[1, 1, 3.2], [1.48, 0.6, 2.6], [2.03, 0.45, 2.2], [2.94, 0.3, 1.6], [4.1, 0.2, 1.1]]) {
    tone(98 * ratio, at, d, { gain: gain * g, attack: 0.01, detune: Math.random() * 12 });
  }
  noise(at, 0.4, { gain: gain * 0.5, type: 'lowpass', freq: 900 });
}

function firecrackers(at, span, count) {
  for (let i = 0; i < count; i++) {
    const t = at + Math.random() * span;
    noise(t, 0.05 + Math.random() * 0.06, { gain: 0.35 + Math.random() * 0.3, type: 'highpass', freq: 600 + Math.random() * 2500 });
  }
}

function arpeggio(steps, at, gap, { type = 'triangle', gain = 0.18, dur = 0.5 } = {}) {
  steps.forEach((s, i) => tone(NOTE(s), at + i * gap, dur, { type, gain }));
}

export const sfx = {
  tick() {
    if (ready()) tone(1400, 0, 0.04, { type: 'square', gain: 0.05, out: master });
  },
  summon(seconds) {
    if (!ready()) return;
    // Fortune sticks rattling in the tube, faster and louder as it goes on.
    for (let t = 0; t < seconds; ) {
      const p = t / seconds;
      noise(t, 0.035, { gain: 0.15 + p * 0.3, freq: 1800 + Math.random() * 1600, q: 6 });
      tone(90 + p * 40, t, 0.12, { gain: 0.08 + p * 0.25, glide: 50 });
      t += 0.12 - p * 0.075;
    }
    noise(0, seconds, { gain: 0.12, type: 'bandpass', freq: 300, sweep: 3000, q: 2, attack: seconds * 0.9 });
  },
  omen(best) {
    if (!ready()) return;
    noise(0, 0.7, { gain: 0.35, type: 'bandpass', freq: 300, sweep: 6000, q: 1.5, attack: 0.5 });
    const pitch = { N: -9, R: -5, SR: 0, SSR: 4, UR: 7 }[best];
    bell(NOTE(pitch), 0.45, 1.4, 0.3);
    if (best === 'SSR' || best === 'UR') arpeggio([0, 4, 7, 12, 16].map((s) => s + pitch), 0.6, 0.07, { gain: 0.12 });
    if (best === 'UR') {
      // The gold stick cracks open into rainbow.
      noise(1.4, 0.25, { gain: 0.6, type: 'highpass', freq: 3000 });
      for (let i = 0; i < 14; i++) tone(NOTE(12 + Math.random() * 24), 1.42 + i * 0.05, 0.3, { gain: 0.08 });
      arpeggio([7, 11, 14, 19, 23, 26, 31], 1.6, 0.09, { type: 'sawtooth', gain: 0.07, dur: 0.8 });
    }
  },
  reveal(rarity) {
    if (!ready()) return;
    noise(0, 0.06, { gain: 0.25, type: 'highpass', freq: 2000 });
    if (rarity === 'N') tone(330, 0.05, 0.35, { type: 'triangle', gain: 0.22, glide: 160 }); // a comic "boing"
    if (rarity === 'R') bell(NOTE(0), 0.05, 0.9, 0.2);
    if (rarity === 'SR') arpeggio([0, 4, 7, 12], 0.05, 0.06);
    if (rarity === 'SSR') arpeggio([0, 4, 7, 12, 16, 19], 0.05, 0.05, { gain: 0.2 });
    if (rarity === 'UR') {
      [0, 4, 7, 11, 14].forEach((s) => tone(NOTE(s - 12), 0.05, 1.8, { type: 'sawtooth', gain: 0.05, attack: 0.1 }));
      arpeggio([0, 7, 12, 16, 19, 24], 0.05, 0.05, { gain: 0.2 });
    }
  },
  stamp(at = 0.32) {
    if (!ready()) return;
    tone(140, at, 0.25, { gain: 0.4, glide: 55 });
    noise(at, 0.12, { gain: 0.3, type: 'lowpass', freq: 1200 });
  },
  // The glowing card back rattles louder until it flips.
  tease(at, seconds) {
    if (!ready()) return;
    noise(at, seconds, { gain: 0.3, type: 'bandpass', freq: 400, sweep: 5000, q: 3, attack: seconds * 0.9 });
    for (let t = 0; t < seconds; t += 0.09) noise(at + t, 0.03, { gain: 0.1 + (t / seconds) * 0.25, freq: 2400, q: 8 });
  },
  jackpot(rarity) {
    if (!ready()) return;
    if (rarity === 'SSR') {
      gong(0.1, 0.5);
      firecrackers(0.2, 2, 45);
      arpeggio([0, 4, 7, 12], 0.3, 0.14, { type: 'sawtooth', gain: 0.09, dur: 0.6 });
      [0, 4, 7, 12].forEach((s) => tone(NOTE(s), 0.9, 1.4, { type: 'sawtooth', gain: 0.05, attack: 0.05 }));
      return;
    }
    // UR: two heartbeats in the dark, then everything at once.
    tone(70, 0, 0.25, { gain: 0.6, glide: 40 });
    tone(70, 0.3, 0.25, { gain: 0.6, glide: 40 });
    noise(0.55, 2.5, { gain: 0.5, type: 'lowpass', freq: 8000, sweep: 400 });
    gong(0.55, 0.7);
    [0, 4, 7, 11, 14, 19].forEach((s, i) => {
      tone(NOTE(s - 12), 0.6, 3.6, { type: 'sawtooth', gain: 0.05, attack: 0.8, detune: i % 2 ? 8 : -8 });
    });
    arpeggio([0, 4, 7, 12, 16, 19, 24, 28, 31, 36], 0.9, 0.08, { gain: 0.14 });
    firecrackers(0.7, 3.4, 110);
    gong(2.4, 0.4);
  },
  results() {
    if (ready()) arpeggio([7, 12, 16], 0, 0.09, { gain: 0.14 });
  },
};
