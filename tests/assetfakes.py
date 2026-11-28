"""Made-up asset sources and a made-up Godot project for the asset stage's tests. No network: a source that is
asked for anything returns made-up candidates, and its fetch writes made-up files."""

from __future__ import annotations

import json

from roundtable.assets import fetch as fetchmod
from roundtable.assets.model import Candidate, Fetched
from roundtable.assets.sources.base import BaseSource, overlap, words_of
from roundtable.harness.assetstage import AssetStage
from roundtable.providers.scripted import reply

from .test_harness import RAW, make, tool_names


class FreeShelf(BaseSource):
    """A made-up CC0 source an agent may fetch from."""

    id = "madeup"
    name = "Made-up Shelf"
    access = "fetch"
    kinds = ()
    terms_checked = "1 January 2026"
    terms_url = "https://example.invalid/terms"

    def __init__(self, items=None):
        self.asked = []
        self.fetched = []
        self.items = items if items is not None else [
            {"id": "forest-tiles", "title": "Forest Tiles", "what": "sprites", "tags": ("forest", "tiles", "sprites")},
            {"id": "pixel-font", "title": "Pixel Font", "what": "font", "tags": ("font", "pixel")},
        ]

    def search(self, need, n, opener=None):
        self.asked.append(need.words)
        want = words_of(need.words)
        out = []
        for it in self.items:
            if overlap(want, it["title"], it["tags"]):
                out.append(Candidate(source=self.id, id=it["id"], title=it["title"], what=it["what"],
                                     url=f"https://github.com/madeup/{it['id']}", licence=it.get("licence", "cc0"),
                                     author="Ann Example", tags=tuple(it["tags"]), access="fetch",
                                     price=it.get("price")))
        return out[:n]

    def fetch(self, cand, dest, opener=None):
        self.fetched.append(cand.id)
        folder = fetchmod.folder_for(self.id, cand.id)
        base = dest / folder
        base.mkdir(parents=True, exist_ok=True)
        (base / "tiles.png").write_bytes(b"\x89PNG made-up")
        (base / "README.txt").write_text("made-up pack\n", encoding="utf-8")
        files = fetchmod.list_files(dest, folder)
        return Fetched(candidate=cand, folder=folder.as_posix(), files=files, licence=cand.licence, author="Ann Example")


class StoreShelf(BaseSource):
    """A made-up store an agent never fetches from: the owner gets it there."""

    id = "madeupstore"
    name = "Made-up Store"
    access = "on_pc"
    kinds = ()
    terms_checked = "1 January 2026"
    terms_url = "https://example.invalid/terms"

    def search(self, need, n, opener=None):
        if "forest" not in need.words:
            return []
        return [Candidate(source=self.id, id="big-forest", title="Big Forest Kit", what="kit", price=15.0,
                          currency="GBP", url="https://www.fab.com/listings/made-up", licence="fab-standard",
                          tags=("forest", "kit", "sprites"), access="on_pc")]


PLAN = [
    {"id": "T1", "title": "the game", "role": "coder", "description": "make the platformer", "acceptance": "it runs",
     "depends_on": []},
    {"id": "T2", "title": "forest tiles", "role": "coder", "description": "draw the forest tiles in code",
     "acceptance": "tiles exist", "depends_on": ["T1"]},
    {"id": "T3", "title": "the level", "role": "coder", "description": "build the level from the tiles",
     "acceptance": "a level", "depends_on": ["T2"]},
]


class AssetBrain:
    """Plans PLAN; when it is offered ready-made options, says A1 replaces T2."""

    def __init__(self, replaces=("T2", "T3"), option="A1"):
        self.replaces = list(replaces)
        self.option = option
        self.plan_prompts = []
        self.worker_prompts = {}

    def __call__(self, model, system, messages, tools):
        names = tool_names(tools)
        last = messages[-1]
        if "submit_plan" in names:
            if last["role"] == "tool":
                return reply("planned")
            prompt = messages[0]["content"]
            self.plan_prompts.append(prompt)
            args = {"tasks": PLAN}
            if "# Ready-made options" in prompt:
                args["ready_made"] = [{"option": self.option, "replaces": self.replaces, "fit": "use them as the tileset"}]
            return reply(calls=[("submit_plan", args)])
        if "submit_review" in names:
            if last["role"] == "tool":
                return reply("ok")
            return reply(calls=[("submit_review", {"approved": True, "feedback": "fine"})])
        if "finish_task" in names:
            prompt = messages[0]["content"]
            tid = prompt.split("# Your task [", 1)[1].split("]", 1)[0]
            self.worker_prompts[tid] = prompt
            if last["role"] == "user":
                return reply(calls=[("write_file", {"path": f"{tid.lower()}.gd", "content": "extends Node\n"})])
            return reply(calls=[("finish_task", {"summary": f"{tid} done"})])
        return reply("Final report: done.")


def godot_project(tmp_path, monkeypatch, sources=None, brain=None, raw=None):
    """A made-up Godot project with made-up asset sources; planned (waiting for approval)."""
    srcs = sources if sources is not None else [FreeShelf()]
    monkeypatch.setattr(AssetStage, "asset_sources", srcs)
    from roundtable.assets import sources as srcmod

    real = srcmod.all_sources
    monkeypatch.setattr(srcmod, "all_sources", lambda: [*srcs, *real()])  # their names on the cards
    monkeypatch.setattr(AssetStage, "asset_opener", staticmethod(lambda *a: (_ for _ in ()).throw(OSError("no net"))))
    brain = brain or AssetBrain()
    hraw = json.loads(json.dumps(raw or RAW))
    orch, a, b, img, events = make(tmp_path, raw=hraw, brain=brain)
    orch.start("a Godot platformer in a forest", require_approval=True)
    return orch, brain, srcs, events
