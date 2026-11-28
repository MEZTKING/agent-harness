"""Pictures of a page without Playwright (1.6.1; the owner: "dont use edge use something else").

The installed Windows app has no Playwright, so the looks' mock-ups, the app's screens and the live view would have no
pictures. The harness takes them with its own copy of Google's **chrome-headless-shell** ("Chrome for Testing": the
build made for automated pictures, separate from any browser the owner uses), which the picture maker downloads into
``<app home>/tools/picture-maker/`` (picmaker.py). Microsoft Edge is never used, and neither is the owner's own Chrome:
their browser is never touched.

* :func:`find_browser` — the harness's own chrome-headless-shell, or None. Anything that looks like Edge is refused.
* :func:`shoot` — one picture (``--headless --screenshot``). Only the page's own address and Google's fonts are
  reached: every other host name is made not to resolve (``--host-resolver-rules``), so a page written by a model
  can't send anything away. A throw-away profile, no extensions, no first-run screens.

Needs a check on the owner's PC (plans/gaps.md): the download and the pictures were only tried with stand-ins.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .safeenv import clean_env

ALLOWED_HOSTS = ("127.0.0.1", "localhost", "fonts.googleapis.com", "fonts.gstatic.com")


def is_edge(path: str) -> bool:
    """True for Microsoft Edge (never used to take pictures)."""
    low = str(path).replace("\\", "/").lower()
    name = low.rsplit("/", 1)[-1]
    return "msedge" in name or name.startswith("microsoft-edge") or "/microsoft/edge/" in low


def find_browser(home: Path | None = None, exists=os.path.isfile) -> str | None:
    """The harness's own chrome-headless-shell (picmaker.py), or None. Never Edge, never the owner's browser."""
    from . import picmaker

    exe = picmaker.shell_path(home, exists=exists)
    if exe and not is_edge(exe):
        return exe
    return None


def browser() -> str | None:
    """:func:`find_browser` (looked for each time: it can arrive while the app is open)."""
    return find_browser()


def command(exe: str, url: str, png: str, width: int, height: int, dark: bool = False, profile: str = "") -> list[str]:
    rules = "MAP * ~NOTFOUND, " + ", ".join(f"EXCLUDE {h}" for h in ALLOWED_HOSTS)
    cmd = [exe, "--headless", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
           "--disable-extensions", "--disable-sync", "--mute-audio", f"--window-size={width},{height}",
           f"--host-resolver-rules={rules}", f"--screenshot={png}", "--virtual-time-budget=4000"]
    if profile:
        cmd.append(f"--user-data-dir={profile}")
    if sys.platform.startswith("linux") and hasattr(os, "geteuid") and os.geteuid() == 0:
        cmd.append("--no-sandbox")  # a Linux machine running as root (a cloud container) can't use the sandbox
    if dark:
        cmd.append("--force-dark-mode")
    return cmd + [url]


def shoot(url: str, png: str | Path, width: int, height: int, dark: bool = False, exe: str | None = None,
          run=None, timeout: float = 60.0) -> bool:
    """One picture of ``url`` into ``png``; True when it was made."""
    run = run or subprocess.run
    exe = exe or browser()
    if not exe or is_edge(exe):
        return False
    with tempfile.TemporaryDirectory(prefix="rt-shot-") as profile:
        try:
            run(command(exe, url, str(png), width, height, dark, profile), capture_output=True, timeout=timeout,
                env=clean_env())
        except (OSError, subprocess.SubprocessError):
            return False
    return Path(png).is_file() and Path(png).stat().st_size > 0


def jpg_of(png: str | Path, jpg: str | Path) -> None:
    try:
        from PIL import Image

        with Image.open(png) as im:
            im.convert("RGB").save(jpg, "JPEG", quality=72)
    except Exception:  # noqa: BLE001 - the png is enough
        pass


def render_jobs(jobs: list[dict[str, Any]], exe: str | None = None, run=None) -> list[dict[str, Any]]:
    """showit's jobs ({kind, url, png, jpg, width, height, dark}) with the browser: [{kind, errors, title}]."""
    out = []
    for j in jobs:
        ok = shoot(j["url"], j["png"], j["width"], j["height"], bool(j.get("dark")), exe=exe, run=run)
        if ok and j.get("jpg"):
            jpg_of(j["png"], j["jpg"])
        out.append({"kind": j["kind"], "errors": [] if ok else ["the browser didn't take the picture"], "title": ""})
    return out


CSP = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'self' file: data: blob: 'unsafe-inline'; "
       "style-src 'self' file: 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' file: data: "
       "https://fonts.gstatic.com; img-src 'self' file: data: blob:; connect-src 'none'\">")


def guarded_copy(html: Path) -> Path:
    """A copy of a look's page that may reach nothing but its own files and Google's fonts."""
    text = html.read_text(encoding="utf-8", errors="replace")
    low = text.lower()
    i = low.find("<head")
    if i >= 0:
        j = low.find(">", i)
        text = text[:j + 1] + CSP + text[j + 1:]
    else:
        text = CSP + text
    out = html.with_name(f".shot-{html.name}")
    out.write_text(text, encoding="utf-8")
    return out
