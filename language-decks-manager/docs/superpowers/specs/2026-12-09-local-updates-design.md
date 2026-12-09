# Block D: one-folder, one-button updates (design)

Date: 2026-12-09. Status: approved in chat by the user ("yes do it, keep it at one folder, other files always moved to archive"). Size: small project.

## Intent
Installing a release should take one button. Today: Tools > Card redesign > Advanced > choose files, once per language, one backup per Apply (3 languages = 3 backups). The user calls this annoying and redundant. Also: the add-on window sometimes shows rows squashed or cut off (macOS, Advanced open).

## Goals
- One fixed local folder, `~/Downloads/ANKI/Claude/Updates/`. It holds only the current release: deck update files (`<language>-<date>-partNN.json.gz`) and optionally the add-on (`*.ankiaddon`).
- The existing "Deck updates" panel lists what is in that folder (all languages, all parts), ticked by default, and installs with **one button and one Anki backup**.
- Applied files move to `Updates/Archive/`. Nothing in `Updates/` except the current, not-yet-applied release. The pipeline script that publishes a release first moves everything already in `Updates/` to `Archive/`.
- Safe mode as now; undo as now (one undo file per part).
- Mode choice (open rule §1): "Keep fields I edited" (default, safe) / "Reset" / "Reset, keep my notes". Uses the `mode` argument `updater.plan` already has.
- Dialog layout: content in a scroll area, height capped to the screen, no squashed rows with Advanced open.

## Non-goals / anti-goals
- No GitHub, no upload, no network. Deck content stays private.
- Never touch cards, review history, due dates, audio; never add or rename fields or card types.
- Do not delete files: archiving only.
- Card (template/CSS) layout problems are out of scope here until the user names a case.

## Approaches considered
1. **Local folder source for the existing panel (chosen).** Reuses `AutoUpdatePanel`, `deckupdate.inspect/run`, one backup per run. Smallest change.
2. GitHub release as the source: needs the deck content to be public. Rejected for now.
3. Separate new dialog: duplicates the panel. Rejected.

## Design
- `deckupdate.py`: new `local(col, folder)` returns `Available` items from the folder (regex on `<language>-...json(.gz)`, language to vi/ja/zh), sorted by language then part. `check()` keeps the GitHub path as a fallback only if the folder is missing or empty (the panel says which source it used).
- Several parts of one language: apply in order; recompute `layout_needed` per part so the layout is installed once.
- `ui.py` `AutoUpdatePanel`: "Check for updates" reads the folder, shows one row per language (parts counted inside the row), "Change folder…" saved in the add-on config. One `create_backup_now()` per button press (already so; the multi-part loop stays inside it). After success, move that run's files to `Archive/`.
- Add-on update: if `Updates/` holds a newer `*.ankiaddon`, show a separate line "New add-on version X: install, then restart Anki" using Anki's add-on installer; if that cannot be done reliably, show the file path instead (builder's call).
- Mode dropdown in the panel (default safe).
- Dialog: `QScrollArea` around the panels, `setMaximumHeight` from the screen's available geometry, no `adjustSize()` shrink bug.
- Pipeline side (`Pipeline/pipe/publish_updates.py <release-folder>`): archive current contents of `Updates/`, copy the release's update files and add-on in, print a one-line summary. `HANDOFF.md` release cycle step 6 changes to this.

## Constraints
Anki add-on Qt API (PyQt6, macOS); `docs/design.md` forbids a layout script on cards; tests must still pass (137 pass, 2 skipped); new tests for `local()`, archiving and multi-part order. Work on a new branch from `release-2.9.0`; do not push.

## Left to the builder
Exact row wording, config key name, version number (suggest 2.10.0), how to handle a file that fails to load (leave in place, show the problem).
