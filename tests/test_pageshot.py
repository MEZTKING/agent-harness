"""1.6.1 pictures without Playwright (harness/pageshot.py): the harness's own chrome-headless-shell takes them,
reaching nothing but the page and Google's fonts. Never Microsoft Edge, never the owner's own browser. Stand-ins for
the program; the real one needs a check on the owner's PC."""

from pathlib import Path

from roundtable.harness import look, pageshot, picmaker, showit

EDGE = (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "/usr/bin/microsoft-edge-stable",
        "/usr/bin/msedge")


def own_shell(home):
    exe = picmaker.tools_dir(home) / "131.0.1" / picmaker.exe_in_zip("win64")
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    picmaker._update(home, shell={"version": "131.0.1", "platform": "win64", "path": str(exe)})
    return str(exe)


def test_only_the_harnesss_own_copy_is_found(tmp_path, monkeypatch):
    home = tmp_path / "home"
    import shutil

    # Edge and Chrome on this computer (in their usual places and on the PATH) are never picked
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/" + n)
    assert pageshot.find_browser(home, exists=lambda p: True) is None
    want = own_shell(home)
    assert pageshot.find_browser(home) == want


def test_edge_is_never_chosen_even_when_present(tmp_path):
    home = tmp_path / "home"
    for p in EDGE:
        assert pageshot.is_edge(p)
        picmaker._update(home, shell={"path": p})
        assert pageshot.find_browser(home, exists=lambda q: True) is None  # outside the folder, and Edge
        assert pageshot.shoot("http://127.0.0.1/", tmp_path / "x.png", 10, 10, exe=p,
                              run=lambda *a, **k: (_ for _ in ()).throw(AssertionError("Edge was run"))) is False
    sneaky = picmaker.tools_dir(home) / "1" / "msedge.exe"
    sneaky.parent.mkdir(parents=True)
    sneaky.write_bytes(b"MZ")
    picmaker._update(home, shell={"path": str(sneaky)})
    assert pageshot.find_browser(home) is None
    assert not pageshot.is_edge(picmaker.exe_in_zip("win64")) and not pageshot.is_edge("chrome-headless-shell")
    import inspect

    assert "msedge" not in inspect.getsource(pageshot).replace('"msedge" in name', "")


def test_the_command_blocks_every_other_host():
    cmd = pageshot.command("chrome-headless-shell.exe", "http://127.0.0.1:5000/index.html", "out.png", 1280, 800,
                           profile="p")
    assert cmd[0] == "chrome-headless-shell.exe" and "--headless" in cmd and "--screenshot=out.png" in cmd
    rules = next(c for c in cmd if c.startswith("--host-resolver-rules="))
    assert "MAP * ~NOTFOUND" in rules and "EXCLUDE fonts.gstatic.com" in rules and "EXCLUDE 127.0.0.1" in rules
    assert cmd[-1] == "http://127.0.0.1:5000/index.html" and "--user-data-dir=p" in cmd
    assert "--disable-extensions" in cmd and "--no-first-run" in cmd


def fake_run(seen):
    def run(cmd, **kw):
        seen.append(cmd)
        png = next(c for c in cmd if c.startswith("--screenshot=")).split("=", 1)[1]
        from PIL import Image

        w, h = next(c for c in cmd if c.startswith("--window-size=")).split("=", 1)[1].split(",")
        Image.new("RGB", (int(w), int(h)), (200, 120, 60)).save(png, "PNG")
    return run


def test_the_looks_get_their_pictures_with_the_picture_maker(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(look, "renderer", lambda: None)
    monkeypatch.setattr(pageshot, "browser", lambda: "chrome-headless-shell.exe")
    monkeypatch.setattr(pageshot.subprocess, "run", fake_run(seen))
    (tmp_path / "A.html").write_text("<html><head><title>A</title></head><body>hi</body></html>", encoding="utf-8")
    r = look.render_mockups(tmp_path, ["A"])
    assert r["pictures"]["A"] and r["note"] == "pictures taken with the harness's picture maker"
    assert seen and all(c[-1].startswith("file:") for c in seen) and all(c[0] == "chrome-headless-shell.exe" for c in seen)
    assert not list(tmp_path.glob(".shot-*"))  # the guarded copy is gone


def test_the_guarded_copy_reaches_nothing_else(tmp_path):
    page = tmp_path / "B.html"
    page.write_text("<html><head></head><body><img src='https://tracker.example/x.png'></body></html>", encoding="utf-8")
    copy = pageshot.guarded_copy(page)
    text = copy.read_text(encoding="utf-8")
    assert "Content-Security-Policy" in text and "connect-src 'none'" in text and text.index("Content-Security") < text.index("<body")


def test_the_apps_pictures_with_the_picture_maker(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(look, "renderer", lambda: None)
    monkeypatch.setattr(pageshot, "browser", lambda: "chrome-headless-shell.exe")
    monkeypatch.setattr(pageshot.subprocess, "run", fake_run(seen))
    (tmp_path / "index.html").write_text("<h1>Tiny</h1>", encoding="utf-8")
    rec = showit.take_shots(tmp_path, "T1")
    assert "desktop" in rec["pictures"] and seen
    out = showit.shots_root(tmp_path) / "T1"
    assert (out / "desktop.jpg").is_file()
