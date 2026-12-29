#!/usr/bin/env python3
"""The number fold in align_to_script — the guard for a change that moves the
timings EVERY card in EVERY future episode derives from.

WHY IT EXISTS: EP17 refused at 79.8% against an 85% floor on a master that was
complete, correctly trimmed and 189,366 bps. We spell figures as WORDS for the
TTS; a transcriber writes them as DIGITS. That is not the master disagreeing with
the script — it is two ways of writing the same sound, counted as the former.

MEASURED, and this file is what stops it silently regressing:
    EP15  91.1% -> 95.9%     EP16  87.8% -> 96.3%     EP17  79.8% -> 95.8%
    cue starts moved: median 0.000s, max 0.468s, ZERO cues past 1.0s

Run: python engine/test_align_number_fold.py
"""
from __future__ import annotations
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / ".claude/skills/pp-episode-production/scripts"))
import align_to_script as A                                        # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:                                              # noqa: BLE001
        pass

PP_VIDEOS = Path(r"G:\My Drive\PP Videos")


def episode_dir(n: int) -> Path:
    """Resolve an episode folder BY NUMBER, anchored — never by a written-out name.

    Required of any suite that reaches into a real episode folder
    (`test_no_hardcoded_episode_paths.py`), and it caught this file: it globbed
    `PP-EP*` and filtered with a regex, which resolves nothing and would have
    silently skipped a renamed folder. Published episodes ARE renamed
    (`PP-EP13-The-Ratings-Game-Part-1`), so a bare stem is not there to find.
    """
    pat = re.compile(rf"^PP-EP{int(n):02d}(?:$|[-_])")
    hits = sorted(d for d in PP_VIDEOS.iterdir() if d.is_dir() and pat.match(d.name))
    if len(hits) != 1:
        raise LookupError(f"episode {n}: expected one PP-EP{int(n):02d}* folder, "
                          f"found {[h.name for h in hits] or 'none'}")
    return hits[0]


PASS, FAIL = [], []


def check(name, cond, why=""):
    (PASS if cond else FAIL).append(name)
    print(("  ok   " if cond else "  FAIL ") + name + (f"  <- {why}" if not cond and why else ""))


# Every pair is a REAL figure from EP17's article beside the REAL wording from
# EP17's spoken track. A fold that produced plausible-but-different words would
# lift the anchor rate not at all and look like it had.
PAIRS = [
    ("660", "six hundred and sixty"),
    ("7,363", "seven thousand, three hundred and sixty-three"),
    ("98", "ninety-eight"), ("25", "twenty-five"),
    ("16%", "sixteen per cent"), ("5%", "five per cent"),
    ("$4.90", "four dollars ninety"),
    ("$224.60", "two hundred and twenty-four dollars sixty"),
    ("$32.90", "thirty-two dollars ninety"),
    ("262", "two hundred and sixty-two"),
    ("2,752", "two thousand, seven hundred and fifty-two"),
    ("304", "three hundred and four"), ("$22.10", "twenty-two dollars ten"),
    ("8%", "eight per cent"), ("59", "fifty-nine"),
    ("377", "three hundred and seventy-seven"),
    ("$25.40", "twenty-five dollars forty"), ("50%", "fifty per cent"),
    ("$2.40", "two dollars forty"), ("53%", "fifty-three per cent"),
    ("2007", "two thousand seven"),
]


def main():
    print("\n-- the fold produces the words OUR SCRIPT actually uses --")
    for digits, ours in PAIRS:
        check(f"{digits} -> {ours}",
              A.toks(A.spoken_form(digits)) == A.toks(ours),
              f"got {' '.join(A.toks(A.spoken_form(digits)))!r}")

    print("\n-- ONE definition, applied to BOTH sides --")
    # On our side it must be a NO-OP: render_ready hard-fails a bare numeral in
    # the spoken track, so there is nothing to convert. Applied and asserted
    # anyway — a symmetry you rely on and never exercise is not a symmetry.
    for n in range(6, 18):
        try:
            d = episode_dir(n)
        except LookupError:
            continue
        sw = d / "docs/spoken-words.txt"
        if not sw.is_file():
            continue
        # THE PARAGRAPHS, not the raw file. align_to_script folds what
        # paragraphs() returns, and EP13-EP16 carry a `#` production-notes header
        # full of dates and pool arithmetic that Gordon never says. Reading the
        # raw file failed on four shipped episodes and the fold was innocent —
        # the test was measuring text the aligner never sees.
        body = " ".join(A.paragraphs(sw))
        check(f"the fold is a no-op on {d.name}'s spoken words",
              A.toks(body) == A.toks(A.spoken_form(body)))

    print("\n-- the floor is NOT moved --")
    check("MIN_MATCH is still 0.85", A.MIN_MATCH == 0.85,
          f"it is {A.MIN_MATCH} — moving a threshold because a build failed it is how "
          "a floor stops meaning anything. It caught EP15's truncated master at 62.9%.")

    print("\n-- the halt REPORTS, it does not diagnose (fault #6) --")
    ours = ["six", "hundred", "and", "sixty"] * 25
    at = [None] * len(ours)
    msg = A.observed_miss_report(0.40, ours, at, [0] * len(ours), [(0, "x")])
    for banned in ("wrong take", "wrong episode",
                   "the words changed after the render", "That means"):
        check(f"it does not assert {banned!r}", banned not in msg)
    check("it says how much anchored", "40.0%" in msg)
    check("it says WHERE the misses fall", "of the way through" in msg)
    check("it names the number-word clustering when that is what it sees",
          "number words" in msg)
    check("it offers causes as possibilities, not findings", "COULD BE" in msg)
    check("it says plainly whether a retry helps",
          "RETRYING ON ITS OWN WILL NOT" in msg)

    # A master that stops early has a DIFFERENT signature and must still be named.
    ours2 = ["word"] * 100
    at2 = [0.0] * 70 + [None] * 30
    msg2 = A.observed_miss_report(0.70, ours2, at2, [0] * 100, [(0, "x")])
    check("a tail-clustered miss is called out as an early-stopping master",
          "stops early" in msg2)

    # EP70/EP71, 28 Dec 2026: the alignment model cannot time a digit, so align_srt spells every
    # figure out first. A digit left behind is a word with no length, and its cards come in early.
    print("\n-- figures are spelled out before they are timed --")
    for wrote, said in (("won 26.5% of races", "won twenty six point five per cent of races"),
                        ("$3.00 to $3.95", "three dollars to three dollars ninety five"),
                        ("$20.50 upwards", "twenty dollars fifty upwards"),
                        ("in 1993 and 1986", "in nineteen ninety three and nineteen eighty six"),
                        ("in 1905 and 2004", "in nineteen oh five and two thousand four"),
                        ("300 horses", "three hundred horses"),
                        ("2.5 % more", "two point five per cent more"),
                        ("$1,993", "one thousand nine hundred and ninety three dollars")):
        got = A.say_figures(wrote)
        check(f"{wrote!r} is timed as it is said", got == said, got)
    # EP76, 29 Dec 2026: ordinary words after "point" sent this search round for ever. In its own
    # process, so an endless one is a failure here and not a test that never ends.
    print("\n-- ordinary words after 'point' come straight back --")
    child = ("import sys; sys.path.insert(0, sys.argv[1]); import align_to_script as A; "
             "[A.say_figures(x) for x in sys.argv[2:]]; print('back')")
    real = ["Almurtajaz ran one point one seconds slower than Our Poetic Prince. And Our Poetic Prince won",
            "ran 1.1 seconds slower than our poetic prince and our poetic prince was carrying more weight",
            "one hundred, and one point is deducted for each extra fifth of a second required by a horse",
            "one point " + "and another " * 2000]
    for text in real:
        try:
            r = subprocess.run([sys.executable, "-c", child, str(Path(A.__file__).parent), text],
                               capture_output=True, text=True, timeout=10)
            got = r.stdout.strip() or r.stderr[-200:]
        except subprocess.TimeoutExpired:
            got = "never came back"
        check(f"{text[:48]!r}", got == "back", got)
    src = Path(A.__file__).with_name("align_srt.py").read_text(encoding="utf-8")
    call, step = src.find('seg["text"] = say_figures(seg["text"])'), src.find("whisperx.align(")
    check("align_srt spells them out BEFORE it aligns", 0 < call < step)

    print(f"\n{len(PASS)}/{len(PASS) + len(FAIL)} green")
    if FAIL:
        for f in FAIL:
            print("  - " + f)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
