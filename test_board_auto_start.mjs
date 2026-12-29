/* From EP72, single presenter: start, then listen (ruling A35, 28 Dec 2026).
 *
 *   node test_board_auto_start.mjs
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
  location: { hash: "", href: "" }, navigator: {}, URL,
  fetch: async () => ({ ok: true, json: async () => ({}) }),
  setTimeout: () => 0, setInterval: () => 0, clearInterval: () => {}, console,
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
vm.runInContext(src, sandbox, { filename: "app.js" });
const run = (code, ep) => { sandbox.__e = ep; return vm.runInContext(code, sandbox); };
const card = (e) => run("EPISODES = [__e]; cardFor(__e)", e);
const line = (e) => run("stageLine(__e)", e);
const asks = (e) => run("yourTurns(__e).map((t) => t.what).join('|')", e);
let bad = 0;
const ok = (n, c, got) => { console.log((c ? "  ok   " : "  FAIL ") + n + (c ? "" : "   [" + String(got).slice(0, 300) + "]")); if (!c) bad++; };
const now = new Date().toISOString();
const ep = (more = {}, bs = {}) => ({ id: "x", ep_number: 72, status: "queued", format: "single",
  title: "T", hook: "H", byline: "B", script_notes: "N", source_url: "https://practicalpunting.com.au/a",
  updated_at: now, build_state: bs, ...more });
const START = "Start: write the script and make Gordon’s video";
const go = { auto_start: { at: now } }, done = { ...go, auto_script: { at: now, checked: ["the sums"] } };
const text = { script_snapshot: "One.\n\nTwo." };
let c, e;

c = card(ep());
ok("the start button says what it does", c.includes(START), c);
ok("…and that it makes one video and uses credits", /<b>once<\/b>/.test(c) && /credits/.test(c));
ok("all five boxes are on it", ["source_url", "title", "hook", "byline", "script_notes"].every((f) => c.includes('id="st-' + f + '-x"')));
ok("it is in Your turn, and says so", asks(ep()) === "press start when you're ready", asks(ep()));
ok("with a box empty it says that first", /fill in the boxes/.test(asks(ep({ hook: null }))));
for (const f of ["source_url", "title", "hook", "byline", "script_notes"])
  ok("missing " + f + " is missing, blank or not", run("autoMissing(__e).length", ep({ [f]: "" })) === 1 && run("autoMissing(__e).length", ep({ [f]: null })) === 1);

e = ep({ progress_step: "Checking the script", ...text }, go);
c = card(e);
ok("once started there is no start button and no approval to give", !c.includes(START) && !/approve-words|script-read/.test(c) && asks(e) === "", c);
ok("the card says what is happening", line(e) === "Checking the script", line(e));
ok("the script can be read, and is not called checked yet", /Read the script \(not checked yet\)/.test(c) && c.includes("One."));
c = card(ep(text, done));
ok("a checked script says “checked automatically”, never approved", /checked automatically/.test(c) && !/approved by/i.test(c));

const b = (step, hs, more = {}) => ep({ status: "building", claimed_by: "w", heartbeat_at: now, heygen_name: "PP-EP72 — T", ...text, ...more },
  { ...done, heygen: hs, current: { step, started_at: now, budget_s: null } });
const SENDING = "Sending to HeyGen, nothing for you to do";
ok(SENDING, line(b("render_gate", {})) === SENDING, line(b("render_gate", {})));
e = b("render_gate", { status: "sending" }, { needs_look: true, needs_look_message: "HeyGen did not answer." });
ok("a stop at that step doesn't tell her to start it either", /Sending to HeyGen/.test(line(e)) && !/start it in HeyGen/.test(card(e) + line(e)), line(e));
// EP72: for about a minute the card asked her to start a render the engine was already sending (A39).
for (const hs of [{}, { status: "sending" }]) for (const n of [null, "PP-EP73 — T"]) {
  const x = b("render_gate", hs, { ep_number: 73, heygen_name: n, progress_step: "Opening the render gate — Gordon can start now — 2 of 10" });
  const t = card(x) + line(x) + asks(x);
  ok("never asks her to start it (" + (hs.status || "not sent yet") + ", name " + (n ? "on" : "off") + ")",
     t.includes(SENDING) && !/start the render|start Gordon|Gordon can start|Render ready|render-started/i.test(t), t);
}
ok("no copy and paste steps while it is sending", !/render-started/.test(card(b("render_gate", { status: "sending" }))) && asks(b("render_gate", {})) === "");
e = b("heygen_download", { status: "sent" }, { status: "rendering", render_started_at: now, heygen_video_id: "v1" });
ok("HeyGen is making Gordon's video", line(e) === "HeyGen is making Gordon's video", line(e));
e = b("render_gate", { status: "manual", why: "this video needs about 120 HeyGen credits and there are 40" });
c = card(e);
ok("when it can't be sent, the old steps come up with the reason", /render-started/.test(c) && c.includes("there are 40") && /start Gordon's render/.test(asks(e)), c);

e = b("listen_check", { status: "sent" }, { status: "rendering", render_started_at: now, heygen_video_id: "v1", needs_look: true, needs_look_message: "Gordon's video is ready." });
e.build_state.flag_step = "listen_check";
c = card(e);
ok("the listen gives the video, the script and two choices", c.includes("app.heygen.com/videos/v1") && c.includes("One.") && /It sounds right/.test(c) && /data-act="listen-wrong"/.test(c) && !/It’s sorted/.test(c), c);
ok("it is called a listen, not a fault", /Your turn — listen/.test(c) && asks(e) === "listen to Gordon's video" && !/Paused/.test(line(e)), line(e));

e = ep({ ep_number: 71, ...text });
c = card(e);
ok("EP71 is just as it was", /approve-words/.test(c) && !c.includes(START) && asks(e) === "read and approve the script", asks(e));
e = b("render_gate", {}); e.ep_number = 71;
ok("…at the HeyGen step too", /render-started/.test(card(e)));
c = card(ep({ format: "two-way", twoway: { stage: 1, step: "pasted" } }));
ok("a two-person episode has no start button", !c.includes(START));
ok("the words can't be changed once the engine has them", run("scLocked(__e)", b("render_gate", {})) === true && run("scLocked(__e)", ep(text, done)) === false);

console.log(bad ? "\n" + bad + " FAILED" : "\nALL PASS");
process.exit(bad ? 1 : 0);
