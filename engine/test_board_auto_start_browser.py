#!/usr/bin/env python3
"""The start card and the listen card, pressed in a real browser against a pretend database (A35).

    python -X utf8 engine/test_board_auto_start_browser.py [folder for pictures]
"""
import functools
import http.server
import json
import pathlib
import sys
import threading

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
REPO = pathlib.Path(__file__).resolve().parent.parent
from playwright.sync_api import sync_playwright  # noqa: E402

bad = []


def ok(what, cond, got=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {what}" + ("" if cond else f"\n       got: {str(got)[:400]}"))
    if not cond:
        bad.append(what)


STUB = """
window.__rows = ROWS; window.__writes = [];
function qb(table) {
  let eqs = [], op = null, body = null;
  const t = {
    select(){ return t; }, order(){ return t; }, in(){ return t; }, limit(){ return t; }, single(){ return t; },
    neq(){ return t; }, not(){ return t; }, gte(){ return t; },
    eq(k, v){ eqs.push([k, v]); return t; }, is(k, v){ eqs.push([k, v]); return t; },
    update(b){ op = "update"; body = b; return t; }, insert(b){ op = "insert"; body = b; return t; },
    upsert(b){ op = "insert"; body = b; return t; },
    then(res, rej){
      const rows = window.__rows[table] || [];
      if (op === "insert") { window.__writes.push([table, body]); return Promise.resolve({ data: [body], error: null }).then(res, rej); }
      const hit = rows.filter((r) => eqs.every(([k, v]) => (r[k] ?? null) === v));
      if (op === "update") { if (hit.length) window.__writes.push([table, body]); hit.forEach((r) => Object.assign(r, body)); }
      return new Promise((r) => setTimeout(r, op ? 60 : 0)).then(() => ({ data: JSON.parse(JSON.stringify(op ? hit : rows)), error: null })).then(res, rej);
    },
  };
  return t;
}
window.supabase = { createClient: () => ({
  auth: { getSession: async () => ({ data: { session: { user: { email: "jodie@example.com" } } } }),
    onAuthStateChange: () => ({ data: { subscription: { unsubscribe(){} } } }),
    signInWithOtp: async () => ({ error: null }), signOut: async () => ({ error: null }) },
  from: qb,
  channel: () => { const c = { on(){ return c; }, subscribe(cb){ if (cb) cb("SUBSCRIBED"); return c; }, unsubscribe(){} }; return c; },
  removeChannel: () => {},
}) };
"""
NOW = "2026-12-28T01:00:00+00:00"
SCRIPT = "\n\n".join(f"This is paragraph {n} of the script, and it is what Gordon says." for n in
                     "one two three four five six seven eight nine ten eleven twelve thirteen".split())
BASE = {"id": "ep-72", "ep_number": 72, "format": "single", "status": "queued", "title": "A Test Title",
        "source_url": "https://practicalpunting.com.au/a-test", "hook": None, "byline": "The one-line promise",
        "script_notes": None, "created_at": NOW, "updated_at": NOW, "build_state": {}, "progress_pct": 0}
DONE = {"auto_start": {"at": NOW}, "auto_script": {"at": NOW, "checked": ["every number", "every sum"]}}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(REPO)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
pics = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None

with sync_playwright() as p:
    br = p.chromium.launch()

    def board(row, width=1000):
        pg = br.new_page(viewport={"width": width, "height": 1100})
        pg.route("**/*", lambda r: r.continue_() if "127.0.0.1" in r.request.url else r.abort())
        pg.add_init_script(STUB.replace("ROWS", json.dumps({"episodes": [row], "messages": []})))
        pg.goto(f"http://127.0.0.1:{srv.server_port}/index.html")
        pg.wait_for_selector("#lanes .grid", timeout=15000)
        return pg

    def snap(pg, name):
        if pics:
            pg.screenshot(path=str(pics / f"{name}.png"), full_page=True)

    def writes(pg, table="episodes"):
        return [b for t, b in pg.evaluate("window.__writes") if t == table]

    pg = board(dict(BASE))
    snap(pg, "start")
    go = pg.locator('[data-act="auto-start"]')
    go.click()
    pg.wait_for_timeout(200)
    ok("start with boxes empty saves nothing", writes(pg) == [], writes(pg))
    pg.fill("#st-hook-ep-72", "The hook.")
    pg.fill("#st-script_notes-ep-72", "No added lines.")
    pg.evaluate("""() => { const b = document.querySelector('[data-act="auto-start"]'); b.click(); b.click(); }""")
    pg.wait_for_timeout(500)
    w = writes(pg)
    ok("a double click is one start", len(w) == 1, w)
    ok("the boxes and the start are saved together", w and w[0]["hook"] == "The hook."
       and w[0]["script_notes"] == "No added lines." and w[0]["build_state"]["auto_start"], w)
    ok("nothing of hers is ticked", w and not {"title_approved", "script_read", "words_approved_at"} & set(w[0]), w)
    ok("the start button has gone", go.count() == 0)
    snap(pg, "started")

    pg = board({**BASE, "hook": "H", "script_notes": "N"})
    pg.evaluate("() => { window.__rows.episodes[0].updated_at = 'later'; }")
    pg.locator('[data-act="auto-start"]').click()
    pg.wait_for_timeout(400)
    ok("a card that has changed underneath her starts nothing", writes(pg) == [], writes(pg))

    row = {**BASE, "hook": "H", "script_notes": "N", "status": "rendering", "script_snapshot": SCRIPT,
           "heygen_name": "PP-EP72 — A Test Title", "render_started_at": NOW, "heygen_video_id": "v1",
           "needs_look": True, "needs_look_message": "Gordon's video is ready. Please listen to it before anything is put together.",
           "build_state": {**DONE, "heygen": {"status": "sent"}, "flag_step": "listen_check", "current": {"step": "listen_check"}}}
    for w_ in (1000, 390):
        pg = board(row, w_)
        ok(f"nothing runs off the side at {w_} wide", pg.evaluate(
            "Math.max(...[...document.querySelectorAll('#lanes *')].map((e) => "
            "e.getBoundingClientRect().right)) - innerWidth") <= 0)
        snap(pg, f"listen-{w_}")
    pg.locator('[data-act="listen-wrong"]').click()
    pg.wait_for_timeout(200)
    ok("“something is wrong” asks what first", writes(pg) == [])
    pg.fill("#lw-ep-72", "He says forty twice.")
    pg.locator('[data-act="listen-wrong"]').click()
    pg.wait_for_timeout(600)
    w = writes(pg)
    ok("what she heard is kept and the build stays stopped", len(w) == 1 and w[0]["needs_look"] is True
       and "He says forty twice." in w[0]["needs_look_message"] and len(writes(pg, "messages")) == 1, w)
    pg = board(row)
    pg.locator('[data-act="clear-look"]').click()
    pg.wait_for_timeout(500)
    w = writes(pg)
    ok("“it sounds right” lets it carry on", len(w) == 1 and w[0].get("needs_look") is False, w)

    pg = board({**row, "needs_look": False, "status": "building", "render_started_at": None, "heygen_video_id": None,
                "build_state": {**DONE, "current": {"step": "render_gate"},
                                "heygen": {"status": "manual", "why": "this video needs about 120 HeyGen credits and there are 40"}}})
    ok("the copy and paste steps give the reason", "there are 40" in pg.inner_text("#lanes"))
    snap(pg, "manual")
    br.close()
srv.shutdown()
print(f"\n{'ALL PASS' if not bad else str(len(bad)) + ' FAILED: ' + '; '.join(bad)}")
raise SystemExit(1 if bad else 0)
