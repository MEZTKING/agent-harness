"""A ready-made asset's card in the project's chat (chat.py ``_tap_asset``): Use it, Not this one, Already have it,
Open; the chat's trust rule (only the machine that wrote it acts; the offer is read again there) and the phone's
request through the hub (remote.py ``asset``). Made-up project and sources, no network."""

from __future__ import annotations

import threading

import pytest

from roundtable import chat as chatmod
from roundtable import chatstore, remote
from roundtable.assets import ledger
from roundtable.harness import assetstage

from .assetfakes import StoreShelf, godot_project


@pytest.fixture
def world(tmp_path, monkeypatch):
    return make_world(tmp_path, monkeypatch)


def make_world(tmp_path, monkeypatch, sources=None):
    from roundtable.ui.server import UIApp

    home = tmp_path / "home"
    monkeypatch.setenv("ROUNDTABLE_HOME", str(home))
    orch, brain, srcs, _ = godot_project(tmp_path, monkeypatch, sources=sources)
    orch.cfg.lab_dir = tmp_path / "lab"
    orch._register_with_lab()
    assert orch.run() == "awaiting_approval"
    app = UIApp(str(tmp_path / "no-hub.yaml"), "missing.yaml")
    app.cfg = lambda: orch.cfg
    app.need_cfg = lambda: orch.cfg
    app.home = home
    app.agent = "me"
    chat = chatmod.chat_for_path(app, str(orch.project.root))
    return {"app": app, "orch": orch, "chat": chat, "home": home, "srcs": srcs, "root": orch.project.root}


def card_line(w, offer="A1"):
    cid = assetstage.offer(w["root"], offer)["card"]
    lines = chatstore.lines_of(w["home"], None, w["chat"])
    return next(x for x in lines if (x.get("card") or {}).get("id") == cid)


def tap(w, card, button, confirmed=False, route="/api/chats/tap/pc"):
    return w["app"].dispatch("POST", route, {}, {"chat": w["chat"], "card": card, "button": button,
                                                 "confirmed": confirmed})["line"]


def test_the_card_is_in_the_projects_chat(world):
    line = card_line(world)
    assert line["card"]["title"] == "Forest Tiles" and line["card"]["state"] == "open"
    read = world["app"].dispatch("GET", "/api/chats/read", {"chat": [world["chat"]]}, {})
    shown = [x for x in read["lines"] if (x.get("card") or {}).get("id") == line["card"]["id"]]
    assert shown and shown[0]["card"]["asset"]["offer"] == "A1"
    assert any("ready-made option" in x["text"] for x in read["lines"] if x["who"] == "app")


def test_use_it_fetches_in_the_background_and_the_card_says_what_was_added(world, monkeypatch):
    done = threading.Event()
    monkeypatch.setattr(chatmod, "ASSET_WAIT", done)
    cid = card_line(world)["card"]["id"]
    got = tap(world, cid, "use")
    assert got["card"]["state"] == "running"
    assert done.wait(20)
    line = card_line(world)
    assert line["card"]["state"] == "done"
    words = [x["text"] for x in chatstore.lines_of(world["home"], None, world["chat"]) if x.get("_state_of") == cid]
    assert any(w.startswith("Added: Forest Tiles") for w in words)
    assert ledger.get(world["root"], "madeup/forest-tiles") is not None


def test_not_this_one_cancels_the_card(world):
    cid = card_line(world)["card"]["id"]
    assert tap(world, cid, "not_this")["card"]["state"] == "cancelled"
    assert assetstage.offer(world["root"], "A1")["state"] == "not_this"
    assert world["srcs"][0].fetched == []


def test_open_does_nothing_on_the_pc(world):
    cid = card_line(world)["card"]["id"]
    assert tap(world, cid, "open")["card"]["state"] == "open"
    assert assetstage.offer(world["root"], "A1")["state"] == "suggested"


def test_a_card_written_on_another_device_is_never_acted_on(world, monkeypatch):
    cid = card_line(world)["card"]["id"]
    monkeypatch.setattr(chatstore, "me", lambda: {"id": "pc-other", "name": "PC (OTHER)"})
    with pytest.raises(Exception) as e:
        tap(world, cid, "use")
    assert "another computer" in str(e.value)
    assert world["srcs"][0].fetched == []


def test_the_card_words_are_never_trusted_the_offer_is_read_again(world, monkeypatch):
    """Even a card changed in the hub can't fetch something else: the offer comes from the project's own file."""
    done = threading.Event()
    monkeypatch.setattr(chatmod, "ASSET_WAIT", done)
    line = card_line(world)
    fake = {**line["card"], "title": "Something else", "asset": {**line["card"]["asset"], "offer": "A99"}}
    chatstore.update(world["home"], None, world["chat"], line, card={**fake, "state": "open"})
    tap(world, line["card"]["id"], "use")
    assert done.wait(20)
    assert world["srcs"][0].fetched == ["forest-tiles"]


def test_the_phone_route_takes_the_asset_buttons(world):
    from roundtable import phone

    body = phone.PHONE_NARROW[("POST", "/api/chats/tap")]({"chat": "x", "card": "asset-1", "button": "use"})
    assert body["button"] == "use"


def test_a_tap_from_the_phone_through_the_hub_is_done_on_the_pc(world):
    cid = card_line(world)["card"]["id"]
    reply = remote.execute(world["orch"].cfg, world["root"], {"action": "asset", "card": cid, "button": "use"})
    assert reply.startswith("Added: Forest Tiles")
    assert "isn't in this project" in remote.execute(world["orch"].cfg, world["root"],
                                                     {"action": "asset", "card": "asset-nope", "button": "use"})


def test_already_have_it_on_a_store_card_queues_for_the_pc(tmp_path, monkeypatch):
    w = make_world(tmp_path, monkeypatch, sources=[StoreShelf()])
    line = card_line(w)
    assert [b["id"] for b in line["card"]["buttons"]] == ["open", "have_it", "not_this"]
    from roundtable.assets import onpc

    monkeypatch.setattr(onpc, "_on_pc", lambda env=None: False)  # the PC side runs on the PC only
    got = tap(w, line["card"]["id"], "have_it")
    assert got["card"]["state"] == "queued" and got["card"]["queued_for"] == "your PC"
    assert assetstage.offer(w["root"], "A1")["state"] == "waiting_pc"
