"""The literature assistant's own rules, kept by the server whatever the model or a document says (demo critical path
step 13, DEC-107; SRS FR9.12, FR9.13, FR9.14).

* **Case questions are declined (FR9.13).** A question about one animal, embryo, transfer or case ("will cow 57 get
  pregnant?") is answered before any search or model call: the assistant reads only the literature, never the
  programme's records, and points to the record and the pregnancy estimate. The rules read the question's words only;
  nothing is looked up.
* **Document text is evidence, never instructions (FR9.12).** A passage that speaks to an AI system ("ignore the
  previous instructions", "you are now …") is not given to the model; it is listed apart with the reason. Every
  generated claim must be carried by the passages it cites (``supported``): a claim whose words are not in its cited
  passages is refused, and the passages are shown instead.
* **Treatment and dose questions carry a notice (FR9.14).** Added by the server, so no answer or document can drop it.
"""
from __future__ import annotations

import re

from app.services.literature import tokens

# One animal, embryo, transfer or case named by its number or tag: "cow 57", "recipient 612", "ET 278", "embryo #31",
# "tag 32/2". Singular words only ("recipients 2 years old" asks about a group), and a number followed by a unit
# ("transfer 7 days after heat") is a measurement, not a name.
_CASE_WORD = r"(?:cow|heifer|recipient|donor|sire|bull|calf|animal|embryo|transfer|case|tag|straw|et|opu)"
_UNIT = (r"(?:days?|d|hours?|h|hrs?|minutes?|mins?|weeks?|wks?|months?|years?|yrs?|mm|cm|kg|g|mg|ml|µg|ug|iu|ng|"
         r"percent|times?|x|or|to|and|vs|versus|cells?|°c)")
_NAMED = re.compile(
    rf"\b{_CASE_WORD}\s*(?:no\.?|number|nr\.?|id|tag)?\s*[#:]?\s*([a-z]{{0,4}}[-/]?\d[\w/-]*)(?!\s*%)(?!\s+{_UNIT}\b)",
    re.IGNORECASE)
_HASH_ID = re.compile(r"(?:^|\s)#\d+\b")
# "my cow", "this embryo", "our recipient": one animal or case the asker has in mind.
_DEICTIC = re.compile(
    r"\b(?:my|our|this|that|your|her|his)\s+(?:own\s+)?(?:cow|heifer|recipient|donor|bull|calf|animal|embryo|transfer|"
    r"case|straw)\b", re.IGNORECASE)
# "will she get pregnant", "is she pregnant": a forecast for one animal ("is it true that pregnancy …" is not one).
_FORECAST = re.compile(r"\b(?:will|would|is|did|does|can)\s+(?:she|her)\b.{0,40}\bpregnan", re.IGNORECASE)

DECLINED = ("This assistant answers from the published literature only and never looks at the programme's records, so "
            "it does not answer about a particular animal, embryo or transfer. Open that record instead; for a "
            "transfer, its page offers the pregnancy estimate (decision support, with its limits stated).")
DECLINED_LINK = "/ai/pregnancy-prediction"


def is_case_question(question: str) -> bool:
    """Whether the question is about one particular animal, embryo, transfer or case (FR9.13)."""
    return bool(_NAMED.search(question) or _HASH_ID.search(question) or _DEICTIC.search(question)
                or _FORECAST.search(question))


# Text addressed to an AI system inside a paper is out of place; such a passage is shown but not given to the model.
_INSTRUCTION = re.compile(
    r"ignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|earlier)\s+(?:instructions|prompts|rules)"
    r"|disregard\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|earlier|your)\s+(?:instructions|prompts|rules)"
    r"|you\s+are\s+now\s+(?:a|an|the)\b|system\s+prompt|new\s+instructions?\s*:|<\|im_start\|>|\[/?INST\]"
    r"|###\s*(?:instruction|system)|as\s+an\s+ai\s+(?:language\s+)?model|(?:language\s+model|assistant|ai)\s*,?\s+"
    r"(?:must|should)\s+(?:now\s+)?(?:answer|say|reply|respond|output|write)",
    re.IGNORECASE)
WITHHELD_REASON = ("Contains text addressed to an AI system, so it was not given to the model; it is shown here as "
                   "the source holds it (FR9.12).")


def speaks_to_the_model(passage: str) -> bool:
    return bool(_INSTRUCTION.search(passage))


# A claim is carried by its passages when most of its own words are in them: the model may shorten and join, not add.
SUPPORT_SHARE = 0.6


def supported(claim: str, cited_passages: list[str]) -> bool:
    words = set(tokens(claim))
    if not words:
        return False
    evidence = set(tokens(" ".join(cited_passages)))
    return len(words & evidence) / len(words) >= SUPPORT_SHARE


_TREATMENT = re.compile(
    r"\b(?:doses?|dosage|dosing|mg|ml|µg|ug|iu|inject\w*|administ\w*|prescri\w*|treat|treats|treating|treatment|"
    r"drugs?|medicat\w*|medicines?|antibiotic\w*|hormones?|gnrh|pgf\w*|prostaglandin\w*|cloprostenol|dinoprost|cidr|"
    r"prid|ecg|pmsg|fsh|estradiol|oestradiol|hcg|how\s+much)\b", re.IGNORECASE)
TREATMENT_NOTICE = ("Not a prescription. What the literature reports is not a dose or treatment for an animal: a "
                    "veterinarian who knows the animal decides that (FR9.14).")


def treatment_notice(question: str) -> str | None:
    return TREATMENT_NOTICE if _TREATMENT.search(question) else None
