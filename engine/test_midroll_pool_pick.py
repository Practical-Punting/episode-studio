"""THE MIDROLL RULE: every episode takes the pool line UNUSED LONGEST (Jodie, 9 Nov 2026).

It replaced `L[N mod 10]`, which broke when PP Greyhounds joined the pool: PP-GH01 took
L6 out of turn, so EP56 by N mod 10 would repeat it inside its own window — and every
horse episode after that would repeat the one before.

One definition: render_ready.pool_line_unused_longest(). The script commission names the
line it returns; twoway_furniture.pool_line() asks it too.

PROVED FAIL-FIRST: point SCRIPTS_DIR at the pre-change copies and this goes red (the
function does not exist there).

Run: python engine/test_midroll_pool_pick.py
"""
import importlib.util
import os
import re
import shutil
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.environ.get("SCRIPTS_DIR") or os.path.join(
    _REPO, ".claude", "skills", "pp-episode-production", "scripts")
POOL_MD = os.path.join(_REPO, "docs", "midroll-line-pool.md")
REAL = r"G:\My Drive\PP Videos"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ep_paths  # noqa: E402

fails = []


def check(ok, label, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if detail else ""))
    if not ok:
        fails.append(label)


def load(name):
    real = os.path.join(_REPO, ".claude", "skills", "pp-episode-production", "scripts")
    if real not in sys.path:
        sys.path.insert(0, real)
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


POOL = {m.group(1): m.group(2).strip() for m in
        re.finditer(r"^### (L\d)\n> (.+?)$", open(POOL_MD, encoding="utf-8").read(), re.M)}
FILLER = "Gordon talks plainly about the form here with no numbers in it at all."


def make(root, folder, line_id, fname="spoken-words.txt"):
    d = os.path.join(root, folder, "docs")
    os.makedirs(d)
    if line_id:
        # wrapped across lines on purpose: whitespace between words is layout, not wording
        wrapped = POOL[line_id].replace(". ", ".\n", 2)
        open(os.path.join(d, fname), "w", encoding="utf-8").write(
            f"{FILLER}\n\n{wrapped}\n\n{FILLER}\n")
    time.sleep(0.05)
    return os.path.join(root, folder)


rr = load("render_ready")
pick = getattr(rr, "pool_line_unused_longest", None)
check(pick is not None, "render_ready has pool_line_unused_longest()")
if pick is None:
    print(f"\npool pick: {len(fails)} failed")
    sys.exit(1)

print("\n── a RETIRED wording still counts as a use of its line (11 Nov 2026) ──")
# The pool was re-approved with the cadence sentence taken out of all ten lines. Every
# episode before that carries the OLD wording; if it stopped counting, every line would read
# as never used and every episode would get L0 (it did, before pool_wordings existed).
w = rr.pool_wordings(POOL_MD) if hasattr(rr, "pool_wordings") else {}
check(sorted(w) == sorted(POOL) and all(len(v) >= 2 and v[0] == POOL[k] for k, v in w.items()),
      "every line keeps its current wording first, plus its retired one",
      str({k: len(v) for k, v in w.items()}))
r0 = tempfile.mkdtemp(prefix="midroll_retired_")
try:
    for n in range(46, 56):
        d = os.path.join(r0, f"PP-EP{n}-Some-Title", "docs")
        os.makedirs(d)
        old = w.get(f"L{n % 10}", ["", ""])[-1]
        open(os.path.join(d, "spoken-words.txt"), "w", encoding="utf-8").write(
            f"{FILLER}\n\n{old}\n\n{FILLER}\n")
    lid0, _t0, last0 = pick(os.path.join(r0, "PP-EP56-Some-Title"))
    check(lid0 == "L6" and (last0 or "").startswith("PP-EP46"),
          "ten episodes all on RETIRED wordings: EP56 still gets L6, last used EP46",
          f"{lid0}, {last0}")
finally:
    shutil.rmtree(r0, ignore_errors=True)

print("\n── synthetic ──")
root = tempfile.mkdtemp(prefix="midroll_pick_")
try:
    for n in range(46, 56):
        make(root, f"PP-EP{n}-Some-Title", f"L{n % 10}")
    ep56 = os.path.join(root, "PP-EP56-Some-Title")
    lid, text, last = pick(ep56)
    check(lid == "L6" and last.startswith("PP-EP46"),
          "no greyhound yet: EP56 gets L6, last used EP46 (same as N mod 10)", (lid, last))
    check(text == POOL["L6"], "  and the text is the pool's own line, verbatim")
    gh01 = make(root, "PP-GH01", "L6")
    lid, _, last = pick(gh01)
    check(lid == "L6" and last.startswith("PP-EP46"), "PP-GH01 gets L6 (its own L6 never counts)",
          (lid, last))
    lid, _, last = pick(ep56)
    check(lid == "L7" and last.startswith("PP-EP47"),
          "after PP-GH01 took L6, EP56 gets L7 — NOT N mod 10's L6", (lid, last))
    make(root, "PP-EP56-Some-Title", "L7")
    lid, _, _ = pick(ep56)
    check(lid == "L7", "EP56's own script does not change its answer", lid)
    lid, _, last = pick(os.path.join(root, "PP-EP57-Some-Title"))
    check(lid == "L8" and last.startswith("PP-EP48"),
          "EP57 gets L8 — N mod 10 would have given L7 and repeated EP56", (lid, last))
    # the window check agrees with the pick: the picked line is never inside the window
    which, _ = rr.midroll_clash(POOL["L8"], os.path.join(root, "PP-EP57-Some-Title"))
    check(which is None, "  and the repeat check passes EP57 on L8", which)
finally:
    shutil.rmtree(root, ignore_errors=True)

root = tempfile.mkdtemp(prefix="midroll_pick_")
try:
    # THE TWO-WAY SHAPE: EP49 keeps its midroll in a furniture file, not spoken-words.txt.
    for n in range(40, 50):
        make(root, f"PP-EP{n}-Some-Title", f"L{n % 10}",
             fname="twoway-furniture.txt" if n == 49 else "spoken-words.txt")
    lid, _, last = pick(os.path.join(root, "PP-EP50-Some-Title"))
    check(lid == "L0" and last.startswith("PP-EP40"),
          "control: EP49's L9 in a furniture file COUNTS — EP50 gets L0, not a 'never used' L9",
          (lid, last))
finally:
    shutil.rmtree(root, ignore_errors=True)

print("\n── a saved copy of a script nobody said is not a use (EP76, 29 Dec 2026) ──")
root = tempfile.mkdtemp(prefix="midroll_pick_")
try:
    # EP66..EP75 as they really are: EP66 and EP67 both said L7, L8 was last said at EP57.
    make(root, "PP-EP57", "L8")
    for n, l in zip(range(58, 76), "L9 L0 L1 L2 L3 L4 L5 L6 L7 L7 L9 L0 L1 L2 L3 L4 L5 L6".split()):
        # one line to a paragraph, as every real script is: the repeat check reads it literally
        d = make(root, f"PP-EP{n}", None)
        open(os.path.join(d, "docs", "spoken-words.txt"), "w", encoding="utf-8").write(f"{FILLER}\n\n{POOL[l]}\n")
    old = os.path.join(root, f"PP-EP{67}", "docs", "before-L7-back")
    os.makedirs(old)
    open(os.path.join(old, "spoken-words.txt"), "w", encoding="utf-8").write(POOL["L8"])
    ep76 = os.path.join(root, f"PP-EP{76}")
    lid, _, last = pick(ep76)
    check(lid == "L8" and last == "PP-EP57", "EP76 gets L8, unused since EP57, not L7 from EP67", (lid, last))
    check(rr.midroll_clash(POOL[lid], ep76)[0] is None, "  and the repeat check agrees")
    check(rr.midroll_clash(POOL["L7"], os.path.join(root, f"PP-EP{75}"))[0] is not None,
          "  CONTROL: the repeat check does refuse L7 elsewhere")
finally:
    shutil.rmtree(root, ignore_errors=True)
root = tempfile.mkdtemp(prefix="midroll_pick_")
try:
    # Every line inside the window at once cannot be offered: it says so and never guesses.
    for n in range(11, 20):
        d = make(root, f"PP-EP{n}", None)
        open(os.path.join(d, "docs", "spoken-words.txt"), "w", encoding="utf-8").write("\n\n".join(POOL.values()))
    try:
        got = pick(os.path.join(root, f"PP-EP{20}"))
    except ValueError as e:
        got = e
    check(isinstance(got, ValueError), "with nothing fresh left it refuses rather than offer a repeat", got)
finally:
    shutil.rmtree(root, ignore_errors=True)

print("\n── the real folders ──")
if os.path.isdir(REAL):
    lid, _, last = pick(os.path.join(REAL, "PP-GH01"))
    check(lid == "L6", "real PP-GH01 → L6", (lid, last))
    lid, _, last = pick(str(ep_paths.episode_dir(56)))
    check(lid == "L7", "real EP56 → L7 (Jodie's ruling, 9 Nov)", (lid, last))
    for n in range(57, 78):
        d = os.path.join(REAL, f"PP-EP{n}") if n > 76 else str(ep_paths.episode_dir(n))
        lid, text, _ = pick(d)
        check(rr.midroll_clash(text, d)[0] is None, f"real EP{n}: the line picked is one the check allows", lid)
    # On the strict-rotation history the two rules agree from EP24 on. NOT EP23: EP14's
    # folder carries no pool line in any .txt (found 9 Nov 2026), so at EP23 L4 reads as
    # "never used" and unused-longest says L4 where N mod 10 said L3. History, not a fault.
    disagree = []
    for d in sorted(os.listdir(REAL)):
        m = re.match(r"PP-EP(\d+)", d)
        if not m or not (24 <= int(m.group(1)) <= 55):
            continue
        n = int(m.group(1))
        got = pick(os.path.join(REAL, d))[0]
        if got != f"L{n % 10}":
            disagree.append((n, got))
    check(not disagree, "EP24–EP55: unused-longest gives the same line N mod 10 did", disagree)
else:
    print("  (Drive not mounted — real-folder checks skipped)")

print(f"\npool pick: {'all passed' if not fails else f'{len(fails)} failed'}")
sys.exit(1 if fails else 0)
