// Prints the first ?seed= whose first ten-pull on a fresh collection contains the wanted rarity.
// Usage: node tools/find-seed.mjs [cards.json] [UR]
import { readFileSync } from 'node:fs';
import { emptyPlayer, makePool, pull } from '../js/rules.js';
import { mulberry32 } from '../js/rng.js';

const file = process.argv[2] ?? new URL('../data/cards.json', import.meta.url);
const want = process.argv[3] ?? 'UR';
const cards = JSON.parse(readFileSync(file, 'utf8')).cards;
const pool = makePool(cards);
for (let seed = 1; seed < 1_000_000; seed++) {
  const { drawn } = pull(emptyPlayer(), pool, 10, mulberry32(seed), 0);
  if (drawn.some((d) => d.card.rarity === want)) {
    console.log(JSON.stringify({ seed, rarities: drawn.map((d) => d.card.rarity), ids: drawn.map((d) => d.card.id) }));
    process.exit(0);
  }
}
process.exit(1);
