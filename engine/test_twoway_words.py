#!/usr/bin/env python3
"""test_twoway_words.py — a two-way's words, approved ON THE BOARD (Jodie, 23 Dec 2026).

    python engine/test_twoway_words.py

Runs EP66's REAL article and REAL draft through the runner in a sandbox (nothing on the Drive,
the rail or the real twoway_pairs.json is touched; the rail is a dict). Proves:
  A. the gate STAYS SHUT for: no draft; the DRAFT itself; a wrong-series file; a file saying
     "NOT APPROVED"; an APPROVED file with no click; a click on a DIFFERENT text;
  B. the preview is composed by the existing code, posted, and nothing is written as approved;
  C. her change request is recorded as an open item and clears nothing it should not;
  D. a changed draft clears an approval;
  E. her click opens it: the approved file is exactly the text she approved, the close and
     chips are in the settings with her name, the changes are sanctioned, and the runner goes
     on to the HeyGen paste step and STOPS — and the compose proves the words byte for byte;
  F. EP49-EP59's gate is the old one, found by episode number, never by "Part N".
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
REAL = pathlib.Path(os.environ.get("PP_VIDEOS_DIR", r"G:\My Drive\PP Videos"))
SAND = pathlib.Path(tempfile.mkdtemp(prefix="twoway_words_"))
PAIRS = SAND / "twoway_pairs.json"
# EP66's close and chip lines were approved for real on 24 Dec 2026 and are in the real settings file, so
# a plain copy has nothing left to approve. The sandbox starts from the day before: same file, not yet decided.
_start = json.loads((HERE / "twoway_pairs.json").read_text(encoding="utf-8"))
_mm = next(p for p in _start["pairs"] if p["id"] == "magic-multiples")
_mm.update(close=None, close_approved=None)
_mm.pop("roles_approved", None)
for _w in _mm["writers"].values():
    _w["role"] = None
PAIRS.write_text(json.dumps(_start, ensure_ascii=False, indent=1), encoding="utf-8")
SAND_PAIRS = PAIRS.read_bytes()
os.environ["PP_TWOWAY_PAIRS_FILE"] = str(PAIRS)      # every tool the runner starts inherits it
os.environ["PP_VIDEOS_DIR"] = str(SAND)
REAL_PAIRS = (HERE / "twoway_pairs.json").read_bytes()

import twoway_pairs as tp   # noqa: E402
import twoway_run as tr     # noqa: E402
import twoway_words as tw   # noqa: E402

assert tp.PAIRS_FILE == PAIRS, tp.PAIRS_FILE
FAILS: list[str] = []


def check(label, ok, detail=""):
    print(("  PASS  " if ok else "  FAIL  ") + label + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(label)


def stop_of(ep):
    s = tr.advance(ep)
    return s


cap = sorted((REAL / "docs").glob("EP66-source-article-*.md"))
draft_real = REAL / tw.DRAFTS / "EP66-new-words-DRAFT.md"
if not cap or not draft_real.is_file():
    print("EP66's capture or draft is not on this machine — SKIPPED, not passed")
    sys.exit(2)
(SAND / "docs" / "two-way-words-drafts").mkdir(parents=True)
shutil.copy2(cap[0], SAND / "docs" / cap[0].name)
DRAFTS = SAND / tw.DRAFTS
ROW = {"id": 0, "source_url": "https://example.invalid/go-for-those-magic-multiples-part-2-20140409",
       "format": "two-way", "title": "Go For Those Magic Multiples Part 2", "script_read": False,
       "title_approved": False, "words_approved_at": None, "script_snapshot": None,
       "script_sha256": None, "script_notes": None}
row = dict(ROW)
ep = tr.Ep(66, SAND, rail_row=row, offline=True)

# ── A ──────────────────────────────────────────────────────────────────────────
print("\n-- A. the gate stays shut --")
s = stop_of(ep)
WF = tr.words_file(ep)
check("no draft yet: stops at the words gate, asking for Cowork's draft by EPISODE NUMBER",
      s is not None and s.gate == "words" and "EP66-new-words-DRAFT.md" in s.message, s and s.message)
check("  nothing posted to the board", row["script_snapshot"] is None)

# a wrong-series file, an APPROVED file for another episode, a "NOT APPROVED" file — all in the
# drafts folder, none of them EP66's draft. And a planted APPROVED file in the EPISODE's docs.
good = draft_real.read_text(encoding="utf-8")
approvedish = good.replace(next(ln for ln in good.splitlines() if ln.lower().startswith("status:")),
                           "Status: APPROVED")
(DRAFTS / "Magic-Multiples-Part-2-new-words-APPROVED.md").write_text(approvedish, encoding="utf-8")
(DRAFTS / "EP67-new-words-APPROVED.md").write_text(approvedish, encoding="utf-8")
(DRAFTS / "EP66-new-words-APPROVED.md").write_text(approvedish, encoding="utf-8")
s = stop_of(ep)
check("a wrong-series file, another episode's and an APPROVED file in the drafts folder: SHUT",
      s is not None and s.gate == "words" and not WF.exists(), s and s.message)
check("  and still nothing posted (there is no draft for EP66)", row["script_snapshot"] is None)
(DRAFTS / "EP66-new-words-APPROVED.md").unlink()

WF.write_text(good.replace("Status: DRAFT", "Status: NOT APPROVED", 1), encoding="utf-8")
check("a 'Status: NOT APPROVED' file in the episode: SHUT", not tr.words_done(ep))
WF.write_text(approvedish, encoding="utf-8")
check("a well-formed 'Status: APPROVED' file with NO CLICK: SHUT", not tr.words_done(ep))
WF.write_text(approvedish + f"\n{tw.APPROVAL_LINE} forged; script sha256 {'0' * 64}\n", encoding="utf-8")
check("an APPROVED file claiming a board approval the rail does not hold: SHUT",
      not tr.words_done(ep))
WF.unlink()
check("status_exact: exactly 'Status: APPROVED' only",
      tw.status_exact("Status: APPROVED\n") and not tw.status_exact("Status: NOT APPROVED\n")
      and not tw.status_exact("Status: APPROVED by nobody\n")
      and not tw.status_exact("Status: APPROVED\nStatus: DRAFT\n"))
dn = SAND / "PP-EP66-x" / "docs" / "EP66-new-words-DRAFT-APPROVED.md"
check("a file with DRAFT in its name is never approved words",
      not tw.board_approved(dn, {"script_read": True}))

# ── B ──────────────────────────────────────────────────────────────────────────
print("\n-- B. the DRAFT goes on the board; nothing is approved --")
shutil.copy2(draft_real, DRAFTS / draft_real.name)
s = stop_of(ep)
check("the DRAFT: stops at the words gate, 'on the board'",
      s is not None and s.gate == "words" and "on the board" in s.message, s and s.message)
check("  the preview is posted with its sha, and every approval field is clear",
      bool(row["script_snapshot"]) and row["script_sha256"] == tw.sha256(row["script_snapshot"])
      and not row["script_read"] and not row["title_approved"] and row["words_approved_at"] is None)
check("  NOTHING written as approved: no words file, settings untouched, no substitutions file",
      not WF.exists() and PAIRS.read_bytes() == SAND_PAIRS
      and not (WF.parent / "sanctioned-substitutions.json").exists())
txt = row["script_snapshot"]
dj = json.loads((WF.parent / "episode.json").read_text(encoding="utf-8"))
first_open = [ln for ln in good.split("## 1.", 1)[1].splitlines()[1:] if ln.strip()][0].strip()
check("  the open is the draft's own words, word for word", first_open in txt, first_open[:60])
check("  the handover starts Steve's first piece", "\nThanks, Gordon. " in txt)
import re  # noqa: E402
labels = re.findall(r"^([A-Z]+) — ", txt, re.M)
npieces = int(re.search(r"IN FILM ORDER — (\d+) pieces", txt).group(1))
check("  every piece is labelled, and only GORDON or STEVE",
      len(labels) == npieces == 31 and set(labels) == {"GORDON", "STEVE"}, (len(labels), npieces))
check("  24 article turns: 12 read by Gordon (Denton Jardine), 12 by Steve (The Optimist)",
      len(re.findall(r"^GORDON — reading Denton Jardine$", txt, re.M)) == 12
      and len(re.findall(r"^STEVE — reading The Optimist", txt, re.M)) == 12)
check("  the actual midroll line is shown (pinned from the pool's draw)",
      "midroll invitation L" in txt)
check("  the close, the RG line and the sign-off are there, in that order",
      0 < txt.index("— the close,") < txt.index("— responsible gambling,") < txt.index("— outro: sign-off,"))
check("  both chip lines and both changes, before and after",
      txt.count(": writer, Practical Punting") == 2 and "CHANGES TO THE ARTICLE'S OWN WORDS — 2" in txt
      and "first two home" in txt and "on the tote." in txt and "This is a nice approach" in txt)
check("  the article's '$44' is spoken as words in the script but shown as printed in the change",
      # EP66 is a writer-grammar episode (twoway_split.GRAMMAR_FROM_EP, 23 Dec 2026):
      # compound numbers are hyphenated there, "forty-four", as Cowork asked.
      "forty-four dollars" in txt and "only $44" in txt)
s2 = stop_of(ep)
check("running again with nothing changed posts nothing new and stays shut",
      s2 is not None and s2.gate == "words" and row["script_snapshot"] == txt)

# ── C ──────────────────────────────────────────────────────────────────────────
print("\n-- C. she asks for a change --")
row.update(script_notes="Make the sign-off warmer.")
s = stop_of(ep)
g = ep.gates().get("words") or {}
check("her request is recorded as an OPEN item, word for word",
      any(c["text"] == "Make the sign-off warmer." and c["status"] == "OPEN" for c in g.get("changes", [])),
      g)
check("  and the gate stays shut, quoting her", s is not None and s.gate == "words"
      and "Make the sign-off warmer." in s.message)
stop_of(ep)
check("  recorded once, however often the runner looks",
      len((ep.gates().get("words") or {}).get("changes", [])) == 1)

# ── D ──────────────────────────────────────────────────────────────────────────
print("\n-- D. the text changes after an approval: the approval is cleared --")
row.update(script_read=True, title_approved=True, words_approved_at="2026-12-23T10:00:00+00:00")
d2 = good.replace("I'll see you next time.", "I'll see you next time, all the best.")
assert d2 != good
(DRAFTS / draft_real.name).write_text(d2, encoding="utf-8")
s = stop_of(ep)
check("a changed draft: the new text is posted and her approval CLEARED",
      row["script_snapshot"] != txt and "all the best" in row["script_snapshot"]
      and not row["script_read"] and not row["title_approved"] and row["words_approved_at"] is None,
      {k: row[k] for k in ("script_read", "title_approved", "words_approved_at")})
check("  her change note is cleared for the new version (it stays recorded as an item)",
      row["script_notes"] is None and len((ep.gates().get("words") or {}).get("changes", [])) == 1)
check("  and nothing was written as approved", not WF.exists() and PAIRS.read_bytes() == SAND_PAIRS)
(DRAFTS / draft_real.name).write_text(good, encoding="utf-8")
stop_of(ep)
check("back to the real draft: its own text is posted again", row["script_snapshot"] == txt)

print("\n-- A (cont). a click on a DIFFERENT text opens nothing --")
row.update(script_read=True, title_approved=True, words_approved_at="2026-12-23T10:05:00+00:00",
           script_sha256="f" * 64)
s = stop_of(ep)
check("approval fields set but the sha is not the posted text's: nothing written, approval cleared",
      not WF.exists() and PAIRS.read_bytes() == SAND_PAIRS and not row["script_read"]
      and row["script_sha256"] == tw.sha256(txt), s and s.message)

# ── E ──────────────────────────────────────────────────────────────────────────
print("\n-- E. her click --")
row.update(script_read=True, title_approved=True, words_approved_at="2026-12-23T11:30:00+00:00",
           title="Standout Trifecta Bets: The AB/Field Method")
s = stop_of(ep)
check("past the words gate, on to the HeyGen paste step, and STOPS there",
      s is not None and s.gate == "render_paste", f"{s.kind} {s.step} {s.gate}: {s.message[:160]}" if s else "")
body = WF.read_text(encoding="utf-8") if WF.exists() else ""
check("  EP66-new-words-APPROVED.md: Status exactly APPROVED, her click and the sha recorded",
      tw.status_exact(body) and tw.approval_in_file(body) == tw.sha256(txt)
      and "Jodie on the board at 2026-12-23T11:30:00+00:00" in body)
check("  every word of the draft's sections is as the draft has it (only Status and the "
      "midroll heading changed)",
      [ln for ln in body.splitlines() if not ln.startswith(("Status:", tw.APPROVAL_LINE, "## 4."))]
      == [ln for ln in good.splitlines() if not ln.lower().startswith(("status:", "## 4."))])
check("  the gate's own test now says done", tr.words_done(ep))
pairs = json.loads(PAIRS.read_text(encoding="utf-8"))
mm = next(p for p in pairs["pairs"] if p["id"] == "magic-multiples")
check("  the close and both chip lines are in the settings, with 'Jodie' and the date",
      mm["close"] == "That was Denton Jardine and The Optimist, from the pages of Practical Punting — "
                     "read by Steve and me."
      and mm["writers"]["DJ"]["role"] == mm["writers"]["TO"]["role"] == "writer, Practical Punting"
      and "Jodie" in mm["close_approved"] and "23 Dec 2026" in mm["close_approved"]
      and "Jodie" in mm.get("roles_approved", ""), mm)
check("  the REAL settings file is untouched", (HERE / "twoway_pairs.json").read_bytes() == REAL_PAIRS)
subs = json.loads((WF.parent / "sanctioned-substitutions.json").read_text(encoding="utf-8"))["substitutions"]
check("  the two changes are sanctioned substitutions, naming her approval",
      [s_["id"] for s_ in subs] == ["W1", "W2"] and all("Jodie" in s_["ruling"] for s_ in subs))
check("  what will be rendered is what she approved, byte for byte",
      tw.composed_now(66, SAND) == txt)
gw = ep.gates().get("words") or {}
check("  the gate record: approved on the board, her change request closed",
      gw.get("verdict") == "approved" and all(c["status"] == "DONE" for c in gw.get("changes", [])))
man = json.loads((WF.parent / "script-manifest-DJ.json").read_text(encoding="utf-8"))
gordon = (WF.parent / "spoken-words-DJ.txt").read_text(encoding="utf-8")
steve = (WF.parent / "spoken-words-TO.txt").read_text(encoding="utf-8")
mid_id = re.search(r"midroll invitation (L\d)", txt).group(1)
mid_text = txt.split(f"midroll invitation {mid_id}, as himself\n", 1)[1].split("\n\n", 1)[0]
why = (man["midroll_line_id"] == mid_id, mid_text in gordon,
       "That was Denton Jardine and The Optimist" in gordon,
       re.search(rf"^## 4\. MIDROLL — {mid_id} ", body, re.M) is not None,
       "first two home" in gordon and "on the tote." in gordon and "NSW TAB" not in gordon,
       steve.startswith("Thanks, Gordon. ") and "This is a nice approach" in steve)
check("  the HeyGen scripts: the midroll she was shown, her close, and both changes made",
      all(why), why)
s = stop_of(ep)
check("  running again stays stopped at the HeyGen paste step (no render)",
      s is not None and s.gate == "render_paste")
row.update(words_approved_at=None, script_read=False)
check("  if she withdraws the approval on the board, the gate is shut again", not tr.words_done(ep))

# ── F ──────────────────────────────────────────────────────────────────────────
print("\n-- F. EP49-EP59 keep the gate they had --")
check("EP59 is not on the board; EP60 is", not tw.on_board(59) and tw.on_board(60))
(SAND / "PP-EP59-Sandbox" / "docs").mkdir(parents=True)
old = tr.Ep(59, SAND, rail_row=dict(ROW), offline=True)
old_wf = tr.words_file(old)
old_wf.write_text("Status: APPROVED\n", encoding="utf-8")
check("EP59: the file in the episode is done, exactly as before", tr.words_done(old))
old_wf.unlink()
(DRAFTS / "Fundamentals-Part-9-new-words-APPROVED.md").write_text("Status: APPROVED\n", encoding="utf-8")
try:
    tr.do_words(old)
    got = "opened"
except tr.Stop as x:
    got = x.gate
check("EP59: a 'Part N' file is never taken for it (by episode number only)",
      got == "words" and not old_wf.exists())
(DRAFTS / "EP59-new-words-APPROVED.md").write_text("Status: NOT APPROVED\n", encoding="utf-8")
try:
    tr.do_words(old)
    got = "opened"
except tr.Stop as x:
    got = x.gate
check("EP59: its own file saying NOT APPROVED stays shut", got == "words" and not old_wf.exists())
(DRAFTS / "EP59-new-words-APPROVED.md").write_text("Status: APPROVED\n\nwords\n", encoding="utf-8")
tr.do_words(old)
check("EP59: its own file, Status exactly APPROVED, is copied in", old_wf.is_file())

shutil.rmtree(SAND, ignore_errors=True)
print("\nALL PASS" if not FAILS else f"\n{len(FAILS)} FAILED:\n  " + "\n  ".join(FAILS))
sys.exit(1 if FAILS else 0)
