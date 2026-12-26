"""THE SET OF BUILD-WRITTEN KEYS MUST NOT GO STALE — so a machine keeps it honest.

WHY THIS EXISTS (EP16, 5 Aug 2026). The pre-flight runs at `audit_inputs`, at the
START of a build, and measures the episode against two FINISHED episodes. Every key
the BUILD writes into episode.json later in the run is therefore present in both
references and absent from the file being judged — and was reported as a missing
convention, as a BLOCKER. `build.leads` would have halted EP16, and every episode
after it, at the first step of the build.

    A CHECK THAT RUNS AT TIME T MUST BE TESTED AGAINST INPUTS AS THEY EXIST AT TIME T.

E26 was 16/16 green. Every fixture was a finished episode.json — the right FILE at
the wrong MOMENT.

⚠️ AND THE FIX MUST NOT BE A LIST SOMEBODY REMEMBERS TO UPDATE. That is the exact
shape that let EP15's e-book cover through: assert_standing_assets() knew a list of
standing pages, and `ebook-cover.png` was not on it. So this test GREPS THE CODE for
places that write into a build dict and fails if any key it finds is not exempt.
The next build-written key cannot silently start blocking episodes.
"""
import ast
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight_episode_json as pf

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / ".claude/skills/pp-episode-production/scripts"

# Files that write into episode.json's build{} block. Kept broad on purpose: the
# point is to catch a NEW writer, so we scan whole directories rather than naming
# the files we already know about.
SCAN_DIRS = (REPO / "engine", SKILL)

# WRITTEN BY THE BUILD AND AUTHORED AS WELL. Every episode's writer sets its card holds, so a
# missing one is a real missing setting and must stay checked. The two-way planner also
# adjusts them later, which is the write the scan finds.
AUTHORED_TOO = {"build.holds"}


def _is_build(node) -> bool:
    """Is this expression the episode's build{} block, however it was reached?"""
    if isinstance(node, ast.Subscript):                              # epj["build"]
        return isinstance(node.slice, ast.Constant) and node.slice.value == "build"
    if isinstance(node, ast.BoolOp):                                 # epj.get("build") or {}
        return any(_is_build(v) for v in node.values)
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr in ("setdefault", "get") and bool(node.args)
            and isinstance(node.args[0], ast.Constant) and node.args[0].value == "build")


def _build_names(nodes) -> set[str]:
    """The variables these statements set to the build{} block: `B = epj["build"]`."""
    return {t.id for n in nodes if isinstance(n, ast.Assign) and _is_build(n.value)
            for t in n.targets if isinstance(t, ast.Name)}


def _writes_by_tree(text: str) -> list[tuple[str, int]]:
    """Every `<build>["x"] = …`, read off the syntax tree.

    This was a text pattern that took any variable called `build`, `b` or `B` for the build{}
    block, and it failed both ways. In the two-way code `b` is a BEAT, so the test was red for
    keys that are not build settings at all; and the A17 timings are written
    `epj.setdefault("build", {})["a17"] = res`, which it could not see, so EP68 was halted for
    not having them (26 Dec 2026). A name now counts only where it was set to the block."""
    tree = ast.parse(text)
    top = _build_names(tree.body) | {"build"}
    funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    out = set()
    for scope, names in [(tree, top)] + [(f, top | _build_names(ast.walk(f))) for f in funcs]:
        for node in ast.walk(scope):
            for t in (node.targets if isinstance(node, ast.Assign) else []):
                keys = []
                while isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant) \
                        and not _is_build(t):
                    keys.append(str(t.slice.value))
                    t = t.value
                if keys and (_is_build(t) or (isinstance(t, ast.Name) and t.id in names)):
                    out.add(("build." + ".".join(reversed(keys)), node.lineno))
    return sorted(out)


def _writes_found() -> dict[str, list[str]]:
    """{dotted key: [where it is written]} across every scanned file."""
    found: dict[str, list[str]] = {}
    for d in SCAN_DIRS:
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.py")):
            if p.name.startswith("test_"):
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            for key, i in _writes_by_tree(text):
                if not key.startswith("build._"):        # a note to a human, never compared
                    found.setdefault(key, []).append(f"{p.name}:{i}")
    return found


class BuildWrittenKeysStayHonest(unittest.TestCase):

    def test_every_build_write_in_the_code_is_exempt(self):
        """THE CASE THAT PROVES IT: grep for build[...] = and demand each key be exempt.

        If someone adds `build["holds"] = ...` to derive_card_timings.py tomorrow and
        does not exempt it, this fails — instead of every episode halting at
        audit_inputs and somebody switching the pre-flight off.
        """
        found = _writes_found()
        self.assertTrue(found, "the grep found NO build[...] = assignments at all, "
                               "which means the pattern has stopped matching and this "
                               "test is asleep. Fix the pattern, do not delete the test.")
        unexempt = {k: v for k, v in found.items()
                    if not pf._is_build_written(k) and k not in AUTHORED_TOO}
        self.assertEqual(
            {}, unexempt,
            "these keys are WRITTEN BY THE BUILD but are not exempt in "
            "preflight_episode_json.BUILD_WRITTEN_KEYS, so the pre-flight will report "
            "them as a missing convention and HALT every episode at audit_inputs:\n"
            + "\n".join(f"      {k}   written at {', '.join(v)}" for k, v in sorted(unexempt.items())))

    def test_leads_is_the_key_that_caused_this(self):
        """Name the specific case, per CLAUDE.md fault #4: build.leads is the one
        that would have halted EP16, and it must stay exempt."""
        self.assertTrue(pf._is_build_written("build.leads"))
        self.assertTrue(pf._is_build_written("build.midroll.at"))

    def test_the_scan_sees_the_a17_timings_being_written(self):
        """The scan must FIND the line that halted EP68, and must not find a mere read."""
        self.assertIn("build.a17", _writes_found())
        self.assertEqual([("build.a17", 1)],
                         _writes_by_tree('epj.setdefault("build", {})["a17"] = res'))
        self.assertEqual([], _writes_by_tree('x = (epj.get("build") or {})["a17"]'))
        self.assertEqual([("build.a17", 2)],
                         _writes_by_tree('B = epj["build"]\nB["a17"] = res'))
        self.assertEqual([], _writes_by_tree('for b in beats:\n    b["est_s"] = 1'))

    def test_EP68_is_not_asked_for_timings_before_it_is_recorded(self):
        """EP68, 26 Dec 2026, end to end: two finished episodes share card numbers in
        build.a17 and the new one has no recording. And a real missing block still halts."""
        import copy
        point = {"points": [{"key": "a", "anchor": "some words", "delay_ms": 900}]}
        ref = {
            "build": {"default_hold": 10.0, "a17": {"C8": point, "C10": point},
                      "a17_late_dropped": ["C5"],
                      "standing": {"title": "TITLE", "endcard": "END", "warranty": "WARRANTY"}},
            "beats": [{"n": 1, "framing": "WIDE", "card": "C1", "broll": None}],
            "cards": [{"id": "C1", "beat": 1, "layout": "panel-push"},
                      {"id": "TITLE", "beat": 1, "layout": "fullscreen"},
                      {"id": "END", "beat": 1, "layout": "fullscreen"},
                      {"id": "WARRANTY", "beat": 1, "layout": "fullscreen"}],
        }
        new = copy.deepcopy(ref)
        del new["build"]["a17"], new["build"]["a17_late_dropped"]
        self.assertEqual([], pf.preflight(new, [ref, copy.deepcopy(ref)])["must"])
        del new["build"]["standing"]                     # AUTHORED: must still halt
        must = pf.preflight(new, [ref, copy.deepcopy(ref)])["must"]
        self.assertTrue(any("build.standing" in m for m in must), must)

    def test_an_authored_key_is_NOT_exempt(self):
        """The exemption must not be so broad it swallows real conventions.

        build.standing is AUTHORED, and its absence crashes assemble_episode.py with
        a raw KeyError: None in front of the operator. It must still be caught.
        """
        for authored in ("build.standing", "build.standing.endcard",
                         "build.default_hold", "build.midroll.dur", "build.music",
                         "build.holds", "build.holds.C1"):
            self.assertFalse(pf._is_build_written(authored),
                             f"{authored} is authored by a human and must stay checked")

    def test_a_script_time_file_missing_only_leads_is_CLEAN(self):
        """END TO END, at the moment the check actually runs.

        A file identical to a finished episode except that the build has not run yet
        must come back with NO blockers. This is the case E26's own 16 tests could not
        express, because every one of their fixtures was a finished episode.
        """
        import copy
        ref = {
            "build": {"default_hold": 10.0, "leads": {"C1": 5.0, "C2": 6.0},
                      "midroll": {"at": 300.0, "dur": 16.0},
                      "standing": {"title": "TITLE", "endcard": "END",
                                   "warranty": "WARRANTY"}},
            "beats": [{"n": 1, "framing": "WIDE", "card": "C1", "broll": None}],
            "cards": [{"id": "C1", "beat": 1, "layout": "panel-push"},
                      {"id": "TITLE", "beat": 1, "layout": "fullscreen"},
                      {"id": "END", "beat": 1, "layout": "fullscreen"},
                      {"id": "WARRANTY", "beat": 1, "layout": "fullscreen"}],
        }
        script_time = copy.deepcopy(ref)
        del script_time["build"]["leads"]              # not written until the SRT exists
        script_time["build"]["midroll"]["at"] = None   # ditto

        res = pf.preflight(script_time, [copy.deepcopy(ref), copy.deepcopy(ref)])
        self.assertEqual([], res["must"],
                         "a script-time file that is missing ONLY the build-written "
                         "keys must not be blocked:\n  " + "\n  ".join(res["must"]))

    def test_the_same_file_missing_an_AUTHORED_key_still_halts(self):
        """The other direction — the exemption must not have disarmed the check."""
        import copy
        ref = {
            "build": {"default_hold": 10.0, "leads": {"C1": 5.0},
                      "standing": {"title": "TITLE", "endcard": "END",
                                   "warranty": "WARRANTY"}},
            "beats": [{"n": 1, "framing": "WIDE", "card": "C1", "broll": None}],
            "cards": [{"id": "C1", "beat": 1, "layout": "panel-push"},
                      {"id": "TITLE", "beat": 1, "layout": "fullscreen"},
                      {"id": "END", "beat": 1, "layout": "fullscreen"},
                      {"id": "WARRANTY", "beat": 1, "layout": "fullscreen"}],
        }
        broken = copy.deepcopy(ref)
        del broken["build"]["leads"]
        del broken["build"]["default_hold"]            # AUTHORED — must still fire
        res = pf.preflight(broken, [copy.deepcopy(ref), copy.deepcopy(ref)])
        self.assertTrue(
            any("default_hold" in m for m in res["must"]) or res["worth"],
            "dropping an AUTHORED key must still be reported")


if __name__ == "__main__":
    unittest.main(verbosity=2)
