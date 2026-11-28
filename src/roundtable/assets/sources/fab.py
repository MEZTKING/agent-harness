"""Fab (fab.com, with Quixel Megascans): Unreal kits, models, materials; paid or free, one account (Epic's).

The owner's answers (28 November 2026): no agent ever presses "Add to Project", "Buy" or "Add to library"; the app
opens the right screen in Unreal (or the Fab page) on the owner's PC and the owner presses it. The owner buys what
is needed; the harness never signs in and never stores an Epic password.

Terms (read 28 November 2026): Fab has no public API, and its Terms of Service forbid reaching the service or its
content "through automated means, including use of scripts, crawlers or similar technologies" (fab.com's own page
would not load for an automatic reader; the wording was read through search, and should be read once more in the
owner's browser). So this adapter makes **no request to Fab at all** (``cards.guarded`` refuses one) and
candidates come from two allowed places only:

1. **the harness's public web search** (``site:fab.com …``): titles and links only, so the card says "price: see
   Fab" until the owner opens it;
2. **the owner's own library**, written on their PC by ``assets/onpc.py`` from what they already have (the files
   the Epic launcher has on disk, or the list the owner's own editor shows): ``LIBRARY_FILE``.

A listing page the owner's own browser shows (Claude in Chrome on their PC, at a person's pace) can be turned into
a full candidate with :func:`from_listing`: price, licence, engine versions, rating, the NoAI tag. Every Fab asset
is recorded under the Fab Standard Licence (never in a public repository, never sent to a model) unless its page
says CC BY.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping

from ..model import Candidate, Fetched, Need, Opener, SourceError, safe_id, tidy, what_of
from . import cards
from .base import BaseSource, overlap, words_of

DOMAINS = ("fab.com",)
LISTING = re.compile(r"^/listings/([0-9a-f][0-9a-f-]{7,40})/?$", re.I)
LIBRARY_FILE = Path.home() / ".roundtable" / "assets" / "fab_library.json"   # written by onpc.save_library


def read_library(path: Path | None = None) -> list[dict[str, Any]]:
    """What the owner already has on Fab, as saved on their PC (``onpc.save_library``); [] when nothing is."""
    try:
        raw = json.loads(Path(path or LIBRARY_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = raw.get("items") if isinstance(raw, dict) else raw
    return [r for r in rows or [] if isinstance(r, Mapping) and r.get("title")]


class FabSource(BaseSource):
    id = "fab"
    name = "Fab"
    access = "on_pc"
    kinds = ()
    engines = ("unreal",)
    terms_checked = "28 November 2026"
    terms_url = "https://www.fab.com/eula"
    home = "https://www.fab.com"
    domains = DOMAINS

    def __init__(self, library: list[dict[str, Any]] | None = None, web: cards.WebSearch | None = None):
        self.library = library          # None: read LIBRARY_FILE at search time
        self.web = web

    # -- finding -------------------------------------------------------------------------------------------
    def search(self, need: Need, n: int, opener: Opener) -> list[Candidate]:
        want = words_of(f"{need.words} {need.style}")
        if not want:
            return []
        out = self.owned(need, n)
        if len(out) < n:
            q = " ".join(f"site:fab.com {need.words} {need.style}".split())
            hits = (self.web or cards.web_search)(q, cards.MAX_HITS, cards.guarded(opener, DOMAINS, self.name))
            have = {c.id for c in out}
            for c in cards.hits_to_candidates(self, hits, need, n, path=LISTING, licence="fab-standard"):
                if c.id not in have:
                    c.why_it_fits = ""   # the finder writes it; the price line says "see Fab"
                    out.append(c)
        return out[:n]

    def owned(self, need: Need, n: int) -> list[Candidate]:
        """Matches from the owner's own library, best first: they cost nothing more."""
        want = words_of(f"{need.words} {need.style}")
        rows = self.library if self.library is not None else read_library()
        scored = []
        for r in rows:
            score = overlap(want, r.get("title", ""), r.get("tags", []))
            if score:
                scored.append((score, str(r.get("title")), r))
        scored.sort(key=lambda x: (-x[0], x[1]))
        out = []
        for _, title, r in scored[:n]:
            lid = str(r.get("listing_id") or "")
            url = f"{self.home}/listings/{lid}" if LISTING.match(f"/listings/{lid}") else self.home + "/library"
            out.append(Candidate(
                source=self.id, id=safe_id(lid or r.get("id") or title), title=tidy(title), url=url,
                what=what_of(r.get("what") or title), price=None, licence=str(r.get("licence") or "fab-standard"),
                engines=("unreal",), engine_versions=tidy(r.get("engine_versions"), 40), access=self.access,
                author=tidy(r.get("author"), 80), why_it_fits="You already have it in your Fab library.",
                extra={"owned": True, "price_unknown": False, "vault_folder": str(r.get("folder") or "")}))
        return out

    def suits(self, need: Need) -> bool:
        return not need.engine or need.engine == "unreal"

    def fetch(self, cand: Candidate, dest: Any, opener: Opener) -> Fetched:
        raise SourceError("Fab assets are added on your PC: tap Open on Fab, get it there, then Already have it")

    def open_url(self, cand: Candidate) -> str:
        if cand.url and cards.on_site(cand.url, DOMAINS) and cand.url.startswith("https://"):
            return cand.url
        return self.home


SOURCES: list = [FabSource()]


# -- a listing page the owner's own browser shows -------------------------------------------------------------
_PRICE = re.compile(r"(?:(?P<sym>[£$€])\s?(?P<a>\d{1,5}(?:[.,]\d{2})?)|(?P<b>\d{1,5}(?:[.,]\d{2})?)\s?(?P<cur>GBP|USD|EUR))")
_CUR = {"£": "GBP", "$": "USD", "€": "EUR"}
_VERSIONS = re.compile(r"(?:Unreal Engine|UE)\s*(?:versions?)?:?\s*(5\.\d+)\s*(?:[-–—]|to)\s*(5\.\d+)", re.I)
_ONE_VERSION = re.compile(r"(?:Unreal Engine|UE)\s*(5\.\d+)", re.I)
_RATING = re.compile(r"\b([0-5](?:\.\d)?)\s*(?:out of 5|/\s*5|★|stars?)", re.I)


def from_listing(url: str, page_text: str) -> Candidate:
    """A Fab listing page, as the owner's own browser showed it (plain text), as a full candidate.

    Outside text: read for a few facts, never obeyed. Raises SourceError when the address isn't a Fab listing."""
    from urllib.parse import urlsplit

    if not cards.on_site(url, DOMAINS) or not str(url).startswith("https://"):
        raise SourceError("that isn't a Fab listing's address; open the asset on Fab and try again")
    m = LISTING.search(urlsplit(url).path)
    if not m:
        raise SourceError("that isn't a Fab listing's address; open the asset on Fab and try again")
    text = " ".join(str(page_text or "").split())[:50_000]
    lines = [tidy(x, 160) for x in str(page_text or "").splitlines() if tidy(x, 160)]
    title = cards.clean_title(lines[0]) if lines else m.group(1)
    price: float | None = None
    currency = ""
    if not re.search(r"\bfree\b", text[:2000], re.I):
        pm = _PRICE.search(text)
        if pm:
            amount = (pm.group("a") or pm.group("b") or "0").replace(",", ".")
            price, currency = float(amount), _CUR.get(pm.group("sym") or "", pm.group("cur") or "")
    low = text.lower()
    if re.search(r"\bcc[- ]?by\b|creative commons attribution", low) and "standard licen" not in low:
        licence = "cc-by-4.0"
    else:
        licence = "fab-standard"
    vm = _VERSIONS.search(text)
    versions = f"{vm.group(1)}–{vm.group(2)}" if vm else ""
    if not versions:
        one = _ONE_VERSION.findall(text)
        versions = (one[0] if len(set(one)) == 1 else f"{min(one)}–{max(one)}") if one else ""
    rm = _RATING.search(text)
    unreal_only = bool(re.search(r"unreal engine only|only (?:for|in) unreal", low))
    other_formats = bool(re.search(r"\b(fbx|gltf|glb|obj|blend)\b", low))
    engines = ("unreal",) if unreal_only or not other_formats else ()
    no_ai = bool(re.search(r"\bno ?ai\b", low))
    return Candidate(
        source="fab", id=safe_id(m.group(1)), title=title or m.group(1), url=url.split("?", 1)[0], what=what_of(title),
        price=price, currency=currency, licence=licence, engines=engines,
        engine_versions=versions, rating=float(rm.group(1)) if rm else None, access="on_pc",
        extra={"found_by": "your browser", "price_unknown": False, "no_ai": no_ai, "unreal_only": unreal_only})
