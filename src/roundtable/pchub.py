"""The PC as the main hub (1.7.0; design in plans/pc-hub.md).

While the desktop app runs, the PC is the hub: the phone talks straight to it (phone.py), the PC acts at once,
and the hub on GitHub becomes a copy kept up in the background (core/store.BackgroundPush). When the PC is off,
the phone goes through GitHub as before and the PC picks those up when it's back (remote.py, chat.drain).

Nothing is done twice: every phone action carries an id of its own (``op``: the ``X-Roundtable-Op`` header on
the direct path, an ``op`` field in a hub command). The PC keeps the ids it has done (:class:`OpLog`), so the same
tap arriving again – straight after a lost answer, or through GitHub after the phone gave up waiting – gets the
first answer back instead of a second action.
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any

OP_HEADER = "X-Roundtable-Op"
OP_FIELD = "op"
_OP = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
KEEP = 500  # the newest ids kept: far more than a phone sends while the PC is off for a day
KEEP_S = 7 * 24 * 3600

ALREADY = "Already done: your PC did this straight from your phone."


def valid(op: Any) -> bool:
    return isinstance(op, str) and bool(_OP.match(op))


class OpLog:
    """The phone actions this PC has done, by their id, with the answer it gave (``phone-ops.json``)."""

    def __init__(self, home: Path | str):
        self.file = Path(home) / "phone-ops.json"
        self._lock = threading.Lock()
        self._mem: dict[str, dict[str, Any]] | None = None

    def _load(self) -> dict[str, dict[str, Any]]:
        if self._mem is None:
            try:
                d = json.loads(self.file.read_text(encoding="utf-8"))
                self._mem = d if isinstance(d, dict) else {}
            except (OSError, ValueError):
                self._mem = {}
        return self._mem

    def get(self, op: str) -> dict[str, Any] | None:
        if not valid(op):
            return None
        with self._lock:
            return self._load().get(op)

    def begin(self, op: str) -> bool:
        """Take ``op`` for doing now; False when it was done (or is being done) already."""
        if not valid(op):
            return True  # no id: nothing to check against (an older phone)
        with self._lock:
            d = self._load()
            if op in d:
                return False
            d[op] = {"at": time.time(), "status": 0, "data": None, "via": ""}
            return True

    def finish(self, op: str, status: int, data: Any, via: str) -> None:
        if not valid(op):
            return
        with self._lock:
            d = self._load()
            d[op] = {"at": time.time(), "status": int(status), "data": data, "via": via}
            self._save(d)

    def forget(self, op: str) -> None:
        """An action that failed before it did anything: the phone may try it again."""
        with self._lock:
            d = self._load()
            if d.pop(op, None) is not None:
                self._save(d)

    def _save(self, d: dict[str, dict[str, Any]]) -> None:
        cut = time.time() - KEEP_S
        keep = sorted(((k, v) for k, v in d.items() if float(v.get("at") or 0) >= cut),
                      key=lambda kv: float(kv[1].get("at") or 0))[-KEEP:]
        self._mem = dict(keep)
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._mem, default=str), encoding="utf-8")
            tmp.replace(self.file)
        except OSError:
            pass  # kept in memory: a second tap while the app runs is still caught


_logs: dict[str, OpLog] = {}
_logs_guard = threading.Lock()


def log_for(home: Path | str) -> OpLog:
    with _logs_guard:
        key = str(Path(home).resolve())
        if key not in _logs:
            _logs[key] = OpLog(home)
        return _logs[key]


def default_log() -> OpLog:
    from .desktop import app_home

    return log_for(app_home())


# -- the hub as a copy -----------------------------------------------------------------------------------------
def start(app) -> dict[str, Any]:
    """Make this PC the main hub: the hub's writes are pushed in the background (the desktop app calls it)."""
    app.pc_main = True
    hub = getattr(app, "hub", None)
    store = getattr(hub, "store", None)
    if store is not None and hasattr(store, "background"):
        try:
            store.background()
        except Exception as e:  # noqa: BLE001 - no git, no remote: the hub still works, just slower
            app.pc_main_error = str(e)[:300]
    return status(app)


def stop(app, flush: bool = True) -> None:
    store = getattr(getattr(app, "hub", None), "store", None)
    bg = store.background_push() if store is not None and hasattr(store, "background_push") else None
    if bg is not None:
        bg.stop(flush=flush)


def status(app) -> dict[str, Any]:
    """{main, copy: {waiting, pushes, last_push, error}, words}: what Settings → Your phone shows."""
    store = getattr(getattr(app, "hub", None), "store", None)
    bg = store.background_push() if store is not None and hasattr(store, "background_push") else None
    copy = bg.status() if bg is not None else None
    return {"main": bool(getattr(app, "pc_main", False)), "copy": copy, "words": words(copy)}


def words(copy: dict[str, Any] | None) -> str:
    """One plain line about the copy on GitHub."""
    if copy is None:
        return "Changes go to GitHub straight away."
    n = int(copy.get("waiting") or 0)
    if copy.get("error") and n:
        return (f"GitHub can't be reached just now: {n} change{'s' if n != 1 else ''} kept on this PC and sent "
                "when it can be.")
    if n:
        return f"{n} change{'s' if n != 1 else ''} going to GitHub in a moment."
    return "GitHub has a copy of everything."


# -- acting at once ----------------------------------------------------------------------------------------------
_acting = threading.Lock()
_again = threading.Event()


def act_now(app, wait: bool = False) -> threading.Thread | None:
    """A command for a project this PC builds was just put in the hub: do it now instead of at the next sync.

    One pass at a time; a command arriving during a pass gets one more pass straight after. Returns the thread
    (``wait``: after it finished), or None when this PC doesn't take commands."""
    cfg = app.cfg() if hasattr(app, "cfg") else None
    if not (cfg and cfg.lab_dir and (cfg.remote or {}).get("enabled", True)) or not getattr(app, "hub", None):
        return None

    def run() -> None:
        from .remote import process

        _again.set()
        while _again.is_set():
            if not _acting.acquire(blocking=False):
                return  # the pass now running sees _again and goes round once more
            try:
                _again.clear()
                try:
                    process(cfg, app.hub, background=True, log=lambda s: None,
                            ops_home=getattr(getattr(app, "phone", None), "home", None))
                except Exception as e:  # noqa: BLE001 - the next sync tries again
                    app.auto_sync_error = f"couldn't do the phone's command at once: {e}"[:300]
            finally:
                _acting.release()

    t = threading.Thread(target=run, daemon=True, name="pc-main-act")
    t.start()
    if wait:
        t.join(timeout=60)
    return t
