"""The picture maker (1.6.1; the owner: "it should give the option to install it automatically if needed or just
install it and give the user a notification thats it", and then: "dont use edge use something else").

Pictures of pages (the looks' mock-ups, the app's screens, the live view) need something that can take them:
Playwright when it's there, else the harness's own copy of Google's **chrome-headless-shell** ("Chrome for Testing",
the build made for automated pictures; pageshot.py takes the pictures with it). Microsoft Edge is never used, nor the
owner's own Chrome. When the harness has no copy yet:

* with **Install helper tools by myself** on (Settings; on by default) the harness downloads it by itself, in the
  background, into the app's own folder (``<app home>/tools/picture-maker/``: no administrator rights, no Node.js),
  then takes the pictures that were waiting and leaves one plain notice: "Installed the picture maker so the looks
  have pictures.";
* with it off, a card asks "Install it" (one tap);
* if the install fails, a card says why, with Try again.

Where it comes from: Google's Chrome for Testing lists (:data:`LISTS`, on googlechromelabs.github.io) name the newest
good Stable build and its zip on storage.googleapis.com. Nothing is pinned silently: the version installed is kept
in ``picture-maker.json`` (``shell``) and in the folder's ``installed.json``. The download is checked (its size
and MD5 against what Google's storage said, the zip opens whole, the program is in it) and unzipped without any path leaving the
folder. It never skips pictures silently.
"""

from __future__ import annotations

import json
import os
import platform as _platform
import shutil
import stat
import sys
import threading
import time
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Callable

FILE = "picture-maker.json"
LISTS = ("https://googlechromelabs.github.io/chrome-for-testing/last-known-good-versions-with-downloads.json",
         "https://googlechromelabs.github.io/chrome-for-testing/known-good-versions-with-downloads.json")
DOWNLOAD_HOST = "https://storage.googleapis.com/"
PLATFORMS = ("win64", "win32", "linux64", "linux-arm64", "mac-x64", "mac-arm64")
MIN_BYTES = 10_000_000  # a real chrome-headless-shell zip is about 130 MB; anything this small is broken
DONE_WORDS = "Installed the picture maker so the looks have pictures."
OFF_WORDS = "The looks have no pictures yet: this computer has no picture maker. Install it?"
_lock = threading.Lock()
_thread: list[threading.Thread] = []


def _home(home: Path | None = None) -> Path:
    if home is not None:
        return Path(home)
    from ..desktop import app_home

    return app_home()


def tools_dir(home: Path | None = None) -> Path:
    return _home(home) / "tools" / "picture-maker"


def state(home: Path | None = None) -> dict[str, Any]:
    try:
        data = json.loads((_home(home) / FILE).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict[str, Any], home: Path | None = None) -> None:
    h = _home(home)
    h.mkdir(parents=True, exist_ok=True)
    (h / FILE).write_text(json.dumps(data, indent=2), encoding="utf-8")


def _update(home: Path | None = None, **changes: Any) -> dict[str, Any]:
    with _lock:
        data = {**state(home), **changes}
        _save(data, home)
        return data


def auto_on(home: Path | None = None) -> bool:
    """Settings → "Install helper tools by myself" (on unless the owner turned it off)."""
    return state(home).get("auto", True) is not False


def set_auto(on: bool, home: Path | None = None) -> dict[str, Any]:
    return _update(home, auto=bool(on))


def platform_key(system: str | None = None, machine: str | None = None, bits64: bool | None = None) -> str | None:
    """Chrome for Testing's name for this computer (win64, linux64, mac-arm64…), or None when it has no build."""
    system = system if system is not None else sys.platform
    machine = (machine if machine is not None else _platform.machine()).lower()
    bits64 = bits64 if bits64 is not None else sys.maxsize > 2 ** 32
    if system.startswith("win"):
        return "win64" if bits64 else "win32"
    if system.startswith("linux"):
        return "linux64" if machine in ("x86_64", "amd64") else "linux-arm64" if machine in ("aarch64", "arm64") else None
    if system == "darwin":
        return "mac-arm64" if machine in ("arm64", "aarch64") else "mac-x64"
    return None


def exe_in_zip(plat: str) -> str:
    """Where the program sits inside Google's zip."""
    return f"chrome-headless-shell-{plat}/chrome-headless-shell" + (".exe" if plat.startswith("win") else "")


def shell_path(home: Path | None = None, exists: Callable[[str], bool] = os.path.isfile) -> str | None:
    """The harness's own chrome-headless-shell, once installed here; else None."""
    shell = state(home).get("shell") or {}
    p = shell.get("path") if isinstance(shell, dict) else None
    if not p:
        return None
    try:
        inside = Path(p).resolve().is_relative_to(tools_dir(home).resolve())
    except (OSError, ValueError):
        inside = False
    return p if inside and exists(p) else None


def maker() -> str:
    """"playwright", "picture-maker" (the harness's own chrome-headless-shell) or "" (nothing takes pictures here)."""
    from . import look, pageshot

    if look.renderer():
        return "playwright"
    if pageshot.browser():
        return "picture-maker"
    return ""


def remember(look_dir: Path, ids: list[str], home: Path | None = None) -> None:
    """Looks waiting for their pictures: taken once the picture maker is in."""
    with _lock:
        data = state(home)
        waiting = [w for w in data.get("waiting") or [] if w.get("dir") != str(look_dir)]
        waiting.append({"dir": str(look_dir), "ids": list(ids), "at": _now()})
        data["waiting"] = waiting[-20:]
        _save(data, home)


def needed(look_dir: Path | None = None, ids: list[str] | None = None, home: Path | None = None,
           start: bool = True) -> str:
    """No picture maker: what to say, and (with the switch on) the install starts in the background."""
    if look_dir is not None and ids:
        remember(look_dir, ids, home)
    st = state(home)
    if st.get("status") == "installing":
        return "The picture maker is being installed: the pictures come by themselves when it's ready."
    if not auto_on(home):
        _update(home, status="ask", why="")
        return OFF_WORDS
    if start:
        begin(home)
        return "Installing the picture maker (about 130 MB, once): the pictures come by themselves when it's ready."
    return OFF_WORDS


def begin(home: Path | None = None, opener: Callable[..., Any] | None = None, wait: bool = False) -> None:
    """Install in the background (one at a time)."""
    with _lock:
        if _thread and _thread[0].is_alive():
            return
        t = threading.Thread(target=lambda: install(home, opener), daemon=True, name="picture-maker")
        _thread[:] = [t]
    t.start()
    if wait:
        t.join()


def _open(url: str, timeout: float = 60.0):
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": "darkness-harness-picture-maker"})
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - https addresses checked by the callers


def _read_json(url: str, opener: Callable[..., Any]) -> Any:
    with opener(url, 60) as r:
        return json.loads(r.read(20_000_000).decode("utf-8"))


def _pick(downloads: Any, plat: str) -> str | None:
    for d in (downloads or {}).get("chrome-headless-shell") or []:
        if isinstance(d, dict) and d.get("platform") == plat and isinstance(d.get("url"), str):
            return d["url"]
    return None


def find_download(plat: str, opener: Callable[..., Any] | None = None) -> dict[str, str]:
    """{version, url} of the newest good Stable chrome-headless-shell for ``plat``, from Google's own lists."""
    opener = opener or _open
    why = "Google's list of builds didn't answer"
    try:
        data = _read_json(LISTS[0], opener)
        stable = ((data or {}).get("channels") or {}).get("Stable") or {}
        url = _pick(stable.get("downloads"), plat)
        if url and stable.get("version"):
            return {"version": str(stable["version"]), "url": url}
        why = f"Google's list has no picture maker for {plat}"
    except Exception as ex:  # noqa: BLE001 - try the longer list
        why = f"Google's list of builds didn't answer ({str(ex).strip()[:120]})"
    try:
        data = _read_json(LISTS[1], opener)
        for v in reversed((data or {}).get("versions") or []):
            url = _pick((v or {}).get("downloads"), plat)
            if url and v.get("version"):
                return {"version": str(v["version"]), "url": url}
    except Exception as ex:  # noqa: BLE001
        why = f"Google's list of builds didn't answer ({str(ex).strip()[:120]})"
    raise RuntimeError(why)


_progress: dict[str, Any] = {}  # how far the download has got (1.6.2): {done, total, words}, shown on the card


def progress() -> dict[str, Any] | None:
    return dict(_progress) if _progress else None


def _download(url: str, dest: Path, opener: Callable[..., Any],
              on_bytes: Callable[[int, int | None], None] | None = None) -> int:
    """The zip into ``dest``; its size (and Google's MD5, when its storage sends one) checked. Returns the bytes.
    ``on_bytes(done, total)`` after each piece (the card's bar)."""
    import base64
    import hashlib

    if not url.startswith(DOWNLOAD_HOST):
        raise RuntimeError("the download wasn't on Google's own storage, so it was refused")
    got = 0
    md5 = hashlib.md5()  # noqa: S324 - only to compare with the storage's own checksum
    with opener(url, 120) as r, open(dest, "wb") as f:
        headers = getattr(r, "headers", None) or {}
        try:
            size = int(headers.get("Content-Length") or 0) or None
        except (TypeError, ValueError):
            size = None
        hashes = headers.get_all("x-goog-hash") if hasattr(headers, "get_all") else [headers.get("x-goog-hash")]
        want_md5 = next((h.split("=", 1)[1].strip() for v in hashes or [] if v for h in str(v).split(",")
                         if h.strip().startswith("md5=")), None)
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            got += len(chunk)
            md5.update(chunk)
            f.write(chunk)
            if on_bytes:
                on_bytes(got, size)
    if size is not None and got != size:
        raise RuntimeError(f"the download stopped part-way ({got} of {size} bytes)")
    if want_md5 and base64.b64encode(md5.digest()).decode() != want_md5:
        raise RuntimeError("the download doesn't match Google's own checksum")
    if got < MIN_BYTES:
        raise RuntimeError(f"the download was too small to be the picture maker ({got} bytes)")
    return got


def _member_target(name: str, dest: Path) -> Path:
    """Where a zip entry goes, or an error when it would land outside ``dest`` (zip-slip)."""
    clean = name.replace("\\", "/")
    parts = PurePosixPath(clean).parts
    if not clean or clean.startswith("/") or (len(clean) > 1 and clean[1] == ":") or ".." in parts:
        raise RuntimeError(f"the zip has a file that points outside its folder ({name[:80]}), so it was refused")
    target = (dest / clean).resolve()
    if not target.is_relative_to(dest.resolve()):
        raise RuntimeError(f"the zip has a file that points outside its folder ({name[:80]}), so it was refused")
    return target


def safe_extract(zip_path: Path, dest: Path, must_have: str) -> Path:
    """Unzip into ``dest``: the zip must open whole and hold ``must_have``; no entry may leave ``dest`` or be a link."""
    dest.mkdir(parents=True, exist_ok=True)
    try:
        zf = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as ex:
        raise RuntimeError(f"the download isn't a whole zip ({str(ex)[:80]})") from ex
    with zf:
        infos = zf.infolist()
        names = {i.filename.replace("\\", "/") for i in infos}
        if must_have not in names:
            raise RuntimeError("the download doesn't hold the picture maker")
        for i in infos:  # every entry checked before anything is written
            _member_target(i.filename, dest)
            if stat.S_ISLNK(i.external_attr >> 16):
                raise RuntimeError(f"the zip has a link in it ({i.filename[:80]}), so it was refused")
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"the download is damaged ({bad[:80]})")
        for i in infos:
            target = _member_target(i.filename, dest)
            if i.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(i) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            mode = (i.external_attr >> 16) & 0o777
            if os.name != "nt" and mode:
                os.chmod(target, mode & 0o755)
    exe = _member_target(must_have, dest)
    if os.name != "nt":
        os.chmod(exe, 0o755)
    return exe


def install(home: Path | None = None, opener: Callable[..., Any] | None = None,
            plat: str | None = None) -> dict[str, Any]:
    """Google's chrome-headless-shell into the app's own folder, then the waiting pictures. Never raises."""
    opener = opener or _open
    _update(home, status="installing", why="", at=_now())
    plat = plat or platform_key()
    if not plat:
        return _update(home, status="failed", why="Google makes no picture maker for this kind of computer, so the "
                                                    "looks can't have pictures here. Tap Show me the looks to have "
                                                    "them drawn instead.")
    d = tools_dir(home)
    _progress.clear()
    try:
        d.mkdir(parents=True, exist_ok=True)
        found = find_download(plat, opener)
        part = d / "download.part"
        from ..installprogress import Tracker

        tracker = Tracker(on_change=lambda v: _progress.update(v))
        size = _download(found["url"], part, opener, on_bytes=tracker.bytes)
        tracker.set("check", "Unpacking the picture maker")
        stage = d / f".staging-{os.getpid()}"
        shutil.rmtree(stage, ignore_errors=True)
        try:
            safe_extract(part, stage, exe_in_zip(plat))
            final = d / found["version"]
            shutil.rmtree(final, ignore_errors=True)
            stage.rename(final)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
            part.unlink(missing_ok=True)
        for old in d.iterdir():  # earlier copies of our own picture maker
            if old.is_dir() and old.name != found["version"] and not old.name.startswith("."):
                shutil.rmtree(old, ignore_errors=True)
        exe = final / exe_in_zip(plat)
        shell = {"version": found["version"], "platform": plat, "url": found["url"], "path": str(exe),
                 "bytes": size, "at": _now()}
        (d / "installed.json").write_text(json.dumps(shell, indent=2), encoding="utf-8")
    except Exception as ex:  # noqa: BLE001 - said on a card, with Try again
        reason = str(ex).strip()[:200] or type(ex).__name__
        if isinstance(ex, OSError) and not isinstance(ex, FileNotFoundError):
            reason = f"no connection to Google, or the disk is full: {reason}"
        _progress.clear()
        return _update(home, status="failed", why=f"The picture maker didn't install ({reason}). Check the internet, "
                                                  "then tap Try again.")
    _progress.clear()
    _update(home, shell=shell)
    made = _take_waiting(home)
    return _update(home, status="done", why="", done_at=_now(), notice=DONE_WORDS, seen=False, made=made)


def _take_waiting(home: Path | None = None) -> int:
    from . import look

    n = 0
    for w in state(home).get("waiting") or []:
        try:
            r = look.render_mockups(Path(w["dir"]), list(w.get("ids") or []))
            n += sum(len(v) for v in (r.get("pictures") or {}).values())
        except Exception:  # noqa: BLE001
            continue
    _update(home, waiting=[])
    return n


def card(home: Path | None = None) -> dict[str, Any] | None:
    """What the Hall shows: {kind: notice | failed | ask, text, button?} or None."""
    st = state(home)
    s = st.get("status")
    if s == "done" and not st.get("seen"):
        return {"kind": "notice", "text": st.get("notice") or DONE_WORDS}
    if s == "failed":
        return {"kind": "failed", "text": st.get("why") or "The picture maker didn't install.", "button": "Try again"}
    if s == "ask":
        return {"kind": "ask", "text": OFF_WORDS, "button": "Install it"}
    if s == "installing" and _progress:  # the bar while it downloads (1.6.2)
        return {"kind": "installing", "text": "Installing the picture maker (once).", "progress": progress()}
    return None


def seen(home: Path | None = None) -> None:
    _update(home, seen=True)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
