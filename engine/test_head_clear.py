#!/usr/bin/env python3
"""A48: the picture is moved so that no word crosses a face, cap or helmet, and only then.

Real page (the thumbnail and cover templates, drawn in a browser) over a made-up photograph whose heads
are known exactly, so the answer is checked against the picture and not against the check's own sums.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
S = HERE.parent / ".claude/skills/pp-episode-production/scripts"
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8")
import card_review                                                       # noqa: E402
import head_clear as H                                                   # noqa: E402
import providers as P                                                    # noqa: E402

bad = []


def ok(what, good, got=""):
    print(("  ok   " if good else "  FAIL ") + what + ("" if good else f"   [{got}]"))
    if not good:
        bad.append(what)


TMP = pathlib.Path(tempfile.mkdtemp())
SIZE = (848, 1264)
THREE = [(.234, .358, .351, .447), (.488, .374, .601, .456), (.691, .353, .822, .446)]      # EP73's cover B
EP = {"episode": "PP-EP90", "title": "Profit Hunt (Part 4)",
      "packaging": {"hook": "Profit Hunt", "byline": "Days Off, TAB Numbers and Barriers", "ebook_title": "Profit Hunt Part 4: Days Off"},
      "cover": {"title_setup": "PROFIT", "title_payoff": "HUNT", "part": "Part 4", "part_inline": False,
                "byline": "From the Practical Punting archives · with Gordon"},
      "thumbnail": {"l1": "PROFIT", "l2": "HUNT", "part": "Part 4", "strap_break_after": None, "hero_focus": "center",
                    "type_px": {"l1": 140, "l2": 148, "part": 69}}}
looks = []


def author(d, piece):
    script, where = {"thumbnail": ("author_thumbnail.py", "thumbnail"), "cover": ("author_cover.py", "ebook/cover-src")}[piece]
    r = subprocess.run([sys.executable, str(S / script), str(d / "docs/episode.json"), str(d / where)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return next(p for p in (d / where).glob("*.html"))


def author_with_focus(d):
    """The same cover with a position set, so the line above is known to be able to fail."""
    p = d / "docs/episode.json"
    keep = p.read_text(encoding="utf-8")
    ep = json.loads(keep)
    ep["cover"]["hero_focus"] = "center 20%"
    p.write_text(json.dumps(ep), encoding="utf-8")
    out = author(d, "cover").read_text(encoding="utf-8")
    p.write_text(keep, encoding="utf-8")
    author(d, "cover")
    return out


def folder(name, boxes, piece="thumbnail", **block):
    d = TMP / name
    where = d / ("thumbnail" if piece == "thumbnail" else "ebook/cover-src")
    for p in (d / "docs", where):
        p.mkdir(parents=True)
    ep = json.loads(json.dumps(EP))
    ep[piece].update(block)
    (d / "docs/episode.json").write_text(json.dumps(ep), encoding="utf-8")
    im = Image.new("RGB", SIZE, (40, 90, 200))
    for x0, y0, x1, y1 in boxes:                        # a head is a pure green box: nothing on the page is that colour
        ImageDraw.Draw(im).rectangle([x0 * SIZE[0], y0 * SIZE[1], x1 * SIZE[0], y1 * SIZE[1]], fill=(0, 255, 0))
    im.save(where / "hero.png")
    return d, author(d, piece), where / "hero.png"


def reader(boxes, kind="person"):
    def run(place, prompt, out, what, timeout):
        looks.append(sorted(p.name for p in place.iterdir()))
        return [{"who": f"head {i}", "kind": kind, "wears": "cap", "box": list(b)} for i, b in enumerate(boxes)]
    return run


def heads_seen(page, w=1280, h=720):
    """How many of the heads are whole and uncovered on the page as it is really drawn: each is one green
    rectangle, and a word over it takes green away."""
    from playwright.sync_api import sync_playwright
    from scipy.ndimage import label, find_objects
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--hide-scrollbars"])
        p = b.new_page(viewport={"width": w, "height": h})
        p.goto(page.resolve().as_uri())
        p.wait_for_function("document.fonts.status==='loaded'")
        p.add_style_tag(content=".scrim,.scrim-b{display:none!important}*{text-shadow:none!important;filter:none!important}")
        import io
        a = np.asarray(Image.open(io.BytesIO(p.screenshot())).convert("RGB")).astype(int)
        b.close()
    green = (a[..., 1] > 200) & (a[..., 0] < 60) & (a[..., 2] < 60)
    lab, _ = label(green)
    good = 0
    for i, s in enumerate(find_objects(lab), 1):
        hh, ww = s[0].stop - s[0].start, s[1].stop - s[1].start
        inside = s[0].start > 0 and s[1].start > 0 and s[0].stop < h and s[1].stop < w
        good += hh > 40 and ww > 40 and inside and (lab[s] == i).mean() > .97
    return good


# ── EP73's cover B, as it was ────────────────────────────────────────────────
d, page, hero = folder("ep73b", THREE)
ok("CONTROL: at the plain starting position a word is on a jockey's head", heads_seen(page) < 3, heads_seen(page))
moved, said = H.place(d, "thumbnail", page, hero, reader(THREE))
ok("the picture is moved", moved, said)
page = author(d, "thumbnail")
ok("on the page as it is drawn, all three heads are whole and no word touches one", heads_seen(page) == 3, (heads_seen(page), said))
ok("there is nothing to tell Jodie", H.note(d, "thumbnail") == "", H.note(d, "thumbnail"))
ok("the reader was given the photograph and the numbered one", looks == [["grid.png", "photo.png"]], looks)
before = (d / "docs/episode.json").read_bytes()
moved, said = H.place(d, "thumbnail", page, hero, reader([]))
ok("a second go changes nothing and does not look again", not moved and len(looks) == 1 and before == (d / "docs/episode.json").read_bytes(), said)
ep = json.loads(before)
ep["thumbnail"].update(hero_focus="center 50%")
ep["thumbnail"].pop("hero_zoom", None)
(d / "docs/episode.json").write_text(json.dumps(ep), encoding="utf-8")
moved, said = H.place(d, "thumbnail", author(d, "thumbnail"), hero, reader([]))
ok("a position a person set afterwards is theirs, and stays", not moved and "a person" in said, said)

# ── already right, or nothing to avoid ───────────────────────────────────────
LOW = [(.6, .5, .7, .56)]
d, page, hero = folder("clear", LOW)
before = (d / "docs/episode.json").read_bytes()
moved, said = H.place(d, "thumbnail", page, hero, reader(LOW))
ok("a picture that is already clear is not touched", not moved and before == (d / "docs/episode.json").read_bytes(), said)
d, page, hero = folder("nobody", [])
ok("a picture with no heads is not touched", not H.place(d, "thumbnail", page, hero, reader([]))[0])

# ── when it cannot be done, or cannot be looked at ───────────────────────────
HUGE = [(.05, .05, .95, .95)]
d, page, hero = folder("huge", HUGE)
moved, said = H.place(d, "thumbnail", page, hero, reader(HUGE))
ok("a face that fills the picture: Jodie is told, in the question she is asked anyway", "NOT CLEAR" in said and "head 0" in H.note(d, "thumbnail"), said)
P.ask_once = lambda *a, message, **k: asked.append(message)
asked = []
P.thumbnail_placement_review(d, d / "x.png", None, EP)
ok("  and the question carries it", "head 0" in asked[0], asked[0][-200:])
d, page, hero = folder("noanswer", THREE)
moved, said = H.place(d, "thumbnail", page, hero, lambda *a: [{"who": "x", "kind": "person", "box": [0, 0, 5, 5]}])
ok("CONTROL: an answer that makes no sense is not a pass: nothing moves and Jodie is told", not moved and "yourself" in H.note(d, "thumbnail"), said)
for odd in ({}, [{"who": "", "kind": "person", "box": [0, 0, .5, .5]}], [{"who": "a", "kind": "cow", "box": [0, 0, .5, .5]}]):
    try:
        H.checked(odd)
        ok("CONTROL: an unclear answer is refused", False, odd)
    except card_review.ReviewStopped:
        ok("CONTROL: an unclear answer is refused", True)

# ── the e-book cover ─────────────────────────────────────────────────────────
DEEP = [(.1, .62, .3, .72)]
d, page, hero = folder("cover", DEEP, "cover")
plain = page.read_text(encoding="utf-8")
ok("a cover nobody moved is built exactly as before", "<style>.photo img" not in plain and "<style>.photo img" in author_with_focus(d))
ok("CONTROL: the title starts out on a head", heads_seen(page, 1588, 2238) == 0)
moved, said = H.place(d, "cover", page, hero, reader(DEEP))
page = author(d, "cover")
ok("the e-book cover's picture moves too, and the head is clear on the page", moved and heads_seen(page, 1588, 2238) == 1, said)

# ── the engine's side of it ──────────────────────────────────────────────────
real = P.RealProvider.__new__(P.RealProvider)
calls = []
real.dir = lambda ep: d
H.place = lambda *a, **k: calls.append(a[1]) or (_ for _ in ()).throw(RuntimeError("no browser"))
row = {"ep_number": 90, "format": "single"}
real._off_the_faces(row, "cover", page, hero, author)
ok("a fault in the check does not stop the build, and Jodie is told to look", calls == ["cover"] and "yourself" in H.note(d, "cover"))
for other in ({"ep_number": 72, "format": "single"}, {"ep_number": 90, "format": "two-way"}):
    real._off_the_faces(other, "cover", page, hero, author)
ok("EP72 and earlier, and two-person episodes, are left alone", calls == ["cover"], calls)

print(f"\n{'ALL GREEN' if not bad else str(len(bad)) + ' FAILED'}")
sys.exit(1 if bad else 0)
