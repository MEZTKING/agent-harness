"""The link-only sources (Mixamo, itch.io, OpenGameArt, BlenderKit; Unity "not built"): STUB, filled by helper 3.
The signatures below are frozen.

Each is a card: "Open on <site>" (the owner gets it there), then "Already have it" (the file they saved is taken
in with ``fetch.take_in``). The harness never signs in to any of them.
"""

from __future__ import annotations

from typing import Any, Mapping

from ..model import Candidate, Fetched, Need, Opener, SourceError
from .base import BaseSource


class LinkSource(BaseSource):
    access = "owner_taps"

    def __init__(self, id: str, name: str, home: str, kinds: tuple[str, ...] = (), licence_hint: str = "unknown",
                 terms_url: str = "", terms_checked: str = ""):
        self.id, self.name, self.home, self.kinds = id, name, home, tuple(kinds)
        self.licence_hint, self.terms_url, self.terms_checked = licence_hint, terms_url, terms_checked

    def ready(self, settings: Mapping[str, Any]) -> bool:
        return False            # helper 3

    def search(self, need: Need, n: int, opener: Opener) -> list[Candidate]:
        return []               # helper 3

    def fetch(self, cand: Candidate, dest: Any, opener: Opener) -> Fetched:
        raise SourceError(f"{self.name} assets are got by you on {self.name}: tap Open on {self.name}, then "
                          "Already have it")


SOURCES: list = []              # helper 3: the LinkSource rows
