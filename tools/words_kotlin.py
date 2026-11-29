"""The phone's words (``mobile/app/src/main/java``): which sentences the owner reads, and which still reach the
screen without passing ``Words.t`` – the Kotlin half of words_extract.py and words_sweep.py.

    python tools/words_kotlin.py             # the counts: sentences through Words, places still in English
    python tools/words_kotlin.py --sweep     # turn the places it can into Words.t(…), in place
    python tools/words_kotlin.py --sweep --dry-run
    python tools/words_kotlin.py --list      # every place still in English, file:line

A sentence goes through the table when it is the first value of ``Words.t(…)`` (or the ``other`` form of
``Words.plural(n, one, other)``); words_extract.py puts those in ``ui/static/lang/en-GB.json`` with the desktop's,
so one paid top-up fills both apps. A label table's sentence (``"coder" to "Writes the code"``) counts too: its
reader shows it with ``Words.t(label)``.

"Still in English" (the ratchet in tests/test_words_kotlin.py): a string the owner reads straight on the screen –
the text of ``Text(…)``, ``contentDescription``, ``onClickLabel``, ``stateDescription`` and ``placeholder``, a
toast's text – that doesn't pass ``Words.t``. The sweep wraps a plain string (``Text("Open")`` becomes
``Text(Words.t("Open"))``; all capitals become ``Words.t("Your team").uppercase()``) and a string with values
(``"$n of $total"`` becomes ``Words.t("{n} of {total}", "n" to n, "total" to total)``); one joined with ``+``, or
whose values hold strings of their own, is left for a person.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KT = ROOT / "mobile" / "app" / "src" / "main" / "java" / "com" / "meztking" / "roundtable"
SKIP_FILES = {"Words.kt", "Brand.kt"}
KEEP = ("Darkness Harness", "Darkness", "Roundtable Hold")
# callee: the argument the owner reads (Compose's Text and the app's own composables that show their first words)
SCREEN_CALLS = {c: 0 for c in ("Text", "TopRow", "TopBar", "TipIcon", "TipButton", "Tip", "Shot", "SectionTitle",
                               "OptionButton", "Loading", "Line", "Hint", "GreyedOption", "FullScreen", "Folded",
                               "Fold", "Flag", "ErrorLine", "Chip", "NoteReader")}
SCREEN_NAMES = {"contentDescription", "onClickLabel", "stateDescription", "placeholder", "tip"}
ACRONYMS = {"PC": "PC", "PCS": "PCs", "AI": "AI", "API": "API", "URL": "URL", "USB": "USB", "QR": "QR", "ID": "ID",
            "TLS": "TLS", "APK": "APK", "GITHUB": "GitHub", "OK": "OK"}
IMPORT = "import com.meztking.roundtable.data.Words"
LABEL_CALLS = {"ShellPlace"}  # data classes whose first value is a label shown with Words.t(label)
READ_PROPS = {"label", "words", "hint", "tip"}  # Text(x.words): a label or a sentence the PC wrote, shown through Words


@dataclass
class Tok:
    kind: str  # str, ident, punct, num, char
    start: int
    end: int
    value: str = ""
    parts: list = field(default_factory=list)  # str: [(literal source, expression source or None)]
    raw: bool = False

    @property
    def has_values(self) -> bool:
        return any(e is not None for _, e in self.parts)


def _string(text: str, i: int) -> tuple[int, list, bool]:
    """From the opening quote: (index after the closing one, parts, raw)."""
    raw = text.startswith('"""', i)
    j, n, lit, parts = i + (3 if raw else 1), len(text), [], []
    while j < n:
        c = text[j]
        if not raw and c == "\\":
            lit.append(text[j:j + 2])
            j += 2
            continue
        if raw and text.startswith('"""', j):
            while text.startswith('""""', j):  # quotes just before the end belong to the string
                lit.append('"')
                j += 1
            parts.append(("".join(lit), None))
            return j + 3, parts, raw
        if not raw and c == '"':
            parts.append(("".join(lit), None))
            return j + 1, parts, raw
        if not raw and c == "\n":
            break
        if c == "$" and j + 1 < n and text[j + 1] == "{":
            end = _expr_end(text, j + 2)
            parts.append(("".join(lit), text[j + 2:end]))
            lit = []
            j = end + 1
            continue
        if c == "$" and j + 1 < n and (text[j + 1].isalpha() or text[j + 1] == "_"):
            k = j + 1
            while k < n and (text[k].isalnum() or text[k] == "_"):
                k += 1
            parts.append(("".join(lit), text[j + 1:k]))
            lit = []
            j = k
            continue
        lit.append(c)
        j += 1
    parts.append(("".join(lit), None))
    return j, parts, raw


def _expr_end(text: str, i: int) -> int:
    depth = 0
    for t in tokens(text, i, stop_at_close=True):
        if t.kind == "punct" and t.value == "{":
            depth += 1
        elif t.kind == "punct" and t.value == "}":
            if depth == 0:
                return t.start
            depth -= 1
    return len(text)


def tokens(text: str, i: int = 0, stop_at_close: bool = False) -> list[Tok]:
    out: list[Tok] = []
    n, depth = len(text), 0
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
            continue
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if text.startswith("/*", i):
            level, j = 1, i + 2
            while j < n and level:
                if text.startswith("/*", j):
                    level, j = level + 1, j + 2
                elif text.startswith("*/", j):
                    level, j = level - 1, j + 2
                else:
                    j += 1
            i = j
            continue
        if c == '"':
            j, parts, raw = _string(text, i)
            out.append(Tok("str", i, j, parts=parts, raw=raw))
            i = j
            continue
        if c == "'":
            j = i + 1
            while j < n and text[j] != "'":
                j += 2 if text[j] == "\\" else 1
            out.append(Tok("char", i, j + 1))
            i = j + 1
            continue
        if c == "`":
            j = text.find("`", i + 1)
            j = n if j < 0 else j + 1
            out.append(Tok("ident", i, j, text[i + 1:j - 1]))
            i = j
            continue
        if c.isalpha() or c == "_":
            j = i
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            out.append(Tok("ident", i, j, text[i:j]))
            i = j
            continue
        if c.isdigit():
            j = i
            while j < n and (text[j].isalnum() or text[j] in "._"):
                j += 1
            out.append(Tok("num", i, j, text[i:j]))
            i = j
            continue
        for p in ("?.", "?:", "!!", "==", "!=", "->", "&&", "||", "+=", "::", ".."):
            if text.startswith(p, i):
                out.append(Tok("punct", i, i + len(p), p))
                i += len(p)
                break
        else:
            if stop_at_close and c == "{":
                depth += 1
            if stop_at_close and c == "}":
                if depth == 0:
                    out.append(Tok("punct", i, i + 1, c))
                    return out
                depth -= 1
            out.append(Tok("punct", i, i + 1, c))
            i += 1
    return out


_ESC = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "$": "$", '"': '"', "'": "'", "\\": "\\"}


def cook(lit: str, raw: bool = False) -> str:
    if raw:
        return lit
    return re.sub(r"\\(u[0-9a-fA-F]{4}|.)", lambda m: chr(int(m.group(1)[1:], 16)) if m.group(1)[0] == "u" and
                  len(m.group(1)) == 5 else _ESC.get(m.group(1), m.group(1)), lit)


def has_letters(s: str) -> bool:
    if not re.search(r"[A-Za-z]{2}", s):
        return False
    return not re.fullmatch(r"\S+://\S+", s.strip())


def looks_like_words(s: str, single: bool = False) -> bool:
    """A label a person reads: starts with a capital, has a space (or, [single], is one word) and lower-case
    letters, no code signs."""
    s = s.strip()
    if len(s) < 3 or (" " not in s and not single) or not re.match(r"[A-Z]", s) or not re.search(r"[a-z]", s):
        return False
    return not re.search(r"[\\<>{}=_#@|`]|\$\{|://", s)


def _code_like(s: str) -> bool:
    """An example of what to type (``sk-…``, ``localhost:5173``, ``owner/repo``): not a sentence to translate."""
    s = s.strip()
    return " " not in s and bool(re.search(r"[0-9/_@]|:\S|^[a-z]+-", s))


@dataclass
class Site:
    tok: Tok
    why: str  # key (Words.t), label, screen
    joined: bool = False
    line: int = 0
    more: list = field(default_factory=list)  # a key's further halves, joined with +


def _assigned_to_screen(toks: list[Tok], k: int) -> bool:
    """Whether the string at [k] is part of the value of ``contentDescription = …`` (or another screen name)."""
    depth, j = 0, k - 1
    while j >= 0:
        t = toks[j]
        if t.kind == "punct" and t.value in (")", "]", "}"):
            depth += 1
        elif t.kind == "punct" and t.value in ("(", "[", "{"):
            if depth == 0:
                return False
            depth -= 1
        elif depth == 0 and t.kind == "punct" and t.value in (",", ";"):
            return False
        elif depth == 0 and t.kind == "punct" and t.value == "=":
            return j > 0 and toks[j - 1].kind == "ident" and toks[j - 1].value in SCREEN_NAMES
        elif depth == 0 and t.kind == "ident" and t.value in ("val", "var", "return"):
            return False
        j -= 1
    return False


def sites(text: str) -> list[Site]:
    toks = tokens(text)
    stack: list[dict] = []
    out: list[Site] = []

    def line(t: Tok) -> int:
        return text.count("\n", 0, t.start) + 1

    def joined(k: int) -> bool:
        a = toks[k - 1] if k else None
        b = toks[k + 1] if k + 1 < len(toks) else None
        return any(x is not None and x.kind == "punct" and x.value == "+" for x in (a, b))

    for k, tok in enumerate(toks):
        prev = toks[k - 1] if k else None
        if tok.kind == "punct":
            v = tok.value
            if v == "(":
                callee = None
                if prev is not None and prev.kind == "ident":
                    before = toks[k - 2] if k >= 2 else None
                    callee = prev.value
                    if before is not None and before.kind == "punct" and before.value in (".", "?."):
                        owner = toks[k - 3] if k >= 3 else None
                        callee = f"{owner.value}.{prev.value}" if owner is not None and owner.kind == "ident" else \
                            f".{prev.value}"
                stack.append({"t": "call", "callee": callee, "arg": 0, "named": None})
            elif v in ("[", "{"):
                stack.append({"t": "block"})
            elif v in (")", "]", "}"):
                if stack:
                    stack.pop()
            elif v == "," and stack and stack[-1]["t"] == "call":
                stack[-1]["arg"] += 1
                stack[-1]["named"] = None
            elif v == "=" and stack and stack[-1]["t"] == "call" and prev is not None and prev.kind == "ident":
                before = toks[k - 2] if k >= 2 else None
                if before is not None and before.kind == "punct" and before.value in ("(", ","):
                    stack[-1]["named"] = prev.value
            continue
        if tok.kind != "str":
            continue
        p2 = toks[k - 2] if k >= 2 else None
        if prev is not None and prev.kind == "punct" and prev.value == "+" and p2 is not None and p2.kind == "str" \
                and out and out[-1].why == "key" and (out[-1].tok is p2 or p2 in out[-1].more):
            out[-1].more.append(tok)  # Words.t("first half " + "second half")
            continue
        frame = stack[-1] if stack else None
        why = None
        if frame is not None and frame["t"] == "call":
            c, a = frame["callee"], frame["arg"]
            if c in ("Words.t",) and a == 0 and frame["named"] is None:
                why = "key"
            elif c == "Words.plural" and a == 2:
                why = "key"
            elif c == "Words.plural" and a == 1:
                why = "one"
            elif c in SCREEN_CALLS and ((a == SCREEN_CALLS[c] and frame["named"] is None) or frame["named"] == "text"):
                why = "screen"
            elif frame["named"] in SCREEN_NAMES:
                why = "screen"
            elif c in ("Toast.makeText", ".makeText") and a == 1:
                why = "screen"
        if why is None and frame is not None and frame["t"] == "call" and frame["callee"] and \
                re.fullmatch(r"[A-Z][A-Z0-9_]+", frame["callee"]) and not tok.has_values and \
                looks_like_words(cook(tok.parts[0][0], tok.raw), single=True):
            why = "label"  # an enum's words: QUEUE("queue", "Next task", "The planner reads it.")
        if why is None and frame is not None and frame["t"] == "call" and frame["callee"] in LABEL_CALLS and \
                frame["arg"] == 0 and not tok.has_values and looks_like_words(cook(tok.parts[0][0], tok.raw), single=True):
            why = "label"
        nxt = toks[k + 1] if k + 1 < len(toks) else None
        if why is None and prev is not None and prev.kind == "punct" and prev.value == "->" and not tok.has_values and \
                not (nxt is not None and nxt.kind == "punct" and nxt.value in ("+", ".")) and \
                looks_like_words(cook(tok.parts[0][0], tok.raw), single=True):
            why = "label"  # a when's words: FAILED -> "Something stopped"
        if why is None and _assigned_to_screen(toks, k):
            why = "screen"  # semantics { contentDescription = if (on) "…" else "…" }
        if why is None:
            # a label table: "coder" to "Writes the code" (its key an id, its value words)
            key = toks[k - 2] if k >= 2 else None
            if prev is not None and prev.kind == "ident" and prev.value == "to" and not tok.has_values and \
                    key is not None and key.kind == "str" and not key.has_values and \
                    re.fullmatch(r"[a-z][a-z0-9_]*", key.parts[0][0]) and \
                    looks_like_words(cook(tok.parts[0][0], tok.raw), single=True):
                why = "label"
        if why is None:
            continue
        out.append(Site(tok, why, joined(k) and why == "screen", line(tok)))
    return out


def sentences_of(text: str) -> tuple[set[str], list[Site]]:
    """(the sentences through Words, the places the owner reads still in English)."""
    found: set[str] = set()
    left: list[Site] = []
    for s in sites(text):
        lit = "".join(p for p, _ in s.tok.parts)
        if s.why == "key" and s.more:
            if s.tok.has_values or any(m.has_values for m in s.more):
                continue
            lit = lit + "".join(p for m in s.more for p, _ in m.parts)
        if s.why == "one":
            continue
        if s.why in ("key", "label"):
            if not s.tok.has_values:
                v = cook(lit, s.tok.raw).strip()
                if has_letters(v) and v not in KEEP:
                    found.add(v)
            continue
        visible = cook(lit, s.tok.raw)
        if not has_letters(visible) or visible.strip() in KEEP or _code_like(visible):
            continue
        left.append(s)
    return found, left


def files(root: Path = KT) -> list[Path]:
    return [p for p in sorted(root.rglob("*.kt")) if p.name not in SKIP_FILES]


def extract(root: Path = KT) -> tuple[list[str], dict[str, list[Site]]]:
    """(every sentence through Words, sorted; {file: places still in English})."""
    found: set[str] = set()
    left: dict[str, list[Site]] = {}
    for p in files(root):
        f, l = sentences_of(p.read_text(encoding="utf-8"))
        found |= f
        if l:
            left[str(p.relative_to(root))] = l
    return sorted(found), left


def through(root: Path = KT, why: tuple[str, ...] = ("key",)) -> int:
    """How many places pass a sentence through Words (Words.t and Words.plural; ``why=("label",)``: label tables)."""
    n = 0
    for p in files(root):
        n += sum(1 for s in sites(p.read_text(encoding="utf-8")) if s.why in why)
    return n


def not_through(left: dict[str, list[Site]]) -> int:
    return sum(len(v) for v in left.values())


# -- the sweep ---------------------------------------------------------------------------------------------------
_PATH = re.compile(r"\s*([A-Za-z_]\w*(?:\s*(?:\?\.|\.|!!\.)\s*[A-Za-z_]\w*)*)\s*")


def _hole(expr: str, used: dict[str, str]) -> str:
    m = _PATH.fullmatch(expr)
    base = re.split(r"\?\.|!!\.|\.", m.group(1))[-1].strip() if m else ""
    if base in ("size", "length", "count") and m:  # items.size → items
        bits = re.split(r"\?\.|!!\.|\.", m.group(1))
        base = "n" if len(bits) < 2 else bits[-2].strip()
    if base == "NAME":  # Brand.NAME: the app's own name
        base = "app"
    if not base or base in ("it", "this"):
        base = "v"
    name, i = base, 2
    while name in used and used[name] != expr.strip():
        name, i = f"{base}{i}", i + 1
    used[name] = expr.strip()
    return name


def _caps_key(s: str) -> str | None:
    """"YOUR TEAM" → "Your team" (None when it isn't all capitals)."""
    letters = [c for c in s if c.isalpha()]
    if len(letters) < 2 or any(c.islower() for c in letters) or " " not in s.strip() and len(letters) < 4:
        return None
    words = []
    for w in s.split(" "):
        core = re.sub(r"[^A-Z]", "", w)
        if core in ACRONYMS:
            words.append(w.replace(core, ACRONYMS[core]))
        else:
            words.append(w.lower())
    out = " ".join(words)
    return out[:1].upper() + out[1:]


def rewrite(tok: Tok, text: str) -> str | None:
    """The Words.t(…) that replaces the string [tok], or None to leave it for a person."""
    if tok.raw:
        return None
    if not tok.has_values:
        lit = tok.parts[0][0]
        key = _caps_key(cook(lit))
        if key is not None:
            return f'Words.t("{_escape(key)}").uppercase()'
        return f'Words.t("{lit}")'
    used: dict[str, str] = {}
    key, args = [], []
    for lit, expr in tok.parts:
        if "{" in lit or "}" in lit:
            return None
        key.append(lit)
        if expr is None:
            continue
        if '"' in expr or "'" in expr or "\n" in expr:
            return None
        name = _hole(expr, used)
        if f'"{name}" to' not in " ".join(args):
            args.append(f'"{name}" to {expr.strip()}' if _PATH.fullmatch(expr) else f'"{name}" to ({expr.strip()})')
        key.append("{" + name + "}")
    return 'Words.t("' + "".join(key) + '", ' + ", ".join(args) + ")"


def _escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$")


def _add_import(text: str, path: Path) -> str:
    if IMPORT in text or re.search(r"^package com\.meztking\.roundtable\.data\s*$", text, re.M):
        return text
    m = list(re.finditer(r"^import .*$", text, re.M))
    if m:
        at = m[-1].end()
        return text[:at] + "\n" + IMPORT + text[at:]
    pkg = re.search(r"^package .*$", text, re.M)
    at = pkg.end() if pkg else 0
    return text[:at] + "\n\n" + IMPORT + text[at:]


def sweep_text(text: str, path: Path = Path("x.kt")) -> tuple[str, int]:
    """(the new text, how many places were turned)."""
    _, left = sentences_of(text)
    edits = []
    for s in left:
        if s.joined:
            continue
        new = rewrite(s.tok, text)
        if new is not None:
            edits.append((s.tok.start, s.tok.end, new))
    if not edits:
        return text, 0
    for a, b, new in sorted(edits, reverse=True):
        text = text[:a] + new + text[b:]
    return _add_import(text, path), len(edits)


def sweep_reads(text: str) -> tuple[str, int]:
    """``Text(x.label)`` (a property in READ_PROPS, alone as the first value) → ``Text(Words.t(x.label))``: a label
    from a table, or a fixed sentence the PC sent, shows in the owner's language; anything else stays as it is."""
    toks = tokens(text)
    edits = []
    for k, t in enumerate(toks):
        if t.kind != "ident" or t.value not in SCREEN_CALLS or k + 2 >= len(toks) or toks[k + 1].value != "(":
            continue
        if k > 0 and toks[k - 1].kind == "punct" and toks[k - 1].value in (".", "?."):
            continue
        j = k + 2
        path = []
        while j < len(toks) and toks[j].kind == "ident" and (not path or toks[j - 1].value in (".", "?.")):
            path.append(toks[j])
            if j + 1 < len(toks) and toks[j + 1].kind == "punct" and toks[j + 1].value in (".", "?."):
                j += 2
                continue
            j += 1
            break
        if len(path) < 2 or path[-1].value not in READ_PROPS or j >= len(toks) or toks[j].value not in (",", ")"):
            continue
        a, b = path[0].start, path[-1].end
        edits.append((a, b, "Words.t(" + text[a:b] + ")"))
    for a, b, new in sorted(edits, reverse=True):
        text = text[:a] + new + text[b:]
    return text, len(edits)


def reads(root: Path = KT) -> int:
    """How many places show a label or a PC's sentence through ``Words.t(x.words)``."""
    pat = re.compile(r"Words\.t\([\w.?]+\.(?:" + "|".join(sorted(READ_PROPS)) + r")\)")
    return sum(len(pat.findall(p.read_text(encoding="utf-8"))) for p in files(root))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--sweep" in argv:
        total = 0
        for p in files():
            old = p.read_text(encoding="utf-8")
            new, n = sweep_text(old, p)
            new, m = sweep_reads(new)
            if m:
                new = _add_import(new, p)
            n += m
            if n:
                total += n
                print(f"{p.relative_to(KT)}: {n}")
                if "--dry-run" not in argv:
                    p.write_text(new, encoding="utf-8")
        print(f"{total} places turned into Words.t(…)")
    sentences, left = extract()
    if "--list" in argv:
        for f, ss in left.items():
            for s in ss:
                print(f"{f}:{s.line}: {''.join(p for p, _ in s.tok.parts)[:90]!r}{' (joined)' if s.joined else ''}")
    print(f"{len(sentences)} phone sentences in the table; Words.t at {through()} places, label tables at "
          f"{through(why=('label',))}, labels and the PC's words shown through Words at {reads()}; "
          f"{not_through(left)} places on screen still in English")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
