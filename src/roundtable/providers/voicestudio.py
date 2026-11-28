"""VoiceStudio: free sound effects and spoken lines on the owner's own PC (1.5.1).

VoiceStudio is the owner's desktop voice studio (their fork, AGPL-3.0). It runs on their PC and serves an
ElevenLabs-compatible API at ``http://127.0.0.1:3900/elevenlabs``. Darkness Harness only talks to it over HTTP:
none of its code is in this project, so its licence stays out of this one (MIT).

* Effects: ``POST /v1/sound-generation`` on MOSS-SoundEffect v2.0 (Apache-2.0 weights). Needs **Tools → Sound
  effects** installed and an NVIDIA card; 1 to 30 seconds; ``loop`` is accepted without effect.
* Voices: ``POST /v1/text-to-speech/{voice_id}`` and ``/v1/text-to-dialogue``, the voices from ``GET /v1/voices``.
* No music: a music task goes to the next service (ElevenLabs), else it is made in code.
* No key from the same machine. A key (``OMNIVOICE_API_KEY``, through the key form) is sent in ``xi-api-key`` only
  when one is saved: VoiceStudio refuses a wrong key even where none is needed, so the proxy's placeholder is
  never sent.
* It costs nothing: :meth:`quote` is 0 and there is no balance.

The harness runs on the owner's PC, so VoiceStudio is reachable only there: on the phone (``ROUNDTABLE_ON_PHONE``,
or Android's own ``ANDROID_ROOT``) or in a cloud session (``CLAUDE_CODE_REMOTE``) an address on this machine is "on
your PC only" (:func:`place`).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from ..core import secrets as vault
from . import elevenlabs_sound as el
from .base import ProviderError

BASE_URL = "http://127.0.0.1:3900/elevenlabs"
KEY_ENV = "OMNIVOICE_API_KEY"
EFFECT_SECONDS = (1.0, 30.0)
READY_TIMEOUT = 3.0
LOOPBACK = {"127.0.0.1", "localhost", "::1", "[::1]"}
INSTALL = "Open VoiceStudio → Tools → Sound effects → Install, then make the sound again."
START = "Start VoiceStudio on your PC, then try again."
NVIDIA = ("VoiceStudio makes sound effects only on a PC with an NVIDIA graphics card (its voices work on any card: "
          "AMD and Intel through Vulkan, or on the processor).")
STATUS_KEEP_S = 60.0  # how long the answer of /api/sfx/status is kept before asking again
PC_ONLY = "VoiceStudio runs on your PC only, so it isn't used here."
LICENCE_WORDS = ("Made on your own PC by VoiceStudio: what it makes is yours. Its sound effects come from "
                 "MOSS-SoundEffect v2.0 (Apache-2.0 weights).")
LICENCE_LINK = "https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0"
READ_ON = "28 November 2026"


def place(env: dict | None = None) -> str:
    """Where this harness runs: "phone", "cloud" (a cloud session) or "pc"."""
    env = os.environ if env is None else env
    if env.get("ROUNDTABLE_ON_PHONE") or env.get("ANDROID_ROOT") or env.get("ANDROID_DATA"):  # Android sets these
        return "phone"
    if env.get("CLAUDE_CODE_REMOTE"):
        return "cloud"
    return "pc"


def is_local(base_url: str) -> bool:
    host = (urllib.parse.urlsplit(base_url).hostname or "").lower()
    return host in LOOPBACK


class VoiceStudioProvider(el.ElevenLabsSoundProvider):
    kinds = ("effect", "voice")
    service = "VoiceStudio"
    timeout = 900  # the first effect loads an 11 GB model; VoiceStudio itself waits up to 15 minutes
    default_voice = "default"  # the active engine's own voice, always there

    def __init__(self, name: str = "voicestudio", api_key_env: str = KEY_ENV, base_url: str | None = None,
                 retry_wait: float = el.RETRY_WAIT, env: dict | None = None):
        super().__init__(name, api_key_env=api_key_env or KEY_ENV, base_url=base_url or BASE_URL,
                         retry_wait=retry_wait)
        self._env = env

    # -- where it is -------------------------------------------------------------------------------------------
    def pc_only(self) -> bool:
        """The address is on this machine, and this machine isn't the owner's PC."""
        return is_local(self.base_url) and place(self._env) != "pc"

    @property
    def root_url(self) -> str:
        """The service root (``/api/sfx/status`` lives there, not under ``/elevenlabs``)."""
        return self.base_url[: -len("/elevenlabs")] if self.base_url.endswith("/elevenlabs") else self.base_url

    # -- the shape of one call -----------------------------------------------------------------------------------
    def seconds(self, options: dict[str, Any] | None) -> float:
        if self.kind_of(options) == "effect":
            return max(EFFECT_SECONDS[0], min(EFFECT_SECONDS[1], el._num((options or {}).get("seconds"), 2.0)))
        return super().seconds(options)

    # -- http: no placeholder key, and errors that say what to do on the PC -------------------------------------
    def _key(self) -> str:
        try:
            return vault.get(self.api_key_env) or ""
        except Exception:  # noqa: BLE001 - the key store can't be read: no key (none is needed on the PC)
            return ""

    def _http_error(self, code: int, detail: str, path: str) -> ProviderError:
        low = detail.lower()
        effects = path.startswith("/v1/sound-generation")
        if code == 401:
            return ProviderError(f"{self.name}: VoiceStudio refused the key (HTTP 401). Check the VoiceStudio key in "
                                 "Settings → Keys, or remove it when the harness runs on the same PC.")
        if effects and code == 409 and ("unsupported" in low or "nvidia" in low or "cuda" in low or "gpu" in low):
            return ProviderError(f"{self.name}: {NVIDIA} ElevenLabs is tried next.")
        if effects and code in (404, 409):
            return ProviderError(f"{self.name}: sound effects aren't installed in VoiceStudio. {INSTALL}")
        if code == 404 and "voice" in low:
            return ProviderError(f"{self.name}: that voice isn't in VoiceStudio ({detail}). Add it in VoiceStudio, "
                                 "or leave the voice to the harness.")
        if code == 404:
            return ProviderError(f"{self.name}: this VoiceStudio doesn't know {path.split('?')[0]}. Update "
                                 "VoiceStudio on your PC, then try again.")
        return ProviderError(f"{self.name}: VoiceStudio answered HTTP {code} ({detail}). Look at VoiceStudio on "
                             "your PC, then try again.", retryable=code in (408, 429, 500, 502, 503, 504))

    def _unreachable(self, reason: Any) -> ProviderError:
        return ProviderError(f"{self.name}: VoiceStudio didn't answer ({reason}). {START}", retryable=True)

    # -- is it there? --------------------------------------------------------------------------------------------
    def ready(self, kind: str | None = None) -> dict[str, Any]:
        """{ok, speech, effects (True, False or None: not known), why}: one plain sentence when not ok.

        ``GET /v1/models`` says VoiceStudio answers; ``GET /api/sfx/status`` (the service root) whether sound
        effects are installed and can run here. An older VoiceStudio without the status answers None, and the
        effect call's own 409 or 404 then says "not installed"."""
        if self.pc_only():
            return {"ok": False, "speech": False, "effects": False, "why": PC_ONLY, "where": "pc_only"}
        try:
            self._request("GET", "/v1/models", timeout=READY_TIMEOUT)
        except ProviderError as e:
            return {"ok": False, "speech": False, "effects": False, "where": "off",
                    "why": START if e.retryable else str(e)}
        effects, why = self._effects_status()
        out = {"ok": True, "speech": True, "effects": effects, "why": "", "where": "on"}
        if kind == "music":
            out.update(ok=False, why="VoiceStudio makes no music.")
        elif kind == "effect" and effects is False:
            out.update(ok=False, why=why)
        return out

    def _effects_kept(self) -> tuple[bool | None, str]:
        """``_effects_status``, asked at most once a minute (1.6.1)."""
        import time

        kept = getattr(self, "_effects_cache", None)
        if kept and time.monotonic() - kept[0] < STATUS_KEEP_S:
            return kept[1]
        got = self._effects_status()
        self._effects_cache = (time.monotonic(), got)
        return got

    def _effects_status(self) -> tuple[bool | None, str]:
        req = _status_request(self.root_url + "/api/sfx/status", self._key())
        try:
            with el._urlopen(req, READY_TIMEOUT) as r:
                st = json.loads(r.read() or b"{}")
        except (urllib.error.URLError, OSError, ValueError):
            return None, ""
        if not isinstance(st, dict):
            return None, ""
        if st.get("supported") is False:
            return False, f"{NVIDIA} ({st.get('reason')})" if st.get("reason") else NVIDIA
        if st.get("installed") is False:
            return False, f"Sound effects aren't installed in VoiceStudio. {INSTALL}"
        if st.get("installed") is True:
            return True, ""
        return None, ""

    # -- the interface -------------------------------------------------------------------------------------------
    def quote(self, model: str, prompt: str, options: dict[str, Any] | None = None) -> float | None:
        return 0.0  # on the owner's own PC

    def generate(self, model: str, prompt: str, options: dict[str, Any] | None = None):
        kind = self.kind_of(options)
        if str((options or {}).get("kind") or "effect") == "music":
            raise ProviderError(f"{self.name}: VoiceStudio makes no music, so ElevenLabs is tried next.")
        if self.pc_only():
            raise ProviderError(f"{self.name}: {PC_ONLY}")
        if kind == "effect":  # no sound-effects engine here (an AMD or Intel card): the next service, not a failed job
            effects, why = self._effects_kept()
            if effects is False:
                raise ProviderError(f"{self.name}: {why or NVIDIA} The next sound service is tried.")
        data, ext, usage = super().generate(model, prompt, {**(options or {}), "kind": kind})
        usage.cost_usd = 0.0
        return data, ext, usage

    def _credits_left(self) -> float | None:
        return None  # no account, nothing spent

    def subscription(self) -> dict[str, Any]:
        return {}

    def licence(self) -> dict[str, Any]:
        return {"commercial": True, "words": LICENCE_WORDS, "link": LICENCE_LINK, "read_on": READ_ON}

    def balance(self) -> float | None:
        return None


def _status_request(url: str, key: str) -> urllib.request.Request:
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"  # /api routes take the key as a bearer token, not xi-api-key
    return urllib.request.Request(url, method="GET", headers=headers)
