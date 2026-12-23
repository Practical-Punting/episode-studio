#!/usr/bin/env python3
"""test_twoway_pairs_ebook.py — the e-book's speaker colours follow the READER.

    python engine/test_twoway_pairs_ebook.py

The two colours in ebook-template.html (p.spk-BB / p.spk-BM) are Gordon's and Steve's. An
episode by Denton Jardine (Gordon) and The Optimist (Steve) must give DJ's turns Gordon's
colour and TO's turns Steve's — through engine/twoway_pairs.asset_keys — while every
Brian/Barry e-book keeps exactly the classes it has always had. Kept apart from
test_twoway_pairs.py because author_ebook is loaded by the engine and lands on its own,
only when nothing is building (docs/PLAN-twoway-writer-pairs.md, stage 3).
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / ".claude/skills/pp-episode-production/scripts"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import twoway_pairs as tp   # noqa: E402
import author_ebook as ae   # noqa: E402

FAILS = []


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if detail else ""))
    if not ok:
        FAILS.append(label)


cfg = tp.load()
fund_spk = tp.speakers_block(next(p for p in cfg["pairs"] if p["id"] == "fundamentals"), cfg)
mm_spk = tp.speakers_block(next(p for p in cfg["pairs"] if p["id"] == "magic-multiples"), cfg)

print("-- the e-book's speaker colours follow the READER --")
body66 = ("<p>The Optimist (TO): One.</p>\n<p>Denton Jardine (DJ): Two.</p>\n"
          "<p>TO: Three.</p>\n<p>DJ: Four.</p>")
marked = ae.mark_speakers(body66, ae.speaker_classes({"speakers": mm_spk}))
cls = re.findall(r'class="speaks (spk-\w+)"', marked)
check("all four EP66 turns are marked, the full-name labels included", len(cls) == 4, str(cls))
check("  Denton Jardine (Gordon) takes Gordon's colour, The Optimist (Steve) Steve's",
      cls == ["spk-BM", "spk-BB", "spk-BM", "spk-BB"], str(cls))
check("  and the words are untouched (markup only)",
      re.sub(r"<[^>]+>", "", marked) == re.sub(r"<[^>]+>", "", body66))
check("Brian/Barry: classes are their own initials, as every published e-book has them",
      ae.speaker_classes({"speakers": fund_spk}) == {"BB": "BB", "BM": "BM"})
check("a single-presenter e-book gets no speaker classes at all",
      ae.speaker_classes({"format": "single"}) == {})
tpl = (HERE.parent / ".claude/skills/pp-episode-production/assets/ebook-template.html").read_text(
    encoding="utf-8")
check("the template still styles exactly the two reader keys the code emits",
      set(re.findall(r"p\.spk-(\w+)\s*\{", tpl)) == {r["asset_key"] for r in cfg["readers"].values()})

print("\n" + ("two-way pairs e-book: ALL PASS" if not FAILS else f"{len(FAILS)} FAIL"))
sys.exit(1 if FAILS else 0)
