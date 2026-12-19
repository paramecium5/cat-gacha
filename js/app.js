// Boot, routing, views and the single runner that feeds events to the pull-sequence machine.
import { RARITIES, RARITY_INFO, makePool, pull, emptyPlayer, pullsToPity, rarityWeights, rank, PITY_PULL } from './rules.js';
import { rngFromSearch } from './rng.js';
import { loadPlayer, savePlayer, loadMuted, saveMuted } from './storage.js';
import { IDLE, step, duration } from './machine.js';
import { cardHTML, lockedCardHTML, cardNo, esc, rarityText, stars } from './cards.js';
import { createStage } from './stage.js';
import { unlock, setMuted, sfx } from './audio.js';

const $ = (sel) => document.querySelector(sel);
const reducedQuery = matchMedia('(prefers-reduced-motion: reduce)');
const reducedMotion = () => reducedQuery.matches;
const rng = rngFromSearch(location.search);

let pool = null;
let player = emptyPlayer();
let seq = IDLE;
let seqTimer = 0;
let lastView = null;
let detailPushed = false;
const view = { own: 'all', rarity: 'all', sort: 'no' };

const stage = createStage($('#stage'), { reducedMotion, onAction: resultAction });

// ---- cards.json is a boundary: keep only entries the page can render.

const ID = /^[a-z0-9-]+$/;
function parseCards(json) {
  const list = Array.isArray(json?.cards) ? json.cards : [];
  return list
    .map((c, i) => ({ ...c, no: i + 1, focus: typeof c?.focus === 'string' ? c.focus : '50% 50%' }))
    .filter((c) => ID.test(c.id) && RARITY_INFO[c.rarity] && typeof c.img === 'string');
}

// ---- The sequence runner: the only code that changes `seq` or owns the phase timer.

function dispatch(event) {
  const prev = seq;
  const next = step(seq, event);
  if (next === prev) return;
  seq = next;
  if (next.phase === prev.phase && next.index === prev.index) return;
  clearTimeout(seqTimer);
  const ms = duration(next, reducedMotion());
  if (ms != null) seqTimer = setTimeout(() => dispatch({ type: 'TIMEOUT' }), ms);
  const open = next.phase !== 'idle';
  $('main').inert = open;
  $('.topbar').inert = open;
  document.body.classList.toggle('stage-open', open);
  stage.present(next, ms);
  if (!open) $('#pull-10').focus({ preventScroll: true });
}

function preload(drawn) {
  const urls = [...new Set(drawn.map((d) => d.card.img))];
  return Promise.all(urls.map((src) => {
    const img = new Image();
    img.src = src;
    return img.decode().catch(() => {}); // a broken image still lets the sequence go on
  }));
}

function doPull(count) {
  if (!pool || (seq.phase !== 'idle' && seq.phase !== 'results')) return;
  unlock();
  const result = pull(player, pool, count, rng, Date.now());
  player = result.player;
  savePlayer(player);
  renderStats();
  dispatch({ type: 'PULL', drawn: result.drawn });
  const { batch } = seq;
  preload(result.drawn).then(() => dispatch({ type: 'LOADED', batch }));
}

function resultAction(act) {
  if (act === 'pull-1') doPull(1);
  if (act === 'pull-10') doPull(10);
  if (act === 'close') dispatch({ type: 'CLOSE' });
  if (act === 'collection') {
    dispatch({ type: 'CLOSE' });
    location.hash = '#/collection';
  }
}

document.addEventListener('keydown', (e) => {
  if (seq.phase === 'idle' || e.repeat) return; // a held key acts once
  if (e.key === 'Escape') {
    e.preventDefault();
    dispatch({ type: seq.phase === 'results' ? 'CLOSE' : 'SKIP' });
  } else if ((e.key === ' ' || e.key === 'Enter') && !e.target.closest('button')) {
    e.preventDefault();
    dispatch({ type: 'ADVANCE' });
  }
});

$('#stage').addEventListener('click', (e) => {
  if (e.target.closest('button, .stage-results')) return;
  dispatch({ type: 'ADVANCE' });
});
$('.stage-skip').addEventListener('click', () => dispatch({ type: 'SKIP' }));

// ---- Gacha view

function renderStats() {
  $('#pity-left').textContent = pullsToPity(player);
  $('#total-pulls').textContent = player.totalPulls.toLocaleString('zh-TW');
  const meter = $('.pity-meter');
  meter.setAttribute('aria-valuenow', player.pity);
  meter.style.setProperty('--fill', player.pity / (PITY_PULL - 1));
}

function renderRates() {
  const weights = rarityWeights(pool);
  const pct = (x) => `${+(x * 100).toFixed(2)}%`;
  $('#rate-rows').innerHTML = RARITIES.slice().reverse().map((r) => `<tr data-rarity="${r}">
      <th scope="row"><span class="rar-dot"></span>${rarityText(r)}</th>
      <td>${pct(RARITY_INFO[r].rate)}</td><td>${pct(weights[r] ?? 0)}</td><td>${pool.byRarity[r].length}</td>
    </tr>`).join('');
}

const FANS = ['路過的阿伯', '台南林志玲', '社畜小陳', '貓奴本奴', '下班的工程師', '阿嬤的乖孫', '鹽酥雞老闆', '住在超商的人', '期末考前的大學生', '巷口檳榔西施'];
function renderTicker() {
  const top = pool.cards.filter((c) => rank(c.rarity) >= rank('SR'));
  const source = top.length ? top : pool.cards;
  const pickOne = (list) => list[Math.floor(Math.random() * list.length)];
  const lines = Array.from({ length: 6 }, () => {
    const card = pickOne(source);
    return `<span>【全服廣播】恭喜 ${esc(pickOne(FANS))} 抽到 <b data-rarity="${card.rarity}">${RARITY_INFO[card.rarity].label}「${esc(card.name)}」</b>！</span>`;
  }).join('');
  $('.ticker-track').innerHTML = lines + lines;
}

// ---- Collection view

// Each chip row sets one key of `view`: two filters that combine, and the sort.
const CHIP_ROWS = {
  own: [
    ['all', '全部', () => true],
    ['owned', '已擁有', (e) => e.own],
    ['missing', '未擁有', (e) => !e.own],
  ],
  rarity: [
    ['all', '全稀有度', () => true],
    ...RARITIES.slice().reverse().map((r) => [r, rarityText(r), (e) => e.card.rarity === r]),
  ],
  sort: [
    ['no', '編號', (a, b) => a.card.no - b.card.no],
    ['rarity', '稀有度', (a, b) => rank(b.card.rarity) - rank(a.card.rarity) || a.card.no - b.card.no],
    ['recent', '最近獲得', (a, b) => (b.own?.last ?? -1) - (a.own?.last ?? -1) || a.card.no - b.card.no],
  ],
};
const chosen = (row) => CHIP_ROWS[row].find(([key]) => key === view[row])[2];

// Rendered once, so a chip keeps keyboard focus after it is pressed.
for (const [row, chips] of Object.entries(CHIP_ROWS)) {
  $(`#chips-${row}`).innerHTML = chips.map(([key, label]) => `<button type="button" class="chip" data-row="${row}"
    data-key="${key}" ${key in RARITY_INFO ? `data-rarity="${key}"` : ''} aria-pressed="false">${label}</button>`).join('');
}

function renderCollection() {
  const entries = pool.cards.map((card) => ({ card, own: player.cards[card.id] }));
  const owned = entries.filter((e) => e.own);
  const pct = entries.length ? Math.floor((owned.length / entries.length) * 100) : 0;
  $('#overall-owned').textContent = owned.length;
  $('#overall-total').textContent = entries.length;
  $('#overall-pct').textContent = `${pct}%`;
  $('#overall-copies').textContent = owned.reduce((sum, e) => sum + e.own.count, 0);
  $('#overall-ring').style.setProperty('--p', pct);
  $('#rarity-progress').innerHTML = RARITIES.slice().reverse().map((r) => {
    const all = pool.byRarity[r].length;
    const have = owned.filter((e) => e.card.rarity === r).length;
    return `<li data-rarity="${r}"><span class="rp-label">${rarityText(r)}</span>
      <span class="rp-bar"><i style="--fill:${all ? have / all : 0}"></i></span>
      <span class="rp-count">${all ? `${have} / ${all}` : '本池無'}</span></li>`;
  }).join('');

  for (const chip of document.querySelectorAll('.chip[data-row]')) {
    chip.setAttribute('aria-pressed', chip.dataset.key === view[chip.dataset.row]);
  }
  const keepOwn = chosen('own');
  const keepRarity = chosen('rarity');
  const shown = entries.filter((e) => keepOwn(e) && keepRarity(e)).sort(chosen('sort'));
  $('#grid').innerHTML = shown.map(({ card, own }) => (own
    ? `<li><button type="button" class="card-button" data-id="${esc(card.id)}"
        aria-label="${esc(`${cardNo(card)} ${card.name}，${rarityText(card.rarity)}，持有 ${own.count} 張`)}">
        ${cardHTML(card, { lazy: true })}<span class="count">×${own.count}</span></button></li>`
    : `<li aria-label="${esc(`${cardNo(card)}，${rarityText(card.rarity)}，尚未入手`)}">${lockedCardHTML(card)}</li>`)).join('');
  const empty = $('#empty');
  empty.hidden = shown.length > 0;
  empty.textContent = view.rarity in RARITY_INFO && !pool.byRarity[view.rarity].length
    ? `本池無${RARITY_INFO[view.rarity].label}卡，喵祖還沒把這種醜貓放進籤筒。`
    : '這裡空空如也，跟抽完卡的錢包一樣。';
}

$('.col-controls').addEventListener('click', (e) => {
  const chip = e.target.closest('[data-row]');
  if (!chip) return;
  view[chip.dataset.row] = chip.dataset.key;
  renderCollection();
});
$('#grid').addEventListener('click', (e) => {
  const id = e.target.closest('.card-button')?.dataset.id;
  if (!id) return;
  detailPushed = true;
  location.hash = `#/collection/${id}`;
});

// ---- Card detail

const detail = $('#detail');
const dateFormat = new Intl.DateTimeFormat('zh-TW', { dateStyle: 'medium', timeStyle: 'short' });

function openDetail(card) {
  const own = player.cards[card.id];
  $('#detail-card').innerHTML = `<div class="tilt">${cardHTML(card, { alt: `${card.name}的照片` })}</div>`;
  $('#detail-rarity').innerHTML = `<span data-rarity="${card.rarity}">${rarityText(card.rarity)}</span> ${stars(card.rarity)}`;
  $('#detail-name').textContent = card.name;
  $('#detail-caption').textContent = `「${card.caption}」`;
  $('#detail-no').textContent = cardNo(card);
  $('#detail-count').textContent = `×${own.count}`;
  $('#detail-first').textContent = own.first ? dateFormat.format(own.first) : '很久很久以前';
  const c = card.credit ?? {};
  $('#detail-credit').innerHTML = `照片：<a href="${esc(c.source)}" target="_blank" rel="noopener">${esc(c.title)}</a>
    ・作者 ${esc(c.author)}・授權 <a href="${esc(c.licenseUrl)}" target="_blank" rel="noopener">${esc(c.license)}</a>
    <small>照片經縮小與裁切</small>`;
  if (!detail.open) detail.showModal();
}

function leaveDetail() {
  if (detailPushed) history.back();
  else location.replace('#/collection');
}

detail.addEventListener('cancel', (e) => { e.preventDefault(); leaveDetail(); });
$('.detail-close').addEventListener('click', leaveDetail);
detail.addEventListener('click', (e) => { if (e.target === detail) leaveDetail(); });

// Tilt follows the pointer. Only transform and CSS custom properties change.
detail.addEventListener('pointermove', (e) => {
  const tilt = e.target.closest('.tilt');
  if (!tilt) return;
  const box = tilt.getBoundingClientRect();
  const x = (e.clientX - box.left) / box.width - 0.5;
  const y = (e.clientY - box.top) / box.height - 0.5;
  tilt.style.setProperty('--rx', `${(-y * 22).toFixed(2)}deg`);
  tilt.style.setProperty('--ry', `${(x * 26).toFixed(2)}deg`);
  tilt.style.setProperty('--mx', x.toFixed(3));
  tilt.style.setProperty('--my', y.toFixed(3));
  tilt.classList.add('active');
});
detail.addEventListener('pointerleave', () => {
  const tilt = detail.querySelector('.tilt');
  if (!tilt) return;
  tilt.classList.remove('active');
  for (const v of ['--rx', '--ry', '--mx', '--my']) tilt.style.removeProperty(v);
});

// ---- Reset

const confirmDialog = $('#confirm');
$('#reset').addEventListener('click', () => confirmDialog.showModal());
// returnValue outlives the dialog, and a close with no choice (Esc, per the spec) keeps the old one.
confirmDialog.addEventListener('close', () => {
  const confirmed = confirmDialog.returnValue === 'reset';
  confirmDialog.returnValue = '';
  if (!confirmed) return;
  player = emptyPlayer();
  savePlayer(player);
  renderStats();
  renderCollection();
  toast('醜貓們都被放生了，重新開始吧');
});

// ---- Credits

function renderCredits() {
  $('#credit-list').innerHTML = pool.cards.map((card) => {
    const c = card.credit ?? {};
    return `<li><span class="credit-no">${cardNo(card)}</span>
      <span class="credit-card">${esc(card.name)}</span>
      <span class="credit-src"><a href="${esc(c.source)}" target="_blank" rel="noopener">${esc(c.title)}</a> ・ ${esc(c.author)}</span>
      <a class="credit-license" href="${esc(c.licenseUrl)}" target="_blank" rel="noopener">${esc(c.license)}</a></li>`;
  }).join('');
}

// ---- Router: #/gacha, #/collection, #/collection/<id>, #/credits

const TITLES = { gacha: '抽卡', collection: '收藏庫', credits: '圖片來源與授權' };

function route() {
  const match = location.hash.match(/^#\/(gacha|collection|credits)(?:\/([a-z0-9-]+))?$/);
  const name = match?.[1] ?? 'gacha';
  const card = name === 'collection' && match[2] ? pool?.cards.find((c) => c.id === match[2]) : null;
  if (name !== 'gacha' && seq.phase !== 'idle') {
    dispatch({ type: 'SKIP' });
    dispatch({ type: 'CLOSE' });
  }
  for (const section of document.querySelectorAll('.view')) section.hidden = section.dataset.view !== name;
  for (const tab of document.querySelectorAll('.tabs a')) {
    if (tab.dataset.route === name) tab.setAttribute('aria-current', 'page');
    else tab.removeAttribute('aria-current');
  }
  document.title = `${TITLES[name]}｜傻眼喵祖廟`;
  if (!pool) return;
  if (name !== lastView) {
    if (name === 'collection') renderCollection();
    if (lastView !== null) {
      window.scrollTo(0, 0);
      document.querySelector(`.view[data-view="${name}"] h1`).focus({ preventScroll: true });
    }
  }
  lastView = name;
  if (card && player.cards[card.id]) openDetail(card);
  else {
    detailPushed = false;
    if (detail.open) detail.close();
  }
}

window.addEventListener('hashchange', route);

// ---- Mute, toast, boot

// One toggle in the top bar and one on the stage, which covers the top bar during a pull.
const muteButtons = document.querySelectorAll('.mute');
function renderMute(muted) {
  for (const button of muteButtons) {
    button.setAttribute('aria-pressed', muted);
    button.setAttribute('aria-label', muted ? '取消靜音' : '靜音');
  }
}
for (const button of muteButtons) {
  button.addEventListener('click', () => {
    const muted = button.getAttribute('aria-pressed') !== 'true';
    unlock();
    setMuted(muted);
    saveMuted(muted);
    renderMute(muted);
    sfx.tick();
  });
}

let toastTimer = 0;
function toast(text) {
  const node = $('#toast');
  node.textContent = text;
  node.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.remove('show'), 2600);
}

for (const button of document.querySelectorAll('.pull')) {
  button.addEventListener('click', () => doPull(Number(button.dataset.count)));
}

async function boot() {
  const muted = loadMuted();
  setMuted(muted);
  renderMute(muted);
  const template = $('#tube-template');
  for (const host of document.querySelectorAll('[data-tube]')) host.append(template.content.cloneNode(true));
  player = loadPlayer();
  route();
  try {
    const response = await fetch('data/cards.json');
    pool = makePool(parseCards(await response.json()));
    if (pool.cards.length === 0) throw new Error('no cards');
  } catch {
    pool = null;
    $('.pull-row').insertAdjacentHTML('afterend', '<p class="fatal">卡池讀不到，喵祖今天休息。請重新整理再試一次。</p>');
    return;
  }
  for (const button of document.querySelectorAll('.pull')) button.disabled = false;
  renderStats();
  renderRates();
  renderTicker();
  renderCredits();
  route();
  document.documentElement.dataset.ready = 'true';
}

boot();
