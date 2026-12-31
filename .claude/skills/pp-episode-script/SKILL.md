---
name: pp-episode-script
description: >
  Write a Practical Punting (PP) YouTube episode from a PP article — both the shot
  script and the HeyGen spoken-words track — in Gordon's voice, to the PP standard.
  Use this whenever turning a Practical Punting article into an episode script, or
  writing the midroll invitation, the standing outro, the packaging (title/byline/hook),
  the motion-card specs, or the b-roll prompts for an episode.
---

# PP Episode Script — the "create brain" skill

*v1.2 — fidelity tightening (near-verbatim), 25 Jul 2026.*
*(Retains the v1.1 EP09 calibration in full: thresholds tuned so the checklist passes our
approved best work cleanly and only flags real gaps.)*

This is the skill that turns a **Practical Punting article we already own** into a finished
episode **script package**. It is written so Claude Code (or any Claude) can do the creative
writing step end-to-end, to the same standard, every time — no drift, no AI-slop, no guesswork.

It pairs with the **`pp-episode-production`** build skill: this skill decides *what is said and
shown*; that skill *builds* it (render, ffmpeg, e-book, thumbnail). The canonical rules live in
`docs/PP-STANDARDS.md`; this skill is the *craft* of writing to them. If they ever disagree,
`PP-STANDARDS.md` wins and should be updated.

---

## 0a. NEVER CHANGE OR "CORRECT" THE ARTICLE (Jodie, 27 Jul 2026)
**If Practical Punting made a mistake in 1995, it stands — their article, their call. We
reproduce, we do not improve.** Do not fix a figure that looks wrong, tidy a date, correct a
name, or smooth an inconsistency. If something looks wrong, **flag it to Jodie and reproduce it
as written** in the meantime. The only permitted departures are reading for the ear (numbers as
words) and disclosed typographic tidies, each listed in the build report.
This is the mirror of §6's never-invent rule and the two must be read together: **never add
what the article does not say, and never remove or alter what it does.**
*Where the line falls (EP11):* a card showed "2nd Juggler / 3rd Brave Warrior"; Alan listed four
beaten horses and gave no placings. Deleting those placings RESTORED the article. Adding them
was the edit.

## 0b. 🕰️ AN OLD ARTICLE'S "TODAY" IS NOT TODAY, AND ITS "I" IS NOT GORDON (Jodie, 17 Aug 2026)

These articles are twenty and thirty years old. **Reproduce their words — that is §0a — but
Gordon is speaking NOW, to a viewer NOW**, and two things have to travel with the words.

**1. DATE THE ARTICLE'S PRESENT TENSE.** EP29 said *"introduced some sixty years ago"* from a
1997 page: the author meant **1937**, and a listener in 2026 hears 1966. Same trap in *"the
professionals of today"* and *"one pro told me recently"*.

> ⚠️ **AND HERE IS THE CATCH — A YEAR IS A FIGURE.** `script_fidelity` blocks any figure the
> article does not state, and it is exact about which: against EP29's capture *"nineteen ninety
> seven"* passes and *"nineteen eighty eight"* blocks. **Three of the twenty captures carry no
> year at all** (EP11, EP12, EP13), and on those EVERY year blocks.
>
> **So: say the year ONLY when the article of record carries it** — the byline line is traceable
> source (Jodie, 7 Aug) — *"back when he wrote this in ninety-seven"*. **When it does not, DROP
> THE SPAN**: write *"introduced by the late Rufe Naylor"* and lose "sixty years ago" entirely.
> Never reach for a year to be helpful; that is the studio inventing a figure, and it halts.

**2. ATTRIBUTE THE AUTHOR'S "I".** *"Many readers have contacted me since I joined the team"* in
Gordon's mouth says **he** joined the team. Frame it — *"Roy says the postbag…"* — or recast it.
Likewise *"we have stated many times in this magazine"* and *"the aim of this article"*: **this
is a video.** The draft already does this well in places (*"Here's Roy again"*, *"He calls it the
Super Target Plan"*) and then slides out of it; be consistent.

**3. NO RAW INITIALISMS.** *"All of us at PPM"* — say **Practical Punting**.

⚠️ **THIS IS NOT LICENCE TO PARAPHRASE.** The words stay the article's; what changes is the
FRAME around them. Both faults **pass the fidelity gate, correctly** — the quoting is exact — so
nothing but this brief can catch them.

## 0. THE ONE GOLDEN RULE
**The article is the star. LIFT it across the line — do NOT rewrite it.** *(v1.2 — tightened after EP10 drifted into paraphrase.)*
Fidelity of **words**, not just facts. The article is **pre-approved content Hugh has signed off and PP owns** — so we publish *its* words, lightly tidied for the ear, **not a fresh paraphrase in our own words**. Keep the author's actual sentences and phrasing wherever they'll play aloud; reword only where the original genuinely won't lift to the spoken ear — and then as little as possible. (A heavy rewrite is effectively *new, unapproved* content and can quietly drift in meaning. Don't.)
The **ONLY original prose in the whole script** is: the **opening framing line**, short **transitions between beats**, the **midroll invitation**, and the **outro wind-down**. Everything else is the article's own sentences. Craft (hooks, loops, rhythm, signposting) is applied to how you **present and sequence** the article — **never** by re-writing its sentences, inventing facts, or reordering the argument. When craft pulls against fidelity, **fidelity wins.**

---

## 1. WHAT YOU PRODUCE (the outputs)

For each episode you deliver:

1. **The packaging block** — locked FIRST, at the Words Gate (see §3, Step 2).
2. **The shot script** — the beats (B1…Bn) with shot type (MCU/WIDE), `[GFX]` card cues, and
   `[B-ROLL]` cues.
3. **The HeyGen spoken-words `.txt`** — clean narration, one paragraph per beat (body + midroll +
   outro), **numbers as words**. The ~6–7s silent head and ~3s tail are *requested in the
   render/build* — the `.txt` itself carries no silence.
4. **The card specs** (C01…Cn) — one idea per card, payoff figure is the hero (see §4G).
5. **The b-roll prompts** — enough cuts that no talking-head stretch runs uncovered past ~40s (see §4H).
6. **The numbers list** — every figure, for the human tick before cards lock (see §3, Step 8).
7. **🆕 The e-book ARTICLE BODY — `ebook/body.html`** (see §4K). The one part of the
   e-book that is not templated. **Write it NOW, while the article is in front of you.**

These flow into `episode.json` (each beat carries shot type + card ref + b-roll ref + the
packaging block verbatim).

---

## 2. WHO IS TALKING — the two people to hold in your head

### Gordon (the host) — voice bible
A warm, plain-spoken, wry **Australian** racing veteran. A knowledgeable mate at the track — **not**
a lecturer, **not** a hype-man. Quietly confident; he has opinions and states them. He is generous:
he anticipates your doubt and answers it. He is an **AI avatar**, so the *writing* must carry all
the humanity — the visuals give no help.

- **Pronouns:** "I" (Gordon has views) and "you" (one listener). Never corporate "we".
- **Formality:** every line must pass *"would a sharp, friendly racing veteran actually say this out
  loud?"*
- **Signature habits** (use, but reword so they never feel canned): a cold, specific open; a plain
  transition ("Right — where were we."); the standing sign-off ("…I'll see you soon.").
- **Never:** hype, promises, guarantees, "tax" framing, "smash that like button", "Good punting",
  or a "this is just a game" line.

### Dave (the audience) — write to ONE person
Everything is written for **"Dave"** — an ordinary punting enthusiast who wants **practical help,
not hype**. Talk *to him*, directly ("you've probably…", "here's what I'd do"), never to "punters"
in the abstract. **For the full picture of Dave, use the `pp-my-audience-avatar` skill — this skill
defers to it and never re-defines him.**

---

## 3. THE PROCESS — step by step

### Step 1 — Read the whole article first
Understand the argument, its order, and the single core idea before writing a word. Note every
quote (with who said it) and every number.

### Step 2 — Lock the PACKAGING first (the Words Gate)
> **Single presenter, from EP72:** the title, hook and byline are already on the ticket when Jodie presses
> start, and start is her go for them and for the script. Use them as they stand. A separate automatic check
> reads the script in her place (`docs/PP-RULINGS.md` A35). "Words Gate" and "human tick" elsewhere in this
> skill mean her approval on two-person episodes.

First, run the article through the **`pp-signature-concept-finder`** skill — it surfaces the ownable,
nameable idea (a short name, acronym, number-rule or simple diagram) hiding in the article. That
concept is usually the strongest **hook** and becomes the episode's signature concept.

Then decide and lock the **packaging** — these are the words every asset uses:

- **Eyebrow** — always `HOW TO WIN AT HORSE RACING`.
- **Hook** — the big 3–5-word thumbnail phrase, Anton caps, curiosity/strategy only (no odds, no
  guarantees). It should **complement, not repeat** the YouTube title.
  🔒 **ON A MULTI-PART SERIES, THE HOOK MUST WORK FOR EVERY PART (Jodie, 28 Jul 2026).** A
  concept that lives mostly in Part 1 makes Part 2's thumbnail promise something it cannot
  keep. Take the hook from the SERIES, and put the part-specific concept in the YouTube
  title, which is per-episode. *(EP13's ruling: `THE SEVEN AXIOMS` was rejected as a hook for
  exactly this reason — and because **"axioms" is not Dave's word; his is "rules"**.)*
- **Byline** — one supporting line that *explains the cryptic hook* in plain words. **If the
  series name and the article's own headline are the same string, there is no second line to
  lift and you must write it** — say so when you propose it.
- **YouTube title** — 🔄 **SPECIFIC PROMISE FIRST, BRAND PHRASE LAST, PIPE SEPARATOR (Jodie,
  28 Jul 2026):** `<this episode's specific promise> | How to Win at Horse Racing`. **This
  SUPERSEDES the old "lead with `How to Win at Horse Racing: `" form — do not restore it.**
  The first ~60 characters are what a viewer sees, and the old shape spent them on the same
  seven words every time. **This is also where a part-specific signature concept goes.**
  Full rule and the reasoning: `docs/youtube-metadata-kit.md`.
  🔄 **A SERIES EPISODE (one with a part), FROM EP73, HAS ITS OWN FORM (A40):** name and part, colon, subtitle, then
  Hugh's search words: `Profit Hunt Part 3: Last-Start Clues | Horse Racing Statistics`. The search words come from
  the board. **Missing ones are asked for, never made up.**
- **E-book title.** From EP73: name, part, colon, byline, e.g. `Distance Part 1: Finding a Horse's Best Trip` (A44).

🔒 **From EP73 the board names the episode, word for word (A44).** Copy its title, hook, byline and YouTube title
exactly. Never write your own.

Put these in `episode.json` as `packaging {hook, byline, youtube_title, ebook_title}` **verbatim**.
The engine will not build assets until a human approves these on the board. Choose them with care —
**everything downstream copies them exactly** (a typo here ends up on the thumbnail, cover, title
card and video).

If any packaging word changes after drafting (it happens — EP09's byline did), **refresh the script
draft's packaging block at the same time.** `episode.json` stays the sole source of truth; a stale
draft block is a QC flag.

### Step 3 — Find the article's spine (a lens, not a rewrite)
Write the article's own arc in five lines to yourself — **Situation → Desire → Conflict → Change →
Result** (the Story Spine). This is a *lens* to keep the episode from sprawling; it does **not** give
you licence to reorder or invent. Identify the **single core idea** — everything serves it.

### Step 4 — Chunk into beats, near-verbatim, in the article's order
- Short spoken paragraphs (beats), **one idea each**, in the article's order. **Let the article set
  the count** — ~14–24 is typical (EP09 ran 16); never pad a short article to hit a number.
- Keep the words **near verbatim** — tidy lightly for the ear, never change meaning or advice.
- **Quotes → spoken attribution:** "As [name] says, …".
- Number the beats B1…Bn. Mark where a card (`[GFX Cxx]`) and where b-roll (`[B-ROLL …]`) land.

### Step 5 — Write the HeyGen spoken track (write for the *voice*, not the eye)
Produce the clean narration `.txt`, one paragraph per beat. Obey the **TTS + human-voice rules** in
§4B and §4C religiously — this is where scripts sound robotic if you're careless. In particular:
**every number, date, time, price and odd is spelled out as the words you want spoken** (§4B).
The ~6–7s silent head and ~3s tail are **render/build properties** — request them in the HeyGen
template / build config and verify them on the master; the `.txt` cannot hold silence.

#### 🔴 NO PRODUCTION-NOTES HEADER. THE SCRIPT IS WHAT GORDON SAYS, AND NOTHING ELSE.
**(Jodie, 6 Aug 2026 — found by reading her own board.)**
> **Do NOT open the script with `#` comment lines, a title block, a source note, or a
> "PASTE EVERYTHING BELOW THIS LINE" marker.** Those are a **DOC-ERA** convention that
> survived by being copied from the previous episode's file, and **ruling A5 deleted the
> Doc.**

**The script now lives on the RAIL and is displayed on the board**, under a heading that
says *"this is exactly what Gordon says"*. A header breaks three things at once:
- **the heading becomes false** — Gordon speaks none of it;
- **the content becomes a lie** — EP17's said *"THIS DOC IS THE SCRIPT'S ONE HOME. Edit it
  here"* on an episode with **no Doc and no editing**, three contradictory instructions on
  one card;
- **the word count is wrong**, because notes get counted as script. *EP17 read **1,954**
  against **1,495** actually spoken.*

✅ **ENFORCED, not merely written:** `providers._script_checks()` **refuses** a rail script
that still carries one, and it decides what a header IS by calling **`render_ready`'s own
`strip_notes_header`** — the same function `build_shot_map` and `heygen_generate` use — so
there is no second definition to drift.

📌 **WHERE THE NOTES GO INSTEAD: `docs/EP<n>-run-log.md`.** Everything worth saying about
how the script was written — the rulings, the figures you did not voice, the beats to look
at — belongs there, where it can be as long as it needs to be and nobody mistakes it for
something Gordon says. *(EP01–EP16 keep their headers; those episodes are shipped and their
tools strip the header anyway. This applies from EP17.)*

### Step 6 — Craft the SEAMS (where your writing lives)
The seams are the only original prose. Make them excellent:
- **The opening** (§4A) — frame the article's start as a hook that earns the next 30 seconds.
- **Signposts & transitions** (§4A) — bridge beats so there's never a clean "you could leave now"
  moment; keep open loops.
- **The midroll invitation** (§4E) — the fixed shape, reworded fresh, ~45–55% through.
- **The outro** (§4F) — the standing structure, verbatim except the one wind-down line.

### Step 7 — Spec the visuals
- **Cards** (§4G) — a card only where a PICTURE adds something the words cannot. One relationship
  per card, takeaway headline, one large orange payoff; each card must also work as a clean still
  (= the e-book figure).
- **B-roll** (§4H) — MORE cuts than we used to run, to cover talking-head stretches. Every clip
  matches the exact line; **planned so no number can show (A45)**; everyone dressed, lush turf, ~50% hats, Aus mix.
- **Tables** (§4I) — never read aloud; distilled to one idea on a card; full set in the e-book.

### Step 8 — Numbers-check
Collect **every figure** into the numbers list. Reproduce source tables exactly, check the
arithmetic, and flag/fix any garbled scan **before** anything goes on a card. Numbers get a **human
tick** before the cards lock. **Never animate a wrong number; never let Gordon narrate an unverified
one.**

### Step 9 — Self-review (do this before handing off)
**Compare-to-article fidelity pass (v1.2 — do this FIRST).** Put the spoken track beside the source
article and diff them beat by beat. For each beat ask: *is this the article's own sentence, lightly
tidied for the ear — or have I written a fresh one that means roughly the same thing?* **Flag any
beat that has drifted into paraphrase** (a heavy reword) rather than a light tidy, and pull it back
to the article's wording before going further. Expect only the opening framing line, the
transitions, the midroll and the outro to be original prose; everything else should be traceable,
sentence by sentence, to the article. If you cannot point to the source sentence, it does not ship.

Then run the **QC checklist** in §5. Then read the whole spoken track **aloud** in Gordon's voice —
every stumble, every unnatural pause, every line that sounds like a different narrator gets fixed.

### 🔴 Step 9a — VALIDATE `episode.json`'s CARDS THE MOMENT YOU FINISH WRITING IT
**(Jodie, 5 Aug 2026. Not optional, and not a thing to remember — it is a step.)**

> **Run `author_cards.validate()` and `author_cards.check_trace()` over every authored
> card BEFORE the ticket goes to the Words Gate — before anything is approved, before a
> single credit moves.**

```python
import author_cards as ac                     # skills/pp-episode-production/scripts
blk = {}
article = ac.norm(open(CAPTURE, encoding="utf-8").read())
for c in epj["cards"]:
    if c.get("block") == "bespoke":
        continue
    blk.setdefault(c["block"], ac.load_block(c["block"]))
    ac.validate(c, blk[c["block"]])           # schema: keys, lists, enums
    print(ac.check_trace(c, article))         # every figure -> its source sentence
    # and by hand: job in ac.JOBS, block in ac.JOB_BLOCKS[job],
    # and relates_to present when job == "relate" on a list block
```

**WHY IT IS A STEP AND NOT ADVICE — EP16, 5 Aug 2026.** The card definitions were written
from memory of the vocabulary and carried **twenty schema and job faults**, with
**twenty-six trace gaps behind them**. `author_cards.py` caught every one, precisely,
naming card, key and allowed values — **at `cards_render`, eight steps in**: after the
render gate opened, after the credit check, after seven b-roll clips and two cover heroes
were generated and paid for, and after Jodie had picked a cover.

**The validator already existed. It simply ran too late.** One command at authoring time
would have caught all of it, for nothing.

⚠️ **AND WHAT TWENTY FAULTS IN A FILE THE AUTHOR JUST WROTE ACTUALLY MEANS:** the card
vocabulary is **large, closed, and easy to get wrong from memory** — four jobs, a
job→block map, per-block required/optional/list schemas, enum fields, and "every declared
key must be PRESENT, `null` if empty". **That is not an argument for trying harder. It is
the argument for the check running early.**

📌 **Fix against the CODE, never against the flag text.** `validate()` raises on the FIRST
fault in a card and the job checks only run for cards that get past it, so a halt names
what it happened to reach. On EP16 the flag named eight cards; twelve were wrong.

*(EP17 item 1 moves this into `preflight_episode_json` so the engine does it at
`audit_inputs`. Until then it is yours to run, and the fixture that proves it is
`engine/testdata/ep16-cards-BEFORE-FIX.episode.json`.)*

---

## 4. THE CRAFT (reference)

### 4A — Hooks, loops & retention (applied in the seams, within fidelity)
- **Earn the first 30 seconds.** No logos, no "welcome back". Open on the article's most curious
  point — a **specific question Dave already has**, a **misconception to correct**, a **concrete
  number**, or the **promise of the payoff**. (EP09 opened on the three-track puzzle — that's the
  shape.)
- **Open a loop, don't close it.** End the opening with a question you answer later.
- ✍️ **CREDIT THE AUTHOR THE PAGE NAMES, IN THE OPENING LINE** (Jodie, 28 Jul 2026 —
  full rule in `PP-STANDARDS.md` §AUTHOR CREDIT). If the source page names an author,
  Gordon says their name in the opening; if it names nobody, the episode carries no
  byline. **Written as a rule because of a six-part series whose parts have DIFFERENT
  authors** — decide it once, not six times, and never inherit a sibling article's
  byline. Where an article is a two-hander, credit both voices; that is reproduction,
  not embellishment.
- **Build the body from Setup → Tension → Payoff loops** (~3–5 across the episode) and **overlap
  them** — open the next before fully closing the current ("that handles speed — but speed's useless
  without the second factor…"). Never leave a clean exit point.
- **Signpost.** Tell Dave where he is and what's coming; number points out loud.
- **Simple → advanced.** Plain-English first (so nobody's lost early), nuance layered on for the keen.
- **Re-hook at ~60–70%** to catch the late-video dip. A fresh tension, a named controversy, or a
  new evidence payoff all count (EP09 used the Plante & Scott turn) — a literal "coming up" teaser
  is not required, and usually isn't Gordon.
- **Dual-code numbers.** Show the figure on screen **and** speak its *meaning* ("forty-three per
  cent — nearly one in two"), not just the digits. (See §4G.)
- All of the above lives in the **seams and presentation** — the article's facts and order stay put.

### 4B — Numbers, dates, odds & symbols for TTS (spell what you want said)
The voice engine *guesses* and often guesses wrong on exactly the content we use most. **Write the
words you want to hear.** Never leave shorthand in the spoken track.

| You mean | DON'T write | DO write |
|---|---|---|
| Year | `2026` | twenty twenty-six |
| Decimal time | `70.3s` | seventy point three seconds |
| Distance | `1200m` | twelve hundred metres |
| Percent | `43%` | forty-three per cent |
| Odds (fraction) | `7/2`, `9/4` | seven to two, nine to four |
| Odds (each-way line) | `7/1` | seven to one |
| Range | `5-10` | five to ten (a hyphen may be read "minus") |
| Money/tote price | `$3.40` | three dollars forty (or "three-forty") |
| Date | `01/02/2026` | the first of February, twenty twenty-six |
| Decade | `1990s` | the nineties |
| Ordinal | `2nd` | second |
| Group/Race codes | `G1`, `R4` | Group One, Race four |
| Symbols | `%  &  +  =  £` | per cent, and, plus, equals, pounds |
| Abbrev. | `approx.` `e.g.` `etc.` | approximately, for example, and so on |

> ## 🔴 KEEP ODDS AND PRICES IN THE ARTICLE'S OWN FORM. NEVER CONVERT THEM.
> **(Jodie, 9 Aug 2026 — it cost EP19 all three drafting attempts.)**
> The table above is about how to SAY a figure. This is about which figure exists at all.
>
> | the article says | ✅ say | ❌ never |
> |---|---|---|
> | `2/1` | *"two to one"* | *"three dollars"*, *"$3.00"* |
> | `4/1` | *"four to one"* | *"five dollars"* |
> | `$2 to $3` | *"two dollars to three dollars"* | *"2/1 to 1/2"*, *"1.75 to 3.25"* |
>
> **A conversion INVENTS A FIGURE THE ARTICLE NEVER STATES**, and the fidelity gate is
> right to reject it — the same family as inventing data, because that is what it is.
> Fractional and decimal odds are two different notations for the same idea, and the
> moment you translate you are asserting an arithmetic the author did not print.
>
> **What it cost:** EP19's writer turned the article's `2/1`–`6/1` range into *"one
> dollar seventy five to three dollars twenty five"* on all three attempts, the gate
> rejected all three, the bound exhausted, and no script was written. **The gate never
> wavered and it was never wrong.**
>
> ⚠️ **AND IT IS NOT A ROUNDING QUESTION.** The note below permits rounding *within* a
> figure the article states. This forbids restating a figure in units the article never
> used, however exact your arithmetic. **If a decimal price would genuinely help Dave,
> the article has to say it — otherwise it does not go in Gordon's mouth.**

Rounding note: it's fine to **round in speech** for flow ("seventy-point-seven") while the **card
shows the precise figure** ("70.66") — that's intentional, not an error; just be consistent
(the spoken value must round *to* the card value).

#### 🔊 THE PRONUNCIATION LEXICON — words the voice says wrong, and the spelling that fixes them
**The mechanism is ORTHOGRAPHIC, not SSML.** The HeyGen template is handed plain text and there
is no markup layer in this pipeline, so the only lever is *how the word is spelled in the spoken
track*. Write the spelling that produces the sound.

| Word | Say it like | ❌ in the spoken track | ✅ in the spoken track |
|---|---|---|---|
| favourites (short form) | **rhymes with "craves"** — long *a* | `favs`, `fav` | **`faves`**, **`fave`** |

**`favs` / `fave` — Jodie, 8 Aug 2026, from EP18 as shipped.** Gordon said *"favs"* with a SHORT
*a* early in the episode and a LONG *a* later — **the same word, two ways, in one video**, which
is worse than either. Spelled `faves`, the engine lands the long *a* every time.

> ### ⚠️ THE SPOKEN TRACK ONLY. ON-SCREEN TEXT KEEPS THE ARTICLE'S SPELLING.
> Mr Money writes *"favs"* and the cards quote him, so **card content, trace sentences, the e-book
> body and the capture are untouched** — they are read by eyes, not by the voice engine. Changing
> them would put the script out of step with the source for no gain.
> 📌 **Consequence to expect at the fidelity gate:** the spoken track will now differ from the
> capture by this one spelling. That is a DELIBERATE divergence of the same family as spelling
> `43%` as *"forty-three per cent"* — the whole point of this section — and it is not a fidelity
> fault. If the gate ever starts reporting it, the gate is what needs the exemption, not the word.

**Adding to this table:** a word earns a row when a HUMAN HAS HEARD IT SAID WRONG in a finished
episode. Do not populate it with guesses about what a voice engine might mispronounce — an
unverified row is a change to every future script on no evidence.

### 4C — Writing that sounds human, not AI-slop
Gordon is already an AI avatar, so the writing must over-index on warmth and humanity.

**AVOID (the AI fingerprint):**
- Cliché words: *delve, dive in, unpack, navigate the landscape, in today's fast-paced world, when
  it comes to, unlock, unleash, elevate, harness the power of, game-changer, realm, tapestry,
  testament to, plays a crucial role, it's worth noting, needless to say.*
- Empty transitions: *Moreover, Furthermore, Additionally, In conclusion, Ultimately, That said,
  It's important to note that.*
- Hedging mush: *can help to, may potentially, tends to, in many cases, generally speaking.* (An
  expert states things.)
- The over-balanced *"not only… but also"* pile-up; triad overload ("faster, smarter, better");
  list-y sameness where every sentence is the same length.
- Hollow superlatives: *incredibly powerful, truly remarkable, seamless, robust, world-class.*
- **Em-dash overuse** — a strong AI tell. Dashes are great but ration them: a paired parenthetical
  (— like this —) counts as ONE use; budget **≤2 uses per paragraph**, and rework any paragraph
  that hits three.
- Fake enthusiasm: "Great question!", "Buckle up!", exclamation spam.

**PURSUE (human warmth):**
- **Specificity** — real races, tracks, prices, exact numbers.
- **A point of view** — Gordon takes sides ("I don't back odds-on favourites, full stop").
- **Direct address** to Dave; **rhythm through contrast** (long sentence, then a short one); **plain
  concrete verbs** (back, drift, firm, dodge, pounce); **deliberate fragments** ("Every time.");
  **conversational openers** ("Now,", "Here's the thing,", "But,").
- **Warmth through generosity** — answer the doubt before Dave voices it.

**Sentence craft for the ear:** write for the breath (≈8–20 words as the backbone); **vary length
deliberately**; front-load the point; one idea per sentence; break where a person would pause to
think. Punctuation is timing: comma = short breath; em dash = a beat before a reveal (sparingly);
ellipsis = a weightier hanging pause; full stop = finality; question mark = warmth + a rising,
engaging pitch (use real questions — "Sound familiar?").

**Homographs** (the biggest accuracy risk) — rephrase to force the meaning: *lead/led, read (reed/
red), live ("a live chance"), record, present, bow, minute.* Avoid tongue-twisters and stacked
sibilants.

### 4D — Bringing craft and fidelity together (the judgement call)
The article gives you **substance, order and advice** (fixed). You add **framing, rhythm,
signposting, presentation** (free). If a retention trick would require changing what the article
says or the order it says it in — **don't**. Where the article already hooks and loops well (most
do), amplify it in the seams rather than manufacturing your own.

### 4E — The midroll like/subscribe invitation (standing rule)
ONE gentle invitation, in the **MIDDLE** (~45–55%), on a beat boundary, Gordon on camera (MCU),
once only. It is the outro voice — warm, plain, wry, Australian. **No hype.** Tie the ask to the
listener's benefit and to helping *others* find it, not to "help me grow".

- **Fixed shape:** soft value hook (**naming the video**) → the ask (a like helps others find it;
  subscribe) → a light wry nod → return to content ("Right — where were we.").
- 🔒 **NAME THE VIDEO AT EVERY ASK (Jodie, 28 Jul 2026).** Wherever Gordon asks something of the
  viewer — like, subscribe, get the e-book — say **"this video"**, never a bare "this". Clarity
  drives action. **Narration is exempt**: the opening framing line stays as written, because
  "this time" against "last time" is doing different work there. Binds §4E here and §4F item 2.
- 🔒 **No cadence in the midroll or the chip (Jodie, 11 Nov 2026)** — see `docs/midroll-line-pool.md`.
- 🔒 **DO NOT WRITE THIS LINE. TAKE IT FROM THE POOL (Jodie, 28 Jul 2026).**
  **SUPERSEDES the old rule** — *"VARY the wording every episode… never reuse verbatim… also vary
  the 'noise out there' line"* — **which is retired. Do not restore it.**
  Ten pre-approved lines, `L0`…`L9`, in `docs/midroll-line-pool.md`. **Every episode, horse
  (PP-EP) and greyhound (PP-GH), takes THE LINE UNUSED LONGEST** (Jodie, 9 Nov 2026 — it
  replaced `L[N mod 10]`). **Do not work it out yourself:** the engine tells you the line id in
  the commission prompt (from `render_ready.pool_line_unused_longest()`), and by hand you run that
  function. The pool wraps and never exhausts. Copy the line verbatim,
  record `build.midroll.line_id` in `episode.json`, add the registry row. **Never paraphrase, never
  "improve", never write an eleventh.** QC hard-fails a verbatim repeat within the previous NINE
  episodes (nine, not ten — see `PP-STANDARDS.md` §END SEQUENCE item 4).
- **On screen:** its own `cta-midroll` beat; a **restrained lower-third** on the charcoal dark-chip
  — a small thumbs-up (like) **and** a Subscribe icon, orange accent, gentle fade. The chip must be
  **composited** (not just rendered) and the icons **present and visible**, with **≥ 6 seconds of
  full visibility** (fades on top of that — a 5s chip with 0.4s fades is under the bar; EP09
  shipped 5.0s, so stretch the chip from EP10 on). No loud animated YouTube buttons.

### 4F — The standing OUTRO (verbatim structure, every episode)
After the last article line, before the end card, in order:
1. **Short warm wind-down** of the topic (1–2 lines) — *the only part that changes per episode.*
2. **Point to the FREE E-BOOK** — soft, "the link's just below **this video**," frame it as
   *continuing to help* (see §4J). No hype. **"this video", never a bare "this"** — this is an ASK,
   so §4E's *name the video at every ask* rule binds it (Jodie, 28 Jul 2026). This line already
   complied; the marker is here so it is not softened later.
3. 🔒 **Responsible-gambling line — MANDATORY AND WORD-FOR-WORD LOCKED:** "And remember — never bet
   more than you can afford to lose." **NOT part of the sign-off; never varied.** It is a
   responsibility line, not furniture — the licence to re-voice the sign-off below must not creep
   into it by association.
4. **Warm sign-off — A PATTERN, NOT A FIXED SENTENCE (Jodie, 27 Jul 2026).** *"I am happy for
   Gordon's sign off to be slightly different each time but very similar to what has been done so
   far. Either or a variation are fine."* Hit the shape, reword the words: warm, brief, spoken to
   one person · a **closing marker** ("That's me for now" / "That's me for this week" / a close
   variation) · **look after yourself** · a **nod to their form study or their punting** ·
   **see you soon**. Never a promise about winning, never urgency. (Never "Good punting"; no
   "it's just a game".) **Reword every episode; never repeat a previous episode's sign-off
   verbatim.** *(Corrected 28 Jul 2026: this used to say "same principle as the midroll
   invitation in §4E". It no longer is — the midroll is now a FIXED POOL that is never
   reworded. The sign-off stays a re-voiced pattern. Do not collapse the two.)*

Same avatar/voice/background; numbers as words. Line 1 (wind-down) and line 4 (sign-off) change
per episode; lines 2 and 3 hold.

### 4G — Motion cards (only where a picture adds something)
🔴 **REPLACED 24 Dec 2026 (Jodie, after EP65).** This section used to say every fact and number gets
a card. That is a quota, and it produced cards that were Gordon's sentence in a box. **Read
`.claude/skills/pp-motion-graphics/SKILL.md` before speccing a card; it is the authority.**
- **The one test: could Dave get the point with the sound off?** If not, there is no card there.
  A number that is only a number stays in Gordon's mouth, on b-roll, or in the e-book.
- **One RELATIONSHIP per card, drawn** — bigger than, wider than, past the line, one in how many.
  Two relationships → two cards, or drop one.
- **The headline is the TAKEAWAY, in our own words** ("Low numbers turn up more"), not a topic and
  not a phrase lifted from the article. Every figure and qualifier on the card still traces.
- **One large orange payoff.** Everything else is white or grey.
- **Never a chopped-up sentence.** No card carries words Gordon is saying.
- **Reach for a picture block first** — the blocks marked `look: picture` (columns, tracks, places,
  divide, scale, pour, formlines, gauge, stakes, swapslots, tilefield, coins, standout, combos, areas, podium, sum, fills, trade, gatefill, anchors, payshape, hits, runs, pricesteps, factors). They fill the frame,
  and their lengths, counts and positions are worked out from the traced figure.
- **Every finished card is LOOKED AT before the final render (EP66 on).** The engine does it itself
  (`engine/card_review.py`, 28 Dec 2026): sizes and empty space are measured, a fresh session reads
  each picture cold, another compares it with the script, and a card that fails is remade. **Write
  cards that pass first time:** main numbers 90px or more, any other number 42px or more, no empty
  block over 22% of the frame, every number says what it is a number OF, and a card at least every
  two minutes.
- **Dual-code:** show the figure, speak its *meaning*; **animate** the reveal (count up, grow a bar,
  fill a track) rather than a static slide; reveal complex data step-by-step in sync with narration.
- **Form:** a **MIX** of full-screen and Panel-Push (Gordon glides aside, graphic in the freed third;
  never overlap him). Not every card full-screen.
- **Timing/sync (standing rule, from EP09):** a card must **ENTER on (or just after) the moment
  Gordon says its matching line — never before — and HOLD long enough to read comfortably.** Drive
  it off the master's word-level timings (WhisperX/shot-map). Don't let a card overrun a b-roll cut.
- **E-book duality:** every card must also read as a clean **still**; the writer picks which stills
  become e-book figures (`figure N = card CXX`, rendered from the card HTML, not Higgsfield). Most
  cards should make the cut — skipping one is a deliberate choice, noted in the spec, never an
  oversight.
- A card spec carries: `card id` · beat · Anton headline · eyebrow · payoff figure(s) · the animation
  (what moves, order, timing) · full-screen or Panel-Push · the print/e-book note.

#### 🔒 THE CARD'S CONTENT GOES IN `content{}`, NOT ONLY IN PROSE (28 July 2026)
**The engine now AUTHORS the card pages from `episode.json`.** Before this, a card's real
content lived only as English prose in `detail`, nothing could build a page from it, and an
episode with no card pages halted asking a browser operator to write HTML. So every card you
spec must also carry, per `docs/PP-EPISODE-JSON-SPEC.md` §v2:

- **`block`** — which body template renders it, or `"bespoke"` if it is hand-authored.
  `bespoke` is first-class and expected 2-3 times an episode; **say why in `detail`.**
- **`content{}`** — the actual strings, one key per slot the block declares. **Every declared
  key must be present.** Write explicit `null` for a slot that is deliberately empty; a
  MISSING key halts the build, because `null` records a decision and absence records nothing.
- **`trace{}`** — for any value carrying a figure, the **verbatim source sentence**. The build
  checks the sentence is really in the article AND that the number you are putting on screen
  is really in that sentence.
- **`page`** — the filename in `overlay/export/`.

**Write these AS YOU SPEC THE CARD, not afterwards.** `detail` stays exactly as it is: it is
the human-readable spec and the audit trail. `content{}` is the same card said in a way a
machine can build without guessing.

**Why the trace field is not paperwork:** EP11's C7 put "2nd Juggler" and "3rd Brave Warrior"
on screen. The article names the four beaten horses and never gives a placing for any of them
— the placings were inferred from listing order and asserted as fact. Every automated check
passed; it shipped into the video and e-book figure 7. `trace{}` is where §9's *"if you cannot
point to the source sentence, it does not ship"* finally became something a machine enforces.

### 4H — B-roll (MORE cuts; no numbers in view, everyone dressed)
- 🐎 **PLAN CLIPS THAT CAN'T SHOW A NUMBER (A45; single presenter, from EP73):** head on, from behind, looking
  straight down from high above, hooves, faces, stables, silks with no saddlecloth in view. Each must still match its
  line. No two clips in an episode are the same kind of scene (A42). The craft is in the `pp-broll-brief` skill;
  `docs/PP-RULINGS.md` wins.
- **Standing rule:** enough b-roll that **no talking-head stretch runs uncovered (no card, no
  b-roll) for more than ~40 seconds** — every clip matched to the exact line. (EP09's longest bare
  stretch, B12–B13, sat right on this line.)
- **Prompt shape:** subject + action → setting ("lush green turf racecourse") → crowd truth (~50% in
  hats incl. Akubra/fedora; the Australian ethnic mix ≈ 75% white / 9% Asian / 9% Middle-Eastern /
  5% Black; wide ages) → mood (photoreal, cinematic, natural light) → negatives (no dirt, no US
  signage, no repeated framing).
- 🐎 **THE FIELD RUNS ON ONE SIDE OF THE RAIL — SAY WHICH SIDE (ruling A21, Hugh, 14 Aug 2026;
  EP24 onward).** EP23 shipped with horses on **both sides** of the running rail. Five of its six
  racing prompts NAMED the rail and not one said which side the horses go, so the model drew the
  rail as scenery and filled both sides. **Every galloping / field / raceday shot states:**
  > *"The whole field runs on ONE side of a single white running rail — the rail is the inside
  > boundary of the track, open green turf infield beyond it, no horses on the far side; on a bend
  > the rail curves with the track and the field stays outside it."*
  ⚠️ *"Open green turf infield beyond it"* is the clause doing the work — a negation cannot be
  drawn, so give the far side a job or the model fills it with the subject.
  ⚠️ **Never send *"dead straight and perfectly level"* into a bend shot** — EP23 did it twice.
  🔒 **The engine checks this before spending a credit** (`engine/broll_prompt_rules.py`), so a
  prompt missing these lines halts rather than generating. Full wording and reasoning:
  `docs/broll-registry.md` §5 and the Australian racing spec block under it.
- 🔴 **THE 20 SEP RULES AND THE HEADGEAR RULING (Jodie, 5 Oct 2026) — these REPLACE the old
  "horses must be MOUNTED, riders up" line, which produced a racing crouch on walking horses.**
  The words live once, in `engine/broll_prompt_rules.commission_brief()`, which the episode.json
  commission is handed; the checker in the same file is the backstop. In short: **four horses or
  people at most** (never "a field"); **a walking or parading horse is riderless and led**, and a
  jockey appears only at a gallop or canter; **the rail stands behind the horses**; **plain
  saddlecloths, no numbers**; and **each jockey wears a modern hard-shell racing helmet with a smooth satin cover in the same colour as his silks, a small stiff peak at the front, a black chin strap, ears uncovered, goggles resting on the front of the helmet above the peak** (A55; never "skull cap", "silk cap", "safety
  helmet" or "no peak"). Light: golden hour outdoors, never grey — *"Low late-afternoon sun, rich warm golden-hour light, a clear warm sky glowing from gold at the horizon to clean blue above, crisp true colours, generously exposed"* (Jodie, 30 Dec 2026, A54) — and
  window and lamp light indoors. **Real racing places with people around** (A56), and **no starting barriers in a
  clip or a cover** (A50, A57).
- **Everyone fully and appropriately dressed; no AI anatomy/artifact weirdness** (no rider-detached
  horses, no object-through-body, no extra/missing/fused limbs). "Invisible at speed" is **not** the
  bar — these get caught and rejected. (Engine exports a 6-up contact sheet for a human glance.)
- **Turf only** (models default to US dirt — say "lush green turf" every time). **No clip repeats**
  within or across episodes — check `docs/broll-registry.md`, log new clips.

### 4I — Tables & dense data
- **Gordon never reads a table aloud.** The spoken track states the ONE takeaway and points to it;
  the numbers live on the card.
- The **video card is not the raw table** — distil to the single idea (pick the rows that prove it,
  colour-code the two sides, animate the eye to the payoff). **Name the takeaway** (EP07's value
  table → "The 7/1 Line").
- **If the full data matters, the E-BOOK figure carries it** — print can be dense. Same card HTML,
  two variants (distilled/animated video; full/static print).
- In the e-book, **keep every table with its heading on the same page** (no orphaned headings).
- **Verify the numbers first** (see Step 8). Insufficient-data cells render as a dash — never the
  word "verify" — in any published build.

### 4J — The e-book CTA (warm, never pushy)
Promote the free e-book as **you continuing to help**, not a transaction — "I couldn't fit
everything into one video, so I wrote the rest down for you." Lead with the **outcome/relief** (what
it lets Dave *do* or stop worrying about), not features (pages/chapters). Give it **one clear
promise.** If an email is needed, say so plainly with an easy out. Deliver the video's payoff first,
then offer the guide as the natural next step. Use **Link → Gap → Promise**: reference what he just
learned → open a small new question → promise what the guide/next step delivers.

#### 🔒 THE EARLY MENTION — every episode names the guide near the top, and the card follows
**(Jodie, 8 Aug 2026, from EP18.) TWO mentions per episode, and they do different jobs.**

| | where | what it does |
|---|---|---|
| **the early mention** | in the opening, once the hook has landed and before the article proper starts | tells Dave the figures exist in full so he can *follow along*, not just be sold to at the end |
| the closing CTA | after the payoff (above) | the natural next step |

**Write the early one as a genuine aside, not an ad break** — Gordon interrupting himself
to be useful. EP18's, as a shape to hit and not a sentence to copy:
> *"One quick thing before we dig in: there's a free companion guide to go with this,
> with [the author]'s full set of figures for [what they cover]. The link's in the
> description below — grab it and you can follow along as we go."*

**AND THE PICTURE GOES WITH IT.** The same marketing card the end uses — the one carrying
the e-book's first page — is held over this line for a few seconds. In `episode.json`:

```json
"early_cta": {
  "clip":   "end-card-template.mp4",
  "anchor": "One quick thing before we dig in",
  "at":     null,
  "dur":    6.0,
  "fade":   0.3
}
```

> ### 🔴 `at` IS NULL AT SCRIPT TIME AND MUST STAY NULL. `anchor` IS WHAT YOU WRITE.
> `derive_card_timings.py` finds the anchor in the forced-aligned SRT and computes `at`
> — **the card FOLLOWS the spoken mention by 1.0s**, exactly as the midroll chip follows
> the ask. **A typed timestamp is the EP15 `midroll.at = 235.0` fault waiting to happen:**
> right on the day it was written, stale at the next re-render, and unre-checkable by
> anyone. EP18's first attempt typed `48.6` and was wrong twice — wrong number *and* the
> wrong clock.
> **`anchor` must be the opening words of the mention, VERBATIM from the spoken track**,
> long enough to be unique. If it is missing or cannot be found, the build says so and
> refuses to guess — it does not quietly drop the card (A4).
> 📌 **Times in `episode.json` are PRESENTER-CLOCK throughout.** The assembler adds
> `title_head` in one place. See [[two-clocks-presenter-and-final]] / `PP-STANDARDS` §3a.

### 4K — The e-book ARTICLE BODY (write it HERE, at script time) — 28 July 2026

**The e-book's shell, layout, cover and figures are all AUTHORED by the engine from
the standing template. The article BODY is not, and never will be** — reproducing
`firstup` as one word and lower-case `joie Denise` is §0a *deliberate
non-normalisation*, and any automatic markup pass silently tidies exactly that.

**So you write it, at script time, into `<episode>/ebook/body.html`.** Not later, not
at build time. You have the article open, you are already doing the fidelity work for
the spoken track, and this is the same work with the tidying switched OFF.

**Write the ARTICLE BODY ONLY.** No `<html>`, no `<style>`, no page setup, no cover,
no marketing page, no warranty page — every one of those is standing furniture copied
byte-identical from `assets/ebook-template.html`, and a second copy in the body makes
the book print the page twice with the unapproved copy second.

Use the class vocabulary, which is the one PP-STANDARDS §E-book names and the one the
build enforces: `.kicker` · `h1.section` · `.lead` · `.byline` · `h2.rule` ·
`blockquote` / `.pullquote` · `.note` · `img.illus` (+ `.portrait`) · `div.pagebreak` ·
`div.avoid`. **A bare `<p>` means "this is the article's own prose"** — that is the
element the fidelity check reads, so do not put your own writing in one.

Figures are `<img class="illus" src="figure-N.png" alt="…">`, numbered to match
`episode.json → figures[]`. They are the print renders of the motion cards — one
design, two uses — so you place them and write their alt text, and never author
separate illustration art.

#### 🔒 THE BODY IS GATED BY A MACHINE, NOT BY A HUMAN READ (Jodie, 28 July 2026)

`author_ebook.py` hard-fails unless **every bare `<p>` is a character-for-character
reproduction of a paragraph of the source article**, in order, after the departures
you declare in `episode.json → ebook.departures`. It folds nothing — not case, not
quotes, not dashes, not punctuation.

So two things are required of you in `episode.json`:

- **`ebook.departures[]`** — names from a fixed vocabulary. Today there is one:
  `spaced-hyphen-em-dash`. Write `[]` if you changed nothing at all. **There is no
  "normalise" departure**, so a tidy you feel like making is not expressible: either
  it is one of the named print departures or it does not happen.
- **`ebook.omit_paragraphs[]`** — any article paragraph the body does not reproduce,
  **quoted verbatim**. Usually one entry: the article's own headline line, which
  becomes the `h1.section` heading. You do not get to drop a paragraph silently.
  **From EP73 the PRINTED heading is the board's title (A36), typing slips are fixed (A37), and broken sentences are
  joined and the "NEXT MONTH" line left out (A47). The engine does all of that on the printed page and lists it. You
  still copy the article exactly as it stands.**

**Why this is a machine check and not a "read this" flag.** The alternative was to
halt the build and ask a person to compare twenty paragraphs word by word — what
humans are worst at and machines are best at. **EP11's `firstup` was normalised to
`first-up`, DISCLOSED in the build report, and still got past human review.** And the
human check has not gone anywhere: the finished e-book is already one of the four
approvals, so a mid-build read would be a second gate on the same document — which
breaks *"a gate is only worth having if the thing behind it is worth stopping an
episode for"*.

**Practically, this makes your job easier, not harder:** copy the paragraphs across
and resist every instinct to improve them. If the check fires it tells you the exact
word, e.g. *"the body says 'first-up?' where the article says 'firstup?'"*.

---

## 5. QC / SELF-REVIEW CHECKLIST (run before hand-off)

**Fidelity & content**
- [ ] **Words lifted, not rewritten** — spot-check 3–4 beats against the source article: same
      sentences/phrasing, lightly tidied only. If it reads as a paraphrase in our own words, pull
      it back to the article's wording. Only the opening line, transitions, midroll and outro are
      original.
- [ ] Article's facts, advice and order kept faithfully; nothing invented or reordered.
- [ ] Any quotes attributed ("As … says") — pass if the article has none.
- [ ] One idea per beat; beat count sized to the article (~14–24 typical, never padded to a target).
- [ ] **`ebook/body.html` written** (§4K), with `ebook.departures[]` and
      `ebook.omit_paragraphs[]` in `episode.json`. **Prove it rather than believe it:**
      run `python author_ebook.py docs/episode.json ebook --check-only`. It is the same
      gate the build runs, and it will not be kinder later.

**Packaging (Words Gate)**
- [ ] Eyebrow = HOW TO WIN AT HORSE RACING; hook 3–5 words complementing the title; byline explains
      the hook; YouTube title ends with "| How to Win at Horse Racing", or, on a series episode from EP73,
      with Hugh's search words (Step 2, A40); e-book title set. All in
      `episode.json` verbatim, spellchecked; the draft's packaging block matches `episode.json`
      (no stale words after a change).

**Spoken track (TTS)**
- [ ] Every number/date/time/price/odd spelled as words; symbols & abbreviations expanded.
- [ ] Homographs de-risked; no tongue-twisters/sibilant stacks.
- [ ] ~6–7s head + ~3s tail requested in the render/build and verified on the master (the `.txt`
      holds no silence).

**Voice / anti-slop**
- [ ] No slop words/transitions/hedging; em dashes rationed (a pair counts once; ≤2 uses/para);
      sentence lengths varied; spoken *to* Dave; Gordon's fixed voice throughout; read aloud and
      de-stumbled.

**Seams**
- [ ] Opening hooks + opens a loop; transitions bridge beats; re-hook near 60–70% (fresh tension,
      controversy or evidence payoff all count — no literal teaser required).
- [ ] Midroll: fixed shape, **line copied verbatim from the pool (the line unused longest) — never written**,
      `build.midroll.line_id` recorded, registry row added, "this video" not a bare "this",
      ~45–55%, icons specified with ≥6s full visibility.
- [ ] Outro: standing structure verbatim (only wind-down changes); responsible-gambling line present;
      "see you soon" sign-off.

**Visuals**
- [ ] Every card passes the sound-off test (§4G): one relationship, a takeaway headline, one orange
      payoff, no sentence of Gordon's. No card exists only because there was a number; cards
      enter on-cue and hold long enough; mix of full-screen + Panel-Push; each card works as a
      still; e-book figure picks are deliberate.
- [ ] No talking-head stretch runs uncovered (no card, no b-roll) beyond ~40s; every clip matched
      to its line; no angle that could show a saddlecloth number (A45); everyone dressed; turf; no repeats.
- [ ] Tables: not read aloud; distilled on card; full set in e-book with headings kept together.

**Numbers**
- [ ] Numbers list compiled; source tables reproduced exactly; arithmetic checked; flagged for the
      human tick. No unverified number narrated or animated; no "verify" markers in a publish build.

---

## 6. HARD "NEVER" LIST
Never rewrite the article's advice or add facts · never hype/promises/guarantees · never "tax"
framing · never ElevenLabs (US accent) · never leave numerals/symbols in the spoken track · never
"smash that like button" / "Good punting" / "it's just a game" · never repeat a b-roll clip (within
or across episodes) · never dirt/sand tracks · never a galloping horse with no rider, or undressed people · never a
card that overlaps Gordon or overruns a b-roll · never narrate a broken/unverified number · never a
"verify" marker in a published e-book · never build assets before the packaging is approved at the
Words Gate.

---

## Where this skill sits (no overlap with the others)
This is the **create-brain / script-writing** step. It works *with*, and defers to, the existing PP skills:
- **`pp-episode-pipeline`** — the master end-to-end workflow. This skill is the "write the script & packaging" stage *within* it.
- **`pp-my-audience-avatar`** — the definition of Dave. Use it for the audience; this skill does not re-define him.
- **`pp-signature-concept-finder`** — run on the article at Step 2 to find the ownable concept/hook.
- **`pp-episode-production`** — the build skill (render, ffmpeg, e-book, thumbnail). This skill decides *what is said & shown*; that one *builds* it.

*Base standards: `docs/PP-STANDARDS.md`, `PP-midroll-invitation-standard`, `PP-episode-outro-standard`.
Keep this skill in `.claude/skills/pp-episode-script/SKILL.md` so Claude Code reads it whenever it writes an episode.*
