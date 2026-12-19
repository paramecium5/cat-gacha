// Presents the pull sequence. `present` is called once per phase change with the new state;
// each phase has one entry in ENTER, and CSS keyed on data-phase does the rest.
import { RARITY_INFO, RARITIES, atLeast } from './rules.js';
import { current } from './machine.js';
import { cardHTML, esc, rarityText } from './cards.js';
import { sfx, cut } from './audio.js';
import * as fx from './fx.js';

const TELL = {
  N: { stick: '下下籤', line: '木頭籤……嗯，就是普通的一天' },
  R: { stick: '中下籤', line: '藍光一閃，有點稀有喔' },
  SR: { stick: '中籤', line: '紫氣東來！史詩級的醜要來了' },
  SSR: { stick: '上籤', line: '金光閃閃！喵祖有感應！' },
  UR: { stick: '上上籤', line: '等等，籤在冒彩虹光？？？' },
};

const REACTIONS = {
  N: ['就這？', '醜得很穩定', '普通到傻眼', '嗯……很有個性'],
  R: ['還行啦', '有點東西喔', '稀有的醜', '可以，這個可以'],
  SR: ['哦哦哦哦！史詩！', '紫色的！醜出新高度', '這張有料'],
  SSR: ['傳說級醜貓！快截圖！', '金色傳說！手不要抖！'],
  UR: ['神話！！喵祖顯靈！！', '這張可以傳家了'],
};

// An SSR or UR card's back glows at the end of its jackpot, then the card flips into the spotlight.
const SPOT = {
  SSR: { seal: '大吉', ribbon: '★★★★ SSR 傳說 ★★★★ 金光閃閃 大吉大利 ' },
  UR: { seal: '籤王', ribbon: '★★★★★ UR 神話 ★★★★★ 籤王出世 全廟起立 ' },
};
// Beats inside a phase, as a share of its duration. CSS reads them as --tease-at and --seal-at.
const TEASE_AT = 0.64; // the jackpot gives the screen to the glowing card back
const SEAL_AT = 0.2; // the seal lands on the card in the spotlight
const CARD_BACK = '<div class="flip-back" aria-hidden="true"><span>喵</span></div>';

// The results headline, by the best card in the pull.
const HEADLINE = {
  N: '蛤？就這樣？',
  R: '還行啦，小確幸也是一種幸福',
  SR: '紫氣東來！今晚加顆滷蛋慶祝',
  SSR: '喵祖保庇！傳說入袋，快截圖發限動！',
  UR: '天選之人！！快去買樂透！！',
};

const pick = (list) => list[Math.floor(Math.random() * list.length)];
// Each character is an outline layer under a gradient layer, so the outline never paints over the fill.
const chars = (text) => [...text]
  .map((c, i) => `<span class="ch" style="--i:${i}"><span class="ch-line">${c}</span><span class="ch-fill">${c}</span></span>`)
  .join('');

export function createStage(root, { reducedMotion, onAction }) {
  const el = (sel) => root.querySelector(sel);
  const caption = el('.stage-caption');
  const stick = el('.stage-stick');
  const jackpot = el('.stage-jackpot');
  const slot = el('.stage-card');
  const tray = el('.stage-tray');
  const resultsGrid = el('#results-grid');
  const summary = el('#results-summary');
  fx.initFx(el('.stage-fx'));
  root.style.setProperty('--tease-at', TEASE_AT);
  root.style.setProperty('--seal-at', SEAL_AT);

  const motion = () => !reducedMotion();
  const say = (text) => {
    const line = document.createElement('span');
    line.textContent = text;
    caption.replaceChildren(line);
  };
  // CSS animations restart when data-phase changes. Within one phase, each card gets a fresh node.
  function fillTray(s, filledThrough) {
    tray.querySelectorAll('li').forEach((li, i) => {
      li.classList.toggle('now', i === s.index);
      if (i <= filledThrough && !li.dataset.rarity) {
        const { card } = s.drawn[i];
        li.dataset.rarity = card.rarity;
        li.innerHTML = `<img src="${esc(card.img)}" alt="" style="object-position:${esc(card.focus)}">`;
      }
    });
  }

  const ENTER = {
    idle() {
      root.hidden = true;
      fx.clear();
      cut();
    },

    summon(s, ms) {
      root.hidden = false;
      delete root.dataset.best;
      root.dataset.count = s.drawn.length;
      slot.replaceChildren();
      jackpot.replaceChildren();
      tray.innerHTML = s.drawn.length > 1 ? s.drawn.map(() => '<li></li>').join('') : '';
      fx.clear();
      cut();
      say(s.drawn.length > 1 ? '搖搖搖～喵祖正在挑十隻醜貓' : '搖搖搖～喵祖正在挑一隻醜貓');
      sfx.summon(ms / 1000);
      root.focus({ preventScroll: true });
    },

    stalled() {
      say('籤筒卡住了……醜貓還在梳妝（圖片載入中）');
    },

    omen(s) {
      const tell = TELL[s.best];
      root.dataset.best = s.best;
      stick.querySelector('.base b').textContent = s.best === 'UR' ? TELL.SSR.stick : tell.stick;
      stick.querySelector('.upgrade b').textContent = tell.stick;
      say(tell.line);
      sfx.omen(s.best);
      if (motion() && atLeast(s.best, 'SR')) {
        fx.burst('sparkle', { rarity: s.best === 'UR' ? 'SSR' : s.best, n: s.best === 'SR' ? 30 : 60 });
      }
    },

    jackpot(s, ms) {
      const { rarity } = current(s);
      root.dataset.rarity = rarity;
      fillTray(s, s.index - 1);
      const scene = rarity === 'UR'
        ? `<div class="jp jp-ur">
            <div class="jp-halo"></div>
            <svg class="jp-cat" viewBox="0 0 200 180" focusable="false">
              <path class="jp-cat-head" d="M28 168 C6 128 10 74 32 44 L24 4 L74 32 C90 27 110 27 126 32 L176 4 L168 44 C190 74 194 128 172 168 Z"/>
              <path class="jp-cat-brow" d="M48 72 L88 84 M152 72 L112 84"/>
              <ellipse class="jp-cat-eye" cx="70" cy="100" rx="13" ry="15"/>
              <ellipse class="jp-cat-eye" cx="130" cy="100" rx="13" ry="15"/>
              <path class="jp-cat-mouth" d="M92 128 L100 136 L108 128 M100 136 Q86 150 76 142 M100 136 Q114 150 124 142"/>
            </svg>
            <p class="jp-title">${chars('神話降臨')}</p>
            <p class="jp-sub">喵祖顯靈・全服廣播</p>
          </div>`
        : `<div class="jp jp-ssr">
            <div class="jp-halo"></div>
            <p class="jp-title">${chars('傳說')}</p>
            <p class="jp-sub">SSR・金光閃閃</p>
          </div>`;
      jackpot.innerHTML = `${scene}<div class="flip jp-card" data-rarity="${rarity}">
          <div class="flip-aura"></div><div class="flip-inner">${CARD_BACK}</div>
        </div>`;
      say(rarity === 'UR' ? '神話！！！全廟的燈都亮了！！！' : '金光閃閃！傳說級醜貓降臨！');
      sfx.jackpot(rarity);
      sfx.tease((ms * TEASE_AT) / 1000, (ms * (1 - TEASE_AT)) / 1000);
      if (!motion()) return;
      const untilTease = (ms * TEASE_AT) / 1000;
      if (rarity === 'UR') {
        fx.emit('firework', untilTease, 0.32, { rarity: 'UR' });
        fx.emit('firecracker', untilTease, 0.12);
        fx.burst('paper', { n: 60 });
      } else {
        fx.emit('firecracker', untilTease, 0.16);
        fx.burst('paper', { n: 30 });
      }
    },

    reveal(s, ms) {
      const d = s.drawn[s.index];
      const { card } = d;
      const spot = SPOT[card.rarity];
      root.dataset.rarity = card.rarity;
      const badge = d.isNew ? '<p class="flip-badge new">NEW!</p>' : `<p class="flip-badge dup">×${d.count}</p>`;
      const ribbon = (side) => `<p class="spot-ribbon ${side}"><span>${spot.ribbon.repeat(8)}</span></p>`;
      slot.innerHTML = `${spot ? `<div class="spot" aria-hidden="true">${ribbon('top')}${ribbon('bottom')}</div>` : ''}
        <div class="flip" data-rarity="${card.rarity}">
          <div class="flip-aura"></div>
          <div class="flip-inner">${CARD_BACK}<div class="flip-front">${cardHTML(card)}</div></div>
          ${spot ? `<p class="flip-seal" aria-hidden="true">${spot.seal}</p>` : ''}
          ${badge}
        </div>`;
      fillTray(s, s.index);
      say(`${rarityText(card.rarity)}「${card.name}」 ${pick(REACTIONS[card.rarity])}${d.isNew ? '' : '（又是你）'}`);
      sfx.reveal(card.rarity);
      if (spot) sfx.stamp((ms * SEAL_AT) / 1000);
      else if (d.isNew) sfx.stamp();
      if (motion() && atLeast(card.rarity, 'SR')) fx.burst('sparkle', { rarity: card.rarity, n: card.rarity === 'SR' ? 36 : 70 });
    },

    results(s) {
      cut();
      root.dataset.best = s.best;
      const fresh = s.drawn.filter((d) => d.isNew).length;
      const tally = RARITIES.slice().reverse()
        .map((r) => [r, s.drawn.filter((d) => d.card.rarity === r).length])
        .filter(([, n]) => n > 0)
        .map(([r, n]) => `<span class="tally" data-rarity="${r}">${RARITY_INFO[r].label}×${n}</span>`).join('');
      el('#results-kind').textContent = s.drawn.length > 1 ? '十連結果' : '單抽結果';
      const headline = el('#results-headline');
      headline.textContent = HEADLINE[s.best];
      headline.dataset.rarity = s.best;
      summary.innerHTML = `${tally}<span class="tally-new">新卡 ${fresh} 張</span>`;
      resultsGrid.innerHTML = s.drawn.map((d, i) => `<li style="--i:${i}">
          ${cardHTML(d.card)}
          ${d.isNew ? '<span class="badge new">NEW</span>' : `<span class="badge dup">持有 ×${d.count}</span>`}
        </li>`).join('');
      say('');
      sfx.results();
      el('#results-title').focus({ preventScroll: true });
    },
  };

  root.querySelector('.stage-results').addEventListener('click', (e) => {
    const act = e.target.closest('[data-act]')?.dataset.act;
    if (act) onAction(act);
  });

  return {
    present(s, ms) {
      root.dataset.phase = s.phase;
      root.style.setProperty('--ms', `${ms ?? 0}ms`);
      ENTER[s.phase](s, ms);
    },
  };
}
