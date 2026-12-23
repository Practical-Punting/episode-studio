#!/usr/bin/env python3
"""twoway_pairs.py — the ONE home of who wrote a two-way and who reads it.

    python engine/twoway_pairs.py          check twoway_pairs.json and list every pair

The settings live in `engine/twoway_pairs.json` (beside this file). Two kinds of fact, kept
apart on purpose (docs/PLAN-twoway-writer-pairs.md, approved by Jodie 23 Dec 2026):

  WRITERS — who wrote the words. Changes with every series. One entry per pair, keyed by the
            initials the ARTICLE labels them with ("BB:", "DJ:").
  READERS — Gordon and Steve: HeyGen template, side, host, rail column. The same for every pair.

An episode's `docs/episode.json -> speakers` block is built from these, host first, in exactly
the shape every two-way tool already reads (name, role, reader, template, side, host) — so
EP49–EP59's blocks, written from the old hard-coded table, are what the Fundamentals entry
builds, byte for byte.

🔴 NOTHING HERE GUESSES. A pair is found only when BOTH initials AND both names match an entry;
an unknown pair is None and the caller stops with a plain question. A value nobody has decided
(a chip role, Hugh's close) is null in the file and is reported by `undecided()`, never filled.
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
import os  # noqa: E402
PAIRS_FILE = pathlib.Path(os.environ.get("PP_TWOWAY_PAIRS_FILE") or HERE / "twoway_pairs.json")
"""The settings file. `PP_TWOWAY_PAIRS_FILE` points a TEST (and every tool the runner starts for
it — they inherit the environment) at a scratch copy, so a test that approves words in a sandbox
can never write a decision into the real file."""
SPEAKER_KEYS = ("name", "role", "reader", "template", "side", "host")


class PairsError(Exception):
    """twoway_pairs.json is malformed — said in plain words, naming the entry."""


def load(path: pathlib.Path | None = None) -> dict:
    f = pathlib.Path(path) if path else PAIRS_FILE
    try:
        cfg = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PairsError(f"could not read {f}: {e}") from e
    validate(cfg)
    return cfg


def validate(cfg: dict) -> None:
    readers = cfg.get("readers") or {}
    if not readers:
        raise PairsError("twoway_pairs.json names no readers.")
    hosts = [r for r, v in readers.items() if v.get("host") is True]
    if len(hosts) != 1:
        raise PairsError(f"exactly one reader must be the host; the file has {hosts or 'none'}.")
    for r, v in readers.items():
        for k in ("template", "template_name", "side", "rail_column", "asset_key"):
            if not isinstance(v.get(k), str) or not v.get(k):
                raise PairsError(f"reader {r} has no {k}.")
    for k in ("side", "rail_column", "asset_key"):
        vals = [v[k] for v in readers.values()]
        if len(set(vals)) != len(vals):
            raise PairsError(f"two readers share one {k} ({vals}); each is his own.")
    seen_ids, seen_sets = set(), {}
    for p in cfg.get("pairs") or []:
        pid = p.get("id")
        if not pid or pid in seen_ids:
            raise PairsError(f"every pair needs its own id; {pid!r} is missing or used twice.")
        seen_ids.add(pid)
        w = p.get("writers") or {}
        if len(w) != 2:
            raise PairsError(f"pair {pid} names {len(w)} writers; a two-way has exactly two.")
        for code, v in w.items():
            if not code or not code.strip() or code != code.strip():
                raise PairsError(f"pair {pid} has a writer with blank or padded initials {code!r}.")
            if not isinstance(v.get("name"), str) or not v["name"].strip():
                raise PairsError(f"pair {pid}: writer {code} has no name.")
            if v.get("reader") not in readers:
                raise PairsError(f"pair {pid}: writer {code} is read by {v.get('reader')!r}, "
                                 f"who is not one of the readers {sorted(readers)}.")
            if v.get("role") is not None and (not isinstance(v["role"], str) or not v["role"].strip()):
                raise PairsError(f"pair {pid}: writer {code}'s role is blank — null if undecided.")
        if sorted(v["reader"] for v in w.values()) != sorted(readers):
            raise PairsError(f"pair {pid}: each reader must read exactly one writer "
                             f"(has {[v['reader'] for v in w.values()]}).")
        if p.get("close") is not None and not p.get("close_approved"):
            raise PairsError(f"pair {pid} has a close with no approval recorded. A close is a "
                             "person's to approve: record who approved it and when, or leave "
                             "it null.")
        if "roles_approved" in p and (not isinstance(p["roles_approved"], str)
                                      or not p["roles_approved"].strip()):
            raise PairsError(f"pair {pid}: roles_approved is blank — say who approved the chip "
                             "lines and when, or leave the key out.")
        key = frozenset((c, v["name"].casefold()) for c, v in w.items())
        if key in seen_sets:
            raise PairsError(f"pairs {seen_sets[key]} and {pid} are the same two writers.")
        seen_sets[key] = pid


def find(found: dict[str, str], cfg: dict | None = None) -> dict | None:
    """The pair whose initials AND names are exactly `found` ({code: name}, as the splitter
    derives it). Names compare case-blind and trimmed; initials exactly. None if no entry."""
    cfg = cfg or load()
    want = {c: (n or "").strip().casefold() for c, n in found.items()}
    for p in cfg.get("pairs") or []:
        have = {c: v["name"].strip().casefold() for c, v in p["writers"].items()}
        if have == want:
            return p
    return None


def by_codes(codes, cfg: dict | None = None) -> list[dict]:
    """Every pair whose initials are exactly these — used only to say what IS known."""
    cfg = cfg or load()
    return [p for p in cfg.get("pairs") or [] if set(p["writers"]) == set(codes)]


def reader(name: str, cfg: dict | None = None) -> dict:
    cfg = cfg or load()
    return cfg["readers"][name]


def speakers_block(pair: dict, cfg: dict | None = None) -> dict:
    """episode.json `speakers`: host first, keys in the order every episode since EP49 has them."""
    cfg = cfg or load()
    rows = []
    for code, w in pair["writers"].items():
        r = cfg["readers"][w["reader"]]
        rows.append((not r["host"], code, {"name": w["name"], "role": w.get("role"),
                                           "reader": w["reader"], "template": r["template"],
                                           "side": r["side"], "host": r["host"]}))
    return {code: s for _h, code, s in sorted(rows, key=lambda t: t[0])}


def asset_keys(speakers: dict, cfg: dict | None = None) -> dict[str, str]:
    """{episode writer code: the READER's asset key} — e.g. {"DJ": "BB", "TO": "BM"}.

    Gordon's and Steve's measured eye lines and grades (layout.json), their reaction clips
    and their e-book colour are filed under these keys. For the Fundamentals pair the map
    is {"BB": "BB", "BM": "BM"} — nothing moves. The ONE translation; every reader of a
    reader-keyed asset goes through it."""
    cfg = cfg or load()
    return {c: cfg["readers"][s["reader"]]["asset_key"] for c, s in speakers.items()}


def rekey(obj, keymap: dict[str, str]):
    """A copy of `obj` with every dict whose keys are EXACTLY the asset keys renamed to the
    episode's codes, and every string value that IS an asset key under a "speaker" key
    renamed too. DERIVED from the data, not a list of sections: a new per-reader section in
    layout.json is covered the day it is added. Identity for the Fundamentals pair."""
    inv = {a: c for c, a in keymap.items()}
    if isinstance(obj, dict):
        if obj and set(obj) == set(inv):
            return {inv[k]: rekey(v, keymap) for k, v in obj.items()}
        return {k: (inv.get(v, v) if k == "speaker" and isinstance(v, str) else rekey(v, keymap))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [rekey(v, keymap) for v in obj]
    return obj


def codes(speakers: dict) -> list[str]:
    """The episode's two codes, HOST (Gordon) FIRST. Order otherwise as written."""
    return sorted(speakers, key=lambda c: not speakers[c].get("host"))


def host(speakers: dict) -> str:
    return codes(speakers)[0]


def guest(speakers: dict) -> str:
    return codes(speakers)[1]


def undecided(pair: dict) -> list[str]:
    """What a person still has to decide for this pair, in plain words. [] when settled."""
    out = []
    for code, w in pair["writers"].items():
        if not w.get("role"):
            out.append(f"the line under {w['reader']}'s name on the chip, for {w['name']}")
    if not pair.get("close"):
        names = " and ".join(w["name"] for w in pair["writers"].values())
        out.append(f"the closing line for {names} (a person's to approve)")
    return out


def record_decisions(pair_id: str, close: str, roles: dict[str, str], approver: str,
                     path: pathlib.Path | None = None) -> dict:
    """Write what a person DECIDED — the close and the chip lines — into the settings file,
    with who approved them and when. Called by the runner only after Jodie's click on the board
    (twoway_words, her ruling of 23 Dec 2026), never before.

    🔒 IT NEVER OVERWRITES A DIFFERENT DECISION. A value already decided for this pair (by an
    earlier episode, or by Hugh) that differs from the one now approved is refused in plain
    words: two approvals disagreeing is a question for a person, not something to settle by
    whichever ran last. The same value again is a no-op. Written temp-then-rename and re-read."""
    f = pathlib.Path(path) if path else PAIRS_FILE
    cfg = load(f)
    p = next((x for x in cfg["pairs"] if x["id"] == pair_id), None)
    if p is None:
        raise PairsError(f"no pair {pair_id!r} in {f.name}.")
    clash = []
    if p.get("close") and p["close"] != close:
        clash.append(f"the close is already {p['close']!r} (approved by {p.get('close_approved')})")
    for code, role in roles.items():
        have = p["writers"][code].get("role")
        if have and have != role:
            clash.append(f"{p['writers'][code]['name']}'s chip line is already {have!r}")
    if clash:
        raise PairsError(f"pair {pair_id}: " + "; ".join(clash) + f" — and the episode now "
                         "approved says otherwise. Nothing was written; which one stands is a "
                         "person's call.")
    changed = False
    if not p.get("close"):
        p["close"], p["close_approved"] = close, approver
        changed = True
    new_roles = [c for c, r in roles.items() if not p["writers"][c].get("role")]
    for c in new_roles:
        p["writers"][c]["role"] = roles[c]
    if new_roles:
        p["roles_approved"] = approver
        changed = True
    validate(cfg)
    if changed:
        body = json.dumps(cfg, indent=1, ensure_ascii=False) + "\n"
        tmp = f.with_suffix(f.suffix + ".tmp")
        tmp.write_text(body, encoding="utf-8", newline="\n")
        os.replace(tmp, f)
        if f.read_text(encoding="utf-8") != body:
            raise PairsError(f"{f.name} did not read back as written.")
    return p


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cfg = load()
    print(f"{PAIRS_FILE}: OK — readers {', '.join(cfg['readers'])}")
    for p in cfg["pairs"]:
        who = "; ".join(f"{c} = {w['name']} (read by {w['reader']})" for c, w in p["writers"].items())
        todo = undecided(p)
        print(f"  {p['id']}: {who}" + (f"\n      still to decide: {'; '.join(todo)}" if todo else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
