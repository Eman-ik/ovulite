"""One reading of recorded pregnancy-check results.

Results arrive as free text from spreadsheets and forms: "Pregnant", "P", "Open", "Non Pregnant", "not
pregnant", "Negative". The database vocabulary is Pregnant / Open / Recheck, where Open means not pregnant.

Matching on substrings reads "Non Pregnant" and "Not pregnant" as pregnant, because both contain the word.
Every reader and loader goes through ``normalize_pregnancy_result`` instead, which matches whole values only and
returns None for anything it does not recognise, so a caller can keep or reject the text rather than guess.
"""

import re

PREGNANT, OPEN, RECHECK = "Pregnant", "Open", "Recheck"

_RESULTS = {
    "pregnant": PREGNANT,
    "p": PREGNANT,
    "positive": PREGNANT,
    "open": OPEN,
    "o": OPEN,
    "negative": OPEN,
    "not pregnant": OPEN,
    "non pregnant": OPEN,
    "nonpregnant": OPEN,
    "recheck": RECHECK,
    "re check": RECHECK,
    "pending": RECHECK,
    "r": RECHECK,  # SRS FR2.18: R or pending is Recheck
}


def normalize_pregnancy_result(value: object) -> str | None:
    """Return Pregnant, Open or Recheck for a recognised result, otherwise None."""
    if value is None:
        return None
    # "Non-Pregnant", "not  pregnant" and "Re_check" are the same words with different separators.
    key = re.sub(r"[\s_-]+", " ", str(value)).strip().lower()
    return _RESULTS.get(key)
