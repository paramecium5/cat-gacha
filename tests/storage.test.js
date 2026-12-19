import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseSave, serializeSave, loadPlayer, savePlayer, loadMuted, saveMuted, SAVE_KEY } from '../js/storage.js';
import { emptyPlayer } from '../js/rules.js';

function memoryStorage(initial = {}) {
  const data = { ...initial };
  return {
    getItem: (k) => (k in data ? data[k] : null),
    setItem: (k, v) => { data[k] = String(v); },
    data,
  };
}

const brokenStorage = {
  getItem() { throw new Error('denied'); },
  setItem() { throw new Error('quota'); },
};

test('a saved player loads back unchanged', () => {
  const player = { totalPulls: 12, pity: 7, cards: { s01: { count: 3, first: 1700000000000, last: 12 } } };
  const storage = memoryStorage();
  assert.equal(savePlayer(player, storage), true);
  assert.deepEqual(loadPlayer(storage), player);
  assert.equal(JSON.parse(storage.data[SAVE_KEY]).v, 1);
});

test('missing, corrupt or unknown-version data starts fresh without throwing', () => {
  const inputs = [null, undefined, '', 'not json', '{', '[]', '42', 'null', '"text"',
    '{"v":2,"totalPulls":5,"pity":1,"cards":{}}', '{"totalPulls":5,"cards":{}}', '{"v":1,"cards":"x"}',
    '{"v":1,"cards":[1,2]}'];
  for (const raw of inputs) assert.deepEqual(parseSave(raw), emptyPlayer(), `input ${raw}`);
});

test('bad card entries are dropped and good ones kept', () => {
  const raw = JSON.stringify({ v: 1, totalPulls: 9, pity: 3, cards: {
    good: { count: 2, first: 5, last: 4 },
    zero: { count: 0, first: 5 },
    text: { count: '3' },
    'Bad Id': { count: 1 },
    nested: 'nope',
    nofirst: { count: 1 },
  } });
  const player = parseSave(raw);
  assert.deepEqual(Object.keys(player.cards).sort(), ['good', 'nofirst']);
  assert.deepEqual(player.cards.nofirst, { count: 1, first: null, last: 0 });
});

test('ids that are not in the current card list are kept', () => {
  const raw = serializeSave({ totalPulls: 1, pity: 1, cards: { 'retired-cat': { count: 1, first: 1, last: 1 } } });
  assert.equal(parseSave(raw).cards['retired-cat'].count, 1);
});

test('out-of-range counters are repaired', () => {
  const player = parseSave(JSON.stringify({ v: 1, totalPulls: -4, pity: 999, cards: { a: { count: 5, first: 1, last: 1 } } }));
  assert.equal(player.pity, 59);
  assert.equal(player.totalPulls, 5);
  assert.equal(parseSave(JSON.stringify({ v: 1, totalPulls: 3, pity: 1.5, cards: {} })).pity, 0);
});

test('a __proto__ key cannot change the prototype of the card map', () => {
  const player = parseSave('{"v":1,"totalPulls":1,"pity":0,"cards":{"__proto__":{"count":1}}}');
  assert.equal(Object.getPrototypeOf(player.cards), Object.prototype);
  assert.deepEqual(Object.keys(player.cards), []);
});

test('storage that throws gives a fresh player and a failed save, never an exception', () => {
  assert.deepEqual(loadPlayer(brokenStorage), emptyPlayer());
  assert.equal(savePlayer(emptyPlayer(), brokenStorage), false);
  assert.equal(loadMuted(brokenStorage), false);
  assert.doesNotThrow(() => saveMuted(true, brokenStorage));
});

test('the mute choice persists', () => {
  const storage = memoryStorage();
  assert.equal(loadMuted(storage), false);
  saveMuted(true, storage);
  assert.equal(loadMuted(storage), true);
  saveMuted(false, storage);
  assert.equal(loadMuted(storage), false);
});
