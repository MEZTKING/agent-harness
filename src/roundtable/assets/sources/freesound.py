"""Freesound: STUB, filled by helper 3. The signatures below are frozen.

The owner's answer (28 November 2026): one tap for the owner; no automatic download for a game that may be
sold (Freesound's API is free for non-commercial use only). Search and previews with a token through the
app's key form (``FREESOUND_API_KEY``); CC0 and CC BY only, NC refused.
"""

from __future__ import annotations

from typing import Any, Mapping

from ..model import Candidate, Fetched, Need, Opener, SourceError
from .base import BaseSource

TOKEN_NAME = "FREESOUND_API_KEY"


class FreesoundSource(BaseSource):
    id = "freesound"
    name = "Freesound"
    access = "owner_taps"
    kinds = ()
    terms_checked = ""
    terms_url = "https://freesound.org/docs/api/terms_of_use.html"
    home = "https://freesound.org"

    def ready(self, settings: Mapping[str, Any]) -> bool:
        return False            # helper 3

    def search(self, need: Need, n: int, opener: Opener) -> list[Candidate]:
        return []               # helper 3

    def fetch(self, cand: Candidate, dest: Any, opener: Opener) -> Fetched:
        raise SourceError("Freesound sounds are saved by you with one tap: tap Open on Freesound")


SOURCES: list = []              # helper 3: [FreesoundSource()]
