#!/usr/bin/env python3
"""test_board_twoway_words.py — a two-way's script, read and approved ON THE BOARD (23 Dec 2026).

    python engine/test_board_twoway_words.py                       # local files
    BOARD_URL=https://…/episode-studio python engine/test_board_twoway_words.py
    OLD_BOARD_DIR=<a checkout of the previous board> python engine/test_board_twoway_words.py

Supabase is stubbed — rows invented here, no rail touched — and the stub APPLIES each write's
filters, so a conditional write that should land on nothing does land on nothing. Proves:
  · the card shows the posted script whole, its text exactly the posted text (the sha matches);
  · approve is off until the tick, and the tick is the same handler and column as a single's;
  · approve writes title / title_approved / words_approved_at, CONDITIONAL on the posted sha
    and the saved tick; a text changed under her lands nothing and says so; a screen whose
    text is not the posted text writes nothing;
  · asking for a change writes script_notes and withdraws any approval;
  · a two-way with no posted script, or at another gate, shows what it always showed;
  · with OLD_BOARD_DIR: every OTHER card — single episodes and older two-ways — renders
    byte-identical HTML under the old board and the new.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:                                                  # noqa: BLE001
        pass
LIVE = os.environ.get("BOARD_URL", "").rstrip("/")
OLD = os.environ.get("OLD_BOARD_DIR", "")
PASS, FAIL = [], []


def serve(root: Path):
    import functools
    import http.server
    import socketserver
    import threading
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), h)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{httpd.server_address[1]}"


def case(name, ok, why=""):
    (PASS if ok else FAIL).append((name, why))
    print(("  ok  " if ok else "  !!  ") + name + (f"\n      {why}" if not ok else ""))


SCRIPT = ("THE SCRIPT, IN FILM ORDER — 3 pieces. Each piece is exactly what that reader says.\n\n"
          "GORDON — the open, as himself\nHello & welcome — it's <not> a tag.\n\n"
          "STEVE — reading The Optimist (opens with his handover)\nThanks, Gordon. “Quoted.”\n\n"
          "First para.\n\nSecond para.\n\n"
          "GORDON — reading Denton Jardine\nThe end.\n\n" + "─" * 60 + "\n\n"
          "THE NAME CHIPS — the line under each name\n\nGordon, reading Denton Jardine: writer\n")
SHA = hashlib.sha256(SCRIPT.encode("utf-8")).hexdigest()
SINCE = "2026-12-23T09:00:00+00:00"


def row(n, **kw):
    r = {"id": f"id{n}", "ep_number": n, "status": "queued", "title": f"Episode {n}",
         "hook": "A hook", "byline": "A byline", "needs_look": False, "format": "single",
         "title_approved": False, "script_read": False, "script_snapshot": None,
         "script_sha256": None, "script_notes": None, "words_approved_at": None,
         "script_doc_url": None, "progress_pct": 0, "heartbeat_at": None, "claimed_by": None}
    r.update(kw)
    return r


def tw(stage, step, gate):
    return {"stage": stage, "step": step, "gate": gate, "gate_since": SINCE,
            "readers": {"DJ": "Gordon", "TO": "Steve"}}


ROWS = [
    row(21, script_snapshot="Gordon says something."),               # a single at its words
    row(64, status="awaiting_approval"),                                # singles elsewhere
    row(65, status="building", progress_pct=40),
    row(59, format="two-way", status="published", twoway=tw(5, "published", None)),
    row(66, format="two-way", status="building", title="Go For Those Magic Multiples Part 2",
        twoway=tw(1, "words", "words"), script_snapshot=SCRIPT, script_sha256=SHA),
    row(67, format="two-way", status="building", twoway=tw(3, "render_paste", "render_paste")),
    row(68, format="two-way", status="building", twoway=tw(1, "words", "words")),   # no script
]

STUB = """
window.__rows = { episodes: window.__ROWS__, messages: [] };
window.__writes = [];
window.__realtime = [];
function qb(table) {
  let patch = null, filters = [], one = false;
  const t = {
    select(){ return t; }, order(){ return t; }, in(){ return t; }, limit(){ return t; },
    eq(k, v){ filters.push([k, v]); return t; },
    single(){ one = true; return t; },
    update(p){ patch = p; return t; }, insert(){ return t; }, upsert(){ return t; },
    then(res){
      const rows = window.__rows[table] || [];
      const hit = rows.filter(r => filters.every(([k, v]) => r[k] === v));
      if (patch) {
        window.__writes.push({ table, patch, filters, matched: hit.length });
        hit.forEach(r => Object.assign(r, patch));
      }
      const data = one ? (hit[0] || null) : (filters.length || patch ? hit : rows);
      return Promise.resolve({ data, error: null }).then(res);
    },
  };
  return t;
}
window.supabase = { createClient: () => ({
  auth: {
    getSession: async () => ({ data: { session: { user: { email: "jlralph@gmail.com" } } } }),
    onAuthStateChange: () => ({ data: { subscription: { unsubscribe(){} } } }),
    signInWithOtp: async () => ({ error: null }), signOut: async () => ({ error: null }),
  },
  from: qb,
  channel: () => { const c = { on(){ return c; }, subscribe(cb){ if (cb) cb("SUBSCRIBED");
                   window.__realtime.push(c); return c; }, unsubscribe(){} }; return c; },
  removeChannel: () => {},
})};
"""

CARDS_JS = """() => Object.fromEntries([...document.querySelectorAll('article[data-card]')]
  .map(a => [a.getAttribute('data-card'), a.outerHTML]))"""


def page(pw, base, rows):
    b = pw.chromium.launch(headless=True)
    pg = b.new_page(viewport={"width": 1400, "height": 1000})
    pg.add_init_script(f"window.__ROWS__ = {json.dumps(rows)};")
    pg.route("**/supabase-js*", lambda r: r.fulfill(status=200, content_type="application/javascript",
                                                    body=STUB))
    pg.goto(base + "/index.html", wait_until="load")
    pg.wait_for_timeout(2000)
    return b, pg


def main():
    from playwright.sync_api import sync_playwright
    base = LIVE or serve(REPO)
    with sync_playwright() as pw:
        b, pg = page(pw, base, ROWS)
        try:
            c66 = "article[data-card='id66']"
            shown = pg.evaluate(f"() => document.querySelector(\"{c66} .scriptbox pre\")?.textContent")
            case("EP66's card shows the posted script", shown is not None, "no script box")
            case("  the text on screen IS the posted text, byte for byte (bolding is display only)",
                 shown == SCRIPT, repr((shown or "")[:120]))
            case("  the labels are bold", pg.locator(f"{c66} .scriptbox pre b").count() >= 4)
            case("  the title box holds the rail title",
                 pg.input_value(f"#tw-title-id66") == "Go For Those Magic Multiples Part 2")
            ap = pg.locator(f"{c66} [data-act='approve-twoway-words']")
            case("  approve is OFF until the tick", ap.count() == 1 and ap.is_disabled())
            case("  there is a way to ask for a change",
                 pg.locator(f"{c66} [data-act='twoway-ask-change']").count() == 1
                 and pg.locator("#tw-change-id66").count() == 1)
            case("  the card is wide, like a single's script gate",
                 "wide" in (pg.get_attribute(c66, "class") or ""))

            # ── her change request ──
            pg.fill("#tw-change-id66", "Make the sign-off warmer.")
            pg.click(f"{c66} [data-act='twoway-ask-change']")
            pg.wait_for_timeout(600)
            w = pg.evaluate("window.__writes.slice(-1)[0]")
            case("asking for a change writes her words and withdraws any approval",
                 w and w["patch"] == {"script_notes": "Make the sign-off warmer.", "script_read": False,
                                      "title_approved": False, "words_approved_at": None}
                 and w["matched"] == 1, w)

            # ── a screen whose text is not the posted text writes nothing ──
            pg.click(f"{c66} [data-act='script-read']")
            pg.wait_for_timeout(600)
            w = pg.evaluate("window.__writes.slice(-1)[0]")
            case("the tick: the same column as a single episode's (script_read)",
                 w and w["patch"] == {"script_read": True}, w)
            case("  and switches approve on", not pg.locator(f"{c66} [data-act='approve-twoway-words']").is_disabled())
            n0 = pg.evaluate("window.__writes.length")
            pg.evaluate(f"() => {{ const p = document.querySelector(\"{c66} .scriptbox pre\");"
                        " p.appendChild(document.createTextNode(' extra')); }")
            pg.click(f"{c66} [data-act='approve-twoway-words']")
            pg.wait_for_timeout(600)
            case("text on screen not the posted text: NOTHING written",
                 pg.evaluate("window.__writes.length") == n0)
            pg.evaluate(f"() => {{ const p = document.querySelector(\"{c66} .scriptbox pre\");"
                        " p.lastChild.remove(); }")

            # ── the text changed under her: lands on nothing, and she is told ──
            pg.evaluate("() => { window.__rows.episodes.find(r => r.id === 'id66').script_sha256 = 'f'.repeat(64); }")
            pg.click(f"{c66} [data-act='approve-twoway-words']")
            pg.wait_for_timeout(800)
            w = pg.evaluate("window.__writes.slice(-1)[0]")
            r66 = pg.evaluate("window.__rows.episodes.find(r => r.id === 'id66')")
            toast = pg.evaluate("document.getElementById('toast')?.textContent || ''")
            case("the rail holds a NEWER text: the conditional write lands on nothing",
                 w and w["matched"] == 0 and ["script_sha256", SHA] in w["filters"]
                 and not r66["words_approved_at"], w)
            case("  and she is told to read the new version", "changed while you were reading" in toast, toast)

            # ── the real thing ──
            b.close()
            b, pg = page(pw, base, ROWS)
            pg.click(f"{c66} [data-act='script-read']")
            pg.wait_for_timeout(500)
            pg.fill("#tw-title-id66", "Standout Trifecta Bets: The AB/Field Method")
            pg.click(f"{c66} [data-act='approve-twoway-words']")
            pg.wait_for_timeout(900)
            w = pg.evaluate("window.__writes.slice(-1)[0]")
            r66 = pg.evaluate("window.__rows.episodes.find(r => r.id === 'id66')")
            case("approve: title, title_approved and words_approved_at, in one write",
                 w and set(w["patch"]) == {"title", "title_approved", "words_approved_at"}
                 and w["patch"]["title"] == "Standout Trifecta Bets: The AB/Field Method"
                 and w["patch"]["title_approved"] is True and w["matched"] == 1, w)
            case("  conditional on the posted sha AND her saved tick",
                 w and ["script_sha256", SHA] in w["filters"] and ["script_read", True] in w["filters"], w)
            case("  the row now reads approved (what the runner checks)",
                 r66["script_read"] and r66["title_approved"] and r66["words_approved_at"]
                 and r66["script_snapshot"] == SCRIPT and r66["script_sha256"] == SHA)


            # ── answered: the card stops asking (24 Dec 2026) — and starts again on a new text ──
            t66 = lambda: pg.evaluate(f"() => document.querySelector(\"{c66}\").textContent")   # noqa: E731
            btn = pg.locator(f"{c66} [data-act='approve-twoway-words']")
            case("approved: the card says it is waiting for Claude Code, and the button is gone",
                 "Approved — waiting for Claude Code to pick it up" in t66()
                 and "Your turn" not in t66() and "Waiting on you" not in t66() and btn.count() == 0,
                 t66()[:300])
            case("  and it has left her queue", not pg.evaluate(
                "() => yourTurns(window.__rows.episodes.find(r => r.id === 'id66')).length"))
            for missing in ("script_read", "title_approved", "words_approved_at"):
                case(f"  CONTROL: without {missing} it is still her turn", pg.evaluate(
                    "(k) => yourTurns({...window.__rows.episodes.find(r => r.id === 'id66'),"
                    " [k]: null}).length", missing) == 1)
            rows3 = json.loads(json.dumps(ROWS))
            new = SCRIPT + "One more line.\n"
            next(r for r in rows3 if r["id"] == "id66").update(      # what twoway_run.do_words posts
                script_snapshot=new, script_sha256=hashlib.sha256(new.encode("utf-8")).hexdigest(),
                script_read=False, title_approved=False, words_approved_at=None, script_notes=None)
            b.close()
            b, pg = page(pw, base, rows3)
            case("a CHANGED script brings the button back",
                 pg.locator(f"{c66} [data-act='approve-twoway-words']").count() == 1
                 and "Your turn" in t66() and "Approved — waiting" not in t66())

            # ── approve with the tick NOT saved on the rail ──
            b.close()
            rows2 = json.loads(json.dumps(ROWS))
            b, pg = page(pw, base, rows2)
            pg.evaluate(f"() => document.querySelector(\"{c66} [data-act='approve-twoway-words']\").disabled = false")
            pg.click(f"{c66} [data-act='approve-twoway-words']")
            pg.wait_for_timeout(800)
            w = pg.evaluate("window.__writes.slice(-1)[0]")
            toast = pg.evaluate("document.getElementById('toast')?.textContent || ''")
            case("a forced-on button with no saved tick lands on nothing",
                 w and w["matched"] == 0, w)
            case("  and says the tick has not saved", "tick hasn" in toast, toast)

            # ── the other two-ways ──
            txt = lambda n: pg.evaluate(f"() => document.querySelector(\"article[data-card='id{n}']\")?.textContent || ''")  # noqa: E731
            case("EP68 at its words gate with NO script posted: the old wording, nothing to click",
                 "Answer in Claude Code" in txt(68)
                 and pg.locator("article[data-card='id68'] button, article[data-card='id68'] input").count() == 0)
            case("EP67 at another gate: the old wording", "Answer in Claude Code" in txt(67))
            new_cards = pg.evaluate(CARDS_JS)
        finally:
            b.close()

        if OLD:
            b, pg = page(pw, serve(Path(OLD)), json.loads(json.dumps(ROWS)))
            try:
                old_cards = pg.evaluate(CARDS_JS)
            finally:
                b.close()
            others = sorted(k for k in old_cards if k != "id66")
            same = [k for k in others if old_cards[k] == new_cards.get(k)]
            case(f"every other card renders byte-identical HTML under the old board ({len(others)} cards)",
                 same == others and len(others) == 6,
                 f"different: {[k for k in others if k not in same]}")
        else:
            print("  (OLD_BOARD_DIR not set — old-vs-new card comparison SKIPPED, not passed)")

    print(f"\n{len(PASS)} ok, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
