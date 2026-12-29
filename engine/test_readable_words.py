#!/usr/bin/env python3
"""A43, A45: readable words and saddlecloth numbers are caught, then painted out free, or a spare, or ONE remake.

Nothing here can spend: Higgsfield and the reader are both stand-ins. The proof on real pictures is
`words_check.py` run on EP72's originals (docs/PP-RULINGS.md A43 has what it found)."""
import json
import pathlib
import sys
import tempfile
from types import SimpleNamespace

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8")
import card_review                                                       # noqa: E402
import clip_library as L                                                 # noqa: E402
import engine as E                                                       # noqa: E402
import providers as P                                                    # noqa: E402
import sky_check                                                         # noqa: E402
import words_check as W                                                  # noqa: E402

bad = []


def ok(what, good, got=""):
    print(("  ok   " if good else "  FAIL ") + what + ("" if good else f"   [{got}]"))
    if not good:
        bad.append(what)


def flagged(fn):
    try:
        fn()
    except E.EngineFlag as e:
        return str(e)
    return None


TMP = pathlib.Path(tempfile.mkdtemp())

# ── the look itself ───────────────────────────────────────────────────────────
pics = {}
for n in ("one", "two", "three"):
    pics[n] = TMP / f"{n}.png"
    pics[n].write_bytes(n.encode())
looks = []


def reader(answer):
    def run(place, prompt, out, what, timeout):
        names = sorted(p.name for p in place.glob("*.png"))
        looks.append(names)
        return answer(names, place)
    return run


def says(names, place, found=()):
    return [{"picture": n, "shows": "a picture of something", "readable":
             [{"text": "FORMGUIDE", "where": "on the page"}] if (place / n).read_bytes() in found else []} for n in names]


got = W.look(pics, reader(lambda n, p: says(n, p, {b"two"})))
ok("every picture gets its own answer", got == {"one": [], "two": ["“FORMGUIDE” on the page"], "three": []}, got)
for why, answer in (("an answer missing for one picture", lambda n, p: says(n, p)[:-1]),
                    ("no answer at all", lambda n, p: []),
                    ("a finding with no words", lambda n, p: [{**x, "readable": [{}]} for x in says(n, p)]),
                    ("an answer that never says what it saw", lambda n, p: [{"picture": x, "readable": []} for x in n])):
    try:
        W.look(pics, reader(answer))
        ok(f"CONTROL: {why} is not a pass", False)
    except card_review.ReviewStopped:
        ok(f"CONTROL: {why} is not a pass", True)
rec = W.Record(TMP)
rec.check(pics, reader(lambda n, p: says(n, p, {b"two"})))
count = len(looks)
ok("what was found is remembered, not looked for twice",
   list(W.Record(TMP).check(pics, reader(says))) == ["two"] and len(looks) == count)
pics["two"].write_bytes(b"two again")
ok("a changed file is looked at again", W.Record(TMP).check(pics, reader(says)) == {} and len(looks) == count + 1)

rec = W.Record(TMP)
pics["two"].write_bytes(b"two, words left on")
rec.check(pics, reader(lambda n, p: says(n, p, {b"two, words left on"})))
count = len(looks)
rec.accept(pics["two"], "Jodie, 29 Dec 2026")
pics["three"].write_bytes(b"three, cleaned by hand")
rec.accept(pics["three"], "Jodie, 29 Dec 2026")
ok("a file she has accepted is not stopped on or looked at again", W.Record(TMP).check(pics, reader(says)) == {} and len(looks) == count)
ok("  what was found on it stays written down", W.Record(TMP).book[W.Record._key(pics["two"])]["readable"] == ["“FORMGUIDE” on the page"])
pics["two"].write_bytes(b"two, a new file")
ok("  CONTROL: a different file in its place is looked at", list(W.Record(TMP).check(pics, reader(lambda n, p: says(n, p, {b"two, a new file"})))) == ["two"])

# ── what a viewer would notice at normal speed, and things that appear from nowhere (A45) ─────────────
BOX = [.3, .4, .4, .5]


def one(r):
    return W.look({"one": pics["one"]}, reader(lambda n, p: [{"picture": x, "shows": "horses in a race", "readable": [r]} for x in n]))["one"]


mark = {"text": "8", "where": "on the yellow saddlecloth", "on_a_saddlecloth": True, "notice": True, "box": BOX}
g = one(mark)
ok("a big number on a saddlecloth stops, and says where the cloth is", list(g) and g.seeds == [[.1, BOX]] and g.cloth_only, vars(g))
g = one({"text": "made-up lettering", "where": "down the white breeches", "on_a_saddlecloth": False, "notice": False})
ok("a tiny mark on breeches does not stop anything, and is written down", not g and len(g.small) == 1, (g, g.small))
for where, stops in (("on the girth", False), ("on the front of the helmet", False), ("on the collar", False), ("on a sign by the rail", True), ("on the saddlecloth", True)):
    r = {"text": "AB", "where": where, "on_a_saddlecloth": "saddlecloth" in where}
    ok(f"  an answer that leaves out whether it is noticeable: {where} {'stops' if stops else 'does not'}", bool(one(r)) is stops)
ok("CONTROL: large print on a shirt still stops, and is never painted", list(g := one({"text": "ABC", "where": "across his shirt", "on_a_saddlecloth": False, "notice": True}))
   and not g.cloth_only and not g.seeds)

clip = TMP / "clip.mp4"
import subprocess                                                        # noqa: E402
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=green:s=320x180:d=3:r=24", str(clip)], check=True)


def both(odd, things=None):
    def run(place, prompt, out, what, timeout):
        names = sorted(p.name for p in place.glob("*.png"))
        if out == "words.json":
            return [{"picture": n, "shows": "a farrier at work", "readable": []} for n in names]
        return [{"clip": "a", "things": things if things is not None else ["one file"] * len(names), "odd": odd}]
    return run


g = W.look({"c": clip}, both([{"what": "a second file appears", "picture": "a-07.png"}]))["c"]
spot = lambda says: lambda *a: (lambda r: [{**x, "running": says} for x in r] if r and "clip" in r[0] else r)(both([])(*a))
ok("horses that gallop on the spot stop (A50, EP75's barrier clip)", list(W.look({"x": clip}, spot("on the spot"))["x"]) == ["the horses run on the spot and don't move forward"])
ok("CONTROL: horses that move forward pass, and so does a clip with none", not W.look({"x": clip}, spot("moving"))["x"] and not W.look({"x": clip}, spot("none"))["x"])
ok("a second file that appears from nowhere stops, and says when", list(g) == ["a second file appears, about 2.4 seconds in"], list(g))
ok("  and is never painted: it is not on a saddlecloth", not g.cloth_only)
ok("a clip where nothing appears goes through", not W.look({"c": clip}, both([]))["c"])
for why, run in (("a look that skipped some of the pictures", both([], ["one file"])), ("a finding with no words", both([{}]))):
    try:
        W.look({"c": clip}, run)
        ok(f"CONTROL: {why} is not a pass", False)
    except card_review.ReviewStopped:
        ok(f"CONTROL: {why} is not a pass", True)

# ── an episode, with stand-ins for Higgsfield and the reader ──────────────────
READS = {}                                    # file bytes -> what a reader makes out
W.look = lambda items, run=None, painted=False: {n: READS.get(pathlib.Path(p).read_bytes(), []) for n, p in items.items()}
sky_check.picture = lambda p: "grey" if b"grey" in pathlib.Path(p).read_bytes() else None
sky_check.clip = lambda p, **k: sky_check.picture(p)
HORSES = "Two racehorses gallop on green turf under a clear blue sky."
PAGE = "A woman reads a newspaper in a sunny kitchen."


def episode(n=73, covers=(b"clean A", b"clean B"), clips=()):
    pp = pathlib.Path(tempfile.mkdtemp())
    d = pp / f"PP-EP{n}"
    for sub in ("docs", "broll", "ebook/cover-src"):
        (d / sub).mkdir(parents=True)
    for s, c in zip("ab", covers):
        (d / f"ebook/cover-src/hero-{s}.png").write_bytes(c)
    for t, _k, _p, c in clips:
        (d / f"broll/{t}.mp4").write_bytes(c)
    (d / "docs/episode.json").write_text(json.dumps({
        "cover": {"hero_a_prompt": PAGE, "hero_b_prompt": HORSES},
        "broll": [{"target": t, "kind": k, "prompt": p} for t, k, p, _c in clips]}), encoding="utf-8")
    p = P.RealProvider.__new__(P.RealProvider)
    p.pp, p.dir, p.made, p.next, p.refuse, p.fail = pp, (lambda ep: d), [], [], False, False

    def epj():
        return json.loads((d / "docs/episode.json").read_text(encoding="utf-8"))
    p._cover_prompts = lambda ep: (epj()["cover"]["hero_a_prompt"], epj()["cover"]["hero_b_prompt"])

    def save(ep, a, b):
        e = epj()
        e["cover"].update(hero_a_prompt=a, hero_b_prompt=b)
        (d / "docs/episode.json").write_text(json.dumps(e), encoding="utf-8")
    p._save_cover_prompts = save

    def create(label):
        if p.refuse:
            raise E.EngineFlag("over 110 credits")
        p.made.append(label)
        return p.next.pop(0)

    def heroes(ep, want):
        for k, path in want:
            if p.fail:
                p.made.append(k)
                raise P.JobFailed("came back failed")
            path.write_bytes(create(k))
    p._generate_heroes = heroes

    def submit(ep, clip):
        p.landing = (clip, None if p.fail else create(clip))
        if p.fail:
            p.made.append(clip)
        return f"job-{clip}"
    p.submit_broll = submit

    def poll(ep, clip, job, n):
        f = d / f"broll/{clip}.mp4"
        if not f.is_file():
            if p.fail:
                raise P.JobFailed("came back failed")
            f.write_bytes(p.landing[1])
        return str(f)
    p.poll_broll = poll
    return p, {"ep_number": n}, d


READS.update({b"formguide": ["“FORMGUIDE” on the page"], b"zero": ["“0” on the blue saddlecloth"]})

p, ep, d = episode()
p._reject_readable_covers(ep)
ok("clean covers go straight through, nothing made", p.made == [])
p, ep, d = episode(covers=(b"formguide", b"clean B"))
p.next = [b"clean new A"]
p._reject_readable_covers(ep)
a_prompt = p._cover_prompts(ep)[0]
ok("CONTROL: a cover with FORMGUIDE on it is made again, only that one", p.made == ["hero_A"]
   and (d / "ebook/cover-src/hero-a.png").read_bytes() == b"clean new A", p.made)
ok("the old one is kept beside it", (d / "ebook/cover-src/hero-a-readable.png").read_bytes() == b"formguide")
ok("the new prompt turns the page away and does not bring in a horse", "turned right away" in a_prompt and "addlecloth" not in a_prompt, a_prompt)
p, ep, d = episode(covers=(b"formguide", b"clean B"))
p.next = [b"formguide"]
f = flagged(lambda: p._reject_readable_covers(ep))
ok("readable twice: Jodie is told what and where", f and "FORMGUIDE" in f and "The one thing to do" in f, f)
ok("clearing the flag keeps it, and nothing more is made", flagged(lambda: p._reject_readable_covers(ep)) is None and p.made == ["hero_A"])
p, ep, d = episode(covers=(b"formguide", b"clean B"))
p.refuse = True
f = flagged(lambda: p._reject_readable_covers(ep))
ok("over the credit limit: the cover is still there, and she is told", f and (d / "ebook/cover-src/hero-a.png").read_bytes() == b"formguide", f)
p, ep, d = episode(covers=(b"formguide", b"zero"))
p.fail = True
f = flagged(lambda: p._reject_readable_covers(ep))
ok("Higgsfield fails both remakes: both covers are still there, and she is told about both",
   f and "Cover A" in f and "Cover B" in f and (d / "ebook/cover-src/hero-a.png").read_bytes() == b"formguide", f)
ok("and it never orders them again", flagged(lambda: p._reject_readable_covers(ep)) is None and p.made == ["hero_A", "hero_B"], p.made)
p, ep, d = episode(covers=(b"clean A", b"zero"))
p.next = [b"grey new B"]
f = flagged(lambda: p._reject_readable_covers(ep))
ok("the new one is held to the sky rule as well", f and "sky" in f, f)
p, ep, d = episode(72, covers=(b"formguide", b"zero"))
p._reject_readable_covers(ep)
ok("EP72 and earlier are never touched", p.made == [] and p.readable_clips(ep) == {})
p, ep, d = episode()
keep, W.look = W.look, lambda items, run=None, painted=False: (_ for _ in ()).throw(card_review.ReviewStopped("no answer"))
f = flagged(lambda: p._reject_readable_covers(ep))
W.look = keep
ok("CONTROL: a look that could not run stops the build, and says a retry helps", f and "look again" in f, f)

CLIPS = [("broll-race", "tight-finish", HORSES, b"zero"), ("broll-page", "cooking-or-coffee", PAGE, b"clean")]


def ctx(p, ep, clips=CLIPS):
    jobs = {t: {"job_id": f"job-{t}", "polls": 1, "file": "x"} for t, *_ in clips}
    return SimpleNamespace(mock=False, ep=ep, provider=p, state={"jobs": {"broll": jobs}}, save=lambda: None, check_alive=lambda: None,
                           ep_set=lambda f: None)


p.__class__.broll_contact = lambda self, ep, files: "sheet"
p.__class__.grey_racing_clips = lambda self, ep: []
p, ep, d = episode(clips=CLIPS)
p.next = [b"clean race"]
c = ctx(p, ep)
E.step_broll_collect(c)
prompt = json.loads((d / "docs/episode.json").read_text(encoding="utf-8"))["broll"][0]["prompt"]
ok("CONTROL: a 0 on a saddlecloth: that clip is made again once", p.made == ["broll-race"] and (d / "broll/broll-race.mp4").read_bytes() == b"clean race")
ok("its new prompt says flat, plain saddlecloths and says nothing about pages", "flat, solid colour" in prompt and "page" not in prompt, prompt)
ok("the old clip is kept out of the way, and both are counted", (d / "broll/_rejected/broll-race-readable.mp4").is_file() and c.state["clips_replaced"] == 1)

p, ep, d = episode(clips=CLIPS)
spare = TMP / "spare.mp4"
spare.write_bytes(b"clean spare")
L.add(p.pp, spare, 60, "horse-wash", "a horse being washed")
ok("a spare of another kind of scene is not used", L.spare(p.pp, "tight-finish") is None)
L.add(p.pp, spare.rename(TMP / "finish.mp4"), 61, "tight-finish", HORSES)
E.step_broll_collect(ctx(p, ep))
entry = json.loads((d / "docs/episode.json").read_text(encoding="utf-8"))["broll"][0]
ok("a clean spare of the same kind is used first, and nothing is made", p.made == []
   and (d / "broll/broll-race.mp4").read_bytes() == b"clean spare" and "Clip-Library" in entry["library_from"], entry)
ok("a spare is only ever used once", L.spare(p.pp, "tight-finish") is None and L.entries(p.pp)[1]["used_in"] == 73)

for why, setup in (("still readable", lambda p: p.next.append(b"zero")), ("over the credit limit", lambda p: setattr(p, "refuse", True)),
                   ("Higgsfield fails the remake", lambda p: setattr(p, "fail", True))):
    p, ep, d = episode(clips=CLIPS)
    setup(p)
    c = ctx(p, ep)
    f = flagged(lambda: E.step_broll_collect(c))
    ok(f"{why}: Jodie is told once, in plain words", f and "race: “0” on the blue saddlecloth" in f and "/" not in f, f)
    made = list(p.made)
    ok(f"{why}: clearing the flag keeps the clip and spends nothing more",
       flagged(lambda: E.step_broll_collect(c)) is None and p.made == made and (d / "broll/broll-race.mp4").is_file())

# painted out first, free (A45). The paint itself is proved on real clips; here, what is done with its answer
import contextlib                                                        # noqa: E402
import cloth_clean                                                       # noqa: E402
P.heavy_turn = lambda *a, **k: contextlib.nullcontext()
READS[b"painted, smudged"] = W.Found(["“smudge” on the yellow cloth"])


def painter(result, why=()):
    def clean(src, seeds, out):
        painted_from.append((pathlib.Path(src).read_bytes(), seeds))
        pathlib.Path(out).write_bytes(result)
        return list(why)
    return clean


for name, result, why, used in (("clean", b"painted", (), True), ("not clean when measured", b"painted", ("part of the number still shows",), False),
                                ("smudged, says a fresh reader", b"painted, smudged", (), False)):
    READS[b"zero"], painted_from = W.Found(["“0” on the blue saddlecloth"], seeds=[[.1, BOX]], cloth_only=True), []
    cloth_clean.clean = painter(result, why)
    p, ep, d = episode(clips=CLIPS)
    p.next = [b"clean race"]
    c = ctx(p, ep)
    E.step_broll_collect(c)
    now = (d / "broll/broll-race.mp4").read_bytes()
    ok(f"paint {name}: " + ("it is used, and nothing is made or paid for" if used else "it is not used, and the clip is made again"),
       (now == b"painted" and p.made == [] and not c.state.get("clips_replaced")) if used else
       (now == b"clean race" and p.made == ["broll-race"]), (now, p.made))
    ok("  the paint was tried once, from the original, where the reader said", painted_from == [(b"zero", [[.1, BOX]])], painted_from)
    ok("  the original is kept", any(f.read_bytes() == b"zero" for f in (d / "broll/_rejected").glob("*.mp4")))
READS[b"zero"], painted_from = W.Found(["“0” on the blue saddlecloth", "a second hat appears, about 2.0 seconds in"], seeds=[[.1, BOX]], cloth_only=False), []
p, ep, d = episode(clips=CLIPS)
p.next = [b"clean race"]
E.step_broll_collect(ctx(p, ep))
again = json.loads((d / "docs/episode.json").read_text(encoding="utf-8"))["broll"][0]["prompt"]
ok("something besides the saddlecloth is wrong: no paint, and it is made again", not painted_from and p.made == ["broll-race"])
ok("  asking for nothing new to appear", "nothing new appears" in again, again)
READS[b"zero"] = ["“0” on the blue saddlecloth"]

# killed or cut off between ordering the remake and collecting it: the same job is waited for, never a second one
p, ep, d = episode(clips=CLIPS)
p.next = [b"clean race"]
c, real = ctx(p, ep), p.poll_broll
p.poll_broll = lambda *a: (_ for _ in ()).throw(RuntimeError("the network dropped")) if p.made else real(*a)
try:
    E.step_broll_collect(c)
    ok("a dropped connection is a retry, not a pass", False)
except RuntimeError:
    ok("a dropped connection is a retry, not a pass", True)
p.poll_broll = real
E.step_broll_collect(c)
ok("and the retry collects the job already paid for", p.made == ["broll-race"] and (d / "broll/broll-race.mp4").read_bytes() == b"clean race", p.made)
# an ordinary clip that failed still stops the step, exactly as before
p, ep, d = episode(clips=CLIPS)
(d / "broll/broll-race.mp4").unlink()
p.fail, c = True, ctx(p, ep)
c.state["jobs"]["broll"]["broll-race"].pop("file")
try:
    E.step_broll_collect(c)
    ok("CONTROL: a first-time clip that failed is not passed over", False)
except P.JobFailed:
    ok("CONTROL: a first-time clip that failed is not passed over", p.made == [])

# through the REAL credit guard, with a pretend Higgsfield: at the limit nothing is ordered
import hf_guard as G                                                     # noqa: E402
p, ep, d = episode(clips=CLIPS)
(d / "docs/higgsfield-spend.json").write_text(json.dumps({"episode": "EP73", "jobs": [{"counted": 104}]}), encoding="utf-8")
calls = []
G._run = lambda args, timeout=180: calls.append(args[1]) or {"credits": 10}
p.hf = pathlib.Path("no-such-hf.exe")
p.submit_broll = lambda ep, clip: p._hf_create(ep, clip, "a-model", "--prompt", "x")
f = flagged(lambda: E.step_broll_collect(ctx(p, ep)))
ok("the real 110-credit guard: a remake that would pass it is refused, nothing is ordered, and Jodie is told",
   f and "create" not in calls and "cost" in calls and (d / "broll/broll-race.mp4").read_bytes() == b"zero", (f, calls))

# ── the library fills itself ──────────────────────────────────────────────────
MADE = [("broll-race", "tight-finish", HORSES, b"clean 1"), ("broll-page", "cooking-or-coffee", PAGE, b"clean 2"),
        ("broll-dull", "country-track", HORSES, b"grey 3"), ("broll-num", "past-the-stand", HORSES, b"zero"), ("broll-stay", "horse-wash", HORSES, b"clean 5")]
p, ep, d = episode(clips=MADE)
p._remember_the_plan(ep)
ok("clips in use are not spares", p.save_spare_clips(ep) == [] and L.entries(p.pp) == [])
e = json.loads((d / "docs/episode.json").read_text(encoding="utf-8"))
e["broll"] = e["broll"][-1:]
(d / "docs/episode.json").write_text(json.dumps(e), encoding="utf-8")
ok("clips dropped from the film are saved, but not the dull one or the one with a number", p.save_spare_clips(ep) == ["broll-race", "broll-page"], L.entries(p.pp))
ok("saved once, with what they show", p.save_spare_clips(ep) == [] and [x["kind"] for x in L.entries(p.pp)] == ["tight-finish", "cooking-or-coffee"])
ok("a saved clip can be found by a later episode", L.spare(p.pp, "tight-finish")["from"] == 73)
ok("the standing prompt rules accept the new wording",
   not P.broll_prompt_rules.apply_rules(p._plainer(HORSES))[2] and not P.broll_prompt_rules.apply_rules(p._plainer(PAGE))[2])

print(f"\n{'ALL GREEN' if not bad else str(len(bad)) + ' FAILED'}")
sys.exit(1 if bad else 0)
