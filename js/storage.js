// The saved collection. Parses at the boundary and never throws.
import { emptyPlayer, PITY_PULL } from './rules.js';

export const SAVE_KEY = 'cat-gacha:v1';
export const MUTE_KEY = 'cat-gacha:muted';
const VERSION = 1;
const ID = /^[a-z0-9-]+$/;

const isObject = (x) => typeof x === 'object' && x !== null && !Array.isArray(x);
const isCount = (x) => Number.isInteger(x) && x > 0;
const isNonNegInt = (x) => Number.isInteger(x) && x >= 0;

// Missing, corrupt or unknown-version data gives a fresh player. A single bad card entry is
// dropped. Ids that are no longer in cards.json are kept so a later corpus can show them again.
export function parseSave(raw) {
  let data;
  try {
    data = JSON.parse(raw);
  } catch {
    return emptyPlayer();
  }
  if (!isObject(data) || data.v !== VERSION || !isObject(data.cards)) return emptyPlayer();
  const cards = {};
  let drawnTotal = 0;
  for (const [id, entry] of Object.entries(data.cards)) {
    if (!ID.test(id) || !isObject(entry) || !isCount(entry.count)) continue;
    cards[id] = {
      count: entry.count,
      first: Number.isFinite(entry.first) ? entry.first : null,
      last: isNonNegInt(entry.last) ? entry.last : 0,
    };
    drawnTotal += entry.count;
  }
  return {
    totalPulls: isNonNegInt(data.totalPulls) ? Math.max(data.totalPulls, drawnTotal) : drawnTotal,
    pity: isNonNegInt(data.pity) ? Math.min(data.pity, PITY_PULL - 1) : 0,
    cards,
  };
}

export function serializeSave(player) {
  return JSON.stringify({ v: VERSION, ...player });
}

// localStorage itself can throw (disabled storage, private mode, quota).
export function loadPlayer(storage = globalThis.localStorage) {
  try {
    return parseSave(storage.getItem(SAVE_KEY));
  } catch {
    return emptyPlayer();
  }
}

export function savePlayer(player, storage = globalThis.localStorage) {
  try {
    storage.setItem(SAVE_KEY, serializeSave(player));
    return true;
  } catch {
    return false;
  }
}

export function loadMuted(storage = globalThis.localStorage) {
  try {
    return storage.getItem(MUTE_KEY) === '1';
  } catch {
    return false;
  }
}

export function saveMuted(muted, storage = globalThis.localStorage) {
  try {
    storage.setItem(MUTE_KEY, muted ? '1' : '0');
  } catch {
    // The toggle still works for this visit.
  }
}
