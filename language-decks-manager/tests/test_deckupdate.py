"""Automatic deck updates: where new words go, finding updates in a release, one-button run."""
import gzip
import json
import os

import pytest

import deckupdate
import updater
from test_updater import col, upd  # noqa: F401  (fixture + helper)


def _pack(tmp_path, name, updates, new_notes=(), deck=""):
    pack = {"format": updater.FORMAT, "version": 1, "language": "vi", "title": "test",
            "notetype_prefixes": ["Kaikki/Underthesea/FVDP (VN"], "key_fields": ["Headword (VN)", "EntryID"],
            "protected_fields": ["PersonalNotes"], "new_note_deck": deck, "updates": updates,
            "new_notes": list(new_notes)}
    path = tmp_path / name
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(pack, f)
    return path


def test_new_words_find_the_users_deck_even_if_renamed(col):
    m = col.models.by_name("Kaikki/Underthesea/FVDP (VN - EN) ")
    study = col.decks.id("Language::Tiếng Việt::a. Frieren")
    ref = col.decks.id("Language::Tiếng Việt::Vietnamese Optimized Dictionary::99 Dictionary Reference")
    col.decks.id("Other::99 Dictionary Reference")
    col.db.execute("update cards set did=?", study)          # the user's notes live in a study deck
    pack = {"new_note_deck": "Language::Vietnamese::Vietnamese Optimized Dictionary::99 Dictionary Reference"}
    assert updater.default_deck(col, pack, m["id"]) == ref    # same ending, not the study deck
    assert updater.default_deck(col, {"new_note_deck": ""}, m["id"]) == study
    exact = col.decks.id("Language::Vietnamese::Vietnamese Optimized Dictionary::99 Dictionary Reference")
    assert updater.default_deck(col, pack, m["id"]) == exact


def test_check_finds_downloads_and_runs(col, tmp_path, monkeypatch):
    pack = _pack(tmp_path, "vietnamese-update-2026-11-20.json.gz",
                 [upd("g-thương", ["thương", "id-thương"], Gloss=("long-handled spear", "to love"))])
    other = _pack(tmp_path, "japanese-update-2026-11-20.json.gz", [])
    release = {"tag_name": "2026-11-20", "assets": [
        {"name": pack.name, "browser_download_url": pack.as_uri(), "size": pack.stat().st_size},
        {"name": other.name, "browser_download_url": other.as_uri(), "size": other.stat().st_size},
        {"name": "notes.txt", "browser_download_url": "file:///nope", "size": 1}]}
    api = tmp_path / "release.json"
    api.write_text(json.dumps(release))
    known = {"vn"}
    monkeypatch.setattr(deckupdate.runner, "find_model",
                        lambda col, lang: {} if lang in known else (_ for _ in ()).throw(ValueError("none")))
    monkeypatch.setattr(deckupdate, "layout_needed", lambda col, lang: False)
    items = deckupdate.check(col, str(tmp_path / "dl"), api=api.as_uri())
    assert [i.language for i in items] == ["vi"]                  # no Japanese deck → not downloaded
    assert not (tmp_path / "dl" / other.name).exists()
    item = items[0]
    assert item.has_work and "1 notes improved" in deckupdate.describe(item)
    out = deckupdate.run(col, item, str(tmp_path / "undo"))
    assert out["changed_notes"] == 1
    again = deckupdate.check(col, str(tmp_path / "dl"), api=api.as_uri())
    assert not again[0].has_work and deckupdate.describe(again[0]) == "up to date"


def test_no_network_is_a_clear_message(tmp_path):
    with pytest.raises(deckupdate.UpdateError, match="Could not reach GitHub"):
        deckupdate.latest((tmp_path / "missing.json").as_uri())


# ---- local folder source -------------------------------------------------------------------------------------
def _vn_only(monkeypatch):
    monkeypatch.setattr(deckupdate.runner, "find_model",
                        lambda col, lang: {} if lang == "vn" else (_ for _ in ()).throw(ValueError("none")))
    monkeypatch.setattr(deckupdate, "layout_needed", lambda col, lang: False)


def test_local_lists_parts_in_order(col, tmp_path, monkeypatch):
    _vn_only(monkeypatch)
    _pack(tmp_path, "vietnamese-x-part02.json.gz", [])
    _pack(tmp_path, "vietnamese-x-part01.json.gz", [])
    items = deckupdate.local(col, str(tmp_path))
    assert [i.name for i in items] == ["vietnamese-x-part01.json.gz", "vietnamese-x-part02.json.gz"]
    assert all(i.release == "local" and i.path.endswith(i.name) for i in items)


def test_local_empty_or_missing_folder_returns_empty(col, tmp_path):
    assert deckupdate.local(col, str(tmp_path / "nope")) == []
    assert deckupdate.local(col, str(tmp_path)) == []


def test_local_keeps_broken_file_as_problem(col, tmp_path, monkeypatch):
    _vn_only(monkeypatch)
    (tmp_path / "vietnamese-bad.json.gz").write_bytes(b"not gzip")
    _pack(tmp_path, "vietnamese-good.json.gz", [])
    items = deckupdate.local(col, str(tmp_path))
    assert {i.name: bool(i.problem) for i in items} == {"vietnamese-bad.json.gz": True, "vietnamese-good.json.gz": False}


def test_archive_moves_and_never_overwrites(tmp_path):
    (tmp_path / "f.json.gz").write_bytes(b"1")
    first = deckupdate.archive([str(tmp_path / "f.json.gz")], str(tmp_path))
    (tmp_path / "f.json.gz").write_bytes(b"2")
    second = deckupdate.archive([str(tmp_path / "f.json.gz")], str(tmp_path))
    assert [os.path.basename(p) for p in first + second] == ["f.json.gz", "f-2.json.gz"]
    assert all(os.path.dirname(p) == str(tmp_path / "Archive") for p in first + second)
    assert not (tmp_path / "f.json.gz").exists()
    assert (tmp_path / "Archive" / "f.json.gz").read_bytes() == b"1"


def test_addon_files(tmp_path):
    (tmp_path / "tsun_language_decks-2.10.0.ankiaddon").write_bytes(b"x")
    (tmp_path / "other.txt").write_bytes(b"x")
    assert [os.path.basename(p) for p in deckupdate.addon_files(str(tmp_path))] == ["tsun_language_decks-2.10.0.ankiaddon"]
    assert deckupdate.addon_files(str(tmp_path / "nope")) == []


def test_run_passes_mode(col, tmp_path, monkeypatch):
    from test_updater import note
    _vn_only(monkeypatch)
    n = note(col, "vốn")
    n["Gloss"] = "my own gloss"
    col.update_notes([n])
    _pack(tmp_path, "vietnamese-a.json.gz", [upd("g-vốn", ["vốn", "id-vốn"], Gloss=("originally", "capital"))])
    item = deckupdate.local(col, str(tmp_path))[0]
    deckupdate.run(col, item, str(tmp_path / "undo"))                       # default = safe
    assert note(col, "vốn")["Gloss"] == "my own gloss"
    item = deckupdate.local(col, str(tmp_path))[0]
    deckupdate.run(col, item, str(tmp_path / "undo"), mode="reset_keep_notes")
    assert note(col, "vốn")["Gloss"] == "capital"


def test_two_parts_install_layout_once(col, tmp_path, monkeypatch):
    _vn_only(monkeypatch)
    monkeypatch.setattr(deckupdate.runner, "find_model", lambda col, lang: {"tmpls": []})
    state = {"done": False, "calls": 0}
    monkeypatch.setattr(deckupdate, "layout_needed", lambda col, lang: not state["done"])
    monkeypatch.setattr(deckupdate.runner, "apply", lambda *a, **k: (state.update(done=True, calls=state["calls"] + 1),
                                                                      type("R", (), {"notes_changed": 0, "templates_updated": True})())[1])
    monkeypatch.setattr(deckupdate.runner, "ensure_layout", lambda *a, **k: (state.update(done=True, calls=state["calls"] + 1), True)[1])
    _pack(tmp_path, "vietnamese-a-part01.json.gz", [])
    _pack(tmp_path, "vietnamese-a-part02.json.gz", [])
    items = deckupdate.local(col, str(tmp_path))
    assert all(i.layout_needed for i in items)
    for item in items:
        deckupdate.run(col, item, str(tmp_path / "undo"))
    assert state["calls"] == 1


def test_apply_chosen_skips_problem_items_and_marks_applied(col, tmp_path, monkeypatch):
    _vn_only(monkeypatch)
    (tmp_path / "vietnamese-bad.json.gz").write_bytes(b"x")
    _pack(tmp_path, "vietnamese-good.json.gz", [])
    items = deckupdate.local(col, str(tmp_path))
    results = deckupdate.apply_chosen(col, items, None, str(tmp_path / "undo"))
    assert len(results) == 1
    assert [i.name for i in items if i.applied] == ["vietnamese-good.json.gz"]


def test_failure_reports_items_already_applied(col, tmp_path, monkeypatch):
    _vn_only(monkeypatch)
    _pack(tmp_path, "vietnamese-a-part01.json.gz", [])
    _pack(tmp_path, "vietnamese-a-part02.json.gz", [])
    items = deckupdate.local(col, str(tmp_path))
    real = deckupdate.run
    def flaky(col, item, *a, **k):
        if item.name.endswith("part02.json.gz"):
            raise RuntimeError("boom")
        return real(col, item, *a, **k)
    monkeypatch.setattr(deckupdate, "run", flaky)
    with pytest.raises(RuntimeError) as err:
        deckupdate.apply_chosen(col, items, None, str(tmp_path / "undo"))
    assert [i.name for i in err.value.applied_items] == ["vietnamese-a-part01.json.gz"]


# ---- GitHub: add-on version and start-up check ---------------------------------------------------------------
def _release(tag, *names):
    return {"tag_name": tag, "assets": [{"name": n, "browser_download_url": "https://x/" + n, "size": 5} for n in names]}


def test_addon_update_only_when_newer():
    data = _release("2026-12-20", "tsun_language_decks-1.2.0.ankiaddon", "tsun_language_decks-1.10.0.ankiaddon",
                    "chinese-deck-2026-12-20.apkg")
    assert deckupdate.addon_update(data, "1.1.0")["version"] == "1.10.0"          # 1.10 is newer than 1.2 (numbers, not text)
    assert deckupdate.addon_update(data, "1.10.0") is None
    assert deckupdate.addon_update(_release("t"), "1.0.0") is None


def test_startup_status():
    with_update = _release("2026-12-20", "vietnamese-update-2026-12-20.json.gz", "tsun_language_decks-1.1.0.ankiaddon")
    st = deckupdate.startup_status(with_update, "1.1.0", "")
    assert st["decks"] and st["addon"] is None and st["tag"] == "2026-12-20"
    assert not deckupdate.startup_status(with_update, "1.1.0", "2026-12-20")["decks"]        # already applied from this release
    assert deckupdate.startup_status(with_update, "1.0.0", "2026-12-20")["addon"]["version"] == "1.1.0"
    only_decks_and_apkg = _release("2026-12-09", "chinese-deck-2026-12-09.apkg")
    assert not deckupdate.startup_status(only_decks_and_apkg, "1.1.0", "")["decks"]           # a release without update files


def test_installed_version_reads_manifest():
    assert deckupdate.installed_version() == "1.1.1"


def test_download_addon_writes_file(tmp_path, monkeypatch):
    monkeypatch.setattr(deckupdate, "_get", lambda url: b"zip-bytes")
    path = deckupdate.download_addon({"name": "tsun_language_decks-1.1.0.ankiaddon", "url": "https://x/a"}, str(tmp_path))
    assert open(path, "rb").read() == b"zip-bytes" and not (tmp_path / "tsun_language_decks-1.1.0.ankiaddon.part").exists()
