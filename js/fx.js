let canvas = null;
let g = null;
let width = 0;
let height = 0;
let particles = [];
let emitters = [];
let frame = 0;
let last = 0;
const sprites = new Map();

const PALETTE = {
  ember: ['#ffb45c', '#ff8a3d', '#ffd79a'],
  dust: ['#cfc6b4', '#9c9384'],
  N: ['#c9ccd1', '#8f949b'],
  R: ['#7fb2ff', '#3f7bdc', '#d8e8ff'],
  SR: ['#b88cff', '#8a52e0', '#ecdcff'],
  SSR: ['#ffd77a', '#e9ae3f', '#fff1c7'],
  UR: ['#fff6dc', '#ffd9f0', '#d8f6ff', '#fff0b0', '#e2d6ff'],
};

export function initFx(element) {
  canvas = element;
  g = canvas.getContext('2d');
  resize();
  window.addEventListener('resize', resize);
}

function resize() {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  width = window.innerWidth;
  height = window.innerHeight;
  canvas.width = Math.round(width * dpr);
  canvas.height = Math.round(height * dpr);
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
}

// A soft glow is drawn once per color and stamped with drawImage, which is far cheaper than shadowBlur.
function sprite(color) {
  if (!sprites.has(color)) {
    const s = document.createElement('canvas');
    s.width = s.height = 64;
    const c = s.getContext('2d');
    const grad = c.createRadialGradient(32, 32, 0, 32, 32, 32);
    grad.addColorStop(0, '#ffffff');
    grad.addColorStop(0.12, color);
    grad.addColorStop(0.4, `${color}55`);
    grad.addColorStop(1, `${color}00`);
    c.fillStyle = grad;
    c.fillRect(0, 0, 64, 64);
    sprites.set(color, s);
  }
  return sprites.get(color);
}

const pick = (list) => list[Math.floor(Math.random() * list.length)];
const rand = (a, b) => a + Math.random() * (b - a);

function add(p) {
  particles.push({ drag: 0.99, lift: 0, sway: 0, fadeIn: 0.15, ...p, age: 0 });
}

const KINDS = {
  ember({ n = 3 }) {
    for (let i = 0; i < n; i++) {
      add({ x: rand(0, width), y: height + 10, vx: rand(-0.3, 0.3), vy: rand(-1.4, -0.6), lift: -0.004, life: rand(3, 6),
        size: rand(3, 7), color: pick(PALETTE.ember), sway: rand(0.2, 0.6) });
    }
  },
  gather({ n = 4 }) {
    for (let i = 0; i < n; i++) {
      const a = rand(0, Math.PI * 2);
      const r = Math.hypot(width, height) * rand(0.35, 0.55);
      const x = width / 2 + Math.cos(a) * r;
      const y = height / 2 + Math.sin(a) * r;
      const t = rand(1.4, 2.2);
      add({ x, y, vx: (width / 2 - x) / (t * 60), vy: (height / 2 - y) / (t * 60), drag: 1, life: t, fadeIn: 0.5,
        size: rand(2, 5), color: pick(PALETTE.dust) });
    }
  },
  sparks({ rarity = 'SR', n = 40, speed = 4, x = width / 2, y = height / 2 }) {
    for (let i = 0; i < n; i++) {
      const a = rand(0, Math.PI * 2);
      const v = rand(speed * 0.2, speed);
      add({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, drag: 0.955, lift: -0.02, life: rand(1.2, 2.6), fadeIn: 0,
        size: rand(3, 9), color: pick(PALETTE[rarity]), sway: rand(0, 0.4) });
    }
  },
  motes({ rarity = 'SSR', n = 3 }) {
    for (let i = 0; i < n; i++) {
      add({ x: rand(width * 0.2, width * 0.8), y: rand(-20, height * 0.3), vx: rand(-0.2, 0.2), vy: rand(0.3, 0.9), life: rand(2.5, 4.5),
        fadeIn: 0.3, size: rand(4, 10), color: pick(PALETTE[rarity]), sway: rand(0.3, 0.8) });
    }
  },
};

export function burst(kind, options = {}) {
  if (!g) return;
  KINDS[kind](options);
  run();
}

export function emit(kind, seconds, every, { after = 0, ...options } = {}) {
  if (!g) return;
  emitters.push({ kind, left: after + seconds, every, wait: after, options });
  run();
}

export function stopEmitting() {
  emitters = [];
}

export function clear() {
  particles = [];
  emitters = [];
  if (g) g.clearRect(0, 0, width, height);
}

function run() {
  if (frame) return;
  last = performance.now();
  frame = requestAnimationFrame(tick);
}

function tick(now) {
  const dt = Math.min((now - last) / 1000, 0.05);
  last = now;
  const k = dt * 60;
  for (const e of emitters) {
    e.wait -= dt;
    e.left -= dt;
    if (e.wait <= 0) {
      KINDS[e.kind](e.options);
      e.wait = e.every;
    }
  }
  emitters = emitters.filter((e) => e.left > 0);
  g.clearRect(0, 0, width, height);
  g.globalCompositeOperation = 'lighter';
  for (const p of particles) {
    p.age += dt;
    p.vx *= p.drag ** k;
    p.vy = p.vy * p.drag ** k + p.lift * k;
    p.x += (p.vx + (p.sway ? Math.sin(p.age * 1.7 + p.size) * p.sway : 0)) * k;
    p.y += p.vy * k;
    const life = p.age / p.life;
    const alpha = Math.min(1, p.fadeIn ? life / p.fadeIn : 1, (1 - life) * 2.5);
    if (alpha <= 0) continue;
    g.globalAlpha = alpha;
    const s = p.size * 2;
    g.drawImage(sprite(p.color), p.x - s, p.y - s, s * 2, s * 2);
  }
  g.globalAlpha = 1;
  g.globalCompositeOperation = 'source-over';
  particles = particles.filter((p) => p.age < p.life);
  frame = particles.length || emitters.length ? requestAnimationFrame(tick) : 0;
}
