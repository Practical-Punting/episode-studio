#!/usr/bin/env python3
"""script_review.py — the check that stands where Jodie's read of the script used to.

    python -X utf8 engine/script_review.py exact  <folder>     # the exact half, free
    python -X utf8 engine/script_review.py review <folder>     # both halves, once, no fixing

    <folder> holds script.txt, article.md and ep.json (ep_number, title, hook, byline, script_notes)

WHY (Jodie, 28 Dec 2026, ruling A35): from EP72, single presenter, she no longer reads the
script before it is recorded. Her first check is listening to Gordon. So this must be a real
check, never a rubber stamp.

HOW IT IS KEPT HONEST
  * Python does everything that can be done exactly: figures, the hook, the "Leave out" notes,
    names, the standing lines, repeats, symbols.
  * Python also lines the script up against the article, sentence by sentence, and lists every
    place the two are not word for word the same. A fresh headless session, which did not write
    the script, must answer EVERY one of them by its number. An answer missing is a check that
    did not happen, not a pass.
  * It must show the working of every sum, and Python does the sum again.
  * A crash, a timeout or a missing answer is never a pass (ReviewStopped).

When it fails, a separate session fixes the script and a fresh check looks at the result, up to
MAX_TRIES times. A pass is tied to the exact words, the hook, the notes and the article: change
any of them and it is no longer a pass (`key`).
"""
from __future__ import annotations

import ast
import datetime as dt
import difflib
import hashlib
import json
import operator
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / ".claude/skills/pp-episode-production/scripts"
for _p in (str(HERE), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from auto_start import applies, fingerprint, sha          # noqa: E402,F401   one definition
import card_review                # noqa: E402   the one sealed headless commission
import commission as com          # noqa: E402
import episode_rulings as er      # noqa: E402
import script_fidelity as sf      # noqa: E402

MAX_TRIES = 3
TIMEOUT_S = 1200
LOG = "docs/script-review"
CHECKED = "checked automatically"          # never "approved": that word is Jodie's

SAFETY_LINE = "never bet more than you can afford to lose"
NEVER_NAMED = ("Mark Merrick", "Joan Smyth", "Mark Cramer")
# TAB is not here: it is the tote, and "TAB number" is how a horse is named.
BOOKMAKERS = ("Sportsbet", "Ladbrokes", "Neds", "bet365", "PointsBet", "Unibet", "Betfair",
              "BlueBet", "Betr", "Palmerbet", "TopSport", "BetRight", "BoomBet", "Dabble",
              "Picklebet", "PlayUp", "William Hill", "Centrebet", "Sportingbet", "Luxbet",
              "Tom Waterhouse", "IASbet", "Betstar", "BetEasy", "CrownBet", "MadBookie",
              "Bookmaker.com.au", "Elitebet", "Betdeluxe", "Swiftbet", "Colossalbet", "Ubet")


class ReviewStopped(Exception):
    """The check could not be completed. NEVER a pass."""


class ScriptNotRight(Exception):
    """Still wrong after MAX_TRIES, or something only a person can settle."""

    def __init__(self, faults, why="tries"):
        super().__init__("; ".join(faults))
        self.faults, self.why = faults, why


def corrected(article: str, folder: Path) -> str:
    """The article with the slips a person has already ruled on put right (EP67: the magazine
    printed 11 where the sum needs 12). One home: docs/sanctioned-substitutions.json."""
    f = Path(folder) / "docs/sanctioned-substitutions.json"
    if not f.is_file():
        f = Path(folder) / "sanctioned-substitutions.json"
    for s in json.loads(f.read_text(encoding="utf-8")).get("substitutions") or [] if f.is_file() else []:
        if s.get("find") and s.get("replace") is not None:
            article = article.replace(s["find"], s["replace"])
    return article


def key(script: str, article: str, ep: dict) -> str:
    """What a pass is a pass OF."""
    return hashlib.sha256("\0".join(
        [script.strip(), article.strip(), er.hook_of(ep), er.notes_of(ep)]).encode()).hexdigest()


# ── lining the script up against the article ─────────────────────────────────────────────
def paragraphs(script: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", script.strip()) if p.strip()]


def _sentences(p: str) -> list[str]:
    if p.startswith("|"):                                  # a table: one row at a time
        return [r.strip() for r in p.splitlines()
                if r.strip() and not re.fullmatch(r"[|\s:-]+", r.strip())]
    p = re.sub(r"\b(Mr|Mrs|Ms|Dr|St|No|vs|etc|approx)\.\s", r"\1<dot> ", p)
    p = re.sub(r"\b([A-Z])\.\s?(?=[A-Z]\b\.?)", r"\1<dot>", p)
    return [s.replace("<dot>", ".").strip()
            for s in re.split(r"(?<=[.!?])[\"'’”)]*\s+|\n+", p) if s.strip()]


def article_lines(article: str, ep: dict) -> list[dict]:
    """Every sentence and table row of the article, in order, and whether the notes cut it."""
    paras = er.paragraphs(article)
    cut = {i: span for _, i, span in er.cuts(article, er.notes_of(ep))} if er.notes_of(ep) else {}
    out = []
    for i, p in enumerate(paras):
        for s in _sentences(p):
            gone = i in cut and (cut[i] is None or s in p[cut[i][0]:cut[i][1]])
            out.append({"id": f"A{len(out) + 1}", "text": s, "cut": gone, "table": s[0] == "|",
                        "heading": s.startswith("**") or i == 0})
    return out


def script_lines(script: str) -> list[dict]:
    out = []
    for n, p in enumerate(paragraphs(script), 1):
        out += [{"id": "", "text": s, "para": n} for s in _sentences(p)]
    for i, s in enumerate(out, 1):
        s["id"] = f"S{i}"
    return out


def _tok(s: str) -> list[str]:
    return er._spoken(re.sub(r"[*|]", " ", s))


def _has(big: list[str], small: list[str]) -> bool:
    n = len(small)
    return bool(n) and any(big[i:i + n] == small for i in range(len(big) - n + 1))


def _closest(want: list[str], pool: list[tuple[str, list[str]]]) -> tuple[str, list[str], float]:
    """The line, or two lines running, that share most of `want`."""
    w, best = Counter(want), ("", [], 0.0)
    for i, (k, t) in enumerate(pool):
        for ids, toks in ((k, t), (f"{k}-{pool[i + 1][0]}", t + pool[i + 1][1])
                          if i + 1 < len(pool) else (k, t)):
            if toks:
                both = sum((w & Counter(toks)).values())
                score = 2 * both / (len(want) + len(toks))
                if score > best[2]:
                    best = (ids, toks, score)
    return best


def _differ(a: list[str], b: list[str]) -> list[str]:
    out = []
    for op, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            out.append(f"article “{' '.join(a[i:j]) or '-'}” / script “{' '.join(b[k:m]) or '-'}”")
    return out


def line_up(script: str, article: str, ep: dict) -> dict:
    """Every place the script and the article are not the same words, numbered."""
    arts, says = article_lines(article, ep), script_lines(script)
    at = {a["id"]: _tok(a["text"]) for a in arts}
    st = {s["id"]: _tok(s["text"]) for s in says}
    whole_s = [w for s in says for w in st[s["id"]]]
    whole_a = [w for a in arts if not a["cut"] for w in at[a["id"]]]
    spool = [(s["id"], st[s["id"]]) for s in says]
    apool = [(a["id"], at[a["id"]]) for a in arts if not a["cut"] and not a["heading"]]
    a_items, s_items, where = [], [], []
    for a in arts:
        if a["cut"] or a["heading"] or not at[a["id"]]:
            continue
        ids, toks, score = _closest(at[a["id"]], spool)
        if score > 0.6:
            where.append((a["id"], int(re.findall(r"\d+", ids)[0])))
        if a["table"] or not _has(whole_s, at[a["id"]]):
            a_items.append({"id": a["id"], "article": a["text"], "closest_in_the_script": ids or None,
                            "script_says": " ".join(s["text"] for s in says if s["id"] in ids.split("-")),
                            "different_words": _differ(at[a["id"]], toks) if score > 0.35 else
                            ["nothing in the script is close to this"]})
    fixed = [_tok(x) for x in (*sf.midroll_pool().values(), er.hook_of(ep),
                               f"And remember, {SAFETY_LINE}.") if x]
    approved = []
    for s in says:
        if any(_has(f, st[s["id"]]) for f in fixed):
            approved.append({"id": s["id"], "script": s["text"]})
            continue
        if not _has(whole_a, st[s["id"]]):
            ids, toks, score = _closest(st[s["id"]], apool)
            s_items.append({"id": s["id"], "paragraph": s["para"], "script": s["text"],
                            "closest_in_the_article": ids if score > 0.35 else None})
    # Out of order: whatever is left outside the longest run that keeps the article's order.
    best = []
    for i, (_, p) in enumerate(where):
        prev = max((best[j] for j in range(i) if where[j][1] <= p), key=len, default=[])
        best.append(prev + [i])
    keep = set(max(best, key=len, default=[]))
    moved = [where[i][0] for i in range(len(where)) if i not in keep]
    return {"article_lines": arts, "script_lines": says, "article_differences": a_items,
            "script_differences": s_items, "said_out_of_order": moved,
            "already_approved_word_for_word": approved,
            "left_out_because_a_note_says_so": [a["text"] for a in arts if a["cut"]]}


# ── 1. the exact half ────────────────────────────────────────────────────────────────────
def _standing_words(ep) -> set[str]:
    pool = " ".join(sf.midroll_pool().values())
    own = " ".join(str(ep.get(k) or "") for k in ("title", "hook", "byline", "script_notes"))
    return set(re.findall(r"[a-z]+", (pool + " " + own + " practical punting gordon dave").lower()))


def _name_faults(script: str, article: str, ep: dict) -> list[str]:
    """A capital in the middle of a sentence is a name, and every name is the article's."""
    known = set(re.findall(r"[a-z]+", article.lower())) | _standing_words(ep) | {
        "i", "january", "february", "march", "april", "may", "june", "july", "august",
        "september", "october", "november", "december", "monday", "tuesday", "wednesday",
        "thursday", "friday", "saturday", "sunday", "australia", "australian", "tab", "youtube"}
    said_as = {"mr": "mister", "jr": "junior", "jnr": "junior", "dr": "doctor", "st": "saint", "sr": "senior"}
    known |= {long for short, long in said_as.items() if short in known}
    out = []
    for s in script_lines(script):
        for m in re.finditer(r"(?<=[a-z,;] )([A-Z][A-Za-z]+)", s["text"]):
            w = re.sub(r"s$", "", m.group(1).lower())
            if sf.figures(w):
                continue                         # a number: sf.check has already judged it
            if len(w) > 1 and w not in known and w + "s" not in known:
                out.append(f"“{m.group(1)}” is a name the article never uses "
                           f"(paragraph {s['para']}: “{s['text'][:90]}”)")
    return out


def _repeats(script: str) -> list[str]:
    ps, out = paragraphs(script), []
    toks = [_tok(p) for p in ps]
    for i in range(len(ps)):
        for j in range(i + 1, len(ps)):
            a, b = toks[i], toks[j]
            if min(len(a), len(b)) < 8:
                same = a == b and len(a) > 3
            else:
                # "For second: over seventy..." and "For third: over seventy-five..." is a list,
                # not a repeat: the same sentence about different figures (EP65).
                same = (difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() > 0.8
                        and sorted(sf.figures(ps[i])) == sorted(sf.figures(ps[j])))
            if same:
                out.append(f"paragraph {j + 1} says paragraph {i + 1} again: “{ps[j][:90]}”")
    seen = {}
    for s in script_lines(script):
        t = " ".join(_tok(s["text"]))
        if len(t.split()) >= 8 and t in seen:
            out.append(f"the same sentence is said twice, in paragraphs {seen[t]} and {s['para']}: "
                       f"“{s['text'][:90]}”")
        seen.setdefault(t, s["para"])
    return out


def exact(script: str, article: str, ep: dict, pool_id: str | None = None) -> list[str]:
    """Everything that can be settled without an opinion. [] = nothing wrong."""
    out = []
    if not script.strip():
        return ["there is no script"]
    licensed = "\n".join([er.hook_of(ep), str(ep.get("byline") or ""), str(ep.get("title") or ""),
                          er.licensed_notes(ep)])
    out += [f"{p}" for p in sf.check(script, article, licensed)]
    out += er.check(script, article, ep)
    if not er.hook_of(ep):
        out.append("the episode has no hook")
    low = re.sub(r"\s+", " ", script.lower().replace("’", "'"))
    for n in NEVER_NAMED + BOOKMAKERS:
        if re.search(rf"\b{re.escape(n.lower())}\b", low):
            out.append(f"the script names {n}, and it must never be named")
    if re.search(r"\btax(es|ed)?\b", low):
        out.append("the script says “tax”; the tote's share is the tote take, never a tax")
    if low.count(SAFETY_LINE) != 1:
        out.append(f"“{SAFETY_LINE}” must be said once, word for word; it is said "
                   f"{low.count(SAFETY_LINE)} times")
    used = [i for i, line in sf.midroll_pool().items() for _ in sf._verbatim(line).findall(script)]
    if len(used) != 1:
        out.append(f"the like and subscribe line must be one of the approved ten, word for word, "
                   f"once; the script has {len(used)}")
    elif pool_id and used[0] != pool_id:
        out.append(f"the like and subscribe line should be {pool_id}, the one unused longest, "
                   f"and the script has {used[0]}")
    if len(re.findall(r"\bsubscribe\b", low)) > 1:
        out.append("the script asks people to subscribe more than once")
    body = script
    for m in re.finditer(r"\d[\d,./%:-]*", body):
        out.append(f"“{m.group(0)}” is a figure, not words Gordon can say: "
                   f"“…{body[max(0, m.start() - 30):m.end() + 30]}…”".replace("\n", " "))
    for m in re.finditer(r"https?:|www\.|\.com\b|[$%&/@#*_<>|=+\[\]{}~^\\]", body):
        out.append(f"“{m.group(0)}” is a symbol or a web address, not words Gordon can say: "
                   f"“…{body[max(0, m.start() - 30):m.end() + 30]}…”".replace("\n", " "))
    for m in re.finditer(r"(?im)^\s*(note|todo|midroll|hook|outro|intro|beat|card|b-?roll|gordon|"
                         r"scene|title|script)\s*\d*\s*[:\-–—].*$", body):
        out.append(f"a leftover note is in the script: “{m.group(0).strip()[:90]}”")
    out += _name_faults(script, article, ep)
    out += _repeats(script)
    return out


def cant_be_said(script: str) -> list[str]:
    """The scan every script has always had before a recording (render_ready.py)."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "spoken-words.txt"
        f.write_text(script + "\n", encoding="utf-8")
        r = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPTS / "render_ready.py"), str(f)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=120)
    return [] if not r.returncode else [(r.stdout + r.stderr).strip()[-800:]]


# ── 2. the half that needs a reader ──────────────────────────────────────────────────────
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.USub: operator.neg, ast.UAdd: operator.pos}


def work_out(expr: str) -> float:
    """Arithmetic and nothing else."""
    def go(n):
        if isinstance(n, ast.Expression):
            return go(n.body)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return float(n.value)
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](go(n.left), go(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](go(n.operand))
        raise ValueError(f"not a sum: {expr!r}")
    text = str(expr).split("=")[0]
    for a, b in ((",", ""), ("$", ""), ("×", "*"), ("÷", "/"), ("−", "-"), ("%", "/100")):
        text = text.replace(a, b)
    return go(ast.parse(text.strip(), mode="eval"))


SCRIPT_OK = ("article", "standing", "framing")
SCRIPT_BAD = ("changed", "new")
ARTICLE_OK = ("said", "noted", "card")
ARTICLE_BAD = ("missing", "changed")

_BRIEF = """You are the last person to check a video script before it is recorded. Nobody reads it
after you. You did not write it. A mistake you miss will be spoken by the presenter, Gordon.

The script is meant to be the article, spoken, in the article's own sentences and order. READ
EVERY FILE IN THIS FOLDER IN FULL, FIRST:
  - article.md      the article. Only the text between the BEGINS and ENDS lines is the article.
                    It is right by definition. So are the corrections in the notes.
  - script.txt      the script
  - episode.json    the approved title, hook and byline, and the notes. The notes win over the
                    article wherever they differ.
  - differences.json  worked out by a program: every article line that is not in the script word
                    for word (A numbers), every script line that is not in the article word for
                    word (S numbers), and article lines said out of their order. It also lists
                    what is settled and is NOT yours to fault: script lines whose wording people
                    have already approved word for word (the hook, the like and subscribe line,
                    the safety line), and article lines a note leaves out.

The title, the hook and the byline were approved by people. Check the script against them; do not
judge them.

ANSWER EVERY ITEM in differences.json, by its number, after looking at both sides. Read
"different_words" closely: a swapped number, a dropped "not", a changed name or date is a fault
even when the rest matches. The words around a number matter as much as the number: check that
each figure is said about the same thing, price range, horse, place or year as in the article.

For each A number, one verdict:
  "said"     the script makes this point, with the same meaning and the same figures
  "noted"    it is not said, or is shortened, because a note asks for that (say which)
  "card"     it is a table row or list row whose point the script gives, or a heading, a "read
             part 3" line, or a repeat of the title
  "missing"  it makes a point the script leaves out and no note asks for that
  "changed"  the script gets a figure, name, date or meaning of it wrong
For each S number, one verdict:
  "article"  the article's point in slightly different words, or something a note asks for,
             including saying it was the writer who did or thought it, and when
  "standing" the approved hook, who wrote it and when, a reminder that the figures are old, the
             free guide, the like and subscribe line, the safety line, or the goodbye
  "framing"  a short linking line that claims nothing, or one line that sums up what the
             article itself said
  "changed"  it says something the article says differently
  "new"      it adds a fact, an opinion, a promise, advice or an example that the article and
             the notes do not have. A linking line that slips in an opinion is "new".

THEN:
  - order: for each number in "said_out_of_order", is the article's order kept in every way that
    matters? A point moved away from the point it follows on from, or a "now", "then", "but" or
    "this" that no longer refers to the right thing, is a fault: false. A list or table summed up
    a line earlier or later, with nothing lost, is fine: true.
  - sums: every place the script gives numbers that should work out against each other: totals,
    costs, profits, percentages of something, "that's X out of Y". Show the working in plain
    arithmetic using the script's own numbers: only digits, brackets and + - * / in "working", no
    words, units or equals sign, and one plain number in "script_answer". Work a percentage as
    100*part/whole, answer 37.5. A combination cost counts how many different
    orders can win. Leave out figures that are only quoted from a table and not worked out.
  - notes: every numbered note in episode.json: was it followed?
  - old_figures: does the script make clear, early on, how old the figures are, and never give
    an old figure as today's? "ok" if it does, or if nothing in it depends on when it was written.
  - article_problems: only if the ARTICLE ITSELF gives a wrong figure, a sum that does not work,
    or two statements that cannot both be true, on something the script repeats, and no note
    settles it. Quote both places. An old-fashioned view, a loose or incomplete explanation, a
    list that leaves something out, a rounded figure, or a sum a cent or a fraction out, is not
    a problem.

Then list the faults: everything wrong, exact and complete, quoting the words. Test each one: what
would a listener now believe that the article does not say, or what would they never hear? If you
can't name it, it is not a fault. A linking line that would sit a little better one sentence
earlier or later, or a pronoun that is clear enough but clumsy, is not a fault. A matter of taste,
tone or style is not a fault, and neither is a sentence split in two, a contraction, "his" for
"my", or a figure rounded the way the notes ask. The free guide plug and the goodbye are the
presenter's own usual words: fault them only for a claim about racing, betting or this article's
figures. "We", "our" or "you and me" kept from the article is fine unless it has Gordon claim
something the writer did or won. Not saying when the article was written is a fault only if a note asks for it, or if old
figures go undated. No faults means an empty list.

WRITE answers.json, exactly this shape:
{"article": [{"id": "A4", "verdict": "said", "why": "a few words"}],
 "script": [{"id": "S2", "verdict": "standing", "why": "a few words"}],
 "order": [{"id": "A9", "ok": true, "why": "a few words"}],
 "sums": [{"script_line": "S30", "says": "the words", "working": "1*7*7", "script_answer": 49}],
 "notes": [{"note": 1, "followed": true, "why": "a few words"}],
 "old_figures": {"ok": true, "why": "a few words"},
 "article_problems": ["..."],
 "faults": [{"ids": ["S12"], "what": "exactly what is wrong, quoting it, and what it should be"}]}

"""


def note_lines(ep) -> list[str]:
    return [n.strip() for n in er.notes_of(ep).splitlines() if n.strip()]


def read_it(script: str, article: str, ep: dict, run=None) -> dict:
    run = run or card_review._commission
    lined = line_up(script, article, ep)
    place = card_review._workdir("script")
    (place / "article.md").write_text(article, "utf-8")
    (place / "script.txt").write_text(script, "utf-8")
    (place / "episode.json").write_text(json.dumps({
        "title": ep.get("title"), "hook": ep.get("hook"), "byline": ep.get("byline"),
        "notes": {i: n for i, n in enumerate(note_lines(ep), 1)}}, ensure_ascii=False, indent=2), "utf-8")
    items = {k: v for k, v in lined.items() if k not in ("article_lines", "script_lines")}
    (place / "differences.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), "utf-8")
    got = run(place, _BRIEF, "answers.json", "a check of the script against the article", TIMEOUT_S)
    shutil.rmtree(place, ignore_errors=True)
    return weigh(got, lined, ep)


def weigh(got, lined: dict, ep: dict) -> dict:
    """Turn the answers into faults. Anything missing or unclear stops; it never passes."""
    if not isinstance(got, dict):
        raise ReviewStopped("the answers came back in the wrong shape")
    faults, named = [], set()
    for f in got.get("faults") if isinstance(got.get("faults"), list) else [None]:
        if not isinstance(f, dict) or not str(f.get("what") or "").strip():
            raise ReviewStopped("the list of faults could not be read")
        faults.append(str(f["what"]).strip())
        named |= set(f.get("ids") or [])
    for side, good, bad in (("article", ARTICLE_OK, ARTICLE_BAD), ("script", SCRIPT_OK, SCRIPT_BAD)):
        want = {i["id"]: i for i in lined[f"{side}_differences"]}
        ans = {a.get("id"): a for a in got.get(side) or [] if isinstance(a, dict)}
        left = [i for i in want if (ans.get(i) or {}).get("verdict") not in good + bad]
        if left:
            raise ReviewStopped(f"{len(left)} of {len(want)} {side} lines were not answered "
                                f"({', '.join(left[:6])})")
        for i in want:
            if ans[i]["verdict"] in bad and i not in named:
                faults.append(f"{want[i][side]!r}: {ans[i]['verdict']}. {ans[i].get('why') or ''}".strip())
    order = {o.get("id"): o for o in got.get("order") or [] if isinstance(o, dict)}
    for i in lined["said_out_of_order"]:
        if type((order.get(i) or {}).get("ok")) is not bool:
            raise ReviewStopped(f"whether {i} is said in the right place was not answered")
        if not order[i]["ok"] and i not in named:
            faults.append(f"this is said in the wrong place: “"
                          f"{next(a['text'] for a in lined['article_lines'] if a['id'] == i)}”. "
                          f"{order[i].get('why') or ''}".strip())
    notes = {int(n["note"]): n for n in got.get("notes") or [] if str(n.get("note", "")).isdigit()}
    for i, text in enumerate(note_lines(ep), 1):
        if type((notes.get(i) or {}).get("followed")) is not bool:
            raise ReviewStopped(f"note {i} was not answered")
        if not notes[i]["followed"]:
            faults.append(f"this note was not followed: “{text}”. {notes[i].get('why') or ''}".strip())
    old = got.get("old_figures")
    if not isinstance(old, dict) or type(old.get("ok")) is not bool:
        raise ReviewStopped("whether the old figures are dated was not answered")
    if not old["ok"]:
        faults.append(f"old figures are not clearly dated: {old.get('why')}")
    if not isinstance(got.get("sums"), list):
        raise ReviewStopped("the sums were not answered")
    for s in got["sums"]:
        try:
            mine, said = work_out(s["working"]), work_out(s["script_answer"])
        except (KeyError, ValueError, SyntaxError, TypeError, ZeroDivisionError) as e:
            raise ReviewStopped(f"a sum could not be worked out again ({e})") from e
        # The script rounds: "around a third", "just over 20 per cent". One part in twenty.
        if abs(mine - said) > max(0.051 * abs(mine), 0.011):
            faults.append(f"this does not add up: “{s.get('says')}”. {s['working']} is "
                          f"{mine:g}, and the script says {said:g}")
    probs = got.get("article_problems")
    if not isinstance(probs, list):
        raise ReviewStopped("whether the article itself is right was not answered")
    return {"faults": faults, "article_problems": [str(p) for p in probs if str(p).strip()],
            "answers": got}


# ── 3. the fix ───────────────────────────────────────────────────────────────────────────
def fix_problems(old: str, new: str, faults: list[str]) -> list[str]:
    """A fix touches what was wrong and leaves the rest of the script alone."""
    if not new.strip():
        return ["the script came back empty"]
    a, b = paragraphs(old), paragraphs(new)
    kept = sum(1 for p in a if p in b)
    allowed = max(2, 2 * len(faults))
    if len(a) - kept > allowed:
        return [f"the fix changed {len(a) - kept} paragraphs for {len(faults)} fault(s); it may "
                "only touch the ones that were wrong"]
    return []


def make_fix(script: str, article: str, ep: dict, faults: list[str], history: list[str],
             pool_id: str | None = None, run=None) -> str:
    place = card_review._workdir("script-fix")
    (place / "article.md").write_text(article, "utf-8")
    (place / "script.txt").write_text(script, "utf-8")
    pool = sf.midroll_pool()
    (place / "episode.json").write_text(json.dumps({
        "title": ep.get("title"), "hook": ep.get("hook"), "byline": ep.get("byline"),
        "notes": note_lines(ep), "the_like_and_subscribe_line": pool.get(pool_id or "") or
        "any one of the approved lines already in the script; do not reword it"},
        ensure_ascii=False, indent=2), "utf-8")
    run = run or card_review._commission
    got = run(place, (
        "A checker found faults in this video script. Correct them, and nothing else.\n\nIn this "
        "folder: script.txt, article.md (what the script must follow; only the text between its "
        "BEGINS and ENDS lines), episode.json (the approved hook, and notes, which win over the "
        "article).\n\nWHAT IS WRONG:\n" + "".join(f"  - {f}\n" for f in faults)
        + ("\nWHAT WAS TRIED AND DID NOT WORK:\n" + "".join(f"  - {h}\n" for h in history)
           if history else "")
        + "\nTHE RULES. Change only the paragraphs these faults are in; every other paragraph "
        "stays exactly as it is, to the letter. Put a missing point back in the article's own "
        "sentences, where it comes in the article. Take out anything the article and notes do not "
        "have, and add nothing of your own. Write every number as spoken words, with no figures, "
        "symbols or web addresses. The hook is the first line, word for word. The like and "
        f"subscribe line and “And remember — {SAFETY_LINE}.” are fixed wording.\n\n"
        'WRITE fixed.json: {"script": "the whole corrected script, paragraphs separated by one '
        'empty line"}'), "fixed.json", "a fix for the script", TIMEOUT_S)
    shutil.rmtree(place, ignore_errors=True)
    if not isinstance(got, dict) or not isinstance(got.get("script"), str):
        raise ValueError("the corrected script came back in the wrong shape")
    return got["script"].strip()


# ── the loop ─────────────────────────────────────────────────────────────────────────────
_CRASH = (ReviewStopped, com.CommissionHalt, OSError, ValueError, KeyError, RuntimeError,
          AttributeError, TypeError)


def check(script: str, article: str, ep: dict, pool_id=None, reader=read_it) -> dict:
    """One whole check. {faults, article_problems, exact, answers}"""
    hard = exact(script, article, ep, pool_id) + cant_be_said(script)
    try:
        got = reader(script, article, ep)
    except _CRASH as e:
        print(f"    the script check did not finish ({com._safe(e)}) — trying it once more", flush=True)
        try:
            got = reader(script, article, ep)
        except _CRASH as e2:
            raise ReviewStopped(str(e2)) from e2
    return {"exact": hard, "faults": hard + got["faults"],
            "article_problems": got["article_problems"], "answers": got.get("answers")}


def run(script: str, article: str, ep: dict, *, pool_id=None, say=lambda t: None,
        log=lambda e: None, reader=read_it, fixer=make_fix) -> dict:
    """Check, fix, check again. Returns {script, record}; raises ScriptNotRight or ReviewStopped."""
    tries, history = 0, []
    while True:
        say("Checking the script" if not tries else "Checking the corrected script")
        res = check(script, article, ep, pool_id, reader)
        log({"what": "check", "script_sha": sha(script), **res})
        if res["article_problems"]:
            raise ScriptNotRight(res["article_problems"], "article")
        if not res["faults"]:
            return {"script": script, "tries": tries, "record": {
                "status": CHECKED, "script_sha256": sha(script), "key": key(script, article, ep),
                "fingerprint": fingerprint(ep, script),
                "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "fixes": tries, "checked": list(WHAT_WAS_CHECKED)}}
        for f in res["faults"]:
            print("    the script did not pass: " + com._safe(f), flush=True)
        if fixer is None:
            raise ScriptNotRight(res["faults"], "hers")
        while True:
            if tries >= MAX_TRIES:
                raise ScriptNotRight(res["faults"])
            tries += 1
            say(f"Correcting the script, try {tries} of {MAX_TRIES}")
            try:
                new = fixer(script, article, ep, res["faults"], history, pool_id)
                why = fix_problems(script, new, res["faults"])
            except _CRASH as e:
                new, why = None, [f"the attempt did not finish ({com._safe(e)})"]
            log({"what": "fix", "try": tries, "refused": why, "script": new})
            if not why:
                history.append("the last fix, which was checked again and still had the faults above")
                script = new
                break
            history.append("refused: " + "; ".join(why))


WHAT_WAS_CHECKED = (
    "every number, date, price and name against the article and the notes",
    "every sum worked out again", "every point the article makes, in order",
    "the hook first, word for word", "every script note", "nothing new added",
    "old figures dated", "no bookmakers or names that are never used",
    "the like and subscribe line, once", "the safety line", "nothing said twice",
    "nothing Gordon cannot say")


# ── the words Jodie reads ────────────────────────────────────────────────────────────────
def not_right_text(e: ScriptNotRight) -> str:
    lines = "\n".join(f"• {f[0].upper()}{f[1:]}" for f in e.faults)
    if e.why == "article":
        return ("The article itself seems to have a mistake or to contradict itself, so nothing "
                f"has been sent to HeyGen:\n{lines}\n"
                "The one thing to do: add a line to the script notes saying what is right, then "
                "clear this flag. The check runs again by itself.")
    if e.why == "hers":
        return ("You edited this script, so I haven't changed your words, but the check found "
                f"something, and nothing has been sent to HeyGen:\n{lines}\n"
                "The one thing to do: correct it in the script on the board, or say what is right "
                "in the script notes, then clear this flag. The check runs again by itself.")
    return (f"The script still isn't right after {MAX_TRIES} tries at correcting it, so nothing "
            f"has been sent to HeyGen. These are the lines:\n{lines}\n"
            "The one thing to do: correct them in the script on the board, or say what is right in "
            "the script notes, then clear this flag. The check runs again by itself.")


STOPPED_TEXT = (
    "The automatic script check could not finish, twice in a row, so the script has not been "
    "passed and nothing has been sent to HeyGen.\n"
    "The one thing to do: clear this flag to try the check again. If it comes back, tell Claude "
    "Code.")


def main(argv: list[str]) -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")
    if len(argv) != 2 or argv[0] not in ("exact", "review"):
        print(__doc__)
        return 2
    d = Path(argv[1])
    script, article = ((d / f).read_text(encoding="utf-8") for f in ("script.txt", "article.md"))
    ep = json.loads((d / "ep.json").read_text(encoding="utf-8"))
    article = corrected(article, d)
    if argv[0] == "exact":
        res = {"faults": exact(script, article, ep), "article_problems": []}
    else:
        res = check(script, article, ep)
        (d / "result.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    ok = not res["faults"] and not res["article_problems"]
    print(f"{d.name}: {'PASS' if ok else 'FAIL'}" + "".join(f"\n   - {f}" for f in res["faults"])
          + "".join(f"\n   ARTICLE - {f}" for f in res["article_problems"]))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
