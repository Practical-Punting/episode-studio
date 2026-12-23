"""A REPLACED FILE GETS A NEW ADDRESS, so nothing can show the old one (Jodie, 23 Dec 2026).

    python engine/test_publish_new_address.py

The fault: a re-published thumbnail, cover or e-book landed at the SAME address, so her browser
and the web cache in front of the bucket went on showing the old file (EP65's corrected
thumbnail on the board; EP64's corrected e-book served stale with cf-cache-status HIT).
`_publish_asset` now returns `<public address>?v=<the file's fingerprint>`. Against a fake bucket:
  · CONTROL: change one byte of the file -> the address CHANGES (under the old code it did not);
  · the same bytes published twice -> the SAME address (no needless change);
  · the fingerprint in the address IS the file's own (sha256, first 12);
  · the object NAME is untouched — the upload still goes to .../episode-assets/<name>;
  · a bucket that hands back different bytes is a STOP (EngineFlag), never a silent pass.
"""
import hashlib
import io
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import providers  # noqa: E402
from providers import EngineFlag, RealProvider  # noqa: E402

fails = []


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if detail else ""))
    if not ok:
        fails.append(label)


class Resp(io.BytesIO):
    def __init__(self, body, ctype):
        super().__init__(body)
        self.headers = {"Content-Type": ctype}
        self.status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class Bucket:
    """Stores what is POSTed; serves it back (or, if `lie`, serves something else)."""

    def __init__(self, lie=False):
        self.store, self.uploads, self.lie = {}, [], lie

    def urlopen(self, req, timeout=None):
        if hasattr(req, "data") and getattr(req, "method", "GET") == "POST":
            name = req.full_url.split("/storage/v1/object/episode-assets/", 1)[1]
            self.store[name] = req.data
            self.uploads.append(req.full_url)
            return Resp(b"{}", "application/json")
        url = req if isinstance(req, str) else req.full_url
        name = url.split("/object/public/episode-assets/", 1)[1].split("?", 1)[0]
        body = b"NOT THE FILE" if self.lie else self.store[name]
        return Resp(body, "image/png")


prov = RealProvider.__new__(RealProvider)
env = {"SUPABASE_URL": "https://example.supabase.co", "SUPABASE_SERVICE_ROLE_KEY": "k"}
d = Path(tempfile.mkdtemp())
png = d / "PP-EP99-thumbnail.png"


def publish(bucket):
    with mock.patch.object(RealProvider, "_env", lambda self, k: env[k]), \
         mock.patch.object(providers.urllib.request, "urlopen", bucket.urlopen):
        return prov._publish_asset(png, "PP-EP99/PP-EP99-thumbnail.png")


b = Bucket()
png.write_bytes(b"\x89PNG first version")
u1 = publish(b)
u1b = publish(b)
png.write_bytes(b"\x89PNG second version")
u2 = publish(b)
check("CONTROL: a changed file gets a NEW address", u1 != u2, f"{u1[-16:]} vs {u2[-16:]}")
check("the same file published twice keeps its address", u1 == u1b)
check("the fingerprint is the file's own (sha256, first 12)",
      u2.endswith("?v=" + hashlib.sha256(b"\x89PNG second version").hexdigest()[:12]), u2[-20:])
check("the object NAME is untouched (upload goes to the same name, no ?v)",
      all(x.endswith("/episode-assets/PP-EP99/PP-EP99-thumbnail.png") for x in b.uploads), b.uploads[-1][-45:])
check("it is still the public address of that object",
      u2.startswith("https://example.supabase.co/storage/v1/object/public/episode-assets/PP-EP99/PP-EP99-thumbnail.png?v="))
try:
    publish(Bucket(lie=True))
    check("a bucket serving different bytes is a STOP", False, "no flag raised")
except EngineFlag as e:
    check("a bucket serving different bytes is a STOP", "different file" in str(e), str(e)[:70])

print(f"\nnew address on publish: {'ALL PASS' if not fails else str(len(fails)) + ' FAILED'}")
sys.exit(1 if fails else 0)
