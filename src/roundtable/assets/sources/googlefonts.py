"""Google Fonts: every family is open (OFL, Apache 2.0 or the Ubuntu Font Licence), no key needed.

* Search: ``GET https://fonts.google.com/metadata/fonts`` (keyless; the list Google Fonts' own site reads;
  may start with ``)]}'``) -> ``{"familyMetadataList": [{family, category, stroke, classifications, designers,
  popularity, …}]}``. The documented Developer API needs a key; this list doesn't.
* Fetch: the fonts' public repository on GitHub (google/fonts): ``GET https://api.github.com/repos/google/fonts/
  contents/<ofl|apache|ufl>/<family, lower case, no spaces>`` lists the files with their ``download_url``
  (raw.githubusercontent.com). The folder the family is in says its exact licence; the licence file
  (OFL.txt, LICENSE.txt or UFL.txt) is always kept with the font.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import quote

from ..fetch import folder_for, get_bytes, list_files, put_file
from ..model import Candidate, Fetched, Need, Opener, SourceError, tidy
from .base import BaseSource, overlap, words_of

LIST = "https://fonts.google.com/metadata/fonts"
CONTENTS = "https://api.github.com/repos/google/fonts/contents"
FOLDERS = (("ofl", "ofl-1.1"), ("apache", "apache-2.0"), ("ufl", "ufl-1.0"))
LICENCE_FILES = ("OFL.txt", "LICENSE.txt", "UFL.txt", "LICENCE.txt")
FONT_EXT = (".ttf", ".otf")
MAX_FONT_FILES = 24
MAX_FONT_BYTES = 30 * 1024 * 1024


def slug(family: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(family).lower())


class GoogleFontsSource(BaseSource):
    id = "googlefonts"
    name = "Google Fonts"
    access = "fetch"
    kinds = ()
    terms_checked = "28 November 2026"
    terms_url = "https://developers.google.com/fonts/faq"
    home = "https://fonts.google.com"

    def search(self, need: Need, n: int, opener: Opener | None = None) -> list[Candidate]:
        data = self.get_json(opener, LIST, prefix=")]}'")
        rows = (data or {}).get("familyMetadataList") if isinstance(data, dict) else None
        want = words_of(f"{need.words} {need.style}")
        scored = []
        for f in rows or []:
            if not isinstance(f, dict) or not f.get("family") or f.get("isOpenSource") is False:
                continue
            score = overlap(want, f.get("family", ""), f.get("category", ""), f.get("stroke", "") or "",
                            f.get("classifications") or [])
            if score:
                scored.append((score, int(f.get("popularity") or 1 << 30), f))
        scored.sort(key=lambda x: (-x[0], x[1], x[2]["family"]))
        out = []
        for _, _, f in scored[:n]:
            fam = tidy(f["family"], 80)
            out.append(Candidate(
                source=self.id, id=slug(fam), title=fam,
                url=f"https://fonts.google.com/specimen/{quote(fam.replace(' ', '+'), safe='+')}", what="font",
                licence="google-fonts", author=tidy(", ".join(f.get("designers") or [])), access=self.access,
                size=int(f.get("size") or 0) or None,
                tags=tuple(tidy(x, 40) for x in [f.get("category") or "", *(f.get("classifications") or [])] if x),
                extra={"family": fam}))
        return out

    def fetch(self, cand: Candidate, dest: Any, opener: Opener | None = None) -> Fetched:
        listing, licence = None, ""
        for folder, lic in FOLDERS:
            try:
                listing = self.get_json(opener, f"{CONTENTS}/{folder}/{slug(cand.id)}",
                                        {"Accept": "application/vnd.github+json"})
            except SourceError as e:
                if "404" in str(e):
                    continue
                raise
            licence = lic
            break
        if not isinstance(listing, list):
            raise SourceError(f"couldn't find “{cand.title}” in Google Fonts' files; pick another font")
        fonts = [x for x in listing if isinstance(x, dict) and str(x.get("name", "")).lower().endswith(FONT_EXT)]
        lic_file = next((x for x in listing if isinstance(x, dict) and x.get("name") in LICENCE_FILES), None)
        if not fonts:
            raise SourceError(f"“{cand.title}” has no font files the harness can use; pick another")
        if lic_file is None:
            raise SourceError(f"“{cand.title}” has no licence file to keep with it, so it wasn't used")
        fonts = fonts[:MAX_FONT_FILES]
        if sum(int(x.get("size") or 0) for x in fonts) > MAX_FONT_BYTES:
            raise SourceError(f"“{cand.title}” is too big for a font; pick another")
        root = Path(dest)
        rel = folder_for(self.id, cand.id)
        target = root / rel
        if target.exists():
            shutil.rmtree(target)
        try:
            for x in [*fonts, lic_file]:
                put_file(get_bytes(str(x.get("download_url") or ""), opener, max_bytes=MAX_FONT_BYTES),
                         target, str(x["name"]))
        except BaseException:
            shutil.rmtree(target, ignore_errors=True)
            raise
        return Fetched(candidate=cand, folder=rel.as_posix(), files=list_files(root, rel), licence=licence,
                       licence_file=(rel / str(lic_file["name"])).as_posix(), author=cand.author)


SOURCES = [GoogleFontsSource()]
