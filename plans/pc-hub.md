# The PC as the main hub (1.7.0)

The owner asked (28 November 2026): "can we use my phone as the hub, would that be faster (and pc main if its
one)" and chose **"Yes, PC main"**. The phone as the hub was turned down: Android stops apps serving in the
background, and the PC couldn't reach the phone away from home.

## In one line

When the PC is on, it is the hub: the phone talks straight to it and every tap is done at once. GitHub (the
private hub repository) becomes a copy kept up in the background, and the phone uses it only when the PC is
off. Nothing is lost either way, and nothing is done twice.

## How a tap travels

1. **Straight to the PC** when it answers. On the same Wi-Fi by the address the pairing saved (the phone finds a
   PC that moved by asking the Wi-Fi, `net/Discovery.kt` and `discovery.py`, answered only for the pinned
   certificate); away from home only through a route that already exists (Tailscale). The phone asks "are you
   there?" first (`/api/ping`) unless the PC answered in the last 30 seconds, and waits at most **2 seconds**
   (`PcHub.ANSWER_MS`).
2. **The PC acts at once.** A command for a project this PC builds (`POST /api/hub/command`) is put in the hub and
   done straight away (`pchub.act_now` runs `remote.process` now, not at the next one-minute sync). Answers, card
   taps, chat lines, approvals and settings already went to the PC's own routes.
3. **GitHub in the background.** While the desktop app runs, each hub write is committed in the PC's copy at once
   and pushed together with the others once things go quiet for 2 seconds (at most 10 seconds after the first;
   `core/store.BackgroundPush`). A claim (who builds a project, who answers a chat turn) still goes to GitHub at
   once, because the first to reach it wins. If GitHub can't be reached, the changes stay on the PC and go every
   30 seconds until they do; if the app closes first, the next start sends them.
4. **When the PC doesn't answer**, the phone does what it did before 1.7.0: the tap goes into the hub on GitHub,
   addressed to the PC, and the PC does it when it's back (remote.py, chat.drain).

## Never twice

Every tap carries one id (`op`, 22 letters, made on the phone): the `X-Roundtable-Op` header straight to the PC,
an `op` field in a hub command. The PC keeps the ids it has done with their answers (`pchub.OpLog`,
`phone-ops.json` in the app's folder, the newest 500 for a week):

- the same tap straight again (its answer was lost on the way) gets the first answer back, marked `repeat`;
- the same tap through GitHub after the phone gave up waiting is skipped when the PC reads it (`remote.process`);
- a tap that failed before it did anything is forgotten, so it can be tried again.

A command sent on through the hub is checked twice: the sending (`sent-<op>`) and the doing (`<op>`).

## Safety (nothing new for the owner)

- Only the paired phone, pinned TLS, as before; the PC listens on the network only while Settings → Your phone is
  on. The trust rules stay: cards honoured only on answers to lines typed on that device, PC-only cards and the
  narrowed routes (`PHONE_NARROW`), hub requests that can never grant full permission.
- An id is checked only after the phone is known to be paired: an unpaired phone is refused before anything.
- No router is opened and no outside relay is added.
- **Windows' firewall**: the first time the PC listens on the network Windows asks "Allow access?". The card says
  so before the owner turns it on: "Windows will ask whether Darkness Harness may use your network – press Allow."

## What the owner sees

- Phone, at the top of the Table: **Connected to your PC** or **Through GitHub (your PC is off)**, with a tooltip.
- PC, Settings → Your phone: **Main hub** · "Your phone talks straight to this PC." and one line about the copy
  ("GitHub has a copy of everything." / "2 changes going to GitHub in a moment." / "GitHub can't be reached just
  now: … kept on this PC and sent when it can be.").

## Away from home

Straight to the PC away from home needs a route the owner already has (Tailscale: the PC's 100.x address is in
the pairing). Without one the phone goes through GitHub, as before. What a route without Tailscale would need is
in plans/gaps.md.
