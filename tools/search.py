"""Collect licensed candidate photos into .cache/candidates.json.

Usage: python -I tools/search.py [OUT]

Sources are Openverse (anonymous, throttled) and Wikimedia Commons. Every API
response is cached under .cache/api/, so a rerun makes no new requests for
queries it already ran. Candidates keep only allowed licenses and originals
whose long side is at least 720 px.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, COMMONS, OPENVERSE, Throttled, api_json, clean_author, parse_license, save_json, strip_html

# Openverse allows only a few anonymous searches a day. The first entry was
# spent on the API probe; the rest run until the first HTTP 429.
OPENVERSE_QUERIES = ["derp cat", "ugly cat"]

COMMONS_CATEGORIES = [
    "Grumpy Cat", "Lil Bub", "Humorous cats", "Surprised cats", "Terrified cats",
    "Cats - mouth open", "Cats with their ears flatten back", "Sad-looking cats",
    "Facial expressions of cats", "Yawning cats", "Cat heads - yawning",
    "Cats sticking out the tongue", "Blep", "Licking cats", "Hissing cats", "Cat teeth",
    "Lolcats", "Wikipedia lolcats", "Photographs of kittens by Harry Whittier Frees",
    "Harry Pointer's Brighton Cats", "Cats wearing costumes", "Cats with headgear",
    "Cats with sunglasses", "Cats wearing ties", "Cats inside human clothes",
    "Cats wearing Christmas costumes", "Cats wearing hats", "Cats wearing top hats",
    "Cats wearing bonnets", "Sphynx (cat)", "Sphynx cat heads", "Portrait photographs of Sphynx cats",
    "Sphynx cat wearing clothes", "Hairless cats wearing clothes", "Elf cats", "Lykoi",
    "Exotic Shorthair cat heads", "Persian cat heads", "Catloaf", "Sleeping cats (catloaf)",
    "Liquid cats", "Supine cats", "Cats lying on backs", "Splooting cats",
    "Cats in boxes", "Cats in cardboard boxes", "Cats in corrugated boxes", "Cats in bags",
    "Cats in sinks", "Wet cats", "Cats in baskets", "Obesity in cats", "Feline obesity",
    "Wikicat on keyboard", "Esotropia in cats", "Strabismus in cats", "Attacking cats",
    "Cats reaching", "Stretching cats",
]

COMMONS_SEARCHES = [
    "funny cat", "derp cat", "ugly cat", "grumpy cat", "angry cat", "cat side eye",
    "cat staring", "cat judging", "chubby cat", "fat cat", "cat costume", "cat flehmen",
    "cat upside down", "cat belly", "cat on keyboard", "screaming cat", "shocked cat",
    "cat blep", "cat tongue", "silly cat", "cat in bag", "cat in box", "annoyed cat",
    "cat glare", "cross-eyed cat", "cat wearing hat",
]

EXTMETA = "LicenseShortName|Artist|ObjectName|Attribution|Restrictions"
IMAGE_MIME = {"image/jpeg", "image/png", "image/webp"}


def commons_record(page: dict, query: str):
    infos = page.get("imageinfo") or []
    if not infos:
        return None
    ii = infos[0]
    if ii.get("mime") not in IMAGE_MIME:
        return None
    meta = ii.get("extmetadata") or {}
    lic = parse_license((meta.get("LicenseShortName") or {}).get("value", ""))
    author = clean_author(strip_html((meta.get("Attribution") or meta.get("Artist") or {}).get("value", "")))
    w, h = ii.get("width") or 0, ii.get("height") or 0
    if not lic or not author or max(w, h) < 720:
        return None
    title = strip_html((meta.get("ObjectName") or {}).get("value", "")) or re.sub(
        r"\.[A-Za-z]+$", "", page["title"].removeprefix("File:"))
    return {
        "key": f"wc:{page['pageid']}",
        "provider": "commons",
        "file": page["title"],
        "title": title,
        "author": author,
        "license": lic[0],
        "licenseUrl": lic[1],
        "source": ii["descriptionurl"],
        "w": w,
        "h": h,
        "url": ii["url"],
        "thumb": ii.get("thumburl") or ii["url"],
        "queries": [query],
    }


def commons_pages(params: dict, max_pages: int = 10):
    base = {
        "action": "query", "format": "json", "formatversion": 2,
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
        "iiextmetadatafilter": EXTMETA, "iiextmetadatalanguage": "en", "iiurlwidth": 330,
    }
    cont: dict = {}
    for _ in range(max_pages):
        r = api_json(COMMONS, {**base, **params, **cont})
        yield from (r.get("query") or {}).get("pages", [])
        if "continue" not in r:
            return
        cont = r["continue"]


def flickr_thumb(url: str) -> str:
    m = re.match(r"^(https://live\.staticflickr\.com/\d+/\d+_[0-9a-f]+)(?:_([a-z]))?\.jpg$", url)
    return f"{m.group(1)}_n.jpg" if m and m.group(2) != "o" else url


def openverse_record(r: dict, query: str):
    if r.get("mature"):
        return None
    lic_name = {"by": "CC BY", "by-sa": "CC BY-SA", "cc0": "CC0", "pdm": "Public Domain Mark"}.get(r.get("license"))
    lic = parse_license(f"{lic_name} {r.get('license_version') or ''}".strip()) if lic_name else None
    w, h = r.get("width") or 0, r.get("height") or 0
    if not lic or not r.get("creator") or (w and h and max(w, h) < 720):
        return None
    return {
        "key": f"ov:{r['id']}",
        "provider": r.get("source") or r.get("provider"),
        "title": r.get("title") or "Untitled",
        "author": r["creator"],
        "license": lic[0],
        "licenseUrl": lic[1],
        "source": r["foreign_landing_url"],
        "w": w,
        "h": h,
        "url": r["url"],
        "thumb": flickr_thumb(r["url"]),
        "queries": [query],
    }


def main() -> None:
    cands: dict[str, dict] = {}
    wiki_ids: dict[str, str] = {}

    def add(rec):
        if rec is None:
            return
        old = cands.get(rec["key"])
        if old:
            old["queries"] = sorted(set(old["queries"]) | set(rec["queries"]))
        else:
            cands[rec["key"]] = rec

    for q in OPENVERSE_QUERIES:
        try:
            r = api_json(OPENVERSE, {"q": q, "license": "by,by-sa,cc0,pdm", "page_size": 20})
        except Throttled:
            print(f"openverse throttled at {q!r}, stopping openverse")
            break
        for item in r.get("results", []):
            m = re.search(r"curid=(\d+)", item.get("foreign_landing_url") or "")
            if item.get("source") == "wikimedia" and m:
                wiki_ids[m.group(1)] = f"openverse:{q}"
            else:
                add(openverse_record(item, f"openverse:{q}"))

    for cat in COMMONS_CATEGORIES:
        for p in commons_pages({"generator": "categorymembers", "gcmtitle": f"Category:{cat}",
                                "gcmtype": "file", "gcmlimit": 50}):
            add(commons_record(p, f"cat:{cat}"))
        print(f"cat {cat}: {len(cands)} total")

    for q in COMMONS_SEARCHES:
        try:
            for p in commons_pages({"generator": "search", "gsrsearch": f"{q} filetype:bitmap",
                                    "gsrnamespace": 6, "gsrlimit": 40}, max_pages=1):
                add(commons_record(p, f"search:{q}"))
        except RuntimeError as e:
            print(f"search {q}: skipped, {e}")
            continue
        print(f"search {q}: {len(cands)} total")

    ids = sorted(wiki_ids)
    for i in range(0, len(ids), 40):
        for p in commons_pages({"pageids": "|".join(ids[i:i + 40])}):
            add(commons_record(p, wiki_ids[str(p["pageid"])]))

    out = sorted(cands.values(), key=lambda c: c["key"])
    save_json(CACHE / "candidates.json", out)
    print(f"{len(out)} candidates")


if __name__ == "__main__":
    main()
