"""What of a borrowed asset may enter git.

* Free, openly licensed files (CC0, CC BY, OFL, MIT…) of at most :data:`COMMIT_MAX` each are committed.
* Bigger ones, and every store asset (Fab, Royalty Free, Mixamo: ``public_repo_ok`` false), are kept out of
  git. They may go into **Git LFS** only in a **private** repository and only once the owner said yes for
  this project (``lfs_ok``, the one-tap card "Keep these big files in the project's history?").
* A store asset in a public repository (or one whose visibility isn't known) is never committed: the
  release check refuses it if it is tracked.

Kept-out files are listed in ``assets/third_party/README.md`` (what to fetch again and from where) and
ignored by a marked block in the project's ``.gitignore`` (for the owner's own apps, ``.git/info/exclude``,
as ``harness/repostage.py`` does for ``.harness/``), so the owner's own lines are never touched.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from . import ledger
from .fetch import THIRD_PARTY
from .ledger import Entry

COMMIT_MAX = 5 * 1024 * 1024
BEGIN = "# >>> Darkness Harness: borrowed assets (written for you; edit ASSETS.json, not these lines)"
END = "# <<< Darkness Harness: borrowed assets"
LFS_CARD = "Keep these big files in the project's history? (uses Git LFS storage)"
README = THIRD_PARTY / "README.md"

Runner = Callable[[list[str], Path], tuple[int, str]]


def _run(args: list[str], cwd: Path) -> tuple[int, str]:
    try:
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout
    except (OSError, subprocess.SubprocessError):
        return 1, ""


@dataclass
class GitPlan:
    ignore: list[str] = field(default_factory=list)       # paths kept out of git
    lfs: list[str] = field(default_factory=list)          # paths kept in Git LFS
    commit: list[str] = field(default_factory=list)       # paths committed as usual
    asks: list[str] = field(default_factory=list)         # one-tap questions for the owner
    in_git: dict[str, str] = field(default_factory=dict)  # entry id -> "no" | "yes" | "lfs"
    refetch: list[Entry] = field(default_factory=list)    # entries whose files are (partly) out of git


def plan(root: Path | str, entries: Iterable[Entry] | None = None, *, public_repo: bool | None,
         lfs_ok: bool = False) -> GitPlan:
    """Decide for every file of every entry. ``public_repo`` None = not known: treated as public."""
    private = public_repo is False
    out = GitPlan()
    for e in sorted(entries if entries is not None else ledger.read(root), key=lambda x: x.id):
        homes = [h for h in [e.folder, *e.content_paths] if h]
        if not e.public_repo_ok:
            if private and lfs_ok:
                out.lfs += homes
                out.in_git[e.id] = "lfs"
            else:
                out.ignore += homes
                out.in_git[e.id] = "no"
                out.refetch.append(e)
                if private and LFS_CARD not in out.asks:
                    out.asks.append(LFS_CARD)
            continue
        kinds = set()
        for f in e.files:
            path = str(f["path"])
            if int(f.get("size") or 0) <= COMMIT_MAX:
                out.commit.append(path)
                kinds.add("yes")
            elif private and lfs_ok:
                out.lfs.append(path)
                kinds.add("lfs")
            else:
                out.ignore.append(path)
                kinds.add("no")
                if private and LFS_CARD not in out.asks:
                    out.asks.append(LFS_CARD)
        if "no" in kinds:
            out.refetch.append(e)
        out.in_git[e.id] = "lfs" if "lfs" in kinds else ("no" if kinds == {"no"} or not kinds else "yes")
    return out


def _block(lines: list[str]) -> str:
    return "\n".join([BEGIN, *lines, END]) + "\n"


def _replace_block(text: str, lines: list[str]) -> str:
    start, end = text.find(BEGIN), text.find(END)
    if start != -1 and end != -1 and end > start:
        text = text[:start] + text[end + len(END):].lstrip("\n")
    text = text.rstrip("\n")
    if not lines:
        return (text + "\n") if text else ""
    return (text + "\n\n" if text else "") + _block(lines)


def _exclude_path(root: Path, runner: Runner) -> Path:
    code, out = runner(["git", "rev-parse", "--git-path", "info/exclude"], root)
    rel = out.strip() if code == 0 and out.strip() else ".git/info/exclude"
    p = Path(rel)
    return p if p.is_absolute() else root / p


def apply(root: Path | str, gp: GitPlan, *, own_app: bool = False, runner: Runner | None = None) -> list[str]:
    """Write the ignore block, the LFS lines, the README of what to fetch again, and ``in_git`` in the ledger.
    Returns the files written (relative to ``root``)."""
    root = Path(root)
    runner = runner or _run
    touched: list[str] = []
    ignore_lines = ["/" + p.strip("/") for p in sorted(set(gp.ignore))]
    target = _exclude_path(root, runner) if own_app else root / ".gitignore"
    old = target.read_text(encoding="utf-8") if target.exists() else ""
    new = _replace_block(old, ignore_lines)
    if new != old:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(new, encoding="utf-8", newline="\n")
        touched.append(str(target.relative_to(root)) if root in target.parents else str(target))
    attrs = root / ".gitattributes"
    old = attrs.read_text(encoding="utf-8") if attrs.exists() else ""
    lfs_lines = []
    for p in sorted(set(gp.lfs)):
        pat = p.strip("/").replace(" ", "[[:space:]]")
        lfs_lines.append(f"{pat}/** filter=lfs diff=lfs merge=lfs -text" if not Path(p).suffix
                         else f"{pat} filter=lfs diff=lfs merge=lfs -text")
    new = _replace_block(old, lfs_lines)
    if new != old:
        attrs.write_text(new, encoding="utf-8", newline="\n")
        touched.append(".gitattributes")
    (root / README).parent.mkdir(parents=True, exist_ok=True)
    (root / README).write_text(readme_text(gp), encoding="utf-8", newline="\n")
    touched.append(README.as_posix())
    for asset_id, state in gp.in_git.items():
        e = ledger.get(root, asset_id)
        if e is not None and e.in_git != state:
            ledger.update(root, asset_id, in_git=state)
    return touched


def readme_text(gp: GitPlan) -> str:
    out = ["# Ready-made assets", "", "The files in this folder came from other people's sites. "
           "Their licences and credits are in ../ASSETS.json and ../CREDITS.md.", ""]
    if gp.refetch:
        out += ["## Not kept in git", "", "These are kept out of the project's history (too big, or their licence "
                "doesn't allow sharing the files). Get them again from:", ""]
        for e in gp.refetch:
            how = "an agent fetches it again" if e.got_by == "fetched" else "you get it again there"
            out.append(f"- {e.name}: {e.url or e.source} ({how}; into {e.folder or ', '.join(e.content_paths)})")
        out.append("")
    return "\n".join(out)


def tracked(root: Path | str, runner: Runner | None = None) -> set[str] | None:
    """Files git tracks in ``root`` (posix paths), or None when it isn't a git repository."""
    code, out = (runner or _run)(["git", "ls-files", "-z"], Path(root))
    if code != 0:
        return None
    return {p for p in out.split("\0") if p}


def public_refusals(entries: Iterable[Entry], tracked_files: set[str] | None, public_repo: bool | None) -> list[str]:
    """Plain sentences for every store-only asset with files tracked by git in a public (or unknown) repository."""
    if not tracked_files or public_repo is False:
        return []
    out = []
    for e in entries:
        if e.public_repo_ok:
            continue
        homes = [h.strip("/") for h in [e.folder, *e.content_paths] if h]
        hit = [t for t in tracked_files if any(t == h or t.startswith(h + "/") for h in homes)]
        if hit:
            out.append(f"“{e.name}” is in git, but its licence never allows its files in a public "
                       f"repository ({len(hit)} file{'s' if len(hit) != 1 else ''}). Tap Fix to take them out of git "
                       "(they stay on your computer), or make the repository private.")
    return out
