#!/usr/bin/env python3
"""A STEP THAT KEEPS STARTING AGAIN SAYS SO, AND LEAVES NOTHING RUNNING BEHIND IT.

    python engine/test_starting_again.py

EP76, 29 Dec 2026: the word matching ran out of time every 30 minutes and began again. The board looked normal
and two helpers were still running. This drives the real run_step, the real board code and real programs.
Nothing here touches the rail, an episode folder or a running engine.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import engine as E                                                    # noqa: E402
import proc_tree                                                      # noqa: E402
import providers as P                                                 # noqa: E402
import test_waiting_is_not_stuck as B                                 # noqa: E402

FAIL = []


def ok(name, good, detail=""):
    print(f"  {'ok  ' if good else 'FAIL'} {name}" + ("" if good else f"   {detail}"))
    if not good:
        FAIL.append(name)


# ── a program that runs out of time takes its helper with it ─────────────────────
TMP = Path(tempfile.mkdtemp())
helper = TMP / "helper.py"
helper.write_text("import sys, time\nend = time.time() + 12\nwhile time.time() < end:\n"
                  "    open(sys.argv[1], 'a').write('.')\n    time.sleep(.1)\n", encoding="utf-8")
outer = TMP / "outer.py"
outer.write_text("import subprocess, sys\nsubprocess.run([sys.executable, sys.argv[1], sys.argv[2]], capture_output=True)\n",
                 encoding="utf-8")


def left_running(run):
    beat = Path(tempfile.mkdtemp()) / "beat"            # its own file: the control's helper is still going
    beat.write_text("", encoding="utf-8")
    try:
        run([sys.executable, str(outer), str(helper), str(beat)])
        return "it never ran out of time"
    except subprocess.TimeoutExpired:
        pass
    a = beat.stat().st_size
    time.sleep(1.5)
    return "started nothing" if not a else beat.stat().st_size > a


ok("CONTROL: the old way leaves the helper running", left_running(lambda a: subprocess.run(a, capture_output=True, timeout=3)) is True)
ok("the new way stops both", left_running(lambda a: proc_tree.run(a, timeout=3)) is False)
real = P.RealProvider.__new__(P.RealProvider)
ok("and so does every tool a step runs", left_running(lambda a: real.run(a, cwd=TMP, timeout=3)) is False)
good = proc_tree.run([sys.executable, "-c", "import sys; print('é'); sys.stderr.write('x'); sys.exit(3)"], timeout=20)
ok("an ordinary run still gives its words and its exit code", good.returncode == 3 and good.stderr == "x" and good.stdout.strip() != "")
seen = []
keep, proc_tree.run = proc_tree.run, lambda args, **kw: seen.append((args, kw)) or subprocess.CompletedProcess(args, 0, "done", "")
P.align_to_script(TMP)
proc_tree.run = keep
ok("the word matching uses it, with a limit", len(seen) == 1 and 455 < seen[0][1]["timeout"] < 1800, seen)


# ── the engine writes it down ────────────────────────────────────────────────────
class Ctx:
    mock, watch, id = True, True, "x"

    def __init__(self, state=None):
        self.state, self.ep, self.rows = state or {"steps": {}}, {"ep_number": 76}, []

    def save(self):
        self.rows.append(json.loads(json.dumps(self.state)))

    def refresh(self):
        return self.ep

    def check_alive(self):
        pass


E._retry_delays = lambda mock: [0]
E.rail.set_fields = lambda *a, **k: None
STEP = "heygen_download"
real_step = E.STEP_FNS[STEP]


def drive(fails, state=None, step=STEP):
    """Run a real step that fails like this, and give back the saved states from inside each try."""
    todo, inside, c = list(fails), [], Ctx(state)

    def fn(ctx):
        E.set_step_label(ctx, "Getting Gordon's finished video ready")
        inside.append(json.loads(json.dumps(ctx.state)))
        if todo:
            raise todo.pop(0)
        return {}
    was, E.STEP_FNS[step] = E.STEP_FNS[step], fn
    try:
        E.run_step(c, step)
    finally:
        E.STEP_FNS[step] = was
    return inside, c


slow = lambda: subprocess.TimeoutExpired("align", 900)                # noqa: E731
inside, c = drive([slow(), slow()])
ok("the first try says nothing", "tries" not in inside[0])
ok("the second and third say which try, and why", [s.get("tries", {}).get("n") for s in inside[1:]] == [2, 3]
   and inside[1]["tries"]["why"] == "it ran out of time", [s.get("tries") for s in inside])
ok("and when the FIRST one began, which a new try does not reset",
   inside[2].get("tries", {}).get("since") == inside[0]["current"]["started_at"] != inside[2]["current"]["started_at"])
ok("it is gone when the step is done", "tries" not in c.state and "tries" not in c.rows[-1])
cut = {"steps": {}, "current": {"step": "shot_map", "started_at": "2026-12-29T09:00:00+00:00", "budget_s": 900}}
inside, _ = drive([], json.loads(json.dumps(cut)), "shot_map")
ok("a step the engine was cut off in counts as starting again", inside[0].get("tries", {}).get("n") == 2, inside[0])
again = {**cut, "tries": {"step": "shot_map", "n": 3, "why": "x", "since": "2026-12-29T08:00:00+00:00"}}
inside, _ = drive([], json.loads(json.dumps(again)), "shot_map")
ok("and the count carries on across a restart", inside[0].get("tries", {}).get("n") == 4)
for why, extra in (("let go on purpose for new code", {"let_go": True}), ("waiting on a person", {"budget_s": None})):
    st = json.loads(json.dumps(cut))
    st["current"].update(extra)
    inside, _ = drive([], st, "shot_map")
    ok(f"CONTROL: a step {why} is not a fault", "tries" not in inside[0], inside[0])

# ── and the board shows it ───────────────────────────────────────────────────────
JS = """(rows) => rows.map((ep) => { ep.heartbeat_at = new Date().toISOString();
  return { stage: stageLine(ep), card: cardFor(ep) }; })"""
NOW = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
EARLIER = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 65 * 60))


def row(n, step=STEP, needs_look=False, label="Getting Gordon's finished video ready"):
    bs = {"current": {"step": STEP, "budget_s": None, "started_at": NOW, "label": label}, "steps": {}}
    if n:
        bs["tries"] = {"step": step, "n": n, "since": EARLIER, "why": "it ran out of time", "label": "Getting Gordon's finished video ready"}
    return {"id": "t", "ep_number": 76, "title": "Time Bomb", "status": "rendering", "needs_look": needs_look,
            "needs_look_message": "A question" if needs_look else None, "claimed_by": "pp-engine@x", "build_state": bs}


from playwright.sync_api import sync_playwright                       # noqa: E402

holder = []
threading.Thread(target=B.serve, args=(holder,), daemon=True).start()
while not holder:
    time.sleep(.05)
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page()
    page.goto(f"http://127.0.0.1:{holder[0]}/index.html")
    page.wait_for_function("typeof stepState === 'function'")
    first, second, third, other, asked, bare = page.evaluate(
        JS, [row(0), row(2), row(3), row(3, "shot_map"), row(3, needs_look=True), row(2, label=None)])
    b.close()
ok("CONTROL: a first try looks as it always did", "again" not in first["stage"] and "started again" not in first["card"], first["stage"])
ok("a second try says so on its line", second["stage"] == "Trying again (try 2) — Getting Gordon's finished video ready", second["stage"])
ok("and in a box, with why and since when", all(w in second["card"] for w in ("started again", "it ran out of time", "nothing for you to do yet", "ago")))
ok("a third try says the one thing to do", "The one thing to do: tell Claude Code" in third["card"])
ok("it holds in the seconds before the step has its own sentence", "Gordon" in bare["stage"] and "Trying again" in bare["stage"], bare["stage"])
ok("an old count for another step shows nothing", "started again" not in other["card"])
ok("a question for Jodie comes first", "started again" not in asked["card"] and "Trying again" not in asked["stage"], asked["stage"])

# ── the credit total ─────────────────────────────────────────────────────────────
n = 75
docs = TMP / f"PP-EP{n}" / "docs"
docs.mkdir(parents=True)
c = Ctx()
c.mock, c.ep, c.provider = False, {"ep_number": n}, type("Pr", (), {"pp": TMP})
ok("with no spend record the old count stands", E.credits_spent(c, 75) == 75)
(docs / E.hf_guard.LEDGER_NAME).write_text(json.dumps({"jobs": [{"counted": 79}, {"counted": 7.5}]}), encoding="utf-8")
ok("the board's credits come from the spend record", E.credits_spent(c, 75) == 86.5, E.credits_spent(c, 75))

print(f"\n{'ALL GREEN' if not FAIL else str(len(FAIL)) + ' FAILED: ' + '; '.join(FAIL)}")
sys.exit(1 if FAIL else 0)
