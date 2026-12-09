"""'Always show hints': a switch in the card template; notes stay as they are."""
import pytest

import deckupdate
import hints as H
import runner
from cn_templates import build_cn_templates
from conftest import CHROME, make_collection, model_dict, visible_text


@pytest.fixture
def col(tmp_path):
    col, nids = make_collection(tmp_path / "t.anki2")
    nt = col.models.by_name(model_dict()["name"])
    col.models.update_dict(build_cn_templates(nt))
    yield col, nids
    col.close()


def _card3_with_hints(col, nids):
    note = col.get_note(nids["gaoxing"])
    key = next(k for k in note.keys() if "MeaningPrompt" in k or k == "ProductionPrompt")
    note[key] = note[key] + H.hints_block(["Also: glad; pleased"], H.not_hint(["开心"])) + H.END
    col.update_note(note)
    return {c.ord: c for c in note.cards()}[2]


def test_switch_is_idempotent_and_reversible():
    qfmt = '<main class="cr cr-cn cr-front">x</main>'
    on = H.set_open(qfmt, True)
    assert H.OPEN_CLASS in on and on.count("data-cr-hints-open") == 2
    assert H.set_open(on, True) == on
    assert H.set_open(on, False) == qfmt
    assert H.set_open("<div>not our layout</div>", True) == "<div>not our layout</div>"


def test_notes_unchanged_and_layout_stays_current(col, monkeypatch):
    col, nids = col
    before = {nid: col.get_note(nid).fields for nid in nids.values()}
    assert runner.set_hints_open(col, "cn", True)
    model = runner.find_model(col, "cn")
    assert H.is_open(model) and all(H.OPEN_CLASS in t["qfmt"] for t in model["tmpls"])
    assert {nid: col.get_note(nid).fields for nid in nids.values()} == before
    # a later layout run builds the same templates, so deck updates don't undo or redo the switch
    monkeypatch.setattr(runner, "hints_open", lambda lang: True)
    assert not deckupdate.layout_needed(col, "cn")
    monkeypatch.setattr(runner, "hints_open", lambda lang: False)
    assert deckupdate.layout_needed(col, "cn")
    assert runner.set_hints_open(col, "cn", False) and not H.is_open(runner.find_model(col, "cn"))
    assert not deckupdate.layout_needed(col, "cn")


@pytest.mark.skipif(not CHROME, reason="needs Chrome")
def test_hints_are_visible_without_clicking(col):
    col, nids = col
    card = _card3_with_hints(col, nids)
    css = runner.find_model(col, "cn")["css"]
    closed = visible_text(f"<style>{css}</style>{card.question(reload=True)}")
    runner.set_hints_open(col, "cn", True)
    card = col.get_card(card.id)
    opened = visible_text(f"<style>{css}</style>{card.question(reload=True)}")
    hint_lines = [line for line in opened.splitlines() if line.strip() and line not in closed]
    assert "Hints" in closed and "Hints" not in opened
    assert hint_lines, (closed, opened)


def _old_hints(col, nid, items, not_line=""):
    note = col.get_note(nid)
    key = next(k for k in note.keys() if k in ("ProductionPrompt", "MeaningPromptHTML"))
    base = note[key].split("<details", 1)[0]
    note[key] = base + H.hints_block(items, not_line) + H.END
    col.update_note(note)
    return note


def test_old_layout_gets_the_mask_once_and_stays_current(col, monkeypatch):
    col, nids = col
    model = runner.find_model(col, "cn")
    for t in model["tmpls"]:                       # the layout as installed before 2.4.0
        t["qfmt"] = H.set_mask(t["qfmt"], None)
    col.models.update_dict(model)
    assert runner.ensure_hint_mask(col) is True
    assert runner.ensure_hint_mask(col) is False   # once only
    monkeypatch.setattr(runner, "hints_open", lambda lang: False)
    assert not deckupdate.layout_needed(col, "cn")
    runner.set_hints_open(col, "cn", True)
    monkeypatch.setattr(runner, "hints_open", lambda lang: True)
    assert not deckupdate.layout_needed(col, "cn") and runner.ensure_hint_mask(col) is False
    assert sum(H.has_mask(t["qfmt"]) for t in runner.find_model(col, "cn")["tmpls"]) == 1


@pytest.mark.skipif(not CHROME, reason="needs Chrome")
def test_old_hint_text_never_shows_the_answer(col):
    col, nids = col
    runner.set_hints_open(col, "cn", True)
    nid = nids["gaoxing"]                            # 高兴 / 高興, gāo xìng
    _old_hints(col, nid, ["Also: glad (e.g. 很高兴 / 很高興 (hěn gāo xìng)); cheerful (English words stay)",
                          "gāo xìng · a common word"], H.not_hint(["高兴地|高興地", "开心"]))
    card = {c.ord: c for c in col.get_note(nid).cards()}[2]
    css = runner.find_model(col, "cn")["css"]
    text = visible_text(f"<style>{css}</style>{card.question(reload=True)}")
    assert "高兴" not in text and "高興" not in text and "gāo xìng" not in text, text
    assert "很～ / 很～ (hěn ～)" in text and "2 characters · a common word" in text
    assert "～地" not in text and "Not: 开心" in text and "cheerful (English words stay)" in text
