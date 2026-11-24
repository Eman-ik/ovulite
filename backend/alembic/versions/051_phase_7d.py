"""Phase 7d: research consent, and the audit trail's hash chain (SRS FR10.13, FR10.12; DEC-141).

* FR10.13: a client's consent to research use is recorded (`clients.research_consent`, the date it was given, who
  recorded it and a note) before their records can go into an anonymised research export.
* FR10.12: each audit entry carries `chain_seq`, the hash of the entry before it (`prev_hash`) and its own
  (`entry_hash`), set by a PostgreSQL trigger on every insert, whatever writes it. Writers are serialised by a
  transaction-level advisory lock, so two entries never take the same place in the chain. The entries already kept are
  chained in their order of `audit_id`. On another database (the tests' SQLite) only the columns are added.

Revision ID: 051_phase_7d
Revises: 050_phase_7c
"""

import sqlalchemy as sa
from alembic import op

revision = "051_phase_7d"
down_revision = "050_phase_7c"
branch_labels = None
depends_on = None

ENTRY_TEXT = """
CREATE OR REPLACE FUNCTION audit_entry_text(r audit_events) RETURNS text LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws('|', r.chain_seq::text, r.audit_id::text,
         to_char(r.occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'),
         coalesce(r.event_type, ''), coalesce(r.outcome, ''), coalesce(r.actor_user_id::text, ''),
         coalesce(r.actor_label, ''), coalesce(r.actor_role, ''), coalesce(r.organization_id::text, ''),
         coalesce(r.target_type, ''), coalesce(r.target_id, ''), coalesce(r.ip_address, ''),
         coalesce(r.user_agent, ''), coalesce(r.request_id, ''), coalesce(r.detail::text, ''), coalesce(r.message, ''))
$$
"""
CHAIN = """
CREATE OR REPLACE FUNCTION audit_chain() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE last_seq bigint; last_hash text;
BEGIN
  PERFORM pg_advisory_xact_lock(7461001);
  SELECT chain_seq, entry_hash INTO last_seq, last_hash FROM audit_events
   WHERE chain_seq IS NOT NULL ORDER BY chain_seq DESC LIMIT 1;
  NEW.chain_seq := coalesce(last_seq, 0) + 1;
  NEW.prev_hash := coalesce(last_hash, repeat('0', 64));
  NEW.entry_hash := encode(sha256(convert_to(NEW.prev_hash || '|' || audit_entry_text(NEW), 'UTF8')), 'hex');
  RETURN NEW;
END $$
"""
BACKFILL = """
DO $$
DECLARE r record; prev text := repeat('0', 64); seq bigint := 0;
BEGIN
  FOR r IN SELECT audit_id FROM audit_events ORDER BY audit_id LOOP
    seq := seq + 1;
    UPDATE audit_events SET chain_seq = seq, prev_hash = prev WHERE audit_id = r.audit_id;
    SELECT encode(sha256(convert_to(prev || '|' || audit_entry_text(a), 'UTF8')), 'hex') INTO prev
      FROM audit_events a WHERE a.audit_id = r.audit_id;
    UPDATE audit_events SET entry_hash = prev WHERE audit_id = r.audit_id;
  END LOOP;
END $$
"""


def upgrade() -> None:
    op.add_column("clients", sa.Column("research_consent", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("clients", sa.Column("research_consent_on", sa.Date()))
    op.add_column("clients", sa.Column("research_consent_note", sa.Text()))
    op.add_column("clients", sa.Column("research_consent_by_user_id", sa.Integer(), sa.ForeignKey("users.user_id")))
    op.create_check_constraint("ck_clients_research_consent_dated", "clients",
                               "CASE WHEN research_consent THEN research_consent_on IS NOT NULL ELSE TRUE END")
    op.add_column("audit_events", sa.Column("chain_seq", sa.BigInteger()))
    op.add_column("audit_events", sa.Column("prev_hash", sa.String(64)))
    op.add_column("audit_events", sa.Column("entry_hash", sa.String(64)))
    op.create_index("uq_audit_events_chain_seq", "audit_events", ["chain_seq"], unique=True)
    if op.get_bind().dialect.name == "postgresql":
        op.execute("LOCK TABLE audit_events IN EXCLUSIVE MODE")
        op.execute(ENTRY_TEXT)
        op.execute(CHAIN)
        op.execute(BACKFILL)
        op.execute("CREATE TRIGGER trg_audit_chain BEFORE INSERT ON audit_events FOR EACH ROW EXECUTE FUNCTION audit_chain()")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_audit_chain ON audit_events")
        op.execute("DROP FUNCTION IF EXISTS audit_chain()")
        op.execute("DROP FUNCTION IF EXISTS audit_entry_text(audit_events)")
    op.drop_index("uq_audit_events_chain_seq", table_name="audit_events")
    for column in ("entry_hash", "prev_hash", "chain_seq"):
        op.drop_column("audit_events", column)
    op.drop_constraint("ck_clients_research_consent_dated", "clients", type_="check")
    for column in ("research_consent_by_user_id", "research_consent_note", "research_consent_on", "research_consent"):
        op.drop_column("clients", column)
