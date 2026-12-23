#!/usr/bin/env python3
"""twoway_words.py — a two-way's new words, READ AND APPROVED ON THE BOARD.

    (used by engine/twoway_run.py's `words` step; no command line of its own)

🔴 JODIE'S RULINGS, 23 Dec 2026 — THE STANDARD FOR EVERY NEW TWO-WAY (EP60 onwards):
  · she reads and approves a two-way's script ON THE BOARD, the same as a single episode;
  · HER CLICK opens the words gate. An APPROVED file with no matching click must NOT;
  · the words are found by EPISODE NUMBER, never by "Part N" alone; a file with DRAFT in its
    name is never approved words; a Status line must say exactly APPROVED;
  · after her click the runner writes EPnn-new-words-APPROVED.md from exactly the text she
    approved, puts the close and both chip lines in twoway_pairs.json with her name and the
    date, and records the changes to the article's own words as sanctioned substitutions;
  · if the text changes after her approval, the approval is cleared;
  · the preview is composed by the existing code — no word retyped — and nothing is written
    as approved before she clicks.
  · EP66: she approves it herself; Hugh is not needed for its close, chips or words.

HOW IT HANGS TOGETHER
  Cowork writes  docs/two-way-words-drafts/EPnn-new-words-DRAFT.md  (sections 1-8 as every
  two-way since EP55, plus 9 = changes to the article's own words, 10 = the name chips).
  `preview()` composes the WHOLE episode from it with twoway_furniture.build() — the same call
  that later writes the render scripts — and lays it out in film order, every piece labelled
  with its reader. The runner posts that text to the rail (`script_snapshot`, with its
  `script_sha256`) and clears any approval. The board shows it; her approve click is a write
  CONDITIONAL ON THAT SHA (app.js), so she can only approve the text she was shown. Then
  `write_approval()` writes what she approved, and PROVES it by composing the episode again
  from the written files and comparing the result with her text, byte for byte.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import pathlib
import re

BOARD_FROM_EP = 60
"""Two-ways numbered from here are approved on the board (Jodie, 23 Dec 2026). EP49-EP59 were
approved in chat before the ruling and keep exactly the gate they had (their files exist)."""

DRAFTS = "docs/two-way-words-drafts"
STATUS_EXACT = "Status: APPROVED"
APPROVAL_LINE = "Board-approval:"
SEP = "─" * 60


class WordsError(Exception):
    """The draft cannot be shown as it stands — said in plain words."""


def on_board(n: int) -> bool:
    return n >= BOARD_FROM_EP


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ─────────────────────────────────────────────────────── finding the words ──

def draft_path(pp: pathlib.Path, n: int) -> pathlib.Path:
    return pp / DRAFTS / f"EP{n:02d}-new-words-DRAFT.md"


def sources(pp: pathlib.Path, n: int) -> tuple[pathlib.Path | None, list[pathlib.Path]]:
    """(this episode's DRAFT or None, every OTHER file for this episode number — ignored).

    BY EPISODE NUMBER: `EPnn-new-words-*.md` and nothing else. A series' "Part 2" file, or
    another episode's, is never even looked at. An `EPnn-new-words-APPROVED.md` in the drafts
    folder is ignored too: on the board, only her click approves."""
    folder = pp / DRAFTS
    every = sorted(folder.glob(f"EP{n:02d}-new-words-*.md")) if folder.is_dir() else []
    d = draft_path(pp, n)
    return (d if d.is_file() else None), [f for f in every if f != d]


def status_exact(md: str) -> bool:
    """Exactly one Status line, and it says exactly APPROVED — "NOT APPROVED", "APPROVED by
    nobody", "approved?" are all no."""
    lines = [ln.strip() for ln in md.replace("\r\n", "\n").splitlines()
             if ln.strip().lower().startswith("status:")]
    return len(lines) == 1 and lines[0] == STATUS_EXACT


# ────────────────────────────────────────────────── sections 9 and 10 ──

def _section(md: str, k: int) -> str:
    md = md.replace("\r\n", "\n")
    m = re.search(rf"^## {k}\. .*$", md, re.M)
    if not m:
        return ""
    nxt = re.search(r"^## \d+\. ", md[m.end():], re.M)
    return md[m.end(): m.end() + nxt.start() if nxt else len(md)]


QUOTED_PAIR = re.compile(r'["“]([^"”]+)["”]\s+(?:becomes|to)\s+["“]([^"”]+)["”]')


def parse_changes(md: str, turns: list[dict], speakers: dict) -> list[dict]:
    """Section 9 — each `"words" becomes "words"` (or `to`) as a sanctioned substitution.

    Found BY TEXT in the article's spoken turns, never by a position the draft names ("last
    turn"): the words must occur exactly once in the whole conversation, inside one sentence,
    and that whole sentence is what she sees before and after. Anything ambiguous is refused."""
    from twoway_run import SENT                       # one sentence rule (lazy: no cycle)
    body = _section(md, 9)
    found = []                                        # (turn, sentence, find, replace)
    for find, repl in QUOTED_PAIR.findall(body):
        hits = [(t, t["text"].count(find)) for t in turns
                if t["speaker"] in speakers and find in t["text"]]
        total = sum(c for _t, c in hits)
        if total != 1:
            raise WordsError(f'section 9: "{find}" is in the article {total} time(s), not '
                             "exactly once, so I cannot tell which words it means.")
        t = hits[0][0]
        sents = [s for s in SENT.split(t["text"]) if find in s]
        if len(sents) != 1 or t["text"].count(sents[0]) != 1:
            raise WordsError(f'section 9: "{find}" is not inside one sentence of turn {t["n"]}.')
        found.append((t, sents[0], find, repl))
    # 🔒 ONE SUBSTITUTION PER SENTENCE. The splitter proves a reading by masking each sanctioned
    # sentence whole (twoway_split.reading_differences), so two changes in ONE sentence must be
    # ONE substitution: EP66's last turn carries "you had the first home" AND "on the NSW TAB".
    # The words between the first change and the last are the `find`; both changes are made in
    # it; and she sees the whole sentence before and after, as with any other.
    out, k = [], 0
    found.sort(key=lambda x: x[0]["n"])               # listed in the order the film runs
    for key in dict.fromkeys((t["n"], sent) for t, sent, _f, _r in found):
        mine = [(t, f, r) for t, sent, f, r in found if (t["n"], sent) == key]
        t, sent = mine[0][0], key[1]
        spans = sorted((sent.index(f), sent.index(f) + len(f), f, r) for _t, f, r in mine)
        if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
            raise WordsError(f"section 9: two changes overlap in one sentence of turn {t['n']}.")
        lo, hi = spans[0][0], spans[-1][1]
        find, repl = sent[lo:hi], sent[lo:hi]
        for _a, _b, f, r in reversed(spans):
            i = find.rindex(f)
            repl = repl[:i] + r + repl[i + len(f):]
        if t["text"].count(find) != 1:
            raise WordsError(f"section 9: the changed words are not exactly once in turn {t['n']}.")
        k += 1
        out.append({"id": f"W{k}", "turn": t["n"], "speaker": t["speaker"], "find": find,
                    "replace": repl, "before": sent,
                    "after": sent[:lo] + repl + sent[hi:], "scope": "all",
                    "changes": [{"from": f, "to": r} for _a, _b, f, r in spans]})
    return out


CHIP_LINE = re.compile(r'^\s*-\s*(.+?)\s*:\s*["“](.+?)["”]\s*$', re.M)


def parse_chips(md: str, speakers: dict) -> dict[str, str]:
    """Section 10 — `- Writer Name: "line"` for each writer. {code: line}. Both, or refused."""
    by_name = {s["name"].strip().casefold(): c for c, s in speakers.items()}
    out = {}
    for name, line in CHIP_LINE.findall(_section(md, 10)):
        code = by_name.get(name.strip().casefold())
        if code is None:
            raise WordsError(f"section 10 names {name!r}, who is not one of this episode's "
                             f"writers ({', '.join(s['name'] for s in speakers.values())}).")
        out[code] = line.strip()
    missing = [s["name"] for c, s in speakers.items() if not out.get(c)]
    if missing:
        raise WordsError(f"section 10 has no chip line for {', '.join(missing)}.")
    return out


# ─────────────────────────────────────────────────────── the film order ──

def film_order(b: dict, reading: list[dict], speakers: dict, chips: dict[str, str],
               changes: list[dict]) -> str:
    """Everything she approves, as ONE text: the script in film order — every piece labelled
    with its reader — then the name chips, then each change to the article's own words.

    `b` is twoway_furniture.build()'s result: Gordon's segments come from its manifest and
    Steve's from its guest script, so each piece shown is the text that reader is given."""
    import twoway_split as ts
    host, guest = b["host"], b["guest"]
    R = {c: s["reader"].upper() for c, s in speakers.items()}
    spoken = [t for t in reading if t["speaker"] != "NARR"]
    gturns = [t for t in spoken if t["speaker"] == guest]
    gsegs = b["guest_script"].rstrip("\n").split(f"\n\n{ts.BREAK}\n\n")
    if len(gsegs) != len(gturns):
        raise WordsError(f"{speakers[guest]['reader']}'s script has {len(gsegs)} pieces for "
                         f"{len(gturns)} turns.")
    gtext = {t["n"]: s for t, s in zip(gturns, gsegs)}
    start, end, before, after, htext = [], [], {}, {}, {}
    pending, last = [], None
    for s in b["manifest"]:
        if s["kind"] == "turn":
            before[s["turn"]], pending, last = pending, [], s["turn"]
            htext[s["turn"]] = s["text"]
        elif s["where"] == "before-dialogue":
            start.append(s)
        elif s["where"] == "after-dialogue":
            end.append(s)
        elif s["where"] == "after-host-turn-1":
            after.setdefault(last, []).append(s)
        else:
            pending.append(s)
    blocks = []

    def furn(s):
        blocks.append(f"{R[host]} — {s['name']}, as himself\n{s['text']}")

    for s in start:
        furn(s)
    first_guest = gturns[0]["n"] if gturns else None
    for t in spoken:
        who = speakers[t["speaker"]]["name"]
        if t["speaker"] == host:
            for s in before.get(t["n"], []):
                furn(s)
            blocks.append(f"{R[host]} — reading {who}\n{htext[t['n']]}")
            for s in after.get(t["n"], []):
                furn(s)
        else:
            note = " (opens with his handover)" if t["n"] == first_guest and b["words"].get(
                "handover") else ""
            blocks.append(f"{R[guest]} — reading {who}{note}\n{gtext[t['n']]}")
    for s in end:
        furn(s)
    head = (f"THE SCRIPT, IN FILM ORDER — {len(blocks)} pieces. Each piece is exactly what "
            "that reader says.")
    chip_lines = [f"{speakers[c]['reader']}, reading {speakers[c]['name']}: {chips[c]}"
                  for c in speakers]
    ch = []
    for i, s in enumerate(changes, 1):
        who = speakers.get(s["speaker"], {})
        where = ("the e-book only" if s.get("scope") == "ebook" else
                 "the reading only" if s.get("scope") == "reading" else
                 "the reading and the e-book")
        several = s.get("changes") or []
        both = ("" if len(several) < 2 else f"\n   ({len(several)} changes in this sentence: "
                + "; ".join(f"\"{c['from']}\" becomes \"{c['to']}\"" for c in several) + ")")
        ch.append(f"{i}. Turn {s['turn']}, {who.get('name', s['speaker'])} (read by "
                  f"{who.get('reader', '?')}) — in {where}\n"
                  f"   Before: {s['before']}\n   After:  {s['after']}{both}")
    return "\n\n".join([head, *blocks, SEP,
                        "THE NAME CHIPS — the line under each name", "\n".join(chip_lines),
                        SEP, f"CHANGES TO THE ARTICLE'S OWN WORDS — {len(changes)}",
                        *(ch or ["None."])]) + "\n"


# ──────────────────────────────────────────────────────────── the preview ──

def _episode(n: int, pp: pathlib.Path):
    import ep_paths
    d = ep_paths.episode_dir(n, pp)
    docs = d / "docs"
    turns = json.loads((docs / "turns.json").read_text(encoding="utf-8"))["turns"]
    spk = json.loads((docs / "episode.json").read_text(encoding="utf-8"))["speakers"]
    return docs, turns, spk


def preview(n: int, pp: pathlib.Path, md: str, name: str) -> dict:
    """Compose the whole episode from a DRAFT, by the existing code; write nothing.

    Returns {text, sha256, subs (proposed), chips, close, midroll_id}."""
    import twoway_furniture as tf
    import twoway_split as ts
    docs, turns, spk = _episode(n, pp)
    words = tf.parse_words(md, name)
    words.update({"approval": f"PREVIEW of {name} for Jodie's board — NOT approved",
                  "source": name,
                  "close_approved": "(shown for Jodie's approval; not yet approved)"})
    subs = parse_changes(md, turns, spk)
    chips = parse_chips(md, spk)
    with contextlib.redirect_stdout(io.StringIO()):
        b = tf.build(n, pp, write=False, words=words, extra_subs=subs)
    every = ts.load_substitutions(docs) + subs
    reading = ts.reading_turns(turns, every)
    text = film_order(b, reading, spk, chips, every)
    return {"text": text, "sha256": sha256(text), "subs": subs, "chips": chips,
            "close": words["close"], "midroll_id": b["line_id"]}


def composed_now(n: int, pp: pathlib.Path) -> str:
    """The same text, composed ONLY from what is now written down — the approved words file,
    the settings and the sanctioned substitutions — exactly as the compose step will. The proof
    that what will be rendered is what she approved."""
    import twoway_furniture as tf
    import twoway_pairs as tp
    import twoway_split as ts
    docs, turns, spk = _episode(n, pp)
    with contextlib.redirect_stdout(io.StringIO()):
        b = tf.build(n, pp, write=False)
    pair = tp.find({c: s["name"] for c, s in spk.items()})
    chips = {c: pair["writers"][c]["role"] for c in spk}
    every = ts.load_substitutions(docs)
    return film_order(b, ts.reading_turns(turns, every), spk, chips, every)


# ───────────────────────────────────────────────────────── her approval ──

def approved_row(row: dict | None) -> bool:
    """Her click, as the board writes it: read, approved, and when."""
    row = row or {}
    return bool(row.get("script_read") and row.get("title_approved")
                and row.get("words_approved_at"))


def approval_in_file(md: str) -> str | None:
    m = re.search(rf"^{APPROVAL_LINE} .*?\bsha256 ([0-9a-f]{{64}})\b", md, re.M)
    return m.group(1) if m else None


def board_approved(words_file: pathlib.Path, row: dict | None) -> bool:
    """THE WORDS GATE, from EP60: open only when ALL of these hold —
      · the episode's EPnn-new-words-APPROVED.md exists, has no DRAFT in its name, and its
        Status line says exactly APPROVED;
      · it records the sha256 of the text she approved;
      · the rail shows her click (read + approved + when) on exactly that text.
    So a file somebody drops in, however well formed, opens nothing without her click; and an
    approval she withdraws on the board, or a changed text, closes the gate again."""
    if not words_file.is_file() or "DRAFT" in words_file.name.upper():
        return False
    md = words_file.read_text(encoding="utf-8")
    sha = approval_in_file(md)
    row = row or {}
    return bool(status_exact(md) and sha and approved_row(row)
                and row.get("script_sha256") == sha
                and sha256(row.get("script_snapshot") or "") == sha)


def _local_date(iso: str) -> str:
    import datetime as dt
    try:
        t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()
    except ValueError:
        t = dt.datetime.now().astimezone()
    return f"{t.day} {t.strftime('%b %Y')}"


def approved_text(md: str, row: dict, midroll_id: str) -> str:
    """The draft as she approved it, written as the approved file: its Status line says exactly
    APPROVED, one line records her click and the sha of what she read, and the midroll section
    names the line she was shown (so a later draw cannot change it). Nothing else is touched."""
    md = md.replace("\r\n", "\n")
    lines = md.split("\n")
    i = next(k for k, ln in enumerate(lines) if ln.strip().lower().startswith("status:"))
    lines[i:i + 1] = [STATUS_EXACT,
                      f"{APPROVAL_LINE} Jodie on the board at {row['words_approved_at']}; "
                      f"script sha256 {row['script_sha256']}; title {row.get('title')!r}. "
                      "Written by engine/twoway_run.py from the draft — exactly the text she "
                      "approved."]
    out = "\n".join(lines)
    out, k = re.subn(r"^## 4\. MIDROLL\b.*$",
                     f"## 4. MIDROLL — {midroll_id} (the pool's draw, as shown to Jodie on the "
                     "board)", out, count=1, flags=re.M)
    if k != 1:
        raise WordsError("the draft has no '## 4. MIDROLL' section to pin the line to.")
    return out


def merge_substitutions(docs: pathlib.Path, subs: list[dict], ruling: str, tag: str) -> None:
    """Add the approved changes to the episode's sanctioned-substitutions.json (temp, rename,
    re-read). An id already there with different content is refused, never overwritten."""
    import twoway_split as ts
    f = docs / ts.SUBSTITUTIONS
    d = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {
        "episode": tag,
        "what_this_is": "SANCTIONED, PER-EPISODE substitutions. turns.json and the capture are "
                        "not edited.",
        "substitutions": []}
    have = {s["id"]: s for s in d["substitutions"]}
    for s in subs:
        s = dict(s, ruling=ruling)
        if s["id"] in have:
            if {k: v for k, v in have[s["id"]].items() if k != "ruling"} != \
                    {k: v for k, v in s.items() if k != "ruling"}:
                raise WordsError(f"{f.name} already has a different {s['id']}; nothing written.")
            continue
        d["substitutions"].append(s)
    body = json.dumps(d, indent=1, ensure_ascii=False) + "\n"
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(body, encoding="utf-8", newline="\n")
    os.replace(tmp, f)
    if f.read_text(encoding="utf-8") != body:
        raise WordsError(f"{f.name} did not read back as written.")
    ts.load_substitutions(docs)                      # and it still loads, by its own reader


def write_approval(n: int, pp: pathlib.Path, md: str, pv: dict, row: dict,
                   words_file: pathlib.Path) -> str:
    """After HER CLICK only. Writes the close and chips (twoway_pairs.json), the changes
    (sanctioned-substitutions.json), then the approved words file LAST — and proves the episode
    composed from them is her text, byte for byte. If it is not, the words file is set aside
    (so the gate stays shut) and the run stops. Returns the approver line."""
    import twoway_pairs as tp
    if not approved_row(row) or row.get("script_sha256") != pv["sha256"] \
            or sha256(row.get("script_snapshot") or "") != pv["sha256"]:
        raise WordsError("there is no click on this exact text; nothing written.")
    docs, _turns, spk = _episode(n, pp)
    approver = f"Jodie on the board, {_local_date(row['words_approved_at'])}"
    pair = tp.find({c: s["name"] for c, s in spk.items()})
    if pair is None:
        raise WordsError("the episode's two writers are not a pair in twoway_pairs.json.")
    tp.record_decisions(pair["id"], pv["close"], pv["chips"], approver)
    merge_substitutions(docs, pv["subs"], f"{approver}: approved with EP{n}'s words", f"PP-EP{n:02d}")
    body = approved_text(md, row, pv["midroll_id"])
    tmp = words_file.with_suffix(".md.tmp")
    tmp.write_text(body, encoding="utf-8", newline="\n")
    os.replace(tmp, words_file)
    if words_file.read_text(encoding="utf-8") != body:
        raise WordsError(f"{words_file.name} did not read back as written.")
    again = composed_now(n, pp)
    if again != row["script_snapshot"]:
        refused = words_file.with_name(words_file.name + ".REFUSED")
        os.replace(words_file, refused)
        raise WordsError("the episode composed from the written files is NOT the text she "
                         f"approved, so the words file was set aside as {refused.name} and the "
                         "gate stays shut.")
    return approver
