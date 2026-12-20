"""Collect short-video cat meme candidates into .cache/clips.json.

Usage: python -I tools/clips.py [OUT] [tid ...]

tools/targets.json lists one target per meme with where to look:
  tenor  search terms; the top `top` results of each (default 8) become video
         candidates whose frames are cut from Tenor's MP4 with ffmpeg
  kym    Know Your Meme slugs; the entry's cover and write-up images, its top
         gallery images and the YouTube videos embedded in the write-up
  yt     YouTube video ids; the largest thumbnail YouTube serves
  bili   Bilibili video ids (BV...); the full-size cover of the original post
  img    direct stills, each {"url", "source", "site"}

Every candidate carries `tid`, so the review sheets group by target. Pages and
media are cached under .cache/, so a rerun is free. With tids given, only those
targets are searched and the rest of clips.json is kept.
"""
import json
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, fetch, get_text, load_json, save_json
from search import KYM, kym_entry, kym_gallery

TOOLS = Path(__file__).resolve().parent
TENOR = "https://tenor.com"
MIN_LONG_SIDE = 400
YT_SIZES = ("maxresdefault", "sddefault", "hqdefault")


def tenor_results(term: str) -> list[dict]:
    slug = urllib.parse.quote(re.sub(r"\s+", "-", term.strip().lower()))
    page = get_text(f"{TENOR}/search/{slug}-gifs") or ""
    m = re.search(r'<script id="store-cache" type="text/x-cache"[^>]*>(.*?)</script>', page, re.S)
    if not m:
        return []
    store = json.loads(m.group(1))
    for section in ("gifs", "universal"):
        for key, val in ((store.get(section) or {}).get("search") or {}).items():
            results = (val or {}).get("results") if isinstance(val, dict) else None
            if results:
                return results
    return []


def tenor_candidates(tid: str, term: str, top: int) -> list[dict]:
    out = []
    for r in tenor_results(term):
        mp4 = (r.get("media_formats") or {}).get("mp4") or {}
        if not mp4.get("url") or max(mp4.get("dims") or [0]) < MIN_LONG_SIDE:
            continue
        if len(out) >= top:
            break
        out.append({"key": f"tn:{r['id']}", "tid": tid, "site": "Tenor", "title": r.get("h1_title") or term,
                    "source": r["itemurl"], "url": mp4["url"], "video": True, "dims": mp4.get("dims"),
                    "duration": mp4.get("duration") or 2, "note": (r.get("content_description") or "")[:160],
                    "tags": r.get("tags", [])[:8], "query": term})
    return out


def youtube_candidate(tid: str, vid: str, title: str) -> dict | None:
    """The largest real thumbnail; YouTube serves a 120x90 placeholder for missing sizes."""
    from PIL import Image

    from common import image_file

    for size in YT_SIZES:
        url = f"https://i.ytimg.com/vi/{vid}/{size}.jpg"
        path = image_file(url)
        if path is None:
            continue
        with Image.open(path) as im:
            if im.width > 120:
                return {"key": f"yt:{vid}", "tid": tid, "site": "YouTube", "title": title,
                        "source": f"https://www.youtube.com/watch?v={vid}", "url": url, "note": size}
    return None


def bilibili_candidate(tid: str, bv: str, title: str) -> dict | None:
    source = f"https://www.bilibili.com/video/{bv}/"
    page = get_text(source) or ""
    pic = re.search(r'"pic":"(http[^"]+)"', page)
    url = pic.group(1).replace("\\u002F", "/").replace("http://", "https://") if pic else ""
    if "/bfs/archive/" not in url:
        print(f"  bili {bv}: no cover")
        return None
    if fetch(url, "img") is None:
        return None
    name = re.search(r"<title[^>]*>(.*?)_哔哩哔哩", page)
    return {"key": f"bili:{bv}", "tid": tid, "site": "Bilibili", "title": title, "source": source, "url": url,
            "note": name.group(1)[:80] if name else ""}


def kym_candidates(tid: str, slug: str) -> list[dict]:
    e = kym_entry(slug)
    if e is None:
        print(f"  kym {slug}: no entry")
        return []
    source = f"{KYM}/memes/{e['slug']}"
    base = {"tid": tid, "site": "Know Your Meme", "title": e["title"], "group": f"kym:{e['slug']}"}
    out = []
    if e["icon"]:
        out.append(base | {"key": f"kym:{e['slug']}:icon", "url": e["icon"], "source": source, "note": "cover"})
    for im in e["images"][:8]:
        out.append(base | {"key": f"kym:{e['slug']}:{im['pid']}", "url": im["url"], "note": im["alt"],
                           "source": f"{KYM}/photos/{im['pid']}"})
    out += [c | {"tid": tid} for c in kym_gallery(e["slug"], e["title"], 12)]
    page = get_text(source) or ""
    for vid in dict.fromkeys(re.findall(r"youtube(?:-nocookie)?\.com/embed/([\w-]{11})", page)):
        c = youtube_candidate(tid, vid, e["title"])
        if c:
            out.append(c)
    print(f"  kym {e['slug']}: {len(out)}")
    return out


def target_candidates(t: dict) -> list[dict]:
    tid = t["tid"]
    out = []
    for slug in t.get("kym", []):
        out += kym_candidates(tid, slug)
    for term in t.get("tenor", []):
        found = tenor_candidates(tid, term, t.get("top", 8))
        print(f"  tenor {term!r}: {len(found)}")
        out += found
    for vid in t.get("yt", []):
        c = youtube_candidate(tid, vid, t.get("title", tid))
        if c:
            out.append(c)
    for bv in t.get("bili", []):
        c = bilibili_candidate(tid, bv, t.get("title", tid))
        if c:
            out.append(c)
    for i, im in enumerate(t.get("img", [])):
        if fetch(im["url"], "img") is not None:
            out.append({"key": f"img:{tid}:{i}", "tid": tid, "title": t.get("title", tid), "note": ""} | im)
    return out


def main() -> None:
    targets = json.loads((TOOLS / "targets.json").read_text())
    only = {a for a in sys.argv[1:] if not Path(a).is_dir()}
    old = [c for c in load_json(CACHE / "clips.json", []) if only and c["tid"] not in only]
    found, seen = [], {c["key"] for c in old}
    for t in targets:
        if only and t["tid"] not in only:
            continue
        print(t["tid"])
        for c in target_candidates(t):
            if c["key"] not in seen:
                seen.add(c["key"])
                found.append(c)
    save_json(CACHE / "clips.json", old + found)
    print(f"{len(found)} new candidates, {len(old) + len(found)} in clips.json")


if __name__ == "__main__":
    main()
