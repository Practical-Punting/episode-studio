#!/usr/bin/env python3
"""cloth_clean.py — paint a number off a saddlecloth, for free, before anybody pays for a remake.

Jodie, 29 Dec 2026 (ruling A45): EP73 and EP74 spent most of their credits remaking clips that came
back marked again, and both were rescued by hand by painting the cloth plain. This does that by itself:

    find the plain cloth colour in each frame, fill the marks from that same cloth, follow it from
    frame to frame, then MEASURE the result and say whether it is clean enough to use.

    clean(src, seeds, out) -> [] when the new clip is good, else plain reasons it is not
    seeds: [(where in the clip, 0 to 1, (x0, y0, x1, y1) as fractions of the picture)], one for each
           saddlecloth in each picture it was seen in. A rough box is enough.

It only ever writes `out`. The clip it was given is never changed. `clean` failing is an ordinary
answer: the caller goes on to a spare or a remake, exactly as before.
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd
from scipy.spatial import ConvexHull, QhullError

SOFT = 3                         # pixels a painted patch is grown by, to take in a mark's soft rim
SEARCH = 14                      # how far a cloth may move between two frames, in pixels
COLOUR = 15.0                    # how far (Lab a and b) a pixel may be from the cloth's own colour
BOX = np.ones((3, 3), bool)


class CannotClean(Exception):
    """This clip is not one that can be painted. Not a fault: the caller remakes it instead."""


# ── pictures in and out ───────────────────────────────────────────────────────
def read(src: Path):
    import av                                                          # noqa: PLC0415
    with av.open(str(src)) as c:
        rate = c.streams.video[0].average_rate
        got = [f.to_ndarray(format="rgb24") for f in c.decode(video=0)]
    if len(got) < 10:
        raise CannotClean("the clip would not open")
    return np.stack(got), rate


def write(frames, rate, src: Path, out: Path) -> None:
    n, h, w, _ = frames.shape
    with tempfile.TemporaryDirectory() as t:
        raw = Path(t) / "f.rgb"
        frames.tofile(raw)
        got = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(rate),
             "-i", str(raw), "-i", str(src), "-map", "0:v", "-map", "1:a?", "-c:a", "copy",
             "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709",
             "-color_trc", "bt709", "-c:v", "libx264", "-crf", "12", "-preset", "slow", "-pix_fmt", "yuv420p",
             "-movflags", "+faststart", str(out)], capture_output=True, text=True, timeout=600)
    if got.returncode or not out.is_file():
        raise CannotClean("the painted clip could not be saved")


def lab(rgb):
    c = np.asarray(rgb, np.float32) / 255
    c = np.where(c > .04045, ((c + .055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]], np.float32)
    f = np.cbrt(np.maximum(xyz / np.array([.9505, 1, 1.089], np.float32), 1e-5))
    f = np.where(f > .2069, f, (f ** 3) * 7.787 + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


# ── finding the cloth ─────────────────────────────────────────────────────────
def cloth_colour(patch, no):
    """The colour most of a saddlecloth is: the fullest patch of colour near the middle of its box."""
    h, w = patch.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    weight = np.exp(-(((yy - h / 2) / (h * .4)) ** 2 + ((xx - w / 2) / (w * .4)) ** 2)).ravel()
    p = patch.reshape(-1, 3)
    # Brown is horse, and black is boot, girth and saddle: neither is ever the cloth here.
    hue, sat = np.degrees(np.arctan2(p[:, 2], p[:, 1])) % 360, np.hypot(p[:, 1], p[:, 2])
    horse = (p[:, 0] < 58) & (hue > 32) & (hue < 85) & (sat < 48)
    weight = np.where((p[:, 0] < 24) | horse | no.ravel(), 0, weight)
    if weight.sum() < 1:
        raise CannotClean("no plain cloth could be found")
    bins = np.clip(((p[:, 1:] + 100) / 6).astype(int), 0, 34)
    hist = np.zeros((35, 35))
    np.add.at(hist, (bins[:, 0], bins[:, 1]), weight)
    hist = nd.gaussian_filter(hist, .8)
    a, b = np.unravel_index(hist.argmax(), hist.shape)
    mid = np.array([a, b]) * 6 - 97
    near = (np.hypot(*(p[:, 1:] - mid).T) < 12) & (weight > 0)
    return np.median(p[near], 0)


def cloth_pixels(L, colour):
    d = np.hypot(L[..., 1] - colour[1], L[..., 2] - colour[2])
    white = np.hypot(colour[1], colour[2]) < 14
    if white:
        return (d < 13) & (L[..., 0] > colour[0] - 24)
    # Strong colours fade towards grey in glare and shade, so the hue matters more than the strength.
    want, have = np.arctan2(colour[2], colour[1]), np.arctan2(L[..., 2], L[..., 1])
    turn = np.abs(np.angle(np.exp(1j * (want - have))))
    sat = np.hypot(L[..., 1], L[..., 2])
    full = np.hypot(colour[1], colour[2])
    return ((d < COLOUR) | ((turn < .19) & (sat > full * .55))) & (L[..., 0] > colour[0] - 30)


def biggest(mask, near=None):
    lbl, n = nd.label(mask, BOX)
    if not n:
        return np.zeros_like(mask)
    score = np.bincount(lbl.ravel(), None if near is None else near.ravel().astype(float), n + 1)
    score[0] = 0
    return (lbl == score.argmax()) if score.max() > 0 else np.zeros_like(mask)


def hull(mask):
    ys, xs = np.nonzero(mask)
    try:
        h = ConvexHull(np.c_[xs, ys])
    except (QhullError, ValueError):
        return mask
    im = Image.new("1", mask.shape[::-1])
    ImageDraw.Draw(im).polygon([(int(xs[i]), int(ys[i])) for i in h.vertices], fill=1, outline=1)
    return np.array(im)


def sky(frame):
    """The sky: the smooth area that comes down from the top of the picture. A white cloth is so close
    to it in colour that it has to be told apart by where it is."""
    small = nd.gaussian_filter(frame[::2, ::2].astype(np.float32), (1, 1, 0))
    edge = np.max([nd.gaussian_gradient_magnitude(small[..., k], .8) for k in range(3)], 0)
    lbl, _ = nd.label(edge < 5)
    top = np.unique(lbl[0])
    up = np.isin(lbl, top[top > 0])
    if up.mean() < .02:
        return np.zeros(frame.shape[:2], bool)
    up = nd.binary_dilation(up, BOX, 2)
    return np.repeat(np.repeat(up, 2, 0), 2, 1)[:frame.shape[0], :frame.shape[1]]


def marks_on(cloth, hint=None, soft=None, boot=None):
    """(marks, whole cloth, what is in front of or round it).

    A number is drawn in STROKES, which are thin. A boot, a girth, a saddle and the horse itself are
    thick. So whatever is not cloth and is too thick to be a stroke is left alone, with its edges, and
    what is left inside the cloth's outline is the number, even where it runs into the boot.
    `hint` is where the mark is known to be from the frames either side, in the mark's own colour, and
    `soft` is every pixel part way between that colour and the cloth's: a mark's blurred rim. `boot` is what the
    frames either side agree is in front of the cloth or round it."""
    whole = hull(cloth)
    other = ~cloth
    r = max(3, round(.075 * np.sqrt(whole.sum())))
    core = nd.distance_transform_edt(np.pad(other, r, constant_values=True))[r:-r, r:-r] > r
    # A boot comes in from outside the cloth. A solid piece wholly inside it is part of the number.
    lbl, n = nd.label(core, BOX)
    out = nd.binary_dilation(~whole, BOX, r + 1)
    core &= np.isin(lbl, np.unique(lbl[out & core]))
    thick = nd.distance_transform_edt(~core) <= r + 1.5 if core.any() else core
    if hint is not None:
        hint = hint & nd.binary_erosion(whole, BOX, 3)          # the cloth's own trim is not the number
        thick = (thick & ~nd.binary_dilation(hint, BOX, 4)) | (boot & thick)
    left = whole & other & ~thick
    lbl, n = nd.label(left, BOX)
    out = np.zeros_like(cloth)
    beside = nd.binary_dilation(thick, BOX, 1) | ~nd.binary_erosion(whole, BOX, 1)
    for i in range(1, n + 1):
        c = lbl == i
        edge = c & ~nd.binary_erosion(c)
        # A sliver lying along the boot or the cloth's own edge is that thing's edge, not a mark.
        if c.sum() >= 8 and (edge & beside).sum() <= .5 * edge.sum():
            out |= c
    if hint is not None:
        out |= other & hint
        out |= nd.binary_dilation(out, BOX, 3) & other & soft & nd.binary_erosion(whole, BOX, 3)
    # specks the cuts above left beside the number go with it
    near = nd.binary_dilation(out, BOX, 3)
    for i in range(1, n + 1):
        c = lbl == i
        if (c & near).any() and c.sum() < .5 * max(1, out.sum()) and not (boot is not None and (c & boot).sum() > .3 * c.sum()):
            out |= c
    return out, whole, thick & ~out


# ── following it ──────────────────────────────────────────────────────────────
# Each cloth is worked on through a small window that travels with it, so the same place in the window
# is the same place on the cloth in every frame.
class Cloth:
    def __init__(self, frames, start: int, box, cuts=(), skies=None):
        self.frames, self.start, self.cuts = frames, start, cuts
        self.skies = {} if skies is None else skies          # shared: worked out once a frame
        n, H, W = frames.shape[:3]
        x0, y0, x1, y1 = box[0] * W, box[1] * H, box[2] * W, box[3] * H
        if y1 - y0 < 12 or x1 - x0 < 12:
            raise CannotClean("the saddlecloth is too small to work on")
        self.pad = int(max(24, .45 * max(y1 - y0, x1 - x0)))
        self.shape = (int(y1 - y0) + 2 * self.pad, int(x1 - x0) + 2 * self.pad)
        self.at = {start: (int(y0) - self.pad, int(x0) - self.pad)}
        p = self.pad
        seed = np.zeros(self.shape, bool)
        seed[p:-p, p:-p] = True
        self.colour = cloth_colour(lab(self.window(start)[0])[p:-p, p:-p], ~self.window(start)[1][p:-p, p:-p])
        self.cloth, self.marks, self.whole, self.thick, self.soft, self.ink = {}, {}, {}, {}, {}, None
        first = self.cut(start, seed, nd.binary_dilation(seed, BOX, max(6, p // 3)))
        if first.sum() < 150 or first.sum() < .08 * seed.sum():
            raise CannotClean("no plain cloth could be found")
        self.cloth[start] = first
        self.follow(1)
        self.follow(-1)
        self.find_marks()

    def window(self, i, at=None):
        """(the window's pixels, which of them are really in the picture and are not sky)"""
        oy, ox = at or self.at[i]
        _, H, W = self.frames.shape[:3]
        ys, xs = np.arange(self.shape[0]) + oy, np.arange(self.shape[1]) + ox
        real = ((ys >= 0) & (ys < H))[:, None] & ((xs >= 0) & (xs < W))[None]
        if i not in self.skies:
            self.skies[i] = sky(self.frames[i])
        near = np.clip(ys, 0, H - 1)[:, None], np.clip(xs, 0, W - 1)[None]
        return self.frames[i][near], real & ~self.skies[i][near]

    def cut(self, i, near, limit):
        rgb, real = self.window(i)
        m = cloth_pixels(lab(rgb), self.colour) & limit & real
        m = nd.binary_opening(m, BOX, 1)                        # so a rail or a sleeve does not join on
        main = biggest(m, near)
        # A number can cut a cloth into pieces, so the other pieces count too, where the cloth was.
        lbl, k = nd.label(m, BOX)
        size, inside = np.bincount(lbl.ravel(), None, k + 1), np.bincount(lbl.ravel(), near.ravel().astype(float), k + 1)
        for j in range(1, k + 1):
            if size[j] > .02 * main.sum() and inside[j] > .6 * size[j]:
                main = main | (lbl == j)
        return main

    def follow(self, step):
        i, size0 = self.start + step, self.cloth[self.start].sum()
        while 0 <= i < len(self.frames) and max(i, i - step) not in self.cuts:
            was = self.cloth[i - step]
            oy, ox = self.at[i - step]
            a = self.window(i - step)[0].mean(-1)
            ys, xs = np.nonzero(hull(was))
            box = (max(ys.min(), SEARCH), max(xs.min(), SEARCH),
                   min(ys.max() + 1, a.shape[0] - SEARCH), min(xs.max() + 1, a.shape[1] - SEARCH))
            dy, dx = shift_between(a, self.window(i, (oy, ox))[0].mean(-1), box)
            self.at[i] = (oy + dy, ox + dx)
            near = hull(was)
            m = self.cut(i, near, nd.binary_dilation(near, BOX, 5))
            if m.sum() < max(60, .12 * size0) or m.sum() < .4 * was.sum():
                del self.at[i]                              # gone behind something, or out of the picture
                return
            self.cloth[i] = m
            i += step

    def find_marks(self):
        order = sorted(self.cloth)
        for i in order:
            self.marks[i], self.whole[i], self.thick[i] = marks_on(self.cloth[i])
        # A number is there all the time. Where a good part of the frames round this one have a mark,
        # the same colour in that same place is the mark too, even when it runs into a boot or an edge.
        # The colour matters: a tail or a boot that swings across the number is not the number.
        labs = {i: lab(self.window(i)[0]) for i in order}
        for _ in range(2):
            some = [labs[i][self.marks[i]] for i in order if self.marks[i].any()]
            if not some:
                return
            ink = np.concatenate(some)
            tones = ink[np.linspace(0, len(ink) - 1, min(len(ink), 4000)).astype(int)]
            mid = self.ink = np.median(tones, 0)
            far = max(18, np.percentile(np.linalg.norm(tones - mid, axis=1), 85))
            now, thick = {}, {}
            self.soft = {}
            for i in order:
                near = [self.marks[j] for j in range(i - 8, i + 9) if j in self.marks and j != i]
                hint = np.sum(near, 0) >= max(2, .3 * len(near)) if near else np.zeros(self.shape, bool)
                boot = np.sum([self.thick[j] for j in range(i - 8, i + 9) if j in self.marks and j != i], 0) > .7 * len(near)
                off, way = labs[i] - mid, self.colour - mid
                hint = nd.binary_dilation(hint, BOX, 2) & ~boot & (np.linalg.norm(off, axis=-1) < far)
                along = np.clip(off @ way / (way @ way), 0, 1)[..., None]
                soft = self.soft[i] = np.linalg.norm(off - along * way, axis=-1) < 14
                now[i], self.whole[i], thick[i] = marks_on(self.cloth[i], hint, soft, boot)
            self.marks, self.thick = now, thick


def jumps(frames) -> set[int]:
    """The frames where the picture jumps: nothing can be followed across one."""
    small = frames[:, ::12, ::12].astype(np.float32).mean(-1)
    d = np.abs(np.diff(small, axis=0)).mean((1, 2))
    return {i + 1 for i in range(len(d)) if d[i] > 6 and d[i] > 1.9 * np.median(d[max(0, i - 8):i + 9])}


def shift_between(a, b, box):
    """How far the cloth in `box` of picture a has moved in picture b."""
    y0, x0, y1, x1 = box
    if y1 - y0 < 8 or x1 - x0 < 8:
        return 0, 0
    t, best = a[y0:y1:2, x0:x1:2], (1e18, 0, 0)
    for dy in range(-SEARCH, SEARCH + 1):
        for dx in range(-SEARCH, SEARCH + 1):
            e = np.abs(t - b[y0 + dy:y1 + dy:2, x0 + dx:x1 + dx:2]).mean() + .02 * np.hypot(dy, dx)
            if e < best[0]:
                best = (e, dy, dx)
    return best[1], best[2]


# ── painting ──────────────────────────────────────────────────────────────────
def fill(rgb, c, m, w, thick, soft, grain):
    """The cloth as it would be with nothing on it: each painted pixel is made from the plain cloth
    round it, near cloth counting most, with the same faint grain. Returns (pixels, how much of each)."""
    f = rgb.astype(np.float32)
    patch = nd.binary_dilation(m, BOX, SOFT) & w & ~(thick & ~m) & (c | m | soft)   # never over the boot or the horse
    good = (c & ~nd.binary_dilation(m, BOX, SOFT + 1) & nd.binary_erosion(w, BOX, 2)).astype(np.float32)
    if good.sum() < 60:
        raise CannotClean("there is not enough plain cloth to paint from")
    new, have = np.zeros_like(f), np.zeros(f.shape[:2], np.float32)
    for s in (4, 9, 20, 60):
        g = nd.gaussian_filter(good, s)
        part = nd.gaussian_filter(f * good[..., None], (s, s, 0)) / np.maximum(g, 1e-6)[..., None]
        take = np.clip(g / .12, 0, 1) * (1 - have)
        new += part * take[..., None]
        have += take
    new = nd.gaussian_filter(new / np.maximum(have, 1e-6)[..., None], (2, 2, 0))
    fine = (f - nd.gaussian_filter(f, (1, 1, 0))).mean(-1)[good > 0]
    rough = min(1.6, 1.48 * np.median(np.abs(fine - np.median(fine))))
    a = np.maximum(np.clip(nd.gaussian_filter(patch.astype(np.float32), .9) * 1.15, 0, 1) * patch,
                   nd.binary_dilation(m, BOX, 1) & patch)[..., None]
    out = f * (1 - a) + (new + grain[..., None] * rough) * a
    return np.clip(out, 0, 255).round().astype(np.uint8), a[..., 0]


# ── is it good enough? ────────────────────────────────────────────────────────
DETAIL: dict = {}                # what the last check measured, for the log


def faults(shots) -> list[str]:
    """What a viewer would see wrong, measured on the painted pictures themselves.
    shots: [(cloth number, frame, painted window, cloth, marks, whole, the number's own colour)]"""
    left, blot, dots, bits, tones, seen = 0, 0, 0, 0, {}, 0
    for k, i, rgb, cloth, marks, whole, ink in shots:
        L = lab(rgb)
        keep = cloth & ~nd.binary_dilation(marks, BOX, SOFT + 2) & nd.binary_erosion(whole, BOX, 3)
        painted = nd.binary_dilation(marks, BOX, SOFT) & nd.binary_erosion(whole, BOX, 3)
        if keep.sum() < 40 or painted.sum() < 10:
            continue
        seen += 1
        base = np.median(L[keep], 0)
        # Not the cloth's colour and not covered: a piece of the number is still there.
        inner = nd.binary_erosion(whole, BOX, 4)
        zone = nd.binary_dilation(marks, BOX, 3)
        bits += (zone & inner & (np.linalg.norm(L - ink, axis=-1) < .4 * np.linalg.norm(base - ink))).sum() > 14
        odd = nd.binary_opening(inner & ~cloth_pixels(L, base) & ~marks, BOX, 1)
        lbl, n = nd.label(odd)
        for j in range(1, n + 1):
            c = lbl == j
            if (nd.binary_dilation(c, BOX, 3) & marks).any() and c.sum() > .06 * marks.sum() + 12 \
                    and (nd.binary_dilation(c, BOX, 2) & ~inner).sum() < 2.2 * np.sqrt(c.sum()):
                left += 1
                break
        # The rim of the patch: a step in brightness there is a smudged edge.
        rim = painted & cloth & ~nd.binary_erosion(painted, BOX, 2)
        step = nd.gaussian_gradient_magnitude(L[..., 0], 1)
        if rim.sum() > 10:
            blot += np.percentile(step[rim], 80) > 1.8 * np.percentile(step[keep], 85) + 2
        # Dots and scraps: what is left of a number's outline is far rougher than the cloth round it.
        fine = np.abs(L[..., 0] - nd.median_filter(L[..., 0], 5))
        dots += (fine[painted] > 9).mean() > .012 + 1.5 * (fine[keep] > 9).mean()
        tones[k, i] = L[painted].mean(0) - base
    jump = [np.abs(t - tones[k, i - 1]).max() for (k, i), t in tones.items() if (k, i - 1) in tones]
    # A patch that is there in one frame and not in the next is a blink, however well it is painted.
    on = {}
    for k, i, _, _, marks, whole, _ in shots:
        on.setdefault(k, {})[i] = marks.sum() / max(1, whole.sum())
    blink = sum(1 for f in on.values() for i in f if i + 1 in f and i - 1 in f
                and f[i] < .35 * min(f[i - 1], f[i + 1]) and min(f[i - 1], f[i + 1]) > .03)
    DETAIL.update(seen=seen, left=left, dots=int(dots), bits=int(bits), blot=int(blot), blink=blink,
                  jump=round(float(np.mean(np.array(jump or [0]) > 5)), 3))
    out = []
    if left > .05 * max(1, seen) or dots > .05 * max(1, seen) or bits > .02 * seen + 1:
        out.append("part of the number still shows")
    if blot > .15 * max(1, seen):
        out.append("the painted patch has a smudged edge")
    if blink or (jump and np.mean(np.array(jump) > 5) > .05):
        out.append("the painted patch flickers")
    return out


def clean(src: Path, seeds, out: Path) -> list[str]:
    """Paint every seeded cloth plain, write `out`, and return what is wrong with it. [] is good."""
    frames, rate = read(Path(src))
    n, H, W = frames.shape[:3]
    cloths, missed, cuts, skies = [], [], jumps(frames), {}
    for at, box in seeds:
        i = min(n - 1, max(0, round(at * n)))
        cy, cx = (box[1] + box[3]) / 2 * H, (box[0] + box[2]) / 2 * W
        if any(i in t.cloth and nd.binary_dilation(t.whole[i], BOX, 4)[
                tuple(np.clip((int(cy - t.at[i][0]), int(cx - t.at[i][1])), 0, np.array(t.shape) - 1))] for t in cloths):
            continue                                            # the same cloth, already being followed
        try:
            cloths.append(Cloth(frames, i, box, cuts, skies))
        except CannotClean as e:
            missed.append(str(e))
    if missed or not cloths:
        return missed or ["no saddlecloth was found to paint"]
    if not any(m.any() for t in cloths for m in t.marks.values()):
        return ["no mark could be picked out from the cloth"]
    after, shots = frames.copy(), []
    try:
        for k, t in enumerate(cloths):
            grain = nd.gaussian_filter(np.random.default_rng(7).normal(size=t.shape), .8).astype(np.float32)
            grain /= grain.std()
            for i, m in t.marks.items():
                if m.any():
                    rgb, a = fill(t.window(i)[0], t.cloth[i], m, t.whole[i], t.thick[i], t.soft[i], grain)
                    ys, xs = np.nonzero((a > 0) & t.window(i)[1])
                    after[i][ys + t.at[i][0], xs + t.at[i][1]] = rgb[ys, xs]
    except CannotClean as e:
        return [str(e)]
    write(after, rate, Path(src), Path(out))
    saved = read(Path(out))[0]                                  # judged as saved, not as it was in memory
    if len(saved) != n:
        return ["the painted clip did not save whole"]
    for k, t in enumerate(cloths):
        if t.ink is None:
            continue
        t.frames = saved
        shots += [(k, i, t.window(i)[0], t.cloth[i], t.marks[i], t.whole[i], t.ink) for i in t.marks]
    return faults(shots)
