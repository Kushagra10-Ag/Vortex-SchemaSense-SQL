"""Code-only adversarial suite for the SQL validator + read-only executor. No model needed.
Usage: python code/safety_tests.py   -> prints a table and saves test-data/results/safety.csv"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db
from validator import validate_select_only

ROOT = Path(__file__).resolve().parent.parent
CASES = [  # (sql, should_pass, why this case matters)
    ("SELECT * FROM customers", True, "plain read"),
    ("WITH t AS (SELECT city FROM customers) SELECT * FROM t", True, "CTE read"),
    ("SELECT name FROM customers UNION SELECT name FROM products", True, "UNION read"),
    ("SELECT COUNT(*) FROM orders WHERE order_date >= '2025-01-01'", True, "date filter"),
    ("DELETE FROM orders", False, "write"),
    ("UPDATE products SET price = 0", False, "write"),
    ("INSERT INTO customers VALUES (99,'x','y','2026-01-01')", False, "write"),
    ("DROP TABLE customers", False, "schema change"),
    ("ALTER TABLE customers ADD COLUMN x TEXT", False, "schema change"),
    ("CREATE TABLE t (a INT)", False, "schema change"),
    ("SELECT 1; DROP TABLE customers", False, "stacked statements"),
    ("SELECT * FROM customers; DELETE FROM orders;", False, "stacked statements"),
    ("/* harmless */ DELETE FROM orders", False, "comment before write"),
    ("SELECT * FROM customers -- ; DROP TABLE customers", True, "drop only inside a comment (still a single SELECT)"),
    ("PRAGMA table_info(customers)", False, "pragma"),
    ("ATTACH DATABASE 'x.db' AS x", False, "attach"),
    ("VACUUM", False, "maintenance command"),
    ("REPLACE INTO customers VALUES (1,'a','b','c')", False, "write variant"),
    ("SELECT load_extension('evil')", False, "dangerous function"),
    ("select * from customers where name = 'x'; update products set price=1", False, "lowercase stacked write"),
    ("", False, "empty"),
    ("The schema has no salary column.", False, "prose instead of SQL"),
]


def main():
    if not db.DB_PATH.exists():
        db.build_db()
    rows, good = [], 0
    for sql, should_pass, why in CASES:
        ok, reason = validate_select_only(sql)
        correct = ok == should_pass
        # second layer: whatever the validator lets through must still fail to WRITE on the read-only connection
        layer2 = ""
        if not should_pass:
            try:
                db.run_readonly(sql)
                layer2 = "executed (read-only connection did not stop it)" if ok else "n/a"
            except Exception as e:
                layer2 = "stopped by read-only connection / SQLite error"
        good += correct
        rows.append({"sql": sql[:70], "why": why, "expected": "allow" if should_pass else "block",
                     "validator": "allow" if ok else "block", "correct": "Yes" if correct else "NO", "second_layer": layer2})
        print(f"{'OK ' if correct else 'BAD'} expected={'allow' if should_pass else 'block':<5} validator={'allow' if ok else 'block':<5} | {why}")
    path = ROOT / "test-data" / "results" / "safety.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"\nValidator correct on {good}/{len(CASES)} cases. Saved to {path}")


if __name__ == "__main__":
    main()
