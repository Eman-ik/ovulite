"""When the papers point different ways, both sides are shown (SRS FR9.15; Phase 7g, DEC-145).

Decided by rules on the retrieved passages, whatever the model writes and also when it writes nothing: a sentence that
names what the question asks about is read as reporting an increase, a decrease, or no difference; when passages of
different papers read differently, each side's sentences are quoted, as the papers hold them, with their citations. The
words cannot tell an agreement in meaning from one in wording, so the heading says the papers may point different ways and
leaves the reading to the reader. Retracted papers are not among them (FR9.16).
"""
from __future__ import annotations

import re

from app.services.literature import tokens

_NONE = re.compile(
    r"\b(?:no|not|without|nor)\b[^.;]{0,40}\b(?:differen\w+|effects?|affect\w*|influenc\w*|associat\w*|improv\w*|increas\w*|"
    r"decreas\w*|reduc\w*|chang\w*|correlat\w*|relat\w*|signific\w*)\b|\b(?:did|does|was|were|is|are)\s+not\b[^.;]{0,30}\b(?:differ|"
    r"affect|influence|improve|increase|decrease|reduce|change)\w*|\bsimilar\s+(?:between|among|across|to|in)\b|\bcomparable\b",
    re.IGNORECASE)
_UP = re.compile(r"\b(?:increas\w*|improv\w*|higher|greater|enhanc\w*|superior|better|more\s+(?:pregnan\w+|embryos|blastocysts)|"
                 r"benefi\w*|positive(?:ly)?\s+(?:associat\w*|correlat\w*|affect\w*|influenc\w*))\b", re.IGNORECASE)
_DOWN = re.compile(r"\b(?:decreas\w*|reduc\w*|lower|impair\w*|detriment\w*|worse|inferior|declin\w*|fewer|"
                   r"negative(?:ly)?\s+(?:associat\w*|correlat\w*|affect\w*|influenc\w*))\b", re.IGNORECASE)
UP, DOWN, NONE = "an increase or improvement", "a decrease or harm", "no difference"
HEADING = ("The papers may point different ways. Each side is quoted as its paper puts it; read both before concluding.")


def direction(sentence: str) -> str | None:
    """What one sentence reports, or None when it reports none or both."""
    if _NONE.search(sentence):
        return NONE
    up, down = bool(_UP.search(sentence)), bool(_DOWN.search(sentence))
    return UP if up and not down else DOWN if down and not up else None


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text) if s.strip()]


def _about(sentence: str, asked: set[str]) -> bool:
    """The sentence names at least two of the question's words (all of them, when it has only two)."""
    return len(asked & set(tokens(sentence))) >= min(2, len(asked))


def sides(question: str, citations: list[dict]) -> list[dict]:
    """[{"reports", "quotes": [{"citation", "title", "year", "sentence"}]}] when papers differ; [] when they do not.

    A paper that itself reports both ways is quoted on neither side: its own text is the place to read it."""
    asked = set(tokens(question))
    found: dict[str, list[dict]] = {}
    papers: dict[str, set] = {}
    for number, hit in enumerate(citations, 1):
        said = [(direction(s), s) for s in _sentences(hit["excerpt"]) if _about(s, asked)]
        ways = {w for w, _ in said if w}
        if len(ways) != 1:
            continue
        way = ways.pop()
        sentence = next(s for w, s in said if w == way)
        found.setdefault(way, []).append({"citation": number, "title": hit["title"], "year": hit["year"], "sentence": sentence[:600]})
        papers.setdefault(way, set()).add(hit["document_id"])
    if len(found) < 2 or len(set().union(*papers.values())) < 2:
        return []
    return [{"reports": way, "quotes": found[way]} for way in (UP, DOWN, NONE) if way in found]


def missing_side(both: list[dict], cited: set[int]) -> list[dict]:
    """The sides the generated claims do not cite: each is added to the answer in its paper's own words."""
    return [side for side in both if not any(q["citation"] in cited for q in side["quotes"])]
