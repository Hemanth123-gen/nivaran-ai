-- 002 · Live system tables: citizens, incidents, grievances and the action outbox (PRD section 13).

CREATE TABLE citizen (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id           text NOT NULL REFERENCES tenant(tenant_id),
    phone_hash          text NOT NULL,          -- SHA-256 of the phone number; the number itself is never stored in clear
    name_enc            bytea,                  -- field-level encrypted (key outside the database)
    phone_enc           bytea,
    preferred_language  text NOT NULL DEFAULT 'mr' CHECK (preferred_language IN ('mr','hi','en')),
    created_at          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, phone_hash)
);

CREATE TABLE incident (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id          text NOT NULL REFERENCES tenant(tenant_id),
    incident_ref       text NOT NULL,
    category_id        text NOT NULL,
    taluka             text NOT NULL,
    locality           text NOT NULL,
    first_seen         timestamptz NOT NULL DEFAULT now(),
    last_seen          timestamptz NOT NULL DEFAULT now(),
    grievance_count    integer NOT NULL DEFAULT 1,
    affected_estimate  integer NOT NULL DEFAULT 1,
    status             text NOT NULL DEFAULT 'Open' CHECK (status IN ('Open','Resolved','Closed')),
    UNIQUE (tenant_id, incident_ref),
    FOREIGN KEY (tenant_id, category_id) REFERENCES category_master(tenant_id, category_id)
);

-- Citizen-facing reference numbers: GRV-YYYY-NNNNN (FR-IN-8).
CREATE SEQUENCE grievance_ref_seq;

CREATE FUNCTION next_grievance_ref() RETURNS text LANGUAGE sql AS $$
    SELECT 'GRV-' || to_char(now(), 'YYYY') || '-' || lpad(nextval('grievance_ref_seq')::text, 5, '0')
$$;

CREATE TABLE grievance (
    id                         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                  text NOT NULL REFERENCES tenant(tenant_id),
    citizen_ref                text NOT NULL DEFAULT next_grievance_ref(),
    citizen_id                 uuid REFERENCES citizen(id),
    channel                    text NOT NULL DEFAULT 'web' CHECK (channel IN ('web','voice','whatsapp','officer')),
    original_text              text NOT NULL,
    language                   text CHECK (language IN ('mr','hi','en')),
    english_text               text,
    draft                      jsonb NOT NULL DEFAULT '{}'::jsonb,
    category_id                text,
    department_id              text,
    taluka                     text,
    locality                   text,
    latitude                   double precision,
    longitude                  double precision,
    urgency                    real CHECK (urgency BETWEEN 0 AND 1),
    affected_estimate          integer,
    priority_score             real CHECK (priority_score BETWEEN 0 AND 1),
    priority_label             text CHECK (priority_label IN ('LOW','MEDIUM','HIGH','CRITICAL')),
    classification_confidence  real CHECK (classification_confidence BETWEEN 0 AND 1),
    gate_decision              text CHECK (gate_decision IN ('ai_path','human_review')),
    gate_reason                text,
    sensitive                  boolean NOT NULL DEFAULT false,
    identity_hiding            boolean NOT NULL DEFAULT false,
    anonymous                  boolean NOT NULL DEFAULT false,
    status                     text NOT NULL DEFAULT 'Submitted'
                               CHECK (status IN ('Submitted','Under Review','Routed','In Progress','Resolved','Closed','Reopened')),
    escalated                  boolean NOT NULL DEFAULT false,
    sla_due_at                 timestamptz,
    breach_risk                real CHECK (breach_risk BETWEEN 0 AND 1),
    incident_id                uuid REFERENCES incident(id),
    embedding                  vector(384),
    version                    integer NOT NULL DEFAULT 1,     -- optimistic locking for concurrent edits
    created_at                 timestamptz NOT NULL DEFAULT now(),
    updated_at                 timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, citizen_ref),
    FOREIGN KEY (tenant_id, category_id) REFERENCES category_master(tenant_id, category_id),
    FOREIGN KEY (tenant_id, department_id) REFERENCES department(tenant_id, department_id)
);

CREATE INDEX grievance_queue_idx ON grievance (tenant_id, status, department_id);
CREATE INDEX grievance_sla_idx ON grievance (tenant_id, sla_due_at) WHERE status NOT IN ('Resolved','Closed');
CREATE INDEX grievance_dup_idx ON grievance (tenant_id, category_id, locality, created_at);
CREATE INDEX grievance_embedding_idx ON grievance USING hnsw (embedding vector_cosine_ops);

-- Outbox: side effects are written in the same transaction as the status change, then sent by a dispatcher (NFR-SC-9).
CREATE TABLE action (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id        text NOT NULL REFERENCES tenant(tenant_id),
    grievance_id     uuid REFERENCES grievance(id),
    type             text NOT NULL CHECK (type IN ('webhook','email','whatsapp','sms')),
    target           text NOT NULL,
    payload          jsonb NOT NULL,
    idempotency_key  text NOT NULL UNIQUE,
    status           text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','sent','failed','dead')),
    attempts         integer NOT NULL DEFAULT 0,
    next_attempt_at  timestamptz NOT NULL DEFAULT now(),
    last_error       text,
    created_at       timestamptz NOT NULL DEFAULT now(),
    sent_at          timestamptz
);

CREATE INDEX action_due_idx ON action (status, next_attempt_at) WHERE status IN ('pending','failed');
