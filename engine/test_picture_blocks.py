#!/usr/bin/env python3
"""test_picture_blocks.py — the picture cards (EP65, 24 Dec 2026).

    python engine/test_picture_blocks.py          every layout
    python engine/test_picture_blocks.py 1/2      every second layout from the first (then 2/2)

Samples: engine/testdata/picture_blocks.json, EP65's own cards. The article here is the samples'
own trace sentences, so nothing on the Drive is needed. What must be REFUSED is tried first."""
from __future__ import annotations

import copy
import functools
import io
import json
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent / ".claude/skills/pp-episode-production"
sys.path[:0] = [str(HERE), str(SKILL / "scripts")]
import author_cards as ac        # noqa: E402
from PIL import Image, ImageChops  # noqa: E402
import providers                 # noqa: E402

for _s in (sys.stdout, sys.stderr):
    _s.reconfigure(encoding="utf-8", errors="replace")
CARDS = json.loads((HERE / "testdata/picture_blocks.json").read_text(encoding="utf-8"))
bad = []


def check(name, ok, why=""):
    print(("  ok  " if ok else "  !!  ") + name + ("" if ok else f"\n      {why}"))
    if not ok:
        bad.append(name)


def card(block):
    c = copy.deepcopy(CARDS[block])
    return c | {"id": "C1", "block": block, "headline": c["headline_display"].upper()}


ART = ac.norm("\n".join(s for c in CARDS.values() for s in c["trace"].values()))
trace = lambda c: ac.check_trace(c, ART) or []                                        # noqa: E731


def same(a, b):
    """The same picture, however the page got there. Bars are UNCOVERED and circles are GRADIENTS
    because stretched or clipped rounded corners redrew up to 48 levels apart (EP65, 24 Dec 2026).
    One or two levels of 255 is all that is let through: C15's grey tiles do that, unseen."""
    a, b = (Image.open(io.BytesIO(x)).convert("RGB") for x in (a, b))
    return max(hi for _lo, hi in ImageChops.difference(a, b).getextrema()) <= 2


def halts(fn, *a):
    try:
        fn(*a)
    except ac.Halt:
        return True
    return False


print("\n-- a figure must be said by its own sentence --")
u = ac.unsaid_figures
check("8 is said by 'eight points'", u("8", "eight points for a blank") == [])
check("CONTROL: 8 is NOT said by 'eighth'", u("8", "ran first to eighth") == ["8"])
check("CONTROL: 2nd is NOT said by 'two horses' (a count is not a placing)", u("2nd", "two horses") == ["2"])
check("2x is said by 'double the chance', and only 2x is",
      u("2x", "double the chance") == [] and u("3x", "double the chance") == ["3"])
check("CONTROL: 2x is NOT said by a bare 'two'", u("2x", "two horses") == ["2"])
check("3140 is said by '$3,140', and only the whole figure is",
      u("3140", "more than $3,140") == [] and u("314", "more than $3,140") == ["314"]
      and u("3140", "more than $13,140") == ["3140"])
c = card("stakes")
c["content"]["sides"][1]["price"] = "500/1"
check("CONTROL: a price the article does not give is refused", bool(trace(c)))
c = card("places")
c["content"]["rows"][0]["lit"] = "4"
check("CONTROL: lighting four places when he said first, second or third is refused", bool(trace(c)))

print("\n-- a recorded correction may be quoted, and nothing else (EP67) --")
with tempfile.TemporaryDirectory() as tmp:
    raw = "for third you have ABC plus 11 others in the field"
    one = {"find": "11 others", "replace": "12 others", "before": raw, "after": raw.replace("11", "12")}

    def fixes(**change):
        (Path(tmp) / "sanctioned-substitutions.json").write_text(
            json.dumps({"substitutions": [one | change]}), encoding="utf-8")
        return ac.approved_corrections("Then " + raw + ".", tmp)
    check("CONTROL: with no corrections on file nothing is added", ac.approved_corrections(raw, tmp) == [])
    check("the corrected sentence is added", fixes() == [one["after"]], fixes())
    check("CONTROL: a correction to words this article does not have adds nothing", fixes(before="x 11 others", after="x 12 others") == [])
    check("CONTROL: a corrected sentence its own change does not give adds nothing", fixes(after=raw.replace("11", "13")) == [])

print("\n-- what is drawn is worked out, never typed --")
c = card("coins")
c["content"]["rows"][0]["amount"] = "215"
check("CONTROL: money that is not whole tens halts, not rounds",
      halts(lambda: ac.render_card(c, ac.load_block("coins"), ac.load_frame("fullscreen"))))
c = card("scale")
c["content"]["zones"][0]["to"] = "about ten"
check("CONTROL: a zone edge must be a number or null", halts(ac.validate, c, ac.load_block("scale")))

print("\n-- every picture block, from its sample --")
looks = [f.stem for f in sorted((SKILL / "assets/cards/blocks").glob("*.html"))
         if ac.load_block(f.stem)["schema"].get("look")]
check("every block with the picture look has a sample here", looks == sorted(CARDS), (looks, sorted(CARDS)))
check("each may do the job 'relate'", all(b in ac.JOB_BLOCKS["relate"] for b in looks))
if sys.argv[1:]:                      # the pages are the slow half, so parts may run side by side
    n, of = map(int, sys.argv[1].split("/"))
    assert 1 <= n <= of, "say which part: 1/2, then 2/2"
    looks = looks[n - 1::of]
    print(f"  PART {n} of {of}: {', '.join(looks)}")

print("\n-- a row timed to his words keeps its own label (A17) --")


def strays(b):
    """Give every moving list item its own spoken time, 3s apart; name anything numbered for an
    item that does not land with that item."""
    c, blk = card(b), ac.load_block(b)
    keys = [f"{n}[{i}]" for n in blk["schema"].get("anim", {}) for i in range(1, len(c["content"][n]) + 1)]
    floor = {k: ac.a17_floors(c | {"_a17_points": [[k, "x"]]}, blk)[0] for k in keys}
    keys.sort(key=floor.get)
    c |= {"_a17_points": [[k, "x"] for k in keys], "_a17_delays": [3000 * n for n in range(1, len(keys) + 1)]}
    out = ac._anim_entries(ac.apply_a17(ac.block_anim(c, blk), c, blk)[0])
    base = {e["sel"]: e["opts"]["delay"] for e in ac._anim_entries(ac.block_anim(c, blk))}
    wrong = []
    for k, d in zip(keys, c["_a17_delays"]):
        own = {ac.a17_selector(c, blk, k)}
        name = k.split("[")[0]
        own |= {s for s in base if s[-1] == k[-2] and floor[k] <= base[s] < floor[k] + 700
                and f'{s[1:-1]}{{{{I}}}}' in blk["markup"].split(f"@each {name}-->")[1].split("<!--@endeach")[0]}
        wrong += [(k, e["sel"], e["opts"]["delay"]) for e in out if e["sel"] in own and not d <= e["opts"]["delay"] < d + 700]
    return wrong


for b in looks:
    if ac.load_block(b)["schema"].get("anim"):
        check(f"{b}: each item's parts land together, on their own word", not strays(b), strays(b))


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


with tempfile.TemporaryDirectory() as tmp:
    (Path(tmp) / "pp-anim.js").write_bytes((SKILL / "assets/pp-anim.js").read_bytes())
    for b in looks:
        c, blk = card(b), ac.load_block(b)
        ac.validate(c, blk)
        check(f"{b}: its figures trace", not trace(c), trace(c))
        (Path(tmp) / f"{b}.html").write_text(
            ac.render_card(c, blk, ac.load_frame("fullscreen")), encoding="utf-8")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=tmp))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": 1920, "height": 1080})
        for b in looks:
            pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/{b}.html?paused=1")
            pg.wait_for_function("window.ppDuration !== undefined")
            built = pg.evaluate("window.ppBuildMs")
            check(f"{b}: built inside 2.5 seconds", 0 < built <= 2500, built)
            shot = lambda t: (pg.evaluate(f"window.ppSeek({t})"), pg.screenshot())[1]  # noqa: E731
            end = shot("window.ppDuration")
            early = shot(700)
            check(f"{b}: the frame is a function of ppSeek (back, forward, same picture)",
                  not same(early, end) and same(shot("window.ppDuration"), end) and same(shot(700), early))
            if b == "tilefield":
                n = pg.evaluate("[...document.querySelectorAll('.tl')].map(e => e.querySelectorAll('i').length)")
                check("  tiles drawn = the article's own numbers", n == [24, 60, 120, 210], n)
            if b == "combos":
                n = pg.evaluate("[...document.querySelectorAll('.tl')].map(e => e.querySelectorAll('i').length)")
                check("  one tile per combination", n == [12, 90], n)
            if b == "hits":
                n = pg.evaluate("[...document.querySelectorAll('.tl')].map(e => { const k = [...e.children].map(i => getComputedStyle(i).backgroundColor); return [k.length, k.filter(x => x === k[0]).length]; })")
                check("  one tile per race, the winners lit", n == [[8, 4], [8, 3]], n)
            if b == "runs":
                n = pg.evaluate("[...document.querySelectorAll('.lg,.us')].map(e => [e.offsetLeft, e.offsetLeft + e.offsetWidth].map(x => Math.round(x / 94.4 * 10) / 10))")
                check("  each run ends at its own number", n == [[0, 16], [2, 8]], n)
            if b == "areas":
                n = pg.evaluate("[...document.querySelectorAll('.sq')].map(e => e.offsetWidth * e.offsetHeight)")
                check("  the squares' areas keep the money's ratio", abs(n[1] / n[0] / (3140 / 44) - 1) < 0.03, n)
            if b == "podium":
                n = pg.evaluate("[...document.querySelectorAll('.tl')].map(e => e.querySelectorAll('i').length)")
                check("  one tile per horse", n == [1, 3, 18], n)
            if b == "trade":
                n = pg.evaluate("[...document.querySelectorAll('.t')].map(e => (e.offsetWidth + 6) / 46)")
                check("  one tile per horse, both sides", n == [3, 15, 4, 10, 6, 7], n)
            if b == "sum":
                k = card(b)["content"]
                check("  the sum adds up", f"${int(k['first']) * int(k['second']) * int(k['used'])}" == k["cost"], k)
            if b == "coins":
                n = pg.evaluate("[...document.querySelectorAll('.ch')].map(e => e.querySelectorAll('i').length)")
                check("  ten-dollar tiles drawn = the money", n == [21, 6], n)
        br.close()
    srv.shutdown()

print("\n-- the writer is told --")
brief = providers._card_craft_note() + providers._card_vocabulary_note()
for want in ("pp-motion-graphics", "ONLY where a picture", "ONE RELATIONSHIP", "TAKEAWAY",
             "ONE large orange payoff", "NEVER a chopped-up sentence", "PICTURE — "):
    check(f"the card brief says: {want}", want in brief)
for f in ("pp-motion-graphics", "pp-episode-script"):
    check(f"  and {f} is where it says", (HERE.parent / f".claude/skills/{f}/SKILL.md").is_file())

print(f"\n{'ALL OK' if not bad else f'{len(bad)} FAILED: {bad}'}")
raise SystemExit(1 if bad else 0)
