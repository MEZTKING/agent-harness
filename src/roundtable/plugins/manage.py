"""Managing plugins: list, add, remove, switch on and off, settings. Shared by the CLI and the app.

State lives in custom.yaml next to harness.yaml, under ``plugins:``::

    plugins:
      token-saver: {enabled: true, settings: {min_bytes: 2000}}
      cost-log: {enabled: true}
      my-plugin: {enabled: true, source: ./my-plugin, path: <app home>/plugin-code/my-plugin,
                  permissions: [network], version: 1.0.0, settings: {}}

Installing: every plugin's code is kept in ``<app home>/plugin-code/<id>/`` and loaded from
there (added to the end of Python's path). A local folder is copied there (``link=True``
uses it where it is, for writing your own); a git URL is cloned and then copied; a pip
package is downloaded as a wheel to read its manifest, then installed there with
``pip install --target``. Copying is what works in the Windows app, which has no pip of
its own; only pip packages (and plugins that list dependencies) need Python on the computer.

Nothing is installed until the owner has seen what the plugin asks for and said yes
(``confirm``). Built-in plugins are trusted and can't be removed, only switched off.

Every installed plugin runs in its own box (``sandbox.py``) unless the owner switched on
``trusted: true`` for it (``set_trusted``, behind a plain warning). A plugin with compiled parts
is refused before anything is asked, unless it asks to run programs.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Callable

from ..harness.config import find_config, load_custom, merge_custom, parse_config, save_custom
from .api import PluginError
from .builtin import BUILTIN_MANIFESTS
from .host import PluginHost, code_home, plugins_home
from .manifest import SKIP, Manifest, check_api, find_manifest, project_dependencies
from ..core.files import remove_tree
from . import getsource
from ..brand import NAME

Confirm = Callable[[Manifest], bool]
Runner = Callable[..., Any]


TRUST_WARNING = (f"A Trusted plugin runs as {NAME} itself, outside its box: it can use the internet, every file on "
                 "this computer, your programs and your saved keys, whatever it says it needs. Only trust a "
                 "plugin you wrote yourself or have read.")


class NeedsSure(PluginError):
    """Making a plugin Trusted waits for the owner to read the warning and say yes."""

    def __init__(self, item: Any):
        super().__init__(TRUST_WARNING)
        self.item = item


class NeedsOk(PluginError):
    """The owner hasn't said yes to what the plugin asks for yet."""

    def __init__(self, manifest: Manifest):
        super().__init__(f"{manifest.name} needs your OK first")
        self.manifest = manifest


# -- state in custom.yaml ---------------------------------------------------------------
def _path(harness_path: str | Path | None) -> Path:
    return find_config(str(harness_path) if harness_path else None)


def _raw(path: Path) -> dict[str, Any]:
    import yaml

    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _save(path: Path, custom: dict[str, Any]) -> None:
    """Check the whole merged config still loads, then write custom.yaml."""
    parse_config(merge_custom(_raw(path), custom), path)
    save_custom(path, custom)


def _entry(custom: dict[str, Any], pid: str) -> dict[str, Any]:
    plugins = custom.get("plugins")
    if not isinstance(plugins, dict):
        plugins = custom["plugins"] = {}
    entry = plugins.get(pid)
    if not isinstance(entry, dict):
        entry = plugins[pid] = {}
    return entry


def _host(path: Path) -> PluginHost:
    return PluginHost.from_config(parse_config(merge_custom(_raw(path), load_custom(path)), path))


def _known(path: Path, pid: str):
    host = _host(path)
    host.close()  # only its facts are wanted here: no box stays running
    item = host.get(pid)
    if item is None:
        raise PluginError(f"there's no plugin {pid!r}; `roundtable plugin list` shows the ones you have")
    return item


# -- reading ----------------------------------------------------------------------------
def list_plugins(harness_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Every plugin with its manifest, permissions, status and settings (for the app's card)."""
    path = _path(harness_path)
    from .sandbox import BUILTIN_WORDS, TRUSTED_WORDS, supported

    state = (parse_config(merge_custom(_raw(path), load_custom(path)), path).plugins or {})
    host = _host(path)
    host.close()
    boxed_words = supported()["words"]
    out = []
    for p in host.plugins:
        trusted = bool((state.get(p.id) or {}).get("trusted")) and not p.builtin
        out.append({**p.manifest.view(), "builtin": p.builtin, "enabled": p.enabled, "status": p.status,
                    "boxed": not p.builtin and not trusted, "trusted": trusted,
                    "box_words": BUILTIN_WORDS if p.builtin else TRUSTED_WORDS if trusted else boxed_words,
                    "problem": p.problem, "source": (state.get(p.id) or {}).get("source", "built in" if p.builtin
                                                                                  else ""),
                    "folder": str(plugins_home() / p.id),
                    "settings": [s.view(p.settings.get(k, s.default)) for k, s in p.manifest.settings.items()]})
    return out


def get_settings(harness_path: str | Path | None, pid: str) -> dict[str, Any]:
    p = _known(_path(harness_path), pid)
    return {k: p.settings.get(k, s.default) for k, s in p.manifest.settings.items()}


# -- changing -----------------------------------------------------------------------------
def set_enabled(harness_path: str | Path | None, pid: str, enabled: bool, confirm: Confirm | None = None) -> dict:
    """Switch a plugin on or off. Switching on one that asks for more than it was allowed asks again."""
    path = _path(harness_path)
    item = _known(path, pid)
    custom = load_custom(path)
    entry = _entry(custom, pid)
    if enabled and not item.builtin:
        manifest = find_manifest(Path(entry.get("path") or item.path))
        check_api(manifest)
        if set(manifest.permissions) - set(entry.get("permissions") or []):
            if confirm is None or not confirm(manifest):
                raise NeedsOk(manifest)
            entry["permissions"] = list(manifest.permissions)
    entry["enabled"] = bool(enabled)
    _save(path, custom)
    return {"id": pid, "enabled": bool(enabled)}


def set_trusted(harness_path: str | Path | None, pid: str, trusted: bool, sure: bool = False) -> dict[str, Any]:
    """Let an installed plugin run as the app itself (``trusted``), or put it back in its box.

    Trusting asks first: without ``sure`` it raises ``NeedsSure`` with the warning to show.
    """
    path = _path(harness_path)
    item = _known(path, pid)
    if item.builtin:
        raise PluginError(f"{item.manifest.name} comes with {NAME}: it always runs as the app")
    if trusted and not sure:
        raise NeedsSure(item)
    custom = load_custom(path)
    entry = _entry(custom, pid)
    if trusted:
        entry["trusted"] = True
    else:
        entry.pop("trusted", None)
    _save(path, custom)
    return {"id": pid, "trusted": bool(trusted)}


def refuse_compiled(manifest: Manifest, folder: Path) -> None:
    """Compiled parts can't be watched in the box: refused unless the plugin asks to run programs."""
    from .host import compiled_words
    from .sandbox import compiled_files

    if "shell" in manifest.permissions:
        return
    found = compiled_files(folder)
    if found:
        raise PluginError(compiled_words(manifest.name, found))


def set_settings(harness_path: str | Path | None, pid: str, values: dict[str, Any]) -> dict[str, Any]:
    """Change some settings (checked against the plugin's schema); returns all of them."""
    path = _path(harness_path)
    item = _known(path, pid)
    clean = item.manifest.coerce_settings(values)
    custom = load_custom(path)
    entry = _entry(custom, pid)
    entry["settings"] = {**(entry.get("settings") or {}), **clean}
    _save(path, custom)
    return get_settings(path, pid)


def remove_plugin(harness_path: str | Path | None, pid: str, purge: bool = False) -> None:
    """Forget a plugin and delete its copied code; its data folder stays unless ``purge``."""
    if pid in BUILTIN_MANIFESTS:
        raise PluginError(f"{BUILTIN_MANIFESTS[pid].name} comes with {NAME}: switch it off instead "
                          f"(`roundtable plugin disable {pid}`)")
    path = _path(harness_path)
    custom = load_custom(path)
    entry = (custom.get("plugins") or {}).get(pid)
    if entry is None:
        raise PluginError(f"there's no plugin {pid!r} in custom.yaml")
    code = Path(str(entry.get("path") or ""))
    if not entry.get("linked") and code.is_dir() and code_home() in code.resolve().parents:
        remove_tree(code)
    if purge:
        remove_tree(plugins_home() / pid)
    del custom["plugins"][pid]
    _save(path, custom)


# -- installing -----------------------------------------------------------------------------
STAGE_MINUTES = 30  # a download shown for the owner's yes is kept this long, so saying yes doesn't fetch it again


def source_kind(source: str) -> str:
    """folder · zip · github · git · url-zip · pip · missing · unknown (``getsource.kind``)."""
    return getsource.kind(source)


def _python() -> str:
    """A Python with pip: this one, or (in the Windows app, which has none) one on the computer."""
    if not getattr(sys, "frozen", False):
        return sys.executable
    for name in ("py", "python", "python3"):
        found = shutil.which(name)
        # Windows' "python" in WindowsApps is only a link to the Microsoft Store: it runs nothing
        if found and "windowsapps" not in found.lower().replace("/", "\\"):
            return found
    raise PluginError("Adding a plug-in by its package name needs Python on this computer. Install Python on the "
                      "Tools page (one tap), or paste the plug-in's GitHub link instead.")


def _run(runner: Runner, cmd: list[str], what: str) -> None:
    try:
        res = runner(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise PluginError(f"{what} needs Python on this computer. Install Python on the Tools page (one tap), "
                          "then press Add again.") from None
    except OSError as e:
        raise PluginError(getsource.os_words(e, what)) from None
    if getattr(res, "returncode", 1) != 0:
        out = ((getattr(res, "stderr", "") or getattr(res, "stdout", "") or "").strip())
        low = out.lower()
        if "no matching distribution" in low or "could not find a version" in low or "404" in low:
            words = (f"{what} didn't work: there's no package by that name. Check the name, or paste the plug-in's "
                     "GitHub link instead.")
        elif any(w in low for w in ("connection", "timed out", "temporary failure", "network", "ssl")):
            words = f"{what} didn't work: the internet connection broke off. Check it, then press Add again."
        else:
            words = f"{what} didn't work. Check the name or link and press Add again; More shows pip's own words."
        raise getsource.SourceError(words, detail=out)


def _stage_dir(key: str) -> Path:
    import hashlib

    return code_home().parent / "plugin-staging" / hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _staged(key: str) -> Path | None:
    """What was downloaded for ``key`` a moment ago (to show the owner), if it's still fresh."""
    import time

    d = _stage_dir(key)
    done = d / ".fetched"
    try:
        if done.is_file() and time.time() - done.stat().st_mtime < STAGE_MINUTES * 60:
            return Path(done.read_text(encoding="utf-8").strip())
    except OSError:
        return None
    return None


def drop_staged(key: str) -> None:
    remove_tree(_stage_dir(key))


def fetch(source: str, runner: Runner = subprocess.run, tracker: Any = None, opener: Any = None,
          sleep: Any = None, commit: str = "", key: str = "") -> Path:
    """The folder holding the plug-in's files, fetched into the staging folder (kept a while for the owner's yes,
    then reused). A folder on this computer is used where it is."""
    import time

    source = getsource.clean(source)
    kind = source_kind(source)
    if kind == "folder":
        return Path(source).expanduser().resolve()
    if kind in ("missing", "unknown"):
        raise PluginError(getsource.kind_words(source, kind))
    key = key or f"{source}@{commit}"
    again = _staged(key)
    if again is not None and again.is_dir():
        return again
    stage = _stage_dir(key)
    remove_tree(stage)
    try:
        stage.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise PluginError(getsource.os_words(e, str(stage.parent))) from None
    kw: dict[str, Any] = {"sleep": sleep or time.sleep}
    try:
        if kind == "github":
            folder = getsource.fetch_github(getsource.github(source), stage, runner, opener, tracker, commit=commit,
                                            **kw)
        elif kind == "git":
            folder = getsource.fetch_git(source, stage, runner, tracker, commit=commit, **kw)
        elif kind == "zip":
            if tracker is not None:
                tracker.set("check", "Unpacking the zip…")
            folder = getsource.unzip(Path(source).expanduser(), stage / "unzipped")
        elif kind == "url-zip":
            z = getsource.download(source, stage / "download.zip", "the zip file", opener, tracker, **kw)
            folder = getsource.unzip(z, stage / "unzipped")
        else:  # pip
            if tracker is not None:
                tracker.set("download", f"Downloading {source}…")
            _run(runner, [_python(), "-m", "pip", "download", "--no-deps", "--only-binary=:all:", "-d",
                          str(stage / "dl"), source], "Downloading the plug-in with pip")
            wheels = sorted((stage / "dl").glob("*.whl"))
            if not wheels:
                raise PluginError(f"pip found no ready-made package (wheel) for {source}, so it can't be added. "
                                  "Paste the plug-in's GitHub link instead.")
            with zipfile.ZipFile(wheels[0]) as z:  # a wheel is a zip: reading it runs nothing
                for name in z.namelist():
                    getsource._target(name, stage / "wheel")
                z.extractall(stage / "wheel")
            folder = stage / "wheel"
    except OSError as e:
        remove_tree(stage)
        raise PluginError(getsource.os_words(e)) from None
    except Exception:
        remove_tree(stage)
        raise
    (stage / ".fetched").write_text(str(folder), encoding="utf-8")
    return folder


def read_manifest(folder: Path, where: str) -> Manifest:
    """The plug-in's manifest, or a plain sentence of what the folder is instead."""
    try:
        manifest = find_manifest(folder)
    except PluginError as e:
        if "no plugin found" in str(e):
            raise PluginError(getsource.not_a_plugin(folder, where)) from None
        if "needs a newer" in str(e) or "Python 3.11" in str(e):
            raise
        raise PluginError(f"{where} has a mistake in its roundtable-plugin.toml ({e}). Tell whoever made it, or make "
                          "your own with Make a plug-in.") from None
    check_api(manifest)
    return manifest


def _install(source: str, kind: str, folder: Path, code: Path, runner: Runner, link: bool) -> Path:
    if kind == "pip":
        _run(runner, [_python(), "-m", "pip", "install", "--quiet", "--target", str(code), source],
             "Installing the plug-in with pip")
        return code
    if link and kind == "folder":
        return folder
    shutil.copytree(folder, code, ignore=shutil.ignore_patterns(*SKIP))
    deps = project_dependencies(folder)
    if deps:
        _run(runner, [_python(), "-m", "pip", "install", "--quiet", "--target", str(code / ".deps"), *deps],
             "Installing what the plug-in needs")
    return code


def start_check(code: Path, manifest: Manifest) -> str:
    """"" when the plug-in starts in its box, else why not (plain words). The box is stopped straight after."""
    import tempfile as _tf

    from .sandbox import boxed_plugin

    with _tf.TemporaryDirectory(prefix="plugin-check-", ignore_cleanup_errors=True) as d:
        try:
            boxed_plugin(Path(code), manifest, list(manifest.permissions), Path(d)).stop()
        except PluginError as e:
            return str(e)
        except Exception as e:  # noqa: BLE001 - whatever stops it, said plainly
            return f"{type(e).__name__}: {e}"
    return ""


def _swap(new: Path, code: Path) -> None:
    """Put the new copy where the old one is: the old one is only removed once the new one is in place."""
    old = code.with_name(code.name + ".old")
    remove_tree(old)
    if code.exists():
        code.rename(old)
    try:
        new.rename(code)
    except OSError:
        if old.exists() and not code.exists():
            old.rename(code)  # put the old one back
        raise
    remove_tree(old)


def add_plugin(harness_path: str | Path | None, source: str, confirm: Confirm, runner: Runner = subprocess.run,
               link: bool = False, tracker: Any = None, opener: Any = None, sleep: Any = None, commit: str = "",
               check_start: bool = True) -> dict[str, Any]:
    """Install a plug-in from a folder, a zip, a GitHub or git link or a pip package, once the owner says yes.

    The new copy is made beside the old one and only swapped in once it is complete (and, for an update, once it
    starts in its box), so a failed update keeps the plug-in that was there. ``tracker`` (an
    ``installprogress.Tracker``) follows it; a broken download is tried again once."""
    path = _path(harness_path)
    source = getsource.clean(source)
    kind = source_kind(source)
    where = (getsource.github(source).label if kind == "github" else Path(source).name if kind in ("folder", "zip")
             else source)
    key = f"{source}@{commit}"
    folder = fetch(source, runner, tracker, opener, sleep, commit, key)
    if tracker is not None:
        tracker.set("check", "Checking what it asks for…")
    manifest = read_manifest(folder, where)
    if manifest.id in BUILTIN_MANIFESTS:
        raise PluginError(f"{manifest.id!r} is the name of a plug-in that comes with {NAME}; "
                          "the plug-in needs another id")
    refuse_compiled(manifest, folder)
    if not confirm(manifest):
        raise NeedsOk(manifest)  # the download stays staged a while: saying yes doesn't fetch it again
    if tracker is not None:
        tracker.set("install", f"Adding {manifest.name}…")
    code = code_home() / manifest.id
    updating = code.exists()
    warning = ""
    try:
        code.parent.mkdir(parents=True, exist_ok=True)
        if code.exists() and code.resolve() == folder.resolve():
            where_ = code  # adding the installed copy again: keep it where it is
        elif link and kind == "folder":
            where_ = folder
        else:
            new = code.with_name(code.name + ".new")
            remove_tree(new)
            try:
                _install(source, kind, folder, new, runner, link=False)
                refuse_compiled(manifest, new)  # what pip brought with it
                problem = start_check(new, manifest) if check_start else ""
                if problem and updating:
                    raise PluginError(f"The new version of {manifest.name} couldn't start in its box ({problem}), "
                                      "so the one you had is kept. Tell whoever made it.")
                if problem:
                    warning = (f"{manifest.name} was added, but it couldn't start in its box ({problem}). It shows "
                               "as broken until it's fixed: tell whoever made it, or take it away.")
                _swap(new, code)
            except BaseException:
                remove_tree(new)
                raise
            where_ = code
    except OSError as e:
        raise PluginError(getsource.os_words(e, str(code.parent)) + (" The plug-in you had is kept." if updating
                                                                        else "")) from None
    drop_staged(key)
    custom = load_custom(path)
    old = (custom.get("plugins") or {}).get(manifest.id) or {}
    custom.setdefault("plugins", {})[manifest.id] = {
        "enabled": True, "source": source, "path": str(where_), "linked": Path(where_).resolve() != code.resolve(),
        "version": manifest.version, "permissions": list(manifest.permissions),
        "settings": dict(old.get("settings") or {})}
    _save(path, custom)
    if tracker is not None:
        tracker.set("done", f"{manifest.name} added")
    out = {**manifest.view(), "path": str(where_), "updated": updating}
    if warning:
        out["warning"] = warning
    return out


# -- the app's JSON API (/api/plugins...) --------------------------------------------------
def api(method: str, subpath: str = "", query: dict[str, Any] | None = None, body: Any = None,
        harness_path: str | Path | None = None, cfg: Any = None, runner: Runner = subprocess.run) -> tuple[int, Any]:
    """One entry point for the desktop app. Returns (HTTP status, JSON-able reply).

    GET  /api/plugins                        {"plugins": [...]}
    POST /api/plugins  {"action": "enable"|"disable", "id", "confirmed": [permissions]}
                       {"action": "settings", "id", "values": {...}}
                       {"action": "remove", "id", "purge": false}
                       {"action": "trust", "id", "trusted": true|false, "sure": false}
                       {"action": "add", "source", "confirmed": [permissions], "link": false}
         A reply {"ok": false, "needs_ok": {manifest}} means: show its permissions, ask, and
         send the same request again with "confirmed" set to them. {"ok": false, "needs_sure":
         {"id", "name", "warning"}} means: show the warning, and send it again with "sure": true.
    ANY  /api/plugins/<id>/<path>            the plugin's own routes
    """
    sub = subpath.strip("/")
    harness_path = harness_path or (getattr(cfg, "path", None) if cfg is not None else None)
    try:
        if sub:
            pid, _, rest = sub.partition("/")
            host = cfg.plugin_host() if cfg is not None else _host(_path(harness_path))
            return host.route(method, pid, rest, query, body)
        if method.upper() == "GET":
            return 200, {"plugins": list_plugins(harness_path)}
        reply = _action(harness_path, body or {}, runner)
        if cfg is not None:
            cfg._shared.pop("plugin_host", None)  # the next run loads the plugins afresh
        return 200, {"ok": True, **reply}
    except NeedsOk as e:
        return 200, {"ok": False, "needs_ok": e.manifest.view(),
                     "message": f"{e.manifest.name} asks for: " + (", ".join(
                         p["words"] for p in e.manifest.view()["permissions"]) or "nothing special")}
    except NeedsSure as e:
        return 200, {"ok": False, "needs_sure": {"id": e.item.id, "name": e.item.manifest.name,
                                                 "warning": TRUST_WARNING}, "message": TRUST_WARNING}
    except (PluginError, ValueError, FileNotFoundError) as e:
        return 400, {"ok": False, "error": str(e), **({"detail": e.detail} if getattr(e, "detail", "") else {})}
    except OSError as e:
        return 400, {"ok": False, "error": getsource.os_words(e)}


def _action(harness_path: Any, body: dict[str, Any], runner: Runner) -> dict[str, Any]:
    action, pid = body.get("action"), str(body.get("id") or "")
    confirmed = set(body.get("confirmed") or [])

    def ok(m: Manifest) -> bool:
        return set(m.permissions) <= confirmed

    if action in ("enable", "disable"):
        return set_enabled(harness_path, pid, action == "enable", confirm=ok)
    if action == "settings":
        return {"settings": set_settings(harness_path, pid, dict(body.get("values") or {}))}
    if action == "trust":
        return set_trusted(harness_path, pid, bool(body.get("trusted", True)), sure=bool(body.get("sure")))
    if action == "remove":
        remove_plugin(harness_path, pid, purge=bool(body.get("purge")))
        return {"removed": pid}
    if action == "add":
        return {"added": add_plugin(harness_path, str(body.get("source") or ""), ok, runner=runner,
                                    link=bool(body.get("link")))}
    raise PluginError("action must be enable, disable, settings, trust, remove or add")
