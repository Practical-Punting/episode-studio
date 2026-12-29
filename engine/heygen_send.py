#!/usr/bin/env python3
"""heygen_send.py — Gordon's video, asked for once, from a script that has been checked.

WHY (Jodie, 28 Dec 2026, ruling A35): from EP72, single presenter, her "start" is the go for the
script and for ONE HeyGen video. She no longer copies anything across.

The order, and each step is there because of something that can go wrong:
  1. split      Python cuts the locked script into the template's 12 blanks, at paragraph breaks.
  2. preflight  free lookups: the template is still the one Jodie approved, this episode is not
                in HeyGen already, there are enough credits.
  3. mark       "sending" goes on this machine and on the board BEFORE anything is sent.
  4. send       one headless session, one tool, behind heygen_guard.py: the call must be the one
                built here, to the character, and it can be made once.
  5. recover    no answer is NEVER a reason to send again. Look it up; if unsure, ask Jodie.
  6. verify     read back what HeyGen was given and compare every word and setting.

Never the paid API: the connector is Jodie's own HeyGen plan. Never EP71 or earlier. Never a
second video for an episode: that needs Jodie's own yes (A35).
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import commission as com          # noqa: E402
import script_review as sr        # noqa: E402

_T = "mcp__claude_ai_Heygen__"
SEND, T_TEMPLATE, T_LOOKUP, T_USER, T_SCENES, T_VIDEO = (
    _T + n for n in ("generate_from_template", "get_template", "lookup_videos",
                     "get_current_user", "get_video_scenes", "get_video"))

# The four ids live beside the brief on the Drive, never here: this repository is public.
SETTINGS = Path(os.environ.get("ENGINE_HEYGEN_SETTINGS") or
                Path(os.environ.get("PP_VIDEOS_DIR", r"G:\My Drive\PP Videos")) /
                "docs/heygen-send-settings.json")
TEMPLATE = LOOK = VOICE = GLOSSARY = ""


def load_ids() -> bool:
    """Read the ids. False, and nothing can be sent or passed, unless all four are there."""
    global TEMPLATE, LOOK, VOICE, GLOSSARY
    try:
        got = json.loads(SETTINGS.read_text(encoding="utf-8"))
        ids = [got[k] for k in ("template", "look", "voice", "glossary")]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    if not all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{32}", x) for x in ids):
        return False
    TEMPLATE, LOOK, VOICE, GLOSSARY = ids
    return True


PARTS = 12
PART_MAX = 10_000
CREDITS_A_MINUTE = 20             # measured 16 to 20
WORDS_A_MINUTE = 140              # slower than Gordon, so the estimate is on the high side
SEND_TIMEOUT_S = 600
LOOK_TRIES, LOOK_GAP_S = 3, 20

JOBS = Path(os.environ.get("ENGINE_HEYGEN_JOBS") or
            Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "pp-heygen-sends")


class CantSend(Exception):
    """The automatic way cannot be used, and nothing was sent. str() is one plain line why."""


class StopAndAsk(Exception):
    """Stop the build. str() is plain English for Jodie."""


class Unreachable(Exception):
    """HeyGen could not be looked up."""


# ── the split ────────────────────────────────────────────────────────────────────────────
def split(script: str, n: int = PARTS) -> list[str]:
    """`n` parts in order, cut only between paragraphs, the longest as short as it can be."""
    ps = sr.paragraphs(script)
    if len(ps) < n:
        raise CantSend(f"the script has {len(ps)} paragraphs and HeyGen's template needs at "
                       f"least {n}")
    size = [len(p) for p in ps]
    upto = [0]
    for s in size:
        upto.append(upto[-1] + s)
    mean, inf = upto[-1] / n, float("inf")
    best = [[inf] * (len(ps) + 1) for _ in range(n + 1)]
    cut = [[0] * (len(ps) + 1) for _ in range(n + 1)]
    best[0][0] = 0
    for k in range(1, n + 1):
        for j in range(k, len(ps) + 1):
            for i in range(k - 1, j):
                c = best[k - 1][i] + (upto[j] - upto[i] - mean) ** 2
                if c < best[k][j]:
                    best[k][j], cut[k][j] = c, i
    out, j = [], len(ps)
    for k in range(n, 0, -1):
        i = cut[k][j]
        out.insert(0, "\n\n".join(ps[i:j]))
        j = i
    if "\n\n".join(out).split() != script.split() or len(out) != n or not all(out):
        raise CantSend("the script could not be cut into parts without changing it")
    if max(map(len, out)) > PART_MAX:
        raise CantSend("one part of the script is longer than HeyGen allows")
    return out


def request(name: str, parts: list[str]) -> dict:
    return {"templateId": TEMPLATE, "title": name,
            "variables": {f"script_{i:02d}": {"type": "text", "content": p}
                          for i, p in enumerate(parts, 1)},
            "caption": False, "brandGlossaryId": GLOSSARY,
            "dimension": {"width": 1920, "height": 1080}}


# ── what HeyGen holds, against what it should ────────────────────────────────────────────
def _setting_faults(scenes: list, texts: list[str]) -> list[str]:
    if not isinstance(scenes, list) or len(scenes) != 1:
        return ["it has more than one scene, or none"]
    s, out = scenes[0], []
    looks = [e for e in s.get("elements") or [] if e.get("type") == "avatar"]
    if len(s.get("elements") or []) != 1 or len(looks) != 1:
        out.append("something other than Gordon is on the screen")
    elif (looks[0].get("avatar_id"), looks[0].get("engine"), looks[0].get("expressiveness")) != (
            LOOK, "avatar_iv", "medium"):
        out.append("Gordon's look or how he is animated is not the approved one")
    said = s.get("script") or []
    for v in said:
        vs = v.get("voice_settings") or {}
        if (v.get("voice_id"), (vs.get("engine_settings") or {}).get("engine_type"),
                vs.get("locale"), vs.get("speed"), vs.get("pitch"), vs.get("volume")) != (
                VOICE, "mockingbird", "en-AU", 1, 0, 1):
            out.append("Gordon's voice settings are not the approved ones")
            break
    if (s.get("background") or {}).get("color", "").upper() != "#FFFFFF":
        out.append("the background is not the approved one")
    # The words, not the line breaks: HeyGen may store a paragraph break its own way.
    got = [str(v.get("text") or "").split() for v in said]
    if got != [t.split() for t in texts]:
        flat, want = [w for g in got for w in g], [w for t in texts for w in t.split()]
        at = next((i for i, (a, b) in enumerate(zip(flat, want)) if a != b),
                  min(len(flat), len(want)))
        out.append(f"the words are not the same, from “{' '.join(want[at:at + 8])}”: HeyGen has "
                   f"“{' '.join(flat[at:at + 8])}”")
    return out


def template_faults(t) -> list[str]:
    if not isinstance(t, dict):
        return ["it could not be read"]
    out = _setting_faults((t.get("composition") or {}).get("scenes"),
                          [f"{{{{script_{i:02d}}}}}" for i in range(1, PARTS + 1)])
    if (t.get("composition") or {}).get("background_audio"):
        out.append("music has been added to it")
    if t.get("aspect_ratio") != "16:9":
        out.append("its shape is not widescreen")
    return out


def video_faults(v, name: str, parts: list[str]) -> list[str]:
    out = _setting_faults(v.get("scenes"), parts)
    about = v.get("video") or {}
    if (about.get("caption") or {}).get("enabled") is not False:
        out.append("captions are switched on")
    if about.get("title") != name:
        out.append(f"its name is “{about.get('title')}”")
    if about.get("aspect_ratio") != "16:9" or about.get("resolution") != "1080p":
        out.append("the picture size is wrong")
    if about.get("brand_glossary_id") != GLOSSARY:
        out.append("the pronunciation list is missing")
    return out


# ── HeyGen itself ────────────────────────────────────────────────────────────────────────
def answer(raw):
    """A connector answer as the object it holds, or None if it is an error or unreadable."""
    if isinstance(raw, dict) and "content" in raw:
        raw = None if raw.get("isError") else raw["content"]
    if isinstance(raw, list):
        # HeyGen may add a line of advice as a block of its own after the answer (get_template
        # does, 28 Dec 2026). The answer is the one block that holds an object.
        got = [a for a in (answer(b.get("text")) for b in raw if isinstance(b, dict)) if a]
        return got[0] if len(got) == 1 else None
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return None
    return raw if isinstance(raw, dict) else None


class RealHeyGen:
    """Every call goes through a headless session that can do nothing the guard does not allow."""

    def ask(self, job: Path, calls: list[tuple[str, dict]], timeout: int = 240) -> list:
        job.mkdir(parents=True, exist_ok=True)
        (job / "calls.json").write_text(json.dumps(
            [{"tool": t, "input": i} for t, i in calls], ensure_ascii=False), encoding="utf-8")
        guard = (f'"{Path(sys.executable).as_posix()}" "{(HERE / "heygen_guard.py").as_posix()}" '
                 f'"{job.as_posix()}"')
        hook = [{"matcher": "mcp__.*", "hooks": [{"type": "command", "command": guard, "timeout": 30}]}]
        (job / "settings.json").write_text(json.dumps(
            {"hooks": {"PreToolUse": hook, "PostToolUse": hook}}), encoding="utf-8")
        cli = com.cli_path()
        if cli is None:
            raise Unreachable("the assistant that talks to HeyGen is not on this machine")
        # The connector must be up before the first turn, or the session starts without it.
        env = {**os.environ, "MCP_CONNECTION_NONBLOCKING": "false"}
        com.assert_subscription_wallet(cli, env, runner=subprocess.run)
        names = sorted({t for t, _ in calls})
        prompt = (f"Load these tools with ToolSearch, in one call: select:{','.join(names)}\n"
                  f"Then make exactly these {len(calls)} tool call(s), each ONCE, in this order, "
                  "with exactly this input: every character, no extra fields. If one is refused as "
                  "not exact, copy it again more carefully. If one was already made, or fails, do "
                  "not repeat it. Then stop and reply only: done\n\n"
                  + "\n\n".join(f"{t}\n{json.dumps(i, ensure_ascii=False)}" for t, i in calls))
        argv = [str(cli), "-p", "--output-format", "json", "--setting-sources", "",
                "--settings", str(job / "settings.json"), "--permission-mode", "dontAsk",
                "--tools", "ToolSearch", "--allowedTools", "ToolSearch", "--max-budget-usd", "5"]
        try:
            r = subprocess.run(argv, input=prompt, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", cwd=str(job), env=env, timeout=timeout)
            (job / "session.json").write_text(r.stdout or r.stderr or "", encoding="utf-8")
        except subprocess.TimeoutExpired:
            pass                                       # whatever was answered is on disk
        return [self.answered(job, i) for i in range(len(calls))]

    @staticmethod
    def answered(job: Path, i: int = 0):
        try:
            return answer(json.loads((job / f"answer-{i}.json").read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return None


# ── the one send ─────────────────────────────────────────────────────────────────────────
class Sender:
    """`board` needs mark(state) -> bool, which writes the state only if this episode has no
    video, and save(fields, state)."""

    def __init__(self, ep, script: str, name: str, state: dict, board, h=None, jobs: Path = None,
                 say=lambda t: None, clock=time.time, sleep=time.sleep):
        self.ep, self.script, self.name, self.st = ep, script, name, state
        self.board, self.h, self.say = board, h or RealHeyGen(), say
        self.nn = int(ep.get("ep_number") or 0)
        self.job = (jobs or JOBS) / f"EP{self.nn}"
        self.marker = self.job / "sent-marker.json"
        self.clock, self.sleep = clock, sleep

    # -- small things
    def _set(self, fields=None, **kw):
        self.st.update(kw)
        self.board.save(fields or {}, self.st)

    def _lookup(self) -> list[dict]:
        """Every video in HeyGen for this episode. Raises if HeyGen cannot say."""
        got = self.h.ask(self.job / f"look-{int(self.clock() * 1000)}",
                         [(T_LOOKUP, {"title": f"PP-EP{self.nn}", "limit": 100})])[0]
        if not got or not isinstance(got.get("items"), list) or got.get("has_more"):
            raise Unreachable("HeyGen's list of videos could not be read")
        return self._mine(got["items"])

    def _mine(self, items):
        return [v for v in items if re.match(rf"PP-EP0*{self.nn}(?!\d)", str(v.get("title") or ""))]

    def _found(self, vid: str) -> str:
        self._set({"heygen_video_id": vid,
                   "render_started_at": dt.datetime.now(dt.timezone.utc).isoformat()},
                  status="sent", video_id=vid)
        return "sent"

    # -- the steps
    def preflight(self) -> list[str]:
        parts = split(self.script)
        if not load_ids():
            raise CantSend("the file that says which HeyGen template to use can't be read")
        need = math.ceil(len(self.script.split()) / WORDS_A_MINUTE * CREDITS_A_MINUTE)
        try:
            t, look, user = self.h.ask(
                self.job / f"look-{int(self.clock() * 1000)}",
                [(T_TEMPLATE, {"templateId": TEMPLATE}),
                 (T_LOOKUP, {"title": f"PP-EP{self.nn}", "limit": 100}), (T_USER, {})])
        except (Unreachable, com.CommissionHalt, OSError):
            raise CantSend("HeyGen could not be reached from here") from None
        if not (t and look and user) or not isinstance(look.get("items"), list) or look.get("has_more"):
            raise CantSend("HeyGen could not be reached from here")
        there = self._mine(look["items"])
        if there:
            raise StopAndAsk(
                f"There is already a video in HeyGen called “{there[0].get('title')}”, so I have "
                "not asked for another one.\n"
                "The one thing to do: tell Claude Code whether that is the one to use.")
        bad = template_faults(t)
        if bad:
            raise CantSend("the HeyGen template has changed since you approved it: " + "; ".join(bad))
        try:
            left = float(user["subscription"]["credits"]["premium_credits"]["remaining"])
        except (KeyError, TypeError, ValueError):
            raise CantSend("HeyGen did not say how many credits are left") from None
        if left < need:
            raise CantSend(f"this video needs about {need} HeyGen credits and there are {left:g}")
        return parts

    def run(self) -> str:
        """"sent" or "manual". Safe to call again at any moment, after any crash."""
        if not sr.applies(self.ep):
            raise RuntimeError(f"EP{self.nn} is never sent automatically")
        if self.ep.get("heygen_video_id"):
            return "sent"
        if self.marker.exists() or self.st.get("status") in ("sending", "lost"):
            return self.recover()
        if self.st.get("status") == "manual" or self.ep.get("render_started_at"):
            return "manual"
        rec = self.st_of_script()
        if not rec or rec.get("script_sha256") != sr.sha(self.script):
            raise RuntimeError("this script has not passed its check, so it is not sent")
        self.say("Sending to HeyGen, nothing for you to do")
        try:
            parts = self.preflight()
        except CantSend as e:
            self._set(status="manual", why=str(e))
            return "manual"
        # MARKED BEFORE IT IS SENT, twice: on this machine, where only one can ever make the
        # file, and on the board, where the write only lands if there is no video yet.
        self.job.mkdir(parents=True, exist_ok=True)
        args = request(self.name, parts)
        try:
            with open(self.marker, "x", encoding="utf-8") as f:
                json.dump({"at": self.clock(), "request": args}, f, ensure_ascii=False)
        except FileExistsError:
            return self.recover()
        new = {**self.st, "status": "sending", "title": self.name, "at": self.clock(),
               "script_sha256": sr.sha(self.script)}
        if not self.board.mark(new):
            raise StopAndAsk(
                "The board already shows a HeyGen video for this episode, so I have not asked for "
                "one.\nThe one thing to do: tell Claude Code, and it will find out which is right.")
        self.st.update(new)
        try:
            got = self.h.ask(self.job / "send", [(SEND, args)], timeout=SEND_TIMEOUT_S)[0]
        except (com.CommissionHalt, Unreachable, OSError):
            got = None
        vid = self._id_in(got)
        return self._found(vid) if vid else self.recover()

    def st_of_script(self):
        return ((self.ep.get("build_state") or {}).get("auto_script")) or None

    @staticmethod
    def _id_in(got):
        if not isinstance(got, dict):
            return None
        for d in (got, got.get("data") if isinstance(got.get("data"), dict) else {}):
            for k in ("video_id", "id", "videoId"):
                if isinstance(d.get(k), str) and d[k]:
                    return d[k]
        return None

    def recover(self) -> str:
        """A send was begun and its answer is not on the board. NEVER send again from here."""
        send = self.job / "send"
        try:
            began = float(json.loads(self.marker.read_text(encoding="utf-8"))["at"])
        except (OSError, ValueError, KeyError):
            began = float(self.st.get("at") or 0)
        # Another engine, or a session that outlived a restart, may still be sending.
        while not (vid := self._id_in(self.h.answered(send))) and self.clock() < began + SEND_TIMEOUT_S \
                and not (send / "session.json").exists():
            self.sleep(5)
        if vid:
            return self._found(vid)
        asked_before = self.st.get("status") == "lost"
        there, looked = [], False
        for i in range(LOOK_TRIES):
            try:
                there, looked = self._lookup(), True
            except (Unreachable, com.CommissionHalt, OSError):
                pass
            if there:
                break
            if i + 1 < LOOK_TRIES:
                self.sleep(LOOK_GAP_S)
        exact = [v for v in there if v.get("title") == self.name]
        if len(there) == 1 and exact and exact[0].get("id"):
            return self._found(exact[0]["id"])
        if asked_before and looked and not there:
            self._set(status="manual", why="HeyGen never confirmed it got the script, and there "
                                           "is no video there with this name")
            return "manual"
        self._set(status="lost")
        what = (f"HeyGen has {len(there)} videos for this episode and I cannot tell which is right"
                if there else "I looked in HeyGen and there is no video with this name yet"
                if looked else "I could not look in HeyGen to find out")
        raise StopAndAsk(
            "I sent the script to HeyGen and no answer came back, so I don't know if Gordon's "
            f"video is being made. {what}. I have not sent it again, and I won't.\n"
            f"The one thing to do: look in HeyGen for “{self.name}”, then clear this flag. If it "
            "is there I will pick it up. If it isn't, the copy and paste steps will appear here.")

    def about(self) -> dict | None:
        """How the video is getting on, from the connector."""
        try:
            return self.h.ask(self.job / f"how-{int(self.clock() * 1000)}",
                              [(T_VIDEO, {"videoId": self.ep.get("heygen_video_id")})])[0]
        except (Unreachable, com.CommissionHalt, OSError):
            return None

    def verify(self, tries: int = LOOK_TRIES) -> bool:
        """Read back what HeyGen was given. True once it is proved right; False if it cannot say
        yet; StopAndAsk if it is wrong."""
        if self.st.get("verified"):
            return True
        if not load_ids():
            return False
        parts, vid = split(self.script), self.ep.get("heygen_video_id") or self.st.get("video_id")
        for i in range(tries):
            try:
                got = self.h.ask(self.job / f"read-{int(self.clock() * 1000)}",
                                 [(T_SCENES, {"videoId": vid})])[0]
            except (Unreachable, com.CommissionHalt, OSError):
                got = None
            if got and got.get("scenes") is not None:
                bad = video_faults(got, self.name, parts)
                if bad:
                    self._set(status="wrong", why="; ".join(bad))
                    raise StopAndAsk(
                        "What HeyGen was given is not what I sent, so I have stopped before "
                        "anything is made with it:\n" + "\n".join(f"• {b}" for b in bad)
                        + "\nThe one thing to do: tell Claude Code. Another video needs your yes "
                          "first.")
                self._set(status="sent", verified=dt.datetime.now(dt.timezone.utc).isoformat())
                return True
            if i + 1 < tries:
                self.sleep(LOOK_GAP_S)
        return False
