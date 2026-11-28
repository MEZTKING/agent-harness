# Ready-made assets (the asset finder)

Darkness Harness can look for ready-made assets – models, textures, skies, fonts, add-ons, sound and sprite
packs – instead of building them, put the free ones into the project, record every one and check them all
before a release. Planned for 1.6. The code is `src/roundtable/assets/`.

## What the owner sees

- A card for each asset found (at most five per need): a picture, the price ("Free", or "Paid: £15; you'd
  pay on Fab"), one line on what the licence allows, one line on why it fits.
- Free ones an agent can fetch: **Use it** / **Not this one**.
- Ones the owner gets themselves (Kenney, Fab, Freesound…): **Open on …** / **Already have it** /
  **Not this one**. The harness never signs in, never stores a password and never buys anything.
- Before a release: "All 7 borrowed assets are recorded and allowed", or what's wrong and what to tap.

## The sources so far

| Source | How | Licence | Notes |
|---|---|---|---|
| Poly Haven | fetched (open API, no key) | CC0 | HDRIs, textures, models (glTF); md5 checked per file |
| ambientCG | fetched (open API v2, no key) | CC0 | materials, HDRIs, models (zip) |
| Google Fonts | fetched (keyless family list; files from the public google/fonts repository) | OFL, Apache or UFL | the licence file always travels with the font |
| Godot Asset Library | fetched (the API the Godot editor calls) | per add-on (MIT mostly) | GPL and "Custom" are a question for the owner |
| Kenney | the owner taps | CC0 | kenney.nl asks automated readers to stay off its asset pages and downloads (robots.txt, read 28 November 2026), so the harness only searches its own list (`assets/data/kenney_packs.json`) and the owner downloads with one tap; the saved zip is then taken in |
| Fab, Sketchfab, Freesound, Mixamo, itch.io, OpenGameArt, BlenderKit | stubs for now | | 1.6, helper 3. Fab: the app opens the screen in Unreal and the owner presses Add to Project. Freesound: one tap for the owner |

## The rules the code keeps

- A licence the table doesn't know is **ask**, never "fine". NC and ND are **refused**. GPL is a question.
- Store files (Fab, Royalty Free, Mixamo) are never in a public repository, never sent to a model
  (`ledger.may_send_to_model`), never given to a cloud builder (`ledger.store_only_folders`).
- Downloads are https only, capped in size, checked against the source's hash when it gives one, and
  unzipped safely (no paths outside the folder, no links, no zip bombs).
- Small openly licensed files (5 MB or less) are committed; bigger ones and store files stay out of git
  (a marked block in `.gitignore`, or `.git/info/exclude` for the owner's own apps). Git LFS only in a
  private repository and only once the owner said yes for that project.
- Every source keeps the date its terms were read (`terms_checked`) and the link; a source whose terms were
  never read stays off.

## Files in a project

- `assets/third_party/<source>/<id>/` – the files.
- `assets/ASSETS.json` – the record (who made it, where from, licence, files with sizes and sha256,
  in git or not, may it go in a public repository, may it be sent to a model).
- `assets/CREDITS.md` – written from the record, for people: who to credit.
- `assets/third_party/README.md` – what's kept out of git and where to get it again.

## Settings

`assets:` in `harness.yaml` (the app's choices in `custom.yaml` on top):

```yaml
assets:
  sources: {kenney: true, polyhaven: true}   # a source not named is on once its terms were read
  resolution: 1k            # 1k, 2k or 4k (Poly Haven and ambientCG)
  max_mb: 200               # one download
  add_cc0_without_asking: false
  lfs: false
```

## For the code

```python
from roundtable.assets import finder, check, gitrules
from roundtable.assets.model import Need

need = Need("low-poly forest", what="kit", kind="godot-game", engine="godot")
sl = finder.search(need, finder.settings(cfg))      # a ranked Shortlist of at most five
cards = [finder.card(c, need) for c in sl.candidates]
entry = finder.use(root, sl.candidates[0], need)    # fetch + record (NeedsOwner for an "ask" licence)
gitrules.apply(root, gitrules.plan(root, public_repo=True))
report = check.release_check(root, public_repo=True)
```

A new source is one module in `assets/sources/` with a `SOURCES` list and one test file.
