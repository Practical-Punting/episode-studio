# PLAN — two-way episodes for ANY pair of writers

*Drafted 23 Dec 2026 by Claude Code for Jodie, after EP66 stopped at its first step. NOT BUILT.
Nothing in this file has been changed in code yet.*

**Jodie's brief (23 Dec 2026):** write the plan first and bring it before building anything ·
Gordon reads Denton Jardine, Steve reads The Optimist · make it general, so any future pair of
writers is a settings change, not another rebuild · keep EP49–EP59 (Barry/Brian) working
exactly as they are.

---

## 1. In plain words

Today the two-way machinery knows exactly one pair of writers: Brian Blackwell (read by Gordon)
and Barry Meadow (read by Steve). Their initials, BB and BM, are used as the names of files, the
names of the two HeyGen renders, the keys for Gordon's and Steve's measured screen positions,
the reaction clips, the name chips, the e-book's colours and the closing line. EP66's writers
are Denton Jardine and The Optimist, so the first step could not even split the article.

The fix is to separate two things that are currently welded together:

- **the WRITERS** — who wrote the words (changes with every series), and
- **the READERS** — Gordon and Steve, their HeyGen templates, where they sit on screen, their
  reaction clips (these do NOT change; your two templates are the same for every series).

After the change, a new pair of writers is **one new entry in one settings file**: their names,
the initials the article labels them with, who reads whom, the line on each name chip, and
the closing line. No code changes.

EP49–EP59 keep their BB/BM entry, so every file name, render title and line of text they produce
stays byte-for-byte what it is today, and that is checked, not assumed (§5).

## 2. What you would see

- `/two-way EP66` splits the article into Gordon's turns (Denton Jardine) and Steve's turns
  (The Optimist), and carries on to the words gate exactly as a Fundamentals episode does.
- The render sheet asks for the same two templates you checked ("Gordon two-way small" and
  "Barry test 2 small"), with titles `PP-EP66-DJ-full` (Gordon) and `PP-EP66-TO-full` (Steve).
- The name chips read, e.g., "GORDON / reading Denton Jardine / …" and "STEVE / reading The
  Optimist / …".
- A writer pair the settings file does not know yet stops with ONE plain question naming both
  writers, instead of a crash. (EP66 crashed with a traceback today; that is fixed as part of
  this.)

## 3. Things only people can decide (asked one at a time, AFTER you approve this plan)

These are values in the settings entry. I will not invent them.

1. **The closing line** — Hugh's. Today's close is Hugh's one-time OK of 20 Sep 2026 and the
   code refuses any other ("a different close is a NEW KIND OF LINE and goes to Hugh"). The
   obvious draft is *"That was Denton Jardine and The Optimist, from the pages of Practical
   Punting — read by Steve and me."* but it is his to approve.
2. **The role line on each name chip** — e.g. Brian's says "editor, Practical Punting", Barry's
   "US handicapper". What should Denton Jardine's and The Optimist's say? (The Optimist is a pen
   name.) Hugh's or yours.
3. **EP66's approved new words** (open, handover, CTA, midroll, close, outro, RG line,
   sign-off) are Cowork's, as for every two-way. There is no EP66 words file yet. Hugh's notes
   (the hook, "the tote" not "NSW TAB", keep the Melbourne Cup example) go in there; "the tote"
   changes the article's own words, so it goes through the words gate like the Fundamentals
   reading fixes did.

The readers' side needs no decision: same templates, same measured positions, same reaction
clips (they are Gordon's and Steve's, whoever they read).

## 4. The build, in small stages (each one reported to you as it lands)

Built in a separate copy of the repo and landed only when nothing is building. ⚠️ Checked, and
it is NOT all invisible to the engine: the `twoway_*` files are not imported by the engine
process (only `author_ebook.py` imports one, `twoway_split`, inside a two-way-only function),
but **`author_ebook.py` itself IS loaded by the engine** (`providers.py` ~line 1455), so the
stage-3 e-book change WOULD make a running engine drain and restart. That stage lands only
when no episode is mid-build.

**Stage 1 — the settings file, and the runner reads it.**
- New `engine/twoway_pairs.json`: one entry per writer pair. Each writer: name, label initials,
  reader (Gordon/Steve), chip role line. Each pair: the closing line and who approved it.
  The readers' own facts (template name, side, host, measured geometry, reaction clips) are
  keyed by READER, once.
- Fundamentals entry = today's values exactly (BB/BM, Brian/Barry, roles, close).
- `twoway_run.py`: the ~20 places that say `("BB", "BM")` or `code == "BB"` ask the episode's
  pair instead (Gordon's code first). The rail columns follow the READER: `heygen_video_id`
  stays Gordon's, `heygen_video_id_2` Steve's, as the schema already says.
- The rail's `twoway.readers` is written from the episode's pair (EP66 today wrongly shows
  BB/BM, because it is copied from the hard-coded table).

**Stage 2 — the split finds the writers in the article.**
- `twoway_split.py`: if the byline names two writers, as now. If it names one, read the
  labels the article itself uses — `The Optimist (TO):` / `Denton Jardine (DJ):` — and accept
  them only if there are exactly two, each label's initials match its own name, and they are
  a pair in the settings file. Otherwise a plain stop with one question. Never a guess.
- The runner catches the splitter's stop and says it in plain words (no traceback).

**Stage 3 — everything downstream follows the pair.**
- Closing line from the settings entry (`twoway_furniture.py`); still refuses one with no
  approval recorded.
- Cue sheet "Gordon/Steve" from the readers (`twoway_cue_sheet.py`); interleave, reactions,
  chips and host plate take Gordon's/Steve's code from the pair (`twoway_interleave.py`,
  `twoway_reactions.py`, `twoway_chips.py`).
- `layout.json` geometry and the reactions catalogue looked up by READER (values unchanged).
- E-book: the conversation colours keyed by Gordon/Steve, not BB/BM (`ebook-template.html`,
  `author_ebook.py`); labels still printed exactly as the article prints them.
- Board: the default readers line in `app.js` comes from the row, not a BB/BM literal.

**Stage 4 — EP66 runs to its words gate** (and stops there, for Cowork's words).

## 5. How EP49–EP59 are proved untouched (not assumed)

1. **Every existing two-way test passes with no change to what it asserts** (they are all
   BB/BM fixtures, so they are the Fundamentals regression suite as written).
2. **A byte-for-byte sweep of the real episodes, read-only.** For every two-way folder from
   EP49 to EP59 on the Drive: re-derive with the new code, into a scratch folder, the files the
   code generates from text — the split (`spoken-words-BB/BM.txt`), the composed render
   scripts and manifest, the render sheet, the cue sheet, episode.json's speakers block, the
   chip text — and compare each to what is on disk. Every one must be identical. Nothing on
   the Drive is written. Each file compared is named in the report, with its result.
3. `where()` (how far each episode has got) must give the same answer for each as today.
4. Control first, as always: the sweep is shown to FAIL on a deliberately altered copy before
   its passes are believed.

## 6. How "any future pair" is proved (not just EP66)

- **EP66's real article** as a fixture: split → Gordon gets exactly the DJ turns, Steve the TO
  turns, in article order, with nothing folded into narration.
- **A made-up pair that exists only in a test** (names and initials never seen anywhere),
  added as a settings entry inside the test: it runs through stage 1 with no code change.
  That is the whole claim of "a settings change, not a rebuild", tested.
- **Attacks on the splitter:** two writers with the same initials · labels whose initials do
  not match the name · a byline naming two people the text never labels · an unknown pair.
  Each must stop with a plain question, never guess.

## 7. Risks

- **Missing a hard-coded spot.** The inventory came from searching the whole repo for BB, BM,
  both names and both role lines (514 hits in 59 files, most in tests). The byte sweep (§5)
  and the made-up-pair run (§6) are what catch a spot the search missed, so no list has to be
  trusted.
- **File and render names change for new pairs only** (`spoken-words-DJ.txt`,
  `PP-EP66-DJ-full`). Fundamentals names do not move.
- Not in scope: the board starting two-ways (Step B of the 23 Nov plan, never built and never
  put to you), and the FBX fetch script.

## 8. Size

About a day of work, estimated from reading the code (not measured): stage 1 half a day,
stages 2–3 a few hours, the proofs (§5, §6) the rest. Nothing is spent: no Higgsfield, no
HeyGen, no commissions until EP66 itself runs.
