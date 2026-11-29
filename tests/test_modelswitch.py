"""1.7.7: DeepSeek is switched off by default and one tap turns it on again (harness/modelswitch.py).

Every chooser honours the switch: the agent loop, a job's fallbacks, the key-route fallback, "only one model",
the chat, translation, recall, the health check, the shared settings and the Models page."""

import json
from datetime import date

import pytest
import yaml

from roundtable import keyhealth, routing, sync
from roundtable.harness import modelswitch
from roundtable.harness.agent import Budget, run_agent
from roundtable.harness.config import ModelRef, load_config, parse_config
from roundtable.harness.orchestrator import Orchestrator
from roundtable.harness.tools import Toolbox
from roundtable.providers.scripted import ScriptedProvider, reply

from .test_harness import Brain

KEYS = ("TEST_DS_KEY", "TEST_OF_KEY", "TEST_AN_KEY")
RAW = {
    "providers": {"deepseek": {"type": "openai_compat", "api_key_env": "TEST_DS_KEY"},
                  "openference": {"type": "openai_compat", "api_key_env": "TEST_OF_KEY"},
                  "anthropic": {"type": "anthropic", "api_key_env": "TEST_AN_KEY"}},
    "roles": {
        "orchestrator": {"model": "openference/DeepSeek-V4.1-Flash-1017", "fallback": ["anthropic/claude-opus-5-5"]},
        "coder": {"model": "deepseek/deepseek-v4-flash", "fallback": ["openference/GLM-5.3"]},
        "reviewer": {"model": "openference/GPT-6 Luna"},
    },
    "limits": {"max_cost_usd": 5},
}


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    for k in KEYS:
        monkeypatch.setenv(k, "made-up")


def make(raw=RAW, path=None):
    cfg = parse_config(json.loads(json.dumps(raw)), path)
    seen = []
    brain = Brain(plan=[{"id": "T1", "title": "hello", "role": "coder", "description": "make hello.py",
                         "acceptance": "it exists", "depends_on": []}])

    def provider(name):
        def call(model, system, messages, tools):
            seen.append(f"{name}/{model}")
            return brain(model, system, messages, tools)
        return ScriptedProvider(name, call)

    for name in raw["providers"]:
        cfg.register(name, provider(name))
    return cfg, seen


def test_every_deepseek_v4_route_is_off_by_default_and_nothing_else():
    for ref in ("deepseek/deepseek-v4-flash", "deepseek/deepseek-v4-pro", "deepseek/deepseek-flash",
                "openference/DeepSeek-V4.1-Flash-1017", "openference/DeepSeek-V4.1-Flash-1017-Uncensored",
                "openference/DeepSeek-V4-Pro", "openrouter/deepseek/deepseek-v4-flash", "or/v4-pro-max"):
        assert modelswitch.default_off(ref), ref
    for ref in ("openference/GLM-5.3", "anthropic/claude-opus-5-5", "openference/GPT-6 Luna",
                "openrouter/google/gemini-3-flash"):
        assert not modelswitch.default_off(ref), ref


def test_test_models_are_never_switched_off():
    cfg = parse_config({"providers": {"deepseek": {"type": "scripted"}},
                        "roles": {"orchestrator": {"model": "deepseek/deepseek-v4-flash"}}})
    assert not modelswitch.is_off("deepseek/deepseek-v4-flash", cfg)


def test_one_tap_turns_it_on_again_and_off_again(tmp_path):
    path = tmp_path / "harness.yaml"
    path.write_text(yaml.safe_dump(RAW), encoding="utf-8")
    assert modelswitch.is_off("deepseek/deepseek-v4-flash", load_config(str(path)))
    routing.set_switch(path, "deepseek/deepseek-v4-flash", True)
    cfg = load_config(str(path))
    assert not modelswitch.is_off("deepseek/deepseek-v4-flash", cfg)
    assert modelswitch.is_off("openference/DeepSeek-V4.1-Flash-1017", cfg)  # per model: the others stay off
    routing.set_switch(path, "openference/GLM-5.3", False)  # any model can be switched off
    assert modelswitch.is_off("openference/GLM-5.3", load_config(str(path)))
    routing.set_switch(path, "deepseek/deepseek-v4-flash", False)
    sw = yaml.safe_load((tmp_path / "custom.yaml").read_text(encoding="utf-8"))["models_switch"]
    assert sw == {"on": [], "off": ["openference/glm-5.3"]}
    assert modelswitch.is_off("deepseek/deepseek-v4-flash", load_config(str(path)))


def test_the_agent_loop_never_calls_a_switched_off_model():
    cfg, seen = make()
    events = []
    cfg.register("openference", ScriptedProvider("openference", lambda m, s, msgs, t: (seen.append(m), reply("hi"))[1]))
    res = run_agent(cfg, ModelRef.parse("deepseek/deepseek-v4-flash"), "sys", "hello", Toolbox(), Budget(1.0),
                    role="coder", on_event=lambda k, d: events.append((k, d)))
    assert res.text == "hi" and seen == ["GLM-5.3"]  # the job's next model that is on
    assert ("model_switched_off", {"model": "deepseek/deepseek-v4-flash", "instead": "openference/GLM-5.3",
                                   "role": "coder"}) in events


def test_a_whole_run_skips_deepseek_on_every_route(tmp_path):
    cfg, seen = make()
    orch = Orchestrator(cfg, tmp_path / "proj")
    orch.start("make hello", require_approval=True)
    assert orch.run() == "awaiting_approval"
    orch.approve()
    orch.run()
    assert seen and not any("deepseek" in s.lower() for s in seen), seen
    assert "anthropic/claude-opus-5-5" in seen and "openference/GLM-5.3" in seen


def test_with_nothing_on_a_job_takes_the_best_on_model_for_it():
    raw = json.loads(json.dumps(RAW))
    raw["roles"]["chat"] = {"model": "deepseek/deepseek-v4-flash"}
    raw["roles"]["coder"] = {"model": "deepseek/deepseek-v4-pro"}
    cfg, _ = make(raw)
    assert str(modelswitch.instead(cfg, ModelRef.parse("deepseek/deepseek-v4-flash"), "chat")) == "openference/GLM-5.3"
    assert str(modelswitch.instead(cfg, ModelRef.parse("deepseek/deepseek-v4-pro"), "coder")) == "anthropic/claude-opus-5-5"


def test_nothing_on_at_all_says_what_to_do():
    raw = {"providers": {"deepseek": {"type": "openai_compat", "api_key_env": "TEST_DS_KEY"}},
           "roles": {"orchestrator": {"model": "deepseek/deepseek-v4-flash"}}}
    cfg, _ = make(raw)
    with pytest.raises(modelswitch.SwitchedOff, match="Turn a model on in Models"):
        modelswitch.instead(cfg, ModelRef.parse("deepseek/deepseek-v4-flash"), "orchestrator")


def test_the_same_model_through_another_service_is_never_an_openference_deepseek():
    raw = json.loads(json.dumps(RAW))
    raw["roles"]["coder"]["fallback"] = ["openference/deepseek-v4-flash"]
    cfg, _ = make(raw)
    assert keyhealth.identity("openference/deepseek-v4-flash") == keyhealth.identity("deepseek/deepseek-v4-flash")
    assert keyhealth.same_model(cfg, ModelRef.parse("deepseek/deepseek-v4-flash")) == []
    assert keyhealth.same_model(cfg, ModelRef.parse("openference/deepseek-v4-flash")) == []


def test_key_routes_leave_out_switched_off_models(tmp_path):
    cfg, _ = make()
    orch = Orchestrator(cfg, tmp_path / "proj")
    got = orch._key_routes([ModelRef.parse("deepseek/deepseek-v4-flash"), ModelRef.parse("openference/GLM-5.3")], "coder")
    assert [str(m) for m in got] == ["openference/GLM-5.3"]


def test_only_one_model_never_offers_a_switched_off_one():
    from roundtable.asks import models_ask
    from roundtable.harness import onlymodels

    cfg, _ = make()
    ask = models_ask(cfg)
    assert ask and not any("deepseek" in o["id"].lower() for o in ask["options"])
    view = {c["ref"]: c for c in onlymodels.view(cfg)["choices"]}
    assert view["deepseek/deepseek-v4-flash"]["off"] and not view["openference/GLM-5.3"]["off"]  # still listed


def test_the_chat_translation_and_recall_never_choose_it():
    from roundtable import chat, recall, translate

    cfg, _ = make()
    assert not modelswitch.is_off(chat.model_for(cfg, None), cfg)
    assert str(chat.model_for(cfg, None)) == "openference/GLM-5.3"
    assert not modelswitch.is_off(translate.model_for(cfg), cfg)
    assert not modelswitch.is_off(recall.answer_model(cfg), cfg)


def test_the_health_check_skips_switched_off_models():
    from roundtable.improve.probe import models_in_config

    cfg, _ = make()
    chat_models, _ = models_in_config(cfg)
    assert chat_models and not any(modelswitch.is_off(m, cfg) for m in chat_models)


def test_the_models_page_says_which_jobs_moved_and_the_price():
    cfg, _ = make()
    v = routing.view(cfg)
    moves = {m["role"]: m for m in v["switched"]["moves"]}
    assert moves["orchestrator"]["to"] == "anthropic/claude-opus-5-5" and "costs more" in moves["orchestrator"]["words"]
    assert moves["coder"]["to"] == "openference/GLM-5.3" and moves["coder"]["words"].startswith("Coder uses")
    on = {c["ref"]: c["on"] for c in v["choices"]}
    assert on["deepseek/deepseek-v4-flash"] is False and on["openference/GLM-5.3"] is True


def test_the_switch_is_shared_with_the_other_machines(tmp_path):
    path = tmp_path / "harness.yaml"
    path.write_text(yaml.safe_dump(RAW), encoding="utf-8")
    routing.set_switch(path, "deepseek/deepseek-v4-flash", True)
    snap = sync.local_snapshot(path, tmp_path / "home")
    assert snap["models_switch"] == {"on": ["deepseek/deepseek-v4-flash"], "off": []}
    assert sync.for_apps(snap, [])["models_switch"]["on"] == ["deepseek/deepseek-v4-flash"]
    other = tmp_path / "other"
    other.mkdir()
    (other / "harness.yaml").write_text(yaml.safe_dump(RAW), encoding="utf-8")
    assert sync.apply_shared({"models_switch": snap["models_switch"]}, other / "harness.yaml", tmp_path / "h2")
    assert not modelswitch.is_off("deepseek/deepseek-v4-flash", load_config(str(other / "harness.yaml")))
    assert sync._clean({"models_switch": {"on": ["no-slash", 3]}})["models_switch"] == {"on": [], "off": []}


def test_v4_pro_never_turns_into_an_openference_deepseek(tmp_path):
    from roundtable.desktop import NO_PRO, Paths, ensure_configs, migrate_configs

    assert not any("openference" in v.lower() for v in NO_PRO.values())
    p = Paths(tmp_path / "home")
    ensure_configs(p)
    text = "# mine\nroles:\n  orchestrator: {model: openference/DeepSeek-V4-Pro}\n"
    p.harness_yaml.write_text(text, encoding="utf-8")
    assert migrate_configs(p, today=date(2026, 11, 29))
    assert "openference/DeepSeek" not in p.harness_yaml.read_text(encoding="utf-8")
    assert "deepseek/deepseek-v4-flash" in p.harness_yaml.read_text(encoding="utf-8")
