<!-- The README's "What's new" sections, bundled with the app for its "What's new" card. Written by `python -m roundtable.updater --whatsnew-bundle`; edit the README instead. -->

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
