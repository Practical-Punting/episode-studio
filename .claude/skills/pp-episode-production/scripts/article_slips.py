#!/usr/bin/env python3
"""article_slips.py — small typing slips the old articles carried into the e-book.

Jodie, 29 Dec 2026 (ruling A37): fix clear slips only, list every one, and never change the author's
wording or any figure. Applied to the PRINTED page after the fidelity gate has passed; the captured
article and body.html are never touched, and tables are left alone.

FIXED:  a missing hyphen ("laststart" where the articles write "last-start"); an opening quote mark
        that never closes; a bracket that never closes, when its sentence ends the paragraph;
        scanning errors that leave a non-word one well-known scanner mix-up away from a common word.
LISTED, NOT CHANGED: anything that looks wrong but has more than one possible answer.

`tidy_page` (Jodie, 29 Dec 2026, ruling A47) comes first: a sentence the old web page broke across two
paragraphs is joined again, and the magazine's "NEXT MONTH: ..." line is left off the page. Both are listed.

"Common" and "how the articles write it" are asked of the captured articles themselves.
"""
from __future__ import annotations

import collections
import glob
import html
import os
import re

BEGIN, END = "---- ARTICLE TEXT BEGINS ----", "---- ARTICLE TEXT ENDS ----"
WORD = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")
BLOCK = re.compile(r"<(p|li|h2|h3)\b[^>]*>(.*?)</\1>", re.S)
PIECE = re.compile(r"<!--.*?-->|<[^>]+>|&(?:#\d+|#x[0-9a-fA-F]+|\w+);|.", re.S)
# Closed up is a correct spelling of these, whatever another article does.
CLOSED_IS_RIGHT = {"prizemoney", "bestselling", "cornerstone", "overrated", "underrated", "markup",
                   "frontrunner", "frontrunners", "frontrunning", "racecourse", "comeback"}
SCANNER_FIX = (("rn", "m"), ("m", "rn"), ("vv", "w"))
SCANNER_ASK = (("l", "i"), ("i", "l"), ("c", "e"), ("e", "c"), ("h", "b"), ("b", "h"), ("cl", "d"))
REAL_WORDS = {"comer", "comers", "newcomers", "latecomers"}
CLIPPED = re.compile(r"(?:em|til|tis|twas|n|cause|bout|round)\b|\d0s\b", re.I)
CONTRACTION = re.compile(r"(?:s|t|re|ve|ll|d|m)\b", re.I)

Edit = collections.namedtuple("Edit", "start end new why")


def corpus(folder: str) -> dict[str, collections.Counter]:
    """{article file: word counts} for every captured article in the folder."""
    out = {}
    for f in sorted(glob.glob(os.path.join(folder, "*-source-article-*.md"))):
        t = open(f, encoding="utf-8", errors="replace").read()
        if BEGIN in t:
            out[os.path.basename(f)] = count(t.split(BEGIN)[1].split(END)[0])
    return out


def count(text: str) -> collections.Counter:
    return collections.Counter(w.lower() for w in WORD.findall(text))


def _hyphens(text, here, all_):
    for m in WORD.finditer(text):
        w = m.group(0).lower()
        if not w.isalpha() or len(w) < 7 or w in CLOSED_IS_RIGHT:
            continue
        for i in range(3, len(w) - 1):
            h = f"{w[:i]}-{w[i:]}"
            same, every = here[h], all_[h]
            if every >= 2 * all_[w] and (same or (every >= 10 and every >= 5 * all_[w])):
                at = m.start() + i
                yield Edit(at, at, "-", "missing hyphen")
                break


def _quotes(text):
    """(edits, asks) for single quotes that open and never close, and odd double quotes."""
    edits, asks = [], []
    for m in re.finditer(r"(?:^|(?<=[\s(\-]))['‘](?=\w)", text):
        if CLIPPED.match(text, m.end()):
            continue
        rest = text[m.end():]
        closers = [c for c in re.finditer(r"['’]", rest)
                   if not (c.start() and rest[c.start() - 1].isalnum()
                           and CONTRACTION.match(rest, c.end()))
                   and not (c.start() and rest[c.start() - 1].isspace())]
        if closers:
            continue
        before = text[:m.start()].rstrip()
        if not before or before[-1] in ".!?:,":      # speech that may run on into the next paragraph
            asks.append((m.start(), "a quote mark opens here and does not close in this paragraph"))
        else:
            edits.append(Edit(m.start(), m.end(), "", "stray quote mark"))
    marks = [m.start() for m in re.finditer('"', text)
             if not re.match(r'(?<=[A-Za-z])"(?:s|t|re|ve|ll)\b', text[m.start():])
             and not _is_apostrophe(text, m.start())]
    if len(marks) % 2:
        asks.append((marks[-1], "a double quote mark here has no partner in this paragraph"))
    return edits, asks


def _is_apostrophe(text, i):
    return bool(i and text[i - 1].isalpha() and re.match(r'"(?:s|t|re|ve|ll)\b', text[i:]))


def _brackets(text):
    stack, extra = [], []
    for m in re.finditer(r"[()]", text):
        if m.group(0) == "(":
            stack.append(m.start())
        elif stack:
            stack.pop()
        elif not re.search(r"(?:^|\s)\w{1,2}$", text[:m.start()]):        # "A)" and "1)" are labels
            extra.append(m.start())
    asks = [(i, "a closing bracket with no opening one") for i in extra]
    if len(stack) != 1:
        return [], asks + [(i, "a bracket that does not close") for i in stack]
    at, body = stack[0], text.rstrip()
    end = re.search(r"[.!?]?$", body).start()
    if extra or re.search(r"[.!?][\"'’”]?\s+[A-Z(]", body[at:end]) or not body[at + 1:end].strip():
        return [], asks + [(at, "a bracket that does not close")]
    return [Edit(end, end, ")", "bracket that did not close")], asks


def _scanning(text, here, all_):
    edits, asks = [], []
    for m in re.finditer(r"[A-Za-z0-9]+", text):
        raw = m.group(0)
        w = raw.lower()
        d = re.fullmatch(r"([a-z]+)([01])([a-z]+)", w)
        if d and len(w) >= 4:
            opts = [a for a in ("o" if d.group(2) == "0" else "li")
                    if all_[d.group(1) + a + d.group(3)] >= 10]
            if len(opts) == 1:
                k = m.start() + len(d.group(1))
                edits.append(Edit(k, k + 1, opts[0], "scanning error, a digit inside a word"))
            continue
        if not w.isalpha() or not raw[1:].islower() or len(w) < 5 or w in REAL_WORDS or all_[w] > 2:
            continue
        for pairs, sure in ((SCANNER_FIX, True), (SCANNER_ASK, False)):
            hits = {(k, a, b) for a, b in pairs for k in _finds(w, a)
                    if all_[w[:k] + b + w[k + len(a):]] >= 10}
            if len(hits) == 1:
                k, a, b = hits.pop()
                s = m.start() + k
                if sure and all_[w] == here[w]:
                    edits.append(Edit(s, s + len(a), b, "scanning error"))
                else:
                    asks.append((m.start(), f"\"{raw}\" may be a scanning error for "
                                            f"\"{w[:k] + b + w[k + len(a):]}\""))
                break
    for m in re.finditer(r"(?<![\w'’.-])([b-hj-z]) ([a-z]{2,})\b", text):   # "f or each bet"
        if all_[m.group(1) + m.group(2)] >= 20:
            edits.append(Edit(m.start(1) + 1, m.start(2), "", "scanning error, a word split in two"))
    for m in re.finditer('"', text):
        if _is_apostrophe(text, m.start()):
            edits.append(Edit(m.start(), m.end(), "'", "scanning error, a quote mark for an apostrophe"))
    return edits, asks


def _finds(w, a):
    return [m.start() for m in re.finditer(f"(?={a})", w)]


def find(text: str, here: collections.Counter, all_: collections.Counter):
    """(edits, asks) for one paragraph of plain text."""
    qe, qa = _quotes(text)
    be, ba = _brackets(text)
    se, sa = _scanning(text, here, all_)
    asks = qa + ba + sa
    for m in re.finditer(r"\b(a|an|the|of|and) \1\b", text, re.I):
        asks.append((m.start(), f"\"{m.group(0)}\" looks like a word typed twice"))
    for m in WORD.finditer(text):
        w = m.group(0).lower()
        if w.isalpha() and len(w) >= 10 and all_[w] == here[w] and w not in CLOSED_IS_RIGHT:
            if any(all_[w[:i]] >= 20 and all_[w[i:]] >= 5 for i in range(4, len(w) - 3)):
                asks.append((m.start(), f"\"{m.group(0)}\" may be two words run together"))
    edits = sorted(set(list(_hyphens(text, here, all_)) + qe + be + se))
    return edits, sorted(set(asks))


def digits(s):
    return re.findall(r"\d+(?:[.,/]\d+)*", s)


def apply(text: str, edits) -> str:
    for e in sorted(edits, reverse=True):
        text = text[:e.start] + e.new + text[e.end:]
    return text


def _around(text, at, end=None):
    a, b = max(0, at - 28), min(len(text), (end or at) + 28)
    return re.sub(r"\s+", " ", text[a:b]).strip()


def _check(old, new, edits):
    """The promise, asked of the result: no figure moved, and no word changed but a scanning error."""
    if not any("digit inside" in e.why for e in edits) and digits(old) != digits(new):
        raise ValueError("a typing-slip fix changed a figure")
    if not any(e.why.startswith("scanning") for e in edits):
        if re.sub(r"\W", "", old) != re.sub(r"\W", "", new):
            raise ValueError("a typing-slip fix changed the author's words")


def read_block(inner: str):
    """(visible text, where each character sits in the markup). A <br> reads as a new line."""
    text, spans = "", []
    for p in PIECE.finditer(inner):
        s = p.group(0)
        if s.startswith("<"):
            s = "\n" if re.match(r"<br\b", s) else ""
        elif s.startswith("&") and len(s) > 1:
            s = html.unescape(s)
        for ch in s:
            text += ch
            spans.append(p.span())
    return text, spans + [(len(inner), len(inner))]


def repair_page(body: str, folder: str, this_file: str):
    """(body, fixed, asked). Works on the visible words and leaves every tag where it was."""
    books = corpus(folder)
    all_ = sum(books.values(), collections.Counter())
    here = books.get(os.path.basename(this_file), collections.Counter())
    fixed, asked = [], []

    def block(m):
        inner = m.group(2)
        if "<table" in inner:
            return m.group(0)
        text, spans = read_block(inner)
        flat = text.replace("\n", " ")
        edits, asks = find(flat, here, all_)
        _check(flat, apply(flat, edits), edits)
        asked.extend(f"{why}: \"…{_around(flat, at)}…\"" for at, why in asks)
        for e in edits:
            new = apply(flat, [e])
            fixed.append(f"{e.why}: \"…{_around(flat, e.start, e.end)}…\" is now "
                         f"\"…{_around(new, e.start, e.start + len(e.new))}…\"")
        out = inner
        for e in sorted(edits, reverse=True):
            # an insertion goes straight after the character before it, inside any tag that wraps it
            a = spans[e.start][0] if e.end > e.start else (spans[e.start - 1][1] if e.start else 0)
            b = spans[e.end - 1][1] if e.end > e.start else a
            out = out[:a] + html.escape(e.new, quote=False) + out[b:]
        return m.group(0).replace(inner, out, 1) if edits else m.group(0)

    out = BLOCK.sub(block, body)
    seen, once = set(), []
    for a in asked:                          # the same odd word is listed once, not every time
        k = a.split(':')[0]
        if not (k.startswith('"') and k in seen):
            once.append(a)
        seen.add(k)
    return out, fixed, once


PARA = re.compile(r"<p\b([^>]*)>((?:(?!</?p\b).)*)</p>", re.S)
TEASER = re.compile(r"\W*next month(?: in (?:the )?ppm)?\s*[:.]", re.I)
BETWEEN = re.compile(r"(?:\s|<!--.*?-->|<img\b[^>]*>)*", re.S)


def _plain(inner: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<!--.*?-->|<[^>]+>", "", inner, flags=re.S))).strip()


def _halves(a: str, b: str) -> bool:
    """One sentence in two paragraphs: the first starts like a sentence and stops in mid-air, the second
    carries on in small letters and finishes it. A list of short lines does not look like that."""
    return bool(re.match(r"[\"'“‘(]*[A-Z0-9$]", a) and re.search(r"[A-Za-z0-9,]$", a)
                and re.match(r"[a-z]", b) and re.search(r"[.!?][\"'’”)]*$", b))


def tidy_page(body: str):
    """(body, joined, dropped, asked): halves of one sentence joined, the "NEXT MONTH:" line left out."""
    joined, dropped, asked = [], [], []

    def teaser(m):
        text = _plain(m.group(2))
        if TEASER.match(text):
            dropped.append(text)
            return "\0"
        if re.match(r"\W*next month\b", text, re.I):
            asked.append(f"starts with \"next month\" but reads as part of the article: \"{text[:70]}…\"")
        return m.group(0)

    body = PARA.sub(teaser, body)
    while re.search(r"<div\b[^>]*>\s*\0\s*</div>", body):          # a box that held nothing else goes with it
        body = re.sub(r"<div\b[^>]*>\s*\0\s*</div>", "\0", body)
    body = re.sub(r"\0\s*", "", body)

    at = 0
    while a := PARA.search(body, at):
        at = a.end()
        b = PARA.search(body, at)
        if not b:
            break
        one, two = _plain(a.group(2)), _plain(b.group(2))
        if not _halves(one, two):
            continue
        gap = body[a.end():b.start()]
        note = f"\"…{one[-45:]}\" + \"{two[:45]}{'…' if len(two) > 45 else ''}\""
        if not BETWEEN.fullmatch(gap) or b.group(1) != a.group(1):
            asked.append(f"one sentence may be in two pieces: {note}")
            continue
        joined.append(note)
        # a picture that stood between the halves goes after the whole sentence
        body = (body[:a.start()] + f"<p{a.group(1)}>{a.group(2).rstrip()} {b.group(2).lstrip()}</p>"
                + (gap.rstrip() if gap.strip() else "") + body[b.end():])
    return body, joined, dropped, asked


def report(fixed, asked, joined=(), dropped=()) -> str:
    lines = []
    if joined:
        lines += [f"BROKEN SENTENCES JOINED: {len(joined)}"] + [f"  - {x}" for x in joined]
    if dropped:
        lines += [f"MAGAZINE \"NEXT MONTH\" LINES LEFT OUT: {len(dropped)}"] + [f"  - {x}" for x in dropped]
    lines += [f"TYPING SLIPS FIXED IN THE E-BOOK: {len(fixed)}"] + [f"  - {x}" for x in fixed]
    lines += [f"LOOKED ODD, NOT CHANGED: {len(asked)}"] + [f"  - {x}" for x in asked]
    return "\n".join(lines)
