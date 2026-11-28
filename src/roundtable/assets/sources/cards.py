"""The link-only sources: Mixamo, itch.io, OpenGameArt, BlenderKit, Quaternius, Poly Pizza; Unity "not built".

Each is a card: "Open on <site>" (the owner gets it there, signed in as themselves), then "Already have it" (the
file they saved is taken in with ``finder.take_in_owner_file``). The harness never signs in to any of them, never
buys, and never reads the sites themselves: candidates come from the harness's own public web search
(``site:<domain> …``, through ``harness/websearch.py``), so the only requests go to the search engine. A test
fails if the opener is ever called with one of these sites' addresses (:func:`guarded`).

Terms, read 28 November 2026 (what each row's ``terms_checked`` records):

* **Mixamo** – Adobe's Mixamo Additional Terms (23 June 2021) forbid using anything from it "to directly or
  indirectly create, train, test, or otherwise improve any machine learning algorithms or artificial intelligence
  systems"; it needs an Adobe sign-in and has no API. Licence id ``mixamo``: never sent to a model, never in a
  public repository. Owner taps.
* **itch.io** – its terms forbid "harvesting or collecting information" and misusing its interface; it has no
  search API for others' pages. Every pack has its own licence (read from the zip or typed by the owner): the
  licence starts as "unknown", so the owner is asked. Owner taps.
* **OpenGameArt** – no API; its robots.txt blocks AI crawlers by name (ClaudeBot, GPTBot…) and every other
  reader from ``/search/``. Licences per item (CC0, CC BY, CC BY-SA, OGA-BY, GPL): "unknown" until the owner's
  file is taken in. Owner taps.
* **BlenderKit** (now "Blendkit", blendkit.com) – assets are Royalty Free (commercial use, no credit, never
  resold on their own) or CC0, got through its own add-on in Blender, signed in by the owner. Licence id
  ``royalty-free`` until the owner says it was a CC0 one. On the PC (the add-on), the finder only records it.
* **Quaternius** – every pack is CC0 or QAL ("no direct reselling"), credit not required (its FAQ); downloads
  from its own pages and Patreon. Owner taps; "unknown" licence until the pack's own .txt is read.
* **Poly Pizza** – its pages and API documentation refused to load for this reading (HTTP 403), so its terms
  were never read: the row stays off (``terms_checked`` empty) until they are, in the owner's browser.
* **Unity Asset Store** – not built (there is no Unity kind); always off.
"""

from __future__ import annotations

import contextlib
import contextvars

import re
from typing import Any, Callable, Mapping
from urllib.parse import quote, urlsplit

from ..model import Candidate, Fetched, Need, Opener, SourceError, safe_id, tidy, what_of
from .base import BaseSource, enabled, words_of

TERMS_READ = "28 November 2026"
MAX_HITS = 8

# ``web(query, n, opener) -> [{title, url, snippet}]``; the harness's own web search unless a test gives another.
WebSearch = Callable[[str, int, "Opener | None"], list[dict[str, str]]]


# (web search settings, project folder) for the asset search under way: harness/assetstage.py sets it (``searching``)
# so the owner's own engine and keys are used and each search is counted in the project's daily web count
SEARCHING: contextvars.ContextVar[tuple[dict[str, Any], Any] | None] = contextvars.ContextVar("asset_search",
                                                                                              default=None)


@contextlib.contextmanager
def searching(settings: dict[str, Any] | None, root: Any = None):
    token = SEARCHING.set((settings or {}, root))
    try:
        yield
    finally:
        SEARCHING.reset(token)


def web_search(query: str, n: int, opener: Opener | None = None) -> list[dict[str, str]]:
    """The harness's public web search (``harness/websearch.py``, its keyless engine when no key is set)."""
    from pathlib import Path

    from ...harness import websearch

    s, root = SEARCHING.get() or ({}, None)
    try:
        _, hits, _ = websearch.search(query, n, s if s else websearch.clean_settings({}), opener)
    except websearch.SearchError as e:
        raise SourceError(f"the web search didn't answer ({e}); try again later") from None
    if root is not None:
        try:
            websearch._bump(Path(root), "searches", "(assets)")
        except OSError:
            pass
    return hits


def host_of(url: str) -> str:
    try:
        return (urlsplit(str(url or "")).hostname or "").lower()
    except ValueError:
        return ""


def on_site(url: str, domains: tuple[str, ...]) -> bool:
    h = host_of(url)
    return any(h == d or h.endswith("." + d) for d in domains)


def guarded(opener: Opener | None, domains: tuple[str, ...], name: str) -> Opener | None:
    """The opener, refusing any request to the store's own sites (their terms forbid automated reading)."""
    if opener is None:
        from ...harness.websearch import default_opener as opener  # the search engine's, never the store's

    def guard(method: str, url: str, headers: dict[str, str], data: bytes | None) -> tuple[int, bytes]:
        if on_site(url, domains):
            raise SourceError(f"the harness never reads {name} itself; open it on {name} instead")
        return opener(method, url, headers, data)

    return guard


_SUFFIX = re.compile(r"\s*[|·–—-]\s*(fab|fab\.com|itch\.io|opengameart(\.org)?|mixamo|blenderkit|blendkit|"
                     r"quaternius|poly pizza|freesound(\.org)?|sketchfab)\s*$", re.I)


def clean_title(raw: Any) -> str:
    t = tidy(raw, 160)
    for _ in range(2):
        t = _SUFFIX.sub("", t).strip()
    return t


def hits_to_candidates(src: Any, hits: list[dict[str, str]], need: Need, n: int, *, path: re.Pattern[str],
                       licence: str = "unknown", why: str = "") -> list[Candidate]:
    """Search hits on the source's own site whose address looks like one asset's page, as candidates."""
    out: list[Candidate] = []
    seen: set[str] = set()
    for h in hits:
        url = str(h.get("url") or "")
        if not url.startswith("https://") or not on_site(url, src.domains):
            continue
        m = path.search(urlsplit(url).path)
        if not m:
            continue
        if getattr(src, "subdomain_only", False):
            sub = host_of(url).split(".")[0]
            if host_of(url) in src.domains or sub == "www":
                continue
            aid = safe_id(f"{sub}-{m.group(1)}")
        else:
            aid = safe_id(m.group(1))
        if aid in seen:
            continue
        seen.add(aid)
        title = clean_title(h.get("title")) or aid
        snippet = tidy(h.get("snippet"), 300)
        out.append(Candidate(
            source=src.id, id=aid, title=title, url=url.split("#", 1)[0], what=_what(need, title, snippet),
            licence=licence, engines=tuple(getattr(src, "engines", ()) or ()), access=src.access,
            why_it_fits=why, extra={"snippet": snippet, "found_by": "web search",
                   "price_unknown": not getattr(src, "free_site", False)}))
        if len(out) >= n:
            break
    return out


def _what(need: Need, title: str, snippet: str) -> str:
    w = what_of(f"{title} {snippet}")
    return need.what if need.what not in ("", "other") and w in ("other", "kit") else w


class LinkSource(BaseSource):
    access = "owner_taps"

    def __init__(self, id: str, name: str, home: str, kinds: tuple[str, ...] = (), licence_hint: str = "unknown",
                 terms_url: str = "", terms_checked: str = ""):
        self.id, self.name, self.home, self.kinds = id, name, home, tuple(kinds)
        self.licence_hint, self.terms_url, self.terms_checked = licence_hint, terms_url, terms_checked
        self.domains: tuple[str, ...] = (host_of(home).removeprefix("www."),)
        self.path = re.compile(r"^/(.+?)/?$")
        self.query_words = ""            # added to the search ("free asset", "animation"…)
        self.why = ""                    # a plain sentence for the card when the search says little
        self.not_built = False           # Unity: listed so the owner sees it was thought of
        self.subdomain_only = False      # itch.io: a pack lives at <author>.itch.io/<pack>
        self.free_site = False           # every asset there is free (else the card says "price: see <site>")
        self.web: WebSearch | None = None

    def ready(self, settings: Mapping[str, Any]) -> bool:
        return not self.not_built and bool(self.terms_checked) and enabled(settings, self.id)

    def search(self, need: Need, n: int, opener: Opener) -> list[Candidate]:
        if self.not_built or not words_of(need.words):
            return []
        q = f"site:{self.domains[0]} {need.words} {need.style} {self.query_words}"
        hits = (self.web or web_search)(" ".join(q.split()), MAX_HITS, guarded(opener, self.domains, self.name))
        return hits_to_candidates(self, hits, need, n, path=self.path, licence=self.licence_hint, why=self.why)

    def fetch(self, cand: Candidate, dest: Any, opener: Opener) -> Fetched:
        raise SourceError(f"{self.name} assets are got by you on {self.name}: tap Open on {self.name}, then "
                          "Already have it")


def _row(id: str, name: str, home: str, *, kinds: tuple[str, ...] = (), licence: str = "unknown",
         terms_url: str, checked: str = TERMS_READ, path: str, domains: tuple[str, ...] = (),
         engines: tuple[str, ...] = (), access: str = "owner_taps", query: str = "", why: str = "",
         not_built: bool = False) -> LinkSource:
    s = LinkSource(id, name, home, kinds, licence, terms_url, checked)
    s.path = re.compile(path)
    if domains:
        s.domains = domains
    s.engines, s.access, s.query_words, s.why, s.not_built = engines, access, query, why, not_built
    return s


GAMES = ("godot-game", "browser-game", "android-app", "other")


class MixamoSource(LinkSource):
    """Mixamo is one app page behind an Adobe sign-in: no web search finds single animations, so for an animation
    need the card simply opens Mixamo's own search with the need's words. No request is made at all."""

    def search(self, need: Need, n: int, opener: Opener) -> list[Candidate]:
        words = words_of(need.words)
        if not words or not (need.what == "animation" or {"animation", "animations", "walk", "run", "jump",
                                                          "dance", "idle", "attack", "mocap"} & set(words)):
            return []
        q = " ".join(words[:4])
        return [Candidate(source=self.id, id=safe_id(f"search-{q}"), title=f"Mixamo animations: {q}",
                          url=f"{self.home}/#/?page=1&query={quote(q)}&type=Motion%2CMotionPack", what="animation",
                          licence="mixamo", engines=("unreal", "godot", "blender"), access=self.access,
                          author="Adobe Mixamo", why_it_fits=self.why, extra={"price_unknown": False})]


MIXAMO = MixamoSource("mixamo", "Mixamo", "https://www.mixamo.com", ("godot-game", "other"), "mixamo",
                      "https://wwwimages2.adobe.com/content/dam/cc/en/legal/servicetou/Mixamo-Addl-Terms-en_US-20210623.pdf",
                      TERMS_READ)
MIXAMO.why = "Free character animations from Adobe; you sign in and download them yourself."

ITCH = _row("itch", "itch.io", "https://itch.io", kinds=GAMES,
            terms_url="https://itch.io/docs/legal/terms", path=r"^/([a-z0-9][a-z0-9_-]{1,80})/?$",
            domains=("itch.io",), query="asset pack")
ITCH.subdomain_only = True                                    # <author>.itch.io/<pack>

OPENGAMEART = _row("opengameart", "OpenGameArt", "https://opengameart.org", kinds=GAMES,
                   terms_url="https://opengameart.org/robots.txt", path=r"^/content/([a-z0-9][a-z0-9-]{1,120})/?$")

BLENDERKIT = _row("blenderkit", "BlenderKit", "https://www.blenderkit.com", kinds=("godot-game", "other"),
                  licence="royalty-free", terms_url="https://www.blenderkit.com/docs/licenses/",
                  path=r"^/(?:get-blenderkit/|asset-gallery-detail/)([0-9a-f-]{8,40})/?$",
                  domains=("blenderkit.com", "blendkit.com"), engines=("blender",), access="on_pc",
                  why="Added in Blender through BlenderKit's own add-on, signed in by you.")

QUATERNIUS = _row("quaternius", "Quaternius", "https://quaternius.com", kinds=("godot-game", "browser-game", "other"),
                  terms_url="https://quaternius.com/faq.html", path=r"^/packs/([a-z0-9_-]{2,80})(?:\.html)?/?$",
                  query="low poly")

POLYPIZZA = _row("polypizza", "Poly Pizza", "https://poly.pizza", kinds=("godot-game", "browser-game", "other"),
                 terms_url="https://poly.pizza", checked="", path=r"^/m/([A-Za-z0-9_-]{4,40})/?$")

UNITY = _row("unity", "Unity Asset Store", "https://assetstore.unity.com", engines=("unity",), checked="",
             terms_url="https://unity.com/legal/as-terms", path=r"^/packages/(.+?)/?$", not_built=True)

OPENGAMEART.free_site = QUATERNIUS.free_site = POLYPIZZA.free_site = True

SOURCES: list = [MIXAMO, ITCH, OPENGAMEART, BLENDERKIT, QUATERNIUS, POLYPIZZA, UNITY]
