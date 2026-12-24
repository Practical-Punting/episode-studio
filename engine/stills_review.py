#!/usr/bin/env python3
"""stills_review.py — no card reaches the final render until somebody has LOOKED at it.

    python engine/stills_review.py make 66                       # a still of every finished card
    python engine/stills_review.py record 66 C2 pass "low TAB numbers turn up more often"
    python engine/stills_review.py record 66 C7 fail "only makes sense with Gordon talking"
    python engine/stills_review.py check 66                      # exit 1 while anything is owed

WHY (Jodie, 24 Dec 2026, after EP65): its cards passed every check there was — fonts,
collisions, traces, pacing — and most were Gordon's sentence in a box. No check can see that.
A person or a session looking at the finished picture with the sound off can, so the look is
now a recorded step: for each card, what it says WITHOUT Gordon, and pass or fail.

From EP66 on, single and two-way alike. A published episode is never asked.

A verdict is of ONE picture. It is tied to the page it was made from, so a card changed
afterwards is owed a new look. Its timings are left out of that tie: landing a point on his
words moves WHEN it appears, never what the finished frame says.
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import io
import json
import os
import re
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FIRST_EP = 66
RECORD = "docs/card-stills-review.json"
STILLS = "docs/card-stills"
TEST = ("Sound off: is the point clear without Gordon? Does the picture fill the frame? One "
        "large orange payoff? Clear of the logo? Readable at phone size?")


def applies(n, status=None) -> bool:
    return int(n or 0) >= FIRST_EP and status != "published"


def content_cards(epj: dict) -> list[dict]:
    """Every card but the standing ones (title, end card, warranty), asked of the episode."""
    standing = set(((epj.get("build") or {}).get("standing") or {}).values()) | {
        "TITLE", "END", "WARRANTY"}
    return [c for c in epj.get("cards") or [] if c.get("id") not in standing]


def fingerprint(page: Path) -> str:
    text = page.read_text(encoding="utf-8")
    text = re.sub(r'("(?:delay|duration)"\s*:\s*)-?\d+(?:\.\d+)?', r"\1T", text)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read(d: Path) -> dict:
    f = d / RECORD
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {"cards": {}}


def _write(d: Path, rec: dict) -> None:
    f = d / RECORD
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, f)


def owed(d: Path, epj: dict, n, status=None) -> list[str]:
    """What still stands between these cards and the final render, one plain line per card."""
    if not applies(n, status):
        return []
    rec, out = read(d)["cards"], []
    for c in content_cards(epj):
        cid, v = c["id"], rec.get(c["id"]) or {}
        page = d / "overlay/export" / (c.get("page") or "?")
        if not page.is_file():
            out.append(f"{cid}: it has not been built yet")
        elif not v.get("verdict"):
            out.append(f"{cid}: nobody has looked at it with the sound off")
        elif v.get("fingerprint") != fingerprint(page):
            out.append(f"{cid}: it has changed since it was looked at")
        elif v["verdict"] != "pass":
            out.append(f"{cid}: it did not pass — {v.get('says', '')}")
    return out


def make(d: Path, epj: dict) -> int:
    """One full-size still of each finished card, and one sheet of them all."""
    from PIL import Image
    from playwright.sync_api import sync_playwright

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    export, out = d / "overlay/export", d / STILLS
    out.mkdir(parents=True, exist_ok=True)
    cards = [c for c in content_cards(epj) if (export / (c.get("page") or "?")).is_file()]
    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(export)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    rec, shots = read(d), []
    try:
        with sync_playwright() as p:
            br = p.chromium.launch(args=["--force-device-scale-factor=1"])
            pg = br.new_page(viewport={"width": 1920, "height": 1080})
            for c in cards:
                pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/{c['page']}?paused=1")
                pg.wait_for_function("window.ppDuration !== undefined")
                pg.evaluate("document.fonts.ready.then(() => 1)")
                pg.evaluate("window.ppSeek(window.ppDuration)")
                im = Image.open(io.BytesIO(pg.screenshot())).convert("RGB")
                still = f"{Path(c['page']).stem}.png"
                im.save(out / still)
                shots.append(im.resize((640, 360), Image.LANCZOS))
                fp = fingerprint(export / c["page"])
                if (rec["cards"].get(c["id"]) or {}).get("fingerprint") != fp:
                    rec["cards"][c["id"]] = {"page": c["page"], "still": still,
                                             "fingerprint": fp, "verdict": None}
                print(f"  {c['id']}: {still}", flush=True)
            br.close()
    finally:
        srv.shutdown()
        srv.server_close()
    if shots:
        sheet = Image.new("RGB", (3 * 652 + 12, -(-len(shots) // 3) * 372 + 12), (110, 110, 110))
        for i, im in enumerate(shots):
            sheet.paste(im, (12 + i % 3 * 652, 12 + i // 3 * 372))
        sheet.save(out / "contact-sheet.png")
    _write(d, rec)
    return len(shots)


def record(d: Path, epj: dict, cid: str, verdict: str, says: str) -> None:
    if verdict not in ("pass", "fail"):
        raise SystemExit("the verdict is pass or fail")
    if len(says.split()) < 3:
        raise SystemExit("say what the card tells you with the sound off, in a few words")
    card = next((c for c in content_cards(epj) if c["id"] == cid), None)
    rec = read(d)
    v = rec["cards"].get(cid) or {}
    page = d / "overlay/export" / ((card or {}).get("page") or "?")
    if not card or not page.is_file() or not (d / STILLS / (v.get("still") or "?")).is_file() \
            or v.get("fingerprint") != fingerprint(page):
        raise SystemExit(f"there is no still of {cid} as it is now. Run `make` first, then LOOK at it.")
    v.update(verdict=verdict, says=says, at=dt.datetime.now().astimezone().isoformat(timespec="seconds"))
    rec["cards"][cid] = v
    _write(d, rec)


def main(argv: list[str]) -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    if len(argv) < 2 or argv[0] not in ("make", "record", "check"):
        print(__doc__)
        return 2
    import ep_paths
    # A folder is taken as it is; a number is resolved by the one resolver.
    d = Path(argv[1]) if not argv[1].isdigit() else ep_paths.episode_dir(int(argv[1]))
    epj = json.loads((d / "docs/episode.json").read_text(encoding="utf-8"))
    if argv[0] == "make":
        print(f"{make(d, epj)} stills in {d / STILLS}\n{TEST}")
        return 0
    if argv[0] == "record":
        if len(argv) != 5:
            print(__doc__)
            return 2
        record(d, epj, *argv[2:])
        print(f"recorded: {argv[2]} {argv[3]}")
        return 0
    m = re.search(r"PP-EP(\d+)", d.name)
    left = owed(d, epj, int(m.group(1)) if m else 0)
    print("\n".join(left) or "every card has passed its sound-off look")
    return 1 if left else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
