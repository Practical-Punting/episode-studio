#!/usr/bin/env python3
"""THE TWO OTHER SHARED THINGS TAKE TURNS TOO (23 Nov 2026, PLAN-multi-episode-engine.md).

    python engine/test_writer_and_hf_turns.py

1. WRITERS. Several episodes in one engine now commission at once (the drafting worker
   writes the next script while another episode's cards are written). Each writer is a
   `claude -p` on Jodie's subscription, so `writers_at_once` (capacity.json) caps them.
   CONTROL: with no turn, three writers run together.
2. HIGGSFIELD. hf_guard records what the SHARED balance moved by around each create, so
   two episodes creating at once each see the other's charge (EP57: quoted 88, ledger
   113.5/110). Every create goes through `_hf_create`; its guarded_create must sit inside
   `with _HF_TURN`. Asked of the syntax tree. CONTROL: the code before this change.
Nothing here spawns a writer, spends a credit or touches the rail.
"""
from __future__ import annotations

import ast
import subprocess
import sys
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
import heavy_slot                                                     # noqa: E402

heavy_slot.POLL_S = 0.02
PASS, FAIL = [], []


def case(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(f"  {'ok  ' if ok else '!!  '}{name}")
    if not ok and detail:
        print(f"      {detail}")


def peak(enter):
    """Run three 'writers' at once through `enter`; return the most inside together."""
    inside, best, lk = [0], [0], threading.Lock()

    def one():
        with enter():
            with lk:
                inside[0] += 1
                best[0] = max(best[0], inside[0])
            time.sleep(0.3)
            with lk:
                inside[0] -= 1
    ts = [threading.Thread(target=one) for _ in range(3)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(10)
    return best[0]


class _Nothing:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


print("-- 1. writers --")
case("CONTROL — with no turn, three writers run at once", peak(_Nothing) == 3)
limit = heavy_slot.settings()[0]["writers_at_once"]
got = peak(lambda: heavy_slot.writer_turn("a script"))
case(f"with the turn, never more than writers_at_once ({limit}) at once",
     got == limit, f"peak {got}")
case("…and every turn is given back", heavy_slot.writers_now() == 0)
said = []
heavy_slot.SAY_EVERY_S = 0.0
with heavy_slot.writer_turn("x"), heavy_slot.writer_turn("y"):
    t = threading.Thread(target=lambda: heavy_slot.writer_turn("z", say=said.append)
                         .__enter__())
    t.start()
    time.sleep(0.2)
case("a writer that has to wait SAYS so, naming what it is for",
     bool(said) and "z" in said[0], str(said[:1]))
t.join(5)
with heavy_slot._wcond:                      # the borrowed turn above was never exited
    heavy_slot._writers["n"] = 0

print("\n-- commission() takes the turn, around the whole writer run --")
COM = ast.parse((HERE / "commission.py").read_text(encoding="utf-8"))
fn = next(n for n in COM.body if isinstance(n, ast.FunctionDef) and n.name == "commission")
withs = [w for w in ast.walk(fn) if isinstance(w, ast.With)]
in_turn = any(
    any(isinstance(it.context_expr, ast.Call) and getattr(it.context_expr.func, "attr", "")
        == "writer_turn" for it in w.items)
    and any(isinstance(c, ast.Call) and getattr(c.func, "id", "") == "_commission"
            for c in ast.walk(w))
    for w in withs)
case("commission() runs the real writer (_commission) inside writer_turn", in_turn)

print("\n-- 2. Higgsfield --")


def hf_inside(src: str) -> bool | None:
    tree = ast.parse(src)
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef) and n.name == "_hf_create":
            for w in ast.walk(n):
                if isinstance(w, ast.With) and any(
                        getattr(it.context_expr, "id", "") == "_HF_TURN" for it in w.items):
                    if any(isinstance(c, ast.Call) and getattr(c.func, "attr", "")
                           == "guarded_create" for c in ast.walk(w)):
                        return True
            return False
    return None


before = subprocess.run(["git", "show", "87fef90:engine/providers.py"], cwd=HERE.parent,
                        capture_output=True, text=True, encoding="utf-8")
case("CONTROL — before this change, the create was NOT inside a turn",
     before.returncode == 0 and hf_inside(before.stdout) is False)
case("🔴 every Higgsfield create (_hf_create) now runs inside _HF_TURN",
     hf_inside((HERE / "providers.py").read_text(encoding="utf-8")) is True)
PROV = (HERE / "providers.py").read_text(encoding="utf-8")
case("…and _hf_create is still the ONE door (guarded_create called nowhere else)",
     PROV.count("guarded_create(") == 1, f"{PROV.count('guarded_create(')} calls")

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
for f in FAIL:
    print(f"  FAILED: {f}")
sys.exit(1 if FAIL else 0)
