"""Poly Haven (polyhaven.com): HDRIs, textures and models, all CC0, through its open API (no key).

API (https://github.com/Poly-Haven/Public-API, read 28 November 2026):

* ``GET https://api.polyhaven.com/assets?t=hdris|textures|models|all`` -> ``{id: {name, type, categories,
  tags, authors, download_count, thumbnail_url, …}}`` (type 0 HDRI, 1 texture, 2 model);
* ``GET https://api.polyhaven.com/files/<id>`` -> for an HDRI ``hdri[res][hdr|exr] = {url, size, md5}``; for a
  texture or model ``gltf[res][gltf] = {url, size, md5, include: {relative path: {url, size, md5}}}``.

The API asks for a named User-Agent (``fetch.USER_AGENT``) and, for a live integration, a "Powered by Poly
Haven" mention: kept as a courtesy line in the credits (CC0 itself needs none).
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from ..fetch import MAX_BYTES, folder_for, get_bytes, list_files, put_file
from ..model import Candidate, Fetched, Need, Opener, SourceError, tidy
from .base import BaseSource, overlap, words_of

API = "https://api.polyhaven.com"
TYPES = {0: "hdri", 1: "texture", 2: "model"}
QUERY = {"hdri": "hdris", "texture": "textures", "material": "textures", "model": "models"}


class PolyHavenSource(BaseSource):
    id = "polyhaven"
    name = "Poly Haven"
    access = "fetch"
    kinds = ("godot-game", "browser-game", "web-app", "other")
    terms_checked = "28 November 2026"
    terms_url = "https://github.com/Poly-Haven/Public-API"
    home = "https://polyhaven.com"

    def __init__(self, resolution: str = "1k", max_bytes: int = MAX_BYTES):
        self.resolution = resolution
        self.max_bytes = max_bytes

    def search(self, need: Need, n: int, opener: Opener | None = None) -> list[Candidate]:
        t = QUERY.get(need.what, "all")
        data = self.get_json(opener, f"{API}/assets?t={t}")
        if not isinstance(data, dict):
            raise SourceError("Poly Haven sent an answer the harness couldn't read; try again later")
        want = words_of(f"{need.words} {need.style}")
        scored = []
        for aid, a in data.items():
            if not isinstance(a, dict):
                continue
            score = overlap(want, aid.replace("_", " "), a.get("name", ""), a.get("tags", []),
                            a.get("categories", []))
            if score:
                scored.append((score, int(a.get("download_count") or 0), str(aid), a))
        scored.sort(key=lambda x: (-x[0], -x[1], x[2]))
        out = []
        for _, downloads, aid, a in scored[:n]:
            what = TYPES.get(a.get("type"), "other")
            out.append(Candidate(
                source=self.id, id=aid, title=tidy(a.get("name") or aid), url=f"https://polyhaven.com/a/{aid}",
                what=what, licence="cc0", author=tidy(", ".join((a.get("authors") or {}).keys())),
                preview=str(a.get("thumbnail_url") or ""), access=self.access,
                tags=tuple(tidy(x, 40) for x in (a.get("tags") or [])[:12]),
                extra={"type": a.get("type"), "files_hash": str(a.get("files_hash") or ""),
                       "downloads": downloads, "details": _details(a)}))
        return out

    def _pick(self, files: dict[str, Any], what: str) -> tuple[dict[str, Any], dict[str, Any]]:
        """(the main file, the files it includes) at the chosen resolution, or the smallest there is."""
        if what == "hdri":
            table = files.get("hdri") or {}
            kind = "hdr"
        else:
            table = files.get("gltf") or {}
            kind = "gltf"
        if not table:
            raise SourceError("Poly Haven has no file of a kind the harness can use for this one; pick another")
        res = self.resolution if self.resolution in table else sorted(table, key=lambda r: int(r.rstrip("k") or 0)
                                                                      if r.rstrip("k").isdigit() else 99)[0]
        main = (table.get(res) or {}).get(kind) or {}
        if not main.get("url"):
            raise SourceError("Poly Haven has no file of a kind the harness can use for this one; pick another")
        return main, dict(main.get("include") or {})

    def fetch(self, cand: Candidate, dest: Any, opener: Opener | None = None) -> Fetched:
        root = Path(dest)
        files = self.get_json(opener, f"{API}/files/{cand.id}")
        if not isinstance(files, dict):
            raise SourceError("Poly Haven sent an answer the harness couldn't read; try again later")
        main, include = self._pick(files, cand.what)
        total = int(main.get("size") or 0) + sum(int(v.get("size") or 0) for v in include.values())
        if total > self.max_bytes:
            raise SourceError(f"“{cand.title}” is {total // 1_048_576} MB at this size, over the limit; "
                              "pick a smaller size in Settings → Assets")
        rel = folder_for(self.id, cand.id)
        target = root / rel
        if target.exists():
            shutil.rmtree(target)
        try:
            name = str(main["url"]).rsplit("/", 1)[-1].split("?", 1)[0]
            put_file(get_bytes(main["url"], opener, max_bytes=self.max_bytes, md5=str(main.get("md5") or "")),
                     target, name)
            for path, meta in sorted(include.items()):
                put_file(get_bytes(meta["url"], opener, max_bytes=self.max_bytes, md5=str(meta.get("md5") or "")),
                         target, path)
        except BaseException:
            shutil.rmtree(target, ignore_errors=True)
            raise
        return Fetched(candidate=cand, folder=rel.as_posix(), files=list_files(root, rel), licence="cc0",
                       version=str(cand.extra.get("files_hash") or ""), author=cand.author,
                       notes=["Powered by Poly Haven (a courtesy, not a condition of CC0)"])


SOURCES = [PolyHavenSource()]


def _details(a: dict[str, Any]) -> dict[str, Any]:
    """What the listing itself says (the bigger view): the largest size it comes in, its polygons."""
    out: dict[str, Any] = {}
    res = a.get("max_resolution")
    if isinstance(res, (list, tuple)) and len(res) == 2 and all(isinstance(x, (int, float)) for x in res):
        out["resolution"] = f"{int(res[0])} × {int(res[1])}"
    if isinstance(a.get("polycount"), (int, float)) and a["polycount"] > 0:
        out["polys"] = int(a["polycount"])
    out["formats"] = {0: ["HDR", "EXR"], 1: ["JPG", "PNG", "EXR", "glTF", "Blend"], 2: ["glTF", "Blend", "FBX"]}.get(a.get("type"), [])
    return out
