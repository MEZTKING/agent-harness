"""Pictures of a page without Playwright (1.6.1): the installed Windows app has no Playwright, so the looks' mock-ups
and the app's pictures were "skipped". Every Windows 10 and 11 PC has Microsoft Edge, and Edge (like Chrome and
Chromium) can take a page's picture by itself: ``msedge --headless --screenshot=<file> --window-size=W,H <url>``.

* :func:`find_browser` — Edge first (its usual Windows places, then the PATH), then Chrome or Chromium.
* :func:`shoot` — one picture. Only the page's own address and Google's fonts are reached: every other host name is
  made not to resolve (``--host-resolver-rules``), so a page written by a model can't send anything away. A
  throw-away profile, no extensions, no first-run screens.

Needs a check on the owner's PC (plans/gaps.md): the cloud has no Edge.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .safeenv import clean_env

WINDOWS_PLACES = (
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
    r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
    r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
)
ON_PATH = ("msedge", "microsoft-edge", "microsoft-edge-stable", "google-chrome", "google-chrome-stable", "chrome",
           "chromium", "chromium-browser")
ALLOWED_HOSTS = ("127.0.0.1", "localhost", "fonts.googleapis.com", "fonts.gstatic.com")
_found: list[str | None] = []


def find_browser(env: dict[str, str] | None = None, which=shutil.which, exists=os.path.isfile) -> str | None:
    """The browser that takes the pictures, or None."""
    env = dict(os.environ if env is None else env)
    for place in WINDOWS_PLACES:
        p = place
        for k, v in env.items():
            p = p.replace(f"%{k}%", v)
        if "%" not in p and exists(p):
            return p
    for name in ON_PATH:
        got = which(name)
        if got:
            return got
    return None


def browser() -> str | None:
    """:func:`find_browser`, looked for once."""
    if not _found:
        _found.append(find_browser())
    return _found[0]


def command(exe: str, url: str, png: str, width: int, height: int, dark: bool = False, profile: str = "") -> list[str]:
    rules = "MAP * ~NOTFOUND, " + ", ".join(f"EXCLUDE {h}" for h in ALLOWED_HOSTS)
    cmd = [exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
           "--disable-extensions", "--disable-sync", "--mute-audio", f"--window-size={width},{height}",
           f"--host-resolver-rules={rules}", f"--screenshot={png}", "--virtual-time-budget=4000"]
    if profile:
        cmd.append(f"--user-data-dir={profile}")
    if dark:
        cmd.append("--force-dark-mode")
    return cmd + [url]


def shoot(url: str, png: str | Path, width: int, height: int, dark: bool = False, exe: str | None = None,
          run=None, timeout: float = 60.0) -> bool:
    """One picture of ``url`` into ``png``; True when it was made."""
    run = run or subprocess.run
    exe = exe or browser()
    if not exe:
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
