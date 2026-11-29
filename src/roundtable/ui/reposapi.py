"""The owner's own GitHub projects (1.7.4; ghrepos.py). Registered through FEATURE_APIS.

    GET  /api/repos[?q=]                       {key, repos: [{full_name, name, private, pushed_at, language,
                                                description, default_branch}], help, token_page} – without a key:
                                                {key: false, help, token_page} (the app's own key form follows)
    POST /api/repos {action: "clone", repo}    a job that fetches owner/name into the projects folder, with a bar;
                                                its result {path, repo, reused}
    POST /api/repos {action: "pick", start?}   the desktop window's folder dialog: {folder} (None when cancelled);
                                                no window: an error saying to type the folder instead
    POST /api/repos {action: "check", path}    a folder on this PC: {path, name, github, branch} or a plain error
    GET  /api/repos/project?path=              the project's repository: {github, address, branch, base, ahead,
                                                pull_request, can_send, can_update}, or {repo: null}
    POST /api/repos/project {path, action: "send", confirmed?}   Send to GitHub: {confirm,...} the first time,
                                                else a job (push the branch, open the pull request)
    POST /api/repos/project {path, action: "latest"}             Get the latest from GitHub: a job; a clash comes
                                                back as {ok: false, conflict: [files], title, reply}
    POST /api/repos/project {path, action: "sort_clash", files}  hand the clash to the builders (a new goal)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .. import ghrepos


def routes(app) -> dict[tuple[str, str], Any]:
    return {
        ("GET", "/api/repos"): lambda q: listing(app, q or {}),
        ("POST", "/api/repos"): lambda body: post(app, body or {}),
        ("GET", "/api/repos/project"): lambda q: project_view(app, q or {}),
        ("POST", "/api/repos/project"): lambda body: project_post(app, body or {}),
    }


def _one(q: dict[str, Any], key: str) -> str:
    v = q.get(key) or ""
    if isinstance(v, list):
        v = v[0] if v else ""
    return str(v)


def _err(text: str, status: int = 400):
    from .server import ApiError

    return ApiError(text, status)


def listing(app, q: dict[str, Any]) -> dict[str, Any]:
    tok = ghrepos.token()
    out: dict[str, Any] = {"key": bool(tok), "help": ghrepos.TOKEN_HELP, "token_page": ghrepos.TOKEN_PAGE,
                           "can_save_key": bool(getattr(app, "desktop", None)), "projects_dir": str(app.projects_dir)}
    if not tok:
        return out
    try:
        repos = ghrepos.list_repos(tok)
    except ghrepos.RepoError as e:
        raise _err(str(e)) from None
    out["repos"] = ghrepos.search(repos, _one(q, "q"))
    out["total"] = len(repos)
    return out


def post(app, body: dict[str, Any]) -> dict[str, Any]:
    action = body.get("action")
    try:
        if action == "clone":
            return _clone(app, str(body.get("repo") or "").strip())
        if action == "pick":
            from .. import backup as bk

            try:
                return {"folder": bk.pick_folder(str(body.get("start") or "") or None)}
            except bk.BackupError:
                raise _err("The folder picker only opens in the desktop app's own window. Type where the folder is "
                           "in the box instead.") from None
        if action == "check":
            return ghrepos.check_folder(str(body.get("path") or ""))
    except ghrepos.RepoError as e:
        raise _err(str(e)) from None
    raise _err("Say what to do: clone, pick or check.")


def _clone(app, full: str) -> dict[str, Any]:
    if not ghrepos.valid_name(full):
        raise ghrepos.RepoError("Choose a repository from the list first.")
    dest, there = ghrepos.clone_target(app.projects_dir, full)
    if there:
        return {"path": str(dest), "repo": full, "reused": True,
                "reply": f"{full} is already on this PC: the harness uses that copy."}
    tok = ghrepos.token()

    def run(job):
        def bar(view):
            job.progress = view

        try:
            r = ghrepos.clone(full, dest, tok, progress=bar)
        except ghrepos.RepoError as e:
            err = RuntimeError(str(e))
            err.plain = True
            raise err from None
        job.line(f"Fetched {full} into {dest.name}")
        return {**r, "reused": False}

    job = app.jobs.start("clone", f"fetch {full} from GitHub", run, target=str(dest)).view()
    return {"job": job, "path": str(dest), "repo": full}


def _project(app, path: str):
    cfg = app.need_cfg()
    return app.project(cfg, path)


def project_view(app, q: dict[str, Any]) -> dict[str, Any]:
    proj = _project(app, _one(q, "path"))
    v = ghrepos.info(Path(proj.root), proj.meta())
    return {"repo": v}


def project_post(app, body: dict[str, Any]) -> dict[str, Any]:
    proj = _project(app, str(body.get("path") or ""))
    action = body.get("action")
    if action == "sort_clash":
        files = [str(x) for x in (body.get("files") or [])][:50]
        v = ghrepos.info(Path(proj.root), proj.meta()) or {}
        goal = ghrepos.clash_goal({"base": v.get("base"), "files": files})
        return app.project_action({"path": str(proj.root), "action": "extend", "goal": goal})
    if action not in ("send", "latest"):
        raise _err("Say what to do: send or latest.")
    if app._busy(proj.root):
        raise _err("Wait for the job running on this project to finish (Activity → Background work), then try again.",
                   409)
    tok = ghrepos.token()
    if action == "send":
        try:
            _, ask = ghrepos.send_check(proj, confirmed=bool(body.get("confirmed")))
        except ghrepos.RepoError as e:
            raise _err(str(e)) from None
        if ask:
            return ask  # the first time for this project: "Send your changes to GitHub as a pull request?"
        if not tok:
            raise _err("Add your GitHub key first (Settings → Keys → GitHub): it needs Contents and Pull requests, "
                       "read and write.")

    def run(job):
        try:
            if action == "send":
                r = ghrepos.send(proj, tok, confirmed=True)
            else:
                r = ghrepos.get_latest(proj, tok)
        except ghrepos.RepoError as e:
            err = RuntimeError(str(e))
            err.plain = True
            raise err from None
        job.line(r.get("reply") or "")
        return r

    title = "send to GitHub" if action == "send" else "get the latest from GitHub for"
    return {"job": app.jobs.start("git", f"{title} {Path(proj.root).name}", run, target=str(proj.root)).view()}
