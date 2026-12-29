# Episode Studio — data model (the single source of truth)

Supabase holds **all state**; Google Drive holds **all artifacts** (renders, cards, e-books);
the repo stays local. This keeps the "brain" portable to a future rented media box.
Applied by migrations `migration.sql` (001) + `migration-002-engine.sql` (002)
+ `migration-003-locked-order.sql` (003 — **applied 26 Jul 2026** by Cowork via
Supabase MCP; read/write verified through `rail.py`).

## THE SCRIPT GATE (Jodie, 26 Jul 2026)
The script lives as a **Google Doc in the episode's Drive folder** (`script_doc_url`) — its ONE
HOME, the single source of truth. `docs/spoken-words.txt` is a derived cache the engine rebuilds
from the Doc at the start of every build. The gate passes only when **both** `title_approved`
**and** `script_read` are true; `rail.claim_next` filters on both, so nothing is claimable
otherwise. On approval the engine re-reads the Doc and stores `script_snapshot` + `script_sha256`
— the record of what was actually approved and rendered. A later edit to the Doc sets
`script_changed_since_approval` (flag on the card, never blocks).
**No override:** `engine.assert_script_gate()` guards `script_sync`, `audit_inputs` and
`render_gate`. Any future auto-render path must call it. There is no flag or fast path past it.

## THE LOCKED ORDER (approved by Jodie, 26 Jul 2026 — do not re-sequence)
1. Paste article → script written into its Google Doc + the words (title / hook / byline).
2. **Human turn 1 — Script Gate + Words Gate** (`script_read` + `title_approved`). Nothing
   builds before both.
3. On approval, **two things fire at once**: (a) **human turn 2** — start Gordon's
   HeyGen render (`render_started_at`), the LONG POLE, which depends only on the
   spoken track and so never waits on pictures; (b) the engine's gens batch —
   b-roll **plus both cover heroes** plus the motion cards.
4. **Human turn 3 — cover pick** (`cover_choice`), surfaced the moment
   `cover_a_url` + `cover_b_url` exist, i.e. *while* the render is still running.
5. Engine finishes b-roll / cover page / cards, hands-off.
6. Master lands → shot map → assembly → QC.
7. **Human turn 4** — the four approvals. 8. Publish → Stage-8 close-out.

The shape: turns 1-2-3 cluster at the FRONT, then a long hands-off render window,
then turn 4 at the END. `status` alone can't express "render running while
building" — that's what `render_started_at` is for.

## Status contract (unchanged) — DB `status`, 10 values
`queued → building → awaiting_render → rendering → awaiting_cover → assembling →
awaiting_approval → (change) revising → back to assembling → ready → published`
Enforced by a CHECK constraint. Under the locked order `awaiting_render` and
`awaiting_cover` are now **fallback parks**, not the normal route — both turns are
normally answered during `building`. **Friendly lane labels live in the UI, not the DB:**
- **Waiting** = `queued`
- **Engine working** = `building`, `rendering`, `assembling`, `revising` (a card here shows the
  red **"Needs a look"** treatment when `needs_look = true` — status is unchanged)
- **Your turn** = `awaiting_render`, `awaiting_cover`, `awaiting_approval`, and `ready` (Publish)
- **Done** = `published`

## Table: `public.episodes`
| Column | Type | Who writes | Purpose |
|---|---|---|---|
| id | uuid pk | — | episode id |
| ep_number | int | engine (at Start) | PP-EP number = max+1 |
| created_at / updated_at | timestamptz | DB (trigger bumps updated_at) | ordering |
| title | text | operator/create | episode title |
| source_url | text | operator | the article URL |
| status | text (checked) | engine/human | the 10-status contract |
| **needs_look** | bool | engine | ⚠ flag — problem needing a human (keeps its status) |
| **needs_look_message** | text | engine | plain-English problem (e.g. "a b-roll clip timed out") |
| **progress_step** | text | engine | "Building motion cards — 5 of 7" |
| **progress_pct** | int | engine | 0–100 for the bar |
| **heartbeat_at** | timestamptz | engine | liveness; board flags stale for working statuses |
| **claimed_by** | text | engine | which worker owns it (single-writer) |
| **lease_until** | timestamptz | engine | lease; expired → reclaimable after a crash |
| **retry_count** | int | engine | backoff bookkeeping |
| **build_state** | jsonb | engine | steps done + Higgsfield/HeyGen job IDs + checkpoint (resume) |
| **started_at / finished_at / build_seconds** | ts / ts / int | engine | timing (timers + "built in 41 min") |
| **cost** | jsonb | engine | `{higgsfield_credits, heygen_credits, aud}` |
| heygen_name | text | engine | `PP-EPnn — <Title>`, set EARLY (opens human turn 2) |
| **render_started_at** | timestamptz | human (board) | when the operator started the render — lets it run in parallel with `building` (003) |
| heygen_video_id | text | engine | HeyGen id once picked up |
| **cover_a_url / cover_b_url** | text | engine | the two cover-hero options (Drive links) |
| cover_choice | text | human | 'A' or 'B' |
| drive_folder | text | engine | `PP-EPnn` (artifacts live here on Drive) |
| **thumbnail_url / ebook_url** | text | engine | **https:// ONLY — locked by trigger (005).** NULL or a web address; a `G:\` path is refused. Written by `publish_artefact()` |
| **video_url** | text | engine | **EXEMPT from 005 by decision** — stays a Drive path (~159 MB; Hugh gets it from Drive, its link is a separate job) |
| **video_approved / ebook_approved / thumbnail_approved / title_approved** | bool | human | the 4 separate gates |
| **hook / byline** | text | human (board, editable) | the words, promoted out of `notes` (004) |
| **script_doc_url** | text | create step / human | the script's Google Doc — single source of truth (004) |
| **script_read** | bool | human ONLY | "I've read the script" — half the Script Gate (004) |
| **script_snapshot / script_sha256** | text | engine | the exact text approved + rendered (004) |
| **script_approved_at / script_locked_at** | timestamptz | engine | when the gate passed (004). ⚠️ Written at `script_sync`, i.e. when the BUILD re-read the text — ~2s after `started_at`. Not the approval click. |
| **words_approved_at** | timestamptz | board | the approve-words CLICK (007). `words_approved_at` → `render_started_at` is the real "approval to render startable" interval. NULL up to EP19 — not measured, deliberately not backfilled. |
| **script_changed_since_approval** | bool | engine | Doc edited after approval — flags, never blocks (004) |
| **youtube_copy** | text | engine | **the DESCRIPTION ITSELF — locked by trigger (005), min 1000 chars.** Rendered straight onto the publish card, so a pointer-note is refused. Written by `pasteable_description()`, which cuts the description out of the `-youtube.txt` file by the two banners in `docs/youtube-copy-form.json` and **REFUSES (flags) a file without them — it never falls back to the whole file.** (4 Sep 2026: the old fallback put six episodes' notes in this column, and a prefix match put a mid-sentence fragment in EP39's. Backfilled EP38–44 the same day.) |
| **youtube_title** | text | engine | **the YouTube TITLE (008, 1 Nov 2026)** — line 1 of `output\<folder>-youtube.txt`, trimmed, never re-cased (`youtube_title_line()`), written by `step_youtube_copy` in the same update as `youtube_copy`. For the publishing workflow, which can't open laptop files. Backfilled EP50–EP54. |
| **cover_lowres_url** | text | engine | **https:// ONLY — locked by trigger (005, extended in 008).** The e-book cover's low-res copy at the FIXED name `episode-assets/PP-EPnn/PP-EPnn-cover-lowres.jpg`, written by `step_web_copies` via `publish_cover_lowres()`. No file / failed upload = a log line and NULL, never a stopped build (Jodie, 1 Nov 2026). Checked by `verify_published.py`. Backfilled EP50–EP54. |
| **format** | text, NOT NULL, default `'single'` | board (paste) | **`'single'` or `'two-way'` (009, 13 Nov 2026).** A two-way (Gordon and Steve read the article together) is built by Claude Code's runner (`engine/twoway_run.py`), never by the engine: `rail.SINGLE_ONLY` keeps it out of `list_queued`, `claim`, `claim_next`, `reclaim_stale` and `resume_own`. Set by the board's "two-person" tick. EP49, EP55, EP56 back-filled. |
| **heygen_video_id_2** | text | runner | **two-way only (009, spec A6):** Steve's render id. `heygen_video_id` stays Gordon's. A render id, never a template id (those live only in `docs/HEYGEN-HUMAN-STEP.md`). |
| **twoway** | jsonb | runner only | **two-way only (009):** `{stage 1-5, step, gate, gate_since, readers}`. `gate` names which of Jodie's gates is waiting (`words`, `render_paste`, `broll_cover`, `render_listen`, `join_listen`, `cut_watch`, `title_thumbnail`, `publish`); the board SHOWS it and never ticks it. A two-way uses the ordinary statuses: `queued` → `building` → `awaiting_approval` → `published`. |
| **ebook_link** | text | human | public e-book URL (pasted into the YT copy at publish) |
| **published_url** | text | human | the live YouTube URL |
| notes | text | any | free notes |
| **script_notes** | text | human (board entry card) | **per-episode instructions the SCRIPT WRITER reads (010, 17 Nov 2026).** One per line, passed verbatim into the script commission by `engine/episode_rulings.py`. A line `Leave out: "<first words of a paragraph>"` is ENFORCED, in the script and (A52, 29 Dec 2026) in the e-book: checked before an attempt is spent (the quote must name exactly one article paragraph) and at the gate (no 8-word lift from it, no figure only it prints). The rest of the notes are licensed as approved words for `script_fidelity`, like the hook. NULL/empty = the brief is byte-identical to before. *Not `notes`: that one is a shared scratch field the board appends to at publish.* Alongside it the rail **hook** is now Gordon's FIRST SPOKEN LINE, word for word (gated) — the thumbnail headline was always seated from the **title**, not this column. |
| created_by | text | operator | who started it |

(**bold** = added in migration 002, except `render_started_at` = 003.)

The **hook** (the big thumbnail text) travels with the byline as a `Hook: …` line in
`notes`, and is shown on the Words Gate card so it is consciously approved (EP10 lesson).

## Table: `public.messages` (Hugh ↔ engine thread) — NEW
| Column | Type | Purpose |
|---|---|---|
| id | uuid pk | message id |
| episode_id | uuid fk → episodes(id) cascade | which episode |
| created_at | timestamptz | order |
| sender | text | 'hugh' / 'jodie' / 'engine' / 'cowork' |
| kind | text | 'note' / 'change_request' / 'reply' / 'system' |
| body | text | the message |
| handled | bool | engine marks a change_request done (drives Phase 3) |
| meta | jsonb | e.g. `{"asset":"thumbnail"}` |

Indexed on (episode_id, created_at). **Realtime on** (chat updates live), like `episodes`.

## Security (unchanged model)
RLS on both tables. Authenticated users (the 3 allow-listed) can **select/insert** episodes +
messages and **update** episodes (approvals, cover_choice, render-started, publish). The **engine**
uses the `service_role` key (bypasses RLS) for all its writes + marking messages handled.
Only the anon key is client-side.

## Never-freeze contract (how the flag works)
The engine bumps `heartbeat_at` every step. The **board** computes staleness client-side: if
`status` ∈ {building, rendering, assembling, revising} and `now − heartbeat_at` > threshold
(≈ a few min), it shows "Needs a look" — so a *frozen* engine is caught even though it can't
report its own freeze. Caught exceptions set `needs_look = true` + `needs_look_message` explicitly.

## Acceptance (Phase 0.5)
Final `episodes` + `messages` schema above; migration SQL in `migration-002-engine.sql`
(idempotent). No engine build. Next: Cowork/Jodie apply it → then Phase 1 (wire the v3 interface
to this schema).
