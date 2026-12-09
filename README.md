# anki-tools

My own Anki add-ons in one private repository.

| Folder | What |
|---|---|
| `language-decks-manager/` | Tsun Language Decks Manager (before: Card Redesign): clean card layout for the Chinese, Japanese and Vietnamese decks, plus the safe deck updater (1.0.0) |
| `learning-toolkit/` | Eight study helpers in one add-on (stage shifter, note mover, search, sound, study clock, …) |
| `archive/` | Older standalone versions of add-ons that now live in the toolkit (kept for reference) |

The language decks themselves (content, update files, the build pipeline) are not here: they live in the separate repository `anki-language-decks`. This repository holds only add-on code and add-on releases.

Add-ons written by other people are not kept here; install them from AnkiWeb.

## Releases

One release per add-on, only the newest version is kept. Tags are `<add-on>-v<version>`:
`language-decks-manager-v…`, `toolkit-v…` and one per toolkit part (e.g. `deck-progress-v…`).
Install a `.ankiaddon` with *Tools › Add-ons › Install from file…* and restart Anki.
Backup & Sync is not part of this repository yet (private repository, still in development).
