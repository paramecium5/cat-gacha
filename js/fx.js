// Particle bursts on one full-screen canvas. The loop runs only while particles or emitters live.
let canvas = null;
let g = null;
let width = 0;
let height = 0;
let particles = [];
let emitters = [];
let frame = 0;
let last = 0;

const PALETTE = {
  N: ['#cfd3da', '#8d939c'],
  R: ['#5cc8ff', '#2f7bff', '#d9f3ff'],
  SR: ['#c77dff', '#ff7ae0', '#f1d9ff'],
  SSR: ['#ffd447', '#ff9f1c', '#fff3b0', '#ff4d4d'],
  UR: ['#ff3fa4', '#ffcc33', '#4dff88', '#36f1ff', '#8a5cff', '#ffffff'],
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

const pick = (list) => list[Math.floor(Math.random() * list.length)];
const rand = (a, b) => a + Math.random() * (b - a);

function add(p) {
  particles.push({ rot: 0, spin: 0, drag: 0.985, gravity: 0, sway: 0, shape: 'dot', ...p, age: 0 });
}

const KINDS = {
  // A ring of sparks from one point.
  sparkle({ x = width / 2, y = height / 2, rarity = 'SR', n = 48, speed = 7 }) {
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2 + rand(-0.1, 0.1);
      const v = rand(speed * 0.4, speed);
      add({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, life: rand(0.6, 1.2), size: rand(2, 5),
        color: pick(PALETTE[rarity]), shape: 'star', drag: 0.94 });
    }
  },
  // A string of firecrackers popping: small red and gold paper bits plus a flash dot.
  firecracker({ x = rand(0, width), y = rand(height * 0.55, height), n = 26 }) {
    add({ x, y, vx: 0, vy: 0, life: 0.12, size: 26, color: '#fff6c9', shape: 'flash' });
    for (let i = 0; i < n; i++) {
      const a = rand(0, Math.PI * 2);
      const v = rand(2, 9);
      add({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 2, life: rand(0.5, 1.1), size: rand(3, 7),
        color: pick(['#ff2d2d', '#ff2d2d', '#ffd447', '#ffefb0']), shape: 'rect', spin: rand(-0.4, 0.4), gravity: 0.25, drag: 0.95 });
    }
  },
  // Gold joss paper drifting down.
  paper({ n = 30 }) {
    for (let i = 0; i < n; i++) {
      add({ x: rand(0, width), y: rand(-height * 0.4, -10), vx: rand(-1, 1), vy: rand(1.5, 3.5), life: rand(2.5, 4),
        size: rand(10, 18), color: pick(['#ffd447', '#f6b93b', '#ffe58a']), shape: 'paper', spin: rand(-0.08, 0.08),
        sway: rand(0.5, 1.5), drag: 1 });
    }
  },
  // A firework shell bursting high on screen.
  firework({ x = rand(width * 0.15, width * 0.85), y = rand(height * 0.1, height * 0.45), rarity = 'UR', n = 70 }) {
    const color = pick(PALETTE[rarity]);
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2;
      const v = rand(3, 7.5);
      add({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, life: rand(0.9, 1.6), size: rand(2, 3.5),
        color: Math.random() < 0.8 ? color : '#ffffff', gravity: 0.08, drag: 0.965 });
    }
  },
};

export function burst(kind, options = {}) {
  if (!g) return;
  KINDS[kind](options);
  run();
}

// Fires `kind` every `every` seconds for `seconds`. Emitters tick inside the animation loop.
export function emit(kind, seconds, every, options = {}) {
  if (!g) return;
  emitters.push({ kind, left: seconds, every, wait: 0, options });
  run();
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
  for (const p of particles) {
    p.age += dt;
    p.vx *= p.drag ** k;
    p.vy = p.vy * p.drag ** k + p.gravity * k;
    p.x += (p.vx + (p.sway ? Math.sin(p.age * 3 + p.size) * p.sway : 0)) * k;
    p.y += p.vy * k;
    p.rot += p.spin * k;
    const alpha = Math.max(0, 1 - p.age / p.life);
    g.globalAlpha = alpha;
    g.fillStyle = p.color;
    draw(p);
  }
  g.globalAlpha = 1;
  particles = particles.filter((p) => p.age < p.life);
  frame = particles.length || emitters.length ? requestAnimationFrame(tick) : 0;
}

function draw(p) {
  if (p.shape === 'dot') {
    g.beginPath();
    g.arc(p.x, p.y, p.size, 0, Math.PI * 2);
    g.fill();
    return;
  }
  if (p.shape === 'flash') {
    const grad = g.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.size);
    grad.addColorStop(0, 'rgba(255,250,220,1)');
    grad.addColorStop(1, 'rgba(255,200,80,0)');
    g.fillStyle = grad;
    g.fillRect(p.x - p.size, p.y - p.size, p.size * 2, p.size * 2);
    return;
  }
  g.save();
  g.translate(p.x, p.y);
  g.rotate(p.rot);
  if (p.shape === 'star') {
    g.fillRect(-p.size * 1.6, -p.size * 0.25, p.size * 3.2, p.size * 0.5);
    g.fillRect(-p.size * 0.25, -p.size * 1.6, p.size * 0.5, p.size * 3.2);
  } else if (p.shape === 'paper') {
    g.scale(1, Math.cos(p.age * 4 + p.size));
    g.fillRect(-p.size / 2, -p.size * 0.35, p.size, p.size * 0.7);
    g.fillStyle = '#c0392b';
    g.fillRect(-p.size * 0.15, -p.size * 0.15, p.size * 0.3, p.size * 0.3);
  } else {
    g.fillRect(-p.size / 2, -p.size / 4, p.size, p.size / 2);
  }
  g.restore();
}
