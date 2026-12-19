// Card markup shared by the reveal, the results screen, the collection grid and the detail view.
import { RARITY_INFO } from './rules.js';

const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = (value) => String(value).replace(/[&<>"']/g, (c) => ESCAPES[c]);

export const cardNo = (card) => `No.${String(card.no).padStart(3, '0')}`;
export const stars = (rarity) => '★'.repeat(RARITY_INFO[rarity].stars);
export const rarityText = (rarity) => `${rarity} ${RARITY_INFO[rarity].label}`;

const top = (card) => `
  <div class="card-top"><span class="card-no">${cardNo(card)}</span>
  <span class="card-rarity"><b>${card.rarity}</b>${RARITY_INFO[card.rarity].label}</span></div>`;

export function cardHTML(card, { lazy = false, alt = '' } = {}) {
  return `<div class="card" data-rarity="${card.rarity}">
    <div class="card-frame"><div class="card-inner">${top(card)}
      <div class="card-photo"><img src="${esc(card.img)}" alt="${esc(alt)}" width="${card.w}" height="${card.h}"
        ${lazy ? 'loading="lazy"' : ''} decoding="async" style="object-position:${esc(card.focus)}"></div>
      <div class="card-stars" aria-label="${RARITY_INFO[card.rarity].stars} 星">${stars(card.rarity)}</div>
      <p class="card-name">${esc(card.name)}</p>
      <p class="card-caption">${esc(card.caption)}</p>
    </div><div class="card-holo" aria-hidden="true"></div></div>
  </div>`;
}

export function lockedCardHTML(card) {
  return `<div class="card is-locked" data-rarity="${card.rarity}">
    <div class="card-frame"><div class="card-inner">${top(card)}
      <div class="card-photo"><span class="lock-mark" aria-hidden="true">?</span></div>
      <div class="card-stars" aria-label="${RARITY_INFO[card.rarity].stars} 星">${stars(card.rarity)}</div>
      <p class="card-name">？？？</p>
      <p class="card-caption">尚未入手</p>
    </div></div>
  </div>`;
}
