"""1.6.1: a refused key never leaves a job stuck (keyhealth.py, Orchestrator._key_refused, asks.py ``key``)."""

import json

from roundtable import keyhealth
from roundtable.asks import answer_ask, open_asks
from roundtable.harness.config import ModelRef, parse_config
from roundtable.harness.orchestrator import Orchestrator
from roundtable.providers.base import ProviderError
from roundtable.providers.scripted import ScriptedProvider

from .test_harness import Brain

RAW = {
    "providers": {"openference": {"type": "scripted", "api_key_env": "TEST_OF_KEY"},
                  "openrouter": {"type": "scripted", "api_key_env": "TEST_OR_KEY"},
                  "b": {"type": "scripted"}},
    "roles": {
        "orchestrator": {"model": "openference/Claude Opus 5.5", "fallback": ["b/planner2"]},
        "coder": {"model": "b/coder"},
        "reviewer": {"model": "b/reviewer"},
    },
    "limits": {"max_cost_usd": 5, "max_attempts_per_task": 3},
}
REFUSED = "openference: authentication failed - check the API key (TEST_OF_KEY) (Error code: 401)"


def make(tmp_path, refuse=("openference",), raw=RAW):
    brain = Brain(plan=[{"id": "T1", "title": "hello", "role": "coder", "description": "make hello.py",
                         "acceptance": "it exists", "depends_on": []}])
    cfg = parse_config(json.loads(json.dumps(raw)))
    seen = []

    def provider(name):
        def call(model, system, messages, tools):
            seen.append(f"{name}/{model}")
            if name in refuse:
                raise ProviderError(REFUSED.replace("openference", name))
            return brain(model, system, messages, tools)
        return ScriptedProvider(name, call)

    for name in raw["providers"]:
        cfg.register(name, provider(name))
    events = []
    orch = Orchestrator(cfg, tmp_path / "proj", on_event=lambda k, d: events.append((k, d)))
    return orch, seen, events


def test_refusal_is_told_apart_from_a_busy_service():
    assert keyhealth.is_refusal(ProviderError(REFUSED))
    assert keyhealth.is_refusal("anthropic: authentication failed - check your API key (invalid x-api-key)")
    assert keyhealth.is_refusal("openrouter: API error 403 (key forbidden)")
    assert not keyhealth.is_refusal(ProviderError("openrouter: connection error (timed out)", retryable=True))
    assert not keyhealth.is_refusal(ProviderError("x: out of credit", out_of_credit=True))


def test_same_model_through_another_service_direct_first(monkeypatch):
    monkeypatch.setenv("TEST_OR_KEY", "made-up")
    raw = json.loads(json.dumps(RAW))
    raw["providers"]["anthropic"] = {"type": "scripted", "api_key_env": "TEST_AN_KEY"}
    cfg = parse_config(raw)
    got = [str(m) for m in keyhealth.same_model(cfg, ModelRef.parse("openference/Claude Opus 5.5"))]
    assert got == ["openrouter/anthropic/claude-opus-5.5"]  # no Anthropic key: not offered
    monkeypatch.setenv("TEST_AN_KEY", "made-up")
    got = [str(m) for m in keyhealth.same_model(cfg, ModelRef.parse("openference/Claude Opus 5.5"))]
    assert got[0] == "anthropic/claude-opus-5-5" and "openrouter/anthropic/claude-opus-5.5" in got


def test_planner_moves_to_the_same_model_elsewhere_and_skips_the_refused_service_later(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_OF_KEY", "old-key")
    monkeypatch.setenv("TEST_OR_KEY", "made-up")
    orch, seen, events = make(tmp_path)
    orch.start("goal", require_approval=True)
    assert orch.run() == "awaiting_approval"
    assert seen[0] == "openference/Claude Opus 5.5" and seen[1] == "openrouter/anthropic/claude-opus-5.5"
    lines = [d["line"] for k, d in events if k == "key_refused"]
    assert lines == ["Openference refused your key: using Claude Opus 5.5 (OpenRouter) instead."]
    assert keyhealth.refused(orch.cfg, "openference")
    # a later job skips it straight away, until the key changes
    orch2, seen2, _ = make(tmp_path / "two")
    orch2.start("goal", require_approval=True)
    orch2.run()
    assert "openference/Claude Opus 5.5" not in seen2
    monkeypatch.setenv("TEST_OF_KEY", "new-key")
    assert not keyhealth.refused(orch.cfg, "openference")


def test_nothing_works_the_job_ends_with_a_try_again_card(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_OF_KEY", "old-key")
    monkeypatch.delenv("TEST_OR_KEY", raising=False)
    orch, seen, events = make(tmp_path, refuse=("openference", "b"))
    orch.start("goal", require_approval=True)
    assert orch.run() == "blocked"  # the job ends: not "Planning…" for ever
    meta = orch.project.meta()
    assert meta["status"] == "blocked" and meta["pause"] == "key"
    cards = [a for a in open_asks(orch) if a["kind"] == "key"]
    assert len(cards) == 1
    assert cards[0]["question"] == "Openference refused your key. Fix it in Settings → Keys, then tap Try again."
    assert [o["label"] for o in cards[0]["options"]][0] == "Try again"
    assert any(k == "plan_failed" for k, _ in events)
    # the owner fixes the key and taps Try again: planning starts over and works
    orch2, _, _ = make(tmp_path, refuse=())
    r = answer_ask(orch2, "plan_failed", ["retry"], stamp=cards[0]["stamp"])
    assert r["then"] == "run" and orch2.project.meta()["status"] == "planning"
    assert orch2.run() == "awaiting_approval"
    assert not [a for a in open_asks(orch2) if a["kind"] == "key"]


CREDIT = ("openference: out of credit for Claude Opus 5.5 - top up your balance with openference (Maintain a balance "
          "of at least $1.00)")


def credit_world(tmp_path, refuse_all=False):
    brain = Brain(plan=[{"id": "T1", "title": "hello", "role": "coder", "description": "make hello.py",
                         "acceptance": "it exists", "depends_on": []}])
    cfg = parse_config(json.loads(json.dumps(RAW)))
    seen = []

    def provider(name):
        def call(model, system, messages, tools):
            seen.append(f"{name}/{model}")
            if name == "openference":
                raise ProviderError(CREDIT, out_of_credit=True)
            if refuse_all:
                raise ProviderError(f"{name}: connection error", retryable=False)
            return brain(model, system, messages, tools)
        return ScriptedProvider(name, call)

    for name in RAW["providers"]:
        cfg.register(name, provider(name))
    events = []
    return Orchestrator(cfg, tmp_path / "proj", on_event=lambda k, d: events.append((k, d))), seen, events


def test_out_of_credit_moves_to_the_same_model_elsewhere_and_offers_to_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_OF_KEY", "made-up")
    monkeypatch.setenv("TEST_OR_KEY", "made-up")
    assert keyhealth.is_out_of_credit(CREDIT) and not keyhealth.is_refusal(CREDIT)
    orch, seen, events = credit_world(tmp_path)
    orch.start("goal", require_approval=True)
    assert orch.run() == "awaiting_approval"
    assert seen[:2] == ["openference/Claude Opus 5.5", "openrouter/anthropic/claude-opus-5.5"]
    assert "Openference has run out of credit: using Claude Opus 5.5 (OpenRouter) instead." in [
        d["line"] for k, d in events if k == "key_refused"]
    card = next(a for a in open_asks(orch) if a["kind"] == "credit")
    assert card["question"] == "Openference has run out of credit. Top it up, or use OpenRouter instead."
    assert [o["label"] for o in card["options"]][:2] == ["Use OpenRouter instead for this project",
                                                         "Use OpenRouter instead for all projects"]
    r = answer_ask(orch, card["id"], ["project"], stamp=card["stamp"])
    assert "other service" in r["reply"] and keyhealth.avoided("openference", orch.project.root)
    assert not [a for a in open_asks(orch) if a["kind"] == "credit"]
    # the next job here goes straight to OpenRouter
    orch2, seen2, _ = credit_world(tmp_path / "x")
    orch2.project = orch.project
    assert orch2._key_routes([ModelRef.parse("openference/Claude Opus 5.5")])[0].provider == "openrouter"


def test_out_of_credit_with_nothing_else_ends_with_the_credit_card(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_OF_KEY", "made-up")
    monkeypatch.delenv("TEST_OR_KEY", raising=False)
    orch, seen, events = credit_world(tmp_path, refuse_all=True)
    orch.start("goal", require_approval=True)
    assert orch.run() == "blocked"
    cards = [a for a in open_asks(orch) if a["kind"] in ("credit", "key")]
    assert len(cards) == 1 and cards[0]["kind"] == "credit" and "run out of credit" in cards[0]["question"]
    assert [o["id"] for o in cards[0]["options"]][-1] == "topped" and cards[0]["options"][-1]["label"] == "Try again"
