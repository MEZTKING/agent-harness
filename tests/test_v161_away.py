"""1.6.1: a command for a project another computer builds says plainly when that computer is off, and the same
answer is never sent twice while one waits. A made-up hub."""

import json

from roundtable import sync
from roundtable.ui.roundtable import build
from roundtable.ui.server import UIApp

from .test_hall import _hub_repo

ASK = {"id": "money", "kind": "money", "header": "Money", "question": "Are you sure? Carry on with $2.00 more?",
       "options": [{"id": "more", "label": "Carry on with $2.00 more"}], "stamp": "abc", "answer": None}


def world(tmp_path, last_seen="2026-11-28T14:20:00Z"):
    repo, app_yaml = _hub_repo(tmp_path, {"me": {}, "harness": {"description": "the project runner"}})
    plans = repo / "plans"
    plans.mkdir()
    (plans / "harness--music-player.md").write_text(
        "_Plan status: waiting for the owner · updated 2026-11-28T10:00:00Z_\n\n# A music player\n", encoding="utf-8")
    (plans / "harness--music-player.asks.json").write_text(json.dumps(
        {"asks": [ASK], "machine": "cloud-7", "machine_name": "the cloud machine"}), encoding="utf-8")
    (repo / "machines").mkdir()
    (repo / "machines" / "cloud-7.json").write_text(json.dumps(
        {"id": "cloud-7", "name": "the cloud machine", "kind": "pc", "listening": True, "last_seen": last_seen}),
        encoding="utf-8")
    app = UIApp(str(app_yaml), "missing.yaml", agent="me")
    return app, repo


def answer(app):
    return app.hub_command({"agent": "harness", "folder": "music-player", "action": "answer",
                            "fields": {"id": "money", "stamp": "abc", "chosen": ["more"], "confirmed": True}})


def test_an_away_computer_is_said_plainly_and_the_answer_isnt_sent_twice(tmp_path, monkeypatch):
    monkeypatch.setenv(sync.MACHINE_ENV, "pc-desk")
    app, repo = world(tmp_path)
    r = answer(app)
    assert r["away"] and "hasn't been on since 28 November at 14:20 UTC" in r["reply"]
    assert "Its work waits until it is." in r["reply"] and not r["reply"].startswith("Sent: it starts")
    again = answer(app)
    assert again["waiting"] and again["reply"].startswith("Waiting for the cloud machine")
    assert len(app.hub.inbox("harness", unread_only=True)) == 1  # sent once, not twice
    plan = app.hub_plan({"name": ["harness--music-player"]})
    assert plan["away"].startswith("That computer (the cloud machine) hasn't been on since")
    assert plan["asks"][0]["waiting"].startswith("Waiting for the cloud machine")
    data = build(app)
    seat = next(s for s in data["seats"] if s["id"] == "music-player")
    assert "hasn't been on since" in seat["away"]
    need = next(n for n in data["needs_you"] if n["project"] == "music-player")
    assert need["away"] and need["ask"]["waiting"].startswith("Waiting for the cloud machine")
    # once that computer reads it, it can be sent again
    app.hub.mark_read("harness", [m["id"] for m in app.hub.inbox("harness", unread_only=True)])
    assert not answer(app).get("reply", "").startswith("Waiting for")


def test_a_computer_that_is_on_gets_the_usual_words(tmp_path, monkeypatch):
    monkeypatch.setenv(sync.MACHINE_ENV, "pc-desk")
    app, _ = world(tmp_path, last_seen=sync.utcnow())
    r = answer(app)
    assert r["reply"].startswith("Sent: it starts when that computer next checks the hub") and not r["away"]
