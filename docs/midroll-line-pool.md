# Midroll line pool — the ten approved spoken invitations

**Why this exists:** so the midroll invitation is never invented, never rewritten, and
never repeats itself anywhere near itself. Modelled on `broll-registry.md`, which exists
for the same reason: **a rule nobody can check is a rule that gets broken.**

**🔒 APPROVED AS A BATCH by Jodie, 28 July 2026.** These ten lines are **never rewritten.**
Changing any one of them is a **new batch approval**, not an edit.

**🔒 RE-APPROVED AS A NEW BATCH by Jodie, 11 November 2026:** the cadence sentence came out of
all ten (see §NO CADENCE below). Every other word of every line is unchanged.

---

## THE RULE

1. 🔴 **EVERY EPISODE — HORSE (PP-EP) AND GREYHOUND (PP-GH) — TAKES THE POOL LINE UNUSED
   LONGEST** (Jodie, 9 Nov 2026). *"From now on every episode, horse and greyhound, takes the
   line unused longest."* **This REPLACES `L[N mod 10]`**, which broke the moment PP-GH01 took a
   line out of turn: every horse episode after it would have repeated the episode before.
   - **Worked out by code, not by hand or by the writer:** `render_ready.pool_line_unused_longest()`
     looks at every EARLIER episode in the shared sequence (the script Gordon said; any other
     `.txt` in its `docs/` only when that holds no pool line, so the two-way furniture files count
     too), leaves out any line the nine-episode check would refuse (A49), and returns the line whose last use is oldest. A line
     never used comes first. The script commission is TOLD the line; the two-way builder asks
     the same function. One definition.
   - First uses of the rule: **PP-GH01 → `L6`** (last used EP46), **EP56 → `L7`** (last used EP47).
   - Over a full pool this is a strict ten-step rotation again — each line recurs exactly ten
     episodes later — so the NINE-episode window below stays right. The pool **wraps forever**,
     so the build never halts for want of a line.
   - *History:* EP13–EP55 were drawn by `L[N mod 10]` (EP13 → `L3`, EP20 → `L0`). Measured on
     the real folders 9 Nov 2026: from EP24 to EP55 both rules give the same line. (EP23 is the
     one exception — EP14's folder holds no pool line, so at EP23 L4 reads as never used.)
2. **The build never invents, paraphrases or rewrites.** It substitutes one paragraph.
   If the pool cannot supply a line, that is a bug, not a licence to write one.
3. **`episode.json` records the choice:** `build.midroll.line_id: "L3"`.
4. **Add a row to the registry below after the episode ships.**
5. **HARD FAIL if the midroll paragraph is byte-identical to that of any of the NINE
   immediately preceding episodes.** Enforced in `render_ready.py` (pre-render) and
   `qc_episode.py` (post-assembly).

### ⚠️ WHY THE WINDOW IS NINE AND NOT TEN — do not "correct" this
A pool of exactly ten used in strict order **recurs at exactly ten-episode intervals**:
`L3` runs at EP13 and again at EP23. If the window were *"the last 10 episodes"*, EP23's
window would be EP13–EP22 — **which contains EP13** — and the guard would hard-fail every
episode from EP23 onward, forever. At **nine**, the nearest legitimate prior use is always
exactly ten back and passes; any accidental duplication closer than that fails, which is
precisely the intent.

The check orders episodes by the number parsed from `PP-EP(\d+)`, **numerically, never by
file mtime** — `PP-EP98/` exists on disk and mtime ordering would drag it into every
window.

### 🐕 PP GREYHOUNDS SHARES THIS POOL (Jodie, 9 Nov 2026)
- **PP-EP and PP-GH draw from ONE pool and are checked as ONE sequence.** Both copies of
  `midroll_window()` (render_ready.py, qc_episode.py) now see `PP-GH*` folders.
- **Where a PP-GH episode sits:** just after the PP-EP folder that was **created** most
  recently before its own folder — derived from the folders, no list to maintain. The window
  is still the NINE slots before an episode; a PP-GH episode in between takes one of them.
  With no PP-GH folders, nothing about PP-EP changes. Test: `engine/test_midroll_window_gh.py`.
- **PP-GH01 took `L6`** — the line that had gone longest without being used (last used EP46).
- ✅ **RULED (Jodie, 9 Nov 2026): EP56 takes `L7`** — the line unused longest, the same rule
  as PP-GH01. **PP-GH01 keeps `L6`.** *(Why it needed a ruling: EP56 by `L[N mod 10]` is L6,
  and PP-GH01 sits inside EP56's window, so EP56 on L6 hard-fails the check — proved on the
  real folders, 9 Nov. L7 passes.)* Then generalised the same day: rule 1 above.

---

## THE FIXED SHAPE (PP-STANDARDS §Mid-video)

Every line hits it, in order:

**value hook (naming the video) → the ask (a like helps OTHERS find it; subscribe) →
a light wry nod → return to content.**

**There is no cadence line any more** (Jodie, 11 Nov 2026 — §NO CADENCE below).

Warm, plain, wry, Australian, spoken to one person. No hype, no promises, no urgency, no
"smash that like button".

### Constraints every line satisfies
- **Names the episode as "this video"**, never a bare "this" — PP-STANDARDS §Mid-video,
  *name the video at every ask*. Once per line in the value hook, plus `L4` and `L7` where
  a later bare "this" also plainly means the episode. **Deliberately not more than that**
  (Jodie, 28 Jul 2026: *"your density judgement is right… don't add more"*) — five
  instances in eighty words reads as a machine filling a slot.
- **No bare numerals.** Every number is a word (`render_ready.py` hard-fails digits).
- **No characters outside the safe set** (ASCII + curly quotes, en/em dash, ellipsis).
- **Zero em dashes**, by choice (Jodie, 28 Jul 2026: *"no em dashes needed; leave them as
  they are"*).
- **The wry nod is varied across the ten** — a crowded paddock, a good suit, loud
  opinions, people who have it all worked out — because leaning on the same nod every
  time is the thing the old rule warned against.
- **None reuses EP11's or EP12's shipped wording**, or the three examples that used to sit
  in PP-STANDARDS §Mid-video.

### ✅ NO CADENCE, BY DESIGN (Jodie, 11 November 2026)
> *"we are not putting out a video each day at the moment, just about every few days or once a
> week - when I get around to it."*

**The pool and the chip carry NO upload cadence at all from now on, so they can never go stale
again.** Until 11 Nov 2026 all ten lines promised a DAILY cadence ("a fresh one every day at the
moment, weekly further down the track"); the real cadence had become "every few days or once a
week", so every line was promising something untrue. **Do not add a cadence back** — not
"daily", not "weekly", not "regularly": a cadence in a frozen line is a promise that goes
stale in ten places at once. This was a NEW BATCH APPROVAL of the whole pool (Jodie read and
approved all ten new sentences, 11 Nov 2026), not ten edits.

> #### 📜 THE TEN RETIRED CADENCE SENTENCES, VERBATIM (removed 11 Nov 2026)
> **Recorded so that none can be restored from an older copy.** Only these sentences changed.
> | line | removed | replaced with |
> |---|---|---|
> | `L0` | *"There's a fresh one every day at the moment, weekly further down the track, so a subscribe saves you going looking."* | *"A subscribe saves you going looking for the next one."* |
> | `L1` | *"We're going out daily just now, weekly later on, so subscribe and they'll turn up without you chasing them."* | *"Subscribe, and the next one turns up without you chasing it."* |
> | `L2` | *"A new one lands every day for now, weekly in time, so subscribe and you won't have to hunt for them."* | *"Subscribe, and you won't have to hunt for the next one."* |
> | `L3` | *"Daily for the moment, weekly down the road, so subscribe and they'll come to you."* | *"Subscribe, and the next one will come to you."* |
> | `L4` | *"There's one going up every day just now, weekly later, so a subscribe means you don't miss them."* | *"A subscribe means you won't miss the next one."* |
> | `L5` | *"Fresh one daily at the moment, weekly a bit further on, so subscribe and they'll keep arriving."* | *"Subscribe, and the new ones will keep arriving."* |
> | `L6` | *"New ones go out every day for now, weekly down the track, so subscribe and you'll not have to look."* | *"Subscribe, and you'll not have to go looking for the next one."* |
> | `L7` | *"We're daily just now, weekly in time, so subscribe and the next one finds you."* | *"Subscribe, and the next one finds you whenever it's ready."* |
> | `L8` | *"There's a new one every day at present, weekly further along, so a subscribe keeps them coming."* | *"A subscribe keeps the new ones coming your way."* |
> | `L9` | *"Every day at the moment, weekly down the line, so subscribe and they'll turn up on their own."* | *"Subscribe, and the next one will turn up on its own."* |

---

## THE TEN LINES

### L0
> Quick word before we push on. If this video is earning its keep for you, a like is about the cheapest favour you can do somebody else who's after the same thing. A subscribe saves you going looking for the next one. Racing's never short of loud opinions. I'd rather the careful ones found the people who want them. Right, where were we.

### L1
> Hold on a tick. If you're getting value out of this video, a like helps it find the next bloke doing the same homework you are. Subscribe, and the next one turns up without you chasing it. There's a lot of shouting in this caper. The quiet stuff deserves a hearing too, and it doesn't get one on its own. Anyway, on we go.

### L2
> One small thing, then we'll get back to it. If this video has done you any good, a like nudges it toward somebody else who'd want it, which is the whole point. Subscribe, and you won't have to hunt for the next one. Every second voice out there has a system. Not many of them have a method. Righto, back to the form.

### L3
> Before the next bit, one honest ask. If this video has been worth your while, a like is what puts it in front of the next person, and it costs you nothing at all. Subscribe, and the next one will come to you. You could fill a week with people telling you they've cracked this game. I'd sooner the sensible stuff reached the folk after it. That's it, back to it.

### L4
> A short interruption, and I'll keep it short. If this video is helping, a like carries it a bit further than it would ever go on its own. A subscribe means you won't miss the next one. Half the noise about racing is somebody selling something. This video isn't, and I'd like the people who'd use it to be the ones who find it. Enough of that, where were we.

### L5
> Just a moment before we carry on. If you've found something in this video worth having, a like is how the next person stumbles across it, and that's how these things travel. Subscribe, and the new ones will keep arriving. It's a crowded paddock out there. Most of what's in it is confidence rather than form study. Now then, back to the horses.

### L6
> Pause there a second. If this video has been worth your time so far, a like tells the thing to show it to somebody else like you, which is all I'd ask of you. Subscribe, and you'll not have to go looking for the next one. There's more confidence about this game than there is homework. I know which of the two I'd trust. Right you are. Where were we.

### L7
> Small detour, then we're done with it. If this video is landing for you, a like sends it out to the folk it was made for. Subscribe, and the next one finds you whenever it's ready. Plenty of tips flying about, most of them somebody's guess in a good suit. This video is just a bloke reading the form. Done, let's get on.

> #### ✏️ AMENDED TWICE BY JODIE, 6 August 2026 — at EP17's words gate, the line's FIRST USE.
> **BOTH REMOVED FRAGMENTS, verbatim, so neither can be restored from an older copy:**
> | # | removed | replaced with |
> |---|---|---|
> | 1 | *"…, and it does more for them than it ever does for me."* | *(nothing — the sentence closes at "made for.")* |
> | 2 | *"…so subscribe and they'll find you instead."* | *"…so subscribe and the next one finds you."* |
>
> **HER OBJECTION TO THE SECOND, which is the useful part:**
> > *"the bit that says 'and they'll find you instead' does not make sense at all."*
> **She is right. "They" points back to "the folk it was made for"**, so it reads as the
> AUDIENCE coming to find her. **The line meant the VIDEOS would turn up on their own, and
> never said so.**
>
> Nothing else in L7 moved. The fixed shape is intact: value hook naming the video → the
> ask → the cadence line → the wry nod → return to content.
>
> **WHY THE POOL WAS AMENDED AND NOT JUST THE EPISODE:**
> 1. **The midroll must be VERBATIM from the pool.** An EP17 that differed from L7 would
>    either fail `render_ready`'s freshness check or quietly weaken it.
> 2. **The pool wraps.** Left in, those words return at **EP27**, on an episode nobody is
>    watching for them. *She said she disliked them; she should not have to say it twice.*
>
> ⚠️ **An AMENDMENT to the batch approval, made by the person who gave it.** Rule 7 above
> says changing a line is a new batch approval rather than an edit — **the other nine lines
> are untouched and are NOT re-opened by this.**
>
> ## 🔴 AND THE FINDING THAT MATTERS MORE THAN THE LINE
> **L7 was wrong TWICE, and both faults were found by one person reading it IN PLACE for
> the first time.** It was batch-approved on 28 July; **EP17 is its first use. The other
> NINE HAVE ALL SHIPPED.**
>
> > ### A BATCH APPROVAL IS A LIST SOMEBODY APPROVED ONCE AND NOBODY HAS SINCE READ.
> > **Ten lines were waved through together, nine went to air, and the tenth turned out to
> > have two faults in it the moment a human met it. The approval covered the BATCH;
> > nothing covered the LINES.**
>
> 📋 **OWED, AFTER EP17 IS MOVING AND NOT BEFORE: READ THE OTHER NINE IN PLACE.** Two
> questions only, and **not** to re-open them:
> - **does every sentence PARSE** — no dangling "they", no pronoun pointing at the wrong
>   noun (that is fault 2 above, exactly);
> - **does each still describe reality** — **all ten carry the DAILY cadence**, a live
>   setting that will one day be wrong in **ten places at once**. *(✅ That day came, and
>   the cadence was removed from all ten: 11 Nov 2026, §NO CADENCE.)*
>
> ⚖️ **NOTHING PUBLISHED IS TOUCHED** (Jodie, 4 Aug 2026: *found retrospectively does not
> mean fixed retrospectively*). Anything broken is fixed **for future use** and logged.

### L8
> Two seconds, then we're back on it. If there's something in this video for you, a like puts it in somebody else's evening, and that's the only advertising it ever gets. A subscribe keeps the new ones coming your way. The loud stuff always travels fastest, and it's rarely the useful stuff, is it. That's my bit. Back to it.

> ## ✅ L9 — FAULT FOUND 7 AUG 2026. **RESOLVED, 11 Nov 2026.**
> **RESOLVED, 11 Nov 2026:** the cadence batch replaced the faulty sentence with *"Subscribe, and
> the next one will turn up on its own."* "The next one" is the video, so the pronoun no longer
> points at other viewers. The record of the fault is kept below.
> **RECORDED, NOT FIXED (as at 7 Aug).** *"so subscribe and **they'll turn up on their own**"* is the SAME
> pronoun fault Jodie amended out of **L7** on 6 August (ruling **A16**): *"the bit that says
> 'and they'll find you instead' does not make sense at all."*
>
> **"They" points back to *somebody else… who's been asking the same questions you have*** — so
> the line reads as **other viewers** turning up on their own. It means **the VIDEOS** turn up,
> and it never says so. A16's fix for the identical fault was *"so subscribe and the next one
> finds you."*
>
> ⚠️ **HOW IT WAS FOUND, because it is the argument for reading the rest:** a commissioned
> writer took L9 **verbatim and correctly** for a test episode, and the line was read in place
> for the first time. **This is exactly what `CLAUDE.md` fault 7b predicts** — *a batch approval
> is a list somebody approved once and nobody has since read.* **L7 was wrong twice. L9 is wrong
> once. Eight lines still have not been read in place.**
>
> 📋 **THE OWED WORK IS UNCHANGED AND IS NOW OVERDUE: read the other eight in place.** L9 is
> simply the one with a date on it — **EP19.**
>
> ⚠️ **THIS NOTE SITS ABOVE THE HEADING ON PURPOSE.** `test_midroll_window.py` parses the
> pool with `^### (L\d)\n> (.+?)$` — **heading, then immediately the line.** Putting this
> block between them made the WARNING the pool line, and three checks failed on my own
> prose (bare numerals, em dashes, no "this video"). *A rules file a machine parses is not
> free-form prose, and the parser is the contract.*

### L9
> Before we get to the meat of it. If this video has been worth sitting through, a like helps somebody else find it who's been asking the same questions you have. Subscribe, and the next one will turn up on its own. There's no end of people in this game who'll tell you they've got it all worked out. I'm not one of them. Good. Let's pick it up again.

---

## THE REGISTRY — which episode used which line

Add a row after the episode ships. `line_id` must match `episode.json →
build.midroll.line_id`.

| Ep | Line | Notes |
|---|---|---|
| EP01–EP12 | — | **Pre-pool.** Each midroll was written fresh under the old "reword every episode" rule. **Not retro-fitted** — those episodes are shipped or at the publish gate |
| EP13 | `L3` | first pool episode (13 mod 10 = 3) |

### The next few, for reference
`EP14 → L4` · `EP15 → L5` · `EP16 → L6` · `EP17 → L7` · `EP18 → L8` · `EP19 → L9` ·
`EP20 → L0` · `EP21 → L1` · `EP22 → L2` · `EP23 → L3` (the first legitimate repeat, ten
back, which is exactly why the window is nine).
*(That list is the old `L[N mod 10]` history. Since 9 Nov 2026 the line is the one unused
longest — rule 1: `PP-GH01 → L6`, `EP56 → L7`, then ask `pool_line_unused_longest()`.)*

---

## THE ON-SCREEN CHIP IS SEPARATE — and it does NOT rotate

The lower-third chip is **fixed standing furniture, identical every episode** (Jodie,
28 Jul 2026). It has no pool and no rotation. It lives in the production skill's `assets/`
and is copied byte-identical, like the end card and the warranty slide.

Standing wording:

> **Doing its job? Like & Subscribe**
> steady, sensible form study · Practical Punting

*Changed 11 Nov 2026 (Jodie): the second line read "new episodes daily · Practical Punting".
No cadence on the chip either — §NO CADENCE.*

**Two rules in that file exist for a reason. Record the reason beside the value so neither
is tidied away:**

| Rule | Why |
|---|---|
| Chip background is **opaque `#121212`**, never a transparency | The card sits on a `#00FF00` chroma-key field. At 92% opacity the green showed **through** and the chip rendered dark **green**, not charcoal |
| Both icons are a **white glyph on a SOLID orange tile** (`rgba(218,83,44,0.95)`) | The like icon was once an orange thumb on a 16% orange wash — invisible at broadcast size |

*The chip carries no cadence (11 Nov 2026). It used to say "new episodes daily"; changing
it was a one-file edit because the chip is a standing asset, not a per-episode one.*
