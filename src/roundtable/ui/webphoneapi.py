"""The page for an iPhone (webphone.py), as an API. On the PC only: the phone server never routes these.

    GET  /api/webphone                       -> {enabled, words, switch_words, links, fingerprint, fingerprint_words,
                                                 code, sessions, warning, phone_on, read_only, advised}
    POST /api/webphone {enabled: bool}       -> the same: the owner's switch (off by default)
    POST /api/webphone/code                  -> the same, with a new one-time code to type on the iPhone
    POST /api/webphone/remove {id}           -> the same, without that iPhone (it is signed out at once)
"""

from __future__ import annotations

from typing import Any

from .. import webphone
from .countsapi import home_of


def routes(app) -> dict[tuple[str, str], Any]:
    return {
        ("GET", "/api/webphone"): lambda q: view(app),
        ("POST", "/api/webphone"): lambda body: change(app, body or {}),
        ("POST", "/api/webphone/code"): lambda body: code(app),
        ("POST", "/api/webphone/remove"): lambda body: remove(app, body or {}),
    }


def _phone_status(app) -> dict[str, Any]:
    phone = getattr(app, "phone", None)
    try:
        return phone.status() if phone is not None else {}
    except Exception:  # noqa: BLE001 - no phone server: the card says so
        return {}


def view(app) -> dict[str, Any]:
    return webphone.status(home_of(app), _phone_status(app))


def change(app, body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body.get("enabled"), bool):
        raise ValueError("Say whether to switch the iPhone page on or off.")
    webphone.set_enabled(home_of(app), body["enabled"])
    return view(app)


def code(app) -> dict[str, Any]:
    from .server import ApiError

    try:
        webphone.new_code(home_of(app))
    except PermissionError as e:
        raise ApiError(str(e), 403) from None
    return view(app)


def remove(app, body: dict[str, Any]) -> dict[str, Any]:
    if not str(body.get("id") or ""):
        raise ValueError("Choose an iPhone to remove first.")
    webphone.remove_session(home_of(app), str(body["id"]))
    return view(app)
