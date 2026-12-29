"""IS THE SKY BLUE? — the measured half of Jodie's sunny-sky rule (28 and 29 Dec 2026).

Every horse episode's cover, title card and thumbnail, and every outdoor racing clip, needs
a clear, sunny blue sky, never grey, cloudy, dull or hazy. A clear, sunny, PALE blue sky PASSES
(Jodie, 29 Dec 2026, ruling A38: "I'm happy to keep the Pale Sky"). The prompt asks for it
(`broll_prompt_rules.LIGHTING_OUTDOOR`); this looks at what came back.

HOW. The sky is what you reach coming DOWN FROM THE TOP EDGE through bright, smooth pixels
that are not green. No sky in view is NOT a pass or a fail: many good racing clips are shot
down onto the turf, and there is nothing to judge.

THE NUMBERS ARE MEASURED (28 Dec 2026), blue minus red, 0-255:
    the two covers Jodie approved .............. 131 and 137
    genuinely blue covers, EP60 B and EP63 A ... 63 and 76
    the two covers she sent back, EP70 / EP71 .. 46 and 22
CLEAR AND PALE (29 Dec 2026) is told from grey and cloudy by being blue ALL OVER and bright:
"even" is the blueness of the least blue tenth of the sky, "bright" its blue channel.
    EP72 three horses (she kept it) . lift 41, even 30, bright 223   passes
    EP71 the field going away ....... lift 23, even 18, bright 235   passes
    EP70 A, broken cloud ............ lift 42, even  7               stops
    EP70 B and EP71 B, sent back .... lift 21 and 18, even below 0   stops
It never decides anything about greyhound or harness pictures: callers ask
`broll_prompt_rules.wants_a_blue_sky(prompt)` first.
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


def _clear_patch(sky, lift) -> bool:
    """Is one side-by-side patch of this clear blue all over, and big enough to be the sky?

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
        if (here.size >= SKY_IN_VIEW * sky.size and np.median(here) >= BLUE_LIFT_MIN
                and np.percentile(here, 10) >= PATCH_EVEN_MIN):
            return True
    return False


def measure(im: Image.Image) -> dict:
    """{'share': how much of the frame is sky, 'lift': how blue it is, 'even': how blue where it
    is least blue, 'bright': its blue channel}."""
    im = im.convert("RGB")
    im.thumbnail((320, 320))
    a = np.asarray(im).astype(float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    grey = a.mean(2)
    step = np.abs(np.diff(grey, axis=0, prepend=grey[:1]))
    ok = (a.max(2) / 255 > SKY_BRIGHT_MIN) & (step < 12) & ~((g > b + 6) & (g >= r))
    sky = np.logical_and.accumulate(ok, axis=0)
    share = float(sky.mean())
    some = sky.any()
    lift = (b - r)[sky]
    return {"share": round(share, 3), "clear_patch": _clear_patch(sky, b - r),
            "lift": round(float(np.median(lift))) if some else 0,
            "even": round(float(np.percentile(lift, 10))) if some else 0,
            "bright": round(float(np.median(b[sky]))) if some else 0}


def verdict(m: dict) -> str | None:
    """None when it is fine or there is no sky in view; otherwise what is wrong."""
    if m["share"] < SKY_IN_VIEW or m["lift"] >= BLUE_LIFT_MIN or m.get("clear_patch"):
        return None
    if (m["lift"] >= PALE_LIFT_MIN and m["even"] >= PALE_EVEN_MIN
            and m["bright"] >= PALE_BRIGHT_MIN):
        return None                          # clear, sunny and pale: Jodie keeps these (A38)
    return (f"the sky is grey, cloudy, dull or hazy, not a clear blue (blueness {m['lift']}, "
            f"least blue part {m['even']}, brightness {m['bright']})")


def picture(path) -> str | None:
    with Image.open(path) as im:
        return verdict(measure(im))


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
                worst = worst or verdict(measure(im))
    if not seen:
        raise RuntimeError(f"no picture could be read from {Path(path).name}")
    return worst


if __name__ == "__main__":
    for p in sys.argv[1:]:
        bad = clip(p) if p.lower().endswith(".mp4") else picture(p)
        print(("GREY  " if bad else "ok    ") + p + (f" — {bad}" if bad else ""))
