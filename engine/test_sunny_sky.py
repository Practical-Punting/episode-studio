"""Jodie's golden-hour, never-grey sky rule (30 Dec 2026, A54) and the measured film level."""
import re, sys, tempfile, types
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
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
check("golden hour STAYS golden hour", "golden-hour light" in out and "midday" not in out.lower()
      and "sunshine" not in out.lower(), out)
check("  and is given the golden sky", "glowing from gold at the horizon" in out, out)
for words in ("under a grey sky", "in overcast afternoon light", "under a pale, hazy sky", "in cloudy weather",
              "through a soft haze", "in bright, clear midday sunshine under a vivid, clear blue sky",
              "in the midday sun", "at noon", "in bright, clear sunshine under a bright blue sunny sky"):
    o, _ = R.apply_frame_rules(f"Three racehorses gallop on green turf {words}.")
    low = o.lower()
    check(f"the cover door corrects {words!r}", "golden-hour light" in low and not
          re.search(r"\b(grey|overcast|hazy|haze|cloudy|midday|noon|sunshine|blue sky|blue sunny)\b", low), o)
check("the old 28 Dec standing line is taken out, not doubled",
      "midday" not in R.apply_rules("Two racehorses gallop. Bright, clear midday sunshine under a vivid, clear blue sky, "
                                    "crisp true colours, generously exposed.")[0].lower())
check("a grey HORSE is left alone", "a grey" in R.sunny_light("A bay and a grey gallop under a golden sky.")[0])
check("indoors is never given a sky", " sky" not in R.apply_rules("A man at a kitchen table with a form guide.")[0])
for sub in ("Four greyhounds race on sand.", "A pacer and its sulky on a harness racing track."):
    o = R.apply_rules(sub + " Warm golden-hour light.")[0]
    check("greyhound and harness keep their light", "golden-hour" in o and "glowing from gold" not in o, o)
again = R.apply_rules(out)[0]
check("correcting twice changes nothing", again == out)
check("the writer is told golden hour, never grey",
      R.LIGHTING_OUTDOOR in R.commission_brief() and "midday sunshine" not in R.commission_brief())
check("the second try for a grey cover asks for gold, and survives the clean-up",
      R.sunny_light(P.RealProvider.SKY_AGAIN)[0] == P.RealProvider.SKY_AGAIN and "midday" not in P.RealProvider.SKY_AGAIN)

def sky(rgb, turf=(70, 140, 50)):
    a = np.zeros((300, 200, 3), np.uint8); a[:150] = rgb; a[150:] = turf
    return Image.fromarray(a)
check("a bright blue sky passes", S.verdict(S.measure(sky((95, 165, 230)))) is None)
check("a grey sky fails", S.verdict(S.measure(sky((190, 195, 200)))))
check("a clear pale blue sky passes (A38)", S.verdict(S.measure(sky((181, 207, 223)))) is None)
check("a clear, very pale blue sky passes", S.verdict(S.measure(sky((209, 223, 235)))) is None)
check("a dull blue-grey sky fails", S.verdict(S.measure(sky((165, 178, 192)))))
check("a white haze fails", S.verdict(S.measure(sky((222, 228, 235)))))
def cloudy(rows=40, wide=120):
    a = np.asarray(sky((181, 207, 223))).copy(); a[20:20 + rows, :wide] = (214, 214, 216)
    return Image.fromarray(a)
m = S.measure(cloudy())                       # 31 Dec 2026: a little light cloud is fine
check("a pale sky with a little light cloud passes", S.verdict(m) is None, m)
check("  and is noted as a maybe", S.maybe(m) and "look at it" in S.maybe(m), m)
check("a pale sky heavily clouded fails", S.verdict(S.measure(cloudy(120, 180))))
check("a clear blue sky is not noted", S.maybe(S.measure(sky((95, 165, 230)))) is None)
check("a grey sky is never a maybe", S.maybe(S.measure(sky((190, 195, 200)))) is None)
little = np.asarray(sky((250, 200, 110))).copy(); little[30:55, 20:150] = (232, 226, 218)
m = S.measure(Image.fromarray(little))
check("a golden sky with a little light cloud passes", S.verdict(m) is None, m)
for n in ("finish", "fence", "paddock", "walkout"):      # Jodie's four, 31 Dec 2026
    f = Path(__file__).parent / "testdata/sky" / f"golden-{n}.jpg"
    v = S.picture(f)
    check(f"her golden-hour picture '{n}' passes", v is None, v)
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
                       (70, "ebook/cover-src/hero-a.png", True),     # broken cloud: a maybe since 31 Dec
                       (70, "ebook/cover-src/hero-b.png", False),
                       (71, "docs/cover-touch-up/hero-b-no-numbers.png", False)):
        p = next(episode_dir(n, PP).glob(f)); v = S.clip(p) if p.suffix == ".mp4" else S.picture(p)
        check(f"real: {p.parts[3]} {p.stem[:40]} {'passes' if good else 'stops'}", (v is None) == good, v)
if episode_dir(74, PP).is_dir() and episode_dir(73, PP).is_dir():
    for n, f in ((74, "broll/broll-a-farrier*.mp4"), (73, "broll/broll-a-chestnut-stepping-down-the-ramp*.mp4")):
        for p in episode_dir(n, PP).glob(f):
            v = S.clip(p); check(f"real: EP{n} {p.stem[:40]} passes, its sky is blue", v is None, v)
def graded(*stops):
    """A sky that runs smoothly through these colours, top to horizon."""
    a = np.asarray(sky((0, 0, 0))).copy().astype(float)
    at = np.linspace(0, 1, len(stops))
    for c in range(3):
        a[:150, :, c] = np.interp(np.linspace(0, 1, 150), at, [s[c] for s in stops])[:, None]
    return a
def says(a):
    return S.verdict(S.measure(Image.fromarray(a.astype(np.uint8))))
for name, rgb in (("gold", (250, 200, 110)), ("amber", (245, 165, 70)), ("pale gold", (253, 225, 180)),
                  ("peach", (237, 193, 163))):
    check(f"a clear {name} sky passes", S.verdict(S.measure(sky(rgb))) is None, S.measure(sky(rgb)))
gold_blue = graded((95, 150, 215), (200, 215, 225), (240, 225, 195), (250, 190, 110))
check("a clear gold-to-blue sky passes", says(gold_blue) is None, says(gold_blue))
check("a grey overcast sky fails", S.verdict(S.measure(sky((200, 200, 198)))))
check("a warm grey, dull sky fails", S.verdict(S.measure(sky((170, 150, 130)))))
check("a washed-out golden haze fails", S.verdict(S.measure(sky((240, 232, 218)))))
check("a white sky with a little warmth fails", S.verdict(S.measure(sky((250, 242, 228)))))
def clouded(img, box, colour):
    """A soft-edged cloud laid over a sky: a real cloud has no hard rim."""
    m = Image.new("L", img.size, 0); ImageDraw.Draw(m).rectangle(box, fill=255)
    return Image.composite(Image.new("RGB", img.size, colour), img, m.filter(ImageFilter.GaussianBlur(8)))
c = S.verdict(S.measure(clouded(sky((250, 200, 110)), (-20, 25, 135, 95), (200, 196, 192))))
check("a golden sky with grey cloud across most of it fails", c)
g = S.verdict(S.measure(clouded(Image.fromarray(gold_blue.astype(np.uint8)), (30, 10, 165, 70), (190, 188, 186))))
check("a gold-to-blue sky with grey cloud across it fails", g)
h = np.asarray(sky((250, 200, 110))).copy(); h[:150, 130:] = (225, 226, 230)
check("a white horse against a golden sky is not a grey sky", S.verdict(S.measure(Image.fromarray(h))) is None)
check("a blue sky that runs down into grey haze fails", says(graded((95, 165, 230), (190, 200, 210), (205, 205, 205), (200, 198, 196))))
def one(n, f):
    return next(episode_dir(n, PP).glob(f))
if all(episode_dir(n, PP).is_dir() for n in (29, 34, 46, 50, 62, 67, 68)):
    for n, f, good in ((34, "hero-a", True), (29, "hero-b", True), (46, "hero-b", True), (62, "hero-b", True),
                       (67, "hero-b", True), (68, "hero-b", True), (50, "hero-a", False), (50, "hero-b", False)):
        v = S.picture(one(n, f"ebook/cover-src/{f}.png"))
        check(f"real golden-hour: EP{n} {f} {'passes' if good else 'stops'}", (v is None) == good, v)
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
check("  with a stronger sky line, and the grey one kept", P.RealProvider.SKY_AGAIN in st["p"] and (d / "hero-a-grey-sky.png").is_file())
st, _ = covers((190, 195, 200))
check("grey twice asks a person, and does not keep spending", st["made"] == 1 and "Cover A" in (st["flag"] or ""), st)

for f in ("author_title_card.py", "../assets/youtube-thumbnail-template.html"):
    t = (Path(L.__file__).parent / f).read_text(encoding="utf-8")
    check(f"{Path(f).name}: the standard shade is warm, not navy or black",
          "82,34,4" in t and "rgba(6,28,62" not in t and "8,10,14,0.94" not in t and "15,15,15,0.90" not in t)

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
