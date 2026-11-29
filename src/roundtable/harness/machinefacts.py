"""What this computer can and can't do, told to the builders (1.7.1).

On the owner's Music Player run the builder ran on a cloud machine with no hardware virtualisation and kept trying
to download and start an Android emulator (a wasted task and a 1 GB download that waited for the owner's tap). Now
the planner's and the workers' briefs carry one short line for each fact that matters to the work in hand:

* **No Android emulator** (Linux without a usable ``/dev/kvm``): build the APK and run the unit tests only.
  Windows (WHPX / Hyper-V) and macOS aren't probed: only the emulator itself can tell there, so nothing is said.
* **No screen** (Linux with neither ``DISPLAY`` nor ``WAYLAND_DISPLAY``): don't start apps that open a window.

The facts are found once per process (:func:`facts`; cheap: a file check and two environment variables). A line is
only added when the work looks like it needs it (:func:`brief`), so a web page's brief is unchanged. Tests pass
their own :class:`Facts` and never probe the real machine.
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

HEADING = "# This computer"
NO_EMULATOR = ("This computer can't run an Android emulator (no hardware virtualisation): build the APK and run the "
               "unit tests only; don't install emulator images or try to start an emulator.")
NO_SCREEN = ("This computer has no screen (it runs headless): don't start apps that open a window; run them headless "
             "or through their tests, and leave pictures of them to the harness.")

_ANDROID = re.compile(r"\b(android|apk|aab|emulator|avd|adb|gradle|gradlew|kotlin|jetpack|play store)\b", re.I)
_WINDOWED = re.compile(r"\b(games?|godot|unity|unreal|pygame|windows?|desktop|gui|electron|tkinter|qt|pyside\d?|"
                       r"blender|android|emulator|apps?|player)\b", re.I)


@dataclass(frozen=True)
class Facts:
    """True: it can; False: it can't; None: it can't be told cheaply (nothing is said then)."""

    emulator: bool | None = None
    screen: bool | None = None


def probe(os_name: str | None = None, env: dict[str, str] | None = None,
          dev_kvm: Path = Path("/dev/kvm")) -> Facts:
    """Look at this computer (no programs run)."""
    os_name = os_name or ("windows" if sys.platform.startswith("win") else
                          "mac" if sys.platform == "darwin" else "linux")
    env = os.environ if env is None else env
    if os_name != "linux":
        return Facts()
    try:
        emulator = dev_kvm.exists() and os.access(dev_kvm, os.R_OK | os.W_OK)
    except OSError:
        emulator = None
    screen = bool(env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"))
    return Facts(emulator=emulator, screen=screen)


_FOUND: Facts | None = None


def facts() -> Facts:
    """This computer's facts, found once."""
    global _FOUND
    if _FOUND is None:
        try:
            _FOUND = probe()
        except Exception:  # noqa: BLE001 - a help only: say nothing rather than fail a brief
            _FOUND = Facts()
    return _FOUND


def looks_android(root: Path | None) -> bool:
    """The project already has an Android part (an android/ folder or a Gradle build at the top)."""
    if root is None:
        return False
    try:
        return (root / "android").is_dir() or any((root / n).is_file() for n in (
            "settings.gradle", "settings.gradle.kts", "build.gradle", "build.gradle.kts", "gradlew"))
    except OSError:
        return False


def lines(text: str, f: Facts | None = None, root: Path | None = None) -> list[str]:
    """The facts that matter to work described by ``text`` (a task, an idea)."""
    f = facts() if f is None else f
    out = []
    android = bool(_ANDROID.search(text or "")) or looks_android(root)
    if f.emulator is False and android:
        out.append(NO_EMULATOR)
    if f.screen is False and (android or _WINDOWED.search(text or "")):
        out.append(NO_SCREEN)
    return out


def brief(text: str, f: Facts | None = None, root: Path | None = None) -> str:
    """The block for a brief ("" when nothing matters here)."""
    found = lines(text, f, root)
    return f"{HEADING}\n" + "\n".join(f"- {x}" for x in found) if found else ""
