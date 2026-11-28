"""The live view of a project built on another machine (1.6.1; the owner: "can we see a live building of the UI
itself too?").

While a run is watched from the other machine (``sync.hold``: the run has a claim in the hub), a step that writes
or edits a file the app shows (a page, its styles and scripts, a scene, a layout) is followed, at most once every
:data:`EVERY_S` seconds, by one small picture of the app (``showit.take_shots``, in the background, never in the
step's way). It is written as WebP of at most :data:`MAX_BYTES` and goes to the hub with the project's live files
(``plans/shots/<project>/``: the newest pictures, which the phone already shows, and ``live.json``: when, after
which step, on which machine). The PC and the phone show it as "Live view from <machine>, 20:59".

Only pictures cross between machines: no page, script or HTML from the other machine is ever run here.
"""

from __future__ import annotations

import io
import json
import threading
import time
from pathlib import Path
from typing import Any

EVERY_S = 30.0
MAX_BYTES = 300_000
DIR = "live"  # .harness/shots/live/
SHOWN = (".html", ".htm", ".css", ".js", ".mjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".svg", ".png", ".jpg",
         ".webp", ".gd", ".tscn", ".tres", ".kt", ".xml", ".dart", ".swift", ".qml", ".json")


def step_of(data: dict[str, Any]) -> str:
    """The step's words ("Edit MainActivity.kt") when this tool call changed a file the app shows, else ""."""
    tool = str(data.get("tool") or "")
    if tool not in ("write_file", "edit_file") or data.get("error") or data.get("refused"):
        return ""
    path = str((data.get("args") or {}).get("path") or "")
    if not path or not path.lower().endswith(SHOWN) or path.replace("\\", "/").startswith(".harness/"):
        return ""
    return f"{'Write' if tool == 'write_file' else 'Edit'} {Path(path).name}"


def webp(png: bytes, limit: int = MAX_BYTES) -> bytes | None:
    """A picture as WebP of at most ``limit`` bytes (smaller and plainer until it fits), or None."""
    try:
        from PIL import Image

        with Image.open(io.BytesIO(png)) as im:
            im = im.convert("RGB")
            side = max(im.size)
            for scale, q in ((1.0, 80), (1.0, 65), (0.75, 60), (0.5, 55), (0.35, 50)):
                one = im.copy()
                if scale < 1.0:
                    one.thumbnail((int(side * scale), int(side * scale)))
                buf = io.BytesIO()
                one.save(buf, "WEBP", quality=q, method=4)
                if buf.tell() <= limit:
                    return buf.getvalue()
    except Exception:  # noqa: BLE001 - a picture is a help
        return None
    return None


class LiveShotStage:
    """The Orchestrator's part: ``_live_shot_after`` is called with every tool_call event."""

    _live_shot_at = 0.0
    _live_shot_busy = False

    def _live_shot_after(self, data: dict[str, Any]) -> None:
        if getattr(self, "_live", None) is None:  # nobody watches from another machine
            return
        step = step_of(data)
        if not step or self._live_shot_busy or time.monotonic() - self._live_shot_at < EVERY_S:
            return
        try:
            if not self._shots_wanted():
                return
        except Exception:  # noqa: BLE001
            return
        self._live_shot_busy = True
        self._live_shot_at = time.monotonic()
        root = self._work_root() if hasattr(self, "_work_root") else self.project.root
        task = str(data.get("task") or getattr(self._tl, "task", "") or "")
        threading.Thread(target=self._live_shot_now, args=(Path(root), task, step), daemon=True,
                         name=f"liveshot-{self.project.root.name}").start()

    def _live_shot_now(self, root: Path, task: str, step: str) -> dict[str, Any] | None:
        from . import showit
        from .. import sync

        try:
            out = showit.shots_root(self.project.root) / DIR
            rec = showit.take_shots(root, task or "live", render=getattr(self, "shot_renderer", None),
                                    godot=self.cfg.godot, out_dir=out, latest=False)
            png = out / "desktop.png"
            if not png.is_file():
                return None
            small = webp(png.read_bytes())
            if not small:
                return None
            (out / "desktop.webp").write_bytes(small)
            who = sync.this_machine().get("name") or "another computer"
            at = time.strftime("%H:%M", time.gmtime())
            rec = {**rec, "pictures": {"desktop": "desktop.webp"}, "live": True, "step": step,
                   "note": f"Live view from {who}, {at} UTC (after {step})"}
            self._publish_live_shot(rec, who, step)
            return rec
        except Exception as e:  # noqa: BLE001 - never in a step's way
            self.emit("hub_error", {"error": f"live picture: {str(e)[:200]}"})
            return None
        finally:
            self._live_shot_busy = False

    def _publish_live_shot(self, rec: dict[str, Any], who: str, step: str) -> None:
        from ..core.store import TextFile
        from . import showit

        hub = self._hub()
        if not hub:
            return
        name = self._hub_name()
        base = f"plans/shots/{name}"
        files = showit.hub_files(self.project.root, rec, hub.store.read_json(f"{base}/latest.json"), base)
        files[f"{base}/live.json"] = TextFile(json.dumps({"at": rec.get("at", ""), "machine_name": who, "step": step,
                                                          "task": rec.get("task", ""), "picture": "latest-desktop.webp"},
                                                         ensure_ascii=False) + "\n")
        hub.store.write_json(files, f"live({name}): {step}"[:200])
