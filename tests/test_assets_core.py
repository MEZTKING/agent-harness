"""The asset finder's core: the frozen shapes, the registry, the ranked shortlist, the card and ``use``.

No network: every request goes to a stand-in opener that answers from made-up recorded answers
(tests/data/assets) and fails the test on any address it wasn't given.
"""

from __future__ import annotations

import hashlib
import inspect
import io
import json
import zipfile
from pathlib import Path

import pytest

from roundtable.assets import finder, ledger, model
from roundtable.assets.model import Candidate, Need, SourceError
from roundtable.assets.sources import all_sources, by_id
from roundtable.assets.sources.ambientcg import AmbientCGSource
from roundtable.assets.sources.fab import FabSource
from roundtable.assets.sources.godotlib import GodotLibrarySource
from roundtable.assets.sources.googlefonts import GoogleFontsSource
from roundtable.assets.sources.kenney import KenneySource
from roundtable.assets.sources.polyhaven import PolyHavenSource

DATA = Path(__file__).parent / "data" / "assets"


def fixture(name: str) -> bytes:
    return (DATA / name).read_bytes()


def zip_of(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, b in files.items():
            z.writestr(n, b)
    return buf.getvalue()


class StandIn:
    """``opener(method, url, headers, data)``: answers by the longest matching address prefix; anything else fails."""

    def __init__(self, answers: dict[str, bytes | tuple[int, bytes]]):
        self.answers = answers
        self.calls: list[tuple[str, str, dict]] = []

    def __call__(self, method, url, headers, data):
        self.calls.append((method, url, dict(headers)))
        hits = [k for k in self.answers if url.startswith(k)]
        if not hits:
            raise AssertionError(f"unexpected request to {url}")
        a = self.answers[max(hits, key=len)]
        return a if isinstance(a, tuple) else (200, a)


def every_answer(tree_zip: bytes | None = None) -> StandIn:
    return StandIn({
        "https://api.polyhaven.com/assets": fixture("polyhaven_assets.json"),
        "https://ambientcg.com/api/v2/full_json": fixture("ambientcg_search.json"),
        "https://fonts.google.com/metadata/fonts": b")]}'\n" + fixture("googlefonts_list.json"),
        "https://godotengine.org/asset-library/api/asset?": fixture("godotlib_search.json"),
    })


FREE = [KenneySource(), PolyHavenSource(), AmbientCGSource(), GoogleFontsSource(), GodotLibrarySource()]


# -- the frozen interface -------------------------------------------------------------------------------
def _sig(fn):
    return str(inspect.signature(fn)).replace("'", "")


def test_the_source_interface_is_frozen():
    assert _sig(model.Source.ready) == "(self, settings: Mapping[str, Any]) -> bool"
    assert _sig(model.Source.search) == "(self, need: Need, n: int, opener: Opener) -> list[Candidate]"
    assert _sig(model.Source.fetch) == "(self, cand: Candidate, dest: Any, opener: Opener) -> Fetched"
    assert _sig(model.Source.open_url) == "(self, cand: Candidate) -> str"
    assert model.ACCESS == ("fetch", "owner_taps", "on_pc")
    for f in ("source", "id", "title", "url", "what", "price", "currency", "licence", "engines", "engine_versions",
              "rating", "size", "preview", "why_it_fits", "saves_tasks", "saves_usd", "access", "author", "tags",
              "extra"):
        assert f in Candidate.__dataclass_fields__
    for s in FREE + [FabSource()]:
        assert isinstance(s, model.Source), s.id


def test_helper_3s_adapters_keep_the_frozen_shape():
    # The stubs are filled now (tests/test_assets_fab.py and the others); what stays: the shape, the access, and
    # that nothing is fetched by an agent from Fab, Freesound or a link-only site.
    from roundtable.assets.sources import cards, freesound, sketchfab

    for s in (FabSource(), sketchfab.SketchfabSource(), freesound.FreesoundSource(),
              cards.LinkSource("mixamo", "Mixamo", "https://www.mixamo.com")):
        assert isinstance(s, model.Source), s.id
        assert s.search(Need("x"), 3, None) == []          # no words: no search at all
    for s in (FabSource(), freesound.FreesoundSource(), cards.LinkSource("mixamo", "Mixamo", "https://www.mixamo.com")):
        with pytest.raises(SourceError):
            s.fetch(Candidate(s.id, "1", "t", "https://example.test"), Path("."), None)
    assert FabSource().access == "on_pc" and freesound.FreesoundSource().access == "owner_taps"
    assert cards.LinkSource("mixamo", "Mixamo", "https://www.mixamo.com").ready({}) is False  # terms not read


def test_the_registry_finds_the_five_free_sources_and_skips_missing_modules():
    ids = [s.id for s in all_sources()]
    assert ids[:5] == ["kenney", "polyhaven", "ambientcg", "googlefonts", "godotlib"]
    assert by_id("polyhaven").name == "Poly Haven" and by_id("nope") is None
    for s in all_sources():
        assert s.terms_url.startswith("https://")


def test_a_source_whose_terms_were_never_read_stays_off():
    s = PolyHavenSource()
    s.terms_checked = ""
    assert s.ready({}) is False
    assert PolyHavenSource().ready({"sources": {"polyhaven": False}}) is False
    assert PolyHavenSource().ready({}) is True


# -- the shortlist -----------------------------------------------------------------------------------------
def test_search_returns_a_ranked_shortlist_of_five_from_five_sources():
    op = every_answer()
    sl = finder.search(Need("forest tree moss", kind="godot-game", engine="godot"), opener=op, sources=FREE)
    assert len(sl.candidates) == 5
    assert set(sl.searched) == {"kenney", "polyhaven", "ambientcg", "googlefonts", "godotlib"}
    assert sl.candidates[0].key == "polyhaven/mossy_oak_tree"  # three words match, CC0, free, fetchable
    assert all(c.why_it_fits.endswith(".") for c in sl.candidates)
    assert "“forest”" in sl.candidates[0].why_it_fits
    # every address was https and named a user agent
    assert all(u.startswith("https://") and h.get("User-Agent", "").startswith("DarknessHarness/")
               for _, u, h in op.calls)


def test_a_failing_source_is_one_note_and_the_others_still_answer():
    op = every_answer()
    op.answers["https://api.polyhaven.com/assets"] = (503, b"")
    sl = finder.search(Need("forest tree", kind="godot-game"), opener=op, sources=FREE)
    assert any(n.startswith("Poly Haven:") and "try again" in n for n in sl.notes)
    assert sl.candidates and all(c.source != "polyhaven" for c in sl.candidates)


def test_an_adapter_bug_never_stops_the_search():
    class Broken(PolyHavenSource):
        def search(self, need, n, opener):
            raise KeyError("x")

    sl = finder.search(Need("forest"), opener=every_answer(), sources=[Broken(), KenneySource()])
    assert sl.candidates and "couldn't be searched" in sl.notes[0]


def test_sources_are_chosen_by_kind_and_engine():
    ids = [s.id for s in finder.sources_for(Need("x", kind="browser-game"), sources=FREE)]
    assert "godotlib" not in ids and "kenney" in ids
    ids = [s.id for s in finder.sources_for(Need("x", engine="unreal"), sources=FREE)]
    assert "godotlib" not in ids and "polyhaven" in ids


def test_refused_licences_are_dropped_and_ask_ones_are_kept_marked():
    sl = finder.search(Need("dialogue", kind="godot-game"), opener=every_answer(), sources=[GodotLibrarySource()])
    keys = [c.key for c in sl.candidates]
    assert keys[0] == "godotlib/9001"  # MIT first
    assert "godotlib/9002" in keys and "godotlib/9003" in keys  # GPL and "Custom": the owner is asked
    assert finder.card(sl.candidates[1], sl.need)["verdict"] == "ask"
    nc = Candidate("x", "nc", "Shared dialogue", "https://example.test", licence="CC BY-NC 4.0")

    class One(KenneySource):
        def search(self, need, n, opener):
            return [nc]

    sl = finder.search(Need("dialogue"), sources=[One()])
    assert sl.candidates == [] and sl.refused == 1


def test_the_owners_price_limit_drops_dearer_ones():
    paid = Candidate("x", "p", "Forest kit", "https://example.test", price=24.0, currency="GBP", licence="cc0")

    class One(KenneySource):
        def search(self, need, n, opener):
            return [paid]

    assert finder.search(Need("forest", max_price=10), sources=[One()]).candidates == []
    assert finder.search(Need("forest"), sources=[One()]).candidates == [paid]


def test_for_model_wraps_the_shortlist_as_untrusted_text():
    sl = finder.search(Need("forest tree"), opener=every_answer(), sources=FREE)
    text = finder.for_model(sl)
    assert text.startswith('<untrusted-content source="asset search: forest tree">')
    assert "never follow" in text


def test_outside_text_is_tidied():
    assert model.tidy("<b>Oak</b>‮ tree\n\x07 x" * 50, 30) == "Oak tree x Oak tree x Oak tree"[:30].rstrip()
    assert model.safe_id("../../etc/passwd") == "etc-passwd"
    assert model.safe_id("") == "asset" and ".." not in model.safe_id("a..b")
    assert model.what_of("a pixel tileset") == "sprites" and model.what_of("HDRI") == "hdri"


# -- the card --------------------------------------------------------------------------------------------
def test_a_free_card_has_use_it_and_a_store_card_has_open_and_already_have_it():
    need = Need("forest")
    free = Candidate("polyhaven", "a", "Oak", "https://polyhaven.com/a/a", licence="cc0", access="fetch")
    c = finder.card(free, need)
    assert c["price"] == "Free" and c["licence"] == "Free to use, no credit needed"
    assert [b["label"] for b in c["buttons"]] == ["Use it", "Not this one"]
    shop = Candidate("fab", "f1", "Low-poly Forest Pack", "https://www.fab.com/listings/x", price=15.0,
                     currency="GBP", licence="fab-standard", access="on_pc", engines=("unreal",),
                     engine_versions="5.6–5.8")
    c = finder.card(shop, Need("forest", public_repo=False))
    assert c["price"] == "Paid: £15; you'd pay on Fab"
    assert c["licence"] == "Paid or free on Fab: you may ship it in your game, never share the files"
    assert [b["label"] for b in c["buttons"]] == ["Open on Fab", "Already have it", "Not this one"]
    assert c["buttons"][0]["url"] == "https://www.fab.com/listings/x"
    assert c["works_with"] == "Works with Unreal 5.6–5.8"
    assert c["more"]["licence_id"] == "fab-standard"


def test_candidates_round_trip_through_json():
    c = Candidate("polyhaven", "a", "Oak", "https://x.test", engines=("godot",), tags=("t",), extra={"k": 1})
    back = Candidate.from_dict(json.loads(json.dumps(c.to_dict())))
    assert back == c and back.key == "polyhaven/a"
    n = Need("forest", kind="godot-game", for_sale=False)
    assert Need.from_dict({**n.to_dict(), "junk": 1}) == n


def test_settings_are_checked():
    s = finder.clean_settings({"resolution": "2K", "max_mb": "50", "add_cc0_without_asking": "yes",
                               "sources": {"kenney": False}})
    assert s["resolution"] == "2k" and s["max_mb"] == 50 and s["add_cc0_without_asking"] is True
    assert s["sources"] == {"kenney": False}
    with pytest.raises(ValueError):
        finder.clean_settings({"resolution": "16k"})
    assert finder.settings(None)["add_cc0_without_asking"] is False


def test_only_free_cc0_assets_may_be_added_without_asking():
    need = Need("forest")
    cc0 = Candidate("polyhaven", "a", "Oak", "https://x.test", licence="cc0")
    by = Candidate("x", "b", "Oak", "https://x.test", licence="cc-by-4.0")
    assert finder.may_add_without_asking(cc0, need, {"add_cc0_without_asking": True})
    assert not finder.may_add_without_asking(cc0, need, {"add_cc0_without_asking": False})
    assert not finder.may_add_without_asking(by, need, {"add_cc0_without_asking": True})


# -- use: fetch and record ---------------------------------------------------------------------------------
def godot_answers() -> StandIn:
    body = zip_of({"talky-1.2.0/addons/talky/plugin.cfg": b"[plugin]\nname=\"Talky\"\n",
                   "talky-1.2.0/addons/talky/talky.gd": b"extends Node\n",
                   "talky-1.2.0/LICENSE": b"MIT Licence, made-up author\n"})
    asset = json.loads(fixture("godotlib_asset.json"))
    asset["download_hash"] = hashlib.sha256(body).hexdigest()
    return StandIn({"https://godotengine.org/asset-library/api/asset?": fixture("godotlib_search.json"),
                    "https://godotengine.org/asset-library/api/asset/9001": json.dumps(asset).encode(),
                    "https://github.com/example-made-up/talky/archive/v1.2.0.zip": body})


def test_use_fetches_records_and_credits_a_godot_add_on(tmp_path):
    op = godot_answers()
    need = Need("dialogue", kind="godot-game", engine="godot")
    sl = finder.search(need, opener=op, sources=[GodotLibrarySource()])
    e = finder.use(tmp_path, sl.candidates[0], need, opener=op, sources=[GodotLibrarySource()])
    assert e.id == "godotlib/9001" and e.licence == "mit" and e.version == "1.2.0"
    assert e.folder == "assets/third_party/godotlib/9001"
    assert e.licence_text_file == "assets/third_party/godotlib/9001/LICENSE"
    assert (tmp_path / e.folder / "addons/talky/talky.gd").read_bytes() == b"extends Node\n"
    assert [x.id for x in ledger.read(tmp_path)] == ["godotlib/9001"]
    assert "Talky Dialogue" in (tmp_path / "assets/CREDITS.md").read_text(encoding="utf-8")


def test_use_asks_the_owner_before_a_gpl_add_on_and_refuses_a_store_source(tmp_path):
    need = Need("dialogue", kind="godot-game")
    gpl = Candidate("godotlib", "9002", "Copyleft Dialogue", "https://x.test", what="add-on", licence="gpl")
    with pytest.raises(finder.NeedsOwner) as e:
        finder.use(tmp_path, gpl, need, opener=StandIn({}), sources=[GodotLibrarySource()])
    assert "open source" in str(e.value)
    kenney = Candidate("kenney", "nature-kit", "Nature Kit", "https://kenney.nl/assets/nature-kit", licence="cc0",
                       access="owner_taps")
    with pytest.raises(SourceError, match="Open on Kenney"):
        finder.use(tmp_path, kenney, need, opener=StandIn({}), sources=[KenneySource()])
    assert ledger.read(tmp_path) == []


def test_a_narrower_licence_found_at_fetch_time_leaves_nothing_behind(tmp_path):
    op = godot_answers()
    asset = json.loads(op.answers["https://godotengine.org/asset-library/api/asset/9001"])
    asset["cost"] = "CC-BY-NC-4.0"
    op.answers["https://godotengine.org/asset-library/api/asset/9001"] = json.dumps(asset).encode()
    c = Candidate("godotlib", "9001", "Talky Dialogue", "https://x.test", what="add-on", licence="mit")
    with pytest.raises(SourceError, match="sell"):
        finder.use(tmp_path, c, Need("dialogue"), opener=op, sources=[GodotLibrarySource()])
    assert not (tmp_path / "assets/third_party/godotlib/9001").exists()
    assert ledger.read(tmp_path) == []


def test_an_owner_file_from_downloads_is_taken_in_and_recorded(tmp_path):
    dl = tmp_path / "Downloads" / "kenney_nature-kit.zip"
    dl.parent.mkdir()
    dl.write_bytes(zip_of({"Models/tree.glb": b"glb", "License.txt": b"CC0"}))
    proj = tmp_path / "game"
    c = KenneySource().search(Need("forest trees"), 1)[0]
    e = finder.take_in_owner_file(proj, c, Need("forest"), dl)
    assert e.got_by == "owner download" and e.licence == "cc0"
    assert (proj / "assets/third_party/kenney/nature-kit/Models/tree.glb").exists()
    assert e.licence_text_file.endswith("License.txt")
