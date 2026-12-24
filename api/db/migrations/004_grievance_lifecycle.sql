-- 004 · Lifecycle timestamps and assignee (step 3).
ALTER TABLE grievance
    ADD COLUMN assignee     text,
    ADD COLUMN resolved_at  timestamptz,
    ADD COLUMN closed_at    timestamptz;

-- Finds resolved cases to auto-close after 7 days without a dispute.
CREATE INDEX grievance_resolved_idx ON grievance (tenant_id, resolved_at) WHERE status = 'Resolved';
