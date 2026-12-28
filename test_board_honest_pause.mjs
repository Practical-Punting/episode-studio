/* "PAUSED" MEANS THE ENGINE HAS STOPPED AND NEEDS A PERSON, AND NOTHING ELSE (28 Dec 2026).
 *
 * Jodie: the board "sometimes says paused when it isn't". EP70 and EP71 both read "Paused —
 * needs a look" while the engine was making their films: the thumbnail question goes up early,
 * during the film, and the line took any question for a stop.
 *
 *   node test_board_honest_pause.mjs
 */
import { readFileSync } from "node:fs";
import vm from "node:vm";
const src = readFileSync(new URL("./app.js", import.meta.url), "utf8");
const el = new Proxy({}, {
  get: (_t, k) => (k === "classList" || k === "style" ? el : () => {}), set: () => true });
const sandbox = {
  supabase: { createClient: () => new Proxy({}, {
    get: () => new Proxy(() => undefined, {
      get: () => () => undefined, apply: () => undefined }) }) },
  document: { getElementById: () => el, querySelector: () => el,
              querySelectorAll: () => [], addEventListener: () => {}, body: el },
  window: { addEventListener: () => {}, location: { hash: "", href: "" } },
  location: { hash: "", href: "" }, navigator: {},
  fetch: async () => ({ ok: true, json: async () => ({}) }),
  setTimeout: () => 0, setInterval: () => 0, clearInterval: () => {}, console,
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(src, sandbox, { filename: "app.js" });
const line = (ep, all = []) => { sandbox.__e = ep; sandbox.__a = all;
  return vm.runInContext("EPISODES = __a; stageLine(__e)", sandbox); };
const state = (ep) => { sandbox.__e = ep;
  return vm.runInContext("(stepState(__e) || {}).state", sandbox); };
let bad = 0;
const ok = (n, c, got) => { console.log((c ? "  ok   " : "  FAIL ") + n + (c ? "" : "   [" + got + "]")); if (!c) bad++; };
const mins = (m) => new Date(Date.now() - m * 60000).toISOString();
const ep = (cur, more = {}, bs = {}) => ({ id: "x", ep_number: 70, status: "assembling",
  format: "single", heartbeat_at: mins(0), claimed_by: "w", updated_at: mins(0),
  build_state: { steps: {}, current: cur && { started_at: mins(3), budget_s: 2700, ...cur }, ...bs }, ...more });
const early = { flag_step: "thumbnail", early_ask: { thumbnail: true } };
let s;

s = line(ep({ step: "assemble_passB" }, { needs_look: true }, early));
ok("the thumbnail asked early is not a pause", !/Paused/.test(s) && /thumbnail is ready for your look/.test(s), s);
s = state(ep({ step: "assemble_passB", started_at: mins(200) }, { needs_look: true }, early));
ok("…and a step that dies behind that question still shows as stuck", s === "stuck", s);
s = line(ep({ step: "thumbnail", budget_s: 900 }, { needs_look: true }, early));
ok("once the engine reaches the thumbnail it really is paused", /^Paused/.test(s), s);
s = line(ep({ step: "assemble_passB" }, { needs_look: true }, { flag_step: "assemble_passB", early_ask: { thumbnail: true } }));
ok("a real stop during the film is a pause", /^Paused/.test(s), s);
s = line(ep({ step: "cards_render" }, { needs_look: true }, { flag_step: "cards_render" }));
ok("a card that never came right is a pause", /^Paused/.test(s), s);
s = line(ep({ step: "assemble_passA", waiting_on: "PP-EP71 assembly (pass B)", waited_s: 60 }));
ok("waiting for the machine names the episode", s === "Waiting for EP71 to finish", s);
s = line(ep({ step: "assemble_passB", waiting_on: "PP-EP71 card render", waited_s: 9 }, { needs_look: true }, early));
ok("…also with the early question up", /^Waiting for EP71 to finish — the thumbnail/.test(s), s);
for (const l of ["Checking the cards", "Fixing card 3, try 2 of 3"]) {
  s = line(ep({ step: "cards_render", label: l })); ok(l, s === l, s);
}
s = line(ep({ step: "cards_render", label: "" }));
ok("an emptied label gives the step its own name back", /cards/i.test(s), s);

const q = ep(null, { ep_number: 72, status: "queued", claimed_by: null, heartbeat_at: null,
  title_approved: true, script_read: true, script_snapshot: "words", hook: "h", byline: "b", title: "t" });
const b = (n) => ({ ...ep({ step: "assemble_passA" }), id: "e" + n, ep_number: n });
s = line(q, [q, b(70), b(71)]);
ok("an approved episode held back by two others says who", s === "Waiting for EP70 or EP71 to finish", s);
s = line(q, [q, b(70)]);
ok("with room for it, it does not", !/Waiting for/.test(s), s);
const cap = JSON.parse(readFileSync(new URL("./engine/capacity.json", import.meta.url), "utf8")).episodes_at_once;
s = vm.runInContext("EPISODES_AT_ONCE", sandbox);
ok("the board and the engine agree on how many run at once", s === cap, s + " / " + cap);

console.log(bad ? `\n${bad} FAILED` : "\nALL PASS");
process.exit(bad ? 1 : 0);
