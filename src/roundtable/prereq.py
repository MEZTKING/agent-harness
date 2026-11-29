"""What this computer has for building things (the Tools page), and the MCP tool servers given to jobs.

* ``CATALOG``: Git, Node.js (npm, npx), Python, uv, Playwright's browser, Java and the Android SDK, Godot,
  Unreal Engine, Blender, Claude Code and Codex: each with where it is usually found, how its version is
  read and how it is installed on each system;
* ``status`` / ``find``: each tool found (version, where) or missing, on a ``System`` (the real computer,
  or a made-up one in the tests: PATH folders, environment, home and a root for fixed folders);
* ``install_plan`` / ``run_install``: the install command for this system (Windows: winget with the exact
  package id; macOS: Homebrew; npm/npx for the Node tools; Linux: the words of what to install). Only
  ever run when the owner presses Install, as a background job with a plain log; then it checks again;
* ``needs_cards``: a project that needs a tool that isn't here (a Godot game with no Godot) as a Needs-you
  card;
* MCP servers: ``servers_view``, ``add_server``, ``remove_server``, ``give_server``, ``test_server``. The
  app's choices go into custom.yaml like the Models page's (``mcp_servers:`` for the servers, and
  ``mcp_roles: {job: [servers]}`` for which jobs use them), merged by ``merge_custom_tools``.

The catalog's shape (a row per tool with what it's for and an install line per system, and "found" meaning
the name resolved to a real file) follows Munder Difflin's prerequisites panel (src/shared/toolCatalog.ts,
src/main/toolsStatus.ts; MIT, Copyright (c) 2026 Chaitanya Giri); the code is Roundtable's own.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from .brand import NAME

Runner = Callable[[list[str], float], tuple[int | None, str]]  # (argv, timeout) -> (exit code, output)
Line = Callable[[str], None]

VERSION_TIMEOUT = 20.0
INSTALL_TIMEOUT = 45 * 60.0
WINGET_FLAGS = ["-e", "--silent", "--accept-package-agreements", "--accept-source-agreements"]
WINGET_ALREADY = {0x8A15002B, 0x8A150061, 0x8A15010D}  # nothing newer / already installed (compared as u32)
# the owner pressed No in Windows' permission box, or cancelled the installer: MSI's 1602, ERROR_CANCELLED (1223,
# and as an HRESULT 0x800704C7), and winget's own "cancelled by the user" (0x8A15010C)
CANCELLED = {1602, 1223, 0x800704C7, 0x8A15010C}
NO_APPLICABLE_INSTALLER = 0x8A150010  # no installer for that scope: try the next one
HASH_MISMATCH = 0x8A150011
DOWNLOAD_FAILED = 0x8A150008
RETRY_WAIT = 5.0  # seconds before the one automatic retry of a broken download
# WinINet / WinHTTP errors (12001-12200 as HRESULTs: 0x80072EE1-0x80072FA8), in plain words
NET_WORDS = {0x80072F78: "the server sent a bad answer", 0x80072EE2: "it took too long",
             0x80072EE7: "the server's name wasn't found, so check the internet",
             0x80072EFD: "it couldn't reach the server", 0x80072EFE: "the connection was cut",
             0x80072EFF: "the connection was cut", 0x80072F7D: "the secure connection failed",
             0x80072F8F: "the secure connection failed (check the PC's clock)",
             0x80072F76: "the server sent a bad answer"}


# -- the computer -------------------------------------------------------------------------------------
def _os_name() -> str:
    if os.name == "nt":
        return "windows"
    return "mac" if sys.platform == "darwin" else "linux"


def _real_runner(argv: list[str], timeout: float) -> tuple[int | None, str]:
    from .harness.safeenv import clean_env

    kw: dict[str, Any] = {}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        p = subprocess.run(argv, capture_output=True, timeout=timeout, env=clean_env(), stdin=subprocess.DEVNULL,
                           text=True, encoding="utf-8", errors="replace", **kw)
    except subprocess.TimeoutExpired:
        return None, ""
    except (OSError, ValueError) as e:
        return 127, str(e)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _windows_saved_path() -> list[str]:
    """PATH as Windows has it saved now (machine, then user): an installer's new folder shows without a restart."""
    try:
        import winreg  # type: ignore[import-not-found]
    except ImportError:
        return []
    out: list[str] = []
    for hive, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(hive, sub) as k:
                value, _ = winreg.QueryValueEx(k, "Path")
            out += [os.path.expandvars(p) for p in str(value).split(";") if p]
        except OSError:
            continue
    return out


def _winget_packages(local: Path | None) -> list[Path]:
    """Folders winget unpacked "portable" programs into (uv): used when it couldn't make a link in WinGet\\Links
    and only added the folder to the saved PATH (1.6.2)."""
    if not local:
        return []
    base = local / "Microsoft" / "WinGet" / "Packages"
    out: list[Path] = []
    for d in _safe_dirs(base)[:200]:
        out.append(d)
        out += _safe_dirs(d)[:20]
    return out


@dataclass
class System:
    """Where to look: the real computer (``System.here()``) or a made-up one in the tests."""

    os: str  # "windows", "mac" or "linux"
    path: list[Path]  # PATH, as folders
    env: dict[str, str]
    home: Path
    root: Path | None = None  # tests: fixed folders (/Applications, C:\\ProgramData...) live under here
    run: Runner = _real_runner

    @classmethod
    def here(cls) -> System:
        name = _os_name()
        dirs = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
        if name == "windows":
            dirs += [p for p in _windows_saved_path() if p not in dirs]
        return cls(os=name, path=[Path(p) for p in dirs], env=dict(os.environ), home=Path.home())

    def at(self, fixed: str) -> Path:
        """A fixed folder such as /Applications (under ``root`` in the tests)."""
        if self.root is None:
            return Path(fixed)
        return self.root / fixed.replace(":", "").lstrip("/\\")

    def env_dir(self, name: str) -> Path | None:
        v = self.env.get(name)
        return Path(v) if v else None

    def exts(self) -> list[str]:
        if self.os != "windows":
            return [""]
        return [e.lower() for e in (self.env.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD").split(";") if e] + [""]

    def is_program(self, p: Path) -> bool:
        try:
            if not p.is_file():
                return False
        except OSError:
            return False
        return self.os == "windows" or os.access(p, os.X_OK)

    def extra_dirs(self) -> list[Path]:
        """Where installers put programs that a window opened from the Start menu or Finder may not have on PATH."""
        h = self.home
        if self.os == "windows":
            out = [d / "Microsoft" / "WinGet" / "Links" for d in [self.env_dir("LOCALAPPDATA")] if d]
            out += [d / "npm" for d in [self.env_dir("APPDATA")] if d]
            out += [h / ".local" / "bin", h / ".cargo" / "bin"]
            return out + _winget_packages(self.env_dir("LOCALAPPDATA"))
        if self.os == "mac":
            return [self.at("/opt/homebrew/bin"), self.at("/usr/local/bin"), h / ".local" / "bin", h / ".cargo" / "bin"]
        return [h / ".local" / "bin", h / ".cargo" / "bin", self.at("/snap/bin"), self.at("/usr/local/bin")]

    def which(self, name: str) -> Path | None:
        """The program called ``name`` on PATH (then the usual extra folders), or None."""
        seen: set[str] = set()
        for d in [*self.path, *self.extra_dirs()]:
            key = str(d).lower()
            if key in seen:
                continue
            seen.add(key)
            for ext in self.exts():
                p = d / (name + ext)
                if self.is_program(p):
                    return p
        return None


# -- versions -----------------------------------------------------------------------------------------
_VERSION = re.compile(r"(?<![\w.])v?(\d+\.\d+(?:\.\d+)?)")


def parse_version(text: str) -> str:
    """The first version number in a program's answer: 'git version 2.47.1.windows.1' -> '2.47.1'."""
    text = text or ""
    m = re.search(r'version "(\d+(?:\.\d+)*)', text)  # java -version: openjdk version "17.0.13" 2024-10-15
    if m:
        v = m.group(1)
        return v[2:] if v.startswith("1.") and v.count(".") >= 1 and v.split(".")[1] in "5678" else v
    m = _VERSION.search(text)
    return m.group(1) if m else ""


def version_tuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3])


def at_least(v: str, minimum: str) -> bool:
    return not minimum or not v or version_tuple(v) >= version_tuple(minimum)


# -- the catalog --------------------------------------------------------------------------------------
@dataclass
class Tool:
    id: str
    name: str
    group: str
    why: str  # one plain line: what it's for
    names: tuple[str, ...] = ()  # programs to look for on PATH
    version_args: tuple[str, ...] = ("--version",)
    min_version: str = ""
    winget: str = ""  # the exact winget package id
    brew: tuple[str, ...] = ()  # what goes after `brew install`
    any_os: tuple[str, ...] = ()  # the same command on every system (npm, npx)
    linux: str = ""  # the words for Linux: what to install
    needs: tuple[str, ...] = ()  # tools that must be here first
    admin: bool = False  # Windows asks permission (the installer is for every user)
    reboot: bool = False
    note: str = ""  # after the install, what else there is
    size: str = ""
    places: Callable[[System], list[Path]] = field(default=lambda s: [])
    finder: Callable[[System, Tool], dict[str, Any] | None] | None = None
    extras: tuple[str, ...] = ()  # programs that come with it (npm, npx, uvx)
    user_scope: bool = False  # winget can install it just for this user (no permission box): tried first
    fallback: str = ""  # when winget's download keeps breaking: "msi" downloads the maker's own installer file
    fallback_host: str = ""  # ... only from here (https), checked against winget's own hash


def _glob(base: Path | None, *patterns: str) -> list[Path]:
    if not base:
        return []
    out: list[Path] = []
    for pat in patterns:
        try:
            out += sorted(base.glob(pat), key=lambda p: version_tuple(p.as_posix()), reverse=True)
        except (OSError, ValueError):
            continue
    return out


def _pf(s: System) -> list[Path]:
    return [d for d in (s.env_dir("ProgramFiles"), s.env_dir("ProgramFiles(x86)")) if d]


def _git_places(s: System) -> list[Path]:
    if s.os == "windows":
        return [d / "Git" / "cmd" / "git.exe" for d in _pf(s)]
    return [s.at("/usr/bin/git")] if s.os == "linux" else []


def _node_places(s: System) -> list[Path]:
    return [d / "nodejs" / "node.exe" for d in _pf(s)] if s.os == "windows" else []


def _python_places(s: System) -> list[Path]:
    if s.os == "windows":
        return _glob(s.env_dir("LOCALAPPDATA"), "Programs/Python/Python3*/python.exe") + \
            [p for d in _pf(s) for p in _glob(d, "Python3*/python.exe")]
    return []


def _java_places(s: System) -> list[Path]:
    exe = "java.exe" if s.os == "windows" else "java"
    out = [d / "bin" / exe for d in [s.env_dir("JAVA_HOME")] if d]
    if s.os == "windows":
        for d in _pf(s):
            out += _glob(d, "Eclipse Adoptium/jdk-*/bin/java.exe", "Microsoft/jdk-*/bin/java.exe",
                         "Java/jdk-*/bin/java.exe")
            out.append(d / "Android" / "Android Studio" / "jbr" / "bin" / "java.exe")
    elif s.os == "mac":
        out += _glob(s.at("/Library/Java/JavaVirtualMachines"), "*/Contents/Home/bin/java")
        out.append(s.at("/Applications/Android Studio.app/Contents/jbr/Contents/Home/bin/java"))
    else:
        out += _glob(s.at("/usr/lib/jvm"), "*/bin/java")
    return out


def _godot_places(s: System) -> list[Path]:
    """Where Godot is usually unpacked (the same places as harness/godot.py, for any system)."""
    if s.os == "mac":
        return [s.at("/Applications/Godot.app/Contents/MacOS/Godot"),
                s.home / "Applications" / "Godot.app" / "Contents" / "MacOS" / "Godot"]
    if s.os != "windows":
        return []
    dirs = [d for d in (s.env_dir("ProgramFiles"), s.env_dir("ProgramFiles(x86)"), s.env_dir("LOCALAPPDATA")) if d]
    dirs += [s.home / "Godot", s.home / "Desktop", s.home / "Downloads"]
    out: list[Path] = []
    for d in dirs:
        out += _glob(d, "Godot*/Godot_v4*console.exe", "Godot_v4*console.exe", "Godot*/Godot_v4*.exe", "Godot_v4*.exe",
                     "Godot*/Godot*.exe", "Programs/Godot*/Godot*.exe",
                     "Microsoft/WinGet/Packages/GodotEngine.GodotEngine*/Godot_v4*console.exe",
                     "Microsoft/WinGet/Packages/GodotEngine.GodotEngine*/Godot_v4*.exe")
    return out


def _blender_places(s: System) -> list[Path]:
    if s.os == "windows":
        return [p for d in _pf(s) for p in _glob(d, "Blender Foundation/Blender*/blender.exe")]
    if s.os == "mac":
        return [s.at("/Applications/Blender.app/Contents/MacOS/Blender")]
    return [s.at("/snap/bin/blender")]


def _uv_places(s: System) -> list[Path]:
    exe = "uv.exe" if s.os == "windows" else "uv"
    out = [s.home / ".local" / "bin" / exe, s.home / ".cargo" / "bin" / exe]
    if s.os == "windows":
        out += _glob(s.env_dir("LOCALAPPDATA"), "Microsoft/WinGet/Packages/astral-sh.uv*/uv.exe",
                     "Microsoft/WinGet/Packages/astral-sh.uv*/*/uv.exe")
    return out


def _claude_places(s: System) -> list[Path]:
    exe = "claude.exe" if s.os == "windows" else "claude"
    return [s.home / ".local" / "bin" / exe, s.home / ".claude" / "local" / exe]


def _sdk_dirs(s: System) -> list[Path]:
    out = [d for d in (s.env_dir("ANDROID_HOME"), s.env_dir("ANDROID_SDK_ROOT")) if d]
    if s.os == "windows":
        out += [d / "Android" / "Sdk" for d in [s.env_dir("LOCALAPPDATA")] if d]
    elif s.os == "mac":
        out.append(s.home / "Library" / "Android" / "sdk")
    else:
        out += [s.home / "Android" / "Sdk", s.at("/opt/android-sdk"), s.at("/usr/lib/android-sdk")]
    return out


def _find_gdrive(s: System, tool: Tool) -> dict[str, Any] | None:
    """Google Drive for desktop's "My Drive" folder (where backups go by themselves; backup.py)."""
    from .backup import find_drive_folders

    try:
        found = find_drive_folders(s.home, {"windows": "win32", "mac": "darwin"}.get(s.os, "linux"))
    except Exception:  # noqa: BLE001 - a drive that isn't ready
        found = []
    return {"where": str(found[0]), "version": "", "detail": "your My Drive folder"} if found else None


def _find_android(s: System, tool: Tool) -> dict[str, Any] | None:
    for d in _sdk_dirs(s):
        parts = [x for x in ("platform-tools", "cmdline-tools", "build-tools", "platforms") if (d / x).is_dir()]
        if not parts:
            continue
        builds = sorted((p.name for p in _safe_dirs(d / "build-tools")), key=version_tuple, reverse=True)
        plats = sorted((p.name for p in _safe_dirs(d / "platforms")), key=version_tuple, reverse=True)
        detail = ", ".join(x for x in (f"Android {plats[0].removeprefix('android-')} platform" if plats else "",
                                       f"build tools {builds[0]}" if builds else "") if x)
        return {"where": str(d), "version": builds[0] if builds else "", "detail": detail or "the SDK folder"}
    return None


def _safe_dirs(d: Path) -> list[Path]:
    try:
        return [p for p in d.iterdir() if p.is_dir()]
    except OSError:
        return []


def _unreal_installs(s: System) -> list[tuple[str, Path]]:
    """Every Unreal Engine the Epic launcher installed: (version, folder), the newest first."""
    found: dict[str, Path] = {}
    if s.os == "windows":
        dat = (s.env_dir("ProgramData") or s.at("C:/ProgramData")) / "Epic" / "UnrealEngineLauncher" / \
            "LauncherInstalled.dat"
        try:
            listed = json.loads(dat.read_text(encoding="utf-8")).get("InstallationList") or []
        except (OSError, ValueError, AttributeError):
            listed = []
        for item in listed:
            if str(item.get("AppName", "")).startswith("UE_") and item.get("InstallLocation"):
                found[str(Path(item["InstallLocation"]))] = Path(item["InstallLocation"])
        bases = [d / "Epic Games" for d in _pf(s)]
    elif s.os == "mac":
        bases = [s.at("/Users/Shared/Epic Games")]
    else:
        bases = []
    for b in bases:
        for p in _glob(b, "UE_*"):
            found.setdefault(str(p), p)
    out = []
    for p in found.values():
        if not (p / "Engine").is_dir():
            continue
        out.append((_unreal_version(p), p))
    return sorted(out, key=lambda x: version_tuple(x[0]), reverse=True)


def _unreal_version(p: Path) -> str:
    try:
        b = json.loads((p / "Engine" / "Build" / "Build.version").read_text(encoding="utf-8"))
        return f"{b['MajorVersion']}.{b['MinorVersion']}.{b.get('PatchVersion', 0)}"
    except (OSError, ValueError, KeyError, TypeError):
        m = re.search(r"UE_(\d+\.\d+)", p.name)
        return m.group(1) if m else ""


def _find_unreal(s: System, tool: Tool) -> dict[str, Any] | None:
    installs = _unreal_installs(s)
    if not installs:
        return None
    v, p = installs[0]
    editor = p / "Engine" / "Binaries" / ("Win64/UnrealEditor.exe" if s.os == "windows" else "Mac/UnrealEditor.app")
    return {"where": str(editor if editor.exists() else p), "version": v,
            "also": [f"{ver or '?'} in {path}" for ver, path in installs[1:]]}


def _playwright_dirs(s: System) -> list[Path]:
    own = s.env.get("PLAYWRIGHT_BROWSERS_PATH")
    if own and own != "0":
        return [Path(own)]
    if s.os == "windows":
        return [d / "ms-playwright" for d in [s.env_dir("LOCALAPPDATA")] if d]
    if s.os == "mac":
        return [s.home / "Library" / "Caches" / "ms-playwright"]
    return [s.home / ".cache" / "ms-playwright"]


def _find_playwright(s: System, tool: Tool) -> dict[str, Any] | None:
    for d in _playwright_dirs(s):
        browsers = sorted((p for p in _safe_dirs(d) if re.fullmatch(r"chromium(_headless_shell)?-\d+", p.name)),
                          key=lambda p: version_tuple(p.name), reverse=True)
        if browsers:
            build = browsers[0].name.rsplit("-", 1)[1]
            return {"where": str(browsers[0]), "version": "", "detail": f"Chromium, Playwright's build {build}"}
    return None


CATALOG: list[Tool] = [
    Tool("git", "Git", "Basics", "Keeps every project's history, so any change can be undone.",
         names=("git",), winget="Git.Git", brew=("git",), linux="sudo apt install git", admin=True,
         places=_git_places, user_scope=True),
    Tool("node", "Node.js", "Basics", "Runs web apps and the helpers for Godot, Claude Code and Codex (with npm and npx).",
         names=("node",), winget="OpenJS.NodeJS.LTS", brew=("node",), linux="sudo apt install nodejs npm",
         admin=True, places=_node_places, extras=("npm", "npx")),
    Tool("python", "Python", "Basics", "Runs Python apps and their tests.",
         names=("python3", "python", "py"), winget="Python.Python.3.13", brew=("python@3.13",),
         linux="sudo apt install python3 python3-venv", places=_python_places, user_scope=True),
    Tool("uv", "uv", "Basics", "Starts Python helpers such as MCP for Blender (with uvx).",
         names=("uv",), winget="astral-sh.uv", brew=("uv",),
         linux="curl -LsSf https://astral.sh/uv/install.sh | sh", places=_uv_places, extras=("uvx",),
         user_scope=True),
    Tool("playwright", "Playwright's browser", "Basics", "Takes the pictures of your apps that you see in Live.",
         any_os=("npx", "-y", "playwright", "install", "chromium"), needs=("node",), finder=_find_playwright,
         version_args=(), size="about 150 MB"),
    Tool("libreoffice", "LibreOffice", "Basics",
         "Shows Word, Excel and PowerPoint files exactly as they look, as a PDF (Files tab).",
         names=("soffice", "libreoffice"), winget="TheDocumentFoundation.LibreOffice", brew=("--cask", "libreoffice"),
         linux="sudo apt install libreoffice", admin=True, size="about 350 MB",
         fallback="msi", fallback_host="https://download.documentfoundation.org/",
         places=lambda s: [d / "LibreOffice" / "program" / "soffice.exe" for d in _pf(s)] if s.os == "windows" else []),
    Tool("gdrive", "Google Drive for desktop", "Basics",
         "Keeps a copy of your settings and plans off this computer (Settings → Backups uses it by itself).",
         winget="Google.GoogleDrive", brew=("--cask", "google-drive"),
         linux="Google Drive for desktop isn't made for Linux: choose another backup folder in Settings → Backups.",
         admin=True, finder=_find_gdrive, version_args=(), size="about 300 MB",
         note="Sign in to Google Drive once it has installed; backups then go there by themselves."),
    Tool("java", "Java (JDK 17 or newer)", "Phone apps", "Builds Android apps (APKs).",
         names=("java",), version_args=("-version",), min_version="17", winget="EclipseAdoptium.Temurin.17.JDK",
         brew=("--cask", "temurin@17"), linux="sudo apt install openjdk-17-jdk", admin=True, places=_java_places),
    Tool("android", "Android SDK", "Phone apps", "Builds and installs Android apps (APKs).",
         winget="Google.AndroidStudio", brew=("--cask", "android-studio"),
         linux="Install Android Studio from developer.android.com, or the command-line tools into ~/Android/Sdk",
         admin=True, finder=_find_android, version_args=(), size="about 3 GB",
         note="Open Android Studio once after it installs: it downloads the SDK the first time."),
    Tool("emulator", "Android emulator", "Phone apps",
         "Starts a test phone on this computer, so the harness can open your Android apps and picture them.",
         needs=("android",), finder=lambda s, t: __import__("roundtable.harness.emulator", fromlist=["x"]).find_emulator_tool(s, t),
         version_args=(), size="about 1.5 GB", note="The harness makes the test phone itself after you say yes on its card."),
    Tool("godot", "Godot", "Games and 3D", "Makes 2D and 3D games; the harness starts the game itself to check it.",
         names=("godot", "godot4", "Godot"), min_version="4.4", winget="GodotEngine.GodotEngine",
         brew=("--cask", "godot"), linux="flatpak install flathub org.godotengine.Godot (or download it from godotengine.org)",
         places=_godot_places, user_scope=True),
    Tool("unreal", "Unreal Engine", "Games and 3D", "Makes big 3D games; its MCP server lets helpers work in the editor.",
         min_version="5.8", winget="EpicGames.EpicGamesLauncher", brew=("--cask", "epic-games"),
         linux="Unreal Engine isn't offered for Linux through the Epic launcher.", admin=True,
         finder=_find_unreal, version_args=(), size="about 60 GB",
         note="This installs the Epic Games Launcher. Then sign in there and add Unreal Engine 5.8 "
              "(Unreal Engine → Library → +)."),
    Tool("blender", "Blender", "Games and 3D", "Makes the 3D models for your games.",
         names=("blender",), winget="BlenderFoundation.Blender", brew=("--cask", "blender"),
         linux="sudo snap install blender --classic", admin=True, places=_blender_places),
    Tool("claude", "Claude Code", "AI helpers", "Anthropic's coding helper, run in a terminal.",
         names=("claude",), any_os=("npm", "install", "-g", "@anthropic-ai/claude-code"), needs=("node",),
         places=_claude_places),
    Tool("codex", "Codex", "AI helpers", "OpenAI's coding helper, run in a terminal.",
         names=("codex",), any_os=("npm", "install", "-g", "@openai/codex"), needs=("node",)),
]
BY_ID = {t.id: t for t in CATALOG}
GROUPS = ["Basics", "Games and 3D", "Phone apps", "AI helpers"]


# -- finding ------------------------------------------------------------------------------------------
def _candidates(s: System, tool: Tool, godot_path: str | None) -> list[Path]:
    out: list[Path] = []
    if tool.id == "godot":
        for v in (godot_path, s.env.get("GODOT")):
            if v:
                p = Path(v).expanduser()
                out.append(p if p.is_file() else (s.which(v) or p))
    for n in tool.names:
        p = s.which(n)
        if p:
            out.append(p)
    out += tool.places(s)
    seen: set[str] = set()
    uniq = []
    for p in out:
        if str(p) not in seen:
            seen.add(str(p))
            uniq.append(p)
    return uniq


def _store_stub(p: Path) -> bool:
    """Windows' 'python' that only opens the Microsoft Store."""
    return "windowsapps" in str(p).lower() and p.name.lower().startswith(("python", "py"))


def find(tool: Tool | str, s: System | None = None, versions: bool = True,
         godot_path: str | None = None) -> dict[str, Any]:
    """One tool on this computer: {state: found | missing | old | broken, version, where, detail, also}."""
    tool = BY_ID[tool] if isinstance(tool, str) else tool
    s = s or System.here()
    got: dict[str, Any] | None = None
    broken = ""
    if tool.finder:
        got = tool.finder(s, tool)
    else:
        for p in _candidates(s, tool, godot_path):
            if not s.is_program(p):
                continue
            if not versions or not tool.version_args:
                if _store_stub(p):
                    continue
                got = {"where": str(p), "version": ""}
                break
            code, out = s.run([str(p), *tool.version_args], VERSION_TIMEOUT)
            v = parse_version(out)
            if code == 0 and v or (v and tool.id == "java"):
                got = {"where": str(p), "version": v}
                break
            broken = broken or str(p)
    row: dict[str, Any] = {"state": "missing", "version": "", "where": "", "detail": "", "also": []}
    if got:
        row.update({k: v for k, v in got.items() if v is not None})
        row["state"] = "old" if not at_least(row["version"], tool.min_version) else "found"
        if tool.extras:
            row["extras"] = {e: bool(s.which(e) or (Path(row["where"]).parent / e).exists()) for e in tool.extras}
            missing = [e for e, ok in row["extras"].items() if not ok]
            if missing:
                row["detail"] = (row["detail"] + "; " if row["detail"] else "") + f"{' and '.join(missing)} not found"
    elif broken:
        row.update(state="broken", where=broken)
    return row


def install_plan(tool: Tool | str, os_name: str) -> dict[str, Any]:
    """How the Install button installs it here: {can, command (argv), shown, text, admin, reboot, needs, note,
    machine_command (Windows: the for-everyone install tried when the just-for-you one fails), permission}."""
    tool = BY_ID[tool] if isinstance(tool, str) else tool
    argv: list[str] = []
    machine: list[str] = []
    via = ""
    if tool.any_os:
        argv, via = list(tool.any_os), tool.any_os[0]
    elif os_name == "windows" and tool.winget:
        machine, via = ["winget", "install", "--id", tool.winget, *WINGET_FLAGS], "winget"
        argv = [*machine, "--scope", "user"] if tool.user_scope else machine
        if not tool.user_scope:
            machine = []
    elif os_name == "mac" and tool.brew:
        argv, via = ["brew", "install", *tool.brew], "brew"
    admin = bool(argv) and via == "winget" and tool.admin and not tool.user_scope
    plan: dict[str, Any] = {
        "can": bool(argv), "via": via, "command": argv, "shown": " ".join(_quote(a) for a in argv),
        "text": "" if argv else (tool.linux if os_name == "linux" else "There's no automatic install for this here."),
        "admin": admin, "reboot": tool.reboot, "machine_command": machine,
        "permission": permission_words(tool.name) if admin else "",
        "needs": list(tool.needs), "note": tool.note, "size": tool.size,
    }
    return plan


def permission_words(name: str) -> str:
    return f"Windows will ask for permission to install {name} – press Yes."


def _quote(a: str) -> str:
    return f'"{a}"' if " " in a else a


def confirm_words(tool: Tool | str, os_name: str) -> str:
    """What the owner is told before an install that needs permission, a restart or a big download; '' if none."""
    tool = BY_ID[tool] if isinstance(tool, str) else tool
    plan = install_plan(tool, os_name)
    parts = []
    if plan["admin"]:
        parts.append(plan["permission"])
    if plan["reboot"]:
        parts.append("The computer needs a restart afterwards.")
    if plan["size"]:
        parts.append(f"It's a big download ({plan['size']}).")
    if plan["note"]:
        parts.append(plan["note"])
    return " ".join(parts)


_cache: dict[str, Any] = {"at": 0.0, "rows": None, "key": None}
_cache_lock = threading.Lock()
CACHE_SECONDS = 120.0


def status(s: System | None = None, versions: bool = True, godot_path: str | None = None,
           fresh: bool = False) -> list[dict[str, Any]]:
    """Every tool in the catalog: found or missing, how to install it, in the page's order."""
    real = s is None
    s = s or System.here()
    key = (versions, godot_path)
    if real and not fresh:
        with _cache_lock:
            if _cache["rows"] is not None and _cache["key"] == key and time.monotonic() - _cache["at"] < CACHE_SECONDS:
                return [dict(r) for r in _cache["rows"]]
    with ThreadPoolExecutor(max_workers=6) as pool:
        found = list(pool.map(lambda t: find(t, s, versions, godot_path), CATALOG))
    rows = []
    for tool, row in zip(CATALOG, found):
        plan = install_plan(tool, s.os)
        rows.append({"id": tool.id, "name": tool.name, "group": tool.group, "why": tool.why,
                     "min_version": tool.min_version, **row, "install": plan})
    have = {r["id"]: r["state"] in ("found", "old") for r in rows}
    for r in rows:
        waiting = [BY_ID[n].name for n in r["install"]["needs"] if not have.get(n)]
        r["install"]["blocked"] = f"Install {' and '.join(waiting)} first." if waiting else ""
        r["words"] = _row_words(r)
    if real:
        with _cache_lock:
            _cache.update(at=time.monotonic(), rows=[dict(r) for r in rows], key=key)
    return rows


def forget_cache() -> None:
    with _cache_lock:
        _cache.update(at=0.0, rows=None)


def _row_words(r: dict[str, Any]) -> str:
    if r["state"] == "found":
        return f"Found{' · ' + r['version'] if r['version'] else ''}"
    if r["state"] == "old":
        return f"Too old ({r['version']}; needs {r['min_version']} or newer)"
    if r["state"] == "broken":
        return "There, but it didn't start"
    return "Not found"


# -- installing ---------------------------------------------------------------------------------------
Progress = Callable[[dict[str, Any]], None]


def _stream(argv: list[str], timeout: float, line: Line) -> int | None:
    """Run an installer, passing on its output a piece at a time: each carriage return (a progress bar's redraw)
    is a piece of its own, backspaces (winget's spinner) and escape codes taken out. ``line`` decides what is
    a bar (the progress) and what goes in the log."""
    from .harness.safeenv import clean_env
    from .installprogress import pieces

    kw: dict[str, Any] = {}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            env=clean_env(), **kw)
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    last = ""
    try:
        assert proc.stdout is not None
        buf = b""
        while True:
            chunk = proc.stdout.read1(4096) if hasattr(proc.stdout, "read1") else proc.stdout.read(4096)
            if not chunk:
                break
            buf += chunk
            cut = max(buf.rfind(b"\r"), buf.rfind(b"\n"))
            if cut < 0:
                continue
            done, buf = buf[:cut + 1], buf[cut + 1:]
            for text in pieces(_decode(done)):
                if text != last:
                    last = text
                    line(text[:300])
        for text in pieces(_decode(buf)):
            if text != last:
                line(text[:300])
        return proc.wait()
    finally:
        timed_out = not timer.is_alive()
        timer.cancel()
        if timed_out:
            line("It took too long and was stopped.")


def _decode(b: bytes) -> str:
    """winget writes UTF-8 when it can, else the console's code page: never fail on either."""
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp437", errors="replace")


def u32(code: int | None) -> int | None:
    """An exit code as Windows shows it (2147954552 = 0x80072F78), whichever way round it came."""
    return None if code is None else code & 0xFFFFFFFF


_EXIT_IN_TEXT = re.compile(r"exit code:?\s*(-?\d+|0x[0-9a-f]+)", re.I)
_HEX_IN_TEXT = re.compile(r"0x(8007[0-9a-f]{4}|8a15[0-9a-f]{4}|8019[0-9a-f]{4})", re.I)


def codes_seen(code: int | None, text: str) -> list[int]:
    """The process's code and every code the installer's own lines name ("Installer failed with exit code: 1602")."""
    out = [c for c in [u32(code)] if c is not None]
    for m in _EXIT_IN_TEXT.finditer(text or ""):
        v = m.group(1)
        out.append(u32(int(v, 16) if v.lower().startswith("0x") else int(v)) or 0)
    out += [int(m.group(1), 16) for m in _HEX_IN_TEXT.finditer(text or "")]
    return out


def outcome(code: int | None, text: str = "", via: str = "winget") -> str:
    """ok · already · cancelled (No in Windows' box) · download (it broke off) · hash · scope (nothing for
    this scope) · timeout · failed."""
    if code is None:
        return "timeout"
    c = u32(code)
    if c == 0:
        return "ok"
    if via == "winget" and c in WINGET_ALREADY:
        return "already"
    seen = codes_seen(code, text)
    low = (text or "").lower()
    if any(x in CANCELLED for x in seen) or "cancelled by the user" in low or "canceled by the user" in low:
        return "cancelled"
    if any(_is_net(x) for x in seen) or DOWNLOAD_FAILED in seen:
        return "download"
    if HASH_MISMATCH in seen or "hash does not match" in low:
        return "hash"
    if NO_APPLICABLE_INSTALLER in seen or "no applicable installer" in low:
        return "scope"
    return "failed"


def _is_net(c: int) -> bool:
    return 0x80072EE1 <= c <= 0x80072FA8 or 0x80190000 <= c <= 0x801901FF


def net_words(code: int | None, text: str = "") -> str:
    for c in codes_seen(code, text):
        if c in NET_WORDS:
            return NET_WORDS[c]
    return "the connection broke"


def _consent_showing() -> bool:
    """Windows' permission box is up (consent.exe runs while it shows)."""
    if os.name != "nt":
        return False
    try:
        p = subprocess.run(["tasklist", "/FI", "IMAGENAME eq consent.exe", "/NH"], capture_output=True, text=True,
                           timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
        return "consent.exe" in (p.stdout or "").lower()
    except (OSError, subprocess.SubprocessError):
        return False


def watch_permission(tracker: Any, stop: threading.Event, showing: Callable[[], bool], every: float = 1.5) -> None:
    """While the installer runs: "Waiting for you to press Yes in Windows' box" when the box is up."""
    while not stop.is_set():
        try:
            up = showing()
        except Exception:  # noqa: BLE001 - never stops an install
            up = False
        phase = tracker.view()["phase"]
        if up and phase in ("install", "check", "download", "start"):
            tracker.set("wait_yes")
        elif not up and phase == "wait_yes":
            tracker.set("install")
        stop.wait(every)


def _registry_environment() -> list[dict[str, str]]:
    """The saved environment (machine, then user), as Windows has it now: {name: raw value}."""
    try:
        import winreg  # type: ignore[import-not-found]
    except ImportError:
        return []
    out: list[dict[str, str]] = []
    for hive, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        vals: dict[str, str] = {}
        try:
            with winreg.OpenKey(hive, sub) as k:
                i = 0
                while True:
                    try:
                        n, v, _ = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    vals[str(n)] = str(v)
                    i += 1
        except OSError:
            pass
        out.append(vals)
    return out


def _expand(value: str, names: dict[str, str]) -> str:
    """%NAME% filled in from ``names`` (case doesn't matter, as on Windows); unknown ones left as they are."""
    low = {k.lower(): v for k, v in names.items()}
    return re.sub(r"%([^%;]+)%", lambda m: low.get(m.group(1).lower(), m.group(0)), value)


def refresh_path(env: dict[str, str] | None = None,
                 reader: Callable[[], list[dict[str, str]]] = _registry_environment, sep: str = os.pathsep) -> list[str]:
    """After an install: the saved PATH (machine and user, %VARS% expanded) into this app's own environment, so
    a new program is found without closing the app. Returns the folders added."""
    env = os.environ if env is None else env
    saved = reader()
    if not saved:
        return []
    names = dict(env)
    for vals in saved:  # the saved variables too (JAVA_HOME set by the installer a moment ago)
        names.update({k: v for k, v in vals.items() if k.lower() != "path"})
    have = [p for p in (env.get("PATH") or "").split(sep) if p]
    seen = {p.rstrip("\\/").lower() for p in have}
    added: list[str] = []
    for vals in saved:
        raw = next((v for k, v in vals.items() if k.lower() == "path"), "")
        for p in _expand(raw, names).split(";"):
            p = p.strip()
            if p and "%" not in p and p.rstrip("\\/").lower() not in seen:
                seen.add(p.rstrip("\\/").lower())
                added.append(p)
    if added:
        env["PATH"] = sep.join([*have, *added])
    return added


def _remember_folder(where: str, env: dict[str, str] | None = None) -> None:
    """A tool found outside PATH (WinGet's Packages folder): its folder on this app's PATH, for the helpers."""
    env = os.environ if env is None else env
    d = str(Path(where).parent)
    have = [p for p in (env.get("PATH") or "").split(os.pathsep) if p]
    if d.rstrip("\\/").lower() not in {p.rstrip("\\/").lower() for p in have}:
        env["PATH"] = os.pathsep.join([*have, d])


def run_install(tool_id: str, line: Line, s: System | None = None,
                stream: Callable[[list[str], float, Line], int | None] = _stream,
                recheck: Callable[[], System] | None = None, progress: Progress | None = None,
                sleep: Callable[[float], None] = time.sleep, permission: Callable[[], bool] | None = None,
                opener: Callable[..., Any] | None = None, path_reader: Callable[[], list[dict[str, str]]] | None = None,
                ) -> dict[str, Any]:
    """Install one tool (the owner pressed Install), then look for it again. Returns what the job shows.

    ``progress(view)`` gets how far it has got (installprogress.Tracker.view) whenever that changes. A broken
    download is tried once more by itself; a just-for-you install that fails is tried for everyone (Windows
    then asks permission); LibreOffice's own installer file is the last try when winget's download keeps
    breaking."""
    from .installprogress import Tracker

    tool = BY_ID.get(tool_id)
    if not tool:
        raise ValueError("The harness doesn't know that tool. Refresh the page and try again.")
    s = s or System.here()
    real = s.root is None
    plan = install_plan(tool, s.os)
    if not plan["can"]:
        raise ValueError(f"{tool.name} can't be installed from the app here. {plan['text']}".strip())
    have = {t: find(t, s, versions=False)["state"] != "missing" for t in plan["needs"]}
    waiting = [BY_ID[t].name for t, ok in have.items() if not ok]
    if waiting:
        raise ValueError(f"Install {' and '.join(waiting)} first, then {tool.name}.")
    program = s.which(plan["command"][0])
    if not program:
        raise ValueError(_no_installer(plan["via"]))
    tracker = Tracker(on_change=progress, admin=plan["admin"], name=tool.name)
    if progress:
        progress(tracker.view())
    recent: list[str] = []

    def out(text: str) -> None:
        recent.append(text)
        del recent[:-80]
        if not tracker.feed(text):
            line(text)

    if permission is None:
        permission = _consent_showing if (real and s.os == "windows") else (lambda: False)

    def attempt(argv: list[str], shown: str, admin: bool) -> tuple[int | None, str]:
        recent.clear()
        tracker.admin = admin
        line(f"Installing {tool.name}: {shown}")
        stop = threading.Event()
        watcher = None
        if admin and s.os == "windows":
            watcher = threading.Thread(target=watch_permission, args=(tracker, stop, permission), daemon=True)
            watcher.start()
        try:
            code = stream(argv, INSTALL_TIMEOUT, out)
        finally:
            stop.set()
            if watcher:
                watcher.join(timeout=5)
        return code, "\n".join(recent)

    def with_retry(argv: list[str], shown: str, admin: bool) -> tuple[int | None, str, str]:
        code, text = attempt(argv, shown, admin)
        kind = outcome(code, text, plan["via"])
        if kind in ("download", "hash"):
            tracker.set("retry")
            line(f"The download broke off ({net_words(code, text)}). Trying once more in a moment.")
            sleep(RETRY_WAIT)
            code, text = attempt(argv, shown, admin)
            kind = outcome(code, text, plan["via"])
        return code, text, kind

    argv = [str(program), *plan["command"][1:]]
    code, text, kind = with_retry(argv, plan["shown"], plan["admin"])
    if plan["machine_command"] and kind in ("failed", "scope"):
        line(f"It didn't install just for you, so it will install for everyone on this PC. "
             f"{permission_words(tool.name)}")
        m = plan["machine_command"]
        code, text, kind = with_retry([str(program), *m[1:]], " ".join(_quote(a) for a in m), tool.admin)
    used_fallback = False
    if kind in ("download", "hash") and tool.fallback == "msi" and s.os == "windows":
        line(f"winget's download keeps breaking, so the harness is fetching {tool.name}'s own installer instead.")
        fb = _msi_fallback(tool, s, program, line, tracker, stream, out, opener)
        if fb is not None:
            used_fallback = True
            code, text = fb
            kind = outcome(code, text, "msi")
    forget_cache()
    tracker.set("check", "Looking for it")
    if real and s.os == "windows":
        try:
            refresh_path(reader=path_reader or _registry_environment)
        except Exception:  # noqa: BLE001 - only a better chance of finding it
            pass
    again = find(tool, recheck() if recheck else System.here() if real else s)
    if again["state"] == "found" and real and again.get("where"):
        _remember_folder(again["where"])
    ok_code = kind in ("ok", "already")
    if again["state"] == "found":
        words = f"{tool.name}{' ' + again['version'] if again['version'] else ''} is ready."
        if plan["note"]:
            words += " " + plan["note"]
    elif kind == "cancelled":
        words = f"You pressed No, so {tool.name} wasn't installed. Press Install to try again."
    elif kind == "download":
        words = f"The download broke off ({net_words(code, text)}). Press Install to try again."
    elif kind == "hash":
        words = (f"The download didn't match its checksum, so {tool.name} wasn't installed (that keeps you safe). "
                 "Press Install to try again.")
    elif kind == "timeout":
        words = f"{tool.name} took too long to install and was stopped. Press Install to try again."
    elif ok_code:
        words = (f"It finished, but {tool.name} still isn't found. Close {NAME} and open it again so it "
                 "sees the new program, then press Check again.")
    else:
        shown = f"0x{u32(code):08X}" if code is not None and u32(code) > 0xFFFF else str(code)
        words = (f"{tool.name} didn't install (the installer stopped with code {shown}). The installer's lines "
                 "under More say why; press Install to try again.")
    line(words)
    tracker.set("done" if again["state"] == "found" else "failed", "Done" if again["state"] == "found" else words)
    if plan["reboot"] and ok_code:
        line("Restart the computer to finish.")
    return {"tool": tool.id, "ok": again["state"] == "found", "code": code, "words": words, "row": again,
            "outcome": kind, "fallback": used_fallback, "progress": tracker.view()}


# -- LibreOffice's own installer file (when winget's download keeps breaking) ---------------------------
_SHOW_URL = re.compile(r"Installer Url:\s*(\S+)", re.I)
_SHOW_SHA = re.compile(r"Installer SHA256:\s*([0-9a-fA-F]{64})", re.I)
MSI_TIMEOUT = 60 * 60.0


def _open_url(url: str, timeout: float = 60.0):
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": "darkness-harness-tools"})
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - https on the maker's host, checked first


def download_checked(url: str, dest: Path, sha256: str, opener: Callable[..., Any],
                     on_bytes: Callable[[int, int | None], None] | None = None) -> int:
    """``url`` into ``dest``; refused unless its SHA-256 is ``sha256``. Returns the bytes."""
    import hashlib

    got = 0
    h = hashlib.sha256()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with opener(url, 120) as r, open(dest, "wb") as f:
        headers = getattr(r, "headers", None) or {}
        try:
            size = int(headers.get("Content-Length") or 0) or None
        except (TypeError, ValueError, AttributeError):
            size = None
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            got += len(chunk)
            h.update(chunk)
            f.write(chunk)
            if on_bytes:
                on_bytes(got, size)
    if size is not None and got != size:
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"the download stopped part-way ({got} of {size} bytes)")
    if h.hexdigest().lower() != sha256.lower():
        dest.unlink(missing_ok=True)
        raise RuntimeError("the download doesn't match its checksum")
    return got


def _downloads() -> Path:
    from .desktop import app_home

    return app_home() / "tools" / "downloads"


def _msi_fallback(tool: Tool, s: System, winget: Path, line: Line, tracker: Any,
                  stream: Callable[[list[str], float, Line], int | None], out: Line,
                  opener: Callable[..., Any] | None = None) -> tuple[int | None, str] | None:
    """The maker's own .msi (from ``tool.fallback_host`` only), its SHA-256 from winget's manifest (else the
    .sha256 next to the file), then msiexec with Windows' own progress bar. None: it couldn't be tried."""
    opener = opener or _open_url
    code, shown = s.run([str(winget), "show", "--id", tool.winget, "-e", "--accept-source-agreements"], 120)
    m = _SHOW_URL.search(shown or "")
    url = m.group(1) if m else ""
    if not url.startswith(tool.fallback_host) or not url.lower().endswith(".msi") or not tool.fallback_host:
        line("The installer file's address wasn't on the maker's own site, so it wasn't fetched.")
        return None
    sm = _SHOW_SHA.search(shown or "")
    sha = sm.group(1) if sm else ""
    if not sha:
        try:
            with opener(url + ".sha256", 60) as r:
                hm = re.search(r"\b[0-9a-fA-F]{64}\b", r.read(4096).decode("utf-8", errors="replace"))
            sha = hm.group(0) if hm else ""
        except Exception:  # noqa: BLE001
            sha = ""
    if not sha:
        line("There was no checksum to check the installer file against, so it wasn't fetched.")
        return None
    dest = (Path(s.env["ROUNDTABLE_DOWNLOADS"]) if s.env.get("ROUNDTABLE_DOWNLOADS") else _downloads()) / \
        re.sub(r"[^\w.\-]", "_", url.rsplit("/", 1)[-1])
    try:
        download_checked(url, dest, sha, opener, on_bytes=tracker.bytes)
    except Exception as ex:  # noqa: BLE001 - said plainly
        line(f"The installer file didn't download ({str(ex)[:160]}).")
        return 0x80072EFE, str(ex)
    tracker.set("check")
    line("The installer file matches its checksum.")
    msiexec = s.which("msiexec") or Path(s.env.get("SystemRoot") or "C:/Windows") / "System32" / "msiexec.exe"
    tracker.admin = True
    tracker.set("install")
    try:
        code = stream([str(msiexec), "/i", str(dest), "/passive", "/norestart"], MSI_TIMEOUT, out)
    finally:
        dest.unlink(missing_ok=True)
    return code, f"exit code: {code}"


def _no_installer(via: str) -> str:
    return {
        "winget": "Windows' installer (winget) isn't on this PC. Update “App Installer” from the Microsoft Store, "
                  "then try again.",
        "brew": "Homebrew isn't on this Mac. Install it from brew.sh, then try again.",
        "npm": "npm isn't found: install Node.js first (it comes with npm), then try again.",
        "npx": "npx isn't found: install Node.js first (it comes with npx), then try again.",
    }.get(via, "The installer isn't on this computer.")


# -- what projects need -------------------------------------------------------------------------------
def project_needs(root: Path) -> list[str]:
    """The tools a project's files show it needs: a Godot game, an Unreal project, Blender files, an Android app,
    a Node app."""
    from .harness.godot import project_dir

    root = Path(root)
    out: list[str] = []
    if project_dir(root):
        out.append("godot")
    top = _shallow(root, 2)
    if any(p.suffix == ".uproject" for p in top):
        out.append("unreal")
    if any(p.suffix == ".blend" for p in top):
        out.append("blender")
    gradles = [p for p in top if p.name in ("build.gradle", "build.gradle.kts")]
    if any("com.android" in _head(p) for p in gradles):
        out += ["java", "android"]
    if (root / "package.json").is_file():
        out.append("node")
    return out


_SKIP = {".git", ".harness", "node_modules", ".godot", "build", "dist", ".venv", "venv", "__pycache__"}


def _shallow(root: Path, depth: int) -> list[Path]:
    out: list[Path] = []
    try:
        items = list(root.iterdir())
    except OSError:
        return out
    for p in items:
        if p.name in _SKIP:
            continue
        out.append(p)
        if depth > 1 and p.is_dir() and not p.name.startswith("."):
            out += _shallow(p, depth - 1)
    return out


def _head(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")[:20000]
    except OSError:
        return ""


def needs_cards(projects: list[Path], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Needs-you cards: a project needs a tool this computer doesn't have (one card per tool and project)."""
    by_id = {r["id"]: r for r in rows}
    cards = []
    for root in projects:
        root = Path(root)
        for tid in project_needs(root):
            r = by_id.get(tid)
            if not r or r["state"] == "found":
                continue
            what = "is too old" if r["state"] == "old" else "isn't on this computer"
            can = r["install"]["can"] and not r["install"].get("blocked")
            cards.append({"kind": "tool", "project": root.name, "name": root.name, "path": str(root),
                          "tool": tid, "tool_name": r["name"],
                          "text": f"This project needs {r['name']}, which {what}. "
                                  + ("Press Install to add it." if can else
                                     r["install"].get("blocked") or r["install"]["text"]),
                          "actions": ["install"] if can else ["tools"], "at": ""})
    return cards


# -- MCP tool servers ---------------------------------------------------------------------------------
CATALOGUE_FILE = "mcp_catalogue.json"
PROJECT = "{project}"  # in a catalogue server's args, cwd or env: the project's folder, filled in when a run starts it


def catalogue() -> dict[str, Any]:
    """``mcp_catalogue.json``: the tool servers we have read, each pinned to the version that was read."""
    import json
    from importlib import resources

    try:
        return json.loads(resources.files("roundtable").joinpath(CATALOGUE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"servers": []}


def _for_os(spec: dict[str, Any], os_name: str) -> dict[str, Any]:
    """On Windows npx is a .cmd: it is started through cmd /c, as Godot's server is."""
    if os_name == "windows" and spec.get("command") == "npx":
        return {**spec, "command": "cmd", "args": ["/c", "npx", *spec.get("args", [])]}
    return dict(spec)


def catalogue_servers(os_name: str) -> list[dict[str, Any]]:
    out = []
    for x in catalogue().get("servers") or []:
        if not isinstance(x, dict) or not x.get("id") or not isinstance(x.get("spec"), dict):
            continue
        out.append({**x, "spec": _for_os(x["spec"], os_name), "catalogue": True,
                    "steps": x.get("steps") or (f"It can: {x['can']}" if x.get("can") else "")})
    return out


def with_project(servers: dict[str, dict[str, Any]], root: str | Path | None) -> dict[str, dict[str, Any]]:
    """The servers with ``{project}`` replaced by the project's folder (for ``MCPPool``). A server that needs a
    folder but has none is left off rather than started on the wrong one."""
    out: dict[str, dict[str, Any]] = {}
    folder = str(Path(root).resolve()) if root else ""

    def fill(v: Any) -> Any:
        if isinstance(v, str):
            return v.replace(PROJECT, folder)
        if isinstance(v, list):
            return [fill(x) for x in v]
        if isinstance(v, dict):
            return {k: fill(x) for k, x in v.items()}
        return v

    for name, spec in (servers or {}).items():
        if PROJECT in repr(spec):
            out[name] = fill(spec) if folder else {**spec, "enabled": False}
        else:
            out[name] = spec
    return out


def known_servers(os_name: str) -> list[dict[str, Any]]:
    """The servers offered under Add, with their exact settings: Unreal, Godot and Blender (docs/mcp.md,
    docs/godot.md, docs/unreal.md), then the catalogue's (``mcp_catalogue.json``)."""
    return _engine_servers(os_name) + [x for x in catalogue_servers(os_name)
                                      if x["id"] not in ("unreal", "godot", "blender")]


GODOT_MCP = "godot-mcp-server@0.6.1"  # pinned to the version read (npm, 27 November 2026)
BLENDER_MCP = "mcp-for-blender@2.3.3"  # pinned to the version read (PyPI, 27 November 2026)


def _engine_servers(os_name: str) -> list[dict[str, Any]]:
    godot = ({"command": "cmd", "args": ["/c", "npx", "-y", GODOT_MCP]} if os_name == "windows"
             else {"command": "npx", "args": ["-y", GODOT_MCP]})
    return [
        {"id": "unreal", "name": "Unreal MCP", "about": "Lets helpers work inside the open Unreal editor (5.8 or newer).",
         "spec": {"url": "http://127.0.0.1:8000/mcp", "timeout": 300}, "needs": ["unreal"],
         "steps": "In Unreal: Edit → Plugins, tick Unreal MCP and All Toolsets, restart the editor and keep it open. "
                  "If you changed its port, change the address here to match."},
        {"id": "godot", "name": "Godot MCP (Godlink)", "about": "Lets helpers work inside the open Godot editor.",
         "spec": {**godot, "timeout": 180}, "needs": ["node", "godot"],
         "steps": "In Godot: Asset Store, search Godlink, install Godlink MCP, then Project → Project Settings → "
                  "Plugins and tick Godot MCP. Keep the editor open."},
        {"id": "blender", "name": "MCP for Blender", "about": "Lets helpers make and change 3D models in Blender.",
         "spec": {"command": "uvx", "args": [BLENDER_MCP], "env": {"DISABLE_TELEMETRY": "true"}, "timeout": 300},
         "needs": ["uv", "blender"], "prepare": ["uvx", BLENDER_MCP, "install-addon"],
         "steps": "Press Put it in Blender once. Then in Blender: Edit → Preferences → Add-ons, tick MCP for Blender; "
                  "in the 3D view press N, open the MCP for Blender tab and press Start MCP Server. Save your work "
                  "first: it can run anything inside Blender."},
    ]


def _paths(harness_path: str | Path | None) -> Path:
    from .harness.config import find_config

    try:  # the app's own settings file when it names one, else where the command line looks
        p = Path(harness_path).expanduser() if harness_path else find_config(None)
    except FileNotFoundError:
        p = Path("harness.yaml")
    if not p.is_file():
        raise FileNotFoundError("The harness's settings aren't set up on this computer yet. Run the set-up in "
                                "Settings first.")
    return p


def merge_custom_tools(raw: dict[str, Any], custom: dict[str, Any]) -> dict[str, Any]:
    """custom.yaml's tool servers on top of harness.yaml: ``mcp_servers`` added (harness.yaml wins on a name
    clash), and ``mcp_roles: {job: [servers]}`` sets which servers each job uses. Names that no longer exist are
    dropped, so a removed server or job never stops Roundtable from starting. Safe to apply twice."""
    if not custom or not (custom.get("mcp_servers") or custom.get("mcp_roles")):
        return raw
    out = dict(raw)
    servers = {**dict(custom.get("mcp_servers") or {}), **dict(raw.get("mcp_servers") or {})}
    if servers:
        out["mcp_servers"] = servers
    picks = custom.get("mcp_roles") or {}
    if isinstance(picks, dict) and picks:
        roles = {k: dict(v or {}) for k, v in (out.get("roles") or {}).items()}
        for role, names in picks.items():
            if role in roles and isinstance(names, list):
                roles[role]["mcp"] = [str(n) for n in names if str(n) in servers]
        out["roles"] = roles
    return out


def _load(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    import yaml

    from .harness.config import load_custom

    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}, load_custom(path)


def _parsed(path: Path, raw: dict[str, Any], custom: dict[str, Any]):
    from .harness.config import merge_custom, parse_config

    return parse_config(merge_custom_tools(merge_custom(raw, custom), custom), path)


def servers_view(harness_path: str | Path | None) -> dict[str, Any]:
    """The configured servers (with who uses each) and the jobs that can be given one."""
    from .routing import job_name

    path = _paths(harness_path)
    raw, custom = _load(path)
    cfg = _parsed(path, raw, custom)
    mine = set((custom.get("mcp_servers") or {})) - set(raw.get("mcp_servers") or {})
    rows = []
    for name, spec in cfg.mcp_servers.items():
        users = [r.name for r in cfg.roles.values() if name in r.mcp]
        rows.append({"name": name, "where": spec.get("url") or " ".join([spec.get("command", "")] +
                                                                         list(spec.get("args") or [])),
                     "enabled": spec.get("enabled", True), "timeout": spec.get("timeout"),
                     "from": "app" if name in mine else "settings file", "removable": name in mine,
                     "roles": users, "jobs": [job_name(r) for r in users]})
    jobs = [{"role": r.name, "name": job_name(r.name), "servers": list(r.mcp)}
            for r in cfg.roles.values() if r.kind == "chat"]
    return {"servers": rows, "jobs": jobs}


_SAFE_NAME = re.compile(r"[A-Za-z0-9_-]{1,40}")


def _clean_spec(spec: dict[str, Any]) -> dict[str, Any]:
    from .harness.safeenv import is_secret_name

    allowed = ("command", "args", "env", "cwd", "url", "headers", "tools", "timeout", "enabled", "description")
    out = {k: v for k, v in (spec or {}).items() if k in allowed and v not in (None, "", [], {})}
    for key in ("env", "headers"):
        for k in (out.get(key) or {}):
            if is_secret_name(str(k)) or str(k).lower() == "authorization":
                raise ValueError("Keys and passwords can't go in a tool server's settings. Add the key in "
                                 "Settings → Keys, then try again.")
    if isinstance(out.get("args"), str):
        out["args"] = out["args"].split()
    return out


def add_server(harness_path: str | Path | None, name: str = "", spec: dict[str, Any] | None = None,
               known: str = "", os_name: str | None = None) -> dict[str, Any]:
    """Add a tool server (one from the short list, or your own) to custom.yaml, checked first."""
    from .harness.config import save_custom

    path = _paths(harness_path)
    raw, custom = _load(path)
    if known:
        k = next((x for x in known_servers(os_name or System.here().os) if x["id"] == known), None)
        if not k:
            raise ValueError("That isn't one of the servers on the list. Refresh the page and try again.")
        name = name or k["id"]
        spec = {**k["spec"], **(spec or {})}
    name = str(name or "").strip()
    if not _SAFE_NAME.fullmatch(name):
        raise ValueError("Give the server a short name: letters, digits, - and _ only (for example blender).")
    if name in (raw.get("mcp_servers") or {}) or name in (custom.get("mcp_servers") or {}):
        raise ValueError(f"There's already a server called {name}. Choose another name, or remove that one first.")
    spec = _clean_spec(spec or {})
    if ("command" in spec) == ("url" in spec):
        raise ValueError("Give either the program to start (for example uvx) or the address it answers at "
                         "(for example http://127.0.0.1:8000/mcp).")
    servers = dict(custom.get("mcp_servers") or {})
    servers[name] = spec
    custom["mcp_servers"] = servers
    try:
        _parsed(path, raw, custom)
    except ValueError as e:
        raise ValueError(f"Nothing was added: {e}.") from None
    save_custom(path, custom)
    return {"name": name, **spec}


def remove_server(harness_path: str | Path | None, name: str) -> dict[str, Any]:
    from .harness.config import save_custom

    path = _paths(harness_path)
    raw, custom = _load(path)
    if name in (raw.get("mcp_servers") or {}):
        raise ValueError(f"{name} is in the settings file (harness.yaml), so it can't be removed here.")
    servers = dict(custom.get("mcp_servers") or {})
    if name not in servers:
        raise ValueError("That server has already gone. Refresh the page.")
    del servers[name]
    custom["mcp_servers"] = servers
    picks = {r: [s for s in v if s != name] for r, v in (custom.get("mcp_roles") or {}).items()}
    if picks:
        custom["mcp_roles"] = picks
    _parsed(path, raw, custom)
    save_custom(path, custom)
    return {"removed": name}


def give_server(harness_path: str | Path | None, name: str, roles: list[str]) -> dict[str, Any]:
    """Which jobs use this server: exactly these (the others stop using it)."""
    from .harness.config import save_custom
    from .routing import job_name

    path = _paths(harness_path)
    raw, custom = _load(path)
    cfg = _parsed(path, raw, custom)
    if name not in cfg.mcp_servers:
        raise ValueError("That server isn't there any more. Refresh the page.")
    roles = [str(r) for r in roles or []]
    for r in roles:
        if r not in cfg.roles:
            raise ValueError(f"There's no {job_name(r)} job. Refresh the page and try again.")
        if cfg.roles[r].kind != "chat":
            raise ValueError(f"{job_name(r)} makes pictures, so it can't use a tool server.")
    picks = dict(custom.get("mcp_roles") or {})
    for r, spec in cfg.roles.items():
        current = list(spec.mcp)
        want = r in roles
        if (name in current) == want:
            continue
        picks[r] = [s for s in current if s != name] + ([name] if want else [])
    custom["mcp_roles"] = picks
    _parsed(path, raw, custom)
    save_custom(path, custom)
    return {"name": name, "roles": roles, "jobs": [job_name(r) for r in roles]}


def test_server(harness_path: str | Path | None, name: str,
                check: Callable[[dict[str, dict[str, Any]]], list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    """Start (or reach) one server and list its tools: {ok, words, tools, error}."""
    from .harness.mcp_tools import check_servers

    path = _paths(harness_path)
    raw, custom = _load(path)
    cfg = _parsed(path, raw, custom)
    spec = cfg.mcp_servers.get(name)
    if not spec:
        raise ValueError("That server isn't there any more. Refresh the page.")
    import tempfile

    with tempfile.TemporaryDirectory(prefix="mcp-test-") as tmp:  # {project}: an empty folder for the test
        filled = with_project({name: {**spec, "enabled": True}}, tmp)
        row = (check or check_servers)(filled)[0]
    tools = [t.split("__", 2)[-1] for t in row.get("tools") or []]
    if row.get("ok"):
        words = f"It answers: {len(tools)} tool{'s' if len(tools) != 1 else ''}."
    else:
        words = row.get("error") or "It didn't answer. Open the program it belongs to, then try again."
    return {"name": name, "ok": bool(row.get("ok")), "words": words, "tools": tools, "error": row.get("error") or ""}


def prepare_server(known: str, line: Line, s: System | None = None,
                   stream: Callable[[list[str], float, Line], int | None] = _stream) -> dict[str, Any]:
    """The one-off step a known server needs on this computer (MCP for Blender: put its add-on into Blender)."""
    s = s or System.here()
    k = next((x for x in known_servers(s.os) if x["id"] == known), None)
    if not k or not k.get("prepare"):
        raise ValueError("That server needs nothing put in place first.")
    program = s.which(k["prepare"][0])
    if not program:
        raise ValueError(f"{k['prepare'][0]} isn't found: install {BY_ID['uv'].name} first, then try again.")
    line("Running: " + " ".join(k["prepare"]))
    code = stream([str(program), *k["prepare"][1:]], 600.0, line)
    words = ("Done. Now open Blender and turn it on (the steps are on the page)." if code == 0 else
             f"It didn't work (code {code}). The log above says why; press it again to retry.")
    line(words)
    return {"ok": code == 0, "code": code, "words": words}


# -- engines that install themselves (Claude Code, Codex) -------------------------------------------------
CHECKED_BY = {"npm": "npm checks the download against the registry's integrity hash before it installs it.",
              "winget": "winget checks the installer's hash against the one Microsoft's list has before it runs it."}


def engine_offer(engine_id: str, os_name: str | None = None) -> dict[str, Any]:
    """The "Install it and carry on" card for a coding helper that isn't found: {tool, name, can, auto, checked,
    words}. ``auto`` only when the installer checks the download (npm's integrity check or winget's hash);
    otherwise the card says so and nothing installs by itself."""
    from .providers.cli_engine import ALIASES, ENGINES

    eng = ENGINES.get(ALIASES.get(engine_id, engine_id))
    if not eng:
        raise ValueError("The harness doesn't know that coding helper.")
    tool = BY_ID[eng.tool]
    plan = install_plan(tool, os_name or System.here().os)
    checked = CHECKED_BY.get(plan["via"], "")
    if plan["can"] and checked:
        words = f"{eng.name} isn't on this computer. Install it and carry on? {checked}"
    elif plan["can"]:
        words = (f"{eng.name} isn't on this computer. Its installer ({plan['via']}) doesn't check the download "
                 "for us, so it won't install by itself: install it from the Tools page.")
    else:
        words = f"{eng.name} isn't on this computer and can't be installed from the app here. {plan['text']}".strip()
    return {"engine": eng.id, "tool": tool.id, "name": eng.name, "can": bool(plan["can"]),
            "auto": bool(plan["can"] and checked), "checked": checked, "via": plan["via"], "needs": plan["needs"],
            "shown": plan["shown"], "words": words}


def install_and_carry_on(engine_id: str, line: Line, carry_on: Callable[[], Any] | None = None,
                         s: System | None = None, **kw: Any) -> dict[str, Any]:
    """The card's button: install the helper (only with a checked download), then carry on with the task."""
    s = s or System.here()
    offer = engine_offer(engine_id, s.os)
    if not offer["auto"]:
        raise ValueError(offer["words"])
    line(offer["checked"])
    res = run_install(offer["tool"], line, s=s, **kw)
    if res["ok"] and carry_on:
        line(f"Carrying on with the task now that {offer['name']} is here.")
        carry_on()
        res["carried_on"] = True
    else:
        res["carried_on"] = False
    return res
