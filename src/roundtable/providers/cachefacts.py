"""The prompt-cache facts of every route the harness calls, in one place (1.7.3, "caching").

Where these come from and when they were checked is in ``plans/caching.md``; a fact marked ``verify`` there is
marked ``verified=False`` here. Prices themselves stay in ``harness/config.py`` (``DEFAULT_PRICING``): these are
the *rules* – how long a cache lives, what a write costs next to normal input, and whether the harness may
choose the lifetime.

Routes:

* ``anthropic`` – Claude through Anthropic's own API. The harness marks the prefix (``cache_control``); a write
  costs 1.25x normal input for the 5-minute lifetime and 2x for 1 hour (``"ttl": "1h"``); a read costs the
  model's ``cache_read`` price (0.1x on most models, 0.05x on Opus 5.5 and Sonnet 5.5). A read restarts the
  lifetime for free.
* ``openrouter_claude`` – Claude through OpenRouter: the same marks passed on to Anthropic, ``ttl`` included.
* ``gateway_claude`` – Claude through another OpenAI-compatible gateway (Openference): the marks are sent, but
  whether it passes ``ttl`` on isn't published, so only the 5-minute default is used.
* ``deepseek`` – DeepSeek caches by itself (writes cost normal input, reads its ``cache_read`` price); it keeps
  a cache for "a few hours to a few days" once unused, best effort.
* ``openai`` – OpenAI caches by itself: writes free on older models, kept about 5 to 10 minutes of quiet, up to
  an hour (in memory). The harness doesn't choose anything there.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

FIVE_MIN = 300
ONE_HOUR = 3600


@dataclass(frozen=True)
class CacheRoute:
    id: str
    words: str  # "through Anthropic", for the owner
    marked: bool  # the harness must mark the prefix (Claude); else the service caches by itself
    ttls: tuple[str, ...] = ("5m",)  # lifetimes the harness may ask for ("off" is always possible when marked)
    write: dict[str, float] = field(default_factory=lambda: {"5m": 1.25})  # write price x normal input
    sure_s: dict[str, int] = field(default_factory=lambda: {"5m": FIVE_MIN})  # kept at least this long
    maybe_s: int = 0  # may be kept up to this long (best effort; 0 = no more than ``sure_s``)
    read_default: float = 0.1  # read price x normal input, when the model's price has no ``cache_read``
    verified: bool = True

    def can_choose(self) -> bool:
        return self.marked and len(self.ttls) > 1

    def write_mult(self, ttl: str) -> float:
        return self.write.get(ttl, self.write.get("5m", 1.0))

    def lifetime(self, ttl: str) -> int:
        return self.sure_s.get(ttl, self.sure_s.get("5m", FIVE_MIN))


ROUTES: dict[str, CacheRoute] = {
    "anthropic": CacheRoute("anthropic", "through Anthropic", True, ("5m", "1h"), {"5m": 1.25, "1h": 2.0},
                            {"5m": FIVE_MIN, "1h": ONE_HOUR}),
    "openrouter_claude": CacheRoute("openrouter_claude", "through OpenRouter", True, ("5m", "1h"),
                                    {"5m": 1.25, "1h": 2.0}, {"5m": FIVE_MIN, "1h": ONE_HOUR}),
    "gateway_claude": CacheRoute("gateway_claude", "through a gateway", True, ("5m",), {"5m": 1.25},
                                 {"5m": FIVE_MIN}, verified=False),
    "deepseek": CacheRoute("deepseek", "through DeepSeek", False, ("auto",), {"auto": 1.0}, {"auto": ONE_HOUR},
                           maybe_s=6 * ONE_HOUR, verified=False),
    "openai": CacheRoute("openai", "through OpenAI", False, ("auto",), {"auto": 1.0}, {"auto": FIVE_MIN},
                         maybe_s=ONE_HOUR),
}


def route_for(spec: dict[str, Any] | None, model: str) -> CacheRoute | None:
    """The cache route for a provider's settings (``harness.yaml`` ``providers:`` entry) and a model, or None
    when the route doesn't cache (or the harness can't tell: test models, local servers)."""
    spec = spec or {}
    kind = str(spec.get("type") or "")
    url = str(spec.get("base_url") or "").lower()
    m = str(model or "").lower()
    claude = "claude" in m or m.startswith("anthropic/")
    if spec.get("cache_route") in ROUTES:  # a provider set up by hand may say which it is
        return ROUTES[spec["cache_route"]]
    if kind == "anthropic":
        return ROUTES["anthropic"]
    if kind != "openai_compat":
        return None
    if claude:
        return ROUTES["openrouter_claude" if "openrouter.ai" in url else "gateway_claude"]
    if "deepseek.com" in url or (m.startswith("deepseek") and not url):
        return ROUTES["deepseek"]
    if "api.openai.com" in url:
        return ROUTES["openai"]
    return None


# -- the money ------------------------------------------------------------------------------------------------------
def read_price(price: dict[str, Any], route: CacheRoute) -> float:
    """Dollars per million tokens read from the cache."""
    inp = float(price.get("input", 0) or 0)
    return float(price.get("cache_read", inp * route.read_default))


def saved_usd(usage: Any, price: dict[str, Any] | None, route: CacheRoute, ttl: str = "5m") -> float:
    """What the cache saved on one call next to sending everything as normal input: reads at the cache price
    instead of the input price, minus the extra a write costs. Negative on a call that only wrote."""
    if not price:
        return 0.0
    inp = float(price.get("input", 0) or 0)
    reads = int(getattr(usage, "cache_read_tokens", 0) or 0)
    writes = int(getattr(usage, "cache_write_tokens", 0) or 0)
    w1h = min(writes, int(getattr(usage, "cache_write_1h_tokens", 0) or 0))
    if route.marked and ttl == "1h" and not w1h:
        w1h = writes  # the service didn't split them: every mark asked for an hour
    w5 = writes - w1h
    extra = w5 * (route.write_mult("5m" if route.marked else ttl) - 1) * inp + w1h * (route.write_mult("1h") - 1) * inp
    return (reads * (inp - read_price(price, route)) - extra) / 1_000_000


# -- which lifetime to ask for --------------------------------------------------------------------------------------
def plan_cost(gaps: list[float], ttl: str, route: CacheRoute, read: float, new_share: float) -> float:
    """The input cost of the calls after ``gaps`` (seconds, start to start), in units of the cached part's
    normal price, if every call asked for ``ttl`` ("off" = no cache). ``read`` is the read price x input;
    ``new_share`` how much each call adds next to what it can read (the growing tail)."""
    total = 0.0
    for g in gaps:
        if ttl == "off":
            total += 1.0 + new_share
            continue
        w = route.write_mult(ttl)
        if g <= route.lifetime(ttl):
            total += read + new_share * w
        else:
            total += (1.0 + new_share) * w
    return total


def choose_ttl(gaps: list[float], route: CacheRoute | None, read: float = 0.1, new_share: float = 0.1,
               min_gaps: int = 2) -> str:
    """The lifetime that costs least for the way this conversation has been calling: "5m", "1h" or "off".

    Only for a route where the harness chooses (Claude through Anthropic or OpenRouter); anything else is
    "5m" (the default, nothing extra sent). With fewer than ``min_gaps`` gaps known it stays on "5m". A change
    must save at least 5 % so it doesn't flip with every call. "off" only when the calls are so far apart
    (over an hour) that every write is wasted."""
    if route is None or not route.marked or len(gaps) < min_gaps:
        return "5m"
    read = max(0.0, min(1.0, read))
    new_share = max(0.01, min(1.0, new_share))
    options = [t for t in route.ttls if t in ("5m", "1h")] + ["off"]
    costs = {t: plan_cost(gaps, t, route, read, new_share) for t in options}
    best = min(costs, key=costs.get)
    return best if costs[best] < costs["5m"] * 0.95 else "5m"
