Run 2026-11-21T08:22:31+05:00, 300 s; 30 staff, 100 viewers, public page 60/min. Computer: 12th Gen Intel(R) Core(TM) i5-1235U, 12 logical CPUs, 23.7 GB, Windows-11-10.0.26200-SP0.

| Requirement | Requests | Failed | Within the limit | Median | 95th percentile | Slowest | Limit | Met |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| PER-1 Animal record opened | 949 | 2 | 99.8% | 0.03 s | 0.46 s | 1.31 s | 3 s | yes |
| PER-2 List or dashboard, a filter applied | 933 | 0 | 100.0% | 0.12 s | 0.68 s | 1.44 s | 4 s | yes |
| PER-3 Pregnancy estimate | 197 | 0 | 100.0% | 0.20 s | 0.83 s | 1.76 s | 10 s | yes |
| PER-4 Image graded | 40 | 0 | 100.0% | 0.56 s | 0.86 s | 1.37 s | 15 s | yes |
|  Viewer's results page | 430 | 0 | 100.0% | 0.04 s | 0.49 s | 1.29 s | — | — |
|  Public results page | 275 | 0 | 100.0% | 0.03 s | 0.47 s | 0.97 s | — | — |

Requests with no answer at all (counted as not in time): GET /transfers/{id}: RemoteProtocolError; GET /recipients/{id}: RemoteProtocolError

Every request: .work\performance-2026-11-21b.json
exit 0
