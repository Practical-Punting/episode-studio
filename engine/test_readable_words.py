#!/usr/bin/env python3
"""A43: readable words and saddlecloth numbers are caught, and handled with a spare or ONE remake.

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

# ── an episode, with stand-ins for Higgsfield and the reader ──────────────────
READS = {}                                    # file bytes -> what a reader makes out
W.look = lambda items, run=None: {n: READS.get(pathlib.Path(p).read_bytes(), []) for n, p in items.items()}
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
    p.pp, p.dir, p.made, p.next, p.refuse = pp, (lambda ep: d), [], [], False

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
            path.write_bytes(create(k))
    p._generate_heroes = heroes

    def submit(ep, clip):
        p.landing = (clip, create(clip))
        return f"job-{clip}"
    p.submit_broll = submit

    def poll(ep, clip, job, n):
        f = d / f"broll/{clip}.mp4"
        if not f.is_file():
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
p, ep, d = episode(covers=(b"clean A", b"zero"))
p.next = [b"grey new B"]
f = flagged(lambda: p._reject_readable_covers(ep))
ok("the new one is held to the sky rule as well", f and "sky" in f, f)
p, ep, d = episode(72, covers=(b"formguide", b"zero"))
p._reject_readable_covers(ep)
ok("EP72 and earlier are never touched", p.made == [] and p.readable_clips(ep) == {})
p, ep, d = episode()
keep, W.look = W.look, lambda items, run=None: (_ for _ in ()).throw(card_review.ReviewStopped("no answer"))
f = flagged(lambda: p._reject_readable_covers(ep))
W.look = keep
ok("CONTROL: a look that could not run stops the build, and says a retry helps", f and "look again" in f, f)

CLIPS = [("broll-race", "tight-finish", HORSES, b"zero"), ("broll-page", "cooking-or-coffee", PAGE, b"clean")]


def ctx(p, ep, clips=CLIPS):
    jobs = {t: {"job_id": f"job-{t}", "polls": 1, "file": "x"} for t, *_ in clips}
    return SimpleNamespace(ep=ep, provider=p, state={"jobs": {"broll": jobs}}, save=lambda: None, check_alive=lambda: None,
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

for why, setup in (("still readable", lambda p: p.next.append(b"zero")), ("over the credit limit", lambda p: setattr(p, "refuse", True))):
    p, ep, d = episode(clips=CLIPS)
    setup(p)
    c = ctx(p, ep)
    f = flagged(lambda: E.step_broll_collect(c))
    ok(f"{why}: Jodie is told once, in plain words", f and "race: “0” on the blue saddlecloth" in f and "/" not in f, f)
    made = list(p.made)
    ok(f"{why}: clearing the flag keeps the clip and spends nothing more",
       flagged(lambda: E.step_broll_collect(c)) is None and p.made == made and (d / "broll/broll-race.mp4").is_file())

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
