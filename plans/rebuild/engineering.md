# The rebuild: engineering document

30 November 2026. Written from the owner's choices in `choices.json` (this folder) (95 items, 10 decisions, 20 lessons).
Where the owner's choice differed from the earlier advice, the owner's choice is what is written here.
The old harness at `/home/user/agent-harness` is reference only: read it, port nothing by default.

How to read this: sections 1, 2, 6, 7, 8, 9 and 10 are for the owner (plain words). Sections 3, 4 and 5 are
for the builders (exact). Every section starts with the short version.

---

## The name (advice)

**Recommended: Totality.**

- It is the moment an eclipse is complete, so it keeps the Eclipse look and the dark mood you chose.
- It also says what the product does: you give an idea, you get the *whole* thing, finished.
- It is one ordinary word anyone can say and spell. No jargon.

**Why not keep "Darkness Harness":**

- "Harness" is a word only programmers use for this, and your goal is "any person of any coding expertise".
- Harness is also the name of a large, well-known software-delivery company in the same field. A product for
  other people (decision D2) should not carry it.
- "Darkness" alone tells a new person nothing about what the app does. (For the same reason "Eclipse" must
  never be in the product's name: it is a famous programming tool. It stays as the name of the look only.)

**Two alternatives:**

| Name | For | Against |
|---|---|---|
| **Darkness** (drop "Harness") | Your own name, already on your phone's launcher; no change of mood | Says nothing about what it does; hard to find in a search |
| **Foreplan** | Says the thing you care most about: the plan comes first | Drier; does not fit the Eclipse look as well |

**Checked how:** only from general knowledge. I know of no big software product called Totality (a few
small service firms use the word), and none called Foreplan. That is not a trademark check. Before anyone
else is invited to use it, a proper check is needed (UK and US trademark registers, the Microsoft Store,
domain names). For your own use nothing blocks starting now.

**The machine names, fixed from day one (lesson L19).** Chosen once, before the first line of code, and
never changed, whatever the name on the screen later becomes:

| What | Value |
|---|---|
| Name people see | Totality |
| Machine name (repository, folders, command) | `totality` |
| Rust crates | `totality-<job>` (for example `totality-engine`) |
| Windows program | `Totality.exe` |
| App id (Tauri `identifier`; decides the updater's identity) | `dev.totality.desktop` |
| Your data folder (one folder, decision D8) | `%USERPROFILE%\Totality` (choosable at first run) |
| Record folder inside a project | `record` |
| Environment variable prefix (tests only) | `TOTALITY_` |
| The one version number | `version` in the workspace `Cargo.toml`; everything else reads it |
| First version | `0.1.0`; `1.0.0` is the finishing line |

If you pick another name, it is swapped in this table once, before milestone 0. After that it is frozen.
This document uses Totality throughout.

---

## 1. What it is and the goal

**In short: you write an idea; Totality writes a thorough plan with you, then builds the app part by part,
proves each part works, and publishes it.**

Your goal, in your words: "make it so that any person of any coding expertise is able to generate high
level profiles application to a professional standard with minimal token usage / time / work and maximum
effort / planning / building etc."

What that means for the design:

- **The plan is the product's heart.** Your words: "the plan should be the highest level and extremely
  thorough going through all the details and nuances etc. once the plan is fully thought about and recorded
  then you proceed to build, each part until its fully assembled. without a plan it becomes a low quality
  product". Nothing is built until the plan is complete, criticised by other models and approved by you.
- **Effort goes where mistakes are dearest**: into planning before building, and into proof before you look.
  Tokens are saved everywhere else (caching, slim tool results, one builder per task, not three).
- **You steer, the builders build.** Your words: "if you want to build things a certain way you should be
  able to steer the whole project that way". You can say how it must be built at any time, and every builder
  follows it.
- **Done means done.** A task counts only when its tests pass, the app starts and there are pictures. A
  project counts only when a person can do everything on its done list, and it is published.
- **Honest about money.** A price range before anything is spent, limits that stop and ask, and tokens per
  project and per day on the first screen.

What version 1 is: a Windows app, on your PC, that is excellent at **web apps and websites**. It uses
Claude plus any OpenAI-style service. It is built for you first, with nothing of yours built in, so other
people can use it later. No phone, no cloud machines, no hub in the middle.

How we know version 1 is finished: **three different web apps, from three one-paragraph ideas, each built
end to end with no hand work and published**, with the real cost, time and number of taps written down.

---

## 2. How it works, end to end

**In short: one loop. Idea, plan, approval, build, proof, finish, publish. You are asked only for decisions.**

```mermaid
flowchart TD
    A["You write the idea"] --> B["Brief and starting questions"]
    B --> C["The plan is written in full"]
    C --> D["Other models criticise the plan"]
    D --> E{"Serious points left?"}
    E -- "Yes" --> F["The plan is revised"]
    F --> D
    E -- "No" --> G{"You read it: approve, steer or ask for another look"}
    G -- "Steer or change" --> F
    G -- "Another look" --> D
    G -- "Approve" --> H["A working slice is built first"]
    H --> I["Build the next part"]
    I --> J["Proof: tests pass, app starts, pictures"]
    J --> K{"Proof and checker pass?"}
    K -- "No" --> L["Try again, or hand to another model with notes"]
    L --> I
    K -- "Yes" --> M{"Parts left?"}
    M -- "Yes" --> I
    M -- "No" --> N["Finish: use it like a person, fix what breaks"]
    N --> O["A model that can see checks the finished screens"]
    O --> P{"You look: happy?"}
    P -- "No" --> I
    P -- "Yes" --> Q["Published"]
```

Step by step:

1. **The idea.** You write a paragraph, with pictures or files if you like. Totality tidies it into a short
   brief and asks a few starting questions (only ones that change what gets built).
2. **The plan.** A planner writes the full plan: what is in and out, every screen and what happens on it
   (including empty, loading and error states), the data, the look, how it is built, the parts in order, the
   done list, the don'ts, the choices with a recommendation, and a price range. The plan is not offered to
   you until every line of the kind's completeness list is answered.
3. **The critics.** A model from a different maker reads the plan and says what is weak. The planner fixes
   it. The critic looks again. If serious points are still open, a third look is made. You can press
   **Not happy – look again** as often as you like, with a note on what worries you; each extra look shows
   its price first.
4. **You steer and approve.** You see one page: the summary, the choices, the questions, the price. The full
   plan is behind **More**. You can change anything, or add house rules ("build it this way"). Nothing is
   spent on building until you approve.
5. **The build.** A small working slice first, so something real runs early. Then each part in order. One
   builder per part, in the project folder, with tools it is allowed to use. Risky commands wait for your tap.
6. **Proof.** After each part: the tests run, the app is started, pictures are taken before and after. A
   checker from another maker reads the change against the plan. Fail: the builder tries again; a second
   fail hands it to another model with written notes on what went wrong.
7. **Finish.** When all parts are in, Totality opens the app in a hidden browser and does everything on the
   done list like a person would. What breaks is fixed. Then a model that can see checks the finished,
   composed screens against the look.
8. **Published.** You look, you approve, it is published. The record keeps what it cost, how long it took
   and how many times you were asked.

Throughout: a Stop that every builder obeys before its next action, money and token limits that pause and
ask, and one screen that always shows where things truly stand.

---

## 3. What is in version 1

**In short: 50 kept items, in eight groups. Each row says what it must do, how we know it works, and which
old files are worth reading.** Old files are under `/home/user/agent-harness/src/roundtable/` unless a
fuller path is given. "Real run" means on the owner's Windows PC, installed app, real model (lesson L4).

### 3.1 The core loop

| Id | Item | It must | It works when | Old files to read |
|---|---|---|---|---|
| C1 | The idea box and the tidy-up | Take a paragraph plus pictures and files; produce a brief of at most ten lines and at most five starting questions, each with a recommended answer | A real one-paragraph idea gives a brief the owner accepts without editing more than a line; attachments reach the planner | `harness/prep.py`, `asks.py` (the wizard part), `attachments.py` |
| C2 | The living plan | Hold the whole plan as one document (JSON as truth, Markdown for reading): summary, in and out, screens and states, data, look, stack, parts in build order with their proof, done list, don'ts, choices, questions, steering, estimate. Refuse to offer approval while any line of the kind's completeness list is unanswered. Keep every version. Carry changes into the parts they affect | The Music Player idea gives a plan where a builder reading only that plan needs no further question; the first page fits one screen; a change made after approval shows which parts are affected and the new price | `harness/plandoc.py`, `harness/orchestrator.py` (plan, revise, approve), `plans/workflow.md` |
| C3 | Critics on the plan | Send the plan to a model from a different maker; revise; look again; a third look when serious points remain (serious = would change what is built, the price or safety). **Not happy – look again** adds a look with the owner's note, price shown first. Record each point and how it was answered | A plan with three planted faults (a missing error state, a contradiction, an unpriced part) has all three found within three looks; the looks stop by themselves when nothing serious is left; the owner's extra look works and is priced | `harness/lookagain.py`, `harness/orchestrator.py` (critique), `harness/config.py` (`critic_role`) |
| C4 | The build loop, with steering | Take parts in order; give each to its job's model; run proof; send to a checker; retry once, then hand to the backup with notes. **Steering**: house rules for the project ("use this stack, this structure, this style") are in the plan, given to every builder and checked by the checker; a rule added mid-build makes a plan-change card. The engine itself knows nothing about web apps: everything specific is in the kind | A real run builds a tiny web app with no hand work; a house rule added before the build ("no frameworks, plain files") is visibly followed in every part; a rule added mid-build stops, shows what it changes, and carries on after a tap | `harness/orchestrator.py`, `harness/agent.py`, `harness/session.py` |
| C5 | The builders' tools | Read, write, edit, search, list, run a command; all inside the project folder; output shown line by line; Stop kills the whole process tree | A long `npm install` streams as it runs; Stop ends it and its children within a second on Windows; a path outside the folder is refused with a reason | `harness/tools.py`, `harness/livecmd.py` |
| C6 | Proof with every task | Run the kind's proof after each part: tests, the app starts with no console errors, pictures at desktop and phone width, before and after. Store the proof with the part | In the installed app on Windows, with nothing extra installed by hand, a part shows two pictures and a test result within a minute of finishing; a part whose page throws an error is not marked done | `harness/proof.py`, `harness/checks.py`, `harness/showit.py`, `harness/pageshot.py` |
| C7 | The done list and the finish step | Keep a list of what a person can do with the finished thing (written with the plan). At the end, do each line in a real browser, step by step; fix what breaks; do them all again | A finished app with a planted fault (a button that does nothing) is caught and repaired by the finish step without the owner noticing first | `harness/donelist.py`, `harness/donestage.py`, `harness/finishstage.py`, `harness/journeys.py` |
| C8 | A working slice first | Order the parts so the first stage is a thin app that starts and does one real thing; later stages add to it; the app starts after every stage | The first stage of a real run ends with something the owner can open and use | `harness/stages.py` |
| C9 | Stuck tasks sort themselves out | A loop guard (same action, same failure, three times) stops a builder; another maker's model reads the trail and says what went wrong; a written handover goes to the next try; a part that is too big is split | A scripted builder that repeats itself is stopped within three turns; in a real run a failed part is finished by the backup using the handover | `harness/breaker.py`, `harness/unstick.py`, `harness/handoff.py` |
| C12 | Kinds | One recipe folder per sort of software: questions, completeness list, prompts, proof, how it starts, how it is published, example ideas, estimate figures. Version 1 ships **Web app** and **Website**. Adding a kind is adding a folder, never changing the engine. Example ideas can be added freely | Both kinds build a real app; a new made-up kind dropped in as a folder is picked up and used by the planner with no code change | `kinds/model.py`, `harness/kindstage.py`, `kinds/builtin/web-app/`, `kinds/builtin/website/`, `plans/kinds.md` |
| C13 | The Look step | Before building: three looks to choose from, shown as pictures; the choice becomes a design file every part follows; choices in the plan carry example pictures where that helps | A real run shows three clearly different looks; the built app matches the chosen one (checked by A2) | `harness/look.py`, `harness/lookstage.py`, `harness/examplepics.py` |
| C16 | Project memory and the repository's own rules | A small memory file per project (facts learned while building), and any rule files found in the repository, given to every builder | A fact a builder records in part 2 (for example the test command) is used unprompted in part 5 | `memory.py`, `harness/reporules.py` |
| C17 | Work on your own GitHub repositories | Pick one of your repositories; fetch it; work on a branch; send it back as a pull request; get the latest. Never pushes to the main branch without a tap | A real private repository of the owner's is fetched to the PC, changed by a small plan, and arrives as a pull request with green checks | `ghrepos.py`, `harness/repostage.py`, `harness/gitview.py`, `ci.py`, `harness/setupdecl.py` |

### 3.2 Models and money

| Id | Item | It must | It works when | Old files to read |
|---|---|---|---|---|
| M1 | One way to talk to every maker | Two clients behind one shape: Claude (its own API, written by hand) and any OpenAI-style service (one client, a table of services). Streaming, tools, pictures in, usage out, the same errors | The same tiny tool-using task passes on Claude and on two different OpenAI-style services in a real run | `providers/base.py`, `providers/anthropic_provider.py`, `providers/openai_compat.py`, `providers/catalog.py`, `providers/manage.py`, `providers/scripted.py` |
| M2 | Jobs, backups and the recommended set-up | Say who plans, who builds, who checks, who criticises, who looks at pictures; a backup chain for each; one click sets the recommended set-up for the keys you have. The checker and critic default to a different maker from the builder | With one Claude key and one other key, one click gives a working set-up; the Models page says in a sentence who does each job and why | `harness/config.py`, `routing.py`, `recommended.py` |
| M3 | The estimate before a build | Show a likely range (low to high) for money, tokens and time before anything is spent, from measured runs of the same kind; say when it is still a guess | After the three finishing-line apps, each real cost falls inside its shown range | `harness/estimatedefaults.py`, `harness/imageprice.py`, `harness/plandoc.py` (estimate) |
| M4 | Money limits that stop and ask | A limit per run and per day, in money and in tokens; reaching one pauses cleanly and shows a card; nothing is lost | A real run with a low limit pauses at it, and carries on from the same place after a tap | `harness/moneystage.py`, `harness/usage.py` |
| M5 | The real balance check | Read the service's own balance or credit where it offers one, before and after a run, and show any gap from our count. Where a service offers none, say so | On a service with a balance address, the gap between our count and theirs after a real run is shown and is under 5 % | `providers/balance.py`, `providers/prices.py` |
| M6 | A refused key never leaves a job stuck | A refused key, no credit or a refusal by the model: try the same model through another service if one is set, else the backup; show a card; never sit on "Planning…" | With a deliberately wrong key in a real run, a card appears within seconds and the job carries on through the backup | `keyhealth.py` |
| M7 | Choosing which models may be used | One screen: switch a model or a whole maker off, everywhere or for one project. One mechanism, not three | A model switched off is never called again (checked in the record); a project kept to one maker uses only that maker | `harness/modelswitch.py`, `harness/onlymodels.py`, `harness/makers.py` |
| M9 | Prompt caching shown and used | Arrange every request so the unchanging part comes first and is cached; choose how long it is kept from how far apart the calls are; show one Cache line and what it saved | In a real build, cached reads are over 70 % of input tokens after the first call of each part; the saving shown matches the service's usage figures | `providers/cachefacts.py`, `harness/cachebook.py`, `plans/caching.md` |
| M10 | The token saver and the summariser | Slim big tool results before a model reads them (long logs, big files, repeated output); when a conversation grows past its budget, hand over to a fresh one with a written summary | The same part built with and without the saver gives the same result for measurably fewer tokens; the saving is recorded | `harness/saver.py`, `plugins/builtin/compactor.py` |

### 3.3 The Windows app

| Id | Item | It must | It works when | Old files to read |
|---|---|---|---|---|
| W1 | The app itself | One window, one process, starts in under a second, per-user install with no admin prompt; no local web server | Installed on the owner's PC: cold start under one second to a usable Home; memory under 200 MB idle | `desktop.py`, `ui/server.py` (the list of services, as a checklist of what the screens need) |
| W2 | Home | Every project with one line of where it stands; what waits for you; what just happened; tokens and money today | The owner can tell in five seconds what needs them; a stopped run says Stopped | `ui/roundtable.py`, `ui/hall.py`, `ui/static/hall.js`, `ui/static/needs.js` |
| W3 | Needs-you cards | One shape for every question: a short heading, two to four buttons, details behind More. A tap answers at once | Every card in a real run is answered with one tap, shows its result within a second, and never comes back | `asks.py`, `asktimer.py` |
| W4 | The project page | The plan, the parts, the words as they are written, each part's steps, the app running live, the proof pictures | During a real build the owner can watch a part being written and open its pictures without leaving the page | `harness/session.py`, `harness/streamlog.py`, `ui/live.py`, `ui/static/plan.js`, `watch.js`, `proof.js` |
| W5 | The chat | A chat per project and one for everything; answers as it writes; anything that spends or changes the plan becomes a card first | Ten real messages in a row, including "change the plan so that…" and "what did part 3 cost?", all answered correctly in the installed app | `chat.py`, `chatstore.py`, `attachments.py` |
| W6 | Keys and settings through forms | Keys entered in a form, kept in Windows' own key store, never in a file; one list of every service with a Test button | A key typed in the form works after a restart and appears in no file under the data folder (searched) | `core/secrets.py`, `integrations.py`, `ui/static/settings.js` |
| W7 | The Tools page | Show what this PC has for building web apps (Git, Node, the browser for pictures) and fetch what is missing with a progress bar, no admin prompt | On a PC with none of them, one tap makes all three ready; a real build then runs | `prereq.py`, `installprogress.py` |
| W9 | Search | One box that finds a project, a plan line, a part, a chat line, a note or a document you added, as you type. Plain word search, on the PC, no outside service | A word from an old plan is found in under 100 ms across twenty projects | `search.py`, `recall.py`, `documents.py` |
| W10 | The Eclipse look | The dark look, as design tokens and a short design guide every screen follows | Every screen passes the guide's checklist; text contrast meets WCAG AA | `ui/static/style.css`, `docs/desktop-design.md` |
| W12 | News and notifications | Windows notifications in five kinds (needs you, finished, stopped, money, update), each with a switch | A card raised while the window is hidden shows a Windows notification that opens the card | `notify.py` |
| W13 | To-dos as buttons and the What's new card | Anything waiting for the owner is a button in the app, never an instruction to go elsewhere; a short card after each update | After an update the card shows once; no screen tells the owner to type a command | `todoactions.py`, `ui/whatsnewapi.py` |

### 3.4 Art

| Id | Item | It must | It works when | Old files to read |
|---|---|---|---|---|
| A1 | Specialised picture makers | Make pictures (looks, icons, backgrounds) with image models, priced first: through the OpenAI-style client's image route, plus a small adapter for Retro Diffusion (pixel art) | A real Look step produces three pictures and records their price | `providers/chat_images.py`, `providers/retrodiffusion.py`, `harness/imageprice.py` |
| A2 | The art checker | A model that can see looks at the finished, composed screen against a checklist and the design file; what it flags is fixed and checked again, before the owner is asked | A screen with two planted faults (overlapping text, a wrong colour) is flagged and repaired in a real run | `harness/visualreview.py` |

### 3.5 Tools for the builders

| Id | Item | It must | It works when | Old files to read |
|---|---|---|---|---|
| T2 | Web search for builders | Let a builder look up real documentation instead of guessing; results slimmed; counted in the cost | A part needing a library released after the model's training is built correctly from looked-up documentation | `harness/websearch.py`, `docs/web-search.md` |
| T3 | Skills | Short written know-how files, given to a builder only when its part is about that thing | A part about, say, offline storage receives that skill and no other (seen in the record) | `skills.py` |
| T4 | What this computer can't do | Tell builders the machine's facts (Windows, which shell, which tools, screen or none) at the start of every part | No builder in a real run tries a command this PC cannot run more than once | `harness/machinefacts.py` |
| T5 | Everything it needs, inside or fetched by itself | The installed app can run tests and take pictures with no hand installs: pictures through a pinned headless Chromium (chrome-headless-shell) fetched into the app's own tools folder, never Edge (the owner's rule); a pinned Node and Git fetched the same way | On a fresh Windows user account, install, add a key, build a tiny app: no manual step | `pyexec.py`, `harness/picmaker.py` (for what went wrong, not as a model) |

### 3.6 Safety and permissions

| Id | Item | It must | It works when | Old files to read |
|---|---|---|---|---|
| S1 | Ask me first | Read each command properly (what program, what it touches, where) and ask only for risky ones; the card says in plain words what it will do | The real commands from the old runs, kept as test cases, give no false card and no missed risky command | `harness/gate.py` and its tests `tests/test_gate*.py` (the cases matter more than the code) |
| S2 | What each job may do | Four presets per job: read only, ask every time, careful, free inside the project | A read-only checker cannot write, proven by a test and seen in a real run | `harness/perms.py` |
| S3 | Full permission with a hard list | "Allow everything in this project", except a fixed list that always asks: deleting or writing outside the project, anything touching keys, pushing to a main branch, publishing, spending past a limit | With full permission on, each hard-list action still raises a card | `harness/fullperm.py` |
| S4 | Keys kept away from the builders | Every program a model starts gets a cleaned environment; keys live in Windows' key store and in memory only | A command that prints its environment shows no key in a real run | `harness/safeenv.py`, `core/secrets.py` |
| S5 | Looking for keys before anything leaves | Files, history and chat lines are searched for keys and passwords before a push, a publish or a model call | A file with a made-up key in a known format blocks a push with a clear card | `harness/fullperm.py`, `chat.py` (the key checks in each) |

### 3.7 The record

| Id | Item | It must | It works when | Old files to read |
|---|---|---|---|---|
| I1 | A record of every run | For each part: cost, tokens (in, out, cached), time, model, passed first time or not, number of owner taps. Nothing changes by itself; the owner can read it as a small table | After a real run the table matches the service's own usage figures | `improve/lab.py`, `harness/eventlog.py` |

### 3.8 Releasing and updates

| Id | Item | It must | It works when | Old files to read |
|---|---|---|---|---|
| R1 | The Windows installer and its build | GitHub builds the installer on Windows and makes the release | A tagged build produces `Totality-Setup-<version>.exe` that installs with no admin prompt | `packaging/installer.iss`, `.github/workflows/app.yml` |
| R2 | The upgrade test | Before a release: install the last release, make a project, upgrade, check nothing was lost | The release job fails if a project made in the last version does not open in the new one | `.github/workflows/app.yml` (the `upgrade-test` job) |
| R3 | The app updates itself | Find, download, check the signature of and install the new version, with one tap | The installed app moves itself from one version to the next on the owner's PC | `updater.py` |
| R4 | Tests with stand-in models | A scripted model client so the whole loop runs in tests with no network and no keys; the Windows job stays under ten minutes | Every change runs the suite on Windows first | `providers/scripted.py`, `tests/` |
| R5 | The devlog, the handoff and the notes for the owner | Every piece of work written down: DEVLOG, HANDOFF, notes for the owner, the gaps list | A new session can pick the work up from the files alone | `DEVLOG.md`, `HANDOFF.md`, `plans/notes-for-owner.md`, `plans/gaps.md` |

---

## 4. Architecture

**In short: one Windows program. A Rust core that owns everything; web pages inside it that only show and
ask. One folder of data on the PC. Two model clients. No server, no hub, no second brain.**

Versions of libraries are checked when milestone 0 starts and pinned then; where a name is given below
without a version, that is deliberate (verify at implementation).

### 4.1 The shape

- **Tauri 2.** The core is Rust; the screens are HTML, CSS and TypeScript in the system WebView2.
- **One process, one brain** (lesson L8). The core holds all state. The screens hold none: closing and
  reopening the window loses nothing.
- **Screens**: TypeScript, Svelte and Vite (a build step, run by CI and the builders, never by the owner).
  The types the screens use are generated from the Rust types, so the two cannot drift.
- **Async runtime**: tokio. HTTP: reqwest with rustls. Storage: files plus SQLite (rusqlite, bundled).

### 4.2 The crates

One Cargo workspace. A crate may depend only on crates above it in this list.

| Crate | Its job |
|---|---|
| `totality-types` | Shared types and ids (project, plan, part, card, event, money). No logic. The source of the generated TypeScript types |
| `totality-store` | The data folder: the event log, snapshots, the SQLite index, the key store (Windows Credential Manager), atomic writes, file locks. The only crate that touches the disk outside a project's `work` folder |
| `totality-guard` | Permissions: the command reader, the presets, the hard list, the key scanner, the cleaned environment. Pure and heavily tested; written first (lesson L14) |
| `totality-models` | The model clients: `claude`, `openai_compat`, `images`, `scripted` (tests); the catalogue of models, prices and cache rules; usage in one shape; retries and backups |
| `totality-money` | The ledger (every call's tokens and cost), limits, the daily count, estimates from measured runs, the balance check |
| `totality-tools` | The builders' tools: read, write, edit, search, list, run. The process runner (Windows Job Objects, streaming output, Stop). Fetching and checking Node and Git |
| `totality-proof` | Starting the built app, driving its own headless Chromium over the DevTools protocol, pictures, the done-list journeys, running tests |
| `totality-git` | Local git (the bundled `git.exe`), and a small GitHub REST client: backup, own repositories, pull requests, checks, Pages |
| `totality-kinds` | Reading kind folders, skills, project memory, repository rules, machine facts |
| `totality-engine` | The loop itself: brief, plan, critics, approval, stages, the build loop, checker, retry and handover, finish, the art check, publish. A state machine driven by events |
| `totality-app` | The Tauri program: commands, event streams, window, tray, notifications, the updater. Thin: it translates between the screens and the engine and decides nothing |

Rules: `engine` contains nothing specific to web apps (that lives in kind folders, C12). `app` contains no
logic. Only `store` writes records; only `tools` and `proof` start programs; only `models` talks to a model.

### 4.3 The data on disk

One folder (decision D8), readable without the app, backed up by copying it.

```
%USERPROFILE%\Totality\
  settings.json              the app's settings (no keys, ever)
  models.toml                jobs, backups, which models are on; prices and cache rules
  preferences.md             your standing house rules, for every project
  index.db                   search and Home; rebuilt from the files if deleted
  device.json                this PC's public key and name
  tools\                     pinned Node and Git, fetched and checksum-checked
  kinds\                     your own kind folders (built-in ones are inside the app)
  skills\                    your own skills
  projects\
    <slug>\
      work\                  the app being built: its own git repository; the only place builders write
      record\
        project.json         name, kind, state, created
        events.jsonl         the truth: every event, in order, append-only
        run.json             the current run and its heartbeat
        idea\                the idea, pictures, files, the brief
        plan\                plan.json (truth), plan.md (for reading), versions\, critics\
        look\                the three looks, design.md
        parts\<n>\           part.json, the conversation, proof\ (pictures, test output), handover.md
        finish\              journeys, the art check
        chat\                the project's chat
        memory.md            what the builders learned
        ledger.jsonl         every model call: tokens, cost, model, time
  chat\                      the chat for everything
  logs\                      the app's own logs (keys scrubbed)
```

- **One source of truth** (lesson L2): `events.jsonl`. Every screen state is worked out from it. `plan.json`
  and `part.json` are snapshots that can be rebuilt from it.
- **Heartbeat**: a running engine writes `run.json` every five seconds. On start-up, and whenever the
  heartbeat is older than twenty seconds, the run is marked **Stopped** with a **Carry on** button. A screen
  never shows "Building" without a live heartbeat.
- **`record` is never inside `work`**, so the harness's notes can never be published with the app.
- **Keys** are in Windows Credential Manager (the `keyring` crate), named `totality/<service>`. Never in
  this folder.
- **The folder format has a version number** in `settings.json`; a change of format is a migration with a
  test (R2 checks it).

### 4.4 The model clients

Two clients behind one trait (`Model::stream(request) -> events`), plus a scripted one for tests.

**Claude (written by hand; there is no official Rust kit):**

- Plain HTTPS to the Messages API, always streaming (server-sent events).
- Thinking is left to the model (adaptive); depth is set with the effort setting per job, in `models.toml`.
- Tools: our own definitions with strict schemas; tool choice is always "auto" (newer models refuse a forced
  tool); several tool calls in one answer are run together and returned in one message.
- The plan and other structured answers use structured output with a JSON schema, then are validated; one
  repair try, then the backup model.
- The conversation is **append-only**: thinking blocks are passed back unchanged, history is never edited or
  trimmed. To shorten, start a fresh conversation from a written summary (M10).
- Every answer's stop reason is checked: a cut-off (token limit) carries on; a refusal goes to the backup
  with a card (M6).
- Tokens are counted with the service's own count address, never guessed.
- Rate limits and overload: wait and retry with the service's stated delay, shown as "waiting for the
  service", never silent.

**OpenAI-style (one client):**

- Chat completions with tools and streaming, driven by a table of services in `models.toml`: address, key
  name, how usage is reported, whether it takes pictures, tools, JSON schemas, an effort setting, and whether
  it offers a balance address. Adding a service is adding a row.
- Differences between services are handled from that table, never by `if service == …` in the engine.
- Pictures out (A1) use the same client's image route; Retro Diffusion is one small adapter behind the same
  `Images` trait.

**Both:** usage is turned into one shape (input, output, cache written, cache read, cost); every call is
written to the ledger before its result is used; model ids appear only in `models.toml` and tests.

### 4.5 Caching and token limits

- **Cache-friendly by construction.** Every request is laid out: tools, then the job's instructions, then
  the project's fixed context (plan extract, design file, house rules, machine facts), then the
  conversation. Nothing that changes (times, ids, counters) goes before the last cache mark. Tools are
  listed in a fixed order.
- **How long**: five minutes by default; one hour when calls in this conversation are five to sixty minutes
  apart (waiting on a card, long tests); off when they are further apart. The rule and its tests are in
  `plans/caching.md` of the old harness.
- **Checked**: if cached reads are zero on the second call of a conversation, a test fails in CI and a line
  is written to the gaps list in a real run.
- **Context budget per call**, set per job in `models.toml`. Tool results are slimmed before they are added
  (long output keeps head and tail and a count; repeated lines are folded; a big file is read in ranges).
  Past the budget, the builder writes a handover and a fresh conversation starts from it.
- **Each part's builder gets only what its part needs**: its part of the plan, the design file, the house
  rules, memory, the skills that match. Not the whole plan, not other parts' conversations.
- **Limits** (section 7): per run and per day, in tokens and money, checked before every call.

### 4.6 Permissions and "ask me first"

- **Commands as lists first.** The builders' `run` tool takes a program and a list of arguments, with no
  shell in between. That makes reading a command exact and removes most Windows shell trouble (lesson L7).
- **Shell lines when needed** (pipes, redirection) are PowerShell, and are read with PowerShell's own parser
  (a small helper kept running), not with patterns. What cannot be read is asked about.
- **The decision** is made in `totality-guard` from: the program, its arguments, every path it touches (made
  absolute; inside `work` or not), network use, and the job's preset (S2). Result: allow, ask, or refuse
  with a reason the model is told.
- **The hard list** (S3) always asks, whatever is allowed: writing or deleting outside `work`, anything that
  reads the key store or a key-like file, pushing to a main branch, publishing, installing system-wide,
  spending past a limit.
- **Test cases first**: the real commands from the old runs (in `tests/test_gate*.py` and the old devlog)
  become the guard's test table before any engine code is written.
- **Cleaned environment** (S4): every started program gets a short allow-list of variables. Git's access to
  GitHub is given per command through a helper, never left in the environment or in git's settings.
- **Stop** (lesson L15) is one flag in the core. Every builder checks it before each model call and each
  tool call; running programs are killed as a tree. The screen shows "Stopped" only when the core confirms.
- **Signed decisions** (lesson L20): at first run the PC makes its own key pair (Ed25519; the private half
  in the key store). Every owner decision (approve, allow, spend more) is recorded with the device's name and
  signature. Version 1 has one device; the shape is there so a phone later is a second key, not a redesign.

### 4.7 How the screens talk to the core

- **Requests**: Tauri commands. Each returns within 100 ms with one of: done, refused (with a plain reason
  and what to do next), or accepted (the work carries on in the background and reports through events).
  Slow work is never done inside a command (lessons L1, L17).
- **Streams**: one event channel per open project (plan changes, part steps, the words as they are written,
  cards, the heartbeat) and one for Home. A screen that reconnects asks for the state and then follows events.
- **Buttons**: a button exists only while the core says its action is possible. A tap shows "Saving…" at
  once, then the core's answer.
- **Security**: the main window loads only the app's own pages, with a strict content policy and the
  smallest set of Tauri permissions. The app being built is shown in a separate window with no access to the
  core at all.
- **Short first** (lesson L3): every page is a title, one sentence, what waits for you; the rest is behind More.

### 4.8 The build and test tools it runs

For web apps and websites (the only kinds in version 1):

- **Node**: a pinned version fetched into `tools\` and checked against a checksum. Used for `npm`, the
  project's own tests and its dev server.
- **Git**: a pinned portable Git fetched the same way.
- **The browser**: a pinned chrome-headless-shell (about 100 MB), fetched on first use into the tools folder and
  driven without a window over the DevTools protocol from `totality-proof`. Never Edge: the owner asked for that
  ("don't use Edge, use something else"), and the old app's Edge pictures were what prompted it.
- **Proof for a part** (from the kind's recipe): run the tests; start the app (dev server or open the page);
  wait until it answers; fail on console errors; take pictures at two widths; stop the app.
- **Journeys** (the finish step): each done-list line is a short list of steps (open, click, type, expect).
  They are written by a model, run by `totality-proof`, and kept so they can be run again after every fix.
- **What ships inside the installer** (lesson L16): the program, the screens, the built-in kinds, skills and
  prompts. Nothing else. Node, Git and the headless browser are fetched on first use by the Tools page; WebView2 (only the app's own
  window) comes with Windows (the installer carries the small WebView2 starter for older PCs). This list is checked by a
  test on the installed app, not the source.

### 4.9 Git and GitHub

- **Every project's `work` folder is a git repository** from the first part. Each part is one commit with
  the part's name; a failed try is never committed to the main line.
- **GitHub is optional** (decision D8). Without an account, everything works except backup, own repositories
  and publishing to Pages.
- **Connecting**: a fine-grained token entered in the keys form (W6). Kept in the key store.
- **Backup**: a private repository per project for `work`, pushed after each passed part. The `record`
  folder is backed up only if the owner switches that on (it can contain the idea and chat), to a separate
  private repository, after the key scan (S5).
- **Own repositories** (C17): list, fetch into `projects\<slug>\work`, branch `totality/<plan>`, pull
  request when the plan's parts pass, read the checks, get the latest. The repository's own rule files are
  given to builders (C16).
- **Publishing a web app**: the kind's recipe says how. Version 1: GitHub Pages from the project's
  repository (see open question 2). Publishing is on the hard list: always a card, after the key scan.

### 4.10 Releases and updates on Windows

- **One version number** in the workspace `Cargo.toml`. The Tauri settings, the installer and the About
  screen read it. A test fails if any other version number exists.
- **The build**: GitHub Actions on a Windows runner: tests, then the installer (NSIS, per-user, no admin
  prompt) as `Totality-Setup-<version>.exe`.
- **Updates**: Tauri's updater. Each release carries a signed update file; the app checks the signature with
  a public key built into it. The signing key is a repository secret, made once through GitHub's own form.
- **The upgrade test** (R2) runs before the release is made: install the last release, make a project with
  the scripted model, upgrade, check the project opens and its record is whole.
- **Testing the installed app** (lesson L16): the release job installs the installer on the runner and runs
  a smoke build with the scripted model. Then the same installer is tried on the owner's PC before the
  milestone is called done.
- **Windows' "unknown publisher" warning** needs a paid signing certificate. Not needed for the owner's own
  use; needed before other people are invited (open question 4).
- **Nothing is released without the owner saying so**, unless they give standing permission as before.

---

## 5. Rules from the lessons

**In short: twenty rules. A builder who breaks one has not finished the job.** All twenty were agreed.

| # | Rule for builders | How it is enforced |
|---|---|---|
| L1 | Every tap is answered within a second: done, refused with why, or accepted. No button is shown that nothing is listening for | Commands return an answer type; a test taps every button with the engine stopped and expects a plain refusal |
| L2 | One source of truth for a run, with a heartbeat. No heartbeat: the screen says Stopped by itself | `events.jsonl` and `run.json`; a test kills the engine mid-run and checks Home within 20 seconds |
| L3 | A screen starts with a title, one sentence and what waits for the owner. Anything else needs a written reason to be on the first screen | The design guide's checklist, run on every screen in review |
| L4 | Nothing counts as built until it has run in the installed app on the owner's PC with a real model. One proven feature before the next starts | Every milestone ends with a named proof on the PC; the devlog entry carries it |
| L5 | Every feature must answer: does this make a finished app better, cheaper or less work for the owner? If not, it goes in "Later" | The answer is the first line of the feature's brief |
| L6 | The measure is finished apps with no hand work, never a count of features | Section 6's finishing line; releases are judged on it |
| L7 | Windows first. Develop and test on Windows on every change. Linux is the extra | CI's first and required job is Windows; paths go through one helper; no shell scripts |
| L8 | One brain, on the PC. Anything else is a window onto it over one kind of link | The crate rules in 4.2; no second store of state anywhere |
| L9 | Build where the tools and the screen are: the PC. No cloud worker in version 1 | Nothing in the engine assumes another machine |
| L10 | An estimate comes from measured runs of the same kind, shows a range, and is checked against the real figures after | Section 7; the record keeps estimate against actual for every run |
| L11 | Tokens per project and per day are on the first screen, with a daily limit that stops and asks | W2, M4; checked before every model call |
| L12 | The Models page says plainly who does each job and why. A change of model is always shown, never silent | Every switch (backup, refusal, key trouble) writes an event and a feed line |
| L13 | Anything visual is checked as the finished, composed screen by a model that can see, before the owner is asked | A2 runs in the finish step and after any part that changes the look |
| L14 | The permission reader is built and tested first, with the real commands from the old runs as its cases | Milestone 0; the guard's test table |
| L15 | Stop is one switch every helper checks before each action, and it is confirmed back | 4.6; a test presses Stop mid-tool and checks nothing runs after |
| L16 | Decide exactly what ships in the installer, and test the installed app, not the source | 4.8's list; the release job's installed smoke test |
| L17 | A tap shows its result at once (Saving…, Saved, Try again). Slow work happens after, in the background | 4.7; no command may wait on a model, the network or the disk |
| L18 | If the harness can't do a step, that step is the next thing to build, or it is in the gaps list the same day | `plans/gaps.md`; a hand step in a finishing-line run means the run does not count |
| L19 | The name, the folder names and one version number are chosen before the first line is written | The table at the top; the one-version test |
| L20 | Every device has its own key and signs what it sends | 4.6; decisions are stored signed from version 0.1.0 |

House rules for the builders, carried over: keep the devlog and the handoff; commits carry no credit lines
and no model names; keys only through the form; plain British English in anything the owner reads; the
owner never leaves the app; test on the owner's PC through Remote Control; art by image models, never
hand-drawn; nothing released without the owner's word.

---

## 6. Build order

**In short: ten small milestones. Each ends with something proven on your real Windows PC. Milestone 1 is
the whole loop making one tiny web app; the last is the three-apps finishing line.**

Effort is in builder-days (one builder working well for a day) and is rough. The proof on your PC is part
of each milestone, not after it. Real-run costs are in section 7.

| # | Milestone | What is built | Proven on your PC when | Effort |
|---|---|---|---|---|
| 0 | **Groundwork** | The name frozen. The repository, the workspace, CI on Windows. An empty app that installs and updates itself. The data folder and the event log. The permission reader with the old runs' real commands as tests. The process runner with Stop | You install 0.0.1, it opens in under a second, and it updates itself to 0.0.2 with one tap. The guard's tests pass on Windows | 4–6 |
| 1 | **The core loop, one tiny web app** | The Claude client. The keys form. The builders' tools. A short plan, approve, build the parts, proof (tests, starts, one picture), done. A hard money and token cap. One plain screen | From one sentence ("a tip calculator"), the installed app plans, builds and shows a working page with its picture, with no hand work, under the cap | 8–10 |
| 2 | **The plan, in full** | The full plan document and its completeness list. The idea box and tidy-up. The OpenAI-style client. Critics: two looks, a third when needed, "Not happy – look again". Steering and house rules. Plan versions. The first-page summary | The Music Player paragraph gives a plan you approve; a planted fault is caught by a critic; a house rule you add appears in the plan and in the builders' instructions | 8–10 |
| 3 | **Proof and finish** | Before-and-after pictures at two widths. The checker from another maker. Retry, the loop guard, the handover, splitting a part. A working slice first. The done list and the finish step's journeys. Project memory | A mid-sized web app is built from an approved plan; a planted broken button is caught and fixed by the finish step; a failed part is finished by the backup | 10–12 |
| 4 | **Honest money and tokens** | The ledger and the record. Tokens and money per project and per day on Home. Limits that pause and carry on. Caching used and shown. The token saver. The estimate as a range. The balance check. Refused keys. The Models page and switching models off | A real build pauses at a low limit and carries on after a tap; cached reads are over 70 %; our count is within 5 % of the service's | 7–9 |
| 5 | **The app around it** | Home, Needs-you cards, the project page (plan, watching, proof), the chat, search, Windows notifications, to-dos as buttons, What's new. The Eclipse look and its guide | You run a whole build using only Home, cards and the project page; ten real chat messages are answered; search finds an old plan line | 10–12 |
| 6 | **Look and art** | The Look step (three looks, the design file, example pictures on choices). The picture makers. The art checker on the finished screens | You pick one of three real looks; the built app matches it; a planted visual fault is caught before you are asked | 6–8 |
| 7 | **Kinds and know-how** | Kinds as folders (Web app, Website), with example ideas. Skills. Web search. Repository rules. Machine facts. The Tools page (Node, Git, the headless browser) | A website is built from the Website kind; on a fresh Windows account one tap makes the tools ready and a build runs | 6–8 |
| 8 | **GitHub and publishing** | Connect GitHub by form. Backup. Your own repositories: fetch, branch, pull request, checks. The key scan before anything leaves. Publish a web app. Full permission with the hard list; the four presets | One of your private repositories gets a real pull request from a small plan; a built app is published with one tap after a card | 7–9 |
| 9 | **Ready to release** | The upgrade test. Signed updates. The installed-app smoke test. A clean first run with nothing of yours built in. A safety pass over permissions, keys and the hard list. The gaps list emptied or moved to Later | 0.9.0 installs on a fresh Windows account, takes a key, and builds the milestone 1 app with no help | 5–7 |
| 10 | **The finishing line (1.0.0)** | No new features. Three one-paragraph ideas, three different web apps (the Music Player first), each built end to end and published. Every hand step found becomes a fix and that app is run again | Three published apps, each with its record: estimate against real cost, time, tokens, number of taps, and "no hand work" | 6–10 |

Total: roughly 77 to 101 builder-days. With several builders working side by side on separate crates (they
are split so two never share a file), the calendar time is a fraction of that; the proofs on your PC are
what set the pace.

Order matters: milestones 0 to 3 are strictly in order. 4, 5, 6 and 7 can overlap once 3 is proven. 8 needs
4. 9 and 10 are last.

---

## 7. Costs and limits

**In short: you see a price range before anything is spent, limits stop and ask, and every figure here is
a starting guess until real runs replace it.**

**What a run should cost (starting guesses, lesson L10):**

| What | Likely range | From |
|---|---|---|
| A full plan with two or three looks by critics | $1 to $4 | Worked out from token counts; not measured |
| Building one part (build, proof, check) | $0.30 to $1.50 | Worked out; depends most on which model builds |
| A small web app, idea to published (6 to 14 parts) | **$5 to $20**, 1 to 3 hours | The old kind's figures (6 to 14 parts) with a top-tier builder; the old Music Player run used a much cheaper builder and paused at $1 |
| The Look step's pictures | $0.10 to $1 | The old harness's real image spend |
| The whole finishing line (three apps, with reruns) | $40 to $100 | Three apps plus fixes |
| Building Totality itself, real-run proofs only (milestones 1 to 9) | $30 to $80 | Small apps, many times |

These are shown in the app as "a guess" until five real runs of the same kind exist. After that the range
is the measured low and high, and the app says "from N real runs".

**How the estimate is shown:** on the plan's first page, one line: *Likely $6 to $14, about 1½ to 2½ hours,
4 to 9 million tokens (a guess: 2 real runs so far).* Behind More: the figure per part. After the run, the
record shows the estimate beside the real figures, and the balance check beside our count.

**The limits (defaults, all changeable in Settings):**

| Limit | Default | What happens |
|---|---|---|
| Per run | The top of the estimate plus a quarter | Pauses, shows a card: carry on with $X more, or stop |
| Per day, money | $25 | Pauses every run, shows a card |
| Per day, tokens | 30 million (all kinds added up, cached reads included) | Pauses every run, shows a card |
| Warning | At 70 % of any limit | A line on Home; nothing stops |
| One model call | The job's context budget (4.5) | The builder hands over to a fresh conversation |
| Tries per part | Two by the builder, one by the backup | Then a card: split it, change the plan, or stop |
| Critic looks | Two, a third when serious points remain | More only when you ask; each priced first |

The daily token limit is the answer to the 1.1 billion tokens that went by unnoticed: that week would have
stopped and asked on its first day.

**Where tokens are saved without losing quality:** caching (4.5), slim tool results, one builder per part,
each builder given only its part's context, the checker reading the change and not the whole project,
critics on the second look reading only what changed.

---

## 8. Later, not now

One line each. None of these is started until version 1 has passed its finishing line.

- C10 Several tasks at once: more builders side by side ("more can be added later").
- C11 Undo a task and try another way.
- C14 Make it like this: a web page or repository as a reference.
- C15 Ship it as an installer, APK or mod.
- C18 Play-testing games.
- C19 Follow-up questions and changes on a finished task.
- M8 The checking dial: rival plans, best of several builds, a panel of checkers.
- M11 Claude Code and Codex as workers on your subscriptions.
- M13 Cheaper times and cheaper routes.
- W8 Files, editor, previews, command line and git history, as an option you can switch on ("make it an option").
- W11 Other languages and right-to-left.
- W14 The gallery of finished work.
- W16 Autopilot: cards answered for you within limits.
- W17 Work that starts by itself (schedules, triggers).
- W18 Backups to a folder, tidy-up and moving the data folder.
- P1 and P2 The phone, as a thin window onto the PC (decision D7), with P6 its updates.
- H1 The private GitHub hub as a notebook between sessions.
- A3 The asset finder.
- A4 Sound, music and voices.
- T1 Tool servers (MCP) for jobs.
- G1 Plug-ins in a box.
- G3 Claude Code sessions joined to the hub.
- I2 Suggestions tested on past tasks; I3 model health checks; I4 learning with an allowance.
- More kinds (browser game, Windows app, Android app, Godot game, Java mod), each added only by building a real one.
- A cloud helper the PC controls (decision D3).

## 9. Left out

The board and typed shortcuts (C20); the proof run (C21); costs in pounds (M12); counts, timelines and
traces (M14); named agents with faces (W15); talking to it (W19); the harness running on the phone itself
(P3); the phone answering chat by itself (P4); the iPhone page (P5); commands through the hub (H2); the phone
and PC as one (H3); moving a project between machines (H4); the live view of a build elsewhere (H5); the
office (A5); the plug-in list and Make a plug-in (G2); the harness repairing its own code (I5); old names
kept working (R6); the phone's own download build (R7).

## 10. Open questions for the owner

Only the ones that change what gets built. Each has a recommendation; none blocks milestone 0 except the first.

1. **The name.** Totality, Darkness, or Foreplan? Recommended: Totality. It is frozen at milestone 0.
2. **Where are finished web apps published?** Recommended: GitHub Pages, from the project's repository,
   because you already have GitHub and it needs no new account. Note: a published page is public, and Pages
   from a private repository needs a paid GitHub plan. The alternative is a hosting service with its own key.
3. **Which second service's key will you use?** Critics and checkers should come from a different maker than
   the builder. Recommended: one OpenRouter key, since it reaches many makers through the one client. Any
   OpenAI-style service works.
4. **The new repository: public or private?** Private is recommended until the finishing line (the app's
   updater then needs a read-only token built in, as your other apps do). And a code-signing certificate
   (to remove Windows' "unknown publisher" warning) is only needed before other people are invited: later?
5. **The daily limits.** $25 and 30 million tokens a day as the starting defaults: right for you, or lower?


## Decisions taken after this was written (30 November 2026)

All open questions answered with the recommendation: the name is **Totality**; web apps publish to GitHub Pages;
the second service is one OpenRouter key; the new repository is private until the finishing line (signing
certificate later); daily limits $25 and 30 million tokens. The app's own window keeps Tauri's WebView2; pictures
and journeys use the app's own headless Chromium, never Edge. The living copy is the owner's doc "Totality: the
rebuild plan".
