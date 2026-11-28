"""Sound and music for a project, and the service that makes them (wave 9), as an API.

    GET  /api/sounds          ?path=<project> -> {sounds: [{task, title, file, kind, seconds, made, service,
                              usd, why, licence}], spent, cap, owner_cap, words, just_for_me, service}
                              Read only; the phone may call it (phone.PHONE_ROUTES).
    POST /api/sounds/again    {path, task, confirm?} -> without confirm: {confirm: true, question, usd} (nothing
                              spent); with confirm the sound is made again inside the cap: the same as GET.
    POST /api/sounds/project  {path, max_usd?, just_for_me?} -> the same as GET. The project's own sound figure
                              (never above the owner's) and whether it's "just for me".
    GET  /api/sounds/service  -> {service, services, here, cards: [{id, name, short, price, licence, buys, free,
                              pc_only, needs_key, key_env, has_key, docs, state?}]}; ``state`` for VoiceStudio:
                              {ok, speech, effects, why, where: on | off | pc_only}
    POST /api/sounds/service  {services: [ids], confirm?} (or the older {service: id}) -> without confirm a
                              question; with confirm it is kept in custom.yaml (the providers and the role
                              ``sounds``, tried in the order VoiceStudio, ElevenLabs, Stable Audio): the same as GET.
    POST /api/sounds/test     {service, confirm?} -> without confirm: {confirm: true, question, usd}; with confirm
                              one 1-second effect is made (VoiceStudio without its sound effects: one spoken
                              word): {ok, why, usd, audio: data address}.

The services, in the order they are tried (1.5.1): **VoiceStudio** on the owner's PC (free; effects and voices,
no music; reachable only on the PC itself: "on your PC only" on the phone or in a cloud session), **ElevenLabs**
(paid; effects, music and voices) and **Stable Audio** (paid, a flat price a clip). The $2 cap holds for the paid
ones; what none can make is made in code.

Everything that spends, writes or changes a setting stays on the PC: only ``GET /api/sounds`` is offered to the
phone. Every price is shown before it is spent.
"""

from __future__ import annotations

import base64
import time
from pathlib import Path
from typing import Any

from ..harness import soundcheck, soundprice, soundstage
from ..providers.base import ProviderError, SoundProvider

ROLE = "sounds"
ORDER = ("voicestudio", "elevenlabs_sound", "stable_audio")  # the order they are tried
SERVICES = {
    "voicestudio": {
        "model": "effects", "name": "VoiceStudio", "short": "VoiceStudio: free voices on your PC; sound effects need an NVIDIA card",
        "price": "Free: it runs on your own PC. Spoken lines work on any graphics card (AMD and Intel through "
                 "Vulkan, or slower on the processor). Sound effects need an NVIDIA card and VoiceStudio's Tools → "
                 "Sound effects installed, so on other cards they go to the next service. It makes no music.",
        "licence": "What it makes is yours. Its sound effects come from MOSS-SoundEffect (Apache-2.0).",
        "buys": "Sound effects and spoken lines for nothing. Music goes to the next service.",
        "free": True, "pc_only": True,
    },
    "elevenlabs_sound": {
        "model": "effects", "name": "ElevenLabs", "short": "ElevenLabs: paid, also makes music",
        "price": "About 12 cents a minute of sound effects and 15 cents a minute of music, on a plan of about $6 a "
                 "month.",
        "licence": "Paid plans may sell what it makes; the free plan may not.",
        "buys": "$2 buys about a thousand seconds of effects: every sound a small game needs, and a music loop.",
    },
    "stable_audio": {
        "model": "stable-audio-2.5", "name": "Stable Audio", "short": "Stable Audio: paid, a flat price a clip",
        "price": "About 8 cents a clip, whatever its length. Pay as you go, no monthly plan.",
        "licence": "You may sell what it makes while your yearly revenue is under $1 million.",
        "buys": "$2 buys about 25 clips: music and ambience first, some effects made in code.",
    },
}


def routes(app) -> dict[tuple[str, str], Any]:
    return {
        ("GET", "/api/sounds"): lambda q: listing(app, _arg(q, "path")),
        ("POST", "/api/sounds/again"): lambda body: again(app, body or {}),
        ("POST", "/api/sounds/project"): lambda body: set_project(app, body or {}),
        ("GET", "/api/sounds/service"): lambda q: services(app),
        ("POST", "/api/sounds/service"): lambda body: set_service(app, body or {}),
        ("POST", "/api/sounds/test"): lambda body: test(app, body or {}),
    }


def _arg(q, name: str) -> str:
    return str((q.get(name) or [""])[0] or "")


def _err(text: str, code: int = 400):
    from .server import ApiError

    return ApiError(text, code)


def _money(x: float) -> str:
    return f"${x:g}" if float(x).is_integer() else f"${x:.2f}"


def _project(app, path: str):
    cfg = app.need_cfg()
    return cfg, app.project(cfg, path)


def _role(cfg):
    role = cfg.roles.get(ROLE)
    if role is not None and role.kind == "sound":
        return role
    return next((r for r in cfg.roles.values() if r.kind == "sound"), None)


def _services(cfg) -> list[str]:
    """The services the sound role tries, in order (their types)."""
    role = _role(cfg)
    if role is None:
        return []
    providers = getattr(cfg, "providers", None) or {}
    return [str((providers.get(m.provider) or {}).get("type") or m.provider) for m in role.models]


def _service(cfg) -> str:
    got = _services(cfg)
    return got[0] if got else ""


def _words(services: list[str]) -> str:
    names = [SERVICES[s]["name"] + (" (on your PC)" if SERVICES[s].get("pc_only") else "")
             for s in services if s in SERVICES]
    if not names:
        return ""
    return names[0] + "".join(f", then {n}" for n in names[1:])


def _usable(cfg, role, kind: str):
    """The first of the role's services that can make ``kind`` and is ready: (ref, provider, why-not lines)."""
    why: list[str] = []
    for ref in role.models:
        try:
            provider = cfg.provider(ref.provider)
        except ProviderError:
            why.append(f"{ref.provider} isn't set up on this computer")
            continue
        if not isinstance(provider, SoundProvider):
            continue
        if kind not in tuple(getattr(provider, "kinds", ()) or ()):
            continue
        ready = getattr(provider, "ready", None)
        if callable(ready):
            try:
                state = ready(kind) or {}
            except Exception as e:  # noqa: BLE001 - a check that breaks is a service that isn't ready
                state = {"ok": False, "why": str(e)}
            if not state.get("ok"):
                why.append(str(state.get("why") or ""))
                continue
        return ref, provider, why
    return None, None, why


# -- a project's sounds ----------------------------------------------------------------------------------------
def listing(app, path: str) -> dict[str, Any]:
    cfg, proj = _project(app, path)
    root = proj.root
    rows = soundstage.read_sounds(root)
    spent, limit = soundprice.spent(root), soundprice.cap(cfg, root)
    bought = sum(1 for r in rows if r.get("made") == "bought")
    code = sum(1 for r in rows if r.get("made") == "code")
    if not rows:
        words = "No sounds yet." if _role(cfg) else "No sound service is picked: sounds are made in code."
    else:
        parts = [f"{bought} bought" if bought else "", f"{code} made in code" if code else ""]
        words = f"${spent:.2f} of {_money(limit)} used. " + ", ".join(p for p in parts if p).capitalize() + "."
    own = soundprice.project_sound(root)
    return {"sounds": rows, "spent": spent, "cap": limit, "owner_cap": soundprice.owner_cap(cfg), "words": words,
            "just_for_me": bool(own.get("just_for_me")), "service": _service(cfg), "services": _services(cfg),
            "service_words": _words(_services(cfg)), "pc_only": [s for s in ORDER if SERVICES[s].get("pc_only")]}


def _find(root, task: str) -> dict[str, Any]:
    row = next((r for r in soundstage.read_sounds(root) if r.get("task") == task), None)
    if not row:
        raise _err("That sound isn't in this project. Open the project again to see its sounds.", 404)
    return row


def _opts(row: dict[str, Any]) -> dict[str, Any]:
    kind = row.get("kind") if row.get("kind") in ("effect", "music", "voice") else "effect"
    out = {"kind": kind, "seconds": soundprice.seconds_of(kind, row.get("seconds")), "loop": bool(row.get("loop"))}
    out.update({k: row[k] for k in ("speaker", "voice", "lines") if row.get(k)})
    return out


def again(app, body: dict[str, Any]) -> dict[str, Any]:
    """Make one sound again, priced first and inside the project's cap."""
    cfg, proj = _project(app, str(body.get("path") or ""))
    root = proj.root
    row = _find(root, str(body.get("task") or ""))
    role = _role(cfg)
    if role is None:
        raise _err("No sound service is picked. Choose one in Settings → Services → Sound and music first.")
    opts = _opts(row)
    ref, provider, why = _usable(cfg, role, opts["kind"])
    if ref is None:
        raise _err("No sound service can make this sound right now"
                   + (f": {'; '.join(w for w in why if w)}" if any(why) else ".")
                   + " Check the sound services in Settings → Services → Sound and music.")
    prompt = str(row.get("prompt") or row.get("title") or "")
    usd = soundprice.quote(cfg, ref, prompt, opts)
    if usd is None:
        raise _err("This sound's price can't be told, so it isn't made again. Check the sound service in Settings.")
    left = soundprice.cap(cfg, root) - soundprice.spent(root)
    name = getattr(provider, "service", "") or ref.provider
    if not body.get("confirm"):
        if not usd:
            return {"confirm": True, "usd": 0.0, "question": f"Make \"{row.get('title') or 'this sound'}\" again with "
                    f"{name}? It's free."}
        return {"confirm": True, "usd": usd, "question": f"Make \"{row.get('title') or 'this sound'}\" again for about "
                f"${usd:.2f}? ${max(left, 0):.2f} of this project's sound money is left."}
    try:
        token = soundprice.reserve(root, cfg, usd)
    except soundprice.SoundCapReached as e:
        raise _err(f"{e} Raise this project's sound money first, or keep the sound made in code.") from None
    t0 = time.monotonic()
    try:
        data, ext, usage = provider.generate(ref.model, prompt, opts)
    except ProviderError as e:
        soundprice.release(root, token)
        raise _err(f"The sound wasn't made: {e}") from None
    real = usage.cost_usd if usage.cost_usd is not None else usd
    ok, why = soundcheck.check(data, ext, opts["kind"], None if opts["kind"] == "voice" else opts["seconds"])
    soundprice.settle(root, token, real, {"task": row.get("task"), "title": row.get("title"), "model": str(ref),
                                          "kind": opts["kind"], "seconds": opts["seconds"], "quote": usd, "ok": ok,
                                          "again": True})
    if not ok:
        raise _err(f"The new sound didn't pass the check ({why}) – the old one is kept. It cost ${real:.2f}.")
    folder = "voices" if opts["kind"] == "voice" else "sounds"
    rel = row.get("file") or f"assets/{folder}/{soundstage.slug(row.get('title') or row.get('task'))}.{ext}"
    if Path(rel).suffix.lower() != f".{ext}":
        rel = str(Path(rel).with_suffix(f".{ext}"))
    dest = (root / rel).resolve()
    if root.resolve() not in dest.parents:
        raise _err("That sound's file is outside the project, so it isn't replaced.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    try:
        lic = provider.licence() or {}
    except Exception:  # noqa: BLE001
        lic = {}
    entry = {**row, "file": rel, "made": "bought", "service": getattr(provider, "name", ref.provider),
             "model": str(ref), "usd": round(real, 6), "why": "",
             "licence": {k: lic.get(k) for k in ("commercial", "words", "link", "read_on") if k in lic},
             "at": soundstage._now(), "day": soundstage._today(), "seconds_taken": round(time.monotonic() - t0, 2)}
    soundstage.add_credit(root, entry)
    soundstage.note_sound(root, entry)
    return listing(app, str(proj.root))


def set_project(app, body: dict[str, Any]) -> dict[str, Any]:
    """The owner's tap: this project's own sound figure (never above the owner's) and "just for me"."""
    cfg, proj = _project(app, str(body.get("path") or ""))
    meta = proj.meta()
    own = dict(meta.get("sound") or {}) if isinstance(meta.get("sound"), dict) else {}
    if "max_usd" in body:
        try:
            usd = float(body["max_usd"])
        except (TypeError, ValueError):
            raise _err("Nothing was changed: say an amount in dollars, such as 1.50.") from None
        top = soundprice.owner_cap(cfg)
        if usd < 0:
            raise _err("Nothing was changed: the amount can't be below nothing.")
        if usd > top:
            raise _err(f"Nothing was changed: a project may spend at most {_money(top)} on sound (your figure in "
                       "Settings → Services → Sound and music).")
        own["max_usd"] = round(usd, 2)
    if "just_for_me" in body:
        own["just_for_me"] = bool(body["just_for_me"])
    meta["sound"] = own
    proj.save_meta(meta)
    return listing(app, str(proj.root))


# -- the service ---------------------------------------------------------------------------------------------------
def _custom_path(app):
    cfg = app.cfg()
    p = getattr(cfg, "path", None) or getattr(app, "harness_config_path", None)
    path = Path(p) if p else None
    if not path or not path.is_file():
        raise _err("The harness's settings aren't set up on this computer yet. Run the set-up in Settings first.", 503)
    return path


def _here() -> str:
    from ..providers.voicestudio import place

    return place()


def _voicestudio(cfg):
    """VoiceStudio as this computer has it set up (its address), else at its usual address."""
    from ..providers.voicestudio import VoiceStudioProvider

    name = next((n for n, spec in ((getattr(cfg, "providers", None) or {}) if cfg else {}).items()
                 if (spec or {}).get("type") == "voicestudio"), None)
    if name:
        try:
            got = cfg.provider(name)
            if isinstance(got, VoiceStudioProvider):
                return got
        except ProviderError:
            pass
    return VoiceStudioProvider()


def services(app) -> dict[str, Any]:
    from ..core import secrets as vault
    from ..providers.catalog import PRESETS

    cfg = app.cfg()
    here = _here()
    cards = []
    for sid in ORDER:
        card, preset = SERVICES[sid], PRESETS.get(sid) or {}
        env = preset.get("api_key_env", "")
        try:
            has_key = bool(vault.get(env)) if env else False
        except Exception:  # noqa: BLE001 - the key store can't be read: say no key
            has_key = False
        row = {"id": sid, "name": card["name"], "short": card["short"], "price": card["price"],
               "licence": card["licence"], "buys": card["buys"], "free": bool(card.get("free")),
               "pc_only": bool(card.get("pc_only")), "needs_key": bool(env), "key_env": env, "has_key": has_key,
               "docs": preset.get("docs", "")}
        if sid == "voicestudio":
            try:
                row["state"] = _voicestudio(cfg).ready()
            except Exception:  # noqa: BLE001 - a check never breaks the page
                row["state"] = {"ok": False, "why": "Start VoiceStudio on your PC, then try again.", "where": "off"}
            if adopt_voicestudio(app, row["state"]):
                cfg = app.cfg()
        cards.append(row)
    chosen = _services(cfg) if cfg else []
    return {"service": chosen[0] if chosen else "", "services": chosen, "words": _words(chosen), "here": here,
            "cards": cards, "owner_cap": soundprice.owner_cap(cfg) if cfg else soundprice.CAP_DEFAULT}


def _chosen(body: dict[str, Any]) -> list[str]:
    if isinstance(body.get("services"), list):
        want = [str(x) for x in body["services"] if x]
        if any(x not in SERVICES for x in want):
            raise _err("Nothing was changed: choose VoiceStudio, ElevenLabs or Stable Audio.")
        return [sid for sid in ORDER if sid in want]  # always tried in this order
    sid = str(body.get("service") or "")
    if sid and sid not in SERVICES:
        raise _err("Nothing was changed: choose VoiceStudio, ElevenLabs or Stable Audio.")
    return [sid] if sid else []


def set_service(app, body: dict[str, Any]) -> dict[str, Any]:
    chosen = _chosen(body)
    if not body.get("confirm"):
        paid = [s for s in chosen if not SERVICES[s].get("free")]
        if not chosen:
            q = "Stop making sounds with a service? New sounds are made in code; the ones already made stay."
        else:
            q = f"Make this computer's game sounds with {_words(chosen)}?"
            if paid:
                q += (f" {' '.join(SERVICES[s]['price'] for s in paid)} Each paid sound is priced before it's made, "
                      "and a project spends at most $2 on sound.")
            else:
                q += " It's free."
        return {"confirm": True, "question": q, "service": chosen[0] if chosen else "", "services": chosen}
    _write_services(_custom_path(app), chosen, voicestudio_settled=True)  # the owner's own pick is kept from now on
    return services(app)


def _write_services(path, chosen: list[str], **sound_extra: Any) -> None:
    """The sound role and its providers in custom.yaml, tried in ``chosen``'s order."""
    from ..harness.config import load_custom, save_custom
    from ..providers.catalog import preset_block

    custom = load_custom(path)
    providers = dict(custom.get("providers") or {})
    roles = dict(custom.get("roles") or {})
    if chosen:
        for sid in chosen:
            providers.setdefault(sid, preset_block(sid))
        role = {"kind": "sound", "model": f"{chosen[0]}/{SERVICES[chosen[0]]['model']}",
                "description": "makes the game's sound effects and music"}
        if len(chosen) > 1:
            role["fallback"] = [f"{sid}/{SERVICES[sid]['model']}" for sid in chosen[1:]]
        if any(sid in ("voicestudio", "elevenlabs_sound") for sid in chosen):
            role["description"] = "makes the game's sound effects, music and characters' spoken lines"
        roles[ROLE] = role
    else:
        roles.pop(ROLE, None)
    custom["providers"], custom["roles"] = providers, roles
    custom["sound"] = {**(custom.get("sound") if isinstance(custom.get("sound"), dict) else {}),
                       "service": chosen[0] if chosen else "", "services": chosen, **sound_extra}
    save_custom(path, custom)


# The owner (28 November 2026) said of VoiceStudio "you can use this": when it answers on this PC it becomes the
# first sound service, with ElevenLabs behind it as the paid choice. Done once (``voicestudio_settled``, also set by the owner's own pick), and only
# where nothing was chosen or the choice is just the old default (ElevenLabs alone): any other pick is kept, and
# Settings → Services → Sound and music undoes it.
OLD_DEFAULTS = ([], ["elevenlabs_sound"])
ADOPTED = ["voicestudio", "elevenlabs_sound"]


def adopt_voicestudio(app, state: dict[str, Any] | None = None) -> bool:
    """VoiceStudio first by default when it answers (``state``: its ``ready()`` if already asked). True if changed."""
    from ..harness.config import load_custom

    try:
        if _here() != "pc":
            return False
        cfg = app.cfg()
        path = Path(getattr(cfg, "path", "") or "") if cfg is not None else None
        if not path or not path.is_file():
            return False
        custom = load_custom(path)
        sound = custom.get("sound") if isinstance(custom.get("sound"), dict) else {}
        if sound.get("voicestudio_settled"):
            return False
        chosen = [x for x in (sound.get("services") or ([sound["service"]] if sound.get("service") else []))
                  if x] or _services(cfg)
        if chosen not in OLD_DEFAULTS:
            return False
        if state is None:
            state = _voicestudio(cfg).ready()
        if not (state or {}).get("ok"):
            return False
        _write_services(path, list(ADOPTED), voicestudio_settled=True)
        return True
    except Exception:  # noqa: BLE001 - a default never breaks the page or the start
        return False


def test(app, body: dict[str, Any]) -> dict[str, Any]:
    """One 1-second effect from the service, priced first: proves the key and the service work."""
    from ..harness.config import ModelRef

    sid = str(body.get("service") or "")
    if sid not in SERVICES:
        raise _err("Choose VoiceStudio, ElevenLabs or Stable Audio to test.")
    cfg = app.need_cfg()
    name = next((n for n, spec in (cfg.providers or {}).items() if (spec or {}).get("type") == sid), None)
    if not name:
        raise _err(f"{SERVICES[sid]['name']} isn't set up yet: pick it above first.")
    ref = ModelRef(name, SERVICES[sid]["model"])
    opts = {"kind": "effect", "seconds": 1.0}
    usd = soundprice.quote(cfg, ref, "a short soft click", opts)
    if not body.get("confirm"):
        if usd == 0:
            return {"confirm": True, "usd": 0.0, "question": "Make one 1-second test sound? It's free."}
        return {"confirm": True, "usd": usd, "question": (f"Make one 1-second test sound for about ${usd:.2f}?"
                if usd is not None else "Make one 1-second test sound? Its price can't be told first.")}
    note = ""
    try:
        provider = cfg.provider(name)
        ready = getattr(provider, "ready", None)
        if callable(ready):
            state = ready() or {}
            if not state.get("ok"):
                return {"ok": False, "why": str(state.get("why") or "It didn't answer."), "usd": 0.0}
            if state.get("effects") is False:  # VoiceStudio answers but can't make effects: prove the voice
                opts = {"kind": "voice", "seconds": 1.0}
                from ..providers.voicestudio import INSTALL

                note = f"Spoken lines work. For sound effects: {INSTALL}"
        data, ext, usage = provider.generate(ref.model, "Testing." if note else "a short soft click", opts)
    except ProviderError as e:
        return {"ok": False, "why": str(e), "usd": 0.0}
    ok, why = soundcheck.check(data, ext, opts["kind"], None if note else 1.0)
    mime = "audio/wav" if ext == "wav" else "audio/mpeg"
    return {"ok": ok, "why": why or note, "usd": usage.cost_usd if usage.cost_usd is not None else usd,
            "audio": f"data:{mime};base64," + base64.b64encode(data).decode("ascii")}
