# Handoff – 29 November 2026 (1.7.7 merged to `main`, release run started)

For the next agent (any model, any tool). Read this first, then `AGENTS.md` (short
rules), `CLAUDE.md` (the same rules in full), `PLAN.md`, the newest entries of
`DEVLOG.md`, `plans/owner-todo.md`, `plans/notes-for-owner.md` and `plans/gaps.md`.
Nothing important lives only on a machine (`/tmp`, the scratchpad and any lab are
throw-away).

## 1. What this is

**Darkness Harness** (Roundtable Hold before 1.0.0): the owner writes an idea, the harness
turns it into a plan they argue with, then models from every maker build it task by task,
each task reviewed and proved, all of it visible on the desktop app and the phone. The aim
from 1.0.0: whole apps and games from one idea, every model at once, a harness that
improves itself. Details: CLAUDE.md, "The pieces".

Names machines read keep the old name for good: the `roundtable` package and command
(`darkness` is a second command), the repository `MEZTKING/agent-harness`, the installer's
AppId, the phone's applicationId `com.meztking.roundtable`, the `roundtable://pair` link,
`remote.PREFIX` (`roundtable:`), `~/.roundtable`, `ROUNDTABLE_*` variables and `rt-theme`.
`tests/test_passage.py` and `tests/test_brand_words.py` guard both sides of that line.

## 2. Where things stand

| Piece | State |
|---|---|
| Waves 1–3 | **Released** as 0.10.0, 0.11.0 and 0.12.0: autopilot and several tasks at once, comfort on the phone, proof, rewind, web search, kinds, the command line, pounds |
| Waves 4–8 → **1.0.0 to 1.4.0** | **On `main`; 1.3.0 and 1.4.0 are released from it** (1.4.0 merged as #25). 1.0.0 the new name and the Eclipse look; 1.1.0 the done list, stages, finishing, real builds, money limits; 1.2.0 every model at once (the checking dial, rivals, the router, named agents); 1.3.0 it learns (the allowance, the charter, plug-ins in a box, search by meaning); 1.4.0 the board, words as they are written, `/` commands, follow-ups, timers, what each job may do, the editor and previews, work from outside, CI, the stand-up. DEVLOG has every hook-up. If a release of 1.0.0 to 1.2.0 is missing on GitHub, check before cutting 1.5.0 |
| Beta (1.1.0 to 1.4.0) | Untried on real machines: a real Godot play, real EXE/APK/mod builds, window pictures, the emulator, junctions, the editor/PDF/Talk in the frozen app, engines installing themselves, the frozen `--python` and `--plugin-box`, the real cost of the checking dial and of a learning cycle, the six starter faces (initials show) |
| Phone Part B | **Merged** into the session branch before wave 9 (commit 4d0e2e6); its leftovers (Part A of w9-phone) are in `w9-integrate` |
| Wave 9 → **1.5.0** | **Merged** on branch `w9-integrate` (all seven helpers and every hook-up line; version 1.5.0; not pushed, not released): sound (ElevenLabs, Stable Audio, $2 a project, made in code otherwise), the office (built; its pictures not made), eleven languages and right to left (built; the tables not made; the sweep done), to-dos as buttons and every hub project a seat with who runs it (`reach.readers`), the set-up a repository declares, the estimate's defaults from real runs, the critic looking again, local counts and run timelines, the iPhone page (built, off), a running app's frame on the phone, the proof run, a picture limit per project, the phone's Part A. **Not done:** the coordinator's paid runs, the phone's Part B (languages) |
| The chat → **1.5.0** | **Merged** on branch `chat-integrate` (step 0, chat-server, chat-desktop, chat-phone and every hook-up; not pushed): a chat for each project and one for everything (Hall) on the PC and the phone, in place of Letters; DeepSeek V4 Flash, $1 a day (Settings → Spending, shared); cards for anything that spends; the phone answers by itself with its own DeepSeek key; old letters under "Earlier messages"; the Letters screens deleted. Untried on a real PC and phone; the ten-message real check and the owner's music-player test are still to do |
| **1.5.0 to 1.7.5** | **Released** (v1.5.0, v1.6.0, v1.6.1, v1.6.3, v1.7.0, v1.7.1, v1.7.3, v1.7.5; v1.7.2 is inside 1.7.3 and v1.7.4 inside 1.7.5; v1.6.2 was never cut, it is inside 1.6.3). 1.5 the chat (in place of Letters), sound, the office, eleven languages; 1.6.0 the asset finder with thumbnails, VoiceStudio first, only some models; 1.6.1 Opus 5.5 at medium effort by default, a refused key or empty account never leaves a job stuck, Fab and VoiceStudio on Tools, full permission (off by default, a hard list in code), card taps answered at once, the live view on Watch, example pictures and the look pictures (the harness's own chrome-headless-shell, never Edge); 1.6.2/1.6.3 the install progress bar, Windows' permission box explained, tools found without a restart, "Make a plug-in", 16 plug-in install failures fixed; 1.7.0 the PC as the main hub (the phone straight to it, GitHub a background copy, one id per tap; `plans/pc-hub.md`); 1.7.1 the gate reads commands like a shell (fewer false cards), builders told what the computer can't do (no emulator, no screen); 1.7.2–1.7.3 short command cards, no stale cards, prompt caching shown and used; 1.7.4 work on the owner's own GitHub repositories; 1.7.5 the office's pictures (Retro Diffusion + GPT image, shipped), the phone in eleven languages, the iPhone page (opt-in, read-only) |
| **1.7.6 + 1.7.7** | **Merged** (#36; 1.7.6 never cut on its own). Move a project to this PC (`projectmove.py`, hub `bundles/<name>/`), the office art fixed (sheet rows `rows_are`, figures drawn behind desks, `officeart.room_preview` and the room check before "the rest"), the art checker (`harness/visualreview.py`, role `art_critic`, `harness/checklists/`), every DeepSeek model kept but off by default (`harness/modelswitch.py`, Models page, shared with the phone). Art spend: Retro Diffusion $7.65, GPT image $2.76, reviews ~24¢ |
| Phone ↔ PC sync, This phone | Built and tested with made-up hubs; **never run on real machines** |
| Engines | MCP tool servers (Unreal, Godot, Blender), the Godot checker – not yet tried with the real programs |

## 3. What to do next

1. **The owner's PC and phone, through Remote Control** (on 29 November the owner shared folders, but every one came back `not_available` – likely the Claude app needs updating or a restart; ask with
   `list_computer_folders` then `request_computer_folder`). Most of 1.5–1.7 has only run against stand-ins: the PC as
   main hub (Windows' Allow box, the "Connected to your PC" line, a sleeping PC, the background push to the real hub),
   the picture maker's download and pictures, the install bar with real winget output, per-user installs, VoiceStudio
   (the owner has an **AMD** card: voices work, sound effects go on to ElevenLabs), the Fab route, plug-in installs on
   Windows, medium effort accepted by Openference and OpenRouter. `plans/gaps.md` has the full list per release.
2. **The Music Player** (the owner's test project, bundled into the hub with 1.7.6's move): the owner updates the PC
   app, opens Music Player → Overview → **Move this project to this PC** → Carry on, and taps the cards. T20 (the
   Windows wrapper) and T21 (checks, README) are left, about 97 cents of the $2 allowance. Never answer the owner's
   cards for them.
3. Known gaps worth doing next (`plans/gaps.md`): a chat line can show twice when the PC kept it and the phone's
   GitHub fallback writes it again (the phone should choose the line's id); plug-ins can't add screens yet (a
   data-only card format, 1.8); adding a skills repository from its link; the phone's PhoneBrain should follow the DeepSeek
   switch (1.7.8); a second image model per office piece; Calla's mask vs walk look (~50¢, owner's yes); the proof run (at most $3); the iPhone page (Fable's advice and the
   owner's yes first).
4. Each release: CLAUDE.md "Releasing". The Windows test job takes about 35 minutes now (limit 75).

## 4. Where to read more

- The look: `docs/desktop-design.md` ("The look: Eclipse"), `docs/art.md` (every picture, its
  prompt and cost). The phone's look: `mobile/.../ui/theme/Theme.kt`.
- What the owner must do: `plans/owner-todo.md`; decisions made for them (with Fable's advice):
  `plans/notes-for-owner.md`.
- Parity with other harnesses: `plans/parity.md`; kinds: `plans/kinds.md`; the whole workflow:
  `plans/workflow.md`; borrowed ideas: `plans/inspiration.md`.
