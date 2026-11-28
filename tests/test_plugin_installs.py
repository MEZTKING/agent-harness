"""1.6.3: why plug-in installs failed, one test per cause (plugins/getsource.py, manage.add_plugin, market.install,
ui/marketapi.py's install jobs), the plain words each now gives, and Make a plug-in from the chat (/plugin).
Stand-ins only: no network, no model calls."""

import errno
import io
import json
import shutil
import subprocess
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from roundtable.plugins import api, getsource, manage, market
from roundtable.plugins.manage import NeedsOk

from .test_harness import RAW
from .test_plugins import write_plugin


@pytest.fixture
def harness(tmp_path):
    p = tmp_path / "lab" / "harness.yaml"
    p.parent.mkdir()
    p.write_text(yaml.safe_dump(RAW), encoding="utf-8")
    return p


def custom(harness):
    return yaml.safe_load((harness.parent / "custom.yaml").read_text(encoding="utf-8"))


class Runner:
    """A stand-in for subprocess.run: ``plan`` is a list of (returncode, stderr, effect(cmd)) used in turn."""

    def __init__(self, *plan):
        self.plan = list(plan)
        self.cmds, self.kw = [], []

    def __call__(self, cmd, **kw):
        self.cmds.append(cmd)
        self.kw.append(kw)
        code, err, effect = self.plan.pop(0) if self.plan else (0, "", None)
        if effect:
            effect(cmd)
        if isinstance(code, BaseException):
            raise code
        return SimpleNamespace(returncode=code, stdout="", stderr=err)


def clone_writes(pid="far-tools", module="far_tools_mod", **kw):
    def effect(cmd):
        if "clone" in cmd:
            write_plugin(Path(cmd[-1]), pid=pid, module=module, permissions=(), **kw)
    return effect


def zip_of(folder: Path, top="repo-main") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for f in folder.rglob("*"):
            if f.is_file():
                z.write(f, f"{top}/{f.relative_to(folder).as_posix()}")
    return buf.getvalue()


class Resp(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.status, self.headers = 200, {"Content-Length": str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


no_wait = lambda s: None  # noqa: E731


# -- what the owner pasted ------------------------------------------------------------------------------------
def test_a_pasted_path_with_quotes_spaces_or_a_trailing_slash_is_a_folder_not_a_pip_name(harness, tmp_path):
    src = write_plugin(tmp_path / "my plugins" / "hello tools", module="hello_q1", permissions=())
    for pasted in (f'"{src}"', f"  {src}/ ", f"'{src}'", src.as_uri(), f"“{src}”"):
        assert getsource.kind(pasted) == "folder", pasted
    run = Runner()
    got = manage.add_plugin(harness, f'"{src}"', lambda m: True, runner=run, check_start=False)
    assert got["id"] == "hello-tools" and not any("pip" in c for c in run.cmds)


def test_a_path_that_isnt_there_says_so_instead_of_asking_pip(harness):
    run = Runner()
    with pytest.raises(api.PluginError, match=r"There's no folder or zip file at C:\\Users\\me\\my plugin"):
        manage.add_plugin(harness, r"C:\Users\me\my plugin", lambda m: True, runner=run)
    with pytest.raises(api.PluginError, match="isn't a folder, a zip file, a GitHub link"):
        manage.add_plugin(harness, "a plug-in please!", lambda m: True, runner=run)
    assert run.cmds == []


def test_every_form_of_github_link_is_read():
    g = getsource.github
    assert (g("https://github.com/someone/tools").url, g("https://github.com/someone/tools").ref) == (
        "https://github.com/someone/tools.git", "")
    t = g("https://github.com/someone/tools/tree/main/plugins/hello%20tools")
    assert (t.ref, t.folder) == ("main", "plugins/hello tools")
    b = g("https://github.com/someone/tools/blob/dev/plugins/hello/roundtable-plugin.toml")
    assert (b.ref, b.folder) == ("dev", "plugins/hello")
    assert g("github.com/someone/tools").repo == "tools"
    assert g("git@github.com:someone/tools.git").repo == "tools"
    assert g("https://github.com/someone/tools.git/").repo == "tools"
    assert g("https://github.com/someone/tools/archive/refs/heads/main.zip").ref == "main"
    assert g("https://example.org/someone/tools") is None
    assert getsource.kind("github.com/someone/tools") == "github"


def test_a_folder_link_clones_the_branch_and_uses_the_folder(harness, monkeypatch):
    monkeypatch.setattr(getsource, "have_git", lambda: True)

    def effect(cmd):
        write_plugin(Path(cmd[-1]) / "plugins" / "far", pid="far-tools", module="far_tools_a", permissions=())

    run = Runner((0, "", effect))
    got = manage.add_plugin(harness, "https://github.com/someone/tools/tree/main/plugins/far", lambda m: True,
                            runner=run, check_start=False)
    assert got["id"] == "far-tools"
    assert ["--branch", "main"] == run.cmds[0][run.cmds[0].index("--branch"):][:2]
    assert run.cmds[0][-2] == "https://github.com/someone/tools.git"


# -- git ------------------------------------------------------------------------------------------------------
def test_git_runs_without_prompts_with_long_paths_a_time_limit_and_utf8(harness, monkeypatch):
    monkeypatch.setattr(getsource, "have_git", lambda: True)
    run = Runner((0, "", clone_writes(module="far_tools_b")))
    manage.add_plugin(harness, "https://github.com/someone/far-tools", lambda m: True, runner=run, check_start=False)
    cmd, kw = run.cmds[0], run.kw[0]
    assert cmd[:3] == ["git", "-c", "core.longpaths=true"]
    assert kw["env"]["GIT_TERMINAL_PROMPT"] == "0" and kw["env"]["GCM_INTERACTIVE"] == "never"
    assert kw["timeout"] == getsource.GIT_SECONDS and kw["encoding"] == "utf-8" and kw["errors"] == "replace"


def test_a_repository_that_moved_or_went_private_says_so(harness, monkeypatch):
    monkeypatch.setattr(getsource, "have_git", lambda: True)
    run = Runner((128, "fatal: could not read Username for 'https://github.com': terminal prompts disabled", None))
    with pytest.raises(getsource.SourceError) as e:
        manage.add_plugin(harness, "https://github.com/someone/gone", lambda m: True, runner=run)
    assert "someone/gone couldn't be found: it may have moved" in str(e.value) and "Username" in e.value.detail
    assert "Traceback" not in str(e.value)
    code, data = manage.api("POST", body={"action": "add", "source": "https://github.com/someone/gone"},
                            harness_path=harness, runner=Runner((128, "remote: Repository not found.", None)))
    assert code == 400 and "couldn't be found" in data["error"] and "Repository not found" in data["detail"]


def test_a_branch_that_is_gone_says_so():
    assert "isn't in someone/tools any more" in getsource.git_words(
        "warning: Could not find remote branch old to clone.\nfatal: Remote branch old not found", "someone/tools")


def test_a_broken_git_download_is_tried_again_once(harness, monkeypatch):
    monkeypatch.setattr(getsource, "have_git", lambda: True)
    run = Runner((128, "error: RPC failed; curl 56 Recv failure: Connection reset by peer\nfatal: early EOF", None),
                 (0, "", clone_writes(module="far_tools_c")))
    got = manage.add_plugin(harness, "https://github.com/someone/far-tools", lambda m: True, runner=run,
                            sleep=no_wait, check_start=False)
    assert got["id"] == "far-tools" and len(run.cmds) == 2
    run = Runner(*[(128, "fatal: unable to access: Could not resolve host: github.com", None)] * 2)
    with pytest.raises(api.PluginError, match="broke off or couldn't start. Check the internet"):
        manage.add_plugin(harness, "https://github.com/someone/far-tools", lambda m: True, runner=run, sleep=no_wait)
    assert len(run.cmds) == 2


def test_no_git_on_the_computer_downloads_githubs_zip_instead(harness, monkeypatch, tmp_path):
    monkeypatch.setattr(getsource, "have_git", lambda: False)
    src = write_plugin(tmp_path / "zsrc" / "plugins" / "zipped", pid="zip-tools", module="zip_tools_a", permissions=())
    data = zip_of(tmp_path / "zsrc", top="tools-main")
    asked = []

    def opener(url):
        asked.append(url)
        return Resp(data)

    got = manage.add_plugin(harness, "https://github.com/someone/tools/tree/main/plugins/zipped", lambda m: True,
                            opener=opener, check_start=False)
    assert got["id"] == "zip-tools" and asked == ["https://codeload.github.com/someone/tools/zip/main"]
    assert src.is_dir()


def test_no_git_for_another_git_host_says_to_install_git(harness, monkeypatch):
    monkeypatch.setattr(getsource, "have_git", lambda: False)
    with pytest.raises(api.PluginError, match="needs Git.*Tools page"):
        manage.add_plugin(harness, "https://gitlab.com/someone/tools.git", lambda m: True)
    run = Runner((FileNotFoundError(2, "No such file"), "", None))  # git vanished between the look and the run
    monkeypatch.setattr(getsource, "have_git", lambda: True)
    with pytest.raises(api.PluginError, match="Git isn't on this computer. Install Git on the Tools page"):
        manage.add_plugin(harness, "https://github.com/someone/tools", lambda m: True, runner=run)


# -- downloads and zips -------------------------------------------------------------------------------------------
def test_a_broken_download_is_tried_once_more_then_said_plainly(tmp_path):
    calls = []

    def flaky(url):
        calls.append(url)
        if len(calls) == 1:
            raise ConnectionResetError(104, "Connection reset by peer")
        return Resp(b"PK-ish")

    assert getsource.download("https://example.invalid/a.zip", tmp_path / "a.zip", "it", flaky, sleep=no_wait).is_file()
    assert len(calls) == 2

    class Short(Resp):
        def __init__(self):
            super().__init__(b"half")
            self.headers = {"Content-Length": "100"}

    with pytest.raises(getsource.SourceError, match="broke off twice. Check the internet"):
        getsource.download("https://example.invalid/a.zip", tmp_path / "b.zip", "it", lambda u: Short(), sleep=no_wait)
    with pytest.raises(getsource.SourceError, match="Only https"):
        getsource.download("http://example.invalid/a.zip", tmp_path / "c.zip", "it", flaky)


def test_a_slow_download_shows_bytes_on_the_bar(tmp_path):
    from roundtable.installprogress import Tracker

    seen = []
    tr = Tracker(on_change=seen.append)
    getsource.download("https://example.invalid/a.zip", tmp_path / "a.zip", "it", lambda u: Resp(b"x" * 600_000),
                       tracker=tr)
    assert seen[-1]["phase"] == "download" and seen[-1]["pct"] == 100.0 and "of" in seen[-1]["words"]


def test_a_downloaded_zip_file_is_accepted_and_a_bad_one_refused(harness, tmp_path):
    write_plugin(tmp_path / "zz" / "inner", pid="zip-local", module="zip_local_a", permissions=())
    zpath = tmp_path / "Downloads with space" / "plugin.zip"
    zpath.parent.mkdir()
    zpath.write_bytes(zip_of(tmp_path / "zz" / "inner", top="zip-local-main"))
    assert manage.add_plugin(harness, str(zpath), lambda m: True, check_start=False)["id"] == "zip-local"
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("../outside.txt", "x")
    with pytest.raises(api.PluginError, match="outside its folder"):
        manage.add_plugin(harness, str(evil), lambda m: True)
    half = tmp_path / "half.zip"
    half.write_bytes(zpath.read_bytes()[:40])
    with pytest.raises(api.PluginError, match="isn't a whole zip"):
        manage.add_plugin(harness, str(half), lambda m: True)


def test_saying_yes_does_not_download_it_again(harness, monkeypatch):
    monkeypatch.setattr(getsource, "have_git", lambda: True)
    run = Runner((0, "", clone_writes(module="far_tools_d")))
    with pytest.raises(NeedsOk):
        manage.add_plugin(harness, "https://github.com/someone/far-tools", lambda m: False, runner=run)
    manage.add_plugin(harness, "https://github.com/someone/far-tools", lambda m: True, runner=run, check_start=False)
    assert len(run.cmds) == 1  # fetched once, shown, then added from the same download
    assert not any((manage.code_home().parent / "plugin-staging").iterdir())


# -- what isn't a plug-in ------------------------------------------------------------------------------------------
def test_what_isnt_a_darkness_plugin_says_what_it_is(tmp_path):
    cc = tmp_path / "cc"
    (cc / ".claude-plugin").mkdir(parents=True)
    (cc / ".claude-plugin" / "plugin.json").write_text("{}", encoding="utf-8")
    (cc / "skills" / "pdf").mkdir(parents=True)
    (cc / "skills" / "pdf" / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
    assert "a plug-in for Claude Code" in getsource.not_a_plugin(cc, "someone/cc") and "1 skill" in \
        getsource.not_a_plugin(cc, "someone/cc")
    sk = tmp_path / "sk"
    (sk / "a").mkdir(parents=True)
    (sk / "a" / "SKILL.md").write_text("x", encoding="utf-8")
    assert "holds 1 skill, not a plug-in" in getsource.not_a_plugin(sk, "it")
    mcp = tmp_path / "mcp"
    mcp.mkdir()
    (mcp / "package.json").write_text('{"dependencies": {"@modelcontextprotocol/sdk": "1"}}', encoding="utf-8")
    assert "tool server (MCP)" in getsource.not_a_plugin(mcp, "it")
    (tmp_path / "empty").mkdir()
    assert "make your own with Make a plug-in" in getsource.not_a_plugin(tmp_path / "empty", "it")


def test_a_plugin_for_a_newer_harness_says_update_not_unknown_hook(harness, tmp_path):
    src = write_plugin(tmp_path / "newer", pid="newer-tools", module="newer_a", permissions=())
    toml = src / "roundtable-plugin.toml"
    toml.write_text(toml.read_text().replace("api = 1", f"api = {api.API_VERSION + 1}").replace(
        'hooks = ["tools", "commands"]', 'hooks = ["tools", "screens"]'), encoding="utf-8")
    with pytest.raises(api.PluginError, match=r"needs a newer Darkness Harness.*Settings → Updates"):
        manage.add_plugin(harness, str(src), lambda m: True)


def test_a_mistake_in_the_manifest_is_said_plainly(harness, tmp_path):
    src = write_plugin(tmp_path / "typo", pid="typo-tools", module="typo_a", permissions=())
    (src / "roundtable-plugin.toml").write_text("id = 'typo-tools'\nname = \n", encoding="utf-8")
    with pytest.raises(api.PluginError, match="has a mistake in its roundtable-plugin.toml.*Make a plug-in"):
        manage.add_plugin(harness, str(src), lambda m: True)


# -- this computer ---------------------------------------------------------------------------------------------
def test_windows_errors_are_said_with_what_to_do():
    w = getsource.os_words
    in_use = OSError(13, "x", "C:\\plug")
    in_use.winerror = 32
    assert "being used by another program" in w(in_use)
    long_ = OSError(2, "x")
    long_.winerror = 206
    assert "too long for Windows" in w(long_)
    assert "too long for Windows" in w(OSError(errno.ENAMETOOLONG, "File name too long"))
    assert "isn't allowed to change" in w(PermissionError(13, "Permission denied", "C:\\Program Files\\x"))
    assert "disk is full" in w(OSError(errno.ENOSPC, "No space"))
    assert "can only be read" in w(OSError(errno.EROFS, "Read-only file system", "/mnt/cd"))


def test_a_read_only_folder_says_so_and_keeps_the_old_plugin(harness, tmp_path, monkeypatch):
    src = write_plugin(tmp_path / "ro", pid="ro-tools", module="ro_tools_a", permissions=())
    manage.add_plugin(harness, str(src), lambda m: True, check_start=False)
    code = manage.code_home() / "ro-tools"
    (code / "marker.txt").write_text("old", encoding="utf-8")

    def denied(*a, **k):
        raise PermissionError(13, "Permission denied", str(code.parent))

    monkeypatch.setattr(manage.shutil, "copytree", denied)
    with pytest.raises(api.PluginError, match="isn't allowed to change.*The plug-in you had is kept"):
        manage.add_plugin(harness, str(src), lambda m: True)
    assert (code / "marker.txt").read_text(encoding="utf-8") == "old"
    assert not code.with_name("ro-tools.new").exists()


def test_a_long_path_on_copy_is_said_plainly(harness, tmp_path, monkeypatch):
    src = write_plugin(tmp_path / "lp", pid="lp-tools", module="lp_tools_a", permissions=())

    def too_long(*a, **k):
        e = OSError(2, "The filename or extension is too long")
        e.winerror = 206
        raise e

    monkeypatch.setattr(manage.shutil, "copytree", too_long)
    with pytest.raises(api.PluginError, match="too long for Windows"):
        manage.add_plugin(harness, str(src), lambda m: True)


def test_an_update_that_cant_start_keeps_the_old_one_and_a_new_broken_one_is_added_with_a_warning(harness, tmp_path):
    src = write_plugin(tmp_path / "up", pid="up-tools", module="up_tools_a", permissions=())
    first = manage.add_plugin(harness, str(src), lambda m: True)
    assert first["updated"] is False and "warning" not in first
    (src / "up_tools_a.py").write_text("raise ImportError('a missing piece')\n", encoding="utf-8")
    with pytest.raises(api.PluginError, match="couldn't start in its box.*the one you had is kept"):
        manage.add_plugin(harness, str(src), lambda m: True)
    assert "HelloPlugin" in (manage.code_home() / "up-tools" / "up_tools_a.py").read_text(encoding="utf-8")
    bad = write_plugin(tmp_path / "bad2", pid="bad2-tools", module="bad2_a", permissions=())
    (bad / "bad2_a.py").write_text("raise ImportError('a missing piece')\n", encoding="utf-8")
    got = manage.add_plugin(harness, str(bad), lambda m: True)
    assert "couldn't start in its box" in got["warning"] and "a missing piece" in got["warning"]


def test_a_box_that_wont_start_at_all_is_said_plainly(harness, tmp_path, monkeypatch):
    from roundtable.plugins import sandbox

    def no_box(*a, **k):
        raise sandbox.SandboxError("its box couldn't start ([WinError 5] Access is denied)")

    monkeypatch.setattr(sandbox, "boxed_plugin", no_box)
    src = write_plugin(tmp_path / "nb", pid="nb-tools", module="nb_a", permissions=())
    got = manage.add_plugin(harness, str(src), lambda m: True)
    assert "couldn't start in its box" in got["warning"] and "Traceback" not in got["warning"]


def test_the_windows_app_skips_the_store_python_link(monkeypatch):
    monkeypatch.setattr(manage.sys, "frozen", True, raising=False)
    found = {"py": None, "python": r"C:\Users\me\AppData\Local\Microsoft\WindowsApps\python.exe", "python3": None}
    monkeypatch.setattr(manage.shutil, "which", lambda n: found.get(n))
    with pytest.raises(api.PluginError, match="needs Python on this computer. Install Python on the Tools page"):
        manage._python()
    found["py"] = r"C:\Windows\py.exe"
    assert manage._python() == r"C:\Windows\py.exe"


def test_pip_saying_no_such_package_is_plain(harness):
    run = Runner((1, "ERROR: Could not find a version that satisfies the requirement made-up-thing", None))
    with pytest.raises(getsource.SourceError, match="there's no package by that name") as e:
        manage.add_plugin(harness, "made-up-thing", lambda m: True, runner=run)
    assert "Could not find a version" in e.value.detail


# -- the list's pinned entries ---------------------------------------------------------------------------------
def test_a_list_entry_on_github_comes_as_a_zip_when_there_is_no_git(harness, tmp_path, monkeypatch):
    monkeypatch.setattr(getsource, "have_git", lambda: False)
    write_plugin(tmp_path / "lsrc" / "plugin", pid="list-tools", module="list_tools_a", permissions=())
    data = zip_of(tmp_path / "lsrc", top="tools-abc1234")
    asked = []
    cat = market.parse({"entries": [{"id": "list-tools", "name": "List tools", "kind": "plugin", "path": "plugin",
                                     "source": "https://github.com/someone/tools", "commit": "abc1234",
                                     "permissions": [], "version": "1.0.0"}]})
    got = market.install("list-tools", lambda m: True, harness_path=harness, catalogue=cat,
                         opener=lambda u: asked.append(u) or Resp(data))
    assert got["id"] == "list-tools" and asked == ["https://codeload.github.com/someone/tools/zip/abc1234"]
    assert custom(harness)["plugins"]["list-tools"]["source"] == "https://github.com/someone/tools@abc1234"


# -- the app: a job with its bar, words without a traceback ------------------------------------------------------
def _app(harness):
    from roundtable.ui.server import Jobs

    return SimpleNamespace(harness_config_path=str(harness), jobs=Jobs(), cfg=lambda: None)


def _wait(app, job_id):
    for _ in range(400):
        j = app.jobs.jobs[job_id]
        if j.status != "running":
            return j
        time.sleep(0.02)
    raise AssertionError("the job didn't end")


def test_adding_runs_as_a_job_with_a_bar_and_asks_first(harness, tmp_path):
    from roundtable.ui import marketapi

    app = _app(harness)
    src = write_plugin(tmp_path / "job src", pid="job-tools", module="job_tools_a", permissions=("network",))
    r = marketapi.add_job(app, {"action": "add", "source": str(src), "job": True})
    j = _wait(app, r["job"]["id"])
    assert j.status == "done" and j.result["needs_ok"]["id"] == "job-tools"
    assert j.progress["words"] == "Waiting for your yes"
    r = marketapi.add_job(app, {"action": "add", "source": str(src), "job": True, "confirmed": ["network"]})
    j = _wait(app, r["job"]["id"])
    assert j.status == "done" and j.result["ok"] and j.progress["phase"] == "done"


def test_a_failed_job_says_it_plainly_without_an_error_name(harness):
    from roundtable.ui import marketapi

    app = _app(harness)
    r = marketapi.add_job(app, {"action": "add", "source": r"C:\nowhere\plugin", "job": True})
    j = _wait(app, r["job"]["id"])
    assert j.status == "failed" and j.error.startswith("There's no folder or zip file")
    assert "Error" not in j.error and j.progress["phase"] == "failed"


def test_the_server_sends_a_job_add_to_the_job(harness, tmp_path, monkeypatch):
    from roundtable.ui import marketapi, server

    seen = {}
    monkeypatch.setattr(marketapi, "add_job", lambda app, body: seen.setdefault("body", body) or {"ok": True})
    app = server.UIApp.__new__(server.UIApp)
    app.harness_config_path = str(harness)
    app.cfg = lambda: None
    app.routes = lambda: {}
    app._backup_home = lambda: tmp_path
    body = {"action": "add", "source": "x", "job": True}
    app.dispatch("POST", "/api/plugins", {}, body)
    assert seen["body"] == body


# -- what plug-ins can do, and Make a plug-in -------------------------------------------------------------------------
def test_every_hook_is_explained_and_the_screens_gap_is_said():
    from roundtable.ui import marketapi

    assert set(api.HOOK_WORDS) == set(api.HOOKS)
    a = marketapi.about()
    assert len(a["hooks"]) == len(api.HOOKS) and "can't add a page" in a["cannot"]


def test_plugin_in_the_chat_shows_the_price_then_starts_the_job(monkeypatch):
    from roundtable.harness import slash
    from roundtable.plugins import make
    from roundtable.ui import marketapi

    monkeypatch.setattr(make, "estimate", lambda cfg: {"usd": 0.12, "words": "About $0.12, paid from your credit."})
    started = {}
    monkeypatch.setattr(marketapi, "_make", lambda app, body: started.setdefault("b", body) and {
        "ok": True, "job": {"id": "j1"}})
    app = SimpleNamespace(need_cfg=lambda: object(), cfg=lambda: None)
    first = slash.run(app, "", "/plugin a tool that adds VAT to prices")
    assert "About $0.12" in first["confirm"] and "Add it" in first["confirm"]
    done = slash.run(app, "", "/plugin a tool that adds VAT to prices", confirmed=True)
    assert done["job"] == {"id": "j1"} and started["b"] == {"idea": "a tool that adds VAT to prices", "go": True}
    with pytest.raises(slash.SlashError, match="Say in a sentence"):
        slash.run(app, "", "/plugin x")
    with pytest.raises(slash.SlashError, match="only in the PC's own app"):
        slash.run(app, "", "/plugin a tool that adds VAT", pc=False)


def test_the_chat_table_knows_plugin_and_both_copies_match():
    from roundtable import chat

    data = json.loads(chat.OPENING_FILE.read_text(encoding="utf-8"))
    assert "plugin" in {c["name"] for c in data["commands"]}
    root = Path(__file__).resolve().parents[1]
    assert (root / chat.PHONE_OPENING).read_bytes() == chat.OPENING_FILE.read_bytes()


def test_a_made_plugin_is_kept_for_the_make_card(monkeypatch, tmp_path):
    from roundtable.plugins import make
    from roundtable.ui import marketapi

    folder = make.drafts_home() / "vat-tools-1"
    write_plugin(folder, pid="vat-tools", module="vat_tools_a", permissions=())
    marketapi.keep_draft({"folder": str(folder), "id": "vat-tools", "name": "Vat tools", "words": "ready",
                          "offered": True, "tests_passed": True, "problems": [], "tools": ["add_vat"]})
    got = marketapi.drafts()
    assert got[0]["name"] == "Vat tools" and got[0]["offered"] and any(f["path"].endswith(".toml") for f in got[0]["files"])
