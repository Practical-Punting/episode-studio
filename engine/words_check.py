#!/usr/bin/env python3
"""words_check.py — readable words and numbers in a cover picture or a b-roll clip, caught by looking.

Jodie, 29 Dec 2026 (ruling A43): on EP72 "FORMGUIDE" on the cover and a "0" on a saddlecloth both got
through. Every picture and clip made for a single-presenter horse episode from EP73 is looked at,
full size, by a reader who sees nothing but the pictures.

    look({"cover A": path, "broll-x": path.mp4})  ->  {"cover A": ["FORMGUIDE on the page she holds"], ...}

ONLY WHAT A VIEWER WOULD NOTICE STOPS ANYTHING (Jodie, 29 Dec 2026, ruling A45). A big number on a
saddlecloth counts; tiny marks on breeches, girths, collars or helmets do not. The small ones are written
down (`Found.small`) and nothing waits for them. `Found.seeds` says where each marked saddlecloth is, so
cloth_clean can paint it out before a remake is paid for. Clips also get a second look, at a picture every
0.4 seconds, for things that appear from nowhere (A45: EP74's farrier grew a second file at 2.6 seconds).

An empty list is a pass. A look that did not answer for every picture RAISES card_review.ReviewStopped:
a check that could not run is never a pass. `Record` remembers what each file (by its contents) was
found to have, so nothing is looked at twice.

    python -X utf8 engine/words_check.py <picture or clip> [...]
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import card_review

FRAMES = 5                       # of each clip, spread from start to end
BATCH = 2                        # clips or covers to a reader: few enough to study each one
READERS = 3
TIMEOUT_S = 900
WIDE = 1920                      # a 720p frame is enlarged, so a small number is big enough to see

PROMPT = (
    "You are checking photographs and frames of film before they are used in a horse racing video. The rule: "
    "no viewer may be able to READ anything in them. If something readable gets past you it goes in the film.\n\n"
    "LOOK at every one of these pictures in this folder, one at a time: {names}\n\n"
    "Search each one slowly: every saddlecloth, every page, formguide, newspaper, magazine and notebook, every "
    "shirt, cap, badge, ribbon and name tag, the riders' silks, breeches and boots, rails, posts, barrier stalls, "
    "signs, boards, buildings and vehicles.\n"
    "REPORT any word, letter or numeral a viewer could make out, however small, and any numeral on a saddlecloth "
    "even if it is soft or partly hidden. Also report a mark that would be taken for a letter or numeral, such as a "
    "ring that reads as a 0.\n"
    "NONSENSE WRITING COUNTS. These pictures are computer-made, so lettering is often gibberish. A name, logo or "
    "badge on a shirt, writing down a rider's breeches, or a headline or other large print on a page is a fault "
    "whenever the separate letter shapes can be seen, whether or not they spell anything. Put what it looks like, "
    "or \"made-up lettering\".\n"
    "IT HAS TO BE NOTICEABLE. A made-up mark counts only if somebody watching at normal size could see it as "
    "writing without searching for it. So leave out gibberish on things in the background, such as the spines of "
    "books on a shelf, and leftover specks and scraps of print. A real word, or a numeral on a saddlecloth, "
    "counts wherever it is.\n"
    "DO NOT report: the small body text of a page, when it is only grey lines or texture; plain stripes, "
    "spots, stars, checks or trim; stitching, creases, shadows or mud. Do not guess at what might be there. "
    "Report only what you can really see.\n\n"
    "WRITE words.json: a JSON list with one object per picture, in the order given:\n"
    '  {{"picture": "a-01.png", "shows": "one plain sentence saying what is in it", "readable": [{{"text": "exactly '
    'what it reads", "where": "a few plain words saying where, such as: on the grey horse\'s saddlecloth", '
    '"on_a_saddlecloth": true or false, "notice": true or false, "box": [left, top, right, bottom]}}]}}  '
    "(readable is an empty list when there is nothing)\n"
    "notice: would somebody watching the film ONCE, at normal speed, on a phone or a television, see it? A number or "
    "big mark on a saddlecloth: true. A headline, a sign or a name in large print: true. Tiny marks on breeches, boots, "
    "girths, straps, collars, sleeves, caps or helmets: false.\n"
    "box: only when on_a_saddlecloth is true. The WHOLE SADDLECLOTH it is on, not just the mark, as fractions of the "
    "picture's width and height from 0 to 1. Measure it carefully.")

SMUDGE = (
    "\n\nONE MORE THING TO LOOK FOR. The saddlecloths in this clip have been retouched to make them plain. If a "
    "retouched cloth has a smear, a blurred or blotchy patch, a ragged edge, paint outside the cloth, or part of a number "
    "left, and somebody watching once at normal speed would notice it, report that in the same way, with text \"smudge\". "
    "Ordinary folds, shine and shadow are not smudges.")

OBJECT_PROMPT = (
    "You are checking short clips of film before they are used in a horse racing video. They were made by a computer, "
    "and it sometimes makes a thing appear from nowhere, vanish, split into two or turn into something else.\n\n"
    "This folder has pictures taken from {count} clip(s), about {gap} seconds apart and in order. The letter is the clip, "
    "the number is the order: {names}\n\n"
    "LOOK at every picture, one at a time and in order. For each one write down the things that are held, worn, carried or "
    "lying about (tools, papers, bags, cups, ropes, hats, and how many of each), how many people and how many horses, and "
    "which hand holds what. Then go through each clip's list from start to end.\n"
    "REPORT a thing that is there in one picture and was not there before, or is gone, or has doubled, or has become "
    "something else, when NOTHING in the film explains it, and somebody watching once at normal speed would notice.\n"
    "DO NOT report: anything that comes in from the edge of the picture or goes out of it; anything uncovered or hidden by "
    "movement, or by the camera moving; blur; light and shadow; small changes in a crowd, in grass or far away; or a cut to "
    "a different view. If you are not sure it was not simply hidden, it is not a fault.\n\n"
    "THEN ANSWER ONE MORE QUESTION FOR EVERY CLIP, in \"running\": do its galloping horses get anywhere? Compare the first "
    "picture with the last: how tall is each horse, and is it still beside the same rails, posts, gates, trees or marks on the grass?\n"
    "  \"none\": no horse gallops in it.\n"
    "  \"moving\": they clearly grow or shrink, cross the picture, leave things behind, or the ground slides past because the camera "
    "travels with them. Horses far off that come straight at the camera grow slowly: that is moving.\n"
    "  \"on the spot\": their legs gallop for seconds, but they are still right beside the thing they started from.\n"
    "Also report a gate or door that opens and then shuts again by itself.\n\n"
    "WRITE objects.json: a JSON list with one object per clip, in order:\n"
    '  {{"clip": "a", "things": ["what you wrote down for each picture, one line a picture, in order"], "odd": [{{"what": '
    '"a few plain words, such as: a second file appears on the ground", "picture": "the first picture it is wrong in"}}], "running": "none, moving or on the spot"}}  '
    "(odd is an empty list when there is nothing)")
EVERY_S = 0.4
OBJECT_WIDE = 1280

# Tiny marks here never stop a build, whatever a reader says of them, unless it says a viewer would notice.
GEAR = re.compile(r"\b(?:breeches|jodhpurs|trousers|thigh|leg|boots?|girth|straps?|breastplate|bridle|reins?|collar|sleeve|cuff|"
                  r"helmet|skull ?cap|cap|goggles|stirrup|saddle pad|saddle)\b", re.I)


class Found(list):
    """What a viewer would notice. `small`: what was seen that they would not. `seeds`: where each
    marked saddlecloth is, for cloth_clean. `cloth_only`: every finding is on a saddlecloth."""

    def __init__(self, items=(), small=(), seeds=(), cloth_only=False):
        super().__init__(items)
        self.small, self.seeds, self.cloth_only = list(small), list(seeds), cloth_only


def noticeable(r: dict) -> bool:
    """Said to be noticeable, or not said at all: an answer with that left out is never a free pass,
    except for a mark on the riding gear."""
    if r.get("on_a_saddlecloth") is True:
        return r.get("notice") is not False
    if isinstance(r.get("notice"), bool):
        return r["notice"]
    return not GEAR.search(str(r.get("where") or ""))


def _box(r) -> list[float] | None:
    b = r.get("box")
    if not (isinstance(b, list) and len(b) == 4 and all(isinstance(x, (int, float)) for x in b)):
        return None
    x0, y0, x1, y1 = (min(1.0, max(0.0, float(x))) for x in b)
    return [x0, y0, x1, y1] if x1 - x0 > .01 and y1 - y0 > .01 else None


def _length(src: Path) -> float:
    got = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                         capture_output=True, text=True, timeout=60)
    try:
        return float(got.stdout.strip())
    except ValueError:
        raise card_review.ReviewStopped(f"{src.name} would not open") from None


def frames(src: Path, place: Path, tag: str) -> list[str]:
    """The pictures a reader is given for one file: a still as it is, or frames across a clip."""
    if src.suffix.lower() != ".mp4":
        shutil.copyfile(src, place / f"{tag}-01.png")
        return [f"{tag}-01.png"]
    length, names = _length(src), []
    for i in range(FRAMES):
        name = f"{tag}-{i + 1:02d}.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{length * (i + 0.5) / FRAMES:.2f}", "-i", str(src),
                        "-frames:v", "1", "-vf", f"scale={WIDE}:-2:flags=lanczos", str(place / name)],
                       capture_output=True, timeout=120)
        if not (place / name).is_file():
            raise card_review.ReviewStopped(f"a frame of {src.name} could not be read")
        names.append(name)
    return names


def _one_reader(items: list[tuple[str, Path]], run, painted=False) -> dict[str, Found]:
    place = card_review._workdir("words")
    of, names = {}, []
    for n, (key, src) in enumerate(items):
        for name in frames(Path(src), place, "abcdefgh"[n]):
            of[name] = key
            names.append(name)
    got = run(place, PROMPT.format(names=", ".join(names)) + (SMUDGE if painted else ""), "words.json",
              "a look for readable words and numbers", TIMEOUT_S)
    if (not isinstance(got, list) or [g.get("picture") for g in got if isinstance(g, dict)] != names
            or not all(isinstance(g.get("readable"), list) and len(str(g.get("shows") or "").split()) >= 3 for g in got)):
        raise card_review.ReviewStopped("the look for words did not come back with an answer for every picture")
    out = {key: Found(cloth_only=True) for key, _ in items}
    for g in got:
        found = out[of[g["picture"]]]
        for r in g["readable"]:
            text = str(r.get("text") or "").strip() if isinstance(r, dict) else ""
            if not text:
                raise card_review.ReviewStopped("the look for words came back with an unclear answer")
            says = f"“{text}” {str(r.get('where') or '').strip()}".strip()
            into = found if noticeable(r) else found.small
            if says not in into:
                into.append(says)
            if not noticeable(r):
                continue
            box = _box(r)
            if r.get("on_a_saddlecloth") is True and box:
                at = (int(g["picture"][2:4]) - .5) / FRAMES
                found.seeds.append([round(at, 3), box])
            else:
                found.cloth_only = False
    shutil.rmtree(place, ignore_errors=True)
    return out


def _object_reader(items: list[tuple[str, Path]], run) -> dict[str, list[str]]:
    """{clip: what appears from nowhere in it}, from a picture every EVERY_S seconds."""
    place = card_review._workdir("things")
    names, when, tags = [], {}, {}
    for n, (key, src) in enumerate(items):
        tag, src = "abcdefgh"[n], Path(src)
        tags[tag] = key
        length = _length(src)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vf", f"fps=1/{EVERY_S}:round=down,scale={OBJECT_WIDE}:-2",
                        "-start_number", "1", str(place / f"{tag}-%02d.png")], capture_output=True, timeout=180)
        got = sorted(p.name for p in place.glob(f"{tag}-*.png"))
        if len(got) < max(2, int(length / EVERY_S) - 1):
            raise card_review.ReviewStopped(f"{src.name} would not open")
        when.update({name: i * EVERY_S for i, name in enumerate(got)})
        names += got
    got = run(place, OBJECT_PROMPT.format(count=len(items), gap=EVERY_S, names=", ".join(names)), "objects.json",
              "a look for things that appear from nowhere", TIMEOUT_S)
    if not isinstance(got, list) or [g.get("clip") for g in got if isinstance(g, dict)] != list(tags) \
            or not all(isinstance(g.get("odd"), list) and isinstance(g.get("things"), list)
                       and len(g["things"]) >= sum(n.startswith(g["clip"]) for n in names) for g in got):
        raise card_review.ReviewStopped("the look for things that appear did not come back with an answer for every picture")
    out = {key: [] for key, _ in items}
    for g in got:
        if str(g.get("running") or "").strip().lower().startswith("on the spot"):
            out[tags[g["clip"]]].append("the horses run on the spot and don't move forward")
        for o in g["odd"]:
            what = str(o.get("what") or "").strip() if isinstance(o, dict) else ""
            if not what:
                raise card_review.ReviewStopped("the look for things that appear came back with an unclear answer")
            at = when.get(str(o.get("picture") or ""))
            out[tags[g["clip"]]].append(what + (f", about {at:.1f} seconds in" if at is not None else ""))
    shutil.rmtree(place, ignore_errors=True)
    return out


def look(items: dict[str, Path], run=None, painted=False) -> dict[str, Found]:
    run = run or card_review._commission
    todo = list(items.items())
    clips = [(k, p) for k, p in todo if Path(p).suffix.lower() == ".mp4"]
    with ThreadPoolExecutor(READERS) as pool:
        words = [pool.submit(_one_reader, todo[i:i + BATCH], run, painted) for i in range(0, len(todo), BATCH)]
        # A painted clip had this look before it was painted, and paint adds no object.
        things = [] if painted else [pool.submit(_object_reader, clips[i:i + BATCH], run) for i in range(0, len(clips), BATCH)]
        out: dict[str, Found] = {}
        for w in words:
            out.update(w.result())
        for t in things:
            for k, odd in t.result().items():
                if odd:
                    out[k].extend(odd)
                    out[k].cloth_only = False
    return out


class Record:
    """docs/picture-check.json: what each file was found to have, by its contents, so a restart or a
    cleared flag never pays for the same look again and never forgets one that failed."""

    def __init__(self, d: Path):
        self.path = Path(d) / "docs/picture-check.json"
        self.book = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}

    @staticmethod
    def _key(src: Path) -> str:
        return hashlib.sha256(Path(src).read_bytes()).hexdigest()[:16]

    def check(self, items: dict[str, Path], run=None) -> dict[str, list[str]]:
        """{name: findings} for the files that have something readable. Looks only at new ones."""
        keys = {n: self._key(p) for n, p in items.items()}
        new = {n: p for n, p in items.items()
               if not {"readable", "accepted"} & set(self.book.get(keys[n], {}))}
        if new:
            for n, found in look(new, run).items():
                self._put(keys[n], items[n], found)
            self._save()
        return {n: self.book[k]["readable"] for n, k in keys.items()
                if self.book[k].get("readable") and not self.book[k].get("accepted")}

    def _put(self, key: str, src: Path, found) -> None:
        self.book[key] = {"file": Path(src).name, "readable": list(found)}
        for what in ("small", "seeds"):
            if getattr(found, what, None):
                self.book[key][what] = getattr(found, what)
        if found and getattr(found, "cloth_only", False):
            self.book[key]["cloth_only"] = True

    def paintable(self, src: Path) -> list:
        """Where to paint, when every fault in this file is a number on a saddlecloth. Else []."""
        b = self.book.get(self._key(src), {})
        return b.get("seeds", []) if b.get("cloth_only") else []

    def check_painted(self, src: Path, run=None) -> list[str]:
        """A fresh look at a clip that was painted, for a smudge as well as for a number."""
        found = look({"painted": Path(src)}, run, painted=True)["painted"]
        self._put(self._key(src), src, found)
        self._save()
        return found

    def accept(self, src: Path, who: str) -> None:
        """A person has looked at this very file and is happy with it: no check stops on it or remakes
        it again. What was found stays written down. A changed file is a new file."""
        self.book.setdefault(self._key(src), {"file": Path(src).name})["accepted"] = who
        self._save()

    def mark(self, src: Path, what: str) -> None:
        self.book[self._key(src)][what] = True
        self._save()

    def marked(self, src: Path, what: str) -> bool:
        return bool(self.book.get(self._key(src), {}).get(what))

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.book, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".claude/skills/pp-episode-production/scripts"))
    import pp_paths
    pp_paths.ensure_path()
    found = look({p: Path(p) for p in sys.argv[1:]})
    for p, f in found.items():
        print(f"{'STOP ' if f else 'clean'} {Path(p).name}" + "".join(f"\n        {x}" for x in f)
              + "".join(f"\n        (too small to matter) {x}" for x in f.small) + (f"\n        cloths: {f.seeds}" if f.seeds else ""))
    sys.exit(1 if any(found.values()) else 0)
