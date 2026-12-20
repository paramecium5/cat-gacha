"""Shared paths, polite cached HTTP and JSON helpers for the meme card tools.

Every script takes OUT as an optional first argument. Without it, OUT is the
parent of this tools/ folder, so the scripts keep working after a copy.
Everything fetched lands in OUT/.cache/ and is treated as untrusted data.
"""
import hashlib
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = "cat-gacha-builder/0.2"
MIN_INTERVAL = 1.1  # seconds between requests to one host


def out_dir() -> Path:
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_dir():
        return Path(sys.argv[1]).resolve()
    return Path(__file__).resolve().parent.parent


OUT = out_dir()
CACHE = OUT / ".cache"

_host_locks: dict[str, threading.Lock] = {}
_host_last: dict[str, float] = {}
_host_slow: dict[str, float] = {}
_locks_guard = threading.Lock()


class NotFound(Exception):
    pass


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{threading.get_ident()}.part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _host_lock(host: str) -> threading.Lock:
    with _locks_guard:
        return _host_locks.setdefault(host, threading.Lock())


def http_get(url: str) -> bytes:
    """GET with one request at a time per host, at least MIN_INTERVAL apart.

    HTTP 429 doubles that host's interval and waits before retrying.
    404 and 410 raise NotFound.
    """
    host = urllib.parse.urlsplit(url).hostname or ""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with _host_lock(host):
        for attempt in range(5):
            gap = MIN_INTERVAL + _host_slow.get(host, 0.0)
            wait = gap - (time.monotonic() - _host_last.get(host, 0.0))
            if wait > 0:
                time.sleep(wait)
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = resp.read()
                    if resp.headers.get("Content-Encoding") == "gzip" or data[:2] == b"\x1f\x8b":
                        import gzip
                        data = gzip.decompress(data)
                _host_last[host] = time.monotonic()
                return data
            except urllib.error.HTTPError as e:
                _host_last[host] = time.monotonic()
                if e.code in (404, 410):
                    raise NotFound(url) from e
                if e.code == 429 or e.code >= 500:
                    _host_slow[host] = min(30.0, max(2.0, _host_slow.get(host, 0.0) * 2))
                    after = str(e.headers.get("retry-after") or "")
                    time.sleep(int(after) if after.isdigit() and int(after) < 300 else 15 * (attempt + 1))
                    continue
                raise
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                _host_last[host] = time.monotonic()
                time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"giving up on {url}")


def url_key(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:20]


def cache_path(kind: str, url: str, ext: str = "") -> Path:
    host = urllib.parse.urlsplit(url).hostname or "nohost"
    return CACHE / kind / host / (url_key(url) + ext)


MISSING = b"\x00missing\x00"


def fetch(url: str, kind: str) -> bytes | None:
    """Cached GET. A 404 is cached too, as a marker, and returns None."""
    path = cache_path(kind, url)
    if path.exists():
        data = path.read_bytes()
        return None if data == MISSING else data
    try:
        data = http_get(url)
    except NotFound:
        data = MISSING
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code} for {url}, not cached")
        return None
    write_atomic(path, data)
    return None if data == MISSING else data


def get_text(url: str) -> str | None:
    data = fetch(url, "pages")
    return data.decode("utf-8", "replace") if data is not None else None


def image_file(url: str) -> Path | None:
    """Path of the cached original image, downloading it on first use."""
    return cache_path("img", url) if fetch(url, "img") is not None else None


def video_frame(url: str, t: float) -> Path | None:
    """One frame of a cached video at `t` seconds, extracted with ffmpeg as PNG."""
    import subprocess

    out = CACHE / "frames" / f"{url_key(url)}-{t:.2f}.png"
    if out.exists():
        return out
    video = image_file(url)
    if video is None:
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".part.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", str(tmp)],
                   check=True, stdin=subprocess.DEVNULL)
    if not tmp.exists():  # t past the end: ffmpeg writes nothing
        return None
    os.replace(tmp, out)
    return out


def candidate_image(rec: dict, t: float | None = None) -> Path | None:
    """Cached original for a candidate, trying its fallback URLs after a 404.

    A video candidate gives the frame at `t` seconds, by default its middle.
    """
    if rec.get("video"):
        return video_frame(rec["url"], rec.get("duration", 2) / 2 if t is None else t)
    for url in [rec["url"], *rec.get("fallback", [])]:
        path = image_file(url)
        if path:
            return path
    return None


def all_candidates() -> dict[str, dict]:
    """key -> candidate, from the first set's search.py and round 2's clips.py."""
    recs = load_json(CACHE / "candidates.json", []) + load_json(CACHE / "clips.json", [])
    return {r["key"]: r for r in recs}


def load_rgb(path: Path, frame: int | None = None, bg: str = "white"):
    """Open a downloaded image as RGB.

    Animated images use `frame`, or the middle frame by default, since a
    GIF's first frame is often blank or before the joke. Transparency is
    composited on `bg`.
    """
    import io

    from PIL import Image, ImageCms, ImageOps

    img = Image.open(path)
    n = getattr(img, "n_frames", 1)
    if n > 1:
        img.seek(min(n - 1, n // 2 if frame is None else frame))
    icc = img.info.get("icc_profile")
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info):
        img = img.convert("RGBA")
        base = Image.new("RGB", img.size, bg)
        base.paste(img, mask=img.getchannel("A"))
        img = base
    if icc and img.mode in ("RGB", "CMYK"):
        try:
            src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            return ImageCms.profileToProfile(img, src, ImageCms.createProfile("sRGB"), outputMode="RGB")
        except (ImageCms.PyCMSError, OSError):
            pass
    return img.convert("RGB")


def load_json(path: Path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def save_json(path: Path, obj) -> None:
    write_atomic(path, (json.dumps(obj, ensure_ascii=False, indent=1) + "\n").encode())
