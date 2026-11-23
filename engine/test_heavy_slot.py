#!/usr/bin/env python3
"""ONE HEAVY JOB AT A TIME — BY EPISODE, INSIDE ONE ENGINE (heavy_slot.py, 23 Nov 2026).

    python engine/test_heavy_slot.py

THE CONTROL COMES FIRST and it is the reason the module exists: render_lock on its own,
asked twice from ONE process, lets the second caller straight in with a borrowed handle.
That is correct for a nested hold and wrong for two episodes — and once one engine carries
several episodes, two episodes ARE one process. Every other case is measured against it.

Real threads, real timing, real lock files — in a throwaway temp directory. Nothing here
touches the shared lock, the rail, the network or an episode.
"""
from __future__ import annotations

import json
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

TMP = Path(tempfile.mkdtemp(prefix="pp-heavyslot-"))
LOCK = TMP / "render.lock"
os.environ["EQUEST_RENDER_LOCK"] = str(LOCK)       # never the real shared lock

import render_lock                                                    # noqa: E402
import heavy_slot                                                     # noqa: E402

render_lock.POLL_S = 0.1
heavy_slot.POLL_S = 0.05
heavy_slot.SAY_EVERY_S = 0.0
PASS, FAIL = [], []


def case(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(f"  {'ok  ' if ok else '!!  '}{name}")
    if not ok and detail:
        print(f"      {detail}")


def overlap(holder_fn, keys, work_s=0.4):
    """Run holder_fn(key) in one thread per key; return the intervals each was inside."""
    spans, errs = {}, []

    def run(k):
        try:
            with holder_fn(k):
                t0 = time.monotonic()
                time.sleep(work_s)
                spans[k] = (t0, time.monotonic())
        except Exception as e:                                         # noqa: BLE001
            errs.append(repr(e))

    ts = [threading.Thread(target=run, args=(k,)) for k in keys]
    for t in ts:
        t.start()
        time.sleep(0.05)
    for t in ts:
        t.join(20)
    return spans, errs


def max_concurrent(spans):
    pts = sorted([(a, 1) for a, _ in spans.values()] + [(b, -1) for _, b in spans.values()],
                 key=lambda x: (x[0], x[1]))
    cur = best = 0
    for _, d in pts:
        cur += d
        best = max(best, cur)
    return best


# ── 1. CONTROL: render_lock alone does NOT keep two episodes apart in one process ──
print("-- CONTROL: the shared module on its own, two 'episodes' in one process --")
spans, errs = overlap(lambda k: render_lock.hold("PP", f"EP{k} assembly", say=None),
                      ["64", "65"])
case("CONTROL — with render_lock alone, the two 'episodes' RAN AT THE SAME TIME",
     max_concurrent(spans) == 2 and not errs, f"spans={spans} errs={errs}")
print("   (so the gate below fixes a real collision, not an assumed one)\n")
for p in (LOCK, Path(str(LOCK) + ".beat")):
    p.unlink(missing_ok=True)

# ── 2. heavy_slot: different episodes take turns ────────────────────────────────
print("-- heavy_slot, one turn (the measured setting) --")
spans, errs = overlap(lambda k: heavy_slot.hold(k, f"EP{k} assembly", limit=1),
                      ["64", "65", "66"])
case("🔴 three episodes, one turn: never two inside at once",
     len(spans) == 3 and max_concurrent(spans) == 1 and not errs,
     f"max={max_concurrent(spans)} spans={len(spans)} errs={errs}")
case("…and the shared lock file is gone afterwards", not LOCK.exists())

# ── 3. the same episode's own threads share its turn ───────────────────────────
print("\n-- the same episode from two threads (assembly + the side stream) --")
spans, errs = overlap(lambda _k: heavy_slot.hold("64", "EP64 work", limit=1), ["a", "b"])
case("the same episode's second thread is NOT made to wait on itself",
     max_concurrent(spans) == 2 and not errs, f"spans={spans} errs={errs}")

# and while EP64 holds through two threads, EP65 still waits for BOTH to finish
order = []
inside64 = threading.Event()


def ep64_side():
    with heavy_slot.hold("64", "EP64 e-book (side)", limit=1):
        inside64.set()
        time.sleep(0.6)
        order.append(("64-side-out", time.monotonic()))


def ep65():
    inside64.wait(5)
    with heavy_slot.hold("65", "EP65 cards", limit=1):
        order.append(("65-in", time.monotonic()))


with heavy_slot.hold("64", "EP64 assembly", limit=1):
    ta, tb = threading.Thread(target=ep64_side), threading.Thread(target=ep65)
    ta.start(); tb.start()
    inside64.wait(5)
    time.sleep(0.1)
    order.append(("64-main-out", time.monotonic()))
ta.join(10); tb.join(10)
names = [n for n, _ in sorted(order, key=lambda x: x[1])]
case("🔴 EP65 waits until EVERY one of EP64's threads is out (main AND side)",
     names == ["64-main-out", "64-side-out", "65-in"], str(names))

# ── 4. the next holder gets a REAL file lock, never a borrowed one ─────────────
print("\n-- hand-over --")
tokens = []
for k in ("70", "71"):
    with heavy_slot.hold(k, f"EP{k}", limit=1):
        h = render_lock.read_holder() or {}
        tokens.append((h.get("job"), bool(h.get("token"))))
case("each episode in turn owns the file lock itself (its own job name on it)",
     tokens == [("EP70", True), ("EP71", True)], str(tokens))

# ── 5. a raised setting really does allow two, and uses a second lock file ─────
print("\n-- heavy_jobs_at_once = 2 --")
seen_files = []


def two(k):
    class _C:
        def __enter__(s):
            s.cm = heavy_slot.hold(k, f"EP{k}", limit=2)
            idx = s.cm.__enter__()
            seen_files.append(idx)
            return idx

        def __exit__(s, *a):
            return s.cm.__exit__(*a)
    return _C()


spans, errs = overlap(two, ["80", "81", "82"], work_s=0.5)
case("with two turns: two episodes run together, the third waits",
     max_concurrent(spans) == 2 and len(spans) == 3 and not errs,
     f"max={max_concurrent(spans)} errs={errs}")
case("…and the second turn used its OWN lock file (slot 2), not the shared one",
     1 in seen_files, str(seen_files))
case("…and no slot-2 lock is left behind", not Path(str(LOCK) + ".slot2").exists())

# ── 6. a failure inside the turn gives the machine back ────────────────────────
print("\n-- failure inside a turn --")
try:
    with heavy_slot.hold("90", "EP90 broken render", limit=1):
        raise RuntimeError("ffmpeg died")
except RuntimeError:
    pass
spans, errs = overlap(lambda k: heavy_slot.hold(k, f"EP{k}", limit=1), ["91"])
case("an exception inside a turn releases it (the next episode gets in)",
     "91" in spans and not LOCK.exists(), f"{spans} {errs}")

# ── 7. the wait is ANNOUNCED, naming what holds the machine ────────────────────
print("\n-- the board hears about the wait --")
heard, granted = [], []
gate = threading.Event()


def holder():
    with heavy_slot.hold("95", "PP-EP95 assembly (pass A)", limit=1):
        gate.set()
        time.sleep(0.5)


th = threading.Thread(target=holder)
th.start()
gate.wait(5)
with heavy_slot.hold("96", "PP-EP96 card render", limit=1,
                     on_wait=lambda who, s: heard.append((who, s)),
                     on_granted=lambda: granted.append(True)):
    pass
th.join(5)
case("while waiting, on_wait names the episode that has the machine",
     bool(heard) and "PP-EP95 assembly (pass A)" in heard[0][0], str(heard[:2]))
case("…and on_granted fires once the turn is given", granted == [True], str(granted))

# a broken board hook may not fail the turn
with heavy_slot.hold("97", "EP97", limit=1, on_granted=lambda: 1 / 0):
    survived = True
case("a hook that throws does not fail the heavy job", survived)

# ── 8. the settings file: one home, safe when wrong ────────────────────────────
print("\n-- capacity.json --")
real, probs = heavy_slot.settings()
case("the committed capacity.json says heavy_jobs_at_once = 1 (the measured value)",
     real["heavy_jobs_at_once"] == 1 and not probs, f"{real} {probs}")
bad = TMP / "capacity.json"
bad.write_text(json.dumps({"heavy_jobs_at_once": 0, "episodes_at_once": "three",
                           "writers_at_once": True}), encoding="utf-8")
vals, probs = heavy_slot.settings(bad)
case("bad values fall back to the SAFE defaults, and each one is reported",
     vals == heavy_slot.DEFAULTS and len(probs) == 3, f"{vals} {probs}")
vals, probs = heavy_slot.settings(TMP / "nope.json")
case("a missing file falls back to the safe defaults, and says so",
     vals == heavy_slot.DEFAULTS and probs and "missing" in probs[0], str(probs))
bad.write_text("{ not json", encoding="utf-8")
vals, probs = heavy_slot.settings(bad)
case("an unreadable file falls back too", vals == heavy_slot.DEFAULTS and probs, str(probs))

# ── 9. the operator's words ─────────────────────────────────────────────────────
msg = heavy_slot.stale_text({"job": r"PP-EP64 C:\x assembly", "age_s": 1800})
case("the stale message carries no backslash, path, or shell command",
     not any(t in msg for t in ("\\", "/", "--force", "python ", "render_lock", ".lock")),
     msg)

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
for f in FAIL:
    print(f"  FAILED: {f}")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(1 if FAIL else 0)
