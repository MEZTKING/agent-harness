"""The record of every borrowed asset: ``assets/ASSETS.json`` (for the harness) and ``assets/CREDITS.md`` (for
people, written from it, never by hand).

One entry per asset::

    {"id": "polyhaven/oak_tree", "name": "Oak Tree", "source": "polyhaven", "url": "https://…",
     "author": "Ann Example", "licence": "cc0", "licence_text_file": "", "version": "",
     "engine_versions": "", "price_paid": "", "got_by": "fetched", "at": "2026-11-28T10:00:00Z",
     "folder": "assets/third_party/polyhaven/oak_tree",
     "files": [{"path": "assets/third_party/polyhaven/oak_tree/oak.gltf", "size": 1234, "sha256": "…"}],
     "content_paths": [], "in_git": "no", "public_repo_ok": true, "model_input_ok": true,
     "credit_line": "", "what": "model"}

``got_by``: "fetched" (an agent downloaded it), "owner on Fab", "owner download" (taken from Downloads), …
``price_paid``: "" for free, else "owner's" (the harness never knows or keeps what was paid).
``content_paths``: for Unreal, the ``Content/`` folders the asset arrived in (helper 3's ``onpc``).
``in_git``: "no", "yes" or "lfs" (``gitrules``).

:func:`may_send_to_model` and :func:`store_only_folders` are what the tools that attach files and the router
ask before a file goes to a model or a cloud builder.
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Mapping

from . import licences
from .model import Fetched, FetchedFile

ASSETS_FILE = Path("assets") / "ASSETS.json"
CREDITS_FILE = Path("assets") / "CREDITS.md"
SOUND_CREDITS = Path("assets") / "sounds" / "CREDITS.md"  # the sound job's own (harness/soundstage.py)
GOT_BY = ("fetched", "owner on Fab", "owner download", "owner's add-on", "owner on PC")
IN_GIT = ("no", "yes", "lfs")
VERSION = 1
_LOCK = threading.Lock()

SOURCE_NAMES = {"polyhaven": "Poly Haven", "ambientcg": "ambientCG", "kenney": "Kenney",
                "googlefonts": "Google Fonts", "godotlib": "the Godot Asset Library", "fab": "Fab",
                "sketchfab": "Sketchfab", "freesound": "Freesound", "mixamo": "Mixamo", "itch": "itch.io",
                "opengameart": "OpenGameArt", "blenderkit": "BlenderKit", "quaternius": "Quaternius",
                "polypizza": "Poly Pizza", "blenderext": "Blender Extensions"}


@dataclass
class Entry:
    id: str
    name: str
    source: str
    url: str = ""
    author: str = ""
    licence: str = "unknown"
    licence_text_file: str = ""
    version: str = ""
    engine_versions: str = ""
    price_paid: str = ""
    got_by: str = "fetched"
    at: str = ""
    folder: str = ""
    files: list[dict[str, Any]] = field(default_factory=list)
    content_paths: list[str] = field(default_factory=list)
    in_git: str = "no"
    public_repo_ok: bool = True
    model_input_ok: bool = True
    credit_line: str = ""
    what: str = "other"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Entry":
        names = {f.name for f in fields(cls)}
        e = cls(**{k: v for k, v in dict(d or {}).items() if k in names})
        e.files = [dict(f) for f in (e.files or []) if isinstance(f, Mapping) and f.get("path")]
        e.content_paths = [str(p) for p in (e.content_paths or [])]
        return e

    @property
    def lic(self) -> licences.Licence:
        return licences.find(self.licence)

    @property
    def needs_credit(self) -> bool:
        return self.lic.credit

    def credit(self) -> str:
        return self.credit_line or licences.credit_line(self.licence, self.name, self.author, self.url,
                                                         SOURCE_NAMES.get(self.source, self.source))


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def from_fetched(f: Fetched, got_by: str = "fetched", price_paid: str = "") -> Entry:
    c = f.candidate
    lic = licences.find(f.licence)
    return Entry(id=c.key, name=c.title, source=c.source, url=c.url, author=f.author or c.author,
                 licence=lic.id, licence_text_file=f.licence_file, version=f.version,
                 engine_versions=c.engine_versions, price_paid=price_paid or ("owner's" if c.price else ""),
                 got_by=got_by, at=_now(), folder=f.folder,
                 files=[asdict(x) for x in f.files], public_repo_ok=lic.public_repo, model_input_ok=lic.model_input,
                 credit_line=f.credit_line, what=c.what)


# -- reading and writing ---------------------------------------------------------------------------------
def read(root: Path | str) -> list[Entry]:
    """The project's entries; [] when there is no record yet (or it can't be read)."""
    try:
        raw = json.loads((Path(root) / ASSETS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = raw.get("assets") if isinstance(raw, dict) else raw
    return [Entry.from_dict(r) for r in rows or [] if isinstance(r, Mapping) and r.get("id")]


def write(root: Path | str, entries: Iterable[Entry]) -> None:
    """ASSETS.json and CREDITS.md together, each written whole (a reader never sees half a file)."""
    root = Path(root)
    rows = sorted((e.to_dict() for e in entries), key=lambda d: d["id"])
    path = root / ASSETS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    _atomic(path, json.dumps({"version": VERSION, "assets": rows}, indent=2, ensure_ascii=False) + "\n")
    _atomic(root / CREDITS_FILE, credits_text([Entry.from_dict(r) for r in rows], root))


def _atomic(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)


def add(root: Path | str, entry: Entry) -> Entry:
    """Add or replace (same id) one entry; returns it."""
    with _LOCK:
        rows = [e for e in read(root) if e.id != entry.id]
        rows.append(entry)
        write(root, rows)
    return entry


def update(root: Path | str, asset_id: str, **changes: Any) -> Entry | None:
    with _LOCK:
        rows = read(root)
        hit = next((e for e in rows if e.id == asset_id), None)
        if hit is None:
            return None
        names = {f.name for f in fields(Entry)}
        for k, v in changes.items():
            if k in names and k != "id":
                setattr(hit, k, v)
        write(root, rows)
        return hit


def remove(root: Path | str, asset_id: str) -> bool:
    with _LOCK:
        rows = read(root)
        kept = [e for e in rows if e.id != asset_id]
        if len(kept) == len(rows):
            return False
        write(root, kept)
        return True


def get(root: Path | str, asset_id: str) -> Entry | None:
    return next((e for e in read(root) if e.id == asset_id), None)


# -- the credits, for people ----------------------------------------------------------------------------
def credits_text(entries: Iterable[Entry], root: Path | str | None = None) -> str:
    rows = sorted(entries, key=lambda e: e.name.lower())
    must = [e for e in rows if e.needs_credit]
    rest = [e for e in rows if not e.needs_credit]
    out = ["# Credits", "", "Ready-made assets this project uses. Written by Darkness Harness from ASSETS.json: "
           "change that, not this.", ""]
    if not rows:
        out += ["No ready-made assets yet.", ""]
    if must:
        out += ["## Please credit", "", "These ask to be credited (in the game's credits too):", ""]
        out += [f"- {e.credit()}" for e in must] + [""]
    if rest:
        out += ["## Also used (no credit needed)", ""]
        for e in rest:
            note = e.lic.plain
            out.append(f"- {e.credit()}. {note}.")
        out.append("")
    if root is not None and (Path(root) / SOUND_CREDITS).exists():
        out += ["## Sounds", "", "The sounds made for this project are listed in [sounds/CREDITS.md](sounds/CREDITS.md).",
                ""]
    return "\n".join(out)


def credits_needed(root: Path | str) -> list[str]:
    """The credit lines the game's own credits screen must show."""
    return [e.credit() for e in read(root) if e.needs_credit]


# -- what may go where -------------------------------------------------------------------------------------
def _norm(rel: str | Path) -> str:
    s = str(rel or "").replace("\\", "/")
    if not s:
        return ""
    s = PurePosixPath(s).as_posix()
    while s.startswith("./"):
        s = s[2:]
    return s.lstrip("/")


def owner_of(root: Path | str, rel: str | Path, entries: list[Entry] | None = None) -> Entry | None:
    """The entry a project file belongs to (by its folder, its files or its Unreal content paths), or None."""
    p = _norm(rel)
    for e in entries if entries is not None else read(root):
        homes = [h for h in [_norm(e.folder), *(_norm(c) for c in e.content_paths)] if h]
        if any(p == h or p.startswith(h + "/") for h in homes) or any(_norm(f["path"]) == p for f in e.files):
            return e
    return None


def may_send_to_model(root: Path | str, rel: str | Path) -> tuple[bool, str]:
    """(allowed, a plain reason when not). Files of an asset whose licence forbids AI input never go to a model."""
    e = owner_of(root, rel)
    if e is None or e.model_input_ok:
        return True, ""
    return False, (f"{Path(str(rel)).name} belongs to “{e.name}”, whose licence doesn't allow sending it "
                   "to an AI model; work from its name and file list instead")


def store_only_folders(root: Path | str) -> list[str]:
    """Folders (and Unreal content paths) of assets that must never leave the owner's PC or a private repository:
    never sent to a cloud builder, never in a public repository."""
    out: list[str] = []
    for e in read(root):
        if not e.public_repo_ok:
            out += [p for p in [e.folder, *e.content_paths] if p]
    return sorted(set(out))


def brief_lines(root: Path | str) -> list[str]:
    """Plain lines for a builder's brief: what each asset is, where its files are, what may not be done."""
    lines = []
    for e in sorted(read(root), key=lambda x: x.name.lower()):
        n = len(e.files)
        size = sum(int(f.get("size") or 0) for f in e.files)
        where = e.folder or ", ".join(e.content_paths) or "(not on disk yet)"
        rules = []
        if not e.model_input_ok:
            rules.append("never send its files to a model")
        if not e.public_repo_ok:
            rules.append("never copy its files anywhere else")
        if e.needs_credit:
            rules.append("credit it in the game's credits")
        rule = ("; " + "; ".join(rules)) if rules else ""
        lines.append(f"- {e.name} ({e.what}, {e.lic.name}): {n} file{'s' if n != 1 else ''}, "
                     f"{size / 1_048_576:.1f} MB, in {where}{rule}")
    return lines


def files_of(entry: Entry) -> list[FetchedFile]:
    return [FetchedFile(str(f["path"]), int(f.get("size") or 0), str(f.get("sha256") or "")) for f in entry.files]
