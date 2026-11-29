"""Moving a project from one computer to another (1.7.6), through the owner's private hub repository.

A project built on one machine (a cloud session, say) keeps its folder there; once that machine stops, nothing
can carry it on. Here the giving machine packs the project's whole state into one bundle and publishes it in the
hub, and the taking PC unpacks it into its own projects folder and claims it:

    bundles/<hub name>/manifest.json         the newest bundles (at most KEEP): {id, made_at, machine, machine_name,
                                             size, sha256, parts: [{name, size, sha256}], content, folder,
                                             hub_name, key}, newest first
    bundles/<hub name>/<id>.part-000 ...     the bundle in parts of at most PART_BYTES (GitHub refuses files over
                                             100 MB, and Git LFS isn't used)
    bundles/<hub name>/taken.json            who took it and when (the giving machine reads it and stops)

The bundle (a .tar.gz, ``FORMAT`` 1):

    about.json        {format, folder, hub_name, key, root, origin, head, deleted, made_at, machine, machine_name}
    repo.bundle       the project's git repository, every branch (``git bundle create --all``)
    work/<path>       files git doesn't have yet: changed and new ones, never what .gitignore leaves out
    harness/<path>    .harness/ – the plan, tasks, journal, the gate's allowed list, the look, the spend records –
                      without caches, worktrees, node_modules or build output

Safety: nothing is packed when a key or token is found in it (the harness's own key names with a value, known
token shapes, the owner's stored keys themselves); every part and the whole are checked by SHA-256; unpacking
takes only plain files and folders with paths inside the project (no absolute paths, no ``..``, no links), reads
each file itself (never ``extractall``), clones with no hooks, and refuses a repository whose links point outside
it. Nothing runs from the bundle. The hub repository is private; the bundle goes nowhere else.

Automatic: with ``move: {publish: auto}`` (the default) a machine in a cloud session publishes a project's bundle
when its run stops and every ``every_minutes`` while it is idle, but only when something changed (``content``),
so the PC can take it even after that machine is gone. ``on`` publishes on every machine, ``off`` never.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
import time
from pathlib import Path, PurePosixPath
from typing import Any, Callable

from . import sync

BUNDLES = "bundles"
FORMAT = 1
MAX_BYTES = 200 * 1024 * 1024  # the biggest bundle the hub takes
PART_BYTES = 40 * 1024 * 1024  # each part stays well under GitHub's 50 MB warning and 100 MB limit
MAX_UNPACKED = 2 * 1024 * 1024 * 1024  # a bundle that unpacks to more than this is refused
MAX_MEMBERS = 200_000
KEEP = 2  # bundles kept per project
EVERY_MIN = 30  # an idle cloud project's bundle is published at most this often
WAIT_S = 600  # how long the taking PC waits for the giving machine to send a fresh bundle
SCAN_LIMIT = 4 * 1024 * 1024  # files bigger than this aren't read for keys (pictures, sounds)

# never packed from .harness/ (caches, git worktrees, installed packages, build output)
SKIP_DIRS = {"worktrees", "node_modules", "__pycache__", ".cache", "cache", "caches", ".venv", "venv", ".gradle",
             ".pytest_cache", "build", "dist", "tmp", ".tmp"}
# a project without git: never packed from its folder either
SKIP_WORK_DIRS = SKIP_DIRS | {".git", ".harness", "target", ".next", ".parcel-cache"}

TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_-])("
    r"sk-(?:ant-|or-v1-|proj-)?[A-Za-z0-9_-]{24,}"
    r"|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|xox[abprs]-[A-Za-z0-9-]{20,}|AKIA[0-9A-Z]{16}|r8_[A-Za-z0-9]{30,}|AIza[0-9A-Za-z_-]{35}"
    r"|glpat-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{30,}"
    r")|(-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----)")
PLACEHOLDERS = ("proxy-injected", "your", "xxx", "<", "${", "$", "os.environ", "process.env", "env.", "none", "null",
                "changeme", "example", "dummy", "placeholder", "...")


class MoveError(RuntimeError):
    """Said to the owner as it is."""


# -- names -------------------------------------------------------------------------------------------------
def folder_of(hub_name: str) -> str:
    return hub_name.split("--", 1)[1] if "--" in hub_name else hub_name


def bundle_dir(hub_name: str) -> str:
    return f"{BUNDLES}/{sync.slug(hub_name, 80)}"


def _now() -> str:
    return sync.utcnow()


def _mb(n: int) -> str:
    return f"{max(0.1, n / 1024 / 1024):.1f} MB"


def _git(root: Path, *args: str, check: bool = True, data: bytes | None = None) -> bytes:
    from .harness.safeenv import clean_env

    try:
        res = subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull, *args], cwd=root, input=data,
                             capture_output=True, timeout=600, env=clean_env())
    except (OSError, subprocess.TimeoutExpired) as e:
        raise MoveError(f"Git couldn't do it ({e}). Check Git is installed, then try again.") from None
    if check and res.returncode != 0:
        raise MoveError("Git couldn't do it: " + (res.stderr.decode("utf-8", "replace").strip()[-300:] or
                                                  f"git {args[0]} failed") + ".")
    return res.stdout


def _is_repo_top(root: Path) -> bool:
    try:
        top = _git(root, "rev-parse", "--show-toplevel", check=False).decode().strip()
    except MoveError:
        return False
    return bool(top) and Path(top).resolve() == root.resolve() and bool(
        _git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip())


def scrub_remote(url: str) -> str:
    """A remote address without a login or token in it."""
    return re.sub(r"^([a-z+]+://)[^@/]+@", r"\1", str(url or "").strip(), flags=re.I)


# -- keys: never packed -----------------------------------------------------------------------------------
def key_names() -> set[str]:
    names = {"GH_TOKEN", "GITHUB_TOKEN", "HUB_TOKEN", "ROUNDTABLE_HUB_TOKEN", "ROUNDTABLE_GITHUB_TOKEN",
             "ROUNDTABLE_PROJECT_GIT_TOKEN", "DH_GITHUB_SECRET", "ROUNDTABLE_LAUNCH_TOKEN"}
    try:
        from .providers.catalog import PRESETS

        names |= {str(v.get("api_key_env")) for v in PRESETS.values() if isinstance(v, dict) and v.get("api_key_env")}
    except Exception:  # noqa: BLE001 - the fixed names still count
        pass
    try:
        from .desktop import KNOWN_KEYS

        names |= {str(n) for n in KNOWN_KEYS}
    except Exception:  # noqa: BLE001
        pass
    return {n for n in names if n and n != "None"}


def _named_re() -> re.Pattern:
    names = "|".join(sorted((re.escape(n) for n in key_names()), key=len, reverse=True))
    return re.compile(r"\b(" + names + r")\b[\"']?\s*[:=]\s*[\"']?([^\s\"',;}#]{12,})")


def _stored_values() -> list[str]:
    try:
        from .core import secrets as vault

        return [v for v in vault.values() if len(v) >= 12 and v != "proxy-injected"]
    except Exception:  # noqa: BLE001
        return []


def _looks_real(value: str) -> bool:
    v = value.strip().lower()
    if any(v.startswith(p) for p in PLACEHOLDERS):
        return False
    return bool(re.search(r"\d", value)) and bool(re.search(r"[A-Za-z]", value)) and len(set(value)) > 6


def find_secret(text: str, named: re.Pattern | None = None, stored: list[str] | None = None) -> tuple[int, str] | None:
    """(line number, what) of the first key or token in ``text``, or None."""
    named = named or _named_re()
    stored = _stored_values() if stored is None else stored
    for i, line in enumerate(text.splitlines(), 1):
        if len(line) > 20000:
            line = line[:20000]
        m = TOKEN_RE.search(line)
        if m:
            return i, "a private key" if m.group(2) else "a token"
        for m in named.finditer(line):
            if _looks_real(m.group(2)):
                return i, f"a value for {m.group(1)}"
        for v in stored:
            if v in line:
                return i, "one of your saved keys"
    return None


def _text_of(data: bytes) -> str | None:
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8", "replace")


class Scanner:
    def __init__(self):
        self.named = _named_re()
        self.stored = _stored_values()

    def check(self, data: bytes, where: str) -> None:
        if len(data) > SCAN_LIMIT:
            data = data[:SCAN_LIMIT]
        text = _text_of(data)
        if text is None:
            if any(v.encode() in data for v in self.stored):
                raise MoveError(f"This project can't be moved yet: one of your saved keys is inside {where}. Take it "
                                "out (keys belong in Settings → Keys), then try again.")
            return
        hit = find_secret(text, self.named, self.stored)
        if hit:
            raise MoveError(f"This project can't be moved yet: {hit[1]} is written in {where} (line {hit[0]}). Keys "
                            "never travel with a project: take it out (keys belong in Settings → Keys), then try "
                            "again.")


def _scan_history(root: Path, scan: Scanner) -> None:
    """Every file of every version in the repository (a bundle carries the whole history)."""
    objs = _git(root, "rev-list", "--all", "--objects").decode("utf-8", "replace").splitlines()
    names: dict[str, str] = {}
    for ln in objs:
        sha, _, path = ln.partition(" ")
        if path:
            names.setdefault(sha, path)
    if not names:
        return
    check = _git(root, "cat-file", "--batch-check=%(objecttype) %(objectname) %(objectsize)",
                 data=("\n".join(names) + "\n").encode()).decode().splitlines()
    blobs = [p.split()[1] for p in check if p.startswith("blob ") and int(p.split()[2]) <= SCAN_LIMIT]
    if not blobs:
        return
    out = _git(root, "cat-file", "--batch", data=("\n".join(blobs) + "\n").encode())
    pos = 0
    while pos < len(out):
        nl = out.index(b"\n", pos)
        head = out[pos:nl].decode().split()
        size = int(head[2])
        body = out[nl + 1:nl + 1 + size]
        pos = nl + 1 + size + 1
        scan.check(body, f"an earlier version of {names.get(head[0], 'a file')}")


def _links_inside(root: Path) -> None:
    """No link in any branch points outside the project."""
    refs = _git(root, "for-each-ref", "--format=%(objectname)", "refs/heads", "refs/remotes").decode().split()
    seen: set[str] = set()
    for ref in refs:
        for ln in _git(root, "ls-tree", "-r", ref).decode("utf-8", "replace").splitlines():
            meta, _, path = ln.partition("\t")
            mode, _, sha = meta.split(" ", 2)[0], None, meta.split()[2]
            if mode != "120000" or sha in seen:
                continue
            seen.add(sha)
            target = _git(root, "cat-file", "blob", sha).decode("utf-8", "replace").strip()
            if not _inside(PurePosixPath(path).parent, target):
                raise MoveError(f"This project can't be moved: {path} is a link to somewhere outside the project.")


def _inside(base: PurePosixPath, target: str) -> bool:
    if not target or target.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", target):
        return False
    depth = len([p for p in base.parts if p not in ("", ".")])
    for part in PurePosixPath(target.replace("\\", "/")).parts:
        if part == "..":
            depth -= 1
            if depth < 0:
                return False
        elif part not in ("", "."):
            depth += 1
    return True


# -- packing -----------------------------------------------------------------------------------------------
def _harness_files(root: Path) -> list[tuple[str, Path]]:
    d = root / ".harness"
    out = []
    if not d.is_dir():
        return out
    for dirpath, dirnames, filenames in os.walk(d, followlinks=False):
        dirnames[:] = sorted(x for x in dirnames if x not in SKIP_DIRS and not Path(dirpath, x).is_symlink())
        for f in sorted(filenames):
            p = Path(dirpath, f)
            if p.is_symlink() or not p.is_file() or f.endswith(".tmp") or f.startswith(".tmp-") or f.endswith(".lock"):
                continue
            out.append((p.relative_to(d).as_posix(), p))
    return out


def _work_files(root: Path, git: bool) -> tuple[list[tuple[str, Path]], list[str]]:
    """Files git doesn't have yet (changed, new; never ignored ones), and tracked files deleted here."""
    if git:
        listed = _git(root, "ls-files", "-z", "-m", "-o", "--exclude-standard").decode("utf-8", "replace")
        deleted = [x for x in _git(root, "ls-files", "-z", "-d").decode("utf-8", "replace").split("\0") if x]
        files = []
        for rel in sorted(set(x for x in listed.split("\0") if x) - set(deleted)):
            p = root / rel
            if rel.split("/")[0] == ".harness" or p.is_symlink() or not p.is_file():
                continue
            files.append((rel, p))
        return files, deleted
    files = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(x for x in dirnames if x not in SKIP_WORK_DIRS and not Path(dirpath, x).is_symlink())
        for f in sorted(filenames):
            p = Path(dirpath, f)
            if not p.is_symlink() and p.is_file():
                files.append((p.relative_to(root).as_posix(), p))
    return files, []


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _hub_name(cfg, root: Path) -> str:
    from .harness.orchestrator import Orchestrator

    try:
        return Orchestrator(cfg, root, on_event=lambda k, d: None)._hub_name()
    except Exception:  # noqa: BLE001 - no hub: the folder's name
        return root.name


def pack(root: Path, out: Path, hub_name: str = "", machine: dict[str, str] | None = None,
         max_bytes: int = MAX_BYTES) -> dict[str, Any]:
    """The project at ``root`` as one bundle file at ``out``. Raises MoveError (a key inside, too big…)."""
    root = Path(root).resolve()
    if not (root / ".harness" / "project.json").is_file():
        raise MoveError("That folder isn't a harness project.")
    machine = machine or sync.this_machine()
    hub_name = hub_name or root.name
    git = _is_repo_top(root)
    scan = Scanner()
    harness = _harness_files(root)
    work, deleted = _work_files(root, git)
    total = sum(p.stat().st_size for _, p in harness + work)
    if total > max_bytes:
        raise MoveError(_too_big(total, max_bytes))
    for rel, p in harness:
        scan.check(p.read_bytes()[:SCAN_LIMIT], f".harness/{rel}")
    for rel, p in work:
        scan.check(p.read_bytes()[:SCAN_LIMIT], rel)
    content = hashlib.sha256()
    about: dict[str, Any] = {"format": FORMAT, "folder": root.name, "hub_name": hub_name, "root": str(root),
                             "made_at": _now(), "machine": machine["id"], "machine_name": machine["name"],
                             "deleted": deleted, "git": git}
    with tempfile.TemporaryDirectory(prefix="dh-pack-") as tmp:
        bundle = Path(tmp) / "repo.bundle"
        if git:
            _scan_history(root, scan)
            _links_inside(root)
            _git(root, "bundle", "create", str(bundle), "--all")
            about["origin"] = scrub_remote(_git(root, "remote", "get-url", "origin", check=False).decode().strip())
            about["head"] = _git(root, "symbolic-ref", "-q", "--short", "HEAD", check=False).decode().strip()
            about["key"] = sync.project_key(root, hub_name)
            refs = _git(root, "show-ref").decode() + "HEAD " + _git(root, "rev-parse", "HEAD").decode()
            content.update(refs.encode())
            total += bundle.stat().st_size
            if total > max_bytes:
                raise MoveError(_too_big(total, max_bytes))
        else:
            about["key"] = sync.slug(hub_name, 80)
        for rel, p in harness + work:
            content.update(f"{rel}\0{_file_sha(p)}\n".encode())
        content.update(json.dumps(deleted).encode())
        about["content"] = content.hexdigest()
        out.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(out, "w:gz", format=tarfile.PAX_FORMAT) as tar:
            _add_bytes(tar, "about.json", json.dumps(about, indent=2).encode())
            if git:
                tar.add(bundle, "repo.bundle", recursive=False)
            for rel, p in work:
                tar.add(p, f"work/{rel}", recursive=False)
            for rel, p in harness:
                tar.add(p, f"harness/{rel}", recursive=False)
    size = out.stat().st_size
    if size > max_bytes:
        out.unlink(missing_ok=True)
        raise MoveError(_too_big(size, max_bytes))
    return {**about, "size": size, "sha256": _file_sha(out)}


def _too_big(n: int, cap: int) -> str:
    return (f"This project is too big to move through the hub ({_mb(n)}; the most is {_mb(cap)}). Big files the "
            "project can make again (downloads, builds, videos) should be listed in its .gitignore – ask the builders "
            "to tidy it, then try again.")


def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mtime = int(time.time())
    info.mode = 0o644
    tar.addfile(info, io.BytesIO(data))


# -- publishing (the giving machine) ------------------------------------------------------------------------
def manifest(hub, hub_name: str) -> dict[str, Any]:
    m = hub.store.read_json(f"{bundle_dir(hub_name)}/manifest.json") or {}
    m.setdefault("bundles", [])
    return m


def newest(hub, hub_name: str) -> dict[str, Any] | None:
    b = manifest(hub, hub_name)["bundles"]
    return b[0] if b else None


_publish_lock = threading.Lock()


def publish(hub, root: Path, hub_name: str = "", machine: dict[str, str] | None = None, force: bool = False,
            max_bytes: int = MAX_BYTES, request: str = "") -> dict[str, Any]:
    """Pack the project and put it in the hub: {published, bundle, words}. Unchanged since the newest bundle:
    nothing is written (``force`` still writes a new manifest line naming ``request``)."""
    from .core.store import BinaryFile

    root = Path(root).resolve()
    machine = machine or sync.this_machine()
    hub_name = hub_name or root.name
    with _publish_lock, tempfile.TemporaryDirectory(prefix="dh-move-") as tmp:
        out = Path(tmp) / "bundle.tar.gz"
        info = pack(root, out, hub_name, machine, max_bytes)
        hub.store.sync(force=True)
        m = manifest(hub, hub_name)
        old = m["bundles"]
        top = old[0] if old else None
        if top and top.get("content") == info["content"] and top.get("machine") == machine["id"]:
            if not force:
                return {"published": False, "bundle": top, "words": "Nothing changed since its last copy."}
            top = {**top, "confirmed_at": _now(), "request": request or top.get("request", "")}
            hub.store.write_json({f"{bundle_dir(hub_name)}/manifest.json": {**m, "bundles": [top, *old[1:]]}},
                                 f"bundle({hub_name}): still the same")
            return {"published": False, "bundle": top, "words": "Its copy in the hub is up to date."}
        bid = info["made_at"].replace("-", "").replace(":", "") + "-" + info["sha256"][:8]
        data = out.read_bytes()
        parts, files = [], {}
        for i in range(0, max(1, len(data)), PART_BYTES):
            chunk = data[i:i + PART_BYTES]
            name = f"{bid}.part-{i // PART_BYTES:03d}"
            parts.append({"name": name, "size": len(chunk), "sha256": _sha(chunk)})
            files[f"{bundle_dir(hub_name)}/{name}"] = BinaryFile(chunk)
        entry = {"id": bid, "made_at": info["made_at"], "machine": machine["id"], "machine_name": machine["name"],
                 "size": info["size"], "sha256": info["sha256"], "parts": parts, "content": info["content"],
                 "folder": info["folder"], "hub_name": hub_name, "key": info["key"], "format": FORMAT,
                 "request": request}
        keep = [entry, *old][:KEEP]
        for gone in [*old][KEEP - 1:]:
            for p in gone.get("parts") or []:
                files[f"{bundle_dir(hub_name)}/{p['name']}"] = None
        files[f"{bundle_dir(hub_name)}/manifest.json"] = {"hub_name": hub_name, "folder": info["folder"],
                                                          "key": info["key"], "bundles": keep}
        hub.store.write_json(files, f"bundle({hub_name}): {_mb(info['size'])} from {machine['name']}")
    return {"published": True, "bundle": entry, "words": f"Sent a copy to the hub ({_mb(entry['size'])})."}


def setting(cfg) -> dict[str, Any]:
    from .harness.config import section

    s = section(cfg, "move")
    return {"publish": str(s.get("publish") or "auto").lower(), "every_minutes": float(s.get("every_minutes") or EVERY_MIN),
            "max_mb": float(s.get("max_mb") or MAX_BYTES / 1024 / 1024)}


def in_cloud() -> bool:
    return bool(os.environ.get("CLAUDE_CODE_REMOTE"))


MODE_ENV = "ROUNDTABLE_MOVE_PUBLISH"  # auto | on | off: wins over harness.yaml (the tests turn it off)


def auto_on(cfg) -> bool:
    mode = (os.environ.get(MODE_ENV) or setting(cfg)["publish"]).lower()
    return mode in ("on", "true", "always") or (mode == "auto" and in_cloud())


def after_run(cfg, hub, root: Path, hub_name: str) -> dict[str, Any] | None:
    """A run stopped: publish its bundle (in a cloud session, unless turned off). Never raises."""
    if hub is None or not auto_on(cfg):
        return None
    try:
        if moved_away(hub, hub_name):
            return None
        return publish(hub, root, hub_name, max_bytes=int(setting(cfg)["max_mb"] * 1024 * 1024))
    except Exception as e:  # noqa: BLE001 - the run's own result matters more
        return {"published": False, "error": str(e)[:300]}


_last_idle: dict[str, float] = {}


def idle_tick(cfg, hub, projects: list[Path] | None = None, now: float | None = None) -> list[dict[str, Any]]:
    """Every ``every_minutes``: idle projects of this machine publish a bundle when they changed."""
    if hub is None or not auto_on(cfg):
        return []
    from .harness.orchestrator import Project
    from .remote import project_dirs

    now = time.monotonic() if now is None else now
    every = setting(cfg)["every_minutes"] * 60
    out = []
    for root in projects if projects is not None else project_dirs(cfg):
        key = str(Path(root).resolve())
        if key in _last_idle and now - _last_idle[key] < every:
            continue
        if Project(root).meta().get("status") == "running":
            continue
        _last_idle[key] = now
        hub_name = _hub_name(cfg, Path(root))
        r = after_run(cfg, hub, Path(root), hub_name)
        if r is not None:
            out.append({"project": Path(root).name, **r})
    return out


# -- the giving machine answers a request --------------------------------------------------------------------
def answer_request(cfg, hub, root: Path, hub_name: str, kw: dict[str, Any]) -> str:
    """The ``send_bundle`` command: pack and publish now. The reply the taking PC (and the owner) reads."""
    away = moved_away(hub, hub_name)
    if away:
        return away
    try:
        r = publish(hub, root, hub_name, force=True, request=str(kw.get("request") or ""),
                    max_bytes=int(setting(cfg)["max_mb"] * 1024 * 1024))
    except MoveError as e:
        return f"Couldn't send it: {e}"
    return f"Ready to move: {r['words']}"


# -- moved: the giving machine stops ---------------------------------------------------------------------------
def moved_away(hub, hub_name: str, me: dict[str, str] | None = None) -> str:
    """Words when this project was moved from this machine to another (it then stops acting for it), else ""."""
    me = me or sync.this_machine()
    t = hub.store.read_json(f"{bundle_dir(hub_name)}/taken.json") or {}
    if not t or t.get("from") != me["id"] or t.get("machine") == me["id"]:
        return ""
    when = sync.when_words(t.get("at"))
    return (f"This project moved to {t.get('machine_name') or 'another computer'}"
            + (f" on {when}" if when else "") + ". Carry on there.")


def note_moved_here(root: Path, hub, hub_name: str) -> None:
    """The giving machine's own copy says where it went (shown on its page; its runs refuse)."""
    words = moved_away(hub, hub_name)
    if not words:
        return
    p = Path(root) / ".harness" / "moved-away.json"
    if not p.is_file():
        try:
            p.write_text(json.dumps({"words": words, "at": _now()}, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass


# -- taking (the PC) ---------------------------------------------------------------------------------------------
def fetch(hub, hub_name: str, entry: dict[str, Any], out: Path) -> Path:
    """The bundle's parts from the hub, joined into ``out`` and checked."""
    root = sync.hub_root(hub)
    if root is None:
        raise MoveError("The hub isn't set up on this computer. Connect it in Settings first.")
    h = hashlib.sha256()
    with open(out, "wb") as f:
        for p in entry.get("parts") or []:
            name = str(p.get("name") or "")
            if not re.fullmatch(r"[0-9A-Za-z-]+\.part-\d{3}", name):
                raise MoveError("The copy in the hub isn't right (a strange part name). Ask for a new one.")
            path = root / bundle_dir(hub_name) / name
            try:
                data = path.read_bytes()
            except OSError:
                raise MoveError("Part of the copy is missing from the hub. Ask for a new one.") from None
            if _sha(data) != p.get("sha256"):
                raise MoveError("Part of the copy in the hub is damaged (its check didn't match). Ask for a new one.")
            h.update(data)
            f.write(data)
    if h.hexdigest() != entry.get("sha256"):
        raise MoveError("The copy in the hub is damaged (its check didn't match). Ask for a new one.")
    return out


def _safe_name(name: str) -> str:
    """A member's path, checked: relative, forward slashes, no ``..``, no drive."""
    if not name or "\\" in name or name.startswith("/") or re.match(r"^[A-Za-z]:", name) or "\0" in name:
        raise MoveError(f"The copy has a file outside the project ({name[:80]}). It wasn't unpacked.")
    parts = PurePosixPath(name).parts
    if any(p in ("..", "") for p in parts):
        raise MoveError(f"The copy has a file outside the project ({name[:80]}). It wasn't unpacked.")
    return "/".join(p for p in parts if p != ".")


def check_bundle(path: Path) -> dict[str, Any]:
    """Read a bundle's list without unpacking anything: its about.json, or MoveError."""
    try:
        tar = tarfile.open(path, "r:gz")
    except (tarfile.TarError, OSError, EOFError):
        raise MoveError("The copy can't be read. Ask for a new one.") from None
    about = None
    total = 0
    with tar:
        for n, m in enumerate(tar):
            if n > MAX_MEMBERS:
                raise MoveError("The copy has too many files. It wasn't unpacked.")
            name = _safe_name(m.name)
            if not (m.isfile() or m.isdir()):
                raise MoveError(f"The copy has a link or a special file ({name[:80]}). It wasn't unpacked.")
            top = name.split("/")[0]
            if top not in ("about.json", "repo.bundle", "work", "harness") or (top in ("work", "harness") and "/" not in name):
                if not (m.isdir() and top in ("work", "harness")):
                    raise MoveError(f"The copy has something it shouldn't ({name[:80]}). It wasn't unpacked.")
            if top == "work" and ".git" in name.split("/")[1:] or name.startswith("work/.harness/"):
                raise MoveError(f"The copy tries to change git's own files ({name[:80]}). It wasn't unpacked.")
            total += max(0, m.size)
            if total > MAX_UNPACKED:
                raise MoveError("The copy unpacks to far more than it should. It wasn't unpacked.")
            if name == "about.json":
                try:
                    about = json.loads(tar.extractfile(m).read(1 << 20))
                except (ValueError, AttributeError):
                    raise MoveError("The copy's description can't be read. Ask for a new one.") from None
    if not isinstance(about, dict) or about.get("format") != FORMAT:
        raise MoveError("The copy was made by a different version of the harness. Update both computers, then try "
                        "again.")
    folder = str(about.get("folder") or "")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}", folder) or folder in (".", ".."):
        raise MoveError("The copy names a strange folder. It wasn't unpacked.")
    return about


def _write_member(tar: tarfile.TarFile, m: tarfile.TarInfo, base: Path, rel: str) -> None:
    dest = (base / rel).resolve()
    if base.resolve() not in dest.parents:
        raise MoveError(f"The copy has a file outside the project ({rel[:80]}). It wasn't unpacked.")
    if m.isdir():
        dest.mkdir(parents=True, exist_ok=True)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink():
        dest.unlink()
    src = tar.extractfile(m)
    if src is None:
        return
    with open(dest, "wb") as f:
        shutil.copyfileobj(src, f)


def _repoint(hdir: Path, old: str, new: str) -> int:
    """The giving machine's folder path inside .harness/ text files, made this machine's."""
    if not old or old == new:
        return 0
    pairs = [(old, new), (json.dumps(old)[1:-1], json.dumps(new)[1:-1])]
    n = 0
    for p in hdir.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in (".json", ".jsonl", ".md", ".log", ".txt", ".yaml", ".yml"):
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if old not in text and pairs[1][0] not in text:
            continue
        json_like = p.suffix.lower() in (".json", ".jsonl")
        a, b = pairs[1] if json_like else pairs[0]
        text = text.replace(a, b)
        if not json_like:
            text = text.replace(pairs[1][0], pairs[1][1])
        p.write_text(text, encoding="utf-8")
        n += 1
    return n


def unpack(path: Path, projects_dir: Path, about: dict[str, Any] | None = None) -> Path:
    """Unpack a checked bundle into ``projects_dir/<folder>``; returns that folder. Nothing in it runs."""
    about = about or check_bundle(path)
    projects_dir = Path(projects_dir).resolve()
    projects_dir.mkdir(parents=True, exist_ok=True)
    dest = projects_dir / about["folder"]
    if dest.exists() and any(dest.iterdir()):
        raise MoveError(f"There's already a folder called {about['folder']} in your projects folder ({projects_dir}). "
                        "Rename or move that folder, then try again.")
    stage = Path(tempfile.mkdtemp(prefix=".moving-", dir=projects_dir))
    try:
        work = stage / "project"
        with tarfile.open(path, "r:gz") as tar:
            members = {_safe_name(m.name): m for m in tar.getmembers()}
            if "repo.bundle" in members:
                _write_member(tar, members["repo.bundle"], stage, "repo.bundle")
                _clone(stage / "repo.bundle", work, about)
            else:
                work.mkdir()
            for rel, m in members.items():
                if rel.startswith("work/"):
                    _write_member(tar, m, work, rel[5:])
                elif rel.startswith("harness/"):
                    _write_member(tar, m, work / ".harness", rel[8:])
        for rel in about.get("deleted") or []:
            p = (work / _safe_name(str(rel))).resolve()
            if work.resolve() in p.parents and p.is_file() and not p.is_symlink():
                p.unlink()
        _repoint(work / ".harness", str(about.get("root") or ""), str(dest))
        (work / ".harness").mkdir(exist_ok=True)
        (work / ".harness" / "moved.json").write_text(json.dumps({
            "from": about.get("machine"), "from_name": about.get("machine_name"), "made_at": about.get("made_at"),
            "at": _now()}, indent=2) + "\n", encoding="utf-8")
        (work / ".harness" / "moved-away.json").unlink(missing_ok=True)
        if not (work / ".harness" / "project.json").is_file():
            raise MoveError("The copy has no plan in it. Ask for a new one.")
        if dest.exists():
            dest.rmdir()
        work.replace(dest)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return dest


def _clone(bundle: Path, work: Path, about: dict[str, Any]) -> None:
    base = bundle.parent
    _git(base, "clone", "--template=", "--no-checkout", "-q", str(bundle), str(work))
    _links_inside(work)
    heads = _git(work, "for-each-ref", "--format=%(refname:short)", "refs/remotes/origin").decode().split()
    for ref in heads:
        name = ref.split("/", 1)[1] if "/" in ref else ref
        if name == "HEAD":
            continue
        _git(work, "branch", "-f", "--no-track", name, ref, check=False)
    head = str(about.get("head") or "")
    if head and not re.fullmatch(r"[A-Za-z0-9._/-]{1,200}", head):
        head = ""
    _git(work, "remote", "remove", "origin", check=False)
    if head:
        _git(work, "checkout", "-q", head)
    else:
        _git(work, "checkout", "-q", "--detach", "HEAD", check=False)
    origin = str(about.get("origin") or "")
    if origin:
        _git(work, "remote", "add", "origin", scrub_remote(origin), check=False)


def take(hub, hub_name: str, projects_dir: Path, lab_dir: Path | None = None, me: dict[str, str] | None = None,
         entry: dict[str, Any] | None = None) -> dict[str, Any]:
    """Unpack the newest bundle of a project here, register it and claim it: {path, folder, words, from}."""
    from .core.store import iter_json  # noqa: F401 - the hub's store is a git store or a folder

    me = me or sync.this_machine()
    hub.store.sync(force=True)
    entry = entry or newest(hub, hub_name)
    if not entry:
        raise MoveError("No copy of this project has been sent to the hub yet. Its computer sends one when it's on.")
    key = str(entry.get("key") or sync.slug(hub_name, 80))
    claim = hub.store.read_json(sync.claim_path(key)) or {}
    if sync.claim_fresh(claim) and claim.get("machine") != me["id"]:
        raise MoveError(f"It's being built on {claim.get('machine_name') or 'another computer'} right now. Pause it "
                        "there (or wait for it to stop), then move it.")
    with tempfile.TemporaryDirectory(prefix="dh-take-") as tmp:
        path = fetch(hub, hub_name, entry, Path(tmp) / "bundle.tar.gz")
        about = check_bundle(path)
        dest = unpack(path, Path(projects_dir), about)
    if lab_dir:
        from .improve.lab import Lab

        Lab(lab_dir).register_project(dest)
    rec = sync.Claim(hub, key, f"moved-{entry.get('id', '')}"[:60], me, hub_name=hub_name, folder=dest.name)
    rec.since = _now()
    claim_rec = rec.record("released", ended=_now(), status="moved", moved_from=entry.get("machine"),
                           moved_from_name=entry.get("machine_name"))
    taken = {"machine": me["id"], "machine_name": me["name"], "from": entry.get("machine"),
             "from_name": entry.get("machine_name"), "bundle": entry.get("id"), "at": _now(), "path_name": dest.name}
    hub.store.write_json({sync.claim_path(key): claim_rec, f"{bundle_dir(hub_name)}/taken.json": taken},
                         f"move({hub_name}): {me['name']} takes it from {entry.get('machine_name')}")
    return {"path": str(dest), "folder": dest.name, "from": entry.get("machine_name") or "",
            "words": f"Built on this PC now. Moved from {entry.get('machine_name') or 'the other computer'}."}


# -- the one tap: ask the giving machine, wait, take ---------------------------------------------------------------
def view(hub, hub_name: str, projects_dir: Path, me: dict[str, str] | None = None) -> dict[str, Any]:
    """What the move card shows: {can_move, bundle, builder, words, here}."""
    me = me or sync.this_machine()
    folder = folder_of(hub_name)
    here = (Path(projects_dir) / folder / ".harness" / "project.json").is_file()
    b = newest(hub, hub_name)
    w = sync.where_is(hub, hub_name) or {}
    builder = sync.builder_state(hub, hub_name, me=me) if w.get("machine") and w.get("machine") != me["id"] else None
    out: dict[str, Any] = {"name": hub_name, "folder": folder, "here": here, "builder": builder,
                           "bundle": ({"made_at": b.get("made_at"), "when": sync.when_words(b.get("made_at")),
                                       "size": b.get("size"), "size_words": _mb(int(b.get("size") or 0)),
                                       "machine_name": b.get("machine_name")} if b else None)}
    who = (builder or {}).get("machine_name") or (b or {}).get("machine_name") or "the other computer"
    if here:
        out.update(can_move=False, words="It's on this PC already.")
    elif builder and not builder.get("away") and w.get("building"):
        out.update(can_move=False, words=f"It's being built on {who} right now. Pause it there, then move it.")
    elif builder and not builder.get("away"):
        out.update(can_move=True, words=f"Brings it here from {who}: its files, plan, tasks and history. Then it's "
                                        "built on this PC.")
    elif b:
        out.update(can_move=True, words=f"Brings it here from the copy {who} sent on {out['bundle']['when']}: "
                                        "its files, plan, tasks and history.")
    else:
        out.update(can_move=False, words=f"{who[:1].upper() + who[1:]} hasn't sent a copy yet. Open {sync.NAME} there once and it sends one.")
    return out


def ask_and_take(hub, hub_name: str, agent: str, sender: str, projects_dir: Path, lab_dir: Path | None = None,
                 me: dict[str, str] | None = None, wait_s: float = WAIT_S, poll_s: float = 5.0,
                 line: Callable[[str], None] = lambda s: None, use_saved: bool = False) -> dict[str, Any]:
    """The one tap. When the giving machine is listening, it is asked for a fresh copy (a hub request) and this
    waits for it; when it's off, the newest copy it sent is used. Then the copy is taken here."""
    import secrets as _secrets

    from .remote import FOLDER, MACHINE, PREFIX

    me = me or sync.this_machine()
    hub.store.sync(force=True)
    w = sync.where_is(hub, hub_name) or {}
    builder = sync.builder_state(hub, hub_name, me=me) if w.get("machine") and w.get("machine") != me["id"] else None
    old = newest(hub, hub_name)
    if builder and not builder.get("away") and not use_saved:
        req = _secrets.token_hex(6)
        asked = _now()
        folder = folder_of(hub_name)
        cmd = {"action": "send_bundle", "request": req, MACHINE: builder["machine"]}
        if folder != agent:
            cmd[FOLDER] = folder
        hub.send(sender, [agent], f"{PREFIX} send_bundle", json.dumps(cmd), kind="request")
        line(f"Asked {builder['machine_name']} to send it")
        end = time.monotonic() + wait_s
        while time.monotonic() < end:
            time.sleep(poll_s)
            hub.store.sync(force=True)
            top = newest(hub, hub_name)
            if top and top.get("request") == req:
                line(f"{builder['machine_name']} sent it ({_mb(int(top.get('size') or 0))})")
                return take(hub, hub_name, projects_dir, lab_dir, me, top)
            refused = _refusal(hub, sender, asked)
            if refused:
                raise MoveError(refused)
        when = sync.when_words((old or {}).get("made_at"))
        raise MoveError(f"{builder['machine_name']} didn't send it in {int(wait_s // 60)} minutes."
                        + (f" You can use the copy it sent on {when} instead." if old else " Try again later."))
    if not old:
        raise MoveError("No copy of this project has been sent to the hub yet. Its computer sends one when it's on.")
    line(f"Using the copy from {sync.when_words(old.get('made_at'))}")
    return take(hub, hub_name, projects_dir, lab_dir, me, old)


def _refusal(hub, sender: str, since: str) -> str:
    """The giving machine's reply when it couldn't send the copy (a key inside, too big, moved already)."""
    try:
        for m in hub.inbox(sender, unread_only=False, limit=50):
            body = str(m.get("body") or "")
            if str(m.get("created_at") or "") >= since and (body.startswith("Couldn't send it:")
                                                           or body.startswith("This project moved to")):
                return body
    except Exception:  # noqa: BLE001
        return ""
    return ""


# -- the command line: roundtable move ---------------------------------------------------------------------------
def main(argv: list[str]) -> int:
    """``roundtable move publish [--project FOLDER] | take NAME [--to DIR] | list`` (with ``--config``)."""
    import argparse

    from .core.config import load_config as load_hub
    from .harness.config import load_config
    from .hub.service import Hub

    p = argparse.ArgumentParser(prog="roundtable move", description="Move a project to another computer through "
                                "the hub: 'publish' sends this machine's copy, 'take' brings one here.")
    p.add_argument("what", choices=["publish", "take", "list"])
    p.add_argument("name", nargs="?", help="take: the project's name in the hub (as list shows it)")
    p.add_argument("--project", help="publish: only this project folder")
    p.add_argument("--to", help="take: the projects folder (default: next to harness.yaml's lab)")
    p.add_argument("--config", help="harness.yaml (default $HARNESS_CONFIG or ./harness.yaml)")
    args = p.parse_args(argv)
    cfg = load_config(args.config)
    if not cfg.hub:
        print("This harness.yaml has no hub: section, so there's nowhere to send the project.")
        return 2
    hub = Hub(load_hub(cfg.hub.get("config"), nearby=True))
    from .remote import project_dirs

    try:
        if args.what == "publish":
            roots = [r for r in project_dirs(cfg) if not args.project or r.name == args.project]
            if not roots:
                print("No such project here.")
                return 2
            for r in roots:
                out = publish(hub, r, _hub_name(cfg, r), force=True,
                              max_bytes=int(setting(cfg)["max_mb"] * 1024 * 1024))
                print(f"{r.name}: {out['words']}")
            return 0
        if args.what == "list":
            root = sync.hub_root(hub)
            for m in sorted((root / BUNDLES).glob("*/manifest.json")) if root else []:
                d = json.loads(m.read_text(encoding="utf-8"))
                for b in d.get("bundles") or []:
                    print(f"{d.get('hub_name')}: {_mb(int(b.get('size') or 0))} from {b.get('machine_name')} "
                          f"on {sync.when_words(b.get('made_at'))}")
            return 0
        if not args.name:
            print("Say which project to take (roundtable move list shows them).")
            return 2
        to = Path(args.to) if args.to else (Path(cfg.lab_dir).parent if cfg.lab_dir else Path.cwd())
        r = take(hub, args.name, to, cfg.lab_dir)
        print(f"{r['words']} It's in {r['path']}.")
        return 0
    except MoveError as e:
        print(str(e))
        return 1
