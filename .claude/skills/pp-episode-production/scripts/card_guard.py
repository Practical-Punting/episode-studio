"""card_guard.py — THE CHECK AT THE MOMENT OF CAPTURE: right fonts drawn, nothing spilled.

Jodie, 23 Dec 2026 (EP64): *"at the moment each card is captured, confirm its text was
really drawn in Anton/Barlow and nothing runs outside its panel. If either fails, re-make
the card once, then stop and name the card."*

🔴 WHY THE OLD SIGNALS COULD NOT SEE IT. EP64 shipped four clips in an Arial-style
fallback past every check, and c01's text ran off the bottom of its panel. The Google
Fonts STYLESHEET never arrived for the first page each render worker opened, so no font
face was ever registered — and then:
  · `document.fonts.status` reads "loaded" at once (there is nothing to wait for);
  · `document.fonts.check('132px Anton')` returns TRUE (no matching face = none pending);
  · card_check had passed the page BEFORE the render, when the fonts were fine.
So this asks the only witness that cannot be fooled: Chrome itself, through DevTools,
"which font did you actually DRAW this element's text with?"
(`CSS.getPlatformFontsForNode`). Measured on EP64's real cards: fonts fine -> "Anton",
"Barlow ExtraBold"; fonts blocked -> "Arial", "Arial Black".

⚠️ AND WHY NOT "COUNT THE LOADED FACES". The attack case: the stylesheet arrives with
Anton but WITHOUT Barlow. One face loads, so a face count says fine — and every Barlow
line is drawn in Arial. Checked per element, that case is red.

WHAT IS ALLOWED TO FALL BACK: a symbol the brand font does not have. EP64 c02's ✓ is
drawn in Segoe UI Symbol because Barlow has no tick, by design. So the rule is about
LETTERS AND DIGITS: every one must be drawn in the family the element's own style asks
for. No list of fonts to keep up to date — the expected family is read from each
element's computed style (CLAUDE.md #7), so a new font or a new card needs nothing here.

SPILL is card_check's own definition (`card_check.spill_problems`), asked again at
capture — one definition, two moments.
"""
from __future__ import annotations

import unicodedata

import card_check as cc
from browser_wait import wait_for_paint

# CSS generic families never match a real font's name, so an element that asks for one
# first has no brand font to check.
GENERIC = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui", "emoji",
           "math", "fangsong", "ui-serif", "ui-sans-serif", "ui-monospace", "ui-rounded",
           "-apple-system", "blinkmacsystemfont"}
# The words a font's own name adds after its family: "Barlow ExtraBold", "Barlow SemiBold
# Italic". These are OpenType's fixed weight and style names, not a list of OUR fonts.
STYLE_WORDS = {"thin", "hairline", "extralight", "ultralight", "light", "regular", "normal",
               "book", "medium", "semibold", "demibold", "bold", "extrabold", "ultrabold",
               "black", "heavy", "italic", "oblique"}

_MARK = """() => {
  const SKIP = new Set(['SCRIPT', 'STYLE', 'TITLE', 'NOSCRIPT', 'TEMPLATE']);
  const out = [];
  let i = 0;
  for (const el of document.body.querySelectorAll('*')) {
    if (SKIP.has(el.tagName)) continue;
    const own = Array.from(el.childNodes).filter(n => n.nodeType === 3)
                     .map(n => n.textContent).join('');
    if (!own.trim()) continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none') continue;
    el.setAttribute('data-pp-fontcheck', String(i));
    out.push({i, text: own, family: cs.fontFamily});
    i++;
  }
  return out;
}"""
_UNMARK = ("() => document.querySelectorAll('[data-pp-fontcheck]')"
           ".forEach(e => e.removeAttribute('data-pp-fontcheck'))")


def first_family(css_family: str) -> str:
    return css_family.split(",")[0].strip().strip("'\"").strip()


def is_family(font_name: str, asked: str) -> bool:
    """`font_name` (what Chrome drew with) is a face of the family `asked` for."""
    f, a = font_name.strip().lower(), asked.strip().lower()
    if f == a:
        return True
    if not f.startswith(a + " "):
        return False
    return all(w in STYLE_WORDS for w in f[len(a):].split())


def _letters_and_digits(text: str) -> int:
    return sum(1 for ch in text if unicodedata.category(ch)[0] in "LN")


def _may_fall_back(text: str) -> int:
    """Characters a brand font may legitimately lack: symbols and punctuation."""
    return sum(1 for ch in text if not ch.isspace() and unicodedata.category(ch)[0] not in "LN")


def _short(text: str, n: int = 40) -> str:
    t = " ".join(text.split())
    return t if len(t) <= n else t[: n - 1] + "…"


def _marked_text_nodes(node, out):
    """(element index, text node id, text) for every text child of a marked element.

    ⚠️ PER TEXT NODE, NOT PER ELEMENT — found by the real-data sweep, 23 Dec 2026. For an
    ELEMENT, Chrome reports the fonts of its CHILDREN'S text too, so EP59 c09's
    `<div class="v">6/4<small>at least</small></div>` read as "6/4 drawn in Barlow" — the
    Barlow was the <small>'s. A text node is drawn by exactly its parent's style."""
    attrs = node.get("attributes") or []
    idx = None
    for k, v in zip(attrs[::2], attrs[1::2]):
        if k == "data-pp-fontcheck":
            idx = int(v)
    for ch in node.get("children") or []:
        if idx is not None and ch.get("nodeType") == 3 and (ch.get("nodeValue") or "").strip():
            out.append((idx, ch["nodeId"], ch["nodeValue"]))
        _marked_text_nodes(ch, out)
    return out


def font_problems(page) -> list[str]:
    """Every run of text whose letters or digits were NOT drawn in the font it asks for."""
    els = page.evaluate(_MARK)
    if not els:
        return []
    asked_by = {e["i"]: first_family(e["family"]) for e in els}
    cdp = page.context.new_cdp_session(page)
    problems = []
    try:
        cdp.send("DOM.enable")
        cdp.send("CSS.enable")
        tree = cdp.send("DOM.getDocument", {"depth": -1})["root"]
        for idx, nid, text in _marked_text_nodes(tree, []):
            asked = asked_by.get(idx) or ""
            if not asked or asked.lower() in GENERIC:
                continue
            fonts = cdp.send("CSS.getPlatformFontsForNode", {"nodeId": nid}).get("fonts") or []
            if not fonts:
                continue                       # nothing laid out, so nothing was drawn
            stray = [f for f in fonts if not is_family(f["familyName"], asked)]
            stray_glyphs = sum(int(f.get("glyphCount") or 0) for f in stray)
            if not stray_glyphs:
                continue
            if _letters_and_digits(text) and stray_glyphs > _may_fall_back(text):
                drawn = ", ".join(sorted({f["familyName"] for f in stray}))
                problems.append(f'FONT: the words "{_short(text)}" were drawn in {drawn}, '
                                f"not {asked}")
    finally:
        try:
            page.evaluate(_UNMARK)
        finally:
            cdp.detach()
    return problems


def spill_problems(page) -> list[str]:
    """card_check's own CLIPPED / OVERFLOW rules, on the frame the page is showing now."""
    return cc.spill_problems(page.evaluate(cc.PROBE))


def settle(page) -> None:
    """Put the page on its finished frame — the one a viewer reads and the one judged."""
    page.evaluate("() => { if (window.ppSeek && window.ppDuration) "
                  "window.ppSeek(window.ppDuration); }")
    wait_for_paint(page)


def check(page) -> list[str]:
    """Everything wrong with the page as it is CURRENTLY painted. Empty list = fine.
    Call it on the settled frame (see settle())."""
    return font_problems(page) + spill_problems(page)


def plain_failure(name: str, problems: list[str]) -> str:
    """The message when a card has failed twice. Says what was seen, what it could be
    (asserting none), and whether a retry helps (CLAUDE.md #6)."""
    fonts = any(p.startswith("FONT") for p in problems)
    lines = [f"CAPTURE CHECK FAILED: {name} came out wrong twice, so it was not kept."]
    lines += [f"  - {p}" for p in problems[:6]]
    if fonts:
        lines.append("  The brand fonts were not used. Most often that means they did not "
                     "download (an internet problem), in which case running it again later "
                     "will fix it. If it fails the same way again, the page itself asks for "
                     "a font that is not there.")
    else:
        lines.append("  The fonts were right, so the words do not fit this card. Running it "
                     "again will NOT fix that: the card needs fewer words or a smaller size.")
    return "\n".join(lines)
