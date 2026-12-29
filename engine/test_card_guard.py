"""THE CAPTURE CHECK (card_guard.py) — fails a card whose brand fonts were not drawn, or whose
words spill out of its panel; the renderer re-makes it ONCE, then stops and names it.
(Jodie, 23 Dec 2026, after EP64 shipped four clips in an Arial-style fallback past QC.)

    python engine/test_card_guard.py

REAL CARD: a COPY of EP64's card 1 (the card that ran off its panel), in a temp folder.
CONTROLS FIRST (CLAUDE.md 4b/4c) — every one of these must go RED:
  · the Google Fonts blocked                     (EP64's fault: status still says "loaded")
  · Anton arrives but Barlow does not            (the attack a face COUNT would pass)
  · the answer line far too long, fonts fine      (spill only, no font complaint)
  · END TO END: a copy whose font link is dead, through render_cards_batch.py itself —
    re-made exactly once, then stopped, named in plain words, and NO clip left behind.
and the same page, fonts normal, GREEN — through the batch too, its clip kept.
Needs the internet for the GREEN cases (that is the point of the fonts-on-the-laptop question).
"""
import functools
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / ".claude/skills/pp-episode-production/scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(HERE))
PP = Path(os.environ.get("PP_VIDEOS_DIR", r"G:\My Drive\PP Videos"))
fails = []


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if detail else ""))
    if not ok:
        fails.append(label)


# ── the pure parts ─────────────────────────────────────────────────────────────
import card_guard  # noqa: E402
import ep_paths  # noqa: E402

check("'Barlow ExtraBold' is a face of Barlow", card_guard.is_family("Barlow ExtraBold", "Barlow"))
check("'Anton' is Anton", card_guard.is_family("Anton", "Anton"))
check("'Arial' is NOT Barlow", not card_guard.is_family("Arial", "Barlow"))
check("'Arial Black' is NOT Barlow", not card_guard.is_family("Arial Black", "Barlow"))
check("'Barlow Condensed' is NOT plain Barlow", not card_guard.is_family("Barlow Condensed", "Barlow"))
check("the first family is read from the style", card_guard.first_family("'Anton', 'Barlow', sans-serif") == "Anton")

import providers  # noqa: E402

msg = ("noise\nCAPTURE CHECK FAILED: ep64-c01-a-certain-limit came out wrong twice, so it was not kept.\n"
       '  - FONT: the words "A CertainLimit" were drawn in Arial, not Anton\n'
       '127.0.0.1 - - [23/Dec/2026 20:01:08] "GET /ep64-c02-this-ability.html?paused=1 HTTP/1.1" 200 -\n'
       "  The brand fonts were not used.\n"
       "the capture check stopped the card render (see above)")
f = providers.capture_check_flag(RuntimeError(msg), {"ep64-c01-a-certain-limit": "card 1"})
check("the engine turns it into a STOP (EngineFlag), not a retry", isinstance(f, providers.EngineFlag))
check("…and names the card in plain words, not its file name",
      f is not None and str(f).startswith("Card 1 came out wrong twice") and "ep64-c01" not in str(f), str(f)[:60])
check("…and another shard's web-server line never gets into her box",
      f is not None and "GET /" not in str(f) and "ep64-c02" not in str(f)
      and "The brand fonts were not used." in str(f), str(f).replace("\n", " | ")[:120])
check("any other failure is left alone (None -> re-raised as before)",
      providers.capture_check_flag(RuntimeError("ffmpeg exited 1")) is None)
names = providers.card_names({"cards": [{"id": "C1", "page": "overlay/export/ep64-c01-x.html"},
                                        {"id": "END", "page": "end-card-template.html"}]})
check("card_names: C1 -> 'card 1', END -> 'the end card'",
      names == {"ep64-c01-x": "card 1", "end-card-template": "the end card"}, str(names))

# ── the real card ──────────────────────────────────────────────────────────────
ep = ep_paths.episode_dir(64, PP) / "overlay" / "export"
page = ep / "ep64-c01-a-certain-limit.html"
if not page.is_file():
    print("  SKIP  EP64's card 1 is not on this machine — the real-card cases did not run")
else:
    from browser_wait import wait_for_fonts_and_paint  # noqa: E402
    from playwright.sync_api import sync_playwright  # noqa: E402

    tmp = Path(tempfile.mkdtemp(prefix="card_guard_"))
    (tmp / "assets").mkdir()
    shutil.copy2(page, tmp / "good.html")
    shutil.copy2(ep / "pp-anim.js", tmp / "pp-anim.js")
    shutil.copy2(ep / "assets/logo.png", tmp / "assets/logo.png")
    html = (tmp / "good.html").read_text(encoding="utf-8")
    long = re.sub(r'(<div[^>]*id="ga"[^>]*>)([^<]*)(</div>)',
                  lambda m: m.group(1) + m.group(2) + " and then a great deal further again" * 3 + m.group(3),
                  html, count=1)
    (tmp / "long.html").write_text(long, encoding="utf-8")

    def strip_barlow(route):
        resp = route.fetch()
        blocks = re.findall(r"/\*[^*]*\*/\s*@font-face\s*\{[^}]*\}", resp.text())
        route.fulfill(response=resp, body="\n".join(b for b in blocks if "font-family: 'Barlow'" not in b))

    SimpleHTTPRequestHandler.log_message = lambda *a, **k: None
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(SimpleHTTPRequestHandler, directory=str(tmp)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=["--force-device-scale-factor=1", "--hide-scrollbars"])

        def judge(name, net=None):
            pg = b.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
            if net == "blocked":
                pg.route("**/fonts.googleapis.com/**", lambda r: r.abort())
                pg.route("**/fonts.gstatic.com/**", lambda r: r.abort())
            if net == "nobarlow":
                pg.route("**/fonts.googleapis.com/css2*", strip_barlow)
            pg.goto(f"http://127.0.0.1:{httpd.server_address[1]}/{name}?paused=1", wait_until="load")
            pg.wait_for_function("typeof window.ppDuration === 'number'", timeout=8000)
            wait_for_fonts_and_paint(pg)
            card_guard.settle(pg)
            out = card_guard.check(pg)
            pg.close()
            return out

        r = judge("good.html", "blocked")
        check("CONTROL: fonts blocked -> RED, naming the fallback",
              any(x.startswith("FONT") and "Arial" in x for x in r), r[0] if r else "no problems")
        r = judge("good.html", "nobarlow")
        check("CONTROL: Anton yes, Barlow no -> RED on the Barlow lines only",
              r and all("not Barlow" in x for x in r if x.startswith("FONT")), "; ".join(r)[:90])
        r = judge("long.html")
        check("CONTROL: too long, fonts fine -> RED on spill, no font complaint",
              r and not any(x.startswith("FONT") for x in r), r[0] if r else "no problems")
        r = judge("good.html")
        check("REAL: EP64's card 1, fonts normal -> GREEN", r == [], "; ".join(r)[:90])

    # END TO END, through the renderer itself: a dead font link, then the real one.
    batch = tmp / "batch"
    batch.mkdir()
    for n in ("pp-anim.js",):
        shutil.copy2(tmp / n, batch / n)
    shutil.copytree(tmp / "assets", batch / "assets")
    dead = re.sub(r"https://fonts\.googleapis\.com/css2\?[^\"]+", "http://127.0.0.1:9/fonts.css", html)
    (batch / "c01-deadfonts.html").write_text(dead, encoding="utf-8")
    clips = tmp / "clips"
    r = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "render_cards_batch.py"), str(batch),
                        str(clips), "0.5", "c01-deadfonts.html"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    check("END TO END: dead font link -> the batch STOPS (exit code 3)", r.returncode == 3, f"exit {r.returncode}")
    check("…after re-making it EXACTLY once", r.stdout.count("re-making it once") == 1,
          f"{r.stdout.count('re-making it once')} re-make(s)")
    check("…naming the card in its plain message",
          "CAPTURE CHECK FAILED: c01-deadfonts came out wrong twice" in r.stderr, r.stderr.strip()[:90])
    check("…and leaving NO clip of it behind", not (clips / "c01-deadfonts.mp4").exists())
    (batch / "c01-deadfonts.html").unlink()
    shutil.copy2(tmp / "good.html", batch / "c01-good.html")
    r = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "render_cards_batch.py"), str(batch),
                        str(clips), "0.5", "c01-good.html"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    check("END TO END: the real card renders, passes and its clip is KEPT",
          r.returncode == 0 and (clips / "c01-good.mp4").is_file() and "passed the capture check" in r.stdout,
          f"exit {r.returncode}")
    # SHARDED, the way the engine runs it (one bad page among good ones, one worker each).
    (batch / "c01-deadfonts.html").write_text(dead, encoding="utf-8")
    shutil.copy2(tmp / "good.html", batch / "c01-good-2.html")
    clips2 = tmp / "clips2"
    r = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "render_cards_batch.py"), str(batch),
                        str(clips2)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=900)
    check("SHARDED: the run STOPS with the same exit code (3)", r.returncode == 3, f"exit {r.returncode}")
    check("…the bad card has no clip; the good ones keep theirs",
          not (clips2 / "c01-deadfonts.mp4").exists() and (clips2 / "c01-good.mp4").is_file()
          and (clips2 / "c01-good-2.mp4").is_file())
    check("…and the web server says nothing on stderr (no file names to leak)",
          "GET /" not in r.stderr, r.stderr.strip()[:80])

print(f"\ncard guard: {'ALL PASS' if not fails else str(len(fails)) + ' FAILED'}")
sys.stdout.flush()
os._exit(1 if fails else 0)
