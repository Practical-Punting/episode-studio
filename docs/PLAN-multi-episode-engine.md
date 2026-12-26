# PLAN — one engine that juggles several episodes

*Written 23 Nov 2026 by Claude Code. **PLAN ONLY — nothing built, nothing changed on the rail or in
the engine.** Waiting for Jodie's yes.*

## In plain words (what changes for Jodie on the board)

1. Put three episodes on the board and all three get their scripts written straight away, so the
   script approvals arrive together instead of one per finished video.
2. While one episode waits on you (a title card look, a listen, a cover pick) or waits on HeyGen,
   the engine gets on with the others. Nothing waits behind your approvals any more.
3. A strip at the top of the board says **"Waiting on you"** and lists each episode with what it
   needs and how long it has been waiting, oldest first. Each card also says what the machine is
   doing for it right now.
4. Two-person episodes stop needing `/two-way` typed in Claude Code, and their cards stay current,
   including after publishing.
5. Nothing else moves: every gate is still yours, HeyGen still renders only when you start it, and
   Higgsfield stays at 110 credits per episode.

---

## 1. The machine — measured 23 Nov 2026, not quoted

| | measured | what the docs said |
|---|---|---|
| Machine | Lenovo 83UG, "JODIE-LENOVO", Windows 11 | — |
| RAM | **31.5 GB total**, 17.3 GB free at idle (Chrome + Claude desktop open) | 8 GB (Atlas, skills); 16 GB (the brief) |
| CPU | **Intel Core Ultra 7 355 — 8 cores, 8 threads** (no hyper-threading), base 2.3 GHz, one socket | "one CPU" |
| GPU | Intel integrated graphics (no NVENC) | — |
| Disk | C: 329 GB free of 952 | — |
| Power plan | Balanced | — |

**Inspirational Women is not on this machine.** No IW repo under `C:\Users\jlral\repos` (only
`episode-studio` and `pp-videos-docs`). The shared render-lock folder
(`%LOCALAPPDATA%\equest-render`) exists and is empty. `C:\IW` was last written 7 Aug 2026. The IW
memory files on this machine were last written 16 Sep 2026. No IW process or scheduled task is
running. (I checked only names and dates. Nothing on the IW side was opened.)

**The heavy-step test.** I re-ran EP62's real assembly pass A (its own filter graph, presenter
master and six b-roll clips, copied to scratch; output to scratch; EP62's folder only read). The
test held the real render lock throughout, so the engine could not start an assembly on top of it.

| run | wall clock | peak RAM per job | CPU busy (avg / max) | free RAM, lowest |
|---|---|---|---|---|
| 1 alone (cool) | **70 s** | 0.80 GB | 62% / 99% | 16.3 GB |
| 1 alone (warm, repeat) | **88 s** | 0.84 GB | 56% / 99% | 16.3 GB |
| **2 at once** | **188 s for both** | 0.80 + 0.83 GB | 56% / 100% | 15.5 GB |

Every output came out the same size (149,003,897 bytes), and every run exited 0.

**What it means:** memory is no longer the limit (two jobs used about 1.6 GB of 31.5 GB). **The
processor is the limit.** Two jobs at once took 188 s, against 140–176 s for the same two one after
the other. Each job also burned more CPU time when they shared the processor (about 370 s each,
against 310 s alone). Running heavy jobs side by side buys nothing on this laptop and costs a
little.

**Recommendation: heavy jobs at once = 1.** It goes in a settings file (§4), so changing it is one
edit. Raise it only if a measurement says so. The likely trigger would be a different kind of heavy
job (Chrome card renders were not measured today).

**render_lock.py stays.** The 30 Aug reason for it (two production lines on the old 8 GB laptop; this one is a Lenovo with 32 GB) no
longer holds here, but it is still the right tool. It is how two PP processes (the engine and a
two-way session) avoid running heavy steps on top of each other. It is a verbatim copy of the IW
module and stays unedited. Its cross-project role is simply dormant on this machine. If the setting
is ever raised to 2, the PP side can use two lock files through the module's existing `path=`
argument, still without editing the module.

---

## 2. Today's flow, and where it blocks

### Single-presenter episodes (`engine/engine.py`, started by the supervisor task)

| # | step | kind | holds the episode while waiting? |
|---|---|---|---|
| 0 | drafting pass: script commission → seated in the script box | LIGHT (writer, 3–5 min) | — runs **only when nothing is claimed** |
| 0 | **Script Gate**: words approved + "I've read the script" | **HUMAN** | not claimed yet |
| 1 | `script_sync` | light | |
| 2 | `render_gate` (offers the render; the board's "I've started it" press) | **HUMAN** (render start) | no — carries on |
| 3 | `audit_inputs` (episode.json + cards commission) | LIGHT (writer, 20–30 min measured) | yes |
| 4 | `credit_check`, `broll_submit`, `covers_ab` | LIGHT (Higgsfield) | |
| 5 | `broll_collect` | LIGHT (polls Higgsfield) | **yes — sleeps in a poll loop** |
| 6 | `cover_pick` | **HUMAN** | **yes — sleeps in a poll loop** |
| 7 | `ebook_cover` | HEAVY (Chrome render) — **takes no lock today** | |
| 8 | `cards_render` + title-card look | HEAVY (Chrome + ffmpeg) — **no lock today**; then a **HUMAN** flag | **yes — `flag_and_wait`** |
| 9 | `heygen_download` (+ trim, alignment) | LIGHT poll; the post-processing is CPU work | **yes — polls every 60 s, forever** |
| 10 | `listen_check` | **HUMAN** flag | **yes — `flag_and_wait`** |
| 11 | `shot_map` | light (~20 s) | |
| 12 | `assemble_passA`, `assemble_passB` (+ e-book PDF, thumbnail, web copies alongside) | **HEAVY — the only steps holding the lock today** | |
| 13 | thumbnail look | **HUMAN** flag | **yes** |
| 14 | `youtube_copy` (commission), `self_qc` | light writer / HEAVY (decodes the film) | |
| 15 | **four approvals**, then **publish** | **HUMAN** | released |

**Where it blocks: the engine runs ONE episode at a time in ONE loop, and every wait sits inside
that loop.** `YARD_MAX = 2` and release-at-gate only cover `awaiting_render` / `awaiting_cover`.
Under the render-first order, episodes almost never park there: the render is started during the
build, so the episode walks into `rendering` and the engine sits polling HeyGen. Every flag (title
card, listen, thumbnail, any fault) and the cover pick hold the engine too. And the drafting pass
only runs when nothing is claimed, so the **next episode's script is not even started until the
current one reaches the four approvals.**

**From the engine log, 18–21 Nov:**
- EP60 parked for approvals at 00:34:06. **EP61's script commission started 7 seconds later**: it
  had waited out EP60's entire build.
- EP61's title-card look: flag up 01:24:53, cleared 05:15:25. **3 h 50 m with the engine doing
  nothing else.**
- EP63's listen check: flag up 10:35:00, cleared 20:00:06. **9 h 25 m with the engine doing nothing
  else.**

That is exactly what Jodie described: *"nothing gets done until that first video is finished."*

### Two-person episodes (`engine/twoway_run.py` via `/two-way`)

- It only runs when Jodie types `/two-way EPnn` in Claude Code. **The board cannot start it.** The
  card literally tells her to type it. This is the 13 Nov complaint.
- It writes the `twoway` stage/gate to the rail **only while it is running.** Between runs the card
  is frozen. **Read from the rail today:** EP57, EP58 and EP59 are `published`, but their `twoway`
  still says "waiting on publishing" / "waiting on the title and thumbnail". This is the 14 Nov
  "the board never updated".
- Given several episodes it does them one after another, each until it stops. Its "session" steps
  (commissions, card pages, e-book body, Higgsfield through `hf_guard`, the fresh-eyes review) need
  a Claude session to carry them out.
- Heavy steps already take the lock (graphics, cut, e-book, masters, words, align, film QC).

---

## 3. The design — one engine, one worker per episode

**Recommended shape:** the engine stays ONE process, started by the supervisor as now. Inside it,
each episode in progress gets **its own worker** (a thread), running the same steps in the same
locked order as today. A worker waiting on Jodie, HeyGen or Higgsfield blocks only itself. **A
separate drafting worker** writes scripts for newly queued episodes at any time, not just when the
engine is idle.

*Why workers, not a rewrite:* every step today is written as "do it, or wait here". Turning each
wait into a "park and come back later" would mean rewriting thousands of lines of tested,
hard-won code. Giving each episode its own worker keeps every step exactly as it is, and the
engine still juggles: whichever worker can move, moves.

### How the next step is picked

Each worker always runs its own episode's next step in the locked order. The only contention is
over shared resources, and those are handed out by three **slots**:

| slot | default | why |
|---|---|---|
| **heavy** | **1** (measured, §1) | assembly A/B, cards render, e-book cover, e-book PDF, thumbnail, self-QC, speech checks. **All of them, not just assembly.** |
| **higgsfield** | **1, fixed** | `hf_guard` counts movement of the SHARED balance, so two episodes generating at once over-count each other (EP57: quoted 88, ledger 113.5/110). One episode's batch at a time. Each episode keeps its own 110 ceiling. |
| **writer** | **2** (GUESS, to measure) | headless commissions come out of Jodie's Max allowance. Two lets the next script be drafted while another episode's cards are commissioned, without three or four writers draining the allowance at once. |

**Who gets a slot when several are waiting:** **finish before you start.** The episode furthest
along goes first, with ties going to the episode that has been waiting longest. So an episode Jodie
has just unblocked never queues behind a brand-new one (the same policy `acquire()` already
follows).

**Episodes in progress at once:** a setting (`episodes_at_once`), replacing `YARD_MAX`. Jodie's
standing ruling is *"run two, then three, then five. Do not build for five and test on one."* So:
build it as a setting, **run live at 2 for one measured batch, then 3**, writing down what came back
per hour at each. Script drafting is **not** limited by this, so all three on the board get their
scripts straight away. Only the building waits for a place.

### The settings file (one home, not hard-coded)

`engine/capacity.json` (committed; the engine re-reads it at each step start, so a change needs no
restart):

```json
{ "heavy_jobs_at_once": 1,
  "episodes_at_once": 2,
  "writers_at_once": 2,
  "_measured": "23 Nov 2026: EP62 pass A 70-88 s alone; 2 at once 188 s for both (slower than serial). 0.8 GB per job of 31.5 GB." }
```

Higgsfield's 1 is **not** in this file. It is a correctness rule tied to how `hf_guard` counts, not
a dial.

### Two-person episodes join the same engine, in two steps

- **Step A (small): the board stops going stale.** On each loop the engine reads, never writes to
  disk, where every open two-way is (`twoway_run.where()`, already pure) and updates its `twoway`
  field when it differs. A published two-way then reads as published. This needs no change to the
  runner.
- **Step B (larger): the engine drives two-ways.** An open two-way row gets a worker like any other
  episode. The runner's **code** steps run as they do now, under the same heavy slot. Its
  **session** steps run as headless commissions, the same mechanism and subscription wallet the
  single engine already uses for scripts and cards, carrying the `/two-way` instructions. Gates
  stop exactly where they stop today. Jodie's answers are still recorded in her words through
  Claude Code (`--verdict`) until the board grows buttons for them, which is not part of this plan.
  ⚠️ Step B is the riskiest part of the plan (see §7). It is ordered last, so Steps 1–5 deliver
  everything for single-presenter episodes even if B needs a rethink.

---

## 4. What the board shows

- **A "Waiting on you" strip** at the top: one row per episode at a gate. It says what the gate is
  ("approve the script", "start Gordon's render", "pick a cover", "look at the title card", "listen
  to the render", "four approvals", or a two-way gate) and how long it has been waiting, oldest
  first. Empty strip = nothing is waiting on you.
- **Each card's stage line says which of four things is true:**
  **Your turn** (and what) · **Working** (the step in plain words) · **Queued for the machine**
  ("waiting for EP61's assembly to finish": a heavy-slot wait, named, never "stuck") · **Waiting
  on HeyGen / Higgsfield**.
- The existing wait-versus-stuck logic (`waiting_on` / `waited_s`, judged on working time) already
  covers a heavy-slot wait. Only the wording changes: "the other production line's render" becomes
  "PP-EPnn's assembly".
- The engine-alive signal becomes one heartbeat per worker, so a dead worker on one episode shows
  on that card and nowhere else.

---

## 5. Starting by itself

- **Single-presenter: already true.** The "PP Episode Studio engine" scheduled task is running now.
  The supervisor starts the engine at logon and every 5 minutes, and the drafting pass picks up a
  newly pasted episode within 25 seconds (`FAST_DRAFT_SECS`). No change needed beyond the
  drafting worker.
- **Two-way: true after Step B.** Pasting with the "two-person" tick is all it takes; the
  supervisor-started engine picks it up. Until then, Step A at least keeps the card current.

---

## 6. Crash and restart — resuming from the rail

Everything the engine needs to resume is already written down per episode, and that does not
change:

- **Rail:** `status`, `claimed_by` + `lease_until`, `needs_look`, `render_started_at`,
  `cover_choice`. **Episode folder:** `build_state` checkpoints (steps done, Higgsfield job ids,
  HeyGen poll state). **Two-way:** files on disk (the runner's done-tests).
- **On start-up, instead of resuming one episode it resumes ALL of its own** (`rail.in_flight`),
  one worker each, then reclaims expired leases, then claims new work up to `episodes_at_once`.
  `resume_own` returning one row is the thing that changes.
- A submitted Higgsfield or HeyGen job is checkpointed the moment it exists and never resubmitted
  (unchanged). A heavy step that died mid-ffmpeg re-runs from its start, since its output is only
  promoted on success (unchanged).
- **Code changes ("saving a file is the deploy"):** today a changed file makes the engine exit at
  the next safe moment. With several workers there must be a moment when **all** of them are safe.
  So on a code change the engine stops starting new steps, lets the running steps finish, records
  each worker's place, exits, and the supervisor restarts it. A worker waiting on Jodie is already
  safe. A heavy step in flight is waited for, never killed.
- **An orphaned heavy lock** after a forced stop still costs the existing, accepted 15-minute wait
  and then a flag. The module never steals a lock, and this plan keeps it that way.

---

## 7. Risks, and what each one costs if it bites

1. **Shared state in one process (the main build risk).** Today's code assumes one episode per
   process in places, for example module-level values in `providers.py`, `log()`, and the
   `_code_changed_exit` raising `SystemExit` (which inside a worker would kill only that worker,
   silently). *Mitigation:* an audit of module-level state before any change, every log line
   prefixed with its episode, and the exit routed through the main loop. The test is two mock
   episodes driven through the whole spine at once, with a control that shows the old single loop
   blocking.
2. **Deadlock on the heavy slot.** `repeated_words.py` and several two-way tools take the lock
   themselves. Wrapping them in the slot deadlocks child-on-parent; this already happened once and
   cost 35 minutes (Shorts pilot, 18 Nov). *Mitigation:* a tool that locks itself is never wrapped,
   and a static test lists which steps take the slot and which tools lock themselves.
3. **Jodie gets flooded.** More parallel work means more questions arriving together. *Mitigation:*
   `episodes_at_once` starts at 2. The strip shows the oldest first. No gate is ever answered by
   the machine.
4. **The Claude allowance drains faster.** Several commissions at once all come out of the
   subscription. *Mitigation:* the writer slot (2). If a limit is hit, the engine waits and says so
   on the card. It never switches billing (`--bare` stays banned).
5. **Higgsfield over-count.** Handled by the single higgsfield slot. Without it, the per-episode 110
   breaks silently.
6. **Two-way Step B is new ground.** Session steps have only ever been done by a live session with
   Jodie nearby. A headless commission doing card pages or a fresh-eyes review may need prompts the
   live session improvised. *Mitigation:* last in the order, built only after Steps 1–5 are proven,
   and any session step can fall back to "needs Claude Code" on the card.
7. **Heavy steps now queue where they used to collide.** The card render, e-book cover and self-QC
   take no lock today, so two episodes could already run them at once. They will now wait for the
   slot. That is slower for each episode on paper but faster overall, per the 188 s measurement.
8. **Unmeasured:** a Chrome card-render batch was not timed today, and the writer slot of 2 is a
   guess. Both get a dated measurement during the first live batch.

---

## 8. Order and rough size (GUESS, from reading the code, not from building it)

1. **Heavy slot on every heavy step** + `engine/capacity.json` + tests (static list + control).
   Valuable on its own. ~½ day.
2. **Drafting worker**: scripts drafted while a build runs. Fixes the EP60→EP61 wait. ~½ day.
3. **One worker per episode** + slots + multi-resume + safe code-change exit. The main job.
   ~1½–2 days.
4. **Board: "Waiting on you" strip + four-state stage line.** ~½ day.
5. **Two-way Step A (board refresh).** ~¼ day.
6. **Two-way Step B (engine drives two-ways).** ~1½–2 days, and its own go/no-go after 1–5 are
   live.

Built in a worktree and landed only when nothing is building (`CLAUDE.md` code freeze). The tests
spend no credit and start no render. The first live run is at `episodes_at_once: 2`.

## What I need from Jodie, one at a time

1. **Yes (or changes) to this plan.**
2. Later, after one live batch at 2: whether to go to 3.
