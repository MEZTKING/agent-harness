"""The picture maker (1.6.1; the owner: "it should give the option to install it automatically if needed or just
install it and give the user a notification thats it").

Pictures of pages (the looks' mock-ups, the app's screens) need a browser that can take them: Playwright, or Edge
or Chrome (edgeshot.py). When none is on this computer:

* with **Install helper tools by myself** on (Settings; on by default) the harness installs Playwright's browser by
  itself, in the background, into the app's own folder (``<app home>/tools/``: no administrator rights), then takes
  the pictures that were waiting and leaves one plain notice: "Installed the picture maker so the looks have
  pictures.";
* with it off, a card asks "Install it" (one tap);
* if the install fails, a card says why, with Try again.

It never skips pictures silently. :func:`env` is what the node renderer needs to find what was installed here.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable

FILE = "picture-maker.json"
PLAYWRIGHT = "playwright@1.49.1"  # pinned (verify at the next update)
DONE_WORDS = "Installed the picture maker so the looks have pictures."
OFF_WORDS = "The looks have no pictures yet: this computer has no picture maker. Install it?"
_lock = threading.Lock()
_thread: list[threading.Thread] = []


def _home(home: Path | None = None) -> Path:
    if home is not None:
        return Path(home)
    from ..desktop import app_home

    return app_home()


def tools_dir(home: Path | None = None) -> Path:
    return _home(home) / "tools" / "picture-maker"


def env(home: Path | None = None) -> dict[str, str]:
    """Where the node renderer finds what was installed here (empty when nothing was)."""
    d = tools_dir(home)
    if not (d / "node_modules" / "playwright").is_dir():
        return {}
    return {"NODE_PATH": str(d / "node_modules"), "PLAYWRIGHT_BROWSERS_PATH": str(d / "browsers")}


def state(home: Path | None = None) -> dict[str, Any]:
    try:
        data = json.loads((_home(home) / FILE).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict[str, Any], home: Path | None = None) -> None:
    h = _home(home)
    h.mkdir(parents=True, exist_ok=True)
    (h / FILE).write_text(json.dumps(data, indent=2), encoding="utf-8")


def _update(home: Path | None = None, **changes: Any) -> dict[str, Any]:
    with _lock:
        data = {**state(home), **changes}
        _save(data, home)
        return data


def auto_on(home: Path | None = None) -> bool:
    """Settings → "Install helper tools by myself" (on unless the owner turned it off)."""
    return state(home).get("auto", True) is not False


def set_auto(on: bool, home: Path | None = None) -> dict[str, Any]:
    return _update(home, auto=bool(on))


def maker() -> str:
    """"playwright", "edge" or "" (nothing can take the pictures here)."""
    from . import edgeshot, look

    if look.renderer():
        return "playwright"
    if edgeshot.browser():
        return "edge"
    return ""


def remember(look_dir: Path, ids: list[str], home: Path | None = None) -> None:
    """Looks waiting for their pictures: taken once the picture maker is in."""
    with _lock:
        data = state(home)
        waiting = [w for w in data.get("waiting") or [] if w.get("dir") != str(look_dir)]
        waiting.append({"dir": str(look_dir), "ids": list(ids), "at": _now()})
        data["waiting"] = waiting[-20:]
        _save(data, home)


def needed(look_dir: Path | None = None, ids: list[str] | None = None, home: Path | None = None,
           start: bool = True) -> str:
    """No picture maker: what to say, and (with the switch on) the install starts in the background."""
    if look_dir is not None and ids:
        remember(look_dir, ids, home)
    st = state(home)
    if st.get("status") == "installing":
        return "The picture maker is being installed: the pictures come by themselves when it's ready."
    if not auto_on(home):
        _update(home, status="ask", why="")
        return OFF_WORDS
    if start:
        begin(home)
        return "Installing the picture maker (about 150 MB, once): the pictures come by themselves when it's ready."
    return OFF_WORDS


def begin(home: Path | None = None, run: Callable[..., Any] | None = None, wait: bool = False) -> None:
    """Install in the background (one at a time)."""
    with _lock:
        if _thread and _thread[0].is_alive():
            return
        t = threading.Thread(target=lambda: install(home, run), daemon=True, name="picture-maker")
        _thread[:] = [t]
    t.start()
    if wait:
        t.join()


def install(home: Path | None = None, run: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Playwright and its browser into the app's own folder, then the waiting pictures. Never raises."""
    from .safeenv import clean_env

    run = run or subprocess.run
    _update(home, status="installing", why="", at=_now())
    d = tools_dir(home)
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    node = shutil.which("node") or shutil.which("node.exe")
    if not npm or not node:
        return _update(home, status="failed", why="Node.js isn't on this computer. Install it on the Tools page "
                                                    "(Node.js), then tap Try again.")
    d.mkdir(parents=True, exist_ok=True)
    e = {**clean_env(), "PLAYWRIGHT_BROWSERS_PATH": str(d / "browsers")}
    try:
        a = run([npm, "install", "--prefix", str(d), "--no-audit", "--no-fund", PLAYWRIGHT], capture_output=True,
                text=True, timeout=900, env=e)
        if getattr(a, "returncode", 1) != 0:
            raise RuntimeError((getattr(a, "stderr", "") or getattr(a, "stdout", "") or "npm stopped")[-300:])
        cli = d / "node_modules" / "playwright" / "cli.js"
        b = run([node, str(cli), "install", "chromium"], capture_output=True, text=True, timeout=1800, env=e)
        if getattr(b, "returncode", 1) != 0:
            raise RuntimeError((getattr(b, "stderr", "") or getattr(b, "stdout", "") or "the browser didn't install")[-300:])
    except Exception as ex:  # noqa: BLE001 - said on a card, with Try again
        return _update(home, status="failed", why=f"The picture maker didn't install ({str(ex).strip()[:200]}).")
    made = _take_waiting(home)
    return _update(home, status="done", why="", done_at=_now(), notice=DONE_WORDS, seen=False, made=made)


def _take_waiting(home: Path | None = None) -> int:
    from . import look

    n = 0
    for w in state(home).get("waiting") or []:
        try:
            r = look.render_mockups(Path(w["dir"]), list(w.get("ids") or []))
            n += sum(len(v) for v in (r.get("pictures") or {}).values())
        except Exception:  # noqa: BLE001
            continue
    _update(home, waiting=[])
    return n


def card(home: Path | None = None) -> dict[str, Any] | None:
    """What the Hall shows: {kind: notice | failed | ask, text, button?} or None."""
    st = state(home)
    s = st.get("status")
    if s == "done" and not st.get("seen"):
        return {"kind": "notice", "text": st.get("notice") or DONE_WORDS}
    if s == "failed":
        return {"kind": "failed", "text": st.get("why") or "The picture maker didn't install.", "button": "Try again"}
    if s == "ask":
        return {"kind": "ask", "text": OFF_WORDS, "button": "Install it"}
    return None


def seen(home: Path | None = None) -> None:
    _update(home, seen=True)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
