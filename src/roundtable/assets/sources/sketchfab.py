"""Sketchfab: one-off 3D models (glTF), downloadable ones only, CC0 and CC BY only.

Terms (read 28 November 2026, https://sketchfab.com/developers/download-api/downloading-models and the developer
guidelines): "Downloading a model requires the user to be authenticated with a Sketchfab account"; the app asks
for the download with the user's own token and gets short-lived archive links ("you should not cache the URL");
"do not expose API Tokens publicly". So:

* the owner connects their own Sketchfab account in Settings → Assets, through the app's key form
  (``SKETCHFAB_API_TOKEN``, read only with ``core.secrets``: never a file, a command or a worker's environment);
  until then the source is off;
* search: ``GET https://api.sketchfab.com/v3/search?type=models&downloadable=true&license=<cc0|by>&q=…&count=…``
  (one request per allowed licence) -> ``{results: [{uid, name, viewerUrl, user: {username, displayName},
  license: {label|slug}, thumbnails: {images: [{url, width}]}, likeCount, archives: {glb: {size}}}]}``;
* fetch: ``GET /v3/models/<uid>`` (the licence as it is now: it may have changed since the search) then
  ``GET /v3/models/<uid>/download`` with ``Authorization: Token …`` -> ``{glb: {url, size}, gltf: {url, size}}``;
  the .glb is kept (one file), else the glTF zip is unpacked safely. The link is used once and never kept.

NC, ND, SA, "Standard" and "Editorial" models are never offered (the owner's rule: CC0 and CC BY only).
Epic is moving Sketchfab's store to Fab; the free download API was still documented on the reading date.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlencode

from ...core import secrets as vault
from ..fetch import MAX_BYTES, folder_for, get_bytes, list_files, put_file, safe_unzip
from ..model import Candidate, Fetched, Need, Opener, SourceError, safe_id, tidy
from .base import BaseSource, enabled, words_of

TOKEN_NAME = "SKETCHFAB_API_TOKEN"
API = "https://api.sketchfab.com/v3"
ALLOWED = {"cc0": "cc0", "by": "cc-by-4.0"}      # Sketchfab's licence slugs the owner allows -> our ids

vault.remember_name(TOKEN_NAME)                  # a worker's commands never see it (safeenv.py)


def licence_of(raw: Any) -> str:
    """Our licence id for Sketchfab's licence (a slug, a label or ``{slug, label}``); "" when not allowed."""
    if isinstance(raw, Mapping):
        slug = str(raw.get("slug") or "").strip().lower()
        if slug:
            return ALLOWED.get(slug, "")
        raw = raw.get("label") or ""
    s = " ".join(str(raw or "").lower().replace("_", " ").split())
    if s in ALLOWED:
        return ALLOWED[s]
    if "cc0" in s or "public domain" in s:
        return "cc0"
    if s in ("cc attribution", "cc by", "cc-by", "attribution", "cc by 4.0", "cc attribution 4.0"):
        return "cc-by-4.0"
    return ""


class SketchfabSource(BaseSource):
    id = "sketchfab"
    name = "Sketchfab"
    access = "fetch"
    kinds = ("godot-game", "browser-game", "web-app", "other")
    terms_checked = "28 November 2026"
    terms_url = "https://sketchfab.com/developers/download-api/downloading-models"
    home = "https://sketchfab.com"

    def __init__(self, max_bytes: int = MAX_BYTES):
        self.max_bytes = max_bytes

    def ready(self, settings: Mapping[str, Any]) -> bool:
        return bool(self.terms_checked) and enabled(settings, self.id) and vault.has(TOKEN_NAME)

    def search(self, need: Need, n: int, opener: Opener) -> list[Candidate]:
        words = " ".join(f"{need.words} {need.style}".split())
        if not words_of(words):
            return []
        found: dict[str, tuple[int, Candidate]] = {}
        for slug in ALLOWED:
            q = urlencode({"type": "models", "downloadable": "true", "license": slug, "q": words, "count": n})
            data = self.get_json(opener, f"{API}/search?{q}")
            rows = data.get("results") if isinstance(data, dict) else None
            for r in rows if isinstance(rows, list) else []:
                c = self._candidate(r)
                if c and c.id not in found:
                    found[c.id] = (int(r.get("likeCount") or 0), c)
        ranked = sorted(found.values(), key=lambda x: (-x[0], x[1].title))
        return [c for _, c in ranked[:n]]

    def _candidate(self, r: Any) -> Candidate | None:
        if not isinstance(r, Mapping) or not r.get("uid") or r.get("isDownloadable") is False:
            return None
        lic = licence_of(r.get("license"))
        if not lic:
            return None
        uid = safe_id(r["uid"])
        user = r.get("user") or {}
        pics = sorted((p for p in ((r.get("thumbnails") or {}).get("images") or []) if isinstance(p, Mapping)),
                      key=lambda p: abs(int(p.get("width") or 0) - 512))
        size = ((r.get("archives") or {}).get("glb") or {}).get("size")
        return Candidate(source=self.id, id=uid, title=tidy(r.get("name")) or uid,
                         url=f"https://sketchfab.com/3d-models/{uid}", what="model", licence=lic,
                         author=tidy(user.get("displayName") or user.get("username"), 80),
                         preview=str(pics[0].get("url") or "") if pics else "",
                         size=int(size) if isinstance(size, (int, float)) else None, access=self.access,
                         tags=tuple(tidy(t.get("name") if isinstance(t, Mapping) else t, 40)
                                    for t in (r.get("tags") or [])[:12]),
                         extra={"likes": int(r.get("likeCount") or 0), "from_api": True,
                                "details": {k: v for k, v in {
                                    "polys": int(r["faceCount"]) if isinstance(r.get("faceCount"), (int, float)) else None,
                                    "formats": sorted(str(k).upper() for k in (r.get("archives") or {}) if k)[:6],
                                }.items() if v}})

    def fetch(self, cand: Candidate, dest: Any, opener: Opener) -> Fetched:
        token = vault.get(TOKEN_NAME)
        if not token:
            raise SourceError("Sketchfab isn't connected yet; connect it in Settings → Assets")
        model = self.get_json(opener, f"{API}/models/{cand.id}")
        lic = licence_of((model or {}).get("license") if isinstance(model, Mapping) else None)
        if not lic:
            raise SourceError(f"“{cand.title}” is no longer free to use in a game (its licence changed); pick another")
        if isinstance(model, Mapping) and model.get("isDownloadable") is False:
            raise SourceError(f"“{cand.title}” can't be downloaded any more; pick another")
        links = self.get_json(opener, f"{API}/models/{cand.id}/download", {"Authorization": f"Token {token}"})
        if not isinstance(links, Mapping):
            raise SourceError("Sketchfab sent an answer the harness couldn't read; try again later")
        pick = next(((k, links[k]) for k in ("glb", "gltf") if isinstance(links.get(k), Mapping)
                     and links[k].get("url")), None)
        if pick is None:
            raise SourceError(f"Sketchfab has no glTF file for “{cand.title}”; pick another")
        kind, meta = pick
        if int(meta.get("size") or 0) > self.max_bytes:
            raise SourceError(f"“{cand.title}” is {int(meta['size']) // 1_048_576} MB, over the limit; raise it in "
                              "Settings → Assets or pick another")
        root = Path(dest)
        rel = folder_for(self.id, cand.id)
        target = root / rel
        if target.exists():
            shutil.rmtree(target)
        try:
            data = get_bytes(str(meta["url"]), opener, max_bytes=self.max_bytes)
            if kind == "glb":
                put_file(data, target, f"{safe_id(cand.title)[:60] or cand.id}.glb")
            else:
                safe_unzip(data, target)
        except BaseException:
            shutil.rmtree(target, ignore_errors=True)
            raise
        user = (model or {}).get("user") or {}
        author = tidy(user.get("displayName") or user.get("username"), 80) or cand.author
        return Fetched(candidate=cand, folder=rel.as_posix(), files=list_files(root, rel), licence=lic,
                       author=author, version=str((model or {}).get("updatedAt") or ""))


SOURCES: list = [SketchfabSource()]
