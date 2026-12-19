import { test } from 'node:test';
import assert from 'node:assert/strict';
import { emptyPlayer, makePool, pull, RARITIES, RARITY_INFO, PITY_PULL } from '../js/rules.js';
import { mulberry32 } from '../js/rng.js';

// Three cards per listed rarity, so tests never depend on the shipped corpus.
function poolOf(rarities, perRarity = 3) {
  const cards = rarities.flatMap((r) =>
    Array.from({ length: perRarity }, (_, i) => ({ id: `${r.toLowerCase()}-${i}`, rarity: r })));
  return makePool(cards);
}

const ALL = poolOf(RARITIES);
const isTop = (d) => d.card.rarity === 'SSR' || d.card.rarity === 'UR';

// Fresh player each time, so pity never kicks in and only the rate table is measured.
function observedRates(pool, n, seed) {
  const rng = mulberry32(seed);
  const counts = Object.fromEntries(RARITIES.map((r) => [r, 0]));
  for (let i = 0; i < n; i++) counts[pull(emptyPlayer(), pool, 1, rng, 0).drawn[0].card.rarity] += 1;
  return Object.fromEntries(RARITIES.map((r) => [r, counts[r] / n]));
}

// Tolerance: five standard errors of a binomial proportion at the expected rate.
function assertRates(observed, expected, n) {
  for (const r of RARITIES) {
    const p = expected[r] ?? 0;
    const tolerance = Math.max(5 * Math.sqrt((p * (1 - p)) / n), 1e-9);
    assert.ok(Math.abs(observed[r] - p) <= tolerance,
      `${r}: observed ${observed[r].toFixed(4)}, expected ${p} ± ${tolerance.toFixed(4)}`);
  }
}

const N = 200_000;

test('observed single-pull rates match the contract table within 5 standard errors', () => {
  const expected = Object.fromEntries(RARITIES.map((r) => [r, RARITY_INFO[r].rate]));
  assertRates(observedRates(ALL, N, 1), expected, N);
});

test('cards inside one rarity are picked uniformly', () => {
  const rng = mulberry32(7);
  const hits = {};
  const pool = poolOf(['N'], 4);
  for (let i = 0; i < 40_000; i++) {
    const id = pull(emptyPlayer(), pool, 1, rng, 0).drawn[0].card.id;
    hits[id] = (hits[id] ?? 0) + 1;
  }
  assert.equal(Object.keys(hits).length, 4);
  for (const n of Object.values(hits)) assert.ok(Math.abs(n / 40_000 - 0.25) < 0.01);
});

test('pity fires on exactly the 60th pull without SSR or UR, by single pulls', () => {
  // A constant 0.5 rolls N on a normal pull, so only pity can produce SSR or UR.
  let player = emptyPlayer();
  const tops = [];
  for (let i = 1; i <= 2 * PITY_PULL; i++) {
    const result = pull(player, ALL, 1, () => 0.5, 0);
    player = result.player;
    if (isTop(result.drawn[0])) tops.push(i);
  }
  assert.deepEqual(tops, [60, 120]);
  assert.equal(player.pity, 0);
});

test('pity fires on exactly the 60th pull when it falls inside a ten-pull', () => {
  let player = emptyPlayer();
  const all = [];
  for (let i = 0; i < 6; i++) {
    const result = pull(player, ALL, 10, () => 0.5, 0);
    player = result.player;
    all.push(...result.drawn);
  }
  assert.deepEqual(all.flatMap((d, i) => (isTop(d) ? [i + 1] : [])), [60]);
});

test('the pity counter carries across separate pulls', () => {
  let player = { ...emptyPlayer(), pity: PITY_PULL - 2 };
  let result = pull(player, ALL, 1, () => 0.5, 0);
  assert.equal(result.drawn[0].card.rarity, 'N');
  result = pull(result.player, ALL, 1, () => 0.5, 0);
  assert.ok(isTop(result.drawn[0]));
});

test('over long seeded runs no streak without SSR or UR passes 59, and streaks of 59 end in pity', () => {
  const rng = mulberry32(42);
  let player = emptyPlayer();
  let streak = 0;
  let pityHits = 0;
  for (let i = 0; i < 100_000; i++) {
    const before = player.pity;
    const result = pull(player, ALL, 1, rng, 0);
    player = result.player;
    if (isTop(result.drawn[0])) {
      if (before === PITY_PULL - 1) pityHits += 1;
      streak = 0;
    } else {
      streak += 1;
      assert.ok(streak <= PITY_PULL - 1, `streak reached ${streak}`);
    }
  }
  assert.ok(pityHits > 50, `pity fired ${pityHits} times`);
});

test('every ten-pull has a card of SR or higher', () => {
  const rng = mulberry32(3);
  for (let i = 0; i < 20_000; i++) {
    const { drawn } = pull(emptyPlayer(), ALL, 10, rng, 0);
    assert.equal(drawn.length, 10);
    assert.ok(drawn.some((d) => ['SR', 'SSR', 'UR'].includes(d.card.rarity)), `ten-pull ${i} had no SR+`);
  }
});

test('the tenth card is upgraded to SR or higher when the first nine are below SR', () => {
  const { drawn } = pull(emptyPlayer(), ALL, 10, () => 0.5, 0);
  assert.deepEqual(drawn.slice(0, 9).map((d) => d.card.rarity), Array(9).fill('N'));
  assert.equal(drawn[9].card.rarity, 'SR');
});

test('an empty rarity passes its rate to the nearest lower rarity with cards', () => {
  const pool = poolOf(['N', 'R', 'SR', 'UR']);
  assertRates(observedRates(pool, N, 11), { N: 0.53, R: 0.30, SR: 0.16, UR: 0.01 }, N);
});

test('two empty rarities in a row both pass down to the next filled one', () => {
  const pool = poolOf(['N', 'R', 'UR']);
  assertRates(observedRates(pool, N, 12), { N: 0.53, R: 0.46, UR: 0.01 }, N);
});

test('an empty lowest rarity passes its rate up to the nearest higher rarity with cards', () => {
  const pool = poolOf(['R', 'SR', 'SSR', 'UR']);
  assertRates(observedRates(pool, N, 13), { R: 0.83, SR: 0.12, SSR: 0.04, UR: 0.01 }, N);
});

test('a pool of one rarity always gives that rarity', () => {
  assertRates(observedRates(poolOf(['SSR']), 10_000, 14), { SSR: 1 }, 10_000);
});

test('pity still gives SSR or UR when SSR has no cards', () => {
  const pool = poolOf(['N', 'R', 'SR', 'UR']);
  const player = { ...emptyPlayer(), pity: PITY_PULL - 1 };
  const rng = mulberry32(15);
  for (let i = 0; i < 1000; i++) assert.equal(pull(player, pool, 1, rng, 0).drawn[0].card.rarity, 'UR');
});

test('duplicates are kept and counted, and first-drawn time is kept', () => {
  const pool = poolOf(['N'], 1);
  let result = pull(emptyPlayer(), pool, 1, () => 0.5, 1000);
  assert.deepEqual(result.drawn.map((d) => [d.isNew, d.count]), [[true, 1]]);
  result = pull(result.player, pool, 10, () => 0.5, 2000);
  assert.deepEqual(result.drawn.slice(0, 3).map((d) => [d.isNew, d.count]), [[false, 2], [false, 3], [false, 4]]);
  assert.equal(result.player.cards['n-0'].count, 11);
  assert.equal(result.player.cards['n-0'].first, 1000);
  assert.equal(result.player.totalPulls, 11);
  assert.equal(result.player.cards['n-0'].last, 11);
});

test('pull does not mutate the player it was given', () => {
  const player = emptyPlayer();
  pull(player, ALL, 10, mulberry32(5), 0);
  assert.deepEqual(player, emptyPlayer());
});

test('a seed gives the same pulls every time', () => {
  const ids = (seed) => pull(emptyPlayer(), ALL, 10, mulberry32(seed), 0).drawn.map((d) => d.card.id);
  assert.deepEqual(ids(99), ids(99));
  assert.notDeepEqual(ids(99), ids(100));
});
