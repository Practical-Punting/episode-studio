#!/usr/bin/env python3
"""test_twoway_pairs.py — two-ways for ANY pair of writers (docs/PLAN-twoway-writer-pairs.md).

    python engine/test_twoway_pairs.py

A. The Fundamentals entry builds EXACTLY the speakers block EP49/EP55–EP59 carry (the old
   hard-coded table, kept here as the historical fixture), and every real one on the Drive.
B. ATTACKS on the settings file — each must be refused in plain words (control: the real
   file passes first).
C. Finding a pair needs BOTH initials AND both names; never a near miss.
D. What is still undecided is reported, never filled (EP66's pair today: three things).
E. A MADE-UP PAIR that exists only in this test runs the runner's stage 1 with NO code change:
   split, episode.json (Gordon's writer first even when the byline names him second), the
   rail's readers, the words gate, then the wait on undecided values — and a value already in
   episode.json is never overwritten.
F. An UNKNOWN pair stops with one plain question naming both writers; nothing is written.
G. EP66's real article (copied to a sandbox) stops in plain words, never a traceback.
H. Attacks on reading the writers from the article's own labels.
I. Gordon's and Steve's measured grade and eye line follow them to any pair (identity for
   Brian/Barry; the untranslated trap — no grade at all — shown as a control).
J. The close belongs to the pair: Brian/Barry's reads exactly as before; a pair with no
   approved close is refused and told it is Hugh's.

Everything runs in temp folders; the real Drive is only READ (A's speakers check).
"""
import json
import os
import pathlib
import shutil
import sys
import tempfile
import types

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import twoway_pairs as tp   # noqa: E402
import twoway_run as tr     # noqa: E402

REAL = pathlib.Path(os.environ.get("PP_VIDEOS_DIR", r"G:\My Drive\PP Videos"))
FAILS = []


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if detail else ""))
    if not ok:
        FAILS.append(label)


def refused(cfg) -> str | None:
    try:
        tp.validate(cfg)
    except tp.PairsError as e:
        return str(e)
    return None


# THE OLD TABLE, verbatim from twoway_run.py before 23 Dec 2026 — the historical fixture.
OLD_SPEAKERS = {
    "BB": {"name": "Brian Blackwell", "role": "editor, Practical Punting", "reader": "Gordon",
           "template": "brian", "side": "left", "host": True},
    "BM": {"name": "Barry Meadow", "role": "US handicapper", "reader": "Steve",
           "template": "barry", "side": "right", "host": False},
}
OLD_TEMPLATE_NAMES = {"BB": "Gordon two-way small", "BM": "Barry test 2 small "}

# 🔒 A FIXTURE, NOT THE LIVE FILE. D, G and J are about an UNDECIDED pair, and EP66's pair was
# undecided when they were written. Since 23 Dec 2026 Jodie decides its close and chip lines
# ON THE BOARD and the runner writes them into the live file — so these checks run against a
# copy in which magic-multiples is put back to undecided, and the live file is only validated.
LIVE_PAIRS = pathlib.Path(tp.PAIRS_FILE)
_fx = json.loads(LIVE_PAIRS.read_text(encoding="utf-8"))
for _p in _fx["pairs"]:
    if _p["id"] == "magic-multiples":
        _p.update(close=None, close_approved=None)
        _p.pop("roles_approved", None)
        for _w in _p["writers"].values():
            _w["role"] = None
FIXTURE = pathlib.Path(tempfile.mkdtemp(prefix="twoway_pairs_fx_")) / "twoway_pairs.json"
FIXTURE.write_text(json.dumps(_fx, indent=1, ensure_ascii=False), encoding="utf-8")
tp.PAIRS_FILE = FIXTURE
cfg = tp.load()
fund = next(p for p in cfg["pairs"] if p["id"] == "fundamentals")
check("the LIVE settings file is valid as it stands", refused(tp.load(LIVE_PAIRS)) is None
      if LIVE_PAIRS.is_file() else False)

# ── A ───────────────────────────────────────────────────────────────────────────
print("-- A. the Fundamentals pair is exactly what EP49/EP55-EP59 carry --")
blk = tp.speakers_block(fund, cfg)
check("the settings build the old table, value for value", blk == OLD_SPEAKERS)
check("  and text for text (key order included) — how episode.json writes it",
      json.dumps(blk, indent=1, ensure_ascii=False) == json.dumps(OLD_SPEAKERS, indent=1, ensure_ascii=False))
check("  the template names are the old ones, Steve's trailing space included",
      {c: tp.reader(blk[c]["reader"], cfg)["template_name"] for c in blk} == OLD_TEMPLATE_NAMES)
real = []
for d in sorted(REAL.glob("PP-EP[0-9][0-9]-*")):
    f = d / "docs/episode.json"
    if f.is_file():
        e = json.loads(f.read_text(encoding="utf-8"))
        if e.get("format") == "two-way" and (e.get("speakers") or {}).keys() == {"BB", "BM"}:
            real.append((d.name[:7], json.dumps(e["speakers"], indent=1, ensure_ascii=False)))
if real:
    same = [n for n, t in real if t == json.dumps(blk, indent=1, ensure_ascii=False)]
    check(f"every real Brian/Barry episode's speakers block is what the settings build "
          f"({len(same)}/{len(real)}, read only)", len(same) == len(real), ", ".join(same))
else:
    print("  (the Drive is not here — the real-episode half of A is skipped, not passed)")

# ── B ───────────────────────────────────────────────────────────────────────────
print("\n-- B. attacks on the settings file --")
check("CONTROL: the real file passes", refused(cfg) is None)


def mutated(fn):
    c = json.loads(json.dumps(cfg))
    fn(c)
    return c


ATTACKS = {
    "two hosts": lambda c: c["readers"]["Steve"].update(host=True),
    "no host": lambda c: c["readers"]["Gordon"].update(host=False),
    "a reader with no template name": lambda c: c["readers"]["Steve"].pop("template_name"),
    "a pair with three writers": lambda c: c["pairs"][0]["writers"].update(
        XX={"name": "Extra Man", "role": "x", "reader": "Steve"}),
    "a pair with one writer": lambda c: c["pairs"][0]["writers"].pop("BM"),
    "a writer read by nobody we know": lambda c: c["pairs"][0]["writers"]["BM"].update(reader="Hugh"),
    "both writers read by Gordon": lambda c: c["pairs"][0]["writers"]["BM"].update(reader="Gordon"),
    "a close with no approval recorded": lambda c: c["pairs"][1].update(close="That was them."),
    "a blank chip line (not null)": lambda c: c["pairs"][0]["writers"]["BB"].update(role="  "),
    "padded initials": lambda c: c["pairs"][0]["writers"].update({" BX": c["pairs"][0]["writers"].pop("BB")}),
    "the same two writers twice (names differ only in case)": lambda c: c["pairs"].append(
        {"id": "again", "writers": {"BB": {"name": "brian blackwell", "role": "x", "reader": "Gordon"},
                                    "BM": {"name": "BARRY MEADOW", "role": "y", "reader": "Steve"}},
         "close": None, "close_approved": None}),
    "two pairs with one id": lambda c: c["pairs"][1].update(id="fundamentals"),
}
for label, fn in ATTACKS.items():
    why = refused(mutated(fn))
    check(f"refused: {label}", why is not None, why or "ACCEPTED")

# ── C ───────────────────────────────────────────────────────────────────────────
print("\n-- C. finding a pair --")
check("Brian Blackwell (BB) + Barry Meadow (BM) -> fundamentals",
      (tp.find({"BB": "Brian Blackwell", "BM": "Barry Meadow"}, cfg) or {}).get("id") == "fundamentals")
check("Denton Jardine (DJ) + The Optimist (TO) -> magic-multiples",
      (tp.find({"TO": "The Optimist", "DJ": "Denton Jardine"}, cfg) or {}).get("id") == "magic-multiples")
check("names compare case-blind and trimmed",
      (tp.find({"BB": " brian blackwell", "BM": "BARRY MEADOW "}, cfg) or {}).get("id") == "fundamentals")
check("CONTROL: the right names under the wrong initials is NOT a match",
      tp.find({"BX": "Brian Blackwell", "BM": "Barry Meadow"}, cfg) is None)
check("CONTROL: one writer from each pair is NOT a match",
      tp.find({"BB": "Brian Blackwell", "TO": "The Optimist"}, cfg) is None)

# ── D ───────────────────────────────────────────────────────────────────────────
print("\n-- D. what is still undecided --")
check("fundamentals: nothing", tp.undecided(fund) == [])
mm = tp.undecided(next(p for p in cfg["pairs"] if p["id"] == "magic-multiples"))
# (Jodie, 23 Dec 2026: EP66's close is HERS, on the board — not "Hugh's" — so the wording says
# whose it is in general: a person's to approve.)
check("magic-multiples: both chip lines and the close (a person's to approve)", len(mm) == 3
      and any("Denton Jardine" in x for x in mm) and any("The Optimist" in x for x in mm)
      and any("a person's to approve" in x for x in mm), "; ".join(mm))

# ── E ───────────────────────────────────────────────────────────────────────────
print("\n-- E. a MADE-UP pair, settings only, through the runner's stage 1 --")
SAND = pathlib.Path(tempfile.mkdtemp(prefix="twoway_pairs_"))
(SAND / "docs").mkdir()


def capture(n, byline, turns, slug):
    body = "\n\n".join([f"# {slug.upper()}", byline, f"Source: https://example.invalid/{slug}",
                        "---- ARTICLE TEXT BEGINS ----", slug.upper()] + turns
                       + ["---- ARTICLE TEXT ENDS ----"])
    f = SAND / "docs" / f"EP{n}-source-article-{slug}.md"
    f.write_text(body + "\n", encoding="utf-8")
    return f


capture(47, "By Quentin Ashby and Rosalind Vane — PRACTICAL PUNTING - MAY 2031",
        ["Quentin Ashby (QA): I like the inside draw at Flemington over 1200 metres.",
         "Rosalind Vane (RV): The figures say otherwise when the rail is out.",
         "It moves the whole picture.",
         "QA: Then we bet both and see.", "RV: Small stakes until it proves itself."],
        "imaginary-series-part-9")
made_up = {"id": "made-up", "writers": {
    "QA": {"name": "Quentin Ashby", "role": None, "reader": "Steve"},
    "RV": {"name": "Rosalind Vane", "role": None, "reader": "Gordon"}},
    "close": None, "close_approved": None}
pairs_f = SAND / "twoway_pairs.json"


def write_pairs(extra):
    c = json.loads(json.dumps(cfg))
    c["pairs"].append(extra)
    pairs_f.write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding="utf-8")


write_pairs(made_up)
tp.PAIRS_FILE = pairs_f          # the ONLY change: a settings entry. No code.
row = {"source_url": "https://example.invalid/imaginary-series-part-9-20310501", "format": "two-way"}
ep = tr.Ep(47, SAND, rail_row=row, offline=True)
s = tr.advance(ep)
check("stage 1 runs and stops at the words gate", s is not None and s.gate == "words",
      f"{s.kind} {s.step}: {s.message[:90]}" if s else "")
turns = json.loads(ep.p("docs/turns.json").read_text(encoding="utf-8"))["turns"]
check("  the turns are QA's and RV's, in article order, the continuation folded into RV's",
      [t["speaker"] for t in turns if t["speaker"] != "NARR"] == ["QA", "RV", "QA", "RV"]
      and "whole picture" in turns[[t["speaker"] for t in turns].index("RV")]["text"])
e = ep.epj()
check("  episode.json: GORDON'S writer first, though the byline names her second",
      list(e["speakers"]) == ["RV", "QA"] and e["speakers"]["RV"]["reader"] == "Gordon"
      and e["speakers"]["RV"]["host"] is True and e["speakers"]["QA"]["side"] == "right")
check("  the spoken-words files follow the pair",
      (e["spoken_words_file"], e["spoken_words_file_bm"])
      == ("docs/spoken-words-RV.txt", "docs/spoken-words-QA.txt"))
check("  an undecided chip line is written as null, never invented",
      e["speakers"]["RV"]["role"] is None and e["speakers"]["QA"]["role"] is None)
sent = []
sys.modules["rail"] = types.SimpleNamespace(set_fields=lambda rid, f: sent.append(f))
ep_r = tr.Ep(47, SAND, rail_row=dict(row, id=0, twoway={"readers": {"BB": "Gordon", "BM": "Steve"}}))
tr._set_rail(ep_r, 1, "words", "words")
check("  the board is told the episode's OWN readers (not a stale BB/BM)",
      sent and sent[0]["twoway"]["readers"] == {"RV": "Gordon", "QA": "Steve"},
      sent[0]["twoway"].get("readers") if sent else "nothing sent")

drafts = SAND / "docs/two-way-words-drafts"
drafts.mkdir(parents=True)
# EP47: numbered under the board rule's EP60 line, so the words gate is the file one. Since 23
# Dec 2026 that file is found by EPISODE NUMBER — a "Part 9" file is never taken for it.
(drafts / "Imaginary-Part-9-new-words-APPROVED.md").write_text("Status: APPROVED\n\nwords\n", encoding="utf-8")
try:
    tr.do_words(ep)
    part_file = "opened"
except tr.Stop as x:
    part_file = x.gate
check("  a 'Part 9' approved file does NOT open the gate (by episode number only)",
      part_file == "words", part_file)
(drafts / "EP47-new-words-APPROVED.md").write_text("Status: APPROVED\n\nwords\n", encoding="utf-8")
tr.do_words(ep)
check("  past the words gate, the next step is the wait on what people decide",
      tr.where(ep) == (1, "pair_decided", "code"), str(tr.where(ep)))
try:
    tr.do_pair_decided(ep)
    waited = None
except tr.Stop as x:
    waited = x
check("  it WAITS (nothing is wrong), naming both chip lines and the close",
      waited is not None and waited.kind == "wait" and "Quentin Ashby" in waited.message
      and "Rosalind Vane" in waited.message and "closing line" in waited.message,
      waited.message.replace("\n", " ")[:160] if waited else "did not stop")

# A value already in episode.json is never overwritten by the settings.
f = ep.p("docs/episode.json")
e = json.loads(f.read_text(encoding="utf-8"))
e["speakers"]["RV"]["role"] = "already here"
f.write_text(json.dumps(e, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
made_up["writers"]["QA"]["role"] = "form analyst"
made_up["writers"]["RV"]["role"] = "from the settings"
write_pairs(made_up)
try:
    tr.do_pair_decided(ep)
    waited = None
except tr.Stop as x:
    waited = x
e = ep.epj()
check("  a chip line decided later is copied in (blanks only)", e["speakers"]["QA"]["role"] == "form analyst")
check("  CONTROL: a value already in episode.json is NOT overwritten",
      e["speakers"]["RV"]["role"] == "already here")
check("  still waiting on the close alone",
      waited is not None and "closing line" in waited.message and "chip" not in waited.message)
made_up["close"] = "That was Quentin and Rosalind."
made_up["close_approved"] = "a test, not Hugh"
write_pairs(made_up)
check("  once everything is decided, it moves on to composing", tr.where(ep) == (1, "compose", "code"),
      str(tr.where(ep)))

# ── F ───────────────────────────────────────────────────────────────────────────
print("\n-- F. an UNKNOWN pair stops with one plain question --")
capture(78, "By Ursula Wren and Victor Hale — PRACTICAL PUNTING - JUNE 2031",
        ["UW: One idea.", "VH: Another idea."], "unknown-pair-part-1")
ep = tr.Ep(78, SAND, rail_row=dict(row, source_url="https://example.invalid/unknown-pair-part-1-20310601"),
           offline=True)
s = tr.advance(ep)
check("a FAULT at the split, naming both writers and asking who reads whom",
      s is not None and s.kind == "fault" and s.step == "split" and "Ursula Wren" in s.message
      and "Victor Hale" in s.message and "Gordon and Steve" in s.message, s.message[:140] if s else "")
check("  nothing written (no turns.json)", not ep.p("docs/turns.json").exists())
check("  no traceback in what she reads", s is not None and "Traceback" not in s.message)

# ── G ───────────────────────────────────────────────────────────────────────────
print("\n-- G. EP66's real article --")
tp.PAIRS_FILE = FIXTURE          # EP66's pair as it was before her decisions (see the top)
cap66 = sorted((REAL / "docs").glob("EP66-source-article-*.md"))
if cap66:
    shutil.copy2(cap66[0], SAND / "docs" / cap66[0].name)
    ep = tr.Ep(66, SAND, rail_row=dict(row, source_url="https://example.invalid/go-for-those-magic-"
                                       "multiples-part-2-20140409"), offline=True)
    s = tr.advance(ep)
    # Its byline names ONE writer ("By Denton Jardine"); the article labels both, "The Optimist
    # (TO):" and "Denton Jardine (DJ):" (stage 2). On 23 Dec it crashed here with a traceback.
    check("EP66 runs stage 1 and stops at the words gate", s is not None and s.gate == "words",
          f"{s.kind} {s.step}: {s.message[:100]}" if s else "")
    turns = json.loads(ep.p("docs/turns.json").read_text(encoding="utf-8"))["turns"]
    spoken = [t for t in turns if t["speaker"] != "NARR"]
    check("  24 spoken turns, strictly alternating, The Optimist first (as the page runs)",
          [t["speaker"] for t in spoken] == ["TO", "DJ"] * 12, " ".join(t["speaker"] for t in spoken))
    body = cap66[0].read_text(encoding="utf-8").split("---- ARTICLE TEXT BEGINS ----", 1)[1]
    body = body.replace("\u00ad", "")        # soft hyphens come off the turn text by ruling (11 Nov)
    pos, inorder = 0, True
    for t in turns:
        for para in t["text"].split("\n\n"):
            i = body.find(para, pos)
            inorder = inorder and i >= 0
            pos = i + len(para) if i >= 0 else pos
    check("  every turn is the article's own words, in the article's order", inorder)
    check("  nothing spoken is the intro, the headline or the part links (all NARR)",
          [t["text"][:12] for t in turns if t["speaker"] == "NARR"]
          == ["GO FOR THOSE", "In this seri", "Click here t", "Click here t"])
    e = ep.epj()
    check("  episode.json: Gordon reads Denton Jardine (first, host), Steve reads The Optimist",
          list(e["speakers"]) == ["DJ", "TO"] and e["speakers"]["DJ"]["reader"] == "Gordon"
          and e["speakers"]["TO"]["reader"] == "Steve" and e["speakers"]["DJ"]["host"] is True)
    check("  the two chip lines are null (yours and Hugh's to decide), not invented",
          e["speakers"]["DJ"]["role"] is None and e["speakers"]["TO"]["role"] is None)
else:
    print("  (EP66's capture is not here — G skipped, not passed)")

# ── H ───────────────────────────────────────────────────────────────────────────
print("\n-- H. attacks on reading the writers from the article's labels --")
import twoway_split as ts   # noqa: E402


def cap_text(byline, paras):
    return "\n\n".join(["# X", byline, "---- ARTICLE TEXT BEGINS ----", "X"] + paras
                       + ["---- ARTICLE TEXT ENDS ----"]) + "\n"


def splits(byline, paras):
    try:
        return ts.split_turns(cap_text(byline, paras))[1], None
    except ts.Unsplittable as e:
        return None, str(e)


ok, why = splits("By Ann Archer — PP - MAY 2031", ["Ann Archer (AA): One.", "Bob Bell (BB): Two."])
check("CONTROL: one byline name + two properly labelled writers splits",
      ok == {"AA": "Ann Archer", "BB": "Bob Bell"}, why or ok)
ATT = {
    "two writers with the same initials": ("By Ann Archer — PP",
                                           ["Ann Archer (AA): One.", "Alan Ashton (AA): Two."]),
    "a label whose initials are not its own name's": ("By Ann Archer — PP",
                                                      ["Ann Archer (AA): One.", "Bob Bell (BX): Two."]),
    "the byline's writer is not one of the two labelled": ("By Carol Cole — PP",
                                                           ["Ann Archer (AA): One.", "Bob Bell (BB): Two."]),
    "three writers labelled by name": ("By Ann Archer — PP", ["Ann Archer (AA): One.",
                                                              "Bob Bell (BB): Two.", "Cy Dunn (CD): Three."]),
    "only ONE writer labelled by name (the other only by initials)": ("By Ann Archer — PP",
                                                                       ["Ann Archer (AA): One.", "BB: Two."]),
    "a byline naming two people the text never labels": ("By Ann Archer and Bob Bell — PP",
                                                         ["One thing.", "Another thing."]),
}
for label, (byl, paras) in ATT.items():
    ok, why = splits(byl, paras)
    check(f"refused: {label}", ok is None, why or f"ACCEPTED {ok}")

# An unknown pair named only in the labels stops at the runner, in plain words.
capture(79, "By Ann Archer — PRACTICAL PUNTING - JULY 2031",
        ["Ann Archer (AA): One idea.", "Bob Bell (BB): Another idea."], "labels-only-part-1")
ep = tr.Ep(79, SAND, rail_row=dict(row, source_url="https://example.invalid/labels-only-part-1-20310701"),
           offline=True)
s = tr.advance(ep)
check("an unknown pair found in the labels stops at the split with the plain question",
      s is not None and s.kind == "fault" and "Ann Archer" in s.message and "Bob Bell" in s.message
      and "Gordon and Steve" in s.message and not ep.p("docs/turns.json").exists(),
      s.message[:120] if s else "")

# ── I ───────────────────────────────────────────────────────────────────────────
print("\n-- I. Gordon's and Steve's OWN measurements follow them to any pair --")
import twoway_composite as tc   # noqa: E402
fund_spk = tp.speakers_block(fund, cfg)
mm_pair = next(p for p in cfg["pairs"] if p["id"] == "magic-multiples")
mm_spk = tp.speakers_block(mm_pair, cfg)
raw = tc.load_layout()
check("Brian/Barry: the translated layout IS the layout as filed (nothing moves)",
      tc.load_layout(speakers=fund_spk) == raw)
lay66 = tc.load_layout(speakers=mm_spk)
check("EP66: Gordon's grade and eye line are under DJ, Steve's under TO",
      lay66["grade"]["gamma"] == {"TO": raw["grade"]["gamma"]["BM"], "DJ": raw["grade"]["gamma"]["BB"]}
      and lay66["eyes"]["measured_1080"] == {"TO": raw["eyes"]["measured_1080"]["BM"],
                                             "DJ": raw["eyes"]["measured_1080"]["BB"]},
      f"{lay66['grade']['gamma']} / {lay66['eyes']['measured_1080']}")
check("  and the panels say who sits where in EP66's codes",
      lay66["panels"]["left"]["speaker"] == "DJ" and lay66["panels"]["right"]["speaker"] == "TO")
check("CONTROL: untranslated, Gordon reading DJ would get NO grade (1.0) — the silent trap",
      tc.grade_of(raw, "DJ") == 1.0 and tc.grade_of(lay66, "DJ") == raw["grade"]["gamma"]["BB"])
check("the reader keys: Brian/Barry map to themselves, EP66 to Gordon's and Steve's",
      tp.asset_keys(fund_spk, cfg) == {"BB": "BB", "BM": "BM"}
      and tp.asset_keys(mm_spk, cfg) == {"DJ": "BB", "TO": "BM"})

# ── J ───────────────────────────────────────────────────────────────────────────
print("\n-- J. the close belongs to the pair --")
import twoway_furniture as tf   # noqa: E402
jd = pathlib.Path(tempfile.mkdtemp(prefix="twoway_close_"))


def close_with(spk):
    (jd / "episode.json").write_text(json.dumps({"speakers": spk}), encoding="utf-8")
    try:
        return tf.close_for(jd), None
    except tf.NotComposable as e:
        return None, str(e)


got, why = close_with(fund_spk)
check("Brian/Barry: the standing close, Hugh's 20 Sep OK",
      got == ("That was Barry Meadow and Brian Blackwell, from the pages of Practical Punting — "
              "read by Steve and me.", "Hugh 20 Sep 2026 (A8)"), why or got)
check("  and the manifest's record of it reads exactly as EP55-EP59's do",
      f"the standing close, approved by {got[1]}, reused"
      == "the standing close, approved by Hugh 20 Sep 2026 (A8), reused" if got else False)
got, why = close_with(mm_spk)
check("EP66: REFUSED — no close yet, and it says it is Hugh's",
      got is None and "Hugh" in why and "Denton Jardine" in why, why)
got, why = close_with({"XX": {"name": "Nobody Known", "host": True}, "YY": {"name": "Also Nobody"}})
check("CONTROL: an unknown pair has no close", got is None and "not a pair" in why, why)
shutil.rmtree(jd, ignore_errors=True)

# (The e-book's speaker colours: engine/test_twoway_pairs_ebook.py — it lands with
# author_ebook, separately, only when nothing is building.)

shutil.rmtree(SAND, ignore_errors=True)
print("\n" + ("two-way pairs: ALL PASS" if not FAILS else f"two-way pairs: {len(FAILS)} FAIL"))
sys.exit(1 if FAILS else 0)
