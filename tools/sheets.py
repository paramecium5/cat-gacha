"""Numbered contact sheets for reviewing candidates.

Usage:
  python -I tools/sheets.py [OUT] cand   all candidates, small tiles -> review/cand-NN.png
  python -I tools/sheets.py [OUT] short  keys in review/shortlist.txt, from the full
                                         download, with size and sharpness -> review/short-NN.png
  python -I tools/sheets.py [OUT] final  the built cards with id, rarity, name and caption
                                         -> review/final-NN.png

Each sheet set writes an index JSON next to it that maps tile numbers to keys.
Near-identical photos (same dHash within a small distance) are shown once.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, OUT, author_key, full_file, load_json, save_json, thumb_file
from search import COMMONS_CATEGORIES, COMMONS_SEARCHES

FONT = "/home/user/projects/gpss-video/film/public/fonts/NotoSansTC-VF.ttf"
REVIEW = OUT / "review"
REVIEW_PER_AUTHOR = 8


def priority(rec: dict) -> int:
    """Review order of a candidate's best query: Openverse, categories, then searches."""
    order = [f"cat:{c}" for c in COMMONS_CATEGORIES] + [f"search:{q}" for q in COMMONS_SEARCHES]
    return min((-1 if q.startswith("openverse:") else order.index(q) if q in order else len(order))
               for q in rec["queries"])


def font(size: int):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default(size)


def dhash(img: Image.Image) -> int:
    g = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = list(g.getdata())
    return sum(1 << i for i in range(64) if px[(i // 8) * 9 + i % 8] > px[(i // 8) * 9 + i % 8 + 1])


def sharpness(img: Image.Image) -> float:
    """Edge energy at card size: stddev of the edge map of the 720 px version."""
    small = ImageOps.contain(img.convert("L"), (720, 720), Image.Resampling.LANCZOS)
    return ImageStat.Stat(small.filter(ImageFilter.FIND_EDGES)).stddev[0]


def open_rgb(path: Path) -> Image.Image:
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def fetch_all(recs, fn):
    def one(rec):
        try:
            return rec["key"], open_rgb(fn(rec))
        except Exception as e:  # noqa: BLE001 - a bad download just drops that candidate
            print(f"skip {rec['key']}: {e}")
            return rec["key"], None
    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(one, recs))


def render(tiles, prefix: str, tile: int, cols: int, rows: int, lab: int = 22, size: int = 15) -> None:
    """tiles: list of (label, image). Writes review/<prefix>-NN.png."""
    for old in REVIEW.glob(f"{prefix}-*.png"):
        old.unlink()
    f = font(size)
    per = cols * rows
    for s in range(0, len(tiles), per):
        chunk = tiles[s:s + per]
        nrows = (len(chunk) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * tile, nrows * (tile + lab)), "white")
        d = ImageDraw.Draw(sheet)
        for i, (label, img) in enumerate(chunk):
            x, y = (i % cols) * tile, (i // cols) * (tile + lab)
            th = ImageOps.contain(img, (tile - 4, tile - 4), Image.Resampling.LANCZOS)
            sheet.paste(th, (x + (tile - th.width) // 2, y + (tile - th.height) // 2))
            d.multiline_text((x + 3, y + tile), label, fill="black", font=f, spacing=2)
        REVIEW.mkdir(parents=True, exist_ok=True)
        sheet.save(REVIEW / f"{prefix}-{s // per + 1:02d}.png")
    print(f"{len(tiles)} tiles -> {(len(tiles) + per - 1) // per} sheets {prefix}-NN.png")


def cand() -> None:
    recs = sorted(load_json(CACHE / "candidates.json"), key=lambda r: (priority(r), r["key"]))
    per_author: dict = {}
    for r in recs:
        per_author.setdefault(author_key(r["author"]), []).append(r)
    capped = sum(max(0, len(v) - REVIEW_PER_AUTHOR) for v in per_author.values())
    recs = [r for v in per_author.values() for r in v[:REVIEW_PER_AUTHOR]]
    print(f"{capped} candidates over the {REVIEW_PER_AUTHOR}-per-author review cap skipped")
    imgs = fetch_all(recs, thumb_file)
    recs = [r for r in recs if imgs.get(r["key"]) is not None]
    recs.sort(key=lambda r: -max(r["w"], r["h"]))
    kept, hashes = [], []
    for r in recs:
        h = dhash(imgs[r["key"]])
        if any(bin(h ^ o).count("1") <= 6 for o in hashes):
            continue
        hashes.append(h)
        kept.append(r)
    print(f"{len(recs) - len(kept)} near-duplicates hidden")
    kept.sort(key=lambda r: (priority(r), r["key"]))
    save_json(REVIEW / "cand-index.json", [r["key"] for r in kept])
    tiles = [(f"{i + 1} {r['license'].replace('CC ', '')}", imgs[r["key"]]) for i, r in enumerate(kept)]
    render(tiles, "cand", 160, 10, 8, lab=18, size=13)


def short(name: str = "shortlist", prefix: str = "short") -> None:
    by_key = {r["key"]: r for r in load_json(CACHE / "candidates.json")}
    keys = [ln.split("#")[0].strip() for ln in (REVIEW / f"{name}.txt").read_text().splitlines()]
    recs = [by_key[k] for k in keys if k]
    imgs = fetch_all(recs, full_file)
    tiles, index = [], []
    for r in recs:
        img = imgs.get(r["key"])
        if img is None:
            continue
        index.append({"key": r["key"], "w": img.width, "h": img.height, "sharp": round(sharpness(img), 1)})
        small = "SMALL " if max(img.size) < 720 else ""
        tiles.append((f"{len(index)} {small}{max(img.size)}px s{index[-1]['sharp']:.0f} {r['author'][:14]}", img))
    save_json(REVIEW / f"{prefix}-index.json", index)
    render(tiles, prefix, 240, 6, 5)


def final() -> None:
    cards = load_json(OUT / "data" / "cards.json")["cards"]
    tiles = [(f"{c['id']} {c['rarity']} {c['name']}\n{c['caption']}", open_rgb(OUT / c["img"])) for c in cards]
    render(tiles, "final", 300, 5, 4, lab=50, size=18)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not Path(a).is_dir()]
    {"cand": cand, "short": short, "final": final}[args[0]](*args[1:])
