"""Prompt caching shown and used (1.7.3): the lifetime chosen from the gaps, the savings, the Cache line, expiry."""

import json
import types

import pytest

from roundtable.harness import cachebook
from roundtable.harness.agent import Budget, run_agent
from roundtable.harness.cachebook import CacheBook, line_words, open_for, saved_today, answer_hint
from roundtable.harness.config import ModelRef, parse_config
from roundtable.harness.tools import Toolbox
from roundtable.providers import cachefacts
from roundtable.providers.base import ChatResponse, Provider, Usage
from roundtable.providers.cachefacts import ROUTES, choose_ttl, plan_cost, route_for, saved_usd

OPUS = {"input": 4.0, "output": 20.0, "cache_read": 0.20}
A = ROUTES["anthropic"]


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


# -- facts and routes ---------------------------------------------------------------------------------------------
def test_routes_from_the_provider_settings():
    assert route_for({"type": "anthropic"}, "claude-opus-5-5").id == "anthropic"
    assert route_for({"type": "openai_compat", "base_url": "https://openrouter.ai/api/v1"}, "anthropic/claude-sonnet-5.5").id == "openrouter_claude"
    assert route_for({"type": "openai_compat", "base_url": "https://api.openference.com/v1"}, "Claude Opus 5.5").id == "gateway_claude"
    assert route_for({"type": "openai_compat", "base_url": "https://api.deepseek.com"}, "deepseek-v4-flash").id == "deepseek"
    assert route_for({"type": "openai_compat", "base_url": "https://api.openai.com/v1"}, "gpt-6").id == "openai"
    assert route_for({"type": "scripted"}, "coder") is None
    assert not ROUTES["gateway_claude"].can_choose() and ROUTES["openrouter_claude"].can_choose()
    assert A.write_mult("5m") == 1.25 and A.write_mult("1h") == 2.0 and A.lifetime("1h") == 3600


# -- which lifetime -----------------------------------------------------------------------------------------------
SCENARIOS = {
    "tight loop": [20, 35, 15, 60, 40, 25],
    "waits on the owner": [1200, 900, 1500, 600, 2000, 1300],
    "long tool calls": [400, 380, 450, 420],
    "a day apart": [7200, 9000, 86400],
    "mixed": [30, 40, 1500, 20, 25, 1800],
}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_chosen_lifetime_never_costs_more_than_no_cache_or_the_default(name):
    gaps = SCENARIOS[name]
    ttl = choose_ttl(gaps, A, read=0.05, new_share=0.1)
    chosen = plan_cost(gaps, ttl, A, 0.05, 0.1)
    assert chosen <= plan_cost(gaps, "off", A, 0.05, 0.1)
    assert chosen <= plan_cost(gaps, "5m", A, 0.05, 0.1)


def test_lifetime_follows_the_gaps():
    assert choose_ttl(SCENARIOS["tight loop"], A) == "5m"
    assert choose_ttl(SCENARIOS["waits on the owner"], A) == "1h"
    assert choose_ttl(SCENARIOS["long tool calls"], A) == "1h"
    assert choose_ttl(SCENARIOS["a day apart"], A) == "off"
    assert choose_ttl([1200], A) == "5m"  # too little known yet
    # a gateway that may not pass "1h" on: no hour, but no cache beats a 5-minute one that's always cold
    assert choose_ttl(SCENARIOS["waits on the owner"], ROUTES["gateway_claude"]) == "off"
    assert choose_ttl(SCENARIOS["tight loop"], ROUTES["gateway_claude"]) == "5m"
    assert choose_ttl(SCENARIOS["waits on the owner"], ROUTES["deepseek"]) == "5m"
    assert choose_ttl(SCENARIOS["waits on the owner"], None) == "5m"


# -- the money ----------------------------------------------------------------------------------------------------
def test_savings_maths():
    u = Usage(input_tokens=500, output_tokens=100, cache_read_tokens=100_000, cache_write_tokens=10_000)
    # reads at $0.20 instead of $4 (3.80 a million), minus a 5-minute write's extra quarter of $4
    assert saved_usd(u, OPUS, A, "5m") == pytest.approx(0.38 - 0.01)
    assert saved_usd(u, OPUS, A, "1h") == pytest.approx(0.38 - 0.04)
    split = Usage(cache_read_tokens=0, cache_write_tokens=10_000, cache_write_1h_tokens=4_000)
    assert saved_usd(split, OPUS, A, "5m") == pytest.approx(-(6000 * 0.25 * 4 + 4000 * 1.0 * 4) / 1e6)
    assert saved_usd(u, None, A) == 0.0
    ds = ROUTES["deepseek"]  # DeepSeek: a write costs normal input, so a miss saves nothing and costs nothing
    assert saved_usd(Usage(cache_read_tokens=1_000_000), {"input": 0.44, "cache_read": 0.014}, ds, "auto") == pytest.approx(0.426)


def test_cost_bills_hour_writes_at_twice_input():
    cfg = parse_config({"providers": {"a": {"type": "scripted"}}, "roles": {r: {"model": "a/m"} for r in ("orchestrator", "reviewer", "coder")},
                        "pricing": {"a/m": {"input": 4, "output": 20}}})
    ref = ModelRef("a", "m")
    five = cfg.cost(ref, Usage(cache_write_tokens=1_000_000))
    hour = cfg.cost(ref, Usage(cache_write_tokens=1_000_000, cache_write_1h_tokens=1_000_000))
    assert five == pytest.approx(5.0) and hour == pytest.approx(8.0)
    assert cfg.price_of(ref)["input"] == 4


# -- the book, with a stand-in clock -------------------------------------------------------------------------------
def make_book(tmp_path, clock):
    return CacheBook(tmp_path, clock=clock, day=lambda: "2026-11-29")


def note(b, clock, usage, ttl="5m", key="k", where="p1", session="coder"):
    return b.note(key, where=where, name="Demo", session=session, kind="job", model="anthropic/claude-opus-5-5",
                  route=A, ttl=ttl, started=clock(), usage=usage, price=OPUS)


def test_book_chooses_an_hour_when_the_owner_keeps_us_waiting(tmp_path):
    clock = Clock()
    b = make_book(tmp_path, clock)
    for _ in range(4):
        ttl = b.ttl_for("k", A, OPUS)
        note(b, clock, Usage(cache_read_tokens=50_000, cache_write_tokens=2_000), ttl)
        clock.t += 20 * 60  # the owner answers a card 20 minutes later
    assert b.gaps("k") == [1200.0, 1200.0, 1200.0]
    assert b.ttl_for("k", A, OPUS) == "1h"
    b2 = make_book(tmp_path / "x", clock)
    for _ in range(4):
        note(b2, clock, Usage(cache_read_tokens=50_000, cache_write_tokens=2_000), b2.ttl_for("k", A, OPUS))
        clock.t += 30
    assert b2.ttl_for("k", A, OPUS) == "5m"


def test_open_line_counts_down_and_expires(tmp_path):
    clock = Clock()
    b = make_book(tmp_path, clock)
    note(b, clock, Usage(cache_read_tokens=100_000, cache_write_tokens=10_000), "1h", where=cachebook.where_id(tmp_path / "proj"))
    rows = open_for(tmp_path / "proj", home=tmp_path, now=clock.t + 6 * 60)
    assert len(rows) == 1
    r = rows[0]
    assert r["words"] == "Cache warm – 54 min left"
    assert r["who"] == "Coder" and r["model"] == "Claude Opus 5.5" and r["route"] == "through Anthropic"
    assert r["saved_words"] == "Saved so far: $0.34"
    assert r["ttl_words"] == "kept an hour after each use" and r["read_tokens"] == 100_000
    assert open_for(tmp_path / "other", home=tmp_path, now=clock.t) == []  # another project sees nothing
    assert open_for(tmp_path / "proj", home=tmp_path, now=clock.t + 3601) == []  # gone cold: nothing shown
    assert saved_today(tmp_path, day="2026-11-29") == pytest.approx(0.34)
    assert saved_today(tmp_path, day="2026-11-29", root=tmp_path / "proj") == pytest.approx(0.34)
    assert saved_today(tmp_path, day="2026-11-30") == 0.0


def test_hint_only_when_the_cache_goes_cold_soon(tmp_path):
    clock = Clock()
    b = make_book(tmp_path, clock)
    where = cachebook.where_id(tmp_path / "proj")
    note(b, clock, Usage(cache_read_tokens=1000, cache_write_tokens=100), "5m", where=where)
    assert answer_hint(tmp_path / "proj", home=tmp_path, now=clock.t + 120) == "Answer within 3 min to keep the cheap cache"
    assert answer_hint(tmp_path / "proj", home=tmp_path, now=clock.t + 400) == ""
    b.note("k2", where=where, name="Demo", session="coder", kind="job", model="m", route=A, ttl="1h",
           started=clock.t, usage=Usage(cache_write_tokens=100), price=OPUS)
    assert answer_hint(tmp_path / "proj", home=tmp_path, now=clock.t + 60, soon_s=600) == "Answer within 4 min to keep the cheap cache"


def test_nothing_open_when_nothing_was_cached_or_cache_is_off(tmp_path):
    clock = Clock()
    b = make_book(tmp_path, clock)
    assert note(b, clock, Usage(input_tokens=300)) is None  # too short for Claude to cache
    assert note(b, clock, Usage(cache_read_tokens=10, cache_write_tokens=0), "off") is None
    assert open_for(None, session="coder", home=tmp_path, now=clock.t) == []


def test_line_words():
    e = {"started": 0, "sure_s": 300, "maybe_s": 3600}
    assert line_words(e, 120) == "Cache warm – 3 min at the cheapest, then perhaps kept for 58 min"
    assert line_words(e, 600) == "Cache may still be warm – up to 50 min"
    assert line_words({"started": 0, "sure_s": 300}, 280) == "Cache warm – under a minute left"
    assert line_words({"started": 0, "sure_s": 300}, 301) == ""


# -- the providers send the lifetime only where it is chosen --------------------------------------------------------
class _Msgs:
    def __init__(self):
        self.sent = []

    def create(self, **params):
        self.sent.append(params)
        u = types.SimpleNamespace(input_tokens=1, output_tokens=1, cache_read_input_tokens=5, cache_creation_input_tokens=7,
                                  cache_creation=types.SimpleNamespace(ephemeral_1h_input_tokens=7, ephemeral_5m_input_tokens=0))
        return types.SimpleNamespace(content=[], stop_reason="end_turn", usage=u, model="claude-opus-5-5")


def test_anthropic_sends_ttl_only_when_asked():
    from roundtable.providers.anthropic_provider import AnthropicProvider

    p = AnthropicProvider.__new__(AnthropicProvider)
    p._anthropic = types.SimpleNamespace(AuthenticationError=KeyError, NotFoundError=KeyError, BadRequestError=KeyError,
                                         RateLimitError=KeyError, APIStatusError=KeyError, APIConnectionError=KeyError)
    m = _Msgs()
    p.client = types.SimpleNamespace(messages=m, beta=types.SimpleNamespace(messages=m))
    p.chat("claude-opus-5-5", "sys", [{"role": "user", "content": "hi"}])
    assert m.sent[-1]["cache_control"] == {"type": "ephemeral"}
    r = p.chat("claude-opus-5-5", "sys", [{"role": "user", "content": "hi"}], options={"cache_ttl": "1h"})
    assert m.sent[-1]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}
    assert r.usage.cache_write_1h_tokens == 7
    p.chat("claude-opus-5-5", "sys", [{"role": "user", "content": "hi"}], options={"cache_ttl": "off"})
    assert "cache_control" not in m.sent[-1]


def test_gateway_marks_carry_the_hour():
    from roundtable.providers.openai_compat import _mark_cache

    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    assert _mark_cache(msgs)[0]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert _mark_cache(msgs, "1h")[1]["content"][0]["cache_control"] == {"type": "ephemeral", "ttl": "1h"}


# -- the loop -------------------------------------------------------------------------------------------------------
class Recorder(Provider):
    name = "a"

    def __init__(self):
        self.options = []

    def chat(self, model, system, messages, tools=None, max_tokens=16000, options=None, *, on_delta=None):
        self.options.append(dict(options or {}))
        return ChatResponse(text="done", usage=Usage(input_tokens=200, output_tokens=20, cache_read_tokens=40_000,
                                                     cache_write_tokens=1_000))


def _cfg(route):
    spec = {"type": "scripted", **({"cache_route": route} if route else {})}
    return parse_config(json.loads(json.dumps({"providers": {"a": spec}, "roles": {r: {"model": "a/claude-opus-5-5"} for r in ("orchestrator", "reviewer", "coder")},
                                               "pricing": {"a/claude-opus-5-5": OPUS}})))


def test_run_agent_notes_the_cache_and_sends_an_hour_after_long_waits(tmp_path, monkeypatch):
    clock = Clock()
    b = CacheBook(None, clock=clock)
    monkeypatch.setattr(cachebook, "book", lambda: b)
    cfg = _cfg("anthropic")
    prov = Recorder()
    cfg.register("a", prov)
    for _ in range(4):
        run_agent(cfg, ModelRef("a", "claude-opus-5-5"), "sys", "go", Toolbox(), Budget(50), role="coder",
                  project_root=tmp_path / "proj")
        clock.t += 25 * 60
    assert prov.options[0] == {} and prov.options[-1] == {"cache_ttl": "1h"}
    rows = open_for(tmp_path / "proj", now=clock.t - 25 * 60 + 60)
    assert rows and rows[0]["words"].startswith("Cache warm") and rows[0]["calls"] == 4


def test_run_agent_leaves_a_test_model_untouched(tmp_path, monkeypatch):
    clock = Clock()
    b = CacheBook(None, clock=clock)
    monkeypatch.setattr(cachebook, "book", lambda: b)
    cfg = _cfg(None)
    prov = Recorder()
    cfg.register("a", prov)
    for _ in range(4):
        run_agent(cfg, ModelRef("a", "claude-opus-5-5"), "sys", "go", Toolbox(), Budget(50), role="coder",
                  project_root=tmp_path)
        clock.t += 25 * 60
    assert all(o == {} for o in prov.options)
    assert open_for(tmp_path, now=clock.t) == []


def test_cache_api(tmp_path, monkeypatch):
    from roundtable.ui import cacheapi

    clock = Clock()
    import time as _t

    b = CacheBook(None, clock=_t.time)
    where = cachebook.where_id(tmp_path / "proj")
    b.note("k", where=where, name="proj", session="chat:abc", kind="chat", model="anthropic/claude-opus-5-5", route=A,
           ttl="5m", started=_t.time(), usage=Usage(cache_read_tokens=10_000, cache_write_tokens=100), price=OPUS)
    app = types.SimpleNamespace()
    got = cacheapi.view(app, {"path": str(tmp_path / "proj")})
    assert got["open"][0]["who"] == "The chat" and got["hint"].startswith("Answer within")
    assert cacheapi.view(app, {"chat": "abc"})["open"][0]["session"] == "chat:abc"
    assert cacheapi.view(app, {})["open"] == [] and cacheapi.view(app, {})["saved_today"] > 0
    assert clock  # unused stand-in kept for symmetry
