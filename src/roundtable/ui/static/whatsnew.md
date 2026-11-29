<!-- The README's "What's new" sections, bundled with the app for its "What's new" card. Written by `python -m roundtable.updater --whatsnew-bundle`; edit the README instead. -->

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
