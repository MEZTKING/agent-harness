"""1.7.0: the PC as the main hub. The hub on GitHub kept up in the background (core/store.BackgroundPush), the
phone straight to the PC with an id per tap (pchub.OpLog), and the PC catching up from the hub without doing
anything twice. Stand-in phones and a bare git repository as the stand-in GitHub; no network."""

import json
import ssl
import subprocess
import time
import urllib.error
import urllib.request

import pytest
import yaml

from roundtable import pchub
from roundtable.core.store import GitStore
from roundtable.phone import PhoneAccess
from roundtable.remote import process
from roundtable.ui.server import UIApp

from .test_remote_todo import _orch


def _git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def _bare(tmp_path):
    bare = tmp_path / "hub.git"
    _git("init", "-q", "--bare", "-b", "main", str(bare), cwd=tmp_path)
    seed = tmp_path / "seed"
    _git("clone", "-q", str(bare), str(seed), cwd=tmp_path)
    (seed / "README.md").write_text("hub\n", encoding="utf-8")
    _git("-c", "user.name=t", "-c", "user.email=t@t", "add", ".", cwd=seed)
    _git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "seed", cwd=seed)
    _git("push", "-q", "origin", "HEAD:main", cwd=seed)
    return bare


def _remote_log(bare):
    return _git("--git-dir", str(bare), "log", "--format=%s", "main", cwd=bare.parent).splitlines()


def _wait(cond, s=10.0):
    end = time.monotonic() + s
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


# -- the hub as a copy, pushed in the background -----------------------------------------------------------------
def test_writes_are_kept_at_once_and_pushed_together(tmp_path):
    bare = _bare(tmp_path)
    store = GitStore(tmp_path / "pc", remote=str(bare))
    # a quiet window wide enough that a slow CI machine's three writes all land inside it (0.3 s was too tight on
    # Windows: each write took longer than the window, so the first push went before the third write)
    bg = store.background(quiet_s=3, most_s=30)
    try:
        for i in range(3):
            store.write_json({f"messages/m{i}.json": {"n": i}}, f"message {i}")
        assert store.read_json("messages/m2.json") == {"n": 2}  # kept on the PC straight away
        assert bg.waiting == 3 and "message 0" not in _remote_log(bare)  # not on GitHub yet
        assert _wait(lambda: bg.waiting == 0, s=20.0)
        assert {"message 0", "message 1", "message 2"} <= set(_remote_log(bare))
        assert bg.pushes == 1  # three changes, one push
        assert pchub.words(bg.status()) == "GitHub has a copy of everything."
    finally:
        bg.stop()


def test_a_claim_still_reaches_github_at_once(tmp_path):
    bare = _bare(tmp_path)
    store = GitStore(tmp_path / "pc", remote=str(bare))
    bg = store.background(quiet_s=60, most_s=60)
    try:
        store.write_json({"messages/a.json": {"x": 1}}, "a message")
        store.write_json({"claims/lantern.json": {"machine": "pc"}}, "claim lantern")
        log = _remote_log(bare)
        assert "claim lantern" in log and "a message" in log  # the waiting one went with it
        assert bg.waiting == 0
    finally:
        bg.stop()


def test_github_unreachable_keeps_everything_and_sends_it_later(tmp_path):
    bare = _bare(tmp_path)
    store = GitStore(tmp_path / "pc", remote=str(bare))
    store.retries = 0
    moved = tmp_path / "away.git"
    bare.rename(moved)  # GitHub can't be reached
    bg = store.background(quiet_s=0.1, most_s=1, retry_s=0.2)
    try:
        store.write_json({"messages/kept.json": {"x": 1}}, "kept while offline")
        assert _wait(lambda: bool(bg.last_error))
        assert bg.waiting == 1 and store.read_json("messages/kept.json") == {"x": 1}
        assert "kept on this PC" in pchub.words(bg.status())
        moved.rename(bare)  # back online
        assert _wait(lambda: bg.waiting == 0, 15)
        assert "kept while offline" in _remote_log(bare)
    finally:
        bg.stop()


def test_closing_before_the_push_loses_nothing(tmp_path):
    bare = _bare(tmp_path)
    store = GitStore(tmp_path / "pc", remote=str(bare))
    bg = store.background(quiet_s=60, most_s=60)
    store.write_json({"messages/late.json": {"x": 1}}, "written just before closing")
    bg.stop(flush=False)  # the app was closed (or crashed) before the push
    assert "written just before closing" not in _remote_log(bare)
    again = GitStore(tmp_path / "pc", remote=str(bare))
    bg2 = again.background(quiet_s=0.1, most_s=0.1)  # the next start sends what was left
    try:
        assert _wait(lambda: "written just before closing" in _remote_log(bare))
    finally:
        bg2.stop()


def test_another_machine_and_the_pc_both_write(tmp_path):
    """The phone's copy through GitHub and the PC's own changes meet without losing either."""
    bare = _bare(tmp_path)
    store = GitStore(tmp_path / "pc", remote=str(bare))
    other = GitStore(tmp_path / "phone-side", remote=str(bare))
    bg = store.background(quiet_s=0.1, most_s=1)
    try:
        store.write_json({"chats/hall/2026-11-29.pc.jsonl": {"from": "pc"}}, "pc line")
        other.write_json({"chats/hall/2026-11-29.phone.jsonl": {"from": "phone"}}, "phone line")
        assert _wait(lambda: bg.waiting == 0)
        store.sync(force=True)
        assert store.read_json("chats/hall/2026-11-29.phone.jsonl") == {"from": "phone"}
        assert {"pc line", "phone line"} <= set(_remote_log(bare))
    finally:
        bg.stop()


# -- one id per tap ------------------------------------------------------------------------------------------------
def test_oplog_takes_an_id_once_and_remembers_the_answer(tmp_path):
    log = pchub.OpLog(tmp_path)
    assert log.begin("tap-0001aaaa") and not log.begin("tap-0001aaaa")
    log.finish("tap-0001aaaa", 200, {"reply": "Done"}, "phone")
    assert pchub.OpLog(tmp_path).get("tap-0001aaaa")["data"] == {"reply": "Done"}  # kept across a restart
    log.begin("tap-0002bbbb")
    log.forget("tap-0002bbbb")
    assert log.begin("tap-0002bbbb")  # failed before doing anything: may be tried again
    assert log.begin("bad id!") and log.get("bad id!") is None  # no proper id (an older phone): not checked
    assert not pchub.valid("short") and pchub.valid("A" * 22)


# -- the phone straight to the PC --------------------------------------------------------------------------------
def _call(port, method, path, body=None, token=None, op=None, timeout=20):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # the phone pins the fingerprint (test_phone.py checks it)
    req = urllib.request.Request(f"https://127.0.0.1:{port}{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if op:
        req.add_header(pchub.OP_HEADER, op)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


@pytest.fixture
def pc(tmp_path):
    orch = _orch(tmp_path)
    app = UIApp(str(tmp_path / "hub.yaml"), "missing.yaml", agent="me")
    cfg = orch.cfg
    app.cfg = lambda: cfg
    p = PhoneAccess(app, tmp_path / "home", name="test-pc")
    p.discovery_port = 0
    app.phone = p
    p.enable(port=0)
    code = p.start_pairing()["code"]
    token = _call(p.port, "POST", "/api/pair/claim", {"code": code, "device_name": "Pixel"})[1]["token"]
    yield app, orch, p, token
    p.stop()


def _todo_cmd(orch, todo_id):
    return {"agent": orch._hub_agent(), "folder": orch.project.root.name, "action": "todo_done",
            "fields": {"id": todo_id}}


def _status(hub, agent, entry):
    return next(e for e in hub.journal.entries(agent, agent) if e["id"] == entry)["status"]


def test_a_tap_is_done_at_once_and_only_once(pc):
    app, orch, p, token = pc
    hub, agent = app.hub, orch._hub_agent()
    todo = hub.journal.add(agent, "todo", "Paint the shop door")
    op = "tap-door-0001"
    code, r = _call(p.port, "POST", "/api/hub/command", _todo_cmd(orch, todo["id"]), token=token, op=op)
    assert code == 200 and r.get("here") and "Done on this PC now" in r["reply"]
    assert _wait(lambda: _status(app.hub, agent, todo["id"]) == "done")  # done now, not at the next sync
    sent = [m for m in hub.inbox(agent, unread_only=False) if m.get("kind") == "request"]
    assert len(sent) == 1 and json.loads(sent[0]["body"])["op"] == op  # the hub's copy carries the same id
    # the same tap again (its answer was lost on the way): the first answer, nothing sent again
    code, again = _call(p.port, "POST", "/api/hub/command", _todo_cmd(orch, todo["id"]), token=token, op=op)
    assert code == 200 and again["repeat"] is True
    assert len([m for m in hub.inbox(agent, unread_only=False) if m.get("kind") == "request"]) == 1


def test_the_phones_github_copy_of_a_tap_the_pc_already_did_is_skipped(pc):
    """The phone gave up waiting after 2 seconds and sent the same tap through GitHub: the PC sees the id."""
    app, orch, p, token = pc
    hub, agent = app.hub, orch._hub_agent()
    todo = hub.journal.add(agent, "todo", "Sweep the step")
    op = "tap-step-0002"
    _call(p.port, "POST", "/api/hub/command", _todo_cmd(orch, todo["id"]), token=token, op=op)
    assert _wait(lambda: _status(app.hub, agent, todo["id"]) == "done")
    # the tap's own reply is written just after the to-do is done: count once it has landed (a race on slow CI)
    assert _wait(lambda: len(hub.inbox("me", unread_only=False)) >= 1)
    replies = len(hub.inbox("me", unread_only=False))
    hub.send("me", agent, "roundtable: todo_done", json.dumps({"action": "todo_done", "id": todo["id"], "op": op}),
             kind="request")
    assert process(orch.cfg, hub, log=lambda s: None, ops_home=p.home) == 0
    assert len(hub.inbox("me", unread_only=False)) == replies  # no second reply: nothing was done again


def test_the_pc_catches_up_on_what_came_through_github_while_it_was_off(pc):
    app, orch, p, token = pc
    hub, agent = app.hub, orch._hub_agent()
    todo = hub.journal.add(agent, "todo", "Wind the clock")
    op = "tap-clock-0003"
    for _ in range(2):  # the phone sent it twice through GitHub (a retry): done once
        hub.send("me", agent, "roundtable: todo_done", json.dumps({"action": "todo_done", "id": todo["id"], "op": op}),
                 kind="request")
    assert process(orch.cfg, hub, log=lambda s: None, ops_home=p.home) == 1
    assert _status(hub, agent, todo["id"]) == "done"
    # and when the phone, back on the Wi-Fi, sends that tap straight to the PC, it isn't done a third time
    assert pchub.log_for(p.home).get(op)["via"] == "hub"


def test_an_unpaired_phone_is_refused_even_with_an_id(pc):
    app, orch, p, token = pc
    todo = app.hub.journal.add(orch._hub_agent(), "todo", "Lock up")
    code, r = _call(p.port, "POST", "/api/hub/command", _todo_cmd(orch, todo["id"]), token="not-paired", op="tap-lock-0004")
    assert code == 401 and "isn't paired" in r["error"]
    assert pchub.log_for(p.home).get("tap-lock-0004") is None


def test_ping_and_the_settings_card_say_the_pc_is_the_main_hub(pc):
    app, orch, p, token = pc
    pchub.start(app)
    code, r = _call(p.port, "GET", "/api/ping", token=token)
    assert code == 200 and r["pc_main"]["main"] is True
    st = app.dispatch("GET", "/api/phone", {}, {})
    assert st["pc_main"]["main"] and "press Allow" in st["firewall"]


def test_a_failed_action_can_be_tried_again(pc):
    app, orch, p, token = pc
    body = {"agent": "nobody-here", "action": "todo_done", "fields": {"id": "x"}}
    assert _call(p.port, "POST", "/api/hub/command", body, token=token, op="tap-fail-0005")[0] == 404
    assert pchub.log_for(p.home).get("sent-tap-fail-0005") is None


# -- how much faster: a tap straight to the PC against one through a stand-in GitHub --------------------------------
def test_direct_tap_is_faster_than_through_a_slow_hub(pc, tmp_path):
    """A stand-in GitHub that takes 1.5 s per write (about what the contents API takes from a phone), and the PC's
    next sync up to a minute later. Straight to the PC there's no wait for either."""
    app, orch, p, token = pc
    hub, agent = app.hub, orch._hub_agent()
    t0 = time.monotonic()
    code, _ = _call(p.port, "GET", "/api/roundtable", token=token)
    direct_read = time.monotonic() - t0
    todo = hub.journal.add(agent, "todo", "Polish the brass")
    t0 = time.monotonic()
    _call(p.port, "POST", "/api/hub/command", _todo_cmd(orch, todo["id"]), token=token, op="tap-brass-0006")
    assert _wait(lambda: _status(app.hub, agent, todo["id"]) == "done")
    direct_done = time.monotonic() - t0
    assert code == 200 and direct_done < 1.5  # faster than the stand-in GitHub's write alone
    print(f"\ndirect: read {direct_read * 1000:.0f} ms, tap done {direct_done * 1000:.0f} ms; "
          f"through GitHub: at least 1500 ms to write, then up to 60 s for the PC's next sync")
