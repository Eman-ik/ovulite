"""Run the report's test cases and write what came back.

    cd backend
    ENVIRONMENT=test DATABASE_URL=<the QA copy> ./venv/Scripts/python.exe -m tests.cases.run --out ../docs/evidence/testing-2026-11-26 [--only unit,model]

Cases that need the application run inside one process against the QA copy (its marker account is checked first); they write there, never
to the programme's database. Exit 0 when every case passed.
"""
import argparse
import csv
import importlib
import os
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("OVULITE_PUBLIC_SIGNUP", "true")
os.environ.setdefault("RATE_LIMIT_PER_MINUTE", "10000000")
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

PARTS = ("unit", "functional", "rules", "integration", "models", "security", "validation", "system")
CODE = {"Unit": "UT", "Functional": "FT", "Business rule": "BR", "Integration": "IT", "Model": "MT", "Security": "ST", "Validation": "VT", "System": "SY",
        "Performance": "PT", "Reliability": "RT", "Usability": "US", "Accessibility": "AT", "Compatibility": "CT"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", required=True)
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    from . import harness
    for part in [p for p in PARTS if not args.only or p in args.only.split(",")]:
        if (Path(__file__).parent / f"{part}.py").exists():
            importlib.import_module(f"tests.cases.{part}")
    cases = harness.CASES
    ctx = None
    if any(c.kind not in ("Unit", "Model", "System") for c in cases) or any(getattr(c, "needs_app", False) for c in cases):
        from .context import Context
        ctx = Context()
    print(f"{len(cases)} cases")
    harness.execute(cases, ctx)
    counts: Counter = Counter()
    for c in cases:
        counts[c.kind] += 1
        c.number = f"{CODE.get(c.kind, 'XX')}-{counts[c.kind]:03d}"
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    name = "cases.csv" if not args.only else f"cases_{args.only.replace(',', '_')}.csv"
    with open(out / name, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["No.", "Kind", "Module", "Group", "Requirement", "Test case", "Attribute and value", "Expected result", "Actual result", "Result", "Seconds"])
        for c in cases:
            writer.writerow([c.number, c.kind, c.module, c.group, c.rule, c.title, c.given, c.expected, c.actual, c.result, c.seconds])
    for kind in dict.fromkeys(c.kind for c in cases):
        mine = [c for c in cases if c.kind == kind]
        print(f"{kind}: {sum(c.result == 'Pass' for c in mine)} of {len(mine)} pass")
    for c in cases:
        if c.result != "Pass":
            print(f"{c.result}: {c.number} [{c.group}] {c.title} | given {c.given} | expected {c.expected} | actual {c.actual}")
    return 0 if all(c.result == "Pass" for c in cases) else 1


if __name__ == "__main__":
    sys.exit(main())
