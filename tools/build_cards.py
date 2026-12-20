"""Build data/cards.json and img/cards/<id>.webp from tools/picks.json.

Usage: python -I tools/build_cards.py [OUT]

picks.json holds the curated choices in collection order. Each pick names a
candidate `key` from .cache/candidates.json (search.py) or .cache/clips.json
(clips.py) plus id, rarity, name and caption. Optional fields:
  focus    CSS object-position for the card crop, e.g. "50% 30%"
  crop     [left, top, right, bottom] as fractions of the source, to cut away
           a person, a caption strip or a border before resizing
  frame    frame index for an animated source (default: the middle frame)
  t        seconds into a video candidate (default: its middle)
  green    true to key out a chroma-green background and put the cat on the
           site's dark, softly lit gold backdrop
  bg       background for a transparent source (default: white)
  title    credit title when the source's own title is not the meme's usual name
  author   the photographer or owner, when the source names one
  drawing  true for art rather than a photo; at most 10% of the set
"""
import io
import json
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUT, all_candidates, candidate_image, load_rgb, save_json, write_atomic

LONG_SIDE = 720
MIN_LONG_SIDE = 400


def backdrop(size: tuple[int, int]) -> Image.Image:
    """Dark warm gradient, brightest a little above center, like a lit stage."""
    import numpy as np

    w, h = size
    y, x = np.mgrid[0:h, 0:w]
    d = np.sqrt(((x - w / 2) / w) ** 2 + ((y - h * 0.42) / h) ** 2) / 0.75
    glow = np.clip(1 - d, 0, 1)[..., None] ** 1.6
    dark, warm = np.array([14, 11, 8]), np.array([84, 64, 34])
    return Image.fromarray((dark + (warm - dark) * glow).astype("uint8"), "RGB")


def key_green(img: Image.Image) -> Image.Image:
    """Replace chroma green with backdrop(), with a soft edge and green spill pulled out."""
    import numpy as np
    from PIL import ImageFilter

    a = np.asarray(img).astype(float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    excess = g - np.maximum(r, b)  # how much greener than the other channels
    alpha = 1 - np.clip((excess - 25) / 45, 0, 1)
    soft = np.asarray(Image.fromarray((alpha * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(1.2))) / 255
    a[..., 1] = np.where(excess > 0, np.maximum(r, b) + np.clip(excess, 0, 10), g)  # despill
    bg = np.asarray(backdrop(img.size)).astype(float)
    out = a * soft[..., None] + bg * (1 - soft[..., None])
    return Image.fromarray(out.clip(0, 255).astype("uint8"), "RGB")


def card_image(path: Path, pick: dict) -> tuple[bytes, int, int]:
    img = load_rgb(path, pick.get("frame"), pick.get("bg", "white"))
    if pick.get("crop"):
        l, t, r, b = pick["crop"]
        img = img.crop((round(l * img.width), round(t * img.height), round(r * img.width), round(b * img.height)))
    if pick.get("green"):
        img = key_green(img)
    long_side = max(img.size)
    if long_side < MIN_LONG_SIDE:
        raise SystemExit(f"{pick['id']}: long side {long_side} < {MIN_LONG_SIDE}")
    if long_side > LONG_SIDE:
        scale = LONG_SIDE / long_side
        size = (LONG_SIDE, round(img.height * scale)) if img.width >= img.height else (round(img.width * scale), LONG_SIDE)
        img = img.resize(size, Image.Resampling.LANCZOS)
    clean = Image.frombytes("RGB", img.size, img.tobytes())
    buf = io.BytesIO()
    clean.save(buf, "WEBP", quality=80, method=6)
    return buf.getvalue(), clean.width, clean.height


def main() -> None:
    picks = json.loads((Path(__file__).resolve().parent / "picks.json").read_text())
    known = all_candidates()
    missing = [p["key"] for p in picks if p["key"] not in known]
    if missing:
        raise SystemExit(f"keys not in the candidate pool (run tools/search.py and tools/clips.py): {missing}")
    drawings = sum(1 for p in picks if p.get("drawing"))
    if drawings > len(picks) // 10:
        raise SystemExit(f"{drawings} drawings is over 10% of {len(picks)} cards")
    cards = []
    for p in picks:
        rec = known[p["key"]]
        path = candidate_image(rec, p.get("t"))
        if path is None:
            raise SystemExit(f"{p['id']}: {rec['url']} is gone")
        data, w, h = card_image(path, p)
        rel = f"img/cards/{p['id']}.webp"
        write_atomic(OUT / rel, data)
        card = {"id": p["id"], "name": p["name"], "caption": p["caption"], "rarity": p["rarity"],
                "img": rel, "w": w, "h": h}
        if p.get("focus"):
            card["focus"] = p["focus"]
        card["credit"] = {"title": p.get("title") or rec["title"], "site": rec["site"], "source": rec["source"]}
        if p.get("author"):
            card["credit"]["author"] = p["author"]
        cards.append(card)
    wanted = {f"{p['id']}.webp" for p in picks}
    for stale in (OUT / "img" / "cards").glob("*.webp"):
        if stale.name not in wanted:
            stale.unlink()
    save_json(OUT / "data" / "cards.json", {"version": 1, "cards": cards})
    small = sum(1 for c in cards if max(c["w"], c["h"]) < LONG_SIDE)
    print(f"{len(cards)} cards written, {drawings} drawings, {small} kept at their original size under {LONG_SIDE} px")
    print("rarity: " + "  ".join(f"{k} {n}" for k, n in sorted(Counter(c["rarity"] for c in cards).items())))


if __name__ == "__main__":
    main()
