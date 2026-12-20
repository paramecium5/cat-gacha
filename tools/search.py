"""Collect cat meme candidates into .cache/candidates.json.

Usage: python -I tools/search.py [OUT]

Sources, in priority order:
  1. Know Your Meme entries for famous cat memes: the seed slugs below, the
     top "cats" child entries by several sort orders, and related entries
     reached from them whose title or tags name a cat. Each entry gives its
     cover image plus the first images in its write-up.
  2. imgflip meme templates from memesearch for cat terms.
  3. Bored Panda roundups of caption-free cat photos.

Pages and images are cached under .cache/, so a rerun is free. Robots rules
are honored: no KYM /search, /page/ or photo-list query paths, and no imgflip
/orig/ or /browse/.
"""
import html
import json
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, get_text, save_json

KYM = "https://knowyourmeme.com"
KYM_SEEDS = [
    "grumpy-cat", "woman-yelling-at-a-cat", "smudge-the-cat", "crying-cat", "huh-cat", "polite-cat",
    "bingus", "big-floppa", "maxwell-the-cat", "pop-cat", "banana-cat", "chipi-chipi-chapa-chapa-cat",
    "happy-happy-happy-cat", "apple-cat", "vibing-cat", "nyan-cat", "keyboard-cat", "longcat",
    "ceiling-cat", "serious-cat", "business-cat", "lil-bub", "maru", "sad-cat", "stare-cat",
    "thumbs-up-crying-cat", "catjam", "oiia-oiia-cat", "i-should-buy-a-boat-cat",
    "persian-cat-room-guardian", "cats-can-have-little-a-salami", "if-it-fits-i-sits", "lolcats",
    "i-can-has-cheezburger", "basement-cat", "monorail-cat", "invisible-bike-cat", "tacgnol",
    "henri-le-chat-noir", "colonel-meow", "hamilton-the-hipster-cat", "venus-the-two-faced-cat",
    "garfi-the-angry-cat", "nala-cat", "oh-long-johnson", "surprised-kitty", "breading",
    "chonk-oh-lawd-he-comin", "cat-thinking", "cat-pointing-and-laughing", "cat-laughing",
    "drooling-cat-crowd-of-drooling-cats", "rigby-the-cat", "bro-the-cat", "coughing-cat",
    "corn-dog-cat", "mr-fresh", "shark-cat", "bongo-cat", "pallas-cat", "blep", "smug-cat",
    "wawa-cat", "silly-cat", "sad-cat-dance", "el-gato", "side-eye-cat", "shocked-cat", "omg-cat",
    "loading-cat", "cat-vibing-to-ievan-polkka", "gigachad-cat", "spinning-cat", "mlem",
    "zoning-out-cat", "kitty-cat-dance", "cat-loaf", "sploot", "uni-the-cat", "jinx-the-cat",
    "screaming-cat", "angry-cat", "scared-cat", "smiling-cat", "cute-cat", "cat-looking-at-camera",
    "hold-up-cat", "nervous-cat", "skeptical-cat", "sleepy-cat", "cat-staring", "oupi-goupi",
    "spaghetti-cat-i-weep-for-the-future", "sophisticated-cat", "dramatic-cat", "surprised-cat",
    "cat-in-a-box", "cat-driving", "hiding-cat", "fat-cat", "cinderblock", "shironeko",
    "maxwell-the-cat-spinning-cat", "chipi-chipi-chapa-chapa-dubidubidu", "oo-ee-a-e-a-cat-remixes",
    "sad-banana-cat", "sad-cat-meowing", "the-body-is-round", "cat-at-door-cat-meows-into-door-camera",
]
KYM_LISTS = [f"{KYM}/memes/cats/children" + q for q in ("", "?sort=views", "?sort=score", "?sort=favorites", "?sort=comments")] + [
    f"{KYM}/editorials/collections/the-real-cats-behind-10-of-the-most-iconic-meme-characters",
    f"{KYM}/editorials/collections/the-best-cat-memes-to-celebrate-internationalcatday",
]
KYM_SKIP = {"kitler", "larry-the-cat", "homophobic-cat-cat-side-eyeing-men-kissing-on-a-laptop"}
KYM_MAX_ENTRIES = 220
KYM_IMAGES_PER_ENTRY = 5
# Video memes whose write-up has no clean still: also scan their top-scored gallery.
KYM_GALLERIES = [
    "huh-cat", "happy-happy-happy-cat", "chipi-chipi-chapa-chapa-dubidubidu", "catjam-vibing-cat",
    "smug-cat", "bingus", "maxwell-the-cat-spinning-cat", "sad-banana-cat", "basement-cat",
    "sad-cat-dance", "oo-ee-a-e-a-cat-remixes", "sad-cat-meowing", "business-cat",
    "cat-vibing-to-street-musicians-ievan-polkka",
]
KYM_GALLERY_TOP = 12
CAT_WORDS = re.compile(r"\b(cats?|kitten|kitty|kitties|catto|floppa|caracal|neko|lolcats?)\b", re.I)

IMGFLIP = "https://imgflip.com"
IMGFLIP_TERMS = {  # term -> result pages to keep; results come most-used first
    "cat": 6, "kitten": 2, "kitty": 1, "cute cat": 1, "sad cat": 1, "angry cat": 1, "scared cat": 1,
    "crying cat": 1, "smiling cat": 1, "staring cat": 1, "grumpy cat": 1, "shocked cat": 1,
    "fat cat": 1, "happy cat": 1,
}

# Named memes: keep only the top results of one page, to fill gaps the broad terms miss.
IMGFLIP_TARGETED = [
    "huh cat", "bingus", "happy happy happy cat", "chipi chipi cat", "apple cat", "vibing cat",
    "maxwell cat", "banana cat", "smug cat", "oiia cat", "basement cat", "pallas cat", "lil bub",
    "maru cat", "keyboard cat", "longcat", "pop cat", "beluga cat", "uni cat", "floppa",
    "white cat table", "mr fresh cat", "hamilton cat", "garfi", "cat jam", "ceiling cat",
    "serious cat", "monorail cat", "limecat", "henri cat", "colonel meow", "sad hamster cat",
]
IMGFLIP_TARGETED_TOP = 4

BOREDPANDA = "https://www.boredpanda.com"
BOREDPANDA_ARTICLES = {"funny-cats-without-context-pics": 4}


def attr(tag: str, name: str) -> str:
    m = re.search(rf'\b{name}=(["\'])(.*?)\1', tag, re.S)
    return html.unescape(m.group(2)) if m else ""


def kym_original(url: str) -> str:
    return re.sub(r"/(photos/images|entries/icons)/[a-z_]+/", r"/\1/original/", url)


def kym_entry(slug: str) -> dict | None:
    page = get_text(f"{KYM}/memes/{slug}")
    if page is None:
        return None
    canon = re.search(r"<link href='https://knowyourmeme\.com/memes/([a-z0-9-]+)' rel='canonical'>", page)
    title = re.search(r"<h1 class='content-title'>\s*(.*?)\s*</h1>", page, re.S)
    views = re.search(r"<dd class='views' title='([\d,]+) Views'", page)
    icon = re.search(r"<meta property='og:image' content='([^']+)'", page) or re.search(
        r"og:image' content='([^']+)'", page)
    tags = [html.unescape(t) for t in re.findall(r'data-tag="([^"]*)"', page)]
    body_start = page.find("<section class='bodycopy'")
    body_end = page.find("section_body recent-videos", body_start)
    body = page[body_start:body_end] if body_start >= 0 else ""
    images, seen = [], set()
    for tag in re.findall(r"<img[^>]+>", body):
        src = attr(tag, "data-src")
        pid = attr(tag, "id").removeprefix("photo_")
        if "/photos/images/" not in src or not pid.isdigit() or pid in seen or "nsfw" in attr(tag, "class"):
            continue
        seen.add(pid)
        images.append({"pid": pid, "url": kym_original(src), "alt": (attr(tag, "alt") or attr(tag, "title"))[:160]})
    related = []
    for m in re.finditer(r'<a[^>]+href="(?:https://knowyourmeme\.com)?/memes/([a-z0-9-]+)"[^>]*>\s*<img[^>]+entries/icons/medium/[^>]+>', page):
        related.append(m.group(1))
    return {
        "slug": canon.group(1) if canon else slug,
        "title": html.unescape(re.sub(r"<[^>]+>", "", title.group(1))).strip() if title else slug,
        "views": int(views.group(1).replace(",", "")) if views else 0,
        "tags": tags,
        "icon": kym_original(icon.group(1)) if icon else "",
        "images": images,
        "related": related,
    }


def is_cat_entry(e: dict) -> bool:
    return bool(CAT_WORDS.search(e["title"])) or any(t.lower() in ("cat", "cats", "kitten", "kitty", "lolcat") for t in e["tags"])


def kym_entries() -> list[dict]:
    queue = list(dict.fromkeys(KYM_SEEDS))
    seeds = set(queue)
    for url in KYM_LISTS:
        page = get_text(url) or ""
        main = page[page.find("entry-grid"):] if "entry-grid" in page else page
        for slug in re.findall(r'href=["\'](?:https://knowyourmeme\.com)?/memes/([a-z0-9-]+)["\']', main):
            if slug not in queue:
                queue.append(slug)
    entries, done = {}, set()
    while queue and len(entries) < KYM_MAX_ENTRIES:
        slug = queue.pop(0)
        if slug in done or slug in KYM_SKIP:
            continue
        done.add(slug)
        e = kym_entry(slug)
        if e is None or e["slug"] in entries or e["slug"] in KYM_SKIP:
            continue
        if slug not in seeds and not is_cat_entry(e):
            continue
        entries[e["slug"]] = e
        print(f"kym {len(entries):3d} {e['views']:>9,} {e['title']}")
        queue += [r for r in e["related"] if r not in done]
    return sorted(entries.values(), key=lambda e: -e["views"])


def kym_candidates(entries: list[dict]) -> list[dict]:
    out = []
    for e in entries:
        source = f"{KYM}/memes/{e['slug']}"
        base = {"site": "Know Your Meme", "title": e["title"], "group": f"kym:{e['slug']}",
                "source": source, "fame": e["views"]}
        if e["icon"]:
            out.append(base | {"key": f"kym:{e['slug']}:icon", "url": e["icon"], "note": "cover"})
        for im in e["images"][:KYM_IMAGES_PER_ENTRY]:
            out.append(base | {"key": f"kym:{e['slug']}:{im['pid']}", "url": im["url"], "note": im["alt"],
                               "source": f"{KYM}/photos/{im['pid']}"})
    return out


def kym_gallery(slug: str, title: str, top: int = KYM_GALLERY_TOP) -> list[dict]:
    """The top-scored images of one KYM entry's photo gallery."""
    page = get_text(f"{KYM}/memes/{slug}/photos?sort=score") or ""
    out, seen = [], set()
    for m in re.finditer(r'href="https://knowyourmeme\.com(?::443)?/photos/(\d+)[^"]*">((?:(?!href=).){0,1500}?)'
                         r'(<img[^>]*data-image="[^"]+"[^>]*>)', page, re.S):
        pid, tag = m.group(1), m.group(3)
        src = attr(tag, "data-image")
        if pid in seen or "/photos/images/" not in src or "nsfw" in attr(tag, "class"):
            continue
        seen.add(pid)
        out.append({"key": f"kym:{slug}:{pid}", "site": "Know Your Meme", "title": title,
                    "group": f"kym:{slug}", "source": f"{KYM}/photos/{pid}", "url": kym_original(src),
                    "note": attr(tag, "alt")[:160], "fame": 0})
        if len(seen) >= top:
            break
    return out


def kym_gallery_candidates(entries: list[dict]) -> list[dict]:
    titles = {e["slug"]: e["title"] for e in entries}
    out = []
    for slug in KYM_GALLERIES:
        found = kym_gallery(slug, titles.get(slug, slug))
        print(f"kym gallery {slug}: {len(found)}")
        out += found
    return out


def imgflip_page(term: str, n: int) -> list[tuple[str, str, str, str]]:
    """(template id, extension, title, page path) for one memesearch result page."""
    q = urllib.parse.urlencode({"q": term} | ({"page": n} if n > 1 else {}))
    page = get_text(f"{IMGFLIP}/memesearch?{q}") or ""
    out = []
    for box in page.split('<div class="mt-box">')[1:]:
        a = re.search(r'<a title="[^"]*" href="(/meme/[^"]+)">(.*?)</a>', box, re.S)
        img = re.search(r'src="//i\.imgflip\.com/4/([0-9a-z]+)\.(jpg|png|gif)"', box)
        if a and img:
            out.append((img.group(1), img.group(2), html.unescape(a.group(2)).strip(), a.group(1)))
    return out + ([("", "", "", "next")] if "Next &rsaquo;" in page else [])


def imgflip_candidates() -> list[dict]:
    found: dict[str, dict] = {}

    def add(results, term):
        for tid, ext, title, path in results:
            if tid in found:
                found[tid]["queries"].append(term)
                continue
            found[tid] = {
                "key": f"if:{tid}", "site": "imgflip", "title": title, "group": f"if:{tid}",
                "source": IMGFLIP + path, "url": f"https://i.imgflip.com/{tid}.{ext}", "note": "",
                "queries": [term],
                # The thumbnail is always .jpg; the full template may be a PNG or GIF.
                "fallback": [f"https://i.imgflip.com/{tid}.{e}" for e in ("png", "gif") if e != ext],
                "fame": 0,
            }

    for term, pages in IMGFLIP_TERMS.items():
        for n in range(1, pages + 1):
            results = imgflip_page(term, n)
            add([r for r in results if r[0]], term)
            if not results or results[-1][3] != "next":
                break
        print(f"imgflip {term!r}: {len(found)} templates")
    for term in IMGFLIP_TARGETED:
        add([r for r in imgflip_page(term, 1) if r[0]][:IMGFLIP_TARGETED_TOP], term)
    print(f"imgflip targeted: {len(found)} templates")
    return list(found.values())


def boredpanda_candidates() -> list[dict]:
    out = []
    for slug, pages in BOREDPANDA_ARTICLES.items():
        seen = set()
        for n in range(1, pages + 1):
            url = f"{BOREDPANDA}/{slug}/" + (f"?page={n}" if n > 1 else "")
            page = get_text(url) or ""
            items = []
            for block in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
                try:
                    doc = json.loads(block)
                except ValueError:
                    continue
                for d in doc if isinstance(doc, list) else [doc]:
                    items += ((d.get("mainEntity") or {}).get("itemListElement") or []) if isinstance(d, dict) else []
            new = 0
            for it in items:
                img = (it.get("image") or {}).get("contentUrl")
                pos = it.get("position")
                if not img or pos in seen:
                    continue
                seen.add(pos)
                new += 1
                out.append({"key": f"bp:{slug}:{pos}", "site": "Bored Panda", "title": "Cats Without Context",
                            "group": f"bp:{slug}", "source": f"{BOREDPANDA}/{slug}/#post{pos}", "url": img,
                            "note": "", "fame": 0})
            print(f"boredpanda {slug} page {n}: {new} new")
            if not new:
                break
    return out


def main() -> None:
    entries = kym_entries()
    save_json(CACHE / "kym-entries.json", entries)
    cands = kym_candidates(entries) + imgflip_candidates() + boredpanda_candidates()
    known = {c["key"] for c in cands}
    cands += [c for c in kym_gallery_candidates(entries) if c["key"] not in known]
    for i, c in enumerate(cands):
        c["order"] = i
    save_json(CACHE / "candidates.json", cands)
    print(f"{len(cands)} candidates from {len(entries)} KYM entries")


if __name__ == "__main__":
    main()
