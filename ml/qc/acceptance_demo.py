#!/usr/bin/env python
"""Quality control's acceptance demonstration (SRS FR8.9, AT-5; Phase 7f): no data, the CSV's records, injected faults.

    python -m ml.qc.acceptance_demo
"""
from __future__ import annotations

import sys

import pandas as pd


def main() -> int:
    from ml.qc.features import frame_from_records
    from ml.qc.run_pipeline import run_qc_pipeline

    empty = run_qc_pipeline(df=frame_from_records([]), persist=False)["summary"]
    print(f"1. No data: {empty['status']}. {empty['reason']}")
    real = run_qc_pipeline(persist=False)
    print(f"2. The CSV's {real['summary']['total_records']} records: {real['summary']['status']}. "
          f"{real['summary']['reason'] or str(len(real['alerts'])) + ' alerts'}")
    for alert in real["alerts"]:
        print(f"   {alert['severity'].upper():<9}{alert['description']}")
    test = run_qc_pipeline(with_synthetic=True, persist=False)["summary"]["synthetic_detection"]
    print(f"3. Injected faults: {test['batches_detected']} of {test['batches_injected']} found in one run; "
          f"{test['flagged_not_injected']} other operators' months flagged")
    for miss in test["missed"]:
        print(f"   MISSED {miss['type']}: {miss['description']}")
    return 0 if test["batches_detected"] == test["batches_injected"] and empty["status"] == "stopped" else 1


if __name__ == "__main__":
    pd.options.mode.chained_assignment = None
    sys.exit(main())
