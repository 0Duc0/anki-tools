"""Hints on the Meaning → Chinese card never show the answer word or its pinyin."""
import cn
import hints as H


def f(simp, trad, pinyin, defs="", clue=""):
    return {"Simplified": simp, "Traditional": trad, "PinyinMarked": pinyin, "DefinitionsHTML": defs,
            "RecognitionHintHTML": clue, "MeaningPromptHTML": ""}


def test_also_meanings_mask_word_and_its_pinyin_in_brackets():
    lai = f("来", "來", "lái")
    out = cn.hide_answer("ever since (as in 自古以來 / 自古以来 (zì gǔ yǐ lái)); the next (as in 來世 / 来世 (lái shì))", lai)
    assert "来" not in out and "來" not in out and "lái" not in out
    assert out == "ever since (as in 自古以～ / 自古以～ (zì gǔ yǐ ～)); the next (as in ～世 / ～世 (～ shì))"
    # English in brackets is left alone, also when it happens to look like pinyin
    de = f("的", "的", "de")
    assert cn.hide_answer("(used after a noun) de facto", de) == "(used after a noun) de facto"


def test_clue_that_is_the_pinyin_becomes_a_character_count():
    assert cn.safe_clue("tiān qì", f("天气", "天氣", "tiān qì")) == "2 characters"
    assert cn.safe_clue("qī zǐ", f("妻子", "妻子", "qī zǐ · qī zi")) == "2 characters"
    assert cn.safe_clue("yì jì · a less common written form", f("艺伎", "藝伎", "yì jì")) \
        == "2 characters · a less common written form"
    assert cn.safe_clue("starts with wù…", f("雾", "霧", "wù")) == "1 character"      # one syllable = the whole word
    assert cn.safe_clue("starts with gè…", f("个体", "個體", "gè tǐ")) == "starts with gè…"
    assert cn.safe_clue("3 characters", f("电饭锅", "電飯鍋", "diàn fàn guō")) == "3 characters"


def test_not_line_leaves_out_words_containing_the_answer():
    idx = H.MeaningIndex()
    shuo = f("说", "說", "shuō", defs='<ol class="m-main"><li>to speak</li></ol>')
    shuohua = f("说话", "說話", "shuō huà")
    idx.add(cn.word_key(shuo), "to speak")
    idx.add(cn.word_key(shuohua), "to speak")
    prompt = cn.meaning_prompt({**shuo, "MeaningPromptHTML": '<div class="cr-v1 cr-prod"><div class="cr-prod-en">to speak</div></div>'}, idx)
    assert "Not:" not in prompt and "话" not in prompt and "说" not in prompt and "說" not in prompt
