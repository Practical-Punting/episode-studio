#!/usr/bin/env python3
"""test_spoken_grammar.py — the two-way writer's grammar (Jodie via Cowork, 23 Dec 2026, EP66).

    python engine/test_spoken_grammar.py

Cowork read EP66's script on the board and heard: "a one dollars unit", "a twenty dollars
outlay", "for one dollars units", "for one dollars usually costing" (comma lost), "ninety
dollars or forty five dollars" (comma lost), "pages eighteen to nineteen" (the article's
18/19), and "AB/AB/Field" (an avatar says "slash"). Fixed at the cause — the number-to-words
fold — not in EP66. This proves each case, the controls that must NOT change, that the
default reading (the gate's, the render alignment's) is untouched but for the kept comma,
that the gate accepts what the writer now says, and that EP49-EP59 keep their reading.
"""
from __future__ import annotations

import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import script_fidelity as sf   # noqa: E402
import twoway_split as ts      # noqa: E402

FAILS: list[str] = []


def check(label, ok, detail=""):
    print(("  PASS  " if ok else "  FAIL  ") + label + (f"   [{detail}]" if not ok else ""))
    if not ok:
        FAILS.append(label)


def say(text, grammar=True):
    try:
        return ts.spoken(text, grammar)
    except TypeError:                       # the old code has no switch: its one reading
        return ts.spoken(text)


print("-- 1. Cowork's cases (EP66), the writer's reading --")
CASES = [
    ("a punter can also outlay AB/AB/Field for $1, usually costing between $20 and $30.",
     "a punter can also outlay AB, AB, Field for one dollar, usually costing between twenty "
     "dollars and thirty dollars."),
    ("A pay of $90 may look good as a $1 unit, but viewed as the result of a $20 outlay,",
     "A pay of ninety dollars may look good as a one dollar unit, but viewed as the result of "
     "a twenty dollar outlay,"),
    ("this will cost you only $12 for $1 units, or $6 (same price as a three-runner box)",
     "this will cost you only twelve dollars for one dollar units, or six dollars (same price "
     "as a three-runner box)"),
    ("The bet costs $90, or $45 for half-units,",
     "The bet costs ninety dollars, or forty-five dollars for half-units,"),
    ("On pages 18/19 of this issue of PPM,", "On pages eighteen and nineteen of this issue of PPM,"),
    ("I have always liked the AB/Field bet", "I have always liked the AB, Field bet"),
    ("that the AB/AB/ Field comes into play.", "that the AB, AB, Field comes into play."),
    ("An AB/AB/Field bet into 20 runners will cost the punter $36.",
     "An AB, AB, Field bet into twenty runners will cost the punter thirty-six dollars."),
]
for src, want in CASES:
    got = say(src)
    check(f"{src[:58]!r}", got == want, f"got {got!r}")

print("\n-- 2. controls: the plural stays where it is the right word --")
CONTROLS = [
    ("the $5 is divided", "the five dollars is divided"),
    ("the $100 invested", "the one hundred dollars invested"),
    ("bet $5 eachway", "bet five dollars eachway"),
    ("between $20 and $30", "between twenty dollars and thirty dollars"),
    ("he won $20 yesterday", "he won twenty dollars yesterday"),
    ("a $20 or $30 bet", "a twenty dollars or thirty dollars bet"),
    ("only $44 and the dividend", "only forty-four dollars and the dividend"),
    ("more than $3,140 on the tote.", "more than three thousand one hundred and forty dollars on the tote."),
    ("a pay of $4.50 might", "a pay of four dollars fifty might"),
]
for src, want in CONTROLS:
    got = say(src)
    check(f"{src!r} stays plural", got == want, f"got {got!r}")
check("ONE dollar with cents is singular: '$1.50' -> 'one dollar fifty'",
      say("costs $1.50 a go") == "costs one dollar fifty a go", say("costs $1.50 a go"))
check("a described amount with cents: 'a $2.50 chance' -> 'a two dollar fifty chance'",
      say("a $2.50 chance") == "a two dollar fifty chance", say("a $2.50 chance"))
check("'$1 million' -> 'one million dollars'", say("a $1 million race") == "a one million dollars race",
      say("a $1 million race"))
check("odds are still odds: '3/1' -> 'three to one', '1/9' -> 'one ninth'",
      say("at 3/1 or 1/9") == "at three to one or one ninth", say("at 3/1 or 1/9"))
check("a slash between numbers NOT after 'page' is still odds",
      say("he was 18/19 on the day") == "he was eighteen to nineteen on the day",
      say("he was 18/19 on the day"))
check("compound numbers are hyphenated: '2,345 runners' -> 'two thousand three hundred and forty-five'",
      say("2,345 runners") == "two thousand three hundred and forty-five runners", say("2,345 runners"))
check("a round ten is not: '20 to 1' -> 'twenty to one', '1990' keeps 'ninety'",
      say("20 to 1 in 1990") == "twenty to one in one thousand nine hundred and ninety",
      say("20 to 1 in 1990"))
check("the hyphen is no word to the gate: norm_words('forty-five') == ['forty', 'five']",
      sf.norm_words("forty-five dollars") == ["forty", "five", "dollars"],
      sf.norm_words("forty-five dollars"))
check("'page 7/8' (singular) -> 'page seven and eight'", say("see page 7/8") == "see page seven and eight",
      say("see page 7/8"))

print("\n-- 3. a slash between words is never said 'slash' --")
for src, want in [("his/her", "his or her"), ("hot/cold", "hot or cold"), ("and/or", "and or"),
                  ("speed/ power/class", "speed, power or class"), ("product/s", "products"),
                  ("Line / Odds", "Line, Odds"),
                  ("LOSER/ PLACEGETTER/ WINNER/ LOSER.", "LOSER, PLACEGETTER, WINNER, LOSER.")]:
    got = say(src)
    check(f"{src!r} -> {want!r}", got == want, f"got {got!r}")
got = say("see example.com/page for more")
check("CONTROL: a web address is not turned into a list", "example.com/page" in got, got)
# (`3/1s` reads "three/one seconds" in the OLD fold too — a separate, pre-existing finding,
# EP48 only. The point here is that the word-slash rule leaves digits exactly alone.)
check("CONTROL: '3/1s' (digits) is left exactly as the old reading has it",
      say("two 3/1s") == say("two 3/1s", grammar=False), (say("two 3/1s"), say("two 3/1s", False)))

print("\n-- 4. the DEFAULT reading (the gate's, the alignment's) is EXACTLY the old one --")
try:
    d1 = sf.fold("a $20 outlay")
    d2 = sf.fold("for $1, usually costing")
    d3 = sf.fold("AB/AB/Field on pages 18/19")
except Exception as e:                                                  # noqa: BLE001
    d1 = d2 = d3 = f"error {e}"
check("default: 'a $20 outlay' is still 'a twenty dollars outlay'", d1 == "a twenty dollars outlay", d1)
check("default: byte-for-byte the old reading (the gate tokenises; a comma is no word there)",
      d2 == "for one dollars usually costing", d2)
check("default: no slash or page reading added", d3 == "AB/AB/Field on pages eighteen to nineteen", d3)
check("default: no hyphen added ('$45' is still 'forty five dollars')",
      sf.fold("$45") == "forty five dollars", sf.fold("$45"))
check("grammar: the thousands comma inside a figure is still part of it, the one after is kept",
      say("$2,000, or about $40") == "two thousand dollars, or about forty dollars",
      say("$2,000, or about $40"))
check("grammar: a comma straight after '$3,140,' is kept and the figure is whole",
      say("over $3,140, then") == "over three thousand one hundred and forty dollars, then",
      say("over $3,140, then"))

print("\n-- 5. the gate accepts what the writer says --")
cap = ("# X\n\nBy A Writer — PRACTICAL PUNTING\n\n---- ARTICLE TEXT BEGINS ----\n\nX\n\n"
       "It costs $20 for a $20 outlay, on pages 18/19, with an AB/AB/Field for $1, usually.\n\n"
       "---- ARTICLE TEXT ENDS ----\n")
script = ("It costs twenty dollars for a twenty dollar outlay, on pages eighteen and nineteen, "
          "with an AB, AB, Field for one dollar, usually.")
try:
    probs = sf.check(script, cap)
except Exception as e:                                                  # noqa: BLE001
    probs = [f"error {e}"]
check("sf.check: the writer's sentence traces, figure for figure", not probs, probs)
bad = script.replace("eighteen and nineteen", "seventeen and nineteen")
try:
    probs_bad = sf.check(bad, cap)
except Exception as e:                                                  # noqa: BLE001
    probs_bad = [f"error {e}"]
check("CONTROL: a page the article does not print is still refused", bool(probs_bad), probs_bad)

print("\n-- 6. EP49-EP59 keep their reading; EP60 on gets the grammar --")
try:
    sw = (ts.grammar_for(59), ts.grammar_for(60), ts.grammar_for(66),
          ts.grammar_of({"episode": "EP66"}), ts.grammar_of({"episode": "EP59"}), ts.grammar_of({}))
except AttributeError as e:
    sw = f"no switch: {e}"
check("grammar_for/grammar_of: 59 off, 60 and 66 on, unknown off",
      sw == (False, True, True, True, False, False), sw)
check("spoken() with no switch is the old reading (what EP49-EP59 are composed with)",
      ts.spoken("a $20 outlay") == "a twenty dollars outlay", ts.spoken("a $20 outlay"))

print("\nALL PASS" if not FAILS else f"\n{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
