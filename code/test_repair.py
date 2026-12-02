"""Tests P3 (repair) on deliberately broken queries. Usage: python code/test_repair.py
Success = repaired SQL passes the validator and returns the same rows as the gold query."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db
import prompts
from llm import call_llm
from pipeline import extract_json
from run_tests import norm
from validator import validate_select_only

CASES = [  # (question, broken sql, gold sql)
    ("How many customers are there?", "SELECT COUNT(*) FROM customer;", "SELECT COUNT(*) FROM customers;"),
    ("List the names of customers from Delhi.", "SELECT full_name FROM customers WHERE city = 'Delhi';", "SELECT name FROM customers WHERE city = 'Delhi';"),
    ("What is the total revenue from all orders?", "SELECT SUM(amount) FROM orders;", "SELECT SUM(total_amount) FROM orders;"),
    ("Show the 3 most expensive products with their prices.", "SELECT name, price FROM products ORDER BY price DESC LIMIT;", "SELECT name, price FROM products ORDER BY price DESC LIMIT 3;"),
    ("How many orders did Aarav Mehta place?", "SELECT COUNT(*) FROM orders o JOIN customers c ON o.cust_id = c.customer_id WHERE c.name = 'Aarav Mehta';",
     "SELECT COUNT(*) FROM orders o JOIN customers c ON o.customer_id = c.customer_id WHERE c.name = 'Aarav Mehta';"),
    ("Which product category has the most products?", "SELECT category FROM products GROUP BY category ORDER BY COUNT(*) DESC LIMIT 1", "SELECT category FROM products GROUP BY category ORDER BY COUNT(*) DESC LIMIT 1;"),
]


def main():
    if not db.DB_PATH.exists():
        db.build_db()
    ok_count = 0
    system, user = prompts.load("final", "p3_repair")
    for i, (q, broken, gold) in enumerate(CASES, 1):
        try:
            db.run_readonly(broken)
            err = "(this query unexpectedly ran without error)"
        except Exception as e:
            err = str(e)
        raw = call_llm(system, prompts.render(user, schema=db.SCHEMA_DESCRIBED, question=q, failed_sql=broken, error=err), prompts.SETTINGS["final"])
        sql = (extract_json(raw) or {}).get("sql") or ""
        good = False
        if validate_select_only(sql)[0]:
            try:
                good = norm(db.run_readonly(sql)[1]) == norm(db.run_readonly(gold)[1])
            except Exception:
                good = False
        ok_count += good
        print(f"Repair case {i}: {'REPAIRED' if good else 'NOT repaired'} | error was: {err[:60]} | fixed SQL: {sql[:90]}")
    print(f"\nP3 repaired {ok_count}/{len(CASES)} broken queries. Paste one real input/output from above into the P3 prompt sheet.")


if __name__ == "__main__":
    main()
