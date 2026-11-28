"""ambientCG (ambientcg.com): PBR materials, HDRIs and models, all CC0, through its open API (no key).

API v2 (https://docs.ambientcg.com/api/, read 28 November 2026; its docs say assets may be searched and
downloaded "using code"):

* ``GET https://ambientcg.com/api/v2/full_json?q=<words>&limit=<n>&type=<Material|HDRI|3DModel…>
  &include=downloadData,previewData,tagData`` -> ``{"foundAssets": [{assetId, displayName, dataType, tags,
  shortLink, previewImage: {"256-PNG": url}, downloadFolders: {default: {downloadFiletypeCategories: {zip:
  {downloads: [{downloadLink, fileName, size, attribute: "1K-JPG"…}]}}}}}]}``.

Each download is a zip (``safe_unzip``); ambientCG gives no hash, so the sha256 of each file is kept.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

from ..fetch import MAX_BYTES, folder_for, get_bytes, list_files, safe_unzip
from ..model import Candidate, Fetched, Need, Opener, SourceError, tidy
from .base import BaseSource

API = "https://ambientcg.com/api/v2/full_json"
TYPES = {"material": "Material", "texture": "Material", "hdri": "HDRI", "model": "3DModel"}
WHAT = {"Material": "material", "HDRI": "hdri", "3DModel": "model", "Decal": "texture", "Atlas": "texture",
        "Terrain": "texture", "Substance": "material"}


def _zips(a: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for folder in (a.get("downloadFolders") or {}).values():
        cats = (folder or {}).get("downloadFiletypeCategories") or {}
        for d in ((cats.get("zip") or {}).get("downloads") or []):
            if isinstance(d, dict) and d.get("downloadLink"):
                out.append({"link": str(d["downloadLink"]), "name": str(d.get("fileName") or ""),
                            "size": int(d.get("size") or 0), "attribute": str(d.get("attribute") or "")})
    return out


class AmbientCGSource(BaseSource):
    id = "ambientcg"
    name = "ambientCG"
    access = "fetch"
    kinds = ("godot-game", "browser-game", "web-app", "other")
    terms_checked = "28 November 2026"
    terms_url = "https://docs.ambientcg.com/license/"
    home = "https://ambientcg.com"

    def __init__(self, resolution: str = "1K", max_bytes: int = MAX_BYTES):
        self.resolution = resolution.upper()
        self.max_bytes = max_bytes

    def search(self, need: Need, n: int, opener: Opener | None = None) -> list[Candidate]:
        q = quote_plus(" ".join(f"{need.words} {need.style}".split())[:120])
        url = f"{API}?q={q}&limit={max(1, min(n, 30))}&include=downloadData,previewData,tagData&sort=Popular"
        if need.what in TYPES:
            url += f"&type={TYPES[need.what]}"
        data = self.get_json(opener, url)
        rows = (data or {}).get("foundAssets") if isinstance(data, dict) else None
        out = []
        for a in rows or []:
            if not isinstance(a, dict) or not a.get("assetId"):
                continue
            aid = str(a["assetId"])
            zips = _zips(a)
            if not zips:
                continue
            out.append(Candidate(
                source=self.id, id=aid, title=tidy(a.get("displayName") or aid),
                url=str(a.get("shortLink") or f"https://ambientcg.com/a/{aid}"),
                what=WHAT.get(str(a.get("dataType")), "texture"), licence="cc0", author="ambientCG",
                preview=str((a.get("previewImage") or {}).get("256-PNG") or ""), access=self.access,
                size=min(z["size"] for z in zips) or None, tags=tuple(tidy(t, 40) for t in (a.get("tags") or [])[:12]),
                extra={"zips": zips, "details": {
                    "formats": sorted({z["attribute"].split("-", 1)[-1] for z in zips if "-" in z["attribute"]})[:6],
                    "resolution": ", ".join(sorted({z["attribute"].split("-", 1)[0] for z in zips if "-" in z["attribute"]},
                                                   key=lambda r: int(r.rstrip("Kk") or 0) if r.rstrip("Kk").isdigit() else 99)[:6]),
                }}))
        return out[:n]

    def _pick(self, zips: list[dict[str, Any]]) -> dict[str, Any]:
        want = [z for z in zips if z["attribute"].upper().startswith(self.resolution + "-")]
        jpg = [z for z in want if "JPG" in z["attribute"].upper()]
        if jpg or want:
            return (jpg or want)[0]
        return sorted(zips, key=lambda z: z["size"] or 1 << 62)[0]

    def fetch(self, cand: Candidate, dest: Any, opener: Opener | None = None) -> Fetched:
        zips = list(cand.extra.get("zips") or [])
        if not zips:
            raise SourceError(f"ambientCG gave no download for “{cand.title}”; search again")
        z = self._pick(zips)
        if z["size"] and z["size"] > self.max_bytes:
            raise SourceError(f"“{cand.title}” is {z['size'] // 1_048_576} MB at this size, over the "
                              "limit; pick a smaller size in Settings → Assets")
        root = Path(dest)
        rel = folder_for(self.id, cand.id)
        safe_unzip(get_bytes(z["link"], opener, max_bytes=self.max_bytes), root / rel, strip_top=False)
        return Fetched(candidate=cand, folder=rel.as_posix(), files=list_files(root, rel), licence="cc0",
                       version=z["attribute"], author="ambientCG")


SOURCES = [AmbientCGSource()]
