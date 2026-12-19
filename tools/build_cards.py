"""Build data/cards.json and img/cards/<id>.webp from tools/picks.json.

Usage: python -I tools/build_cards.py [OUT]

picks.json holds the curated choices: id, source key, name, caption, rarity
and optional focus, in collection order. Credits come from the source APIs;
a pick may set "author" or "title" where the source field is not a clean
credit (instructions or wiki markup instead of a name).
A key missing from .cache/candidates.json is looked up again by its id, so
the build works from picks.json alone. Downloads are cached in .cache/full/.
"""
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageCms, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, OPENVERSE, OUT, api_json, full_file, load_json, save_json, write_atomic
from search import commons_pages, commons_record, openverse_record

LONG_SIDE = 720


def lookup(key: str, known: dict) -> dict:
    if key in known:
        return known[key]
    kind, ident = key.split(":", 1)
    if kind == "wc":
        rec = next((commons_record(p, "pick") for p in commons_pages({"pageids": ident})), None)
    else:
        rec = openverse_record(api_json(f"{OPENVERSE}{ident}/", {}), "pick")
    if rec is None:
        raise SystemExit(f"{key}: no allowed license or size at the source")
    return rec


def to_srgb(img: Image.Image) -> Image.Image:
    icc = img.info.get("icc_profile")
    if icc:
        try:
            src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            img = ImageCms.profileToProfile(img, src, ImageCms.createProfile("sRGB"), outputMode="RGB")
        except (ImageCms.PyCMSError, OSError):
            pass
    return img.convert("RGB")


def card_image(src: Path) -> tuple[bytes, int, int]:
    img = ImageOps.exif_transpose(Image.open(src))
    if img.mode not in ("RGB", "L", "CMYK"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.getchannel("A"))
        img = bg
    img = to_srgb(img)
    if max(img.size) < LONG_SIDE:
        raise SystemExit(f"{src}: long side {max(img.size)} < {LONG_SIDE}")
    scale = LONG_SIDE / max(img.size)
    size = (LONG_SIDE, round(img.height * scale)) if img.width >= img.height else (round(img.width * scale), LONG_SIDE)
    img = img.resize(size, Image.Resampling.LANCZOS)
    clean = Image.frombytes("RGB", img.size, img.tobytes())
    buf = io.BytesIO()
    clean.save(buf, "WEBP", quality=78, method=6)
    return buf.getvalue(), clean.width, clean.height


def main() -> None:
    picks = json.loads((Path(__file__).resolve().parent / "picks.json").read_text())
    known = {r["key"]: r for r in load_json(CACHE / "candidates.json", [])}
    cards = []
    for p in picks:
        rec = lookup(p["key"], known)
        data, w, h = card_image(full_file(rec))
        rel = f"img/cards/{p['id']}.webp"
        write_atomic(OUT / rel, data)
        card = {"id": p["id"], "name": p["name"], "caption": p["caption"], "rarity": p["rarity"],
                "img": rel, "w": w, "h": h}
        if p.get("focus"):
            card["focus"] = p["focus"]
        credit = {k: rec[k] for k in ("title", "author", "license", "licenseUrl", "source")}
        card["credit"] = credit | {k: p[k] for k in ("title", "author") if p.get(k)}
        cards.append(card)
    wanted = {f"{p['id']}.webp" for p in picks}
    for stale in (OUT / "img" / "cards").glob("*.webp"):
        if stale.name not in wanted:
            stale.unlink()
    save_json(OUT / "data" / "cards.json", {"version": 1, "cards": cards})
    print(f"{len(cards)} cards written")


if __name__ == "__main__":
    main()
