"""On the owner's PC: a made-up Unreal project folder, a scripted editor and MCP server, a made-up Downloads folder.
Nothing is pressed for the owner, nothing is started for real, nothing reaches a store."""

import json
import os
import time

import pytest

from roundtable import prereq
from roundtable.assets import finder, gitrules, ledger, onpc
from roundtable.assets.model import Candidate, Need, SourceError
from roundtable.assets.sources import fab as fabmod

from .test_assets_core import zip_of

L1 = "https://www.fab.com/listings/0a1b2c3d-1111-4222-8333-444455556666"
FOREST = Candidate("fab", "0a1b2c3d-1111-4222-8333-444455556666", "Low Poly Forest Pack", L1, what="kit",
                   licence="fab-standard", engines=("unreal",), access="on_pc", author="Example Studio")


@pytest.fixture
def game(tmp_path):
    root = tmp_path / "my-game"
    proj = root / "Game"
    (proj / "Content" / "Maps").mkdir(parents=True)
    (proj / "Content" / "Maps" / "Main.umap").write_bytes(b"map")
    (proj / "MyGame.uproject").write_text('{"EngineAssociation": "5.6"}')
    return root, proj


class Recorder:
    def __init__(self):
        self.calls = []

    def __call__(self, *a):
        self.calls.append(a)


def test_finds_the_unreal_project_and_the_editor_through_prereq(game, tmp_path):
    root, proj = game
    assert onpc.find_unreal_project(root) == proj / "MyGame.uproject"
    assert onpc.find_unreal_project(tmp_path / "nothing") is None
    pd = tmp_path / "PD"
    ue = tmp_path / "Epic" / "UE_5.6"
    (ue / "Engine" / "Build").mkdir(parents=True)
    (ue / "Engine" / "Build" / "Build.version").write_text('{"MajorVersion": 5, "MinorVersion": 6}')
    exe = ue / "Engine" / "Binaries" / "Win64" / "UnrealEditor.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    dat = pd / "Epic" / "UnrealEngineLauncher" / "LauncherInstalled.dat"
    dat.parent.mkdir(parents=True)
    dat.write_text(json.dumps({"InstallationList": [{"AppName": "UE_5.6", "InstallLocation": str(ue)}]}))
    s = prereq.System(os="windows", path=[], env={"ProgramData": str(pd)}, home=tmp_path, root=tmp_path)
    ed = onpc.unreal_editor(s)
    assert ed["where"] == str(exe) and ed["version"].startswith("5.6")
    assert onpc.unreal_editor(prereq.System(os="linux", path=[], env={}, home=tmp_path, root=tmp_path)) is None


def test_open_for_owner_opens_the_editor_and_the_fab_page_and_presses_nothing(game, monkeypatch):
    root, proj = game
    monkeypatch.setattr(onpc, "unreal_editor", lambda s=None: {"where": "C:/UE_5.6/UnrealEditor.exe", "version": "5.6.0"})
    launch, browse = Recorder(), Recorder()
    o = onpc.open_for_owner(FOREST, root, launch=launch, open_url=browse)
    assert o.card == "Press Add to Project; I've opened it for you"
    assert launch.calls == [(["C:/UE_5.6/UnrealEditor.exe", str(proj / "MyGame.uproject")],)]
    assert browse.calls == [(L1,)]
    assert o.before == {"Content/Maps/Main.umap": 3} and o.project_dir == str(proj)
    assert any("Window → Fab" in s for s in o.steps)
    # already open: only the page
    launch2 = Recorder()
    onpc.open_for_owner(FOREST, root, editor_running=True, launch=launch2, open_url=Recorder())
    assert launch2.calls == []
    # no Unreal on this PC: a plain sentence with what to do
    monkeypatch.setattr(onpc, "unreal_editor", lambda s=None: None)
    with pytest.raises(SourceError, match="install it from Settings"):
        onpc.open_for_owner(FOREST, root, launch=Recorder(), open_url=Recorder())


def test_not_an_unreal_project_just_opens_the_page(tmp_path):
    browse = Recorder()
    c = Candidate("opengameart", "dungeon", "Dungeon", "https://opengameart.org/content/dungeon", access="owner_taps")
    o = onpc.open_for_owner(c, tmp_path, launch=Recorder(), open_url=browse)
    assert browse.calls == [("https://opengameart.org/content/dungeon",)] and "Already have it" in o.card
    with pytest.raises(SourceError):
        onpc.open_for_owner(Candidate("x", "1", "t", "javascript:alert(1)"), tmp_path, open_url=Recorder())


def test_files_landing_are_detected_checked_recorded_kept_out_of_git_and_away_from_models(game):
    root, proj = game
    before = onpc.content_snapshot(proj)
    looks = []

    def sleep(_):
        looks.append(1)
        if len(looks) == 1:   # the owner pressed Add to Project: the pack arrives
            d = proj / "Content" / "LowPolyForest" / "Meshes"
            d.mkdir(parents=True)
            (d / "SM_Tree.uasset").write_bytes(b"t" * 100)
            (proj / "Content" / "LowPolyForest" / "M_Bark.uasset").write_bytes(b"m" * 50)

    clock = iter(range(1000))
    new = onpc.wait_for_arrival(proj, before, poll=1, sleep=sleep, clock=lambda: next(clock), timeout=50)
    assert new == ["Content/LowPolyForest"]

    def mcp(tool, args):
        assert tool == "list_assets" and args["path"] == "/Game/LowPolyForest"
        return "/Game/LowPolyForest/Meshes/SM_Tree\n/Game/LowPolyForest/M_Bark\n"

    ok, lines = onpc.check_in_editor(mcp, new)
    assert ok is True and lines == ["/Game/LowPolyForest: 2 assets in the editor"]
    assert onpc.check_in_editor(None, new)[0] is None
    assert onpc.check_in_editor(lambda t, a: (_ for _ in ()).throw(ConnectionError()), new)[0] is None

    # the Fab licence: asked first when the repository may be public
    with pytest.raises(finder.NeedsOwner):
        onpc.record_unreal(root, proj, FOREST, Need("forest"), new)
    e = onpc.record_unreal(root, proj, FOREST, Need("forest", public_repo=False), new)
    assert e.got_by == "owner on Fab" and e.licence == "fab-standard" and e.folder == ""
    assert e.content_paths == ["Game/Content/LowPolyForest"]
    assert sorted(f["path"] for f in e.files) == ["Game/Content/LowPolyForest/M_Bark.uasset",
                                                   "Game/Content/LowPolyForest/Meshes/SM_Tree.uasset"]
    assert all(len(f["sha256"]) == 64 for f in e.files)
    assert not e.public_repo_ok and not e.model_input_ok
    # recorded, ignored by git, never sent to a model, builders told
    assert [x.id for x in ledger.read(root)] == ["fab/0a1b2c3d-1111-4222-8333-444455556666"]
    assert ledger.store_only_folders(root) == ["Game/Content/LowPolyForest"]
    assert "Game/Content/LowPolyForest" in gitrules.plan(root, public_repo=False).ignore
    ok, why = ledger.may_send_to_model(root, "Game/Content/LowPolyForest/Meshes/SM_Tree.uasset")
    assert ok is False and "Low Poly Forest Pack" in why
    assert ledger.may_send_to_model(root, "Game/Content/Maps/Main.umap") == (True, "")
    brief = "\n".join(ledger.brief_lines(root))
    assert "Low Poly Forest Pack" in brief and "never send its files to a model" in brief


def test_nothing_arrived_is_a_plain_sentence_and_a_timeout_is_empty(game):
    root, proj = game
    with pytest.raises(SourceError, match="press Add to Project"):
        onpc.record_unreal(root, proj, FOREST, Need("forest", public_repo=False), [])
    clock = iter(range(100))
    assert onpc.wait_for_arrival(proj, onpc.content_snapshot(proj), sleep=lambda _: None,
                                 clock=lambda: next(clock), timeout=10) == []


def test_a_noai_listing_is_never_sent_to_a_model_even_under_a_cc_licence(game):
    root, proj = game
    (proj / "Content" / "Rocks").mkdir()
    (proj / "Content" / "Rocks" / "R.uasset").write_bytes(b"r")
    c = Candidate("fab", "rocks", "Rocks", L1, licence="cc-by-4.0", extra={"no_ai": True})
    e = onpc.record_unreal(root, proj, c, Need("rocks"), ["Content/Rocks"])
    assert e.public_repo_ok and not e.model_input_ok


def test_the_owners_download_is_found_and_taken_in(tmp_path):
    dl = tmp_path / "Downloads"
    dl.mkdir()
    since = time.time() - 5
    old = dl / "dungeon_tileset.zip"
    old.write_bytes(zip_of({"x.png": b"old"}))
    os.utime(old, (since - 100, since - 100))
    (dl / "dungeon_tileset (1).zip.crdownload").write_bytes(b"partial")
    good = dl / "dungeon_tileset (1).zip"
    good.write_bytes(zip_of({"dungeon/tiles.png": b"png", "dungeon/LICENSE.txt": b"CC0"}))
    (dl / "holiday.jpg").write_bytes(b"not it")
    c = Candidate("opengameart", "dungeon-tileset", "Dungeon Tileset", "https://opengameart.org/content/dungeon-tileset",
                  access="owner_taps")
    assert onpc.find_download(dl, c, since) == good
    assert onpc.find_download(dl, Candidate("x", "zzz", "Spaceship", "https://x.test"), since) is None
    root = tmp_path / "game"
    with pytest.raises(finder.NeedsOwner):            # the licence wasn't known: the owner is asked
        onpc.take_in_download(root, c, Need("dungeon"), dl, since)
    e = onpc.take_in_download(root, c, Need("dungeon"), dl, since, licence="cc0")
    assert e.got_by == "owner download" and e.licence == "cc0"
    assert sorted(f["path"] for f in e.files) == ["assets/third_party/opengameart/dungeon-tileset/LICENSE.txt",
                                                  "assets/third_party/opengameart/dungeon-tileset/tiles.png"]
    assert e.licence_text_file.endswith("LICENSE.txt")
    with pytest.raises(SourceError, match="couldn't find"):
        onpc.take_in_download(root, c, Need("dungeon"), dl, time.time() + 100)


def test_a_fab_download_for_another_engine_is_recorded_under_the_fab_licence(tmp_path):
    dl = tmp_path / "Downloads"
    dl.mkdir()
    (dl / "Low_Poly_Forest_Pack_fbx.zip").write_bytes(zip_of({"Tree.fbx": b"fbx"}))
    c = Candidate("fab", "forest", "Low Poly Forest Pack", L1, licence="unknown", access="on_pc")
    e = onpc.take_in_download(tmp_path / "g", c, Need("forest", public_repo=False), dl, 0)
    assert e.got_by == "owner on Fab" and e.licence == "fab-standard" and not e.model_input_ok


def test_downloads_folder():
    s = prereq.System(os="windows", path=[], env={"USERPROFILE": "C:/Users/someone"}, home=prereq.Path("/h"))
    assert onpc.downloads_folder(s).as_posix() == "C:/Users/someone/Downloads"
    s = prereq.System(os="linux", path=[], env={}, home=prereq.Path("/home/someone"))
    assert onpc.downloads_folder(s).as_posix() == "/home/someone/Downloads"


def test_the_launchers_folder_gives_the_owners_library_and_the_finder_offers_it_first(tmp_path, monkeypatch):
    vault = tmp_path / "VaultCache"
    (vault / "LowPolyForestV1").mkdir(parents=True)
    (vault / "LowPolyForestV1" / "manifest.json").write_text('{"Title": "Low Poly Forest <i>Pack</i>"}')
    (vault / "Medieval_Castle").mkdir()
    rows = onpc.library_from_vault([vault, tmp_path / "missing"])
    assert [r["title"] for r in rows] == ["Low Poly Forest Pack", "Medieval Castle"]
    s = prereq.System(os="windows", path=[], env={"ProgramData": "D:/PD"}, home=tmp_path)
    assert onpc.vault_cache_dirs(s)[0].as_posix() == "D:/PD/Epic/EpicGamesLauncher/VaultCache"
    target = tmp_path / "home" / "fab_library.json"
    monkeypatch.setattr(fabmod, "LIBRARY_FILE", target)
    onpc.save_library(rows)
    got = fabmod.FabSource(web=lambda q, n, o: []).search(Need("forest", engine="unreal"), 3, None)
    assert [c.title for c in got] == ["Low Poly Forest Pack"] and got[0].extra["owned"]
