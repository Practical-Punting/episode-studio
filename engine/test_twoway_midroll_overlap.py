"""A clip beside the midroll is never slid over it (EP66, 25 Dec 2026), and an overlap is a violation."""
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import twoway_assemble as ta

bad = 0


def check(what, ok, got=""):
    global bad
    bad += not ok
    print(("  ok   " if ok else "  FAIL ") + what + ("" if ok else f"  <- {got}"))


def seg(turn, a, b, broll=None):
    return {"n": int(a * 10), "turn": turn, "from_s": a, "to_s": b, "dur_s": round(b - a, 3), "broll": broll, "card": None,
            "kind": "broll" if broll else "two-box", "layout": "full" if broll else "two-box", "speaker": "TO",
            "listener": "DJ", "held": bool(broll)}


def slid(next_turn_at):
    # 8.2s of talk to share round a 9s clip: the 2.2s tail has to go
    s = [seg(15, 0, 6), seg(15, 6, 15, "clip"), seg(15, 15, 17.2), seg(16, next_turn_at, next_turn_at + 12)]
    return ta._slide_graphics(s, [])


far = slid(37.0)                                  # a midroll fills 17.2-37.0
clip = next(s for s in far if s["broll"])
check("the clip ends where its own turn ends, not after the midroll", abs(clip["to_s"] - 17.2) < 0.01, clip["to_s"])
check("the clip keeps its length", abs(clip["dur_s"] - 9) < 0.01, clip["dur_s"])
check("the next turn has not moved", far[-1]["from_s"] == 37.0, far[-1]["from_s"])
near = slid(18.5 - 1.3 + 0.4)                     # control: a 0.4s beat, no furniture
check("control: a plain beat is still closed up", not [s for s in near if s["turn"] == 15 and s["dur_s"] < 5]
      and not ta.overlaps(near), near)
a, b = seg(15, 0, 20), seg(None, 15, 30)
check("an overlap is reported", len(ta.overlaps([a, b])) == 1)
check("control: shots end to end are not", not ta.overlaps([seg(15, 0, 20), seg(None, 20, 30)]))
tl = [{"kind": "furniture", "source": "m.mp4", "in_s": 100, "from_s": 20, "to_s": 40}]
check("a shot starting before its man is on camera is reported", len(ta.sourceless([seg(None, 26.3, 47)], tl, 7)) == 1)
check("control: one starting on his first frame is not", not ta.sourceless([seg(None, 27, 47)], tl, 7))
import twoway_render as tr
W = pathlib.Path("w")


def names(in_s):
    a, b = seg(20, 0, 10), dict(seg(21, 10, 20), dissolve_in_frames=6)
    tr.stamp_picture_keys([a, b], {a["n"]: {"man": "DJ", "source": "bed.mp4", "in_s": in_s}})
    return tr.final_piece_path(a, W).name, tr.final_piece_path(b, W).name


one, two = names(25.6), names(28.6)
check("other listening footage is another piece", one[0] != two[0], one[0])
check("and the dissolve out of that shot is another piece too", one[1] != two[1], one[1])
check("control: the same choice keeps its piece", one == names(25.6))
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
