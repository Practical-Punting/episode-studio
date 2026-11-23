"""heavy_slot.py — HOW MANY HEAVY JOBS RUN AT ONCE, AND THE GATE THAT ENFORCES IT.

    import heavy_slot
    with heavy_slot.hold(ep_id, "PP-EP64-… assembly (pass A)"):
        ...one CPU-heavy job: an ffmpeg encode, a Chromium render, the QC decode...

WHY THIS EXISTS (Jodie, 23 Nov 2026 — PLAN-multi-episode-engine.md, approved with the
addition that EVERY heavy step takes its turn, "essential, not a follow-up"):

1. 🔴 `render_lock` ALONE DOES NOT SEPARATE TWO EPISODES IN ONE PROCESS. It records the
   locks this PROCESS owns (`render_lock._HELD`) and hands any second `hold()` from the
   same process a BORROWED handle — by design, so a nested hold cannot wait on itself.
   With one engine juggling several episodes, that means EP65's assembly would walk
   straight in while EP64's is mid-encode. So the in-process turn is decided HERE, by
   episode, and only the winner touches the file lock — which is still what keeps a
   two-way session's tools (another process) off the machine at the same time.

2. THE NUMBER LIVES IN ONE FILE, `engine/capacity.json`, read fresh at every hold, so a
   change needs no restart. MEASURED 23 Nov 2026 (EP62's real pass A, to scratch): 70-88 s
   alone; two at once 188 s for both — SLOWER than one after the other. Hence 1.

THE RULES IT KEEPS:
- An episode's turn is RE-ENTRANT across that episode's own threads (the assembly side
  stream builds the e-book and thumbnail during that episode's assembly). Another
  episode waits.
- Slot 1 is the shared file lock every PP tool uses. If the setting is ever raised, slots
  2+ use their own lock files beside it; outside tools still only know slot 1.
- It never steals, kills or clears anything. A stale file lock surfaces as
  `render_lock.LockStale`; the callers turn that into a plain-English flag
  (`stale_text`). The module's own text names a shell command and may never reach
  Jodie (docs/PP-operator-box-rule.md).
- Waiting is announced (`on_wait(who, waited_s)`), because anything that waits must say
  so — the board subtracts the wait from the step's budget instead of calling it stuck.
- 🔴 NEVER WRAP A TOOL THAT TAKES THE LOCK ITSELF (repeated_words, the two-way masters /
  words / film-QC tools). The child would wait on its own parent forever — 35 minutes of
  exactly that on the Shorts pilot, 18 Nov. `test_heavy_steps_take_the_slot.py` checks it.
"""
from __future__ import annotations

import json
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import render_lock

SETTINGS_FILE = Path(__file__).resolve().parent / "capacity.json"
DEFAULTS = {"heavy_jobs_at_once": 1, "episodes_at_once": 2, "writers_at_once": 2}
SAY_EVERY_S = 60.0
POLL_S = 5.0

FILE_WAIT_WHO = "another heavy job on this laptop"
"""What the board says when the wait is for the FILE lock — a holder in another process
(a two-way session's tool, or anything else that runs render_lock). One home: engine.py's
WAITING_ON_OTHER_LINE is this value."""


# ── the settings ─────────────────────────────────────────────────────────────────
def settings(path: Path | None = None) -> tuple[dict, list[str]]:
    """(values, problems). A missing or unreadable file, or a bad value, falls back to the
    DEFAULT for that key and is reported in `problems` — every default is the safe end
    (one heavy job, two episodes), so a typo can only make the studio slower, never let
    two encoders collide."""
    p = Path(path) if path else SETTINGS_FILE
    out, problems = dict(DEFAULTS), []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return out, [f"{p.name} is missing — using the safe defaults {DEFAULTS}"]
    except (OSError, ValueError) as e:
        return out, [f"{p.name} could not be read ({e}) — using the safe defaults"]
    for k, dflt in DEFAULTS.items():
        v = data.get(k, dflt)
        if isinstance(v, bool) or not isinstance(v, int) or v < 1:
            problems.append(f"{p.name}: {k} must be a whole number of 1 or more, "
                            f"got {v!r} — using {dflt}")
            v = dflt
        out[k] = v
    return out, problems


def heavy_limit() -> int:
    return settings()[0]["heavy_jobs_at_once"]


# ── per-thread hooks: the engine's run_step tells the board about waits ────────────
_local = threading.local()


def set_hooks(on_wait=None, on_granted=None) -> None:
    _local.on_wait, _local.on_granted = on_wait, on_granted


def clear_hooks() -> None:
    _local.on_wait = _local.on_granted = None


def _call(fn, *a) -> None:
    """Bookkeeping may not fail a build (a rail blip forty minutes into a legitimate
    wait would otherwise kill a step doing nothing wrong)."""
    if fn is None:
        return
    try:
        fn(*a)
    except Exception:                                                  # noqa: BLE001
        pass


# ── the in-process gate ──────────────────────────────────────────────────────────
_cond = threading.Condition()
_slots: dict[int, dict] = {}       # slot index -> {key, job, depth, ready, lock}


def _slot_path(i: int, base: str | None) -> str | None:
    if i == 0:
        return base                    # None = render_lock's own shared path
    return f"{base or render_lock.lock_path()}.slot{i + 1}"


def holders() -> list[str]:
    """What holds the machine right now, in THIS process (for the board and the log)."""
    with _cond:
        return [s["job"] for _, s in sorted(_slots.items())]


@contextmanager
def hold(key, job: str, *, path: str | None = None, limit: int | None = None,
         on_wait=None, on_granted=None, say=None):
    """Take `key`'s turn for one heavy job. `key` is the episode (its rail id); the same
    key may enter from several threads at once, a different key waits for a free slot."""
    on_wait = on_wait if on_wait is not None else getattr(_local, "on_wait", None)
    on_granted = on_granted if on_granted is not None else getattr(_local, "on_granted", None)
    n = limit or heavy_limit()
    t0 = time.monotonic()
    said = -SAY_EVERY_S
    idx = first = None
    while True:
        with _cond:
            mine = next((i for i, s in _slots.items() if s["key"] == key), None)
            if mine is not None and _slots[mine]["ready"]:
                _slots[mine]["depth"] += 1
                idx, first = mine, False
                break
            if mine is None:
                free = next((i for i in range(n) if i not in _slots), None)
                if free is not None:
                    _slots[free] = {"key": key, "job": job, "depth": 1, "ready": False,
                                    "lock": None}
                    idx, first = free, True
                    break
            busy = "; ".join(s["job"] for _, s in sorted(_slots.items()))
            _cond.wait(POLL_S)
        if time.monotonic() - said >= SAY_EVERY_S:
            said = time.monotonic()
            waited = time.monotonic() - t0
            if say:
                _call(say, f"waiting for a turn on the machine: {busy} "
                           f"({int(waited // 60)} min so far)")
            _call(on_wait, f"{busy} to finish", waited)

    if first:
        def file_say(msg, **_kw):
            if say:
                _call(say, msg)
            # render_lock also says "render lock: HELD by …" on success — that is not
            # a wait, and marking it as one would flash "waiting" on the board.
            if str(msg).startswith("waiting"):
                _call(on_wait, FILE_WAIT_WHO, time.monotonic() - t0)
        lk = render_lock.hold("PP", job, path=_slot_path(idx, path), say=file_say)
        try:
            lk.__enter__()
        except BaseException:
            with _cond:
                del _slots[idx]
                _cond.notify_all()
            raise
        with _cond:
            _slots[idx]["lock"], _slots[idx]["ready"] = lk, True
            _cond.notify_all()
    _call(on_granted)
    try:
        yield idx
    finally:
        with _cond:
            s = _slots[idx]
            s["depth"] -= 1
            last = s["depth"] == 0
            if last:
                s["ready"] = False         # nobody joins a turn that is ending
        if last:
            # 🔴 THE FILE LOCK GOES BACK BEFORE THE SLOT IS FREED. The other order lets
            # the next episode call render_lock while _HELD still says this process owns
            # it — and render_lock would hand it a BORROWED handle: two encoders at once.
            try:
                s["lock"].__exit__(None, None, None)
            finally:
                with _cond:
                    del _slots[idx]
                    _cond.notify_all()


# ── the writer turn: how many headless commissions run at once ────────────────────
# Every commission is a `claude -p` on Jodie's Max SUBSCRIPTION (never an API wallet —
# commission.assert_subscription_wallet). Several at once spend her allowance faster and
# can lock HER out of working. `writers_at_once` in capacity.json (2, a GUESS to measure).
# In-process only: the engine is the one place that commissions headlessly.
_wcond = threading.Condition()
_writers = {"n": 0}


@contextmanager
def writer_turn(what: str, say=None):
    t0 = time.monotonic()
    said = -SAY_EVERY_S
    while True:
        with _wcond:
            limit = settings()[0]["writers_at_once"]
            if _writers["n"] < limit:
                _writers["n"] += 1
                break
            busy = _writers["n"]
            _wcond.wait(POLL_S)
        if say and time.monotonic() - said >= SAY_EVERY_S:
            said = time.monotonic()
            _call(say, f"    waiting for a free writer for {what} ({busy} already writing, "
                       f"{int((time.monotonic() - t0) // 60)} min so far)")
    try:
        yield
    finally:
        with _wcond:
            _writers["n"] -= 1
            _wcond.notify_all()


def writers_now() -> int:
    with _wcond:
        return _writers["n"]


# ── plain-English failures (the module's own text names a shell command) ──────────
def _clean(text) -> str:
    return str(text or "").replace("\\", " ").replace("/", " ")


def stale_text(holder: dict | None) -> str:
    h = holder or {}
    quiet = int((h.get("age_s") or 0) // 60)
    what = _clean(h.get("job")) or "a heavy job"
    return ("I'm ready for this episode's next heavy step, but another heavy job on this "
            f"laptop ({what}) still has the machine and it has stopped responding — no "
            f"sign of life from it for about {quiet} minutes.\n\n"
            "Only one heavy job can run at a time. If I started anyway they would fight "
            "over the machine and one of the files could be damaged halfway through, so I "
            "stopped instead.\n\n"
            "Nothing has been lost and nothing has been spent — this episode is exactly "
            "where it was.\n\n"
            "THIS IS A FAULT IN THE STUDIO, NOT SOMETHING TO FIX ON THE BOARD. Please tell "
            "whoever looks after the engine that the other heavy job has stopped. Once "
            "they have sorted it, clear this flag and I'll pick this straight back up.")


def busy_text(holder: dict | None) -> str:
    what = _clean((holder or {}).get("job")) or "another heavy job"
    return ("Another heavy job on this laptop is still running "
            f"({what}) and I waited as long as I'm allowed to. Only one heavy job runs at "
            "a time.\n\nNothing has been lost and nothing has been spent. Clear this flag "
            "once it has finished and I'll carry on from here.")
