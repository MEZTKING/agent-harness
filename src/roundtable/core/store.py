"""Storage backends for hub data.

* ``FileStore``  – a plain directory. Good for one machine and for tests.
* ``GitStore``   – a directory that is a git clone. Every write is committed
  and pushed, every read pulls first, so agents in different repos / machines
  share state through an ordinary GitHub repo. No server needed.

The layout is designed so concurrent writers rarely touch the same file
(one file per message, one card per agent), which keeps git merges trivial.
When two machines did change the same file, the pull never stops half-way:
``GitStore`` settles each clash itself (``resolve_side``): a claim keeps the
copy that reached the hub first (first come, first served), anything else
keeps this machine's newer copy (the last change wins).
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Iterable


class TextFile(str):
    """Marks a value to be written as raw text (e.g. Markdown) instead of JSON."""


class BinaryFile(bytes):
    """Marks a value to be written as raw bytes (e.g. a PNG picture)."""


class Store:
    def sync(self, force: bool = False) -> None:  # pull latest state (no-op for local stores)
        pass

    def read_json(self, rel: str) -> Any | None:
        raise NotImplementedError

    def write_json(self, items: dict[str, Any], message: str) -> None:
        """Atomically (as far as the backend allows) write several files."""
        raise NotImplementedError

    def list(self, rel_dir: str) -> list[str]:
        raise NotImplementedError


class FileStore(Store):
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if self.root not in p.parents and p != self.root:
            raise ValueError(f"path escapes store root: {rel!r}")
        return p

    def read_json(self, rel: str) -> Any | None:
        p = self._path(rel)
        if not p.is_file():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    def _write_files(self, items: dict[str, Any]) -> list[str]:
        """Write each file; a value of None removes that file (pruning old pictures)."""
        written = []
        for rel, data in items.items():
            p = self._path(rel)
            if data is None:
                p.unlink(missing_ok=True)
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".tmp-")
            if isinstance(data, BinaryFile):
                with os.fdopen(fd, "wb") as f:
                    f.write(bytes(data))
                os.replace(tmp, p)
                written.append(rel)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                if isinstance(data, TextFile):
                    f.write(str(data))
                else:
                    json.dump(data, f, indent=2, sort_keys=True, ensure_ascii=False)
                    f.write("\n")
            os.replace(tmp, p)
            written.append(rel)
        return written

    def write_json(self, items: dict[str, Any], message: str) -> None:
        self._write_files(items)

    def list(self, rel_dir: str) -> list[str]:
        d = self._path(rel_dir)
        if not d.is_dir():
            return []
        return sorted(
            str(p.relative_to(self.root)) for p in d.iterdir() if p.is_file() and p.suffix == ".json"
        )


class GitError(RuntimeError):
    pass


FIRST_COMES_FIRST = ("claims/",)  # who builds a project: the claim that reached the hub first stays


def resolve_side(rel: str) -> str:
    """Which copy a clashing file keeps during a pull: "upstream" (the hub's) or "local" (this machine's)."""
    if rel.startswith("chats/") and "/claims/" in rel:
        return "upstream"  # a chat turn's claim: the first machine to reach the hub answers it
    return "upstream" if rel.startswith(FIRST_COMES_FIRST) else "local"


_GIT_LOCKS: dict[str, threading.RLock] = {}
_GIT_LOCKS_GUARD = threading.Lock()


def _lock_for(root: Path) -> threading.RLock:
    with _GIT_LOCKS_GUARD:
        return _GIT_LOCKS.setdefault(str(root), threading.RLock())


class GitStore(FileStore):
    """FileStore whose directory is a git working tree synced with a remote.

    Git operations on one working tree are serialised in-process, so several
    Hub objects (e.g. the web UI and a roundtable run in a background thread) can
    share a data directory safely.
    """

    def __init__(
        self,
        root: str | Path,
        remote: str | None = None,
        branch: str = "main",
        push: bool = True,
        retries: int = 4,
        author: str = "roundtable",
        sync_interval: float = 20.0,
    ):
        root = Path(root).resolve()
        self.branch = branch
        # Reads reuse a sync this recent (each sync is a network round-trip to the
        # remote); writes always sync first, so no change is ever lost.
        self.sync_interval = sync_interval
        self._last_sync = 0.0
        self.last_sync_error = ""
        self.push_enabled = push
        self.retries = retries
        self.author = author
        if not (root / ".git").exists():
            if remote:
                root.parent.mkdir(parents=True, exist_ok=True)
                self._run(["git", "clone", remote, str(root)], cwd=root.parent)
            else:
                root.mkdir(parents=True, exist_ok=True)
                self._run(["git", "init", "-b", branch], cwd=root)
        super().__init__(root)
        self._has_remote = bool(self._git("remote").strip())
        self._abort_stuck_rebase()  # an older version could leave a pull stopped half-way
        if self._has_remote and self._remote_branch_exists():
            current = self._run(["git", "branch", "--show-current"], cwd=self.root).strip()
            if current != branch:
                # FETCH_HEAD, not origin/<branch>: a clone made while the repo was still
                # empty has no remote-tracking ref for it
                self._git("checkout", "-B", branch, "FETCH_HEAD")

    # -- git plumbing -------------------------------------------------
    @staticmethod
    def _run(cmd: list[str], cwd: Path) -> str:
        from . import secrets as vault

        # the hub's own git: the environment plus its login (the phone's hub token), never a worker's
        res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env={**os.environ, **vault.git_env()})
        if res.returncode != 0:
            raise GitError(f"{' '.join(cmd)} failed: {res.stderr.strip() or res.stdout.strip()}")
        return res.stdout

    def _git(self, *args: str) -> str:
        env_args = ["-c", f"user.name={self.author}", "-c", "user.email=agent-hub@localhost",
                    "-c", "core.editor=true", "-c", "commit.gpgsign=false"]
        return self._run(["git", *env_args, *args], cwd=self.root)

    def _rebasing(self) -> bool:
        git_dir = self.root / ".git"
        return (git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists()

    def _abort_stuck_rebase(self) -> None:
        if self._rebasing():
            try:
                self._git("rebase", "--abort")
            except GitError:
                pass

    def _pull(self) -> None:
        """Bring in the hub's changes under this machine's own commits, settling any clash file by file."""
        try:
            self._git("pull", "--rebase", "origin", self.branch)
            return
        except GitError as first:
            if not self._rebasing():
                raise
            err = first
        for _ in range(200):  # one round per local commit being replayed
            unmerged = [p for p in self._git("diff", "--name-only", "--diff-filter=U").splitlines() if p]
            for rel in unmerged:
                # during a rebase "--ours" is the hub's copy and "--theirs" this machine's commit
                side = "--ours" if resolve_side(rel) == "upstream" else "--theirs"
                try:
                    self._git("checkout", side, "--", rel)
                    self._git("add", "--", rel)
                except GitError:  # that side deleted it: deleted it stays
                    self._git("rm", "-q", "--cached", "--ignore-unmatch", "--", rel)
                    (self.root / rel).unlink(missing_ok=True)
            try:
                self._git("rebase", "--continue")
            except GitError as e:
                err = e
                if self._rebasing() and not [p for p in self._git("diff", "--name-only", "--diff-filter=U").splitlines()
                                             if p]:
                    try:  # nothing of this commit was left after settling the clash
                        self._git("rebase", "--skip")
                    except GitError as e2:
                        err = e2
            if not self._rebasing():
                return
        self._abort_stuck_rebase()
        raise GitError(f"couldn't bring in the hub's changes: {err}")

    def _remote_branch_exists(self) -> bool:
        try:
            self._git("fetch", "origin", self.branch)
            return True
        except GitError:
            return False

    def sync(self, force: bool = False) -> None:
        with _lock_for(self.root):
            if not self._has_remote:
                return
            if not force and time.monotonic() - self._last_sync < self.sync_interval:
                return  # recent enough for reading
            try:
                try:
                    self._git("fetch", "origin", self.branch)
                    remote_has_branch = True
                except GitError as e:
                    if "couldn't find remote ref" not in str(e).lower():
                        raise  # unreachable remote, auth, ... (not just "branch not created yet")
                    remote_has_branch = False
                if remote_has_branch:
                    self._pull()
                self._last_sync = time.monotonic()
                self.last_sync_error = ""
            except GitError as e:
                if force:
                    raise
                # offline or remote trouble: reading the local copy beats failing the page
                self.last_sync_error = str(e)
                self._last_sync = time.monotonic()

    def write_json(self, items: dict[str, Any], message: str) -> None:
        with _lock_for(self.root):
            self._write_json_locked(items, message)

    # -- PC main (1.7.0): pushed in the background --------------------------
    def background(self, quiet_s: float = 2.0, most_s: float = 10.0, retry_s: float = 30.0) -> "BackgroundPush | None":
        """Commit each write here at once and push to the hub a few at a time in the background (the desktop
        app, the main hub while it runs). A claim still goes to the hub at once: the first to reach it wins.
        None when there's nowhere to push to."""
        if not (self._has_remote and self.push_enabled):
            return None
        with _BACKGROUND_GUARD:
            bg = _BACKGROUND.get(str(self.root))
            if bg is None or bg.stopped:
                bg = _BACKGROUND[str(self.root)] = BackgroundPush(self, quiet_s, most_s, retry_s).start()
        return bg

    def background_push(self) -> "BackgroundPush | None":
        """The background pusher for this clone, when the desktop app turned it on."""
        bg = _BACKGROUND.get(str(self.root))
        return bg if bg is not None and not bg.stopped else None

    def ahead(self) -> int:
        """Commits here the hub hasn't got yet (0 when it can't tell)."""
        try:
            return int(self._git("rev-list", "--count", f"origin/{self.branch}..HEAD").strip() or 0)
        except (GitError, ValueError):
            return 0

    def _push_now(self) -> None:
        """Bring in the hub's changes and push every commit made here (the caller holds the lock)."""
        delay = 1.0
        for attempt in range(self.retries + 1):
            try:
                self._pull()
                self._git("push", "origin", f"HEAD:{self.branch}")
                self._last_sync = time.monotonic()
                return
            except GitError:
                if attempt == self.retries:
                    raise
                time.sleep(delay)
                delay *= 2

    def _write_json_locked(self, items: dict[str, Any], message: str) -> None:
        bg = self.background_push()
        if bg is not None and not any(resolve_side(rel) == "upstream" for rel in items):  # a claim: at once
            self._write_behind(items, message, bg)
            return
        self.sync(force=True)
        removed = [rel for rel, data in items.items() if data is None]
        tracked = self._git("ls-files", "--", *removed).split() if removed else []
        written = self._write_files(items)
        if written:
            self._git("add", "--", *written)
        if tracked:
            self._git("rm", "-q", "--cached", "--ignore-unmatch", "--", *tracked)
        paths = written + tracked
        if not paths or not self._git("status", "--porcelain", "--", *paths).strip():
            return  # nothing changed
        self._git("commit", "-m", message, "--", *paths)
        if not (self._has_remote and self.push_enabled):
            return
        delay = 1.0
        for attempt in range(self.retries + 1):
            try:
                self._git("push", "origin", f"HEAD:{self.branch}")
                if bg is not None:
                    bg.pushed()  # the commits waiting in the background went with it
                return
            except GitError:
                if attempt == self.retries:
                    raise
                time.sleep(delay)
                delay *= 2
                self._pull()

    def _write_behind(self, items: dict[str, Any], message: str, bg: "BackgroundPush") -> None:
        """Written and committed here at once; the push follows within seconds (no network now)."""
        removed = [rel for rel, data in items.items() if data is None]
        tracked = self._git("ls-files", "--", *removed).split() if removed else []
        written = self._write_files(items)
        if written:
            self._git("add", "--", *written)
        if tracked:
            self._git("rm", "-q", "--cached", "--ignore-unmatch", "--", *tracked)
        paths = written + tracked
        if not paths or not self._git("status", "--porcelain", "--", *paths).strip():
            return
        self._git("commit", "-m", message, "--", *paths)
        bg.note()


_BACKGROUND: dict[str, "BackgroundPush"] = {}
_BACKGROUND_GUARD = threading.Lock()


class BackgroundPush:
    """PC main: the hub on GitHub as a copy kept up in the background. Each write is already committed in the
    clone; this pushes them together once things go quiet for ``quiet_s`` (at most ``most_s`` after the first),
    and tries again every ``retry_s`` while the hub can't be reached. Nothing is lost when the app closes first:
    the commits stay in the clone and the next start pushes them."""

    def __init__(self, store: GitStore, quiet_s: float = 2.0, most_s: float = 10.0, retry_s: float = 30.0):
        self.store, self.quiet_s, self.most_s, self.retry_s = store, quiet_s, most_s, retry_s
        self._wake = threading.Event()
        self._halt = threading.Event()
        self._guard = threading.Lock()
        self.waiting = 0  # commits not on the hub yet
        self._first = 0.0
        self._last = 0.0
        self.pushes = 0  # pushes made (each may carry several commits)
        self.last_push = ""
        self.last_error = ""
        self.stopped = False
        self.thread = threading.Thread(target=self._loop, daemon=True, name="hub-background-push")

    def start(self) -> "BackgroundPush":
        with _lock_for(self.store.root):
            ahead = self.store.ahead()  # left from last time the app closed before pushing
        if ahead:
            with self._guard:
                self.waiting += ahead
                self._first = self._last = time.monotonic() - self.most_s
            self._wake.set()
        self.thread.start()
        return self

    def note(self) -> None:
        now = time.monotonic()
        with self._guard:
            self.waiting += 1
            self._first = self._first or now
            self._last = now
        self._wake.set()

    def pushed(self) -> None:
        with self._guard:
            self.waiting, self._first = 0, 0.0
        self.last_push = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.last_error = ""

    def status(self) -> dict[str, Any]:
        return {"waiting": self.waiting, "pushes": self.pushes, "last_push": self.last_push, "error": self.last_error}

    def push_now(self) -> bool:
        """Push what waits now; False when the hub couldn't be reached (kept for the next try)."""
        with self._guard:
            if not self.waiting:
                return True
        try:
            with _lock_for(self.store.root):
                self.store._push_now()
        except GitError as e:
            self.last_error = str(e)[:300]
            return False
        self.pushes += 1
        self.pushed()
        return True

    flush = push_now

    def _loop(self) -> None:
        while not self._halt.is_set():
            self._wake.wait()
            self._wake.clear()
            if self._halt.is_set():
                break
            while not self._halt.is_set():  # wait for a quiet moment, or the longest wait
                with self._guard:
                    first, last, waiting = self._first, self._last, self.waiting
                now = time.monotonic()
                if not waiting or now - last >= self.quiet_s or now - first >= self.most_s:
                    break
                self._halt.wait(0.05)
            if self._halt.is_set():
                break
            if not self.push_now() and not self._halt.wait(self.retry_s):
                self._wake.set()

    def stop(self, flush: bool = True) -> None:
        self._halt.set()
        self._wake.set()
        if self.thread.is_alive():
            self.thread.join(timeout=5)
        if flush:
            self.push_now()
        self.stopped = True
        with _BACKGROUND_GUARD:
            if _BACKGROUND.get(str(self.store.root)) is self:
                _BACKGROUND.pop(str(self.store.root), None)


def make_store(cfg: dict[str, Any], base_dir: Path) -> Store:
    kind = cfg.get("type", "file")
    path = Path(cfg.get("path", "hub-data"))
    if not path.is_absolute():
        path = base_dir / path
    if kind == "file":
        return FileStore(path)
    if kind == "git":
        return GitStore(
            path,
            remote=cfg.get("remote"),
            branch=cfg.get("branch", "main"),
            sync_interval=float(cfg.get("sync_interval", 20)),
            push=cfg.get("push", True),
        )
    raise ValueError(f"unknown storage type {kind!r} (expected 'file' or 'git')")


def iter_json(store: Store, rel_dir: str) -> Iterable[tuple[str, Any]]:
    for rel in store.list(rel_dir):
        data = store.read_json(rel)
        if data is not None:
            yield rel, data
