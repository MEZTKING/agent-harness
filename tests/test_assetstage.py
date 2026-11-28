"""The asset stage (harness/assetstage.py): found before the plan, the saving, the builders told, the store files
kept on the PC, and the release check. Made-up project, made-up sources, no network."""

from __future__ import annotations

import json

from roundtable import chatstore
from roundtable.assets import ledger
from roundtable.harness import assetstage
from roundtable.harness.assetstage import AssetStage

from .test_harness import RAW
from .assetfakes import AssetBrain, FreeShelf, StoreShelf, godot_project


def test_the_planner_gets_the_options_and_the_plan_shows_the_saving(tmp_path, monkeypatch):
    orch, brain, (shelf,), events = godot_project(tmp_path, monkeypatch)
    assert orch.run() == "awaiting_approval"
    prompt = brain.plan_prompts[0]
    assert "# Ready-made options" in prompt and "Forest Tiles" in prompt and "<untrusted-content" in prompt
    assert any("forest" in w for w in shelf.asked)  # the goal's own words went into the search
    offers = assetstage.read_offers(orch.project.root)
    a1 = next(o for o in offers if o["id"] == "A1")
    assert a1["state"] == "suggested" and a1["replaces"] == ["T2", "T3"] and a1["saving"]["usd"] >= 0
    doc = orch.project.plan_doc()
    idea = next(i for i in doc["ideas"] if i.get("asset") == "A1")
    assert idea["text"].startswith("Use the ready-made “Forest Tiles” (free from Made-up Shelf)")
    assert "it replaces 2 tasks" in idea["text"]
    assert doc["ready_made"][0]["option"] == "A1"
    assert shelf.fetched == []  # nothing fetched before the owner taps Use it


def test_the_card_is_in_the_project_chat_and_reaches_the_hub(tmp_path, monkeypatch):
    orch, *_ = godot_project(tmp_path, monkeypatch)
    orch.run()
    a1 = assetstage.offer(orch.project.root, "A1")
    chat = assetstage.chat_of(orch.project.root, orch.cfg, None)
    from roundtable import chat as chatmod

    lines = chatstore.lines_of(chatmod.home_of(None), None, chat)
    card_line = next(x for x in lines if (x.get("card") or {}).get("id") == a1["card"])
    card = card_line["card"]
    assert card_line["who"] == "app" and card["id"].startswith("asset-")
    assert [b["id"] for b in card["buttons"]] == ["use", "not_this"]
    assert card["asset"]["offer"] == "A1" and card["asset"]["free"] is True
    assert "No credit needed" in card["line"] or "credit" in card["line"].lower()
    assert chatstore._for_hub(card_line)  # unlike the app's own notices, every device sees it


def test_use_it_fetches_records_and_drops_the_replaced_task(tmp_path, monkeypatch):
    orch, brain, (shelf,), events = godot_project(tmp_path, monkeypatch)
    orch.run()
    got = orch.asset_answer("A1", "use")
    assert got["ok"] and got["state"] == "used" and "Added: Forest Tiles" in got["reply"]
    assert "It replaces T2 and T3." in got["reply"]
    root = orch.project.root
    assert shelf.fetched == ["forest-tiles"]
    e = ledger.get(root, "madeup/forest-tiles")
    assert e is not None and e.licence == "cc0"
    tasks = {t.id: t for t in orch.project.tasks()}
    assert tasks["T2"].status == tasks["T3"].status == "done"
    assert "replaced by the ready-made Forest Tiles" in tasks["T2"].parked
    fit = next(t for t in tasks.values() if "ready-made" in t.tags)
    assert fit.depends_on == ["T1"] and fit.status == "pending"
    assert "assets/third_party/madeup/forest-tiles" in fit.description
    doc = orch.project.plan_doc()
    assert next(i for i in doc["ideas"] if i.get("asset") == "A1")["state"] == "accepted"
    assert (root / "assets" / "third_party" / "README.md").is_file()
    assert orch.asset_answer("A1", "use")["reply"] == "That's already settled."


def test_the_builders_are_told_and_the_release_check_passes(tmp_path, monkeypatch):
    orch, brain, *_ = godot_project(tmp_path, monkeypatch)
    orch.run()
    orch.asset_answer("A1", "use")
    orch.approve()
    orch.run()  # the made-up Godot project can't pass its own "opens in Godot" check here; the assets' check runs
    brief = brain.worker_prompts["T1"]
    assert "# Ready-made assets in this project" in brief and "Forest Tiles" in brief
    rep = assetstage.check_report(orch.project.root)
    assert rep["ok"] and rep["headline"] == "All 1 borrowed asset is recorded and allowed"


def test_not_this_one_turns_the_idea_down(tmp_path, monkeypatch):
    orch, *_ = godot_project(tmp_path, monkeypatch)
    orch.run()
    assert orch.asset_answer("A1", "not_this")["state"] == "not_this"
    assert next(i for i in orch.project.plan_doc()["ideas"] if i.get("asset") == "A1")["state"] == "rejected"
    assert all(t.status == "pending" for t in orch.project.tasks())


def test_cc0_without_asking_fetches_only_with_the_setting_on(tmp_path, monkeypatch):
    raw = json.loads(json.dumps(RAW))
    raw["assets"] = {"add_cc0_without_asking": True}
    orch, brain, (shelf,), _ = godot_project(tmp_path, monkeypatch, raw=raw)
    orch.run()
    assert "forest-tiles" in shelf.fetched
    assert assetstage.offer(orch.project.root, "A1")["state"] == "used"


def test_a_release_is_stopped_by_a_failing_check_with_a_plain_sentence(tmp_path, monkeypatch):
    orch, *_ = godot_project(tmp_path, monkeypatch)
    orch.run()
    orch.asset_answer("A1", "use")
    stray = orch.project.root / "assets" / "third_party" / "madeup" / "stray.png"
    stray.write_bytes(b"nobody recorded this")
    orch.approve()
    assert orch.run() == "blocked"
    rep = assetstage.check_report(orch.project.root)
    assert not rep["ok"] and "isn't recorded" in rep["problems"][0]["text"]
    assert "Tap Fix" in rep["problems"][0]["text"]  # it says what to do next


def test_a_paid_store_option_has_open_and_already_have_it_and_is_never_fetched(tmp_path, monkeypatch):
    store = StoreShelf()
    orch, *_ = godot_project(tmp_path, monkeypatch, sources=[store], brain=AssetBrain(option="A1"))
    orch.run()
    o = assetstage.offer(orch.project.root, "A1")
    card = assetstage.card_of(o, "asset-x")
    assert [b["id"] for b in card["buttons"]] == ["open", "have_it", "not_this"]
    assert card["asset"]["link"] == "https://www.fab.com/listings/made-up"
    assert orch.asset_answer("A1", "use")["ok"] is False  # an agent never fetches a store asset
    from roundtable.assets import onpc

    monkeypatch.setattr(onpc, "_on_pc", lambda env=None: False)  # away from the PC (the phone, a cloud session)
    got = orch.asset_answer("A1", "have_it")
    assert got["state"] == "waiting_pc" and "your PC" in got["reply"]


def test_the_pc_side_adds_it_after_already_have_it(tmp_path, monkeypatch):
    store = StoreShelf()
    orch, *_ = godot_project(tmp_path, monkeypatch, sources=[store])
    orch.run()
    root = orch.project.root

    class OnPc:
        @staticmethod
        def after_have_it(r, cand, need):
            folder = root / "assets" / "third_party" / cand.source / cand.id
            folder.mkdir(parents=True)
            (folder / "kit.uasset").write_bytes(b"made-up")
            ent = ledger.Entry(id=cand.key, name=cand.title, source=cand.source, licence="fab-standard",
                               got_by="owner on Fab", folder=f"assets/third_party/{cand.source}/{cand.id}",
                               public_repo_ok=False, model_input_ok=False)
            ledger.add(r, ent)
            return {"state": "added", "text": "Added: Big Forest Kit, 1 file.", "entry": ent.id}

    monkeypatch.setattr(assetstage, "_onpc", lambda: OnPc)
    got = orch.asset_answer("A1", "have_it")
    assert got["state"] == "added" and "T2" in got["reply"]
    fit = next(t for t in orch.project.tasks() if "ready-made" in t.tags)
    assert assetstage.PC_TAG in fit.tags and "never sent to a model" in fit.description
    # where the store files aren't (the cloud, a phone), that task waits for the PC
    monkeypatch.setattr(AssetStage, "_asset_files_here", lambda self, folders: False)
    assert fit not in orch._assets_ready([fit])
    monkeypatch.setattr(AssetStage, "_asset_files_here", lambda self, folders: True)
    assert orch._assets_ready([fit]) == [fit]


def test_no_hint_or_nothing_found_adds_nothing_to_the_plan(tmp_path, monkeypatch):
    orch, brain, *_ = godot_project(tmp_path, monkeypatch, sources=[FreeShelf(items=[])])
    orch.run()
    assert "# Ready-made options" not in brain.plan_prompts[0]
    assert "ready_made" not in (orch.project.plan_doc() or {})


def test_suggest_off_searches_nothing(tmp_path, monkeypatch):
    raw = json.loads(json.dumps(RAW))
    raw["assets"] = {"suggest": False}
    orch, brain, (shelf,), _ = godot_project(tmp_path, monkeypatch, raw=raw)
    orch.run()
    assert shelf.asked == [] and "# Ready-made options" not in brain.plan_prompts[0]


def test_links_open_only_on_a_sources_own_site():
    assert assetstage.allowed_link("https://www.fab.com/listings/x")
    assert assetstage.allowed_link("https://someone.itch.io/pack")
    assert not assetstage.allowed_link("http://www.fab.com/listings/x")
    assert not assetstage.allowed_link("https://fab.com.evil.example/x")
    assert not assetstage.allowed_link("javascript:alert(1)")


def test_goal_words_and_needs_follow_the_kind():
    from roundtable.kinds import model as kindlib

    k = kindlib.load_all().kinds["godot-game"]
    assert assetstage.hint_of(k)["needs"]
    assert assetstage.goal_words("a Godot platformer in a dark forest", ["Godot", "game"]) == ["platformer", "dark",
                                                                                             "forest"]
