#!/usr/bin/env python3
"""test_stills_review.py — the final render waits for a sound-off look at every card (EP66 on).

    python engine/test_stills_review.py

Every way it must STOP is tried first, then the one way it passes; then the two real doors to
the final render (RealProvider.assemble_passA and twoway_run.do_cut) are pushed with the look
still owed. Made-up episodes in a temp folder: no rail, no Drive, no render."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import providers                 # noqa: E402
import stills_review as sr       # noqa: E402
import twoway_run as tr          # noqa: E402

for _s in (sys.stdout, sys.stderr):
    _s.reconfigure(encoding="utf-8", errors="replace")
bad = []


def check(name, ok, why=""):
    print(("  ok  " if ok else "  !!  ") + name + ("" if ok else f"\n      {why}"))
    if not ok:
        bad.append(name)


PAGE = ('<body><h1>{h}</h1><script>window.ppDuration=100;window.ppSeek=()=>0;/*'
        '{{"sel":"#a","opts":{{"duration":300,"delay":{d}}}}}*/</script></body>')
EPJ = {"build": {"standing": {"title": "TITLE", "endcard": "END", "warranty": "WARRANTY"}},
       "cards": [{"id": "TITLE", "page": "t.html"}, {"id": "C1", "page": "c1.html"},
                 {"id": "C2", "page": "c2.html"}, {"id": "WARRANTY", "page": "w.html"}]}

with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp) / "PP-EP66-Made-Up"
    export = d / "overlay/export"
    export.mkdir(parents=True)
    (d / "docs").mkdir()
    (d / "docs/episode.json").write_text(json.dumps(EPJ), encoding="utf-8")
    page = lambda c, h, t=100: (export / f"{c}.html").write_text(PAGE.format(h=h, d=t), encoding="utf-8")  # noqa: E731
    page("c1", "One")
    owed = lambda n=66, s="building": sr.owed(d, EPJ, n, s)                                    # noqa: E731

    print("\n-- what stops it --")
    check("a card nobody has looked at, and one not built, both stop it",
          len(owed()) == 2 and "looked at" in owed()[0] and "not been built" in owed()[1], owed())
    check("the standing cards are not asked for", not any("TITLE" in x or "WARRANTY" in x for x in owed()))
    page("c2", "Two")
    try:
        sr.record(d, EPJ, "C1", "pass", "low numbers turn up more")
        check("CONTROL: no verdict without a still to look at", False, "it recorded one")
    except SystemExit:
        check("CONTROL: no verdict without a still to look at", True)
    check("make: a still of each content card, and a sheet",
          sr.make(d, EPJ) == 2 and (d / sr.STILLS / "contact-sheet.png").is_file())
    check("  a still alone is not a look: both are still owed", len(owed()) == 2, owed())
    for says in ("", "fine"):
        try:
            sr.record(d, EPJ, "C1", "pass", says)
            check(f"CONTROL: a verdict saying {says!r} is refused", False)
        except SystemExit:
            check(f"CONTROL: a verdict saying {says!r} is refused", True)
    sr.record(d, EPJ, "C1", "pass", "low numbers turn up more")
    sr.record(d, EPJ, "C2", "fail", "means nothing without Gordon")
    check("a card that FAILED its look stops it, with the reason",
          owed() == ["C2: it did not pass — means nothing without Gordon"], owed())

    print("\n-- what lets it through --")
    sr.record(d, EPJ, "C2", "pass", "big numbers hardly show")
    check("every card passed: nothing owed", owed() == [], owed())
    page("c1", "One", 2400)
    check("a point re-timed to his words keeps its verdict (same finished picture)", owed() == [], owed())
    page("c1", "One changed", 2400)
    check("CONTROL: a card whose picture changed is owed a new look",
          owed() == ["C1: it has changed since it was looked at"], owed())
    sr.make(d, EPJ)
    check("  and a new still does not carry the old verdict", len(owed()) == 1, owed())
    check("  while the card that did not change keeps its own", sr.read(d)["cards"]["C2"]["verdict"] == "pass")
    check("published: never asked", owed(66, "published") == [])
    check("EP65 and before: never asked", owed(65) == [] and owed(12) == [])

    print("\n-- the doors to the final render, with C1 owed --")

    class P(providers.RealProvider):
        def __init__(self):
            pass

        def dir(self, ep):
            return d

        def epjson(self, ep):
            return EPJ

        def _emit_graph(self, ep, which):
            raise RuntimeError("REACHED THE RENDER")

    def door(n):
        try:
            P().assemble_passA({"ep_number": n, "status": "building", "id": "x"})
        except Exception as e:                                                  # noqa: BLE001
            return e
    e = door(66)
    check("single: the assembly stops and asks", isinstance(e, providers.EngineFlag), repr(e))
    check("  in plain words: no path, file name or card id",
          not any(x in str(e) for x in ("/", "\\", ".py", ".html", ".json", "C1")), str(e))
    check("  the card is named for the log", e.blockers == owed(), getattr(e, "blockers", None))
    check("CONTROL: EP65 goes straight past it to the render", "REACHED" in str(door(65)))

    ran = []
    real, tr._run = tr._run, lambda ep, step, *a, **k: ran.append(step)
    try:
        for n, want in ((66, ["card-stills"]), (57, ["render-cut1"])):
            ran.clear()
            ep = tr.Ep(66, pp=Path(tmp), rail_row={"status": "building"}, offline=True)
            ep.n = n
            try:
                tr.do_cut(ep)
                stopped = None
            except tr.Stop as s:
                stopped = s
            check(f"two-way EP{n}: " + ("the cut stops for the look" if n == 66 else "CONTROL: cuts as before"),
                  ran == want and bool(stopped) == (n == 66), (ran, stopped))
    finally:
        tr._run = real
    ids = tr.STEP_IDS
    check("the runner asks after the graphics and before the cut",
          ids.index("graphics") < ids.index("stills_review") < ids.index("cut"))
    sr.record(d, EPJ, "C1", "pass", "low numbers turn up more")
    check("once every card has its verdict, the assembly goes ahead", "REACHED" in str(door(66)), repr(door(66)))

print(f"\n{'ALL OK' if not bad else f'{len(bad)} FAILED: {bad}'}")
raise SystemExit(1 if bad else 0)
