# One-folder, one-button updates: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The add-on's "Deck updates" panel installs every deck update file in one local folder with one button and one backup, archives what it applied, and the window no longer squashes or cuts off rows.

**Architecture:** `deckupdate.py` (no Qt) gets a local-folder source next to the GitHub one; `ui.py` `AutoUpdatePanel` uses it; the dialog body goes in a scroll area. A pipeline script publishes a release into the folder and archives the rest.

**Tech Stack:** Python 3, Anki add-on API (PyQt6), pytest (`tests/`, fixtures in `tests/conftest.py`).

**Spec:** `docs/superpowers/specs/2026-12-09-local-updates-design.md`

## Global Constraints
- Folder: `~/Downloads/ANKI/Claude/Updates/`, archive: `Updates/Archive/`. Files are moved, never deleted.
- File names: `<chinese|japanese|vietnamese>-<anything>.json.gz` (existing `_ASSET` regex); parts apply in name order.
- Exactly one `mw.create_backup_now()` per button press. Safe mode default; modes are `updater.MODES`.
- No network needed for the local source. No layout script on cards (`test_no_layout_script`).
- Branch `release-2.10.0` from `release-2.9.0`; `manifest.json` `human_version` 2.10.0; do not push; commit only when the user asks.
- Existing suite (137 pass, 2 skipped) stays green.

## Review Focus
- Empty or missing folder: panel says so, no crash, no GitHub call unless the user presses the GitHub button.
- A corrupt or wrong-language file: shown as a problem row, stays in place, other files still install.
- Archive target name already exists: add a numeric suffix, never overwrite.
- A run fails halfway: files not yet applied stay in `Updates/`, applied ones are archived.
- Two parts of one language: layout installed once, second part's plan computed after the first applied.

---

### Task 1: Local source and archiving (`deckupdate.py`)

**Files:** Modify `tsun_language_decks/deckupdate.py`; Test `tests/test_deckupdate.py`

**Produces:**
- `DEFAULT_FOLDER: str` (`~/Downloads/ANKI/Claude/Updates`, expanded)
- `local(col, folder: str) -> list[Available]`: matching files in `folder` (not subfolders); sets `path`, `name`, `size`, `release="local"`; calls `inspect`; skips languages with no deck in the collection (as `check` does); keeps problem items; sorted by (language, name).
- `archive(paths: list[str], folder: str) -> list[str]`: moves files into `folder/Archive/` (created); on a name clash appends `-2`, `-3`…; returns the new paths.
- `addon_files(folder: str) -> list[str]`: `*.ankiaddon` in `folder`, sorted.

- [ ] **Step 1: Failing tests** in `tests/test_deckupdate.py` using the `_pack` helper and `col` fixture: `test_local_lists_parts_in_order` (files `vietnamese-x-part02`, `-part01` → returned part01, part02; `release == "local"`), `test_local_empty_or_missing_folder_returns_empty`, `test_local_keeps_broken_file_as_problem` (garbage `.json.gz` → item with non-empty `problem`), `test_archive_moves_and_never_overwrites` (same name archived twice → `Archive/f.json.gz` and `Archive/f-2.json.gz`, originals gone), `test_addon_files`.
- [ ] **Step 2:** Run `cd tests && ../../.venv/bin/python -m pytest test_deckupdate.py -q` (or the runner in `README.md`). Expected: the 5 new tests FAIL.
- [ ] **Step 3:** Implement the functions above; reuse `_ASSET`, `_ASSET_LANG`, `inspect`; `shutil.move`.
- [ ] **Step 4:** Rerun; all of `test_deckupdate.py` PASS.

### Task 2: Multi-part run and mode (`deckupdate.run`)

**Files:** Modify `tsun_language_decks/deckupdate.py`; Test `tests/test_deckupdate.py`

**Produces:** `run(col, item, undo_dir, progress=None, mode: str | None = None) -> dict` (same result keys as now).

- [ ] **Step 1: Failing tests:** `test_run_passes_mode` (a user-edited field: `mode="reset"` overwrites it, default keeps it); `test_two_parts_install_layout_once` (monkeypatch `runner.apply` / `runner.ensure_layout` to count calls; run part01 then part02 of one language → one call).
- [ ] **Step 2:** Run; expect FAIL.
- [ ] **Step 3:** In `run`, pass `mode` to `updater.plan`, and re-evaluate `layout_needed(col, lang_key)` when used instead of trusting `item.layout_needed`.
- [ ] **Step 4:** Run `test_deckupdate.py`, `test_updater.py`; expect PASS.

### Task 3: Panel uses the folder (`ui.py`)

**Files:** Modify `tsun_language_decks/ui.py` (`AutoUpdatePanel`), `tsun_language_decks/config.json`, `tsun_language_decks/config.md`; Test `tests/test_ui_updates.py` (new; logic only, so the glue lives in a non-Qt function)

**Produces:** config key `update_folder` (default `deckupdate.DEFAULT_FOLDER`); `ui._apply_chosen(col, items, mode, undo_dir, progress) -> list[dict]`. On success it returns results, and each applied item gets `item.applied = True`. On an exception it re-raises with `err.applied_items` set to the items already done. Items with `problem` are never run.

- [ ] **Step 1: Failing tests:** `test_apply_chosen_skips_problem_items`; `test_failure_reports_items_already_applied` (second item raises → exception carries the first in `applied_items`).
- [ ] **Step 2:** Run; expect FAIL.
- [ ] **Step 3:** Implement `_apply_chosen`. `AutoUpdatePanel`:
  - `check()` calls `deckupdate.local(col, folder)`. With no files, status says "No update files in <folder>" plus a "Check GitHub instead" button (old path, unchanged).
  - "Change folder…" saves via `mw.addonManager.writeConfig`.
  - A mode combo: "Keep fields I edited (recommended)" / "Reset all fields" / "Reset, keep my notes" (data = `updater.MODES`); the reset modes ask `askUser` with a plain warning first.
  - Rows grouped per language ("Chinese · 4 files · 12,345 notes improved"), problem files listed in red-free plain text, left in place.
  - A line per `addon_files` entry: "Add-on <file>: install, then restart Anki" via `mw.addonManager.install(path)`; if that raises, show the path instead.
  - `update()` keeps one `create_backup_now()`, runs `_apply_chosen`, then archives paths of applied items in a `finally` (so a failure halfway still archives what was applied).
- [ ] **Step 4:** Run `tests/test_ui_updates.py` and the full suite; expect PASS.

### Task 4: Dialog layout (`open_dialog`)

**Files:** Modify `tsun_language_decks/ui.py` (`open_dialog`)

- [ ] **Step 1:** Put the panels, Advanced toggle and Advanced box inside a `QScrollArea` (`setWidgetResizable(True)`, no frame, no horizontal scrollbar). Close stays outside, below. Dialog height = `min(content, 85% of mw.screen().availableGeometry().height())`; on Advanced toggle recompute this instead of `adjustSize()`. Every long label and checkbox row wraps (checkboxes: `QCheckBox` + wrapping `QLabel` pair). `setMinimumWidth(640)` stays.
- [ ] **Step 2: Verify by rendering** (no live-Anki harness): with `QT_QPA_PLATFORM=offscreen`, build the dialog, set a 640×500 screen cap, open Advanced, `d.grab().save(<scratchpad>/dialog.png)`, view the PNG: no clipped or squashed rows, scrollbar present, long update rows wrap.
- [ ] **Step 3:** Full suite; expect PASS.

### Task 5: Pipeline publish script and handoff

**Files:** Create `../pipe/publish_updates.py`, `../pipe/test_publish_updates.py`; Modify `../HANDOFF.md`

**Produces:** `publish_updates.py <release_folder> [--updates DIR] [--dry-run]`. It moves everything in `Updates/` (except `Archive/`) to `Updates/Archive/<YYYY-MM-DD>/`, copies `<release_folder>/update_files/*.json.gz` and any `*.ankiaddon` of the release in, and prints "published N files (M archived)".

- [ ] **Step 1: Failing tests:** `test_publish_archives_old_then_copies_new`, `test_publish_dry_run_changes_nothing`, `test_publish_empty_release_errors` (no update files → non-zero exit, `Updates/` untouched).
- [ ] **Step 2:** `../.venv/bin/python -m pytest pipe/test_publish_updates.py` from `Pipeline/`; expect FAIL.
- [ ] **Step 3:** Implement. **Step 4:** expect PASS.
- [ ] **Step 5:** `HANDOFF.md`: release-cycle step 6 becomes "run `pipe/publish_updates.py <folder>`; user presses Back up and update"; table at the top changes only after the user confirms; §6 Block D marked done; §8 log line.

### Task 6: Version, package, final check

**Files:** Modify `tsun_language_decks/manifest.json` (2.10.0); Output `Claude/Updates/tsun_language_decks-2.10.0.ankiaddon` + `INSTALL.md`

- [ ] **Step 1:** Full suite: 0 failures. **Step 2:** Build the `.ankiaddon` with the repo's packaging command (see `tools/`); open the zip, confirm `manifest.json` says 2.10.0. **Step 3:** Put it in `Updates/` (the folder holds no deck files now, so only the add-on). **Step 4:** Write a 10-line `INSTALL.md` there (install add-on once by double-click, restart Anki; from then on future releases are one button).
