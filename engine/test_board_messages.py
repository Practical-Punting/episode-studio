#!/usr/bin/env python3
"""A46: board messages that looked like trouble, checked in a real browser against a pretend database.

Paused on purpose says so; a real crash still shows as a problem; a download is called a download; and
"It's sorted" says plainly that it keeps the clip. The pause note itself (stop_engine) is checked too.

    python -X utf8 engine/test_board_messages.py [folder for pictures]
"""
import ast
import functools
import http.server
import json
import pathlib
import sys
import threading
from datetime import datetime, timedelta, timezone

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from playwright.sync_api import sync_playwright  # noqa: E402

# the pretend database has one home, the other browser test; read it from there
STUB = next(ast.literal_eval(n.value) for n in ast.parse((HERE / "test_board_auto_start_browser.py").read_text(encoding="utf-8")).body
            if isinstance(n, ast.Assign) and n.targets[0].id == "STUB")
bad = []


def ok(what, cond, got=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {what}" + ("" if cond else f"\n       got: {str(got)[:600]}"))
    if not cond:
        bad.append(what)


def ago(minutes):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()


PAUSED = "Paused for an update, nothing for you to do"
ALARMS = ("ENGINE STOPPED", "Stuck", "nobody is coming")
START = {"auto_start": {"at": ago(300)}, "heygen": {"status": "sent"}}
ROW = {"id": "ep-75", "ep_number": 75, "format": "single", "status": "building", "title": "A Test Title", "hook": "H", "byline": "B",
       "source_url": "https://practicalpunting.com.au/a-test", "script_notes": "N", "created_at": ago(400), "started_at": ago(300),
       "updated_at": ago(60), "heartbeat_at": ago(60), "render_started_at": ago(200), "heygen_video_id": "v1", "heygen_name": "PP-EP75 — A Test Title",
       "progress_pct": 40, "needs_look": False, "build_state": {}}
LONG = {"step": "assemble_passA", "started_at": ago(200), "budget_s": 2700}

srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(
    type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None}), directory=str(HERE.parent)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
pics = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None

with sync_playwright() as p:
    br = p.chromium.launch()

    def board(state, name, **row):
        pg = br.new_page(viewport={"width": 1000, "height": 900})
        pg.route("**/*", lambda r: r.continue_() if "127.0.0.1" in r.request.url else r.abort())
        pg.add_init_script(STUB.replace("ROWS", json.dumps({"episodes": [{**ROW, **row, "build_state": {**START, **state}}], "messages": []})))
        pg.goto(f"http://127.0.0.1:{srv.server_port}/index.html")
        pg.wait_for_selector("#lanes .grid", timeout=15000)
        if pics:
            pg.screenshot(path=str(pics / f"{name}.png"))
        return pg, pg.inner_text('[data-card="ep-75"]')

    print("-- paused on purpose, and a real crash --")
    _, t = board({"current": LONG}, "crash")
    ok("CONTROL: a real crash still says ENGINE STOPPED", "ENGINE STOPPED" in t and "Paused for an update" not in t, t)
    _, t = board({"current": LONG}, "stuck", heartbeat_at=ago(0))
    ok("CONTROL: a step that has hung still says it is stuck", "nobody is coming" in t, t)
    _, t = board({"current": LONG, "engine_paused": {"since": ago(59)}}, "paused")
    ok("paused on purpose says so, and says nothing is needed", PAUSED in t, t)
    ok("  and none of the alarm words are left on the card", not any(a in t for a in ALARMS) and "Needs a look" not in t, t)
    _, t = board({"current": LONG, "engine_paused": {"since": ago(120)}}, "crash-after-pause")
    ok("CONTROL: a crash AFTER an old pause note is still a crash", "ENGINE STOPPED" in t and PAUSED not in t, t)
    _, t = board({"current": {**LONG, "started_at": ago(5)}}, "working", heartbeat_at=ago(0))
    ok("an ordinary build is unchanged", PAUSED not in t and not any(a in t for a in ALARMS) and "Assembling" in t, t)
    _, t = board({"current": LONG, "engine_paused": {"since": ago(59)}}, "paused-with-question", needs_look=True, needs_look_message="Pick one.")
    ok("a question that was already waiting for her still shows during a pause", "Pick one." in t and "needs a look" in t.lower(), t)

    print("-- fetching, not making --")
    get = {"step": "heygen_download", "started_at": ago(5), "budget_s": None}
    _, t = board({"current": get}, "making", heartbeat_at=ago(0))
    ok("CONTROL: while HeyGen is working, it says HeyGen is making it", "HeyGen is making Gordon's video" in t, t)
    _, t = board({"current": {**get, "label": "Fetching Gordon's finished video"}}, "fetching", heartbeat_at=ago(0))
    ok("while it is only downloading, it says that", "Fetching Gordon's finished video" in t and "HeyGen is making" not in t, t)

    print("-- “It's sorted” keeps the clip --")
    keep = "The one thing to do: press “It’s sorted” to KEEP these clips as they are."
    pg, t = board({"flag_step": "broll_collect"}, "keep", heartbeat_at=ago(0), needs_look=True, needs_look_message=keep)
    ok("the button itself says it keeps it, and so does the line under it", "keep it as it is" in t and "Nothing is made again and nothing is spent" in t, t)
    pg.locator('[data-act="clear-look"]').click()
    pg.wait_for_timeout(500)
    w = [b for n, b in pg.evaluate("window.__writes") if n == "episodes"]
    ok("pressing it clears the flag and writes nothing else", w and w[0].get("needs_look") is False and not {"thumbnail_approved", "video_approved"} & set(w[0]), w)
    ok("and the note that pops up says it was kept", "Kept as it is" in pg.inner_text("body"))
    _, t = board({"flag_step": "audit_inputs"}, "not-keep", heartbeat_at=ago(0), needs_look=True, needs_look_message="A file is missing. Add it, then clear this flag.")
    ok("CONTROL: a flag about something else makes no such promise", "keep it as it is" not in t and "carry on" in t, t)
    br.close()
srv.shutdown()

print("-- the words in the engine --")
import card_review  # noqa: E402
import providers  # noqa: E402
import stop_engine  # noqa: E402

said, real = [], providers.RealProvider._download_exact
card_review.set_label_hook(said.append)
prov = providers.RealProvider.__new__(providers.RealProvider)
import tempfile  # noqa: E402
prov.dir = lambda ep, _d=pathlib.Path(tempfile.mkdtemp()): _d
at_download = []
providers.RealProvider._download_exact = staticmethod(lambda url, dest, attempts=3: at_download.append(list(said)))
prov.collect_master({}, "https://example.invalid/x.mp4")
providers.RealProvider._download_exact = staticmethod(real)
card_review.set_label_hook(None)
ok("the engine says it is fetching BEFORE the download starts", at_download == [["Fetching Gordon's finished video"]], at_download)

print("-- the pause note goes on unfinished episodes only, and comes off --")
import rail  # noqa: E402

asked, patched, table = [], [], [{"id": "a", "ep_number": 75, "build_state": {"done": ["x"]}}]


def fake(method, query="", body=None, write=False):
    if method == "GET":
        asked.append(query)
        return json.loads(json.dumps(table))
    patched.append((query, body))
    table[0]["build_state"] = body["build_state"]
    return [body]


keep_real, rail._request = rail._request, fake
stop_engine.tell_the_board("2026-12-29T00:00:00+00:00")
ok("it asks for named columns, and never for a finished episode", "select=*" not in asked[0] and "status=not.in.(ready,published)" in asked[0], asked)
ok("the note goes on, and the rest of build_state is untouched", table[0]["build_state"] == {"done": ["x"], "engine_paused": {"since": "2026-12-29T00:00:00+00:00"}}
   and set(patched[0][1]) == {"build_state"}, patched)
stop_engine.tell_the_board(None)
ok("and it comes off again", table[0]["build_state"] == {"done": ["x"]}, table)
n = len(patched)
stop_engine.tell_the_board(None)
ok("a row with no note is not written to", len(patched) == n)
rail._request = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no network"))
stop_engine.tell_the_board(None)
ok("CONTROL: no network does not stop the engine being paused or released", True)
rail._request = keep_real

print(f"\n{'ALL PASS' if not bad else str(len(bad)) + ' FAILED: ' + '; '.join(bad)}")
raise SystemExit(1 if bad else 0)
