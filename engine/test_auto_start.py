#!/usr/bin/env python3
"""From "start" to Gordon's video (A35), with a pretend board, checker and HeyGen.

    python -X utf8 engine/test_auto_start.py

The send itself is test_heygen_send.py; what the check looks for is test_script_review.py.
This is the wiring: who may be claimed, when the check runs, and that nothing is ever ticked.
"""
import copy
import json
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import auto_start as A            # noqa: E402
import engine as E                # noqa: E402
import heygen_send as H           # noqa: E402
import rail                       # noqa: E402
import script_review as R         # noqa: E402

for s in (sys.stdout, sys.stderr):
    s.reconfigure(encoding="utf-8", errors="replace")
bad = []


def ok(what, cond, got=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {what}" + ("" if cond else f"\n       got: {str(got)[:400]}"))
    if not cond:
        bad.append(what)


SCRIPT = "\n\n".join(f"This is paragraph {w}, and it says one thing." for w in "abcdefghijklmnop")


def ep(n=72, start=True, passed=False, **more):
    e = {"id": f"id{n}", "ep_number": n, "format": "single", "status": "queued", "title": "T",
         "hook": "H", "byline": "B", "script_notes": "N", "source_url": "https://x/y",
         "script_snapshot": SCRIPT, "updated_at": "2026-12-28T01:00:00+00:00", "build_state": {}, **more}
    if start:
        e["build_state"]["auto_start"] = {"at": "now", "by": "J"}
    if passed:
        e["build_state"]["auto_script"] = {"fingerprint": A.fingerprint(e), "script_sha256": A.sha(SCRIPT)}
    return e


class Rows:
    """The database, as far as these calls go: it honours every filter in the address."""

    def __init__(self, *eps):
        self.rows, self.writes = {e["id"]: copy.deepcopy(e) for e in eps}, []

    def __call__(self, method, query, body=None, write=False):
        from urllib.parse import unquote
        out = []
        for r in self.rows.values():
            if all(self.hit(r, unquote(k), unquote(v)) for k, v in
                   (p.split("=", 1) for p in query.lstrip("?").split("&"))):
                out.append(r)
        if method == "PATCH":
            for r in out:
                r.update(copy.deepcopy(body))
                self.writes.append(body)
        return copy.deepcopy(out)

    def hit(self, r, k, v):
        if k in ("select", "order", "limit"):
            return True
        if k == "or":
            return any(self.hit(r, *c.split(".", 1)) for c in v.strip("()").split(","))
        x = r.get(k)
        if v == "is.null":
            return x is None
        if v == "not.is.null":
            return x is not None
        if v == "is.true":
            return x is True
        op, w = v.split(".", 1)
        if op == "in":
            return str(x) in w.strip("()").split(",")
        if op == "lt":
            return x is not None and str(x) < w if k != "ep_number" else x < int(w)
        return (str(x) != w) if op == "neq" else str(x) == w


def on(*eps):
    rail._request = Rows(*eps)
    return rail._request


print("who may be built")
ok("EP71 is never one of these", not A.started(ep(71)) and not A.passed(ep(71, passed=True)))
ok("a two-person episode is never one of these", not A.started(ep(format="two-way")))
for what, e, want in (
        ("a checked episode is taken", ep(passed=True), True),
        ("one whose script was never checked is not", ep(), False),
        ("one that was never started is not", ep(start=False), False),
        ("one with its red flag up is not", ep(passed=True, needs_look=True), False),
        ("one she approved the old way still is", ep(71, start=False, title_approved=True, script_read=True), True),
        ("old ticks don't get a started one past the check", ep(title_approved=True, script_read=True), False)):
    on(e)
    ok(what, bool(rail.claim_next("w")) is want)
for f in ("script_snapshot", "hook", "title", "byline", "script_notes"):
    e = ep(passed=True)
    e[f] += " more"
    on(e)
    ok(f"a word changed in {f} after the check: not taken", rail.claim_next("w") is None)
db = on(ep(passed=True))
stale = rail.list_queued()
db.rows["id72"].update(script_snapshot="other", updated_at="later")
rail.list_queued, was = (lambda: stale), rail.list_queued
ok("a word changed in the very moment of taking it: not taken", rail.claim_next("w") is None)
rail.list_queued = was
gone = {"status": "building", "claimed_by": "dead", "lease_until": "2020"}
on({**ep(passed=True), **gone})
ok("a crashed one is picked up again", bool(rail.reclaim_stale("w")))
on({**ep(), **gone})
ok("but not one with no check", rail.reclaim_stale("w") is None)

print("what has to be there to start")
ok("everything there", A.missing(ep()) == [])
for f, words in A.NEEDED:
    ok(f"without {words} it can't start", A.missing(ep(**{f: ""})) == [words] == A.missing(ep(**{f: None})))
db = on(ep(start=False))
ok("starting it is recorded", bool(rail.start_auto(ep(start=False), {"at": "x"})) and A.started(db.rows["id72"]))
ok("a second start on the old card does nothing", rail.start_auto(
    ep(start=False, updated_at="old"), {"at": "y"}) is None and
   db.rows["id72"]["build_state"]["auto_start"] == {"at": "x"})

print("the check, and what is written down")
folder = Path(tempfile.mkdtemp(prefix="t-auto-")) / "PP-EP72"
(folder / "docs").mkdir(parents=True)
art = folder / "docs/article.md"
art.write_text("ARTICLE", "utf-8")


class Prov:
    pp = folder.parent

    def dir(self, e):
        return folder

    def fetch_script(self, e, write=True):
        t = e["script_snapshot"]
        return t, E.hashlib.sha256(t.encode()).hexdigest() if hasattr(E, "hashlib") else A.sha(t), "the box"


E.assert_capture_for_script = lambda pp, nn: art
import render_ready               # noqa: E402
render_ready.pool_line_unused_longest = lambda d: ("L1", "", None)
saw = []


def verdict(*answers):
    """A pretend run of the check."""
    left = list(answers)

    def run(script, article, e, *, pool_id=None, say=None, log=None, fixer="yes", **k):
        saw.append((script, fixer))
        a = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(a, BaseException):
            raise a
        text = a or script
        return {"script": text, "tries": 0, "record": {
            "status": R.CHECKED, "script_sha256": A.sha(text), "fingerprint": A.fingerprint(e, text)}}
    R.run = run


E.log = lambda *a, **k: None
real_run = R.run
db = on(ep())
verdict(None)
E._check_in_the_drafting_pass(rail.get_episode("id72"), Prov())
r = db.rows["id72"]
ok("a pass is recorded as checked automatically", r["build_state"]["auto_script"]["status"]
   == "checked automatically" and A.passed(r), r)
TICKS = ("title_approved", "script_read", "script_approved_at", "words_approved_at")
ok("nothing of hers is ever ticked", not any(t in w for w in db.writes for t in TICKS))
n = len(saw)
E._check_in_the_drafting_pass(rail.get_episode("id72"), Prov())
ok("a script that has passed is not checked again", len(saw) == n)
db = on(ep())
verdict("A corrected script.")
E._check_in_the_drafting_pass(rail.get_episode("id72"), Prov())
ok("a corrected script is the one on the board, and it is the one that passed",
   db.rows["id72"]["script_snapshot"] == "A corrected script." and A.passed(db.rows["id72"]))
db = on(ep())


def sneaky(script, article, e, **k):
    db.rows["id72"].update(script_snapshot="Hers now.", updated_at="later")
    return {"script": script, "tries": 0, "record": {"fingerprint": A.fingerprint(e)}}


R.run = sneaky
E._check_in_the_drafting_pass(rail.get_episode("id72"), Prov())
ok("words she types during the check are kept, and not passed",
   db.rows["id72"]["script_snapshot"] == "Hers now." and not A.passed(db.rows["id72"]))
db = on(ep(script_edited_by_human_at="today"))
verdict(None)
E._check_in_the_drafting_pass(rail.get_episode("id72"), Prov())
ok("a script she has edited is checked but never rewritten", saw[-1][1] is None)
for what, e in (("a script still wrong after three tries", R.ScriptNotRight(["“ten” is wrong"])),
                ("a mistake in the article", R.ScriptNotRight(["it says 3 and 4"], "article")),
                ("her own edit that is wrong", R.ScriptNotRight(["x"], "hers")),
                ("a check that crashes", R.ReviewStopped("no")), ("any other crash", KeyError("x"))):
    db = on(ep())
    verdict(e)
    E._check_in_the_drafting_pass(rail.get_episode("id72"), Prov())
    r = db.rows["id72"]
    m = r.get("needs_look_message") or ""
    ok(f"{what}: it stops, says one thing to do, and is not passed",
       r.get("needs_look") is True and not A.passed(r) and m.count("The one thing to do") == 1
       and not re.search(r"\.py|\.json|Error|_", m), m)
    ok("   and the engine will not take it", rail.claim_next("w") is None)

print("inside the build")


class Ctx:
    mock = False
    id = "id72"

    def __init__(self, provider=None):
        self.provider = provider or Prov()
        self.refresh()
        self.state = self.ep["build_state"]

    def refresh(self):
        self.ep = rail.get_episode("id72")
        return self.ep

    def ep_set(self, f):
        self.ep = rail.set_fields(self.id, f)

    def save(self):
        rail.checkpoint(self.id, self.state)

    def stamp(self, k):
        self.state.setdefault("order", {})[k] = "now"
        self.save()

    def check_alive(self):
        pass


def go(f, *a):
    try:
        return f(*a)
    except Exception as x:                                             # noqa: BLE001
        return x


db = on(ep(passed=True))
c = Ctx()
E.step_script_sync(c)
ok("a checked script is locked without her approval being written",
   db.rows["id72"].get("script_locked_at") and not any(t in w for w in db.writes for t in TICKS), db.writes)
db = on(ep(passed=True))
db.rows["id72"]["script_snapshot"] += " One more."
verdict(None)
n = len(saw)
c = Ctx()
E.step_script_sync(c)
ok("a script changed after it passed is checked again before anything else",
   len(saw) == n + 1 and A.passed(db.rows["id72"]))
db.rows["id72"]["script_snapshot"] += " And again."
verdict(R.ReviewStopped("no"))
ok("and if that check can't finish, the build stops", isinstance(go(E.step_script_sync, Ctx()), E.EngineFlag))
ok("the script gate refuses it too", isinstance(go(E.assert_script_gate, Ctx().ep), E.EngineFlag))
ok("the old gate is as it was for EP71", isinstance(go(E.assert_script_gate, ep(71)), E.EngineFlag))

from test_heygen_send import Pretend                                     # noqa: E402
jobs = [None]
H.JOBS = Path(tempfile.mkdtemp(prefix="t-jobs-"))


def with_heygen(h):
    H.RealHeyGen = lambda: h
    H.JOBS = Path(tempfile.mkdtemp(prefix="t-jobs-"))
    H.Sender.__init__.__defaults__ = (*H.Sender.__init__.__defaults__[:-1], lambda n: None)
    H.SEND_TIMEOUT_S = 0
    return h


h = with_heygen(Pretend())
db = on(ep(passed=True))
c = Ctx()
r = go(E.step_render_gate, c)
row = db.rows["id72"]
ok("the build asks HeyGen by itself, once", h.sends == 1 and row.get("heygen_video_id") == "vid1"
   and row.get("render_started_at"), (r, row))
ok("and has read back what HeyGen was given", row["build_state"]["heygen"].get("verified"))
go(E.step_render_gate, Ctx())
ok("the step run again sends nothing", h.sends == 1)
ok("a video ready to collect is let through", go(E.watch_sent_video, Ctx(), 0) is True)
h.do = lambda t, i: {"status": "failed", "failure_message": "bad day"} if t == H.T_VIDEO else {}
r = go(E.watch_sent_video, Ctx(), E.CONNECTOR_POLLS - 1)
ok("a video HeyGen could not make stops and asks, and is not asked for again",
   isinstance(r, E.EngineFlag) and "bad day" in str(r) and h.sends == 1, r)
L = render_ready.midroll_pool()
earlier = folder.parent / "PP-EP67/docs"
earlier.mkdir(parents=True)
(earlier / "spoken-words.txt").write_text(f"One.\n\n{L['L7']}\n\nTwo.\n", "utf-8")


def with_line(lid, **more):
    e = ep(**more)
    e["script_snapshot"] += "\n\n" + L[lid]
    e["build_state"]["auto_script"] = {"fingerprint": A.fingerprint(e), "script_sha256": A.sha(e["script_snapshot"])}
    return e


h = with_heygen(Pretend())
db = on(with_line("L7"))
r = go(E.step_render_gate, Ctx())
ok("a like-and-subscribe line used five episodes ago: stopped BEFORE anything is sent (EP76)",
   isinstance(r, E.EngineFlag) and "PP-EP67" in str(r) and h.sends == 0
   and not db.rows["id72"].get("render_started_at"), (r, h.sends))
db = on(with_line("L8"))
r = go(E.step_render_gate, Ctx())
ok("CONTROL: a fresh line is sent, once", h.sends == 1 and db.rows["id72"].get("heygen_video_id"), r)
db = on(with_line("L7", heygen_video_id="v", render_started_at="then"))
r = go(E.assert_midroll_is_fresh, Ctx())
ok("a video already made is not stopped by it", r is None, repr(r))
h = with_heygen(Pretend(credits=3))
db = on(ep(passed=True))
r = go(E.step_render_gate, Ctx())
row = db.rows["id72"]
ok("too few credits: the copy and paste steps, with the reason", h.sends == 0 and
   row["build_state"]["heygen"]["status"] == "manual" and "credits" in row["build_state"]["heygen"]["why"]
   and not row.get("render_started_at"), (r, row))
h = with_heygen(Pretend(lose=True, makes=False))
db = on(ep(passed=True))
r = go(E.step_render_gate, Ctx())
ok("a lost answer is a question for Jodie", isinstance(r, E.EngineFlag) and h.sends == 1, r)

print("the board and the engine ask the same questions")
js = (HERE.parent / "app.js").read_text(encoding="utf-8")
ok("the same first episode", f"AUTO_FIRST_EP = {A.FIRST_EP};" in js)
ok("the same five things", re.findall(r'\["(\w+)", "([^"]+)"\]',
   js[js.index("const AUTO_NEEDS"):js.index("function isAuto")]) == list(A.NEEDED))

print(f"\n{'ALL PASS' if not bad else str(len(bad)) + ' FAILED: ' + '; '.join(bad)}")
raise SystemExit(1 if bad else 0)
