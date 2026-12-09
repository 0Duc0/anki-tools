"""2.6.0: the add-on refreshes an older Card Redesign layout on its own (templates only)."""
import runner
from cn_templates import build_cn_templates
from conftest import make_collection, model_dict


def test_older_layout_is_refreshed_once_and_notes_stay(tmp_path):
    col, nids = make_collection(tmp_path / "t.anki2")
    nt = col.models.by_name(model_dict()["name"])
    new = build_cn_templates(nt)
    for t in new["tmpls"]:                       # pretend an older layout: no level tag
        t["qfmt"] = t["qfmt"].replace('<span class="cr-lvl">', '<span class="old">')
    col.models.update_dict(new)
    flds = {n: col.get_note(n).joined_fields() for n in nids.values()}
    cards = col.card_count()
    assert runner.ensure_layout(col, str(tmp_path / "bk")) == ["cn"]
    m = runner.find_model(col, "cn")
    assert all('class="cr-lvl"' in t["qfmt"] for t in m["tmpls"] if '<main class="cr ' in t["qfmt"])
    assert runner.ensure_layout(col, str(tmp_path / "bk")) == []           # nothing left to do
    assert col.card_count() == cards and all(col.get_note(n).joined_fields() == f for n, f in flds.items())
    assert list((tmp_path / "bk").iterdir())
    col.close()


def test_reviewed_hints_are_never_rebuilt():
    import cn, jp
    import hints as H
    p = '<div class="cr-v1 cr-prod"><div class="cr-prod-en">cash</div></div>' + H.REVIEWED + H.END
    assert cn.meaning_prompt({"Simplified": "现金", "Traditional": "現金", "PinyinMarked": "xiàn jīn",
                              "MeaningPromptHTML": p, "DefinitionsHTML": "", "RecognitionHintHTML": "xiàn jīn"}) is None
    assert jp.production_prompt({"Word": "現金", "Reading": "げんきん", "MainMeaning": "cash", "ProductionPrompt": p}) is None
