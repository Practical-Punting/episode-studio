#!/usr/bin/env python3
"""A part in the MIDDLE of a title, with the episode's own line after it. (Jodie, 26 Dec 2026.)

    python engine/test_series_titles.py

EP65-67 are "Trifecta Profits Part 3: The Best $50 Multiple" (Hugh's e-book titles). The part
reader only looked at the END of a title, so that form had no part at all: the headline would
have been the whole sentence, and the seating replaced the e-book title with the board's.
"""
from __future__ import annotations

import copy
import json
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / ".claude/skills/pp-episode-production/scripts"
sys.path.insert(0, str(HERE))
import providers                                                       # noqa: E402

FULL, BOARD, LINE = ("Trifecta Profits Part 3: The Best $50 Multiple",
                     "Trifecta Profits (Part 3)", "The best $50 multiple")
# ONLY engine/ on the path so far, exactly as the engine starts. (fault #4)
FIRST = providers._split_part(FULL)
sys.path.insert(0, str(SCRIPTS))
import packaging_gate as pg                                            # noqa: E402
import preflight_cards as pf                                           # noqa: E402
import youtube_title as yt                                             # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
PASS, FAIL = [], []


def check(name, fn):
    try:
        ok, why = fn(), ""
    except Exception as e:                                             # noqa: BLE001
        ok, why = False, f"{type(e).__name__}: {str(e)[:200]}"
    (PASS if ok else FAIL).append(name)
    print(("  ok   " if ok else "  FAIL ") + name + (f"\n         <- {why}" if why else ""))


def seat(ep, epj):
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        (d / "docs").mkdir()
        f = d / "docs/episode.json"
        f.write_text(json.dumps(epj), encoding="utf-8")
        providers.seat_packaging_from_rail(ep, d)
        once = f.read_text(encoding="utf-8")
        said = providers.seat_packaging_from_rail(ep, d)
        assert f.read_text(encoding="utf-8") == once and "nothing re-seated" in said, "not settled"
        return json.loads(once)


EPJ = {"episode": "EP67", "title": "x",
       "packaging": {"hook": "x", "byline": "y", "ebook_title": FULL, "youtube_title": "x"},
       "cover": {"title_setup": "X", "title_payoff": "Y", "part": None, "byline": "z", "part_px": 130,
                 "article_title": "What's the Best $50 Multiple?"},
       "thumbnail": {"l1": "X", "l2": "Y", "strap_break_after": None}}
RAIL = {"title": BOARD, "byline": LINE}

print("-- reading the title --")
check("the part is found in the middle, from the engine's own path",
      lambda: FIRST == ("Trifecta Profits", "Part 3"))
for t in ("Trifecta Profits (Part 3): The Best $50 Multiple", "Trifecta Profits - Part 3 - The Best $50 Multiple",
          "Trifecta Profits, Part III: The Best $50 Multiple"):
    check(f"  and in {t!r}", lambda t=t: pg.strip_part(t)[0] == "Trifecta Profits" and pg.strip_part(t)[1])
for t in ("The Best Part of Betting", "Part of the Game", "Part 3: Odds", "Take Part 2 Horses Out",
          "The Hardest Part: Waiting"):
    check(f"  {t!r} has no part", lambda t=t: pg.strip_part(t) == (t, ""))

print("-- seating it --")
check("board form: headline, part, line, e-book title and small line all land", lambda: (
    lambda s: (s["packaging"]["hook"], s["cover"]["title_setup"], s["cover"]["title_payoff"], s["cover"]["part"],
               s["packaging"]["byline"], s["packaging"]["ebook_title"], s["cover"]["part_px"], s["cover"]["byline"])
    == ("Trifecta Profits", "TRIFECTA", "PROFITS", "Part 3", "The Best $50 Multiple", FULL, 130,
        "What's the Best $50 Multiple? · from the Practical Punting archives · with\u00a0Gordon"))(seat(RAIL, copy.deepcopy(EPJ))))
check("the whole title typed in the board's title box gives the same headline and line", lambda: (
    lambda s: (s["packaging"]["hook"], s["cover"]["part"], s["packaging"]["byline"], s["packaging"]["ebook_title"])
    == ("Trifecta Profits", "Part 3", "The Best $50 Multiple", FULL))(
        seat({"title": FULL, "byline": ""}, copy.deepcopy(EPJ))))


def stray(words):
    e = copy.deepcopy(EPJ)
    e["packaging"]["ebook_title"] = words
    return seat(RAIL, e)["packaging"]["ebook_title"]


for w in ("Trifecta Profits Part 3: Win Big Tonight", "Trifecta Profits Part 2: The Best $50 Multiple",
          "Quinella Profits Part 3: The Best $50 Multiple"):
    check(f"CONTROL: e-book title {w!r} is not the board's, so it is replaced", lambda w=w: stray(w) == BOARD)


def two_lines():
    try:
        seat({"title": FULL, "byline": "Something else"}, copy.deepcopy(EPJ))
    except providers.EngineFlag as e:
        return "Something else" in str(e)
    return False


check("CONTROL: a title and byline that disagree stop the build, naming both", two_lines)

print("-- one name everywhere --")
check("the seated episode is called one thing", lambda: not yt.check_one_name(seat(RAIL, copy.deepcopy(EPJ))))


def renamed(words):
    s = seat(RAIL, copy.deepcopy(EPJ))
    s["packaging"]["ebook_title"] = words
    return bool(yt.check_one_name(s))


check("CONTROL: a different line after the part is a different name",
      lambda: renamed("Trifecta Profits Part 3: Win Big Tonight"))
check("CONTROL: the wrong part is a different name",
      lambda: renamed("Trifecta Profits Part 2: The Best $50 Multiple"))

print("-- the article's own title, split over two lines on the page --")
CAP = "# 50 MULTIPLE? (Part 3)\n\n**WHAT\u2019S THE BEST $**\nBy Denton Jardine\n"
ask = lambda t, c=CAP: pg.article_title_on_cover({"cover": {"article_title": t}}, c)   # noqa: E731
check("EP67's two-line headline is accepted", lambda: bool(ask("What's the Best $50 Multiple?")))


def refused(t, c=CAP):
    try:
        ask(t, c)
    except ValueError:
        return True
    return False


check("CONTROL: words that are not on the page are refused", lambda: refused("The Greatest $50 Multiple?"))
check("CONTROL: a bold line further down is not part of the headline", lambda: refused(
    "What's the Best $50 Multiple?", "# 50 MULTIPLE? (Part 3)\n\nBy Denton\n\n**WHAT'S THE BEST $**\n"))

print("-- the series is declared --")
EP67 = {"title": BOARD, "source": {"capture": "docs/EP67-source-article-50-multiple-part-3.md"}}


def declared():
    rel = "docs/EP67-source-article-50-multiple-part-3.md"
    real, pf.capture_rel = pf.capture_rel, lambda e: rel
    try:
        good = pf.name_faults({"title": BOARD}, CAP)
        bad = pf.name_faults({"title": "Winning Ways (Part 3)"}, CAP)
        rel = "docs/some-other-page.md"
        outside = pf.name_faults({"title": BOARD}, CAP)
    finally:
        pf.capture_rel = real
    return not good and bool(bad) and bool(outside)


check("EP67 passes the name check; a wrong name and a non-member still stop", declared)

print("-- thumbnail type sizes --")
import author_thumbnail as at                                          # noqa: E402
SIZES = {"l1": 140, "l2": 158, "part": 69}
check("with nothing asked for, the template's own sizes", lambda: at.type_sizes({}) == at.TYPE_PX)
check("the series' sizes are used", lambda: at.type_sizes({"type_px": SIZES}) == SIZES)
check("  and land in the page once, however often it is fitted", lambda: (
    lambda p: p.count(at.FIT_MARK) == 1 and ".l1{font-size:140.0px !important}" in p)(
        at._with_sizes(at._with_sizes("<style></style>", SIZES), SIZES)))


def bad_size(v):
    try:
        at.type_sizes({"type_px": v})
    except at.Halt:
        return True
    return False


for v in ({"l1": 140}, {"l1": 140, "l2": 900, "part": 69}, {"l1": "140", "l2": 158, "part": 69}, [140, 158, 69]):
    check(f"CONTROL: {v!r} is refused", lambda v=v: bad_size(v))

print("-- INERT: no episode on disk reads differently --")


def inert():
    from ep_paths import PP
    old = lambda t: (t[:pg.SERIES_PART.search(t).start()].strip(), True) if pg.SERIES_PART.search(t) else (t.strip(), False)  # noqa: E731
    seen, moved = 0, []
    for f in sorted(Path(PP).glob("PP-*/docs/episode.json")):
        try:
            e = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        for k, t in (("title", e.get("title")), ("ebook_title", (e.get("packaging") or {}).get("ebook_title")),
                     ("hook", (e.get("packaging") or {}).get("hook"))):
            if not t:
                continue
            seen += 1
            if (old(t)[0], old(t)[1]) != (pg.strip_part(t)[0], bool(pg.strip_part(t)[1])):
                moved.append((f.parts[-3], k, t))
    print(f"         {seen} titles read; differently: {moved}")
    assert seen > 60, "too few titles to mean anything"
    # The form began at EP65 and Hugh has used it for each series since, so the test is WHERE it began and
    # that each one splits into the series, its part and its own line; not a list of series names.
    return bool(moved) and all(int(f[5:7]) >= 65 and k == "ebook_title" and ": " in t
                               and re.fullmatch(r"Part \d+", pg.strip_part(t)[1])
                               and t.startswith(pg.strip_part(t)[0] + " " + pg.strip_part(t)[1] + ": ")
                               for f, k, t in moved)


check("only e-book titles from EP65 on, where the form began, read differently", inert)

print(f"\nseries titles: {len(PASS)} passed, {len(FAIL)} failed")
sys.exit(1 if FAIL else 0)
