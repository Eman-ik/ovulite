"""The report's test cases (docs/evidence/testing-*/): each is run, and its actual result is what came back, never typed in.

A case has a kind (Unit, Functional, Business rule, Integration, Model, Security, Validation), a module, a group (one table of the
report), a title, what is given, what is expected, and a function that runs it and returns (what actually came back, whether that is
what was expected). `python -m tests.cases.run` runs them all against the QA copy and writes cases.csv and RESULTS.md. These files are not
collected by pytest (no test_ name): the regression suite is separate.
"""
from __future__ import annotations

import math
import time
import traceback
from dataclasses import dataclass, field
from typing import Any, Callable

CASES: list["Case"] = []


@dataclass
class Case:
    kind: str
    module: str
    group: str
    title: str
    given: str
    expected: str
    run: Callable[[Any], tuple[Any, bool]]
    rule: str = ""
    actual: str = ""
    result: str = ""
    seconds: float = 0.0
    number: str = field(default="")


def case(kind, module, group, title, given, expected, run, rule=""):
    CASES.append(Case(kind, module, group, title, given, expected, run, rule))


def shown(value, limit=150) -> str:
    """A value as the report prints it."""
    if value is None:
        return "None"
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float):
        return f"{value:.4g}"
    if isinstance(value, (tuple, list)):
        value = "(" + ", ".join(shown(v) for v in value) + ")"
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def same(a, b) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and math.isclose(float(a), float(b), rel_tol=2e-3, abs_tol=6e-4)
    if isinstance(a, (tuple, list)) and isinstance(b, (tuple, list)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def unit(module, group, function, rows, rule=""):
    """A table of (title, given, arguments, expected). `expected` is a value, or ("raises", words), or ("says", words), or a predicate with
    its words: (words, function)."""
    for title, given, args, want in rows:
        def run(_ctx, args=args, want=want):
            try:
                got = function(*args)
            except Exception as error:  # a refusal: its words are the actual result
                got_words = f"{type(error).__name__}: {error}"
                ok = isinstance(want, tuple) and len(want) == 2 and want[0] == "raises" and want[1].lower() in str(error).lower()
                return got_words, ok
            if isinstance(want, tuple) and len(want) == 2 and want[0] == "raises":
                return got, False
            if isinstance(want, tuple) and len(want) == 2 and want[0] == "says":
                return got, want[1].lower() in str(got).lower()
            if isinstance(want, tuple) and len(want) == 2 and callable(want[1]):
                return got, bool(want[1](got))
            return got, same(got, want)
        expected = (f"Refused: “{want[1]}”" if want[0] == "raises" else f"Says “{want[1]}”" if want[0] == "says" else want[0]) \
            if isinstance(want, tuple) and len(want) == 2 and (want[0] in ("raises", "says") or callable(want[1])) else shown(want)
        case("Unit", module, group, title, given, expected, run, rule)


def execute(cases, ctx, progress=print):
    for n, c in enumerate(cases, 1):
        started = time.perf_counter()
        try:
            actual, ok = c.run(ctx)
            c.actual, c.result = shown(actual, 260), "Pass" if ok else "Fail"
        except Exception as error:
            c.actual, c.result = shown(f"The case could not run: {type(error).__name__}: {error}", 260), "Error"
            c.trace = traceback.format_exc()
        c.seconds = round(time.perf_counter() - started, 3)
        if n % 50 == 0:
            progress(f"  {n} of {len(cases)}")
    return cases
