"""Fab (fab.com, with Quixel Megascans): STUB, filled by helper 3. The signatures below are frozen.

The owner's answer (28 November 2026): no agent ever presses "Add to Project". The app opens the right screen
in Unreal on the owner's PC and the owner presses it. Fab has no public API and its terms forbid automated
access, so this adapter makes **no network call of its own**: candidates come from the harness's public web
search (``site:fab.com``) and from listing pages the owner's own browser shows; the harness never signs in,
never stores an Epic password and never presses Buy.
"""

from __future__ import annotations

from typing import Any, Mapping

from ..model import Candidate, Fetched, Need, Opener, SourceError
from .base import BaseSource


class FabSource(BaseSource):
    id = "fab"
    name = "Fab"
    access = "on_pc"
    kinds = ()
    engines = ("unreal",)
    terms_checked = ""          # helper 3 sets it once the terms were read in the owner's browser
    terms_url = "https://www.fab.com/eula"
    home = "https://www.fab.com"

    def ready(self, settings: Mapping[str, Any]) -> bool:
        return False            # helper 3

    def search(self, need: Need, n: int, opener: Opener) -> list[Candidate]:
        return []               # helper 3: from web search results and listing pages, never from fab.com itself

    def fetch(self, cand: Candidate, dest: Any, opener: Opener) -> Fetched:
        raise SourceError("Fab assets are added on your PC: tap Open on Fab, get it there, then Already have it")

    def open_url(self, cand: Candidate) -> str:
        return cand.url or self.home


SOURCES: list = []              # helper 3: [FabSource()]
