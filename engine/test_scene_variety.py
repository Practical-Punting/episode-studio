#!/usr/bin/env python3
"""A41 and A42: covers and clips that are not samey, from EP73, single-presenter horse episodes."""
import copy
import json
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.stdout.reconfigure(encoding="utf-8")
import broll_prompt_rules as R                                           # noqa: E402
import providers as P                                                    # noqa: E402
import scene_variety as V                                                # noqa: E402

bad = []


def ok(what, good, got=""):
    print(("  ok   " if good else "  FAIL ") + what + ("" if good else f"   [{got}]"))
    if not good:
        bad.append(what)


NOWHERE = pathlib.Path(tempfile.mkdtemp())
past = V.history(NOWHERE, 73)
ok("the history is the 12 real covers, EP72 back to EP61", [h["ep"] for h in past] == list(range(72, 60, -1)))
ok("each says its kind, angle, colours and people, in the agreed words",
   all(c["kind"] in V.SCENES and c["angle"] in V.ANGLES and c["colours"] and c["people"] for h in past for c in h["covers"])
   and all(k in V.SCENES for h in past for k in h["clips"]))


def scene(kind, angle="from above", colours=("pink", "teal"), people="nobody"):
    return {"kind": kind, "angle": angle, "colours": list(colours), "people": people, "where": "the track on race day"}


GOOD = {"hero_a_prompt": "A small country track under a huge sky, three horses seen side on by the white fence.",
        "hero_a_scene": scene("country-track", "side on"),
        "hero_b_prompt": "A bay horse being washed, spray catching the sun, seen from the ground.",
        "hero_b_scene": scene("horse-wash", "ground level", ("silver", "bay"), "a young strapper")}


def cov(**kw):
    c = copy.deepcopy(GOOD)
    c.update(kw)
    return V.cover_faults(c, past)


def says(found, *words):
    return any(all(w in f for w in words) for f in found)


ok("two different, unused ideas pass", cov() == [], cov())
E72 = {"hero_a_prompt": "A woman in a yellow dress and white hat with a formguide.", "hero_a_scene": scene("racegoer-portrait", "close", ("yellow", "white")),
       "hero_b_prompt": "Two racehorses gallop, a front three-quarter angle.", "hero_b_scene": scene("racing-three-quarter", "wide", ("orange", "blue"))}
found = V.cover_faults(E72, past)
ok("CONTROL: EP72's own pair, offered again, is turned down: a person and racing", says(found, "a person and horses racing"), found)
ok("CONTROL: and for repeating EP72, EP71 and EP69", says(found, "EP72") and says(found, "EP71") and says(found, "EP69"), found)
ok("a kind used four covers ago is refused, five covers ago is not",
   says(cov(hero_a_scene=scene("racing-three-quarter", "ground level"), hero_a_prompt="three-quarter"), "EP69")
   and cov(hero_a_scene=scene("racing-head-on", "head on", ("teal", "pink")), hero_a_prompt="horses racing at us") == [])
ok("the same angle and colours as the last two are refused", says(cov(hero_b_scene=scene("horse-wash", "close", ("yellow", "white"))), "angle and colours", "EP72"))
ok("colours given as one line with commas are read as colours, not letters (the EP73 dry run)",
   says(cov(hero_b_scene={**scene("horse-wash", "close"), "colours": "yellow, white"}), "angle and colours", "EP72")
   and says(cov(hero_b_scene={**scene("horse-wash", "close"), "colours": "yellow"}), "two main colours"))
ok("a cover that has left the races is refused, and the same scene is fine for a clip",
   says(cov(hero_b_scene=scene("fishing"), hero_b_prompt="fishing"), "left the races"))
ok("the same angle in other colours is fine", cov(hero_b_scene=scene("horse-wash", "close", ("silver", "bay"))) == [])
ok("two of the same sort are refused", says(cov(hero_b_scene=scene("hooves-and-turf"), hero_b_prompt="hooves"), "same sort"))
ok("the brown felt hat is refused while it has been on a recent cover", says(cov(hero_b_prompt=GOOD["hero_b_prompt"] + " A man in a brown felt hat."), "brown hat"))
ok("a scene that isn't what its prompt shows is refused", says(cov(hero_b_prompt="A man in a chair."), "does not show"))
ok("no scene, or one not on the list, is refused", says(cov(hero_a_scene=None), "needs") and says(cov(hero_a_scene=scene("nice")), "Choose one"))
ok("what Jodie asks for beats the history", V.cover_faults({**GOOD, "hero_a_scene": scene("racing-three-quarter"), "hero_a_prompt": "three-quarter"}, [], False) == [])

nest = cov(hero_b_prompt=GOOD["hero_b_prompt"] + " Willie wagtails have built a nest in a jockey's cap.")
ok("birds nesting in a jockey's cap are refused: not something you could photograph", says(nest, "believable"), nest)
ok("the note of where it could be photographed is asked for, but a missing one never stops an episode",
   cov(hero_b_scene={k: v for k, v in GOOD["hero_b_scene"].items() if k != "where"}) == [] and '"where"' in V.brief({"ep_number": 73}, NOWHERE))
JOCKEY = "A woman jockey of about 30 in purple and orange silks, laughing after a win, her face flecked with grass except where her goggles were."
ok("the laughing woman jockey in purple and orange passes", cov(hero_b_prompt=JOCKEY, hero_b_scene=scene("jockey-laughing", "close", ("purple", "orange"), "a woman of about 30")) == [])

CLIPS = [("racing-head-on", "Four racehorses race up the straight, galloping straight at the camera, no saddlecloth in view."),
         ("horse-wash", "a hose, spray"), ("grooming", "a strapper brushing a horse with no saddle on"), ("fishing", "a man fishing")]
clips = [{"target": f"broll-{k}", "kind": k, "prompt": p, "why": "it fits the line"} for k, p in CLIPS]
ok("clips all of different, unused kinds pass", V.clip_faults(clips, past) == [], V.clip_faults(clips, past))
two_out = V.clip_faults(clips + [{"target": "broll-train", "kind": "cooking-or-coffee", "prompt": "a cup of tea", "why": "it fits"}], past)
ok("one clip away from racing is allowed, a second is refused", says(two_out, "2 clips leave the racing world"), two_out)
ok("and that one must say how it fits its line", says(V.clip_faults([{**c, "why": ""} for c in clips], past), "leaves the racing world"))
ok("studying form counts as racing, and so do racegoers and stables",
   not any(V.outside_racing(k) for k in ("reading-form-at-a-desk", "person-with-notes", "arriving-at-the-races", "farrier")) and V.outside_racing("travelling"))
for k, p in (("calendar-days", "She counts the days in white pebbles."), ("game-of-skill", "A game of draughts."), ("walking-the-dog", "They walk a kelpie."),
             ("strapper-running-up", "A strapper running past a row of white pebbles.")):
    ok(f"a dropped idea is refused, however it is labelled: {p}", says(V.clip_faults(clips[:3] + [{"target": "x", "kind": k, "prompt": p, "why": "w"}], past), "Jodie dropped"))
found = V.clip_faults(clips + [{"target": "broll-2", "kind": "fishing", "prompt": "fishing"}], past)
ok("two of a kind are refused", says(found, "same kind"), found)
for k, p in (("pointing-at-a-newspaper", "pointing"), ("reading-form-at-a-desk", "desk"), ("horse-at-a-stable-door", "stable"), ("horses-galloping-away", "from behind")):
    ok(f"one of the four worn-out kinds is refused: {k}", says(V.clip_faults(clips + [{"target": "x", "kind": k, "prompt": p}], past), "used"))
ok("and so is one slipped into a clip called something else (the EP73 dry run)",
   says(V.clip_faults(clips + [{"target": "x", "kind": "calendar-days", "prompt": "She counts the days in pebbles. A chestnut looks over its stable door."}], past), "still shows"))
ok("horses leaving the trees behind are not mistaken for horses galloping away from the camera",
   V.clip_faults([{"target": "x", "kind": "country-track", "prompt": "They gallop away from the country gum trees towards the camera."}], past) == [])

# ── no starting barriers or stalls in a clip (A50) ─────────────────────────────
EP75 = ("Three Australian thoroughbred racehorses, a dark bay, a grey and a chestnut, burst out of a plain white starting barrier and gallop "
        "straight at the camera on lush green turf, the gates swinging open behind them, no saddlecloth in view.")


def barrier(kind, prompt):
    return says(V.clip_faults([{"target": "x", "kind": kind, "prompt": prompt}], []), "starting barrier or stalls")


for kind, prompt in (("leaving-the-barrier", EP75), ("racing-head-on", EP75), ("racing-head-on", "Horses gallop at the camera out of the starting gates."),
                     ("racing-head-on", "Horses gallop at the camera, the stalls behind them.")):
    ok(f"CONTROL: refused, however it is labelled: {kind}: {prompt[:40]}", barrier(kind, prompt))
for kind, prompt in (("racing-head-on", "Horses gallop at the camera on open turf. No starting barrier in the picture."),
                     ("arriving-at-the-races", "Friends walk in through the front gates of the course."), ("grooming", "A strapper brushes a horse in its stall.")):
    ok(f"  allowed: {prompt[:45]}", not barrier(kind, prompt))
ok("the writer is told both rules, and is not offered the barrier", "NO STARTING BARRIERS" in V.clip_brief(past)
   and "REALLY MOVE FORWARD" in V.clip_brief(past) and "leaving-the-barrier" not in V._free(past))

# ── and none in a cover either (A57) ───────────────────────────────────────────
for slot, kind, prompt in (("a", "leaving-the-barrier", EP75), ("b", "horse-wash", "A horse being washed beside the starting barrier."),
                           ("a", "country-track", "A country track, horses bursting from the starting stalls.")):
    found = cov(**{f"hero_{slot}_scene": scene(kind), f"hero_{slot}_prompt": prompt})
    ok(f"CONTROL: cover {slot.upper()} with a starting barrier is refused: {prompt[:40]}", says(found, f"cover {slot.upper()}", "starting barrier"), found)
found = V.cover_faults({**GOOD, "hero_a_prompt": EP75}, [], False)
ok("CONTROL: and refused when she asked for new covers", says(found, "starting barrier"), found)
fine = cov(hero_a_prompt=GOOD["hero_a_prompt"] + " No starting barrier in the picture.")
ok("  'no starting barrier in the picture' passes", fine == [], fine)
ok("the cover writer is told, and is not offered the barrier",
   "NO STARTING BARRIERS" in V.cover_brief(past) and "leaving-the-barrier:" not in V.cover_brief(past))
ok("an older episode that used the barrier still loads", "leaving-the-barrier" in V.SCENES
   and V._cover_line({"covers": [scene("leaving-the-barrier")]}).startswith("leaving-the-barrier"))

# ── real racing places (A56) ──────────────────────────────────────────────────
for b in (V.cover_brief(past), V.clip_brief(past), R.commission_brief()):
    ok("the writer is told to name a real racing place with people around", "REAL RACING PLACES" in b and "mounting yard" in b
       and "heritage grandstand" in b)
ok("the cover writer is told golden hour and the hard helmet", R.LIGHTING_OUTDOOR in V.cover_brief(past)
   and "hard-shell racing helmet" in V.cover_brief(past) and "blue sunny sky" not in V.cover_brief(past))
for words in ("on a wide green lawn", "with nobody else in the picture"):
    ok(f"CONTROL: refused on a cover: {words}", says(cov(hero_b_prompt=GOOD["hero_b_prompt"] + " " + words), "cover B says"))
    ok(f"CONTROL: and on a clip: {words}", says(V.clip_faults([{"target": "x", "kind": "farrier", "prompt": "A farrier " + words}], []), "says"))

# ── no clip can show a number on a saddlecloth (A45) ───────────────────────────
RACE = "Three racehorses gallop {} on green turf under a clear blue sky, jockeys in bright silks."


def number(kind, prompt, **more):
    return says(V.clip_faults([{"target": "x", "kind": kind, "prompt": prompt, **more}], []), "number on a saddlecloth")


for kind, prompt in (("tight-finish", RACE.format("side on past the winning post")), ("country-track", RACE.format("around a small country track")),
                     ("racing-three-quarter", RACE.format("head on, seen from a three-quarter angle")), ("past-the-stand", RACE.format("in profile past the stand, no saddlecloth in view")),
                     ("turn-from-above", "Four horses round the home turn, seen from high above, jockeys in bright silks, no saddlecloth in view."),
                     ("saddling-up", "A trainer settling a light saddle on a dark bay in a stable yard."), ("jockey-legged-up", "A trainer gives a jockey a leg up onto a horse.")):
    ok(f"CONTROL: refused, it would show a saddlecloth: {kind}", number(kind, prompt))
for kind, prompt in (("racing-head-on", RACE.format("head on")), ("tight-finish", RACE.format("straight at the camera past the winning post")),
                     ("country-track", RACE.format("on a country track, the camera high above, looking straight down")), ("horses-galloping-away", RACE.format("away from the camera")),
                     ("hooves-and-turf", "Hooves and flying turf fill the frame as racehorses gallop past."), ("farrier", "A farrier rasping the hoof of a quiet grey horse, seen side on."),
                     ("strapper-leading", "A strapper leads a bay horse, side on."), ("jockey-and-trainer", "A jockey in emerald silks and a trainer talk on the lawn.")):
    ok(f"  allowed: {kind}", not number(kind, prompt), V.clip_faults([{"target": "x", "kind": kind, "prompt": prompt}], []))
ok("a clean spare from the library is not judged by its prompt", not number("tight-finish", RACE.format("side on"), library_from="Clip-Library/a.mp4"))
far = "Three racehorses gallop straight at the camera on green turf, no saddlecloth in view."
ok("the standing lines do not draw a saddlecloth back in", "saddlecloths, no numbers" not in R.apply_rules(far)[0].lower() and not number("racing-head-on", R.apply_rules(far)[0]), R.apply_rules(far)[0])
ok("CONTROL: a plain racing prompt is still given plain saddlecloths", "plain saddlecloths, no numbers" in R.apply_rules(RACE.format("head on"))[0].lower())
ok("the writer is told, and the kinds that show a cloth are not on offer", "NO CLIP MAY SHOW A SADDLECLOTH" in V.clip_brief(past) and not set(V.CLOTH_ON_SHOW) & set(V._free(past)))
ok("an episode with no racing clip is refused", says(V.clip_faults(clips[1:], past), "horses racing"))
free = V._free(past)
ok("there is plenty left to choose from inside racing", sum(not V.outside_racing(k) for k in free) >= 20 and sum(V.SCENES[k][0] == "racing" for k in free) >= 5, free)

# a later episode counts itself, from its own file, and only the cover that was picked
d = NOWHERE / "PP-EP73-Days-Off"
(d / "docs").mkdir(parents=True)
(NOWHERE / "PP-EP730/docs").mkdir(parents=True)
(NOWHERE / "PP-EP730/docs/episode.json").write_text(json.dumps({"cover": {"picked_scene": scene("fishing")}}), encoding="utf-8")
ep73 = {"cover": copy.deepcopy(GOOD), "broll": clips}
f = d / "docs/episode.json"
f.write_text(json.dumps(ep73), encoding="utf-8")
h = V.history(NOWHERE, 74)
ok("EP74 sees EP73 first, both ideas while neither is picked, and still 12 in all", h[0]["ep"] == 73 and len(h[0]["covers"]) == 2 and len(h) == 12, h[0])
p = P.RealProvider.__new__(P.RealProvider)
p.dir = lambda ep: d
p._note_the_picked_scene({"ep_number": 73, "cover_round": 1}, "B")
h = V.history(NOWHERE, 74)
ok("after the pick, only the picked one", [c["kind"] for c in h[0]["covers"]] == ["horse-wash"], h[0])
two = json.loads(f.read_text(encoding="utf-8"))
two["cover"]["scenes_by_round"] = {"1": {"hero_a_scene": scene("farrier")}}
f.write_text(json.dumps(two), encoding="utf-8")
p._note_the_picked_scene({"ep_number": 73, "cover_round": 2}, "A1")
ok("picking an earlier round's cover records that one", V.history(NOWHERE, 74)[0]["covers"][0]["kind"] == "farrier")
ok("EP72, two-person episodes and no number are left alone", V.brief({"ep_number": 72}, NOWHERE) == "" and not V.applies({"ep_number": 73, "format": "two-way"}) and not V.applies({}))
b = V.brief({"ep_number": 73}, NOWHERE)
ok("the writer is told the history and what is free", "EP72: racegoer-portrait" in b and "Not used lately" in b and "Not the brown felt hat" in b)
ok("and told to stay in racing and be believable, with the dropped ideas off the list", "AT MOST ONE clip" in b and "FRESH BUT BELIEVABLE" in b
   and not any(k in b for k in V.DROPPED))

# the standing lines must not pull every camera back to eye level
up, _ = R.apply_frame_rules("Four racehorses on the turn seen from high above, green turf.")
eye, _ = R.apply_frame_rules("Four racehorses gallop up the straight on green turf.")
near, _ = R.apply_frame_rules("Extreme close-up of a chestnut horse's eye.")
ok("a picture from above keeps its camera", "eye level" not in up and "horizon level" in up, up)
ok("CONTROL: an ordinary picture still gets the eye-level line", "eye level" in eye)
ok("a close-up of one eye is not told about a field of horses", "field of horses" not in near, near)
ok("every racing kind can be asked for without breaking the rail rule", not any(R.rail_in_front(w) for _f, w, _m in V.SCENES.values()))

import engine as E                                                       # noqa: E402


class Ctx:
    mock, ep = False, {"ep_number": 73}
    provider = type("P", (), {"dir": staticmethod(lambda ep: d), "pp": NOWHERE})


try:
    E._preflight_variety(Ctx())
    ok("the engine passes a good file", True)
except E.EngineFlag as e:
    ok("the engine passes a good file", False, e.blockers)
f.write_text(json.dumps({"cover": E72, "broll": clips}), encoding="utf-8")
try:
    E._preflight_variety(Ctx())
    ok("CONTROL: and sends EP72's pair back to the writer", False)
except E.EngineFlag as e:
    ok("CONTROL: and sends EP72's pair back to the writer", len(e.blockers) >= 3)

print(f"\n{'ALL GREEN' if not bad else str(len(bad)) + ' FAILED'}")
sys.exit(1 if bad else 0)
