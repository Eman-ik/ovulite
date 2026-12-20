-- Make the demonstration's copy fit for a public repository (4 December 2026; 20 December: clients' contacts,
-- invitations and the names that came in after 4 December). Run on a scratch copy only.
-- Emails and phone numbers become placeholders, every password becomes the development one (set by scrub step 2),
-- sign-in links, revoked tokens and stored answers go, and the audit chain is rebuilt over the changed entries.
\set ON_ERROR_STOP 1
BEGIN;

UPDATE users SET email = username || '@example.com', phone = NULL,
       failed_login_count = 0, locked_until = NULL, must_change_password = false;

UPDATE public_inquiries SET email = 'visitor' || inquiry_id || '@example.com',
       phone = '+92300' || lpad(inquiry_id::text, 7, '0');

UPDATE clients SET contact_email = CASE WHEN contact_email IS NULL THEN NULL ELSE 'client' || client_id || '@example.com' END,
       contact_phone = CASE WHEN contact_phone IS NULL THEN NULL ELSE '+92301' || lpad(client_id::text, 7, '0') END;

-- Names typed while trying the demo that are in no published file: the clients and accounts of these ids get neutral
-- ones, in their records, in the kept client reports and in the audit trail (below). The old names are not written here.
CREATE TEMP TABLE neutral (kind text, id int, new_name text, old_name text);
INSERT INTO neutral VALUES ('client', 40, 'Riverbend Farm'), ('client', 41, 'Meadow Farms'), ('client', 42, 'Meadow Dairy'),
                           ('user', 12, 'vet_2'), ('user', 13, 'vet_3');
UPDATE neutral n SET old_name = c.name FROM clients c WHERE n.kind = 'client' AND c.client_id = n.id;
UPDATE neutral n SET old_name = u.username FROM users u WHERE n.kind = 'user' AND u.user_id = n.id;
UPDATE clients c SET name = n.new_name, also_recorded_as = NULL FROM neutral n WHERE n.kind = 'client' AND c.client_id = n.id;
UPDATE users u SET username = n.new_name, full_name = 'Veterinarian ' || right(n.new_name, 1),
       email = n.new_name || '@example.com' FROM neutral n WHERE n.kind = 'user' AND u.user_id = n.id;
UPDATE client_reports r SET scope = replace(r.scope, n.old_name, n.new_name),
       content = convert_to(replace(convert_from(r.content, 'UTF8'), n.old_name, n.new_name), 'UTF8')
  FROM neutral n WHERE n.kind = 'client' AND r.client_id = n.id AND r.format = 'csv';
UPDATE client_reports SET sha256 = encode(sha256(content), 'hex'), size_bytes = octet_length(content);

DELETE FROM organization_invitations;
DELETE FROM submission_keys;
DELETE FROM account_links;
DELETE FROM revoked_tokens;

-- The audit trail: replace addresses, then rebuild the chain from the first changed entry, as audit_chain() does.
CREATE TEMP TABLE changed AS
  SELECT audit_id, chain_seq FROM audit_events
   WHERE detail::text ~ '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'
      OR EXISTS (SELECT 1 FROM neutral n WHERE actor_label = n.old_name OR strpos(detail::text, n.old_name) > 0);
UPDATE audit_events e SET actor_label = n.new_name FROM neutral n WHERE n.kind = 'user' AND e.actor_label = n.old_name;
DO $$
DECLARE n record;
BEGIN
  FOR n IN SELECT * FROM neutral LOOP
    UPDATE audit_events SET detail = replace(detail::text, n.old_name, n.new_name)::jsonb
     WHERE audit_id IN (SELECT audit_id FROM changed) AND strpos(detail::text, n.old_name) > 0;
  END LOOP;
END $$;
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
