"""1.6.1: the wizard's "Use only one AI model?" lists each model once, Opus 5.5 (medium) first."""

import json

from roundtable import keyhealth
from roundtable.asks import models_ask
from roundtable.harness import onlymodels, plandoc
from roundtable.harness.config import ModelRef, parse_config
from roundtable.harness.plandoc import DEFAULT_TOKENS
from roundtable.providers.base import Usage

RAW = {
    "providers": {"openference": {"type": "scripted", "api_key_env": "TEST_OF_KEY"},
                  "openrouter": {"type": "scripted", "api_key_env": "TEST_OR_KEY"},
                  "anthropic": {"type": "scripted", "api_key_env": "TEST_AN_KEY"},
                  "deepseek": {"type": "scripted", "api_key_env": "TEST_DS_KEY"}},
    "roles": {
        "orchestrator": {"model": "openference/Claude Opus 5.5", "fallback": ["deepseek/deepseek-v4-flash"]},
        "coder": {"model": "anthropic/claude-opus-5-5", "fallback": ["deepseek/deepseek-v4-flash"]},
        "reviewer": {"model": "openference/GPT-6 Luna",
                     "fallback": ["openference/Claude Haiku 5.5", "openrouter/anthropic/claude-haiku-5.5"]},
    },
}


def test_one_entry_a_model_opus_medium_first_not_cheapest_first(monkeypatch):
    for k in ("TEST_OF_KEY", "TEST_OR_KEY", "TEST_AN_KEY", "TEST_DS_KEY"):
        monkeypatch.setenv(k, "made-up")
    cfg = parse_config(json.loads(json.dumps(RAW)))
    ask = models_ask(cfg)
    labels = [o["label"] for o in ask["options"]]
    assert labels[0] == "No, any of my models"
    assert labels[1] == "Only Claude Opus 5.5 (medium)"
    assert len(labels) == len(set(labels))  # never the same model twice through two services
    assert sum("Haiku" in x for x in labels) <= 1
    opus = ask["options"][1]
    assert opus["id"] == "anthropic/claude-opus-5-5" and opus["description"].startswith("Through Anthropic. $4.00")
    prices = [o["description"] for o in ask["options"][2:]]
    assert all("$" in p or "not known" in p for p in prices)


def test_a_refused_service_is_not_offered(monkeypatch, tmp_path):
    for k in ("TEST_OF_KEY", "TEST_OR_KEY", "TEST_DS_KEY"):
        monkeypatch.setenv(k, "made-up")
    monkeypatch.delenv("TEST_AN_KEY", raising=False)
    cfg = parse_config(json.loads(json.dumps(RAW)))
    keyhealth.mark(cfg, "openference", "401")
    ask = models_ask(cfg)
    ids = [o["id"] for o in ask["options"]]
    assert not [i for i in ids if i.startswith("openference/")]
    assert "openrouter/anthropic/claude-opus-5.5" in ids


def test_only_opus_is_at_medium_and_the_estimate_uses_opus_prices(monkeypatch):
    cfg = parse_config(json.loads(json.dumps(RAW)))
    values = {"models_allowed": ["anthropic/claude-opus-5-5"]}
    onlymodels.settle(cfg, values)
    assert all(str(r.models[0]) == "anthropic/claude-opus-5-5" for r in cfg.roles.values())
    assert cfg.roles["reviewer"].options.get("effort") == "medium"

    class T:
        id, role, status = "T1", "coder", "pending"

    est = plandoc.estimate(cfg, [T()])
    opus = cfg.cost(ModelRef.parse("anthropic/claude-opus-5-5"), Usage(*DEFAULT_TOKENS["chat"]))
    assert est["by_role"]["coder"]["model"] == "anthropic/claude-opus-5-5"
    assert est["by_role"]["coder"]["cost_usd"] >= opus  # Opus's own price (with the review and retries on top)
