#!/usr/bin/env python3
"""A THUMBNAIL NEVER CROPS A PERSON'S HEAD OR HAT (Jodie, 23 Dec 2026, EP65).

    python engine/test_widen_hero.py

EP65's thumbnail cut the top of the woman's head and hat off: the hero is 1696×2528 and the
template crops it into 16:9. Her rule: MOVE THE CROP FIRST; widen only if no crop can fit
the whole head. Two halves are proved here:

  1. THE RULE — the placement question every episode asks names heads and hats, crop
     first; `widen_hero.crop_that_fits` refuses to widen when a crop holds the head
     (EP65's real numbers), and a CONTROL head too tall for any crop is allowed through.
  2. THE WIDENING — `widen_hero.py` registers an outpaint that has REDRAWN the picture (as
     the real model does: EP65's was ~16% larger, her face 12/255 different), puts the
     original back, and PROVES the person's pixels are byte-identical. Controls: a proof
     handed a changed pixel inside the person must count it; an outpaint of a DIFFERENT
     picture must be refused by the residual.

Synthetic images only — nothing touches the Drive, the rail, Higgsfield or a running engine.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import providers                                                       # noqa: E402
import widen_hero as wh                                                # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:                                                  # noqa: BLE001
        pass

PASS, FAIL = [], []


def case(name, fn):
    try:
        fn()
        PASS.append(name)
        print(f"  ok  {name}")
    except AssertionError as e:
        FAIL.append((name, str(e)))
        print(f"  !!  {name}\n      {e}")


def _ep_with_hero(size) -> Path:
    d = Path(tempfile.mkdtemp()) / "PP-EP99-Test"
    (d / "thumbnail").mkdir(parents=True)
    Image.new("RGB", size, (120, 140, 160)).save(d / "thumbnail" / "hero.png")
    return d


# ── 1. THE RULE IS IN THE QUESTION, AND CROP COMES FIRST ──────────────────────────
def _the_placement_question_names_heads_and_hats():
    msg = providers.thumbnail_placement_message(Path("hero.png"), None,
                                                hero_size=(1696, 2528), focus="center")
    low = msg.lower()
    assert "head" in low and "hat" in low, f"the placement question never mentions heads:\n{msg}"
    assert "crop" in low and "widen" in low, f"it does not give the order (crop, then widen):\n{msg}"
    assert low.index("moving the crop") < low.index("widen"), "widening is offered before the crop"


case("the placement question asks about every head and hat, crop first then widen",
     _the_placement_question_names_heads_and_hats)


def _a_crop_that_fits_wins():
    """EP65's real numbers: hat top at row 671, chin ~1300 on a 1696x2528 hero. A 954px
    window holds that, so widening must be refused with a focus that keeps the hat."""
    f = wh.crop_that_fits(1696, 2528, 671, 1300)
    assert f, "a head 630px tall did not fit a 954px window"
    pct = int(f.split()[1].rstrip("%"))
    top = 1574 * pct / 100
    assert top <= 671, f"{f} puts the window top at row {top:.0f}, below the hat top (671)"
    assert top + 954 >= 1300, f"{f} cuts the chin"


case("EP65's head fits a crop, so widening is refused with a focus that keeps the hat",
     _a_crop_that_fits_wins)


def _no_crop_fits_a_tall_head():
    assert wh.crop_that_fits(1696, 2528, 200, 1400) is None, (
        "a 1200px head span 'fits' a 954px window — widening would be refused when needed")


case("🔴 CONTROL — a head span taller than any 16:9 window gets no crop (widen allowed)",
     _no_crop_fits_a_tall_head)


def _widen_refuses_without_head_rows():
    import inspect
    src = inspect.getsource(wh.main)
    assert "head_rows" in src and "crop_that_fits" in src, "main() no longer checks crop first"


case("widen_hero.main checks crop-first before any outpaint", _widen_refuses_without_head_rows)


# ── 2. THE WIDENING ──────────────────────────────────────────────────────────────
rng = np.random.default_rng(7)


def _portrait():
    """A 300x450 'hero' with structure the registration can lock onto, and a 'person'
    (a bright block) touching the RIGHT edge from row 250 down, like EP65's jacket."""
    yy, xx = np.mgrid[0:450, 0:300]
    a = np.stack([120 + 60 * np.sin(xx / 17.0) * np.cos(yy / 23.0),
                  110 + 50 * np.cos(xx / 11.0 + yy / 29.0),
                  140 + 40 * np.sin((xx + yy) / 19.0)], axis=2)
    a += rng.normal(0, 6, a.shape)
    a[250:, 180:] = [200, 170, 60]                  # the person, out to the right edge
    a[120:250, 170:240] = [90, 60, 40]              # her head, clear of the edge
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def _fake_outpaint(orig, s=0.8, dx=260, dy=-20, size=(800, 450), jitter=8):
    """What the real model does: the picture REDRAWN at a new scale and place, slightly
    different everywhere, with new content round it."""
    W, H = size
    bg = rng.normal(0, 1, (H, W, 3)).cumsum(axis=1)
    bg = (bg - bg.min()) / (bg.max() - bg.min()) * 120 + 60
    canvas = Image.fromarray(bg.astype(np.uint8))
    ow, oh = int(round(orig.size[0] * s)), int(round(orig.size[1] * s))
    small = np.asarray(orig.resize((ow, oh), Image.LANCZOS), dtype=np.float64)
    small = np.clip(small + rng.normal(0, jitter, small.shape), 0, 255).astype(np.uint8)
    canvas.paste(Image.fromarray(small), (dx, dy))
    return canvas


ORIG = _portrait()
OUTP = _fake_outpaint(ORIG)


def _registration_finds_the_redrawn_picture():
    s, dx, dy, _ = wh.register(ORIG, OUTP)
    assert abs(s - 0.8) < 0.01, f"scale {s:.4f}, expected 0.8"
    assert abs(dx - 260) <= 2 and abs(dy + 20) <= 2, f"offset ({dx}, {dy}), expected (260, -20)"
    res = wh.residual(ORIG, OUTP, s, dx, dy)
    assert res < wh.MAX_RESIDUAL, f"a correct registration scored residual {res:.1f}"


case("registration finds a redrawn picture's scale and place (0.8, 260, -20)",
     _registration_finds_the_redrawn_picture)


def _a_different_picture_is_refused():
    other = _fake_outpaint(_portrait().rotate(180), s=0.8)
    s, dx, dy, _ = wh.register(ORIG, other)
    res = wh.residual(ORIG, other, s, dx, dy)
    assert res > wh.MAX_RESIDUAL, (f"an outpaint of a DIFFERENT picture scored {res:.1f}, "
                                   f"under the {wh.MAX_RESIDUAL} limit — it would be used")


case("🔴 CONTROL — an outpaint of a different picture is refused by the residual",
     _a_different_picture_is_refused)


def _the_person_is_byte_identical():
    s, dx, dy, _ = wh.register(ORIG, OUTP)
    protect = [(0, 240), (240, 260), (250, 300), (450, 300)]
    wide, rep = wh.compose(ORIG, OUTP, s, dx, dy, feather_left=40, feather_right=60,
                           protect_right=protect)
    assert rep["identity_bad_rows"] == 0, rep
    W, H = wide.size
    assert abs(W / H - 16 / 9) < 0.005, f"not 16:9: {W}x{H}"
    top, bottom = rep["original_rows_kept"]
    OX = rep["original_at_canvas_x"]
    got = np.asarray(wide)[:, OX:OX + 300]
    want = np.asarray(ORIG.convert("RGB"))[top:bottom]
    head = (slice(120 - top, 250 - top), slice(170, 240))
    assert np.array_equal(got[head], want[head]), "the head's pixels changed"
    body = (slice(250 - top, bottom - top), slice(180, 300))
    assert np.array_equal(got[body], want[body]), "the body touching the edge changed"
    assert 120 >= top, f"the widening lost the top of the head (rows from {top})"


case("the person — head AND the body touching the edge — is byte-identical in the wide hero",
     _the_person_is_byte_identical)


def _the_proof_counts_a_change_inside_the_person():
    changed = np.zeros((10, 300), dtype=bool)
    lz, rz = np.full(10, 40), np.full(10, 260)
    assert wh.count_bad_rows(changed, lz, rz) == 0
    changed[3, 39] = changed[5, 280] = True          # inside the blend zones: allowed
    assert wh.count_bad_rows(changed, lz, rz) == 0, "a change in a blend zone was counted"
    changed[7, 150] = True                           # inside the person: must be caught
    assert wh.count_bad_rows(changed, lz, rz) == 1, "a changed pixel in the person was missed"


case("🔴 CONTROL — the identity proof catches one changed pixel inside the person",
     _the_proof_counts_a_change_inside_the_person)


def _no_protect_no_blend_on_that_side():
    """Without a protect line or a feather, a side is left as a HARD seam: the default
    never blends into whatever is at the edge, because nothing here knows it is not a face."""
    s, dx, dy, _ = wh.register(ORIG, OUTP)
    _, rep = wh.compose(ORIG, OUTP, s, dx, dy)
    assert rep["original_pixels_unchanged_pct"] == 100.0, rep


case("with no feather and no protect line, every original pixel is untouched",
     _no_protect_no_blend_on_that_side)


print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
sys.exit(1 if FAIL else 0)
