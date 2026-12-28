#!/usr/bin/env python3
"""trim_master_lead_in: a silent head comes off, and a first word never does (A35).

    python -X utf8 engine/test_trim_lead_in.py

A video made from the HeyGen template speaks at 0.00s; one from the editor idles for six seconds
first. Tiny made-up films, real ffmpeg.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import providers                  # noqa: E402

for s in (sys.stdout, sys.stderr):
    s.reconfigure(encoding="utf-8", errors="replace")
bad = []


def ok(what, cond, got=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {what}" + ("" if cond else f"\n       got: {got}"))
    if not cond:
        bad.append(what)


def film(spoken: str, secs=9) -> Path:
    """`spoken` is an ffmpeg expression for when there is sound."""
    f = Path(tempfile.mkdtemp(prefix="t-trim-")) / "presenter-master.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=gray:s=160x90:r=25:d={secs}",
                    "-f", "lavfi", "-i", f"aevalsrc='0.3*sin(2*PI*300*t)*({spoken})':s=48000:d={secs}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(f)], check=True)
    return f


def length(f) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                 "csv=p=0", str(f)], capture_output=True, text=True).stdout)


for what, spoken in (("speech from the first instant", "1"),
                     ("a short first word, then a pause", "lt(t,0.3)+gt(t,1.2)"),
                     ("a first word a moment in, then a pause", "between(t,0.12,0.4)+gt(t,1.4)")):
    f = film(spoken)
    before = f.read_bytes()
    said = providers.trim_master_lead_in(f)
    ok(f"{what}: nothing is cut", f.read_bytes() == before, said)
f = film("gt(t,6)")
said = providers.trim_master_lead_in(f)
ok("six silent seconds: cut to a breath", abs(length(f) - (9 - 6 + providers.HEAD_BREATH)) < 0.15,
   (said, length(f)))

print(f"\n{'ALL PASS' if not bad else str(len(bad)) + ' FAILED: ' + '; '.join(bad)}")
raise SystemExit(1 if bad else 0)
