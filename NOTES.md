# 傻眼喵祖廟 notes

## Design concept

The site is a neon Taiwanese temple at night where you 求籤 for ugly cats. A pull shakes the red 籤筒, and that is the anticipation. One stick flies out glowing in the best rarity's color with a fortune grade on it, from 下下籤 to 上上籤. That stick is the tell. A UR batch fakes out first. The stick glows gold as 上籤, then cracks into a rainbow 上上籤 with a flash and a shake. Cards flip one at a time from red 籤紙 backs. An SSR gets a gold 傳說 moment with firecrackers, which is 炫砲 taken literally. A UR gets a blackout, a heartbeat, a flash, and then a grumpy rainbow cat god rising over fireworks and falling 金紙 under the words 神話降臨. Either way the moment ends with the card's back rising over it, glowing and shaking. The card then flips into the spotlight: stronger rays and glow, two marquee ribbons, and a seal stamped on its corner, 大吉 for SSR and 籤王 for UR. It stays there for 2.8 s (SSR) or 3.6 s (UR). Captions use the heavy outlined style of Taiwanese variety-show subtitles, and the reactions are meme lines such as 就這？ and （又是你）.

Escalation lives in one table in `js/machine.js` (phase durations) and in CSS keyed on `data-phase`, `data-best` and `data-rarity`. Higher rarities get longer tells, slower flips, stronger rays, more particles and bigger sounds.

## Alternatives considered and rejected

| Option | Why it lost |
| --- | --- |
| Anime summoning circle with colored meteors | It looks like every other gacha and has no Taiwanese flavor. |
| 夾娃娃機 claw machine | It is very Taiwanese, but a claw cannot scale up to an SSR or UR moment, and ten grabs per ten-pull drag. |
| A full 綜藝節目 TV-show frame | It fights the temple look. Only the subtitle style for captions survived. |
| One long CSS timeline per pull | Skip, advance and waiting for images need explicit states, so the sequence is a state machine with one timer. |
| DOM particles | One canvas draws all fireworks, firecrackers and 金紙 in a single layer, and its loop stops when nothing is alive. |
| Wall-clock screenshots every 250 ms | Headless software rendering made the gaps 300 to 900 ms. The capture now steps a fake clock and the paused CSS animations by exactly 250 ms per frame. |

## The pull sequence state machine

`step(state, event)` in `js/machine.js` is the only place a phase changes. The runner in `js/app.js` (`dispatch`) keeps one timer. Entering a phase with a duration schedules one `TIMEOUT`, and any phase change clears the old timer. The view in `js/stage.js` has one entry per phase in `ENTER`.

| From | Event | To |
| --- | --- | --- |
| `idle` | `PULL` | `summon`, with a new batch number |
| `summon` | `LOADED` for this batch | `summon`, marked ready |
| `summon` | `TIMEOUT` or `ADVANCE` | `omen` when the images are ready, else `stalled` |
| `stalled` | `LOADED` for this batch | `omen` |
| `omen` | `TIMEOUT` or `ADVANCE` | `jackpot` when the first card is SSR or UR, else `reveal` |
| `jackpot` | `TIMEOUT` or `ADVANCE` | `reveal` of the same card, which flips the glowing back into the spotlight |
| `reveal` | `TIMEOUT` or `ADVANCE` | `jackpot` or `reveal` of the next card, or `results` after the last |
| `summon`, `stalled`, `omen`, `jackpot`, `reveal` | `SKIP` | `results` |
| `results` | `ADVANCE` or `CLOSE` | `idle` |
| `results` | `PULL` | `summon` |

Durations in milliseconds: `summon` 1500. `omen` 900 (N), 1000 (R), 1400 (SR), 2000 (SSR), 3000 (UR) by the best card. `jackpot` 3000 (SSR), 4400 (UR). `reveal` 650, 750, 1000, 2800 and 3600 from N to UR. Reduced motion halves every duration.

The spotlight adds no phase. The glowing back is the last part of `jackpot`, and the flip, ribbons and seal are an SSR or UR `reveal`. So `ADVANCE` during the back goes straight to the flip and never skips the card. Two beats inside a phase are shares of its duration, set once in `js/stage.js` and read by CSS as `--tease-at` (0.64 of `jackpot`, when the back takes over) and `--seal-at` (0.2 of the reveal, when the seal lands). The tease and stamp sounds use the same numbers.

Space and Enter send `ADVANCE`. Esc sends `SKIP`, or `CLOSE` on the results screen. Auto-repeat from a held key is ignored, and the results screen focuses its title, not a button, so a held Enter cannot run through the cards or press 收下. A tap on the stage sends `ADVANCE`. A LOADED event from an earlier batch is ignored, so a late image load cannot skip the next pull's tell.

## Code layout

- `js/rules.js` holds the contract rules: rates, empty-rarity redistribution, pity, the ten-pull guarantee and duplicate counts. It has no DOM and no storage, and it takes the random function as an argument.
- `js/storage.js` parses `cat-gacha:v1` at the boundary and never throws. Mute is saved under `cat-gacha:muted`.
- `js/machine.js` holds the sequence state machine and its timing table.
- `js/stage.js` presents each phase. `js/fx.js` draws the particles. `js/audio.js` synthesizes every sound with the Web Audio API.
- `js/app.js` boots the page, routes `#/gacha`, `#/collection`, `#/collection/<id>` and `#/credits`, and renders the views.
- `package.json` only marks the folder as ES modules for `node --test`. It has no dependencies.

## Run the tests and checks

Run these from this folder.

1. Run `node --test tests/` for the 32 unit tests of rules, storage and the state machine.
2. Run `tools/mutate.sh` to break six rules one at a time. Each line must say `caught`.
3. Run `~/.venvs/onetake/bin/python tools/verify.py` to serve the folder, drive it in Chromium, and rewrite `shots/`. It exits with status 1 on a failed check or on any console error or warning.
4. Run `node tools/find-seed.mjs [cards.json] [rarity]` to print the first `?seed=` whose first ten-pull holds that rarity.
5. Run `~/.venvs/onetake/bin/python tools/pacing.py [runs]` to time every frame of the UR ten-pull over several runs. It prints p95 and the share of frames that missed a vsync, for the whole pull and for the UR card's own phases.

Results of the last run on the 12-card sample:

- Unit tests: 32 passed, 0 failed. Mutation check: 6 of 6 caught.
- `tools/verify.py`: 51 checks passed, 0 failed. Console errors and warnings: 0.
- UR ten-pull: seed 12, captured as `shots/seq-000.png` to `shots/seq-075.png`, which is 18.75 s of sequence at 250 ms per frame.
- Real-time frame pacing during that pull in headless Chromium with software rendering: 859 frames, p50 17 ms, p95 33 ms, max 50 ms.
- 200-card copy in a temporary folder: every filter reached the next painted frame in 22 to 33 ms. Scrolling the full grid in 2.5 s gave 151 frames with p95 17 ms and none over 50 ms.
- Screenshots: `idle-1440.png`, `idle-390.png`, `results-1440.png`, `collection-1440.png`, `collection-390.png`, `detail-1440.png`, `detail-390.png`, `reduced-motion-jackpot.png`, `collection-200-cards.png`, and the `seq-*.png` frames.

## Known gaps

- Nobody listened to the sound in this run. The checks prove only that no AudioContext exists before the first click, that one is running after it, and that no sound code throws.
- All frame timings come from headless Chromium without a GPU. No real phone was tested.
- In the storyboard capture, an animation that starts inside a 250 ms step starts at the next frame boundary. Frame times can be off by up to 250 ms.
- The contract does not say what pity does when SSR has no cards. Here rule 2 runs inside the guaranteed set, so pity then always gives UR. When neither SSR nor UR has cards, pity gives the nearest filled rarity below.
- The 全服廣播 ticker invents its winners as a joke. It picks card names from `cards.json`.
- `shots/` holds about 72 MB of PNG frames. Keep it out of the GitHub Pages deploy.
- A drag that starts on the detail card tilts the card instead of scrolling the dialog on touch screens.
