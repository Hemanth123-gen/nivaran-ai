-- Step 10: staff accounts for sign-in, and a private tracking token per grievance.
CREATE TABLE staff_user (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id        text NOT NULL REFERENCES tenant(tenant_id),
    username         text NOT NULL UNIQUE,
    display_name     text NOT NULL,
    role             text NOT NULL CHECK (role IN ('officer','reviewer','supervisor','admin')),
    department_id    text,
    password_hash    text NOT NULL,           -- scrypt; never the password
    mfa_phone_hash   text,                    -- where the one-time code goes when OTP_DELIVERY=sms
    failed_attempts  integer NOT NULL DEFAULT 0,
    locked_until     timestamptz,
    active           boolean NOT NULL DEFAULT true,
    created_at       timestamptz NOT NULL DEFAULT now(),
    CHECK (role NOT IN ('officer','supervisor') OR department_id IS NOT NULL)
);

-- Citizens track a complaint with its reference AND this token (only its SHA-256 is stored). References are
-- sequential and easy to guess; the token is not.
ALTER TABLE grievance ADD COLUMN track_token_hash text;
