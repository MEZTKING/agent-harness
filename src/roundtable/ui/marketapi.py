"""The plug-in and skill list, making a plug-in, and skills, as an API (plugins/market.py, plugins/make.py,
skills.py), for the desktop's market.js. PC only: the phone reads GET /api/market and nothing else.

    GET  /api/market      {plugins: [...], skills: [...], updates: [...], words, from, updated, refreshed_at}
    POST /api/market      {"action": ...}
        install {id, confirmed: [permissions] | true}   a reply {ok: false, needs_ok: {...}} means: show it, ask,
                                                         and send it again with "confirmed"
        install {id, job: true, ...}                     the same in a job with its bar (job.progress); the job's
                                                         result is the reply above (1.6.3)
        remove {id}                                      moved aside, never deleted
        refresh                                          reads the newer list (only shown)
        make {idea}                                      {ok, price}: the price first
        make {idea, go: true}                            {ok, job}: the plug-in is made in a job (the job's result is
                                                         make.draft's dict)
        add_made {folder, confirmed: [permissions]}      "Add it" for a made plug-in that passed
        skill_add {file | text, name}                    {ok: false, needs_ok: {skill: {..., text}, digest}}
        skill_add {file | text, name, digest}            adds it, only if the text is still the one shown
        skill_switch {id, on}
        skill_remove {id}
"""

from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path
from typing import Any

from .. import skills as skilllib
from ..plugins import make, market
from ..plugins.api import PluginError

MAKE_MOST_USD = 1.0  # the made plug-in's own cap when its model has no price


def routes(app) -> dict[tuple[str, str], Any]:
    return {
        ("GET", "/api/market"): lambda q: _wrap(lambda: {**market.view(_harness(app)), "about": about(), "drafts": drafts()}),
        ("POST", "/api/market"): lambda b: _wrap(lambda: action(app, b or {})),
    }


def about() -> dict[str, Any]:
    """What a plug-in can do, for the "What can plug-ins do?" fold (from api.py's hooks)."""
    from ..plugins.api import CANNOT_YET, HOOK_WORDS, PERMISSIONS

    return {"line": "A plug-in adds to how the builders work: new tools, tidier model calls, a log, its own chat "
                    "commands.",
            "hooks": [{"hook": k, "words": v} for k, v in HOOK_WORDS.items()],
            "cannot": CANNOT_YET,
            "box": "Each plug-in runs in its own box: no internet, no other programs and only its own folder, "
                   "unless you said yes to more when adding it.",
            "permissions": list(PERMISSIONS.values())}


def _reply(fn) -> dict[str, Any]:
    """What install and add say back: needs_ok to ask first, or the error in plain words (with Git's or pip's own
    words as detail, for More)."""
    from ..plugins.manage import NeedsOk

    try:
        return fn()
    except NeedsOk as e:
        return {"ok": False, "needs_ok": e.manifest.view(),
                "message": f"{e.manifest.name} asks for: " + (", ".join(
                    p["words"] for p in e.manifest.view()["permissions"]) or "nothing special")}


def _job(app, kind: str, title: str, work) -> dict[str, Any]:
    """``work(tracker)`` in a background job whose bar is the tracker's (installbar.js shows it)."""
    from ..installprogress import Tracker

    def run(job):
        tr = Tracker(on_change=lambda v: setattr(job, "progress", v))
        tr.set("start")
        try:
            out = _reply(lambda: work(tr))
        except Exception as e:  # noqa: BLE001 - said plainly, with what to do next
            words = str(e) if isinstance(e, (PluginError, skilllib.SkillError)) else _plain_error(e)
            tr.set("failed", words)
            job.line(words)
            detail = getattr(e, "detail", "")
            if detail:
                job.line(detail)
            raise PluginError(words) from None
        if out.get("needs_ok"):
            tr.set("check", "Waiting for your yes")
        elif out.get("warning"):
            tr.set("done", out["warning"])
        return out

    job = app.jobs.start(kind, title, run)
    return {"ok": True, "job": job.view()}


def _plain_error(e: BaseException) -> str:
    from ..plugins.getsource import os_words

    if isinstance(e, OSError):
        return os_words(e)
    return f"It didn't install ({type(e).__name__}). Press Add again; if it keeps happening, restart the app."


def add_job(app, body: dict[str, Any]) -> dict[str, Any]:
    """Settings → Plug-ins → Add, as a job with its bar (POST /api/plugins {action: add, job: true})."""
    from ..plugins import manage

    source = str(body.get("source") or "")
    confirmed = set(body.get("confirmed") or [])

    def work(tr):
        added = manage.add_plugin(_harness(app), source, lambda m: set(m.permissions) <= confirmed,
                                  link=bool(body.get("link")), tracker=tr)
        cfg = app.cfg()
        if cfg is not None:
            cfg._shared.pop("plugin_host", None)  # the next run loads the plug-ins afresh
        return {"ok": True, "added": added, **({"warning": added["warning"]} if added.get("warning") else {})}

    return _job(app, "install-plugin", f"Adding a plug-in: {source[:60]}", work)


DRAFT_FILE = "made.json"


def keep_draft(d: dict[str, Any]) -> None:
    """What making it said, kept beside the made plug-in, so the Make card shows it again (from the chat too)."""
    import json

    try:
        Path(d["folder"], DRAFT_FILE).write_text(json.dumps(
            {k: d.get(k) for k in ("id", "name", "idea", "words", "offered", "problems", "tools", "tests_passed",
                                   "cost_usd", "model", "summary")}, ensure_ascii=False, indent=1), encoding="utf-8")
    except (OSError, KeyError, TypeError):
        pass


def drafts(most: int = 5) -> list[dict[str, Any]]:
    """The newest made plug-ins (not yet added or added), newest first, as the Make card lists them."""
    import json

    try:
        home = make.drafts_home()
        folders = sorted((p for p in home.iterdir() if (p / DRAFT_FILE).is_file()),
                         key=lambda p: (p / DRAFT_FILE).stat().st_mtime, reverse=True)[:most]
    except OSError:
        return []
    out = []
    for f in folders:
        try:
            d = json.loads((f / DRAFT_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        d["folder"] = str(f)
        d["files"] = [{"path": x.relative_to(f).as_posix(), "text": x.read_text(encoding="utf-8", errors="replace")}
                      for x in sorted(f.rglob("*")) if x.is_file() and x.name != DRAFT_FILE
                      and "__pycache__" not in x.parts][:12]
        out.append(d)
    return out


def _harness(app) -> Any:
    return getattr(app, "harness_config_path", None)


def _wrap(fn):
    from .server import ApiError

    try:
        return fn()
    except (PluginError, skilllib.SkillError, ValueError, FileNotFoundError) as e:
        raise ApiError(str(e)) from None
    except OSError as e:
        raise ApiError(_plain_error(e)) from None


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def action(app, body: dict[str, Any]) -> dict[str, Any]:
    from ..plugins import manage
    from ..plugins.manage import NeedsOk

    act, eid = body.get("action"), str(body.get("id") or "")
    confirmed = body.get("confirmed")
    asked: dict[str, Any] = {}

    def ok(thing: Any) -> bool:
        if isinstance(thing, skilllib.Skill):
            asked["skill"] = thing
            return confirmed is True or body.get("digest") == _digest(thing.text)
        perms = set(getattr(thing, "permissions", []) or [])
        return confirmed is True and not perms or isinstance(confirmed, list) and perms <= set(confirmed)

    try:
        if act == "install" and body.get("job"):
            name = market.entry(eid)["name"]
            return _job(app, "install-plugin", f"Adding {name}",
                        lambda tr: {"ok": True, **market.install(eid, ok, harness_path=_harness(app), tracker=tr)})
        if act == "install":
            return {"ok": True, **market.install(eid, ok, harness_path=_harness(app))}
        if act == "remove":
            return {"ok": True, **market.remove(eid, harness_path=_harness(app))}
        if act == "refresh":
            got = market.refresh()
            return {"ok": True, "entries": len(got["entries"]), "words": "The list is up to date. Nothing was added."}
        if act == "make":
            return _make(app, body)
        if act == "add_made":
            folder = str(body.get("folder") or "")
            if not make.is_draft(folder):
                raise PluginError("Only a plug-in made here can be added this way.")
            probs = make.check(Path(folder))
            if probs:
                raise PluginError("It can't be added: " + " ".join(probs[:3]))
            added = manage.add_plugin(_harness(app), folder, ok)
            cfg = app.cfg() if hasattr(app, "cfg") else None
            if cfg is not None:
                cfg._shared.pop("plugin_host", None)
            return {"ok": True, "added": added}
        if act == "skill_add":
            with tempfile.TemporaryDirectory(prefix="skill-") as t:
                src = _skill_source(body, Path(t))
                s = skilllib.preview(src)
                if body.get("digest") != _digest(s.text):
                    return {"ok": False, "needs_ok": {"skill": s.view(full=True), "digest": _digest(s.text)},
                            "message": f"Read {s.name} first: this is everything it would add."}
                return {"ok": True, "added": skilllib.add(src, ok).view()}
        if act == "skill_switch":
            return {"ok": True, **skilllib.switch(eid, body.get("on", True) is not False)}
        if act == "skill_remove":
            return {"ok": True, **market.remove(eid, harness_path=_harness(app))}
    except NeedsOk as e:
        return {"ok": False, "needs_ok": e.manifest.view(),
                "message": f"{e.manifest.name} asks for: " + (", ".join(
                    p["words"] for p in e.manifest.view()["permissions"]) or "nothing special")}
    except skilllib.SkillError:
        if "skill" in asked:
            s = asked["skill"]
            return {"ok": False, "needs_ok": {"skill": s.view(full=True), "digest": _digest(s.text)},
                    "message": f"Read {s.name} first: this is everything it would add."}
        raise
    raise PluginError("action must be install, remove, refresh, make, add_made, skill_add, skill_switch or "
                      "skill_remove")


def _skill_source(body: dict[str, Any], tmp: Path) -> str:
    """A skill file on this computer: its path (``file``), or the text of a file the owner chose in the app
    (``text``, with the file's ``name``). Never a web link."""
    if body.get("text") is not None:
        text = str(body["text"])
        if len(text) > skilllib.MAX_CHARS * 4:
            raise skilllib.SkillError(f"That file is too big for a skill (up to {skilllib.MAX_CHARS:,} characters).")
        stem = Path(str(body.get("name") or "")).stem.lower()
        folder = tmp / (stem if skilllib.ID_RE.match(stem) and stem != "skill" else "_")  # "_": the id comes from its name
        folder.mkdir()
        (folder / skilllib.SKILL_FILE).write_text(text, encoding="utf-8")
        return str(folder)
    return str(body.get("file") or "")


def _make(app, body: dict[str, Any]) -> dict[str, Any]:
    from ..harness.agent import Budget

    cfg = app.need_cfg()
    idea = " ".join(str(body.get("idea") or "").split())
    if len(idea) < 8:
        raise PluginError("Say in a sentence what the tool should do.")
    price = make.estimate(cfg)
    if not body.get("go"):
        return {"ok": True, "price": price}
    # the owner's own tap: their money, capped at twice the price shown (the run stops there)
    limit = max(0.05, 2 * price["usd"]) if price["usd"] else MAKE_MOST_USD

    def run(job):
        def on_event(kind, data):
            if kind == "make_plugin":
                job.line({"writing": "Writing the plug-in…", "testing": "Running its tests in the box…",
                          "done": "Finished."}.get(data.get("step"), str(data.get("step"))))

        d = make.draft(cfg, idea, Budget(limit_usd=limit), on_event=on_event)
        d["reply"] = d.get("words", "") + (" Open Tools → Make a plug-in to read it and press Add it."
                                           if d.get("offered") else "")
        keep_draft(d)
        return d

    job = app.jobs.start("make-plugin", f"Making a plug-in: {idea[:60]}", run)
    return {"ok": True, "price": price, "job": job.view()}
