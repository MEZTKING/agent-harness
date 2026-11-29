"""Which prompt caches are open, for which project, and what they saved (1.7.3).

The owner: "cache stays hot for an hour and hottest for 5 minutes. So that should be displayed for each project
for whatever session the cache is still open. So we're saving more money."

* :class:`CacheBook` – one per program (:func:`book`). ``run_agent`` asks it which lifetime to send
  (:meth:`CacheBook.ttl_for`, from the conversation's recent gaps, ``providers/cachefacts.choose_ttl``) and tells
  it after every model call (:meth:`CacheBook.note`). A conversation is keyed by the project and a session label
  (a job's role, or ``chat:<id>``) and the model.
* What it knows is written where every program on this computer can read it: ``<app home>/cache/open-<pid>.json``
  (this program's open caches; numbers and names only, the project as its fingerprint) and
  ``<app home>/cache/saved-<yyyy-mm>.jsonl`` (one line per call that saved something: ``{day, pid, usd}``).
* :func:`open_for` – the open caches of a project (or a chat), each as one plain line with a countdown;
  :func:`saved_today` – the Home total.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from ..providers.cachefacts import CacheRoute, ROUTES, choose_ttl, read_price, saved_usd

KEEP_GAPS = 6


def _home(home: str | Path | None) -> Path:
    if home:
        return Path(home)
    from ..desktop import app_home

    return app_home()


def cache_dir(home: str | Path | None = None) -> Path:
    return _home(home) / "cache"


def where_id(root: str | Path | None) -> str:
    """The project's fingerprint (as in the usage ledger), or "" for no project."""
    if not root:
        return ""
    from .usage import project_id

    return project_id(root)


class CacheBook:
    def __init__(self, home: str | Path | None = None, clock: Callable[[], float] = time.time,
                 day: Callable[[], str] | None = None):
        self.home = home
        self.clock = clock
        self.day = day or (lambda: datetime.fromtimestamp(self.clock()).strftime("%Y-%m-%d"))
        self._lock = threading.RLock()
        self._open: dict[str, dict[str, Any]] = {}
        self._gaps: dict[str, deque] = {}
        self._last: dict[str, float] = {}  # when each conversation last called, cached or not

    # -- before a call -----------------------------------------------------------------------------------------------
    @staticmethod
    def key(where: str, session: str, model: str) -> str:
        return f"{where}|{session}|{model}"

    def ttl_for(self, key: str, route: CacheRoute | None, price: dict[str, Any] | None = None) -> str:
        """"5m" (send nothing extra), "1h" or "off" for the next call of this conversation."""
        if route is None or not route.marked:
            return "5m"
        with self._lock:
            gaps = list(self._gaps.get(key) or [])
            entry = self._open.get(key) or {}
        inp = float((price or {}).get("input", 0) or 0)
        read = read_price(price, route) / inp if price and inp else route.read_default
        last_r, last_w = int(entry.get("last_read") or 0), int(entry.get("last_write") or 0)
        share = (last_w / last_r) if last_r else 0.1
        return choose_ttl(gaps, route, read=read, new_share=share)

    # -- after a call ------------------------------------------------------------------------------------------------
    def note(self, key: str, *, where: str, name: str, session: str, kind: str, model: str, route: CacheRoute,
             ttl: str, started: float, usage: Any, price: dict[str, Any] | None) -> dict[str, Any] | None:
        """Tell the book about one model call that started at ``started``. Returns the entry (None when the call
        neither read nor wrote a cache and none was open)."""
        reads = int(getattr(usage, "cache_read_tokens", 0) or 0)
        writes = int(getattr(usage, "cache_write_tokens", 0) or 0)
        with self._lock:
            last = self._last.get(key)
            if last is not None:
                self._gaps.setdefault(key, deque(maxlen=KEEP_GAPS)).append(max(0.0, started - last))
            self._last[key] = float(started)
            entry = self._open.get(key)
            # Claude caches only what was marked and long enough; a service that caches by itself always does
            cached = (reads or writes) if route.marked else True
            if ttl == "off" or not cached:
                if ttl == "off" and self._open.pop(key, None) is not None:
                    self._save()
                return None
            saved = saved_usd(usage, price, route, ttl)
            shown_ttl = ttl if route.marked else "auto"
            entry = entry or {"where": where, "name": name, "session": session, "kind": kind,
                              "saved": 0.0, "read": 0, "write": 0, "calls": 0}
            entry.update(started=float(started), ttl=shown_ttl, sure_s=route.lifetime(shown_ttl),
                         maybe_s=route.maybe_s, last_read=reads, last_write=writes, route=route.id, model=model)
            entry["saved"] = round(float(entry.get("saved") or 0) + saved, 6)
            entry["read"] = int(entry.get("read") or 0) + reads
            entry["write"] = int(entry.get("write") or 0) + writes
            entry["calls"] = int(entry.get("calls") or 0) + 1
            self._open[key] = entry
            self._save()
        if saved:
            self._saved_line(where, saved)
        return dict(entry)

    def gaps(self, key: str) -> list[float]:
        with self._lock:
            return list(self._gaps.get(key) or [])

    # -- what's on disk ----------------------------------------------------------------------------------------------
    def _save(self) -> None:
        now = self.clock()
        rows = [dict(e, key=k) for k, e in self._open.items() if _left(e, now) > 0]
        path = cache_dir(self.home) / f"open-{os.getpid()}.json"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not rows:
                path.unlink(missing_ok=True)
                return
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"written": now, "open": rows}, separators=(",", ":")), encoding="utf-8")
            os.replace(tmp, path)
        except OSError:  # bookkeeping: never stops a run
            pass

    def _saved_line(self, where: str, usd: float) -> None:
        day = self.day()
        line = json.dumps({"day": day, "pid": where, "usd": round(usd, 6)}, separators=(",", ":")) + "\n"
        try:
            d = cache_dir(self.home)
            d.mkdir(parents=True, exist_ok=True)
            with open(d / f"saved-{day[:7]}.jsonl", "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass


def _left(e: dict[str, Any], now: float) -> float:
    """Seconds until the cache is surely gone (the best-effort part included)."""
    end = float(e.get("started") or 0) + max(int(e.get("sure_s") or 0), int(e.get("maybe_s") or 0))
    return end - now


_BOOK: CacheBook | None = None
_BOOK_LOCK = threading.Lock()


def book() -> CacheBook:
    """This program's book (made on first use; the app home is read then, so tests get their own)."""
    global _BOOK
    with _BOOK_LOCK:
        home = str(_home(None))
        if _BOOK is None or str(_BOOK.home) != home:
            _BOOK = CacheBook(home)
        return _BOOK


def reset() -> None:
    global _BOOK
    with _BOOK_LOCK:
        _BOOK = None


# -- reading it back (any program) -----------------------------------------------------------------------------------
def _all_open(home: str | Path | None, now: float) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    d = cache_dir(home)
    if not d.is_dir():
        return out
    for p in sorted(d.glob("open-*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        rows = [r for r in (data.get("open") or []) if isinstance(r, dict) and _left(r, now) > 0]
        if not rows and float(data.get("written") or 0) < now - 2 * 3600:
            try:
                p.unlink()  # every cache in it is long gone
            except OSError:
                pass
        out.extend(rows)
    return out


def minutes(seconds: float) -> str:
    s = max(0, int(seconds))
    if s < 60:
        return "under a minute"
    m = round(s / 60)
    if m < 90:
        return f"{m} min"
    h = s / 3600
    return f"{h:.0f} hours" if h >= 2 else "an hour and a half"


def usd(x: float) -> str:
    from .usage import usd as words

    return words(max(0.0, x))


def model_words(model: str) -> str:
    try:
        from ..routing import _pretty

        return _pretty(model.rpartition("/")[2] or model)
    except Exception:  # noqa: BLE001 - a name is only words
        return model


def line_words(e: dict[str, Any], now: float) -> str:
    """"Cache warm – 54 min left" and its kin: where the cache stands, in one plain sentence."""
    since = now - float(e.get("started") or 0)
    sure, maybe = int(e.get("sure_s") or 0), int(e.get("maybe_s") or 0)
    if since < sure:
        if maybe > sure:
            return f"Cache warm – {minutes(sure - since)} at the cheapest, then perhaps kept for {minutes(maybe - since)}"
        return f"Cache warm – {minutes(sure - since)} left"
    if since < maybe:
        return f"Cache may still be warm – up to {minutes(maybe - since)}"
    return ""


def view(e: dict[str, Any], now: float) -> dict[str, Any]:
    """One open cache as the screens show it: ``words`` first, the rest behind More."""
    route = ROUTES.get(str(e.get("route") or ""))
    since = now - float(e.get("started") or 0)
    sure, maybe = int(e.get("sure_s") or 0), int(e.get("maybe_s") or 0)
    saved = float(e.get("saved") or 0)
    who = {"chat": "The chat"}.get(str(e.get("kind")), "")
    if not who:
        from .usage import job_name

        who = job_name(str(e.get("session") or "")) or "A job"
        who = who[:1].upper() + who[1:]
    return {
        "words": line_words(e, now),
        "who": who,
        "model": model_words(str(e.get("model") or "")),
        "route": route.words if route else "",
        "saved_words": f"Saved so far: {usd(saved)}" if saved > 0 else "Saved so far: nothing yet (the first "
                                                                      "write costs a little more)",
        "saved_usd": round(saved, 6),
        "sure_left_s": max(0, int(sure - since)),
        "maybe_left_s": max(0, int(maybe - since)),
        "ttl": str(e.get("ttl") or ""),
        "ttl_words": {"5m": "kept 5 minutes after each use", "1h": "kept an hour after each use",
                      "auto": "kept by the service itself"}.get(str(e.get("ttl")), ""),
        "read_tokens": int(e.get("read") or 0), "write_tokens": int(e.get("write") or 0),
        "calls": int(e.get("calls") or 0), "session": str(e.get("session") or ""), "kind": str(e.get("kind") or ""),
        "verified": bool(route.verified) if route else False,
    }


def open_for(root: str | Path | None = None, *, session: str | None = None, home: str | Path | None = None,
             now: float | None = None) -> list[dict[str, Any]]:
    """The open caches of one project (``root``) and/or one session (``chat:<id>``), the newest first."""
    now = time.time() if now is None else now
    pid = where_id(root) if root else None
    rows = [r for r in _all_open(home, now)
            if (pid is None or r.get("where") == pid) and (session is None or r.get("session") == session)]
    rows.sort(key=lambda r: -float(r.get("started") or 0))
    return [v for v in (view(r, now) for r in rows) if v["words"]]


def saved_today(home: str | Path | None = None, day: str | None = None, root: str | Path | None = None) -> float:
    """Dollars the caches saved today (every project, or one)."""
    day = day or datetime.now().strftime("%Y-%m-%d")
    pid = where_id(root) if root else None
    total = 0.0
    try:
        with open(cache_dir(home) / f"saved-{day[:7]}.jsonl", encoding="utf-8") as f:
            for ln in f:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if isinstance(r, dict) and r.get("day") == day and (pid is None or r.get("pid") == pid):
                    total += float(r.get("usd") or 0)
    except OSError:
        return 0.0
    return round(total, 6)


def answer_hint(root: str | Path | None, home: str | Path | None = None, now: float | None = None,
                soon_s: int = 600) -> str:
    """"Answer within 3 min to keep the cheap cache" when a project's cache goes cold within ``soon_s``; else ""."""
    now = time.time() if now is None else now
    lefts = [v["sure_left_s"] for v in open_for(root, home=home, now=now) if v["sure_left_s"] > 0]
    if not lefts:
        return ""
    left = min(lefts)
    if left > soon_s:
        return ""
    return f"Answer within {minutes(left)} to keep the cheap cache"
