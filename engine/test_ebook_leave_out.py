#!/usr/bin/env python3
"""A52: "Leave out:" lines come out of the e-book too, a table never splits, and a ruled change is exact.

The finished PDF is what is asked. Control first: a page with the lines still on it, and the old table style,
must both be STOPPED by build_ebook.py. The words below are EP75's and EP76's own notes and paragraphs.
"""
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SK = HERE.parent / ".claude/skills/pp-episode-production"
sys.path[:0] = [str(HERE), str(SK / "scripts")]
sys.stdout.reconfigure(encoding="utf-8")
import ebook_edits as ee                                                 # noqa: E402
import episode_rulings as er                                             # noqa: E402

bad = []


def check(ok, what, got=""):
    print(("  ok   " if ok else "  FAIL ") + what + ("" if ok else f"   GOT {got}"))
    if not ok:
        bad.append(what)


def raises(fn, words):
    try:
        fn()
    except ee.EditError as e:
        return words in str(e)
    return False


FLOT = ('In the cases of Flotilla and Vo Rogue, for example, both ran roughly the same adjusted time (Vo Rogue carried 1.5 kg '
        'extra weight). The faster the time, the better the speed rating. The ratings shown take the highest speed value as 100 '
        'and then for each 0.1s slower, two points are taken off.')
HOPE = ('I hope these systems will give your betting a bit of an excitement boost. They all take into consideration the '
        '"course specialist" impact value.')
FOUND = ("I've found a few systems that I want to share with you. They have been performing well, and my feeling is that "
         "they'll stand the test of time.")
PAR = "Special par tables, which we have published previously in P.P.M., are especially useful in attacking speed ratings."
ART = [FOUND, FLOT, PAR, HOPE, "1. Back both of them today.", "Click here to read Part 1."]
CAP = f"{er.MARKER_BEGIN}\n\n" + "\n\n".join(ART) + f"\n\n{er.MARKER_END}\n"
NOTES = ('Say it is from 2002.\n'
         'Leave out: "In the cases of Flotilla and Vo Rogue, for example, both ran roughly the same adjusted time (Vo Rogue carried 1.5 kg extra weight)."\n'
         'Leave out: "The ratings shown take the highest speed value as 100 and then for each 0.1s slower, two points are taken off."\n'
         f'Leave out: "{PAR}"\n'
         'Leave out: "They have been performing well, and my feeling is that they\'ll stand the test of time."\n'
         'Leave out: "I hope these systems will give your betting a bit of an excitement boost."\n'
         'Leave out: "Click here to read Part 1"\n')
BODY = (f"<p>{FOUND}</p>\n<p>{FLOT}</p>\n<div class=\"avoid\"><p>{PAR}</p></div>\n<p>{HOPE}</p>\n<ol><li>Back both of them today.</li></ol>")

print("-- the words --")
cuts, problems = er.book_cuts(CAP, NOTES)
check(len(cuts) == 6 and not problems, "every Leave out line is found in the article", (cuts, problems))
out, left, _ = ee.apply(BODY, cuts, [])
check(out == ("<p>I've found a few systems that I want to share with you.</p>\n"
              "<p>The faster the time, the better the speed rating.</p>\n"
              '\n<p>They all take into consideration the "course specialist" impact value.</p>\n'
              "<ol><li>Back both of them today.</li></ol>").replace("\n\n<p>", "\n<p>"),
      "the marked sentences go, and the unmarked ones beside them stay", out)
check(sum("was not on the page" in x for x in left) == 1, "a line that was never on the page is said to be so", left)
whole = er.book_cuts(CAP, 'Leave out: "In the cases of Flotilla and Vo Rogue"')[0]
check(whole == [(FLOT, True)], "the first words of a paragraph still name the whole paragraph", whole)
check(er.book_cuts(CAP, 'Leave out: "words that are in no paragraph"')[1] != [], "a line that matches nothing is a problem, not a silence")
check(er.book_cuts(CAP, "")[0] == [] and ee.apply(BODY, [], [])[0] == BODY, "no notes, no change")
got = ee.apply("<p>He <b>won</b> &amp; left. It <b>rained all</b> day. Good.</p>", [("It rained all day.", False)], [])[0]
check(got == "<p>He <b>won</b> &amp; left. <b></b>Good.</p>", "a cut across bold leaves every tag closed", got)
check(raises(lambda: ee.apply("<p>One two three.</p><p>One two three.</p>", [("One two three.", True)], []), "2 times"),
      "words on the page twice are a stop, not a guess")
check(raises(lambda: ee.apply("<p>One two</p><p>three four.</p>", [("One two three four.", True)], []), "could not be taken"),
      "words the page prints in another shape are a stop, not a pass")

print("-- a ruled change --")
C = {"find": "about 7.5 lengths", "replace": "between seven & eight lengths", "ruled": "Jodie, 29 Dec 2026"}
got = ee.apply("<p>beat him by about\n7.5 lengths at &lt;set&gt; weights</p>", [], [C])[0]
check(got == "<p>beat him by between seven &amp; eight lengths at &lt;set&gt; weights</p>", "the exact words change and nothing else", got)
check(raises(lambda: ee.apply("<p>by 7.5 lengths</p>", [], [C]), "0 times"), "a change that finds nothing is a stop")
check(raises(lambda: ee.apply("<p>about 7.5 lengths</p>", [], [{**C, "ruled": ""}]), "who decided"), "a change with nobody's name on it is refused")

print("-- a picture whose card quotes a rule several systems share (EP75) --")
import author_ebook as ae                                                # noqa: E402
RULE = "If three or more qualifiers, pass the race."
ART2 = ["1. Tick off any runner which has won.", f"2. {RULE}", "1. Consider only last-start winners.", f"2. {RULE}"]
EP2 = {"figures": [{"n": 3, "card": "C3"}], "cards": [{"id": "C3", "trace": {"a": RULE}}]}
ITEMS = [("", []), ("", [3]), ("", []), ("", [])]


def placed(decided):
    try:
        return ae.check_figure_placement(EP2, ART2, ITEMS, [3], decided)
    except ae.Halt as e:
        return f"HALT {e}"


check("is a tie" in placed(None), "CONTROL: with nothing decided it still stops", placed(None))
check("figure 3->list 1, item 2" in placed({"3": [1, 2]}), "the decision settles it", placed({"3": [1, 2]}))
check("is a tie" in placed({"3": [2, 1]}), "a place the card does not quote settles nothing", placed({"3": [2, 1]}))
check("but sits in" in placed({"3": [2, 2]}), "and the picture must really sit where it was decided", placed({"3": [2, 2]}))

print("-- the finished PDF --")
TPL = (SK / "assets/ebook-template.html").read_text(encoding="utf-8")
STYLE = re.search(r"<style>.*?</style>", TPL, re.S).group(0)
OLD = STYLE.replace("page-break-inside:avoid; break-inside:avoid; }", "page-break-inside:auto; }")
check(OLD != STYLE, "the old table style can be put back for the control")


def table(rows):
    cls = "chart long" if rows > 30 else "chart"
    return f'<table class="{cls}">' + "<tr><th>Time</th><th>Rating</th></tr>" + "".join(
        f"<tr><td>row {i}</td><td>{i}</td></tr>" for i in range(1, rows)) + "</table>"


def build(style, inner):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        d = pathlib.Path(t)
        for f in ("ebook-logo-white.png",):
            (d / f).write_bytes((SK / "assets" / f).read_bytes())
        (d / "b.html").write_text(f'<html><head><meta charset="utf-8">{style}</head><body><p>cover</p><div class="pagebreak"></div>{inner}</body></html>', encoding="utf-8")
        r = subprocess.run([sys.executable, str(SK / "scripts/build_ebook.py"), str(d / "b.html"), str(d / "b.pdf")],
                           capture_output=True, text=True, encoding="utf-8")
        import fitz
        pages = [p.get_text() for p in fitz.open(str(d / "b.pdf"))]
        return r.returncode, r.stdout, pages


fill = "<p>Filler line of the article for the page.</p>" * 19 + "<p>Here is the example:</p>"
for rows in (8, 45):
    code, said, _ = build(OLD, fill + table(rows))
    check(code == 1 and "a table is split across pages" in said, f"CONTROL: {rows} rows in the old style split, and the book is stopped", said[-400:])
    _, said, pages = build(STYLE, fill + table(rows))
    on = [i for i, p in enumerate(pages) if re.search(r"\brow \d+", p)]
    check("a table is split" not in said and len(on) == 1 and "Rating" in pages[on[0]] and "Here is the example" in pages[on[0]],
          f"{rows} rows: heading, rows and the line that introduces them share one page", on)
_, said, _ = build(STYLE, ee.mark(cuts) + BODY)
check(said.count("still in the book") == 5, "CONTROL: a PDF that still prints the left out lines is stopped, one message each", said[-900:])
_, said, _ = build(STYLE, ee.mark(cuts) + out)
check("still in the book" not in said, "and the cut page passes", said[-400:])

print("-- the engine hands the notes over --")
import ast                                                               # noqa: E402
import providers                                                         # noqa: E402
with tempfile.TemporaryDirectory() as t:
    d = pathlib.Path(t)
    (d / "docs").mkdir()
    providers.hand_over_script_notes(d, {"script_notes": NOTES})
    check(ee.for_episode(str(d / "docs"), CAP)[0] == cuts, "what the board holds is what the book leaves out")
    providers.hand_over_script_notes(d, {"script_notes": None})
    check(ee.for_episode(str(d / "docs"), CAP)[0] == [], "notes taken off the board are not kept from last time")
fn = next(n for n in ast.walk(ast.parse((HERE / "providers.py").read_text(encoding="utf-8")))
          if isinstance(n, ast.ClassDef) and n.name == "RealProvider")
fn = next(n for n in fn.body if isinstance(n, ast.FunctionDef) and n.name == "build_ebook")
calls = [(n.lineno, n.func.id) for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
order = [name for _, name in sorted(calls) if name in ("hand_over_script_notes", "author_missing_ebook")]
check(order == ["hand_over_script_notes", "author_missing_ebook"], "and it does so before the page is written", order)

print(f"\n{'ALL GREEN' if not bad else str(len(bad)) + ' FAILED'}")
sys.exit(1 if bad else 0)
