"""THE TITLE COMES FROM THE PAGE, NOT FROM THE URL. (B3.)

🔴 EP21 AND EP22 BOTH SHIPPED THROUGH AS "TRADE SECRETS". Nobody mistyped anything —
the URL slug said `trade` where the page said `track`, and the board pre-fills a new
ticket's title by title-casing the slug (app.js slugToTitle).

⚠️ AND THE PAGE HAD ALREADY BEEN READ. capture_article parses the <h1> and writes the
headline as the capture's first line. The headline was never unavailable; nothing
carried it back to the rail.

🔒 THE HALF THAT MATTERS IS WHAT IT REFUSES TO TOUCH. A title someone has edited or
approved is theirs. This may only ever replace a placeholder it can PROVE is untouched —
character-for-character what slugToTitle would have produced from this episode's own
source_url.

Run: python engine/test_title_from_headline.py
"""
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import engine as E          # noqa: E402

FAILED = []


def check(name, cond, why=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}" + (f"   <- {why}" if not cond else ""))
    if not cond:
        FAILED.append(name)


# ── the placeholder rule must match the board exactly, or nothing else is safe ──
print("\nrecognising the board's placeholder (mirror of app.js slugToTitle)")

URL = "https://www.practicalpunting.com.au/a-z-of-betting/track-secrets-part-3"
check("slug -> title matches the board's rule",
      E._slug_title(URL) == "Track Secrets Part 3", E._slug_title(URL))
check("a trailing id is dropped",
      E._slug_title("https://x.com/a/trade-secrets-12345") == "Trade Secrets",
      E._slug_title("https://x.com/a/trade-secrets-12345"))
check("an extension is dropped",
      E._slug_title("https://x.com/a/track-secrets.html") == "Track Secrets",
      E._slug_title("https://x.com/a/track-secrets.html"))
check("a trailing slash is ignored",
      E._slug_title("https://x.com/a/track-secrets/") == "Track Secrets")
check("a genuinely empty tail falls back", E._slug_title("/") == "New episode",
      E._slug_title("/"))
check("a bare host still yields something rather than nothing",
      E._slug_title("https://x.com/") == "X", E._slug_title("https://x.com/"))
check("rubbish is not a crash", E._slug_title("") == "New episode")


# ── the headline, out of the capture ─────────────────────────────────────────
print("\nreading the headline the capture already wrote")

CAP = "# TRACK SECRETS (Part 3)\n\nBy Statsman\n\nSome body text.\n"
check("the shouted headline comes back in house form",
      E._title_from_capture(CAP) == "Track Secrets (Part 3)", E._title_from_capture(CAP))
check("a mixed-case headline is left as the author wrote it",
      E._title_from_capture("# The Best Courses in Victoria\n") ==
      "The Best Courses in Victoria")
check("digits are not mangled",
      "2026" in E._title_from_capture("# THE 2026 GUIDE\n"),
      E._title_from_capture("# THE 2026 GUIDE\n"))
check("no headline is empty, not a crash", E._title_from_capture("no heading here") == "")
check("empty input is empty", E._title_from_capture("") == "")


# ── THE REGRESSION JODIE ASKED FOR ───────────────────────────────────────────
print("\na slug that differs from the headline yields the HEADLINE")

WROTE = {}


class Row:
    """One row of the board behind the REAL rail.py, honouring every filter in the address. Like
    Postgres, any write moves updated_at. `during` happens between the read and the write."""

    def __init__(self, during=None, **f):
        self.r = {"id": "x", "title": "Trade Secrets Part 3", "status": "queued", "created_at": "t0",
                  "updated_at": "t0", "title_approved": False, **f}
        self.during = during

    def hers(self, **f):
        self.r.update(f, updated_at="t1")

    def __call__(self, method, query, body=None, write=False):
        from urllib.parse import unquote
        for k, v in (p.split("=", 1) for p in query.lstrip("?").split("&")):
            if k != "select" and str(self.r.get(k)) != unquote(v).split(".", 1)[1]:
                return []
        got = dict(self.r)
        if method == "PATCH":
            self.r.update(body, updated_at="t2")
            WROTE.update(body)
            return [dict(self.r)]
        if self.during:
            self.during(self)
        return [got]


real_request, real_log = E.rail._request, E.log
E.rail._request, E.log = Row(), (lambda *a, **k: None)
try:
    # The exact EP21/EP22 fault: slug says `trade`, the page says `track`.
    ep = {"id": "x", "title": "Trade Secrets Part 3",
          "source_url": "https://www.practicalpunting.com.au/a/trade-secrets-part-3"}
    E._retitle_from_capture(ep, "# TRACK SECRETS (Part 3)\n")
    check("the rail is corrected to the page's headline",
          WROTE.get("title") == "Track Secrets (Part 3)", str(WROTE))
    check("and the row in hand is updated too", ep["title"] == "Track Secrets (Part 3)")

    # ── and everything it must NOT do ────────────────────────────────────────
    print("\nwhat it must never overwrite")

    WROTE.clear()
    ep2 = {"id": "x", "title": "A Title Jodie Typed Herself",
           "source_url": "https://www.practicalpunting.com.au/a/trade-secrets-part-3"}
    E._retitle_from_capture(ep2, "# TRACK SECRETS (Part 3)\n")
    check("an EDITED title is left alone", WROTE == {} and
          ep2["title"] == "A Title Jodie Typed Herself", str(WROTE))

    WROTE.clear()
    ep3 = {"id": "x", "title": "Trade Secrets Part 3", "title_approved": True,
           "source_url": "https://www.practicalpunting.com.au/a/trade-secrets-part-3"}
    E._retitle_from_capture(ep3, "# TRACK SECRETS (Part 3)\n")
    check("an APPROVED title is left alone even if it is the placeholder",
          WROTE == {}, str(WROTE))

    # ── EP76, 29 Dec 2026: she typed "Time Bomb", which is also what the web address says ──
    print("\nonce she has saved or started the card (EP76)")
    TB = {"title": "Time Bomb", "source_url": "https://practicalpunting.com.au/a/times/time-bomb-19890504"}
    CAP76 = "# Horse racing speed ratings for beginners\n"

    def ran(row, **f):
        WROTE.clear()
        E.rail._request = row
        mine = {"id": "x", **TB, **f}
        E._retitle_from_capture(mine, CAP76)
        return WROTE.get("title"), mine["title"]

    check("CONTROL: a card nobody has touched still gets the headline",
          ran(Row(**TB)) == ("Horse racing speed ratings for beginners",) * 2, str(WROTE))
    r = Row(**TB)
    r.hers(build_state={"auto_start": {"at": "now"}})
    check("started, and the engine is holding the row as it was BEFORE: left alone",
          ran(r) == (None, "Time Bomb") and r.r["title"] == "Time Bomb", str(WROTE))
    r = Row(**TB)
    r.hers(title="Time Bomb")
    check("only saved, with the very same words in it: left alone", ran(r) == (None, "Time Bomb"), str(WROTE))
    r = Row(during=lambda row: row.hers(build_state={"auto_start": {"at": "now"}}), **TB)
    check("started in the moment between the look and the write: left alone",
          ran(r) == (None, "Time Bomb") and r.r["title"] == "Time Bomb", str(WROTE))
    check("already building: left alone", ran(Row(**TB, status="building")) == (None, "Time Bomb"), str(WROTE))
    import ast
    tree = ast.parse((HERE / "engine.py").read_text(encoding="utf-8"))
    setters = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call)
               and getattr(n.func, "attr", "") in ("set_fields", "ep_set")
               and any(isinstance(d, ast.Dict) and any(getattr(k, "value", None) == "title" for k in d.keys)
                       for d in n.args)]
    fixture = [n for n in setters if "retired spine test" in "\n".join(
        (HERE / "engine.py").read_text(encoding="utf-8").splitlines()[n - 1:n + 8])]
    check("nothing else in the engine writes a title to the board", setters == fixture, str(setters))
    E.rail._request = Row()

    WROTE.clear()
    ep4 = {"id": "x", "title": "Track Secrets (Part 3)",
           "source_url": "https://www.practicalpunting.com.au/a/track-secrets-part-3"}
    E._retitle_from_capture(ep4, "# TRACK SECRETS (Part 3)\n")
    check("no write when it already agrees", WROTE == {}, str(WROTE))

    WROTE.clear()
    ep5 = {"id": "x", "title": "Trade Secrets Part 3",
           "source_url": "https://www.practicalpunting.com.au/a/trade-secrets-part-3"}
    E._retitle_from_capture(ep5, "no heading in this capture at all")
    check("no headline means no write", WROTE == {}, str(WROTE))

    WROTE.clear()
    ep6 = {"id": "x", "title": "Trade Secrets Part 3", "source_url": ""}
    E._retitle_from_capture(ep6, "# TRACK SECRETS (Part 3)\n")
    check("no source_url means no write (cannot prove it is a placeholder)",
          WROTE == {}, str(WROTE))

    # A rail that throws must never take the build down with it.
    def angry(*_a, **_k):
        raise RuntimeError("rail is down")

    E.rail._request = angry
    ep7 = {"id": "x", "title": "Trade Secrets Part 3",
           "source_url": "https://www.practicalpunting.com.au/a/trade-secrets-part-3"}
    E._retitle_from_capture(ep7, "# TRACK SECRETS (Part 3)\n")   # must not raise
    check("a rail failure is swallowed, not fatal", True)
finally:
    E.rail._request, E.log = real_request, real_log

print("\n" + ("ALL PASS" if not FAILED else f"{len(FAILED)} FAILED: {FAILED}"))
sys.exit(1 if FAILED else 0)
