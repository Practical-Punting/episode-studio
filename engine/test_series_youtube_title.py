#!/usr/bin/env python3
"""A40: a series episode's YouTube title is "<Series> Part N: <subtitle> | <Hugh's search words>".

The words come from the board and are never made up; a title Jodie ruled is never touched.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / ".claude/skills/pp-episode-production/scripts")]
sys.stdout.reconfigure(encoding="utf-8")
import commission as com                                                 # noqa: E402
import providers as P                                                    # noqa: E402
import youtube_title as yt                                               # noqa: E402

bad = []


def ok(what, good, got=""):
    print(("  ok   " if good else "  FAIL ") + what + ("" if good else f"   [{got}]"))
    if not good:
        bad.append(what)


MODEL = "Profit Hunt Part 3: Last-Start Clues | Horse Racing Statistics"
OLD = "Profit Hunt (Part 3) | How to Win at Horse Racing"


def epj(n=73, title="Profit Hunt (Part 3)", byline="Last-Start Clues", **pack):
    return {"episode": f"PP-EP{n}", "title": title, "cover": {"title_setup": "PROFIT", "title_payoff": "HUNT", "part": "Part 3"},
            "thumbnail": {}, "packaging": {"byline": byline, "ebook_title": title, **pack}}


def raises(fn, kind):
    try:
        fn()
    except kind as e:
        return str(e)
    return ""


ok("Jodie's model title is what comes out", yt.decided(epj(youtube_title=MODEL)) == MODEL)
ok("CONTROL: the old draft form is not accepted for a series", "search words" in raises(lambda: yt.decided(epj(youtube_title=OLD)), yt.Halt))
ok("no words: a stop, never an invention", "never made up" in raises(lambda: yt.decided(epj()), yt.Halt))
ok("EP72 and earlier keep the old rule", yt.decided(epj(72)) == OLD, yt.decided(epj(72)))
ok("an episode with no part keeps the old rule", yt.decided(epj(title="Beat the Bookies")) == "Beat the Bookies | How to Win at Horse Racing")
ok("greyhound, harness and two-person keep the old rule",
   not any(yt.series_head(e) for e in ({**epj(), "episode": "PP-GH73"}, {**epj(), "episode": "PP-HR73"}, {**epj(), "format": "two-way"})))
HERS = "Something Else Entirely | My Words"
ok("a title Jodie set is never touched", yt.decided(epj(youtube_title=HERS, youtube_title_set_by="Jodie, 1 Jan 2027")) == HERS)
ok("every name still agrees", yt.check_one_name(epj(youtube_title=MODEL)) == [], yt.check_one_name(epj(youtube_title=MODEL)))
ok("CONTROL: the wrong part is still caught", yt.check_one_name(epj(youtube_title=MODEL.replace("3", "2"))))

com_ran = []


def seat(row_title, **pack):
    with tempfile.TemporaryDirectory() as t:
        d = pathlib.Path(t) / "PP-EP73"
        (d / "docs").mkdir(parents=True)
        (d / "output").mkdir()
        e = epj(**pack)
        (d / "docs/episode.json").write_text(json.dumps(e), encoding="utf-8")
        row = {"id": "x", "ep_number": 73, "title": "Profit Hunt (Part 3)", "byline": "Last-Start Clues", "hook": "H", "youtube_title": row_title}
        P.seat_packaging_from_rail(row, d)
        got = json.loads((d / "docs/episode.json").read_text(encoding="utf-8"))["packaging"]["youtube_title"]
        p = P.RealProvider.__new__(P.RealProvider)
        p.pp = d.parent
        p.dir = lambda ep: d

        def write(ep, dd):
            com_ran.append(1)
            (d / "output/PP-EP73-youtube.txt").write_text(got + "\n\nWords.\n", encoding="utf-8")
            return {}
        p._commission_youtube_copy = write
        com_ran.clear()
        return got, raises(lambda: p.save_youtube_copy(row), P.EngineFlag)


got, flag = seat(MODEL)
ok("the board's title goes into the episode, words and all, and passes", (got, flag) == (MODEL, "") and com_ran, (got, flag))
for draft in (None, "", OLD):
    got, flag = seat(draft, youtube_title="Profit Hunt Part 3: Last-Start Clues | Made Up Words")
    ok(f"no words on the board ({draft!r}): nothing invented, and a plain flag before anything is written",
       got == "Profit Hunt Part 3: Last-Start Clues" and "Hugh's search words" in flag and "The one thing to do" in flag and not com_ran, (got, flag))
got, flag = seat(HERS, youtube_title="x", youtube_title_set_by="Jodie", youtube_title_ruled=HERS)
ok("a ruled title goes through the whole step letter for letter", (got, flag) == (HERS, ""), (got, flag))

# the board composes the same name the engine does
CASES = ["Profit Hunt (Part 4)", "Profit Hunt Part 4", "Profit Hunt - Part 4", "Profit Hunt, Part 4", "Profit Hunt Part 4: Days Off",
         "Profit Hunt (Part 4) - Days Off", "The Best Part of Betting", "Beat the Bookies", "Trifecta Profits — Part II"]
JS = """
process.on('unhandledRejection',()=>{});const fs=require('fs'),vm=require('vm');const el=new Proxy({},{get:(t,k)=>(k==='classList'||k==='style'?el:()=>{}),set:()=>true});
const s={supabase:{createClient:()=>new Proxy({},{get:()=>new Proxy(()=>undefined,{get:()=>()=>undefined,apply:()=>undefined})})},
document:{getElementById:()=>el,querySelector:()=>el,querySelectorAll:()=>[],addEventListener:()=>{},body:el},window:{addEventListener:()=>{},location:{hash:'',href:''}},
location:{hash:'',href:''},navigator:{},URL,fetch:async()=>({ok:true,json:async()=>JSON.parse(fs.readFileSync('docs/house-form.json','utf8'))}),setTimeout:()=>0,setInterval:()=>0,clearInterval:()=>{},console};
s.globalThis=s;vm.createContext(s);vm.runInContext(fs.readFileSync('app.js','utf8'),s);
(async()=>{await vm.runInContext('houseReady()',s);const ep=(o)=>({id:'x',ep_number:73,status:'queued',format:'single',title:'Profit Hunt (Part 3)',byline:'Last-Start Clues',build_state:{},...o});
const run=(c,e)=>{s.__e=e;return vm.runInContext(c,s)};const go={auto_start:{at:'2026-12-30T00:00:00Z'}};
console.log(JSON.stringify({heads:CASES.map(t=>run('seriesHead(__e)',ep({title:t,byline:'Sub Title'}))),
words:[MODEL,OLD,null].map(t=>run('searchWords(__e)',ep({youtube_title:t}))),e72:run('seriesHead(__e)',ep({ep_number:72})),
start:run('gateStart(__e)',ep()),busy:run('searchWordsGate(__e)',ep({status:'building',build_state:go})),
have:run('searchWordsGate(__e)',ep({status:'building',build_state:go,youtube_title:MODEL})),old:run('gateStart(__e)',ep({ep_number:72}))}))})();
"""
r = subprocess.run(["node", "-e", f"const CASES={json.dumps(CASES)},MODEL={json.dumps(MODEL)},OLD={json.dumps(OLD)};" + JS],
                   cwd=HERE.parent, capture_output=True, text=True, encoding="utf-8")
js = json.loads(r.stdout) if r.returncode == 0 else ok("the board runs", False, r.stderr[-600:]) or {}
if js:
    want = [yt.series_head(epj(title=t, byline="Sub Title")) or "" for t in CASES]
    ok("the board and the engine make the same name from every kind of title", js["heads"] == want, list(zip(js["heads"], want)))
    ok("the board reads the same search words", js["words"] == [yt.search_words(t) for t in (MODEL, OLD, "")], js["words"])
    ok("the start card has a box for them, from EP73", "search words" in js["start"] and "search words" not in js["old"] and js["e72"] == "")
    ok("while it builds the box stays until they are in", "search-words" in js["busy"] and js["have"] == "")

print(f"\n{'ALL GREEN' if not bad else str(len(bad)) + ' FAILED'}")
sys.exit(1 if bad else 0)
