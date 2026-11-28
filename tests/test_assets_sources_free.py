"""The first free sources, against made-up recorded answers (the shapes of the real APIs, read 28 November 2026)."""

import hashlib
import json

import pytest

from roundtable.assets import fetch
from roundtable.assets.model import Need, SourceError
from roundtable.assets.sources.ambientcg import AmbientCGSource
from roundtable.assets.sources.godotlib import GodotLibrarySource
from roundtable.assets.sources.googlefonts import GoogleFontsSource, slug
from roundtable.assets.sources.kenney import KenneySource, packs

from .test_assets_core import StandIn, fixture, zip_of
from roundtable.assets.sources.polyhaven import PolyHavenSource


# -- Kenney: never the network --------------------------------------------------------------------------------
def test_kenney_searches_its_own_list_and_never_calls_out():
    op = StandIn({})
    got = KenneySource().search(Need("a pixel dungeon", what="sprites"), 3, op)
    assert got[0].title == "Tiny Dungeon" and op.calls == []
    assert all(c.licence == "cc0" and c.access == "owner_taps" for c in got)
    assert got[0].url == "https://kenney.nl/assets/tiny-dungeon"
    with pytest.raises(SourceError, match="Open on Kenney"):
        KenneySource().fetch(got[0], ".", op)
    assert KenneySource().search(Need("submarine periscope"), 3, op) == []


def test_kenneys_list_is_well_formed():
    rows = packs()
    assert len(rows) >= 25 and len({p["id"] for p in rows}) == len(rows)
    for p in rows:
        assert p["url"] == f"https://kenney.nl/assets/{p['id']}" and p["tags"] and p["what"]


# -- Poly Haven ------------------------------------------------------------------------------------------------
def test_polyhaven_search_asks_for_the_type_and_ranks_by_fit_then_downloads():
    op = StandIn({"https://api.polyhaven.com/assets": fixture("polyhaven_assets.json")})
    got = PolyHavenSource().search(Need("oak forest tree", what="model"), 5, op)
    assert op.calls[0][1] == "https://api.polyhaven.com/assets?t=models"
    assert [c.id for c in got] == ["mossy_oak_tree", "pine_sapling", "forest_floor_sky"]
    c = got[0]
    assert (c.title, c.what, c.licence, c.author) == ("Mossy Oak Tree", "model", "cc0", "Ann Example")
    assert c.url == "https://polyhaven.com/a/mossy_oak_tree" and c.preview.startswith("https://")
    assert got[2].what == "hdri"


def _ph_files():
    main, tex, bin_ = b'{"asset": {}}', b"jpgdata", b"bin"
    raw = fixture("polyhaven_files_model.json").decode()
    raw = raw.replace("MD5_MAIN", hashlib.md5(main).hexdigest()).replace("MD5_TEX", hashlib.md5(tex).hexdigest())
    raw = raw.replace("MD5_BIN", hashlib.md5(bin_).hexdigest())
    return StandIn({"https://api.polyhaven.com/assets": fixture("polyhaven_assets.json"),
                    "https://api.polyhaven.com/files/mossy_oak_tree": raw.encode(),
                    "https://dl.example-cdn.test/ph/mossy_oak_tree_1k.gltf": main,
                    "https://dl.example-cdn.test/ph/diff.jpg": tex, "https://dl.example-cdn.test/ph/tree.bin": bin_})


def test_polyhaven_fetches_the_gltf_and_what_it_includes_checking_each_md5(tmp_path):
    op = _ph_files()
    c = PolyHavenSource().search(Need("oak", what="model"), 1, op)[0]
    got = PolyHavenSource().fetch(c, tmp_path, op)
    assert got.folder == "assets/third_party/polyhaven/mossy_oak_tree" and got.licence == "cc0"
    assert sorted(f.path.rsplit("/", 1)[-1] for f in got.files) == ["mossy_oak_tree.bin", "mossy_oak_tree_1k.gltf",
                                                                     "mossy_oak_tree_diff_1k.jpg"]
    assert (tmp_path / got.folder / "textures/mossy_oak_tree_diff_1k.jpg").read_bytes() == b"jpgdata"


def test_polyhaven_leaves_nothing_when_one_file_is_wrong_and_respects_the_size_limit(tmp_path):
    op = _ph_files()
    op.answers["https://dl.example-cdn.test/ph/tree.bin"] = b"tampered"
    c = PolyHavenSource().search(Need("oak", what="model"), 1, op)[0]
    with pytest.raises(SourceError, match="check didn't match"):
        PolyHavenSource().fetch(c, tmp_path, op)
    assert not (tmp_path / "assets/third_party/polyhaven/mossy_oak_tree").exists()
    with pytest.raises(SourceError, match="over the limit"):
        PolyHavenSource(resolution="2k").fetch(c, tmp_path, _ph_files())


def test_polyhaven_refuses_an_include_path_that_escapes(tmp_path):
    op = _ph_files()
    data = json.loads(op.answers["https://api.polyhaven.com/files/mossy_oak_tree"])
    inc = data["gltf"]["1k"]["gltf"]["include"]
    inc["../../escape.txt"] = inc.pop("mossy_oak_tree.bin")
    op.answers["https://api.polyhaven.com/files/mossy_oak_tree"] = json.dumps(data).encode()
    c = PolyHavenSource().search(Need("oak", what="model"), 1, op)[0]
    with pytest.raises(SourceError, match="outside its folder"):
        PolyHavenSource().fetch(c, tmp_path, op)
    assert not (tmp_path / "assets/escape.txt").exists() and not (tmp_path / "escape.txt").exists()


# -- ambientCG -------------------------------------------------------------------------------------------------
def test_ambientcg_search_and_fetch_the_1k_jpg_zip(tmp_path):
    op = StandIn({"https://ambientcg.com/api/v2/full_json": fixture("ambientcg_search.json"),
                  "https://ambientcg.com/get?file=Bark042_1K-JPG.zip": zip_of({"Bark042_1K_Color.jpg": b"c",
                                                                               "Bark042.usdc": b"u"})})
    got = AmbientCGSource().search(Need("tree bark", what="material"), 5, op)
    url = op.calls[0][1]
    assert url.startswith("https://ambientcg.com/api/v2/full_json?q=tree+bark&limit=5&") and "type=Material" in url
    assert [c.id for c in got] == ["Bark042", "Moss007"]  # one with no download is skipped
    assert got[0].preview.endswith("Bark042.png") and got[0].size == 300
    f = AmbientCGSource().fetch(got[0], tmp_path, op)
    assert f.version == "1K-JPG" and len(f.files) == 2
    assert (tmp_path / "assets/third_party/ambientcg/Bark042/Bark042_1K_Color.jpg").exists()
    # only a 1K-PNG zip: still the 1K one
    assert AmbientCGSource()._pick(got[1].extra["zips"])["attribute"] == "1K-PNG"


# -- Google Fonts ------------------------------------------------------------------------------------------------
def test_google_fonts_search_strips_the_guard_and_skips_closed_families():
    op = StandIn({"https://fonts.google.com/metadata/fonts": b")]}'\n" + fixture("googlefonts_list.json")})
    got = GoogleFontsSource().search(Need("pixel display font", what="font"), 5, op)
    assert [c.title for c in got] == ["Pixel Madeup"]
    assert got[0].id == "pixelmadeup" and got[0].licence == "google-fonts"
    assert got[0].url == "https://fonts.google.com/specimen/Pixel+Madeup"
    assert slug("Open Sans 3") == "opensans3"


def test_google_fonts_fetch_finds_the_folder_keeps_the_licence_file_and_names_the_exact_licence(tmp_path):
    base = "https://api.github.com/repos/google/fonts/contents"
    raw = "https://raw.githubusercontent.com/google/fonts/main/ofl/pixelmadeup"
    op = StandIn({"https://fonts.google.com/metadata/fonts": fixture("googlefonts_list.json"),
                  f"{base}/ofl/pixelmadeup": fixture("googlefonts_contents.json"),
                  f"{raw}/PixelMadeup-Regular.ttf": b"ttf", f"{raw}/OFL.txt": b"OFL text"})
    c = GoogleFontsSource().search(Need("pixel"), 1, op)[0]
    got = GoogleFontsSource().fetch(c, tmp_path, op)
    assert got.licence == "ofl-1.1"
    assert got.licence_file == "assets/third_party/googlefonts/pixelmadeup/OFL.txt"
    assert [f.path.rsplit("/", 1)[-1] for f in got.files] == ["OFL.txt", "PixelMadeup-Regular.ttf"]
    # an Apache family: the first folder answers 404, the next one is tried
    op = StandIn({f"{base}/ofl/": (404, b"{}"), f"{base}/apache/pixelmadeup":
                  fixture("googlefonts_contents.json").replace(b"OFL.txt", b"LICENSE.txt"),
                  f"{raw}/PixelMadeup-Regular.ttf": b"ttf", f"{raw}/LICENSE.txt": b"Apache"})
    assert GoogleFontsSource().fetch(c, tmp_path, op).licence == "apache-2.0"
    op = StandIn({f"{base}/": (404, b"{}")})
    with pytest.raises(SourceError, match="couldn't find"):
        GoogleFontsSource().fetch(c, tmp_path, op)


def test_google_fonts_without_a_licence_file_is_not_used(tmp_path):
    base = "https://api.github.com/repos/google/fonts/contents"
    rows = [r for r in json.loads(fixture("googlefonts_contents.json")) if r["name"] != "OFL.txt"]
    op = StandIn({f"{base}/ofl/pixelmadeup": json.dumps(rows).encode()})
    from roundtable.assets.model import Candidate

    with pytest.raises(SourceError, match="licence file"):
        GoogleFontsSource().fetch(Candidate("googlefonts", "pixelmadeup", "Pixel Madeup", "https://x.test"),
                                  tmp_path, op)


# -- the Godot Asset Library ---------------------------------------------------------------------------------------
def test_godot_library_search_sends_the_version_and_reads_the_licence():
    op = StandIn({"https://godotengine.org/asset-library/api/asset?": fixture("godotlib_search.json")})
    got = GodotLibrarySource().search(Need("dialogue system", engine="godot", engine_version="4.3"), 5, op)
    assert op.calls[0][1] == ("https://godotengine.org/asset-library/api/asset?filter=dialogue+system&max_results=5"
                              "&type=any&godot_version=4.3")
    assert [(c.id, c.licence) for c in got] == [("9001", "mit"), ("9002", "gpl"), ("9003", "unknown")]
    assert got[0].engines == ("godot",) and got[0].engine_versions == "4.2+" and got[0].what == "add-on"
    assert got[1].what == "tool"


def test_godot_library_fetch_refuses_a_zip_whose_hash_is_wrong(tmp_path):
    asset = json.loads(fixture("godotlib_asset.json"))
    asset["download_hash"] = "0" * 64
    op = StandIn({"https://godotengine.org/asset-library/api/asset/9001": json.dumps(asset).encode(),
                  "https://github.com/example-made-up/talky/": zip_of({"t/a.gd": b"x"})})
    from roundtable.assets.model import Candidate

    with pytest.raises(SourceError, match="check didn't match"):
        GodotLibrarySource().fetch(Candidate("godotlib", "9001", "Talky", "https://x.test"), tmp_path, op)
    assert not (tmp_path / fetch.folder_for("godotlib", "9001")).exists()


def test_every_adapter_reads_a_broken_or_refused_answer_as_one_plain_error():
    need = Need("forest tree")
    for src, prefix in ((PolyHavenSource(), "https://api.polyhaven.com/"),
                        (AmbientCGSource(), "https://ambientcg.com/"),
                        (GoogleFontsSource(), "https://fonts.google.com/"),
                        (GodotLibrarySource(), "https://godotengine.org/")):
        with pytest.raises(SourceError, match="couldn't read"):
            src.search(need, 3, StandIn({prefix: b"<html>not json"}))
        with pytest.raises(SourceError, match="too many requests"):
            src.search(need, 3, StandIn({prefix: (429, b"")}))
