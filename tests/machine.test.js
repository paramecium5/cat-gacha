import { test } from 'node:test';
import assert from 'node:assert/strict';
import { IDLE, step, duration } from '../js/machine.js';

const drawnOf = (...rarities) => rarities.map((rarity, i) => ({ card: { id: `c${i}`, rarity }, isNew: true, count: 1 }));

// Drives the machine the way the page does: LOADED arrives, then TIMEOUT until it settles.
function run(drawn, { loadFirst = true } = {}) {
  let s = step(IDLE, { type: 'PULL', drawn });
  const trail = [s.phase];
  if (loadFirst) s = step(s, { type: 'LOADED', batch: s.batch });
  for (let guard = 0; s.phase !== 'results' && guard < 50; guard++) {
    s = step(s, { type: s.phase === 'stalled' ? 'LOADED' : 'TIMEOUT', batch: s.batch });
    trail.push(s.phase === 'reveal' || s.phase === 'jackpot' ? `${s.phase}:${s.index}` : s.phase);
  }
  return { s, trail };
}

test('a ten-pull with one UR reveals every card and gives the UR its own full-screen moment', () => {
  const { trail } = run(drawnOf('N', 'R', 'N', 'UR', 'N', 'SR', 'N', 'R', 'N', 'N'));
  assert.deepEqual(trail, ['summon', 'omen', 'reveal:0', 'reveal:1', 'reveal:2', 'jackpot:3', 'reveal:3',
    'reveal:4', 'reveal:5', 'reveal:6', 'reveal:7', 'reveal:8', 'reveal:9', 'results']);
});

test('a single pull goes through anticipation, tell and reveal before results', () => {
  assert.deepEqual(run(drawnOf('R')).trail, ['summon', 'omen', 'reveal:0', 'results']);
});

test('the tell waits for images when the anticipation ends first', () => {
  let s = step(IDLE, { type: 'PULL', drawn: drawnOf('SR') });
  s = step(s, { type: 'TIMEOUT' });
  assert.equal(s.phase, 'stalled');
  assert.equal(step(s, { type: 'LOADED', batch: s.batch }).phase, 'omen');
});

test('a LOADED event from an earlier batch is ignored', () => {
  let s = step(IDLE, { type: 'PULL', drawn: drawnOf('N') });
  s = step(s, { type: 'SKIP' });
  s = step(s, { type: 'PULL', drawn: drawnOf('R') });
  s = step(s, { type: 'TIMEOUT' });
  assert.equal(step(s, { type: 'LOADED', batch: s.batch - 1 }).phase, 'stalled');
});

test('skip jumps to results from every phase of a running sequence', () => {
  const drawn = drawnOf('N', 'SSR', 'N', 'N', 'N', 'N', 'N', 'N', 'N', 'UR');
  let s = step(IDLE, { type: 'PULL', drawn });
  const seen = new Set();
  while (s.phase !== 'results') {
    seen.add(s.phase);
    assert.equal(step(s, { type: 'SKIP' }).phase, 'results', `skip from ${s.phase}`);
    s = step(s, { type: s.phase === 'summon' ? 'TIMEOUT' : s.phase === 'stalled' ? 'LOADED' : 'ADVANCE', batch: s.batch });
  }
  assert.deepEqual([...seen].sort(), ['jackpot', 'omen', 'reveal', 'stalled', 'summon']);
});

test('results close to idle and can start the next pull directly', () => {
  const { s } = run(drawnOf('R'));
  assert.equal(step(s, { type: 'ADVANCE' }).phase, 'idle');
  const again = step(s, { type: 'PULL', drawn: drawnOf('N') });
  assert.equal(again.phase, 'summon');
  assert.equal(again.batch, s.batch + 1);
});

test('events that do not apply leave the state untouched', () => {
  assert.equal(step(IDLE, { type: 'SKIP' }), IDLE);
  assert.equal(step(IDLE, { type: 'TIMEOUT' }), IDLE);
});

test('timing escalates with the best rarity and shrinks under reduced motion', () => {
  const omen = (best) => duration({ ...IDLE, phase: 'omen', best });
  assert.ok(omen('UR') > omen('SSR') && omen('SSR') > omen('SR') && omen('SR') > omen('R'));
  const jackpot = (r) => duration({ ...IDLE, phase: 'jackpot', index: 0, drawn: drawnOf(r) });
  assert.ok(jackpot('UR') > jackpot('SSR'));
  assert.ok(duration({ ...IDLE, phase: 'omen', best: 'UR' }, true) < omen('UR'));
  assert.equal(duration(IDLE), null);
  assert.equal(duration({ ...IDLE, phase: 'results' }), null);
});

