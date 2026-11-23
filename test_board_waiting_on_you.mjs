/* THE "WAITING ON YOU" STRIP, AND A PUBLISHED TWO-WAY THAT STOPPED ASKING (23 Nov 2026).
 *
 * Jodie, 23 Nov: with three episodes on the board she needs to see at a glance which one
 * is waiting for her — and EP57, EP58, EP59 must show as published, their state READ FROM
 * THE RAIL, nothing else about them changed.
 *
 * CONTROL FIRST: EP57's real row (status published, but `twoway.gate` still "publish",
 * because the runner only writes that field while it runs). test_board_twoway.mjs's
 * "done" fixture had gate:null, which is why this fault passed it. Here the fixture is
 * the row as it really is on the rail.
 *
 * Drives app.js's real functions in a VM. Reads no source text.
 *   node test_board_waiting_on_you.mjs
 */
import { readFileSync } from "node:fs";
import vm from "node:vm";

const src = readFileSync(new URL("./app.js", import.meta.url), "utf8");
const house = JSON.parse(readFileSync(new URL("./docs/house-form.json", import.meta.url), "utf8"));
const el = new Proxy({}, {
  get: (_t, k) => (k === "classList" || k === "style" ? el : () => {}), set: () => true });
const sandbox = {
  supabase: { createClient: () => new Proxy({}, {
    get: () => new Proxy(() => undefined, {
      get: () => () => undefined, apply: () => undefined }) }) },
  document: { getElementById: () => el, querySelector: () => el,
              querySelectorAll: () => [], addEventListener: () => {}, body: el },
  window: { addEventListener: () => {}, location: { hash: "", href: "" } },
  location: { hash: "", href: "" },
  navigator: { clipboard: { writeText: async () => {} } },
  fetch: async () => ({ ok: true, json: async () => house }),
  setTimeout: () => 0, setInterval: () => 0, clearInterval: () => {}, console,
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(src, sandbox, { filename: "app.js" });
const run = (code) => vm.runInContext(code, sandbox);

let pass = 0; const fails = [];
function check(n, fn) {
  try { fn(); pass++; console.log("  ok  " + n); }
  catch (e) { fails.push([n, e.message]); console.log("  !!  " + n + "\n      " + e.message); }
}
function assert(c, m) { if (!c) throw new Error(m); }

const mins = (m) => new Date(Date.now() - m * 60 * 1000).toISOString();
const now = mins(0);
const readers = { BB: "Gordon", BM: "Steve" };

// ── the rows, shaped as the rail holds them ──────────────────────────────────────
const R = {
  // EP57 AS IT REALLY IS ON THE RAIL (read 23 Nov 2026): published, stale gate.
  ep57: { id: "57", ep_number: 57, format: "two-way", status: "published",
          title: "Staking the Heart of the Game Part 4", published_url: "https://youtu.be/x",
          created_at: mins(20000), updated_at: mins(13000), heartbeat_at: null,
          twoway: { gate: "publish", step: "waiting on publishing", stage: 5, readers,
                    gate_since: mins(13000) } },
  ep58: { id: "58", ep_number: 58, format: "two-way", status: "published", title: "Part 5",
          published_url: "https://youtu.be/y", created_at: mins(20000), updated_at: mins(12000),
          twoway: { gate: "title_thumbnail", step: "waiting on the title and thumbnail",
                    stage: 5, readers, gate_since: mins(12500) } },
  // a single at the script gate (queued, words to read, gate not passed)
  ep64: { id: "64", ep_number: 64, format: "single", status: "queued", title: "Ep 64",
          hook: "A hook", byline: "A byline", script_snapshot: "words words",
          title_approved: false, script_read: false,
          created_at: mins(90), updated_at: mins(40), heartbeat_at: null },
  // a single building, render offered and not started, cover pick open, heartbeat live
  ep65: { id: "65", ep_number: 65, format: "single", status: "building", title: "Ep 65",
          hook: "h", byline: "b", title_approved: true, script_read: true,
          heygen_name: "PP-EP65 — Ep 65", render_started_at: null,
          cover_a_url: "https://x/a.png", cover_b_url: "https://x/b.png", cover_round: 1,
          created_at: mins(200), updated_at: now, heartbeat_at: now,
          build_state: { order: { render_offered_at: mins(25), covers_ready_at: mins(10) },
                         current: { step: "broll_collect", started_at: mins(5), budget_s: 3600 } } },
  // a single flagged at the listen check
  ep66: { id: "66", ep_number: 66, format: "single", status: "rendering", title: "Ep 66",
          hook: "h", byline: "b", title_approved: true, script_read: true,
          heygen_name: "PP-EP66 — Ep 66", render_started_at: mins(300), cover_choice: "A",
          needs_look: true, needs_look_message: "Listen to Gordon's downloaded render…",
          created_at: mins(400), updated_at: now, heartbeat_at: now,
          build_state: { flag_step: "listen_check", flag_since: mins(70),
                         current: { step: "listen_check", started_at: mins(70), budget_s: 900 } } },
  // a single working, waiting for ANOTHER episode's heavy turn
  ep67: { id: "67", ep_number: 67, format: "single", status: "assembling", title: "Ep 67",
          hook: "h", byline: "b", title_approved: true, script_read: true, cover_choice: "B",
          render_started_at: mins(300), created_at: mins(400), updated_at: now, heartbeat_at: now,
          build_state: { current: { step: "assemble_passA", started_at: mins(3), budget_s: 2700,
                                    waiting_on: "PP-EP65-Ep-65 card render to finish",
                                    waited_s: 120 } } },
  // a two-way genuinely waiting on her (not published)
  ep68: { id: "68", ep_number: 68, format: "two-way", status: "building", title: "Ep 68",
          created_at: mins(500), updated_at: mins(30),
          twoway: { gate: "render_listen", step: "waiting on the render listen", stage: 3,
                    readers, gate_since: mins(30) } },
};
sandbox.__R = R;

// ── 1. CONTROL + FIX: the published two-way ──────────────────────────────────────
check("CONTROL — EP57's rail row really does still carry a gate", () => {
  assert(R.ep57.twoway.gate === "publish" && R.ep57.status === "published", "fixture drifted");
});
check("🔴 EP57's card says Published and asks NOTHING of her", () => {
  const h = run("twoWayCard(__R.ep57)");
  assert(/Published/.test(h), "no Published on the card");
  assert(!/Waiting on you/.test(h), "the card still says 'Waiting on you': " + h);
  assert(!/two-way EP57/.test(h), "the card still tells her to type /two-way");
});
check("EP58 (stale title_thumbnail gate) also reads as published, no ask", () => {
  const h = run("twoWayCard(__R.ep58)");
  assert(/Published/.test(h) && !/Waiting on you/.test(h), h);
});
check("…and both sit in the Done lane", () => {
  assert(run("twoWayLane(__R.ep57)") === "Done" && run("twoWayLane(__R.ep58)") === "Done");
});
check("a two-way that is NOT published still shows its gate (the fix is not a blanket mute)", () => {
  const h = run("twoWayCard(__R.ep68)");
  assert(/Waiting on you/.test(h) && /listen to the renders/.test(h), h);
});

// ── 2. the strip ──────────────────────────────────────────────────────────────────
const items = run("waitingOnYou(Object.values(__R))");
const flat = items.map((i) => "EP" + i.ep.ep_number + ": " + i.what);
console.log("      strip: " + JSON.stringify(flat));
check("published episodes never appear in the strip", () => {
  assert(!items.some((i) => i.ep.status === "published"), JSON.stringify(flat));
});
check("the script gate is in it", () => assert(flat.includes("EP64: read and approve the script"), JSON.stringify(flat)));
check("the render start AND the cover pick are both in it (both open on EP65)", () => {
  assert(flat.includes("EP65: start Gordon's render in HeyGen"), JSON.stringify(flat));
  assert(flat.includes("EP65: pick a cover"), JSON.stringify(flat));
});
check("a flag names what she is being asked (the listen check)", () => {
  assert(flat.includes("EP66: listen to Gordon's render"), JSON.stringify(flat));
});
check("a two-way gate is in it, in the two-way's own words", () => {
  assert(flat.includes("EP68: listen to the renders"), JSON.stringify(flat));
});
check("an episode that is only waiting for the MACHINE is not her turn", () => {
  assert(!flat.some((f) => f.startsWith("EP67")), JSON.stringify(flat));
});
check("oldest first", () => {
  const ages = items.map((i) => i.since ? new Date(i.since).getTime() : Infinity);
  assert(ages.every((a, k) => k === 0 || ages[k - 1] <= a), JSON.stringify(items.map((i) => i.since)));
  assert(items[0].ep.ep_number === 66, "the 70-min listen check should lead: " + JSON.stringify(flat));
});
check("the strip HTML lists every item with its episode number and how long", () => {
  const h = run("stripHtml(waitingOnYou(Object.values(__R)))");
  for (const n of [64, 65, 66, 68]) assert(h.includes("PP-EP" + n), "missing PP-EP" + n + " in " + h);
  assert(/Waiting on you/.test(h) && /\b1 hr|70 min|1h/.test(h), h);
});
check("an empty strip says so plainly", () => {
  const h = run("stripHtml(waitingOnYou([__R.ep57, __R.ep67]))");
  assert(/Nothing is waiting on you/.test(h), h);
});

// ── 3. the card's stage line names a wait for the machine ─────────────────────────
check("a card queued behind another episode's heavy job says so, and names it", () => {
  const s = run("stageLine(__R.ep67)");
  assert(/Queued for the machine/.test(s) && /PP-EP65/.test(s), s);
});

console.log(`\n${pass} passed, ${fails.length} failed`);
process.exit(fails.length ? 1 : 0);
