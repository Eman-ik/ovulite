-- Make the demonstration's copy fit for a public repository (4 December 2026). Run on a scratch copy only.
-- Emails and phone numbers become placeholders, every password becomes the development one (set by scrub step 2),
-- sign-in links, revoked tokens and stored answers go, and the audit chain is rebuilt over the changed entries.
\set ON_ERROR_STOP 1
BEGIN;

UPDATE users SET email = username || '@example.com', phone = NULL,
       failed_login_count = 0, locked_until = NULL, must_change_password = false;

UPDATE public_inquiries SET email = 'visitor' || inquiry_id || '@example.com',
       phone = '+92300' || lpad(inquiry_id::text, 7, '0');

DELETE FROM submission_keys;
DELETE FROM account_links;
DELETE FROM revoked_tokens;

-- The audit trail: replace addresses, then rebuild the chain from the first changed entry, as audit_chain() does.
CREATE TEMP TABLE changed AS
  SELECT audit_id, chain_seq FROM audit_events
   WHERE detail::text ~ '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}';
UPDATE audit_events SET detail = regexp_replace(detail::text, '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',
       'address-removed@example.com', 'g')::jsonb
 WHERE audit_id IN (SELECT audit_id FROM changed);

DO $$
DECLARE r audit_events; prev text; first_seq bigint;
BEGIN
  SELECT min(chain_seq) INTO first_seq FROM changed;
  IF first_seq IS NULL THEN RETURN; END IF;
  SELECT entry_hash INTO prev FROM audit_events WHERE chain_seq = first_seq - 1;
  prev := coalesce(prev, repeat('0', 64));
  FOR r IN SELECT * FROM audit_events WHERE chain_seq >= first_seq ORDER BY chain_seq LOOP
    r.prev_hash := prev;
    r.entry_hash := encode(sha256(convert_to(prev || '|' || audit_entry_text(r), 'UTF8')), 'hex');
    UPDATE audit_events SET prev_hash = r.prev_hash, entry_hash = r.entry_hash WHERE audit_id = r.audit_id;
    prev := r.entry_hash;
  END LOOP;
END $$;

COMMIT;
SELECT (SELECT count(*) FROM changed) AS audit_entries_changed, (SELECT count(*) FROM users) AS users,
       (SELECT count(*) FROM public_inquiries) AS inquiries;
