"""Tests P4 (explanation): every number in the explanation must appear in the result rows (or the question).
Usage: python code/test_explain.py   (uses the final pipeline with explain=True)"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db
import pipeline

QUESTIONS = ["How many customers are there?", "What is the total revenue from all orders?", "Which customers have never placed an order?",
             "How much revenue did each product category generate, using price times quantity from the order items?",
             "Which orders were placed in the first half of 2025?", "How many customers are in Pune?"]


def numbers(text):
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*\.?\d*", text)}


def main():
    if not db.DB_PATH.exists():
        db.build_db()
    grounded = 0
    for q in QUESTIONS:
        r = pipeline.run(q, "final", explain=True)
        if r["status"] != "ok":
            print(f"SKIP ({r['status']}): {q}")
            continue
        allowed = numbers(json.dumps(r["rows"], default=str)) | numbers(q)
        # accept 1234.0 vs 1234 and thousands formatting
        allowed |= {a.rstrip("0").rstrip(".") for a in allowed if "." in a}
        used = {n.rstrip("0").rstrip(".") if "." in n else n for n in numbers(r["explanation"])}
        extra = sorted(n for n in used if n not in allowed)
        ok = not extra
        grounded += ok
        print(f"{'GROUNDED' if ok else 'UNGROUNDED'} | {q}\n   rows: {str(r['rows'])[:100]}\n   explanation: {r['explanation'][:200]}\n   numbers not in rows: {extra}\n")
    print(f"P4 grounded on {grounded} questions (see lines above). Paste one real run into the P4 prompt sheet.")


if __name__ == "__main__":
    main()
