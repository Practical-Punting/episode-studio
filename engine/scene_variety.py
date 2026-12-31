#!/usr/bin/env python3
"""scene_variety.py — covers and b-roll clips that are not samey.

Jodie, 29 Dec 2026 (rulings A41 and A42): "The covers seem to be getting a bit samey. They're either
of a couple of horses racing or of a person... Get them to be a bit more creative." From EP73,
single-presenter horse episodes. (Greyhound and harness books, and two-person episodes, never come
through here.)

One list of SCENES serves both. The writer of docs/episode.json names the scene each picture is:
    cover.hero_a_scene / hero_b_scene   {"kind", "angle", "colours": [..], "people"}
    broll[].kind
and `cover_faults` / `clip_faults` hold it to that before a credit is spent. A finding goes back to
the writer to fix, in the same loop as every other fault in that file.

THE HISTORY is scene_history.json for EP61-EP72 (written from the real covers and clips), then each
later episode's own episode.json. Nothing has to be remembered or topped up by hand.

    python -X utf8 engine/scene_variety.py 73        print the history and the brief for an episode
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FROM_EP = 73
COVERS_KEPT = 12
KIND_GAP = 4             # a cover can't be the same kind of scene as any of the last 4
LOOK_GAP = 2             # ... or have the same angle and colours as any of the last 2
CLIP_GAP = 3             # a clip can't be a kind used in the last 3 episodes ...
WORN_GAP = 6             # ... or, for the four Jodie is tired of, in the last 6
WORN = ("pointing-at-a-newspaper", "reading-form-at-a-desk", "horse-at-a-stable-door", "horses-galloping-away")
# The same four, however the clip is labelled: the EP73 dry run put a horse over its stable door
# in a clip it called something else.
WORN_SHOWS = {
    "pointing-at-a-newspaper": r"\bpoint\w*[^.]{0,60}\b(?:newspaper|racebook|form ?guide)|\b(?:newspaper|racebook|form ?guide)[^.]{0,90}\bpoint",
    "reading-form-at-a-desk": r"\b(?:at|over) (?:a|an|his|her|their|the) (?:\w+ ){0,2}desk\b",
    "horse-at-a-stable-door": r"\bstable door|\bover (?:its|the|a) (?:stall|half)[- ]?door",
    "horses-galloping-away": r"\bgallop\w* (?:\w+ ){0,2}away from (?:the camera|us)",
}
ANGLES = ("very close", "close", "medium", "wide", "very wide", "from above", "ground level", "side on",
          "head on", "from behind", "over the shoulder", "through something")
# Jodie, 29 Dec 2026, on the first EP73 samples: clips stay in the racing world, at most ONE a film
# may leave it, and only if it clearly fits its line. Studying form is part of racing.
FORM_STUDY = ("pointing-at-a-newspaper", "reading-form-at-a-desk", "reading-an-old-magazine")
OUTSIDE_MAX = 1
DROPPED = ("calendar-days", "game-of-skill", "walking-the-dog")    # the pebbles, the draughts, the kelpie
DROPPED_SHOWS = re.compile(r"\b(?:pebbles?|draughts|chess|jigsaw|kelpie)\b", re.I)
# ... and covers are fresh but believable. No birds nesting in a jockey's cap.
UNREAL = re.compile(r"\b(?:nest(?:s|ed|ing)?|surreal\w*|magical\w*|dream-?like|fairy-?tale|miniature|giant|gigantic|"
                    r"levitat\w+|glowing|wearing (?:a |its )?(?:human|jockey's) \w+)\b", re.I)
PICTURE_WORDS = {"sky", "turf", "grass", "blue sky", "green turf", "green grass"}

# kind: (family, what it is, a word the prompt must contain or it isn't that scene)
SCENES = {
    # horses racing
    "racing-head-on": ("racing", "two to four horses coming straight at the camera", r"gallop|rac(e|ing)"),
    "racing-side-on": ("racing", "horses seen exactly side on at full stretch", r"side"),
    "racing-three-quarter": ("racing", "horses seen from a front three-quarter angle", r"three-quarter|angle"),
    "horses-galloping-away": ("racing", "horses going away from the camera", r"behind|away"),
    "leaving-the-barrier": ("racing", "horses bursting out of the starting barrier", r"barrier|gates?|stalls"),
    "turn-from-above": ("racing", "horses on the turn seen from high above", r"above|aerial|overhead|high"),
    "racing-reflected-in-water": ("racing", "horses racing, mirrored in still water beside the track", r"reflect|mirror"),
    "racing-through-a-rail": ("racing", "horses glimpsed through leaves, a fence or a stand's railings, never the running rail", r"through"),
    "hooves-and-turf": ("racing", "ground level: hooves, legs and flying clods of turf", r"hoo(f|ves)"),
    "tight-finish": ("racing", "two or three horses together at the winning post", r"post|finish"),
    "country-track": ("racing", "a small country track under a huge sky", r"country|bush"),
    "past-the-stand": ("racing", "horses sweeping past a full grandstand", r"stand"),
    # jockeys
    "jockey-close-up": ("jockey", "a jockey's face very close, goggles on, before the start", r"goggles"),
    "jockey-laughing": ("jockey", "a jockey laughing in bright clean silks after a win", r"laugh|grin"),
    "jockeys-walking-out": ("jockey", "jockeys walking out in a row of colours", r"walk"),
    "jockeys-room": ("jockey", "saddle, silks and boots laid out in the jockeys' room", r"saddle|silks|boots"),
    "jockey-legged-up": ("jockey", "a jockey being legged up into the saddle", r"leg|mount"),
    "jockey-and-trainer": ("jockey", "a jockey and trainer with their heads together before a race", r"trainer"),
    # horses, not racing
    "horse-eye": ("horse", "a horse's eye or head very close", r"eye|head|face"),
    "horse-wash": ("horse", "a horse being washed, spray catching the sun", r"spray|wash|hos(e|ing)|water"),
    "dawn-trackwork": ("horse", "trackwork just after sunrise under a clear, bright sky", r"trackwork|training|morning"),
    "strapper-running-up": ("horse", "a strapper running a horse up in hand", r"trot|running|jog"),
    "strapper-leading": ("horse", "a strapper leading a horse", r"lead|led"),
    "horse-at-a-stable-door": ("horse", "a horse looking over its stable door", r"stable|stall"),
    "saddling-up": ("horse", "a trainer girthing up or saddling a horse", r"saddl|girth"),
    "farrier": ("horse", "a farrier at work on a hoof", r"farrier|hoof|shoe"),
    "horse-in-the-paddock": ("horse", "a horse loose in a green paddock", r"paddock"),
    "horse-off-the-float": ("horse", "a horse stepping down off a float", r"float|ramp"),
    "horse-swimming": ("horse", "a horse swimming beside its handler", r"swim"),
    "mare-and-foal": ("horse", "a mare and foal", r"foal"),
    "grooming": ("horse", "a coat being brushed until it shines", r"brush|groom"),
    # people at the track
    "trainer-with-stopwatch": ("person", "a trainer with a stopwatch", r"stopwatch"),
    "binoculars": ("person", "binoculars up, the track reflected in the lenses", r"binoculars"),
    "crowd-rising": ("crowd", "a crowd coming to its feet in the stand", r"crowd|stand"),
    "child-on-shoulders": ("person", "a child on a parent's shoulders at the rail", r"shoulders"),
    "racegoer-portrait": ("person", "one racegoer looking past the camera", r"\w"),
    "person-with-notes": ("person", "someone on the course with a formguide or notebook", r"notebook|form ?guide|racebook|notes|pages"),
    "watching-nervously": ("person", "someone who can hardly watch the finish", r"fingers|breath|hands|wince|peek"),
    "celebrating": ("person", "people leaping up at the finish", r"leap|cheer|hug|arms"),
    "arriving-at-the-races": ("person", "friends walking in on race day", r"walk|arriv|gate"),
    "picnic-on-the-lawn": ("person", "a picnic on the racecourse lawn", r"picnic|rug|lawn"),
    "owners-with-their-horse": ("person", "owners meeting their horse after a race", r"owner"),
    "ribbon-and-trophy": ("person", "a winner's ribbon or cup being handed over", r"ribbon|trophy|cup|sash|garland"),
    # people away from the track
    "pointing-at-a-newspaper": ("home", "people pointing at a newspaper or racebook", r"point"),
    "reading-form-at-a-desk": ("home", "someone at a desk, study or table with form", r"desk|study|table"),
    "reading-an-old-magazine": ("home", "someone with an old racing magazine", r"magazine"),
    "pub-or-cafe-table": ("home", "friends round a pub or cafe table", r"pub|caf"),
    "verandah-talk": ("home", "a talk on a verandah, deck or back step", r"verandah|deck|step|porch"),
    "travelling": ("home", "on the way: a train, a ferry, a country road", r"train|ferry|road|car|ute|bus"),
    "park-bench": ("home", "on a park bench", r"bench"),
    "listening-to-the-radio": ("home", "listening to a race on an old radio", r"radio|wireless"),
    "calendar-days": ("home", "days being ticked, crossed or counted off, with no readable words or numbers", r"calendar|diary|days|tick|cross"),
    "sorting-the-records": ("home", "old papers being sorted into piles, tins or boxes", r"sort|pile|box|tin|drawer"),
    "gardening-and-thinking": ("home", "someone busy in a garden or shed who stops with an idea", r"garden|shed"),
    "fishing": ("home", "waiting patiently with a fishing line", r"fish"),
    "cooking-or-coffee": ("home", "a kitchen, a barbecue or a cup of tea", r"kitchen|barbecue|tea|coffee|cook"),
    "beach-or-jetty": ("home", "by the water, away from the races", r"beach|jetty|river|lake|sea"),
    "game-of-skill": ("home", "a jigsaw, chess, darts or bowls: skill beating luck", r"jigsaw|chess|dart|bowls|cards?|draughts"),
    "walking-the-dog": ("home", "a walk with a dog", r"dog|kelpie|labrador"),
}


# A CLIP CANNOT SHOW A SADDLECLOTH SQUARE ON (Jodie, 29 Dec 2026, ruling A45). EP73 and EP74 spent most
# of their credits remaking racing clips that came back with numbers on the cloths, whatever the prompt
# said. So the cloth is kept out of the picture instead. Covers are not held to this.
CLOTH_ON_SHOW = ("racing-side-on", "racing-three-quarter", "saddling-up", "jockey-legged-up")
SIDE_VIEW = re.compile(r"\bside[- ]on\b|\b(?:from|to) the side\b|\bside view\b|\bin profile\b|\bbroadside\b|"
                       r"\bthree[- ]quarter\b|\bfull[- ]length\b", re.I)
SAFE_VIEW = re.compile(
    r"\bhead[- ]on\b|\b(?:at|towards?|into) (?:the camera|us)\b|"
    r"\bfrom (?:directly |right |close )?behind\b|\baway from (?:the camera|us)\b|"
    r"\b(?:straight|directly|right) (?:down|above|overhead)\b|\bbird'?s[- ]eye\b|\btop[- ]down\b|"
    r"\b(?:only|just|nothing but) (?:the |their |its )?(?:\w+ ){0,2}(?:hoo(?:f|ves)|legs|faces?|heads?|eyes?|silks|goggles)\b|"
    r"\b(?:hoo(?:f|ves)|legs|faces?|heads?|eyes?|silks|shoulders)(?: and (?:\w+ ){0,2}\w+)? fills? (?:the|most of the) (?:whole )?(?:frame|picture)\b|"
    r"\bfrom the (?:waist|chest|shoulders?) up\b", re.I)


ANGLED_ABOVE = re.compile(r"\b(?:from|seen from) (?:very )?(?:high )?(?:above|overhead|up high)\b|\baerial\b", re.I)
STRAIGHT_DOWN = re.compile(r"\b(?:straight|directly|right) (?:down|above|overhead)\b|\bbird'?s[- ]eye\b|\btop[- ]down\b", re.I)
SADDLE = re.compile(r"\bsaddle\s?cloths?\b|\bsaddl(?:e|ed|ing)\b", re.I)


# NO STARTING BARRIERS OR STALLS IN A CLIP (Jodie, 29 Dec 2026, ruling A50). EP75's came back as white doors
# that swung shut again. However the clip is labelled.
BARRIER = re.compile(r"\bbarriers?\b|\bstarting[- ](?:gates?|stalls?)\b|\b(?:the|their|open|opening) stalls\b|"
                     r"\bgates? (?:swing\w*|burst\w*|fly\w*|open\w*)\b", re.I)


# Never offered to a writer (A50, A57). It stays in SCENES so an older episode that used it still loads.
NOT_OFFERED = ("leaving-the-barrier",)


def shows_a_barrier(b: dict) -> bool:
    import broll_prompt_rules as R                                     # noqa: PLC0415
    return b.get("kind") == "leaving-the-barrier" or R._affirms(BARRIER, b.get("prompt") or "")


def could_show_a_number(b: dict) -> str | None:
    """Why this clip could come back with a number on a saddlecloth, or None."""
    import broll_prompt_rules as R                                     # noqa: PLC0415
    p, kind = b.get("prompt") or "", b.get("kind")
    if kind in CLOTH_ON_SHOW:
        return f"{SCENES[kind][1]} puts the saddlecloth in full view"
    cloth = R.is_ridden(p) and R.shows_actual_horses(p) or R._affirms(SADDLE, p)
    # EP74's home turn was "seen from high above" and came back with a 0 on a blue saddlecloth: that view
    # looks down at an angle, along the horse's side. Straight down, the rider covers the cloth.
    angled = ANGLED_ABOVE.search(p) and not STRAIGHT_DOWN.search(p)
    if not cloth or R.NO_CLOTH_IN_VIEW.search(p) and not SIDE_VIEW.search(p) and not angled:
        return None
    if angled:
        return "from above at an angle the saddlecloths still show; say the camera is high above, looking straight down"
    if R._affirms(SIDE_VIEW, p):
        return f"it is seen {SIDE_VIEW.search(p).group(0).lower()}, so the saddlecloth is in full view"
    if not R._affirms(SAFE_VIEW, p):
        return "its view would show a saddlecloth"
    return None


def outside_racing(kind) -> bool:
    return SCENES.get(kind, ("",))[0] == "home" and kind not in FORM_STUDY


def applies(ep) -> bool:
    try:
        return int(ep.get("ep_number") or 0) >= FROM_EP and (ep.get("format") or "single") != "two-way"
    except (TypeError, ValueError):
        return False


# ── the history ───────────────────────────────────────────────────────────────

def _later(pp: Path, before: int) -> dict[int, dict]:
    """{episode: what its own episode.json says} for FROM_EP up to, not including, `before`."""
    out = {}
    for n in range(FROM_EP, before):
        for d in sorted(p for p in Path(pp).glob(f"PP-EP{n}*") if re.fullmatch(rf"PP-EP{n}(-.*)?", p.name)):
            try:
                epj = json.loads((d / "docs/episode.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            cov = epj.get("cover") or {}
            picked = cov.get("picked_scene")
            covers = [picked] if picked else [cov.get("hero_a_scene"), cov.get("hero_b_scene")]
            out[n] = {"covers": [c for c in covers if isinstance(c, dict) and c.get("kind")],
                      "clips": [b["kind"] for b in epj.get("broll") or [] if b.get("kind")]}
    return out


def history(pp, before: int) -> list[dict]:
    """The latest episodes before this one, newest first: {"ep", "covers": [scene], "clips": [kind]}."""
    seed = json.loads((HERE / "scene_history.json").read_text(encoding="utf-8"))["episodes"]
    eps = {int(k): {"covers": [v["cover"]], "clips": v["clips"]} for k, v in seed.items() if int(k) < before}
    eps.update({n: e for n, e in _later(Path(pp), before).items() if e["covers"] or e["clips"]})
    return [{"ep": n, **eps[n]} for n in sorted(eps, reverse=True)][:COVERS_KEPT]


# ── the checks ────────────────────────────────────────────────────────────────

def _colour_list(scene) -> list[str]:
    """The colours, whether the writer gave a list or one line with commas (the EP73 dry run did)."""
    c = scene.get("colours") or []
    c = re.split(r",|\band\b", c) if isinstance(c, str) else c
    return [str(x).strip().lower() for x in c if str(x).strip()]


def _colours(scene) -> set:
    return set(_colour_list(scene)) - PICTURE_WORDS


def same_look(a, b) -> bool:
    """The same camera angle, and mostly the same colours. Sky and turf are in every picture."""
    ca, cb = _colours(a), _colours(b)
    return (a.get("angle") == b.get("angle") and bool(ca & cb)
            and len(ca & cb) >= min(2, len(ca), len(cb)))


def _named(kind, prompt, where) -> list[str]:
    if kind not in SCENES:
        offered = ", ".join(k for k in SCENES if k not in NOT_OFFERED)
        return [f"{where} has no scene kind from the list (it says {kind!r}). Choose one of: {offered}"]
    if not re.search(SCENES[kind][2], prompt or "", re.I):
        return [f"{where} is called {kind!r} but its prompt does not show that: {SCENES[kind][1]}"]
    return []


BROWN_HAT = re.compile(r"\bbrown\b[^.,;]{0,24}\b(?:hat|akubra)\b", re.I)


def _empty_field(prompt, where) -> list[str]:
    import broll_prompt_rules as R                                     # noqa: PLC0415
    found = R.EMPTY_FIELD.search(prompt or "")
    return ([f"{where} says {found.group(0)!r}, which leaves people standing in an empty field. Name a real racing place "
             "instead (the mounting yard, the members' lawn, a white fence, a heritage grandstand, a crowd close behind)"]
            if found else [])


def cover_faults(cover: dict, past: list[dict], history_too: bool = True) -> list[str]:
    """What is wrong with the two cover ideas. `history_too=False` for a pair Jodie asked for in
    her own words: what she asks for beats what was used lately."""
    out, scenes = [], {}
    for slot in "ab":
        s, prompt = cover.get(f"hero_{slot}_scene"), cover.get(f"hero_{slot}_prompt") or ""
        where = f"cover {slot.upper()}"
        # A50 on covers too (A57), whatever the scene is called, and even when she asked for new ones.
        if shows_a_barrier({"kind": s.get("kind") if isinstance(s, dict) else None, "prompt": prompt}):
            out.append(f"{where} shows a starting barrier or stalls, which come out wrong. Keep the same meaning with horses "
                       "already out on the open turf, or choose another kind of scene")
        out += _empty_field(prompt, where)
        if not isinstance(s, dict):
            out.append(f'{where} needs cover.hero_{slot}_scene: {{"kind", "angle", "colours", "people"}}')
            continue
        found = _named(s.get("kind"), prompt, where)
        if history_too and SCENES.get(s.get("kind"), ("",))[0] == "home":
            found.append(f"{where} has left the races. A cover is a horse, a jockey or people at the track; "
                         f"{s['kind']!r} is for a clip")
        if s.get("angle") not in ANGLES:
            found.append(f"{where}: the angle must be one of {', '.join(ANGLES)}")
        if len(_colours(s)) < 2:
            found.append(f"{where}: name at least two main colours besides the sky and the turf")
        if not str(s.get("people") or "").strip():
            found.append(f'{where}: say who is in it (age, man or woman, look), or "nobody"')
        if history_too and (odd := UNREAL.search(prompt)):
            found.append(f"{where} is not something you could really photograph on a race day or at a stable ({odd.group(0)!r}). "
                         "Make it fresh but believable")
        out += found
        if s.get("kind") in SCENES:
            scenes[slot] = s
        if not history_too:
            continue
        for h in past[:KIND_GAP]:
            if any(c["kind"] == s.get("kind") for c in h["covers"]):
                out.append(f"{where} is {s['kind']!r}, the same kind of scene as EP{h['ep']}'s cover. "
                           f"It can't match any of the last {KIND_GAP}")
        for h in past[:LOOK_GAP]:
            if any(same_look(s, c) for c in h["covers"]):
                out.append(f"{where} has the same angle and colours as EP{h['ep']}'s cover. Change the angle or the colours")
        if BROWN_HAT.search(prompt) and any("brown felt hat" in (c.get("people") or "")
                                            for h in past[:KIND_GAP] for c in h["covers"]):
            out.append(f"{where} has the brown hat again. Give them something else to wear")
    if len(scenes) == 2:
        fa, fb = (SCENES[scenes[s]["kind"]][0] for s in "ab")
        if scenes["a"]["kind"] == scenes["b"]["kind"] or fa == fb:
            out.append("covers A and B are the same sort of picture. They must be two different kinds of scene")
        elif {fa, fb} == {"person", "racing"}:
            out.append("covers A and B are a person and horses racing, the pair Jodie is tired of. Change one of them")
    return out


def clip_faults(broll: list[dict], past: list[dict]) -> list[str]:
    out, seen = [], {}
    recent = {k: h["ep"] for h in reversed(past[:WORN_GAP]) for k in h["clips"] if k in WORN}
    recent.update({k: h["ep"] for h in reversed(past[:CLIP_GAP]) for k in h["clips"]})
    for b in broll or []:
        where, kind = f"clip {b.get('target', '?')}", b.get("kind")
        out += _named(kind, b.get("prompt"), where)
        out += _empty_field(b.get("prompt"), where)
        if kind in seen:
            out.append(f"{where} is the same kind of clip as {seen[kind]} ({kind}). No two clips in an episode are the same kind")
        seen.setdefault(kind, b.get("target"))
        if kind in recent:
            out.append(f"{where} is {kind!r}, which EP{recent[kind]} used. Choose a kind that has not been on screen lately")
        if not b.get("library_from") and (seen_square := could_show_a_number(b)):
            out.append(f"{where} could come back with a number on a saddlecloth: {seen_square}. Keep the same meaning but film it "
                       "head on, from behind, from high above looking straight down, or so close on hooves, a face or silks that no saddlecloth is in "
                       "view, and say so in the prompt")
        if shows_a_barrier(b):
            out.append(f"{where} shows a starting barrier or stalls, which come out wrong. Keep the same meaning with horses already "
                       "out on the open turf, or choose another kind of scene")
        if kind in DROPPED or DROPPED_SHOWS.search(b.get("prompt") or ""):
            out.append(f"{where} is one of the ideas Jodie dropped (pebbles, board games, dog walks). Choose a scene from racing")
        if outside_racing(kind) and not str(b.get("why") or "").strip():
            out.append(f'{where} leaves the racing world, so it needs "why": one sentence saying how it clearly fits its line')
        for worn, shows in WORN_SHOWS.items():
            if worn != kind and worn in recent and re.search(shows, b.get("prompt") or "", re.I):
                out.append(f"{where} still shows {SCENES[worn][1]}, which EP{recent[worn]} used. Take that out of the picture")
    away = [str(b.get("target")) for b in broll or [] if outside_racing(b.get("kind"))]
    if len(away) > OUTSIDE_MAX:
        out.append(f"{len(away)} clips leave the racing world ({', '.join(away)}). At most {OUTSIDE_MAX} may; change the others to "
                   "horses, jockeys, strappers, trainers, stables, tracks, racegoers or form study")
    if broll and not any(SCENES.get(b.get("kind"), ("",))[0] == "racing" for b in broll):
        out.append("no clip shows horses racing. At least one does, seen a way the last few episodes did not use")
    return out


# ── the brief ─────────────────────────────────────────────────────────────────

def _free(past) -> list[str]:
    used = {k for h in past[:CLIP_GAP] for k in h["clips"]} | {k for h in past[:WORN_GAP] for k in h["clips"] if k in WORN}
    return [k for k in SCENES if k not in used and k not in DROPPED and k not in CLOTH_ON_SHOW
            and k not in NOT_OFFERED]


def _cover_line(h) -> str:
    return "; or ".join(f"{c['kind']}, {c['angle']}, {', '.join(_colour_list(c))}; {c['people']}" for c in h["covers"])


def _house() -> str:
    import broll_prompt_rules as R                                     # noqa: PLC0415
    return (
        "  - Every cover and outdoor clip: golden hour, never grey. Write '" + R.LIGHTING_OUTDOOR + "'. Green turf, never "
        "dirt or sand. Present-day Australia.\n"
        "  - " + R.REAL_PLACES + "\n"
        "  - A jockey on a horse or ready to ride: '" + R.headgear_for("one jockey") + "' (use 'her' for a woman rider).\n"
        "  - NO STARTING BARRIERS, GATES OR STALLS in a cover or a clip: they come out wrong.\n"
        "  - No readable words, letters or numerals anywhere, and plain saddlecloths. Leave out formguides, newspapers, signs, "
        "badges and name tags unless the line needs one; then its pages are turned away or far out of focus.\n"
        "  - Never more than three people in focus. Bodies, hands and legs right. No real people, no brands, no falls.\n")


def cover_brief(past, her_note: bool = False) -> str:
    kinds = "\n".join(f"      {k}: {w}" for k, (_f, w, _r) in SCENES.items() if k not in DROPPED + NOT_OFFERED)
    out = (
        "THE TWO COVER IDEAS. Jodie, 29 Dec 2026: \"The covers seem to be getting a bit samey. They're either of a couple of "
        "horses racing or of a person... Get them to be a bit more creative.\"\n"
        "  - Work out what THIS episode is about, choose a scene that says it, then make it fresh: a moment, an angle or a "
        "face we have not used. Pretty but could be on any episode is not good enough.\n"
        "  - FRESH BUT BELIEVABLE: something you could really photograph on a race day or at a stable. Nothing staged, magical or "
        "impossible. Jodie turned down birds nesting in a jockey's cap; a woman jockey in purple and orange silks laughing after a "
        "win was just right.\n"
        "  - A and B are two different KINDS of scene. Never one person and one lot of horses racing.\n"
        "  - A cover stays in the world of racing: horses, jockeys, strappers, trainers, racegoers. The kinds from "
        "pointing-at-a-newspaper down are for clips only.\n"
        "  - Vary the camera (above, ground level, side on, over the shoulder, very close, very wide) and the people (ages, "
        "men and women, a natural Australian mix). Not the brown felt hat.\n"
        "  - The big title sits LOW on the left and the logo TOP LEFT, so keep those two places calm. Whole heads, hats "
        "and helmets in the picture, and the subject across the middle, because the thumbnail is a wide crop of the same picture.\n"
        + _house() +
        "  - Beside each prompt put cover.hero_a_scene and cover.hero_b_scene: {\"kind\": one from the list below, \"angle\": "
        f"one of {', '.join(ANGLES)}; \"colours\": the two or three main colours besides sky and turf; \"people\": who, or \"nobody\"; "
        "\"where\": the real place and moment it could be photographed}}.\n")
    if past and not her_note:
        out += (f"  - THE LAST COVERS, newest first. Not the same kind as any of the first {KIND_GAP}; not the same angle and "
                f"colours as either of the first {LOOK_GAP}:\n"
                + "".join(f"      EP{h['ep']}: {_cover_line(h)}\n" for h in past if h["covers"]))
    return out + "  - THE KINDS OF SCENE:\n" + kinds + "\n\n"


def clip_brief(past) -> str:
    free = _free(past)
    return (
        "THE B-ROLL IDEAS. Each broll entry carries \"kind\", one of the kinds of scene listed for the covers.\n"
        "  - NO TWO CLIPS IN THE EPISODE ARE THE SAME KIND, and every clip still matches the line it plays under. Match the "
        "meaning of the line, not just a word in it.\n"
        "  - NO CLIP MAY SHOW A SADDLECLOTH SQUARE ON. Computer-made clips keep putting numbers and made-up letters on them, and "
        "remaking them costs money. So film horses with riders or saddles head on (\"galloping straight at the camera\"), from behind, "
        "from high above looking STRAIGHT DOWN, or so close that only hooves, a face or silks fill the frame, and add \"no saddlecloth in view\" where that "
        "is true. Never side on, in profile or three-quarter. Horses with no saddle (led, washed, grazing, at the farrier) are safe "
        "from any side. The view still has to match the line being spoken.\n"
        "  - NO STARTING BARRIERS, GATES OR STALLS in a clip: they come out wrong. Show the horses already out on the open turf.\n"
        "  - RUNNING HORSES REALLY MOVE FORWARD. Say so in the prompt: the ground streams under them and every stride brings them "
        "clearly closer, or carries them clearly further on.\n"
        "  - CLIPS STAY IN THE RACING WORLD: horses, jockeys, strappers, trainers, stables, tracks, racegoers, form study.\n"
        "  - Not used lately, so free to choose: " + ", ".join(k for k in free if not outside_racing(k)) + ".\n"
        "  - AT MOST ONE clip in the film may leave the racing world, and only if it clearly fits the line being spoken; none is "
        "better than a weak one. It carries \"why\", one sentence on how it fits. No pebbles, board games or dog walks. Free for "
        "that one: " + ", ".join(k for k in free if outside_racing(k)) + ".\n"
        "  - At least one clip is horses racing, seen a way the last few episodes did not use.\n" + _house() + "\n")


def brief(ep, pp) -> str:
    if not applies(ep):
        return ""
    past = history(pp, int(ep["ep_number"]))
    return cover_brief(past) + clip_brief(past)


def faults(ep, epj: dict, pp) -> list[str]:
    if not applies(ep):
        return []
    past = history(pp, int(ep["ep_number"]))
    return cover_faults(epj.get("cover") or {}, past) + clip_faults(epj.get("broll"), past)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(brief({"ep_number": int(sys.argv[1])}, Path(r"G:\My Drive\PP Videos")))
