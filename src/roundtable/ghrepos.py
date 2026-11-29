"""The owner's own GitHub projects in the harness (1.7.4): list them, fetch one, send the work back, get the latest.

The owner: "how do I add my GitHub projects or GitHub repos with projects that I want to work on into the harness?"

- ``list_repos(token)``: the owner's repositories through GitHub's API with the GitHub key saved in the app (Settings
  → Keys): name, private or public, last push, language, description. ``search(repos, text)`` narrows them.
- ``clone(full, dest, token, progress)``: ``git clone`` from github.com into the projects folder, with a bar
  (``progress`` gets ``{phase, pct, words}``, the install bar's shape, 1.6.2). The project then opens in repository
  mode (harness/repostage.py): its own branch, never main.
- ``send(root, token, confirmed)``: "Send to GitHub" – push the project's own branch (never main or master, never
  forced) and open a pull request, asking first the first time for each project. The link is kept on the project.
- ``get_latest(root, token)``: "Get the latest from GitHub" – fetch the base branch, move this PC's copy of it on
  (only forwards), then merge it into the work branch (never a rebase). A clash puts nothing in and says so plainly.

The key: only from the key store (``automation.github_token``). Git gets it through an askpass helper that reads it
from the git process's own memory (its environment), never in the address, a file, the command line or a log;
saved logins are switched off for these commands, so git never stores it either. Fetches and pushes go only to
github.com (``GIT_BASE``); the API only to api.github.com (``API``). Tests point both at stand-ins.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .core import secrets as vault

GIT_BASE = "https://github.com"   # every clone, fetch and push goes here, nowhere else
API = "https://api.github.com"
PROTECTED = ("main", "master")
SECRET_ENV = "DH_GITHUB_SECRET"   # the askpass helper's one input: in git's own environment only
vault.remember_name(SECRET_ENV)
IDENT = ("-c", "user.name=agent-harness", "-c", "user.email=harness@localhost", "-c", "commit.gpgsign=false")
_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
TOKEN_HELP = ("Make a fine-grained token on GitHub: Repository access – the repositories you choose; Permissions – "
              "Contents and Pull requests, read and write. Paste it here.")
TOKEN_PAGE = "https://github.com/settings/personal-access-tokens/new"


class RepoError(ValueError):
    """Something the owner can act on; the words say what to do next."""


# -- names and addresses ------------------------------------------------------------------------------------------
def valid_name(full: str) -> bool:
    full = str(full or "")
    return bool(_NAME.match(full)) and ".." not in full and not full.endswith((".", "/"))


def remote_url(full: str) -> str:
    """The plain https address of a repository on GitHub: never a name or a key in it."""
    if not valid_name(full):
        raise RepoError(f"“{full}” isn't a GitHub repository name. It looks like owner/name.")
    return f"{GIT_BASE.rstrip('/')}/{full}.git"


def github_name(url: str | None) -> str | None:
    """owner/name of a GitHub address (https or git@github.com:), else None: another host isn't GitHub."""
    u = str(url or "").strip()
    if not u:
        return None
    rest = None
    base = GIT_BASE.rstrip("/") + "/"
    for prefix in (base, "https://github.com/", "http://github.com/", "ssh://git@github.com/", "git@github.com:"):
        if u.lower().startswith(prefix.lower()):
            rest = u[len(prefix):]
            break
    if rest is None:
        return None
    rest = rest.split("?")[0].rstrip("/").removesuffix(".git")
    if "@" in rest:
        return None
    return rest if valid_name(rest) else None


def scrub(text: str, token: str | None = None) -> str:
    """Any key the harness holds hidden from words that are shown or kept."""
    out = str(text or "")
    for v in [token or "", *vault.values()]:
        if v and len(v) >= 6:
            out = out.replace(v, "***")
    return re.sub(r"(https?://)[^/@\s]+@", r"\1", out)  # a login in an address (never ours) is dropped too


def token() -> str | None:
    from .automation import github_token

    return github_token()


# -- the API ------------------------------------------------------------------------------------------------------
def _call(method: str, path: str, tok: str | None, body: dict[str, Any] | None = None) -> tuple[int, Any]:
    url = path if path.startswith(("http://", "https://")) else f"{API}{path}"
    if not url.startswith(API.rstrip("/") + "/"):
        raise RepoError("The harness only talks to GitHub here.")
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "darkness-harness"}
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read(8_000_000)
            return r.status, json.loads(raw or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except ValueError:
            return e.code, None
    except (urllib.error.URLError, OSError) as e:
        raise RepoError(f"GitHub couldn't be reached ({getattr(e, 'reason', e)}). Check you're online, then try "
                        "again.") from None


def _check(status: int, what: str) -> None:
    if status < 300:
        return
    if status == 401:
        raise RepoError("GitHub didn't accept your GitHub key. Add a new one (Settings → Keys → GitHub), then try "
                        "again.")
    if status == 403:
        raise RepoError(f"Your GitHub key isn't allowed to {what}. Give it Contents and Pull requests: read and "
                        "write for this repository on GitHub, or add a new key in Settings → Keys.")
    if status == 404:
        raise RepoError(f"GitHub can't find that, or your GitHub key can't see it ({what}). Give the key that "
                        "repository on GitHub, then try again.")
    raise RepoError(f"GitHub said no (error {status}) when asked to {what}. Try again in a few minutes.")


def _repo_view(r: dict[str, Any]) -> dict[str, Any]:
    return {"full_name": r.get("full_name") or "", "name": r.get("name") or "",
            "owner": (r.get("owner") or {}).get("login") or "", "private": bool(r.get("private")),
            "pushed_at": r.get("pushed_at") or "", "language": r.get("language") or "",
            "description": (r.get("description") or "")[:300], "default_branch": r.get("default_branch") or "main",
            "archived": bool(r.get("archived")), "fork": bool(r.get("fork"))}


def list_repos(tok: str | None, pages: int = 5) -> list[dict[str, Any]]:
    """The owner's repositories, the latest pushed first (their own, shared with them and their organisations')."""
    if not tok:
        raise RepoError("Add your GitHub key first (Settings → Keys → GitHub).")
    out: list[dict[str, Any]] = []
    for page in range(1, pages + 1):
        q = urllib.parse.urlencode({"per_page": 100, "page": page, "sort": "pushed",
                                    "affiliation": "owner,collaborator,organization_member"})
        status, data = _call("GET", f"/user/repos?{q}", tok)
        _check(status, "list your repositories")
        batch = [_repo_view(r) for r in (data or []) if isinstance(r, dict)]
        out += [r for r in batch if valid_name(r["full_name"])]
        if len(batch) < 100:
            break
    out.sort(key=lambda r: r["pushed_at"], reverse=True)
    return out


def search(repos: list[dict[str, Any]], text: str) -> list[dict[str, Any]]:
    """The repositories whose name, description or language has every word typed."""
    words = [w for w in re.findall(r"\w+", (text or "").lower()) if w]
    if not words:
        return list(repos)

    def hay(r):
        return " ".join([r["full_name"], r["description"], r["language"]]).lower()

    return [r for r in repos if all(w in hay(r) for w in words)]


# -- git, with the key handed over safely ------------------------------------------------------------------------
_ASKPASS = """#!/bin/sh
# Darkness Harness: answers git's login question from git's own memory. No key is kept in this file.
case "$1" in
  Username*|username*) echo "x-access-token" ;;
  *) printf '%s\\n' "$DH_GITHUB_SECRET" ;;
esac
"""
# Windows can't start a "#!/bin/sh" file by itself (git and the tests start the helper directly): a .cmd there.
# A GitHub key is letters, digits and underscores only, so echo prints it as it is.
_ASKPASS_CMD = (
    "@echo off\r\n"
    "rem Darkness Harness: answers git's login question from git's own memory. No key is kept in this file.\r\n"
    'set "q=%~1"\r\n'
    'if /i "%q:~0,8%"=="Username" (echo x-access-token) else (echo(%DH_GITHUB_SECRET%)\r\n'
)


class _Login:
    """A short-lived askpass helper (no key inside it) and git's environment: the key in memory only, saved logins
    and prompts off. Removed afterwards."""

    def __init__(self, tok: str | None):
        self.tok = tok
        self.dir: str | None = None

    def __enter__(self) -> dict[str, str]:
        from .harness.safeenv import NO_GIT_LOGIN, clean_env

        env = clean_env()
        env.update(NO_GIT_LOGIN)  # credential.helper empty: git neither uses nor stores a saved login
        env["GIT_TERMINAL_PROMPT"] = "0"
        if self.tok:
            self.dir = tempfile.mkdtemp(prefix="dh-askpass-")
            if os.name == "nt":
                p = Path(self.dir) / "askpass.cmd"
                p.write_text(_ASKPASS_CMD, encoding="ascii", newline="")
            else:
                p = Path(self.dir) / "askpass.sh"
                p.write_text(_ASKPASS, encoding="utf-8", newline="\n")
            p.chmod(0o700)
            env["GIT_ASKPASS"] = str(p)
            env[SECRET_ENV] = self.tok
        return env

    def __exit__(self, *exc) -> None:
        if self.dir:
            shutil.rmtree(self.dir, ignore_errors=True)


def _git(root: Path | None, *args: str, tok: str | None = None, ident: bool = False,
         on_text: Callable[[str], None] | None = None, timeout: float = 900) -> tuple[int, str]:
    """Run git; (exit code, its words with any key hidden). ``on_text`` gets each piece of output as it comes."""
    argv = ["git", *(IDENT if ident else ()), *args]
    with _Login(tok) as env:
        try:
            proc = subprocess.Popen(argv, cwd=str(root) if root else None, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env)
        except OSError:
            raise RepoError("Git isn't on this computer. Install it from the Tools page, then try again.") from None
        chunks: list[str] = []
        buf = b""
        timer = threading.Timer(timeout, proc.kill)
        timer.start()
        try:
            assert proc.stdout is not None
            while True:
                b = proc.stdout.read1(4096) if hasattr(proc.stdout, "read1") else proc.stdout.read(4096)
                if not b:
                    break
                buf += b
                *parts, buf = re.split(rb"[\r\n]", buf)
                for raw in parts:
                    line = scrub(raw.decode("utf-8", "replace"), tok).strip()
                    if line:
                        chunks.append(line)
                        if on_text:
                            on_text(line)
            if buf.strip():
                chunks.append(scrub(buf.decode("utf-8", "replace"), tok).strip())
            code = proc.wait()
        finally:
            timer.cancel()
    return code, "\n".join(chunks)


def _out(root: Path, *args: str) -> tuple[int, str]:
    from .harness.safeenv import NO_GIT_LOGIN, clean_env

    env = clean_env()
    env.update(NO_GIT_LOGIN)
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=env)
    return r.returncode, (r.stdout or r.stderr).strip()


# -- fetching a repository onto this PC ---------------------------------------------------------------------------
_PROGRESS = re.compile(r"(Counting objects|Compressing objects|Receiving objects|Resolving deltas|Updating files)"
                       r":\s+(\d{1,3})%")
_STEP_WORDS = {"Counting objects": "Asking GitHub for the files", "Compressing objects": "GitHub is packing the files",
               "Receiving objects": "Downloading the files", "Resolving deltas": "Putting the files together",
               "Updating files": "Writing the files"}
_STEP_SPAN = {"Counting objects": (0, 5), "Compressing objects": (5, 10), "Receiving objects": (10, 80),
              "Resolving deltas": (80, 95), "Updating files": (95, 100)}


def progress_of(line: str) -> dict[str, Any] | None:
    """One line of ``git clone --progress`` as the install bar's {phase, pct, words}, or None."""
    m = _PROGRESS.search(line or "")
    if not m:
        return None
    step, pct = m.group(1), int(m.group(2))
    lo, hi = _STEP_SPAN[step]
    whole = int(lo + (hi - lo) * pct / 100)
    return {"phase": "download", "pct": whole, "done": None, "total": None,
            "words": f"{_STEP_WORDS[step]} ({whole} %)"}


def clone_target(projects_dir: Path, full: str) -> tuple[Path, bool]:
    """Where a repository goes in the projects folder, and whether it's already there (the same repository)."""
    name = full.split("/")[-1]
    for i in range(1, 50):
        p = projects_dir / (name if i == 1 else f"{name}-{i}")
        if not p.exists():
            return p, False
        if (p / ".git").exists():
            code, url = _out(p, "remote", "get-url", "origin")
            if code == 0 and github_name(url) == full:
                return p, True
    raise RepoError(f"There are too many folders called {name} in your projects folder. Tidy some away first.")


def clone(full: str, dest: Path, tok: str | None,
          progress: Callable[[dict[str, Any]], None] | None = None) -> dict[str, Any]:
    """Fetch owner/name from GitHub into ``dest``. The key (if any) is never written: the clone's own address has
    no login in it, and git keeps no saved login."""
    url = remote_url(full)
    kept = None  # the idea's pictures, put in the project's own .harness folder before the fetch: moved back after
    if dest.exists():
        names = [p.name for p in dest.iterdir()]
        if names and names != [".harness"]:
            raise RepoError(f"{dest.name} already has files in it. Choose another repository or tidy that folder first.")
        if names:
            kept = Path(tempfile.mkdtemp(prefix="dh-clone-")) / ".harness"
            shutil.move(str(dest / ".harness"), str(kept))
        dest.rmdir()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if progress:
        progress({"phase": "start", "pct": None, "words": f"Fetching {full} from GitHub…"})
    last: dict[str, Any] = {}

    def seen(line: str) -> None:
        p = progress_of(line)
        if p and progress and p != last.get("p"):
            last["p"] = p
            progress(p)

    code, text = _git(None, "clone", "--progress", "--", url, str(dest), tok=tok, on_text=seen)
    if kept is not None:
        dest.mkdir(parents=True, exist_ok=True)
        shutil.move(str(kept), str(dest / ".harness"))
        shutil.rmtree(kept.parent, ignore_errors=True)
    if code != 0:
        shutil.rmtree(dest, ignore_errors=True)
        low = text.lower()
        if "not found" in low or "authentication" in low or "could not read username" in low or "403" in low:
            raise RepoError(f"GitHub wouldn't give {full} to the harness. If it's private, check your GitHub key can "
                            "read it (Settings → Keys → GitHub), then try again.")
        raise RepoError(f"{full} couldn't be fetched: {text.splitlines()[-1] if text else 'git stopped'}. Check you're "
                        "online, then try again.")
    if progress:
        progress({"phase": "done", "pct": 100, "words": "Fetched"})
    _, branch = _out(dest, "symbolic-ref", "--short", "-q", "HEAD")
    return {"path": str(dest), "repo": full, "branch": branch}


def check_folder(path: str) -> dict[str, Any]:
    """A folder on this PC the owner picked: a git repository with at least one commit, not a project yet."""
    p = Path(str(path or "").strip().strip('"')).expanduser()
    if not str(path or "").strip():
        raise RepoError("Choose a folder first, or type where it is.")
    if not p.is_absolute():
        raise RepoError("Type the whole address of the folder, like C:\\Users\\you\\my-app.")
    if not p.is_dir():
        raise RepoError(f"There's no folder at {p}. Check the address, then try again.")
    if not (p / ".git").exists():
        raise RepoError(f"{p.name} isn't a git repository yet, so the harness couldn't keep its work apart. Start a new "
                        "project for it instead, or choose the folder that has the .git folder in it.")
    code, _ = _out(p, "rev-parse", "--verify", "-q", "HEAD")
    if code != 0:
        raise RepoError(f"{p.name} has no saved work yet (no commits). Make a first commit there, or start a new "
                        "project instead.")
    if (p / ".harness" / "project.json").exists():
        raise RepoError(f"{p.name} is already a project. Open it from Projects and give it a new goal there.")
    _, url = _out(p, "remote", "get-url", "origin")
    _, branch = _out(p, "symbolic-ref", "--short", "-q", "HEAD")
    return {"path": str(p.resolve()), "name": p.name, "github": github_name(url), "branch": branch}


# -- a project's repository ---------------------------------------------------------------------------------------
def info(root: Path, meta: dict[str, Any]) -> dict[str, Any] | None:
    """What the project's page shows about its repository, or None when it isn't one."""
    repo = meta.get("repository")
    if not repo:
        return None
    full = repo.get("github")
    if not full:
        _, url = _out(root, "remote", "get-url", "origin")
        full = github_name(url)
    base = repo.get("start_branch") or ""
    branch = repo.get("branch") or ""
    ahead = 0
    if branch and base:
        code, n = _out(root, "rev-list", "--count", f"refs/heads/{base}..refs/heads/{branch}")
        ahead = int(n) if code == 0 and n.isdigit() else 0
    pr = repo.get("pull_request") or None
    return {"github": full, "address": f"github.com/{full}" if full else "", "branch": branch, "base": base,
            "ahead": ahead, "pull_request": pr, "asked_before_sending": bool(repo.get("send_ok")),
            "can_send": bool(full and branch and branch not in PROTECTED and branch != base),
            "can_update": bool(full and base)}


def _save_repo(project, **changes: Any) -> None:
    meta = project.meta()
    meta.setdefault("repository", {}).update(changes)
    project.save_meta(meta)


ASK_SEND = "Send your changes to GitHub as a pull request?"


def send_check(project, confirmed: bool = False) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Everything Send to GitHub checks before it touches anything: (the repository's view, a confirm card or None).
    Raises RepoError with what to do when it can't send."""
    root = Path(project.root)
    v = info(root, project.meta())
    if not v:
        raise RepoError("This project isn't in a git repository, so there's nothing to send to GitHub.")
    if not v["github"]:
        raise RepoError("This project's repository isn't on GitHub, so there's nowhere to send it.")
    branch, base = v["branch"], v["base"]
    if not v["can_send"]:
        if not branch:
            raise RepoError("Nothing to send yet: the builders haven't changed anything.")
        raise RepoError(f"The harness never sends {branch}: its work goes on a branch of its own.")
    if not v["ahead"] and not v["pull_request"]:
        raise RepoError(f"Nothing to send yet: {branch} has nothing that {base} hasn't.")
    if not v["asked_before_sending"] and not confirmed:
        return v, {"confirm": ASK_SEND,
                   "detail": f"Your changes go to GitHub on their own branch ({branch}); {base} isn't touched. You "
                             "look at them there and merge them when you're happy.",
                   "yes": "Send them", "no": "Not now"}
    return v, None


def send(project, tok: str | None, confirmed: bool = False, title: str = "", body: str = "") -> dict[str, Any]:
    """Push the project's own branch and open a pull request (or bring an open one up to date). Never main or master,
    never forced; the first time for each project it asks first ({"confirm": ...})."""
    root = Path(project.root)
    meta = project.meta()
    v, ask = send_check(project, confirmed)
    if ask:
        return ask
    branch, base = v["branch"], v["base"]
    if not tok:
        raise RepoError("Add your GitHub key first (Settings → Keys → GitHub): it needs Contents and Pull requests, "
                        "read and write.")
    _save_repo(project, send_ok=True)
    code, text = _git(root, "push", "--porcelain", "--", remote_url(v["github"]),
                      f"refs/heads/{branch}:refs/heads/{branch}", tok=tok)
    if code != 0:
        low = text.lower()
        if "rejected" in low or "non-fast-forward" in low or "fetch first" in low:
            raise RepoError(f"GitHub's copy of {branch} has changes this PC doesn't. Tap Get the latest from GitHub "
                            "first, then send again. Nothing was overwritten.")
        if "403" in low or "denied" in low or "authentication" in low:
            raise RepoError("GitHub didn't let your key send changes. Give it Contents: read and write for this "
                            "repository on GitHub, or add a new key in Settings → Keys.")
        raise RepoError(f"Sending didn't work: {text.splitlines()[-1] if text else 'git stopped'}. Try again in a few "
                        "minutes.")
    full = v["github"]
    pr = v["pull_request"]
    if pr and pr.get("number"):
        status, data = _call("GET", f"/repos/{full}/pulls/{int(pr['number'])}", tok)
        if status < 300 and isinstance(data, dict) and data.get("state") == "open":
            return {"ok": True, "pull_request": pr, "reply": "Sent: the pull request on GitHub has your newest changes."}
    goal = ((meta.get("goals") or [""])[0] or "Changes from the harness").strip().splitlines()[0]
    status, data = _call("POST", f"/repos/{full}/pulls", tok, {
        "title": (title or goal)[:120], "head": branch, "base": base,
        "body": body or _pr_body(project)})
    if status == 422:  # one is already open for this branch
        owner = full.split("/")[0]
        q = urllib.parse.urlencode({"head": f"{owner}:{branch}", "state": "open"})
        status, found = _call("GET", f"/repos/{full}/pulls?{q}", tok)
        _check(status, "find the pull request")
        data = (found or [None])[0] if isinstance(found, list) else None
        if not data:
            raise RepoError(f"GitHub wouldn't open a pull request from {branch} into {base}. Check {base} exists on "
                            "GitHub, then try again.")
    else:
        _check(status, "open a pull request")
    pr = {"url": data.get("html_url") or "", "number": data.get("number"), "base": base}
    _save_repo(project, pull_request=pr)
    return {"ok": True, "pull_request": pr, "reply": "Sent: your changes are a pull request on GitHub."}


def _pr_body(project) -> str:
    done = [t.title for t in project.tasks() if t.status == "done"]
    lines = ["Made with Darkness Harness on its own branch. Look it over and merge it when you're happy.", ""]
    if done:
        lines += ["What was done:", *[f"- {t}" for t in done[:40]]]
    return "\n".join(lines)


def get_latest(project, tok: str | None) -> dict[str, Any]:
    """Fetch the base branch from GitHub, move this PC's copy of it forwards, then merge it into the work branch.
    Never a rebase, never a forced move; on a clash nothing is put in and the reply says so ({"conflict": [...]})."""
    root = Path(project.root)
    v = info(root, project.meta())
    if not v or not v["github"]:
        raise RepoError("This project's repository isn't on GitHub, so there's nothing to get.")
    base, work = v["base"], v["branch"]
    if not base:
        raise RepoError("The harness doesn't know which branch this project started from, so it can't get the "
                        "latest. Ask in the project's chat.")
    code, text = _git(root, "fetch", "--no-tags", "--", remote_url(v["github"]), f"refs/heads/{base}", tok=tok)
    if code != 0:
        raise RepoError(f"GitHub didn't send the latest {base}: {text.splitlines()[-1] if text else 'git stopped'}. "
                        "Check you're online and your key can read it, then try again.")
    _, new = _out(root, "rev-parse", "FETCH_HEAD")
    _, current = _out(root, "symbolic-ref", "--short", "-q", "HEAD")
    _, old = _out(root, "rev-parse", "--verify", "-q", f"refs/heads/{base}")
    if old and old != new:
        if _out(root, "merge-base", "--is-ancestor", old, new)[0] == 0:
            if current == base:
                if _dirty(root):
                    return _card("Some changes on this PC aren't saved yet, so nothing was brought in. Wait for the "
                                 "builders to finish, then try again.")
                c, t = _out(root, "merge", "--ff-only", new)
                if c != 0:
                    return _card(f"{base} couldn't be moved on ({t.splitlines()[-1] if t else 'git stopped'}).")
            else:
                _out(root, "update-ref", f"refs/heads/{base}", new, old)
        elif _out(root, "merge-base", "--is-ancestor", new, old)[0] != 0:
            return _card(f"This PC's copy of {base} has changes GitHub doesn't, so nothing was changed. Send them to "
                         "GitHub yourself, or ask in the project's chat.")
    elif not old:
        _out(root, "update-ref", f"refs/heads/{base}", new)
    remote_ref = f"refs/remotes/origin/{base}"
    if _out(root, "rev-parse", "--verify", "-q", remote_ref)[0] == 0 or _out(root, "remote")[1]:
        _out(root, "update-ref", remote_ref, new)
    behind = 0 if old == new else int((_out(root, "rev-list", "--count", f"{old}..{new}")[1] or "0") if old else 0)
    if not work or _out(root, "rev-parse", "--verify", "-q", f"refs/heads/{work}")[0] != 0:
        return {"ok": True, "reply": f"Up to date: you have GitHub's latest {base}."
                if not behind else f"Got the latest {base} from GitHub ({behind} new change{'s' if behind != 1 else ''})."}
    if _out(root, "merge-base", "--is-ancestor", f"refs/heads/{base}", f"refs/heads/{work}")[0] == 0:
        return {"ok": True, "reply": f"Up to date: the work already has GitHub's latest {base}."}
    if current != work:
        return _card(f"The app isn't on the harness's branch ({work}) right now, so nothing was brought in. Switch "
                     f"back to {work}, then try again.")
    if _dirty(root):
        return _card("Some changes on this PC aren't saved yet, so nothing was brought in. Wait for the builders to "
                     "finish, then try again.")
    c, t = _git(root, "merge", "--no-ff", "--no-edit", "-m", f"Bring in the latest {base} from GitHub",
                f"refs/heads/{base}", ident=True)
    if c != 0:
        _, clashes = _out(root, "diff", "--name-only", "--diff-filter=U")
        _out(root, "merge", "--abort")
        files = [x for x in clashes.splitlines() if x.strip()]
        return {"ok": False, "conflict": files, "title": "GitHub's newer version clashes with the work here",
                "reply": (f"Both changed the same lines in {len(files) or 'some'} file{'s' if len(files) != 1 else ''}, "
                          "so nothing was brought in and nothing was lost. Ask the builders to bring it in and sort the "
                          "clash, or try again later."),
                "files": files, "base": base, "branch": work}
    return {"ok": True, "reply": f"Got the latest {base} from GitHub and brought it into the work."}


def _dirty(root: Path) -> bool:
    return bool(_out(root, "status", "--porcelain", "--untracked-files=no")[1])


def _card(words: str) -> dict[str, Any]:
    return {"ok": False, "reply": words, "title": "Nothing was brought in"}


def clash_goal(r: dict[str, Any]) -> str:
    """The goal for "Ask the builders to sort it": merge the latest base into the work branch and fix the clashes."""
    files = ", ".join(r.get("files") or []) or "the files git names"
    return (f"Bring the latest {r.get('base') or 'base branch'} from GitHub into this branch with a merge (never a "
            f"rebase), keeping both sides' changes, and fix the clashes in: {files}. Then run the checks.")


def env_has_secret(env: dict[str, str], tok: str) -> list[str]:
    """For the tests: the names in an environment whose value is the key (only the askpass input may be)."""
    return [k for k, v in env.items() if tok and v == tok]


def no_key_in(folder: Path, tok: str) -> bool:
    """For the tests and a check after a clone: the key isn't written anywhere in the folder."""
    needle = tok.encode()
    for dirpath, _dirs, files in os.walk(folder):
        for f in files:
            try:
                if needle in (Path(dirpath) / f).read_bytes():
                    return False
            except OSError:
                continue
    return True
