"""Numbered contact sheets for reviewing candidates.

Usage:
  python -I tools/sheets.py [OUT] cand   every usable candidate, small tiles grouped by meme
                                         -> review/cand-NN.png, review/cand-index.json
  python -I tools/sheets.py [OUT] short  keys listed in review/shortlist.txt, large tiles with
                                         size and sharpness -> review/short-NN.png
  python -I tools/sheets.py [OUT] final  the built cards with id, rarity, name and caption
                                         -> review/final-NN.png
  python -I tools/sheets.py [OUT] clips [tid ...]
                                         round 2 candidates from .cache/clips.json grouped by
                                         target, a video at its middle frame
                                         -> review/clips-NN.png, review/clips-index.json
  python -I tools/sheets.py [OUT] strip  each key in review/strip.txt as a row of 8 frames
                                         across the clip, labeled with the time
                                         -> review/strip-NN.png

`cand` drops originals whose long side is under 400 px, write-up images whose
alt text marks them as screenshots of posts or videos, and near-identical
images (same dHash within a small distance; the first in search order stays).
It logs every drop count. Set SHEET_FONT to a CJK font file for Chinese labels.
"""
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, OUT, all_candidates, candidate_image, load_json, load_rgb, save_json

REVIEW = OUT / "review"
MIN_LONG_SIDE = 400
SCREENSHOT_ALT = re.compile(
    r"\b(tweet|twitter|tumblr|reddit|r/|facebook|instagram|tiktok|youtube|video|screenshot|comic|"
    r"chart|post by|comments?|thread|news|article|headline|merch|shirt|plush|toy|book|cover|"
    r"poster|fan ?art|drawing|illustration|animation|cartoon|ai[- ]generated)\b|@", re.I)


def font(size: int):
    path = os.environ.get("SHEET_FONT", "")
    try:
        return ImageFont.truetype(path, size) if path else ImageFont.load_default(size)
    except OSError:
        return ImageFont.load_default(size)


def dhash(img: Image.Image) -> int:
    g = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = list(g.tobytes())
    return sum(1 << i for i in range(64) if px[(i // 8) * 9 + i % 8] > px[(i // 8) * 9 + i % 8 + 1])


def sharpness(img: Image.Image) -> float:
    """Edge energy at card size: stddev of the edge map of the 720 px version."""
    small = ImageOps.contain(img.convert("L"), (720, 720), Image.Resampling.LANCZOS)
    return ImageStat.Stat(small.filter(ImageFilter.FIND_EDGES)).stddev[0]


class Thumb:
    """A downscaled copy for the sheet plus facts about the original."""

    def __init__(self, img: Image.Image, with_sharpness: bool):
        self.size = img.size
        self.sharp = sharpness(img) if with_sharpness else 0.0
        self.img = ImageOps.contain(img, (520, 520), Image.Resampling.LANCZOS)


def fetch_all(recs: list[dict], with_sharpness: bool = False) -> dict:
    """key -> Thumb, or None when the download or decode failed.

    A rec may carry `t`, the time of the video frame to show.
    """
    def one(rec):
        try:
            path = candidate_image(rec, rec.get("t"))
            return rec.get("tile", rec["key"]), Thumb(load_rgb(path), with_sharpness) if path else None
        except Exception as e:  # noqa: BLE001 - a bad file just drops that candidate
            print(f"skip {rec['key']}: {e}")
            return rec.get("tile", rec["key"]), None
    by_host: dict[str, list] = {}
    for r in recs:
        by_host.setdefault(urlsplit(r["url"]).hostname, []).append(r)
    # One worker per host: each host gets its own polite queue and they run side by side.
    with ThreadPoolExecutor(max(1, len(by_host))) as pool:
        parts = pool.map(lambda rs: [one(r) for r in rs], by_host.values())
        return dict(kv for part in parts for kv in part)


def render(tiles, prefix: str, tile: int, cols: int, rows: int, lab: int = 22, size: int = 15) -> None:
    """tiles: list of (label, image). Writes review/<prefix>-NN.png."""
    REVIEW.mkdir(parents=True, exist_ok=True)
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
        sheet.save(REVIEW / f"{prefix}-{s // per + 1:02d}.png")
    print(f"{len(tiles)} tiles -> {(len(tiles) + per - 1) // per} sheets {prefix}-NN.png")


def cand() -> None:
    recs = load_json(CACHE / "candidates.json")
    alt_drop = [r for r in recs if r["note"] != "cover" and SCREENSHOT_ALT.search(r["note"] or "")]
    recs = [r for r in recs if r not in alt_drop]
    imgs = fetch_all(recs)
    failed = [r for r in recs if imgs[r["key"]] is None]
    small = [r for r in recs if imgs[r["key"]] is not None and max(imgs[r["key"]].size) < MIN_LONG_SIDE]
    recs = [r for r in recs if imgs[r["key"]] is not None and max(imgs[r["key"]].size) >= MIN_LONG_SIDE]
    kept, hashes = [], []
    for r in recs:
        h = dhash(imgs[r["key"]].img)
        if any(bin(h ^ o).count("1") <= 5 for o in hashes):
            continue
        hashes.append(h)
        kept.append(r)
    print(f"dropped: {len(alt_drop)} screenshot alt, {len(failed)} failed, {len(small)} under "
          f"{MIN_LONG_SIDE} px, {len(recs) - len(kept)} near-duplicates; {len(kept)} to review")
    save_json(REVIEW / "cand-index.json", [r["key"] for r in kept])
    tiles = [(f"{i + 1} {r['title'][:20]}", imgs[r["key"]].img) for i, r in enumerate(kept)]
    render(tiles, "cand", 195, 8, 7, lab=18, size=13)


def short(name: str = "shortlist", prefix: str = "short") -> None:
    by_key = all_candidates()
    keys = [ln.split("#")[0].strip() for ln in (REVIEW / f"{name}.txt").read_text().splitlines()]
    recs = [by_key[k] for k in keys if k]
    imgs = fetch_all(recs, with_sharpness=True)
    tiles, index = [], []
    for r in recs:
        t = imgs.get(r["key"])
        if t is None:
            continue
        index.append({"key": r["key"], "w": t.size[0], "h": t.size[1], "sharp": round(t.sharp, 1)})
        tiles.append((f"{len(index)} {max(t.size)}px s{t.sharp:.0f} {r.get('tid', r['title'])[:16]}", t.img))
    save_json(REVIEW / f"{prefix}-index.json", index)
    render(tiles, prefix, 260, 6, 5)


def clips(*tids: str) -> None:
    recs = [r for r in load_json(CACHE / "clips.json") if not tids or r["tid"] in tids]
    imgs = fetch_all(recs, with_sharpness=True)
    tiles, index = [], []
    for r in recs:
        t = imgs.get(r["key"])
        if t is None:
            continue
        index.append(r["key"])
        tag = "v" if r.get("video") else r["site"][:3]
        tiles.append((f"{len(index)} {r['tid'][:12]} {tag}\n{t.size[0]}x{t.size[1]} s{t.sharp:.0f}", t.img))
    save_json(REVIEW / "clips-index.json", index)
    render(tiles, "clips", 195, 8, 6, lab=34, size=13)


def strip() -> None:
    by_key = all_candidates()
    keys = [ln.split("#")[0].strip() for ln in (REVIEW / "strip.txt").read_text().splitlines()]
    recs = []
    for k in filter(None, keys):
        r = by_key[k]
        n = 8
        for i in range(n):
            t = round(r.get("duration", 2) * (i + 0.5) / n, 2)
            recs.append(r | {"t": t, "tile": f"{k}@{t}"})
    imgs = fetch_all(recs)
    tiles = [(f"{r['key'][-8:]} t{r['t']}", imgs[r["tile"]].img) for r in recs if imgs.get(r["tile"])]
    render(tiles, "strip", 195, 8, 6, lab=18, size=13)


def final() -> None:
    cards = load_json(OUT / "data" / "cards.json")["cards"]
    tiles = [(f"{c['id']} {c['rarity']} {c['name']}\n{c['caption']}", load_rgb(OUT / c["img"])) for c in cards]
    render(tiles, "final", 300, 5, 4, lab=50, size=18)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not Path(a).is_dir()]
    {"cand": cand, "short": short, "final": final, "clips": clips, "strip": strip}[args[0]](*args[1:])
