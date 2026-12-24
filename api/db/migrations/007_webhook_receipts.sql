-- Step 9: the mock department receiver records every webhook it accepts. The idempotency key is unique, so a
-- replayed or retried delivery is recognised and not processed twice.
CREATE TABLE webhook_receipt (
    id               bigserial PRIMARY KEY,
    webhook_id       text NOT NULL,
    idempotency_key  text NOT NULL UNIQUE,
    event            text,
    citizen_ref      text,
    payload          jsonb NOT NULL,
    signed_at        timestamptz NOT NULL,
    received_at      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX webhook_receipt_hook_idx ON webhook_receipt (webhook_id, received_at DESC);
