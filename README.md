# Darkness Harness

**The best AI models, working together, on all your projects.**

Every job goes to the model that's best at it: Claude for orchestration and review, DeepSeek for code, Retro Diffusion for pixel art, or any provider you like. Agents in different repos share what they're building, and every project keeps a journal, so you (and every session) always know where things stand. The system also tests, learns and improves which model does what.

```bash
pip install "git+https://github.com/MEZTKING/agent-harness"
roundtable init            # starter hub.yaml + harness.yaml
roundtable probe           # check every model works (and record its baseline)
roundtable where           # where was I? across all projects
roundtable new mygame "A pixel-art platformer in the browser" --approve
roundtable ui              # the same, in a web UI
```

### Windows app (easiest)

1. Download **`DarknessHarness-Setup-<version>.exe`** from the [Releases page](https://github.com/MEZTKING/agent-harness/releases/latest).
2. Run it. It installs for your user only (no admin needed), with a Start-menu entry and a desktop icon. If Windows SmartScreen says "Windows protected your PC", click **More info → Run anyway**. The app isn't code-signed yet, which is why it asks.
3. Darkness Harness opens in its own window with a **setup** screen:
   - paste your API keys (saved in Windows Credential Manager);
   - optionally connect your `agent-hub-data` repo for sync (needs [Git for Windows](https://git-scm.com/download/win));
   - click **Start**.
4. Everything can be changed later under **Settings**: keys, the hub, which model does which role, prices and limits.

The app's look is **Eclipse**: a dark ring of lights, one for each project, round an eclipse; the one that needs you flares orange. There are three themes – Eclipse, Pitch (true black) and Ash (light) – under **Settings → Look**.

The app tells you when a new version is out (**Settings → Updates**, or the banner) and installs it for you. Your data lives in `%APPDATA%\DarknessHarness` (or `%APPDATA%\RoundtableHold` if you had the app before 1.0.0) and is kept if you uninstall.

### What's new in 1.7.7

- **An art checker looks at the finished picture.** Before you see the office's "Use it" card, a model that can see
  (Claude Opus, through whichever service you have a key for) looks at the whole room with a checklist: the same
  person in every pose, nothing doubled, screens facing the person using them, things in front and behind as they
  should be, nothing cut off, colours that sit together, animations that loop. Anything it flags is made again by
  itself and checked again – at most twice, inside the office's $10. If something is still off after that, the card
  says so under **More**.
- **Your apps and games are checked too.** After each task with screens, the art checker looks at the pictures once
  (text readable, nothing overlapping, buttons that look tappable, contrast) and anything wrong becomes one fix task.
  The looks you choose from are checked as well. It costs a few cents a task and counts in the project's money like
  any call. Turn it off for a project in its **Settings → What you see → Art checker**.

### What's new in 1.7.6

- **Move a project to this PC.** A project built on another computer (a cloud session, say) now has **Move this
  project to this PC** on its page. One tap brings its files, plan, tasks and history here through your private hub;
  then it's built on this PC and **Carry on working** picks up where it stopped. The other computer stops working on
  it. On the phone it's **Move to my PC**.
- **Copies wait in the hub.** A project built in a cloud session sends a copy to your hub when its run stops (and now
  and then while it waits), so your PC can take it even after that machine has gone. Only the newest two are kept.
- **Keys never travel.** If a key or token is written anywhere in the project – even in an older version of a file –
  it isn't sent, and you're told where it is. Big projects (over 200 MB) are refused with a plain line.

### What's new in 1.7.5

- **The office has its pictures.** On Home, tap Office beside Ring: each project gets a pixel-art room where the agents walk to their desks, work, and show a bubble when they need you. Made by Retro Diffusion and GPT's image model, and shipped with the app.
- **The phone speaks eleven languages.** It follows the phone's own language, or one you pick in Settings → Language, or the same as your PC; Arabic reads right to left.
- **Look at your projects on an iPhone** (off until you switch it on in Settings → Your phone): open the address in Safari and type the code from the PC. It only shows plans, progress, the feed and the chat; answering, approving and spending stay on the PC and the Android app.
- **Pictures:** when an image model won't make a see-through background, the harness asks again with a plain colour and cuts it out itself.

### What's new in 1.7.4

- **Work on your own GitHub projects.** In New project, tap **Work on something I already have**: choose one of your
  GitHub repositories (with your GitHub key, saved right there if it isn't yet) and it's fetched onto your PC with a
  bar, or choose a folder you already have. Then say what you want done.
- **Your main branch is never touched.** The work goes on a branch of its own. **Send to GitHub** on the project
  turns it into a pull request for you to look at (it asks first, the first time); **Get the latest from GitHub**
  brings in newer changes, and if they clash a plain card says so and nothing is lost.
- **From the phone too**: "+ New idea → Work on something I already have → From GitHub" lists your repositories; your
  PC fetches the one you pick (it needs to be on).

### What's new in 1.7.3

- **Prompt caching you can see.** While a model's cache is warm, a project shows how many minutes are left at the cheap price and what it has saved; Home shows Cache saved today. On Claude the harness now chooses for each conversation whether a cache is kept 5 minutes or an hour, or not used, whichever costs least.

### What's new in 1.7.2

Command cards that say only what's needed, and never come back by themselves.

- **Short cards**: a card asking to allow a step now says just what the work needs, such as "Build the Windows app:
  the Electron wrapper and the zip", with Allow, Always allow and Don't. The exact command, why it asks and which
  task it is are under **More**.
- **No more cards that keep coming back**: when the run that asked has stopped, its card goes, and one plain line
  says so: "The run that asked this has stopped. It will ask again when it carries on." Once you've chosen Always
  allow, the same step runs without asking, even after the run starts again.
- **Allow everything, only where it can work**: through GitHub (your PC is off) the phone shows it greyed – only
  your PC can turn it on – and Always allow comes first. If it's tapped through GitHub anyway, that one step is
  allowed once and you're told so plainly.
- **Always an answer**: tapping a card that had already closed now says "That question had already closed –
  nothing was changed" instead of nothing at all.

### What's new in 1.7.1

Fewer needless "Ask me first" cards, and builders that know what their computer can't do.

- **Fewer false alarms**: a command that only moves into the project's own folder, a `>` inside quoted text or
  inside `$( … )`, `2>&1`, `| tee` and here-documents no longer ask. Real writes outside the project still do.
- **Plainer reasons**: a write to the computer's temporary folder still asks, and now says so in those words.
- **Builders are told what this computer can't do**: on a machine with no hardware virtualisation they build the
  Android app and run its tests instead of trying to download and start an emulator; with no screen, they don't
  start apps that open a window.

### What's new in 1.7.0

Your PC is the main hub: taps from the phone are done at once.

- **Straight to your PC**: while your PC is on, the phone talks to it directly and every tap (answers, approvals,
  chat, settings) is done straight away, not after a trip through GitHub.
- **GitHub keeps a copy in the background**, and the phone uses it when your PC is off, as before. Nothing is lost
  either way, and a tap is never done twice.
- **The phone says which way it's connected**: "Connected to your PC" or "Through GitHub (your PC is off)" at the
  top of the Table.
- Settings → Your phone says **Main hub**, and warns first that Windows will ask once whether the app may use your
  network (press Allow).

### What's new in 1.6.3

Plug-ins: easy to make, and they install.

- **Make a plug-in for Darkness Harness**: a card at the top of the Tools page and Settings → Plug-ins. Say what
  it should do; the price shows first; a builder writes it and its tests, which run in a box; you see the checks in
  plain words and press **Add it**. In the chat, `/plugin <what it should do>` does the same. **What can plug-ins
  do?** lists it in one line each (and says plainly that they can't change the app's own screens yet).
- **Installs that failed now work, or say why**: a pasted folder path with quotes, a GitHub link to a folder or
  without `https://`, a downloaded zip file and a GitHub link on a computer without Git all work now. A repository
  that moved or went private, a plug-in for a newer version, a Claude Code plug-in or a folder of skills, a
  read-only or too-long path, a file in use – each says what happened and what to do next, never a raw error.
- **A bar while it installs**, a broken download tried again once by itself, and **an update that fails keeps the
  plug-in you had**.

### What's new in 1.6.2

Installing tools on the Tools page, made clearer.

- **A bar that shows how much is done**: while a tool installs you see "Downloading 132 MB of 340 MB (39 %)",
  then "Checking the download", "Installing…" and "Done". The installer's own lines are under **More**.
  The picture maker's card shows the same bar while it downloads.
- **Windows' permission box is said first**: before an install that needs it, the row says "Windows will ask for
  permission to install LibreOffice – press Yes." While the box is up it says "Waiting for you to press Yes in
  Windows' box". If you press No, it says so and Install tries again. Git, Python, uv and Godot now install just for
  you first (no box at all); only if that fails do they install for everyone.
- **New tools are found straight away**: after an install the harness reads Windows' saved list of program
  folders again and looks in winget's own folders, so uv and the others are found without closing the app.
- **A broken download is tried again by itself** once. If it breaks again you get one plain sentence and
  **Install** to try again. For LibreOffice the harness then fetches LibreOffice's own installer from
  download.documentfoundation.org, checks it against its checksum and runs it.
- **Fix**: a command that moves into a folder of the project and writes to `../.harness/…` is no longer called
  "outside the project".

### What's new in 1.6.1

Fixes from your first day with 1.6, and a few things you asked for.

- **Claude Opus 5.5 at medium effort instead of Haiku**: the planner and every backup that was Claude Haiku 5.5 now
  use Opus 5.5 at medium effort, and "medium" really reaches Claude on every service. The new-project question
  "Use only one AI model?" lists each model once, Opus first, with its price.
- **A refused key never leaves a job stuck**: if a service says your key is wrong, the same model is tried through
  another service you have a key for, then the job's backups. If nothing works, the job ends and a card says
  which service refused the key, with **Try again**. That service is skipped until you change its key.
- **Fab, ready-made assets and VoiceStudio are easy to find**: the Tools page has **Ready-made assets** (search Fab,
  Sketchfab, Freesound, OpenGameArt, Kenney, Poly Haven and more at once) and **Sounds and voices** (is VoiceStudio
  running, ElevenLabs as the backup, **Try a sound**). New games and apps ask "Look for ready-made assets?", and a
  project's page has **Look for ready-made assets**. Poor fits (a shooter for a cosy farm game) are left out.
- **Example pictures on choices**: questions about how something looks (2D or 3D, the style, the world's size) show
  a small picture for each answer, and the look card shows each look. Priced first and counted.
- **Live view on Watch**: the app's own screen beside the steps, updated a moment after each change; a project
  built on another computer sends a small picture to the hub.
- **Allow everything in this project** (off unless you turn it on): builders run commands without asking, except
  the things that always ask (deleting outside the project, keys, the computer's settings, pushing to main,
  releases, spending money). Settings also has it for every project, for 24 hours.
- **Pictures without Playwright**: the looks and the app's screens are pictured by the harness's own picture maker
  (Google's Chrome for Testing, kept in the app's folder: your own browser is never touched). The first time, it
  installs itself in the background and says so once (Settings → "Install helper tools by myself", on unless you
  turn it off).
- **A service out of credit**: the same model goes through another service you have a key for, and a card offers
  "Use OpenRouter instead for this project / for all projects".
- Smaller fixes: a card answers at once (the saving runs behind it); a card for a project whose computer is off says
  so, and the same answer isn't sent twice; "&amp;" no longer shows in a project's name; VoiceStudio's voices work on
  AMD and Intel cards (only its sound effects need NVIDIA).

### What's new in 1.6.0

Ready-made assets, free sound on your own PC, and a project kept to the models you choose.

- **The asset finder**: before a plan is made, the harness looks for ready-made art, models, sounds and fonts
  (Poly Haven, ambientCG, Kenney, Google Fonts, the Godot Asset Library, Sketchfab, Freesound, Fab and more) and
  shows what each would save. A card in the project's chat shows the picture, the price and the licence; nothing
  is added until you tap **Use it**. For a store like Fab, the app opens the right page or Unreal's Fab window and
  you press **Add to Project** yourself; the harness never buys or signs in. Every asset shows a thumbnail; tap it
  for bigger pictures, its size, formats, licence, price and rating. Settings → Services → Ready-made assets says
  which places are searched; Sketchfab and Freesound keys are added there.
- **VoiceStudio sound and voices**: if VoiceStudio runs on your PC, game sounds and characters' spoken lines are
  made there for free. ElevenLabs stays as the paid choice for music and when VoiceStudio isn't running.
- **Choose which models a project uses**: keep a whole project to one model or a few (the project's settings, or
  type `/models` in its chat). A job none of them can do, such as pictures, asks you first.
- **Eleven languages**: the app's words in Arabic, Chinese, French, German, Hindi, Japanese, Korean, Portuguese,
  Russian, Spanish and Turkish (a model's translation, labelled as such). The newest sentences stay in English
  until the next top-up, which only sends the sentences still missing.

Beta notes: Fab and Unreal, VoiceStudio and the Downloads step are still to be tried on your own PC.

### What's new in 1.5.0

Sound, other languages, a little office, and a game built from one idea for a known price.

- **Sound and music for games**: sound effects and a music loop from ElevenLabs (Stable Audio as the second
  choice), each priced before it's made, never more than $2 a project. If the money runs out or no service is
  picked, the sound is made in code instead, and the report says which. A project's **Sounds** card plays them.
- **Your language**: Settings → Language. The app can be shown in eleven other languages, right to left for
  Arabic; the words are a model's translation and labelled as such. **Read in <language>** under what a builder
  or reviewer writes translates it, priced first.
- **Every to-do has a button that does it** in the app (approve, carry on, add the key, turn on backups, set
  GitHub's default branch…). Every project in the hub has a seat that says who runs it right now, and Approve is
  sent once.
- **The office** (once its pictures are made, with your yes to the sample): your agents at work in a little
  pixel-art office, beside the Ring on Home.
- **Prove it** (Settings → Spending): one idea, one small game, built end to end for at most $3, with the
  estimate, the harness's own count and the real fall in the balance side by side.
- **Private by default**: what you use most, counted on this computer only (Settings → Advanced); a timeline of
  each run (Watch → More), off unless you turn it on. Before a project's first task on a new computer, one card
  shows what it needs fetched and installed. The critic looks again after a big change to the plan. Pictures
  have a limit of their own per project.
- **The phone**: the timer on a question is held while you type, Answer these, the look's pictures on its card,
  your documents, hiring, Talk through the PC, a project's sounds and settings (money and checking first).

**Letters are now a chat.**

- **One chat for each project, and one for everything (Hall)**, on the PC and on the phone. Type, and the answer
  writes itself out straight away. Ask where a project stands, what it cost, or say what to do next.
- **It answers with the cheap model** (DeepSeek V4 Flash), about a tenth of a cent a message, at most $1 a day on
  all your devices together (Settings → Spending → Chat, most for one day). At the limit it says so and offers to
  raise it for today.
- **Nothing spends without your tap.** Anything that costs money or can't be undone shows as a card with its price
  and two buttons. Work that needs the PC while it's off waits with a plain line, and the phone can offer to run it
  on This phone instead.
- **When no computer is on, the phone can answer by itself** with a DeepSeek key you paste once into the phone's
  key form. If nothing can answer, the chat says why and what to tap; it never goes quiet.
- **Pictures, files and voice** in the chat, and the same history on every device, kept in your private hub.
- **Your old letters are still there**, read only, folded under "Earlier messages" at the top of each chat. The
  Letters screens are gone; Needs you shows "<project> wrote to you" and opens that chat.

Beta notes: the office art, the language tables and the sound service's prices are made or checked with paid
calls before the release; the office view, the languages on screen, a sound in a built game and the phone's new
parts are still to be tried on your own PC and phone. The chat's first real test is yours: the music player's five
accepted ideas, at most $2, through the chat on the phone. The page for an iPhone is built but stays off until you
say yes.

### What's new in 1.4.0

It catches up: everything the two harnesses it was compared with can do, it can do too (the list is in
`plans/parity.md`).

- **A board for every project**: each task as a card – To do, Building, Waiting for you, Stuck, Done. Leave one
  out or do one again by hand, put your projects in your own order, and open one task full screen (**Focus**).
  Answer several questions at once with what's recommended.
- **Words as they are written**: you see a model's reply (and its thinking) while it writes. Type `/` in the
  message box for commands, ask a finished task a follow-up, see the messages waiting for the next task, and
  **Talk** to the planner instead of typing.
- **What each job may do**: Careful (the default), Ask every time, Free or Read only, for each job and each
  project (Settings → Builders, Models, a project's Settings). Under Careful, a tool server's first use, the
  first page on a new website and anything that deletes now wait for your tap.
- **Change a file yourself** (Files): save, undo, the full history and its branches, Word, Excel and PowerPoint
  previews, video, find in a file, and a **Browser** for the app you are building.
- **Work that starts from outside**: GitHub events, an address you name, or a program on this computer can
  start an idea – it always waits for your OK. A stand-up line each hour while something builds, CI beside
  each project, one list of every service, more tool servers to add with a tick, and **Move my data**.
- **Proof**: a picture of a Windows app's window when it starts, and Android apps opened and pictured on a test
  phone the harness starts (it offers to make one first).
- **The phone**: an update that fails puts the previous one back by itself, every failure says what to do,
  clone or import projects on This phone, a Browser tab, and the fold of a foldable phone is used.

Beta notes: the window pictures, the test phone, the phone's new parts and Talk in the Windows app are still to
be tried on your own PC and phone. The phone shows the board, the words as they are written and the rest only
from the next update.

### What's new in 1.3.0

It learns: the harness gets better from its own work, within money you set, and you can undo anything it
changed.

- **Learning by itself, on its own weekly money**: you choose an allowance (Settings → Spending; off until you
  do). Once a week it tests the changes it suggests and uses the small ones that pass. It stops at the
  allowance and says so: "Learning has used this week's $2; it carries on next week."
- **Practice tasks**: every suggested change is tried on a fixed set of small made-up tasks with checks that
  can't be argued with, beside a few of your earlier tasks. Changes to the checker's instructions can be tested
  at last.
- **Watched, and undone by itself**: after a change, the next tasks are compared with before. If the work
  clearly gets worse, the change is undone by itself and you are told in one line, with Put back.
- **What it learned** (Models): one plain line per change, each with Undo; what waits for your yes; and what it
  can never change by itself (the safety gate, your keys, money, who may see a project, plug-ins' permissions,
  your house style). The phone shows the lines too, with Undo.
- **Your house style** (Settings → How agents write): how every agent writes to you. Short and plain unless
  you say otherwise.
- **Plug-ins in their own box**: every plug-in you add runs apart from the app, with no internet, no other
  programs and only its own folder unless you allowed more. A list of plug-ins and skills under Tools, and
  **Make one**: a plug-in from one sentence, tested in its box before it is offered.
- **Ask about anything** (Search): "what did we decide about the colours?" finds the answer across your plans,
  memory, journal and **your own documents**, even in other words; Ask answers with quotes, the price shown
  first. Agents look your documents up instead of guessing (a "Never leaves this computer" tick keeps one to
  you). **Who knows what** draws which agents built and checked what.
- **Shared between your machines**: what it learned, its weekly spending and your house style travel through
  your private hub; an undo on any machine wins everywhere. Never project names, code or anyone's words.
- **Fixes to itself** (off until you say yes): when the same fault in the harness's own code happens three
  times, it can offer to try a fix for up to $1.50, as a draft pull request it never merges.

Beta notes: real learning costs real money: the first weekly cycle on your allowance shows what a test truly
costs, so watch Settings → Spending the first week. On Windows the plug-in box stops a plug-in that tries to go
online or outside its folder, but it is not proof against one written on purpose to break out (other programs
are blocked by Windows itself); only add plug-ins from people you trust.

### What's new in 1.2.0

Every model at once: several makers' models now build, check and plan together, and you choose how much.

- **Checking: Lean, Balanced or Maximum**, one choice per project, with each price shown on the plan before
  anything is built. New plans start at Balanced: tasks the planner marks hard get two builders and two
  checkers, risky ones two checkers. Maximum asks first and shows what it adds. Plans made before 1.2.0 stay
  Lean. The extra checking has its own share of the money you agreed; when that is used, the rest is built
  the usual way.
- **Best of two**: on a hard task two models from different makers build it side by side; the tests and a
  checker from a third maker pick the better one. The other is kept, with the reason, until you clear it on
  the Tidy card.
- **Checked by another maker**: work is checked by a model from a different company than the one that built
  it. A rejection only counts when it quotes the line of the task it breaks.
- **Each task to the model that does it best**: tasks are tagged by kind of work (game logic, layout,
  shaders…), and the harness learns which model wins each kind. See it under Models → Strengths.
- **Rival plans** under Maximum: two or three planners each plan the idea and your planner merges them. The
  plan shows where they disagreed.
- **Named agents**: one per job, with a name, your notes and what they learn (Models → Agents). Share one as
  a file; nothing is brought in before you have read all of it.
- **Limits per service and per job**, what each service has used this month (Settings → Spending), and who
  has seen each project (its Settings).
- **Privacy**: "Only models made by these companies" for a project, honoured by every part of the harness and
  by the lab's replays.
- **Beta until a real run**: the real cost of the extra checking, and how often a checker has to be asked
  again to quote the line, are only known after a real run with two makers. Each task shows who built it
  and who checked it, so you can see it as it happens.

### What's new in 1.1.0

Finished, not just built: the harness now checks the thing works before it calls it done.

- **"Done when"**: every plan has a short list of what you can do with the finished thing ("You can start a
  game, lose and start again"). It isn't called finished while one of them fails. Add your own lines on the
  plan page.
- **It tries what it built**: at the end it starts the app, uses it as a person would, and turns what's
  broken into fix tasks, at most two rounds. Only then does it ask you, with one card: try fixing again,
  accept it as it is, or stop.
- **Stages**: plans start with a small slice that already works, then build on it. Each task says which files
  it changes, so two tasks never fight over the same file.
- **Stuck tasks are worked out**: a model from another maker looks at why a task keeps failing and retries
  it with advice, splits it, plans around it or puts it aside. You get one card at the end, not one per task.
- **No surprises with money**: a run that would cost well past what you agreed (a quarter more, at least
  50 cents) stops and asks. Autopilot's spending limit now binds the runs it starts. Picture models get a
  price in the estimate, and the estimate shows the cost of checking and fixing.
- **The App tab can start an app** that runs with a command (Start it, Stop it), on this PC only.
- **Games are played**: a model that can see plays a browser game for a minute and says what broke.
- **New kinds**: Godot games and native Android apps (on trial); Java mods move to trial. An EXE, APK or mod
  is really built at the end, checked and started once. What this computer can't build is shown as not
  checked, with the reason, and never stops the project.
- **Beta until tried on your PC**: playing a real Godot game, building a real EXE, APK or mod, and walking an
  app in a real browser on Windows have only run against stand-ins so far.

### What's new in 1.0.0

Roundtable Hold is now Darkness Harness. Everything you have stays.

- **A new name**: Darkness Harness on the PC, Darkness on the phone. Your projects, keys, hub, settings and
  phone pairing are kept exactly where they were.
- **A new look, Eclipse**: Home is a ring of lights round an eclipse, one light for each project; the one
  that needs you flares orange. Three themes under **Settings → Look**: Eclipse, Pitch (true black) and
  Ash (light). New letters (Space Grotesk, Inter and JetBrains Mono) and new art, icon and emblem.
- **A taskbar pin you made yourself keeps working**: the old app file now just opens the new one.
- **The phone through the firewall**: after this silent update, Windows may ask once to let the phone reach
  the PC. Press **Yes**. It only asks on PCs that had the old firewall rules.
- **The phone app updates in place** and stays paired: same app, new name and look.
- **Windows SmartScreen may ask again** ("Windows protected your PC"), because the app's file name changed.
  Click **More info → Run anyway**, as before.

### What's new in 0.12.0

- **Kinds**: Roundtable knows what sort of thing you're making – a website, a web app, a browser game or
  something else – and plans, builds and checks it to suit. The plan's first card asks "This looks like a
  website. Right?"; the choice is fixed once you approve.
- **Gallery** (new tab, and on the phone): everything finished, with its pictures and checks, and what
  Roundtable can make. Hiding never deletes; "Make another like this" starts a new one.
- **Proof for every task**: pictures before and after, the tests before and after, and one line from a
  model that can see (advice for the reviewer, at most 5 cents a task, counted in the estimate).
- **Undo a task**: see the files first, then undo it or go back to before it; "Put it back" undoes the undo
  for 30 days. **Try another way** makes a separate copy from any task. Never for work already on GitHub.
- **Web search for builders**: they can look up real documentation instead of guessing (6 searches a task
  at most; off for projects kept to some providers). Switch and engine on the Tools page.
- **Command line** (a project's new tab, this PC only): type commands in its folder. A task's command
  shows as it prints, with a Stop for that one command.
- **Pounds**: costs also show as "≈ £" beside the dollars (Settings → Spending; the bank's daily rate).
- **Phone comfort** (beta until tried on your phone): accent colour, true black, text size, buzz, pinned
  and put-away projects, what you sent, how much Watch shows, a battery checklist, and two panes on a
  tablet or an open foldable.
- **The phone finds your PC on the Wi-Fi** (beta until tried at home): "Look for my PC" when pairing, and
  "Look for it" when the PC's address changed. The installer lets the phone in on private networks only.

### What's new in 0.11.0

- **Several tasks at once is on**: new setups run up to three tasks side by side (`limits.max_parallel: 3`).
- **Memory**: Roundtable remembers what worked, what you turned down and your answers, and tells the planner
  and the builders next time.
- **Search** (the box at the top, and on the phone): plans, tasks, the journal and letters in one place.
- **Files**: see a project's files – pictures, PDFs, text – on the desktop and the phone.
- **The message box**: add pictures and files when you talk to the planner, add a goal or start a new
  idea; drafts are kept, and you can speak instead of typing.
- **Coding helpers on your PC** (Claude Code and similar) can be a role's model, like any other service.
- **Long tasks keep their head**: when a helper's conversation grows too long it is summed up, so it
  carries on instead of failing.
- **Watch shows timings**: how long each step and each wait took, and the tokens used.
- **Tidy-up**: old logs and copies are cleared once a day (Settings → Advanced); **What's new** shows after
  an update.

### What's new in 0.10.0

- **A safety switch for stuck helpers**: the same step over and over, error after error, huge output, too
  many tokens or no progress – Roundtable warns the helper, then blocks it for a step, then stops the task
  (`breaker:` in harness.yaml). Every step records how long it took.
- **Ask me first**: risky commands (deleting outside the project, sending code to GitHub, installing from
  the internet, administrator rights…) wait for your tap – Allow once, Always allow in this project, or
  Don't allow – on the desktop, the phone and through the hub. "all" asks for every command; "off" never.
- **Several tasks at once** (`limits.max_parallel`, default still 1; wave 2 turns it to 3): each task in
  its own copy of the project, merged back in order; a clash becomes a small fix-up task.
- **Notifications**: finished, needs you, failed, money, idle – never twice; answer buttons on the phone's
  notifications; a bell and pop-ups on the desktop (Settings → Notifications).
- **Automations** (Settings → Automations): schedules, GitHub issues with a label, failed checks – they
  plan by themselves and build only with your OK (or within a spending limit you set).
- **Tools** (new tab): what this computer has for building – Git, Node, Python, Godot, Unreal, Blender,
  Claude Code… – with Install buttons, and the tool servers (Unreal, Godot, Blender) your helpers use.

### What's new in 0.9.2

- **Your keys are kept away from the AI helpers' commands**: anything a helper runs (commands, tests,
  Godot, tool servers) gets a cleaned environment with no API keys, no hub token and no saved GitHub
  login; keys live only inside the parts of Roundtable that call the AI services. A command still runs
  as you, so the full protection (a sandbox) comes later; "Ask me first" comes next.

### What's new in 0.9.1

- **Short first, details on request**: every plan has a short title and one sentence of where it
  stands; below it only what waits for you and the tasks, one line each; everything else folds under
  "More about this plan". Status, seat cards and Letters are shorter too.
- **Live on finished projects** shows the final pictures, or a **Take pictures now** button.
- **My notes** shows the documents kept in your hub (like your list of links), readable in the app.

### What's new in 0.9.0

- **A new desktop app**, rebuilt from scratch: the Hall shows every project as a seat with its own name
  and what it's doing in words; **Needs you** comes first and is answered with one tap; each project
  has Overview, Plan, Watch, App, Journal and Settings; **Models** lets you choose who does every job
  from a list; Settings covers keys (with a Test that really checks them), the recommended setup,
  spending, the hub, your phone, backups, plugins and updates – nothing sends you out of the app.
- **The phone and the PC as one Roundtable**: the phone is a seat of its own; one machine builds a
  project at a time; watch a build on either; spending limits, autopilot and who does which job are
  shared; "carry on" goes to the machine that has the project; pair the phone with the PC by QR code.
- **Claude Opus 5.5 codes by default** (medium effort), with DeepSeek V4 Flash as its backup.
- **Fixes**: keys for OpenRouter and Openference load at start; DeepSeek V4 Pro is switched to Flash;
  the hub's project list stays up to date on every computer.

### What's new in 0.8.0

- **Your existing apps** (first part of "your repositories"): point Roundtable at one of your apps'
  folders and it works on its own branch, follows the app's own CLAUDE.md, runs the app's tests
  before and after every change (a newly broken test sends the change back) and never pushes. Each
  project has a settings file (`.harness/project.yaml`, or `roundtable.yaml` in the app itself) you can
  change from the project page on the desktop or the phone. How: [docs/repositories.md](docs/repositories.md).
- **The phone, in plain words**: questions and ideas can always be tapped and answered on the card;
  Needs you is grouped by project and by what's most urgent; letters read as sentences; Roundtable's
  "done" receipts no longer count as needing you; Mark all read.
- **The phone updates itself**: Settings → About shows a new version with **Download and install**,
  and a banner on the Table.
- **This phone (beta)**: Roundtable can run on the phone itself, in a small Linux inside the app (the
  way DSH Mobile does), with no computer and no GitHub. Set up from the connect screen; about 100 MB to
  download once. First slice: set up, a DeepSeek key, idea → plan → approve → build. Syncing with the
  PC and the hub comes next.

### What's new in 0.7.3

- **Godot games**: after every approved task Roundtable starts a Godot 4 game itself (no editor
  needed), lists its script errors and takes three pictures of it running; the coder and reviewer
  get a **run_game** tool to test their own work. Godot and Blender can also be driven through
  their MCP plug-ins. How: [docs/godot.md](docs/godot.md).

### What's new in 0.7.2

- **Tool servers (MCP) for your roles**: a role can use the tools of any MCP server, such as the
  Unreal Engine editor's own (Unreal 5.8 and later), so models can build Blueprints, levels and
  assets in the open editor. Add the server under `mcp_servers:` in `harness.yaml`, give it to a role
  with `mcp: [name]`, and check it with `roundtable mcp list`. How: [docs/mcp.md](docs/mcp.md);
  making a game in Unreal: [docs/unreal.md](docs/unreal.md).

### What's new in 0.7.1

- **See what's being made**: after every approved task Roundtable starts the app and takes pictures
  (computer, phone, dark); each project page has a **Live** tab (the app itself, running) and a
  **Session** tab that reads like a Claude Code session (every step, with the changes in colour and
  the outputs, pictures and files shown as they are); the Hall's seats show the app's picture; the
  phone has a Live tab too.
- **The phone app on every release**: the releases page now has `RoundtableMobile-<version>-test.apk`
  next to the Windows installer (a test build; it installs over the previous one).
- **Phone fix**: Roundtable Mobile no longer closes on start (Android's text-pattern engine); if it
  ever crashes again it opens in safe mode with "Send the details to my PC".

### What's new in 0.7.0

- **Answer by tapping**: everything Roundtable asks you is a card with ready answers (the
  recommended one first) and an Other box; a new-project wizard of cards.
- **A new look, Candlelit Oak**: the Hall round a painted table, light and dark.
- **A look of its own for every app you make** (the Look step), **"Make it like this"**
  (links and repos read by a scout), **plugins** (the token saver is the first),
  **backups** to Google Drive's folder, **picture models** (GPT Image, Nano Banana).
- **Budget / Balanced / Quality** per project, **OpenRouter** and **Openference**, exact costs
  and real balances, and many savings: the cheapest OpenRouter route, Claude's cache through
  gateways, big files read as an outline, DeepSeek's half-price hours (approve to start then).
- **Autopilot**: a button that answers Roundtable's cards with the recommended choice while you're
  away, within a spending cap and a time you set; it never raises limits, spends more, deletes or
  publishes, and logs every decision in "What autopilot did".
- **Safer runs**: real-money limits, pausing when an account is empty, stronger checks after a
  rejection, tasks split when too big, "accept as it is", and model switches learned after
  each run (written in the journal with the reason).

### From the terminal (any OS)

#### Try it on your computer (10 minutes)

You need Python 3.10+ and git.

```bash
# 1. Install (into its own virtual environment)
python3 -m venv ~/.roundtable-venv && source ~/.roundtable-venv/bin/activate   # Windows: .roundtable-venv\Scripts\activate
pip install "git+https://github.com/MEZTKING/agent-harness@main"

# 2. Your shared hub (private repo: git will ask you to log in to GitHub)
git clone https://github.com/MEZTKING/agent-hub-data ~/agent-hub-data

# 3. Config + keys (only the providers you use)
mkdir -p ~/.roundtable && cd ~/.roundtable && roundtable init      # writes hub.yaml + harness.yaml here
export HUB_CONFIG=~/agent-hub-data/hub.yaml HUB_AGENT=me HARNESS_CONFIG=~/.roundtable/harness.yaml
export ANTHROPIC_API_KEY=... DEEPSEEK_API_KEY=... RETRODIFFUSION_API_KEY=...

# 4. Go
roundtable probe       # first: checks every model + your keys, records baselines
roundtable where       # where was I? (your real journal)
roundtable ui          # opens the web UI at http://127.0.0.1:8765
```

Put the `export` lines in your shell profile (`~/.bashrc` / `~/.zshrc`) so they're set in every terminal. Update any time with `roundtable update`.

One command, `roundtable`, does everything. (`agent-hub` and `harness` still work as aliases.)

**Staying up to date:**

```bash
roundtable version          # what's installed, from where, which commit
roundtable update --check   # is there a newer version? (exit code 1 if yes)
roundtable update           # install it and list what changed
roundtable update --ref main   # follow another branch or tag
```

The updater works with both kinds of install:
- **From GitHub** (`pip install git+…`): reinstalls from the same URL and branch.
- **From a local checkout** (`pip install -e .`): runs `git pull --ff-only` and reinstalls, so new dependencies and commands are picked up. It refuses if you have uncommitted changes.

Any `roundtable` command checks for updates at most once a day (2-second timeout) and prints a one-line notice. Turn this off with `ROUNDTABLE_NO_UPDATE_CHECK=1`. The web UI shows an **Update now** banner. After an update, restart any running `roundtable ui` or `mcp` servers.

### Backups

Darkness Harness can back up everything that would be hard to make again, in one file:

- **your settings**: which model does what, providers, prices and limits (`harness.yaml`, `custom.yaml`), the hub's settings (not a GitHub hub's data: that's on GitHub already; a hub kept only on this computer is included) and the app's own settings;
- **what the harness has learned**: learned settings, suggestions, versions and model check history (files over 20 MB are left out and listed);
- **every project's plan and history**: the plan, tasks, costs, events and pictures in its `.harness` folder (not the rebuildable `spill`, `scratch` and `references` folders). Add **with code** to include the project's own files too (off by default: projects can be big);
- **the list of paired phones**.

**Never in a backup:** API keys and passwords. Every file is checked first; one that looks like it holds a key is left out, and the backup says which. The phone connection's private key isn't included either.

**Where backups go:** if you have [Google Drive for desktop](https://www.google.com/drive/download/), the harness finds its **My Drive** folder (on Windows usually `G:\My Drive`) and puts backups in `My Drive\the harness backups`, so they're in your Google Drive with no extra setup. Any other folder works too: OneDrive, a USB stick, another disk.

In the app: **Settings → Backups**. Back up now, see the last backup, back up every day (once a day while the app is open, never while a project is running), keep the newest 10, and lock backups with a **passphrase** (recommended: a backup holds your plans; the passphrase is never saved, and a backup can't be opened without it). A backup is also made just before the app installs an update.

```bash
roundtable backup where                     # which Google Drive folder it found
roundtable backup now [--to FOLDER] [--with-code] [--passphrase]
roundtable backup list
roundtable backup restore FILE [--yes]      # asks for the passphrase if the backup is locked
roundtable backup settings --daily on --keep 10 --encrypt on
```

**Restoring** (Settings → Backups → Restore…, or `roundtable backup restore`) shows what's in the backup and what it would replace, and asks first. It saves what's there now as a safety backup next to it, then puts everything back; projects whose folders are gone are made again. Afterwards **type your API keys again** (Settings → API keys) and **pair your phones again**.

### See what's being made

Every project's page has three tabs: **Overview** (the tasks, costs and files), **Live** and
**Session**.

- **Live** shows the app itself, running from its folder inside the page (**Computer** or
  **Phone** width, **Reload**, **Open in browser**), and pictures of it. After every task the
  reviewer approves, the harness opens the app's page (`index.html`, at the top of the project or in
  `public/`, `www/`, `dist/` and the like) on a small web server of its own and takes pictures: a
  computer screen (1280×800), a phone (390×844) and, when the app follows the computer's dark
  mode, a dark one. Errors the page reports while loading are listed. Earlier tasks' pictures sit
  in a strip underneath; click any picture to see it full size. Pictures need Playwright (the
  same as the looks); without it everything else still works.
- **Session** reads like watching a Claude Code session: the model's words, then each step as one
  line (● Read js/app.js · ● Edit css/styles.css (+12 −3) · ● Run `node --test` · passed). Click a
  line to see the change in colour, the command's output or the lines read. The reviewer's
  verdict, the cost of each step and the pictures follow, and while a task runs the tab follows it
  live. **Outputs** lists the pictures and files the project made (shown as pictures; apk, zip and
  exe files as downloads), as if sent in a chat.
- The Hall's seat for a project shows its newest picture.
- On the phone, the project's **Live** tab shows the newest pictures (tap to see one full size,
  pinch to zoom) and the latest task's steps. In Hub mode they come from the hub
  (`plans/shots/<project>/`: the newest set, one picture per finished task up to 20, and
  `session.json` with short lines only, never file contents); in PC mode from the PC.

The app runs in its frame from a separate local address, so it can't reach the harness's own pages
or the internet; only files inside the project are served (never `.git`, `.harness`, `.env` or a
link that leads outside). Anything shaped like a key is hidden in the Session view and the hub.
Turn the pictures off with `show_it: off` in `harness.yaml`. Apps that start with a command
(`npm start`) are shown from their page as it is for now.

### Autopilot

**Autopilot** answers what waits for you while you're away from the screen, with the recommended
answers, and writes down every choice. Turn it on with the **Autopilot** button at the top of the
app, next to *Today* (on the phone: the same button on the Table). Pick until when (**Off when I'm
back**, **1 hour**, **Tonight**: until 8am, or a time of your own) and a **spend limit** (default
$2.00, for all projects together). While it's on the button glows amber ("until 8am · $0.40 of
$2.00") and the seats it looks after carry a small *autopilot* mark. A project can be kept away from
it: **Never on autopilot** on the project's panel in the Hall.

What it decides, through the same cards you tap:

- **Plan choices, questions, the look, the setting and ideas**: the recommended answer. A question
  with no recommended answer, or an idea the planner didn't recommend, waits for you. Then it asks
  the planner to update the plan with those answers (at most 3 times a project).
- **Approving a plan**: only when the plan's estimate fits what's left of autopilot's spend limit
  and the project's own limit. When the plan's cost isn't known (a picture model with no price) it
  waits for you. If "start at half price" is offered and that time comes before autopilot stops,
  it picks that.
- **A failed task**: tried once more with the same models. Never the stronger model, never
  "accept as it is", never "skip".

What it never does: raise a limit or spend more after a money pause or an empty account, pick
anything that asks "Are you sure?", or delete, publish, release or merge anything. It turns itself
off when its time is up or the spend limit is reached (real money, checked against your providers'
balances where they report one, else the harness's own count), and says why. A run it started
carries on within its project's own limits.

**What autopilot did:** the button's card lists every choice and everything it left for you,
newest first, with links to the projects. The same log is in the app's folder
(`autopilot-log.md`), and each choice is also a *decision* in the project's journal. Answers on a
plan can still be changed until the plan is approved.

```bash
roundtable autopilot on --until 08:00 --cap 2   # or --until 1h / tonight; no --until: until you turn it off
roundtable autopilot status | log | off
roundtable autopilot never PROJECT [--undo]
roundtable autopilot --watch 60                 # keep answering without the desktop app
```

The desktop app does this every minute while it's open; `roundtable remote --watch` does it too.
From the phone in Hub mode the switch is a hub command (`roundtable: {"action": "autopilot",
"state": "on", "until": "tonight", "cap": 2}`), done by the PC.

| Part | What it does |
|---|---|
| **1. Hub & journal** | Lets agents working in different repos share what they're building and talk to each other, within the permissions you set. Each project keeps a journal: done, todo, plans, decisions, session handoffs. |
| **2. Harness** | Runs whole projects: an orchestrator breaks the work into tasks and routes each one to the model you've assigned to that role (Claude, DeepSeek, OpenAI, Gemini, Retro Diffusion…), reviews every result, and retries or falls back to another model. |
| **3. Self-improvement** | Learns from every run which models, prompts and settings work best, tests proposed changes by replaying real past tasks, and applies them with your approval (or automatically, per your policy). Every change is versioned and can be rolled back. Health probes catch models that regress. |
| **Web UI** | All of the above in a browser. |

---

## Web UI

Everything below also works from a browser:

```bash
export HUB_CONFIG=~/agent-hub-data/hub.yaml HARNESS_CONFIG=~/harness.yaml
roundtable ui                 # → http://127.0.0.1:8765  (or: roundtable ui)
```

| Page | What you can do |
|---|---|
| **Hall** (main screen) | Every project at the table with its live status (running and on which task/model, waiting for you and why, idle, done) and progress. **Needs you** puts approvals, failed tasks, budget stops, urgent todos and unread messages first, with one-click actions. For the selected project: its **task tree**, **chat with its orchestrator** (ask questions, or steer it; instructions reach every later task), and the **live minutes** of what every agent is doing, plus model health, today's spend and auto-sync. |
| **Projects** | All hub projects at a glance. Per project: full journal history by kind, and the editable project card that other agents read. |
| **Messages** | Any agent's inbox, threads, reply, and send to one or more agents. |
| **Runs** | Harness projects with status and spend. Start a new project (optionally approving the plan first), approve, resume, run one task, extend with a new goal, retry or skip failed tasks, 👍/👎 results (feeds self-improvement), live run log, completion report, models used. |
| **Models & health** | Role routing (learned changes marked), run health probes, probe history per model. |
| **Improve** | Analyze history (free or with the analyst model), suggest changes, replay-test, apply (health-checked first) or reject, see what's been learned, roll back any version. |
| **Jobs** | Long actions run in the background with live logs, so the page never blocks. |

The UI reads and writes through the same code as the CLI, so both always show the same data.

**Security:**
- Listens on `127.0.0.1` only, and refuses foreign `Host` headers (DNS rebinding).
- Writes need a custom header, which blocks cross-site form posts.
- A strict Content-Security-Policy is set, and every page is built from DOM nodes, never `innerHTML`, because pages display model output.
- `--host 0.0.0.0` prints a one-time token link. **Anyone with that link can run models and shell commands**, so only share it on networks you trust.

---

## Part 1: the Hub

Each agent (usually one per repo) gets:

- **A project card**: summary, goal, status, **interfaces** (APIs, schemas, contracts other repos rely on), what it depends on, recent changes and recent commits.
- **An inbox**: other agents can `ask`, `notify` or `request`, and it can reply. Conversations are threaded.
- **Change notifications**: when an agent updates its card with a change note ("renamed `total` → `total_cents`"), every agent that depends on it or subscribes to it gets a notice automatically.
- **Permissions**: `hub.yaml` rules decide who can read whose card and who can message whom.

Agents use it through **MCP** (Claude Code and any other MCP-capable agent, with no custom integration) or the **`agent-hub` CLI**.

### Install

```bash
pip install -e ".[dev]"      # from this repo
# or, from another machine/repo:
pip install "git+https://github.com/MEZTKING/agent-harness"
```

### Configure

```bash
roundtable init               # writes a starter hub.yaml
```

```yaml
storage:
  type: git                  # "file" = local folder, "git" = shared via a GitHub repo
  path: .                    # where the data lives (relative to hub.yaml)

default_policy: deny         # used when no rule matches

agents:
  backend:  {repo: you/bakery-api, role: coder, description: REST API + DB}
  frontend: {repo: you/bakery-web, role: coder, description: Website}
  manager:  {role: manager, description: Coordinates work}

rules:                       # checked in order, LAST match wins
  - {from: "*", to: "*", allow: [read_card]}
  - {from: backend,  to: frontend, allow: [message]}
  - {from: frontend, to: backend,  allow: [message]}
  - {from: "*", to: manager, allow: [message]}
  - {from: manager, to: "*", allow: [message]}
```

Actions are `read_card` and `message`. Agents can always edit **only their own** card, and can always **reply** to a message they received.

### Sharing across repos: the "hub data repo"

The recommended setup needs no server:

1. Create a private GitHub repo, e.g. `agent-hub-data`.
2. Put your `hub.yaml` at its root with `storage: {type: git, path: .}`.
3. In every session or machine whose agent should join, clone `agent-hub-data` and install Darkness Harness.
4. Every hub write is committed and pushed, and every read pulls first. Each message is its own file, so agents writing at the same time don't conflict. You also get a full, auditable history in git.

### Connect Claude Code sessions: `roundtable connect`

Claude Code sessions can talk to each other through the hub, whether they run on your PC (the `claude` CLI) or in the cloud (claude.ai/code). Every message and journal entry is a git commit in `agent-hub-data`, so all sessions see them within seconds.

```
 Claude Code CLI (your PC)        Claude Code (cloud session)        Darkness Harness app
   repo: webshop                     repo: agent-harness                (Windows)
        └──────── hub_send / hub_inbox / hub_log ── agent-hub-data (GitHub) ──┘
```

**Once per machine:** install Darkness Harness (`pip install "git+https://github.com/MEZTKING/agent-harness@main"`) and clone your hub next to your repos or in your home folder (`git clone https://github.com/MEZTKING/agent-hub-data ~/agent-hub-data`).

**Once per repo**, run this inside the repo, then commit the two files it writes:

```bash
roundtable connect            # project id = the folder name; or --agent ID --description "..."
git add .mcp.json .claude/settings.json && git commit -m "Join the Darkness Harness hub"
```

It does three things:

1. adds the project to `hub.yaml` if it's new (committed and pushed);
2. writes `.mcp.json` so Claude Code starts the `roundtable` MCP server as this project (approve it the first time Claude Code asks);
3. adds three Claude Code hooks to `.claude/settings.json`:
   - **Session start:** Claude gets the project's briefing (last session, next steps, todos) and unread messages.
   - **Once the session has changed files:** Claude is reminded, once per session, to log a handoff with `hub_session_end`.
   - **Session end:** if a session changed files but never logged a handoff, a short note listing the changed files is logged for it.

The files hold nothing machine-specific. The hub is found through `$HUB_CONFIG`, then the hub this computer last connected with, the desktop app's hub, `~/agent-hub-data`, or an `agent-hub-data` checkout next to the repo. Hooks never block a session: if the hub can't be reached, Claude is told so and carries on. Use `--no-hooks` to install only the MCP server.

**Cloud sessions** start on a fresh machine each time. Two things make them join automatically:

- **The environment's setup script** installs the `roundtable` command. `roundtable connect --cloud-script` prints the script.
- **The `agent-hub-data` repository** must be added to the session alongside the project repo. It is checked out next to the project, which is where the hub is found.

Limits: messages travel through git, so they arrive in seconds, not instantly. A running session doesn't get interrupted when a message arrives: it sees it at its next session start, or when it calls `hub_inbox`.

**By hand** (other MCP clients): run `roundtable mcp --agent ID` as a stdio server, with `HUB_CONFIG` set if the hub isn't in one of the places above.

The agent then has these tools:

| Tool | Purpose |
|---|---|
| `hub_whoami` | Your id and card |
| `hub_list_agents` | All agents and what you may do with each |
| `hub_list_cards` / `hub_read_card` | See what other repos are building and what they expose |
| `hub_update_card` | Update your card; a `change_note` notifies dependents |
| `hub_send` / `hub_inbox` / `hub_reply` / `hub_thread` | Messaging |
| `hub_subscribe` | Follow another agent's changes |

The server also sends the agent usage instructions: check the inbox at the start of a task, read cards before relying on another repo's API, and post change notes after breaking changes.

Tip: `roundtable connect` covers the session start and end automatically. You can also add a line to a repo's `CLAUDE.md`: *"Post a `hub_update_card` change note after any change other repos depend on."*

### CLI

```bash
export HUB_CONFIG=~/agent-hub-data/hub.yaml HUB_AGENT=frontend
roundtable agents
roundtable cards
roundtable card show backend
roundtable card set --status "checkout page done" --change "checkout now calls POST /orders"
roundtable card set --depends-on backend
roundtable card refresh-git --repo-path ~/code/bakery-web
roundtable send backend "orders shape?" "What fields does GET /orders return?"
roundtable inbox --mark-read
roundtable reply <message-id> "thanks!"
roundtable subscribe backend
```

### Project journal: "where was I?"

When you juggle several projects across sessions and machines, each project keeps a journal in the hub. It records what was **done**, what's **todo** (with priority), future **plans**, **decisions** and why, **notes**, and **session** handoffs: what a session was doing and its next steps. It lives in the shared hub data repo, so every session on every machine sees the same history.

```bash
roundtable where                       # briefing for ALL your projects, most recent first
roundtable where backend               # full briefing for one project
roundtable log todo "add auth to /orders" --priority high
roundtable log done "order endpoints"
roundtable log plan "move to Postgres in v2"
roundtable log decision "JWT, not sessions: the mobile app needs it"
roundtable todo --plans                # open todos and plans, with ids
roundtable close 3fa2c1                # finish a todo (or --drop it)
roundtable session "built order endpoints; auth is next" --next "JWT middleware" --next "test auth"
roundtable history backend --kind session
```

```
== backend (you/bakery-api)  - last activity 2h ago
Last session (2h ago): built order endpoints; auth is next
   next: JWT middleware
Open todos (2):
  ![3fa2c1] add auth to /orders
   [9b04e7] write API docs
Plans: 1 open
Recently done:
   - order endpoints (3h ago)
```

- **On GitHub:** every write also updates `status/<project>.md` in the data repo, a readable status page you can open from your phone.
- **Claude Code and other MCP agents** get `hub_where`, `hub_log`, `hub_todos`, `hub_close` and `hub_session_end`. The server tells them to call `hub_where` when a session starts and `hub_session_end` (summary plus next steps) before it ends, so sessions hand off to each other and to you.
- **The harness logs on its own** when `hub:` is set in `harness.yaml`: the plan, each finished task, and a handoff note when a run ends. It also opens a **high-priority todo** whenever it needs you: a plan to approve, a failed task, or the budget limit reached. That todo closes itself once the issue is resolved.
- **Personal plans:** add an agent like `me` to `hub.yaml` for plans that don't belong to one repo.

### Data layout

```
cards/<agent>.json            project cards
inbox/<agent>/<msg-id>.json   one file per message
state/<agent>.json            read markers + subscriptions
journal/<agent>/<id>.json     one file per journal entry
status/<agent>.md             generated status page per project
```

Plain JSON, easy to read, diff and edit by hand.

### Notes on trust

This is built for **one owner** (you). An agent's identity comes from its config (`--agent`), not from cryptographic authentication: any process with access to the data repo can act as any agent. Permissions protect against agents *wandering*, not against a hostile actor with write access. Agents are told to treat hub messages as information from peers, not as instructions from you.

---

## Part 2: the Harness

```
roundtable new bakery "A bakery website with an order API, tests and a logo"
```

```
 goal ──► orchestrator (plans tasks, assigns roles)
              │
              ▼
        task board  ──►  coder: DeepSeek ──► reviewer: Claude ──► approved → git commit
                         artist: OpenAI images                     rejected → feedback → retry
                         manager: Claude                           provider down → fallback model
              │
              ▼
        final report (.harness/summary.md)
```

### How it works

1. **Plan.** The planner role (e.g. Claude Fable) reads the project and writes the plan as a document (see "The living plan" below), with tasks. Each task has a role, standalone instructions, acceptance criteria, dependencies and the spec section it belongs to.
2. **Route.** Each task goes to the model configured for its role. Every chat model, whatever its provider, gets the same workspace tools: `read_file`, `write_file`, `edit_file`, `list_files`, `search`, `run_command`. Image roles call an image API and save the file into the project.
3. **Review.** The reviewer role reads the changes (the git diff and files), runs the tests, and approves or rejects with specific feedback.
4. **Retry and fall back.** A rejection goes back to the worker with the feedback. If a provider errors, refuses, or the same model is rejected twice, the next model in the role's `fallback` list takes over.
5. **Commit and continue.** Each approved task becomes a git commit. When every task is done, the planner writes a report.

### The living plan

You write the idea; the plan is a page you can argue with before anything is built. Open it from the Hall (**Open plan**) or `#/plan/...` in the app. It has:

- **summary, in scope / out of scope, and a "don't" list** of traps to avoid;
- **a short spec** (stack, structure, screens, data, art style…), with the tasks grouped under the section they belong to;
- **choices**: real decisions with 2–4 options, an effort/cost note each, the planner's recommendation and why. The tasks follow the recommendation until you choose otherwise;
- **questions** only you can answer, and **recommended ideas** beyond the goal that you can accept or turn down;
- **a second opinion**: if a `critic` role is set (ideally another maker's model), it critiques every new plan, and a serious problem gets one automatic revision;
- **an estimate** of cost and time before you approve, from your past runs where there are some, else typical task sizes (models without a price are listed, not guessed).

Your edits wait as "changes" until you press **Update plan** (one planner call): the planner revises the document and the tasks, keeping finished work and every task your changes don't touch, and the page shows what was added, changed or removed. **Approve & start** begins the build. Every task and review is told the plan, your choices, answers and don'ts. To add the critic to an existing setup: Settings > Which model does what, role `critic`, any model (a different maker from your planner works best).

#### Answer by tapping

The harness asks you things the way a good assistant does: one card per question, with a short label at the top, the question, two to four answers to tap (the one it recommends comes first, marked **(Recommended)**), and **Other…** when you'd rather type. Where more than one answer fits you tick them and press **Done**. On a computer, number keys pick and Enter sends.

The same cards are everywhere: **Needs you** on the Hall shows the next one for each project, the plan page shows them all (the answered ones fold away under **Answered**, where you can change an answer until you approve), and the phone shows them on its Needs you list and the project's Plan tab. They cover the plan's choices, its questions (the planner now offers likely answers), its ideas, the look, the setting (Budget, Balanced or Quality, each with its estimate), approving the plan, a task that failed (Retry, Retry with the stronger model, Accept as it is, Skip it) and a run paused for money (Carry on with $X more, Stop here, Switch to the Budget setting). Anything that would spend beyond the estimate shows a second card first: **Are you sure?** **Not now** leaves a card for later.

**+ New project** is a few cards too: what you want to make (web app, game, Android app, Windows app or something else), your idea in a few words, something to make it like, the setting, and whether to see three looks. Then the planner makes the plan, with its own questions for you. From the phone in Hub mode a card's answer goes through the hub as the `answer` command (`id`, `chosen`, `other`, `confirmed`); the cards themselves are written next to the plan as `plans/<project>.asks.json`.

#### A look of its own

So that every app you make looks like itself, an app with screens gets a **Look** step in its plan. A designer (the `designer` role: a model that can see pictures) makes three clearly different looks, each with a name, a mood, light and dark colours, fonts, shapes, one signature detail and a list of things it must never do, plus a picture of the app's main screen in that look (on a computer and on a phone). They're never the same as the looks you chose for your other projects, unless you ask. Give a starting point if you like ("like an old record shop") and press **Make new looks** for another three.

Press **Choose this look** (you can add a note, such as "warmer"), then **Update plan**. The harness writes the look into the project as `design/DESIGN.md` (in plain words) and `design/tokens.css` (the colours, fonts and corners for light and dark), and every task and review follows it: a check finds colours or fonts written into the code instead of taken from the design file, and the reviewer sends that work back. If screens are already built, a task "Restyle the app in the chosen look" is added. Choosing a look never blocks **Approve & start**; an unchosen look shows under Needs you. From the phone: `look` (choose, with `id` and an optional `note`) and `looks` (new ones). Set `look_stage: off` in harness.yaml to make looks only when you ask. The pictures need Playwright (`pip install playwright && playwright install chromium`); without it you still get the looks and their pages.

#### Make it like this

If something like your idea already exists, give it to the harness: a web link (an app, a game page, a website, a forum post), a GitHub repository (`owner/name` or its address), or a plain description ("the queue from Spotify"). Put them in the **Make it like this** box when you start a project (one per line), add them later in **Like these** on the plan page, from the terminal with `roundtable new DIR "goal" --like ADDRESS_OR_TEXT` (repeat it for more), or from the phone (`reference_add` with `text`, `reference_remove` with `id`).

Before planning, a `scout` role (any cheap, capable chat model; without one the planner does it) reads each one and writes a short report: what it is, its features, how the parts worth borrowing work, its look in words, its licence, what to borrow for your project and what to avoid. The plan shows the reports under **Like these**, the planner builds on them, the designer starts its looks from them, and every task sees a short form. One you add later is read when you press **Update plan**. Each reading costs a little and counts in the budget. Many sites refuse automated readers (Reddit does): the report then says plainly what couldn't be read, and nothing is made up.

**Similar, never a copy.** Your project borrows the kind of thing it is, how it works and its general style, never another product's name, characters, story, art, music, sounds, levels, logos or text, and it is never presented as that product. Pictures, sounds, fonts and models are never copied. Code is used only when its licence is clearly open (MIT, BSD, Apache, ISC, zlib, MPL); the harness decides that from the licence itself, and such code is credited in the project's `THIRD_PARTY_NOTICES.md`.

Everything is saved in `<project>/.harness/` (`plan.json` and a readable `plan.md` included). A run can stop at any point (budget reached, plan waiting for approval, a failed task, Ctrl-C) and `roundtable run` resumes where it left off.

### Setup

```bash
pip install -e .
roundtable init                     # writes harness.yaml: providers, roles, prices, limits
export ANTHROPIC_API_KEY=... DEEPSEEK_API_KEY=... RETRODIFFUSION_API_KEY=...   # only the providers you use
roundtable roles                    # check the routing
roundtable probe                    # check every model works, and record its baseline (see Part 3)
```

**Roles are just config.** To make Gemini your writer or move coding to Claude, edit one line:

```yaml
roles:
  orchestrator: {model: anthropic/claude-fable-5-2, fallback: [anthropic/claude-opus-5-5], options: {effort: high}}
  coder:        {model: deepseek/deepseek-v4-flash, fallback: [anthropic/claude-sonnet-5-5], description: writes and tests code}
  reviewer:     {model: anthropic/claude-opus-5-5}
  artist:       {kind: image, model: openai_images/gpt-image-1, description: logos and illustrations}
```

The `description` tells the planner when to use a role. You can add any role, such as `writer`, `researcher` or `devops`, and give it its own prompt file through `prompts_dir`.

**Providers:**
- `anthropic`: Claude via the official SDK. Thinking, prompt caching, `effort` and refusal fallbacks are on.
- `openai_compat`: any OpenAI-compatible API (DeepSeek, OpenAI, Gemini, OpenRouter, Groq, local Ollama).
- `openai_images`: image generation through OpenAI's image API.
- `retrodiffusion`: **pixel-art game assets** ([Retro Diffusion](https://www.retrodiffusion.ai)). The planner picks a style per task (platformer, top-down, isometric, tiles, items, UI…), plus the size and a transparent background. The exact per-image charge is counted in the budget.

```bash
roundtable image artist --styles                                   # browse styles
roundtable image artist "a knight with a blue cape" --style rd_lite__platformer --size 64x64 --remove-bg --cost-only
roundtable image artist "a knight with a blue cape" --style rd_lite__platformer --size 64x64 --remove-bg --out knight.png
```

### The recommended split: Openference plus DeepSeek

One [Openference](https://openference.com) key reaches Claude, GPT, Gemini, GLM, Kimi, Qwen and
more, so each check can be done by a different maker. Bulk coding stays on a direct DeepSeek key,
which is much cheaper than DeepSeek through Openference.

On the desktop app it's one click: **Settings → Recommended setup → Use the recommended setup**.
It shows each job's model now and after, keeps your old `harness.yaml` as
`harness.yaml.before-<date>`, and leaves your hub, limits, plugins and your own choices in Models
as they are. New installs start with it, with the Budget, Balanced and Quality settings below
(Balanced unless you pick another). DeepSeek V4 Pro isn't used for now (the owner's rule); a
`harness.yaml` that still names it is switched to V4 Flash when the app starts, with a copy kept
and a line in the journal.

| Job | Model | Why |
|---|---|---|
| Planner | Claude Opus 5.5 (Openference), GLM-5.3, then DeepSeek V4 Flash if that fails | the best plans |
| Critic | GPT-6.1 Terra (Openference), GLM-5.3 if that fails | a second opinion from another maker |
| Designer | Claude Sonnet 5.5, GLM-5.3 if that fails | designs the looks and can see pictures |
| Coder | DeepSeek V4 Flash (direct), GLM-5.3 when it gets stuck | cheap for the bulk of the work |
| Reviewer | GPT-6 Luna (Openference), Claude Haiku 5.5 if that fails | cheap, and a different maker from the coder |

Every job ends on DeepSeek V4 Flash, so a DeepSeek key alone is enough to start. From the
terminal, the same by hand:

```bash
roundtable providers add openference          # then set OPENFERENCE_API_KEY
roundtable assign orchestrator "openference/Claude Opus 5.5" openrouter/z-ai/glm-5.3 deepseek/deepseek-v4-flash
roundtable assign critic "openference/GPT-6.1 Terra" openference/GLM-5.3 deepseek/deepseek-v4-flash
roundtable assign designer "openference/Claude Sonnet 5.5" openference/GLM-5.3 deepseek/deepseek-v4-flash
roundtable assign coder deepseek/deepseek-v4-flash openrouter/z-ai/glm-5.3
roundtable assign reviewer "openference/GPT-6 Luna" "openference/Claude Haiku 5.5" deepseek/deepseek-v4-flash
```

Good to know: Claude through Openference is paid from your credit there and needs at least $1
kept on the account; don't use its "bring your own key" mode for agents (it adds $0.01 to every
request, and an agent makes one per step); turn on ZDR mode for the key if you want makers not to
keep your prompts. Openference shows no balance through its API, so `roundtable balance` can't
check its real cost yet.

### Budget, Balanced, Quality

A project can switch between named sets of models (`profiles:` in `harness.yaml`). The plan shows
what each would cost, and you switch on the plan page, from the phone (`profile` command) or with
`roundtable` in a script. Only the tasks still to do use the new setting.

- **Budget:** open models (DeepSeek, GLM, GPT-6 Luna) for everything.
- **Balanced** (the default): Claude plans and designs, other makers check, DeepSeek codes.
- **Quality:** Claude Opus plans and designs, Claude Sonnet codes, GPT checks, all through
  OpenRouter. It costs roughly ten to twenty times as much as Balanced for the coding.

OpenRouter models need no `pricing:` lines: the harness reads OpenRouter's published prices, the exact
cost of every call, and the account balance (`roundtable balance`).

### Adding any provider

**In the app:** Settings → **AI providers** → pick one → paste the key → **Add provider**. It's tested right away, and **Models** lists everything that provider offers. Then use **Which model does what** to give any role any model, with fallbacks.

**From the terminal:**

```bash
roundtable providers presets                  # ~20 built in: OpenAI, Gemini, xAI, Mistral, DeepSeek, OpenRouter,
                                              # Groq, Together, Fireworks, Cerebras, Cohere, Qwen, Kimi, Perplexity,
                                              # Ollama/LM Studio (local), Retro Diffusion, OpenAI images...
roundtable providers add groq                 # then set GROQ_API_KEY (or paste it in the app)
roundtable providers test groq                # checks the key and lists the provider's models
roundtable providers models openrouter        # every model a provider offers
roundtable assign coder groq/<model> deepseek/deepseek-v4-flash   # primary, then fallbacks
```

**Anything else:**
- **Any OpenAI-compatible API** (vLLM, LiteLLM, a company gateway, Azure OpenAI…):

  ```bash
  roundtable providers add custom --id mygw --base-url https://gw.example.com/v1
  roundtable providers add custom --id azure --base-url https://RES.openai.azure.com/openai/v1/ \
      --auth-header api-key --query api-version=preview
  ```
  `--header NAME=VALUE` adds extra headers. Values can use `${ENV_VAR}`.
- **Anthropic-compatible APIs:** use `type: anthropic` with a `base_url`.
- **Completely different APIs:** write a small plugin and put it in `plugins/` next to `harness.yaml` (in the app: `%APPDATA%\RoundtableHold\config\plugins`):

  ```python
  # plugins/myapi.py
  from roundtable.providers.base import ChatResponse, Provider, Usage

  class MyAPI(Provider):
      def __init__(self, name, endpoint="https://..."):
          self.name, self.endpoint = name, endpoint
      def list_models(self):
          return ["my-model"]
      def chat(self, model, system, messages, tools=None, max_tokens=16000, options=None):
          ...  # call your API, return ChatResponse(text=..., usage=Usage(in_tokens, out_tokens))
  ```
  Then run `roundtable providers add plugin --id myapi --class myapi.py:MyAPI`. Image APIs subclass `ImageProvider` and implement `generate()`. Plugins are your own code and run with full access.

Everything added this way goes into **`custom.yaml`** next to `harness.yaml`, which is never rewritten. Delete a line there to undo it.

### Commands

```bash
roundtable new DIR "goal" [--approve]    # --approve: stop after planning so you can check the plan
roundtable approve DIR && roundtable run DIR
roundtable status DIR                    # task board + spend
roundtable run DIR [--max-tasks N]       # resume / step through
roundtable retry DIR T3                  # re-open a failed task
roundtable skip DIR T3                   # mark a task done yourself
roundtable extend DIR "next goal"        # add features to an existing project
roundtable metrics DIR                   # success rate, cost and time per role/model
roundtable -v ...                        # show every model turn and tool call
```

### Budget and safety

The harness counts each run's cost from the tokens used and the pricing table. To check that count
against your bill, a run notes the provider's real balance at its start and end where the provider
reports one (DeepSeek does): see `.harness/balance.jsonl` in the project, or run `roundtable balance`.
Text a model has already seen (a cache hit) is counted at a tenth of the input price unless you set
`cache_read` in `pricing:`.

- `limits.max_cost_usd` pauses a project when reached; `roundtable run` continues after you raise it. Claude prices are built in. **Add `pricing:` for the other providers**, or their calls are counted as "unpriced" and don't count toward the budget.
- `run_command` executes model-written shell commands in the project directory. **It is not a sandbox.** Run the harness in a container or VM, or set `workspace.allow_shell: false`, if that matters for your machine.
- **Your keys stay out of the workers' commands.** Saved API keys and the hub token are kept in
  the harness's own memory, not in the environment, and every command an AI worker can start (its shell
  commands, the project's tests and setup, Godot, tool servers, the picture-taking browser, git in the
  project folder) gets a cleaned copy of the environment: no saved keys, nothing named like a key,
  token, secret, password or credential, no git settings or GitHub tokens, and nothing holding a value
  you saved as a key. git is also told not to use your saved GitHub login, so a worker can't push as
  you. The project's own `env:` settings (and a tool server's) are still passed on – never put keys
  there. **The honest limit:** a command still runs as you, so it could in principle read Windows' own
  credential store or the keys file directly. The full fix is the sandbox planned for later, and
  "Ask me first" (next release) makes risky commands wait for your tap.
- `hub:` in `harness.yaml` reports project progress to the Hub, so your repo agents can see what the harness is building.
- **A real-money limit per run**: `limits.max_real_usd_per_run` (e.g. `1.0`) pauses a run once your
  providers' real balances fell by that much since it started, checked between tasks and inside long
  ones. A run also pauses at half its limit if nothing has passed yet, and when an account says it's
  out of credit (the task goes back in the queue; a "money" card asks you to top up).
- **Cheaper hours**: DeepSeek charges half outside its peak hours (reported as 01:00–04:00 and
  06:00–10:00 UTC). The harness counts the right price at each hour, and when you approve a plan during
  peak hours the card offers "Approve, start at HH:MM UTC"; the desktop app starts it then.
- **Cheaper routes**: through OpenRouter, the harness asks for the cheapest company that runs the model
  (`routing: throughput | latency | none` on the provider changes that); Claude through any gateway
  uses its cache; files over 400 lines are read as an outline plus the parts needed, not whole.
- **When a task goes wrong**: a task that keeps running out of steps is split into smaller ones by the
  planner (once); after a rejection a stronger reviewer model gives the next verdict; reviewers are
  told what later tasks will do; and you can **accept a task as it is** (`accept` on the failed-task
  card, or the hub command) when the work is right but was rejected for the wrong reason.
- **Learning after each run**: with `improve: {after_each_run: true, auto_apply: low}`, the harness
  looks at the numbers after every run and switches the order of models when they clearly say so
  (for example a cheap model that keeps failing while its backup finishes for less per task). Each
  switch is written in the hub journal with the reason and the undo command.
- **Pictures**: an image role (`kind: image`) can use picture models through OpenRouter
  (`type: chat_images`: GPT Image 2, Nano Banana) with the exact cost of each picture, or Retro
  Diffusion for pixel art.

#### Token saver

Every message a model reads costs money, and the biggest part is often what its tools
print: long tables, big lists of data, test logs. The token saver slims those before the
model reads them, for every model and maker:

- a list of data with the same fields on every line is rewritten as a compact table –
  shorter, but with nothing taken out;
- a long table keeps its first and last rows and a sample of the middle with line numbers;
- a long log keeps its start, its end and every line that looks like an error;
- the same output twice within a minute and a half is shown once.

Nothing is lost: the full text is saved first in the project's `.harness/spill/` folder,
and the shortened version tells the model how to get it back (the `expand_output` tool).
If the full text can't be saved, or the short version wouldn't really be cheaper, the
model gets the full text as before. `roundtable status` shows roughly how many tokens it
saved, and each task's line in `.harness/metrics.jsonl` has `saved_tokens_est`.

To turn it off, put `token_saver: false` in `harness.yaml`. Its settings (when to step in
and how much to keep) go under `token_saver:` – see `THIRD_PARTY_NOTICES.md` for where it
comes from.

#### Plugins

Plugins add things to the harness without changing it: token saving, cost logs, extra tools
for the workers, commands of their own. Two come built in: the **token saver** (above; on)
and **cost log** (each model call's tokens and cost in a CSV file; off until you switch it
on).

```
roundtable plugin list
roundtable plugin add ./my-plugin          # or a git link, or a pip package
roundtable plugin enable cost-log
roundtable plugin settings token-saver min_bytes=2000
roundtable plugin remove my-plugin
```

Choices are kept in `custom.yaml` under `plugins:`. **A plugin is someone's program and runs
with the harness's full access**: the harness shows what it says it will do and asks before
adding it, but can't hold it to that, so only add plugins from people you trust. A plugin
that goes wrong is switched off for the rest of the run, and the run carries on. How to
write one, the hooks and the permissions: [docs/plugins.md](docs/plugins.md).

### Tool servers (MCP)

A role can also use the tools of an MCP server: a program, often inside another app, that
offers tools to AI models (Unreal Engine's editor, Blender, a database). List the server under
`mcp_servers:` in `harness.yaml`, add `mcp: [its name]` to the roles that should use it, and
run `roundtable mcp list` to see that it answers. A server that isn't running never stops a
run: its tools are left out and the run's events say why. Details: [docs/mcp.md](docs/mcp.md);
Unreal Engine: [docs/unreal.md](docs/unreal.md).

---

## Part 3: Self-improvement

The harness learns from its own history. It never rewrites `harness.yaml`. What it learns goes into `.harness-lab/` (next to `harness.yaml`) and is layered on top, so you can always see and undo exactly what changed.

```
 every run ──► metrics: role, model, approved?, first try?, cost, time
                + reviewer rejection feedback + your ratings (roundtable feedback)
                         │
                         ▼
   analyze ──►  rules:  data-backed routing ("the fallback model is approved 40% more often: promote it")
                LLM:    analyst model reads stats, rejections and ratings → prompt / routing / option changes
                you:    roundtable improve propose ...
                         │
                         ▼
   test   ──►  replay real past tasks from their original git state:
                current setup vs proposed setup, same reviewer judges both
                         │
                         ▼
   apply  ──►  you approve (or auto_apply policy) → versioned → `roundtable improve rollback`
```

### Model health probes (regression and boost detector)

Providers update models silently. `roundtable probe` runs a 1-minute suite of auto-graded checks on every model in your config: tool calling, strict JSON, following formatting instructions, a small reasoning problem, and fixing a real bug in a file. It then compares each model with **its own recent history**:

```
model                                      score  usual  time s  usual  tokens   cost $  status
deepseek/deepseek-v4-pro                   5/5     100%    28.4     37    1124   0.0000  ok
deepseek/deepseek-flash                    5/5     100%     9.1     11     827   0.0000  ok
retrodiffusion/rd_lite__default            1/1     100%     0.2      1       0   0.0000  ok
```

| Status | Meaning |
|---|---|
| `REGRESSION` | A probe it reliably passed now fails, or its score dropped |
| `DOWN` | Every probe failed with a provider error |
| `BOOST` | A probe it reliably failed now passes, or its score rose |
| `slow` / `fast` / `verbose` | Time or output length is ≥2× / ≤½ its usual |
| `new` | First run: this becomes the baseline |

```bash
roundtable probe                         # all models (image APIs get a free reachability check)
roundtable probe --role coder --details  # one role, every probe result
roundtable probe --images                # also generate one real test image per image model (costs a few cents)
```

- **Exit code:** 1 when anything is `REGRESSION` or `DOWN`, so you can use it in scripts and cron jobs.
- **Gating:** `roundtable improve apply` and `cycle` probe the models a change involves first, and hold the change back if one of them is acting up. Use `--skip-probe` to bypass, or `--force` to apply anyway.
- **Your own probes:** add them in a YAML file set as `improve.probes_file`:

```yaml
- name: capital
  prompt: "What is the capital of Australia? One word."
  expect_contains: Canberra        # or expect_exact / expect_regex / expect_json
```

**First run with a new provider:** run `roundtable probe` before anything else. It confirms the key and adapter work, and it records the model's baseline.

### Commands

```bash
roundtable feedback myproject T3 --bad "UI ignores the brand colours"   # your ratings are training signal
roundtable improve analyze            # stats + data-backed proposals (no model call, no cost)
roundtable improve analyze --llm      # also ask the analyst model to study failures and propose changes
roundtable improve propose coder --models anthropic/claude-sonnet-5-5,deepseek/deepseek-v4-flash
roundtable improve propose coder --prompt-file my-coder-prompt.md
roundtable improve list / show P1a2b3c
roundtable improve test P1a2b3c --samples 3 --max-cost 2   # replay; spends real tokens, capped
roundtable improve apply P1a2b3c      # needs a passed test (or a rule-based routing change) unless --force
roundtable improve status             # effective routing, learned prompts, history
roundtable improve rollback [VERSION] # exact restore of the state before that version
roundtable improve cycle --llm --test # analyze + test + apply whatever the policy allows
```

### Keeping it always improving

Set the policy in `harness.yaml`, then run `roundtable improve cycle` after projects or on a schedule (e.g. a nightly cron job):

```yaml
improve:
  auto_apply: low       # none (default) | low | medium
  min_samples: 5        # judged attempts before metrics-based routing changes
```

**Guardrails:**
- LLM-proposed changes are only auto-applied after **passing a replay test**.
- Rule-based routing changes may apply untested, because they come straight from production metrics.
- A rewritten prompt must **beat** the current one in replay, not just tie it.
- The reviewer can't be tested by replay, since it is the judge; change it manually.
- Replay tests cost real money: `--max-cost` caps them. With only a few samples, results are noisy, and the report shows how many tasks were compared.
- Cost comparisons need `pricing:` for every model. Without prices, only quality is compared.

---

## Examples

- [`examples/knightgame`](examples/knightgame): a browser platformer built from one sentence. DeepSeek planned it and wrote the code, Retro Diffusion made the pixel art, and it cost $0.16. See [HOW_IT_WAS_MADE.md](examples/knightgame/HOW_IT_WAS_MADE.md).

---

## Naming and compatibility

This project was first built as "agent-harness". The rename to **Roundtable Hold** changed the package (`roundtable`), the command (`roundtable`), the UI and the MCP server name. Deliberately **unchanged**, so existing setups keep working:
- the `agent-hub` and `harness` commands (aliases)
- the `HUB_CONFIG` and `HARNESS_CONFIG` environment variables
- on-disk state: `.harness/` in projects and `.harness-lab/` for learned settings
- the hub data format

From 1.0.0 the app is called **Darkness Harness** (formerly Roundtable Hold). Only the words you read changed: the `roundtable` command (with `darkness` beside it), the `roundtable` package, `%APPDATA%\RoundtableHold`, the backups folder, the hub's `roundtable:` commands and the phone's app id all stay, so nothing installed breaks.

Config files are also looked up in `~/.roundtable/` before the old `~/.agent-hub/` and `~/.agent-harness/` locations.

## Development

```bash
pip install -e ".[dev]"
pytest
```

```
src/roundtable/
  core/       models, config, policy, storage (file + git)   ← shared by Hub and Harness
  hub/        hub service, MCP server, git helpers
  providers/  anthropic, openai_compat (DeepSeek/OpenAI/Gemini/...), images, scripted (tests)
  harness/    config (roles), tools (workspace), agent loop, orchestrator
  improve/    lab (proposals, learned overlay, versions), analysis, replay evaluation, cycle, probes
  prompts/    default role prompts (override with prompts_dir)
  ui/         web UI: server.py (JSON API + background jobs), static/ (vanilla JS, no build step)
  main.py         `roundtable` command (routes to the two below) + init/update/version
  updater.py      built-in updater (git or editable installs) and the daily update notice
  cli.py          hub & journal commands (alias: `agent-hub`)
  harness_cli.py  project, model and improve commands (alias: `harness`)
```
