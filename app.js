/* Episode Studio — live operator interface (Phase 1).
 *
 * Reads and writes public.episodes + public.messages (migration 001 + 002).
 * The DB holds the 10-status contract; the friendly lane labels live here, in the UI.
 *
 * PUBLIC keys ONLY. The Supabase anon/publishable key is safe to ship in the browser
 * because RLS is on for both tables (authenticated users only). NEVER put the
 * service_role, HeyGen or Higgsfield keys in this file — those live in the engine's .env.
 */
const SUPABASE_URL = "https://ydqzdzpyemrqttiyhpwp.supabase.co";
const SUPABASE_ANON_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InlkcXpkenB5ZW1ycXR0aXlocHdwIiwicm9sZSI6ImFub24iLCJpYXQiOjE3ODQ3NDI3NjQsImV4cCI6MjEwMDMxODc2NH0.S1fyuA3lSgx_vCZgb5g8JcCvnqXiytUoy1C3WrXPjoY";

const db = supabase.createClient(SUPABASE_URL, SUPABASE_ANON_KEY);
const $ = (id) => document.getElementById(id);

/* ── the status contract → what the operator sees ────────────────────────
 * DB status is the source of truth. These are display-only.                */
const STATUS = {
  queued:            { label: "Waiting",                  cls: "wait", pct: 5  },
  building:          { label: "Building…",           cls: "work", pct: 30 },
  awaiting_render:   { label: "Your turn — render",  cls: "need", pct: 45 },
  rendering:         { label: "Rendering…",          cls: "work", pct: 55 },
  awaiting_cover:    { label: "Your turn — cover",   cls: "need", pct: 62 },
  assembling:        { label: "Assembling…",         cls: "work", pct: 78 },
  revising:          { label: "Revising…",           cls: "work", pct: 85 },
  awaiting_approval: { label: "Your turn — approve", cls: "need", pct: 92 },
  ready:             { label: "Your turn — publish", cls: "need", pct: 97 },
  published:         { label: "Published",                cls: "ok",   pct: 100 },
};

/* The four lanes, in operator priority order. "Your turn" sits at the top on purpose. */
const LANES = [
  { title: "Your turn",      statuses: ["awaiting_render", "awaiting_cover", "awaiting_approval", "ready"] },
  { title: "Engine working", statuses: ["building", "rendering", "assembling", "revising"] },
  { title: "Waiting",        statuses: ["queued"] },
  { title: "Done",           statuses: ["published"] },
];

const WORKING = new Set(["building", "rendering", "assembling", "revising"]);

/* The four separate approval gates (Title is its own gate, per the v3 mockup). */
const APPROVALS = [
  { field: "video_approved",     name: "Video",     url: "video_url"     },
  { field: "ebook_approved",     name: "E-book",    url: "ebook_url"     },
  { field: "thumbnail_approved", name: "Thumbnail", url: "thumbnail_url" },
  { field: "title_approved",     name: "Title",     url: null            },
];

/* A frozen engine can't flag itself, so the BOARD decides staleness client-side. */
const STALE_MS = 3 * 60 * 1000;   // the engine beats every 30s and renews a 3-min
                                 // lease, so 3 minutes of silence is already several
                                 // missed beats — not a slow moment. (29 Jul 2026)

/* WORDS GATE (PP-STANDARDS 2026-07-25): a queued episode isn't claimable by the
 * engine until the words (title + HOOK + byline) are approved — lock words BEFORE
 * any visual is built. The gate is title_approved; byline and hook travel as
 * "Byline: …" / "Hook: …" lines in notes.
 *
 * The hook was added 26 Jul 2026: it becomes the main thumbnail text, and on EP10
 * it was never consciously signed off. Approving the words now means approving the
 * exact words the thumbnail will carry. */
/* SCRIPT GATE (Jodie, 26 Jul 2026): the gate passes only when BOTH halves are
 * done — the words are approved AND "I've read the script" is ticked. Approving
 * the script is a DECISION and stays human forever, even after auto-render lands.
 * Starting a render is a chore and may be automated. Automation eats chores,
 * never decisions. */
function gatePassed(ep) {
  // A35: an episode she started passes on the automatic check. Her ticks are never set for her.
  if (autoStarted(ep)) return !!autoRecord(ep);
  return !!(ep.title_approved && ep.script_read);
}

/* ── FROM "START" TO GORDON'S VIDEO (ruling A35, Jodie, 28 Dec 2026) ──────────────────────
 * From EP72, single presenter: she fills in five boxes and presses start. That is her go for
 * the script and for ONE HeyGen video. The engine writes the script, a separate check goes
 * over it, and it goes to HeyGen once. Her first check is listening to Gordon.
 * The same questions are asked in engine/auto_start.py; a test holds the two together. */
const AUTO_FIRST_EP = 72;
const AUTO_NEEDS = [["source_url", "the article link"], ["title", "the title"],
                    ["hook", "the hook"], ["byline", "the byline"],
                    ["script_notes", "the script notes"]];
function isAuto(ep) {
  return !!ep && !isTwoWay(ep) && Number(ep.ep_number || 0) >= AUTO_FIRST_EP;
}
function autoStarted(ep) {
  return isAuto(ep) && !!(ep.build_state || {}).auto_start;
}
function autoRecord(ep) {
  return autoStarted(ep) ? ((ep.build_state || {}).auto_script || null) : null;
}
function autoToStart(ep) {
  // One she has already approved the old way is left on the old way.
  return isAuto(ep) && ep.status === "queued" && !autoStarted(ep) &&
         !(ep.title_approved && ep.script_read);
}
function heygenState(ep) {
  return autoStarted(ep) ? ((ep.build_state || {}).heygen || {}) : {};
}
/* Does she have to paste it into HeyGen herself? Always, before A35. After it, only when the
 * automatic way could not be used, and then the card says why. */
function pasteNeeded(ep) {
  if (ep.render_started_at) return false;
  if (autoStarted(ep) && heygenState(ep).status !== "manual") return false;
  return ep.status === "awaiting_render" || (ep.status === "building" && !!ep.heygen_name);
}
function askingToListen(ep) {
  return autoStarted(ep) && !!ep.needs_look && (ep.build_state || {}).flag_step === "listen_check";
}
/* What is really happening with Gordon's video, or null when that is not the news. */
function autoLine(ep) {
  if (!autoStarted(ep)) return null;
  const step = ((ep.build_state || {}).current || {}).step;
  if (step === "listen_check") return "Gordon's video is ready";
  if (step === "render_gate" && heygenState(ep).status !== "manual")
    return "Sending to HeyGen, nothing for you to do";
  // Only downloading it? Then the engine says so itself (A46), and HeyGen is not making anything.
  const doing = ((ep.build_state || {}).current || {}).label;
  if (step === "heygen_download" && doing) return doing;
  if (step === "heygen_download" || ep.status === "awaiting_render")
    return pasteNeeded(ep) ? null : "HeyGen is making Gordon's video";
  return null;
}

/* ── TWO-WAY EPISODES (migration 009, 13 Nov 2026) ───────────────────────────
 * A two-way (Gordon and Steve read the article together) has a normal rail row from
 * the paste, but it is NOT built by the engine: Claude Code's runner
 * (`/two-way EPnn`, engine/twoway_run.py) drives it and writes `twoway` —
 * {stage, step, gate, gate_since, readers}. So none of the single-presenter machinery
 * below applies to it: no words-entry panel, no script gate, no "engine stopped"
 * alarm (nothing heartbeats a two-way). The board SHOWS the stage and which of
 * Jodie's gates is waiting. It never ticks one — there are no buttons on the card. */
function isTwoWay(ep) {
  return (ep && ep.format) === "two-way";
}
const TWOWAY_GATES = {
  words: "approve the new words",
  render_paste: "paste the HeyGen scripts",
  broll_cover: "pick the b-roll and the cover",
  render_listen: "listen to the renders",
  join_listen: "listen to the joins and the midroll",
  cut_watch: "watch the cut",
  title_thumbnail: "approve the title and thumbnail",
  publish: "publish",
};
const TWOWAY_STAGES = ["", "the words", "planning", "renders and b-roll", "the build",
                       "approve and ship"];

function twoWayLane(ep) {
  if (ep.status === "published") return "Done";
  const tw = ep.twoway || {};
  if (twoWayWordsAnswered(ep)) return "Waiting";
  if (tw.gate) return "Your turn";
  if (!tw.step || tw.step === "pasted") return "Waiting";
  return "Engine working";
}
/* ── THE TITLE TRAP (3 Aug 2026) ──────────────────────────────────────────────
 *
 * Jodie's 2 Aug ruling made this gate LOAD-BEARING: the title approved here now goes
 * to YouTube verbatim. The board pre-fills it from the URL slug, and EP14's arrived as
 * "The Meaning Of Form Part 1" — capital "Of", no em dash. Under the old byline
 * derivation that was harmless; now it would ship.
 *
 * THE HOUSE FORM IS FETCHED, NOT COPIED. docs/house-form.json is the one home for the
 * separator and the channel line, and scripts/youtube_title.py reads the same file. A
 * JavaScript copy would be a second source of truth, and a second source of truth has
 * bitten this project three times — the captions, the self_qc cue check, the shot
 * map's clock. Each time the fix reached one reader and missed another. */
let HOUSE = null;
const HOUSE_READY = (async () => {
  try {
    const r = await fetch("docs/house-form.json", { cache: "no-cache" });
    if (r && r.ok) HOUSE = await r.json();
  } catch (e) { HOUSE = null; }
  // The gate may already be on screen by the time this lands, and a preview that
  // stays blank until she types is the same "find out afterwards" fault in miniature.
  try { if (typeof renderBoard === "function" && EPISODES.length) renderBoard(); }
  catch (e) { /* nothing rendered yet — the first render will pick it up */ }
  return HOUSE;
})();

/* Exposed as a FUNCTION on purpose: a top-level `const` is a lexical binding and does
 * not attach to the global object, so a test that awaited it would await `undefined`
 * and pass by accident. */
function houseReady() { return HOUSE_READY; }

function ytTitleFrom(title) {
  const t = (title || "").trim();
  if (!t || !HOUSE) return "";        // never guess the form; say nothing instead
  return t + HOUSE.separator + HOUSE.channel_line;
}

/* Does this look like it came straight off the URL slug? SUGGEST, NEVER BLOCK — she
 * may legitimately want an odd title one day, and a gate that refuses her judgement
 * is a worse fault than a title with a capital "Of" in it. */
const SMALL_WORDS = ["Of", "The", "A", "An", "And", "But", "Or", "For", "Nor", "At",
                     "By", "In", "On", "To", "Up", "As", "If", "Is"];
function titleSmell(title) {
  const t = (title || "").trim();
  if (!t) return [];
  const out = [];
  const caps = t.split(/\s+/).filter((w, i) => i > 0 && SMALL_WORDS.indexOf(w) !== -1);
  if (caps.length) {
    out.push("“" + caps.join("”, “") + "” looks like slug capitalisation — a small " +
             "word mid-title is usually lower case.");
  }
  if (/\bPart\s+\d/i.test(t) && !/—\s*Part\s+\d/i.test(t)) {
    out.push("the part is not set off with an em dash — the house form is " +
             "“Something — Part 1”, and the cover and title card use that too.");
  }
  return out;
}

/* 🔴 THE JOB-5 FAULT: A "YOUR TURN" CHIP WITH NOTHING TO DO. (Jodie, 9 Aug 2026, EP19.)
 *
 * A queued episode with NO SCRIPT YET showed "YOUR TURN — WORDS" and the Words Gate —
 * at the exact moment the MACHINE owes her the script. The drafting pass has not run
 * yet, or is still writing. She is asked to read something that does not exist, and
 * sent looking for a Doc nobody has made.
 *
 * A queue that cries turn-taking when there is no turn to take is a queue she stops
 * believing, and the one time it means it she will scroll past.
 *
 * So the gate now asks whether there ARE words to read. Everything else follows from
 * that one predicate without another rule: the lane filter below already reads
 * `wordsGatePending`, so a script-less episode moves itself out of "Your turn" and into
 * "Waiting"; `gateFor` stops offering the Words Gate; `showsScript` stops offering a
 * reading surface for nothing.
 *
 * ⚠️ KNOWN LIMIT, WRITTEN DOWN RATHER THAN GLOSSED: the board cannot tell "the studio
 * is drafting" from "the studio tried and gave up", because the attempt ledger is a
 * file in the episode folder and never reaches the rail. So an episode whose drafting
 * bound is exhausted will sit here saying "Writing the script…" — a false "we're on
 * it" replacing a false "your turn". Logged in ENGINE-BACKLOG as the follow-on: put the
 * attempt count on the rail so this chip can tell the truth about which it is. */
function hasWordsToRead(ep) {
  return !!((ep.script_snapshot || "").trim() || (ep.script_doc_url || "").trim());
}
function wordsGatePending(ep) {
  return !isAuto(ep) && !isTwoWay(ep) && ep.status === "queued" && !gatePassed(ep) && hasWordsToRead(ep);
}
/* Queued, ungated, and nothing written yet — the machine's turn, not hers.
 *
 * 📌 A RAISED FLAG ALREADY OUTRANKS THIS, in two places: the chip renders
 * `nl ? "Needs a look" : st.label`, and stageLine() checks needs_look before any step
 * label. So when the studio gives up after three failures (11 Aug 2026) and raises a
 * real flag, the card stops claiming work is happening without this function knowing
 * anything about it.
 *     A `&& !ep.needs_look` clause was added here and then REMOVED, because a control
 * showed it changed nothing — and a clause that looks load-bearing and is not is how
 * the next person misreads which layer owns a rule. The property is pinned by a
 * behavioural case in test_board_words_chip instead, so a future refactor of either
 * layer still has to keep it true. */
function studioIsWriting(ep) {
  if (isAuto(ep)) return autoStarted(ep) && ep.status === "queued" && !gatePassed(ep);
  // ...and NOT while it is waiting on her hook and byline. The engine's drafting pass
  // will not commission a wordless episode, so without this clause the card would say
  // "Writing the script…" about a pass that has already decided it cannot start.
  return !isTwoWay(ep) && ep.status === "queued" && !gatePassed(ep) && !hasWordsToRead(ep) &&
         !packagingEntryPending(ep);
}
/* The words now live in their own columns so the board can EDIT them. Older rows
 * carried them as "Byline: …" / "Hook: …" lines in notes — still read as a
 * fallback so nothing already on the rail loses its words. */
function bylineOf(ep) {
  if (ep.byline) return ep.byline;
  const m = /byline:\s*(.+)/i.exec(ep.notes || "");
  return m ? m[1].trim() : "";
}
function hookOf(ep) {
  if (ep.hook) return ep.hook;
  const m = /hook:\s*(.+)/i.exec(ep.notes || "");
  return m ? m[1].trim() : "";
}

/* 🔴 AN EPISODE CAN START WITH A TITLE AND NOTHING ELSE, and until now nothing asked
 * for the rest. EP22 is exactly that — a title, no byline — and the board said
 * "Writing the script… no action needed yet": the studio claiming it was on the job
 * while it was in fact blocked on words only she can write. That is the Job-5 fault
 * above, in its other direction. The one before it read the wrong side of the same
 * question; this one never asked at all.
 *
 * 🔒 NULL MEANS NEVER SUPPLIED. "" MEANS SHE CHOSE TO LEAVE IT BLANK. The whole
 * mechanism, and it needs no new column. Checked against the real rail before being
 * relied on: every episode EP6-EP21 carries a real string or NULL, and NOT ONE carries
 * an empty string — so "" was free to be given a meaning. The only way to write one is
 * ticking the box on the entry card.
 *
 * ⚠️ READS THE TWO COLUMNS, NOT hookOf/bylineOf — on purpose, even though those exist
 * three lines up. Their notes fallback cannot tell NULL from "", which is the entire
 * distinction here, and the ENGINE's packaging_entry_pending() reads the same two
 * columns with no fallback either. Two sides of one question have to agree, or the
 * board asks for words the engine has already decided it has. */
function wordMissing(ep, name) {
  if (ep[name] === "") return false;             // deliberate blank — she said so
  return !String(ep[name] || "").trim();         // NULL, absent, or whitespace
}
/* ⚠️ AND ONLY WHILE THERE IS NOTHING TO READ YET. If a script already exists, the WORDS
 * GATE is the right surface and this one must stand down: that card carries the hook,
 * the title and the byline AND the script she approves them beside, so showing this
 * thinner card instead would take the script away to ask for a word she could have
 * typed there. This step exists for the moment BEFORE anything is drafted — which is
 * exactly when hasWordsToRead() is false.
 *     Found by test_script_editor, not by reasoning: its episode is queued with a
 * script and no byline, and without this clause the entry card replaced the editor
 * and the "edit script" button vanished from the board. */
function packagingEntryPending(ep) {
  if (isAuto(ep)) return autoToStart(ep);
  return !isTwoWay(ep) && ep.status === "queued" && !gatePassed(ep) && !hasWordsToRead(ep) &&
         (wordMissing(ep, "hook") || wordMissing(ep, "byline"));
}

// ── state ────────────────────────────────────────────────────────────────
let EPISODES = [];
let MSGS = new Map();          // episode_id -> [messages]
let SESSION = null;
let channel = null;
const inflight = new Set();    // idempotency: one write per key at a time
// Survives the full re-render that realtime triggers, so a half-typed note isn't lost.
const UI = { open: new Set(), drafts: new Map(), kinds: new Map(), words: new Map(),
             dirty: new Set(), scroll: new Map(),
             // episode id -> the cover pair (coverPairKey) she asked to replace, held
             // from the moment she presses Send until a DIFFERENT pair is on the rail.
             coverAsked: new Map() };
// What `needs_look` looked like at the last render, so a NEW halt can be spotted
// while the board is paused. Keyed by episode id.
let LAST_FLAGS = new Map();

// ── helpers ──────────────────────────────────────────────────────────────
function esc(s) {
  if (s == null) return "";
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
/* Only ever emit http/https hrefs — never a javascript: URI from a DB field. */
function safeUrl(u) {
  if (!u) return null;
  const s = String(u).trim();
  return /^https?:\/\//i.test(s) ? s : null;
}
function fmtDate(s) {
  if (!s) return "";
  return new Date(s).toLocaleString("en-AU",
    { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}
function humanDur(ms) {
  const sec = Math.max(0, Math.floor(ms / 1000));
  if (sec < 60) return sec + " sec";
  const min = Math.floor(sec / 60);
  if (min < 60) return min + " min";
  const hr = Math.floor(min / 60), rm = min % 60;
  if (hr < 24) return rm ? hr + " hr " + rm + " min" : hr + " hr";
  const d = Math.floor(hr / 24), rh = hr % 24;
  return rh ? d + " d " + rh + " hr" : d + " d";
}
function ago(ts) { return ts ? humanDur(Date.now() - new Date(ts).getTime()) : null; }

function toast(el, msg, ok) {
  const t = $(el);
  if (!t) return;
  t.textContent = msg;
  t.className = "toast " + (ok ? "ok" : "err");
  if (ok) setTimeout(() => { t.className = "toast"; }, 4000);
}
function slugToTitle(url) {
  try {
    const parts = url.split("?")[0].split("#")[0].replace(/\/+$/, "").split("/");
    let seg = parts[parts.length - 1] || "";
    seg = seg.replace(/-\d{4,}$/, "").replace(/\.[a-z]+$/i, "");
    if (!seg) return "New episode";
    const words = seg.split("-").filter(Boolean)
      .map((w) => w.charAt(0).toUpperCase() + w.slice(1));
    return words.join(" ") || "New episode";
  } catch (e) { return "New episode"; }
}
/* B6 — the two things about a pasted link that ARE knowable at paste time.
 * Returns a sentence for the operator, or "" when the link is fine.
 *
 * 🔴 A DUPLICATE IS THE EXPENSIVE ONE. It is not merely tidy: the same article queued
 * twice gets a second episode number, a second capture, a second commission and a second
 * set of paid b-roll, and the two only diverge once somebody notices. Every source_url on
 * the rail is already loaded, so this costs nothing.
 * Compared on a NORMALISED url — scheme, "www.", trailing slash, query and fragment all
 * removed — because the same article pasted from a search result and from the site itself
 * are not the same string and are the same article. */
const PP_HOSTS = ["practicalpunting.com.au"];

/* THE NEXT EPISODE NUMBER IS max(ep_number) + 1 — the rail is the whole truth again.
 * From 27 Sep to 13 Nov 2026 a hand-kept RESERVED_EPS list held the numbers of the
 * two-way episodes (EP49, EP55, EP56), because a two-way had NO rail row and the next
 * paste would otherwise have taken its number and built into its folder. Migration 009
 * gave two-ways a normal row (back-filled for all three), so the list is retired: a
 * two-way's number is on the rail like any other, and pasting its article is refused
 * by the ordinary duplicate check below. engine/test_next_ep_number.py keeps asking the
 * live question — does the number this would hand out already have a folder? */
function nextEpNumber(maxOnRail) {
  return (maxOnRail || 0) + 1;
}

/* A trailing ".html" is dropped too (11 Nov 2026): the site serves the same article
 * with and without it — EP55 was reserved as ".html" and the site now answers the bare
 * spelling with 200 and redirects ".html" to it — so both spellings are one article. */
function normUrl(u) {
  try {
    const p = new URL(u);
    return p.host.toLowerCase().replace(/^www\./, "") +
           p.pathname.replace(/\/+$/, "").replace(/\.html$/i, "").toLowerCase();
  } catch (e) { return String(u || "").trim().toLowerCase().replace(/\/+$/, "").replace(/\.html$/i, ""); }
}

function articleUrlProblem(url) {
  let host;
  try { host = new URL(url).host.toLowerCase().replace(/^www\./, ""); }
  catch (e) { return "That does not look like a web address. Paste the link to the " +
                     "Practical Punting article."; }
  if (!PP_HOSTS.some((h) => host === h || host.endsWith("." + h))) {
    return "That link is not a Practical Punting article (" + host + "). Episodes are " +
           "built from PP's own articles — paste the link from practicalpunting.com.au.";
  }
  const want = normUrl(url);
  const dupe = EPISODES.find((e) => e.source_url && normUrl(e.source_url) === want);
  if (dupe) {
    return "That article is already on the rail as PP-EP" + (dupe.ep_number ?? "?") +
           " (" + (dupe.status || "queued") + "). Nothing has been added.";
  }
  return "";
}

/* messages.sender is free text; the board is the operator's seat. */
function senderFor(email) {
  const e = (email || "").toLowerCase();
  if (e.includes("jodie")) return "jodie";
  return "hugh";
}

/* "Needs a look" has two sources: the engine set the flag, OR the engine went quiet
 * mid-work (which it could never report itself). Both get the red treatment. */
/* THE ENGINE IS STOPPED — one place that decides it, so the chip, the elapsed line
 * and the alert can never disagree.
 *
 * On 28 Jul the engine died at 22:05 and this board went on saying "Working for
 * 1 d 1 hr · render cooking 1 d 1 hr" until 08:56 the next morning. Everything else
 * on the readiness list stops Hugh doing a task; THIS ONE TOLD HIM A LIE — it said
 * the machine was working while the machine was dead.
 *
 * The age of the heartbeat in small grey type was already on the card. It is not a
 * warning: it only means something to someone who already knows the rule, and Hugh
 * never will. So say it in words, in the chip, where the status normally goes. */
/* PAUSED ON PURPOSE IS NOT STOPPED (Jodie, 29 Dec 2026, ruling A46). `engine/stop_engine.py` writes
 * build_state.engine_paused = {since} on every unfinished episode when Claude Code pauses the engine, and
 * takes it off again at the end. A check-in AFTER `since` means the engine has run again, so an old note
 * can never hide a crash that came later. */
const PAUSED_TEXT = "Paused for an update, nothing for you to do";
function enginePaused(ep) {
  const p = (ep.build_state || {}).engine_paused;
  if (!p || !p.since || isTwoWay(ep) || !WORKING.has(ep.status)) return false;
  return !ep.heartbeat_at || new Date(ep.heartbeat_at) <= new Date(p.since);
}

function engineStopped(ep) {
  if (enginePaused(ep)) return null;
  // A two-way is driven by Claude Code, not the engine; nothing heartbeats it, so its
  // silence is not a dead machine (migration 009).
  if (isTwoWay(ep) || !WORKING.has(ep.status)) return null;
  const beat = ep.heartbeat_at || ep.updated_at;
  if (!beat) return null;
  const age = Date.now() - new Date(beat).getTime();
  if (age <= STALE_MS) return null;
  return { since: beat, age: age };
}

/* The picture the CURRENT flag is asking about, if the engine published one.
 * build_state is jsonb and already there — no schema change for a preview URL.
 *
 * 🔴 THE LABEL AND THE PICTURE MUST AGREE. (Jodie, 11 Aug 2026 — reported twice.)
 * This returned `title_preview_url` whatever flag was up, so the flag that says
 * "Have a look at the THUMBNAIL" showed the TITLE CARD. Two artefacts, one field.
 *
 * The step that raised the flag is recorded in `build_state.flag_step`, so the board
 * asks for the picture belonging to THAT flag rather than for the only one it knew
 * about. A flag whose step has no picture (shot_map, audit_inputs, a retry) now shows
 * NOTHING, which matters as much as the swap: a stale picture beside an unrelated flag
 * is exactly how this fault reads to the person looking at it. */
const FLAG_PREVIEW = {
  cards_render: "title_preview_url",
  thumbnail: "thumbnail_preview_url",
};

function previewFor(ep) {
  const bs = ep.build_state || {};
  if (bs.flag_step) {
    const key = FLAG_PREVIEW[bs.flag_step];
    return key ? safeUrl(bs[key] || "") : "";
  }
  /* Built before flag_step existed (EP18, EP19 and earlier): the title card's preview
   * was the only one ever published, so it is the only thing it can have meant. */
  return safeUrl(bs.title_preview_url || "");
}

/* The Higgsfield balance, as the last credit check measured it. THE RUNWAY MUST NOT
 * BE INVISIBLE: at ~56 credits an episode a 131-credit balance is barely two more,
 * and the only place that number existed was a CLI nobody on the board can run. */
function creditsFor(ep) {
  const st = ((ep.build_state || {}).steps || {}).credit_check || {};
  const b = (st.meta || {}).balance;
  return typeof b === "number" ? b : null;
}

/* ── THE PER-STEP WATCHDOG (D13, 3 Aug 2026) ──────────────────────────────────
 *
 * THE HEARTBEAT PROVES THE ENGINE, NOT THE STEP. EP14 sat on assemble_passB for three
 * and a half days with a six-second heartbeat, a moving progress bar and a stage line
 * that said "Assembling" — indistinguishable from an episode that was working. Jodie
 * noticed. Hugh will not be looking, which is the entire point of this project.
 *
 * Three states currently look identical and only ONE is a fault:
 *   working  — inside its budget, or no budget because it waits on a human by design
 *   waiting  — a flag is up, or the step waits on a human by design. LEGITIMATE, and
 *              may last days. Must NEVER alarm.
 *   stuck    — over budget, no flag, nobody coming. The only fault.
 *
 * The budget comes from the engine (STEP_BUDGET_S), so the board never has to guess
 * what is normal for a step, and a step that waits on a human carries budget_s: null.
 */
const DONE_STATUSES = ["published", "ready"];

/* 🔴 A QUESTION ASKED EARLY IS NOT A PAUSE. (Jodie, 28 Dec 2026: the board "sometimes says
 * paused when it isn't".) The engine puts the thumbnail question up WHILE it makes the film,
 * and keeps working. That raises needs_look, and every line below read needs_look as
 * "stopped". The engine records which it is: `early_ask` names the question, and `current`
 * is still on another step. Once the engine reaches the step itself it really is waiting. */
function askedEarly(ep) {
  const bs = ep.build_state || {}, f = bs.flag_step, cur = bs.current;
  if (!ep.needs_look || !f || !(bs.early_ask || {})[f]) return null;
  if (((bs.steps || {})[f] || {}).done) return null;
  return cur && cur.started_at && cur.step !== f ? f : null;
}

/* "PP-EP71 assembly (pass B)" -> "Waiting for EP71 to finish". */
function waitingFor(who) {
  const m = /^PP-(EP\d+)\b/.exec(who || "");
  return "Waiting for " + (m ? m[1] : who) + " to finish";
}

/* The engine carries this many episodes at once (engine/capacity.json; a test holds the two
 * together). An approved episode past that is waiting its turn, not started and not paused. */
const EPISODES_AT_ONCE = 2;
function queuedBehind(ep, all) {
  if (ep.status !== "queued" || isTwoWay(ep) || !gatePassed(ep)) return null;
  const busy = (all || []).filter((e) => !isTwoWay(e) && e.claimed_by &&
    ["building", "awaiting_render", "rendering", "awaiting_cover", "assembling", "revising"]
      .indexOf(e.status) !== -1).map((e) => "EP" + e.ep_number).sort();
  if (busy.length < EPISODES_AT_ONCE) return null;
  return "Waiting for " + busy.slice(0, -1).join(", ") + " or " + busy[busy.length - 1] + " to finish";
}

/* A STEP THAT DID NOT FINISH AND IS BEING TRIED AGAIN (29 Dec 2026). Each new try resets the step's
 * clock and its sentence, so without this a step going round in circles looks like one doing well. */
function startingAgain(ep, cur) {
  const t = (ep.build_state || {}).tries;
  if (!t || t.step !== cur.step || !(t.n > 1) || ep.needs_look) return null;
  return { n: t.n, why: t.why || "it stopped before it finished", since: t.since,
           what: cur.label || t.label || stepName(ep, cur.step) || "This step" };
}

function stepState(ep) {
  const cur = (ep.build_state || {}).current;
  if (!cur || !cur.started_at) return null;          // nothing in flight to judge
  const ran = Date.now() - new Date(cur.started_at).getTime();

  /* 🔴 THE FOURTH STATE — BLOCKED ON ANOTHER JOB ON THE SAME MACHINE. (30 Aug 2026.)
   *
   * This laptop now runs two production lines and they cannot both encode at once
   * on 8 GB, so assembly waits behind a shared render lock. `started_at` is stamped
   * before the step runs and is never reset, so RAN stops meaning WORKED the moment
   * that wait exists: 40 minutes of waiting plus 15 of assembly reads as 55 against
   * a 45-minute budget, and this function would have called a healthy episode stuck
   * and the card below would have told Jodie to restart the engine.
   *
   * So the engine records how long it has been blocked (`waited_s`) and who it is
   * blocked on (`waiting_on`), and the budget is judged against WORKING time.
   * ⚠️ The budget is NOT removed. `budget_s: null` would silence the alarm for the
   * whole step for ever, and EP14's three-and-a-half-day silent assemble_passB is
   * exactly why it exists. Subtract the wait; keep the alarm. */
  const waited = Math.max(0, Number(cur.waited_s) || 0) * 1000;
  const working = Math.max(0, ran - waited);
  const out = { step: cur.step || "this step", ran: ran, budget: cur.budget_s,
                label: cur.label || null, waited: waited, working: working,
                waitingOn: cur.waiting_on || null, again: startingAgain(ep, cur) };

  // A finished episode is never stuck, whatever marker was left behind.
  if (DONE_STATUSES.indexOf(ep.status) !== -1) return { ...out, state: "working" };
  // A raised flag IS the answer to "who is it waiting on". Days are fine.
  if (ep.needs_look && !askedEarly(ep)) return { ...out, state: "waiting", who: "you" };
  // No budget = the step waits on a human by design (the HeyGen render, a cover pick).
  if (cur.budget_s == null) return { ...out, state: "waiting", who: "a human step" };
  // Blocked RIGHT NOW on something that is not a person. Legitimate, and it ends by
  // itself — so it is never an alarm, however long it runs.
  if (enginePaused(ep)) return { ...out, state: "waiting", who: "an update" };
  if (cur.waiting_on) return { ...out, state: "waiting", who: cur.waiting_on };
  if (working > cur.budget_s * 1000) return { ...out, state: "stuck" };
  return { ...out, state: "working" };
}

/* ── C2 — THE STAGE LINE IS DERIVED, NEVER STORED (3 Aug 2026) ────────────────
 *
 * ELEVEN SIGHTINGS. `progress_step` is written to the rail when a flag is raised and
 * NEVER REWRITTEN, so it goes on describing a moment that has passed. EP08-EP12 are
 * all PUBLISHED and every one of them still says "Waiting on you — four approvals".
 * It misled twice in one day: EP13 read "Waiting on Hugh's Mailchimp e-book link" as
 * it went live, EP14 read "Waiting on you — four approvals" after all four were in.
 *
 * So the line is COMPUTED from things that cannot go stale — the status, the flag, and
 * the step in flight — the same three the watchdog already uses. The stored column is
 * left alone for compatibility and is no longer read anywhere on the board. */
const STEP_LABELS = {
  script_sync: "Reading the script Doc", audit_inputs: "Checking the inputs",
  // ⚠️ AN INSTRUCTION, NOT A DESCRIPTION. Under the render-first order (9 Aug) this is
  // the FIRST thing Jodie sees after approving the words, and "Waiting for the HeyGen
  // render to be started" is passive — it reads like the machine waiting on itself.
  render_gate: "Render ready — start it in HeyGen",
  credit_check: "Checking the credit budget", broll_submit: "Ordering the b-roll",
  broll_collect: "Collecting the b-roll", covers_ab: "Building the two cover options",
  cover_pick: "Waiting on your cover pick", ebook_cover: "Building the e-book cover",
  cards_render: "Rendering the motion cards", heygen_download: "Waiting for Gordon's render",
  shot_map: "Building the shot map", assemble_passA: "Assembling — presenter + b-roll (pass A)",
  assemble_passB: "Assembling — cards + audio (pass B)", ebook_build: "Building the e-book PDF",
  self_qc: "Checking the finished episode", thumbnail: "Building the thumbnail",
  youtube_copy: "Waiting on the YouTube copy",
};

/* The step in words. On an automatic episode the HeyGen step is never an instruction (A39). */
function stepName(ep, step) {
  return step === "render_gate" && autoStarted(ep) && heygenState(ep).status !== "manual"
    ? "Sending to HeyGen" : STEP_LABELS[step];
}

function stageLine(ep) {
  const st = STATUS[ep.status] || { label: ep.status || "—" };
  if (ep.status === "published") return "Published";
  // A DEAD ENGINE OUTRANKS EVERYTHING BELOW. Missing this reintroduced C2b — the
  // stage line went back to "Assembling…" on an episode whose engine had stopped,
  // which is the exact fault C2b was built to end. Caught by its own test.
  if (engineStopped(ep)) return "ENGINE STOPPED — nothing is building";
  if (enginePaused(ep) && !ep.needs_look) return PAUSED_TEXT;       // a question for her still shows
  const ss = stepState(ep);
  if (ss && ss.state === "stuck") {
    return "Stuck — " + (stepName(ep, ss.step) || ss.step);
  }
  if (ss && ss.again) return "Trying again (try " + ss.again.n + ") — " + ss.again.what;
  const early = askedEarly(ep);
  if (early) {
    const doing = ss && ss.waitingOn ? waitingFor(ss.waitingOn)
      : (ss && (ss.label || stepName(ep, ss.step))) || st.label;
    return doing + (early === "thumbnail" ? " — the thumbnail is ready for your look"
                                          : " — there is a question for you below");
  }
  if (askingToListen(ep)) return "Gordon's video is ready — waiting for you to listen";
  if (ep.needs_look) {
    return "Paused — needs a look" +
      (ss && stepName(ep, ss.step) ? " (" + stepName(ep, ss.step) + ")" : "");
  }
  /* SAY WHAT IT IS WAITING FOR, AND SAY IT IS NOT HERS. A step blocked behind the
   * other production line's render looks exactly like a step that has died, and
   * "Assembling…" for fifty minutes is the sentence that makes somebody intervene.
   * Naming the thing is the whole of CLAUDE.md #3 — anything that waits must say it
   * is waiting, and say WHO it is waiting on. */
  if (ss && ss.waitingOn) return waitingFor(ss.waitingOn);
  /* 🔴 A FINISHED EPISODE IS NOT DESCRIBED BY THE LAST STEP THAT RAN. (16 Aug 2026,
   * the third sighting of C2 in one day.) EP28 sat at `ready` with all four
   * approvals TRUE while the rail advertised "Waiting on you — four approvals", and
   * this function — falling through to the step still sitting in build_state —
   * called it "Waiting on the YouTube copy". Both describe a moment that has passed;
   * one sends the operator hunting for ticks that are already ticked, and the other
   * describes a step that finished, about an episode waiting on a person.
   *     `ready` and `published` are STATES, not steps: what is true about them comes
   * from the status itself, which cannot go stale because it IS the thing. Below this
   * line lives the step machinery, and none of it applies to an episode that has
   * stopped stepping. The flag and the dead-engine checks stay ABOVE, because both
   * outrank a finished status and both are derived too. */
  if (DONE_STATUSES.indexOf(ep.status) !== -1) return st.label;
  const auto = autoLine(ep);
  if (auto) return auto;
  if (studioIsWriting(ep)) return ep.progress_step || "Writing the script";
  // THE ENGINE'S OWN SENTENCE WINS OVER THE STEP NAME. `label` is set by the engine
  // when it knows something the step name cannot say — "a writer is working, this
  // normally takes 15-25 minutes" beats "Checking the inputs", which is what the card
  // said for 1029s on EP18 and 1907s on EP19 while nothing was wrong. Falls back to
  // STEP_LABELS whenever a step sets none, so no step regresses.
  if (ss && ss.state === "working" && ss.label) return ss.label;
  if (ss && stepName(ep, ss.step)) return stepName(ep, ss.step);
  return queuedBehind(ep, EPISODES) || st.label;
}

function needsLook(ep) {
  if (ep.needs_look) {
    return { msg: ep.needs_look_message || "The engine flagged this one — it needs a human.", flagged: true };
  }
  const dead = engineStopped(ep);
  if (dead) {
    return { msg: "ENGINE STOPPED — nothing has been building for " + ago(dead.since) +
                  ". The episode is safe and nothing is lost; it picks up where it left " +
                  "off. Start the engine again on the build machine: " +
                  "python engine/engine.py run --watch", flagged: true };
  }
  return null;
}

// ── routing ──────────────────────────────────────────────────────────────
async function route() {
  const { data: { session } } = await db.auth.getSession();
  SESSION = session;
  if (session) {
    // Magic-link tokens arrive in the URL hash; supabase-js consumes them on load,
    // so once we have a session we tidy the leftover "#..." out of the address bar.
    if (window.location.hash) {
      history.replaceState(null, "", window.location.pathname + window.location.search);
    }
    $("login").hidden = true;
    $("board").hidden = SCRIPT_OPEN;          // the editor takes the board's place
    $("script").hidden = !SCRIPT_OPEN;
    $("statusbar").hidden = false;
    $("whoami").hidden = false;
    $("who").textContent = session.user.email;
    await loadAll();
    subscribeRealtime();
  } else {
    $("login").hidden = false;
    $("board").hidden = true;
    $("script").hidden = true;
    $("statusbar").hidden = true;
    $("whoami").hidden = true;
  }
}

/* ── THE SCRIPT EDITOR — A ROUTE, NOT AN OVERLAY ────────────────────────────
 *
 * 🔴 BOARD BUG 1, AND WHY THIS IS THE SHAPE OF THE FIX.
 * `renderBoard()` assigns `host.innerHTML` where `host = $("lanes")`, every 30
 * seconds. Everything inside #lanes is destroyed and rebuilt: caret, selection,
 * scroll position and — the one that matters — THE BROWSER UNDO STACK, which
 * does not survive node replacement. `restoreDrafts()` puts the VALUE back and
 * nothing else, so a long edit silently loses its place mid-sentence.
 *
 * Jodie raised bug 1 from LOW to BLOCKER for this work, and the reasoning is
 * arithmetic: the same bug ate a pasted YouTube URL. Applied to 2,500 words she
 * has just spent twenty minutes on, it destroys twenty minutes with no warning
 * and no undo. "Losing a link is annoying. Losing a script is the kind of thing
 * that makes a person stop trusting the tool entirely."
 *
 * THE EDITOR THEREFORE LIVES OUTSIDE #lanes ENTIRELY — a sibling panel that the
 * rebuild cannot reach, rather than more scaffolding around it. renderBoard()
 * is untouched. (REVIEW §0, §2.1.)
 *
 * ⚠️ AND THE POLL KEEPS RUNNING WHILE SHE TYPES, DELIBERATELY. It refreshes
 * #lanes underneath her; she simply is not in it. Suppressing the poll would be
 * a second mechanism to get wrong, and would leave the board stale the moment
 * she closed the panel. */
let SCRIPT_OPEN = false;
let SC_EP = null;              // the episode being edited
let SC_TIMER = null;           // the 3s debounce
let SC_INFLIGHT = false;       // a save is on the wire
let SC_PENDING = false;        // ...and more typing happened while it was
let SC_LAST_SAVED = "";        // what the rail is known to hold
let SC_VERSION_AT = 0;         // when we last wrote a version boundary
let SC_ORIGINAL = null;        // what Claude Code wrote — the revert target

/* 🔴 THREE HONEST STATES, AND NEVER A FOURTH MEANING "WE DON'T KNOW".
 * Saving… · Saved 10:42 · ⚠️ NOT SAVED — still trying.
 * A save WILL fail mid-sentence: 59 rail transients in one evening, a
 * nine-attempt give-up, fonts unreachable for hours. The rule the build plan
 * puts above the rest is TEXT IS NEVER LOST BECAUSE A SAVE FAILED — so on
 * failure the words stay in the box, the indicator says so loudly, and it keeps
 * trying. Silently reverting to the stored value is the C1 fault in a new hat. */
function scState(kind, when) {
  const el = $("sc-state");
  if (!el) return;
  el.className = "sc-state sc-" + kind;
  el.textContent = kind === "saving" ? "Saving…"
    : kind === "saved" ? "Saved " + when
    : kind === "failed" ? "⚠️ NOT SAVED — still trying. Your words are safe in this box."
    : "";
}

function scCounts(text) {
  const el = $("sc-counts");
  if (!el) return;
  const words = (text.trim().match(/\S+/g) || []).length;
  // HeyGen's text variable caps at 10,000 characters and our scripts run ~7,000,
  // so the character count is operational, not decoration. Duration drives the
  // credit cost of the render.
  el.textContent = words + " words · " + text.length + " characters · about "
    + (words / 150).toFixed(1) + " min spoken";
}

/* THE DEDICATED WRITER — and it exists because `writeEpisode()` cannot be used.
 * writeEpisode ends with `await loadAll()` — a full refetch of every episode AND
 * every message, plus a full rebuild, EVERY THREE SECONDS WHILE SHE TYPES. And
 * `if (inflight.has(k)) return false;` DISCARDS a concurrent save rather than
 * queueing it: correct for a double-clicked button, silently lost keystrokes for
 * autosave. (REVIEW §2.2.)
 *
 * So: no loadAll(), last-write-wins, and ONE QUEUED TRAILING SAVE — if a save is
 * on the wire and she keeps typing, the newest text goes as soon as the wire is
 * free. Never dropped. */
async function scSave() {
  if (!SC_EP) return;
  if (scLocked(SC_EP)) return;          // approved words are frozen, not editable
  const text = $("sc-text").value;
  if (text === SC_LAST_SAVED) return;
  if (SC_INFLIGHT) { SC_PENDING = true; return; }
  SC_INFLIGHT = true;
  scState("saving");
  try {
    const patch = { script_snapshot: text, updated_at: new Date().toISOString() };
    // Her FIRST save takes ownership of the words. From here the engine must not
    // overwrite them — it raises a flag and asks instead.
    if (!SC_EP.script_edited_by_human_at) {
      patch.script_edited_by_human_at = new Date().toISOString();
      SC_EP.script_edited_by_human_at = patch.script_edited_by_human_at;
    }
    const { error } = await db.from("episodes").update(patch).eq("id", SC_EP.id);
    if (error) throw error;
    SC_LAST_SAVED = text;
    scState("saved", new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }));
    // A VERSION BOUNDARY, NOT A KEYSTROKE. ~5 minutes of active editing.
    if (Date.now() - SC_VERSION_AT > 300000) await scVersion("human", "tick");
  } catch (e) {
    scState("failed");
    // Keep trying, keep the text. Backoff is deliberate: a flaky line recovers.
    setTimeout(scSave, 5000);
  } finally {
    SC_INFLIGHT = false;
    if (SC_PENDING) { SC_PENDING = false; scSave(); }
  }
}

/* ONE CONTINUOUS DOCUMENT — and it needs JavaScript, which the CSS assumed away.
 *
 * The spec asks for "full height, scrolls as one continuous document — not
 * paginated, not a textarea with its own tiny scrollbar". A <textarea> DOES NOT
 * GROW WITH ITS CONTENT, so `overflow:hidden` on it did not make the page scroll
 * — it CLIPPED the script and made the rest unreachable.
 *
 * Found by the scroll case in test_board_bug1: the wrapper would only scroll 68px
 * on a 400-line script. Its sibling assertion ("survives three refreshes") passed
 * on 68 == 68 — a green that meant nothing, caught only because that case checks
 * the panel can be scrolled AT ALL before checking the scroll survives. */
function scGrow() {
  const ta = $("sc-text");
  if (!ta) return;
  ta.style.height = "auto";
  ta.style.height = ta.scrollHeight + "px";
}

function scTyped() {
  const text = $("sc-text").value;
  scGrow();
  scCounts(text);
  clearTimeout(SC_TIMER);
  // 3 SECONDS, NOT 2. The spec said ~2s; the build plan raised it with a reason —
  // "15 KB every two seconds on a flaky line is chatter". Jodie confirmed 3s.
  SC_TIMER = setTimeout(scSave, 3000);
}

/* INSERT-ONLY HISTORY. Never an update, never a delete — the table has no RLS
 * policy for either, so there is no path even by accident. */
async function scVersion(author, reason) {
  if (!SC_EP) return;
  const text = $("sc-text").value;
  try {
    await db.from("script_versions").insert({
      episode_id: SC_EP.id, script: text, author: author, reason: reason,
    });
    SC_VERSION_AT = Date.now();
  } catch (e) { /* history is best-effort; never block her typing on it */ }
}

/* 🔴 APPROVAL FREEZES THE SCRIPT — and the way back is part of the same feature.
 *
 * Edit freely BEFORE approval, unlimited, which is better than the one shot A8
 * gave her. Press approve and it locks: no concurrent edit while the engine
 * reads, no "which version is being built", no drift check. That single decision
 * deletes a whole class of problem.
 *
 * ⚠️ A LOCK WITH NO WAY BACK STRANDS HER ON THE FIRST TYPO SPOTTED AFTERWARDS —
 * exactly as EP15's title did. So "unlock and re-approve" ships WITH the lock,
 * never after it. It is a recorded, deliberate act: it writes a version boundary
 * and clears the approval so she approves again with her eyes open. That is her
 * changing her mind, which is legitimate — not drift, which is the thing the old
 * check existed to catch.
 *
 * 🚫 SCOPED NARROWLY, BY RULING (Jodie, 8 Aug 2026): this is ONLY the way back
 * from the words/approval lock the editor creates. It is NOT a general
 * "send it back a stage" control — that touches every card and means something
 * different at each stage, and it is its own later piece with its own design. */
function scLocked(ep) {
  // Once the engine has it, the words Gordon was given are the words. Before that, a change is
  // hers to make, and it simply gets checked again.
  if (autoStarted(ep)) return ep.status !== "queued";
  return !!(ep && ep.title_approved && ep.script_read);
}

async function scUnlock() {
  if (!SC_EP) return;
  if (!confirm("Unlock the script so you can edit it again?\n\n"
    + "This clears your approval — you'll be asked to approve the words once "
    + "more when you're happy. Nothing is deleted.")) return;
  await scVersion("approve", "before-unlock");
  try {
    await db.from("episodes").update({
      script_read: false,
      updated_at: new Date().toISOString(),
    }).eq("id", SC_EP.id);
    SC_EP.script_read = false;
    scApplyLock();
  } catch (e) {
    scState("failed");
  }
}

/* The lock is applied to the SURFACE, not enforced by hiding a button — a
 * readonly textarea still shows the words, still scrolls, still copies. She can
 * always READ what was approved. */
function scApplyLock() {
  const locked = scLocked(SC_EP);
  const ta = $("sc-text");
  ta.readOnly = locked;
  $("sc-revert").hidden = locked;
  $("sc-unlock").hidden = !locked || autoStarted(SC_EP);
  $("sc-lockmsg").hidden = !locked;
  ta.classList.toggle("sc-readonly", locked);
}

async function openScript(id) {
  const ep = (EPISODES || []).find((e) => e.id === id);
  if (!ep) return;
  SC_EP = ep;
  SCRIPT_OPEN = true;
  const text = ep.script_snapshot || "";
  SC_LAST_SAVED = text;
  SC_VERSION_AT = Date.now();
  $("sc-title").textContent = (ep.ep_number != null ? "EP" + ep.ep_number + " — " : "")
    + (ep.title || "Untitled");
  $("sc-text").value = text;
  scCounts(text);
  scState("");
  scApplyLock();
  $("board").hidden = true;
  $("script").hidden = false;
  /* 🔴 GROW AFTER IT IS ON SCREEN, NEVER BEFORE. scGrow() reads scrollHeight, and a
   * HIDDEN element reports 0 — so growing here used to set height:0px, CSS
   * `min-height:100%` then gave the box the wrapper's height, and `overflow:hidden`
   * clipped everything past it. On EP19's 1,770-word script that left 4,377px of the
   * document unreachable by any gesture: Jodie could see a middle portion and could
   * not scroll to her own first or last line.
   *     THE FUNCTION WAS ALWAYS RIGHT. IT WAS CALLED AT A MOMENT WHEN THE ANSWER
   *     DID NOT EXIST YET — measuring a box the browser had not laid out.
   * Proved in headless Chromium against the real script; a unit test cannot see it. */
  scGrow();
  $("sc-text").focus();
  await scVersion("human", "open");
  // "Back to what Claude Code wrote" is the FIRST version, however many edits
  // deep she is. Fetched once on open so the button is always one click.
  try {
    const { data } = await db.from("script_versions").select("script,author,created_at")
      .eq("episode_id", ep.id).order("created_at", { ascending: true }).limit(1);
    SC_ORIGINAL = (data && data[0]) ? data[0].script : text;
  } catch (e) { SC_ORIGINAL = text; }
}

async function closeScript() {
  clearTimeout(SC_TIMER);
  await scSave();
  await scVersion("human", "close");
  SCRIPT_OPEN = false;
  SC_EP = null;
  $("script").hidden = true;
  $("board").hidden = false;
  await loadAll();
}

/* NOTHING IN THE EDITOR IS DESTRUCTIVE. Reverting does not delete the edits it
 * replaces — it writes the original back as a NEW state, and every version she
 * passed through is still in the table. There is no action here that loses text. */
async function scRevert() {
  if (SC_ORIGINAL == null) return;
  if (!confirm("Put back the script exactly as Claude Code first wrote it?\n\n"
    + "Your edits are not deleted — every version is kept.")) return;
  await scVersion("human", "before-revert");
  $("sc-text").value = SC_ORIGINAL;
  scCounts(SC_ORIGINAL);
  await scSave();
}

// ── auth ─────────────────────────────────────────────────────────────────
$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const email = $("email").value.trim();
  toast("login-toast", "Sending your link…", true);
  const { error } = await db.auth.signInWithOtp({
    email,
    options: {
      emailRedirectTo: window.location.origin + window.location.pathname,
      // Allow-list only: never provision a new account. An address that isn't one of
      // the three pre-created users gets no link (and RLS would block it anyway).
      shouldCreateUser: false,
    },
  });
  if (error) {
    // shouldCreateUser:false makes Supabase reject unknown emails ("Signups not allowed").
    const denied = /signup|not allowed|otp_disabled/i.test(error.message);
    toast("login-toast", denied
      ? "That email isn’t set up for the studio. Ask Jodie to add you."
      : "Couldn’t send it: " + error.message, false);
  } else {
    toast("login-toast", "Check " + email + " for a login link, then come back here.", true);
  }
});

$("logout").addEventListener("click", async () => {
  if (channel) { db.removeChannel(channel); channel = null; }
  await db.auth.signOut();
});

$("refresh").addEventListener("click", () => loadAll());

// ── the editor's own wiring, outside #lanes so it is bound ONCE ─────────────
// Handlers on #lanes must be delegated because that node is rebuilt every 30s.
// These elements are never rebuilt, so they take ordinary listeners — which is
// the point of the panel living out here.
$("sc-close").addEventListener("click", () => closeScript());
$("sc-revert").addEventListener("click", () => scRevert());
$("sc-unlock").addEventListener("click", () => scUnlock());
$("sc-text").addEventListener("input", scTyped);

/* WARN BEFORE LEAVING WITH ANYTHING UNSAVED. The debounce means there is always
 * a window — up to three seconds — where her last sentence is only in the box. */
window.addEventListener("beforeunload", (e) => {
  if (SCRIPT_OPEN && $("sc-text").value !== SC_LAST_SAVED) {
    e.preventDefault();
    e.returnValue = "";
  }
});

// ── start a new episode ──────────────────────────────────────────────────
$("start-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("urlin"), btn = $("startbtn");
  let url = (input.value || "").trim();
  if (!url) { toast("toast", "Paste an article link first.", false); return; }
  if (url.indexOf("http") !== 0) url = "https://" + url;

  /* B6 — SAY NO AT THE PASTE, NOT EIGHTEEN STEPS IN.
   * A wrong link costs a claim, a capture, a commission and a halt before anybody finds
   * out, and both of these are knowable the instant it is pasted: the host is in the
   * string, and every episode already on the rail is in memory.
   * ⚠️ THINNESS IS DELIBERATELY NOT CHECKED HERE. It needs the article's TEXT, the board
   * cannot fetch another origin (CORS), and a guess from the URL would be a warning that
   * is wrong half the time — which is the thing this studio refuses to ship. It belongs
   * to capture, where the text actually exists. Said out loud so nobody reads this as
   * covering it. */
  const bad = articleUrlProblem(url);
  if (bad) { toast("toast", bad, false); input.focus(); return; }

  btn.disabled = true; btn.textContent = "Adding…";
  try {
    // ep_number = max + 1 (two-ways are on the rail now, so nothing is skipped)
    const { data: maxRows, error: maxErr } = await db.from("episodes")
      .select("ep_number").order("ep_number", { ascending: false, nullsFirst: false }).limit(1);
    if (maxErr) throw maxErr;
    const nextNum = nextEpNumber(maxRows && maxRows[0] && maxRows[0].ep_number);
    const title = slugToTitle(url);
    /* THE TWO-PERSON TICK (migration 009). A two-way goes on the rail at `queued` with
     * format 'two-way', which the engine never claims (rail.SINGLE_ONLY); its folder
     * and capture are made by Claude Code's runner the first time it sees the row —
     * a browser cannot reach the Drive or fetch the article. */
    const twoWay = !!($("twowayin") && $("twowayin").checked);
    const row = { title, source_url: url, status: "queued", ep_number: nextNum,
                  created_by: SESSION?.user?.email || "studio" };
    if (twoWay) {
      row.format = "two-way";
      /* No `readers` here: at paste time nobody knows who WROTE it. The runner writes the
       * episode's own readers once it has split the article (EP66, 23 Dec 2026, showed
       * "BB: Gordon, BM: Steve" for an article by Denton Jardine and The Optimist). */
      row.twoway = { stage: 1, step: "pasted", gate: null };
    }

    const { error } = await db.from("episodes").insert(row);
    if (error) throw error;

    input.value = "";
    if ($("twowayin")) $("twowayin").checked = false;
    toast("toast", 'Queued PP-EP' + nextNum + (twoWay ? " (two-person)" : "") + ' — "' +
          title + '".' + (twoWay ? " Start it in Claude Code: /two-way EP" + nextNum : ""),
          true);
    await loadAll();
  } catch (err) {
    toast("toast", "Could not add it: " + err.message, false);
  } finally {
    btn.disabled = false; btn.innerHTML = "Build episode &rarr;";
  }
});

/* ALL FOUR TICKED MEANS READY, WHATEVER ORDER THE TICKS LANDED IN (EP75, 29 Dec 2026).
 * The approve click decides "was that the fourth?" from this page's copy of the episode. EP75's
 * last two ticks were seven seconds apart and the refresh between them had not come back, so the
 * fourth click still saw the third one missing. All four were saved and nothing moved it on.
 * So every refresh asks the saved row instead. It only moves the status: it never sets a tick, and
 * the write itself says "only if all four are still ticked", so an Undo in between wins. */
async function settleApprovals() {
  for (const ep of EPISODES) {
    if (ep.status !== "awaiting_approval" || !APPROVALS.every((a) => ep[a.field] === true)) continue;
    const k = ep.id + ":settle";
    if (inflight.has(k)) continue;
    inflight.add(k);
    try {
      let q = db.from("episodes").update({ status: "ready", progress_step: null })
        .eq("id", ep.id).eq("status", "awaiting_approval");
      for (const a of APPROVALS) q = q.eq(a.field, true);
      const { data, error } = await q.select("id");
      if (!error && data && data.length) {
        ep.status = "ready";
        ep.progress_step = null;
        toast("toast", "All four approved — ready to publish.", true);
      }
    } finally { inflight.delete(k); }        // a failed write is tried again at the next refresh
  }
}

// ── load ─────────────────────────────────────────────────────────────────
async function loadAll() {
  harvestDrafts();
  const { data, error } = await db.from("episodes").select("*")
    .order("ep_number", { ascending: false, nullsFirst: false })
    .order("created_at", { ascending: false });

  if (error) {
    $("count").textContent = "";
    $("lanes").innerHTML = '<div class="error">Could not reach the database.<br><small>' +
      esc(error.message) + "</small></div>";
    setLive(false);
    return;
  }
  EPISODES = data || [];
  await settleApprovals();
  pruneCoverAsked();

  // One query for every thread, rather than one per card.
  MSGS = new Map();
  if (EPISODES.length) {
    const { data: msgs } = await db.from("messages").select("*")
      .in("episode_id", EPISODES.map((e) => e.id))
      .order("created_at", { ascending: true });
    (msgs || []).forEach((m) => {
      if (!MSGS.has(m.episode_id)) MSGS.set(m.episode_id, []);
      MSGS.get(m.episode_id).push(m);
    });
  }

  renderBoard();
  setLive(true);
  $("updated").textContent = "Updated " +
    new Date().toLocaleTimeString("en-AU", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function setLive(ok) {
  $("livedot").className = "livedot" + (ok ? "" : " off");
  $("livetext").textContent = ok ? "Live · connected to your database" : "Connection lost";
}

// ── render ───────────────────────────────────────────────────────────────
/* ═══════════════════════════════════════════════════════════════════════════
 * THE REFRESH MUST NOT DESTROY WHAT A HUMAN IS EDITING.  (Slice 1 of the editor.)
 *
 * `renderBoard()` does `host.innerHTML = out` every 30 seconds. That does not
 * merely reset values — IT DESTROYS THE NODES. `restoreDrafts()` puts back
 * `.value` and nothing else, so caret, selection, scroll and THE BROWSER'S UNDO
 * STACK all die with the element.
 *
 * ⚠️ AND SAVE-AND-RESTORE CANNOT FIX IT. Caret, selection and scroll can be
 * replayed; UNDO CANNOT — it belongs to the destroyed node and no API exposes
 * it. So the only fix that delivers all four is TO NOT DESTROY THE NODE.
 *
 * WHAT IT COST WHEN IT BIT (EP16, 5 Aug 2026): the saved script-Doc URL was 168
 * characters — `https://docs.goog` + the entire correct URL + `le.com/…`. An
 * INSERTION AT OFFSET 17. The value had been restored and THE CARET HAD NOT, so
 * her next paste landed inside the old string. A wipe is visible; a moved caret
 * silently corrupts whatever is typed next.
 *
 * DIRTY, NOT MERELY FOCUSED. Jodie had ALT-TABBED AWAY when it happened, so a
 * focus-only test would have missed it exactly when it mattered.
 *
 * 🔒 WHY PAUSING IS SAFE, AND THE CONDITION IT RESTS ON:
 * `renderBoard()`'s only destructive write is `#lanes`. The script editor is a
 * SEPARATE ROUTE (a sibling of `#board`, like `#login`), so the poll never
 * rebuilds it. Therefore pausing only ever covers SHORT board edits — a hook, a
 * byline, a publish field: seconds to a minute. A board a minute stale is not a
 * problem. **If the editor is ever moved INSIDE `#lanes`, this reasoning breaks
 * and pausing would blind the operator for twenty minutes at a stretch.**
 *
 * 📌 NOTE FOR WHOEVER BUILDS SLICE 4 — NOT A FAULT TODAY, READ IT BEFORE YOU START.
 * WHILE THE BOARD IS PAUSED, THE SCRIPT PANEL IS FROZEN TOO. It lives inside
 * `#lanes`, so a dirty field holds the whole card, script and all.
 *
 * Normally harmless: a script does not change during a gate. **It changed twice
 * during EP17's gate** (Jodie amended the midroll line while sitting at it), and
 * the trap that opens is small but exact — she would have gone on reading the
 * pre-amendment words and approved having read a version that is not what gets
 * built. THE GATE'S WHOLE MEANING IS THAT SHE READ WHAT GETS BUILT. Handled that
 * night by asking her to reload BEFORE reading and before touching a field.
 *
 * ⚠️ WHEN SLICE 4 LANDS THIS STOPS BEING THEORETICAL, because then SHE is the one
 * changing the script while the pause is active, every time. Think it through
 * then: a paused card that is also the thing being edited needs to distinguish
 * "do not clobber what she is typing" from "do not hide what she is approving".
 * ═══════════════════════════════════════════════════════════════════════════ */

/* Anything the operator has touched since it was last saved. Delegated, so it
 * covers fields that do not exist yet — no list to maintain. */
document.addEventListener("input", (e) => {
  const el = e.target;
  if (!el || !el.id || !$("lanes")?.contains(el)) return;
  if (el.type === "checkbox" || el.type === "radio" || el.type === "file") return;
  UI.dirty.add(el.id);
}, true);

/* A human-readable name for a field, ASKED OF THE FIELD rather than kept in a
 * map keyed on id prefixes. A map would be a list somebody maintains, and the
 * next field added would be described as "a field" without anyone noticing. */
function fieldLabel(id) {
  const el = $(id);
  if (!el) return "";
  // 🔴 NO PLACEHOLDER FALLBACK. Found by driving the real board, 6 Aug 2026:
  // the script-Doc field has no label and its placeholder is a SAMPLE URL, so
  // the banner read "unsaved changes to https://docs.google.com/document/d/…".
  // A placeholder is an example VALUE, not a name — echoing it is neither
  // honest nor specific, and it puts a URL in the operator's box, which
  // docs/PP-operator-box-rule.md forbids outright.
  const lab = (el.labels && el.labels[0] && el.labels[0].textContent) ||
    el.getAttribute("aria-label") || "";
  return lab.trim().replace(/[:*]\s*$/, "").toLowerCase();
}

function editingNow() {
  return [...UI.dirty].filter((id) => $(id));
}

/* Episodes that have raised a flag since the last time the board was drawn. */
function newlyFlagged() {
  return EPISODES.filter((e) => e.needs_look && !LAST_FLAGS.get(e.id));
}

function rememberFlags() {
  LAST_FLAGS = new Map(EPISODES.map((e) => [e.id, !!e.needs_look]));
}

/* The banner lives OUTSIDE `#lanes`, so `host.innerHTML` never touches it —
 * which is what lets a halt reach the operator WITHOUT rebuilding the field she
 * is typing in. The flag and the edit are not in competition. */
function pauseBanner(fields, flagged) {
  let bar = $("pausebar");
  if (!bar) {
    bar = document.createElement("div");
    bar.id = "pausebar";
    bar.className = "pausebar";
    $("lanes").parentNode.insertBefore(bar, $("lanes"));
  }
  if (!fields.length) { bar.hidden = true; bar.innerHTML = ""; return; }
  bar.hidden = false;
  // SAY WHAT IS PAUSED AND WHY, NAMING THE FIELD. A deliberate pause is only
  // different from the board describing the past as the present if it SAYS so.
  const names = [...new Set(fields.map(fieldLabel).filter(Boolean))];
  const what = names.length ? names.join(" and ")
    : (fields.length === 1 ? "a box you are filling in" : "boxes you are filling in");
  let msg = '<span class="pausebar-msg">Not updating while you have unsaved ' +
    "changes to " + esc(what) + ".</span>";
  // 🔴 A PAUSED BOARD MUST STILL BREAK THROUGH FOR A NEW FLAG. A stale picture
  // is a small cost; a hidden halt costs an hour, or a night.
  if (flagged.length) {
    msg = '<strong class="pausebar-flag">' +
      esc(flagged.map((e) => "PP-EP" + (e.ep_number ?? "?")).join(", ")) +
      (flagged.length === 1 ? " needs a look — it stopped just now."
        : " need a look — they stopped just now.") + "</strong> " + msg;
  }
  bar.innerHTML = msg +
    '<button type="button" id="pause-refresh" class="pausebar-btn">Refresh anyway</button>';
  $("pause-refresh").onclick = () => { UI.dirty.clear(); renderBoard(true); };
}

/* Which episodes had a script last time we looked. A script ARRIVING is the one
 * change the pause below must not swallow — see refreshSeatedCards(). */
let LAST_SCRIPTED = new Map();

/* 🔴 A SCRIPT ARRIVING MUST REACH HER EVEN WHILE THE BOARD IS PAUSED.
 * renderBoard() bails whenever ANY field is dirty — the C1 pause that protects her
 * typing — and that is right. But it froze the WHOLE board, so when EP19's script
 * seated while she had touched a hook box on another card, the card never changed and
 * she reloaded to find it. The machine had done the work and the screen kept it secret.
 *     THE PAUSE PROTECTS THE NODE SHE IS IN. IT WAS PROTECTING EVERY OTHER NODE TOO.
 * So: refresh ONLY the cards whose script just arrived, and ONLY when nothing dirty
 * lives inside them. Her card is never touched, and the fix cannot reach it by
 * construction — it asks each card whether it contains a dirty field.
 * Reproduced and proved in headless Chromium; the clean idle case always worked, which
 * is why this hid. */
/* The word a box is ASKING FOR, given the episode it sits on: `pe-hook-ep-19` on
 * episode `ep-19` is asking for the hook, and so is `w-hook-ep-19`. Derived from the
 * id rather than kept in a map of gate prefixes — a map would be a list somebody
 * maintains, and a third gate that asks for the hook would silently not be covered.
 * The episode id is passed in because it contains dashes itself (`ep-19`), so the id
 * cannot be split on "-" without knowing where the tail starts. */
function wordAsked(inputId, epId) {
  const tail = "-" + epId;
  if (!inputId || !inputId.endsWith(tail)) return "";
  const head = inputId.slice(0, -tail.length);        // "pe-hook"
  const cut = head.indexOf("-");
  return cut < 0 ? "" : head.slice(cut + 1);          // "hook"
}

function refreshSeatedCards() {
  EPISODES.forEach((ep) => {
    if (!ep.script_snapshot || LAST_SCRIPTED.get(ep.id)) return;
    const node = document.querySelector('[data-card="' + CSS.escape(ep.id) + '"]');
    if (!node) return;
    /* 🔴 THE REBUILT CARD ASKS FOR THE SAME WORD IN A DIFFERENT BOX — AND THE FIRST
     * VERSION OF THIS DROPPED WHAT SHE HAD TYPED ON THE FLOOR.
     * A script arriving is exactly what makes packagingEntryPending() go false
     * (hasWordsToRead() becomes true), so the card flips from the entry step to the
     * words gate IN THE SAME REBUILD that seats the script. `pe-hook-ep-19` ceases to
     * exist and `w-hook-ep-19` takes its place, empty — because the hook was never
     * saved, which is the whole reason she was typing it. restoreDrafts() then looked
     * for a box that was gone and put the value nowhere.
     *     SO THE HALF-TYPED HOOK VANISHED AT THE MOMENT THE SCRIPT ARRIVED, and the
     * pause that exists to protect her typing was still on while it happened.
     * Caught by test_board_editor_browser in a real browser ("was 'x', now None");
     * the value loss is invisible to any check that only asks "did the script show".
     * ⚠️ AND D1 IS WHAT MAKES IT BITE. The tab-return refetch calls this the instant
     * she comes back, so the losing case is the ordinary one: type a hook, alt-tab
     * away to fetch something, the script seats while you are gone, come back.
     * Carried ONLY into an empty box: a box the server has since filled holds the
     * saved truth, and this must not overwrite it. */
    const carry = new Map();
    node.querySelectorAll("input[id], textarea[id]").forEach((i) => {
      if (i.type === "checkbox" || i.type === "radio" || i.type === "file") return;
      const word = wordAsked(i.id, ep.id);
      if (word && i.value && UI.dirty.has(i.id)) carry.set(word, { from: i.id, value: i.value });
    });
    /* ⚠️ THE CARD SHE IS TYPING IN IS USUALLY THE VERY ONE. The words gate puts the
     * hook, byline and title boxes on the SAME card as the script, so "refresh every
     * card except hers" — the first version of this — skipped exactly the case that
     * sent her to the reload button. Proved by reproducing it: the dirty field was
     * `w-hook-ep-19` and the script was EP19's.
     * So the card IS rebuilt, and what she would have lost is put back: the typed
     * value (restoreDrafts, which exists for this) and the caret, captured first.
     * Losing a caret is a smaller harm than a script she cannot see. */
    const act = document.activeElement;
    const focusId = act && node.contains(act) ? act.id : null;
    const at = focusId && act.selectionStart != null
      ? [act.selectionStart, act.selectionEnd] : null;
    node.outerHTML = cardFor(ep);
    restoreDrafts();
    /* Put each carried word into whichever box now asks for it. The box she was IN
     * becomes the box she is in, so `focusId` is re-pointed too — otherwise the caret
     * would be restored into an element that no longer exists and focus would fall
     * back to <body> mid-sentence. */
    let landedFocus = focusId;
    if (carry.size) {
      const fresh = document.querySelector('[data-card="' + CSS.escape(ep.id) + '"]');
      fresh && fresh.querySelectorAll("input[id], textarea[id]").forEach((i) => {
        if (i.type === "checkbox" || i.type === "radio" || i.type === "file") return;
        const got = carry.get(wordAsked(i.id, ep.id));
        if (!got || got.from === i.id || i.value) return;   // never overwrite a filled box
        i.value = got.value;
        // It is still unsaved, so it must still pause the board — under its NEW id.
        // editingNow() drops ids whose element is gone, so leaving the old mark behind
        // would quietly end the pause on work that is still unsaved.
        UI.dirty.delete(got.from);
        UI.words.delete(got.from);
        UI.dirty.add(i.id);
        UI.words.set(i.id, got.value);
        if (landedFocus === got.from) landedFocus = i.id;
      });
    }
    if (landedFocus) {
      const back = $(landedFocus);
      if (back) {
        back.focus();
        // The caret goes back where it was, or to the END of a value that has just
        // moved house — she was typing that word and can carry on typing it.
        const pos = landedFocus === focusId && at
          ? at : [back.value.length, back.value.length];
        if (back.setSelectionRange) {
          try { back.setSelectionRange(pos[0], pos[1]); } catch (e) { /* not a text box */ }
        }
      }
    }
  });
}

function rememberScripts() {
  LAST_SCRIPTED = new Map(EPISODES.map((e) => [e.id, !!e.script_snapshot]));
}

/* 🔴 (b) A NEW COVER PAIR MUST REACH HER EVEN WHILE THE BOARD IS PAUSED (EP53, 30 Sep).
 * The same shape as refreshSeatedCards: the pause protects the node she is typing in,
 * and it was also hiding round 2 — so a card whose cover round, cover pictures or cover
 * request changed is rebuilt on its own, and whatever she had typed is put back by
 * restoreDrafts(). Everything else stays paused. */
let LAST_COVERS = new Map();

function coverSig(e) {
  return coverPairKey(e) + "|" + (e.cover_more_requested_at || "") + "|" +
    (UI.coverAsked.has(e.id) ? "asked" : "");
}

function refreshCoverCards() {
  EPISODES.forEach((ep) => {
    const was = LAST_COVERS.get(ep.id);
    if (was === undefined || was === coverSig(ep)) return;
    const node = document.querySelector('[data-card="' + CSS.escape(ep.id) + '"]');
    if (!node) return;
    node.outerHTML = cardFor(ep);
    restoreDrafts();
  });
}

function rememberCovers() {
  LAST_COVERS = new Map(EPISODES.map((e) => [e.id, coverSig(e)]));
}

/* What a PAUSED board still rebuilds: a card whose script has just been seated, and a
 * card whose cover pair has just changed. Nothing else. */
function refreshArrivedCards() {
  refreshSeatedCards();
  refreshCoverCards();
  rememberCovers();
}

/* ═══ "WAITING ON YOU" — EVERY TURN THAT IS HERS, OLDEST FIRST (Jodie, 23 Nov 2026) ═══
 * "With three episodes on the board she needs to see at a glance which one is waiting
 * for her." One row per thing she is being asked, read from the rail every render —
 * DERIVED, NEVER STORED, so it cannot outlive the gate by one poll. An episode waiting
 * only for the MACHINE (another episode's heavy turn, HeyGen cooking) is not here: the
 * strip is her queue, and padding it with the machine's waits is how a queue stops
 * being read. A published episode is never in it, whatever stale field it carries. */
const FLAG_ASKS = {
  cards_render: "look at the title card",
  listen_check: "listen to Gordon's render",
  thumbnail: "look at the thumbnail",
};

function yourTurns(ep) {
  if (!ep || ep.status === "published") return [];
  if (isTwoWay(ep)) {
    const tw = ep.twoway || {};
    return tw.gate && !twoWayWordsAnswered(ep) ? [{ ep, what: TWOWAY_GATES[tw.gate] || tw.gate,
                        since: tw.gate_since || null }] : [];
  }
  const bs = ep.build_state || {};
  const o = bs.order || {};
  if (ep.needs_look) {
    const step = bs.flag_step || (bs.current || {}).step;
    if (askingToListen(ep)) return [{ ep, what: "listen to Gordon's video", since: bs.flag_since || null }];
    return [{ ep, what: FLAG_ASKS[step] || "have a look — something needs you",
              since: bs.flag_since || null }];
  }
  if (engineStopped(ep)) return [];          // the card says so; nothing for her to click
  if (autoToStart(ep)) return [{ ep, what: autoMissing(ep).length ? "fill in the boxes, then start it"
                                                                  : "press start when you're ready",
                                 since: ep.created_at || null }];
  if (packagingEntryPending(ep)) return [{ ep, what: "write the hook and byline",
                                           since: ep.created_at || null }];
  if (wordsGatePending(ep)) return [{ ep, what: "read and approve the script",
                                      since: ep.updated_at || null }];
  const out = [];
  if (pasteNeeded(ep)) {
    out.push({ ep, what: "start Gordon's render in HeyGen",
               since: o.render_offered_at || null });
  }
  if (ep.status === "awaiting_cover" ||
      ((ep.status === "building" || ep.status === "rendering") && coverPickOpen(ep))) {
    out.push({ ep, what: "pick a cover", since: o.covers_ready_at || null });
  }
  if (ep.status === "awaiting_approval") out.push({ ep, what: "the four approvals",
                                                    since: ep.finished_at || null });
  if (ep.status === "ready") out.push({ ep, what: "publish", since: ep.updated_at || null });
  return out;
}

function waitingOnYou(eps) {
  const all = [].concat(...(eps || []).map(yourTurns));
  const t = (i) => (i.since ? new Date(i.since).getTime() : Infinity);
  return all.sort((a, b) => t(a) - t(b) ||
                            (a.ep.ep_number || 0) - (b.ep.ep_number || 0));
}

function stripHtml(items) {
  if (!items.length) {
    return '<section class="yourturn none"><h2>Waiting on you</h2>' +
           "<p>Nothing is waiting on you right now.</p></section>";
  }
  return '<section class="yourturn"><div class="lane-head"><h2>Waiting on you</h2>' +
    '<span class="n">' + items.length + "</span></div><ol>" +
    items.map((i) => {
      const num = i.ep.ep_number != null ? "PP-EP" + i.ep.ep_number : "PP-EP?";
      const how = i.since ? ago(i.since) : "";
      return '<li><span class="epnum">' + esc(num) + "</span> " +
        '<span class="yt-what">' + esc(i.what) + "</span>" +
        '<span class="yt-title"> · ' + esc(i.ep.title || "Untitled") + "</span>" +
        (how ? '<span class="yt-since">waiting ' + esc(how) + "</span>" : "") + "</li>";
    }).join("") + "</ol></section>";
}

function renderBoard(force) {
  const editing = force ? [] : editingNow();
  if (editing.length) {
    pauseBanner(editing, newlyFlagged());
    refreshArrivedCards();        // a script arriving is not "the node she is in"
    rememberScripts();
    tickTimers();
    return;                       // the node she is in is never touched
  }
  rememberScripts();
  rememberCovers();
  pauseBanner([], []);
  rememberFlags();
  const host = $("lanes");
  if (!EPISODES.length) {
    $("count").textContent = "";
    host.innerHTML = '<div class="empty">No episodes on the rail yet. ' +
      "Paste an article link above to start one.</div>";
    return;
  }
  const n = EPISODES.length;
  $("count").innerHTML = "<span>" + n + "</span> " +
    (n === 1 ? "episode on the rail" : "episodes on the rail");

  let out = stripHtml(waitingOnYou(EPISODES));
  for (const lane of LANES) {
    // Words-gate episodes are a HUMAN step, so they surface in "Your turn"
    // rather than sitting invisibly in Waiting.
    const eps = EPISODES.filter((e) => isTwoWay(e) ? twoWayLane(e) === lane.title :
      lane.title === "Your turn"
        ? (lane.statuses.includes(e.status) || wordsGatePending(e) ||
           packagingEntryPending(e))
        : lane.title === "Waiting"
          ? (e.status === "queued" && !wordsGatePending(e) &&
             !packagingEntryPending(e))
          : lane.statuses.includes(e.status));
    if (!eps.length) continue;
    out += '<section class="lane"><div class="lane-head">' +
      "<h2>" + esc(lane.title) + '</h2><span class="n">' + eps.length + "</span></div>" +
      '<div class="grid">' + eps.map(cardFor).join("") + "</div></section>";
  }
  // Any status outside the contract still has to be visible, not silently dropped.
  const known = LANES.flatMap((l) => l.statuses);
  const orphans = EPISODES.filter((e) => !isTwoWay(e) && !known.includes(e.status));
  if (orphans.length) {
    out += '<section class="lane"><div class="lane-head"><h2>Unknown status</h2>' +
      '<span class="n">' + orphans.length + "</span></div>" +
      '<div class="grid">' + orphans.map(cardFor).join("") + "</div></section>";
  }
  host.innerHTML = out;
  restoreDrafts();
  tickTimers();
}

/* ═══ A TWO-WAY'S WORDS ARE READ AND APPROVED HERE (Jodie, 23 Dec 2026) ═══════════
 * "She reads and approves a two-way's script ON THE BOARD, the same as a single
 * episode. Make this the standard for every new two-way." Until then a two-way's card
 * had nothing to click and the words were approved in chat.
 *
 * WHAT SHE READS IS WHAT THE RUNNER POSTED: `script_snapshot` — the whole episode in
 * film order, every piece labelled GORDON / STEVE, then the name chips and each change
 * to the article's own words — composed by engine/twoway_words.py with the same code
 * that writes the render scripts. Nothing is typed here.
 *
 * 🔒 HER APPROVAL IS OF THAT TEXT AND NO OTHER. The approve write is CONDITIONAL on
 * `script_sha256` — the hash the runner posted beside the text — so if the runner has
 * posted a new version since the card was drawn, the write lands on nothing and she is
 * told to read again. And before writing, the board hashes the text ACTUALLY ON SCREEN
 * and refuses if it is not the posted text. The runner checks the same hash again before
 * it writes a word as approved.
 *
 * Same tick ("I've read the script", the same handler and column as a single episode),
 * same approve, and a way to ask for a change (`script_notes`, which the runner records
 * as an open item). A single episode's card is untouched: none of this is reached
 * unless isTwoWay(ep). */
function twoWayWordsPending(ep) {
  const tw = ep.twoway || {};
  return isTwoWay(ep) && ep.status !== "published" && tw.gate === "words" &&
    !!(ep.script_snapshot || "").trim() && !!ep.script_sha256;
}

/* SHE HAS ANSWERED, AND THE RUNNER HAS NOT CAUGHT UP (Jodie, 24 Dec 2026). `twoway.gate`
 * is the runner's and only moves when it next runs, so the card went on saying "your turn"
 * after her click. The three fields are her click exactly as the runner reads it
 * (twoway_words.approved_row). A new text is posted with all three cleared, and asking for
 * a change clears them too, so the button comes back by itself in both cases. */
function twoWayWordsAnswered(ep) {
  return twoWayWordsPending(ep) && !!(ep.script_read && ep.title_approved && ep.words_approved_at);
}

/* Display only: the reader labels and section heads in bold. Markup is added BETWEEN
 * the escaped characters, never inside them, so the <pre>'s textContent is the posted
 * text exactly — which is what the approve handler hashes. */
function twoWayScriptHtml(text) {
  return esc(text).split("\n").map((ln) =>
    /^(?:[A-Z]+ — |THE SCRIPT, IN FILM ORDER|THE NAME CHIPS|CHANGES TO THE ARTICLE)/.test(ln)
      ? "<b>" + ln + "</b>" : ln).join("\n");
}

function gateTwoWayWords(ep) {
  const read = !!ep.script_read;
  const text = ep.script_snapshot || "";
  const words = text.split(/\s+/).filter(Boolean).length;
  let h = '<div class="gate"><h4>Your turn — read and approve the script</h4>' +
    '<p class="g-hint">Everything Gordon and Steve will say, in the order the film runs. ' +
    "Below it, the line under each name on the chips, and every change to the article's " +
    "own words, before and after. Nothing is rendered until you approve it here.</p>";
  h += '<div class="scriptbox" id="tw-script-' + ep.id + '">' +
    '<div class="sb-head">The script &middot; ' + words + " words &middot; Gordon and Steve, " +
    "in film order</div>" +
    '<pre data-sha="' + esc(ep.script_sha256 || "") + '">' + twoWayScriptHtml(text) +
    "</pre></div>";
  h += '<div class="wordsform"><label class="wf"><span>Title</span>' +
    '<input type="text" id="tw-title-' + ep.id + '" value="' + esc(ep.title || "") +
    '" placeholder="the episode title"></label></div>';
  const notes = (ep.script_notes || "").trim();
  if (notes) {
    h += '<p class="g-hint">You asked for a change: “' + esc(notes) + "”. It has gone to " +
      "Claude Code; the new version will appear here, and you read it again.</p>";
  }
  h += '<label class="tick"><input type="checkbox" data-act="script-read" data-ep="' + ep.id +
    '"' + (read ? " checked" : "") + "><span>I've read the script</span></label>";
  h += '<p style="margin-top:12px">' +
    '<button class="btn" data-act="approve-twoway-words" data-ep="' + ep.id + '"' +
    (read ? "" : " disabled") + ">Approve the script &rarr;</button>" +
    ' <span class="muted" data-tickhint="' + ep.id + '"' + (read ? " hidden" : "") +
    ">— tick “I’ve read the script” to enable</span></p>";
  h += '<div class="wordsform"><label class="wf"><span>Or ask for a change</span>' +
    '<textarea id="tw-change-' + ep.id + '" rows="3" placeholder="What should change?">' +
    "</textarea></label></div>" +
    '<p><button class="btn ghost" data-act="twoway-ask-change" data-ep="' + ep.id + '">' +
    "Ask for this change</button></p>";
  return h + "</div>";
}

/* The SHA-256 of a string, in hex — the same bytes Python hashes (UTF-8). */
async function sha256Hex(s) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/* A two-way's card: its stage, and which of Jodie's gates is waiting. Its only buttons are
 * the words gate's (above); the runner records every other answer. */
function twoWayCard(ep) {
  const tw = ep.twoway || {};
  const num = ep.ep_number != null ? "PP-EP" + ep.ep_number : "PP-EP?";
  const lane = twoWayLane(ep);
  // 🔴 A PUBLISHED EPISODE ASKS NOTHING (Jodie, 23 Nov 2026). The runner writes `twoway`
  // only while it runs, so EP57-59 went live still carrying "publish" and
  // "title_thumbnail" as their gate, and the card said Published AND "Waiting on you".
  // The STATUS is the rail's truth about the episode; a gate is only read before it.
  const answered = twoWayWordsAnswered(ep);
  const gate = (lane !== "Done" && tw.gate && !answered) ? (TWOWAY_GATES[tw.gate] || tw.gate) : "";
  const pill = lane === "Done" ? { label: "Published", cls: "ok" }
    : answered ? { label: "Approved — waiting for Claude Code to pick it up", cls: "wait" }
    : gate ? { label: "Your turn — " + gate, cls: "need" }
    : lane === "Waiting" ? { label: "Ready to start in Claude Code", cls: "wait" }
    : { label: "Claude Code working", cls: "work" };
  const stage = Number(tw.stage) || 1;
  const pct = lane === "Done" ? 100 : Math.round((stage - 1) / 5 * 100) + 5;
  const wordsHere = twoWayWordsPending(ep) && !answered;
  let h = '<article data-card="' + esc(ep.id) + '" class="card twoway' +
          (wordsHere ? " wide" : "") + '">';
  h += '<div class="toprow"><h3><span class="epnum">' + esc(num) + "</span> " +
       esc(ep.title || "Untitled") + '</h3><span class="pill ' + pill.cls + '">' +
       esc(pill.label) + "</span></div>";
  const readers = Object.values(tw.readers || {}).join(" and ");
  h += '<p class="twoway-tag">Two-person episode' + (readers ? " · read by " +
       esc(readers) : "") + "</p>";
  h += '<div class="bar' + (lane === "Done" ? " ok" : "") + '"><i style="width:' + pct +
       '%"></i></div>';
  h += '<div class="stage">' + (lane === "Done" ? "Published" :
       "Stage " + stage + " of 5 — " + esc(TWOWAY_STAGES[stage] || "") +
       (tw.step && tw.step !== "pasted" ? " · " + esc(tw.step) : "")) + "</div>";
  if (wordsHere) {
    h += '<div class="elapsed">Waiting on you' + (tw.gate_since ? " since " +
         esc(ago(tw.gate_since)) + " ago" : "") + ". Read the script below, then approve " +
         "it or ask for a change.</div>";
    h += gateTwoWayWords(ep);
  } else if (answered) {
    h += '<div class="elapsed">You approved the script ' + esc(ago(ep.words_approved_at)) +
         " ago. In Claude Code, type <b>/two-way EP" + esc(String(ep.ep_number)) +
         "</b> to carry on.</div>";
  } else if (gate) {
    h += '<div class="elapsed">Waiting on you' + (tw.gate_since ? " since " +
         esc(ago(tw.gate_since)) + " ago" : "") + ". Answer in Claude Code, then type " +
         "<b>/two-way EP" + esc(String(ep.ep_number)) + "</b> to carry on.</div>";
  } else if (lane === "Waiting") {
    h += '<div class="elapsed">In Claude Code, type <b>/two-way EP' +
         esc(String(ep.ep_number)) + "</b> to start it.</div>";
  }
  const yt = safeUrl(ep.published_url || "");
  if (yt) h += '<p class="meta"><a href="' + esc(yt) + '" target="_blank" rel="noopener">' +
               "Watch on YouTube</a></p>";
  h += "</article>";
  return h;
}

/* Does pressing "It's sorted" keep a picture or a clip as it is? The engine's own flag says KEEP when it
 * does (A46); a flag about anything else (a missing file, say) makes no such promise. */
function keepsIt(msg) { return /\bKEEP\b/.test(msg || ""); }

function cardFor(ep) {
  if (isTwoWay(ep)) return twoWayCard(ep);
  // THE CHIP MUST NOT SAY "Building…" WHEN NOTHING IS BUILDING. The status column
  // is the truth about the EPISODE; the heartbeat is the truth about the MACHINE,
  // and when they disagree the machine wins — an episode cannot be building if
  // nothing is running.
  const st = engineStopped(ep)
    ? { label: "ENGINE STOPPED", cls: "alert", pct: (ep.progress_pct || 0) }
    : enginePaused(ep)
    ? { label: "Paused for an update", cls: "wait", pct: (ep.progress_pct || 0) }
    // The machine's turn comes FIRST, so a script-less episode can never fall through
    // to "Your turn — words" (the Job-5 fault). `cls: "work"` on purpose: it reads as
    // the studio busy, not as her queue, and it is not the attention class.
    // 🔴 THE DRAFTING PASS'S OWN WORDS WHEN IT HAS LEFT ANY (EP22, 12 Aug 2026).
    // This closes the known limit named in the comment above: the board could not tell
    // "the studio is drafting" from "the studio tried and stopped", so EP22 sat for
    // twenty minutes reading "Writing the script… no action needed yet" having already
    // burned an attempt and a repair round. The pass now writes progress_step on the
    // queued row — "attempt 2 of 3", "Tried to write the script and stopped — …" —
    // and that is strictly better than this generic sentence whenever it exists.
    : studioIsWriting(ep)
    ? { label: (ep.progress_step || "Writing the script… no action needed yet"),
        cls: "work", pct: 2 }
    // BEFORE the words gate, because this one comes first in time: the hook and byline
    // are wanted before anything is drafted, and the words gate needs a script to read.
    : autoToStart(ep)
    ? { label: "Your turn — start it", cls: "need", pct: 2 }
    : packagingEntryPending(ep)
    ? { label: "Your turn — the words", cls: "need", pct: 2 }
    : wordsGatePending(ep)
    ? { label: "Your turn — words", cls: "need", pct: 3 }
    : STATUS[ep.status] || { label: ep.status || "—", cls: "wait", pct: 10 };
  const nl = needsLook(ep);
  const num = ep.ep_number != null ? "PP-EP" + ep.ep_number : "PP-EP?";
  const pct = (WORKING.has(ep.status) && ep.progress_pct > 0) ? ep.progress_pct : st.pct;
  const barCls = nl ? "" : (st.cls === "work" ? " work" : (st.cls === "ok" ? " ok" : ""));

  // THE WORDS GATE IS NOT A STATUS CARD. When she is reading a script, this card
  // breaks out of the lane and spans the page: it is the one human decision that
  // can never be automated away, and a 1,500-word script read through a 360px
  // slot is the studio asking for care it has made hard to give.
  // ASKED, NOT LISTED — showsScript() covers the words gate AND the render gate,
  // so a third gate that shows the script gets the reading surface without anyone
  // remembering to widen this line.
  const readingScript = showsScript(ep);
  // data-card gives ONE card a handle, so a single card can be refreshed in place
  // while the board is paused around somebody's typing. See renderBoard's pause branch.
  let h = '<article data-card="' + esc(ep.id) + '" class="card' + (nl ? " alert" : "") +
          (readingScript ? " wide" : "") + '">';

  h += '<div class="toprow"><h3><span class="epnum">' + esc(num) + "</span> " +
       esc(ep.title || "Untitled") + "</h3>" +
       '<span class="pill ' + (nl ? "alert" : st.cls) + '">' +
       (askingToListen(ep) ? "Your turn — listen" : nl ? "Needs a look" : esc(st.label)) + "</span></div>";

  // THE HEYGEN NAME MUST BE COPYABLE, not just readable. It has to be typed into
  // HeyGen character-for-character — the engine matches on it to find the finished
  // render, and a mistyped name means the master is never collected and the episode
  // waits forever with nothing wrong on the board. Re-typing an em dash by hand is
  // the kind of thing that fails silently. (Stop 5, 3 Aug 2026.)
  h += ep.heygen_name
    ? '<p class="heygen"><span class="hg-name">' + esc(ep.heygen_name) + "</span>" +
      '<button class="mini copy" data-act="copy-heygen" data-ep="' + ep.id +
      '" title="Copy the exact project name">Copy</button></p>'
    : '<div style="height:6px"></div>';

  h += '<div class="bar' + barCls + '"><i style="width:' + pct + '%"></i></div>';
  h += '<div class="stage">' +
       esc(stageLine(ep)) + "</div>";
  h += '<div class="elapsed" data-elapsed="' + ep.id + '">' + esc(elapsedLine(ep)) + "</div>";

  // A STUCK STEP SAYS SO, IN WORDS, WITHOUT ANYONE NOTICING FIRST. It names the step,
  // says how long, and says the thing that separates it from a legitimate wait:
  // nobody is coming. A flagged episode and a by-design wait never reach here.
  const ss = stepState(ep);
  if (ss && ss.state === "stuck") {
    h += '<div class="stuckbox"><div class="stuck-t">⛔ Stuck — nobody is coming</div>' +
      '<div class="stuck-m"><b>' + esc(ss.step) + "</b> has been running for " +
      esc(ago(new Date(Date.now() - ss.ran).toISOString())) +
      ". Normal for this step is about " + Math.round(ss.budget / 60) + " min." +
      " Nothing is waiting on you — no flag is up — so it is not going to finish by " +
      "itself. Restarting the engine picks it up where it left off and loses nothing." +
      "</div></div>";
  }

  if (ss && ss.again && !engineStopped(ep) && !enginePaused(ep)) {
    const a = ss.again;
    h += '<div class="stuckbox"><div class="stuck-t">↻ This step has started again — try ' + esc(a.n) + "</div>" +
      '<div class="stuck-m">' + esc(a.what) + ". The last try didn't work: " + esc(a.why) + "." +
      (a.since ? " The first try began " + esc(ago(a.since)) + " ago." : "") +
      (a.n < 3 ? " There is nothing for you to do yet." :
        " The one thing to do: tell Claude Code that this step keeps starting again.") + "</div></div>";
  }

  if (askingToListen(ep)) {
    h += listenGate(ep);
  } else if (nl) {
    h += '<div class="needlook"><div class="nl-t">⚠ Needs a look</div>' +
         '<div class="nl-m">' + esc(nl.msg) + "</div>";
    // SHOW THE PICTURE, don't name a file path. A flag that says "have a look at
    // G:\My Drive\…\title-preview.png" is unanswerable by someone with no Windows
    // machine and no G: — which is everyone the board is for. The engine publishes
    // the preview to the public bucket and records the URL in build_state; this
    // renders it. (3 Aug 2026.)
    const shot = previewFor(ep);
    if (shot) {
      h += '<a class="nl-shot" href="' + esc(shot) + '" target="_blank" rel="noopener">' +
           '<img src="' + esc(shot) + '" alt="What the engine is asking you to look at" ' +
           'loading="lazy"></a>';
    }
    if (nl.flagged && (ep.build_state || {}).flag_step === "heygen_download" && ep.heygen_video_id) {
      h += '<div class="nl-m"><a class="doclink" target="_blank" rel="noopener" href="https://app.heygen.com/videos/' +
           encodeURIComponent(ep.heygen_video_id) + '">▶ Watch Gordon’s video &nearr;</a></div>';
    }
    if (nl.flagged) {
      h += '<div class="nl-act"><button class="mini" data-act="clear-look" data-ep="' + ep.id +
           '">' + (keepsIt(nl.msg) ? "It’s sorted — keep it as it is" : "It’s sorted — carry on") + "</button></div>" +
           (keepsIt(nl.msg) ? '<div class="nl-m">Pressing this keeps the picture or clip exactly as it is now. ' +
                              "Nothing is made again and nothing is spent.</div>" : "");
    }
    h += "</div>";
  }

  h += scriptDriftNote(ep);
  h += checkedNote(ep);
  h += searchWordsGate(ep);
  h += gateFor(ep);
  h += metaFor(ep);
  h += threadFor(ep);
  h += "</article>";
  return h;
}

function elapsedLine(ep) {
  if (ep.status === "published") {
    if (ep.build_seconds) return "Built in " + humanDur(ep.build_seconds * 1000);
    return ep.finished_at ? "Published " + ago(ep.finished_at) + " ago" : "Published";
  }
  if (WORKING.has(ep.status)) {
    // NEVER say "Working" about a machine that is not running. This line claimed
    // "Working for 1 d 1 hr · render cooking 1 d 1 hr" for eleven hours after the
    // engine died — "render cooking" is the cruellest part, because it describes
    // something actively happening.
    const dead = engineStopped(ep);
    if (dead) return "ENGINE STOPPED — no check-in for " + ago(dead.since);
    if (enginePaused(ep)) return "It carries on by itself when the update is finished";
    const base = ep.started_at ? "Working for " + ago(ep.started_at) : "Working";
    const beat = ep.heartbeat_at ? " · last check-in " + ago(ep.heartbeat_at) + " ago" : "";
    // The long pole runs in parallel — show it, so "Building…" never looks idle.
    const render = ep.render_started_at
      ? " · render cooking " + ago(ep.render_started_at) : "";
    return base + render + beat;
  }
  if (STATUS[ep.status] && STATUS[ep.status].cls === "need") {
    return ep.updated_at ? "Waiting on you for " + ago(ep.updated_at) : "Waiting on you";
  }
  return ep.created_at ? "Queued " + ago(ep.created_at) + " ago" : "";
}

/* Re-tick the elapsed lines every second without rebuilding the DOM
 * (a rebuild would blow away focus and any half-typed note). */
function tickTimers() {
  document.querySelectorAll("[data-elapsed]").forEach((el) => {
    const ep = EPISODES.find((e) => e.id === el.getAttribute("data-elapsed"));
    if (ep) el.textContent = elapsedLine(ep);
  });
}
setInterval(tickTimers, 1000);

// ── the gates ────────────────────────────────────────────────────────────
/* The cover pick is offered the moment BOTH heroes exist — which, under the
 * locked order, is early in the build, while Gordon is still rendering. */
function coverPickOpen(ep) {
  return !!(ep.cover_a_url && ep.cover_b_url && !coverPicked(ep));
}

/* Is `cover_choice` a pick? The SAME rule as providers.parse_cover_pick: "A"/"B" is the
 * pair on the board now, "A2" is round 2's A, and the round must already exist.
 * 🔴 (EP53, 30 Sep 2026) This used to accept only a bare "A"/"B", so after Jodie picked
 * "A2" — which the engine took and built from — the cover card stayed up asking her to
 * pick again. Two definitions of one idea; now the board asks the engine's question. */
function coverPicked(ep) {
  const m = /^([AB])(\d+)?$/.exec(String(ep.cover_choice || "").trim().toUpperCase());
  if (!m) return false;
  const rnd = m[2] ? parseInt(m[2], 10) : (ep.cover_round || 1);
  return rnd >= 1 && rnd <= (ep.cover_round || 1);
}

/* ═══ THE SCRIPT PANEL — ONE implementation, TWO gates ═══════════════════════
 * Used by the WORDS gate (read it before approving) and the RENDER gate (see and
 * copy what you are about to render). Written once on purpose: two panels would
 * be two things to keep in step, and the heading is a CLAIM about the content.
 *
 * 🔒 A <pre>, NOT AN INPUT — so harvestDrafts/restoreDrafts and the 30s refresh
 * pause never see it, on either card. Editing is slice 4 and is not this.
 */
function scriptPanel(ep, idPrefix) {
  const script = (ep.script_snapshot || "").trim();
  if (!script) return "";
  const words = script.split(/\s+/).filter(Boolean).length;
  /* 🔴 THE WAY IN. The editor panel existed for a whole landing with NOTHING ON
   * THE BOARD THAT OPENED IT — openScript() was defined and never called, so
   * Jodie could read EP18's script and had no way to change a word of it.
   *
   * ⚠️ AND THE PROOF MISSED IT BECAUSE THE PROOF REACHED PAST THE DOOR. Both
   * browser suites opened the panel with `page.evaluate("openScript('ep-18')")`
   * — calling the function directly. They proved the panel WORKS once open and
   * never that a human can OPEN it. Assert the artefact a person receives: the
   * artefact here is a BUTTON, and there wasn't one.
   *
   * It lives in scriptPanel so it appears wherever the script is shown, rather
   * than in a list of cards somebody has to remember to extend — the same
   * "asked, not listed" reasoning showsScript() already uses.
   *
   * DELEGATED via data-act, because #lanes is rebuilt every 30 seconds and a
   * listener bound to this node would die with it. */
  return '<div class="scriptbox" id="' + idPrefix + ep.id + '">' +
    '<div class="sb-head">The script &middot; ' + words + " words &middot; about " +
    Math.round(words / 150) + " minutes &mdash; this is exactly what Gordon says" +
    '<button class="mini sb-edit" data-act="edit-script" data-ep="' + ep.id + '">' +
    "&#9998; Edit the script</button>" +
    "</div><pre>" + esc(script) + "</pre></div>";
}

/* Is this card showing the script right now? Drives the full-width breakout, and
 * it is ASKED rather than listed, so a third gate that shows the script gets the
 * reading surface without anyone remembering to add it here. */
function showsScript(ep) {
  if (!(ep.script_snapshot || "").trim()) return false;
  if (wordsGatePending(ep) || askingToListen(ep)) return true;
  return pasteNeeded(ep);
}

/* ── the start card, the script she can read any time, and the listen (A35) ── */
function autoMissing(ep) {
  return AUTO_NEEDS.filter(([f]) => !String(ep[f] || "").trim()).map(([, words]) => words);
}

/* A SERIES TITLE ON YOUTUBE ENDS WITH HUGH'S SEARCH WORDS (A40, 29 Dec 2026): "Profit Hunt Part 3:
 * Last-Start Clues | Horse Racing Statistics". They live in the row's youtube_title and are never
 * made up. engine/test_series_youtube_title.py holds these to youtube_title.py's own answers. */
const SERIES_YT_FROM_EP = 73;
function seriesHead(ep) {
  if (!isAuto(ep) || Number(ep.ep_number) < SERIES_YT_FROM_EP) return "";
  const t = (ep.title || "").trim();
  const m = t.match(/^(.*?)\s*[,—–\-:·]?\s*[([]?\s*\bpart\s+(\d+|[ivxl]+)\b\s*[)\]]?(?:(?:\s*:\s*|\s+[—–-]\s+)(\S.*))?\s*$/i);
  const line = m && ((m[3] || "").trim() || (ep.byline || "").trim());
  return m && m[1].trim() && line ? m[1].trim() + " Part " + m[2] + ": " + line : "";
}
function searchWords(ep) {
  const t = ep.youtube_title || "", i = t.lastIndexOf(" | ");
  const w = i > 0 ? t.slice(i + 3).trim() : "";
  return HOUSE && w === HOUSE.channel_line ? "" : w;
}
function searchWordsBox(ep) {
  return '<label class="wf"><span>Hugh’s search words, for the YouTube title</span>' +
    '<input type="text" id="sw-' + ep.id + '" value="' + esc(searchWords(ep)) + '">' +
    '<i class="pe-what">Only for a Part X episode. They go on the end: ' +
    esc((seriesHead(ep) || "Series Part X: Subtitle") + " | ") + "<b>search words</b></i></label>";
}
/* While it is building and the words are still missing, the box stays on the card. */
function searchWordsGate(ep) {
  if (!seriesHead(ep) || searchWords(ep) || !autoStarted(ep) || DONE_STATUSES.indexOf(ep.status) !== -1) return "";
  return '<div class="gate"><h4>Still needed: Hugh’s search words</h4>' + searchWordsBox(ep) +
    '<div class="g-act"><button class="btn" data-act="search-words" data-ep="' + ep.id +
    '">Save the search words</button></div></div>';
}

function gateStart(ep) {
  const box = (name, label, what, value) =>
    '<label class="wf"><span>' + esc(label) + "</span>" +
    '<input type="text" id="st-' + name + "-" + ep.id + '" value="' + esc(value || "") + '">' +
    '<i class="pe-what">' + esc(what) + "</i></label>";
  return '<div class="gate"><h4>Your turn — start this episode</h4>' +
    '<p class="g-hint">Pressing start writes the script, checks it, and has HeyGen make ' +
    "Gordon’s video, <b>once</b>. That uses HeyGen credits. The next thing you’ll be asked is " +
    "to listen to it. All five boxes are needed first.</p>" +
    '<div class="wordsform">' +
    box("source_url", "Article link", "the page on practicalpunting.com.au", ep.source_url) +
    box("title", "Title", "the title card, cover and thumbnail all use this", ep.title) +
    box("hook", "Hook — Gordon's first spoken line",
        "Hugh's approved opening; Gordon says exactly this, first", ep.hook) +
    box("byline", "Byline — the small line under the title", "the one-line promise", ep.byline) +
    (Number(ep.ep_number) >= SERIES_YT_FROM_EP ? searchWordsBox(ep) : "") +
    '<label class="wf"><span>Script notes</span><textarea id="st-script_notes-' + ep.id +
    '" rows="6">' + esc(ep.script_notes || "") + "</textarea>" +
    '<i class="pe-what">One instruction per line. To cut a paragraph, start the line with ' +
    "Leave out: and quote the paragraph's first several words. If there is nothing special, " +
    "write: No added lines beyond the article and the standard furniture.</i></label></div>" +
    '<div class="g-act"><button class="btn" data-act="auto-start" data-ep="' + ep.id +
    '">Start: write the script and make Gordon’s video</button> ' +
    '<button class="ghost" data-act="auto-save" data-ep="' + ep.id +
    '">Save the words, don’t start yet</button></div></div>';
}

/* She can read it whenever she likes, and nothing waits for her to. */
function checkedNote(ep) {
  if (!autoStarted(ep) || !(ep.script_snapshot || "").trim() || showsScript(ep)) return "";
  const rec = autoRecord(ep);
  const when = rec && rec.at ? new Date(rec.at).toLocaleString("en-AU",
    { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "";
  return '<details class="autoscript"><summary>Read the script' +
    (rec ? " (checked automatically" + (when ? ", " + esc(when) : "") + ")"
         : " (not checked yet)") + "</summary>" +
    (rec && rec.checked ? '<p class="g-hint">Checked: ' + esc(rec.checked.join("; ")) + ".</p>" : "") +
    scriptPanel(ep, "a-script-") + "</details>";
}

function listenGate(ep) {
  const told = /^Something is wrong with Gordon's video/.test(ep.needs_look_message || "");
  let h = '<div class="gate"><h4>Your turn — listen to Gordon</h4>' +
    '<p class="g-hint">' + esc(ep.needs_look_message || "").replace(/\n/g, "<br>") + "</p>";
  if (ep.heygen_video_id) {
    h += '<p><a class="doclink" target="_blank" rel="noopener" href="https://app.heygen.com/videos/' +
         encodeURIComponent(ep.heygen_video_id) + '">▶ Watch Gordon’s video &nearr;</a></p>';
  }
  h += '<div class="g-act"><button class="btn" data-act="clear-look" data-ep="' + ep.id + '">' +
    (told ? "It sounds right after all" : "It sounds right") + "</button></div>" +
    '<label class="wf"><span>Or, something is wrong. What did you hear?</span>' +
    '<textarea id="lw-' + ep.id + '" rows="3"></textarea></label>' +
    '<div class="g-act"><button class="ghost" data-act="listen-wrong" data-ep="' + ep.id +
    '">Something is wrong</button></div>' +
    scriptPanel(ep, "l-script-");
  return h + "</div>";
}

function gateFor(ep) {
  if (autoToStart(ep)) return gateStart(ep);
  if (packagingEntryPending(ep)) return gatePackagingEntry(ep);
  if (wordsGatePending(ep)) return gateWords(ep);
  switch (ep.status) {
    case "awaiting_render":   return pasteNeeded(ep) ? gateRender(ep) : "";
    case "awaiting_cover":    return gateCover(ep);
    case "awaiting_approval": return gateApprove(ep);
    case "ready":             return gatePublish(ep);
    case "building":
      // THE LOCKED ORDER (26 Jul 2026): human turns 2 and 3 both live here, on
      // top of each other, while the engine works — the render starts early and
      // the cover pick lands during the render window, not after it.
      return (pasteNeeded(ep) ? gateRender(ep) : "") +
             (coverPickOpen(ep) ? gateCover(ep) : "");
    case "rendering":
      // Fallback path: covers can still be answered here (an episode that came
      // through before the pick was moved into the build).
      return coverPickOpen(ep) ? gateCover(ep) : "";
    default:                  return "";
  }
}

/* 🔴 THE ENTRY STEP — the first thing asked of a new episode, and an ORDINARY TURN.
 *
 * An episode can arrive with a title and nothing else (EP22: a title, no byline), and
 * nothing used to ask for the rest — the card said "Writing the script…" while the
 * drafting pass sat blocked on words only she can write.
 *
 * ⚠️ TWO BOXES, TWO IDS, AND THAT IS THE ANTI-CROSSING MEASURE. On EP21 the hook ended
 * up in the byline slot and the title in the hook slot, and had to be corrected on the
 * rail by hand. Here each word has its own input, its own id (`pe-hook-…`,
 * `pe-byline-…`, deliberately NOT the words gate's `w-hook-…`), its own label and its
 * own example, and the save below names the destination column for each. There is no
 * step at which the two values are in the same variable, so there is nothing to swap.
 *
 * 🔒 AND IT NEVER FILLS A BOX FOR HER. A missing word renders as an EMPTY box, never
 * as the title, never as the other word, never as a guess. Leaving one blank is
 * allowed, but only by ticking the box that says so — which writes "" and means "she
 * decided", as against NULL which means "nobody has yet". */
function gatePackagingEntry(ep) {
  const missing = ["hook", "byline"].filter((f) => wordMissing(ep, f));
  const box = (name, label, what, example, value) =>
    '<label class="wf"><span>' + esc(label) + "</span>" +
    '<input type="text" id="pe-' + name + "-" + ep.id + '" value="' + esc(value) +
    '" placeholder="e.g. ' + esc(example) + '" autocomplete="off">' +
    // The example lives in the placeholder; the hint says what the word IS. Saying
    // both in both places reads as twice the instruction for one box.
    '<i class="pe-what">' + esc(what) + "</i></label>";

  let h = '<div class="gate"><h4>Your turn — the words for this episode</h4>' +
    '<p class="g-hint">This one arrived with a title and ' +
    (missing.length === 2 ? "neither of the other two words"
                          : "no " + esc(missing[0])) +
    ". Nothing is written or built until you have typed " +
    (missing.length === 2 ? "them" : "it") +
    " — the studio will not guess, and it will not start without " +
    (missing.length === 2 ? "them" : "it") + ".</p>";

  // THE TITLE, FOR CONTEXT, AND NOT AN INPUT. It is already approved elsewhere and
  // this card must not become a second place that can change it — that is precisely
  // how the title reached the hook slot on EP21.
  h += '<div class="pe-title"><span>The title (not editable here)</span><b>' +
    esc(ep.title || "—") + "</b></div>";

  // 🔴 THE HOOK IS GORDON'S FIRST SPOKEN LINE (Hugh's Batch 1, 17 Nov 2026). The engine
  // makes the writer open on it word for word and checks that it did
  // (engine/episode_rulings.py). It was labelled "the big text on the thumbnail", but the
  // thumbnail headline is seated from the TITLE (providers.seat_packaging_from_rail) and
  // never read this column — so the label described a job the field did not do.
  h += '<div class="wordsform">' +
    box("hook", "Hook — Gordon's first spoken line",
        "Hugh's approved opening; Gordon says exactly this, first",
        "What's a roving banker? …", ep.hook == null ? "" : ep.hook) +
    box("byline", "Byline — the small line under the title",
        "the one-line promise",
        "The stats tell the story", ep.byline == null ? "" : ep.byline) +
    // THE SCRIPT NOTES (rail `script_notes`, migration 010). Optional, and it never
    // blocks: an empty box sends nothing, so the episode is drafted exactly as before.
    // A textarea with an id, so harvestDrafts/restoreDrafts protect it like every box.
    '<label class="wf"><span>Script notes for the writer — optional</span>' +
    '<textarea id="pe-notes-' + ep.id + '" rows="5" placeholder="' +
    esc('Leave out: "If you are betting with a bookmaker using the Best Fluctuations option"\n' +
        "No added lines beyond the article and the standard furniture.") + '">' +
    esc(ep.script_notes || "") + "</textarea>" +
    '<i class="pe-what">One instruction per line. To cut a paragraph, start the line ' +
    "with Leave out: and quote the paragraph's first several words.</i></label>" +
    "</div>";

  // THE DELIBERATE BLANK, and it has to be a deliberate ACT. Without the tick an
  // empty box is refused, so "" can only ever mean she chose it.
  h += '<label class="tick pe-blank"><input type="checkbox" id="pe-blank-' + ep.id +
    '"><span>Leave any box I have left empty blank on purpose</span></label>';

  h += '<div class="g-act"><button class="btn" data-act="packaging-entry" data-ep="' +
    ep.id + '">Save these words &rarr;</button></div>';
  return h + "</div>";
}

/* The words + script card. The three words are EDITABLE here — the operator is
 * the last word on them, so they change them in place rather than asking someone
 * else to. The script itself lives in a Google Doc (its one home); this card
 * links to it and will not let the gate pass until it's been read. */
function gateWords(ep) {
  const doc = safeUrl(ep.script_doc_url);
  const read = !!ep.script_read;
  const f = (name, label, value, ph) =>
    '<label class="wf"><span>' + esc(label) + "</span>" +
    '<input type="text" id="w-' + name + "-" + ep.id + '" value="' + esc(value || "") +
    '" placeholder="' + esc(ph) + '"></label>';

  let h = '<div class="gate"><h4>Your turn — the script and the words</h4>' +
    '<p class="g-hint">Nothing is built until you have <b>read the script</b> and ' +
    "approved these words. Change anything you like here — the thumbnail, cover, " +
    "title card and video all use exactly what you leave in these boxes. The " +
    "<b>hook</b> is Gordon's first spoken line.</p>";

  // 1 — the script. Its home is the RAIL (ruling A5): script_snapshot is the
  // script, and it is shown right here so she reads it where she approves it.
  // Episodes up to EP16 still carry a Doc and still get the link — nothing about
  // them changes.
  //
  // 🔒 THIS IS A <pre>, NOT A TEXTAREA, AND THAT IS THE WHOLE SAFETY ARGUMENT.
  // It is not an input, so harvestDrafts/restoreDrafts never see it, the 30s
  // refresh pause does not apply to it, and the caret/undo behaviour of the
  // fields below is untouched. Editing here is slice 4 and is NOT this change.
  const script = (ep.script_snapshot || "").trim();
  h += '<div class="scriptrow">';
  if (doc) {
    h += '<a class="doclink" href="' + esc(doc) + '" target="_blank" rel="noopener">' +
         "📄 Open the script &nearr;</a>";
    h += '<input type="url" id="w-doc-' + ep.id + '" value="' + esc(ep.script_doc_url || "") +
         '" placeholder="https://docs.google.com/document/d/…">';
  } else if (script) {
    // THE HEADING IS A CLAIM AND IT HAS TO BE TRUE. It says these are the words
    // Gordon speaks, so the panel may hold nothing else — no notes header, no
    // paste marker — and the count is the count of what is on screen.
    // The invariant is enforced where the script is WRITTEN (providers.
    // _script_checks refuses a script with notes on it, using render_ready's own
    // strip_notes_header), NOT stripped again here: a second implementation of
    // that rule, in another language, is exactly the drift worth avoiding.
    h += scriptPanel(ep, "w-script-");
  } else {
    h += '<div class="doclink none">No script yet. Nothing builds until there is one.</div>';
  }
  // THE GATE DOES NOT WEAKEN: the tick is enabled when there is something to
  // READ — a Doc to open, or the script on screen — and never otherwise.
  const readable = !!doc || !!script;
  h += '<label class="tick"><input type="checkbox" data-act="script-read" data-ep="' + ep.id +
       '"' + (read ? " checked" : "") + (readable ? "" : " disabled") +
       "><span>I've read the script</span></label>";
  if (!readable) h += '<p class="g-hint">There is no script to read yet, so the box stays locked.</p>';
  h += "</div>";

  // 2 — the three words, editable
  h += '<div class="wordsform">' +
    f("hook", "Hook (Gordon's first spoken line)", hookOf(ep), "e.g. What's a roving banker? …") +
    f("title", "Title", ep.title, "the episode title") +
    f("byline", "Byline", bylineOf(ep), "the one-line promise") +
    "</div>";

  // SHE MUST SEE WHAT THE TITLE BECOMES BEFORE SHE APPROVES IT. Live, from the same
  // house form the engine enforces. Updates as she types (see the input handler).
  const yt = ytTitleFrom(ep.title);
  h += '<div class="ytprev" data-ytprev="' + ep.id + '">' +
    '<span class="yt-l">On YouTube this will be</span>' +
    '<span class="yt-v">' + esc(yt || "—") + "</span></div>";
  const smell = titleSmell(ep.title);
  h += '<div class="ytsmell" data-ytsmell="' + ep.id + '">' +
    (smell.length
      ? "⚑ " + esc(smell.join("  ")) + " <i>Only a suggestion — approve it anyway if " +
        "that is the title you want.</i>"
      : "") + "</div>";

  /* 🔴 THE HINT CARRIES A HANDLE, because this pair has to be switchable WITHOUT
   * a re-render. renderBoard() bails out early while any field is dirty:
   *     const editing = force ? [] : editingNow();
   *     if (editing.length) { pauseBanner(...); tickTimers(); return; }
   * — which is the C1 pause, and correct: it is what stops the board destroying
   * what she is typing. But it means that once she has touched hook, title or
   * byline, THE CARD NEVER RE-RENDERS, so ticking "I've read the script" wrote
   * script_read=true to the rail and the button stayed grey. Plain Refresh does
   * not help either: it calls loadAll() -> renderBoard() UNFORCED, so it bails
   * on the same line. She was stuck looking at a disabled button that the rail
   * said should be live. (Jodie, 8 Aug 2026.) */
  const ready = read;
  h += '<p style="margin-top:12px">' +
    '<button class="btn" data-act="approve-words" data-ep="' + ep.id + '"' +
    (ready ? "" : " disabled") + ">Save &amp; approve &rarr;</button>" +
    ' <span class="muted" data-tickhint="' + ep.id + '"' + (ready ? " hidden" : "") +
    ">— tick “I’ve read the script” to enable</span>" +
    "</p></div>";
  return h;
}

/* Requirement 9: the Doc moved after approval. Say so on the card; never block. */
function scriptDriftNote(ep) {
  if (!ep.script_changed_since_approval) return "";
  const doc = safeUrl(ep.script_doc_url);
  return '<div class="drift">✎ The script Doc has changed since it was approved. ' +
    "This build used the version you approved, not the current Doc." +
    (doc ? ' <a href="' + esc(doc) + '" target="_blank" rel="noopener">Open the script &nearr;</a>' : "") +
    "</div>";
}

/* R8 (26 Jul 2026): the render is the LONG POLE and depends only on the spoken
 * track, which is final at the Words Gate — so this gate is offered as soon as the
 * engine has named the HeyGen project (a few seconds into the build), and the
 * pictures are generated beside it. It is never the last thing to happen. */
/* 🔴 THE RENDER CARD GIVES HER THE SCRIPT. (Jodie, 6 Aug 2026 — THIRD EPISODE.)
 * Her words: "But there was no script given to me so that I can start the render.
 * This is an issue we have discussed several times! And still not fixed."
 *
 * It asked her to go and render and handed her the PROJECT NAME — and not the
 * words, which is the thing HeyGen actually consumes. The words card shows the
 * script, but that card has CLOSED by the time she reaches this one, so at the
 * exact moment she needs the words there were none on screen. Recorded on the
 * EP17 list on 5 August as "the render card asks for the one thing it does not
 * give", and it has now blocked the longest job in the pipeline three times.
 *
 * TWO COPY BUTTONS, EACH SAYING WHAT IT IS FOR. Two unlabelled Copy buttons would
 * be a new confusion replacing an old one. */
function gateRender(ep) {
  const name = ep.heygen_name || (ep.ep_number != null ? "PP-EP" + ep.ep_number : "this episode");
  const parallel = ep.status === "building"
    ? " I’m generating the pictures right now — don’t wait for me, the render is the slow part."
    : "";
  const why = autoStarted(ep) ? heygenState(ep).why : "";
  let h = '<div class="gate"><h4>Your turn — start the render</h4>' +
    (why ? '<p class="g-warn"><b>This one needs you to copy and paste:</b> ' + esc(why) + ".</p>" : "") +
    '<p class="g-hint">Open HeyGen, make the project <b>' + esc(name) +
    "</b>, paste the script below into it and hit render. Then tell the board it’s going." +
    parallel + "</p>" +
    /* CAPTIONS OFF, SAID WHERE THE HAND IS. HeyGen burns its own captions into the
     * picture when the setting is left on, and burnt-in text cannot be removed
     * afterwards — the master is the master. The episode ships its own .srt (A7), so
     * HeyGen's would also be a SECOND set of words on screen, out of step with ours.
     * This is the one instruction that has to be followed inside somebody else's
     * product, so it belongs on the card she is looking at while she is in there —
     * not only in a guide she read once. (Bundle F: put the thing where the person
     * is standing.) */
    '<p class="g-warn"><b>Before you hit render: turn captions OFF.</b> ' +
    "HeyGen burns them into the picture and they cannot be taken out afterwards. " +
    "This episode ships its own subtitles, so leaving them on puts two sets of " +
    "words on screen.</p>" +
    /* THE PASTE FIX — Jodie's own find, 16 Sep 2026, and the only thing that has ever
     * predicted the robotic voice BEFORE the credits are spent. Gordon went robotic
     * twice in one evening; the third take, with this step, came back clean. Five
     * robotic renders across EP44, EP46 and two two-way pair-tests say this is worth
     * a paragraph on the card rather than a line in a guide.
     *   The refusal is the signal: HeyGen declines to preview a 2.5-minute script it
     * would preview happily if the text were clean, which is why "too long" must be
     * read as "this will render badly", not as a nuisance. (Bundle F: put the thing
     * where the person is standing.) */
    '<p class="g-warn"><b>After you paste: click into the text, press Enter, ' +
    "then Backspace — then play the voice preview.</b> " +
    "It must actually play. If HeyGen refuses to preview and says the script is " +
    "too long, <b>do not hit Generate</b> — that refusal predicts a robotic render, " +
    "and a robotic render is a wasted one. Enter-then-Backspace makes the editor " +
    "rebuild the pasted text as its own, which has fixed it every time so far.</p>";

  h += '<div class="copyrow">' +
    '<button class="mini copy" data-act="copy-heygen" data-ep="' + ep.id + '">' +
    "Copy the project name</button>" +
    '<button class="mini copy" data-act="copy-script" data-ep="' + ep.id + '">' +
    "Copy the whole script</button>" +
    '<span class="copyhint">One copies the name HeyGen asks for. The other copies ' +
    "the words Gordon speaks — all of them, ready to paste.</span></div>";

  h += scriptPanel(ep, "r-script-");

  h += '<button class="btn" data-act="render-started" data-ep=' + '"' + ep.id + '"' +
    ">I’ve started the render &rarr;</button></div>";
  return h;
}

/* ═══ "NEITHER" MUST NEVER TURN DOWN A PAIR SHE HAS NOT SEEN (EP53, 30 Sep 2026) ═══
 * After Send the card went on showing the OLD pictures with her note still in the box:
 * the note box counted as "being typed in", so renderBoard() paused the whole board,
 * and nothing released it. The new round only appeared on a manual refresh — so she
 * pressed Send again, and round 2 was turned down 15 seconds after it arrived, unseen.
 *     AND THE ENGINE OPENS A ROUND BEFORE ITS PICTURES EXIST: it bumps cover_round and
 * clears the request, THEN spends a minute or two making the pair, and all that time the
 * rail still carries the OLD urls. A "Neither" pressed then rejects the round being made.
 * So "fresh covers are being made" is DERIVED FROM THE RAIL, never remembered: a request
 * the engine has not taken yet, or a current pair that is the one just archived. */
function coverPairKey(e) {
  return [e.cover_round || 1, e.cover_a_url || "", e.cover_b_url || ""].join("|");
}

function coverMaking(e) {
  if (e.cover_more_requested_at) return true;
  const hist = e.cover_rounds || [];
  const last = hist.length ? hist[hist.length - 1] : null;
  return !!(last && last.a_url && e.cover_a_url === last.a_url && e.cover_b_url === last.b_url);
}

/* A Send she has pressed, until the rail shows a pair other than the one she turned down. */
function pruneCoverAsked() {
  UI.coverAsked.forEach((key, id) => {
    const ep = EPISODES.find((e) => e.id === id);
    if (!ep || (coverPairKey(ep) !== key && !coverMaking(ep))) UI.coverAsked.delete(id);
  });
}

function gateCover(ep) {
  // cover_choice is 'A' | 'B'; older rows may hold other text, so match exactly.
  const choice = ep.cover_choice === "A" || ep.cover_choice === "B" ? ep.cover_choice : null;
  const one = (letter, url) => {
    const safe = safeUrl(url);
    return '<button class="cover' + (choice === letter ? " chosen" : "") + '" ' +
      'data-act="cover" data-ep="' + ep.id + '" data-pick="' + letter + '">' +
      (safe ? '<img src="' + esc(safe) + '" alt="Cover ' + letter + '">'
            : '<div class="noimg">No cover ' + letter + " yet</div>") +
      '<div class="cv-l">' + (choice === letter ? "✓ Cover " + letter : "Cover " + letter) +
      "</div></button>";
  };
  const cooking = (ep.status === "building" || ep.status === "rendering")
    ? " Gordon’s render is still cooking — answering now keeps the build hands-off."
    : "";
  // ── EVERY EARLIER PAIR STAYS SELECTABLE ────────────────────────────────────
  // A request is not a veto. If round 2 lands and she prefers one of the originals,
  // they must still be there and still be tappable — the old fixed hero paths
  // OVERWROTE round 1, which is the fault this whole feature had to fix first.
  const past = (ep.cover_rounds || []).filter((r) => r && (r.a_url || r.b_url));
  const older = past.length
    ? '<div class="g-hint" style="margin-top:14px">Earlier rounds — still yours to pick:</div>'
      + past.map((r) =>
          '<div class="covers dim">'
          + oneOf(ep, "A", r.a_url, r.round) + oneOf(ep, "B", r.b_url, r.round)
          + "</div>"
          + (r.note ? '<p class="g-hint">You said: ' + esc(r.note) + "</p>" : "")).join("")
    : "";

  // ── "NEITHER — ASK FOR DIFFERENT ONES": FREE, REPEATABLE, NEVER A HALT ─────
  // A ghost button so it never competes with the orange primary action. The click
  // costs nothing; the spend is a separate deliberate act by the studio when it
  // writes fresh prompts. Nothing flags, nothing goes red, Gordon keeps rendering.
  const asked = ep.cover_more_requested_at;
  const rnd = ep.cover_round || 1;
  // A GENTLE NUDGE AFTER A FEW ROUNDS, and it is a sentence, not a block. If the
  // direction keeps missing, the brief is likelier to be the problem than the
  // pictures — but that is information, not a gate.
  const nudge = rnd >= 3
    ? '<p class="g-hint">This is round ' + rnd + ". If the direction still isn’t right, "
      + "the brief may be worth a look rather than more pictures — no rush either way.</p>"
    : "";
  // While fresh covers are being made there is NO Send and NO Neither: a pair that is
  // not on the screen yet cannot be turned down. See coverMaking().
  const making = coverMaking(ep) || UI.coverAsked.has(ep.id);
  const askBlock = making
    ? '<p class="g-hint" data-covermaking="' + ep.id + '">Making fresh covers from your notes…' +
      (asked ? " (asked " + esc(ago(asked)) + " ago)" : "") +
      " They’ll appear here by themselves in a minute or two — no need to refresh. " +
      "Nothing is stuck, and the pairs on this card are still yours to pick.</p>"
    : '<div class="askmore">' +
      '<button class="ghost" data-act="cover-more-open" data-ep="' + ep.id + '">' +
      "Neither — ask for different ones</button>" +
      '<div class="askbox" id="askbox-' + ep.id + '" hidden>' +
      '<label class="g-hint" for="askwhy-' + ep.id + '">Anything you’d change? ' +
      "(optional)</label>" +
      '<textarea id="askwhy-' + ep.id + '" rows="2" ' +
      'placeholder="e.g. no grandstand crowds, and keep it on turf"></textarea>' +
      '<button class="btn" data-act="cover-more" data-ep="' + ep.id + '" data-pair="' +
      esc(coverPairKey(ep)) + '">Send</button>' +
      "</div></div>";

  return '<div class="gate"><h4>Your turn — pick the cover</h4>' +
    '<p class="g-hint">Tap the one you want. The e-book cover and the end card are ' +
    "built from your pick." + cooking + "</p>" +
    '<div class="covers">' + one("A", ep.cover_a_url) + one("B", ep.cover_b_url) + "</div>" +
    older + nudge + askBlock + "</div>";
}

/* A tile from an EARLIER round. It carries the round number in its pick value so the
   handler can tell "cover A of round 1" from "cover A of round 3" — the pick used to
   be a bare 'A' | 'B', which cannot name a pair once there is more than one. */
function oneOf(ep, letter, url, round) {
  const safe = safeUrl(url);
  // 🔴 ALWAYS WITH ITS ROUND, ROUND 1 INCLUDED (30 Sep 2026). A bare "A" means the pair
  // on the board NOW (providers.parse_cover_pick), so round 1's tile writing "A" while
  // round 3 showed would have built the book from round 3's A — not the one she tapped.
  const val = letter + String(round || 1);
  const chosen = ep.cover_choice === val;
  return '<button class="cover' + (chosen ? " chosen" : "") + '" ' +
    'data-act="cover" data-ep="' + ep.id + '" data-pick="' + val + '">' +
    (safe ? '<img src="' + esc(safe) + '" alt="Cover ' + letter + ' round ' + round + '">'
          : '<div class="noimg">No cover ' + letter + "</div>") +
    '<div class="cv-l">' + (chosen ? "✓ " : "") + "Cover " + letter +
    " · round " + round + "</div></button>";
}

function gateApprove(ep) {
  const done = APPROVALS.filter((a) => ep[a.field]).length;
  let h = '<div class="gate"><h4>Your turn — approve (' + done + " of 4)</h4>" +
    '<p class="g-hint">Each piece is signed off on its own. All four, and it moves to publish.</p>' +
    '<div class="approvals">';

  for (const a of APPROVALS) {
    const ok = !!ep[a.field];
    const link = a.url ? safeUrl(ep[a.url]) : null;
    h += '<div class="appr' + (ok ? " done" : "") + '">' +
      (ok ? '<span class="tick">✓</span>' : "") +
      '<span class="a-n">' + esc(a.name) +
      (link ? ' <a href="' + esc(link) + '" target="_blank" rel="noopener">open ↗</a>' : "") +
      "</span>" +
      (ok
        ? '<button class="undo" data-act="unapprove" data-ep="' + ep.id +
          '" data-field="' + a.field + '">undo</button>'
        : '<button class="mini" data-act="approve" data-ep="' + ep.id +
          '" data-field="' + a.field + '">Approve</button>') +
      "</div>";
  }
  h += "</div>";
  if (done === 4) h += '<p class="allset">All four approved — moving to publish.</p>';
  return h + "</div>";
}

function gatePublish(ep) {
  const yt = ep.youtube_copy
    ? '<p class="g-hint" style="white-space:pre-wrap">' + esc(ep.youtube_copy) + "</p>" : "";
  return '<div class="gate"><h4>Your turn — publish</h4>' +
    '<p class="g-hint">Upload to YouTube, then drop the live link in here to close it off.</p>' + yt +
    // ONE FIELD AT A TIME. The card asks for two values that live in two other
    // places, and there is one clipboard — so it CANNOT be filled without leaving
    // the page. Each link banks on its own: paste the e-book link, Save, go and get
    // the YouTube URL, come back, paste, Save. Nothing is lost either way, and
    // "Mark as published" is then just the last click rather than the only one.
    '<div class="pubrow">' +
      '<input type="url" id="pub-ebook-' + ep.id + '" placeholder="Public e-book link" ' +
      'value="' + esc(ep.ebook_link || "") + '">' +
      '<button class="btn ghost" data-act="save-pub-ebook" data-ep="' + ep.id + '">Save</button>' +
      (ep.ebook_link ? '<span class="saved">saved</span>' : "") +
    "</div>" +
    '<div class="pubrow">' +
      '<input type="url" id="pub-url-' + ep.id + '" placeholder="Live YouTube URL (https://…)" ' +
      'value="' + esc(ep.published_url || "") + '">' +
      '<button class="btn ghost" data-act="save-pub-url" data-ep="' + ep.id + '">Save</button>' +
      (ep.published_url ? '<span class="saved">saved</span>' : "") +
    "</div>" +
    '<button class="btn" data-act="publish" data-ep="' + ep.id + '">Mark as published &rarr;</button>' +
    "</div>";
}

function metaFor(ep) {
  let h = '<div class="meta">';
  h += '<div><span class="lbl">Created</span><span class="val">' + esc(fmtDate(ep.created_at)) + "</span></div>";

  const src = safeUrl(ep.source_url);
  if (src) {
    h += '<div><span class="lbl">Source article</span><span class="val">' +
      '<a href="' + esc(src) + '" target="_blank" rel="noopener">' + esc(src) + "</a></span></div>";
  }
  const links = [["video_url", "Video"], ["ebook_url", "E-book"], ["thumbnail_url", "Thumbnail"],
                 ["published_url", "On YouTube"]]
    .map(([f, label]) => { const u = safeUrl(ep[f]); return u
      ? '<a href="' + esc(u) + '" target="_blank" rel="noopener">' + label + "</a>" : ""; })
    .join("");
  if (links) h += '<div><span class="lbl">Deliverables</span><div class="links">' + links + "</div></div>";

  const c = ep.cost || {};
  const bits = [];
  if (c.higgsfield_credits) bits.push(c.higgsfield_credits + " HF credits");
  if (c.heygen_credits) bits.push(c.heygen_credits + " HeyGen");
  if (c.aud) bits.push("$" + (isNaN(+c.aud) ? c.aud : (+c.aud).toFixed(2)) + " AUD");
  if (bits.length) h += '<div><span class="lbl">Cost</span><span class="val">' +
    esc(bits.join(" · ")) + "</span></div>";

  // THE RUNWAY, IN PLAIN SIGHT. At roughly 56 credits an episode, a balance in the
  // low hundreds is only two or three more — and until now that number lived only in
  // a CLI nobody on the board can run, so it would have gone from "fine" to "Top up,
  // then clear this flag" with no warning. Flagged low at two episodes' worth.
  const bal = creditsFor(ep);
  if (bal !== null) {
    // MEASURED, not a round number: EP14 spent 52.5 on b-roll plus 4.0 on the two
    // cover heroes. Warn while there are fewer than THREE episodes left, so the
    // conversation happens with two in hand rather than on the morning it stops.
    const PER_EPISODE = 56.5;
    const left = Math.floor(bal / PER_EPISODE);
    const low = bal < 3 * PER_EPISODE;
    h += '<div><span class="lbl">Higgsfield</span><span class="val' +
      (low ? " warn" : "") + '">' + esc(bal.toFixed(2)) + " credits" +
      (low ? " · about " + left + " more episode" + (left === 1 ? "" : "s") : "") +
      "</span></div>";
  }

  return h + "</div>";
}

// ── the thread ───────────────────────────────────────────────────────────
function threadFor(ep) {
  const msgs = MSGS.get(ep.id) || [];
  const open = UI.open.has(ep.id);
  let h = '<div class="thread"><button class="thread-toggle" data-act="thread" data-ep="' + ep.id + '">' +
    (open ? "▾" : "▸") + " Thread" +
    (msgs.length ? ' <span class="cnt">' + msgs.length + "</span>" : "") + "</button>";

  if (!open) return h + "</div>";

  h += '<div class="msgs">';
  if (!msgs.length) h += '<p class="nomsg">Nothing here yet. Ask the engine anything.</p>';
  for (const m of msgs) {
    const who = (m.sender || "").toLowerCase();
    h += '<div class="msg ' + (who === "engine" ? "engine" : who === "hugh" ? "hugh" : "") + '">' +
      '<div class="m-h"><span>' + esc(m.sender) + "</span>" +
      (m.kind && m.kind !== "note" ? '<span class="m-k">' + esc(m.kind.replace("_", " ")) + "</span>" : "") +
      "<span>" + esc(fmtDate(m.created_at)) + "</span>" +
      (m.handled ? '<span class="m-done">✓ handled</span>' : "") +
      '</div><div class="m-b">' + esc(m.body) + "</div></div>";
  }
  h += "</div>";

  h += '<div class="chatbox"><textarea id="chat-' + ep.id +
    '" placeholder="Write a note, or ask for a change…" aria-label="Message"></textarea>' +
    '<div class="chatrow"><select id="kind-' + ep.id + '" aria-label="Message type">' +
    '<option value="note">Note</option><option value="change_request">Change request</option>' +
    '</select><button class="btn" data-act="send" data-ep="' + ep.id + '">Send</button></div></div>';

  return h + "</div>";
}

/* The only inputs that must NOT survive a re-render. `urlin` is the new-article box:
 * it is cleared deliberately once an episode is created, and re-filling it would
 * invite a duplicate. `email` is the sign-in box. Everything else is an operator's
 * work in progress and is protected. */
const NEVER_HARVEST = new Set(["urlin", "twowayin", "email", "q", "search"]);

/* Keep whatever the operator has typed across a realtime-triggered re-render. */
function harvestDrafts() {
  document.querySelectorAll("textarea[id^='chat-']").forEach((t) => {
    const id = t.id.slice(5);
    if (t.value) UI.drafts.set(id, t.value); else UI.drafts.delete(id);
  });
  document.querySelectorAll("select[id^='kind-']").forEach((s) => UI.kinds.set(s.id.slice(5), s.value));
  // Where she had scrolled to in each on-card script preview, before the rebuild
  // throws the node away. Restored in restoreDrafts().
  // ⚠️ THE SCROLLER IS THE <pre>, NOT THE BOX. `.scriptbox` is overflow:hidden;
  // `.scriptbox pre` carries max-height:44vh and overflow:auto. The first version
  // of this harvested the box and read 0 every time — a preserve that preserved
  // nothing, and it would have passed a test that only checked "no error".
  // Keyed on the BOX's id, since the <pre> has none.
  document.querySelectorAll(".scriptbox > pre").forEach((p) => {
    if (p.scrollTop) UI.scroll.set(p.parentElement.id, p.scrollTop);
  });
  // EVERY input on a card is an edit-in-progress. Keyed by the full input id.
  //
  // 🔴 C1, 2 Aug 2026 — WHY THIS IS NOW A SKIP-LIST AND NOT AN ALLOW-LIST.
  // This line used to read `input[id^='w-']`: only the Words Gate boxes. The publish
  // card's two inputs (`pub-url-…`, `pub-ebook-…`) matched nothing, so they were
  // never harvested, and `renderBoard()` rebuilt them from the server row every time
  // the 30-second poll fired. Jodie: "it keeps disappearing if I move away from the
  // screen to get the youtube link before I have saved it." She was right, and the
  // card is IMPOSSIBLE to fill without leaving the page — it wants the live YouTube
  // URL and the public e-book link, which live in two other places, and there is one
  // clipboard. EP13 was only published because its two values were written straight
  // to the rail, bypassing the card.
  //
  // A HAND-MAINTAINED ALLOW-LIST MEANS EVERY FIELD ADDED LATER IS UNPROTECTED BY
  // DEFAULT, and nobody finds out until an operator loses work. Inverted: everything
  // with an id is protected, and the two shell inputs that must NOT persist are named.
  document.querySelectorAll("input[id], textarea[id]").forEach((i) => {
    if (NEVER_HARVEST.has(i.id) || i.id.startsWith("chat-")) return;
    if (i.type === "checkbox" || i.type === "radio" || i.type === "file") return;
    if (i.value) UI.words.set(i.id, i.value); else UI.words.delete(i.id);
  });
}
/* Once a write lands, the saved row is the truth — drop the in-progress copies
 * for that episode so they can't overwrite what was just stored. */
/* ONE FIELD has been saved. It stops pausing the board, and nothing else does.
 *
 * 🔴 THE FREEZE JODIE AND HUGH HIT WHILE PUBLISHING (16 Aug 2026). The rule below
 * in clearWordDrafts — "a saved field is no longer unsaved, so it must stop pausing
 * the board… a guard that never lets go is its own fault" — was written for the
 * words gate and only ever applied there. The publish card never released anything,
 * so after Save the box stayed marked as being typed in, renderBoard() went on
 * returning early ("the node she is in is never touched"), and the card could not
 * redraw. THE WRITES ALL LANDED — EP25, EP26 and EP27 are published with both links
 * — and the board simply never said so.
 *
 * ⚠️ PER FIELD, NEVER PER EPISODE, and that is not fussiness. clearWordDrafts(id)
 * releases everything on the card, and the publish card exists precisely so the two
 * links can be banked ONE AT A TIME while the other is still half-typed (C1, 2 Aug:
 * "it keeps disappearing if I move away to get the youtube link"). Releasing the
 * whole card on a single save would drop the pause protecting the other box — the
 * same fault, one field over. */
function fieldSaved(boxId) {
  UI.words.delete(boxId);
  UI.dirty.delete(boxId);
}

function clearWordDrafts(id) {
  [...UI.words.keys()].forEach((k) => { if (k.endsWith("-" + id)) UI.words.delete(k); });
  // A saved field is no longer unsaved, so it must stop pausing the board.
  // Without this the pause would outlive the edit and the board would freeze
  // until a reload — a guard that never lets go is its own fault.
  [...UI.dirty].forEach((k) => { if (k.endsWith("-" + id)) UI.dirty.delete(k); });
}
function restoreDrafts() {
  UI.drafts.forEach((v, id) => { const t = $("chat-" + id); if (t) t.value = v; });
  UI.kinds.forEach((v, id) => { const s = $("kind-" + id); if (s) s.value = v; });
  UI.words.forEach((v, id) => { const i = $(id); if (i && v) i.value = v; });
  // Threads read newest-last, so start them scrolled to the bottom.
  document.querySelectorAll(".msgs").forEach((m) => { m.scrollTop = m.scrollHeight; });
  // THE ON-CARD SCRIPT PREVIEW KEEPS ITS PLACE. Jodie, 8 Aug: reading the script
  // on the card, it "jumps to the top every ~30s" — board bug 1 again, on the
  // one surface still inside #lanes. The editor is the real reading surface and
  // is immune, but a preview that throws you back to the top while you are
  // halfway down it is the same insult in miniature, and this costs four lines.
  // Keyed on the box id, which already carries the episode id.
  UI.scroll.forEach((v, id) => {
    const p = $(id) && $(id).querySelector("pre");
    if (p) p.scrollTop = v;
  });
}

// ── writes (idempotent: one in-flight write per key, buttons lock) ───────
async function writeEpisode(id, patch, key, btn) {
  const k = key || id + ":" + Object.keys(patch).join(",");
  if (inflight.has(k)) return false;           // swallows the double-click
  inflight.add(k);
  if (btn) btn.disabled = true;
  const { error } = await db.from("episodes").update(patch).eq("id", id);
  inflight.delete(k);
  if (error) {
    toast("toast", "Could not save: " + error.message, false);
    if (btn) btn.disabled = false;
    return false;
  }
  await loadAll();
  // 🔴 RE-ENABLE ON SUCCESS TOO, not only on error. The button was normally replaced
  // by the redraw inside loadAll(), so leaving it disabled looked harmless — until a
  // redraw legitimately did NOT happen (another field on the card still unsaved), and
  // then the operator was left holding a permanently greyed button on a write that had
  // in fact succeeded. "It just sits there hanging, greyed out slightly." A disabled
  // control is a claim that something is still in flight, and nothing is.
  if (btn) btn.disabled = false;
  return true;
}

/* THE PREVIEW UPDATES AS SHE TYPES. Without this she would see the title her words
 * became only after saving — which is the same "find out afterwards" this fixes. */
$("lanes").addEventListener("input", (e) => {
  const box = e.target;
  if (!box || !box.id || box.id.indexOf("w-title-") !== 0) return;
  const id = box.id.slice("w-title-".length);
  const prev = document.querySelector('[data-ytprev="' + id + '"] .yt-v');
  if (prev) prev.textContent = ytTitleFrom(box.value) || "—";
  const smellBox = document.querySelector('[data-ytsmell="' + id + '"]');
  if (smellBox) {
    const s = titleSmell(box.value);
    smellBox.innerHTML = s.length
      ? "⚑ " + esc(s.join("  ")) + " <i>Only a suggestion — approve it anyway if " +
        "that is the title you want.</i>"
      : "";
  }
});

$("lanes").addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-act]");
  if (!btn) return;
  const act = btn.getAttribute("data-act");
  const id = btn.getAttribute("data-ep");
  const ep = EPISODES.find((x) => x.id === id);
  if (!ep) return;

  // THE EDITOR'S ENTRY POINT. Delegated, so it survives the 30s rebuild that
  // replaces every button inside #lanes.
  if (act === "edit-script") {
    harvestDrafts();                 // don't lose anything typed elsewhere first
    await openScript(id);
    return;
  }

  if (act === "thread") {
    harvestDrafts();
    if (UI.open.has(id)) UI.open.delete(id); else UI.open.add(id);
    renderBoard();
    return;
  }

  if (act === "script-read") {
    // Half of the Script Gate. Never set by anything but this click.
    const on = btn.checked;
    if (!(await writeEpisode(id, { script_read: on }, id + ":read", null))) btn.checked = !on;
    else {
      toast("toast", on ? "Script marked as read." : "Script no longer marked as read.", true);
      /* 🔴 SWITCH THE BUTTON HERE, IN THE DOM — DO NOT WAIT FOR A RE-RENDER.
       * renderBoard() returns early while any field is dirty (the C1 pause that
       * protects her typing), so on the one card where she has just edited the
       * hook, title or byline, no re-render is ever going to arrive. Refresh
       * does not rescue it either — loadAll() calls renderBoard() unforced and
       * bails on the same line.
       *     THE GATE IS NOT WEAKENED: the rail write above is still the only
       *     thing that sets script_read, and approve-words re-reads the row.
       * This only stops the SCREEN lying about what the rail already says. */
      // A two-way's words card carries the same tick (23 Dec 2026); its button is
      // "approve-twoway-words". A card has one or the other, never both.
      const ok = document.querySelector(
        '[data-act="approve-words"][data-ep="' + CSS.escape(id) + '"], ' +
        '[data-act="approve-twoway-words"][data-ep="' + CSS.escape(id) + '"]');
      if (ok) ok.disabled = !on;
      const hint = document.querySelector(
        '[data-tickhint="' + CSS.escape(id) + '"]');
      if (hint) hint.hidden = on;
    }
    return;
  }

  if (act === "approve-words") {
    // Save the operator's edits AND close the gate in one write — what's in the
    // boxes is what gets built, so the two must never drift apart.
    const val = (n) => ($("w-" + n + "-" + id)?.value || "").trim();
    const title = val("title"), doc = val("doc");
    if (!title) { toast("toast", "The title can’t be empty.", false); return; }
    if (doc && !safeUrl(doc)) { toast("toast", "That script link isn’t a valid https URL.", false); return; }
    // THE GATE DOES NOT WEAKEN — it stops asking for a DOC and starts asking for
    // a SCRIPT. Ruling A5: the script's home is the rail, so an episode written
    // in the script box has nothing to link and never will. What is refused is
    // approving words with NO SCRIPT AT ALL, which is the thing that actually
    // matters and is what the old Doc check was standing in for.
    if (!doc && !(ep.script_snapshot || "").trim()) {
      toast("toast", "There’s no script for this episode yet — nothing to read or approve.", false);
      return;
    }
    const patch = {
      title, hook: val("hook"), byline: val("byline"),
      script_read: true, title_approved: true,
      // 🕐 THE CLICK ITSELF, and it is NOT script_approved_at. That one is written
      // by the ENGINE at script_sync when the build re-reads the text — EP19's is
      // two seconds after started_at, so it measures the build, not the wait. The
      // number wanted is "approval -> render startable", and with only the engine's
      // stamp the interval collapses to roughly zero and always looks excellent.
      // A measurement that cannot report a delay is not a measurement. (Item 11.)
      words_approved_at: new Date().toISOString(),
    };
    // Only ever WRITE the Doc URL when there is a field for it (an episode that
    // still has a Doc). Sending "" on a rail episode would write an empty string
    // where the column is NULL, and `fetch_script` branches on that value.
    if ($("w-doc-" + id)) patch.script_doc_url = doc;
    if (await writeEpisode(id, patch, id + ":words", btn)) {
      clearWordDrafts(id);      // saved — the DB is now the truth, not the boxes
      toast("toast", "Script read and words approved — the build can start.", true);
    }
    return;
  }

  /* A TWO-WAY'S WORDS (Jodie, 23 Dec 2026) — see gateTwoWayWords. Two locks, both about
   * WHICH TEXT she approved: the text on screen must hash to the sha the runner posted,
   * and the write only lands while the rail still holds that sha. */
  if (act === "approve-twoway-words") {
    if (!isTwoWay(ep)) return;
    const pre = document.querySelector("#tw-script-" + CSS.escape(id) + " pre");
    const shown = pre ? pre.textContent : "";
    const sha = pre ? (pre.getAttribute("data-sha") || "") : "";
    const title = ($("tw-title-" + id)?.value || "").trim();
    if (!title) { toast("toast", "The title can’t be empty.", false); return; }
    if (!shown || !sha) { toast("toast", "There’s no script on this card to approve.", false); return; }
    if ((await sha256Hex(shown)) !== sha) {
      toast("toast", "What is on screen is not the script Claude Code posted, so it can’t be " +
                     "approved. Reload the page and read it again.", false);
      return;
    }
    btn.disabled = true;
    // Lands only while the rail holds THIS text and HER tick — as approve-words re-reads
    // script_read, so the tick is never just a picture of a tick.
    const { data, error } = await db.from("episodes")
      .update({ title, title_approved: true, words_approved_at: new Date().toISOString() })
      .eq("id", id).eq("script_sha256", sha).eq("script_read", true).select("id");
    btn.disabled = false;
    if (error) { toast("toast", "Could not save: " + error.message, false); return; }
    if (!data || !data.length) {
      const { data: cur } = await db.from("episodes").select("script_sha256,script_read")
        .eq("id", id).single();
      toast("toast", cur && cur.script_sha256 !== sha
        ? "The script changed while you were reading it, so nothing was approved. The new " +
          "version is on the card now — please read it again."
        : "Nothing was approved: your “I’ve read the script” tick hasn’t saved. Tick it " +
          "again, then approve.", false);
      await loadAll();
      return;
    }
    clearWordDrafts(id);
    toast("toast", "Script approved. Claude Code carries on from here and stops at the HeyGen " +
                   "paste step.", true);
    await loadAll();
    return;
  }

  if (act === "twoway-ask-change") {
    if (!isTwoWay(ep)) return;
    const note = ($("tw-change-" + id)?.value || "").trim();
    if (!note) { toast("toast", "Type what should change first.", false); return; }
    // Asking for a change withdraws any approval: what she approved is not what she wants.
    if (await writeEpisode(id, { script_notes: note, script_read: false, title_approved: false,
                                 words_approved_at: null }, id + ":tw-change", btn)) {
      clearWordDrafts(id);
      toast("toast", "Sent to Claude Code. Nothing is approved; the new version will appear " +
                     "on this card for you to read.", true);
    }
    return;
  }

  /* 🔴 EACH WORD IS NAMED TO ITS OWN COLUMN, in one statement, read straight from its
   * own box. There is no list, no loop and no shared variable the two could pass
   * through — the EP21 crossing had to be made impossible here, not just unlikely.
   * The title is not in the patch at all, so this card cannot touch it. */
  if (act === "packaging-entry") {
    const hook = ($("pe-hook-" + id)?.value || "").trim();
    const byline = ($("pe-byline-" + id)?.value || "").trim();
    const blankOk = !!$("pe-blank-" + id)?.checked;
    if ((!hook || !byline) && !blankOk) {
      toast("toast", "Type the missing word, or tick the box to leave it blank on " +
                     "purpose. Nothing is filled in for you.", false);
      return;
    }
    // "" IS A DECISION AND NULL IS NOT. An empty box only becomes "" because the tick
    // above says she meant it; that is what stops the engine asking again for ever.
    const patch = { hook: hook, byline: byline };
    // The notes ride the same save, named to their own column. Sent only when typed,
    // so an episode without notes sends the very patch it always did.
    const notes = ($("pe-notes-" + id)?.value || "").trim();
    if (notes) patch.script_notes = notes;
    if (await writeEpisode(id, patch, id + ":packaging-entry", btn)) {
      clearWordDrafts(id);
      toast("toast", "Saved — the studio can start on this one now.", true);
    }
    return;
  }

  if (act === "save-doc") {
    const doc = ($("w-doc-" + id)?.value || "").trim();
    if (!safeUrl(doc)) { toast("toast", "Paste the Doc’s https link first.", false); return; }
    if (await writeEpisode(id, { script_doc_url: doc }, id + ":doc", btn)) {
      clearWordDrafts(id);
      toast("toast", "Script Doc linked.", true);
    }
    return;
  }

  if (act === "render-started") {
    // Under the locked order this is usually clicked WHILE the engine is still
    // building, so it records render_started_at and leaves the status alone —
    // the engine reads the stamp and walks itself into `rendering`. Clicked at
    // the awaiting_render park (the fallback path) it also advances the status.
    const patch = { render_started_at: new Date().toISOString() };
    if (ep.status === "awaiting_render") patch.status = "rendering";
    const k = id + ":render";
    if (inflight.has(k)) return;
    inflight.add(k);
    btn.disabled = true;
    let { error } = await db.from("episodes").update(patch).eq("id", id);
    if (error && /render_started_at/.test(error.message || "")) {
      // Migration 003 isn't applied yet — degrade honestly rather than block.
      delete patch.render_started_at;
      error = Object.keys(patch).length
        ? (await db.from("episodes").update(patch).eq("id", id)).error : null;
      inflight.delete(k);
      await loadAll();
      toast("toast", "Render noted, but the board can’t remember it yet — " +
                     "migration 003 (render_started_at) hasn’t been applied.", false);
      return;
    }
    inflight.delete(k);
    if (error) { toast("toast", "Could not save: " + error.message, false); btn.disabled = false; return; }
    await loadAll();
    toast("toast", "Render marked as started — I’ll keep building alongside it.", true);
    return;
  }

  if (act === "cover") {
    const pick = btn.getAttribute("data-pick");
    // At the awaiting_cover gate the pick also advances the episode; picked
    // early (while rendering) it records the choice only — the lane stays
    // truthful and the engine advances itself when the master lands.
    const patch = ep.status === "awaiting_cover"
      ? { cover_choice: pick, status: "assembling" }
      : { cover_choice: pick };
    if (await writeEpisode(id, patch, id + ":cover", btn))
      toast("toast", "Cover " + pick + " chosen" +
        (patch.status ? " — assembling." : " — noted for assembly."), true);
    return;
  }

  /* ── "NEITHER — ASK FOR DIFFERENT ONES" (Option B) ────────────────────────
   * Opening the box is not sending. Jodie can change her mind between the two,
   * and a one-tap irreversible request on a spend-adjacent action is exactly the
   * shape this studio avoids. */
  if (act === "cover-more-open") {
    const box = $("askbox-" + id);
    if (box) { box.hidden = false; ($("askwhy-" + id) || {}).focus?.(); }
    return;
  }

  if (act === "cover-more") {
    // 🔴 THE CLICK COSTS NOTHING. It records a REQUEST — the first moment in the
    // whole pipeline where "not these" is stored in a form the machine can see
    // (E16 part 2; until now it was a file moved aside, "a convention the code
    // cannot see"). The studio writes fresh prompts as a separate, deliberate act.
    // Nothing halts: the episode does not flag, does not go red, and Gordon keeps
    // rendering. The two tiles above stay tappable, because a request is not a veto.
    const why = ($("askwhy-" + id)?.value || "").trim();
    const shown = btn.getAttribute("data-pair") || "";
    if (inflight.has(id + ":covermore")) return;
    btn.disabled = true;
    // 🔴 (c) A PAIR CAN ONLY BE TURNED DOWN IF IT IS THE ONE ON HER SCREEN. Asked of the
    // RAIL at the moment of sending, not of the card: the card is exactly what went stale.
    const { data: got, error: rerr } = await db.from("episodes")
      .select("id,cover_round,cover_a_url,cover_b_url,cover_more_requested_at,cover_rounds")
      .eq("id", id).single();
    // One row from .single(); tolerate a list too, and take THIS episode's row from it.
    const fresh = Array.isArray(got) ? got.find((r) => r.id === id) : got;
    if (rerr || !fresh) {
      toast("toast", "Could not check the covers just now — nothing was sent. Try again.", false);
      btn.disabled = false;
      return;
    }
    if (coverPairKey(fresh) !== shown || coverMaking(fresh)) {
      fieldSaved("askwhy-" + id);
      await loadAll();
      toast("toast", coverMaking(fresh)
        ? "Fresh covers are already being made — they’ll appear here by themselves."
        : "New covers have just arrived — have a look at them first. Nothing was sent.", false);
      return;
    }
    // (a) THE BOX LETS GO AND THE CARD SAYS WHAT IS HAPPENING, BEFORE THE WRITE.
    // Releasing the note box is what un-pauses the board; UI.coverAsked holds the
    // "making" state until the rail shows a different pair.
    fieldSaved("askwhy-" + id);
    UI.coverAsked.set(id, shown);
    const node = document.querySelector('[data-card="' + CSS.escape(id) + '"]');
    if (node) node.outerHTML = cardFor(ep);
    const patch = { cover_more_requested_at: new Date().toISOString() };
    if (why) patch.cover_more_note = why;
    if (await writeEpisode(id, patch, id + ":covermore", null)) {
      toast("toast", "Asked for different covers — they’ll appear here by themselves. " +
                     "You can still pick one of these.", true);
    } else {
      UI.coverAsked.delete(id);                     // nothing was asked: put Send back
      await loadAll();
    }
    return;
  }

  if (act === "approve") {
    const field = btn.getAttribute("data-field");
    const patch = {};
    patch[field] = true;
    // Closing the fourth gate advances the episode, in the same write.
    const rest = APPROVALS.filter((a) => a.field !== field);
    if (rest.every((a) => ep[a.field])) {
      patch.status = "ready";
      // 🔴 AND THE SENTENCE THAT HAS JUST EXPIRED GOES WITH IT. `progress_step` was
      // written "Waiting on you — four approvals" when the build parked here, and
      // THIS is the moment it stops being true — the board is the only thing that
      // ever sets `ready`, so there is nowhere else it could be cleared. Left
      // behind, it is what the rail row and the engine's `status` output go on
      // saying about a finished episode, which is how EP28 read all afternoon.
      // Derive it where it is shown; clear it where it dies.
      patch.progress_step = null;
    }
    if (await writeEpisode(id, patch, id + ":" + field, btn)) {
      toast("toast", patch.status === "ready"
        ? "All four approved — ready to publish."
        : "Approved.", true);
    }
    return;
  }

  if (act === "unapprove") {
    const field = btn.getAttribute("data-field");
    const patch = {};
    patch[field] = false;
    // Pull it back. Also when this page still says awaiting_approval: the saved row may be ready.
    if (ep.status === "ready" || ep.status === "awaiting_approval") patch.status = "awaiting_approval";
    if (await writeEpisode(id, patch, id + ":" + field, btn)) toast("toast", "Approval removed.", true);
    return;
  }

  // THE WHOLE SCRIPT, IN ONE ACTION. Copying 1,484 words by dragging a selection
  // across a scrolling panel is not a workflow — and the panel is read-only, so
  // there is no other way to get the words out of it.
  if (act === "copy-script") {
    const script = (ep.script_snapshot || "").trim();
    if (!script) { toast("toast", "There’s no script on this one yet.", false); return; }
    try {
      await navigator.clipboard.writeText(script);
      const n = script.split(/\s+/).filter(Boolean).length;
      toast("toast", "Script copied — all " + n + " words. Paste it into HeyGen.", true);
    } catch (e) {
      toast("toast", "Couldn’t copy automatically — select the script and copy it.", false);
    }
    return;
  }

  if (act === "copy-heygen") {
    const name = ep.heygen_name || "";
    if (!name) { toast("toast", "No project name on this one yet.", false); return; }
    try {
      await navigator.clipboard.writeText(name);
      toast("toast", "Project name copied — paste it into HeyGen.", true);
    } catch (e) {
      // Clipboard access can be refused (no https, no permission). Say so instead
      // of failing silently, and leave the name selectable on the card either way.
      toast("toast", "Couldn't copy automatically — select the name and copy it.", false);
    }
    return;
  }

  if (act === "auto-start" || act === "auto-save") {
    if (!autoToStart(ep)) return;
    const patch = {};
    for (const [f] of AUTO_NEEDS) patch[f] = ($("st-" + f + "-" + id)?.value || "").trim();
    const need = autoMissing(patch);
    const go = act === "auto-start";
    if (go && need.length) {
      toast("toast", "Not started yet. Still needed: " + need.join(", ") + ".", false);
      return;
    }
    const url = patch.source_url && safeUrl(patch.source_url);
    if (patch.source_url && !url) { toast("toast", "That article link isn’t a full web address.", false); return; }
    // An empty box must stay "never supplied", or the board would read it as answered.
    for (const [f] of AUTO_NEEDS) if (!patch[f]) delete patch[f];
    const words = ($("sw-" + id)?.value || "").trim();
    const head = seriesHead({ ...ep, ...patch });
    if (head && words) patch.youtube_title = head + " | " + words;
    if (go) patch.build_state = { ...(ep.build_state || {}),
      auto_start: { at: new Date().toISOString(), by: senderFor(SESSION?.user?.email) } };
    const k = id + ":auto-start";
    if (inflight.has(k)) return;                 // a double click is one start
    inflight.add(k); btn.disabled = true;
    // Lands only on a row that is still waiting and has not moved since it was drawn.
    let q = db.from("episodes").update({ ...patch, updated_at: new Date().toISOString() })
      .eq("id", id).eq("status", "queued");
    q = ep.updated_at ? q.eq("updated_at", ep.updated_at) : q.is("updated_at", null);
    const { data, error } = await q.select("id");
    inflight.delete(k); btn.disabled = false;
    if (error) { toast("toast", "Could not save: " + error.message, false); return; }
    if (!data || !data.length) {
      toast("toast", "This card had changed, so nothing was saved. Check the boxes and press it again.", false);
      await loadAll();
      return;
    }
    for (const [f] of AUTO_NEEDS) fieldSaved("st-" + f + "-" + id);
    fieldSaved("sw-" + id);
    await loadAll();
    toast("toast", go ? "Started. The script is being written; next you’ll be asked to listen to Gordon."
                      : "Saved. Nothing has started.", true);
    return;
  }

  if (act === "search-words") {
    const words = ($("sw-" + id)?.value || "").trim();
    if (!words) { toast("toast", "Type the search words first.", false); return; }
    const title = seriesHead(ep) + " | " + words;
    if (title.length > 100) { toast("toast", "That makes the title " + title.length + " letters. YouTube takes 100.", false); return; }
    fieldSaved("sw-" + id);
    if (await writeEpisode(id, { youtube_title: title }, id + ":words", btn))
      toast("toast", "Saved. The YouTube title is: " + title, true);
    return;
  }

  if (act === "listen-wrong") {
    const heard = ($("lw-" + id)?.value || "").trim();
    if (!heard) { toast("toast", "Type what you heard first.", false); return; }
    // The flag STAYS UP: nothing is built, and no other video is made, until she says so.
    if (await writeEpisode(id, { needs_look: true, needs_look_message:
        "Something is wrong with Gordon's video. You said: “" + heard + "”\n" +
        "Nothing has been put together, and no other video will be made without your yes. " +
        "Claude Code will look at it and come back to you." }, id + ":listen", btn)) {
      await db.from("messages").insert({ episode_id: id, sender: senderFor(SESSION?.user?.email),
                                         kind: "change_request", body: "Gordon's video: " + heard });
      fieldSaved("lw-" + id);
      await loadAll();
      toast("toast", "Thank you. It’s stopped until this is sorted.", true);
    }
    return;
  }

  if (act === "clear-look") {
    const kept = keepsIt((EPISODES.find((e) => e.id === id) || {}).needs_look_message);
    if (await writeEpisode(id, { needs_look: false, needs_look_message: null }, id + ":look", btn)) {
      toast("toast", kept ? "Kept as it is. The build carries on." : "Cleared.", true);
      /* 🔴 DROP THE CARD HERE, IN THE DOM — the same fault as the Script Gate tick
       * one screen up, and the same fix. The rail says the flag is gone; the SCREEN
       * kept showing "⚠ Needs a look" with its button until a re-render arrived, and
       * renderBoard() returns early while any field is dirty (the C1 pause that
       * protects her typing). So on the one card she has been editing, no re-render
       * is coming, Refresh does not rescue it, and the board asks her to sort a thing
       * she has already sorted.
       *     ASKED TWICE IS WORSE THAN ASKED LATE: the second ask makes her doubt the
       *     first click landed, and the honest response to that doubt is to click it
       *     again — on a flag the engine may have legitimately re-raised by then.
       * The gate is not weakened: the rail write above is still the only thing that
       * clears needs_look, and the next poll re-renders from the row either way. */
      const block = btn.closest(".needlook");
      if (block && block.remove) block.remove();
    }
    return;
  }

  // Each link banks on its own, so neither has to be held in the head (or the
  // clipboard) while the other is fetched. C1, 2 Aug 2026.
  if (act === "save-pub-ebook" || act === "save-pub-url") {
    const isEbook = act === "save-pub-ebook";
    const boxId = (isEbook ? "pub-ebook-" : "pub-url-") + id;
    const val = ($(boxId).value || "").trim();
    if (!val) { toast("toast", "Paste the link first.", false); return; }
    if (!safeUrl(val)) { toast("toast", "That doesn't look like a link (https://…).", false); return; }
    const patch = {};
    patch[isEbook ? "ebook_link" : "published_url"] = val;
    if (await writeEpisode(id, patch, id + ":" + act, btn)) {
      // The saved row is now the truth for THIS field, so drop its in-progress copy
      // — otherwise the draft would keep overwriting what was just stored — AND stop
      // it pausing the board, or the card can never redraw to show the save landed.
      fieldSaved(boxId);
      renderBoard();               // say so now, not at the next 30s poll
      toast("toast", isEbook ? "E-book link saved." : "YouTube link saved.", true);
    }
    return;
  }

  if (act === "publish") {
    const url = ($("pub-url-" + id).value || "").trim();
    const ebook = ($("pub-ebook-" + id).value || "").trim();
    if (!safeUrl(url)) { toast("toast", "Paste the live YouTube URL first (https://…).", false); return; }
    // THE E-BOOK LINK IS THE ONE THING THE STUDIO HAS NEVER CAPTURED. In fourteen
    // episodes it has been populated ONCE (EP13), and only because it was written by
    // hand. Seven published episodes have none, and those links now exist only inside
    // the live YouTube descriptions. It is the link that sells the subscriptions.
    // WARN, DO NOT BLOCK — and RECORD that the skip was deliberate, so "no link" can
    // be told apart from "nobody was asked".
    if (!ebook && !confirm(
        "No public e-book link.\n\nThat link is how this episode earns its " +
        "subscriptions, and it is the one field the studio has never reliably " +
        "captured — seven published episodes have none, recoverable only from their " +
        "live YouTube descriptions.\n\nPublish without it anyway?")) {
      return;
    }
    // `progress_step: null` for the same reason as the fourth approval above: the
    // stored line is about a stage this episode has now left, and a published
    // episode carrying "Your turn — publish" is the same lie one step further on.
    const patch = { status: "published", published_url: url, progress_step: null,
                    finished_at: new Date().toISOString() };
    if (ebook) patch.ebook_link = ebook;
    else patch.notes = ((ep.notes ? ep.notes + "\n" : "") +
      "ebook_link skipped deliberately at publish, " + new Date().toISOString().slice(0, 10));
    if (await writeEpisode(id, patch, id + ":publish", btn)) {
      // Both links are now stored, so neither box is unsaved typing any more. Without
      // this the card goes on offering "Mark as published" for an episode that IS
      // published — the stale-surface fault E23c is about, and the shape that had
      // Hugh clicking a dead button.
      fieldSaved("pub-url-" + id);
      fieldSaved("pub-ebook-" + id);
      renderBoard();
      toast("toast", "Published — nice one.", true);
    }
    return;
  }

  if (act === "send") {
    const box = $("chat-" + id);
    const body = (box.value || "").trim();
    if (!body) { toast("toast", "Type something first.", false); return; }
    const kind = $("kind-" + id).value || "note";
    const k = id + ":msg";
    if (inflight.has(k)) return;
    inflight.add(k);
    btn.disabled = true;
    const { error } = await db.from("messages").insert({
      episode_id: id, sender: senderFor(SESSION?.user?.email), kind, body,
    });
    inflight.delete(k);
    if (error) { toast("toast", "Could not send: " + error.message, false); btn.disabled = false; return; }
    box.value = "";
    UI.drafts.delete(id);
    UI.open.add(id);
    await loadAll();
    toast("toast", kind === "change_request" ? "Change request sent." : "Note posted.", true);
  }
});

// ── realtime ─────────────────────────────────────────────────────────────
let reloadTimer = null;
function bumpReload() {                  // a burst of row changes = one reload
  clearTimeout(reloadTimer);
  reloadTimer = setTimeout(loadAll, 250);
}
function subscribeRealtime() {
  if (channel) return;
  channel = db.channel("studio")
    .on("postgres_changes", { event: "*", schema: "public", table: "episodes" }, bumpReload)
    .on("postgres_changes", { event: "*", schema: "public", table: "messages" }, bumpReload)
    .subscribe();
}
// A safety net in case the socket quietly drops.
setInterval(() => { if (SESSION) loadAll(); }, 30000);

/* 🔴 THE BOARD LOOKED STUCK WHEN IT WAS NOT, AND NEITHER GUARD ABOVE COVERS IT.
 *
 * The cache-bust half of this is already solved: index.html's asset links carry a hash
 * OF THE BYTES (stamp_assets.py), re-checked by test_asset_stamp.py. The stale board is
 * not stale CODE.
 *
 * It is a BACKGROUND TAB. Browsers throttle timers hard in a hidden tab — Chrome drops
 * them to roughly once a minute and can freeze them entirely — and a WebSocket that dies
 * while hidden reconnects only when something asks it to. So the 30-second net above is
 * not running at 30 seconds, and possibly not at all. Come back to the tab and the board
 * shows what it knew when you left: an episode that has since moved three stages still
 * sitting at the old one.
 *
 *     THAT IS INDISTINGUISHABLE FROM A STOPPED ENGINE — and it is the same class of lie
 *     as 28 Jul, when this board went on saying "Working for 1 d 1 hr" while the engine
 *     was dead. Same fault, sides swapped: now it hides work that IS happening.
 *
 * So the moment the tab is looked at again: refetch, and check the socket is really
 * joined rather than trusting that `channel` being set means it is alive.
 */
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "visible" || !SESSION) return;
  const state = channel && channel.state;
  if (channel && state !== "joined") {          // it died while we were away
    try { db.removeChannel(channel); } catch (e) { /* already gone */ }
    channel = null;
  }
  subscribeRealtime();
  loadAll();
});

db.auth.onAuthStateChange(() => route());
route();
