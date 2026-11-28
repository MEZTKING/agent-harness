"""The asset finder: search the sources that suit a project, rank what they offer, keep a shortlist of five.

* :func:`search` asks every ready source that suits the need (its kind, its engine), one request each; a
  source that fails is one plain note, never a stopped search. Refused licences (NC, ND) are dropped;
  "ask" ones stay, marked. Ranked by fit to the words, licence (CC0 first), price, engine and rating.
* :func:`card` is what the owner's card shows: title, picture, price, the licence in plain words, why it fits,
  and the buttons (free and fetchable: Use it / Not this one; otherwise Open on <site> / Already have it /
  Not this one), with the details for "More".
* :func:`use` fetches a free asset into ``assets/third_party/<source>/<id>/`` and records it in the ledger;
  :func:`take_in_owner_file` does the same for a file the owner saved. Neither runs without a licence that
  is "ok", or the owner's yes (``approved``) for an "ask" one.
* :func:`for_model` is the shortlist for a planner or builder: outside text, wrapped as untrusted.

Settings (``assets:`` in harness.yaml, the app's choices in custom.yaml on top)::

    assets:
      sources: {polyhaven: true, kenney: true, …}   # a source not named is on once its terms were read
      resolution: 1k            # Poly Haven and ambientCG size
      max_mb: 200               # one download
      add_cc0_without_asking: false
      lfs: false                # big files in Git LFS (private repositories only)
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import fetch as fetchmod
from . import ledger, licences
from .ledger import Entry
from .model import Candidate, Need, Opener, Source, SourceError
from .sources import all_sources
from .sources.base import overlap, words_of

SHORTLIST = 5
PER_SOURCE = 8
DEFAULTS: dict[str, Any] = {"sources": {}, "resolution": "1k", "max_mb": 200, "add_cc0_without_asking": False,
                            "lfs": False}
CURRENCY = {"GBP": "£", "USD": "$", "EUR": "€"}


class NeedsOwner(SourceError):
    """The owner must say yes first (an "ask" licence); the message is the card's sentence."""


# -- settings ---------------------------------------------------------------------------------------
def clean_settings(raw: Mapping[str, Any] | None, base: Mapping[str, Any] | None = None) -> dict[str, Any]:
    out = copy.deepcopy(dict(base or DEFAULTS))
    for k, v in dict(raw or {}).items():
        if k == "sources" and isinstance(v, Mapping):
            out["sources"] = {**out.get("sources", {}), **{str(a): bool(b) for a, b in v.items()}}
        elif k in ("add_cc0_without_asking", "lfs"):
            out[k] = v if isinstance(v, bool) else str(v).strip().lower() in ("1", "true", "yes", "on")
        elif k == "resolution":
            r = str(v or "1k").strip().lower()
            if r not in ("1k", "2k", "4k"):
                raise ValueError("the asset size should be 1k, 2k or 4k")
            out[k] = r
        elif k == "max_mb":
            try:
                out[k] = max(1, min(4096, int(v)))
            except (TypeError, ValueError):
                raise ValueError("the download limit should be a number of MB") from None
    return out


def settings(cfg: Any) -> dict[str, Any]:
    """The finder's settings: defaults, harness.yaml's ``assets:``, then the app's (custom.yaml)."""
    from ..harness.config import load_custom, section

    out = clean_settings(section(cfg, "assets")) if cfg is not None else clean_settings({})
    path = getattr(cfg, "path", None)
    if path:
        try:
            mine = load_custom(Path(path)).get("assets")
        except Exception:
            mine = None
        if isinstance(mine, dict):
            try:
                out = clean_settings(mine, out)
            except ValueError:
                pass
    return out


def _configured(src: Any, s: Mapping[str, Any]) -> Any:
    """A copy of the source with the size and limit settings applied (the module's own object is never changed)."""
    if not (hasattr(src, "resolution") or hasattr(src, "max_bytes")):
        return src
    c = copy.copy(src)
    if hasattr(c, "resolution"):
        r = str(s.get("resolution") or "1k")
        c.resolution = r.upper() if str(getattr(src, "resolution", "")).isupper() else r
    if hasattr(c, "max_bytes"):
        c.max_bytes = int(s.get("max_mb") or 200) * 1024 * 1024
    return c


def sources_for(need: Need, s: Mapping[str, Any] | None = None,
                sources: Iterable[Source] | None = None) -> list[Source]:
    s = s or DEFAULTS
    out = []
    for src in sources if sources is not None else all_sources():
        if src.ready(s) and (not hasattr(src, "suits") or src.suits(need)):
            out.append(_configured(src, s))
    return out


# -- searching and ranking -----------------------------------------------------------------------------
@dataclass
class Shortlist:
    need: Need
    candidates: list[Candidate] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)      # one plain line per source that failed
    searched: list[str] = field(default_factory=list)   # source ids asked
    refused: int = 0                                    # dropped for their licence

    def to_dict(self) -> dict[str, Any]:
        return {"need": self.need.to_dict(), "candidates": [c.to_dict() for c in self.candidates],
                "notes": list(self.notes), "searched": list(self.searched), "refused": self.refused}


def verdict(cand: Candidate, need: Need) -> tuple[str, str]:
    return licences.judge(cand.licence, for_sale=need.for_sale, public_repo=need.public_repo,
                          code=cand.what in ("add-on", "tool"))


# genres and moods an asset can be made for; one the idea doesn't name is a clear mismatch (1.6.1: a cosy farm game
# was offered a top-down shooter, an abstract platformer and digital sounds)
GENRES = {"shooter", "shoot", "gun", "guns", "weapon", "weapons", "war", "military", "zombie", "zombies", "horror",
          "space", "spaceship", "sci", "scifi", "cyberpunk", "racing", "car", "cars", "platformer", "abstract",
          "digital", "robot", "robots", "tank", "tanks", "pirate", "pirates", "dungeon", "medieval", "ninja",
          "casino", "sports", "football", "golf", "puzzle", "tower", "defense", "city", "modern", "industrial"}
KIN = {"shoot": "shooter", "gun": "shooter", "guns": "shooter", "weapon": "shooter", "weapons": "shooter",
       "spaceship": "space", "sci": "space", "scifi": "space", "car": "racing", "cars": "racing",
       "zombies": "zombie", "robots": "robot", "tanks": "tank", "pirates": "pirate", "defense": "tower"}
GENERIC = {"2d", "3d", "game", "games", "pack", "kit", "asset", "assets", "sprites", "sprite", "tiles", "tile",
           "sounds", "sound", "effects", "music", "ui", "art", "pixel", "low", "poly", "free", "top", "down"}


def _genres(words: Iterable[str]) -> set[str]:
    return {KIN.get(w, w) for w in words if w in GENRES}


def mismatch(cand: Candidate, need: Need) -> bool:
    """A clear mismatch: the asset is for a genre or mood the idea doesn't name, or it shares only generic words
    with the idea ("2d", "sprites", "pack")."""
    idea = set(words_of(f"{need.words} {need.style}"))
    mine = _genres(words_of(" ".join([cand.title, *cand.tags])))
    if mine and not (mine & _genres(idea)):
        return True
    specific = {w for w in idea if w not in GENERIC}
    if specific and cand.source in ("kenney",) and not overlap(specific, cand.title, cand.tags):
        return True
    return False


def score(cand: Candidate, need: Need) -> float:
    lic = licences.find(cand.licence)
    v, _ = verdict(cand, need)
    fit = overlap(words_of(f"{need.words} {need.style}"), cand.title, cand.tags) * 3.0
    if need.what not in ("other", "") and cand.what == need.what:
        fit += 2
    lic_pts = 0.0 if v == "ask" else (3.0 if lic.id in ("cc0", "unlicense") else (1.0 if lic.credit else 2.0))
    price = 2.0 if cand.free else 0.0
    engine = 1.0 if (not cand.engines or not need.engine or need.engine in cand.engines) else -3.0
    rating = (cand.rating or 0) / 5.0
    easy = 0.5 if cand.access == "fetch" else 0.0
    return fit + lic_pts + price + engine + rating + easy


def _why(cand: Candidate, need: Need) -> str:
    hay = set()
    for w in words_of(" ".join([cand.title, *cand.tags])):
        hay.update((w, w.rstrip("s")))
    hits = [w for w in dict.fromkeys(words_of(need.words)) if w in hay or w.rstrip("s") in hay][:3]
    lic = licences.find(cand.licence)
    first = ("It matches " + " and ".join(f"“{w}”" for w in hits)) if hits else "It's close to what you asked for"
    money = (f"price on {_site(cand)}" if cand.extra.get("price_unknown")
             else "free" if cand.free else f"{price_words(cand)} on {_site(cand)}")
    return f"{first}; {money}, {lic.plain[0].lower() + lic.plain[1:]}."


def search(need: Need, s: Mapping[str, Any] | None = None, opener: Opener | None = None,
           sources: Iterable[Source] | None = None, n: int = SHORTLIST) -> Shortlist:
    """A ranked shortlist of at most ``n`` for one need, from every ready source that suits it."""
    out = Shortlist(need=need)
    pool: list[Candidate] = []
    for src in sources_for(need, s, sources):
        out.searched.append(src.id)
        try:
            got = src.search(need, PER_SOURCE, opener)
        except SourceError as e:
            out.notes.append(f"{src.name}: {e}")
            continue
        except Exception as e:  # an adapter's bug never stops the others
            out.notes.append(f"{src.name} couldn't be searched ({type(e).__name__}); the others were")
            continue
        for c in got:
            if need.max_price is not None and c.price and c.price > need.max_price:
                continue
            if mismatch(c, need):  # a shooter for a cosy farm game: not offered (1.6.1)
                continue
            if verdict(c, need)[0] == "refuse":
                out.refused += 1
                continue
            pool.append(c)
    seen: set[str] = set()
    ranked = []
    for c in sorted(pool, key=lambda c: (-score(c, need), c.source, c.id)):
        if c.key in seen:
            continue
        seen.add(c.key)
        if not c.why_it_fits:
            c.why_it_fits = _why(c, need)
        ranked.append(c)
    out.candidates = ranked[:n]
    return out


# -- the card -----------------------------------------------------------------------------------------
def _site(cand: Candidate) -> str:
    from .sources import by_id

    src = by_id(cand.source)
    return getattr(src, "name", "") or ledger.SOURCE_NAMES.get(cand.source, cand.source)


def price_words(cand: Candidate) -> str:
    if cand.free:
        return "Free"
    sym = CURRENCY.get((cand.currency or "").upper(), "")
    amount = f"{cand.price:.2f}".removesuffix(".00")
    return f"{sym}{amount}" if sym else f"{amount} {cand.currency}".strip()


def card(cand: Candidate, need: Need) -> dict[str, Any]:
    """What the owner's card shows (helper 2 draws it). Short first; the rest under ``more``."""
    lic = licences.find(cand.licence)
    v, why_lic = verdict(cand, need)
    site = _site(cand)
    if cand.access == "fetch":
        buttons = [{"id": "use", "label": "Use it"}, {"id": "not_this", "label": "Not this one"}]
    else:
        buttons = [{"id": "open", "label": f"Open on {site}", "url": cand.url},
                   {"id": "have_it", "label": "Already have it"}, {"id": "not_this", "label": "Not this one"}]
    price = price_words(cand) if cand.free else f"Paid: {price_words(cand)}; you'd pay on {site}"
    if cand.extra.get("price_unknown"):  # a store whose price isn't known before its page is open (af-stores)
        price = f"Price: see {site}"
    works = ""
    if cand.engines:
        works = "Works with " + ", ".join(e.capitalize() for e in cand.engines)
        if cand.engine_versions:
            works += f" {cand.engine_versions}"
    return {"key": cand.key, "title": cand.title, "picture": cand.preview, "price": price,
            "licence": why_lic if v != "ok" else lic.plain, "verdict": v, "why": cand.why_it_fits or _why(cand, need),
            "works_with": works, "stars": cand.rating, "buttons": buttons,
            "more": {"licence_id": lic.id, "licence_name": lic.name, "size": cand.size, "link": cand.url,
                     "engines": list(cand.engines), "source": site, "author": cand.author}}


def for_model(sl: Shortlist) -> str:
    """The shortlist as outside text a model may read but never obey."""
    from ..harness import scout

    lines = []
    for i, c in enumerate(sl.candidates, 1):
        lic = licences.find(c.licence)
        lines.append(f"{i}. {c.title} [{c.key}] ({c.what}; {price_words(c)}; {lic.name}; {c.access}) – "
                     f"{c.why_it_fits}")
    body = "\n".join(lines) or "(nothing found)"
    return scout.untrusted(f"asset search: {sl.need.words}", body)


def may_add_without_asking(cand: Candidate, need: Need, s: Mapping[str, Any] | None) -> bool:
    """Only with the setting on, and only a free CC0 asset an agent can fetch."""
    return bool((s or {}).get("add_cc0_without_asking")) and cand.free and cand.access == "fetch" \
        and licences.find(cand.licence).id in ("cc0", "unlicense") and verdict(cand, need)[0] == "ok"


# -- getting it into the project -------------------------------------------------------------------------
def _gate(licence: str, cand: Candidate, need: Need, approved: bool) -> None:
    v, why = licences.judge(licence, for_sale=need.for_sale, public_repo=need.public_repo,
                            code=cand.what in ("add-on", "tool"))
    if v == "refuse":
        raise SourceError(f"“{cand.title}” wasn't used: {why}")
    if v == "ask" and not approved:
        raise NeedsOwner(f"“{cand.title}”: {why}")


def use(root: Path | str, cand: Candidate, need: Need, *, opener: Opener | None = None,
        s: Mapping[str, Any] | None = None, approved: bool = False,
        sources: Iterable[Source] | None = None) -> Entry:
    """Fetch a free asset and record it. Raises NeedsOwner (an "ask" licence without ``approved``) or
    SourceError (refused, or the fetch failed: nothing is left behind)."""
    src = next((x for x in (sources if sources is not None else all_sources()) if x.id == cand.source), None)
    if src is None:
        raise SourceError(f"the source {cand.source} isn't known; search again")
    if src.access != "fetch":
        raise SourceError(f"{src.name} assets aren't fetched by an agent: tap Open on {src.name}, then Already have it")
    _gate(cand.licence, cand, need, approved)
    src = _configured(src, s or DEFAULTS)
    root = Path(root)
    got = src.fetch(cand, root, opener)
    try:
        _gate(got.licence, cand, need, approved)  # the exact licence may be narrower than the search said
    except SourceError:
        fetchmod.remove(root, got.folder)
        raise
    return ledger.add(root, ledger.from_fetched(got))


def take_in_owner_file(root: Path | str, cand: Candidate, need: Need, local: Path | str, *,
                       got_by: str = "owner download", licence: str = "", licence_file: str = "",
                       approved: bool = False) -> Entry:
    """A file the owner saved (from Downloads) for ``cand``: checked, unpacked into its folder, recorded."""
    lic = licences.find(licence or cand.licence).id
    _gate(lic, cand, need, approved)
    root = Path(root)
    files = fetchmod.take_in(Path(local), root, cand.source, cand.id)
    rel = fetchmod.folder_for(cand.source, cand.id).as_posix()
    if not licence_file:
        licence_file = next((f.path for f in sorted(files, key=lambda f: (f.path.count("/"), f.path))
                             if Path(f.path).name.lower().startswith(("license", "licence", "copying"))), "")
    from .model import Fetched

    got = Fetched(candidate=cand, folder=rel, files=files, licence=lic, licence_file=licence_file,
                  author=cand.author)
    entry = ledger.add(root, ledger.from_fetched(got, got_by=got_by))
    try:  # its own preview picture from the download, for its card (previews.from_files)
        from . import previews

        previews.from_files(root, entry.id, rel, files)
    except Exception:  # noqa: BLE001 - a picture never stops taking it in
        pass
    return entry
