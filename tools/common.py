"""Shared paths, cached HTTP and license parsing for the cat card corpus tools.

Every script takes OUT as an optional first argument. Without it, OUT is the
parent of this tools/ folder, so the scripts keep working after a copy.
"""
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "cat-gacha-builder/0.1"
OPENVERSE = "https://api.openverse.org/v1/images/"
COMMONS = "https://commons.wikimedia.org/w/api.php"


def out_dir() -> Path:
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_dir():
        return Path(sys.argv[1]).resolve()
    return Path(__file__).resolve().parent.parent


OUT = out_dir()
CACHE = OUT / ".cache"


class Throttled(Exception):
    pass


_last_call: dict[str, float] = {}
MIN_INTERVAL = {"api.openverse.org": 1.5, "commons.wikimedia.org": 0.5}


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def http_get(url: str) -> bytes:
    host = urllib.parse.urlsplit(url).hostname or ""
    wait = MIN_INTERVAL.get(host, 0.2) - (time.monotonic() - _last_call.get(host, 0.0))
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            _last_call[host] = time.monotonic()
            return data
        except urllib.error.HTTPError as e:
            _last_call[host] = time.monotonic()
            if e.code == 429:
                wait = int(e.headers.get("retry-after") or 0) if str(e.headers.get("retry-after") or "").isdigit() else 0
                if host == "api.openverse.org" or wait > 60:
                    raise Throttled(f"{url} (retry after {wait}s)") from e
                time.sleep(max(wait, 10 * (attempt + 1)))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"giving up on {url}")


def build_url(base: str, params: dict) -> str:
    return base + "?" + urllib.parse.urlencode(params, safe=",|:", quote_via=urllib.parse.quote)


def api_json(base: str, params: dict) -> dict:
    """GET a JSON API response, cached by its full URL."""
    url = build_url(base, params)
    host = urllib.parse.urlsplit(url).hostname
    path = CACHE / "api" / host / (hashlib.sha1(url.encode()).hexdigest()[:20] + ".json")
    if path.exists():
        cached = json.loads(path.read_text())
        if "error" not in cached:
            return cached
    for attempt in range(3):
        data = http_get(url)
        parsed = json.loads(data)
        if "error" not in parsed:
            write_atomic(path, data)
            return parsed
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"API error for {url}: {parsed['error']}")


def download(url: str, path: Path) -> Path:
    if not path.exists():
        write_atomic(path, http_get(url))
    return path


def url_key(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:20]


def strip_html(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def clean_author(s: str) -> str:
    """Drop Commons boilerplate around a credited name."""
    m = re.match(r"No machine-readable author provided\.\s*(.+?) assumed", s)
    if m:
        return m.group(1)
    s = re.sub(r"\(\s*(?:talk|contribs|category|email)\s*\)", "", s)
    return re.sub(r"\s+", " ", s.lstrip("© ")).strip()


_VERSIONS = {"1.0", "2.0", "2.5", "3.0", "4.0"}


def parse_license(text: str):
    """Map a license name to (label, url), or None when it is not allowed.

    Allowed: CC0, Public Domain Mark or public domain, CC BY, CC BY-SA.
    Anything with NC or ND, GFDL-only, or an unknown name is rejected.
    """
    t = (text or "").strip()
    low = t.lower()
    if re.fullmatch(r"cc0(?: 1\.0)?(?: universal)?", low) or low in {"cc-zero", "cc0 1.0 universal"}:
        return "CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/"
    if low in {"public domain", "public domain mark", "public domain mark 1.0", "pdm", "pdm 1.0"}:
        return "Public Domain Mark 1.0", "https://creativecommons.org/publicdomain/mark/1.0/"
    m = re.fullmatch(r"cc[ -](by|by-sa)[ -](\d\.\d)(?:[ -]([a-z]{2}))?", low)
    if not m or m.group(2) not in _VERSIONS:
        return None
    kind, ver, port = m.groups()
    label = f"CC {kind.upper()} {ver}" + (f" {port.upper()}" if port else "")
    url = f"https://creativecommons.org/licenses/{kind}/{ver}/" + (f"{port}/" if port else "")
    return label, url


_AUTHOR_NOISE = {"photographer", "photog", "unknown", "author", "the", "and", "or", "not", "provided"}


def author_key(author: str) -> frozenset:
    """Same photographer under different spellings maps to the same key.

    Drops Flickr's "from <place>" suffix, life dates and word order, so
    "Frees, Harry Whittier, 1879-1953, photographer" equals "Harry Whittier Frees".
    """
    name = re.split(r" from ", author or "", maxsplit=1)[0].lower()
    return frozenset(w for w in re.findall(r"[^\W\d_]+", name) if w not in _AUTHOR_NOISE)


def load_json(path: Path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def save_json(path: Path, obj) -> None:
    write_atomic(path, (json.dumps(obj, ensure_ascii=False, indent=1) + "\n").encode())


STANDARD_WIDTHS = (1920, 1280, 960, 500)


def full_url(rec: dict) -> str:
    """Best download URL up to about 1600 px on the long side.

    Commons serves originals under a strict rate limit, so prefer its
    standard thumbnail widths, which come from the CDN. Fall back to the
    original only when no standard width keeps a long side of 720 px.
    """
    w, h = rec["w"], rec["h"]
    if rec["provider"] != "commons" or "/330px-" not in rec["thumb"]:
        return rec["url"]
    for sw in STANDARD_WIDTHS:
        long_side = max(sw, round(sw * h / w))
        if sw <= w and 720 <= long_side <= 1700:
            return rec["thumb"].replace("/330px-", f"/{sw}px-")
    return rec["url"]


def thumb_file(rec: dict) -> Path:
    return download(rec["thumb"], CACHE / "thumbs" / (url_key(rec["thumb"]) + ".img"))


def full_file(rec: dict) -> Path:
    url = full_url(rec)
    return download(url, CACHE / "full" / (url_key(url) + ".img"))
