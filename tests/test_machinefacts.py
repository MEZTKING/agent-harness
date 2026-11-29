"""What this computer can't do, told to the builders (harness/machinefacts.py, 1.7.1). Stand-in facts only:
nothing here looks at the real machine's /dev/kvm or screen."""


from roundtable.harness import machinefacts as mf
from roundtable.harness.machinefacts import Facts

from .test_harness import PLAN, Brain, make

CLOUD = Facts(emulator=False, screen=False)
LAPTOP = Facts(emulator=True, screen=True)


def test_the_probe_reads_kvm_and_the_screen_on_linux(tmp_path):
    kvm = tmp_path / "kvm"
    assert mf.probe("linux", {}, kvm) == Facts(emulator=False, screen=False)
    kvm.write_text("")
    assert mf.probe("linux", {"DISPLAY": ":0"}, kvm) == Facts(emulator=True, screen=True)
    assert mf.probe("linux", {"WAYLAND_DISPLAY": "wayland-0"}, kvm).screen is True
    assert mf.probe("windows", {}, kvm) == Facts() and mf.probe("mac", {}, kvm) == Facts()  # not probed: silent


def test_an_android_task_on_a_machine_without_an_emulator_is_told():
    text = mf.brief("Build the Music Player APK and check it on the emulator", CLOUD)
    assert text.startswith(mf.HEADING) and mf.NO_EMULATOR in text and mf.NO_SCREEN in text
    assert mf.brief("Build the Music Player APK", LAPTOP) == ""
    assert mf.brief("Build the APK", Facts(emulator=False, screen=True)) == f"{mf.HEADING}\n- {mf.NO_EMULATOR}"


def test_only_facts_that_matter_to_the_work_are_said(tmp_path):
    assert mf.brief("create hello.py", CLOUD) == ""  # a plain script: nothing about phones or screens
    assert mf.brief("a bakery web page", CLOUD) == ""
    assert mf.lines("a Godot game with a title screen", CLOUD) == [mf.NO_SCREEN]
    assert mf.lines("a Godot game", Facts(emulator=False, screen=None)) == []  # can't tell: nothing said
    (tmp_path / "android").mkdir()  # the project already has an Android part
    assert mf.lines("fix the settings screen", Facts(emulator=False, screen=True), tmp_path) == [mf.NO_EMULATOR]


def test_the_facts_are_found_once(monkeypatch):
    calls = []
    monkeypatch.setattr(mf, "_FOUND", None)
    monkeypatch.setattr(mf, "probe", lambda: calls.append(1) or CLOUD)
    assert mf.facts() is mf.facts() and calls == [1]


def _plan(task_text):
    return [{**PLAN[0], "title": "player", "description": task_text, "acceptance": "it builds"}]


def test_the_worker_and_the_planner_get_the_line(tmp_path, monkeypatch):
    monkeypatch.setattr(mf, "_FOUND", CLOUD)
    brain = Brain()
    brain.plan = _plan("Build the Android APK of the music player")
    orch, a, b, _img, _ev = make(tmp_path, brain=brain)
    orch.start("a music player app for Android")
    orch.run()
    sent = [m.get("content") for p in (a, b) for c in p.calls for m in c["messages"]]
    texts = [t if isinstance(t, str) else str(t) for t in sent]
    planner = [t for t in texts if "Plan the work for goal" in t]
    worker = [t for t in texts if "# Your task [T1]" in t]
    assert planner and mf.NO_EMULATOR in planner[0]
    assert worker and mf.NO_EMULATOR in worker[0] and mf.NO_SCREEN in worker[0]


def test_a_machine_that_can_says_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(mf, "_FOUND", LAPTOP)
    brain = Brain()
    brain.plan = _plan("Build the Android APK of the music player")
    orch, a, b, _img, _ev = make(tmp_path, brain=brain)
    orch.start("a music player app for Android")
    orch.run()
    texts = [str(m.get("content")) for p in (a, b) for c in p.calls for m in c["messages"]]
    assert not any(mf.HEADING in t for t in texts)
