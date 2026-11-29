"""1.7.2: a command card that keeps coming back (the owner: "This question keeps coming back even after I allow
everything in project"). A card whose run stopped is withdrawn, with one plain line; an answer for a closed card gets a
plain reply; "Allow everything" through GitHub allows the command once and says so; an answered command doesn't ask
again after the run restarts; the card's face is short. Made-up projects only."""

import json
import subprocess
import sys
import threading
import time

import pytest

from roundtable import asks as asklib
from roundtable.harness import fullperm
from roundtable.harness import gate as gatelib
from roundtable.harness.gate import Gate

STOPPED = "The run that asked this has stopped. It will ask again when it carries on."


@pytest.fixture
def proj(tmp_path):
    root = tmp_path / "music-box"
    (root / ".harness").mkdir(parents=True)
    (root / ".harness" / "project.json").write_text("{}", encoding="utf-8")
    return root


def dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def left_card(root, cid="20261129T072000-abc123", pid=None, expires=None, answered=False, title="Build the app"):
    """What a run that was stopped mid-question leaves behind."""
    d = root / gatelib.GATE_DIR
    d.mkdir(parents=True, exist_ok=True)
    now = time.time()
    card = {"id": cid, "command": "npm install electron 2>&1", "preview": "npm install electron 2>&1",
            "reasons": ["it downloads and installs electron from the internet"], "mode": "risky",
            "task": {"id": "T20", "title": title}, "expires": now + 1800 if expires is None else expires,
            "expires_at": "2026-11-29T07:50:00Z", "pid": pid if pid is not None else dead_pid()}
    (d / f"{cid}.ask.json").write_text(json.dumps(card), encoding="utf-8")
    if answered:
        (d / f"{cid}.answer.json").write_text(json.dumps({"choice": "allow"}), encoding="utf-8")
    return card


def wait_for_card(gate):
    for _ in range(200):
        if gate.pending():
            return gate.pending()[0]
        time.sleep(0.02)
    raise AssertionError("no card")


# -- 1. a card whose run stopped is withdrawn ---------------------------------------------------------------------
@pytest.mark.skipif(sys.platform == "win32", reason="a process's end is read by its expiry there")
def test_a_stopped_runs_card_is_withdrawn_with_one_plain_line(proj):
    left_card(proj)
    cards = asklib.command_asks(proj)
    assert [c["kind"] for c in cards] == ["gate_notice"]  # no live card, no live buttons
    note = cards[0]
    assert note["detail"] == STOPPED and note["question"] == "Build the app"
    assert [o["id"] for o in note["options"]] == ["ok"] and note["allow_other"] is False
    assert not list((proj / gatelib.GATE_DIR).glob("*.ask.json"))  # the ask file is tidied away
    assert len(asklib.command_asks(proj)) == 1  # the line once, not one per look
    asklib.answer_ask(_Orch(proj), note["id"], ["ok"])
    assert asklib.command_asks(proj) == []


def test_a_card_past_its_time_limit_is_withdrawn_even_when_the_process_seems_alive(proj):
    import os

    left_card(proj, pid=os.getpid(), expires=time.time() - 60)  # Windows can't tell a process's end: the clock can
    assert [c["kind"] for c in asklib.command_asks(proj)] == ["gate_notice"]


@pytest.mark.skipif(sys.platform == "win32", reason="a process's end is read by its expiry there")
def test_an_answered_card_whose_run_stopped_goes_quietly(proj):
    left_card(proj, answered=True)
    assert asklib.command_asks(proj) == []
    assert not list((proj / gatelib.GATE_DIR).glob("*.json")) or not gatelib.notices(proj)


@pytest.mark.skipif(sys.platform == "win32", reason="a process's end is read by its expiry there")
def test_what_is_published_to_the_hub_has_no_live_card(tmp_path):
    from .test_gate import make

    orch, *_ = make(tmp_path)
    orch.start("hello")
    left_card(orch.project.root)
    data = json.loads(orch._asks_json())
    kinds = [a["kind"] for a in data["asks"]]
    assert "command" not in kinds and "gate_notice" in kinds


def test_the_desktop_reading_the_hub_shows_an_old_command_card_as_a_plain_line(tmp_path):
    from roundtable.ui import hall

    (tmp_path / "plans").mkdir()
    old = asklib.command_ask({"id": "x1", "command": "npm install", "reasons": [], "task": {"id": "T20", "title": "Build it"},
                              "expires_at": "2026-11-29T07:28:00Z"})
    fresh = asklib.command_ask({"id": "x2", "command": "npm test", "reasons": [], "task": {},
                                "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 600))})
    (tmp_path / "plans" / "music.asks.json").write_text(json.dumps({"asks": [old, fresh]}), encoding="utf-8")
    got = hall.read_hub_asks(tmp_path, "music")
    assert got[0]["kind"] == "gate_notice" and got[0]["options"] == [] and got[0]["detail"] == STOPPED
    assert got[1]["kind"] == "command" and got[1]["options"]


# -- 2 and 3. answers that can't do what they asked ----------------------------------------------------------------
def test_an_answer_for_a_closed_command_card_gets_a_plain_reply(tmp_path):
    from roundtable import remote

    from .test_gate import make

    orch, *_ = make(tmp_path)
    for chosen in (["allow"], ["everything"]):
        text = remote.execute(orch.cfg, orch.project.root, {"action": "answer", "id": "command:20261129T072000-abc123",
                                                             "chosen": chosen, "confirmed": True})
        assert text == "That question had already closed – nothing was changed."
        assert remote.is_trouble(text)  # it arrives unread: the owner sees it
    assert not fullperm.active(orch.project.root)


# -- 4. the same command doesn't come back -------------------------------------------------------------------------
def _ask_and_answer(root, command, choice, origin="pc"):
    gate = Gate(root, timeout=5, poll=0.02)
    out = {}
    t = threading.Thread(target=lambda: out.setdefault("r", gate.check(command, mode="risky")))
    t.start()
    card = asklib.command_ask(wait_for_card(gate))
    asklib.answer_ask(_Orch(root), card["id"], [choice], confirmed=True, origin=origin)
    t.join(5)
    return out["r"]


@pytest.mark.parametrize("choice", ["always", "everything"])
def test_after_always_or_everything_a_restarted_run_runs_it_without_asking(proj, choice):
    command = "npm install electron 2>&1"
    assert _ask_and_answer(proj, command, choice) is None
    published = []
    again = Gate(proj, timeout=0.3, poll=0.02, on_change=lambda: published.append(1))  # a new run, a new gate
    assert again.check(command, mode="risky") is None
    assert published == [] and asklib.command_asks(proj) == []  # no card was put up at all


def test_allow_once_still_asks_next_time(proj):
    command = "npm install electron"
    assert _ask_and_answer(proj, command, "allow") is None
    assert Gate(proj).needs(command, "risky")


# -- the card's face: short first ----------------------------------------------------------------------------------
def test_the_card_leads_with_what_the_work_needs():
    card = asklib.command_ask({"id": "c1", "command": "npm run make -- --platform win32 && zip -r out.zip out",
                               "reasons": ["it downloads and installs electron from the internet"],
                               "task": {"id": "T20", "title": "Build the Windows app: the Electron wrapper and the zip"}})
    assert card["question"] == "Build the Windows app: the Electron wrapper and the zip"
    assert card["detail"] == "" and card["header"] == "Your OK"
    assert [o["label"] for o in card["options"]] == ["Allow", "Always allow", "Don't", "Allow everything"]
    assert card["why"].startswith("It downloads and installs electron") and card["command"].startswith("npm run make")
    assert card["task"]["id"] == "T20"  # behind More, not on the face


@pytest.mark.parametrize("reason,heading", [
    ("it downloads and installs electron, electron-builder from the internet",
     "Download and install electron, electron-builder from the internet"),
    ("it sends your code to GitHub or another server", "Send your code to GitHub or another server"),
    ("it force-pushes or deletes on the server, which can overwrite work there",
     "Force-push or delete on the server, which can overwrite work there"),
    ("it can wipe a disk", "Wipe a disk"),
    ("it shuts down or restarts the computer", "Shut down or restart the computer"),
    ("the script build.sh it runs: it deletes ../x, outside the project", "Delete ../x, outside the project"),
    (gatelib.EVERY, "Run a step of the work"),
])
def test_without_a_task_title_the_heading_is_the_reason_in_plain_words(reason, heading):
    card = asklib.command_ask({"id": "c1", "command": "secret-looking --raw command", "reasons": [reason], "task": {}})
    assert card["question"] == heading and "--raw" not in card["question"]


def test_a_tool_card_leads_with_what_it_wants_to_do():
    card = asklib.command_ask({"id": "c1", "command": "Delete notes.txt", "reasons": ["it deletes something"],
                               "task": {"id": "T2", "title": "Tidy up"}, "doing": "Delete notes.txt", "tool": "delete_file"})
    assert card["question"] == "Delete notes.txt"
    assert "everything" not in [o["id"] for o in card["options"]]


class _Orch:
    def __init__(self, root):
        from roundtable.harness.orchestrator import Project

        self.project = Project(root)
