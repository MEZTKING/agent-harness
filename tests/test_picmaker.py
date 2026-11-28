"""1.6.1 the picture maker (harness/picmaker.py): Google's chrome-headless-shell ("Chrome for Testing"), downloaded
by the harness itself into its own folder when nothing can take pictures (a notice afterwards), a card when the
switch is off or the install failed. Stand-ins only: a made-up list, a made-up zip, no download."""

import io
import json
import stat
import zipfile
from pathlib import Path

import pytest

from roundtable.harness import look, pageshot, picmaker

VERSION = "131.0.6778.85"
URL = f"https://storage.googleapis.com/chrome-for-testing-public/{VERSION}/win64/chrome-headless-shell-win64.zip"


def no_maker(monkeypatch):
    monkeypatch.setattr(look, "renderer", lambda: None)


def a_zip(entries=None, exe=True) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        if exe:
            z.writestr(picmaker.exe_in_zip("win64"), b"MZ" + b"x" * 64)
        z.writestr("chrome-headless-shell-win64/resources.pak", b"pak")
        for name, data in (entries or {}).items():
            z.writestr(name, data)
    return buf.getvalue()


def last_good(url=URL, version=VERSION, plat="win64"):
    return {"timestamp": "2026-11-27T00:00:00Z", "channels": {"Stable": {"channel": "Stable", "version": version,
            "revision": "1", "downloads": {"chrome": [{"platform": plat, "url": url.replace("-headless-shell", "")}],
                                           "chrome-headless-shell": [{"platform": plat, "url": url}]}}}}


class Resp:
    def __init__(self, body: bytes, length=None, md5=None):
        import base64
        import hashlib

        self._b = io.BytesIO(body)
        md5 = md5 or base64.b64encode(hashlib.md5(body).digest()).decode()
        self.headers = {"Content-Length": str(len(body) if length is None else length),
                        "x-goog-hash": f"crc32c=AAAAAA==, md5={md5}"}

    def read(self, n=-1):
        return self._b.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener_for(pages: dict, seen: list | None = None):
    def opener(url, timeout=60):
        if seen is not None:
            seen.append(url)
        got = pages.get(url)
        if got is None:
            raise OSError(f"no such page in the test: {url}")
        return got() if callable(got) else Resp(got)
    return opener


@pytest.fixture
def small_ok(monkeypatch):
    monkeypatch.setattr(picmaker, "MIN_BYTES", 10)


def test_with_the_switch_on_it_installs_by_itself_and_says_so(tmp_path, monkeypatch):
    no_maker(monkeypatch)
    started = []
    monkeypatch.setattr(picmaker, "begin", lambda *a, **k: started.append(True))
    (tmp_path / "A.html").write_text("<html><body>hi</body></html>", encoding="utf-8")
    r = look.render_mockups(tmp_path, ["A"])
    assert started and "Installing the picture maker" in r["note"] and r["pictures"] == {}
    assert "Node" not in r["note"]
    assert picmaker.state()["waiting"][0]["ids"] == ["A"]


def test_the_install_into_the_apps_folder_then_the_waiting_pictures_and_one_notice(tmp_path, monkeypatch, small_ok):
    home = tmp_path / "home"
    seen = []
    opener = opener_for({picmaker.LISTS[0]: json.dumps(last_good()).encode(), URL: a_zip()}, seen)
    taken = []
    monkeypatch.setattr(look, "render_mockups", lambda d, ids: taken.append((d, ids)) or {"pictures": {"A": ["A.png"]}})
    picmaker.remember(tmp_path / "look", ["A"], home)
    st = picmaker.install(home, opener, plat="win64")
    assert st["status"] == "done" and st["made"] == 1 and taken
    assert seen == [picmaker.LISTS[0], URL]  # Google's list, then the zip on Google's storage: nothing else
    exe = Path(st["shell"]["path"])
    assert exe.is_file() and exe.is_relative_to(picmaker.tools_dir(home)) and exe.name == "chrome-headless-shell.exe"
    assert st["shell"]["version"] == VERSION and st["shell"]["platform"] == "win64" and st["shell"]["url"] == URL
    assert json.loads((picmaker.tools_dir(home) / "installed.json").read_text())["version"] == VERSION
    assert not list(picmaker.tools_dir(home).glob("download.part")) and not list(picmaker.tools_dir(home).glob(".staging-*"))
    assert pageshot.find_browser(home) == str(exe)
    assert picmaker.card(home) == {"kind": "notice", "text": "Installed the picture maker so the looks have pictures."}
    picmaker.seen(home)
    assert picmaker.card(home) is None


def test_the_longer_list_when_the_short_one_has_nothing(tmp_path, monkeypatch, small_ok):
    home = tmp_path / "home"
    old = URL.replace(VERSION, "130.0.1")
    known = {"versions": [{"version": "130.0.1", "downloads": {"chrome-headless-shell": [{"platform": "win64", "url": old}]}},
                          {"version": "131.0.9", "downloads": {"chrome": [{"platform": "win64", "url": URL}]}}]}
    monkeypatch.setattr(picmaker, "_take_waiting", lambda home=None: 0)
    opener = opener_for({picmaker.LISTS[0]: json.dumps(last_good(plat="linux64")).encode(),
                         picmaker.LISTS[1]: json.dumps(known).encode(), old: a_zip()})
    st = picmaker.install(home, opener, plat="win64")
    assert st["status"] == "done" and st["shell"]["version"] == "130.0.1"  # the newest one that has the program


def test_a_failed_install_says_why_with_try_again(tmp_path):
    home = tmp_path / "home"
    st = picmaker.install(home, opener_for({}), plat="win64")
    assert st["status"] == "failed" and "Try again" in st["why"] and "Node" not in st["why"]
    assert picmaker.card(home)["button"] == "Try again"


@pytest.mark.parametrize("body,length,why", [
    (b"not a zip at all, just text that is long enough", None, "isn't a whole zip"),
    ("cut", 999_999, "stopped part-way"),
    ("noexe", None, "doesn't hold the picture maker"),
])
def test_a_bad_download_is_refused(tmp_path, monkeypatch, small_ok, body, length, why):
    home = tmp_path / "home"
    data = {"cut": a_zip(), "noexe": a_zip(exe=False)}.get(body, body) if isinstance(body, str) else body
    opener = opener_for({picmaker.LISTS[0]: json.dumps(last_good()).encode(), URL: lambda: Resp(data, length)})
    st = picmaker.install(home, opener, plat="win64")
    assert st["status"] == "failed" and why in st["why"], st["why"]
    assert pageshot.find_browser(home) is None and "shell" not in st


def test_a_download_that_doesnt_match_googles_checksum_is_refused(tmp_path, small_ok):
    home = tmp_path / "home"
    opener = opener_for({picmaker.LISTS[0]: json.dumps(last_good()).encode(),
                         URL: lambda: Resp(a_zip(), md5="e8awVrXJ56NwsMwIeSSMPw==")})
    st = picmaker.install(home, opener, plat="win64")
    assert st["status"] == "failed" and "checksum" in st["why"]


def test_too_small_a_download_is_refused(tmp_path):
    home = tmp_path / "home"
    opener = opener_for({picmaker.LISTS[0]: json.dumps(last_good()).encode(), URL: a_zip()})
    st = picmaker.install(home, opener, plat="win64")  # the real MIN_BYTES: a tiny zip isn't the program
    assert st["status"] == "failed" and "too small" in st["why"]


def test_only_googles_storage_is_downloaded_from(tmp_path, small_ok):
    home = tmp_path / "home"
    bad = "https://example.com/chrome-headless-shell-win64.zip"
    seen = []
    opener = opener_for({picmaker.LISTS[0]: json.dumps(last_good(url=bad)).encode(), bad: a_zip()}, seen)
    st = picmaker.install(home, opener, plat="win64")
    assert st["status"] == "failed" and "Google's own storage" in st["why"] and bad not in seen


@pytest.mark.parametrize("name", ["../evil.exe", "chrome-headless-shell-win64/../../evil.exe", "/abs/evil.exe",
                                  "C:/Windows/evil.exe", "..\\evil.exe"])
def test_zip_slip_is_refused_and_nothing_is_written(tmp_path, small_ok, name):
    home = tmp_path / "home"
    opener = opener_for({picmaker.LISTS[0]: json.dumps(last_good()).encode(), URL: a_zip({name: b"bad"})})
    st = picmaker.install(home, opener, plat="win64")
    assert st["status"] == "failed" and "outside its folder" in st["why"]
    assert not (tmp_path / "evil.exe").exists() and not (home / "tools" / "evil.exe").exists()
    assert not [p for p in picmaker.tools_dir(home).rglob("*") if p.is_file()]


def test_a_link_inside_the_zip_is_refused(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(picmaker.exe_in_zip("linux64"), b"ELF")
        link = zipfile.ZipInfo("chrome-headless-shell-linux64/lib")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        z.writestr(link, "/etc")
    zp = tmp_path / "z.zip"
    zp.write_bytes(buf.getvalue())
    with pytest.raises(RuntimeError, match="link"):
        picmaker.safe_extract(zp, tmp_path / "out", picmaker.exe_in_zip("linux64"))
    assert not (tmp_path / "out" / "chrome-headless-shell-linux64").exists()


def test_platforms():
    assert picmaker.platform_key("win32", "AMD64", True) == "win64"
    assert picmaker.platform_key("win32", "x86", False) == "win32"
    assert picmaker.platform_key("linux", "x86_64", True) == "linux64"
    assert picmaker.platform_key("linux", "aarch64", True) == "linux-arm64"
    assert picmaker.platform_key("freebsd", "x86_64", True) is None
    assert picmaker.platform_key("darwin", "arm64", True) == "mac-arm64"
    assert picmaker.platform_key("darwin", "x86_64", True) == "mac-x64"
    assert picmaker.exe_in_zip("linux64") == "chrome-headless-shell-linux64/chrome-headless-shell"


def test_a_computer_google_makes_none_for(tmp_path, monkeypatch):
    monkeypatch.setattr(picmaker, "platform_key", lambda *a, **k: None)
    st = picmaker.install(tmp_path / "home", opener_for({}))
    assert st["status"] == "failed" and "Show me the looks" in st["why"]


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
