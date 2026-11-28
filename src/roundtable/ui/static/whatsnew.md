<!-- The README's "What's new" sections, bundled with the app for its "What's new" card. Written by `python -m roundtable.updater --whatsnew-bundle`; edit the README instead. -->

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
