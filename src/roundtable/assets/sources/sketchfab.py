"""Sketchfab: STUB, filled by helper 3. The signatures below are frozen.

Search through the Data API v3 (downloadable, CC0 and CC BY only); download only with the owner's own token,
connected in Settings → Assets through the app's key form (``SKETCHFAB_API_TOKEN``, never in a file).
NC and ND models are refused (``licences.judge``).
"""

from __future__ import annotations

from typing import Any, Mapping

from ..model import Candidate, Fetched, Need, Opener, SourceError
from .base import BaseSource

TOKEN_NAME = "SKETCHFAB_API_TOKEN"


class SketchfabSource(BaseSource):
    id = "sketchfab"
    name = "Sketchfab"
    access = "fetch"
    kinds = ("godot-game", "browser-game", "web-app", "other")
    terms_checked = ""
    terms_url = "https://sketchfab.com/developers/download-api/downloading-models"
    home = "https://sketchfab.com"

    def ready(self, settings: Mapping[str, Any]) -> bool:
        return False            # helper 3: terms read and the owner's token connected

    def search(self, need: Need, n: int, opener: Opener) -> list[Candidate]:
        return []               # helper 3

    def fetch(self, cand: Candidate, dest: Any, opener: Opener) -> Fetched:
        raise SourceError("Sketchfab isn't connected yet; connect it in Settings → Assets")


SOURCES: list = []              # helper 3: [SketchfabSource()]
