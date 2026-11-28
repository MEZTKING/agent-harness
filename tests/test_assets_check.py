"""The release check on made-up projects, and the whole road on a made-up Godot game: search, use, git, check."""

import subprocess

from roundtable.assets import check, finder, gitrules, ledger
from roundtable.assets.ledger import Entry
from roundtable.assets.model import Need
from roundtable.assets.sources.godotlib import GodotLibrarySource
from roundtable.assets.sources.googlefonts import GoogleFontsSource
from roundtable.assets.sources.polyhaven import PolyHavenSource

from .test_assets_core import StandIn, fixture, godot_answers
from .test_assets_sources_free import _ph_files


def make_godot_game(tmp_path):
    root = tmp_path / "made-up-forest-game"
    root.mkdir()
    (root / "project.godot").write_text('[application]\nconfig/name="Made-up Forest"\n')
    return root


def test_the_whole_road_on_a_made_up_godot_game(tmp_path):
    root = make_godot_game(tmp_path)
    need = Need("oak forest tree", what="model", kind="godot-game", engine="godot")
    srcs = [PolyHavenSource(), GodotLibrarySource()]
    op = _ph_files()
    sl = finder.search(need, opener=op, sources=srcs)
    finder.use(root, sl.candidates[0], need, opener=op, sources=srcs)
    op = godot_answers()
    need2 = Need("dialogue", kind="godot-game", engine="godot")
    finder.use(root, finder.search(need2, opener=op, sources=srcs).candidates[0], need2, opener=op, sources=srcs)
    base = "https://api.github.com/repos/google/fonts/contents"
    raw = "https://raw.githubusercontent.com/google/fonts/main/ofl/pixelmadeup"
    op = StandIn({"https://fonts.google.com/metadata/fonts": fixture("googlefonts_list.json"),
                  f"{base}/ofl/pixelmadeup": fixture("googlefonts_contents.json"),
                  f"{raw}/PixelMadeup-Regular.ttf": b"ttf", f"{raw}/OFL.txt": b"OFL"})
    need3 = Need("pixel font", what="font", kind="godot-game")
    finder.use(root, finder.search(need3, opener=op, sources=[GoogleFontsSource()]).candidates[0], need3, opener=op,
               sources=[GoogleFontsSource()])
    assert [e.id for e in ledger.read(root)] == ["godotlib/9001", "googlefonts/pixelmadeup", "polyhaven/mossy_oak_tree"]

    subprocess.run(["git", "init", "-q", str(root)], check=True)
    gitrules.apply(root, gitrules.plan(root, public_repo=True))
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    rep = check.release_check(root, public_repo=True)
    assert rep.ok, rep.problems
    assert rep.headline() == "All 3 borrowed assets are recorded and allowed"
    assert check.proof(root, public_repo=True) == (True, check.PROOF_LINE)
    assert {e.in_git for e in ledger.read(root)} == {"yes"}


def _record(root, **kw):
    folder = f"assets/third_party/{kw.get('id', 'polyhaven/oak')}"
    e = Entry(id="polyhaven/oak", name="Oak", source="polyhaven", url="https://example.test/oak", licence="cc0",
              folder=folder, files=[{"path": f"{folder}/oak.gltf", "size": 3, "sha256": ""}])
    for k, v in kw.items():
        setattr(e, k, v)
    p = root / e.files[0]["path"] if e.files else None
    if p is not None:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"abc")
    ledger.add(root, e)
    return e


def test_an_unrecorded_file_is_found(tmp_path):
    _record(tmp_path)
    (tmp_path / "assets/third_party/stray").mkdir(parents=True)
    (tmp_path / "assets/third_party/stray/x.png").write_bytes(b"x")
    rep = check.release_check(tmp_path, git=False)
    assert [p.code for p in rep.problems] == ["unrecorded"]
    assert "assets/third_party/stray/x.png" in rep.problems[0].text and rep.problems[0].card
    assert rep.headline() == "1 thing to fix before release in the borrowed assets"


def test_unknown_nc_and_gpl_licences_stop_a_release(tmp_path):
    _record(tmp_path, licence="unknown")
    assert [p.code for p in check.release_check(tmp_path, git=False).problems] == ["unknown_licence"]
    _record(tmp_path, licence="cc-by-nc")
    p = check.release_check(tmp_path, git=False).problems
    assert [x.code for x in p] == ["refused_licence"] and "sell" in p[0].text
    _record(tmp_path, licence="gpl", licence_text_file="assets/third_party/polyhaven/oak/oak.gltf")
    assert [x.code for x in check.release_check(tmp_path, git=False).problems] == ["ask_licence"]


def test_a_missing_credit_and_a_missing_licence_file_are_found(tmp_path):
    _record(tmp_path, licence="cc-by-4.0")
    assert check.release_check(tmp_path, git=False).ok
    (tmp_path / "assets/CREDITS.md").write_text("# Credits\n")
    assert [p.code for p in check.release_check(tmp_path, git=False).problems] == ["no_credit"]
    _record(tmp_path, licence="ofl-1.1")
    assert [p.code for p in check.release_check(tmp_path, git=False).problems] == ["no_licence_file"]


def test_a_missing_file_is_found_but_a_store_asset_kept_on_the_pc_is_only_a_warning(tmp_path):
    e = _record(tmp_path)
    (tmp_path / e.files[0]["path"]).unlink()
    assert [p.code for p in check.release_check(tmp_path, git=False).problems] == ["missing"]
    ledger.remove(tmp_path, e.id)
    folder = "assets/third_party/fab/forest"
    ledger.add(tmp_path, Entry(id="fab/forest", name="Forest", source="fab", licence="fab-standard", folder=folder,
                               got_by="owner on Fab", public_repo_ok=False, model_input_ok=False,
                               files=[{"path": f"{folder}/a.uasset", "size": 1, "sha256": ""}],
                               content_paths=["Content/Forest"]))
    rep = check.release_check(tmp_path, public_repo=False, git=False)
    assert rep.ok and any("isn't on this computer" in w for w in rep.warnings)
    assert any("packed inside the game" in w for w in rep.warnings)


def test_a_store_asset_tracked_in_a_public_repository_stops_the_release(tmp_path):
    folder = "assets/third_party/fab/forest"
    (tmp_path / folder).mkdir(parents=True)
    (tmp_path / folder / "a.uasset").write_bytes(b"u")
    ledger.add(tmp_path, Entry(id="fab/forest", name="Forest", source="fab", licence="fab-standard", folder=folder,
                               got_by="owner on Fab", public_repo_ok=False, model_input_ok=False,
                               files=[{"path": f"{folder}/a.uasset", "size": 1, "sha256": ""}]))
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    rep = check.release_check(tmp_path, public_repo=True)
    assert [p.code for p in rep.problems] == ["public_store_asset"]
    assert check.proof(tmp_path, public_repo=True)[1].startswith(check.PROOF_LINE + ": no. ")
    assert check.release_check(tmp_path, public_repo=False).ok
    # the git rules take it out and the check passes again
    gitrules.apply(tmp_path, gitrules.plan(tmp_path, public_repo=True))
    subprocess.run(["git", "-C", str(tmp_path), "rm", "-rq", "--cached", folder], check=True)
    assert check.release_check(tmp_path, public_repo=True).ok


def test_a_changed_file_is_a_warning(tmp_path):
    e = _record(tmp_path)
    import hashlib

    ledger.update(tmp_path, e.id, files=[{**e.files[0], "sha256": hashlib.sha256(b"old").hexdigest()}])
    rep = check.release_check(tmp_path, git=False)
    assert rep.ok and rep.warnings == ["“Oak”: 1 file changed since it was fetched"]


def test_no_assets_is_a_pass(tmp_path):
    rep = check.release_check(tmp_path, git=False)
    assert rep.ok and rep.headline() == "No borrowed assets to check"
    assert rep.to_dict()["ok"] is True


def test_check_links_is_only_a_quiet_warning():
    e = Entry(id="a/b", name="Oak", source="a", url="https://example.test/gone")
    assert check.check_links([e], StandIn({"https://example.test/": (404, b"")}))[0].startswith("The page for")
    assert check.check_links([e], StandIn({"https://example.test/": b"ok"})) == []
