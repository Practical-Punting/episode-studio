#!/usr/bin/env python3
"""A36 and A37: the e-book is headed with the board title, and clear typing slips are fixed.

The finished PDF is what is asked, not the page source. Control first: the book as EP72 printed it
("LAST START CLUES (Part 3)") must be STOPPED.
"""
import collections
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
S = HERE.parent / ".claude/skills/pp-episode-production/scripts"
sys.path[:0] = [str(HERE), str(S)]
sys.stdout.reconfigure(encoding="utf-8")
import article_slips as sl                                               # noqa: E402
import ebook_heading as eh                                               # noqa: E402

bad = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        bad.append(what)


def raises(fn, *words):
    try:
        fn()
    except Exception as e:                                               # noqa: BLE001
        return all(w in str(e) for w in words)
    return False


# ── the heading ──
check(eh.book_heading("Profit Hunt (Part 3)") == "PROFIT HUNT (Part 3)", "EP72's title makes PROFIT HUNT (Part 3)")
check(eh.book_heading("Profit Hunt (Part 4)") == "PROFIT HUNT (Part 4)", "EP73's title makes PROFIT HUNT (Part 4)")
check(eh.book_heading("Profit Hunt Part 4: Days Off") == "PROFIT HUNT (Part 4)", "a title that carries its line gives the same heading")
check(eh.book_heading("Beat The Bookies") == "BEAT THE BOOKIES", "a title with no part")
check(raises(lambda: eh.book_heading(" "), "no title"), "no board title is a stop, not a blank heading")
check([eh.applies(n, f) for n, f in ((72, None), (73, None), (73, "two-way"), (None, None))]
      == [False, True, False, False], "single-presenter horse episodes from EP73 only")

OLD = "'DAYS OFF' ANGLE FINDS WINNERS (Part 4)"
body = f'<!-- note -->\n<h1 class="section">{OLD}</h1>\n<p>Text.</p>\n<h1 class="section">SECOND</h1>'
out = eh.set_heading(body, "PROFIT HUNT (Part 4)", [OLD])
check("DAYS OFF" not in out and out.count("PROFIT HUNT (Part 4)") == 1 and "SECOND" in out,
      "EP73's old headline is replaced and the article's own section heading stays")
out = eh.set_heading('<h1 class="section">SECOND</h1><p>x</p>', "PROFIT HUNT (Part 4)", [OLD])
check(out.index("PROFIT HUNT") < out.index("SECOND"), "with no headline in the body the board heading goes on top")
check(raises(lambda: eh.set_heading(body + f"<p><b>{OLD}</b></p>", "PROFIT HUNT (Part 4)", [OLD]), "old headline"),
      "the old headline printed a second time as a bold line is a stop")
check(eh.words(eh.H1.search(eh.for_the_check(out, "PROFIT HUNT (Part 4)", OLD)).group(1)) == eh.words(OLD),
      "a writer who already set the board heading still passes the fidelity gate")

# ── the slips ──
ALL = collections.Counter({"last-start": 18, "laststart": 2, "horse-racing": 8, "horseracing": 6, "for": 900,
                           "turned": 40, "modern": 20, "each-way": 24, "eachway": 36, "first": 300, "winner": 200,
                           "prize-money": 50, "prizemoney": 1, "corners": 50, "check": 40, "cheek": 1, "falling": 30, "failing": 1})
HERE_C = collections.Counter({"last-start": 5, "laststart": 2})


def fixed(t):
    return sl.apply(t, sl.find(t, HERE_C, ALL)[0])


for a, b in (
        ("a laststart winner", "a last-start winner"),
        ("up the 'positive aspects to each horse's formlines.", "up the positive aspects to each horse's formlines."),
        ("win (9 per 100 or 1 every 1.4 meetings (8-race cards).", "win (9 per 100 or 1 every 1.4 meetings (8-race cards))."),
        ("There is f or each bettor", "There is for each bettor"),
        ('While it"s true', "While it's true"),
        ("he tumed for home", "he turned for home"),
        ("the f1rst winner", "the first winner")):
    check(fixed(a) == b, f"fixed: {a!r}")
for t in ("back 'em in the '90s", "tipsters' polls and 8 years' racing", "he said 'over round' twice", "horseracing and eachway bets",
          "prizemoney of $5,000", "all comers welcome", "failing to stay", "a cheek pad", "(a) first", "A) They don't", "1) first",
          "He bet (or so he said. Then he left the track.", "faith in him. 'I always assumed he would win", "paid 11/2 (5 to 1) at 2.40",
          "that that horse", "a a pattern", "R1 at 1200m on 14.8.93"):
    check(fixed(t) == t, f"left alone: {t!r}")
check(any("typed twice" in w for _, w in sl.find("of a a pattern", HERE_C, ALL)[1]), "a doubled word is listed, not changed")
check(raises(lambda: sl._check("pays 5.2", "pays 52", []), "figure"), "a fix that moved a figure is refused")
check(raises(lambda: sl._check("the winner", "the winners", [sl.Edit(0, 0, "", "missing hyphen")]), "words"),
      "a fix that changed a word is refused")
with tempfile.TemporaryDirectory() as t:
    f = pathlib.Path(t) / "EP01-source-article-x.md"
    f.write_text(f"{sl.BEGIN}\n" + "last-start laststart " * 1 + "last-start " * 11 + f"\n{sl.END}", encoding="utf-8")
    pg, fx, _ = sl.repair_page("<p>A <b>laststart</b> win &amp; a laststart loss</p><table><tr><td>laststart</td></tr></table>", t, str(f))
    check(pg == "<p>A <b>last-start</b> win &amp; a last-start loss</p><table><tr><td>laststart</td></tr></table>" and len(fx) == 2,
          "tags and entities survive, the table is untouched, and each fix is listed")

# ── broken sentences joined, and the magazine's NEXT MONTH line left out (A47) ──
a, b = "<p>It will often provide a pointer one way or the</p>", "<p>other.</p>"
WHOLE = "<p>It will often provide a pointer one way or the other.</p>"
for what, page, want, n in (
        ("EP74's broken sentence is one again", f"{a}\n\n{b}\n<p>Next.</p>", f"{WHOLE}\n<p>Next.</p>", (1, 0, 0)),
        ("a picture between the halves goes after them", f'{a}\n<img src="f.png">\n{b}', f'{WHOLE}\n<img src="f.png">', (1, 0, 0)),
        ("three pieces are not guessed at", "<p>Of the</p>\n<p>horses that</p>\n<p>won.</p>", "<p>Of the</p>\n<p>horses that</p>\n<p>won.</p>", (0, 0, 0)),
        ("a list of short lines stays a list", "<p>Look at</p><p>weight</p><p>distance</p><p>barrier.</p>",
         "<p>Look at</p><p>weight</p><p>distance</p><p>barrier.</p>", (0, 0, 0)),
        ("two whole paragraphs stay two", "<p>He won.</p><p>eBay sells it.</p>", "<p>He won.</p><p>eBay sells it.</p>", (0, 0, 0)),
        ("halves in different boxes are listed, not joined", f'<div class="avoid">{a}</div>{b}', f'<div class="avoid">{a}</div>{b}', (0, 0, 1)),
        ("EP74's NEXT MONTH line goes", "<p>End.</p>\n<p>NEXT MONTH: The course specialists.</p>", "<p>End.</p>\n", (0, 1, 0)),
        ("and its empty box, and EP53's and EP70's ways of writing it",
         '<p>End.</p><div class="tip"><p><b>NEXT MONTH IN PPM:</b> More.</p></div><p>NEXT MONTH. How?</p>', "<p>End.</p>", (0, 2, 0)),
        ("a sentence of the article that begins Next month stays, and is listed",
         "<p>Next month, in the final article, I'll tell you.</p>", "<p>Next month, in the final article, I'll tell you.</p>", (0, 0, 1))):
    got, *lists = sl.tidy_page(page)
    check(got == want and tuple(map(len, lists)) == n, what + ("" if got == want else f"   GOT {got}"))

# ── the engine, and a real finished PDF ──
import providers                                                         # noqa: E402
EP = {"ep_number": 73, "format": None, "title": "Profit Hunt (Part 3)"}
check(raises(lambda: providers.assert_ebook_heading("x.pdf", {**EP, "title": ""}), "type the title"), "an empty board title is a plain flag")
SRC = pathlib.Path(r"G:\My Drive\PP Videos")
from ep_paths import episode_dir                                          # noqa: E402
EP72 = episode_dir(72, SRC)                    # by number: the folder is renamed once it is published
if not (EP72 / "ebook/body.html").is_file():
    print("  skip  the finished-PDF half needs EP72's files on the Drive")
else:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        root = pathlib.Path(t)
        d = root / EP72.name
        shutil.copytree(EP72 / "ebook", d / "ebook", ignore=shutil.ignore_patterns("cover-src", "desktop.ini", "*-source.html"))
        (d / "docs").mkdir()
        (root / "docs").mkdir()
        shutil.copy(EP72 / "docs/episode.json", d / "docs")
        for c in (SRC / "docs").glob("EP7*-source-article-*.md"):
            shutil.copy(c, root / "docs")

        def book(*extra):
            r = subprocess.run([sys.executable, str(S / "author_ebook.py"), str(d / "docs/episode.json"), str(d / "ebook"), *extra],
                               capture_output=True, text=True, encoding="utf-8")
            if r.returncode:
                raise SystemExit(r.stderr)
            pdf = d / f"out{len(extra)}.pdf"
            b = subprocess.run([sys.executable, str(S / "build_ebook.py"), str(d / "ebook/PP-EP72-ebook-source.html"), str(pdf)],
                               capture_output=True, text=True, encoding="utf-8")
            if not pdf.is_file():
                raise SystemExit(b.stdout + b.stderr)
            return pdf, r.stdout
        before = (d / "ebook/body.html").read_bytes()
        old, _ = book()
        check(eh.pdf_heading(old) == "LAST START CLUES (Part 3)", "CONTROL: EP72 as it was printed is headed with the old headline")
        check(raises(lambda: providers.assert_ebook_heading(old, EP), "has not been published", "PROFIT HUNT (Part 3)"), "CONTROL: and that book is stopped")
        new, said = book("--title", "Profit Hunt (Part 3)")
        got = eh.pdf_heading(new)
        check(got == "PROFIT HUNT (Part 3)", f"EP72's finished PDF now reads: {got}")
        check("PROFIT HUNT" in providers.assert_ebook_heading(new, EP), "and the engine's check passes it")
        import fitz
        words = " ".join(" ".join(p.get_text() for p in fitz.open(new)).split())
        was = " ".join(" ".join(p.get_text() for p in fitz.open(old)).split())
        check("laststart" not in words and "laststart" in was and "cards))." in words and "the positive aspects" in words,
              "EP72's hyphens, bracket and stray quote mark are fixed in the finished PDF")
        tease = was[was.index("NEXT MONTH"):]
        tease = tease[:tease.index("layoff?") + 7]
        check("NEXT MONTH" not in words and "MAGAZINE" in said, "EP72's NEXT MONTH line is off the page, and listed")
        check(sl.digits(words) == sl.digits(was.replace(tease, "")), f"every other figure of the book's {len(sl.digits(was))} is the same")
        check("TYPING SLIPS FIXED IN THE E-BOOK: 4" in said and (d / "ebook/typing-slips.txt").is_file(), "all four are listed in the report")
        check(before == (d / "ebook/body.html").read_bytes(), "the body file is untouched")
        print(said[said.index("TYPING"):])

print(f"\n{'ALL GREEN' if not bad else str(len(bad)) + ' FAILED'}")
sys.exit(1 if bad else 0)
