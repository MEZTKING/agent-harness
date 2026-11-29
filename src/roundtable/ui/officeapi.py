"""The office (office.py) and its art (officeart.py) as an API, for the desktop's office.js.

    GET  /api/office            the scene: {rooms, actors, art, more, words}; read only, no model (rides the Hall's refresh)
    GET  /api/office/art        {art, pieces: {id: {url, kind, sheet, draw}}, room, props, spots, actor, agents, bubbles}
    GET  /api/office/status     {spent, cap, approved, stopped, sample: {...} | null, ask: card | null, words}
    POST /api/office/quote      {} -> the quote (Retro Diffusion's price check: spends nothing)
    POST /api/office/answer     {choice: "rest" | "again" | "stop", confirm} -> the sample card's answer; the paid
                                choices need confirm: true and run as a background job (PC only)
    POST /api/office/remake     {id, confirm} -> one piece made again: the price first, made with confirm (PC only)

After the rest is made, and after a piece is made again, the art checker looks at the finished room
(``officeart.check_room``): what it flags is made again by itself (inside the $10 cap, at most two rounds) and the
"Use it" card comes once it passes or the rounds are done.

None of these is offered to the phone: the paid ones spend, and the office on the phone is later work.
"""

from __future__ import annotations

from typing import Any

from .. import office, officeart


def routes(app) -> dict[tuple[str, str], Any]:
    return {
        ("GET", "/api/office"): lambda q: office.scene(app),
        ("GET", "/api/office/art"): lambda q: officeart.pictures(app),
        ("GET", "/api/office/status"): lambda q: status(app),
        ("POST", "/api/office/quote"): lambda b: quote(app),
        ("POST", "/api/office/answer"): lambda b: answer(app, b or {}),
        ("POST", "/api/office/remake"): lambda b: remake(app, b or {}),
    }


def _provider(app):
    from .server import ApiError

    p = officeart.provider_for(app.need_cfg())
    if p is None:
        raise ApiError("Retro Diffusion isn't set up yet, so the office art can't be made. Add its key in Models, "
                       "then try again.", 503)
    return p


def status(app) -> dict[str, Any]:
    out, spent_file = officeart.paths(app)
    st = officeart.state(spent_file)
    spent = officeart.spent(spent_file)
    sample = st.get("sample") or None
    if st.get("approved") and st.get("rest") and officeart._reviewing(st):
        words = "The art checker is looking at the finished room, and making again anything it flags."
    elif st.get("approved") and st.get("rest"):
        words = f"The office art is made. ${spent:.2f} of ${officeart.CAP_USD:.2f} spent."
    elif st.get("approved"):
        words = "You said yes to the sample: the rest is being made, or waits to be."
    elif st.get("stopped"):
        words = "You stopped after the sample. Nothing more is made."
    elif sample:
        words = "The sample sheet is ready for you to look at."
    else:
        words = "No office art yet: the Ring stays on Home."
    return {"spent": spent, "cap": officeart.CAP_USD, "approved": bool(st.get("approved")),
            "stopped": bool(st.get("stopped")), "sample": sample, "review": st.get("review"), "ask": officeart.sample_ask(app), "words": words,
            "art": officeart.ready(app)}


def quote(app) -> dict[str, Any]:
    return officeart.quote(_provider(app))


def _job(app, kind: str, title: str, fn):
    jobs = getattr(app, "jobs", None)
    if jobs is None:  # a bare app (tests): now
        return {"done": True, **fn(None)}
    return {"done": False, "job": jobs.start(kind, title, fn).view()}


def answer(app, body: dict[str, Any]) -> dict[str, Any]:
    from .server import ApiError

    choice = str(body.get("choice") or "")
    out, spent_file = officeart.paths(app)
    if choice in ("use", "keep"):  # the finished room's card (officeart.room_ask)
        officeart.room_ok(spent_file, choice == "use")
        return {"done": True, "reply": "The office is in use on Home." if choice == "use"
                else "The Ring stays. Remake a piece from its card, then look again."}
    if choice == "stop":
        officeart.stop(spent_file)
        return {"reply": "Stopped. Nothing more is made; the Ring stays on Home."}
    if choice not in ("rest", "again"):
        raise ApiError('Say what to do: "rest", "again" or "stop".')
    if body.get("confirm") is not True:  # it spends: only with the owner's confirmed tap
        ask = officeart.sample_ask(app)
        return {"done": False, "ask": ask, "reply": "This spends Retro Diffusion credit: confirm it first."}
    provider = _provider(app)
    try:
        if choice == "rest":
            officeart.approve(spent_file)
    except officeart.OfficeArtError as e:
        raise ApiError(str(e)) from e
    stage = "rest" if choice == "rest" else "sample"

    def run(job):
        res = officeart.make(provider, stage, out, spent_file)
        if job is not None:
            job.line(res["words"])
        if stage == "rest":  # the art checker looks at the finished room before the Use it card (1.7.7)
            res["review"] = _check(app, provider, out, spent_file, job)
        return res

    try:
        return {**_job(app, "office_art", "the office art" if stage == "rest" else "the office's sample again", run),
                "reply": "Making the rest of the office. It takes a few minutes." if stage == "rest"
                else "Making the sample again. It takes a minute or two."}
    except officeart.OfficeArtError as e:
        raise ApiError(str(e)) from e


def _check(app, provider, out, spent_file, job=None) -> dict[str, Any]:
    """``officeart.check_room`` with the app's settings, its journal and its usage ledger; never fails the job."""
    def journal(text: str) -> None:
        if job is not None:
            job.line(text)
        hub = getattr(app, "hub", None)
        if hub is not None:
            try:
                from ..sync import this_machine

                hub.journal.add(this_machine()["id"], "decision", text, source="harness")
            except Exception:  # noqa: BLE001 - the journal is a note
                pass

    try:
        return officeart.check_room(provider, app.need_cfg(), out, spent_file, journal=journal, ledger=True)
    except Exception as e:  # noqa: BLE001 - the card still comes, with what went wrong
        with officeart._LOCK:
            st = officeart.state(spent_file)
            st["review"] = {"done": True, "looked": False, "ok": None, "findings": [],
                            "words": f"Nobody checked the room: {str(e)[:200]}"}
            officeart._save_state(spent_file, st)
        return st["review"]


def remake(app, body: dict[str, Any]) -> dict[str, Any]:
    from .server import ApiError

    out, spent_file = officeart.paths(app)
    pid = str(body.get("id") or "")
    provider = _provider(app)
    try:
        if body.get("confirm") is not True:
            return officeart.remake(provider, pid, out, spent_file, confirm=False)
        def run(job):
            res = officeart.remake(provider, pid, out, spent_file, confirm=True)
            st = officeart.state(spent_file)
            if res.get("made") and st.get("approved") and st.get("rest"):  # looked at again before Use it
                res["review"] = _check(app, provider, out, spent_file, job)
            return res

        return _job(app, "office_art", f"the office piece {pid} again", run)
    except officeart.OfficeArtError as e:
        raise ApiError(str(e)) from e
