#!/usr/bin/env python3
"""No test may hard-code a bare episode folder name. A lint, and a fuse-detector.

⚠️ THE FAULT THIS EXISTS TO STOP, 3 Aug 2026. The stage-8 close-out renamed EP11, EP12
and EP13 — `PP-EP13` -> `PP-EP13-The-Ratings-Game-Part-1` — which is a rename the
standard REQUIRES of every published episode. **Three suites broke in the same minute**
(test_hand_steps, test_title_card, test_youtube_title), all for the same reason: each
had written the folder name out in full. They had passed for weeks. They would have gone
on passing right up until the process did the thing it is designed to do.

A test that assumes a name the process is designed to change is a test with a fuse in it.
The fix is `episode_dir(n)`: glob `PP-EP{n}*` and take the hit. This file makes sure the
next person cannot quietly go back to the literal.

Reads only this repo's own test sources — it is a lint, not a proof of behaviour.

⚠️ WHAT IT DELIBERATELY DOES NOT FLAG, and why. The first draft of this lint fired on
seven lines; **five of them were not faults.** `test_midroll_window.py` builds `PP-EP23`
and `PP-EP20` under a `tempfile.mkdtemp` root — folders it creates itself, which no
rename can reach. `test_board_bundle_a.mjs` passes a `PP-EP15` path to a string-to-URL
converter that never touches disk. **What makes a literal a fuse is that it reaches the
REAL filesystem**, so the lint is scoped to Python suites that reference the live Drive
root, which is exactly the three that broke. A lint that cries wolf is a lint someone
turns off.
"""
import ast
import re
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:                                                  # noqa: BLE001
        pass

# `PP-EP13` followed by a path separator or a closing quote — i.e. the name USED as a
# whole folder. `PP-EP{n}*` (the glob in episode_dir) and `PP-EP14-youtube.txt` (a file
# inside a folder, stem never renamed) are both legal and must not trip.
LITERAL = re.compile(r"PP-EP\d+(?=[\\/\"'])")

# 🔴 WHERE THE NAME IS USED AS A PATH, READ FROM THE SYNTAX TREE (29 Dec 2026). The lint fired on every
# quoted "PP-EP46", and twenty-two lines were flagged for five faults: the rest were an expected answer
# (`last.startswith("PP-EP46")`), a made-up record (`"library_from": "PP-EP37"`), a web address, a test's
# own label. None can be broken by a rename. A name is a fuse when it is joined onto a folder with `/`,
# handed to join()/Path()/open(), put in a variable, or written out inside a whole Drive path.
BARE = re.compile(r"^PP-EP\d+(?:[\\/].*)?$")
WHOLE = re.compile(r"PP Videos[\\/]+PP-EP\d+(?:[\\/]|$)")
OPENERS = {"join", "Path", "PurePath", "open", "joinpath", "isfile", "isdir", "exists", "listdir"}


def fuses(src):
    """[(line, text)] for every string that names a real episode folder as a path."""
    tree = ast.parse(textwrap.dedent(src))
    up = {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
    out = []
    for n in ast.walk(tree):
        if not (isinstance(n, ast.Constant) and isinstance(n.value, str)):
            continue
        p = up.get(n)
        if isinstance(p, ast.Expr):
            continue                                        # a docstring may quote one
        called = p.func.attr if isinstance(p, ast.Call) and isinstance(p.func, ast.Attribute) else \
            p.func.id if isinstance(p, ast.Call) and isinstance(p.func, ast.Name) else ""
        used = (isinstance(p, ast.BinOp) and isinstance(p.op, ast.Div)) or called in OPENERS \
            or (isinstance(p, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and p.value is n)
        if WHOLE.search(n.value) or (used and BARE.match(n.value)):
            out.append(n.lineno)
    return sorted(set(out))

PASS, FAIL = [], []


def case(name, fn):
    try:
        fn()
        PASS.append(name)
        print(f"  ok  {name}")
    except AssertionError as e:
        FAIL.append((name, str(e)))
        print(f"  !!  {name}\n      {e}")


# A line that builds a folder under a TEMPORARY root. The docstring above already
# rules these out — "what makes a literal a fuse is that it reaches the REAL
# filesystem" — but the scope was the whole FILE, so a suite that does both was judged
# by its Drive half. test_web_copies.py is exactly that: it reads EP20's real pictures
# AND invents PP-EP98/PP-EP99 under a tempdir to exercise the slug and the halt.
# ⚠️ NARROWED ON THE LINE, NEVER ON THE FILE. A file-level opt-out would switch the
# lint off for every literal in a suite that happens to use a tempdir once.
TEMP_ROOT = re.compile(r"\b(td|tmp\w*|temp\w*|tmpdir|tmp_path)\b\s*(?=[/)\],])"
                       r"|tempfile\.|mkdtemp|TemporaryDirectory")


def scan(src, label="<source>"):
    """The predicate, on ONE source string. Importable, so it can be run against the
    versions of these files in git HEAD — proving a lint against the source you just
    fixed proves nothing at all."""
    if "PP Videos" not in src:
        return []                      # synthetic folders under a temp root — not a fuse
    lines = textwrap.dedent(src).splitlines()
    return [f"{label}:{i}  {lines[i - 1].strip()[:88]}" for i in fuses(src)
            if not TEMP_ROOT.search(lines[i - 1])]


def _no_literal_folder_names():
    hits = []
    for p in sorted(HERE.glob("test_*.py")):
        if p.name == Path(__file__).name:
            continue
        hits += scan(p.read_text(encoding="utf-8"), p.name)
    assert not hits, (
        "a test hard-codes an episode FOLDER name. The stage-8 rename will break it, "
        "and it will look like a code regression rather than a stale path.\n"
        "      Use episode_dir(n) — glob PP-EP{n}* — instead.\n      "
        + "\n      ".join(hits))


def _the_lint_can_actually_fail():
    """A lint that cannot fail is decoration — and one narrowed until it fires at
    nothing is worse, because it reads as a clean bill of health. Prove BOTH halves:
    the pattern catches the line that really broke, and the narrowing did not gut it."""
    bad = r'    ep = Path(r"G:\My Drive\PP Videos\PP-EP13")'
    assert LITERAL.search(bad), "the pattern does NOT catch the exact line that broke"
    good = [r'    hits = sorted(p for p in pp.glob(f"PP-EP{n}*") if p.is_dir())',
            r'    f = d / "output/PP-EP14-youtube.txt"',
            r'    SHIPPED = episode_dir(14) / "output/PP-EP14-youtube.txt"']
    for g in good:
        assert not LITERAL.search(g), f"the pattern false-positives on legal code: {g}"
    # THE TEMP-ROOT NARROWING, both directions. A folder the suite invents under a
    # tempdir is not a fuse — no rename can reach it — but the SAME literal against
    # the Drive still is, and that is the half worth proving.
    temp_ok = [r'        small_ep = Path(td) / "PP-EP99"',
               r'    ep = Path(tempfile.mkdtemp()) / "PP-EP23"',
               r'        bare = tmp / "PP-EP98"']
    for g in temp_ok:
        assert scan(f'"PP Videos"\n{g.strip()}', "x") == [], \
            f"the lint still fires on a synthetic temp folder: {g}"
    # every shape that really breaks still fires, the five found on 29 Dec 2026 among them
    for g in (r'ep = Path(r"G:\My Drive\PP Videos\PP-EP13")', 'ep = PP / "PP-EP64" / "overlay"',
              'lid = pick(os.path.join(REAL, "PP-EP56"))', 'NAME = "PP-EP60"', 'd = pp / "PP-EP60/docs/x.txt"',
              r'open(r"G:\My Drive\PP Videos\PP-EP61\docs\spoken-words.txt")'):
        assert scan(f'"PP Videos"\n{g}', "x") != [], f"a real fuse no longer fires: {g}"
    # and a name that never reaches the disk does not
    for g in ('ok = last.startswith("PP-EP46")', 'lib = {"library_from": "PP-EP37"}', 'ok = "PP-EP55" in win',
              'url = "https://example.invalid/public/PP-EP52/PP-EP52-cover.jpg"', 'check("PP-EP5 is never EP57", x)'):
        assert scan(f'"PP Videos"\n{g}', "x") == [], f"fires on a name that is not a path: {g}"
    for g, want in (('PP.glob("PP-EP58-*")', True), ('PP.glob(f"PP-EP{n}*")', True),
                    ('PP.glob("PP-EP*/docs/episode.json")', False), ('print("PP-EP58 is fine")', False)):
        assert _finds_one_episode(g) is want, f"the resolver rule reads this wrongly: {g}"
    # the scope test, run over the REAL suites: at least one is in range, or the lint
    # is scanning nothing at all and its silence means nothing.
    in_range = [p.name for p in HERE.glob("test_*.py")
                if p.name != Path(__file__).name
                and "PP Videos" in p.read_text(encoding="utf-8")]
    assert len(in_range) >= 3, (
        f"the lint is only watching {in_range} — the three suites that broke "
        f"(hand_steps, title_card, youtube_title) must all be in scope")


def _finds_one_episode(src):
    """Does it look for ONE episode's real folder by itself: a path, or a glob for a single number?"""
    if fuses(src):
        return True
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and "glob" in n.func.attr and n.args:
            a = n.args[0]
            head = a.values[0] if isinstance(a, ast.JoinedStr) and len(a.values) > 1 else a
            text = head.value if isinstance(head, ast.Constant) and isinstance(head.value, str) else ""
            if re.match(r"PP-EP\d+", text) or (head is not a and text == "PP-EP"):
                return True
    return False


def _every_suite_that_needs_one_has_it():
    """Any suite touching a real EPISODE FOLDER must define the resolver.

    ⚠️ NARROWED 6 Aug 2026, to match this function's own docstring.
    It used to fire on any suite whose source contained "PP Videos" at all — but
    the thing this lint protects against is the STAGE-8 RENAME, and the rename
    only ever touches EPISODE folders. `PP Videos/docs/` is shared and is never
    renamed, so a suite reading a source article out of it has no episode to
    resolve and nothing to go stale.

    It fired on `test_force_trap.py`, which reaches the shared docs folder and
    names no episode at all. Adding an unused `episode_dir()` there to silence
    it would have been a value set to satisfy a checker — the precise move that
    makes a list stop being true.

    The stricter half is UNTOUCHED: `_no_literal_folder_names` still fails on any
    hard-coded `PP-EP<n>` anywhere, and it caught test_force_trap on its first
    run, correctly.
    """
    for p in sorted(HERE.glob("test_*.py")):
        src = p.read_text(encoding="utf-8")
        if p.name == Path(__file__).name:
            continue
        if "PP Videos" not in src or not re.search(r"PP-EP", src):
            continue
        if not _finds_one_episode(src):
            continue               # it walks every episode, or only names one in words: nothing to go stale
        # IMPORTING THE SHARED RESOLVER SATISFIES THIS, and is BETTER than a local copy.
        # Demanding `def episode_dir(` in every suite mandates duplicating the one
        # rule this lint exists to protect -- the one-value-in-two-places fault that
        # card_hold.py's header describes. ep_paths.py holds it once.
        assert ("def episode_dir(" in src or "import ep_paths" in src or "from ep_paths" in src), \
            f"{p.name} reaches into a PP Videos EPISODE FOLDER but has no " \
            "episode_dir() resolver"


# Guarded so `scan()` can be IMPORTED without the suite running and calling sys.exit —
# which is exactly what killed the script that ran this predicate against git HEAD.
if __name__ == "__main__":
    case("no suite hard-codes a bare PP-EP<n> folder name", _no_literal_folder_names)
    case("the lint catches the line that broke, clears the legal shapes, and is in scope",
         _the_lint_can_actually_fail)
    case("every suite that reaches into PP Videos resolves by number",
         _every_suite_that_needs_one_has_it)

    print(f"\nhard-coded episode paths: {len(PASS)} passed, {len(FAIL)} failed")
    sys.exit(1 if FAIL else 0)
