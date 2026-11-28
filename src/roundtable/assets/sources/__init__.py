"""The asset sources. Each module lists its sources in ``SOURCES``; :func:`all_sources` collects them, so a new
adapter is one file (and one test) with no other edit. A module that isn't there yet is skipped."""

from __future__ import annotations

import importlib
from typing import Any

MODULES = ("kenney", "polyhaven", "ambientcg", "googlefonts", "godotlib",   # helper 1
           "fab", "sketchfab", "freesound", "polypizza", "cards", "blenderext")  # helper 3


def all_sources() -> list[Any]:
    out: list[Any] = []
    seen: set[str] = set()
    for name in MODULES:
        try:
            mod = importlib.import_module(f"{__name__}.{name}")
        except ModuleNotFoundError as e:
            if e.name == f"{__name__}.{name}":
                continue
            raise
        for s in getattr(mod, "SOURCES", []) or []:
            if s.id not in seen:
                seen.add(s.id)
                out.append(s)
    return out


def by_id(source_id: str) -> Any | None:
    return next((s for s in all_sources() if s.id == source_id), None)
