"""Only some models for a whole project (owner, 28 November 2026: "Make an option to use only a select amount of
models for that chat, so if you want to use only a particular AI model to make a whole project you can").

The project setting ``models_allowed`` lists exact model ids (``deepseek/deepseek-v4-flash``); empty means any.
``makers.allowed`` checks it, so every stage that asks ``_may_use`` (the router, rivals, the council, the panel,
recall, the chat, translation, the lab) keeps to it. Here:

* ``models_for``: one job's models under the list. The job's own models that are on the list, else the listed
  models in the owner's order that can do that kind of job (chat, pictures, sound), else the owner's exception
  for that job (``models_extra``: a model id, or ``skip``).
* ``settle``: every job of a config so (``RepoStage._settle_cfg`` and ``KindStage._kind_cfg`` call it, so a
  kind's own jobs keep to it too; the estimate and the money gate price what is left).
* ``needs``: the jobs the plan still needs that none of the chosen models can do: pictures, sound, and looking
  at the app's pictures. ``ask`` turns each into a card (``only_models``) with two answers, "Let pictures use X"
  (an exception for that job alone) or "Skip pictures"; never a silent switch. ``before_run`` waits on the
  pictures and sound cards (their tasks can't be done without an answer); the looking card doesn't stop a run.
* ``preset``: "Only this model for the whole project", one tap; ``view``: the picker's list (the models the
  harness knows, with their prices).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import makers, modelswitch
from . import projectsettings as ps

CHAT_TYPES = ("anthropic", "openai_compat", "scripted", "cli", "plugin")
IMAGE_TYPES = ("openai_images", "chat_images", "retrodiffusion", "scripted_images")
SOUND_TYPES = ("elevenlabs_sound", "stable_audio", "voicestudio", "scripted_sound")
SEE = "see"  # the job of looking at the app's pictures (proof.py); its exception is kept in models_extra too
SKIP = "skip"
JOB_WORDS = {"image": "pictures", "sound": "sound", SEE: "looking at the app's pictures"}


# -- the list ------------------------------------------------------------------------------------------------------
def chosen(values: dict[str, Any] | None) -> list[str]:
    """``models_allowed`` as the owner wrote it (their case and order)."""
    raw = (values or {}).get("models_allowed") or []
    if isinstance(raw, str):
        raw = [raw]
    out: list[str] = []
    for x in raw:
        x = str(x).strip()
        if x and x.lower() not in [o.lower() for o in out]:
            out.append(x)
    return out


def _ref(cfg: Any, text: str):
    from .config import ModelRef

    try:
        ref = ModelRef.parse(str(text).strip())
    except ValueError:
        return None
    known = ref.provider in (getattr(cfg, "providers", None) or {}) or ref.provider in (getattr(cfg, "_instances", None) or {})
    return ref if known else None


def job_kind(cfg: Any, ref: Any) -> str:
    """What a model can do, from its service: "chat", "image", "sound" or "" (not known)."""
    pid = getattr(ref, "provider", None) or str(ref).partition("/")[0]
    inst = (getattr(cfg, "_instances", None) or {}).get(pid)
    if inst is not None:
        from ..providers.base import ImageProvider, Provider, SoundProvider

        if isinstance(inst, ImageProvider):
            return "image"
        if isinstance(inst, SoundProvider):
            return "sound"
        if isinstance(inst, Provider):
            return "chat"
    kind = str(((getattr(cfg, "providers", None) or {}).get(pid) or {}).get("type") or "")
    if kind in IMAGE_TYPES:
        return "image"
    if kind in SOUND_TYPES:
        return "sound"
    if kind in CHAT_TYPES:
        return "chat"
    return ""


def sees(cfg: Any, ref: Any) -> bool:
    from .. import attachments

    try:
        return job_kind(cfg, ref) == "chat" and attachments.can_see(cfg, str(ref))
    except Exception:  # noqa: BLE001
        return False


def listed(cfg: Any, values: dict[str, Any] | None, kind: str = "chat") -> list:
    """The chosen models this computer can use for ``kind`` of job, in the owner's order."""
    out = []
    for text in chosen(values):
        ref = _ref(cfg, text)
        if ref is not None and makers.allowed(values, ref) and job_kind(cfg, ref) == kind:
            out.append(ref)
    return out


def models_for(cfg: Any, values: dict[str, Any] | None, role: Any) -> list:
    """One job's models under the project's lists (see the module's notes). Without ``models_allowed`` this is the
    job's own models the services and makers lists allow, exactly as before."""
    own = [m for m in role.models if makers.allowed(values, m)]
    if own or not chosen(values):
        return own
    got = listed(cfg, values, role.kind)
    if got:
        return got
    ex = makers.extra(values, role.name)
    if ex and ex.lower() != SKIP:
        ref = _ref(cfg, ex)
        if ref is not None:
            return [ref]
    return []


def settle(cfg: Any, values: dict[str, Any] | None) -> Any:
    """Every job of ``cfg`` (a copy of its own: ``variant`` first) kept to the project's chosen models, in place.
    Unchanged when the project has no ``models_allowed``."""
    if not chosen(values):
        return cfg
    for role in cfg.roles.values():
        role.models = models_for(cfg, values, role)
        if (role.kind == "chat" and role.models and "claude-opus" in str(role.models[0]).lower().replace(" ", "-")
                and not role.options.get("effort")):
            role.options = {**role.options, "effort": "medium"}  # the owner's default for Opus (1.6.1)
    see = makers.extra(values, SEE)
    if see and see.lower() != SKIP and _ref(cfg, see) is not None:  # the owner let one model look at pictures
        cfg.sections = {**(cfg.sections or {}), "onlymodels": {SEE: see}}
    return cfg


def seeing_extra(cfg: Any) -> Any:
    """The model the owner let look at the app's pictures (proof.py asks when no chosen model can see)."""
    from .config import section

    return _ref(cfg, str(section(cfg, "onlymodels").get(SEE) or ""))


# -- what the plan still needs ------------------------------------------------------------------------------------
def _values(orch) -> dict[str, Any] | None:
    try:
        st = orch.project_settings()
    except Exception:  # noqa: BLE001
        return None
    return None if st.errors else st.values


def _usual(orch, name: str) -> Any:
    """The model a job would have used without the list: its own first model the services and makers allow."""
    values = _values(orch) or {}
    loose = {k: v for k, v in values.items() if k not in ("models_allowed", "models_extra")}
    try:
        base = orch._kind_cfg(orch.base_cfg.for_profile(orch.profile()), settle=False)
    except Exception:  # noqa: BLE001
        base = orch.base_cfg
    if name == SEE:
        roles = [base.roles.get("proof"), base.roles.get(base.reviewer_role or "")]
        for r in [x for x in roles if x is not None]:
            for m in r.models:
                if makers.allowed(loose, m) and sees(base, m):
                    return m
        for r in base.roles.values():
            for m in r.models:
                if makers.allowed(loose, m) and sees(base, m):
                    return m
        return None
    role = base.roles.get(name)
    return next((m for m in (role.models if role else []) if makers.allowed(loose, m)), None)


def needs(orch) -> list[dict[str, Any]]:
    """Each job the plan still needs that none of the chosen models can do and the owner hasn't answered for:
    ``{job, kind, words, tasks, usual, blocks}``. Empty without ``models_allowed``."""
    values = _values(orch)
    if not values or not chosen(values):
        return []
    try:
        tasks = [t for t in orch.project.tasks() if t.status == "pending"]
    except Exception:  # noqa: BLE001
        return []
    out = []
    by_role: dict[str, list[str]] = {}
    for t in tasks:
        role = orch.cfg.roles.get(t.role)
        if role is not None and role.kind in ("image", "sound") and not role.models:
            by_role.setdefault(t.role, []).append(t.id)
    for name, ids in by_role.items():
        if makers.extra(values, name):
            continue  # answered: allowed (the model is gone from this computer: _require_models says so) or skipped
        kind = orch.cfg.roles[name].kind
        usual = _usual(orch, name)
        out.append({"job": name, "kind": kind, "words": JOB_WORDS[kind], "tasks": ids, "usual": str(usual or ""),
                    "blocks": True})
    if not makers.extra(values, SEE) and seeing_extra(orch.cfg) is None:
        try:
            screens = bool(orch._shots_wanted())
        except Exception:  # noqa: BLE001
            screens = False
        chat_tasks = [t.id for t in tasks if (orch.cfg.roles.get(t.role) is not None
                                               and orch.cfg.roles[t.role].kind == "chat")]
        can_see = any(sees(orch.cfg, m) for r in orch.cfg.roles.values() for m in r.models)
        if screens and chat_tasks and not can_see:
            usual = _usual(orch, SEE)
            if usual is not None:
                out.append({"job": SEE, "kind": SEE, "words": JOB_WORDS[SEE], "tasks": chat_tasks,
                            "usual": str(usual), "blocks": False})
    return out


def _names(values: dict[str, Any] | None) -> str:
    names = chosen(values)
    return names[0] if len(names) == 1 else ", ".join(names)


def ask(orch) -> list[dict[str, Any]]:
    """One card a job that none of the chosen models can do."""
    from ..asks import _ask

    values = _values(orch)
    out = []
    for n in needs(orch):
        what, usual = n["words"], n["usual"]
        if n["kind"] == SEE:
            question = (f"None of the models this project uses ({_names(values)}) can see pictures, so the app's "
                        "screens won't be looked at after each task.")
            opts = [{"id": "allow", "label": f"Let {usual} look at the pictures",
                     "description": "Only for looking at the app's pictures. Everything else stays as you chose."},
                    {"id": "skip", "label": "Don't look at the pictures",
                     "description": "Tasks are still checked by reading the code and running the tests."}]
        else:
            count = len(n["tasks"])
            question = (f"This project only uses {_names(values)}, which can't make {what}. "
                        f"{count} task{'s' if count != 1 else ''} need{'s' if count == 1 else ''} {what}.")
            opts = ([{"id": "allow", "label": f"Let {what} use {usual}",
                      "description": f"Only for {what}. Everything else stays as you chose."}] if usual else []) + [
                {"id": "skip", "label": f"Skip {what}",
                 "description": f"Those tasks are left out; the rest is built without {what}."}]
        a = _ask(f"only_models:{n['job']}", "only_models", "Models", question, opts,
                 recommended="allow" if usual else "skip",
                 detail="You chose which models this project uses in its Settings (Which AI models).",
                 source={"only_models": n["job"], "usual": usual, "models": chosen(values)})
        a["allow_other"] = False
        out.append(a)
    return out


def apply(orch, ask_: dict[str, Any], picked: list[str] | None, other: str = "") -> dict[str, Any]:
    """The owner's answer: an exception for that job alone, or its tasks left out."""
    src = ask_.get("source") or {}
    job, usual = str(src.get("only_models") or ""), str(src.get("usual") or "")
    choice = (picked or ["skip"])[0]
    values = _values(orch) or {}
    extra = dict(values.get("models_extra") or {})
    what = JOB_WORDS.get(job) or JOB_WORDS.get((orch.cfg.roles.get(job).kind if orch.cfg.roles.get(job) else ""), job)
    if choice == "allow" and usual:
        extra[job] = usual
        reply = f"{what[:1].upper()}{what[1:]} may use {usual}. Everything else keeps to the models you chose."
    else:
        extra[job] = SKIP
        reply = f"{what[:1].upper()}{what[1:]} left out."
    ps.update(orch.project.root, {"models_extra": extra}, list(orch.base_cfg.profiles))
    resettle(orch)
    if extra[job] == SKIP and job != SEE:
        _skip_tasks(orch, job)
    orch._journal("note", f"Which models: {reply}")
    status = str(orch.project.meta().get("status") or "")
    then = "run" if job != SEE and status == "blocked" and orch.project.meta().get("pause") == "only_models" else None
    return {"reply": reply + (" Building carries on." if then else ""), "then": then}


def _skip_tasks(orch, job: str) -> None:
    for t in orch.project.tasks():
        if t.status == "pending" and t.role == job:
            orch.skip(t.id)
            tasks = orch.project.tasks()
            for x in tasks:
                if x.id == t.id:
                    x.summary = f"Left out: the owner chose to skip {JOB_WORDS.get(orch.cfg.roles[job].kind, job)}."
            orch.project.save_tasks(tasks)


def resettle(orch) -> None:
    """The project's config laid out again after its lists changed."""
    orch.cfg = orch._kind_cfg(orch._settle_cfg(orch.base_cfg.for_profile(orch.profile())))


def before_run(orch) -> str | None:
    """Before a run's first task: pictures or sound that none of the chosen models can make wait for the owner's
    card (None: carry on). A job the owner chose to skip has its tasks left out here."""
    values = _values(orch)
    if not values or not chosen(values):
        return None
    for t in list(orch.project.tasks()):
        role = orch.cfg.roles.get(t.role)
        if (t.status == "pending" and role is not None and not role.models
                and makers.extra(values, t.role).lower() == SKIP):
            _skip_tasks(orch, t.role)
    waiting = [n for n in needs(orch) if n["blocks"]]
    if not waiting:
        orch._resolved("only_models", note="every job has a model")
        return None
    what = " and ".join(sorted({n["words"] for n in waiting}))
    orch._set_status("blocked", pause="only_models")
    orch._attention("only_models", f"None of the models this project uses can make {what}: answer its card "
                                   "to let one model do just that, or skip it.")
    return "blocked"


# -- one tap, and the picker ----------------------------------------------------------------------------------------
def preset(root: str | Path, model: str | list[str] | None, profiles: list[str] | None = None) -> dict[str, Any]:
    """"Only this model for the whole project": ``models_allowed`` set to that one model (a list: those; None or
    empty: any model again, and the exceptions go with it)."""
    models = [model] if isinstance(model, str) else list(model or [])
    models = [str(m).strip() for m in models if str(m).strip()]
    for m in models:
        if "/" not in m:
            raise ValueError(f"{m!r} isn't a model id: write it as service/model, e.g. deepseek/deepseek-v4-flash")
    if not models:
        return ps.update(root, {"models_allowed": None, "models_extra": None}, profiles)
    return ps.update(root, {"models_allowed": models}, profiles)


def _price(cfg: Any, ref: Any) -> dict[str, Any]:
    from ..providers.base import Usage

    try:
        per_m_in = cfg.cost(ref, Usage(1_000_000, 0))
        per_m_out = cfg.cost(ref, Usage(0, 1_000_000))
    except Exception:  # noqa: BLE001
        per_m_in = per_m_out = None
    return {"input_per_m": per_m_in, "output_per_m": per_m_out}


def view(cfg: Any, root: str | Path | None = None) -> dict[str, Any]:
    """For the pickers (desktop, phone): ``{chosen, extra, choices: [{ref, label, kind, sees, input_per_m,
    output_per_m}], words}``. The choices are the models the harness knows (routing.view's list)."""
    from .. import routing

    values: dict[str, Any] = {}
    if root is not None:
        try:
            values = ps.load(Path(root), list(getattr(cfg, "profiles", {}) or {})).values
        except Exception:  # noqa: BLE001
            values = {}
    try:
        refs = [c["ref"] for c in routing.view(cfg)["choices"]]
    except Exception:  # noqa: BLE001
        refs = sorted({str(m) for r in cfg.roles.values() for m in r.models})
    for m in chosen(values):  # what the owner chose is always listed
        if m not in refs:
            refs.append(m)
    from .config import ModelRef

    choices = []
    for text in refs:
        try:
            ref = ModelRef.parse(text)
        except ValueError:
            continue
        choices.append({"ref": text, "label": routing.model_label(text, dict(cfg.providers)), "kind": job_kind(cfg, ref)
                        or "chat", "sees": sees(cfg, ref), "off": modelswitch.is_off(ref, cfg), **_price(cfg, ref)})
    names = chosen(values)
    words = ("Any model may work on it." if not names else
             f"Only {names[0]} works on it." if len(names) == 1 else f"Only these {len(names)} models work on it.")
    return {"chosen": names, "extra": dict(values.get("models_extra") or {}), "choices": choices, "words": words}
