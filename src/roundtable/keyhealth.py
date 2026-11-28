"""Keys a service refused, and the same model through another service (1.6.1).

The owner, after 1.6.0: a new project sat on "Planning…" for ever because Openference said "authentication
failed (401)" and nothing else happened. Now:

* ``is_refusal``: a provider error that means the key itself was refused (401, 403, "authentication failed",
  "invalid api key"), not a busy or broken service.
* ``mark`` / ``refused``: the refusal is kept in the app's home (``refused-keys.json``) with a fingerprint of the
  key that was refused (a short hash, never the key). Later jobs skip that service until its key changes; a new
  key in Settings → Keys has another fingerprint, so it is tried again at once.
* ``same_model`` / ``alternatives``: the same model through another service the owner has a working key for
  (``openference/Claude Opus 5.5`` -> ``anthropic/claude-opus-5-5`` or ``openrouter/anthropic/claude-opus-5.5``),
  a direct one first.
* ``card_words``: what the Needs-you card says when nothing worked.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from pathlib import Path
from typing import Any

FILE = "refused-keys.json"
_lock = threading.Lock()
_memory: dict[str, dict[str, Any]] = {}  # when the home can't be written: this process still remembers
REFUSAL = re.compile(r"authentication failed|invalid (?:api )?key|incorrect api key|unauthori[sz]ed|"
                     r"error code: 40[13]\b|\b40[13]\b.*(?:key|auth|forbidden)|permission denied|forbidden",
                     re.IGNORECASE)
# a model's own maker: the direct service is tried before a reseller
DIRECT = {"claude": "anthropic", "deepseek": "deepseek", "gpt": "openai", "gemini": "gemini"}
RESELLERS = ("openrouter", "openference")


def is_refusal(error: Any) -> bool:
    """Does this provider error mean the key was refused?"""
    if getattr(error, "out_of_credit", False):
        return False
    return bool(REFUSAL.search(str(error or "")))


def _home(home: Path | None = None) -> Path | None:
    if home is not None:
        return Path(home)
    try:
        from .desktop import app_home

        return app_home()
    except Exception:  # noqa: BLE001
        return None


def _env(cfg: Any, provider: str) -> str:
    return str(((getattr(cfg, "providers", None) or {}).get(provider) or {}).get("api_key_env") or "")


def fingerprint(cfg: Any, provider: str) -> str:
    """A short hash of the key the service would get now ("" when it has none). Never the key itself."""
    from .core import secrets as vault

    env = _env(cfg, provider)
    value = vault.get(env) if env else None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16] if value else ""


def _load(home: Path | None) -> dict[str, dict[str, Any]]:
    h = _home(home)
    data: dict[str, dict[str, Any]] = {}
    if h is not None:
        try:
            raw = json.loads((h / FILE).read_text(encoding="utf-8"))
            data = {str(k): dict(v) for k, v in raw.items() if isinstance(v, dict)} if isinstance(raw, dict) else {}
        except (OSError, ValueError):
            data = {}
    return {**data, **_memory}


def _save(home: Path | None, data: dict[str, dict[str, Any]]) -> None:
    h = _home(home)
    if h is None:
        return
    try:
        h.mkdir(parents=True, exist_ok=True)
        (h / FILE).write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    except OSError:
        pass


def mark(cfg: Any, provider: str, error: Any = "", home: Path | None = None) -> None:
    """Remember that ``provider`` refused the key it has now."""
    from .core.models import utcnow

    entry = {"fingerprint": fingerprint(cfg, provider), "env": _env(cfg, provider), "at": utcnow(),
             "error": str(error)[:200]}
    with _lock:
        _memory[provider] = entry
        data = _load(home)
        data[provider] = entry
        _save(home, data)


def clear(provider: str, home: Path | None = None) -> None:
    with _lock:
        _memory.pop(provider, None)
        data = _load(home)
        data.pop(provider, None)
        _save(home, data)


def refused(cfg: Any, provider: str, home: Path | None = None) -> bool:
    """Did ``provider`` refuse the very key it would get now? A changed key is tried again."""
    with _lock:
        entry = _load(home).get(provider)
    if not entry:
        return False
    if entry.get("fingerprint", "") != fingerprint(cfg, provider):
        clear(provider, home)
        return False
    return True


def refused_list(cfg: Any, home: Path | None = None) -> list[dict[str, Any]]:
    """The services whose key is refused now: [{provider, name, at}] (Settings → Keys, the Tools page)."""
    from .routing import provider_name

    out = []
    for pid in sorted(_load(home)):
        if refused(cfg, pid, home):
            out.append({"provider": pid, "name": provider_name(pid), "at": _load(home).get(pid, {}).get("at", "")})
    return out


# -- the same model through another service ------------------------------------------------------------------------
def identity(ref: Any) -> str:
    """What a model is, whichever service sells it: "claude opus 5.5"."""
    from .routing import _pretty

    pid, sep, rest = str(ref).partition("/")
    name = rest.rsplit("/", 1)[-1] if sep else pid
    return _pretty(name).lower()


def _has_key(cfg: Any, provider: str) -> bool:
    from .core import secrets as vault

    spec = (getattr(cfg, "providers", None) or {}).get(provider)
    if spec is None:
        return provider in (getattr(cfg, "_instances", None) or {})
    env = str((spec or {}).get("api_key_env") or "")
    return (not env) or vault.has(env)


def usable(cfg: Any, provider: str, home: Path | None = None) -> bool:
    """A service with a key that hasn't been refused."""
    return _has_key(cfg, provider) and not refused(cfg, provider, home)


def route_rank(ref: Any) -> int:
    """Lower first: the model's own maker, then other services, then the resellers."""
    pid, _, _ = str(ref).partition("/")
    first = identity(ref).split(" ", 1)[0]
    if DIRECT.get(first) == pid:
        return 0
    if pid in RESELLERS:
        return 2 + RESELLERS.index(pid)
    return 1


def known_refs(cfg: Any) -> list[str]:
    """Every chat model the harness knows (the roles, the sets and the recommended setup)."""
    try:
        from . import routing

        return [c["ref"] for c in routing.view(cfg)["choices"]]
    except Exception:  # noqa: BLE001
        return sorted({str(m) for r in getattr(cfg, "roles", {}).values() for m in r.models})


def same_model(cfg: Any, ref: Any, home: Path | None = None) -> list[Any]:
    """The same model through the other services the owner has a working key for, direct first."""
    from .harness.config import ModelRef

    want, here = identity(ref), str(ref)
    out = []
    for text in known_refs(cfg):
        if text == here or identity(text) != want:
            continue
        try:
            alt = ModelRef.parse(text)
        except ValueError:
            continue
        if alt.provider != str(ref).partition("/")[0] and usable(cfg, alt.provider, home):
            out.append(alt)
    out.sort(key=route_rank)
    seen: set[str] = set()
    return [a for a in out if not (str(a) in seen or seen.add(str(a)))]


def card_words(provider: str) -> str:
    from .routing import provider_name

    return f"{provider_name(provider)} refused your key. Fix it in Settings → Keys, then tap Try again"
