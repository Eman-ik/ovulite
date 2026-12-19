"""Build the OVULITE CSV datasets from the master workbook.

    python OVULITE_DATASETS/_audit/build_datasets.py

Reads docs/dataset/ET Summary.ods (never written) and writes the CSVs into
OVULITE_DATASETS/, plus audit files into OVULITE_DATASETS/_audit/. Every
non-empty workbook row is either used by a dataset, recognised as report
layout, or listed in _audit/unmapped_rows.csv with a reason.

Identifiers are read from the cell's displayed text, because the workbook
stored some tags as dates (donor "2/4" was saved as 2025-02-04). Dates and
measurements are read from the typed cell values.
"""
import collections
import csv
import hashlib
import re
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
REPO = OUT.parent
SRC = REPO / "docs" / "dataset" / "ET Summary.ods"
sys.path.insert(0, str(HERE))
from ods_read import read_ods  # noqa: E402

SRC_SHA256_BEFORE = hashlib.sha256(SRC.read_bytes()).hexdigest()
_order = read_ods(SRC)
SHEETS = [name for name, _ in _order]
V = dict(_order)
T = dict(read_ods(SRC, display=True))

BLANKS = {"", ".", "-", "--", "#VALUE!", "#REF!", "#DIV/0!", "N/A", "NA", "n/a", "nil"}

# ---------------------------------------------------------------- bookkeeping
consumed = collections.defaultdict(dict)   # sheet -> {row_number: how}
corrections = []                           # value changes, each with a reason
sources = []                               # record -> sheet row (audit only)
conflicts = []                             # two recordings that disagree
warnings = []


def use(sheet, row_index, how):
    consumed[sheet][row_index + 1] = how


def src(dataset, record_id, sheet, row_index):
    sources.append({"dataset": dataset, "record_id": record_id, "workbook_sheet": sheet, "workbook_row": row_index + 1})


def fix(dataset, record_id, field, recorded, output, reason):
    corrections.append({"dataset": dataset, "record_id": record_id, "field": field,
                        "recorded_value": recorded, "output_value": output, "reason": reason})


def conflict(topic, record_id, first, second, note):
    conflicts.append({"topic": topic, "record_id": record_id, "first_recording": first,
                      "second_recording": second, "note": note})


# ---------------------------------------------------------------- cell access
def tx(sheet, r, c):
    """Displayed text, whitespace-normalised; placeholders become None."""
    rows = T[sheet]
    if r >= len(rows) or c >= len(rows[r]) or rows[r][c] is None:
        return None
    v = re.sub(r"\s+", " ", rows[r][c]).strip()
    return None if v in BLANKS else v


def va(sheet, r, c):
    rows = V[sheet]
    if r >= len(rows) or c >= len(rows[r]):
        return None
    return rows[r][c]


def row_nonempty(sheet, r):
    return any(tx(sheet, r, c) is not None for c in range(len(T[sheet][r])))


def num(sheet, r, c):
    v = va(sheet, r, c)
    if isinstance(v, float):
        return int(v) if v.is_integer() else round(v, 6)
    t = tx(sheet, r, c)
    if t is None:
        return None
    t2 = t.replace("%", "").replace(",", "").strip()
    try:
        f = float(t2)
    except ValueError:
        return None
    if t.endswith("%"):
        f = f / 100
    return int(f) if f.is_integer() else round(f, 6)


MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_text_date(t, order="dmy"):
    t = t.strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T].*)?", t)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})[/\-. ](\d{1,2})[/\-. ]+(\d{2,4})(?: .*)?", t)
        if m:
            a, b, y = map(int, m.groups())
            d, mo = (a, b) if order == "dmy" else (b, a)
        else:
            m = re.fullmatch(r"(\d{1,2})[- ]([A-Za-z]{3})[A-Za-z]*[- ,]+(\d{2,4})", t)
            if not m:
                return None
            d, mo, y = int(m.group(1)), MONTHS.get(m.group(2).lower()), int(m.group(3))
            if mo is None:
                return None
    if y < 100:
        y += 2000
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


PLAUSIBLE = ("2000-01-01", "2030-12-31")


def to_date(sheet, r, c, order="dmy", dataset=None, record_id=None, field=None):
    v = va(sheet, r, c)
    t = tx(sheet, r, c)
    if isinstance(v, tuple) and v[0] == "date":
        iso = v[1][:10]
        if PLAUSIBLE[0] <= iso <= PLAUSIBLE[1]:
            return iso
        fix(dataset or sheet, record_id or f"row {r + 1}", field or f"column {c + 1}", t or iso, "",
            f"Impossible date {iso} (a small number or mistyped year stored as a date); left blank")
        return None
    if t is None:
        return None
    iso = parse_text_date(t, order)
    if iso and not (PLAUSIBLE[0] <= iso <= PLAUSIBLE[1]):
        fix(dataset or sheet, record_id or f"row {r + 1}", field or f"column {c + 1}", t, "",
            f"Impossible date {iso} (mistyped year); left blank")
        return None
    if dataset:
        if iso:
            fix(dataset, record_id, field, t, iso, f"Date typed as text; read as {'day/month' if order == 'dmy' else 'month/day'}/year")
        else:
            fix(dataset, record_id, field, t, "", "Not a recognisable date; left blank")
    return iso


def slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").upper()


def key(s):
    return re.sub(r"\s+", " ", (s or "")).strip().casefold()


# ---------------------------------------------------------------- vocabularies
# A missing or unconfirmed result. Never "Open": in the workbook and the application that word means not pregnant.
NO_RESULT = "No result"


def pregnancy(recorded):
    """(status, kind). Recorded 'Open' is this programme's word for a negative
    check, so it becomes 'Not Pregnant'; a missing or unconfirmed result is
    NO_RESULT. Loss and calving are events, not statuses."""
    if recorded is None:
        return NO_RESULT, "missing"
    k = key(recorded)
    if k in ("pregnant", "p", "+", "preg"):
        return "Pregnant", "check"
    if k in ("open", "not pregnant", "non pregnant", "non-pregnant", "nonpregnant", "empty", "negative"):
        return "Not Pregnant", "check"
    if k in ("recheck", "re-check", "re check"):
        return NO_RESULT, "recheck"
    if "abort" in k or k.startswith("dead"):
        return None, "loss"
    if k in ("calved", "calving", "delivered"):
        return None, "calving"
    if "still" in k:
        return None, "stillbirth"
    return NO_RESULT, "unrecognised"


BREEDS = {
    "grey brahman": "Grey Brahman", "g.brah": "Grey Brahman", "gbr": "Grey Brahman", "g.b": "Grey Brahman",
    "red brahman": "Red Brahman", "holstien fresian": "Holstein Friesian", "holstein friesian": "Holstein Friesian",
    "hf": "Holstein Friesian", "frisien": "Holstein Friesian", "braford": "Braford", "breford": "Braford",
    "beef master": "Beef Master", "beefmaster": "Beef Master", "nukra": "Nukra", "cholistani": "Cholistani",
    "chlostani": "Cholistani", "beef crossbred": "Beef crossbred", "cross breed": "Crossbred", "cross": "Crossbred",
    "local crossbred": "Local crossbred", "angus": "Angus", "sahiwal": "Sahiwal", "kallion": "Kallion",
}


def breed(recorded, dataset, record_id, field):
    if recorded is None:
        return None
    out = BREEDS.get(key(recorded))
    if out is None:
        return recorded
    if out != recorded:
        fix(dataset, record_id, field, recorded, out, "Breed spelling standardised")
    return out


def semen(recorded):
    if recorded is None:
        return None
    k = key(recorded)
    if k == "conventional":
        return "Conventional"
    if k in ("sexed female", "pre-sorted for female", "sexed - female"):
        return "Sexed (female)"
    if k in ("sex", "sexed"):
        return "Sexed"
    return recorded


def yes_no(recorded):
    if recorded is None:
        return None
    k = key(recorded)
    if k in ("yes", "y"):
        return "Yes"
    if k in ("no", "n"):
        return "No"
    return recorded


def side(recorded):
    if recorded is None:
        return None
    k = key(recorded)
    return {"right": "Right", "left": "Left", "r": "Right", "l": "Left"}.get(k, recorded)


# ---------------------------------------------------------------- farms & clients
FARMS = [
    # farm_id, name, type, location, recorded as, notes
    ("DZF", "DayZee Farms", "DayZee", "", ["DZF", "Dayzee", "DayZee"], "DayZee's own farm and laboratory."),
    ("DZF-DM", "DZF DM", "DayZee", "", ["DZF DM"],
     "Recorded as 'DZF DM' on 59 transfers, all for client Dammam. Kept separate from DZF: the workbook does not say what 'DM' means."),
    ("MODEL", "Model Cattle Farm", "Client farm", "Karachi", ["Model Cattle Farm", "Model Cattle (Karachi)"], ""),
    ("MAIDAN", "Maidan Cattle", "Client farm", "Karachi", ["Maidan Cattle (Karachi)"], ""),
    ("ZAYYAN", "Zayyan Cattle Farm", "Client farm", "", ["Zayyan Cattle Farm"], ""),
    ("EASTERN", "Eastern Dairies", "Client farm", "", ["Eastren Farm", "Eastern Dairy", "Eastern Dairies", "Eastern Farm"],
     "'Eastren Farm' on transfers is read as a misspelling of Eastern."),
    ("NISHAT", "Nishat Farm", "Client farm", "", ["Nishat Farm"], ""),
    ("RANDHAWA", "Ali Randhawa Farm", "Client farm", "", ["Ali Randhwa Farm", "Ali Randhawa Farm"], ""),
    ("GHANI", "Ghani Dairies", "Client farm", "", ["Ghanni Dairies", "Ghani Dairy", "Ghani Dairy farm", "Ghani Dairies"], ""),
    ("MATRIX", "Matrix Dairies", "Client farm", "", ["Matrix Dairy farm", "Matrix Dairy", "Matrix Dairies"], ""),
    ("AZIZ-AMIN", "Aziz Amin Dairy Farm", "Client farm", "", ["Aziz Amin Dairy Farm", "Aziz Amin"],
     "Appears only in the Matrix Dairies OPU sheets."),
]
FARM_BY = {key(a): f[0] for f in FARMS for a in f[4]}
farm_seen = collections.defaultdict(set)


def farm_id(recorded, context):
    if recorded is None:
        return None
    fid = FARM_BY.get(key(recorded))
    if fid is None:
        warnings.append(f"Unknown farm name {recorded!r} in {context}")
        return None
    farm_seen[fid].add(recorded)
    return fid


CLIENTS = [
    # client_id, name, farm_id, recorded as, notes
    ("CL-DAYZEE", "DayZee Farms", "DZF", ["Dayzee Farm", "Dayzee", "DZF"], "DayZee's own animals."),
    ("CL-DAYZEE-FAHAD", "Dayzee Fahad", None, ["Dayzee Fahad"], "Kept as recorded; the workbook does not say whether this is DayZee or Sardar Fahad."),
    ("CL-AQ", "AQ Cattle", None, ["AQ", "AQ Cattle"], ""),
    ("CL-PALARI", "Waqas Palari (Palari Cattle)", None, ["Palari", "Waqas Palari", "WP", "Palari Cattle", "Palari Cattle Farm"], ""),
    ("CL-DAMMAM", "Dammam Cattle", None, ["Dammam", "Dammam Cattle"], ""),
    ("CL-WALI", "Sheikh Wali (Modern Cattle)", None, ["Wali", "Sheikh Wali", "Modern Cattle - Sheikh Wali"], "Also known as Friend Cattle (order sheet)."),
    ("CL-ZAYYAN", "Zayyan Cattle", "ZAYYAN", ["Zayyan", "Zayyan Cattle", "Zayyan cattle"], ""),
    ("CL-MUZAMMIL", "Umar c/o Muzammil", None, ["Muzammil", "Umar co Muzammil YT", "C/O Muzammil", "Umar co Muzammil"], ""),
    ("CL-EASTERN", "Eastern Dairies", "EASTERN", ["Eastern Farm", "Eastern Dairies", "Eastern Dairy"], ""),
    ("CL-DAWOOD", "Mr. Dawood", None, ["Dawood", "Mr. Dawood"], ""),
    ("CL-SARDAR-FAHAD", "Sardar Fahad", None, ["Sardar Fahad", "SFQ"],
     "'SFQ' is read as Sardar Fahad's initials: his report is titled 'Sardar Fahad Q…' and sheet SFQ lists his pairings."),
    ("CL-NISHAT", "Nishat", "NISHAT", ["Nishat Farm", "Nishat"], ""),
    ("CL-BRAFORD", "Braford (as recorded)", None, ["Braford"], "Recorded in the Client column; may be a breed rather than a client."),
    ("CL-RANDHAWA", "Ali Randhawa", "RANDHAWA", ["Ali Randhawa"], ""),
    ("CL-ARSALAN", "Muhammad Arsalan", None, ["Arsalan", "Muhammad Arsalan"], ""),
    ("CL-HAROON-AHMAD", "Haroon + Ahmad (shared, as recorded)", None, ["Haroon+Ahmad"], "Transfers recorded against two clients at once."),
    ("CL-GHANI", "Ghani Dairies", "GHANI", ["Ghanni Dairies", "Ghani Dairies"], ""),
    ("CL-GHULAM-HAROON", "Ghulam + Haroon (shared, as recorded)", None, ["Ghulam+Haroon"], "Transfers recorded against two clients at once."),
    ("CL-AHMAD", "Ahmad (as recorded)", None, ["Ahmad"], "May be Ahmed Masood; not merged because the name alone does not show it."),
    ("CL-HAMZA", "Hamza Saeed", None, ["Hamza Saeed"], ""),
    ("CL-AK", "AK Breeder", None, ["AK Breeder"], ""),
    ("CL-WALEED", "Waleed", None, ["Waleed"], ""),
    ("CL-IBTESAM", "Ibtisam ul Haq", None, ["Ibtesam", "Ibtisam", "Ibtisam ul Haq"], ""),
    ("CL-FAIZAN-MAIDAN", "Faizan (Maidan)", None, ["Faizan (Maidan)"], "May be Maidan Cattle; kept as recorded."),
    ("CL-HAROON", "Haroon Ishaq", None, ["Haroon", "Haroon Ishaq"], ""),
    ("CL-ALI-NASIR", "Ali Nasir", None, ["Ali Nasir", "Ali Nisar"], ""),
    ("CL-SAROSH", "Sarosh", None, ["Sarosh"], ""),
    ("CL-GHULAM", "Ghulam Mohyuddin", None, ["Ghulam", "Ghulam Mohyuddin"], ""),
    ("CL-AHMED-MASOOD", "Ahmed Masood", None, ["Ahmed Masood"], ""),
    ("CL-AUN-RAZA", "Aun Raza", None, ["Aun Raza"], ""),
    ("CL-FC-DAIRY", "FC Dairy Farm", None, ["FC Dairy Farm"], ""),
    ("CL-MATRIX", "Matrix Dairies", "MATRIX", ["Matrix Dairies"], ""),
    ("CL-MODEL", "Model Cattle (Karachi)", "MODEL", ["Model Cattle (Karachi)"], "Recorded in the Customer ID column."),
    ("CL-MAIDAN", "Maidan Cattle (Karachi)", "MAIDAN", ["Maidan Cattle (Karachi)"], "Recorded in the Customer ID column."),
    ("CL-OMAR-RIAZ", "Omar Riaz", None, ["Omar Riaz"], "Artificial insemination client."),
]
CLIENT_BY = {key(a): c[0] for c in CLIENTS for a in c[3]}
client_seen = collections.defaultdict(set)


def client_id(recorded, context, quiet=False):
    if recorded is None:
        return None
    cid = CLIENT_BY.get(key(recorded))
    if cid is None:
        if not quiet:
            warnings.append(f"Unknown client name {recorded!r} in {context}")
        return None
    client_seen[cid].add(recorded)
    return cid


# ---------------------------------------------------------------- animals
recipients = {}   # (farm_id, tag) -> dict
donors = {}       # donor_id -> dict
sires = {}        # sire_id -> dict


def recipient(farm, tag):
    k = (farm or "UNKNOWN", tag)
    if k not in recipients:
        rid = f"REC-{farm or 'UNKNOWN'}-{slug(tag)}"
        recipients[k] = {"recipient_id": rid, "tag": tag, "farm_id": farm, "breeds": collections.Counter(),
                         "cow_or_heifer": collections.Counter(), "first_seen": None, "last_seen": None, "notes": set()}
    return recipients[k]


def seen(rec, d):
    if d:
        rec["first_seen"] = min(filter(None, [rec["first_seen"], d]))
        rec["last_seen"] = max(filter(None, [rec["last_seen"], d]))


def donor(tag, farm=None):
    """Register donors share one namespace; lab-report donors are scoped to their farm."""
    did = f"DON-{farm}-{slug(tag)}" if farm else f"DON-{slug(tag)}"
    if did not in donors:
        donors[did] = {"donor_id": did, "tag": tag, "farm_id": farm, "breeds": collections.Counter(),
                       "bw_epd": collections.Counter(), "also_recorded_as": set(), "first_seen": None, "last_seen": None}
    return donors[did]


def sire(name):
    sid = f"SIR-{slug(name)}"
    if sid not in sires:
        sires[sid] = {"sire_id": sid, "name": name, "breeds": collections.Counter(), "bw_epd": collections.Counter(),
                      "semen_types": collections.Counter(), "first_seen": None, "last_seen": None}
    return sires[sid]


def most(counter):
    return counter.most_common(1)[0][0] if counter else None


def find_header(sheet, needles, start=0):
    """First row at/after `start` whose cells contain every needle (case-insensitive)."""
    for r in range(start, len(T[sheet])):
        cells = [key(tx(sheet, r, c)) for c in range(len(T[sheet][r]))]
        if all(any(n in c for c in cells if c) for n in needles):
            return r
    raise RuntimeError(f"header {needles} not found in {sheet}")


def col_of(sheet, r, needle, after=-1):
    for c in range(after + 1, len(T[sheet][r])):
        if needle in key(tx(sheet, r, c)):
            return c
    return None


def prepared(sheet, label):
    for r in range(min(12, len(T[sheet]))):
        for c in range(len(T[sheet][r])):
            if key(tx(sheet, r, c)) == key(label):
                for c2 in range(c + 1, len(T[sheet][r])):
                    if tx(sheet, r, c2):
                        d = to_date(sheet, r, c2) if "on" in label.lower() else None
                        return d or tx(sheet, r, c2)
    return None


def mark_layout(sheet, upto_row, how="Report title, prepared-for/on and description"):
    for r in range(upto_row):
        if row_nonempty(sheet, r) and (r + 1) not in consumed[sheet]:
            use(sheet, r, how)


# ================================================================= ET Data
transfers, embryos, followups, opu_sessions, opu_session_donors, ivf_batches = [], [], [], [], [], []
register_opu = {}
SH = "ET Data"
hdr = 0
use(SH, hdr, "Column headings")
farm_names = {key(a) for f in FARMS for a in f[4]}
for r in range(1, len(T[SH])):
    if not row_nonempty(SH, r):
        continue
    use(SH, r, "embryo_transfers.csv (+ embryos, pregnancy_followups, opu_sessions, animals)")
    et_no = num(SH, r, 0)
    tid = f"ET-{int(et_no):04d}"
    src("embryo_transfers", tid, SH, r)
    et_date = to_date(SH, r, 5, dataset="embryo_transfers", record_id=tid, field="et_date")
    farm = farm_id(tx(SH, r, 6), f"ET Data row {r + 1}")
    tag = tx(SH, r, 7)
    rec = recipient(farm, tag)
    rb = breed(tx(SH, r, 8), "embryo_transfers", tid, "recipient_breed")
    if rb:
        rec["breeds"][rb] += 1
    coh = tx(SH, r, 9)
    if coh:
        rec["cow_or_heifer"][coh] += 1
    seen(rec, et_date)

    # Columns 40-42 are shifted on some Zayyan/Wali rows: farm name in Semen type, breed in SIRE BW EPD.
    sire_epd_raw, semen_raw, sire_breed_raw = tx(SH, r, 40), tx(SH, r, 41), tx(SH, r, 42)
    sire_epd = num(SH, r, 40)
    if semen_raw and key(semen_raw) in farm_names:
        fix("embryo_transfers", tid, "semen_type", semen_raw, "", "Farm name typed in the Semen type column; semen type not recorded")
        semen_raw = None
        if sire_epd_raw and sire_epd is None and not sire_breed_raw:
            fix("embryo_transfers", tid, "sire_breed", f"(SIRE BW EPD) {sire_epd_raw}", sire_epd_raw,
                "Sire breed typed in the SIRE BW EPD column on a shifted row; moved to sire breed")
            sire_breed_raw = sire_epd_raw
    elif sire_epd_raw and sire_epd is None:
        if not sire_breed_raw:
            fix("embryo_transfers", tid, "sire_breed", f"(SIRE BW EPD) {sire_epd_raw}", sire_epd_raw,
                "Sire breed typed in the SIRE BW EPD column; moved to sire breed")
            sire_breed_raw = sire_epd_raw
        elif key(BREEDS.get(key(sire_epd_raw), sire_epd_raw)) == key(BREEDS.get(key(sire_breed_raw), sire_breed_raw)):
            fix("embryo_transfers", tid, "sire_bw_epd", sire_epd_raw, "", "Sire breed repeated in the SIRE BW EPD column; EPD not recorded")
        else:
            fix("embryo_transfers", tid, "sire_bw_epd", sire_epd_raw, "", "Text in the SIRE BW EPD column differs from the sire breed; EPD not recorded")

    donor_tag = tx(SH, r, 33)
    d_breed = breed(tx(SH, r, 34), "embryo_transfers", tid, "donor_breed")
    d_epd = num(SH, r, 35)
    sire_name = tx(SH, r, 36)
    s_breed = breed(sire_breed_raw, "embryo_transfers", tid, "sire_breed")
    sem = semen(semen_raw)
    if semen_raw and sem != semen_raw:
        fix("embryo_transfers", tid, "semen_type", semen_raw, sem, "Semen type standardised")
    opu_date = to_date(SH, r, 32, dataset="embryo_transfers", record_id=tid, field="opu_date")

    did = sid = None
    donor_tags = [p.strip() for p in donor_tag.split("+")] if donor_tag else []
    for dt_ in donor_tags:
        d = donor(dt_)
        if d_breed:
            d["breeds"][d_breed] += 1
        if d_epd is not None:
            d["bw_epd"][d_epd] += 1
        seen(d, opu_date or et_date)
    if len(donor_tags) == 1:
        did = f"DON-{slug(donor_tags[0])}"
    if sire_name:
        s = sire(sire_name)
        sid = s["sire_id"]
        if s_breed:
            s["breeds"][s_breed] += 1
        if sire_epd is not None:
            s["bw_epd"][sire_epd] += 1
        if sem:
            s["semen_types"][sem] += 1
        seen(s, et_date)

    opu_id = None
    if donor_tag and opu_date:
        opu_id = f"OPU-{opu_date.replace('-', '')}-{slug(donor_tag)}"
        if opu_id not in register_opu:
            register_opu[opu_id] = {"opu_session_id": opu_id, "opu_date": opu_date, "farm_id": None,
                                    "donor_tags_as_recorded": donor_tag, "donor_count": len(donor_tags),
                                    "record_basis": "Transfer records (OPU date and donor written on each transfer)",
                                    "technician": None, "transfers": 0}
            for dt_ in donor_tags:
                opu_session_donors.append({"opu_session_id": opu_id, "donor_id": f"DON-{slug(dt_)}", "donor_tag": dt_})
        register_opu[opu_id]["transfers"] += 1

    pc1_rec, pc2_rec, status_rec = tx(SH, r, 26), tx(SH, r, 28), tx(SH, r, 30)
    calving_cell = tx(SH, r, 39)
    if calving_cell and "abort" in key(calving_cell):
        fix("embryo_transfers", tid, "expected_calving_date", calving_cell, "",
            "An abortion was written in the expected-calving cell; recorded as a pregnancy loss")
        status_rec = "; ".join(filter(None, [status_rec, calving_cell]))
    pc1_status, pc1_kind = pregnancy(pc1_rec)
    pc2_status, pc2_kind = pregnancy(pc2_rec) if pc2_rec else (None, None)
    loss = [x for x in (pc2_rec, status_rec) if x and ("abort" in key(x) or pregnancy(x)[1] == "loss")]
    calving = pc2_rec if pc2_kind in ("calving", "stillbirth") else None
    heat = "Yes" if "yes" in (key(tx(SH, r, 10)), key(tx(SH, r, 23))) else None
    stage = tx(SH, r, 21)

    # Latest status: the last recorded result, with loss and calving taking effect after it.
    latest = pc1_status
    if pc2_kind in ("check",):
        latest = pc2_status
    if loss:
        latest = "Pregnancy lost"
    elif pc2_kind == "calving":
        latest = "Calved"
    elif pc2_kind == "stillbirth":
        latest = "Stillbirth"
    conflict_note = None
    if pc1_status == "Not Pregnant" and pc2_status == "Pregnant":
        conflict_note = "Not pregnant at PC1 but pregnant at PC2"
    if pc1_status == "Pregnant" and pc2_status == "Not Pregnant":
        if loss:
            # The second check says only "Open"; the abortion is written in the status column, undated.
            conflict_note = ("Pregnant at PC1, not pregnant at PC2: the status column records "
                             f"'{'; '.join(dict.fromkeys(loss))}', with no date")
        else:
            conflict_note = "Pregnant at PC1, not pregnant at PC2: a loss between checks, not recorded as an abortion"

    client_rec = tx(SH, r, 37)
    t = {
        "transfer_id": tid, "et_number": int(et_no), "et_date": et_date,
        "synchronisation_date": to_date(SH, r, 4, dataset="embryo_transfers", record_id=tid, field="synchronisation_date"),
        "laboratory": tx(SH, r, 1), "satellite": tx(SH, r, 2), "customer": tx(SH, r, 3),
        "client_id": client_id(client_rec, f"ET Data row {r + 1}"), "client_as_recorded": client_rec,
        "farm_id": farm, "recipient_id": rec["recipient_id"], "recipient_tag": tag, "recipient_breed": rb,
        "cow_or_heifer": coh, "weight_kg": num(SH, r, 11), "body_condition_score": num(SH, r, 20),
        "heat_observed": heat, "heat_day": num(SH, r, 24), "cl_side": side(tx(SH, r, 12)), "cl_size_mm": num(SH, r, 13),
        "protocol": tx(SH, r, 14), "embryo_id": f"EMB-{tid}", "embryo_stage": stage, "embryo_grade": num(SH, r, 22),
        "embryo_type": tx(SH, r, 15), "cane_number": tx(SH, r, 16),
        "freezing_date": to_date(SH, r, 17, dataset="embryo_transfers", record_id=tid, field="freezing_date"),
        "culture_media": tx(SH, r, 29), "opu_session_id": opu_id, "opu_date": opu_date,
        "donor_id": did, "donor_tag": donor_tag, "donor_breed": d_breed, "sire_id": sid, "sire_name": sire_name,
        "sire_breed": s_breed, "semen_type": sem, "et_technician": tx(SH, r, 18), "et_assistant": tx(SH, r, 19),
        "pc1_date": to_date(SH, r, 25, dataset="embryo_transfers", record_id=tid, field="pc1_date"),
        "pc1_result_recorded": pc1_rec, "pregnancy_status": pc1_status,
        "pc2_date": to_date(SH, r, 27, dataset="embryo_transfers", record_id=tid, field="pc2_date"),
        "pc2_result_recorded": pc2_rec, "pc2_status": pc2_status if pc2_kind == "check" else None,
        "pregnancy_loss": "Yes" if loss else None, "pregnancy_loss_recorded": "; ".join(dict.fromkeys(loss)) or None,
        "calving_outcome": calving, "latest_status": latest, "followup_conflict": conflict_note,
        "days_in_pregnancy": num(SH, r, 38),
        "expected_calving_date": None if calving_cell and "abort" in key(calving_cell) else to_date(
            SH, r, 39, dataset="embryo_transfers", record_id=tid, field="expected_calving_date"),
    }
    if "," in (stage or ""):
        fix("embryo_transfers", tid, "embryo_stage", stage, stage, "Two stages recorded for one transfer; kept as written")
    if pc1_kind == "unrecognised":
        warnings.append(f"{tid}: unrecognised PC1 result {pc1_rec!r}")
    transfers.append(t)

    embryos.append({
        "embryo_id": f"EMB-{tid}", "identity_basis": "Recorded on the transfer sheet; no laboratory embryo ID exists",
        "transfer_id": tid, "donor_id": did, "donor_tag": donor_tag, "sire_id": sid, "sire_name": sire_name,
        "opu_session_id": opu_id, "opu_date": opu_date, "embryo_stage": stage, "embryo_grade": t["embryo_grade"],
        "embryo_type": t["embryo_type"], "cane_number": t["cane_number"], "freezing_date": t["freezing_date"],
        "culture_media": t["culture_media"], "semen_type": sem, "status": "Transferred",
    })

    n = 0
    for label, d_, rec_, st_, kind in [("1st pregnancy check", t["pc1_date"], pc1_rec, pc1_status, pc1_kind),
                                       ("2nd pregnancy check", t["pc2_date"], pc2_rec, pc2_status, pc2_kind)]:
        if label.startswith("2nd") and not (rec_ or d_):
            continue
        if kind is None:  # a check date with no result written
            kind, st_ = "missing", NO_RESULT
        n += 1
        event = {"check": "Pregnancy check", "missing": "Pregnancy check", "recheck": "Pregnancy check",
                 "unrecognised": "Pregnancy check", "loss": "Pregnancy loss", "calving": "Calving",
                 "stillbirth": "Calving"}[kind]
        followups.append({"followup_id": f"{tid}-F{n}", "transfer_id": tid, "recipient_id": rec["recipient_id"],
                          "sequence": n, "event": event, "check_label": label, "event_date": d_,
                          "days_after_transfer": (date.fromisoformat(d_) - date.fromisoformat(et_date)).days if d_ and et_date else None,
                          "result_recorded": rec_, "pregnancy_status": st_ if event == "Pregnancy check" else None,
                          "detail": "Result missing" if kind == "missing" else ("Recheck requested" if kind == "recheck" else None)})
    if status_rec and "abort" in key(status_rec) and (pc2_rec or "") not in status_rec:
        n += 1
        followups.append({"followup_id": f"{tid}-F{n}", "transfer_id": tid, "recipient_id": rec["recipient_id"],
                          "sequence": n, "event": "Pregnancy loss", "check_label": "Status column", "event_date": None,
                          "days_after_transfer": None, "result_recorded": status_rec, "pregnancy_status": None,
                          "detail": "Recorded in the Status column; date not recorded"})

transfer_by_id = {t["transfer_id"]: t for t in transfers}
by_date_tag = collections.defaultdict(list)
by_client_tag = collections.defaultdict(list)
for t in transfers:
    by_date_tag[(t["et_date"], key(t["recipient_tag"]))].append(t)
    by_client_tag[(t["client_id"], key(t["recipient_tag"]))].append(t)
opu_sessions.extend(register_opu.values())


def match_transfer(et_date, tag, client=None, farms=None):
    """A transfer for this report line, or None. Never guesses between candidates."""
    if not tag:
        return None, "no recipient tag"
    cands = by_date_tag.get((et_date, key(tag)), []) if et_date else by_client_tag.get((client, key(tag)), [])
    if farms:
        narrowed = [t for t in cands if t["farm_id"] in farms]
        cands = narrowed or cands
    if len(cands) > 1 and client:
        narrowed = [t for t in cands if t["client_id"] == client]
        cands = narrowed or cands
    if len(cands) == 1:
        return cands[0], None
    return None, ("no transfer with this ET date and recipient" if not cands else f"{len(cands)} transfers match; not resolved")


# ================================================================= Recipients Data (treatment log)
cycles, treatments = [], []
SH = "Recipients Data"
use(SH, 0, "Column headings")
dzf_tags = {key(t["recipient_tag"]): t for t in transfers if t["farm_id"] in ("DZF", "DZF-DM")}
for r in range(1, len(T[SH])):
    if not row_nonempty(SH, r):
        continue
    use(SH, r, "recipient_treatment_cycles.csv + recipient_treatments.csv")
    idx = num(SH, r, 0)
    cid = f"CYC-{int(idx):04d}" if isinstance(idx, int) else f"CYC-R{r + 1}"
    src("recipient_treatment_cycles", cid, SH, r)
    tag = tx(SH, r, 1)
    et_flag_raw = tx(SH, r, 17)
    et_flag = yes_no(et_flag_raw)
    et_date = to_date(SH, r, 18, dataset="recipient_treatment_cycles", record_id=cid, field="et_date")
    tr = None
    why = None
    if et_flag == "Yes":
        tr, why = match_transfer(et_date, tag, farms={"DZF", "DZF-DM"})
    if tr:
        rec_id, farm = tr["recipient_id"], tr["farm_id"]
    else:
        # The treatment log is DayZee's: every matched cycle is at DZF or DZF DM, and those herds share no tags.
        hit = dzf_tags.get(key(tag)) if tag else None
        farm = hit["farm_id"] if hit else "DZF"
        rec = recipient(farm, tag) if tag else None
        rec_id = rec["recipient_id"] if rec else None
        if rec and not hit:
            rec["notes"].add("Recorded only in the treatment log; farm taken as DZF (the log's farm)")
    if tag:
        recrow = recipient(farm, tag)
    preg_rec = tx(SH, r, 31)
    preg_status, preg_kind = pregnancy(preg_rec) if et_flag == "Yes" else (None, None)
    if et_flag == "Yes" and preg_kind == "loss":
        preg_status = "Pregnant"  # 'Aborted' implies a confirmed pregnancy that was then lost
    steps = [(3, 5), (6, 7), (8, 9), (10, 11)]
    start = None
    for n, (dc, tc) in enumerate(steps, 1):
        d_ = to_date(SH, r, dc, dataset="recipient_treatments", record_id=f"{cid}-T{n}", field="treatment_date")
        trt = tx(SH, r, tc)
        if n == 1:
            start = d_
        if d_ or trt:
            treatments.append({"treatment_id": f"{cid}-T{n}", "cycle_id": cid, "recipient_id": rec_id, "recipient_tag": tag,
                               "step": n, "treatment_date": d_, "treatment": trt})
    if tag:
        seen(recrow, start)
    heat_raw = tx(SH, r, 12)
    heat_date = to_date(SH, r, 12) if heat_raw and re.match(r"\d{4}-\d\d-\d\d", heat_raw) else None
    cl_size = num(SH, r, 16)
    cl_side_val = side(tx(SH, r, 15))
    if tx(SH, r, 16) in ("Right", "Left", "right", "left") and not cl_side_val:
        cl_side_val = side(tx(SH, r, 16))
        fix("recipient_treatment_cycles", cid, "cl_side", f"(CL Size mm) {tx(SH, r, 16)}", cl_side_val,
            "CL side typed in the CL size column; moved to CL side")
    cycles.append({
        "cycle_id": cid, "recipient_id": rec_id, "recipient_tag": tag, "farm_id": farm,
        "synchronisation_group": tx(SH, r, 2), "start_date": start, "ovarian_status_at_start": tx(SH, r, 4),
        "heat_observed": "Yes" if heat_date else yes_no(heat_raw), "heat_date": heat_date,
        "cl_check_date": to_date(SH, r, 13, dataset="recipient_treatment_cycles", record_id=cid, field="cl_check_date"),
        "cl_present": yes_no(tx(SH, r, 14)), "cl_side": cl_side_val, "cl_size_mm": cl_size,
        "transferred": et_flag if et_flag in ("Yes", "No") else None, "et_date": et_date,
        "transfer_id": tr["transfer_id"] if tr else None,
        "transfer_link_note": None if tr or et_flag != "Yes" else f"No matching transfer: {why}",
        "weight_kg": num(SH, r, 19), "donor_recorded": tx(SH, r, 20), "donor_breed_recorded": tx(SH, r, 21),
        "sire_recorded": tx(SH, r, 22), "sire_breed_recorded": tx(SH, r, 23), "embryos_or_straws": tx(SH, r, 24),
        "embryo_number_recorded": tx(SH, r, 25), "embryo_day": tx(SH, r, 26), "embryo_stage": tx(SH, r, 27),
        "embryo_quality": tx(SH, r, 28), "embryo_type_recorded": tx(SH, r, 29), "et_technician": tx(SH, r, 30),
        "pregnancy_check_result_recorded": preg_rec, "pregnancy_status": preg_status,
        "pregnancy_check_date": to_date(SH, r, 32, dataset="recipient_treatment_cycles", record_id=cid, field="pregnancy_check_date"),
        "expected_calving_date": to_date(SH, r, 33, dataset="recipient_treatment_cycles", record_id=cid, field="expected_calving_date"),
        "heat_after_et": yes_no(tx(SH, r, 34)),
        "abort_date": to_date(SH, r, 35, dataset="recipient_treatment_cycles", record_id=cid, field="abort_date"),
    })
    if tx(SH, r, 16) and cl_size is None and tx(SH, r, 16) not in ("Right", "Left", "right", "left"):
        fix("recipient_treatment_cycles", cid, "cl_size_mm", tx(SH, r, 16), "", "Not a measurement; left blank")
    # Cross-check against the transfer register where linked.
    if tr:
        a, b = cycles[-1]["pregnancy_status"], tr["pregnancy_status"]
        if preg_rec and a and b and a != b and not (preg_kind == "loss" and tr["pregnancy_loss"]):
            conflict("Pregnancy result: treatment log vs transfer register", f"{cid} / {tr['transfer_id']}",
                     f"log: {preg_rec}", f"register PC1: {tr['pc1_result_recorded']}", "Both kept as recorded")

# ================================================================= Lab OPU / IVF sheets
lab_rows = {}  # (farm, date, donor-key) -> session dict (merges Matrix Dairy with Sheet34)


def donor_key(text):
    return "+".join(sorted(p.strip() for p in text.split("+")))


def lab_session(farm, d_, donor_text, sheet, r):
    k = (farm, d_, donor_key(donor_text))
    if k not in lab_rows:
        lab_rows[k] = {"farm_id": farm, "opu_date": d_, "donor_tags_as_recorded": donor_text, "fields": {}, "rows": []}
    lab_rows[k]["rows"].append((sheet, r))
    return lab_rows[k]


def put(sess, field, value, sheet):
    if value is None:
        return
    prev = sess["fields"].get(field)
    if prev and prev[0] != value:
        conflict(f"Lab sheets disagree on {field}", f"{sess['farm_id']} {sess['opu_date']} {sess['donor_tags_as_recorded']}",
                 f"{prev[1]}: {prev[0]}", f"{sheet}: {value}", "Value from the first sheet kept")
        return
    if not prev:
        sess["fields"][field] = (value, sheet)


# Sheet34: detailed lab working sheet (no header row). Read first so its values take precedence.
SH = "Sheet34"
for r in range(len(T[SH])):
    if not row_nonempty(SH, r):
        continue
    dn = tx(SH, r, 3)
    if not dn:
        use(SH, r, "Unmapped: no donor")
        continue
    use(SH, r, "opu_sessions.csv + ivf_lab_batches.csv")
    d_ = to_date(SH, r, 1)  # two rows have no date; left blank rather than copied from a neighbour
    farm = farm_id(tx(SH, r, 5), f"{SH} row {r + 1}")
    s = lab_session(farm, d_, dn, SH, r)
    for f, c in [("lab_session_number", 0), ("oocytes_retrieved", 18), ("oocytes_in_maturation", 19),
                 ("oocytes_in_culture", 20), ("cleaved", 21), ("embryos_day6", 23), ("embryos_day7", 24),
                 ("embryos_day8", 25), ("embryos_unlabelled_column", 26), ("total_embryos", 27), ("a_grade_embryos", 28)]:
        put(s, f, num(SH, r, c), SH)
    cr = num(SH, r, 22)
    put(s, "cleavage_rate", cr, SH)
    for f, c in [("technician", 2), ("donor_breed", 4), ("sire_name", 6), ("sire_breed", 8), ("semen_type", 9), ("embryologist_code", 30)]:
        put(s, f, tx(SH, r, c), SH)
    if tx(SH, r, 7):
        put(s, "unlabelled_value_column_h", tx(SH, r, 7), SH)

for SH in ("Matrix Dairy", "Ghani DairyIVF"):
    h = find_header(SH, ["date", "opu tech", "dame tagid"])
    mark_layout(SH, h)
    use(SH, h, "Column headings")
    for r in range(h + 1, len(T[SH])):
        if not row_nonempty(SH, r):
            continue
        first = key(tx(SH, r, 1)) or key(tx(SH, r, 0))
        if first.startswith("total"):
            use(SH, r, "reported_summaries.csv (report total)")
            continue
        dn = tx(SH, r, 3)
        if not dn:
            use(SH, r, "Unmapped: no donor")
            continue
        use(SH, r, "opu_sessions.csv + ivf_lab_batches.csv")
        d_ = to_date(SH, r, 1)
        farm = farm_id(tx(SH, r, 5), f"{SH} row {r + 1}")
        s = lab_session(farm, d_, dn, SH, r)
        put(s, "technician", tx(SH, r, 2), SH)
        put(s, "donor_breed", tx(SH, r, 4), SH)
        put(s, "semen_type", tx(SH, r, 6), SH)
        put(s, "a_grade_embryos", num(SH, r, 7), SH)
        if T[SH][r][8:9] and (T[SH][r][8] or "").strip() == "#VALUE!":
            fix("ivf_lab_batches", f"{SH} row {r + 1}", "cleavage_rate", "#VALUE!", "", "Spreadsheet formula error; left blank")
        for f, c in [("embryos_day6", 9), ("embryos_day7", 10), ("embryos_day8", 11), ("embryos_discarded", 12), ("embryos_preserved", 13)]:
            put(s, f, num(SH, r, c), SH)

SH = "Easter Dairy 2 OPU"
h = find_header(SH, ["date", "opu tech", "dame tagid"])
use(SH, h, "Column headings")
for r in range(h + 1, len(T[SH])):
    if not row_nonempty(SH, r):
        continue
    if key(tx(SH, r, 1)).startswith("total"):
        use(SH, r, "reported_summaries.csv (report total)")
        continue
    use(SH, r, "opu_sessions.csv + ivf_lab_batches.csv")
    d_ = to_date(SH, r, 1)
    farm = farm_id(tx(SH, r, 5), f"{SH} row {r + 1}")
    s = lab_session(farm, d_, tx(SH, r, 3), SH, r)
    for f, c in [("technician", 2), ("donor_breed", 4), ("sire_name", 6)]:
        put(s, f, tx(SH, r, c), SH)
    for f, c in [("oocytes_retrieved", 7), ("cleaved", 8), ("cleavage_rate", 9), ("embryos_day6", 10), ("embryos_day7", 11),
                 ("embryos_day8", 12), ("embryos_discarded", 13), ("embryos_preserved", 14),
                 ("embryos_discarded_second_column", 15), ("total_embryos", 16)]:
        put(s, f, num(SH, r, c), SH)

seq = collections.Counter()
for (farm, d_, dk), s in sorted(lab_rows.items(), key=lambda kv: (kv[0][0] or "", kv[0][1] or "", min(x[1] for x in kv[1]["rows"]))):
    seq[(farm, d_)] += 1
    sid = f"OPU-{farm}-{(d_ or 'NODATE').replace('-', '')}-{seq[(farm, d_)]:02d}"
    f = {k: v[0] for k, v in s["fields"].items()}
    if f.get("cleavage_rate") is not None and not (0 <= f["cleavage_rate"] <= 1):
        fix("ivf_lab_batches", sid.replace("OPU-", "IVF-", 1), "cleavage_rate", f["cleavage_rate"], "",
            f"Cleavage rate above 100% as written ({f['cleavage_rate']}); left blank, counts kept")
        f["cleavage_rate"] = None
    tags = [p.strip() for p in s["donor_tags_as_recorded"].split("+")]
    for sh_, r_ in s["rows"]:
        src("opu_sessions", sid, sh_, r_)
    opu_sessions.append({"opu_session_id": sid, "opu_date": d_, "farm_id": farm,
                         "donor_tags_as_recorded": s["donor_tags_as_recorded"], "donor_count": len(tags),
                         "record_basis": "Laboratory OPU report", "technician": f.get("technician"), "transfers": None,
                         "lab_session_number": f.get("lab_session_number"), "oocytes_retrieved": f.get("oocytes_retrieved")})
    for tg in tags:
        d = donor(tg, farm)
        d_breed = breed(f.get("donor_breed"), "donors", d["donor_id"], "breed")
        if d_breed:
            d["breeds"][d_breed] += 1
        seen(d, d_)
        opu_session_donors.append({"opu_session_id": sid, "donor_id": d["donor_id"], "donor_tag": tg})
    sname = f.get("sire_name")
    if sname:
        sr = sire(sname)
        seen(sr, d_)
        if f.get("sire_breed"):
            sr["breeds"][breed(f["sire_breed"], "sires", sr["sire_id"], "breed")] += 1
    ivf_batches.append({
        "ivf_batch_id": sid.replace("OPU-", "IVF-", 1), "opu_session_id": sid, "batch_date": d_, "farm_id": farm,
        "donor_tags_as_recorded": s["donor_tags_as_recorded"], "sire_id": sire(sname)["sire_id"] if sname else None,
        "sire_name": sname, "semen_type": semen(f.get("semen_type")), "embryologist_code": f.get("embryologist_code"),
        "oocytes_retrieved": f.get("oocytes_retrieved"), "oocytes_in_maturation": f.get("oocytes_in_maturation"),
        "oocytes_in_culture": f.get("oocytes_in_culture"), "cleaved": f.get("cleaved"), "cleavage_rate": f.get("cleavage_rate"),
        "embryos_day6": f.get("embryos_day6"), "embryos_day7": f.get("embryos_day7"), "embryos_day8": f.get("embryos_day8"),
        "embryos_unlabelled_column": f.get("embryos_unlabelled_column"), "embryos_discarded": f.get("embryos_discarded"),
        "embryos_discarded_second_column": f.get("embryos_discarded_second_column"),
        "embryos_preserved": f.get("embryos_preserved"), "total_embryos": f.get("total_embryos"),
        "a_grade_embryos": f.get("a_grade_embryos"),
        "unlabelled_value_column_h": f.get("unlabelled_value_column_h"),
    })

# ================================================================= Client pregnancy reports
report_lines, summaries = [], []


def summary(report, client, report_date, section, measure, group, value, value_text=None, note=None, sheet=None, r=None):
    sid = f"SUM-{len(summaries) + 1:04d}"
    summaries.append({"summary_id": sid, "report": report, "client_id": client, "report_date": report_date, "section": section,
                      "measure": measure, "group": group, "value": value, "value_as_written": value_text, "note": note})
    if sheet is not None:
        src("reported_summaries", sid, sheet, r)


REPORTS = {
    # sheet: (report title, client id, column map, date order)
    "Dawood": ("Mr. Dawood confirmed IVF pregnancy report", "CL-DAWOOD",
               {"recipient": "recipient id", "pc1_date": "1 pc date", "pc1": "result", "pc2_date": "2nd pc date", "pc2": ("result", 1),
                "donor": "donor", "sire": "sire", "dip": "dip", "calving": "expected calving"}),
    "Dawood- Pregnancy Record": ("Mr. Dawood pregnancy record", "CL-DAWOOD",
                                 {"et_date": "et date", "recipient": "recipient id", "pc1": "1st pc result", "donor": "donor", "sire": "sire", "dip": "dip"}),
    "Waqas Palari Report": ("Palari Cattle confirmed IVF pregnancy report", "CL-PALARI",
                            {"et_date": "et date", "donor": "dam", "sire": "sire", "recipient": "recipient tagid", "pc1": "first pc",
                             "pc2": "second pc", "calving": "expected calving", "client": "client"}),
    "Hamza Saeed Report": ("Hamza Saeed confirmed IVF pregnancy report", "CL-HAMZA",
                           {"et_date": "et date", "donor": "dam", "sire": "sire", "recipient": "recipient tagid", "pc1": "first pc",
                            "pc2": "second pc", "calving": "expected calving"}),
    "AQ 7.6.26": ("AQ Cattle confirmed IVF pregnancy report", "CL-AQ",
                  {"et_date": "et date", "recipient": "recipient id", "pc1": "1st pc result", "pc2": "2nd pc result", "donor": "donor",
                   "donor_breed": "donor breed", "sire": "sire name", "dip": "dip", "calving": "expected calving", "notes": "notes"}),
    "EasternET": ("Eastern Dairies ET pregnancy report", "CL-EASTERN",
                  {"et_date": "et date", "recipient": "recipient id", "pc1": "1st pc result", "donor": "donor", "sire": "sire name", "dip": "dip"}),
    "Nishat ET": ("Nishat ET pregnancy report", "CL-NISHAT",
                  {"et_date": "et date", "recipient": "recipient id", "pc1": "1st pc result", "donor": "donor", "sire": "sire name", "dip": "dip"}),
    "GhaniET": ("Ghani Dairies ET pregnancy report", "CL-GHANI",
                {"et_date": "et date", "recipient": "recipient id", "pc1": "1st pc result", "donor": "donor", "sire": "sire name", "dip": "dip"}),
}
donor_code_alias = collections.defaultdict(set)  # register donor code -> lab tag text seen on the same transfer
deferred_lines = []  # order lines found inside report sheets; added once the orders exist
for SH, (title, cid, cmap) in REPORTS.items():
    h = find_header(SH, [cmap["recipient"] if isinstance(cmap["recipient"], str) else cmap["recipient"][0], cmap["pc1"] if isinstance(cmap["pc1"], str) else "result"])
    prepared_on = prepared(SH, "Prepared On")
    mark_layout(SH, h)
    use(SH, h, "Column headings")
    cols = {}
    for f, needle in cmap.items():
        if isinstance(needle, tuple):
            first = col_of(SH, h, needle[0])
            cols[f] = col_of(SH, h, needle[0], after=first)
        else:
            cols[f] = col_of(SH, h, needle)
    trailer = None   # after "Notes" / "Summary" / "Current Status": a pairing-status table, not transfers
    for r in range(h + 1, len(T[SH])):
        if not row_nonempty(SH, r):
            continue
        cells = [key(tx(SH, r, c)) for c in range(len(T[SH][r]))]
        filled = [c for c in cells if c]
        if len(filled) <= 2 and filled[0].rstrip(":") in ("notes", "summary", "current status"):
            trailer = trailer or {}
            use(SH, r, "Report notes and section headings")
            continue
        if any(c and c.startswith("total") for c in cells):
            use(SH, r, "reported_summaries.csv (report total)")
            summary(title, cid, prepared_on, "Pairing status total" if trailer is not None else "Report total row", "Totals as written",
                    None, None, " | ".join(tx(SH, r, c) for c in range(len(T[SH][r])) if tx(SH, r, c)), sheet=SH, r=r)
            continue
        if trailer is not None:
            if "sire" in cells and "dam" in cells:
                trailer = {c_: i for i, c_ in enumerate(cells) if c_}
                use(SH, r, "Column headings (pairing status)")
                continue
            if not trailer or len(filled) < 3:
                use(SH, r, "Report notes and section headings")
                continue
            tc = lambda *names: next((tx(SH, r, trailer[n]) for n in names if n in trailer), None)  # noqa: E731
            tn = lambda *names: next((num(SH, r, trailer[n]) for n in names if n in trailer), None)  # noqa: E731
            use(SH, r, "client_order_lines.csv (pairing status in report)")
            deferred_lines.append((cid, SH, r, dict(
                line_type="Pairing status (from the client's report)", line_number=tn("s no:", "s no"),
                dam_recorded=tc("dam"), sire_recorded=tc("sire"), quantity=tn("units", "required"),
                status_recorded=tc("status"), pregnancies_reported=tn("pregnant"), replacements_reported=tn("replacement"),
                aborted_reported=tn("aborted"), pending_reported=tn("pending"))))
            continue
        g = lambda f: tx(SH, r, cols[f]) if cols.get(f) is not None else None  # noqa: E731
        tag = g("recipient")
        if not tag:
            if any(c == "pending" for c in cells):
                use(SH, r, "client_order_lines.csv (pending, no transfer yet)")
                deferred_lines.append((cid, SH, r, dict(
                    line_type="Pending pairing (listed in the client's report, not yet transferred)", line_number=num(SH, r, 0),
                    dam_recorded=g("donor"), sire_recorded=g("sire"), quantity=1, status_recorded="Pending",
                    client_on_line=g("client"))))
            else:
                use(SH, r, "Unmapped: no recipient tag")
            continue
        lid = f"RPT-{slug(cid)[3:]}-{len([x for x in report_lines if x['client_id'] == cid]) + 1:03d}"
        use(SH, r, "client_pregnancy_reports.csv")
        src("client_pregnancy_reports", lid, SH, r)
        et_date = to_date(SH, r, cols["et_date"], dataset="client_pregnancy_reports", record_id=lid, field="et_date") if cols.get("et_date") is not None else None
        pc1, pc2 = g("pc1"), g("pc2")
        cal_raw = g("calving")
        cal = to_date(SH, r, cols["calving"]) if cols.get("calving") is not None else None
        loss = cal_raw if cal_raw and "abort" in key(cal_raw) else None
        # The Palari report's Client column holds Palari's own buyers' codes (WP, NM, AH, JA, Replacement): kept as written.
        row_client = client_id(g("client"), f"{SH} row {r + 1}", quiet=True) if cols.get("client") is not None else None
        tr, why = match_transfer(et_date, tag, client=row_client or cid)
        donor_rec = g("donor")
        diffs = []
        if tr:
            s1, _ = pregnancy(pc1)
            if pc1 and s1 != tr["pregnancy_status"]:
                diffs.append(f"PC1 report {pc1} vs register {tr['pc1_result_recorded'] or 'blank'}")
            if pc2:
                s2, k2 = pregnancy(pc2)
                reg2 = tr["pc2_status"] or tr["pc2_result_recorded"]
                if (k2 == "check" and s2 != tr["pc2_status"]) or (k2 != "check" and key(pc2) != key(tr["pc2_result_recorded"])):
                    diffs.append(f"PC2 report {pc2} vs register {reg2 or 'blank'}")
            if loss and not tr["pregnancy_loss"]:
                diffs.append("Report records an abortion; register does not")
            if donor_rec and tr["donor_tag"] and key(donor_rec) != key(tr["donor_tag"]):
                diffs.append(f"Donor report {donor_rec} vs register {tr['donor_tag']}")
                if "+" in donor_rec or donor_rec.isdigit():
                    donor_code_alias[tr["donor_tag"]].add(donor_rec)
            for d_ in diffs:
                conflict("Client report vs transfer register", f"{lid} / {tr['transfer_id']}", d_, "", "Both kept as recorded")
        st1, k1 = pregnancy(pc1)
        st2, k2 = pregnancy(pc2) if pc2 else (None, None)
        report_lines.append({
            "report_line_id": lid, "report": title, "client_id": cid, "report_date": prepared_on, "line_number": num(SH, r, 0),
            "et_date": et_date, "recipient_tag": tag, "donor_recorded": donor_rec, "donor_breed_recorded": g("donor_breed"),
            "sire_recorded": g("sire"), "client_on_line": g("client"),
            "pc1_date": to_date(SH, r, cols["pc1_date"]) if cols.get("pc1_date") is not None else None,
            "pc1_result_recorded": pc1, "pc1_status": st1 if k1 in ("check", "missing", "recheck", "unrecognised") else None,
            "pc2_date": to_date(SH, r, cols["pc2_date"]) if cols.get("pc2_date") is not None else None,
            "pc2_result_recorded": pc2, "pc2_status": st2 if k2 == "check" else None,
            "pregnancy_loss_recorded": loss or (pc2 if k2 == "loss" else None),
            "calving_outcome_recorded": pc2 if k2 in ("calving", "stillbirth") else None,
            "days_in_pregnancy": num(SH, r, cols["dip"]) if cols.get("dip") is not None else None,
            "expected_calving_date": cal, "notes": g("notes"),
            "transfer_id": tr["transfer_id"] if tr else None,
            "matches_transfer_record": ("Yes" if not diffs else "Differs") if tr else "No transfer found",
            "differences": "; ".join(diffs) or (why if not tr else None),
        })

# Waleed: Recipient | Donor | Sire | DIM (actually the ET date, m/d/y) | negative days | DIP
SH = "Waleed"
h = find_header(SH, ["recipient id", "donor id", "sire id"])
mark_layout(SH, h)
use(SH, h, "Column headings")
for r in range(h + 1, len(T[SH])):
    if not row_nonempty(SH, r):
        continue
    tag = tx(SH, r, 1)
    lid = f"RPT-WALEED-{len([x for x in report_lines if x['client_id'] == 'CL-WALEED']) + 1:03d}"
    use(SH, r, "client_pregnancy_reports.csv")
    src("client_pregnancy_reports", lid, SH, r)
    d_ = to_date(SH, r, 4, order="mdy", dataset="client_pregnancy_reports", record_id=lid, field="et_date")
    tr, why = match_transfer(d_, tag, client="CL-WALEED")
    report_lines.append({"report_line_id": lid, "report": "Waleed ET summary", "client_id": "CL-WALEED", "report_date": None,
                         "line_number": None, "et_date": d_, "recipient_tag": tag, "donor_recorded": tx(SH, r, 2),
                         "donor_breed_recorded": None, "sire_recorded": tx(SH, r, 3), "client_on_line": None, "pc1_date": None,
                         "pc1_result_recorded": None, "pc1_status": None, "pc2_date": None, "pc2_result_recorded": None, "pc2_status": None,
                         "pregnancy_loss_recorded": None, "calving_outcome_recorded": None, "days_in_pregnancy": num(SH, r, 6),
                         "expected_calving_date": None,
                         "notes": "Listed as a pregnancy (days in pregnancy recorded); the column headed 'DIM' holds the ET date",
                         "transfer_id": tr["transfer_id"] if tr else None,
                         "matches_transfer_record": "Yes" if tr else "No transfer found", "differences": None if tr else why})

# ================================================================= Client orders
orders, order_lines = [], []
SH = "Summary"
h = find_header(SH, ["client", "required", "pd1"])
mark_layout(SH, h, "Report title")
use(SH, h, "Column headings")
for r in range(h + 1, len(T[SH])):
    if not row_nonempty(SH, r):
        continue
    name = tx(SH, r, 1)
    label = tx(SH, r, 2)
    if name and num(SH, r, 2) is not None:
        cid = client_id(name, f"Summary row {r + 1}")
        oid = f"ORD-{slug(cid or name)[3:] if cid else slug(name)}"
        use(SH, r, "client_orders.csv")
        src("client_orders", oid, SH, r)
        orders.append({"order_id": oid, "client_id": cid, "client_name_recorded": name, "summary_line": num(SH, r, 0),
                       "pregnancies_required": num(SH, r, 2), "first_pd_reported": num(SH, r, 3), "second_pd_reported": num(SH, r, 4),
                       "remaining_reported": num(SH, r, 5), "status_notes": tx(SH, r, 6), "order_terms_recorded": None})
    elif label and "total" in key(label) or (tx(SH, r, 2) and not name):
        use(SH, r, "reported_summaries.csv (client order totals)")
        summary("Client-wise distribution (Summary sheet)", None, None, "Order totals", tx(SH, r, 2), None, None,
                " | ".join(tx(SH, r, c) for c in range(2, 7) if tx(SH, r, c)), sheet=SH, r=r)
    elif tx(SH, r, 0) and not name:
        use(SH, r, "Layout: empty numbered line")
    # Side block "Breakdown of IVF Pregnancies" (columns 8-9)
    if tx(SH, r, 8) and tx(SH, r, 9):
        summary("Breakdown of IVF pregnancies (Summary sheet)", None, None, "IVF pregnancies", tx(SH, r, 8), None,
                num(SH, r, 9), tx(SH, r, 9), sheet=SH, r=r)
        consumed[SH].setdefault(r + 1, "reported_summaries.csv")
for r in range(h):
    if tx(SH, r, 8) and tx(SH, r, 9):
        summary("Breakdown of IVF pregnancies (Summary sheet)", None, None, "IVF pregnancies", tx(SH, r, 8), None,
                num(SH, r, 9), tx(SH, r, 9), sheet=SH, r=r)
order_by_client = {o["client_id"]: o for o in orders if o["client_id"]}

ORDER_SHEETS = {"Hamza Saeed": "CL-HAMZA", "AK Breeder": "CL-AK", "Sheikh Wali": "CL-WALI", "Zayyan cattle": "CL-ZAYYAN",
                "Umar co Muzammil YT": "CL-MUZAMMIL", "Ibtesam": "CL-IBTESAM", "Sarosh": "CL-SAROSH", "Ahmed Masood": "CL-AHMED-MASOOD",
                "Haroon Ishaq": "CL-HAROON", "Muhammad Arsalan": "CL-ARSALAN", "Ghulam Mohyuddin": "CL-GHULAM", "Ali Nasir": "CL-ALI-NASIR",
                "Dammam Cattle": "CL-DAMMAM"}


def order_for(cid, sheet):
    if cid not in order_by_client:
        oid = f"ORD-{slug(cid)[3:]}"
        o = {"order_id": oid, "client_id": cid, "client_name_recorded": None, "summary_line": None, "pregnancies_required": None,
             "first_pd_reported": None, "second_pd_reported": None, "remaining_reported": None,
             "status_notes": f"Not listed on the Summary sheet; order lines from sheet '{sheet}'", "order_terms_recorded": None}
        orders.append(o)
        order_by_client[cid] = o
    return order_by_client[cid]


def add_line(o, sheet, r, **kw):
    lid = f"{o['order_id']}-L{len([x for x in order_lines if x['order_id'] == o['order_id']]) + 1:03d}"
    src("client_order_lines", lid, sheet, r)
    base = {"order_line_id": lid, "order_id": o["order_id"], "client_id": o["client_id"], "line_type": None, "line_number": None,
            "dam_recorded": None, "sire_recorded": None, "semen_type": None, "quantity": None, "status_recorded": None,
            "pregnancies_reported": None, "replacements_reported": None, "aborted_reported": None, "pending_reported": None,
            "embryos_in_stock": None, "et_date": None, "recipient_tag": None, "days_in_pregnancy": None, "client_on_line": None,
            "transfer_id": None, "notes": None}
    base.update(kw)
    order_lines.append(base)


for SH, cid in ORDER_SHEETS.items():
    o = order_for(cid, SH)
    h = find_header(SH, ["s no", "dam", "sire"])
    off = col_of(SH, h, "s no")
    terms = []
    for r in range(h):
        if row_nonempty(SH, r):
            text = " | ".join(tx(SH, r, c) for c in range(len(T[SH][r])) if tx(SH, r, c))
            terms.append(text)
            use(SH, r, "client_orders.csv (order terms)")
    o["order_terms_recorded"] = "; ".join(terms) or None
    use(SH, h, "Column headings")
    hdrs = {key(tx(SH, h, c)): c for c in range(len(T[SH][h])) if tx(SH, h, c)}
    c_et = hdrs.get("et date")
    c_dip = hdrs.get("dip")
    c_rec = next((c for k_, c in hdrs.items() if k_.startswith("recipient")), None)
    for r in range(h + 1, len(T[SH])):
        if not row_nonempty(SH, r):
            continue
        dam, sir = tx(SH, r, off + 1), tx(SH, r, off + 2)
        if not (dam or sir):
            extra = " | ".join(tx(SH, r, c) for c in range(len(T[SH][r])) if tx(SH, r, c))
            o["order_terms_recorded"] = "; ".join(filter(None, [o["order_terms_recorded"], extra]))
            use(SH, r, "client_orders.csv (order notes)")
            continue
        use(SH, r, "client_order_lines.csv")
        et_d = to_date(SH, r, c_et) if c_et is not None else None
        tag = tx(SH, r, c_rec) if c_rec is not None else None
        tr, why = (match_transfer(et_d, tag, client=cid) if tag else (None, None))
        status = tx(SH, r, off + 3)
        add_line(o, SH, r, line_type="Ordered pregnancy (one line per pregnancy)", line_number=num(SH, r, off),
                 dam_recorded=dam, sire_recorded=sir, quantity=1, status_recorded=status, et_date=et_d, recipient_tag=tag,
                 days_in_pregnancy=num(SH, r, c_dip) if c_dip is not None else None,
                 transfer_id=tr["transfer_id"] if tr else None,
                 notes=("Status column holds a number; meaning not stated" if status and status.isdigit() else None)
                 or (f"No transfer found: {why}" if tag and not tr else None))
    # Dammam's received-IDs column (left of the table) and arrangement block
    if SH == "Dammam Cattle":
        for r in range(h + 1, len(T[SH])):
            if tx(SH, r, 0) and (r + 1) not in consumed[SH]:
                use(SH, r, "client_orders.csv (order notes)")
        rec_ids = [tx(SH, r, 0) for r in range(h + 1, len(T[SH])) if tx(SH, r, 0)]
        if rec_ids:
            o["order_terms_recorded"] += "; Received IDs: " + ", ".join(rec_ids)

# Pairing plans with quantities
for SH, cid, needles, cmap in [
    ("Sardar Fahad ET", "CL-SARDAR-FAHAD", ["dam", "sire", "units"], {"dam": "dam", "sire": "sire", "qty": "units", "preg": "pregnant", "stock": "embryos in stock", "notes": "notes"}),
    ("Fahad", "CL-SARDAR-FAHAD", ["dam", "sire", "type"], {"dam": "dam", "sire": "sire", "semen": "type"}),
    ("SFQ", "CL-SARDAR-FAHAD", ["donor", "sire", "required"], {"dam": "donor", "sire": "sire", "qty": "required", "status": "status"}),
]:
    o = order_for(cid, SH)
    h = find_header(SH, needles)
    if SH == "Sardar Fahad ET":
        title = "Sardar Fahad IVF pregnancy report"
        pon = prepared(SH, "Prepared On")
        for r in range(h):
            if not row_nonempty(SH, r):
                continue
            cells = [tx(SH, r, c) for c in range(len(T[SH][r])) if tx(SH, r, c)]
            if len(cells) >= 2 and key(cells[0]) not in ("prepared for", "prepared on", "prepared by"):
                summary(title, cid, pon, "Summary", cells[0], None, num(SH, r, [c for c in range(len(T[SH][r])) if tx(SH, r, c)][-1]),
                        cells[-1], sheet=SH, r=r)
                use(SH, r, "reported_summaries.csv")
            else:
                use(SH, r, "Report title, prepared-for/on and description")
    else:
        mark_layout(SH, h, "Order sheet title")
    use(SH, h, "Column headings")
    cols = {f: col_of(SH, h, n) for f, n in cmap.items()}
    qty_col = cols.get("qty") if cols.get("qty") is not None else (cols["semen"] + 1 if cols.get("semen") is not None else None)
    for r in range(h + 1, len(T[SH])):
        if not row_nonempty(SH, r):
            continue
        dam, sir = tx(SH, r, cols["dam"]), tx(SH, r, cols["sire"])
        if key(dam).startswith("total") or key(tx(SH, r, 0)).startswith("total"):
            use(SH, r, "reported_summaries.csv (report total)")
            summary(f"{SH} pairing plan", cid, None, "Total row", "Totals as written", None, None,
                    " | ".join(tx(SH, r, c) for c in range(len(T[SH][r])) if tx(SH, r, c)), sheet=SH, r=r)
            continue
        if not (dam and sir):
            use(SH, r, "client_orders.csv (order notes)")
            o["order_terms_recorded"] = "; ".join(filter(None, [o["order_terms_recorded"],
                                                                f"{SH}: " + " | ".join(tx(SH, r, c) for c in range(len(T[SH][r])) if tx(SH, r, c))]))
            continue
        use(SH, r, "client_order_lines.csv")
        add_line(o, SH, r, line_type=f"Pairing with quantity ({SH})", dam_recorded=dam, sire_recorded=sir,
                 semen_type=semen(tx(SH, r, cols["semen"])) if cols.get("semen") is not None else None,
                 quantity=num(SH, r, qty_col) if qty_col is not None else None,
                 status_recorded=tx(SH, r, cols["status"]) if cols.get("status") is not None else None,
                 pregnancies_reported=num(SH, r, cols["preg"]) if cols.get("preg") is not None else None,
                 embryos_in_stock=num(SH, r, cols["stock"]) if cols.get("stock") is not None else None,
                 notes=tx(SH, r, cols["notes"]) if cols.get("notes") is not None else None)

# Pending pairings and pairing-status tables found inside the client reports
for cid, sheet_, r_, kw in deferred_lines:
    add_line(order_for(cid, sheet_), sheet_, r_, **kw)

# Sheet28: Sardar Fahad pairing plan (columns 18-23), with an "AI" section
SH = "Sheet28"
o = order_for("CL-SARDAR-FAHAD", SH)
section = "IVF"
for r in range(len(T[SH])):
    if not row_nonempty(SH, r):
        continue
    dam, sir = tx(SH, r, 18), tx(SH, r, 19)
    if dam and key(dam) == "ai" and not sir:
        section = "Artificial insemination"
        use(SH, r, "Section heading (AI pairings follow)")
        continue
    if not (dam and sir):
        use(SH, r, "Unmapped: no dam or sire")
        continue
    use(SH, r, "client_order_lines.csv")
    add_line(o, SH, r, line_type=f"Pairing with quantity (Sheet28, {section})", dam_recorded=dam, sire_recorded=sir,
             semen_type=semen(tx(SH, r, 20)), quantity=num(SH, r, 21),
             notes=f"Second count column reads {tx(SH, r, 23)}" if tx(SH, r, 23) and tx(SH, r, 23) != tx(SH, r, 21) else None)

# ================================================================= Artificial insemination
# AI Data has four layouts under one header row (see WORKBOOK_COVERAGE.md):
#   A  rows that follow the header: two treatments, a follicle check (date, DF status, size,
#      treatment), technician, pregnancy-check date, status;
#   B  timed-AI rows: every column is a date followed by a treatment, ending in the AI time and "AI";
#      the technician is under "Additional Notes";
#   C  the April 2026 group: AI given with the GnRH+AI step, sire under "Tech", technician under
#      "Preg Check Date";
#   D  the May 2026 group: as C, but the technician is under "Tech", the check date under "Preg Check
#      Date", a note of side, follicle size and sire under "Status" ("Inseminated LDF 10mm 706"), and
#      the result under "Body Weight (Kg)".
ai, ai_steps = [], []
SH = "AI Data"
use(SH, 0, "Column headings")
PROCEDURE_NOTE = re.compile(r"ins+eminated\s+([lr]df)\s+([\d.]+)\s*mm\s+(.+)", re.I)


def is_dateish(sheet, r, c):
    v = va(sheet, r, c)
    if isinstance(v, tuple) and v[0] == "date":
        return True
    t = tx(sheet, r, c)
    return bool(t and re.match(r"\d{1,2}/\d{1,2}/\d{2,4}", t))


def date_time(sheet, r, c):
    v = va(sheet, r, c)
    if isinstance(v, tuple) and v[0] == "date":
        iso = v[1]
        hhmm = iso[11:16] if len(iso) > 10 else None
        return iso[:10], (hhmm if hhmm and hhmm != "00:00" else None)
    t = tx(sheet, r, c)
    m = re.match(r"(\d{1,2}/\d{1,2}/\d{2,4})(?:\s+(\d{1,2}:\d{2}))?", t or "")
    return (parse_text_date(m.group(1), "mdy"), m.group(2)) if m else (None, None)


for r in range(1, len(T[SH])):
    if not row_nonempty(SH, r):
        continue
    aid = f"AI-{len(ai) + 1:03d}"
    use(SH, r, "ai_records.csv + ai_treatments.csv")
    src("ai_records", aid, SH, r)
    if is_dateish(SH, r, 8) and is_dateish(SH, r, 10) and key(tx(SH, r, 11)) == "ai":
        layout, pairs = "B", [(2, 3), (4, 5), (6, 7), (8, 9)]
        ai_date, ai_time = date_time(SH, r, 10)
        tech, sire_rec, check_date = tx(SH, r, 14), None, None
        notes_extra = None
        fix("ai_records", aid, "technician", f"(Additional Notes) {tech}" if tech else "", tech or "",
            "Timed-AI row: the AI time is in the Tech column and the technician under Additional Notes")
    elif is_dateish(SH, r, 8) and "ai" in key(tx(SH, r, 9)).replace("gnrh", ""):
        pairs = [(2, 3), (4, 5), (6, 7), (8, 9)]
        ai_date, ai_time = date_time(SH, r, 8)
        notes_extra = tx(SH, r, 14)
        procedure = PROCEDURE_NOTE.fullmatch(tx(SH, r, 12) or "")
        if procedure:
            layout = "D"
            sire_rec, tech = procedure.group(3), tx(SH, r, 10)
            check_date = to_date(SH, r, 11, dataset="ai_records", record_id=aid, field="pregnancy_check_date")
            fix("ai_records", aid, "sire_recorded", f"(Status) {tx(SH, r, 12)}", sire_rec,
                "May 2026 group: side, follicle size and sire are written under Status")
        else:
            layout = "C"
            sire_rec, tech, check_date = tx(SH, r, 10), tx(SH, r, 11), None
            if sire_rec:
                fix("ai_records", aid, "sire_recorded", f"(Tech) {sire_rec}", sire_rec,
                    "April 2026 group: the sire is under Tech and the technician under Preg Check Date")
    else:
        layout, pairs = "A", [(2, 3), (4, 5)]
        trt = tx(SH, r, 9)
        gives_ai = (trt and "ai" in key(trt).replace("gnrh", "")) or key(tx(SH, r, 12)).startswith("inseminated")
        ai_date, ai_time = (date_time(SH, r, 6) if gives_ai else (None, None))
        tech, sire_rec = tx(SH, r, 10), None
        check_date = to_date(SH, r, 11, dataset="ai_records", record_id=aid, field="pregnancy_check_date")
        notes_extra = tx(SH, r, 14)
    steps_out = []
    for dc, tc in pairs:
        d_, hm = date_time(SH, r, dc)
        trt_ = tx(SH, r, tc)
        if d_ or trt_:
            steps_out.append((d_, hm, trt_))
    if layout == "A" and tx(SH, r, 9):
        steps_out.append((date_time(SH, r, 6)[0], date_time(SH, r, 6)[1], tx(SH, r, 9)))
    if layout == "B":
        steps_out.append((ai_date, ai_time, tx(SH, r, 11)))
    for n, (d_, hm, trt_) in enumerate(steps_out, 1):
        ai_steps.append({"ai_treatment_id": f"{aid}-T{n}", "ai_record_id": aid, "animal_tag": tx(SH, r, 1), "step": n,
                         "treatment_date": d_, "treatment_time": hm, "treatment": trt_})
    status_raw = tx(SH, r, 12)
    follicle_status = tx(SH, r, 7) if layout == "A" else None
    follicle_size = num(SH, r, 8) if layout == "A" else None
    weight = num(SH, r, 13)
    if layout == "D":
        size = float(procedure.group(2))
        follicle_status, follicle_size = procedure.group(1).upper(), int(size) if size.is_integer() else size
        fix("ai_records", aid, "follicle_size_mm", f"(Status) {status_raw}", follicle_size,
            "May 2026 group: side, follicle size and sire are written under Status")
        notes_extra = "; ".join(filter(None, [notes_extra, f"Status column reads: {status_raw}"]))
        status_raw, weight = tx(SH, r, 13), None
        fix("ai_records", aid, "pregnancy_result_recorded", f"(Body Weight) {status_raw}", status_raw,
            "May 2026 group: the result is written under Body Weight (Kg)")
    st, kind = pregnancy(status_raw)
    ai.append({"ai_record_id": aid, "client_id": None, "animal_tag": tx(SH, r, 1),
               "protocol_start_date": steps_out[0][0] if steps_out else None,
               "follicle_check_date": date_time(SH, r, 6)[0] if layout == "A" else None,
               "follicle_status_recorded": follicle_status,
               "follicle_size_mm": follicle_size,
               "inseminated": "Yes" if ai_date else None, "insemination_date": ai_date, "insemination_time": ai_time,
               "sire_recorded": sire_rec, "technician": tech, "pregnancy_check_date": check_date,
               "pregnancy_result_recorded": status_raw, "pregnancy_status": st, "body_weight_kg": weight,
               "days_in_calf_recorded": num(SH, r, 15), "days_in_pregnancy_months": num(SH, r, 16), "days_in_pregnancy": None,
               "notes": notes_extra or None})
SH = "Omar Riaz"
h = find_header(SH, ["dam id", "sire id", "ai date"])
mark_layout(SH, h, "Client heading")
use(SH, h, "Column headings")
for r in range(h + 1, len(T[SH])):
    if not row_nonempty(SH, r):
        continue
    st, _ = pregnancy(tx(SH, r, 3))
    same = [a for a in ai if a["animal_tag"] == tx(SH, r, 0) and a["insemination_date"] == to_date(SH, r, 2)]
    if len(same) == 1:
        # A client's view of an insemination AI Data already holds: linked to it, not counted again (FR4.36).
        rec, sire = same[0], tx(SH, r, 1)
        use(SH, r, "ai_records.csv (same insemination as an AI Data row)")
        src("ai_records", rec["ai_record_id"], SH, r)
        rec["client_id"], rec["days_in_pregnancy"] = "CL-OMAR-RIAZ", num(SH, r, 4)
        if not rec["sire_recorded"]:
            rec["sire_recorded"] = sire
            fix("ai_records", rec["ai_record_id"], "sire_recorded", f"(Omar Riaz) {sire}", sire,
                "The sire is written only on the client's sheet")
        elif sire not in rec["sire_recorded"]:
            conflict("Insemination sire: client sheet vs AI Data", rec["ai_record_id"], rec["sire_recorded"], sire, "AI Data kept")
        if st != rec["pregnancy_status"]:
            conflict("Insemination result: client sheet vs AI Data", rec["ai_record_id"], rec["pregnancy_status"], st, "AI Data kept")
        rec["notes"] = "; ".join(filter(None, [rec["notes"], f"Client sheet Omar Riaz: sire {sire}, {tx(SH, r, 3)}, DIP {tx(SH, r, 4)}"]))
        continue
    aid = f"AI-{len(ai) + 1:03d}"
    use(SH, r, "ai_records.csv")
    src("ai_records", aid, SH, r)
    ai.append({"ai_record_id": aid, "client_id": "CL-OMAR-RIAZ", "animal_tag": tx(SH, r, 0), "protocol_start_date": None,
               "follicle_check_date": None, "follicle_status_recorded": None, "follicle_size_mm": None, "inseminated": "Yes",
               "insemination_date": to_date(SH, r, 2), "insemination_time": None, "sire_recorded": tx(SH, r, 1),
               "technician": None, "pregnancy_check_date": None, "pregnancy_result_recorded": tx(SH, r, 3), "pregnancy_status": st,
               "body_weight_kg": None, "days_in_calf_recorded": None, "days_in_pregnancy_months": None,
               "days_in_pregnancy": num(SH, r, 4), "notes": None})
client_seen["CL-OMAR-RIAZ"].add("Omar Riaz")

# ================================================================= Aggregate report sheets
SH = "Comparison"
h = find_header(SH, ["session"])
use(SH, h, "Column headings (ET sessions)")
sessions = [(c, tx(SH, h, c)) for c in range(1, len(T[SH][h])) if tx(SH, h, c)]
for r in range(h + 1, len(T[SH])):
    if not row_nonempty(SH, r):
        continue
    measure = tx(SH, r, 0) or "Protocol note"
    use(SH, r, "reported_summaries.csv")
    for c, sess in sessions:
        if tx(SH, r, c):
            summary("ET session comparison (Comparison sheet)", None, None, "ET sessions", measure, sess, num(SH, r, c), tx(SH, r, c),
                    note="Dates are written without a year" if key(measure) == "date" else None, sheet=SH, r=r)

SH = "Sheet31"
h = find_header(SH, ["donor breed", "sire", "transferred"])
mark_layout(SH, h, "Untitled")
use(SH, h, "Column headings")
for r in range(h + 1, len(T[SH])):
    if not row_nonempty(SH, r):
        continue
    use(SH, r, "reported_summaries.csv")
    grp = f"{tx(SH, r, 2)} x {tx(SH, r, 3)}"
    for c, m in [(4, "Transferred"), (5, "Pregnant"), (6, "Pregnancy rate")]:
        summary("Pregnancy rate by donor breed and sire (Sheet31)", None, None, "Donor breed x sire", m, grp, num(SH, r, c), tx(SH, r, c), sheet=SH, r=r)

for SH, title, cid in [("Report for Eastern Dairy", "Eastern Dairies OPU-IVF report (first)", "CL-EASTERN"),
                       ("Easter Dairy 2 OPU", "Eastern Dairies OPU-IVF report (second)", "CL-EASTERN"),
                       ("Ghani DairyIVF", "Ghani Dairies OPU-IVF report", "CL-GHANI"),
                       ("Matrix Dairy", "Matrix Dairies OPU-IVF report", "CL-MATRIX")]:
    pon = prepared(SH, "Prepared On")
    in_pairs = False
    for r in range(len(T[SH])):
        if not row_nonempty(SH, r) or (r + 1) in consumed[SH] and not consumed[SH][r + 1].startswith("Report title"):
            continue
        cells = [(c, tx(SH, r, c)) for c in range(len(T[SH][r])) if tx(SH, r, c)]
        texts = [t_ for _, t_ in cells]
        if texts and key(texts[0]) == "dam" and len(texts) >= 3:
            in_pairs = True
            use(SH, r, "Column headings (embryos by dam and sire)")
            continue
        if in_pairs and len(cells) >= 3 and num(SH, r, cells[-1][0]) is not None:
            summary(title, cid, pon, "Embryos by dam and sire", "Embryos", f"{texts[0]} x {texts[1]}", num(SH, r, cells[-1][0]), texts[-1], sheet=SH, r=r)
            use(SH, r, "reported_summaries.csv")
            continue
        if len(cells) >= 2 and num(SH, r, cells[-1][0]) is not None and key(texts[0]) not in ("prepared on",):
            label = texts[-2] if len(texts) >= 2 else texts[0]
            summary(title, cid, pon, "Report summary", label, None, num(SH, r, cells[-1][0]), texts[-1], sheet=SH, r=r)
            use(SH, r, "reported_summaries.csv")
            continue
        use(SH, r, "Report title, prepared-for/on and description")

# Lab report total rows (already marked) -> summaries
for SH, title, cid in [("Easter Dairy 2 OPU", "Eastern Dairies OPU-IVF report (second)", "CL-EASTERN"),
                       ("Ghani DairyIVF", "Ghani Dairies OPU-IVF report", "CL-GHANI"),
                       ("Matrix Dairy", "Matrix Dairies OPU-IVF report", "CL-MATRIX")]:
    for rn, how in list(consumed[SH].items()):
        if how == "reported_summaries.csv (report total)":
            r = rn - 1
            summary(title, cid, prepared(SH, "Prepared On"), "Report total row", "Totals as written", None, None,
                    " | ".join(tx(SH, r, c) for c in range(len(T[SH][r])) if tx(SH, r, c)), sheet=SH, r=r)

# ================================================================= Assemble animals


def first_last(rec):
    return rec["first_seen"], rec["last_seen"]


recipient_rows = []
for (farm, tag), rec in sorted(recipients.items(), key=lambda kv: (kv[0][0], kv[0][1])):
    n_et = sum(1 for t in transfers if t["recipient_id"] == rec["recipient_id"])
    n_cyc = sum(1 for c in cycles if c["recipient_id"] == rec["recipient_id"])
    recipient_rows.append({"recipient_id": rec["recipient_id"], "tag": tag, "farm_id": farm if farm != "UNKNOWN" else None,
                           "breed": most(rec["breeds"]), "cow_or_heifer": most(rec["cow_or_heifer"]),
                           "transfers_recorded": n_et, "treatment_cycles_recorded": n_cyc,
                           "first_record_date": rec["first_seen"], "last_record_date": rec["last_seen"],
                           "notes": "; ".join(sorted(rec["notes"])) or None})
    if len(rec["breeds"]) > 1:
        conflict("Recipient breed recorded differently", rec["recipient_id"], str(dict(rec["breeds"])), "", "Most frequent kept")

# A register donor code and a lab tag are treated as the same donor only when they pair one-to-one
# across every report line; any code or tag seen with more than one partner stays unresolved.
tag_codes = collections.defaultdict(set)
for code, labs in donor_code_alias.items():
    for lab in labs:
        tag_codes[lab].add(code)
for code, labs in donor_code_alias.items():
    did = f"DON-{slug(code)}"
    if did not in donors:
        continue
    if len(labs) == 1 and len(tag_codes[next(iter(labs))]) == 1:
        donors[did]["also_recorded_as"].update(labs)
    else:
        conflict("Donor code does not pair one-to-one with a lab tag", did, "; ".join(sorted(labs)),
                 "; ".join(sorted({c for lab in labs for c in tag_codes[lab]})), "Left unresolved")

donor_rows = []
for did, d in sorted(donors.items()):
    n_et = sum(1 for t in transfers if t["donor_id"] == did)
    n_opu = sum(1 for x in opu_session_donors if x["donor_id"] == did)
    if len(d["bw_epd"]) > 1:
        conflict("Donor birth-weight EPD recorded differently", did, str(dict(d["bw_epd"])), "", "Most frequent kept")
    donor_rows.append({"donor_id": did, "tag": d["tag"], "farm_id": d["farm_id"], "breed": most(d["breeds"]),
                       "birth_weight_epd": most(d["bw_epd"]),
                       "record_basis": "Laboratory OPU report (farm-scoped tag)" if d["farm_id"] else "Transfer register",
                       "also_recorded_as": "; ".join(sorted(d["also_recorded_as"])) or None,
                       "opu_sessions_recorded": n_opu, "transfers_recorded": n_et,
                       "first_record_date": d["first_seen"], "last_record_date": d["last_seen"]})


def sire_tokens(name):
    """Distinctive parts of a bull's name: numbers like 709 or 60/1 and words other than prefixes."""
    words = re.findall(r"[a-z]+|\d+(?:/\d+)?", name.casefold())
    stop = {"mr", "h", "vl", "jdh", "brc", "ncc", "et", "sexed", "rojo", "manso", "m", "gc", "of"}
    return {w for w in words if w not in stop and (len(w) > 2 or w.isdigit())}


def norm_spelling(w):
    return w.replace("wiskey", "whiskey")


sire_candidates = collections.defaultdict(set)
names = {sid: {norm_spelling(w) for w in sire_tokens(s["name"])} for sid, s in sires.items()}
for a in names:
    for b in names:
        if a < b and names[a] and names[b] and (names[a] <= names[b] or names[b] <= names[a]):
            sire_candidates[a].add(b)
            sire_candidates[b].add(a)

sire_rows = []
for sid, s in sorted(sires.items()):
    n_et = sum(1 for t in transfers if t["sire_id"] == sid)
    n_ivf = sum(1 for b in ivf_batches if b["sire_id"] == sid)
    sire_rows.append({"sire_id": sid, "name": s["name"], "breed": most(s["breeds"]), "birth_weight_epd": most(s["bw_epd"]),
                      "semen_types_used": "; ".join(k for k, _ in s["semen_types"].most_common()) or None,
                      "possibly_same_as": "; ".join(sorted(sire_candidates.get(sid, ()))) or None,
                      "transfers_recorded": n_et, "ivf_batches_recorded": n_ivf,
                      "first_record_date": s["first_seen"], "last_record_date": s["last_seen"]})

animals = []
for x in recipient_rows:
    animals.append({"animal_id": x["recipient_id"], "tag": x["tag"], "role": "Recipient", "sex": "Female", "farm_id": x["farm_id"],
                    "breed": x["breed"], "cow_or_heifer": x["cow_or_heifer"], "first_record_date": x["first_record_date"],
                    "last_record_date": x["last_record_date"]})
for x in donor_rows:
    animals.append({"animal_id": x["donor_id"], "tag": x["tag"], "role": "Donor", "sex": "Female", "farm_id": x["farm_id"],
                    "breed": x["breed"], "cow_or_heifer": None, "first_record_date": x["first_record_date"],
                    "last_record_date": x["last_record_date"]})
for x in sire_rows:
    animals.append({"animal_id": x["sire_id"], "tag": x["name"], "role": "Sire", "sex": "Male", "farm_id": None,
                    "breed": x["breed"], "cow_or_heifer": None, "first_record_date": x["first_record_date"],
                    "last_record_date": x["last_record_date"]})

farm_rows = [{"farm_id": f[0], "farm_name": f[1], "farm_type": f[2], "location": f[3] or None,
              "also_recorded_as": "; ".join(sorted(farm_seen.get(f[0], set()) - {f[1]})) or None,
              "recipients_recorded": sum(1 for x in recipient_rows if x["farm_id"] == f[0]),
              "transfers_recorded": sum(1 for t in transfers if t["farm_id"] == f[0]),
              "lab_opu_sessions_recorded": sum(1 for s in opu_sessions if s["farm_id"] == f[0]),
              "notes": f[5] or None} for f in FARMS]
client_rows = [{"client_id": c[0], "client_name": c[1], "farm_id": c[2],
                "also_recorded_as": "; ".join(sorted(client_seen.get(c[0], set()) - {c[1]})) or None,
                "transfers_recorded": sum(1 for t in transfers if t["client_id"] == c[0]), "notes": c[4] or None}
               for c in CLIENTS]

# ================================================================= Write
COLUMNS = {
    "farms": ["farm_id", "farm_name", "farm_type", "location", "also_recorded_as", "recipients_recorded", "transfers_recorded",
              "lab_opu_sessions_recorded", "notes"],
    "clients": ["client_id", "client_name", "farm_id", "also_recorded_as", "transfers_recorded", "notes"],
    "animals": ["animal_id", "tag", "role", "sex", "farm_id", "breed", "cow_or_heifer", "first_record_date", "last_record_date"],
    "recipients": ["recipient_id", "tag", "farm_id", "breed", "cow_or_heifer", "transfers_recorded", "treatment_cycles_recorded",
                   "first_record_date", "last_record_date", "notes"],
    "donors": ["donor_id", "tag", "farm_id", "breed", "birth_weight_epd", "record_basis", "also_recorded_as", "opu_sessions_recorded",
               "transfers_recorded", "first_record_date", "last_record_date"],
    "sires": ["sire_id", "name", "breed", "birth_weight_epd", "semen_types_used", "possibly_same_as", "transfers_recorded",
              "ivf_batches_recorded",
              "first_record_date", "last_record_date"],
    "opu_sessions": ["opu_session_id", "opu_date", "farm_id", "donor_tags_as_recorded", "donor_count", "record_basis", "technician",
                     "lab_session_number", "oocytes_retrieved", "transfers"],
    "opu_session_donors": ["opu_session_id", "donor_id", "donor_tag"],
    "ivf_lab_batches": ["ivf_batch_id", "opu_session_id", "batch_date", "farm_id", "donor_tags_as_recorded", "sire_id", "sire_name",
                        "semen_type", "embryologist_code", "oocytes_retrieved", "oocytes_in_maturation", "oocytes_in_culture", "cleaved",
                        "cleavage_rate", "embryos_day6", "embryos_day7", "embryos_day8", "embryos_unlabelled_column",
                        "embryos_discarded", "embryos_discarded_second_column", "embryos_preserved", "total_embryos",
                        "a_grade_embryos", "unlabelled_value_column_h"],
    "embryos": ["embryo_id", "identity_basis", "transfer_id", "donor_id", "donor_tag", "sire_id", "sire_name", "opu_session_id",
                "opu_date", "embryo_stage", "embryo_grade", "embryo_type", "cane_number", "freezing_date", "culture_media",
                "semen_type", "status"],
    "recipient_treatment_cycles": ["cycle_id", "recipient_id", "recipient_tag", "farm_id", "synchronisation_group", "start_date",
                                   "ovarian_status_at_start", "heat_observed", "heat_date", "cl_check_date", "cl_present", "cl_side",
                                   "cl_size_mm", "transferred", "et_date", "transfer_id", "transfer_link_note", "weight_kg",
                                   "donor_recorded", "donor_breed_recorded", "sire_recorded", "sire_breed_recorded",
                                   "embryos_or_straws", "embryo_number_recorded", "embryo_day", "embryo_stage", "embryo_quality",
                                   "embryo_type_recorded", "et_technician", "pregnancy_check_result_recorded", "pregnancy_status",
                                   "pregnancy_check_date", "expected_calving_date", "heat_after_et", "abort_date"],
    "recipient_treatments": ["treatment_id", "cycle_id", "recipient_id", "recipient_tag", "step", "treatment_date", "treatment"],
    "embryo_transfers": ["transfer_id", "et_number", "et_date", "synchronisation_date", "laboratory", "satellite", "customer",
                         "client_id", "client_as_recorded", "farm_id", "recipient_id", "recipient_tag", "recipient_breed",
                         "cow_or_heifer", "weight_kg", "body_condition_score", "heat_observed", "heat_day", "cl_side", "cl_size_mm",
                         "protocol", "embryo_id", "embryo_stage", "embryo_grade", "embryo_type", "cane_number", "freezing_date",
                         "culture_media", "opu_session_id", "opu_date", "donor_id", "donor_tag", "donor_breed", "sire_id", "sire_name",
                         "sire_breed", "semen_type", "et_technician", "et_assistant", "pc1_date", "pc1_result_recorded",
                         "pregnancy_status", "pc2_date", "pc2_result_recorded", "pc2_status", "pregnancy_loss",
                         "pregnancy_loss_recorded", "calving_outcome", "latest_status", "followup_conflict", "days_in_pregnancy",
                         "expected_calving_date"],
    "pregnancy_followups": ["followup_id", "transfer_id", "recipient_id", "sequence", "event", "check_label", "event_date",
                            "days_after_transfer", "result_recorded", "pregnancy_status", "detail"],
    "ai_records": ["ai_record_id", "client_id", "animal_tag", "protocol_start_date", "follicle_check_date", "follicle_status_recorded",
                   "follicle_size_mm", "inseminated", "insemination_date", "insemination_time", "sire_recorded", "technician",
                   "pregnancy_check_date", "pregnancy_result_recorded", "pregnancy_status", "body_weight_kg", "days_in_calf_recorded",
                   "days_in_pregnancy_months", "days_in_pregnancy", "notes"],
    "ai_treatments": ["ai_treatment_id", "ai_record_id", "animal_tag", "step", "treatment_date", "treatment_time", "treatment"],
    "client_orders": ["order_id", "client_id", "client_name_recorded", "summary_line", "pregnancies_required", "first_pd_reported",
                      "second_pd_reported", "remaining_reported", "status_notes", "order_terms_recorded"],
    "client_order_lines": ["order_line_id", "order_id", "client_id", "line_type", "line_number", "dam_recorded", "sire_recorded",
                           "semen_type", "quantity", "status_recorded", "pregnancies_reported", "replacements_reported",
                           "aborted_reported", "pending_reported", "embryos_in_stock", "et_date", "recipient_tag",
                           "days_in_pregnancy", "client_on_line", "transfer_id", "notes"],
    "client_pregnancy_reports": ["report_line_id", "report", "client_id", "report_date", "line_number", "et_date", "recipient_tag",
                                 "donor_recorded", "donor_breed_recorded", "sire_recorded", "client_on_line", "pc1_date",
                                 "pc1_result_recorded", "pc1_status", "pc2_date", "pc2_result_recorded", "pc2_status",
                                 "pregnancy_loss_recorded", "calving_outcome_recorded", "days_in_pregnancy", "expected_calving_date",
                                 "notes", "transfer_id", "matches_transfer_record", "differences"],
    "reported_summaries": ["summary_id", "report", "client_id", "report_date", "section", "measure", "group", "value",
                           "value_as_written", "note"],
}
DATA = {"farms": farm_rows, "clients": client_rows, "animals": animals, "recipients": recipient_rows, "donors": donor_rows,
        "sires": sire_rows, "opu_sessions": opu_sessions, "opu_session_donors": opu_session_donors, "ivf_lab_batches": ivf_batches,
        "embryos": embryos, "recipient_treatment_cycles": cycles, "recipient_treatments": treatments, "embryo_transfers": transfers,
        "pregnancy_followups": followups, "ai_records": ai, "ai_treatments": ai_steps, "client_orders": orders, "client_order_lines": order_lines,
        "client_pregnancy_reports": report_lines, "reported_summaries": summaries}


def write(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="raise")
        w.writeheader()
        for row in rows:
            w.writerow({c: ("" if row.get(c) is None else row.get(c)) for c in columns})


for name, rows in DATA.items():
    cols = COLUMNS[name]
    extra = set().union(*[r.keys() for r in rows]) - set(cols) if rows else set()
    if extra:
        cols = cols + sorted(extra)
        warnings.append(f"{name}: columns not in the declared list were appended: {sorted(extra)}")
    write(OUT / f"{name}.csv", cols, rows)

unmapped = []
coverage = []
for sh in SHEETS:
    nonempty = [r for r in range(len(T[sh])) if row_nonempty(sh, r)]
    uses = collections.Counter()
    for r in nonempty:
        how = consumed[sh].get(r + 1)
        if how is None or how.startswith("Unmapped"):
            unmapped.append({"workbook_sheet": sh, "workbook_row": r + 1, "reason": how or "Not used by any dataset",
                             "content": " | ".join(tx(sh, r, c) for c in range(len(T[sh][r])) if tx(sh, r, c))[:300]})
        uses[(how or "Not used").split(" (")[0]] += 1
    coverage.append({"sheet_number": SHEETS.index(sh) + 1, "sheet": sh, "nonempty_rows": len(nonempty),
                     "rows_used": sum(1 for r in nonempty if consumed[sh].get(r + 1) and not consumed[sh][r + 1].startswith("Unmapped")),
                     "uses": "; ".join(f"{k} x{v}" for k, v in uses.most_common())})

write(HERE / "record_sources.csv", ["dataset", "record_id", "workbook_sheet", "workbook_row"], sources)
write(HERE / "value_corrections.csv", ["dataset", "record_id", "field", "recorded_value", "output_value", "reason"], corrections)
write(HERE / "recording_conflicts.csv", ["topic", "record_id", "first_recording", "second_recording", "note"], conflicts)
write(HERE / "unmapped_rows.csv", ["workbook_sheet", "workbook_row", "reason", "content"], unmapped)
write(HERE / "sheet_coverage.csv", ["sheet_number", "sheet", "nonempty_rows", "rows_used", "uses"], coverage)

SRC_SHA256_AFTER = hashlib.sha256(SRC.read_bytes()).hexdigest()
assert SRC_SHA256_BEFORE == SRC_SHA256_AFTER, "the source workbook changed during the build"
print(f"source sha256 {SRC_SHA256_AFTER} (unchanged)")
for name, rows in DATA.items():
    print(f"{name:28} {len(rows):5}")
print(f"corrections {len(corrections)} | conflicts {len(conflicts)} | unmapped rows {len(unmapped)} | warnings {len(warnings)}")
for w_ in warnings[:40]:
    print("  WARN", w_)
