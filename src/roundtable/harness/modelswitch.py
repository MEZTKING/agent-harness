"""Models the owner can switch off and on again (1.7.7).

The owner (29 November 2026), after a week in which 1.1 billion tokens went through Openference's DeepSeek:
"dont use the DeepSeek-V4.1-Flash from openference if you are", then: "keep them all but turn them off as an
option by default so later on i can use them again if its necessary."

So every DeepSeek V4 Pro and V4 Flash model, on every service (``deepseek/…``, ``openference/DeepSeek-…`` with its
-1017 and -Uncensored names, ``openrouter/deepseek/…``), is **off by default**: still listed on the Models page,
one tap turns it back on. The owner's taps are kept in custom.yaml under ``models_switch: {on: [...], off: [...]}``
(exact model ids, lower case) and shared with the phone through the shared settings (sync.py).

* ``is_off``: is this model switched off now (the owner's taps first, then the default)?
* ``instead``: the model to use for a switched-off one: the job's next model that is on, else the cheapest on
  model that fits the job (GLM-5.3 or a Gemini Flash for cheap jobs like the chat, translations and titles;
  Claude Opus 5.5 for planning and building, as the owner set), else ``SwitchedOff`` with words saying what to do.
* ``keep_on``: a job's models with the switched-off ones taken out (``instead`` when none is left).
* ``moves`` / ``listing``: what the Models page shows: which jobs moved where, with the price difference in plain
  words, and every model with its switch.
* ``set_switch``: one tap on the Models page.

Test models (a ``scripted`` service) are never switched off: they cost nothing.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

SECTION = "models_switch"
# DeepSeek V4 Pro and V4 Flash on any service, any spelling (deepseek-v4-flash, DeepSeek-V4.1-Flash-1017-Uncensored,
# deepseek/deepseek-v4-pro, deepseek-flash: DeepSeek's own short name for V4.1 Flash), and the earlier "v4-pro" rule
OFF_BY_DEFAULT = re.compile(r"deepseek[\w.\- ]*v4[\w.\- ]*(?:pro|flash)|deepseek[-_ ]flash|v4[-_ ]pro", re.I)
CHEAP_JOBS = ("chat", "translate", "translator", "title", "titles", "recall", "summary", "compact", "compactor",
              "standup", "namer")
CHEAP_PICKS = ("glm 5.3", "gemini")  # GLM-5.3 first, then a Gemini Flash (only names with "flash")
STRONG_PICK = "claude opus 5.5"
FREE_TYPES = ("scripted", "scripted_images", "scripted_sound")
WHY = ("DeepSeek is switched off by default (your choice, 29 November 2026). Turn it back on in Models if you "
       "need it.")


class SwitchedOff(ValueError):
    """Every model for a job is switched off: plain words saying what to do."""


def _norm(ref: Any) -> str:
    return str(ref or "").strip().lower()


def default_off(ref: Any) -> bool:
    """Off unless the owner turned it on: DeepSeek V4 Pro and V4 Flash on any service."""
    return bool(OFF_BY_DEFAULT.search(str(ref or "")))


def settings(cfg: Any) -> dict[str, list[str]]:
    """The owner's taps: {on: [...], off: [...]} (lower case)."""
    raw = dict(((getattr(cfg, "sections", None) or {}).get(SECTION)) or {})
    return {k: sorted({_norm(x) for x in (raw.get(k) or []) if _norm(x)}) for k in ("on", "off")}


def _free(cfg: Any, ref: Any) -> bool:
    pid = str(getattr(ref, "provider", None) or str(ref).partition("/")[0])
    spec = (getattr(cfg, "providers", None) or {}).get(pid)
    if spec is not None:
        return str((spec or {}).get("type") or "") in FREE_TYPES
    inst = (getattr(cfg, "_instances", None) or {}).get(pid)
    return inst is not None and type(inst).__name__.startswith("Scripted")


def is_off(ref: Any, cfg: Any = None, switch: dict[str, Any] | None = None) -> bool:
    """Is this model switched off now? The owner's taps first, then the default. Test models never are."""
    if cfg is not None and _free(cfg, ref):
        return False
    s = switch if switch is not None else (settings(cfg) if cfg is not None else {"on": [], "off": []})
    r = _norm(ref)
    if r in (s.get("on") or []):
        return False
    if r in (s.get("off") or []):
        return True
    return default_off(r)


# -- what to use instead ------------------------------------------------------------------------------------------
_TEMPLATE: list[str] = []


def _template_refs() -> list[str]:
    """The recommended setup's models (read once)."""
    if not _TEMPLATE:
        from ..recommended import template_raw

        tpl = template_raw()
        specs = list((tpl.get("roles") or {}).values())
        for p in (tpl.get("profiles") or {}).values():
            specs += list(((p or {}).get("roles") or {}).values())
        for r in specs:
            _TEMPLATE.extend(str(m) for m in [(r or {}).get("model"), *((r or {}).get("fallback") or [])] if m)
    return _TEMPLATE


def _known(cfg: Any) -> list[str]:
    """Every chat model the harness knows (the jobs, the sets and the recommended setup), as routing.view lists
    them (not through it: the Models page asks this module)."""
    providers = getattr(cfg, "providers", None) or {}
    refs = [str(m) for r in (getattr(cfg, "roles", None) or {}).values() for m in r.models]
    for p in (getattr(cfg, "profiles", None) or {}).values():
        for r in ((p or {}).get("roles") or {}).values():
            refs += [str(m) for m in [(r or {}).get("model"), *((r or {}).get("fallback") or [])] if m]
    refs += _template_refs()
    return sorted({m for m in refs if m.split("/", 1)[0] in providers})


def _usable(cfg: Any, ref: Any) -> bool:
    from .. import keyhealth

    try:
        return keyhealth.usable(cfg, str(ref).partition("/")[0])
    except Exception:  # noqa: BLE001
        return False


def _price(cfg: Any, ref: Any) -> float | None:
    """Dollars for a thousand tokens read and a thousand written (None: no price known)."""
    from ..providers.base import Usage
    from .config import ModelRef

    try:
        r = ref if isinstance(ref, ModelRef) else ModelRef.parse(str(ref))
        return cfg.cost(r, Usage(input_tokens=1000, output_tokens=1000))
    except Exception:  # noqa: BLE001
        return None


def _cheap_job(role: str | None) -> bool:
    return bool(role) and str(role).lower() in CHEAP_JOBS


def _identity(ref: Any) -> str:
    from .. import keyhealth

    return keyhealth.identity(ref)


def candidates(cfg: Any, role: str | None = None, avoid: tuple[str, ...] = ()) -> list[Any]:
    """The on models with a working key that could do a chat job, best for ``role`` first."""
    from .config import ModelRef
    from .onlymodels import job_kind

    out = []
    for text in _known(cfg):
        if _norm(text) in avoid or is_off(text, cfg):
            continue
        try:
            ref = ModelRef.parse(text)
        except ValueError:
            continue
        if job_kind(cfg, ref) == "chat" and _usable(cfg, ref):
            out.append(ref)

    def rank(ref: Any) -> tuple:
        ident = _identity(ref)
        if _cheap_job(role):
            pick = next((i for i, p in enumerate(CHEAP_PICKS) if p in ident and (p != "gemini" or "flash" in ident)),
                        len(CHEAP_PICKS))
        else:
            pick = 0 if STRONG_PICK in ident else 1
        price = _price(cfg, ref)
        from .. import keyhealth

        return (pick, price is None, price or 0.0, keyhealth.route_rank(ref), str(ref))

    return sorted(out, key=rank)


def instead(cfg: Any, ref: Any, role: str | None = None) -> Any:
    """``ref`` when it is on; otherwise the job's next model that is on, else the best on model for the job."""
    if not is_off(ref, cfg):
        return ref
    spec = (getattr(cfg, "roles", None) or {}).get(role) if role else None
    for m in (getattr(spec, "models", None) or []):
        if str(m) != str(ref) and not is_off(m, cfg):
            return m
    got = candidates(cfg, role, avoid=(_norm(ref),))
    if got:
        return got[0]
    raise SwitchedOff(f"{ref} is switched off, and no other model is on for this job. Turn a model on in Models "
                      "(DeepSeek is off by default), then try again.")


def keep_on(cfg: Any, models: list[Any], role: str | None = None) -> list[Any]:
    """A job's models with the switched-off ones taken out; when none is left, the best on model instead."""
    on = [m for m in models if not is_off(m, cfg)]
    if on or not models:
        return on
    try:
        return [instead(cfg, models[0], role)]
    except SwitchedOff:
        return []


# -- the Models page -------------------------------------------------------------------------------------------------
def _money_words(old: float | None, new: float | None) -> str:
    if old is None or new is None:
        return "The price difference isn't known yet."
    if abs(new - old) < 1e-9:
        return "It costs about the same."
    times = (new / old) if old else None
    if new > old:
        return (f"It costs more: about {times:.0f} times as much." if times and times >= 2
                else f"It costs a little more (about {round((new / old - 1) * 100) if old else 0}% more).")
    return (f"It costs less: about {old / new:.0f} times cheaper." if new and old / new >= 2
            else f"It costs a little less (about {round((1 - new / old) * 100)}% less).")


def moves(cfg: Any) -> list[dict[str, Any]]:
    """The jobs whose first model is switched off: [{role, from, to, words}] in plain words."""
    from ..routing import job_name, model_label

    out = []
    providers = dict(getattr(cfg, "providers", None) or {})
    for role in (getattr(cfg, "roles", None) or {}).values():
        if getattr(role, "kind", "chat") != "chat" or not role.models or not is_off(role.models[0], cfg):
            continue
        first = role.models[0]
        try:
            to = instead(cfg, first, role.name)
        except SwitchedOff:
            to = None
        if to is None:
            words = (f"{job_name(role.name)}: {model_label(str(first), providers)} is switched off and nothing else "
                     "is on for this job. Turn a model on.")
        else:
            words = (f"{job_name(role.name)} uses {model_label(str(to), providers)} instead of "
                     f"{model_label(str(first), providers)}. {_money_words(_price(cfg, first), _price(cfg, to))}")
        out.append({"role": role.name, "from": str(first), "to": str(to) if to else "", "words": words})
    return out


def listing(cfg: Any) -> list[dict[str, Any]]:
    """Every chat model the harness knows with its switch: [{ref, on, default_off}]."""
    out = []
    for text in _known(cfg):
        if _free(cfg, text):
            continue
        out.append({"ref": text, "on": not is_off(text, cfg), "default_off": default_off(text)})
    return out


def set_switch(harness_path: str | Path, ref: str, on: bool) -> dict[str, list[str]]:
    """One tap on the Models page: this model on or off (kept in custom.yaml, shared with the phone)."""
    from .config import ModelRef, load_custom, save_custom

    ModelRef.parse(str(ref).strip())
    r = _norm(ref)
    path = Path(harness_path)
    custom = load_custom(path)
    sw = dict(custom.get(SECTION) or {})
    have_on = {_norm(x) for x in sw.get("on") or []} - {r}
    have_off = {_norm(x) for x in sw.get("off") or []} - {r}
    if on and default_off(r):
        have_on.add(r)
    elif not on and not default_off(r):
        have_off.add(r)
    custom[SECTION] = {"on": sorted(have_on), "off": sorted(have_off)}
    save_custom(path, custom)
    return custom[SECTION]


def clean(value: Any) -> dict[str, list[str]] | None:
    """The switch as the shared settings carry it ({on, off}, lower-case ids), or None when it isn't one."""
    if not isinstance(value, dict):
        return None
    return {k: sorted({_norm(x) for x in (value.get(k) or []) if isinstance(x, str) and "/" in x})
            for k in ("on", "off")}
