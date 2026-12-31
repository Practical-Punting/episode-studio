"""IS THE SKY CLEAR? — the measured half of Jodie's golden-hour rule (30 Dec 2026, A54).

Every horse episode's cover, title card and thumbnail, and every outdoor racing clip, is golden
hour under a CLEAR sky: gold, amber, gold rising to blue, or blue. Never grey, cloudy, dull or
hazy. A clear, sunny, PALE blue sky PASSES (A38). The prompt asks for it
(`broll_prompt_rules.LIGHTING_OUTDOOR`); this looks at what came back.

HOW. The sky is what you reach coming DOWN FROM THE TOP EDGE through bright, smooth pixels
that are not green. No sky in view is NOT a pass or a fail: many good racing clips are shot
down onto the turf, and there is nothing to judge.

THE NUMBERS ARE MEASURED on real pictures, blue minus red, 0-255:
    BLUE (28 Dec)  the two covers Jodie approved 131 and 137; EP60 B and EP63 A 63 and 76
    PALE (29 Dec)  blue ALL OVER and bright: "even" is the least blue tenth, "bright" the blue channel
                   EP72 three horses, kept ... lift 41, even 30, bright 223   passes
                   EP70 A, broken cloud ...... lift 42, even  7               stops
                   EP70 B and EP71 B ......... lift 21 and 18, even below 0   stops
    GOLD (30 Dec)  red minus blue 48 to 80, and coloured all over (least coloured tenth 0.14 to
                   0.29): covers of EP46, EP52, EP62, EP67, EP68. Cream cloud and haze: 0.09 and under.
    GOLD TO BLUE   clear blue at the top, clearly warm at the bottom, and each row even across
                   (80th-percentile spread 33 to 34 on EP16, EP29, EP34; a clouded one, EP68 A, 50).
A MAYBE PASSES, WITH A NOTE IN THE LOG (Jodie, 31 Dec 2026): she sees every cover when she picks
one, so a remake is never paid for on a maybe.
    pale blue warming to gold, or a little light cloud: blueness 23 and up, least blue -6 and up,
        brightness 210 and up. Kept: finish 26/0/223, friends at the fence 47/10/216. Stopped:
        EP70 B 21/-9/208, EP71 B 18/-5/218. EP70 A (42/7/231, broken cloud) NOW PASSES: it is
        bluer and brighter than the finish picture she ruled good, so nothing measured here
        can stop one and keep the other.
    mostly gold with a little light cloud: warm, and coloured over four fifths of it.
It never decides anything about greyhound or harness pictures: callers ask
`broll_prompt_rules.wants_a_golden_sky(prompt)` first.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

BLUE_LIFT_MIN = 55       # median blue-minus-red across the sky
PALE_LIFT_MIN = 20       # a clear pale sky is at least this blue ...
PALE_EVEN_MIN = 15       # ... and this blue even where it is least blue (cloud and haze are not) ...
PALE_BRIGHT_MIN = 215    # ... and this bright (a dull sky is not)
SKY_BRIGHT_MIN = 0.55    # darker than this is a tree line or a stand, not a sunny sky
SKY_IN_VIEW = 0.04       # share of the whole frame, below which there is no sky to judge
PATCH_EVEN_MIN = 40      # a patch of sky is trusted on its own only when it is clear blue all over
WARM_MIN = 45            # a gold or amber sky: red minus blue, the median ...
WARM_SAT_MIN = 0.12      # ... coloured even where it is least coloured (white, grey and cloud are not) ...
WARM_BRIGHT_MIN = 200    # ... and bright (a dull brown sky is not)
BLEND_TOP_MIN = 35       # gold-to-blue: this blue at the top ...
BLEND_BOTTOM_MIN = 40    # ... this warm at the bottom ...
BLEND_SPREAD_MAX = 35    # ... and each row this even across (cloud is not)
BLEND_BRIGHT_MIN = 185   # ... and bright, allowing for the deep blue at the top
MAYBE_LIFT_MIN = 23      # a maybe, let through with a note: this blue ...
MAYBE_EVEN_MIN = -6      # ... with no more than a soft warm or cloudy part ...
MAYBE_BRIGHT_MIN = 210   # ... and bright
WARM_PATCH_SHARE = 0.5   # a gold patch speaks for the sky only when it is most of it: gold beside
                         # a white horse, not the clear corner of a clouded sky


def _clear_gold(rgb) -> bool:
    """Are these sky pixels (N x 3) a clear gold or amber all over?"""
    top = rgb.max(1)
    sat = (top - rgb.min(1)) / np.maximum(top, 1)
    return bool(np.median(rgb[:, 0] - rgb[:, 2]) >= WARM_MIN
                and np.percentile(sat, 10) >= WARM_SAT_MIN and np.median(top) >= WARM_BRIGHT_MIN)


def _sky_mask(a, pale_is_sky=False):
    """What is reached coming down from the top edge through bright, smooth pixels that are not
    green. `pale_is_sky`: where gold fades into blue the sky passes through a cream that leans
    faintly green, which is not turf."""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    grey = a.mean(2)
    step = np.abs(np.diff(grey, axis=0, prepend=grey[:1]))
    green = (g > b + 6) & (g >= r)
    if pale_is_sky:
        green &= ~((a.min(2) >= 180) & (g - b <= 30))
    ok = (a.max(2) / 255 > SKY_BRIGHT_MIN) & (step < 12) & ~green
    return np.logical_and.accumulate(ok, axis=0)


def _gold_to_blue(a) -> bool:
    """Blue above, gold at the horizon, and no cloud across it."""
    sky = _sky_mask(a, pale_is_sky=True)
    lift = a[..., 2] - a[..., 0]
    ys = np.nonzero(sky)[0]
    if not ys.size:
        return False
    top = lift[sky][ys <= np.percentile(ys, 20)]
    bottom = lift[sky][ys >= np.percentile(ys, 80)]
    spread = [np.percentile(lift[y][sky[y]], 90) - np.percentile(lift[y][sky[y]], 10)
              for y in range(a.shape[0]) if sky[y].sum() > 20]
    return bool(spread and np.median(top) >= BLEND_TOP_MIN and -np.median(bottom) >= BLEND_BOTTOM_MIN
                and np.percentile(spread, 80) <= BLEND_SPREAD_MAX
                and np.median(a.max(2)[sky]) >= BLEND_BRIGHT_MIN)


def _clear_patch(sky, lift, a) -> bool:
    """Is one side-by-side patch of this clear blue or gold all over, and big enough to be the sky?

    A white horse's side (EP74's farrier) and a white float's door (EP73) also run to the top of
    the frame, bright and smooth, and were read as grey sky. Something solid is parted from the sky
    by a gap or a sudden change of colour. Cloud is not: it fades, so it stays in one patch with
    the blue round it and is still stopped. Of 87 real pictures only those two clips changed."""
    cuts = [0]
    for x in range(1, sky.shape[1]):
        near = max(0, x - 3)
        both = sky[:, x] & sky[:, near]
        jump = np.median(np.abs(lift[both, x] - lift[both, near])) if both.any() else 99
        if sky[:, x].sum() < 3 or sky[:, x - 1].sum() < 3 or jump > 25:
            cuts.append(x)
    for p, q in zip(cuts, cuts[1:] + [sky.shape[1]]):
        here = lift[:, p:q][sky[:, p:q]]
        if here.size < SKY_IN_VIEW * sky.size:
            continue
        if np.median(here) >= BLUE_LIFT_MIN and np.percentile(here, 10) >= PATCH_EVEN_MIN:
            return True
        if here.size >= WARM_PATCH_SHARE * sky.sum() and _clear_gold(a[:, p:q][sky[:, p:q]]):
            return True
    return False


def measure(im: Image.Image) -> dict:
    """{'share': how much of the frame is sky, 'lift': how blue it is, 'even': how blue where it
    is least blue, 'bright': its blue channel, 'golden': a clear gold, amber or gold-to-blue}."""
    im = im.convert("RGB")
    im.thumbnail((320, 320))
    a = np.asarray(im).astype(float)
    r, b = a[..., 0], a[..., 2]
    sky = _sky_mask(a)
    share = float(sky.mean())
    mostly_gold = False
    if sky.any():
        px = a[sky]
        top = px.max(1)
        sat = (top - px.min(1)) / np.maximum(top, 1)
        mostly_gold = bool(np.median(px[:, 0] - px[:, 2]) >= WARM_MIN
                           and np.percentile(sat, 20) >= WARM_SAT_MIN and np.median(top) >= WARM_BRIGHT_MIN)
    some = sky.any()
    lift = (b - r)[sky]
    return {"share": round(share, 3), "clear_patch": _clear_patch(sky, b - r, a),
            "golden": bool(some and (_clear_gold(a[sky]) or _gold_to_blue(a))),
            "lift": round(float(np.median(lift))) if some else 0,
            "even": round(float(np.percentile(lift, 10))) if some else 0,
            "bright": round(float(np.median(b[sky]))) if some else 0,
            "mostly_gold": mostly_gold}


def _clear(m: dict) -> bool:
    """Clearly fine, or no sky in view to judge."""
    if m["share"] < SKY_IN_VIEW or m["lift"] >= BLUE_LIFT_MIN or m.get("clear_patch") or m.get("golden"):
        return True
    return bool(m["lift"] >= PALE_LIFT_MIN and m["even"] >= PALE_EVEN_MIN
                and m["bright"] >= PALE_BRIGHT_MIN)     # clear, sunny and pale: Jodie keeps these (A38)


def maybe(m: dict) -> str | None:
    """A borderline sky, let through: what to write in the log. None for a clear pass or a grey one."""
    if _clear(m) or not (m.get("mostly_gold") or (
            m["lift"] >= MAYBE_LIFT_MIN and m["even"] >= MAYBE_EVEN_MIN and m["bright"] >= MAYBE_BRIGHT_MIN)):
        return None
    return (f"the sky is a maybe (a soft horizon or a little cloud), let through: look at it "
            f"(blueness {m['lift']}, least blue part {m['even']}, brightness {m['bright']})")


def verdict(m: dict) -> str | None:
    """None when it is fine, a maybe, or there is no sky in view; otherwise what is wrong."""
    if _clear(m) or maybe(m):
        return None
    return (f"the sky is grey, cloudy, dull or hazy, not a clear gold or blue (blueness {m['lift']}, "
            f"least blue part {m['even']}, brightness {m['bright']})")


_NOTED: set[str] = set()


def _judge(m: dict, path) -> str | None:
    """The verdict, writing a maybe into the log once."""
    why = maybe(m)
    if why:
        line = f"    sky check: {Path(path).name}: {why}"
        if line not in _NOTED:
            _NOTED.add(line)
            print(line, flush=True)
    return verdict(m)


def picture(path) -> str | None:
    with Image.open(path) as im:
        return _judge(measure(im), path)


def clip(path, at=(0.5, 2.0, 4.0)) -> str | None:
    """The worst of a few frames. A clip that cannot be read RAISES: never a pass."""
    seen, worst = 0, None
    with tempfile.TemporaryDirectory() as t:
        for i, s in enumerate(at):
            f = Path(t) / f"{i}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(s), "-i", str(path),
                            "-frames:v", "1", "-vf", "scale=320:-1", str(f)],
                           capture_output=True, timeout=120)
            if not f.is_file():
                continue                     # the clip is shorter than this
            seen += 1
            with Image.open(f) as im:
                worst = worst or _judge(measure(im), path)
    if not seen:
        raise RuntimeError(f"no picture could be read from {Path(path).name}")
    return worst


if __name__ == "__main__":
    for p in sys.argv[1:]:
        bad = clip(p) if p.lower().endswith(".mp4") else picture(p)
        print(("GREY  " if bad else "ok    ") + p + (f" — {bad}" if bad else ""))
