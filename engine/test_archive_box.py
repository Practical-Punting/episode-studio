"""The website's 'From the archive / Key points' box never reaches the e-book.

EP67 and EP69 both printed it in the middle of the article (Jodie, 26 Dec 2026).
Offline: the markup below is the site's own, copied from EP69's page.

Run: python engine/test_archive_box.py
"""
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / ".claude/skills/pp-episode-production/scripts"))
import author_ebook as ae          # noqa: E402
import capture_article as ca       # noqa: E402

FAILED = []


def check(name, cond, why=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}" + (f"\n          {why}" if not cond else ""))
    if not cond:
        FAILED.append(name)


BOX = '''<div class="pp-archive-box" style="border-left: 4px solid #d32123;">
<p style="margin: 0 0 6px 0;"><strong>From the Practical Punting archive</strong> &middot; First published August 2008, by Jon Hudson.</p>

<p style="margin: 8px 0 4px 0;"><strong>Key points</strong></p>

<ul style="margin: 0 0 0 18px;">
	<li>Multiples, not straight bets, are the way to play the First 4.</li>
	<li>A 1-2-3-8 combination gives you two chances for second and costs $24.</li>
</ul>
</div>'''
BEFORE = "a First 4 is stretching your limits as a punter."
AFTER = "Multiple combinations are the only way to go."


def page(box):
    return (f'<div class="well-content"><div class="text"><p>{"word " * 310}</p>'
            f'<p>{BEFORE}</p>\n\n</p>\n{box}\n<br />\n{AFTER}<br />\n<br />\n'
            f'The last line.<br /><br /></div></div>')


def body(box):
    return ca.extract(page(box))[0]


def refused(fn, exc, word):
    try:
        fn()
    except exc as e:
        return word in str(e)
    return False


print("\n=== the capture ===")
clean = body("")
got = body(BOX)
check("the box is gone and every article word is kept, in order", got == clean, got[-300:])
check("  the words either side stay separate paragraphs", f"{BEFORE}\n\n{AFTER}" in got, got[-300:])
check("two boxes, both gone", body(BOX + BOX) == clean)
check("a box with a div inside it goes whole",
      body(BOX.replace("<ul", "<div><ul").replace("</ul>", "</ul></div>")) == clean)
check("a second class name or single quotes changes nothing",
      body(BOX.replace('class="pp-archive-box"', "class='well pp-archive-box'")) == clean)
check("an author's OWN 'Key points' heading is left alone",
      "**Key points**" in body("<br /><br /><b>Key points</b><br /><br />"))
check("CONTROL: a renamed box is REFUSED, not captured",
      refused(lambda: body(BOX.replace("pp-archive-box", "new-name")), ca.Unrecognised, "archive"))
check("CONTROL: a box that never closes is REFUSED",
      refused(lambda: ca.drop_archive_box(BOX.replace("</div>", "")), ca.Unrecognised, "never"))

print("\n=== the e-book gate (captures made before the fix still hold the box) ===")
LINE = "From the Practical Punting archive · First published August 2008, by Jon Hudson."
for label, bad in (("plain", f"<p>{LINE}</p>"),
                   ("bold, &middot;", "<p><strong>From the Practical Punting archive</strong> "
                                      "&middot; First published August 2008.</p>")):
    check(f"CONTROL: a body carrying the line is REFUSED ({label})",
          refused(lambda b=bad: ae.refuse_archive_box(f"<p>{BEFORE}</p>{b}"), ae.Halt, "box"))
check("a clean body passes, even with a comment that mentions the line",
      ae.refuse_archive_box(f"<!-- {LINE} --><p>{BEFORE}</p><p>{AFTER}</p>") is None)

print(f"\n{'ALL PASS' if not FAILED else 'FAILED: ' + ', '.join(FAILED)}")
sys.exit(1 if FAILED else 0)
