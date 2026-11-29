"""The art checker (1.7.7): a model that can see looks at a finished picture with a checklist.

The owner, 29 November 2026, after the office art shipped with mistakes only they saw in the finished room (a working
loop drawn as a stack of frames, figures with their own desks, monitors facing the wrong way): "an AI art reviewer that
looks at the finished picture … as an art critic with a checklist … anything it flags is remade automatically, then
checked again; only once it passes do you get the Use it card; the same reviewer for anything visual the harness
builds".

* ``review(pictures, checklist, context, cfg)`` -> ``{ok, looked, findings: [{what, where, severity, piece?, fix?}],
  cost_usd, model, words, why?}``. Never raises. One call to the role ``art_critic`` (default Claude Opus 5.5 at medium
  effort, through Anthropic, OpenRouter or Openference, whichever has a working key; a refused key goes to the same
  model through another service, as the build does since 1.6.1). The pictures go as vision input; the answer is one
  ``submit_review`` call (a JSON schema), or strict JSON in the text. Priced before it is asked: a review that would
  cost more than its cap (``max_usd_per_review``) isn't asked for.
* ``checklist(name)``: the lists in ``checklists/*.json`` (office_room, app_screen, game_screen, look).
* ``after_task(orch, task, record)``: the app's or game's pictures after an approved task, looked at once; what it
  flags becomes one follow-up task for the builders (never a loop: a follow-up isn't followed up again).
* ``review_looks(orch, looks)``: the looks offered to the owner, looked at once; the notes are kept with the looks.

``ok`` is True when nothing it found is ``serious`` or ``worth_fixing`` (``minor`` notes don't hold anything up).
Settings in ``visual_review:`` (harness.yaml): ``enabled``, ``max_usd_per_review`` (0.50), ``max_pictures`` (6),
``max_px`` (1568), ``office_rounds`` (2). A project's ``visual_review`` setting (auto, on, off) wins for that project.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ..core.models import utcnow

CHECKLIST_DIR = Path(__file__).parent / "checklists"
ROLE = "art_critic"
SEVERITIES = ("serious", "worth_fixing", "minor")
BLOCKING = ("serious", "worth_fixing")
MAX_TOKENS = 3000
PICTURE_TOKENS_MAX = 1600  # a picture at the longest side allowed costs about this many input tokens
FALLBACK_PRICE = {"input": 5.0, "output": 25.0}  # an unpriced model is counted dear, never as free
STATE_FILE = Path(".harness") / "visual-review.json"
# the same model through each kind of service: (how to know the service, the model's name there)
OPUS_ROUTES = (("anthropic", "claude-opus-5-5"), ("openrouter.ai", "anthropic/claude-opus-5.5"),
               ("openference", "Claude Opus 5.5"))
SYSTEM = ("You are a strict art critic for finished pictures: game art, app screens and design mock-ups. Look at the "
          "whole picture the way the person who asked for it will, and check every line of the checklist. Report only "
          "what you can really see; never guess. Write each finding in short, plain British English for someone who "
          "isn't an artist or a programmer. Then call submit_review once (or answer with that JSON and nothing else).")


@dataclass
class Settings:
    enabled: bool = True
    max_usd_per_review: float = 0.50
    max_pictures: int = 6
    max_px: int = 1568
    office_rounds: int = 2

    @classmethod
    def from_config(cls, cfg: Any) -> "Settings":
        from .config import section

        raw = section(cfg, "visual_review") if cfg is not None else {}
        s = cls()
        try:
            s.enabled = bool(raw.get("enabled", True))
            s.max_usd_per_review = max(0.0, float(raw.get("max_usd_per_review", s.max_usd_per_review)))
            s.max_pictures = max(1, int(raw.get("max_pictures", s.max_pictures)))
            s.max_px = max(256, int(raw.get("max_px", s.max_px)))
            s.office_rounds = max(0, min(5, int(raw.get("office_rounds", s.office_rounds))))
        except (TypeError, ValueError):
            pass
        return s


# -- the checklists ----------------------------------------------------------------------------------------------
def checklists() -> dict[str, dict[str, Any]]:
    out = {}
    for p in sorted(CHECKLIST_DIR.glob("*.json")):
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict) and doc.get("items"):
            out[str(doc.get("id") or p.stem)] = doc
    return out


def checklist(name_or_doc: Any) -> dict[str, Any]:
    if isinstance(name_or_doc, dict):
        return name_or_doc
    doc = checklists().get(str(name_or_doc))
    if doc is None:
        raise ValueError(f"There's no checklist called {name_or_doc!r}; there are {', '.join(checklists())}.")
    return doc


def checklist_text(doc: dict[str, Any]) -> str:
    lines = [f"# Checklist: {doc.get('title') or doc.get('id')}", str(doc.get("about") or "")]
    for i, it in enumerate(doc.get("items") or [], 1):
        lines.append(f"{i}. [{it.get('id')}] {it.get('check')}")
    return "\n".join(x for x in lines if x) + "\n"


# -- who looks ---------------------------------------------------------------------------------------------------
def _route_model(spec: dict[str, Any]) -> str | None:
    kind, base = str(spec.get("type") or ""), str(spec.get("base_url") or "")
    if kind == "anthropic":
        return OPUS_ROUTES[0][1]
    if kind == "openai_compat":
        for mark, model in OPUS_ROUTES[1:]:
            if mark in base:
                return model
    return None


def critic_refs(cfg: Any, avoid_maker: str | None = None) -> list[Any]:
    """Who may look, best first: the ``art_critic`` role's own models when it is set up, else Claude Opus 5.5 through
    each service with a working key (direct first). A model made by ``avoid_maker`` (the picture's own maker) goes
    last. Only models that can see."""
    from .. import attachments, keyhealth
    from .config import ModelRef
    from .makers import maker

    roles = getattr(cfg, "roles", {}) or {}
    role = roles.get(ROLE)
    refs: list[Any] = list(role.models) if role is not None and role.kind == "chat" else []
    if not refs:
        for pid, spec in (getattr(cfg, "providers", None) or {}).items():
            model = _route_model(spec if isinstance(spec, dict) else {})
            if model:
                refs.append(ModelRef(pid, model))
        refs.sort(key=keyhealth.route_rank)
    out: list[Any] = []
    for ref in refs:
        swap = [ref]
        try:
            if keyhealth.refused(cfg, ref.provider):
                swap = keyhealth.same_model(cfg, ref)
            elif not keyhealth.usable(cfg, ref.provider):
                swap = []
        except Exception:  # noqa: BLE001 - no app home (tests): take it as it is
            swap = [ref]
        for r in swap:
            if str(r) not in {str(x) for x in out} and attachments.can_see(cfg, str(r)):
                out.append(r)
    if avoid_maker:
        out.sort(key=lambda r: maker(r) == avoid_maker.lower())
    return out


def _options(cfg: Any) -> dict[str, Any]:
    role = (getattr(cfg, "roles", {}) or {}).get(ROLE)
    opts = dict(role.options) if role is not None and role.options else {}
    opts.setdefault("effort", "medium")
    return opts


def price_of(cfg: Any, ref: Any) -> dict[str, float]:
    try:
        p = cfg.price_of(ref)
    except Exception:  # noqa: BLE001
        p = None
    return p or FALLBACK_PRICE


def _usd(price: dict[str, float], inp: int, out: int) -> float:
    return (inp * price.get("input", 0) + out * price.get("output", 0)) / 1_000_000


# -- the pictures ------------------------------------------------------------------------------------------------
def _mime_of(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:4] == b"GIF8":
        return "image/gif"
    return "image/png"


def _pictures(pictures: Any, max_px: int) -> list[tuple[str, str, bytes, int]]:
    """(label, mime, bytes, tokens) for each picture that can be read; a label for a bare path is its name."""
    from .. import attachments

    items = pictures if isinstance(pictures, (list, tuple)) else [pictures]
    out = []
    for i, it in enumerate(items, 1):
        label, src = (it if isinstance(it, tuple) else (None, it))
        try:
            data = src if isinstance(src, (bytes, bytearray)) else Path(src).read_bytes()
        except OSError:
            continue
        data = bytes(data)
        mime = _mime_of(data)
        data, mime = attachments.shrink(data, mime, max_px)
        w, h = attachments.image_size(data)
        tokens = min(PICTURE_TOKENS_MAX, max(100, (w * h) // 750)) if w and h else PICTURE_TOKENS_MAX
        out.append((str(label or (Path(src).name if not isinstance(src, (bytes, bytearray)) else f"picture {i}")),
                    mime, data, tokens))
    return out


SCHEMA = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean", "description": "true only when nothing on the checklist is wrong"},
        "summary": {"type": "string", "description": "one short plain sentence"},
        "findings": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "what": {"type": "string", "description": "what is wrong, in plain words"},
                "where": {"type": "string", "description": "where in the picture (e.g. 'second desk, top row')"},
                "severity": {"type": "string", "enum": list(SEVERITIES)},
                "check": {"type": "string", "description": "the checklist line's id"},
                "piece": {"type": "string", "description": "the id of the one piece at fault, when the context lists pieces"},
                "fix": {"type": "string", "description": "what would put it right, in a sentence"},
            },
            "required": ["what", "where", "severity"],
        }},
    },
    "required": ["ok", "findings"],
}


def prompt_text(doc: dict[str, Any], context: str, labels: list[str]) -> str:
    pics = "\n".join(f"- Picture {i}: {lab}" for i, lab in enumerate(labels, 1))
    return (checklist_text(doc) + (f"\n# What you are looking at\n{context.strip()}\n" if context.strip() else "")
            + f"\n# The pictures\n{pics}\n\n"
            "Check every line of the checklist against the pictures. For each thing that is wrong give: what (plain "
            "words), where (in the picture), severity (serious: anyone would notice; worth_fixing: looks off; minor: "
            "a small note), check (the line's id), piece (the id of the piece at fault, only when the context lists "
            "pieces and one piece is to blame) and fix (what would put it right). ok is true only when nothing is "
            "serious or worth_fixing. Call submit_review with ok, summary and findings.")


def _parse_text(text: str) -> dict[str, Any] | None:
    t = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", t, re.S)
    if m:
        t = m.group(1)
    if not t.startswith("{"):
        i, j = t.find("{"), t.rfind("}")
        if i < 0 or j <= i:
            return None
        t = t[i:j + 1]
    try:
        doc = json.loads(t)
    except ValueError:
        return None
    return doc if isinstance(doc, dict) else None


def _clean(args: dict[str, Any], pieces: set[str] | None) -> list[dict[str, Any]]:
    out = []
    for f in args.get("findings") or []:
        if not isinstance(f, dict) or not str(f.get("what") or "").strip():
            continue
        sev = str(f.get("severity") or "").strip().lower().replace(" ", "_")
        row = {"what": str(f["what"]).strip()[:300], "where": str(f.get("where") or "").strip()[:160],
               "severity": sev if sev in SEVERITIES else "worth_fixing"}
        if str(f.get("check") or "").strip():
            row["check"] = str(f["check"]).strip()[:40]
        piece = str(f.get("piece") or "").strip()
        if piece and (pieces is None or piece in pieces):
            row["piece"] = piece[:60]
        if str(f.get("fix") or "").strip():
            row["fix"] = str(f["fix"]).strip()[:300]
        out.append(row)
    return out[:20]


def words_for(res: dict[str, Any]) -> str:
    if not res.get("looked"):
        return res.get("words") or "Nobody checked the pictures."
    blocking = [f for f in res.get("findings") or [] if f["severity"] in BLOCKING]
    if not blocking:
        notes = len(res.get("findings") or [])
        return "The art checker found nothing wrong" + (f" ({notes} small note{'s' * (notes != 1)})." if notes else ".")
    return f"The art checker found {len(blocking)} thing{'s' * (len(blocking) != 1)} to fix."


def review(pictures: Any, checklist_name: Any, context: str = "", cfg: Any = None, *, budget: Any = None,
           max_usd: float | None = None, purse: Any = None, avoid_maker: str | None = None,
           pieces: set[str] | None = None, role_name: str = ROLE) -> dict[str, Any]:
    """One look at ``pictures`` (paths, bytes, or (label, path | bytes) pairs) against a checklist. Never raises.

    ``budget``: a project's budget (``check()`` before, ``charge(...)`` after, so the usage ledger counts it).
    ``purse``: anything with ``reserve(usd) -> token``, ``settle(token, usd, ref, usage)`` and ``release(token)``
    (the office's spend file). ``max_usd``: this review's cap (default ``max_usd_per_review``). ``pieces``: the ids a
    finding may name."""
    from .. import keyhealth
    from ..providers.base import Provider, ProviderError, ToolSpec

    s = Settings.from_config(cfg)
    out: dict[str, Any] = {"ok": None, "looked": False, "findings": [], "cost_usd": 0.0, "model": "", "at": utcnow()}
    try:
        doc = checklist(checklist_name)
    except ValueError as e:
        return {**out, "why": "no_checklist", "words": str(e)}
    out["checklist"] = doc.get("id")
    if not s.enabled:
        return {**out, "why": "off", "words": "The art checker is off."}
    pics = _pictures(pictures, s.max_px)[: s.max_pictures]
    if not pics:
        return {**out, "why": "no_pictures", "words": "There was no picture to look at."}
    refs = critic_refs(cfg, avoid_maker)
    if not refs:
        return {**out, "why": "no_model", "words": "Nobody checked the pictures: no model that can see has a key. "
                                                   "Add an Anthropic or OpenRouter key in Settings → Keys."}
    cap = s.max_usd_per_review if max_usd is None else min(float(max_usd), s.max_usd_per_review)
    prompt = prompt_text(doc, context, [p[0] for p in pics])
    inp = sum(p[3] for p in pics) + (len(prompt) + len(SYSTEM)) // 3 + 400
    if budget is not None:
        try:
            budget.check()
        except Exception:  # noqa: BLE001 - the run's money limit is reached: don't spend more
            return {**out, "why": "budget", "words": "Nobody checked the pictures: the money limit is reached."}
    spec = ToolSpec("submit_review", "Record what is wrong with the pictures, line by line of the checklist.", SCHEMA)
    tried: list[str] = []
    last = ""
    i = 0
    while i < len(refs):
        ref = refs[i]
        i += 1
        tried.append(str(ref))
        est = round(_usd(price_of(cfg, ref), inp, MAX_TOKENS), 6)
        if est > cap + 1e-9:
            last = f"too_dear:{est}"
            continue
        try:
            provider = cfg.provider(ref.provider)
        except Exception as e:  # noqa: BLE001 - set up wrongly: the next one
            last = str(e)[:200]
            continue
        if not isinstance(provider, Provider):
            continue
        token = None
        if purse is not None:
            try:
                token = purse.reserve(est)
            except Exception as e:  # noqa: BLE001 - the office's cap: not asked for
                return {**out, "why": "cap", "estimate_usd": est,
                        "words": f"Nobody checked the pictures: {e}"}
        from .. import attachments

        ptype = attachments.provider_type(cfg, str(ref))
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for n, (label, mime, data, _t) in enumerate(pics, 1):
            content.append({"type": "text", "text": f"Picture {n}: {label}"})
            content.append(attachments.picture_block(ptype, mime, data, label))
        try:
            resp = provider.chat(ref.model, SYSTEM, [{"role": "user", "content": content}], tools=[spec],
                                 max_tokens=MAX_TOKENS, options=_options(cfg))
        except ProviderError as e:
            if purse is not None and token is not None:
                purse.release(token)
            last = str(e)[:300]
            try:
                if keyhealth.is_refusal(e):  # the same model through another service next (1.6.1)
                    keyhealth.mark(cfg, ref.provider, e)
                    refs += [a for a in keyhealth.same_model(cfg, ref) if str(a) not in tried
                             and str(a) not in {str(r) for r in refs}]
            except Exception:  # noqa: BLE001 - bookkeeping
                pass
            continue
        except Exception as e:  # noqa: BLE001 - anything else: say so, never fail what asked
            if purse is not None and token is not None:
                purse.release(token)
            last = str(e)[:300]
            continue
        cost = None
        try:
            cost = cfg.cost(ref, resp.usage)
        except Exception:  # noqa: BLE001
            cost = None
        if cost is None:
            cost = _usd(price_of(cfg, ref), resp.usage.input_tokens + resp.usage.cache_read_tokens
                        + resp.usage.cache_write_tokens, resp.usage.output_tokens)
        if purse is not None and token is not None:
            try:
                purse.settle(token, cost, ref, resp.usage)
            except Exception:  # noqa: BLE001 - bookkeeping
                pass
        if budget is not None:
            try:
                budget.charge(cost, ref=ref, usage=resp.usage, role=role_name)
            except Exception:  # noqa: BLE001 - bookkeeping
                pass
        out.update(model=str(ref), cost_usd=round(cost, 6), pictures=len(pics), estimate_usd=est)
        call = next((c for c in resp.tool_calls if c.name == "submit_review"), None)
        args = call.arguments if call is not None else _parse_text(resp.text)
        if not isinstance(args, dict):
            return {**out, "why": "no_answer", "words": "The art checker gave no answer it could read."}
        out["looked"] = True
        out["findings"] = _clean(args, pieces)
        out["summary"] = str(args.get("summary") or "").strip()[:300]
        out["ok"] = not any(f["severity"] in BLOCKING for f in out["findings"])
        out["words"] = words_for(out)
        return out
    if last.startswith("too_dear:"):
        return {**out, "why": "too_dear", "estimate_usd": float(last.split(":", 1)[1]),
                "words": f"Nobody checked the pictures: looking would cost more than the ${cap:.2f} allowed."}
    return {**out, "why": "error", "error": last, "tried": tried,
            "words": "Nobody checked the pictures: the art checker didn't answer. It tries again next time."}


def estimate_usd(cfg: Any, pictures: int = 3) -> float:
    """What one review costs, about (for the estimate shown before a build): 0 when nobody can look."""
    refs = critic_refs(cfg)
    if not refs or not Settings.from_config(cfg).enabled:
        return 0.0
    inp = pictures * PICTURE_TOKENS_MAX + 1500
    return round(min(_usd(price_of(cfg, refs[0]), inp, MAX_TOKENS // 2), Settings.from_config(cfg).max_usd_per_review), 4)


def findings_lines(findings: list[dict[str, Any]], limit: int = 8) -> list[str]:
    """"The second desk (top row): the screen faces you, not the person. Fix: turn it round." One a finding."""
    out = []
    for f in findings[:limit]:
        line = (f"{f['where']}: " if f.get("where") else "") + f["what"]
        if f.get("fix"):
            line += f" Fix: {f['fix']}"
        out.append(line)
    return out


# -- a project's pictures (show it, the looks) --------------------------------------------------------------------
def wanted(orch) -> bool:
    """The project's ``visual_review`` (auto: on for apps and games with screens) and the harness's switch."""
    if not Settings.from_config(orch.cfg).enabled:
        return False
    try:
        st = orch.project_settings()
        choice = "auto" if st.errors else str(st.values.get("visual_review") or "auto")
    except Exception:  # noqa: BLE001
        choice = "auto"
    if choice == "off":
        return False
    if choice == "on":
        return True
    try:
        return bool(orch._shots_wanted())
    except Exception:  # noqa: BLE001
        return False


def _load_state(root: Path) -> dict[str, Any]:
    try:
        doc = json.loads((Path(root) / STATE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def _save_state(root: Path, doc: dict[str, Any]) -> None:
    p = Path(root) / STATE_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name("." + p.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)


def reviewed(root: Path) -> dict[str, Any]:
    """{task id: the review} for one project."""
    return dict(_load_state(root).get("tasks") or {})


FOLLOW_TITLE = "Fix what the art checker saw"


def after_task(orch, task, record: dict[str, Any] | None) -> dict[str, Any] | None:
    """The pictures of an approved task looked at once (app_screen, or game_screen for a game). What it flags becomes
    one follow-up task; a follow-up of the art checker's own is looked at but never followed up again."""
    from . import proof as prooflib

    if not record or not record.get("pictures") or not wanted(orch):
        return None
    root = orch.project.root
    state = _load_state(root)
    tasks = state.setdefault("tasks", {})
    if task.id in tasks:  # once per task
        return None
    d = prooflib.pictures_dir(root, record)
    files = [(f"{kind} picture", d / name) for kind, name in (record.get("pictures") or {}).items()
             if (d / name).is_file()]
    if not files:
        return None
    name = "game_screen" if record.get("game") else "app_screen"
    context = (f"The {'game' if name == 'game_screen' else 'app'} after the task “{task.title}”.\n"
               f"What the task was for: {(task.description or '')[:1500]}\n"
               f"How it is checked: {(getattr(task, 'acceptance', '') or '')[:600]}")
    res = review(files, name, context, orch.cfg, budget=orch.budget)
    row = {k: res.get(k) for k in ("ok", "looked", "findings", "cost_usd", "model", "words", "why", "at", "checklist")}
    follow = None
    blocking = [f for f in res.get("findings") or [] if f["severity"] in BLOCKING]
    if blocking and not task.title.startswith(FOLLOW_TITLE) and not str(task.id).startswith("V"):
        follow = _follow_task(orch, task, blocking)
        row["follow_up"] = follow
    tasks[task.id] = row
    _save_state(root, state)
    try:
        orch.emit("visual_review", {"task": task.id, "ok": res.get("ok"), "looked": res.get("looked"),
                                    "findings": len(res.get("findings") or []), "cost": res.get("cost_usd"),
                                    "model": res.get("model"), "follow_up": follow, "words": res.get("words")})
    except Exception:  # noqa: BLE001
        pass
    return row


def _follow_task(orch, task, findings: list[dict[str, Any]]) -> str | None:
    lines = "\n".join(f"- {x}" for x in findings_lines(findings))
    raw = [{"id": f"V{task.id}", "title": f"{FOLLOW_TITLE} after {task.id}", "role": task.role,
            "description": (f"After task {task.id} “{task.title}” a model that can see looked at the pictures of the "
                            f"screens and found these things to fix:\n{lines}\nFix them and change nothing else."),
            "acceptance": "Each thing listed is fixed in the pictures taken after this task; nothing else changes.",
            "depends_on": [task.id]}]
    existing = {t.id for t in orch.project.tasks()}
    n = 1
    while raw[0]["id"] in existing:
        n += 1
        raw[0]["id"] = f"V{task.id}-{n}"
    try:
        new = orch.add_tasks(raw, by="harness", why=f"the art checker after {task.id}", fix_of=task.id)
    except Exception as e:  # noqa: BLE001 - no more automatic tasks, or the cap: the notes stay
        try:
            orch.emit("visual_review", {"task": task.id, "error": str(e)[:300]})
        except Exception:  # noqa: BLE001
            pass
        return None
    return new[0].id if new else None


def review_looks(orch, looks: list[dict[str, Any]], pictures: dict[str, list[str]]) -> dict[str, Any] | None:
    """The looks offered to the owner, looked at once with the ``look`` checklist. The notes are kept with the looks
    (and go to the restyle task when one is chosen); nothing is made again by itself."""
    if not wanted(orch):
        return None
    base = orch.project.dir / "look"
    files = []
    for d in looks:
        for name in (pictures or {}).get(d["id"]) or []:
            if (base / name).is_file() and "phone" not in name:
                files.append((f"look {d['id']} “{d.get('name', '')}”", base / name))
                break
    if not files:
        return None
    context = "The looks offered to the owner to choose from:\n" + "\n".join(
        f"- {d['id']} “{d.get('name', '')}”: {d.get('mood', '')} {d.get('signature', '')}".strip() for d in looks)
    res = review(files, "look", context, orch.cfg, budget=orch.budget)
    row = {k: res.get(k) for k in ("ok", "looked", "findings", "cost_usd", "model", "words", "why", "at")}
    try:
        orch.emit("visual_review", {"looks": True, "ok": res.get("ok"), "looked": res.get("looked"),
                                    "findings": len(res.get("findings") or []), "cost": res.get("cost_usd"),
                                    "words": res.get("words")})
    except Exception:  # noqa: BLE001
        pass
    return row


class Purse:
    """A purse over callables (the office's reserve, settle and release)."""

    def __init__(self, reserve: Callable[[float], str], settle: Callable[..., None], release: Callable[[str], None]):
        self.reserve, self.settle, self.release = reserve, settle, release


__all__ = ["review", "checklist", "checklists", "critic_refs", "after_task", "review_looks", "Settings", "Purse",
           "estimate_usd", "findings_lines", "reviewed", "wanted"]
