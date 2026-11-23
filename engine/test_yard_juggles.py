#!/usr/bin/env python3
"""ONE ENGINE, SEVERAL EPISODES — the yard juggles (Jodie, 23 Nov 2026).

    python engine/test_yard_juggles.py

Drives the REAL `_run_yard` / `_acquire_yard` / `_yard_worker` / `_draft_loop` against an
in-memory rail, with each episode's work replaced by a script of what it does (wait on
Jodie, take a heavy turn, crash). The per-episode code (`_work_episode`) is the old loop
lifted out unchanged and is covered by the suites that already drive it.

THE CONTROL is the old shape — one loop carrying one episode — run against the same
story: while EP64 waits on Jodie, EP65 does nothing. Every case below is measured
against it.

Nothing here touches the real rail, an episode folder, the network or the shared lock.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:                                                  # noqa: BLE001
        pass

TMP = Path(tempfile.mkdtemp(prefix="pp-yard-"))
os.environ["EQUEST_RENDER_LOCK"] = str(TMP / "render.lock")      # never the real lock

import engine                                                         # noqa: E402
import heavy_slot                                                     # noqa: E402

heavy_slot.POLL_S = 0.02
PASS, FAIL = [], []


def case(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(f"  {'ok  ' if ok else '!!  '}{name}")
    if not ok and detail:
        print(f"      {detail}")


# ── an in-memory rail: only what the yard's scheduler calls ─────────────────────
class FakeRail:
    WORKING = {"building", "rendering", "assembling", "revising"}
    RailUnavailable = engine.rail.RailUnavailable

    def __init__(self, rows):
        self.rows = {r["id"]: dict(r) for r in rows}
        self.lock = threading.Lock()

    def in_flight(self, worker):
        with self.lock:
            return [dict(r) for r in self.rows.values()
                    if r["status"] in self.WORKING | {"awaiting_render", "awaiting_cover"}
                    and ((r.get("claimed_by") or "") == worker
                         or (r.get("claimed_by") or "").startswith(worker + " ("))]

    def heartbeat(self, id, worker, lease_secs=180):
        with self.lock:
            r = self.rows[id]
            return dict(r) if r.get("claimed_by") == worker else None

    def get_episode(self, id):
        with self.lock:
            return dict(self.rows[id])

    def reclaim_stale(self, worker, lease_secs=180):
        return None

    def claim_next(self, worker, lease_secs=180):
        with self.lock:
            for r in sorted(self.rows.values(), key=lambda r: r["ep_number"]):
                if r["status"] == "queued" and r.get("ready"):
                    r.update(status="building", claimed_by=worker)
                    return dict(r)
        return None

    def finish(self, id):
        with self.lock:
            self.rows[id].update(status="awaiting_approval", claimed_by=None)


def rows(*nums):
    return [{"id": f"id{n}", "ep_number": n, "status": "queued", "ready": True}
            for n in nums]


# What each episode does, as (kind, seconds) steps: "work", "heavy", "jodie", "crash".
EVENTS = []
EV_LOCK = threading.Lock()


def ev(*a):
    with EV_LOCK:
        EVENTS.append((time.monotonic(), threading.current_thread().name) + a)


def fake_work_factory(fake, scripts):
    def _work_episode(ep, provider, watch, mock):
        n = ep["ep_number"]
        for kind, secs in scripts.get(n, [("work", 0.2)]):
            if kind == "work":
                ev(n, "work", "start"); time.sleep(secs); ev(n, "work", "end")
            elif kind == "heavy":
                with heavy_slot.hold(ep["id"], f"PP-EP{n} assembly"):
                    ev(n, "heavy", "start"); time.sleep(secs); ev(n, "heavy", "end")
            elif kind == "jodie":
                ev(n, "jodie", "start"); time.sleep(secs); ev(n, "jodie", "end")
            elif kind == "crash":
                ev(n, "crash", "start")
                raise RuntimeError("simulated fault")
        fake.finish(ep["id"])
        ev(n, "done", "")
    return _work_episode


def run_yard_for(fake, scripts, seconds, cap=2, draft_hook=None, code_change_at=None,
                 new_episode_at=None):
    """Run the real _run_yard for a while in a thread, then stop it with a code change."""
    EVENTS.clear()
    saved = {k: getattr(engine, k) for k in
             ("rail", "_work_episode", "_code_changed", "episodes_at_once", "_draft_watch",
              "_a_brand_new_episode_is_waiting", "_a_draft_is_ready_to_retry",
              "RealProvider", "_why_idle", "_stage8_watch", "FAST_DRAFT_SECS", "log")}
    engine.rail = fake
    engine._work_episode = fake_work_factory(fake, scripts)
    engine.episodes_at_once = lambda: cap
    engine._why_idle = lambda: None
    engine._stage8_watch = lambda: None
    engine.log = lambda *a, **k: None
    engine.RealProvider = lambda *_a, **_k: object()
    engine.FAST_DRAFT_SECS = 0.05
    t_new = (time.monotonic() + new_episode_at) if new_episode_at is not None else None
    pasted = {"done": False}

    def _new(_p):
        # a new episode is pasted mid-build, once: the fast question says so
        if t_new and not pasted["done"] and time.monotonic() > t_new:
            pasted["done"] = True
            return 91
        return None
    engine._a_brand_new_episode_is_waiting = _new
    engine._a_draft_is_ready_to_retry = lambda p: None
    engine._draft_watch = draft_hook or (lambda p: None)
    t_stop = time.monotonic() + (code_change_at if code_change_at is not None else seconds)
    engine._code_changed = lambda: ("engine.py" if time.monotonic() > t_stop else None)
    engine.DRAINING.clear()
    engine._CRASHED_UNTIL.clear()
    t0 = time.monotonic()
    th = threading.Thread(target=engine._run_yard, args=(object(), False), name="main-yard")
    th.start()
    th.join(seconds + 30)
    for k, v in saved.items():
        setattr(engine, k, v)
    engine.DRAINING.clear()
    return th.is_alive(), t0


def span(n, kind):
    s = [t for t, _th, en, k, ph in EVENTS if en == n and k == kind and ph == "start"]
    e = [t for t, _th, en, k, ph in EVENTS if en == n and k == kind and ph == "end"]
    return (s[0], e[0]) if s and e else None


engine.YARD_POLL_S = 0.05          # the yard's real poll is 15 s
engine.DRAFT_POLL_S = 0.05

# ── CONTROL: the old shape — one loop, one episode at a time ───────────────────
print("-- CONTROL: one loop carrying one episode at a time --")
EVENTS.clear()
scripts = {64: [("work", 0.2), ("jodie", 1.5), ("work", 0.2)],
           65: [("work", 0.2), ("heavy", 0.3), ("work", 0.2)]}
fake = FakeRail(rows(64, 65))
w = fake_work_factory(fake, scripts)
t0 = time.monotonic()
for n in (64, 65):                         # what the single loop did, in order
    w(fake.claim_next("W"), None, True, False)
s64, s65 = span(64, "jodie"), span(65, "work")
case("CONTROL — with one loop, EP65 did NOT start until EP64's wait on Jodie ended",
     s64 and s65 and s65[0] >= s64[1], f"{s64} {s65}")
print("   (so the yard below is measured against a real stall)\n")

# ── 1. two episodes at once: EP65 works while EP64 waits on Jodie ───────────────
print("-- 1. the yard: one waits, the other works --")
fake = FakeRail(rows(64, 65))
alive, t0 = run_yard_for(fake, scripts, seconds=4)
s64, w65 = span(64, "jodie"), span(65, "work")
h65 = span(65, "heavy")
case("the engine exited cleanly after the code change (drained, not stuck)", not alive)
case("🔴 EP65 started working WHILE EP64 was waiting on Jodie",
     s64 and w65 and w65[0] < s64[1], f"jodie64={s64} work65={w65}")
case("…and EP65 even took its heavy turn during that wait",
     s64 and h65 and h65[0] < s64[1], f"jodie64={s64} heavy65={h65}")
names = {th for _t, th, *_ in EVENTS}
case("each episode ran on its own worker, named for it",
     {"PP-EP64", "PP-EP65"} <= names, str(names))
case("both reached the four approvals",
     all(fake.rows[f"id{n}"]["status"] == "awaiting_approval" for n in (64, 65)))

# ── 2. heavy turns never overlap across episodes ─────────────────────────────────
print("\n-- 2. heavy jobs take turns --")
scripts2 = {n: [("heavy", 0.4)] for n in (70, 71)}
fake = FakeRail(rows(70, 71))
run_yard_for(fake, scripts2, seconds=4)
a, b = span(70, "heavy"), span(71, "heavy")
case("🔴 two episodes' heavy jobs never ran at the same time",
     a and b and (a[1] <= b[0] or b[1] <= a[0]), f"{a} {b}")

# ── 3. the cap ───────────────────────────────────────────────────────────────────
print("\n-- 3. episodes_at_once --")
scripts3 = {n: [("jodie", 1.2)] for n in (80, 81, 82)}
fake = FakeRail(rows(80, 81, 82))
run_yard_for(fake, scripts3, seconds=6, cap=2)
starts = sorted((span(n, "jodie") or (9e9, 9e9))[0] for n in (80, 81, 82))
ends = sorted((span(n, "jodie") or (9e9, 9e9))[1] for n in (80, 81, 82))
case("with a cap of 2, the third episode starts only after one of the first two is done",
     starts[2] >= ends[0] - 0.05, f"starts={starts} ends={ends}")
case("…and all three got done", all(fake.rows[f"id{n}"]["status"] == "awaiting_approval"
                                    for n in (80, 81, 82)))
fake = FakeRail(rows(83, 84, 85))
run_yard_for(fake, {n: [("jodie", 1.2)] for n in (83, 84, 85)}, seconds=4, cap=3)
st = [span(n, "jodie") for n in (83, 84, 85)]
case("with a cap of 3, all three run at once",
     all(st) and max(s[0] for s in st) < min(s[1] for s in st), str(st))

# ── 4. the drafting worker writes while episodes build ──────────────────────────
print("\n-- 4. scripts are drafted during a build --")
drafts = []
fake = FakeRail(rows(90))
run_yard_for(fake, {90: [("jodie", 1.5)]}, seconds=3, new_episode_at=0.6,
             draft_hook=lambda p: drafts.append(time.monotonic()))
j = span(90, "jodie")
case("🔴 a script was drafted for a newly pasted episode WHILE another was being worked",
     j and any(j[0] < d < j[1] for d in drafts), f"jodie={j} drafts={drafts[:3]}")

# ── 5. a crash in one worker does not stop the others ───────────────────────────
print("\n-- 5. one worker's crash is its own --")
fake = FakeRail(rows(94, 95))
run_yard_for(fake, {94: [("crash", 0)], 95: [("work", 0.3), ("work", 0.3)]}, seconds=3)
case("EP95 finished although EP94's worker crashed",
     fake.rows["id95"]["status"] == "awaiting_approval")
case("EP94 is left safe where it was (still claimed, not lost) and on a cooldown",
     fake.rows["id94"]["status"] == "building")

# ── 6. the drain: nothing new starts after a code change ─────────────────────────
print("\n-- 6. a code change drains --")
fake = FakeRail(rows(96, 97))
fake.rows["id97"]["ready"] = False                   # not claimable yet
th_box = {}


def make_97_ready_later():
    time.sleep(1.0)
    with fake.lock:
        fake.rows["id97"]["ready"] = True


threading.Thread(target=make_97_ready_later, daemon=True).start()
alive, _ = run_yard_for(fake, {96: [("work", 1.5)], 97: [("work", 0.2)]}, seconds=4,
                        code_change_at=0.5)
case("the episode in flight finished its work before the engine exited",
     fake.rows["id96"]["status"] == "awaiting_approval")
case("🔴 an episode that became ready DURING the drain was not started",
     fake.rows["id97"]["status"] == "queued", fake.rows["id97"]["status"])
case("…and the engine exited once the drain was done", not alive)

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
for f in FAIL:
    print(f"  FAILED: {f}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if FAIL else 0)
