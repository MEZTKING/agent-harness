"""1.6.2: the install bar (installprogress.py) read from recorded-style installer output, and the Tools page's
installs: Windows' permission box, No pressed, a broken download tried again, just-for-you first, LibreOffice's own
installer file, and a new program found without closing the app. No installer is ever run for real."""

import hashlib
import io
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from roundtable import installprogress as ip
from roundtable import prereq
from roundtable.installprogress import Tracker, pieces

from .test_prereq import prog, windows

BAR = "█"
DOWN = "https://download.documentfoundation.org/libreoffice/stable/25.8.3/win/x86_64/LibreOffice_25.8.3_Win_x86-64.msi"

# what winget prints for a LibreOffice install, as it reaches a pipe: the bar redrawn after carriage returns,
# the spinner drawn with backspaces
WINGET = (
    "Found LibreOffice [TheDocumentFoundation.LibreOffice] Version 25.8.3\r\n"
    "This application is licensed to you by its owner.\r\n"
    "Microsoft is not responsible for, nor does it grant any licenses to, third-party packages.\r\n"
    f"Downloading {DOWN}\r\n"
    "  \b-\b\\\b|\b/"
    f"\r  {'▒' * 30}  0.00 B /  340 MB"
    f"\r  {BAR * 5}{'▒' * 25}  56.0 MB /  340 MB"
    f"\r  {BAR * 12}{'▒' * 18}   132 MB /  340 MB"
    f"\r  {BAR * 30}   340 MB /  340 MB\r\n"
    "Successfully verified installer hash\r\n"
    "Starting package install...\r\n"
    "  \b-\b\\\b|\b/\b-\r\n"
    "Successfully installed\r\n"
)


def feed_all(raw: str, t: Tracker) -> list[str]:
    logged = []
    for p in pieces(raw):
        if not t.feed(p):
            logged.append(p)
    return logged


def test_pieces_follow_carriage_returns_backspaces_and_escapes():
    assert pieces("a\rbc\r\nd\x1b[2K\x1b[1Ge") == ["a", "bc", "de"]
    assert all(ip.is_bar(x) for x in pieces("  \b-\b\\\b|\b/"))  # winget's spinner: only its last turn, never logged
    assert pieces("ab\bc") == ["ac"]


def test_winget_lines_become_a_real_bar_then_the_steps():
    seen = []
    t = Tracker(on_change=seen.append, name="LibreOffice")
    logged = feed_all(WINGET, t)
    words = [v["words"] for v in seen]
    assert "Downloading 132 MB of 340 MB (38 %)" in words and "Downloading 340 MB of 340 MB (100 %)" in words
    mid = next(v for v in seen if v["words"].startswith("Downloading 132"))
    assert mid["phase"] == "download" and mid["done"] == 132 * 1024 ** 2 and mid["total"] == 340 * 1024 ** 2
    assert mid["pct"] == pytest.approx(38.8, abs=0.1)
    assert words.index("Checking the download") < words.index("Installing…") < words.index("Done")
    assert t.view()["phase"] == "done" and t.view()["pct"] is None
    # the log keeps the words, never the bars
    assert logged[0].startswith("Found LibreOffice") and "Successfully installed" in logged
    assert not any("340 MB" in x for x in logged) and not any(BAR in x for x in logged)


def test_the_bar_in_another_code_page_still_counts():
    t = Tracker()
    for p in pieces("Downloading https://x\r\n\r  \ufffd\ufffd\ufffd\ufffd  1.50 GB /  3.00 GB\r"):
        t.feed(p)
    assert t.view()["words"] == "Downloading 1.5 GB of 3.0 GB (50 %)"
    t2 = Tracker()
    for p in pieces("Downloading https://y\r\n\r  ███████  45%\r"):
        t2.feed(p)
    assert t2.view()["words"] == "Downloading (45 %)" and t2.view()["pct"] == 45.0


def test_playwright_through_npx_and_npm():
    t = Tracker()
    logged = feed_all("Downloading Chromium 131.0.6778.33 (playwright build v1148) from https://cdn.example/x.zip\n"
                      "|■■■■■■■■                                                                        |  10% of 150.4 MiB\n"
                      "|■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■| 100% of 150.4 MiB\n", t)
    assert t.view()["words"] == "Downloading 150 MB of 150 MB (100 %)" and len(logged) == 1
    n = Tracker()
    feed_all("npm warn deprecated something@1.0.0\nadded 3 packages in 9s\n", n)
    assert n.view()["phase"] == "done"


def test_our_own_downloads_count_bytes():
    t = Tracker()
    t.bytes(64 * 1024 ** 2, 128 * 1024 ** 2)
    assert t.view()["words"] == "Downloading 64 MB of 128 MB (50 %)" and t.view()["pct"] == 50.0
    t.bytes(3 * 1024 ** 2, None)
    assert t.view()["words"] == "Downloading… 3.0 MB so far"


def test_stream_reads_a_real_programs_carriage_returns(tmp_path, monkeypatch):
    """The real _stream on a stand-in program that prints the recorded output in bits, as winget does."""
    script = tmp_path / "fake_winget.py"
    script.write_text("import sys, time\n"
                      f"data = {WINGET.encode('utf-8')!r}\n"
                      "for i in range(0, len(data), 37):\n"
                      "    sys.stdout.buffer.write(data[i:i + 37]); sys.stdout.buffer.flush()\n"
                      "sys.exit(0)\n", encoding="utf-8")
    seen, logged = [], []
    t = Tracker(on_change=seen.append)
    code = prereq._stream([sys.executable, str(script)], 60, lambda x: None if t.feed(x) else logged.append(x))
    assert code == 0
    assert any(v["words"] == "Downloading 132 MB of 340 MB (38 %)" for v in seen) and t.view()["phase"] == "done"
    assert "Starting package install..." in logged and not any("MB /" in x for x in logged)


# -- the outcome of an install ---------------------------------------------------------------------------
def test_outcomes_from_codes_and_lines():
    assert prereq.outcome(0) == "ok"
    assert prereq.outcome(-1978335189) == "already" and prereq.outcome(0x8A15002B) == "already"
    assert prereq.outcome(0x8A150006, "Installer failed with exit code: 1602") == "cancelled"
    assert prereq.outcome(1223) == "cancelled" and prereq.outcome(-2147023673) == "cancelled"  # 0x800704C7
    assert prereq.outcome(2147954552) == "download" and prereq.outcome(-2147012894) == "download"  # 0x80072F78, ...EE2
    assert prereq.net_words(2147954552) == "the server sent a bad answer"
    assert prereq.net_words(0x80072EE2) == "it took too long"
    assert prereq.outcome(1, "Download request status is not success. 0x80072efd") == "download"
    assert prereq.outcome(0x8A150011) == "hash" and prereq.outcome(0x8A150010) == "scope"
    assert prereq.outcome(None) == "timeout" and prereq.outcome(1) == "failed"


@pytest.fixture
def pc(tmp_path):
    prog(tmp_path / "Local" / "Microsoft" / "WinGet" / "Links" / "winget.exe")
    return windows(tmp_path, {"soffice": (0, "LibreOffice 25.8.3.2"), "uv": (0, "uv 0.6.0"),
                              "git": (0, "git version 2.47.1")})


def fake(steps, made=None):
    """A stand-in installer: one (code, output) per run; ``made`` is left behind on success."""
    ran = []

    def stream(argv, timeout, line):
        code, out = steps[len(ran)]
        ran.append(argv)
        for p in pieces(out):
            line(p)
        if code == 0 and made:
            prog(made)
        return code

    stream.ran = ran
    return stream


def test_no_in_windows_box_says_so_plainly(pc, tmp_path):
    st = fake([(0x8A150006, "Starting package install...\nInstaller failed with exit code: 1602\n")])
    views = []
    out = prereq.run_install("libreoffice", lambda _: None, s=pc, stream=st, recheck=lambda: pc, progress=views.append,
                             permission=lambda: False)
    assert out["outcome"] == "cancelled" and not out["ok"]
    assert out["words"] == "You pressed No, so LibreOffice wasn't installed. Press Install to try again."
    assert views[-1]["phase"] == "failed" and len(st.ran) == 1


def test_a_broken_download_is_tried_once_more_then_said_plainly(pc, tmp_path):
    soffice = tmp_path / "Program Files" / "LibreOffice" / "program" / "soffice.exe"
    naps = []
    st = fake([(2147954552, "Downloading https://x\n"), (0, "Successfully installed\n")], made=soffice)
    out = prereq.run_install("libreoffice", lambda _: None, s=pc, stream=st, recheck=lambda: pc, sleep=naps.append,
                             permission=lambda: False)
    assert out["ok"] and naps == [prereq.RETRY_WAIT] and len(st.ran) == 2

    pc.run = lambda argv, timeout: (1, "no network")  # winget show fails too: no installer file to fetch
    st = fake([(-2147012744, ""), (-2147012744, "")])  # 0x80072F78 as a signed number
    lines = []
    out = prereq.run_install("blender", lines.append, s=pc, stream=st, recheck=lambda: pc, sleep=lambda s: None,
                             permission=lambda: False)
    assert out["words"] == "The download broke off (the server sent a bad answer). Press Install to try again."
    assert any("Trying once more" in x for x in lines)


def test_just_for_you_first_then_for_everyone(pc, tmp_path):
    git = tmp_path / "Program Files" / "Git" / "cmd" / "git.exe"
    st = fake([(0x8A150010, "No applicable installer found; see logs for more details.\n"), (0, "Successfully installed\n")],
              made=git)
    lines = []
    out = prereq.run_install("git", lines.append, s=pc, stream=st, recheck=lambda: pc, permission=lambda: False)
    assert st.ran[0][-2:] == ["--scope", "user"] and "--scope" not in st.ran[1] and out["ok"]
    assert any("Windows will ask for permission to install Git – press Yes." in x for x in lines)


def test_the_permission_box_is_watched():
    t = Tracker(admin=True)
    t.set("install")
    assert "press Yes" in t.view()["words"]
    answers = iter([True, True, False])
    stop = threading.Event()
    seen = []
    t.on_change = lambda v: seen.append(v["words"]) or (stop.set() if len(seen) >= 2 else None)
    prereq.watch_permission(t, stop, lambda: next(answers, False), every=0)
    assert seen[0] == "Waiting for you to press Yes in Windows' box" and seen[1].startswith("Installing")


class Resp(io.BytesIO):
    def __init__(self, data: bytes):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_libreoffice_own_installer_file_when_wingets_download_keeps_breaking(pc, tmp_path):
    data = b"MSI" * 5000
    sha = hashlib.sha256(data).hexdigest()
    pc.env["ROUNDTABLE_DOWNLOADS"] = str(tmp_path / "dl")
    pc.run = lambda argv, timeout: (0, f"Found LibreOffice\n  Installer Url: {DOWN}\n  Installer SHA256: {sha}\n") \
        if argv[1:2] == ["show"] else (0, "LibreOffice 25.8.3.2")
    soffice = tmp_path / "Program Files" / "LibreOffice" / "program" / "soffice.exe"
    asked = []
    views = []

    def stream(argv, timeout, line):
        asked.append(argv)
        if Path(argv[0]).name.lower().startswith("msiexec"):
            assert Path(argv[2]).read_bytes() == data and "/passive" in argv  # checked before it runs
            prog(soffice)
            return 0
        return 2147954552

    out = prereq.run_install("libreoffice", lambda _: None, s=pc, stream=stream, recheck=lambda: pc,
                             sleep=lambda s: None, permission=lambda: False, progress=views.append,
                             opener=lambda url, t=60: Resp(data))
    assert out["ok"] and out["fallback"] and len(asked) == 3
    assert any(v["words"].startswith("Downloading") and v["total"] == len(data) for v in views)
    assert not list((tmp_path / "dl").glob("*.msi"))  # the file goes once it has run

    asked.clear()  # a file that doesn't match winget's hash never runs
    out = prereq.run_install("libreoffice", lambda _: None, s=pc, stream=stream, recheck=lambda: windows(tmp_path),
                             sleep=lambda s: None, permission=lambda: False, opener=lambda url, t=60: Resp(b"tampered" * 999))
    assert not any(Path(a[0]).name.startswith("msiexec") for a in asked) and not out["ok"]
    assert out["words"].startswith("The download broke off") and not list((tmp_path / "dl").glob("*.msi"))


def test_the_installer_file_only_from_the_makers_site(pc, tmp_path):
    pc.run = lambda argv, timeout: (0, "Installer Url: https://evil.example/LibreOffice.msi\nInstaller SHA256: " + "a" * 64)
    lines = []
    prereq.run_install("libreoffice", lines.append, s=pc, stream=lambda *a: 2147954552, recheck=lambda: pc,
                       sleep=lambda s: None, permission=lambda: False, opener=lambda *a: pytest.fail("fetched"))
    assert any("wasn't on the maker's own site" in x for x in lines)


# -- found straight after the install ----------------------------------------------------------------------
def test_saved_path_is_read_into_the_apps_own_environment():
    env = {"PATH": r"C:\Windows", "USERPROFILE": r"C:\Users\me"}
    saved = [{"Path": r"C:\Windows;%TOOLS%\bin", "TOOLS": r"D:\tools"},
             {"Path": r"%USERPROFILE%\.local\bin;%LOCALAPPDATA%\nothing"}]
    added = prereq.refresh_path(env, reader=lambda: saved, sep=";")
    assert added == [r"D:\tools\bin", r"C:\Users\me\.local\bin"]
    assert env["PATH"] == r"C:\Windows;D:\tools\bin;C:\Users\me\.local\bin"
    assert prereq.refresh_path(env, reader=lambda: saved, sep=";") == []  # nothing twice


def test_uv_found_in_wingets_packages_folder(tmp_path):
    s = windows(tmp_path, {"uv": (0, "uv 0.6.0")})
    prog(tmp_path / "Local" / "Microsoft" / "WinGet" / "Packages" / "astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe" / "uv.exe")
    row = prereq.find("uv", s)
    assert row["state"] == "found" and "WinGet" in row["where"]


def test_a_job_shows_its_bar():
    from roundtable.ui.server import Job

    j = Job("x", "install", "install uv")
    assert j.view()["progress"] is None
    j.progress = {"phase": "download", "words": "Downloading 1.0 MB of 2.0 MB (50 %)"}
    assert j.view()["progress"]["words"].startswith("Downloading 1.0 MB")


def test_the_picture_makers_card_has_a_bar_while_it_downloads(tmp_path, monkeypatch):
    from roundtable.harness import picmaker

    home = tmp_path / "home"
    picmaker._update(home, status="installing")
    picmaker._progress.clear()
    assert picmaker.card(home) is None
    t = Tracker(on_change=lambda v: picmaker._progress.update(v))
    t.bytes(40 * 1024 ** 2, 130 * 1024 ** 2)
    c = picmaker.card(home)
    assert c["kind"] == "installing" and c["progress"]["words"] == "Downloading 40 MB of 130 MB (30 %)"
    picmaker._progress.clear()
