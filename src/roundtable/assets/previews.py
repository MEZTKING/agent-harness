"""An asset's pictures for its card and the bigger view (1.6; the owner, 28 November 2026: "Show a thumbnail too so
we can see more details").

The chat's rules hold:

* the pictures' addresses come only from the source's own data (its API's answer, the owner's browser for a store
  listing, a search result's image field), never from a model's words;
* the PC fetches each one once, over https, only from the sites on ``assetstage.HOSTS``, at most
  :data:`MAX_BYTES` a picture and :data:`MAX_PICTURES` an asset; each is decoded and written again as WebP, which
  drops EXIF and anything else hidden in the file;
* they are kept in ``.harness/assets/previews/<asset>/`` and handed out as ``data:`` addresses
  (:func:`data_urls`), so the phone never loads a picture from elsewhere, and in Hub mode it still has the card's
  thumbnail;
* no picture: the card draws a plain placeholder (the asset's initials), never art.

A store the owner gets things from by hand (Fab, OpenGameArt, itch.io…) gives no pictures unless the listing came
from the owner's own browser or a search result's own image: the bigger view then says "See pictures on Fab".
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import time
from pathlib import Path
from typing import Any, Callable, Iterable

from .model import Candidate, Opener, SourceError

PREVIEW_DIR = Path(".harness") / "assets" / "previews"
MAX_BYTES = 300 * 1024      # one picture as downloaded
MAX_PICTURES = 6            # one asset
MAX_PIXELS = 40_000_000     # a picture bigger than this is refused before it is decoded (a "picture bomb")
BIG = 1024                  # the bigger view's pictures, longest side
THUMB = 256                 # the card's thumbnail, longest side


def _dir(root: Path | str, key: str) -> Path:
    return Path(root) / PREVIEW_DIR / hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]


def trusted(cand: Candidate) -> bool:
    """Whether the candidate's pictures may be shown: a source the harness reads itself, its API, the owner's own
    browser, or a search result's own image."""
    x = cand.extra or {}
    return (cand.access == "fetch" or bool(x.get("from_api")) or x.get("found_by") == "your browser"
            or bool(x.get("search_image")))


def addresses(cand: Candidate, more: Iterable[str] = ()) -> list[str]:
    """The picture addresses to fetch for ``cand``: its preview, its source's further pictures, the search
    result's image; https on a source's own site only, at most :data:`MAX_PICTURES`."""
    from ..harness.assetstage import allowed_link

    if not trusted(cand):
        return []
    raw = [cand.preview, *(cand.extra.get("previews") or []), str(cand.extra.get("search_image") or ""), *more]
    out: list[str] = []
    for u in raw:
        u = allowed_link(str(u or ""))
        if u and u not in out:
            out.append(u)
    return out[:MAX_PICTURES]


def clean(data: bytes) -> tuple[bytes, bytes]:
    """(the bigger picture, the thumbnail), both WebP written afresh: no EXIF, no hidden text. Raises SourceError
    for anything that isn't a picture, or is too big to open safely."""
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data)) as probe:
            w, h = probe.size
            if probe.format not in ("PNG", "JPEG", "WEBP", "GIF"):
                raise SourceError("that isn't a picture the app shows")
        if w * h > MAX_PIXELS:
            raise SourceError("that picture is too big to open")
        with Image.open(io.BytesIO(data)) as im:
            im.seek(0)
            im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
            outs = []
            for side in (BIG, THUMB):
                copy = im.copy()
                copy.thumbnail((side, side))
                buf = io.BytesIO()
                copy.save(buf, "WEBP", quality=80, method=4)
                outs.append(buf.getvalue())
    except SourceError:
        raise
    except Exception as e:  # noqa: BLE001 - a broken or strange file is simply not shown
        raise SourceError(f"that picture couldn't be read ({type(e).__name__})") from None
    return outs[0], outs[1]


def _index(root: Path | str, key: str) -> dict[str, Any]:
    try:
        got = json.loads((_dir(root, key) / "index.json").read_text(encoding="utf-8"))
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def fetch(root: Path | str, cand: Candidate, opener: Opener | None = None, *, more: Iterable[str] = (),
          limit: int | None = None, get: Callable[..., bytes] | None = None) -> list[str]:
    """Fetch ``cand``'s pictures once and keep them (``n.webp``, and the thumbnail ``thumb.webp`` from the first
    that works). ``limit=1``: just the card's thumbnail (before the plan, so planning isn't slowed); the rest come
    when the bigger view is opened. Returns the kept files' names; nothing is fetched twice. A picture that fails
    is left out; it never stops anything."""
    from .fetch import get_bytes

    get = get or get_bytes
    folder = _dir(root, cand.key)
    idx = _index(root, cand.key)
    files: list[str] = list(idx.get("files") or [])
    tried: list[str] = list(idx.get("tried") or [])
    if idx.get("full") or (limit is not None and len(files) >= limit):
        return files
    notes: list[str] = list(idx.get("notes") or [])
    for i, url in enumerate(addresses(cand, more)):
        if limit is not None and len(files) >= limit:
            break
        if url in tried:
            continue
        tried.append(url)
        try:
            big, small = clean(get(url, opener, max_bytes=MAX_BYTES))
        except (SourceError, OSError, ValueError) as e:
            notes.append(f"{url}: {e}")
            continue
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{i + 1}.webp"
        (folder / name).write_bytes(big)
        files.append(name)
        if not (folder / "thumb.webp").is_file():
            (folder / "thumb.webp").write_bytes(small)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.json").write_text(json.dumps({"key": cand.key, "files": files, "tried": tried,
                                                   "notes": notes[-6:], "full": limit is None, "at": int(time.time())},
                                                  ensure_ascii=False), encoding="utf-8")
    return files


def _data(path: Path) -> str:
    try:
        return "data:image/webp;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return ""


def thumb_url(root: Path | str, key: str) -> str:
    """The card's thumbnail as a ``data:`` address, or "" (the card shows its placeholder)."""
    p = _dir(root, key) / "thumb.webp"
    return _data(p) if p.is_file() else ""


def data_urls(root: Path | str, key: str) -> list[str]:
    """The bigger view's pictures as ``data:`` addresses, in order."""
    folder = _dir(root, key)
    return [u for u in (_data(folder / n) for n in _index(root, key).get("files") or [] if (folder / n).is_file()) if u]


def initials(title: str) -> str:
    """The placeholder's letters: the first letters of the first two words ("Big Forest Kit" -> "BF")."""
    words = ["".join(c for c in w if c.isalnum()) for w in str(title or "").split()]
    return ("".join(w[0] for w in words if w)[:2] or "?").upper()


def _mb(size: int | None) -> str:
    if not size:
        return ""
    return f"{size / 1_048_576:.1f} MB" if size >= 100_000 else f"{max(1, round(size / 1024))} KB"


def details(cand: Candidate, card: dict[str, Any]) -> list[dict[str, str]]:
    """The bigger view's facts, short first: ``[{label, text}]`` (size, formats, polygons or resolution, engine
    versions, licence, price, rating, why it fits). Only what the source said; nothing guessed."""
    d = cand.extra.get("details") if isinstance(cand.extra.get("details"), dict) else {}
    rows = [("Price", card.get("price") or ""), ("Licence", card.get("licence") or ""),
            ("Why it fits", card.get("why") or ""), ("Size", _mb(cand.size)),
            ("Formats", ", ".join(str(x) for x in d.get("formats") or [])),
            ("Polygons", f"{int(d['polys']):,}" if isinstance(d.get("polys"), (int, float)) else ""),
            ("Resolution", str(d.get("resolution") or "")),
            ("Length", f"{float(cand.extra['seconds']):.1f} seconds" if cand.extra.get("seconds") else ""),
            ("Works with", card.get("works_with") or ""),
            ("Rating", f"{cand.rating:.1f} of 5".replace(".0 of", " of") if cand.rating else "")]
    return [{"label": k, "text": str(v)} for k, v in rows if v]


def see_on(cand: Candidate, site: str) -> str:
    """For a store whose pictures the harness doesn't fetch: where to look."""
    return "" if trusted(cand) else f"See pictures on {site}"


PREVIEW_NAMES = ("preview", "sample", "screenshot", "thumbnail", "cover", "example")


def from_files(root: Path | str, key: str, folder: Path | str, files: Iterable[Any] = ()) -> str:
    """The thumbnail from the asset's own download (Kenney packs carry ``Preview.png`` or ``Sample.png``; 1.6.1:
    their site may not be read by the harness, so the picture comes from the files the owner saved). Returns the
    file name used, or "" (the card keeps its placeholder). Never fetches anything."""
    base = Path(root) / folder
    names = [str(getattr(f, "path", f)) for f in files] or [str(p.relative_to(base)) for p in base.rglob("*") if p.is_file()]
    pics = [n for n in names if n.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif"))]
    ranked = sorted((n for n in pics if any(w in Path(n).stem.lower() for w in PREVIEW_NAMES)),
                    key=lambda n: (n.count("/"), [w in Path(n).stem.lower() for w in PREVIEW_NAMES].index(True), n))
    for name in ranked[:3]:
        p = Path(root) / name if (Path(root) / name).is_file() else base / name
        try:
            big, small = clean(p.read_bytes()[: MAX_BYTES * 20])
        except (SourceError, OSError):
            continue
        d = _dir(root, key)
        d.mkdir(parents=True, exist_ok=True)
        (d / "1.webp").write_bytes(big)
        (d / "thumb.webp").write_bytes(small)
        (d / "index.json").write_text(json.dumps({"key": key, "files": ["1.webp"], "tried": [], "notes": [],
                                                  "full": False, "from": "its download", "at": int(time.time())}),
                                      encoding="utf-8")
        return name
    return ""
