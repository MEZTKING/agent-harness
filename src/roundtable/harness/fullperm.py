"""Full permission (1.6.1; the owner: "make an option to allow full permission"). Both off by default.

* **One project** ("Allow everything in this project", the fourth button on a command card): kept in the app's
  own home (``full-permission.json``), never in the project, so a plan, a model, a repository file or a hub request
  can't turn it on. It is tied to the project's folder: its real path and the folder's own identity (device and
  inode). Moved or replaced, it is off.
* **Every project** (Settings → "Full permission for every project"): needs a confirm tap on the PC, and switches
  itself off after 24 hours or when the app starts again (it is tied to this run of the app).
* **The hard list** (:func:`hard_reasons`): these always ask, whatever is on. Read from the parsed command
  (``gate.classify``'s parts, paths resolved with symlinks and ``..``, a ``cd`` out of the project anywhere in the
  chain), not from the text alone.
* **Who may turn it on**: only the PC's own app, with a confirm tap (``grant``/``set_global`` refuse anything
  else); the phone may turn it off, and on only when paired and with a second tap; a hub (``roundtable:``) request
  never.
* **Outside words**: a run that read web pages or other agents' messages (:func:`taint`) asks again for anything
  outside the project.
* **What ran without asking**: every command it let through is written down (:func:`record`, the project's
  ``.harness/gate/ran-without-asking.jsonl`` and the journal) and listed on the project's page.

It is not a sandbox and is never called safe: it reads commands, and a command can hide what it does.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any

FILE = "full-permission.json"
LOG = "ran-without-asking.jsonl"
GLOBAL_HOURS = 24
PROCESS = secrets.token_hex(8)  # this run of the app: a restart turns "every project" off
ORIGINS = ("pc",)  # who may turn it on (the phone: only paired, with a second tap: ``phone_confirmed``)
_lock = threading.Lock()
_tainted: set[str] = set()

# -- the hard list: always asks ------------------------------------------------------------------------------------
HARD = {
    "delete": "it deletes or overwrites things outside the project",
    "secrets": "it reads or changes saved passwords, keys or the harness's own settings",
    "system": "it changes the computer itself (administrator rights, the registry, services, start-up, firewall, "
              "Defender, PATH or drivers)",
    "git": "it force-pushes, pushes to main, makes a release, or deletes or changes a branch or repository",
    "money": "it can spend money",
    "download": "it downloads something and runs it, or runs hidden code",
    "send": "it sends files or data to another computer",
    "perm": "it changes the permission settings",
    "outside": "it works outside the project after reading outside words (web pages or other agents' messages)",
    "cd": "it moves outside the project first",
}
_SECRET_PLACES = re.compile(
    r"\.ssh\b|\.gnupg\b|\.aws\b|\.azure\b|\.kube\b|\.docker[/\\]config|\.netrc\b|\.git-credentials|\.npmrc\b|\.pypirc\b|"
    r"(^|[/\\\s\"'])\.env(\.[\w-]+)?($|[\s\"'/\\])|\bkeys\.json\b|\bkeystore\b|\.jks\b|\.keystore\b|\.p12\b|\.pfx\b|"
    r"mobile[/\\]signing|roundtable-hold|darkness-harness|\.roundtable\b|harness\.yaml|custom\.yaml|hub\.yaml|"
    r"AppData[/\\](Local|Roaming)[/\\](Google[/\\]Chrome|Microsoft[/\\]Edge|Mozilla|BraveSoftware)|"
    r"\.mozilla\b|\.config[/\\](google-chrome|chromium|BraveSoftware)|Library[/\\]Application Support[/\\]"
    r"(Google|Firefox)|\bcmdkey\b|\bvaultcmd\b|CredentialManager|Get-StoredCredential|\bsecret-tool\b|"
    r"\bsecurity\s+(find|dump)-|\bkeyring\b|\bcertutil\b", re.I)
_PERM_PLACES = re.compile(r"full-permission\.json|\.harness[/\\]gate\b|allowed\.json|\bask_first\b|"
                          r"\.harness[/\\]project\.(yaml|json)|roundtable\.yaml|\bperms?\.(yaml|json)\b", re.I)
_SYSTEM_PROGS = {"reg", "regedit", "sc", "sc.exe", "net", "netsh", "bcdedit", "setx", "schtasks", "crontab",
                 "systemctl", "launchctl", "service", "pnputil", "devcon", "dism", "sfc", "diskpart", "format",
                 "fdisk", "mkfs", "shutdown", "reboot", "set-mppreference", "add-mppreference", "set-netfirewallrule",
                 "new-netfirewallrule", "new-service", "set-service", "set-itemproperty", "new-itemproperty",
                 "register-scheduledtask", "set-executionpolicy", "update-environment", "ufw", "iptables",
                 "modprobe", "insmod", "chattr", "visudo", "usermod", "useradd", "passwd"}
_SYSTEM_WORDS = re.compile(r"\bHK(LM|CU|EY_)\b|HKEY_|\\CurrentVersion\\Run\b|Start Menu[/\\]Programs[/\\]Startup|"
                           r"shell:startup|\[Environment\]::SetEnvironmentVariable|\$env:Path\s*=|\bsetx\s+path\b|"
                           r"/etc/|\\Windows\\System32|C:\\Windows\b", re.I)
_ELEVATE = {"sudo", "su", "doas", "runas", "pkexec", "gsudo"}
_MONEY = re.compile(r"\b(aws|gcloud|az|doctl|flyctl|fly|heroku|vercel|netlify|railway|render|terraform|pulumi|"
                    r"stripe|eksctl|linode-cli|hcloud|vultr-cli|oci)\b\s+\S", re.I)
_ENCODED = re.compile(r"(^|\s)-(e|ec|enc|encodedcommand|encodedc\w*)\s+[A-Za-z0-9+/=]{8,}", re.I)
_DOWNLOADERS = {"curl", "wget", "iwr", "invoke-webrequest", "irm", "invoke-restmethod", "start-bitstransfer", "bitsadmin"}
_SENDERS = {"scp", "sftp", "ftp", "nc", "ncat", "netcat", "telnet", "ssh", "rsync", "socat"}
KNOWN_HOSTS = ("github.com", "api.github.com", "raw.githubusercontent.com", "objects.githubusercontent.com",
               "pypi.org", "files.pythonhosted.org", "registry.npmjs.org", "registry.yarnpkg.com", "crates.io",
               "static.crates.io", "proxy.golang.org", "dl.google.com", "repo.maven.apache.org", "localhost",
               "127.0.0.1", "nuget.org", "api.nuget.org", "godotengine.org", "downloads.tuxfamily.org")
_URL = re.compile(r"https?://([^/\s\"':]+)", re.I)


def _home(home: Path | None = None) -> Path:
    if home is not None:
        return Path(home)
    from ..desktop import app_home

    return app_home()


def _load(home: Path | None = None) -> dict[str, Any]:
    try:
        data = json.loads((_home(home) / FILE).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict[str, Any], home: Path | None = None) -> None:
    h = _home(home)
    h.mkdir(parents=True, exist_ok=True)
    tmp = h / (FILE + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, h / FILE)


def _ident(root: Path) -> dict[str, Any]:
    real = os.path.realpath(str(root))
    try:
        st = os.stat(real)
        return {"path": real, "dev": st.st_dev, "ino": st.st_ino}
    except OSError:
        return {"path": real, "dev": None, "ino": None}


# -- turning it on and off -----------------------------------------------------------------------------------------
class Refused(PermissionError):
    pass


def _check_origin(origin: str, confirmed: bool, phone_confirmed: bool = False) -> None:
    if origin == "phone":
        if not (confirmed and phone_confirmed):
            raise Refused("Full permission can be turned on from the phone only once it is paired, with a second tap.")
        return
    if origin not in ORIGINS:
        raise Refused("Full permission can only be turned on in the app on your PC.")
    if not confirmed:
        raise Refused("Tap again to confirm: full permission lets builders run most commands without asking.")


def grant(root: str | Path, *, origin: str, confirmed: bool, phone_confirmed: bool = False,
          home: Path | None = None) -> dict[str, Any]:
    """"Allow everything in this project": on for this folder (as it is now)."""
    _check_origin(origin, confirmed, phone_confirmed)
    ident = _ident(Path(root))
    with _lock:
        data = _load(home)
        data.setdefault("projects", {})[ident["path"]] = {**ident, "at": _now(), "by": origin}
        _save(data, home)
    return status(root, home)


def revoke(root: str | Path, home: Path | None = None) -> dict[str, Any]:
    """Off for this project (anyone may turn it off, the phone too)."""
    real = os.path.realpath(str(root))
    with _lock:
        data = _load(home)
        (data.get("projects") or {}).pop(real, None)
        _save(data, home)
    return status(root, home)


def set_global(on: bool, *, origin: str = "pc", confirmed: bool = False, phone_confirmed: bool = False,
               home: Path | None = None) -> dict[str, Any]:
    """Settings → "Full permission for every project": on for 24 hours or until the app starts again."""
    with _lock:
        data = _load(home)
        if on:
            _check_origin(origin, confirmed, phone_confirmed)
            data["global"] = {"until": time.time() + GLOBAL_HOURS * 3600, "process": PROCESS, "at": _now(),
                              "by": origin}
        else:
            data.pop("global", None)
        _save(data, home)
    return global_status(home)


def global_status(home: Path | None = None) -> dict[str, Any]:
    g = _load(home).get("global") or {}
    on = bool(g) and g.get("process") == PROCESS and float(g.get("until") or 0) > time.time()
    return {"on": on, "until": _iso(float(g.get("until") or 0)) if on else "",
            "words": ("On for every project until " + _iso(float(g["until"])) + " UTC, or until the app starts again."
                      if on else "Off. When on, it switches itself off after 24 hours or when the app starts again.")}


def project_on(root: str | Path, home: Path | None = None) -> bool:
    ident = _ident(Path(root))
    got = (_load(home).get("projects") or {}).get(ident["path"])
    return bool(got) and got.get("dev") == ident["dev"] and got.get("ino") == ident["ino"]


def active(root: str | Path, home: Path | None = None) -> bool:
    return project_on(root, home) or global_status(home)["on"]


def status(root: str | Path, home: Path | None = None) -> dict[str, Any]:
    mine, every = project_on(root, home), global_status(home)["on"]
    return {"project": mine, "every": every, "on": mine or every,
            "words": ("Allow everything: on for this project. Some things always ask." if mine else
                      "Allow everything: on for every project for now. Some things always ask." if every else
                      "Off: risky commands ask you first.")}


# -- outside words --------------------------------------------------------------------------------------------------
def taint(root: str | Path) -> None:
    """This run read web pages or other agents' messages: anything outside the project asks again."""
    with _lock:
        _tainted.add(os.path.realpath(str(root)))


def untaint(root: str | Path) -> None:
    with _lock:
        _tainted.discard(os.path.realpath(str(root)))


def tainted(root: str | Path) -> bool:
    with _lock:
        return os.path.realpath(str(root)) in _tainted


# -- the hard list ----------------------------------------------------------------------------------------------------
def _inside(p: str, root: Path, base: Path | None = None) -> str:
    """inside / project / outside, with symlinks and ``..`` resolved; relative paths from ``base`` (the folder a
    ``cd`` in the line moved to, inside the project) or the project."""
    from .gate import where

    w = where(p, root, base)
    if w != "inside":
        return w
    q = p.strip("\"'")
    full = os.path.realpath(str((base or root) / q.replace("\\", "/")) if not os.path.isabs(q) else q)
    r = os.path.realpath(str(root))
    if full == r:
        return "project"
    return "inside" if full.startswith(r.rstrip(os.sep) + os.sep) else "outside"


def _host_ok(host: str) -> bool:
    host = host.lower().strip("[]")
    return any(host == h or host.endswith("." + h) for h in KNOWN_HOSTS)


def hard_reasons(command: str, root: str | Path, _depth: int = 0, _cwd: Path | None = None) -> list[str]:
    """Why this command must still ask, even with full permission ([]: it may run without asking). The line is
    read the way a shell reads it (``gate.parse``, 1.7.1): quotes followed, ``$( … )`` judged on its own."""
    from . import gate

    root = Path(os.path.realpath(str(root)))
    out: list[str] = []

    def add(key: str) -> None:
        if HARD[key] not in out:
            out.append(HARD[key])

    text = command
    if gate._DOWNLOAD_RUN.search(text) or _ENCODED.search(text) or re.search(r"frombase64string|-encodedcommand", text, re.I):
        add("download")
    if _SECRET_PLACES.search(text) or gate._SECRETS.search(text):
        add("secrets")
    if _PERM_PLACES.search(text):
        add("perm")
    if _SYSTEM_WORDS.search(text):
        add("system")
    if _MONEY.search(text):
        add("money")
    downloaded: set[str] = set()
    away = False
    cwd: Path | None = _cwd  # a `cd` to a folder inside the project moves where relative paths start (1.6.2)
    groups: list[Path | None] = []

    def inner(code: str) -> None:
        for r in hard_reasons(code, root, _depth + 1, cwd):
            if r not in out:
                out.append(r)

    for cmd in gate.parse(text):
        if cmd.group == "(":
            groups.append(cwd)
            continue
        if cmd.group == ")":
            cwd = groups.pop() if groups else cwd
            continue
        seg = cmd.text
        if _depth < 3:
            for code in cmd.subs:
                inner(code)
        if any(t.lower() not in gate._HARMLESS and _inside(t, root, cwd) == "outside" and not gate.in_temp(t, cwd)
               for t in cmd.writes):
            add("delete")  # > ~/.bashrc: overwrites something outside (the temporary folder is left as before)
        toks = cmd.words
        name, args = gate.program(toks)
        if name in gate._SHELLS and _depth < 3:
            for h in cmd.heredocs:
                inner(h)
            code = gate._shell_code(args)
            if code is not None:
                inner(code)
                continue
        shell = gate._SHELL_INNER.match(seg)
        if shell and _depth < 3:
            inner((shell.group(1) or shell.group(2) or "").strip().strip("\"'"))
            continue
        if not name:
            continue
        low = [a.lower() for a in args]
        paths = gate._ps_paths(args) if "-" in name else gate._paths(name, args)
        if name in ("cd", "pushd", "set-location", "sl", "chdir"):
            target = [a for a in paths if a.lower() != "/d"]
            if target and _inside(target[0], root, cwd) == "outside":
                away = True
                add("cd")
            elif target and _inside(target[0], root, cwd) in ("inside", "project"):
                cwd = gate._moved(cwd, target, root)
            continue
        if away:
            add("cd")
        if name in _ELEVATE or (name in ("start-process", "start") and "runas" in low) or name in _SYSTEM_PROGS:
            add("system")
        if name in gate.DELETERS or name in gate.COPIERS or name in gate.WRITERS or name in ("dd", "find"):
            targets = paths if name not in ("find",) else paths[:1]
            if name == "find" and "-delete" not in low:
                targets = []
            for p in targets:
                w = _inside(p, root, cwd)
                if w == "outside" or (w == "project" and name in gate.DELETERS):
                    add("delete")
                elif w == "unknown":
                    add("delete")
        if name in ("rm", "del", "erase", "rd", "rmdir", "remove-item", "ri") and any(
                re.fullmatch(r"(/|[A-Za-z]:[\\/]?|~|\*|\.\.?[\\/]?\*?)", p.strip("\"'")) for p in paths):
            add("delete")
        if name == "git":
            sub, rest = gate._subcommand(args, ("-C", "-c", "--git-dir", "--work-tree"))
            rl = [a.lower() for a in rest]
            if sub == "push":
                if any(a in ("-f", "--force", "--force-with-lease", "--mirror", "--delete", "-d", "--all")
                       or a.startswith("--force") or a.startswith("+") or a.startswith(":") for a in rest):
                    add("git")
                if any(re.search(r"(^|:)(refs/heads/)?(main|master)$", a) for a in rest) or not [a for a in rest if not a.startswith("-")][1:]:
                    add("git")  # main, or "git push" with no branch named (it may be main)
            if sub == "branch" and any(a in ("-d", "-D", "--delete") for a in rest):
                add("git")
            if sub in ("filter-branch", "filter-repo") or (sub == "config" and any(a in ("--global", "--system") for a in rl)):
                add("git")
        if name == "gh":
            sub, rest = gate._subcommand(args, ("-R", "--repo"))
            act, _ = gate._subcommand(rest)
            if sub == "release" or (sub == "repo" and act in ("delete", "edit", "archive", "rename", "create")) or \
                    (sub == "pr" and act == "merge") or (sub == "api" and any(a.upper() in ("DELETE", "PATCH", "PUT", "POST") for a in rest)) or \
                    "--visibility" in low:
                add("git")
        if name in _SENDERS:
            add("send")
        if name in _DOWNLOADERS:
            outs = gate._after(args, ("-o", "--output", "-O", "-OutFile", "-outfile", "--output-document"))
            downloaded.update(Path(o.strip("\"'")).name.lower() for o in outs)
            hosts = [m.group(1) for m in _URL.finditer(seg)]
            if gate._SEND.search(" " + " ".join(args)) and any(not _host_ok(hh) for hh in hosts):
                add("send")
        if downloaded and (Path(toks[0].strip("\"'")).name.lower() in downloaded if toks else False):
            add("download")  # runs a file this command line just downloaded
        if name in ("python", "python3", "py", "node", "bash", "sh", "pwsh", "powershell", "cmd") and any(
                Path(a.strip("\"'")).name.lower() in downloaded for a in args):
            add("download")
    return out


def outside_reasons(command: str, root: str | Path) -> list[str]:
    """After outside words: anything gate.classify finds outside the project still asks."""
    from . import gate

    found = [f.reason for f in gate.classify(command, root)]
    return [HARD["outside"]] if any("outside the project" in r or "another computer" in r or "website" in r
                                    or "GitHub" in r or "temporary folder" in r or "can't see" in r
                                    for r in found) else []


def decide(command: str, root: str | Path, home: Path | None = None) -> list[str] | None:
    """With full permission on: the reasons it must still ask ([] = it may run now). None: full permission is off."""
    if not active(root, home):
        return None
    reasons = hard_reasons(command, root)
    if tainted(root):
        reasons += [r for r in outside_reasons(command, root) if r not in reasons]
    return reasons


# -- what ran without asking ------------------------------------------------------------------------------------------
def record(root: str | Path, command: str, origin: str, task: str = "") -> dict[str, Any]:
    row = {"at": _now(), "project": Path(root).name, "command": command[:4000], "origin": origin, "task": task}
    d = Path(root) / ".harness" / "gate"
    d.mkdir(parents=True, exist_ok=True)
    with _lock, open(d / LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def ran(root: str | Path, limit: int = 100) -> list[dict[str, Any]]:
    """What ran without asking here, newest first."""
    try:
        lines = (Path(root) / ".harness" / "gate" / LOG).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for ln in reversed(lines[-limit:]):
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _iso(t: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(t)) if t else ""
