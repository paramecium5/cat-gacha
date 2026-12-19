#!/usr/bin/env python3
"""Real-time frame pacing during the UR ten-pull, over several runs, in headless Chromium.

Run: ~/.venvs/onetake/bin/python tools/pacing.py [runs]
Prints each run's frame times for the whole pull and for the UR card's own phases, then the
median and range of p95 across runs. Headless Chromium rasterizes on the CPU, so the numbers
compare versions of this page on this machine, not phones.
"""
import statistics
import sys

from playwright.sync_api import sync_playwright

from verify import OUT, find_seed, load, open_page, serve

# Records every frame's duration with the phase and rarity on screen, from the click to results.
RECORD = """() => new Promise(done => {
    const stage = document.querySelector('#stage');
    const frames = []; let last = performance.now();
    function frame(now) {
        frames.push({ ms: now - last, phase: stage.dataset.phase, rarity: stage.dataset.rarity || '' });
        last = now;
        if (stage.dataset.phase !== 'results') requestAnimationFrame(frame); else done(frames);
    }
    requestAnimationFrame(frame);
})"""


def p95(values):
    ordered = sorted(values)
    return round(ordered[int(len(ordered) * 0.95)]) if ordered else None


# Frames land on 16.7 ms vsync steps, so p95 can only read 17, 33 or 50. The share of frames
# that missed a vsync moves in finer steps.
def slow_pct(values):
    return round(100 * sum(v > 20 for v in values) / len(values), 1) if values else None


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    ur = find_seed(OUT / 'data/cards.json')
    server, base = serve(OUT)
    rows = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for _ in range(runs):
                context, page = open_page(browser, 1440, 900)
                load(page, f"{base}?seed={ur['seed']}")
                page.evaluate('() => { window.__frames = (' + RECORD + ')(); }')
                page.click('#pull-10')
                frames = page.evaluate('window.__frames')
                context.close()
                ms = [f['ms'] for f in frames]
                ur_card = [f['ms'] for f in frames if f['rarity'] == 'UR' and f['phase'] in ('jackpot', 'reveal')]
                rows.append({'frames': len(ms), 'seconds': round(sum(ms) / 1000, 1), 'p50': round(statistics.median(ms)),
                             'p95': p95(ms), 'max': round(max(ms)), 'slow_pct': slow_pct(ms),
                             'ur_frames': len(ur_card), 'ur_p95': p95(ur_card), 'ur_slow_pct': slow_pct(ur_card)})
                print(rows[-1], flush=True)
            browser.close()
    finally:
        server.terminate()
    for key in ('p95', 'slow_pct', 'ur_p95', 'ur_slow_pct'):
        values = [r[key] for r in rows]
        print(f'{key}: median {statistics.median(values)}, range {min(values)} to {max(values)} over {runs} runs')


if __name__ == '__main__':
    main()
