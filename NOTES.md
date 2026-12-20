# 九命聖所 notes

## Design concept

The site is a dark sanctum, 九命聖所 (NOVEM · VITAE), where a sleeping cat god keeps watch from a carved sigil: a whiskered cat's eye ringed by nine runes, one for each of a cat's nine lives. The player makes an offering, and the god sends back a meme cat. Every screen treats that cat with complete solemnity. The hall is near-black stone under a pointed arch, with god rays from above, slow fog and drifting embers. Titles use Cinzel and Noto Serif TC with wide letter spacing, and gold and pale light are the only accents.

The pull sequence:

1. **Anticipation (`summon`).** The hall goes dark, dust drifts toward the sigil, the view pushes in, and the nine runes kindle one by one. A low drone swells and then cuts out just before the eye opens.
2. **Tell (`omen`).** The eye opens and floods the hall with the best rarity's light: grey for N, blue for R, violet for SR, gold for SSR, and white-gold with a turning prismatic ring for UR. The pupil also dilates further for each rarity, as a cat's does when it gets excited. A deep impact and a choir chord match the color. The chord goes from a hollow fifth for N to a wide major ninth for UR.
3. **Reveal (`reveal`).** Each card turns over from a stone-backed tablet carved with the sigil. SR and above throw sparks.
4. **SSR (`jackpot`).** Silence and black, then a column of gold light strikes with an impact and a bell, then 傳說降臨 / A LEGEND DESCENDS. The sealed card rises into the column. Next the card turns over, enthroned in light, and 傳說 · 永世留名 is engraved beneath it.
5. **UR (`jackpot`, bigger).** Black and a heartbeat. Two colossal cat eyes open in the dark and their pupils narrow onto the player. Then a white flash, a quake, an expanding prismatic nova, a wider column, a full choir and 神話甦醒 / THE MYTH AWAKENS. The UR card gets 神話 · 萬古唯一.
6. **Results.** 十連結果 under LIBER · FATI, with a headline for the best card in the same deadpan register, NEW and 持有 ×N markers, and the four actions.

The joke lives in the copy. Narration such as 「牠只是路過，順便被你召喚。」, 「眾神表示：嗯。」 and 「（牠又回來了。命運如此。）」 is delivered like scripture. The results headlines run from 只是灰燼。眾神打了個哈欠。 for N to 神話親臨！天選之人，快去買樂透！ for UR.

Every line of rarity-keyed text sits in one table in `js/stage.js`: `TELL`, `REACTIONS`, `EPITHET` and `HEADLINE`. The beat shares inside a phase sit in `BEAT_SHARE`. CSS reads them as `--strike-at`, `--wake-at`, `--burst-at`, `--tease-at` and `--seal-at`, and the sounds take the same numbers. Colors per rarity are custom properties keyed on `data-rarity` and `data-best`.

The sigil, the runes, the whisker motif, the Latin mottos and all the wording are original. The site uses no name, symbol, item, font, music or UI text from the game the user cited. `tools/verify.py` fails if a list of its names and phrases appears in the page or the source.

## Alternatives considered and rejected

| Option | Why it lost |
| --- | --- |
| A great stone gate that grinds open on the tell | A gate is either open or shut, so its only tell channel is the light behind it. The eye gives two channels, light color and pupil size, and it is a cat. |
| A summoning circle of runes on the floor | It reads as every other anime gacha, and a glowing ring is the one shape the brief most clearly rules out. The runes survived as a crescent around the eye. |
| A bell tower that tolls once per rarity step | The tell has to work when muted, and counting tolls is slow. The bell survived as the SSR strike and the epithet sound. |
| A kneeling knight receiving each card | Too close to copying a specific game's presentation, and it competes with the cat for the frame. |
| Giant boss-style banner text for every card | It flattens the escalation. Only SSR and UR get full-screen words. |
| Audio samples | The brief forbids files. A generated impulse response gives the reverb that makes synthesized voices sound like a hall. |

## State machine

`js/machine.js` keeps the same phases, events and transitions. Only the durations changed, to make the motion slow and heavy. Each change is listed below with the old value in brackets.

| Phase | ms |
| --- | --- |
| `summon` | 2200 (1500) |
| `omen` by best rarity | N 1100, R 1200, SR 1600, SSR 2300, UR 3000 (900, 1000, 1400, 2000, 3000) |
| `jackpot` | SSR 3600, UR 5600 (3000, 4400) |
| `reveal` | N 700, R 800, SR 1100, SSR 3000, UR 3800 (650, 750, 1000, 2800, 3600) |

| From | Event | To |
| --- | --- | --- |
| `idle` | `PULL` | `summon`, with a new batch number |
| `summon` | `LOADED` for this batch | `summon`, marked ready |
| `summon` | `TIMEOUT` or `ADVANCE` | `omen` when the images are ready, else `stalled` |
| `stalled` | `LOADED` for this batch | `omen` |
| `omen` | `TIMEOUT` or `ADVANCE` | `jackpot` when the first card is SSR or UR, else `reveal` |
| `jackpot` | `TIMEOUT` or `ADVANCE` | `reveal` of the same card |
| `reveal` | `TIMEOUT` or `ADVANCE` | `jackpot` or `reveal` of the next card, or `results` after the last |
| any running phase | `SKIP` | `results` |
| `results` | `ADVANCE` or `CLOSE` | `idle` |
| `results` | `PULL` | `summon` |

Reduced motion halves every duration. The UR ten-pull takes 23 s at full motion and 10.8 s reduced. The runner in `js/app.js` keeps one timer, a held key acts once, and the results screen focuses its title so a held Enter cannot close it.

## Run the tests and checks

1. `node --test tests/`: 32 unit tests of rules, storage and the state machine.
2. `bash tools/mutate.sh`: breaks six rules one at a time. Each line must say `caught`.
3. `python3 tools/verify.py` with Playwright for Python: drives Chromium, rewrites `shots/`, and exits 1 on a failed check or any console error or warning.
4. `node tools/find-seed.mjs [cards.json] [rarity]`: prints the first `?seed=` whose first ten-pull holds that rarity.

Last run, on the interim 120-card set:

- Unit tests 32 of 32 passed. Mutants 6 of 6 caught.
- `tools/verify.py`: 73 checks passed, 0 failed, 0 console errors or warnings. New checks cover the tell color, the UR throne and epithet, no leftover temple look, no borrowed names, the credits page at 390 px, reduced motion with no quake, flash or nova, the giant eyes leaving under reduced motion, and no sparks firing behind the results after a skip.
- UR ten-pull with seed 12: `shots/seq-000.png` to `shots/seq-092.png`, one frame per 250 ms over 23 s.
- Real-time frame pacing during that pull in headless Chromium with CPU raster, from `tools/pacing.py` over 5 runs: p50 17 ms, p95 17 ms, frames over 20 ms 4.2% (range 4.1 to 4.5). The display compositor drawing quads is the limit, and most slow frames left fall in the UR tell.
- 200-card copy in a temporary folder, from one run: filters reach the next frame in 15 to 64 ms. A full scroll in 2.5 s had p95 17 ms and no frame over 50 ms.
- Screenshots: `idle-1440.png`, `idle-390.png`, `results-1440.png`, `collection-1440.png`, `collection-390.png`, `detail-1440.png`, `detail-390.png`, `credits-1440.png`, `credits-390.png`, `reduced-motion-jackpot.png`, `reduced-motion-spotlight.png`, `collection-200-cards.png`, and the `seq-*.png` frames.

## Known gaps

- Nobody has listened to the sound. The checks prove only that no AudioContext exists before the first click, that one is running after it, and that the sound code throws nothing. Levels, the choir's timbre and the reverb tail need a human ear.
- Only Chromium was driven, and only headless without a GPU. The UR burst stacks a flash, a nova, a column and particles. Check it on a real phone before adding more.
- The storyboard steps a fake clock and paused CSS animations by 250 ms, so an animation that starts inside a step shows up at the next frame boundary.
- The verify run's seed has a UR but no SSR, so only manual runs (seed 1) covered the SSR moment.
- The contract does not say what pity does when SSR has no cards. Rule 2 runs inside the guaranteed set, so pity then always gives UR.
- `shots/` holds about 93 MB of PNG frames and is ignored by git. Keep it out of the deploy.
- On touch screens, a drag that starts on the detail card tilts the card and does not scroll the dialog.
