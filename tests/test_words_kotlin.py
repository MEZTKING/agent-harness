"""The phone's words (tools/words_kotlin.py): which sentences go through Words.t, the ratchet on what still reaches
the screen in English, the sweep that turns it, and the language in the shared settings. Made-up modules only,
except the ratchet and the English table, which read the real phone and the real table."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
K = importlib.import_module("words_kotlin")
X = importlib.import_module("words_extract")

# Places on the phone's screens whose words don't pass Words.t yet. The phone's sweep (1.7.5) brought it from 511
# to 0; it may only stay there. A new Text("…") must be Text(Words.t("…")).
NOT_THROUGH_LIMIT = 0
# Places that pass a sentence through Words.t: only rises (1.7.5: 822).
THROUGH_FLOOR = 820

MODULE = '''package com.example.ui

import androidx.compose.material3.Text

/** "Not this" in a comment, and Text("nor this") in a comment. */
private val STATES = mapOf("running" to "Being built", "done" to "Done", "Authorization" to "Bearer")

enum class Pace(val words: String) { SLOW("Take it slowly"), FAST("Quick") }

@Composable
fun Card(n: Int, name: String, open: Boolean) {
    Text("Your projects", color = Hall.text)
    Text("ABOUT THIS PHONE", style = Label)
    Text("Hello $name, ${items.size} waiting", maxLines = 1)
    Text(if (open) "Less" else "More")
    Text("Cost: " + money(n))
    Text(Words.t("Already through"))
    Text(Words.t("First half " + "second half."))
    Text(Words.plural(n, "{n} file", "{n} files"))
    Icon(Icons.X, contentDescription = "Close the card")
    Box(Modifier.semantics { contentDescription = if (open) "Opened" else "Closed" })
    TextField(value, onChange, placeholder = { Text("sk-…") })
    Text("·")
    Text("${a} (${b})")
    Text(card.words)
    val title = when (kind) {
        "x" -> "Something stopped"
        else -> kind
    }
}
'''


def test_the_extractor_finds_the_phone_s_sentences_and_what_is_left():
    found, left = K.sentences_of(MODULE)
    assert {"Already through", "First half second half.", "{n} files", "Being built", "Done", "Take it slowly",
            "Quick", "Something stopped"} <= found
    assert not {"{n} file", "Bearer", "Not this", "nor this", "First half "} & found
    shown = sorted(("".join(p for p, _ in s.tok.parts), s.joined) for s in left)
    assert shown == sorted([("Your projects", False), ("ABOUT THIS PHONE", False), ("Hello ,  waiting", False),
                            ("Less", False), ("More", False), ("Cost: ", True), ("Close the card", False),
                            ("Opened", False), ("Closed", False)])


def test_the_sweep_turns_strings_into_words_t_byte_for_byte():
    new, n = K.sweep_text(MODULE)
    assert n == 8  # all but the joined one
    assert 'Text(Words.t("Your projects"), color = Hall.text)' in new
    assert 'Text(Words.t("About this phone").uppercase(), style = Label)' in new
    assert 'Text(Words.t("Hello {name}, {items} waiting", "name" to name, "items" to items.size), maxLines = 1)' in new
    assert 'Text(if (open) Words.t("Less") else Words.t("More"))' in new
    assert 'Text("Cost: " + money(n))' in new  # joined with +: left for a person
    assert 'contentDescription = Words.t("Close the card")' in new
    assert 'contentDescription = if (open) Words.t("Opened") else Words.t("Closed")' in new
    assert 'Text("sk-…")' in new and 'Text("·")' in new
    assert "import com.meztking.roundtable.data.Words" in new
    again, m = K.sweep_text(new)
    assert m == 0 and again == new  # a second sweep changes nothing
    shown, r = K.sweep_reads(new)
    assert r == 1 and "Text(Words.t(card.words))" in shown


def test_caps_keys_keep_acronyms():
    assert K._caps_key("YOUR PC AND THE AI") == "Your PC and the AI"
    assert K._caps_key("Hello") is None and K._caps_key("OK") is None


def test_the_ratchet_on_the_phone_never_rises():
    sentences, left = K.extract()
    n = K.not_through(left)
    places = [f"{f}:{s.line}" for f, ss in left.items() for s in ss]
    assert n <= NOT_THROUGH_LIMIT, (f"{n} places on the phone's screens skip Words.t (was {NOT_THROUGH_LIMIT}): "
                                    f"{places[:10]}. Use Text(Words.t(\"…\")) or run python tools/words_kotlin.py "
                                    "--sweep")
    assert K.through() >= THROUGH_FLOOR
    assert len(sentences) > 500


def test_the_phone_s_sentences_are_in_the_english_table():
    phone, _ = K.extract()
    table = json.loads(X.TABLE.read_text(encoding="utf-8"))
    missing = [s for s in phone if s not in table]
    assert not missing, f"{len(missing)} phone sentences aren't in en-GB.json: run python tools/words_extract.py"
    desktop_only, _ = X.extract(phone=False)
    assert set(phone) - set(desktop_only)  # the phone brings sentences of its own


def test_the_language_rides_in_the_shared_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("ROUNDTABLE_HOME", str(tmp_path / "app"))
    from roundtable import sync, words

    assert sync._clean({"language": "ja"}) == {"language": "ja"}
    assert sync._clean({"language": "xx-made-up"}) == {}
    assert sync.for_apps({"language": "ar"}, [])["language"] == "ar"
    assert sync.for_apps({}, [])["language"] == ""
    words.save_settings(lang="fr")
    assert sync.local_snapshot(None, tmp_path / "home")["language"] == "fr"
    done = sync.apply_shared({"language": "ko", "changed_by_name": "the other PC"}, None, tmp_path / "home")
    assert "language" in done and words.load_settings()["lang"] == "ko"
    assert "language" not in sync.apply_shared({"language": "ko"}, None, tmp_path / "home")
