"""1.6.1 small fixes: entities in a planner's words never reach the page as "&amp;"."""

from roundtable.harness import plandoc


def test_a_planners_entities_become_letters_once():
    doc = plandoc.doc_from_submission({"title": "Willow &amp; Wick: cozy farm adventure",
                                       "summary": "A farm &lt;small&gt; and cosy",
                                       "decisions": [{"question": "2D &amp; 3D?", "options": ["2D &amp; flat", "3D"]}]},
                                      "a farm game", 0)
    assert doc["title"] == "Willow & Wick: cozy farm adventure"
    assert doc["summary"] == "A farm <small> and cosy"
    assert doc["decisions"][0]["question"] == "2D & 3D?" and doc["decisions"][0]["options"][0]["label"] == "2D & flat"
    assert plandoc.short_title("Salt &amp; Pepper") == "Salt & Pepper"
    assert plandoc.short_title("Tom & Jerry") == "Tom & Jerry"  # a plain "&" stays


def test_a_card_tap_returns_at_once_with_a_slow_hub(tmp_path, monkeypatch):
    """The owner: "when pressing a card there is a long pause". The hub's commit runs behind the tap."""
    import time

    from roundtable.asks import open_asks
    from roundtable.core import store as storemod
    from roundtable.harness import orchestrator as orchmod
    from roundtable.ui.server import UIApp

    from .test_remote_todo import _orch

    orch = _orch(tmp_path)
    assert orch.run() == "awaiting_approval"
    writes = []
    for cls in [c for c in vars(storemod).values() if isinstance(c, type) and hasattr(c, "write_json")]:
        orig = cls.write_json

        def slow(self, *a, _o=orig, **k):
            time.sleep(1.0)  # a hub on GitHub: commit and push
            writes.append(a[1] if len(a) > 1 else "")
            return _o(self, *a, **k)

        monkeypatch.setattr(cls, "write_json", slow)
    app = UIApp(str(tmp_path / "no-hub.yaml"), "missing.yaml")
    app.cfg = lambda: orch.cfg
    app.need_cfg = lambda: orch.cfg
    a = next(x for x in open_asks(orch) if x["kind"] == "decision")
    app.dispatch("GET", "/api/asks", {"path": [str(orch.project.root)]}, {})  # the page was open: warm
    t = time.monotonic()
    r = app.dispatch("POST", "/api/asks", {}, {"path": str(orch.project.root), "id": a["id"],
                                                "chosen": [a["options"][1]["id"]], "stamp": a["stamp"]})
    took = time.monotonic() - t
    assert r["reply"].startswith("Noted") and took < 0.3, took
    assert orchmod.publish_idle(15) and writes  # the plan still reached the hub, behind the tap
    assert orch.project.plan_doc()["decisions"][0]["chosen"] == a["options"][1]["id"]
