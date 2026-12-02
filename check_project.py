"""Checks that the whole project is complete and safe.  Usage (from the project folder):  python check_project.py"""
import csv
import json
import py_compile
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "code"))
problems, warnings = [], []


def ok(msg): print(f"[OK]      {msg}")
def bad(msg): print(f"[PROBLEM] {msg}"); problems.append(msg)
def warn(msg): print(f"[WARNING] {msg}"); warnings.append(msg)


# 1. required files ---------------------------------------------------------
print("\n1) Required files")
CODE = ["db", "validator", "llm", "prompts", "pipeline", "run_tests", "run_eval", "safety_tests",
        "test_repair", "test_explain", "demo", "manual_make", "manual_score"]
need = [f"code/{c}.py" for c in CODE] + ["app.py", "requirements.txt", "README.md", "CHANGELOG.md", ".gitignore", ".env.example",
        "test-data/test_cases.json", "test-data/test_cases_extended.json"]
need += [f"prompts/{v}/sql_generation.txt" for v in ["v1", "v2", "v3", "abl_0", "abl_A", "abl_B", "abl_C", "abl_D"]]
need += [f"prompts/final/{n}.txt" for n in ["p1_ambiguity", "p2_sql_generation", "p3_repair", "p4_explanation"]]
missing = [f for f in need if not (ROOT / f).exists()]
for f in missing:
    bad(f"missing file: {f}")
if not missing:
    ok(f"all {len(need)} required files exist")
for f in need:  # Windows double-extension trap
    if (ROOT / (f + ".txt")).exists():
        bad(f"double extension found: {f}.txt  (rename it to {f})")

# 2. python files compile ----------------------------------------------------
print("\n2) Python files compile")
bad_py = 0
for f in [f for f in need if f.endswith(".py") and (ROOT / f).exists()]:
    try:
        py_compile.compile(str(ROOT / f), doraise=True, cfile=str(Path(tempfile.gettempdir()) / "chk.pyc"))
    except py_compile.PyCompileError as e:
        bad(f"syntax error in {f}: {str(e)[:100]}"); bad_py += 1
if not bad_py:
    ok("no syntax errors")

# 3. prompt files have the right shape ---------------------------------------
print("\n3) Prompt files")
need_vars = {"sql_generation": ["{schema}", "{question}"], "p2_sql_generation": ["{schema}", "{question}"], "p1_ambiguity": ["{schema}", "{question}"],
             "p3_repair": ["{schema}", "{question}", "{failed_sql}", "{error}"], "p4_explanation": ["{question}", "{sql}", "{rows}"]}
n_checked = 0
for f in [f for f in need if f.startswith("prompts/") and (ROOT / f).exists()]:
    t = (ROOT / f).read_text(encoding="utf-8", errors="replace")
    name = Path(f).stem
    if "### SYSTEM" not in t or "### USER" not in t:
        bad(f"{f}: needs '### SYSTEM' and '### USER' lines")
    for v in need_vars.get(name, []):
        if v not in t:
            bad(f"{f}: missing placeholder {v}")
    n_checked += 1
if n_checked and not any("prompts/" in p for p in problems):
    ok(f"{n_checked} prompt files have both sections and all placeholders")

# 4. test files ---------------------------------------------------------------
print("\n4) Test files")
try:
    base = json.loads((ROOT / "test-data/test_cases.json").read_text(encoding="utf-8"))
    ext = json.loads((ROOT / "test-data/test_cases_extended.json").read_text(encoding="utf-8"))
    ok(f"test_cases.json has {len(base)} tests; test_cases_extended.json has {len(ext)} tests")
    if len(base) != 12:
        warn("test_cases.json should have exactly 12 tests (it may have been overwritten by the extended file)")
    if len(ext) != 36:
        warn("test_cases_extended.json should have 36 tests")
    ids = [c["id"] for c in ext]
    if len(set(ids)) != len(ids):
        bad("duplicate ids in test_cases_extended.json")
    splits = {s: sum(c.get("split") == s for c in ext) for s in ("dev", "heldout")}
    if splits != {"dev": 12, "heldout": 24}:
        warn(f"expected 12 dev + 24 heldout tests, found {splits}")
    import db
    tmp = Path(tempfile.gettempdir()) / "chk_retail.db"
    db.build_db(tmp)
    bad_gold = 0
    for c in ext:
        if c["expect"] == "result":
            try:
                db.run_readonly(c["gold_sql"], path=tmp)
            except Exception as e:
                bad(f"gold SQL of test {c['id']} fails: {e}"); bad_gold += 1
    if not bad_gold:
        ok("database builds and every gold query runs")
except Exception as e:
    bad(f"could not read or check test files: {type(e).__name__}: {str(e)[:120]}")

# 5. validator quick check ---------------------------------------------------
print("\n5) Safety validator")
try:
    from validator import validate_select_only
    checks = [("SELECT * FROM customers", True), ("DELETE FROM orders", False), ("SELECT 1; DROP TABLE customers", False), ("UPDATE products SET price=0", False)]
    if all(validate_select_only(s)[0] == want for s, want in checks):
        ok("validator allows SELECT and blocks DELETE / UPDATE / stacked DROP")
    else:
        bad("validator gave a wrong answer on a basic case")
except ImportError as e:
    bad(f"cannot import validator ({e}). Run: pip install sqlglot")

# 6. secrets scan --------------------------------------------------------------
print("\n6) Secrets (API keys)")
patterns = [r"AIza[0-9A-Za-z_\-]{30,}", r"sk-[A-Za-z0-9_\-]{20,}", r"gsk_[A-Za-z0-9]{20,}",
            r"(?i)(GEMINI|ANTHROPIC|OPENAI|GOOGLE)_API_KEY\s*[=:]\s*[\"']?(?!<|\s|$|your|xxx)[A-Za-z0-9_\-]{15,}"]
leaks = 0
for p in ROOT.rglob("*"):
    if p.is_file() and p.suffix.lower() in {".py", ".md", ".txt", ".json", ".csv", ".ipynb", ".env", ".example", ""} and ".git" not in p.parts and p.name != "check_project.py":
        try:
            t = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for pat in patterns:
            if re.search(pat, t):
                bad(f"possible API key in {p.relative_to(ROOT)}  (remove it and create a NEW key)"); leaks += 1
                break
if not leaks:
    ok("no API keys found in project files")
gi = (ROOT / ".gitignore").read_text(errors="ignore") if (ROOT / ".gitignore").exists() else ""
if ".env" not in gi:
    bad(".gitignore does not contain .env")
if (ROOT / ".env").exists():
    warn(".env file exists: make sure it is NOT uploaded to GitHub")

# 7. saved results --------------------------------------------------------------
print("\n7) Saved results")
resdir = ROOT / "test-data" / "results"
csvs = sorted(resdir.glob("*.csv")) if resdir.exists() else []
if not csvs:
    warn("no result CSVs yet (run the tests first)")
for f in csvs:
    try:
        rows = list(csv.DictReader(open(f, encoding="utf-8")))
    except Exception as e:
        bad(f"{f.name}: cannot read ({e})"); continue
    crashes = sum(1 for r in rows if r.get("status") == "crash")
    if crashes:
        bad(f"{f.name}: {crashes} crashed rows (the model call failed). Delete this file and rerun; do NOT use its numbers")
    else:
        ok(f"{f.name}: {len(rows)} rows, no crashes")

print(f"\n===== {len(problems)} problem(s), {len(warnings)} warning(s) =====")
print("Fix every [PROBLEM] before running tests or submitting." if problems else "Project looks complete. Review any warnings.")
sys.exit(1 if problems else 0)