"""
Check the starter collection for retraction notices (SRS FR9.16; Phase 7g, DEC-145).

    python scripts/check_retractions.py

Asks Crossref's public API which notices (retraction, expression of concern, correction) update the 60 papers' DOIs, and
writes what it found, with the date, to resources/literature_seed/retraction_check.json. Only the papers' public DOIs are
sent. It marks nothing: an administrator or embryologist marks a paper retracted on the Research Assistant page, with the
notice. Run it before a release that changes the collection; the page says when it was last run.
"""
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

SEED = Path(__file__).resolve().parent.parent / "resources" / "literature_seed"


def notices(dois: list[str]) -> list[dict]:
    found = []
    for i in range(0, len(dois), 20):
        query = urllib.parse.urlencode({"filter": ",".join(f"updates:{d}" for d in dois[i:i + 20]),
                                        "select": "DOI,title,update-to", "rows": 100})
        request = urllib.request.Request(f"https://api.crossref.org/works?{query}", headers={"User-Agent": "literature-check/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response:
            items = json.load(response)["message"]["items"]
        for item in items:
            for update in item.get("update-to", []):
                found.append({"paper": update.get("DOI"), "type": update.get("type"), "notice": item["DOI"],
                              "title": (item.get("title") or [""])[0]})
        time.sleep(1)
    return found


def main() -> int:
    documents = json.loads((SEED / "manifest.json").read_text(encoding="utf-8"))["documents"]
    dois = [d["doi"] for d in documents if d.get("doi")]
    found = notices(dois)
    out = {"checked_on": date.today().isoformat(), "source": "Crossref", "papers": len(dois), "without_doi": len(documents) - len(dois),
           "notices": found}
    (SEED / "retraction_check.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"{len(dois)} papers checked, {len(found)} notices.")
    for n in found:
        print(f"  {n['type']}: {n['paper']} ({n['notice']}: {n['title'][:80]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
