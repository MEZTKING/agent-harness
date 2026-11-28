"""The licence table: what each licence lets a project do with a borrowed asset.

The rule: a licence the table doesn't know is **ask**, never "fine". Non-commercial (NC) and no-derivatives
(ND) licences are **refused** (a game may be sold, and fitting an asset into a game changes it). Copyleft code
(GPL and friends) is **ask**: it may be fine for a game given away, but it is never added on its own.

:func:`find` maps the many ways sources spell a licence ("CC0", "cc0-1.0", "Creative Commons Zero",
"GPLv3"…) onto one id. :func:`judge` gives the verdict for one need ("ok", "ask" or "refuse") with a plain
reason. ``plain`` is what the owner reads on a card.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Verdict = Literal["ok", "ask", "refuse"]


@dataclass(frozen=True)
class Licence:
    id: str
    name: str
    plain: str                      # one line for the owner's card
    commercial: bool | None         # may be used in something sold (None = not known)
    credit: bool = False            # the author must be credited
    share_alike: bool = False       # changed versions must keep the same licence
    public_repo: bool = True        # the files may sit in a public repository
    model_input: bool = True        # the files may be sent to an AI model
    licence_file: bool = False      # the licence text must travel with the files
    packed_only: bool = False       # ship it packed inside the game, never as loose files to take
    copyleft_code: bool = False     # code whose licence spreads to the program that uses it
    refused: bool = False           # never used (NC, ND)
    url: str = ""


def _cc(id_: str, name: str, plain: str, *, credit=True, sa=False, nc=False, nd=False, url="") -> Licence:
    return Licence(id_, name, plain, commercial=not nc, credit=credit, share_alike=sa, refused=nc or nd, url=url)


_FREE_NO_CREDIT = "Free to use, no credit needed"
_FREE_CREDIT = "Free to use; credit the author"
_FREE_CREDIT_SA = "Free to use; credit the author, and share changes to it under the same licence"
_NC = "Can't be used in a game or app you sell, so it isn't used"
_ND = "Can't be changed, so it can't be fitted into a game; it isn't used"

TABLE: dict[str, Licence] = {
    "cc0": Licence("cc0", "CC0 1.0 (public domain)", _FREE_NO_CREDIT, True,
                   url="https://creativecommons.org/publicdomain/zero/1.0/"),
    "unlicense": Licence("unlicense", "The Unlicense", _FREE_NO_CREDIT, True, url="https://unlicense.org/"),
    "cc-by-3.0": _cc("cc-by-3.0", "CC BY 3.0", _FREE_CREDIT, url="https://creativecommons.org/licenses/by/3.0/"),
    "cc-by-4.0": _cc("cc-by-4.0", "CC BY 4.0", _FREE_CREDIT, url="https://creativecommons.org/licenses/by/4.0/"),
    "cc-by-sa-3.0": _cc("cc-by-sa-3.0", "CC BY-SA 3.0", _FREE_CREDIT_SA, sa=True,
                        url="https://creativecommons.org/licenses/by-sa/3.0/"),
    "cc-by-sa-4.0": _cc("cc-by-sa-4.0", "CC BY-SA 4.0", _FREE_CREDIT_SA, sa=True,
                        url="https://creativecommons.org/licenses/by-sa/4.0/"),
    "cc-by-nc": _cc("cc-by-nc", "CC BY-NC", _NC, nc=True),
    "cc-by-nc-sa": _cc("cc-by-nc-sa", "CC BY-NC-SA", _NC, nc=True, sa=True),
    "cc-by-nd": _cc("cc-by-nd", "CC BY-ND", _ND, nd=True),
    "cc-by-nc-nd": _cc("cc-by-nc-nd", "CC BY-NC-ND", _NC, nc=True, nd=True),
    "oga-by-3.0": _cc("oga-by-3.0", "OGA-BY 3.0", _FREE_CREDIT,
                      url="https://static.opengameart.org/OGA-BY-3.0.txt"),
    "ofl-1.1": Licence("ofl-1.1", "SIL Open Font Licence 1.1",
                       "Free to use in anything; keep the font's licence file with it", True, licence_file=True,
                       url="https://openfontlicense.org/"),
    "ufl-1.0": Licence("ufl-1.0", "Ubuntu Font Licence 1.0",
                       "Free to use in anything; keep the font's licence file with it", True, licence_file=True),
    "google-fonts": Licence("google-fonts", "A Google Fonts licence (OFL, Apache or UFL)",
                            "Free to use in anything; keep the font's licence file with it", True, licence_file=True,
                            url="https://fonts.google.com/attribution"),
    "mit": Licence("mit", "MIT", "Free to use; keep its licence file with it", True, licence_file=True,
                   url="https://opensource.org/license/mit"),
    "bsd-2-clause": Licence("bsd-2-clause", "BSD 2-Clause", "Free to use; keep its licence file with it", True,
                            licence_file=True),
    "bsd-3-clause": Licence("bsd-3-clause", "BSD 3-Clause", "Free to use; keep its licence file with it", True,
                            licence_file=True),
    "zlib": Licence("zlib", "zlib", "Free to use; keep its licence file with it", True, licence_file=True),
    "bsl-1.0": Licence("bsl-1.0", "Boost Software Licence 1.0", "Free to use; keep its licence file with it", True,
                       licence_file=True),
    "apache-2.0": Licence("apache-2.0", "Apache 2.0", "Free to use; keep its licence file with it", True,
                          licence_file=True, url="https://www.apache.org/licenses/LICENSE-2.0"),
    "mpl-2.0": Licence("mpl-2.0", "Mozilla Public Licence 2.0",
                       "Free to use; changes to its own files must stay open; keep its licence file", True,
                       share_alike=True, licence_file=True),
    "lgpl": Licence("lgpl", "GNU LGPL", "Free to use if kept as a separate part; check with you first", True,
                    share_alike=True, licence_file=True, copyleft_code=True),
    "gpl": Licence("gpl", "GNU GPL", "Free, but the whole game would have to be open source; check with you first",
                   True, share_alike=True, licence_file=True, copyleft_code=True),
    "agpl": Licence("agpl", "GNU AGPL", "Free, but the whole program would have to be open source; check with you first",
                    True, share_alike=True, licence_file=True, copyleft_code=True),
    # Store licences (the adapters for them are helper 3's; the rules live here so the check knows them).
    "fab-standard": Licence("fab-standard", "Fab Standard Licence",
                            "Paid or free on Fab: you may ship it in your game, never share the files", True,
                            public_repo=False, model_input=False, packed_only=True,
                            url="https://www.fab.com/eula"),
    "royalty-free": Licence("royalty-free", "Royalty Free (store licence)",
                            "You may ship it in your game, never share the files", True,
                            public_repo=False, model_input=False, packed_only=True),
    "mixamo": Licence("mixamo", "Mixamo (Adobe) terms",
                      "Free to use inside your game; never share the raw files", True,
                      public_repo=False, model_input=False, packed_only=True),
    "unknown": Licence("unknown", "Not known", "The licence isn't clear, so I'll check with you first", None),
}

ALIASES: dict[str, str] = {
    "cc0": "cc0", "cc0-1.0": "cc0", "cc0 1.0": "cc0", "cc-0": "cc0", "public domain": "cc0",
    "creative commons zero": "cc0", "creative commons 0": "cc0", "pd": "cc0", "publicdomain": "cc0",
    "unlicense": "unlicense", "the unlicense": "unlicense",
    "cc-by": "cc-by-4.0", "cc by": "cc-by-4.0", "cc-by-4.0": "cc-by-4.0", "cc by 4.0": "cc-by-4.0",
    "attribution": "cc-by-4.0", "cc-by-3.0": "cc-by-3.0", "cc by 3.0": "cc-by-3.0",
    "cc-by-sa": "cc-by-sa-4.0", "cc-by-sa-4.0": "cc-by-sa-4.0", "cc by-sa 4.0": "cc-by-sa-4.0",
    "cc-by-sa-3.0": "cc-by-sa-3.0", "cc by-sa 3.0": "cc-by-sa-3.0", "attribution-sharealike": "cc-by-sa-4.0",
    "cc-by-nc": "cc-by-nc", "cc by-nc": "cc-by-nc", "attribution-noncommercial": "cc-by-nc",
    "cc-by-nc-sa": "cc-by-nc-sa", "cc-by-nd": "cc-by-nd", "cc-by-nc-nd": "cc-by-nc-nd",
    "oga-by": "oga-by-3.0", "oga-by-3.0": "oga-by-3.0",
    "ofl": "ofl-1.1", "ofl-1.1": "ofl-1.1", "sil ofl": "ofl-1.1", "open font license": "ofl-1.1",
    "open font licence": "ofl-1.1", "sil open font license": "ofl-1.1", "ufl": "ufl-1.0", "ufl-1.0": "ufl-1.0",
    "google-fonts": "google-fonts",
    "mit": "mit", "expat": "mit", "bsd": "bsd-3-clause", "bsd-2-clause": "bsd-2-clause",
    "bsd-3-clause": "bsd-3-clause", "zlib": "zlib", "bsl-1.0": "bsl-1.0", "boost": "bsl-1.0",
    "apache": "apache-2.0", "apache-2.0": "apache-2.0", "apache 2.0": "apache-2.0", "apache2": "apache-2.0",
    "mpl-2.0": "mpl-2.0", "mpl": "mpl-2.0", "mplv2": "mpl-2.0",
    "lgpl": "lgpl", "gpl": "gpl", "agpl": "agpl",
    "fab-standard": "fab-standard", "fab standard license": "fab-standard", "standard license": "fab-standard",
    "royalty-free": "royalty-free", "royalty free": "royalty-free", "mixamo": "mixamo",
}


def find(raw: object) -> Licence:
    """The table's entry for however a source spells it; the "unknown" entry when it can't be told."""
    s = " ".join(str(raw or "").strip().lower().replace("_", "-").split())
    if not s:
        return TABLE["unknown"]
    if s in TABLE:
        return TABLE[s]
    if s in ALIASES:
        return TABLE[ALIASES[s]]
    squashed = re.sub(r"\s*(license|licence)$", "", s).strip()
    for v in (squashed, squashed.replace(" ", "-")):
        if v in ALIASES:
            return TABLE[ALIASES[v]]
    # GPLv3, GPL-3.0-only, LGPL-2.1-or-later, AGPLv3…
    m = re.match(r"^(a|l)?gpl[\s-]*v?\d", s)
    if m or s in ("gplv2", "gplv3", "lgplv3", "agplv3"):
        return TABLE[{"a": "agpl", "l": "lgpl"}.get((m.group(1) if m else s[0]), "gpl")]
    # Creative Commons written out or with a version: "CC BY-NC 4.0", "Attribution-NonCommercial 3.0"…
    t = s.replace("attribution", "by").replace("noncommercial", "nc").replace("non-commercial", "nc")
    t = t.replace("noderivatives", "nd").replace("noderivs", "nd").replace("sharealike", "sa")
    t = t.replace("creative commons", "cc").replace(" ", "-")
    parts = set(re.split(r"[-/]+", t))
    if "by" in parts and ("cc" in parts or t.startswith("by")):
        nc, nd, sa = "nc" in parts, "nd" in parts, "sa" in parts
        if nc and nd:
            return TABLE["cc-by-nc-nd"]
        if nc:
            return TABLE["cc-by-nc-sa" if sa else "cc-by-nc"]
        if nd:
            return TABLE["cc-by-nd"]
        ver = "3.0" if "3.0" in parts or "3" in parts else "4.0"
        return TABLE[f"cc-by-sa-{ver}" if sa else f"cc-by-{ver}"]
    return TABLE["unknown"]


def judge(licence_id: object, *, for_sale: bool = True, public_repo: bool | None = None,
          code: bool = False) -> tuple[Verdict, str]:
    """("ok" | "ask" | "refuse", a plain reason). ``public_repo`` None = not known (treated as public).
    ``code``: the asset is code going into the program (an add-on), where copyleft matters."""
    lic = find(licence_id)
    if lic.refused:
        return "refuse", lic.plain
    if lic.id == "unknown" or lic.commercial is None:
        return "ask", lic.plain
    if for_sale and not lic.commercial:
        return "refuse", "Can't be used in something you sell"
    if lic.copyleft_code and (code or lic.id in ("gpl", "agpl")):
        return "ask", lic.plain
    if not lic.public_repo and public_repo is not False:
        return "ask", lic.plain + " (it stays out of the project's public files)"
    return "ok", lic.plain


def credit_line(licence_id: object, title: str, author: str = "", url: str = "", source: str = "") -> str:
    """The credit in plain words, e.g. '"Oak Tree" by Ann Example (CC BY 4.0), from Poly Haven'."""
    lic = find(licence_id)
    who = f" by {author}" if author else ""
    where = f", from {source}" if source else ""
    link = f" – {url}" if url else ""
    return f"“{title}”{who} ({lic.name}){where}{link}"
