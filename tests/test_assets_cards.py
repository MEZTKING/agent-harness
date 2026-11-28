"""The link-only sources (Mixamo, itch.io, OpenGameArt, BlenderKit, Quaternius; Poly Pizza and Unity off): found by
the harness's web search, never by reading the sites themselves, and never fetched by an agent."""

import pytest

from roundtable.assets import finder, licences
from roundtable.assets.model import Candidate, Need, SourceError
from roundtable.assets.sources import all_sources, cards

from .test_assets_core import StandIn

ROWS = {s.id: s for s in cards.SOURCES}


class Web:
    def __init__(self, hits):
        self.hits, self.queries = hits, []

    def __call__(self, query, n, opener):
        self.queries.append(query)
        return list(self.hits)


def test_every_row_records_its_terms_and_the_unread_ones_stay_off():
    assert set(ROWS) == {"mixamo", "itch", "opengameart", "blenderkit", "quaternius", "polypizza", "unity"}
    for s in cards.SOURCES:
        assert s.terms_url.startswith("https://") and s.access in ("owner_taps", "on_pc")
    for sid in ("mixamo", "itch", "opengameart", "blenderkit", "quaternius"):
        assert ROWS[sid].terms_checked == "28 November 2026" and ROWS[sid].ready({})
    assert ROWS["polypizza"].terms_checked == "" and not ROWS["polypizza"].ready({})
    assert not ROWS["unity"].ready({"sources": {"unity": True}})          # not built
    assert ROWS["unity"].search(Need("forest"), 3, StandIn({})) == []
    assert not ROWS["itch"].ready({"sources": {"itch": False}})
    assert ROWS["blenderkit"].access == "on_pc" and ROWS["blenderkit"].licence_hint == "royalty-free"
    assert ROWS["mixamo"].licence_hint == "mixamo"
    assert {s.id for s in cards.SOURCES} <= {s.id for s in all_sources()}


def test_opengameart_from_web_search_only_its_content_pages():
    web = Web([
        {"title": "Dungeon Tileset | OpenGameArt.org", "url": "https://opengameart.org/content/dungeon-tileset",
         "snippet": "16x16 pixel tiles"},
        {"title": "Search", "url": "https://opengameart.org/art-search?keys=dungeon", "snippet": ""},
        {"title": "Elsewhere", "url": "https://example.test/content/dungeon", "snippet": ""},
    ])
    s = ROWS["opengameart"]
    s.web = web
    try:
        got = s.search(Need("pixel dungeon", what="sprites"), 5, StandIn({}))
    finally:
        s.web = None
    assert web.queries == ["site:opengameart.org pixel dungeon"]
    assert [(c.id, c.title, c.licence, c.what) for c in got] == [("dungeon-tileset", "Dungeon Tileset", "unknown",
                                                                  "sprites")]
    assert got[0].extra["price_unknown"] is False                # every OpenGameArt asset is free
    card = finder.card(got[0], Need("pixel dungeon"))
    assert card["verdict"] == "ask" and [b["id"] for b in card["buttons"]] == ["open", "have_it", "not_this"]


def test_itch_packs_live_on_the_authors_own_subdomain():
    s = ROWS["itch"]
    s.web = Web([
        {"title": "Tiny Forest Pack by Ann Example - itch.io", "url": "https://annexample.itch.io/tiny-forest",
         "snippet": "A paid pack"},
        {"title": "Game assets - itch.io", "url": "https://itch.io/game-assets/free", "snippet": ""},
        {"title": "x", "url": "https://www.itch.io/forest", "snippet": ""},
    ])
    try:
        got = s.search(Need("forest"), 5, StandIn({}))
    finally:
        s.web = None
    assert [c.id for c in got] == ["annexample-tiny-forest"] and got[0].title == "Tiny Forest Pack by Ann Example"
    assert got[0].extra["price_unknown"] is True


def test_no_link_source_ever_reads_its_own_site():
    for sid in ("itch", "opengameart", "blenderkit", "quaternius"):
        s = ROWS[sid]
        site = s.home

        def sneaky(query, n, opener, site=site):
            opener("GET", site + "/anything", {}, None)
            return []

        s.web = sneaky
        try:
            with pytest.raises(SourceError, match="never reads"):
                s.search(Need("forest trees"), 3, StandIn({}))
        finally:
            s.web = None
    guard = cards.guarded(StandIn({"https://html.duckduckgo.com": b""}), ("blenderkit.com", "blendkit.com"), "BlenderKit")
    with pytest.raises(SourceError):
        guard("GET", "https://www.blendkit.com/asset", {}, None)
    assert guard("GET", "https://html.duckduckgo.com/html/?q=x", {}, None) == (200, b"")


def test_mixamo_makes_no_request_and_opens_its_own_search():
    s = ROWS["mixamo"]
    op = StandIn({})
    assert s.search(Need("a tree"), 3, op) == []
    got = s.search(Need("zombie walk", what="animation"), 3, op)
    assert op.calls == [] and len(got) == 1
    c = got[0]
    assert c.url.startswith("https://www.mixamo.com/#/") and "zombie" in c.url and c.licence == "mixamo"
    lic = licences.find("mixamo")
    assert not lic.model_input and not lic.public_repo        # Adobe's AI/ML restriction and no sharing
    with pytest.raises(SourceError, match="Already have it"):
        s.fetch(c, ".", op)


def test_link_sources_are_never_fetched_by_an_agent(tmp_path):
    for s in cards.SOURCES:
        c = Candidate(s.id, "x", "x", s.home, access=s.access)
        with pytest.raises(SourceError):
            finder.use(tmp_path, c, Need("x"), sources=[s])


def test_blenderkit_only_for_blender_needs():
    s = ROWS["blenderkit"]
    assert s.suits(Need("chair", engine="blender")) and not s.suits(Need("chair", engine="godot"))


def test_blender_extensions_stays_off_until_its_terms_are_read_and_checks_the_zips_hash(tmp_path):
    import hashlib
    import json

    from roundtable.assets.sources.blenderext import BlenderExtensionsSource

    s = BlenderExtensionsSource()
    assert s.terms_checked == "" and not s.ready({})
    z = b"PK-made-up-add-on"
    listing = {"version": "v1", "blocklist": ["bad_tool"], "data": [
        {"id": "tree_maker", "name": "Tree Maker", "tagline": "Grow trees", "version": "1.2.0", "type": "add-on",
         "archive_url": "https://extensions.example-blender.test/tree_maker-1.2.0.zip", "archive_size": len(z),
         "archive_hash": "sha256:" + hashlib.sha256(z).hexdigest(), "maintainer": "Ann Example",
         "license": ["SPDX:GPL-3.0-or-later"], "tags": ["Modeling"], "blender_version_min": "4.2.0"},
        {"id": "bad_tool", "name": "Bad tree tool", "type": "add-on", "license": ["SPDX:GPL-3.0-or-later"]},
        {"id": "tree_theme", "name": "Tree theme", "type": "theme"}]}
    op = StandIn({"https://extensions.blender.org/api/v1/extensions/": json.dumps(listing).encode(),
                  "https://extensions.example-blender.test/": z})
    got = s.search(Need("tree", what="add-on", engine="blender"), 5, op)
    assert [c.id for c in got] == ["tree_maker"] and got[0].licence == "GPL-3.0-or-later"
    assert finder.verdict(got[0], Need("tree"))[0] == "ask"      # GPL code: the owner is asked first
    f = s.fetch(got[0], tmp_path, op)
    assert [x.path for x in f.files] == ["assets/third_party/blenderext/tree_maker/tree_maker-1.2.0.zip"]
    got[0].extra["archive_hash"] = "sha256:" + "0" * 64
    with pytest.raises(SourceError, match="check didn't match"):
        s.fetch(got[0], tmp_path, op)
    assert s.suits(Need("x", engine="blender", what="add-on")) and not s.suits(Need("x", engine="godot"))
