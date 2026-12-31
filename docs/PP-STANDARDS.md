# PRACTICAL PUNTING — CANONICAL STANDARDS (the single source of truth)
**This file is THE one place the episode rules live.** Both Cowork Claude and Claude Code read from — and write to — this file, so the rules can never drift between them.

- **Location:** `docs/PP-STANDARDS.md` in the **episode-studio repo** (`github.com/Practical-Punting/episode-studio`), locally `C:\Users\jlral\repos\episode-studio\docs\`. **This line used to point at `G:\My Drive\PP Videos\docs\PP-STANDARDS.md`, which has been a 521-byte "MOVED — nothing here is authoritative" signpost since 27 Jul 2026** — the canonical file was pointing at its own tombstone. Fixed 28 Jul 2026. (§IF YOU MOVE A FILE, EVERY SIGNPOST AIMED AT IT MOVES WITH IT — including the one inside the file.)
- **Rule of the road:** any standard Jodie approves is written **once, here.** Change only on Jodie's say-so.
- **Division:** the *rules and facts* live here. Claude Code's *build recipes* (ffmpeg graphs, `assemble_episode.py`, `build_ebook.py`, etc.) stay in its `pp-episode-production` skill — **which lives in this repo at `.claude/skills/pp-episode-production/` from 28 Jul 2026** (CODE IN GITHUB, MEDIA ON DRIVE) — but they must obey these rules.
- **Last updated:** 28 Dec 2026 — the new order for single-presenter episodes from EP72 (§THE LOCKED ORDER). *Before that:* 15 Aug 2026 — **JODIE'S RULING: a CHART the article prints is KEPT in the e-book, never dropped** (§E-book, new bullet after the class vocabulary). It reaches the book as a card FIGURE where a card renders it, or as `<table class="chart">` checked cell for cell where none does; doing both halts, and `ebook.omit_paragraphs` may never contain a chart. **The spoken script still refers to a chart rather than reading it out — the video and the book differ here on purpose.** Previously 28 Jul 2026 (later) — **HUGH'S RULING, co-owner, FINAL: the repo stays PUBLIC.** §WHERE RULES LIVE and §WHAT MAY BE STORED AND SHARED WHERE rewritten to match: TIER 2 is now **empty** (the `pp-episode-script` skill and `broll-registry.md` are marketing material, not trade secrets — the episodes come from articles PP already publishes openly), TIER 3 absorbs them plus all code, and **TIER 1 is unchanged, absolute and explicitly strengthened**. Earlier on 28 Jul 2026 — four Jodie rulings, all in §Mid-video / §END SEQUENCE / §Standing OUTRO / §Motion-graphic cards: (1) the **spoken midroll comes from a fixed pool of ten**, used in order, never rewritten — this SUPERSEDES "reword it every episode"; (2) the **verbatim window is the previous NINE episodes**, not all of them; (3) the **on-screen chip is fixed standing furniture**, identical every episode; (4) **name the video at every ask** (midroll + outro e-book line; narration exempt). Also fixed: the Location line above, which pointed at this file's own retired signpost. Previously 26 Jul 2026 — three Jodie rulings: the b-roll no-repeat clarification (composition, not subject, §B-roll), the series part treatment (§E-book), and never-fabricate-racing-data (§Motion-graphic cards + Hard never list). Previously 23 Jul 2026 by Cowork Claude: the standing outro and the mid-video like/subscribe rule.
- ✅ **Sign-off — RULED 27 Jul 2026.** The three documents were never in conflict: they held two
  valid instances of one shape. The sign-off is now recorded as a **pattern** in §Standing OUTRO
  and re-voiced each episode. The responsible-gambling line is separate and stays locked.

---

## ⚖️ WHAT DESERVES A GATE (Jodie, 27 Jul 2026) — read this BEFORE adding a QC check
**A gate is only worth having if the thing behind it is worth stopping an episode for.**
A check that halts a build over something Jodie does not care about is **worse than no check**,
because **Hugh cannot clear it and cannot know it did not matter.** He operates from a browser;
a red flag he can neither judge nor dismiss is a dead end, not a safety net.

So before adding any HARD FAIL, ask: *would Jodie genuinely want the episode stopped for this?*
- **Yes** → hard fail (invented data, a card over the host's face, a stale packaging value, an
  unverifiable figure, b-roll and a card sharing the screen).
- **No, but it's usually better** → **PREFERENCE**, written as guidance, never wired to a gate.
- **Worked example:** a proposed ≥1s clearance between b-roll and a card was *my* recommendation,
  not a ruling. Jodie looked at the actual video and ruled: *"It is ok if one comes straight
  after the other."* It stays as a preference in the production skill and must never become a
  hard fail. See also §Motion-graphic cards — b-roll and cards **overlapping** is still a hard
  fail; *adjacency* is not.

This sits alongside the QC-per-fix rule below, which says every recurring-risk fix gets a check.
Both are true: **check what matters, and only what matters.**

## ✅ THE QC-PER-FIX RULE (standing, 25 Jul 2026)
**Every recurring-risk fix must land in the standard AND the engine AND an automatic QC
check — never just a note. (Gawande: a checked rule enforces itself.)**
A lesson written down but not enforced will recur; a lesson wired into `qc_episode.py` (or an
engine gate/flag) cannot. When something goes wrong twice-capable: (1) write the rule here,
(2) make the engine/assembler obey it by default, (3) add the check that HARD-FAILS or flags a
breach. Precedents: the end-sequence checks, the thumbnail template-conformance guard, the
Words Gate, the b-roll registry check, the 180 kbps audio gate.

## 🚧 AN EPISODE CANNOT GO BACKWARDS — pre-EP12 improvement (found 27 Jul 2026)
**Once an episode parks at `awaiting_approval` the engine RELEASES its claim, and after that no
`acquire()` path can ever pick it up again.** Any correction found at or after the approvals
gate strands the episode until a human hand-writes the rail.

All three claim routes miss a released episode:
- `resume_own` — `claimed_by=eq.{worker}&status=in.(building,rendering,assembling,revising)`.
  **`claimed_by` is NULL after release**, so no match.
- `claim_next` — `status=eq.queued`. A corrected episode is `assembling`, not `queued`.
- `reclaim_stale` — `status=in.(WORKING)&claimed_by=not.is.null&…`. **Explicitly excludes null
  claims**, which is exactly the state a released episode is in.

So moving a corrected episode back to `assembling` WITHOUT also re-attaching `claimed_by` leaves
it permanently stranded — running, healthy-looking, and picked up by nothing.

**Worse, the board cannot dig it out either.** The per-approval **"undo"** buttons live in
`gateApprove()`, which only renders at status `awaiting_approval`. At `ready` the board renders
`gatePublish()` — a URL box and "Mark as published", **no approval list and no undo**. The only
board action that moves `ready → awaiting_approval` is the undo handler itself, which cannot be
reached from `ready`. Chicken and egg.

**Why this matters beyond us:** Hugh operates from a browser. He could never hand-write a rail
row, so today any post-approval correction is a dead end for him.

**THE FIX (pre-EP12):** a proper **"send it back a stage"** control on the board that, in one
click, moves the status back, re-attaches the claim to the engine's worker id, and clears the
approvals for the assets being rebuilt. Until it exists, post-approval corrections need two
scripted rail writes and are engine-operator work, not operator work.

## ⚙️ ENGINE OPERATIONS — A DROPPED CHECKPOINT CANNOT REACH A RUNNING ENGINE (27 Jul 2026)
**If you drop a step from `build_state` to force a rebuild, the engine MUST BE RESTARTED before
it takes effect. Clearing the red flag alone will NOT rebuild anything.**
- **Why:** when a step fails, `engine.py`'s `flag_and_wait()` parks *inside that step*. When the
  flag clears it does one thing — retries **that step only**. It never re-enters `run_phase`, so
  it never re-examines earlier steps, and it is still holding its own in-memory copy of
  `build_state` from before your edit. Your change to the rail is simply never read.
- **The trap:** `--watch` mode says nothing about this. Non-watch mode prints *"restart the
  engine after clearing the flag"* — so the one path that tells you is the path you are not on.
- **How it bit us (EP11, 27 Jul 2026):** `assemble_passB` was dropped so the video would rebuild
  with corrected card timings. The flag was cleared, the engine retried QC **against the same
  stale video**, and failed again. Proof it never rebuilt: `FINAL.mp4` byte-identical and
  unchanged in mtime, `passB_graph.txt` not regenerated, and a frame pulled at 47s still showed
  the card in its OLD window.
- **The order that works — three steps, never bundled:**
  1. **Stop** the engine (Ctrl+C in the engine window).
  2. **Clear** the flag on the board.
  3. **Start** the engine again (`python engine\engine.py run --watch`).
  The flag is cleared **between** the stop and the start — after stopping, before restarting.
- **Verify before trusting it:** a rebuild must change `FINAL.mp4`'s size or mtime. If neither
  moved, the assembly did not run, whatever the log says.

## 🛡 PACKAGING, NUMBERS & RENDER-READY (locked 25 Jul 2026 — enforced per the QC-per-fix rule)
1. **Packaging consistency.** The packaging slots are DELIBERATELY different (hook · byline ·
   e-book cover title · YouTube title — e.g. EP08's e-book is "Yes You Can Win" while its
   hook is "Bet Less, Win More"), so the check is NOT "all identical": each asset must carry
   the **currently-locked value for its slot**, declared in `episode.json` →
   `packaging {hook, byline, youtube_title, ebook_title}`. Title card + thumbnail must agree
   on the hook and the byline; the YouTube txt carries the locked YouTube title; the cover
   carries the locked e-book title. `qc_episode.py --episode` **HARD-FAILS any asset showing
   a STALE value** (the EP08 rework bug) with a plain-English flag naming the mismatch.
   🔒 **A series' YouTube title, from EP73 (A40):** `Profit Hunt Part 3: Last-Start Clues | Horse Racing
   Statistics`. Name and part, colon, subtitle, then Hugh's search words from the start card. Missing
   words are asked for, never made up.
   🔒 **The board names the episode, word for word, from EP73 (A44).** Whoever writes `episode.json` is given
   the board's title, byline, hook and YouTube title. The build stops if they differ. A one-word name is not
   split: white, with the part in orange under it.
1a. **🔒 THE EPISODE TAKES THE SOURCE PAGE'S OWN HEADLINE. A SERIES IS EXPRESSED ONLY
   BY THE PART LINE.** *(Jodie, 5 August 2026, evening — with Hugh.)*
   > ### "As a general rule we do need to stick with the article headlines.
   > ### Go with the article headlines more than anything else."

   | slot | comes from |
   |---|---|
   | **TITLE / HOOK** | the source page's own **headline, verbatim** — punctuation and all. **The bang stays where the page puts it.** |
   | **PART LINE** | **the ONLY place a series is expressed.** `PART 2`, beneath the name, as EP15's card does. |
   | **BYLINE** | the source page's own **standfirst**. |

   ### ⚰️ THIS REPLACES A RULE THAT LASTED ONE DAY, AND THE COST IS THE POINT
   **A "series name carries the title" provision was added here on the MORNING of
   5 August 2026 and reversed the SAME NIGHT.** It produced exactly one wrong episode —
   **EP16 was written, rendered, assembled and QC-passed under "Squeeze Those Odds! —
   Part 2"**, a name taken from EP15's framing rather than from its own page, which reads
   *EACH-WAY BETTING FOREVER! (Part 2)*.
   **It was caught only because Jodie showed Hugh a thumbnail at nine o'clock at night.**

   > ### 🔴 JODIE'S OWN ACCOUNT OF THE MISTAKE, WHICH IS THE USEFUL PART:
   > ### "I was trying to make the part 1 and part 2 fit together — but that is not a thing."

   ⚠️ **AND IT REACHES BACKWARDS: "Hidden Aces — Part 1 / Part 2" (EP11/EP12) was the same
   habit.** The instinct to make the pair *look* like a pair is the fault, and it predates
   the rule that briefly blessed it. **Published episodes stay exactly as they are** — *a
   guard prevents recurrence; it does not oblige us to go back.*

   🚫 **NO "UNLESS" CLAUSE. NO NARROWING. The series-name provision is DELETED, not
   qualified** — an exception is how it comes back.

   ### THE INTERACTION, still true and still worth knowing
   **The YouTube title is derived from the EPISODE NAME (`episode.json -> title`), not from
   the byline** — `youtube_title.py` → `derive(title_of(epj))`, `title_case()` deleted
   2 Aug. `check_one_name` compares `title`, the title card, the e-book title and the
   YouTube title; **it does not look at the byline.**
   ⚠️ **AND `check_one_name` IS NOT ENOUGH TO ENFORCE THE RULE ABOVE. It passed EP16
   perfectly: all three artefacts agreed — on the wrong name. A consistency check proves
   SAMENESS, never CORRECTNESS. Only the source page can do that.** See the EP17 item.

   ### ⚖️ NAMING RULING, 5 OCTOBER 2026 (Jodie) — A DECLARED SERIES CARRIES TWO NAMES
   **A SERIES episode properly carries two names: the series with its part ("The
   Fundamentals of Handicapping - Part 2") and the episode's own headline ("Is the Trainer
   So Important?").** A surface may carry either one, or the two combined ("The
   Fundamentals of Handicapping, Part 2: Is the Trainer So Important?"). The question mark
   and the page's own punctuation stay.
   - **It applies only where the series is DECLARED**, in `packaging._series` (name, parts,
     this_part, episode_name). EP49 and EP55 are the first, the two-way *Fundamentals*.
     Every other episode is held to ONE name exactly as above. This is not the deleted
     "series name carries the title" provision: the headline is still the episode's name.
   - **Enforced:** `youtube_title.check_one_name` passes a series episode when every name is
     the series+part, the episode name, or the two combined. It still FAILS any other
     mismatch, including the wrong part or a near-miss of the name.
     `engine/test_one_name_series.py`; this closes the check that EP49 had failed on
     purpose since 27 Sep.

2a. **🔒 EVERY FIGURE MUST BE TRACED TO A SOURCE SENTENCE — AUTOMATICALLY, AND IT HALTS THE
   BUILD (Jodie, 27 Jul 2026; pre-EP12 improvement).**
   The fidelity rule already says *"if you cannot point to the source sentence, it does not
   ship"* — but it lived only in the script skill's prose, where no machine could act on it.
   **From EP12 the numbers check must EMIT THE TRACE, not just the list:** every figure on every
   card, thumbnail and e-book figure, printed **beside the exact sentence in the source article
   it came from**, grouped by card so a human compares two things side by side instead of
   hunting.
   - **Any figure that cannot be pointed at a source sentence is a HARD FAIL and HALTS the
     build**, exactly like an overlap. It is not a warning and not a human judgement call —
     an untraceable figure is invented data until proven otherwise.
   - **Why this is not theoretical (EP11, 27 Jul 2026):** card C7 displayed "2nd Juggler" and
     "3rd Brave Warrior". Alan's article names the four beaten horses and **never states where
     any of them finished** — the placings were inferred from the listing order and asserted on
     screen as fact. It passed every automated check, shipped into the built video AND into
     e-book figure 7, and was only caught because a human traced 41 figures back to the article
     by hand. A machine doing it every build would have stopped it before assembly.
   - **The trace must cover the e-book figures too**, not just the video cards — the same
     fabrication reached both.
2. **Numbers check.** Figures are editorial — a HUMAN ticks them. QC collects every number /
   worked example on the cards (and any stray digits in the spoken track) into
   `numbers-check.md` and WARNs for confirmation (the midroll-listen pattern). No unverified
   or garbled figure (the EP07 1992-scan lesson) reaches a card or narration unreviewed.
3. **Render-ready scan.** BEFORE any render, `render_ready.py` checks the spoken track:
   numbers as WORDS (bare numerals = fail), no odd characters, midroll wording fresh,
   sensible length. The engine runs it at audit (flags instead of building); run it manually
   any time a script is about to be pasted into HeyGen. A render is never wasted on a script
   that will glitch.

## 🔒 CARD ENTRY — THE PHRASE ANCHOR (Jodie, 5 August 2026). NOT TO BE RE-ASKED.
> ### A CARD ENTERS ABOUT 3 SECONDS AFTER GORDON ACTUALLY SPEAKS THE CUE.
> ### IT MUST NEVER APPEAR BEFORE HE HAS SAID THE WORDS.

**This is the house standard for every episode from EP16. EP11's cue-block behaviour is
SUPERSEDED and is not to be restored.**

**Her reasoning, kept because the reasoning is the rule:** *a card that appears before the
phrase pre-empts the presenter, and the few seconds of extra delay cost nothing.*

**The two anchors, and why the choice was real:**
| | |
|---|---|
| **PHRASE anchor** *(the rule)* | 3.0s after the cue phrase is **actually spoken** |
| **CUE-BLOCK anchor** *(retired)* | 3.0s after the SRT block **containing** it begins |
They are not the same. A phrase can sit deep inside a block that starts up to 3.5s
earlier, so the cue-block anchor puts cards up **before** their words. *EP11 shipped the
cue-block anchor and Jodie twice found its cards "still early" (0.4 → 2.6 → 3.0) — that
correction was this ruling arriving three episodes ahead of its name.*
**Measured on EP16:** the two anchors differ on all 13 cards, by up to **6.41s** (C4).
`derive_card_timings.py` already defaults to the phrase anchor and reports the gap per
card; this ruling makes that default the standard rather than a tool's opinion.

⚠️ **AND THE CONSEQUENCE THAT FOLLOWS FROM IT** — a later card needs more room, so a beat
must be long enough to hold `3.0s + the card's hold` **after** its cue is spoken.
EP16 found three beats that are not. See the authoring-time check on the EP17 list.

## Definition of Done — EVERY episode ships ALL of these (nothing optional)
An episode is NOT finished until every one of these exists and is approved:
1. **Final video** — `PP-EPxx-FINAL.mp4` (QC-passed).
2. **Captions** — the SRT.
3. **E-book PDF** — `PP-EPxx-ebook.pdf`.
4. **Thumbnail** — `PP-EPxx-thumbnail.png` (racing-photo style + hook). ← the one most likely to be forgotten; never skip it.
5. **YouTube title + description** — `PP-EPxx-youtube.txt` (recommended title + alternatives + full description; the real e-book link is pasted in at upload).
   **WHO WRITES IT: Claude Code.** Jodie's ruling, 26 Jul 2026 — ownership moved from Cowork to
   the build side. Claude Code writes the title and description into
   `PP-EPxx/output/PP-EPxx-youtube.txt` per `docs/youtube-metadata-kit.md`; **Jodie uploads.**
   At the upload, YouTube's "Was AI used?" question has a standing answer: see the kit.
   *Stated here because this file is canonical and every other document defers to it — and
   because this exact ruling has gone wrong twice by living only in the documents that defer.*
6. **Assembly report.**
Jodie approves the video, e-book, thumbnail AND title. Do not declare an episode done if any of these is missing.

## 🔒 WORDS GATE — lock the words BEFORE any visuals (added 25 Jul 2026, Jodie's #1 fix from EP08)
> **From EP72, single presenter:** the title, hook and byline still come first, but they are filled in
> before Jodie presses start, and start is her go for them. No separate "Approve the words" step. See
> §THE LOCKED ORDER. Two-person episodes keep the gate below.

The EP08 lesson: thumbnail, cover and title card were built, THEN the title/byline changed — rework
on three assets. Never again. **The words come first; every visual uses the locked words.**
- **What gets locked:** the episode TITLE, the **HOOK** (the big thumbnail text, e.g. "Bet Less,
  Win More"), the BYLINE (the one-line sentence-case promise, e.g. "How professional punters make
  punting pay"), and the signature concept. Draft them at create time (Cowork), surface them on the
  ticket (`title` column; `Hook: …` and `Byline: …` lines in `notes`).
- **The hook is shown on the gate card** (added 26 Jul 2026, EP10 lesson: the hook was never
  consciously signed off). Approving the words means approving the exact words the thumbnail will
  carry — if the hook line is missing, the card says so. Enforced by `app.js → gateWords()`.
- **The gate:** a queued episode is NOT claimable by the engine until Jodie/Hugh approve the words —
  the board's early **"Approve the words"** control (it sets `title_approved`). No thumbnail, cover,
  e-book, title card or video is built before that. (Mechanically: the engine's claim filter skips
  queued episodes with `title_approved = false`.)
- **Downstream:** the locked title/byline flow verbatim into the thumbnail hook+byline slots, the
  cover, the title card and the YouTube copy. At final approvals, Title shows as already approved
  (it was — early); un-approving it pulls the episode back before publish.
- Changing the words AFTER the gate = a deliberate revise (Phase 3 change-request), not a tweak.

## 🔒 SCRIPT GATE — a human reads the script before anything is built (Jodie, 26 Jul 2026)
> ### 🔴 AMENDED 28 DECEMBER 2026 — FROM EP72, SINGLE PRESENTER, START IS THE GO. `PP-RULINGS.md` A35.
> For those episodes Jodie does not read or approve the script. She presses start, a separate
> automatic check takes the place of her read, and the script goes to HeyGen once by itself. Her
> first check is listening to Gordon. The gate is still there and still has no override: it opens on
> a pass of that check, for exactly those words, and is recorded as "checked automatically", never
> as her approval. **Everything below still holds for EP71 and earlier and for two-person episodes.**

**Approving the script is a DECISION, and decisions stay human — forever, including after HeyGen
auto-render lands. Starting a render is a CHORE and may be automated. Automation eats chores,
never decisions.**
- **ONE SCRIPT, ONE HOME.** The script lives as a **Google Doc in the episode's Drive folder**,
  written there by Claude Code at the create step (`pp-episode-script` skill). From the moment it
  exists, that Doc is the single source of truth. `docs/spoken-words.txt` is a **derived cache** the
  engine overwrites from the Doc at the start of every build — no second copy is authoritative.
- **The gate:** the board's words card carries a link that opens the Doc, editable boxes for
  title / hook / byline, and a tick box labelled exactly **"I've read the script"**. The gate passes
  only when **BOTH** are done — words approved AND the tick set. Until then the engine cannot claim
  the episode (`rail.claim_next` filters on both).
- **Re-read on approval.** The engine's first build step (`script_sync`) re-reads the Doc and builds
  from that text. The operator will have edited it; a studio that ignores its reviewer's edits is
  worse than no gate at all. The engine NEVER builds from its own cached draft.
- **Snapshot + lock.** On approval the exact approved text and its sha256 are stored on the episode
  record (`script_snapshot`, `script_sha256`) — the audit trail of what Gordon actually said.
- **Fail loud, never fall back.** If the Doc can't be read, the episode gets `needs_look` with a
  plain-English message. If the Doc changes AFTER approval, the card shows a flag (it does not block)
  and the build keeps using the approved snapshot.
- **HARD RULE, NO OVERRIDE:** auto-render may NEVER fire on a script that hasn't passed this gate.
  There is no flag, no fast path, no exception. Enforced in code by `engine.assert_script_gate()`,
  called at `script_sync`, `audit_inputs` and `render_gate` — any future auto-render path must call
  it too.

## 🔒 THE LOCKED ORDER — how an episode is built (approved by Jodie, 26 Jul 2026)
The EP10 lesson: the HeyGen render was triggered near the END, and the cover pick was surfaced
AFTER the render instead of during it — so a human waited on a machine that was waiting on a human.
**Do not re-sequence this without Jodie's explicit re-approval.**

> ### 🟢 SINGLE PRESENTER, FROM EP72 — THE ORDER NOW (Jodie, 28 Dec 2026, `PP-RULINGS.md` A35). LIVE.
> 1. **Jodie presses start,** with the article link, title, hook, byline and script notes filled in. That is
>    her go for the script and for ONE HeyGen video.
> 2. The engine writes the script. A separate automatic check goes over it. If it can't pass, it stops and
>    shows her.
> 3. The title and script go to HeyGen by themselves, once.
> 4. **While HeyGen works:** racing clips, cover pictures and still cards are made, and the cards are
>    reviewed automatically (§Motion-graphic cards). **Jodie picks the cover and looks at the title card.**
>    The e-book's cover page is made from her pick here, because the end card shows it.
> 5. His video is checked for anything said twice (`PP-RULINGS.md` A53). A repeat stops and shows her the times.
>    **Then Jodie listens to Gordon.** The film, the e-book and the thumbnail all wait for this.
> 6. Timing, film, e-book, thumbnail, YouTube copy, then the machine's full check.
> 7. **Jodie's four approvals** (video, e-book, thumbnail, title), then she publishes.
>
> **The numbered steps further down are for two-person episodes, and for the backup** when a script has to
> be pasted into HeyGen by hand.

> ### 🔴 AMENDED 9 AUGUST 2026 — RENDER FIRST. Approved by Jodie.
> Step 3 below said the render and the gens batch fire *in parallel*. They no longer do:
> **the render gate opens AT THE WORDS GATE — it needs only the approved script and the project name, and both are final the instant she clicks Approve — and the episode.json commission, the gens batch and the cards all run BEHIND it, inside the render window.**
>
> (Re-sequenced 9 Aug 2026 with Jodie's explicit approval. It used to fire the render and the gens batch in parallel, which meant the render waited on `audit_inputs` — a four-second scan until it became a COMMISSION on 7 Aug. EP18, a clean run, still made Gordon wait 17m14s, 98.7% of it that commission.)
>
> Nothing an `episode.json` fault can do changes a word Gordon says, so no card fault can waste a render. `check_locked_order()` now asserts it — its absence is why the render slid behind the commission for two episodes with the guard staying green.

1. Paste the article → Claude Code writes the script into a Google Doc in the episode's Drive
   folder, plus the words (title / hook / byline).
2. **HUMAN TURN 1 — Script Gate + Words Gate.** Read the Doc, edit it, tick "I've read the script",
   approve the words. Nothing builds before BOTH are done. The engine then re-reads the Doc.
3. On approval, **two things fire AT ONCE, in parallel:**
   (a) **HUMAN TURN 2 — start Gordon's HeyGen render.** This is the LONG POLE (5-45 min) and
   depends only on the spoken track, which is final at step 2 — so it starts EARLY, never last.
   (b) The engine's gens batch — b-roll **plus both cover heroes (A/B)** plus the motion cards.
4. **HUMAN TURN 3 — cover pick,** surfaced the moment the two heroes exist, i.e. WHILE Gordon
   is still rendering. Heroes A/B upfront → operator picks → cover page built from the pick →
   end card composites it.
5. The engine finishes b-roll / cards / cover page while the render cooks. Hands-off.
6. Master lands → auto-fetched → shot map (WhisperX) → assembly (with the picked cover) → QC.
7. **HUMAN TURN 4 — the four approvals** (video / e-book / thumbnail / title). Final human turn.
8. Publish → automatic Stage-8 close-out (folder rename, deliverables restemmed, rail links updated).

**The shape to preserve:** human turns 1-2-3 cluster back-to-back at the FRONT, then a long
hands-off render window, then turn 4 at the END. Never let the render be triggered last; never let
it become human-waits-machine-waits-human ping-pong.
*(Turns 1 and 2 are now two-person or backup only. From EP72 a single-presenter episode has start in their place.)*
**Enforced by** (per the QC-per-fix rule): the engine's step lists, `check_locked_order()` at engine
start, and the run-time `build_state.order` stamps that warn if the render is offered after the gens
batch starts or the cover pick lands after the master. See `episode-studio/engine/README.md`.

## 🔒 THE MACHINE QCs THE ASSEMBLED VIDEO BEFORE EVERY HUMAN APPROVAL GATE
**(Jodie, 8 Aug 2026. A STANDING STEP, not a courtesy — step 6 above may not hand to
step 7 until it has run and passed.)**

> **"My review can be about *does it look and sound great*, not hunting for a glitch."**

**The point is the DIVISION OF LABOUR.** Technical integrity is a machine's job and a
human is bad at it — a truncated tail or a dead audio channel is exactly what an eye
slides over while it judges pacing and tone. **Jodie still watches it. The QC does not
replace her eyes; it means what she approves has already been proven sound.**

**What it must establish about the FINAL assembled MP4** — the artefact that ships,
never a proxy for it:
1. **It decodes to the very end.** Every frame out of the decoder, count compared with
   the container's declared total. ⚠️ **Duration proves nothing** — `faststart` writes
   `moov` at the FRONT, so the header announces the full length even when the tail
   never arrived (fault #1a; EP15 stopped mid-word at 9:10 of a "13:31" file).
2. **No silent tail and no dead audio.** Measured, not assumed.
3. **The cards land on Gordon's words** — entry timings against the master's own SRT,
   which `qc_episode.py --episode` already hard-fails on. **Do not reimplement it here;
   call it** (fault #2, one source of truth).

> ## 🔴 3a. TIMING IS MEASURED IN THE FINISHED MP4, NEVER TRUSTED FROM THE DERIVATION.
> **(Jodie, 8 Aug 2026, after EP18 shipped two overlays seven seconds out.)**
> > *"Card/overlay timing must be worked out and VERIFIED against the actually-created
> > video, not a predicted timeline."*
>
> **The proof is a sentence of this shape, one per overlay, and it must be produced from
> the file:** *"overlay X appears at real time T, while Gordon is saying '…', and holds
> N seconds."* A predicted window is not that sentence.
>
> **WHY IT IS NOT PEDANTRY — the failure it catches is invisible to every other check.**
> episode.json times are **PRESENTER-CLOCK** (t=0 is Gordon's first word). The finished
> file prepends `title_head` (7.0s). Cards reach the final clock through `bs()`, which
> adds it. `midroll.at` and `early_cta.at` were read RAW by BOTH `assemble_episode.py`
> AND `qc_episode.py` — so the chip sat **7 seconds before the words it belongs to**, and
> the checker made the same error and agreed with it. **Two green checks, one wrong
> picture, and only a human eye caught it.**
> ⚠️ **A CONTROL THAT PROVES THE OVERLAY APPEARED WHERE YOU PUT IT PROVES NOTHING ABOUT
> WHETHER THAT IS THE RIGHT PLACE.** The early-CTA card was control-rendered and
> confirmed visible at 48.6s — correctly, and 7s away from the invitation. **Measure
> against the WORDS, not against your own placement.**
> 📌 **How to measure** (`scratchpad/measure_overlays2.py` is the worked example): read
> `pts_time` out of `metadata=print` with `-copyts` — never count frames forward from a
> seek — use ABSOLUTE luma thresholds, and write a PNG at each measured boundary so the
> number is checked by eye. *Both faults were in the first version of that tool: an
> instrument gets the same scrutiny as the thing it measures.*

🔴 **AND THE CHECKS THEMSELVES ARE WRITTEN CONTROL-FIRST — see CLAUDE.md 4b.** Any new
QC check must be watched FAILING on a deliberately broken artefact before its pass is
worth anything. *A check whose output is discarded and a check that passes look
identical; only a control tells them apart.*

📌 **Until this lands in the engine it is run by hand before the approvals are
surfaced, and the run is recorded in the episode's run log.**

## Host, voice & render
- **Host** "Gordon". 🔴 **THE AVATAR CHANGED AGAIN 20 Aug 2026** — the presenter was
  rebuilt a second time, voice
  `7e157ec62c9c45f1adca12faae72c86f` (unchanged).
  🔴 **A PRESENTER AVATAR IS BUILT AGAINST A PLAIN EMPTY WALL, NEVER AGAINST A SCENE** —
  an avatar trained against a scene carries fragments of it into every render as
  artefacts behind the presenter. The backdrop is the template's job. **The one home for
  these ids is `docs/HEYGEN-HUMAN-STEP.md`; check its date before using any of them.**
  *(Superseded 19 Aug: **Peter**, template `d98c9195befa419290ef955f6149e861`.)*
  *(Was the "seated at desk" Floyd look `de774dd2f3ef4a52bc31dee6fc91f118` in
  template v2.)* **EP31's first render came back in an AMERICAN ACCENT from an
  UNTOUCHED template and HeyGen support could not fix it**, so the avatar, voice
  and template were all rebuilt and the old renders deleted. Render on **Avatar IV**.
  ❓ The scripts still say "Gordon"; whether the NAME follows the face is Jodie's call.
- **Voice** — **"Patrick", `7e157ec62c9c45f1adca12faae72c86f`**, baked into the template. Confirmed current 21 Aug 2026, and HeyGen's own UI showed *"Voice: Patrick"* on EP35's render. 🚫 **The "PP Gordon Floyd" clone `a6d512a13a3c40c1b79fdd39856a2b72` is RETIRED — it is what produced the AMERICAN ACCENT on EP31**, and `SKILL.md` described it as locked and "ear-confirmed PERFECT" for two days after it broke. **When a document and the HeyGen screen disagree about which voice is loaded, the screen wins.** It sounds Australian; it is **NEVER ElevenLabs** (that engine forces a US accent — it cost a full day on EP04). If ever set manually: voice engine **Auto**, accent **English (Australia)**.
- **Background** the saved grandstand/racecourse image — baked into the standing template; identical every episode.

## ⏸ HeyGen — sent by the engine from EP72; by hand for two-person episodes and as the backup
- **Which way applies:** single presenter from EP72, the engine sends it (the 🎙️ bullet below). **Everything else in this section is for two-person episodes and the backup.**
- By hand, presenter generation is a **human step** (Jodie, HeyGen web app, free-plan credits — or, from 18 Nov 2026, her press of "Send to HeyGen", see the connector bullet below). The pipeline **pauses and waits**; it does **NOT** auto-generate.
- **Standing template — see `docs/HEYGEN-HUMAN-STEP.md`, which is the ONE home for its name and id.** It bakes in avatar + voice + backdrop. Only actions: **paste the script → paste the video name in the Title field (top-right) → Captions OFF → Generate.** Nothing to mis-pick. ⚠️ **This line used to restate `5f4b2ed0e33a4351ae4debfbf804d7f2` as "the standing template" — a July id still being called current on 20 Aug, two rebuilds later, six lines below the line that had already superseded it.** The id is not repeated here any more, because a value with two homes drifts (fault #2).
- **Give Jodie the exact video NAME to paste into the Generate dialog's Title field** (top-right corner) — she types it herself (programmatic set won't stick). Convention: **`PP-EPxx — <Episode Title>`** (e.g. `PP-EP06 — Early Pace Power Factors`). The runner/Cowork must surface this name at the human-step, not just the script.
- Do NOT automate the HeyGen create-v4 editor (screenshots come back blank; the rich script box rejects synthetic typing — it only accepts a synthetic `paste` event into an EMPTY box; the title field won't take programmatic text). Avoid all of that by using the template + human step.
- Captions must be **OFF** at generate (the toggle is unreliable).
- **Timing:** Claude Code **generates its own timing (WhisperX forced-alignment on the master)** — HeyGen's API returns **no SRT**, so do NOT put "pull the SRT" in a brief or wait for one. Cowork gives clean spoken-words (one paragraph per beat, body + outro) and the beat map in `episode.json`.
- Claude Code downloads the **~189 kbps master via the API `video_url`** (NEVER the web "Download" button, ~123 kbps robotic; QC fails < 180 kbps). `template_id` is a named, stored input — never hard-guessed.
- **Auto-pickup — no manual video_id hand-off.** Once the human render is kicked off, Claude Code does NOT wait idle and does NOT ask anyone for a video_id. It runs the parallel build, then **polls HeyGen for the render BY PROJECT NAME** (`PP-EPxx — <Title>`) via the HeyGen MCP: **first check ~25 minutes after the render started, then every 2 minutes** until it shows complete, then downloads the master itself and continues to assembly.
- 🎙️ **FROM EP72, SINGLE PRESENTER (Jodie, 28 Dec 2026 — `PP-RULINGS.md` A35; replaces the press below for those episodes).** The engine sends the title and script itself, once, through the connector and the approved TEMPLATE, which is what keeps the racecourse window. It reads back what HeyGen was given before using the video, and picks it up by its saved id, never by name. A second video needs her yes. The manual paste comes up only if that way can't be used, with the reason. LIVE since 28 Dec 2026.
- 🎬 **THE CONNECTOR ROUTE (Jodie, 18 Nov 2026 — `PP-RULINGS.md` A33; REPLACES "the API path stays closed").** A render MAY be sent through the claude.ai HeyGen connector (plan credits, not the API wallet) — **but ONLY when Jodie presses "Send to HeyGen" on the board. That press IS her click for that one render.** Nothing else sends: no automatic retries, no re-rolls, no test renders without her say-so. At most once per episode, marker on the rail BEFORE the send; Script Gate first; `listen_check` stays. **The manual paste stays as the backup.** *(The board button was never built. A35 above took its place; findings: `PP Videos\docs\PLAN-heygen-connector.md`.)*
- *(Superseded 18 Nov 2026, kept for the record: "API automation (optional, not yet on): HeyGen's API is a separate pay-as-you-go wallet ($0.00 now); web-plan credits don't cross over." That is still true of the REST API with a key — the connector is a different door onto the PLAN credits.)*

## Brand & on-screen
- Colours: burnt-orange `#DA532C` + white/charcoal `#1F1F1F`. Anton headlines; huge orange payoff figures that slam/scale in; generous space.
- **Bottom-right PP logo for the ENTIRE video, sitting on a semi-transparent black rounded panel** (reuse the EXACT EP02/03/04 dark-chip treatment — opacity, radius, padding, size, position). Never the bare logo. Bake into the standing logo template. Logo also appears on the warranty slide. Use the WHITE-wordmark logo on dark art.

## Motion-graphic cards
- **📊 A BIG TABLE REACHES THE VIDEO AS ITS SHAPE, NEVER AS ITS DATA. (Jodie, 16 Aug 2026 — EP27.)**
  > **The video tells the table's STORY — one hero number or trend, not a data dump. The
  > FULL table lives in the e-book. Data is LIFTED from the capture and asserted, never typed.**
  The `ladder` block is that rule built: **five to seven ANCHOR rows** lifted out of the
  article's own table and drawn as bars whose height is the figure. The **cap of seven IS
  the law**: a block that could hold thirty-four rows would be asked to.
  - ### 🔒 THE CANONICAL LADDER FOOTER (Jodie, 16 Aug 2026). One sentence, every ladder card.
    > **`<N> <unit> in all — the full chart is in the guide.`**
    > *e.g. "34 prices in all — the full chart is in the guide."*

    It is the line that sends a viewer from the card's SHAPE to the book's DATA, so it is
    **house furniture in exactly the sense the frame's "Rule N of M" is** — written once, in
    `card_lift.LADDER_FOOTER`, never re-composed per episode by whoever is writing.
    **NOT ONE CHARACTER OF IT IS TYPED INTO `episode.json`**, and a card that types one is
    refused:
    - **`N`** is the table's own data-row count, **counted at build time**. If the article's
      table gains a row the sentence changes with it, so a card can never state a figure the
      source has stopped agreeing with.
    - **`<unit>`** — the word for one row — is taken from **the table's own key-column
      heading** through the closed set in `card_lift.UNITS` (`PRICE`/`ODDS` → *prices*,
      `TRACK` → *tracks*, …). An unknown heading **halts and names the set**, so widening it
      is a reviewed one-line commit rather than something a card decides for itself.
    - the rest is a literal in the code.

    **Why it is worth fixing rather than leaving to the writer:** the footer is the one part
    of a ladder card that is not a lifted cell, so a free-written one is the only thing on
    the card nothing vouches for — which is exactly how EP27's C15 ended up carrying a
    sentence that existed only on the rendered page. Fixed, the whole footer is trusted by
    construction and the invented-text gate has nothing to flag.
  - **The writer picks the anchors; the code reads the cells.** Which rows carry the shape is
    an editorial judgement and stays with a person. Reading a figure off a page and typing it
    is the chore, and the only part that can be silently wrong — so `card_lift.py` does it,
    against the capture, and **halts on any disagreement before a byte is written**.
  - **This does NOT change the e-book's route.** A ladder shows 7 of 34 rows, so it is not a
    card that "renders the grid" in the sense of the chart rule under §E-book: the book still
    takes route **(b)**, the empty `<table class="chart" data-article-table="N">` slot filled
    cell for cell. **A card carrying the SHAPE and a table carrying the DATA are two
    artefacts, and the standard wants both.**
  - **Why it is a rule and not a preference:** EP27's C15 was a 34-row chart and C17 a
    ten-item checklist; the largest list in the whole vocabulary held six, so both went
    `block:"bespoke"` — **and a bespoke card is skipped by the schema, the job check, the
    trace gate and the invented-text gate together.** The class of card that most needed
    checking was the one class that got none. *Nothing is licensed by being hand-made.*
- **⏱ CARD ENTRY = SPOKEN CUE + 3.0 SECONDS (Jodie, 27 Jul 2026 — supersedes the old "on or just after the cue").**
  Jodie watched EP11's first build with cards entering 0.4s after the cue and they **still read
  as early**. The standing value is now **a full 3.0 seconds after the cue is spoken**, timed
  off the WhisperX-anchored shot map — never off QC's rounded entry times, which are
  rounded to the beat and will put you ~0.5s out.
  - **CARDS WITH NO CUE INHERIT THE SHIFT OF THE CARD THEY FOLLOW.** The card layer moves as
    ONE PIECE. An un-cued card has nothing for the +3.0s rule to grab, so if the cards around
    it move and it doesn't, the card before it lands on top of it. (EP11: C6 and C8 had no
    cue, stayed put, and were overrun by C5 and C7. Jodie's ruling: *"if they all move down
    then none should touch still"* — they are not exceptions.)
  - **SHIFT THE WINDOW, NEVER SHORTEN THE CARD.** Move the out-point with the in-point. A card's
    on-screen duration is a separate decision from when it enters; absorbing the delay by
    trimming the tail is not allowed.
  - **Re-verify after every shift** and before assembling: zero card-card overlaps, zero
    card-midroll overlaps, no hold below `min_card_hold`. If a card cannot take the full shift,
    that is a decision for Jodie — never silently shorten it or quietly give it a smaller offset.
- **Card sync (locked 25 Jul 2026; tightened after EP10 review; entry delay superseded above):** every card ENTERS on or just after its spoken cue (never before; timed off the WhisperX-anchored shot map) and HOLDS at least `min_card_hold` (10s from EP09) or until the next card needs the frame. When the cue is a phrase INSIDE the beat (not its opening line), give the card a `"cue"` field in episode.json — QC locates the phrase in the master's SRT and hard-fails a card that enters before the words are spoken. **HARD RULE: b-roll clips, motion cards and the midroll chip NEVER share the screen** — a card writing over a clip means one of them wasn't seen; QC computes every window (assembler maths: `broll_offsets` default +1.0, `broll_dur` 5s) and hard-fails any overlap. **The midroll chip FOLLOWS the start of the spoken ask by +1.0s — it does NOT span it and must never precede it** (Jodie, 29 Jul 2026, SUPERSEDING the previous "must SPAN the spoken ask" rule); anchor `midroll.at` to the SRT. `qc_episode.py --episode` hard-fails a breach of any of these.
  - **Why it changed.** Spanning the ask meant the chip appeared *before* Gordon began it — on EP13 by 0.40s, **which Jodie detected by ear.** The picture was announcing the words instead of following them, which is the same fault as a card entering before its cue.
  - **Why +1.0s and not the +3.0s a card gets.** The 3.0s card delay exists because a normal card illustrates something being **EXPLAINED** — words first, picture after, so the viewer hears the idea before seeing it drawn. **The chip reinforces a direct REQUEST, not an explanation**, and 3.0s is a third of an 8.5s ask. **1.0s follows without lagging.**
  - The **≥6s full-visibility** standard is unchanged.
- **Midroll lower-third (locked 25 Jul 2026; duration tightened in script-skill v1.1):** composited over Gordon during the invitation (`build.midroll.composite: true` from EP09) and ALWAYS carries visible like (thumbs-up) + subscribe icons, with **≥6s of full visibility** (fades on top of that — `midroll.dur - 2×fade ≥ 6s`; EP09 shipped 5.0s under the old bar). QC probes the chip region mid-invitation AND checks the visibility maths — hard-fails on either.
  **STANDING FURNITURE, IDENTICAL EVERY EPISODE (Jodie, 28 Jul 2026)** — it is copied
  byte-identical from the production skill's `assets/`, like the end card and the warranty
  slide, and is NOT authored per episode. Its wording, its opaque `#121212` background and
  its white-glyph-on-solid-orange icon tiles are locked, each with the reason recorded
  beside it in `docs/midroll-line-pool.md` §The on-screen chip. **The chip does not rotate;
  the SPOKEN line does** (§Mid-video).

- **🎥 WHILE AN ON-SCREEN CARD IS VISIBLE, THE SHOT MUST BE WIDE (Jodie, 27 Jul 2026).**
  **Binds ON-SCREEN (panel-push) cards ONLY.** Full-frame cards are unaffected — the host is
  not in shot, so there is nothing to crowd.
  **Preserve the mix.** Jodie, watching the rebuilt EP11: *"I love how you have a mix of whole
  screen and on the screen with the host."* The fix is never "make every card full-screen".
  **What went wrong (EP11, not retro-fixed — corrected from EP12 on):** the close/wide shot plan
  was derived from the card timings as they stood BEFORE the +2.6s card shift. The cards moved;
  the shot plan did not. Nothing recomputed it and nothing compared the two afterwards. So a
  card designed to sit beside Gordon in a wide shot was still on screen when the camera pushed
  in, and it landed over his face for a second or two.
  **THE ENGINE FIX (EP12 on):** the shot plan must be **DERIVED FROM the final card timings**,
  not computed alongside them, so it cannot go stale by construction. If it stays a separate
  step, it must run **after** the card windows lock and **re-run whenever they move**.
  **THE QC CHECK:** for every on-screen card window, assert the shot is WIDE for the **WHOLE
  window, entry to exit** — not merely at the in-point. Report the pair count checked, the way
  the four overlap classes are reported.

- **🎥 A HIGH PROPORTION OF WIDE BEATS IS NOT A FAULT (Jodie, 4 Aug 2026 — SETTLED, having
  watched EP15 end to end).**
  **A card beat is framed WIDE when its card is panel-push, because Gordon needs somewhere to
  go.** That is the whole of the rule above, stated forwards.
  **So the WIDE count is an OUTPUT of the layout mix, not an input to be managed.** EP15 ran
  **14 WIDE of 24 beats** — the widest episode made — against EP14's **8 of 25**, and was
  approved: *"watched it end to end and loves it."*
  **The extra WIDE beats are the panel-push ones — the busiest shots in the episode, not the
  emptiest.** That is why the ratio does not read as flat, and it is why counting WIDE beats
  on their own tells you nothing.
  ⚠️ **DO NOT DERIVE A TARGET RATIO FROM ANY EPISODE, INCLUDING THIS ONE.** *The MCU/WIDE
  ratio spent four episodes as an unwritten convention that existed only as a feel, and the
  temptation was always to reverse-engineer a number out of EP14. A number inferred from one
  approved episode is not a rule — it is that episode's arithmetic.* **The constraint is the
  MIX (above); the count follows from it.**

  > **HER STANDING PREFERENCE — NOT A RULING, and NOT for EP16 unless she says so.**
  > *"I would be happy with more motion graphics, but am happy with where we are."*
  > EP15 runs **thirteen cards across thirteen and a half minutes.** Whether "more" means
  > MORE CARDS or MORE MOVEMENT WITHIN THEM is open.
  > **And it is the SAME DECISION as the framing:** more cards → more panel-push → more WIDE.
  > **It should be made deliberately, once, and written here — never drifted into** an episode
  > at a time by whoever is authoring.
- **⚠️ THE GENERAL LESSON — WHEN A TIMING CHANGES, ASK WHAT WAS CALCULATED FROM IT.**
  This is the same failure four times over in one day: a value derived from something else,
  still pointing at where that something else used to be. `midroll.at = 235.0` was a word-count
  estimate that went stale. The b-roll offsets were fine until the cards moved onto them. The
  shot plan was derived from pre-shift card timings. A stale derived value passes every check
  that only looks at it in isolation. **Before declaring a timing change verified, list what
  else was computed from that timing and re-derive each one.**
- **🚫 NEVER CHANGE OR "CORRECT" THE SOURCE ARTICLE (Jodie, 27 Jul 2026 — standing rule).**
  **If Practical Punting made a mistake in 1995, it stands. Their article, their call. We
  reproduce, we do not improve.** No fixing a figure that looks wrong, no tidying a date, no
  correcting a name, no smoothing an inconsistency — not in the spoken track, not on a card,
  not in the e-book. If something looks wrong, **flag it to Jodie and reproduce it as written**
  while you wait. The only permitted departures are the ones already named: reading for the
  ear (numbers as words for TTS) and disclosed typographic tidies, each one listed in the
  build report.
  **This is the mirror of the rule below, and the pair must be read together:** *never add what
  the article does not say* (below), and *never remove or alter what it does* (here).
  **Where the line falls — the EP11 worked example:** card C7 displayed "2nd Juggler" and "3rd
  Brave Warrior". Alan listed four beaten horses and gave no placings. **Deleting those
  placings RESTORES the article; it does not edit it.** Adding them was the edit.

  ### 🔬 §0a-i — SCAN DAMAGE IS NOT THE AUTHOR'S TEXT. THREE CATEGORIES, ONE TEST.
  **(Jodie, 5 Aug 2026 — an AMENDMENT to EP15's ruling, which covered only the first
  category. Written down because it is otherwise the ninth unwritten convention.)**
  > ### THE SCAN'S ODDITIES SURVIVE WHERE THEY ARE LEGIBLE.
  > ### DAMAGE THAT HAS DESTROYED MEANING IS REPAIRED — and ONLY where the repair is
  > ### FORCED by the article's own arithmetic or by its own sentences.
  > ### ANYTHING UNPROVABLE STANDS EXACTLY AS PRINTED.

  **These 1988–1995 articles reach us as a web transcription of a printed page. Some of
  what looks like an error is the AUTHOR'S, and stands. Some is the SCANNER'S.** The rule
  above separates them, and the three categories have worked examples on either side of
  the line:

  | category | test | worked example | what happens |
  |---|---|---|---|
  | **1. Legible oddity** | a reader recovers the meaning unaided | EP15: `12-1but the principle`, `disparagingly-I don't blame them` | **STANDS.** Reproduced everywhere, video and e-book. |
  | **2. Meaning destroyed, repair FORCED** | nobody recovers it, AND the article's own words force one answer | EP16: `a probability of winning of l/s` → **1/5**, because the same sentence says *"quoted at 4-1"*. `his chance of running a place is Vs` → **3/5**, because the same sentence says *"odds of 6-4 ON"* | **REPAIRED**, in the spoken track AND the e-book, and disclosed three times (below). |
  | **3. Unprovable** | it looks wrong and nothing forces an answer | EP16: *"the place tote will be offering an average return of only 83 cents (rounded down to 80 cents)"* — a three-way pool over five 4-1 chances gives ~$1.67, the SAME as the bookie's 6-4 ON, not less; and $1.83 would be MORE, contradicting the *"Despite this"* that follows. **Neither reading works.** | **STANDS EXACTLY AS PRINTED.** Not repaired, and **not spoken** — see the selection rule below. |

  ⚠️ **CATEGORY 2 IS THE NARROW ONE AND MUST STAY NARROW.** *"It is odd, not wrong, and
  odd is not enough."* A repair is only category 2 if you can write down the sentence in
  the article that forces it. **If you are reasoning from what would be sensible, it is
  category 3.**

  ### 📣 A CATEGORY-2 REPAIR IS DISCLOSED IN THREE PLACES, AND THE THIRD IS NEW
  1. **The build report** — every repair listed, with the proof. *(This is where WE see it.)*
  2. **The source-article capture** (`docs/<EP>-source-article-*.md`) — a header block
     naming each repair and the sentence that forces it. **This is the file both
     `author_ebook.py` and `author_cards.py` check against, so the repair lives at the
     point of capture and needs NO new departure in the code.**
  3. ⛔ **WITHDRAWN 9 AUGUST 2026 — THE READER IS NEVER TOLD ABOUT THE TRANSCRIPTION.**
     > ### *"It must not appear in the reader-facing e-book. The repair audit trail
     > ### stays internal to the capture only."* **(Jodie, 9 Aug 2026.)**
     **Hugh found it at the top of page 2 of EP18's guide:** *"This 2006 article is
     reproduced as printed. Four typographic errors introduced when the page was
     transcribed have been repaired; nothing else has been changed."*
     **This clause used to REQUIRE that sentence**, and the reason recorded here was
     hers: *if anyone compares the e-book with the website they find an EXPLANATION
     rather than a DISCREPANCY.* **Both rulings are hers and the later one wins** — the
     old reasoning is left standing above so nobody re-adds the note thinking it was an
     oversight. What changed is who the guide is for: a reader holding it is being shown
     our working, and a guide that explains its own proof-reading reads as a lab
     notebook.
     **Disclosures 1 and 2 are UNCHANGED** — the build report and the capture header
     still name every repair. *We stay honest with ourselves; we stop narrating it to
     the reader.*
     ✅ **ENFORCED, not just written:** `qc_episode.stage_deliverables` reads the built
     PDF and HARD-FAILS on that sentence, proved fail-first against EP18's own e-book
     before it was rebuilt.
     ✅ **BOTH AFFECTED GUIDES REBUILT** — EP18 (8 pages) and EP16 (10 pages, PUBLISHED,
     replaced on Jodie's authority 9 Aug). **All fourteen shipped e-books read page by
     page: none mentions transcription or repairs.** The pre-rebuild PDFs are kept as
     `.with-note.pdf.bak` beside each, which is what the guard is proved against.

  ⚠️ **AND THE LIMITATION, NAMED RATHER THAN GLOSSED:** `author_ebook.py`'s fidelity gate
  compares the body against the CAPTURE FILE, and the capture is written by hand. **So the
  gate is exactly as strong as the capture, and a repair made silently there would pass.**
  That is why disclosure 2 is mandatory and not a courtesy. *(Not a new weakness — it is
  how EP11–EP15 all worked — but it is the reason the header block is a rule.)*

  ### 🎬 AND THE SELECTION RULE THE SAME RULING SETTLED
  > ## THE VIDEO SELECTS. THE E-BOOK REPRODUCES.
  **§0a governs what may be SAID — every figure traced, nothing corrected. It does not
  oblige Gordon to recite every clause.** An episode always leaves things out; **omission
  is not alteration.** The e-book reproduces the article paragraph by paragraph, so nothing
  is hidden from anyone.
  **Two conditions on dropping a clause from the spoken track (Jodie, 5 Aug 2026):**
  - **it must appear verbatim in `ebook/body.html`** — confirm it, do not assume it; and
  - **the remaining sentence must still read honestly.** Dropping a clause must never leave
    what remains implying something the article did not say. **If it would, keep the whole
    thing as printed and let it be odd.**
  *EP15's "lady punters" aside and EP16's "83 cents" clause are the two worked examples.*

  ### 🔴 §0a-ii — A FIGURE THE SOURCE'S OWN ARITHMETIC CONTRADICTS IS **REPRODUCED, NOT
  ### VOICED.** **(Jodie, 6 Aug 2026 — a refinement of the selection rule above.)**
  > ## IT STANDS VERBATIM IN THE E-BOOK, WITH THE DISCREPANCY DISCLOSED.
  > ## IT DOES NOT GO IN GORDON'S MOUTH.

  **THE REASON, which is what makes it a rule and not a one-off: DAVE CAN CHECK IT.**
  This channel's entire promise is arithmetic he can trust — *"ten dollars at twelve to one
  should win you a hundred and twenty-four, not a hundred and twenty"* is exactly the kind
  of thing that makes him believe us. **Put a number in Gordon's mouth that does not survive
  a calculator and the author's error becomes OUR error on delivery.**
  **§0a keeps the source intact; it does not oblige us to voice a figure we cannot defend.**

  > ### ⚠️ BUT OMISSION MUST NOT CHANGE THE FINDING. THIS IS THE HARD PART.
  > **If the passage ENUMERATES — "only two of the numbers were profitable, six and four" —
  > and you simply drop the bad one, the video makes a DIFFERENT CLAIM than the article,
  > SILENTLY. That is worse than speaking the bad figure.**

  **SO THERE ARE EXACTLY TWO LAWFUL MOVES, AND NEVER A THIRD:**
  1. **Do not enumerate at all** — give the takeaway, name no members of the set, and point
     to the e-book for the full figures; or
  2. **Speak it as printed.**

  🚫 **NEVER PRODUCE A LIST WITH A HOLE IN IT.** Say which you chose and why, in the run log.

  #### THE TWO WORKED EXAMPLES
  | | the figure | why it fails | what happened |
  |---|---|---|---|
  | **EP16** | *"the place tote will be offering an average return of only **83 cents**"* | a three-way pool over five 4-1 chances gives ~$1.67; **neither reading works** | clause dropped — it was the LAST sentence of its paragraph and introduced a parallel case, so removing it implied nothing |
  | **EP17** | *"The better one was six showing a profit of **$32.80 or 12.5 per cent**"* | its own published strike (28), rate (12%) and dividend ($7.20) give a **LOSS of $31.73** — same size, opposite sign | **move 1**: the beat names NO winners and points to the e-book. Naming four and dropping six would have been the hole |

  ⚖️ **AND A NOTE ON EVIDENCE vs PERMISSION.** EP17's article **drops number six from its
  own summing-up**, naming only number four. **That is EVIDENCE the author did not rely on
  it either, and it supports leaving the figure off the soundtrack. IT DOES NOT LICENSE
  CHANGING IT.** *A source contradicting itself is a reason to be careful about what we
  say, never a reason to decide which half was meant.*

  **DISCLOSURE:** the e-book carries the discrepancy in a `<p class="note">`, the same
  mechanism §0a-i's repairs use — *so anyone comparing the e-book with the website finds an
  EXPLANATION rather than a DISCREPANCY.* **Nothing is repaired and `ebook.departures` stays
  empty:** not voicing a figure is a SELECTION, never a departure.

  > ### ⚖️ AMENDED 18 Aug 2026 — RULING **A27** (Jodie and Hugh). ONE NARROW EXCEPTION.
  > **Everything above stands. We reproduce, we do not improve** — and this is not a
  > licence to improve. **A figure the article's OWN published numbers contradict MAY now
  > be corrected in the e-book**, and the exception is exactly this wide:
  > - contradicted **arithmetically, by the article's own figures** — no outside source,
  >   and no judgement about what the author meant;
  > - declared per episode in `episode.json → ebook.corrections[]` as a **literal
  >   from → to pair** with a reason. Never a transform, never a pattern, never shared
  >   code that runs against another episode;
  > - **only the FIGURE changes** — the words around it stay the article's, character for
  >   character. (`%` and `per cent` are one unit written two ways; the only equivalence.)
  > - it **MUST** carry a `<p class="note">` — **unless the disclosure is WAIVED, and the
  >   waiver is declared** (`"note_waived": "<who, when, why>"`). **Amended the same day
  >   by Hugh.** A missing note with **no** waiver still halts; a blank reason halts;
  >   both together halt. **Silence is not a waiver.**
  >   ⚠️ **THE COST, KNOWINGLY TRADED:** a waived book prints a figure
  >   `practicalpunting.com.au` does not, **with nothing on the page explaining the
  >   difference** — the exact scenario this disclosure existed to prevent. Only the
  >   READER loses it: the correction is still declared, still figure-only, still one
  >   episode, and the gate's PASS report names the waiver as loudly as the correction;
  > - **the spoken script is untouched** — the two lawful moves above still govern
  >   Gordon's mouth. A corrected e-book figure is **never** a reason to voice a figure.
  >
  > **The worked case is EP30** ("33 per cent POT" where $18.10 over the article's own
  > 103 bets is 17.5 per cent — the strike rate copied three words along). ⚠️ **These
  > articles TRUNCATE, they do not round**: $5.60/52 = 10.769 and the page prints 10.7.
  >
  > **Held by** `engine/test_ebook_corrections.py`. **The full reasoning, and the
  > objection that was raised and knowingly accepted, are in `PP-RULINGS.md` A27** —
  > read it before using this, because it records what this exception costs.

  ### 📊 A SCANNED TABLE IS REPRODUCED AS THE SCAN. RULED 5 Aug 2026.
  > **THE SCAN IS THE ARTICLE. Embedding it is the most faithful reproduction available,
  > not the least.**
  **Do NOT hand-transcribe a source table into HTML to "reproduce" it.** EP16's two tables
  carry roughly **five hundred cells** between them — thirty-nine rows of four-figure
  probabilities and about ninety rows of odds. **Transcribing them by eye invents a new way
  to publish a wrong number and buys nothing**, against a standing rule that says never
  animate a wrong number.
  - **The e-book embeds the scan**, with alt text naming what it is and where it came from.
  - **Only the row that actually reaches a CARD is transcribed** — and it is arithmetically
    checked against the article's own prose. *EP16: the worked example IS the row
    `S = 5, F = Evens → fair place odds 6-4 on, minimum acceptable each-way 4`.*
  - **That is where the care belongs**: on the handful of figures a viewer will see six feet
    tall, not on five hundred cells nobody will read off a page.
- ⭐ **WAIT ON A CONDITION, NEVER ON A CLOCK. (Jodie, 19 Aug 2026 — the Yard.)**
  > ### A SLEEP LONG ENOUGH ON AN IDLE MACHINE IS NOT LONG ENOUGH ON A BUSY ONE,
  > ### AND IT FAILS SILENTLY.
  A fixed `sleep`/`wait_for_timeout(n)` is a bet that the machine will have finished in
  `n` milliseconds, and the bet was written on an idle box. The card pool now runs four
  Chromium shards at once, the Yard will run several episodes at once, and a second
  studio shares the same machine — **so the bet gets worse exactly as the studio gets
  busier, and it loses without saying anything.**
  ⚠️ **AND IT APPLIES TO GATES AS WELL AS TO OUTPUT — `card_check` is the case that
  proves it.** A late FONT gives a card in the wrong typeface: wrong, and visible to
  anyone watching. A late **LAYOUT** gives a gate that measured the wrong picture, which
  is one of two worse things: **a missed collision** shipped past a gate that said PASS,
  or **a false halt** — a human interrupted for a card that was fine. *Halts are
  unplanned visits, and visits are the throughput constraint.*
  **How to apply:** wait for the browser to say it has painted (`requestAnimationFrame`
  twice — see `browser_wait.py`), for `document.fonts.ready`, for the file to exist, for
  the process to exit. **Never for a number of milliseconds.** A timeout may exist only
  as a LOUD ceiling so a broken page fails instead of hanging — never as the thing being
  waited on.
  *(Related: `a gate that is green or red by what else is running fails in the dangerous
  direction`.)*
- **🚫 NEVER FABRICATE RACING DATA (Jodie, 26 Jul 2026 — standing rule).** Every figure, form
  line, price, margin, date, horse name and race name on a motion card, in an e-book figure or
  on a thumbnail must come from **the source article**. Do not invent a plausible-looking form
  line to fill a layout, do not make up an odds column to give a chart something to plot, do
  not round or "tidy" a figure into something neater.
  **Why:** a Practical Punting asset carries PP's authority. A reader who trusts the brand will
  read an invented form line as real, and act on it. That is a different and worse failure than
  an ugly card.
  **How to apply:** if a card design needs data the article does not supply, **change the
  design, not the data** — use the article's own words, dates or race names, or drop the
  element. Say so when you do. (EP11: a card specced "a column of form figures" for a magnifier
  to sweep; the figures did not exist in the article, so the sweep was rebuilt over the
  article's own clue phrases instead.) This sits alongside the existing numbers rule — figures
  are editorial and a HUMAN ticks them — and the never-narrate-an-unverified-number rule.
- All graphics are MOTION graphics (animated HTML on the shared engine), never statics, never text-in-Higgsfield.
- 🔴 **A CARD ONLY WHERE A PICTURE ADDS SOMETHING (Jodie, 24 Dec 2026, after EP65).** It replaces the old
  "every fact and number gets a card". One relationship per card, a takeaway headline in our own words, one
  large orange payoff, never a chopped-up sentence. How: `pp-episode-script` §4G and `pp-motion-graphics`.
- 🔴 **EVERY FINISHED CARD IS LOOKED AT, SOUND OFF, BEFORE THE FINAL RENDER (Jodie, 24 Dec 2026; EP66 on, single
  and two-way).** The build stops until each card has a recorded verdict (`engine/stills_review.py`). Published
  episodes are left alone.
- 🔴 **THE ENGINE DOES THAT LOOK ITSELF, AND REMAKES WHAT FAILS (Jodie, 28 Dec 2026 — RULED, single presenter; LIVE since that day):** *"It
  should automatically review its work, check that they're all good. And then keep going once it's happy. And if it's
  not happy, then remake them."* `engine/card_review.py`:
  - **Measured, never judged by eye:** a main number is at least **90px** type and any other number **42px** on the
    1920-wide frame; no empty block over **22%** of the frame and no empty band over **240px**; the small top line
    stays on one line.
  - **Looked at twice, by fresh headless sessions that did not make the cards:** the first sees only the pictures and
    writes what each one says; the second compares that with the approved script and the article.
  - **A card that fails is remade by a separate fixer and looked at afresh, up to three times.** A fix may never change
    a fact, what a number means, or the script.
  - **A person is asked only when a card is still wrong after three tries, or the check cannot run.** A crash, a
    timeout or a missing answer is never a pass, and no unreviewed or changed card goes into a film.
  - **Across the set:** no stretch over about two minutes without a card (from EP72: estimated while the cards are
    written, measured before the film), and no card on screen with another card, a clip or the like and subscribe
    graphic.
  - What was seen, what was wrong and what was changed is kept in the episode's `docs/card-review/`.
- **"PAUSED" ON THE BOARD MEANS STOPPED AND NEEDING A PERSON (Jodie, 28 Dec 2026).** A question asked while the engine
  keeps working is not a pause, and an episode waiting its turn says who for: "Waiting for EP71 to finish".
- **A MIX of full-screen AND partial-screen "Panel-Push"** (centred Gordon glides right; left-third panel shows the graphic; push far enough that no panel ever touches him — overlap = QC fail). Do NOT make every card full-screen.
- Style: 16:9 charcoal, rounded corners, orange rule + eyebrow, Anton headlines, orange payoff figures, PP logo BR. One idea per card, real animation, numerals on cards (spoken track says them as words).
- Standing cards reused: TITLE, END CARD (real e-book cover + free-e-book link line; NO responsible-gambling elements here), WARRANTY (identical, sober near-black).
- **Dependency:** the END CARD composites the **real e-book cover**, so the cover (and its Higgsfield cover hero) must be built **before final video assembly** — the assembly gates on the cover, not just on the presenter master, b-roll and cards.

## B-roll & all generated imagery with people
- 🎨 🔒 **NOT SAMEY (Jodie, 29 Dec 2026, from EP73; single presenter; A41, A42).** Covers A and B are two
  different kinds of scene, unlike the last 4 covers. No two clips in an episode are the same kind, and none
  repeats the last few episodes. **Clips stay in the racing world; at most ONE may leave it, and only if it clearly
  fits its line. Covers are fresh but believable: something you could really photograph on a race day or at a
  stable.** The scenes to choose from, and the checks: `engine/scene_variety.py`.
- 🔎 🔒 **NOTHING READABLE (Jodie, 29 Dec 2026, from EP73; single presenter; A43).** The engine looks at every
  cover and clip full size for words, letters and saddlecloth numbers. A catch gets a clean spare or one
  remake inside the 110 credits; a person is asked only if that fails. `engine/words_check.py`.
  - 🐎 **PLAN CLIPS THAT CAN'T SHOW A NUMBER (A45):** head on, from behind, looking straight down from high above,
    hooves, faces, stables, silks with no saddlecloth in view, and still matching the line being spoken.
  - 🖌 **PAINT BEFORE PAYING (A45):** a number on a saddlecloth is painted out free first (`engine/cloth_clean.py`),
    and only a clean result is used. Then a spare, then one remake.
  - 👀 **ONLY WHAT A VIEWER WOULD NOTICE STOPS ANYTHING (A45).** A big saddlecloth number does. Tiny marks on
    breeches, girths, collars or helmets do not. An object that appears from nowhere mid-clip does.
- 🌅 🔒 **GOLDEN HOUR, NEVER GREY (Jodie, 30 Dec 2026, A54 — RULED).** Every horse episode's cover, title card
  and thumbnail, and every outdoor racing clip, is golden hour under a clear sky, **never grey, cloudy, dull or
  hazy**. **A clear, sunny, PALE blue sky still passes** (A38). This REPLACES the 28 Dec 2026 "bright blue sunny
  sky" wording. **Greyhound, harness and indoor lighting stay as they are.**
  - **In the instructions:** *"Low late-afternoon sun, rich warm golden-hour light, a clear warm sky glowing from gold at the horizon to clean blue above, crisp true colours, generously exposed."* `broll_prompt_rules` adds it, and turns midday or grey-sky wording into
    golden light, for clips and covers alike.
  - **In the check:** `engine/sky_check.py` measures any sky in view: clear gold, amber, gold-to-blue and blue
    pass, and so does a pale sky warming to gold or a sky with a little light cloud. **A maybe passes, with a note
    in the log** (31 Dec 2026): never pay for a remake on a maybe, Jodie sees every cover when she picks one. A
    plainly grey, heavily clouded, dull or hazy sky stops: a grey cover is made again once by itself; if it is grey
    twice, or a racing clip is grey, a person is asked. A clip with no sky in view is not judged, so look at it.
    **By eye as well: reject a grey sky wherever you see one.**
  - **The shade behind the words is a deep warm tone, never navy or near-black**, on the thumbnail and title card,
    and clear by about two thirds across. Black greyed a blue sky and navy greys a golden one. Every word must
    still read on a phone: strengthen the glow behind a faint word, not the shade.
- 🪖 🔒 **THE JOCKEY'S HELMET (Jodie, 30 Dec 2026, A55).** *"Each jockey wears a modern hard-shell racing helmet with a smooth satin cover in the same colour as his silks, a small stiff peak at the front, a black chin strap, ears uncovered, goggles resting on the front of the helmet above the peak."* Never "skull cap
  covered by a silk cap": it draws a cloth hood.
- 🏇 🔒 **REAL RACING PLACES, WITH PEOPLE AROUND (Jodie, 30 Dec 2026, A56):** every outdoor prompt at the races names a real racing place (the mounting yard, the members' lawn, a white fence, a heritage grandstand, a crowd in summer hats close behind). Never "a wide green lawn" or "nobody else in the picture". Stables, trackwork and paddock scenes are fine as they are. Signs and clothing stay plain and blank.
- 🚧 **NO STARTING BARRIERS OR STALLS, IN CLIPS OR COVERS** (A50, A57).
- **HARD-FAIL list (locked 25 Jul 2026):** riderless / rider-detached / broken-anatomy horses;
  people undressed or partly undressed; any object passing through a body; extra/missing/fused
  limbs. Any clip showing these is regenerated — never shipped. The engine exports a 6-up
  `broll-contact.png` after collection for the human glance at the render gate, BEFORE assembly.
- 🔴 **HARD FAIL — THE RUNNING RAIL (Jodie, 28 July 2026). NEVER a horse on the wrong side of
  the running rail, and NEVER runners on both sides of it.**
  The rail divides the track; runners are only ever on one side of it. An image that breaks
  this is **RACING-WRONG, not merely less attractive**, and it is rejected and regenerated
  exactly like a riderless horse. **Binds every generated image, not just b-roll** — cover
  heroes, thumbnail heroes and any future generated still.
  - **Where it came from:** EP13's `hero-b.png` came back with horses running on both sides of
    the rail. Jodie saw it instantly; **nothing in the pipeline could have.**
  - ⚠️ **THIS IS A NEW CLASS OF DEFECT AND IT IS WHY THE HUMAN GLANCE IS NOT OPTIONAL.** The
    existing HARD-FAIL list is about things that are *anatomically* or *physically* broken in
    the frame — a floating rider, a fused limb. This one is a picture that is **geometrically
    perfect, anatomically perfect, and still depicts something that cannot happen on a
    racecourse.** No checker can see it. **Only someone who knows racing can.**
  - **So it lives in TWO places, deliberately:** in the prompt wording (say which side of the
    rail the field is on, and never ask for a shot that implies both), **and on the human QC
    checklist** — the render-gate contact-sheet glance and the cover-pick look. **Prompt
    wording alone cannot enforce it**, because the generator is not obliged to obey.
  - **The trap that made it dangerous, not just ugly:** the UNUSED cover hero is sometimes
    copied to `thumbnail/hero.png` (EP12 did this), so a rejected hero can walk onto **the most
    visible asset of the episode** without anyone deciding to put it there. **A rejected image
    is rejected for every use, not just the one it was rejected for** — say so in writing
    beside the file, because the next session will not remember.
  - **Generalise it:** when a generated racing image is wrong in a way no check can see, the
    fix is a rule plus a human look, never a tighter prompt on its own.
- **~50% of people wear a hat** (Akubra + fedora types included — Australian racing crowd).
- **Australian ethnic mix ≈ 75% white, 9% Asian, 9% Middle-Eastern, 5% Black, remainder a mix.** Wide age range. Reject uniform crowds at QC.
- **Turf only** — lush green grass track, never dirt (models default to US dirt — specify "lush green turf track" every time; reject dirt).
- Relevance is law: every clip matches the exact line it plays under. **No clip repeats within an episode** (audit at assembly). Photoreal footage only; atmosphere over galloping.

### 🔴 SLOTS, LENGTHS AND THE ONE-PASS WATCH (Jodie, 15 September 2026)

**This replaces "~5 s each" above, and the 5-second default that produced it.**

- **SIX TO EIGHT b-roll slots an episode.**
- **EACH 8–10 SECONDS, AND THE LENGTHS ARE VARIED — NEVER ALL EQUAL.** Identical lengths
  read as a template; a viewer feels the metronome before they can name it.
- 🔴 **THE HIGGSFIELD CALL PASSES THE DURATION EXPLICITLY. NEVER THE 5-SECOND DEFAULT.**
  A default is a value nobody chose, and every clip in the library so far inherited it.
- Relevance law, the turf rule and no-repeat are **unchanged**.

### 🔴 NOTHING THAT CARRIES NUMERALS OR A MECHANISM (Jodie, 18 September 2026)

> ## **NO CLOCKS. NO DIALS. NO SCOREBOARDS. NO ODDS BOARDS OR TOTE BOARDS.**
> ## **Nothing whose subject is numerals, and nothing whose subject is a mechanism.**

**Generated video cannot do text and it cannot do mechanism, and a shot built on either
fails in a way no prompt fixes.** EP49's b-roll proved both halves in one sitting, on the
same slot:

| take | what came back |
|---|---|
| a race clock, asked for a PLAIN UNMARKED DIAL | a fully numbered face — the negation was ignored |
| the same shot, regenerated | **number- and letter-like marks that are not characters**, and hands that move wrongly |

**Asking for "no numerals" did not remove the markings. It removed their MEANING** —
which is worse, because a dial of gibberish is a defect a viewer can read as a defect.
And the second take got the hands wrong: a mechanism has rules, and the model does not
know them.

⚠️ **THIS IS A RULE ABOUT THE SUBJECT, NOT ABOUT THE PROMPT.** There is no wording that
makes a clock safe. **Choose a different shot.** The idea a clock was carrying — time
spent, time saved — is always available as a PERSON DOING SOMETHING: a punter at a
kitchen table under a lamp with the formguide open is "the hours"; a hand circling a
horse's name with a red biro is "the tick". Both are people and paper, which generated
video does well.

📌 **Incidental numerals on a real object are not what this bans** — a saddlecloth in a
racing shot is part of the sport. What is banned is a shot whose SUBJECT is a numbered
face or a working mechanism.

### 🔴 A SPREAD FIELD, AND A RAIL THAT DOES NOT WOBBLE (Jodie, 18 September 2026)

**Say both, in every racing shot with more than one horse in motion** — after naming the
horses by number (two, three or four; never more):

> *"the three horses SPREAD OUT at different strides and different positions,
> staggered, NO TWO IN STEP"*

⚠️ **NEVER "a spread field" (EP60, 18 Nov 2026).** This line used to say *"a SPREAD
field…"*, and the EP49 count rule from the same review bans *"a field"*: Higgsfield
reads "field" as many horses, and a field of eight lost a horse mid-clip. EP60's writer
followed this section and the count gate stopped the build at b-roll. Say SPREAD OUT
about the horses you have already counted. The wording now has one home,
`SPREAD_OUT` in `engine/broll_prompt_rules.py`, and the corrector rewrites the old
phrase only where the prompt already names two to four horses.

> *"one LONG STRAIGHT white running rail"* — or, on a bend, *"ONE GENTLE CONTINUOUS
> CURVE that curves the same way from one edge of the frame to the other and never
> bends back"*

**Both are EP49 faults, on a clip that had already been regenerated once.** The field
galloped in step — the §1 fault the shot template has warned about since EP16, and the
prompt for that very clip DID carry the out-of-step wording, so saying it once is not
enough: the field must also be described as SPREAD, because a bunched field is what the
model synchronises. And the rail **bent in an S**. A running rail is straight, or it is
one smooth curve; it is never wobbly, and a wobbly one tells a racing audience
immediately that nothing in the shot is real.

### 🔴 DEFOCUS HIDES TEXT. IT ALSO HIDES THE THING THE ACTION IS FOR. (Jodie, 18 Sep 2026)

> ## **If the shot is somebody DOING something to a thing, that thing has to be**
> ## **visible enough to be done to.**

**Jodie, on a rejected take: *"he is drawing a long circle around nothing!"*** The prompt
asked for a hand circling a horse's name in a formguide with a red biro — and, to satisfy
the no-legible-print rule, for the page to be *"heavily defocused into soft grey texture"*
with *"only the wet red ink sharp"*. **So there was nothing on the page for the circle to
land on, and the pen drew a long loop around empty paper.**

⚠️ **THE RULE THAT CAUSED IT IS A GOOD RULE.** Generated text comes back as gibberish, so
print must not be legible. What went wrong is the DEGREE: blurred far enough to hide the
words, the page also stopped being a page of horses.

**Ask for the STRUCTURE without the words.** A formguide at this distance is rows and
columns: *"the page reads as neat printed ROWS AND COLUMNS of grey type, the individual
words too soft to read"* keeps something for the pen to circle and still carries no
readable text. Same for a racebook, a ledger, a noticeboard.

📌 **AND IT IS THE SAME SHAPE AS THE RAIL FAULT ABOVE** — a prompt that made one rule
true and quietly made the shot impossible. **When a constraint is added, read the whole
prompt back and ask whether the SUBJECT still survives it.**

### ⚖️ JODIE REVIEWS EVERY GENERATED CLIP HERSELF, BEFORE IT IS FILED OR PLACED
**(Jodie, 18 September 2026.)**

> ## **The automated watch-through is a FLOOR, not the gate.**

**She reviews every generated clip in the Higgsfield widget before it is filed into an
episode's `broll/` or placed in a cut.** The mechanical pass below still runs and still
rejects what it can name — but it only finds the defects somebody has already thought
of, and the two faults that reached EP49's cut were both outside its list.

⚠️ **THIS IS NOT THE B-ROLL APPROVAL GATE RULED OUT ON 5 AUG 2026**, and the difference
is who is deciding. That ruling refused a step where somebody judges whether a clip is
*good enough* — a taste gate in the middle of the build. This is the PERSON WHO OWNS THE
OUTPUT looking at what was paid for, at the moment it exists, in the widget it already
appears in. **The evidence is EP49: a clip I had checked, promoted and composited was
wrong in two ways I had not thought to look for.** A checker verifies the fault it was
written for; an eye sees the one nobody has met yet.

### 🔴 NEW QC STEP: EVERY CLIP IS WATCHED THROUGH ONCE (Jodie, 15 September 2026)

**Watched end to end, or motion-mapped — not glanced at as a contact sheet.** Five
things are an outright **REJECT and regenerate**:

1. **Anything crossing a rail or a fence.** Already the hard-fail rule above; a MOVING
   clip is where it hides, because a still is judged frame by frame and a clip is not.
2. **Anything morphing** — a horse, a person or an object changing shape mid-clip.
3. **Anything changing COUNT** — runners or people appearing or disappearing.
4. **A SYNCHRONISED FIELD** — two or more horses in the same phase of stride. (Jodie,
   18 Sep 2026.)
5. **A WOBBLING RAIL** — a running rail that bends in an S, or reverses its curve.
   (Jodie, 18 Sep 2026.) Straight, or one smooth curve, and nothing else.

> ⚠️ **THIS IS NOT THE B-ROLL APPROVAL STEP JODIE RULED OUT ON 5 AUG 2026.** That ruling
> refused a step where a human *chooses* whether a clip is good enough. This is a
> mechanical pass/fail against three named defects, on the clips the build already
> produces, and it takes about a minute an episode.

**Where it came from — EP46's `broll-a-field-of-runners-sweeping-past-the-outside-rail-
at-the-turn-seen-from-the-lawn.mp4`: the horses change sides of the rail during the
clip.** Every frame is plausible; the MOVEMENT is not. The contact-sheet glance cannot
catch it by construction — it samples six frames, and this fault lives between them.
That clip is marked rejected in `docs/broll-registry.md`. **EP46 itself is not being
changed** (a guard prevents recurrence; it does not oblige us to go back).
- **🔁 THE NO-REPEAT LAW IS ABOUT COMPOSITION, NOT SUBJECT (Jodie, 26 Jul 2026).**
  **So long as the COMPOSITION is different, the idea or subject can be similar.** A clip is a
  repeat when it *looks* like one on screen — same framing, same angle, same action, same shot.
  Two clips that share a subject but are shot differently are two different clips.
  **Why this is the better rule:** across fifty racing episodes you run out of *subjects* long
  before you run out of *compositions*. There are only so many things that happen at a
  racecourse, but an unlimited number of ways to frame them. The old reading — treating a
  subject as "used up" forever — would have forced the series into worse and worse clip choices
  by about EP15, rejecting a good shot for the wrong reason.
  **Worked example (the ruling case):** EP11's `broll-02`, a tight close-up of a hand wiping a
  chalked price off a bookmaker's board, is **CLEARED** against EP05's `broll-punter-odds-board`,
  a punter standing watching a tote board. Same corner of the world, completely different
  composition — different subject in frame, different distance, different action. Not a repeat.
  **How to apply:** `broll_registry_check.py`'s subject-overlap warning stays **advisory** — it
  flags for a human eye, it does not fail a build. The hard no-repeat check remains the exact
  clip target, within and across episodes. When a check flags a subject echo, judge the
  *composition*: if it would read as a different shot on screen, it ships.
- Photo rights: only PP-owned/licensed or Jodie's own AI stills on published materials — never web images.

## Audio (measured EP02 mix, approved)
- **Publish at −14 LUFS integrated, true peak ≤ −1.0 dBTP** (Jodie's ruling, 27 Sep 2026, from EP50 on — was −16, which YouTube played ~2 dB soft). Speech loudnorm to −14; music bed ~4% and the sidechain duck scaled by the same +2 dB so the balance is unchanged (speech always clearly audible); final limiter `level=0` so its ceiling is real. Asserted by `qc_episode.loudness_verdict` (±1 LU).
- **The level is measured before the film is built (28 Dec 2026).** One blind pass came in about 1 dB low on every film; EP71 came in at −15.2 and failed. The engine now mixes the sound alone, measures it, and turns the WHOLE mix (Gordon and music together) up by what is missing, under the same peak ceiling, by 3 dB at most. EP70 is −14.2 and EP71 is −14.3 this way.
- Series sting "Sleeves Full of Aces" (Alexandra Woodward, Epidemic Sound): full 0–4.5 s → fade ~1 s → low bed once Gordon speaks → **returns at the end card → soft under the warranty slide**. The end is NEVER silent.

## 🔚 END SEQUENCE (locked 25 Jul 2026 — the EP08 lessons, enforced by QC)
Every episode's ending obeys these, and `qc_episode.py --episode` HARD-FAILS any breach:
1. **~3s settle** — Gordon's last word lands ~3s BEFORE the warranty tail begins (assembler
   `end_settle`, default 3.0). He never talks right to the end; the end card + music breathe.
2. **End card sync** — the end card (real e-book cover + free-link) fades in on the e-book beat
   and **stays up until the warranty takes over** (assembler default when `endcard_hold` is
   unset). It must be ON SCREEN while Gordon speaks the e-book line — never come-and-go early.
   QC also samples a frame at the mention (dark-card luminance check).
3. **End music** — the sting returns at the end card and sits soft under the warranty to the
   fade. **The end is NEVER silent** — QC measures the warranty window's RMS (fail ≤ −34 dB)
   on top of the existing last-8s silence check.
4. **Midroll QC** — the midroll invitation comes from the **standing pool of ten**
   (`docs/midroll-line-pool.md`), used strictly in order. **Verbatim reuse within the NINE
   immediately preceding episodes = QC HARD FAIL** (repeated identical text is what HeyGen
   mangled on EP08), and QC exports the midroll audio segment (`midroll-listen.wav`) for a
   human LISTEN — confirm the voice/accent stays Gordon before approving the video.
   **⚠️ NINE, NOT TEN — do not "correct" this.** A pool of exactly ten used in strict order
   recurs at exactly ten-episode intervals: `L3` runs at EP13 and again at EP23. A ten-episode
   window would contain EP13 when EP23 is checked, and would hard-fail **every episode from
   EP23 onward, forever.** At nine, the nearest legitimate prior use is always exactly ten
   back and passes; anything closer fails, which is the intent. Episodes are ordered by the
   number parsed from `PP-EP(\d+)`, **numerically, never by file mtime** — `PP-EP98/` exists
   on disk and mtime ordering would pull it into every window.
   *(Superseded 28 Jul 2026: "the midroll invitation is REWORDED every episode; verbatim
   reuse across ALL episodes = hard fail". The pool makes an across-all-episodes rule
   impossible to satisfy by construction.)*

## Standing OUTRO (every episode)
Gordon always speaks an outro after the last article line, before the end card, in this order:
1. Short warm topic wind-down (episode-specific, 1–2 lines — no hard cut).
2. Point to the FREE E-BOOK — a soft CTA: name the e-book, **"the link's just below this
   video"**, keep it beside you on race day. **"this video", never a bare "this"** — this is
   an ASK, so §Mid-video's *name the video at every ask* rule binds it (Jodie, 28 Jul 2026).
   *(Was: `soft CTA, "link below"`. `PP-episode-outro-standard.md`, the `pp-episode-script`
   skill and both EP11 and EP12 already said "below this video"; this file was the only one
   out of step.)*
3. 🔒 **Responsible-gambling line — MANDATORY AND WORD-FOR-WORD LOCKED:**
   "And remember — never bet more than you can afford to lose."
   **This is NOT part of the sign-off and is NEVER varied.** It is a responsibility line, not
   furniture. The sign-off below is deliberately re-voiced each episode; do not let that licence
   creep into this sentence by association.
4. **Warm sign-off — A PATTERN, NOT A FIXED SENTENCE (Jodie, 27 Jul 2026).**
   Jodie: *"I am happy for Gordon's sign off to be slightly different each time but very similar
   to what has been done so far. Either or a variation are fine."* Hit the shape, reword the words:
   - warm, brief, spoken to one person;
   - a **closing marker** — "That's me for now" / "That's me for this week" / a close variation;
   - **look after yourself**;
   - a **nod to their form study or their punting**;
   - **see you soon**.
   - **Never** a promise about winning, and **never** urgency. Not "Good punting"; no "this is
     just a game" line.
   **Reword it every episode; never repeat a previous episode's sign-off verbatim.** Same
   principle as the b-roll no-repeat law (composition, not subject) — recurring furniture
   gets re-voiced so it never sounds canned.
   *(Corrected 28 Jul 2026: this used to read "same principle as the midroll chip (reworded
   each episode)". **The chip is now fixed standing furniture, identical every episode**, so
   that analogy was factually wrong. The sign-off remains a re-voiced pattern; the midroll
   SPOKEN line is now a fixed pool of ten, which is a third thing again. Three different
   treatments — do not collapse them.)*
Rendered with the same avatar/voice/background. Only line 1 (the wind-down) and line 4 (the
sign-off) change per episode; lines 2 and 3 hold.

## Mid-video like/subscribe invitation (every episode — Hugh's standard, added 23 Jul 2026)
Gordon gives ONE gentle, authentic like-&-subscribe invitation in the MIDDLE of the video (there's a lot of competing content out there; we want the sensible stuff to reach the right people).
- **Placement:** at a natural breath/transition, roughly the middle (~45–55% through), on a beat boundary with Gordon on camera (MCU) — never over a card, never mid-concept, never near the outro. ONCE per episode.
- **Tone:** the outro voice — warm, plain, wry, Australian. NO hype, NO "smash that like button", NO promises. A quiet, honest ask tied to value, then straight back to the content.
- **Shape (fixed):** soft value hook ("if this video is helping you") → the ask (a like helps others find it; subscribe) → a light, wry nod to the noise out there → return to content ("right — where were we"). No cadence line (below).
- 🔒 **NAME THE VIDEO AT EVERY ASK (Jodie, 28 Jul 2026 — standing rule).**
  **Wherever Gordon ASKS something of the viewer — like, subscribe, get the e-book — name it
  "this video", never a bare "this".** Clarity drives action, and an ask is the one place
  vagueness costs something. *"If you're getting value out of this"* → *"If you're getting
  value out of **this video**"*.
  **NARRATION IS EXEMPT.** The opening framing line stays as written: it is a hook, and
  "this time" against "last time" is doing different work there. Forcing "video" into it
  makes it clunky.
  **This is a principle, not a list of places, so it generalises to asks we have not
  invented yet.** Today it binds the midroll invitation (here) and the outro e-book line
  (§Standing OUTRO item 2).
  *Origin: Jodie's own hand-edit at the EP12 Script Gate — "If this is doing its job" →
  "If this **video** is doing its job" — one of only two changes she made to twenty-six
  paragraphs, and not reported at the time. It is a rule now rather than a silent
  correction.*
- 🔒 **THE WORDING COMES FROM A POOL OF TEN — IT IS NEVER REWRITTEN (Jodie, 28 Jul 2026).**
  **This SUPERSEDES the previous "VARY it every episode / reword this slightly each episode
  / fresh phrasing" rule entirely. Do not restore that wording.** The old rule asked for
  fresh prose every episode, which meant the build was writing the ask — and a build that
  writes its own copy can write anything.
  - **Ten pre-approved lines, `L0`…`L9`, in `docs/midroll-line-pool.md`. Every episode —
    horse (PP-EP) and greyhound (PP-GH) — takes THE LINE UNUSED LONGEST (Jodie, 9 Nov 2026;
    it replaced `L[N mod 10]`).** Worked out by `render_ready.pool_line_unused_longest()`,
    never by hand. The pool **wraps** rather than exhausting, so the build never halts for
    want of a line.
  - **The lines are never rewritten.** Changing one is a new batch approval, not an edit.
  - `episode.json` records the choice as `build.midroll.line_id`.
  - **HARD FAIL if the midroll paragraph is byte-identical to any of the NINE immediately
    preceding episodes** (see §END SEQUENCE item 4 for why nine, not ten).
- **THE ON-SCREEN CHIP IS SEPARATE AND DOES NOT ROTATE.** It is fixed standing furniture,
  identical every episode, copied byte-identical like the end card and the warranty slide.
  Wording, background opacity and icon treatment are locked in the standing asset with
  their reasons recorded beside them — see `docs/midroll-line-pool.md` §The on-screen chip.
- 🔒 **NO CADENCE IN THE MIDROLL OR THE CHIP (Jodie, 11 Nov 2026).** *"we are not putting out a video each day at the moment, just about every few days or once a week - when I get around to it."* The pool of ten was re-approved as a new batch with the cadence sentence removed from every line, and the chip's second line now reads "steady, sensible form study · Practical Punting". A cadence frozen into standing wording goes stale everywhere at once, so **none is carried — do not add one back.** *(Retired: "Cadence line — LIVE VARIABLE", DAILY as of Jul 2026, "a fresh one every day at the moment, weekly down the track".)*
- **In the build:** it's its own `episode.json` beat (`cta-midroll`), part of the spoken script Jodie renders in HeyGen (same avatar/voice/background); timing + assembly place it like any other beat.

**THE TEN APPROVED LINES LIVE IN `docs/midroll-line-pool.md`.** They are not duplicated
here — one home, per §WHERE RULES LIVE. That file also carries the `ep → line id` registry.

*The three "example variants" that used to sit here were removed on 28 Jul 2026 and are
NOT to be restored. They were examples of a rule that no longer exists (reword every
episode), and leaving illustrative prose beside a fixed pool is how someone ends up
writing an eleventh line.*

## Warranty slide (verbatim, every video, every e-book)
PP logo on the slide; warranty text at the TOP; at the BOTTOM the large heading "WHAT ARE YOU PREPARED TO LOSE TODAY?" then "For free and confidential support call 1800 858 858 or visit gamblinghelponline.org.au". No sales@ on the video slide. Full text in the standing template.

## ✍️ AUTHOR CREDIT — credit the author the page names (Jodie, 28 July 2026)
**If the source page names an author, Gordon credits them in the OPENING LINE. If it does
not, the episode carries no byline.** The test is what the page says, not a house style.

- **This became a rule because of a SIX-PART series where the parts have DIFFERENT
  authors** — *The Fundamentals of Handicapping* (EP13 on): **Part 1 is Brian Blackwell,
  Part 2 is Barry Meadow.** Deciding this once, here, stops it being re-litigated six
  times, and stops part 4 quietly inheriting part 1's byline.
- **Where more than one author appears in a single article, credit the ones the article
  presents as its voices.** EP13's piece is a two-hander: the Australian editor and a US
  expert alternate under `BM:` and `BB:` labels, and both are named in the article's own
  first paragraph. Naming both is reproduction, not embellishment.
- **This does NOT contradict EP12 carrying no byline** (Jodie's ruling, 27 Jul 2026). That
  article's supplied text stated no author, and the live page's Alan Jacobs credit was not
  confirmed. Same rule, different input: **credit the author the page names, and when the
  page names nobody, name nobody.**
- **Never guess a byline from a sibling article.** EP12's source header records exactly this
  trap — Part 1 was by Alan Jacobs, and assuming Part 2 was too would have credited a real
  person for work that may not be theirs.

## E-book
- 📕 🔒 **THE HEADING ON PAGE 2 IS THE BOARD TITLE, from EP73 (Jodie, 29 Dec 2026, A36):** `PROFIT HUNT (Part
  4)`, never the old article's headline. The build reads it back from the finished PDF and stops if it is wrong.
- ✏️ **CLEAR TYPING SLIPS ARE FIXED AND LISTED, from EP73 (A37):** missing hyphens, stray quote marks, unclosed
  brackets, scanning errors. Never the wording, never a figure. This is the one exception to "no normalising" below.
- ✂️ 🔒 **"LEAVE OUT" LINES IN THE SCRIPT NOTES COME OUT OF THE E-BOOK TOO, AND A TABLE NEVER SPLITS (A52).**
- 🧵 🔒 **BROKEN SENTENCES ARE JOINED AND "NEXT MONTH" LINES LEFT OUT, from EP73 (A47):** on the printed page only,
  and listed with the typing slips. `article_slips.tidy_page`.
- **"verify" markers are REVIEW-ONLY (locked 25 Jul 2026):** a cell whose source was unreadable renders as a highlighted "verify" during review, and MUST resolve to a real number or the standard insufficient-data dash before approval/publish. `qc_episode.py --episode` HARD-FAILS any build whose e-book source still contains a verify marker.
- **Cover layout (locked 25 Jul 2026):** built from the canonical `assets/ebook-cover-template.html` — the white band is a FLOW layout (subtitle → byline → footer stack; overlap impossible by construction), and `cover_check.py` auto-FAILS any overlapping or clipped cover text (the EP09 collision). Never position band text with absolute pixel offsets.
- **📚 SERIES PART TREATMENT (Jodie, 26 Jul 2026).** How "Part N" is set depends on the
  length of the title:
  - **Long title — keep the em dash, inline.** When the title is long enough that
    "— Part N" sits on a line with words beside it, leave it at full title size with the
    dash (as EP10, *"The 12 Vital Form Factors — Part 1"*).
  - **Short title — drop the dash, half size, own line.** When the title is short enough
    that "Part N" falls to a second line, **drop the em dash** and set "Part N" at about
    **half the title size** on its own line, still orange (as EP11, *"HIDDEN ACES / PART 1"*).
  - **Why:** on a short title the full-size dash lands alone at the start of a line and
    reads as a stray mark rather than punctuation.
  - **Applies to the cover, the in-video title card AND the thumbnail**, so a series reads
    consistently across all three assets. Decide once per episode from the title length and
    use the same treatment everywhere.
- Article near-verbatim, print-friendly light pages, warranty at the end, soft CTA to the tips service.
- 🔒 **THE ARTICLE BODY IS GATED BY A MACHINE, NOT BY A HUMAN READ (Jodie, 28 Jul 2026).**
  The e-book's **shell, layout, cover and figures are AUTHORED** from the standing
  template. The **BODY stays editorial** — that is Jodie's ruling 6 and it stands — and
  it is written **at SCRIPT time** into `<episode>/ebook/body.html`, when the article is
  in hand and the fidelity work is being done anyway. So `ebook_pdf` does **not** halt to
  ask anyone to read it.
  - **What stands in for that read is a HARD FAIL.** `author_ebook.py` refuses to build
    the book unless every bare `<p>` in the body is a **character-for-character**
    reproduction of a paragraph of the source article, in order, after the departures
    declared in `episode.json → ebook.departures[]`. It folds nothing — not case, not
    quotes, not dashes, not punctuation — because each of those is something §0a says
    must survive. Any paragraph the body does not reproduce must be declared, quoted, in
    `ebook.omit_paragraphs[]`.
  - **Departures are a fixed vocabulary in code, not free text in data**, so an episode
    cannot describe an arbitrary transform. Today there is exactly one member:
    `spaced-hyphen-em-dash` (EP12's one disclosed departure). **There is no "normalise"
    departure and there must never be one.** Adding a name is a code change.
  - **Why a machine (recorded so it is not re-litigated):** the alternative asked a human
    to eyeball twenty paragraphs for byte-level faithfulness — what humans are worst at
    and machines are best at. **EP11's `firstup` was normalised to `first-up`, DISCLOSED,
    and still got past human review.** And the human check does not disappear: the
    finished e-book is already one of the four approvals, so a mid-build read would be a
    second gate on the same document — see §WHAT DESERVES A GATE.
  - **A missing `ebook/body.html` HALTS naming the file.** No body file means no fidelity
    check, which means no gate.
- **E-book figures = the print render of the video's motion cards** — ONE design source, so the book can never drift from the video. Each figure maps to a card (`figure N = card CXX` in `episode.json`); Claude Code renders the figure **straight from the card HTML** (its e-book/print variant) to PNG with Playwright/Chromium. **Not Higgsfield.** `build_figures.py` runs inside the engine's `ebook_pdf` step from 28 Jul 2026 — before that nothing ran it and every episode's figures were made by hand. **A figure that fails to render HALTS** (a book with a hole in it is not shippable); a figure that renders DARK warns loudly and does not halt (it is ugly, not broken, and a human approves the finished book).
- Article-body HTML uses the template classes: `.kicker`, `h1.section`, `.byline`, `.lead`, `h2.rule`, `blockquote`/`.pullquote`, `.note`, `.divider`, `img.illus` (+ `.portrait`), `.pagebreak`, `.avoid`, `ol > li`, `table.chart`. **The vocabulary is ENFORCED** — an unknown `<p class>` halts, so article prose cannot be dressed up as editorial furniture to slip past the fidelity check. Warranty + marketing pages come from the template, copied byte-identical; a second copy in the body halts.
- **A CHART THE ARTICLE PRINTS IS KEPT. It is never dropped. (Jodie, 15 Aug 2026 — EP26.)**
  A table in the article reaches the book ONE of two ways, and exactly one: **(a)** if one of
  the episode's motion CARDS renders the grid, place that figure and let it carry it —
  preferred, because the book then cannot drift from the video; **(b)** otherwise the body
  declares an EMPTY SLOT — `<table class="chart" data-article-table="1"></table>` — and
  `author_ebook.py` **lifts the article's own cells into it**.
  > 🔴 **DATA IS LIFTED FROM THE SOURCE, NEVER RE-TYPED BY THE MODEL. A number is a READING,
  > not a value.** (Jodie, 15 Aug 2026.) The writer never types a cell: a slot with rows typed
  > into it is refused. EP26's chart is 201 cells, and transcription would produce a wrong
  > number at some rate above zero — which the cell-for-cell gate would catch, correctly, at
  > ~8 minutes and ~$3 a bounce. **The gate is a NET, and a net you plan to land in is a bad
  > plan.** It is the same rule that makes every figure a render of a motion card rather than
  > fresh art, and §0a-i's *"the scan IS the article"*: reproducing beats re-drawing, every
  > time. **The gate still runs** — with the cells lifted it passes by construction, which is
  > what proves the lift worked. Doing BOTH halts: EP19 typed a grid and placed the card figure of the same grid,
  and the same nine numbers appeared twice on the page. A chart table is checked **cell for
  cell** against the article — a *stricter* check than (a), which asks only for every number
  and every word — and a chart table reproducing no article table halts, because it would be
  the one place in the book where words appear unchecked.
  **`ebook.omit_paragraphs` may never contain a chart**, and the halt for a dropped one names
  the two routes above.
- **A CHART SITS BESIDE THE SECTION IT EXPLAINS — never dumped at the end.** (Jodie, 15 Aug
  2026.) It is the EP25 figure rule applied to charts, and a chart needs it more, because the
  prose points *at* it: *"Chart B shows the results"* is a sentence that fails if the reader
  has to leaf four pages on. **Which section is DERIVED, never declared:** the table names its
  own charts in its section-heading rows, the article's prose refers to them by those names,
  and the chart belongs immediately after the first paragraph that does so. An article that
  renames its charts moves its own answer, so the coverage cannot go stale.
  > ⚠️ **This is a PLACEMENT rule, not a fidelity one, and the difference matters.** §0a
  > governs the WORDS, and every word is still reproduced in the article's own order. A chart
  > is a FIGURE in e-book terms and goes where it explains something, exactly as
  > `figure-N.png` does. **EP26's source page prints its whole 45-row table at the very end,
  > after the sign-off** — reproducing that position would put it four pages from the sentence
  > that sends you to it. *That is the page's layout, not the reader's need.*
  > 🔴 **Why this rule exists, and it is not the fidelity gate's failure.** EP26's article
  > prints three staking charts as one 45-row table and its prose points at them by name;
  > no card carries 225 cells, and the writer's brief said in terms that there is no `<table>`
  > in the vocabulary. **The only door left open was `omit_paragraphs`, and the writer took
  > it.** The gate refused, correctly — but *a rule that leaves no legal way to do the right
  > thing has already chosen the wrong one.* The SPOKEN script still refers to a chart rather
  > than reading it out, which is right and unchanged: **the video and the book differ here on
  > purpose.**
- Claude Code owns the shell + `build_ebook.py` and BUILDS the book. **Page order: cover → body(+illustrations) → marketing (2nd-last) → warranty (last).** Logo on every page. Batch ALL illustrations, present the finished book for ONE approval.
  ✅ **THE STANDING TEMPLATE NOW OBEYS THAT ORDER (fixed 28 Jul 2026).**
  `assets/ebook-template.html` shipped warranty-then-marketing, contradicting this line,
  and **EP11 and EP12 EACH swapped the two blocks by hand** — along with the same second
  fix, the cover slot pointing at `cover-fixed.png` instead of the `cover.png` the engine
  actually writes. Two episodes hand-fixing the same thing is the definition of a template
  that is wrong, so both are corrected in the template. `test_author_ebook.py` asserts the
  order and the cover slot against the template itself, so they cannot drift back silently.
  (EP11 and EP12 are published and are NOT rebuilt.)
- Cover: keep the established template (logo chip TL, orange eyebrow rule, big Anton title over a Higgsfield hero, white band w/ byline + footer). Footer reads "A Practical Punting guide · practicalpunting.com.au" — no source attribution on the cover. Build cover text as real HTML layers so wording changes never need a re-gen.

## Thumbnail — a MANDATORY, first-class deliverable (the step most likely to be forgotten)
- Every episode ships a thumbnail. It is on the **Definition of Done** checklist and has its own Jodie approval — never optional (EP05 shipped without one because it was informal). Since it's a racing photo (not a host frame), it no longer needs the finished video and can be produced in parallel with the build.
- **Racing-photo style (channel look — decided 23 Jul 2026; supersedes the old "real Gordon frame" rule):** the thumbnail is a striking racing scene/photo — lush green turf, atmosphere, from Higgsfield or a PP-owned/licensed still — NOT the host's face. 1280×720, <2 MB.
- 🔒 **THE THUMBNAIL HERO IS THE PICKED COVER HERO, unless there is a specific reason not to
  (Jodie, 28 July 2026 — RULED).**
  Not a fallback, not a cost saving: **it is the house style**, and it has been since EP06.
  The `thumbnail-style` note Jodie confirmed then already said the hero should ideally be the
  SAME hero as the e-book cover, **because matching the two ties the video to the guide and
  helps e-book downloads** — the whole point of the free e-book. Crop to 16:9 at about
  `center 60%` and expect to tune it per image.
  - **It costs nothing.** The cover hero is already generated and already paid for, and the
    picked one has already passed a human eye at the cover-pick gate.
  - ✅ **THIS CLOSES THE OPEN RULING RAISED AT EP11** — *"every episode's thumbnail hero must
    be an image that has NEVER been a thumbnail before"*, which was flagged on 26 Jul 2026 as
    possibly unsustainable, said *"Needs Jodie's ruling before EP12"*, **and never got one;
    EP12 then shipped without it.** Under this rule the question dissolves: **the picked cover
    hero is new every episode by construction**, so it can never have been a thumbnail before.
    Recorded in `docs/thumbnail-hero-registry.md` rather than left dangling a third time.
  - **"A specific reason not to"** means a real one, named in the registry row — e.g. the
    picked hero is wrong for a 16:9 crop, or the episode wants deliberate variation. **The
    REJECTED case is one of them:** EP13's unused hero was racing-impossible, which is exactly
    why the rule points at the PICKED hero and not at "the other one".
- 🔒 **THE THUMBNAIL IS FULL-BLEED — the photograph runs edge to edge, always (Jodie, 5 Oct 2026 —
  RULED).** *"Normally the thumbnail does not have black on the left hand side. The image goes all
  the way across the picture."* **Never a solid charcoal panel with the photo as a side panel**, even
  when a brief says "recomposed for 16:9, not cropped". The text sits over the photo on the angled
  scrim (template: full-bleed angled gradient only).
  - **The EP55 case that produced it.** Hero B's two faces ran across the middle of a portrait
    picture, and at the template's 660px copy width "OF HANDICAPPING" wrapped into a tall block that
    sat on both faces in every full-bleed crop. Claude Code recomposed it charcoal-left and Jodie
    rejected it.
  - **The fix that keeps it full-bleed, approved the same day ("new thumbnail is perfect"):**
    **widen `.copy`** so each headline line runs on ONE line across the top (Jodie: *"I am happy to
    have the text go wider across the thumbnail page"*; EP55 used 1168px), move
    `thumbnail.hero_focus` so the faces sit whole in the lower frame (EP55: `center 23%`), and
    lengthen the angled scrim's stops if the orange line lands on sky (EP55: 118deg, orange l2
    3.68:1). Measured: faces clear by 80px. **Reach for the wider copy block before anything that
    takes the photo off part of the frame.**
- 🔒 **A THUMBNAIL NEVER CROPS A PERSON'S HEAD OR HAT (Jodie, 23 Dec 2026 — RULED).** EP65's
  first thumbnail cut the top of the woman's head and her Akubra off: the hero is portrait
  (1696×2528, like every cover hero) and the default `center 60%` window showed the wrong band.
  **In this order:**
  1. **MOVE THE CROP FIRST** — `thumbnail.hero_focus`; free and instant. EP65: `center 42%`.
  2. **WIDEN THE PICTURE ONLY IF NO CROP CAN FIT THE WHOLE HEAD** — `engine/widen_hero.py`
     (outpaint through hf_guard; the original's pixels put back and PROVED unchanged). It refuses
     when a crop would do, and **a widened picture must not cut off anyone else's head at its
     edges either.** EP65 was widened as a trial (2 credits) and Jodie chose the crop instead.
  - 🧢 **FROM EP73 THE ENGINE DOES STEP 1 ITSELF (A48):** it finds every head and moves the picture so that no
    word crosses a face, cap or helmet and no person's head is cut, on the title card, thumbnail and e-book cover
    (`engine/head_clear.py`). A position a person sets afterwards stays. The question is still asked in the
    placement review (`providers.HEAD_RULE`), and says so when a face could not be cleared. ⚠️ The Higgsfield `outpaint` model does
    NOT keep the original's pixels — it redraws the whole frame (EP65: ~16% larger, her face
    12/255 different) — which is why the widening re-registers and re-pastes the original.
- Bold Anton caps, colour-split headline, orange eyebrow, small WHITE-wordmark logo in a corner. The thumbnail text is a HOOK (3–5 words), different from — but not contradicting — the title. Strategy/curiosity only; no odds/guarantees.
- ✅ **DONE 28 Jul 2026 — the thumbnail template CARRIES the series part treatment.**
  The §E-book SERIES PART TREATMENT rule (Jodie, 26 Jul 2026) applies to the cover, the
  in-video title card AND the thumbnail. `assets/ebook-cover-template.html` got the opt-in
  `.part` class on 26 Jul 2026; **`assets/youtube-thumbnail-template.html` got it in the
  1d thumbnail slice (`3764b60`)**, along with the two other things EP11 and EP12 had each
  hand-added: the eyebrow locked to *"How to Win at Horse Racing"* (it said *"Practical
  Punting"*) and the `.l2` orange colour split. `test_author_thumbnail.py` asserts all
  three against the template itself, so they cannot drift back silently.
  *(This bullet used to read "OUTSTANDING … NOT yet been updated … do not treat this
  bullet as satisfied". It was true when written and is now the reverse of the truth —
  which is worse than no bullet, per §IF YOU MOVE A FILE. Corrected while re-reading the
  standards against the code in the e-book slice.)*

## Audience & voice
- Write everything for "Dave" (see the pp-my-audience-avatar skill). Gordon's voice: warm, plain, wry, Australian, zero AI-slop words.

## 🏠 WHERE RULES LIVE — ONE HOME (Jodie, 27 Jul 2026)
- **The GitHub repo is the single home for everything that governs behaviour**: code, standards,
  skills, specs, decisions.
- **The claude.ai project is a JOURNAL.** It holds **no rule text** — pointers only.
- **Google Drive** keeps media and episode outputs. **Supabase** keeps runtime state.
- **🧩 THE INSTANCE/RECIPE TEST — how to tell code from media when a file is both
  (Jodie, 28 Jul 2026).** Some files are *shaped* like code and *behave* like output.
  The test is not the file extension:
  > **The RECIPE lives in git. The INSTANCE lives on Drive.**
  A motion card's HTML template is a recipe → repo. The episode's rendered
  `ep12-c01-….html` and its `.mp4` are instances → Drive. **Worked example (the ruling
  case): `Channel-Branding/banner.html`, `thumbnail.html` and `PP-brand-kit.html` STAY
  ON DRIVE.** They are one-off channel assets built beside their large source PNGs, and
  their template — `assets/youtube-banner-template.html` — is already in the repo skill.
  Instance on Drive, recipe in git. **This is not an exception to CODE IN GITHUB, MEDIA
  ON DRIVE; it is what the principle means.** Ask "would I edit this to change every
  future episode, or did it come out of something I would edit?" The first is a recipe;
  the second is an instance.
- **Any rule Jodie approves is written ONCE, in the repo, by Claude Code. Cowork never writes
  rules.**
- **👥 WHO DOES WHAT — the division of labour lives in `docs/WHO-DOES-WHAT.md`** (ruled by Jodie,
  27 Jul 2026). In one line: **Claude Code creates and builds everything that ships** — script,
  motion cards, b-roll, e-book body and cover, thumbnail and its hero, YouTube copy. **Cowork
  plans, remembers, reviews and checks, and nothing else** — no episode assets, no rules, not one
  line of anything that ships. **Jodie approves and publishes** (start, the listen,
  cover hero pick, the four artefacts, the upload; on two-person episodes the script as well). **Hugh** is co-owner and reviewer, and the
  person the hands-off studio is for.
  *Named here as well as there for the same reason the YouTube-copy owner is: a ruling that lives
  only in documents which DEFER to this one is a ruling waiting to go wrong.*
- ✅ **FULLY IN FORCE — THE REPO IS PUBLIC AND STAYS PUBLIC (Hugh, co-owner, 28 Jul 2026. FINAL.
  DO NOT RE-OPEN).** `github.com/Practical-Punting/episode-studio` is PUBLIC
  (`gh repo view` → `"isPrivate": false`; anonymous fetch returns HTTP 200) and that is the
  settled, deliberate arrangement. **No split, no flip to private, no paid plan.**
  **Hugh's reasoning, recorded so nobody re-litigates it:** the `pp-episode-script` skill and
  `broll-registry.md` are **marketing material, not trade secrets** — the episodes are built
  from articles Practical Punting **already publishes openly**. There is nothing behind the
  curtain that is not already on the website. This is the co-owner's **commercial judgement**,
  and commercial judgement is his and Jodie's to make, not the build side's.
  **This SUPERSEDES the "middle road" of 27 Jul 2026**, which read: *"Genuinely commercial craft
  stays out: the `pp-episode-script` skill and `broll-registry.md`. The Tier 2 material still
  needs a private home."* **Do not restore that wording.** Its practical effect was a rule that
  the practice already ignored — and see §TIER 2 for why that is the dangerous kind of rule.
  **What survives unchanged is TIER 1** (below): secrets and subscriber data never go anywhere,
  public repo or not.
- **🧭 IF YOU MOVE A FILE, EVERY SIGNPOST AIMED AT IT MOVES WITH IT (27 Jul 2026).**
  A signpost pointing at a path that no longer exists is **worse than no signpost**: it reads as
  authoritative and sends the reader nowhere. Archiving `thumbnail-standard.md` into
  `docs/archive/` broke its Drive stub within the hour of writing it. **After any move or
  rename, re-audit every stub and every cross-reference and confirm each target actually
  resolves** — check the file is there, do not assume it is.

## 🔒 WHAT MAY BE STORED AND SHARED WHERE — THE TIERS (Hugh's ruling, 28 Jul 2026)
**Two live tiers, and the line between them is bright.** TIER 1 is absolute. Everything else
that governs behaviour goes in the public repo. TIER 2 is retained as a **named, empty**
category so there is a place to put something genuinely secret if it ever exists — but it has
**no members today, and adding one is a Jodie-and-Hugh decision, not a build-side judgement.**

**Still true, and the reason the tiers exist at all:** *link-sharing* means anyone with the
address — no login, no record, no attribution. A repo means named, logged, attributed access.
**They are not the same risk and must not be governed by the same sentence.**

### 🔴 TIER 1 — NEVER ANYWHERE. NO EXCEPTIONS. UNCHANGED AND ABSOLUTE.
- **`.env` and every secret in it** — the Supabase **service_role** key (bypasses RLS; reads and
  writes everything) and the **`HEYGEN_API_KEY`** (spends real money).
- **Subscriber data. E-book download lists.** Any future list of real people.
- `.env` is **deliberately never backed up**, and `.gitignore` blocks `.env` / `*.env`.
- **The repo being public changes NOTHING here.** It was never the thing protecting TIER 1;
  TIER 1 is protected by never being written down anywhere a machine can copy it.
- ⚠️ **THIS IS THE TIER THAT MATTERS, AND IT IS THE ONE AT RISK FROM A SLACK NEIGHBOUR.**
  TIER 2 was rewritten (not quietly ignored) precisely so this one keeps its force. **A rule
  nobody enforces teaches people to shrug at the tier that does matter.** A standard that says
  "never public" about something already sitting in a public repo trains the reader that the
  security section is aspirational — and the next thing they shrug at is the service_role key.
  **If TIER 2 ever needs a member again, say so out loud and give it a real home. Do not let
  TIER 1 drift by association.**

### ⚪ TIER 2 — genuinely secret material. **CURRENTLY EMPTY (Hugh, 28 Jul 2026).**
**Both former members were reclassified to TIER 3 by the co-owner** — the `pp-episode-script`
skill and `broll-registry.md`. **Reason: they are marketing material, not trade secrets.** Every
episode is built from an article Practical Punting **already publishes openly**; a document
describing how those public articles become videos gives away nothing that the website does not.
Commercial judgement, made by the co-owner.
**The retired wording, for the record, NOT to be restored:** *"TIER 2 — private repo only. Never
public, never link-shared. Method material — the punting methods themselves. `broll-registry.md`.
Reasoning is commercial, not safety: the methods are the product."*
**If something ever genuinely belongs here** — a paid-subscriber-only method, a commercial
partner's material — it needs a private home created for it **before** it is written down, and
a line in this section naming it. Empty is a state, not an invitation.

### 🟢 TIER 3 — everything that governs behaviour. **Fine in the PUBLIC repo.**
- Production standards: card timing, thumbnail rules, the episode JSON spec, `WHO-DOES-WHAT`,
  the outro and midroll standards, the shot-plan rule, the midroll line pool.
- **Code**: the engine, `rail.py`, the `pp-episode-production` build recipes and scripts, the
  standing templates.
- **`pp-episode-script`** and **`broll-registry.md`** (moved here by Hugh's ruling above).
- **Why public is actively better here, not merely tolerable:** every reader gets the IDENTICAL
  file instead of copies that drift, and the work gets history, backup, review and diffs for
  free. That is the whole reason for **CODE IN GITHUB, MEDIA ON DRIVE**.

### LINK-SHARING — narrowed to what it was always really protecting
**Only individual episode script Docs get link-shared. NEVER a whole folder, and never anything
holding TIER 1 material.** A single episode's script Doc is set to "anyone with the link can
view" because the engine has no Google login and reads it via the plain-text export URL; every
word of it is about to be broadcast on YouTube anyway and the URL is unguessable.
**Share the Doc, never the folder that contains it** — sharing a folder shares everything in it
now **and everything ever added to it**, which is how a TIER 1 file ends up shared by an
accident nobody made on purpose. That property is why the folder rule survives Hugh's ruling
untouched.
*(Amended 28 Jul 2026: the clause used to read "never anything holding subscriber data or method
material". "Method material" is no longer a protected class — it is TIER 3 — so the rule now
names TIER 1, which is what it was always for.)*

## Hard "never" list
**Never fabricate racing data** — every figure, form line, price, margin, date, horse or race on a card, e-book figure or thumbnail comes from the source article, or it does not appear (see §Motion-graphic cards); **never a horse on the wrong side of the running rail, and never runners on both sides of it** (added 28 Jul 2026 — racing-impossible, invisible to every automated check, so it is a human-eye reject); never ElevenLabs; never "tax"/"Agreement Tax"/"20% tax" framing; never hype/promises/guarantees; never a bare BR logo; never all-full-screen cards; never dirt tracks; never a repeated b-roll clip; never publish before the e-book exists; never let Jodie move files by hand; **never link-share a folder, and never link-share TIER 1 material (secrets, subscriber data, e-book lists) — individual episode script Docs only** (amended 28 Jul 2026: "method material" was removed, it is TIER 3 now); **never put a TIER 1 secret in the repo, public or private — that one has no exceptions and never will.**


---

# Atlas and the docs have a history — the private repo `pp-videos-docs`
*Added 15 September 2026, the day `PP-ATLAS.md` was emptied to 0 bytes.*

Every working document on the Drive is mirrored, **hourly**, into the **PRIVATE** repo
`github.com/Practical-Punting/pp-videos-docs` — Windows scheduled task `PP-Docs-Sync`.
Run one on demand with:

```
python C:\Users\jlral\repos\pp-videos-docs\sync_docs.py
```

**`G:\My Drive\PP Videos` remains canonical.** The repo is the HISTORY, never a second
working copy: edit the Drive, never the repo. A sync copies the Drive's version straight
back over anything edited in the repo.

**To recover any file, at any version:**

```
git log -- <path>              # every version of that file, newest first
git show <sha>:<path>          # print one version
```

⚠️ **It is PRIVATE and must stay private.** These documents carry email addresses, billing
notes, credential file paths and HeyGen ids. `episode-studio` is **PUBLIC** — nothing from
Atlas or the docs tree ever goes there. The sync refuses to commit at all if it finds a
live `.env` value or a credential-shaped string anywhere in the tree.

**It never deletes.** If a file disappears from the Drive, its last synced copy stays in
the repo — that is the point of a history. Deletions are Jodie's, by hand.

## ⭐ NEVER OPEN A FILE FOR WRITING IN ORDER TO APPEND TO IT

**15 September 2026, 11:14.** A `pathlib.write_text()` call opened `PP-ATLAS.md` — which
**empties it** — and then threw on a surrogate-escape encoding error before writing
anything back. **443 lines, gone.** It was restored from a staged copy at ~14:45, but
Google Drive keeps only **30 days** of versions, so the next one could have been permanent.

**The rule, for Atlas and for every docs file:**

1. Copy the file to `<name>.bak` before the first write of a session.
2. Read the **whole** file.
3. Write the **whole** new content to a **temp file beside it**.
4. `os.replace()` the temp file over the original.

**An interrupted rename leaves the original intact; an interrupted overwrite leaves
nothing.** Append mode (`open(p, "a")`) is equally safe. What is never safe is truncating
the target before you are holding the bytes you mean to put back — and that is exactly
what `write_text()`, `open(p, "w")` and `>` all do.

*Verify afterwards: the original bytes should still be a prefix of the new file.*

## 🔴 FOUR RULES OUT OF FOUR REJECTED CLIPS — 20 SEPTEMBER 2026 (Jodie)

**Every one of these was written from a clip that was generated, paid for and looked at.
Three of the four faults were in prompts I wrote, and two of those had already been
written down on 18 Sep in another form.**

### a. 🔴 HIGGSFIELD CANNOT COUNT. NEVER ASK FOR MORE THAN **FOUR** HORSES OR PEOPLE.
*"a field"*, *"eight thoroughbreds"*, *"twelve saddled thoroughbreds"*, *"each led by a
strapper"* — all of them produce **horses that vanish mid-clip and handlers that
are simply missing**. EP49's field-of-eight lost a horse in front of the camera; its
walk-on of twelve gave most of the horses no strapper at all.
⭐ **A COUNT IN A PROMPT IS A WISH, NOT A SPECIFICATION.** Ask for four, get four.
Ask for twelve and the model will produce a crowd that does not survive nine seconds.

### b. 🔴 SADDLECLOTHS ARE PLAIN. SAY SO: *"plain saddlecloths, no numbers"*.
Numerals were banned outright on 18 Sep and the ban was read as being about **clocks and
boards**. It is not: **every saddlecloth in the field-of-eight carried the same number**,
which is both a numeral on screen and a racing impossibility. The positive instruction
works where the negative one did not — the same lesson as the skullcap.

### c. 🔴 THE WORD "JOCKEY" PRODUCES A RACING CROUCH, WHATEVER THE HORSE IS DOING.
The walk-on asked for *"jockeys up"* on horses **walking**, and got riders folded into a
racing crouch on horses at a walk — a shot no racegoer would believe.
⚙️ **SO: a walking or parading horse is RIDERLESS AND LED. A jockey appears
only on a horse at a gallop.** If the shot needs a person beside a walking horse, that
person is a strapper at its head, not a rider on its back.

### d. ↻ THE RAIL GOES BEHIND THE HORSES, NEVER BETWEEN THE CAMERA AND THE HORSES.
**Restated from 18 Sep because it was broken again on 20 Sep, twice, by me.** A rail in
the near foreground plus a subject that must cross that line is an impossible geometry,
and the model resolves it by drawing the rail THROUGH the horses' legs. Put the rail on
the far side of the action or leave it out of the prompt.

⚠️ **AND THE PATTERN UNDER ALL FOUR, WHICH IS THE PART WORTH KEEPING:** every
one of these faults came from asking for something SPECIFIC that the model cannot hold
— a count, a marking, a posture, a geometry — rather than from asking for too
little. **A prompt is a description of a photograph, not a list of requirements.** When
a constraint is added, read the whole prompt back and ask whether the SUBJECT survives
it.

## 💳 HIGGSFIELD SPEND — 110 CREDITS PER EPISODE, THROUGH THE GUARD (Jodie, 5 October 2026)

**Claude Code may generate Higgsfield b-roll and cover heroes for PP WITHOUT ASKING, up to 110 credits per episode, every episode. Over that, stop and ask Jodie.** It replaces "ask before spending Higgsfield credits" wherever that was written.

- **Enforced in code, not by memory: `engine/hf_guard.py`.** Every PP generation goes through it: the engine's cover heroes and b-roll, and Claude Code's own (`python engine/hf_guard.py <ep> <label> [--wait] -- <model> <hf create args>`).
- **What it does:** asks the cost first (free); refuses the job, creating nothing (exit 2, plain words), if the episode's spend so far plus that estimate would pass 110; otherwise reads the balance, creates the job and reads the balance again.
- **The ledger:** `<episode>/docs/higgsfield-spend.json`, with the estimate and the REAL movement of the balance for every job. `--status` shows what is left.
- ⚠️ **The account is shared with the Inspirational Women line,** and Higgsfield's transaction log carries no job id. So the guard counts the LARGER of the estimate and the balance movement, and notes any gap between them. An over-count stops PP early; an under-count would let it overspend.
- **Calling `hf.exe generate` directly, and the Higgsfield MCP generate tools, are denied** in the repo's `.claude/settings.local.json`, so the guard is the way in.
- **HeyGen is separate:** start covers ONE video for a single-presenter episode from EP72 (`PP-RULINGS.md` A35). Ask before any other render, and say what it will cost.
