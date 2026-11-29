"""How far an install has got, read from what the installer prints (1.6.2).

The Tools page shows a real bar while a tool installs: "Downloading 132 MB of 340 MB (39 %)", then "Checking the
download", "Installing…" (a moving bar while the installer itself runs) and "Done". ``Tracker`` reads the pieces
of output an installer prints (winget's bar and spinner, Playwright's browser download through npx, npm's lines)
and keeps ``view()``: {phase, done, total, pct, words}. Nothing here depends on the bar's own characters (winget
may print them in another code page): only the numbers and the words around them are read.

Phases: ``start`` · ``download`` · ``check`` · ``install`` · ``wait_yes`` (Windows' permission box is showing) ·
``retry`` · ``done`` · ``failed``.
"""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from typing import Any

UNITS = {"b": 1, "kb": 1024, "kib": 1024, "mb": 1024 ** 2, "mib": 1024 ** 2, "gb": 1024 ** 3, "gib": 1024 ** 3}
_NUM = r"(\d+(?:[.,]\d+)?)"
_UNIT = r"(B|KB|MB|GB|KiB|MiB|GiB)"
# winget: "  ██████▒▒▒▒  132 MB /  340 MB"; Playwright: "|■■■■   |  10% of 150.4 MiB"
_OF_BYTES = re.compile(_NUM + r"\s*" + _UNIT + r"\s*/\s*" + _NUM + r"\s*" + _UNIT + r"\b", re.I)
_PCT_OF = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%\s*of\s*" + _NUM + r"\s*" + _UNIT + r"\b", re.I)
_PCT = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*%")
# a line that is only a bar, a spinner or numbers: not worth a line in the log
_BAR_ONLY = re.compile(r"[\s\-\\|/█▓▒░■□#=.%,:0-9KMGBkibofOF��]*")

PHASE_WORDS = {
    "start": "Getting ready…",
    "download": "Downloading…",
    "check": "Checking the download",
    "install": "Installing…",
    "wait_yes": "Waiting for you to press Yes in Windows' box",
    "retry": "The download broke off. Trying again in a moment…",
    "done": "Done",
    "failed": "It didn't install",
}


def to_bytes(n: str, unit: str) -> int:
    return int(float(n.replace(",", ".")) * UNITS[unit.lower()])


def size_words(b: int) -> str:
    """132 MB, 1.4 GB, 640 KB (the same 1024 steps winget counts in)."""
    if b >= 1024 ** 3:
        return f"{b / 1024 ** 3:.1f} GB"
    if b >= 10 * 1024 ** 2:
        return f"{round(b / 1024 ** 2)} MB"
    if b >= 1024 ** 2:
        return f"{b / 1024 ** 2:.1f} MB"
    return f"{max(1, round(b / 1024))} KB" if b else "0 KB"


def download_words(done: int | None, total: int | None, pct: float | None) -> str:
    if total and done is not None:
        p = int(min(100.0, done * 100.0 / total)) if total else 0
        return f"Downloading {size_words(done)} of {size_words(total)} ({p} %)"
    if pct is not None:
        return f"Downloading ({int(pct)} %)"
    if done:
        return f"Downloading… {size_words(done)} so far"
    return PHASE_WORDS["download"]


def is_bar(text: str) -> bool:
    """Only a progress bar, a spinner or numbers (kept out of the log)."""
    t = text.strip()
    return not t or bool(_BAR_ONLY.fullmatch(t)) or bool(_OF_BYTES.search(t) and len(_OF_BYTES.sub("", t).strip(" █▓▒░■□|-�")) < 3) \
        or bool(_PCT_OF.search(t) and len(_PCT_OF.sub("", t).strip(" █▓▒░■□|-�")) < 3)


def pieces(raw: str) -> list[str]:
    """Split raw installer output the way a console shows it: each carriage return starts the line again, a
    backspace takes back the character before it (winget's spinner), escape codes go."""
    out: list[str] = []
    for part in re.split(r"\r\n|\r|\n", raw):
        part = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", part)
        buf: list[str] = []
        for ch in part:
            if ch == "\b":
                if buf:
                    buf.pop()
            elif ch >= " " or ch == "\t":
                buf.append(ch)
        text = "".join(buf).strip()
        if text:
            out.append(text)
    return out


class Tracker:
    """Reads an installer's output, a piece at a time, into how far it has got."""

    def __init__(self, on_change: Callable[[dict[str, Any]], None] | None = None, admin: bool = False,
                 name: str = ""):
        self.phase = "start"
        self.done: int | None = None
        self.total: int | None = None
        self.pct: float | None = None
        self.words = PHASE_WORDS["start"]
        self.admin = admin
        self.name = name
        self.on_change = on_change
        self.lock = threading.Lock()

    def view(self) -> dict[str, Any]:
        with self.lock:
            pct = self.pct
            if self.phase == "download" and self.total and self.done is not None:
                pct = min(100.0, self.done * 100.0 / self.total)
            return {"phase": self.phase, "done": self.done, "total": self.total,
                    "pct": None if pct is None or self.phase not in ("download",) else round(pct, 1),
                    "words": self.words}

    def _changed(self) -> None:
        if self.on_change:
            self.on_change(self.view())

    def set(self, phase: str, words: str | None = None) -> None:
        with self.lock:
            self.phase = phase
            if phase != "download":
                self.pct = None
            self.words = words or self._phase_words(phase)
        self._changed()

    def _phase_words(self, phase: str) -> str:
        if phase == "install" and self.admin:
            return "Installing… If Windows asks for permission, press Yes."
        return PHASE_WORDS.get(phase, PHASE_WORDS["install"])

    def bytes(self, done: int, total: int | None) -> None:
        """A download we make ourselves (the picture maker, LibreOffice's own installer file)."""
        with self.lock:
            self.phase = "download"
            self.done, self.total = done, total or None
            self.pct = None
            self.words = download_words(self.done, self.total, None)
        self._changed()

    def feed(self, text: str) -> bool:
        """One piece of output. True when it was only a bar or spinner (leave it out of the log)."""
        low = text.lower()
        changed = False
        bar = is_bar(text)
        with self.lock:
            m = _OF_BYTES.search(text)
            m2 = _PCT_OF.search(text) if not m else None
            p = _PCT.search(text) if not m and not m2 else None
            if m:
                self.phase, self.done, self.total = "download", to_bytes(m.group(1), m.group(2)), to_bytes(m.group(3), m.group(4))
                self.pct = None
                changed = True
            elif m2:
                total = to_bytes(m2.group(2), m2.group(3))
                self.phase, self.total = "download", total
                self.done = int(total * min(100.0, float(m2.group(1))) / 100)
                changed = True
            elif p and bar and self.phase in ("start", "download"):
                self.phase, self.pct, self.done, self.total = "download", min(100.0, float(p.group(1))), None, None
                changed = True
            elif not bar:
                phase = _phase_from_words(low)
                if phase and phase != self.phase:
                    self.phase = phase
                    if phase == "download":
                        self.done = self.total = self.pct = None
                    changed = True
            if changed:
                self.words = download_words(self.done, self.total, self.pct) if self.phase == "download" \
                    else self._phase_words(self.phase)
        if changed:
            self._changed()
        return bar


def _phase_from_words(low: str) -> str:
    if low.startswith("downloading") or "downloading chromium" in low or "downloading ffmpeg" in low \
            or low.startswith("fetching") or low.startswith("==> downloading"):
        return "download"
    if "verified installer hash" in low or "verifying" in low or low.startswith("extracting archive"):
        return "check"
    if "starting package install" in low or low.startswith("installing") or low.startswith("==> installing") \
            or "running installer" in low or low.startswith("==> pouring"):
        return "install"
    if low.startswith("successfully installed") or re.match(r"(added|changed|removed) \d+ packages?\b", low) \
            or low.startswith("up to date"):
        return "done"
    return ""
