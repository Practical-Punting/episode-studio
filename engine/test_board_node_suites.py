#!/usr/bin/env python3
"""Every test_board_*.mjs beside app.js runs with the rest of the suites.

run_suite.py opens test_*.py only, so until 30 Dec 2026 the board's own tests ran when somebody
remembered to. They are FOUND here, not listed, so a new one is covered the day it is added.

    python engine/test_board_node_suites.py
"""
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

found = sorted(REPO.glob("test_board_*.mjs"))
bad = [] if any(t.name == "test_board_approvals.mjs" for t in found) else ["test_board_approvals.mjs is missing"]
for t in found:
    r = subprocess.run(["node", str(t)], cwd=REPO, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=300)
    print(f"  {'ok  ' if r.returncode == 0 else '!!  '}{t.name}")
    if r.returncode:
        bad.append(t.name)
        print("\n".join((r.stdout + r.stderr).strip().splitlines()[-25:]))
print(f"\n{len(found)} board suites, {len(bad)} failed" + (": " + ", ".join(bad) if bad else ""))
sys.exit(1 if bad else 0)
