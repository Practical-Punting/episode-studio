#!/usr/bin/env python3
"""ebook_edits.py — what a person has ruled out of, or changed in, the PRINTED e-book (ruling A52, Jodie, 29 Dec 2026).

Two files in the episode's docs folder:
  script-notes.txt    the board's script notes, written by the engine. Every "Leave out:" line comes off the page.
  ebook-changes.json  {"changes": [{"find", "replace", "ruled"}]}: exact words, this episode only, and who ruled it.
                      "figures": {"3": [2, 5]} settles which list and rule a picture goes with, when several tie.

Below the fidelity gate and on the printed page only, like A36, A37 and A47: the captured article and body.html are
never touched, and body.html is still checked against the article character for character. Every edit is listed.
"""
from __future__ import annotations

import html
import json
import os
import re

import article_slips as sl

NOTES, CHANGES = "script-notes.txt", "ebook-changes.json"
MARK = re.compile(r"<!-- pp-left-out: (\[.*?\]) -->", re.S)


class EditError(ValueError):
    pass


def squash(s: str) -> str:
    return re.sub(r"[\W_]+", "", s).lower()


def page_words(body: str) -> str:
    return squash(html.unescape(re.sub(r"<!--.*?-->|<[^>]+>", " ", body, flags=re.S)))


def _hits(body: str, words: str):
    want = re.compile(r"\s+".join(re.escape(w) for w in words.split()))
    out = []
    for m in sl.BLOCK.finditer(body):
        text, spans = sl.read_block(m.group(2))
        out += [(m, text, spans, h.start(), h.end()) for h in want.finditer(text)]
    return out


def _put(body, hit, new):
    """The page with those characters replaced. Tags among them stay, so nothing is left unclosed."""
    m, text, spans, a, b = hit
    if not new:                                                  # take one neighbouring space along
        if b < len(text) and text[b].isspace():
            b += 1
        elif a and text[a - 1].isspace():
            a -= 1
    inner = m.group(2)
    if not new and not (text[:a] + text[b:]).strip() and "<img" not in inner:
        out = body[:m.start()] + body[m.end():]
        return re.sub(r"<div\b[^>]*>\s*</div>\n?", "", out)
    at = spans[a][0]
    for s in sorted(set(spans[a:b]), reverse=True):
        if not inner[s[0]:s[1]].startswith("<"):
            inner = inner[:s[0]] + inner[s[1]:]
    inner = inner[:at] + html.escape(new, quote=False) + inner[at:]
    return body[:m.start(2)] + inner + body[m.end(2):]


def apply(body: str, cuts, changes):
    """(body, left out, changed). Each thing named must be on the page exactly once."""
    left, changed = [], []
    for words, _whole in cuts:
        words = re.sub(r"^\*\*(.+)\*\*$", r"\1", words.strip(), flags=re.S)
        words = re.sub(r"^\d+\.\s+", "", words)
        hits = _hits(body, words)
        if len(hits) > 1:
            raise EditError(f"the words to leave out are on the page {len(hits)} times: {words[:80]!r}")
        if hits:
            body = _put(body, hits[0], "")
        elif squash(words) in page_words(body):
            raise EditError(f"the script notes leave this out, and it could not be taken off the page: {words[:80]!r}")
        left.append(" ".join(words.split()) + ("" if hits else "  (was not on the page)"))
    for i, c in enumerate(changes, 1):
        find, new, ruled = (str(c.get(k) or "").strip() for k in ("find", "replace", "ruled"))
        if not (find and new and ruled) or find == new:
            raise EditError(f"change {i} needs find, replace and ruled (who decided it, and when)")
        hits = _hits(body, find)
        if len(hits) != 1:
            raise EditError(f"change {i} names words that are on the page {len(hits)} times, not once: {find[:80]!r}")
        body = _put(body, hits[0], new)
        changed.append(f"\"{find}\" is now \"{new}\" ({ruled})")
    for words, _whole in cuts:                                   # asked of the result, not of the work
        if squash(re.sub(r"^\d+\.\s+", "", words)) in page_words(body):
            raise EditError(f"still on the page after it was left out: {words[:80]!r}")
    return body, left, changed


def for_episode(docs: str, capture: str):
    """(cuts, changes) from the episode's own files. Neither file means nothing changes."""
    cuts, changes = [], []
    f = os.path.join(docs, NOTES)
    if os.path.isfile(f):
        import episode_rulings                                    # the one parser of the notes
        cuts, problems = episode_rulings.book_cuts(capture, open(f, encoding="utf-8").read())
        if problems:
            raise EditError(problems[0])
    f = os.path.join(docs, CHANGES)
    if os.path.isfile(f):
        changes = json.load(open(f, encoding="utf-8")).get("changes", [])
    return cuts, changes


def figure_places(docs: str) -> dict:
    """{"3": [list, item]} from ebook-changes.json. It can only settle a tie, never move a picture elsewhere."""
    f = os.path.join(docs, CHANGES)
    return json.load(open(f, encoding="utf-8")).get("figures", {}) if os.path.isfile(f) else {}


def report(left, changed) -> str:
    return "\n".join([f"LEFT OUT, FROM THE SCRIPT NOTES: {len(left)}"] + [f"  - {x}" for x in left]
                     + [f"WORDS CHANGED ON A RULING: {len(changed)}"] + [f"  - {x}" for x in changed])


def mark(cuts) -> str:
    """Carried in the page source, so the finished PDF can be asked."""
    return f"<!-- pp-left-out: {json.dumps([squash(w) for w, _ in cuts])} -->"


def still_there(source: str, pdf_text: str) -> list[str]:
    m = MARK.search(source)
    return [w for w in json.loads(m.group(1)) if w and w in squash(pdf_text)] if m else []


def split_tables(doc) -> list[str]:
    """Tables that sit on more than one page of a WeasyPrint document."""
    seen = {}
    for n, page in enumerate(doc.pages, 1):
        for box in page._page_box.descendants():
            if box.element_tag == "table" and box.element is not None:
                seen.setdefault(id(box.element), set()).add(n)
    return [f"a table is split across pages {', '.join(map(str, sorted(p)))}" for p in seen.values() if len(p) > 1]
