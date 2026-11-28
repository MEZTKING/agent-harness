"""Freesound (freesound.org): real recorded sounds, CC0 and CC BY only. One tap for the owner, never fetched.

The owner's answer (28 November 2026): one tap; no automatic download for a game that may be sold.

Terms (read 28 November 2026, https://freesound.org/docs/api/terms_of_use.html and
https://freesound.org/help/tos_api/): "You can use the Freesound API for free only for non-commercial purposes"
(commercial terms "negotiated on a case by case basis"); one key per application; "reasonable" request volume;
no "robots, spiders, scraping"; credit the sound's author as its licence says. So:

* **a project marked "just for me" (not for sale)**, with the owner's key connected through the app's key form
  (``FREESOUND_API_KEY``, read only with ``core.secrets``): one search through the API,
  ``GET https://freesound.org/apiv2/search/text/?query=…&filter=license:("Creative Commons 0" OR "Attribution")
  &fields=id,name,username,license,previews,images,duration,tags,url&page_size=n`` with ``Authorization: Token …``,
  so the card has the licence, a waveform picture and a preview to listen to;
* **a project that may be sold** (or no key): the API is not used at all; the harness's public web search
  (``site:freesound.org``) finds sound pages, and the card says "licence: check on Freesound";
* either way the card's one button opens the sound's page; the owner downloads it (signed in as themselves), and
  "Already have it" takes the file from their Downloads (``finder.take_in_owner_file``). NC sounds are refused.
"""

from __future__ import annotations

import re
from typing import Any, Mapping
from urllib.parse import urlencode

from ...core import secrets as vault
from ..model import Candidate, Fetched, Need, Opener, SourceError, safe_id, tidy
from . import cards
from .base import BaseSource, enabled, words_of

TOKEN_NAME = "FREESOUND_API_KEY"
API = "https://freesound.org/apiv2/search/text/"
DOMAINS = ("freesound.org",)
SOUND_PAGE = re.compile(r"^/people/[^/]{1,80}/sounds/(\d{1,10})/?$")
FIELDS = "id,name,username,license,previews,images,duration,tags,url"

vault.remember_name(TOKEN_NAME)                  # a worker's commands never see it (safeenv.py)


def licence_of(raw: Any) -> str:
    """Our licence id for Freesound's licence (its address or its name); "" for one the owner doesn't allow."""
    s = str(raw or "").strip().lower()
    if "publicdomain/zero" in s or s in ("creative commons 0", "cc0"):
        return "cc0"
    m = re.search(r"/licenses/by/(\d\.\d)", s)
    if m:
        return "cc-by-3.0" if m.group(1).startswith("3") else "cc-by-4.0"
    if s == "attribution":
        return "cc-by-4.0"
    return ""                                     # NC, Sampling+ and the rest: never offered


class FreesoundSource(BaseSource):
    id = "freesound"
    name = "Freesound"
    access = "owner_taps"
    kinds = ()
    terms_checked = "28 November 2026"
    terms_url = "https://freesound.org/docs/api/terms_of_use.html"
    home = "https://freesound.org"
    domains = DOMAINS

    def __init__(self, web: cards.WebSearch | None = None):
        self.web = web

    def ready(self, settings: Mapping[str, Any]) -> bool:
        return bool(self.terms_checked) and enabled(settings, self.id)

    def suits(self, need: Need) -> bool:
        return need.what in ("sound", "music", "other", "")

    @staticmethod
    def uses_api(need: Need) -> bool:
        """The API only for a project that isn't for sale, and only with the owner's key."""
        return not need.for_sale and vault.has(TOKEN_NAME)

    def search(self, need: Need, n: int, opener: Opener) -> list[Candidate]:
        words = " ".join(f"{need.words} {need.style}".split())
        if not words_of(words):
            return []
        if self.uses_api(need):
            return self._api(words, n, opener)
        hits = (self.web or cards.web_search)(f"site:freesound.org {words}", cards.MAX_HITS,
                                               cards.guarded(opener, DOMAINS, self.name))
        out = cards.hits_to_candidates(self, hits, need, n, path=SOUND_PAGE, licence="unknown")
        for c in out:
            c.what = "music" if need.what == "music" else "sound"
            c.extra["price_unknown"] = False      # every sound there is free; the licence is what varies
        return out

    def _api(self, words: str, n: int, opener: Opener) -> list[Candidate]:
        q = urlencode({"query": words, "filter": 'license:("Creative Commons 0" OR "Attribution")',
                       "fields": FIELDS, "page_size": max(1, min(n, 15))})
        data = self.get_json(opener, f"{API}?{q}", {"Authorization": f"Token {vault.get(TOKEN_NAME) or ''}"})
        rows = data.get("results") if isinstance(data, Mapping) else None
        out = []
        for r in rows if isinstance(rows, list) else []:
            if not isinstance(r, Mapping) or not r.get("id"):
                continue
            lic = licence_of(r.get("license"))
            if not lic:
                continue
            sid = safe_id(r["id"])
            user = tidy(r.get("username"), 80)
            url = str(r.get("url") or "")
            if not (url.startswith("https://") and cards.on_site(url, DOMAINS)):
                url = f"https://freesound.org/s/{sid}/"
            previews = r.get("previews") or {}
            images = r.get("images") or {}
            out.append(Candidate(
                source=self.id, id=sid, title=tidy(r.get("name")) or sid, url=url, what="sound", licence=lic,
                author=user, preview=str(images.get("waveform_m") or ""), access=self.access,
                tags=tuple(tidy(t, 40) for t in (r.get("tags") or [])[:12]),
                extra={"listen": str(previews.get("preview-hq-mp3") or previews.get("preview-lq-mp3") or ""),
                       "seconds": float(r.get("duration") or 0), "price_unknown": False, "from_api": True}))
            if len(out) >= n:
                break
        return out

    def fetch(self, cand: Candidate, dest: Any, opener: Opener) -> Fetched:
        raise SourceError("Freesound sounds are saved by you with one tap: tap Open on Freesound")

    def open_url(self, cand: Candidate) -> str:
        return cand.url if cards.on_site(cand.url, DOMAINS) and cand.url.startswith("https://") else self.home


SOURCES: list = [FreesoundSource()]
