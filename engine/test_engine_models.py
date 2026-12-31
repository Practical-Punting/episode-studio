"""The engine names its own model on every writing and review job (Jodie, 31 Dec 2026)."""
import ast, json, os, sys, tempfile, types
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import commission as C

bad = 0
def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if not ok else ""))

NAMES = ("ENGINE_COMMISSION_MODEL", "ENGINE_CARD_REVIEW_MODEL")
for n in NAMES:
    os.environ.pop(n, None)
    check(f"{n} is Opus from the engine's own settings", C.engine_model(n).startswith("claude-opus-"), C.engine_model(n))
os.environ[NAMES[0]] = "claude-test"
check("an environment variable still overrides", C.engine_model(NAMES[0]) == "claude-test")
del os.environ[NAMES[0]]

real = C.MODELS_FILE
C.MODELS_FILE = Path(tempfile.mkdtemp()) / "models.json"
C.MODELS_FILE.write_text("{}", encoding="utf-8")
try:
    C.engine_model(NAMES[0]); check("no setting stops, never the CLI's default", False)
except C.CommissionHalt:
    check("no setting stops, never the CLI's default", True)
C.MODELS_FILE = real

# A job run through commission() with no model still names one, and says so.
seen, said = [], []
def runner(argv, **kw):
    seen.append(argv)
    return types.SimpleNamespace(returncode=1, stdout="", stderr="stop here")
C.cli_path = lambda: Path("claude")
C.assert_subscription_wallet = lambda *a, **k: None
try:
    C.commission(prompt="p", place=Path(tempfile.mkdtemp()), find_artefact=lambda: None, what="a thing",
                 runner=runner, log=lambda m, **k: said.append(m))
except C.CommissionHalt:
    pass
a = seen[-1] if seen else []
check("a job with no model passed is sent --model Opus",
      "--model" in a and a[a.index("--model") + 1] == C.engine_model(NAMES[0]), a)
check("  and the log names it", any(C.engine_model(NAMES[0]) in m for m in said), said)

tree = ast.parse((HERE / "card_review.py").read_text(encoding="utf-8"))
asked = [n.args[0].value for n in ast.walk(tree) if isinstance(n, ast.Call)
         and getattr(n.func, "attr", "") == "engine_model"]
check("card reviews ask for their own setting", asked == [NAMES[1]], asked)
print("ALL PASS" if not bad else f"{bad} FAILED"); sys.exit(bool(bad))
