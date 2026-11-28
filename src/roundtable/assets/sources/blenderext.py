"""Blender Extensions (extensions.blender.org): Blender add-ons, as tools for a Blender step (not game art).

The listing Blender itself reads (v1, described in Blender's manual, "Creating an Extensions Repository" and the
developer docs' "api_listing/v1", found 28 November 2026):

``GET https://extensions.blender.org/api/v1/extensions/?blender_version=<4.5>`` -> ``{version: "v1", blocklist: [],
data: [{id, name, tagline, version, type: "add-on"|"theme", archive_url, archive_size, archive_hash: "sha256:…",
website, maintainer, license: ["SPDX:GPL-3.0-or-later"], tags, blender_version_min}]}``.

The site's own terms page refused an automatic reader (HTTP 403) on that date, so ``terms_checked`` is empty and the
source **stays off** until the terms are read in the owner's browser; then one line here turns it on. Add-ons are
GPL: what they make is the owner's, but the finder still asks first (``licences.judge`` for code).
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from ..fetch import MAX_BYTES, folder_for, get_bytes, list_files, put_file
from ..model import Candidate, Fetched, Need, Opener, SourceError, safe_id, tidy
from .base import BaseSource, overlap, words_of

API = "https://extensions.blender.org/api/v1/extensions/"


def licence_of(raw: Any) -> str:
    items = raw if isinstance(raw, list) else [raw]
    first = str(items[0] if items else "").strip()
    return first.removeprefix("SPDX:") or "unknown"


class BlenderExtensionsSource(BaseSource):
    id = "blenderext"
    name = "Blender Extensions"
    access = "fetch"
    kinds = ()
    engines = ("blender",)
    terms_checked = ""          # the terms page wouldn't load (403): read it in the owner's browser first
    terms_url = "https://extensions.blender.org/terms-of-service/"
    home = "https://extensions.blender.org"

    def __init__(self, blender_version: str = "4.5", max_bytes: int = MAX_BYTES):
        self.blender_version, self.max_bytes = blender_version, max_bytes

    def suits(self, need: Need) -> bool:
        return need.engine == "blender" and need.what in ("add-on", "tool", "other")

    def search(self, need: Need, n: int, opener: Opener) -> list[Candidate]:
        want = words_of(f"{need.words} {need.style}")
        if not want:
            return []
        data = self.get_json(opener, f"{API}?{urlencode({'blender_version': need.engine_version or self.blender_version})}")
        rows = data.get("data") if isinstance(data, dict) else None
        blocked = {str(b.get("id") if isinstance(b, dict) else b) for b in (data or {}).get("blocklist") or []} \
            if isinstance(data, dict) else set()
        scored = []
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, dict) or not r.get("id") or r.get("type") != "add-on" or str(r["id"]) in blocked:
                continue
            score = overlap(want, r.get("name", ""), r.get("tagline", ""), r.get("tags", []))
            if score:
                scored.append((score, str(r["id"]), r))
        scored.sort(key=lambda x: (-x[0], x[1]))
        out = []
        for _, rid, r in scored[:n]:
            out.append(Candidate(
                source=self.id, id=safe_id(rid), title=tidy(r.get("name")) or rid,
                url=f"{self.home}/add-ons/{safe_id(rid)}/", what="add-on", licence=licence_of(r.get("license")),
                engines=("blender",), engine_versions=f"{tidy(r.get('blender_version_min'), 12)}+"
                if r.get("blender_version_min") else "", size=int(r.get("archive_size") or 0) or None,
                access=self.access, author=tidy(r.get("maintainer"), 80),
                tags=tuple(tidy(t, 40) for t in (r.get("tags") or [])[:12]),
                extra={"archive_url": str(r.get("archive_url") or ""), "archive_hash": str(r.get("archive_hash") or ""),
                       "version": tidy(r.get("version"), 20)}))
        return out

    def fetch(self, cand: Candidate, dest: Any, opener: Opener) -> Fetched:
        url = str(cand.extra.get("archive_url") or "")
        if not url.startswith("https://"):
            raise SourceError(f"“{cand.title}” has no download address; search again")
        root = Path(dest)
        rel = folder_for(self.id, cand.id)
        target = root / rel
        if target.exists():
            shutil.rmtree(target)
        try:
            data = get_bytes(url, opener, max_bytes=self.max_bytes, sha256=str(cand.extra.get("archive_hash") or ""))
            put_file(data, target, f"{cand.id}-{safe_id(cand.extra.get('version') or 'latest')}.zip")  # installed as-is
        except BaseException:
            shutil.rmtree(target, ignore_errors=True)
            raise
        return Fetched(candidate=cand, folder=rel.as_posix(), files=list_files(root, rel), licence=cand.licence,
                       version=str(cand.extra.get("version") or ""), author=cand.author,
                       notes=["A Blender add-on: install the zip in Blender (Edit → Preferences → Add-ons → Install)"])


SOURCES: list = [BlenderExtensionsSource()]
