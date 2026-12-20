import { RARITY_INFO, RARITIES, atLeast } from './rules.js';
import { current } from './machine.js';
import { cardHTML, esc, rarityText, SIGIL } from './cards.js';
import { sfx, cut } from './audio.js';
import * as fx from './fx.js';

// Shares of a phase's duration. CSS reads them as custom properties and the sounds use the same numbers.
const BEAT = { strike: 0.14, wake: 0.1, burst: 0.46, tease: 0.66, seal: 0.25 };
const RUNE_START = 0.08;
const RUNE_STEP = 0.075;
const RUNE_AT = Array.from({ length: 9 }, (_, k) => RUNE_START + k * RUNE_STEP);

const TELL = {
  N: { light: '灰燼之光', line: '灰色的微光……沉睡的貓神只是翻了個身。' },
  R: { light: '蒼藍之光', line: '一縷藍光自瞳中滲出。此貓，略有來歷。' },
  SR: { light: '紫晶之光', line: '紫霧翻湧。史詩之貓正在梳理牠的毛。' },
  SSR: { light: '黃金之光', line: '金光灌滿聖所。凡人，請整理儀容。' },
  UR: { light: '白金之光', line: '白金之光撕開迷霧。這不是你該直視的東西。' },
};

const REACTIONS = {
  N: ['平凡之貓，亦有其命。', '牠只是路過，順便被你召喚。', '灰燼中走出一隻普通的貓。', '眾神表示：嗯。'],
  R: ['略有來歷之貓，前來報到。', '藍光微明。可以，這個可以。', '此貓曾在某個群組被轉傳三次。'],
  SR: ['史詩之貓應召而來，毛都還沒梳。', '紫霧為牠讓路。', '吟遊詩人會為牠寫一首歌，大概。'],
  SSR: ['傳說之貓降臨。凡人，跪下。', '牠的名字，將被刻進石碑。'],
  UR: ['神話之貓甦醒。世界從此不同。', '萬古唯一。請勿直視。'],
};

const EPITHET = {
  SSR: { latin: 'LEGENDA', words: '傳說 · 永世留名' },
  UR: { latin: 'MYTHOS', words: '神話 · 萬古唯一' },
};

const HEADLINE = {
  N: '只是灰燼。眾神打了個哈欠。',
  R: '微光一閃。小確幸，亦是恩典。',
  SR: '紫霧為你讓路。今晚加顆滷蛋，以示敬意。',
  SSR: '金光照臨！傳說入冊，速速截圖昭告天下。',
  UR: '神話親臨！天選之人，快去買樂透！',
};

const CARD_BACK = `<div class="flip-back" aria-hidden="true">${SIGIL}</div>`;
const GIANT_EYE = `<svg class="jp-eye" viewBox="52 40 136 80" focusable="false">
    <g clip-path="url(#eye-clip)"><rect class="jp-eye-dark" x="50" y="0" width="140" height="160"/>
    <circle class="jp-eye-iris" cx="120" cy="80" r="34"/><ellipse class="jp-eye-pupil" cx="120" cy="80" rx="5" ry="30"/></g>
    <path class="jp-eye-rim" d="M60 80 Q120 12 180 80 Q120 148 60 80 Z"/></svg>`;

const SCENES = {
  SSR: `<div class="jp jp-ssr">
      <div class="jp-dark"></div><div class="jp-column"></div>
      <div class="jp-words"><p class="jp-latin">A LEGEND DESCENDS</p><p class="jp-title">傳說降臨</p><p class="jp-rule"></p></div>
    </div>`,
  UR: `<div class="jp jp-ur">
      <div class="jp-dark"></div>
      <div class="jp-eyes">${GIANT_EYE}${GIANT_EYE}</div>
      <div class="jp-nova"></div><div class="jp-column"></div>
      <div class="jp-words"><p class="jp-latin">THE MYTH AWAKENS</p><p class="jp-title">神話甦醒</p><p class="jp-rule"></p></div>
    </div>`,
};

const pick = (list) => list[Math.floor(Math.random() * list.length)];

export function createStage(root, { reducedMotion, onAction }) {
  const el = (sel) => root.querySelector(sel);
  const caption = el('.stage-caption');
  const jackpot = el('.stage-jackpot');
  const slot = el('.stage-card');
  const tray = el('.stage-tray');
  const resultsGrid = el('#results-grid');
  const summary = el('#results-summary');
  fx.initFx(el('.stage-fx'));
  for (const [name, share] of Object.entries(BEAT)) root.style.setProperty(`--${name}-at`, share);
  root.style.setProperty('--rune-start', RUNE_START);
  root.style.setProperty('--rune-step', RUNE_STEP);

  const motion = () => !reducedMotion();
  const say = (text, title = '') => {
    const nodes = [];
    if (title) {
      const b = document.createElement('b');
      b.textContent = title;
      nodes.push(b);
    }
    if (text) {
      const line = document.createElement('span');
      line.textContent = text;
      nodes.push(line);
    }
    caption.replaceChildren(...nodes);
  };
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
      delete root.dataset.rarity;
      root.dataset.count = s.drawn.length;
      slot.replaceChildren();
      jackpot.replaceChildren();
      tray.innerHTML = s.drawn.length > 1 ? s.drawn.map(() => '<li></li>').join('') : '';
      fx.clear();
      cut();
      say(s.drawn.length > 1 ? '十份供品已獻上。聖所沉入黑暗，九道符文逐一甦醒……' : '供品已獻上。聖所沉入黑暗，九道符文逐一甦醒……');
      sfx.summon(ms / 1000, RUNE_AT);
      if (motion()) fx.emit('gather', (ms / 1000) * 0.8, 0.06, { n: 3 });
      root.focus({ preventScroll: true });
    },

    stalled() {
      say('迷霧太濃，貓神還在尋找祂的貓……（圖片載入中）');
    },

    omen(s) {
      const tell = TELL[s.best];
      root.dataset.best = s.best;
      say(tell.line, tell.light);
      sfx.omen(s.best);
      if (!motion()) return;
      fx.emit('ember', 3, 0.12, { n: 1 });
      if (atLeast(s.best, 'SR')) fx.burst('sparks', { rarity: s.best, n: { SR: 30, SSR: 50, UR: 70 }[s.best] });
      if (s.best === 'UR') fx.emit('motes', 3, 0.15, { rarity: 'UR', n: 2 });
    },

    jackpot(s, ms) {
      const { rarity } = current(s);
      root.dataset.rarity = rarity;
      fillTray(s, s.index - 1);
      slot.replaceChildren();
      jackpot.innerHTML = `${SCENES[rarity]}<div class="flip jp-card" data-rarity="${rarity}">
          <div class="flip-aura"></div><div class="flip-inner">${CARD_BACK}</div>
        </div>`;
      say(rarity === 'UR' ? '神話甦醒。萬物噤聲。' : '傳說降臨。聖所為之一亮。');
      sfx.jackpot(rarity, ms / 1000, BEAT);
      if (!motion()) return;
      const seconds = ms / 1000;
      if (rarity === 'UR') {
        fx.emit('sparks', 0.1, 1, { rarity: 'UR', n: 120, speed: 9, after: seconds * BEAT.burst });
        fx.emit('motes', seconds * (1 - BEAT.burst), 0.08, { rarity: 'UR', n: 2, after: seconds * BEAT.burst });
      } else {
        fx.emit('motes', seconds * (1 - BEAT.strike), 0.1, { rarity: 'SSR', n: 2, after: seconds * BEAT.strike });
      }
    },

    reveal(s, ms) {
      const d = s.drawn[s.index];
      const { card } = d;
      const epithet = EPITHET[card.rarity];
      root.dataset.rarity = card.rarity;
      jackpot.replaceChildren();
      const badge = d.isNew ? '<p class="flip-badge new">NEW</p>' : `<p class="flip-badge dup">×${d.count}</p>`;
      slot.innerHTML = `${epithet ? '<div class="throne" aria-hidden="true"></div>' : ''}
        <div class="flip" data-rarity="${card.rarity}">
          <div class="flip-aura"></div>
          <div class="flip-inner">${CARD_BACK}<div class="flip-front">${cardHTML(card)}</div></div>
          ${badge}
        </div>
        ${epithet ? `<p class="flip-epithet" aria-hidden="true"><span>${epithet.latin}</span><b>${epithet.words}</b></p>` : ''}`;
      fillTray(s, s.index);
      const again = d.isNew ? '' : '（牠又回來了。命運如此。）';
      say(`${pick(REACTIONS[card.rarity])}${again}`, `${rarityText(card.rarity)}「${card.name}」`);
      sfx.reveal(card.rarity);
      if (epithet) sfx.epithet((ms * BEAT.seal) / 1000);
      if (!motion() || !atLeast(card.rarity, 'SR')) return;
      fx.burst('sparks', { rarity: card.rarity, n: { SR: 26, SSR: 50, UR: 80 }[card.rarity] });
      if (epithet) fx.emit('motes', ms / 1000, 0.12, { rarity: card.rarity, n: 1 });
    },

    results(s) {
      cut();
      fx.stopEmitting();
      root.dataset.best = s.best;
      jackpot.replaceChildren();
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
