#!/usr/bin/env python3
"""EP54 — THE END OF SPEECH LANDED BEFORE THE SIGN-OFF, AND PASS B WENT NEGATIVE.

    python .claude/skills/pp-episode-production/scripts/test_speech_end_signoff.py

EP54 "Attainable Targets (Part 6)" halted three times at pass B: ffmpeg refused
`tpad stop_duration = -1.32`, the END CARD. Nothing on screen was too long.
build_shot_map took the end of speech from the last pause of 0.55s or more in
Gordon's render. Since EP31 the render stops ~0.5s after his last word, so that
pause is normally the one leading INTO the sign-off paragraph — the house ending
(Jodie, 30 Sep 2026: speech under the warranty slide is acceptable). EP54 had no
such pause, so the "last pause" was 13.5s earlier, mid free-guide line: the last
shot ended 13.5s before it started and the end card was given -1.32s to live.

WHAT MUST HOLD, all on REAL inputs from the Drive:
  · EP54 builds: the end card has positive room, and the warranty comes in no
    earlier than the sign-off's first word and before Gordon's last word.
  · EP50, EP51 and EP52 are BYTE-IDENTICAL — shot map and pass-B graph both —
    to what they built with. Their endings are the house style and must not move.
    ONE STEP IS ALLOWED ON TOP: the whole-mix volume in front of the limiter, added on
    purpose on 28 Dec 2026 (59e551b, PP-STANDARDS "Audio") after these three were built.
    It must be there once, in that exact place, carrying the gain it was given. It is
    taken out and every other byte must still match.

Run it against another script to watch it fail:
    set SHOT_MAP_SCRIPT=<path to a changed build_shot_map.py>
    set ASSEMBLE_SCRIPT=<path to a changed assemble_episode.py>
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:                                                  # noqa: BLE001
        pass

HERE = Path(__file__).resolve().parent
SHOT_MAP = Path(os.environ.get("SHOT_MAP_SCRIPT") or HERE / "build_shot_map.py")
ASSEMBLE = Path(os.environ.get("ASSEMBLE_SCRIPT") or HERE / "assemble_episode.py")
PP = Path(os.environ.get("PP_VIDEOS_DIR", str(Path("G:/My Drive") / "PP Videos")))
PASS, FAIL = [], []


def check(name, cond, why=""):
    (PASS if cond else FAIL).append(name)
    print(("  ok   " if cond else "  FAIL ") + name + (f"\n         <- {why}" if not cond and why else ""))


def episode_dir(n: int):
    """By NUMBER, never a written-out name — the stage-8 close-out renames folders."""
    hits = sorted(p for p in PP.glob(f"PP-EP{n:02d}*") if p.is_dir())
    return hits[0] if hits else None


def build(d: Path):
    """The shot map from the episode's real render, words and aligned.srt — in a temp dir."""
    out = Path(tempfile.mkdtemp(prefix="speech_end_"))
    shutil.copyfile(d / "renders/aligned.srt", out / "aligned.srt")
    r = subprocess.run([sys.executable, str(SHOT_MAP), str(d / "renders/presenter-master.mp4"),
                        str(d / "docs/spoken-words.txt"), str(out)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return out, r


def pass_b(d: Path, shot_map: Path, *gain: str) -> bytes:
    """Exactly as the build writes it: RAW bytes (the assembler emits CRLF on Windows)."""
    return subprocess.run([sys.executable, str(ASSEMBLE), str(d / "docs/episode.json"),
                           str(shot_map), "B", *gain], capture_output=True, cwd=str(d)).stdout


def without_mix_volume(graph: bytes, gain: str):
    """The graph with the whole-mix volume step taken out, or None if it is not there exactly
    once, between the mix and the limiter, at this gain."""
    mix, step, limiter = b"[sp][mus]amix=inputs=2:duration=first:normalize=0,", \
        f"volume={gain}dB,".encode(), b"alimiter="
    if graph.count(mix + step + limiter) != 1:
        return None
    return graph.replace(mix + step + limiter, mix + limiter)


def srt_cues(p: Path):
    def t(s):
        h, m, x = s.split(":")
        return int(h) * 3600 + int(m) * 60 + float(x.replace(",", "."))
    raw = p.read_text(encoding="utf-8-sig").replace("\r", "")
    return [(t(a), t(b), txt.replace("\n", " ")) for a, b, txt in
            re.findall(r"(\d+:\d+:[\d,]+) --> (\d+:\d+:[\d,]+)\n(.*?)(?:\n\n|\Z)", raw, re.S)]


print(f"shot map script under test: {SHOT_MAP}")

# ── EP54: the episode that could not be built ─────────────────────────────────
print("\n-- EP54: its real inputs must build, with the house ending --")
d54 = episode_dir(54)
if not d54 or not (d54 / "renders/presenter-master.mp4").is_file():
    check("EP54's render and aligned.srt are on this machine", False,
          "cannot run the acceptance case — the Drive files are not here")
else:
    out, r = build(d54)
    sm_path = out / "shot-map.json"
    check("the shot map is written", sm_path.is_file(), (r.stderr or r.stdout)[-300:])
    if sm_path.is_file():
        sm = json.loads(sm_path.read_text(encoding="utf-8"))
        last = sm[-1]
        check("no shot before the last ends before it starts",
              all(s["end"] > s["start"] for s in sm[:-1]))
        check(f"🔴 the last shot does not end 13.5s before it starts "
              f"({last['start']} -> {last['end']})",
              last["end"] >= last["start"] - 1.0,
              "the end of speech was taken from a pause mid-way through the free-guide line")
        g = pass_b(d54, sm_path).decode("utf-8")
        ec = re.search(r"tpad=stop_mode=clone:stop_duration=([-\d.]+),[^\n]*?setpts=PTS\+([\d.]+)/TB\[ec\]", g)
        wr = re.search(r"setpts=PTS\+([\d.]+)/TB\[wr\]", g)
        check("the pass-B graph has an end card and a warranty", bool(ec and wr), g[-300:])
        if ec and wr:
            ec_hold, ec_in, wr_in = float(ec[1]), float(ec[2]), float(wr[1])
            check(f"🔴 the END CARD has positive room ({ec_hold}s) — ffmpeg refused -1.32",
                  ec_hold > 0)
            head = json.loads((d54 / "docs/episode.json").read_text(encoding="utf-8")) \
                .get("build", {}).get("title_head", 7.0)
            cues = srt_cues(d54 / "renders/aligned.srt")
            signoff = next((c for c in cues if c[2].startswith("That's me")), None)
            last_word = cues[-1][1] + head
            check("the sign-off line is found in aligned.srt", signoff is not None)
            if signoff:
                so = signoff[0] + head
                check(f"🔴 the warranty ({wr_in:.2f}s) comes in no earlier than "
                      f"\"That's me for this one\" ({so:.2f}s)", wr_in >= so,
                      f"it lands {so - wr_in:.2f}s before the sign-off begins")
                check(f"  and over the sign-off, before the last word ({last_word:.2f}s) — "
                      f"the house look", wr_in < last_word)
            total = re.search(r"whole_dur=([\d.]+)", g)
            check("  and the video runs past Gordon's last word",
                  bool(total) and float(total[1]) > last_word,
                  f"video length {total and total[1]} vs last word {last_word:.2f}")
    shutil.rmtree(out, ignore_errors=True)

# ── EP50-52: the house ending must not move by a single byte ──────────────────
print("\n-- EP50, EP51, EP52: what they built with, plus the whole-mix volume and nothing else --")
for n in (50, 51, 52):
    d = episode_dir(n)
    if not d or not (d / "renders/passB_graph.txt").is_file():
        check(f"EP{n}'s inputs are on this machine", False, "cannot run this case")
        continue
    out, r = build(d)
    sm_path = out / "shot-map.json"
    same_sm = sm_path.is_file() and sm_path.read_bytes() == (d / "renders/shot-map.json").read_bytes()
    check(f"EP{n} shot map is byte-identical to the one it built with", same_sm,
          (r.stderr or r.stdout)[-300:])
    if sm_path.is_file():
        built = (d / "renders/passB_graph.txt").read_bytes()
        for gain, args in (("0", ()), ("1.1", ("1.1",))):       # as it stands, and turned up
            check(f"EP{n} pass-B graph at {gain} dB: only the whole-mix volume step is new",
                  without_mix_volume(pass_b(d, sm_path, *args), gain) == built,
                  "something else moved, or the volume step is missing or out of place")
    shutil.rmtree(out, ignore_errors=True)

print(f"\nspeech end and the sign-off: {len(PASS)} passed, {len(FAIL)} failed")
sys.exit(1 if FAIL else 0)
