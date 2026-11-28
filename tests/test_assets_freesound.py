"""Freesound: one tap for the owner, never a download by an agent; the API only for a project not for sale."""

import json

import pytest

from roundtable.assets import finder
from roundtable.assets.model import Candidate, Need, SourceError
from roundtable.assets.sources import cards
from roundtable.assets.sources.freesound import TOKEN_NAME, FreesoundSource, licence_of
from roundtable.core import secrets as vault

from .test_assets_core import StandIn

KEY = "made-up-freesound-key"
RESULTS = {"count": 3, "results": [
    {"id": 101, "name": "Door creak.wav", "username": "ann_example",
     "license": "http://creativecommons.org/publicdomain/zero/1.0/", "duration": 2.5, "tags": ["door", "creak"],
     "url": "https://freesound.org/people/ann_example/sounds/101/",
     "previews": {"preview-hq-mp3": "https://cdn.example-fs.test/101-hq.mp3"},
     "images": {"waveform_m": "https://cdn.example-fs.test/101_wave.png"}},
    {"id": 102, "name": "Door slam", "username": "bob", "license": "https://creativecommons.org/licenses/by/4.0/",
     "url": "https://freesound.org/people/bob/sounds/102/", "previews": {}, "images": {}},
    {"id": 103, "name": "Door NC", "username": "cy", "license": "http://creativecommons.org/licenses/by-nc/3.0/"},
]}
HITS = [{"title": "Freesound - \"door creak\" by ann_example", "url": "https://freesound.org/people/ann_example/sounds/101/",
         "snippet": "A wooden door creaking"},
        {"title": "Freesound - search", "url": "https://freesound.org/search/?q=door", "snippet": ""}]


class Web:
    def __init__(self):
        self.queries = []

    def __call__(self, query, n, opener):
        self.queries.append(query)
        return HITS


@pytest.fixture(autouse=True)
def _vault(monkeypatch):
    monkeypatch.delenv(TOKEN_NAME, raising=False)
    vault.clear()
    yield
    vault.clear()


def test_a_game_that_may_be_sold_never_uses_the_api():
    vault.put(TOKEN_NAME, KEY)
    web, op = Web(), StandIn({})
    got = FreesoundSource(web=web).search(Need("door creak", what="sound"), 5, op)
    assert op.calls == [] and web.queries == ["site:freesound.org door creak"]
    assert [c.id for c in got] == ["101"]
    c = got[0]
    assert (c.licence, c.access, c.what) == ("unknown", "owner_taps", "sound")
    card = finder.card(c, Need("door creak"))
    assert card["verdict"] == "ask" and card["buttons"][0]["label"] == "Open on Freesound"


def test_a_project_just_for_the_owner_uses_the_api_with_their_key_cc0_and_cc_by_only():
    vault.put(TOKEN_NAME, KEY)
    op = StandIn({"https://freesound.org/apiv2/search/text/": json.dumps(RESULTS).encode()})
    got = FreesoundSource(web=Web()).search(Need("door", what="sound", for_sale=False), 5, op)
    (method, url, headers), = op.calls
    assert headers["Authorization"] == f"Token {KEY}" and "token=" not in url
    assert "filter=license" in url and "Creative+Commons+0" in url
    assert [(c.id, c.licence) for c in got] == [("101", "cc0"), ("102", "cc-by-4.0")]   # NC never offered
    assert got[0].extra["listen"].endswith("101-hq.mp3") and got[0].preview.endswith("_wave.png")
    assert got[0].author == "ann_example"


def test_no_key_means_web_search_even_when_not_for_sale():
    web = Web()
    FreesoundSource(web=web).search(Need("door", for_sale=False), 5, StandIn({}))
    assert web.queries


def test_the_web_search_path_never_reads_freesound_itself():
    def sneaky(query, n, opener):
        opener("GET", "https://freesound.org/search/?q=door", {}, None)
        return []

    with pytest.raises(SourceError, match="never reads Freesound"):
        FreesoundSource(web=sneaky).search(Need("door"), 3, StandIn({}))


def test_licences():
    assert licence_of("http://creativecommons.org/publicdomain/zero/1.0/") == "cc0"
    assert licence_of("https://creativecommons.org/licenses/by/3.0/") == "cc-by-3.0"
    assert licence_of("http://creativecommons.org/licenses/by/4.0/") == "cc-by-4.0"
    for bad in ("http://creativecommons.org/licenses/by-nc/4.0/", "http://creativecommons.org/licenses/sampling+/1.0/",
                "Attribution NonCommercial", ""):
        assert licence_of(bad) == ""


def test_never_downloaded_by_an_agent_only_by_the_owners_tap(tmp_path):
    s = FreesoundSource()
    c = Candidate("freesound", "101", "Door creak", "https://freesound.org/people/ann_example/sounds/101/",
                  licence="cc0", access="owner_taps", what="sound")
    with pytest.raises(SourceError, match="one tap"):
        s.fetch(c, tmp_path, None)
    with pytest.raises(SourceError, match="aren't fetched by an agent"):
        finder.use(tmp_path, c, Need("door", for_sale=False), sources=[s])
    assert s.open_url(c) == c.url
    assert s.open_url(Candidate("freesound", "1", "x", "https://evil.example.test/")) == "https://freesound.org"
    # the file the owner saved is taken in (Already have it), with its licence and author
    saved = tmp_path / "Downloads" / "101__ann_example__door-creak.wav"
    saved.parent.mkdir()
    saved.write_bytes(b"RIFF....WAVE")
    e = finder.take_in_owner_file(tmp_path / "game", c, Need("door"), saved)
    assert e.got_by == "owner download" and e.licence == "cc0"
    assert [f["path"] for f in e.files] == ["assets/third_party/freesound/101/101__ann_example__door-creak.wav"]


def test_only_sound_needs_reach_freesound():
    s = FreesoundSource()
    assert s.suits(Need("door", what="sound")) and s.suits(Need("theme", what="music"))
    assert not s.suits(Need("tree", what="model"))
    assert s.ready({}) and not s.ready({"sources": {"freesound": False}})
    assert cards.on_site(s.home, s.domains)
