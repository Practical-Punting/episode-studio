"""providers.py — the engine's external hands: real services vs mock.

The orchestrator (engine.py) never talks to tools directly; it calls a Provider.

MockProvider simulates everything (no credits, no network) — the 2a spine
acceptance ran on it. RealProvider drives the ACTUAL local toolchain (the
pp-episode-production skill's scripts: Chromium card renders, ffmpeg passes,
WeasyPrint e-book, QC). Higgsfield gens (b-roll AND the two cover heroes) go
through the Higgsfield CLI; if it's missing, every gen path falls back to an
honest flag. The HeyGen render itself stays a sacred human step — the engine
only names the project and downloads the finished master.

Spend policy (verify-before-spend): a staged asset is NEVER regenerated. The
credit estimate counts only what's actually missing, and every spend is
previewed and capped first.

Fault injection (mock only), via environment variables:
    MOCK_FAIL_STEP=<step>   that step fails EVERY attempt (shows needs_look)
    MOCK_FAIL_ONCE=<step>   that step fails its FIRST attempt (shows retry)
    MOCK_BALANCE=<n>        pretend Higgsfield balance (default 100)
    MOCK_STEP_SECS=<n>      how long each mock action takes (default 1.5)
    MOCK_BROLL_CLIPS=<n>    clips in the mock plan (default 3)
"""
from __future__ import annotations
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path

import broll_prompt_rules                      # the b-roll standing lines (EP24 onward)
import proc_tree
import scene_variety                             # covers and clips that are not samey (A41, A42)
import check_page_images                       # the general "does every <img> resolve"
import downloads_sweep                         # ~/Downloads by NAME, never by recency
import heavy_slot                              # every heavy job takes its turn (23 Nov 2026)
import threading
import render_lock                             # (only for its two exception types)
import stills_review                           # every card looked at, sound off (EP66 on)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- repo + skill locations (the 28 Jul 2026 move) ---------------------------
# CODE IN GITHUB, MEDIA ON DRIVE (Jodie, 28 Jul 2026). The build recipes, their
# assets and the b-roll registry are versioned here; PP_VIDEOS keeps only episode
# media, the Google Docs and .env (TIER 1, never in the repo).
REPO_DIR = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_DIR / ".claude/skills/pp-episode-production"

# --- qc_episode.py integrity gate (26 Jul 2026; git-backed from 28 Jul 2026) -
# qc_episode.py is the checker that judges every finished episode. It once lived
# on Drive outside version control, in TWO copies that had already drifted — the
# spare was missing three hard-fail rules (card word-cue anchoring, b-roll/card
# overlap, midroll visibility). If the wrong one ran, an episode would PASS while
# being judged by weaker rules, and nothing would say so.
#
# It is now in the repo, so the gate compares it against git HEAD rather than a
# checked-in duplicate — see engine/gitgate.py. Checked IMMEDIATELY BEFORE
# shelling out to it. No bypass flag, no environment variable. (Mock mode never
# executes this script — it has its own self_qc — so there is nothing to bypass.)
QC_SCRIPT = "qc_episode.py"
QC_REL = ".claude/skills/pp-episode-production/scripts/qc_episode.py"

# HeyGen's live video endpoints. `GET {this}?limit=` lists, `GET {this}/{id}` is one video.
# v1 (`/v1/video.list`, `/v1/video_status.get`) and `/v2/videos` were RETIRED — they answer
# HTTP 410 GONE. Found on EP65, 23 Dec 2026; see `_heygen_fetch`.
HEYGEN_V3_VIDEOS = "https://api.heygen.com/v3/videos"


_HF_TURN = threading.Lock()
"""ONE HIGGSFIELD CREATE AT A TIME, ACROSS EVERY EPISODE IN THIS ENGINE (23 Nov 2026).
hf_guard records what the SHARED balance moved by around each create, so two episodes
creating at once each see the other's charge (EP57: quoted 88, ledger 113.5/110). The
per-episode 110 ceiling is only true if the creates do not overlap."""


@contextmanager
def heavy_turn(ep, what: str):
    """THIS EPISODE'S TURN ON THE MACHINE for one CPU-heavy job (Jodie, 23 Nov 2026:
    "every heavy step … must take its turn through the same heavy-job lock").

    Wrap ONLY the render itself — never a commission, never a review flag, never a poll.
    A flag raised inside a turn would keep the whole studio's machine waiting on Jodie.
    🔴 And never a tool that takes render_lock itself (repeated_words, the two-way
    masters/words/film-QC tools): the child would wait on its own parent for ever.
    The `with` sits OUTSIDE self.py()/self.run(), so the wait happens before any child
    exists and PASS_TIMEOUT still measures the child alone.
    """
    try:
        with heavy_slot.hold((ep or {}).get("id") or what,
                             f"{ep_folder(ep)} {what}"):
            yield
    except render_lock.LockStale:
        raise EngineFlag(heavy_slot.stale_text(render_lock.read_holder()))
    except render_lock.LockBusy:
        raise EngineFlag(heavy_slot.busy_text(render_lock.read_holder()))


class EngineFlag(Exception):
    """Raise to say: a HUMAN is needed. The engine flags needs_look with this
    message (plain English!) and does not retry — it isn't transient.

    `blockers` is OPTIONAL and carries the raw, machine-shaped lines a checker
    produced — card names, keys, source sentences — where a caller needs the
    faults themselves rather than the prose wrapped round them. The episode.json
    repair loop hands them straight back to the writer.

    🔴 THE TWO ARE NOT INTERCHANGEABLE AND THAT IS THE POINT. str(EngineFlag) is
    what a PERSON reads on the board and must stay plain English with no path, no
    file name and no card id (docs/PP-operator-box-rule.md). `.blockers` is for a
    machine and a run log. Different readers; the same text cannot serve both.
    """

    def __init__(self, message, blockers=()):
        super().__init__(message)
        self.blockers = list(blockers)


class JobFailed(RuntimeError):
    """Higgsfield took the job and could not make the picture. Asking about it again cannot help."""


# --- the capture check (card_guard.py, Jodie 23 Dec 2026, after EP64) ---------------
CAPTURE_MARK = "CAPTURE CHECK FAILED"


def capture_check_flag(err, names=None):
    """The flag for a render the capture check stopped, or None if it was something else.

    The script has ALREADY re-made the card once (her ruling: re-make it once, then stop
    and name it), so this is an EngineFlag — a stop for a person — never a retry.
    The script names the PAGE FILE; a person is shown `names[stem]` instead ("card 1",
    "the thumbnail"), because a file name in the operator's box is the thing
    docs/PP-operator-box-rule.md forbids.
    """
    said = str(err)
    at = said.find(CAPTURE_MARK)
    if at < 0:
        return None
    msg = said[at:].split("\nthe capture check stopped")[0].strip()[:3000]
    # Belt and braces: other shards share stderr, so keep only the message's own lines —
    # never a web-server log line or another worker's chatter (no file names in her box).
    lines = msg.splitlines()
    msg = "\n".join([lines[0]] + [ln for ln in lines[1:] if ln.startswith("  ")])
    head, _, rest = msg.partition("\n")
    m = re.match(rf"{CAPTURE_MARK}: (.+?) came out wrong twice, so it was not kept\.", head)
    if m:
        who = (names or {}).get(m.group(1)) or m.group(1).replace("-", " ")
        head = f"{who[:1].upper()}{who[1:]} came out wrong twice, so it was not kept."
    return EngineFlag(head + (f"\n{rest}" if rest else ""))


def card_names(epj: dict) -> dict:
    """page stem -> what a person calls that card, from episode.json's own cards[]."""
    words = {"TITLE": "the title card", "END": "the end card", "ENDCARD": "the end card",
             "WARRANTY": "the warranty slide"}
    out = {}
    for c in epj.get("cards") or []:
        cid, page = str(c.get("id") or ""), c.get("page")
        if not page:
            continue
        m = re.fullmatch(r"C(\d+)", cid, re.I)
        out[Path(page).stem] = f"card {int(m.group(1))}" if m else words.get(cid.upper(), cid)
    return out


# --- card authoring (1d, 28 Jul 2026) ----------------------------------------
# The engine used to render cards it never authored, so an episode with no card
# pages halted with "Zero card HTML pages existed — stage them, then clear this
# flag": a message that asks a browser operator to write HTML. That halt is gone.
# Missing pages are now AUTHORED from the template library; missing DATA still
# halts, which is correct — a halt over an unwritten figure is a halt a human
# should clear.
#
# Never overwrite. author_cards.py refuses to touch a page that does not carry
# its generated marker, and the furniture below is copied only when absent, so a
# hand-fixed page survives every subsequent run.
CARD_DEPS = (                       # what an authored page needs beside it
    ("assets/pp-anim.js", "pp-anim.js"),
    ("assets/assets/logo.png", "assets/logo.png"),
)
STANDING_CARDS = (                  # design §4 Layer 3 — copied, never authored
    ("assets/warranty-slide.html", "warranty-slide.html"),
    ("assets/end-card-template.html", "end-card-template.html"),
    # THE MIDROLL CHIP, ADDED 3 AUG 2026 — the third standing asset with no stager.
    # It is byte-identical every episode, exactly like the two above, and nothing
    # rendered it: EP14 halted at pass B on `build.midroll.clip names
    # 'midroll-lowerthird.mp4' but that file is not in overlay/clips`. Staged here,
    # render_cards_batch picks it up with everything else in overlay/export — so this
    # needs no new render step, only the page put where the batch can see it.
    # The title-card hero, the thumbnail hero and this were all found by breaking.
    ("assets/midroll-lowerthird.html", "midroll-lowerthird.html"),
)


def assert_standing_assets() -> str:
    """EVERY standing asset must EXIST, checked at the head of the build.

    🔴 THE HALF OF BUNDLE A THAT DID NOT LAND, AND IT IS FAULT #1 IN CLAUDE.md:
    assert the artefact, not the thing that reports on it. `stage_card_furniture`
    skipped a missing SOURCE silently (`if dst.exists() or not src.is_file(): continue`)
    and the episode carried on — so a standing asset that was not there was found at
    PASS B, hundreds of credits and an hour of ffmpeg later. That is exactly how EP14
    lost its midroll chip.

    THE TITLE-CARD HERO, THE THUMBNAIL HERO AND THE MIDROLL CHIP WERE EACH FOUND BY
    BREAKING, ON THREE SEPARATE EPISODES. They are identical on every episode and their
    absence is knowable before a single credit is spent, so it is checked here, once,
    up front — not discovered one at a time in anger.

    Raises EngineFlag naming every missing file. Returns a one-line all-clear.
    """
    missing = []
    for src_rel, _dst_rel in (*CARD_DEPS, *STANDING_CARDS):
        if not (SKILL_DIR / src_rel).is_file():
            missing.append(str(SKILL_DIR / src_rel))
    if missing:
        raise EngineFlag(
            "A STANDING ASSET IS MISSING FROM THE SKILL, so this build would fail later "
            "and further along than it needs to. These files are identical on every "
            "episode and are copied, never authored:\n"
            + "\n".join(f"      {m}" for m in missing)
            + "\n    Restore them from git — the skill lives in the repo — then clear "
              "this flag. Checked here rather than at Pass B because that is where the "
              "midroll chip was found on EP14, after the whole render had been paid for.")
    return f"standing assets: {len(CARD_DEPS) + len(STANDING_CARDS)} present"


def assert_page_images(export: Path) -> str:
    """EVERY IMAGE EVERY PAGE ASKS FOR MUST EXIST — checked before anything renders.

    The complement of assert_standing_assets(): that one knows a LIST of files and
    checks they are present; this one knows NOTHING and asks each page what it needs.
    A list only ever covers what somebody thought of, which is why EP15's end card got
    through — `ebook-cover.png` was on no list.

    *EP15, 4 Aug 2026:* a correct quarantine removed nine artefacts composed from a
    rejected cover hero, two were never put back, and the end card rendered a grey
    rectangle carrying the browser's ALT TEXT — "The Practical Punting Guide — Killer
    Strategies for the Trifecta", not even that episode's title. The e-book's cover
    page came out blank white from the same hole. `card_check` measures collisions,
    not whether an <img> resolves; `self_qc` returned an honest PASS and reported the
    end card "visible (luma 33)", **because a grey box has a luma.**
    """
    broken = check_page_images.scan_dir(export)
    if broken:
        lines = []
        for page, bad in broken.items():
            for ref, _resolved in bad:
                lines.append(f"      {page.name}  wants  {ref}")
        raise EngineFlag(
            f"{len(lines)} image(s) that pages need are not in the export folder:\n"
            + "\n".join(lines)
            + "\n    A page that cannot find its image does not fail — it draws a grey "
              "box with the image's description written across it, and every later "
              "check still passes because the box has a size and a brightness. Put the "
              "files back, then clear this flag. Retrying without them will not help.")
    n = len(list(export.glob("*.html")))
    return f"page images: {n} page(s), every image they reference is present"


def stage_card_furniture(export: Path) -> list[str]:
    """Copy the standing pages and the assets an authored card needs.

    Returns what it added. Existing files are left exactly as they are — this is
    the same find-or-build policy the rest of RealProvider uses.

    A missing SOURCE is still skipped here, but it can no longer be a surprise:
    assert_standing_assets() has already halted the build if one is absent.
    """
    added = []
    for src_rel, dst_rel in (*CARD_DEPS, *STANDING_CARDS):
        src, dst = SKILL_DIR / src_rel, export / dst_rel
        if dst.exists() or not src.is_file():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        added.append(dst_rel)
    return added


def assert_bespoke_pages_are_sound(ep, provider, ep_dir: Path, export: Path) -> str:
    """Run the words-and-figures gate over every page a HUMAN wrote. Raises EngineFlag.

    🔴 EP27, 16 Aug 2026. C15's "50.0" reached a rendered frame and only a person's
    eye caught it. The collision half of that is card_check's job and card_check was
    always looking (it is given the whole export directory); what NOTHING looked at
    is whether the words and figures on a hand-authored page came from anywhere real.
    On a generated card `assert_no_invented_text` makes a made-up figure structurally
    impossible. On a bespoke page it is one keystroke.

    THE STANDING FURNITURE IS NOT ASKED THIS QUESTION, and it must not be: the
    warranty slide is verbatim standing text that appears in no article, so grading
    it against the capture would fail every episode for ever. Which pages those are
    is derived by pipeline_authors_page, one source of truth with the ask at
    audit_inputs.
    """
    # ⚠️ THE PATH INSERT IS NOT DECORATION — it is fault #4 in this repo's own list.
    # engine/ is on sys.path when the engine runs; the SKILL's scripts are not, and
    # every other skill-script import in this file inserts it first. Without it this
    # function raises ModuleNotFoundError at cards_render, on the real build, while
    # passing every test — because a test that imports bespoke_gate itself has already
    # put the folder on the path. That is EP15's NameError exactly: a call site proved
    # by a suite that set up the very thing the engine does not.
    # Pinned by test_bespoke_gates' clean-interpreter case, which calls this function
    # in a subprocess that imports nothing but providers — and which was MEASURED
    # failing with this line removed, not assumed to cover it.
    sys.path.insert(0, str(SKILL_DIR / "scripts"))
    import bespoke_gate as bg
    # Callers pass Paths; a string is a perfectly reasonable thing to hand a function
    # that takes a folder, and `str / str` is a TypeError three lines later rather than
    # anything a person could read. Coerced once, here.
    ep_dir, export = Path(ep_dir), Path(export)
    epj = provider.epjson(ep)
    mine = bg.needs_a_human(epj.get("cards") or [], pipeline_authors_page)
    if not mine:
        return "bespoke pages: none — every card in this episode is generated"
    cap = None
    rel = None
    try:
        import preflight_cards as _pc
        rel = _pc.capture_rel(epj)
        for base in (provider.pp, ep_dir):
            p = Path(base) / (rel or "")
            if rel and p.is_file():
                cap = p.read_text(encoding="utf-8")
                break
    except Exception:                                            # noqa: BLE001
        cap = None
    frame = ""
    fp = SKILL_DIR / "assets/cards/frame-fullscreen.html"
    if fp.is_file():
        frame = fp.read_text(encoding="utf-8")

    problems, checked = [], []
    for c in mine:
        page = export / str(c.get("page") or "")
        if not page.is_file():
            problems.append(
                f"{c.get('id', '?')}: {c.get('page', '?')} is marked block:\"bespoke\" "
                f"and is not on disk, so there is nothing to render and nothing to "
                f"check. It should have been asked for at the head of the build.")
            continue
        checked.append(c.get("id", "?"))
        problems += bg.page_faults(c, page.read_text(encoding="utf-8"), cap, frame)
    if problems:
        raise EngineFlag(
            "A hand-authored card page says something that is not in the source "
            "article. A block:\"bespoke\" page is skipped by every gate that protects "
            "a generated card, so this is the only check standing between it and the "
            "screen.\n" + "\n".join(f"  - {p}" for p in problems))
    return (f"bespoke pages: {len(checked)} hand-authored page(s) checked against the "
            f"capture ({', '.join(checked)}) — every figure and every word accounted for")


def pipeline_authors_page(card) -> bool:
    """Does some step of the BUILD produce this `block:"bespoke"` page?

    🔴 TITLE, END AND WARRANTY ARE ALL block:"bespoke" ON EVERY EPISODE EVER BUILT.
    They are standing furniture — two are copied by stage_card_furniture and the
    title is authored by author_title_card — and a "these pages need a human"
    guard that listed them would fire on every episode, for ever. That is the
    guard-somebody-switches-off failure, and it is the reason this function exists
    rather than a list of ids somewhere.

    THE ANSWER IS DERIVED FROM THE PRODUCERS THEMSELVES: the destination names in
    STANDING_CARDS, and author_title_card's own rule for what it treats as its
    page (any *title*.html in the export folder). A page that stops being standing
    tomorrow stops being excused here on the same day, with nothing to remember.
    """
    page = str(card.get("page") or "").strip().lower()
    if not page:
        return False
    if page in {dst.lower() for _src, dst in STANDING_CARDS}:
        return True
    # author_title_card.py claims any page with "title" in its name, and writes
    # <stem>-title.html. Matched the same way it matches, not by card id, because
    # the id is a convention and the filename is what that script actually reads.
    return "title" in page and page.endswith(".html")


def parse_cover_pick(choice, current_round) -> tuple[str, int] | None:
    """The board's cover pick as (letter, round) — or None if it is not a pick.

    🔴 THE BOARD NAMES A ROUND AND THE ENGINE DID NOT. (EP53, 30 Sep 2026.) Every
    earlier pair stays tappable on the board, and a tile from round N writes its
    letter WITH the round — "A2" is round 2's Cover A — because a bare letter cannot
    say which pair once there is more than one. The engine only ever accepted "A" or
    "B", so Jodie's pick of "A2" was never seen: EP53 sat at "pick a cover" for good,
    and a plain "A" would have built the book from ROUND 3's A, a picture she did not
    choose. ONE parser, read by the pick step, the e-book cover and the render-window
    check, so the three cannot disagree about what she picked.

      "A" / "B"      the pair on the board now, i.e. `current_round`
      "A2" / "B3"    that letter from that round; the round must already exist
    """
    import re as _re                                             # noqa: PLC0415
    m = _re.fullmatch(r"([AB])(\d+)?", str(choice or "").strip().upper())
    if not m:
        return None
    cur = int(current_round or 1)
    rnd = int(m.group(2)) if m.group(2) else cur
    if not 1 <= rnd <= cur:
        return None
    return m.group(1), rnd


def author_missing_cover(ep_dir: Path) -> str:
    """Author ebook/cover-src/cover.html when it does not exist yet.

    Same guarantees as the cards: a hand-authored page (no generated marker) is
    never touched, nothing is invented, and a DATA problem halts naming the field.
    """
    r = subprocess.run(
        [sys.executable, str(SKILL_DIR / "scripts/author_cover.py"),
         str(ep_dir / "docs/episode.json"), str(ep_dir / "ebook/cover-src")],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    if r.returncode:
        raise EngineFlag(
            "The e-book cover could not be authored from episode.json. This is a DATA "
            "problem, not a missing-file problem — fix the field it names in "
            f"docs/episode.json, then clear this flag.\n{(r.stderr or r.stdout).strip()[-900:]}")
    return (r.stdout or "").strip()


def cover_canvas(page: Path) -> tuple[int, int]:
    """THE cover canvas, read from the page itself — one place, one number.

    The page used to be built 1588x2238 while render_ebook_cover() rendered it
    1600x2263, so every cover shipped with a 12px white gutter down the right
    edge and 25px along the bottom where the photo should have bled off. EP11 and
    EP12 shipped that way and are NOT being changed — they are published. What
    stops it recurring is that there is no longer a second number to disagree
    with the first: the template declares the canvas, author_cover.py writes it
    into the page, and this reads it back.
    """
    r = subprocess.run(
        [sys.executable, str(SKILL_DIR / "scripts/author_cover.py"),
         "--canvas", str(page)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if r.returncode:
        raise EngineFlag(
            f"The cover page does not declare its canvas, so there is no safe size to "
            f"render it at.\n{(r.stderr or r.stdout).strip()[-500:]}")
    w, h = r.stdout.split()
    return int(w), int(h)


def author_missing_thumbnail(ep_dir: Path) -> str:
    """Author thumbnail/<ep>-thumbnail.html when it does not exist yet."""
    r = subprocess.run(
        [sys.executable, str(SKILL_DIR / "scripts/author_thumbnail.py"),
         str(ep_dir / "docs/episode.json"), str(ep_dir / "thumbnail")],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    if r.returncode:
        raise EngineFlag(
            "The thumbnail could not be authored from episode.json. This is a DATA "
            "problem, not a missing-file problem — fix the field it names in "
            f"docs/episode.json, then clear this flag.\n{(r.stderr or r.stdout).strip()[-900:]}")
    return (r.stdout or "").strip()


# EP20 ONWARDS (Jodie, 11 Aug 2026). Earlier episodes are published and are not
# touched — and the gate is a NUMBER rather than a "does the file exist" test, so
# re-running an old episode for any other reason cannot quietly add files to it.
WEB_COPIES_FROM_EP = 20


def build_web_copies(ep, ep_dir: Path) -> str:
    """Low-res JPEGs of the thumbnail and the e-book cover, for Hugh's website.

    ADDITIVE ONLY. It reads the two full-size pictures and writes two new names
    beside them; `test_web_copies.py` hashes the whole episode folder before and
    after to prove nothing else moves by a byte.

    ⚠️ IT NEVER FAILS THE BUILD. These are a convenience for the website, not a
    deliverable the episode depends on — an episode that is otherwise finished must
    not stop at its approvals because a resize did not work. It says what went wrong
    in the run log and the build carries on.
    """
    n = int(ep.get("ep_number") or 0)
    if n < WEB_COPIES_FROM_EP:
        return (f"web copies: skipped — EP{n:02d} is before EP{WEB_COPIES_FROM_EP} "
                f"and published episodes are left exactly as they are")
    r = subprocess.run(
        [sys.executable, str(SKILL_DIR / "scripts/web_copies.py"), str(ep_dir)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    out = (r.stdout or "").strip()
    if r.returncode:
        return ("web copies: NOT made — " + (r.stderr or r.stdout).strip()[-400:]
                + "\n    (the episode is unaffected; these are a website convenience)")
    return out or "web copies: nothing reported"


def cover_lowres_file(ep_dir: Path) -> Path:
    """Where web_copies.py writes the e-book cover's low-res copy — ASKED OF web_copies.py.

    `targets()` is the one definition of that name (the folder name + "-cover-lowres.jpg",
    whatever the folder is called on the day). Imported, not re-typed, so the uploader can
    never look for a name the writer has stopped using (fault #2). Pillow is imported with
    it, which the engine's interpreter already has — web_copies.py runs on it.
    """
    sys.path.insert(0, str(SKILL_DIR / "scripts"))
    import web_copies as _wc
    covers = [dst for src, dst in _wc.targets(Path(ep_dir)) if src.name == "cover.png"]
    if len(covers) != 1:
        raise EngineFlag(
            "The engine could not work out which file is the e-book cover's web copy, so "
            "it was not put on the web. The episode itself is unaffected. Tell whoever looks "
            "after the engine: web_copies.targets() no longer names exactly one cover.")
    return covers[0]


def cover_lowres_object(ep) -> str:
    """The cover's place in the episode-assets bucket: ONE fixed name per episode,
    `PP-EPnn/PP-EPnn-cover-lowres.jpg`, whatever the local folder is called — so the
    publishing workflow can find it without knowing the episode's long folder name,
    and a backfill from a renamed folder lands in the same place a build would."""
    f = ep_folder(ep)
    return f"{f}/{f}-cover-lowres.jpg"


def youtube_title_line(text: str) -> str:
    """Line 1 of a -youtube.txt file — the YouTube title — trimmed and NOTHING else.

    Never re-cased, never re-punctuated: the title Jodie approved is the title. A
    byte-order mark is dropped (it is an encoding artefact, not a character of the
    title). Empty string when line 1 is blank; the caller decides what that means.
    `youtube_title.check_text` reads line 1 the same way (split on newline, first line).
    """
    first = text.replace("\r\n", "\n").split("\n")[0]
    return first.lstrip("﻿").strip()


# ── C3: a flag-once human gate, where ASKING and BEING ANSWERED are different ──
#
# 🔴 A REBOOT WALKED A HUMAN GATE THROUGH. EP23, 13 Aug 2026.
# All three gates below wrote their marker and THEN raised the flag, so the marker
# recorded that the gate had ASKED, not that a human had ANSWERED — while saying, in
# the file, "a human has listened to this master". Windows updated overnight and killed
# the engine in the gap between the two. On resume the step found the marker and walked
# straight through into shot_map.
#     Nothing was lost that time: the gate sits before the expensive half-hour, the shot
# map halted 51s in, and Jodie confirms she HAD listened. IT PASSED BY ACCIDENT, NOT BY
# DESIGN, and a gate that can be passed by a power cut is not a gate.
#
# ⚠️ IT IS A CLASS, NOT A STEP — the listen gate and BOTH placement reviews had it,
# identically. So the shape lives here ONCE and the three gates call it. Three separate
# corrections would have been three chances to get a fourth gate wrong.
#
# THE TWO FACTS ARE TWO FILES:
#   `.asked-<stem>`     the gate put the question. Written before raising.
#   `.answered-<stem>`  a human cleared the flag. Written by answer_pending_gates(),
#                       from the ONE place that can observe an answer.
# Resume with only the ask recorded and the question is asked again — which is the
# whole fix, and it needs no special case: an unanswered ask simply is not an answer.
def ask_once(marker_dir: Path, stem: str, message: str, legacy: Path | None = None):
    """Ask a human ONCE, and re-ask if the last asking was never answered.

    `legacy` is a pre-C3 marker file. If it exists, a human answered this question
    under the old scheme and must not be asked again — EP01–EP23 carry those markers
    and re-asking would halt published and in-flight episodes for no reason.
    """
    answered = marker_dir / f".answered-{stem}"
    if answered.exists() or (legacy is not None and legacy.exists()):
        return
    marker_dir.mkdir(parents=True, exist_ok=True)
    asked = marker_dir / f".asked-{stem}"
    # Deliberately rewritten even when it already exists: the useful fact is WHEN the
    # question was last put, and a re-ask after a reboot is a new asking.
    asked.write_text(
        f"asked {datetime.now(timezone.utc).isoformat(timespec='seconds')}\n"
        "THIS RECORDS THE QUESTION, NOT THE ANSWER. The engine re-asks while this is\n"
        "the only marker here. It becomes .answered-… when a human clears the flag.\n",
        encoding="utf-8")
    raise EngineFlag(message)


def answer_pending_gates(ep_dir: Path) -> list[str]:
    """A human cleared the flag: promote every outstanding ask to an answer.

    ⚠️ CALLED FROM WHERE AN ANSWER CAN ACTUALLY BE OBSERVED, which is not inside the
    gate. The gate raises and is gone; the answer arrives later, on the board, as
    `needs_look` going false. One flag is outstanding at a time — `needs_look` is a
    single boolean on the row — so a cleared flag answers whatever was asked.
    """
    done = []
    for asked in sorted(ep_dir.rglob(".asked-*")):
        answered = asked.with_name(asked.name.replace(".asked-", ".answered-", 1))
        try:
            answered.write_text(
                asked.read_text(encoding="utf-8", errors="replace") +
                f"answered {datetime.now(timezone.utc).isoformat(timespec='seconds')}"
                " (a human cleared the flag)\n", encoding="utf-8")
            asked.unlink(missing_ok=True)
            done.append(answered.name)
        except OSError as e:                                          # noqa: BLE001
            # Never strand an episode over bookkeeping — worst case it asks again,
            # which is the safe direction for a gate to fail in.
            print(f"    ⚠️ could not record the answer to {asked.name}: {e}")
    return done


LISTEN_FIRST = (
    "Gordon's video is ready. Please listen to it before anything is put together. The script is "
    "just below, so you can follow along.\n"
    "This is your first check on this episode, and nothing has been made with the video yet.\n"
    "Then choose one: it sounds right, or something is wrong.")
"""A35: from EP72 this is the first thing Jodie is asked. The board gives the link to the video,
the script and the two buttons (app.js, listenGate)."""


def listen_to_the_master(ep_dir: Path, master: Path, message: str | None = None):
    """🔊 THE ONE MINUTE THAT WOULD HAVE SAVED EP20. (Jodie, 11 Aug 2026.)

    EP20's HeyGen render came back with a bad voice. She had listened to the PREVIEW
    before generating — which was fine — and nobody heard the GENERATED file until the
    whole episode was built and sitting at its approvals. It cost a full re-render and
    a complete re-assembly.

    🚫 AND THERE IS DELIBERATELY NO AUTOMATED AUDIO CHECK HERE, WHICH IS THE POINT.
    The bad take was measured against EP18 and EP19 afterwards: integrated loudness
    within 0.5 LUFS, true peak within 0.3 dB, loudness range, bitrate, sample rate,
    channels — and every spectral band from 0 to 20 kHz within 1 dB. **Nothing in the
    signal distinguished it.** The defect was the PERFORMANCE. A threshold check could
    not have fired, and a check that cannot fire is worse than none: it prints
    "audio OK" and trains everyone to stop listening.

    So this is a HUMAN gate, and it is the sanctioned use of `needs_look` — a real
    decision, asked at the cheap moment. One minute here against a 25-minute build,
    seven paid clips and a re-render there.

    Flags ONCE, like the two placement reviews: the marker records that a human has
    listened, so clearing the flag lets the step through instead of asking forever. The
    marker is named after the master's SIZE AND MTIME, so a NEW master — a re-render,
    exactly EP20's case — asks again rather than inheriting the last one's approval.
    """
    st = master.stat()
    stem = f"listened-{st.st_size}-{int(st.st_mtime)}"
    ask_once(
        ep_dir / "renders", stem,
        legacy=ep_dir / "renders" / f".{stem}",       # pre-C3 marker: already answered
        message=message or (
        "Listen to Gordon's downloaded render and confirm the voice sounds right "
        "before we build.\n"
        f"  {master}\n"
        "It is about a minute of your time and it is the cheapest minute in the whole "
        "build: everything after this — the shot map, both assembly passes, the e-book "
        "and QC — takes about half an hour, and all of it is wasted if the take is "
        "wrong.\n"
        "⚠️ THE PREVIEW YOU APPROVED BEFORE GENERATING IS NOT THIS FILE. EP20's preview "
        "was fine and the generated take was not, and nothing in the audio measurements "
        "could tell them apart — loudness, peak, bitrate and the whole spectrum matched "
        "the good episodes. Only an ear can hear it.\n"
        "Sounds right? Clear this flag and the build carries on. Sounds wrong? Re-render "
        "it in HeyGen, save the new file, and say so — nothing here is wasted yet."))


REPEAT_LIMIT_S = 3600       # includes waiting its turn on the machine; the listening itself is minutes


def _mmss(s: float) -> str:
    s = int(max(0.0, float(s)))
    return f"{s // 60}:{s % 60:02d}"


def _repeat_lines(reps: list[dict]) -> str:
    out = []
    for r in reps[:6]:
        times = sorted({_mmss(t) for t in r.get("occurrences_s") or [r.get("at_s", 0)]},
                       key=lambda t: (int(t.split(":")[0]), t))
        words = r.get("text", "").split()
        said = " ".join(words[:14]) + (" ..." if len(words) > 14 else "")
        out.append(f"At {' and '.join(times)}: \u201c{said}\u201d")
    if len(reps) > 6:
        out.append(f"And {len(reps) - 6} more.")
    return "\n".join(out)


def check_false_starts(ep_dir: Path, master: Path, run=proc_tree.run) -> str:
    """🔁 GORDON SAYING SOMETHING TWICE STOPS THE BUILD THE MOMENT HIS VIDEO LANDS (A53).

    `engine/repeated_words.py` was built on EP56's false start, and until 30 Dec 2026 only the
    two-person episodes ran it. This gate was written on 18 Nov and never merged; EP75 then came
    back from HeyGen with a whole passage said twice and nothing looked. Every single-presenter
    video goes through here, straight after the download and the trim, before Jodie is asked to
    listen.

    Run as a SUBPROCESS, as the two-way path runs it: it takes the render lock itself, so it must
    never be started inside a heavy turn.

    ONCE PER VIDEO. The result is kept beside it, named after its SIZE AND MTIME (the key
    `listen_to_the_master` uses), so a resume reads it and a new video is checked afresh. A repeat
    is asked through `ask_once`: clearing the flag is a person's answer for THIS video. Nothing
    here, or after it, asks HeyGen for another one.
    """
    st = master.stat()
    tag = f"{st.st_size}-{int(st.st_mtime)}"
    out = ep_dir / "renders" / f"repeats-master-{tag}.json"
    script = ep_dir / "docs/spoken-words.txt"
    if not out.is_file():
        print("    repeats: listening to Gordon's video stretch by stretch "
              "(engine/repeated_words.py) — this takes a few minutes", flush=True)
        part = out.with_suffix(".part")          # never leave half a result where a resume reads it
        part.unlink(missing_ok=True)
        try:
            r = run([sys.executable, str(Path(__file__).resolve().parent / "repeated_words.py"),
                     str(master), str(script), "--json", str(part)], timeout=REPEAT_LIMIT_S)
            code, said = r.returncode, (r.stdout or "") + (r.stderr or "")
        except subprocess.TimeoutExpired:
            code, said = None, f"stopped after {REPEAT_LIMIT_S}s"
        if code not in (0, 1) or not part.is_file():
            # The maintainer's half goes to the RUN LOG; the box gets plain words.
            print(f"    [maintainer] repeated_words.py: exit {code}, no result.\n    {said.strip()[-800:]}")
            raise EngineFlag(
                "I could not check whether Gordon says anything twice in his video, so I have "
                "stopped before asking you to listen. Nothing is lost and nothing has been spent. "
                "You can press the button to try once more. If it stops here again, tell Claude Code.")
        part.replace(out)
    data = json.loads(out.read_text(encoding="utf-8"))
    if data.get("ok"):
        return (f"repeats: PASS — no run of {data.get('run_n', 3)}+ words said that the "
                f"script does not say ({data.get('stretches', '?')} speech stretches heard)")
    reps = data.get("repeats") or []
    print("    repeats: FOUND\n      " + _repeat_lines(reps).replace("\n", "\n      "))
    ask_once(ep_dir / "renders", f"repeats-{tag}", message=(
        "It sounds like Gordon says something twice in his video. Please listen at these times:\n"
        f"{_repeat_lines(reps)}\n"
        "The times are from the start of Gordon's video. Start a little before each one.\n"
        "If it sounds fine to you, press the button and this video is used as it is.\n"
        "If he does repeat himself, don't press it. Tell Claude Code. Nothing has been put "
        "together yet, and no other video will be made without your yes."))
    return ("repeats: found in this video, and a person has let it through ("
            + "; ".join(_mmss(r.get("at_s", 0)) for r in reps) + ")")


def thumbnail_placement_review(ep_dir: Path, png: Path, url: str | None = None,
                               ep: dict | None = None):
    """Raise the ONE clearable flag this step is meant to raise.

    Placement is the craft: the template's own header says VIEW the hero first,
    then decide. The build does NOT halt waiting for someone to type coordinates
    into episode.json — that would be a halt a browser operator cannot clear, and
    driving that number down is the whole point. It renders at the placement EP11
    and EP12 both settled on and asks a human to LOOK at the picture.

    Raised mid-build on purpose. An episode cannot currently go backwards, so a
    bad crop found at the four approvals is expensive; found here, while the
    engine still owns the episode, it is cheap.

    Flags once. The marker records that a human has seen it, so clearing the flag
    lets the step through instead of re-raising it forever.
    """
    ask_once(
        ep_dir / "thumbnail", "placement-reviewed",
        legacy=ep_dir / "thumbnail/.placement-reviewed",   # pre-C3: already answered
        message=thumbnail_placement_message(png, url, *hero_size_and_focus(ep_dir, ep)) + _heads_note(ep_dir, "thumbnail"))


def _heads_note(ep_dir: Path, *pieces) -> str:
    import head_clear                                                  # noqa: PLC0415
    said = head_clear.note(ep_dir, *pieces)
    return "\n" + said if said else ""


# ══ E32 — WHAT A 16:9 WINDOW ACTUALLY DISCARDS ═══════════════════════════════
# EP30's picked hero is 1696 × 2528 — PORTRAIT. A 16:9 window on it is 954px tall, so
# 1,574px of the photograph is not in the picture. At the default the visible band is
# y787–1741 and the field of eleven horses sits at y1751–2098:
#
#     THE CROP MISSED THE HORSES BY TEN PIXELS. Twice — the title card and the
#     thumbnail, two steps, the same hero, the same default — and BOTH were caught by
#     Jodie's eye rather than by the studio.
#
# 🔴 AND THE OBVIOUS FIX IS THE WRONG ONE. "Detect the subject and crop to it" means
# guessing from pixels, and a wrong AUTOMATIC crop is worse than a wrong DEFAULT: the
# default is caught by the review that already exists, and a clever guess is not.
# So this function measures and refuses to guess. It says what is off the picture and
# what the arithmetic of moving the window is; where the horses are is the human's part,
# and the flag it feeds is a step that already stops for one.
_FOCUS_PCT = re.compile(r"(\d{1,3})\s*%\s*$")


def published_links_match(ep: dict) -> str:
    """One sentence for the build log: do this episode's published URLs serve the files
    we just built? NEVER raises and never fails a build — see the note at the call site.

    🚨 EP30, 18 Aug 2026. The e-book was corrected under A27, verified by reading the PDF
    on disk, and the board's link went on serving the ORIGINAL — uncorrected, and
    carrying the very note Hugh had asked to be removed. Every check we own asks whether
    the FILE is right; none asked whether the file we SENT is the file we made.
    """
    try:
        import verify_published as vp                                  # noqa: PLC0415
        rows = vp.check_episode(ep)
        if not rows:
            return "published links: nothing published yet — nothing to compare"
        bad = [r for r in rows if not r["ok"]]
        if not bad:
            return f"published links: all {len(rows)} match the files on disk ✅"
        return ("🚨 PUBLISHED LINKS DO NOT MATCH WHAT IS ON DISK — a reader following "
                "them gets a different document:\n        "
                + "\n        ".join(f"{r['column']}: {r['why']}" for r in bad)
                + "\n        Re-publish (re-run the step that made it), or the link is "
                  "a lie. `python engine/verify_published.py <n>` re-checks it.")
    except Exception as e:                                             # noqa: BLE001
        return f"published links: could not be checked ({type(e).__name__}: {e})"


def hero_size_and_focus(ep_dir: Path, ep: dict | None = None):
    """(w, h), focus, zoom for this episode's thumbnail hero — or (None, "center", 1) if the
    picture cannot be read. NEVER raises: a measurement that fails must not become a
    second fault on top of the one a human is already being asked about."""
    try:
        from PIL import Image                                          # noqa: PLC0415
        with Image.open(Path(ep_dir) / "thumbnail" / "hero.png") as im:
            size = im.size
    except Exception:                                                  # noqa: BLE001
        return None, "center", 1
    focus = "center"
    try:
        focus = str(((ep or {}).get("thumbnail") or {}).get("hero_focus")
                    or ((ep or {}).get("title_card") or {}).get("hero_focus")
                    or "center")
    except Exception:                                                  # noqa: BLE001
        pass
    return size, focus, ((ep or {}).get("thumbnail") or {}).get("hero_zoom") or 1


def crop_report(w: int, h: int, focus: str = "center", ratio: float = 16 / 9,
                zoom: float = 1) -> str:
    """What a `ratio` window on a w×h hero shows and discards, at `focus`.

    Empty string when there is nothing worth saying — a hero already at the target
    shape discards nothing, and a flag that always shouts is a flag nobody reads.
    """
    if not w or not h:
        return ""
    win_h = w / ratio
    if win_h >= h * 0.97:                     # already 16:9 (or wider): nothing lost
        return ""
    win_h = round(win_h / zoom)
    spare = h - win_h
    m = _FOCUS_PCT.search(focus or "")
    pct = int(m.group(1)) if m else 50        # bare `center` IS `center 50%`

    def band(p):
        top = round(spare * p / 100)
        return top, top + win_h

    top, bot = band(pct)
    d0, d1 = band(0)
    d50, d50b = band(50)
    d100, d100b = band(100)
    return (
        f"THE CROP: this hero is PORTRAIT ({w}×{h}). A {ratio:.2f}:1 window on it is "
        f"{win_h}px tall, so {spare:,}px — {100 * spare / h:.0f}% of the photograph — is "
        f"NOT in the picture.\n"
        f"  at {focus!r} the visible band is y{top}–{bot} "
        f"({100 * top / h:.0f}%–{100 * bot / h:.0f}% down the image)\n"
        f"  'center' / 'center 50%' shows y{d50}–{d50b} · 'center 0%' shows y{d0}–{d1} "
        f"(the top) · 'center 100%' shows y{d100}–{d100b} (the bottom)\n"
        f"  each 1% moves the window {spare / 100:.1f}px down.\n"
        f"  Nothing here knows what is IN the photograph — that is what your eye is for.")


def thumbnail_placement_message(png, url=None, hero_size=None, focus="center", zoom=1) -> str:
    """The words of the placement ask, in ONE place.

    ⚠️ IT IS ASKED FROM TWO PLACES NOW — here, at the step, and EARLY at an assembly
    seam (engine `_raise_early_ask`). Two copies of this text would drift, and the
    drift would show up as the board changing its wording halfway through a build for
    no reason a reader could explain. One source of truth (CLAUDE.md).
    """
    measured = crop_report(*(hero_size or (0, 0)), focus=focus, zoom=zoom)
    return (
        f"Have a look at the thumbnail: {url or png}\n"
        "It is built at the standard placement (text upper-left over the scrim), which "
        "is what EP11 and EP12 both used. What needs your eye is the HERO CROP — whether "
        "the horses are framed well and every line of text is clear of them.\n"
        + HEAD_RULE + "\n"
        + (measured + "\n" if measured else "")
        + "Happy? Clear this flag and the build carries on. Not happy? Say so and the crop "
        "is one value (thumbnail.hero_focus, e.g. \"center 62%\") — EP12 needed 62% "
        "because its field sits low in the frame.")


HEAD_BREATH = 0.4          # silence left before the first word, in seconds
LEAD_SANITY = 20.0         # a lead-in longer than this is not a lead-in


LEAD_FROM_S = 0.05


def trim_master_lead_in(master: Path) -> str:
    """Cut the HeyGen master's silent head at INGEST, leaving HEAD_BREATH of air.

    THE DEFECT THIS CLOSES. Avatar IV hands back a master that idles before it speaks
    — MEASURED 6.35s on EP11, 6.36s on EP12, 6.39s on EP13. The assembly then ADDS
    title_head (7.0s) on top: passA pads the video by cloning frame 0, passB delays the
    audio to match. Nothing trimmed the head, so the first word landed at 13.4s and
    Gordon sat motionless for six and a half seconds. EP11 and EP12 are PUBLISHED like
    that. Jodie, watching EP13: "host should start talking about 7 seconds but he sits
    there mute until about 12 or 13. It is weird."

    THE BITTER PART, worth remembering: the number was already being measured.
    build_shot_map.py computes SPEECH_START from silencedetect and the camera push was
    scheduled off it. We knew, used it for framing, and never trimmed on it.

    IT IS MEASURED PER EPISODE, NEVER HARDCODED. The three known values differ by tens
    of milliseconds and a fourth will differ again. A constant here would be the same
    class of bug as the hardcoded limits in DESIGN §16.19 — right until the day it is
    silently wrong.

    Doing it at INGEST rather than at assembly is the whole point: every downstream
    timing — the shot map, every card lead, the b-roll offsets, the midroll, the end
    sequence — is derived FROM the master, so trimming here makes all of them correct
    by construction instead of needing a matching offset applied in six places.
    """
    out = subprocess.run(
        ["ffmpeg", "-t", "40", "-i", str(master),
         "-af", "silencedetect=n=-38dB:d=0.35", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", out)]
    # SILENT FROM THE FIRST INSTANT, or there is no lead-in. A video made from the HeyGen
    # template speaks at 0.00s (27 Dec 2026). With a looser test, a short first word and the
    # pause after it read as a lead-in, and the word was cut off. Real lead-ins start at 0.
    if not (starts and ends and starts[0] <= LEAD_FROM_S):
        return "master lead-in: none to trim (speech starts immediately)"
    lead = ends[0]
    if lead > LEAD_SANITY:
        raise EngineFlag(
            f"The presenter master appears to be silent for its first {lead:.1f}s. That is "
            f"too long to be an avatar's lead-in, so this is not trimmed automatically — it "
            f"is more likely the wrong file, a failed render, or audio that did not attach. "
            f"Check the master, then clear this flag.")
    cut = lead - HEAD_BREATH
    if cut <= 0.05:
        return f"master lead-in: {lead:.2f}s, already within {HEAD_BREATH}s — left alone"
    tmp = master.with_suffix(".trimmed.mp4")
    keep = master.with_name(master.stem + "-untrimmed.mp4")
    # THE VIDEO IS RE-ENCODED, AND IT HAS TO BE. HeyGen's masters carry a keyframe
    # every 10s (measured on EP13 AND re-measured on EP31: 0, 10, 20 …), and a stream
    # copy can only cut ON a keyframe — so `-c copy -ss 5.99` silently snaps back to 0
    # and trims NOTHING. It does not fail; it hands back a file the same length as the
    # one you gave it, which is exactly the kind of quiet no-op that shipped the mute
    # opening in the first place. CRF 15 on a talking head is visually transparent, and
    # THE AUDIO IS COPIED UNTOUCHED so the locked ~189 kbps master survives byte-for-byte.
    #
    # ⏱️ `veryfast` NOT `medium` (19 Aug 2026) — 101s against 611s on EP31's real master,
    # a 6× saving on what the batch-7 instrumentation showed was **76% of
    # `heygen_download` and roughly a fifth of the whole build**. Same command, same CRF,
    # same `-c:a copy` (verified: 189370 bps in and out), and the post-cut check below
    # still proves the cut landed (0.399s of head silence against the 0.4s target).
    #
    # 🔴 A SMART CUT WAS TRIED AND REJECTED, 19 Aug — re-encode only the first GOP,
    # stream-copy the remaining 570s, concat. It ran in **10 seconds** and IT DID NOT
    # CUT: the head silence came back 0.899s, unchanged, because `-c:a copy` on a
    # mid-GOP `-ss` does not move the audio. **The same quiet no-op as the plain stream
    # copy, one layer cleverer**, and only the verification below would have caught it.
    # If anybody revisits it: the audio is the hard part, not the video.
    r = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{cut:.3f}",
         "-i", str(master), "-c:v", "libx264", "-crf", "15", "-preset", "veryfast",
         "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(tmp)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode or not tmp.is_file():
        raise EngineFlag(
            f"Could not trim the presenter master's {lead:.2f}s silent head.\n"
            f"{(r.stderr or '').strip()[-600:]}")
    if not keep.exists():                       # keep the original exactly once
        shutil.copyfile(master, keep)
    tmp.replace(master)
    # PROVE THE CUT LANDED. The stream-copy version of this returned success and changed
    # nothing; a trim that reports what it INTENDED rather than what it DID is worthless.
    after = subprocess.run(
        ["ffmpeg", "-t", "40", "-i", str(master),
         "-af", "silencedetect=n=-38dB:d=0.35", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    s2 = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", after)]
    e2 = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", after)]
    now = e2[0] if (s2 and e2 and s2[0] <= LEAD_FROM_S) else 0.0
    if now > HEAD_BREATH + 0.35:
        raise EngineFlag(
            f"The presenter master was trimmed by {cut:.2f}s but still starts with "
            f"{now:.2f}s of silence — the cut did not land where it was asked to. The "
            f"untrimmed original is beside it as {keep.name}. Do not assemble on this.")
    return (f"master lead-in: trimmed {cut:.2f}s (was {lead:.2f}s silent, now {now:.2f}s — "
            f"verified after the cut); original kept as {keep.name}")


def derive_timings(ep_dir: Path) -> str:
    """Card leads, the midroll anchor and every overlap check — derived, not guessed.

    Runs with --write, so build.leads and build.midroll.at come from the SRT rather
    than from whatever was last typed into episode.json. It refuses to write if any
    check fails, and that refusal is a HALT here: a build that carries on with stale
    leads produces exactly what EP13 produced — cards ahead of the words, with every
    instrument reporting them on-cue.

    IT MUST RUN AFTER align_to_script. The tool prefers renders/aligned.srt and falls
    back to the constructed SRT with a warning; in a normal build that fallback must
    never be taken, so the absence of aligned.srt is treated as a halt, not a shrug.
    """
    aligned = ep_dir / "renders/aligned.srt"
    if not aligned.is_file():
        raise EngineFlag(
            "renders/aligned.srt is missing, so card timings would be derived from the "
            "CONSTRUCTED SRT — interpolated from spoken-words.txt, measured at a mean "
            "5.15s error and a worst of 12.32s. That is what put nine of EP13's cards "
            "ahead of their spoken cue. align_to_script runs at ingest, right after the "
            "master is trimmed; run it, then clear this flag.")
    r = subprocess.run(
        [sys.executable, str(SKILL_DIR / "scripts/derive_card_timings.py"),
         # 🔴 --apply-broll: THE TOOL STOPS TYPING ITS OWN ANSWER OUT FOR SOMEBODY ELSE.
         # A b-roll/card overlap is not a decision — the tool computes the exact delay
         # AND confirms the room exists at the back of the clip's own beat before it
         # says anything. It then halted the build so a human could copy the number in.
         # EP22 halted on FOUR in one run, EP21 on one; every one was applied verbatim.
         # Only the confirmed-available case is applied; anything else still halts.
         #
         # 🔴 --apply-wide: THE SAME ARGUMENT, FOR THE OTHER HALT THAT WAS NEVER A
         # DECISION. A panel-push card must have WIDE for its whole window — the rule
         # has no second option — and the tool already computes exactly which beats are
         # wrong. It then stopped so somebody could retype MCU as WIDE. TWO of EP23's
         # four halts were this, and neither was thinking: beat 7 because the aligned SRT
         # moved C3's cue past a beat boundary, beat 32 because C21 was changed to
         # panel-push and framing was never re-derived. Widening a beat cannot lose a
         # fact, which is what makes it safe to apply where a too-big card is not.
         #
         # 🔴 --apply-hold: THE THIRD, AND THE ONE THAT WAS HALF-DONE BY HAND. A card
         # that overlaps the next but FITS the room at its own lawful floor is not a
         # decision — its planned hold is simply still the episode default. EP25's C26
         # overran by 0.34s. And folding it was TWO writes, not one: the fold lowers the
         # floor, the planned hold does not follow, so a human who folded and stopped
         # got the same halt back. The hold now moves with the floor.
         #     WHICH ROW FOLDS INTO WHICH still halts, because that changes what the
         # card says. Automation eats chores, never decisions.
         str(ep_dir), "--write", "--apply-broll", "--apply-wide", "--apply-hold"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode:
        # ⚠️ KEEP THE CONTINUATION LINES. The filter used to take only lines starting
        # with "!!", which would now throw away the most useful half of the message —
        # the "C18 IS THE ONE THAT GIVES WAY … FOLD to 2 item(s)" line sits UNDER its
        # problem, indented. Dropping it would leave the board saying a card is too big
        # and not what to do about it, which is the round trip this is meant to end.
        keep, take = [], False
        for line in out.splitlines():
            if line.strip().startswith("!!"):
                keep.append(line.strip())
                take = True
            elif take and line.startswith("       "):
                keep.append("   " + line.strip())
            elif line.strip():
                take = False
        # 🔴 THE COUNT GOES FIRST, WHERE TRUNCATION CANNOT REACH IT. EP22's flag was
        # cut at 900 characters and showed THREE problems when the tool had found SIX;
        # EP21's showed two. So the board said "fix this" twice over, each fix revealed
        # more, and that is a large part of what made this feel like a drip-feed rather
        # than one decision. The detail can be cut — the TOTAL never is.
        n_problems = sum(1 for k in keep if k.startswith("!!"))
        body = "\n".join(keep)
        cut = len(body) > 1600
        raise EngineFlag(
            f"{n_problems} thing(s) to decide before the shot map can be written. "
            "Nothing was written and the existing leads are stale. Every problem below "
            "is a DECISION — a card that cannot take its window, an overlap, a cue that "
            "is not in the SRT — and the tool refuses to guess at any of them. "
            "(B-roll clips that merely needed delaying inside their own beat have "
            "already been shifted and are not in this list.)\n"
            + body[:1600]
            + (f"\n… list cut here — {n_problems} problem(s) in total, the rest are in "
               f"the run log." if cut else ""))
    tail = [l for l in out.splitlines() if "leads" in l or "midroll.at" in l]
    return "card timings derived from the aligned SRT — " + ("; ".join(tail)[:240] or "written")


def stage_thumbnail_hero(ep_dir: Path) -> str:
    """Copy the PICKED cover hero into thumbnail/hero.png. Never overwrite.

    The thumbnail hero IS the picked cover hero (Jodie, 28 Jul 2026), and the cover
    gate has already written it to ebook/cover-src/hero.png. Staging it is a file
    copy — a chore, and automation eats chores. It halted EP11, EP12 and EP13 and a
    human did it by hand each time, because a browser operator cannot copy a file.

    NEVER OVERWRITES. A thumbnail hero already on disk may have been placed
    deliberately — a different crop, a hand-picked frame — and silently replacing it
    at build time would be the engine overruling a human. If it is there, it wins.
    """
    dst = ep_dir / "thumbnail/hero.png"
    if dst.is_file():
        return f"thumbnail hero already staged ({dst.name}) — left exactly as it is"
    src = ep_dir / "ebook/cover-src/hero.png"
    if not src.is_file():
        return ("thumbnail hero NOT staged: there is no picked cover hero at "
                "ebook/cover-src/hero.png to copy from")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    return f"thumbnail hero staged from the picked cover hero ({src.name} -> {dst.name})"


# ══ A THUMBNAIL NEVER CROPS A PERSON'S HEAD OR HAT (Jodie, 23 Dec 2026) ════════
# EP65's thumbnail cut the top of the woman's head and her hat off: the hero is portrait
# (1696 × 2528, like every cover hero) and `object-fit:cover` at the default focus showed
# the wrong band. Her ruling, in this order:
#   1. MOVE THE CROP FIRST — it is free and instant (thumbnail.hero_focus; EP65 took
#      "center 42%", her pick, over a widened picture she was also shown);
#   2. WIDEN THE PICTURE ONLY IF NO CROP CAN FIT THE WHOLE HEAD (`engine/widen_hero.py`,
#      which refuses when a crop would do), and a widened picture must not cut off anyone
#      else's head at its edges either.
# From EP73 `head_clear` finds the heads and does step 1 itself (A48). The rule stays IN THE
# QUESTION the placement review asks every episode, because a person still has the last look —
# see HEAD_RULE, used by thumbnail_placement_message.
HEAD_RULE = (
    "Check every head and hat in the picture is whole — a thumbnail never cuts off a "
    "person's head or hat. If one is cut, the first fix is moving the crop up or down "
    "(free and instant). Only if no crop can fit the whole head does Claude Code widen the "
    "picture, and then nobody's head may be cut at its edges either.")


def stage_title_hero(ep_dir: Path) -> str:
    """Copy the PICKED cover hero into overlay/export/title-hero.png. Never overwrite.

    Same shape as stage_thumbnail_hero, and for the same reason: a browser operator
    cannot copy a file, so the engine does the chore rather than raising a flag about
    it.

    WHICH HERO. EP11 and EP12 deliberately used the UNUSED hero here, so the title
    card and the e-book cover were not the same photograph. EP13 could not — its
    hero B shows horses on both sides of the running rail and is rejected under the
    §B-roll hard-fail list — and Jodie's 28 Jul ruling settled the general case on
    the PICKED hero. So the picked one is the default, and an episode that wants the
    spare puts its own file here: this never overwrites what it finds.
    """
    dst = ep_dir / "overlay/export/title-hero.png"
    if dst.is_file():
        return f"title hero already staged ({dst.name}) — left exactly as it is"
    src = ep_dir / "ebook/cover-src/hero.png"
    if not src.is_file():
        return ("title hero NOT staged: there is no picked cover hero at "
                "ebook/cover-src/hero.png to copy from")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    return f"title hero staged from the picked cover hero ({src.name} -> {dst.name})"


# 🔴 THE PATTERN THAT USED TO LIVE HERE IS GONE — THERE IS ONE, IN `packaging_gate`.
# It read `\s*[—–\-:·]?\s*\b(Part\s+\d+)\s*$`: it knew the SEPARATOR forms and not the
# BRACKET form, while the gate's pattern knew brackets and roman numerals and not
# separators. **Neither was a superset of the other**, so the seater left "(Part 1)" in
# `packaging.hook`, the hook became the headline, and the gate correctly halted EP34 for
# printing a series part in the headline — for nine and a quarter hours, with EP35 and
# EP32 waiting behind it. Two parsers for one concept is the fault; the notation was only
# the symptom. **Do not re-introduce a local pattern here.** See packaging_gate.SERIES_PART.


def _split_part(title: str) -> tuple[str, str | None]:
    """('Each-Way Betting Forever!', 'Part 2') — the NAME, and its series position.

    🔴 THE PART LIVES ON ITS OWN LINE, AND ONLY ONCE. (EP21, 11 Aug 2026.)
    `cover.part` already carries the series position, and `check_one_name` recomposes
    the title card as setup + payoff + " - " + part. So if the split swallows the part
    as well, the card reads "TRACK SECRETS PART 1 - Part 1" and the name gate fails —
    caught on a COPY of EP21's file before a single artefact was built.

    The convention is read off EP16 and EP19, not invented: `title` and
    `packaging.ebook_title` carry the FULL name including the part, while
    `packaging.hook` and the setup/payoff split carry the name WITHOUT it.
        EP16  title 'Each-Way Betting Forever! — Part 2'
              hook  'EACH-WAY BETTING FOREVER!'      part 'Part 2'
    """
    # ONE PARSER, NOT TWO. The detection and the stem both come from the gate's own
    # `strip_part`, so the seater and the grader can never disagree about where a series
    # part begins again. Only the `None`-for-absent contract is this function's own —
    # callers here test `if part:` and write `cover.part = None`, which the gate's ""
    # would quietly turn into an empty string on the board.
    # ⚠️ THE PATH INSERT IS NOT DECORATION — fault #4, and it caught me here.
    # engine/ is on sys.path when the engine runs; the SKILL's scripts are not. Without
    # this line `seat_packaging_from_rail` raises ModuleNotFoundError on the real build
    # while every test passes, because a test that imports packaging_gate has already put
    # the folder on the path. **That is exactly what happened**: `test_series_part.py`
    # was green and a sandbox run with only `engine/` on the path blew up — which is why
    # the repair was rehearsed on a copy before the flag was cleared.
    sys.path.insert(0, str(SKILL_DIR / "scripts"))
    import packaging_gate as _pg
    name, part = _pg.strip_part(title or "")
    return name, (part or None)


def _rail_packaging(ep) -> tuple[str, str | None, str]:
    """(name, part, byline) from the two board fields, whichever way the title is written.

    The board may say "Trifecta Profits (Part 3)" with its line underneath, or the whole of
    "Trifecta Profits Part 3: The Best $50 Multiple" in the title box (Jodie, 26 Dec 2026). The
    words after the part ARE the small line, so if the board also has a byline they must agree:
    two different lines cannot both be printed, and choosing one is not the engine's to do.
    """
    title, byline = (ep.get("title") or "").strip(), (ep.get("byline") or "").strip()
    name, part = _split_part(title)
    import packaging_gate as _pg                    # on the path: _split_part put it there
    line = _pg.split_title(title)[2]
    if line and byline and _pg.fold(line) != _pg.fold(byline):
        raise EngineFlag(
            f"The title on the board ends with \u201c{line}\u201d and the byline says "
            f"\u201c{byline}\u201d. Only one of them can go under the title. Nothing has been "
            f"built. Make the two the same on the board, or take the ending off the title, "
            f"then clear this flag.")
    return name, part, byline or line


# ── THE BOARD'S NAMES, FROM EP73 (A44, Jodie, 29 Dec 2026) ───────────────────────
# EP73 and EP74's settings were written by a writer who was never shown the board, so it named
# them itself ("The Distance Element"). `board_names` is the ONE statement of what the names are:
# the writer's brief prints it, the seating writes it, and `name_differences` compares with it.
NAMES_FROM_EP = 73


def _names_apply(ep) -> bool:
    return int((ep or {}).get("ep_number") or 0) >= NAMES_FROM_EP


def naming_title(ep) -> str | None:
    """The board's title where the board names the episode (A44, from EP73), else None."""
    return ((ep.get("title") or "").strip() or None) if _names_apply(ep) else None


def board_names(ep, epj: dict | None = None) -> dict:
    """{(block, key): words} exactly as episode.json must carry them; block "" is the top level."""
    title = (ep.get("title") or "").strip()
    name, part, byline = _rail_packaging(ep)
    import youtube_title as _yt                     # on the path: _split_part put it there
    full = f"{name.rstrip(' ,;:-')} {part}: {byline}" if part and byline else title
    on_board = (ep.get("youtube_title") or "").strip()
    if epj and _yt.set_by_hand(epj):
        want_yt = on_board or _yt.decided(epj)
    elif _yt.search_words(on_board):
        want_yt = on_board
    elif part and byline and ep.get("format") != "two-way":
        want_yt = full                              # Hugh's search words are still to come (A40)
    else:
        want_yt = _yt.derive(title)
    want = {("", "title"): title, ("packaging", "hook"): name, ("packaging", "byline"): byline,
            ("packaging", "ebook_title"): full if part or not byline or ep.get("format") == "two-way"
            else f"{name.rstrip(' ,;:-')}: {byline}", ("packaging", "youtube_title"): want_yt,
            ("cover", "part"): part, ("thumbnail", "part"): part}
    if (ep.get("hook") or "").strip():
        want[("packaging", "opening_hook")] = ep["hook"].strip()
    return want


def name_differences(ep, epj: dict) -> list[str]:
    """Every name in episode.json that is not the board's, in plain words. [] when all agree."""
    if not _names_apply(ep):
        return []
    out = []
    for (block, key), want in board_names(ep, epj).items():
        got = (epj.get(block) or {} if block else epj).get(key)
        if (got or None) != (want or None):
            out.append(f"{block + '.' if block else ''}{key} is {got!r}. The board says {want!r}, "
                       f"and the board's words are used exactly")
    name = _rail_packaging(ep)[0]
    for block, a, b in (("cover", "title_setup", "title_payoff"), ("thumbnail", "l1", "l2")):
        blk = epj.get(block) or {}
        got = " ".join(x for x in (blk.get(a), blk.get(b)) if x).strip()
        if got.upper() != name.upper():
            out.append(f"{block}.{a} and {b} together say {got!r}. They must say {name.upper()!r}")
    return out


def assert_names_are_the_boards(ep, ep_dir: Path) -> str:
    """The build stops here if episode.json names the episode anything the board does not."""
    if not _names_apply(ep):
        return "names: before EP73, not checked here"
    bad = name_differences(ep, json.loads((ep_dir / "docs/episode.json").read_text(encoding="utf-8")))
    if bad:
        raise EngineFlag("This episode's settings do not use the names on the board, so nothing "
                         "has been made with them.\n" + "\n".join(f"  · {b}" for b in bad)
                         + "\nThe board is right. Ask Claude Code to look at this one.", blockers=bad)
    return "names: title, byline, hook, e-book title and YouTube title are the board's, word for word"


def names_brief(ep) -> str:
    """What the settings writer is told about the names. Empty before EP73."""
    if not _names_apply(ep) or not (ep.get("title") or "").strip():
        return ""
    lines = "".join(f"  - {b + '.' if b else ''}{k}: {json.dumps(v, ensure_ascii=False)}\n"
                    for (b, k), v in board_names(ep).items())
    setup, payoff = _split_headline(_rail_packaging(ep)[0])
    return ("THE NAMES ARE ALREADY DECIDED. They are on the board, and Jodie and Hugh chose them. "
            "Copy these EXACTLY, to the letter, into docs/episode.json:\n" + lines
            + f"  - cover.title_setup / cover.title_payoff, and thumbnail.l1 / thumbnail.l2, split "
            f"packaging.hook in capitals, for example {setup!r} and {payoff!r}. A one-word name is "
            f"not split: the word first, then \"\".\n"
            "Do not name the episode after the article, the script or another episode. The article's "
            "own headline belongs only where the article is credited (`source`). The file is compared "
            "with the board and comes back to you if one word differs.\n\n")


def _split_headline(title: str) -> tuple[str, str]:
    """Break a title into the WHITE setup and the ORANGE payoff.

    ⚠️ THE WORDS ARE THE RAIL'S AND ARE NEVER TOUCHED. The only thing decided here is
    WHERE the line breaks, which is layout, and a human may move it by editing
    cover.title_setup / title_payoff — the seating below leaves a split alone when it
    already reproduces the title exactly. The default is the word boundary nearest the
    middle by character count, so a two-line headline is balanced rather than lopsided.
    """
    words = str(title or "").upper().split()
    if len(words) < 2:
        # ONE WORD IS NOT SPLIT (Jodie, 29 Dec 2026, EP74 "DISTANCE"): white, on its own line,
        # with the part in orange under it. It used to stop the build and ask for a split.
        return " ".join(words), ""
    best, gap = 1, None
    for i in range(1, len(words)):
        d = abs(len(" ".join(words[:i])) - len(" ".join(words[i:])))
        if gap is None or d < gap:
            best, gap = i, d
    return " ".join(words[:best]), " ".join(words[best:])


def seat_packaging_from_rail(ep, ep_dir: Path) -> str:
    """🔴 THE RAIL IS THE HOME; episode.json IS THE DERIVED CACHE. (11 Aug 2026.)

    EP20's rail said title="Bill Benter Professional Gambler" and byline="The power of
    'deep state' handicapping" — both right. The thumbnail put the BYLINE in the big
    headline and, underneath it, a sentence that appears in NO rail field: "The method
    used by shrewd computer geeks to make millions of dollars on Hong Kong racing". The
    title card had the same scramble. Both are the first thing a viewer sees.

    NOTHING CAUGHT IT BECAUSE EVERY CHECK WAS INSIDE ONE FILE. The builders' own words
    gate asks whether `thumbnail.l1 + l2` equals `packaging.hook` — and both of those
    are episode.json, written in the same pass by the same writer. The file agreed with
    itself perfectly. That is the EP16 name fault again, and the memory already names
    it: A CONSISTENCY CHECK PROVES SAMENESS, NEVER CORRECTNESS.

    So the packaging is now SEATED from the rail before anything is authored, exactly
    the way the spoken words are (`_script_from_rail`): one home, one derivation, and
    the file is allowed to be a cache of it rather than a second opinion about it.

    It rewrites only what it must. A split that already reproduces the title verbatim
    is LEFT ALONE, so a human who moved the line break keeps their break.
    """
    title = (ep.get("title") or "").strip()
    if not title:
        raise EngineFlag(
            "the rail has no title for this episode, and the title IS the headline on "
            "the thumbnail and the title card. Nothing has been authored. Set it on the "
            "board and clear this flag.")
    p = ep_dir / "docs/episode.json"
    epj = json.loads(p.read_text(encoding="utf-8"))
    pack = epj.setdefault("packaging", {})
    cov = epj.setdefault("cover", {})
    th = epj.setdefault("thumbnail", {})
    changed = []

    # THE NAME WITHOUT ITS PART, because `cover.part` says the part on its own line.
    # Swallowing it here as well makes the title card read "... PART 1 - Part 1".
    name, part, byline = _rail_packaging(ep)
    import packaging_gate as _pg
    # THE E-BOOK MAY CARRY THE FULL FORM, name + part + the approved line, which is how Hugh titles
    # his ("Trifecta Profits Part 3: The Best $50 Multiple"). It is kept only when every word of it
    # is the board's; anything else is replaced by the title, as always. When it is kept, the line
    # is shown the way that title capitals it, so the cover and the e-book's name match.
    ebook_title = title
    en, ept, eline = _pg.split_title(pack.get("ebook_title") or "")
    if (part and eline and byline and ept == part and _pg.fold(en) == _pg.fold(name)
            and _pg.fold(eline) == _pg.fold(byline)):
        ebook_title, byline = pack["ebook_title"].strip(), eline
    decided = board_names(ep, epj) if _names_apply(ep) else {}
    if decided:                      # from EP73: name, part and line, letter for letter (A44)
        ebook_title, byline = decided[("packaging", "ebook_title")], decided[("packaging", "byline")]
        for block, key in (("packaging", "opening_hook"), ("thumbnail", "part")):
            want = decided.get((block, key))
            if (epj[block].get(key) or None) != (want or None):
                changed.append(f"{block}.{key} {str(epj[block].get(key))[:40]!r} -> {want!r}")
                epj[block][key] = want
    if (pack.get("hook") or "").strip() != name:
        changed.append(f"packaging.hook {pack.get('hook')!r} -> {name!r}")
        pack["hook"] = name
    if (pack.get("byline") or "").strip() != byline:
        changed.append(f"packaging.byline {str(pack.get('byline'))[:60]!r} -> {byline!r}")
        pack["byline"] = byline
    if (cov.get("part") or None) != part:
        changed.append(f"cover.part {cov.get('part')!r} -> {part!r}")
        cov["part"] = part

    setup, payoff = _split_headline(name)
    for block, ka, kb, what in ((cov, "title_setup", "title_payoff", "cover"),
                                (th, "l1", "l2", "thumbnail")):
        joined = " ".join(x for x in (block.get(ka), block.get(kb)) if x).strip()
        # Case and spacing only — the split is layout, the WORDS are the test.
        if joined.upper() != name.upper():
            changed.append(f"{what}.{ka}/{kb} {joined[:48]!r} -> {setup!r} + {payoff!r}")
            block[ka], block[kb] = setup, payoff

    # THE E-BOOK COVER'S ATTRIBUTION is the approved byline plus a standing suffix —
    # EP16, EP17, EP18 and EP19 all carry it to the character, so it is DERIVED here
    # rather than typed per episode. EP20 had the invented strap in front of it, which
    # put the same wrong sentence on one cover twice.
    # ── ONE NAME EVERYWHERE A VIEWER LOOKS ──────────────────────────────────────
    # `check_one_name` compares FOUR places an episode is named, and seating only the
    # hook left three of them behind. It caught EP20 at `youtube_copy` on 11 Aug —
    # correctly, and that is the check earning its keep for the second time.
    #     THE CONVENTION IS EP16-EP19's, READ OFF THEM RATHER THAN INVENTED: the rail's
    # TITLE is the episode's NAME and goes in all four; `packaging.byline` is the short
    # promise line and is a different thing. EP20's writer had them the other way round,
    # which is the whole fault. ⚠️ youtube_title.py's docstring still describes the
    # EP11-EP13 measurement, where the YouTube title came from the byline; its CODE
    # derives from the name, and the code is what runs.
    sys.path.insert(0, str(SKILL_DIR / "scripts"))
    import youtube_title as _yt
    if (epj.get("title") or "").strip() != title:
        changed.append(f"title {str(epj.get('title'))[:40]!r} -> {title!r}")
        epj["title"] = title
    if (pack.get("ebook_title") or "").strip() != ebook_title:
        changed.append(f"packaging.ebook_title {str(pack.get('ebook_title'))[:40]!r} "
                       f"-> {ebook_title!r}")
        pack["ebook_title"] = ebook_title
    # The channel line lives in youtube_title.py and nowhere else — asked for rather
    # than repeated here, so the house form stays a one-line change in one file.
    # A title a PERSON set (packaging.youtube_title_set_by) is kept, and the board's copy of it
    # is the home. Every other episode takes the house form, as always.
    want_yt = _yt.derive(title)
    if _yt.set_by_hand(epj):
        want_yt = (ep.get("youtube_title") or "").strip() or _yt.decided(epj)
    elif _yt.series_head(epj):
        # A40: the board's own title, words and all, exactly as it stands. With no search words on
        # the board yet it is the name alone, and save_youtube_copy asks for them.
        on_board = (ep.get("youtube_title") or "").strip()
        want_yt = on_board if _yt.search_words(on_board) else _yt.series_head(epj)
    if decided:
        want_yt = decided[("packaging", "youtube_title")]
        # The board's own ending on an episode with no part: say whose it is, or the check on the
        # finished YouTube file would ask for the standing line (A34).
        if (_yt.search_words(want_yt) and not _yt.series_head(epj) and not _yt.set_by_hand(epj)):
            pack["youtube_title_set_by"] = "the board"
            changed.append("packaging.youtube_title_set_by -> 'the board'")
    if (pack.get("youtube_title") or "").strip() != want_yt:
        changed.append(f"packaging.youtube_title {str(pack.get('youtube_title'))[:40]!r} "
                       f"-> {want_yt!r}")
        pack["youtube_title"] = want_yt

    # `cover.article_title` (EP65-67): the article's own title leads the small line instead. The
    # cover's builder and assert_packaging_carries_the_rail both prove it is the article's.
    # That longer line wraps, so "with Gordon" is held together, as on EP65's cover.
    article = (cov.get("article_title") or "").strip()
    suffix = _pg.COVER_ATTRIBUTION
    if article:
        suffix = suffix.replace("with Gordon", "with\u00a0Gordon")
    lead = article or byline
    want_attr = f"{lead} · {suffix}" if lead else suffix
    # THE SUFFIX ON ITS OWN IS THE GATE'S OTHER APPROVED FORM, so an episode that carries it keeps
    # it. The big line above already says the byline (Jodie, 20 Sep; EP69, 26 Dec 2026).
    if _pg.fold(cov.get("byline")) == _pg.fold(_pg.COVER_ATTRIBUTION):
        want_attr = cov["byline"].strip()
    if (cov.get("byline") or "").strip() != want_attr:
        changed.append(f"cover.byline {str(cov.get('byline'))[:52]!r} -> {want_attr!r}")
        cov["byline"] = want_attr

    # The strap's break word must be a word of the byline it now carries, or the
    # thumbnail halts on a break point that no longer exists.
    brk = th.get("strap_break_after")
    if brk and brk.lower() not in [w.strip(".,;:—-").lower() for w in byline.split()]:
        changed.append(f"thumbnail.strap_break_after {brk!r} -> null "
                       f"(not a word of the rail's byline)")
        th["strap_break_after"] = None

    if not changed:
        return "packaging already carries the rail's words — nothing re-seated"
    p.write_text(json.dumps(epj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return ("re-seated the packaging FROM THE RAIL (the rail is the home, this file is "
            "the cache): " + "; ".join(changed))


def assert_packaging_carries_the_rail(ep, ep_dir: Path) -> str:
    """Grade the BUILT pages against the two fields on the rail. Raises, or reports.

    ⚠️ THIS IS THE ONE THAT WOULD HAVE CAUGHT EP20, and it is deliberately not the
    same check the builders run. They grade a page against `packaging.*`, which
    catches a builder bug and works for a hand run; this grades the same page against
    the RAIL, which catches the packaging itself being wrong. The seating above is
    supposed to make the two identical — and a check that trusts its own repair to
    have worked is not a check.
    """
    sys.path.insert(0, str(SKILL_DIR / "scripts"))
    import packaging_gate as pg
    # ⚠️ THE HEADLINE IS THE NAME WITHOUT ITS PART, and the part is graded in its own
    # zone against the FULL title. Passing the whole title as the headline's target
    # failed every "Part X" episode: the builders compose the headline from
    # `packaging.hook`, which the seating deliberately strips the part off (EP16's
    # convention), so the gate was asking the picture to say something the design puts
    # on a separate line. EP21 was the first series episode to reach it.
    name, _part, byline = _rail_packaging(ep)
    p = ep_dir / "docs/episode.json"
    epj = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    try:
        article = pg.article_title_for(epj, ep_dir.parent / "docs")
    except ValueError as e:
        raise EngineFlag(f"The small line on the e-book cover is not the article's own title, so "
                         f"nothing has been published. {e}")
    res = pg.check_episode(ep_dir, name, byline, ep.get("title") or "", None, article)
    if res["blockers"]:
        raise EngineFlag(
            "The thumbnail or the title card is not carrying the words on the rail. "
            "Nothing has been published and nothing spent.\n"
            "The words on the RAIL are the approved ones — the fix is in "
            "docs/episode.json, never on the board:\n"
            + "\n".join(f"  - {b}" for b in res["blockers"]),
            blockers=res["blockers"])
    if not res["checked"]:
        return "packaging gate: nothing built yet to grade"
    return (f"packaging gate: {len(res['checked'])} page(s) carry the rail's title and "
            f"byline verbatim, and no word that is in neither")


def author_missing_title(ep_dir: Path) -> str:
    """Author overlay/export/<ep>-title.html when it does not exist yet.

    A1. The title card halted EP11, EP12 and EP13 with `Card TITLE has no clip in
    overlay/clips` — a message that asks a browser operator to write and place an
    HTML page. It fires on every episode and Hugh cannot clear it. It is now
    authored from episode.json, and only a DATA problem halts.
    """
    r = subprocess.run(
        [sys.executable, str(SKILL_DIR / "scripts/author_title_card.py"),
         str(ep_dir / "docs/episode.json"), str(ep_dir / "overlay/export")],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if r.returncode:
        raise EngineFlag(
            "The title card could not be authored from episode.json. This is a DATA "
            "problem, not a missing-file problem — fix the field it names in "
            f"docs/episode.json, then clear this flag.\n{(r.stderr or r.stdout).strip()[-900:]}")
    return (r.stdout or "").strip()


def title_placement_review(ep_dir: Path, png: Path, url: str | None = None):
    """The ONE clearable flag the title card is meant to raise.

    Everything else on the card is substituted from approved fields and the type
    size is measured. `object-position` is the single genuinely per-image value —
    where the hero sits in the 16:9 window — and it cannot be chosen without
    looking at the picture. So the card is authored at the default, RENDERED, and a
    human is asked to look at a PNG rather than to type a coordinate blind.

    Flags once. The marker records that a human has seen it, so clearing the flag
    lets the step through instead of re-raising it forever.

    ⚠️ `url` IS WHAT MAKES THIS FLAG CLEARABLE BY THE PERSON IT IS FOR (3 Aug 2026).
    Until now the message carried a Windows path — `G:\\My Drive\\…\\title-preview.png`
    — and Hugh has no Windows machine with G: mounted. So the one flag in the whole
    build that was designed to be answered from a browser could only be answered by
    someone sitting at this machine. The PNG is now published to the same public
    bucket the cover A/B choices already use, and the board renders it.
    """
    where = url or str(png)
    ask_once(
        ep_dir / "overlay/export", "title-placement-reviewed",
        legacy=ep_dir / "overlay/export/.title-placement-reviewed",   # pre-C3
        message=(
        f"Have a look at the title card: {where}\n"
        "The words are already settled — the headline, the part line and the byline "
        "are the approved packaging, and the type size is measured, not chosen. What "
        "needs your eye is the HERO CROP: whether the horses are framed well in the "
        "16:9 window and every line of text is clear of them.\n"
        "Happy? Clear this flag and the build carries on. Not happy? It is one value "
        'in docs/episode.json — "title_card": {"hero_focus": "center 62%"} — which is '
        "exactly what EP12 needed, because its field sits low in the frame. Say so and "
        "it is one edit and a re-render.") + _heads_note(ep_dir, "cover", "title"))


def title_preview(ep_dir: Path, clip: Path) -> Path:
    """A still of the title card, grabbed from THE CLIP THAT WILL SHIP.

    Not a re-render of the page. Everything on this card animates in over ~2.35s,
    so a screenshot of the page at load shows a half-built card with the byline
    still at opacity 0 — and re-rendering would in any case be a second opinion
    about pixels the video does not use. The frame comes from the rendered clip,
    at the end, where everything has landed.
    """
    out = ep_dir / "overlay/export/title-preview.png"
    dur = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(clip)],
        capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()
    try:
        at = max(0.0, float(dur) - 0.2)
    except ValueError:
        at = 3.0
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-ss", f"{at:.2f}", "-i", str(clip), "-frames:v", "1", str(out)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if not out.is_file():
        raise EngineFlag(
            f"The title card rendered to {clip.name} but a preview frame could not be "
            f"taken from it, so there is nothing to show you. Look at the clip itself, "
            f"then clear this flag.")
    return out


def check_youtube_title(ep_dir: Path, copy_txt: Path) -> str:
    """The gate on the one string a viewer sees first (A6).

    The YouTube title used to be composed at ~86% — long after `title_approved` was
    already true — so it had NO gate at all. It is now DERIVED from
    `packaging.byline`, which is approved at the Words Gate on turn 1, and this
    checks the file a human actually pastes from: one decided title, on line 1, in
    the house form, appearing exactly once.

    EP13 is why. Its copy file offered a recommendation and two alternatives, none
    of which was the title Jodie wanted; she composed her own and nothing wrote her
    decision back to episode.json.
    """
    r = subprocess.run(
        [sys.executable, str(SKILL_DIR / "scripts/youtube_title.py"), "--check",
         str(ep_dir / "docs/episode.json"), str(copy_txt)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    if r.returncode:
        raise EngineFlag(
            "The YouTube copy does not carry ONE decided title. The title is derived "
            "from packaging.byline — approved at the Words Gate — so it is not a "
            "choice to be offered here: a file that asks a question is a halt wearing "
            "a text file's clothes.\n"
            f"{(r.stderr or r.stdout).strip()[-900:]}")
    return (r.stdout or "").strip()


def _count(n: int, noun: str) -> str:
    """'1 thing is' / '3 things are' — the operator's box is written for a person."""
    return f"{n} {noun} is" if n == 1 else f"{n} {noun}s are"


def _qc_hard_fails(report: Path) -> list:
    """The QC report's OWN `## HARD FAILS` lines, in plain English, or [].

    Derived from the report's structure rather than from a list of known failures,
    so a hard fail added to qc_episode.py next month reaches the operator's box on
    the day it is written. Nobody has to remember to add it here (#7).

    Returns [] when the report is missing or has no hard-fail section — which is the
    signal that QC CRASHED rather than judged, and the caller must keep the raw tail
    in that case. A guard that cannot read its input must not invent a verdict.
    """
    try:
        txt = Path(report).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    out, inside = [], False
    for line in txt.splitlines():
        if line.startswith("## "):
            inside = line.strip().upper() == "## HARD FAILS"
            continue
        if inside and line.strip().startswith("- "):
            # drop the machine's own "FAIL:" prefix — it tells a person nothing that
            # the flag around it has not already said.
            out.append(re.sub(r"^-\s*(FAIL:\s*)?", "", line.strip()))
    return out


def _shipping_srt(ep_dir: Path):
    """Which SRT goes out beside the video — (path, one line saying which and why).

    aligned.srt carries timings measured from the audio; generated.srt is
    interpolated from spoken-words.txt and was measured at a mean 5.15s error,
    worst 12.32s. The viewer's captions get the good one, and falling back is
    LOUD — a caption track silently a dozen seconds out is not a small thing.
    """
    aligned = ep_dir / "renders/aligned.srt"
    built = ep_dir / "renders/generated.srt"
    if aligned.is_file():
        return aligned, f"{aligned.name} (timings measured from the audio)"
    if built.is_file():
        return built, ("!! renders/aligned.srt is MISSING, so the shipped captions come "
                       "from the CONSTRUCTED SRT — interpolated, measured at a mean 5.15s "
                       "error and a worst of 12.32s. Run align_to_script and re-assemble "
                       "before these captions go anywhere near a viewer.")
    return None, "!! no SRT found — the video ships with NO captions"


ALIGN_LIMIT_S = 900        # the slowest of 38 real ones took 455 s (measured 29 Dec 2026)


def align_to_script(ep_dir: Path) -> str:
    """Write renders/aligned.srt — OUR words, the AUDIO's timings — at ingest.

    A PROMOTION, not a rewrite: this ran as a scratchpad tool on the night EP13's
    timing fault was found, and is now standing so no episode can be built from the
    constructed SRT by default. It verifies itself after writing and raises rather
    than leaving a half-good timing file where everything downstream would trust it.
    """
    r = proc_tree.run([sys.executable, SKILL_DIR / "scripts/align_to_script.py", ep_dir], timeout=ALIGN_LIMIT_S)
    if r.returncode:
        raise EngineFlag(
            "Could not align the script to the master's audio, so renders/aligned.srt was "
            "NOT written. Everything after this — card entries, the camera moves, the "
            "midroll anchor, b-roll placement — would otherwise fall back to timings "
            "INTERPOLATED from the script rather than measured from the audio, which is "
            "what put eleven of EP13's cards ahead of the words.\n"
            f"{(r.stderr or r.stdout).strip()[-900:]}")
    return (r.stdout or "").strip()


def render_ebook_figures(ep_dir: Path) -> str:
    """Render the e-book figures from the CARD pages — one design, two uses.

    Nothing in the engine ran build_figures.py before this. EP12's twelve figures
    were produced by hand, which is the same shape of gap as the pages the cards
    slice fixed: the engine consumed an artifact it never made.

    Safe to run here, in ASSEMBLING: the figures come from `overlay/export`, which
    `cards_render` filled back in BUILDING. Nothing moves in the locked order.
    """
    r = subprocess.run(
        [sys.executable, str(SKILL_DIR / "scripts/build_figures.py"),
         str(ep_dir / "docs/episode.json"), str(ep_dir / "overlay/export"),
         str(ep_dir / "ebook")],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    flag = capture_check_flag(r.stderr or "") if r.returncode else None
    if flag is not None:
        # card_guard.py stopped it (Jodie, 23 Dec 2026): its own plain words name the figure.
        raise flag
    if r.returncode:
        raise EngineFlag(
            "The e-book figures could not be rendered from the card pages. A figure "
            "maps to a card (episode.json -> figures[]), so this is either a mapping "
            "that names a card with no page or a card page that will not render — "
            "both name themselves below. A book with a hole in it is not shippable, "
            f"which is why this stops here.\n{(r.stderr or r.stdout).strip()[-900:]}")
    return (r.stdout or "").strip()


def hand_over_script_notes(ep_dir: Path, ep) -> str:
    """The board's script notes, put where the e-book reads them, so its "Leave out:" lines are cut there too (A52).

    A file, not an argument, so a book rebuilt by hand cannot quietly print the lines again."""
    notes = str(ep["script_notes"] or "").strip()
    f = ep_dir / "docs" / "script-notes.txt"
    if notes or f.is_file():
        f.write_text(notes + "\n", encoding="utf-8")
    return f"script notes for the e-book: {len(notes.splitlines())} line(s)"


def author_missing_ebook(ep_dir: Path, title: str | None = None) -> str:
    """Author the e-book source page, and RUN THE FIDELITY GATE.

    Two jobs in one call, on purpose. The shell, the layout and the figures are
    templated; the article BODY is editorial and is written at script time. What
    replaces the human read of that body is a machine check that hard-fails on any
    departure from the source article beyond a declared list — see the long note at
    the top of author_ebook.py for Jodie's reasoning, and §0a for why it matters
    that "firstup" and lower-case "joie Denise" survive to print.

    The gate runs on EVERY pass, including passes where nothing is written, because
    it is a gate and not an authoring step.
    """
    r = subprocess.run(
        [sys.executable, str(SKILL_DIR / "scripts/author_ebook.py"),
         str(ep_dir / "docs/episode.json"), str(ep_dir / "ebook"),
         *(["--title", title] if title else [])],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    if r.returncode:
        raise EngineFlag(
            "The e-book could not be built from episode.json and the article body. "
            "This is a DATA problem, not a missing-file problem — the message below "
            "names either the field to fix or the exact word where the body departs "
            f"from the source article.\n{(r.stderr or r.stdout).strip()[-1400:]}")
    return (r.stdout or "").strip()


def _heading_title(ep) -> str | None:
    """The board title the e-book must be headed with, or None where A36 does not apply."""
    sys.path.insert(0, str(SKILL_DIR / "scripts"))
    import ebook_heading                                                 # noqa: PLC0415
    if not ebook_heading.applies(ep.get("ep_number"), ep.get("format")):
        return None
    if not str(ep.get("title") or "").strip():
        raise EngineFlag("The board has no title for this episode, so the e-book has no heading.\n"
                         "The one thing to do: type the title on the board, then clear this flag.")
    return str(ep["title"]).strip()


def assert_ebook_heading(pdf, ep) -> str:
    """Page 2 of the FINISHED book is headed with the board title, or nothing is published (A36)."""
    title = _heading_title(ep)
    if title is None:
        return "e-book heading: the older rule, not checked"
    import ebook_heading                                                 # noqa: PLC0415
    try:
        return ebook_heading.check_pdf(pdf, title)
    except ebook_heading.HeadingError as e:
        raise EngineFlag(
            f"The e-book is finished but its heading is wrong, so it has not been published.\n"
            f"{str(e)[:1].upper()}{str(e)[1:]}.\n"
            f"Clearing this flag builds it again. If it comes back, it is one for Claude Code.")


def _ebook_vocabulary_note() -> str:
    """The class vocabulary, ASKED OF THE CHECKER THAT ENFORCES IT.

    🔴 DERIVED, NOT RESTATED, AND THE FIRST LIVE RUN IS WHY. The brief pointed at
    PP-STANDARDS §E-book and said "use the class vocabulary". The writer produced
    `<p class="kicker">` — the right class on the WRONG ELEMENT — and the fidelity
    gate refused the whole body after 483s and $2.97. Pointing at a document that
    names the classes does not say which element each one attaches to.

    Restating them here by hand would be fault #2 with extra steps: two lists,
    one edit reaching one of them. So it imports author_ebook's own sets. The day
    somebody adds a class, this brief gains it in the same commit.
    """
    try:
        sys.path.insert(0, str(SKILL_DIR / "scripts"))
        import author_ebook as ae
        p = ", ".join(f'<p class="{k}">' for k in ae.P_CLASSES if k)
        div = ", ".join(f'<div class="{k}">' for k in ae.DIV_CLASSES if k)
        img = ", ".join(f'<img class="{k}">' for k in sorted(ae.IMG_CLASSES))
        tbl = ", ".join(f'<table class="{k}">' for k in sorted(ae.TABLE_CLASSES))
        return (
            "THE CLASS VOCABULARY IS CLOSED, AND EACH CLASS BELONGS TO ONE "
            "ELEMENT. A right class on the wrong element is refused:\n"
            f"  - a BARE <p> — the article's own prose, and nothing else\n"
            f"  - editorial paragraphs: {p}\n"
            f"  - divs: {div}\n"
            f"  - figures: {img}\n"
            f"  - a chart the article prints: {tbl} (with tr/th/td inside it)\n"
            "  - headings: h1.section, h2.rule; and blockquote for a quotation\n"
            "Anything else is refused outright — a new class is not a way round "
            "the fidelity check.\n"
            # 🔴 EP19, 9 Aug 2026. The body typed the Curtis Rating Plan's 3x3 grid as
            # an HTML <table> AND placed figure-3 — the card showing that same grid —
            # immediately underneath it. The gate refused the whole body on <td>.
            # It is an understandable move and the vocabulary list alone does not
            # forbid it: the article really does contain a <table>, and §0a says
            # reproduce the article. Nothing said which ELEMENT carries a grid.
            # 🔴 EP26, 15 Aug 2026. This paragraph used to say "there is no <table>
            # in this vocabulary… adding one is refused outright". EP26's article
            # prints THREE staking charts as one 45-row table and points at them by
            # name eleven times, and no card carries 225 cells. The writer had no
            # legal way to keep the chart, so it declared it OMITTED — and the gate
            # refused, rightly. A rule that leaves no legal way to do the right thing
            # has already chosen the wrong one. Both doors are now named.
            "⚠️ A TABLE IN THE ARTICLE IS KEPT — AS A FIGURE, OR AS A CHART TABLE. "
            "It is NEVER dropped, and a table declared in ebook.omit_paragraphs is "
            "refused outright, because the prose points at these charts by name and "
            "a book without them prints sentences about a table the reader cannot "
            "see. There are exactly two ways to keep it, and you pick ONE:\n"
            "  (a) if one of this episode's CARDS already renders the grid, place "
            "that figure's <img> and let it carry the grid — preferred, because the "
            "book then cannot drift from the video;\n"
            "  (b) otherwise DECLARE A SLOT, and the article's own cells are lifted "
            "into it for you:\n"
            '        <table class="chart" data-article-table="1"></table>\n'
            "      Leave it EMPTY. The index is the 1-based position of the table in "
            "the article, and may be omitted when the article has only one; slots "
            "fill the article's tables in order.\n"
            # 🔴 THE EP25 FIGURE RULE, APPLIED TO CHARTS (Jodie, 15 Aug 2026). Note
            # this is NOT "where the article prints it": EP26's page prints the whole
            # 45-row table at the very end, after the sign-off, which would put it four
            # pages from the sentence that sends you to it.
            "📍 PUT THE SLOT BESIDE THE SECTION IT EXPLAINS — immediately after the "
            "first paragraph that names the chart ('Chart B shows the results') — NOT "
            "at the end of the body, and NOT necessarily where the source page prints "
            "the table. A chart is a figure: it goes where it explains something. The "
            "machine works out which paragraph that is, from the chart's own heading "
            "rows and the prose that refers to them, and refuses a chart sitting "
            "anywhere else.\n"
            # 🔴 WHY THIS IS A SLOT AND NOT AN INSTRUCTION TO TYPE (Jodie, 15 Aug
            # 2026). EP26's chart is 201 cells. Asking a writer to transcribe it is
            # asking for a wrong number at some rate above zero — and the cell-for-cell
            # gate would then bounce the whole body, correctly, at ~8 minutes and ~$3
            # a bounce. The gate is a net, and a net you plan to land in is a bad plan.
            "🔴 DO NOT TYPE THE CELLS. A number in this studio is a READING, not a "
            "value: data is LIFTED from the source, never re-typed by a writer. A slot "
            "with rows typed into it is REFUSED. This is the same rule that makes "
            "every figure a render of a motion card rather than fresh art.\n"
            "Do NOT do both (a) and (b). An episode typed a grid AND placed the card "
            "figure of the same grid, and the same nine numbers appeared twice on the "
            "page; the gate refuses that too. And a chart table carries CELLS only — "
            "no <p>, <li> or <img> inside it.\n"
            # 🔴 EP25, 14 Aug 2026. The article is an <ol> of fifty <li>; the body
            # reproduced all fifty tips inside ONE <p>, character for character, and
            # the fidelity gate passed it. The gate now counts the article's numbered
            # paragraphs and refuses a body that does not carry the same number of
            # <li> — so this paragraph is telling the writer what the machine will
            # already insist on, not adding a preference.
            "🔢 WHERE THE ARTICLE PRINTS A NUMBERED LIST, THE BODY REPRODUCES A "
            "NUMBERED LIST. The capture writes such an article's items as its own "
            "numbered paragraphs — '1. …', '2. …' — and each one must become an <li> "
            "inside a SINGLE <ol>, one item per numbered paragraph, in order. Do NOT "
            "write the number into the text: the <ol> prints it. Do not run them "
            "together into a paragraph, and do not split them across two <ol> "
            "elements — the second would restart at 1. An ordinary paragraph is still "
            "a bare <p>; only the numbered items are <li>. A machine counts both, and "
            "one paragraph holding fifty tips is refused however perfect its words.\n"
            "🖼️ AND THE FIGURES GO WITH THE TIP THEY ILLUSTRATE — inside that <li>, "
            "after its words — not in a pile at the end. Each figure renders a card, "
            "that card's trace names the article sentence it came from, and the "
            "machine works out which item that sentence is in and checks the figure "
            "is there. EP25 put all six at the end, where a picture of the betting "
            "bank sat thirty-nine tips after the tip about the betting bank.\n\n")
    except Exception:                                  # noqa: BLE001
        return ""      # the brief is still usable; the gate still holds


def _card_craft_note() -> str:
    """What a card is FOR, said to the writer before it is told what a card may contain.

    The full rules have one home, the pp-motion-graphics skill; these are the five that EP65's
    first cards broke (Jodie, 24 Dec 2026), so they are said here as well as pointed at."""
    return (
        "WHAT A MOTION CARD IS FOR. READ FIRST, and follow over anything older that says "
        "every number gets a card:\n"
        f"  - {REPO_DIR / '.claude/skills/pp-motion-graphics/SKILL.md'} — the motion-graphics "
        "rules\n"
        f"  - {REPO_DIR / '.claude/skills/pp-episode-script/SKILL.md'} — section 4G\n"
        "Then: (1) a card ONLY where a picture adds something the words cannot — could a "
        "viewer get the point with the sound off? If not, no card; a beat may carry none. "
        "(2) ONE RELATIONSHIP per card, drawn. (3) The headline is the TAKEAWAY in our own "
        "words, not a topic and not a phrase from the article. (4) ONE large orange payoff. "
        "(5) NEVER a chopped-up sentence: no card carries words the presenter is saying. "
        "Reach for a block marked PICTURE first. Every figure and qualifier still traces.\n\n")


def _card_vocabulary_note() -> str:
    """The card vocabulary, ASKED OF author_cards, WHICH ENFORCES IT.

    🔴 DERIVED, NOT RESTATED, for the reason the e-book brief learned the hard
    way: a brief that points at a document naming the vocabulary does not say
    which value goes where, and a brief that restates it is a second list nobody
    updates. EP16 carried TWENTY schema and job faults written from memory of
    exactly this vocabulary — four jobs, a job->block map, per-block schemas with
    required/optional/list keys, enums, and "every declared key must be PRESENT,
    null if empty". That is not an argument for trying harder. It is the argument
    for handing the writer the real thing.
    """
    try:
        sys.path.insert(0, str(SKILL_DIR / "scripts"))
        import author_cards as ac
        blocks = sorted(f[:-5] for f in os.listdir(os.path.join(ac.CARDS_DIR, "blocks"))
                        if f.endswith(".html"))
        lines = [
            "THE CARD VOCABULARY IS CLOSED. These are the real values, read from "
            "the code that enforces them — not a summary:\n",
            f"  jobs: {', '.join(ac.JOBS)}   (every card declares exactly one)",
            "  a job constrains which block may render it:",
        ]
        for job, allowed in ac.JOB_BLOCKS.items():
            lines.append(f"    {job:<8} -> "
                         + ("any block" if allowed is None else ", ".join(sorted(allowed))))
        lines.append(f"  blocks available: {', '.join(blocks)}, or \"bespoke\" for a "
                     "hand-authored page (say why in detail)")
        lines.append(f"  R3 CAP: at most {ac.MAX_ASSERTION*100:.0f}% of content cards may "
                     f"use {', '.join(sorted(ac.ASSERTION_BLOCKS))} — measured on the "
                     "BLOCK, never on the declared job, because relabelling does not "
                     "change a picture")
        lines.append(f"  a {', '.join(sorted(ac.LIST_BLOCKS))} claiming job 'relate' must "
                     "also carry relates_to, naming what its items connect to")
        lines.append("\n  EACH BLOCK'S OWN SCHEMA — every declared key must be PRESENT, "
                     "with explicit null for a slot you mean to leave empty. A MISSING "
                     "key halts, because null records a decision and absence records "
                     "nothing:")
        for b in blocks:
            s = ac.load_block(b)["schema"]
            req = ", ".join(s.get("required", [])) or "-"
            opt = ", ".join(s.get("optional", [])) or "-"
            lst = ""
            for name, spec in (s.get("lists") or {}).items():
                f = spec.get("fields")
                lst += (f"\n      list {name}: {spec.get('min',1)}-{spec.get('max',99)} items"
                        + (f", fields {f}" if f else ", plain strings"))
                for k, vals in (spec.get("enum") or {}).items():
                    lst += f", {k} must be one of {vals}"
                for k in spec.get("numeric", []):
                    lst += f", {k} must be a bare number"
                for k in spec.get("numeric_or_null", []):
                    lst += f", {k} must be a bare number, or null for an open end"
                for k in spec.get("ordinal", []):
                    lst += f", {k} is a finishing position its traced sentence must SAY"
                if spec.get("cells"):
                    lst += f", and a list inside each item: {json.dumps(spec['cells'])}"
            pic = f"  PICTURE — {s['note']}" if s.get("look") else ""
            lines.append(f"    {b}: required [{req}]  optional [{opt}]{lst}{pic}")
        return "\n".join(lines) + "\n\n"
    except Exception:                                  # noqa: BLE001
        return ""      # the brief is still usable; the gates still hold


def autofit_cards(ep_dir: Path) -> str:
    """Step the type down until the rendered card fits. Runs BETWEEN authoring and
    checking, because it exists to stop `card_check` halting over type size.

    THE HALT CLASS THIS REMOVES IS A NEW ONE, and it matters that it is named
    separately: the four halts 1d closed were all "NOTHING WAS AUTHORED" — an episode
    arrived without pages and the engine asked a browser operator to write HTML. This
    is "THE AUTO-AUTHORED CONTENT DOES NOT FIT": the pages exist, the words are right,
    every figure is traced, and the type is two points too big for its box. Hugh can
    clear the first class about as well as the second — not at all — so it counts, but
    it is a different failure and hiding it inside the old number would flatter the
    road-to-Hugh figure.

    Two episodes hit it before it was fixed: EP12 by hand (the 130->126px and 26->24px
    nudges) and EP13 three times in one episode.

    A card that still will not fit at the floor is a REAL halt and autofit says so —
    the words are longer than the design can hold, which is a human choice between the
    words and the layout, not something to shrink away.
    """
    def _fit():
        return subprocess.run(
            [sys.executable, str(SKILL_DIR / "scripts/autofit_cards.py"),
             str(ep_dir / "overlay/export")],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=900)

    r = _fit()
    rescued = ""
    if r.returncode:
        # 🔴 BEFORE ASKING, TRY THE OTHER FRAME (EP23 C21, 12 Aug 2026). The halt below
        # says the choice is "between the words and the layout" — and on C21 it was
        # neither. The card was authored `fullscreen` while its five sibling
        # minor-track slates were all `panel-push`; the cell block is bottom-anchored,
        # so tightening moved it DOWN and its bottom edge never left the logo chip. In
        # panel-push it fit at full size with not one word changed.
        #     Same shape as --apply-broll: the tool can TRY the sibling frame and
        # MEASURE the answer, so stopping to ask is the waste. Making a card consistent
        # with its siblings is not a design choice. layout_rescue refuses anything that
        # needs shrinking, changes a word, or fails card_check, and restores the exact
        # bytes when it refuses — so a rescue that does not hold leaves this untouched
        # and the halt below still fires.
        res = subprocess.run(
            [sys.executable, str(SKILL_DIR / "scripts/layout_rescue.py"),
             str(ep_dir), "--apply"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=1800)
        out_res = (res.stdout or "") + (res.stderr or "")
        if "SWAPPED" in out_res:
            rescued = "\n".join(l for l in out_res.splitlines()
                                if l.strip().startswith(("SWAPPED", "fullscreen ->",
                                                         "panel-push ->")))
            r = _fit()          # re-measure: the swap has to stand on its own
    if r.returncode:
        # 🔴 THIS MESSAGE USED TO NAME A CAUSE IT HAD NOT ESTABLISHED, and CLAUDE.md
        # fault #6 quotes it as the canonical example. It read: "the words are right and
        # every figure is traced — the content is simply longer than the design can hold.
        # That is a choice between the words and the layout, and it is yours, not the
        # build's."
        #     EP35 C15, 20 Aug 2026, PROVED IT WRONG. Nothing was too long. The card's
        # orange label was 1545px wide on a 1512px row — the label ALONE was wider than
        # the row — because `.tag` was `flex:none` and could take the whole of it. All
        # three fact boxes were pushed clean off the right-hand edge; the rendered card
        # showed a big orange banner and none of its content. It was a BUILD FAULT in a
        # shared block, and the halt had spent ten and a half hours telling Jodie it was
        # her choice between her words and the layout.
        #     Worse than useless: had she shortened the words, the card would still have
        # been broken, and she would have learned a superstition. That is fault #6's
        # whole argument — a wrong cause is worse than no cause, because the operator's
        # next action appears to fix it.
        # SO: SAY WHAT WAS SEEN · LIST WHAT IT COULD BE, ASSERTING NONE · SAY PLAINLY
        # WHETHER A RETRY HELPS. And the measurement goes to the RUN LOG, not to her —
        # different readers, and the same text cannot serve both (PP-operator-box-rule).
        detail = (r.stdout or r.stderr).strip()
        print("    cards_render halt — the full autofit report follows, for the log "
              "(the operator's flag carries the plain-English version):")
        for _line in detail.splitlines():
            print(f"      {_line}")
        # 🔴 ONLY THE CARDS THAT FAILED — AND IT USED TO BE EVERY CARD MENTIONED.
        # (EP37, 23 Aug 2026.) This scraped `-cNN-` out of the WHOLE report, so every
        # filename autofit merely printed was named in the halt — including the ones it
        # had just SUCCESSFULLY FITTED. EP37's flag read "Card 12, 14 will not fit"; the
        # report above it says, in its own words, "✓ ep37-c14 — fitted in 6 step(s)".
        # C14 was fine. A diagnosis that starts from that flag starts by investigating a
        # card that has nothing wrong with it.
        #     Fault #1: the text of a report is a proxy for what the tool concluded. The
        # tool marks its failures with ✗ and says "STILL DOES NOT FIT"; read THAT.
        failed_lines = [ln for ln in detail.splitlines()
                        if "✗" in ln or "STILL DOES NOT FIT" in ln]
        cards = sorted({m.upper()
                        for ln in failed_lines
                        for m in re.findall(r"-(c\d+)-", ln, re.I)})
        which = (f"Card {', '.join(c.lstrip('cC').lstrip('0') or '0' for c in cards)}"
                 if cards else "A card")
        flag = EngineFlag(
            f"{which} will not fit on screen, and I could not fix it with anything I am "
            f"allowed to change on my own.\n"
            f"\n"
            f"WHAT I TRIED:\n"
            f"  - stepping the type down as small as the design permits — it still did "
            f"not fit\n"
            f"  - laying the card out in the other frame — that did not rescue it either\n"
            f"\n"
            f"WHAT IT COULD BE. I have NOT established which, and I am not guessing:\n"
            f"  - a label or heading on the card may be far longer than that slot was "
            f"drawn for, leaving too little room for everything beside it\n"
            f"  - there may be one box or row too many for the space\n"
            f"  - the words themselves may genuinely be longer than this design holds\n"
            f"\n"
            f"WILL RETRYING HELP? No. The same words measure the same every time, so "
            f"clearing this and letting it run again will stop in exactly the same "
            f"place. Something has to change first — and it may well be the studio's "
            f"end rather than your words, so it is worth someone looking before you "
            f"rewrite anything.")
        flag.measured = "\n".join(failed_lines and detail.splitlines())   # for the card fixer
        raise flag
    out = (r.stdout or "").strip()
    return (f"a card was moved to its siblings' frame — {rescued.strip()}\n{out}"
            if rescued else out)


def author_missing_cards(ep_dir: Path) -> str:
    """Author every card page that does not exist yet. Halts are human-shaped.

    author_cards.py exits 2 when a guard fires (unknown block, missing key,
    untraceable figure). That is a real halt and it is kept — but it names the
    card and the key, so it is something a person can act on, unlike "stage the
    pages yourself".
    """
    script = SKILL_DIR / "scripts/author_cards.py"
    r = subprocess.run(
        [sys.executable, str(script), str(ep_dir / "docs/episode.json"),
         str(ep_dir / "overlay/export")],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    if r.returncode:
        raise EngineFlag(
            "The card pages could not be authored from episode.json. This is a DATA "
            "problem, not a missing-file problem — fix the field it names in "
            f"docs/episode.json, then clear this flag.\n{(r.stderr or r.stdout).strip()[-900:]}")
    return (r.stdout or "").strip()


def ep_folder(ep) -> str:
    """Working folder name for an episode (bare stem until the Stage-8 rename)."""
    nn = ep.get("ep_number")
    return f"PP-EP{int(nn):02d}" if nn is not None else f"PP-EP-{ep['id'][:8]}"


# --- the §4a source-article capture: ONE LOOKUP, EVERY CALLER ----------------
#
# The capture is the article's own words, saved to PP Videos/docs before anything
# is written from it. FOUR things read it — author_ebook's fidelity gate,
# author_cards' trace check, preflight_cards' marker check, and the episode.json
# commission — and the drafting pass will be the fifth.
#
# 🔴 IT LIVES HERE BECAUSE A SECOND COPY OF A GLOB IS A SECOND THING TO GET WRONG.
# This pattern was written inline inside _commission_episode_json. Adding the
# script's own precondition by copying those three lines would be fault #2 exactly
# — one value in two places, and the fix reaching one reader. The MESSAGES differ
# per caller, on purpose (see below); the LOOKUP does not.
#
# ✅ AND THE GLOB IS ANCHORED, WHICH IS NOT AN ACCIDENT. `EP{nn:02d}-source-article-*`
# zero-pads and carries a literal `-source-article-` immediately after the number,
# so EP01 cannot match EP10's capture and EP09 cannot match EP98's. That is fault
# #0a — the bug that made two outro audits confidently wrong — and it is closed by
# the shape of the pattern rather than by anybody remembering.
def find_capture(pp: Path, ep_number) -> Path | None:
    """The episode's source-article capture, or None. Deterministic when several
    match (sorted, first) so two callers never disagree about which one it is."""
    hits = sorted((Path(pp) / "docs").glob(
        f"EP{int(ep_number):02d}-source-article-*.md"))
    return hits[0] if hits else None


def assert_capture_for_script(pp: Path, ep_number) -> Path:
    """The capture, or HALT. The precondition the drafting pass runs on.

    ⚠️ THE WORDING IS THE SCRIPT'S OWN, AND THAT IS DELIBERATE. The episode.json
    commission raises its own sentence for the same missing file, because the two
    are met at different moments and a message that tries to serve both is wrong
    for whichever it was not written for (the same reasoning `_script_checks`
    already carries). The FILE LOOKUP is shared; the ENGLISH is not.

    A19: this halt is the STUDIO's, not the operator's — nobody holding a browser
    can capture an article. The drafting pass therefore CATCHES this and writes it
    to the run log rather than badging Jodie's queue with a job she cannot do
    (docs/DESIGN-the-pre-claim-drafting-pass.md §4).
    """
    cap = find_capture(pp, ep_number)
    if cap is None:
        raise EngineFlag(
            "The article for this episode hasn't been captured yet, so there is "
            "nothing to write the script from. Nothing has been written.\n"
            "The capture is the article's own words, saved before the script is "
            "drafted. It isn't there yet.\n"
            "Retrying will not help until the article has been captured.")
    return cap


# ==========================================================================

# THE -youtube.txt HOUSE FORM: ONE HOME, READ BY BOTH SIDES (4 Sep 2026).
#
# The banners that cut the description out of the file live in
# docs/youtube-copy-form.json — the same shape as docs/house-form.json for the title.
# The reader below takes them from there; so does the mock writer; and the commissioned
# writer reads them through the kit, which engine/test_youtube_copy_banners.py holds to
# the same file. Nothing in this module spells a banner.
YOUTUBE_COPY_FORM = REPO_DIR / "docs/youtube-copy-form.json"


def youtube_copy_form() -> dict:
    """The banners, the rule and the floor. Read on every call: it is one small file,
    and a cached copy would be a second source of truth with a lifetime of its own."""
    return json.loads(YOUTUBE_COPY_FORM.read_text(encoding="utf-8"))


_DASHES = str.maketrans({c: "-" for c in "‐‑‒–—―−"})


def _banner_key(line: str) -> str:
    """What a line IS once its dressing is removed — the `===` fence either side, the
    spacing, the case, and whichever dash a keyboard produced. Two lines with the same
    key are the same banner. A line that merely BEGINS with a banner's first word is not
    (that prefix match is what read EP39's and EP45's notes as the description). A bare
    rule (`=====`) keys to '' and can never match anything."""
    s = line.strip().strip("=-─_ \t").strip()
    return " ".join(s.translate(_DASHES).split()).casefold()


def _is_rule(line: str) -> bool:
    s = line.strip()
    return len(s) >= 3 and len(set(s)) == 1 and s[0] in "=-─_"


def render_youtube_copy(title: str, description: str, notes: str) -> str:
    """A -youtube.txt in the house form — the ONE shape pasteable_description reads.

    The mock provider writes with it, and a fixture built with it cannot drift from
    the reader, because both took the banners from the same file a moment ago."""
    f = youtube_copy_form()
    return "\n".join([title.strip(), "", f["description_banner"], f["rule"], "",
                      description.strip(), "", "", f["rule"], f["notes_banner"], f["rule"],
                      "", notes.strip(), ""])


def pasteable_description(text: str) -> str:
    """The part of a -youtube.txt file a human actually pastes — or an EngineFlag.

    The file carries THREE things: the derived title on line 1, the description under
    the DESCRIPTION banner, and the NOTES block under the NOTES banner. Only the middle
    one belongs in the rail column: `youtube_copy` is rendered straight onto the publish
    card, and putting the notes there shows Jodie two thousand words of hashtag
    reasoning where the description should be.

    🔴 THIS FUNCTION REFUSES. IT DOES NOT GUESS. (4 Sep 2026.)
    It used to take any line that BEGAN with "DESCRIPTION" as the banner, any later line
    that began with "NOTES" as the end, and — its own docstring said so — "if the
    banners are not there, return the whole file". The writer had never been told to
    emit a banner. So for eight episodes it returned whatever it found: the WHOLE FILE
    for EP38 and EP40–44 (the notes glued onto the description on six publish cards),
    and a mid-sentence FRAGMENT of the notes for EP39 and EP45, because a sentence in
    the notes began "DESCRIPTION CARRIES A CURLY APOSTROPHE". The rail's 1000-character
    floor caught EP45's fragment (99 chars) and passed EP39's (4,668). A check that only
    catches one shape of a fault is the shape of failure this studio keeps meeting.

    A description is accepted only when ALL of these hold; anything else raises an
    EngineFlag whose `.blockers` name the lines, for the run log:
      · exactly one DESCRIPTION banner and exactly one NOTES banner, in that order,
        matched as WHOLE LINES against docs/youtube-copy-form.json (the fence, the case
        and the kind of dash are forgiven; the words are not);
      · the DESCRIPTION banner sits at the top — nothing above it but the title line,
        blanks and rules — so the description begins where the file begins;
      · the text between the banners clears the form's floor (the rail's own 1000).
    """
    form = youtube_copy_form()
    lines = text.replace("\r\n", "\n").split("\n")
    banners = {"DESCRIPTION": form["description_banner"], "NOTES": form["notes_banner"]}
    found = {name: [i for i, ln in enumerate(lines) if _banner_key(ln) == _banner_key(b)]
             for name, b in banners.items()}
    problems = []
    for name, idx in found.items():
        if not idx:
            problems.append(f"no {name} banner: no line reads {banners[name]!r}")
        elif len(idx) > 1:
            problems.append(f"the {name} banner appears {len(idx)} times (lines "
                            f"{', '.join(str(i + 1) for i in idx)}); it must appear once")
    if not problems:
        d, n = found["DESCRIPTION"][0], found["NOTES"][0]
        if n <= d:
            problems.append(f"the NOTES banner (line {n + 1}) sits above the DESCRIPTION "
                            f"banner (line {d + 1})")
        if d == 0 or not lines[0].strip():
            problems.append("line 1 must be the title, alone")
        stray = [i for i in range(1, d) if lines[i].strip() and not _is_rule(lines[i])]
        if stray:
            problems.append(
                f"the DESCRIPTION banner is on line {d + 1}, not at the top of the file: "
                f"line {stray[0] + 1} above it holds text ({lines[stray[0]].strip()[:60]!r})")
    if not problems:
        body = lines[d + 1:n]
        while body and (not body[0].strip() or _is_rule(body[0])):
            body.pop(0)
        while body and (not body[-1].strip() or _is_rule(body[-1])):
            body.pop()
        desc = "\n".join(body).strip()
        floor = int(form["min_description_chars"])
        if len(desc) < floor:
            problems.append(f"the description between the banners is {len(desc)} "
                            f"characters; the floor is {floor} — a real description runs "
                            f"past it")
        else:
            return desc
    raise EngineFlag(
        "The YouTube words file is not laid out the way the kit's File layout section "
        "requires, so the description could not be cut out of it honestly — and nothing "
        "was written to the publish card. Fix the file's layout (the title alone on "
        "line 1, then the DESCRIPTION banner, the description, then the NOTES banner, "
        "spelled exactly as the kit shows) and clear this flag. Retrying without "
        "changing the file will not help.", blockers=problems)


class MockProvider:
    """Pretend externals. Artifacts are small text files under .mock/ so every
    step has a real, checkable output path — same shape as a real run."""

    name = "mock"

    def __init__(self, mock_root: Path):
        self.root = mock_root
        self.step_secs = float(os.environ.get("MOCK_STEP_SECS", "1.5"))
        self._fail_always = os.environ.get("MOCK_FAIL_STEP", "")
        self._fail_once = os.environ.get("MOCK_FAIL_ONCE", "")
        self._failed_once: set[str] = set()

    def maybe_fail(self, step: str):
        if self._fail_always == step:
            raise RuntimeError(f"injected failure in {step} (MOCK_FAIL_STEP)")
        if self._fail_once == step and step not in self._failed_once:
            self._failed_once.add(step)
            raise RuntimeError(f"injected one-off failure in {step} (MOCK_FAIL_ONCE)")

    def _artifact(self, folder: str, rel: str, note: str) -> str:
        p = self.root / folder / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        # A .png stub used to be a text file with a .png name. The end card
        # composites overlay/export/ebook-cover.png, so a fake one renders as an
        # alt-text box and the mock stops resembling a real run. Copy a real
        # image instead — it costs nothing and keeps the mock honest.
        #
        # A cover gets a PORTRAIT placeholder at the real 1:1.414 ratio. This is
        # not fussiness: the end card sizes itself from the cover, and a square
        # stand-in pushed its text out to x=2441 on a 1920px card — card_check
        # caught it, which is exactly what it is for.
        src = SKILL_DIR / "assets/pp-logo-on-dark.png"
        name = Path(rel).name
        if "cover" in name and rel.endswith(".png"):
            src = REPO_DIR / "engine/testdata/mock-ebook-cover.png"
        elif name.startswith("hero") and rel.endswith(".png"):
            # A real photograph, so the cover the mock builds is a cover: the
            # template scrims the hero and sets white type over it, and a
            # transparent logo would leave white-on-white that no geometric
            # check can see.
            src = SKILL_DIR / "assets/marketing-hero.png"
        if rel.endswith(".png") and src.is_file():
            shutil.copyfile(src, p)
        else:
            p.write_text(f"mock artifact: {note}\n", encoding="utf-8")
        return str(p)

    def _work(self):
        time.sleep(self.step_secs)

    # -- plan / credits ------------------------------------------------------
    def broll_plan(self, ep) -> list[str]:
        n = int(os.environ.get("MOCK_BROLL_CLIPS", "3"))
        return [f"broll-{i:02d}" for i in range(1, n + 1)]

    def broll_staged(self, ep, clip: str) -> bool:
        return False                       # mock always "generates"

    def balance(self) -> float:
        return float(os.environ.get("MOCK_BALANCE", "100"))

    def clip_cost(self, ep) -> float:
        return 4.0                         # pretend per-clip credits

    def cover_cost(self, ep) -> float:
        return 4.0                         # two pretend heroes @ 2 credits

    # -- steps ---------------------------------------------------------------
    def fetch_script(self, ep, write=True):
        """Pretend Doc read. Deterministic text so the drift check is stable."""
        self.maybe_fail("script_sync")
        self._work()
        text = (f"Mock script for {ep_folder(ep)}.\n"
                "Gordon says a few plain, wry Australian words about the form.\n")
        if write:
            self._artifact(ep_folder(ep), "docs/spoken-words.txt", "from mock Doc")
            p = self.root / ep_folder(ep) / "docs/spoken-words.txt"
            p.write_text(text, encoding="utf-8")
        return text, sha256_text(text), "the mock Doc"

    def audit_inputs(self, ep) -> dict:
        self.maybe_fail("audit_inputs")
        self._work()
        folder = ep_folder(ep)
        for sub in ("docs", "renders", "overlay/export", "overlay/clips",
                    "broll", "ebook", "thumbnail", "output"):
            (self.root / folder / sub).mkdir(parents=True, exist_ok=True)
        # A REAL episode.json, carrying block/content{}/trace{} exactly as a real
        # one must. Scaffolding the old shape would let a mock run prove the
        # render side works while hiding that a real episode arrives without the
        # fields the authoring needs — which is the trap this step exists to head
        # off. The source article goes beside it so trace-or-halt really runs.
        fixture = REPO_DIR / "engine/testdata/mock-episode.json"
        shutil.copyfile(fixture, self.root / folder / "docs/episode.json")
        (self.root / "docs").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_DIR / "engine/testdata/mock-source-article.md",
                        self.root / "docs/mock-source-article.md")
        # The e-book article BODY, as if written at script time. It is editorial —
        # the article reproduced near-verbatim — so the engine never authors it; it
        # gates it. Scaffolding it here is the mock standing in for the create step,
        # exactly as it stands in for the Script Gate and the started render.
        shutil.copyfile(REPO_DIR / "engine/testdata/mock-ebook-body.html",
                        self.root / folder / "ebook/body.html")
        self._artifact(folder, "docs/spoken-words.txt", "script")
        return {"folder": folder}

    def submit_broll(self, ep, clip: str) -> str:
        self.maybe_fail("broll_submit")
        self._work()
        return f"mock-hf-{clip}-{uuid.uuid4().hex[:8]}"

    def poll_broll(self, ep, clip, job_id, polls_so_far):
        self.maybe_fail("broll_collect")
        self._work()
        if polls_so_far < 1:
            return None
        return self._artifact(ep_folder(ep), f"broll/{clip}.mp4", f"job {job_id}")

    def render_ebook_cover(self, ep, choice="A") -> str:
        """Real authoring and a real render, like render_cards — local only.

        Faking this would leave the thing this slice changed unproven: that a
        clean folder with no cover.html now produces a cover instead of a halt
        telling a browser operator to stage one.
        """
        self.maybe_fail("ebook_cover")
        f = ep_folder(ep)
        d = self.root / f
        src = d / "ebook/cover-src/cover.html"
        cover = d / "ebook/cover.png"
        self._artifact(f, "ebook/cover-src/hero.png", f"active hero = {choice}")
        report = author_missing_cover(d)
        w, h = cover_canvas(src)
        try:
            self.run([sys.executable, SKILL_DIR / "scripts/render_still.py",
                      src, cover, str(w), str(h)], cwd=d, timeout=300)
            self.run([sys.executable, SKILL_DIR / "scripts/cover_check.py",
                      src, str(w), str(h)], cwd=d, timeout=180)
        except RuntimeError as e:
            raise EngineFlag(f"Mock cover render failed: {str(e)[-700:]}")
        (d / "overlay/export").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cover, d / "overlay/export/ebook-cover.png")
        print(f"    [mock] {report} — rendered {w}x{h}, cover_check clean")
        return str(cover)

    def render_cards(self, ep) -> list[str]:
        """The one mock step that does REAL work, on purpose.

        Authoring and rendering cards is local Chromium — no credits, no network,
        nothing external. Faking it would mean the mock could not prove the thing
        1d changed: that a clean folder with no card pages now produces cards
        instead of a halt a browser operator cannot clear.
        """
        self.maybe_fail("cards_render")
        f = ep_folder(ep)
        d = self.root / f
        export = d / "overlay/export"
        export.mkdir(parents=True, exist_ok=True)
        added = stage_card_furniture(export)
        hero = stage_title_hero(d)
        report = author_missing_cards(d)
        # The title card too — same order as real. The mock exists to prove that a
        # clean folder produces cards instead of a halt, and TITLE was the last
        # halt in that class, so leaving it out would make the mock lie.
        title = author_missing_title(d)
        fit = autofit_cards(d)          # same order as real: author -> fit -> check
        try:
            self.run([sys.executable, SKILL_DIR / "scripts/card_check.py", export],
                     cwd=d, timeout=600)
            self.run([sys.executable, SKILL_DIR / "scripts/render_cards_batch.py",
                      export, d / "overlay/clips"], cwd=d, timeout=900)
        except RuntimeError as e:
            raise EngineFlag(f"Mock card render failed: {str(e)[-700:]}")
        print(f"    [mock] staged {len(added)} furniture file(s); {report}")
        print(f"    [mock] {hero}")
        print(f"    [mock] {title}")
        print(f"    [mock] {fit}")
        return sorted(str(p) for p in (d / "overlay/clips").glob("*.mp4"))

    # The mock has no public bucket and no board to render on, so it publishes
    # nothing and reviews nothing. Present so `--mock` exercises the same call
    # shape as the real run rather than dying on a missing attribute.
    def publish_title_preview(self, ep):
        return None

    def title_placement_review_for(self, ep, url=None):
        return None

    def run(self, args, cwd, timeout=None, tail=800):
        r = subprocess.run([str(a) for a in args], cwd=str(cwd), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=timeout or 600)
        if r.returncode != 0:
            raise RuntimeError(f"{Path(str(args[1])).name} exited {r.returncode}: "
                               f"…{(r.stderr or r.stdout or '').strip()[-tail:]}")
        return r

    def collect_master(self, ep, url):
        return self._artifact(ep_folder(ep), "renders/presenter-master.mp4",
                              f"HeyGen master for {ep.get('heygen_name')}")

    def poll_heygen(self, ep, polls_so_far):
        self.maybe_fail("heygen_download")
        self._work()
        if polls_so_far < 1:
            return None
        return self._artifact(ep_folder(ep), "renders/presenter-master.mp4",
                              f"HeyGen master for {ep.get('heygen_name')}")

    def build_shot_map(self, ep) -> str:
        self.maybe_fail("shot_map")
        self._work()
        return self._artifact(ep_folder(ep), "renders/shot-map.json", "shot map + SRT")

    def publish_artefact(self, ep, local) -> str:
        """Mock: a plausible https URL, nothing uploaded. Present so a step that
        publishes cannot NameError on the mock path — the exact fault
        test_step_call_sites.py exists to catch."""
        self._work()
        return (f"https://mock.invalid/episode-assets/{ep_folder(ep)}/"
                f"{Path(local).name}")

    def publish_cover_lowres(self, ep):
        """Mock: same lookup as the real one (the file IS made for real by
        build_web_copies), a plausible https URL, nothing uploaded. None if no file."""
        if not cover_lowres_file(self.dir(ep)).is_file():
            return None
        self._work()
        return f"https://mock.invalid/episode-assets/{cover_lowres_object(ep)}"

    def make_covers_ab(self, ep):
        self.maybe_fail("covers_ab")
        self._work()
        f = ep_folder(ep)
        self._artifact(f, "ebook/cover-src/hero-a.png", "generated hero A")
        self._artifact(f, "ebook/cover-src/hero-b.png", "generated hero B")
        return (self._artifact(f, "thumbnail/cover-A.png", "cover option A"),
                self._artifact(f, "thumbnail/cover-B.png", "cover option B"))

    def assemble_passA(self, ep) -> str:
        self.maybe_fail("assemble_passA")
        self._work()
        return self._artifact(ep_folder(ep), "overlay/_passA.mp4", "pass A base motion")

    def assemble_passB(self, ep) -> str:
        self.maybe_fail("assemble_passB")
        self._work()
        return self._artifact(ep_folder(ep), "output/FINAL.mp4", "pass B final")

    def self_qc(self, ep, final_path) -> str:
        self.maybe_fail("self_qc")
        self._work()
        return self._artifact(ep_folder(ep), "output/QC-REPORT.md", "self-QC passed")

    def build_ebook(self, ep) -> str:
        """Real authoring, real figures, a real PDF — like the cover and the cards.

        Every part of this is local: Chromium renders the figures from the card
        pages, and WeasyPrint renders the PDF. No credits, no network. Faking it
        would leave the thing this slice changed unproven — that a clean folder
        with no e-book source produces a book instead of a halt asking a browser
        operator to write HTML, and that the fidelity gate really runs.
        """
        self.maybe_fail("ebook_pdf")
        f = ep_folder(ep)
        d = self.root / f
        print(f"    [mock] figures: {render_ebook_figures(d)}")
        print(f"    [mock] {author_missing_ebook(d)}")
        src = d / "ebook" / f"{f}-ebook-source.html"
        out = d / "output" / f"{f}-ebook.pdf"
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.run([sys.executable, SKILL_DIR / "scripts/build_ebook.py", src, out],
                     cwd=d, timeout=600)
        except RuntimeError as e:
            raise EngineFlag(f"Mock e-book build failed: {str(e)[-700:]}")
        return str(out)

    # ── THE FIVE THE MOCK COULD NOT ANSWER (11 Aug 2026) ────────────────────
    # Found by test_step_call_sites' new "every provider method a step calls exists
    # on BOTH providers" case, which was added after step_web_copies called a method
    # that existed only at module level. These five were ALREADY missing and had been
    # for as long as their call sites existed: a mock run reaching any of them
    # AttributeErrors, which is EP15's fault exactly — the fault this suite was born
    # for. They are answered here in the mock's own idiom: real enough to have a
    # checkable output path, cheap enough to cost nothing.

    def dir(self, ep) -> Path:
        """Same contract as the real one: where this episode's folder is."""
        return self.root / ep_folder(ep)

    def broll_contact(self, ep, files) -> str:
        self._work()
        return self._artifact(ep_folder(ep), "output/qc/broll-contact.png",
                              f"contact sheet of {len(list(files))} b-roll still(s)")

    def record_cover_rejection(self, ep):
        """A rejection is a RECORD, not a convention (E16 part 2) — so the mock
        writes one rather than returning nothing and letting the caller believe it."""
        self._work()
        return self._artifact(ep_folder(ep), "ebook/cover-src/.rejected",
                              "the pair on offer was turned down")

    def grey_racing_clips(self, ep) -> list[str]:
        return []                          # the mock's clips are not pictures

    def readable_clips(self, ep) -> dict:
        return {}

    def paint_clip(self, ep, clip: str) -> bool:
        return False                       # the mock's clips are not pictures

    def replace_clip(self, ep, clip: str, why: list) -> str | None:
        return None

    def put_back_clip(self, ep, clip: str) -> str | None:
        return None

    def save_spare_clips(self, ep) -> list[str]:
        return []

    def cards_ready_for_the_film(self, ep) -> None:
        self._work()                       # the mock commissions nobody

    def regenerate_covers(self, ep, note: str = "", rejected=()):
        self._work()
        f = ep_folder(ep)
        self._artifact(f, "ebook/cover-src/hero-a.png", "regenerated hero A")
        self._artifact(f, "ebook/cover-src/hero-b.png", "regenerated hero B")
        return (self._artifact(f, "thumbnail/cover-A.png", "fresh cover option A"),
                self._artifact(f, "thumbnail/cover-B.png", "fresh cover option B"))

    def _commission_episode_json(self, ep, d: Path, *, followup=None, on_start=None):
        """The mock does not run a writer. It returns a CONFORMING verdict so the
        repair loop's own shape is exercised, and it never pretends to have written
        a file it did not write — the caller's freshness check would catch that."""
        self._work()
        if on_start:
            on_start("writing this episode's settings (mock)")
        return {"status": "ok", "what_i_saw": "mock run — no writer was called",
                "unread_sources": []}

    def publish_thumbnail_preview(self, ep) -> str | None:
        """Mock: a plausible https URL, nothing uploaded — the same shape as
        publish_artefact, and present so the step cannot AttributeError here."""
        self._work()
        return (f"https://mock.invalid/episode-assets/{ep_folder(ep)}/"
                "thumbnail-preview.png")

    def thumbnail_placement_review_for(self, ep, url=None):
        return None

    def early_ask_message(self, ep, step):
        """The mock has no human to ask, and asking early is still not a halt — so it
        stands in the same way the other gates do: the STEP is exercised, nothing is
        raised. Present so the seam cannot AttributeError on the mock path."""
        return None, None

    def listen_to_the_master(self, ep) -> None:
        """The mock has no ears and no human. It stands in for both, the same way it
        auto-answers the cover pick — the STEP is still exercised."""
        self._work()
        return None

    def append_end_frame(self, final) -> str:
        return "end frame: [mock] not appended (no real film to join it to)"

    def build_web_copies(self, ep) -> str:
        """Low-res web copies. Real work in BOTH providers, like render_cards — it is
        local Pillow on two PNGs, so faking it would leave the additive claim unproved
        on the only path the mock exercises."""
        return build_web_copies(ep, self.dir(ep))

    def build_thumbnail(self, ep) -> str:
        """Real authoring and a real render, like the cover and the cards."""
        self.maybe_fail("thumbnail")
        f = ep_folder(ep)
        d = self.root / f
        self._artifact(f, "thumbnail/hero.png", "thumbnail hero")
        report = author_missing_thumbnail(d)
        pages = list((d / "thumbnail").glob("*thumbnail*.html"))
        out = d / "output" / f"{f}-thumbnail.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.run([sys.executable, SKILL_DIR / "scripts/render_still.py",
                      pages[0], out, "1280", "720"], cwd=d, timeout=300)
        except RuntimeError as e:
            raise EngineFlag(f"Mock thumbnail render failed: {str(e)[-700:]}")
        print(f"    [mock] {report}")
        # 🔴 THE REVIEW MOVED OUT TO step_thumbnail (11 Aug 2026), so the mock no
        # longer raises it from in here either — see RealProvider.build_thumbnail for
        # why. The spine is still exercised end to end: the STEP calls
        # thumbnail_placement_review_for(), and the mock's answers to that and to
        # publish_thumbnail_preview() stand in for the human and the bucket.
        return str(out)

    def save_youtube_copy(self, ep) -> str:
        self.maybe_fail("youtube_copy")
        self._work()
        # IN THE HOUSE FORM, through the same renderer a fixture uses, so the mock's
        # file is one pasteable_description accepts. A one-line "mock artifact" stood
        # here; the old reader returned it whole, which is the very fallback that put
        # six real episodes' notes on the publish card (4 Sep 2026).
        p = self.root / ep_folder(ep) / "output/youtube.txt"
        p.parent.mkdir(parents=True, exist_ok=True)
        para = ("Mock description for a mock episode: steady, sensible form study, no "
                "hype and no promises, written only so this file has the shape of a "
                "real one and clears the floor a real description clears. ")
        p.write_text(render_youtube_copy(
            "Mock Episode | How to Win at Horse Racing",
            (para * 8).strip() + "\n\n#AustralianHorseRacing #FormAnalysis "
            "#HorseRacing101 #RacingTips #PracticalPunting",
            "SOURCE: none — this is the mock provider."), encoding="utf-8")
        return str(p)


# ==========================================================================
class RealProvider:
    """The real toolchain, driven exactly as the pp-episode-production skill
    documents it. Steps find-or-build: an artifact already on disk is used, not
    rebuilt (resumability + no re-spend). What can't run autonomously FLAGS."""

    name = "real"
    PASS_TIMEOUT = 2400          # ffmpeg passes / card batches can take a while

    def __init__(self, pp_videos: Path):
        self.pp = pp_videos                       # MEDIA: episode folders, .env
        self.scripts = SKILL_DIR / "scripts"      # CODE: versioned, in the repo
        self.assets = SKILL_DIR / "assets"
        self.logo = self.assets / "video-logo-chip.png"
        self.music = pp_videos / "PP-EP01-The-Trifecta-Mistake/music" / \
            "ES_Sleeves Full of Aces - Alexandra Woodward.mp3"
        # Higgsfield CLI (B+ wiring, 2026-07-24): hands-off gens on PLAN credits.
        # One-time `hf auth login` per machine; token lives in ~/.config/higgsfield.
        # If the CLI is missing/unauthenticated, every gen path falls back to the
        # honest b-roll gate (Option B) — nothing breaks, a human stages clips.
        self.hf = Path(os.environ.get("HF_CLI", r"C:\Users\jlral\tools\hf\hf.exe"))
        self.broll_model = os.environ.get("ENGINE_BROLL_MODEL", "kling3_0_turbo")
        # Cover heroes: two stills, generated UPFRONT in the gens-first batch
        # (~2 credits each). Portrait 2:3 matches the A4-ish cover canvas.
        self.cover_model = os.environ.get("ENGINE_COVER_MODEL", "nano_banana_pro")
        self.cover_aspect = os.environ.get("ENGINE_COVER_ASPECT", "2:3")
        self.cover_res = os.environ.get("ENGINE_COVER_RES", "2k")
        self.cover_ceiling = float(os.environ.get("ENGINE_COVER_CEILING", "12"))
        self._registry_checked = False
        # let the skill's pp_paths put ffmpeg/ffprobe on PATH for our subprocesses
        sys.path.insert(0, str(self.scripts))
        try:
            import pp_paths
            pp_paths.ensure_path()
        except Exception:
            pass                                     # PATH may already be fine

    # -- Higgsfield CLI ------------------------------------------------------
    def _hf(self, *args, timeout=120):
        """Run the Higgsfield CLI with --json and parse the response."""
        r = subprocess.run([str(self.hf), *args, "--json"], capture_output=True,
                           text=True, timeout=timeout)
        if r.returncode != 0:
            raise RuntimeError(f"hf {' '.join(args[:2])} exited {r.returncode}: "
                               f"{(r.stderr or r.stdout).strip()[-300:]}")
        return json.loads(r.stdout)

    def hf_ready(self) -> bool:
        return self.hf.is_file()

    def _hf_create(self, ep, label: str, *create_args) -> str:
        """Create ONE Higgsfield job THROUGH THE SPEND GUARD, and return its job id.

        🔴 JODIE, 5 OCT 2026: up to 110 credits per PP episode without asking; over that,
        stop and ask her — enforced in `engine/hf_guard.py`, which keeps the episode's
        ledger and records what the balance really moved by. Every PP generation goes
        through that one door, the engine's included, so there is one count per episode.
        """
        import hf_guard                                          # noqa: PLC0415
        hf_guard.HF = self.hf
        try:
            with _HF_TURN:            # see _HF_TURN: the ledger is only true one at a time
                entry = hf_guard.guarded_create(ep["ep_number"], label, list(create_args),
                                                pp=self.pp)
        except hf_guard.Refused as r:
            raise EngineFlag(str(r))
        except hf_guard.GuardError as g:
            raise RuntimeError(str(g))
        print(f"    higgsfield: {label} — estimate {entry['estimate']:g}, balance moved "
              f"{entry['charged']:g} (ledger docs/{hf_guard.LEDGER_NAME})")
        return entry["job_id"]

    # ── AN ID IS A PROMISE; "THE MOST RECENT GENERATION" IS A GUESS ──────────
    # (§0a pointed at Higgsfield, 30 Aug 2026.)
    #
    # A second production line now generates on the SAME Higgsfield account and
    # the same balance, so a recent-generations list can hold somebody else's
    # asset. This engine has always asked BY ID — `generate get <id>` — and the
    # id has always been checkpointed the instant it exists. What was missing was
    # the other half: nothing ever asked whether the ANSWER was about the job we
    # asked for. A wrong answer would not look like a failure; it would look like
    # a b-roll clip, and it would be composited into the episode.
    #
    # MEASURED, NOT ASSUMED (30 Aug 2026), on two real completed jobs from the
    # live account — a still (`nano_banana_pro`) and a clip (`kling3_0_turbo`).
    # BOTH carry a top-level `id` equal to the id asked for, and both embed that
    # id in `result_url`. So the check is derived from the record itself rather
    # than from a list of field names somebody has to keep up to date (§7): our
    # id must appear SOMEWHERE in the answer, and where the record states its own
    # id, that id must be ours.
    def _hf_job(self, job_id: str, label: str) -> dict:
        """Fetch ONE Higgsfield job and prove the record is about THAT job.

        Returns the job record, or raises EngineFlag having downloaded nothing.
        It NEVER falls back to a listing, a search or a newest-first pick — the
        whole point is that there is no second way to find the thing we paid for.
        """
        rec = self._hf("generate", "get", job_id)
        if isinstance(rec, dict):
            stated = rec.get("id")
            if stated is not None and str(stated) == str(job_id):
                return rec
            if stated is None and job_id in json.dumps(rec, default=str):
                # No top-level id in this envelope, but the record names our job
                # (the result URL carries it). Say so, once, in the RUN LOG.
                print(f"    note: the Higgsfield record for {label} has no top-level "
                      f"id, but it does name the job we launched — accepted.")
                return rec

        # THE IDS GO IN THE RUN LOG, NOT IN THE OPERATOR'S BOX — different
        # readers, and the same text cannot serve both (docs/PP-operator-box-rule).
        print(f"    HIGGSFIELD IDENTITY CHECK FAILED for {label}: asked for job "
              f"{job_id}, got a record stating "
              f"{(rec.get('id') if isinstance(rec, dict) else None)!r}. "
              f"Nothing was downloaded.")
        raise EngineFlag(
            "I asked Higgsfield for one of this episode's generated pictures and "
            "it answered about a different generation, so I stopped rather than "
            "use it. Nothing has been downloaded and no credits have been spent.\n\n"
            "This machine now runs two production lines on the same Higgsfield "
            "account, so a mixed-up answer would put the wrong line's picture in "
            "this episode. That is exactly what I refused to do.\n\n"
            "This is a fault in the studio, not something to fix on the board, and "
            "retrying on its own will not change the answer. Tell whoever looks "
            "after the engine.")

    # -- plumbing ------------------------------------------------------------
    def dir(self, ep) -> Path:
        return self.pp / ep_folder(ep)

    def epjson(self, ep) -> dict:
        return json.loads((self.dir(ep) / "docs/episode.json").read_text(encoding="utf-8"))

    def _save_broll_prompt(self, ep, clip: str, prompt: str) -> None:
        """Record a corrected b-roll prompt back into episode.json.

        The file is the audit trail for what was generated, so a prompt the engine
        rewrote has to be the prompt the file shows — otherwise the next reader compares
        a clip against words that never produced it. Re-read and re-written here rather
        than held in memory, because `epjson()` reads from disk every call.
        """
        path = self.dir(ep) / "docs/episode.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        # ⚠️ `br`, NEVER `b` — a bare `b[...] = ` is read by
        # test_preflight_build_written's static audit as a `build.*` key written by the
        # build, which then halts EVERY episode at audit_inputs on a missing convention.
        # Already learned once on the beat loops (`bt`, never `b`); same trap, new file.
        for br in data.get("broll", []):
            if br.get("target") == clip:
                br["prompt"] = prompt
                break
        else:
            return                                  # nothing to record against
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")

    def run(self, args, cwd, timeout=None, tail=800):
        """Run a tool; on failure raise with the stderr tail (goes into the
        plain-English flag if retries exhaust).

        ⚠️ `encoding="utf-8"` IS LOAD-BEARING, FIXED 28 Jul 2026. Without it,
        `text=True` decodes with the locale default — cp1252 on this machine — so a
        child printing an em dash came back as mojibake, went into the EngineFlag
        message, and landed on Jodie's board as unreadable punctuation in the middle
        of an error she was trying to read. Every one of these scripts writes UTF-8
        deliberately (they all call `sys.stdout.reconfigure(encoding="utf-8")`), so
        the reader has to agree with the writers.
        `errors="replace"` because a flag message must never itself raise: the cards
        slice added a strict decode here once and a child's em dash killed the
        engine's reader thread with a UnicodeDecodeError. A stricter decode is a
        behaviour change, not a tidy-up.
        """
        r = proc_tree.run(args, cwd=str(cwd), timeout=timeout or self.PASS_TIMEOUT)
        if r.returncode != 0:
            err = (r.stderr or r.stdout or "").strip()[-tail:]
            raise RuntimeError(f"{Path(str(args[0])).name if not str(args[0]).endswith('py') else Path(str(args[1])).name} "
                               f"exited {r.returncode}: …{err}")
        return r

    def py(self, script, *args, cwd, timeout=None, tail=800):
        # `tail`: how much of the tool's error output reaches the flag. The capture
        # check's plain message is several lines, so its callers ask for more.
        return self.run([sys.executable, self.scripts / script, *args],
                        cwd=cwd, timeout=timeout, tail=tail)

    def _clip_from_episode_json(self, ep, cid: str, clips: Path):
        """The clip this card NAMES, or None if episode.json cannot say.

        A card's `page` is the promise: render_cards writes `<page stem>.mp4`. Reading
        it here is the difference between "the file this card is" and "a file whose name
        looks about right".
        """
        try:
            epj = self.epjson(ep)          # the one reader, not a second copy of it
        except Exception:                                          # noqa: BLE001
            return None                    # no settings yet — the glob still has a job
        card = next((c for c in epj.get("cards") or [] if c.get("id") == cid), None)
        page = (card or {}).get("page")
        if not page:
            return None
        want = clips / (Path(page).stem + ".mp4")
        return want if want.is_file() else None

    def _clip(self, ep, cid: str) -> Path:
        """Map an episode.json card id (C1, TITLE, END, WARRANTY) to its
        rendered clip in overlay/clips/ (files carry descriptive names).

        🔑 E20's SWEEP: ASK episode.json, DO NOT GUESS FROM THE FILENAME. The card
        already carries `page`, and a clip is that page's stem with .mp4 — so the exact
        name is KNOWN and the glob `*c07*.mp4` was a guess standing in for it. E20 wrote
        the danger down: "a card whose page is renamed stops matching", and at 300
        episodes a two-digit pattern is a collision waiting to happen — `*c07*` matches
        anything with c07 anywhere in it, including a name a human chose.
        The glob stays as a FALLBACK for episodes authored before this, and says so when
        it fires: a silent fallback is the guess again with extra steps.
        """
        clips = self.dir(ep) / "overlay/clips"
        exact = clips / f"{cid}.mp4"
        if exact.is_file():
            return exact
        named = self._clip_from_episode_json(ep, cid, clips)
        if named is not None:
            return named
        pats = {"TITLE": "*title*.mp4", "END": "end-card*.mp4", "WARRANTY": "warranty*.mp4"}
        pat = pats.get(cid) or f"*c{int(cid[1:]):02d}*.mp4"   # C7 -> *c07*.mp4
        hits = [p for p in sorted(clips.glob(pat)) if "lowerthird" not in p.name]
        if len(hits) == 1:
            print(f"    ⚠️ clip for {cid} found by PATTERN {pat!r}, not by name: "
                  f"episode.json does not give this card a `page`, or the file does not "
                  f"match it. Works, but it is a guess — see E20.")
        if len(hits) != 1:
            # An EngineFlag, NOT a RuntimeError: a card that did not land is not a
            # transient fault, so retrying burns three full Chromium batch renders
            # before saying anything. Fail once, in plain English. (Design §16.11.)
            raise EngineFlag(
                f"Card {cid} has no clip in overlay/clips: expected exactly one file "
                f"matching {pat}, found {len(hits)}. Most likely {cid} is marked "
                f'block:"bespoke" in episode.json and its page has not been hand-authored '
                f"yet — bespoke cards are never generated, by design. Otherwise the page "
                f"is named so it does not match, or it failed to render. "
                f"Retrying will not fix any of those.")
        return hits[0]

    def _audio_kbps(self, path: Path) -> float:
        r = self.run(["ffprobe", "-v", "error", "-select_streams", "a:0",
                      "-show_entries", "stream=bit_rate", "-of", "csv=p=0", path],
                     cwd=path.parent, timeout=60)
        try:
            return float(r.stdout.strip()) / 1000.0
        except ValueError:
            return 0.0

    # -- plan / credits ------------------------------------------------------
    def broll_plan(self, ep) -> list[str]:
        return [b["target"] for b in self.epjson(ep).get("broll", [])]

    def broll_staged(self, ep, clip: str) -> bool:
        return (self.dir(ep) / "broll" / f"{clip}.mp4").is_file()

    def _broll_prompt(self, ep, clip: str) -> str:
        for b in self.epjson(ep).get("broll", []):
            if b["target"] == clip:
                if not b.get("prompt"):
                    raise EngineFlag(
                        f"B-roll clip '{clip}' has no prompt in episode.json — "
                        "Claude Code writes the b-roll prompts (hats / ethnic-mix / "
                        "turf wording baked in). Add it, then clear this flag.")
                # 🔴 THE STANDING LINES ARE APPLIED HERE BECAUSE EVERY GENERATED PROMPT
                # COMES THROUGH THIS FUNCTION. In the registry they are a rule somebody
                # has to remember; here they are a fact of the prompt that is generated.
                #
                # ⚠️ IT APPLIES, IT DOES NOT ASK — Jodie, 14 Aug 2026, after EP24 stopped
                # at the credit check for six prompts missing lines the machine already
                # had the exact words for. A halt is for a DECISION, and there is no
                # decision here: the lawful wording is computed and there is one of it.
                # Same ruling as auto-WIDE and the auto b-roll offsets.
                #     And the halt was worse than noise: this function runs PER CLIP, so
                # it reported one clip when six were short — six halts in a row.
                # EP24 onward; EP23 and earlier are published and are not re-graded.
                n = ep.get("ep_number") if hasattr(ep, "get") else None
                if n is not None and n >= broll_prompt_rules.FROM_EP:
                    fixed, applied, unfixable = broll_prompt_rules.apply_rules(b["prompt"])
                    if applied:
                        # WRITTEN BACK, so episode.json records what was actually
                        # generated. An in-memory fix would leave the file disagreeing
                        # with the clip it produced, and the file is the audit trail.
                        self._save_broll_prompt(ep, clip, fixed)
                        print(f"    b-roll prompt for {clip}: added "
                              f"{len(applied)} standing line(s) (A21) —")
                        for a in applied:
                            print(f"      · {a}")
                    if unfixable:
                        # THE ONLY HALT LEFT: applying the rules did not satisfy them, so
                        # the tool is wrong. Generating anyway would ship a clip that
                        # breaks a rule this file exists to enforce.
                        # 🔴 IT USED TO SAY "This one needs a person: fix the prompt in
                        # docs/episode.json" AND PUT THAT IN FRONT OF THE OPERATOR.
                        # (EP37, 23 Aug 2026.) That is the wrong person, and it is
                        # against a standing ruling: *"NO B-ROLL APPROVAL STEP. EVER.
                        # The answer to a bad clip is always a better prompt, never a
                        # human looking."* (5 Aug, upheld 18 Aug against a measured
                        # 1-in-18 fault rate.) A b-roll prompt is MAINTAINER's work —
                        # it names a JSON file and a rules document, and every line of
                        # it is meaningless to somebody operating from a browser
                        # (docs/PP-operator-box-rule.md). Jodie was asked to arbitrate
                        # which kind of rail was in a shot that had no rail in it.
                        # THE MAINTAINER'S HALF GOES TO THE RUN LOG — different readers,
                        # same event. The registry pointer belongs here and not in the
                        # box: a sentence that only means something to someone who has
                        # read the repo is run-log material by the operator-box rule.
                        print(f"    [maintainer] b-roll prompt '{clip}' could not be "
                              f"corrected to satisfy its own rules. The standing wording "
                              f"is in docs/broll-registry.md — §5 and the Australian "
                              f"racing spec block under it; the gates are in "
                              f"engine/broll_prompt_rules.py. Unfixable: "
                              + " | ".join(unfixable))
                        raise EngineFlag(
                            f"I could not write the b-roll prompt for '{clip}' so that "
                            "it obeys its own standing rules, so I have not generated "
                            "it. Nothing has been generated and nothing charged, and "
                            "the rest of the episode is unaffected.\n\n"
                            + "\n".join("  · " + u for u in unfixable) +
                            "\n\nThis is a fault in the studio's prompt rules, not "
                            "something to decide: it is for whoever maintains them, "
                            "and it is written up in the run log. Nothing here needs "
                            "your judgement.")
                    return fixed
                return b["prompt"]
        raise RuntimeError(f"clip {clip} not found in episode.json broll[]")

    def balance(self) -> float:
        if self.hf_ready():
            return float(self._hf("account", "status")["credits"])
        raise EngineFlag(
            "I can't check the Higgsfield balance: the CLI isn't installed on this "
            "machine (see engine/README — install + `hf auth login` once). Either "
            "install it, or confirm credits manually and clear this flag.")

    def clip_cost(self, ep) -> float:
        """Exact per-clip estimate via the CLI's cost preview (no spend)."""
        if not self.hf_ready():
            return 8.0                     # conservative planning figure
        clips = self.broll_plan(ep)
        probe = next((c for c in clips if not self.broll_staged(ep, c)), None)
        if probe is None:
            return 0.0
        return float(self._hf("generate", "cost", self.broll_model,
                              "--prompt", self._broll_prompt(ep, probe))["credits"])

    # -- cover heroes (gens-first batch, alongside the b-roll) ---------------
    def _hero_paths(self, ep, rnd=None):
        """hero-a.png / hero-b.png are the two OPTIONS; hero.png is whichever one
        is currently ACTIVE (what cover.html draws). Older episodes only have
        hero.png + hero-b.png — hero.png IS option A there, so adopt it.

        🔴 VERSIONED FROM ROUND 2 ON. The paths used to be fixed literals, so a second
        round of covers OVERWROTE THE FIRST — and if Jodie saw round 2 and preferred one
        of the originals, they were gone. Round 1 keeps the bare names (every shipped
        episode has them, and nothing may be renamed underneath a published book);
        round N > 1 gets `hero-a-rN.png`. (Batch item 13, 10 Aug 2026.)
            This is also what lets a fresh round SPEND AT ALL. make_covers_ab only
        generates heroes that are MISSING, so with fixed names the files were always
        already there and a regeneration was a silent no-op returning the rejected pair
        — the EP15 shape. New round, new paths, genuinely absent files.
        """
        src = self.dir(ep) / "ebook/cover-src"
        # `rnd` names an EARLIER round's pair (a pick like "A2"); by default the pair
        # on the board now.
        rnd = int(rnd or (ep or {}).get("cover_round") or 1)
        sfx = "" if rnd <= 1 else f"-r{rnd}"
        a, b = src / f"hero-a{sfx}.png", src / f"hero-b{sfx}.png"
        active = src / "hero.png"
        # The adopt-hero.png fallback is a ROUND-1 story only: it exists for EP01-EP14,
        # which predate the A/B pair. A later round must never inherit an older file.
        if rnd <= 1 and active.is_file() and not a.is_file():
            src.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(active, a)
        return a, b, active

    def _commission_cover_prompts(self, ep, d: Path, note: str, rejected=()):
        """Write TWO NEW hero prompts from Jodie's note, and put them in episode.json.

        The rejected prompts are kept as `_rejected_hero_*_prompt` — deliberately, and
        for a mechanical reason as well as a record-keeping one: the hero ledger is
        keyed on slot + prompt sha (E16), so a later prompt that drifted back towards a
        rejected one would silently re-serve a picture she has already turned down.
        """
        import commission as com
        epj_path = d / "docs/episode.json"
        epj = json.loads(epj_path.read_text(encoding="utf-8"))
        cover = epj.setdefault("cover", {})
        old_a, old_b = cover.get("hero_a_prompt"), cover.get("hero_b_prompt")
        varied = scene_variety.applies(ep)
        old_scenes = {k: cover.get(k) for k in ("hero_a_scene", "hero_b_scene")}
        rnd = int((ep or {}).get("cover_round") or 1)

        capture = find_capture(self.pp, ep["ep_number"])
        prior = "\n".join(
            f"  round {r.get('round')}: {r.get('note') or '(no note given)'}"
            for r in (rejected or []) if isinstance(r, dict))

        prompt = (
            f"Write TWO NEW cover-hero image prompts for this episode, round {rnd}.\n\n"
            f"WHY YOU ARE BEING ASKED. The previous pair was REJECTED BY JODIE. This is "
            f"not a variation exercise: if the direction was wrong, a re-worded version "
            f"of the wrong direction is still wrong. Read what she asked for and answer "
            f"THAT.\n\n"
            f"WHAT SHE SAID THIS ROUND:\n  {note or '(no note given)'}\n\n"
            + (f"WHAT SHE SAID IN EARLIER ROUNDS — her notes COMPOUND, so honour all of "
               f"them:\n{prior}\n\n" if prior else "")
            + f"THE PROMPTS SHE TURNED DOWN, so you do not drift back to them:\n"
              f"  A: {old_a}\n  B: {old_b}\n\n"
            + (f"THE ARTICLE, so the picture is about this episode: {capture}\n\n"
               if capture else "")
            + "THE HOUSE RULES, which are not negotiable and must be inside BOTH "
              "prompts:\n"
            + ("  · photoreal, portrait 2:3, present day, golden hour\n" if varied else
               "  · photoreal, portrait 2:3, present day, bright natural daylight\n")
            +
              "  · TURF ONLY — no dirt or sand, no US signage\n"
              "  · hats varied (A15a): Akubra-style in a range of natural colours, no "
              "two neighbours the same\n"
              "  · Australian crowd mix (A15) where people are shown\n"
              "  · NO TEXT, NO WORDS, NO LETTERING, NO NUMERALS, NO LOGOS, NO BRAND "
              "NAMES anywhere in the image\n"
              "  · A and B must be TWO DIFFERENT COMPOSITIONS, not two takes of one\n"
            + ("\n" + scene_variety.cover_brief([], her_note=True)
               + "WHAT SHE ASKED FOR BEATS ANYTHING ABOVE.\n\n" if varied else
               "  · clear open space in the upper third for a title\n\n")
            + f"WRITE THEM INTO {epj_path} as cover.hero_a_prompt and "
              f"cover.hero_b_prompt"
              + (" with cover.hero_a_scene and cover.hero_b_scene beside them" if varied else "")
              + f", leaving every other key in that file exactly as it "
              f"is. Do not touch any other file.\n\n"
            + com.verdict_instructions())

        def find():
            try:
                c = json.loads(epj_path.read_text(encoding="utf-8")).get("cover") or {}
            except Exception:                                          # noqa: BLE001
                return None
            a, b = c.get("hero_a_prompt"), c.get("hero_b_prompt")
            # THE ARTEFACT IS "TWO PROMPTS THAT ARE ACTUALLY NEW". A writer that
            # returned the old ones would otherwise pass, and the ledger would then
            # hand back the rejected pictures for £0 — the exact EP15 failure.
            if not (a and b) or a == b:
                return None
            if a == old_a or b == old_b:
                return None
            return epj_path

        def write(followup=None):
            return com.commission(
                prompt=prompt + ("\n\n" + followup if followup else ""), place=d, find_artefact=find,
                what=f"two fresh cover prompts for round {rnd}, from Jodie's notes",
                add_dirs=[str(self.pp / "docs")],
                timeout=com.TIMEOUT_S, log=print)
        if varied:
            try:
                com.commission_with_repair(
                    attempt=write, what="two fresh cover ideas", attempts=2, log=print,
                    gate=lambda: scene_variety.cover_faults(
                        json.loads(epj_path.read_text(encoding="utf-8")).get("cover") or {}, [], False))
            except com.CommissionHalt:
                # She asked for new covers and there are two. A missing label or two alike is not
                # worth refusing her; no new prompts at all still is.
                c = json.loads(epj_path.read_text(encoding="utf-8")).get("cover") or {}
                barrier = any(scene_variety.shows_a_barrier({"prompt": c.get(f"hero_{s}_prompt")}) for s in "ab")
                if not find() or barrier:          # a barrier comes out wrong whoever asked (A57)
                    raise
                print("    the two new cover ideas still have a variety fault — using them, because she asked")
        else:
            write()

        back = json.loads(epj_path.read_text(encoding="utf-8"))["cover"]
        if old_a and not back.get("_rejected_hero_a_prompt"):
            back["_rejected_hero_a_prompt"] = old_a
            back["_rejected_hero_b_prompt"] = old_b
        if varied:                            # an earlier pair can still be picked: keep its scenes
            back.setdefault("scenes_by_round", {})[str(rnd - 1)] = old_scenes
        back["_prompts_why"] = (
            f"REWRITTEN for cover round {rnd} from Jodie's own note: "
            f"{note or '(no note given)'}. The rejected prompts are kept above because "
            f"the hero ledger is keyed on slot + prompt sha (E16) — a later prompt that "
            f"drifted back towards one of them would silently re-serve a picture she "
            f"has already turned down.")
        epj = json.loads(epj_path.read_text(encoding="utf-8"))
        epj["cover"] = back
        epj_path.write_text(json.dumps(epj, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8", newline="\n")
        return back.get("hero_a_prompt"), back.get("hero_b_prompt")

    def _cover_prompts(self, ep):
        c = self.epjson(ep).get("cover") or {}
        a, b = c.get("hero_a_prompt"), c.get("hero_b_prompt")
        if not (a and b):
            raise EngineFlag(
                "The two cover-hero prompts are missing from episode.json. Add a "
                '"cover": {"hero_a_prompt": "…", "hero_b_prompt": "…"} block — two '
                "DIFFERENT compositions (Claude Code writes them, with the hats / "
                "ethnic-mix / turf wording baked in). The heroes are generated "
                "UPFRONT with the b-roll so the cover pick reaches you while "
                "Gordon is still rendering. Add them, then clear this flag.")
        # 🔴 EP24's COVER B CAME BACK UPSIDE DOWN. The A/B pick caught it — but the pick
        # is a SAFETY NET, and one of the two options was wasted. Both prompts state which
        # way up the picture goes, applied here because this is the single funnel every
        # generated hero comes through. Applied, not asked: there is one lawful answer and
        # it is written down. (Same ruling as the b-roll standing lines, A21.)
        #
        # 🆕 AND IT IS NO LONGER ONLY THE ORIENTATION (Jodie, 15 Aug 2026, EP26 faults 6
        # and 7). `apply_frame_rules` carries the FRAME rules — which way up, the LIGHT,
        # and the rail's own line — from the ONE set of definitions in
        # broll_prompt_rules. Two funnels, one vocabulary: A22's lesson was that a guard
        # at one funnel says nothing about the other, and the answer is not to write the
        # words twice.
        fa, ca = broll_prompt_rules.apply_frame_rules(a)
        fb, cb = broll_prompt_rules.apply_frame_rules(b)
        if ca or cb:
            self._save_cover_prompts(ep, fa, fb)
            for name, added in (("hero A", ca), ("hero B", cb)):
                if added:
                    print(f"    cover prompts: added to {name} — {'; '.join(added)}")
        return fa, fb

    def _save_cover_prompts(self, ep, a: str, b: str) -> None:
        """Record corrected hero prompts back into episode.json.

        ⚠️ THE LEDGER IS KEYED ON THE PROMPT (`_prompt_key`), so a rewritten prompt is a
        different image as far as E16 is concerned. That is correct and costs nothing
        here: `cover_cost`/`_hero_paths` skip any hero already ON DISK, so a staged hero
        is never re-bought — only a hero that was going to be generated anyway is
        generated from the better words.
        """
        path = self.dir(ep) / "docs/episode.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        cov = data.setdefault("cover", {})
        cov["hero_a_prompt"], cov["hero_b_prompt"] = a, b
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")

    def cover_cost(self, ep) -> float:
        """Exact preview of the cover-hero spend (no spend). 0 once both heroes
        are on disk — a staged asset is never regenerated."""
        a, b, _ = self._hero_paths(ep)
        missing = [p for p in (a, b) if not p.is_file()]
        if not missing:
            return 0.0
        if not self.hf_ready():
            return 2.0 * len(missing)      # conservative planning figure
        pa, _pb = self._cover_prompts(ep)  # flags EARLY if the prompts aren't written
        per = float(self._hf("generate", "cost", self.cover_model, "--prompt", pa,
                             "--aspect_ratio", self.cover_aspect,
                             "--resolution", self.cover_res)["credits"])
        return per * len(missing)

    @staticmethod
    def _prompt_key(slot: str, prompt: str) -> str:
        """The ledger key: the SLOT and a hash of the PROMPT that made the image.

        The ledger answers "have I already paid for this?" — and the real question is
        "have I already paid for THIS PROMPT?". A guard that can never be cleared
        becomes a trap. (E16)
        """
        return f"{slot}:{hashlib.sha256(prompt.encode('utf-8')).hexdigest()[:12]}"

    def record_cover_rejection(self, ep):
        """Jodie asked for different covers. Write the rejection down — E16 PART 2.

        🔴 UNTIL NOW A REJECTION WAS A CONVENTION THE CODE COULD NOT SEE. The backlog
        says it in those words: "moving a file aside is a convention the code cannot
        see." EP15 is what that costs — two heroes were looked at and rejected, the
        files were moved aside, the engine re-downloaded the same two pictures, and the
        board offered them again with nothing to say they had been turned down. Jodie
        picked one in good faith.
            A click on "ask for different ones" is the first moment in the whole
        pipeline where she says "not these" in a form the machine can store. So it is
        stored in two places, each doing a different job:
          · the LEDGER entry gets `rejected: true` + when — so nothing downstream can
            ever re-offer that exact prompt's output as fresh;
          · the RAIL's cover_rounds keeps the pair, its URLs and her reason — so the
            history survives and her notes COMPOUND into the next round's prompts.

        Returns the round number just rejected. Writes no PNG and spends nothing.
        """
        rnd = int((ep or {}).get("cover_round") or 1)
        ledger = self.dir(ep) / "docs/hero-jobs.json"
        if ledger.is_file():
            book = json.loads(ledger.read_text(encoding="utf-8"))
            now = datetime.now(timezone.utc).isoformat()
            touched = 0
            for key, entry in book.items():
                if not isinstance(entry, dict) or entry.get("rejected"):
                    continue
                entry["rejected"] = True
                entry["rejected_at"] = now
                entry["rejected_round"] = rnd
                touched += 1
            if touched:
                ledger.write_text(json.dumps(book, indent=2) + "\n",
                                  encoding="utf-8", newline="\n")
                print(f"    recorded {touched} rejected hero(es) in the ledger "
                      f"(round {rnd}) — E16 part 2")
        return rnd

    def _generate_heroes(self, ep, want):
        """Fire the missing heroes, checkpointing each job id into
        docs/hero-jobs.json the instant it exists (same double-spend guard as
        the b-roll). Previewed and capped before anything is spent."""
        if not self.hf_ready():
            raise EngineFlag(
                "The two cover heroes aren't on disk and the Higgsfield CLI isn't "
                "installed (see engine/README). Either install it for hands-off "
                "gens, or stage ebook/cover-src/hero-a.png + hero-b.png, then "
                "clear this flag.")
        pa, pb = self._cover_prompts(ep)
        prompts = {"hero_A": pa, "hero_B": pb}
        ledger = self.dir(ep) / "docs/hero-jobs.json"
        book = json.loads(ledger.read_text(encoding="utf-8")) if ledger.is_file() else {}

        per = 0.0
        # E16 — THE LEDGER KEY IS THE SLOT *AND* THE PROMPT.
        # It used to be the slot alone ("hero_A"), so once a job id existed the create
        # was never reached again and `_hf_download` simply re-fetched that job's
        # output. DELETING THE PNGs CANNOT INVALIDATE A STORED JOB ID.
        # EP15, 3-4 Aug 2026: both heroes were looked at and REJECTED — one carried a
        # competitor's brand, the other had a line of the prompt rendered across the
        # sky. The prompts were corrected and the files moved aside; the engine
        # re-downloaded the same two pictures, the board offered them again with
        # nothing to say they had been rejected, and Jodie picked one in good faith.
        # She made a decision on bad information and had no way to know.
        # Same prompt -> same key -> the double-spend guard works exactly as before.
        # Changed prompt -> different key -> a genuine create. Nobody has to remember
        # to clear a file, which is the only kind of fix that holds: the version that
        # relied on remembering failed the first time it mattered.
        lk = {k: self._prompt_key(k, prompts[k]) for k, _ in want}
        todo = [(k, p) for k, p in want if not book.get(lk[k], {}).get("job_id")]
        if todo:
            per = float(self._hf("generate", "cost", self.cover_model,
                                 "--prompt", prompts[todo[0][0]],
                                 "--aspect_ratio", self.cover_aspect,
                                 "--resolution", self.cover_res)["credits"])
            est = per * len(todo)
            if est > self.cover_ceiling:
                raise EngineFlag(
                    f"The cover heroes are estimated at ~{est:.0f} Higgsfield credits, "
                    f"over the cover ceiling of {self.cover_ceiling:.0f}. Raise "
                    "ENGINE_COVER_CEILING or change ENGINE_COVER_MODEL, then clear "
                    "this flag.")
        for key, path in want:
            rec = book.setdefault(lk[key], {})
            if not rec.get("job_id"):
                rec["job_id"] = self._hf_create(ep, f"cover:{key}", self.cover_model,
                                                "--prompt", prompts[key],
                                                "--aspect_ratio", self.cover_aspect,
                                                "--resolution", self.cover_res)
                rec["model"] = self.cover_model
                rec["credits"] = per
                rec["slot"] = key
                rec["prompt_sha"] = lk[key].split(":", 1)[1]
                rec["note"] = f"engine gens-first batch -> {path.name}"
                ledger.parent.mkdir(parents=True, exist_ok=True)
                ledger.write_text(json.dumps(book, indent=1), encoding="utf-8")
            self._hf_download(rec["job_id"], path, key)

    def _hf_download(self, job_id, dest: Path, label: str):
        """Poll one Higgsfield job to completion and save the result. Stills are
        quick (well under a minute); the heartbeat keeps beating through this."""
        for _ in range(120):               # ~20 min ceiling, then flag honestly
            job = self._hf_job(job_id, label)     # proves it IS this job (§0a)
            status = job.get("status")
            if status in ("failed", "nsfw"):
                raise JobFailed(f"Higgsfield job for {label} came back {status}")
            if status == "completed":
                url = job.get("result_url")
                if not url:
                    raise RuntimeError(f"job for {label} completed but has no result_url")
                dest.parent.mkdir(parents=True, exist_ok=True)
                # E22 applies here too: these are PAID clips and heroes, and a short
                # one plays. Same guard, same reason — found by asking whether the
                # HeyGen fault had siblings rather than fixing only where it bit.
                self._download_exact(url, dest)
                return str(dest)
            time.sleep(10)
        raise RuntimeError(f"Higgsfield job for {label} never completed ({job_id})")

    # -- the script's ONE home: the RAIL (ruling A5), or a Doc while one exists -
    DOC_ID = re.compile(r"/document/d/([A-Za-z0-9_-]{20,})")

    def _script_checks(self, text: str, where: str) -> str:
        """The RAIL path's guarantees. The Doc path keeps its own, on purpose.

        ⚠️ THE OBVIOUS MOVE HERE IS TO SHARE ONE FUNCTION BETWEEN BOTH PATHS, AND
        IT IS THE WRONG ONE — for two separate reasons, both worth keeping:

        1. **EP01–EP16 must behave IDENTICALLY.** Touching the Doc branch at all
           to refactor it is a change to fifteen live episodes' read path, bought
           for tidiness. The Doc branch is left byte-for-byte alone.
        2. **THE SAME SYMPTOM HAS A DIFFERENT CAUSE ON EACH PATH.** Backslashed
           punctuation off the Doc means the engine read through the wrong
           channel — *"a fault in me, not in your script"*. The same characters in
           the script box mean a human pasted from something that escapes
           markdown. **A halt may not name a cause it has not established**
           (CLAUDE.md #6), so these two must say different things.

        The duplication is two lines of word-count. The alternative is a message
        that is wrong for whichever path it was not written for.
        """
        text = text.replace("\r\n", "\n").strip()
        # THE SCRIPT BOX HOLDS WHAT GORDON SAYS. NOTHING ELSE.
        #
        # A production-notes header is a DOC-ERA artefact: it existed so a person
        # opening a Doc knew what they were looking at, and it described a
        # transport — "THIS DOC IS THE SCRIPT'S ONE HOME. Edit it here" — that no
        # longer exists. On the board it is worse than clutter: the panel says
        # "this is exactly what Gordon says" above text he never speaks, tells her
        # to edit somewhere there is no longer anywhere to edit, and inflates the
        # word count by counting notes as script. All three were on Jodie's screen.
        #
        # ⚠️ DERIVED, NOT RESTATED. This calls render_ready's OWN strip_notes_header
        # — the same function `render_ready`, `build_shot_map` and `heygen_generate`
        # already use — so the definition of "a notes header" cannot drift into a
        # second implementation. A regex here would have been that second one.
        try:
            sys.path.insert(0, str(SKILL_DIR / "scripts"))
            from render_ready import strip_notes_header    # noqa: PLC0415
            spoken = "\n\n".join(strip_notes_header(text)).strip()
        except Exception:                                  # noqa: BLE001
            spoken = text                                  # never block on the import
        if spoken and spoken != text:
            raise EngineFlag(
                "The script has production notes at the top of it — comment lines, "
                "or a \"paste below this line\" marker. The script box holds only "
                "what Gordon says out loud, so the words on screen are the words in "
                "the video and the count is the real one. Move the notes into the "
                "episode's run log and leave the script itself here.")
        if re.search(r"\\[#!*_\[\]()]", text):
            raise EngineFlag(
                "The script has backslashes in front of ordinary punctuation "
                "(things like \\! or \\#). Those would be read out loud. It "
                "usually means the words were pasted from something that escapes "
                "punctuation — a chat window or a markdown editor. Nothing has "
                "been saved. Paste the plain words again.")
        if len(text.split()) < 50:
            raise EngineFlag(
                f"The script in {where} reads as only {len(text.split())} words "
                "— that's not a full episode script. Write or paste the whole "
                "script, then clear this flag.")
        return text

    def _script_from_rail(self, ep, write=True):
        """THE SCRIPT IS A FIELD IN A RECORD, NOT A DOCUMENT. (Ruling A5.)

        `script_snapshot` on the rail is the script's home. There is no fetch, no
        sharing, no permission and nothing to 404 — which is the whole point of
        the ruling: the Doc dragged in sharing, permissions, formats and
        corruption that a text field simply does not have.

        `docs/spoken-words.txt` is still written here, exactly as the Doc path
        writes it, because it is a DERIVED CACHE that `render_ready` reads at
        `audit_inputs`. Rebuilt every build so an operator edit can never be
        silently ignored.
        """
        text = (ep.get("script_snapshot") or "")
        if not text.strip():
            raise EngineFlag(
                "There is no script for this episode yet. The script lives on "
                "the board, in the script box on the words card — write or "
                "paste it there, read it, tick \"I've read the script\" and "
                "approve the words. Nothing builds and nothing renders until "
                "there is a script to build from.")
        text = self._script_checks(text, "the script box")
        if write:
            out = self.dir(ep) / "docs/spoken-words.txt"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text + "\n", encoding="utf-8")
        return text, sha256_text(text), "the script box on the board"

    def _doc_id(self, ep) -> str:
        url = (ep.get("script_doc_url") or "").strip()
        if not url:
            raise EngineFlag(
                "No script Doc is linked to this episode. The script lives as a "
                "Google Doc in the episode's Drive folder — that Doc is the single "
                "source of truth. Paste its link into the words card on the board, "
                "then clear this flag. I will not build from a local draft.")
        m = self.DOC_ID.search(url)
        if not m:
            raise EngineFlag(
                f"The script Doc link doesn't look like a Google Doc URL ({url[:80]}). "
                "It should look like https://docs.google.com/document/d/<id>/edit — "
                "fix the link on the board, then clear this flag.")
        return m.group(1)

    def fetch_script(self, ep, write=True):
        """Read the approved script and (by default) rebuild docs/spoken-words.txt
        from it. Returns (text, sha256, source).

        ONE SCRIPT, ONE HOME — and since ruling A5 that home is THE RAIL.
        spoken-words.txt is a derived cache, rebuilt here every single build, so an
        operator edit can never be silently ignored.

        ### A DOC STILL WINS WHENEVER ONE EXISTS, AND THAT IS DELIBERATE.
        EP01–EP16 all carry a `script_doc_url` and must go on behaving EXACTLY as
        they did — a re-read of EP15 must still fetch EP15's Doc. The rail path is
        reached only when there is no Doc at all, which is true of EP17 onward.
        **So this is not a migration and nothing is rewritten**: the old episodes
        keep their transport, and the new ones simply never acquire one.

        The Doc branch reads the plain-text export URL, which needs the Doc shared
        as "anyone with the link can view" — the manual step A5 exists to delete.
        Anything that isn't real text — a sign-in page, an empty body — FLAGS. We
        never fall back to a stale local draft, on either path."""
        if not (ep.get("script_doc_url") or "").strip():
            return self._script_from_rail(ep, write=write)
        doc_id = self._doc_id(ep)
        url = f"https://docs.google.com/document/d/{doc_id}/export?format=txt"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "pp-engine"})
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
                ctype = (r.headers.get("Content-Type") or "").lower()
        except Exception as e:
            raise EngineFlag(
                f"I can't read the script Doc ({e}). The script is the single source "
                "of truth and I will NOT build from a stale local copy. Check the "
                "Doc still exists and is shared so anyone with the link can view it, "
                "then clear this flag.")
        if "text/plain" not in ctype:
            raise EngineFlag(
                "The script Doc didn't come back as plain text — Google returned "
                f"'{ctype or 'nothing'}', which usually means a sign-in page. Share "
                "the Doc so anyone with the link can VIEW it, then clear this flag. "
                "I will not guess at the script or use an old copy.")
        text = raw.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").strip()
        # THE SCRIPT COMES FROM THE EXPORT URL'S RAW BYTES, NEVER FROM A DOCUMENT API'S
        # "text representation" — and this asserts it, because the difference is
        # invisible until somebody reads it aloud.
        # Measured 4 Aug 2026 on EP15's real Doc: read through the Drive API the same
        # script comes back MARKDOWN-ESCAPED — `\#` on every comment line and
        # `Squeeze Those Odds\!` in the title. Read through this URL it is clean.
        # A backslash before every # and ! would be frozen into script_snapshot as the
        # record of what was approved, and spoken by Gordon.
        if re.search(r"\\[#!*_\[\]()]", text):
            raise EngineFlag(
                "The script came back with backslashes in front of ordinary "
                "punctuation (things like \\! or \\#). That is not what is in the "
                "Doc — it is what happens when a script is read through the wrong "
                "channel, and those backslashes would be read out loud. Nothing has "
                "been saved. This is a fault in me, not in your script: tell whoever "
                "looks after the engine, and do not retype anything.")
        if len(text.split()) < 50:
            raise EngineFlag(
                f"The script Doc reads as only {len(text.split())} words — that's not "
                "a full episode script. Check the right Doc is linked and that it has "
                "content, then clear this flag.")
        if write:
            out = self.dir(ep) / "docs/spoken-words.txt"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text + "\n", encoding="utf-8")
        return text, sha256_text(text), f"the script Doc ({doc_id[:10]}…)"

    # -- steps ---------------------------------------------------------------
    def audit_inputs(self, ep) -> dict:
        d = self.dir(ep)
        missing = [rel for rel in ("docs/episode.json", "docs/spoken-words.txt")
                   if not (d / rel).is_file()]
        if missing:
            raise EngineFlag(
                f"Create-inputs are missing for {d.name}: {', '.join(missing)}. "
                "Claude Code writes these at the create step (the create brain is "
                "Phase 4). Stage them, then clear this flag.")
        # RENDER-READY SCAN (PP-STANDARDS 25 Jul 2026): catch a glitch-prone
        # script BEFORE Jodie spends a HeyGen render on it.
        try:
            self.py("render_ready.py", d / "docs/spoken-words.txt",
                    "--episode", d / "docs/episode.json", cwd=d, timeout=120)
        except RuntimeError as e:
            raise EngineFlag(
                f"The spoken-words track is NOT render-ready — fix it before "
                f"Jodie renders. {str(e)[-500:]}")
        for sub in ("renders", "overlay/export", "overlay/clips", "broll",
                    "ebook", "thumbnail", "output"):
            (d / sub).mkdir(parents=True, exist_ok=True)
        # ── THE DOWNLOADS SWEEP, BY NAME AND NEVER BY RECENCY (30 Aug 2026) ──
        # A second production line now writes into the same ~/Downloads on this
        # laptop. Stage 0's old instruction — "locate by name/recency" — cannot
        # tell the two apart, and a wrong pick files somebody else's media into a
        # PP episode with no error anywhere. This matches against the names THIS
        # episode's shot script asks for, moves only those, and NAMES everything
        # it left behind. It runs after the folders exist, and it cannot halt a
        # build: `audit()` swallows its own faults and reports them as a line.
        for line in downloads_sweep.audit(d):
            print(f"    {line}")
        return {"folder": str(d)}

    def submit_broll(self, ep, clip: str) -> str:
        if self.broll_staged(ep, clip):
            return f"staged-{clip}"        # already on disk — nothing to spend
        if not self.hf_ready():
            raise EngineFlag(
                f"B-roll clip '{clip}' isn't on disk and the Higgsfield CLI isn't "
                "installed (see engine/README). Either install it for hands-off "
                "gens, or generate/stage the clip into broll/, then clear this flag.")
        if not self._registry_checked:     # NO-REPEAT law: check BEFORE any spend
            self.py("broll_registry_check.py", REPO_DIR / "docs/broll-registry.md",
                    self.dir(ep) / "docs/episode.json", cwd=self.dir(ep), timeout=120)
            self._registry_checked = True
        return self._hf_create(ep, f"broll:{clip}", self.broll_model,
                               "--prompt", self._broll_prompt(ep, clip))

    def poll_broll(self, ep, clip, job_id, polls_so_far):
        p = self.dir(ep) / "broll" / f"{clip}.mp4"
        if p.is_file():
            return str(p)
        if job_id.startswith("staged-"):
            if polls_so_far > 3:           # staged file vanished — don't spin
                raise RuntimeError(f"b-roll clip {clip} is missing from broll/")
            return None
        job = self._hf_job(job_id, clip)          # proves it IS this job (§0a)
        status = job.get("status")
        if status in ("failed", "nsfw"):
            raise JobFailed(f"Higgsfield job for {clip} came back {status}")
        if status != "completed":
            time.sleep(10)                 # pace the polling; heartbeat stays live
            return None
        url = job.get("result_url")
        if not url:
            raise RuntimeError(f"job for {clip} completed but has no result_url")
        # 🔴 E-a: THIS WAS `copyfileobj` + `rename`, WITH NO LENGTH CHECK AT ALL, ON A
        # PAID CLIP. The pre-E22 shape, left behind when the master and the heroes were
        # fixed on 4 Aug — "the sibling was fixed by asking whether the fault had one",
        # and this one was missed. A connection that drops mid-transfer ends the copy
        # WITHOUT RAISING, so a short clip is renamed into place and ships as a cut that
        # ends abruptly. Nothing downstream would say so: ffprobe reads the full
        # duration out of a faststart mp4 whose tail never arrived.
        # Same byte-counting treatment as the master (f1c3eab), same bounded retry.
        self._download_exact(url, p)
        return str(p)

    def broll_contact(self, ep, files) -> str:
        """6-up contact sheet of b-roll stills — the human glance at the render
        gate BEFORE assembly (PP-STANDARDS b-roll HARD-FAIL list, 25 Jul 2026)."""
        d = self.dir(ep)
        out = d / "output/qc/broll-contact.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        n = len(files)
        cols = 3
        def pos(i):
            x = "+".join(["w0"] * (i % cols)) or "0"
            y = "+".join(["h0"] * (i // cols)) or "0"
            return f"{x}_{y}"
        layout = "|".join(pos(i) for i in range(n))
        fc = "".join(f"[{i}:v]scale=640:-1[t{i}];" for i in range(n)) + \
             "".join(f"[t{i}]" for i in range(n)) + f"xstack=inputs={n}:layout={layout}[out]"
        cmd = ["ffmpeg", "-y"]
        for f in files:
            cmd += ["-ss", "2.5", "-i", f]
        cmd += ["-filter_complex", fc, "-map", "[out]", "-frames:v", "1", out]
        self.run(cmd, cwd=d, timeout=300)
        return str(out)

    def _picked_hero(self, ep, choice):
        """(the hero file she picked, the active hero.png) — the round comes from the pick.

        "A" is Cover A of the pair on the board now; "A2" is round 2's Cover A, even
        when round 3 is showing. See parse_cover_pick.
        """
        parsed = parse_cover_pick(choice, (ep or {}).get("cover_round"))
        letter, rnd = parsed if parsed else ("A", None)
        hero_a, hero_b, active = self._hero_paths(ep, rnd)
        return (hero_b if letter == "B" else hero_a), active

    def _note_the_picked_scene(self, ep, choice) -> None:
        """Which scene is really on this cover, so the next episodes can steer clear of it (A41)."""
        if not scene_variety.applies(ep):
            return
        letter, rnd = parse_cover_pick(choice, ep.get("cover_round")) or ("A", None)
        now = int(ep.get("cover_round") or 1)
        path = self.dir(ep) / "docs/episode.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        cov = data.setdefault("cover", {})
        pair = cov if int(rnd or now) == now else (cov.get("scenes_by_round") or {}).get(str(rnd)) or {}
        scene = pair.get(f"hero_{letter.lower()}_scene")
        if scene and cov.get("picked_scene") != scene:
            cov["picked_scene"] = scene
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def _off_the_faces(self, ep, piece: str, page, hero: Path, author) -> None:
        """Move the photograph so no word crosses a face, cap or helmet (A48). Never stops the build."""
        if not scene_variety.applies(ep) or not page or not Path(page).is_file() or not hero.is_file():
            return
        import head_clear                                              # noqa: PLC0415
        d = self.dir(ep)
        try:
            moved, said = head_clear.place(d, piece, page, hero, turn=lambda: heavy_turn(ep, "placing the picture"))
        except Exception as e:                                         # noqa: BLE001
            head_clear.not_looked(d, piece)
            print(f"    {piece}: the picture was not checked against the words ({type(e).__name__}: {str(e)[:200]})")
            return
        print(f"    {said}")
        if moved:
            print(f"    {author(d)}")

    def render_ebook_cover(self, ep, choice="A") -> str:
        """Build the cover FROM THE PICK: activate the chosen hero (cover.html
        always draws hero.png), re-render from cover-src (never trust a handed
        PNG), then propagate to BOTH ebook/cover.png and
        overlay/export/ebook-cover.png — the cover must land before the card
        batch or the end card renders blank."""
        d = self.dir(ep)
        pick, active = self._picked_hero(ep, choice)
        print(f"    building the cover from {pick.name} (pick {str(choice).strip().upper()})")
        # 🔴 A MISSING PICK MUST HALT, NOT SHRUG. This used to be a bare `if
        # pick.is_file()`, and the else-branch was silence: `hero.png` kept whatever it
        # already held, so the book was built from the WRONG PICTURE and nothing said
        # so. Round 2 made that reachable — the paths are versioned per round, so
        # between opening a round and the heroes landing, `hero-b-r2.png` does not
        # exist, and a pick of B would have quietly published A. She chose a cover; the
        # one thing we may not do is give her the other one and say nothing.
        #     Round 1 keeps the old tolerance ONLY where the active hero is already
        # there: every episode up to EP14 predates the A/B pair and hero.png IS the
        # cover, so halting them would break a path that has always worked.
        if pick.is_file():
            shutil.copyfile(pick, active)          # hero.png = the picked hero
            self._note_the_picked_scene(ep, choice)
        elif not (int((ep or {}).get("cover_round") or 1) <= 1 and active.is_file()):
            raise EngineFlag(
                f"You picked cover {str(choice).strip().upper()}, but the picture it "
                f"was made from ({pick.name}) isn't on disk, so I can't build the "
                f"cover from it. I've stopped rather than quietly use the other one. "
                f"Clearing this flag will retry.")
        src = d / "ebook/cover-src/cover.html"
        cover = d / "ebook/cover.png"
        # 🔴 SEAT THE WORDS BEFORE AUTHORING, HERE TOO. `ebook_cover` runs BEFORE
        # `cards_render` in the building phase, and the seating lived only in
        # cards_render and build_thumbnail — so the e-book cover was authored from
        # whatever the commission had written and only the OTHER TWO artefacts ever
        # got the rail's words. EP21 built a cover carrying an invented strapline
        # while its title card and thumbnail were correct (12 Aug 2026).
        print(f"    {seat_packaging_from_rail(ep, d)}")
        print(f"    {assert_names_are_the_boards(ep, d)}")
        # Author the page if it is missing. This is the halt that stopped EP12
        # first and the second of the four Hugh could not clear: it used to say
        # "stage one, then clear this flag" to a browser operator.
        author_missing_cover(d)
        self._off_the_faces(ep, "cover", src, active, author_missing_cover)
        if src.is_file():
            # The canvas comes from the page, which got it from the template.
            # The old hard-coded 1600x2263 (and the cover-src/cover.png override
            # that could disagree with both) are gone — see cover_canvas().
            w, h = cover_canvas(src)
            with heavy_turn(ep, "e-book cover"):
                try:
                    self.py("render_still.py", src, cover, w, h, cwd=d, tail=4000)
                except RuntimeError as e:          # the capture check (card_guard.py)
                    flag = capture_check_flag(e, {Path(src).stem: "the e-book cover"})
                    if flag is None:
                        raise
                    raise flag from None
                # Overlap/clip QC (the EP09 cover lesson): fail rather than ship a
                # cover whose text collides or clips.
                self.py("cover_check.py", src, str(w), str(h), cwd=d, timeout=180)
        elif not cover.is_file():
            raise EngineFlag(
                f"No e-book cover for {d.name}: ebook/cover-src/cover.html could not be "
                "authored and no ebook/cover.png exists. Clear this flag once one does.")
        shutil.copyfile(cover, d / "overlay/export/ebook-cover.png")
        return str(cover)

    def render_cards(self, ep) -> list[str]:
        d = self.dir(ep)
        export = d / "overlay/export"
        export.mkdir(parents=True, exist_ok=True)
        # 1. the standing pages + the assets an authored card needs
        stage_card_furniture(export)
        # 1b. the title card's photograph — a file copy, not a decision (A1)
        print(f"    {stage_title_hero(d)}")
        # 1c. THE WORDS COME FROM THE RAIL, and they are seated BEFORE anything is
        #     authored — not compared afterwards. EP20's title card carried the byline
        #     as its headline and an invented sentence beneath it, and every existing
        #     check passed because all of them lived inside episode.json.
        print(f"    {seat_packaging_from_rail(ep, d)}")
        print(f"    {assert_names_are_the_boards(ep, d)}")
        # 2. author whatever is missing; hand-authored pages are left alone
        author_missing_cards(d)
        # 2a. and the TITLE card, which used to be hand-made on every episode and
        #     halted every one of them with "Card TITLE has no clip in overlay/clips"
        print(f"    {author_missing_title(d)}")
        self._off_the_faces(ep, "title", next(iter(sorted(export.glob("*title*.html"))), None),
                            export / "title-hero.png", author_missing_title)
        # 2b. step the type down until it fits, BEFORE the checker judges it. Type
        #     size is a measurement, not a judgement (design §11), so it should never
        #     be a halt. Hand-authored pages are left alone here too.
        print(f"    {autofit_cards(d)}")
        # 2b-ii. …and the title card must say what the RAIL says. Graded on the BUILT
        #        page, because the page is what becomes the picture a viewer sees.
        print(f"    {assert_packaging_carries_the_rail(ep, d)}")
        # 2c. EVERY IMAGE A PAGE ASKS FOR MUST EXIST — checked HERE, before a single
        #     clip is rendered, because a page that cannot find its image renders ALT
        #     TEXT on a grey box and nothing downstream notices. EP15 shipped the end
        #     card that way: `self_qc` PASSED it and even reported "end card visible
        #     (luma 33)", because a grey box has a luma. The e-book's cover page came
        #     out blank white from the same missing file.
        #     Deliberately GENERAL — no list of expected files, so it cannot go stale
        #     as pages are added. That is why the list-based guards missed it:
        #     assert_standing_assets() names the standing pages, stage_title_hero()
        #     names the title hero, and this file was on neither.
        print(f"    {assert_page_images(export)}")
        # 2d. THE GATES A HAND-AUTHORED PAGE NEVER HAD. author_cards skips a
        #     block:"bespoke" card entirely — no schema, no trace gate, no
        #     invented-text gate — so for those pages this is the ONLY thing between
        #     a typed-in number and the screen. It asks the ARTEFACT what a generated
        #     card is asked of its episode.json, because for a bespoke card the
        #     episode.json is empty and the page is all there is.
        print(f"    {assert_bespoke_pages_are_sound(ep, self, d, export)}")
        # 3. HARD GATE before we spend Chromium on clips: a card with a collision
        #    would ship into the video AND the matching e-book figure (design §12).
        try:
            with heavy_turn(ep, "card check"):
                self.py("card_check.py", export, cwd=d, timeout=600)
        except RuntimeError as e:
            raise EngineFlag(
                "A card page has a layout collision and must not be rendered — it "
                "would ship into the video and the matching e-book figure. Each "
                "problem below names the elements and the overlap.\n"
                f"{str(e)[-900:]}")
        # 3b. …and somebody has LOOKED at each one, sound off (EP66 on). Before the clips,
        #     so a card that fails is changed before it costs a render.
        self.assert_stills_reviewed(ep, d, make=True)
        import card_review                                             # noqa: PLC0415
        card_review.set_label("Rendering the motion cards")      # the check is over; say so
        # 4. render every page to a clip — and every card is judged AS IT IS CAPTURED
        #    (card_guard.py, Jodie 23 Dec 2026 after EP64): its words really drawn in
        #    their own fonts, nothing spilling out of its panel. A card that fails is
        #    re-made once inside the batch; failing twice STOPS here, naming the card,
        #    instead of being retried — the re-make has already been spent.
        with heavy_turn(ep, "card render"):
            try:
                # tail=4000, not the default 800: the plain message names the card and
                # what was wrong, and it must arrive whole.
                self.py("render_cards_batch.py", export, d / "overlay/clips", cwd=d,
                        tail=4000)
            except RuntimeError as e:
                flag = capture_check_flag(e, card_names(self.epjson(ep)))
                if flag is None:
                    raise
                raise flag from None
        epj = self.epjson(ep)
        ids = [c["id"] for c in epj["cards"]]
        clips = [str(self._clip(ep, cid)) for cid in ids]    # verifies every card landed
        # 5. THE REVIEW IS NO LONGER RAISED HERE. It moved to step_cards_render in
        #    engine.py (3 Aug 2026) so the preview's public URL can be written into
        #    build_state BEFORE the flag interrupts the step — a flag raised from
        #    inside this method returns nothing, so the engine never got the chance
        #    to record where the picture lives.
        return clips

    def assert_stills_reviewed(self, ep, d: Path, make: bool = False) -> None:
        """The final render waits for a sound-off verdict on every card (engine/stills_review)."""
        def owed():
            return stills_review.owed(d, self.epjson(ep), ep.get("ep_number"), ep.get("status"))
        left = owed()
        if not left:
            return
        print("    card check owed: " + "; ".join(left))
        if not make:
            # The last door before the film. Nothing here can pass a card.
            raise EngineFlag(
                f"{_count(len(left), 'card')} still waiting for the card check, so the film has "
                "not been made. Clear this flag and the engine checks the cards again.",
                blockers=left)
        import card_review                                             # noqa: PLC0415
        try:
            return card_review.run(d, card_review.Tools(self, ep, d),
                                   lambda: [x.split(":", 1)[0] for x in owed()])["fixed"]
        except card_review.CardsNotRight as e:
            raise EngineFlag(card_review.not_right_text(e), blockers=owed()) from None
        except card_review.ReviewStopped as e:
            print(f"    the card check stopped: {e}")
            raise EngineFlag(card_review.STOPPED_TEXT, blockers=owed()) from None

    def cards_ready_for_the_film(self, ep) -> None:
        """The card check's second door, just before the film (Jodie, 28 Dec 2026).

        A card changed since its look gets a fresh one and a fresh clip, and now that
        Gordon's video has been timed, the set is measured: no long gap, nothing on screen
        at the same time. Called OUTSIDE the machine's turn, because a look is a wait."""
        import card_review                                             # noqa: PLC0415
        d = self.dir(ep)
        stale = {x.split(":", 1)[0] for x in
                 stills_review.owed(d, self.epjson(ep), ep.get("ep_number"), ep.get("status"))}
        if stale:
            if self.assert_stills_reviewed(ep, d, make=True):
                print(f"    {derive_timings(d)}")     # a new layout may be held longer
            card_review.set_label("")
            pages = [c["page"] for c in self.epjson(ep)["cards"] if c["id"] in stale]
            with heavy_turn(ep, "card render"):
                self.py("render_cards_batch.py", d / "overlay/export", d / "overlay/clips",
                        *pages, cwd=d, tail=4000)
        if not stills_review.applies(ep.get("ep_number"), ep.get("status")):
            return
        epj = self.epjson(ep)
        bad = (card_review.overlap_faults(d, epj)
               + card_review.gap_faults(d, epj, card_review.GAP_MEASURED_S))
        if bad:
            bad = [re.sub(r"\bC(\d+)\b", r"card \1", b) for b in bad]       # a name, not an id
            raise EngineFlag(
                "The cards are not spaced properly against Gordon's video, so the film has not "
                "been made:\n" + "\n".join(f"• {b[0].upper()}{b[1:]}." for b in bad) + "\n"
                "The one thing to do: ask Claude Code to fix the spacing, then clear this flag.",
                blockers=bad)

    def title_placement_review_for(self, ep, url=None):
        """Raise the placement review for this episode, if it has a title card."""
        d = self.dir(ep)
        png = d / "overlay/export/title-preview.png"
        if not png.is_file():
            return
        title_placement_review(d, png, url)

    def publish_title_preview(self, ep) -> str | None:
        """Put the title-card preview somewhere a BROWSER can open it.

        The review flag used to carry `G:\\My Drive\\…\\title-preview.png`. Hugh has no
        Windows machine with G: mounted, so the one flag in the build designed to be
        answered by looking at a picture could only be answered at this desk. This
        publishes it to the same public episode-assets bucket the cover A/B choices
        already use — no new mechanism, no schema change, and the URL is VERIFIED
        reachable by _publish_asset before it is handed back.

        Returns None (rather than raising) when there is no TITLE card or no clip:
        a missing preview must not become a second failure on top of the first.
        """
        d = self.dir(ep)
        try:
            epj = self.epjson(ep)
            if "TITLE" not in [c["id"] for c in epj.get("cards", [])]:
                return None
            png = title_preview(d, self._clip(ep, "TITLE"))
        except (EngineFlag, RuntimeError, OSError, KeyError):
            return None
        return self._publish_asset(png, f"{ep_folder(ep)}/title-preview.png")

    def poll_heygen(self, ep, polls_so_far):
        """The render is a HUMAN step; we only pick up the finished master via
        the API video_url (the ~189 kbps master — never the web download)."""
        # ⏱️ TIMED IN ITS PARTS, BECAUSE A STEP TIMED AS ONE NUMBER CANNOT ANSWER THE
        # QUESTION WE ARE ASKING OF IT. (18 Aug 2026, for E37 / batch 5.)
        # `heygen_download` measured 8.3 min on EP28's clean run and the plan proposed
        # moving it to a background thread for that saving. But this method is FIVE
        # things, not a fetch — download, trim, align (WhisperX), and two gates that
        # raise EngineFlag — and only the DOWNLOAD is separable. Whether the 8.3 minutes
        # is mostly transfer (worth moving) or mostly alignment (not movable, and it
        # would contend with cards_render for CPU) is the whole decision, and nobody
        # knows which. So: measure. Free, and it turns a premise into a fact.
        #     ⚠️ AND THE NUMBER MUST BE READ OFF POST-BATCH-6 CODE — batch 6 parallelises
        # the card capture, which makes the contention this would compete with WORSE.
        t = {}
        _t0 = time.monotonic()
        d = self.dir(ep)
        master = d / "renders/presenter-master.mp4"
        if not master.is_file():
            self._heygen_fetch(ep, master)         # returns only when downloaded
        import card_review                                             # noqa: PLC0415
        card_review.set_label("Getting Gordon's finished video ready")
        t["download"] = time.monotonic() - _t0
        _t0 = time.monotonic()
        with heavy_turn(ep, "presenter trim"):
            print(f"    {trim_master_lead_in(master)}")
        t["trim"] = time.monotonic() - _t0
        _t0 = time.monotonic()
        # ANYTHING SAID TWICE (A53), on the TRIMMED master, which is the take that ships;
        # before the matching and before Jodie is asked to listen. See check_false_starts.
        card_review.set_label("Checking Gordon doesn't say anything twice")
        print(f"    {check_false_starts(d, master)}")
        t["repeats"] = time.monotonic() - _t0
        _t0 = time.monotonic()
        # STANDING STEP, immediately after the trim (Jodie, 29 Jul 2026). Everything
        # downstream — card leads, the midroll anchor, b-roll offsets, the shot map
        # and the checks that grade them — derives from a transcript, so the good one
        # must exist BEFORE anything can reach for the constructed one. Same move as
        # the standing midroll chip: take what works and make it standing.
        print(f"    {align_to_script(d)}")
        t["align"] = time.monotonic() - _t0
        _t0 = time.monotonic()
        kbps = self._audio_kbps(master)
        # THE FLOOR IS 180 AND IT STAYS 180. An episode may raise a documented
        # exception in its OWN file — never by moving this number (Jodie, 5 Aug 2026,
        # EP16). Measured for reference: EP14 and EP15 masters are both 189.4 kbps.
        floor, why = 180.0, ""
        build = (self.epjson(ep).get("build") or {})
        if "audio_kbps_floor" in build:
            why = str(build.get("_audio_kbps_floor_why") or "").strip()
            if not why:
                # ⚠️ THE REASON IS NOT OPTIONAL. An exception that can exist without a
                # written reason becomes a silent normal — the next author copies the
                # key, nobody remembers why, and the standard has quietly moved.
                raise EngineFlag(
                    "episode.json sets build.audio_kbps_floor but gives no reason, so "
                    "I have not applied it. Lowering the audio standard for one episode "
                    "is allowed; doing it without writing down WHY is not, because the "
                    "next episode copies the key and nobody remembers. Add "
                    "build._audio_kbps_floor_why explaining why THIS episode's master "
                    "is allowed below the standard, then clear this flag.")
            floor = float(build["audio_kbps_floor"])
        if kbps and kbps < floor:
            raise EngineFlag(
                f"The presenter master's audio is {kbps:.0f} kbps — below the "
                f"{floor:.0f} kbps floor (the locked API standard is ~189). It was "
                "probably saved via the web-app Download button. Re-pull it via the "
                "API video_url, then clear this flag. If the API copy is unusable and "
                "this episode has to ship on a lower-bitrate master, that is a decision "
                "for Jodie: it needs build.audio_kbps_floor AND "
                "build._audio_kbps_floor_why in docs/episode.json, written down.")
        if kbps and floor < 180:
            # A USED EXCEPTION MUST BE VISIBLE IN THE RECORD, not only in the input
            # file — otherwise the run log shows a clean pass and the standard looks
            # intact when it was deliberately set aside.
            print(f"    ⚠️ AUDIO BELOW THE STANDARD, ALLOWED BY A WRITTEN EXCEPTION: "
                  f"{kbps:.0f} kbps against the locked 180 floor; this episode sets "
                  f"{floor:.0f}. Reason: {why[:400]}")
        t["gates"] = time.monotonic() - _t0
        # THE SPLIT, ON ONE LINE, IN THE RUN LOG. This is the whole evidence base for
        # E37 — whether batch 5 is worth building, shrinks to almost nothing, or is
        # dropped with a verdict. Read it off the first episode that runs post-batch-6.
        total = sum(t.values())
        print("    ⏱️ poll_heygen split: "
              + " · ".join(f"{k} {v:.1f}s ({100 * v / total:.0f}%)"
                           for k, v in t.items() if total)
              + f" · TOTAL {total:.1f}s"
              + "   [E37: only `download` is separable — see the backlog]")
        return str(master)

    def _heygen_fetch(self, ep, master: Path):
        key = self._env("HEYGEN_API_KEY")
        vid = ep.get("heygen_video_id")
        if not vid:                        # fall back to poll-by-project-name
            # 🔴 E20, LOGGED ON EP15 AND STILL BITING ON EP19. The rail does not record
            # the id of the thing it PAID FOR: nothing in this repo ever wrote
            # heygen_video_id — the schema says "engine | HeyGen id once picked up" and
            # the engine only ever READ it. So the id stayed null on every episode, and
            # the render was found by listing 100 videos and matching a TITLE.
            #     It works, and it is a guess. On EP19 Jodie could see a finished render
            # and the board showed nothing, which made a 10-second question into an
            # investigation. The named danger is worse than that: "Part 1 / Part 2 of the
            # same article are coming, and at 300 episodes titles will collide. The
            # failure then is not 'not found' — it is THE WRONG EPISODE'S RENDER,
            # silently." EP19 is a Part 1.
            #     The backlog's ideal fix — save the id when the job is created — is not
            # available to us: the render is started BY A HUMAN in HeyGen's own UI, which
            # is why there is no id to save. So: resolve by name ONCE, REFUSE TO GUESS
            # between two, and write the id down the moment it is known.
            name = ep.get("heygen_name") or ""
            # 🔴 v3, NOT v1. (EP65, 23 Dec 2026.) HeyGen RETIRED `/v1/video.list` and
            # `/v1/video_status.get` — both now answer HTTP 410 GONE, "has been retired.
            # Use GET /v3/videos instead" — and EP65's finished master failed three
            # fetches in a row. v3 also renamed the fields: `data` is the LIST itself,
            # and each entry carries `id` and `title` (v1: `video_id`, `video_title`).
            # Shapes taken from a real read-only probe, not from memory.
            req = urllib.request.Request(HEYGEN_V3_VIDEOS + "?limit=100",
                                         headers={"x-api-key": key})
            with urllib.request.urlopen(req, timeout=30) as r:
                vids = json.load(r).get("data") or []
            hits = [v for v in vids if name and name in (v.get("title") or "")
                    and v.get("status") == "completed"]
            if not hits:
                raise RuntimeError(f"no completed HeyGen render named {name!r} yet")
            if len(hits) > 1:
                # TWO PAID RENDERS AND NO WAY TO TELL WHICH IS THE APPROVED ONE. Taking
                # the newest would be a guess about which one a human meant to keep, and
                # the cost of guessing wrong is the whole episode narrated by the wrong
                # take. A human names it; the id then makes it permanent.
                listed = "\n".join(
                    f"    {v['id']}  created {v.get('created_at')}  "
                    f"{(v.get('title') or '')[:60]!r}" for v in hits)
                raise EngineFlag(
                    f"There are {len(hits)} completed HeyGen renders matching "
                    f"{name!r}, and I will not guess which one this episode should "
                    f"use — picking wrong means the whole video is the wrong take.\n"
                    f"{listed}\n"
                    f"Put the right one in the episode's heygen_video_id on the rail, "
                    f"then clear this flag. Nothing has been downloaded.")
            vid = hits[0]["id"]
            # WRITE IT DOWN NOW. This is the whole point: the next reader of this
            # episode — a person, the board, a re-run after a crash — gets an id
            # instead of repeating the search, and the title stops being load-bearing.
            try:
                import rail
                if ep.get("id"):
                    rail.set_fields(ep["id"], {"heygen_video_id": vid})
                    ep["heygen_video_id"] = vid
                    print(f"    recorded heygen_video_id={vid} on the rail "
                          f"(resolved by title — E20)")
            except Exception as e:                                    # noqa: BLE001
                # Never lose a good render over bookkeeping.
                print(f"    ⚠️ could not record heygen_video_id on the rail: {e}")
        req = urllib.request.Request(f"{HEYGEN_V3_VIDEOS}/{vid}",
                                     headers={"x-api-key": key})
        with urllib.request.urlopen(req, timeout=30) as r:
            url = (json.load(r).get("data") or {}).get("video_url")
        if not url:
            raise RuntimeError("HeyGen render found but no video_url yet")
        self._say_fetching()
        self._download_exact(url, master)

    @staticmethod
    def _say_fetching() -> None:
        """HeyGen has finished; from here it is only a download, and the board says that (A46)."""
        import card_review                                             # noqa: PLC0415
        card_review.set_label("Fetching Gordon's finished video")

    def collect_master(self, ep, url: str) -> None:
        """The finished video from the address the connector gave (A35)."""
        master = self.dir(ep) / "renders/presenter-master.mp4"
        if not master.is_file():
            master.parent.mkdir(parents=True, exist_ok=True)
            self._say_fetching()
            self._download_exact(url, master)

    @staticmethod
    def _download_exact(url: str, dest: Path, attempts: int = 3):
        """Download, and refuse to promote a short file to THE MASTER. (E22)

        ⚠️ THIS USED TO BE `copyfileobj` STRAIGHT INTO `.part`, THEN `rename`, WITH NO
        LENGTH CHECK — and a connection that drops mid-transfer ends the copy WITHOUT
        RAISING, so the short file became `presenter-master.mp4`.

        EP15, 4 Aug 2026: HeyGen stated **114,395,315 bytes**; **78,947,138** landed.
        Gordon stopped mid-word at 9:10 of a "13:31" file. **Every other check passed**,
        because an mp4 written with `faststart` carries `moov` at the FRONT, so ffprobe
        reads the full intended duration out of a file whose tail never arrived.
        > A FILE THAT IS THE RIGHT LENGTH IS NOT THE RIGHT FILE.
        > Duration is METADATA. The byte count is the truth — and the server states it.

        And the 35 MB gap had already been SEEN and explained away as re-encoding,
        *because the duration matched*. An observation you explain away is worse than
        one you never made: it leaves you confident. Hence a machine check, not care.
        """
        # 🔴 COUNT WHAT WE RECEIVED. DO NOT ASK THE FILESYSTEM.
        #
        # ══ EP18, 8 Aug 2026 — THIS GUARD FAILED A PERFECT FILE, THREE TIMES ══
        # covers_ab halted with "9,629,496 stated, 9,437,184 arrived" on every
        # attempt, on good home internet. Jodie spotted what made it diagnosable:
        # a dropped connection truncates at a DIFFERENT point each time, and
        # 9,437,184 is EXACTLY 9 MiB. Deterministic, and on a round binary
        # boundary — that is a buffer, not a network.
        #
        # MEASURED, both sides: fetching the same URL returns all 9,629,496 bytes
        # twice, byte-identical. Writing it to C: and stat-ing immediately gives
        # 9,629,496. Writing it to G: and stat-ing immediately gives 9,437,184 —
        # and 9,629,496 three seconds later, with the bytes on disk complete and
        # the sha256 matching the source.
        #     GOOGLE DRIVE'S VIRTUAL FILESYSTEM REPORTS SIZE LAZILY.
        # `shutil.copyfileobj` + `tmp.stat().st_size` asked a filesystem that had
        # not finished thinking, and believed it.
        #
        # ⚠️ AND IT IS THE EXACT INVERSE OF THE FAULT IT WAS BUILT FOR. EP15: a
        # genuinely short file that LOOKED complete. EP18: a complete file that
        # LOOKED short. Both are the same root — trusting something that reports
        # ON the artefact instead of the artefact itself. `stat()` is a proxy.
        # The bytes we counted through our own hands are not.
        #
        # 🔒 THE ORIGINAL GUARANTEE IS UNCHANGED. EP15's master would still be
        # refused: the read stops early, so the running total stops early too.
        # This only stops the filesystem's lag being read as a short download.
        # ── E-c: A DROPPED CONNECTION IS A TRANSIENT. THE MACHINE RETRIES IT. ──
        # Every flag this function ever raised said "retrying is the right move and
        # usually works" — and then asked a HUMAN to press the button that does it.
        # That is a chore, not a decision, and automation eats chores. The bound is
        # what keeps it honest: three verified attempts, then a human, so a genuinely
        # broken URL cannot spin. Nothing is re-charged — the render already exists.
        tmp = dest.with_suffix(".part")
        why = None
        for attempt in range(1, attempts + 1):
            got, stated = 0, None
            try:
                with urllib.request.urlopen(url, timeout=600) as r:
                    stated = r.headers.get("Content-Length")
                    stated = int(stated) if stated and stated.isdigit() else None
                    with open(tmp, "wb") as f:
                        while True:
                            chunk = r.read(1 << 20)
                            if not chunk:
                                break
                            f.write(chunk)
                            got += len(chunk)
            except Exception as e:                                    # noqa: BLE001
                why = (f"the connection failed ({type(e).__name__}: {e})", None, None)
            else:
                if stated is not None and got != stated:
                    why = ("the download stopped early", stated, got)
                elif stated is None and got == 0:
                    why = ("the download produced an empty file and the server did "
                           "not say how big it should have been", None, 0)
                else:
                    tmp.replace(dest)
                    if attempt > 1:
                        print(f"    download recovered on attempt {attempt} of "
                              f"{attempts} — {got:,} bytes, counted in")
                    return
            tmp.unlink(missing_ok=True)
            if attempt < attempts:
                wait = 5 * attempt
                print(f"    {why[0]} (attempt {attempt} of {attempts}) — "
                      f"retrying in {wait}s")
                time.sleep(wait)

        head, stated, got = why
        if stated is not None:
            short = stated - got
            raise EngineFlag(
                f"A download kept stopping early, so I have not kept it. I tried "
                f"{attempts} times. The server said the file is {stated:,} bytes and "
                f"only {got:,} arrived — {short:,} bytes short "
                f"({short / stated:.0%} of it missing).\n\n"
                "This matters more than it looks: a part-downloaded video still PLAYS, "
                "and still reports its full length, so it can look completely normal "
                "while the end of it is silent. Nothing has been charged again. If it "
                "keeps failing the connection is the thing to look at, not the render.")
        raise EngineFlag(
            f"A download failed {attempts} times and nothing usable arrived — {head}. "
            "Nothing has been kept and nothing has been charged again.")

    def _env(self, name):
        env = self.pp / ".env"
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip()
        raise EngineFlag(f"{name} is missing from PP Videos/.env — add it, then clear this flag.")

    def build_shot_map(self, ep) -> str:
        d = self.dir(ep)
        self.py("build_shot_map.py", d / "renders/presenter-master.mp4",
                d / "docs/spoken-words.txt", d / "renders", cwd=d)
        sm = d / "renders/shot-map.json"
        if not sm.is_file():
            raise RuntimeError("build_shot_map ran but renders/shot-map.json is missing")
        # A2 — DERIVE THE WINDOWS HERE, WHERE THE SRT AND THE SHOT MAP BOTH EXIST AND
        # NOTHING HAS USED THEM YET.
        #
        # derive_card_timings.py said "NOT WIRED INTO THE ENGINE. Run by hand." for
        # three episodes. Nobody ran it on EP13, so nine of thirteen cards entered
        # BEFORE their spoken cue — C1 by 9.6 seconds. A hand-run step is one Hugh
        # cannot perform at all, and it gets skipped exactly when it matters most:
        # after a long build, when everyone is looking at the render.
        # 2b — THE CUES MUST STILL BE IN THE SRT, and this is the first moment the SRT
        # exists to ask. `preflight_cards.cue_faults` already checks cues against the
        # approved SCRIPT at audit_inputs; EP24 C19 walked past it because the card was
        # edited AFTERWARDS — the over-full-card fix rewrote the cue long after the
        # pre-flight ran and long after Gordon had recorded.
        #     A CHECK THAT RUNS ONCE PROTECTS THE VERSION IT RAN ON.
        # Checked BEFORE derive_timings so the halt names the card, says the cue is not
        # in the render, and offers the nearest real spoken line to re-anchor to —
        # instead of derive_timings reporting an unplaceable card as a decision.
        srt = d / "renders/aligned.srt"
        if srt.is_file():
            import preflight_cards                                 # noqa: PLC0415
            bad = preflight_cards.cue_in_srt_faults(
                self.epjson(ep), srt.read_text(encoding="utf-8", errors="replace"))
            if bad:
                raise EngineFlag(
                    "A card is waiting for words that are not in the finished render. "
                    "That happens when a card is edited AFTER Gordon has recorded — a "
                    "tighten or a split may change what the card SAYS, but its cue has "
                    "to stay a phrase he actually speaks. Nothing has been assembled.\n\n"
                    + "\n".join("  · " + b for b in bad) +
                    "\n\nRe-point the cue in docs/episode.json to the spoken line quoted "
                    "above, then clear this flag.")
        print(f"    {derive_timings(d)}")
        return str(sm)

    def make_covers_ab(self, ep):
        """The two cover heroes, made UPFRONT in the gens-first batch so the pick
        reaches the operator DURING the render window (R7, 26 Jul 2026) — the
        build never parks mid-run on 'no e-book cover, needs a look'.

        Missing heroes are generated (previewed, ~2 credits each); staged ones are
        used as-is. Both are then PUBLISHED to Supabase storage, because the board
        renders https URLs only — local paths show as 'No cover yet' (EP09)."""
        d = self.dir(ep)
        hero_a, hero_b, active = self._hero_paths(ep)
        want = [(k, p) for k, p in (("hero_A", hero_a), ("hero_B", hero_b))
                if not p.is_file()]
        if want:
            self._generate_heroes(ep, want)
            self._reject_grey_skies(ep, want)
        self._reject_readable_covers(ep)
        if not active.is_file():
            shutil.copyfile(hero_a, active)        # A is active until a pick lands
        a, b = d / "thumbnail/cover-A.png", d / "thumbnail/cover-B.png"
        a.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(hero_a, a)
        shutil.copyfile(hero_b, b)
        folder = ep_folder(ep)
        # 🔴 THE STORAGE PATH IS VERSIONED TOO, and forgetting this would have been the
        # quietest fault in the feature. The hero FILES were versioned per round, but
        # both rounds still published to `<folder>/cover-A.png` — so opening round 2
        # would overwrite the image that round 1's archived `a_url` still points at, and
        # the "earlier rounds, still yours to pick" tiles would silently become the NEW
        # pictures. Jodie would be choosing between two copies of the same pair while
        # the board told her they were different. That is the EP15 shape again.
        sfx = self._round_suffix(ep)
        return (self._publish_asset(a, f"{folder}/cover-A{sfx}.png"),
                self._publish_asset(b, f"{folder}/cover-B{sfx}.png"))

    SKY_AGAIN = ("The whole sky is clear and cloudless, rich warm gold at the horizon rising to "
                 "clean deep blue above, lit by a low late-afternoon sun")

    def _reject_grey_skies(self, ep, made) -> None:
        """A cover just made with a grey, cloudy or hazy sky is made again, ONCE.

        🌅 Jodie, 30 Dec 2026: every horse episode's cover is golden hour under a clear sky,
        never grey. Only pictures made in THIS call are judged, never one a person staged. The
        prompt gains a stronger sky line, which changes its ledger key, so the second try
        is a real create through the same guard and ceiling. The grey one is kept beside
        it. Still grey: a person decides, once."""
        import sky_check
        def grey():
            prompts = dict(zip(("hero_A", "hero_B"), self._cover_prompts(ep)))
            return [(k, p, sky_check.picture(p)) for k, p in made
                    if broll_prompt_rules.wants_a_golden_sky(prompts[k])
                    and sky_check.picture(p)]
        bad = grey()
        if not bad:
            return
        prompts = dict(zip(("hero_A", "hero_B"), self._cover_prompts(ep)))
        for k, p, why in bad:
            print(f"    {k}: {why} — making it again once")
            prompts[k] = f"{prompts[k].rstrip().rstrip('.')}. {self.SKY_AGAIN}."
            p.replace(p.with_name(f"{p.stem}-grey-sky{p.suffix}"))
        self._save_cover_prompts(ep, prompts["hero_A"], prompts["hero_B"])
        self._generate_heroes(ep, [(k, p) for k, p, _ in bad])
        still = [k[-1] for k, _, _ in grey()]
        if still:
            raise EngineFlag(
                f"Cover {' and '.join(still)} came back with a grey, cloudy or hazy sky twice, and "
                "every horse episode needs a clear golden or blue one. Press “It’s sorted” to KEEP what is "
                "there. To have new ones made, ask Claude Code for new covers before you press it.")

    # ── READABLE WORDS AND SADDLECLOTH NUMBERS (A43, 29 Dec 2026) ────────────────────────
    PLAIN_AGAIN = "Clothing, caps, walls, rails, posts and signs are all plain and blank"
    PAGES = re.compile(r"\b(?:pages?|form ?guides?|newspapers?|magazines?|racebooks?|books?|notebooks?|papers?)\b", re.I)

    @classmethod
    def _plainer(cls, prompt: str) -> str:
        """The same picture, asked for again with nothing on it to read. It adds only facts about
        what is already in the picture, never a page or a horse that was not there."""
        lines = [cls.PLAIN_AGAIN]
        if cls.PAGES.search(prompt):
            lines.append("The printed side of every page is turned right away from the camera, so only "
                         "plain blank backs show")
        if broll_prompt_rules.shows_actual_horses(prompt):
            lines.append("Each saddlecloth is one flat, solid colour from edge to edge with nothing on it")
        return f"{prompt.rstrip().rstrip('.')}. " + ". ".join(lines) + "."

    def _readable(self, ep, items: dict) -> dict:
        """{name: what can be read} for these files. Never passes one that nobody looked at."""
        import words_check                                             # noqa: PLC0415
        rec = words_check.Record(self.dir(ep))
        for go in (1, 2):
            try:
                return rec.check(items)
            except Exception as e:                                     # noqa: BLE001
                print(f"    the look for readable words stopped (go {go}): {type(e).__name__}: {e}")
        raise EngineFlag(
            "I could not finish checking this episode's pictures for readable words and numbers, so "
            "I have not used them yet. Nothing is known to be wrong with them.\n\n"
            "The one thing to do: clear this flag, and I will look again.")

    def _reject_readable_covers(self, ep) -> None:
        """A cover with anything readable on it is made again ONCE, inside the credit limit. Asked
        of whichever pair is on offer, so a restart can't slip one past."""
        import words_check                                             # noqa: PLC0415
        if not scene_variety.applies(ep):
            return
        a, b, _ = self._hero_paths(ep)
        paths = {"hero_A": a, "hero_B": b}
        rec = words_check.Record(self.dir(ep))
        bad = self._readable(ep, paths)
        prompts = dict(zip(("hero_A", "hero_B"), self._cover_prompts(ep)))
        again = [k for k in bad if self.PLAIN_AGAIN not in prompts[k]
                 and not words_check.Record(self.dir(ep)).marked(paths[k], "asked")]
        for k in again:
            print(f"    {k}: readable: {'; '.join(bad[k])} — making it again once")
            prompts[k] = self._plainer(prompts[k])
        if again:
            self._save_cover_prompts(ep, prompts["hero_A"], prompts["hero_B"])
            for k in again:
                old = paths[k].with_name(f"{paths[k].stem}-readable{paths[k].suffix}")
                paths[k].replace(old)
                try:
                    self._generate_heroes(ep, [(k, paths[k])])
                except (EngineFlag, JobFailed) as e:   # over the credit limit, or it failed: keep what there is
                    print(f"    {k} was not made again: {e}")
                finally:
                    if not paths[k].is_file():
                        shutil.copyfile(old, paths[k])
            bad = self._readable(ep, paths)
        rec = words_check.Record(self.dir(ep))
        still = [k for k in bad if not rec.marked(paths[k], "asked")]
        import sky_check                                               # noqa: PLC0415
        grey = [k for k in again if k not in still and broll_prompt_rules.wants_a_golden_sky(prompts[k])
                and sky_check.picture(paths[k])]
        for k in still:
            rec.mark(paths[k], "asked")
        if still or grey:
            says = [f"Cover {k[-1]}: {'; '.join(bad[k])}" for k in still] + [
                f"Cover {k[-1]}: the new one has a grey, cloudy or hazy sky" for k in grey]
            raise EngineFlag(
                "I tried to get rid of something readable on the cover pictures and could not:\n\n"
                + "\n".join("  · " + s for s in says) +
                "\n\nThe one thing to do: press “It’s sorted” to KEEP them as they are. To have new ones "
                "made, ask Claude Code for new covers before you press it.")

    def paint_clip(self, ep, clip: str) -> bool:
        """A number on a saddlecloth painted out, FREE, before a spare or a remake (A45). True when the
        painted clip has taken the old one's place. The old one is kept. It is used only when it measures
        clean AND a fresh reader sees neither a number nor a smudge; anything else changes nothing."""
        import cloth_clean                                             # noqa: PLC0415
        import words_check                                             # noqa: PLC0415
        f = self.dir(ep) / "broll" / f"{clip}.mp4"
        rec = words_check.Record(self.dir(ep))
        seeds = rec.paintable(f)
        if not seeds or rec.marked(f, "paint_tried"):
            return False
        rec.mark(f, "paint_tried")
        away = f.parent / "_rejected"
        away.mkdir(exist_ok=True)
        new = away / f"{clip}-painted.mp4"
        try:
            with heavy_turn(ep, "painting out a number"):
                why = cloth_clean.clean(f, seeds, new)
            why = why or rec.check_painted(new)
        except Exception as e:                                         # noqa: BLE001
            why = [f"{type(e).__name__}: {e}"]
        if why:
            print(f"    {clip}: painting the number out was not clean enough ({'; '.join(why)})")
            return False
        shutil.copyfile(f, away / f"{clip}-before-paint.mp4")
        new.replace(f)                             # in one move, so the clip is never missing
        print(f"    {clip}: the number is painted out, and nothing was spent")
        return True

    def readable_clips(self, ep) -> dict:
        """{clip: what can be read in it} for this episode's clips."""
        if not scene_variety.applies(ep):
            return {}
        d = self.dir(ep) / "broll"
        made = {c: d / f"{c}.mp4" for c in self.broll_plan(ep) if (d / f"{c}.mp4").is_file()}
        self._remember_the_plan(ep)
        return self._readable(ep, made)

    def replace_clip(self, ep, clip: str, why: list) -> str | None:   # after paint_clip has said no
        """A clean spare of the same kind of scene, or the clip made again once. Returns the job
        to wait for, or None when neither could be had, with the old clip back in its place."""
        import clip_library                                            # noqa: PLC0415
        entry = next(b for b in self.epjson(ep)["broll"] if b["target"] == clip)
        f = self.dir(ep) / "broll" / f"{clip}.mp4"
        away = f.parent / "_rejected" / f"{clip}-readable.mp4"
        away.parent.mkdir(exist_ok=True)
        print(f"    {clip}: readable: {'; '.join(why)}")
        f.replace(away)
        try:
            spare = clip_library.spare(self.pp, entry.get("kind"))
            if spare:
                clip_library.take(self.pp, spare, int(ep["ep_number"]), f)
                self._set_broll(ep, clip, prompt=spare["prompt"], library_from=f"Clip-Library/{spare['file']}")
                print(f"    {clip}: a clean clip from the library takes its place")
                return f"staged-{clip}"
            again = self._plainer(entry["prompt"])
            if any(" seconds in" in w for w in why):
                again += (" Every tool, object and person is in the picture from the first moment to the last, "
                          "and nothing new appears.")
            if any("on the spot" in w for w in why):
                again += (" The horses cover ground with every stride, the turf streaming under them, and are clearly "
                          "closer to the camera at the end than at the start.")
            self._save_broll_prompt(ep, clip, again)
            print(f"    {clip}: no clean spare, so it is being made again once")
            return self.submit_broll(ep, clip)
        except EngineFlag as e:                        # over the credit limit, or nothing to make it with
            print(f"    {clip} was not made again: {e}")
            away.replace(f)
            return None
        except Exception:
            if not f.is_file():
                away.replace(f)
            raise

    def put_back_clip(self, ep, clip: str) -> str | None:
        """The remake failed at Higgsfield: the first clip goes back, so there is one to show and to keep."""
        f = self.dir(ep) / "broll" / f"{clip}.mp4"
        away = f.parent / "_rejected" / f"{clip}-readable.mp4"
        if f.is_file() or not away.is_file():
            return None
        shutil.copyfile(away, f)
        return str(f)

    def _set_broll(self, ep, clip: str, **values) -> None:
        path = self.dir(ep) / "docs/episode.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        next(b for b in data["broll"] if b["target"] == clip).update(values)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def _remember_the_plan(self, ep) -> None:
        """What every clip was made to show, so one dropped from the plan later still has it."""
        p = self.dir(ep) / "docs/clips-made.json"
        book = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
        now = {b["target"]: {"kind": b.get("kind"), "prompt": b.get("prompt") or ""}
               for b in self.epjson(ep).get("broll") or [] if not b.get("library_from")}
        if any(book.get(k) != v for k, v in now.items()):
            p.write_text(json.dumps({**book, **now}, indent=1, ensure_ascii=False), encoding="utf-8")

    def save_spare_clips(self, ep) -> list[str]:
        """Clips this episode made and is not using go to the clip library, if they are clean and
        bright (A43). Never stops a build: a spare not saved is not a fault in the episode."""
        import clip_library                                            # noqa: PLC0415
        import sky_check                                               # noqa: PLC0415
        p = self.dir(ep) / "docs/clips-made.json"
        if not scene_variety.applies(ep) or not p.is_file():
            return []
        saved = []
        try:
            using, spares = set(self.broll_plan(ep)), {}
            for name, made in json.loads(p.read_text(encoding="utf-8")).items():
                f = self.dir(ep) / "broll" / f"{name}.mp4"
                if name not in using and f.is_file():
                    if not (broll_prompt_rules.shows_actual_horses(made["prompt"]) and sky_check.clip(f)):
                        spares[name] = (f, made)
            bad = self._readable(ep, {n: f for n, (f, _) in spares.items()}) if spares else {}
            for n, (f, made) in spares.items():
                if n not in bad and clip_library.add(self.pp, f, int(ep["ep_number"]), made["kind"], made["prompt"]):
                    saved.append(n)
        except Exception as e:                                         # noqa: BLE001
            print(f"    clip library: not updated this time ({type(e).__name__}: {e})")
        return saved

    def grey_racing_clips(self, ep) -> list[str]:
        """The names of this episode's outdoor racing clips whose sky is not blue."""
        import sky_check
        import words_check                                             # noqa: PLC0415
        rec, out = words_check.Record(self.dir(ep)), []
        for b in self.epjson(ep).get("broll") or []:
            prompt, f = b.get("prompt") or "", self.dir(ep) / "broll" / f"{b['target']}.mp4"
            if (f.is_file() and not rec.marked(f, "accepted") and broll_prompt_rules.shows_actual_horses(prompt)
                    and broll_prompt_rules.wants_a_golden_sky(prompt)):
                why = sky_check.clip(f)
                if why:
                    print(f"    {b['target']}: {why}")
                    out.append(b["target"])
        return out

    @staticmethod
    def _round_suffix(ep) -> str:
        """"" for round 1, "-r2" after — matching the hero filenames on disk."""
        rnd = int((ep or {}).get("cover_round") or 1)
        return "" if rnd <= 1 else f"-r{rnd}"

    def regenerate_covers(self, ep, note: str = "", rejected=()):
        """A GENUINELY FRESH PAIR for the current cover round. Spends ~4 credits.

        🔴 WHAT WAS MISSING, AND WHY THE BUTTON HUNG. (EP20, 11 Aug 2026.) Opening a
        new round advanced the counter, archived the old pair and cleared the request —
        and then nothing generated anything. `covers_ab` had already run in the gens
        batch and never runs again, so the board went on showing the SAME REJECTED
        COVERS and waited for a pick that was never going to come. Jodie sat on a hang.

        THE PROMPTS ARE RE-WRITTEN FROM HER WORDS, NOT JITTERED. The design note is
        explicit that a mechanical variation answers a question she is not asking: "if
        the pair was rejected because the DIRECTION is wrong, a jittered version of the
        wrong direction is still wrong." So her note goes to a writer with the article
        and the rejected prompts, and it comes back with two new compositions. A new
        prompt is also a new sha, which is what lets the E16 ledger spend at all.
        """
        d = self.dir(ep)
        rnd = int((ep or {}).get("cover_round") or 1)
        self._commission_cover_prompts(ep, d, note, rejected)
        hero_a, hero_b, _active = self._hero_paths(ep)
        want = [(k, p) for k, p in (("hero_A", hero_a), ("hero_B", hero_b))
                if not p.is_file()]
        if want:
            self._generate_heroes(ep, want)
            self._reject_grey_skies(ep, want)
        for p in (hero_a, hero_b):
            if not p.is_file():
                raise EngineFlag(
                    f"round {rnd}'s cover hero {p.name} was not produced, so there is "
                    f"nothing new to show. Nothing has been changed on the board — the "
                    f"previous covers are still there to pick.")
        self._reject_readable_covers(ep)
        a, b = d / f"thumbnail/cover-A{self._round_suffix(ep)}.png", \
            d / f"thumbnail/cover-B{self._round_suffix(ep)}.png"
        a.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(hero_a, a)
        shutil.copyfile(hero_b, b)
        folder = ep_folder(ep)
        sfx = self._round_suffix(ep)
        return (self._publish_asset(a, f"{folder}/cover-A{sfx}.png"),
                self._publish_asset(b, f"{folder}/cover-B{sfx}.png"))

    # WHAT EACH KIND OF FILE IS, ASKED OF THE FILE ITSELF. A caller-supplied MIME
    # would be a list somebody maintains, and the one that mattered would be the
    # one nobody updated — fault #7. The suffix already knows.
    #
    # 🔴 IT IS NOT DECORATION. Sent as image/png (which is what this did for every
    # upload until 7 Aug 2026), a PDF DOWNLOADS instead of OPENING, and the e-book
    # link Hugh is given behaves differently from the one he was promised. The
    # upload succeeds either way, which is why it needs asserting rather than
    # assuming.
    CONTENT_TYPES = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".pdf": "application/pdf",
        ".txt": "text/plain; charset=utf-8",
        ".srt": "text/plain; charset=utf-8",
    }

    def _publish_asset(self, local: Path, obj: str) -> str:
        """Upload to the public episode-assets bucket and return the https URL —
        VERIFIED reachable AND verified to be SERVED AS THE RIGHT KIND OF THING,
        so a cover that wouldn't show on the board, or an e-book that downloads
        instead of opening, flags instead of passing quietly."""
        ctype = self.CONTENT_TYPES.get(local.suffix.lower())
        if ctype is None:
            raise EngineFlag(
                f"I don't know how to publish a {local.suffix or 'file with no'} "
                f"extension to the web, so {local.name} was NOT uploaded. Nothing "
                "is broken and nothing was lost — the file is still on the drive. "
                "Tell whoever looks after the engine which kind of file this is.")
        base = self._env("SUPABASE_URL").rstrip("/")
        key = self._env("SUPABASE_SERVICE_ROLE_KEY")
        data = local.read_bytes()
        req = urllib.request.Request(
            f"{base}/storage/v1/object/episode-assets/{obj}",
            data=data, method="POST",
            headers={"Authorization": f"Bearer {key}", "apikey": key,
                     "Content-Type": ctype, "x-upsert": "true"})
        with urllib.request.urlopen(req, timeout=300) as r:
            r.read()
        # 🔴 A REPLACED FILE MUST GET A NEW ADDRESS (Jodie, 23 Dec 2026). A re-publish
        # lands on the SAME object name, and the address used to be the same too — so
        # her browser AND the web cache in front of the bucket went on showing the OLD
        # file: EP65's corrected thumbnail and e-book on the board, and EP64's corrected
        # e-book still served stale an hour after the upload (cf-cache-status: HIT).
        # The address now carries the file's own fingerprint, so a changed file is a new
        # address that no cache has seen, and an unchanged one keeps its address. The
        # object name is untouched, so nothing that finds the file by name is affected.
        ver = hashlib.sha256(data).hexdigest()[:12]
        pub = f"{base}/storage/v1/object/public/episode-assets/{obj}?v={ver}"
        with urllib.request.urlopen(pub, timeout=300) as r:     # what a person receives
            served = (r.headers.get("Content-Type") or "").split(";")[0].strip()
            got = r.read() if r.status == 200 else b""
            if not got:
                raise EngineFlag(
                    f"Published {obj} but the public URL doesn't resolve — the board "
                    "can't show it. Check the episode-assets bucket, then clear this flag.")
        # …AND IT MUST BE THIS FILE. The upload reports success whatever it stored; an
        # address nobody has fetched before cannot be answered from a cache, so these
        # bytes are the bucket's.
        if hashlib.sha256(got).hexdigest() != hashlib.sha256(data).hexdigest():
            raise EngineFlag(
                f"{local.name} was uploaded, but the web is handing out a different file "
                f"at its address ({len(got):,} bytes, not {len(data):,}). Nothing on the "
                "drive is affected. Publishing it again usually sorts this out.")
        # ASSERT WHAT A PERSON RECEIVES, NOT WHAT WE SENT. The upload reports
        # success whatever it stored, and a PDF served as image/png still returns
        # 200 with bytes — it simply refuses to open in the browser.
        if served != ctype.split(";")[0]:
            raise EngineFlag(
                f"{local.name} is on the web but it is being served as {served!r} "
                f"instead of {ctype.split(';')[0]!r}. A browser would do the wrong "
                "thing with it — most likely download it rather than open it. "
                "Nothing else is affected; the file itself is fine.")
        return pub          # carries ?v=<fingerprint>: the board shows THIS file, never a cached one

    def publish_artefact(self, ep, local: Path | str) -> str:
        """Put a finished artefact on the web and return its https URL.

        The object name is DERIVED from the episode folder and the file's own
        name, so nothing has to be kept in step by hand and two episodes can
        never collide.
        """
        local = Path(local)
        return self._publish_asset(local, f"{ep_folder(ep)}/{local.name}")

    def publish_cover_lowres(self, ep):
        """Put the e-book cover's low-res copy on the web; its https URL, or None if
        the file is not there (Jodie, 1 Nov 2026: skip with a log note, never stop the
        build — it is a convenience for the publishing workflow, like the copy itself).

        Uploaded to the FIXED name `cover_lowres_object()`, not the local file's name,
        because a renamed folder carries the long name and the bucket must not.
        `_publish_asset` still verifies it is reachable and served as image/jpeg.
        """
        local = cover_lowres_file(self.dir(ep))
        if not local.is_file():
            return None
        return self._publish_asset(local, cover_lowres_object(ep))



    # ---- assembly: emit the graph, then run the documented ffmpeg command ---
    def _emit_graph(self, ep, which: str, gain: float = 0.0) -> Path:
        d = self.dir(ep)
        out = d / f"renders/pass{which}_graph.txt"
        r = self.py("assemble_episode.py", d / "docs/episode.json",
                    d / "renders/shot-map.json", which, f"{gain:g}", cwd=d, timeout=120)
        out.write_text(r.stdout, encoding="utf-8")
        return out

    def _measure_mix(self, d, inputs, graph) -> tuple[float, float]:
        """Mix the SOUND ALONE through the real encoder; (LUFS, true peak dBTP)."""
        tmp = d / "renders/_mix-level.m4a"
        try:
            self.run([*inputs, "-filter_complex_script", graph, "-map", "[aout]",
                      "-c:a", "aac", "-b:a", "192k", "-ar", "48000", tmp], cwd=d)
            r = self.run(["ffmpeg", "-hide_banner", "-nostats", "-i", tmp,
                          "-af", "ebur128=peak=true", "-f", "null", "-"], cwd=d)
        finally:
            tmp.unlink(missing_ok=True)
        tail = r.stderr.rsplit("Summary:", 1)[-1]
        lufs = re.search(r"\bI:\s+(-?[\d.]+)\s*LUFS", tail)
        peak = re.search(r"\bPeak:\s+(-?[\d.]+)\s*dBFS", tail)
        if not lufs or not peak:
            raise RuntimeError("the film's sound could not be measured before assembly")
        return float(lufs[1]), float(peak[1])

    def _level_the_mix(self, ep, d, inputs) -> float:
        """How much to turn the whole mix up so the FILM lands on the publish level.

        🔴 EP71, 28 Dec 2026: one blind loudnorm pass landed at -15.2 and failed QC after
        the whole film was built. Measured here first, for seconds of sound, not minutes
        of picture. A peak over the ceiling ends it: QC judges the film either way."""
        from publish_loudness import (LEVEL_CLOSE_LU, TARGET_LUFS, TARGET_TP, next_gain)
        gain, best = 0.0, None
        for _ in range(4):
            lufs, peak = self._measure_mix(d, inputs, self._emit_graph(ep, "SOUND", gain))
            print(f"    sound: whole mix {gain:+.2f} dB -> {lufs} LUFS, peak {peak} dBTP")
            if peak <= TARGET_TP and (best is None or
                                      abs(lufs - TARGET_LUFS) < abs(best[1] - TARGET_LUFS)):
                best = (gain, lufs)
            new = next_gain(gain, lufs)
            if abs(lufs - TARGET_LUFS) <= LEVEL_CLOSE_LU or peak > TARGET_TP or new == gain:
                break
            gain = new
        return best[0] if best else 0.0

    def assemble_passA(self, ep) -> str:
        d = self.dir(ep)
        # Asked again here, at the final render itself: a card re-made since the look is owed
        # a new one.
        self.assert_stills_reviewed(ep, d)
        graph = self._emit_graph(ep, "A")
        # input order: [0]=presenter, [1..N]=broll (broll[] order), [N+1]=logo chip
        cmd = ["ffmpeg", "-y", "-i", d / "renders/presenter-master.mp4"]
        for b in self.epjson(ep)["broll"]:
            cmd += ["-i", d / "broll" / f"{b['target']}.mp4"]
        cmd += ["-i", self.logo, "-filter_complex_script", graph, "-map", "[vout]",
                "-c:v", "libx264", "-crf", "14", "-preset", "veryfast", "-an",
                d / "overlay/_passA.mp4"]
        self.run(cmd, cwd=d)
        return str(d / "overlay/_passA.mp4")

    def assemble_passB(self, ep) -> str:
        d = self.dir(ep)
        epj = self.epjson(ep)
        standing = epj["build"].get("standing", {})
        content = [c["id"] for c in epj["cards"] if c["id"] not in standing.values()]
        # input order: [0]=_passA, [1..M]=content cards, then title/endcard/
        # warranty, presenter (audio), music — the layout the graphs are built for
        cmd = ["ffmpeg", "-y", "-i", d / "overlay/_passA.mp4"]
        for cid in content:
            cmd += ["-i", self._clip(ep, cid)]
        for role in ("title", "endcard", "warranty"):
            cmd += ["-i", self._clip(ep, standing[role])]
        cmd += ["-i", d / "renders/presenter-master.mp4", "-i", self.music]
        mid = epj["build"].get("midroll") or {}
        # A4 — A MISSING VALUE MUST NOT QUIETLY DROP THE CHIP.
        # This used to read `if mid.get("composite") and mid.get("clip")`, so a missing
        # `clip` silently assembled a video with NO like/subscribe chip at all — which
        # is exactly what EP13 shipped, while QC reported a chip present because it was
        # checking episode.json rather than the graph. A value nobody set is not a
        # decision to omit the chip; it is an omission, and omissions must be loud.
        if mid.get("composite"):
            clip_name = mid.get("clip")
            if not clip_name:
                raise EngineFlag(
                    "build.midroll.composite is true but build.midroll.clip is not set, so "
                    "the like/subscribe chip would be left out of the assembly entirely. "
                    "The chip is a STANDING asset — the same file every episode — so this "
                    "should have been filled in at authoring. Set it to "
                    "'midroll-lowerthird.mp4' and re-run.")
            clip_path = d / "overlay/clips" / clip_name
            if not clip_path.is_file():
                raise EngineFlag(
                    f"build.midroll.clip names {clip_name!r} but that file is not in "
                    f"overlay/clips. The chip is rendered from the standing "
                    f"assets/midroll-lowerthird.html — render it, then re-run.")
            cmd += ["-i", clip_path]                           # input MUSIC_IN+1
        # early e-book CTA — input MUSIC_IN+2 (or +1 with no chip). The ORDER here is
        # the contract with assemble_episode.py's `cta_in`; append, never insert.
        cta = epj["build"].get("early_cta") or {}
        if cta.get("clip"):
            # A4 again: a named asset that is not there must be LOUD, not dropped.
            cta_path = d / "overlay/clips" / cta["clip"]
            if not cta_path.is_file():
                raise EngineFlag(
                    f"build.early_cta.clip names {cta['clip']!r} but that file is not in "
                    f"overlay/clips, so the e-book card would be silently missing from the "
                    f"early call-to-action while the rest of the video assembled fine. "
                    f"Render the card, then re-run.")
            cmd += ["-i", cta_path]                            # input MUSIC_IN+2
        final = d / "output" / f"{ep_folder(ep)}-FINAL.mp4"
        graph = self._emit_graph(ep, "B", self._level_the_mix(ep, d, cmd))
        cmd += ["-filter_complex_script", graph, "-map", "[vout]", "-map", "[aout]",
                "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                "-movflags", "+faststart", "-map_metadata", "-1", "-dn", final]
        self.run(cmd, cwd=d)
        # 🔴 THE PLAIN END FRAME, APPENDED AFTER THE WARRANTY SLIDE (11 Aug 2026).
        # YouTube draws its end-screen boxes over the last 15-20s and the operator
        # does not choose where. Until now the warranty slide WAS the last thing on
        # screen — measured on EP20: warranty from ~427s to the final frame at 435.72 —
        # so the boxes would sit on the responsible-gambling text and the support
        # number. That is the one thing this channel cannot cover.
        #     APPENDED TO THE FINISHED FILE, never woven into the graph above, so the
        # warranty's fade, hold and timing are untouched by construction.
        print(f"    {self.append_end_frame(final)}")
        # A7 — SHIP THE SRT A VIEWER ACTUALLY READS, AND SHIP THE GOOD ONE.
        #
        # This said `renders/generated.srt` — the CONSTRUCTED file, interpolated from
        # spoken-words.txt, measured at a mean 5.15s error and a worst of 12.32s. The
        # alignment work re-pointed derive_card_timings and qc_episode to aligned.srt
        # and MISSED THIS LINE, so EP13's shipped captions were byte-for-byte the bad
        # file while the good one sat in the same folder, written two hours earlier.
        #
        # THE GENERAL FORM, worth more than the fix: the change reached every
        # INSTRUMENT and missed the ARTEFACT. Ask of every fix — what does a human
        # actually receive, and did the fix reach it?
        src, why = _shipping_srt(d)
        if src:
            shutil.copyfile(src, final.with_suffix(".srt"))
        print(f"    captions: {why}")
        return str(final)

    def _qc_integrity_gate(self):
        """Refuse to run QC unless qc_episode.py is exactly what is committed.
        Returns the HEAD blob sha; on any doubt it never returns."""
        from gitgate import assert_committed
        return assert_committed(
            QC_REL,
            gate="QC INTEGRITY GATE",
            why="qc_episode.py decides whether an episode is good enough to ship.\n"
                "Rather than judge this episode by rules nobody has reviewed, the\n"
                "engine stops here. The build so far is checkpointed and resumes.",
            code=5)

    def self_qc(self, ep, final_path) -> str:
        self._qc_integrity_gate()      # runs before we shell out. No bypass.
        d = self.dir(ep)
        head = str(self.epjson(ep).get("build", {}).get("title_head", 7.0))
        # --episode arms the end-sequence + midroll checks (the EP08 lessons)
        try:
            with heavy_turn(ep, "final check (QC)"):
                self.py("qc_episode.py", final_path, d / "renders/shot-map.json",
                        d / "output/qc", "--head", head,
                        "--episode", d / "docs/episode.json", cwd=d, timeout=900)
        except RuntimeError as e:
            # 🔴 THE FLAG SHOWED HER THE WRONG END OF THE REPORT. (EP35, 22 Aug 2026.)
            #
            # `run()` puts the LAST 800 characters of a failed tool's output into the
            # flag. For a traceback the tail IS the error, so that is right nearly
            # everywhere. For QC it is exactly backwards: the report opens with
            # `## HARD FAILS` and closes with a long list of PASSING notes, so the
            # operator's box filled with card cue timings, page counts and thumbnail
            # sizes — 8,800 characters of report, the last ~1,200 shown, and the one
            # line that mattered truncated off the top.
            #
            #     JODIE WAS SHOWN A WALL OF THINGS THAT WERE FINE AND NONE OF THE
            #     THING THAT WAS NOT. It cost her ten minutes on a one-line fault.
            #
            # So QC gets its own words instead of a slice of its stdout. The fails are
            # read from the report's OWN `## HARD FAILS` section — derived, so a hard
            # fail written next month appears here the day it is written and there is
            # no list for anyone to keep up to date (#7).
            fails = _qc_hard_fails(d / "output/qc/QC-REPORT.md")
            if not fails:
                raise                      # a crash, not a verdict — keep the tail
            # EngineFlag, not a retry: a hard fail is a statement about a finished
            # file that cannot change between attempts. The old path re-ran the whole
            # of QC three times over four minutes to print the identical report.
            what = "\n".join(f"• {f}" for f in fails)
            raise EngineFlag(
                f"I checked the finished episode and {_count(len(fails), 'thing')} "
                f"still wrong:\n\n{what}\n\n"
                f"Nothing else failed. When it's sorted, clear this flag and I'll "
                f"check the episode again from the top.") from None
        # 🚨 AND DOES THE LINK SERVE WHAT WE JUST BUILT? (EP30, 18 Aug 2026.)
        # Every other check in the studio asks whether the FILE is right. Not one asked
        # whether the file we SENT is the file we made — and EP30's e-book was corrected
        # under A27, verified on disk, and the board's link went on serving the old
        # uncorrected book. Jodie's eye caught it; nothing in the engine would have.
        #     Cheap here (two HEAD-sized fetches) and it costs a build nothing when it
        # passes. It NEVER fails the build: a publish that has not caught up is a real
        # thing to tell a human about, and not a reason to stop an episode that is
        # otherwise finished. See engine/verify_published.py for the standalone form —
        # which is the one that matters, because the dangerous rebuild happens LATER.
        print(f"    {published_links_match(ep)}")
        return str(d / "output/qc/QC-REPORT.md")

    def build_ebook(self, ep) -> str:
        """Figures from the cards, then the page, then the PDF.

        This was the LAST of the four halts Hugh could not clear. It used to say
        "Claude Code writes the e-book source … stage it, then clear this flag" to
        an operator working from a browser, and it stopped EP12 dead.

        The shell, the layout and the figures are now authored; the article BODY
        stays editorial and is written at script time, gated by the fidelity check
        rather than by a human read (see author_ebook.py's header).

        🆕 AND IF THE BODY IS NOT THERE, IT IS COMMISSIONED RATHER THAN DEMANDED.
        This is the point that halted EP17 with "the e-book article body is
        missing… it is written at SCRIPT time" — a true sentence and no help at
        all to somebody holding a browser. The engine knows the step, knows the
        file, knows the article and knows who writes it; it now asks, the same
        way `youtube_copy` does, and carries on.
        """
        d = self.dir(ep)
        # THE COVER GOES IN THIS PDF, AND THIS PDF GOES ON HUGH'S WEBSITE. Graded here,
        # against the rail, BEFORE a byte is published — EP20's cover carried the
        # invented strap line twice, once as the subtitle and once in front of the
        # standing attribution, and the e-book shipped with it (Jodie, 11 Aug 2026).
        # It is the same call the card and thumbnail paths make; the gate reads all
        # three artefacts, so whichever step runs first says so.
        print(f"    {assert_packaging_carries_the_rail(ep, d)}")
        print(f"    figures: {render_ebook_figures(d)}")
        if not (d / "ebook/body.html").is_file():
            import commission as com
            try:
                self._commission_ebook_body(ep, d)
            except com.CommissionHalt as h:
                # The writer's halt is already operator-shaped. The maintainer's
                # half goes to the run log — different readers, same event.
                if h.detail:
                    print(f"    (commission detail, for the log: "
                          f"{com._safe(h.detail)})", flush=True)
                raise EngineFlag(h.message)
        if _heading_title(ep):
            print(f"    {hand_over_script_notes(d, ep)}")
        print(f"    {author_missing_ebook(d, _heading_title(ep))}")
        src = d / "ebook" / f"{ep_folder(ep)}-ebook-source.html"
        if not src.exists():
            # Authoring succeeded but the page is not where it should be — that can
            # only be a hand-made source under a different name. Name what we
            # looked for rather than globbing and hoping.
            others = sorted(p.name for p in (d / "ebook").glob("*-ebook-source.html"))
            raise EngineFlag(
                f"The e-book source {src.name} is missing from {d.name}/ebook/."
                + (f" These are there instead: {', '.join(others)} — rename the one you "
                   f"want to {src.name}, or delete the stragglers." if others else
                   " Authoring reported success, so this is unexpected; check the ebook "
                   "folder."))
        out = d / "output" / f"{ep_folder(ep)}-ebook.pdf"
        with heavy_turn(ep, "e-book PDF"):
            self.py("build_ebook.py", src, out, cwd=d, timeout=600)
        print(f"    {assert_ebook_heading(out, ep)}")
        return str(out)

    def publish_thumbnail_preview(self, ep) -> str | None:
        """Put the finished thumbnail where a BROWSER can open it.

        Same mechanism and same reason as publish_title_preview: the flag used to
        carry a `G:` path on this machine's Drive, which nobody without this machine
        can open. Returns None rather than raising — a missing preview must not
        become a second failure on top of the first.
        """
        png = self.dir(ep) / "output" / f"{ep_folder(ep)}-thumbnail.png"
        if not png.is_file():
            return None
        try:
            return self._publish_asset(png, f"{ep_folder(ep)}/thumbnail-preview.png")
        except Exception:                                          # noqa: BLE001
            return None

    def thumbnail_placement_review_for(self, ep, url=None):
        """Raise the placement review for this episode's thumbnail, if it has one."""
        d = self.dir(ep)
        png = d / "output" / f"{ep_folder(ep)}-thumbnail.png"
        if not png.is_file():
            return
        thumbnail_placement_review(d, png, url, ep)

    def early_ask_message(self, ep, step):
        """(message, preview_url) for an ask raised EARLY at an assembly seam — or
        (None, None) if the artefact it is about does not exist yet, in which case the
        seam does nothing and the next seam asks again.

        The picture is the whole precondition: an ask that points at a file which is
        not there yet is worse than no ask.

        🔴 IT RETURNS THE URL AS WELL AS THE WORDS, AND THAT IS THE WHOLE FIX (EP31,
        19 Aug 2026). This uploaded the preview and then THREW THE URL AWAY, keeping it
        only inside the message text — so `_raise_early_ask` had nothing to write into
        `build_state.thumbnail_preview_url`, and the board showed the flag with NO
        PICTURE. Jodie had to click a link out of the message. The url is only written
        by `step_thumbnail`, thirteen minutes later on EP31, long after she was asked.
        Returning it also removes a duplicate upload: the same PNG was published twice.
        """
        if step != "thumbnail":
            return None, None
        d = self.dir(ep)
        png = d / "output" / f"{ep_folder(ep)}-thumbnail.png"
        if not png.is_file():
            return None, None
        url = self.publish_thumbnail_preview(ep)
        return thumbnail_placement_message(png, url, *hero_size_and_focus(d, ep)) + _heads_note(d, "thumbnail"), url

    def listen_to_the_master(self, ep) -> None:
        """Ask the human to LISTEN, once per master. See listen_to_the_master()."""
        d = self.dir(ep)
        master = d / "renders/presenter-master.mp4"
        if not master.is_file():
            return                      # nothing landed; the caller has bigger problems
        import auto_start                                              # noqa: PLC0415
        listen_to_the_master(d, master, LISTEN_FIRST if auto_start.started(ep) else None)

    def append_end_frame(self, final) -> str:
        """The plain branded tail YouTube's end screens sit on. Additive; never fails
        the build here — qc_episode is what refuses to ship without it, so a resize
        problem does not lose a finished assembly."""
        sys.path.insert(0, str(SKILL_DIR / "scripts"))
        import end_frame as ef
        try:
            return ef.append(Path(final), self.logo, self.music)
        except Exception as e:                                     # noqa: BLE001
            return (f"end frame: NOT appended — {str(e)[-300:]}\n"
                    "    (self_qc refuses to pass an episode without it, so this "
                    "cannot ship unnoticed)")

    def build_web_copies(self, ep) -> str:
        """Low-res web copies. Real work in BOTH providers, like render_cards — it is
        local Pillow on two PNGs, so faking it would leave the additive claim unproved
        on the only path the mock exercises."""
        return build_web_copies(ep, self.dir(ep))

    def build_thumbnail(self, ep) -> str:
        d = self.dir(ep)
        # THE WORDS COME FROM THE RAIL. Seated before authoring, graded after — see
        # seat_packaging_from_rail for what EP20 shipped without this.
        print(f"    {seat_packaging_from_rail(ep, d)}")
        print(f"    {assert_names_are_the_boards(ep, d)}")
        # Author it if it is missing — the third of the four halts Hugh could not
        # clear. It used to say "stage it, then clear this flag" to a browser.
        author_missing_thumbnail(d)
        pages = list((d / "thumbnail").glob("*thumbnail*.html"))
        if len(pages) != 1:
            raise EngineFlag(
                f"Expected exactly one *thumbnail*.html in {d.name}/thumbnail/, found "
                f"{len(pages)}. Authoring produces one; more than one means an older "
                "hand-made page is still there. Remove the one you do not want.")
        # Standard-template conformance guard (EP08 lesson): the standing thumbnail
        # recipe always carries the PP logo chip. A page without it was hand-rolled
        # off-template — flag rather than render a non-standard thumbnail.
        if "pp-logo-on-dark" not in pages[0].read_text(encoding="utf-8", errors="ignore"):
            raise EngineFlag(
                f"{pages[0].name} doesn't reference pp-logo-on-dark.png — it isn't built "
                "on the standing thumbnail template (assets/youtube-thumbnail-template.html). "
                "Rebuild it from the template, then clear this flag.")
        # THE HERO MUST BE THERE, and this is the guard that says so in words.
        #
        # TIGHTENED 28 Jul 2026. EP13 halted here with
        # `playwright TimeoutError: Page.wait_for_function: Timeout 60000ms exceeded`
        # because thumbnail/hero.png did not exist: render_still waits for every
        # image to reach naturalWidth > 0, a 404 never does, and the 60s timeout
        # became the guard BY ACCIDENT. The right outcome for the wrong reason, and
        # a stack trace no browser operator can act on.
        #
        # The check directly above is the same fault in miniature — it asks whether
        # the PAGE references the logo, which it does whether or not the horse is
        # there. Checking the markup is not checking the artefact. Same lesson as
        # the midroll luma probe.
        #
        # …and the words on it must be the RAIL's words. Graded here, on the authored
        # page, BEFORE a pixel is rendered — EP20's thumbnail put the byline in the
        # headline and an invented sentence underneath, and it reached a human.
        print(f"    {assert_packaging_carries_the_rail(ep, d)}")
        # A3 — DO THE COPY, DO NOT ASK A HUMAN TO DO IT.
        #
        # This used to raise a flag reading "It should be copied from
        # ebook/cover-src/hero.png" — asking a person to perform a copy the engine
        # ALREADY PERFORMS ITSELF three hundred lines earlier, at the cover pick
        # (`shutil.copyfile(pick, active)`). A browser operator cannot copy a file at
        # all, so it halted every episode and a human did it by hand on EP11 and EP12.
        # The flag even said so: "a rule with no enforcer". This is the enforcer.
        print(f"    {stage_thumbnail_hero(d)}")
        hero = d / "thumbnail/hero.png"
        if not hero.is_file():
            # Kept LOUD for the case the copy cannot fix: no picked hero to copy FROM.
            raise EngineFlag(
                f"The thumbnail hero is missing: {d.name}/thumbnail/hero.png\n"
                "THE THUMBNAIL HERO IS THE PICKED COVER HERO (Jodie, 28 Jul 2026) — the "
                "one chosen at the cover gate, already generated and already looked at. "
                f"The engine stages it automatically from {d.name}/ebook/cover-src/"
                "hero.png, but that file is not there either — so there is no picked "
                "hero to copy. Pick a cover first; that gate writes it.")
        self._off_the_faces(ep, "thumbnail", pages[0], hero, author_missing_thumbnail)
        out = d / "output" / f"{ep_folder(ep)}-thumbnail.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        with heavy_turn(ep, "thumbnail"):
            try:
                self.py("render_still.py", pages[0], out, "1280", "720", cwd=d,
                        timeout=300, tail=4000)
            except RuntimeError as e:              # the capture check (card_guard.py)
                flag = capture_check_flag(e, {Path(pages[0]).stem: "the thumbnail"})
                if flag is None:
                    raise
                raise flag from None
        # 🔴 THE REVIEW IS NO LONGER RAISED FROM IN HERE, and that is the same change
        # step_cards_render made for the title card on 3 Aug: a step that raises before
        # it returns never gets to RECORD anything, so the preview existed only as a
        # path inside the flag's prose and the board had nothing of its own to show.
        # It showed the title card's picture instead — for a flag whose own words say
        # "the thumbnail" (Jodie, 11 Aug 2026, reported twice).
        #     The caller now publishes this PNG, saves the URL, and only then raises.
        return str(out)

    # -- the commission: the machine needs an AUTHOR, not an operator ---------
    #
    # `youtube_copy` halts EVERY episode with "Claude Code writes the copy".
    # Hugh cannot clear it: no amount of fixing checks removes a halt that needs
    # PROSE WRITTEN rather than a button pressed. It is one of exactly two such
    # halts (the other is the script itself), and it is the cheapest place to
    # prove the relay — small artefact, an acceptance test that already exists,
    # and it sits at the END of the build, so a bad output costs a retry rather
    # than a render. See docs/DESIGN-engine-commissions-the-script.md.
    #
    # ⏸ STILL OFF — and this is the honest state, not a forgotten switch.
    #
    # Jodie approved switching it on 6 Aug 2026 "once the assertion is in and
    # proved". The WALLET ASSERTION is in and proved. THE COMMISSION ITSELF IS
    # NOT: five real dry runs against EP16's own inputs, and not one of them
    # produced the artefact through this code path. The writer keeps returning
    # PROSE instead of the typed verdict and reporting that its write was
    # declined — while the identical argv, built by build_argv() itself and run
    # with a SHORT prompt, writes the file and returns a conforming verdict every
    # time. THE CAUSE IS NOT ESTABLISHED, so it is not named here.
    #
    #     WRITTEN AND REVIEWED IS NOT LANDED, AND NEITHER IS "IT ALMOST WORKED".
    #
    # Turning it on now would put a step that cannot finish in front of an
    # episode, and the person who met it could not clear it — which is the exact
    # thing this whole job exists to remove.
    #
    # ENGINE_COMMISSION=1 enables it for a controlled test. The default flips to
    # ON in code — never in an environment variable — the day a dry run produces
    # the file end to end. A capability that depends on somebody remembering to
    # export something disappears the first time the supervisor restarts from a
    # different terminal (CLAUDE.md fault #7 in a feature flag).
    #
    # WHAT IT COSTS: rate limits, not money — commissions run on Jodie's Max
    # 🔴 RAISED 10 -> 15 ON 30 Aug 2026, AND THE REASON IS THAT TWO LIMITS ON ONE
    # OPERATION MUST BITE AT THE SAME MOMENT, OR THE TIGHTER ONE MAKES THE OTHER
    # DECORATIVE. (Jodie, 30 Aug 2026.) The commission's TIME floor went to 3000s
    # (50 min) the same night; at the measured rate — $9.28 over 2119s, so about
    # $0.26/min — a $10 bound runs out at ~38 minutes, INSIDE the 50 the clock now
    # allows. So the money bound would have cut off a job the clock had explicitly
    # been widened to permit, and the widening would have bought nothing.
    #     $15 covers the full 50 minutes at that rate with room to spare.
    # ⚠️ IT IS NOT A SPEND LIMIT — see the note below: commissions run on the Max
    # subscription and this number is NOTIONAL, a runaway-turn bound. Raising it
    # costs no money; it loosens a guard against a writer looping forever, which
    # is why 15 and not 50.
    # 🅿️ THIS DEFAULT IS WRITTEN IN FOUR PLACES IN THIS FILE (fault #2, one source
    # of truth). Not folded into a constant here because EP43 was mid-commission
    # when this landed and a mechanical four-site edit is the smaller risk; logged.
    # SUBSCRIPTION (established 6 Aug). ENGINE_COMMISSION_BUDGET_USD is a
    # RUNAWAY-TURN bound, not a spend limit; the number it caps is notional.
    def _commission_youtube_copy(self, ep, d: Path):
        import commission as com

        def find():
            hits = sorted((d / "output").glob("*youtube*.txt"))
            return hits[0] if hits else None

        want = f"{ep_folder(ep)}-youtube.txt"
        # A BRIEF THAT POINTS, NEVER A BRIEF THAT RESTATES. The standards are
        # read from the files themselves via --add-dir, so one edit to the kit
        # reaches this writer and a working session at the same time. Copying
        # the rules in here would be fault #2 with extra steps.
        # 🔴 ABSOLUTE PATHS FOR THE STANDARDS, AND IT IS NOT A STYLE CHOICE.
        # The first live dry run came back saying the repo reads were "refused by
        # the sandbox". They were not: this prompt said `docs/youtube-metadata-kit.md`,
        # the writer resolved it against its cwd — THE EPISODE FOLDER, WHICH HAS
        # ITS OWN docs/ — found nothing, and went looking outside the sandbox,
        # where place scoping correctly refused it. The scoping worked perfectly;
        # the PATH WAS A GUESS. (An id is a promise, a name is a guess — fault #0a,
        # wearing a relative path.) Named absolutely, a probe read it first time.
        docs = REPO_DIR / "docs"
        prompt = (
            "You are writing the YouTube title and description for a Practical "
            "Punting episode. You are running inside this episode's folder.\n\n"
            "READ FIRST, and follow them exactly. These two are ABSOLUTE paths "
            "outside this folder — do not look for them relative to where you "
            "are, and note that this episode has a docs/ folder of its own that "
            "is a DIFFERENT place:\n"
            f"  - {docs / 'youtube-metadata-kit.md'} — the format and house rules\n"
            f"  - {docs / 'PP-STANDARDS.md'} — the YouTube title rule\n"
            "Then, relative to this episode folder:\n"
            "  - docs/episode.json — the decided packaging\n"
            "  - docs/spoken-words.txt — what the episode actually says\n\n"
            f"WRITE the copy to output/{want}\n\n"
            "ONE decided title on line 1. Do NOT offer alternatives: a file that "
            "asks a question is a halt wearing a text file's clothes, and the "
            "title is derived, not chosen.\n"
            "EXCEPTION: if docs/episode.json has packaging.youtube_title_set_by, a person has "
            "set the title, and a Part X episode from EP73 ends with Hugh's own search words. "
            "Either way line 1 is packaging.youtube_title EXACTLY as written there, "
            "with no channel line added.\n"
            "Leave the e-book link as the placeholder the kit specifies — a human "
            "pastes the real one at upload.\n"
            # A POINTER WITH A CONSEQUENCE, NOT A RESTATEMENT: the banners are spelled
            # in the kit's File layout section (quoted there from the one form file),
            # and the engine cuts the description out of the file by them. Eight
            # episodes were written without them because nothing said so (4 Sep 2026).
            "LAY THE FILE OUT exactly as the kit's 'File layout' section shows — the "
            "two banner lines, spelled as printed there, with the description between "
            "them and the notes below. The engine cuts the description out of the file "
            "by those banners and REFUSES a file without them: nothing reaches the "
            "publish card and the episode halts.\n\n"
            + com.verdict_instructions()
        )
        return com.commission(
            prompt=prompt,
            place=d,
            what="the YouTube words",
            find_artefact=find,
            add_dirs=[REPO_DIR / "docs"],
            budget_usd=float(os.environ.get("ENGINE_COMMISSION_BUDGET_USD", "15")),
            timeout=com.TIMEOUT_S,
            model=os.environ.get("ENGINE_COMMISSION_MODEL") or None,
        )

    # ---- the THIRD call site: episode.json and the cards --------------------
    #
    # This is the halt Jodie met three minutes after approving EP17's words:
    # "Create-inputs are missing… Claude Code writes these at the create step
    # (the create brain is Phase 4). Stage them, then clear this flag." A flag
    # that NAMES ITS OWN AUTHOR and then asks a human to go and fetch him.
    #
    # ⚠️ IT FIRES ONLY WHEN THE SCRIPT IS ALREADY THERE. episode.json's cues must
    # be literal substrings of the approved script, and its beats are the script's
    # paragraphs — writing it without one would be guessing at both. If the script
    # is missing too, this stands aside and the old flag still speaks: that is the
    # NEXT call site, not this one.
    # `followup` IS THE REPAIR LEG. It arrives from commission_with_repair()
    # carrying the gate's own words, and it is appended to THIS brief rather than
    # replacing it, because every repair is a FRESH SPAWN — there is no session to
    # resume, so the writer that fixes the file has never seen the instructions
    # that produced it. Building the follow-up here keeps the brief in one home;
    # commission.py knows what the checks SAID and nothing about episode.json.
    def _commission_episode_json(self, ep, d: Path, *, followup: str | None = None,
                                 on_start=None):
        import commission as com
        import preflight_episode_json as pj

        target = d / "docs/episode.json"

        def find():
            return target if target.is_file() else None

        # THE CAPTURE AND THE REFERENCES, NAMED ABSOLUTELY. A relative `docs/…`
        # resolves against the CWD, which IS the episode folder, and the episode
        # has its own docs/. That trap cost the first YouTube run a whole cycle
        # and reported itself as a permissions fault.
        #
        # 🔴 THE LOOKUP IS `find_capture()` AND NOT A GLOB WRITTEN HERE. It used to
        # be three lines of glob in this function; the script's precondition needs
        # the same answer, and two copies of a pattern is one value in two places
        # with the fix reaching one reader. The MESSAGE below stays this call
        # site's own — it is met at a different moment than the script's, and a
        # sentence that serves both is wrong for whichever it was not written for.
        capture = find_capture(self.pp, ep["ep_number"])
        if capture is None:
            raise EngineFlag(
                "I cannot write this episode's settings without the captured "
                "article they describe, and I could not find it. Nothing has "
                "been written.\n"
                "The capture is made when the script is written; it is not there.\n"
                "Retrying will not fix this until the capture is in place.")

        # THE SAME TWO REFERENCES E26 WILL JUDGE IT AGAINST — asked of E26's own
        # resolver, so the brief cannot point at one pair while the gate uses
        # another. Showing real files beats describing a schema.
        # SAME FORMAT ONLY (EP50, 27 Sep 2026): the two-way EP49 was handed to a
        # single-presenter commission as a "shipped example" and its no-logo early-CTA
        # clip was copied. See pj.reference_dirs.
        refs = [d / "docs/episode.json"
                for _n, d in pj.reference_dirs(ep["ep_number"], 2, pj.fmt_of(ep))]

        docs = REPO_DIR / "docs"
        prompt = (
            "You are writing episode.json for a Practical Punting episode — the "
            "settings file the whole build reads: the beats, the motion cards, "
            "the b-roll, the cover and thumbnail wording and the e-book "
            "declarations. You are running inside this episode's folder.\n\n"
            "READ FIRST. These are ABSOLUTE paths outside this folder — do not "
            "look for them relative to where you are, and note that this episode "
            "has a docs/ folder of its own that is a DIFFERENT place:\n"
            f"  - {capture} — THE ARTICLE. Every figure you put on a card must be "
            "traceable to a sentence between its ARTICLE TEXT markers.\n"
            f"  - {docs / 'PP-EPISODE-JSON-SPEC.md'} — the file's own contract\n"
            f"  - {docs / 'PP-STANDARDS.md'} — the house rules, §0a and the cards\n"
            + "".join(f"  - {p} — a REAL, SHIPPED example. This episode will be "
                      f"judged for missing keys and changed types against this "
                      f"file.\n" for p in refs)
            + "Then, relative to this episode folder:\n"
            "  - docs/spoken-words.txt — THE APPROVED SCRIPT. The beats ARE its "
            "paragraphs, in order, and every card cue must be a literal substring "
            "of it.\n\n"
            f"WRITE the settings to docs/episode.json\n\n"
            + names_brief(ep)
            + _card_craft_note()
            + _card_vocabulary_note()
            + broll_prompt_rules.commission_brief()
            + scene_variety.brief(ep, self.pp) +
            "TRACE OR IT DOES NOT SHIP. Any value carrying a figure needs a "
            "trace{} entry quoting the SOURCE SENTENCE verbatim from the article, "
            "and the figure must actually appear in that sentence. A card once "
            "showed placings inferred from the order four horses were listed in; "
            "every automated check passed and it shipped. trace{} is what stops "
            "that.\n\n"
            "DO NOT INVENT. Never add a fact the article does not state, never "
            "correct one it does, and never round or tidy a figure. If something "
            "looks wrong it stands, and you say so in what_i_saw.\n\n"
            # 🔴 THE SAME RULE THE SCRIPT BRIEF CARRIES, ARRIVING HERE LATE.
            # It was written into _commission_script after five drafts in a row died
            # on a helpful tote conversion, and it worked: EP19's spoken words contain
            # no dollar price at all. Nobody put it in the CARD brief, so EP19 C8
            # shipped "$1.75 to $3.25" over the caption "in tote terms" — Jodie caught
            # it on the finished card, 9 Aug 2026.
            #     AND THE WORDING HAS TO DIFFER, which is why copying the script's
            # sentence would not have saved it. The script's rule is "never ADD a
            # figure the article does not state". Here the article DOES state the
            # conversion, in its own brackets — so that sentence does not forbid this
            # and a careful writer reading it would still put the dollars on the card.
            "AND NEVER PUT A CONVERTED PRICE ON A CARD, EVEN WHEN THE ARTICLE "
            "PRINTS THE CONVERSION ITSELF. Where the article gives odds and then "
            "glosses them — 'odds in the range 8/11 to 9/4 inclusive (that is, in "
            "tote terms, $1.75 to $3.25)' — the CARD carries the odds, 8/11 to 9/4. "
            "Not the dollars, and not 'in tote terms'. A 2004 UK fraction restated "
            "as a tote price is a number the viewer cannot check against anything "
            "they will meet today. The trace{} entry still quotes the WHOLE "
            "sentence, brackets and all: a trace is provenance, not words a viewer "
            "reads. (author_cards.py fails the build on this, so a card that "
            "converts will come back to you.)\n\n"
            + com.verdict_instructions()
        )
        if followup:
            # 🔴 FIX IN PLACE, DO NOT START AGAIN. A writer told only "this was
            # rejected" rewrites the whole 67 KB file and drags in a fresh set of
            # faults; the fault it was asked about is then fixed and two others
            # have appeared. Naming the file as ALREADY PRESENT and forbidding
            # unrequested change is what makes a repair converge.
            #
            # ⚠️ AND IT CANNOT LIE ITS WAY PAST THIS. commission()'s freshness
            # check compares the artefact's mtime against the START of this run,
            # so a writer that reads the complaint, decides the file is fine and
            # writes nothing gets a stale-artefact halt. The proof of a repair is
            # a NEW FILE, never a claim that one was made.
            prompt += (
                "\n\n"
                "======== AN EARLIER ATTEMPT AT THIS FILE WAS REJECTED ========\n"
                "docs/episode.json ALREADY EXISTS in this folder — it is your "
                "earlier attempt. READ IT FIRST, fix what is listed below, and "
                "write the corrected file back to docs/episode.json.\n"
                "Do NOT start again from nothing. Do NOT change anything the list "
                "does not mention: the rest of the file has already been checked "
                "and passed, and every change you make unasked is a new chance to "
                "break something that was right.\n\n"
                + followup
                + "\n\nThen return the verdict object as before."
            )
        verdict = com.commission(
            prompt=prompt,
            place=d,
            what="this episode's settings and cards",
            find_artefact=find,
            add_dirs=[REPO_DIR / "docs", capture.parent]
                     + [p.parent for p in refs],
            budget_usd=float(os.environ.get("ENGINE_COMMISSION_BUDGET_USD", "15")),
            # ⏱ 1800s, NOT THE 900 THE OTHER TWO USE — and the number is measured.
            # The first scratch run TIMED OUT at 900s. It had not stalled: it wrote
            # a complete 67 KB file at about EIGHTEEN MINUTES, so the ceiling cut
            # off a job that was working. This artefact is an order of magnitude
            # bigger than the other two — 27 beats, 16 cards each with content and
            # trace, 7 b-roll prompts, cover and thumbnail wording — and 900s was
            # a number carried over from a 2 KB one.
            # ⚠️ 1800 IS A BOUND WITH MARGIN, NOT A MEASUREMENT OF THE TYPICAL
            # CASE. One observation sets a floor, not a distribution. If a second
            # run lands near it, raise it on that evidence rather than on nerves.
            # C2 — SCALED BY THE JOB. A fixed 1800 cut off a WORKING writer on EP23 and
            # EP24 running. The approved script is the only size signal that exists at
            # this point (the beats and cards are the artefact being written), so the
            # ceiling is derived from it. Falls back to the measured floor when there is
            # no script to measure.
            timeout=com.epjson_timeout(
                (d / "docs/spoken-words.txt").stat().st_size
                if (d / "docs/spoken-words.txt").is_file() else None),
            # the board's own sentence while the writer works (#6)
            on_start=on_start,
            model=os.environ.get("ENGINE_COMMISSION_MODEL") or None,
        )
        return verdict

    # ---- the FOURTH call site: THE SCRIPT ITSELF ----------------------------
    #
    # THE LAST HAND-OFF. The other three call sites fill halts INSIDE a build; this
    # one runs BEFORE the engine can even claim the episode, because claim_next
    # refuses anything without `script_read` — and "I've read the script"
    # presupposes a script exists. See docs/DESIGN-the-pre-claim-drafting-pass.md.
    #
    # 🔴 THE ARTEFACT IS A FILE; THE HOME IS THE RAIL. The writer writes
    # docs/spoken-words.txt — the same derived cache `_script_from_rail` rebuilds
    # every build — so commission()'s existence-and-freshness check works unchanged.
    # The caller then seats those words with rail.seat_script_if_empty(), which is
    # the only way they ever reach script_snapshot.
    #
    # ⚖️ AND WHAT DOES NOT CHANGE: Jodie still reads it and still ticks "I've read
    # the script". The machine drafts; she stays the judge. Automation eats chores,
    # never decisions (A12).
    def _commission_script(self, ep, d: Path, gate=None):
        """`gate()` -> list of blocker strings, EMPTY MEANS PASS.

        🔴 THE FEEDBACK LOOP, AND IT IS NOT A NEW MECHANISM. `commission_with_repair`
        has existed since the episode.json commission was built, on the reasoning that
        a checker that good is a set of instructions — feed it back to the writer. The
        SCRIPT commission never used it: it called plain `commission()`, the engine ran
        the fidelity gate afterwards, and the rejection went to the run log where the
        writer could not see it. So each attempt started from zero, made the same
        mistake, and burned a whole 15-minute drafting cycle doing it. EP19 lost SIX
        drafts that way — five to one tote conversion, and the sixth to something else
        entirely, with the writer never once told what it had done.

        ⚠️ THE GATE IS INJECTED, NOT REIMPLEMENTED. It is the same callable the build
        halts on, passed in by the caller — not a copy living here that can drift from
        it (fault #2). With no gate supplied the behaviour is exactly as before.
        """
        import commission as com
        import episode_rulings                                 # the hook + script notes

        nn = int(ep["ep_number"])
        capture = assert_capture_for_script(self.pp, nn)      # piece 2's precondition
        spoken = d / "docs/spoken-words.txt"

        def find():
            return spoken if spoken.is_file() else None

        # The episode folder may not exist yet — this runs before the build ever
        # touches it. Making it is not a decision, it is where the work goes.
        spoken.parent.mkdir(parents=True, exist_ok=True)

        # 🔴 EVERY SOURCE BY ABSOLUTE PATH, AND NEVER BY SKILL DISCOVERY.
        # Claude Code finds project skills from the directory the session STARTED
        # in. A commission starts in the EPISODE folder, so walking up finds
        # `G:\My Drive\PP Videos\.claude\skills\` — one signpost, and nothing for
        # pp-episode-script. Commit c7f4e77 records what that costs: a script
        # written without the v1.2 fidelity tightening, "silently absent".
        # A relative `docs/…` is the same trap wearing different clothes: it
        # resolves against the episode folder, which has its own docs/.
        skills = REPO_DIR / ".claude/skills"
        docs = REPO_DIR / "docs"
        # THE MIDROLL LINE IS WORKED OUT HERE, NOT BY THE WRITER (Jodie, 9 Nov 2026):
        # every episode, horse and greyhound, takes the pool line UNUSED LONGEST. That
        # needs every earlier episode's files, which the writer cannot see — so the one
        # definition (render_ready.pool_line_unused_longest) answers and the prompt
        # names the line. If it cannot answer, the writer is told to use the pool's rule.
        try:
            sys.path.insert(0, str(SKILL_DIR / "scripts"))
            from render_ready import pool_line_unused_longest    # noqa: PLC0415
            _lid, _, _last = pool_line_unused_longest(str(d))
            midroll_note = (f"This episode's midroll line is {_lid} — the pool line unused "
                            "longest, worked out for you. Copy exactly that one.\n\n")
        except Exception:                                  # noqa: BLE001
            midroll_note = ("This episode's midroll line is the pool line unused longest "
                            "— see the pool file's rule.\n\n")
        prompt = (
            "You are writing the SPOKEN SCRIPT for a Practical Punting episode — "
            "the words Gordon says to camera, and nothing else. You are running "
            "inside this episode's folder.\n\n"
            "READ FIRST, all of them, and follow them exactly. These are ABSOLUTE "
            "paths outside this folder — do not look for them relative to where "
            "you are, and note that this episode has a docs/ folder of its own "
            "that is a DIFFERENT place:\n"
            f"  - {capture} — THE ARTICLE. This is what the episode is made of.\n"
            f"  - {skills / 'pp-episode-script/SKILL.md'} — the craft: the golden "
            "rule (0), who is talking (2), the process (3), and 4A-4K.\n"
            f"  - {skills / 'pp-my-audience-avatar/SKILL.md'} — WHO YOU ARE "
            "WRITING TO. One person, called Dave. Never 'punters in general'.\n"
            f"  - {docs / 'PP-STANDARDS.md'} — the governing standard. If it and "
            "anything else disagree, this wins.\n"
            f"  - {docs / 'midroll-line-pool.md'} — the midroll invitation is "
            "TAKEN from this pool, verbatim. You do not write it.\n"
            f"  - {docs / 'PP-operator-box-rule.md'} — how to word what_i_saw.\n\n"
            f"This is episode {nn}.\n\n"
            f"{midroll_note}"
            f"WRITE the spoken track to docs/spoken-words.txt\n\n"
            # ── THE RULE ABOVE ALL ────────────────────────────────────────────
            "======== THE RULE ABOVE ALL, AND IT OVERRIDES YOUR INSTINCTS ========\n"
            "THE ONLY ORIGINAL PROSE IN THE WHOLE SCRIPT IS: the opening framing "
            "line, the short transitions between beats, the midroll invitation, "
            "and the outro wind-down.\n"
            "EVERYTHING ELSE IS THE ARTICLE'S OWN SENTENCES. Lift them across, "
            "lightly tidied for the ear. Keep the author's actual phrasing wherever "
            "it will play aloud; reword only where the original genuinely will not "
            "lift to the spoken ear, and then as little as possible.\n"
            "A SCRIPT THAT PARAPHRASES THE ARTICLE'S BODY HAS FAILED, HOWEVER GOOD "
            "IT SOUNDS. A heavy rewrite is new, unapproved content and it drifts in "
            "meaning. Craft — hooks, loops, rhythm, signposting — is applied to how "
            "you PRESENT and SEQUENCE the article, never by rewriting its "
            "sentences, inventing facts, or reordering the argument.\n"
            "When craft pulls against fidelity, FIDELITY WINS.\n"
            "And never correct the article: not a figure that looks wrong, not a "
            "date, not a name. If something looks wrong it stands, and you say so "
            "in what_i_saw.\n"
            # 🔴 IN THE BRIEF, NOT ONLY IN THE SKILL. §4B forbids this and the writer
            # is told to read §4B — and it converted the odds anyway, on FIVE
            # consecutive drafts, because "never correct" does not read as "never
            # ADD" and helping an Australian tote audience feels like service, not
            # invention. The gate rejected all five and the bound exhausted twice.
            # A rule the reader has to go and find is not where the hand is.
            "AND NEVER ADD A FIGURE THE ARTICLE DOES NOT STATE — CONVERSION IS "
            "ADDITION. If the article says 8/11, say 'eight to eleven'. Do NOT also "
            "say '$1.75', 'one dollar seventy-five', or 'in tote terms…'. Fractional "
            "odds, decimal odds and tote prices are different notations, and "
            "translating between them asserts an arithmetic the author never "
            "printed. This is the single most common way this script has failed: "
            "five drafts in a row died on one helpful tote conversion. If a decimal "
            "price would genuinely help Dave, the article has to say it — otherwise "
            "it does not go in Gordon's mouth.\n\n"
            # ── the one instruction in the skill that does NOT apply ───────────
            "======== ONE OVERRIDE TO THE SKILL, RULED BY JODIE ========\n"
            "The skill's section 3 Step 2 tells you to run the article through a "
            "'signature concept finder'. DO NOT. There is no such step here.\n"
            "The hook comes from the AVATAR and the ARTICLE directly: find Dave's "
            "wound in this article — the thing he has already tried and failed at, "
            "or the thing he believes that is costing him — and open on it, in his "
            "own language, then let the article answer it.\n\n"
            "HOW YOUR WORK WILL BE JUDGED, so you can meet it exactly:\n"
            "  - NUMBERS AS WORDS. A bare numeral anywhere in the spoken track is a "
            "hard failure — the voice engine guesses and guesses wrong. Write the "
            "words you want to hear (section 4B).\n"
            "  - NO PRODUCTION-NOTES HEADER, no comment lines, no 'paste below this "
            "line' marker. The file holds what Gordon says out loud and nothing "
            "else: it is shown to a person as the script, and counted as the script.\n"
            "  - The midroll line must match the pool VERBATIM.\n"
            "  - The responsible-gambling line is word-for-word locked.\n\n"
            # THIS EPISODE'S OWN RULINGS (EP60, 17 Nov 2026): the approved hook as the
            # first line, and the rail's script_notes. "" when the row has neither, so an
            # episode without them gets this brief byte for byte as before.
            + episode_rulings.brief(ep)
            + com.verdict_instructions()
        )
        def _one(followup=None):
            return com.commission(
                # The followup is the gate's OWN WORDS, appended verbatim. The writer
                # is told what it actually did, not a paraphrase of it.
                prompt=prompt + (followup or ""),
                place=d,
                what="this episode's script",
                find_artefact=find,
                # The skills tree is added so the writer can READ it. It is still named
                # by absolute path above — --add-dir grants access, it does not tell
                # anybody where to look.
                add_dirs=[REPO_DIR / "docs", skills, capture.parent],
                budget_usd=float(os.environ.get("ENGINE_COMMISSION_BUDGET_USD", "15")),
                timeout=com.TIMEOUT_SCRIPT_S,
                model=os.environ.get("ENGINE_COMMISSION_MODEL") or None,
            )

        if gate is None:
            return _one()
        return com.commission_with_repair(
            attempt=_one, gate=gate, what="this episode's script",
            attempts=int(os.environ.get("ENGINE_SCRIPT_REPAIRS", "3")))

    # ---- the SECOND call site: the e-book article body ----------------------
    #
    # THE THIRD OF THE THREE PLACES THE MACHINE NEEDS AN AUTHOR (Job Zero). It
    # halted EP17 last night at `ebook_pdf` with "the e-book article body is
    # missing… it is written at SCRIPT time" — true, and no help at all to
    # somebody holding a browser. Same shape as the YouTube copy: prose that has
    # to be WRITTEN, not a button to press.
    #
    # ⚠️ AND IT IS THE CHEAPEST SECOND USER, for one reason: the acceptance gate
    # ALREADY EXISTS AND IS THE STRICTEST ONE WE HAVE. `author_ebook --check-only`
    # hard-fails unless every bare <p> is a character-for-character reproduction
    # of a source paragraph, in order, folding nothing — not case, not quotes, not
    # dashes. A commission with a gate that good is a commission whose failure
    # mode is "halt", never "quietly wrong".
    def _commission_ebook_body(self, ep, d: Path):
        import commission as com
        import preflight_cards as pc

        body = d / "ebook/body.html"

        def find():
            return body if body.is_file() else None

        # THE CAPTURE, NAMED ABSOLUTELY. This is the fault the YouTube brief hit
        # on its first live run: a relative `docs/…` resolves against the CWD,
        # which IS THE EPISODE FOLDER, and the episode has its own docs/. The
        # writer then looked outside the sandbox and place scoping correctly
        # refused it — and reported "the sandbox refused my reads", which sent a
        # session hunting a permissions bug that did not exist. An id is a
        # promise; a relative path is a guess.
        epj = json.loads((d / "docs/episode.json").read_text(encoding="utf-8"))
        rel = pc.capture_rel(epj)
        capture = (self.pp / rel) if rel else None
        if not capture or not capture.is_file():
            raise EngineFlag(
                "I cannot write the e-book without the captured article to copy "
                "from, and I could not find it. Nothing has been written.\n"
                "The episode's settings name the capture file; that file is not "
                "where it says it is.\n"
                "Retrying will not fix this until the capture is in place.")

        docs = REPO_DIR / "docs"
        prompt = (
            "You are writing the ARTICLE BODY of a Practical Punting e-book. You "
            "are running inside this episode's folder.\n\n"
            "READ FIRST, and follow them exactly. These are ABSOLUTE paths "
            "outside this folder — do not look for them relative to where you "
            "are, and note that this episode has a docs/ folder of its own that "
            "is a DIFFERENT place:\n"
            f"  - {capture} — THE ARTICLE. Everything between the "
            "'---- ARTICLE TEXT BEGINS ----' and '---- ARTICLE TEXT ENDS ----' "
            "markers, and nothing above or below them.\n"
            f"  - {docs / 'PP-STANDARDS.md'} — the E-book section: the class "
            "vocabulary you may use, and §0a on never improving the article.\n"
            "Then, relative to this episode folder:\n"
            "  - docs/episode.json — ebook.departures, ebook.omit_paragraphs and "
            "figures[], which decide what you may change and which figures exist\n\n"
            "WRITE the body to ebook/body.html\n\n"
            "THE ARTICLE BODY ONLY. No <html>, no <style>, no page setup, no "
            "cover, no marketing page, no warranty page — every one of those is "
            "standing furniture and a second copy makes the book print it twice.\n"
            "EVERY BARE <p> MUST BE THE ARTICLE'S OWN PARAGRAPH, CHARACTER FOR "
            "CHARACTER, IN ORDER. Copy them across and resist every instinct to "
            "improve them: do not fix a figure that looks wrong, tidy a date, "
            "correct a name or smooth an inconsistency. An oddity in the source "
            "is the author's and it stands.\n\n"
            + _ebook_vocabulary_note() +
            "HOW YOUR WORK WILL BE JUDGED, so you can meet it exactly. A machine "
            "compares every bare <p> against the article's paragraphs and folds "
            "NOTHING — not case, not curly quotes, not dashes, not punctuation, "
            "not whitespace inside a sentence. One changed character fails it and "
            "names the word. Anything you do not reproduce must be quoted "
            "verbatim in episode.json -> ebook.omit_paragraphs; there is no way "
            "to drop a paragraph silently.\n\n"
            + com.verdict_instructions()
        )
        verdict = com.commission(
            prompt=prompt,
            place=d,
            what="the e-book article body",
            find_artefact=find,
            add_dirs=[REPO_DIR / "docs", capture.parent],
            # 🚫 THE DEFAULT TOOLS, AND DELIBERATELY NO Bash.
            # The obvious move is to let the writer run `author_ebook --check-only`
            # itself and iterate. It is the wrong move: `--add-dir` scopes the FILE
            # tools to a place, and a shell is scoped to nothing — it can cd
            # anywhere and run anything, including git. That trades Jodie's
            # place-and-time rule for a convenience the design does not need,
            # because THE ENGINE RUNS THE GATE ITSELF below. A writer's "I checked
            # and it passed" would be a report, and this whole mechanism exists
            # because a report is not an artefact.
            budget_usd=float(os.environ.get("ENGINE_COMMISSION_BUDGET_USD", "15")),
            timeout=com.TIMEOUT_S,
            model=os.environ.get("ENGINE_COMMISSION_MODEL") or None,
        )
        # 🔴 THE FOURTH GATE, AND IT IS THE ONE THAT MATTERS HERE.
        # commission() already proved: a valid envelope, a typed verdict of ok,
        # and an artefact that EXISTS and is NEWER than the run. None of that
        # says the words are the ARTICLE'S words. The writer was asked to run
        # this itself — and "I ran it and it passed" is a report, exactly the
        # kind of proxy the whole design refuses. So it is run again, here, by
        # the engine, against the file on disk.
        check = subprocess.run(
            [sys.executable, str(SKILL_DIR / "scripts/author_ebook.py"),
             str(d / "docs/episode.json"), str(d / "ebook"), "--check-only"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=180)
        if check.returncode:
            raise EngineFlag(
                "The e-book body was written but it does not reproduce the "
                "article exactly, so it has not been accepted. Nothing "
                "downstream will use it.\n"
                "The message below names the exact word where it departs.\n"
                + (check.stderr or check.stdout).strip()[-1200:])
        print(f"    fidelity gate: {(check.stdout or '').strip().splitlines()[-1]}")
        return verdict

    def save_youtube_copy(self, ep) -> str:
        import commission as com

        d = self.dir(ep)
        # The title on the board may have been set by hand since the cards were built. Seat it
        # again first, so the copy is written with it and can never overwrite it with an older one.
        epj = self.epjson(ep)
        sys.path.insert(0, str(SKILL_DIR / "scripts"))
        import youtube_title as _yt
        if (epj.get("packaging") or {}).get("youtube_title_set_by") or _yt.series_head(epj):
            print(f"    {seat_packaging_from_rail(ep, d)}")
            print(f"    {assert_names_are_the_boards(ep, d)}")
            epj = self.epjson(ep)
            if _yt.series_head(epj) and not _yt.set_by_hand(epj) \
                    and not _yt.search_words(epj["packaging"].get("youtube_title")):
                raise EngineFlag(
                    f"The YouTube title still needs Hugh's search words. So far it is "
                    f"\u201c{_yt.series_head(epj)}\u201d, and I don't make them up.\n"
                    f"The one thing to do: type them in the search words box on this card, press "
                    f"Save, then clear this flag.")
        hits = list((d / "output").glob("*youtube*.txt"))
        # 🔴 ON BY DEFAULT, IN CODE, FOR THIS ONE STEP — 6 Aug 2026.
        # Jodie: "I want the youtube copy thing fixed please!"
        #
        # The comment above said the default flips ON "the day a dry run
        # produces the file end to end". It did: 6,492 bytes written through
        # the real path on EP17's own inputs, a conforming verdict, status ok,
        # unread_sources empty, and check_youtube_title passing on the result.
        # The five earlier failures were a MANGLED COMMAND LINE, not a writer
        # refusing to write — claude.CMD is a batch shim and cmd.exe ate the
        # brief along with --output-format, --json-schema and --allowedTools.
        # Fixed by commission.strip_prompt_from_argv(); the brief goes on stdin.
        #
        # DEFAULT-ON RATHER THAN AN EXPORT, deliberately: a capability that
        # depends on somebody remembering to set a variable disappears the
        # first time the supervisor restarts from a different terminal.
        # ENGINE_COMMISSION=0 is the off switch and stays.
        #
        # ⚠️ THIS STEP ONLY. The SCRIPT commission is not switched on by this
        # and has no call site yet — one place, proved, before any second one.
        enabled = os.environ.get("ENGINE_COMMISSION", "1") != "0"
        if not hits and enabled:
            try:
                v = self._commission_youtube_copy(ep, d)
            except com.CommissionHalt as h:
                # The writer's halt is ALREADY operator-shaped. The maintainer's
                # half goes to the run log — different readers, same event.
                if h.detail:
                    print(f"    (commission detail, for the log: "
                          f"{com._safe(h.detail)})", flush=True)
                raise EngineFlag(h.message)
            print(f"    commissioned copy cost ${v.get('_cost_usd', 0):.2f} "
                  "— record it against the design's $10-30 guess", flush=True)
            hits = list((d / "output").glob("*youtube*.txt"))
        if not hits:
            extra = ("" if enabled else
                     "\n\n(The studio can write this itself, but that has been "
                     "switched off for this run.)")
            raise EngineFlag(
                "The YouTube title/description file is missing. Claude Code writes the "
                "copy per docs/youtube-metadata-kit.md (Jodie's ruling, 26 Jul 2026 — "
                "ownership moved from Cowork to the build side; Jodie uploads). Save it "
                f"as {d.name}/output/{ep_folder(ep)}-youtube.txt, then clear this flag."
                + extra)
        # THE ACCEPTANCE TEST RUNS WHOEVER WROTE THE FILE. A commissioned draft
        # gets no easier a ride than a hand-written one — that is the whole
        # reason this is the cheapest place to prove the mechanism.
        check_youtube_title(d, hits[0])
        return str(hits[0])
