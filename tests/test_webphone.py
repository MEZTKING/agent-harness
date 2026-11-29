"""The page for an iPhone on your Wi-Fi (DS-70): off unless switched on in Settings, read-only on the server,
a one-time code, a 7-day cookie listed on the PC, the same Wi-Fi only (Fable's advice, plans/notes-for-owner.md)."""

import json
import ssl
import urllib.error
import urllib.request

import pytest

from roundtable import phone, webphone

from .test_roundtable import setup  # noqa: F401  (fixture)

LAN = "192.168.1.20"


def _on(home):
    webphone.set_enabled(home, True)


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def _signed_in(home):
    _on(home)
    token = webphone.claim(home, webphone.new_code(home)["code"])
    return f"{webphone.COOKIE}={token}"


# -- the switch -------------------------------------------------------------------------------------------------------
def test_it_is_off_by_default_and_serves_nothing(tmp_path):
    assert webphone.ADVISED is False  # acting from an iPhone stays unadvised (plans/notes-for-owner.md)
    assert not webphone.enabled(tmp_path)
    for method, path in (("GET", "/m/"), ("GET", "/m"), ("GET", "/m/webphone/webphone.js"), ("GET", "/m/style.css"),
                         ("POST", "/m/pair"), ("GET", "/m/me"), ("GET", "/m/api/roundtable")):
        status, _, body = webphone.serve(tmp_path, method, path, LAN, body={"code": "123456"})
        assert status == 404 and body == b"Not here.", path
    with pytest.raises(PermissionError, match="Switch on"):
        webphone.new_code(tmp_path)


def test_the_switch_turns_it_on_and_off_and_off_signs_everyone_out(tmp_path):
    cookie = _signed_in(tmp_path)
    assert webphone.serve(tmp_path, "GET", "/m/me", LAN, cookie=cookie)[0] == 200
    code = webphone.new_code(tmp_path)["code"]
    webphone.set_enabled(tmp_path, False)
    assert webphone.serve(tmp_path, "GET", "/m/me", LAN, cookie=cookie)[0] == 404
    assert webphone.session_for(tmp_path, cookie.split("=", 1)[1]) is None
    webphone.set_enabled(tmp_path, True)
    with pytest.raises(PermissionError):  # a code made before the switch went off is gone
        webphone.claim(tmp_path, code)
    assert webphone.sessions(tmp_path) == []  # and so is every sign-in
    assert webphone.serve(tmp_path, "GET", "/m/me", LAN, cookie=cookie)[0] == 401


def test_the_switch_says_its_one_sentence(tmp_path):
    st = webphone.status(tmp_path, {})
    assert st["enabled"] is False and st["words"] == webphone.SWITCH_WORDS and st["links"] == []
    assert "approving and spending stay on the PC and the Android app" in webphone.SWITCH_WORDS


# -- read-only, on the server ---------------------------------------------------------------------------------------
def _every_route():
    routes = set(phone.PHONE_ROUTES) | {(m, p + "x") for m, p in phone.PHONE_PREFIXES}
    return routes | {("POST", "/api/webphone"), ("POST", "/api/webphone/code"), ("GET", "/api/webphone"),
                     ("GET", "/api/config"), ("POST", "/api/config"), ("GET", "/api/keys"), ("POST", "/api/keys"),
                     ("POST", "/api/approve"), ("POST", "/api/run"), ("GET", "/api/settings/shared")}


def test_every_write_route_refuses_a_web_session(tmp_path):
    cookie = _signed_in(tmp_path)
    called = []
    dispatch = lambda path, q: called.append(path) or {"ok": True}  # noqa: E731
    writes = [(m, p) for m, p in _every_route() if m != "GET"]
    assert len(writes) > 40
    for method, path in writes:
        status, _, body = webphone.serve(tmp_path, method, "/m" + path, LAN, cookie=cookie, body={"id": "x"},
                                         dispatch=dispatch)
        assert status == 403 and json.loads(body)["error"] == webphone.READ_ONLY, (method, path)
    assert called == []


def test_a_web_session_reads_only_plans_status_the_feed_and_the_chat(tmp_path):
    cookie = _signed_in(tmp_path)
    called = []
    dispatch = lambda path, q: called.append(path) or {"path": path}  # noqa: E731
    for method, path in _every_route():
        status, _, _ = webphone.serve(tmp_path, method, "/m" + path, LAN, cookie=cookie, dispatch=dispatch)
        assert status == (200 if (method, path) in {("GET", r) for r in webphone.READ_ROUTES} else 403), path
    assert sorted(called) == sorted(webphone.READ_ROUTES)
    assert webphone.READ_ROUTES <= {p for m, p in phone.PHONE_ROUTES if m == "GET"}
    assert not any(w in r for r in webphone.READ_ROUTES for w in ("settings", "key", "perms", "config", "usage"))
    status, _, body = webphone.serve(tmp_path, "GET", "/m/api/plan", LAN, cookie=cookie, query="path=%2Fp",
                                     dispatch=lambda path, q: {"q": q})
    assert status == 200 and json.loads(body) == {"q": {"path": ["/p"]}}


def test_no_cookie_or_a_wrong_one_reads_nothing(tmp_path):
    _signed_in(tmp_path)
    for cookie in ("", f"{webphone.COOKIE}=made-up", "other=1"):
        status, _, body = webphone.serve(tmp_path, "GET", "/m/api/roundtable", LAN, cookie=cookie,
                                         dispatch=lambda p, q: pytest.fail("read without a session"))
        assert status == 401 and json.loads(body)["error"] == webphone.SIGNED_OUT


# -- the one-time code ------------------------------------------------------------------------------------------------
def test_the_code_works_once(tmp_path):
    _on(tmp_path)
    code = webphone.new_code(tmp_path)["code"]
    assert len(code) == 6 and code.isdigit()
    assert webphone.claim(tmp_path, code)
    with pytest.raises(PermissionError, match="isn't waiting"):
        webphone.claim(tmp_path, code)
    assert len(webphone.sessions(tmp_path)) == 1


def test_the_code_expires_after_about_two_minutes(tmp_path):
    _on(tmp_path)
    clock = Clock()
    assert webphone.CODE_TTL_S == 120
    code = webphone.new_code(tmp_path, clock=clock)["code"]
    clock.t += 119
    assert webphone.code_waiting(tmp_path, clock=clock)["code"] == code
    clock.t += 2
    assert webphone.code_waiting(tmp_path, clock=clock) is None
    with pytest.raises(PermissionError, match="isn't waiting"):
        webphone.claim(tmp_path, code, clock=clock)


def test_five_wrong_tries_lock_the_code(tmp_path):
    _on(tmp_path)
    code = webphone.new_code(tmp_path)["code"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(webphone.CODE_TRIES - 1):
        with pytest.raises(PermissionError, match="isn't right"):
            webphone.claim(tmp_path, wrong)
    with pytest.raises(PermissionError, match="Too many"):
        webphone.claim(tmp_path, wrong)
    with pytest.raises(PermissionError, match="isn't waiting"):  # even the right one, now
        webphone.claim(tmp_path, code)
    assert webphone.sessions(tmp_path) == []


def test_a_new_code_replaces_the_last(tmp_path):
    _on(tmp_path)
    first = webphone.new_code(tmp_path)["code"]
    second = webphone.new_code(tmp_path)["code"]
    if first != second:
        with pytest.raises(PermissionError):
            webphone.claim(tmp_path, first)
    assert webphone.claim(tmp_path, second)


# -- the cookie and the sessions ---------------------------------------------------------------------------------------
def test_pairing_sets_a_secure_httponly_strict_cookie_for_seven_days(tmp_path):
    _on(tmp_path)
    code = webphone.new_code(tmp_path)["code"]
    status, headers, body = webphone.serve(tmp_path, "POST", "/m/pair", LAN, body={"code": code})
    assert status == 200 and "token" not in json.loads(body)  # the page never sees the token
    parts = [p.strip() for p in headers["Set-Cookie"].split(";")]
    assert parts[0].startswith(webphone.COOKIE + "=") and webphone.COOKIE.startswith("__Host-")
    assert {"Secure", "HttpOnly", "SameSite=Strict", "Path=/", f"Max-Age={7 * 24 * 3600}"} <= set(parts)
    assert not any(p.lower().startswith("domain") for p in parts)
    cookie = parts[0]
    assert webphone.serve(tmp_path, "GET", "/m/me", LAN, cookie="a=b; " + cookie)[0] == 200
    status, headers, _ = webphone.serve(tmp_path, "POST", "/m/signout", LAN, cookie=cookie)
    assert status == 200 and "Max-Age=0" in headers["Set-Cookie"] and webphone.sessions(tmp_path) == []
    assert webphone.serve(tmp_path, "GET", "/m/me", LAN, cookie=cookie)[0] == 401


def test_a_session_lasts_seven_days(tmp_path):
    _on(tmp_path)
    clock = Clock()
    token = webphone.claim(tmp_path, webphone.new_code(tmp_path, clock=clock)["code"], clock=clock)
    clock.t += 7 * 24 * 3600 - 60
    assert webphone.session_for(tmp_path, token, clock=clock)
    clock.t += 120
    assert webphone.session_for(tmp_path, token, clock=clock) is None
    assert webphone.sessions(tmp_path, clock=clock) == []


def test_sessions_are_listed_on_the_pc_and_removed_with_one_tap(tmp_path):
    cookie = _signed_in(tmp_path)
    listed = webphone.sessions(tmp_path)
    assert len(listed) == 1 and "token_sha256" not in listed[0] and listed[0]["name"] == webphone.DEVICE_NAME
    assert cookie.split("=", 1)[1] not in (tmp_path / webphone.FILE).read_text()  # only its hash is kept
    assert webphone.remove_session(tmp_path, listed[0]["id"]) == []
    assert webphone.serve(tmp_path, "GET", "/m/api/roundtable", LAN, cookie=cookie)[0] == 401
    with pytest.raises(ValueError, match="isn't signed in"):
        webphone.remove_session(tmp_path, listed[0]["id"])


# -- the same Wi-Fi only, and the page's files ------------------------------------------------------------------------
def test_only_the_same_wifi_may_open_it(tmp_path):
    cookie = _signed_in(tmp_path)
    for ip in ("192.168.1.20", "10.0.0.5", "172.20.1.1", "127.0.0.1", "fe80::1", "::ffff:192.168.0.9"):
        assert webphone.serve(tmp_path, "GET", "/m/", ip)[0] == 200, ip
    code = webphone.new_code(tmp_path)["code"]
    for ip in ("8.8.8.8", "100.101.1.2", "2001:4860::8888", "::ffff:8.8.8.8", "not an address"):
        for method, path in (("GET", "/m/"), ("POST", "/m/pair"), ("GET", "/m/api/roundtable")):
            status, _, body = webphone.serve(tmp_path, method, path, ip, cookie=cookie, body={"code": code})
            assert status == 403 and b"same Wi-Fi" in body, (ip, path)
    assert webphone.claim(tmp_path, code)  # nothing from outside counted as a try


def test_it_serves_nothing_outside_static(tmp_path):
    _on(tmp_path)
    assert webphone.serve(tmp_path, "POST", "/m/", LAN)[0] == 405
    for bad in ("/m/../phone.py", "/m/webphone/../../server.py", "/m/server.py", "/m/..%2f..%2fphone.py",
                "/m//etc/passwd", "/m/webphone\\..\\..\\phone.py", "/m/nothing.js", "/m/settings",
                "/m/../../../../etc/hosts", "/m/.%2e/phone.py", "/m/./style.css"):
        assert webphone.serve(tmp_path, "GET", bad, LAN)[0] == 404, bad
    status, headers, body = webphone.serve(tmp_path, "GET", "/m/", LAN)
    assert status == 200 and b"webphone/webphone.js" in body
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"] and headers["X-Frame-Options"] == "DENY"
    assert webphone.serve(tmp_path, "GET", "/m/style.css", LAN)[0] == 200
    assert webphone.serve(tmp_path, "GET", "/m/webphone/webphone.js", LAN)[1]["Content-Type"].startswith("text/javascript")
    assert webphone.serve(tmp_path, "GET", "/m", LAN)[0] == 308


def test_the_certificate_is_said_the_same_way_on_both_screens():
    fp = "ab" * 32
    assert webphone.fingerprint_groups(fp).startswith("AB AB AB") and len(webphone.fingerprint_groups(fp).split()) == 32
    words = webphone.fingerprint_words(fp)
    assert len(words) == 6 and words == webphone.fingerprint_words(fp.upper())
    assert webphone.fingerprint_words("cd" * 32) != words
    assert len(set(webphone.WORDS)) == 64



# -- through the real phone server, with the one hook-up line ------------------------------------------------------
def _call(port, method, path, body=None, token=None, cookie=None):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(f"https://127.0.0.1:{port}{path}", method=method,
                                 data=json.dumps(body).encode() if method == "POST" else None)
    if method == "POST":
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if cookie:
        req.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=30) as r:
            return r.status, r.read().decode(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), dict(e.headers)


@pytest.fixture
def server(setup, tmp_path, monkeypatch):  # noqa: F811
    app, orch, brain, cfg = setup
    made = phone.make_phone_handler
    monkeypatch.setattr(phone, "make_phone_handler", lambda p: webphone.wrap(made(p), p))  # the hook-up line
    p = phone.PhoneAccess(app, tmp_path / "home", name="made-up-pc")
    app.phone = p
    p.enable(port=0)
    yield app, p
    p.stop()


def test_off_the_phone_server_answers_nothing_at_m(server):
    app, p = server
    status, body, _ = _call(p.port, "GET", "/m/")
    assert status == 404 and body == "Not here."
    assert _call(p.port, "GET", "/api/roundtable")[0] == 401  # the JSON routes are as they were


def test_on_the_iphone_pairs_with_a_code_and_only_reads(server):
    app, p = server
    _on(p.home)
    status, body, headers = _call(p.port, "GET", "/m/")
    assert status == 200 and "webphone/webphone.js" in body and "Content-Security-Policy" in headers
    code = webphone.new_code(p.home)["code"]
    status, text, headers = _call(p.port, "POST", "/m/pair", {"code": code})
    assert status == 200, text
    cookie = headers["Set-Cookie"].split(";", 1)[0]
    assert "HttpOnly" in headers["Set-Cookie"] and "Secure" in headers["Set-Cookie"]
    assert p.devices() == []  # not a phone with the Android app's powers
    status, text, _ = _call(p.port, "GET", "/m/api/roundtable", cookie=cookie)
    assert status == 200 and "seats" in json.loads(text)
    for path in ("/m/api/asks", "/m/api/autopilot", "/m/api/chats/say", "/m/api/plan", "/m/api/webphone"):
        status, text, _ = _call(p.port, "POST", path, {"id": "x"}, cookie=cookie)
        assert status == 403 and json.loads(text)["error"] == webphone.READ_ONLY, path
    assert _call(p.port, "GET", "/m/api/usage", cookie=cookie)[0] == 403
    # the cookie is no key to the Android app's routes
    assert _call(p.port, "GET", "/api/roundtable", cookie=cookie)[0] == 401
    assert _call(p.port, "POST", "/api/asks", {"id": "x"}, cookie=cookie)[0] == 401
    webphone.remove_session(p.home, webphone.sessions(p.home)[0]["id"])
    assert _call(p.port, "GET", "/m/api/roundtable", cookie=cookie)[0] == 401


def test_the_iphone_page_isnt_served_by_this_phone_itself(tmp_path):
    _on(tmp_path)

    class Local:
        local, home = True, tmp_path

    class Base:
        def _handle(self, method):
            return "the phone's own handler"

    h = webphone.wrap(Base, Local())()
    h.path, h.client_address = "/m/", ("127.0.0.1", 1)
    assert h._handle("GET") == "the phone's own handler"


# -- the Settings card ------------------------------------------------------------------------------------------------
@pytest.fixture
def app(tmp_path, monkeypatch):
    from roundtable.ui import server as srv
    from roundtable.ui.server import UIApp

    monkeypatch.setattr(srv, "FEATURE_APIS", (*srv.FEATURE_APIS, "webphoneapi"))
    a = UIApp(None, "missing.yaml")
    a._backup_home = lambda: tmp_path
    return a


def test_the_card_switches_makes_a_code_and_removes_an_iphone(app):
    v = app.dispatch("GET", "/api/webphone", {}, {})
    assert v["enabled"] is False and v["words"] == webphone.SWITCH_WORDS and v["links"] == [] and v["code"] is None
    assert v["read_only"] is True and v["advised"] is False
    from roundtable.ui.server import ApiError

    with pytest.raises(ApiError) as e:
        app.dispatch("POST", "/api/webphone/code", {}, {})
    assert e.value.status == 403
    with pytest.raises(ValueError):
        app.dispatch("POST", "/api/webphone", {}, {"enabled": "yes"})
    v = app.dispatch("POST", "/api/webphone", {}, {"enabled": True})
    assert v["enabled"] is True and "phone access is off" in v["words"]
    v = app.dispatch("POST", "/api/webphone/code", {}, {})
    assert len(v["code"]["code"]) == 6 and 0 < v["code"]["expires_in"] <= 120
    webphone.claim(app._backup_home(), v["code"]["code"])
    v = app.dispatch("GET", "/api/webphone", {}, {})
    assert v["code"] is None and len(v["sessions"]) == 1
    v = app.dispatch("POST", "/api/webphone/remove", {}, {"id": v["sessions"][0]["id"]})
    assert v["sessions"] == []
    assert app.dispatch("POST", "/api/webphone", {}, {"enabled": False})["enabled"] is False


def test_the_card_routes_stay_off_the_phone():
    for m, path in (("GET", "/api/webphone"), ("POST", "/api/webphone"), ("POST", "/api/webphone/code"),
                    ("POST", "/api/webphone/remove")):
        assert not phone.phone_allowed(m, path)
