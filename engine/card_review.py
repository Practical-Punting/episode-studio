#!/usr/bin/env python3
"""card_review.py — the engine looks at its own cards, fixes the bad ones, and carries on.

    python engine/card_review.py measure <episode folder>     # the measured half, free
    python engine/card_review.py review  <episode folder>     # the whole look, no fixing

WHY (Jodie, 28 Dec 2026): "I want it to be changed so that it automatically does that review.
And doesn't pause there. It should automatically review its work, check that they're all good.
And then keep going once it's happy. And if it's not happy, then remake them."

FOUR LOOKS AT EACH CARD, and it must pass all of them:
  1. MEASURED, by Python: number sizes, the empty area, a top line that wraps.
  2. COLD, by a fresh Claude that is given the PICTURES AND NOTHING ELSE. It writes down what
     each card says. It is sealed in a folder of its own (commission `sealed`), so the script,
     the card's purpose and this machine's notes are out of its reach, not merely unmentioned.
  3. COMPARED, by a second fresh Claude: the cold reading against the script and the article.
  4. A FIX is made by a third, for that card only, and goes back through every gate and a
     fresh 1-2-3. Up to MAX_TRIES per card.

🔴 A PASS IS ONLY EVER WRITTEN BY A COMPLETE ANSWER. A crash, a timeout, a card missing from the
answer or an answer in the wrong shape raises ReviewStopped, and nothing is recorded.
"""
from __future__ import annotations

import concurrent.futures as cf
import copy
import functools
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import commission as com          # noqa: E402
import stills_review              # noqa: E402

MAX_TRIES = 3
LOOK_TIMEOUT_S = 900
FIX_TIMEOUT_S = 900
DEADLINE_S = 90 * 60              # the whole review; the board's budget is read from this
LOG = "docs/card-review"

# ── the measured minimums, on the 1920-wide frame ────────────────────────────────────────
# A phone held upright shows the frame about 390 points wide, so 90px is 18-point type and
# 42px is 8.5. MEASURED 28 Dec 2026 on 34 real cards: every card Jodie passed on EP70/EP71 has
# its main numbers at 92px or more and 19% or less of the frame empty in one piece; the ones
# she sent back had 78 or 88px, or 29 to 34% empty. The limits sit in the space between.
MAIN_NUMBER_PX = 90
ANY_NUMBER_PX = 42
EMPTY_SHARE = 0.22
EMPTY_BAND_PX = 240
MAIN_KEYS = {"show", "note", "value", "figure", "count", "price", "points", "cost", "amount",
             "longest", "usual", "payoff", "pay", "v"}

GAP_WRITING_S = 120               # asked of the card WRITER, from estimates
GAP_MEASURED_S = 150              # asked of the real film; the slack is the estimate's error
WORDS_PER_S = 2.96                # Gordon, EP70 (1134 words / 383s) and EP71 (995 / 335)

LOCKED = ("id", "beat", "cue", "page")


class ReviewStopped(Exception):
    """The look could not be completed. NEVER a pass."""


# ── what the board says while it happens ─────────────────────────────────────────────────
_local = threading.local()


def set_label_hook(fn=None) -> None:
    _local.say = fn


def _say(text: str) -> None:
    print(f"    {text}", flush=True)
    set_label(text)


def set_label(text: str) -> None:
    """The board's sentence for this step; an empty one gives it back its own name."""
    fn = getattr(_local, "say", None)
    if fn:
        try:
            fn(text)
        except Exception:                                              # noqa: BLE001
            pass                      # a label is never worth failing a build over


def card_name(card: dict) -> str:
    n = re.sub(r"\D", "", str(card.get("id") or "")) or str(card.get("id"))
    head = card.get("headline_display") or card.get("headline") or ""
    return f"card {n}" + (f" (“{head}”)" if head else "")


# ── 1. the measured half ─────────────────────────────────────────────────────────────────
_TEXT_JS = """()=>{const out=[],w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
while(w.nextNode()){const n=w.currentNode,t=n.textContent.trim();if(!t)continue;
const e=n.parentElement;if(['SCRIPT','STYLE'].includes(e.tagName))continue;
const cs=getComputedStyle(e);let o=1;for(let x=e;x;x=x.parentElement)o*=+getComputedStyle(x).opacity;
if(o<.05||cs.visibility==='hidden')continue;
const r=document.createRange();r.selectNodeContents(n);const b=r.getBoundingClientRect();
if(!b.width)continue;let k=1;
if(e.ownerSVGElement){const m=e.getScreenCTM();k=Math.hypot(m.a,m.b)}
else if(e.offsetHeight){k=e.getBoundingClientRect().height/e.offsetHeight}
const ys=new Set([...r.getClientRects()].map(q=>Math.round(q.y/8)));
out.push({t:t,px:Math.round(parseFloat(cs.fontSize)*k),lines:ys.size})}return out}"""


def main_numbers(content) -> set[str]:
    out = set()

    def walk(o, key=None):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, k)
        elif isinstance(o, list):
            for v in o:
                walk(v, key)
        elif o is not None and key in MAIN_KEYS and re.search(r"\d", str(o)):
            out.add(_flat(o))
    walk(content or {})
    return out


def _flat(s) -> str:
    return " ".join(str(s).split()).lower()


def text_faults(card: dict, texts: list[dict]) -> list[str]:
    mains, eyebrow, out = main_numbers(card.get("content")), _flat(card.get("eyebrow") or "\0"), []
    for t in texts:
        flat = _flat(t["t"])
        if flat == eyebrow and t["lines"] > 1:
            out.append(f"the small line at the top wraps onto {t['lines']} lines")
        if not re.search(r"\d", t["t"]):
            continue
        need = MAIN_NUMBER_PX if flat in mains else ANY_NUMBER_PX
        if t["px"] < need:
            what = "main number" if flat in mains else "number"
            out.append(f"the {what} in “{t['t']}” is {t['px']}px tall type; the smallest "
                       f"allowed for it is {need}px, or it cannot be read easily on a phone")
    return out


def empty_faults(img) -> list[str]:
    """No big empty area: the largest empty rectangle, and the tallest empty band."""
    import numpy as np
    from PIL import Image
    a = np.asarray(img.convert("RGB").resize((480, 270), Image.BOX)).astype(int)
    ink = abs(a - np.median(a.reshape(-1, 3), 0)).max(2) > 14
    ys = np.where(ink.any(1))[0]
    if not len(ys):
        return ["the card is blank"]
    band = run = 0
    for y in range(ys[0], ys[-1] + 1):
        run = 0 if ink[y].any() else run + 1
        band = max(band, run)
    best, h = 0, np.zeros(481, int)
    for y in range(12, 258):                       # inside the frame's own margin
        h[:480] = np.where(ink[y], 0, h[:480] + 1)
        st = []
        for x in range(12, 469):
            c, p = (h[x] if x < 468 else 0), x
            while st and st[-1][1] >= c:
                p, q = st.pop()
                best = max(best, q * (x - p))
            st.append((p, c))
    share = best / (480 * 270)
    if share > EMPTY_SHARE or band * 4 > EMPTY_BAND_PX:
        return [f"there is a big empty area: one empty block takes up {share:.0%} of the frame "
                f"and an empty band {band * 4}px tall runs across it (the most allowed is "
                f"{EMPTY_SHARE:.0%} and {EMPTY_BAND_PX}px). Make the picture bigger so it "
                "fills the frame"]
    return []


def measure(d: Path, epj: dict) -> dict[str, list[str]]:
    """{card id: [faults]} for every content card, at its finished frame."""
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from PIL import Image
    from playwright.sync_api import sync_playwright

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    export, out = d / "overlay/export", {}
    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(export)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            br = p.chromium.launch(args=["--force-device-scale-factor=1"])
            pg = br.new_page(viewport={"width": 1920, "height": 1080})
            for c in stills_review.content_cards(epj):
                pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/{c['page']}?paused=1")
                pg.wait_for_function("window.ppDuration !== undefined")
                pg.evaluate("document.fonts.ready.then(() => 1)")
                pg.evaluate("window.ppSeek(window.ppDuration)")
                still = d / stills_review.STILLS / f"{Path(c['page']).stem}.png"
                out[c["id"]] = (text_faults(c, pg.evaluate(_TEXT_JS))
                                + empty_faults(Image.open(still)))
            br.close()
    finally:
        srv.shutdown()
        srv.server_close()
    return out


# ── the set: gaps and overlaps ───────────────────────────────────────────────────────────
def _norm(s) -> list[str]:
    return re.findall(r"[a-z0-9]+", str(s or "").lower().replace("'", "").replace("’", ""))


def windows(d: Path, epj: dict) -> tuple[dict, bool, float]:
    """({name: (start, end)}, measured?, end of speech). Measured once Gordon's video is in."""
    sys.path.insert(0, str(HERE.parent / ".claude/skills/pp-episode-production/scripts"))
    import card_hold
    build, cards = epj.get("build") or {}, stills_review.content_cards(epj)
    leads = build.get("leads") or {}
    smap = d / "renders/shot-map.json"
    measured = (smap.is_file() and (d / "renders/aligned.srt").is_file()
                and all(c["id"] in leads for c in cards))
    start, end, t = {}, {}, 0.0
    if measured:
        for s in json.loads(smap.read_text(encoding="utf-8")):
            start[s["shot"]], end[s["shot"]] = s["start"], s["end"]
    else:
        for b in epj.get("beats") or []:
            start[b["n"]] = t
            t += len(str(b.get("line") or "").split()) / WORDS_PER_S
            end[b["n"]] = t
    last, out = max(end.values(), default=0.0), {}
    lines = {b["n"]: _norm(b.get("line")) for b in epj.get("beats") or []}
    for c in cards:
        if measured:
            lead = float(leads[c["id"]])
        else:
            cue, line = _norm(c.get("cue")), lines.get(c.get("beat"), [])
            at = next((i for i in range(len(line)) if cue and line[i:i + len(cue)] == cue), 0)
            lead = at / WORDS_PER_S + 3.0 + float((build.get("lead_extra") or {}).get(c["id"], 0))
        s0 = start.get(c.get("beat"), 0.0) + lead
        # Once timed, the film holds a card for exactly build.holds (EP70 C8: 10.0s, where
        # the reading-time estimate said 12.1 and invented an overlap with the next clip).
        held = (build.get("holds") or {}).get(c["id"]) if measured else None
        out[c["id"]] = (s0, s0 + float(held or card_hold.hold_for(c, build)))
    out["END"] = (start.get(build.get("endcard_beat"), last), last)
    mid = build.get("midroll") or {}
    if mid.get("composite"):
        at = mid.get("at") if measured else start.get(mid.get("beat"), 0.0) + 1.0
        if at is not None:
            out["MIDROLL"] = (float(at), float(at) + float(mid.get("dur") or 13.0))
    if measured:
        # The same two numbers the film uses (assemble_episode.passA): a clip starts 1.0s into
        # its paragraph unless told otherwise, and holds build.broll_dur, 5s by default.
        for i, b in enumerate(epj.get("broll") or []):
            s0 = start.get(b.get("beat"), 0.0) + float(
                (build.get("broll_offsets") or {}).get(b["target"], 1.0))
            out[f"CLIP {i + 1}"] = (s0, s0 + float(build.get("broll_dur") or 5))
        early = build.get("early_cta") or {}
        if early.get("at") is not None:
            out["EARLY"] = (float(early["at"]), float(early["at"]) + float(early.get("dur") or 2))
    return out, measured, last


def _clock(s: float) -> str:
    return f"{int(s) // 60}:{int(s) % 60:02d}"


def gap_faults(d: Path, epj: dict, limit: float) -> list[str]:
    w, measured, _ = windows(d, epj)
    cards = sorted((v, k) for k, v in w.items() if not k.startswith(("CLIP", "MIDROLL", "EARLY")))
    out, prev, name = [], 0.0, "the title"
    for (s, e), k in cards:
        if s - prev > limit:
            out.append(f"there is no card for {_clock(s - prev)} between {name} and "
                       f"{'the end card' if k == 'END' else k} ({_clock(prev)} to {_clock(s)}"
                       f"{'' if measured else ', estimated from the word count'}). The most "
                       f"allowed is about two minutes")
        prev, name = max(prev, e), k
    return out


def overlap_faults(d: Path, epj: dict) -> list[str]:
    """Measured times only: an estimate is several seconds out and would invent overlaps."""
    w, measured, _ = windows(d, epj)
    if not measured:
        return []
    cards = [c["id"] for c in stills_review.content_cards(epj)]
    out = []
    for i, a in enumerate(cards):
        for b in cards[i + 1:] + [k for k in w if k not in cards]:
            o = min(w[a][1], w[b][1]) - max(w[a][0], w[b][0])
            if o > 0.3:                       # one fade: they hand over, not overlap
                other = {"MIDROLL": "the like and subscribe graphic", "END": "the end card",
                         "EARLY": "the early e-book card"}.get(
                    b, "a racing or scene clip" if b.startswith("CLIP") else b)
                out.append(f"{a} and {other} are on screen together for {o:.1f} seconds")
    return out


# ── 2 and 3. the two looks ───────────────────────────────────────────────────────────────
_CHECKLIST = (
    "Fail a card ONLY for one of these. A matter of taste is not a fault, and a card with "
    "nothing on this list wrong with it passes:\n"
    "  - with the sound off a viewer could not tell what it is showing, or would take away "
    "something different from what the script means. The first look is the evidence: where that "
    "reader took the right meaning from the card, how it is worded is not a fault\n"
    "  - a number or label is wrong, or does not say what it is a number OF. A person's or a "
    "publication's name is not a fault when the script has said who they are by then\n"
    "  - a bar, tile, marker or label is not where its own value puts it: a number sitting at "
    "the start of a bar when it belongs at the end, a scale that runs far past its largest "
    "value with nothing in it, bars out of proportion to their numbers. Judge a bar by where it "
    "ENDS on its scale. A number written on the same line as its label, above or beside its bar, "
    "is where it belongs; and a bar within two hundredths of its scale of the right place is "
    "right, because nobody can see the difference\n"
    "  - the picture is small or crowded into one part of the frame with a big empty area, or "
    "its marks are too thin or too small to count or compare on a phone\n"
    "  - a number is hard to read at phone size\n"
    "  - anything is cut off, overlapping, touching the logo, or wrapped badly (a heading or "
    "small top line that drops one or two words onto a second line)\n")


def _commission(place: Path, prompt: str, out: str, what: str, timeout: int) -> dict:
    target = place / out
    com.commission(prompt=prompt + "\n\n" + com.verdict_instructions(), place=place, what=what,
                   find_artefact=lambda: target if target.is_file() else None,
                   budget_usd=float(os.environ.get("ENGINE_CARD_REVIEW_BUDGET_USD", "8")),
                   timeout=timeout, sealed=True,
                   model=os.environ.get("ENGINE_CARD_REVIEW_MODEL") or None)
    return json.loads(target.read_text(encoding="utf-8"))


def _workdir(tag: str) -> Path:
    return Path(tempfile.mkdtemp(prefix=f"card-{tag}-"))


def cold_read(stills: list[Path], run=_commission) -> list[dict]:
    place = _workdir("look")
    names = []
    for i, s in enumerate(stills, 1):
        names.append(f"picture-{i:02d}.png")
        shutil.copyfile(s, place / names[-1])
    got = run(place, (
        "You are looking at finished graphics from a video about horse racing. A viewer sees "
        "each one full screen for about ten seconds, most often on a phone, and may have the "
        "sound off. You know nothing else about them and you are not meant to: only the "
        "pictures are here.\n\n"
        f"READ each of these {len(names)} pictures in this folder, one at a time: "
        f"{', '.join(names)}\n\n"
        "For each, write down what it tells you with no help: what is being shown, what each "
        "number counts, and the one point a viewer would take away. If you cannot tell, say "
        "that; do not guess kindly. Then look at how it is drawn: where each bar, tile and "
        "label sits against its number, how much of the frame is used, whether anything is "
        "small, thin, cut off, overlapping or badly wrapped. Write exactly what you see.\n\n"
        "WRITE read.json: a JSON list with one object per picture, in order:\n"
        '  {"picture": "picture-01.png", "says": "one plain sentence", "numbers": '
        '[{"number": "26.5%", "of": "what it counts, or unclear"}], "drawing": ["each thing '
        'about how it is drawn that a viewer would trip over; an empty list if nothing"]}'),
        "read.json", "a first look at the cards", LOOK_TIMEOUT_S)
    if not isinstance(got, list) or [g.get("picture") for g in got if isinstance(g, dict)] != names \
            or not all(len(str(g.get("says") or "").split()) >= 3 for g in got):
        raise ReviewStopped("the first look did not come back with an answer for every card")
    shutil.rmtree(place, ignore_errors=True)
    return got


def _brief(epj: dict, card: dict, name: str) -> dict:
    beats = epj.get("beats") or []
    i = next((i for i, b in enumerate(beats) if b["n"] == card.get("beat")), 0)
    return {"picture": name, "id": card["id"],
            "what_gordon_says_as_it_appears": card.get("cue"),
            "that_paragraph_of_the_script": beats[i].get("line") if beats else "",
            "what_the_card_is_for": card.get("detail"),
            "article_sentences_its_numbers_come_from": card.get("trace") or {}}


def compare(epj: dict, cards: list[dict], stills: list[Path], read: list[dict],
            script: str, article: str, run=_commission) -> dict[str, dict]:
    place = _workdir("compare")
    names = [r["picture"] for r in read]
    for s, n in zip(stills, names):
        shutil.copyfile(s, place / n)
    (place / "first-look.json").write_text(json.dumps(read, ensure_ascii=False, indent=2), "utf-8")
    (place / "cards.json").write_text(json.dumps(
        [_brief(epj, c, n) for c, n in zip(cards, names)], ensure_ascii=False, indent=2), "utf-8")
    (place / "script.txt").write_text(script, "utf-8")
    (place / "article.md").write_text(article, "utf-8")
    got = run(place, (
        "You are checking the graphics for a Practical Punting video before the film is made. "
        "You did not make them. If a wrong or unreadable one gets past you it goes in the film: "
        "nobody looks after you.\n\nIn this folder:\n"
        f"  - {', '.join(names)}: the finished graphics. LOOK at every one yourself.\n"
        "  - first-look.json: what somebody who saw ONLY the pictures took from each one\n"
        "  - cards.json: what each is for and the words Gordon is saying as it appears\n"
        "  - script.txt: the approved script. article.md: the article it comes from. Both are "
        "right by definition; never fault a card for agreeing with them.\n\n"
        "For each graphic: compare the first look with what the script means there. Where the "
        "first reader misread it or could not tell, the card has a fault, however clear it is "
        "to you now. Check every number and label against the script and the article. Take each "
        "thing under \"drawing\" and check it against the picture yourself: agree or not.\n\n"
        + _CHECKLIST +
        "\nWRITE verdicts.json: a JSON list with one object per graphic, in order:\n"
        '  {"id": "the id from cards.json", "verdict": "pass" or "fail", "says": "what it '
        'tells a viewer with the sound off, one plain sentence", "faults": ["each fault: '
        'exactly what is wrong and where, in plain English; an empty list for a pass"]}'),
        "verdicts.json", "a check of the cards against the script", LOOK_TIMEOUT_S)
    ids = [c["id"] for c in cards]
    if not isinstance(got, list) or [g.get("id") for g in got if isinstance(g, dict)] != ids:
        raise ReviewStopped("the check did not come back with an answer for every card")
    for g in got:
        faults = g.get("faults")
        if g.get("verdict") not in ("pass", "fail") or not isinstance(faults, list) \
                or len(str(g.get("says") or "").split()) < 3 \
                or bool(faults) != (g["verdict"] == "fail"):
            raise ReviewStopped(f"the answer about {g['id']} was not a clear pass or fail")
    shutil.rmtree(place, ignore_errors=True)
    return {g["id"]: g for g in got}


# ── 4. the fix ───────────────────────────────────────────────────────────────────────────
def _figures(o) -> set[str]:
    return {x.replace(",", "").rstrip(".") for x in
            re.findall(r"\d[\d,]*(?:\.\d+)?", json.dumps(o, ensure_ascii=False))}


def _shown(card: dict) -> dict:
    return {k: card.get(k) for k in ("eyebrow", "headline", "headline_display", "content")}


def fix_faults(old: dict, new, faults: list[str], script: str) -> list[str]:
    """What a fix may never do, checked before it touches the episode."""
    if not isinstance(new, dict):
        return ["the card came back in the wrong shape"]
    out = [f"“{k}” was changed; it must stay exactly as it was" for k in LOCKED
           if new.get(k) != old.get(k)]
    if (new.get("headline_display") or "").upper() != (new.get("headline") or "").upper():
        out.append("headline and headline_display do not say the same thing")
    # Every figure on the card stays on the card, unless a fault named it; and a figure that
    # was not there before needs its own article sentence (author_cards then checks the trace).
    named = _figures(faults)
    for f in sorted(_figures(_shown(old)) - _figures(_shown(new)) - named):
        out.append(f"the number {f} was on the card and has gone; a fix may not drop a fact")
    known = _figures(_shown(old)) | _figures(list((new.get("trace") or {}).values()))
    for f in sorted(_figures(_shown(new)) - known):
        out.append(f"the number {f} is new and no article sentence in trace carries it")
    return out


def make_fix(card: dict, still: Path, faults: list[str], history: list[str], script: str,
             article: str, run=_commission) -> dict:
    import providers as pv                                             # noqa: PLC0415
    place = _workdir("fix")
    shutil.copyfile(still, place / "picture.png")
    (place / "card.json").write_text(json.dumps(card, ensure_ascii=False, indent=2), "utf-8")
    (place / "script.txt").write_text(script, "utf-8")
    (place / "article.md").write_text(article, "utf-8")
    sys.path.insert(0, str(HERE.parent / ".claude/skills/pp-episode-production/scripts"))
    import author_cards as ac                                          # noqa: PLC0415
    blocks = place / "layouts"
    shutil.copytree(Path(ac.CARDS_DIR) / "blocks", blocks)
    got = run(place, (
        "One motion graphic in a Practical Punting video did not pass its check. Remake that "
        "ONE graphic so it does.\n\nIn this folder: card.json (how it is defined now), "
        "picture.png (how it looks now, 1920x1080), script.txt, article.md, and layouts/ (every "
        "layout there is; each file starts with its own schema and a note on when to use it, and "
        "its CSS shows how large it draws).\n\nWHAT IS WRONG WITH IT:\n"
        + "".join(f"  - {f}\n" for f in faults)
        + ("\nWHAT WAS ALREADY TRIED AND DID NOT WORK:\n" + "".join(f"  - {h}\n" for h in history)
           if history else "")
        + "\nWrite the corrected definition back to card.json, the whole object.\n"
        "THE RULES. Never change a fact, what a number means, or the words of the script. "
        f"Keep {', '.join(LOCKED)} exactly as they are. Every number now on the card stays on "
        "it unless the list above says it is wrong. Every number needs its article sentence "
        "in trace, word for word, under the key for where it now sits. You MAY choose another "
        "layout (block), and often should: if this layout draws small, no setting will fill the "
        "frame. Change job only if the new layout needs it.\n"
        f"Main numbers must be at least {MAIN_NUMBER_PX}px type and any other number "
        f"{ANY_NUMBER_PX}px, on the 1920-wide frame, and the picture must fill the frame.\n\n"
        + pv._card_vocabulary_note()),
        "card.json", f"a fix for one card", FIX_TIMEOUT_S)
    shutil.rmtree(place, ignore_errors=True)
    return got


# ── the loop ─────────────────────────────────────────────────────────────────────────────
class Tools:
    """Everything outside this file, in one place, so the tests can stand in for it."""

    def __init__(self, provider, ep, d: Path):
        self.pv, self.ep, self.d = provider, ep, d

    def epj(self):
        return json.loads((self.d / "docs/episode.json").read_text(encoding="utf-8"))

    def texts(self) -> tuple[str, str]:
        sys.path.insert(0, str(HERE.parent / ".claude/skills/pp-episode-production/scripts"))
        import author_cards as ac                                      # noqa: PLC0415
        return ((self.d / "docs/spoken-words.txt").read_text(encoding="utf-8-sig"),
                ac.source_article_raw(self.epj(), str(self.d / "docs")))

    def stills_and_sizes(self) -> dict[str, list[str]]:
        import providers as pv                                         # noqa: PLC0415
        with pv.heavy_turn(self.ep, "card stills"):
            self.pv.run([sys.executable, HERE / "stills_review.py", "make", self.d],
                        cwd=self.d, timeout=600)
            self.pv.run([sys.executable, HERE / "card_review.py", "measure", self.d],
                        cwd=self.d, timeout=600)
        return json.loads((self.d / LOG / "measured.json").read_text(encoding="utf-8"))

    def definition_faults(self) -> list[str]:
        """What the studio's own pre-flight says about the definitions as they stand."""
        import subprocess
        tmp = self.d / LOG / "article-for-the-check.md"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(self.texts()[1], encoding="utf-8")
        r = subprocess.run([sys.executable, str(HERE / "preflight_cards.py"),
                            str(self.d / "docs/episode.json"),
                            str(self.d / "docs/spoken-words.txt"), str(tmp)],
                           capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        if not r.returncode:
            return []
        out = r.stdout + r.stderr
        return re.findall(r"^  x (.+)$", out, re.M) or [out.strip()[-1200:]]

    def definition_gates(self, known=()) -> list[str]:
        """The gates every card's definition passes before a page is written. `known` is what
        was already said BEFORE the fix: a fix answers for what it breaks and nothing else.
        (28 Dec 2026: three good fixes were refused over the episode's title.)"""
        import providers as pv                                         # noqa: PLC0415
        new = [f for f in self.definition_faults() if f not in known]
        if new:
            return new
        try:
            pv.author_missing_cards(self.d)
        except pv.EngineFlag as f:
            return [str(f)[-1200:]]
        return []

    def page_gates(self) -> list[str]:
        """The same fit and collision checks every page passes (needs a browser)."""
        import providers as pv                                         # noqa: PLC0415
        try:
            with pv.heavy_turn(self.ep, "card check"):
                pv.autofit_cards(self.d)
                self.pv.py("card_check.py", self.d / "overlay/export", cwd=self.d, timeout=600)
        except (pv.EngineFlag, RuntimeError) as e:
            return [getattr(e, "measured", "") or str(e)[-4000:]]
        return []

    cold_read = staticmethod(cold_read)
    compare = staticmethod(compare)
    make_fix = staticmethod(make_fix)


def _write_epj(d: Path, epj: dict) -> None:
    p = d / "docs/episode.json"
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(epj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def _log(d: Path, entry: dict) -> None:
    """What was seen, what was wrong and what was changed — kept with the episode."""
    f = d / LOG / "log.jsonl"
    f.parent.mkdir(parents=True, exist_ok=True)
    entry["at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    with open(f, "a", encoding="utf-8") as h:
        h.write(json.dumps(entry, ensure_ascii=False) + "\n")


def look(d: Path, tools, epj: dict, ids: list[str]) -> dict[str, dict]:
    """One complete look at `ids`. {id: {verdict, says, faults}}. Records nothing."""
    cards = [c for c in stills_review.content_cards(epj) if c["id"] in ids]
    stills = [d / stills_review.STILLS / f"{Path(c['page']).stem}.png" for c in cards]
    sizes = tools.stills_and_sizes()
    missing = [c["id"] for c, s in zip(cards, stills) if not s.is_file() or c["id"] not in sizes]
    if missing or not cards:
        raise ReviewStopped(f"no picture or measurement of {', '.join(missing) or 'any card'}")
    script, article = tools.texts()
    read = tools.cold_read(stills)
    out = tools.compare(epj, cards, stills, read, script, article)
    if set(out) != set(ids):
        raise ReviewStopped("the check did not cover every card")
    for cid, r in zip([c["id"] for c in cards], read):
        v = out[cid]
        if sizes[cid]:
            v["verdict"], v["faults"] = "fail", list(sizes[cid]) + list(v["faults"])
        _log(d, {"card": cid, "first_look": r, "measured": sizes[cid], **v})
    return out


def _look_twice(d, tools, epj, ids):
    """One retry for a look that CRASHED (never for one that failed a card)."""
    try:
        return look(d, tools, epj, ids)
    except (ReviewStopped, com.CommissionHalt, OSError, ValueError, KeyError, RuntimeError) as e:
        print(f"    the card check did not finish ({com._safe(e)}) — trying it once more", flush=True)
    try:
        return look(d, tools, epj, ids)
    except (ReviewStopped, com.CommissionHalt, OSError, ValueError, KeyError, RuntimeError) as e:
        raise ReviewStopped(str(e)) from e


def run(d: Path, tools, owed) -> dict:
    """Look, fix, look again, until every card has passed. Returns {passed, fixed}.

    `owed()` -> the ids still without a pass of the page as it is now (stills_review's own
    fingerprints), so a card that has passed is not looked at twice and a changed one always is.
    Raises CardsNotRight after MAX_TRIES, ReviewStopped if the look itself cannot be done.
    """
    t0, tries, history, fixed = time.monotonic(), {}, {}, set()
    while True:
        ids = owed()
        if not ids:
            return {"fixed": sorted(fixed)}
        if time.monotonic() - t0 > DEADLINE_S:
            raise ReviewStopped("it ran past its time limit")
        _say("Checking the cards" if not fixed else
             f"Checking the remade card{'s' if len(ids) > 1 else ''}")
        epj = tools.epj()
        res = _look_twice(d, tools, epj, ids)
        for cid in ids:
            stills_review.record(d, epj, cid, res[cid]["verdict"],
                                 res[cid]["says"] if res[cid]["verdict"] == "pass"
                                 else "; ".join(res[cid]["faults"]))
        bad = [c for c in stills_review.content_cards(epj)
               if c["id"] in ids and res[c["id"]]["verdict"] == "fail"]
        for c in bad:
            print(f"    {c['id']} did not pass: " + com._safe("; ".join(res[c["id"]]["faults"])),
                  flush=True)
        stuck = [c for c in bad if tries.get(c["id"], 0) >= MAX_TRIES]
        if stuck:
            raise CardsNotRight([(c, res[c["id"]]["faults"]) for c in stuck])
        if bad:
            _fix_round(d, tools, bad, {c["id"]: res[c["id"]]["faults"] for c in bad},
                       tries, history, fixed)


class CardsNotRight(Exception):
    def __init__(self, cards):
        super().__init__(", ".join(c["id"] for c, _ in cards))
        self.cards = cards


def _page_no(line: str) -> str | None:
    m = re.search(r"✗.*?-c0*(\d+)-", line, re.I)
    return m and f"C{m.group(1)}"


def named_in(why: list[str]) -> set[str]:
    """The cards a page check says failed: its ✗ lines, never a page it merely mentions."""
    return {n for w in why for n in map(_page_no, w.splitlines()) if n}


def about(cid: str, report: str) -> str:
    """The part of the page check's report that is about this card."""
    out, on = [], False
    for ln in report.splitlines():
        if re.search(r"-c\d+-.*html|^\s*(AUTOFIT|card check|CARD CHECK)", ln):
            on = _page_no(ln) == cid
        if on:
            out.append(ln.strip())
    return " ".join(out)[:1500] or report[-1200:]


def _fix_round(d, tools, bad, faults, tries, history, fixed) -> None:
    script, article = tools.texts()
    for c in bad:
        tries[c["id"]] = tries.get(c["id"], 0) + 1
    if len(bad) == 1:
        _say(f"Fixing {card_name(bad[0]).split(' (')[0]}, try {tries[bad[0]['id']]} of {MAX_TRIES}")
    else:
        nums = [re.sub(r"\D", "", c["id"]) for c in bad]
        _say(f"Fixing cards {', '.join(nums[:-1])} and {nums[-1]}, try "
             f"{max(tries[c['id']] for c in bad)} of {MAX_TRIES}")

    def one(c):
        still = d / stills_review.STILLS / f"{Path(c['page']).stem}.png"
        try:
            return tools.make_fix(c, still, faults[c["id"]], history.get(c["id"], []),
                                  script, article)
        except (com.CommissionHalt, OSError, ValueError) as e:
            return e
    with cf.ThreadPoolExecutor(2) as ex:                # writers_at_once caps it again
        made = list(ex.map(one, bad))
    applied, known = [], tools.definition_faults()
    for old, new in zip(bad, made):
        cid, hist = old["id"], history.setdefault(old["id"], [])
        if isinstance(new, Exception):
            hist.append("the last attempt did not finish")
            continue
        why = fix_faults(old, new, faults[cid], script)
        if not why:
            before = tools.epj()
            after = copy.deepcopy(before)
            after["cards"] = [new if c["id"] == cid else c for c in after["cards"]]
            _keep_original(d)
            _write_epj(d, after)
            why = tools.definition_gates(known)
            if why:
                _write_epj(d, before)
                tools.definition_gates(known)               # put the old page back
        if why:
            hist.append("refused by the studio's own checks: " + "; ".join(why))
            print(f"    the fix for {cid} was refused: {com._safe(why[0])[:300]}", flush=True)
            continue
        applied.append((old, new))
        hist.append(f"layout “{new.get('block')}”, which was looked at again and still had "
                    "the faults listed above")
        _log(d, {"card": cid, "fix": tries[cid], "from": old, "to": new})
    # 🔴 ONLY THE CARD THE PAGE CHECK NAMES GOES BACK. (28 Dec 2026.) One new layout that did
    # not fit used to put back every card of its round, so two good fixes were thrown away
    # three times running and the cards measured exactly the same after each "fix".
    while applied:
        why = tools.page_gates()
        if not why:
            break
        named = named_in(why)
        back = [o for o, _ in applied if o["id"] in named] or [o for o, _ in applied]
        epj, was = tools.epj(), {o["id"]: o for o in back}
        epj["cards"] = [was.get(c["id"], c) for c in epj["cards"]]
        _write_epj(d, epj)
        tools.definition_gates(known)
        for o in back:
            history[o["id"]][-1] = "refused by the page check: " + "; ".join(about(o["id"], w) for w in why)
            print(f"    the fix for {o['id']} was refused by the page check", flush=True)
        applied = [(o, n) for o, n in applied if o["id"] not in was]
        if not applied:
            tools.page_gates()
    fixed.update(o["id"] for o, _ in applied)


def _keep_original(d: Path) -> None:
    b = d / LOG / "episode-before-first-fix.json"
    if not b.exists():
        b.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(d / "docs/episode.json", b)


# ── the words Jodie reads ────────────────────────────────────────────────────────────────
def not_right_text(e: CardsNotRight) -> str:
    lines = []
    for c, faults in e.cards:
        lines.append(f"{card_name(c)[0].upper()}{card_name(c)[1:]}: " + "; ".join(faults) + ".")
    one = len(e.cards) == 1
    return (f"{'One card is' if one else f'{len(e.cards)} cards are'} still not right after "
            f"{MAX_TRIES} tries at fixing {'it' if one else 'them'}. No film has been made with "
            f"{'it' if one else 'them'}.\n" + "\n".join(lines) + "\n"
            f"The one thing to do: ask Claude Code to fix {'this card' if one else 'these cards'}, "
            "then clear this flag. The engine checks the cards again by itself.")


STOPPED_TEXT = (
    "The automatic card check could not finish, twice in a row, so no card has been passed and "
    "no film has been made.\n"
    "The one thing to do: clear this flag to try the check again. If it comes back, tell Claude "
    "Code.")


# ── by hand ──────────────────────────────────────────────────────────────────────────────
class HandTools(Tools):
    """For a copy in a test folder: no board row, the same machine turn."""

    class _P:
        @staticmethod
        def run(cmd, cwd=None, timeout=None):
            import subprocess
            r = subprocess.run([str(c) for c in cmd], cwd=cwd, timeout=timeout, text=True,
                               capture_output=True, encoding="utf-8", errors="replace")
            if r.returncode:
                raise RuntimeError((r.stdout + r.stderr)[-1500:])
            return r

        def py(self, script, *a, cwd=None, timeout=None):
            import providers as pv                                     # noqa: PLC0415
            return self.run([sys.executable, pv.SKILL_DIR / "scripts" / script, *a], cwd, timeout)

    def __init__(self, d: Path):
        super().__init__(self._P(), {"id": f"by-hand-{d.name}", "ep_number": 0}, d)


def main(argv: list[str]) -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    if len(argv) != 2 or argv[0] not in ("measure", "review"):
        print(__doc__)
        return 2
    d = Path(argv[1]).resolve()
    epj = json.loads((d / "docs/episode.json").read_text(encoding="utf-8"))
    if argv[0] == "measure":
        got = measure(d, epj)
        f = d / LOG / "measured.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(got, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for k, v in got.items():
            print(f"  {k}: " + ("; ".join(v) or "ok"))
        return 0
    res = look(d, HandTools(d), epj, [c["id"] for c in stills_review.content_cards(epj)])
    (d / LOG / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), "utf-8")
    for k, v in res.items():
        print(f"{k} {v['verdict'].upper()}: {v['says']}" + "".join(f"\n     - {f}" for f in v["faults"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
