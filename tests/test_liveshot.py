"""1.6.1 the live view (harness/liveshot.py, ui/hall.py's live part): a project built on another machine sends a
small picture after a step that changes what the app shows, at most one every 30 seconds; the PC shows it as a
data: picture only. A made-up project writing index.html and a made-up hub."""

import io
import json
import time

from PIL import Image

from roundtable.harness import liveshot
from roundtable.ui import hall

from .test_remote_todo import _orch


def png(w=1280, h=800):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (30, 120, 200)).save(buf, "PNG")
    return buf.getvalue()


def renderer(calls):
    def render(jobs):
        calls.append([j["kind"] for j in jobs])
        for j in jobs:
            open(j["png"], "wb").write(png(j["width"], j["height"]))
        return [{"kind": j["kind"], "errors": [], "title": "Tiny Shop"} for j in jobs]
    return render


def test_only_steps_that_change_what_it_shows():
    assert liveshot.step_of({"tool": "edit_file", "args": {"path": "src/MainActivity.kt"}}) == "Edit MainActivity.kt"
    assert liveshot.step_of({"tool": "write_file", "args": {"path": "index.html"}}) == "Write index.html"
    assert liveshot.step_of({"tool": "write_file", "args": {"path": "notes.md"}}) == ""
    assert liveshot.step_of({"tool": "run_command", "args": {"command": "ls"}}) == ""
    assert liveshot.step_of({"tool": "edit_file", "args": {"path": "index.html"}, "error": True}) == ""


def test_a_small_webp_reaches_the_hub_and_the_pc_shows_it_as_a_picture(tmp_path):
    orch = _orch(tmp_path)
    (orch.project.root / "index.html").write_text("<h1>Tiny shop</h1>", encoding="utf-8")
    calls = []
    orch.shot_renderer = renderer(calls)
    rec = orch._live_shot_now(orch.project.root, "T1", "Write index.html")
    assert rec and rec["live"] and "Live view from" in rec["note"]
    hub = orch._hub()
    d = hall.hub_root(hub) / "plans" / "shots" / orch._hub_name()
    info = json.loads((d / "live.json").read_text(encoding="utf-8"))
    assert info["step"] == "Write index.html" and info["picture"] == "latest-desktop.webp"
    data = (d / "latest-desktop.webp").read_bytes()
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) <= liveshot.MAX_BYTES
    view = hall.hub_live(hub, orch._hub_name())["live"]
    assert view["picture"].startswith("data:image/webp;base64,") and view["step"] == "Write index.html"


def test_html_from_the_other_machine_is_never_passed_on(tmp_path):
    d = tmp_path / "shots"
    d.mkdir()
    (d / "live.json").write_text(json.dumps({"picture": "page.html", "at": "x"}), encoding="utf-8")
    (d / "page.html").write_text("<script>alert(1)</script>", encoding="utf-8")
    assert hall._hub_live_view(d) is None


def test_at_most_one_every_thirty_seconds_and_only_while_watched(tmp_path, monkeypatch):
    orch = _orch(tmp_path)
    (orch.project.root / "index.html").write_text("<h1>Tiny shop</h1>", encoding="utf-8")
    started = []
    monkeypatch.setattr(type(orch), "_live_shot_now", lambda self, *a: started.append(a))
    ev = {"tool": "edit_file", "args": {"path": "index.html"}, "task": "T1"}
    orch._live_shot_after(ev)
    assert started == []  # nobody watches from another machine
    orch._live = object()
    orch._live_shot_after(ev)
    orch._live_shot_after(ev)
    time.sleep(0.1)
    assert len(started) == 1
    orch._live_shot_busy = False  # the stand-in never ends its picture
    orch._live_shot_at -= liveshot.EVERY_S + 1
    orch._live_shot_after(ev)
    time.sleep(0.1)
    assert len(started) == 2
    orch._live = None


def test_webp_fits_under_the_limit():
    out = liveshot.webp(png(2560, 1600), limit=60_000)
    assert out and len(out) <= 60_000
