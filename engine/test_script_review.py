#!/usr/bin/env python3
"""script_review.py with a pretend reader. Free, and no session is started.

    python -X utf8 engine/test_script_review.py

The real reader was proved on 28 Dec 2026 on copies of approved scripts and on broken ones; the
results are in PP-RULINGS A35.
"""
import contextlib
import io
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import script_review as R         # noqa: E402

for s in (sys.stdout, sys.stderr):
    s.reconfigure(encoding="utf-8", errors="replace")
bad = []


def ok(what, cond, got=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {what}" + ("" if cond else f"\n       got: {str(got)[:500]}"))
    if not cond:
        bad.append(what)


MID = R.sf.midroll_pool()["L3"]
ART = """# T

---- ARTICLE TEXT BEGINS ----

A TEST

The favourite wins 30 per cent of races. That is about three in ten, says Mr Smith.

But the second favourite wins only 20 per cent of the time, and few punters know it.

| PLACE | WINS |
|---|---|
| 1st | 30 |

Losing runs of eight are common on wet tracks. They end, but never when you would like them to.

NEXT MONTH: We look at barriers and how they change the odds in short races.

---- ARTICLE TEXT ENDS ----
"""
EP = {"ep_number": 72, "format": "single", "title": "A Test", "hook": "Favourites lose more than they win.",
      "byline": "Thirty in a hundred", "script_notes": 'Say who wrote it.\nLeave out: "NEXT MONTH: We look at barriers"'}
GOOD = f"""Favourites lose more than they win.

The favourite wins thirty per cent of races. That is about three in ten, says Mister Smith.

But the second favourite wins only twenty per cent of the time, and few punters know it.

{MID}

Losing runs of eight are common on wet tracks. They end, but never when you would like them to.

And remember — never bet more than you can afford to lose.

That's me for now. Look after yourself, and I'll see you soon."""


def faults(change=lambda t: t, ep=EP, **k):
    return R.exact(change(GOOD), ART, ep, **k)


print("what Python settles by itself")
ok("a good script has no faults", faults() == [], faults())
for what, change, word in (
        ("a number the article never gives", lambda t: t.replace("thirty per", "forty per"), "forty"),
        ("a missing hook", lambda t: t.split("\n\n", 1)[1], "hook"),
        ("a line the notes leave out", lambda t: t + "\n\nNext month we look at barriers and how they change the odds.", "leave out"),
        ("a bookmaker", lambda t: t.replace("few punters", "few Sportsbet punters"), "Sportsbet"),
        ("a name never used", lambda t: t.replace("Mister Smith", "Mark Merrick"), "Mark Merrick"),
        ("a name the article has not got", lambda t: t.replace("says Mister Smith", "says Mister Jones"), "Jones"),
        ("a tax", lambda t: t.replace("wet tracks.", "wet tracks after tax."), "tax"),
        ("the safety line gone", lambda t: t.replace("never bet more than you can afford to lose", "be careful"), "afford"),
        ("the like and subscribe line reworded", lambda t: t.replace(MID, MID + " Smash it.").replace(MID, MID.replace("like", "thumbs up", 1)), "subscribe"),
        ("the like and subscribe line twice", lambda t: t + "\n\n" + MID, "subscribe"),
        ("a paragraph said twice", lambda t: t.replace("\n\nAnd remember", "\n\nThe favourite wins thirty per cent of races. That is about three in ten, says Mister Smith.\n\nAnd remember"), "again"),
        ("a figure in digits", lambda t: t.replace("thirty per", "30 per"), "30"),
        ("a web address", lambda t: t.replace("I'll see you soon", "see practicalpunting.com.au"), ".com"),
        ("a symbol", lambda t: t.replace("three in ten", "three/ten"), "/"),
        ("a leftover note", lambda t: t.replace("Losing runs", "NOTE: check this\n\nLosing runs"), "leftover")):
    f = faults(change)
    ok(what, any(word.lower() in x.lower() for x in f), f)
ok("the wrong approved line for this episode", any("L5" in f for f in faults(pool_id="L5")))
ok("an episode with no hook", any("no hook" in f for f in faults(ep={**EP, "hook": ""})))

print("lining the two up")
L = R.line_up(GOOD, ART, EP)
ok("the approved wording is not handed to the reader to judge",
   {x["script"] for x in L["already_approved_word_for_word"]} >= {EP["hook"]} and
   not any("afford" in x["script"] or "ubscribe" in x["script"] for x in L["script_differences"]))
ok("a table row is always asked about", any(x["article"].startswith("| 1st") for x in L["article_differences"]))
ok("a line the notes cut is not asked for", not any("NEXT MONTH" in x["article"] for x in L["article_differences"]))
L2 = R.line_up(GOOD.replace(" That is about three in ten, says Mister Smith.", ""), ART, EP)
ok("a skipped point is asked about", any("three in ten" in x["article"] for x in L2["article_differences"]))
ps = GOOD.split("\n\n")
L3 = R.line_up("\n\n".join([ps[0], ps[4], ps[1], ps[2], ps[3], *ps[5:]]), ART, EP)
ok("points out of order are asked about", L3["said_out_of_order"] and not L["said_out_of_order"], L3["said_out_of_order"])

print("the answers")


def answers(lined, **k):
    return {"article": [{"id": x["id"], "verdict": "said"} for x in lined["article_differences"]],
            "script": [{"id": x["id"], "verdict": "article"} for x in lined["script_differences"]],
            "order": [{"id": i, "ok": True} for i in lined["said_out_of_order"]],
            "sums": [], "notes": [{"note": 1, "followed": True}, {"note": 2, "followed": True}],
            "old_figures": {"ok": True}, "article_problems": [], "faults": [], **k}


def weigh(lined=L, **k):
    try:
        return R.weigh(answers(lined, **k), lined, EP)
    except Exception as e:                                             # noqa: BLE001
        return e


ok("all answered and all good is a pass", weigh()["faults"] == [])
for k in ("article", "script", "notes", "sums", "old_figures", "article_problems", "faults"):
    ok(f"no answer about {k} is a stop, not a pass", isinstance(weigh(**{k: None}), R.ReviewStopped), weigh(**{k: None}))
ok("no answer about the order is a stop", isinstance(weigh(L3, order=[]), R.ReviewStopped))
ok("one line left out is a stop", isinstance(weigh(article=answers(L)["article"][1:]), R.ReviewStopped))
ok("a made-up verdict is a stop", isinstance(weigh(script=[{"id": x["id"], "verdict": "fine"} for x in L["script_differences"]]), R.ReviewStopped))
ok("a bad verdict is a fault even if the reader forgot to list it",
   weigh(article=[{"id": x["id"], "verdict": "missing"} for x in L["article_differences"]])["faults"])
ok("a note not followed is a fault", weigh(notes=[{"note": 1, "followed": False}, {"note": 2, "followed": True}])["faults"])
ok("a sum is done again here", "150" in weigh(sums=[{"says": "x", "working": "1*5*5*6", "script_answer": 200}])["faults"][0])
ok("a rounded one is fine", weigh(sums=[{"says": "x", "working": "100*62/300", "script_answer": 20}])["faults"] == [])
ok("a sum that is not a sum is a stop", isinstance(weigh(sums=[{"says": "x", "working": "open('x')", "script_answer": 1}]), R.ReviewStopped))

print("check, fix, check again")
WRONG = GOOD.replace("three in ten", "four in ten")


def reader(script, article, ep):
    return {"faults": ["it says four in ten"] if "four in ten" in script else [], "article_problems": []}


def run(script=WRONG, reader=reader, fixer=lambda s, *a: s.replace("four in ten", "three in ten"), ep=EP):
    said = []
    R.cant_be_said = lambda s: []
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return R.run(script, ART, ep, say=said.append, reader=reader, fixer=fixer), said
    except Exception as e:                                             # noqa: BLE001
        return e, said


r, said = run()
ok("a fault is fixed and looked at afresh", isinstance(r, dict) and r["script"] == GOOD and r["tries"] == 1, r)
ok("the board is told", said == ["Checking the script", "Correcting the script, try 1 of 3",
                                 "Checking the corrected script"], said)
ok("it is recorded as checked automatically, with what was checked",
   r["record"]["status"] == "checked automatically" and len(r["record"]["checked"]) > 8
   and "approv" not in str(r["record"]).lower(), r["record"])
goes = []
r, _ = run(fixer=lambda s, *a: goes.append(1) or s.replace("Smith", "Smith" + "."))
ok("three tries, then it stops", isinstance(r, R.ScriptNotRight) and len(goes) == 3, (r, goes))
r, _ = run(fixer=lambda s, *a: "Something else entirely.\n\n" * 9)
ok("a fix that rewrites the script is thrown away", isinstance(r, R.ScriptNotRight), r)
r, _ = run(fixer=None)
ok("her own edited script is never rewritten", isinstance(r, R.ScriptNotRight) and r.why == "hers", r)
n = [0]


def dies(times):
    def f(*a):
        n[0] += 1
        if n[0] <= times:
            raise R.ReviewStopped("no answer")
        return reader(*a)
    n[0] = 0
    return f


ok("one crash is tried again", isinstance(run(GOOD, dies(1))[0], dict))
ok("two in a row stop", isinstance(run(GOOD, dies(2))[0], R.ReviewStopped))
r, _ = run(GOOD, lambda *a: {"faults": [], "article_problems": ["it says 3 and then 4"]})
ok("a mistake in the article stops at once, with nothing changed",
   isinstance(r, R.ScriptNotRight) and r.why == "article", r)
for why in ("tries", "article", "hers"):
    t = R.not_right_text(R.ScriptNotRight(["“ten” should be “two”"], why))
    ok(f"the message for {why} shows the line and one thing to do",
       "“ten” should be" in t and t.count("The one thing to do") == 1 and "HeyGen" in t, t)

print(f"\n{'ALL PASS' if not bad else str(len(bad)) + ' FAILED: ' + '; '.join(bad)}")
raise SystemExit(1 if bad else 0)
