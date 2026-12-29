#!/usr/bin/env python3
"""ebook_heading.py — the heading on page 2 of the e-book is the BOARD's title.

Jodie, 29 Dec 2026 (ruling A36): "make sure it's fixed before the next episode." The article's old
headline went to print as the heading on EP71 ("HAPPY DAYS! (Part 2)") and EP72 ("LAST START CLUES
(Part 3)"). From EP73, on single-presenter horse episodes, the heading is always the board title with
the series name in capitals: "PROFIT HUNT (Part 4)". The body file still carries the article exactly
as captured, and the fidelity gate still reads it; only the PRINTED heading changes.

    python ebook_heading.py <book.pdf> "<board title>"     check a finished PDF, exit 1 if wrong
"""
from __future__ import annotations

import html
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from packaging_gate import split_title                                   # noqa: E402

FROM_EP = 73
H1 = re.compile(r'<h1\b[^>]*class="section"[^>]*>(.*?)</h1>', re.S)
HEADINGS = re.compile(r"<(h[1-6])\b[^>]*>(.*?)</\1>|<p\b[^>]*>\s*<(b|strong)>([^<]*)</\3>\s*</p>", re.S)


class HeadingError(Exception):
    pass


def applies(ep_number, fmt=None) -> bool:
    """Single-presenter horse episodes from EP73. (Greyhound and harness books never come here:
    their episode is "PP-GHnn"/"PP-HRnn" and has no EP number.)"""
    try:
        return int(ep_number) >= FROM_EP and (fmt or "single") != "two-way"
    except (TypeError, ValueError):
        return False


def book_heading(title: str) -> str:
    """'Profit Hunt (Part 4)' -> 'PROFIT HUNT (Part 4)'. A title with no part is all capitals."""
    name, part, _line = split_title(title or "")
    if not name.strip():
        raise HeadingError("the board has no title for this episode, so the e-book has no heading")
    return name.strip().upper() + (f" ({part})" if part else "")


def words(s: str) -> str:
    """Words only, for comparing: tags, case, quote style and punctuation aside."""
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return " ".join(re.findall(r"[a-z0-9]+", re.sub(r"['’‘]", "", s).lower()))


def for_the_check(body: str, heading: str, headline: str) -> str:
    """The body the fidelity gate should read. If the writer already set the board heading as the
    first heading, the gate is shown the article's own headline there, as if it had been copied."""
    m = H1.search(body)
    if m and headline and words(m.group(1)) == words(heading) != words(headline):
        return body[:m.start(1)] + html.escape(headline, quote=False) + body[m.end(1):]
    return body


def set_heading(body: str, heading: str, old_headlines) -> str:
    """The body with the board heading as its first heading and the old headline gone from headings."""
    new = f'<h1 class="section">{html.escape(heading, quote=False)}</h1>'
    olds = {words(h) for h in old_headlines if words(h)} - {words(heading)}
    m = H1.search(body)
    if m and words(m.group(1)) in olds | {words(heading)}:
        out = body[:m.start()] + new + body[m.end():]
    else:                                   # the first heading is the article's own section heading
        at = m.start() if m else 0
        if not m:                           # keep a leading comment where it is
            c = re.match(r"\s*(<!--.*?-->\s*)*", body, re.S)
            at = c.end()
        out = body[:at] + new + "\n\n" + body[at:]
    left = [w for g in HEADINGS.finditer(out) if (w := words(g.group(2) or g.group(4))) in olds]
    if left:
        raise HeadingError(f"the article's old headline is still printed as a heading: {left[0]!r}")
    return out


def pdf_heading(pdf) -> str:
    """The biggest type on page 2 of the finished book, read back out of the PDF."""
    import fitz
    with fitz.open(str(pdf)) as doc:
        if len(doc) < 2:
            raise HeadingError("the finished e-book has no page 2")
        spans = [(round(s["size"], 1), s["text"]) for b in doc[1].get_text("dict")["blocks"]
                 for ln in b.get("lines", []) for s in ln["spans"] if s["text"].strip()]
    if not spans:
        raise HeadingError("page 2 of the finished e-book has no words on it")
    big = max(z for z, _ in spans)
    text = " ".join(t for z, t in spans if z >= big - 0.2)
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()


def check_pdf(pdf, title: str) -> str:
    """Raise unless page 2 of the FINISHED book is headed with the board title."""
    want, got = book_heading(title), pdf_heading(pdf)
    if got != want:
        raise HeadingError(f'page 2 of the e-book is headed "{got}". It should be "{want}"')
    return f'e-book heading, read back from the finished PDF: "{got}"'


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        print(check_pdf(sys.argv[1], sys.argv[2]))
    except HeadingError as e:
        print(f"HEADING WRONG: {e}")
        sys.exit(1)
