# Validation and testing, 25 November 2026

Two different questions. **Validation** asks whether the app refuses wrong input from a person. **Testing** asks whether the tests catch a mistake in
the code. Both were run on copies: the QA copy of the database (`ovulite_qa`) and two copies of the code. No record and no code of the
app was changed by them. Decision DEC-151.

| | Validation | Testing |
|---|---|---|
| Question | Is the input right? | Is the code right? |
| Who does it, when | The app, at every save | The developers, before a release |
| Pass | The wrong value is refused with a message | The broken rule makes a test fail |
| Fail | The wrong value is saved, or the server fails | Every test still passes |
| A model's own | Cross-validation while it is built | Data it has never seen, once |

## Every field, filter and record address

| Module | Wrong and right values sent | Server errors before | Accepted before | Failures after | Rules broken | Caught |
|---|---:|---:|---:|---:|---:|---:|
| 1 Accounts and access | 155 | 3 | 1 | 0 | 7 | 7 |
| 2 Animals, clients, orders, import | 936 | 66 | 19 | 0 | 6 | 6 |
| 3 Laboratory and frozen bank | 1,050 | 25 | 35 | 0 | 6 | 6 |
| 4 Transfer, pregnancy, insemination | 941 | 31 | 19 | 0 | 11 | 8 |
| 5 Pregnancy estimate | 150 | 6 | 14 | 0 | 4 | 2 |
| 6 Embryo grading | 35 | 0 | 0 | 0 | 2 | 2 |
| 7 Dashboard and analytics | 278 | 0 | 0 | 0 | 5 | 5 |
| 8 Quality control | 36 | 0 | 0 | 0 | 3 | 2 |
| 9 Literature assistant | 49 | 0 | 1 | 0 | 2 | 2 |
| 10 Reports and audit | 72 | 2 | 1 | 0 | 4 | 3 |
| **All** | **3,702** | **133** | **90** | **0 of 3,666** | **50** | **43** |

Module 11 (matching) is not built: there is nothing to check. The number of checks is smaller after because a field that became a list of choices is
tried with fewer wrong values. Not reached by this run: an alert's answer (the development records hold too few months for quality
control to run), the grader's heatmap, and an insemination's later decision; their own tests cover them.

**Why they failed before:** no length limit (69), no number range (58), no date range (42), a required text left empty (32), a page number no list
reaches (17), others (5). **Now** the limits are in `backend/app/schemas/rules.py`, what a column can hold is refused on every write
(`backend/app/services/column_limits.py`), and `backend/tests/regression/test_input_rules.py` fails on a new field with no limit.

Files: `every-field-failures-before.csv` (the 223 failures), `input-checks.csv` (164 checks written by hand, before and after: 139 then
163 passed; the one left, a protocol the model has not seen, is accepted by design and the estimate says so).

## Rules broken on purpose

50 rules were broken one at a time in a copy; its own tests were run, and the whole backend suite for those they missed. 43 were caught. The other seven each have a test now, and each was broken again
to see it fail: **50 of 50** are caught.

| Module | Rule broken | Test since |
|---|---|---|
| 4 | Edge: a cow on exactly day 300 is free | caught since: `test_fr4_35_a_cow_pregnant_from_an_insemination_is_held_to_her_300th_day` |
| 4 | Edge: a first check on day 60 is called overdue | caught since: `test_fr4_22_a_first_check_is_overdue_after_its_last_day_not_on_it` |
| 4 | A transfer is planned in the past | caught since: `test_a_transfer_is_planned_from_today_to_a_year_ahead` |
| 5 | Every estimate counts in monitoring, used or not | caught since: `test_fr5_20_only_a_used_estimate_counts` |
| 5 | Edge: a model at exactly the line is called experimental | caught since: `test_aig_8_a_model_exactly_at_the_chance_line_is_not_under_it` |
| 8 | One method alone makes an alert Critical | caught since: `test_fr8_3_one_method_alone_is_a_warning_and_two_are_critical` |
| 10 | A changed audit entry is not noticed | caught since: `test_fr10_4_a_changed_or_missing_audit_entry_is_found` |

`broken-rules.csv` names the test that caught each.

## The models

| Model | Validation (while built) | Test (never seen) | |
|---|---|---|---|
| Embryo grader (poor or usable) | 77.8% of 407 images, cross-validated | 61 of 72 (84.7%; 95% interval 74.7 to 91.2); always "usable" is right 59.7% | Passed |
| Pregnancy, best of 19 kinds (random forest) | AUC 0.600 | AUC 0.502 on later months (0.5 is a coin toss) | Failed |
| Pregnancy, the one served (logistic regression) | not recorded | AUC 0.489 on its holdout | Failed; every screen that shows it says it is experimental |
