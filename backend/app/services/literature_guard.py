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
* **Off-topic questions are declined (FR9.18, DEC-170).** A question about the assistant itself ("who are you") or
  naming nothing of cattle reproduction, IVF or embryo transfer is answered "not related" before any search.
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


# A question outside the collection's subject (FR9.18, DEC-170): about the assistant itself ("who are you", "where are
# you") or naming nothing of cattle reproduction, IVF or embryo transfer. Declined before any search, like a case
# question; the rule reads the question's words only. A word counts when it starts with one of these stems, or is one
# of the short terms the field writes as letters.
_ABOUT_ASSISTANT = re.compile(
    r"\b(?:who|where|what|how)\s+(?:are|r)\s+(?:you|u)\b|\bwho\s+(?:made|built|created|trained|owns|wrote)\s+(?:you|u)\b"
    r"|\b(?:what\s+is|what's|whats)\s+your\s+name\b|\byour\s+name\b|\bwhere\s+do\s+(?:you|u)\s+(?:live|come\s+from)\b"
    r"|\bare\s+(?:you|u)\s+(?:a|an)\s+(?:ai|bot|robot|human|person|chatbot|model|machine)\b",
    re.IGNORECASE)
_SUBJECT_STEMS = (
    "cattl", "heifer", "bovin", "buffal", "calf", "calv", "herd", "dairy", "beef", "livestock", "holstein", "friesian",
    "sahiwal", "cholistan", "brahman", "angus", "zebu", "indicus", "taurus", "breed", "veterin",
    "embryo", "blastocyst", "morula", "zygote", "cleav", "oocyt", "follic", "ovar", "ovul", "luteal", "luteum", "luteo",
    "luteinis", "luteiniz", "uter", "endometr", "cervi", "transfer", "recipient", "donor", "sire", "semen", "sperm",
    "insemin", "pregnan", "gestat", "conceiv", "conception", "conceptus", "fertil", "infertil", "reproduc", "estr",
    "oestr", "heat", "synchron", "progest", "prostagland", "cloprostenol", "dinoprost", "gonadotrop", "hormon",
    "vitrif", "cryo", "frozen", "freez", "thaw", "maturat", "ultraso", "fetus", "fetal", "foet", "placent", "abort",
    "twin", "partur", "postpartum", "lactat", "superovul", "laparoscop", "ivf", "ivm", "ivc", "ivp", "opu", "iets")
# Whole words only: as stems these would take in "coward", "bullet" or "strawberry".
_SUBJECT_TERMS = frozenset({
    "cow", "cows", "bull", "bulls", "straw", "straws", "ovum", "ova", "corpus", "sexed",
    "ai", "et", "cl", "p4", "e2", "lh", "fsh", "gnrh", "pgf", "pgf2a", "pgf2", "ecg", "hcg", "pmsg", "cidr", "prid",
    "tai", "ftai", "moet", "bcs", "ovsynch", "cosynch", "presynch"})
OFF_TOPIC = ("Not related to this assistant. It answers questions about cattle reproduction, IVF and embryo transfer "
             "from the papers in Ovulite's literature collection, and nothing else. Ask, for example, whether the size "
             "of the corpus luteum is related to pregnancy after embryo transfer.")


def is_off_topic(question: str) -> bool:
    """Whether the question is outside the literature's subject: about the assistant, or naming none of it."""
    if _ABOUT_ASSISTANT.search(question):
        return True
    # The application's own name begins like "ovulation" and is no subject of the papers.
    words = [word for word in re.findall(r"[a-z0-9]+", question.lower()) if not word.startswith("ovulite")]
    return not any(word in _SUBJECT_TERMS or word.startswith(_SUBJECT_STEMS) for word in words)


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
