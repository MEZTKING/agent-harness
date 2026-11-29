"""Getting a plug-in's files onto this computer, and saying plainly why it didn't work (1.6.3).

The owner said installs "seem to fail a lot". What was found (each has a test in tests/test_plugin_installs.py):

- A folder path pasted with quotes (Windows' "Copy as path"), a trailing slash or ``file:///`` was taken for a
  pip package name, so pip said "Invalid requirement". ``clean`` takes those off; a path that isn't there now says
  so instead of trying pip.
- A GitHub link to a folder (``…/tree/main/some/folder``), a link without ``https://``, or ``git@github.com:…``
  went to git or pip as it was and failed. ``github`` reads every form: the repository, the branch and the folder.
- A link to a repository that moved, was deleted or is private made git ask for a username ("terminal prompts
  disabled"). ``git_words`` says what it means and what to do.
- No Git on the computer (the Windows app doesn't bring one) gave "[WinError 2] The system cannot find the file
  specified". A GitHub link is now downloaded as GitHub's own zip when Git isn't there; any other git address
  says to install Git on the Tools page.
- Git's own output in a non-English Windows could not be decoded (``text=True`` uses the computer's code page);
  it is read as UTF-8 with anything odd replaced.
- Paths over 260 characters: git is run with ``core.longpaths``; copying says so plainly.
- A broken download is tried again once by itself (``RETRY_WAIT``) before it's reported.
- A downloaded zip (GitHub's "Download ZIP") or a link to one is now accepted, unpacked safely (no entry may leave
  the folder or be a link).
- What isn't a Darkness Harness plug-in at all (a Claude Code plug-in, a folder of skills, a tool server) now says
  what it is and where it goes, instead of "no plugin found in /tmp/…".
- Windows errors (in use, not allowed, disk full, path too long, read-only) are said in words with what to do next
  (``os_words``).
"""

from __future__ import annotations

import errno
import os
import re
import shutil
import stat
import subprocess
import time
import urllib.parse
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .api import PluginError

Runner = Callable[..., Any]
Opener = Callable[..., Any]

RETRY_WAIT = 3.0  # seconds before a broken download is tried again (once)
GIT_SECONDS = 300
ZIP_MOST = 200 * 1024 * 1024  # a plug-in is small; anything bigger than this isn't one
CHUNK = 256 * 1024
QUOTES = "\"'“”‘’`"

_GH = re.compile(r"^(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9._-]{1,100})"
                 r"(?:/(tree|blob|archive|releases|commit)(?:/(.*))?)?/?$", re.I)
_GH_SSH = re.compile(r"^git@github\.com:([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?/?$", re.I)
_PIP_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(\[[A-Za-z0-9,._ -]+\])?\s*([<>=!~]=?\s*[A-Za-z0-9.*+!_-]+)?$")


class SourceError(PluginError):
    """A plug-in couldn't be fetched: ``str()`` is the plain sentence, ``detail`` the program's own words."""

    def __init__(self, words: str, detail: str = ""):
        super().__init__(words)
        self.detail = detail[-1500:]


# -- what the owner typed --------------------------------------------------------------------------------------
def clean(source: str) -> str:
    """The source as meant: quotes, spaces, ``file://`` and a trailing slash taken off."""
    s = str(source or "").strip()
    while len(s) >= 2 and s[0] in QUOTES and s[-1] in QUOTES:
        s = s[1:-1].strip()
    s = s.strip(QUOTES).strip()
    if s.lower().startswith("file://"):
        s = urllib.parse.unquote(urllib.parse.urlparse(s).path)
        if re.match(r"^/[A-Za-z]:[/\\]", s):  # file:///C:/Users/… on Windows
            s = s[1:]
    if looks_like_path(s) and len(s) > 3:
        s = s.rstrip("/\\") or s
    return s


def looks_like_path(s: str) -> bool:
    return bool(re.match(r"^([A-Za-z]:[\\/]|\\\\|/|~|\.{1,2}[\\/])", s)) or ("\\" in s and "://" not in s)


@dataclass
class GitHubLink:
    owner: str
    repo: str
    ref: str = ""  # a branch, tag or commit; "" = the default branch
    folder: str = ""  # a folder inside the repository

    @property
    def url(self) -> str:
        return f"https://github.com/{self.owner}/{self.repo}.git"

    @property
    def label(self) -> str:
        return f"{self.owner}/{self.repo}" + (f" ({self.folder})" if self.folder else "")

    def zip_url(self) -> str:
        return f"https://codeload.github.com/{self.owner}/{self.repo}/zip/{urllib.parse.quote(self.ref or 'HEAD', safe='')}"


def github(source: str) -> GitHubLink | None:
    """Any GitHub link to a repository, a branch, a folder or a file: what to fetch. None for anything else."""
    s = clean(source).split("#", 1)[0].split("?", 1)[0]
    if s.startswith("git+"):
        s = s[4:]
    m = _GH_SSH.match(s)
    if m:
        return GitHubLink(m.group(1), m.group(2))
    m = _GH.match(s)
    if not m:
        return None
    owner, repo, what, rest = m.group(1), m.group(2), (m.group(3) or "").lower(), (m.group(4) or "").strip("/")
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if what in ("tree", "blob") and rest:
        ref, _, folder = rest.partition("/")
        folder = urllib.parse.unquote(folder)
        if what == "blob":  # a link to one file: the folder it is in
            folder = folder.rsplit("/", 1)[0] if "/" in folder else ""
        return GitHubLink(owner, repo, urllib.parse.unquote(ref), folder)
    if what == "commit" and rest:
        return GitHubLink(owner, repo, rest.split("/", 1)[0])
    if what == "archive" and rest:  # …/archive/refs/heads/main.zip, …/archive/<sha>.zip
        ref = re.sub(r"\.(zip|tar\.gz)$", "", rest)
        ref = ref.split("refs/heads/", 1)[-1].split("refs/tags/", 1)[-1]
        return GitHubLink(owner, repo, ref)
    return GitHubLink(owner, repo)


def kind(source: str) -> str:
    """folder · zip (a .zip on this computer) · github · git · url-zip · pip · missing (a path that isn't there) ·
    unknown."""
    s = clean(source)
    if not s:
        return "unknown"
    p = Path(s).expanduser()
    try:
        if p.is_dir():
            return "folder"
        if p.is_file() and p.suffix.lower() == ".zip":
            return "zip"
    except OSError:
        pass
    if github(s):
        return "github"
    if s.startswith(("git+", "git@")) or (s.startswith(("https://", "http://")) and s.endswith(".git")) or (
            s.startswith(("https://", "http://")) and any(h in s for h in ("gitlab.com", "codeberg.org", "bitbucket.org"))):
        return "git"
    if s.startswith(("https://", "http://")):
        return "url-zip" if urllib.parse.urlparse(s).path.lower().endswith(".zip") else "unknown"
    if looks_like_path(s) or re.match(r"^[A-Za-z]:", s):
        return "missing"
    if _PIP_NAME.match(s):
        return "pip"
    return "unknown"


def kind_words(source: str, k: str) -> str:
    """Why a source can't be used at all, before anything is fetched."""
    s = clean(source)
    if k == "missing":
        return (f"There's no folder or zip file at {s}. Check the name (copy it again from the folder's address "
                "bar), then press Add again.")
    if not s:
        return "Say where the plug-in comes from first: a folder, a zip file or a GitHub link."
    return ("That isn't a folder, a zip file, a GitHub link or a package name, so there's nothing to add. "
            "Paste the plug-in's GitHub link (it starts with https://github.com/) or choose its folder.")


def cap(words: str) -> str:
    """"the zip file" → "The zip file"; a repository's own name (someone/tools) stays as it is."""
    return "The" + words[3:] if words.startswith("the ") else words


# -- running git -----------------------------------------------------------------------------------------------
def git_env() -> dict[str, str]:
    from ..harness.safeenv import clean_env

    env = clean_env()
    env.update({"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "GIT_ASKPASS": "", "SSH_ASKPASS": "",
                "GIT_LFS_SKIP_SMUDGE": "1"})
    return env


def have_git() -> bool:
    return shutil.which("git") is not None


def _quiet() -> dict[str, Any]:
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def git_words(out: str, where: str) -> str:
    """Git's own words, as what happened and what to do next."""
    low = (out or "").lower()
    if any(w in low for w in ("remote branch", "did not match any", "reference is not a tree", "unknown revision",
                              "couldn't find remote ref", "not our ref", "pathspec")):
        return (f"The version the link names isn't in {where} any more. Paste the repository's own link (without "
                "/tree/… on the end), or the newer link from its page.")
    if any(w in low for w in ("could not read username", "repository not found", "not found", "error: 403",
                              "returned error: 404", "authentication failed", "terminal prompts disabled")):
        return (f"{cap(where)} couldn't be found: it may have moved, been renamed, been deleted or be private. Open the "
                "link in your browser to check, then paste the address it shows now.")
    if "filename too long" in low or "path too long" in low:
        return (f"Some of {where}'s files have paths too long for Windows. Move the app's folder somewhere shorter "
                "or ask the plug-in's maker to shorten them.")
    if any(w in low for w in ("could not resolve host", "unable to access", "failed to connect", "timed out",
                              "rpc failed", "early eof", "connection reset", "connection was reset",
                              "unexpected disconnect", "the remote end hung up", "ssl", "proxy", "operation too slow")):
        return f"The download from {where} broke off or couldn't start. Check the internet connection and press Add again."
    if "no space left" in low or "disk full" in low:
        return "The disk is full. Free some space, then press Add again."
    return f"Downloading {where} with Git didn't work. Press Add again; if it keeps failing, More shows Git's own words."


def _network_trouble(out: str) -> bool:
    low = (out or "").lower()
    return any(w in low for w in ("could not resolve host", "failed to connect", "timed out", "rpc failed",
                                  "early eof", "connection reset", "connection was reset", "unexpected disconnect",
                                  "the remote end hung up", "operation too slow", "gnutls", "ssl"))


def run_git(runner: Runner, args: list[str], where: str, tracker: Any = None,
            sleep: Callable[[float], None] = time.sleep) -> str:
    """``git`` with logins off, long paths on, a time limit, UTF-8 output; tried once more when the network broke."""
    cmd = ["git", "-c", "core.longpaths=true", "-c", "advice.detachedHead=false", *args]
    for attempt in (1, 2):
        try:
            res = runner(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=git_env(),
                         timeout=GIT_SECONDS, stdin=subprocess.DEVNULL, **_quiet())
        except FileNotFoundError:
            raise SourceError("Adding this needs Git, and Git isn't on this computer. Install Git on the Tools page "
                              "(one tap), then press Add again.") from None
        except subprocess.TimeoutExpired:
            out, code = f"timed out after {GIT_SECONDS} seconds", -1
        except OSError as e:
            raise SourceError(os_words(e, "Git")) from None
        else:
            out = ((getattr(res, "stderr", "") or "") + "\n" + (getattr(res, "stdout", "") or "")).strip()
            code = getattr(res, "returncode", 1)
            if code == 0:
                return out
        if attempt == 1 and _network_trouble(out):
            if tracker is not None:
                tracker.set("retry")
            sleep(RETRY_WAIT)
            if tracker is not None:
                tracker.set("download", f"Downloading {where} again…")
            continue
        raise SourceError(git_words(out, where), detail=out)
    raise SourceError(git_words("", where))  # not reached


# -- downloading a zip -------------------------------------------------------------------------------------------
def _urlopen(url: str, timeout: float = 60) -> Any:
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": "darkness-harness-plugins"})
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - https only (checked by the caller)


def download(url: str, dest: Path, where: str, opener: Opener | None = None, tracker: Any = None,
             sleep: Callable[[float], None] = time.sleep) -> Path:
    """``url`` into ``dest`` (https only), counting bytes on the bar; a broken download is tried once more."""
    if not url.startswith("https://"):
        raise SourceError("Only https:// links can be downloaded. Copy the link again from the plug-in's page.")
    opener = opener or _urlopen
    last = ""
    for attempt in (1, 2):
        try:
            with opener(url) as r:
                status = getattr(r, "status", 200)
                if status and int(status) >= 400:
                    raise OSError(f"HTTP {status}")
                total = int((getattr(r, "headers", {}) or {}).get("Content-Length") or 0) or None
                if total and total > ZIP_MOST:
                    raise SourceError(f"{where} is {total // (1024 * 1024)} MB: far too big for a plug-in, so it "
                                      "wasn't downloaded.")
                got = 0
                dest.parent.mkdir(parents=True, exist_ok=True)
                with open(dest, "wb") as out:
                    while True:
                        chunk = r.read(CHUNK)
                        if not chunk:
                            break
                        got += len(chunk)
                        if got > ZIP_MOST:
                            raise SourceError(f"{where} is far too big for a plug-in, so it wasn't kept.")
                        out.write(chunk)
                        if tracker is not None:
                            tracker.bytes(got, total)
                if total and got != total:
                    raise OSError(f"only {got} of {total} bytes arrived")
                return dest
        except SourceError:
            raise
        except Exception as e:  # noqa: BLE001 - any network trouble: once more, then said plainly
            code = getattr(e, "code", None)
            if code in (404, 410, 451) or "404" in str(e)[:40]:
                raise SourceError(f"{cap(where)} couldn't be found: it may have moved, been renamed, been deleted or be "
                                  "private. Open its page in your browser to check, then paste the address it "
                                  "shows now.", detail=f"{type(e).__name__}: {e}") from None
            last = f"{type(e).__name__}: {e}"
            if attempt == 1:
                if tracker is not None:
                    tracker.set("retry")
                sleep(RETRY_WAIT)
                continue
    raise SourceError(f"The download of {where} broke off twice. Check the internet connection and press Add again.",
                      detail=last)


def _target(name: str, dest: Path) -> Path:
    n = name.replace("\\", "/")
    if n.startswith("/") or re.match(r"^[A-Za-z]:", n) or ".." in n.split("/"):
        raise SourceError("The zip has a file that would land outside its folder, so it was refused.")
    t = (dest / n).resolve()
    if dest.resolve() not in (t, *t.parents):
        raise SourceError("The zip has a file that would land outside its folder, so it was refused.")
    return t


def unzip(zip_path: Path, dest: Path) -> Path:
    """Unpack a zip safely; the folder holding its files (GitHub's zips put everything in one top folder)."""
    try:
        zf = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as e:
        raise SourceError("That isn't a whole zip file (it may not have finished downloading). Download it again, "
                          "then press Add again.", detail=str(e)) from None
    dest.mkdir(parents=True, exist_ok=True)
    with zf:
        infos = zf.infolist()
        total = 0
        for i in infos:
            _target(i.filename, dest)
            if stat.S_ISLNK(i.external_attr >> 16):
                raise SourceError("The zip has a link to somewhere else in it, so it was refused.")
            total += i.file_size
        if total > ZIP_MOST:
            raise SourceError("What's in the zip is far too big for a plug-in, so it wasn't unpacked.")
        if zf.testzip() is not None:
            raise SourceError("The zip file is damaged. Download it again, then press Add again.")
        for i in infos:
            t = _target(i.filename, dest)
            if i.is_dir():
                t.mkdir(parents=True, exist_ok=True)
                continue
            t.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(i) as src, open(t, "wb") as out:
                shutil.copyfileobj(src, out)
    tops = [p for p in dest.iterdir() if p.name not in ("__MACOSX",)]
    return tops[0] if len(tops) == 1 and tops[0].is_dir() else dest


def inside(base: Path, folder: str, where: str) -> Path:
    """The folder a link names inside what was downloaded."""
    if not folder:
        return base
    t = (base / folder).resolve()
    if base.resolve() not in (t, *t.parents) or not t.is_dir():
        raise SourceError(f"The folder {folder} isn't in {where} (it may have been moved). Paste the repository's "
                          "own link, or the folder's new link.")
    return t


# -- fetching --------------------------------------------------------------------------------------------------
def fetch_github(link: GitHubLink, tmp: Path, runner: Runner = subprocess.run, opener: Opener | None = None,
                 tracker: Any = None, sleep: Callable[[float], None] = time.sleep, commit: str = "") -> Path:
    """A GitHub repository (at ``commit``, or the link's branch) in ``tmp``: with Git when it's there, else GitHub's
    own zip. Returns the folder the link names."""
    where = link.label
    ref = commit or link.ref
    if tracker is not None:
        tracker.set("download", f"Downloading {where}…")
    if have_git():
        repo = tmp / "src"
        if commit or (ref and re.fullmatch(r"[0-9a-f]{7,40}", ref)):
            run_git(runner, ["clone", "--quiet", "--no-checkout", link.url, str(repo)], where, tracker, sleep)
            run_git(runner, ["-C", str(repo), "checkout", "--quiet", ref], where, tracker, sleep)
        else:
            run_git(runner, ["clone", "--quiet", "--depth", "1", *(["--branch", ref] if ref else []), link.url,
                             str(repo)], where, tracker, sleep)
        from ..core.files import remove_tree

        remove_tree(repo / ".git")
        return inside(repo, link.folder, where)
    z = download(GitHubLink(link.owner, link.repo, ref).zip_url(), tmp / "download.zip", where, opener, tracker, sleep)
    return inside(unzip(z, tmp / "unzipped"), link.folder, where)


def fetch_git(url: str, tmp: Path, runner: Runner = subprocess.run, tracker: Any = None,
              sleep: Callable[[float], None] = time.sleep, commit: str = "") -> Path:
    where = urllib.parse.urlparse(url[4:] if url.startswith("git+") else url).netloc or "the repository"
    url = url[4:] if url.startswith("git+") else url
    if tracker is not None:
        tracker.set("download", f"Downloading from {where}…")
    if not have_git():
        raise SourceError("Adding this needs Git, and Git isn't on this computer. Install Git on the Tools page "
                          "(one tap), then press Add again.")
    repo = tmp / "src"
    if commit:
        run_git(runner, ["clone", "--quiet", "--no-checkout", url, str(repo)], where, tracker, sleep)
        run_git(runner, ["-C", str(repo), "checkout", "--quiet", commit], where, tracker, sleep)
    else:
        run_git(runner, ["clone", "--quiet", "--depth", "1", url, str(repo)], where, tracker, sleep)
    from ..core.files import remove_tree

    remove_tree(repo / ".git")
    return repo


# -- what was fetched, when it isn't a plug-in ----------------------------------------------------------------
def not_a_plugin(folder: Path, where: str) -> str:
    """A plain sentence for a folder with no Darkness Harness plug-in in it: what it is, and where it goes."""
    folder = Path(folder)

    def has(pattern: str, most: int = 4000) -> list[Path]:
        out = []
        try:
            for i, p in enumerate(folder.rglob(pattern)):
                if i > most:
                    break
                if not any(part in (".git", "node_modules") for part in p.parts):
                    out.append(p)
        except OSError:
            pass
        return out

    skills = has("SKILL.md")
    if (folder / ".claude-plugin").is_dir() or has("plugin.json") and any(p.parent.name == ".claude-plugin"
                                                                          for p in has("plugin.json")):
        tail = (f" It holds {len(skills)} skill{'s' if len(skills) != 1 else ''}: you can add those one at a time "
                "under Plug-ins and skills → Skills.") if skills else ""
        return f"{where} is a plug-in for Claude Code, not for Darkness Harness, so it can't be added here.{tail}"
    if skills:
        return (f"{where} holds {len(skills)} skill{'s' if len(skills) != 1 else ''}, not a plug-in. Add a skill "
                "under Plug-ins and skills → Skills (choose its SKILL.md file).")
    pkg = folder / "package.json"
    if pkg.is_file():
        try:
            text = pkg.read_text(encoding="utf-8", errors="replace").lower()
        except OSError:
            text = ""
        if "modelcontextprotocol" in text or '"mcp' in text:
            return (f"{where} is a tool server (MCP), not a plug-in. Add it on the Tools page under Tool servers.")
    return (f"There's no Darkness Harness plug-in in {where}: a plug-in has a file called roundtable-plugin.toml. "
            "Check you have the right link, or make your own with Make a plug-in.")


# -- errors from this computer ------------------------------------------------------------------------------------
def os_words(e: BaseException, where: str = "") -> str:
    """An error from Windows or the disk as what happened and what to do next."""
    win = getattr(e, "winerror", None)
    no = getattr(e, "errno", None)
    name = getattr(e, "filename", None) or where or "a folder"
    if win == 32 or win == 33:
        return (f"A file in {name} is being used by another program (often a virus checker, or a build that is "
                "running). Wait a moment, close any running builds, then press Add again.")
    if win == 206 or no == errno.ENAMETOOLONG or win == 3 and len(str(name)) > 240:
        return ("A file path is too long for Windows (more than 260 characters). Move the plug-in to a shorter "
                "folder, like C:\\Plugins, and add it from there.")
    if win == 112 or no == errno.ENOSPC:
        return "The disk is full. Free some space, then press Add again."
    if no == errno.EROFS:
        return f"{name} is on a disk that can only be read. Choose a folder on a disk you can write to."
    if isinstance(e, PermissionError) or win == 5 or no in (errno.EACCES, errno.EPERM):
        return (f"Darkness Harness isn't allowed to change {name}. If the folder is read-only, untick Read-only in "
                "its Properties; if a virus checker blocked it, allow Darkness Harness there. Then press Add again.")
    if isinstance(e, FileNotFoundError):
        return f"{name} isn't there any more. Check it, then press Add again."
    return (f"Something on this computer stopped it ({getattr(e, 'strerror', '') or type(e).__name__}). "
            "Press Add again; if it keeps happening, restart the app.")
