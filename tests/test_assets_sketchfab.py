"""Sketchfab against made-up recorded answers: CC0 and CC BY only, the owner's own token, nothing kept but the files."""

import json

import pytest

from roundtable.assets import finder, ledger
from roundtable.assets.model import Need, SourceError
from roundtable.assets.sources.sketchfab import TOKEN_NAME, SketchfabSource, licence_of
from roundtable.core import secrets as vault

from .test_assets_core import StandIn, zip_of

TOKEN = "made-up-sketchfab-token"


def _model(uid, name, slug, likes, user="Ann Example"):
    return {"uid": uid, "name": name, "viewerUrl": f"https://sketchfab.com/3d-models/{uid}",
            "user": {"username": user.lower().replace(" ", ""), "displayName": user},
            "license": {"slug": slug, "label": slug}, "likeCount": likes, "isDownloadable": True,
            "thumbnails": {"images": [{"url": f"https://media.example-cdn.test/{uid}/1024.jpg", "width": 1024},
                                      {"url": f"https://media.example-cdn.test/{uid}/512.jpg", "width": 512}]},
            "archives": {"glb": {"size": 2048}}, "tags": [{"name": "tree"}, {"name": "forest"}]}


CC0 = {"results": [_model("aaa111", "Oak Tree", "cc0", 40), _model("ccc333", "Pine", "by-nc", 900)]}
BY = {"results": [_model("bbb222", "Birch Tree", "by", 75, "Bob Maker"), _model("aaa111", "Oak Tree", "cc0", 40)]}
API = "https://api.sketchfab.com/v3"


@pytest.fixture(autouse=True)
def _vault(monkeypatch):
    monkeypatch.delenv(TOKEN_NAME, raising=False)
    vault.clear()
    yield
    vault.clear()


def answers(model_slug="by", links=None):
    glb = b"glTF-binary-made-up"
    return StandIn({
        f"{API}/search?type=models&downloadable=true&license=cc0": json.dumps(CC0).encode(),
        f"{API}/search?type=models&downloadable=true&license=by": json.dumps(BY).encode(),
        f"{API}/models/bbb222/download": json.dumps(links or {"glb": {"url": "https://dl.example-cdn.test/bbb.glb",
                                                                       "size": len(glb), "expires": 300}}).encode(),
        f"{API}/models/bbb222": json.dumps(_model("bbb222", "Birch Tree", model_slug, 75, "Bob Maker")).encode(),
        "https://dl.example-cdn.test/bbb.glb": glb,
        "https://dl.example-cdn.test/bbb.zip": zip_of({"birch/scene.gltf": b"{}", "birch/scene.bin": b"x",
                                                       "birch/license.txt": b"CC BY"}),
    })


def test_off_until_the_owner_connects_their_account():
    s = SketchfabSource()
    assert s.ready({}) is False
    vault.put(TOKEN_NAME, TOKEN)
    assert s.ready({}) is True and s.ready({"sources": {"sketchfab": False}}) is False


def test_search_asks_for_cc0_and_cc_by_only_and_drops_the_rest():
    op = answers()
    got = SketchfabSource().search(Need("birch oak tree", what="model"), 5, op)
    urls = [u for _, u, _ in op.calls]
    assert len(urls) == 2 and all("downloadable=true" in u for u in urls)
    assert "license=cc0" in urls[0] and "license=by" in urls[1]
    assert [c.id for c in got] == ["bbb222", "aaa111"]          # by likes; NC "Pine" never offered
    b = got[0]
    assert (b.licence, b.author, b.what, b.access) == ("cc-by-4.0", "Bob Maker", "model", "fetch")
    assert b.preview.endswith("/512.jpg") and b.size == 2048 and b.url == "https://sketchfab.com/3d-models/bbb222"
    assert all("Authorization" not in h for _, _, h in op.calls)   # searching needs no token


def test_licence_names():
    assert licence_of({"slug": "cc0"}) == "cc0" and licence_of({"slug": "by"}) == "cc-by-4.0"
    for bad in ({"slug": "by-sa"}, {"slug": "by-nc"}, {"slug": "by-nd"}, {"slug": "st"}, {"slug": "ed"},
                {"label": "CC Attribution-NonCommercial"}, "", None):
        assert licence_of(bad) == ""
    assert licence_of({"label": "CC0 Public Domain"}) == "cc0" and licence_of("CC Attribution") == "cc-by-4.0"


def test_use_downloads_with_the_owners_token_and_records_the_credit(tmp_path):
    vault.put(TOKEN_NAME, TOKEN)
    op = answers()
    s = SketchfabSource()
    c = s.search(Need("birch"), 5, op)[0]
    e = finder.use(tmp_path, c, Need("birch", public_repo=False), opener=op, sources=[s])
    dl = [h for _, u, h in op.calls if u.endswith("/download")]
    assert dl == [dl[0]] and dl[0]["Authorization"] == f"Token {TOKEN}"
    assert [f["path"] for f in e.files] == ["assets/third_party/sketchfab/bbb222/Birch-Tree.glb"]
    assert e.licence == "cc-by-4.0" and e.author == "Bob Maker"
    credits = (tmp_path / "assets" / "CREDITS.md").read_text(encoding="utf-8")
    assert "Birch Tree" in credits and "Bob Maker" in credits
    # the token and the short-lived link are kept nowhere in the project
    for p in tmp_path.rglob("*"):
        if p.is_file():
            body = p.read_bytes()
            assert TOKEN.encode() not in body and b"dl.example-cdn.test" not in body
    # the link itself is not remembered by the source either
    assert "dl.example-cdn.test" not in json.dumps(c.to_dict())


def test_a_gltf_zip_is_unpacked_safely(tmp_path):
    vault.put(TOKEN_NAME, TOKEN)
    op = answers(links={"gltf": {"url": "https://dl.example-cdn.test/bbb.zip", "size": 300}})
    s = SketchfabSource()
    got = s.fetch(s.search(Need("birch"), 5, op)[0], tmp_path, op)
    assert sorted(f.path.rsplit("/", 1)[-1] for f in got.files) == ["license.txt", "scene.bin", "scene.gltf"]


def test_a_licence_that_changed_to_nc_since_the_search_is_refused(tmp_path):
    vault.put(TOKEN_NAME, TOKEN)
    op = answers(model_slug="by-nc")
    s = SketchfabSource()
    c = s.search(Need("birch"), 5, op)[0]
    with pytest.raises(SourceError, match="licence changed"):
        finder.use(tmp_path, c, Need("birch"), opener=op, sources=[s])
    assert not any(u.endswith("/download") for _, u, _ in op.calls)
    assert ledger.read(tmp_path) == []


def test_without_a_token_nothing_is_downloaded(tmp_path):
    op = answers()
    s = SketchfabSource()
    c = s.search(Need("birch"), 5, op)[0]
    with pytest.raises(SourceError, match="connect it in Settings"):
        s.fetch(c, tmp_path, op)


def test_too_big_is_stopped_before_downloading(tmp_path):
    vault.put(TOKEN_NAME, TOKEN)
    op = answers(links={"glb": {"url": "https://dl.example-cdn.test/bbb.glb", "size": 10 ** 9}})
    s = SketchfabSource(max_bytes=1024)
    with pytest.raises(SourceError, match="over the limit"):
        s.fetch(s.search(Need("birch"), 5, op)[0], tmp_path, op)
    assert not any("dl.example-cdn.test" in u for _, u, _ in op.calls)
