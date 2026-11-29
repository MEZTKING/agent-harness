"""Moving a project from one computer to another through the hub (1.7.6, projectmove.py).

Two machines (a cloud one and the owner's PC, each with its own home and hub clone) share one made-up hub
repository (a local bare repository). Made-up projects only."""

import io
import json
import subprocess
import tarfile
from pathlib import Path

import pytest
import yaml

from roundtable import projectmove as pm
from roundtable import sync
from roundtable.harness.config import load_config
from roundtable.harness.orchestrator import HarnessError, Orchestrator

from .test_sync import RAW, _git, hub_for, machine_hub, remote  # noqa: F401 - the fixture

CLOUD = {"id": "pc-cloud", "name": "PC (CLOUD)", "kind": "pc"}
PC = {"id": "pc-desk", "name": "PC (DESK)", "kind": "pc"}


def be(monkeypatch, m):
    monkeypatch.setenv(sync.MACHINE_ENV, m["id"])
    monkeypatch.setenv(sync.MACHINE_NAME_ENV, m["name"])


def machine(tmp_path, remote, name):
    """One machine: its hub clone, harness.yaml, lab and projects folder."""
    hub_yaml = machine_hub(tmp_path, remote, name)
    d = tmp_path / name
    raw = json.loads(json.dumps(RAW))
    raw["hub"] = {"config": str(hub_yaml), "agent": "harness"}
    raw["improve"] = {"lab_dir": str(d / "lab")}
    (d / "harness.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")
    (d / "projects").mkdir()
    return {"hub_yaml": hub_yaml, "harness": d / "harness.yaml", "projects": d / "projects", "lab": d / "lab"}


def seat(hub, m):
    sync.register_seat(hub, m["id"], m["name"], "pc")
    sync.write_heartbeat(hub, m, listening=True, force=True)


@pytest.fixture
def two(tmp_path, remote, monkeypatch):  # noqa: F811
    monkeypatch.setenv("ROUNDTABLE_NO_BALANCE", "1")
    cloud, pc = machine(tmp_path, remote, "cloud"), machine(tmp_path, remote, "pc")
    be(monkeypatch, CLOUD)
    cfg = load_config(str(cloud["harness"]))
    root = cloud["projects"] / "shop"
    Orchestrator(cfg, root).start("a made-up bakery shop", require_approval=True)
    (root / "index.html").write_text("<h1>Bakery</h1>\n", encoding="utf-8")
    (root / ".gitignore").write_text("node_modules/\ndist/\n", encoding="utf-8")
    _git("add", "-A", cwd=root)
    _git("commit", "-qm", "first page", cwd=root)
    _git("checkout", "-qb", "harness/try", cwd=root)
    (root / "extra.js").write_text("// on a side branch\n", encoding="utf-8")
    _git("add", "-A", cwd=root)
    _git("commit", "-qm", "side", cwd=root)
    _git("checkout", "-q", "-", cwd=root)
    (root / "index.html").write_text("<h1>Bakery</h1><p>not committed yet</p>\n", encoding="utf-8")
    (root / "notes.txt").write_text("a new file\n", encoding="utf-8")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "big.js").write_text("x" * 1000, encoding="utf-8")
    (root / ".harness" / "worktrees").mkdir()
    (root / ".harness" / "worktrees" / "junk.txt").write_text("cache", encoding="utf-8")
    (root / ".harness" / "events.jsonl").write_text(json.dumps({"path": str(root / "index.html")}) + "\n",
                                                    encoding="utf-8")
    chub = hub_for(cloud["hub_yaml"])
    seat(chub, CLOUD)
    key = sync.project_key(root, "harness--shop")  # it was built there: its claim, released after the run
    c = sync.Claim(chub, key, "r0", CLOUD, hub_name="harness--shop", folder="shop")
    chub.store.write_json({sync.claim_path(key): c.record("released", status="paused")}, "claim")
    return {"cloud": cloud, "pc": pc, "root": root, "cfg": cfg, "chub": chub, "hub_name": "harness--shop"}


def test_pack_publish_take_on_another_machine(two, monkeypatch):
    out = pm.publish(two["chub"], two["root"], two["hub_name"], CLOUD)
    assert out["published"] and out["bundle"]["parts"] and out["bundle"]["machine"] == CLOUD["id"]
    again = pm.publish(two["chub"], two["root"], two["hub_name"], CLOUD)
    assert not again["published"]  # nothing changed: nothing new in the hub
    be(monkeypatch, PC)
    phub = hub_for(two["pc"]["hub_yaml"])
    seat(phub, PC)
    v = pm.view(phub, two["hub_name"], two["pc"]["projects"], PC)
    assert v["can_move"] and v["bundle"]["machine_name"] == "PC (CLOUD)"
    r = pm.take(phub, two["hub_name"], two["pc"]["projects"], two["pc"]["lab"], PC)
    dest = Path(r["path"])
    assert dest == (two["pc"]["projects"] / "shop").resolve() and "Built on this PC" in r["words"]
    # the work: every branch, the commit, what wasn't committed yet, never node_modules or the worktrees
    assert "not committed yet" in (dest / "index.html").read_text(encoding="utf-8")
    assert (dest / "notes.txt").is_file() and not (dest / "node_modules").exists()
    branches = subprocess.run(["git", "branch", "--format=%(refname:short)"], cwd=dest, capture_output=True,
                              text=True).stdout.split()
    assert "harness/try" in branches
    assert not (dest / ".harness" / "worktrees").exists()
    assert (dest / ".harness" / "tasks.json").is_file() and (dest / ".harness" / "moved.json").is_file()
    events = (dest / ".harness" / "events.jsonl").read_text(encoding="utf-8")
    # paths re-pointed (in a JSON file a Windows path's backslashes are written doubled)
    assert str(dest) in events or json.dumps(str(dest))[1:-1] in events
    assert str(two["root"]) not in (dest / ".harness" / "events.jsonl").read_text(encoding="utf-8")
    # the PC's lab has it, and the claim says the PC holds it now
    from roundtable.improve.lab import Lab

    assert dest in [p.resolve() for p in Lab(two["pc"]["lab"]).projects()]
    w = sync.where_is(phub, two["hub_name"])
    assert w["machine"] == PC["id"] and sync.builder_state(phub, two["hub_name"], me=PC) is None
    assert pm.view(phub, two["hub_name"], two["pc"]["projects"], PC)["here"]
    # carry on works on the PC: a run there takes the claim
    pcfg = load_config(str(two["pc"]["harness"]))
    orch = Orchestrator(pcfg, dest)
    assert orch.project.meta()["goals"] == ["a made-up bakery shop"]
    orch._hold()
    assert orch._live is not None
    orch._let_go("paused")
    # the old machine is told and stops: its runs refuse, its commands are left for the PC, no more copies
    be(monkeypatch, CLOUD)
    two["chub"].store.sync(force=True)
    assert "moved to PC (DESK)" in pm.moved_away(two["chub"], two["hub_name"], CLOUD)
    old = Orchestrator(two["cfg"], two["root"])
    old.project.save_meta({**old.project.meta(), "plan_approved": True})
    with pytest.raises(HarnessError, match="moved to PC"):
        old._hold()
    assert pm.after_run(two["cfg"], two["chub"], two["root"], two["hub_name"]) is None


def test_the_one_tap_asks_the_other_machine_which_sends_a_fresh_copy(two, monkeypatch):
    from roundtable.remote import process

    be(monkeypatch, PC)
    phub = hub_for(two["pc"]["hub_yaml"])
    seat(phub, PC)
    # the cloud machine answers the request while the PC waits (one pass of its remote commands)
    calls = {"n": 0}

    def tick(_s):
        calls["n"] += 1
        if calls["n"] == 1:
            be(monkeypatch, CLOUD)
            assert process(load_config(str(two["cloud"]["harness"])), two["chub"], log=lambda s: None) == 1
            be(monkeypatch, PC)

    monkeypatch.setattr(pm.time, "sleep", tick)
    r = pm.ask_and_take(phub, two["hub_name"], "harness", "me", two["pc"]["projects"], two["pc"]["lab"], PC,
                        wait_s=60)
    assert Path(r["path"]).is_dir() and r["from"] == "PC (CLOUD)"
    assert pm.newest(phub, two["hub_name"])["request"]  # made for this request


def test_the_saved_copy_is_used_when_the_other_machine_is_off(two, monkeypatch):
    pm.publish(two["chub"], two["root"], two["hub_name"], CLOUD)
    two["chub"].store.write_json({f"machines/{CLOUD['id']}.json": {**CLOUD, "seat": CLOUD["id"], "listening": True,
                                                                    "last_seen": "2026-01-01T00:00:00Z"}}, "off")
    be(monkeypatch, PC)
    phub = hub_for(two["pc"]["hub_yaml"])
    seat(phub, PC)
    v = pm.view(phub, two["hub_name"], two["pc"]["projects"], PC)
    assert v["can_move"] and "copy" in v["words"]
    r = pm.ask_and_take(phub, two["hub_name"], "harness", "me", two["pc"]["projects"], two["pc"]["lab"], PC,
                        wait_s=0)
    assert Path(r["path"]).is_dir()


def test_only_the_newest_two_copies_are_kept(two):
    names = []
    for i in range(3):
        (two["root"] / "notes.txt").write_text(f"change {i}\n", encoding="utf-8")
        b = pm.publish(two["chub"], two["root"], two["hub_name"], CLOUD)["bundle"]
        names.append(b["parts"][0]["name"])
    m = pm.manifest(two["chub"], two["hub_name"])
    assert len(m["bundles"]) == 2
    d = sync.hub_root(two["chub"]) / pm.bundle_dir(two["hub_name"])
    assert not (d / names[0]).exists() and (d / names[1]).exists() and (d / names[2]).exists()


def test_a_key_in_the_project_is_never_packed(two, tmp_path):
    (two["root"] / "config.env").write_text("DEEPSEEK_API_KEY=sk-a1b2c3d4e5f6a7b8c9d0e1f2a3b4\n", encoding="utf-8")
    with pytest.raises(pm.MoveError, match="config.env"):
        pm.pack(two["root"], tmp_path / "b.tar.gz", two["hub_name"], CLOUD)
    (two["root"] / "config.env").write_text("DEEPSEEK_API_KEY=proxy-injected\n", encoding="utf-8")
    pm.pack(two["root"], tmp_path / "b.tar.gz", two["hub_name"], CLOUD)  # the placeholder is fine
    # a token that was committed once and taken out later is still in the history
    (two["root"] / "old.txt").write_text("token ghp_" + "a1" * 18 + "\n", encoding="utf-8")
    _git("add", "-A", cwd=two["root"])
    _git("commit", "-qm", "oops", cwd=two["root"])
    (two["root"] / "old.txt").unlink()
    _git("add", "-A", cwd=two["root"])
    _git("commit", "-qm", "taken out", cwd=two["root"])
    with pytest.raises(pm.MoveError, match="earlier version of old.txt"):
        pm.pack(two["root"], tmp_path / "c.tar.gz", two["hub_name"], CLOUD)


def test_a_key_in_harness_files_is_refused_too(two, tmp_path):
    (two["root"] / ".harness" / "chat.jsonl").write_text('{"text": "my key is sk-ant-' + "x1" * 20 + '"}\n',
                                                         encoding="utf-8")
    with pytest.raises(pm.MoveError, match=r"\.harness/chat\.jsonl"):
        pm.pack(two["root"], tmp_path / "b.tar.gz", two["hub_name"], CLOUD)


def test_find_secret_leaves_ordinary_words_alone():
    assert pm.find_secret("the task-manager and disk-usage-checker-for-everything") is None
    assert pm.find_secret("OPENAI_API_KEY: ${OPENAI_API_KEY}") is None
    assert pm.find_secret("-----BEGIN OPENSSH PRIVATE KEY-----")[1] == "a private key"


def test_too_big_is_said_plainly(two, tmp_path):
    with pytest.raises(pm.MoveError, match="too big to move"):
        pm.pack(two["root"], tmp_path / "b.tar.gz", two["hub_name"], CLOUD, max_bytes=100)


def _bad(tmp_path, members, about=None):
    p = tmp_path / "bad.tar.gz"
    with tarfile.open(p, "w:gz") as tar:
        a = json.dumps(about or {"format": 1, "folder": "shop"}).encode()
        info = tarfile.TarInfo("about.json")
        info.size = len(a)
        tar.addfile(info, io.BytesIO(a))
        for m, data in members:
            if data is not None:
                m.size = len(data)
                tar.addfile(m, io.BytesIO(data))
            else:
                tar.addfile(m)
    return p


@pytest.mark.parametrize("make", [
    lambda: (tarfile.TarInfo("harness/../../evil.txt"), b"x"),
    lambda: (tarfile.TarInfo("/etc/evil"), b"x"),
    lambda: (tarfile.TarInfo("work/.git/hooks/post-checkout"), b"#!/bin/sh\n"),
    lambda: (tarfile.TarInfo("elsewhere/file"), b"x"),
])
def test_bad_bundles_are_refused(tmp_path, make):
    m, data = make()
    with pytest.raises(pm.MoveError):
        pm.check_bundle(_bad(tmp_path, [(m, data)]))
    assert not (tmp_path / "evil.txt").exists()


def test_links_and_strange_folders_are_refused(tmp_path):
    link = tarfile.TarInfo("work/out")
    link.type = tarfile.SYMTYPE
    link.linkname = "/etc"
    with pytest.raises(pm.MoveError, match="link"):
        pm.check_bundle(_bad(tmp_path, [(link, None)]))
    with pytest.raises(pm.MoveError, match="strange folder"):
        pm.check_bundle(_bad(tmp_path, [], {"format": 1, "folder": "../up"}))
    with pytest.raises(pm.MoveError, match="different version"):
        pm.check_bundle(_bad(tmp_path, [], {"format": 99, "folder": "shop"}))


def test_a_repository_link_pointing_outside_is_refused(two, tmp_path):
    (two["root"] / "escape").symlink_to("../../../../etc")
    _git("add", "-A", cwd=two["root"])
    _git("commit", "-qm", "link", cwd=two["root"])
    with pytest.raises(pm.MoveError, match="outside the project"):
        pm.pack(two["root"], tmp_path / "b.tar.gz", two["hub_name"], CLOUD)


def test_a_damaged_copy_is_refused(two, monkeypatch):
    pm.publish(two["chub"], two["root"], two["hub_name"], CLOUD)
    part = pm.newest(two["chub"], two["hub_name"])["parts"][0]["name"]
    p = sync.hub_root(two["chub"]) / pm.bundle_dir(two["hub_name"]) / part
    p.write_bytes(p.read_bytes()[:-5] + b"xxxxx")
    monkeypatch.setattr(two["chub"].store, "sync", lambda force=False: None)  # as it arrived, damaged
    with pytest.raises(pm.MoveError, match="damaged"):
        pm.take(two["chub"], two["hub_name"], two["pc"]["projects"], None, PC)


def test_a_folder_already_there_is_left_alone(two):
    pm.publish(two["chub"], two["root"], two["hub_name"], CLOUD)
    (two["pc"]["projects"] / "shop").mkdir()
    (two["pc"]["projects"] / "shop" / "mine.txt").write_text("the owner's", encoding="utf-8")
    with pytest.raises(pm.MoveError, match="already a folder called shop"):
        pm.take(two["chub"], two["hub_name"], two["pc"]["projects"], None, PC)
    assert (two["pc"]["projects"] / "shop" / "mine.txt").read_text(encoding="utf-8") == "the owner's"


def test_a_project_building_elsewhere_is_not_taken(two):
    pm.publish(two["chub"], two["root"], two["hub_name"], CLOUD)
    key = pm.newest(two["chub"], two["hub_name"])["key"]
    c = sync.Claim(two["chub"], key, "r1", CLOUD, hub_name=two["hub_name"], folder="shop")
    c.take()
    with pytest.raises(pm.MoveError, match="being built on PC \\(CLOUD\\)"):
        pm.take(two["chub"], two["hub_name"], two["pc"]["projects"], None, PC)


def test_auto_copy_after_a_run_only_in_a_cloud_session(two, monkeypatch):
    monkeypatch.delenv(pm.MODE_ENV, raising=False)
    monkeypatch.delenv("CLAUDE_CODE_REMOTE", raising=False)
    assert pm.after_run(two["cfg"], two["chub"], two["root"], two["hub_name"]) is None
    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")
    assert pm.after_run(two["cfg"], two["chub"], two["root"], two["hub_name"])["published"]
    # idle: at most every N minutes, and only when something changed
    out = pm.idle_tick(two["cfg"], two["chub"], [two["root"]], now=1000.0)
    assert out and not out[0]["published"]
    assert pm.idle_tick(two["cfg"], two["chub"], [two["root"]], now=1001.0) == []


def test_the_api_and_the_phone_route(two, monkeypatch):
    from roundtable import phone
    from roundtable.ui.server import UIApp

    assert ("POST", "/api/move") in phone.PHONE_ROUTES and ("GET", "/api/move") in phone.PHONE_ROUTES
    pm.publish(two["chub"], two["root"], two["hub_name"], CLOUD)
    two["chub"].store.write_json({f"machines/{CLOUD['id']}.json": {**CLOUD, "seat": CLOUD["id"], "listening": True,
                                                                    "last_seen": "2026-01-01T00:00:00Z"}}, "off")
    be(monkeypatch, PC)
    app = UIApp(str(two["pc"]["hub_yaml"]), str(two["pc"]["harness"]), agent="me",
                projects_dir=str(two["pc"]["projects"]))
    got = app.dispatch("GET", "/api/move", {"name": [two["hub_name"]]}, {})
    assert got["can_move"] and got["folder"] == "shop"
    job = app.dispatch("POST", "/api/move", {}, {"name": two["hub_name"]})["job"]
    import time

    for _ in range(200):
        v = app.jobs.jobs[job["id"]].view()
        if v["status"] != "running":
            break
        time.sleep(0.05)
    assert v["status"] == "done", v
    path = v["result"]["path"]
    moved = app.dispatch("GET", "/api/move/here", {"path": [path]}, {})
    assert moved["moved"]["words"].startswith("Moved here from PC (CLOUD)")
