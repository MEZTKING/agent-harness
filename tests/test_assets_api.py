"""The ready-made assets API (ui/assetsapi.py): the list, the answers, remove, the check, the project's switches and
Settings → Assets; what the phone may do. Made-up project and sources, no network."""

from __future__ import annotations

import pytest
import yaml

from roundtable import phone
from roundtable.harness.config import load_custom
from roundtable.ui.server import ApiError

from .test_assets_asks import make_world


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = make_world(tmp_path, monkeypatch)
    hy = tmp_path / "harness.yaml"
    hy.write_text("providers: {}\n", encoding="utf-8")
    w["orch"].cfg.path = hy
    return w


def get(w, route, **q):
    return w["app"].dispatch("GET", route, {k: [v] for k, v in q.items()}, {})


def post(w, path, body):
    return w["app"].dispatch("POST", path, {}, body)


def test_the_list_leads_with_one_line_and_offers_wait_for_a_tap(world):
    v = get(world, "/api/assets", path=str(world["root"]))
    assert v["headline"] == "No ready-made assets yet" and "waiting for you to choose" in v["line"]
    o = v["offers"][0]
    assert o["title"] == "Forest Tiles" and o["free"] and [b["id"] for b in o["buttons"]] == ["use", "not_this"]
    assert v["project"] == {"public_repo": None, "lfs_ok": False, "for_sale": True}


def test_use_it_from_the_list_then_remove_asks_first(world):
    v = post(world, "/api/assets/answer", {"path": str(world["root"]), "offer": "A1", "button": "use"})
    assert v["ok"] and v["reply"].startswith("Added: Forest Tiles")
    row = v["assets"][0]
    assert v["headline"] == "1 ready-made asset" and row["from"] and row["files"] == 2 and not row["credit"]
    ask = post(world, "/api/assets/remove", {"path": str(world["root"]), "id": row["id"]})
    assert ask["confirm"] is True and "Remove “Forest Tiles”" in ask["question"]
    gone = post(world, "/api/assets/remove", {"path": str(world["root"]), "id": row["id"], "confirmed": True})
    assert gone["assets"] == [] and not (world["root"] / "assets/third_party/madeup/forest-tiles").exists()


def test_the_check_now_and_the_projects_switches(world):
    post(world, "/api/assets/answer", {"path": str(world["root"]), "offer": "A1", "button": "use"})
    v = post(world, "/api/assets/check", {"path": str(world["root"])})
    assert v["check"]["ok"] and v["check"]["headline"].startswith("All 1 borrowed asset")
    v = post(world, "/api/assets/project", {"path": str(world["root"]), "public_repo": False, "lfs_ok": True})
    assert v["project"]["public_repo"] is False and v["project"]["lfs_ok"] is True
    with pytest.raises(ApiError):
        post(world, "/api/assets/project", {"path": str(world["root"]), "public_repo": "maybe"})


def test_a_bad_button_is_refused_in_plain_words(world):
    with pytest.raises(ApiError) as e:
        post(world, "/api/assets/answer", {"path": str(world["root"]), "offer": "A1", "button": "buy"})
    assert "Use it" in str(e.value)


def test_settings_are_kept_in_custom_yaml_and_read_back(world):
    s = get(world, "/api/assets/settings")
    ids = {r["id"] for r in s["sources"]}
    assert {"polyhaven", "kenney"} <= ids and s["settings"]["add_cc0_without_asking"] is False
    assert s["settings"]["suggest"] is True
    s = post(world, "/api/assets/settings", {"sources": {"polyhaven": False}, "resolution": "2k",
                                             "add_cc0_without_asking": True, "suggest": False})
    assert s["settings"]["resolution"] == "2k" and s["settings"]["add_cc0_without_asking"] is True
    assert s["settings"]["suggest"] is False
    assert next(r for r in s["sources"] if r["id"] == "polyhaven")["on"] is False
    kept = load_custom(world["orch"].cfg.path)["assets"]
    assert kept["sources"] == {"polyhaven": False} and kept["resolution"] == "2k"
    with pytest.raises(ApiError):
        post(world, "/api/assets/settings", {"resolution": "8k"})
    with pytest.raises(ApiError):
        post(world, "/api/assets/settings", {"token": "x"})


def test_what_the_phone_may_do():
    assert ("GET", "/api/assets") in phone.PHONE_ROUTES and ("GET", "/api/assets/settings") in phone.PHONE_ROUTES
    assert ("POST", "/api/assets/answer") not in phone.PHONE_ROUTES
    assert ("POST", "/api/assets/remove") not in phone.PHONE_ROUTES
    narrow = phone.PHONE_NARROW[("POST", "/api/assets/settings")]
    assert narrow({"lfs": True}) == {"lfs": True}
    with pytest.raises(phone.NarrowRefused):
        narrow({"lfs": True, "path": "/etc"})


def test_the_kind_files_carry_a_checked_assets_hint():
    from roundtable.kinds import model as kindlib

    cat = kindlib.load_all()
    assert not cat.problems
    assert cat.kinds["browser-game"].spec["assets"]["needs"]
    bad = yaml.safe_load("schema: kind@1\nid: x\nname: X\nassets: {needs: [{words: 3}]}\n")
    data, probs = kindlib.validate(bad, known_needs=set())
    assert data is None and any("assets.needs.0" in p or "each need" in str(p) for p in probs)
