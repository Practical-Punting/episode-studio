#!/usr/bin/env python3
"""EP67's two one-offs (A34) and EP76's one (A49) let through what Jodie approved, and nothing else.

    python engine/test_midroll_exception.py
"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / ".claude/skills/pp-episode-production/scripts")]
import providers                                                       # noqa: E402
import qc_episode as qc                                                # noqa: E402
import render_ready as rr                                              # noqa: E402
import youtube_title as yt                                             # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
bad = []


def check(name, ok):
    print(("  ok   " if ok else "  FAIL ") + name)
    if not ok:
        bad.append(name)


POOL = rr.midroll_pool()
L7, L8 = POOL["L7"], POOL["L8"]
check("both checkers hold the same exceptions", qc.MIDROLL_EXCEPTIONS == rr.MIDROLL_EXCEPTIONS)
check("and there are exactly two", list(rr.MIDROLL_EXCEPTIONS) == [(67, 66), (76, 67)])

with tempfile.TemporaryDirectory() as td:
    def put(folder, line):
        (Path(td) / folder / "docs").mkdir(parents=True, exist_ok=True)
        (Path(td) / folder / "docs/spoken-words.txt").write_text(f"One.\n\n{line}\n\nTwo.\n", encoding="utf-8")
        return str(Path(td) / folder)

    put("PP-EP65", L8)
    put("PP-EP66-Go-for-Those-Magic-Multiples-Part-2", L7)
    e67, e68 = put("PP-EP67", L7), put("PP-EP68", L7)
    for m in (rr, qc):
        n = m.__name__
        check(f"{n}: EP67 may repeat EP66's line", m.midroll_clash(L7, e67)[0] is None)
        check(f"{n}: and still may after its folder is renamed",
              m.midroll_excused(L7, e67 + "-Trifecta-Profits-Part-3", str(Path(td) / "PP-EP66")))
        check(f"{n}: CONTROL EP67 may not repeat EP65's line", m.midroll_clash(L8, e67)[0] == "PP-EP65")
        check(f"{n}: CONTROL EP68 may not use the line", m.midroll_clash(L7, e68)[0] == "PP-EP67")
        check(f"{n}: CONTROL greyhounds 67 is not EP67", not m.midroll_excused(L7, str(Path(td) / "PP-GH67"), str(Path(td) / "PP-EP66")))
    put("PP-EP66-Go-for-Those-Magic-Multiples-Part-2", L8)
    put("PP-EP65", L7)
    check("CONTROL the same line from any episode but EP66 still fails", rr.midroll_clash(L7, e67)[0] == "PP-EP65")

with tempfile.TemporaryDirectory() as td:
    put("PP-EP67", L7)
    put("PP-EP68", L8)
    e76, e75, e77 = put("PP-EP76", L7), put("PP-EP75", POOL["L6"]), put("PP-EP77", L7)
    for m in (rr, qc):
        n = m.__name__
        check(f"{n}: EP76 may repeat EP67's line", m.midroll_clash(L7, e76)[0] is None)
        check(f"{n}: CONTROL EP76 may not repeat EP68's", m.midroll_clash(L8, e76)[0] == "PP-EP68")
        check(f"{n}: CONTROL EP75 and EP77 may not use it", m.midroll_clash(L7, e75)[0] == "PP-EP67"
              and m.midroll_clash(L7, e77)[0] == "PP-EP76")

HERS = "Trifecta Profits Part 3: The Best $50 Multiple | Trifecta and First 4 Combinations"
HOUSE = "Trifecta Profits (Part 3) | How to Win at Horse Racing"
RAIL = {"title": "Trifecta Profits (Part 3)", "byline": "The best $50 multiple", "youtube_title": HERS}


def epj(**pack):
    return {"episode": "EP67", "title": "Trifecta Profits (Part 3)",
            "packaging": {"hook": "Trifecta Profits", "byline": "The Best $50 Multiple",
                          "ebook_title": "Trifecta Profits Part 3: The Best $50 Multiple", **pack},
            "cover": {"title_setup": "TRIFECTA", "title_payoff": "PROFITS", "part": "Part 3"},
            "thumbnail": {"l1": "TRIFECTA", "l2": "PROFITS"}}


def seated(rail, e):
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "docs/episode.json"
        f.parent.mkdir()
        f.write_text(json.dumps(e), encoding="utf-8")
        providers.seat_packaging_from_rail(rail, Path(t))
        return json.loads(f.read_text(encoding="utf-8"))


BY = {"youtube_title_set_by": "Jodie, 26 Dec 2026"}
s = seated(RAIL, epj(youtube_title="an older one", **BY))
check("a title she set is taken from the board", s["packaging"]["youtube_title"] == HERS)
check("and all four names agree", not yt.check_one_name(s))
check("and the file that carries it passes", not yt.check_text(HERS + "\n\nwords", yt.decided(s), not yt.set_by_hand(s)))
check("CONTROL a file with the house title is refused", bool(yt.check_text(HOUSE + "\n", yt.decided(s), not yt.set_by_hand(s))))
s2 = seated(RAIL, epj(youtube_title=HERS))
check("CONTROL with nobody's name on it, the house form comes back", s2["packaging"]["youtube_title"] == HOUSE)
s3 = seated({**RAIL, "youtube_title": "Quinella Profits Part 3 | Combinations"}, epj(youtube_title=HERS, **BY))
check("CONTROL a set title that names another episode is still caught", bool(yt.check_one_name(s3)))

# EP68 and EP69 (26 Dec 2026): the YouTube title Jodie gave is not the episode's name.
YT68 = "First 4 vs Trifecta: Which Exotic Bet Pays Better?"
R68 = {"title": "First 4 vs Trifecta", "byline": "Which exotic pays better?", "youtube_title": YT68}
OLD = {"title": "An Old Name", "packaging": {"youtube_title": "x", **BY, "youtube_title_ruled": YT68}}
s4 = seated(R68, OLD)
check("the exact title she ruled stands", s4["packaging"]["youtube_title"] == YT68 and not yt.check_one_name(s4))
check("CONTROL one word different and it is caught",
      bool(yt.check_one_name(seated({**R68, "youtube_title": YT68.replace("Pays", "Is")}, OLD))))
s4["packaging"]["ebook_title"] = "Some Other Name"
check("CONTROL the e-book must still carry the episode's name", bool(yt.check_one_name(s4)))

print("ALL PASS" if not bad else f"{len(bad)} FAILED")
sys.exit(1 if bad else 0)
