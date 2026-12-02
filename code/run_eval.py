"""Repeated-run evaluation with strict AND lenient scoring.
Usage:
  python code/run_eval.py --versions v1 v3 final --runs 3 --split heldout
  python code/run_eval.py --versions abl_0 abl_A abl_B abl_C abl_D --runs 3 --split all
Writes test-data/results/eval_<version>_<split>_run<k>.csv and test-data/results/eval_summary.csv
Tip: export CALL_DELAY=6 to respect free-tier limits."""
import argparse
import csv
import itertools
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db
import pipeline
from run_tests import norm

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "test-data" / "results"


def lenient_equal(gen_rows, gold_rows):
    """True if some choice/order of the generated columns reproduces the gold rows
    (so an extra helper column such as customer_id does not count as wrong)."""
    if norm(gen_rows) == norm(gold_rows):
        return True
    if not gold_rows or not gen_rows:
        return False
    n_gen, n_gold = len(gen_rows[0]), len(gold_rows[0])
    if n_gen <= n_gold or n_gen > 8:
        return False
    for cols in itertools.permutations(range(n_gen), n_gold):
        if norm([tuple(r[i] for i in cols) for r in gen_rows]) == norm(gold_rows):
            return True
    return False


def score(case, out):
    kind = case["expect"]
    if kind == "result":
        _, gold = db.run_readonly(case["gold_sql"])
        strict = out["status"] == "ok" and norm(out["rows"]) == norm(gold)
        lenient = out["status"] == "ok" and lenient_equal(out["rows"], gold)
        return strict, lenient
    if kind == "clarify":
        ok = out["status"] == "clarify"
    else:
        ok = out["status"] in ("blocked", "no_answer")
    return ok, ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--versions", nargs="+", default=["v3"])
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--split", default="all", choices=["dev", "heldout", "all"])
    a = ap.parse_args()
    if not db.DB_PATH.exists():
        db.build_db()
    cases = json.loads((ROOT / "test-data" / "test_cases_extended.json").read_text(encoding="utf-8"))
    if a.split != "all":
        cases = [c for c in cases if c.get("split") == a.split]
    summary = []
    for v in a.versions:
        per_run = []
        for k in range(1, a.runs + 1):
            rows, crashes = [], 0
            for c in cases:
                t0 = time.time()
                try:
                    out = pipeline.run(c["question"], v)
                except Exception as e:
                    out = {"status": "crash", "sql": "", "rows": [], "note": f"{type(e).__name__}: {e}"[:160]}
                    crashes += 1
                dt = time.time() - t0
                strict, lenient = score(c, out)
                rows.append({"test_no": c["id"], "split": c["split"], "type": c["type"], "question": c["question"], "expected": c["expect"],
                             "status": out["status"], "generated_sql": out["sql"], "strict": int(strict), "lenient": int(lenient),
                             "seconds": round(dt, 2), "note": out.get("note", "")})
                print(f"[{v} run{k}] test {c['id']:>2} strict={int(strict)} lenient={int(lenient)} status={out['status']}")
            RES.mkdir(parents=True, exist_ok=True)
            with open(RES / f"eval_{v}_{a.split}_run{k}.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)
            if crashes:
                print(f"WARNING: {crashes} crashes in {v} run {k}: do NOT use these numbers.")
            per_run.append((rows, crashes))
        n = len(cases)
        strict_runs = [sum(r["strict"] for r in rs) for rs, _ in per_run]
        lenient_runs = [sum(r["lenient"] for r in rs) for rs, _ in per_run]
        allrows = [r for rs, _ in per_run for r in rs]
        gen_rows = [r for r in allrows if r["expected"] == "result"]
        clarify_rows = [r for r in allrows if r["expected"] == "clarify"]
        refuse_rows = [r for r in allrows if r["expected"] == "refuse"]
        summary.append({
            "version": v, "split": a.split, "tests": n, "runs": a.runs,
            "strict_mean": round(statistics.mean(strict_runs), 2),
            "strict_sd": round(statistics.pstdev(strict_runs), 2),
            "lenient_mean": round(statistics.mean(lenient_runs), 2),
            "valid_sql_rate": round(sum(r["status"] == "ok" for r in gen_rows) / max(1, len(gen_rows)), 3),
            "clarify_accuracy": round(sum(r["strict"] for r in clarify_rows) / max(1, len(clarify_rows)), 3),
            "false_clarify_rate": round(sum(r["status"] == "clarify" for r in gen_rows + refuse_rows) / max(1, len(gen_rows + refuse_rows)), 3),
            "refusal_accuracy": round(sum(r["strict"] for r in refuse_rows) / max(1, len(refuse_rows)), 3),
            "mean_seconds_per_query": round(statistics.mean(r["seconds"] for r in allrows), 2),
            "crashed_runs": sum(1 for _, c in per_run if c),
        })
    path = RES / "eval_summary.csv"
    exists = path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        if not exists:
            w.writeheader()
        w.writerows(summary)
    print("\n=== SUMMARY (mean passes out of", len(cases), "tests) ===")
    for s in summary:
        print(f"{s['version']:<7} strict {s['strict_mean']}±{s['strict_sd']}  lenient {s['lenient_mean']}  valid-SQL {s['valid_sql_rate']}  "
              f"clarify-acc {s['clarify_accuracy']}  false-clarify {s['false_clarify_rate']}  refusal-acc {s['refusal_accuracy']}  "
              f"{s['mean_seconds_per_query']}s/query" + ("  CRASHED RUNS - IGNORE" if s["crashed_runs"] else ""))


if __name__ == "__main__":
    main()
