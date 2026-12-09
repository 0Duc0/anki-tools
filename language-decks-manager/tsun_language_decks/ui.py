"""Tools > Tsun Language Decks Manager… dialog: card layout (dry run, apply, restore) and deck updates (content packs)."""

import json
import os
import time

from aqt import mw
from aqt.operations import QueryOp
from aqt.qt import (QAction, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QFormLayout, QGroupBox, QHBoxLayout,
                    QInputDialog, QLabel, QPushButton, QScrollArea, Qt, QTimer, QToolButton, QVBoxLayout, QWidget)
from aqt.utils import askUser, showInfo, showWarning, tooltip

from . import deckupdate, hints, runner, updater

ADDON_DIR = os.path.dirname(__file__)
USER_DIR = os.path.join(ADDON_DIR, "user_files")
DOWNLOADS = os.path.join(USER_DIR, "downloads")
LANG_LABELS = {"cn": "Chinese (CC-CEDICT)", "jp": "Japanese (JMdict)", "vn": "Vietnamese (v8)"}


def _exec(d):
    return (getattr(d, "exec", None) or d.exec_)()


def _write_report(rep: "runner.Report", kind: str) -> str:
    os.makedirs(USER_DIR, exist_ok=True)
    path = os.path.join(USER_DIR, f"{kind}-{rep.lang}-{time.strftime('%Y%m%d-%H%M%S')}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rep.to_dict(), f, ensure_ascii=False, indent=1)
    return path


def _summary(rep: "runner.Report") -> str:
    lines = [f"Note type: {rep.model}",
             f"Notes: {rep.notes_total:,} · would change / changed: {rep.notes_changed:,}",
             "Fields: " + (", ".join(f"{k} {v:,}" for k, v in rep.fields_changed.items()) or "none")]
    if rep.unrecognised_count:
        lines.append("Left unchanged (not recognised): "
                     + ", ".join(f"{k} {v:,}" for k, v in rep.unrecognised_count.items()))
    else:
        lines.append("Every note was recognised.")
    balanced = rep.audio_out == rep.audio_in - rep.audio_dropped
    lines.append(f"Example audio: {rep.audio_in:,} before · {rep.audio_out:,} after · "
                 f"{rep.audio_dropped:,} duplicate copies merged · {'OK' if balanced else 'CHECK!'}")
    if rep.template_error:
        lines.append(f"NEW LAYOUT CAN'T BE INSTALLED: {rep.template_error}")
    elif rep.card_check:
        lines.append(f"Card check: {rep.card_check}")
        if rep.missing_cards:
            lines.append(f"STOP: {rep.missing_cards:,} notes are missing a card Anki would re-create; "
                         "Back up and apply will refuse to run.")
    if rep.merged_groups:
        lines.append(f"Merged: {rep.merged_groups:,} written forms had several notes -> one note each; "
                     f"{rep.merged_notes:,} notes ({rep.merged_cards:,} cards) become 'Same spelling, other words' "
                     "of the main note (personal notes are kept)")
        if rep.merge_samples:
            lines.append("  e.g. " + " | ".join(rep.merge_samples[:5]))
    if rep.removed_cards:
        lines.append(f"Removed cards: {rep.removed_cards:,} 'Taiwan form → meaning' cards")
    if rep.new_cards:
        lines.append(f"New cards: {rep.new_cards:,} 'Taiwan form → meaning' cards for words whose Taiwan and "
                     "mainland forms differ (same deck as the word's other cards)")
    return "\n".join(lines)


def _progress(label):
    def cb(done, total):
        mw.taskman.run_on_main(lambda: mw.progress.update(label=f"{label}… {done:,}/{total:,}", value=done, max=total))
    return cb


def dry_run(lang: str) -> None:
    def done(rep):
        path = _write_report(rep, "dry-run")
        samples = "\n\n".join(f"• {s['field']} (note {s['nid']})\n  before: {s['before'][:160]}…\n  after:  {s['after'][:160]}…"
                              for s in rep.samples[:5])
        showInfo(f"Dry run – nothing was changed.\n\n{_summary(rep)}\n\nFirst examples:\n\n{samples}\n\n"
                 f"Full report:\n{path}")
    QueryOp(parent=mw, op=lambda col: runner.dry_run(col, lang, progress=_progress("Checking notes")),
            success=done).with_progress("Checking notes…").run_in_background()


def apply(lang: str) -> None:
    if not askUser(f"Apply the new layout to {LANG_LABELS[lang]}?\n\n"
                   "Anki makes a full backup first. Note contents and the card layout change; "
                   "review history, due dates, Notizen and mnemonics stay as they are.\n\n"
                   "Please don't close Anki while it runs."):
        return
    def done(rep):
        path = _write_report(rep, "applied")
        mw.reset()
        showInfo(f"Done.\n\n{_summary(rep)}\n\nCard layout updated: {'yes' if rep.templates_updated else 'no (already new)'}\n"
                 f"Fonts added to the media folder: {', '.join(rep.fonts_installed) or 'none (already there)'}\n"
                 f"Old layout saved to: {rep.template_backup or '–'}\n\nReport: {path}\n\nSync afterwards as usual.")
    def op(col):
        mw.create_backup_now()  # raises on failure, so nothing below runs without a backup
        return runner.apply(col, lang, USER_DIR, progress=_progress("Updating notes"))

    def failed(err):
        mw.reset()
        showWarning(f"The run stopped:\n\n{err}\n\nChecks happen before anything is written, so usually nothing changed. "
                    "If notes were already changed, restore the backup Anki made at the start "
                    "(File > Switch Profile > Open Backup…).")

    QueryOp(parent=mw, op=op, success=done).failure(failed).with_progress(
        "Backing up, then updating notes…").run_in_background()


def restore(parent) -> None:
    path, _ = QFileDialog.getOpenFileName(parent, "Choose a saved layout", USER_DIR, "Layout backup (*-templates-*.json)")
    if not path:
        return
    if not askUser("Put back the card layout from this file?\n\nNote contents stay as they are now "
                   "(use Anki's backup to restore those)."):
        return
    try:
        runner.restore_templates(mw.col, path)
    except Exception as e:
        showWarning(f"Could not restore the layout:\n{e}")
        return
    mw.reset()
    showInfo("The previous card layout is back.")


class _DeckChoice(QWidget):
    """Shows where new words go (chosen automatically); "Change…" picks another deck."""

    def __init__(self, parent) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel("–")
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        change = QPushButton("Change…")
        change.setAutoDefault(False)
        change.clicked.connect(self.change)
        row.addWidget(self.label, 1)
        row.addWidget(change)
        self.did = 0

    def set_deck(self, did: int) -> None:
        self.did = int(did)
        self.label.setText(self.name().replace("::", " › "))

    def name(self) -> str:
        return mw.col.decks.name(self.did) if self.did else ""

    def currentData(self) -> int:     # same call as the old combo box
        return self.did

    def change(self) -> None:
        names = sorted((d.name for d in mw.col.decks.all_names_and_ids(include_filtered=False)), key=str.lower)
        current = names.index(self.name()) if self.name() in names else 0
        name, ok = QInputDialog.getItem(self, "New words go to", "Deck:", names, current, False)
        if ok and name:
            self.set_deck(mw.col.decks.id_for_name(name))


MODE_LABELS = (("safe", "Keep fields I edited (recommended)"),
               ("reset", "Reset all fields (also my edits and notes)"),
               ("reset_keep_notes", "Reset my edits, keep my notes"))


def update_folder() -> str:
    cfg = mw.addonManager.getConfig(__name__) or {}
    return os.path.expanduser(cfg.get("update_folder") or deckupdate.DEFAULT_FOLDER)


class _WrapCheck(QWidget):
    """A check box whose text wraps instead of running off the window."""

    def __init__(self, text: str, checked: bool, enabled: bool, tip: str = "") -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.box = QCheckBox()
        self.box.setChecked(checked)
        self.box.setEnabled(enabled)
        self.label = QLabel(text)
        self.label.setWordWrap(True)
        self.label.setEnabled(enabled)
        if tip:
            self.setToolTip(tip)
        self.label.mousePressEvent = lambda e: self.box.toggle() if self.box.isEnabled() else None
        row.addWidget(self.box, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.label, 1)

    def isChecked(self) -> bool:
        return self.box.isChecked()


class AutoUpdatePanel(QGroupBox):
    """Deck updates from GitHub (default) or from a local folder: every language and part, one button, one backup."""

    def __init__(self, parent) -> None:
        super().__init__("Deck updates")
        self.parent_dialog = parent
        self.items: list = []
        self.groups: list = []          # (items of one language, check box)
        self.source = "github"
        lay = QVBoxLayout(self)
        intro = QLabel("Better meanings, more example sentences and new words for your Vietnamese, Japanese and "
                       "Chinese decks. Your review history and due dates are never touched.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.folder_label = QLabel()
        self.folder_label.setWordWrap(True)
        self.folder_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.folder_label.setVisible(False)       # only shown when a local folder is used
        lay.addWidget(self.folder_label)
        self.rows = QVBoxLayout()
        lay.addLayout(self.rows)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        modes = QHBoxLayout()
        modes.addWidget(QLabel("Fields I edited:"))
        self.mode = QComboBox()
        for key, label in MODE_LABELS:
            self.mode.addItem(label, key)
        modes.addWidget(self.mode, 1)
        lay.addLayout(modes)
        buttons = QHBoxLayout()
        self.check_btn = QPushButton("Check for updates")
        self.update_btn = QPushButton("Back up and update")
        self.update_btn.setEnabled(False)
        self.folder_btn = QPushButton("Use a local folder…")
        self.github_btn = QPushButton("Back to GitHub")
        self.github_btn.setVisible(False)
        self.check_btn.clicked.connect(lambda: self.check(github=True))
        self.update_btn.clicked.connect(self.update)
        self.folder_btn.clicked.connect(self.change_folder)
        self.github_btn.clicked.connect(lambda: self.check(github=True))
        for b in (self.check_btn, self.update_btn, self.folder_btn, self.github_btn):
            b.setAutoDefault(False)
            buttons.addWidget(b)
        buttons.addStretch(1)
        lay.addLayout(buttons)
        self.at_start = QCheckBox("Check for updates when Anki starts")
        self.at_start.setChecked(bool((mw.addonManager.getConfig(__name__) or {}).get("check_at_start", True)))
        self.at_start.toggled.connect(self._save_at_start)
        lay.addWidget(self.at_start)
        self._show_folder()

    def _save_at_start(self, on: bool) -> None:
        cfg = mw.addonManager.getConfig(__name__) or {}
        cfg["check_at_start"] = bool(on)
        mw.addonManager.writeConfig(__name__, cfg)

    def _show_folder(self) -> None:
        self.folder_label.setText(f"Update folder: <b>{update_folder()}</b>")

    def change_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Folder with the update files", update_folder())
        if not path:
            return
        cfg = mw.addonManager.getConfig(__name__) or {}
        cfg["update_folder"] = path
        mw.addonManager.writeConfig(__name__, cfg)
        self._show_folder()
        self.check(github=False)

    def _clear_rows(self) -> None:
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.groups = []

    def _add_addon_rows(self) -> None:
        for path in deckupdate.addon_files(update_folder()):
            row = QHBoxLayout()
            label = QLabel(f"New add-on version: <b>{os.path.basename(path)}</b> (install, then restart Anki)")
            label.setWordWrap(True)
            btn = QPushButton("Install add-on")
            btn.setAutoDefault(False)
            btn.clicked.connect(lambda _=False, p=path, b=btn: self.install_addon(p, b))
            row.addWidget(label, 1)
            row.addWidget(btn)
            holder = QWidget()
            holder.setLayout(row)
            row.setContentsMargins(0, 0, 0, 0)
            self.rows.addWidget(holder)

    def _add_github_addon_row(self, addon: dict) -> None:
        row = QHBoxLayout()
        label = QLabel(f"New add-on version <b>{addon['version']}</b> is available "
                       f"(you have {deckupdate.installed_version()}).")
        label.setWordWrap(True)
        btn = QPushButton("Install add-on")
        btn.setAutoDefault(False)
        btn.clicked.connect(lambda _=False, a=addon, b=btn: self.install_github_addon(a, b))
        row.addWidget(label, 1)
        row.addWidget(btn)
        holder = QWidget()
        holder.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        self.rows.addWidget(holder)

    def install_github_addon(self, addon: dict, button) -> None:
        download_and_install(addon, self, button)

    def install_addon(self, path: str, button, archive: bool = True) -> None:
        try:
            result = mw.addonManager.install(path)
            ok = hasattr(result, "name") or type(result).__name__ == "InstallOk"
        except Exception as e:
            showWarning(f"Could not install the add-on here ({e}).\n\nDouble-click the file instead:\n{path}", parent=self)
            return
        if not ok:
            showWarning(f"Could not install the add-on ({getattr(result, 'errmsg', result)}).\n\n"
                        f"Double-click the file instead:\n{path}", parent=self)
            return
        if archive:
            deckupdate.archive([path], update_folder())
        button.setEnabled(False)
        showInfo("Add-on installed. Restart Anki to use the new version.", parent=self)

    def check(self, github: bool = False) -> None:
        github = github is True
        self.check_btn.setEnabled(False)
        self.github_btn.setVisible(not github)
        self.folder_label.setVisible(not github)
        self.source = "github" if github else "local"
        folder = update_folder()
        self.status.setText("Checking GitHub…" if github else "Checking the update folder…")

        def op(col):
            if not github:
                return deckupdate.local(col, folder), None
            data = deckupdate.release_data()
            addon = deckupdate.addon_update(data, deckupdate.installed_version())
            try:
                return deckupdate.check(col, DOWNLOADS, data=data), addon
            except deckupdate.UpdateError as error:
                if "no deck updates" in str(error):
                    return [], addon
                raise

        def done(result):
            items, addon = result
            self.check_btn.setEnabled(True)
            self.items = items
            self._clear_rows()
            if not github:
                self._add_addon_rows()
            elif addon:
                self._add_github_addon_row(addon)
            if not items:
                self.status.setText(("No deck updates in the newest release." if github else
                                     "No update files in the folder."))
                return
            by_lang: dict = {}
            for item in items:
                by_lang.setdefault(item.language, []).append(item)
            for lang_items in by_lang.values():
                work = [i for i in lang_items if i.has_work]
                problems = [i for i in lang_items if i.problem]
                notes = sum(len(i.plan.to_change) for i in work)
                new = sum(len(i.plan.new_notes) for i in work)
                bits = []
                if any(i.layout_needed for i in work):
                    bits.append("new card layout")
                if notes:
                    bits.append(f"{notes:,} notes improved")
                if new:
                    bits.append(f"{new:,} new words")
                text = f"<b>{lang_items[0].label}</b> · {len(lang_items)} file{'s' if len(lang_items) != 1 else ''} · " \
                       + (" · ".join(bits) if bits else "up to date")
                if problems:
                    text += "<br>Cannot read: " + "; ".join(f"{i.name} ({i.problem})" for i in problems)
                box = _WrapCheck(text, bool(work), bool(work),
                                 "\n".join(f"{i.name}: {deckupdate.describe(i)}" for i in lang_items))
                self.rows.addWidget(box)
                self.groups.append((work, box))
            any_work = any(work for work, _ in self.groups)
            if github and items and not any_work:      # everything in the newest release is already in: stop asking at start-up
                cfg = mw.addonManager.getConfig(__name__) or {}
                cfg["applied_release"] = items[0].release
                mw.addonManager.writeConfig(__name__, cfg)
            self.update_btn.setEnabled(any_work)
            QTimer.singleShot(0, getattr(self.parent_dialog, "fit", lambda: None))
            self.status.setText("Everything is up to date." if not any_work else
                                "Press <b>Back up and update</b>. Anki makes one full backup first.")

        def failed(err):
            self.check_btn.setEnabled(True)
            self.status.setText(str(err))

        QueryOp(parent=self, op=op, success=done).failure(failed) \
            .with_progress("Checking for deck updates…").run_in_background()

    def update(self) -> None:
        chosen = [i for work, box in self.groups if box.isChecked() for i in work]
        if not chosen:
            return
        mode = self.mode.currentData()
        names = ", ".join(dict.fromkeys(i.label for i in chosen))
        warn = "" if mode == "safe" else ("\n\nRESET: fields you edited are replaced"
                                           + (" and so are your personal notes" if mode == "reset" else "")
                                           + ". The old values go into the undo file.")
        if not askUser(f"Update {names} ({len(chosen)} file{'s' if len(chosen) != 1 else ''})?\n\n"
                       f"Anki makes one full backup first. You can undo each update later "
                       f"(Advanced › Undo an update…).{warn}", parent=self):
            return
        folder, source = update_folder(), self.source
        already = [i.path for i in self.items if not i.problem and not i.has_work]   # nothing left to do: tidy away

        def op(col):
            mw.create_backup_now()       # raises on failure: nothing is written without a backup
            try:
                return deckupdate.apply_chosen(col, chosen, mode, USER_DIR,
                                               lambda item: _progress(f"Updating {item.label}"))
            finally:                     # whatever was applied leaves the folder, even if a later file failed
                if source == "local":
                    deckupdate.archive([i.path for i in chosen if i.applied] + already, folder)

        def done(results):
            mw.reset()
            self.update_btn.setEnabled(False)
            lines: dict = {}
            for r in results:
                d = lines.setdefault(r["language"], [0, 0, False])
                d[0] += r.get("changed_notes", 0)
                d[1] += r.get("added_notes", 0)
                d[2] = d[2] or bool(r.get("layout", {}).get("templates_updated"))
            text = [f"{lang}: {c:,} notes improved, {a:,} new words" + (", new card layout" if lay else "")
                    for lang, (c, a, lay) in lines.items()]
            note = "\n\nThe files were moved to the Archive folder." if source == "local" else ""
            if source == "github" and chosen and all(i.applied for i in chosen):
                cfg = mw.addonManager.getConfig(__name__) or {}
                cfg["applied_release"] = chosen[0].release
                mw.addonManager.writeConfig(__name__, cfg)
            showInfo("Done.\n\n" + "\n".join(text) + note + "\n\nSync afterwards as usual.", parent=self)
            self.check(github=source == "github")

        def failed(err):
            mw.reset()
            showWarning(f"The update stopped:\n\n{err}\n\nFiles already applied were moved to the Archive folder; "
                        "the rest stay in the update folder. Advanced › Undo an update… puts back what was written; "
                        "Anki's backup from the start is also there.", parent=self)
            self.check(github=source == "github")

        QueryOp(parent=mw, op=op, success=done).failure(failed).with_progress(
            "Backing up, then updating…").run_in_background()


class UpdatePanel(QGroupBox):
    """Deck update: pick a content pack, check it, back up and apply, or undo an earlier update."""

    def __init__(self, parent) -> None:
        super().__init__("Update from a file")
        self.parent_dialog = parent
        self.pack = None
        self.plan = None
        lay = QVBoxLayout(self)
        intro = QLabel("Apply an update file (<i>*.json.gz</i>) you downloaded yourself.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        form = QFormLayout()
        row = QHBoxLayout()
        self.file_label = QLabel("No file chosen")
        self.file_label.setWordWrap(True)
        pick = QPushButton("Choose file(s)…")
        pick.clicked.connect(self.choose)
        row.addWidget(self.file_label, 1)
        row.addWidget(pick)
        form.addRow("Update:", row)
        self.deck = _DeckChoice(self)
        form.addRow("New words go to:", self.deck)
        lay.addLayout(form)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        buttons = QHBoxLayout()
        self.check_btn = QPushButton("Check")
        self.apply_btn = QPushButton("Back up and apply")
        undo_btn = QPushButton("Undo an update…")
        self.check_btn.setEnabled(False)
        self.apply_btn.setEnabled(False)
        self.check_btn.clicked.connect(self.check)
        self.apply_btn.clicked.connect(self.apply)
        undo_btn.clicked.connect(self.undo)
        for b in (self.check_btn, self.apply_btn, undo_btn):
            buttons.addWidget(b)
        lay.addLayout(buttons)

    def choose(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Choose deck update file(s)", os.path.expanduser("~"),
                                                "Deck update (*.json.gz *.json)")
        if not paths:
            return
        titles, notes, new = [], 0, 0
        try:
            for path in sorted(paths):          # one at a time: big updates come in several parts
                pack = updater.load_pack(path)
                st = pack.get("stats", {})
                titles.append(pack.get("title", os.path.basename(path)))
                notes += len(pack.get("updates", []))
                new += len(pack.get("new_notes", []))
                self.pack = pack if len(paths) == 1 else None
                del pack
        except updater.PackError as e:
            showWarning(str(e), parent=self)
            return
        self.paths = sorted(paths)
        name = titles[0] if len(titles) == 1 else f"{len(titles)} files: " + ", ".join(dict.fromkeys(t.split(" – ")[0] for t in titles))
        self.file_label.setText(f"<b>{name}</b><br>{notes:,} notes to improve · {new:,} new words")
        self.plan = None
        self.apply_btn.setEnabled(False)
        self.check_btn.setEnabled(True)
        self.status.setText("Press <b>Check</b>: it compares the update with your notes and changes nothing.")

    def _plan_all(self, col):
        """Plan every chosen file, one at a time (keeps memory low); returns the merged summary."""
        import gc
        total = None
        for path in self.paths:
            pack = updater.load_pack(path)
            p = updater.plan(col, pack)
            if total is None:
                total = p
                total.to_change = dict.fromkeys(p.to_change)     # counts only, not the new texts
                total.deck_id = updater.default_deck(col, pack, p.model_id)
            else:
                total.notes_in_pack += p.notes_in_pack
                total.matched += p.matched
                total.matched_by_key += p.matched_by_key
                total.not_found += p.not_found
                total.already_done += p.already_done
                total.to_change.update(dict.fromkeys(p.to_change))
                total.new_notes += [{'guid': e.get('guid')} for e in p.new_notes]
                for d, src in ((total.fields_to_change, p.fields_to_change), (total.kept_your_edit, p.kept_your_edit)):
                    for k, v in src.items():
                        d[k] = d.get(k, 0) + v
            total.hashes = {}
            del pack, p
            gc.collect()
        return total

    def _fill_decks(self, model_id: int) -> None:
        if getattr(self, "plan", None) is not None and getattr(self.plan, "deck_id", None):
            self.deck.set_deck(self.plan.deck_id)

    def check(self) -> None:

        def done(p):
            self.plan = p
            self._fill_decks(p.model_id)
            fields = ", ".join(f"{k} {v:,}" for k, v in p.fields_to_change.items()) or "nothing"
            kept = sum(p.kept_your_edit.values())
            lines = [f"Note type: <b>{p.model_name}</b>",
                     f"Notes found: {p.matched:,} of {p.notes_in_pack:,}" + (f" ({p.matched_by_key:,} by word)" if p.matched_by_key else ""),
                     f"Fields to update: {fields}",
                     f"New words to add: {len(p.new_notes):,}" + (f" ({p.new_already_there:,} already there)" if p.new_already_there else "")]
            if kept:
                lines.append(f"Left as you edited them: {kept:,} fields")
            if p.already_done:
                lines.append(f"Already up to date: {p.already_done:,} fields")
            if p.not_found:
                lines.append(f"Not in your collection (deleted or never imported): {p.not_found:,} notes")
            if p.unknown_fields:
                lines.append("Fields your note type does not have: " + ", ".join(p.unknown_fields))
            self.status.setText("<br>".join(lines))
            self.apply_btn.setEnabled(bool(p.to_change or p.new_notes))
            path = _write_json_report(p.summary(), "update-check", p.language)
            self.status.setToolTip(f"Full report: {path}")

        def failed(err):
            showWarning(f"The check stopped:\n\n{err}", parent=self)

        QueryOp(parent=self, op=self._plan_all, success=done).failure(failed) \
            .with_progress("Comparing the update with your notes…").run_in_background()

    def apply(self) -> None:
        if not self.plan or not getattr(self, "paths", None):
            return
        p, paths, deck_id = self.plan, list(self.paths), self.deck.currentData()
        if not askUser(f"Apply \u201c{p.title}\u201d?\n\nAnki makes a full backup first. {len(p.to_change):,} notes are "
                       f"improved and {len(p.new_notes):,} new words go to \u201c{self.deck.name()}\u201d.\n\n"
                       "Review history, due dates and your own notes stay as they are. You can undo the update "
                       "later with \u201cUndo an update…\u201d.", parent=self):
            return

        def op(col):
            import gc
            mw.create_backup_now()       # raises on failure: nothing is written without a backup
            total = None
            for i, path in enumerate(paths, 1):
                pack = updater.load_pack(path)
                fresh = updater.plan(col, pack)
                d = deck_id if len(paths) == 1 else updater.default_deck(col, pack, fresh.model_id)
                r = updater.apply(col, pack, fresh, d, USER_DIR,
                                  progress=_progress(f"Updating notes (part {i} of {len(paths)})"))
                if total is None:
                    total = r
                else:
                    total.changed_notes += r.changed_notes
                    total.changed_fields += r.changed_fields
                    total.added_notes += r.added_notes
                    total.added_cards += r.added_cards
                    total.seconds += r.seconds
                    total.undo_file = r.undo_file
                del pack, fresh
                gc.collect()
            return total

        def done(r):
            mw.reset()
            self.apply_btn.setEnabled(False)
            showInfo(f"Done in {r.seconds:.0f} s.\n\nImproved notes: {r.changed_notes:,} ({r.changed_fields:,} fields)\n"
                     f"New words: {r.added_notes:,} ({r.added_cards:,} cards)\n\nUndo file: {r.undo_file}\n\n"
                     "Sync afterwards as usual.", parent=self)

        def failed(err):
            mw.reset()
            showWarning(f"The update stopped:\n\n{err}\n\nThe undo file in user_files lists everything written so far; "
                        "\u201cUndo an update…\u201d puts it back. Anki's backup from the start is also there.", parent=self)

        QueryOp(parent=mw, op=op, success=done).failure(failed).with_progress(
            "Backing up, then updating notes…").run_in_background()

    def undo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose the update to undo", USER_DIR, "Undo file (update-undo-*.json)")
        if not path or not askUser("Undo this update?\n\nFields you have changed since the update stay as they are. "
                                   "New words you have already studied stay; the others are removed.", parent=self):
            return

        def done(r):
            mw.reset()
            showInfo(f"Undone.\n\nFields restored: {r.restored_fields:,}\nKept (edited since the update): "
                     f"{r.kept_newer_edit:,}\nNew words removed: {r.removed_notes:,}\nKept (already studied): "
                     f"{r.kept_studied_notes:,}", parent=self)

        QueryOp(parent=mw, op=lambda col: updater.restore(col, path), success=done) \
            .failure(lambda e: showWarning(f"Could not undo:\n{e}", parent=self)) \
            .with_progress("Undoing the update…").run_in_background()


def _write_json_report(data: dict, kind: str, lang: str) -> str:
    os.makedirs(USER_DIR, exist_ok=True)
    path = os.path.join(USER_DIR, f"{kind}-{lang}-{time.strftime('%Y%m%d-%H%M%S')}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return path


class HintsPanel(QGroupBox):
    """Always show the hints on the Meaning → word cards (per language; changes only the card template)."""

    def __init__(self, parent) -> None:
        super().__init__("Hints", parent)
        lay = QHBoxLayout(self)
        lay.addWidget(QLabel("Always show hints:"))
        cfg = mw.addonManager.getConfig(__name__) or {}
        chosen = cfg.get("hints_open") or {}
        self.boxes = {}
        for key, label in LANG_LABELS.items():
            try:
                model = runner.find_model(mw.col, key)
            except Exception:
                continue        # this language isn't in the collection
            box = QCheckBox(label.split(" (")[0])
            box.setChecked(bool(chosen.get(key)) or hints.is_open(model))
            box.setToolTip("Hints on the Meaning → word cards are shown open, without the \u201cHints\u201d button.")
            box.toggled.connect(lambda on, k=key: self.toggle(k, on))
            lay.addWidget(box)
            self.boxes[key] = box
        lay.addStretch(1)
        if not self.boxes:
            self.setVisible(False)

    def toggle(self, lang: str, on: bool) -> None:
        cfg = mw.addonManager.getConfig(__name__) or {}
        cfg.setdefault("hints_open", {})[lang] = on
        mw.addonManager.writeConfig(__name__, cfg)
        try:
            done = runner.set_hints_open(mw.col, lang, on)
        except Exception as e:
            showWarning(f"Could not change the card layout:\n{e}")
            return
        if done:
            tooltip("Hints " + ("always shown" if on else "behind the Hints button again") + " from the next card.")
        else:
            tooltip("Saved – used when the new card layout is installed.")


def open_dialog(check: bool = False) -> None:
    if not mw.col:
        return
    d = QDialog(mw)
    d.setWindowTitle("Tsun Language Decks Manager")
    d.setMinimumWidth(640)
    outer = QVBoxLayout(d)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    body = QWidget()
    scroll.setWidget(body)
    outer.addWidget(scroll, 1)
    lay = QVBoxLayout(body)
    panel = AutoUpdatePanel(d)
    lay.addWidget(panel)
    if check:
        QTimer.singleShot(0, lambda: panel.check(github=True))
    lay.addWidget(HintsPanel(d))

    more = QToolButton()
    more.setText("Advanced")
    more.setCheckable(True)
    more.setAutoRaise(True)
    more.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    more.setArrowType(Qt.ArrowType.RightArrow)
    lay.addWidget(more)
    advanced = QWidget()
    adv = QVBoxLayout(advanced)
    adv.setContentsMargins(0, 0, 0, 0)
    adv.addWidget(UpdatePanel(d))
    layout_box = QGroupBox("Card layout")
    box = QVBoxLayout(layout_box)
    combo = QComboBox()
    for key, label in LANG_LABELS.items():
        combo.addItem(label, key)
    box.addWidget(combo)
    text = QLabel("Deck updates install the layout when needed. Here you can run it on its own:<br>"
                  "<b>Dry run</b> checks every note and writes a report · <b>Back up and apply</b> cleans the notes "
                  "and installs the layout · <b>Restore old layout</b> puts back a saved layout.")
    text.setWordWrap(True)
    box.addWidget(text)
    row = QHBoxLayout()
    for label, fn in (("Dry run", lambda: dry_run(combo.currentData())),
                      ("Back up and apply", lambda: (d.accept(), apply(combo.currentData()))),
                      ("Restore old layout", lambda: restore(d))):
        b = QPushButton(label)
        b.setAutoDefault(False)
        b.clicked.connect(fn)
        row.addWidget(b)
    box.addLayout(row)
    adv.addWidget(layout_box)
    advanced.setVisible(False)
    lay.addWidget(advanced)

    def toggle(on: bool) -> None:
        more.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        advanced.setVisible(on)
        fit()

    def fit() -> None:
        """Body keeps its full height (so no box is squashed); the dialog is at most 85% of the screen, the rest scrolls."""
        screen = d.screen() or mw.screen()
        cap = int(screen.availableGeometry().height() * 0.85) if screen else 700
        width = max(d.width(), 640) - 40              # minus margins and scroll bar
        content = lay.totalHeightForWidth(width) if lay.hasHeightForWidth() else lay.sizeHint().height()
        content = max(content, lay.sizeHint().height())
        body.setMinimumHeight(content)
        d.resize(max(d.width(), 640), max(300, min(content + 70, cap)))     # + Close row and margins

    d.fit = fit
    QTimer.singleShot(0, fit)

    more.toggled.connect(toggle)
    lay.addStretch(1)               # extra height goes below the boxes, not into them
    close = QPushButton("Close")
    close.setAutoDefault(False)
    close.clicked.connect(d.reject)
    bottom = QHBoxLayout()
    bottom.addStretch(1)
    bottom.addWidget(close)
    outer.addLayout(bottom)
    fit()
    _exec(d)


def download_and_install(addon: dict, parent, button=None) -> None:
    """Download the add-on file from GitHub, then install it (Anki must be restarted afterwards)."""
    if button is not None:
        button.setEnabled(False)

    def done(path):
        try:
            result = mw.addonManager.install(path)
            ok = hasattr(result, "name") or type(result).__name__ == "InstallOk"
        except Exception as error:
            ok, result = False, error
        if ok:
            showInfo("Add-on installed. Restart Anki to use the new version.", parent=parent)
        else:
            if button is not None:
                button.setEnabled(True)
            showWarning(f"Could not install the add-on ({getattr(result, 'errmsg', result)}).\n\n"
                        f"Double-click the downloaded file instead:\n{path}", parent=parent)

    def failed(error):
        if button is not None:
            button.setEnabled(True)
        showWarning(str(error), parent=parent)

    QueryOp(parent=parent, op=lambda col: deckupdate.download_addon(addon, DOWNLOADS), success=done) \
        .failure(failed).with_progress("Downloading the add-on…").run_in_background()


def _startup_check() -> None:
    """Once a day, quietly: is there a newer add-on or are there deck updates on GitHub? Ask before doing anything."""
    cfg = mw.addonManager.getConfig(__name__) or {}
    today = time.strftime("%Y-%m-%d")
    if not cfg.get("check_at_start", True) or cfg.get("last_check") == today or not mw.col:
        return
    installed = deckupdate.installed_version()
    applied = str(cfg.get("applied_release", ""))

    def task():
        return deckupdate.startup_status(deckupdate.release_data(), installed, applied)

    def done(future):
        try:
            status = future.result()
        except Exception:
            return                                  # offline or GitHub down: stay silent, try again next start
        fresh = mw.addonManager.getConfig(__name__) or {}
        fresh["last_check"] = today
        mw.addonManager.writeConfig(__name__, fresh)
        if status["addon"]:
            a = status["addon"]
            if askUser(f"A new version of Tsun Language Decks Manager is available: {a['version']} "
                       f"(you have {installed}).\n\nInstall it now? Anki must be restarted afterwards.",
                       parent=mw, title="Tsun Language Decks Manager"):
                download_and_install(a, mw)
        elif status["decks"]:
            if askUser("New deck updates are available on GitHub.\n\nOpen the update window and check them?",
                       parent=mw, title="Tsun Language Decks Manager"):
                open_dialog(check=True)

    mw.taskman.run_in_background(task, done)


action = QAction("Tsun Language Decks Manager…", mw)
action.triggered.connect(lambda: open_dialog())
mw.form.menuTools.addAction(action)

from aqt import gui_hooks  # noqa: E402

gui_hooks.profile_did_open.append(lambda: QTimer.singleShot(8000, _startup_check))
