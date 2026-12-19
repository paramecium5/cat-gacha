# Cat gacha data contract and game rules

This file is the contract between the card corpus (`data/cards.json` plus `img/cards/`) and the website. Both sides build against it. Do not change it. Report a needed change instead.

## Site facts

- The site is served by GitHub Pages at `https://paramecium5.github.io/cat-gacha/`, a subpath. Use relative URLs only.
- It is static. There is no build step and no server. `index.html` sits at the repo root.
- All user-facing text is Traditional Chinese as written in Taiwan, in a playful internet-meme tone.

## `data/cards.json`

```json
{
  "version": 1,
  "cards": [
    {
      "id": "m001",
      "name": "嗆聲貓",
      "caption": "我沒點沙拉，是你在叫",
      "rarity": "UR",
      "img": "img/cards/m001.webp",
      "w": 720,
      "h": 540,
      "focus": "50% 35%",
      "credit": {
        "title": "Smudge the Cat",
        "site": "imgflip",
        "source": "https://imgflip.com/meme/191245022/white-cat-table"
      }
    }
  ]
}
```

| Field | Rule |
| --- | --- |
| `id` | Unique, matches `^[a-z0-9-]+$`. Saved collections key on it, so an id is never renamed or reused. Meme cards use the prefix `m`. The ids `c001` to `c120` belonged to an earlier set and stay retired. |
| `name` | Card title. Unique. At most 8 characters. |
| `caption` | The cat's line. At most 22 characters. |
| `rarity` | One of `N`, `R`, `SR`, `SSR`, `UR`. |
| `img` | Relative path to a WebP file. Its long side is 720 px, or the original's long side when that is smaller, and never under 400 px. |
| `w`, `h` | Pixel size of that file. |
| `focus` | Optional CSS `object-position` used when the card crops the photo. Default `50% 50%`. |
| `credit` | Where the image came from. `title` is the meme's name, `site` is the name of the site it was found on, and `source` is that page's URL. All three are required. `author` is optional and names a known photographer or owner. |

The order of `cards` is the collection order. Card number N on screen is the Nth entry.

The site must work with any number of cards from 10 to 300, and with any mix of rarities, including a rarity that has zero cards.

## Rarities and pull rules

| Key | Label | Pull rate |
| --- | --- | --- |
| `UR` | 神話 | 1% |
| `SSR` | 傳說 | 4% |
| `SR` | 史詩 | 12% |
| `R` | 稀有 | 30% |
| `N` | 普通 | 53% |

1. A pull first rolls a rarity by these rates, then picks a card of that rarity uniformly at random.
2. A rarity with no cards gives its rate to the nearest lower rarity that has cards, or to the nearest higher one when no lower rarity has cards.
3. A ten-pull (十連抽) contains at least one card of SR or higher. When the first nine have none, the tenth is rolled among SR, SSR and UR by their relative rates.
4. Hard pity (保底). The pity counter counts consecutive pulls without SSR or UR. When it reaches 59, the next pull is rolled among SSR and UR by their relative rates (4 to 1). Drawing SSR or UR resets it to 0. The counter persists between visits.
5. Duplicates are kept. Each card stores how many times it was drawn.

## Saved collection

The collection lives in `localStorage` in this browser only. There is no login.

- Key `cat-gacha:v1`. The value carries its own schema version.
- It stores at least the count and first-drawn time per card id, total pulls, and the pity counter.
- Missing, corrupt or unknown-version data starts a fresh collection without an error screen. Counts for ids that are no longer in `cards.json` are kept in storage but not shown.

## Image sources

The images are internet cat memes. Their rights stay with their owners, and the site is non-commercial.

Every card shows its source in its detail view: the meme's name, the author when known, and a link to `source`. The site also has one page, 圖片來源, that lists every card's source. That page says the rights belong to the owners, that the site only resizes and crops the images, and that an owner can ask for removal by opening an issue at https://github.com/paramecium5/cat-gacha/issues.
