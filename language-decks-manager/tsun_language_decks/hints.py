"""Shared "Hints" button for the Meaning → target-language cards (Japanese and Chinese).

The prompt keeps its text; one closed <details> "Hints" holds the other meanings, clues and a "Not: …"
line listing other words with the same English prompt. The end marker makes re-runs stable.
"""

from __future__ import annotations

import html as _html
import re
from collections import defaultdict

PP_MARK = "cr-prod"
END = f"<!--{PP_MARK}-end-->"
REVIEWED = "<!--cr-rv1-->"   # hints written by the 2026-12 full review: kept as they are
_TAGS = re.compile(r"<[^>]+>")
HINTS_RE = re.compile(rf'<details class="{PP_MARK}-hints">(.*?)</details>', re.S)
HINT_ITEM_RE = re.compile(rf'<div class="{PP_MARK}-hint">(.*?)</div>', re.S)


def plain(html: str) -> str:
    return " ".join(_html.unescape(_TAGS.sub(" ", html or "")).split())


def meaning_key(meaning: str) -> str:
    return plain(meaning).lower()


class MeaningIndex:
    """English prompt -> the words that have it. `group` (e.g. the reading) marks spellings of one word."""

    def __init__(self):
        self._by: dict[str, list[tuple[str, str]]] = defaultdict(list)

    def add(self, key: str, meaning: str, group: str = "") -> None:
        m = meaning_key(meaning)
        if m:
            self._by[m].append((plain(key), plain(group)))

    def others(self, key: str, meaning: str, group: str = "") -> list[str]:
        key, group = plain(key), plain(group)
        out: list[str] = []
        for k, g in self._by.get(meaning_key(meaning), ()):
            if k != key and (not group or g != group) and k not in out:
                out.append(k)
        return out


# --- what points to the answer -----------------------------------------------------------------------------
# A hint gives the word away when it contains it, or shares a Chinese character / kanji with it
# ("Not: 现款 · 现钱" points straight at 现金). "～" marks a place where the word was already cut out.
_HAN = re.compile("[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0003ffff]")


def _han(words) -> set[str]:
    return set(_HAN.findall("".join(words)))


def leaks(text: str, words) -> bool:
    return "\uff5e" in text or any(w in text for w in words) or bool(_han([text]) & _han(words))


def mask(text: str, words) -> str:
    for w in sorted(words, key=len, reverse=True):
        text = text.replace(w, "\uff5e")
    chars = _han(words)
    return re.sub("\uff5e+", "\uff5e", _HAN.sub(lambda m: "\uff5e" if m.group(0) in chars else m.group(0), text))


def not_hint(others: list[str], show=lambda k: k, answer=()) -> str:
    """The "Not:" line, without any word that points to `answer`; "" when none is left."""
    others = [w for w in others if not leaks(show(w), answer)]
    if not others:
        return ""
    shown = " · ".join(_html.escape(show(w)) for w in others[:3])
    more = f" +{len(others) - 3} more" if len(others) > 3 else ""
    return f'<div class="{PP_MARK}-hint {PP_MARK}-not">Not: {shown}{more}</div>'


def hints_block(items: list[str], not_line: str = "") -> str:
    items = [i for i in items if plain(i)]
    if not items and not not_line:
        return ""
    body = "".join(f'<div class="{PP_MARK}-hint">{i}</div>' for i in items) + not_line
    return f'<details class="{PP_MARK}-hints"><summary>Hints</summary>{body}</details>'


def previous_items(body: str) -> list[str]:
    """Hint lines (not the "Not:" line) from a prompt we built before."""
    prev = HINTS_RE.search(body)
    return HINT_ITEM_RE.findall(prev.group(1)) if prev else []


# --- "Always show hints": a switch in the card template, not in the notes ------------------------------------
# The template's <main> gets the class below plus a tiny script/style: every Hints box on the card opens,
# and its "Hints" button is hidden. Notes stay unchanged, so turning it off brings the button back.
OPEN_CLASS = "cr-hints-open"
OPEN_SNIPPET = ('<style data-cr-hints-open>.cr-hints-open .cr-prod-hints>summary{display:none}'
                '.cr-hints-open .cr-prod-hints{margin-top:10px}</style>'
                '<script data-cr-hints-open>for(const d of document.querySelectorAll(".cr-hints-open details.cr-prod-hints"))'
                'd.open=true</script>')
_OPEN_PARTS = re.compile(r'<(style|script) data-cr-hints-open>.*?</\1>', re.S)


def set_open(qfmt: str, on: bool) -> str:
    """Front template with the always-open switch on or off (idempotent)."""
    qfmt = _OPEN_PARTS.sub("", qfmt).replace(f" {OPEN_CLASS}", "")
    if on and '<main class="cr ' in qfmt:
        qfmt = qfmt.replace('<main class="cr ', f'<main class="cr {OPEN_CLASS} ', 1) + OPEN_SNIPPET
    return qfmt


def is_open(model: dict) -> bool:
    return any(OPEN_CLASS in t.get("qfmt", "") for t in model.get("tmpls", []))


# --- keep the answer out of the hints, at display time --------------------------------------------------------
# Notes made before the hints were cleaned still point to the word ("e.g. 師座", "Not: 现款" for 现金). This small
# script on the Meaning → word card applies the same rule as above, whatever the note holds.
# Canonical field names; the template builder maps them to the user's names.
MASK_START, MASK_END = "<!--cr-mask-->", "<!--/cr-mask-->"


def _mask_snippet(fields: tuple[str, str, str], japanese: bool) -> str:
    """fields = (word, second script or the word again, reading)."""
    return (MASK_START
        + "".join('<script type="text/plain" class="cr-ans">{{text:%s}}</script>' % f for f in fields)
        + '<script>(function(){var J=' + ("true" if japanese else "false") + ';'
        + r"""var p=Array.from(document.querySelectorAll(".cr-ans")).map(function(e){return (e.textContent||"").trim()});
if(p.length<3)return;
var W=[p[0],p[1]].filter(Boolean);
if(J&&/^[぀-ヿ]{2,}$/.test(p[2]))W.push(p[2]);
W.sort(function(x,y){return y.length-x.length});
var HAN=/[㐀-䶿一-鿿豈-﫿\u{20000}-\u{3ffff}]/gu;
var own=new Set();W.forEach(function(w){(w.match(HAN)||[]).forEach(function(c){own.add(c)})});
var leaks=function(s){return s.indexOf("～")>=0||W.some(function(w){return s.indexOf(w)>=0})||(s.match(HAN)||[]).some(function(c){return own.has(c)})};
var R=p[2].split("·").map(function(r){return r.trim().split(/\s+/).filter(Boolean)}).filter(function(r){return r.length});
var T=/[āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ]/i;
var E=function(s){return s.replace(/[.*+?^${}()|[\]\\]/g,"\\$&")};
var P=R.map(function(r){return new RegExp("(^|[^\\p{L}'])"+r.map(E).join("\\s+")+"(?![\\p{L}'])","giu")});
var F=function(s){return s.replace(/[\s'·.…-]/g,"").toLowerCase()};
var RS=R.map(function(r){return F(r.join(""))});
var n=Array.from(p[0]||p[1]).length;var C=n?n+" character"+(n==1?"":"s"):"";
function hide(t){W.forEach(function(w){t=t.split(w).join("～")});
t=t.replace(HAN,function(c){return own.has(c)?"～":c}).replace(/～+/g,"～");
return t.replace(/\(([^()]*)\)/g,function(m,i){return T.test(i)?"("+P.reduce(function(s,re){return s.replace(re,"$1～")},i)+")":m})}
document.querySelectorAll(".cr-prod-hint").forEach(function(el){
var txt=el.textContent.trim();
if(el.classList.contains("cr-prod-not")){
var m=txt.match(/^Not:\s*(.*?)(\s\+\d+ more)?$/);if(!m)return;
var all=m[1].split(" · "),keep=all.filter(function(s){return !leaks(s)});
if(!keep.length)el.remove();else if(keep.length<all.length)el.textContent="Not: "+keep.join(" · ")+(m[2]||"");return}
if(!J&&txt.indexOf("Also:")!==0){
var out=[];txt.split(" · ").forEach(function(part){var f=F(part.replace(/^starts with\s*/i,""));
if(leaks(part)||(f&&RS.indexOf(f)>=0))part=C;
if(part&&out.indexOf(part)<0)out.push(part)});var nt=out.join(" · ");if(nt!==txt)el.textContent=nt;return}
var it=document.createTreeWalker(el,NodeFilter.SHOW_TEXT),x;while((x=it.nextNode())){var v=hide(x.nodeValue);if(v!==x.nodeValue)x.nodeValue=v}
});
document.querySelectorAll(".cr-prod-hints").forEach(function(d){if(!d.querySelector(".cr-prod-hint"))d.remove()})
})()</script>""".replace("\n", "")
        + MASK_END)


MASK_SNIPPET = _mask_snippet(("Simplified", "Traditional", "PinyinMarked"), japanese=False)
JP_MASK_SNIPPET = _mask_snippet(("Word", "Word", "Reading"), japanese=True)
_MASK_PART = re.compile(re.escape(MASK_START) + r".*?" + re.escape(MASK_END), re.S)


def has_mask(qfmt: str) -> bool:
    return MASK_START in qfmt


def set_mask(qfmt: str, snippet: str | None) -> str:
    """Front template with the hide-the-answer script (mapped snippet) or without it (None). Goes before the
    always-open switch, so the result doesn't depend on the order things were switched on."""
    was_open = OPEN_CLASS in qfmt
    qfmt = _MASK_PART.sub("", set_open(qfmt, False))
    if snippet and "cr-prod-hints" not in qfmt and "MeaningPrompt" not in qfmt and "ProductionPrompt" not in qfmt:
        snippet = None                      # only the card that shows the hints
    if snippet:
        qfmt += snippet
    return set_open(qfmt, was_open)

