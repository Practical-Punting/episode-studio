#!/usr/bin/env python3
"""auto_start.py — which episodes run from "start" to Gordon's video, and are they cleared to.

    python -X utf8 engine/auto_start.py EP72        start it, ON JODIE'S WORD ONLY

One definition, asked by the claim door (rail.py), the engine and the script check. The board
asks the same questions in app.js (`isAuto`, `autoMissing`, `autoPassed`).

Ruling A35 (Jodie, 28 Dec 2026): from EP72, single presenter, starting an episode is her go for
the script and for one HeyGen video. A pass here is the machine's and is recorded as "checked
automatically". It is never her approval, and nothing here ever ticks one.

State lives in the row's build_state, so the database needs no new column:
    auto_start   {at, by}                 she pressed start, or said so
    auto_script  {fingerprint, …}         the script that passed, and what it was checked with
    heygen       {status, video_id, …}    see heygen_send.py
"""
from __future__ import annotations

import hashlib
import sys

FIRST_EP = 72
NEEDED = (("source_url", "the article link"), ("title", "the title"), ("hook", "the hook"),
          ("byline", "the byline"), ("script_notes", "the script notes"))


def applies(ep) -> bool:
    try:
        return int(ep.get("ep_number") or 0) >= FIRST_EP and (ep.get("format") or "single") != "two-way"
    except (TypeError, ValueError):
        return False


def missing(ep) -> list[str]:
    return [words for f, words in NEEDED if not str(ep.get(f) or "").strip()]


def _state(ep) -> dict:
    s = ep.get("build_state")
    return s if isinstance(s, dict) else {}


def started(ep) -> bool:
    return applies(ep) and bool(_state(ep).get("auto_start"))


def sha(text: str) -> str:
    return hashlib.sha256(str(text or "").strip().encode("utf-8")).hexdigest()


def fingerprint(ep, script: str | None = None) -> str:
    """The script and everything of hers it was checked against. Change a word: a new one."""
    return sha("\0".join([sha(ep.get("script_snapshot") if script is None else script)]
                         + [str(ep.get(f) or "").strip() for f, _ in NEEDED[1:]]))


def passed(ep) -> bool:
    rec = _state(ep).get("auto_script")
    return (started(ep) and bool(str(ep.get("script_snapshot") or "").strip())
            and isinstance(rec, dict) and rec.get("fingerprint") == fingerprint(ep))


def main(argv) -> int:
    import datetime as dt
    import rail
    if len(argv) != 1 or not argv[0].upper().removeprefix("EP").isdigit():
        print(__doc__)
        return 2
    n = int(argv[0].upper().removeprefix("EP"))
    ep = next((e for e in rail.list_queued() if e.get("ep_number") == n), None)
    if ep is None:
        print(f"EP{n} is not waiting on the board, so there is nothing to start")
        return 1
    if not applies(ep):
        print(f"EP{n} is not one of the episodes that start this way (single presenter, EP{FIRST_EP} on)")
        return 1
    if missing(ep):
        print(f"EP{n} can't start yet. Still needed: {', '.join(missing(ep))}")
        return 1
    if started(ep):
        print(f"EP{n} has already been started")
        return 0
    row = rail.start_auto(ep, {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                               "by": "Claude Code, on Jodie's word"})
    print(f"EP{n} started" if row else f"EP{n} changed while I was starting it; try again")
    return 0 if row else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
