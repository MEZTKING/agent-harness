"""The record (ASSETS.json and CREDITS.md) and the git rules."""

import json
import subprocess

import pytest

from roundtable.assets import gitrules, ledger
from roundtable.assets.ledger import Entry


def _entry(id_="polyhaven/oak", name="Oak Tree", licence="cc0", source="polyhaven", size=100, files=1, **kw):
    folder = f"assets/third_party/{id_}"
    return Entry(id=id_, name=name, source=source, url=f"https://example.test/{id_}", author="Ann Example",
                 licence=licence, folder=folder, what="model",
                 files=[{"path": f"{folder}/f{i}.bin", "size": size, "sha256": "0" * 64} for i in range(files)],
                 public_repo_ok=ledger.licences.find(licence).public_repo,
                 model_input_ok=ledger.licences.find(licence).model_input, **kw)


def test_the_record_round_trips_sorted_with_a_version(tmp_path):
    ledger.add(tmp_path, _entry("polyhaven/zed", "Zed"))
    ledger.add(tmp_path, _entry("ambientcg/bark", "Bark", source="ambientcg"))
    raw = json.loads((tmp_path / "assets/ASSETS.json").read_text(encoding="utf-8"))
    assert raw["version"] == 1 and [a["id"] for a in raw["assets"]] == ["ambientcg/bark", "polyhaven/zed"]
    back = ledger.read(tmp_path)
    assert back[1] == _entry("polyhaven/zed", "Zed")
    ledger.add(tmp_path, _entry("polyhaven/zed", "Zed again"))
    assert [e.name for e in ledger.read(tmp_path)] == ["Bark", "Zed again"]
    assert ledger.update(tmp_path, "polyhaven/zed", in_git="yes", id="nope").in_git == "yes"
    assert ledger.remove(tmp_path, "ambientcg/bark") and not ledger.remove(tmp_path, "ambientcg/bark")
    assert ledger.get(tmp_path, "polyhaven/zed").name == "Zed again"


def test_a_missing_or_broken_record_reads_as_empty(tmp_path):
    assert ledger.read(tmp_path) == []
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/ASSETS.json").write_text("{not json")
    assert ledger.read(tmp_path) == []


def test_the_credits_say_who_to_credit_in_plain_words(tmp_path):
    ledger.add(tmp_path, _entry("polyhaven/oak", "Oak Tree"))
    ledger.add(tmp_path, _entry("x/rock", "Grey Rock", licence="cc-by-4.0", source="opengameart"))
    text = (tmp_path / "assets/CREDITS.md").read_text(encoding="utf-8")
    assert text.startswith("# Credits\n")
    head, rest = text.split("## Also used (no credit needed)")
    assert "## Please credit" in head
    assert "“Grey Rock” by Ann Example (CC BY 4.0), from OpenGameArt – https://example.test/x/rock" in head
    assert "“Oak Tree” by Ann Example (CC0 1.0 (public domain)), from Poly Haven" in rest
    assert ledger.credits_needed(tmp_path) == [ledger.get(tmp_path, "x/rock").credit()]


def test_the_credits_point_at_the_sound_jobs_own_list(tmp_path):
    (tmp_path / "assets/sounds").mkdir(parents=True)
    (tmp_path / "assets/sounds/CREDITS.md").write_text("x")
    ledger.write(tmp_path, [])
    text = (tmp_path / "assets/CREDITS.md").read_text(encoding="utf-8")
    assert "No ready-made assets yet." in text and "sounds/CREDITS.md" in text


def test_store_files_are_never_sent_to_a_model_or_a_cloud_builder(tmp_path):
    ledger.add(tmp_path, _entry("fab/forest", "Forest Pack", licence="fab-standard", source="fab",
                                content_paths=["Content/ForestPack"], got_by="owner on Fab"))
    ledger.add(tmp_path, _entry("polyhaven/oak", "Oak"))
    ok, why = ledger.may_send_to_model(tmp_path, "Content/ForestPack/Trees/T_Bark.uasset")
    assert not ok and "Forest Pack" in why and "name and file list" in why
    assert ledger.may_send_to_model(tmp_path, "./assets/third_party/fab/forest/f0.bin")[0] is False
    assert ledger.may_send_to_model(tmp_path, "assets/third_party/polyhaven/oak/f0.bin") == (True, "")
    assert ledger.may_send_to_model(tmp_path, "src/main.gd") == (True, "")
    assert ledger.store_only_folders(tmp_path) == ["Content/ForestPack", "assets/third_party/fab/forest"]
    lines = ledger.brief_lines(tmp_path)
    assert any("Forest Pack" in x and "never send its files to a model" in x for x in lines)


# -- git ---------------------------------------------------------------------------------------------------
BIG = gitrules.COMMIT_MAX + 1


def test_small_open_files_are_committed_and_big_ones_kept_out():
    small, big = _entry("polyhaven/oak", "Oak"), _entry("polyhaven/sky", "Sky", size=BIG)
    gp = gitrules.plan(None, [small, big], public_repo=True)
    assert gp.commit == ["assets/third_party/polyhaven/oak/f0.bin"]
    assert gp.ignore == ["assets/third_party/polyhaven/sky/f0.bin"]
    assert gp.in_git == {"polyhaven/oak": "yes", "polyhaven/sky": "no"} and gp.asks == []


def test_lfs_only_in_a_private_repository_and_only_with_the_owners_yes():
    big = _entry("polyhaven/sky", "Sky", size=BIG)
    fab = _entry("fab/forest", "Forest", licence="fab-standard", source="fab")
    gp = gitrules.plan(None, [big, fab], public_repo=False, lfs_ok=False)
    assert gp.lfs == [] and gp.asks == [gitrules.LFS_CARD]
    gp = gitrules.plan(None, [big, fab], public_repo=False, lfs_ok=True)
    assert set(gp.lfs) == {"assets/third_party/polyhaven/sky/f0.bin", "assets/third_party/fab/forest"}
    assert gp.in_git == {"fab/forest": "lfs", "polyhaven/sky": "lfs"}
    gp = gitrules.plan(None, [big, fab], public_repo=True, lfs_ok=True)  # a yes never counts in public
    assert gp.lfs == [] and "assets/third_party/fab/forest" in gp.ignore and gp.asks == []
    gp = gitrules.plan(None, [fab], public_repo=None, lfs_ok=True)  # not known = public
    assert gp.lfs == [] and gp.ignore == ["assets/third_party/fab/forest"]


def test_apply_writes_a_marked_block_and_keeps_the_owners_lines(tmp_path):
    (tmp_path / ".gitignore").write_text("node_modules/\n")
    fab = _entry("fab/forest", "Forest", licence="fab-standard", source="fab", got_by="owner on Fab")
    ledger.add(tmp_path, fab)
    gp = gitrules.plan(tmp_path, public_repo=True)
    gitrules.apply(tmp_path, gp)
    gitrules.apply(tmp_path, gp)  # twice: still one block
    text = (tmp_path / ".gitignore").read_text()
    assert text.startswith("node_modules/\n\n") and text.count(gitrules.BEGIN) == 1
    assert "/assets/third_party/fab/forest\n" in text
    readme = (tmp_path / "assets/third_party/README.md").read_text()
    assert "Forest: https://example.test/fab/forest (you get it again there" in readme
    assert ledger.get(tmp_path, "fab/forest").in_git == "no"
    gitrules.apply(tmp_path, gitrules.GitPlan())
    assert (tmp_path / ".gitignore").read_text() == "node_modules/\n"


def test_apply_for_the_owners_own_app_uses_info_exclude_and_lfs_goes_in_gitattributes(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    big = _entry("polyhaven/sky", "Sky", size=BIG)
    ledger.add(tmp_path, big)
    ledger.add(tmp_path, _entry("polyhaven/tex", "Tex", size=BIG))
    gp = gitrules.plan(tmp_path, public_repo=True)
    gitrules.apply(tmp_path, gp, own_app=True)
    assert not (tmp_path / ".gitignore").exists()
    assert "/assets/third_party/polyhaven/sky/f0.bin" in (tmp_path / ".git/info/exclude").read_text()
    gp = gitrules.plan(tmp_path, public_repo=False, lfs_ok=True)
    gitrules.apply(tmp_path, gp, own_app=True)
    attrs = (tmp_path / ".gitattributes").read_text()
    assert "assets/third_party/polyhaven/sky/f0.bin filter=lfs diff=lfs merge=lfs -text" in attrs
    assert ledger.get(tmp_path, "polyhaven/sky").in_git == "lfs"


def test_a_store_asset_tracked_in_a_public_repository_is_refused():
    fab = _entry("fab/forest", "Forest", licence="fab-standard", source="fab")
    tracked = {"assets/third_party/fab/forest/f0.bin", "README.md"}
    out = gitrules.public_refusals([fab], tracked, public_repo=True)
    assert len(out) == 1 and "never allows its files in a public repository" in out[0] and "Tap Fix" in out[0]
    assert gitrules.public_refusals([fab], tracked, public_repo=None)  # not known = public
    assert gitrules.public_refusals([fab], tracked, public_repo=False) == []
    assert gitrules.public_refusals([_entry()], {"assets/third_party/polyhaven/oak/f0.bin"}, True) == []


def test_tracked_asks_git_and_says_none_outside_a_repository(tmp_path):
    assert gitrules.tracked(tmp_path) is None
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "a.txt").write_text("a")
    subprocess.run(["git", "-C", str(tmp_path), "add", "a.txt"], check=True)
    assert gitrules.tracked(tmp_path) == {"a.txt"}


@pytest.mark.parametrize("bad", [{"id": ""}, {"name": "x"}, 5])
def test_rows_without_an_id_are_skipped(tmp_path, bad):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/ASSETS.json").write_text(json.dumps({"assets": [bad, {"id": "a/b", "name": "B", "source": "a"}]}))
    assert [e.id for e in ledger.read(tmp_path)] == ["a/b"]
