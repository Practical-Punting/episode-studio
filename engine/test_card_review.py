#!/usr/bin/env python3
"""test_card_review.py — the automatic card check: it fails, fixes, looks again, and stops.

Jodie, 28 Dec 2026: "It should automatically review its work, check that they're all good. And
then keep going once it's happy. And if it's not happy, then remake them."

    python -X utf8 engine/test_card_review.py

Nobody is commissioned and no browser opens: Tools is stood in for. The real pictures and the
real reviewer were proved on copies of EP70's and EP71's old cards.
"""
import contextlib
import copy
import io
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
for s in (sys.stdout, sys.stderr):
    s.reconfigure(encoding="utf-8", errors="replace")
import card_review as C      # noqa: E402
import commission as com     # noqa: E402
import stills_review as S    # noqa: E402

C._workdir = lambda tag: Path(tempfile.mkdtemp(prefix=f"t-{tag}-"))
bad = []


def ok(name, cond, got=""):
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f"   [{got}]"))
    if not cond:
        bad.append(name)


def card(n, block="weak"):
    return {"id": f"C{n}", "beat": n, "cue": "x", "page": f"c{n}.html", "block": block,
            "headline": "TWO BARS", "headline_display": "Two bars", "eyebrow": "Test",
            "content": {"value": f"{n}0%"}, "trace": {"value": f"It was {n}0% that year."}}


class Fake:
    """Two cards. C2 is wrong until its layout is `good`."""

    def __init__(self, fixes=("good",), crash=0, gate=None, sizes=None):
        self.d = Path(tempfile.mkdtemp(prefix="t-ep-"))
        for p in ("docs", "overlay/export", S.STILLS):
            (self.d / p).mkdir(parents=True, exist_ok=True)
        self.fixes, self.crash, self.gate, self.sizes = list(fixes), crash, gate, sizes or {}
        self.looked, self.fixed = [], []
        C._write_epj(self.d, {"cards": [card(1, "good"), card(2)]})
        self.pages()

    def epj(self):
        return json.loads((self.d / "docs/episode.json").read_text(encoding="utf-8"))

    def pages(self):
        for c in self.epj()["cards"]:
            (self.d / "overlay/export" / c["page"]).write_text(json.dumps(c), "utf-8")

    def texts(self):
        return "script", "article"

    def stills_and_sizes(self):
        rec = S.read(self.d)
        for c in self.epj()["cards"]:
            still = c["page"].replace(".html", ".png")
            (self.d / S.STILLS / still).write_bytes(b"png")
            fp = S.fingerprint(self.d / "overlay/export" / c["page"])
            if (rec["cards"].get(c["id"]) or {}).get("fingerprint") != fp:
                rec["cards"][c["id"]] = {"page": c["page"], "still": still, "fingerprint": fp,
                                         "verdict": None}
        S._write(self.d, rec)
        return {c["id"]: list(self.sizes.get(c["id"], [])) for c in self.epj()["cards"]}

    old_fault = []

    def definition_faults(self):
        return self.old_fault + (["not a layout"] if any(
            c["block"] == "nonsense" for c in self.epj()["cards"]) else [])

    def definition_gates(self, known=()):
        new = [f for f in self.definition_faults() if f not in known]
        if not new:
            self.pages()
        return new

    def page_gates(self):
        return list(self.gate or [])

    def cold_read(self, stills):
        if self.crash:
            self.crash -= 1
            raise com.CommissionHalt("the writer died")
        return [{"picture": s.name, "says": "a bar chart of something"} for s in stills]

    def compare(self, epj, cards, stills, read, script, article):
        self.looked.append([c["id"] for c in cards])
        out = {}
        for c in cards:
            good = c["block"] == "good"
            out[c["id"]] = {"id": c["id"], "verdict": "pass" if good else "fail",
                            "says": "ten per cent of them won",
                            "faults": [] if good else ["the bars are too thin to compare"]}
        return out

    def make_fix(self, old, still, faults, history, script, article):
        self.fixed.append((old["id"], list(history)))
        what = self.fixes.pop(0) if len(self.fixes) > 1 else self.fixes[0]
        if isinstance(what, Exception):
            raise what
        if callable(what):
            return what(copy.deepcopy(old))
        return {**copy.deepcopy(old), "block": what}

    def owed(self):
        return [x.split(":", 1)[0] for x in S.owed(self.d, self.epj(), 72)]


def go(f):
    said = []
    C.set_label_hook(said.append)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return C.run(f.d, f, f.owed), said
    except Exception as e:                                             # noqa: BLE001
        return e, said
    finally:
        C.set_label_hook(None)


print("a card that fails is fixed, looked at afresh, and the build carries on")
f = Fake()
r, said = go(f)
ok("it finishes by itself", r == {"fixed": ["C2"]}, r)
ok("nothing is owed afterwards", f.owed() == [], f.owed())
ok("the second look is at the remade card only", f.looked == [["C1", "C2"], ["C2"]], f.looked)
ok("the board is told", said == ["Checking the cards", "Fixing card 2, try 1 of 3",
                                 "Checking the remade card"], said)
rec = S.read(f.d)["cards"]
ok("verdicts and fingerprints are kept as before",
   all(v["verdict"] == "pass" and v["fingerprint"] and v["at"] for v in rec.values()), rec)
ok("the definition before the fix is kept",
   json.loads((f.d / C.LOG / "episode-before-first-fix.json").read_text("utf-8"))["cards"][1]
   ["block"] == "weak")

print("a card changed after it passed is owed a new look")
p = f.d / "overlay/export/c1.html"
p.write_text(p.read_text("utf-8") + " ", "utf-8")
ok("it is owed again", f.owed() == ["C1"], f.owed())

print("a card that never comes right stops after three tries")
f = Fake(fixes=("weak2", "weak3", "weak4", "weak5"))
r, said = go(f)
ok("it stops for a person", isinstance(r, C.CardsNotRight), r)
ok("exactly three fixes were tried", len(f.fixed) == 3, f.fixed)
ok("each try is told what was already tried", [len(h) for _, h in f.fixed] == [0, 1, 2], f.fixed)
ok("it is still owed, so no film can use it", f.owed() == ["C2"], f.owed())
t = C.not_right_text(r) if isinstance(r, C.CardsNotRight) else ""
ok("the message names the card, the fault and one thing to do",
   "Card 2" in t and "too thin" in t and t.count("The one thing to do") == 1, t)

print("a crash, a timeout or a missing answer is never a pass")
f = Fake(crash=1)
ok("one crash is tried again", go(f)[0] == {"fixed": ["C2"]})
f = Fake(crash=2)
r, _ = go(f)
ok("two in a row stop", isinstance(r, C.ReviewStopped), r)
ok("and nothing has a pass", f.owed() == ["C1", "C2"], f.owed())
f = Fake(fixes=(com.CommissionHalt("dead"),))
r, _ = go(f)
ok("a fixer that keeps crashing ends in a stop, not a pass", isinstance(r, C.CardsNotRight), r)


class Short(Fake):
    def compare(self, *a):
        out = super().compare(*a)
        out.popitem()
        return out


ok("an answer that leaves a card out is a stop", isinstance(go(Short())[0], C.ReviewStopped))

print("what is measured cannot be talked past")
f = Fake(sizes={"C1": ["the main number is 78px tall type"]})
r, _ = go(f)
ok("a card the reader liked still fails on its size",
   isinstance(r, C.CardsNotRight) and "C1" in str(r), r)

print("a fix may never change a fact")
script = "script"
old = card(2)
ok("a clean fix is allowed", C.fix_faults(old, {**old, "block": "good"}, [], script) == [])
ok("a changed cue is refused", C.fix_faults(old, {**old, "cue": "y"}, [], script) != [])
ok("a dropped number is refused", C.fix_faults(old, {**old, "content": {}}, [], script) != [])
ok("a new number with no article sentence is refused",
   C.fix_faults(old, {**old, "content": {"value": "20%", "note": "35%"}}, [], script) != [])
f = Fake(fixes=(lambda c: {**c, "content": {"value": "99%"}}, "good"))
r, _ = go(f)
ok("a fix that swaps a number is thrown away and tried again",
   r == {"fixed": ["C2"]} and f.epj()["cards"][1]["content"] == {"value": "20%"}, r)
f = Fake(fixes=("nonsense", "good"))
r, _ = go(f)
ok("a fix the studio refuses is put back, then tried again", r == {"fixed": ["C2"]}, r)

f = Fake()
f.old_fault = ["the title does not match the article's headline"]
r, _ = go(f)
ok("a fix is not refused for a fault that was there before it", r == {"fixed": ["C2"]}, r)

print("one new card that does not fit does not throw away the others")


class Three(Fake):
    """C1 and C2 both need fixing. C1's first new layout does not fit on its page."""

    def __init__(self):
        super().__init__()
        C._write_epj(self.d, {"cards": [card(1), card(2)]})
        self.pages()

    def make_fix(self, old, still, faults, history, script, article):
        self.fixed.append((old["id"], list(history)))
        big = old["id"] == "C1" and not history
        return {**copy.deepcopy(old), "block": "too-big" if big else "good"}

    def page_gates(self):
        return ["  · ep71-c02-two.html — fits\n  ✗ ep71-c01-one.html — STILL DOES NOT FIT\n"
                "      num lies across q2"] if any(
            c["block"] == "too-big" for c in self.epj()["cards"]) else []


f = Three()
r, _ = go(f)
ok("only the card that did not fit is tried again",
   r == {"fixed": ["C1", "C2"]} and [c for c, _ in sorted(f.fixed[:2])] == ["C1", "C2"]
   and [c for c, _ in f.fixed[2:]] == ["C1"], (r, f.fixed))
ok("and its fixer is told what was measured, about its own card only",
   "num lies across q2" in f.fixed[-1][1][-1] and "c02" not in f.fixed[-1][1][-1], f.fixed[-1])

print("the answers themselves")


def answers(x):
    def run(place, *a):
        return x
    return run


e2 = {"cards": [card(1)], "beats": [{"n": 1, "line": "x"}]}
still = Path(tempfile.mkdtemp()) / "a.png"
still.write_bytes(b"x")
read = [{"picture": "picture-01.png", "says": "one two three"}]


def refuses(x):
    try:
        C.compare(e2, e2["cards"], [still], read, "s", "a", run=answers(x))
    except C.ReviewStopped:
        return True
    return False


good = {"id": "C1", "verdict": "pass", "says": "one two three", "faults": []}
ok("a clear pass is taken", not refuses([good]))
ok("a pass that lists faults is not", refuses([{**good, "faults": ["thin"]}]))
ok("a fail with no reason is not", refuses([{**good, "verdict": "fail"}]))
ok("another word is not", refuses([{**good, "verdict": "mostly"}]))
ok("an empty answer is not", refuses([]))

print("the engine's two doors")
import providers as pv       # noqa: E402

calls = []


class P(pv.RealProvider):
    def __init__(self, f):
        self.f = f

    def dir(self, ep):
        return self.f.d

    def epjson(self, ep):
        return self.f.epj()

    def py(self, script, *a, **k):
        calls.append((script, [x for x in a if str(x).endswith(".html")]))


@contextlib.contextmanager
def turn(ep, what):
    calls.append(what)
    yield

pv.heavy_turn, pv.derive_timings = turn, lambda d: calls.append("timed") or "timed"
EP = {"id": "x", "ep_number": 72, "status": "building"}


def door(f, fn):
    calls.clear()
    keep, C.Tools = C.Tools, lambda *a: f
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return fn(P(f))
    except pv.EngineFlag as e:
        return e
    finally:
        C.Tools = keep


plain = lambda e: not any(x in str(e) for x in ("\\", ".py", ".html", ".json", "C1", "C2"))   # noqa: E731
f = Fake()
r = door(f, lambda p: p.assert_stills_reviewed(EP, f.d, make=True))
ok("cards that come right raise no flag at all", r == ["C2"] and f.owed() == [], r)
f = Fake(fixes=("w2", "w3", "w4", "w5"))
r = door(f, lambda p: p.assert_stills_reviewed(EP, f.d, make=True))
ok("a card that never does stops the build, in plain words",
   isinstance(r, pv.EngineFlag) and "Card 2" in str(r) and plain(r), r)
f = Fake(crash=2)
r = door(f, lambda p: p.assert_stills_reviewed(EP, f.d, make=True))
ok("a check that cannot run stops the build, in plain words",
   isinstance(r, pv.EngineFlag) and str(r) == C.STOPPED_TEXT and plain(r), r)
f = Fake()
r = door(f, lambda p: p.assert_stills_reviewed(EP, f.d))
ok("the film itself never passes a card: it stops",
   isinstance(r, pv.EngineFlag) and plain(r) and f.looked == [], r)
ok("an episode from before EP66 is not asked",
   door(f, lambda p: p.assert_stills_reviewed({**EP, "ep_number": 65}, f.d, make=True)) is None)

f = Fake()
r = door(f, lambda p: p.cards_ready_for_the_film(EP))
ok("just before the film, a changed card is looked at and re-made as a clip",
   r is None and f.owed() == [] and
   calls == ["timed", "card render", ("render_cards_batch.py", ["c1.html", "c2.html"])], (r, calls))
r = door(f, lambda p: p.cards_ready_for_the_film(EP))
ok("with nothing changed it does no work", r is None and calls == [], (r, calls))
C.overlap_faults, was = (lambda d, e: ["C1 and C2 are on screen together for 2.0 seconds"]), C.overlap_faults
r = door(f, lambda p: p.cards_ready_for_the_film(EP))
C.overlap_faults = was
ok("two cards on screen together stop the film, in plain words",
   isinstance(r, pv.EngineFlag) and "Card 1 and card 2" in str(r) and plain(r), r)

print("two things on screen at once")
w = {"C1": (10, 20), "C2": (20.2, 30), "CLIP 1": (15, 20), "MIDROLL": (40, 53), "END": (60, 70)}
C.windows, was = (lambda d, e: (w, True, 70)), C.windows
two = {"cards": [card(1), card(2)]}
g = C.overlap_faults(None, two)
ok("a card over a clip is caught", len(g) == 1 and "clip" in g[0], g)
w.update({"CLIP 1": (30.1, 35), "C2": (45, 50)})
g = C.overlap_faults(None, two)
ok("a card over the like and subscribe graphic is caught", len(g) == 1 and "like and subscribe" in g[0], g)
w["C2"] = (25, 30)
ok("clean is clean", C.overlap_faults(None, two) == [])
C.windows = was

print("the gap between cards")
beats = [{"n": i, "line": " ".join(["word"] * 100)} for i in range(1, 11)]     # ~34s each
e3 = {"beats": beats, "cards": [{**card(2), "cue": "word"}], "build": {"endcard_beat": 10}}
g = C.gap_faults(Path(tempfile.mkdtemp()), e3, C.GAP_WRITING_S)
ok("four minutes without a card is a fault, and says it is an estimate",
   len(g) == 1 and "estimated" in g[0], g)
e3["cards"] = [{**card(i), "cue": "word"} for i in (2, 5, 8)]
ok("a card every minute and a half is not",
   C.gap_faults(Path(tempfile.mkdtemp()), e3, C.GAP_WRITING_S) == [])

print(f"\n{'ALL PASS' if not bad else str(len(bad)) + ' FAILED: ' + '; '.join(bad)}")
raise SystemExit(1 if bad else 0)
