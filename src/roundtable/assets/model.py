"""The asset finder's shared shapes: a need, a candidate, what was fetched, and the Source every adapter is.

Frozen at 1.6 (helper 1) so the other adapters (Fab, Sketchfab, Freesound, the link-only cards) and the harness's
asset stage can be written side by side. Add fields only with a default; never rename or remove one.

Everything a source sends back (titles, authors, descriptions) is outside text: it is tidied here
(:func:`tidy`) and wrapped with ``scout.untrusted`` before a model reads it (``finder.for_model``).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Callable, Literal, Mapping, Protocol, runtime_checkable

Access = Literal["fetch", "owner_taps", "on_pc"]
ACCESS: tuple[str, ...] = ("fetch", "owner_taps", "on_pc")

# What an asset is. Free words are mapped onto these by :func:`what_of`.
WHATS: tuple[str, ...] = ("model", "texture", "material", "hdri", "font", "sound", "music", "sprites", "kit",
                          "animation", "add-on", "tool", "other")

# ``opener(method, url, headers, data) -> (status, body)``: the same shape as ``harness/websearch.Opener``,
# injected so tests never touch the network.
Opener = Callable[[str, str, dict[str, str], "bytes | None"], tuple[int, bytes]]

_WHAT_WORDS = {
    "model": ("model", "models", "mesh", "prop", "props", "3d", "character", "characters", "gltf", "fbx"),
    "texture": ("texture", "textures", "surface"),
    "material": ("material", "materials", "pbr", "shader"),
    "hdri": ("hdri", "hdr", "sky", "skybox", "environment map", "skies"),
    "font": ("font", "fonts", "typeface", "lettering"),
    "sound": ("sound", "sounds", "sfx", "effect", "effects", "noise"),
    "music": ("music", "song", "track", "soundtrack", "loop"),
    "sprites": ("sprite", "sprites", "tiles", "tileset", "tilemap", "2d", "pixel", "icons", "ui"),
    "kit": ("kit", "pack", "set", "bundle", "environment"),
    "animation": ("animation", "animations", "mocap", "rig"),
    "add-on": ("add-on", "addon", "plugin", "plug-in", "script", "scripts", "extension"),
    "tool": ("tool", "tools", "editor"),
}


def what_of(text: str) -> str:
    """The closest of :data:`WHATS` for free words ("a pixel tileset" -> "sprites"); "other" if none fits."""
    t = str(text or "").strip().lower()
    if t in WHATS:
        return t
    words = set(re.findall(r"[a-z0-9][a-z0-9+-]*", t))
    for what, hints in _WHAT_WORDS.items():
        if any((h in words) if " " not in h else (h in t) for h in hints):
            return what
    return "other"


_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f​-‏‪-‮⁦-⁩]")
_TAG = re.compile(r"<[^>]{0,400}>")


def tidy(value: Any, limit: int = 200) -> str:
    """Outside text made safe to show: no markup, no control or direction characters, one line, capped."""
    s = _TAG.sub(" ", str(value or ""))
    s = _CTRL.sub("", s)
    s = " ".join(s.split())
    return s[:limit].rstrip()


def safe_id(value: Any) -> str:
    """An id fit for a folder name: letters, digits, ``-``, ``_`` and ``.`` only, never ``..``, 80 at most."""
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value or "")).strip("-.")
    s = re.sub(r"\.{2,}", ".", s)[:80].strip("-.")
    return s or "asset"


@dataclass(frozen=True)
class Need:
    """What the project is looking for: "a low-poly forest", what = "kit"."""

    words: str
    what: str = "other"
    kind: str = ""                 # the project's kind id (godot-game, browser-game…); "" when none
    engine: str = ""               # godot, unreal, blender, web… ("" = any)
    engine_version: str = ""       # "4.3", "5.6"…
    for_sale: bool = True          # False only when the owner marked the project "just for me"
    public_repo: bool | None = None  # None = not known (treated as public where it matters)
    max_price: float | None = None   # None = no limit; 0 = free only
    style: str = ""                # "pixel art", "low poly"… (helps the ranking)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Need":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in dict(d or {}).items() if k in names})


@dataclass
class Candidate:
    """One asset a source offers. ``price`` None = free. ``licence`` is a licence id (``licences.find``)."""

    source: str
    id: str
    title: str
    url: str
    what: str = "other"
    price: float | None = None
    currency: str = ""             # "GBP", "USD"… when ``price`` is set
    licence: str = "unknown"
    engines: tuple[str, ...] = ()  # () = any
    engine_versions: str = ""      # "4.2+", "5.6–5.8"…
    rating: float | None = None    # 0–5
    size: int | None = None        # bytes, when the source says
    preview: str = ""              # a picture's address
    why_it_fits: str = ""          # one plain sentence
    saves_tasks: int = 0
    saves_usd: float = 0.0
    access: str = "fetch"          # one of ACCESS
    author: str = ""
    tags: tuple[str, ...] = ()
    extra: dict[str, Any] = field(default_factory=dict)  # what the source needs again at fetch time

    @property
    def key(self) -> str:
        return f"{self.source}/{self.id}"

    @property
    def free(self) -> bool:
        return not self.price

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["engines"] = list(self.engines)
        d["tags"] = list(self.tags)
        d["key"] = self.key
        return d

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "Candidate":
        names = {f.name for f in fields(cls)}
        kw = {k: v for k, v in dict(d or {}).items() if k in names}
        for k in ("engines", "tags"):
            if k in kw:
                kw[k] = tuple(kw[k] or ())
        kw["extra"] = dict(kw.get("extra") or {})
        return cls(**kw)


@dataclass(frozen=True)
class FetchedFile:
    path: str       # relative to the project's root, with forward slashes
    size: int
    sha256: str


@dataclass
class Fetched:
    """What :meth:`Source.fetch` put on disk, under ``folder`` (relative to the project's root)."""

    candidate: Candidate
    folder: str
    files: list[FetchedFile]
    licence: str                   # the exact licence id (may be narrower than the candidate's)
    licence_file: str = ""         # a licence text kept with the files ("" when none travels)
    version: str = ""
    author: str = ""
    credit_line: str = ""          # "" = the ledger writes one from the licence
    notes: list[str] = field(default_factory=list)


class SourceError(Exception):
    """A source couldn't do something; the message is one plain sentence that says what to do next."""


@runtime_checkable
class Source(Protocol):
    """One place assets come from. ``access``: "fetch" (an agent downloads it), "owner_taps" (the owner gets it
    on the source's own site), "on_pc" (an agent on the owner's PC adds it once the owner has it)."""

    id: str
    name: str
    access: str
    kinds: tuple[str, ...]         # project kinds it suits; () = every kind
    terms_checked: str             # the date its terms were read ("" = never: the source stays off)
    terms_url: str

    def ready(self, settings: Mapping[str, Any]) -> bool: ...

    def search(self, need: Need, n: int, opener: Opener) -> list[Candidate]: ...

    def fetch(self, cand: Candidate, dest: Any, opener: Opener) -> Fetched: ...

    def open_url(self, cand: Candidate) -> str: ...
