"""Ready-made assets (1.6; harness/assetstage.py over the asset finder, roundtable/assets) as an API.

    GET  /api/assets          ?path=<project> -> {headline, line, assets: [{id, name, from, free, credit, folder,
                              files, mb, licence, where, link, more}], offers: [{id, title, state, price, licence,
                              saving, free, access, link, buttons}], check: {ok, headline, problems, warnings, at} |
                              null, project: {public_repo, lfs_ok, for_sale}}. Read only; the phone may call it.
    POST /api/assets/answer   {path, offer, button: use | not_this | have_it, confirmed?} -> {ok, reply, confirm?}
                              and the listing (the same as the card's tap; the PC only).
    POST /api/assets/remove   {path, id, confirmed?} -> without confirmed: {confirm: true, question}; with it the
                              asset's files and its record go: the listing.
    POST /api/assets/check    {path} -> the release check now: the listing.
    POST /api/assets/project  {path, public_repo?, lfs_ok?} -> the listing. Whether the project's repository is
                              private, and whether its big files may go in Git LFS.
    GET  /api/assets/preview  ?path=&offer= -> {offer, title, pictures: [data: addresses], details: [{label, text}],
                              initials, see_on, link, more}: the bigger view (pictures fetched once by the PC).
    GET  /api/assets/settings -> {settings: {sources, resolution, max_mb, add_cc0_without_asking, lfs, suggest},
                              sources: [{id, name, on, ready, access, how, terms_checked, needs_key, key_env}]}
    POST /api/assets/settings {sources?: {id: bool}, resolution?, max_mb?, add_cc0_without_asking?, lfs?, suggest?}
                              -> the same as GET; kept in custom.yaml under ``assets`` (finder.settings reads it).

    POST /api/assets/look     {path, words?} -> the listing, after looking for this project now (its Assets place,
                              "Look for ready-made assets"; the plan's own search, kept in offers.json).
    POST /api/assets/search   {words, what?} -> {words, searched: [names], notes, results: [{key, title, site,
                              price, licence, why, free, access, link, open_words, open_tip, thumb, initials}]}: the
                              Tools page's "Ready-made assets" (1.6.1): every ready source that suits the words, one
                              request each, ranked; thumbnails fetched once into the app's home. A store's listing
                              (Fab and others) only opens for the owner, who presses Add to Project there.

The phone may read both lists and change the settings (narrowed, phone.PHONE_NARROW); fetching, removing and the
project's switches stay on the PC. Keys (Sketchfab, Freesound) go through the app's own key form, never here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..harness import assetstage

SETTING_KEYS = ("sources", "resolution", "max_mb", "add_cc0_without_asking", "lfs", "suggest")
HOW = {"fetch": "An agent fetches it when you tap Use it", "owner_taps": "You get it on its site with one tap",
       "on_pc": "You get it in its store; your PC opens the right screen to add it"}


# Settings → Assets: the key form under a source that needs the owner's own account (saved like every key, in the
# desktop's key store; never shown again)
KEY_WORDS = {"sketchfab": "Connect Sketchfab: paste your Sketchfab API token (on sketchfab.com, in your account"
                          "'s settings). Only free models anyone may use (CC0 and CC BY) are fetched.",
             "freesound": "Optional: a Freesound API key lets the harness fetch sounds itself, only for projects "
                          "not for sale. Without it you tap to download each sound."}


def _has_key(name: str) -> bool:
    if not name:
        return False
    from ..core import secrets as vault

    try:
        return bool(vault.has(name))
    except Exception:  # noqa: BLE001 - the key store can't be read: say no key
        return False


def routes(app) -> dict[tuple[str, str], Any]:
    return {
        ("GET", "/api/assets"): lambda q: listing(app, _arg(q, "path")),
        ("GET", "/api/assets/preview"): lambda q: preview(app, _arg(q, "path"), _arg(q, "offer")),
        ("POST", "/api/assets/answer"): lambda b: answer(app, b or {}),
        ("POST", "/api/assets/remove"): lambda b: remove(app, b or {}),
        ("POST", "/api/assets/check"): lambda b: check_now(app, b or {}),
        ("POST", "/api/assets/project"): lambda b: set_project(app, b or {}),
        ("GET", "/api/assets/settings"): lambda q: get_settings(app),
        ("POST", "/api/assets/settings"): lambda b: set_settings(app, b or {}),
        ("POST", "/api/assets/search"): lambda b: search(app, b or {}),
        ("POST", "/api/assets/look"): lambda b: look(app, b or {}),
    }


def _arg(q, name: str) -> str:
    v = (q or {}).get(name) or [""]
    return str((v[0] if isinstance(v, list) else v) or "")


def _err(text: str, code: int = 400):
    from .server import ApiError

    return ApiError(text, code)


def _project(app, path: str):
    cfg = app.need_cfg()
    return cfg, app.project(cfg, path)


# -- the list ------------------------------------------------------------------------------------------------------
def _entry_row(e, root=None) -> dict[str, Any]:
    from ..assets import ledger, previews

    size = sum(int(f.get("size") or 0) for f in e.files)
    src = ledger.SOURCE_NAMES.get(e.source, e.source)
    lic = e.lic
    rules = []
    if not e.model_input_ok:
        rules.append("Never sent to an AI model")
    if not e.public_repo_ok:
        rules.append("Never in a public repository")
    return {"id": e.id, "name": e.name, "from": src, "free": not e.price_paid, "credit": e.needs_credit,
            "folder": e.folder or ", ".join(e.content_paths), "files": len(e.files), "mb": round(size / 1_048_576, 1),
            "licence": lic.plain, "link": assetstage.allowed_link(e.url),
            "thumb": previews.thumb_url(root, e.id) if root is not None else "", "initials": previews.initials(e.name),
            "more": {"licence_name": lic.name, "licence_id": lic.id, "author": e.author, "got_by": e.got_by,
                     "at": e.at, "in_git": e.in_git, "credit_line": e.credit() if e.needs_credit else "",
                     "rules": rules}}


def _offer_row(o: dict[str, Any]) -> dict[str, Any]:
    card = assetstage.card_of(o)
    a = card["asset"]
    live = o.get("state") in ("found", "suggested")
    return {"id": o["id"], "title": card["title"], "state": o.get("state"), "price": a["price"], "licence": a["licence"],
            "why": a["why"], "saving": a["saving"], "free": a["free"], "access": a["access"], "link": a["link"],
            "confirm": card.get("confirm") or "", "buttons": [b for b in card["buttons"]] if live else [],
            "thumb": a["thumb"], "initials": a["initials"], "details": a["details"], "see_on": a["see_on"]}


def preview(app, path: str, offer_id: str) -> dict[str, Any]:
    """The bigger view of one ready-made option (assetstage.preview_of): its pictures as data: addresses, fetched
    once by this PC from the source's own site, and its facts. The phone may call it; it never loads a picture."""
    _cfg, proj = _project(app, path)
    o = assetstage.offer(proj.root, offer_id)
    if o is None:
        raise _err("That ready-made option isn't in this project any more. Ask for a new search in the chat.", 404)
    return assetstage.preview_of(proj.root, o)


def listing(app, path: str) -> dict[str, Any]:
    from ..assets import ledger

    _cfg, proj = _project(app, path)
    root = proj.root
    rows = [_entry_row(e, root) for e in sorted(ledger.read(root), key=lambda e: e.name.lower())]
    offers = [_offer_row(o) for o in assetstage.read_offers(root) if o.get("state") in
              ("found", "suggested", "waiting_pc", "have_it")]
    chk = assetstage.check_report(root)
    n = len(rows)
    credits = sum(1 for r in rows if r["credit"])
    if n:
        headline = f"{n} ready-made asset{'s' if n != 1 else ''}"
        line = (f"{credits} need{'s' if credits == 1 else ''} a credit in the game." if credits
                else "None of them needs a credit.")
    elif offers:
        headline, line = "No ready-made assets yet", f"{len(offers)} waiting for you to choose."
    else:
        headline, line = "No ready-made assets yet", "When the plan finds some, they show here and in the chat."
    if chk and not chk.get("ok"):
        line = chk.get("headline") or line
    return {"headline": headline, "line": line, "assets": rows, "offers": offers, "check": chk,
            "project": {k: v for k, v in assetstage.project_assets(root).items() if k != "own_app"}}


def _orch(app, path: str):
    from ..harness.orchestrator import Orchestrator

    cfg, proj = _project(app, path)
    return Orchestrator(cfg, proj.root), proj


def answer(app, body: dict[str, Any]) -> dict[str, Any]:
    button = str(body.get("button") or "")
    if button not in ("use", "not_this", "have_it"):
        raise _err("Tap Use it, Not this one or Already have it.")
    orch, proj = _orch(app, str(body.get("path") or ""))
    got = orch.asset_answer(str(body.get("offer") or ""), button, confirmed=body.get("confirmed") is True)
    return {**listing(app, str(proj.root)), "ok": bool(got.get("ok")), "reply": got.get("reply") or "",
            **({"confirm": got["confirm"]} if got.get("confirm") else {})}


def remove(app, body: dict[str, Any]) -> dict[str, Any]:
    from ..assets import fetch, gitrules, ledger

    _cfg, proj = _project(app, str(body.get("path") or ""))
    e = ledger.get(proj.root, str(body.get("id") or ""))
    if e is None:
        raise _err("That asset isn't in this project any more. Refresh the list.", 404)
    if body.get("confirmed") is not True:
        return {"confirm": True, "question": f"Remove “{e.name}” and its {len(e.files)} files from this project? Tasks "
                                             "that use it may need doing again."}
    if e.folder:
        fetch.remove(proj.root, e.folder)
    ledger.remove(proj.root, e.id)
    pa = assetstage.project_assets(proj.root)
    try:
        gitrules.apply(proj.root, gitrules.plan(proj.root, public_repo=pa["public_repo"], lfs_ok=pa["lfs_ok"]),
                       own_app=pa["own_app"])
    except Exception:  # noqa: BLE001 - the release check says what is wrong
        pass
    if assetstage.check_report(proj.root) is not None:
        assetstage.run_check(proj.root)
    return listing(app, str(proj.root))


def check_now(app, body: dict[str, Any]) -> dict[str, Any]:
    _cfg, proj = _project(app, str(body.get("path") or ""))
    assetstage.run_check(proj.root)
    return listing(app, str(proj.root))


def set_project(app, body: dict[str, Any]) -> dict[str, Any]:
    _cfg, proj = _project(app, str(body.get("path") or ""))
    meta = proj.meta()
    own = dict(meta.get("assets") or {}) if isinstance(meta.get("assets"), dict) else {}
    if "public_repo" in body:
        v = body["public_repo"]
        if v is not None and not isinstance(v, bool):
            raise _err("Nothing was changed: say whether the repository is public (yes or no).")
        own["public_repo"] = v
    if "lfs_ok" in body:
        own["lfs_ok"] = body["lfs_ok"] is True
    meta["assets"] = own
    proj.save_meta(meta)
    return listing(app, str(proj.root))


# -- Settings → Assets ---------------------------------------------------------------------------------------------
def _custom_path(app) -> Path:
    cfg = app.cfg()
    p = getattr(cfg, "path", None) or getattr(app, "harness_config_path", None)
    path = Path(p) if p else None
    if not path or not path.is_file():
        raise _err("The harness's settings aren't set up on this computer yet. Run the set-up in Settings first.", 503)
    return path


def get_settings(app) -> dict[str, Any]:
    from ..assets import finder
    from ..assets.sources import all_sources
    from ..harness.config import load_custom, section

    cfg = app.cfg()
    s = finder.settings(cfg) if cfg is not None else finder.clean_settings({})
    suggest = section(cfg, "assets").get("suggest", True) if cfg is not None else True
    try:
        mine = load_custom(Path(cfg.path)).get("assets") if cfg is not None and getattr(cfg, "path", None) else None
        if isinstance(mine, dict) and "suggest" in mine:
            suggest = mine["suggest"]
    except Exception:  # noqa: BLE001
        pass
    rows = []
    for src in all_sources():
        on = s["sources"].get(src.id)
        try:
            ready = bool(src.ready(s))
        except Exception:  # noqa: BLE001
            ready = False
        key_env = str(getattr(src, "TOKEN_NAME", "") or getattr(type(src), "TOKEN_NAME", "") or "")
        rows.append({"id": src.id, "name": src.name, "on": bool(ready if on is None else on), "ready": ready,
                     "access": src.access, "how": HOW.get(src.access, ""), "terms_checked": src.terms_checked,
                     "needs_key": bool(key_env), "key_env": key_env, "has_key": _has_key(key_env),
                     "key_words": KEY_WORDS.get(src.id, "")})
    return {"settings": {**s, "suggest": suggest is not False}, "sources": rows}


def clean(body: dict[str, Any]) -> dict[str, Any]:
    """Only the known keys, each checked (finder.clean_settings), plus ``suggest``."""
    from ..assets import finder

    out = {k: body[k] for k in SETTING_KEYS if k in body}
    if set(body) - set(SETTING_KEYS):
        raise _err("Nothing was changed: that isn't one of the asset settings.")
    if "sources" in out:
        if not isinstance(out["sources"], dict):
            raise _err("Nothing was changed: say which sources are on.")
        out["sources"] = {str(k): bool(v) for k, v in out["sources"].items()}
    rest = {k: v for k, v in out.items() if k != "suggest"}
    try:
        finder.clean_settings(rest)
    except ValueError as e:
        raise _err(f"Nothing was changed: {e}.") from None
    if "suggest" in out:
        out["suggest"] = out["suggest"] is True
    return out


def set_settings(app, body: dict[str, Any]) -> dict[str, Any]:
    from ..harness.config import load_custom, save_custom

    changes = clean(body)
    path = _custom_path(app)
    custom = load_custom(path)
    mine = dict(custom.get("assets") or {}) if isinstance(custom.get("assets"), dict) else {}
    if "sources" in changes:
        mine["sources"] = {**dict(mine.get("sources") or {}), **changes.pop("sources")}
    mine.update(changes)
    custom["assets"] = mine
    save_custom(path, custom)
    return get_settings(app)


# -- the Tools page: search everywhere, without a project (1.6.1) --------------------------------------------------
WHAT = ("other", "texture", "model", "kit", "sound", "music", "font", "add-on", "sprite", "animation")
FAB_WORDS = ("Opens its page on Fab. Press Add to Project there; Fab then puts it in your Unreal or other project. "
             "Nothing is bought or added for you.")


def _search_home(app) -> Path:
    from ..desktop import app_home

    home = getattr(app, "home", None)
    return (Path(home) if isinstance(home, (str, Path)) else app_home()) / "asset-search"


def search(app, body: dict[str, Any]) -> dict[str, Any]:
    """The Tools page's search: free and paid ready-made assets from every source that suits the words."""
    from ..assets import finder, previews
    from ..assets.model import Need

    words = " ".join(str(body.get("words") or "").split())[:200]
    if not words:
        raise _err("Say what you're looking for, like “low-poly trees” or “door creak”.")
    what = str(body.get("what") or "other")
    what = what if what in WHAT else "other"
    cfg = app.cfg()
    try:
        s = finder.settings(cfg) if cfg else finder.clean_settings({})
    except Exception:  # noqa: BLE001
        s = finder.clean_settings({})
    opener = getattr(app, "asset_opener", None)
    if opener is None:
        from ..harness import websearch

        opener = websearch.default_opener
    need = Need(words=words, what=what, max_price=None)
    sl = finder.search(need, s, opener, sources=getattr(app, "asset_sources", None), n=8)
    root = _search_home(app)
    out = []
    for c in sl.candidates:
        card = finder.card(c, need)
        try:
            previews.fetch(root, c, opener, limit=1)
            thumb = previews.thumb_url(root, c.key)
        except Exception:  # noqa: BLE001 - a picture never stops the list: the placeholder shows
            thumb = ""
        site = card["more"]["source"]
        out.append({"key": c.key, "title": c.title, "site": site, "price": card["price"], "licence": card["licence"],
                    "why": card["why"], "free": bool(c.free), "access": c.access,
                    "link": assetstage.allowed_link(c.url), "open_words": f"Open on {site}",
                    "open_tip": FAB_WORDS if c.source == "fab" else
                    "Opens its page in your browser: get it there, or add it to a project from the project's page",
                    "thumb": thumb, "initials": previews.initials(c.title)})
    from ..assets.sources import by_id

    names = [getattr(by_id(x), "name", x) for x in sl.searched]
    return {"words": words, "searched": names, "notes": list(sl.notes), "results": out}


def look(app, body: dict[str, Any]) -> dict[str, Any]:
    """A project's Assets place: look for ready-made assets for it now (the same search the plan makes)."""
    orch, proj = _orch(app, str(body.get("path") or ""))
    meta = proj.meta()
    words = " ".join(str(body.get("words") or "").split())[:200]
    meta.update(assets_look=True, **({"assets_words": words} if words else {}))
    proj.save_meta(meta)
    if getattr(app, "asset_sources", None) is not None:
        orch.asset_sources = app.asset_sources
    if getattr(app, "asset_opener", None) is not None:
        orch.asset_opener = app.asset_opener
    if words:  # new words: a new search even when this goal has options already
        gi = orch._asset_goal_index()
        rows = assetstage.read_offers(proj.root)
        for o in rows:  # this goal's earlier options step aside (kept, so the ids stay unique)
            if o.get("goal_index") == gi:
                o["goal_index"] = -1
                if o.get("state") == "found":
                    o["state"] = "set_aside"
        assetstage.save_offers(proj.root, rows)
    orch._assets_find()
    return listing(app, str(proj.root))
