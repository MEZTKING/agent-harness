"""Only some models for a whole project (owner, 28 November 2026): ``models_allowed`` keeps every job to the chosen
models, a job none of them can do shows a card (never a silent switch), the estimate is priced on them, and the
router, the learned routing and the lab never step outside the list. Made-up projects, scripted models."""

from __future__ import annotations

import json

import pytest

from roundtable import asks as asklib
from roundtable.harness import makers, onlymodels
from roundtable.harness import projectsettings as ps
from roundtable.harness.config import ModelRef, apply_overlay

from .test_harness import RAW, make


def only(tmp_path, models, extra=None, raw=RAW):
    root = tmp_path / "proj"
    root.mkdir(parents=True, exist_ok=True)
    ps.update(root, {"models_allowed": models, **({"models_extra": extra} if extra else {})})
    return make(tmp_path, raw=raw)


def plain_estimate(tmp_path, tasks):
    """The same chat tasks priced by hand on a/coder alone (price 1 a token in and out), as plandoc prices them."""
    from roundtable.harness import plandoc

    orch, *_ = make(tmp_path / "plain")
    cfg = orch.cfg.variant()
    for r in cfg.roles.values():
        r.models = [ModelRef("a", "coder")] if r.kind == "chat" else []
    return plandoc.estimate(cfg, [t for t in tasks if t.status == "pending"])["cost_usd"]


def sent_models(*providers):
    return {f"{p.name}/{c['model']}" for p in providers for c in p.calls}


# -- the setting and the check -------------------------------------------------------------------------------------
def test_the_setting_and_makers_allowed(tmp_path):
    values = {"models_allowed": ["DeepSeek/deepseek-v4-flash"], "models_extra": {"image": "img/pic"}}
    assert makers.allowed(values, "deepseek/deepseek-v4-flash")
    assert not makers.allowed(values, "deepseek/deepseek-v4-pro")
    assert not makers.allowed(values, "img/pic") and makers.allowed(values, "img/pic", role="image")
    assert "models_allowed" in makers.why_not(values, "a/b") and makers.why_not(values, "deepseek/deepseek-v4-flash") == ""
    assert makers.kept(values) and not makers.kept({})
    assert makers.allowed({}, "anything/at-all")
    st = ps.load(tmp_path)
    assert st.values["models_allowed"] == [] and st.values["models_extra"] == {}
    ps.update(tmp_path, {"models_extra": "ui-designer: skip"})  # a job's name may hold a hyphen
    assert ps.load(tmp_path).values["models_extra"] == {"ui-designer": "skip"}


def test_one_model_does_every_job_and_the_pictures_ask_first(tmp_path, monkeypatch):
    monkeypatch.setenv("ROUNDTABLE_HOME", str(tmp_path / "home"))
    orch, a, b, img, events = only(tmp_path, ["a/coder"])
    assert {r: [str(m) for m in s.models] for r, s in orch.cfg.roles.items()} == {
        "orchestrator": ["a/coder"], "coder": ["a/coder"], "reviewer": ["a/coder"], "designer": []}
    orch.start("build a bakery site")
    assert orch.run() == "blocked" and orch.project.meta().get("pause") == "only_models"
    est = orch._estimate(orch.project.tasks())
    assert {r["model"] for r in est["by_role"].values()} == {"a/coder"}  # priced on the chosen model
    from roundtable.harness import plandoc

    pending = [t for t in orch.project.tasks() if t.status == "pending"]
    assert plandoc.estimate(orch.cfg, pending)["cost_usd"] == pytest.approx(plain_estimate(tmp_path, pending))
    assert img.prompts == []
    cards = [x for x in asklib.open_asks(orch) if x["kind"] == "only_models"]
    assert len(cards) == 1
    card = cards[0]
    assert "can't make pictures" in card["question"]
    assert [o["label"] for o in card["options"]] == ["Let pictures use img/pic", "Skip pictures"]
    # every request so far went to the one model, and none to anything else
    assert sent_models(a, b) == {"a/coder"}
    got = asklib.answer_ask(orch, card["id"], ["allow"])
    assert got["then"] == "run" and "img/pic" in got["reply"]
    assert ps.load(orch.project.root).values["models_extra"] == {"designer": "img/pic"}
    assert [str(m) for m in orch.cfg.roles["designer"].models] == ["img/pic"]
    assert [str(m) for m in orch.cfg.roles["coder"].models] == ["a/coder"]  # the exception is for pictures only
    assert orch.run() == "done"
    assert len(img.prompts) == 1
    assert sent_models(a, b) == {"a/coder"} and b.calls == []
    assert not [x for x in asklib.open_asks(orch) if x["kind"] == "only_models"]


def test_skip_pictures_leaves_them_out(tmp_path, monkeypatch):
    monkeypatch.setenv("ROUNDTABLE_HOME", str(tmp_path / "home"))
    orch, a, b, img, _ = only(tmp_path, ["a/coder"])
    orch.start("build a bakery site")
    assert orch.run() == "blocked"
    card = next(x for x in asklib.open_asks(orch) if x["kind"] == "only_models")
    asklib.answer_ask(orch, card["id"], ["skip"])
    t2 = next(t for t in orch.project.tasks() if t.id == "T2")
    assert t2.status == "done" and t2.summary.startswith("Left out")
    assert orch.run() == "done"
    assert not (orch.project.root / "assets/logo.png").exists()
    assert sent_models(a, b) == {"a/coder"}


def test_a_role_without_a_chosen_model_takes_the_chosen_ones_in_order(tmp_path):
    orch, *_ = only(tmp_path, ["b/coder2", "a/reviewer"])
    roles = {r: [str(m) for m in s.models] for r, s in orch.cfg.roles.items()}
    assert roles["coder"] == ["b/coder2"]  # its own list holds one of them: only that
    assert roles["reviewer"] == ["a/reviewer"]
    assert roles["orchestrator"] == ["b/coder2", "a/reviewer"]  # none of its own: the chosen ones, in order
    assert roles["designer"] == []  # neither can make pictures
    # a service the list names but this computer doesn't have is never used
    assert onlymodels.listed(orch.cfg, {"models_allowed": ["zz/none", "a/coder"]}) == [ModelRef("a", "coder")]


def test_the_router_and_the_learned_routing_never_leave_the_list(tmp_path):
    raw = json.loads(json.dumps(RAW))
    orch, *_ = only(tmp_path, ["a/coder"], raw=raw)
    cand = orch._router_candidates("coder", [ModelRef("a", "coder"), ModelRef("b", "coder2")],
                                   {"pool": {"coder": ["b/coder2", "a/planner"]}})
    assert cand == [ModelRef("a", "coder")]
    assert orch._router_restricted()
    # what the lab learned (start on another model) is laid over the config, and the project still keeps to its list
    apply_overlay(orch.base_cfg, {"roles": {"coder": {"model": "b/coder2", "fallback": ["a/planner"]}}})
    onlymodels.resettle(orch)
    assert [str(m) for m in orch.cfg.roles["coder"].models] == ["a/coder"]


def test_the_lab_never_replays_a_project_on_a_model_off_its_list(tmp_path):
    from roundtable.harness.config import parse_config
    from roundtable.improve import evaluate

    root = tmp_path / "p"
    (root / ".harness").mkdir(parents=True)
    (root / ".harness/project.json").write_text("{}", encoding="utf-8")
    ps.update(root, {"models_allowed": ["a/coder"]})
    same = parse_config(json.loads(json.dumps({**RAW, "roles": {**RAW["roles"], "coder": {"model": "a/coder"},
                                                                 "reviewer": {"model": "a/coder"}}})))
    other = parse_config(json.loads(json.dumps(RAW)))  # coder falls back to b/coder2, reviewer is a/reviewer
    assert not evaluate._kept_out(root, "coder", (same,))
    assert evaluate._kept_out(root, "coder", (other,))


def test_the_chat_and_translation_answer_with_the_chosen_model(tmp_path, monkeypatch):
    from roundtable import chat, translate

    from .chatworld import World

    w = World(tmp_path, monkeypatch)
    assert str(chat.model_for(w.cfg, w.root)) == "deepseek/deepseek-v4-flash"
    ps.update(w.root, {"models_allowed": ["a/coder"]})
    assert str(chat.model_for(w.cfg, w.root)) == "a/coder"
    assert str(chat.model_for(w.cfg, None)) == "deepseek/deepseek-v4-flash"  # Hall: unchanged
    assert str(translate.model_for(w.cfg, w.root)) == "a/coder"
    n = len(w.model.sent)
    line = chat.reply(w.app, w.chat, "how is it going?")
    assert line.get("model") == "a/coder" and len(w.model.sent) == n  # the chat's usual model wasn't asked


def test_models_command_lists_and_sets_through_a_card(tmp_path, monkeypatch):
    from roundtable import chat
    from roundtable.harness import slash

    from .chatworld import World

    w = World(tmp_path, monkeypatch)
    r = slash.run(w.app, str(w.root), "/models")
    assert r["reply"].startswith("Any model may work on it.")
    need = slash.run(w.app, str(w.root), "/models only a/coder")
    assert "confirm" in need and "only a/coder" in need["confirm"]
    assert ps.load(w.root).values["models_allowed"] == []  # nothing changed without the yes
    with pytest.raises(slash.SlashError):
        slash.run(w.app, str(w.root), "/models only nowhere/model", confirmed=True)
    slash.run(w.app, str(w.root), "/models only a/coder", confirmed=True)
    assert ps.load(w.root).values["models_allowed"] == ["a/coder"]
    assert "Only a/coder works on it." in slash.run(w.app, str(w.root), "/models")["reply"]
    slash.run(w.app, str(w.root), "/models any", confirmed=True)
    assert ps.load(w.root).values["models_allowed"] == []
    # the chat: a model's Action line becomes a card the owner taps; it never sets it by itself
    w.model.answers = ["You can keep it to one model.\nAction: /models only a/coder"]
    card = chat.reply(w.app, w.chat, "use only one model")["card"]
    assert card["state"] == "open" and card["title"] == "Use only a/coder for this whole project"
    assert card["command"] == "/models only a/coder" and card["line"] == "Costs nothing by itself."
    assert ps.load(w.root).values["models_allowed"] == []
    w.tap(card["id"])
    assert ps.load(w.root).values["models_allowed"] == ["a/coder"]
    w.model.answers = ["Here.\nAction: /models only nowhere/model"]
    assert "card" not in chat.reply(w.app, w.chat, "x")  # a service this computer doesn't have: no card


def test_the_picker_view_lists_known_models_with_prices(tmp_path):
    orch, *_ = only(tmp_path, ["a/coder"])
    v = onlymodels.view(orch.base_cfg, orch.project.root)
    assert v["chosen"] == ["a/coder"] and v["words"] == "Only a/coder works on it."
    by = {c["ref"]: c for c in v["choices"]}
    assert by["a/coder"]["input_per_m"] == 1 and by["a/coder"]["kind"] == "chat"
    assert by["img/pic"]["kind"] == "image"
    onlymodels.preset(orch.project.root, None)
    assert ps.load(orch.project.root).values["models_allowed"] == []
    with pytest.raises(ValueError):
        onlymodels.preset(orch.project.root, "no-slash")


def test_a_bare_project_is_untouched(tmp_path):
    orch, *_ = make(tmp_path)
    assert {r: [str(m) for m in s.models] for r, s in orch.cfg.roles.items()} == {
        "orchestrator": ["a/planner"], "coder": ["a/coder", "b/coder2"], "reviewer": ["a/reviewer"],
        "designer": ["img/pic"]}
    assert onlymodels.needs(orch) == [] and onlymodels.ask(orch) == []


def test_the_new_project_wizard_can_keep_it_to_one_model(tmp_path):
    w = asklib.wizard_project({"idea": {"other": "a shop"}, "models": {"chosen": ["a/coder"]}}, tmp_path / "projects")
    orch, *_ = make(tmp_path)
    orch.start("a shop")
    asklib.apply_wizard_kind(orch, w)
    assert ps.load(orch.project.root).values["models_allowed"] == ["a/coder"]
    assert [str(m) for m in orch.cfg.roles["orchestrator"].models] == ["a/coder"]
    ask = asklib.models_ask(orch.base_cfg)
    assert ask["options"][0]["id"] == "any" and any(o["id"] == "a/coder" for o in ask["options"])
