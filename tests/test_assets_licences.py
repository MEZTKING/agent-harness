"""The licence table: unknown means ask, NC and ND are refused, copyleft code is a question, store files stay private."""

import pytest

from roundtable.assets import licences
from roundtable.assets.licences import find, judge


@pytest.mark.parametrize("raw,want", [
    ("CC0", "cc0"), ("cc0-1.0", "cc0"), ("Creative Commons Zero", "cc0"), ("public domain", "cc0"),
    ("CC-BY-4.0", "cc-by-4.0"), ("CC BY 3.0", "cc-by-3.0"), ("Attribution 4.0 International", "cc-by-4.0"),
    ("CC BY-SA 4.0", "cc-by-sa-4.0"), ("CC-BY-NC-4.0", "cc-by-nc"), ("Attribution-NonCommercial 3.0", "cc-by-nc"),
    ("CC BY-NC-SA 4.0", "cc-by-nc-sa"), ("CC BY-ND 4.0", "cc-by-nd"), ("CC BY-NC-ND", "cc-by-nc-nd"),
    ("MIT", "mit"), ("MIT License", "mit"), ("GPLv3", "gpl"), ("GPL-3.0-only", "gpl"), ("LGPL-2.1", "lgpl"),
    ("AGPLv3", "agpl"), ("MPL-2.0", "mpl-2.0"), ("Apache 2.0", "apache-2.0"), ("OFL", "ofl-1.1"),
    ("SIL Open Font License", "ofl-1.1"), ("Unlicense", "unlicense"), ("OGA-BY 3.0", "oga-by-3.0"),
    ("Custom", "unknown"), ("", "unknown"), (None, "unknown"), ("Proprietary", "unknown"),
    ("Royalty Free", "royalty-free"),
])
def test_find_reads_every_spelling(raw, want):
    assert find(raw).id == want


def test_unknown_is_ask_never_fine():
    assert judge("Custom") == ("ask", "The licence isn't clear, so I'll check with you first")
    assert judge("something new 2.0")[0] == "ask"


@pytest.mark.parametrize("lic", ["cc-by-nc", "cc-by-nd", "cc-by-nc-sa", "cc-by-nc-nd", "CC BY-NC 4.0"])
def test_nc_and_nd_are_refused_even_for_a_game_given_away(lic):
    assert judge(lic, for_sale=False)[0] == "refuse"


def test_copyleft_code_is_a_question_and_permissive_is_fine():
    assert judge("gpl", code=True)[0] == "ask"
    assert judge("gpl")[0] == "ask"  # a GPL asset of any kind is never added on its own
    assert judge("lgpl", code=True)[0] == "ask"
    assert judge("lgpl")[0] == "ok"
    assert judge("mit", code=True) == ("ok", "Free to use; keep its licence file with it")
    assert judge("cc0") == ("ok", "Free to use, no credit needed")


def test_store_licences_never_go_in_a_public_repository():
    assert judge("fab-standard", public_repo=True)[0] == "ask"
    assert judge("fab-standard", public_repo=None)[0] == "ask"  # not known = treated as public
    assert judge("fab-standard", public_repo=False)[0] == "ok"
    for lic in ("fab-standard", "royalty-free", "mixamo"):
        e = find(lic)
        assert not e.public_repo and not e.model_input and e.packed_only


def test_every_entry_has_plain_words_and_a_known_shape():
    for lic in licences.TABLE.values():
        assert lic.plain and not lic.plain.endswith(".") and "license" not in lic.plain.lower()
        assert lic.refused == (lic.commercial is False or lic.id in ("cc-by-nd", "cc-by-nc-nd"))
    for alias, target in licences.ALIASES.items():
        assert target in licences.TABLE, alias


def test_credit_needed_where_the_licence_says():
    assert find("cc-by-4.0").credit and find("oga-by-3.0").credit and not find("cc0").credit
    line = licences.credit_line("cc-by-4.0", "Oak Tree", "Ann Example", "https://x.test/oak", "Made-up Site")
    assert line == "“Oak Tree” by Ann Example (CC BY 4.0), from Made-up Site – https://x.test/oak"
    assert find("ofl-1.1").licence_file and find("mit").licence_file and not find("cc0").licence_file
