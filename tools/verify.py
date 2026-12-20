#!/usr/bin/env python3
"""Drive the site in headless Chromium, save screenshots to shots/, and check behavior.

Run with Playwright for Python installed: python3 tools/verify.py
Exits 1 when a check fails or the console shows an error or warning.
"""
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent
SHOTS = OUT / 'shots'
SAVE_KEY = 'cat-gacha:v1'
RANK = {'N': 0, 'R': 1, 'SR': 2, 'SSR': 3, 'UR': 4}
TELL = {'N': '#a7abb2', 'R': '#6f9fe8', 'SR': '#a77ee6', 'SSR': '#e8bd5c', 'UR': '#fff1cf'}
UR_HEADLINE = '神話親臨！天選之人，快去買樂透！'
UR_EPITHET = '神話 · 萬古唯一'
OLD_LOOK = r'籤|廟|喵祖|燈籠|lantern|ticker|\btube\b|couplet|plaque'
BORROWED = r'Elden|艾爾登|褪色者|Tarnished|Erdtree|黃金樹|賜福|YOU DIED|ENEMY FELLED|Site of Grace'

console = []
results = []


def check(name, ok, detail=''):
    results.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'  ' + str(detail) if detail else ''}", flush=True)


def serve(root):
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()
    proc = subprocess.Popen([sys.executable, '-m', 'http.server', str(port), '--bind', '127.0.0.1'],
                            cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(('127.0.0.1', port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    return proc, f'http://127.0.0.1:{port}/'


def open_page(browser, width, height, **options):
    context = browser.new_context(viewport={'width': width, 'height': height}, **options)
    page = context.new_page()
    page.on('console', lambda m: console.append(f'{m.type}: {m.text}') if m.type in ('error', 'warning') else None)
    page.on('pageerror', lambda e: console.append(f'pageerror: {e}'))
    return context, page


def load(page, url):
    page.goto(url)
    page.wait_for_selector('html[data-ready]')
    page.evaluate('document.fonts.ready.then(() => true)')
    page.evaluate('window.__sameDocument = true')


def chip(row, key):
    return f'.chip[data-row="{row}"][data-key="{key}"]'


def phase(page):
    return page.get_attribute('#stage', 'data-phase')


def wait_phase(page, wanted, timeout=20000):
    page.wait_for_function(f'document.querySelector("#stage").dataset.phase === "{wanted}"', timeout=timeout)


def saved(page):
    return json.loads(page.evaluate(f'localStorage.getItem("{SAVE_KEY}")') or 'null')


def ten_pulls_skipped(page, times):
    for _ in range(times):
        page.click('#pull-10')
        page.keyboard.press('Escape')
        wait_phase(page, 'results')
        page.keyboard.press('Escape')
        wait_phase(page, 'idle')


def find_seed(cards_file, rarity='UR'):
    out = subprocess.run(['node', str(OUT / 'tools/find-seed.mjs'), str(cards_file), rarity],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


STEP_ANIMATIONS = """ms => {
    for (const a of document.getAnimations()) {
        if (a.frozenByCapture) a.currentTime = (a.currentTime ?? 0) + ms;
        else { a.frozenByCapture = true; a.pause(); }
    }
}"""


def capture_sequence(page):
    for old in SHOTS.glob('seq-*.png'):
        old.unlink()
    frames = []
    unloaded_reveals = []
    page.clock.pause_at(page.evaluate('Date.now()') + 50)
    page.click('#pull-10')
    page.evaluate(STEP_ANIMATIONS, 0)
    page.wait_for_timeout(300)  # image decoding runs on real time; let it finish while everything is frozen
    settled_at = None
    for k in range(240):
        if k:
            page.clock.run_for(250)
        page.evaluate(STEP_ANIMATIONS, 250 if k else 0)
        page.screenshot(path=str(SHOTS / f'seq-{k:03d}.png'))
        state = page.evaluate('''() => {
            const stage = document.querySelector('#stage');
            const img = document.querySelector('.stage-card img');
            const back = document.querySelector('.stage-jackpot .jp-card');
            return { phase: stage.dataset.phase, rarity: stage.dataset.rarity || null,
                     imgReady: img ? img.complete && img.naturalWidth > 0 : null,
                     back: back ? +getComputedStyle(back).opacity : 0,
                     tell: getComputedStyle(stage).getPropertyValue('--tell').trim() || null,
                     epithet: document.querySelector('.stage-card .flip-epithet b')?.textContent ?? null,
                     thrones: document.querySelectorAll('.stage-card .throne').length };
        }''')
        frames.append({'t': k * 0.25, **state})
        if state['phase'] == 'reveal' and state['imgReady'] is False:
            unloaded_reveals.append(k)
        if state['phase'] == 'results' and settled_at is None:
            settled_at = k
        if settled_at is not None and k >= settled_at + 6:
            break
    return frames, unloaded_reveals


FRAME_PACING = """() => new Promise(done => {
    const deltas = []; let last = performance.now();
    function frame(now) {
        deltas.push(now - last); last = now;
        if (document.querySelector('#stage').dataset.phase !== 'results') requestAnimationFrame(frame);
        else { deltas.sort((a, b) => a - b);
            const at = q => Math.round(deltas[Math.floor(deltas.length * q)]);
            done({ frames: deltas.length, p50: at(0.5), p95: at(0.95), max: Math.round(deltas.at(-1)) }); }
    }
    requestAnimationFrame(frame);
})"""


def main():
    SHOTS.mkdir(exist_ok=True)
    cards = json.loads((OUT / 'data/cards.json').read_text())['cards']
    ur = find_seed(OUT / 'data/cards.json')
    print(f"UR seed {ur['seed']}: {' '.join(ur['rarities'])}")
    server, base = serve(OUT)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            run_main_checks(browser, base, cards, ur)
            run_reduced_motion(browser, base, ur)
            browser.close()
        run_synthetic_200(cards)
    finally:
        server.terminate()

    failed = [r for r in results if not r[1]]
    print(f'\nchecks: {len(results) - len(failed)} passed, {len(failed)} failed')
    print(f'console errors and warnings: {len(console)}')
    for line in console:
        print('  ' + line)
    print('screenshots: ' + ', '.join(sorted(f.name for f in SHOTS.glob('*.png') if not f.name.startswith('seq-')))
          + f", seq-000..seq-{len(list(SHOTS.glob('seq-*.png'))) - 1:03d}")
    sys.exit(1 if failed or console else 0)


def run_main_checks(browser, base, cards, ur):
    by_id = {c['id']: c for c in cards}

    for width, height in [(1440, 900), (390, 844), (360, 740)]:
        context, page = open_page(browser, width, height)
        load(page, base)
        page.wait_for_timeout(400)
        if width == 360:
            check('no horizontal overflow at 360', not page.evaluate('document.documentElement.scrollWidth > window.innerWidth'))
            context.close()
            continue
        page.screenshot(path=str(SHOTS / f'idle-{width}.png'))
        if width == 1440:
            sources = ''.join(p.read_text() for p in [OUT / 'index.html', OUT / 'css/style.css', *sorted((OUT / 'js').glob('*.js'))])
            old = sorted(set(re.findall(OLD_LOOK, page.content() + sources, re.I)))
            check('no temple, fortune stick, lantern or ticker remains', not old, old)
            borrowed = sorted(set(re.findall(BORROWED, page.content() + sources, re.I)))
            check('no borrowed names or UI text from the game it is styled after', not borrowed, borrowed)
            check('pity counter text', page.inner_text('.pity').replace('\n', ' ').split() == ['距離保底還有', '60', '抽'],
                  page.inner_text('.pity'))
            check('total pulls shown', page.inner_text('#total-pulls') == '0')
            overflow = page.evaluate('document.documentElement.scrollWidth > window.innerWidth')
            check('no horizontal overflow at 1440', not overflow)
        else:
            check('no horizontal overflow at 390', not page.evaluate('document.documentElement.scrollWidth > window.innerWidth'))
        context.close()

    context, page = open_page(browser, 1440, 900)
    context.add_init_script('''(() => { const Real = window.AudioContext; window.__audio = [];
        window.AudioContext = class extends Real { constructor(...a) { super(...a); window.__audio.push(this); } }; })()''')
    load(page, f"{base}?seed={ur['seed']}")
    page.wait_for_timeout(500)
    before = page.evaluate('window.__audio.length')
    page.click('#pull-1')
    page.wait_for_timeout(300)
    after = page.evaluate('window.__audio.map(c => c.state)')
    check('audio starts only after a user gesture', before == 0 and after == ['running'], f'before {before}, after {after}')
    context.close()

    context, page = open_page(browser, 1440, 900)
    load(page, f"{base}?seed={ur['seed']}")
    page.evaluate('() => { window.__pacing = (' + FRAME_PACING + ')(); }')
    page.click('#pull-10')
    pacing = page.evaluate('window.__pacing')
    print(f'real-time frame pacing during the UR ten-pull (headless, software rendering): {pacing}')
    page.keyboard.press('Escape')
    context.close()

    context, page = open_page(browser, 1440, 900)
    load(page, f"{base}?seed={ur['seed']}")
    page.click('#pull-10')
    wait_phase(page, 'jackpot')
    page.wait_for_timeout(300)
    page.keyboard.press('Escape')
    wait_phase(page, 'results')
    page.wait_for_timeout(3500)
    lit = page.evaluate('''() => { const c = document.querySelector('.stage-fx');
        return c.getContext('2d').getImageData(0, 0, c.width, c.height).data.filter((v, i) => i % 4 === 3 && v > 8).length; }''')
    check('skipping the UR moment fires none of its sparks behind the results', lit == 0, f'{lit} lit pixels 3.5 s after the skip')
    context.close()

    context, page = open_page(browser, 1440, 900)
    page.clock.install()
    load(page, f"{base}?seed={ur['seed']}")
    frames, unloaded = capture_sequence(page)
    phases = [f['phase'] for f in frames]
    check('sequence captured as one PNG per 250 ms', len(frames) > 20, f'{len(frames)} frames, {frames[-1]["t"]} s')
    check('sequence passes anticipation, tell, reveal, jackpot, results',
          all(p in phases for p in ['summon', 'omen', 'reveal', 'jackpot', 'results']),
          ' > '.join(dict.fromkeys(phases)))
    check('UR gets its full-screen moment', any(f['phase'] == 'jackpot' and f['rarity'] == 'UR' for f in frames))
    check('the UR card back glows on screen before the flip',
          any(f['phase'] == 'jackpot' and f['rarity'] == 'UR' and f['back'] == 1 for f in frames))
    tells = {f['tell'] for f in frames if f['phase'] == 'omen'}
    check('the tell lights the sigil in the best rarity\'s color', tells == {TELL['UR']}, tells)
    spotlit = [f for f in frames if f['phase'] == 'reveal' and f['rarity'] == 'UR']
    check(f'the UR card is enthroned in light under {UR_EPITHET}',
          len(spotlit) * 0.25 >= 3 and all(f['epithet'] == UR_EPITHET and f['thrones'] == 1 for f in spotlit),
          f"{len(spotlit) * 0.25} s, epithets {sorted({str(f['epithet']) for f in spotlit})}")
    check('cards below SSR get no throne or epithet',
          all(f['epithet'] is None and f['thrones'] == 0 for f in frames if f['phase'] == 'reveal' and f['rarity'] != 'UR'))
    check('every revealed card image was loaded', not unloaded, unloaded or '')
    page.clock.run_for(1500)
    page.evaluate(STEP_ANIMATIONS, 1500)
    page.screenshot(path=str(SHOTS / 'results-1440.png'))
    page.clock.resume()
    page.evaluate('document.getAnimations().forEach(a => a.play())')
    drawn_ids = ur['ids']
    expected_new = len(set(drawn_ids))
    check('results show 10 cards', page.locator('#results-grid > li').count() == 10)
    check('results mark NEW cards', page.locator('#results-grid .badge.new').count() == expected_new,
          f"{page.locator('#results-grid .badge.new').count()} NEW, expected {expected_new}")
    dups = [t for t in page.locator('#results-grid .badge.dup').all_inner_texts()]
    check('results show duplicate counts', len(dups) == 10 - expected_new and all('×' in t for t in dups), dups)
    shown = page.eval_on_selector_all('#results-grid .card-name', 'els => els.map(e => e.textContent)')
    check('results list the drawn cards in order', shown == [by_id[i]['name'] for i in drawn_ids])
    check('a UR pull gets the UR headline', page.inner_text('#results-headline') == UR_HEADLINE,
          page.inner_text('#results-headline'))

    page.keyboard.press('Enter')
    wait_phase(page, 'idle')
    check('Enter on results closes the sequence', phase(page) == 'idle')
    check('closing a ten-pull returns focus to 十連抽', page.evaluate('document.activeElement.id') == 'pull-10',
          page.evaluate('document.activeElement.id || document.activeElement.tagName'))
    page.click('#pull-1')
    page.wait_for_timeout(150)
    before = phase(page)
    page.keyboard.press('Space')
    page.wait_for_timeout(50)
    check('Space advances', phase(page) != before, f'{before} -> {phase(page)}')
    page.keyboard.press('Escape')
    page.wait_for_timeout(50)
    check('Esc skips to results', phase(page) == 'results')
    best = max(page.eval_on_selector_all('#results-grid .card', 'els => els.map(e => e.dataset.rarity)'), key=RANK.get)
    headline = page.inner_text('#results-headline')
    check('the headline follows the best card', page.get_attribute('#results-headline', 'data-rarity') == best
          and headline and (best == 'UR') == (headline == UR_HEADLINE), f'{best}: {headline}')
    page.keyboard.press('Escape')
    page.wait_for_timeout(50)
    check('Esc on results returns to idle', phase(page) == 'idle')
    check('closing a single pull returns focus to 單抽', page.evaluate('document.activeElement.id') == 'pull-1',
          page.evaluate('document.activeElement.id || document.activeElement.tagName'))
    save = saved(page)
    check('total pulls persisted', save['totalPulls'] == 11, save['totalPulls'])
    check('pity counter matches saved pity', page.inner_text('#pity-left') == str(60 - save['pity']),
          f"shown {page.inner_text('#pity-left')}, saved pity {save['pity']}")
    page.locator('#pull-1').focus()
    page.keyboard.press('Tab')
    focus_ring = page.evaluate('getComputedStyle(document.activeElement).outlineStyle')
    check('keyboard focus is visible', focus_ring not in ('none', ''), focus_ring)
    context.close()

    # Playwright sends repeat=true for a key that is already down.
    context, page = open_page(browser, 1440, 900)
    page.clock.install()
    load(page, f'{base}?seed=7')
    page.focus('#pull-10')
    page.keyboard.down('Enter')
    trail = []
    for _ in range(400):
        page.keyboard.down('Enter')
        page.clock.run_for(100)
        trail.append(phase(page))
        if trail[-20:] == ['results'] * 20:
            break
    page.keyboard.up('Enter')
    check('holding Enter through a ten-pull leaves the results open',
          phase(page) == 'results' and saved(page)['totalPulls'] == 10,
          f"{' > '.join(dict.fromkeys(trail))}, saved pulls {saved(page)['totalPulls']}")
    check('results move focus to their title', page.evaluate('document.activeElement.id') == 'results-title',
          page.evaluate('document.activeElement.id || document.activeElement.tagName'))
    context.close()

    context, page = open_page(browser, 1440, 900)
    load(page, f'{base}?seed=7')
    ten_pulls_skipped(page, 3)
    page.click('.tabs a[data-route="collection"]')
    page.wait_for_selector('.view[data-view="collection"]:not([hidden])')
    page.wait_for_timeout(300)
    check('view change keeps the same document', page.evaluate('window.__sameDocument === true'))
    save = saved(page)
    owned_ids = [c['id'] for c in cards if c['id'] in save['cards']]
    check('30 pulls saved', save['totalPulls'] == 30)
    check('overall progress', page.inner_text('#overall-owned') == str(len(owned_ids)) and
          page.inner_text('#overall-total') == str(len(cards)), f'{len(owned_ids)}/{len(cards)}')
    check('grid shows every card', page.locator('#grid > li').count() == len(cards))
    check('owned cards show photo and count', page.locator('#grid .card-button').count() == len(owned_ids)
          and page.locator('#grid .card-button img[loading="lazy"]').count() == len(owned_ids))
    check('missing cards are locked placeholders', page.locator('#grid .card.is-locked').count() == len(cards) - len(owned_ids))
    page.screenshot(path=str(SHOTS / 'collection-1440.png'), full_page=True)
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / 'collection-390.png'), full_page=True)
    check('no horizontal overflow in collection at 390',
          not page.evaluate('document.documentElement.scrollWidth > window.innerWidth'))
    page.set_viewport_size({'width': 1440, 'height': 900})

    def grid_ids():
        return page.eval_on_selector_all('#grid > li', '''els => els.map(li =>
            li.querySelector('.card-button')?.dataset.id ?? li.querySelector('.card-no').textContent)''')

    def grid_numbers():
        return page.eval_on_selector_all('#grid .card-no', 'els => els.map(e => e.textContent)')

    def numbers(keep):
        return [f'No.{i + 1:03d}' for i, c in enumerate(cards) if keep(c)]

    page.click(chip('own', 'owned'))
    check('filter 已擁有', page.locator('#grid > li').count() == len(owned_ids))
    page.click(chip('own', 'missing'))
    check('filter 未擁有', page.locator('#grid > li').count() == len(cards) - len(owned_ids))
    page.click(chip('own', 'all'))
    for rarity in RANK:
        page.click(chip('rarity', rarity))
        want = sum(c['rarity'] == rarity for c in cards)
        if page.locator('#grid > li').count() != want:
            check(f'filter {rarity}', False, f"{page.locator('#grid > li').count()} != {want}")
            break
    else:
        check('filter by each rarity', True)
    wrong = []
    for own in ('owned', 'missing'):
        page.click(chip('own', own))
        for rarity in RANK:
            page.click(chip('rarity', rarity))
            want = numbers(lambda c: c['rarity'] == rarity and (c['id'] in save['cards']) == (own == 'owned'))
            if grid_numbers() != want:
                wrong.append(f'{own}+{rarity}: {grid_numbers()} != {want}')
    pressed = page.eval_on_selector_all('.chip[aria-pressed="true"]', 'els => els.map(e => e.dataset.key)')
    check('ownership and rarity filters combine', not wrong and pressed == ['missing', 'UR', 'no'],
          f"{wrong or 'all 10 pairs match'}, pressed {pressed}")
    page.click(chip('own', 'all'))
    page.click(chip('rarity', 'all'))
    page.click(chip('sort', 'rarity'))
    ranks = page.eval_on_selector_all('#grid .card', 'els => els.map(e => e.dataset.rarity)')
    check('sort 稀有度', all(RANK[a] >= RANK[b] for a, b in zip(ranks, ranks[1:])))
    page.click(chip('sort', 'recent'))
    newest = max(save['cards'].items(), key=lambda kv: kv[1]['last'])[0]
    check('sort 最近獲得', grid_ids()[0] == newest, f'first {grid_ids()[0]}, newest {newest}')
    page.click(chip('sort', 'no'))

    first = owned_ids[0]
    page.click(f'.card-button[data-id="{first}"]')
    page.wait_for_selector('#detail[open]')
    check('detail route', page.evaluate('location.hash') == f'#/collection/{first}')
    card = by_id[first]
    credit = card['credit']
    links = page.eval_on_selector_all('#detail-credit a', 'els => els.map(a => a.getAttribute("href"))')
    check('detail credit links to the source', links == [credit['source']], links)
    text = page.inner_text('#detail-credit')
    check('detail credit names the meme, site and author',
          all(credit[k] in text for k in ('title', 'site', 'author') if k in credit), text)
    check('detail shows count and first-drawn date', page.inner_text('#detail-count') == f"×{save['cards'][first]['count']}"
          and len(page.inner_text('#detail-first')) > 4)
    box = page.locator('.tilt').bounding_box()
    page.mouse.move(box['x'] + box['width'] * 0.5, box['y'] + box['height'] * 0.5)
    page.mouse.move(box['x'] + box['width'] * 0.85, box['y'] + box['height'] * 0.2, steps=6)
    page.wait_for_timeout(250)
    transform = page.eval_on_selector('.tilt', 'e => getComputedStyle(e).transform')
    check('card tilts with the pointer', transform not in ('none', 'matrix(1, 0, 0, 1, 0, 0)'), transform[:40])
    page.screenshot(path=str(SHOTS / 'detail-1440.png'))
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(300)
    page.screenshot(path=str(SHOTS / 'detail-390.png'))
    page.set_viewport_size({'width': 1440, 'height': 900})
    page.go_back()
    page.wait_for_function('!document.querySelector("#detail").open')
    check('back closes the detail', page.evaluate('location.hash') == '#/collection')
    page.go_back()
    page.wait_for_selector('.view[data-view="gacha"]:not([hidden])')
    check('back returns to the gacha view without reload', page.evaluate('window.__sameDocument === true'))

    page.click('.tabs a[data-route="credits"]')
    page.wait_for_selector('.view[data-view="credits"]:not([hidden])')
    page.wait_for_timeout(200)
    page.screenshot(path=str(SHOTS / 'credits-1440.png'), full_page=True)
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(200)
    page.screenshot(path=str(SHOTS / 'credits-390.png'))
    check('no horizontal overflow on the credits page at 390',
          not page.evaluate('document.documentElement.scrollWidth > window.innerWidth'))
    page.set_viewport_size({'width': 1440, 'height': 900})
    listed = page.eval_on_selector_all('#credit-list .credit-site', 'els => els.map(a => a.getAttribute("href"))')
    check('credits list every card with its source', listed == [c['credit']['source'] for c in cards],
          f'{len(listed)} of {len(cards)}')
    check('credits page links owners to issues',
          page.locator('.credits-intro a[href="https://github.com/paramecium5/cat-gacha/issues"]').count() == 1)
    licence = re.findall(r'授權|創用|CC0|CC[ -]?BY|licen[cs]e|公有領域|公眾領域', page.content(), re.I)
    check('no license text remains', not licence, licence)

    page.click('.tabs a[data-route="collection"]')
    page.click('#reset')
    page.wait_for_selector('#confirm[open]')
    page.click('#confirm button[value="cancel"]')
    check('reset cancel keeps the collection', saved(page)['totalPulls'] == 30)
    page.click('#reset')
    page.click('#confirm button[value="reset"]')
    page.wait_for_timeout(100)
    check('reset confirm clears the collection', saved(page)['totalPulls'] == 0 and page.inner_text('#overall-owned') == '0')
    page.click('.tabs a[data-route="gacha"]')
    ten_pulls_skipped(page, 1)
    page.click('.tabs a[data-route="collection"]')
    page.wait_for_selector('.view[data-view="collection"]:not([hidden])')
    owned = page.inner_text('#overall-owned')
    # Chromium clears returnValue on Esc. The spec, which Firefox and Safari follow, closes with no
    # result and keeps the old one, the same as requestClose().
    for name, close in [('a close with no choice', lambda: page.evaluate('document.querySelector("#confirm").requestClose()')),
                        ('Esc', lambda: page.keyboard.press('Escape'))]:
        page.click('#reset')
        page.wait_for_selector('#confirm[open]')
        close()
        page.wait_for_function('!document.querySelector("#confirm").open')
        page.wait_for_timeout(50)
        check(f'{name} after an earlier reset keeps the collection',
              saved(page)['totalPulls'] == 10 and page.inner_text('#overall-owned') == owned,
              f"saved pulls {saved(page)['totalPulls']}, owned {page.inner_text('#overall-owned')} (was {owned})")

    page.click('.topbar .mute')
    page.reload()
    page.wait_for_selector('html[data-ready]')
    check('mute persists', page.get_attribute('.topbar .mute', 'aria-pressed') == 'true'
          and page.get_attribute('.stage .mute', 'aria-pressed') == 'true')

    for raw in ['garbage{', '{"v":99,"totalPulls":5}', '[]', '{"v":1,"cards":{"s01":{"count":-1}},"pity":"x"}']:
        page.evaluate('raw => localStorage.setItem("cat-gacha:v1", raw)', raw)
        page.reload()
        page.wait_for_selector('html[data-ready]')
        if page.inner_text('#total-pulls') != '0':
            check('corrupt save starts fresh', False, raw)
            break
    else:
        check('corrupt save starts fresh', True)
    context.close()


def run_reduced_motion(browser, base, ur):
    context, page = open_page(browser, 1440, 900, reduced_motion='reduce')
    load(page, f"{base}?seed={ur['seed']}")
    start = time.monotonic()
    page.click('#pull-10')
    wait_phase(page, 'jackpot')
    page.wait_for_timeout(300)
    shake = page.eval_on_selector('.stage-quake', 'e => getComputedStyle(e).animationName')
    flash = page.eval_on_selector('.stage-flash', 'e => getComputedStyle(e).display')
    check('reduced motion: no shake', shake == 'none', shake)
    check('reduced motion: no flash', flash == 'none', flash)
    check('reduced motion: same tell text', '神話' in page.inner_text('.stage-caption'), page.inner_text('.stage-caption'))
    nova = page.eval_on_selector('.jp-nova', 'e => getComputedStyle(e).display')
    check('reduced motion: no expanding nova ring', nova == 'none', nova)
    column = float(page.eval_on_selector('.jp-column', 'e => getComputedStyle(e).opacity'))
    page.wait_for_timeout(1700)
    eyes = page.eval_on_selector_all('.jp-eye', 'els => els.map(e => +getComputedStyle(e).opacity)')
    check('reduced motion: the column waits for the burst and the giant eyes leave before the card rises',
          column == 0 and eyes == [0, 0], f'column {column} before the burst, eyes {eyes} after it')
    page.screenshot(path=str(SHOTS / 'reduced-motion-jackpot.png'))
    wait_phase(page, 'reveal')
    page.wait_for_timeout(500)
    still = page.evaluate('''() => [document.querySelector('.stage-card .card-holo'), document.querySelector('.stage-rays')]
        .map((e, i) => getComputedStyle(e, i ? null : '::before').animationName)''')
    check('reduced motion: the sheen and the rays hold still', still == ['none'] * 2 and page.inner_text('.flip-epithet b') == UR_EPITHET, still)
    page.screenshot(path=str(SHOTS / 'reduced-motion-spotlight.png'))
    wait_phase(page, 'results')
    check('reduced motion: shorter sequence', time.monotonic() - start < 13, f'{time.monotonic() - start:.1f} s')
    context.close()


def run_synthetic_200(cards):
    tmp = Path(tempfile.mkdtemp(prefix='cat-gacha-200-'))
    site = tmp / 'site'
    shutil.copytree(OUT, site, ignore=shutil.ignore_patterns('shots', 'tests', 'tools'))
    sample = [c for c in cards if c['rarity'] != 'SSR']
    big = []
    for i in range(200):
        base = sample[i % len(sample)]
        big.append({**base, 'id': f'x{i + 1:03d}', 'name': f"{base['name'][:5]}{i + 1}"})
    (site / 'data/cards.json').write_text(json.dumps({'version': 1, 'cards': big}, ensure_ascii=False))
    server, base_url = serve(site)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context, page = open_page(browser, 1440, 900)
            load(page, f'{base_url}?seed=7')
            ten_pulls_skipped(page, 3)
            page.click('.tabs a[data-route="collection"]')
            page.wait_for_selector('#grid > li')
            check('200 cards: grid shows all', page.locator('#grid > li').count() == 200)
            progress = page.inner_text('#rarity-progress [data-rarity="SSR"] .rp-count')
            page.click(chip('rarity', 'SSR'))
            check('200 cards: a rarity with no cards shows 本池無', progress == '本池無'
                  and page.locator('#grid > li').count() == 0 and '本池無' in page.inner_text('#empty'),
                  f"progress {progress!r}, empty grid says {page.inner_text('#empty')!r}")
            page.click(chip('rarity', 'all'))
            timings = {}
            for row, key in [('own', 'owned'), ('own', 'missing'), ('own', 'all'), ('rarity', 'SR'), ('rarity', 'all')]:
                timings[f'{row}:{key}'] = page.evaluate('''selector => new Promise(done => {
                    const t0 = performance.now();
                    document.querySelector(selector).click();
                    requestAnimationFrame(() => requestAnimationFrame(() => done(Math.round(performance.now() - t0))));
                })''', chip(row, key))
            check('200 cards: filter to next frame under 100 ms', max(timings.values()) < 100, timings)
            scroll = page.evaluate('''() => new Promise(done => {
                const end = document.documentElement.scrollHeight - innerHeight;
                const deltas = []; let last = performance.now(); const t0 = last;
                function frame(now) {
                    deltas.push(now - last); last = now;
                    const p = Math.min(1, (now - t0) / 2500);
                    window.scrollTo(0, end * p);
                    if (p < 1) requestAnimationFrame(frame);
                    else { deltas.sort((a, b) => a - b);
                        done({ frames: deltas.length, p95: Math.round(deltas[Math.floor(deltas.length * 0.95)]),
                               max: Math.round(deltas.at(-1)), over50: deltas.filter(d => d > 50).length }); }
                }
                requestAnimationFrame(frame);
            })''')
            check('200 cards: scroll frames', scroll['p95'] <= 34 and scroll['over50'] <= 2, scroll)
            page.screenshot(path=str(SHOTS / 'collection-200-cards.png'))
            browser.close()
    finally:
        server.terminate()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
