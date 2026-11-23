#!/usr/bin/env python3
"""EVERY HEAVY STEP TAKES ITS TURN — and nothing that waits on a person does.

    python engine/test_heavy_steps_take_the_slot.py

Jodie, 23 Nov 2026: "Every heavy step (card renders, e-book cover, final check, PDF build,
assembly) must take its turn through the same heavy-job lock. Treat this as essential."

Asked of the SYNTAX TREE (CLAUDE.md 1a — prose cannot trip an AST walk and a real call
cannot hide from one):

  A. every call that starts a heavy tool — the card check + batch render, the e-book cover
     and thumbnail stills, the e-book PDF, the QC decode, the presenter trim — sits inside
     `with heavy_turn(...)`; the two assembly passes sit inside `render_lock_held`.
  B. NOTHING THAT WAITS ON A HUMAN OR A WRITER is inside a turn: no review flag, no
     commission, no HeyGen poll. One of those inside a turn would keep the whole studio's
     machine waiting on Jodie for hours.
  C. no tool that takes render_lock ITSELF is started inside a turn (the child would wait
     on its own parent for ever — the Shorts pilot deadlock, 18 Nov).
  D. render_lock_held takes its turn through heavy_slot, never render_lock directly (which
     would let two episodes in one process through together — test_heavy_slot's control).

THE CONTROL: the same check, run on providers.py as it stood BEFORE this change (git
HEAD~ of the commit that adds this test, or the main branch), must find the gaps — card
render, e-book cover, PDF, QC, thumbnail and trim all uncovered.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:                                                  # noqa: BLE001
        pass

PASS, FAIL = [], []


def case(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(f"  {'ok  ' if ok else '!!  '}{name}")
    if not ok and detail:
        print(f"      {detail}")


HEAVY_SCRIPTS = {"render_cards_batch.py", "card_check.py", "render_still.py",
                 "build_ebook.py", "qc_episode.py", "cover_check.py"}
HEAVY_FUNCS = {"trim_master_lead_in"}
EXPECTED = {   # method -> the heavy things it must start inside a turn
    "render_ebook_cover": {"render_still.py", "cover_check.py"},
    "render_cards": {"card_check.py", "render_cards_batch.py"},
    "self_qc": {"qc_episode.py"},
    "build_ebook": {"build_ebook.py"},
    "build_thumbnail": {"render_still.py"},
    "poll_heygen": {"trim_master_lead_in"},
}
NEVER_INSIDE = ("review_for", "flag_needs_look", "listen_to_the_master", "commission",
                "_heygen_fetch", "ask_once", "sleep")


def self_locking_tools() -> set[str]:
    """Every repo tool that takes render_lock itself — found, not listed by hand."""
    out = set()
    for f in list(HERE.glob("*.py")) + list((REPO / ".claude/skills/pp-episode-production"
                                             / "scripts").glob("*.py")):
        if f.name.startswith("test_") or f.name in ("render_lock.py", "heavy_slot.py",
                                                    "engine.py", "providers.py"):
            continue
        try:
            t = f.read_text(encoding="utf-8")
        except OSError:
            continue
        if "render_lock.hold(" in t or "render_lock.acquire(" in t:
            out.add(f.name)
    return out


def is_turn(w: ast.With, names=("heavy_turn",)) -> bool:
    for it in w.items:
        c = it.context_expr
        if isinstance(c, ast.Call):
            f = c.func
            n = f.id if isinstance(f, ast.Name) else getattr(f, "attr", "")
            if n in names:
                return True
    return False


def heavy_calls(method: ast.FunctionDef):
    """Yield (what, inside_a_turn) for every heavy start in the method."""
    def walk(node, inside):
        for ch in ast.iter_child_nodes(node):
            now = inside or (isinstance(ch, ast.With) and is_turn(ch))
            if isinstance(ch, ast.Call):
                f = ch.func
                if (isinstance(f, ast.Attribute) and f.attr == "py" and ch.args
                        and isinstance(ch.args[0], ast.Constant)
                        and ch.args[0].value in HEAVY_SCRIPTS):
                    yield ch.args[0].value, inside
                if isinstance(f, ast.Name) and f.id in HEAVY_FUNCS:
                    yield f.id, inside
            yield from walk(ch, now)
    yield from walk(method, False)


def turn_bodies(tree):
    for n in ast.walk(tree):
        if isinstance(n, ast.With) and is_turn(n, ("heavy_turn", "render_lock_held",
                                                   "hold")):
            yield n


def real_provider(tree):
    for n in ast.walk(tree):
        if isinstance(n, ast.ClassDef) and n.name == "RealProvider":
            return {m.name: m for m in n.body if isinstance(m, ast.FunctionDef)}
    raise AssertionError("no RealProvider")


def gaps(src: str) -> list[str]:
    meths = real_provider(ast.parse(src))
    out = []
    for name, want in EXPECTED.items():
        got = list(heavy_calls(meths[name]))
        seen = {w for w, _ in got}
        for w in want - seen:
            out.append(f"{name}: never starts {w} at all (the check is looking at the wrong code)")
        for w, inside in got:
            if not inside:
                out.append(f"{name}: {w} runs OUTSIDE a turn")
    return out


PROV_SRC = (HERE / "providers.py").read_text(encoding="utf-8")
ENG_SRC = (HERE / "engine.py").read_text(encoding="utf-8")

# ── CONTROL: the same check on the code before this change ─────────────────────
print("-- CONTROL: providers.py on main, before every heavy step took a turn --")
before = subprocess.run(["git", "show", "87fef90:engine/providers.py"], cwd=REPO,
                        capture_output=True, text=True, encoding="utf-8")
if before.returncode == 0:
    g = gaps(before.stdout)
    for x in g:
        print(f"   | {x}")
    case("CONTROL — the old code really did run these heavy jobs with no turn",
         len(g) >= 7 and all("OUTSIDE" in x for x in g), str(g))
else:
    case("CONTROL — could read the pre-change providers.py from git", False,
         before.stderr.strip())

# ── A. every heavy start is inside a turn ─────────────────────────────────────
print("\n-- A. every heavy job takes its turn --")
g = gaps(PROV_SRC)
case("every heavy tool in RealProvider starts INSIDE heavy_turn", not g, "\n".join(g))
for name in EXPECTED:
    print(f"      {name}: {sorted(w for w, _ in heavy_calls(real_provider(ast.parse(PROV_SRC))[name]))}")

ETREE = ast.parse(ENG_SRC)
fns = {n.name: n for n in ast.walk(ETREE) if isinstance(n, ast.FunctionDef)}
for step in ("step_assemble_passA", "step_assemble_passB"):
    ok = any(isinstance(w, ast.With) and is_turn(w, ("render_lock_held",))
             for w in ast.walk(fns[step]))
    case(f"{step} takes its turn (render_lock_held)", ok)

# ── B. nothing that waits on a person or a writer is inside a turn ─────────────
print("\n-- B. no waiting inside a turn --")
bad = []
for tree, label in ((ast.parse(PROV_SRC), "providers"), (ETREE, "engine")):
    for w in turn_bodies(tree):
        for c in ast.walk(w):
            if isinstance(c, ast.Call):
                f = c.func
                n = f.id if isinstance(f, ast.Name) else getattr(f, "attr", "")
                if any(x in n for x in NEVER_INSIDE):
                    bad.append(f"{label} line {c.lineno}: {n}()")
case("🔴 no review flag, commission, HeyGen fetch or sleep inside any turn",
     not bad, "\n".join(bad))

# ── C. no self-locking tool started inside a turn ─────────────────────────────
print("\n-- C. no tool that locks itself is wrapped --")
selfers = self_locking_tools()
print(f"      tools that take render_lock themselves: {sorted(selfers)}")
case("the self-locking tools were FOUND (the scan is not blind)",
     {"repeated_words.py", "twoway_masters.py"} <= selfers, str(sorted(selfers)))
hits = []
for tree, label in ((ast.parse(PROV_SRC), "providers"), (ETREE, "engine")):
    for w in turn_bodies(tree):
        for c in ast.walk(w):
            if isinstance(c, ast.Constant) and isinstance(c.value, str):
                for s in selfers:
                    if s in c.value or s[:-3] == c.value:
                        hits.append(f"{label} line {c.lineno}: {s}")
case("🔴 no self-locking tool is started inside a turn (it would deadlock)",
     not hits, "\n".join(hits))

# ── D. the engine's wrapper goes through heavy_slot ────────────────────────────
print("\n-- D. the turn is decided by episode --")
rlh = fns["render_lock_held"]
calls = {f"{c.func.value.id}.{c.func.attr}" for c in ast.walk(rlh)
         if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
         and isinstance(c.func.value, ast.Name)}
case("render_lock_held takes its turn through heavy_slot.hold",
     "heavy_slot.hold" in calls, str(sorted(calls)))
case("🔴 …and never calls render_lock.hold/acquire directly",
     not ({"render_lock.hold", "render_lock.acquire"} & calls), str(sorted(calls)))
ht = next(n for n in ast.walk(ast.parse(PROV_SRC))
          if isinstance(n, ast.FunctionDef) and n.name == "heavy_turn")
hcalls = {f"{c.func.value.id}.{c.func.attr}" for c in ast.walk(ht)
          if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
          and isinstance(c.func.value, ast.Name)}
case("providers.heavy_turn goes through heavy_slot.hold too",
     "heavy_slot.hold" in hcalls and not ({"render_lock.hold", "render_lock.acquire"} & hcalls),
     str(sorted(hcalls)))

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
for f in FAIL:
    print(f"  FAILED: {f}")
sys.exit(1 if FAIL else 0)
