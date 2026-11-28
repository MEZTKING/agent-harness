"""Example pictures on choice cards (1.6.1; the owner: "examples images should be made if it isnt already as an
option", and on the look card: "im not sure what these can look like").

* :func:`visual` — a cheap rule: a plan choice is "visual" when its question or options are about how something
  looks (2D or 3D, the art style, the world's size, the layout, the screens…); saving, yes/no and money choices
  aren't. No model is asked.
* :func:`wanted` — the items a project's open cards would show a picture for, each ``{key, prompt, ask, option}``.
  The prompt is built here from the option's own words and the project's goal (never a model's address or text
  about where to fetch something).
* :func:`make` — the missing ones, made by a specialised image model (the project's picture job, Retro Diffusion
  for a pixel-art project when there is one), priced first (:func:`price`), counted in the project's spend (and so
  in the day's allowance), kept in ``.harness/look/examples/<key>.png``: made once per option.
* :func:`pictures` — the kept pictures as ``data:`` addresses for the cards (desktop and phone; they never load a
  picture from elsewhere).
* The switch: the project's ``example_pictures`` (on for games and apps from the wizard; off otherwise). Off, a
  card offers "Show example pictures" with the price.

Pictures are never drawn in code: only an image model makes them.
"""

from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path
from typing import Any

EXAMPLES = Path("look") / "examples"  # under .harness/
MAX_AUTO_USD = 0.30  # made by themselves (the switch on) only while they cost at most this for the plan
VISUAL = re.compile(r"\b(2d|3d|look|looks|style|art|artwork|colou?rs?|palette|theme|layout|screen|screens|menu|"
                    r"world|map|maps|size|big|small|large|tiny|view|camera|perspective|top[- ]down|side[- ]on|"
                    r"isometric|pixel|cartoon|realistic|cosy|cozy|dark|bright|farm|village|town|city|forest|"
                    r"character|characters|hero|sprite|sprites|ui|interface|font|logo|icon|icons|picture|"
                    r"scene|level|levels|room|house|shop|garden|landscape|weather|season|seasons)\b", re.I)
TEXT_ONLY = re.compile(r"\b(save|saving|saves|login|log in|account|price|prices|pay|payment|money|budget|cost|"
                       r"database|backup|privacy|licen[cs]e|test|tests|language|languages|notify|notification|"
                       r"email|password|sync|offline|online|multiplayer|leaderboard|analytics)\b", re.I)
YES_NO = re.compile(r"^\s*(yes|no|maybe|later|none|skip|not now|either)\b", re.I)


def visual(question: str, labels: list[str]) -> bool:
    """Is this choice about how something looks? (A cheap rule; no model is asked.)"""
    words = " ".join([question, *labels])
    if TEXT_ONLY.search(question) or not VISUAL.search(words):
        return False
    real = [x for x in labels if x.strip() and not YES_NO.match(x)]
    return len(real) >= 2


def key_of(*parts: str) -> str:
    return "ex-" + hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:16]


def _prompt(goal: str, question: str, label: str, detail: str = "", pixel: bool = False) -> str:
    style = "pixel art, " if pixel else ""
    words = " ".join(f"{label}. {detail}".split())[:300]
    return (f"{style}an example picture for a project: {' '.join(goal.split())[:200]}. The choice: "
            f"{' '.join(question.split())[:200]} This option: {words}. A clear, simple illustration of how it "
            "would look. No words, no letters, no logos.")


def _pixel(orch) -> bool:
    try:
        kind = (orch.project.meta().get("kind") or {}).get("id") or ""
        goal = " ".join(orch.project.meta().get("goals") or [])
    except Exception:  # noqa: BLE001
        kind, goal = "", ""
    return bool(re.search(r"pixel", f"{kind} {goal}", re.I))


def wanted(orch, doc: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """What the open cards would show a picture for: the visual choices' options and the look's directions."""
    doc = doc if doc is not None else (orch.project.plan_doc() or {})
    if not doc:
        return []
    goal = str(doc.get("goal") or "")
    pixel = _pixel(orch)
    out: list[dict[str, Any]] = []
    for d in doc.get("decisions") or []:
        opts = d.get("options") or []
        if d.get("chosen") or not visual(str(d.get("question") or ""), [str(o.get("label") or "") for o in opts]):
            continue
        for o in opts:
            key = key_of("decision", str(d.get("question")), str(o.get("label")), str(o.get("detail") or ""))
            out.append({"key": key, "ask": f"choose:{d['id']}", "option": o["id"],
                        "prompt": _prompt(goal, str(d.get("question")), str(o.get("label")), str(o.get("detail") or ""), pixel)})
    for q in doc.get("questions") or []:
        opts = q.get("options") or []
        if q.get("answer") or not visual(str(q.get("text") or ""), [str(o.get("label") or "") for o in opts]):
            continue
        for o in opts:
            key = key_of("question", str(q.get("text")), str(o.get("label")), str(o.get("detail") or ""))
            out.append({"key": key, "ask": f"answer:{q['id']}", "option": o["id"],
                        "prompt": _prompt(goal, str(q.get("text")), str(o.get("label")), str(o.get("detail") or ""), pixel)})
    look = doc.get("look") or {}
    have = set((look.get("pictures") or {}).keys())
    for dr in look.get("directions") or []:
        if dr.get("id") in have:
            continue  # the designer's own mock-up is there
        words = ", ".join(str(dr[k]) for k in ("name", "mood", "summary", "type", "layout", "fonts")
                          if isinstance(dr.get(k), str) and dr.get(k))
        out.append({"key": f"look-{dr['id']}", "ask": "look", "option": dr["id"], "look": dr["id"],
                    "prompt": (("pixel art, " if pixel else "") + "a mock-up of the main screen of this app: "
                               f"{' '.join(goal.split())[:200]}. In this look: {words[:300]}. Clean, readable, "
                               "no real brand names, no logos.")})
    return out


def _dir(orch) -> Path:
    return orch.project.dir / EXAMPLES


def have(orch, key: str) -> Path | None:
    p = _dir(orch) / f"{key}.png"
    return p if p.is_file() else None


def image_ref(orch):
    """The model that makes them: Retro Diffusion for a pixel-art project when there is one, else the project's
    first picture job; None when there's none."""
    roles = [r for r in orch.cfg.roles.values() if r.kind == "image" and r.models]
    if not roles:
        return None
    if _pixel(orch):
        for r in roles:
            for m in r.models:
                if str((orch.cfg.providers.get(m.provider) or {}).get("type") or "") == "retrodiffusion":
                    return m, r
    return roles[0].models[0], roles[0]


def price(orch, n: int) -> float | None:
    got = image_ref(orch)
    if got is None or n <= 0:
        return 0.0 if n <= 0 else None
    from .imageprice import per_image

    one = per_image(orch.cfg, got[0], charges={})
    return None if one is None else round(one * n, 4)


def missing(orch, doc: dict[str, Any] | None = None, ask: str = "") -> list[dict[str, Any]]:
    return [w for w in wanted(orch, doc) if not have(orch, w["key"]) and (not ask or w["ask"] == ask)]


def switch_on(orch) -> bool:
    return orch.project.meta().get("example_pictures") is True


def make(orch, items: list[dict[str, Any]]) -> dict[str, Any]:
    """Make each missing picture once; counted in the project's spend. Returns {made, failed, usd}."""
    got = image_ref(orch)
    if got is None:
        return {"made": 0, "failed": len(items), "usd": 0.0, "why": "No picture model is set up: add one in Models."}
    ref, role = got
    from ..providers.base import ProviderError

    provider = orch.cfg.provider(ref.provider)
    made, failed, usd = 0, 0, 0.0
    _dir(orch).mkdir(parents=True, exist_ok=True)
    for w in items:
        if have(orch, w["key"]):
            continue
        opts = {**(role.options or {}), "aspect_ratio": "4:3"} if "aspect_ratio" in (role.options or {}) else dict(role.options or {})
        try:
            orch.budget.check()
            data, ext, usage = provider.generate(ref.model, w["prompt"], opts)
        except ProviderError:
            failed += 1
            continue
        from .imageprice import per_image

        cost = getattr(usage, "cost_usd", None) if usage is not None else None
        if cost is None:
            cost = per_image(orch.cfg, ref, charges={})
        if cost is None and usage is not None:
            cost = orch.cfg.cost(ref, usage)
        orch.budget.charge(cost, ref=ref, usage=usage, role=role.name)
        orch._save_spend()
        usd += cost or 0.0
        (_dir(orch) / f"{w['key']}.png").write_bytes(data)
        made += 1
    return {"made": made, "failed": failed, "usd": round(usd, 4)}


def auto(orch) -> None:
    """After a plan: with the switch on, the missing pictures are made while they cost little (never fails a run)."""
    try:
        if not switch_on(orch):
            return
        items = missing(orch)
        usd = price(orch, len(items))
        if items and usd is not None and usd <= MAX_AUTO_USD:
            make(orch, items)
    except Exception as e:  # noqa: BLE001 - a picture never stops a plan
        orch.emit("examples_note", {"note": f"example pictures weren't made ({type(e).__name__})"})


def pictures(orch) -> dict[str, str]:
    """Every kept example picture as a data: address, by key (and by look id for a look's own stand-in)."""
    out: dict[str, str] = {}
    d = _dir(orch)
    if not d.is_dir():
        return out
    for p in d.glob("*.png"):
        url = "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode("ascii")
        out[p.stem] = url
        if p.stem.startswith("look-"):
            out.setdefault(p.stem[5:], url)
    return out


def decorate(orch, ask: dict[str, Any], doc: dict[str, Any] | None = None) -> dict[str, Any]:
    """A card with its options' example pictures (``picture``: the key the cards look up), and, when some are
    missing, ``examples_offer`` {count, usd, words} for its "Show example pictures" button."""
    items = [w for w in wanted(orch, doc) if w["ask"] == ask["id"]]
    if not items:
        return ask
    by_opt = {w["option"]: w for w in items}
    for o in ask.get("options") or []:
        w = by_opt.get(o["id"])
        if w and not o.get("picture"):
            o["picture"] = w.get("look") or w["key"]
    ask["pictures"] = True
    need = [w for w in items if not have(orch, w["key"])]
    if need:
        usd = price(orch, len(need))
        ask["examples_offer"] = {"count": len(need), "usd": usd,
                                 "words": (f"Show me the looks (about ${usd:.2f})" if ask["id"] == "look" else
                                           f"Show example pictures (about ${usd:.2f})") if usd is not None else
                                 ("Show me the looks" if ask["id"] == "look" else "Show example pictures")}
    return ask
