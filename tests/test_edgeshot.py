"""1.6.1 pictures without Playwright (harness/edgeshot.py): Edge (or Chrome) takes them, reaching nothing but the
page and Google's fonts. Stand-ins for the browser; the real one needs a check on the owner's PC."""

from pathlib import Path

from roundtable.harness import edgeshot, look, showit


def test_edge_is_found_in_its_windows_place_first():
    env = {"ProgramFiles(x86)": r"C:\Program Files (x86)", "ProgramFiles": r"C:\Program Files", "LocalAppData": r"C:\U\AppData\Local"}
    want = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    assert edgeshot.find_browser(env, which=lambda n: None, exists=lambda p: p == want) == want
    assert edgeshot.find_browser({}, which=lambda n: "/usr/bin/chromium" if n == "chromium" else None,
                                 exists=lambda p: False) == "/usr/bin/chromium"
    assert edgeshot.find_browser({}, which=lambda n: None, exists=lambda p: False) is None


def test_the_command_blocks_every_other_host():
    cmd = edgeshot.command("msedge.exe", "http://127.0.0.1:5000/index.html", "out.png", 1280, 800, profile="p")
    assert cmd[0] == "msedge.exe" and "--headless=new" in cmd and "--screenshot=out.png" in cmd
    rules = next(c for c in cmd if c.startswith("--host-resolver-rules="))
    assert "MAP * ~NOTFOUND" in rules and "EXCLUDE fonts.gstatic.com" in rules and "EXCLUDE 127.0.0.1" in rules
    assert cmd[-1] == "http://127.0.0.1:5000/index.html" and "--user-data-dir=p" in cmd


def fake_run(seen):
    def run(cmd, **kw):
        seen.append(cmd)
        png = next(c for c in cmd if c.startswith("--screenshot=")).split("=", 1)[1]
        from PIL import Image

        w, h = next(c for c in cmd if c.startswith("--window-size=")).split("=", 1)[1].split(",")
        Image.new("RGB", (int(w), int(h)), (200, 120, 60)).save(png, "PNG")
    return run


def test_the_looks_get_their_pictures_with_edge(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(look, "renderer", lambda: None)
    monkeypatch.setattr(edgeshot, "browser", lambda: "msedge.exe")
    monkeypatch.setattr(edgeshot.subprocess, "run", fake_run(seen))
    (tmp_path / "A.html").write_text("<html><head><title>A</title></head><body>hi</body></html>", encoding="utf-8")
    r = look.render_mockups(tmp_path, ["A"])
    assert r["pictures"]["A"] and r["note"] == "pictures taken with Microsoft Edge"
    assert seen and all(c[-1].startswith("file:") for c in seen)
    assert not list(tmp_path.glob(".shot-*"))  # the guarded copy is gone


def test_the_guarded_copy_reaches_nothing_else(tmp_path):
    page = tmp_path / "B.html"
    page.write_text("<html><head></head><body><img src='https://tracker.example/x.png'></body></html>", encoding="utf-8")
    copy = edgeshot.guarded_copy(page)
    text = copy.read_text(encoding="utf-8")
    assert "Content-Security-Policy" in text and "connect-src 'none'" in text and text.index("Content-Security") < text.index("<body")


def test_the_apps_pictures_with_edge(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(look, "renderer", lambda: None)
    monkeypatch.setattr(edgeshot, "browser", lambda: "msedge.exe")
    monkeypatch.setattr(edgeshot.subprocess, "run", fake_run(seen))
    (tmp_path / "index.html").write_text("<h1>Tiny</h1>", encoding="utf-8")
    rec = showit.take_shots(tmp_path, "T1")
    assert "desktop" in rec["pictures"] and seen
    out = showit.shots_root(tmp_path) / "T1"
    assert (out / "desktop.jpg").is_file()
