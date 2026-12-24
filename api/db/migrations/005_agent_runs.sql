-- 005 · Agent run traces (one row per pipeline run) and embedding method bookkeeping.
CREATE TABLE agent_run (
    trace_id      text PRIMARY KEY,
    tenant_id     text NOT NULL REFERENCES tenant(tenant_id),
    grievance_id  uuid REFERENCES grievance(id),
    kind          text NOT NULL,              -- intake_draft | pipeline | sla_scan
    status        text NOT NULL,              -- ok | error
    error         text,
    spans         jsonb NOT NULL,
    total_ms      real NOT NULL,
    started_at    timestamptz NOT NULL
);
CREATE INDEX agent_run_grievance_idx ON agent_run (grievance_id, started_at);
CREATE INDEX agent_run_recent_idx ON agent_run (tenant_id, started_at DESC);

-- Which method produced the stored vectors, so a change of embedding model triggers a re-embed.
ALTER TABLE grievance_history ADD COLUMN embedding_method text;
ALTER TABLE grievance ADD COLUMN embedding_method text;
