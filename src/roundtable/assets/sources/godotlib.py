"""The Godot Asset Library (godotengine.org/asset-library): add-ons, scripts, shaders and demos, open source.

Its REST API is what the Godot editor itself calls (https://github.com/godotengine/godot-asset-library,
read 28 November 2026):

* ``GET https://godotengine.org/asset-library/api/asset?filter=<words>&godot_version=<4.3>&max_results=<n>``
  -> ``{"result": [{asset_id, title, author, category, godot_version, rating, cost (the licence: "MIT",
  "GPLv3"…), support_level, icon_url, version_string}]}``;
* ``GET …/api/asset/<id>`` -> the same plus ``download_url`` (usually a GitHub zip), ``download_hash``
  (sha256, often empty) and ``browse_url``.

The zip is unpacked into ``assets/third_party/godotlib/<id>/`` (copying its ``addons/`` folder into the game is
the builder's step). GPL and other copyleft code is offered only as a question (``licences.judge``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

from .. import licences
from ..fetch import MAX_BYTES, folder_for, get_bytes, list_files, safe_unzip
from ..model import Candidate, Fetched, Need, Opener, SourceError, tidy
from .base import BaseSource

API = "https://godotengine.org/asset-library/api"
WHAT = {"Shaders": "material", "Materials": "material", "Templates": "kit", "Projects": "kit", "Demos": "kit",
        "2D Tools": "add-on", "3D Tools": "add-on", "Tools": "tool", "Scripts": "add-on", "Misc": "add-on"}
LICENCE_NAMES = ("license", "licence", "copying", "license.md", "license.txt", "licence.md", "licence.txt",
                 "copying.txt", "unlicense")


class GodotLibrarySource(BaseSource):
    id = "godotlib"
    name = "Godot Asset Library"
    access = "fetch"
    kinds = ("godot-game",)
    engines = ("godot",)
    terms_checked = "28 November 2026"
    terms_url = "https://docs.godotengine.org/en/stable/community/asset_library/what_is_assetlib.html"
    home = "https://godotengine.org/asset-library/asset"

    def __init__(self, max_bytes: int = MAX_BYTES):
        self.max_bytes = max_bytes

    def search(self, need: Need, n: int, opener: Opener | None = None) -> list[Candidate]:
        q = quote_plus(" ".join(f"{need.words}".split())[:80])
        url = f"{API}/asset?filter={q}&max_results={max(1, min(n, 40))}&type=any"
        if need.engine_version:
            url += f"&godot_version={quote_plus(need.engine_version)}"
        data = self.get_json(opener, url)
        out = []
        for a in (data or {}).get("result") or [] if isinstance(data, dict) else []:
            if not isinstance(a, dict) or not a.get("asset_id"):
                continue
            aid = str(a["asset_id"])
            raw = str(a.get("cost") or "")
            gv = str(a.get("godot_version") or "")
            out.append(Candidate(
                source=self.id, id=aid, title=tidy(a.get("title") or aid),
                url=f"https://godotengine.org/asset-library/asset/{aid}",
                what=WHAT.get(str(a.get("category")), "add-on"), licence=licences.find(raw).id,
                engines=("godot",), engine_versions=f"{gv}+" if gv else "", author=tidy(a.get("author")),
                preview=str(a.get("icon_url") or ""), access=self.access,
                tags=tuple(x for x in (tidy(a.get("category"), 40), tidy(a.get("support_level"), 40)) if x),
                extra={"licence_raw": tidy(raw, 60), "version": tidy(a.get("version_string"), 40)}))
        return out[:n]

    def pictures(self, cand: Candidate, opener: Opener | None = None) -> list[str]:
        """The asset's own screenshots, from the library's page for it (the bigger view; images only)."""
        info = self.get_json(opener, f"{API}/asset/{quote_plus(cand.id)}")
        rows = info.get("previews") if isinstance(info, dict) else None
        return [str(p.get("link") or "") for p in rows or []
                if isinstance(p, dict) and p.get("type") == "image" and str(p.get("link") or "").startswith("https://")]

    def fetch(self, cand: Candidate, dest: Any, opener: Opener | None = None) -> Fetched:
        info = self.get_json(opener, f"{API}/asset/{quote_plus(cand.id)}")
        if not isinstance(info, dict) or not info.get("download_url"):
            raise SourceError(f"the Godot Asset Library gave no download for “{cand.title}”; pick another")
        body = get_bytes(str(info["download_url"]), opener, max_bytes=self.max_bytes,
                         sha256=str(info.get("download_hash") or ""))
        root = Path(dest)
        rel = folder_for(self.id, cand.id)
        written = safe_unzip(body, root / rel)
        lic_file = ""
        for path in sorted(written, key=lambda p: (p.count("/"), p)):
            if Path(path).name.lower() in LICENCE_NAMES:
                lic_file = (rel / path).as_posix()
                break
        raw = str(info.get("cost") or cand.extra.get("licence_raw") or "")
        return Fetched(candidate=cand, folder=rel.as_posix(), files=list_files(root, rel),
                       licence=licences.find(raw).id, licence_file=lic_file,
                       version=tidy(info.get("version_string") or cand.extra.get("version"), 40),
                       author=tidy(info.get("author")) or cand.author)


SOURCES = [GodotLibrarySource()]
