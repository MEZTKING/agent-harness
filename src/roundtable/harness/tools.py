"""Workspace tools offered to every chat model, whatever its provider.

All paths are confined to the project directory. ``run_command`` runs a
real shell in the project directory with a timeout - it is NOT a security
sandbox; disable it with ``workspace.allow_shell: false`` if you don't
trust the models you route to. Before it runs, the gate (``gate.py``, "Ask me
first") may hold a command for the owner's tap.
"""

from __future__ import annotations

import difflib
import fnmatch
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ..providers.base import ToolSpec
from . import livecmd
from .gate import Gate
from .safeenv import clean_env

MAX_OUTPUT = 12_000
MAX_CHANGE_DIFF = 8_000  # the diff kept with a write or an edit, for the Session view
SKIP_DIRS = {".git", ".harness", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".pytest_cache"}


class ToolError(Exception):
    pass


def _truncate(s: str, limit: int = MAX_OUTPUT) -> str:
    if len(s) <= limit:
        return s
    half = limit // 2
    return f"{s[:half]}\n... [{len(s) - limit} chars truncated] ...\n{s[-half:]}"


@dataclass
class Tool:
    spec: ToolSpec
    fn: Callable[[dict[str, Any]], str]
    terminal: bool = False  # calling it ends the agent loop (e.g. submit_plan)


@dataclass
class Toolbox:
    tools: dict[str, Tool] = field(default_factory=dict)
    captured: dict[str, Any] = field(default_factory=dict)  # args of terminal tools
    source: Any = None  # the Workspace its file tools write through (for take_change)
    # Asked before any tool's handler runs (wave 8: what each job may do, harness/perms.py): each gets the tool's
    # name and arguments; a sentence back is the refusal the model is told, and the tool isn't run. Empty by
    # default, so nothing changes until something adds one.
    guards: list[Callable[[str, dict[str, Any]], str | None]] = field(default_factory=list)

    def add(self, tool: Tool) -> None:
        self.tools[tool.spec.name] = tool

    def specs(self) -> list[ToolSpec]:
        return [t.spec for t in self.tools.values()]

    def call(self, name: str, args: dict[str, Any]) -> tuple[str, bool]:
        tool = self.tools.get(name)
        if not tool:
            return f"unknown tool {name!r}; available: {sorted(self.tools)}", True
        if "_invalid_json" in args:
            return "your tool arguments were not valid JSON; try again", True
        refusal = self._refused(name, args)
        if refusal:
            return refusal, True
        try:
            out = tool.fn(args)
            if tool.terminal:
                self.captured[name] = args
            return out, False
        except ToolError as e:
            return str(e), True
        except Exception as e:  # tool bugs shouldn't kill the run
            return f"{type(e).__name__}: {e}", True

    def _refused(self, name: str, args: dict[str, Any]) -> str | None:
        """The first guard's refusal, or None. A guard that breaks refuses: a permission check never fails open."""
        for g in self.guards:
            try:
                answer = g(name, args)
            except Exception as e:
                return f"The check of what this job may do failed ({type(e).__name__}), so {name} wasn't run."
            if isinstance(answer, str) and answer:
                return answer
        return None

    def done(self) -> bool:
        return any(self.tools[n].terminal for n in self.captured if n in self.tools)

    def take_change(self) -> dict[str, Any] | None:
        """What the last write or edit changed ({diff, added, removed}), once; None otherwise."""
        ws = self.source
        change = getattr(ws, "last_change", None)
        if ws is not None:
            ws.last_change = None
        return change

    def take_waited(self) -> int:
        """How long (ms) the last command waited for the owner's answer, once; 0 otherwise."""
        ws = self.source
        waited = int(getattr(ws, "_waited_ms", 0) or 0)
        if ws is not None and waited:
            ws._waited_ms = 0
        return waited


def file_change(rel: str, old: str, new: str) -> dict[str, Any]:
    """A unified diff of one file's change, trimmed, with the lines added and removed."""
    lines = list(difflib.unified_diff(old.splitlines(), new.splitlines(), f"a/{rel}", f"b/{rel}", lineterm="", n=2))
    added = sum(1 for ln in lines[2:] if ln.startswith("+"))
    removed = sum(1 for ln in lines[2:] if ln.startswith("-"))
    diff = "\n".join(lines)
    if len(diff) > MAX_CHANGE_DIFF:
        diff = diff[:MAX_CHANGE_DIFF] + "\n... (the rest of the change is in the file)"
    return {"path": rel, "diff": diff, "added": added, "removed": removed, "new_file": not old}


def _obj(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


class Workspace:
    def __init__(self, root: str | Path, allow_shell: bool = True, command_timeout: int = 120,
                 gate: Gate | None = None):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.allow_shell = allow_shell
        self.command_timeout = command_timeout
        # "Ask me first": a command may wait for the owner. Without settings handed in, the gate reads the
        # project's own setting, $ROUNDTABLE_GATE and the default (the orchestrator gives it harness.yaml's).
        self.gate: Gate | None = gate if gate is not None else Gate(self.root)
        self.changed: set[str] = set()
        self.last_change: dict[str, Any] | None = None  # the last write or edit, for the Session view
        self._waited_ms = 0  # the last command's wait for the owner (Ask me first), for the Session view

    def path(self, rel: str, read_spill: bool = False) -> Path:
        p = (self.root / rel).resolve()
        if p != self.root and self.root not in p.parents:
            raise ToolError(f"path {rel!r} is outside the project")
        parts = p.relative_to(self.root).parts
        if parts[:2] == (".harness", "scratch"):  # the workers' own throwaway scripts
            return p
        if read_spill and parts[:2] == (".harness", "spill"):
            return p  # the token saver's saved originals may be read, never written
        if ".harness" in parts:
            raise ToolError("the .harness directory is managed by the harness")
        return p

    def _may_send(self, p: Path) -> None:
        """A ready-made asset whose licence forbids AI input (Mixamo, Fab…) is never read into a model's
        context (assets/ledger.py). Only looked up when the project has an asset record."""
        from ..assets import ledger

        if not (self.root / ledger.ASSETS_FILE).is_file():
            return
        ok, why = ledger.may_send_to_model(self.root, p.relative_to(self.root).as_posix())
        if not ok:
            raise ToolError(why)

    # -- tool implementations --------------------------------------------
    def read_file(self, a: dict) -> str:
        p = self.path(a["path"], read_spill=True)
        if not p.is_file():
            raise ToolError(f"no such file: {a['path']}")
        self._may_send(p)
        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        ranged = a.get("start_line") or a.get("end_line")
        if not ranged and len(lines) > WHOLE_FILE_LINES:
            return _outline_and_head(a["path"], lines)
        start = max(int(a.get("start_line") or 1), 1)
        end = min(int(a.get("end_line") or len(lines)), start + MAX_RANGE_LINES - 1)
        body = "\n".join(f"{i}\t{line}" for i, line in enumerate(lines[start - 1 : end], start))
        more = (f"\n(stopped at line {end} of {len(lines)}: ask for the next lines with start_line={end + 1})"
                if end < len(lines) and int(a.get("end_line") or len(lines)) > end else "")
        return _truncate((body or "(empty file)") + more, 40_000)

    def write_file(self, a: dict) -> str:
        p = self.path(a["path"])
        p.parent.mkdir(parents=True, exist_ok=True)
        old = p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""
        p.write_text(a["content"], encoding="utf-8")
        self.changed.add(str(p.relative_to(self.root)))
        self.last_change = file_change(p.relative_to(self.root).as_posix(), old, a["content"])
        return f"wrote {a['path']} ({len(a['content'])} chars)"

    def edit_file(self, a: dict) -> str:
        p = self.path(a["path"])
        if not p.is_file():
            raise ToolError(f"no such file: {a['path']}")
        text = p.read_text(encoding="utf-8")
        old, new = a["old_text"], a["new_text"]
        n = text.count(old)
        if n == 0:
            raise ToolError("old_text not found; read the file and copy the text exactly")
        if n > 1 and not a.get("replace_all"):
            raise ToolError(f"old_text occurs {n} times; include more context or set replace_all")
        after = text.replace(old, new) if a.get("replace_all") else text.replace(old, new, 1)
        p.write_text(after, encoding="utf-8")
        self.changed.add(str(p.relative_to(self.root)))
        self.last_change = file_change(p.relative_to(self.root).as_posix(), text, after)
        return f"edited {a['path']} ({n if a.get('replace_all') else 1} replacement(s))"

    def list_files(self, a: dict) -> str:
        base = self.path(a.get("path") or ".")
        pattern = a.get("pattern") or "*"
        out = []
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for f in sorted(filenames):
                # "/" on every computer: the same brief on Windows as elsewhere (and the learned replays match)
                rel = os.path.relpath(os.path.join(dirpath, f), self.root).replace(os.sep, "/")
                if fnmatch.fnmatch(f, pattern) or fnmatch.fnmatch(rel, pattern):
                    out.append(rel)
                if len(out) >= 500:
                    return "\n".join(out) + "\n... (truncated at 500)"
        return "\n".join(out) or "(no files)"

    def search(self, a: dict) -> str:
        try:
            rx = re.compile(a["pattern"])
        except re.error as e:
            raise ToolError(f"bad regex: {e}")
        glob = a.get("glob") or "*"
        hits = []
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for f in filenames:
                if not fnmatch.fnmatch(f, glob):
                    continue
                fp = Path(dirpath) / f
                try:
                    for i, line in enumerate(fp.read_text(encoding="utf-8").splitlines(), 1):
                        if rx.search(line):
                            hits.append(f"{fp.relative_to(self.root)}:{i}: {line.strip()[:200]}")
                            if len(hits) >= 200:
                                return "\n".join(hits) + "\n... (truncated)"
                except (UnicodeDecodeError, OSError):
                    continue
        return "\n".join(hits) or "(no matches)"

    def run_command(self, a: dict) -> str:
        if not self.allow_shell:
            raise ToolError("shell commands are disabled in this harness config")
        w0 = getattr(self.gate, "waited", 0.0) if self.gate is not None else 0.0
        refused = self.gate.check(str(a["command"])) if self.gate is not None else None
        if self.gate is not None:  # time spent waiting for the owner's yes (Watch: "Waiting for you")
            self._waited_ms = int(max(0.0, getattr(self.gate, "waited", 0.0) - w0) * 1000)
        if refused:  # the owner said no, didn't answer in time, or it was too long to show them
            raise ToolError(refused)
        timeout = min(int(a.get("timeout") or self.command_timeout), self.command_timeout * 5)
        # shown as it prints (.harness/live/<task>-<n>.log) with a Stop for this one command (livecmd.py);
        # the orchestrator sets ``live`` to (project folder, task id), else it is this folder's "run" log
        live_root, live_task = getattr(self, "live", None) or (self.root, "run")
        try:
            from . import perms  # a job told it needs no network gets none (Linux, bwrap)

            res = livecmd.run_streaming(
                perms.boxed(str(a["command"])), self.root, clean_env(),  # never the owner's keys or git login (safeenv.py)
                timeout, livecmd.slot(live_root, live_task), root=live_root,
            )
        except subprocess.TimeoutExpired:
            raise ToolError(f"command timed out after {timeout}s")
        except livecmd.Stopped:
            raise ToolError("the owner stopped this command; don't run it again unless they ask")
        out = f"exit code: {res.returncode}\n--- stdout ---\n{res.stdout}\n--- stderr ---\n{res.stderr}"
        return _truncate(out)

    # -- toolbox builders --------------------------------------------------
    def toolbox(self, names: list[str] | None = None) -> Toolbox:
        all_tools = {
            "read_file": Tool(
                ToolSpec("read_file", "Read a text file from the project (with line numbers).", _obj(
                    {"path": {"type": "string"}, "start_line": {"type": "integer"}, "end_line": {"type": "integer"}},
                    ["path"],
                )),
                self.read_file,
            ),
            "write_file": Tool(
                ToolSpec("write_file", "Create or overwrite a file in the project with the full content.", _obj(
                    {"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"]
                )),
                self.write_file,
            ),
            "edit_file": Tool(
                ToolSpec("edit_file", "Replace exact text in a file. old_text must match exactly (and be unique unless replace_all).", _obj(
                    {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"},
                     "replace_all": {"type": "boolean"}},
                    ["path", "old_text", "new_text"],
                )),
                self.edit_file,
            ),
            "list_files": Tool(
                ToolSpec("list_files", "List project files, optionally under a path and matching a glob pattern.", _obj(
                    {"path": {"type": "string"}, "pattern": {"type": "string"}}, []
                )),
                self.list_files,
            ),
            "search": Tool(
                ToolSpec("search", "Regex search across project files. Returns file:line: text.", _obj(
                    {"pattern": {"type": "string"}, "glob": {"type": "string", "description": "file-name glob, e.g. *.py"}},
                    ["pattern"],
                )),
                self.search,
            ),
            "run_command": Tool(
                ToolSpec("run_command", "Run a shell command in the project directory (e.g. tests, builds). Returns exit code and output.", _obj(
                    {"command": {"type": "string"}, "timeout": {"type": "integer", "description": "seconds"}}, ["command"]
                )),
                self.run_command,
            ),
        }
        if not self.allow_shell:
            all_tools.pop("run_command")
        box = Toolbox(source=self)
        for name, tool in all_tools.items():
            if names is None or name in names:
                box.add(tool)
        return box

    def tree(self, limit: int = 200) -> str:
        listing = self.list_files({}).splitlines()
        if len(listing) > limit:
            listing = listing[:limit] + [f"... ({len(listing) - limit} more)"]
        return "\n".join(listing)


# Big files aren't read whole: every later step re-sends what was read, so a 4,000-line file read
# once costs on every step after it. The model gets the outline and the start, then reads parts.
WHOLE_FILE_LINES = 400
MAX_RANGE_LINES = 600
HEAD_LINES = 120
_OUTLINE = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:def |class |function\b|fun |interface |enum |struct |impl |fn "
    r"|(?:public|private|protected|internal|static|override|suspend)\s+[\w<>, ]*\(?|const \w+\s*=\s*(?:async\s*)?(?:function|\(|\w+\s*=>)"
    r"|#{1,4} |@media|@font-face|:root|\[[\w.-]+\]\s*$)")


def _outline_and_head(rel: str, lines: list[str]) -> str:
    """For a big file: its outline (definitions and headings with line numbers) and its first lines."""
    marks = [(i, line.strip()[:120]) for i, line in enumerate(lines, 1) if _OUTLINE.match(line)]
    if len(marks) > 150:  # keep the outline readable: every n-th mark plus the last
        step = len(marks) // 150 + 1
        marks = marks[::step] + [marks[-1]]
    outline = "\n".join(f"{i}\t{t}" for i, t in marks) or "(no definitions found: use search to find what you need)"
    head = "\n".join(f"{i}\t{line}" for i, line in enumerate(lines[:HEAD_LINES], 1))
    return (f"{rel} has {len(lines)} lines, too many to read whole (each later step would re-send it). "
            f"Here is its outline and its first {HEAD_LINES} lines. Read the parts you need with start_line and "
            f"end_line (up to {MAX_RANGE_LINES} lines at a time), or find things with search.\n\n"
            f"# Outline (line\tdefinition)\n{outline}\n\n# Lines 1-{HEAD_LINES}\n{head}")


READ_ONLY = ["read_file", "list_files", "search"]
REVIEW_TOOLS = READ_ONLY + ["run_command"]
