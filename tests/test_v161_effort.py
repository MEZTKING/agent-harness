"""1.6.1: "medium" effort reaches Claude on every route (Anthropic, OpenRouter, Openference)."""

from types import SimpleNamespace as N

import pytest

from roundtable.providers.openai_compat import OpenAICompatProvider


class Fake:
    def __init__(self, calls):
        outer = self

        class completions:
            @staticmethod
            def create(**params):
                calls.append(params)
                return N(choices=[N(message=N(content="ok", tool_calls=None, model_dump=lambda **k: {}),
                                    finish_reason="stop")], usage=None, model_extra={}, model=params["model"])

        self.chat = N(completions=completions)
        del outer


def _send(pid, base, model, options):
    calls = []
    p = OpenAICompatProvider(pid, api_key_env=None, base_url=base)
    p.client = Fake(calls)
    p.chat(model, "sys", [{"role": "user", "content": "hi"}], options=options)
    return calls[-1]


def test_openrouter_gets_reasoning_effort_in_its_own_field():
    sent = _send("openrouter", "https://openrouter.ai/api/v1", "anthropic/claude-opus-5.5", {"effort": "medium"})
    assert sent["extra_body"]["reasoning"] == {"effort": "medium"}
    assert "reasoning_effort" not in sent


def test_openference_gets_the_standard_field():
    sent = _send("openference", "https://api.openference.com/v1", "Claude Opus 5.5", {"effort": "medium"})
    assert sent["reasoning_effort"] == "medium"


def test_a_backup_model_is_not_sent_claudes_effort():
    sent = _send("deepseek", "https://api.deepseek.com", "deepseek-v4-flash", {"effort": "medium"})
    assert "reasoning_effort" not in sent and "reasoning" not in (sent.get("extra_body") or {})


def test_anthropic_gets_output_config_effort():
    pytest.importorskip("anthropic")
    from roundtable.providers.anthropic_provider import AnthropicProvider

    calls = []

    class Stop(Exception):
        pass

    def create(**params):
        calls.append(params)
        raise Stop()

    p = AnthropicProvider(api_key_env="TEST_NO_SUCH_KEY_V161")
    p.client = N(messages=N(create=create), beta=N(messages=N(create=create)))
    with pytest.raises(Stop):
        p.chat("claude-opus-5-5", "sys", [{"role": "user", "content": "hi"}], options={"effort": "medium"})
    assert calls[-1]["output_config"] == {"effort": "medium"}


def test_the_recommended_planner_is_opus_at_medium_effort():
    import json
    from importlib import resources

    import yaml

    from roundtable.harness.config import parse_config

    raw = yaml.safe_load(resources.files("roundtable").joinpath("templates/harness.example.yaml").read_text(
        encoding="utf-8"))
    text = json.dumps(raw).lower()
    assert "haiku" not in text  # the owner, 28 November 2026: Opus 5.5 at medium, not Haiku
    cfg = parse_config(raw)
    for name in [None, "balanced", "quality"]:
        c = cfg.for_profile(name)
        planner = c.roles[c.planner_role]
        assert "opus" in str(planner.models[0]).lower() and planner.options.get("effort") == "medium", name
