// Game rules from CONTRACT.md. Pure: no DOM, no storage, randomness is injected.

export const RARITIES = ['N', 'R', 'SR', 'SSR', 'UR']; // lowest first

export const RARITY_INFO = {
  N: { label: '普通', rate: 0.53, stars: 1 },
  R: { label: '稀有', rate: 0.30, stars: 2 },
  SR: { label: '史詩', rate: 0.12, stars: 3 },
  SSR: { label: '傳說', rate: 0.04, stars: 4 },
  UR: { label: '神話', rate: 0.01, stars: 5 },
};

export const PITY_PULL = 60; // the 60th pull in a row without SSR or UR is guaranteed
export const TEN_PULL = 10;

const SR_UP = ['SR', 'SSR', 'UR'];
const SSR_UP = ['SSR', 'UR'];

export const rank = (rarity) => RARITIES.indexOf(rarity);
export const atLeast = (rarity, floor) => rank(rarity) >= rank(floor);

export function emptyPlayer() {
  return { totalPulls: 0, pity: 0, cards: {} };
}

export function makePool(cards) {
  const byRarity = Object.fromEntries(RARITIES.map((r) => [r, []]));
  for (const card of cards) byRarity[card.rarity].push(card);
  return { cards, byRarity };
}

// Rule 2, applied inside the set being rolled: an empty rarity gives its rate to the nearest
// lower rarity in the set that has cards, else the nearest higher one. When no rarity in the
// set has cards, the guarantee cannot be met and the rates go to the nearest filled rarity overall.
export function rarityWeights(pool, allowed = RARITIES) {
  const filledIn = (list) => list.filter((r) => pool.byRarity[r].length > 0);
  const filled = filledIn(allowed).length ? filledIn(allowed) : filledIn(RARITIES);
  const weights = {};
  for (const r of allowed) {
    const lower = filled.filter((f) => rank(f) <= rank(r)).at(-1);
    const target = lower ?? filled.find((f) => rank(f) > rank(r));
    weights[target] = (weights[target] ?? 0) + RARITY_INFO[r].rate;
  }
  return weights;
}

export function rollRarity(pool, rng, allowed = RARITIES) {
  const weights = rarityWeights(pool, allowed);
  const entries = RARITIES.filter((r) => weights[r] > 0);
  const total = entries.reduce((sum, r) => sum + weights[r], 0);
  let x = rng() * total;
  for (const r of entries) {
    x -= weights[r];
    if (x < 0) return r;
  }
  return entries.at(-1);
}

// Draws `count` cards for `player`. Returns the next player state and what was drawn, in order.
// `drawn[i].count` is the copies owned right after that draw, so a duplicate inside one batch counts up.
export function pull(player, pool, count, rng, now) {
  let { totalPulls, pity } = player;
  const cards = { ...player.cards };
  const drawn = [];
  for (let i = 0; i < count; i++) {
    const tenthWithoutSR = count === TEN_PULL && i === TEN_PULL - 1
      && !drawn.some((d) => atLeast(d.card.rarity, 'SR'));
    const allowed = pity >= PITY_PULL - 1 ? SSR_UP : tenthWithoutSR ? SR_UP : RARITIES;
    const rarity = rollRarity(pool, rng, allowed);
    const list = pool.byRarity[rarity];
    const card = list[Math.floor(rng() * list.length)];
    totalPulls += 1;
    pity = atLeast(rarity, 'SSR') ? 0 : pity + 1;
    const prev = cards[card.id];
    cards[card.id] = { count: (prev?.count ?? 0) + 1, first: prev?.first ?? now, last: totalPulls };
    drawn.push({ card, isNew: !prev, count: cards[card.id].count });
  }
  return { player: { totalPulls, pity, cards }, drawn };
}

export function bestRarity(drawn) {
  return drawn.reduce((best, d) => (rank(d.card.rarity) > rank(best) ? d.card.rarity : best), 'N');
}

export function pullsToPity(player) {
  return Math.max(1, PITY_PULL - player.pity);
}
