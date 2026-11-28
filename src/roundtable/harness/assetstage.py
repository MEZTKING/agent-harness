"""Ready-made assets in a build (1.6): found before the plan, offered on cards in the project's chat, told to the
builders, checked before release.

A stage mixin like the sound job (``soundstage.py``). It uses the asset finder (``roundtable/assets``) and never
changes it.

1. **Before the plan** (``_assets_plan_part``, PLAN_PARTS): a cheap search, no model call: at most
   :data:`MAX_NEEDS` needs from the kind's ``assets:`` hint (``kind.yaml``), each with the goal's own words, at most
   :data:`PER_NEED` options each, over the sources the kind prefers. The options are kept in
   ``.harness/assets/offers.json`` (ids ``A1``, ``A2``…) and handed to the planner as "Ready-made options",
   wrapped as outside text it may read but never obey. Nothing found: nothing is added (a bare run is unchanged).
2. **The planner** plans the tasks as usual and may say which option would replace which of them
   (``ready_made`` in submit_plan, offered only when there are options: ``_assets_schema``).
3. **The saving** (``_assets_doc``, DOC_PARTS): the plan's own estimate of the tasks it replaces minus one task to
   fit it in. A paid option is only suggested when the saving is real. Each becomes an idea on the plan ("Use
   *Forest Kit* (free from Poly Haven) instead: saves about 3 tasks, $0.40 and 25 minutes") and a card in the
   project's chat.
4. **The card** (``card_of``): an ``app`` line whose card id starts ``asset-``, built by the app from the kept
   offer, never from a model's words. It reaches the hub, so the phone sees it too. A tap is honoured only by the
   machine that wrote it (it holds the offer), or through a ``roundtable: asset`` request from the owner's phone
   (``remote.py``), and the offer is always read again from this machine's own ``offers.json``.
   Buttons: free and fetchable: **Use it** / **Not this one**; anything else: **Open on <site>** (the app opens
   the page; the owner gets or buys it there) / **Already have it** / **Not this one**. No agent ever presses
   "Add to Project" or Buy: after **Already have it** the PC side (``assets/onpc.py``, its own helper) opens the
   right screen and the owner presses the one button.
5. **Use it** (``asset_answer``): nothing is fetched before that tap, unless the owner switched on "Add free
   CC0 assets without asking" (then only free CC0 ones). The asset is fetched and recorded (``finder.use``), the
   git rules written, and the tasks it replaces are put aside ("replaced by the ready-made …") with one task to
   fit it in (store assets: that task runs on the PC, never in the cloud).
6. **The builders** (``_assets_worker_part``, WORKER_PARTS): every brief lists the ready-made assets, where their
   files are and what may not be done with them.
7. **Before release** (``_assets_step``, END_STEPS before shipping): ``check.release_check``; a failure stops the
   build with one plain sentence and what to do next, kept in ``.harness/assets/check.json`` for the app.
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit

OFFERS_FILE = Path(".harness") / "assets" / "offers.json"
CHECK_FILE = Path(".harness") / "assets" / "check.json"
MAX_NEEDS = 3
PER_NEED = 3
FIT_TAG = "ready-made"
PC_TAG = "pc-only"  # a task that needs store files: it runs on the owner's PC, never in the cloud
OFFER_STATES = ("found", "suggested", "used", "have_it", "waiting_pc", "added", "not_this", "failed")
_LOCK = threading.RLock()

# Pages a card may open: https only, on a source's own site. Anything else is never shown as a link.
HOSTS = ("fab.com", "kenney.nl", "polyhaven.com", "ambientcg.com", "fonts.google.com", "godotengine.org",
         "sketchfab.com", "freesound.org", "opengameart.org", "itch.io", "mixamo.com", "blenderkit.com",
         "blendkit.com", "extensions.blender.org", "poly.pizza", "quaternius.com", "github.com", "unrealengine.com",
         "store.godotengine.org", "assetstore.unity.com")  # the phone's AssetFace.HOSTS (Chat.kt) is the same list

# The same sites, for the desktop's Content-Security-Policy: Freesound's sound preview (https only). Pictures are never
# loaded from these sites by the app: the PC fetches them once and hands them out as data: addresses (previews.py)
CSP_SOURCES = " ".join(f"https://{h} https://*.{h}" for h in HOSTS)

STOP = {"a", "an", "the", "and", "or", "with", "of", "for", "in", "on", "to", "my", "our", "your", "it", "its",
        "make", "build", "made", "create", "game", "app", "small", "simple", "little", "new", "one", "two",
        "three", "four", "five", "some", "that", "this", "is", "be", "where", "which", "who", "can", "like",
        "using", "use", "about", "into", "from", "lots", "level", "levels", "please", "want", "would", "should"}

ENGINE_OF = {"godot-game": "godot", "browser-game": "web", "web-app": "web", "website": "web",
             "android-app": "android", "java-mod": "minecraft"}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# -- the kept offers ---------------------------------------------------------------------------------------------
def read_offers(root) -> list[dict[str, Any]]:
    try:
        got = json.loads((Path(root) / OFFERS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = got.get("offers") if isinstance(got, dict) else got
    return [r for r in rows or [] if isinstance(r, dict) and r.get("id")]


def save_offers(root, rows: list[dict[str, Any]]) -> None:
    p = Path(root) / OFFERS_FILE
    with _LOCK:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f".offers.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps({"version": 1, "offers": rows}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(p)


def offer(root, offer_id: str) -> dict[str, Any] | None:
    return next((o for o in read_offers(root) if o["id"] == offer_id), None)


def offer_for_card(root, card_id: str) -> dict[str, Any] | None:
    return next((o for o in read_offers(root) if o.get("card") and o["card"] == card_id), None)


def _set_offer(root, offer_id: str, **changes: Any) -> dict[str, Any] | None:
    with _LOCK:
        rows = read_offers(root)
        hit = next((o for o in rows if o["id"] == offer_id), None)
        if hit is None:
            return None
        hit.update(changes)
        hit["changed_at"] = _now()
        save_offers(root, rows)
        return hit


# -- the project's own asset settings (project.json → assets) ---------------------------------------------------
def project_assets(root) -> dict[str, Any]:
    """``{public_repo: True | False | None, lfs_ok: bool, for_sale: bool}``. ``for_sale`` follows the sound job's
    "just for me" (``project.json`` → ``sound.just_for_me``); ``public_repo`` None means not known (treated as
    public where it matters)."""
    try:
        meta = json.loads((Path(root) / ".harness" / "project.json").read_text(encoding="utf-8")) or {}
    except (OSError, ValueError, TypeError):
        meta = {}
    own = meta.get("assets") if isinstance(meta.get("assets"), dict) else {}
    sound = meta.get("sound") if isinstance(meta.get("sound"), dict) else {}
    pub = own.get("public_repo")
    return {"public_repo": pub if isinstance(pub, bool) else None, "lfs_ok": bool(own.get("lfs_ok")),
            "for_sale": not bool(sound.get("just_for_me")), "own_app": bool(meta.get("repository"))}


# -- what to look for ------------------------------------------------------------------------------------------------
def hint_of(kind) -> dict[str, Any]:
    """The kind's ``assets:`` hint: ``{sources: [ids], needs: [{words, what}]}``; {} when it has none."""
    spec = getattr(kind, "spec", None) or {}
    h = spec.get("assets")
    return dict(h) if isinstance(h, dict) else {}


def goal_words(goal: str, drop: Iterable[str] = ()) -> list[str]:
    """The goal's content words, in order, at most four ("a Godot platformer in a dark forest" -> platformer,
    dark, forest)."""
    gone = STOP | {w.lower() for w in drop}
    out: list[str] = []
    for w in re.findall(r"[a-z][a-z0-9-]{2,}", str(goal or "").lower()):
        if w not in gone and w not in out:
            out.append(w)
    return out[:4]


def needs_for(goal: str, kind, root) -> list[Any]:
    """At most :data:`MAX_NEEDS` needs: each of the kind's hinted needs with the goal's own words."""
    from ..assets.model import Need, what_of

    hint = hint_of(kind)
    rows = [n for n in hint.get("needs") or [] if isinstance(n, dict) and n.get("words")]
    if not rows:
        return []
    spec = getattr(kind, "spec", None) or {}
    drop = [*str(getattr(kind, "name", "") or "").split(), *[str(x) for x in spec.get("needs") or []]]
    words = goal_words(goal, drop)
    pa = project_assets(root)
    kid = getattr(kind, "id", "") or ""
    out = []
    for n in rows[:MAX_NEEDS]:
        what = str(n.get("what") or what_of(str(n["words"])))
        out.append(Need(words=" ".join([*words, str(n["words"])]).strip(), what=what, kind=kid,
                        engine=ENGINE_OF.get(kid, ""), for_sale=pa["for_sale"], public_repo=pa["public_repo"]))
    return out


def allowed_link(url: str) -> str:
    """The address when a card may open it (https, on a source's own site), else ""."""
    try:
        u = urlsplit(str(url or ""))
    except ValueError:
        return ""
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not host:
        return ""
    return str(url) if any(host == h or host.endswith("." + h) for h in HOSTS) else ""


def _usd(x: float | None) -> str:
    n = float(x or 0)
    return f"${n:.2f}"


def saving_words(o: dict[str, Any]) -> str:
    """"replaces 2 tasks: saves about $0.40 and 25 minutes" (or "…: about the same cost, but ready-made")."""
    s = o.get("saving") or {}
    n = len(o.get("replaces") or []) or int(s.get("tasks") or 0) + 1
    mins = int(round(float(s.get("minutes") or 0)))
    bits = []
    if float(s.get("usd") or 0) >= 0.005:
        bits.append(_usd(s.get("usd")))
    if mins > 0:
        bits.append(f"{mins} minutes")
    head = f"replaces {n} task{'s' if n != 1 else ''}"
    if not bits:
        return head + ": about the same cost, but ready-made"
    return head + ": saves about " + " and ".join(bits)


def _first_up(text: str) -> str:
    return text[:1].upper() + text[1:]


def idea_text(o: dict[str, Any]) -> str:
    from ..assets import finder
    from ..assets.model import Candidate

    c = Candidate.from_dict(o["cand"])
    site = finder._site(c)
    where = f"free from {site}" if c.free else f"{finder.price_words(c)} on {site}"
    text = f"Use the ready-made “{c.title}” ({where}) instead of building it; it {saving_words(o)}."
    if not c.free:
        text += f" You'd pay {finder.price_words(c)} on {site}."
    return text


# -- the card --------------------------------------------------------------------------------------------------------
BUTTON = {"use": "use", "not_this": "not_this", "open": "open", "have_it": "have_it"}


def fetch_thumb(root, o: dict[str, Any], opener=None) -> str:
    """The offer's thumbnail as a data: address (fetched once, from the source's own picture), or ""."""
    from ..assets import previews
    from ..assets.model import Candidate

    try:
        c = Candidate.from_dict(o["cand"])
        previews.fetch(root, c, opener, limit=1)
        return previews.thumb_url(root, c.key)
    except Exception:  # noqa: BLE001 - a picture never stops a plan: the card shows its placeholder
        return ""


def preview_of(root, o: dict[str, Any], opener=None) -> dict[str, Any]:
    """The bigger view of one offer: ``{offer, title, pictures: [data: addresses], details: [{label, text}],
    initials, see_on, link, more}``. The pictures are fetched now if they weren't (once, by this PC)."""
    from ..assets import finder, previews
    from ..assets.model import Candidate, Need
    from ..assets.sources import by_id

    c = Candidate.from_dict(o["cand"])
    need = Need.from_dict(o.get("need") or {})
    more: list[str] = []
    src = by_id(c.source)
    if previews.trusted(c) and callable(getattr(src, "pictures", None)):
        try:
            more = list(src.pictures(c, opener) or [])  # the source's own further pictures (its API)
        except Exception:  # noqa: BLE001
            more = []
    try:
        previews.fetch(root, c, opener, more=more)
    except Exception:  # noqa: BLE001
        pass
    f = finder.card(c, need)
    card = card_of(o)
    return {"offer": o["id"], "title": f["title"], "pictures": previews.data_urls(root, c.key),
            "details": previews.details(c, f), "initials": previews.initials(c.title),
            "see_on": previews.see_on(c, finder._site(c)), "link": allowed_link(c.url), "more": card.get("more", "")}


def card_of(o: dict[str, Any], card_id: str = "") -> dict[str, Any]:
    """The chat card for one kept offer, built from ``finder.card`` (the app's own words). Short first: title,
    price and the licence in plain words, why it fits and the saving; the rest under ``more``."""
    from ..assets import finder
    from ..assets.model import Candidate, Need

    from ..assets import previews

    c = Candidate.from_dict(o["cand"])
    need = Need.from_dict(o.get("need") or {})
    f = finder.card(c, need)
    link = allowed_link(c.url)
    buttons = []
    for i, b in enumerate(f["buttons"]):
        if b["id"] == "open" and not link:
            continue
        buttons.append({"id": BUTTON[b["id"]], "words": b["label"], **({"primary": True} if i == 0 else {})})
    line = f"{f['price']} · {f['licence']}"
    if o.get("saving"):
        line += f" · {_first_up(saving_words(o))}"
    m = f["more"]
    more = [f"Licence: {m['licence_name']} ({m['licence_id']})", f"From: {m['source']}"]
    if m.get("author"):
        more.append(f"By: {m['author']}")
    if f.get("works_with"):
        more.append(f["works_with"])
    if m.get("size"):
        more.append(f"Size: {int(m['size']) / 1_048_576:.1f} MB")
    if link:
        more.append(f"Page: {link}")
    if o.get("replaces"):
        more.append("Instead of: " + ", ".join(o.get("replaces_titles") or o["replaces"]))
    card: dict[str, Any] = {
        "id": card_id or o.get("card") or "", "title": f["title"], "line": line, "command": "",
        "buttons": buttons, "state": "open", "more": "\n".join(more),
        "asset": {"offer": o["id"], "picture": "", "thumb": _thumb(o), "initials": previews.initials(c.title),
                  "details": previews.details(c, f), "see_on": previews.see_on(c, finder._site(c)), "price": f["price"],
                  "licence": f["licence"], "why": f["why"], "works_with": f.get("works_with") or "",
                  "stars": f.get("stars"), "link": link, "verdict": f["verdict"],
                  "saving": _first_up(saving_words(o)) if o.get("saving") else "", "free": c.free, "access": c.access,
                  "listen": allowed_link(str(c.extra.get("listen") or "")) or ""},  # Freesound's preview
    }
    if f["verdict"] == "ask":
        card["confirm"] = f"{f['licence']}. Use it anyway?"
    return card


def chat_of(root, cfg=None, hub=None) -> str:
    """The project's chat id, by the one rule everywhere (``chat._local_hub_name`` then ``chatstore.chat_id``)."""
    from .. import chat as chatmod
    from .. import chatstore

    try:
        name = chatmod._local_hub_name(cfg, hub, Path(root))
    except Exception:  # noqa: BLE001 - its folder's name, as with no hub
        name = Path(root).name
    return chatstore.chat_id(name)


def post_cards(root, offers: list[dict[str, Any]], *, cfg=None, hub=None, home=None) -> list[str]:
    """One plain line, then one card per offer, in the project's chat; returns the card ids (kept on the offers)."""
    from .. import chat as chatmod
    from .. import chatstore

    if not offers:
        return []
    home = home if home is not None else chatmod.home_of(None)
    chat = chat_of(root, cfg, hub)
    me = chatstore.me()
    n = len(offers)
    head = (f"I found {n} ready-made option{'s' if n != 1 else ''} for your plan. Nothing is added until you "
            "tap Use it or Already have it.")
    ids = []
    try:
        chatstore.append(home, hub, chat, {"who": "app", "seat": me["id"], "device": me["name"], "text": head})
        for o in offers:
            cid = "asset-" + chatstore.new_id()
            card = chatstore.check_card(card_of(o, cid))
            chatstore.append(home, hub, chat, {"who": "app", "seat": me["id"], "device": me["name"],
                                               "text": card["title"], "card": card})
            _set_offer(root, o["id"], card=cid, chat=chat)
            ids.append(cid)
    except Exception:  # noqa: BLE001 - a chat that can't be written never stops a plan
        pass
    return ids


# -- the builders' brief -------------------------------------------------------------------------------------------------
def assets_text(root) -> str:
    """"Ready-made assets in this project" for every brief; "" when the project has none."""
    from ..assets import ledger

    lines = ledger.brief_lines(root)
    if not lines:
        return ""
    return ("# Ready-made assets in this project\n" + "\n".join(lines) + "\n"
            "Use these files where they fit instead of making them again. Never edit them outside the project's "
            "own editor, never copy them anywhere else, and never send a file of one marked \"never send its files "
            "to a model\" to any tool or model: work from its name and file list.")


def check_report(root) -> dict[str, Any] | None:
    try:
        return json.loads((Path(root) / CHECK_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def run_check(root) -> dict[str, Any]:
    """``check.release_check`` on the project, kept in ``.harness/assets/check.json``: {ok, headline, problems,
    warnings, assets, at}."""
    from ..assets import check

    pa = project_assets(root)
    rep = check.release_check(root, public_repo=pa["public_repo"], for_sale=pa["for_sale"])
    out = {**rep.to_dict(), "at": _now()}
    p = Path(root) / CHECK_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def _thumb(o: dict[str, Any]) -> str:
    """The kept thumbnail (a data: address the PC made), never an address from elsewhere."""
    t = str(o.get("thumb") or "")
    return t if t.startswith("data:image/webp;base64,") else ""


def has_assets(root) -> bool:
    from ..assets import ledger
    from ..assets.fetch import THIRD_PARTY

    return bool(ledger.read(root)) or (Path(root) / THIRD_PARTY).is_dir()


def _onpc():
    """The PC side's module (``assets/onpc.py``, its own helper), when it is there."""
    try:
        from ..assets import onpc  # type: ignore[attr-defined]
    except ImportError:
        return None
    return onpc


class AssetStage:
    """The mixin for the Orchestrator (hooks named in PLAN_PARTS, SCHEMA_PARTS, DOC_PARTS, WORKER_PARTS and
    END_STEPS, and ``_assets_ready``)."""

    asset_sources = None  # the sources to search (None: every one the finder knows); the tests bring made-up ones
    asset_opener = None   # how a source reaches the network (None: websearch's); the tests never reach it

    # -- settings ---------------------------------------------------------------------------------------------------
    def _asset_settings(self) -> dict[str, Any]:
        from ..assets import finder

        try:
            return finder.settings(self.cfg)
        except Exception:  # noqa: BLE001 - a setting with a mistake: the defaults
            return finder.clean_settings({})

    def _asset_suggest(self) -> bool:
        """Off with ``assets: {suggest: false}`` in harness.yaml or the app's custom.yaml. The project's own answer
        in the new-project wizard ("Look for ready-made assets?", meta ``assets_look``) comes first (1.6.1)."""
        from .config import load_custom, section

        try:
            own = self.project.meta().get("assets_look") if self.project.exists else None
        except Exception:  # noqa: BLE001
            own = None
        if isinstance(own, bool):
            return own

        val = section(self.cfg, "assets").get("suggest", True)
        try:
            mine = load_custom(Path(self.cfg.path)).get("assets") if getattr(self.cfg, "path", None) else None
            if isinstance(mine, dict) and "suggest" in mine:
                val = mine["suggest"]
        except Exception:  # noqa: BLE001
            pass
        return val is not False and str(val).lower() not in ("false", "off", "no", "0")

    def _asset_opener(self):
        if self.asset_opener is not None:
            return self.asset_opener
        from . import websearch

        return websearch.default_opener

    def _asset_source_list(self, hint: dict[str, Any]) -> list[Any]:
        from ..assets.sources import all_sources

        every = list(self.asset_sources) if self.asset_sources is not None else all_sources()
        want = [str(s) for s in hint.get("sources") or []]
        if not want:
            return every
        picked = [s for s in every if s.id in want]
        return picked or every

    # -- 1. before the plan -----------------------------------------------------------------------------------------
    def _asset_goal_index(self) -> int:
        goals = (self.project.meta().get("goals") or [""]) if self.project.exists else [""]
        return len(goals) - 1

    def _assets_find(self) -> list[dict[str, Any]]:
        """This goal's options: found once (kept in offers.json), then read again by later plan calls."""
        root = self.project.root
        gi = self._asset_goal_index()
        kept = [o for o in read_offers(root) if o.get("goal_index") == gi]
        if kept or getattr(self, "_asset_searched", None) == gi:
            return [o for o in kept if o.get("state") in ("found", "suggested")]
        self._asset_searched = gi
        if not self._asset_suggest():
            return []
        try:
            kind = self._kind()
        except Exception:  # noqa: BLE001
            kind = None
        meta = self.project.meta()
        asked = meta.get("assets_look") is True  # the owner said yes in the wizard (1.6.1)
        if (kind is None or not hint_of(kind).get("needs")) and not asked:
            return []
        from ..assets import finder
        from ..assets.model import Need

        goal = (meta.get("goals") or [""])[-1]
        s = self._asset_settings()
        sources = self._asset_source_list(hint_of(kind) if kind is not None else {})
        rows = read_offers(root)
        n = len(rows)
        seen = {o["cand"].get("key") for o in rows if o.get("state") != "set_aside"}  # set aside: may come back
        new = []
        needs = needs_for(goal, kind, root) if kind is not None else []
        pa = project_assets(root)
        own = " ".join(str(meta.get("assets_words") or "").split())[:200]
        if own:  # what the owner typed: looked for first
            needs.insert(0, Need(words=own, for_sale=pa["for_sale"], public_repo=pa["public_repo"]))
        elif asked and not needs:  # a kind with no hints: the goal's own words
            words = " ".join(goal_words(goal))
            if words:
                needs.append(Need(words=words, for_sale=pa["for_sale"], public_repo=pa["public_repo"]))
        for need in needs[:MAX_NEEDS]:
            try:
                from ..assets.sources import cards
                from . import websearch

                with cards.searching(websearch.settings(self.cfg), self.project.root):
                    sl = finder.search(need, s, self._asset_opener(), sources=sources, n=PER_NEED)
            except Exception as e:  # noqa: BLE001 - a search never stops a plan
                self.emit("assets_note", {"note": f"the asset search failed ({type(e).__name__})"})
                continue
            for note in sl.notes:
                self.emit("assets_note", {"note": note})
            for c in sl.candidates:
                if c.key in seen:
                    continue
                seen.add(c.key)
                n += 1
                new.append({"id": f"A{n}", "goal_index": gi, "need": need.to_dict(), "cand": c.to_dict(),
                            "state": "found", "at": _now(), "replaces": [], "saving": None, "card": "", "chat": ""})
        if new:
            save_offers(root, rows + new)
            for o in new:  # the card's thumbnail, fetched once by this PC (assets/previews.py)
                thumb = fetch_thumb(root, o, self._asset_opener())
                if thumb:
                    o["thumb"] = thumb
                    _set_offer(root, o["id"], thumb=thumb)
            self.emit("assets_found", {"options": [f"{o['id']} {o['cand']['title']}" for o in new]})
            auto = [o for o in new if self._asset_auto(o, s)]
            for o in auto:  # "Add free CC0 assets without asking": only free CC0 ones an agent can fetch
                self.asset_answer(o["id"], "use", by="setting")
        return [o for o in new if o["state"] == "found" and (offer(root, o["id"]) or {}).get("state") == "found"]

    def _asset_auto(self, o: dict[str, Any], s: dict[str, Any]) -> bool:
        from ..assets import finder
        from ..assets.model import Candidate, Need

        return finder.may_add_without_asking(Candidate.from_dict(o["cand"]), Need.from_dict(o["need"]), s)

    def _assets_plan_part(self) -> str:
        offers = self._assets_find()
        self._asset_offers_now = offers
        if not offers:
            return ""
        from ..assets import finder, licences
        from ..assets.model import Candidate
        from . import scout

        lines = []
        for o in offers:
            c = Candidate.from_dict(o["cand"])
            how = "an agent can fetch it" if c.access == "fetch" else f"the owner gets it on {finder._site(c)}"
            lines.append(f"{o['id']}. {c.title} ({c.what}; {finder.price_words(c)}; {licences.find(c.licence).name}; "
                         f"{how}) - {c.why_it_fits}")
        body = scout.untrusted("ready-made assets found for this goal", "\n".join(lines))
        return ("\n\n# Ready-made options\n" + body + "\nThese are ready-made assets the owner could use instead of "
                "building some of the work. Plan the tasks as usual. If one of them would replace tasks you plan "
                "(pictures, models, sounds, a font, an add-on), list it in ready_made with the option's id and the "
                "ids of the tasks it would replace. List only one that really fits. Never plan a task that buys or "
                "downloads one: the owner decides on a card.")

    def _assets_schema(self, schema: dict[str, Any]) -> None:
        if not getattr(self, "_asset_offers_now", None):
            return
        schema.setdefault("properties", {})["ready_made"] = {
            "type": "array",
            "description": "optional: ready-made options that would replace planned tasks",
            "items": {"type": "object", "properties": {
                "option": {"type": "string", "description": "the option's id, like A1"},
                "replaces": {"type": "array", "items": {"type": "string"},
                             "description": "ids of the planned tasks it would replace"},
                "fit": {"type": "string", "description": "one sentence: how it is fitted in"}},
                "required": ["option", "replaces"]}}

    # -- 3. the saving -----------------------------------------------------------------------------------------------
    def _asset_fit_role(self, replaced: list[Any]) -> str:
        for t in replaced:
            r = self.cfg.roles.get(t.role)
            if r is not None and r.kind == "chat":
                return t.role
        return self._coder_role()

    def _assets_saving(self, replaced: list[Any]) -> dict[str, Any]:
        """The plan's own estimate of the replaced tasks, minus one task to fit the asset in."""
        from .orchestrator import Task

        if not replaced:
            return {"tasks": 0, "usd": 0.0, "minutes": 0.0}
        gone = self._estimate(replaced)
        fit = self._estimate([Task(id="fit", title="fit it in", role=self._asset_fit_role(replaced), description="")])
        usd = float(gone.get("cost_usd") or 0) - float(fit.get("cost_usd") or 0)
        mins = float(gone.get("minutes") or 0) - float(fit.get("minutes") or 0)
        return {"tasks": max(0, len(replaced) - 1), "usd": round(max(0.0, usd), 4), "minutes": round(max(0.0, mins), 1),
                "replaced_usd": round(float(gone.get("cost_usd") or 0), 4)}

    def _assets_doc(self, doc: dict[str, Any], args: dict[str, Any]) -> None:
        offers = getattr(self, "_asset_offers_now", None) or []
        raw = args.get("ready_made") if isinstance(args, dict) else None
        if not offers or not isinstance(raw, list):
            return
        from ..assets.model import Candidate

        root = self.project.root
        gi = self._asset_goal_index()
        tasks = {t.id: t for t in self.project.tasks() if t.goal_index == gi and t.status == "pending"}
        by_id = {o["id"]: o for o in offers}
        picked = []
        for item in raw:
            if not isinstance(item, dict) or str(item.get("option")) not in by_id:
                continue
            o = by_id[str(item["option"])]
            replaced = [tasks[x] for x in dict.fromkeys(str(i) for i in item.get("replaces") or []) if x in tasks]
            if not replaced:
                continue
            saving = self._assets_saving(replaced)
            c = Candidate.from_dict(o["cand"])
            if not c.free and saving["usd"] <= 0:  # a paid pack only when the saving is real
                continue
            got = _set_offer(root, o["id"], state="suggested", replaces=[t.id for t in replaced],
                             replaces_titles=[t.title for t in replaced], saving=saving,
                             fit=str(item.get("fit") or "")[:300])
            if got:
                picked.append(got)
        if not picked:
            return
        ideas = doc.setdefault("ideas", [])
        rows = doc.setdefault("ready_made", [])
        for o in picked:
            if any(i.get("asset") == o["id"] for i in ideas):
                continue
            iid = f"I{len(ideas) + 1}"
            while any(i.get("id") == iid for i in ideas):
                iid += "a"
            ideas.append({"id": iid, "text": idea_text(o), "why": "It replaces tasks you'd otherwise pay for.",
                          "state": "open", "asset": o["id"]})
            rows.append({"option": o["id"], "idea": iid, "title": o["cand"]["title"], "replaces": o["replaces"],
                         "saving": o["saving"], "free": not o["cand"].get("price")})
        fresh = [o for o in picked if not o.get("card")]
        post_cards(root, fresh, cfg=self.cfg, hub=self._hub())

    # -- 5. a tap ---------------------------------------------------------------------------------------------------------
    def asset_answer(self, offer_id: str, button: str, confirmed: bool = False, by: str = "owner") -> dict[str, Any]:
        """The owner's tap on an asset card (or its request from the phone): ``{ok, state, reply, confirm?}``. The
        offer is read from this project's own offers.json; nothing on the card is trusted."""
        from ..assets import finder, gitrules
        from ..assets.model import Candidate, Need, SourceError

        root = self.project.root
        o = offer(root, offer_id)
        if o is None:
            return {"ok": False, "state": "", "reply": "That ready-made option isn't in this project any more. "
                                                       "Ask for a new search in the chat."}
        c, need = Candidate.from_dict(o["cand"]), Need.from_dict(o.get("need") or {})
        if button == "open":
            _set_offer(root, offer_id, opened_at=time.time())  # Already have it looks in Downloads from here on
            return {"ok": True, "state": o["state"], "reply": "", "link": allowed_link(c.url)}
        if o["state"] in ("used", "added", "not_this"):
            return {"ok": True, "state": o["state"], "reply": "That's already settled."}
        if button == "not_this":
            _set_offer(root, offer_id, state="not_this")
            self._asset_idea(offer_id, False)
            return {"ok": True, "state": "not_this", "reply": "Fine: it won't be used."}
        if button == "use":
            if c.access != "fetch":
                return {"ok": False, "state": o["state"], "reply": f"{finder._site(c)} assets aren't fetched by "
                        f"an agent: tap Open on {finder._site(c)}, get it there, then tap Already have it."}
            try:
                entry = finder.use(root, c, need, opener=self._asset_opener(), s=self._asset_settings(),
                                   approved=bool(confirmed), sources=self.asset_sources)
            except finder.NeedsOwner as e:
                return {"ok": False, "state": o["state"], "confirm": f"{e} Use it anyway?", "reply": str(e)}
            except SourceError as e:
                _set_offer(root, offer_id, note=str(e))
                return {"ok": False, "state": o["state"], "reply": str(e)}
            self._asset_git()
            _set_offer(root, offer_id, state="used", entry=entry.id, by=by)
            self._asset_idea(offer_id, True)
            swapped = self._assets_swap(o, entry)
            self._journal("note", f"ready-made asset added: {entry.name} ({entry.source}, {entry.licence})")
            n = len(entry.files)
            reply = f"Added: {entry.name}, {n} file{'s' if n != 1 else ''}. The builders are told."
            if swapped:
                reply += f" It replaces {swapped}."
            return {"ok": True, "state": "used", "reply": reply, "entry": entry.id}
        if button == "have_it":
            pc = _onpc()
            fn = getattr(pc, "after_have_it", None) if pc is not None else None
            if callable(fn):
                try:
                    import inspect

                    params = inspect.signature(fn).parameters
                    kw = {"since": o.get("opened_at"), "on_done": lambda g: self._asset_arrived(offer_id, g, by)}
                    got = fn(root, c, need, **{k: v for k, v in kw.items() if k in params}) or {}
                except Exception as e:  # noqa: BLE001 - its own words, or a plain line
                    got = {"state": "waiting_pc", "text": str(e) or "I couldn't add it yet; I'll try again on your PC."}
            else:
                got = {"state": "waiting_pc", "text": "I'll add it on your PC: keep the file you saved in your "
                                                      "Downloads folder. If your PC isn't on, it waits for it."}
            state = got.get("state") if got.get("state") in OFFER_STATES else "waiting_pc"
            now = offer(root, offer_id) or {}
            if now.get("state") in ("added", "used"):  # the PC side's job already ended (on_done): keep its answer
                state = now["state"]
            else:
                _set_offer(root, offer_id, state=state, entry=got.get("entry") or "", by=by)
            self._asset_idea(offer_id, True)
            reply = str(got.get("text") or "")
            if got.get("entry"):
                from ..assets import ledger

                e = ledger.get(root, str(got["entry"]))
                if e is not None:
                    self._asset_git()
                    swapped = self._assets_swap(o, e)
                    if swapped:
                        reply += f" It replaces {swapped}."
            return {"ok": True, "state": state, "reply": reply}
        return {"ok": False, "state": o["state"], "reply": "That button isn't one the app knows. Refresh the chat."}

    def _asset_arrived(self, offer_id: str, got: dict[str, Any], by: str = "owner") -> None:
        """The PC side's job ended (an Unreal asset arrived after Add to Project, or didn't): the offer, the git
        rules and the tasks it replaces follow, as for a tap."""
        state = got.get("state") if got.get("state") in OFFER_STATES else "waiting_pc"
        _set_offer(self.project.root, offer_id, state=state, entry=got.get("entry") or "", by=by,
                   note=str(got.get("text") or "")[:300])
        if got.get("entry"):
            from ..assets import ledger

            e = ledger.get(self.project.root, str(got["entry"]))
            o = offer(self.project.root, offer_id)
            if e is not None and o is not None:
                self._asset_git()
                self._assets_swap(o, e)
                self._journal("note", f"ready-made asset added on the PC: {e.name} ({e.source}, {e.licence})")

    def _asset_git(self) -> None:
        from ..assets import gitrules

        pa = project_assets(self.project.root)
        try:
            gitrules.apply(self.project.root, gitrules.plan(self.project.root, public_repo=pa["public_repo"],
                                                            lfs_ok=pa["lfs_ok"] and self._asset_settings().get("lfs")),
                           own_app=pa["own_app"])
        except Exception as e:  # noqa: BLE001 - the release check says what is wrong
            self.emit("assets_note", {"note": f"the git rules couldn't be written ({type(e).__name__})"})

    def _asset_idea(self, offer_id: str, accepted: bool) -> None:
        doc = self.project.plan_doc()
        if not doc:
            return
        hit = [i for i in doc.get("ideas", []) if i.get("asset") == offer_id]
        if not hit:
            return
        for i in hit:
            i["state"] = "accepted" if accepted else "rejected"
        self.project.save_plan_doc(doc)

    def _assets_swap(self, o: dict[str, Any], entry) -> str:
        """The tasks the asset replaces are put aside and one task fits it in. Only before the run has started on
        them (pending tasks); while a run is going nothing is moved. Returns "T3 and T4" or ""."""
        from ..core.models import utcnow
        from .orchestrator import Task

        if self.project.meta().get("status") == "running":
            return ""
        with self._lock:
            tasks = self.project.tasks()
            gone = [t for t in tasks if t.id in (o.get("replaces") or []) and t.status == "pending"]
            if not gone:
                return ""
            ids = {t.id for t in gone}
            used = {t.id for t in tasks}
            n = 1
            while f"T{n}" in used:
                n += 1
            store = not entry.public_repo_ok
            where = entry.folder or ", ".join(entry.content_paths) or "the project"
            deps = [d for t in gone for d in t.depends_on if d not in ids]
            fit = Task(
                id=f"T{n}", title=f"Fit in the ready-made {entry.name}"[:120], role=self._asset_fit_role(gone),
                description=(f"Use the ready-made asset “{entry.name}” (its files are in {where}) in place of what "
                             f"these tasks would have made: {'; '.join(t.title for t in gone)}. "
                             + (str(o.get("fit") or "") + " " if o.get("fit") else "")
                             + "Don't change its files; build around them."
                             + (" Its files never leave this PC and are never sent to a model." if store else "")),
                acceptance=f"The project uses the files from {where}, unchanged.",
                depends_on=list(dict.fromkeys(deps)), section=gone[0].section, goal_index=gone[0].goal_index,
                tags=[FIT_TAG] + ([PC_TAG] if store else []), added_by="assets",
                files=[where] if entry.folder else [])
            for t in gone:
                # put aside as done, the way the owner's Skip does: a run finishes when every task is done
                t.status, t.parked = "done", f"replaced by the ready-made {entry.name}"
                t.summary = t.parked
            for t in tasks:
                if t.id not in ids:
                    t.depends_on = list(dict.fromkeys(fit.id if d in ids else d for d in t.depends_on))
            tasks.append(fit)
            self.project.save_tasks(tasks)
            doc = self.project.plan_doc()
            if doc:
                doc["estimate"] = self._estimate([t for t in tasks if t.status == "pending"], doc.get("has_ui"))
                doc.setdefault("history", []).append({
                    "at": utcnow(), "version": doc.get("version", 1), "by": "assets",
                    "change": f"the ready-made {entry.name} replaces {', '.join(sorted(ids))}",
                    "diff": {"added": [fit.id], "removed": sorted(ids), "changed": [], "unchanged": 0}})
                self.project.save_plan_doc(doc, tasks)
        try:
            self._publish_plan()
        except Exception:  # noqa: BLE001
            pass
        self.emit("assets_swap", {"asset": entry.id, "replaced": sorted(ids), "fit": fit.id})
        names = sorted(ids, key=lambda x: (len(x), x))
        return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]

    # -- 6. the builders ------------------------------------------------------------------------------------------------
    def _assets_worker_part(self, task) -> str:
        return assets_text(self.project.root)

    def _asset_files_here(self, folders: list[str]) -> bool:
        from .. import sync

        if sync.this_machine().get("kind") != "pc":
            return False
        return all((self.project.root / f).exists() for f in folders)

    def _assets_ready(self, ready: list[Any]) -> list[Any]:
        """Tasks that need store-only files run only where those files are (the owner's PC)."""
        from ..assets import ledger

        folders = ledger.store_only_folders(self.project.root)
        if not folders or not ready:
            return ready

        def needs(t) -> bool:
            if PC_TAG in (t.tags or []):
                return True
            text = f"{t.description} {' '.join(t.files or [])}"
            return any(f in text for f in folders)

        if self._asset_files_here(folders):
            return ready
        held = [t for t in ready if needs(t)]
        for t in held:
            self._attention(f"assets_pc:{t.id}", f"Task {t.id} “{t.title}” uses files that stay on your PC, so it "
                            "runs there. Open the project on your PC to carry on.")
        return [t for t in ready if t not in held]

    # -- 7. before release ------------------------------------------------------------------------------------------------
    def _assets_step(self, tasks) -> str | None:
        root = self.project.root
        if not has_assets(root):
            return None
        rep = run_check(root)
        self.emit("assets_check", {"ok": rep["ok"], "headline": rep["headline"]})
        if rep["ok"]:
            self._resolved("assets_check", note=rep["headline"])
            return None
        first = rep["problems"][0]["text"] if rep["problems"] else ""
        self._set_status("blocked", pause="assets")
        self._attention("assets_check", f"{rep['headline']}. {first}",
                        details="\n".join(p["text"] for p in rep["problems"]))
        try:
            from .. import chat as chatmod
            from .. import chatstore

            me = chatstore.me()
            chatstore.append(chatmod.home_of(None), self._hub(), chat_of(root, self.cfg, self._hub()),
                             {"who": "project", "seat": me["id"], "device": me["name"],
                              "text": f"{rep['headline']}. {first} Open Ready-made assets on the project's page to fix it."})
        except Exception:  # noqa: BLE001
            pass
        return "blocked"
