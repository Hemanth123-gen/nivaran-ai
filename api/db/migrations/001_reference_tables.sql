-- 001 · Tenants and the three organiser datasets (read-only reference data).
-- Every table carries tenant_id so one deployment can serve many districts or colleges (PRD NFR-SC-4).

CREATE TABLE tenant (
    tenant_id   text PRIMARY KEY,
    name        text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE department (
    tenant_id             text NOT NULL REFERENCES tenant(tenant_id),
    department_id         text NOT NULL,
    department_name       text NOT NULL,
    service_scope         text,
    jurisdiction_type     text,
    jurisdiction_mapping  text,
    contact_email_demo    text,
    contact_channel       text,
    mock_webhook_id       text,
    is_real_contact       boolean NOT NULL DEFAULT false,
    notes                 text,
    PRIMARY KEY (tenant_id, department_id)
);

CREATE TABLE category_master (
    tenant_id                  text NOT NULL REFERENCES tenant(tenant_id),
    category_id                text NOT NULL,
    category                   text NOT NULL,
    subcategory                text NOT NULL,
    responsible_department_id  text NOT NULL,
    responsible_department     text NOT NULL,
    default_assignee           text,
    sla_days                   integer NOT NULL CHECK (sla_days > 0),
    sensitive                  boolean NOT NULL,
    identity_hiding            boolean NOT NULL,
    default_priority           text NOT NULL CHECK (default_priority IN ('LOW','MEDIUM','HIGH','CRITICAL')),
    auto_resolution_allowed    boolean NOT NULL,
    policy_note                text,
    PRIMARY KEY (tenant_id, category_id),
    FOREIGN KEY (tenant_id, responsible_department_id) REFERENCES department(tenant_id, department_id)
);

-- 384 dimensions = multilingual-e5-small / paraphrase-multilingual-MiniLM (chosen in step 5).
CREATE TABLE grievance_history (
    tenant_id          text NOT NULL REFERENCES tenant(tenant_id),
    grievance_id       text NOT NULL,
    complaint_text     text NOT NULL,
    category_id        text NOT NULL,
    category           text NOT NULL,
    subcategory        text NOT NULL,
    department_id      text NOT NULL,
    taluka             text NOT NULL,
    locality           text NOT NULL,
    submission_date    date NOT NULL,
    resolution_date    date,
    status             text NOT NULL,
    resolution_text    text,
    citizen_feedback   text,
    priority           text NOT NULL,
    sla_days           integer NOT NULL,
    sensitive          boolean NOT NULL,
    identity_hiding    boolean NOT NULL,
    resolution_actor   text NOT NULL,
    ai_auto_closed     boolean NOT NULL,
    data_origin        text NOT NULL,
    resolution_days    integer GENERATED ALWAYS AS (resolution_date - submission_date) STORED,
    sla_breached       boolean GENERATED ALWAYS AS (resolution_date - submission_date > sla_days) STORED,
    embedding          vector(384),
    PRIMARY KEY (tenant_id, grievance_id),
    FOREIGN KEY (tenant_id, category_id) REFERENCES category_master(tenant_id, category_id),
    FOREIGN KEY (tenant_id, department_id) REFERENCES department(tenant_id, department_id)
);

CREATE INDEX grievance_history_cat_idx ON grievance_history (tenant_id, category_id);
CREATE INDEX grievance_history_place_idx ON grievance_history (tenant_id, taluka, locality);
CREATE INDEX grievance_history_embedding_idx ON grievance_history USING hnsw (embedding vector_cosine_ops);
