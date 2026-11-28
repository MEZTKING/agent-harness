"""Kenney (kenney.nl): game-ready 2D and 3D packs and sounds, all CC0.

No API. kenney.nl's robots.txt (read 28 November 2026) asks every automated reader, and AI agents by name, to
stay off its asset pages and downloads, so this adapter never touches the network: it searches a small list
kept in the harness (``assets/data/kenney_packs.json``), and the owner gets a pack with one tap (the card opens
the pack's page; they press Download). The zip they saved is then taken in through ``fetch.take_in`` and
recorded as CC0.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..model import Candidate, Need, Opener, tidy
from .base import BaseSource, overlap, words_of

DATA = Path(__file__).resolve().parents[1] / "data" / "kenney_packs.json"


@lru_cache(maxsize=1)
def packs() -> list[dict[str, Any]]:
    try:
        return list(json.loads(DATA.read_text(encoding="utf-8")).get("packs") or [])
    except (OSError, ValueError):
        return []


class KenneySource(BaseSource):
    id = "kenney"
    name = "Kenney"
    access = "owner_taps"
    kinds = ("godot-game", "browser-game", "android-app", "web-app", "other")
    terms_checked = "28 November 2026"
    terms_url = "https://kenney.nl/support"
    home = "https://kenney.nl/assets"

    def search(self, need: Need, n: int, opener: Opener | None = None) -> list[Candidate]:
        want = words_of(f"{need.words} {need.style}")
        scored = []
        for p in packs():
            score = overlap(want, p.get("name", ""), p.get("tags", []))
            if score and need.what not in ("other", "kit") and p.get("what") == need.what:
                score += 1
            if score:
                scored.append((score, p))
        scored.sort(key=lambda x: (-x[0], x[1].get("name", "")))
        return [Candidate(source=self.id, id=str(p["id"]), title=tidy(p.get("name")), url=str(p.get("url")),
                          what=str(p.get("what") or "kit"), licence="cc0", author="Kenney", access=self.access,
                          tags=tuple(p.get("tags") or ()))
                for _, p in scored[:n]]


SOURCES = [KenneySource()]
