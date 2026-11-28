"""1.6.1 example pictures on choice cards and the look card (harness/examplepics.py): visual choices only, priced
first, counted, made once, shown as data: addresses. The scripted image provider; made-up projects."""

import json

from roundtable import asks as asklib
from roundtable.harness import examplepics
from roundtable.ui.server import UIApp

from .test_harness import RAW, make
from .test_look import direction
from .test_plan import PlanBrain


def planned(tmp_path, switch=None, look=False):
    raw = json.loads(json.dumps(RAW))
    raw["pricing"]["img/pic"] = {"input": 0, "output": 0, "per_image": 0.02}
    orch, a, b, img, events = make(tmp_path, raw=raw, brain=PlanBrain())
    orch.cfg.lab_dir = tmp_path / "lab"
    orch.start("a cosy farm game", require_approval=True)
    if switch is not None:
        meta = orch.project.meta()
        meta["example_pictures"] = switch
        orch.project.save_meta(meta)
    assert orch.run() == "awaiting_approval"
    if look:
        doc = orch.project.plan_doc()
        doc["look"] = {"directions": [direction(0, id="A", name="Sunset Stitch"),
                                      direction(1, id="B", name="Willow Paper Meadow")],
                       "chosen": None, "pictures": {"A": ["A.png"]}}
        orch.project.save_plan_doc(doc)
    return orch, img


def test_the_rule_tells_visual_choices_apart():
    assert examplepics.visual("Should the game be a flat 2D picture seen from above, or a 3D world?", ["2D", "3D"])
    assert examplepics.visual("How big should the world be?", ["Small", "Large"])
    assert examplepics.visual("Which logo style?", ["Pixel art", "Watercolour"])
    assert not examplepics.visual("How should saving work?", ["Autosave", "Save slots"])
    assert not examplepics.visual("Add a big menu?", ["Yes", "No"])
    assert not examplepics.visual("What is the bakery called?", [])


def test_off_a_card_offers_them_with_the_price_and_makes_them_once(tmp_path):
    orch, img = planned(tmp_path)
    assert img.prompts == []  # nothing made by itself while the switch is off
    card = next(a for a in asklib.open_asks(orch) if a["id"] == "choose:C1")
    assert card["pictures"] is True and all(o.get("picture", "").startswith("ex-") for o in card["options"])
    assert card["examples_offer"]["count"] == 2 and card["examples_offer"]["usd"] == 0.04
    assert card["examples_offer"]["words"] == "Show example pictures (about $0.04)"
    assert not [a for a in asklib.open_asks(orch) if a["id"] == "answer:Q1" and a.get("examples_offer")]  # text only
    app = UIApp(str(tmp_path / "no-hub.yaml"), "missing.yaml")
    app.cfg = lambda: orch.cfg
    app.need_cfg = lambda: orch.cfg
    ask = app.dispatch("POST", "/api/plan/examples", {}, {"path": str(orch.project.root), "ask": "choose:C1"})
    assert ask["confirm"] and "$0.04" in ask["question"] and img.prompts == []  # priced first
    spent = orch.project.meta()["spent_usd"]
    r = app.dispatch("POST", "/api/plan/examples", {}, {"path": str(orch.project.root), "ask": "choose:C1", "confirmed": True})
    assert r["made"] == 2 and len(img.prompts) == 2
    assert "Pixel art" in img.prompts[0] and "No words" in img.prompts[0]  # built from the option's own words
    assert orch.project.meta()["spent_usd"] >= spent + 0.04 - 1e-9  # counted in the project's spend
    again = app.dispatch("POST", "/api/plan/examples", {}, {"path": str(orch.project.root), "ask": "choose:C1", "confirmed": True})
    assert again["made"] == 0 and len(img.prompts) == 2  # made once
    pics = app.dispatch("GET", "/api/plan/looks", {"path": [str(orch.project.root)]}, {})["pictures"]
    key = card["options"][0]["picture"]
    assert pics[key]["desktop"].startswith("data:image/png;base64,")
    card = next(a for a in asklib.open_asks(orch) if a["id"] == "choose:C1")
    assert "examples_offer" not in card


def test_on_they_are_made_after_the_plan(tmp_path):
    orch, img = planned(tmp_path, switch=True)
    assert len(img.prompts) == 2 and examplepics.missing(orch) == []


def test_a_look_without_its_picture_gets_show_me_the_looks(tmp_path):
    orch, img = planned(tmp_path, look=True)
    card = next(a for a in asklib.open_asks(orch) if a["id"] == "look")
    assert [o["picture"] for o in card["options"]] == ["A", "B"]
    assert card["examples_offer"]["count"] == 1 and card["examples_offer"]["words"].startswith("Show me the looks")
    examplepics.make(orch, examplepics.missing(orch, ask="look"))
    assert "Willow Paper Meadow" in img.prompts[-1] and "main screen" in img.prompts[-1]
    pics = examplepics.pictures(orch)
    assert pics["B"].startswith("data:image/png")  # the card's option B finds it by its look id
