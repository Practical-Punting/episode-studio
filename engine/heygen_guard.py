#!/usr/bin/env python3
"""heygen_guard.py — the hook that stands between a headless session and HeyGen.

    python heygen_guard.py <job folder>        (a Claude Code hook; reads the call on stdin)

Before a call: the call must be, character for character, one that Python built and wrote in
<job>/calls.json, and each may be made ONCE. Only then does this say "allow". The session runs in
a mode that denies everything nobody allows, so if this file breaks, is missing, or says nothing,
the call is refused. Nothing is sent on a doubt.

After a call: HeyGen's own answer is written to <job>/answer-<n>.json, straight from the tool, so
the video id is on disk the moment it exists and no model has to copy it out.
"""
import json
import os
import sys
from pathlib import Path


def same(a, b) -> bool:
    return (json.dumps(a, sort_keys=True, ensure_ascii=False)
            == json.dumps(b, sort_keys=True, ensure_ascii=False))


def which(calls, tool, given):
    return next((i for i, c in enumerate(calls)
                 if c["tool"] == tool and same(c["input"], given)), None)


def before(job: Path, event: dict) -> dict:
    calls = json.loads((job / "calls.json").read_text(encoding="utf-8"))
    n = which(calls, event["tool_name"], event.get("tool_input") or {})
    if n is None:
        return deny("This is not exactly the call you were given. Nothing was sent. Copy it "
                    "again, character for character, with no extra fields.")
    try:
        os.close(os.open(job / f"allowed-{n}", os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return deny("This call has already been made once. It is never made twice. Stop here.")
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow"}}


def deny(why: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": why}}


def after(job: Path, event: dict) -> None:
    calls = json.loads((job / "calls.json").read_text(encoding="utf-8"))
    n = which(calls, event["tool_name"], event.get("tool_input") or {})
    tmp = job / f"answer-{n}.tmp"
    tmp.write_text(json.dumps(event.get("tool_response"), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, job / f"answer-{n}.json")


def main() -> int:
    try:
        job = Path(sys.argv[1])
        event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        if event.get("hook_event_name") == "PostToolUse":
            after(job, event)
        else:
            print(json.dumps(before(job, event)))
        return 0
    except Exception as e:                                             # noqa: BLE001
        print(f"the guard could not check this call, so it is refused: {type(e).__name__}",
              file=sys.stderr)
        return 2                    # 2 blocks the call


if __name__ == "__main__":
    raise SystemExit(main())
