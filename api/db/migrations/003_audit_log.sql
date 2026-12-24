-- 003 · Tamper-evident audit log (PRD sections 10.2 and 11).
-- Append-only: UPDATE and DELETE are refused. Each row stores the SHA-256 of the previous row's hash plus its own
-- content, so editing any row (e.g. directly as a superuser) breaks the chain, and verify_audit_chain() finds it.

CREATE TABLE audit_log (
    id            bigserial PRIMARY KEY,
    tenant_id     text NOT NULL REFERENCES tenant(tenant_id),
    grievance_id  uuid REFERENCES grievance(id),
    actor         text NOT NULL,                 -- 'AI_SYSTEM' or the officer / citizen id
    actor_type    text NOT NULL CHECK (actor_type IN ('AI_SYSTEM','HUMAN','CITIZEN','SYSTEM')),
    action        text NOT NULL,
    model         text,
    confidence    real,
    reasoning     text,
    rule          text,
    trace_id      text,
    payload       jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at    timestamptz NOT NULL DEFAULT now(),
    prev_hash     text NOT NULL,
    row_hash      text NOT NULL
);

CREATE INDEX audit_log_grievance_idx ON audit_log (grievance_id, id);

CREATE FUNCTION audit_row_content(a audit_log) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT concat_ws('|', a.tenant_id, a.grievance_id, a.actor, a.actor_type, a.action, a.model,
                     a.confidence, a.reasoning, a.rule, a.trace_id, a.payload::text,
                     to_char(a.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'))
$$;

CREATE FUNCTION audit_log_chain() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    last_hash text;
BEGIN
    -- serialise writers so two rows never share the same previous hash
    PERFORM pg_advisory_xact_lock(hashtext('audit_log_chain'));
    SELECT row_hash INTO last_hash FROM audit_log ORDER BY id DESC LIMIT 1;
    NEW.prev_hash := coalesce(last_hash, repeat('0', 64));
    NEW.row_hash := encode(digest(NEW.prev_hash || audit_row_content(NEW), 'sha256'), 'hex');
    RETURN NEW;
END $$;

CREATE TRIGGER audit_log_chain_trg BEFORE INSERT ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_chain();

CREATE FUNCTION audit_log_readonly() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only: % is not allowed', TG_OP;
END $$;

CREATE TRIGGER audit_log_no_update BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_readonly();
CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION audit_log_readonly();

-- Returns the first row whose hash does not match, or no rows if the whole chain is intact.
CREATE FUNCTION verify_audit_chain() RETURNS TABLE (bad_id bigint, reason text) LANGUAGE plpgsql AS $$
DECLARE
    r audit_log;
    expected_prev text := repeat('0', 64);
BEGIN
    FOR r IN SELECT * FROM audit_log ORDER BY id LOOP
        IF r.prev_hash <> expected_prev THEN
            bad_id := r.id; reason := 'prev_hash does not match the previous row'; RETURN NEXT; RETURN;
        END IF;
        IF r.row_hash <> encode(digest(r.prev_hash || audit_row_content(r), 'sha256'), 'hex') THEN
            bad_id := r.id; reason := 'row content was changed'; RETURN NEXT; RETURN;
        END IF;
        expected_prev := r.row_hash;
    END LOOP;
END $$;
