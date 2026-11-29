"""The page for an iPhone on your Wi-Fi (DS-70): plans, progress, the feed and the chat, to look at only.

The owner's answer (27 November 2026): no iPhone app; a page an iPhone opens on the same Wi-Fi. Fable's advice
(29 November 2026, plans/notes-for-owner.md), built as given:

* **Off by default.** An opt-in switch in Settings -> Your phone. Off: nothing at all is served at ``/m/``,
  and switching it off signs every iPhone out.
* **Read-only, on the server.** A web session reaches only :data:`READ_ROUTES` (GET, through ``/m/api/…``):
  every write, approving, answering, spending, settings and keys are refused (403) for it, whatever the page
  sends. Acting stays on the PC and the Android app, because a browser can't pin our certificate the way the
  Android app does (``ADVISED`` stays False: acting from an iPhone needs a per-PC certificate profile or a
  real certificate first, plans/gaps.md).
* **Pairing:** a one-time code the PC shows (:func:`new_code`), single use, lasting :data:`CODE_TTL_S`
  seconds; :data:`CODE_TRIES` wrong tries throw it away.
* **The session:** a ``Secure; HttpOnly; SameSite=Strict`` cookie lasting 7 days (:func:`cookie_header`),
  kept on the PC only as a hash and listed in Settings, each with a one-tap Remove (:func:`remove_session`).
* Same Wi-Fi only: a request to ``/m/`` from outside the private ranges is refused.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import mimetypes
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs

FILE = "webphone.json"
STATIC = Path(__file__).resolve().parent / "ui" / "static"
SHELL = "webphone/index.html"
PREFIX = "/m/"
DEVICE_NAME = "iPhone (web page)"
# Acting from an iPhone (answering, approving, spending): not advised while Safari can't check the PC's
# certificate. The page is read-only whatever this says; it stays False (plans/notes-for-owner.md).
ADVISED = False
CODE_TTL_S = 120
CODE_TRIES = 5
SESSION_DAYS = 7
SESSION_S = SESSION_DAYS * 24 * 3600
COOKIE = "__Host-darkness-iphone"
# what a web session may read: plans, status, the feed and reading the chat (each also in phone.PHONE_ROUTES)
READ_ROUTES = frozenset({"/api/roundtable", "/api/activity", "/api/plan", "/api/chats",
                         "/api/chats/read", "/api/words"})
KINDS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".png": "image/png", ".webp": "image/webp", ".woff2": "font/woff2",
         ".svg": "image/svg+xml", ".md": "text/plain; charset=utf-8"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self'; connect-src 'self'; frame-src 'none'; object-src 'none'; base-uri 'none'; "
       "form-action 'self'; frame-ancestors 'none'")
SWITCH_WORDS = ("The iPhone page is ready but stays off: you can switch it on to look at plans and progress, but "
                "approving and spending stay on the PC and the Android app, because an iPhone browser can't check "
                "it is really talking to your PC.")
READ_ONLY = ("The iPhone page only shows things: answer, approve and spend on the PC or in the Android app.")
NO_CODE = "The PC isn't waiting for an iPhone: press Make a code on the PC (Settings -> Your phone) and try again."
WRONG = "That code isn't right: check the code on the PC and type it again."
LOCKED = "Too many wrong codes: press Make a code on the PC for a new one."
SIGNED_OUT = "This iPhone isn't signed in (or was removed on the PC): pair it again with a new code."
_LOCK = threading.Lock()
_CODES: dict[str, dict[str, Any]] = {}  # home -> {code, expires, tries}: in memory only, gone when the app closes
# 64 short, plain words: six of them carry the first 36 bits of the fingerprint
WORDS = ("apple", "badge", "cabin", "daisy", "eagle", "fable", "grape", "harbour", "island", "jelly", "kettle",
         "lemon", "maple", "noodle", "otter", "pepper", "quilt", "raven", "salmon", "tiger", "umbrella", "violet",
         "walnut", "yellow", "zebra", "anchor", "bridge", "candle", "dragon", "ember", "forest", "garden",
         "hollow", "ivory", "jacket", "kitten", "ladder", "meadow", "nectar", "orange", "pebble", "rocket",
         "saddle", "thunder", "velvet", "willow", "breeze", "copper", "dolphin", "falcon", "glacier", "hazel",
         "lantern", "marble", "nickel", "olive", "parrot", "ribbon", "silver", "timber", "valley", "winter",
         "button", "cherry")


# -- the switch ------------------------------------------------------------------------------------------------------
def _file(home) -> Path:
    if home is None:
        from .desktop import app_home

        home = app_home()
    return Path(home) / FILE


def _load(home) -> dict[str, Any]:
    try:
        d = json.loads(_file(home).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(home, d: dict[str, Any]) -> None:
    p = _file(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(p)


def _key(home) -> str:
    return str(_file(home).resolve())


def enabled(home) -> bool:
    """On only when the owner switched it on in Settings (off by default)."""
    return _load(home).get("enabled") is True


def set_enabled(home, on: bool) -> bool:
    """The owner's switch. Off also throws away a code waiting to be typed and signs every iPhone out."""
    with _LOCK:
        d = _load(home)
        d["enabled"] = bool(on)
        d["switched_at"] = _now()
        if not on:
            d["sessions"] = []
        _save(home, d)
        if not on:
            _CODES.pop(_key(home), None)
    return enabled(home)


def state(home) -> dict[str, Any]:
    return {"enabled": enabled(home), "advised": ADVISED, "read_only": True}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# -- pairing: a one-time code ----------------------------------------------------------------------------------------
def new_code(home, clock: Callable[[], float] = time.time) -> dict[str, Any]:
    """A fresh six-digit code for one iPhone (the last one stops working)."""
    if not enabled(home):
        raise PermissionError("Switch on the iPhone page first, then make a code.")
    code = f"{secrets.randbelow(10 ** 6):06d}"
    with _LOCK:
        _CODES[_key(home)] = {"code": code, "expires": clock() + CODE_TTL_S, "tries": 0}
    return {"code": code, "expires_in": CODE_TTL_S}


def code_waiting(home, clock: Callable[[], float] = time.time) -> dict[str, Any] | None:
    c = _CODES.get(_key(home))
    if not c or c["expires"] < clock():
        return None
    return {"code": c["code"], "expires_in": max(0, int(c["expires"] - clock()))}


def claim(home, code: str, clock: Callable[[], float] = time.time) -> str:
    """The code typed on the iPhone -> a new session's token (for the cookie only). Single use; it lasts
    CODE_TTL_S seconds; CODE_TRIES wrong tries throw it away."""
    if not enabled(home):
        raise PermissionError(NO_CODE)
    k = _key(home)
    with _LOCK:
        c = _CODES.get(k)
        if not c or c["expires"] < clock():
            _CODES.pop(k, None)
            raise PermissionError(NO_CODE)
        if not secrets.compare_digest("".join(ch for ch in str(code) if ch.isdigit()), c["code"]):
            c["tries"] += 1
            if c["tries"] >= CODE_TRIES:
                _CODES.pop(k, None)
                raise PermissionError(LOCKED)
            raise PermissionError(WRONG)
        _CODES.pop(k, None)  # single use
        token = secrets.token_urlsafe(32)
        d = _load(home)
        d.setdefault("sessions", []).append({"id": secrets.token_hex(4), "name": DEVICE_NAME, "made_at": _now(),
                                             "last_seen": _now(), "expires": clock() + SESSION_S,
                                             "token_sha256": _hash(token)})
        _save(home, d)
    return token


# -- sessions: listed on the PC, each removable ---------------------------------------------------------------------
def sessions(home, clock: Callable[[], float] = time.time) -> list[dict[str, Any]]:
    """The iPhones signed in now (never the hash)."""
    now = clock()
    return [{k: v for k, v in x.items() if k != "token_sha256"} for x in _load(home).get("sessions", [])
            if isinstance(x, dict) and float(x.get("expires") or 0) > now]


def remove_session(home, session_id: str) -> list[dict[str, Any]]:
    with _LOCK:
        d = _load(home)
        before = d.get("sessions", [])
        d["sessions"] = [x for x in before if x.get("id") != session_id]
        if len(d["sessions"]) == len(before):
            raise ValueError("That iPhone isn't signed in any more: refresh the list.")
        _save(home, d)
    return sessions(home)


def session_for(home, token: str, clock: Callable[[], float] = time.time) -> dict[str, Any] | None:
    """The session a cookie names: only while the switch is on and before it expires."""
    if not token or not enabled(home):
        return None
    h, now = _hash(token), clock()
    for x in _load(home).get("sessions", []):
        if secrets.compare_digest(str(x.get("token_sha256", "")), h) and float(x.get("expires") or 0) > now:
            if str(x.get("last_seen", ""))[:16] != _now()[:16]:  # at most one write a minute
                with _LOCK:
                    d = _load(home)
                    for y in d.get("sessions", []):
                        if y.get("id") == x.get("id"):
                            y["last_seen"] = _now()
                    _save(home, d)
            return x
    return None


def cookie_header(token: str) -> str:
    return f"{COOKIE}={token}; Path=/; Max-Age={SESSION_S}; Secure; HttpOnly; SameSite=Strict"


def cookie_gone() -> str:
    return f"{COOKIE}=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Strict"


def token_from(cookie_header_value: str) -> str:
    for part in str(cookie_header_value or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE:
            return value.strip()
    return ""


def can_read(method: str, path: str) -> bool:
    """Whether a web session may make this call: GET, and only the read list."""
    return method == "GET" and path in READ_ROUTES


# -- the certificate, said so a person can compare it ------------------------------------------------------------------
def fingerprint_groups(fp: str) -> str:
    """``AB CD EF …``: the SHA-256 in the pairs Safari's certificate view shows."""
    fp = "".join(c for c in str(fp or "").upper() if c in "0123456789ABCDEF")
    return " ".join(fp[i:i + 2] for i in range(0, len(fp), 2))


def fingerprint_words(fp: str) -> list[str]:
    """Six words from the fingerprint's first 36 bits (the same on the PC and the page)."""
    fp = "".join(c for c in str(fp or "").lower() if c in "0123456789abcdef")
    if len(fp) < 9:
        return []
    bits = int(fp[:9], 16)
    return [WORDS[(bits >> (6 * (5 - i))) & 63] for i in range(6)]


# -- who may ask ---------------------------------------------------------------------------------------------------
_PRIVATE = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
                                                "127.0.0.0/8", "fc00::/7", "fe80::/10", "::1/128")]


def is_private(address: str) -> bool:
    """A home Wi-Fi's own addresses (and this computer). Tailscale's and public addresses are not."""
    try:
        ip = ipaddress.ip_address(str(address).split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return any(ip in n for n in _PRIVATE if n.version == ip.version)


# -- serving the page ----------------------------------------------------------------------------------------------
def _headers(kind: str) -> dict[str, str]:
    h = {"Content-Type": kind, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
         "Cache-Control": "no-store" if kind.startswith("text/html") else "private, max-age=300"}
    if kind.startswith("text/html"):
        h["Content-Security-Policy"] = CSP
        h["X-Frame-Options"] = "DENY"
    return h


def _plain(status: int, text: str) -> tuple[int, dict[str, str], bytes]:
    return status, {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff"}, text.encode()


def _json(status: int, data: Any, **extra: str) -> tuple[int, dict[str, str], bytes]:
    return status, {"Content-Type": "application/json", "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff", **extra}, json.dumps(data, default=str).encode()


def is_page(path: str) -> bool:
    return path == "/m" or path.startswith(PREFIX)


def file_for(path: str) -> Path | None:
    """The file ``/m/<rel>`` names, inside ``ui/static/`` only, or None."""
    rel = path[len(PREFIX):] if path.startswith(PREFIX) else ""
    rel = rel or SHELL
    if "\\" in rel or "\x00" in rel or rel.startswith("/") or any(p in ("..", ".", "") for p in rel.split("/")):
        return None
    if Path(rel).suffix.lower() not in KINDS:
        return None
    f = (STATIC / rel).resolve()
    try:
        f.relative_to(STATIC)
    except ValueError:
        return None
    return f if f.is_file() else None


Dispatch = Callable[[str, dict[str, list[str]]], Any]


def serve(home, method: str, path: str, client: str, *, cookie: str = "", body: dict[str, Any] | None = None,
          query: str = "", dispatch: Dispatch | None = None) -> tuple[int, dict[str, str], bytes]:
    """(status, headers, body) for a request under ``/m/``. Off: nothing is served at all.

    ``/m/pair`` (POST {code}) signs the iPhone in with a cookie; ``/m/signout`` (POST) ends it; ``/m/api/<x>``
    reads ``/api/<x>`` for a signed-in iPhone, GET and :data:`READ_ROUTES` only; anything else is the page."""
    if not enabled(home):
        return _plain(404, "Not here.")
    if not is_private(client):
        return _plain(403, "The page for an iPhone only opens on the same Wi-Fi as the PC.")
    if path == "/m/pair":
        if method != "POST":
            return _plain(405, "Send the code from the page.")
        try:
            token = claim(home, str((body or {}).get("code", "")))
        except PermissionError as e:
            return _json(403, {"error": str(e)})
        return _json(200, {"ok": True, "days": SESSION_DAYS}, **{"Set-Cookie": cookie_header(token)})
    token = token_from(cookie)
    if path == "/m/signout":
        if method != "POST":
            return _plain(405, "Sign out from the page.")
        s = session_for(home, token)
        if s:
            try:
                remove_session(home, s["id"])
            except ValueError:
                pass
        return _json(200, {"ok": True}, **{"Set-Cookie": cookie_gone()})
    if path.startswith(PREFIX + "api/") or path == "/m/me":
        s = session_for(home, token)
        if not s:
            return _json(401, {"error": SIGNED_OUT})
        if path == "/m/me":
            return _json(200, {"id": s["id"], "read_only": True, "expires": s.get("expires")})
        api = path[len("/m"):]
        if not can_read(method, api):
            return _json(403, {"error": READ_ONLY})
        if dispatch is None:
            return _json(503, {"error": "The PC isn't ready: try again in a moment."})
        try:
            return _json(200, dispatch(api, parse_qs(query)))
        except Exception as e:  # noqa: BLE001 - the same short errors as the desktop
            return _json(getattr(e, "status", 400), {"error": str(e).strip("'\"")})
    if method != "GET":
        return _plain(405, "This page only reads.")
    if path == "/m":
        return 308, {"Location": PREFIX, "Content-Length": "0", "Cache-Control": "no-store"}, b""
    f = file_for(path)
    if f is None:
        return _plain(404, "That isn't part of the page.")
    kind = KINDS.get(f.suffix.lower()) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"
    return 200, _headers(kind), f.read_bytes()


def wrap(handler_cls, phone):
    """The phone server's handler with ``/m/`` in front (one hook-up line in ``PhoneAccess.start``):
    ``make_phone_handler(self)`` becomes ``webphone.wrap(make_phone_handler(self), self)``."""

    def dispatch(path: str, q: dict[str, list[str]]) -> Any:
        return phone.app.dispatch("GET", path, q, {})

    class Handler(handler_cls):
        def _handle(self, method: str):
            path, _, query = self.path.partition("?")
            if is_page(path) and not getattr(phone, "local", False):
                body: dict[str, Any] = {}
                if method == "POST":
                    if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                        status, headers, out = _json(415, {"error": "json only"})
                        return self._send(status, headers, out)
                    try:
                        length = min(int(self.headers.get("Content-Length") or 0), 4096)
                        got = json.loads(self.rfile.read(length) or b"{}")
                        body = got if isinstance(got, dict) else {}
                    except (ValueError, OSError):
                        body = {}
                status, headers, out = serve(phone.home, method, path, self.client_address[0],
                                             cookie=self.headers.get("Cookie") or "", body=body, query=query,
                                             dispatch=dispatch)
                return self._send(status, headers, out)
            return super()._handle(method)

        def _send(self, status, headers, out):
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            if "Content-Length" not in headers:
                self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
            return None

    return Handler


def status(home, phone_status: dict[str, Any] | None) -> dict[str, Any]:
    """The Settings card: the switch, its one sentence, the addresses, a code waiting, the signed-in iPhones."""
    st = state(home)
    ps = phone_status or {}
    fp = str(ps.get("fingerprint") or "")
    port = ps.get("port") or 0
    addresses = [a for a in ps.get("addresses") or [] if is_private(a)]
    if not st["enabled"]:
        words = SWITCH_WORDS
    elif not ps.get("running"):
        words = "On, but phone access is off: turn on phone access above first."
    else:
        words = "On, to look only. Open the address below in Safari on your iPhone, then type a code from here."
    return {**st, "words": words, "switch_words": SWITCH_WORDS, "phone_on": bool(ps.get("running")),
            "links": [f"https://{a}:{port}{PREFIX}" for a in addresses] if st["enabled"] and ps.get("running") else [],
            "fingerprint": fingerprint_groups(fp), "fingerprint_words": fingerprint_words(fp),
            "code": code_waiting(home) if st["enabled"] else None,
            "sessions": sessions(home),
            "warning": ("Safari will warn that the connection isn't private: the PC made its own certificate. "
                        "You can check its SHA-256 matches the letters here. Even so, the page only shows "
                        "things: nothing can be answered, approved or spent from it.")}
