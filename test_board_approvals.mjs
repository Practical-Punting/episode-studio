/* FOUR TICKS MOVE THE EPISODE TO READY, HOWEVER SLOW THE BOARD'S REFRESH IS (EP75, 29 Dec 2026).
 *
 * EP75's third and fourth ticks were seven seconds apart. The refresh after the third had not come
 * back, so the fourth click still saw the third one missing and never asked for `ready`. All four
 * ticks were saved, and the card sat on "All four approved — moving to publish" for good.
 *
 * Drives the REAL listeners and loadAll() against a stand-in database that keeps real rows and
 * honours every filter on a write. No network, no live row.
 *   node test_board_approvals.mjs
 *   APP_JS=old.js node test_board_approvals.mjs     (the control: the app as it was must fail)
 */
import { readFileSync } from "node:fs";
import vm from "node:vm";

const src = readFileSync(process.env.APP_JS || new URL("./app.js", import.meta.url), "utf8");
const FIELDS = ["video_approved", "ebook_approved", "thumbnail_approved", "title_approved"];

function world(row, { holdReads = false } = {}) {
  const server = { rows: [row], writes: [], hold: holdReads, waiting: [], refuse: false };
  const stub = new Proxy({}, { get: (_t, k) => (k === "classList" || k === "style" ? stub : () => {}), set: () => true });
  const lanes = { listeners: {}, innerHTML: "", parentNode: { insertBefore() {} }, contains: () => true,
    querySelectorAll: () => [], addEventListener(k, fn) { (this.listeners[k] ||= []).push(fn); } };
  const from = (table) => {
    let patch = null, back = false; const where = [];
    const run = () => {
      if (table !== "episodes") return { data: [], error: null };
      if (!patch) return { data: server.rows.map((r) => ({ ...r })), error: null };
      if (server.refuse) return { data: null, error: { message: "refused" } };
      const hit = server.rows.filter((r) => where.every(([k, v]) => r[k] === v));
      hit.forEach((r) => Object.assign(r, patch));
      server.writes.push({ patch, where, hit: hit.length });
      return { data: back ? hit.map((r) => ({ id: r.id })) : null, error: null };
    };
    const q = {
      update(p) { patch = p; return q; }, insert() { return q; },
      eq(k, v) { where.push([k, v]); return q; },
      select() { if (patch) back = true; return q; }, order() { return q; }, in() { return q; }, single() { return q; },
      then(ok, no) {
        const slow = table === "episodes" && !patch && server.hold;
        const p = slow ? new Promise((go) => server.waiting.push(go)).then(run) : Promise.resolve().then(run);
        return p.then(ok, no);
      },
    };
    return q;
  };
  const box = {
    supabase: { createClient: () => ({ from, auth: { getSession: async () => ({ data: { session: null } }),
      onAuthStateChange: () => ({ data: null }), signOut: async () => ({}) } }) },
    document: { getElementById: (id) => (id === "lanes" ? lanes : stub), querySelector: () => stub,
      querySelectorAll: () => [], createElement: () => stub, addEventListener: () => {}, body: stub },
    window: { addEventListener: () => {}, location: { hash: "", href: "" } }, location: { hash: "", href: "" },
    setTimeout: () => 0, clearTimeout: () => {}, setInterval: () => 0, clearInterval: () => {}, console,
  };
  box.globalThis = box;
  vm.createContext(box);
  vm.runInContext(src, box, { filename: "app.js" });
  const click = (act, field) => {
    const btn = { disabled: false, closest: () => null,
      getAttribute: (k) => ({ "data-act": act, "data-ep": row.id, "data-field": field })[k] ?? null };
    return Promise.all((lanes.listeners.click || []).map((fn) =>
      fn({ target: { closest: (s) => (s === "[data-act]" ? btn : null) } })));
  };
  return { box, server, click, release() { server.hold = false; server.waiting.splice(0).forEach((go) => go()); } };
}
const settle = () => new Promise((r) => setTimeout(r, 20));
const row = (ticks, more = {}) => ({ id: "ep-75", ep_number: 75, title: "Distance (Part 2)", status: "awaiting_approval",
  progress_step: "Waiting on you — four approvals", build_state: {}, needs_look: false,
  ...Object.fromEntries(FIELDS.map((f, i) => [f, i < ticks])), ...more });

let pass = 0; const fails = [];
async function check(name, fn) {
  try { await fn(); pass++; console.log("  ok  " + name); }
  catch (e) { fails.push(name); console.log("  !!  " + name + "\n      " + e.message); }
}
const assert = (c, m) => { if (!c) throw new Error(m); };

await check("🔴 EP75: the fourth tick lands before the refresh from the third has come back", async () => {
  const w = world(row(2));
  await w.box.loadAll();
  w.server.hold = true;                            // the slow connection
  const third = w.click("approve", FIELDS[2]);
  await settle();
  const fourth = w.click("approve", FIELDS[3]);
  await settle();
  w.release();
  await Promise.all([third, fourth]);
  const r = w.server.rows[0];
  assert(FIELDS.every((f) => r[f] === true), "a tick was lost");
  assert(r.status === "ready", "all four are ticked and the episode is still " + r.status);
  assert(r.progress_step === null, "the old sentence was left behind");
});
await check("🔴 an episode already stuck that way is moved on by the next refresh", async () => {
  const w = world(row(4));
  await w.box.loadAll();
  assert(w.server.rows[0].status === "ready", "still " + w.server.rows[0].status);
});
await check("EP76: ticked one at a time, the fourth tick moves it", async () => {
  const w = world(row(3));
  await w.box.loadAll();
  await w.click("approve", FIELDS[3]);
  assert(w.server.rows[0].status === "ready", w.server.rows[0].status);
});
await check("CONTROL: three ticks never move it", async () => {
  const w = world(row(3));
  await w.box.loadAll();
  assert(w.server.rows[0].status === "awaiting_approval" && !w.server.writes.length, JSON.stringify(w.server.writes));
});
for (const status of ["assembling", "revising", "published", "ready"])
  await check("CONTROL: four ticks on an episode that is " + status + " change nothing", async () => {
    const w = world(row(4, { status }));
    await w.box.loadAll();
    assert(w.server.rows[0].status === status && !w.server.writes.length, JSON.stringify(w.server.writes));
  });
await check("the board never writes a tick by itself", async () => {
  const w = world(row(4));
  await w.box.loadAll();
  assert(w.server.writes.every((x) => !FIELDS.some((f) => f in x.patch)), JSON.stringify(w.server.writes));
});
await check("an Undo made elsewhere in the meantime wins: the write checks the saved ticks", async () => {
  const w = world(row(4));
  w.server.hold = true;
  const load = w.box.loadAll();
  await settle();
  // the page's copy says four; the saved row loses one before the page's own write arrives
  const real = w.server.rows[0], copy = { ...real };
  w.server.rows = [copy];
  w.release();
  await Promise.resolve();
  real.title_approved = false;
  w.server.rows = [real];
  await load;
  assert(real.status === "awaiting_approval", "it went to ready with an approval missing");
});
await check("Undo on a page that has not caught up still pulls the episode back", async () => {
  const w = world(row(4));
  w.server.refuse = true;                          // so this page goes on believing awaiting_approval
  await w.box.loadAll();
  w.server.refuse = false;
  w.server.rows[0].status = "ready";               // moved on somewhere else
  await w.click("unapprove", "title_approved");
  const r = w.server.rows[0];
  assert(r.title_approved === false && r.status === "awaiting_approval", JSON.stringify([r.title_approved, r.status]));
});

console.log("\napprovals: " + pass + " passed, " + fails.length + " failed");
process.exit(fails.length ? 1 : 0);
