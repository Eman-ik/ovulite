"""The audit trail's hash chain (SRS FR10.12; Phase 7d, migration 051, DEC-141).

Every audit entry carries the hash of the entry before it and its own hash over its content, computed by the database
when the row is written (the trigger `trg_audit_chain`, PostgreSQL), whichever code path writes it. An entry changed
afterwards no longer matches its hash; one removed or slipped in breaks the chain. `verify()` recomputes every hash
with the same SQL function the trigger used, so the check cannot disagree with the writer about formatting.
"""
from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

VERIFY_SQL = text("""
    SELECT chain_seq, audit_id, prev_hash, entry_hash,
           encode(sha256(convert_to(prev_hash || '|' || audit_entry_text(a), 'UTF8')), 'hex') AS recomputed,
           lag(entry_hash) OVER (ORDER BY chain_seq) AS previous_entry,
           lag(chain_seq) OVER (ORDER BY chain_seq) AS previous_seq
    FROM audit_events a WHERE chain_seq IS NOT NULL ORDER BY chain_seq
""")


def verify(db: Session) -> dict:
    checked_at = datetime.now(timezone.utc)
    if db.get_bind().dialect.name != "postgresql":
        return {"available": False, "checked_at": checked_at,
                "reason": "The chain is kept by the PostgreSQL database; this database is not PostgreSQL."}
    rows = db.execute(VERIFY_SQL).all()
    unchained = db.execute(text("SELECT count(*) FROM audit_events WHERE chain_seq IS NULL")).scalar_one()
    problems = []
    for r in rows:
        if r.recomputed != r.entry_hash:
            problems.append({"chain_seq": r.chain_seq, "audit_id": r.audit_id,
                             "problem": "The entry was changed after it was written"})
        elif r.previous_seq is not None and (r.chain_seq != r.previous_seq + 1 or r.prev_hash != r.previous_entry):
            problems.append({"chain_seq": r.chain_seq, "audit_id": r.audit_id,
                             "problem": "An entry before it is missing or was replaced"})
    return {"available": True, "checked_at": checked_at, "entries": len(rows), "unchained": unchained,
            "problems": len(problems), "first_problems": problems[:20],
            "intact": not problems and unchained == 0,
            "note": "The first entry kept is the chain's start; an entry written without the database's trigger is "
                    "counted as unchained."}
