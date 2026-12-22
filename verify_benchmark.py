"""Regrade saved v0.2 blind run against reference calculations, without API calls."""
import json
from pathlib import Path
import pandas as pd
from benchmark_v02 import make_cases, extra_cases, grade, BASE_QUESTIONS

ROOT = Path(__file__).resolve().parent

def main():
    reference = make_cases(pd.read_csv(ROOT / "data" / "orders.csv"))
    cases = [{**case, "question": question} for case, question in zip(reference, BASE_QUESTIONS)] + extra_cases()
    expected = {case["id"]: case for case in cases}
    run = json.loads((ROOT / "docs" / "benchmarks" / "v02_blind_results.json").read_text(encoding="utf-8"))
    observed = run["cases"]
    if len(observed) != len(expected) or set(c["id"] for c in observed) != set(expected):
        raise SystemExit("Missing or duplicate benchmark cases.")
    passed = 0
    for case in observed:
        ref = expected[case["id"]]
        if case["question"] != ref["question"] or case.get("csv_text") != ref.get("csv_text"):
            raise SystemExit(f"Benchmark input mismatch: {case['id']}")
        ok = grade(ref, case["response"])
        print(f"{case['id']} {'PASS' if ok else 'FAIL'}")
        if ok != case["passed"]:
            raise SystemExit(f"Saved grade mismatch: {case['id']}")
        passed += ok
    print(f"Regraded evidence: {passed}/{len(expected)}. No external API used.")
    if passed != run["passed"] or passed != len(expected):
        raise SystemExit("Regrade failed.")
if __name__ == "__main__":
    main()
