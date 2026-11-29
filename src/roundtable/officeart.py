"""The office's pixel art: the quote, the sample sheet, then the rest, never past $10 (wave 9).

Every piece is in ``ui/static/office/manifest.json`` (its prompt, Retro Diffusion style, size and options), made
by Retro Diffusion, never drawn in code. The steps, each waiting for the one before:

1. ``quote(provider)``: ``check_cost`` for every piece (Retro Diffusion's own price check: it spends nothing),
   summed, with the sample sheet's share. Over ``TRIM_AT`` ($8, leaving $2 for second tries) the pieces the
   office can do without are left out, most dispensable first, and the quote says which.
2. ``make(provider, "sample", ...)``: the sample pieces (the wall, one agent's walk and work, the desk, the shelf
   and two bubbles), at most ``SAMPLE_CAP_USD`` a try, laid side by side on one sheet by Pillow (arranging finished
   pictures, not drawing). ``sample_ask`` is the one card the owner answers: Make the rest, Try the sample again,
   or Stop here. Both paid answers carry ``confirm``, so no timer and no autopilot can give them, and the card is
   answered on the PC only.
3. ``make(provider, "rest", ...)``: only after ``approve``. Every call is reserved first and settled with the real
   charge (``reserve`` / ``settle`` / ``release`` under one lock), against ``CAP_USD`` for everything ever spent
   in that spend file. A piece that would pass the cap is never asked for; a failed piece is tried once more.
   ``remake`` makes one piece again, priced, inside the same cap.

Where things are, for the app (``paths(app)``)::

    <app home>/office-art/office-art-spend.jsonl   one line per paid piece: {at, piece, stage, style, cost_usd}
    <app home>/office-art/office-art-state.json    {sample: {...}, approved, stopped, files: {id: name}, ...}
    <app home>/office-art/pieces/                  the pictures, and sample-sheet.png

The shipped art lives next to the manifest (``ui/static/office/``), made by the coordinator with the CLI.
"""

from __future__ import annotations

import base64
import json
import threading
import uuid
from pathlib import Path
from typing import Any

from .core.models import utcnow

CAP_USD = 10.0
SAMPLE_CAP_USD = 1.5
TRIM_AT = 8.0  # the quote leaves $2 of the cap for second tries
MANIFEST = Path(__file__).parent / "ui" / "static" / "office" / "manifest.json"
STATE_NAME = "office-art-state.json"
SPEND_NAME = "office-art-spend.jsonl"
SHEET_NAME = "sample-sheet.png"
PICTURE_EXTS = ("png", "gif", "webp")
SHEET_GAP = 8
SHEET_BACK = (10, 10, 15, 255)  # the Eclipse near-black behind the laid-out pieces
# the least the view needs to open: the room, a desk and one figure that can walk and work
REQUIRED = ("wall", "floor", "desk")

_LOCK = threading.Lock()
_HELD: dict[str, dict[str, float]] = {}  # spend file -> {token: dollars held for a call not yet settled}


class OfficeArtError(ValueError):
    """A plain-words reason the office art can't go on (shown to the owner as it is)."""


class OfficeCapReached(OfficeArtError):
    """The piece would take the office art past its cap: it is not asked for."""


# -- the manifest --------------------------------------------------------------------------------------------------
def _doc(path: Path | None = None) -> dict[str, Any]:
    try:
        doc = json.loads((path or MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def manifest() -> list[dict[str, Any]]:
    """Every piece: ``{id, file, style, width, height, prompt, options, stage: "sample" | "rest"}`` (plus ``kind``,
    and where it applies ``sheet``, ``draw``, ``agent`` and ``trim``: higher is left out first when the quote is too
    dear; no ``trim`` means the office needs it)."""
    return [dict(p) for p in _doc().get("pieces") or [] if isinstance(p, dict) and p.get("id")]


def layout() -> dict[str, Any]:
    """The room, the props' places, the spots the figures stand at, and which pieces each figure and bubble uses."""
    return {k: v for k, v in _doc().items() if k != "pieces"}


def _piece(piece_id: str) -> dict[str, Any]:
    p = next((p for p in manifest() if p["id"] == piece_id), None)
    if p is None:
        raise OfficeArtError(f"There's no office piece called {piece_id!r}.")
    return p


def _opts(piece: dict[str, Any]) -> dict[str, Any]:
    return {"width": int(piece["width"]), "height": int(piece["height"]), **(piece.get("options") or {})}


# -- the quote ---------------------------------------------------------------------------------------------------
def _known_styles(provider) -> set[str] | None:
    fn = getattr(provider, "styles", None)
    if not callable(fn):
        return None
    try:
        return set(fn() or {})
    except Exception:  # noqa: BLE001 - the list couldn't be read: the price check says what's wrong
        return None


def _money(x: float) -> str:
    return f"${x:.2f}"


def quote(provider) -> dict[str, Any]:
    """``{"pieces": [{id, usd}], "sample_usd", "total_usd", "cap": 10.0}``; spends nothing.

    Also ``rest_usd``, ``left_out`` ([{id, usd, why}]: trimmed to stay under $8), ``problems`` ([{id, why}]: a style
    the service doesn't offer, or a price it couldn't give), ``ok`` and ``words`` (one plain sentence)."""
    out: dict[str, Any] = {"pieces": [], "sample_usd": 0.0, "rest_usd": 0.0, "total_usd": 0.0, "cap": CAP_USD,
                           "trim_at": TRIM_AT, "left_out": [], "problems": [], "ok": False}
    if provider is None or not callable(getattr(provider, "check_cost", None)):
        out["words"] = "Retro Diffusion isn't set up yet, so the office art can't be priced. Add its key in Models."
        return out
    known = _known_styles(provider)
    priced: list[dict[str, Any]] = []
    for p in manifest():
        if known is not None and p["style"] not in known and "rd_" + p["style"] in known:
            p["style"] = "rd_" + p["style"]  # Retro Diffusion put "rd_" in front of its older style names (Nov 2026)
        if known is not None and p["style"] not in known:
            out["problems"].append({"id": p["id"], "why": f"Retro Diffusion doesn't offer the style {p['style']!r} any more."})
            continue
        try:
            usd = float(provider.check_cost(p["style"], p["prompt"], _opts(p)))
        except Exception as e:  # noqa: BLE001 - one price that can't be had: said, not guessed
            out["problems"].append({"id": p["id"], "why": f"Couldn't get its price ({str(e)[:160]})."})
            continue
        priced.append({"id": p["id"], "usd": round(usd, 4), "stage": p["stage"], "trim": p.get("trim")})
    # too dear: leave out the pieces the office can do without, the most dispensable group first
    total = sum(x["usd"] for x in priced)
    for level in sorted({x["trim"] for x in priced if x["trim"] is not None and x["stage"] == "rest"}, reverse=True):
        if total <= TRIM_AT:
            break
        for x in [x for x in priced if x["trim"] == level and x["stage"] == "rest"]:
            priced.remove(x)
            total -= x["usd"]
            out["left_out"].append({"id": x["id"], "usd": x["usd"], "why": "Left out to keep the whole under "
                                                                           f"{_money(TRIM_AT)}."})
    out["pieces"] = [{"id": x["id"], "usd": x["usd"], "stage": x["stage"]} for x in priced]
    out["sample_usd"] = round(sum(x["usd"] for x in priced if x["stage"] == "sample"), 4)
    out["total_usd"] = round(sum(x["usd"] for x in priced), 4)
    out["rest_usd"] = round(out["total_usd"] - out["sample_usd"], 4)
    missing_sample = [p["id"] for p in manifest() if p["stage"] == "sample" and p["id"] not in {x["id"] for x in priced}]
    if out["problems"] and missing_sample:
        out["words"] = (f"Couldn't price {len(out['problems'])} of the pieces, among them the sample's. Look at the "
                        "problems under More, then try the quote again.")
    elif out["sample_usd"] > SAMPLE_CAP_USD:
        out["words"] = (f"The sample sheet would cost {_money(out['sample_usd'])}, more than its "
                        f"{_money(SAMPLE_CAP_USD)}. The manifest needs smaller pieces first.")
    elif out["total_usd"] > TRIM_AT:
        out["words"] = (f"Even with pieces left out the office would cost {_money(out['total_usd'])}, more than "
                        f"{_money(TRIM_AT)}. The manifest needs fewer or smaller pieces first.")
    else:
        out["ok"] = True
        out["words"] = (f"The office costs about {_money(out['total_usd'])}: the sample sheet first "
                        f"({_money(out['sample_usd'])}), then the rest ({_money(out['rest_usd'])}) once you like it. "
                        f"Never more than {_money(CAP_USD)} in all.")
        if out["left_out"]:
            out["words"] += f" {len(out['left_out'])} pieces left out to keep it under {_money(TRIM_AT)}."
        if out["problems"]:
            out["words"] += f" {len(out['problems'])} pieces couldn't be priced and won't be made."
    return out


# -- the money: reserve, then settle with the real charge -------------------------------------------------------------
def _rows(spent_file: Path | str) -> list[dict[str, Any]]:
    try:
        lines = Path(spent_file).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for ln in lines:
        try:
            row = json.loads(ln)
        except ValueError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def spent(spent_file: Path | str, stage: str | None = None) -> float:
    """Dollars already charged for the office art in this spend file (one stage's, when named)."""
    return round(sum(float(r.get("cost_usd") or 0.0) for r in _rows(spent_file)
                     if stage is None or r.get("stage") == stage), 6)


def _key(spent_file: Path | str) -> str:
    return str(Path(spent_file).resolve())


def held(spent_file: Path | str) -> float:
    with _LOCK:
        return round(sum(_HELD.get(_key(spent_file), {}).values()), 6)


def reserve(spent_file: Path | str, usd: float, cap: float = CAP_USD) -> str:
    """Hold ``usd`` for one call, under one lock, if what was spent, what is held and this stay within ``cap``
    (never above ``CAP_USD``); raises ``OfficeCapReached`` otherwise. Returns the token to settle or release."""
    cap = min(float(cap), CAP_USD)
    usd = max(0.0, float(usd or 0.0))
    with _LOCK:
        hold = _HELD.setdefault(_key(spent_file), {})
        if spent(spent_file) + sum(hold.values()) + usd > cap + 1e-9:
            raise OfficeCapReached(f"That would take the office art past its {_money(cap)} cap, so it isn't asked for.")
        token = uuid.uuid4().hex
        hold[token] = usd
        return token


def settle(spent_file: Path | str, token: str, real_usd: float, row: dict[str, Any]) -> None:
    """The call was made: write its real charge (one whole line) and let the hold go."""
    p = Path(spent_file)
    line = json.dumps({"at": utcnow(), **row, "cost_usd": round(float(real_usd or 0.0), 6)}) + "\n"
    with _LOCK:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(line)
        _HELD.get(_key(p), {}).pop(token, None)


def release(spent_file: Path | str, token: str) -> None:
    """The call failed or was refused: nothing was charged, the hold goes."""
    with _LOCK:
        _HELD.get(_key(spent_file), {}).pop(token, None)


# -- the state: what was made, and the owner's yes -------------------------------------------------------------------
def _state_path(spent_file: Path | str) -> Path:
    return Path(spent_file).with_name(STATE_NAME)


def state(spent_file: Path | str) -> dict[str, Any]:
    try:
        st = json.loads(_state_path(spent_file).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    st = st if isinstance(st, dict) else {}
    st.setdefault("files", {})
    st.setdefault("approved", False)
    st.setdefault("stopped", False)
    return st


def _save_state(spent_file: Path | str, st: dict[str, Any]) -> None:
    p = _state_path(spent_file)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name("." + p.name + ".tmp")
    tmp.write_text(json.dumps(st, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def approve(spent_file: Path | str) -> dict[str, Any]:
    """The owner's yes to the sample sheet: only then may ``make(..., "rest", ...)`` run."""
    with _LOCK:
        st = state(spent_file)
        if not st.get("sample"):
            raise OfficeArtError("There's no sample sheet to approve yet. Make the sample first.")
        st.update(approved=True, stopped=False, approved_at=utcnow())
        _save_state(spent_file, st)
    return st


def stop(spent_file: Path | str) -> dict[str, Any]:
    """"Stop here": nothing more is made; the sample stays. The card goes away."""
    with _LOCK:
        st = state(spent_file)
        st.update(stopped=True, stopped_at=utcnow())
        _save_state(spent_file, st)
    return st


# -- making the pieces --------------------------------------------------------------------------------------------
def _ext(data: bytes, given: str) -> str:
    if data[:4] == b"GIF8":
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    return given if given in PICTURE_EXTS else "png"


def _write_piece(out: Path, piece: dict[str, Any], data: bytes, ext: str) -> str:
    out.mkdir(parents=True, exist_ok=True)
    name = f"{piece['id']}.{_ext(data, ext)}"
    for old in PICTURE_EXTS:  # one picture per piece: an older try is kept aside, never deleted
        prev = out / f"{piece['id']}.{old}"
        if prev.exists():
            prev.replace(out / f".{piece['id']}.{old}.old")
    (out / name).write_bytes(data)
    return name


def _input_from(piece: dict[str, Any], out: Path, files: dict[str, str] | None) -> dict[str, Any]:
    """A piece drawn from another piece's first frame (``from: {piece}``), so a figure's working animation shows the
    same figure as its walk (the sample of 29 November 2026 drew a different person in a painted room otherwise).
    The frame is centred on a see-through canvas of the piece's size and sent as Retro Diffusion's input image."""
    src = (piece.get("from") or {}).get("piece")
    f = _find(out, src, files) if src else None
    if f is None:
        return {}
    import base64
    import io

    from PIL import Image

    im = Image.open(f).convert("RGBA")
    sheet = next((p.get("sheet") for p in manifest() if p["id"] == src), None) or {"cols": 1, "rows": 1}
    fw, fh = im.width // int(sheet.get("cols") or 1), im.height // int(sheet.get("rows") or 1)
    rows = (next((p.get("sheet") for p in manifest() if p["id"] == src), None) or {}).get("rows_are") or []
    r = rows.index("down") if "down" in rows else 0  # the figure facing us, not its back
    cell = im.crop((0, r * fh, fw, r * fh + fh))
    w, h = int(piece["width"]), int(piece["height"])
    k = max(1, min(w // max(fw, 1), h // max(fh, 1)))
    if k > 1:
        cell = cell.resize((fw * k, fh * k), Image.NEAREST)
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    canvas.paste(cell, ((w - cell.width) // 2, (h - cell.height) // 2), cell)
    buf = io.BytesIO()
    canvas.save(buf, "PNG")
    return {"input_image": base64.b64encode(buf.getvalue()).decode("ascii")}


def _one(provider, piece: dict[str, Any], est: float, out: Path, spent_file: Path, stage: str,
         cap: float) -> tuple[str, Any]:
    """Make one piece: reserve, call, settle; a failed call is released and tried once more.
    ("made", (file, usd)) | ("skipped", why) | ("failed", why)."""
    why = ""
    for _attempt in (1, 2):
        try:
            token = reserve(spent_file, est, cap)
        except OfficeCapReached as e:
            return "skipped", str(e)
        try:
            extra = _input_from(piece, out, state(spent_file).get("files"))
            data, ext, usage = provider.generate(piece["style"], piece["prompt"],
                                                 {"style": piece["style"], **_opts(piece), **extra})
        except Exception as e:  # noqa: BLE001 - refused or failed: nothing charged, try once more
            release(spent_file, token)
            why = str(e)[:200]
            continue
        real = getattr(usage, "cost_usd", None)
        real = est if real is None else float(real)
        settle(spent_file, token, real, {"piece": piece["id"], "stage": stage, "style": piece["style"]})
        return "made", (_write_piece(out, piece, data, ext), real)
    return "failed", f"Didn't work twice: {why}"


def _find(out: Path, piece_id: str, files: dict[str, str] | None = None) -> Path | None:
    name = (files or {}).get(piece_id)
    if name and (out / name).is_file():
        return out / name
    for ext in PICTURE_EXTS:
        p = out / f"{piece_id}.{ext}"
        if p.is_file():
            return p
    return None


def make(provider, stage: str, out, spent_file) -> dict[str, Any]:
    """Make the pieces of ``stage`` ("sample" or "rest") into ``out``, each reserved then settled in ``spent_file``.

    Returns ``{made: [ids], skipped: [{id, why}], failed: [{id, why}], usd, spent, stage, words}`` (and ``sheet``
    for the sample). Raises ``OfficeArtError`` with plain words when the step may not run."""
    if stage not in ("sample", "rest"):
        raise OfficeArtError('Say which part to make: "sample" or "rest".')
    out, spent_file = Path(out), Path(spent_file)
    st = state(spent_file)
    if stage == "rest" and not st.get("approved"):
        raise OfficeArtError("The rest of the office waits for your yes to the sample sheet. Look at the sample "
                             "first, then choose Make the rest.")
    if stage == "sample" and st.get("approved"):
        raise OfficeArtError("You've already said yes to the sample, so it isn't made again. Make the rest, or one "
                             "piece again from its card.")
    q = quote(provider)
    if not q["ok"]:
        raise OfficeArtError(q["words"])
    price = {x["id"]: x["usd"] for x in q["pieces"]}
    todo = [p for p in manifest() if p["id"] in price and p["stage"] == stage]
    if stage == "rest":
        todo = [p for p in todo if not _find(out, p["id"], st.get("files"))]
        cap = CAP_USD
    else:
        if sum(price[p["id"]] for p in todo) > SAMPLE_CAP_USD:
            raise OfficeArtError(f"The sample would cost more than {_money(SAMPLE_CAP_USD)}. Nothing was made.")
        # a try of the sample never passes its own cap, nor the whole one
        cap = min(CAP_USD, spent(spent_file) + held(spent_file) + SAMPLE_CAP_USD)
    made, skipped, failed, usd = [], [], [], 0.0
    for p in todo:
        kind, res = _one(provider, p, price[p["id"]], out, spent_file, stage, cap)
        if kind == "made":
            name, cost = res
            made.append(p["id"])
            usd += cost
            with _LOCK:
                st2 = state(spent_file)
                st2["files"][p["id"]] = name
                _save_state(spent_file, st2)
        else:
            (skipped if kind == "skipped" else failed).append({"id": p["id"], "why": res})
    res: dict[str, Any] = {"made": made, "skipped": skipped, "failed": failed, "usd": round(usd, 6),
                           "spent": spent(spent_file), "cap": CAP_USD, "stage": stage}
    with _LOCK:
        st = state(spent_file)
        if stage == "sample":
            sheet = sample_sheet(out, st.get("files"))
            tries = int((st.get("sample") or {}).get("tries") or 0) + 1
            st["sample"] = {"at": utcnow(), "usd": round(usd, 6), "sheet": sheet.name if sheet else "", "tries": tries,
                            "rest_usd": q["rest_usd"], "left_out": q["left_out"]}
            st.update(approved=False, stopped=False)
            res["sheet"] = str(sheet) if sheet else ""
        else:
            st["rest"] = {"at": utcnow(), "usd": round(usd, 6), "made": len(made),
                          "missing": [x["id"] for x in skipped + failed]}
            st["room_asked"], st["room_ok"] = utcnow(), False  # used once the owner has seen the finished room
        _save_state(spent_file, st)
    what = "sample sheet" if stage == "sample" else "rest of the office"
    words = f"Made {len(made)} piece{'s' if len(made) != 1 else ''} of the {what} for {_money(usd)}"
    words += f" ({_money(res['spent'])} of {_money(CAP_USD)} spent in all)."
    if skipped:
        words += f" {len(skipped)} not asked for: they would pass the cap."
    if failed:
        words += f" {len(failed)} didn't work twice: make them again from their cards."
    res["words"] = words
    return res


def remake(provider, piece_id: str, out, spent_file, confirm: bool = False, note: str = "") -> dict[str, Any]:
    """One piece made again (the owner disliked it, or the art checker flagged it): its price first; with ``confirm``
    it is made, inside the cap. ``note``: what to put right, added to the piece's description for this try only."""
    out, spent_file = Path(out), Path(spent_file)
    p = _piece(piece_id)
    if note.strip():
        p["prompt"] = f"{p['prompt']} Make sure: {' '.join(note.split())[:400]}"
    st = state(spent_file)
    if p["stage"] == "rest" and not st.get("approved"):
        raise OfficeArtError("That piece is part of the rest, which waits for your yes to the sample sheet.")
    try:
        est = float(provider.check_cost(p["style"], p["prompt"], _opts(p)))
    except Exception as e:  # noqa: BLE001 - no price, no call
        raise OfficeArtError(f"Couldn't get the price of {piece_id} ({str(e)[:160]}). Try again in a minute.") from e
    left = round(CAP_USD - spent(spent_file) - held(spent_file), 6)
    if not confirm:
        return {"made": False, "id": piece_id, "usd": est, "left": left, "fits": est <= left + 1e-9,
                "words": (f"Making {piece_id} again costs about {_money(est)}; {_money(max(0.0, left))} of the "
                          f"{_money(CAP_USD)} is left." if est <= left + 1e-9 else
                          f"Making {piece_id} again ({_money(est)}) would pass the {_money(CAP_USD)} cap.")}
    kind, res = _one(provider, p, est, out, spent_file, p["stage"], CAP_USD)
    if kind != "made":
        return {"made": False, "id": piece_id, "usd": 0.0, "words": res}
    name, cost = res
    with _LOCK:
        st = state(spent_file)
        st["files"][piece_id] = name
        _save_state(spent_file, st)
    if p["stage"] == "sample" and not st.get("approved"):
        sample_sheet(out, st["files"])
    return {"made": True, "id": piece_id, "usd": cost, "spent": spent(spent_file),
            "words": f"Made {piece_id} again for {_money(cost)}."}


# -- the sample sheet: finished pictures laid side by side (arranging, not drawing) -----------------------------------
def _first_frame_size(im, piece: dict[str, Any]) -> tuple[int, int]:
    sheet = piece.get("sheet") or {}
    cols, rows = int(sheet.get("cols") or 1), int(sheet.get("rows") or 1)
    return max(1, im.width // cols), max(1, im.height // rows)


def room_preview(out, files: dict[str, str] | None = None) -> Path | None:
    """The finished room as the app draws it (office.js): the wall, windows, floor and props, every figure seated
    behind a desk on its working loop's first frame, one walking in front, and a bubble – the picture to look at
    before the art is used (29 November 2026: a working loop drawn as a stack of frames and figures with their own
    desks were only seen once shipped). ``room-preview.png`` in ``out``, scaled up 3 times; None without Pillow or
    without the pieces it needs."""
    try:
        from PIL import Image
    except ImportError:
        return None
    out = Path(out)
    doc = {**layout(), "pieces": {p["id"]: p for p in manifest()}}
    room = doc.get("room") or {}
    W, H = int(room.get("width") or 384), int(room.get("height") or 216)

    def pic(pid):
        f = _find(out, pid, files) if pid else None
        return Image.open(f).convert("RGBA") if f else None

    def frame(pid, col=0, row=0):
        im = pic(pid)
        if im is None:
            return None
        sh = doc["pieces"].get(pid, {}).get("sheet") or {"cols": 1, "rows": 1}
        fw, fh = im.width // int(sh.get("cols") or 1), im.height // int(sh.get("rows") or 1)
        return im.crop((col * fw, row * fh, col * fw + fw, row * fh + fh))

    def put(canvas, im, x, y, w=None, h=None):
        if im is not None:
            canvas.alpha_composite(im.resize((int(w or im.width), int(h or im.height)), Image.NEAREST), (int(x), int(y)))

    wall, floor = pic(room.get("wall")), pic(room.get("floor"))
    if wall is None or floor is None:
        return None
    img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    wh = int(room.get("wall_height") or 64)
    for x in range(0, W, 64):
        put(img, wall, x, 0, 64, wh)
    for x in room.get("windows_at") or []:
        put(img, pic(room.get("window")), x, 0, 64, wh)
    for y in range(wh, H, 64):
        for x in range(0, W, 64):
            put(img, floor, x, y, 64, 64)
    props = doc.get("props") or []

    def prop(p):
        d = doc["pieces"].get(p["piece"], {}).get("draw")
        put(img, pic(p["piece"]), p["x"], p["y"], *(d or (None, None)))

    for p in props:
        if p["piece"] != "desk":
            prop(p)
    actor = doc.get("actor") or {}
    aw, ah = actor.get("draw") or [48, 48]
    fx, fy = actor.get("feet") or [24, 44]
    agents = list((doc.get("agents") or {}).values())
    desk_h = (doc["pieces"].get("desk", {}).get("draw") or [0, 40])[1]
    layered = [(p["y"] + desk_h, 1, ("desk", p)) for p in props if p["piece"] == "desk"]
    layered += [(sy, 0, ("fig", (sx, sy, ag))) for (sx, sy), ag in zip((doc.get("spots") or {}).get("desk") or [], agents)]
    for _z, _o, (kind, it) in sorted(layered, key=lambda t: (t[0], t[1])):  # back to front, as office.js draws
        if kind == "desk":
            prop(it)
        else:
            sx, sy, ag = it
            put(img, frame(ag.get("work")), sx - fx, sy - fy, aw, ah)
    mid = ((doc.get("spots") or {}).get("mailbox") or [[W // 4, H - 20]])[0]  # the walker on open floor
    mid = [mid[0] + 40, mid[1]]
    if agents:
        wk = agents[-1].get("walk")
        rows = (doc["pieces"].get(wk, {}).get("sheet") or {}).get("rows_are") or ["down"]
        put(img, frame(wk, 0, rows.index("down") if "down" in rows else 0), mid[0] - fx, mid[1] - fy, aw, ah)
        bubs = doc.get("bubbles") or {}
        bub = bubs.get("question") or next(iter(bubs.values()), None)
        if bub:
            d = doc["pieces"].get(bub, {}).get("draw") or [20, 20]
            put(img, pic(bub), mid[0] - d[0] / 2, mid[1] - fy - d[1] - int(actor.get("bubble_above") or 0) + 12, *d)
    path = out / "room-preview.png"
    img.resize((W * 3, H * 3), Image.NEAREST).save(path)
    return path


LOOPS_NAME = "room-loops.png"


def loops_strip(out, files: dict[str, str] | None = None) -> Path | None:
    """One row per figure: every frame of its working loop left to right, a gap, then its walk facing down, left,
    right and up (each direction's first frame) – so the art checker sees each loop and each turn whole. Laid out,
    not drawn: ``room-loops.png`` in ``out``; None without Pillow or figures."""
    try:
        from PIL import Image
    except ImportError:
        return None
    out = Path(out)
    pieces = {p["id"]: p for p in manifest()}
    rows = []
    for ag in (layout().get("agents") or {}).values():
        cells = []
        for pid, every in ((ag.get("work"), True), (ag.get("walk"), False)):
            f = _find(out, pid, files) if pid else None
            if f is None:
                continue
            im = Image.open(f).convert("RGBA")
            sh = pieces.get(pid, {}).get("sheet") or {"cols": 1, "rows": 1}
            cols, nrows = int(sh.get("cols") or 1), int(sh.get("rows") or 1)
            fw, fh = im.width // cols, im.height // nrows
            order = sh.get("rows_are") or []
            walk_rows = [order.index(d) for d in ("down", "left", "right", "up") if d in order] or list(range(nrows))
            spots = [(c, r) for r in range(nrows) for c in range(cols)] if every else [(0, r) for r in walk_rows]
            dw, dh = (layout().get("actor") or {}).get("draw") or [fw, fh]  # every frame at the size the app draws it
            cells.append([im.crop((c * fw, r * fh, c * fw + fw, r * fh + fh)).resize((int(dw), int(dh)), Image.NEAREST)
                          for c, r in spots])
        if cells:
            rows.append(cells)
    if not rows:
        return None
    gap = SHEET_GAP
    width = max(sum(sum(c.width for c in grp) for grp in row) + gap * (len(row) + 1) for row in rows)
    heights = [max(c.height for grp in row for c in grp) for row in rows]
    height = sum(heights) + gap * (len(rows) + 1)
    scale = max(1, min(3, 1568 // max(width, height)))
    sheet = Image.new("RGBA", (width, height), SHEET_BACK)
    y = gap
    for row, rh in zip(rows, heights):
        x = gap
        for grp in row:
            for c in grp:
                sheet.alpha_composite(c, (x, y + (rh - c.height) // 2))
                x += c.width
            x += gap
        y += rh + gap
    path = out / LOOPS_NAME
    sheet.resize((width * scale, height * scale), Image.NEAREST).save(path, "PNG")
    return path


def review_pictures(out, files: dict[str, str] | None = None) -> list[tuple[str, Path]]:
    """What the art checker is shown: the finished room, then every working loop and walk side by side."""
    pics = []
    room = room_preview(out, files)
    if room is not None:
        pics.append(("the finished room as Home shows it", room))
    strip = loops_strip(out, files)
    if strip is not None:
        pics.append(("each figure's working loop (all its frames, left to right), then its walk facing down, left, "
                     "right and up", strip))
    return pics


def room_context() -> str:
    """What the art checker is told about the room and its pieces (the ids a finding may name)."""
    lay = layout()
    names = list((lay.get("agents") or {}))
    lines = ["A calm late-night pixel-art office for an app's Home screen, seen from the front in a three-quarter "
             "top-down view. Six desks in two rows; a figure sits BEHIND each desk, facing us, working at the "
             "desk's screen – so each screen faces the figure and we see the back of the monitor. One more figure "
             "walks on the open floor with a speech bubble above it. The desks, chairs and screens belong to the "
             "room: a figure's own picture must show only the person (no desk, chair or screen of its own).",
             f"In the second picture the rows are the figures in this order: {', '.join(names)}.",
             "The pieces (name a finding's piece by its id when one piece is to blame):"]
    for p in manifest():
        what = p.get("kind") or "piece"
        extra = ""
        if p.get("sheet"):
            sh = p["sheet"]
            extra = f", a sheet of {sh.get('cols')}×{sh.get('rows')} frames" + (
                f" (rows: {', '.join(sh['rows_are'])})" if sh.get("rows_are") else "")
        lines.append(f"- {p['id']}: {what}{extra}")
    return "\n".join(lines)


def check_room(provider, cfg, out, spent_file, *, journal=None, ledger: bool = False,
               rounds: int | None = None) -> dict[str, Any]:
    """The art checker on the finished room (1.7.7; the owner: "anything it flags is remade automatically, then
    checked again; only once it passes do you get the Use it card"). Looks at ``review_pictures``; each piece a
    finding names is made again with the finding's fix (``remake``, inside the $10 cap), then it looks again – at
    most ``office_rounds`` (2) rounds. The reviews' cost goes in the same spend file (stage ``review``), so the cap
    holds for everything. The result is ``state()["review"]``: {done, looked, ok, rounds, findings, history,
    cost_usd, words}; the Use it card waits for ``done``. ``journal(text)`` is told each round in plain words."""
    from .harness import visualreview as vr

    out, spent_file = Path(out), Path(spent_file)
    s = vr.Settings.from_config(cfg)
    rounds = s.office_rounds if rounds is None else max(0, int(rounds))
    with _LOCK:
        st = state(spent_file)
        st["review"] = {"done": False, "at": utcnow()}
        _save_state(spent_file, st)

    def note(text: str) -> None:
        if journal is not None:
            try:
                journal(text)
            except Exception:  # noqa: BLE001 - the journal is a note
                pass

    def settle_review(token, usd, ref, usage):
        settle(spent_file, token, usd, {"piece": "review", "stage": "review", "model": str(ref)})
        if ledger:
            try:
                from .harness import usage as usagelib

                usagelib.record(usagelib.row_for(ref, usage, usd, vr.ROLE, out.parent))
            except Exception:  # noqa: BLE001 - bookkeeping
                pass

    purse = vr.Purse(lambda usd: reserve(spent_file, usd), settle_review, lambda t: release(spent_file, t))
    ids = {p["id"] for p in manifest()}
    history: list[dict[str, Any]] = []
    res: dict[str, Any] = {}
    for rnd in range(rounds + 1):
        pics = review_pictures(out, state(spent_file).get("files"))
        if not pics:
            res = {"looked": False, "ok": None, "findings": [], "words": "There was no finished room to look at."}
            break
        res = vr.review(pics, "office_room", room_context(), cfg, purse=purse, pieces=ids,
                        avoid_maker="retrodiffusion")
        entry = {"round": rnd, "at": res.get("at"), "looked": res.get("looked"), "ok": res.get("ok"),
                 "findings": res.get("findings") or [], "cost_usd": res.get("cost_usd", 0.0),
                 "model": res.get("model", ""), "words": res.get("words", ""), "remade": []}
        history.append(entry)
        note(f"Office art, check {rnd + 1}: {res.get('words', '')}"
             + "".join(f" – {x}" for x in vr.findings_lines(entry["findings"], 4)))
        if not res.get("looked") or res.get("ok") or rnd == rounds or provider is None:
            break
        fixes: dict[str, list[str]] = {}
        for f in entry["findings"]:
            if f["severity"] in vr.BLOCKING and f.get("piece") in ids:
                fixes.setdefault(f["piece"], []).append(f.get("fix") or f["what"])
        if not fixes:
            break
        for pid, why in fixes.items():
            try:
                r = remake(provider, pid, out, spent_file, confirm=True, note="; ".join(why))
            except OfficeArtError as e:
                r = {"made": False, "words": str(e)}
            entry["remade"].append({"id": pid, "made": bool(r.get("made")), "usd": r.get("usd", 0.0),
                                    "words": r.get("words", "")})
        made = [x["id"] for x in entry["remade"] if x["made"]]
        note(f"Office art: made {len(made)} piece{'s' * (len(made) != 1)} again ({', '.join(made) or 'none'}).")
        if not made:
            break
    summary = {"done": True, "at": utcnow(), "looked": bool(res.get("looked")), "ok": res.get("ok"),
               "rounds": sum(1 for h in history if h["remade"]), "findings": res.get("findings") or [],
               "history": history, "cost_usd": round(sum(float(h.get("cost_usd") or 0) for h in history), 6),
               "words": res.get("words", ""), "why": res.get("why")}
    with _LOCK:
        st = state(spent_file)
        st["review"] = summary
        _save_state(spent_file, st)
    return summary


def sample_sheet(out, files: dict[str, str] | None = None) -> Path | None:
    """The sample pieces side by side on one sheet (``sample-sheet.png`` in ``out``), each whole (an animation's
    whole sheet, so its frames show), scaled up by whole numbers so the pixels stay crisp. None without Pillow or
    without pictures."""
    try:
        from PIL import Image
    except Exception:  # noqa: BLE001 - Pillow is a dependency, but a build without it shows the pieces one by one
        return None
    out = Path(out)
    ims = []
    for p in [p for p in manifest() if p["stage"] == "sample"]:
        f = _find(out, p["id"], files)
        if not f:
            continue
        try:
            im = Image.open(f)
            im.seek(0)
            ims.append(im.convert("RGBA"))
        except Exception:  # noqa: BLE001 - a picture Pillow can't read is left off the sheet
            continue
    if not ims:
        return None
    tallest = max(im.height for im in ims)
    scale = max(1, min(4, 192 // max(1, tallest)))
    ims = [im.resize((im.width * scale, im.height * scale), Image.NEAREST) for im in ims]
    width = sum(im.width for im in ims) + SHEET_GAP * (len(ims) + 1)
    height = max(im.height for im in ims) + 2 * SHEET_GAP
    sheet = Image.new("RGBA", (width, height), SHEET_BACK)
    x = SHEET_GAP
    for im in ims:
        sheet.alpha_composite(im, (x, SHEET_GAP + (height - 2 * SHEET_GAP - im.height) // 2))
        x += im.width + SHEET_GAP
    path = out / SHEET_NAME
    out.mkdir(parents=True, exist_ok=True)
    sheet.save(path, "PNG")
    return path


# -- in the app ---------------------------------------------------------------------------------------------------
def paths(app) -> tuple[Path, Path]:
    """(the pictures' folder, the spend file) in the app's own home folder."""
    base = Path(app._backup_home()) / "office-art"
    return base / "pieces", base / SPEND_NAME


def provider_for(cfg) -> Any:
    """The Retro Diffusion provider from the harness's settings, or None when none is set up."""
    for name, spec in (getattr(cfg, "providers", None) or {}).items():
        if isinstance(spec, dict) and spec.get("type") == "retrodiffusion":
            try:
                return cfg.provider(name)
            except Exception:  # noqa: BLE001 - set up wrongly: treated as not set up
                return None
    return None


def art_dir(app=None) -> Path | None:
    """Where the office's pictures are: those made on this computer when they are complete, else the shipped ones
    next to the manifest; None when neither has what the view needs."""
    dirs = []
    if app is not None:
        try:
            out, spent_file = paths(app)
            st = state(spent_file)
            # pictures made here are used once the owner has looked at the finished room (room_ok); older
            # installs that finished before this check keep theirs
            if st.get("room_ok") or not st.get("rest") or st.get("room_ok") is None and not st.get("room_asked"):
                dirs.append(out)
        except Exception:  # noqa: BLE001 - no home folder (a bare app in tests)
            pass
    dirs.append(MANIFEST.parent)
    for d in dirs:
        if _complete(d):
            return d
    return None


def _complete(d: Path) -> bool:
    if not all(_find(d, pid) for pid in REQUIRED):
        return False
    figures = (layout().get("agents") or {}).values()
    return any(_find(d, f.get("walk", "")) and _find(d, f.get("work", "")) for f in figures if isinstance(f, dict))


def ready(app=None) -> bool:
    """Whether the office has its pictures (else the switch is hidden and the Ring stays)."""
    return art_dir(app) is not None


def room_ask(out: Path, spent_file: Path, st: dict[str, Any]) -> dict[str, Any] | None:
    """The finished room to look at before the made pictures are used (29 November 2026: mistakes were only seen
    once shipped). Use it, or keep the Ring and remake pieces from their cards."""
    from .asks import _ask

    pic = room_preview(out, st.get("files"))
    if pic is None:
        return None
    with _LOCK:
        st2 = state(spent_file)
        if not st2.get("room_asked"):
            st2["room_asked"] = utcnow()
            _save_state(spent_file, st2)
    opts = [{"id": "use", "label": "Use it", "description": "Home's Office view shows this room from now on."},
            {"id": "keep", "label": "Not yet", "description": "The Ring stays. Remake any piece that looks wrong, "
                                                             "then look again."}]
    rev = st.get("review") or {}
    detail, more = "Every agent at a desk, one walking with a bubble – as Home will show it.", ""
    if rev.get("looked") and rev.get("ok"):
        detail += " The art checker looked and found nothing wrong."
    elif rev.get("looked"):
        from .harness.visualreview import BLOCKING, findings_lines

        left = [f for f in rev.get("findings") or [] if f.get("severity") in BLOCKING]
        detail += (f" The art checker still sees {len(left)} thing{'s' * (len(left) != 1)} after "
                   f"{rev.get('rounds', 0)} remake round{'s' * (rev.get('rounds', 0) != 1)}: look under More.")
        more = "\n".join(f"- {x}" for x in findings_lines(left, 12))
    elif rev.get("words"):
        detail += " " + str(rev["words"])
    ask = _ask("officeart", "office_art", "Office art", "Here is the finished office. Use it?", opts,
               recommended="use", detail=detail,
               source={"room_at": st.get("rest", {}).get("at", ""), "checked_at": rev.get("at", "")}, pc_only=True,
               route="/api/office/answer")
    ask["allow_other"] = False
    ask["picture"] = data_url(pic)
    if more:
        ask["more"], ask["more_tip"] = more, "What the art checker still sees"
    return ask


def _reviewing(st: dict[str, Any]) -> bool:
    """The art checker is at work (a check left unfinished over half an hour ago – the app closed – counts as done)."""
    rev = st.get("review") or {}
    if rev.get("done", True):
        return False
    from datetime import datetime, timezone

    try:
        at = datetime.fromisoformat(str(rev.get("at") or "").replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - at).total_seconds() < 1800
    except ValueError:
        return False


def room_ok(spent_file, ok: bool = True) -> None:
    with _LOCK:
        st = state(spent_file)
        st["room_ok"] = bool(ok)
        _save_state(spent_file, st)


def data_url(p: Path) -> str:
    kind = {"gif": "image/gif", "webp": "image/webp"}.get(p.suffix.lstrip(".").lower(), "image/png")
    return f"data:{kind};base64," + base64.b64encode(p.read_bytes()).decode()


def pictures(app=None) -> dict[str, Any]:
    """The view's pictures as data addresses, with the layout: ``{art, pieces: {id: {url, kind, sheet, draw}}, ...}``."""
    d = art_dir(app)
    if d is None:
        return {"art": False, "pieces": {}}
    files = {}
    if app is not None and d == paths(app)[0]:
        files = state(paths(app)[1]).get("files") or {}
    pieces = {}
    for p in manifest():
        f = _find(d, p["id"], files)
        if f:
            pieces[p["id"]] = {"url": data_url(f), "kind": p.get("kind"), "sheet": p.get("sheet"), "draw": p.get("draw")}
    return {"art": True, "pieces": pieces, **layout()}


def sample_ask(app) -> dict[str, Any] | None:
    """The one card once the sample sheet is made: Make the rest, Try the sample again, or Stop here. The paid
    answers carry ``confirm`` (no timer or autopilot can give them); PC only. Answered at ``POST /api/office/answer``."""
    from .asks import _ask

    try:
        out, spent_file = paths(app)
    except Exception:  # noqa: BLE001 - no home folder
        return None
    st = state(spent_file)
    sample = st.get("sample") or {}
    if st.get("approved") and st.get("rest") and not st.get("room_ok") and not st.get("stopped"):
        if _reviewing(st):  # the art checker is still looking or remaking
            return None
        return room_ask(out, spent_file, st)
    if not sample or st.get("approved") or st.get("stopped"):
        return None
    spent_now = spent(spent_file)
    rest = float(sample.get("rest_usd") or 0.0)
    again = float(sample.get("usd") or 0.0)
    opts = [{"id": "rest", "label": f"Make the rest ({_money(rest)})",
             "description": f"Makes the other pieces. Never more than {_money(CAP_USD)} in all; "
                            f"{_money(spent_now)} spent so far.",
             "confirm": f"This spends about {_money(rest)} of your Retro Diffusion credit."}]
    if spent_now + again <= CAP_USD - rest:  # a second sample only while the rest still fits under the cap
        opts.append({"id": "again", "label": f"Try the sample again ({_money(again)})",
                     "description": "Makes the sample pieces again from the same descriptions.",
                     "confirm": f"This spends about {_money(again)} of your Retro Diffusion credit."})
    opts.append({"id": "stop", "label": "Stop here", "description": "Nothing more is made. The Ring stays as it is."})
    detail = (f"The sample cost {_money(again)}. The rest costs about {_money(rest)}."
              + (f" {len(sample.get('left_out') or [])} pieces were left out to keep it under {_money(TRIM_AT)}."
                 if sample.get("left_out") else ""))
    ask = _ask("officeart", "office_art", "Office art", "The office's sample sheet is ready. Make the rest?", opts,
               recommended="rest", detail=detail, source={"sample_at": sample.get("at", "")}, pc_only=True,
               route="/api/office/answer")
    ask["allow_other"] = False
    sheet = out / str(sample.get("sheet") or SHEET_NAME)
    if sheet.is_file():
        ask["picture"] = data_url(sheet)
    return ask
