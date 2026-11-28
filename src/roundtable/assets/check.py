"""The release check: every borrowed asset is recorded and allowed.

Run before any release (the ship stage) and as the proof line "Every borrowed asset is recorded and allowed":

* every file under ``assets/third_party/`` belongs to an entry in ``ASSETS.json``, and every file an entry
  names is there (an Unreal entry's ``content_paths`` folders too);
* every entry's licence is one the table knows; no NC or ND licence, nothing "unknown"; copyleft code is a
  question for the owner, not a pass;
* every credit-needed entry is in ``CREDITS.md``;
* licence files that must travel with the asset (fonts, MIT, GPL add-ons) are there;
* no store-only file is tracked by git in a public repository (or one whose visibility isn't known);
* store files are packed inside the game, never left as loose files to take (a warning, for the kind's
  packing step to settle);
* a file changed since it was fetched is a warning (an edited CC0 file is fine; an edited store file may
  not be).

:func:`check_links` (do the links still answer?) is a quiet warning only and never runs in the release check
itself: the network isn't touched there.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from . import gitrules, ledger, licences
from .fetch import THIRD_PARTY, sha256_of
from .ledger import Entry
from .model import Opener

PROOF_LINE = "Every borrowed asset is recorded and allowed"


@dataclass
class Problem:
    code: str          # unrecorded, missing, unknown_licence, refused_licence, ask_licence, no_credit,
                       # no_licence_file, public_store_asset
    text: str          # one plain sentence, with what to do next
    asset: str = ""    # the entry's id, when there is one
    card: bool = False  # the owner must choose (a card in the app), not just an agent


@dataclass
class Report:
    problems: list[Problem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    assets: int = 0

    @property
    def ok(self) -> bool:
        return not self.problems

    def headline(self) -> str:
        if self.ok:
            if not self.assets:
                return "No borrowed assets to check"
            return f"All {self.assets} borrowed asset{'s are' if self.assets != 1 else ' is'} recorded and allowed"
        n = len(self.problems)
        return f"{n} thing{'s' if n != 1 else ''} to fix before release in the borrowed assets"

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "headline": self.headline(), "assets": self.assets, "warnings": list(self.warnings),
                "problems": [p.__dict__ for p in self.problems]}


def _files_under(root: Path, folder: Path) -> list[str]:
    base = root / folder
    if not base.exists():
        return []
    return sorted(p.relative_to(root).as_posix() for p in base.rglob("*") if p.is_file())


def release_check(root: Path | str, *, public_repo: bool | None = None, for_sale: bool = True,
                  tracked_files: set[str] | None = None, git: bool = True,
                  entries: Iterable[Entry] | None = None) -> Report:
    """The check on one project. ``tracked_files`` None and ``git`` true: asked of git (``gitrules.tracked``)."""
    root = Path(root)
    rows = list(entries) if entries is not None else ledger.read(root)
    rep = Report(assets=len(rows))
    owned: set[str] = set()
    for e in rows:
        owned.update(str(f["path"]) for f in e.files)
    # 1. files nobody recorded
    readme = gitrules.README.as_posix()
    loose = [p for p in _files_under(root, THIRD_PARTY) if p not in owned and p != readme
             and not p.endswith(".part") and "/.unpack-" not in p and not _in_home(p, rows)]
    if loose:
        rep.problems.append(Problem(
            "unrecorded", f"{len(loose)} file{'s' if len(loose) != 1 else ''} in assets/third_party "
            f"{'aren' if len(loose) != 1 else 'isn'}'t recorded (first: {loose[0]}). Tap Fix to record "
            "where they came from, or remove them.", card=True))
    credits = (root / ledger.CREDITS_FILE).read_text(encoding="utf-8") if (root / ledger.CREDITS_FILE).exists() else ""
    for e in rows:
        lic = e.lic
        # 2. the files an entry names are there
        missing = [f["path"] for f in e.files if not (root / str(f["path"])).is_file()]
        # a store asset is kept out of git, so it may be missing on this machine (in the cloud, say)
        missing_ok = not e.public_repo_ok and e.got_by != "fetched"
        if missing and not missing_ok:
            rep.problems.append(Problem("missing", f"“{e.name}” is missing {len(missing)} of its files "
                                        f"(first: {missing[0]}). Tap Fetch again.", e.id))
        elif missing:
            rep.warnings.append(f"“{e.name}” isn't on this computer ({len(missing)} files); it is added on "
                                "your PC")
        for cp in e.content_paths:
            if not (root / cp).exists() and not missing_ok:
                rep.problems.append(Problem("missing", f"“{e.name}” should be in {cp}, but that folder "
                                            "isn't there. Tap Add again.", e.id))
        # 3. the licence
        verdict, why = licences.judge(e.licence, for_sale=for_sale, public_repo=False if not e.public_repo_ok
                                      else public_repo)
        if lic.id == "unknown":
            rep.problems.append(Problem("unknown_licence", f"“{e.name}” has no licence the harness "
                                        "knows. Tap to say what it is, or remove it.", e.id, card=True))
        elif lic.refused or verdict == "refuse":
            rep.problems.append(Problem("refused_licence", f"“{e.name}”: {why}. Remove it, or tap to "
                                        "pick another.", e.id, card=True))
        elif lic.copyleft_code:
            rep.problems.append(Problem("ask_licence", f"“{e.name}” ({lic.name}): {lic.plain}.", e.id,
                                        card=True))
        # 4. credits
        if lic.credit and e.credit() not in credits:
            rep.problems.append(Problem("no_credit", f"“{e.name}” needs a credit that isn't in "
                                        "assets/CREDITS.md. Tap Fix to write it again.", e.id))
        # 5. licence files that travel with it
        if lic.licence_file and not missing:
            lf = e.licence_text_file
            if not lf or not (root / lf).is_file():
                rep.problems.append(Problem("no_licence_file", f"“{e.name}” must keep its licence "
                                            "file with it, and it isn't there. Tap Fetch again.", e.id))
        # 6. loose store files
        if lic.packed_only:
            rep.warnings.append(f"“{e.name}” must ship packed inside the game, not as loose files")
        # 7. changed since fetched
        changed = [f["path"] for f in e.files if f.get("sha256") and (root / str(f["path"])).is_file()
                   and sha256_of(root / str(f["path"])) != f["sha256"]]
        if changed:
            note = "" if lic.public_repo else " (check its licence allows changes)"
            rep.warnings.append(f"“{e.name}”: {len(changed)} file{'s' if len(changed) != 1 else ''} "
                                f"changed since it was fetched{note}")
    # 8. store files in a public repository
    if git and tracked_files is None:
        tracked_files = gitrules.tracked(root)
    for text in gitrules.public_refusals(rows, tracked_files, public_repo):
        rep.problems.append(Problem("public_store_asset", text, card=True))
    return rep


def _in_home(path: str, rows: list[Entry]) -> bool:
    """A file inside a store entry's folder (its file list may be partial: an Unreal pack, say)."""
    for e in rows:
        if not e.public_repo_ok and e.folder and (path == e.folder or path.startswith(e.folder.rstrip("/") + "/")):
            return True
    return False


def proof(root: Path | str, **kw: Any) -> tuple[bool, str]:
    """(passed, the line) for the proof run: "Every borrowed asset is recorded and allowed" or what's wrong."""
    rep = release_check(root, **kw)
    return rep.ok, (PROOF_LINE if rep.ok else f"{PROOF_LINE}: no. " + rep.problems[0].text)


def check_links(entries: Iterable[Entry], opener: Opener, limit: int = 50) -> list[str]:
    """Quiet warnings for entries whose page no longer answers. Never part of the release check."""
    out = []
    for e in list(entries)[:limit]:
        if not e.url.startswith("https://"):
            continue
        try:
            status, _ = opener("HEAD", e.url, {}, None)
        except Exception:
            status = 0
        if not status or status >= 400:
            out.append(f"The page for “{e.name}” didn't answer ({status or 'no answer'}); its licence was "
                       "recorded when it was fetched, so nothing needs doing unless you want to check")
    return out
