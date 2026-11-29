"""The art checker (harness/visualreview.py, 1.7.7): a model that can see, a checklist, findings in plain words.

A scripted vision provider answers; no network, no keys, nothing spent.
"""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

PIL = pytest.importorskip("PIL")
from PIL import Image  # noqa: E402

from roundtable import officeart  # noqa: E402
from roundtable.harness import visualreview as vr  # noqa: E402
from roundtable.harness.config import ModelRef, parse_config  # noqa: E402
from roundtable.providers.base import ProviderError, Usage  # noqa: E402
from roundtable.providers.scripted import ScriptedProvider, reply  # noqa: E402

from .test_officeart import FakeRD  # noqa: E402


def png(w=40, h=30, colour=(30, 30, 60)) -> bytes:
    b = io.BytesIO()
    Image.new("RGBA", (w, h), colour + (255,)).save(b, "PNG")
    return b.getvalue()


RAW = {"providers": {"eye": {"type": "scripted"}, "eye2": {"type": "scripted"}},
       "roles": {"art_critic": {"model": "eye/critic", "fallback": ["eye2/critic"], "options": {"effort": "medium"}}},
       "pricing": {"eye/critic": {"input": 4, "output": 20}, "eye2/critic": {"input": 4, "output": 20}}}


def conf(raw):
    raw = json.loads(json.dumps(raw))
    first = next(iter(raw["providers"]))
    raw["roles"].setdefault("orchestrator", {"model": f"{first}/plan"})
    raw["roles"].setdefault("reviewer", {"model": f"{first}/check"})
    return parse_config(raw)


def setup(answers, raw=None, second=None):
    cfg = conf(raw or RAW)
    seen = []
    queue = list(answers)

    def brain(model, system, messages, tools):
        seen.append({"model": model, "system": system, "messages": messages, "tools": [t.name for t in tools]})
        a = queue.pop(0) if queue else passed()
        return a

    cfg.register("eye", ScriptedProvider("eye", brain))
    cfg.register("eye2", ScriptedProvider("eye2", second or brain))
    return cfg, seen


def passed():
    return reply(calls=[("submit_review", {"ok": True, "summary": "It all looks right.", "findings": []})])


def flagged(*findings):
    return reply(calls=[("submit_review", {"ok": False, "summary": "Some things are off.", "findings": list(findings)})])


def test_the_request_carries_the_checklist_and_the_pictures(tmp_path):
    cfg, seen = setup([passed()])
    pic = tmp_path / "room.png"
    pic.write_bytes(png())
    res = vr.review([("the room", pic)], "office_room", "A pixel-art office.", cfg)
    assert res["looked"] and res["ok"] is True and res["model"] == "eye/critic"
    content = seen[0]["messages"][0]["content"]
    text = content[0]["text"]
    for item in vr.checklist("office_room")["items"]:  # every line of the checklist goes in the request
        assert item["check"] in text
    assert "A pixel-art office." in text and "Picture 1: the room" in text
    assert any(b.get("type") == "image" for b in content)
    assert seen[0]["tools"] == ["submit_review"]
    assert res["cost_usd"] > 0 and "nothing wrong" in res["words"]


def test_every_checklist_loads_with_its_lines():
    names = set(vr.checklists())
    assert {"office_room", "app_screen", "game_screen", "look"} <= names
    room = " ".join(i["check"] for i in vr.checklist("office_room")["items"])
    for words in ("same person", "doubled", "screen faces the person", "behind", "cut off", "loop"):
        assert words in room


def test_findings_come_back_plain_and_a_minor_note_doesnt_hold_it_up(tmp_path):
    cfg, _ = setup([flagged({"what": "The second desk's screen faces you.", "where": "top row, middle",
                             "severity": "serious", "piece": "desk", "fix": "Turn the screen to face the person."},
                            {"what": "The plant is a bit dark.", "where": "right", "severity": "minor",
                             "piece": "not-a-piece"})])
    res = vr.review([png()], "office_room", "", cfg, pieces={"desk", "plant"})
    assert res["ok"] is False and len(res["findings"]) == 2
    assert res["findings"][0]["piece"] == "desk" and "piece" not in res["findings"][1]  # only pieces it was told
    cfg, _ = setup([flagged({"what": "The plant is a bit dark.", "where": "right", "severity": "minor"})])
    assert vr.review([png()], "office_room", "", cfg)["ok"] is True


def test_strict_json_in_the_text_is_read_too():
    answer = reply(text='```json\n{"ok": false, "findings": [{"what": "Text is cut off", "where": "header", '
                        '"severity": "worth_fixing"}]}\n```')
    cfg, _ = setup([answer])
    res = vr.review([png()], "app_screen", "", cfg)
    assert res["looked"] and res["ok"] is False and res["findings"][0]["what"] == "Text is cut off"


def test_off_sends_nothing_and_a_dear_review_isnt_asked_for(tmp_path):
    cfg, seen = setup([passed()], raw={**RAW, "visual_review": {"enabled": False}})
    assert vr.review([png()], "app_screen", "", cfg)["why"] == "off" and not seen
    cfg, seen = setup([passed()])
    res = vr.review([png()], "app_screen", "", cfg, max_usd=0.001)
    assert res["why"] == "too_dear" and not seen and not res["looked"]


def test_no_model_that_can_see_says_what_to_do():
    cfg = conf({"providers": {"a": {"type": "scripted"}}, "roles": {"coder": {"model": "a/x"}}})
    res = vr.review([png()], "app_screen", "", cfg)
    assert res["why"] == "no_model" and "Settings" in res["words"]


def test_a_refused_route_goes_to_the_next(tmp_path):
    def refuse(model, system, messages, tools):
        raise ProviderError("authentication failed - invalid x-api-key")

    raw = json.loads(json.dumps(RAW))
    raw["roles"]["art_critic"] = {"model": "eye2/critic", "fallback": ["eye/critic"]}
    cfg, seen = setup([passed()], raw=raw, second=refuse)
    res = vr.review([png()], "app_screen", "", cfg)
    assert res["looked"] and res["model"] == "eye/critic"


def test_the_default_critic_is_opus_through_a_service_with_a_key():
    cfg = conf({"providers": {"openrouter": {"type": "openai_compat", "base_url": "https://openrouter.ai/api/v1"},
                                      "anthropic": {"type": "anthropic"},
                                      "deepseek": {"type": "openai_compat", "base_url": "https://api.deepseek.com"}},
                        "roles": {"coder": {"model": "deepseek/deepseek-v4-flash"}}})
    refs = [str(r) for r in vr.critic_refs(cfg)]
    assert refs == ["anthropic/claude-opus-5-5", "openrouter/anthropic/claude-opus-5.5"]
    assert vr._options(cfg) == {"effort": "medium"}


def test_a_purse_holds_and_settles_the_real_charge(tmp_path):
    cfg, _ = setup([passed()])
    log = []
    purse = vr.Purse(lambda usd: log.append(("hold", usd)) or "t", lambda t, usd, ref, u: log.append(("paid", usd)),
                     lambda t: log.append(("free", t)))
    res = vr.review([png()], "office_room", "", cfg, purse=purse)
    assert [k for k, _ in log] == ["hold", "paid"] and log[1][1] == pytest.approx(res["cost_usd"])
    assert log[0][1] >= log[1][1]  # the estimate is never below what it cost


# -- the office ------------------------------------------------------------------------------------------------
def office(tmp_path):
    out, spent = tmp_path / "pieces", tmp_path / "office-art-spend.jsonl"
    out.mkdir()
    for f in officeart.MANIFEST.parent.glob("*.png"):
        shutil.copy(f, out / f.name)
    st = officeart.state(spent)
    st.update(approved=True, sample={"at": "x"}, rest={"at": "now"}, room_asked="now", room_ok=False)
    officeart._save_state(spent, st)
    return out, spent


class App:
    pass


def ask_for(monkeypatch, out, spent):
    monkeypatch.setattr(officeart, "paths", lambda app: (out, spent))
    return officeart.sample_ask(App())


def test_a_flagged_piece_is_remade_then_checked_again_and_only_then_the_card(tmp_path, monkeypatch):
    out, spent = office(tmp_path)
    cfg, seen = setup([flagged({"what": "Maelin brings a desk of her own.", "where": "first desk",
                                "severity": "serious", "piece": "maelin-work", "fix": "Draw only the person."}),
                       passed()])
    rd = FakeRD()
    res = officeart.check_room(rd, cfg, out, spent)
    assert res["done"] and res["ok"] is True and res["rounds"] == 1 and len(seen) == 2
    assert len(rd.made) == 1 and "Draw only the person." in rd.made[0]  # the named piece, with the fix
    maelin = next(p for p in officeart.manifest() if p["id"] == "maelin-work")
    assert rd.made[0].startswith(maelin["prompt"])
    # both pictures went: the room and the strip of loops and walks
    imgs = [b for b in seen[0]["messages"][0]["content"] if b.get("type") == "image"]
    assert len(imgs) == 2
    assert "maelin-work" in seen[0]["messages"][0]["content"][0]["text"]  # the pieces it may name
    rows = officeart._rows(spent)
    assert [r["stage"] for r in rows].count("review") == 2  # the reviews count in the office's cap
    ask = ask_for(monkeypatch, out, spent)
    assert ask and ask["options"][0]["id"] == "use" and "found nothing wrong" in ask["detail"]
    assert officeart.state(spent)["review"]["history"][0]["remade"][0]["id"] == "maelin-work"


def test_two_rounds_at_most_then_the_card_says_what_is_left(tmp_path, monkeypatch):
    out, spent = office(tmp_path)
    bad = {"what": "The monitor faces you, not Torvic.", "where": "second desk", "severity": "serious",
           "piece": "desk", "fix": "Show the back of the monitor."}
    cfg, seen = setup([flagged(bad), flagged(bad), flagged(bad), flagged(bad)])
    rd = FakeRD()
    res = officeart.check_room(rd, cfg, out, spent)
    assert len(seen) == 3 and len(rd.made) == 2 and res["rounds"] == 2 and res["ok"] is False
    ask = ask_for(monkeypatch, out, spent)
    assert ask and "still sees 1 thing" in ask["detail"] and "monitor faces you" in ask["more"]


def test_remakes_stay_inside_the_ten_dollar_cap(tmp_path):
    out, spent = office(tmp_path)
    officeart.settle(spent, "x", 6.0, {"piece": "earlier", "stage": "rest"})
    cfg, seen = setup([flagged({"what": "Wrong way round", "where": "desk", "severity": "serious", "piece": "desk"}),
                       passed()])
    rd = FakeRD(prices={p["style"]: 5.0 for p in officeart.manifest()})
    res = officeart.check_room(rd, cfg, out, spent)
    assert rd.made == [] and len(seen) == 1  # the remake would pass the cap: not asked for, no second look
    assert res["history"][0]["remade"][0]["made"] is False
    assert officeart.spent(spent) <= officeart.CAP_USD + 1e-9


def test_a_review_that_would_pass_the_cap_isnt_asked_for(tmp_path):
    out, spent = office(tmp_path)
    officeart.settle(spent, "x", 9.999, {"piece": "earlier", "stage": "rest"})
    cfg, seen = setup([passed()])
    res = officeart.check_room(FakeRD(), cfg, out, spent)
    assert not seen and res["done"] and not res["looked"] and res["why"] == "cap"


def test_while_the_checker_works_there_is_no_card(tmp_path, monkeypatch):
    from roundtable.core.models import utcnow

    out, spent = office(tmp_path)
    st = officeart.state(spent)
    st["review"] = {"done": False, "at": utcnow()}
    officeart._save_state(spent, st)
    assert ask_for(monkeypatch, out, spent) is None
    st["review"] = {"done": False, "at": "2026-01-01T00:00:00Z"}  # left unfinished long ago: the card comes
    officeart._save_state(spent, st)
    assert ask_for(monkeypatch, out, spent) is not None


def test_without_a_critic_the_card_says_nobody_checked(tmp_path, monkeypatch):
    out, spent = office(tmp_path)
    cfg = conf({"providers": {"a": {"type": "scripted"}}, "roles": {"coder": {"model": "a/x"}}})
    res = officeart.check_room(FakeRD(), cfg, out, spent)
    assert res["done"] and not res["looked"]
    assert "Nobody checked" in ask_for(monkeypatch, out, spent)["detail"]


def test_the_loops_strip_lays_out_every_frame(tmp_path):
    out, _ = office(tmp_path)
    p = officeart.loops_strip(out)
    assert p is not None and p.is_file()
    w, h = Image.open(p).size
    assert max(w, h) <= 1568 * 1 + 1 or w <= 3 * 1568


# -- a project's pictures --------------------------------------------------------------------------------------
class Orch:
    def __init__(self, root, cfg, setting="auto", screens=True):
        self.cfg, self.budget = cfg, SimpleNamespace(check=lambda: None, charge=lambda *a, **k: self.charged.append(a))
        self.charged, self.events, self.added = [], [], []
        self.project = SimpleNamespace(root=root, dir=root / ".harness", tasks=lambda: [])
        self._setting, self._screens = setting, screens

    def project_settings(self):
        return SimpleNamespace(errors=[], values={"visual_review": self._setting})

    def _shots_wanted(self):
        return self._screens

    def emit(self, kind, data):
        self.events.append((kind, data))

    def add_tasks(self, raw, by, why, fix_of=""):
        self.added.append(raw[0])
        return [SimpleNamespace(id=raw[0]["id"])]


def shots(root):
    d = root / ".harness" / "shots" / "T1"
    d.mkdir(parents=True)
    for k in ("desktop", "phone"):
        (d / f"{k}.png").write_bytes(png())
    return {"task": "T1", "dir": "T1", "pictures": {"desktop": "desktop.png", "phone": "phone.png"}}


def task(tid="T1", title="the menu"):
    return SimpleNamespace(id=tid, title=title, description="add a menu", acceptance="the menu shows", role="coder")


def test_app_screen_findings_become_one_follow_up_task_once(tmp_path):
    cfg, seen = setup([flagged({"what": "The menu's words run off the phone screen.", "where": "phone, top",
                                "severity": "serious", "fix": "Let the words wrap."})])
    o = Orch(tmp_path, cfg)
    rec = shots(tmp_path)
    row = vr.after_task(o, task(), rec)
    assert row["follow_up"] == "VT1" and len(o.added) == 1
    assert "run off the phone screen" in o.added[0]["description"] and o.added[0]["depends_on"] == ["T1"]
    assert o.charged and seen[0]["messages"][0]["content"][0]["text"].startswith("# Checklist: An app's screen")
    assert vr.after_task(o, task(), rec) is None and len(seen) == 1  # once per task
    assert vr.reviewed(tmp_path)["T1"]["ok"] is False


def test_a_follow_up_is_looked_at_but_not_followed_up_again(tmp_path):
    bad = {"what": "Still cut off", "where": "phone", "severity": "serious"}
    cfg, seen = setup([flagged(bad)])
    o = Orch(tmp_path, cfg)
    row = vr.after_task(o, task("VT1", vr.FOLLOW_TITLE + " after T1"), shots(tmp_path))
    assert row["ok"] is False and not o.added and "follow_up" not in row


def test_project_setting_off_sends_nothing(tmp_path):
    cfg, seen = setup([passed()])
    o = Orch(tmp_path, cfg, setting="off")
    assert vr.after_task(o, task(), shots(tmp_path)) is None and not seen
    o = Orch(tmp_path, cfg, setting="auto", screens=False)
    assert not vr.wanted(o)


def test_a_game_uses_the_game_checklist(tmp_path):
    cfg, seen = setup([passed()])
    rec = {**shots(tmp_path), "game": "godot"}
    vr.after_task(Orch(tmp_path, cfg), task(), rec)
    assert seen[0]["messages"][0]["content"][0]["text"].startswith("# Checklist: A game's screen")


def test_the_project_setting_is_known_and_shown():
    from roundtable.harness import projectsettings as ps

    assert ps.BY_KEY["visual_review"].default == "auto"
    js = (Path(vr.__file__).parents[1] / "ui" / "static" / "project.js").read_text(encoding="utf-8")
    assert "visual_review:" in js and '"visual_review", "notes"' in js


def test_looks_are_checked_once_with_the_look_checklist(tmp_path):
    cfg, seen = setup([flagged({"what": "B and C look the same", "where": "look B", "severity": "worth_fixing"})])
    o = Orch(tmp_path, cfg)
    d = tmp_path / ".harness" / "look"
    d.mkdir(parents=True)
    for i in ("A", "B", "C"):
        (d / f"{i}-desktop.png").write_bytes(png())
    looks = [{"id": i, "name": f"Look {i}", "mood": "calm"} for i in ("A", "B", "C")]
    row = vr.review_looks(o, looks, {i: [f"{i}-desktop.png"] for i in ("A", "B", "C")})
    assert row["ok"] is False and len([b for b in seen[0]["messages"][0]["content"] if b.get("type") == "image"]) == 3
    assert "Look B" in seen[0]["messages"][0]["content"][0]["text"]


def test_estimate_is_small_and_zero_without_a_critic():
    cfg, _ = setup([])
    assert 0 < vr.estimate_usd(cfg) <= vr.Settings().max_usd_per_review
    assert vr.estimate_usd(conf({"providers": {"a": {"type": "scripted"}}, "roles": {}})) == 0.0
