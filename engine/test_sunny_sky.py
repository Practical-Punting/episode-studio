"""Jodie's sunny-sky rule and the measured film level (28 Dec 2026)."""
import sys, tempfile, types
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1] / ".claude/skills/pp-episode-production/scripts"))
import broll_prompt_rules as R
import providers as P
import sky_check as S
import publish_loudness as L

bad = 0
def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if not ok else ""))

GOLD = "Two racehorses gallop on green turf, jockeys in silks. Warm golden-hour light from a low late-afternoon sun."
out, _, _ = R.apply_rules(GOLD)
check("golden hour becomes a blue sky", "blue sky" in out and "golden" not in out.lower()
      and "afternoon" not in out, out)
for words in ("under a grey sky", "in overcast afternoon light", "under a pale, hazy sky", "at golden hour"):
    o, _ = R.apply_frame_rules(f"Three racehorses gallop on green turf {words}.")
    check(f"the cover door corrects {words!r}", "blue sky" in o and not
          any(w in o for w in ("grey", "overcast", "hazy", "golden")), o)
check("a grey HORSE is left alone", "a grey" in R.sunny_light("A bay and a grey gallop under a blue sky.")[0])
check("indoors is never given a sky", "blue sky" not in R.apply_rules("A man at a kitchen table with a form guide.")[0])
for sub in ("Four greyhounds race on sand.", "A pacer and its sulky on a harness racing track."):
    o = R.apply_rules(sub + " Warm golden-hour light.")[0]
    check("greyhound and harness keep their light", "golden-hour" in o and "blue sky" not in o, o)
again = R.apply_rules(out)[0]
check("correcting twice changes nothing", again == out)

def sky(rgb, turf=(70, 140, 50)):
    a = np.zeros((300, 200, 3), np.uint8); a[:150] = rgb; a[150:] = turf
    return Image.fromarray(a)
check("a bright blue sky passes", S.verdict(S.measure(sky((95, 165, 230)))) is None)
check("a grey sky fails", S.verdict(S.measure(sky((190, 195, 200)))))
check("a clear pale blue sky passes (A38)", S.verdict(S.measure(sky((181, 207, 223)))) is None)
check("a clear, very pale blue sky passes", S.verdict(S.measure(sky((209, 223, 235)))) is None)
check("a dull blue-grey sky fails", S.verdict(S.measure(sky((165, 178, 192)))))
check("a white haze fails", S.verdict(S.measure(sky((222, 228, 235)))))
def cloudy():
    a = np.asarray(sky((181, 207, 223))).copy(); a[20:60, :120] = (214, 214, 216)
    return Image.fromarray(a)
check("a pale sky with cloud across it fails", S.verdict(S.measure(cloudy())))
def beside(sky_rgb, thing, gap=0):
    """A sky with something bright standing in front of the right half of it, up to the top edge."""
    a = np.asarray(sky(sky_rgb)).copy(); a[:150, 100:] = thing; a[:150, 100:100 + gap] = (30, 30, 30)
    return S.verdict(S.measure(Image.fromarray(a)))
def fading():
    """Bright blue on the left that fades into grey cloud on the right."""
    a = np.asarray(sky((95, 165, 230))).astype(float); t = np.clip(np.linspace(0, 2.2, 200), 0, 1)[None, :, None]
    a[:150] = a[:150] * (1 - t) + np.array((205, 206, 210)) * t
    return S.verdict(S.measure(Image.fromarray(a.astype(np.uint8))))
check("a white horse against a blue sky is not a grey sky (EP74)", beside((95, 165, 230), (214, 216, 220)) is None)
check("nor is a white float door past a dark gap (EP73)", beside((95, 165, 230), (214, 216, 220), 20) is None)
check("CONTROL: the same white horse against a grey sky stops", beside((190, 195, 200), (225, 226, 230)))
check("CONTROL: a blue sky that fades into cloud still stops", fading())
PP = Path(r"G:\My Drive\PP Videos")
from ep_paths import episode_dir                # by number: a folder is renamed once it is published
if episode_dir(72, PP).is_dir():
    for n, f, good in ((72, "broll/broll-three-horses-galloping*.mp4", True), (71, "broll/broll-the-field-going*.mp4", True),
                       (70, "ebook/cover-src/hero-a.png", False), (70, "ebook/cover-src/hero-b.png", False),
                       (71, "docs/cover-touch-up/hero-b-no-numbers.png", False)):
        p = next(episode_dir(n, PP).glob(f)); v = S.clip(p) if p.suffix == ".mp4" else S.picture(p)
        check(f"real: {p.parts[3]} {p.stem[:40]} {'passes' if good else 'stops'}", (v is None) == good, v)
if episode_dir(74, PP).is_dir() and episode_dir(73, PP).is_dir():
    for n, f in ((74, "broll/broll-a-farrier*.mp4"), (73, "broll/broll-a-chestnut-stepping-down-the-ramp*.mp4")):
        for p in episode_dir(n, PP).glob(f):
            v = S.clip(p); check(f"real: EP{n} {p.stem[:40]} passes, its sky is blue", v is None, v)
check("a golden haze fails", S.verdict(S.measure(sky((240, 215, 170)))))
check("no sky in view is not judged", S.verdict(S.measure(sky((60, 130, 40)))) is None)
try:
    S.clip("nothing-here.mp4"); check("an unreadable clip is never a pass", False)
except RuntimeError:
    check("an unreadable clip is never a pass", True)

def covers(second):
    """The cover step with a pretend Higgsfield: first grey, then `second`."""
    d = Path(tempfile.mkdtemp()); a = d / "hero-a.png"; sky((190, 195, 200)).save(a)
    p = P.RealProvider.__new__(P.RealProvider); st = {"p": GOLD, "made": 0}
    p._cover_prompts = lambda ep: (st["p"], "A man at a desk.")
    p._save_cover_prompts = lambda ep, x, y: st.update(p=x)
    def gen(ep, want):
        st["made"] += 1; [sky(second).save(f) for _, f in want]
    p._generate_heroes = gen
    try: p._reject_grey_skies({}, [("hero_A", a)]); st["flag"] = None
    except P.EngineFlag as e: st["flag"] = str(e)
    return st, d
st, d = covers((95, 165, 230))
check("a grey cover is made again once, then accepted", st["made"] == 1 and not st["flag"], st)
check("  with a stronger sky line, and the grey one kept", "saturated" in st["p"] and (d / "hero-a-grey-sky.png").is_file())
st, _ = covers((190, 195, 200))
check("grey twice asks a person, and does not keep spending", st["made"] == 1 and "Cover A" in (st["flag"] or ""), st)

for f in ("author_title_card.py", "../assets/youtube-thumbnail-template.html"):
    t = (Path(L.__file__).parent / f).read_text(encoding="utf-8")
    check(f"{Path(f).name}: the standard shade is navy, not black",
          "6,28,62" in t and "8,10,14,0.94" not in t and "15,15,15,0.90" not in t)

def level(readings):
    p = P.RealProvider.__new__(P.RealProvider); r = iter(readings); asked = []
    p._emit_graph = lambda ep, which, gain=0.0: asked.append((which, gain))
    p._measure_mix = lambda d, i, g: next(r)
    return p._level_the_mix({}, Path("."), []), asked
g, asked = level([(-15.2, -1.6), (-14.2, -1.6)])
check("EP71's -15.2 is lifted onto the target", g == 1.2 and [a[1] for a in asked] == [0.0, 1.2], (g, asked))
check("a film already on target is left alone", level([(-14.1, -1.6)])[0] == 0.0)
check("a lift that breaks the peak ceiling is not used", level([(-15.2, -1.6), (-14.1, -0.6)])[0] == 0.0)
check("the push is capped", L.next_gain(0, -40) == L.MIX_GAIN_MAX_DB)
src = Path(P.__file__).read_text(encoding="utf-8")
check("the real film uses the measured level", '_emit_graph(ep, "B", self._level_the_mix(' in src)
print("ALL PASS" if not bad else f"{bad} FAILED"); sys.exit(bool(bad))
