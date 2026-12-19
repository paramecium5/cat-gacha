import { atLeast, bestRarity } from './rules.js';

export const IDLE = { phase: 'idle', batch: 0, drawn: [], best: 'N', index: -1, ready: false };

const MS = {
  summon: () => 2200,
  omen: (s) => ({ N: 1100, R: 1200, SR: 1600, SSR: 2300, UR: 3000 })[s.best],
  jackpot: (s) => ({ SSR: 3600, UR: 5600 })[current(s).rarity],
  reveal: (s) => ({ N: 700, R: 800, SR: 1100, SSR: 3000, UR: 3800 })[current(s).rarity],
};

export const current = (s) => s.drawn[s.index]?.card;

export function duration(s, reducedMotion = false) {
  const ms = MS[s.phase]?.(s);
  return ms == null ? null : Math.round(reducedMotion ? ms * 0.5 : ms);
}

const start = (s, e) => ({
  phase: 'summon', batch: s.batch + 1, drawn: e.drawn, best: bestRarity(e.drawn), index: -1, ready: false,
});

const toCard = (s, index) => {
  if (index >= s.drawn.length) return { ...s, phase: 'results' };
  return { ...s, index, phase: atLeast(s.drawn[index].card.rarity, 'SSR') ? 'jackpot' : 'reveal' };
};

const toResults = (s) => ({ ...s, phase: 'results' });
const summonDone = (s) => ({ ...s, phase: s.ready ? 'omen' : 'stalled' });
const loaded = (next) => (s, e) => (e.batch === s.batch ? next({ ...s, ready: true }) : s);
const nextCard = (s) => toCard(s, s.index + 1);
const close = (s) => ({ ...IDLE, batch: s.batch });

const TRANSITIONS = {
  idle: { PULL: start },
  summon: { TIMEOUT: summonDone, ADVANCE: summonDone, LOADED: loaded((s) => s), SKIP: toResults },
  stalled: { LOADED: loaded((s) => ({ ...s, phase: 'omen' })), SKIP: toResults },
  omen: { TIMEOUT: nextCard, ADVANCE: nextCard, SKIP: toResults },
  jackpot: { TIMEOUT: (s) => ({ ...s, phase: 'reveal' }), ADVANCE: (s) => ({ ...s, phase: 'reveal' }), SKIP: toResults },
  reveal: { TIMEOUT: nextCard, ADVANCE: nextCard, SKIP: toResults },
  results: { ADVANCE: close, CLOSE: close, PULL: start },
};

export function step(s, e) {
  const transition = TRANSITIONS[s.phase][e.type];
  return transition ? transition(s, e) : s;
}
