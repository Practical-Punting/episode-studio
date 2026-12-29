#!/usr/bin/env python3
"""head_clear.py — the picture is moved so that no word crosses a face, cap or helmet (ruling A48).

Jodie, 29 Dec 2026: EP73's cover B had "HUNT" across a jockey's helmet, and a person had to move it.

    place(episode folder, "thumbnail", page, hero)   ->  what was done, in one line

1. A reader looks at the photograph and says where every head is, with its cap, hat or helmet.
   Remembered by the picture's contents (docs/cover-placement.json), so one look serves all three pieces.
2. The page itself is asked where its WORDS are: drawn in a browser with the photograph taken away, so
   what is left is the words and the logo, pixel for pixel, whatever their size or number of lines.
3. If a word touches a head, or a person's head is cut off, every crop is tried, and a slightly bigger
   picture when no plain crop will do. The nearest clear one is written to docs/episode.json.

A position that is already clear is never touched, and neither is one a person changed after this had
placed it. When nothing clears every head it takes the best there is and `note` says so in the question
Jodie is already asked. It never stops a build: a person looks at every one of these pictures anyway.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sys
from pathlib import Path

import numpy as np

import card_review

BOOK = "docs/cover-placement.json"
# piece: (block of episode.json, page width, height of its photograph, the template's own position)
PIECES = {"cover": ("cover", 1588, 1600, "center 40%"), "title": ("title_card", 1920, 1080, "center 50%"),
          "thumbnail": ("thumbnail", 1280, 720, "center")}
CALLED = {"cover": "the e-book cover", "title": "the title card", "thumbnail": "the thumbnail"}
TOP = "top:30px;left:64px;justify-content:flex-start;"      # EP72, EP73 and EP74's title card: words in the sky
ZOOMS = (1, 1.06, 1.12, 1.18, 1.24, 1.3)
AIR = 0.012                      # clear space round the words, as a share of the page's width
TIMEOUT_S = 600

PROMPT = (
    "photo.png is a photograph that will have words printed over part of it. grid.png is the same photograph with "
    "lines every tenth of its width and height, numbered 0 to 10, to help you measure. LOOK at both.\n\n"
    "Find the head of every person and every horse, big or small enough to notice. For a person the head is the whole "
    "head WITH its cap, hat or helmet and any goggles on it, from the very top of the cap down to the chin. For a horse "
    "it is from the ears to the nose. Measure each one against the numbered lines, and make the box just hold all of it.\n\n"
    "WRITE heads.json: a JSON list with one object per head, from left to right (an empty list if there are none):\n"
    '  {"who": "a few plain words, such as: the left jockey", "kind": "person" or "horse", "wears": "cap, hat or helmet, '
    'or nothing", "box": [left, top, right, bottom]}\n'
    "The box is in fractions of the picture, 0 to 1: line 3 is 0.3.")


def _hash(hero: Path) -> str:
    return hashlib.sha256(Path(hero).read_bytes()).hexdigest()[:16]


def _book(d: Path) -> dict:
    p = Path(d) / BOOK
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def _write(p: Path, data) -> None:
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(p)


def read_heads(hero: Path, run=None) -> list[dict]:
    from PIL import Image, ImageDraw, ImageFont
    place = card_review._workdir("heads")
    im = Image.open(hero).convert("RGB")
    im.thumbnail((1500, 1500))
    im.save(place / "photo.png")
    draw, font = ImageDraw.Draw(im), ImageFont.load_default(size=26)
    for i in range(11):
        x, y = min(im.width - 2, im.width * i // 10), min(im.height - 2, im.height * i // 10)
        for line, at in (((x, 0, x, im.height), (min(x + 4, im.width - 32), 2)), ((0, y, im.width, y), (4, min(y + 2, im.height - 30)))):
            draw.line(line, fill=(255, 255, 0), width=2)
            draw.text(at, str(i), fill=(255, 255, 0), font=font, stroke_width=3, stroke_fill=(0, 0, 0))
    im.save(place / "grid.png")
    got = (run or card_review._commission)(place, PROMPT, "heads.json", "where the heads are in the cover picture", TIMEOUT_S)
    return checked(got)


def checked(got) -> list[dict]:
    if not isinstance(got, list):
        raise card_review.ReviewStopped("the look for heads did not come back with a list")
    for h in got:
        b = h.get("box") if isinstance(h, dict) else None
        if not (isinstance(b, list) and len(b) == 4 and all(type(v) in (int, float) and -.01 <= v <= 1.01 for v in b)
                and b[2] - b[0] > .005 and b[3] - b[1] > .005 and h.get("kind") in ("person", "horse") and str(h.get("who") or "").strip()):
            raise card_review.ReviewStopped("the look for heads came back with an unclear answer")
    return [{k: h.get(k) for k in ("who", "kind", "wears", "box")} for h in got]


def heads(d: Path, hero: Path, run=None) -> list[dict]:
    book, key = _book(d), _hash(hero)
    if key not in book.get("heads", {}):
        found = read_heads(hero, run)
        book.setdefault("heads", {})[key] = found
        _write(Path(d) / BOOK, book)
    return book["heads"][key]


# ── where the words are ──────────────────────────────────────────────────────
BARE = ("html,body,.card,.thumb,.photo,.band{background:#000!important}.hero img,img.hero,.photo img{visibility:hidden!important}"
        ".scrim,.scrim-b,.band{display:none!important}"
        "*{text-shadow:none!important;box-shadow:none!important;filter:none!important;animation:none!important;transition:none!important;"
        "opacity:1!important;transform:none!important}")


def words_on(page_file: Path, w: int, h: int, styles=("",)) -> list[np.ndarray]:
    """One picture for each extra style: True wherever the page draws a word, a rule or the logo."""
    from PIL import Image
    from playwright.sync_api import sync_playwright
    out = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True, args=["--hide-scrollbars"])
        try:
            pg = b.new_page(viewport={"width": w, "height": h})
            pg.goto(Path(page_file).resolve().as_uri(), wait_until="load", timeout=60_000)
            pg.wait_for_function("document.fonts.status === 'loaded'", timeout=60_000)
            pg.add_style_tag(content=BARE)
            for s in styles:
                pg.evaluate("s=>{let e=document.getElementById('hc')||document.head.appendChild(Object.assign("
                            "document.createElement('style'),{id:'hc'}));e.textContent=s}", s)
                pg.wait_for_timeout(300)
                shot = np.asarray(Image.open(io.BytesIO(pg.screenshot())).convert("L"))
                out.append(shot > 60)
        finally:
            b.close()
    for ink in out:
        if not .002 < ink.mean() < .6:
            raise RuntimeError(f"the words on {Path(page_file).name} could not be measured ({ink.mean():.1%} of the page)")
    return out


# ── where the heads land ─────────────────────────────────────────────────────
def position(focus: str) -> tuple[float, float]:
    got = [50.0 if x == "center" else float(x.rstrip("%")) for x in str(focus or "center").split()]
    return (got[0] / 100, (got[1] if len(got) > 1 else 50.0) / 100)


def land(boxes: np.ndarray, size, w, h, fx, fy, zoom) -> np.ndarray:
    """Heads (n,4 fractions of the photograph) -> page pixels, exactly as object-fit: cover and hero_place do it."""
    iw, ih = size
    s = max(w / iw, h / ih)
    fx, fy, zoom = (np.asarray(v, float)[..., None] for v in (fx, fy, zoom))
    x = (w - iw * s) * fx + boxes[:, [0, 2]].T[:, None] * iw * s
    y = (h - ih * s) * fy + boxes[:, [1, 3]].T[:, None] * ih * s
    x, y = w * fx + (x - w * fx) * zoom, h * fy + (y - h * fy) * zoom
    return np.stack([x[0], y[0], x[1], y[1]], -1)                         # (choices, heads, 4)


def judge(ink, boxes, w, h):
    """(share of each head under words, share of each head off the page), for every choice."""
    from scipy.ndimage import maximum_filter
    grown = maximum_filter(ink, size=int(2 * AIR * w) | 1)
    sums = np.pad(np.cumsum(np.cumsum(grown, 0, dtype=np.int64), 1), ((1, 0), (1, 0)))
    x0, x1 = (np.clip(np.rint(boxes[..., i]), 0, w).astype(int) for i in (0, 2))
    y0, y1 = (np.clip(np.rint(boxes[..., i]), 0, h).astype(int) for i in (1, 3))
    area = (boxes[..., 2] - boxes[..., 0]) * (boxes[..., 3] - boxes[..., 1])
    under = (sums[y1, x1] - sums[y0, x1] - sums[y1, x0] + sums[y0, x0]) / area
    return under, 1 - np.clip((x1 - x0) * (y1 - y0) / area, 0, 1)


def solve(ink, found, size, w, h, focus, zoom):
    """(focus, zoom, clear?, [who is still crossed or cut]) — the position now when it is already clear."""
    boxes = np.array([f["box"] for f in found], float).reshape(-1, 4)
    person = np.array([f["kind"] == "person" for f in found], bool)
    fx0, fy0 = position(focus)
    z0 = float(zoom or 1)
    pick = [(fx0, fy0, z0)] + [(x / 100, y / 100, z) for z in ZOOMS for x in range(0, 101, 5) for y in range(0, 101, 2)
                               if x == 50 or z > 1 or w / size[0] < h / size[1]]
    fx, fy, z = (np.array(v) for v in zip(*pick))
    at = land(boxes, size, w, h, fx, fy, z)
    under, off = judge(ink, at, w, h)
    under, off = np.where(under < .002, 0, under), np.where(off < .02, 0, off)
    wrong = np.where(person, under + off, under)                          # a horse's head may run off the page
    if not wrong[0].any():
        return focus, zoom, True, []
    edge = ((at[..., 0] < .02 * w) | (at[..., 1] < .03 * h) | (at[..., 2] > .98 * w) | (at[..., 3] > .97 * h)).sum(1)
    moved = 4 * np.abs(at - at[0]).mean((1, 2)) / h if len(found) else 0
    cost = 1000 * np.where(person, wrong, .3 * wrong).sum(1) + 20 * np.where(person, 0, off).sum(1) + 1.5 * edge + moved + 12 * (z - 1)
    n = int(np.argmin(cost))
    left = [f["who"] for f, bad in zip(found, wrong[n]) if bad]
    if left and cost[n] > .7 * cost[0]:                                   # no real help: leave it where it was
        return focus, zoom, False, [f["who"] for f, bad in zip(found, wrong[0]) if bad]
    x, y = round(fx[n] * 100), round(fy[n] * 100)
    return f"{'center' if x == 50 else f'{x}%'} {y}%", (None if z[n] == 1 else float(z[n])), not left, left


def place(d: Path, piece: str, page: Path, hero: Path, run=None, turn=None) -> tuple[bool, str]:
    """(was the picture moved?, one line for the log). Writes docs/episode.json only when it moves."""
    from PIL import Image
    d, page, hero = Path(d), Path(page), Path(hero)
    block, w, h, standing = PIECES[piece]
    if "PP-GENERATED" not in page.read_text(encoding="utf-8"):
        return False, f"{piece}: a page made by hand, left alone"
    try:
        found = heads(d, hero, run)
    except card_review.ReviewStopped as e:
        not_looked(d, piece)
        return False, f"{piece}: the look for heads could not be finished ({e}); the picture stays where it is"
    path = d / "docs/episode.json"
    ep = json.loads(path.read_text(encoding="utf-8"))
    now = ep.get(block) or {}
    focus = now.get("hero_focus")
    if piece == "thumbnail" and not focus:                                # author_thumbnail inherits it the same way
        focus = (ep.get("title_card") or {}).get("hero_focus")
    focus = str(focus or standing)
    zoom, book, key = now.get("hero_zoom"), _book(d), _hash(hero)
    was = book.get(piece) or {}
    if was.get("hero") == key and was.get("set") and was["set"] != [focus, zoom]:
        return False, f"{piece}: a person has set the picture since, so it stays at {focus}"
    with Image.open(hero) as im:
        size = im.size
    tries = [("", None)] + ([(f".inner{{bottom:auto!important;{TOP.replace(';', '!important;')}}}", TOP)]
                            if piece == "title" and not now.get("type_top") else [])
    if found:
        with turn() if turn else _nothing():
            inks = words_on(page, w, h, [s for s, _ in tries])
        got = [(*solve(ink, found, size, w, h, focus, zoom), top) for ink, (_, top) in zip(inks, tries)]
        new_focus, new_zoom, clear, left, top = next((g for g in got if g[2]), got[0])
    else:
        new_focus, new_zoom, clear, left, top = focus, zoom, True, [], None
    moved = (new_focus, new_zoom) != (focus, zoom) or bool(top)
    book[piece] = {"hero": key, "looked": True, "clear": clear, "still": left}
    if was.get("hero") == key and was.get("set"):          # still ours: that is how a person's change is known later
        book[piece]["set"] = was["set"]
    if moved:
        book[piece].update(set=[new_focus, new_zoom], was=[focus, zoom])
        b = ep[block] = ep.get(block) or {}
        b["hero_focus"] = new_focus
        b.pop("hero_zoom", None)
        if new_zoom:
            b["hero_zoom"] = new_zoom
        if top:
            b["type_top"] = top
        b["_hero_placed"] = "Moved by the engine so no word crosses a face, cap or helmet (A48). Change it by hand and it stays changed."
        _write(path, ep)
    _write(d / BOOK, book)
    said = f"moved from {focus} to {new_focus}" + (f", {new_zoom:g} times as big" if new_zoom else "") + (", words at the top" if top else "") \
        if moved else f"already right at {focus}"
    return moved, f"{piece}: {said}" + ("" if clear else f"; NOT CLEAR of {', '.join(left)}")


def not_looked(d: Path, piece: str) -> None:
    book = _book(d)
    book[piece] = {"looked": False}
    _write(Path(d) / BOOK, book)


class _nothing:
    def __enter__(self): return self
    def __exit__(self, *a): return False


def note(d: Path, *pieces) -> str:
    """The sentence for Jodie, when a picture could not be cleared. Empty when all is well."""
    book, out = _book(d), []
    for p in pieces:
        b = book.get(p) or {}
        if b.get("looked") is False:
            out.append(f"The check that keeps words off faces could not be finished on {CALLED[p]}, so please look for that yourself.")
        elif b.get("still"):
            out.append(f"On {CALLED[p]} the words or the edge still touch the head of {_and(b['still'])}. Moving the picture could not fix it.")
    return "\n".join(out)


def _and(names) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for f in sys.argv[1:]:
        print(Path(f).name, json.dumps(read_heads(Path(f)), indent=1))
