"""1.6.0 put together: the hook-ups between the asset finder's pieces, VoiceStudio first, the phone's routes and
command table, the translation's price and top-up, and the asset thumbnails. Made-up projects, stand-in web, no
network, nothing spent."""

from __future__ import annotations

import io
import json
import os
import re
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from roundtable import phone, remote
from roundtable.assets import finder, ledger, onpc, previews
from roundtable.assets.model import Candidate, Need, SourceError
from roundtable.harness import assetstage, onlymodels
from roundtable.harness import projectsettings as ps
from roundtable.harness.assetstage import AssetStage

from .assetfakes import FreeShelf, godot_project
from .test_assets_core import zip_of

ROOT = Path(__file__).resolve().parents[1]
PC = {}  # an environment that says "on the owner's PC"
L1 = "https://www.fab.com/listings/0a1b2c3d-1111-4222-8333-444455556666"
FOREST = Candidate("fab", "0a1b2c3d-1111-4222-8333-444455556666", "Low Poly Forest Pack", L1, what="kit",
                   licence="fab-standard", engines=("unreal",), access="on_pc")


def picture(fmt="JPEG", size=(40, 30), exif=True) -> bytes:
    from PIL import Image

    im = Image.new("RGB", size, (30, 120, 60))
    buf = io.BytesIO()
    kw = {}
    if exif and fmt == "JPEG":
        ex = Image.Exif()
        ex[0x010E] = "secret words in the picture"
        ex[0x013B] = "Someone Private"
        kw["exif"] = ex.tobytes()
    im.save(buf, fmt, **kw)
    return buf.getvalue()


class Web:
    """Stand-in https: each address answers with what the test put there; every request is kept."""

    def __init__(self, pages=None):
        self.pages, self.asked = dict(pages or {}), []

    def __call__(self, method, url, headers, data):
        self.asked.append(url)
        if url not in self.pages:
            return 404, b""
        return 200, self.pages[url]


# -- "Already have it" on the PC (onpc.after_have_it) ------------------------------------------------------------
def test_already_have_it_waits_for_the_pc_on_the_phone_or_in_the_cloud(tmp_path):
    got = onpc.after_have_it(tmp_path, FOREST, Need("forest"), env={"ROUNDTABLE_ON_PHONE": "1"})
    assert got["state"] == "waiting_pc" and "your PC" in got["text"]
    assert onpc.after_have_it(tmp_path, FOREST, Need("forest"), env={"CLAUDE_CODE_REMOTE": "1"})["state"] == "waiting_pc"


def test_already_have_it_takes_the_owners_download(tmp_path):
    home = tmp_path / "home"
    dl = home / "Downloads"
    dl.mkdir(parents=True)
    (dl / "dungeon_tileset.zip").write_bytes(zip_of({"dungeon/tiles.png": b"png", "dungeon/LICENSE.txt": b"CC0"}))
    c = Candidate("opengameart", "dungeon-tileset", "Dungeon Tileset", "https://opengameart.org/content/dungeon-tileset",
                  licence="cc0", access="owner_taps")
    system = SimpleNamespace(os="linux", env={}, home=home)
    got = onpc.after_have_it(tmp_path / "game", c, Need("dungeon"), system=system, env=PC, since=time.time() - 60)
    assert got["state"] == "added" and got["entry"] == "opengameart/dungeon-tileset"
    assert got["text"].startswith("Added: Dungeon Tileset") and "from your Downloads" in got["text"]
    # nothing saved yet: it says what to do next
    none = onpc.after_have_it(tmp_path / "g2", Candidate("itch", "x", "Spaceship", "https://itch.io/x"), Need("ship"),
                              system=system, env=PC)
    assert none["state"] == "waiting_pc" and "Downloads" in none["text"]


def test_already_have_it_for_fab_opens_unreal_and_the_page_and_the_owner_presses_add_to_project(tmp_path, monkeypatch):
    root = tmp_path / "my-game"
    proj = root / "Game"
    (proj / "Content" / "Maps").mkdir(parents=True)
    (proj / "Content" / "Maps" / "Main.umap").write_bytes(b"map")
    (proj / "MyGame.uproject").write_text('{"EngineAssociation": "5.6"}')
    monkeypatch.setattr(onpc, "unreal_editor", lambda s=None: {"where": "C:/UE/UnrealEditor.exe", "version": "5.6.0"})
    launched, opened, done = [], [], []

    def owner_presses_add_to_project(url):  # the owner, not an agent: the files land in Content/
        opened.append(url)
        kit = proj / "Content" / "LowPolyForest"
        kit.mkdir()
        (kit / "Tree.uasset").write_bytes(b"tree")

    got = onpc.after_have_it(root, FOREST, Need("forest", public_repo=False), env=PC, launch=launched.append,
                             open_url=owner_presses_add_to_project, background=False, poll=0.01, on_done=done.append)
    assert got["state"] == "waiting_pc" and got["text"] == "Press Add to Project; I've opened it for you"
    assert launched == [["C:/UE/UnrealEditor.exe", str(proj / "MyGame.uproject")]] and opened == [L1]
    assert done and done[0]["state"] == "added" and done[0]["entry"] == FOREST.key
    e = ledger.get(root, FOREST.key)
    assert e.content_paths == ["Game/Content/LowPolyForest"] and not e.model_input_ok and not e.public_repo_ok


def test_the_tap_hands_the_pc_side_the_open_time_and_hears_when_it_is_done(tmp_path, monkeypatch):
    from .assetfakes import StoreShelf

    orch, *_ = godot_project(tmp_path, monkeypatch, sources=[StoreShelf()])
    orch.run()
    root = orch.project.root
    seen = {}

    class OnPc:
        @staticmethod
        def after_have_it(r, cand, need, *, since=None, on_done=None):
            seen["since"] = since
            folder = Path(r) / "assets" / "third_party" / cand.source / cand.id
            folder.mkdir(parents=True)
            (folder / "kit.uasset").write_bytes(b"made-up")
            ent = ledger.Entry(id=cand.key, name=cand.title, source=cand.source, licence="fab-standard",
                               got_by="owner on Fab", folder=f"assets/third_party/{cand.source}/{cand.id}",
                               public_repo_ok=False, model_input_ok=False)
            ledger.add(r, ent)
            on_done({"state": "added", "entry": ent.id, "text": "Added."})
            return {"state": "waiting_pc", "text": "Press Add to Project; I've opened it for you"}

    monkeypatch.setattr(assetstage, "_onpc", lambda: OnPc)
    assert orch.asset_answer("A1", "open")["ok"]
    got = orch.asset_answer("A1", "have_it")
    assert got["reply"].startswith("Press Add to Project") and isinstance(seen["since"], float)
    assert assetstage.offer(root, "A1")["state"] == "added"  # the job's end reached the offer
    assert any("ready-made" in t.tags for t in orch.project.tasks())


# -- the finder's words, the ledger's names, what may go to a model ---------------------------------------------
def test_a_store_whose_price_isnt_known_says_where_to_see_it():
    c = Candidate("itch", "x", "Space Kit", "https://itch.io/x", access="owner_taps", extra={"price_unknown": True})
    card = finder.card(c, Need("space"))
    assert card["price"] == "Price: see itch.io" and "price on itch.io" in finder._why(c, Need("space"))
    for sid, name in (("mixamo", "Mixamo"), ("opengameart", "OpenGameArt"), ("blenderext", "Blender Extensions")):
        assert ledger.SOURCE_NAMES[sid] == name


def test_a_file_whose_licence_forbids_ai_is_never_attached_or_read_into_a_model(tmp_path):
    from roundtable import attachments
    from roundtable.harness.tools import ToolError, Workspace

    folder = tmp_path / "assets" / "third_party" / "mixamo" / "run"
    folder.mkdir(parents=True)
    (folder / "Run.fbx").write_text("made-up animation")
    (tmp_path / "game.gd").write_text("extends Node\n")
    ledger.add(tmp_path, ledger.Entry(id="mixamo/run", name="Running", source="mixamo", licence="mixamo",
                                      folder="assets/third_party/mixamo/run", model_input_ok=False))
    with pytest.raises(attachments.AttachmentError, match="doesn't allow sending it"):
        attachments.inside(tmp_path, "assets/third_party/mixamo/run/Run.fbx")
    assert attachments.inside(tmp_path, "game.gd").name == "game.gd"
    ws = Workspace(tmp_path, allow_shell=False)
    with pytest.raises(ToolError, match="doesn't allow"):
        ws.read_file({"path": "assets/third_party/mixamo/run/Run.fbx"})
    assert "extends Node" in ws.read_file({"path": "game.gd"})


def test_every_source_page_is_on_the_hosts_list_and_the_phone_has_the_same_list():
    from roundtable.assets.sources import all_sources
    from urllib.parse import urlsplit

    for s in all_sources():
        for host in [*(getattr(s, "domains", None) or ()), urlsplit(s.home).hostname or ""]:
            assert assetstage.allowed_link(f"https://{host}/x"), f"{s.id}: {host} isn't in assetstage.HOSTS"
    kt = (ROOT / "mobile/app/src/main/java/com/meztking/roundtable/data/Chat.kt").read_text(encoding="utf-8")
    block = kt[kt.index("val HOSTS = listOf("):]
    block = block[:block.index(")")]
    assert re.findall(r'"([^"]+)"', block) == list(assetstage.HOSTS)


def test_settings_assets_has_the_key_forms_and_the_keys_load_at_start():
    from roundtable import desktop
    from roundtable.ui import assetsapi

    assert {"SKETCHFAB_API_TOKEN", "FREESOUND_API_KEY"} <= set(desktop.KNOWN_KEYS)
    assert "Connect Sketchfab" in assetsapi.KEY_WORDS["sketchfab"]
    assert "not for sale" in assetsapi.KEY_WORDS["freesound"]
    js = (ROOT / "src/roundtable/ui/static/assets.js").read_text(encoding="utf-8")
    assert "/api/setup/keys" in js and "keyForm(x, reload)" in js


def test_the_web_search_sources_use_the_owners_settings_and_count_in_the_project(tmp_path, monkeypatch):
    from roundtable.assets.sources import cards
    from roundtable.harness import websearch

    seen = {}

    def fake(query, n, s, opener=None):
        seen["s"] = s
        return None, [], []

    monkeypatch.setattr(websearch, "search", fake)
    mine = websearch.clean_settings({"engine": "duckduckgo"})
    with cards.searching(mine, tmp_path):
        cards.web_search("forest kit", 3)
    assert seen["s"] is mine and websearch.today_counts(tmp_path)["searches"] == 1
    cards.web_search("forest kit", 3)  # outside an asset search: the defaults, nothing counted
    assert seen["s"]["engine"] == websearch.DEFAULTS["engine"] and websearch.today_counts(tmp_path)["searches"] == 1


def test_the_asset_data_ships_with_the_package():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"assets/data/*.json"' in text
    assert (ROOT / "src/roundtable/assets/data/kenney_packs.json").is_file()


# -- the phone ----------------------------------------------------------------------------------------------------
def test_the_phone_may_read_the_sound_service_and_an_assets_bigger_view():
    assert ("GET", "/api/sounds/service") in phone.PHONE_ROUTES
    assert ("GET", "/api/assets/preview") in phone.PHONE_ROUTES
    assert ("POST", "/api/sounds/service") not in phone.PHONE_ROUTES
    src = (ROOT / "src/roundtable/onphone.py").read_text(encoding="utf-8")
    serve = src[src.index("def serve_local"):]
    assert 'os.environ.setdefault("ROUNDTABLE_ON_PHONE", "1")' in serve[:600]


def test_models_from_the_phone_keeps_the_project_to_one_model(tmp_path):
    orch = SimpleNamespace(project=SimpleNamespace(root=tmp_path))
    cfg = SimpleNamespace(providers={"deepseek": {"type": "openai_compat"}}, profiles={}, _instances={})
    (tmp_path / ".harness").mkdir()
    assert remote.models_command(orch, cfg, {"text": "only deepseek/deepseek-v4-flash"}).startswith("Done: only")
    assert onlymodels.chosen(ps.load(tmp_path).values) == ["deepseek/deepseek-v4-flash"]
    assert "isn't set up" in remote.models_command(orch, cfg, {"text": "only nowhere/x"})
    assert remote.models_command(orch, cfg, {"text": "any"}).startswith("Done: any")
    assert onlymodels.chosen(ps.load(tmp_path).values) == []
    assert "voicestudio" in onlymodels.SOUND_TYPES


# -- VoiceStudio first, when it answers -----------------------------------------------------------------------------
class SoundApp:
    def __init__(self, path):
        self.path = path

    def cfg(self):
        from roundtable.harness.config import load_config

        return load_config(self.path)


@pytest.fixture
def sound_app(tmp_path, monkeypatch):
    from roundtable.ui import soundapi

    hy = tmp_path / "harness.yaml"
    hy.write_text(json.dumps({"providers": {"a": {"type": "scripted"}},
                              "roles": {"orchestrator": {"model": "a/x"}, "coder": {"model": "a/x"},
                                        "reviewer": {"model": "a/x"}}}), encoding="utf-8")
    monkeypatch.setattr(soundapi, "_here", lambda: "pc")
    return SoundApp(hy), soundapi


def _sound(app):
    from roundtable.harness.config import load_custom

    return load_custom(Path(app.path)).get("sound") or {}


def test_voicestudio_becomes_first_when_it_answers_and_elevenlabs_stays_behind(sound_app):
    app, soundapi = sound_app
    assert not soundapi.adopt_voicestudio(app, {"ok": False})  # not running: nothing changes
    assert _sound(app) == {}
    soundapi._write_services(Path(app.path), ["elevenlabs_sound"])  # the old default (1.5.0's pick)
    assert soundapi.adopt_voicestudio(app, {"ok": True})
    assert _sound(app)["services"] == ["voicestudio", "elevenlabs_sound"]
    assert soundapi._services(app.cfg()) == ["voicestudio", "elevenlabs_sound"]
    soundapi._write_services(Path(app.path), ["elevenlabs_sound"])  # done once: undoing it in Settings sticks
    assert not soundapi.adopt_voicestudio(app, {"ok": True})


def test_the_owners_own_sound_choice_is_kept(sound_app):
    app, soundapi = sound_app
    soundapi._write_services(Path(app.path), ["stable_audio"])
    assert not soundapi.adopt_voicestudio(app, {"ok": True})
    assert _sound(app)["services"] == ["stable_audio"]


def test_voicestudio_isnt_made_first_away_from_the_pc(sound_app, monkeypatch):
    app, soundapi = sound_app
    monkeypatch.setattr(soundapi, "_here", lambda: "phone")
    assert not soundapi.adopt_voicestudio(app, {"ok": True})


# -- the translation: the real price and only what is missing ---------------------------------------------------
def test_the_table_price_counts_what_each_call_really_sends(tmp_path):
    import math

    from roundtable import translate as tr
    from roundtable.providers.base import Usage

    from roundtable.harness.config import parse_config

    flash = "deepseek/deepseek-v4-flash"  # the model of the real run, at its catalogue price
    cfg = parse_config({"providers": {"deepseek": {"type": "scripted"}},
                        "roles": {r: {"model": flash} for r in ("orchestrator", "coder", "reviewer")}})
    s = tr.english()
    chars, b = sum(map(len, s)), math.ceil(len(s) / tr.BATCH)
    old = cfg.cost(tr.model_for(cfg), Usage(input_tokens=int((b * (len(tr.SYSTEM) + 400) + chars) / 3.5) + 4 * len(s),
                                            output_tokens=int(chars * 1.33 / 3) + 10 * len(s)))
    langs = ("ar", "zh-Hans", "es", "fr", "de", "pt", "ja", "ko", "hi", "ru", "tr")
    total = sum(tr.table_price(cfg, s, lang)["usd"] for lang in langs)
    # At 1.6.0 the old guess said about 55 cents and the real run cost 95: about 1.73 times. The English table
    # grows with every release, so the ratio is checked, not the amounts.
    assert 1.55 < total / (11 * old) < 1.95
    assert tr.table_price(cfg, s, "hi")["usd"] > tr.table_price(cfg, s, "es")["usd"]


def test_running_a_language_again_sends_only_the_missing_sentences(tmp_path, monkeypatch):
    from roundtable import translate as tr
    from roundtable import words as W

    from .test_translate import TableBrain, _cfg

    monkeypatch.setattr(W, "data_lang_dir", lambda: tmp_path / "lang")
    sentences = ["Done", "Approve the plan", "{n} tasks left", "Hello {name}"]
    monkeypatch.setattr(tr, "english", lambda: list(sentences))
    monkeypatch.setattr(W, "STATIC_LANG", tmp_path / "static")
    (tmp_path / "static").mkdir()
    (tmp_path / "static" / "x-made.json").write_text(json.dumps({"@meta": {"by": "model"}, "Done": "MADE:Done",
                                                                "Approve the plan": "Approve the plan"}), encoding="utf-8")
    assert tr.missing("x-made") == ["Approve the plan", "{n} tasks left", "Hello {name}"]  # the English one is missing
    brain = TableBrain()
    cfg = _cfg(brain)
    assert tr.table(cfg, "x-made")["price"]["sentences"] == 3  # priced on what is missing only
    r = tr.table(cfg, "x-made", confirm=True, log=lambda s: None)
    assert brain.calls == 1 and set(r["table"]) - {"@meta"} == {"Approve the plan", "{n} tasks left", "Hello {name}"}
    out = tr.save_table(tmp_path / "static" / "x-made.json", r["table"])
    kept = json.loads(out.read_text(encoding="utf-8"))
    assert kept["Done"] == "MADE:Done" and kept["Hello {name}"] == "AR:Hello {name}"  # a top-up drops nothing
    assert tr.missing("x-made") == []
    assert set(tr.table(cfg, "x-made", confirm=True, log=lambda s: None)["table"]) == {"@meta"} and brain.calls == 1


# -- thumbnails and the bigger view -----------------------------------------------------------------------------------
def test_a_picture_is_fetched_once_capped_cleaned_and_kept(tmp_path):
    from PIL import Image

    url = "https://cdn.polyhaven.com/a/rock.jpg"
    web = Web({url: picture()})
    c = Candidate("polyhaven", "rock", "Mossy Rock", "https://polyhaven.com/a/rock", preview=url, licence="cc0",
                  extra={"previews": ["https://elsewhere.example/x.png", "http://polyhaven.com/plain.png"]})
    assert previews.addresses(c) == [url]  # only https on a source's own site
    assert previews.fetch(tmp_path, c, web) == ["1.webp"]
    assert previews.fetch(tmp_path, c, web) == ["1.webp"] and web.asked == [url]  # once
    thumb = previews.thumb_url(tmp_path, c.key)
    assert thumb.startswith("data:image/webp;base64,")
    import base64

    raw = base64.b64decode(thumb.split(",", 1)[1])
    with Image.open(io.BytesIO(raw)) as im:
        assert not im.getexif() and im.format == "WEBP"
    assert b"secret words" not in raw and b"Someone Private" not in raw


def test_a_picture_too_big_or_not_a_picture_is_left_out(tmp_path):
    big, odd = "https://polyhaven.com/big.png", "https://polyhaven.com/odd.png"
    web = Web({big: b"\x89PNG" + b"0" * (previews.MAX_BYTES + 10), odd: b"<html>not a picture</html>"})
    c = Candidate("polyhaven", "x", "X", "https://polyhaven.com/a/x", preview=big, extra={"previews": [odd]})
    assert previews.fetch(tmp_path, c, web) == [] and previews.thumb_url(tmp_path, c.key) == ""
    many = Candidate("polyhaven", "m", "M", "https://polyhaven.com/a/m",
                     extra={"previews": [f"https://polyhaven.com/{i}.jpg" for i in range(10)]})
    assert len(previews.addresses(many)) == previews.MAX_PICTURES


def test_a_store_the_owner_gets_by_hand_shows_its_letters_and_where_to_see_pictures(tmp_path):
    web = Web({"https://media.fab.com/x.jpg": picture()})
    c = Candidate("fab", "kit", "Big Forest Kit", "https://www.fab.com/listings/kit", preview="https://media.fab.com/x.jpg",
                  access="on_pc")
    assert previews.addresses(c) == [] and previews.fetch(tmp_path, c, web) == [] and web.asked == []
    assert previews.see_on(c, "Fab") == "See pictures on Fab" and previews.initials(c.title) == "BF"
    browser = Candidate("fab", "kit", "Big Forest Kit", c.url, preview="https://media.fab.com/x.jpg", access="on_pc",
                        extra={"found_by": "your browser"})
    assert previews.addresses(browser) == ["https://media.fab.com/x.jpg"]


def test_the_bigger_views_facts_are_only_what_the_source_said():
    c = Candidate("sketchfab", "u1", "Rock", "https://sketchfab.com/3d-models/u1", size=4_400_000, rating=4.5,
                  extra={"details": {"polys": 12400, "formats": ["GLB", "GLTF"]}})
    rows = {r["label"]: r["text"] for r in previews.details(c, {"price": "Free", "licence": "Credit the maker",
                                                                 "why": "It matches rock."})}
    assert rows["Polygons"] == "12,400" and rows["Formats"] == "GLB, GLTF" and rows["Size"] == "4.2 MB"
    assert rows["Rating"] == "4.5 of 5" and rows["Price"] == "Free" and "Resolution" not in rows


class PicShelf(FreeShelf):
    def search(self, need, n, opener=None):
        out = super().search(need, n, opener)
        for c in out:
            c.preview = f"https://github.com/madeup/{c.id}.jpg"
            c.extra["previews"] = [f"https://github.com/madeup/{c.id}-2.jpg"]
        return out


def test_cards_the_list_the_ideas_and_the_bigger_view_carry_the_pcs_own_pictures(tmp_path, monkeypatch):
    from roundtable import asks

    shelf = PicShelf()
    orch, *_ = godot_project(tmp_path, monkeypatch, sources=[shelf])
    web = Web({"https://github.com/madeup/forest-tiles.jpg": picture(),
               "https://github.com/madeup/forest-tiles-2.jpg": picture("PNG", (50, 50))})
    monkeypatch.setattr(AssetStage, "asset_opener", web)
    orch.run()
    root = orch.project.root
    o = assetstage.offer(root, "A1")
    assert o["thumb"].startswith("data:image/webp;base64,")
    assert "https://github.com/madeup/forest-tiles-2.jpg" not in web.asked  # before the plan: the thumbnail only
    card = assetstage.card_of(o, "asset-x")
    assert card["asset"]["thumb"] == o["thumb"] and card["asset"]["picture"] == "" and card["asset"]["initials"] == "FT"
    view = assetstage.preview_of(root, o, web)
    assert len(view["pictures"]) == 2 and all(p.startswith("data:image/webp;base64,") for p in view["pictures"])
    assert any(d["label"] == "Licence" for d in view["details"]) and view["see_on"] == ""
    # the plan's idea that would use it carries the same face
    a = asks._with_asset(orch, {"id": "idea:x"}, {"id": "I9", "asset": "A1"})
    assert a["asset"]["thumb"] == o["thumb"] and a["asset"]["title"] == "Forest Tiles"
    assert asks._with_asset(orch, {"id": "idea:y"}, {"id": "I8"}) == {"id": "idea:y"}


def test_the_desktop_never_loads_a_picture_from_elsewhere():
    src = (ROOT / "src/roundtable/ui/server.py").read_text(encoding="utf-8")
    assert "img-src 'self' data:;" in src
    js = (ROOT / "src/roundtable/ui/static/assets.js").read_text(encoding="utf-8")
    assert 'startsWith("data:image/")' in js and "referrerpolicy" not in js
