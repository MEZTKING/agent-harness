"""Move this project to this PC (1.7.6; projectmove.py). Registered through FEATURE_APIS.

    GET  /api/move?name=<hub name>              the card: {name, folder, here, can_move, words, bundle, builder}
    POST /api/move {name, check: true}         the card again, nothing moved (the phone's conformance check)
    POST /api/move {name, use_saved?}           one tap: a job that asks the other computer for a fresh copy (or uses
                                                the newest one it sent, when it's off), unpacks it into the projects
                                                folder and claims the project; its result {path, folder, words}
    GET  /api/move/here?path=                   a project that was moved here: {moved: {from_name, at, words}} or {}
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .. import projectmove, sync


def routes(app) -> dict[tuple[str, str], Any]:
    return {
        ("GET", "/api/move"): lambda q: card(app, q or {}),
        ("POST", "/api/move"): lambda body: move(app, body or {}),
        ("GET", "/api/move/here"): lambda q: here(app, q or {}),
    }


def _one(q: dict[str, Any], key: str) -> str:
    v = q.get(key) or ""
    if isinstance(v, list):
        v = v[0] if v else ""
    return str(v)


def _err(text: str, status: int = 400):
    from .server import ApiError

    return ApiError(text, status)


def card(app, q: dict[str, Any]) -> dict[str, Any]:
    hub = app.need_hub()
    name = _one(q, "name")
    if not name:
        raise _err("Say which project to move.")
    with app.hub_lock:
        return projectmove.view(hub, name, app.projects_dir)


def _agent_of(app, hub, name: str) -> str:
    from . import hall

    hub.refresh_config()  # projects another computer added to the hub's hub.yaml
    p = hall.hub_plans(hub).get(name) or {}
    agent = p.get("agent") or (name.split("--", 1)[0] if "--" in name else name)
    if agent not in hub.config.agents:
        raise _err("That project isn't in the hub any more. Refresh the Projects page and try again.", 404)
    return agent


def move(app, body: dict[str, Any]) -> dict[str, Any]:
    hub = app.need_hub()
    cfg = app.need_cfg()
    name = str(body.get("name") or "")
    if not name:
        raise _err("Say which project to move.")
    if body.get("check"):
        with app.hub_lock:
            return projectmove.view(hub, name, app.projects_dir)
    if not app.agent:
        raise _err("This computer has no name in the hub yet. Connect the hub in Settings first.")
    with app.hub_lock:
        v = projectmove.view(hub, name, app.projects_dir)
        agent = _agent_of(app, hub, name)
    if not v["can_move"]:
        raise _err(v["words"], 409)
    folder = projectmove.folder_of(name)
    target = str((Path(app.projects_dir) / folder).resolve())

    def run(job):
        try:
            r = projectmove.ask_and_take(hub, name, agent, app.agent, app.projects_dir, cfg.lab_dir,
                                         line=job.line, use_saved=bool(body.get("use_saved")))
        except projectmove.MoveError as e:
            err = RuntimeError(str(e))
            err.plain = True
            raise err from None
        job.line(r["words"])
        return r

    job = app.jobs.start("move", f"move {folder} to this PC", run, target=target).view()
    return {"job": job, "folder": folder}


def here(app, q: dict[str, Any]) -> dict[str, Any]:
    cfg = app.need_cfg()
    proj = app.project(cfg, _one(q, "path"))
    try:
        m = json.loads((Path(proj.root) / ".harness" / "moved.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    when = sync.when_words(m.get("at"))
    who = m.get("from_name") or "another computer"
    return {"moved": {**m, "words": f"Moved here from {who}" + (f" on {when}." if when else ".")}}
