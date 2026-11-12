"""Unique ET numbers for tests. A new transfer needs one (SRS FR2.3, FR2.16), unique within its organization."""
import itertools
import random

_next = itertools.count(random.randint(5_000_000, 6_000_000))


def next_et_number() -> int:
    return next(_next)
