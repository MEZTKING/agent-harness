# What the harness couldn't do yet

(Roundtable Hold is Darkness Harness from 1.0.0; older entries keep the old name.)

The owner's rule (26 November 2026): when a job meant for Roundtable needs something it
can't do, add it to Roundtable, or write it here with what happened and where it
belongs. Newest first. Move an item to "Fixed" with the commit when it's done.

## Open

- **1.7.7, the art checker: what's left** (29 November; `harness/visualreview.py`): only tested with a scripted
  model. Left: (1) the first real review of the shipped office room, and whether Opus's findings name the right
  pieces; (2) the live view's pictures and the phone aren't reviewed; (3) a flagged look isn't redrawn by itself (its
  notes go to the restyle task); (4) a game's frames are judged from three stills, not a moving loop. → 1.7.x.
- **1.7.7, DeepSeek switched off: the phone's own chat** (29 November; `harness/modelswitch.py`). The PC side is
  done: DeepSeek V4 Pro and V4 Flash, on every service, are off by default, every chooser on the PC honours it, and
  the switch travels in the shared settings (`settings/shared.yaml` → `models_switch: {on, off}`; `for_apps` gives it
  to the phone). Left: the phone's own brain (`mobile/…/data/PhoneBrain.kt`, `net/DeepSeekChat`) still answers with
  the phone's DeepSeek key. It should read `models_switch` from the shared settings and, while
  `deepseek/deepseek-v4-flash` is off, not call DeepSeek: say "DeepSeek is switched off" plainly with two buttons,
  **Turn DeepSeek back on** (writes `models_switch.on` through the shared settings) and **Answer through my PC**
  (leaves the message for the PC). Also the PC's chat words in `chat.CANNOT` still suggest "Add a DeepSeek key".
  Belongs to 1.7.8.

- **1.7.6, moving a project: what's left** (29 November; `projectmove.py`, `ui/moveapi.py`): the move itself works
  (tests with local bare repositories as the hub). Left: (1) the phone's **Move to my PC** needs the phone connected to
  the PC (PC mode); in Hub mode, with the PC off, there's no button yet – a hub message to the PC's own seat that
  `remote.process` reads would close it. (2) Every copy is a git commit in the hub repository: the newest two are kept
  as files, but old parts stay in the hub's history (nothing is ever force-pushed); a copy is only made when the
  project changed, but a busy cloud project still grows the hub – a tidy-up of the history needs the owner's yes.
  (3) Both machines must use the same hub agent (`hub.agent`, normally `harness`), else the project gets a new name in
  the hub after the move. (4) A project that sits in a sub-folder of a bigger repository travels as plain files
  (no git history). (5) The giving machine must run 1.7.6 to answer "send it now"; an older one is only taken from
  a copy it already sent (`roundtable move publish`). (6) Pushing 40 MB parts to the real GitHub hub, and unpacking
  on Windows (paths, git for Windows), are untried. → 1.7.x.

- **1.7.5, acting from an iPhone** (29 November): the page for an iPhone (`webphone.py`) is read-only on purpose –
  Safari can't pin the PC's own certificate, so someone on the same Wi-Fi could stand in for the PC. Answering,
  approving and spending from an iPhone only come later with a certificate the iPhone can check: a per-PC
  certificate profile the owner installs once (a `.mobileconfig` made by the PC, trusted in iOS Settings), or a
  real certificate for the PC's address. Until then `webphone.READ_ROUTES` stays reads only and `ADVISED` False.
  What only a real iPhone can prove: Safari keeps the `__Host-` cookie on a self-signed address after its warning,
  and the page's narrow layout on the phone itself (checked here only in a narrow desktop browser).

- **1.7.2, command cards from a machine that has gone** (29 November): a card is withdrawn when its run stops, but a
  cloud machine stopped by its time limit can't take its own card out of the hub. The phone and the PC now treat a
  command card past its time limit (30 minutes by default) as closed and show the plain line instead of buttons;
  before then, a tap on the card of a machine that has just gone waits in the hub with no reply, because nothing is
  reading for that machine. Next (1.7.x): a cloud session's end hook (`connect.py`'s SessionEnd) republishing the
  project's cards, and the PC replying for a machine whose heartbeat has stopped. Also: "Always allow" is kept in
  the project's `.harness/gate/allowed.json`, so a cloud machine that starts from a fresh copy of the repository
  forgets it; keeping it in the hub per project would fix that.

- **1.7.0, the PC as the main hub: what only a real PC and phone can prove, and what's left** (29 November):
  built and tested with stand-in phones, a bare git repository as GitHub and Kotlin fakes; never run between a
  real phone and a real PC. To prove there (Remote Control on the owner's PC, the phone by USB): the Windows
  firewall's "Allow access?" box appearing once when Your phone is turned on, and the phone reaching the PC after
  Allow; the phone's line switching between "Connected to your PC" and "Through GitHub (your PC is off)" when the
  app on the PC is closed and opened again; a tap while the PC sleeps (2 seconds, then through GitHub, done once
  when it wakes); the background push against the real private hub on GitHub (two pushes a minute at most while
  busy); a phone on mobile data with Tailscale reaching the PC's 100.x address. Left for later: (1) **a chat line
  sent twice** – a line the PC kept, whose answer was lost, is written again by the phone's GitHub fallback with
  a new id, so it can show twice (the PC dedupes a repeat straight to it, not one that came round through
  GitHub); the fix is the phone choosing the line's id and the PC keeping it (`chat.say_line` taking `id`), 1.7.x.
  (2) **Away from home without Tailscale** would need either a relay the owner trusts (a cloud service we'd run:
  rejected for now, owner's rule on outside services) or a port opened on the owner's router (never done for
  them): neither is planned; through GitHub is the way when away. (3) **Two PCs both "main"**: each pushes its own
  copy in the background; a file both change in the same minute keeps the newer copy as before (claims still
  go first-come at once); files the hub shares are one per machine or one per message, so this hasn't happened
  in tests, but it hasn't been tried with two real PCs.

- **1.6.3, plug-ins that change the app's own screens, and what the owner's PC has to prove** (28 November):
  a plug-in can't add a page, card or button to the desktop app yet (its hooks reach the builders' work, the chat
  box's commands and `/api/plugins/<id>/…` routes only; the app says so under "What can plug-ins do?"). What it
  would take (release 1.8): a UI extension point – a manifest `ui = [{where: "tools" | "settings" | "project",
  title, route}]`, the app drawing a card for each from the plug-in's own route as plain data (a title, lines,
  buttons that call its routes) rather than running the plug-in's JavaScript, so a boxed plug-in can't reach the
  page, the keys or other plug-ins; a "Screens" permission the owner says yes to; tests that a plug-in's card
  can't carry script. Not built now: running outside code in the app's page isn't small or safe.
  What only the owner's Windows PC can show about installs: GitHub's zip download (codeload.github.com is
  blocked in the cloud machine, so it was only tried with stand-ins), Git's own words in a non-English Windows,
  `core.longpaths` on a real 260-character path, renaming the old copy aside while a virus checker holds a file
  (the plain "in use" sentence is tested, the real error code isn't), the Microsoft Store's `python` link being
  skipped, and the box starting on Windows for the start check. No plug-in on the shipped list comes from
  GitHub yet (all ten are built-in skills), so a real list install from GitHub hasn't happened; local git
  repositories and stand-ins stood in. Claude Code plug-ins and skill folders are now said plainly, but adding
  their skills straight from a GitHub link (rather than one SKILL.md file at a time) is still to do (1.7).
- **1.6.2, what the owner's PC has to prove** (28 November): the install bar reads winget's "x MB / y MB" and
  "%" lines – whether winget prints its bar at all when its output goes to the app (a pipe, no console) is
  untried: if it doesn't, the bar moves without numbers ("Downloading…"), still with the steps. The No in Windows'
  box: handled as MSI 1602, 1223/0x800704C7 and winget's 0x8A15010C, and "exit code: 1602" in winget's lines –
  the code winget really returns for LibreOffice's MSI when No is pressed needs one try. "Waiting for you to press
  Yes" relies on `tasklist` seeing consent.exe (it runs on the secure desktop). `--scope user` for Git, Python, uv
  and Godot (falls back to everyone if winget has no such installer). The saved-PATH reread and winget's Packages
  folder for uv. LibreOffice's own MSI (`winget show`'s address and SHA-256, MirrorBrain's `.sha256`, `msiexec
  /passive`) only tried with stand-ins. npm installs (Claude Code, Codex) print no sizes, so their bar only moves.
- **1.6.1, what the owner's PC has to prove, and what was left** (28 November): the harness's own picture maker
  (the owner: "dont use edge use something else"): Google's chrome-headless-shell from Chrome for Testing, downloaded
  by `harness/picmaker.py` into `<app home>/tools/picture-maker/<version>/` (Google's list, the zip's size and MD5, the zip
  whole, no path outside the folder) and run by `harness/pageshot.py` (`--headless
  --screenshot`, the host rules that block every other site) – only tried with a made-up list and zip: the real
  download (about 130 MB), the program starting on Windows (SmartScreen or antivirus may stop a new program in
  AppData), the pictures it takes, and dark mode (`--force-dark-mode`) need a check on the owner's PC; "medium" effort reaching Openference (`reasoning_effort`) and
  OpenRouter (`reasoning.effort`) is untried against the real services; the live view's pictures from a cloud machine
  (`harness/liveshot.py`) need a real claimed run.
  Left out: **moving a project to another machine** (done in 1.7.6: Move this project to this PC, `projectmove.py`); the live view can't keep the page's scroll position when it reloads (the page is another origin);
  the phone has no Tools screen, so the Tools page's two cards are desktop-only (the phone's project already shows
  its assets and sounds); the wizard's assets question is asked for every kind, not only games and apps (every
  kind it offers today is an app or a game); "Allow everything" lets commands through but a tool that asks on its own
  (deleting a file through the delete tool) still asks.
- **1.6.0, what the PC still has to prove** (28 November, the 1.6.0 integration; no PC folder was shared): the Fab
  route end to end on the owner's PC (Already have it opens Unreal and the Fab page, the owner presses Add to
  Project, Content/ is watched, Unreal MCP is asked, the ledger written); the Unreal MCP tool's real name
  (`list_assets` is assumed in `onpc.check_in_editor`); where the Epic launcher keeps its downloads (`vault_cache_dirs`)
  and where the Fab window sits in Unreal 5.8; Unreal already open is not detected, so Already have it may start a
  second editor (`after_have_it(editor_running=…)` is never set yet); one real Sketchfab CC0 fetch with the owner's
  token; VoiceStudio's real answers at 127.0.0.1:3900 and whether a Remote Control session on the PC sets
  `CLAUDE_CODE_REMOTE` (it would wrongly call VoiceStudio "on your PC only"). → 1.6.x.
- **The phone's own chat brain doesn't keep to a project's models** (28 November, 1.6.0): `models_allowed` lives in
  the project's own settings on the PC (`.harness/project.yaml`), which the hub doesn't carry, so the phone's Hub-mode
  answer (`PhoneBrain`, DeepSeek V4 Flash fixed in code) can't see it. Its `/models` card is sent to the PC, which
  does keep to it. What would close it: the PC writes the allowed models into the project's status page in the hub
  and `PhoneBrain` refuses (with a plain line) when V4 Flash isn't on the list. → 1.6.x.
- **Asset pictures, what 1.6.0 leaves** (28 November): a Google Font's card has no sample line drawn in the font
  itself (it shows the letters placeholder); a Godot asset's screenshots are skipped when they are hosted outside the
  sources' own sites (`assetstage.HOSTS`); on the phone in Hub mode the bigger view has only the card's thumbnail and
  facts (the full pictures need the PC); the workspace's text search (`search` tool) doesn't yet check
  `ledger.may_send_to_model` the way `read_file` and attaching do. → 1.6.x.
- **The asset finder's web-search sources don't count against a task's own search limit** (28 November): they now
  use the owner's search settings and count in the project's daily total (`cards.searching`), but not per task. → 1.6.x.

- **A PC told to carry on a project whose files it doesn't have says nothing** (28 November, wave 9, w9-letters):
  cloning the project from its hub agent's `repo:` is not built. → 1.5.x.
- **A hub request can't be proven to come from a tap** (28 November, Fable's security list for the phone's DeepSeek
  key, item 9): a `roundtable:` request in the hub, the chat's ones included, is done by whichever machine runs the
  project, and nothing proves the owner tapped for it: anyone who can write to the hub could forge one. The hub is
  private, so only the owner's own devices write there today. What 1.5.0 does: a request the chat sent carries its
  chat, line and card, a machine skips it once its card was cancelled (`chat.cancelled` in `remote.process`), and
  the answer goes back into that chat; a card is honoured only in reply to a message typed on the same device (the
  trust rule). What would close it: each device signs its requests with a key of its own and machines check the
  signature. → 1.5.x.
- **The chat, what 1.5.0 leaves** (28 November, the chat's integration): on the phone a picture in a chat shows as
  its name and size only; the phone's spend for the $1 a day counts only the day files it has read; the phone pins
  DeepSeek's host but not its certificate; when the PC stops mid-answer the phone's fallback keeps the words but not
  the draft's files; the phone's background check (every 15 minutes) notices an answer only in a chat it has read
  once before, and reading a chat on the PC marks it read there; the phone's project page shows the follow-up queue
  above the chat but no longer the old planner chat with / commands (`ui/ChatTab.kt` kept, not shown); the day files
  grow (folding months is 1.5.1); the phone answering by itself can't open a project's files, only what the hub
  holds. → 1.5.1.
- **The phone in other languages, what 1.7.5 leaves** (29 November): the phone's Part B is built (the tables in
  the APK, `Words.t` on every screen string, plural forms, Settings → Language, right to left). Left: the phone's
  own sentences (about 720 a language) show in English until a top-up run (`python -m roundtable.translate --config
  … --lang <code> --confirm`, only the missing ones; priced at about $0.40 for all eleven, nothing run yet); sentences
  the phone builds in `data/` (status lines such as "1 question, 1 to-do", plan states, group headings) and what the
  PC sends are translated only where they match a table sentence exactly; right to left was checked on Robolectric
  screenshots, not on a real phone; the PC shares its language through `settings/shared.yaml` from 1.7.5, so an
  older PC never offers it. → 1.7.x.
- **Wave 8 untried on real machines** (27 November, 1.4.0): a real EXE's window picture (`winshot`), an
  emulator started, an APK opened and pictured; links into a task's copy on a real `node_modules` (Windows
  junctions); the editor, Open as PDF and Talk in the frozen app's window; engines installing themselves; the
  phone's runtime update and a forced bad one, import from Files, the fold; one real streamed call per
  provider (a few cents, estimate first). All beta until tried on the owner's PC and phone through Remote
  Control. → 1.4.x.
- **The stand-up has no sentence written by a model** (27 November, p1-reach): its one line is put together
  from the projects' states, with no model call (so it costs nothing); a model-written summary needs a
  priced place in autopilot's allowance first. → later.
- **Android: `androidx.window` comes from Google's Maven** (27 November, 1.4.0): the hinge needs Jetpack
  WindowManager; the cloud build fetched it through the Maven mirror init script, and an offline build with an
  empty cache can't. CI fetches it. → watch the first CI run.
- **Branch switch from the app refuses while any task is unfinished** (27 November, 1.4.0, the safety
  review): pending or running tasks, a project that says it is planning or building, or a kept task copy all
  stop it, so nothing is built on the wrong branch. Finish, skip or pause first. → by design; revisit if it
  gets in the way.

- **Learning's real cost is unmeasured** (27 November, wave 7): the weekly learning allowance ($2, the
  owner's figure) and the yardstick were only run with scripted models. One small real cycle (balance before
  and after, the real cost of one prompt test beside the guesses in DEVLOG) is the next check. → 1.3.x.
- **The frozen app's own Python and the plug-in box are untried on Windows** (27 November, wave 7):
  `--python` (pyexec.py, pytest bundled) and `--plugin-box` work through the real entry script here, the
  Windows Job Object and a boxed plug-in trying the internet only run on the owner's PC through Remote
  Control. On Windows "no internet" and "only its own folder" are held inside Python (it stops a plug-in that
  tries, not one written to break out); a kernel-level box needs Windows Sandbox or WSL. → 1.3.x, then later.
- **Search by meaning uses no maker's embeddings** (27 November, wave 7): `recall.embeddings` is read and does
  nothing; there is no embeddings call to price yet. The owner's answer (27 November): leave it off; offer it
  later as a switch with its price shown. (A PDF's text is read since 1.4.0: see Fixed.)
- **Documents and the memory picture aren't on the phone** (27 November, wave 7): the phone has What it
  learned (with Undo), and Find and Ask since Part B. The documents list (`GET /api/documents`, read only, open
  to the phone since wave 9 step 0) → wave 9, helper 4 (w9-phone).


- **"Ask me first" on the phone is wired but untried on a real phone** (26 November; re-checked 27 November):
  the phone passes `ROUNDTABLE_ASK_FIRST=1` (`RoundtableApp.kt` `askFirstEnv`), This phone's harness turns it
  into `ROUNDTABLE_GATE=all` (`onphone.py`), and the gate makes every command wait for a card (`harness/gate.py`).
  Only a check on the owner's phone through the PC remains. → wave 8 (coordinator, through Remote Control).
- **The phone and PC sync hasn't met real machines** (26 November): seats, claims, live sessions, shared
  settings, carry-on and pairing are built and tested with made-up hubs; a real PC + phone run (through
  Remote Control and USB) is the next check.

- **This phone: only x86_64 was built and smoke-tested** (26 November); arm64 (the owner's phone) is built
  by the runtime workflow and must be tried on the phone through the PC. The runtime workflow doesn't link `previous` releases yet; Docker Hub limits can
  stop a local build (use the `BASE_IMAGE` mirror).
- **The phone and the PC as one Roundtable** (owner, 26 November: "This mobile roundtable should be
  able to connect with the PC, and all sessions should be synced, etc., and everything else that is
  necessary"). Slice 2 of "This phone", right after slice 1:
  - the on-phone hub is a git copy of `agent-hub-data`, synced in the background (on start, after each
    task, every few minutes, and at once when the app opens), so projects, plans, to-dos, letters,
    journal, pictures and session logs match on both;
  - **My PC** on the phone: the PC connection (the paired phone server, hidden so far) finished,
    switched on and tested on the owner's PC, so the phone can drive the PC's Roundtable directly on
    the same Wi-Fi, no GitHub;
  - one Table showing every seat (this phone, the PC, other sessions), with who is building what; a
    project is built on one machine at a time (a claim in the hub), and either can pick up the other's
    paused run;
  - the Session and Live views of a run on either machine readable on the other;
  - settings that matter on both (limits, autopilot, profiles, keys stay per machine) synced.
  → next, after slice 1.

- **Godot: the checker hasn't met a real Godot yet** (26 November): built and tested against a stand-in;
  the first run on the owner's PC (or a session allowed to run Godot) should confirm `--import`, the Movie
  Maker frames and the error lines. No Android/HTML5 export. 1.1.0 adds playing it for a minute (a driver
  script given with `--script`, inputs from a file outside the project) and the GUT/gdUnit command
  (`godot.test_command`), also only tried against the stand-in: beta until run on the owner's PC.

- **MCP tool servers: only workers use them, and only from harness.yaml** (26 November): planning,
  asks and the run report get no MCP tools, there's no page in the app to add or check a server
  (`roundtable mcp list` only), and nothing has been tried against a real Unreal editor yet. An
  "Unreal game" kind (plans/kinds.md) would set the roles, the server and pictures of the game
  running. → release 2 (a real try on the owner's PC), kinds after.

- **Autopilot's phone switch in Hub mode waits for the PC** (26 November): the hub command is done
  by the PC's next sync (about a minute), and the phone shows the new state only after the PC has
  written `plans/autopilot.json`. → release 4.

- **Question cards: no "Are you sure?" for deleting** (26 November): no card deletes anything yet, so
  only spending asks twice. A card that removes something (a reference, a don't) should set
  `confirm` on its option the same way. → release 2.
- **Question cards: the phone can't run the new-project wizard** (26 November): the wizard's cards
  are served by `/api/asks?wizard=1` and work on the PC; the phone still uses its plain form in PC
  mode and has no way to start a project in Hub mode. → wave 8, p1-phone (part B).
- **Question cards: a reworded question loses its typed answer only in Hub mode** (26 November):
  a card answered from the phone is refused when the question changed since (its `stamp`); the
  reply says so, but the phone doesn't fetch the new card until the next refresh. → release 4.
- **Plugins from pip need Python on the computer** (26 November): the Windows app has no pip,
  so `plugin add <pip name>` needs a Python installed; folders and git links work without.
  Fetching a wheel ourselves would close it, for plugins with no compiled parts.

- **Backups can't upload to Google Drive by themselves** (26 November): backups go into
  Google Drive for desktop's folder, which then syncs them; with no Drive app, a folder of
  the owner's choosing. Sending them straight to Drive through its API needs a Google Cloud
  OAuth client the owner creates once (folder mode needs nothing). → release 3 or later,
  only if the folder isn't enough.
- **Backups: a project's code bundle isn't checked for keys** (26 November): `--with-code`
  adds a `git bundle`, which is compressed, so the key check can't read it. Only what's
  committed goes in (not `.env` files that git ignores). Unpacking the bundle to check it
  would close this.
- **(Fixed 26 November: big files come back as an outline; see Fixed.) Big files make every step dear** (26 November): the player's `js/app.js` is 188 KB, read
  in full; GLM-5.3 through OpenRouter has almost no cache discount, so each step of the tests
  task cost about 2 cents. Workers should read files in parts, and the planner should keep
  files small. → release 2.

- **The project's counted cap keeps old over-counts** (26 November): `max_cost_usd` adds up
  Roundtable's own count since the project began, including the days it was ten times too
  high, so it stops runs early. It should follow the real spend where a balance is known.
  → release 2.

- **References: the phone can't add one from its own screen yet.** The hub command works
  (`reference_add` with `text`, `reference_remove` with `id`), but Roundtable Mobile has no
  "Make it like this" box or "Like these" view. → wave 8, p1-phone (part B).
- **References: sites that refuse automated readers stay unread.** Reddit and others answer
  403 to a plain reader; the scout says so and works from the rest. A real browser (the
  Playwright the Look step uses) or the site's own API would read more. → release 2.
- **References: the address check happens before the request, not on the connection.** A
  site could answer a different address the second time it is looked up (and the
  session's proxy looks it up itself). Connecting to the checked address, or reading
  through the sandbox, closes that. → release 6 (the sandbox for commands).
- **Commands from the phone need a running Roundtable.** In a cloud session the watcher
  stops after two hours; with the desktop app closed, nothing answers. The PC says when it last listened
  (`reach.py` `beat`), each project says who runs it (`reach.readers`, `plans/readers/<project>.json`), and
  the desktop's seats and the phone show it (wave 9). Still open: a watcher that carries on after a cloud
  session's two hours. → 1.5.x.

## Fixed

- **The letters' replies were cut** (wave 9, w9-letters) → fixed in 1.5.0 by the chat: Letters is now a chat for
  every project and one for everything (Hall), on the PC and the phone; a request the chat sends is answered in
  that chat (`chat.command_done` in `remote.process`); old letters stay, read only, under "Earlier messages"
  (`chatstore.earlier`); the Letters screens are gone (`static/letters.js`, the phone's `LettersScreen`).
- **Owner to-dos that send them out of the app** → fixed in 1.5.0 (wave 9, w9-gaps): every kind of to-do the
  harness writes has one button that does it in the app (`todoactions.action_for`: approve here or through the
  hub, carry on, try again, open its page or settings, the key form, the recommended set-up, a tool's install
  job, the GitHub default branch with the app's key, backups on, or handed as a letter to the session that does
  it); the server does it from its own table (`ui/todoapi.py` `POST /api/todo/act`); a to-do with no action
  keeps Done and is counted (`GET /api/todo/actions`). `tests/test_todoactions.py` fails if the harness's own
  code writes a to-do saying "go to", "paste", "type" or "run" without an action.
- **A project run elsewhere is half-visible on the desktop** → fixed in 1.5.0 (wave 9, w9-gaps; most of it since
  the rebuild in `ui/roundtable.py`): every hub plan is a seat with its plan and cards, including ones the
  Hall's rules skipped (`hubseats.seats`, `join`); each says who last listened there (`reach.readers`, `plans/readers/<project>.json`), and
  Approve is sent once and says when nothing is listening (`hubseats.send_once`, `POST /api/hub/send-once`).
- **A repository's machine set-up is by hand** → fixed in 1.5.0 (wave 9, w9-gaps): `siblings:` and `system:` in
  `roundtable.yaml` or `.harness/project.yaml` (`harness/setupdecl.py`); before the first task on a new machine
  one card shows what will be fetched and installed (autopilot can't answer it), then the run does it; each
  sibling goes through the size check first; sudo is never run by itself (the exact lines are under More).
- **The estimate's defaults are guesses** → fixed in 1.5.0 (wave 9, w9-gaps): the tokens per attempt come from
  this computer's real attempts by job and planned size, the median with the spread kept, the fixed 60,000/8,000
  below ten rows (`harness/estimatedefaults.py` `for_role`, `tokens`); after each run the estimate and the real
  cost are written side by side and a drift past a quarter is one line in What it learned (`after_run`).
- **The critique can be about an older version** → fixed in 1.5.0 (wave 9, w9-gaps): a revision that changes a
  third of the tasks or more marks the critique "about an earlier version" and offers one new look, priced, as a
  card autopilot answers by its own rules (`harness/lookagain.py` `mark`, `ask`, `apply`).
- **References: a repository's size is checked after it is copied** → fixed in 1.5.0 (wave 9, w9-gaps): the
  GitHub API is asked first, and a repository over the cap is refused before anything is downloaded
  (`harness/scout.py` `repo_size`, `check_size`); the check after the copy stays for when GitHub can't say.
- **References: a reference that couldn't be read isn't tried again by itself** → fixed in 1.5.0 (wave 9,
  w9-gaps): tried once more at the next plan (`harness/scout.py` `retry_due`, called from `refstage._scout_pending`).
- **Backups: no folder picker in the app** → fixed in 1.5.0 (wave 9, w9-gaps): **Browse** in Settings → Backups
  opens the desktop window's own folder dialog (`backup.pick_folder`, `POST /api/backup/browse`,
  `static/todo.js` `backupsBrowse`); in a browser it says to type the folder instead. Beta until tried in the
  frozen app on the owner's PC.
- **Commands from the phone need a running Roundtable** (the desktop half) → fixed in 1.5.0 (wave 9): a hub
  project's seat on the desktop says who runs it, from one source (`reach.readers`, used by `hubseats`); the rest
  (a watcher that stops after two hours in a cloud session) stays open.
- **Google Drive for desktop isn't in the Tools page's catalogue** → fixed in 1.5.0 (wave 9): `prereq.CATALOG`
  `gdrive` (winget `Google.GoogleDrive`), found by the backups' own folder search.
- **Sound and music aren't made** → fixed in 1.5.0 (wave 9, w9-sound): ElevenLabs and Stable Audio adapters
  (`providers/elevenlabs_sound.py`, `providers/stable_audio.py`), the $2 a project cap held under one lock
  (`harness/soundprice.py`), the sound job with its check and the fallback to sound made in code
  (`harness/soundstage.py`, `harness/soundcheck.py`), the Sounds card on the project page and the phone, the sound
  service card in Settings → AI services. Real prices only after the coordinator's proof calls (`docs/sound.md`).
- **The office, other languages, local counts and traces, the iPhone page, to-dos as actions and the proof run
  are stubs** → filled in 1.5.0 (wave 9): `office.py`, `officeart.py`, `static/office.js` (the view, shown once
  its pictures are made); `words.py`, `translate.py`, `static/words.js`, `static/language.js`, `static/rtl.css`;
  `localcounts.py`, `otel.py`; `webphone.py` (built off until the owner's yes); `todoactions.py`; `proofrun.py`.
- **What wave 8's phone Part B left** → fixed in 1.5.0 (wave 9, w9-phone Part A): the timer held while typing,
  Answer these, the look's pictures on the card, the documents list, hiring, Talk through the PC, the Sounds card,
  a project's settings with money and checking first, This phone checked against the PC's answers.
- **The phone has no screen for a project's settings yet** → fixed in 1.5.0 (wave 9, w9-phone): money and
  checking first, the rest behind More.
- **The phone app's release build fails** → fixed in 1.5.0 (wave 9, w9-phone): R8's rules keep what the app
  needs; `assembleRelease` runs in CI's `android-apk` job.
- **Question cards: the look's pictures aren't on the phone's card** → fixed in 1.5.0 (wave 9, w9-phone): data
  addresses from `GET /api/plan/looks`.
- **Pictures have no cap of their own** (wave 9, w9-proof) → fixed in 1.5.0: `limits.max_image_usd` (also a
  project setting): the next picture is never bought past it (`Orchestrator._image_cap_words`,
  `tests/test_image_cap.py`); the proof run sets it to its picture allowance.
- **Pictures: no editing of an earlier picture, no see-through output, spending not counted safely in
  parallel** → fixed in 1.4.0 (wave 8, p1-proof): `providers/chat_images.py` takes an earlier picture
  (`from_image`) and asks for transparency where the model can, cutting it out itself where it can't
  (`transparent`); `harness/imageprice.py` `record` writes each cost line whole under a lock, also for agents'
  faces (`agents.make_face`).
- **Pictures of Android and desktop apps** → fixed in 1.4.0 (wave 8, p1-proof; beta until tried on the owner's
  PC): an EXE's window is pictured when it starts and an empty window gets one fix task (`harness/winshot.py`,
  `shipstage._ship_smoke`); an APK is installed, opened and pictured on an emulator the harness starts and always
  stops (`harness/emulator.py`), and with no test phone a one-tap card offers to make one (PC only). The Live
  frame on the phone stays wave 9.
- **A PDF's text isn't read** → fixed in 1.4.0 (wave 8, p1-editor): `documents.pdf_text` reads it with pypdf, for
  search and the Files tab.

- **Long tasks have no compaction** → fixed (found built at the 1.4.0 re-audit, 27 November): a conversation past
  the threshold has its older steps summed up by a cheap model, keeping the task, the files changed and the last
  steps (`plugins/builtin/compactor.py`, called from `harness/agent.py` `run_agent` each step).
- **Running one task isn't in the app** → fixed (found built at the 1.4.0 re-audit): "Just the next task" on the
  project's card (`ui/static/project.js`, `run` with `max_tasks: 1`).
- **Plugins can't be held to their permissions** → fixed in 1.3.0: every installed plugin runs in its own box
  (plugins/sandbox.py); Trusted ones and built-ins run in the app. (Was: a plugin was Python running inside the app, so its permissions were what it said, not what it was allowed.)
- **No plugin catalogue** → fixed in 1.3.0: Tools → Plug-ins and skills (plugins/market.py, catalogue.json),
  pinned to exact commits, with newer versions shown; and Make one (plugins/make.py).

- **Reviews can still reject for the wrong reasons** (fixed in 1.2.0, 27 November): a rejection counts only
  when it quotes the line of the task, its done list, its don't list or the failing test output that the work
  breaks. An unquoted one is asked once more; if it still quotes nothing, a checker from another maker decides,
  and it is never turned into a pass by itself (`harness/panel.py`,
  `tests/test_panel.py::test_reviews_can_no_longer_reject_for_the_wrong_reasons`). How often a real checker
  needs asking again is only known after a real run.
- **Pictures: no size option** (fixed in 1.2.0): `size` (1K, 2K, 4K, `largest` or WIDTHxHEIGHT) goes to the
  image models (`providers/chat_images.py`, `image_config`). With no size nothing extra is sent, so existing
  pictures cost the same; agents' faces ask for a 1K square. Which models read WIDTHxHEIGHT is checked at a
  real run.
- **"Only these services" let every maker behind a service see a project** (found and fixed in 1.2.0): a
  project kept to OpenRouter could reach every company OpenRouter carries. "Only models made by these
  companies" (`makers_allowed`) now sits beside it, checked in one place (`harness/makers.py`,
  `Orchestrator._may_use`) by the router, the panel, rivals, the council, agents and the usage stage.
- **The lab's replays ignored a project's allowed lists** (found and fixed in 1.2.0): the replay copied the
  project without `.harness/project.yaml`, so it ran with no allowed list. The settings now travel with the
  copy, and a project whose lists leave a role with no model is left out (`improve/evaluate.py`).

- **Nothing proves the work runs** (fixed in 1.1.0, 27 November): every plan has a done list
  (`harness/donelist.py`, `donestage.py`); after the last task the finishing step starts the product, walks
  the list in a browser, runs its commands and files checks, and turns failures into fix tasks within two
  rounds (`finishstage.py`, `journeys.py`); apps that start with a command are started, shown and stopped
  (`appserver.py`, the App tab's Start, `ui/appapi.py`); games are played for a minute by a model that can
  see (`playtest.py`). Real browser journeys and play on Windows are beta until tried on the owner's PC.
- **A run can start above the estimate the owner saw** (fixed in 1.1.0): approval records the agreed amount
  and a run that would cost a quarter more (at least 50 cents) pauses with one card (`moneystage.py`,
  `test_a_run_can_start_above_the_estimate_the_owner_saw`).
- **Autopilot doesn't stop a run at its own limit** (fixed in 1.1.0): what's left of autopilot's money is
  written as the run's allowance and binds it (`AllowanceReached`, `test_autopilot_stops_a_run_at_its_own_limit`).
- **Autopilot can't approve a plan with pictures** (fixed in 1.1.0): picture models are priced from the
  provider's real charges or `pricing.<model>.per_image` (`imageprice.py`,
  `test_autopilot_can_approve_a_plan_with_pictures`).
- **Roundtable doesn't know what this machine can build** (fixed in 1.1.0): the planner is told exactly
  which targets this machine can build and why not the rest, and at the end the EXE, APK or mod is built,
  checked and started once (`shipstage.py`, `ship.py`). What it can't build is shown as not checked and
  never stops the project. Real builds on Windows are beta until done on the owner's PC.
- **Tasks are planned too big** (fixed in 1.1.0): plans come in stages, the first a working slice; each task
  names its files and a rough size, overlapping tasks run one after the other (`harness/stages.py`).
- **Split tasks didn't say what's left, partial work wasn't handed on, "spent with nothing finished" wasn't
  shown** (fixed in 1.1.0): a stuck task is diagnosed by another maker's model and retried, split, planned
  around or parked, with one card at the end; every split or retry gets a written handover
  (`unstick.py`, `handoff.py`); the report says what was spent with nothing finished.

- **OpenRouter cost more than it needed to** (26 November): requests now ask for the cheapest
  route, and big files are read as an outline plus the parts needed, not whole.

- **A cheap reviewer rejected good work and money went with nothing finished** (26 November):
  reviewers see the later tasks and judge only theirs; after a rejection the next reviewer
  model judges; a run stops at half its real-money limit when nothing has passed.

- **An empty account failed tasks, and a long task ran past the real-money limit**
  (26 November): out of credit now pauses the run and asks for a top-up; the limit is
  checked inside long tasks too.

- **Self-improvement missed a cheap model that mostly failed** (26 November): it compared
  cost per attempt and wanted 5 tries of the fallback. It now also compares the cost per
  finished task and spots a fallback that keeps rescuing the primary.

- **Every app looks the same** (26 November): an app with screens now gets a Look step in
  its plan – three different looks with pictures, the chosen one written as
  `design/DESIGN.md` and `design/tokens.css` that every task and review follows, a check
  for colours and fonts outside it, and never the look of another project unless asked.
- **A task too big for one attempt failed the run** (26 November): the music player's
  tasks 9 and 10 ran out of 60 steps twice each. A task whose every attempt ran out of
  steps is now split by the planner into 2–4 smaller tasks, once
  (`Orchestrator._split_if_too_big`, `limits.split_stuck_tasks`).
- **The cost count was about ten times too high** (26 November): text a model had
  already seen was charged at the full input price. Task 2 of the music player was
  counted at $0.27; the DeepSeek balance went down by about 2–3 cents. Cache hits are now
  charged at a tenth of the input price unless the pricing says otherwise, and every run
  notes the real balance at its start and end (`.harness/balance.jsonl`, the
  `real_cost` event, `roundtable balance`) for providers that report one (DeepSeek).
- **A revision forgot the owner's answers and offered turned-down ideas again**
  (26 November, `01219e3`): settled choices, answers and decided ideas stay on the page;
  a reworded copy of a turned-down idea is dropped.
- **New ideas were marked as accepted** because they reused an old idea's id
  (25 November): items are matched by wording.
- **A task that ran out of steps with no fallback model ended the run** (26 November,
  `2e1b1ba`): it now carries on once, from the files it already wrote.

## Translation runs (found 28 November 2026, the first real run; for 1.5.1)
Fixed in 1.6.0: the price now counts what each call really sends and is scaled to the real run (`translate.call_shape`,
`MEASURED`: eleven tables priced at about $0.94 against 95 cents paid), and a language run again sends only the
sentences it hasn't got (`translate.missing`; `save_table` adds them to the file). Still open: the harness's own count
doesn't take DeepSeek's cache discount, and 77 Turkish sentences plus the 1.6 sentences wait for a priced top-up.
- The price shown before a run was about half the real cost: about $0.048 a language quoted, $0.07–0.12 charged (eleven languages: $0.53 quoted, $1.00 counted).
- The harness's own count was higher than the real fall in the DeepSeek balance ($1.00 counted, $0.86 real): it doesn't count DeepSeek's discount for text it has seen before (cache hits).
- Running a language again re-translated every sentence instead of only the ones still in English (Turkish: 617 missing, but all 2,417 were sent again, about 9 cents).
- 77 Turkish sentences are still English.

- **1.7.4: the GitHub key helper on Windows** (`ghrepos._Login` writes `askpass.cmd`). The tests start it directly; only a real clone of a private repository on the owner's PC shows Git for Windows calling it.

- **The office art with two image models** (29 November 2026): the GPT props were made by a script outside the harness and shrunk by hand to the sprite sizes on the Retro Diffusion palette. `roundtable office-art` should let a piece name its image model (Retro Diffusion or an OpenRouter image model), do the shrink and palette itself, and keep both versions to choose between in the app.
