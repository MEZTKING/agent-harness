"""1.6.1: Fab and VoiceStudio easy to find. The Tools page's search, a project's Assets place (Look for ready-made
assets), and the wizard's "Look for ready-made assets?" ask. Made-up sources, no network."""

from __future__ import annotations

import json

import pytest

from roundtable import asks as asklib
from roundtable.harness import assetstage
from roundtable.ui.server import ApiError

from .assetfakes import FreeShelf, StoreShelf
from .test_assets_asks import make_world


def no_net(*a, **k):
    raise OSError("no net")


@pytest.fixture
def world(tmp_path, monkeypatch):
    shelf, store = FreeShelf(), StoreShelf()
    w = make_world(tmp_path, monkeypatch, sources=[shelf, store])
    w["app"].asset_sources = [shelf, store]
    w["app"].asset_opener = no_net
    return w


def test_the_tools_search_looks_everywhere_and_a_store_only_opens_for_the_owner(world):
    r = world["app"].dispatch("POST", "/api/assets/search", {}, {"words": "forest tiles"})
    assert r["results"] and r["results"][0]["title"] == "Forest Tiles"
    assert "Made-up Shelf" in r["searched"]
    row = r["results"][0]
    assert row["open_words"].startswith("Open on ") and "thumb" in row and row["initials"]
    with pytest.raises(ApiError, match="Say what you're looking for"):
        world["app"].dispatch("POST", "/api/assets/search", {}, {"words": "  "})


def test_fab_says_add_to_project_is_pressed_by_the_owner():
    from roundtable.ui import assetsapi

    assert "Press Add to Project there" in assetsapi.FAB_WORDS and "Nothing is bought" in assetsapi.FAB_WORDS


def test_a_projects_assets_place_looks_again_with_the_owners_words(world):
    root = world["root"]
    before = len(assetstage.read_offers(root))
    v = world["app"].dispatch("POST", "/api/assets/look", {}, {"path": str(root), "words": "pixel font"})
    assert any(o["title"] == "Pixel Font" for o in v["offers"])
    rows = assetstage.read_offers(root)
    assert len(rows) > before and len({o["id"] for o in rows}) == len(rows)  # ids stay unique
    meta = json.loads((root / ".harness/project.json").read_text(encoding="utf-8"))
    assert meta["assets_look"] is True and meta["assets_words"] == "pixel font"


def test_the_wizard_asks_about_ready_made_assets_yes_first(tmp_path):
    from roundtable.harness.config import parse_config

    from .test_harness import RAW

    cfg = parse_config(json.loads(json.dumps(RAW)))
    ask = next(a for a in asklib.wizard_asks(cfg) if a["id"] == "assets")
    assert ask["question"] == "Look for ready-made assets (Fab and others)?"
    assert ask["recommended"] == "yes" and ask["options"][0]["id"] == "yes"
    w = asklib.wizard_project({"idea": {"other": "a forest game"}, "assets": {"chosen": ["no"]}}, tmp_path / "p")
    assert w["assets"] is False
    w = asklib.wizard_project({"idea": {"other": "a forest game"}, "assets": {"chosen": ["yes"], "other": "trees"}},
                              tmp_path / "p")
    assert w["assets"] is True and w["assets_note"] == "trees"
    w = asklib.wizard_project({"idea": {"other": "a forest game"}}, tmp_path / "p")
    assert w["assets"] is None


def test_the_projects_own_answer_comes_before_the_setting(world):
    orch = world["orch"]
    meta = orch.project.meta()
    meta["assets_look"] = False
    orch.project.save_meta(meta)
    assert orch._asset_suggest() is False
    meta["assets_look"] = True
    orch.project.save_meta(meta)
    assert orch._asset_suggest() is True


def test_a_cosy_farm_game_isnt_offered_a_shooter():
    from roundtable.assets import finder
    from roundtable.assets.model import Candidate, Need

    need = Need(words="cozy farm adventure sprites", what="sprites")

    def c(title, *tags):
        return Candidate(source="kenney", id=title.lower().replace(" ", "-"), title=title, url="https://kenney.nl/x",
                         licence="cc0", tags=tags)

    assert finder.mismatch(c("Top-down Shooter", "shooter", "top-down"), need)
    assert finder.mismatch(c("Abstract Platformer", "platformer", "2d"), need)
    assert finder.mismatch(c("Digital Audio", "sounds", "digital"), need)
    assert not finder.mismatch(c("Farm Pack", "farm", "crops", "2d"), need)
    assert not finder.mismatch(c("Pixel Platformer", "platformer"), Need(words="a platformer in a forest"))


def test_a_downloaded_pack_gets_its_own_preview_picture(tmp_path):
    import io

    from PIL import Image

    from roundtable.assets import previews

    folder = tmp_path / "assets" / "third_party" / "kenney" / "farm"
    folder.mkdir(parents=True)
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (90, 160, 60)).save(buf, "PNG")
    (folder / "Preview.png").write_bytes(buf.getvalue())
    (folder / "tile_01.png").write_bytes(buf.getvalue())
    used = previews.from_files(tmp_path, "kenney:farm", "assets/third_party/kenney/farm")
    assert used.endswith("Preview.png") and previews.thumb_url(tmp_path, "kenney:farm").startswith("data:image/webp")
