from pathlib import Path
T = Path(__file__).resolve().parent.parent / "tsun_language_decks" / "templates"
def read(n): return (T / n).read_text(encoding="utf-8")

def test_every_back_says_when_there_is_no_example_and_no_front_does():
    for lang, field in (("cn", "ExampleSentence"), ("jp", "ExampleJP"), ("vn", "ExampleVietnamese")):
        assert "{{^%s}}" % field in read(f"{lang}_back.html") and "No example yet" in read(f"{lang}_back.html")
        for f in T.glob(f"{lang}_front_*.html"): assert "No example yet" not in f.read_text(encoding="utf-8")

def test_css_has_the_mark_classes():
    css = read("base.css")
    for cls in (".cr-reg", ".cr-reg-s", ".ex-st", ".ex-k2", ".cr-noex"): assert cls in css

def test_cn_form_gloss_ignores_register_labels():
    assert '.cr-reg' in read("cn_back.html")


def test_word_list_entries_all_have_one_shape():
    """CSS only: word + reading on top, meaning underneath, so long words line up like short ones (user, 2.9.0)."""
    css = read("base.css")
    assert ".cr-rel .rel-m { display: block;" in css
    li = css[css.index("2.9.0: word list"):]
    assert "grid-template-areas" not in css and "max-content" not in li[:li.index("/* --- ", 5)]
