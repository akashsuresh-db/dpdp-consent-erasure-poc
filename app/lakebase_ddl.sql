-- Lakebase (Postgres) schema for DPDP Consent & Erasure POC
CREATE TABLE IF NOT EXISTS employees (
    principal_id  TEXT PRIMARY KEY,        -- employee email (identity)
    full_name     TEXT NOT NULL,
    department    TEXT,
    created_at    TIMESTAMPTZ DEFAULT now()
);

-- Append-only consent event log (immutable audit of every grant/revoke)
CREATE TABLE IF NOT EXISTS consent_log (
    id             BIGSERIAL PRIMARY KEY,
    principal_id   TEXT NOT NULL,
    purpose_code   TEXT NOT NULL,
    purpose_name   TEXT NOT NULL,
    mandatory      BOOLEAN NOT NULL DEFAULT FALSE,
    consent_status TEXT NOT NULL CHECK (consent_status IN ('granted','revoked')),
    notice_version TEXT NOT NULL DEFAULT 'v1',
    lang           TEXT NOT NULL DEFAULT 'en',
    ts             TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_consent_log_principal ON consent_log(principal_id);

-- Current consent state per (principal, purpose) - drives the UI
CREATE TABLE IF NOT EXISTS consent_state (
    principal_id  TEXT NOT NULL,
    purpose_code  TEXT NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('granted','revoked')),
    updated_at    TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (principal_id, purpose_code)
);

-- Right-to-erasure requests with approval workflow
CREATE TABLE IF NOT EXISTS erasure_request (
    id            BIGSERIAL PRIMARY KEY,
    principal_id  TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'PENDING'
                  CHECK (status IN ('PENDING','APPROVED','REJECTED','COMPLETED')),
    requested_at  TIMESTAMPTZ DEFAULT now(),
    approver      TEXT,
    decided_at    TIMESTAMPTZ,
    note          TEXT
);

-- Erasure activity log
CREATE TABLE IF NOT EXISTS erasure_log (
    id            BIGSERIAL PRIMARY KEY,
    request_id    BIGINT,
    principal_id  TEXT NOT NULL,
    action        TEXT NOT NULL,
    detail        TEXT,
    rows_affected INT DEFAULT 0,
    ts            TIMESTAMPTZ DEFAULT now()
);

-- Alerts (e.g. right-to-erasure invoked)
CREATE TABLE IF NOT EXISTS alerts (
    id            BIGSERIAL PRIMARY KEY,
    alert_type    TEXT NOT NULL,
    principal_id  TEXT,
    message       TEXT NOT NULL,
    severity      TEXT NOT NULL DEFAULT 'INFO',
    acknowledged  BOOLEAN DEFAULT FALSE,
    ts            TIMESTAMPTZ DEFAULT now()
);
