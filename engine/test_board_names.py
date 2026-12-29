#!/usr/bin/env python3
"""The board's names, word for word, in episode.json and on every page. (A44, Jodie, 29 Dec 2026.)

    python engine/test_board_names.py

EP73 and EP74's settings writer was never shown the board, so it named them itself: "The Distance
Element", "Finding Each Runner's Best Trip". The two WRONG files below are those two, as written.
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import engine as E                                                     # noqa: E402
import providers as P                                                  # noqa: E402

SCRIPTS = P.SKILL_DIR / "scripts"
bad = []


def ok(what, good, got=""):
    print(("  ok   " if good else "  FAIL ") + what + ("" if good else f"   [{got}]"))
    if not good:
        bad.append(what)


R73 = {"id": "x", "ep_number": 73, "format": "single", "title": "Profit Hunt (Part 4)", "hook": "Almost nine winners in ten.",
       "byline": "Days Off, TAB Numbers and Barriers",
       "youtube_title": "Profit Hunt Part 4: Days Off, TAB Numbers and Barriers | What Number Horse Wins the Most Races?"}
R74 = {"id": "y", "ep_number": 74, "format": "single", "title": "Distance (Part 1)", "hook": "Very seldom does a horse win.",
       "byline": "Finding a Horse's Best Trip", "youtube_title": "Distance Part 1: Finding a Horse's Best Trip | Horse Racing Distances"}
SUFFIX = "From the Practical Punting archives · with Gordon"


def wrong(n, title, hook, byline, yt, a, b, part):
    return {"episode": f"PP-EP{n}", "title": title, "source": "'THE DISTANCE ELEMENT (Part 1)', Practical Punting",
            "packaging": {"hook": hook, "byline": byline, "youtube_title": yt, "ebook_title": yt.split(" | ")[0]},
            "cover": {"title_setup": a, "title_payoff": b, "part": part, "part_inline": False, "byline": SUFFIX,
                      "part_px": None, "article_title": None},
            "thumbnail": {"l1": a, "l2": b, "part": part, "strap_break_after": None, "hero_focus": "center",
                          "type_px": {"l1": 104, "l2": 158, "part": 69}},
            "title_card": {"hero_focus": "center"}}


W73 = wrong(73, "Profit Hunt (Part 4)", "Profit Hunt", "Days Off",
            "Profit Hunt Part 4: Days Off | What Number Horse Wins the Most Races?", "PROFIT", "HUNT", "Part 4")
W74 = wrong(74, "The Distance Element (Part 1)", "The Distance Element", "Finding Each Runner's Best Trip",
            "The Distance Element Part 1: Finding Each Runner's Best Trip", "THE DISTANCE", "ELEMENT", "Part 1")


def folder(t, epj):
    d = Path(t) / epj["episode"]
    for s in ("docs", "overlay/export", "thumbnail", "ebook/cover-src"):
        (d / s).mkdir(parents=True, exist_ok=True)
    (d / "docs/episode.json").write_text(json.dumps(epj), encoding="utf-8")
    return d


def stops(row, epj):
    with tempfile.TemporaryDirectory() as t:
        try:
            P.assert_names_are_the_boards(row, folder(t, epj))
        except P.EngineFlag as e:
            return str(e)
    return ""


def seated(row, epj):
    with tempfile.TemporaryDirectory() as t:
        d = folder(t, copy.deepcopy(epj))
        P.seat_packaging_from_rail(row, d)
        P.assert_names_are_the_boards(row, d)
        once = (d / "docs/episode.json").read_text(encoding="utf-8")
        assert "nothing re-seated" in P.seat_packaging_from_rail(row, d), "not settled"
        return json.loads(once)


print("-- the build stops on the names as they were written --")
for row, w, words in ((R73, W73, ("Days Off, TAB Numbers and Barriers", "opening_hook")),
                      (R74, W74, ("Distance (Part 1)", "Finding a Horse's Best Trip", "'DISTANCE'"))):
    said = stops(row, w)
    ok(f"EP{row['ep_number']}: stopped, and it says what the board says", all(x in said for x in words), said)

print("-- copied from the board --")
G73, G74 = seated(R73, W73), seated(R74, W74)
for row, g, eb in ((R73, G73, "Profit Hunt Part 4: Days Off, TAB Numbers and Barriers"), (R74, G74, "Distance Part 1: Finding a Horse's Best Trip")):
    p = g["packaging"]
    ok(f"EP{row['ep_number']}: every name is the board's, letter for letter",
       (g["title"], p["byline"], p["youtube_title"], p["ebook_title"], p["opening_hook"])
       == (row["title"], row["byline"], row["youtube_title"], eb, row["hook"]), p)
    ok(f"  EP{row['ep_number']}: and the build goes on", stops(row, g) == "")
ok("EP74: DISTANCE is one word, not split", (G74["cover"]["title_setup"], G74["cover"]["title_payoff"], G74["thumbnail"]["l1"],
                                          G74["thumbnail"]["l2"]) == ("DISTANCE", "", "DISTANCE", ""), G74["cover"])
ok("EP73: a split that was right is left alone", (G73["cover"]["title_setup"], G73["cover"]["title_payoff"]) == ("PROFIT", "HUNT"))
ok("EP74: the article credit keeps the article's own headline", G74["source"] == W74["source"])

print("-- one word wrong anywhere is a stop --")
for block, key in (("", "title"), ("packaging", "hook"), ("packaging", "byline"), ("packaging", "youtube_title"),
                   ("packaging", "ebook_title"), ("packaging", "opening_hook"), ("cover", "part"), ("cover", "title_setup"),
                   ("thumbnail", "part"), ("thumbnail", "l1")):
    g = copy.deepcopy(G73)
    (g[block] if block else g)[key] = "Something Else"
    ok(f"CONTROL: {block + '.' if block else ''}{key}", key in stops(R73, g))

print("-- episodes it must not disturb --")
ok("EP72 and earlier are not checked", "not checked" in P.assert_names_are_the_boards({"ep_number": 72}, Path("nowhere")))
ok("  and their writer's brief is unchanged", P.names_brief({**R73, "ep_number": 72}) == "")
r = {**R73, "youtube_title": None}
ok("no search words yet: the name alone, nothing made up", seated(r, W73)["packaging"]["youtube_title"]
   == "Profit Hunt Part 4: Days Off, TAB Numbers and Barriers")
r = {"id": "z", "ep_number": 75, "format": "single", "title": "Beat the Bookies", "byline": "A Line", "hook": "H", "youtube_title": None}
g = seated(r, W74)
ok("no part: the house YouTube title", (g["packaging"]["youtube_title"], g["packaging"]["ebook_title"], g["cover"]["part"])
   == ("Beat the Bookies | How to Win at Horse Racing", "Beat the Bookies: A Line", None), g["packaging"])
g = seated({**r, "youtube_title": "Beat the Bookies | Horse Racing Odds"}, W74)
import youtube_title as yt                                             # noqa: E402
ok("  or the board's own ending, accepted by the last check too", yt.decided(g) == "Beat the Bookies | Horse Racing Odds" and not yt.check_one_name(g))
g = seated({**R73, "format": "two-way", "youtube_title": None}, {**W73, "format": "two-way"})
ok("two-person keeps its own YouTube rule", g["packaging"]["youtube_title"] == "Profit Hunt (Part 4) | How to Win at Horse Racing")

print("-- EP76: a name with no part, and her own YouTube title --")
YT76 = "Horse Racing Speed Ratings for Beginners | Time Bomb"
R76 = {"id": "q", "ep_number": 76, "format": "single", "title": "Time Bomb", "hook": "Six lengths a second.",
       "byline": "Speed Ratings for Beginners", "youtube_title": YT76}
W76 = wrong(76, "Horse racing speed ratings for beginners", "Horse racing speed ratings for beginners",
            "Speed Ratings for Beginners", "Horse racing speed ratings for beginners | How to Win at Horse Racing",
            "HORSE RACING SPEED", "RATINGS FOR BEGINNERS", None)
ok("CONTROL: the file with the wrong name is stopped", "'Time Bomb'" in stops(R76, W76))
hers = copy.deepcopy(W76)
hers["packaging"].update(youtube_title_set_by="Jodie, 29 Dec 2026", youtube_title_ruled=YT76)
G76 = seated(R76, hers)
p = G76["packaging"]
ok("every name is the one she gave", (G76["title"], p["hook"], p["byline"], p["ebook_title"], p["youtube_title"])
   == ("Time Bomb", "Time Bomb", "Speed Ratings for Beginners", "Time Bomb: Speed Ratings for Beginners", YT76), p)
ok("  and the last name check passes it", not yt.check_one_name(G76), yt.check_one_name(G76))
x = copy.deepcopy(G76)
x["packaging"]["ebook_title"] = "Time Bomb: Something Else"
ok("  CONTROL: a line that is not the byline is still caught", bool(yt.check_one_name(x)))
x = {**copy.deepcopy(x), "episode": "PP-EP68"}
x["packaging"]["ebook_title"] = "Time Bomb: Speed Ratings for Beginners"
ok("  CONTROL: before EP73 it is held to one name, as it was", bool(yt.check_one_name(x)))

print("-- EP75: the old headline no longer argues with the board (A49) --")
import preflight_cards as pc                                           # noqa: E402
CAP75 = "# RIGHT ON COURSE (Part 2)\n\nwords\n"
E75 = {"title": "Distance (Part 2)"}
R75 = {"ep_number": 75, "title": "Distance (Part 2)"}
ok("CONTROL: with no board to ask, it still stops", bool(pc.name_faults(E75, CAP75)))
ok("the file says what the board says: nothing is asked", not pc.name_faults(E75, CAP75, P.naming_title(R75)))
ok("CONTROL: the file says something else: it stops", bool(pc.name_faults({"title": "Winning Ways (Part 2)"}, CAP75, P.naming_title(R75))))
ok("before EP73 the board is not asked", P.naming_title({**R75, "ep_number": 72}) is None)
with tempfile.TemporaryDirectory() as t:
    # the engine's own two callers, with the file on disk as it stands when they run
    (Path(t) / "docs").mkdir()
    (Path(t) / "docs/EP75-source-article-x.md").write_text(CAP75, encoding="utf-8")
    f = Path(t) / "docs/episode.json"
    prov = types.SimpleNamespace(dir=lambda ep: Path(t), pp=Path(t))
    log, E.log = E.log, lambda *a: None
    try:
        def asked(row, title):
            f.write_text(json.dumps({"title": title, "source": "docs/EP75-source-article-x.md", "cards": []}), encoding="utf-8")
            c = types.SimpleNamespace(mock=False, ep={**row, "script_snapshot": "words"}, provider=prov)
            try:
                E._preflight_cards(c)
                said = ""
            except E.EngineFlag as e:
                said = str(e)
            E._record_title_override(c, "audit_inputs")
            return "source page's headline" in said, pc.OVERRIDE_KEY in json.loads(f.read_text(encoding="utf-8"))
        ok("the engine's check does not ask, and no exception is written down", asked(R75, "Distance (Part 2)") == (False, False))
        ok("CONTROL: EP72 with a name unlike its headline is still asked about", asked({**R75, "ep_number": 72}, "Distance (Part 2)") == (True, True))
    finally:
        E.log = log

print("-- the writer is told, and is sent back --")
seen = {}


class Stop(Exception):
    pass


def fake(**kw):
    seen.update(kw)
    raise Stop


import commission, preflight_episode_json, scene_variety               # noqa: E401,E402
with tempfile.TemporaryDirectory() as t:
    keep = (commission.commission, P.find_capture, preflight_episode_json.reference_dirs, scene_variety.brief)
    commission.commission, P.find_capture = fake, lambda *a: Path(t) / "cap.md"
    preflight_episode_json.reference_dirs, scene_variety.brief = lambda *a: [], lambda *a: ""
    try:
        pr = P.RealProvider.__new__(P.RealProvider)
        pr.pp = Path(t)
        pr._commission_episode_json(R74, folder(t, W74))
    except Stop:
        pass
    finally:
        commission.commission, P.find_capture, preflight_episode_json.reference_dirs, scene_variety.brief = keep
prompt = seen.get("prompt", "")
ok("the instructions the writer really receives carry all four board fields",
   all(json.dumps(R74[k], ensure_ascii=False) in prompt for k in ("title", "byline", "hook", "youtube_title")), prompt[:200])

with tempfile.TemporaryDirectory() as t:
    d = folder(t, W74)
    ctx = types.SimpleNamespace(mock=False, id="y", ep={**R74, "byline": "An older line"}, provider=types.SimpleNamespace(dir=lambda ep: d))
    ctx.refresh = lambda: setattr(ctx, "ep", R74)
    keep = {n: getattr(E, n) for n in ("_preflight_shape", "_preflight_config", "_preflight_cards", "_preflight_card_gaps", "_preflight_variety")}
    log = E.log
    for n in keep:
        setattr(E, n, lambda c: [])
    E.log = lambda *a: None
    try:
        sent = E._epjson_gate(ctx)
        (d / "docs/episode.json").write_text(json.dumps(G74), encoding="utf-8")
        clean = E._epjson_gate(ctx)

        def down():
            raise E.rail.RailUnavailable("no network")
        ctx.refresh = down
        offline = E._epjson_gate(ctx)
    finally:
        E.log = log
        for n, f in keep.items():
            setattr(E, n, f)
ok("the engine's own gate sends the wrong file back, one line for each name", len(sent) >= 6 and any("Finding a Horse's Best Trip" in s for s in sent), sent)
ok("  against the board as it is NOW, and passes the right file", clean == [], clean)
ok("  a board that cannot be reached just then does not crash the build", offline == [], offline)

print("-- the finished pages --")
from PIL import Image                                                  # noqa: E402
with tempfile.TemporaryDirectory() as t:
    for row, g in ((R73, G73), (R74, G74), ({**R74, "title": "Handicapping (Part 1)", "youtube_title": None}, None)):
        d = folder(t, g or seated({**R74, "title": "Handicapping (Part 1)", "youtube_title": None}, W74))
        for f in ("overlay/export/title-hero.png", "thumbnail/hero.png", "ebook/cover-src/hero.png"):
            Image.new("RGB", (64, 64), (90, 150, 220)).save(d / f)
        name = row["title"]
        runs = [subprocess.Popen([sys.executable, str(SCRIPTS / s), str(d / "docs/episode.json"), str(d / o)], stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, encoding="utf-8")
                for s, o in (("author_title_card.py", "overlay/export"), ("author_thumbnail.py", "thumbnail"), ("author_cover.py", "ebook/cover-src"))]
        said = [p.communicate(timeout=170)[0] for p in runs]
        ok(f"{name}: title card, thumbnail and cover are all made", not any(p.returncode for p in runs), said)
        ok(f"  {name}: and all three carry the board's words", "3 page(s)" in P.assert_packaging_carries_the_rail(row, d))
        th = next((d / "thumbnail").glob("*thumbnail.html")).read_text(encoding="utf-8")
        cov = (d / "ebook/cover-src/cover.html").read_text(encoding="utf-8")
        if g is not G73:
            one = name.split()[0].upper()
            ok(f"  {name}: one white word, the part under it, no empty orange line",
               f'<div class="l1">{one}</div>' in th and 'class="l2"' not in th and f'<span class="w">{one}</span><span class="part">Part 1</span>' in cov)
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                b = pw.chromium.launch()
                pg = b.new_page(viewport={"width": 1280, "height": 720})
                pg.goto(next((d / "thumbnail").glob("*thumbnail.html")).as_uri())
                pg.wait_for_function("document.fonts.status === 'loaded'")
                m = pg.evaluate("()=>{const e=document.querySelector('.l1');return [e.scrollWidth<=e.clientWidth,parseFloat(getComputedStyle(e).fontSize)]}")
                b.close()
            ok(f"  {name}: big, and inside its space", m[0] and m[1] >= 90, m)

print("-- the e-book's page 2 --")
import ebook_heading as eh                                             # noqa: E402
ok("DISTANCE (Part 1)", eh.book_heading(R74["title"]) == "DISTANCE (Part 1)")
two = {"packaging": {"hook": "Hidden Aces", "byline": "x", "ebook_title": "Hidden Aces"}}
import author_cover as ac                                              # noqa: E402
try:
    ac.check(two, {"title_setup": "Hidden", "title_payoff": "", "part": None, "part_inline": False, "byline": "z"})
    ok("CONTROL: a longer name with half missing still stops", False)
except ac.Halt:
    ok("CONTROL: a longer name with half missing still stops", True)

print(f"\nboard names: {len(bad)} failed")
sys.exit(1 if bad else 0)
