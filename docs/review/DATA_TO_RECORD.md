# What to record from now on

| | |
|---|---|
| **For** | The laboratory and the veterinary team |
| **Why** | The pregnancy estimate, and the ranking of cows for an embryo, can only learn from what differs between cases and is written down |
| **Version** | 1.0, 25 November 2026 |

Nothing here is new work in the software: every field is on a screen already. Nineteen kinds of model were tried on the
programme's 929 transfers with a result. On later months every one did no better than a coin toss, because most of what
decides a pregnancy was either the same on every record or not recorded.

| # | Record | By whom, when | Where | Recorded so far |
|---|---|---|---|---|
| 1 | **The embryo's grade as judged, 1 to 4.** Not always 1 | Embryologist, on the day | IVF batch › Record fresh embryos | 930 of 931 transferred embryos say 1 |
| 2 | **Progesterone (P4, ng/mL)**, where it can be measured | Veterinarian, at the evaluation | Recipient › Evaluations › Record an evaluation | 0 of 1,301 evaluations |
| 3 | **The CL**: side, size in mm, and its quality (good, fair, poor) | Veterinarian, at the evaluation | The same | Size 885 and side 875 of 931 transfers; quality 0 |
| 4 | **Body condition in quarter points, judged for each cow** | Veterinarian | The same, and the transfer | 553 of 931; 508 of those are 3.25 |
| 5 | **The day of heat** | Veterinarian | The transfer | 681 of 931 |
| 6 | **The date of the first check** | Veterinarian | Pregnancy checks | 181 of 919 results have no date |
| 7 | **The second check**, for every cow pregnant at the first | Veterinarian | Enter results | 206 of 263 |
| 8 | **How each pregnancy ended**: live, stillborn or lost, with the date | Veterinarian | The transfer › calving or loss | 23 of 263 |
| 9 | **The cow's history**: birth date, number of calvings, earlier transfers and inseminations, reproductive problems | Once for each cow | Recipient › Profile › Correct or complete her details | 0 of 629 (breed 578) |
| 10 | **A photograph of each embryo** on its grading day, at one magnification and light | Embryologist | Embryo grading | 0 |

**If a value was not measured, leave it empty.** A guess, or the same value for every cow, teaches a model something false.

## When the models are tried again

- **The estimate:** after about 300 new transfers with items 1 to 6 and a first check. With 300, at the programme's rate of 29%, a
  model's score is known to about ±0.07, enough to tell a useful one (0.65) from chance (0.57 and below). Nothing promises it will be useful.
- **The grader's three grades:** after about 300 photographs of each grade, each graded by two or three people who do not see
  each other's answers.

A researcher then writes the training rows (`backend/scripts/export_training_set.py`), compares candidates, and an
administrator approves one under **Model versions**. Ranking in **Matching** opens by itself once the served model beats chance.

## One question for the vet team

Grade 1 is excellent or good, grade 2 is fair, grade 3 is poor. The image grader answers **poor** (grade 3) or **usable** (grades 1
and 2).

> **Are grades 1 and 2 both usable for transfer in this programme?**
>
> ☐ Yes  ☐ No  ☐ It depends on: ______________________________
>
> Answered by: ____________________  Date: ______________

The project's owner answered **yes** on 25 November 2026. The vet team has not been asked yet; its answer stands over the owner's.
