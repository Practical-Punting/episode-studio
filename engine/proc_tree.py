"""Run a program with a time limit, and when the time is up stop it AND everything it started.

subprocess.run stops only the program it started. EP76, 29 Dec 2026: the word matching hit its limit three
times, and each time the helper doing the real work was left behind, using the computer for ever.
"""
from __future__ import annotations

import subprocess
import sys


def stop_tree(p: subprocess.Popen) -> None:
    if sys.platform == "win32":
        subprocess.Popen(["taskkill", "/PID", str(p.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL).wait(30)
    if p.poll() is None:
        p.kill()


def run(args, *, timeout, cwd=None) -> subprocess.CompletedProcess:
    """Like subprocess.run(capture_output=True), in UTF-8. Raises TimeoutExpired once the tree is stopped."""
    p = subprocess.Popen([str(a) for a in args], cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    try:
        out, err = p.communicate(timeout=timeout)
    except BaseException:
        stop_tree(p)
        try:
            p.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            pass
        raise
    return subprocess.CompletedProcess(p.args, p.returncode, out, err)
