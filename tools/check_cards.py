"""Validate data/cards.json and img/cards/ against the data contract.

Usage: python -I tools/check_cards.py [OUT]

Prints counts per rarity and per license. Exits 1 on any failure.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import author_key

OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent

RARITIES = ["UR", "SSR", "SR", "R", "N"]
REQUIRED = {"id", "name", "caption", "rarity", "img", "w", "h", "credit"}
CREDIT = {"title", "author", "license", "licenseUrl", "source"}
LICENSE_URL = [
    (r"CC0 1\.0", "https://creativecommons.org/publicdomain/zero/1.0/"),
    (r"Public Domain Mark 1\.0", "https://creativecommons.org/publicdomain/mark/1.0/"),
    (r"CC (BY|BY-SA) (1\.0|2\.0|2\.5|3\.0|4\.0)(?: ([A-Z]{2}))?", None),
]
FOCUS = re.compile(r"^(\d{1,3})% (\d{1,3})%$")


def license_url(lic: str):
    for pat, url in LICENSE_URL:
        m = re.fullmatch(pat, lic)
        if m and url:
            return url
        if m:
            kind, ver, port = m.groups()
            return f"https://creativecommons.org/licenses/{kind.lower()}/{ver}/" + (f"{port.lower()}/" if port else "")
    return None


def good_url(u) -> bool:
    if not isinstance(u, str) or re.search(r"\s", u):
        return False
    parts = urlsplit(u)
    return parts.scheme in ("http", "https") and bool(parts.netloc) and "." in parts.netloc


def check(doc) -> list[str]:
    errs: list[str] = []
    if doc.get("version") != 1:
        errs.append("version must be 1")
    cards = doc.get("cards")
    if not isinstance(cards, list) or not 10 <= len(cards) <= 300:
        return errs + ["cards must be a list of 10 to 300 entries"]
    ids, names, sources = Counter(), Counter(), Counter()
    for c in cards:
        cid = c.get("id", "?")
        def bad(msg):
            errs.append(f"{cid}: {msg}")
        keys = set(c)
        if REQUIRED - keys:
            bad(f"missing {sorted(REQUIRED - keys)}")
            continue
        if keys - REQUIRED - {"focus"}:
            bad(f"unknown fields {sorted(keys - REQUIRED - {'focus'})}")
        if not isinstance(cid, str) or not re.fullmatch(r"[a-z0-9-]+", cid):
            bad("id must match ^[a-z0-9-]+$")
        ids[cid] += 1
        for field, limit in (("name", 8), ("caption", 22)):
            v = c[field]
            if not isinstance(v, str) or not v.strip() or len(v) > limit or v != v.strip():
                bad(f"{field} must be 1 to {limit} characters without edge spaces, got {v!r}")
        names[c["name"]] += 1
        if c["rarity"] not in RARITIES:
            bad(f"rarity {c['rarity']!r}")
        img = c["img"]
        if not isinstance(img, str) or urlsplit(img).scheme or img.startswith("/") or ".." in img or not img.endswith(".webp"):
            bad(f"img must be a relative .webp path, got {img!r}")
        elif not (OUT / img).is_file():
            bad(f"{img} does not exist")
        else:
            with Image.open(OUT / img) as im:
                if im.format != "WEBP":
                    bad(f"{img} is {im.format}, not WebP")
                if im.size != (c["w"], c["h"]):
                    bad(f"{img} is {im.size}, card says {(c['w'], c['h'])}")
                if max(im.size) != 720:
                    bad(f"{img} long side is {max(im.size)}, not 720")
                if im.mode != "RGB":
                    bad(f"{img} mode {im.mode}")
                meta = {k for k in ("exif", "icc_profile", "xmp") if im.info.get(k)}
                if meta:
                    bad(f"{img} carries metadata {sorted(meta)}")
        if "focus" in c:
            m = FOCUS.fullmatch(str(c["focus"]))
            if not m or int(m.group(1)) > 100 or int(m.group(2)) > 100:
                bad(f"focus {c['focus']!r}")
        cr = c["credit"]
        if not isinstance(cr, dict) or set(cr) != CREDIT:
            bad(f"credit must have exactly {sorted(CREDIT)}")
            continue
        for k in CREDIT:
            if not isinstance(cr[k], str) or not cr[k].strip():
                bad(f"credit.{k} is empty")
        want = license_url(cr["license"])
        if want is None:
            bad(f"license {cr['license']!r} is not on the allowlist")
        elif cr["licenseUrl"] != want:
            bad(f"licenseUrl {cr['licenseUrl']!r} should be {want!r}")
        for k in ("licenseUrl", "source"):
            if not good_url(cr[k]):
                bad(f"credit.{k} is not a well-formed URL: {cr[k]!r}")
        sources[cr["source"]] += 1
    errs += [f"duplicate id {k}" for k, n in ids.items() if n > 1]
    errs += [f"duplicate name {k}" for k, n in names.items() if n > 1]
    errs += [f"duplicate source {k}" for k, n in sources.items() if n > 1]
    return errs


def main() -> int:
    doc = json.loads((OUT / "data" / "cards.json").read_text())
    errs = check(doc)
    cards = doc.get("cards") or []
    rar = Counter(c.get("rarity") for c in cards)
    lic = Counter((c.get("credit") or {}).get("license") for c in cards)
    host = Counter(urlsplit((c.get("credit") or {}).get("source", "")).netloc for c in cards)
    authors = Counter(author_key((c.get("credit") or {}).get("author", "")) for c in cards)
    print(f"{len(cards)} cards")
    print("rarity:  " + "  ".join(f"{r} {rar.get(r, 0)}" for r in RARITIES))
    print("license: " + "  ".join(f"{k} {n}" for k, n in lic.most_common()))
    print("source:  " + "  ".join(f"{k} {n}" for k, n in host.most_common()))
    over = {" ".join(sorted(a)): n for a, n in authors.items() if n > 3}
    if over:
        errs.append(f"more than three photos from one author: {over}")
    for e in errs:
        print("FAIL " + e)
    print("OK" if not errs else f"{len(errs)} failures")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
