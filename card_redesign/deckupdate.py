"""Find, download and describe deck updates from the anki-language-decks releases on GitHub.

No Qt here: the dialog runs these functions in the background and shows the result.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import urllib.request
from dataclasses import dataclass, field

try:  # inside Anki this module lives in the package `card_redesign`
    from . import runner, updater
except ImportError:  # tests import it directly
    import runner
    import updater

DEFAULT_FOLDER = os.path.expanduser("~/Downloads/ANKI/Claude/Updates")
RELEASES_API = "https://api.github.com/repos/0Duc0/anki-language-decks/releases/latest"
# pack language → Card Redesign language key and label
LANGS = {"vi": ("vn", "Vietnamese"), "ja": ("jp", "Japanese"), "zh": ("cn", "Chinese")}
_ASSET = re.compile(r"^(vietnamese|japanese|chinese)-update-.*\.json(\.gz)?$")
_LOCAL = re.compile(r"^(vietnamese|japanese|chinese)-.*\.json(\.gz)?$")
_ASSET_LANG = {"vietnamese": "vi", "japanese": "ja", "chinese": "zh"}
TIMEOUT = 30


class UpdateError(RuntimeError):
    pass


@dataclass
class Available:
    language: str            # vi / ja / zh
    name: str                # file name
    url: str
    size: int
    release: str             # tag
    path: str = ""           # local file once downloaded
    pack: dict | None = None
    plan: updater.Plan | None = None
    deck_id: int = 0
    deck_name: str = ""
    layout_needed: bool = False
    problem: str = ""
    notes: list = field(default_factory=list)
    applied: bool = False

    @property
    def label(self) -> str:
        return LANGS[self.language][1]

    @property
    def has_work(self) -> bool:
        return self.plan is not None and bool(self.plan.to_change or self.plan.new_notes or self.layout_needed)


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "anki-card-redesign", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.read()
    except Exception as error:   # no network, GitHub down, rate limit …
        raise UpdateError(f"Could not reach GitHub ({error}). Check the internet connection and try again.") from error


def latest(api: str = RELEASES_API) -> list[Available]:
    """The update files of the newest release."""
    data = json.loads(_get(api).decode("utf-8"))
    out = []
    for asset in data.get("assets", []):
        m = _ASSET.match(str(asset.get("name", "")))
        if m:
            out.append(Available(_ASSET_LANG[m.group(1)], asset["name"], asset["browser_download_url"],
                                 int(asset.get("size", 0)), str(data.get("tag_name", ""))))
    if not out:
        raise UpdateError("The newest release has no deck updates.")
    return out


def download(item: Available, folder: str) -> str:
    """Save the update file in folder (kept, so it is downloaded only once)."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, item.name)
    if not (os.path.exists(path) and (not item.size or os.path.getsize(path) == item.size)):
        data = _get(item.url)
        tmp = path + ".part"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    item.path = path
    return path


def layout_needed(col, lang_key: str) -> bool:
    """True when this language's card layout is not the current one yet."""
    try:
        model = runner.find_model(col, lang_key)
        new = runner._prepare_templates(col, lang_key, model)
    except Exception:
        return False
    return ([(t["qfmt"], t["afmt"]) for t in new["tmpls"]] != [(t["qfmt"], t["afmt"]) for t in model["tmpls"]]
            or new["css"] != model["css"])


def inspect(col, item: Available) -> Available:
    """Load the downloaded file and compare it with the collection (changes nothing)."""
    try:
        item.pack = updater.load_pack(item.path)
        item.plan = updater.plan(col, item.pack)
    except updater.PackError as error:
        item.problem = str(error)
        return item
    item.deck_id = updater.default_deck(col, item.pack, item.plan.model_id)
    item.deck_name = col.decks.name(item.deck_id)
    item.layout_needed = layout_needed(col, LANGS[item.language][0])
    return item


def check(col, folder: str, api: str = RELEASES_API) -> list[Available]:
    """Newest updates for the languages this collection has."""
    found = []
    for item in latest(api):
        try:
            runner.find_model(col, LANGS[item.language][0])
        except Exception:
            continue                  # no deck of this language: don't download it
        download(item, folder)
        inspect(col, item)
        if item.problem.startswith("None of your note types"):
            continue                  # language not in this collection
        found.append(item)
    return found


def local(col, folder: str) -> list[Available]:
    """Update files lying in one local folder (not its subfolders), parts in name order. Changes nothing."""
    if not os.path.isdir(folder):
        return []
    found = []
    for name in sorted(os.listdir(folder)):
        m = _LOCAL.match(name)
        path = os.path.join(folder, name)
        if not m or not os.path.isfile(path):
            continue
        language = _ASSET_LANG[m.group(1)]
        try:
            runner.find_model(col, LANGS[language][0])
        except Exception:
            continue                  # no deck of this language in this collection
        item = Available(language, name, "", os.path.getsize(path), "local", path=path)
        inspect(col, item)
        if item.problem.startswith("None of your note types"):
            continue
        found.append(item)
    return sorted(found, key=lambda i: (i.language, i.name))


def archive(paths: list[str], folder: str) -> list[str]:
    """Move files into folder/Archive (never overwrite: a clash gets -2, -3 …). Returns the new paths."""
    target = os.path.join(folder, "Archive")
    os.makedirs(target, exist_ok=True)
    moved = []
    for path in paths:
        base, ext = os.path.basename(path), ""
        for suffix in (".json.gz", ".ankiaddon"):
            if base.endswith(suffix):
                base, ext = base[:-len(suffix)], suffix
                break
        else:
            base, ext = os.path.splitext(base)
        dest, n = os.path.join(target, base + ext), 1
        while os.path.exists(dest):
            n += 1
            dest = os.path.join(target, f"{base}-{n}{ext}")
        shutil.move(path, dest)
        moved.append(dest)
    return moved


def addon_files(folder: str) -> list[str]:
    if not os.path.isdir(folder):
        return []
    return sorted(os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".ankiaddon"))


def describe(item: Available) -> str:
    if item.problem:
        return item.problem
    p = item.plan
    parts = []
    if item.layout_needed:
        parts.append("new card layout")
    if p.to_change:
        parts.append(f"{len(p.to_change):,} notes improved")
    if p.new_notes:
        parts.append(f"{len(p.new_notes):,} new words → {item.deck_name.split('::')[-1]}")
    return " · ".join(parts) if parts else "up to date"


def run(col, item: Available, undo_dir: str, progress=None, mode: str | None = None) -> dict:
    """Layout (if needed) and content of one language. The caller makes Anki's backup first."""
    out = {"language": item.label}
    lang_key = LANGS[item.language][0]
    fresh = updater.plan(col, item.pack, mode=mode)
    if fresh.to_change or fresh.new_notes:
        result = updater.apply(col, item.pack, fresh, item.deck_id, undo_dir, progress=progress)
        out.update(changed_notes=result.changed_notes, added_notes=result.added_notes, undo_file=result.undo_file)
    if layout_needed(col, lang_key):   # asked again: an earlier part of this language may have installed it
        model = runner.find_model(col, lang_key)
        if any('<main class="cr ' in t["qfmt"] for t in model["tmpls"]):
            # notes are already in the new format: only the card templates change
            out["layout"] = {"templates_updated": bool(runner.ensure_layout(col, undo_dir))}
        else:
            rep = runner.apply(col, lang_key, undo_dir, progress=progress)
            out["layout"] = {"notes_cleaned": rep.notes_changed, "templates_updated": rep.templates_updated}
    return out


def apply_chosen(col, items: list[Available], mode: str | None, undo_dir: str, progress_for=None) -> list[dict]:
    """Run the chosen items in order (the caller made ONE backup). Items with a problem are skipped.
    Each finished item gets applied=True. If one raises, the error carries .applied_items (those done so far)."""
    results = []
    for item in items:
        if item.problem:
            continue
        try:
            results.append(run(col, item, undo_dir, progress=progress_for(item) if progress_for else None, mode=mode))
        except Exception as error:
            error.applied_items = [i for i in items if i.applied]
            raise
        item.applied = True
    return results
