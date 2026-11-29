"""Commands through the hub: drive projects from the phone (or anywhere) without reaching the PC.

The phone writes a message to a project's hub inbox: kind ``request``, subject starting with
``roundtable:``, body a JSON object such as ``{"action": "choose", "decision": "C1", "option": "b"}``.
Whichever Roundtable Hold runs that project (the desktop app's auto-sync, or ``roundtable remote
--watch``) picks it up, does it, replies in the same thread and marks it read.

Only messages from the owner's identities (``remote.owners`` in harness.yaml, default ``[me]``)
are obeyed. Anyone who can write to the hub repository could already change everything in it, so
this adds no new access; it only makes the owner's intent actionable.

Actions: the plan edits (choose, answer, dont_add, dont_remove, idea, section, scope_add,
scope_remove, note, look: choose a look by its id, with an optional note, reference_add: ``text`` is a
link, a GitHub repository or a description to make it like, reference_remove: ``id`` such as R1), revise, approve (then
run), run, retry, skip, steer, ask, looks (make new looks to choose from; ``text`` is the owner's
starting point), answer (a tapped card: ``id`` of the ask, ``chosen`` option ids, ``other`` typed
text, ``confirmed`` after "Are you sure?", ``stamp`` so an old card can't answer a changed question;
see asks.py; the phone reads the cards from plans/<project>.asks.json), autopilot (one switch for every
project: ``state`` on / off / status, ``until``, ``cap``; or ``project`` with ``never``; see autopilot.py),
show_it (pictures of the app now, after its newest finished task, and the hub's live files: "Take pictures now"
on a finished project's Live tab).

Projects Roundtable builds report through one shared hub agent (``harness``) unless the hub has a project of
their own name; a command for one of them carries ``project_folder`` (the project's folder name), so only that
project picks it up. Commands without it go to the first project of that agent, as before.

A command can also carry ``machine`` (a machine's seat, such as ``pc-desk`` or ``phone-1a2b3c``): only that
machine does it, so the PC and the phone never both act on one command. ``carry_on`` continues a paused or
stopped run on the machine that holds the project's files (the same as ``run``).

Every pass also says who runs each project (``reach.read_beat``: ``plans/readers/<project>.json``), so the
phone can tell the owner when nobody does.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any, Callable

PREFIX = "roundtable:"
FOLDER = "project_folder"  # which project a command is for, when several share one hub agent (``harness``)
MACHINE = "machine"  # which machine a command is for (sync.this_machine()["id"]); none: whichever runs it
LONG = {"asset", "show_it", "revise", "approve", "run", "retry", "skip", "accept", "ask", "looks", "answer", "carry_on", "build", "send_bundle"}
_busy: set[str] = set()
_busy_lock = threading.Lock()


def project_dirs(cfg) -> list[Path]:
    if not cfg.lab_dir:
        return []
    from .improve.lab import Lab

    return [p for p in Lab(cfg.lab_dir).projects() if (p / ".harness" / "project.json").is_file()]


def parse(msg: dict[str, Any]) -> dict[str, Any] | None:
    if msg.get("kind") != "request" or not str(msg.get("subject", "")).startswith(PREFIX):
        return None
    try:
        body = json.loads(msg.get("body") or "{}")
    except ValueError:
        return {"action": "_invalid", "error": "the command isn't valid JSON"}
    return body if isinstance(body, dict) and body.get("action") else {"action": "_invalid",
                                                                         "error": "no action in the command"}


def execute(cfg, project: Path, cmd: dict[str, Any], log: Callable[[str], None] = lambda s: None) -> str:
    """Do one command on one project; returns the reply text."""
    from .harness.orchestrator import Orchestrator

    orch = Orchestrator(cfg, project, on_event=lambda k, d: None)
    action = cmd.get("action")
    kw = {k: v for k, v in cmd.items() if k not in ("action", FOLDER, MACHINE, "chat", "chat_turn", "chat_card",
                                                    "max_cost_usd", "op")}
    from .harness.slash import build_project, cap_budget

    cap_budget(orch, float(cmd["max_cost_usd"]) if cmd.get("max_cost_usd") else None)  # "at most $N" from a chat card
    if action == "_invalid":
        return f"Couldn't do that: {cmd.get('error')}."
    if action == "answer" and "id" not in kw and "question" in kw:  # the plan's own answer: {question, text}
        r = orch.plan_update("answer", **kw)
        return f"Answer saved. {_waiting(r['pending'])}"
    if action == "answer":
        return _answer(orch, kw)
    if action == "autopilot":
        return autopilot_command(cfg, kw)
    if action == "todo_done":
        return todo_done(orch, kw)
    if action == "shared_settings":
        return shared_settings(orch, cfg, kw)
    if action == "looks":
        r = orch.look(kw.get("text", ""))
        names = ", ".join(f"{x['id']} {x['name']}" for x in r["looks"])
        return f"New looks to choose from: {names}. Pick the one you like in the plan."
    if action in orch.PLAN_ACTIONS:
        r = orch.plan_update(action, **kw)
        return f"Done. {_waiting(r['pending'])}"
    if action == "revise":
        r = orch.revise_plan(kw.get("text", ""))
        return r["summary"] + ". The new plan is ready to look at."
    if action == "build":
        return f"The run ended as: {build_project(orch, str(kw.get('goal') or ''))}."
    if action == "approve":
        orch.approve()
        status = orch.run()
        return f"Approved and started. The run ended as: {status}."
    if action == "accept":
        orch.accept(kw.get("task", ""), kw.get("text", ""))
        return f"{kw.get('task')} accepted as it is. The run ended as: {orch.run()}."
    if action in ("retry", "skip"):
        getattr(orch, action)(kw.get("task", ""))
        return f"{action} {kw.get('task')}: done. The run ended as: {orch.run()}."
    if action in ("run", "carry_on"):
        return f"The run ended as: {orch.run()}."
    if action == "profile":
        r = orch.set_profile(str(kw.get("name", "")))
        costs = ", ".join(f"{n} about ${e.get('cost_usd') or 0:.2f}" for n, e in r["estimates"].items())
        return f"This project now uses the {r['profile']} setting. Estimates: {costs}."
    if action == "models":  # /models from the phone's chat: "only <model>" or "any" (harness/onlymodels.py)
        return models_command(orch, cfg, kw)
    if action == "show_it":
        return orch.show_it_now()["reply"]
    if action == "send_bundle":  # another PC moves this project to itself: pack and publish it now (projectmove.py)
        from . import projectmove

        hub = orch._hub()
        if hub is None:
            return "Couldn't send it: this machine isn't on the hub."
        return projectmove.answer_request(cfg, hub, project, orch._hub_name(), kw)
    if action == "steer":
        return orch.steer(kw.get("text", ""))["reply"]
    if action == "ask":
        return orch.ask(kw.get("text", ""))["reply"]
    if action == "asset":  # a ready-made asset's card tapped on the phone: the offer is read again here
        return asset_command(orch, kw, cmd)
    return f"Unknown action {action!r}."


def models_command(orch, cfg, kw: dict[str, Any]) -> str:
    """{"text": "only <service/model>" | "any"}: keep the project to one model, or let any work again."""
    from .harness import onlymodels
    from .harness.config import ModelRef

    words = str(kw.get("text") or "").split()
    if words and words[0].lower() in ("any", "all", "every", "clear"):
        onlymodels.preset(orch.project.root, None, list(cfg.profiles))
        return "Done: any of your models may work on this project again."
    if len(words) == 2 and words[0].lower() == "only":
        try:
            ref = ModelRef.parse(words[1])
        except ValueError:
            return "Couldn't do that: say the model as service/model, like /models only deepseek/deepseek-v4-flash."
        if ref.provider not in (cfg.providers or {}) and ref.provider not in getattr(cfg, "_instances", {}):
            return f"Couldn't do that: {ref.provider} isn't set up on the PC. Add it in Settings → AI services first."
        onlymodels.preset(orch.project.root, str(ref), list(cfg.profiles))
        return f"Done: only {ref} works on this project now. Say /models any to undo it."
    return "Couldn't do that: say /models only <model> or /models any."


def asset_command(orch, kw: dict[str, Any], cmd: dict[str, Any]) -> str:
    """{"card": "asset-…", "button": use | not_this | have_it, "confirmed"?}: the same as tapping the card on the
    PC (harness/assetstage.py). The card's offer is looked up in this project's own offers file."""
    from .harness import assetstage

    o = assetstage.offer_for_card(orch.project.root, str(kw.get("card") or cmd.get("chat_card") or ""))
    if o is None:
        return "Couldn't do that: that ready-made option isn't in this project any more. Ask for a new search."
    button = str(kw.get("button") or "")
    if button not in ("use", "not_this", "have_it"):
        return "Couldn't do that: the card's button wasn't one the PC knows."
    got = orch.asset_answer(o["id"], button, confirmed=kw.get("confirmed") is True, by="owner's phone")
    if got.get("confirm"):
        return f"Are you sure? {got['confirm']} Tap Use it again and say yes."
    return got.get("reply") or ("Done." if got.get("ok") else "Couldn't do that.")


TROUBLE = re.compile(r"\b(couldn'?t|could not|can'?t|cannot|refused|failed|blocked|unknown action|isn't|not allowed|"
                     r"error|are you sure|already closed|nothing was changed|only be turned on|allowed this command once)\b",
                     re.I)


def is_trouble(text: str) -> bool:
    """A reply that reports a refusal or a failure: the owner must see it. Anything else is a receipt."""
    return bool(TROUBLE.search(text or ""))


def _waiting(pending: int) -> str:
    """What the owner reads after a plan change: how many wait, and the one button that applies them."""
    return (f"{pending} change{'s' if pending != 1 else ''} wait{'s' if pending == 1 else ''} for you to press "
            "Update plan.")


def autopilot_command(cfg, kw: dict[str, Any]) -> str:
    """Autopilot from the phone: {"state": "on" | "off" | "status", "until": "08:00", "cap": 2,
    "project": name, "never": true} (or {"on": true/false}). It's one switch for every project."""
    from . import autopilot

    mode = kw.get("state") or ({True: "on", False: "off"}.get(kw.get("on")) if "on" in kw else "status")
    if kw.get("project") and "never" in kw:
        autopilot.set_never(str(kw["project"]), bool(kw["never"]))
        return f"{kw['project']} is {'never' if kw['never'] else 'again'} on autopilot."
    if mode == "on":
        return f"Autopilot on, {autopilot.turn_on(kw.get('until'), kw.get('cap'), cfg=cfg)['label']}."
    if mode == "off":
        autopilot.turn_off("you turned it off from the phone.", cfg=cfg)
        return "Autopilot off."
    st = autopilot.status()
    return f"Autopilot: {st['label']}."


def shared_settings(orch, cfg, kw: dict[str, Any]) -> str:
    """{"changes": {limits, autopilot, default_profile, roles}}: the settings every machine shares (sync.py)."""
    from .autopilot import app_home
    from .sync import change_shared

    hub = orch._hub()
    if hub is None:
        return "Couldn't change the shared settings: this machine isn't on the hub."
    changes = kw.get("changes")
    if not isinstance(changes, dict) or not changes:
        return "Couldn't change the shared settings: nothing to change was sent."
    out = change_shared(hub, changes, cfg.path, app_home(), cfg)
    what = ", ".join(out["changed"]) or "nothing new here"
    return f"Shared settings saved for every machine ({what})."


def todo_done(orch, kw: dict[str, Any]) -> str:
    """A to-do ticked off from the phone: closed in the project's own journal, noting it was the owner."""
    from .hub.journal import JournalError

    hub = orch._hub()
    if hub is None:
        return "Couldn't mark it done: this project isn't on the hub. Mark it done on the PC instead."
    entry = str(kw.get("id") or "").strip()
    if not entry:
        return "Couldn't mark it done: the to-do's id is missing. Refresh the Table and try again."
    try:
        e = hub.journal.close(orch._hub_agent(), entry, note=str(kw.get("note") or "Marked done by the owner from the phone."))
    except JournalError as err:
        return f"Couldn't mark it done: {err}. It may already be closed: refresh the Table."
    return f"Done: \"{e['text'][:80]}\" is ticked off."


def _answer(orch, kw: dict[str, Any]) -> str:
    """A card answered from the phone or another machine: the same as tapping it on the PC."""
    from . import asktimer
    from .asks import finish

    if str(kw.get("id", "")).startswith("shipoffer"):  # a download onto the PC itself: answered there only
        return "That can only be answered on the PC itself."

    from .harness.orchestrator import HarnessError

    try:
        r = asktimer.answer(orch, str(kw.get("id", "")), kw.get("chosen"), str(kw.get("other") or ""),
                            confirmed=bool(kw.get("confirmed")), stamp_seen=kw.get("stamp") or None,
                            skip=bool(kw.get("skip")))
    except HarnessError as e:  # a card that closed, a changed question: said plainly, never silence (1.7.2)
        return str(e)
    return " ".join(x for x in (r["reply"], finish(orch, r)) if x)


def process(cfg, hub, background: bool = False, log: Callable[[str], None] = print, ops_home=None) -> int:
    """One pass: find owner commands for the projects this Roundtable runs, do them, reply."""
    from .harness.orchestrator import Orchestrator

    from .sync import this_machine

    allowed = set((getattr(cfg, "remote", None) or {}).get("owners") or ["me"])
    # the owner's own machines (seats registered in the hub as role: machine) speak for the owner too,
    # so a command sent from the phone's own Roundtable reaches the PC
    allowed |= {a for a, spec in hub.config.agents.items() if getattr(spec, "role", None) == "machine"}
    from . import chat as chatmod
    from . import reach
    from .desktop import app_home

    machine = this_machine()
    me = machine["id"]
    done = 0
    from . import pchub, projectmove

    ops = pchub.log_for(app_home()) if ops_home is None else pchub.log_for(ops_home)
    hub.store.sync()
    for project in project_dirs(cfg):
        orch = Orchestrator(cfg, project)
        agent = orch._hub_agent() if cfg.hub else project.name
        if agent not in hub.config.agents:
            continue
        hub_name = orch._hub_name() if cfg.hub else project.name
        if projectmove.moved_away(hub, hub_name, machine):  # moved to another computer: that one acts for it now
            projectmove.note_moved_here(project, hub, hub_name)
            continue
        reach.read_beat(hub, hub_name, machine, agent=agent,
                        folder=project.name)  # who runs this project (the phone shows it)
        for msg in hub.inbox(agent, unread_only=True, limit=50):
            cmd = parse(msg)
            if cmd is None or msg.get("sender") not in allowed:
                continue
            if cmd.get(FOLDER) and cmd[FOLDER] != project.name:
                continue  # for another project that reports through the same hub agent: leave it for that one
            if cmd.get(MACHINE) and cmd[MACHINE] != me:
                continue  # for another machine (the phone or another PC): leave it for that one
            if cmd.get("chat") and chatmod.cancelled(hub, app_home(), cmd):
                hub.mark_read(agent, [msg["id"]])  # the owner cancelled its card in the chat: never run it
                continue
            op = cmd.get("op")
            if op and ops is not None and not ops.begin(op):
                hub.mark_read(agent, [msg["id"]])  # done already (straight from the phone, or an earlier copy)
                continue
            key = f"{project}:{msg['id']}"
            with _busy_lock:
                if key in _busy:
                    continue
                _busy.add(key)
            hub.mark_read(agent, [msg["id"]])  # claim it before working, so it runs once

            def work(msg=msg, cmd=cmd, agent=agent, key=key, project=project):
                try:
                    log(f"remote: {agent}: {cmd.get('action')}")
                    text = execute(cfg, project, cmd, log)
                except Exception as e:  # every failure goes back to the owner as a reply
                    text = f"Couldn't do '{cmd.get('action')}': {e}"
                finally:
                    if op and ops is not None:
                        ops.finish(op, 200, {"reply": text}, "hub")
                    with _busy_lock:
                        _busy.discard(key)
                try:
                    if cmd.get("chat") and chatmod.command_done(hub, app_home(), cmd, text, ok=not is_trouble(text)):
                        return  # the answer went into the chat it came from, not a letter
                    sent = hub.reply(agent, msg["id"], text)
                    if not is_trouble(text):  # a receipt: it doesn't need the owner, so it arrives already read
                        hub.mark_read(msg["sender"], [sent["id"]])
                except Exception as e:
                    log(f"remote: couldn't reply: {e}")

            if background and cmd.get("action") in LONG:
                threading.Thread(target=work, daemon=True, name=f"remote-{agent}").start()
            else:
                work()
            done += 1
    try:  # in a cloud session: idle projects send their copy now and then, so a PC can take them (projectmove.py)
        projectmove.idle_tick(cfg, hub)
    except Exception as e:  # noqa: BLE001
        log(f"remote: couldn't send a project's copy: {e}")
    return done
