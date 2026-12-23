"""widen_hero.py — widen a PORTRAIT thumbnail hero to 16:9, leaving the person untouched.

    python engine/widen_hero.py <ep> [--outpaint-file PNG] [--feather-left PX]
                                [--feather-right PX] [--protect-left "y:x,..."]
                                [--protect-right "y:x,..."] [--dry-run]

WHY IT EXISTS (Jodie, 23 Dec 2026, EP65). Every cover hero is PORTRAIT (1696×2528) and the
thumbnail is 16:9, so `object-fit:cover` threw away 62% of the picture's height — and on
EP65 that cut the top of the woman's head and her hat off the most visible asset of the
episode. Her ruling (the same day, after seeing both): a thumbnail never crops a person's
head or hat. MOVE THE CROP FIRST — free and instant; EP65 shipped `hero_focus: "center 42%"`
on the original picture, not this tool's widened one. WIDEN ONLY IF NO CROP CAN FIT THE
WHOLE HEAD — so this refuses unless `--head-rows` shows no 16:9 crop can hold it — and a
widened picture must not cut off anyone else's head at its edges (edge crops are written
for that look). The rule is asked in every placement review (`providers.HEAD_RULE`).

WHAT IT DOES
  1. takes the PICKED hero (`ebook/cover-src/hero.png` — never modified);
  2. outpaints it to 16:9 on Higgsfield THROUGH `hf_guard.guarded_create` (the 110-credit
     ceiling; ~2 credits), or reuses `--outpaint-file`;
  3. REGISTERS the original inside the outpaint (scale + offset, no rotation) — measured,
     because the outpaint model does NOT keep the original's pixels: on EP65 it redrew the
     whole frame ~16% larger and changed her face by 12/255 on average;
  4. composes the wide hero at the ORIGINAL's scale: the outpaint supplies only the new
     sides, and the original's own pixels are pasted back exactly where they belong;
  5. blends a seam ONLY where told to: `--feather-left/right` (inside the original's edge),
     and `--protect-left/right` (the person's silhouette, per original row) so no blend
     ever reaches her. With neither, the seam is left hard — a visible seam is a thing a
     human sees and asks about; a blend through a face is not;
  6. PROVES every pixel of the original outside the blend zones is byte-identical, and
     REFUSES to write `thumbnail/hero.png` if it is not;
  7. writes seam crops + a small preview to `docs/widen-hero/` for the look, and
     `thumbnail/hero-wide.json` saying exactly what was done.

THE LOOK IS STILL HUMAN. Nothing here knows where a person is: the protect line is measured
by eye on a gridded crop (`--grid` writes one), and the seams are judged by eye. That is
deliberate (see providers.crop_report: a clever automatic guess is worse than a default a
human reviews).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

RATIO = 16 / 9
MARGIN = 25          # px kept clear on the inside of a protect line
YPAD = 30            # rows: a protect line is widened by its own max over ± this many rows
MAX_RESIDUAL = 30.0  # mean |diff| /255 over the overlap; above this the registration failed


class WidenError(Exception):
    """The hero could not be widened safely. Nothing was written to thumbnail/hero.png."""


# ── registration ────────────────────────────────────────────────────────────────
def register(orig: Image.Image, outp: Image.Image, lo=0.40, hi=1.20, step=0.005):
    """(s, dx, dy, peak): outp(x, y) ~= orig((x - dx)/s, (y - dy)/s). Phase correlation
    at each candidate scale, then a fine pass round the best. Grey, at half resolution."""
    o = orig.convert("L")
    r = outp.convert("L")
    F = 0.5
    rw, rh = int(r.size[0] * F), int(r.size[1] * F)
    R = np.asarray(r.resize((rw, rh), Image.LANCZOS), dtype=np.float64)
    R -= R.mean()

    def at(s):
        ow, oh = int(round(o.size[0] * s * F)), int(round(o.size[1] * s * F))
        if ow < 8 or oh < 8:
            return -1.0, 0.0, 0.0
        A = np.asarray(o.resize((ow, oh), Image.LANCZOS), dtype=np.float64)
        Hc, Wc = rh + oh, rw + ow
        cp = np.fft.rfft2(R, (Hc, Wc)) * np.conj(np.fft.rfft2(A - A.mean(), (Hc, Wc)))
        cp /= np.abs(cp) + 1e-9
        c = np.fft.irfft2(cp, (Hc, Wc))
        iy, ix = np.unravel_index(np.argmax(c), c.shape)
        iy = iy - Hc if iy > Hc // 2 else iy
        ix = ix - Wc if ix > Wc // 2 else ix
        return float(c.max()), ix / F, iy / F

    best = None
    for s in np.arange(lo, hi, step):
        pk, dx, dy = at(s)
        if best is None or pk > best[0]:
            best = (pk, float(s), dx, dy)
    s0 = best[1]
    for s in np.arange(s0 - 2 * step, s0 + 2 * step, step / 10):
        pk, dx, dy = at(s)
        if pk > best[0]:
            best = (pk, float(s), dx, dy)
    pk, s, dx, dy = best
    return s, dx, dy, pk


def residual(orig: Image.Image, outp: Image.Image, s, dx, dy) -> float:
    """Mean |diff| (0-255) between the registered original and the outpaint, over their
    overlap. Large means the outpaint is not the same picture in the same place."""
    W, H = outp.size
    ow, oh = int(round(orig.size[0] * s)), int(round(orig.size[1] * s))
    A = np.asarray(orig.convert("RGB").resize((ow, oh), Image.LANCZOS), dtype=np.float64)
    B = np.asarray(outp.convert("RGB"), dtype=np.float64)
    x0, y0 = int(round(dx)), int(round(dy))
    cx0, cy0, cx1, cy1 = max(x0, 0), max(y0, 0), min(x0 + ow, W), min(y0 + oh, H)
    if cx1 <= cx0 or cy1 <= cy0:
        return 255.0
    return float(np.abs(A[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0] - B[cy0:cy1, cx0:cx1]).mean())


# ── protect lines ───────────────────────────────────────────────────────────────
def parse_line(text: str | None):
    """"y:x,y:x,..." -> sorted [(y, x)], or None."""
    if not text:
        return None
    pts = []
    for part in text.split(","):
        y, x = part.strip().split(":")
        pts.append((int(y), int(x)))
    return sorted(pts)


def edge_per_row(pts, oh: int, side: str):
    """The protect line interpolated to every original row and widened by YPAD rows and
    MARGIN px towards the seam. Right side: the person's RIGHT edge (max). Left: LEFT edge."""
    ys, xs = zip(*pts)
    e = np.interp(np.arange(oh), ys, xs)
    if side == "right":
        return np.array([e[max(0, y - YPAD):y + YPAD + 1].max() for y in range(oh)]) + MARGIN, e
    return np.array([e[max(0, y - YPAD):y + YPAD + 1].min() for y in range(oh)]) - MARGIN, e


# ── composition ─────────────────────────────────────────────────────────────────
def count_bad_rows(changed, lz, rz) -> int:
    """Rows where a pixel of the original changed OUTSIDE its blend zones — i.e. between
    the left zone's end lz[i] and the right zone's start rz[i], where the person is.
    `changed` is (rows, original columns) booleans. The whole proof, in one place."""
    bad = 0
    for i in range(changed.shape[0]):
        c = np.nonzero(changed[i])[0]
        if c.size and np.any((c >= lz[i]) & (c < rz[i])):
            bad += 1
    return bad


def compose(orig: Image.Image, outp: Image.Image, s, dx, dy, *, feather_left=0,
            feather_right=0, protect_left=None, protect_right=None):
    """(wide image, report). See the module docstring, steps 4-6."""
    orig = orig.convert("RGB")
    ow, oh = orig.size
    W, H = outp.size
    OX = int(round(dx / s))                       # canvas x of the original's column 0
    top = int(np.ceil(-dy / s))                   # first original row the outpaint covers
    bottom = int(np.floor((H - dy) / s))          # last row it covers (exclusive)
    top, bottom = max(top, 0), min(bottom, oh)
    CH = bottom - top
    reach = int(np.floor((W - dx) / s)) + OX
    CW = int(round(CH * RATIO))
    if OX < 0 or CW > reach or OX + ow > CW:
        raise WidenError(f"the outpaint does not surround the original at 16:9 (original at "
                         f"x {OX}..{OX + ow}, canvas {CW} wide, outpaint reaches {reach}).")
    canvas = outp.convert("RGB").transform(
        (CW, CH), Image.AFFINE, (s, 0, dx - OX * s, 0, s, dy + top * s), resample=Image.BICUBIC)
    C0 = np.asarray(canvas, dtype=np.float64)
    C = C0.copy()
    band = np.asarray(orig.crop((0, top, ow, bottom)), dtype=np.float64)
    ob = np.asarray(orig.crop((0, top, ow, bottom)))
    rows = np.arange(top, bottom)
    xs = np.arange(ow)

    # per-row blend zones, in ORIGINAL columns: [0, lz) on the left, [rz, ow) on the right
    lz = np.full(CH, int(feather_left))
    rz = np.full(CH, ow - int(feather_right))
    if protect_left is not None:
        safe, _ = edge_per_row(protect_left, oh, "left")
        lz = np.minimum(lz, np.floor(safe[rows]).astype(int)).clip(0, ow)
    if protect_right is not None:
        safe, _ = edge_per_row(protect_right, oh, "right")
        rz = np.maximum(rz, np.ceil(safe[rows]).astype(int)).clip(0, ow)

    # the original, pasted whole; then each zone blended toward the outpaint at the edge
    x1 = min(OX + ow, CW)
    C[:, OX:x1] = band[:, :x1 - OX]
    for i in range(CH):
        if lz[i] >= 2:
            t = xs[:lz[i]] / (lz[i] - 1)
            w = (0.5 - 0.5 * np.cos(np.pi * t))[:, None]          # 0 at the edge -> 1
            cx = OX + xs[:lz[i]]
            C[i, cx] = w * band[i, :lz[i]] + (1 - w) * C0[i, cx]
        if ow - rz[i] >= 2:
            z = rz[i]
            t = (xs[z:] - z) / (ow - 1 - z)
            w = (0.5 + 0.5 * np.cos(np.pi * t))[:, None]          # 1 -> 0 at the edge
            cx = OX + xs[z:]
            keep = cx < CW
            C[i, cx[keep]] = w[keep] * band[i, xs[z:][keep]] + (1 - w[keep]) * C0[i, cx[keep]]
    wa = np.clip(np.rint(C), 0, 255).astype(np.uint8)
    for i in range(CH):                       # the untouched middle as exact source bytes
        a, b = max(lz[i], 0), min(rz[i], x1 - OX)
        if b > a:
            wa[i, OX + a:OX + b] = ob[i, a:b]

    # PROOF — byte-identity of everything between the zones, row by row
    span = wa[:, OX:OX + (x1 - OX)]
    changed = np.any(span != ob[:, :x1 - OX], axis=2)
    bad_rows = count_bad_rows(changed, lz, rz)
    report = {
        "scale": s, "dx": dx, "dy": dy, "original_at_canvas_x": OX,
        "canvas": [CW, CH], "original_rows_kept": [int(top), int(bottom)],
        "original_rows_lost_top": int(top), "original_rows_lost_bottom": int(oh - bottom),
        "feather_left": int(feather_left), "feather_right": int(feather_right),
        "protect_left": protect_left, "protect_right": protect_right,
        "identity_bad_rows": int(bad_rows),
        "original_pixels_unchanged_pct": round(100.0 * (1 - changed.mean()), 3),
    }
    if protect_right is not None:
        _, raw = edge_per_row(protect_right, oh, "right")
        gaps = []
        for i in range(CH):
            c = np.nonzero(changed[i])[0]
            c = c[c >= rz[i]]
            if c.size:
                gaps.append(c.min() - raw[top + i])
        report["closest_change_right_of_person_px"] = (round(float(min(gaps)), 1)
                                                       if gaps else None)
    return Image.fromarray(wa), report


def grid(orig: Image.Image, x0: int, path: pathlib.Path):
    """A gridded crop of the original's right part, for measuring a protect line by eye."""
    c = orig.convert("RGB").crop((x0, 0, orig.size[0], orig.size[1]))
    d = ImageDraw.Draw(c)
    for x in range((x0 // 50) * 50, orig.size[0] + 1, 50):
        if x >= x0:
            d.line([(x - x0, 0), (x - x0, c.height)], fill=(255, 0, 0) if x % 100 == 0
                   else (255, 160, 0))
            if x % 100 == 0:
                d.text((x - x0 + 2, 2), str(x), fill=(255, 0, 0))
    for y in range(0, orig.size[1], 100):
        d.line([(0, y), (c.width, y)], fill=(0, 120, 255))
        d.text((2, y + 2), str(y), fill=(0, 0, 255))
    c.save(path)


# ── crop first (Jodie, 23 Dec 2026) ─────────────────────────────────────────────
def crop_that_fits(w: int, h: int, head_top: int, head_bottom: int, pad: int = 40):
    """The `hero_focus` ("center NN%") whose 16:9 window holds rows head_top..head_bottom
    with `pad` px of air above, or None if no crop can. Moving the crop is free and
    instant; widening costs credits and a look — so a crop that fits ALWAYS wins."""
    win = w / RATIO
    need_top, need_bottom = max(head_top - pad, 0), min(head_bottom + pad // 2, h)
    if need_bottom - need_top > win or win >= h:
        return None
    spare = h - win
    top = min(max(need_top, 0), spare)                 # highest window that keeps the hat
    if top + win < need_bottom:
        return None
    return f"center {round(100 * top / spare)}%"


# ── the episode ─────────────────────────────────────────────────────────────────
def _sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def outpaint_via_guard(ep, src: pathlib.Path, work: pathlib.Path) -> tuple[pathlib.Path, str]:
    """One Higgsfield outpaint through the spend guard; returns (local png, job id)."""
    import hf_guard                                                    # noqa: PLC0415
    import providers                                                   # noqa: PLC0415
    e = hf_guard.guarded_create(ep, "thumb:widen-hero",
                                ["outpaint", "--image-references", str(src),
                                 "--aspect_ratio", "16:9"], wait=True)
    res = e.get("result")
    res = res[0] if isinstance(res, list) else res
    url = (res or {}).get("result_url")
    if e.get("status") != "completed" or not url:
        raise WidenError(f"the outpaint job {e.get('job_id')} did not complete "
                         f"(status {e.get('status')!r}); nothing was written.")
    dest = work / f"outpaint-{e['job_id']}.png"
    providers.RealProvider._download_exact(url, dest)
    return dest, str(e["job_id"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ep")
    ap.add_argument("--outpaint-file")
    ap.add_argument("--job-id", default=None, help="the Higgsfield job that made --outpaint-file")
    ap.add_argument("--feather-left", type=int, default=0)
    ap.add_argument("--feather-right", type=int, default=0)
    ap.add_argument("--protect-left")
    ap.add_argument("--protect-right")
    ap.add_argument("--head-rows", metavar="TOP:BOTTOM",
                    help="REQUIRED to widen: the original rows from the highest hat top to the "
                         "lowest chin that must be whole, measured by eye (--grid helps). If a "
                         "16:9 crop can hold them, this refuses and names the hero_focus to use.")
    ap.add_argument("--grid", type=int, metavar="X0",
                    help="write a gridded crop of the original from column X0 and stop")
    ap.add_argument("--dry-run", action="store_true",
                    help="write the checks to docs/widen-hero/ but not thumbnail/hero.png")
    a = ap.parse_args(argv)

    import hf_guard                                                    # noqa: PLC0415
    d = hf_guard.episode_folder(a.ep)
    if d is None:
        print(f"no episode folder for {a.ep!r}")
        return 3
    src = d / "ebook" / "cover-src" / "hero.png"
    if not src.is_file():
        print(f"no picked hero at {src} — pick a cover first")
        return 3
    work = d / "docs" / "widen-hero"
    work.mkdir(parents=True, exist_ok=True)
    orig = Image.open(src)
    ow, oh = orig.size
    if ow / oh >= RATIO * 0.97:
        print(f"{src.name} is {ow}x{oh} — already wide enough for 16:9; nothing to do")
        return 0
    if a.grid is not None:
        g = work / "grid.png"
        grid(orig, a.grid, g)
        print(f"grid written: {g}")
        return 0
    # CROP FIRST (Jodie, 23 Dec 2026): widening is only for a head no crop can hold.
    if not a.head_rows:
        print("NOT WIDENED: give --head-rows TOP:BOTTOM (hat top to chin, original rows). "
              "Moving the crop comes first; widening is only for when no crop fits the head.")
        return 3
    ht, hb = (int(v) for v in a.head_rows.split(":"))
    fits = crop_that_fits(ow, oh, ht, hb)
    if fits:
        print(f"NOT WIDENED: a crop fits the whole head — set thumbnail.hero_focus to "
              f"{fits!r} in episode.json instead. It is free and instant.")
        return 2

    try:
        if a.outpaint_file:
            op_path, job = pathlib.Path(a.outpaint_file), a.job_id
        else:
            op_path, job = outpaint_via_guard(a.ep, src, work)
        outp = Image.open(op_path)
        s, dx, dy, peak = register(orig, outp)
        res = residual(orig, outp, s, dx, dy)
        print(f"registered: scale {s:.4f}, original's top-left at outpaint ({dx:.0f}, {dy:.0f}),"
              f" peak {peak:.4f}, mean |diff| over the overlap {res:.1f}/255")
        if res > MAX_RESIDUAL:
            raise WidenError(f"the outpaint is not the same picture in the same place (mean "
                             f"difference {res:.1f}/255, limit {MAX_RESIDUAL}); nothing written.")
        wide, rep = compose(orig, outp, s, dx, dy,
                            feather_left=a.feather_left, feather_right=a.feather_right,
                            protect_left=parse_line(a.protect_left),
                            protect_right=parse_line(a.protect_right))
    except WidenError as e:
        print(f"NOT WIDENED: {e}")
        return 2
    rep.update({"source": str(src), "source_sha256": _sha(src), "outpaint_file": str(op_path),
                "outpaint_job": job, "registration_peak": peak, "overlap_residual": res,
                "at": dt.datetime.now().astimezone().isoformat(timespec="seconds")})
    print(json.dumps({k: rep[k] for k in ("canvas", "original_rows_kept",
                                          "original_rows_lost_top", "identity_bad_rows",
                                          "original_pixels_unchanged_pct")}))
    if rep["identity_bad_rows"]:
        print("NOT WIDENED: original pixels outside the blend zones changed — refusing.")
        return 2
    # checks for the human look
    CW, CH = rep["canvas"]
    OX = rep["original_at_canvas_x"]
    wide.resize((1280, 720), Image.LANCZOS).save(work / "preview-1280.png")
    for name, cx in (("seam-left", OX), ("seam-right", OX + ow)):
        for j, cy in enumerate((CH // 4, CH // 2, 3 * CH // 4)):
            box = (max(cx - 350, 0), max(cy - 300, 0), min(cx + 350, CW), min(cy + 300, CH))
            wide.crop(box).save(work / f"{name}-{j}.png")
    # ...and the OUTER edges, where a generated person can be cut in half: a widened
    # picture must not cut off anyone else's head either (Jodie, 23 Dec 2026). Looked at.
    wide.crop((0, 0, min(500, CW), CH)).save(work / "edge-left.png")
    wide.crop((max(CW - 500, 0), 0, CW, CH)).save(work / "edge-right.png")
    (work / "report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    if a.dry_run:
        print(f"dry run: checks in {work}; thumbnail/hero.png NOT changed")
        return 0
    dst = d / "thumbnail" / "hero.png"
    tmp = d / "thumbnail" / ".hero-wide.tmp.png"
    wide.save(tmp)
    os.replace(tmp, dst)
    (d / "thumbnail" / "hero-wide.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(f"wrote {dst} ({CW}x{CH}); the picked hero {src} is unchanged; checks in {work}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
