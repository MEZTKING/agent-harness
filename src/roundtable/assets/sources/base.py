"""What every source shares: settings, JSON over the injected opener, word matching, and the defaults.

An adapter subclasses :class:`BaseSource`, sets the class fields (``id``, ``name``, ``access``, ``kinds``,
``terms_checked``, ``terms_url``) and writes ``search`` (and ``fetch`` when ``access == "fetch"``). A module
lists its sources in ``SOURCES``; ``sources/__init__.py`` finds them, so a new adapter needs no other edit.

A source whose ``terms_checked`` is empty was never read, and stays off (``ready`` is false).
"""

from __future__ import annotations

import json
import re
from typing import Any, Iterable, Mapping

from ..fetch import USER_AGENT, check_address, default_opener
from ..model import Candidate, Fetched, Need, Opener, SourceError

STOP = {"a", "an", "the", "and", "or", "of", "for", "with", "in", "on", "to", "my", "our", "some", "set", "pack",
        "kit", "free", "game", "games", "asset", "assets", "low", "high", "style"}


def words_of(text: Any) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", str(text or "").lower()) if w not in STOP and len(w) > 1]


def overlap(need_words: Iterable[str], *texts: Any) -> int:
    """How many of the need's words appear in the texts (a word counts once; "trees" matches "tree")."""
    hay = set()
    for t in texts:
        for w in words_of(" ".join(t) if isinstance(t, (list, tuple, set)) else t):
            hay.add(w)
            hay.add(w.rstrip("s"))
    return sum(1 for w in set(need_words) if w in hay or w.rstrip("s") in hay)


def enabled(settings: Mapping[str, Any] | None, source_id: str, default: bool = True) -> bool:
    flags = (settings or {}).get("sources") or {}
    v = flags.get(source_id, default) if isinstance(flags, Mapping) else default
    return bool(v)


class BaseSource:
    id: str = ""
    name: str = ""
    access: str = "fetch"
    kinds: tuple[str, ...] = ()
    terms_checked: str = ""
    terms_url: str = ""
    home: str = ""
    engines: tuple[str, ...] = ()   # engines its assets suit; () = any

    def ready(self, settings: Mapping[str, Any]) -> bool:
        return bool(self.terms_checked) and enabled(settings, self.id)

    def search(self, need: Need, n: int, opener: Opener) -> list[Candidate]:  # pragma: no cover - abstract
        raise NotImplementedError

    def fetch(self, cand: Candidate, dest: Any, opener: Opener) -> Fetched:
        raise SourceError(f"{self.name} assets are got on {self.name} itself: tap Open on {self.name}, "
                          "then Already have it")

    def open_url(self, cand: Candidate) -> str:
        return cand.url or self.home

    # -- helpers ---------------------------------------------------------------------------------------
    def get_json(self, opener: Opener | None, url: str, headers: dict[str, str] | None = None,
                 prefix: str = "") -> Any:
        check_address(url)
        status, body = (opener or default_opener)("GET", url, {"User-Agent": USER_AGENT,
                                                               "Accept": "application/json", **(headers or {})}, None)
        if status == 404:
            raise SourceError(f"{self.name} has nothing at that address (HTTP 404)")
        if status == 429:
            raise SourceError(f"{self.name} says too many requests for now; try again in a few minutes")
        if status >= 400:
            raise SourceError(f"{self.name} said no (HTTP {status}); try again later")
        text = body.decode("utf-8", errors="replace")
        if prefix and text.startswith(prefix):
            text = text[len(prefix):]
        try:
            return json.loads(text or "null")
        except json.JSONDecodeError:
            raise SourceError(f"{self.name} sent an answer the harness couldn't read; try again later") from None

    def suits(self, need: Need) -> bool:
        if self.kinds and need.kind and need.kind not in self.kinds:
            return False
        if self.engines and need.engine and need.engine not in self.engines:
            return False
        return True
