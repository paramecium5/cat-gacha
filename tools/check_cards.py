"""Validate data/cards.json and img/cards/ against the data contract.

Usage: python -I tools/check_cards.py [OUT]

Prints counts per rarity and per site. Exits 1 on any failure.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent

RARITIES = ["UR", "SSR", "SR", "R", "N"]
REQUIRED = {"id", "name", "caption", "rarity", "img", "w", "h", "credit"}
CREDIT_REQUIRED = {"title", "site", "source"}
CREDIT_OPTIONAL = {"author"}
RETIRED = {f"c{n:03d}" for n in range(1, 121)}
FOCUS = re.compile(r"^(\d{1,3})% (\d{1,3})%$")
LONG_SIDE, MIN_LONG_SIDE = 720, 400


def good_url(u) -> bool:
    if not isinstance(u, str) or re.search(r"\s", u):
        return False
    parts = urlsplit(u)
    return parts.scheme in ("http", "https") and bool(parts.netloc) and "." in parts.netloc


def check_image(c: dict, bad) -> None:
    img = c["img"]
    if not isinstance(img, str) or urlsplit(img).scheme or img.startswith("/") or ".." in img or not img.endswith(".webp"):
        bad(f"img must be a relative .webp path, got {img!r}")
        return
    if not (OUT / img).is_file():
        bad(f"{img} does not exist")
        return
    with Image.open(OUT / img) as im:
        if im.format != "WEBP":
            bad(f"{img} is {im.format}, not WebP")
        if im.size != (c["w"], c["h"]):
            bad(f"{img} is {im.size}, card says {(c['w'], c['h'])}")
        if not MIN_LONG_SIDE <= max(im.size) <= LONG_SIDE:
            bad(f"{img} long side is {max(im.size)}, outside {MIN_LONG_SIDE} to {LONG_SIDE}")
        if im.mode != "RGB":
            bad(f"{img} mode {im.mode}")
        meta = {k for k in ("exif", "icc_profile", "xmp") if im.info.get(k)}
        if meta:
            bad(f"{img} carries metadata {sorted(meta)}")


def check(doc) -> list[str]:
    errs: list[str] = []
    if doc.get("version") != 1:
        errs.append("version must be 1")
    cards = doc.get("cards")
    if not isinstance(cards, list) or not 10 <= len(cards) <= 300:
        return errs + ["cards must be a list of 10 to 300 entries"]
    ids, names, captions = Counter(), Counter(), Counter()
    for c in cards:
        cid = c.get("id", "?")

        def bad(msg, cid=cid):
            errs.append(f"{cid}: {msg}")
        keys = set(c)
        if REQUIRED - keys:
            bad(f"missing {sorted(REQUIRED - keys)}")
            continue
        if keys - REQUIRED - {"focus"}:
            bad(f"unknown fields {sorted(keys - REQUIRED - {'focus'})}")
        if not isinstance(cid, str) or not re.fullmatch(r"[a-z0-9-]+", cid):
            bad("id must match ^[a-z0-9-]+$")
        elif not cid.startswith("m") or cid in RETIRED:
            bad("meme card ids must start with m and never reuse c001 to c120")
        ids[cid] += 1
        for field, limit in (("name", 8), ("caption", 22)):
            v = c[field]
            if not isinstance(v, str) or not v.strip() or len(v) > limit or v != v.strip():
                bad(f"{field} must be 1 to {limit} characters without edge spaces, got {v!r}")
        names[c["name"]] += 1
        captions[c["caption"]] += 1
        if c["rarity"] not in RARITIES:
            bad(f"rarity {c['rarity']!r}")
        check_image(c, bad)
        if "focus" in c:
            m = FOCUS.fullmatch(str(c["focus"]))
            if not m or int(m.group(1)) > 100 or int(m.group(2)) > 100:
                bad(f"focus {c['focus']!r}")
        cr = c["credit"]
        if not isinstance(cr, dict) or CREDIT_REQUIRED - set(cr) or set(cr) - CREDIT_REQUIRED - CREDIT_OPTIONAL:
            bad(f"credit needs {sorted(CREDIT_REQUIRED)} and may add {sorted(CREDIT_OPTIONAL)}")
            continue
        for k in cr:
            if not isinstance(cr[k], str) or not cr[k].strip() or cr[k] != cr[k].strip():
                bad(f"credit.{k} is empty or padded")
        if not good_url(cr["source"]):
            bad(f"credit.source is not a well-formed URL: {cr['source']!r}")
    errs += [f"duplicate id {k}" for k, n in ids.items() if n > 1]
    errs += [f"duplicate name {k}" for k, n in names.items() if n > 1]
    errs += [f"duplicate caption {k}" for k, n in captions.items() if n > 1]
    return errs


def main() -> int:
    doc = json.loads((OUT / "data" / "cards.json").read_text())
    errs = check(doc)
    cards = doc.get("cards") or []
    rar = Counter(c.get("rarity") for c in cards)
    site = Counter((c.get("credit") or {}).get("site") for c in cards)
    print(f"{len(cards)} cards")
    print("rarity: " + "  ".join(f"{r} {rar.get(r, 0)}" for r in RARITIES))
    print("site:   " + "  ".join(f"{k} {n}" for k, n in site.most_common()))
    for e in errs:
        print("FAIL " + e)
    print("OK" if not errs else f"{len(errs)} failures")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
