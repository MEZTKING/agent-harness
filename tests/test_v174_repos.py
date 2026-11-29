"""The owner's own GitHub projects (1.7.4, ghrepos.py, ui/reposapi.py): the list through a stand-in GitHub API, a
clone from a local bare repository standing in for github.com, the key never written, the branch rules, Send to
GitHub making a pull request, Get the latest, the clash card and the folder picker's fallback. Every repository
and name here is made up."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from roundtable import asks as asklib
from roundtable import ghrepos
from roundtable.core import secrets as vault
from roundtable.harness.orchestrator import HarnessError, Project
from roundtable.providers.scripted import reply  # noqa: F401 - the scripted world

from .test_harness import Brain, make

KEY = "made-up-github-key-1234567890"
OWNER = "maker-test"
PLAN = [{"id": "T1", "title": "fix the greeting", "role": "coder", "description": "create hello.py",
         "acceptance": "hello.py prints hi", "depends_on": []}]


def git(root, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                           *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


# -- the stand-ins -----------------------------------------------------------------------------------------------
class StandIn:
    """A stand-in for api.github.com: the repository list, pull requests; it keeps every request it got."""

    def __init__(self):
        self.seen: list[dict] = []
        self.pulls: list[dict] = []
        self.repos = [
            {"full_name": f"{OWNER}/bakery-site", "name": "bakery-site", "owner": {"login": OWNER}, "private": True,
             "pushed_at": "2026-11-20T10:00:00Z", "language": "JavaScript", "description": "Opening hours and a menu",
             "default_branch": "main"},
            {"full_name": f"{OWNER}/pixel-quest", "name": "pixel-quest", "owner": {"login": OWNER}, "private": False,
             "pushed_at": "2026-11-28T10:00:00Z", "language": "GDScript", "description": "A small made-up game",
             "default_branch": "main"},
        ]
        world = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, data):
                raw = json.dumps(data).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _seen(self, body=None):
                world.seen.append({"method": self.command, "path": self.path,
                                   "auth": self.headers.get("Authorization"), "body": body})

            def do_GET(self):
                self._seen()
                if self.headers.get("Authorization") != f"Bearer {KEY}":
                    return self._send(401, {"message": "Bad credentials"})
                if self.path.startswith("/user/repos"):
                    return self._send(200, world.repos)
                if "/pulls" in self.path:
                    num = self.path.rstrip("/").split("/")[-1]
                    if num.isdigit():
                        pr = next((p for p in world.pulls if str(p["number"]) == num), None)
                        return self._send(200 if pr else 404, pr or {})
                    return self._send(200, [p for p in world.pulls if p["state"] == "open"])
                return self._send(404, {})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                self._seen(body)
                if self.path.endswith("/pulls"):
                    if any(p["head"] == body["head"] and p["state"] == "open" for p in world.pulls):
                        return self._send(422, {"message": "A pull request already exists"})
                    n = len(world.pulls) + 1
                    pr = {"number": n, "state": "open", "head": body["head"], "base": body["base"],
                          "html_url": f"https://github.com/{OWNER}/bakery-site/pull/{n}", "title": body["title"]}
                    world.pulls.append(pr)
                    return self._send(201, pr)
                return self._send(404, {})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"


@pytest.fixture
def gh(tmp_path, monkeypatch):
    """The stand-in API, a "github.com" made of local bare repositories, and the key in the key store's memory."""
    api = StandIn()
    remotes = tmp_path / "remotes"
    (remotes / OWNER).mkdir(parents=True)
    monkeypatch.setattr(ghrepos, "API", api.url)
    monkeypatch.setattr(ghrepos, "GIT_BASE", remotes.as_uri())
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    vault.put("ROUNDTABLE_GITHUB_TOKEN", KEY)
    # one made-up app on "GitHub": main with one commit
    seed = tmp_path / "seed"
    seed.mkdir()
    git(seed, "init", "-q")
    git(seed, "checkout", "-q", "-b", "main")
    (seed / "app.py").write_text("print('old')\n", encoding="utf-8")
    git(seed, "add", "-A")
    git(seed, "commit", "-q", "-m", "first")
    bare = remotes / OWNER / "bakery-site.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(seed), str(bare)], check=True)
    yield {"api": api, "remotes": remotes, "bare": bare, "seed": seed, "tmp": tmp_path}
    vault.put("ROUNDTABLE_GITHUB_TOKEN", None)
    api.server.shutdown()


def push_to_github(gh, filename, text, message="on GitHub"):
    """Someone changes main on "GitHub" (the bare repository)."""
    seed = gh["seed"]
    git(seed, "pull", "-q", str(gh["bare"]), "main")
    (seed / filename).write_text(text, encoding="utf-8")
    git(seed, "add", "-A")
    git(seed, "commit", "-q", "-m", message)
    git(seed, "push", "-q", str(gh["bare"]), "main")


def project_from_github(gh, monkeypatch=None):
    """Fetched into tmp/proj (where make() puts the project), started, one task built on its own branch."""
    dest = gh["tmp"] / "proj"
    ghrepos.clone(f"{OWNER}/bakery-site", dest, ghrepos.token())
    orch, *_ = make(gh["tmp"], brain=Brain(plan=PLAN))
    orch.start("Fix the greeting")
    assert orch.run() == "done"
    return orch


# -- the list ----------------------------------------------------------------------------------------------------
def test_the_list_comes_from_github_with_the_saved_key_newest_first(gh):
    repos = ghrepos.list_repos(ghrepos.token())
    assert [r["full_name"] for r in repos] == [f"{OWNER}/pixel-quest", f"{OWNER}/bakery-site"]
    r = repos[1]
    assert r["private"] and r["language"] == "JavaScript" and r["description"] == "Opening hours and a menu"
    assert gh["api"].seen[0]["auth"] == f"Bearer {KEY}" and "sort=pushed" in gh["api"].seen[0]["path"]
    assert [x["name"] for x in ghrepos.search(repos, "menu")] == ["bakery-site"]
    assert [x["name"] for x in ghrepos.search(repos, "gdscript game")] == ["pixel-quest"]


def test_without_a_key_the_list_says_add_one_and_a_wrong_key_says_so(gh):
    with pytest.raises(ghrepos.RepoError, match="Add your GitHub key"):
        ghrepos.list_repos(None)
    with pytest.raises(ghrepos.RepoError, match="didn't accept your GitHub key"):
        ghrepos.list_repos("made-up-wrong-key-000")


def test_only_github_and_its_api_are_reached(gh, monkeypatch):
    with pytest.raises(ghrepos.RepoError):
        ghrepos._call("GET", "https://example.com/user/repos", KEY)
    monkeypatch.setattr(ghrepos, "GIT_BASE", "https://github.com")
    assert ghrepos.remote_url("a-b/c.d") == "https://github.com/a-b/c.d.git"
    for bad in ("a/../b", "a", "a/b/c", "https://evil.example/a/b", "a/b;rm"):
        with pytest.raises(ghrepos.RepoError):
            ghrepos.remote_url(bad)
    assert ghrepos.github_name("git@github.com:a/b.git") == "a/b"
    assert ghrepos.github_name("https://github.com/a/b") == "a/b"
    assert ghrepos.github_name("https://gitlab.com/a/b.git") is None
    assert ghrepos.github_name("https://x:y@github.com/a/b.git") is None or "@" not in ghrepos.github_name(
        "https://x:y@github.com/a/b.git")


# -- the clone, and the key never written -----------------------------------------------------------------------
def test_a_clone_lands_in_the_projects_folder_with_a_bar_and_no_key_anywhere(gh, monkeypatch):
    seen_argv, seen_env = [], []
    real = subprocess.Popen

    def spy(argv, *a, **k):
        seen_argv.append(list(argv))
        seen_env.append(dict(k.get("env") or {}))
        return real(argv, *a, **k)

    monkeypatch.setattr(ghrepos.subprocess, "Popen", spy)
    bars = []
    dest, there = ghrepos.clone_target(gh["tmp"] / "projects", f"{OWNER}/bakery-site")
    assert dest.name == "bakery-site" and not there
    r = ghrepos.clone(f"{OWNER}/bakery-site", dest, KEY, progress=bars.append)
    assert (dest / "app.py").read_text(encoding="utf-8") == "print('old')\n" and r["branch"] == "main"
    assert bars[0]["phase"] == "start" and bars[-1] == {"phase": "done", "pct": 100, "words": "Fetched"}
    assert not any(KEY in " ".join(a) for a in seen_argv)  # never on the command line
    assert ghrepos.no_key_in(dest, KEY)  # never in .git/config or any file
    assert all(ghrepos.env_has_secret(e, KEY) in ([], [ghrepos.SECRET_ENV]) for e in seen_env)
    assert any(e.get("GIT_CONFIG_KEY_0") == "credential.helper" and e.get("GIT_CONFIG_VALUE_0") == ""
               for e in seen_env)  # git neither uses nor stores a saved login
    helper = Path(seen_env[0]["GIT_ASKPASS"])
    assert not helper.exists()  # the helper is gone afterwards
    assert ghrepos.github_name(git(dest, "remote", "get-url", "origin")) == f"{OWNER}/bakery-site"
    again, there = ghrepos.clone_target(gh["tmp"] / "projects", f"{OWNER}/bakery-site")
    assert again == dest and there  # the same repository: that copy is used


def test_the_askpass_helper_has_no_key_and_answers_from_memory(tmp_path):
    with ghrepos._Login(KEY) as env:
        script = Path(env["GIT_ASKPASS"])
        assert KEY not in script.read_text(encoding="utf-8")
        user = subprocess.run([str(script), "Username for 'https://github.com': "], env=env, capture_output=True,
                              text=True).stdout.strip()
        pw = subprocess.run([str(script), "Password for 'https://x-access-token@github.com': "], env=env,
                            capture_output=True, text=True).stdout.strip()
        assert (user, pw) == ("x-access-token", KEY)
    assert not script.exists()


def test_progress_lines_become_the_install_bar():
    p = ghrepos.progress_of("Receiving objects:  50% (5/10), 1.2 MiB | 3 MiB/s")
    assert p["phase"] == "download" and p["pct"] == 45 and p["words"].startswith("Downloading the files")
    assert ghrepos.progress_of("remote: Enumerating objects: 10, done.") is None


def test_a_private_repo_github_refuses_gives_plain_words_and_leaves_nothing(gh):
    dest = gh["tmp"] / "projects" / "nope"
    with pytest.raises(ghrepos.RepoError, match="couldn't be fetched|wouldn't give"):
        ghrepos.clone(f"{OWNER}/not-there", dest, KEY)
    assert not dest.exists()


def test_the_log_of_a_git_command_never_shows_the_key(gh, monkeypatch):
    code, text = ghrepos._git(None, "ls-remote", f"https://u:{KEY}@127.0.0.1:9/x.git", tok=KEY)
    assert code != 0 and KEY not in text


# -- the wizard: from GitHub and from a folder -------------------------------------------------------------------
def test_the_wizard_for_something_i_already_have(gh):
    orch, *_ = make(gh["tmp"] / "w")
    asks = asklib.wizard_asks(orch.base_cfg, existing=True)
    assert asks[0]["id"] == "idea" and asks[0]["question"] == "What do you want done?"
    assert "kind" not in [a["id"] for a in asks] and "look" not in [a["id"] for a in asks]
    projects = gh["tmp"] / "projects"
    w = asklib.wizard_project({"existing": {"repo": f"{OWNER}/bakery-site"}, "idea": {"other": "fix the menu"}},
                              projects)
    assert w["dir"] == projects / "bakery-site" and w["clone"] == f"{OWNER}/bakery-site" and w["goal"] == "fix the menu"
    asklib.fetch_existing(w)
    assert (projects / "bakery-site" / "app.py").is_file()
    with pytest.raises(HarnessError, match="Choose the app first"):
        asklib.wizard_project({"existing": {"repo": "nope"}, "idea": {"other": "x"}}, projects)
    with pytest.raises(HarnessError, match="Say what you want done"):
        asklib.wizard_project({"existing": {"path": str(projects / "bakery-site")}}, projects)
    w = asklib.wizard_project({"existing": {"path": str(projects / "bakery-site")}, "idea": {"other": "tidy"}}, projects)
    assert w["dir"] == (projects / "bakery-site").resolve() and w["clone"] is None


def test_the_folder_check_says_what_is_wrong_in_plain_words(tmp_path):
    with pytest.raises(ghrepos.RepoError, match="Choose a folder"):
        ghrepos.check_folder("")
    with pytest.raises(ghrepos.RepoError, match="whole address"):
        ghrepos.check_folder("my-app")
    with pytest.raises(ghrepos.RepoError, match="no folder"):
        ghrepos.check_folder(str(tmp_path / "missing"))
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(ghrepos.RepoError, match="isn't a git repository"):
        ghrepos.check_folder(str(plain))
    git(plain, "init", "-q")
    with pytest.raises(ghrepos.RepoError, match="no commits"):
        ghrepos.check_folder(str(plain))
    (plain / "a.txt").write_text("a", encoding="utf-8")
    git(plain, "add", "-A")
    git(plain, "commit", "-q", "-m", "a")
    assert ghrepos.check_folder(f'"{plain}"')["name"] == "plain"  # pasted with quotes is fine


def test_the_folder_picker_falls_back_to_typing(tmp_path, monkeypatch):
    from roundtable.ui import reposapi
    from roundtable.ui.server import ApiError

    class NoWindow:
        projects_dir = tmp_path

    monkeypatch.setitem(__import__("sys").modules, "webview", type("W", (), {"windows": []})())
    with pytest.raises(ApiError, match="Type where the folder is"):
        reposapi.post(NoWindow(), {"action": "pick"})

    class Window:
        def create_file_dialog(self, kind, directory="", allow_multiple=False):
            return [str(tmp_path / "chosen")]

    from roundtable import backup as bk

    monkeypatch.setattr(bk, "pick_folder", lambda start=None, window=None: str(tmp_path / "chosen"))
    assert reposapi.post(NoWindow(), {"action": "pick"}) == {"folder": str(tmp_path / "chosen")}


# -- repository mode for a GitHub project: Send to GitHub ---------------------------------------------------------
def test_a_github_project_works_on_its_own_branch_and_knows_where_it_came_from(gh):
    orch = project_from_github(gh)
    repo = orch.project.meta()["repository"]
    assert repo["github"] == f"{OWNER}/bakery-site" and repo["start_branch"] == "main"
    assert repo["branch"].startswith("roundtable/")
    v = ghrepos.info(orch.project.root, orch.project.meta())
    assert v["address"] == f"github.com/{OWNER}/bakery-site" and v["ahead"] >= 1 and v["can_send"]
    assert git(gh["bare"], "rev-parse", "main") == git(gh["seed"], "rev-parse", "main")  # GitHub untouched


def test_send_asks_first_then_pushes_the_branch_and_opens_a_pull_request(gh):
    orch = project_from_github(gh)
    proj = Project(orch.project.root)
    main_before = git(gh["bare"], "rev-parse", "main")
    ask = ghrepos.send(proj, KEY)
    assert ask["confirm"] == "Send your changes to GitHub as a pull request?"
    assert not gh["api"].pulls and "roundtable/" not in git(gh["bare"], "branch")  # nothing went yet
    r = ghrepos.send(proj, KEY, confirmed=True)
    branch = proj.meta()["repository"]["branch"]
    assert r["ok"] and r["pull_request"]["url"].endswith("/pull/1")
    pr = gh["api"].pulls[0]
    assert pr["head"] == branch and pr["base"] == "main"
    assert git(gh["bare"], "rev-parse", branch) == git(proj.root, "rev-parse", branch)
    assert git(gh["bare"], "rev-parse", "main") == main_before  # main never pushed
    assert proj.meta()["repository"]["pull_request"]["number"] == 1
    assert ghrepos.no_key_in(proj.root, KEY)
    # the second time it doesn't ask, and the open pull request is brought up to date, not doubled
    (proj.root / "more.txt").write_text("more", encoding="utf-8")
    git(proj.root, "add", "more.txt")
    git(proj.root, "commit", "-q", "-m", "more")
    r = ghrepos.send(proj, KEY)
    assert r["ok"] and len(gh["api"].pulls) == 1 and "newest changes" in r["reply"]


def test_send_never_sends_main_and_never_forces(gh):
    orch = project_from_github(gh)
    proj = Project(orch.project.root)
    meta = proj.meta()
    meta["repository"]["branch"] = "main"
    proj.save_meta(meta)
    with pytest.raises(ghrepos.RepoError, match="never sends main"):
        ghrepos.send(proj, KEY, confirmed=True)
    meta["repository"]["branch"] = git(proj.root, "symbolic-ref", "--short", "HEAD")
    proj.save_meta(meta)
    ghrepos.send(proj, KEY, confirmed=True)
    # someone else adds to the branch on GitHub; this PC rewrites its own: the push is refused, nothing overwritten
    branch = meta["repository"]["branch"]
    other = gh["tmp"] / "other"
    subprocess.run(["git", "clone", "-q", "-b", branch, str(gh["bare"]), str(other)], check=True)
    (other / "theirs.txt").write_text("theirs", encoding="utf-8")
    git(other, "add", "-A")
    git(other, "commit", "-q", "-m", "theirs")
    git(other, "push", "-q", "origin", branch)
    theirs = git(other, "rev-parse", "HEAD")
    git(proj.root, "commit", "-q", "--amend", "-m", "rewritten")
    with pytest.raises(ghrepos.RepoError, match="Get the latest"):
        ghrepos.send(proj, KEY)
    assert git(gh["bare"], "rev-parse", branch) == theirs


def test_a_repository_not_on_github_has_nowhere_to_send(tmp_path):
    from .test_repository import make_repo

    root = make_repo(tmp_path)
    git(root, "remote", "add", "origin", "https://gitlab.example/a/b.git")
    orch, *_ = make(tmp_path, brain=Brain(plan=PLAN))
    orch.start("tidy")
    assert "github" not in orch.project.meta()["repository"]
    with pytest.raises(ghrepos.RepoError, match="isn't on GitHub"):
        ghrepos.send(Project(root), KEY, confirmed=True)


def test_nothing_to_send_says_so(gh):
    dest = gh["tmp"] / "proj"
    ghrepos.clone(f"{OWNER}/bakery-site", dest, KEY)
    orch, *_ = make(gh["tmp"], brain=Brain(plan=PLAN))
    orch.start("Fix the greeting")
    with pytest.raises(ghrepos.RepoError, match="Nothing to send yet"):
        ghrepos.send(Project(dest), KEY, confirmed=True)


# -- Get the latest ------------------------------------------------------------------------------------------------
def test_get_the_latest_moves_main_on_and_merges_it_into_the_work(gh):
    orch = project_from_github(gh)
    proj = Project(orch.project.root)
    branch = proj.meta()["repository"]["branch"]
    push_to_github(gh, "news.txt", "new on GitHub\n")
    r = ghrepos.get_latest(proj, KEY)
    assert r["ok"] and "brought it into the work" in r["reply"]
    assert git(proj.root, "rev-parse", "main") == git(gh["bare"], "rev-parse", "main")
    assert git(proj.root, "symbolic-ref", "--short", "HEAD") == branch
    assert (proj.root / "news.txt").is_file() and (proj.root / "hello.py").exists()
    assert len(git(proj.root, "log", "-1", "--format=%P").split()) == 2  # a merge, never a rebase
    assert "Up to date" in ghrepos.get_latest(proj, KEY)["reply"]


def test_a_clash_brings_nothing_in_and_says_so_plainly(gh):
    orch = project_from_github(gh)
    proj = Project(orch.project.root)
    head = git(proj.root, "rev-parse", "HEAD")
    (proj.root / "app.py").write_text("print('ours')\n", encoding="utf-8")
    git(proj.root, "commit", "-q", "-am", "ours")
    head = git(proj.root, "rev-parse", "HEAD")
    push_to_github(gh, "app.py", "print('theirs')\n")
    r = ghrepos.get_latest(proj, KEY)
    assert r["ok"] is False and r["conflict"] == ["app.py"] and "nothing was lost" in r["reply"]
    assert git(proj.root, "rev-parse", "HEAD") == head and git(proj.root, "status", "--porcelain") == ""
    assert "app.py" in ghrepos.clash_goal(r) and "never a rebase" in ghrepos.clash_goal(r)


def test_a_main_changed_on_this_pc_is_left_alone(gh):
    orch = project_from_github(gh)
    proj = Project(orch.project.root)
    work = git(proj.root, "symbolic-ref", "--short", "HEAD")
    git(proj.root, "checkout", "-q", "main")
    (proj.root / "mine.txt").write_text("mine", encoding="utf-8")
    git(proj.root, "add", "-A")
    git(proj.root, "commit", "-q", "-m", "mine on main")
    mine = git(proj.root, "rev-parse", "main")
    git(proj.root, "checkout", "-q", work)
    push_to_github(gh, "news.txt", "theirs")
    r = ghrepos.get_latest(proj, KEY)
    assert r["ok"] is False and "has changes GitHub doesn't" in r["reply"]
    assert git(proj.root, "rev-parse", "main") == mine


# -- through the app's API -----------------------------------------------------------------------------------------
@pytest.fixture
def ui(gh, monkeypatch):
    from roundtable.ui.server import UIApp

    orch = project_from_github(gh)
    orch.cfg.lab_dir = gh["tmp"] / "lab"
    orch._register_with_lab()
    app = UIApp(str(gh["tmp"] / "no-hub.yaml"), "missing.yaml", projects_dir=str(gh["tmp"] / "projects"))
    app.cfg = lambda: orch.cfg
    app.need_cfg = lambda: orch.cfg
    return {"app": app, "orch": orch, "root": str(orch.project.root)}


def wait(app, job_id):
    for _ in range(200):
        j = app.jobs.jobs[job_id]
        if j.status != "running":
            return j
        time.sleep(0.05)
    raise AssertionError("the job didn't finish")


def test_the_api_lists_clones_sends_and_gets_the_latest(ui, gh):
    app = ui["app"]
    v = app.dispatch("GET", "/api/repos", {"q": ["menu"]}, {})
    assert v["key"] and [r["name"] for r in v["repos"]] == ["bakery-site"] and v["total"] == 2
    r = app.dispatch("POST", "/api/repos", {}, {"action": "clone", "repo": f"{OWNER}/bakery-site"})
    j = wait(app, r["job"]["id"])
    assert j.status == "done" and j.progress["phase"] == "done" and Path(j.result["path"]).name == "bakery-site"
    assert not any(KEY in ln for ln in j.log)
    p = app.dispatch("GET", "/api/repos/project", {"path": [ui["root"]]}, {})["repo"]
    assert p["address"] == f"github.com/{OWNER}/bakery-site" and p["can_send"]
    ask = app.dispatch("POST", "/api/repos/project", {}, {"path": ui["root"], "action": "send"})
    assert ask["confirm"].startswith("Send your changes to GitHub")
    r = app.dispatch("POST", "/api/repos/project", {}, {"path": ui["root"], "action": "send", "confirmed": True})
    j = wait(app, r["job"]["id"])
    assert j.status == "done", j.error
    assert j.result["pull_request"]["url"].endswith("/pull/1")
    assert app.dispatch("GET", "/api/repos/project", {"path": [ui["root"]]}, {})["repo"]["pull_request"]["number"] == 1
    r = app.dispatch("POST", "/api/repos/project", {}, {"path": ui["root"], "action": "latest"})
    assert wait(app, r["job"]["id"]).result["ok"]


def test_the_api_without_a_key_offers_the_key_form(ui, monkeypatch):
    monkeypatch.setattr(ghrepos, "token", lambda: None)
    v = ui["app"].dispatch("GET", "/api/repos", {}, {})
    assert v["key"] is False and "fine-grained token" in v["help"] and "repos" not in v


def test_what_the_phone_may_do():
    from roundtable import phone

    assert phone.phone_allowed("GET", "/api/asks") and phone.phone_allowed("POST", "/api/attach/start")
    assert not phone.phone_allowed("POST", "/api/repos/project")  # sending stays on the PC
    assert not phone.phone_allowed("POST", "/api/repos")
