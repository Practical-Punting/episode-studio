#!/usr/bin/env python3
"""words_check.py — readable words and numbers in a cover picture or a b-roll clip, caught by looking.

Jodie, 29 Dec 2026 (ruling A43): on EP72 "FORMGUIDE" on the cover and a "0" on a saddlecloth both got
through. Every picture and clip made for a single-presenter horse episode from EP73 is looked at,
full size, by a reader who sees nothing but the pictures.

    look({"cover A": path, "broll-x": path.mp4})  ->  {"cover A": ["FORMGUIDE on the page she holds"], ...}

An empty list is a pass. A look that did not answer for every picture RAISES card_review.ReviewStopped:
a check that could not run is never a pass. `Record` remembers what each file (by its contents) was
found to have, so nothing is looked at twice.

    python -X utf8 engine/words_check.py <picture or clip> [...]
"""
from __future__ import annotations

import hashlib
import json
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
    'what it reads", "where": "a few plain words saying where, such as: on the grey horse\'s saddlecloth"}}]}}  '
    "(readable is an empty list when there is nothing)")


def frames(src: Path, place: Path, tag: str) -> list[str]:
    """The pictures a reader is given for one file: a still as it is, or frames across a clip."""
    if src.suffix.lower() != ".mp4":
        shutil.copyfile(src, place / f"{tag}-01.png")
        return [f"{tag}-01.png"]
    got = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                         capture_output=True, text=True, timeout=60)
    try:
        length = float(got.stdout.strip())
    except ValueError:
        raise card_review.ReviewStopped(f"{src.name} would not open") from None
    names = []
    for i in range(FRAMES):
        name = f"{tag}-{i + 1:02d}.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{length * (i + 0.5) / FRAMES:.2f}", "-i", str(src),
                        "-frames:v", "1", "-vf", f"scale={WIDE}:-2:flags=lanczos", str(place / name)],
                       capture_output=True, timeout=120)
        if not (place / name).is_file():
            raise card_review.ReviewStopped(f"a frame of {src.name} could not be read")
        names.append(name)
    return names


def _one_reader(items: list[tuple[str, Path]], run) -> dict[str, list[str]]:
    place = card_review._workdir("words")
    of, names = {}, []
    for n, (key, src) in enumerate(items):
        for name in frames(Path(src), place, "abcdefgh"[n]):
            of[name] = key
            names.append(name)
    got = run(place, PROMPT.format(names=", ".join(names)), "words.json",
              "a look for readable words and numbers", TIMEOUT_S)
    if (not isinstance(got, list) or [g.get("picture") for g in got if isinstance(g, dict)] != names
            or not all(isinstance(g.get("readable"), list) and len(str(g.get("shows") or "").split()) >= 3 for g in got)):
        raise card_review.ReviewStopped("the look for words did not come back with an answer for every picture")
    out: dict[str, list[str]] = {key: [] for key, _ in items}
    for g in got:
        for r in g["readable"]:
            text = str(r.get("text") or "").strip() if isinstance(r, dict) else ""
            if not text:
                raise card_review.ReviewStopped("the look for words came back with an unclear answer")
            says = f"“{text}” {str(r.get('where') or '').strip()}".strip()
            if says not in out[of[g["picture"]]]:
                out[of[g["picture"]]].append(says)
    shutil.rmtree(place, ignore_errors=True)
    return out


def look(items: dict[str, Path], run=None) -> dict[str, list[str]]:
    run = run or card_review._commission
    todo = list(items.items())
    lots = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    out: dict[str, list[str]] = {}
    with ThreadPoolExecutor(READERS) as pool:
        for got in pool.map(lambda lot: _one_reader(lot, run), lots):
            out.update(got)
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
                self.book[keys[n]] = {"file": Path(items[n]).name, "readable": found}
            self._save()
        return {n: self.book[k]["readable"] for n, k in keys.items()
                if self.book[k].get("readable") and not self.book[k].get("accepted")}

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
        print(f"{'STOP ' if f else 'clean'} {Path(p).name}" + "".join(f"\n        {x}" for x in f))
    sys.exit(1 if any(found.values()) else 0)
