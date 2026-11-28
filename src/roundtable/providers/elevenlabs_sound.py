"""ElevenLabs: sound effects, Eleven Music and spoken lines, one key (wave 9; voices 1.5.1).

Effects through ``POST /v1/sound-generation``, music through ``POST /v1/music``, a spoken line through
``POST /v1/text-to-speech/{voice_id}`` and several voices taking turns through ``POST /v1/text-to-dialogue``
(the voices from ``GET /v1/voices``), the key in the ``xi-api-key`` header (never in a log line or an error), the
credits left from ``GET /v1/user/subscription``. VoiceStudio (``voicestudio.py``) speaks the same API on the
owner's PC and is this class with another address, no price and its own plain errors.

The price (``docs/sound.md``, read 28 November 2026): the API is billed by the minute of sound made, $0.12 for
effects and $0.15 for music. Every call carries an explicit length, so :meth:`quote` knows the price before the
call without asking the service. The real charge is the fall in the subscription's credits read before and
after, worked into dollars with ``usd_per_credit`` when it is known; otherwise the quote.

Standard library only (``urllib``), as ``retrodiffusion.py``.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from ..core import secrets as vault
from .base import ProviderError, SoundProvider, Usage

BASE_URL = "https://api.elevenlabs.io"
USD_PER_MINUTE = {"effect": 0.12, "music": 0.15}  # docs/sound.md, read 28 November 2026
USD_PER_1K_CHARS = 0.10  # a spoken line, Multilingual v2 over the API (verify at the first real call)
CHARS_PER_SECOND = 14.0  # about how fast a line is spoken: its length from its words, and back
VOICE_MODEL = "eleven_multilingual_v2"
DIALOGUE_MODEL = "eleven_v3"
KINDS = ("effect", "music", "voice")
EFFECT_SECONDS = (0.5, 30.0)
MUSIC_SECONDS = (10.0, 300.0)  # (verify at the first real call)
DEFAULT_SECONDS = {"effect": 2.0, "music": 30.0}
READ_ON = "28 November 2026"
TERMS = "https://elevenlabs.io/pricing/api"
RETRY_WAIT = 2.0


def _urlopen(req, timeout):  # one place the network is reached, so tests can stand in for it
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - fixed API host


def _num(x, default: float) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return default
    return v if v > 0 else default


def voice_text(prompt: str, options: dict[str, Any] | None) -> str:
    """The words of a voice task: its lines' words, else the prompt itself."""
    lines = [ln for ln in ((options or {}).get("lines") or []) if isinstance(ln, dict) and ln.get("text")]
    return " ".join(str(ln["text"]) for ln in lines) if lines else str(prompt or "")


def pick_voice(voices: list[dict[str, Any]], speaker: str = "", hint: str = "") -> str:
    """The voice for one speaker: the hint or the speaker named exactly (an id or a name), else the voice whose
    name and labels share the most words with the hint, else the same voice for the same speaker every time.
    "" when there are no voices."""
    usable = [v for v in voices or [] if isinstance(v, dict) and v.get("voice_id")]
    if not usable:
        return ""
    for want in (hint, speaker):
        w = str(want or "").strip().lower()
        if w:
            for v in usable:
                if w in (str(v["voice_id"]).lower(), str(v.get("name") or "").strip().lower()):
                    return str(v["voice_id"])
    words = set(re.findall(r"[a-z]+", str(hint or "").lower())) - {"a", "an", "the", "and", "of", "with", "voice"}
    if words:
        def score(v):
            labels = v.get("labels") if isinstance(v.get("labels"), dict) else {}
            text = " ".join([str(v.get("name") or ""), str(v.get("description") or ""),
                             *(str(x) for x in labels.values())]).lower()
            return len(words & set(re.findall(r"[a-z]+", text)))
        best = max(usable, key=score)
        if score(best):
            return str(best["voice_id"])
    ordered = sorted(usable, key=lambda v: str(v["voice_id"]))
    n = int(hashlib.sha1(str(speaker or "narrator").lower().encode()).hexdigest(), 16)
    return str(ordered[n % len(ordered)]["voice_id"])


class ElevenLabsSoundProvider(SoundProvider):
    kinds = KINDS
    service = "ElevenLabs"
    timeout = 180

    def __init__(self, name: str = "elevenlabs_sound", api_key_env: str = "ELEVENLABS_API_KEY",
                 base_url: str | None = None, usd_per_credit: float | None = None,
                 usd_per_minute: dict[str, float] | None = None, retry_wait: float = RETRY_WAIT):
        self.name = name
        self.api_key_env = api_key_env
        self.base_url = (base_url or BASE_URL).rstrip("/")
        self.usd_per_credit = usd_per_credit
        self.usd_per_minute = {**USD_PER_MINUTE, **(usd_per_minute or {})}
        self.retry_wait = retry_wait
        self._sub: dict[str, Any] | None = None
        self._voices: list[dict[str, Any]] | None = None

    # -- the shape of one call ------------------------------------------------------------------------------------
    @staticmethod
    def kind_of(options: dict[str, Any] | None) -> str:
        k = str((options or {}).get("kind") or "effect")
        return k if k in KINDS else "effect"

    def seconds(self, options: dict[str, Any] | None) -> float:
        kind = self.kind_of(options)
        if kind == "voice":  # a line is as long as its words
            return max(1.0, _num((options or {}).get("seconds"), 3.0))
        lo, hi = EFFECT_SECONDS if kind == "effect" else MUSIC_SECONDS
        return max(lo, min(hi, _num((options or {}).get("seconds"), DEFAULT_SECONDS[kind])))

    def build(self, model: str, prompt: str, options: dict[str, Any] | None) -> tuple[str, dict[str, Any]]:
        """The path and JSON body for one sound (always an explicit length, so the price is known first)."""
        opts = options or {}
        kind, secs = self.kind_of(opts), self.seconds(opts)
        if kind == "voice":  # the voices are already chosen (:meth:`with_voices`)
            lines = [ln for ln in (opts.get("lines") or []) if isinstance(ln, dict) and ln.get("text")]
            if len(lines) > 1:
                return "/v1/text-to-dialogue?output_format=mp3_44100_128", {
                    "inputs": [{"text": str(ln["text"]), "voice_id": str(ln.get("voice_id") or "default")}
                               for ln in lines], "model_id": DIALOGUE_MODEL}
            text = voice_text(prompt, opts)
            vid = str((lines[0].get("voice_id") if lines else "") or opts.get("voice_id") or "default")
            return (f"/v1/text-to-speech/{urllib.parse.quote(vid, safe='')}?output_format=mp3_44100_128",
                    {"text": text, "model_id": VOICE_MODEL})
        if kind == "music":
            body: dict[str, Any] = {"prompt": prompt, "music_length_ms": int(round(secs * 1000))}
            if model and model not in ("music", "default"):
                body["model_id"] = model
            return "/v1/music?output_format=mp3_44100_128", body
        body = {"text": prompt, "duration_seconds": round(secs, 2), "loop": bool(opts.get("loop")),
                "prompt_influence": float(opts.get("prompt_influence", 0.3))}
        if model and model not in ("effects", "sound", "default"):
            body["model_id"] = model
        return "/v1/sound-generation?output_format=mp3_44100_128", body

    # -- http -------------------------------------------------------------------------------------------------------
    def _key(self) -> str:
        return vault.get(self.api_key_env) or "proxy-injected"  # the proxy puts the real key in

    def _http_error(self, code: int, detail: str, path: str) -> ProviderError:
        """The plain sentence for an error answer (``detail`` has no key in it)."""
        low = detail.lower()
        if code == 401:
            return ProviderError(f"{self.name}: the key was refused (HTTP 401). Check the ElevenLabs key in "
                                 "Settings → Services.")
        if code == 402 or "quota" in low or "credits" in low and ("out of" in low or "insufficient" in low):
            return ProviderError(f"{self.name}: out of credits ({detail}). Top up or wait for next month's "
                                 "ElevenLabs credits, then make the sound again.", out_of_credit=True)
        return ProviderError(f"{self.name}: HTTP {code} {detail}", retryable=code in (408, 429, 500, 502, 503, 504))

    def _unreachable(self, reason: Any) -> ProviderError:
        return ProviderError(f"{self.name}: couldn't reach ElevenLabs ({reason}). Check the internet "
                             "connection, then try again.", retryable=True)

    def _request(self, method: str, path: str, body: dict | None = None, raw: bool = False,
                 timeout: float | None = None) -> Any:
        key = self._key()
        headers = {"Content-Type": "application/json", "Accept": "audio/mpeg" if raw else "application/json"}
        if key:
            headers = {"xi-api-key": key, **headers}
        req = urllib.request.Request(
            self.base_url + path, data=json.dumps(body).encode() if body is not None else None, method=method,
            headers=headers)
        try:
            with _urlopen(req, timeout or self.timeout) as r:
                data = r.read()
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:400]
            try:
                d = json.loads(detail).get("detail")
                detail = (d.get("message") or d.get("status") or detail) if isinstance(d, dict) else (d or detail)
            except (ValueError, AttributeError):
                pass
            detail = str(detail).replace(key, "…") if key and key != "proxy-injected" else str(detail)
            raise self._http_error(e.code, detail, path) from e
        except (urllib.error.URLError, OSError) as e:
            raise self._unreachable(getattr(e, "reason", e)) from e
        if raw:
            return data
        try:
            return json.loads(data or b"{}")
        except ValueError as e:
            raise ProviderError(f"{self.name}: an answer that wasn't understood") from e

    # -- voices -------------------------------------------------------------------------------------------------
    def voices(self) -> list[dict[str, Any]]:
        """The voices to speak with (``GET /v1/voices``), read once."""
        if self._voices is None:
            got = self._request("GET", "/v1/voices") or {}
            rows = got.get("voices") if isinstance(got, dict) else got
            self._voices = [v for v in rows or [] if isinstance(v, dict) and v.get("voice_id")]
        return self._voices

    def with_voices(self, prompt: str, options: dict[str, Any] | None) -> dict[str, Any]:
        """The options of a voice task with a voice chosen for each speaker (the same speaker, the same voice)."""
        opts = dict(options or {})
        voices = self.voices()
        if not voices and not self.default_voice:
            raise ProviderError(f"{self.name}: no voices to speak with. Add a voice in {self.service} first.")
        hint = str(opts.get("voice") or "")

        def choose(speaker: str, own: str = "") -> str:
            return pick_voice(voices, speaker, own or (hint if speaker == opts.get("speaker") else "")) \
                or self.default_voice

        lines = [dict(ln) for ln in (opts.get("lines") or []) if isinstance(ln, dict) and ln.get("text")]
        if lines:
            for ln in lines:
                ln["voice_id"] = choose(str(ln.get("speaker") or ""), str(ln.get("voice") or ""))
            opts["lines"] = lines
        else:
            opts["voice_id"] = choose(str(opts.get("speaker") or ""), hint)
        return opts

    default_voice = ""  # what to speak with when the service lists no voices ("" : none)

    def subscription(self) -> dict[str, Any]:
        self._sub = self._request("GET", "/v1/user/subscription") or {}
        return self._sub

    def _credits_left(self) -> float | None:
        try:
            s = self.subscription()
            return float(s["character_limit"]) - float(s["character_count"])
        except (ProviderError, KeyError, TypeError, ValueError):
            return None

    # -- the interface -------------------------------------------------------------------------------------------------
    def quote(self, model: str, prompt: str, options: dict[str, Any] | None = None) -> float | None:
        kind = self.kind_of(options)
        if kind == "voice":  # by the character: the words, else as many as the length would hold
            chars = len(voice_text(prompt, options)) or self.seconds(options) * CHARS_PER_SECOND
            return round(chars / 1000.0 * USD_PER_1K_CHARS, 6)
        return round(self.seconds(options) / 60.0 * self.usd_per_minute[kind], 6)

    def generate(self, model: str, prompt: str, options: dict[str, Any] | None = None) -> tuple[bytes, str, Usage]:
        if self.kind_of(options) == "voice":
            options = self.with_voices(prompt, options)
        path, body = self.build(model, prompt, options)
        before = self._credits_left()
        try:
            data = self._request("POST", path, body, raw=True)
        except ProviderError as e:
            if not e.retryable:
                raise
            time.sleep(self.retry_wait)
            data = self._request("POST", path, body, raw=True)  # once more, the same request
        if not data:
            raise ProviderError(f"{self.name}: the sound came back empty")
        cost = self.quote(model, prompt, options)
        after = self._credits_left() if before is not None else None
        if before is not None and after is not None and self.usd_per_credit and before >= after:
            cost = round((before - after) * float(self.usd_per_credit), 6)
        ext = "wav" if data[:4] == b"RIFF" else "mp3"
        return data, ext, Usage(cost_usd=cost)

    def licence(self) -> dict[str, Any]:
        try:
            tier = str((self._sub or self.subscription()).get("tier") or "").lower()
        except ProviderError:
            tier = ""
        if not tier:
            return {"commercial": None, "words": "ElevenLabs' plan couldn't be read, so whether you may sell what it "
                    "makes isn't known.", "link": TERMS, "read_on": READ_ON, "tier": ""}
        if tier == "free":
            return {"commercial": False, "words": "ElevenLabs' free plan doesn't allow selling what it makes and "
                    "wants a credit line. A paid plan (Starter or above) does.", "link": TERMS, "read_on": READ_ON,
                    "tier": tier}
        return {"commercial": True, "words": f"ElevenLabs' paid plan ({tier}): you may use what it makes in a game "
                "you sell.", "link": TERMS, "read_on": READ_ON, "tier": tier}

    def balance(self) -> float | None:
        if not self.usd_per_credit:  # credits can't be turned into dollars: not known
            return None
        left = self._credits_left()
        if left is None:
            return None
        return round(left * float(self.usd_per_credit), 6)
