"""What runs on the owner's PC to bring a store asset into a project, once the owner has it.

The owner's answers (28 November 2026): no agent ever presses Fab's "Add to Project" (or Buy, or "Add to library");
the app opens the right screen and the owner presses the one button. A Freesound sound is one tap too. The harness
never signs in anywhere. What this module does, all of it on the PC (the desktop app, or an agent there through
Remote Control):

* **Unreal** – :func:`open_for_owner` finds the project's ``.uproject`` and the editor (``prereq``'s finder), opens
  the project in the editor if it isn't open, and opens the asset's Fab page in the owner's browser (the editor's
  own Fab window, Window → Fab, shows the same "Add to Project" for an owned asset). It returns the card: "Press
  Add to Project; I've opened it for you", with a snapshot of ``Content/`` taken *before*. Then
  :func:`wait_for_arrival` watches ``Content/`` until new folders appear and stop growing, :func:`check_in_editor`
  asks Unreal MCP whether they load (best effort), and :func:`record_unreal` writes the ledger entry (Unreal content
  paths, file sizes and hashes, the Fab licence: never in a public repository, never sent to a model).
* **Everything else** (a Fab download for another engine, OpenGameArt, itch.io, Mixamo, Kenney, Freesound…) –
  :func:`find_download` picks the file the owner just saved in Downloads (finished, newest, its name like the
  asset's), and :func:`take_in_download` hands it to ``finder.take_in_owner_file`` (safe unzip, ledger).
* **The owner's Fab library** – :func:`library_from_vault` lists what the Epic launcher already downloaded (its
  "vault cache", a fallback whose layout Epic doesn't document: verify on the PC), and :func:`save_library` writes it
  where ``sources/fab.py`` reads it, so the finder offers what the owner already has first.

Nothing here reaches fab.com or any store; it reads the owner's own disk and starts the owner's own programs.
Every program and browser call is injected (``launch``, ``open_url``, ``mcp``), so the tests run none.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from . import finder, ledger, licences
from .fetch import sha256_of
from .ledger import Entry
from .model import Candidate, Need, SourceError, safe_id, tidy
from .sources import fab as fabsrc
from .sources.base import words_of

Launch = Callable[[list[str]], Any]            # starts a program (no shell); returns anything
OpenUrl = Callable[[str], Any]                 # opens an address in the owner's browser
McpCall = Callable[[str, dict[str, Any]], str]  # Unreal MCP: (tool, args) -> text

PARTIAL = (".crdownload", ".part", ".partial", ".download", ".tmp", ".opdownload")
HASH_LIMIT = 64 * 1024 * 1024                  # files bigger than this are recorded by size only (packs are big)
HASH_BUDGET = 2 * 1024 * 1024 * 1024           # at most this much hashed per asset
FAB_WINDOW_WORDS = ("In Unreal: Window → Fab (or the Fab button in the Content Drawer), then My Library, "
                    "then Add to Project")
ADD_CARD = "Press Add to Project; I've opened it for you"


# -- finding the project and the editor -----------------------------------------------------------------------
def find_unreal_project(folder: Path | str) -> Path | None:
    """The ``.uproject`` in ``folder`` or one level down (the first by name), or None."""
    folder = Path(folder)
    for pattern in ("*.uproject", "*/*.uproject"):
        try:
            found = sorted(p for p in folder.glob(pattern) if p.is_file())
        except OSError:
            found = []
        if found:
            return found[0]
    return None


def unreal_editor(system: Any = None) -> dict[str, Any] | None:
    """The newest Unreal editor on this PC (``prereq``'s finder): ``{where, version, also}``, or None."""
    from .. import prereq

    try:
        found = prereq.find("unreal", system)
    except Exception:
        return None
    return found if isinstance(found, dict) and found.get("where") else None


def _launch(argv: list[str]) -> Any:  # pragma: no cover - the owner's PC only
    kw: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(argv, **kw)


def _open_url(url: str) -> Any:  # pragma: no cover - the owner's PC only
    import webbrowser

    return webbrowser.open(url)


# -- Content/ before and after ----------------------------------------------------------------------------
def content_snapshot(project_dir: Path | str) -> dict[str, int]:
    """Every file under the project's ``Content/``: relative path -> size."""
    base = Path(project_dir) / "Content"
    out: dict[str, int] = {}
    if not base.is_dir():
        return out
    for dirpath, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if not Path(dirpath, d).is_symlink()]
        for f in files:
            p = Path(dirpath, f)
            try:
                if not p.is_symlink():
                    out[p.relative_to(project_dir).as_posix()] = p.stat().st_size
            except OSError:
                continue
    return out


def arrived(project_dir: Path | str, before: dict[str, int]) -> list[str]:
    """The ``Content/<folder>`` paths holding files that weren't there before (a pack lands in its own folder)."""
    now = content_snapshot(project_dir)
    tops: set[str] = set()
    for rel in now:
        if rel not in before:
            parts = rel.split("/")
            tops.add("/".join(parts[:2]) if len(parts) > 2 else rel)
    return sorted(tops)


def wait_for_arrival(project_dir: Path | str, before: dict[str, int], *, timeout: float = 1800, poll: float = 5,
                     settle: int = 2, sleep: Callable[[float], None] = time.sleep,
                     clock: Callable[[], float] = time.monotonic) -> list[str]:
    """Watch ``Content/`` until new folders appear and stop changing for ``settle`` looks in a row. [] on timeout."""
    end = clock() + timeout
    last: dict[str, int] | None = None
    steady = 0
    while clock() < end:
        now = {k: v for k, v in content_snapshot(project_dir).items() if k not in before}
        if now and now == last:
            steady += 1
            if steady >= settle:
                return arrived(project_dir, before)
        else:
            steady = 0
        last = now
        sleep(poll)
    return []


# -- the one-tap card ----------------------------------------------------------------------------------------
@dataclass
class Opened:
    card: str                                   # what the owner reads
    steps: list[str] = field(default_factory=list)   # what was opened, in plain words (for "More")
    project_dir: str = ""
    before: dict[str, int] = field(default_factory=dict)
    url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"card": self.card, "steps": list(self.steps), "project_dir": self.project_dir, "url": self.url,
                "files_before": len(self.before)}


def open_for_owner(cand: Candidate, project_dir: Path | str | None = None, *, system: Any = None,
                   editor_running: bool = False, launch: Launch | None = None,
                   open_url: OpenUrl | None = None) -> Opened:
    """Open what the owner needs to press "Add to Project" (or download) themselves. Never presses anything.

    Unreal project: the editor with the project (unless already open), and the asset's Fab page. Otherwise: just
    the asset's page. Returns the card and the snapshot of ``Content/`` to compare against later."""
    from .sources import by_id

    src = by_id(cand.source)
    url = src.open_url(cand) if src is not None else cand.url
    if not str(url).startswith("https://"):
        raise SourceError("that asset has no page to open; search again")
    launch, open_url = launch or _launch, open_url or _open_url
    steps: list[str] = []
    uproject = find_unreal_project(project_dir) if project_dir else None
    if uproject is not None:
        before = content_snapshot(uproject.parent)
        if not editor_running:
            ed = unreal_editor(system)
            if ed is None:
                raise SourceError("Unreal Engine isn't installed on this PC; install it from Settings → Tools, "
                                  "then tap Already have it again")
            launch([str(ed["where"]), str(uproject)])
            steps.append(f"Opened {uproject.name} in Unreal {ed.get('version') or ''}".rstrip())
        open_url(url)
        steps.append(f"Opened its page on {getattr(src, 'name', cand.source)}")
        steps.append(FAB_WINDOW_WORDS)
        return Opened(card=ADD_CARD, steps=steps, project_dir=str(uproject.parent), before=before, url=url)
    open_url(url)
    name = getattr(src, "name", cand.source)
    steps.append(f"Opened its page on {name}")
    return Opened(card=f"Download it on {name}; I've opened the page for you. Then tap Already have it",
                  steps=steps, url=url)


# -- checking in the editor and recording ----------------------------------------------------------------------
def check_in_editor(mcp: McpCall | None, paths: Iterable[str], tool: str = "list_assets") -> tuple[bool | None, list[str]]:
    """Ask Unreal MCP to list each arrived folder (``/Game/<folder>``). (True, lines) when every folder answered
    with assets, (False, lines) when one came back empty, (None, [why]) when the editor couldn't be asked.
    The tool's name in Unreal's MCP toolsets is to be verified on the PC (``tool``)."""
    if mcp is None:
        return None, ["Unreal isn't answering, so the files were checked on disk only"]
    lines: list[str] = []
    ok = True
    for p in paths:
        game = "/Game/" + p.split("/", 1)[-1] if p.startswith("Content/") else p
        try:
            text = str(mcp(tool, {"path": game, "recursive": True}) or "")
        except Exception as e:
            return None, [f"Unreal couldn't be asked ({type(e).__name__}); the files were checked on disk only"]
        n = len([x for x in text.splitlines() if x.strip().startswith("/Game/")])
        lines.append(f"{game}: {n} asset{'s' if n != 1 else ''} in the editor")
        ok = ok and n > 0
    return ok, lines


def _files(root: Path, rels: Iterable[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    budget = HASH_BUDGET
    for top in rels:
        base = root / top
        items = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file() and not p.is_symlink())
        for p in items:
            size = p.stat().st_size
            digest = ""
            if size <= HASH_LIMIT and size <= budget:
                digest = sha256_of(p)
                budget -= size
            out.append({"path": p.relative_to(root).as_posix(), "size": size, "sha256": digest})
    return out


def record_unreal(root: Path | str, project_dir: Path | str, cand: Candidate, need: Need, paths: list[str], *,
                  approved: bool = False, licence: str = "") -> Entry:
    """The ledger entry for what arrived in the Unreal project's ``Content/`` (paths as :func:`arrived` gave them).
    The licence is checked as for any asset: refused -> SourceError, "ask" without ``approved`` -> NeedsOwner."""
    if not paths:
        raise SourceError(f"nothing new arrived in the project for “{cand.title}” yet; press Add to Project in "
                          "Unreal, then tap Already have it again")
    lic = licences.find(licence or cand.licence or "fab-standard")
    if lic.id == "unknown" and cand.source == "fab":
        lic = licences.find("fab-standard")
    v, why = licences.judge(lic.id, for_sale=need.for_sale, public_repo=need.public_repo,
                            code=cand.what in ("add-on", "tool"))
    if v == "refuse":
        raise SourceError(f"“{cand.title}” wasn't used: {why}")
    if v == "ask" and not approved:
        raise finder.NeedsOwner(f"“{cand.title}”: {why}")
    root, project_dir = Path(root).resolve(), Path(project_dir).resolve()
    if project_dir != root and root not in project_dir.parents:
        raise SourceError("the Unreal project isn't inside this project's folder; open the right project")
    prefix = project_dir.relative_to(root).as_posix()
    rels = [f"{prefix}/{p}" if prefix != "." else p for p in paths]
    files = _files(root, rels)
    entry = Entry(id=cand.key, name=cand.title, source=cand.source, url=cand.url, author=cand.author,
                  licence=lic.id, version=str(cand.extra.get("version") or ""),
                  engine_versions=cand.engine_versions, price_paid="owner's" if cand.price else "",
                  got_by="owner on Fab" if cand.source == "fab" else "owner on PC", at=ledger._now(), folder="",
                  files=files, content_paths=rels, public_repo_ok=lic.public_repo,
                  model_input_ok=lic.model_input and not cand.extra.get("no_ai"), what=cand.what)
    return ledger.add(root, entry)


# -- Downloads ----------------------------------------------------------------------------------------------
def downloads_folder(system: Any = None) -> Path:
    """The owner's Downloads folder (Windows: the profile's Downloads; elsewhere ~/Downloads)."""
    env = getattr(system, "env", None) or os.environ
    home = Path(getattr(system, "home", None) or Path.home())
    profile = env.get("USERPROFILE")
    if getattr(system, "os", os.name) in ("windows", "nt") and profile:
        return Path(profile) / "Downloads"
    return home / "Downloads"


def _name_score(cand: Candidate, name: str) -> int:
    hay = set(words_of(re.sub(r"[_.-]+", " ", name)))
    hay |= {w.rstrip("s") for w in hay}
    want = set(words_of(cand.title)) | ({cand.id.lower()} if cand.id else set())
    return sum(1 for w in want if w in hay or w.rstrip("s") in hay) + (2 if cand.id and cand.id.lower() in name.lower() else 0)


def find_download(folder: Path | str, cand: Candidate, since: float, *, any_name: bool = False) -> Path | None:
    """The file the owner saved for ``cand`` after ``since`` (a time stamp): finished downloads only, the best name
    match first, then the newest. With ``any_name`` the newest finished file will do (the owner picked it)."""
    folder = Path(folder)
    try:
        items = [p for p in folder.iterdir() if p.is_file() and not p.is_symlink()]
    except OSError:
        return None
    rows = []
    for p in items:
        if p.name.lower().endswith(PARTIAL) or p.name.startswith((".", "~$")):
            continue
        try:
            mtime = p.stat().st_mtime
        except OSError:
            continue
        if mtime < since:
            continue
        score = _name_score(cand, p.name)
        if score or any_name:
            rows.append((score, mtime, p))
    if not rows:
        return None
    rows.sort(key=lambda x: (-x[0], -x[1], x[2].name))
    return rows[0][2]


def take_in_download(root: Path | str, cand: Candidate, need: Need, folder: Path | str, since: float, *,
                     licence: str = "", approved: bool = False, any_name: bool = False) -> Entry:
    """The owner's download for ``cand`` into the project (``finder.take_in_owner_file``)."""
    p = find_download(folder, cand, since, any_name=any_name)
    if p is None:
        raise SourceError(f"I couldn't find “{cand.title}” in your Downloads yet; save it there, then tap Already "
                          "have it again")
    got_by = "owner on Fab" if cand.source == "fab" else "owner download"
    if cand.source in ("blenderkit",):
        got_by = "owner's add-on"
    lic = licence or (cand.licence if cand.licence != "unknown" or cand.source != "fab" else "fab-standard")
    return finder.take_in_owner_file(root, cand, need, p, got_by=got_by, licence=lic, approved=approved)


# -- the owner's Fab library from the launcher's own folder (fallback) --------------------------------------------
def vault_cache_dirs(system: Any = None) -> list[Path]:
    """Where the Epic launcher keeps downloaded Fab and Marketplace packs (default places; verify on the PC)."""
    env = getattr(system, "env", None) or os.environ
    osname = getattr(system, "os", "windows" if os.name == "nt" else "linux")
    out: list[Path] = []
    if osname == "windows":
        pd = env.get("ProgramData") or "C:/ProgramData"
        out.append(Path(pd) / "Epic" / "EpicGamesLauncher" / "VaultCache")
        local = env.get("LOCALAPPDATA")
        if local:
            out.append(Path(local) / "EpicGamesLauncher" / "VaultCache")
    elif osname == "mac":
        home = Path(getattr(system, "home", None) or Path.home())
        out.append(home / "Library" / "Application Support" / "Epic" / "EpicGamesLauncher" / "VaultCache")
    return out


def library_from_vault(dirs: Iterable[Path | str]) -> list[dict[str, Any]]:
    """One row per pack folder: ``{id, title, folder, what}``. A pack's own ``manifest`` JSON, when it names a
    title, gives the title; else the folder name in words. Outside text: tidied, never obeyed."""
    rows: dict[str, dict[str, Any]] = {}
    for d in dirs:
        d = Path(d)
        try:
            packs = sorted(p for p in d.iterdir() if p.is_dir() and not p.is_symlink())
        except OSError:
            continue
        for p in packs:
            title = ""
            for m in sorted(p.glob("*.json"))[:3] + sorted(p.glob("manifest*"))[:2]:
                try:
                    data = json.loads(m.read_text(encoding="utf-8", errors="replace")[:200_000])
                except (OSError, ValueError):
                    continue
                if isinstance(data, dict):
                    title = tidy(data.get("Title") or data.get("title") or data.get("AppNameString")
                                 or data.get("DisplayName") or "", 120)
                if title:
                    break
            if not title:
                title = tidy(re.sub(r"(?<=[a-z])(?=[A-Z])|[_-]+", " ", re.sub(r"V\d+$", "", p.name)), 120)
            rows.setdefault(safe_id(p.name), {"id": safe_id(p.name), "title": title, "folder": str(p),
                                              "what": "kit", "licence": "fab-standard"})
    return list(rows.values())


def save_library(items: Iterable[dict[str, Any]], path: Path | str | None = None) -> Path:
    """Write the owner's library where ``sources/fab.py`` reads it."""
    p = Path(path or fabsrc.LIBRARY_FILE)
    p.parent.mkdir(parents=True, exist_ok=True)
    rows = [{k: v for k, v in dict(r).items() if k in ("id", "title", "folder", "what", "licence", "listing_id",
                                                     "engine_versions", "author", "tags")} for r in items]
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps({"version": 1, "items": rows}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)
    return p


# -- "Already have it" (harness/assetstage.py's tap) ---------------------------------------------------------------
WAIT_PC = ("I'll add it on your PC: keep the file you saved in your Downloads folder. If your PC isn't on, it "
           "waits for it.")
LOOK_BACK = 24 * 3600  # without an Open tap to go by, a download from the last day will do


def _on_pc(env: dict | None = None) -> bool:
    from ..providers.voicestudio import place

    return place(env) == "pc"


def _added_words(entry: Entry, where: str) -> str:
    n = len(entry.files)
    return f"Added: {entry.name}, {n} file{'s' if n != 1 else ''} {where}. The builders are told."


def after_have_it(root: Path | str, cand: Candidate, need: Need, *, since: float | None = None,
                  on_done: Callable[[dict[str, Any]], Any] | None = None, mcp: McpCall | None = None,
                  system: Any = None, launch: Launch | None = None, open_url: OpenUrl | None = None,
                  editor_running: bool = False, background: bool = True, env: dict | None = None,
                  timeout: float = 1800, poll: float = 5) -> dict[str, Any]:
    """The owner tapped **Already have it**: ``{"state": "added" | "waiting_pc", "text", "entry"?, "steps"?}``.

    * Not on the PC (the phone, a cloud session): it waits for the PC.
    * A Fab asset and the project holds an Unreal project: Unreal and the asset's page are opened
      (:func:`open_for_owner`) and the owner presses **Add to Project** – never an agent. A job then watches
      ``Content/`` (:func:`wait_for_arrival`), asks Unreal MCP (:func:`check_in_editor`) and records it
      (:func:`record_unreal`); ``on_done`` gets the same shape when it ends.
    * Anything else: the owner's file from Downloads (:func:`take_in_download`), saved after ``since`` (the Open
      tap) or in the last day."""
    root = Path(root)
    if not _on_pc(env):
        return {"state": "waiting_pc", "text": WAIT_PC}
    uproject = find_unreal_project(root) if cand.source == "fab" else None
    if uproject is not None:
        try:
            o = open_for_owner(cand, root, system=system, editor_running=editor_running, launch=launch,
                               open_url=open_url)
        except SourceError as e:
            return {"state": "waiting_pc", "text": str(e)}

        def watch() -> dict[str, Any]:
            paths = wait_for_arrival(o.project_dir, o.before, timeout=timeout, poll=poll)
            if not paths:
                got: dict[str, Any] = {"state": "waiting_pc", "text": f"Nothing new arrived for “{cand.title}” yet. "
                                       "Press Add to Project in Unreal, then tap Already have it again."}
            else:
                ok, lines = check_in_editor(mcp, paths)
                try:
                    e = record_unreal(root, o.project_dir, cand, need, paths, approved=True)
                    got = {"state": "added", "entry": e.id, "text": _added_words(e, "in your Unreal project")
                           + ("" if ok is not False else " Unreal didn't list all of it yet: open it there to check."),
                           "steps": lines}
                except (SourceError, finder.NeedsOwner) as e:
                    got = {"state": "waiting_pc", "text": str(e)}
            if on_done is not None:
                try:
                    on_done(got)
                except Exception:  # noqa: BLE001 - the record is written; the card catches up on the next look
                    pass
            return got

        if background:
            import threading

            threading.Thread(target=watch, daemon=True, name=f"asset-{cand.id}").start()
        else:
            watch()
        return {"state": "waiting_pc", "text": o.card, "steps": list(o.steps)}
    start = since if since is not None else time.time() - LOOK_BACK
    try:
        e = take_in_download(root, cand, need, downloads_folder(system), start, approved=True)
    except (SourceError, finder.NeedsOwner) as e:
        return {"state": "waiting_pc", "text": str(e)}
    return {"state": "added", "entry": e.id, "text": _added_words(e, "from your Downloads")}
