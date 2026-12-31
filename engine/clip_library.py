#!/usr/bin/env python3
"""clip_library.py — clean, bright clips that were made and never used, kept for a later episode.

Jodie, 29 Dec 2026 (ruling A43): "Save clean, bright, unused clips to the clip library as they are
made." The clips are media, so they live on the Drive: PP Videos/Clip-Library/, each a copy, with
library.json saying what each one shows. The ones already used in an episode stay where they are and
are listed in docs/broll-registry.md.

A clip gets in only when it has been looked at for readable words and numbers (words_check) and, with
horses under the sky, has a clear golden or blue one (sky_check). `spare` gives back one that shows the same
kind of scene (scene_variety.SCENES) and has never been used.

    python -X utf8 engine/clip_library.py            what is in it
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

FOLDER = "Clip-Library"


def _book(pp: Path) -> Path:
    return Path(pp) / FOLDER / "library.json"


def entries(pp: Path) -> list[dict]:
    p = _book(pp)
    return json.loads(p.read_text(encoding="utf-8"))["clips"] if p.is_file() else []


def _save(pp: Path, clips: list[dict]) -> None:
    p = _book(pp)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"clips": clips}, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def add(pp: Path, src: Path, ep_number: int, kind: str, prompt: str) -> bool:
    """Copy one in. False when it is there already."""
    clips, name = entries(pp), f"EP{ep_number}-{Path(src).name}"
    if any(c["file"] == name for c in clips):
        return False
    dest = _book(pp).parent / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    if dest.stat().st_size != Path(src).stat().st_size:
        raise OSError(f"{name} did not copy whole")
    clips.append({"file": name, "kind": kind, "prompt": prompt, "from": ep_number, "used_in": None})
    _save(pp, clips)
    return True


def spare(pp: Path, kind: str) -> dict | None:
    """A never-used clip of this kind of scene, or None."""
    return next((c for c in entries(pp) if kind and c["kind"] == kind and c["used_in"] is None
                 and (_book(pp).parent / c["file"]).is_file()), None)


def take(pp: Path, entry: dict, ep_number: int, dest: Path) -> None:
    clips = entries(pp)
    shutil.copyfile(_book(pp).parent / entry["file"], dest)
    for c in clips:
        if c["file"] == entry["file"]:
            c["used_in"] = ep_number
    _save(pp, clips)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for c in entries(Path(r"G:\My Drive\PP Videos")) or [{"file": "empty", "kind": "", "used_in": None}]:
        print(f"{c['file']}  {c['kind']}  " + (f"used in EP{c['used_in']}" if c["used_in"] else ""))
