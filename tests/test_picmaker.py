"""1.6.1 the picture maker (harness/picmaker.py): installed by itself in the background when no browser can take
pictures (a notice afterwards), a card when the switch is off or the install failed. Stand-ins: no download."""

from pathlib import Path
from types import SimpleNamespace as N

from roundtable.harness import look, picmaker


def no_maker(monkeypatch):
    monkeypatch.setattr(look, "renderer", lambda: None)


def test_with_the_switch_on_it_installs_by_itself_and_says_so(tmp_path, monkeypatch):
    no_maker(monkeypatch)
    started = []
    monkeypatch.setattr(picmaker, "begin", lambda *a, **k: started.append(True))
    (tmp_path / "A.html").write_text("<html><body>hi</body></html>", encoding="utf-8")
    r = look.render_mockups(tmp_path, ["A"])
    assert started and "Installing the picture maker" in r["note"] and r["pictures"] == {}
    assert picmaker.state()["waiting"][0]["ids"] == ["A"]


def test_the_install_into_the_apps_folder_then_the_waiting_pictures_and_one_notice(tmp_path, monkeypatch):
    calls = []
    home = tmp_path / "home"
    monkeypatch.setattr(picmaker.shutil, "which", lambda n: f"/bin/{n}")

    def run(argv, **kw):
        calls.append(argv)
        if "install" in argv and "--prefix" in argv:
            (Path(argv[argv.index("--prefix") + 1]) / "node_modules" / "playwright").mkdir(parents=True)
        return N(returncode=0, stdout="", stderr="")

    taken = []
    monkeypatch.setattr(look, "render_mockups", lambda d, ids: taken.append((d, ids)) or {"pictures": {"A": ["A.png"]}})
    picmaker.remember(tmp_path / "look", ["A"], home)
    st = picmaker.install(home, run)
    assert st["status"] == "done" and st["made"] == 1 and taken
    assert calls[0][1:3] == ["install", "--prefix"] and str(picmaker.tools_dir(home)) in calls[0]
    assert calls[1][-2:] == ["install", "chromium"]
    assert picmaker.env(home)["PLAYWRIGHT_BROWSERS_PATH"].startswith(str(home))
    assert picmaker.card(home) == {"kind": "notice", "text": "Installed the picture maker so the looks have pictures."}
    picmaker.seen(home)
    assert picmaker.card(home) is None


def test_a_failed_install_says_why_with_try_again(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setattr(picmaker.shutil, "which", lambda n: None)
    st = picmaker.install(home)
    assert st["status"] == "failed" and "Node.js" in st["why"]
    assert picmaker.card(home)["button"] == "Try again"


def test_with_the_switch_off_a_card_asks_first(tmp_path, monkeypatch):
    no_maker(monkeypatch)
    started = []
    monkeypatch.setattr(picmaker, "begin", lambda *a, **k: started.append(True))
    picmaker.set_auto(False)
    words = picmaker.needed(tmp_path, ["A"])
    assert not started and words == picmaker.OFF_WORDS
    assert picmaker.card()["button"] == "Install it"


def test_the_hall_and_the_api(tmp_path, monkeypatch):
    from roundtable.ui.roundtable import build
    from roundtable.ui.server import UIApp

    picmaker._update(None, status="failed", why="The picture maker didn't install (no space).")
    app = UIApp(str(tmp_path / "no-hub.yaml"), "missing.yaml")
    need = next(n for n in build(app)["needs_you"] if n["kind"] == "picmaker")
    assert need["button"] == "Try again" and "no space" in need["text"]
    started = []
    monkeypatch.setattr(picmaker, "begin", lambda *a, **k: started.append(True))
    v = app.dispatch("POST", "/api/picmaker", {}, {"action": "install"})
    assert started and v["status"] == "installing"
    v = app.dispatch("POST", "/api/picmaker", {}, {"action": "auto", "on": False})
    assert v["auto"] is False
