"""VoiceStudio (1.5.1): free sound effects and spoken lines on the owner's PC, through its ElevenLabs-compatible
API. A stand-in HTTP server on this machine answers as VoiceStudio would: no real VoiceStudio, no network beyond
127.0.0.1, no keys, no money."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from roundtable.core import secrets as vault
from roundtable.harness import plandoc, soundprice, soundstage
from roundtable.harness.config import parse_config
from roundtable.harness.orchestrator import Task
from roundtable.providers import elevenlabs_sound as el
from roundtable.providers import voicestudio as vs
from roundtable.providers.base import ProviderError
from roundtable.providers.scripted import ScriptedSoundProvider

from .soundfakes import mp3
from .test_harness import RAW, Brain, make

VOICES = [{"voice_id": "default", "name": "Default", "labels": {}},
          {"voice_id": "v-gruff", "name": "Old Captain", "labels": {"gender": "male", "age": "old",
                                                                   "description": "gruff deep"}},
          {"voice_id": "v-bright", "name": "Robin", "labels": {"gender": "female", "age": "young"}}]


class StandIn:
    """A made-up VoiceStudio: GET /elevenlabs/v1/models and /v1/voices, GET /api/sfx/status, and the three
    POST routes, each answering what ``self.state`` says."""

    def __init__(self):
        self.state = {"sfx": {"installed": True, "supported": True, "reason": None}, "voices": VOICES,
                      "effect": 200}
        self.seen: list[dict] = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype="application/json"):
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _note(self, body=None):
                outer.seen.append({"method": self.command, "path": self.path, "body": body,
                                   "headers": {k.lower(): v for k, v in self.headers.items()}})

            def do_GET(self):  # noqa: N802
                self._note()
                if self.path == "/elevenlabs/v1/models":
                    return self._send(200, [{"model_id": "eleven_multilingual_v2"}])
                if self.path == "/elevenlabs/v1/voices":
                    return self._send(200, {"voices": outer.state["voices"]})
                if self.path == "/api/sfx/status" and outer.state["sfx"] is not None:
                    return self._send(200, outer.state["sfx"])
                return self._send(404, {"detail": "Not Found"})

            def do_POST(self):  # noqa: N802
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                self._note(body)
                if self.path.startswith("/elevenlabs/v1/sound-generation"):
                    code = outer.state["effect"]
                    if code == 200:
                        return self._send(200, mp3(min(float(body.get("duration_seconds") or 2), 30)), "audio/mpeg")
                    return self._send(code, {"detail": {"status": "sfx_not_installed",
                                                        "message": "Sound effects are not installed."}})
                if self.path.startswith("/elevenlabs/v1/text-to-speech/"):
                    return self._send(200, mp3(2), "audio/mpeg")
                if self.path.startswith("/elevenlabs/v1/text-to-dialogue"):
                    return self._send(200, mp3(4), "audio/mpeg")
                return self._send(404, {"detail": "Not Found"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/elevenlabs"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def posts(self):
        return [s for s in self.seen if s["method"] == "POST"]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def studio():
    s = StandIn()
    yield s
    s.close()


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.setattr(vault, "get", lambda name, default=None: None)


def provider(studio, **kw):
    return vs.VoiceStudioProvider(base_url=studio.url, retry_wait=0, env={}, **kw)  # env {}: on the owner's PC


def down_url():
    """An address on this machine where nothing listens."""
    s = StandIn()
    url = s.url
    s.close()
    return url


# -- the provider ------------------------------------------------------------------------------------------------
def test_an_effect_is_free_sends_no_placeholder_key_and_keeps_to_thirty_seconds(studio):
    p = provider(studio)
    assert p.quote("effects", "a jump", {"kind": "effect", "seconds": 2}) == 0.0
    data, ext, usage = p.generate("effects", "the player lands a jump", {"kind": "effect", "seconds": 99})
    post = studio.posts()[-1]
    assert post["path"] == "/elevenlabs/v1/sound-generation?output_format=mp3_44100_128"
    assert post["body"]["text"] == "the player lands a jump" and post["body"]["duration_seconds"] == 30.0
    assert "xi-api-key" not in post["headers"]  # a wrong key is refused even where none is needed
    assert ext == "mp3" and usage.cost_usd == 0.0 and data[:3] == b"ID3"
    assert p.licence()["commercial"] is True and "Apache-2.0" in p.licence()["words"] and p.balance() is None


def test_a_saved_key_goes_in_its_header(studio, monkeypatch):
    monkeypatch.setattr(vault, "get", lambda name, default=None: "made-up-key" if name == "OMNIVOICE_API_KEY" else None)
    provider(studio).generate("effects", "a click", {"kind": "effect", "seconds": 1})
    assert studio.posts()[-1]["headers"]["xi-api-key"] == "made-up-key"


def test_ready_says_what_to_do(studio):
    p = provider(studio)
    assert p.ready("effect") == {"ok": True, "speech": True, "effects": True, "why": "", "where": "on"}
    assert p.ready("music")["ok"] is False and "no music" in p.ready("music")["why"]
    studio.state["sfx"] = {"installed": False, "supported": True}
    got = p.ready("effect")
    assert not got["ok"] and "Tools → Sound effects → Install" in got["why"]
    assert p.ready("voice")["ok"] is True  # spoken lines work without the sound effects
    studio.state["sfx"] = {"installed": False, "supported": False, "reason": "No NVIDIA GPU"}
    assert "NVIDIA" in p.ready("effect")["why"]
    studio.state["sfx"] = None  # an older VoiceStudio without the status: not known, the call itself will say
    assert p.ready("effect") == {"ok": True, "speech": True, "effects": None, "why": "", "where": "on"}
    off = vs.VoiceStudioProvider(base_url=down_url(), env={}).ready("effect")
    assert off["ok"] is False and off["why"] == vs.START and off["where"] == "off"


def test_on_the_phone_or_in_the_cloud_it_is_on_your_pc_only(studio):
    for env in ({"ROUNDTABLE_ON_PHONE": "1"}, {"CLAUDE_CODE_REMOTE": "true"}):
        p = vs.VoiceStudioProvider(base_url=studio.url, env=env)
        got = p.ready("effect")
        assert got["ok"] is False and got["where"] == "pc_only" and "your PC only" in got["why"]
        with pytest.raises(ProviderError, match="your PC only"):
            p.generate("effects", "x")
    assert studio.seen == []  # never even tried
    assert vs.VoiceStudioProvider(base_url="http://gpu-box:3900/elevenlabs",
                                  env={"CLAUDE_CODE_REMOTE": "1"}).pc_only() is False  # another machine: may be reached
    assert vs.place({}) == "pc" and vs.place({"ROUNDTABLE_ON_PHONE": "1"}) == "phone"
    assert vs.place({"ANDROID_ROOT": "/system"}) == "phone"


def test_plain_errors(studio):
    studio.state["effect"] = 409
    with pytest.raises(ProviderError) as e:
        provider(studio).generate("effects", "a jump", {"seconds": 1})
    assert "Open VoiceStudio → Tools → Sound effects → Install" in str(e.value) and not e.value.retryable
    with pytest.raises(ProviderError, match="Start VoiceStudio on your PC"):
        vs.VoiceStudioProvider(base_url=down_url(), retry_wait=0, env={}).generate("effects", "a jump")
    with pytest.raises(ProviderError, match="makes no music"):
        provider(studio).generate("effects", "a tune", {"kind": "music"})


def test_a_line_is_spoken_by_a_voice_chosen_for_its_speaker(studio):
    p = provider(studio)
    data, ext, usage = p.generate("effects", "Ahoy! Who goes there?",
                                  {"kind": "voice", "speaker": "Captain", "voice": "a gruff old man"})
    post = studio.posts()[-1]
    assert post["path"] == "/elevenlabs/v1/text-to-speech/v-gruff?output_format=mp3_44100_128"
    assert post["body"] == {"text": "Ahoy! Who goes there?", "model_id": "eleven_multilingual_v2"}
    assert usage.cost_usd == 0.0 and ext == "mp3"
    p.generate("effects", "x", {"kind": "voice", "lines": [{"speaker": "Captain", "text": "Halt!"},
                                                          {"speaker": "Robin", "text": "It's only me."}]})
    post = studio.posts()[-1]
    assert post["path"].startswith("/elevenlabs/v1/text-to-dialogue")
    assert [i["text"] for i in post["body"]["inputs"]] == ["Halt!", "It's only me."]
    assert post["body"]["inputs"][1]["voice_id"] == "v-bright"  # named exactly
    assert [s["path"] for s in studio.seen].count("/elevenlabs/v1/voices") == 1  # read once


def test_pick_voice_is_steady():
    assert el.pick_voice([], "anyone") == ""
    a = el.pick_voice(VOICES, "Guard")
    assert a == el.pick_voice(VOICES, "guard") and a in {v["voice_id"] for v in VOICES}
    assert el.pick_voice(VOICES, "x", "young female") == "v-bright"
    assert el.pick_voice(VOICES, "x", "Old Captain") == "v-gruff"


def test_elevenlabs_prices_a_line_by_its_characters():
    p = el.ElevenLabsSoundProvider()
    assert p.quote("effects", "x" * 500, {"kind": "voice"}) == round(500 / 1000 * el.USD_PER_1K_CHARS, 6)
    assert p.quote("effects", "", {"kind": "voice", "seconds": 10}) == round(140 / 1000 * el.USD_PER_1K_CHARS, 6)
    assert "voice" in p.kinds


# -- the stage: the services in order ------------------------------------------------------------------------------
def staged(tmp_path, studio_url, tasks, paid_sounds=(), raw_extra=None):
    raw = json.loads(json.dumps(RAW))
    raw["providers"]["vs"] = {"type": "voicestudio", "base_url": studio_url}
    raw["providers"]["el"] = {"type": "scripted"}
    raw["roles"]["sounds"] = {"kind": "sound", "model": "vs/effects", "fallback": ["el/effects"],
                              "description": "makes the game's sounds"}
    plan = [{"id": "T1", "title": "hello module", "role": "coder", "description": "create hello.py",
             "acceptance": "hello.py prints hi", "depends_on": []}, *tasks]
    orch, a, b, img, events = make(tmp_path, raw=raw, brain=Brain(plan=plan))
    orch.cfg.register("vs", vs.VoiceStudioProvider("vs", base_url=studio_url, retry_wait=0, env={}))
    paid = ScriptedSoundProvider(sounds=list(paid_sounds), price=0.1)
    orch.cfg.register("el", paid)
    return orch, paid, events


def sound(i, what, **opts):
    return {"id": f"S{i}", "title": what, "role": "sounds", "description": what, "acceptance": "a sound",
            "depends_on": [], "sound_options": opts}


def test_voicestudio_first_free_then_music_goes_to_the_paid_service(tmp_path, studio):
    orch, paid, _ = staged(tmp_path, studio.url, [sound(1, "a coin is picked up", kind="effect", seconds=1),
                                                   sound(2, "a calm tune", kind="music", seconds=20)],
                           paid_sounds=[(mp3(20), "mp3", 0.1)])
    orch.start("a tiny platformer")
    assert orch.run() == "done"
    root = orch.project.root
    rows = {r["task"]: r for r in soundstage.read_sounds(root)}
    assert rows["S1"]["made"] == "bought" and rows["S1"]["model"] == "vs/effects" and rows["S1"]["usd"] == 0.0
    assert rows["S2"]["model"] == "el/effects" and paid.calls == 1  # VoiceStudio makes no music
    assert soundprice.spent(root) == 0.1  # only the paid one counts against the $2
    credits = (root / "assets/sounds/CREDITS.md").read_text()
    assert "MOSS-SoundEffect" in credits and "Apache-2.0" in credits


def test_voicestudio_not_running_falls_through_to_the_paid_one_then_to_code(tmp_path):
    orch, paid, events = staged(tmp_path, down_url(), [sound(1, "a door opens", kind="effect", seconds=1),
                                                        sound(2, "a door shuts", kind="effect", seconds=1)],
                                paid_sounds=[(mp3(1), "mp3", 0.1)])
    orch.start("a game")
    assert orch.run() == "done"
    rows = {r["task"]: r for r in soundstage.read_sounds(orch.project.root)}
    assert rows["S1"]["model"] == "el/effects"
    assert rows["S2"]["made"] == "code" and "Start VoiceStudio on your PC" in rows["S2"]["why"]
    assert any(k == "sound_skipped" and d["why"] == "not ready" for k, d in events)


def test_effects_not_installed_says_install_and_still_speaks_lines(tmp_path, studio):
    studio.state["sfx"] = {"installed": False, "supported": True}
    orch, paid, _ = staged(tmp_path, studio.url, [
        sound(1, "a jump", kind="effect", seconds=1),
        sound(2, "Welcome aboard, sailor.", kind="voice", speaker="Captain", voice="gruff old")])
    orch.start("a pirate game")
    assert orch.run() == "done"
    root = orch.project.root
    rows = {r["task"]: r for r in soundstage.read_sounds(root)}
    assert rows["S1"]["made"] == "code" and "Tools → Sound effects → Install" in rows["S1"]["why"]
    v = rows["S2"]
    assert v["made"] == "bought" and v["file"].startswith("assets/voices/") and v["speaker"] == "Captain"
    assert (root / v["file"]).read_bytes()[:3] == b"ID3"
    voices = (root / "assets/voices/CREDITS.md").read_text()
    assert voices.startswith("# Voices") and "Said by Captain: \"Welcome aboard, sailor.\"" in voices
    assert any(x.startswith("Voice lines: 1 made free on your PC") for x in soundstage.report_lines(root))


def test_a_line_no_service_can_speak_is_shown_as_words(tmp_path):
    raw = json.loads(json.dumps(RAW))
    raw["providers"]["snd"] = {"type": "scripted"}
    raw["roles"]["sounds"] = {"kind": "sound", "model": "snd/effects"}
    orch, *_ = make(tmp_path, raw=raw, brain=Brain(plan=[sound(1, "Run!", kind="voice", speaker="Guard")]))
    orch.cfg.register("snd", ScriptedSoundProvider(sounds=[(mp3(1), "mp3", 0.1)]))
    orch.start("a game")
    assert orch.run() == "done"
    row = soundstage.read_sounds(orch.project.root)[0]
    assert row["made"] == "code" and "makes no voices" in row["why"]
    t = next(t for t in orch.project.tasks() if t.id == "S1")
    assert t.role == "coder" and "subtitle" in t.description and "said by Guard" in t.description


def test_the_planner_is_offered_voices_only_when_a_service_speaks(tmp_path, studio):
    orch, *_ = staged(tmp_path / "a", studio.url, [])
    props = orch._task_schema()["properties"]["sound_options"]["properties"]
    assert props["kind"]["enum"] == ["effect", "music", "voice"] and "speaker" in props and "lines" in props
    assert "kind voice for a few short spoken lines" in orch._roles_text()
    raw = json.loads(json.dumps(RAW))
    raw["providers"]["snd"] = {"type": "scripted"}
    raw["roles"]["sounds"] = {"kind": "sound", "model": "snd/effects"}
    orch, *_ = make(tmp_path / "b", raw=raw)
    assert orch._task_schema()["properties"]["sound_options"]["properties"]["kind"]["enum"] == ["effect", "music"]


def test_the_estimate_holds_when_the_free_one_is_off(tmp_path, studio):
    orch, paid, _ = staged(tmp_path, studio.url, [])
    tasks = [Task(id="S1", title="jump", role="sounds", description="a jump", sound_options={"kind": "effect"})]
    assert plandoc.estimate(orch.cfg, tasks)["by_role"]["sounds"]["cost_usd"] == 0.1  # the paid one's price
    assert studio.seen == []  # an estimate never reaches a service


def test_the_config_builds_it():
    raw = json.loads(json.dumps(RAW))
    raw["providers"]["vs"] = {"type": "voicestudio"}
    p = parse_config(raw).provider("vs")
    assert isinstance(p, vs.VoiceStudioProvider) and p.base_url == "http://127.0.0.1:3900/elevenlabs"


# -- the app's service cards ---------------------------------------------------------------------------------------
def test_the_service_cards_put_voicestudio_first_and_keep_the_order(tmp_path, monkeypatch):
    import yaml

    from .test_soundstage import api_app, setup

    monkeypatch.setenv("CLAUDE_CODE_REMOTE", "true")  # a cloud session: VoiceStudio is on the PC only
    orch, *_ = setup(tmp_path, [], n=1)
    app = api_app(tmp_path, monkeypatch, orch)
    harness = tmp_path / "harness.yaml"
    harness.write_text(yaml.safe_dump(RAW), encoding="utf-8")
    orch.cfg.path = harness
    v = app.dispatch("GET", "/api/sounds/service", {}, {})
    cards = {c["id"]: c for c in v["cards"]}
    assert [c["id"] for c in v["cards"]] == ["voicestudio", "elevenlabs_sound", "stable_audio"]
    assert cards["voicestudio"]["short"] == "VoiceStudio: free voices on your PC; sound effects need an NVIDIA card"
    assert cards["elevenlabs_sound"]["short"] == "ElevenLabs: paid, also makes music"
    assert cards["voicestudio"]["state"]["where"] == "pc_only" and v["here"] == "cloud"
    assert cards["voicestudio"]["needs_key"] is False and cards["voicestudio"]["free"] is True
    ask = app.dispatch("POST", "/api/sounds/service", {}, {"services": ["elevenlabs_sound", "voicestudio"]})
    assert ask["confirm"] and ask["services"] == ["voicestudio", "elevenlabs_sound"] and "$2" in ask["question"]
    app.dispatch("POST", "/api/sounds/service", {}, {"services": ["elevenlabs_sound", "voicestudio"], "confirm": True})
    custom = yaml.safe_load((tmp_path / "custom.yaml").read_text())
    assert custom["roles"]["sounds"]["model"] == "voicestudio/effects"
    assert custom["roles"]["sounds"]["fallback"] == ["elevenlabs_sound/effects"]
    assert custom["providers"]["voicestudio"]["base_url"] == "http://127.0.0.1:3900/elevenlabs"
    assert "api_key_env" not in custom["providers"]["voicestudio"]
    from roundtable.harness.config import load_config

    cfg = load_config(str(harness))
    assert [str(m) for m in cfg.roles["sounds"].models] == ["voicestudio/effects", "elevenlabs_sound/effects"]
    from roundtable.ui import soundapi

    assert soundapi._words(["voicestudio", "elevenlabs_sound"]) == "VoiceStudio (on your PC), then ElevenLabs"


def test_an_amd_card_sends_effects_to_the_next_service_without_asking_for_them(studio):
    """1.6.1: VoiceStudio says it can't make effects here (no NVIDIA card): the effect isn't even asked for, and
    the error says the next service is tried; spoken lines still work."""
    studio.state["sfx"] = {"installed": False, "supported": False, "reason": "no NVIDIA GPU"}
    p = provider(studio)
    with pytest.raises(vs.ProviderError, match="next sound service is tried"):
        p.generate("effects", "a jump", {"kind": "effect", "seconds": 2})
    assert not [s for s in studio.posts() if "sound-generation" in s["path"]]
    data, ext, usage = p.generate("effects", "Hello there.", {"kind": "voice", "seconds": 2})
    assert data and usage.cost_usd == 0.0
