#!/usr/bin/env python3
"""heygen_send.py against a PRETEND HeyGen. No real session, no real video, no credits.

    python -X utf8 engine/test_heygen_send.py
"""
import copy
import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import heygen_guard as G          # noqa: E402
import heygen_send as H           # noqa: E402
import script_review as R         # noqa: E402

# Made-up ids. The real ones are on the Drive and are never needed to test this.
H.SETTINGS = Path(tempfile.mkdtemp(prefix="t-ids-")) / "ids.json"
H.SETTINGS.write_text(json.dumps({k: c * 32 for k, c in
                      zip(("template", "look", "voice", "glossary"), "abcd")}), "utf-8")
assert H.load_ids()

for s in (sys.stdout, sys.stderr):
    s.reconfigure(encoding="utf-8", errors="replace")
bad = []


def ok(what, cond, got=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {what}" + ("" if cond else f"\n       got: {str(got)[:500]}"))
    if not cond:
        bad.append(what)


SCRIPT = "\n\n".join(f"Paragraph {w} says “something” about horse {w} — and it’s its own point."
                     for w in "one two three four five six seven eight nine ten eleven twelve "
                              "thirteen fourteen fifteen".split())
NAME = "PP-EP72 — A Test"
VS = {"engine_settings": {"engine_type": "mockingbird"}, "locale": "en-AU", "pitch": 0.0,
      "speed": 1.0, "volume": 1.0}


def scene(texts):
    return [{"background": {"color": "#FFFFFF", "type": "color"},
             "elements": [{"avatar_id": H.LOOK, "engine": "avatar_iv", "expressiveness": "medium",
                           "type": "avatar"}],
             "script": [{"text": t, "type": "text", "voice_id": H.VOICE,
                         "voice_settings": copy.deepcopy(VS)} for t in texts]}]


class Pretend:
    """HeyGen, the headless session and the real guard, without any of them being real."""

    def __init__(self, credits=1944, lose=False, makes=True, change=None, before_send=None):
        self.credits, self.lose, self.makes, self.change = credits, lose, makes, change
        self.before_send = before_send
        self.template = {"aspect_ratio": "16:9", "composition": {"background_audio": [],
                         "scenes": scene([f"{{{{script_{i:02d}}}}}" for i in range(1, 13)])}}
        self.videos, self.sends, self.down = [], 0, False
        self.spoil = lambda v: None

    def ask(self, job, calls, timeout=0):
        job.mkdir(parents=True, exist_ok=True)
        (job / "calls.json").write_text(json.dumps(
            [{"tool": t, "input": i} for t, i in calls], ensure_ascii=False), "utf-8")
        if self.down:
            raise H.Unreachable("no line")
        for t, i in calls:
            i = self.change(copy.deepcopy(i)) if self.change and t == H.SEND else i
            ev = {"tool_name": t, "tool_input": i}
            if G.before(job, ev)["hookSpecificOutput"]["permissionDecision"] != "allow":
                continue
            ans = self.do(t, i)
            if t == H.SEND and self.lose:
                continue
            G.after(job, {**ev, "tool_response": [{"type": "text", "text": json.dumps(ans)}]})
        (job / "session.json").write_text("{}", "utf-8")
        return [self.answered(job, n) for n in range(len(calls))]

    answered = staticmethod(H.RealHeyGen.answered)

    def do(self, t, i):
        if t == H.T_TEMPLATE:
            return self.template
        if t == H.T_LOOKUP:
            return {"items": [{"id": v["id"], "title": v["title"], "status": "completed"}
                              for v in self.videos if i["title"] in v["title"]], "has_more": False}
        if t == H.T_USER:
            return {"subscription": {"credits": {"premium_credits": {"remaining": self.credits}}}}
        if t == H.T_SCENES:
            v = next(v for v in self.videos if v["id"] == i["videoId"])
            out = {"scenes": scene([x["content"] for _, x in sorted(v["variables"].items())]),
                   "video": {"title": v["title"], "aspect_ratio": "16:9", "resolution": "1080p",
                             "caption": {"enabled": v["caption"]},
                             "brand_glossary_id": v["brandGlossaryId"]}}
            self.spoil(out)
            return out
        if t == H.SEND:
            self.sends += 1
            if self.before_send:
                self.before_send()
            if self.makes:
                self.videos.append({"id": f"vid{self.sends}", **i})
            return {"video_id": f"vid{self.sends}"}
        raise AssertionError(t)


class Board:
    def __init__(self, ep):
        self.ep, self.log, self.refuse = ep, [], False

    def mark(self, st):
        if self.refuse or self.ep.get("heygen_video_id") or self.ep.get("render_started_at"):
            return False
        self.log.append(st["status"])
        self.ep["build_state"]["heygen"] = copy.deepcopy(st)
        return True

    def save(self, fields, st):
        self.log.append(st.get("status"))
        self.ep.update(fields)
        self.ep["build_state"]["heygen"] = copy.deepcopy(st)


def episode(n=72, script=SCRIPT, fmt="single"):
    return {"ep_number": n, "format": fmt, "title": "A Test",
            "build_state": {"auto_script": {"script_sha256": R.sha(script)}}}


def sender(h, ep=None, script=SCRIPT, jobs=None, board=None):
    ep = ep or episode()
    now = [1000.0]
    s = H.Sender(ep, script, NAME, copy.deepcopy(ep["build_state"].get("heygen") or {}),
                 board or Board(ep), h, jobs or Path(tempfile.mkdtemp(prefix="t-send-")),
                 clock=lambda: now[0], sleep=lambda n: now.__setitem__(0, now[0] + n))
    return s


def go(s, f="run"):
    try:
        return getattr(s, f)()
    except Exception as e:                                             # noqa: BLE001
        return e


def plain(t):
    import re
    return not re.search(r"\.json|\.py\b|\\|_[a-z]|None|Error", str(t)) and \
        str(t).count("The one thing to do") == 1


def main():
    print("an ordinary send")
    h = Pretend()
    s = sender(h)
    ok("it is sent once and the id is saved", go(s) == "sent" and h.sends == 1
       and s.ep["heygen_video_id"] == "vid1" and s.ep["render_started_at"], s.ep)
    ok("the board said “sending” before it was sent", s.board.log == ["sending", "sent"], s.board.log)
    v = h.videos[0]
    ok("the title, captions, words list and size are right",
       (v["title"], v["caption"], v["brandGlossaryId"], v["dimension"]) ==
       (NAME, False, H.GLOSSARY, {"width": 1920, "height": 1080}), v)
    ok("all 12 blanks are filled, and together they are the script, word for word",
       sorted(v["variables"]) == [f"script_{i:02d}" for i in range(1, 13)] and
       "\n\n".join(x["content"] for _, x in sorted(v["variables"].items())) == SCRIPT)
    ok("what HeyGen got is read back and matches", go(s, "verify") is True and s.st["verified"], s.st)
    ok("asked again, it does nothing", go(s) == "sent" and h.sends == 1)

    print("a double click")
    h = Pretend()
    jobs, ep = Path(tempfile.mkdtemp()), episode()
    other = []
    h.before_send = lambda: other or other.append(go(sender(h, episode(), jobs=jobs, board=Board(ep))))
    s = sender(h, ep, jobs=jobs)
    r = go(s)
    ok("the second one does not send", r == "sent" and h.sends == 1, (r, h.sends, other))
    h = Pretend()
    jobs, ep, rs = Path(tempfile.mkdtemp()), episode(), []
    b = Board(ep)
    ts = [threading.Thread(target=lambda: rs.append(go(sender(h, episode(), jobs=jobs, board=b))))
          for _ in range(6)]
    [t.start() for t in ts], [t.join() for t in ts]
    ok("six at the same moment make one video", h.sends == 1, (h.sends, rs))

    print("the engine restarts in the middle of a send")


    class Died(BaseException):
        pass


    def boom():
        raise Died


    for makes, what in ((True, "HeyGen had it"), (False, "HeyGen never got it")):
        h = Pretend(makes=makes)
        h.before_send = None
        jobs, ep = Path(tempfile.mkdtemp()), episode()
        s = sender(h, ep, jobs=jobs)
        real = h.do

        def dying(t, i, real=real, h=h):
            out = real(t, i)
            if t == H.SEND:
                raise Died
            return out
        h.do = dying
        try:
            s.run()
        except Died:
            pass
        h.do = real
        s2 = sender(h, ep, jobs=jobs)
        r = go(s2)
        if makes:
            ok(f"{what}: it is found by name and saved, not sent again",
               r == "sent" and h.sends == 1 and ep["heygen_video_id"] == "vid1", (r, h.sends))
        else:
            ok(f"{what}: it stops and asks, and does not send again",
               isinstance(r, H.StopAndAsk) and h.sends == 1 and plain(r), r)

    print("the answer is lost")
    h = Pretend(lose=True)
    s = sender(h)
    ok("the video is there: its id is saved", go(s) == "sent" and h.sends == 1
       and s.ep["heygen_video_id"] == "vid1", s.ep)
    h = Pretend(lose=True, makes=False)
    s = sender(h)
    r = go(s)
    ok("the video is not there: it stops and asks Jodie", isinstance(r, H.StopAndAsk) and plain(r), r)
    ok("she clears the flag: still never sent again, and the copy and paste steps come up",
       go(s) == "manual" and h.sends == 1 and s.st["why"], (s.st, h.sends))
    h = Pretend(lose=True, makes=False)
    s = sender(h)
    go(s)
    h.videos.append({"id": "late", "title": NAME})
    ok("or it had turned up late: it is picked up", go(s) == "sent" and s.ep["heygen_video_id"] == "late")
    h = Pretend(lose=True)
    h.before_send = lambda: h.videos.append({"id": "x", "title": NAME})
    r = go(sender(h))
    ok("two with the same name: it asks, it does not guess", isinstance(r, H.StopAndAsk) and h.sends == 1, r)
    h = Pretend(lose=True)
    s = sender(h)
    h.before_send = lambda: setattr(h, "down", True)
    r = go(s)
    ok("HeyGen cannot be looked up: it asks", isinstance(r, H.StopAndAsk) and h.sends == 1 and plain(r), r)
    ok("and still does not send while it cannot look", isinstance(go(s), H.StopAndAsk) and h.sends == 1)

    print("the guard")


    def one_word(i):
        i["variables"]["script_07"]["content"] = i["variables"]["script_07"]["content"].replace("own", "one")
        return i


    for what, ch in (("one changed word", one_word),
                     ("a straight apostrophe for a curly one", lambda i: json.loads(
                         json.dumps(i, ensure_ascii=False).replace("’", "'"))),
                     ("one field more", lambda i: {**i, "fps": 30}),
                     ("another title", lambda i: {**i, "title": NAME + " "})):
        h = Pretend(change=ch)
        r = go(sender(h))
        ok(f"{what} is blocked", h.sends == 0 and isinstance(r, H.StopAndAsk), (h.sends, r))


    def guard(job, event, script="heygen_guard.py"):
        r = subprocess.run([sys.executable, str(HERE / script), str(job)], input=json.dumps(event).encode(),
                           capture_output=True, timeout=60)
        return r.returncode, b'"allow"' in r.stdout


    job = Path(tempfile.mkdtemp())
    call = {"tool": H.SEND, "input": {"title": "x’ —"}}
    (job / "calls.json").write_text(json.dumps([call], ensure_ascii=False), "utf-8")
    ev = {"hook_event_name": "PreToolUse", "tool_name": H.SEND, "tool_input": {"title": "x’ —"}}
    ok("as Claude Code runs it: the exact call is allowed once", guard(job, ev) == (0, True))
    ok("and never twice", guard(job, ev) == (0, False))
    ok("another tool is refused", guard(job, {**ev, "tool_name": H._T + "create_video_agent"}) == (0, False))
    (job / "calls.json").write_text("{broken", "utf-8")
    ok("a guard that cannot read its own list refuses", guard(job, ev) == (2, False))
    (job / "calls.json").unlink()
    ok("a guard with no list refuses", guard(job, ev) == (2, False))

    print("before it is sent")
    h = Pretend()
    h.template["composition"]["scenes"][0]["script"][3]["voice_id"] = "someone-else"
    s = sender(h)
    ok("a changed voice in the template: not sent, and one line says why",
       go(s) == "manual" and h.sends == 0 and "voice" in s.st["why"], s.st)
    h = Pretend()
    h.template["composition"]["scenes"][0]["elements"].append({"type": "text"})
    s = sender(h)
    ok("something added to the template: not sent", go(s) == "manual" and h.sends == 0, s.st)
    h = Pretend()
    h.template["composition"]["scenes"][0]["script"].pop()
    ok("a blank gone from the template: not sent", go(sender(h)) == "manual" and h.sends == 0)
    h = Pretend(credits=10)
    s = sender(h)
    ok("too few credits: not sent, and it says so",
       go(s) == "manual" and h.sends == 0 and "credits" in s.st["why"], s.st)
    short = "\n\n".join(SCRIPT.split("\n\n")[:8])
    s = sender(h := Pretend(), episode(script=short), short)
    ok("too short to split: not sent, and it says so",
       go(s) == "manual" and h.sends == 0 and "paragraphs" in s.st["why"], s.st)
    h = Pretend()
    h.videos.append({"id": "old", "title": "PP-EP72 — Another Name"})
    r = go(sender(h))
    ok("already in HeyGen: it stops and asks", isinstance(r, H.StopAndAsk) and h.sends == 0 and plain(r), r)
    h = Pretend()
    h.videos.append({"id": "old", "title": "PP-EP720 — Far Away"})
    ok("another episode's video is not mistaken for it", go(sender(h)) == "sent")
    h = Pretend()
    h.down = True
    s = sender(h)
    ok("HeyGen cannot be reached: nothing sent, manual steps", go(s) == "manual" and h.sends == 0, s.st)

    print("never sent")
    for n in (70, 71):
        ok(f"EP{n}", isinstance(go(sender(h := Pretend(), episode(n))), RuntimeError) and h.sends == 0)
    ok("a two-person episode",
       isinstance(go(sender(h := Pretend(), episode(72, fmt="two-way"))), RuntimeError) and h.sends == 0)
    ep = episode()
    ep["build_state"] = {}
    ok("a script that was never checked",
       isinstance(go(sender(h := Pretend(), ep)), RuntimeError) and h.sends == 0)
    ok("a script changed after it passed",
       isinstance(go(sender(h := Pretend(), episode(), SCRIPT + " Extra.")), RuntimeError) and h.sends == 0)
    ep = {**episode(), "render_started_at": "2026-12-28"}
    ok("one she started by hand", go(sender(h := Pretend(), ep)) == "manual" and h.sends == 0)
    ep = {**episode(), "heygen_video_id": "abc"}
    ok("one that has a video", go(sender(h := Pretend(), ep)) == "sent" and h.sends == 0)
    b = Board(episode())
    b.refuse = True
    r = go(sender(h := Pretend(), board=b))
    ok("one the board says is already made", isinstance(r, H.StopAndAsk) and h.sends == 0, r)

    print("what HeyGen was given is read back")
    for what, spoil, word in (
            ("a changed word", lambda v: v["scenes"][0]["script"][5].update(text="Something else."), "words"),
            ("a blank left in", lambda v: v["scenes"][0]["script"][11].update(text="{{script_12}}"), "words"),
            ("another look", lambda v: v["scenes"][0]["elements"][0].update(avatar_id="x"), "look"),
            ("another engine", lambda v: v["scenes"][0]["elements"][0].update(engine="avatar_v"), "look"),
            ("another voice", lambda v: v["scenes"][0]["script"][0].update(voice_id="x"), "voice"),
            ("captions on", lambda v: v["video"]["caption"].update(enabled=True), "captions")):
        h = Pretend()
        s = sender(h)
        go(s)
        h.spoil = spoil
        r = go(s, "verify")
        ok(f"{what} stops the build", isinstance(r, H.StopAndAsk) and word in str(r) and plain(r)
           and not s.st.get("verified"), r)
    h.down = True
    s.st.pop("verified", None)
    ok("not readable yet is not a pass", go(s, "verify") is False and not s.st.get("verified"))

    print("the splitter")
    for n in (12, 13, 30, 60):
        t = "\n\n".join("word " * (3 + i * 7 % 40) + "end." for i in range(n))
        p = H.split(t)
        ok(f"{n} paragraphs give 12 parts and the same words", len(p) == 12 and "\n\n".join(p) == t)
    r = go(type("T", (), {"run": lambda self: H.split("\n\n".join(["x " * 6000] + ["y"] * 11))})())
    ok("a part over HeyGen's limit is not sent", isinstance(r, H.CantSend), r)

    print("reading an answer")
    one, tip = {"type": "text", "text": '{"id": "v1"}'}, {"type": "text", "text": "When the user wants…"}
    for what, raw, want in (("on its own", [one], {"id": "v1"}), ("with a line of advice after it", [one, tip], {"id": "v1"}),
                            ("inside a result", {"content": [one, tip]}, {"id": "v1"}),
                            ("an error", {"isError": True, "content": [one]}, None),
                            ("only words", [tip], None), ("two answers", [one, one], None), ("nothing", [], None)):
        ok(what, H.answer(raw) == want, H.answer(raw))
    print("the settings file")
    good, was = H.SETTINGS.read_text("utf-8"), H.SETTINGS
    for what, text in (("missing", None), ("not readable", "{"), ("with an id missing", '{"template": "a"}'),
                       ("with an id that isn't one", good.replace("b" * 32, "bb"))):
        H.SETTINGS = Path(tempfile.mkdtemp(prefix="t-ids-")) / "ids.json"
        if text is not None:
            H.SETTINGS.write_text(text, "utf-8")
        h = Pretend()
        ok(f"{what}: nothing is sent, and it says why", go(sender(h)) == "manual" and h.sends == 0)
    H.SETTINGS = was
    print(f"\n{'ALL PASS' if not bad else str(len(bad)) + ' FAILED: ' + '; '.join(bad)}")
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
