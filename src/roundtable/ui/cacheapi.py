"""The prompt caches still open, as an API (1.7.3; harness/cachebook.py).

    GET /api/cache?path=<project>   -> {open: [...], saved_today, project_saved_today, hint, now}
    GET /api/cache?chat=<id>        -> the same for one chat
    GET /api/cache                  -> {open: [] , saved_today}: the Home total

Each ``open`` row leads with ``words`` ("Cache warm – 54 min left"), ``who``, ``model``, ``route`` and
``saved_words``; the rest (tokens, lifetime, calls) is for More. Nothing is listed once a cache has gone cold.
"""

from __future__ import annotations

import time
from typing import Any

from ..harness import cachebook
from .countsapi import home_of


def routes(app) -> dict[tuple[str, str], Any]:
    return {("GET", "/api/cache"): lambda q: view(app, q or {})}


def _one(q: dict[str, Any], key: str) -> str:
    v = q.get(key) or ""
    if isinstance(v, list):
        v = v[0] if v else ""
    return str(v)


def view(app, q: dict[str, Any]) -> dict[str, Any]:
    home = home_of(app)
    now = time.time()
    path, chat = _one(q, "path"), _one(q, "chat")
    out: dict[str, Any] = {"now": now, "saved_today": cachebook.saved_today(home), "open": []}
    if path or chat:
        out["open"] = cachebook.open_for(path or None, session=f"chat:{chat}" if chat else None, home=home, now=now)
    if path:
        out["project_saved_today"] = cachebook.saved_today(home, root=path)
        out["hint"] = cachebook.answer_hint(path, home=home, now=now)
    return out
