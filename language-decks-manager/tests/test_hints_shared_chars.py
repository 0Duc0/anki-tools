"""User 2026-12-04: hints must not point to the word. "Not: 现款 / 現款 · 现钱 / 現錢" gave away 现金."""
import cn
import hints as H
import jp
from conftest import visible_text


def cash(prompt=""):
    return {"Simplified": "现金", "Traditional": "現金", "PinyinMarked": "xiàn jīn", "RecognitionHintHTML": "",
            "DefinitionsHTML": '<ol class="m-main"><li>cash</li></ol>', "MeaningPromptHTML": prompt}


PROMPT = '<div class="cr-v1 cr-prod"><div class="cr-prod-en">cash</div></div>'


def index(*words):
    idx = H.MeaningIndex()
    for s, t in words:
        idx.add(f"{s}|{t}", "cash")
    return idx


def test_not_line_drops_words_sharing_a_character():
    new = cn.meaning_prompt(cash(PROMPT), index(("现金", "現金"), ("现款", "現款"), ("现钱", "現錢")))
    assert "Not:" not in new and "现" not in new and "現" not in new


def test_not_line_keeps_unrelated_words():
    new = cn.meaning_prompt(cash(PROMPT), index(("现款", "現款"), ("钞票", "鈔票")))
    assert "Not: 钞票 / 鈔票" in H.plain(new) and "现款" not in new


def test_also_and_clue_hide_single_characters_of_the_answer():
    assert cn.hide_answer("money (as in 现款 / 現款)", cash()) == "money (as in ～款 / ～款)"
    assert cn.safe_clue("see 金额", cash()) == "2 characters"


def test_japanese_not_line_and_hints():
    idx = jp.MeaningIndex()
    idx.add("現金", "げんきん", "cash")
    idx.add("現ナマ", "げんなま", "cash")
    idx.add("キャッシュ", "キャッシュ", "cash")
    new = jp.production_prompt({"Word": "現金", "Reading": "げんきん", "MainMeaning": "cash", "ProductionPrompt": " ",
                                "OtherMeanings": "ready money (現 げんきん)", "PartOfSpeech": "noun"}, idx)
    text = H.plain(new)
    assert "Not: キャッシュ" in text and "現" not in text and "げんきん" not in text


def card(snippet, values, body):
    for k, v in values.items():
        snippet = snippet.replace("{{text:%s}}" % k, v)
    return f'<details class="cr-prod-hints" open><summary>Hints</summary>{body}</details>{snippet}'


CN = {"Simplified": "现金", "Traditional": "現金", "PinyinMarked": "xiàn jīn"}


def test_existing_cn_note_is_cleaned_on_the_card():
    old = '<div class="cr-prod-hint cr-prod-not">Not: 现款 / 現款 · 现钱 / 現錢</div>'
    out = visible_text(card(H.MASK_SNIPPET, CN, old))
    assert "Not:" not in out and "现" not in out and "Hints" not in out   # nothing left: no empty box


def test_existing_cn_note_keeps_safe_entries():
    old = '<div class="cr-prod-hint cr-prod-not">Not: 现款 / 現款 · 钞票 / 鈔票 +2 more</div>'
    out = visible_text(card(H.MASK_SNIPPET, CN, old))
    assert "Not: 钞票 / 鈔票 +2 more" in out and "现款" not in out


def test_existing_jp_note_is_cleaned_on_the_card():
    old = ('<div class="cr-prod-hint">Also: ready money (げんきん)</div>'
           '<div class="cr-prod-hint cr-prod-not">Not: 現ナマ · キャッシュ</div>')
    out = visible_text(card(H.JP_MASK_SNIPPET, {"Word": "現金", "Reading": "げんきん"}, old))
    assert "Not: キャッシュ" in out and "現" not in out and "げんきん" not in out
