CREATE TABLE IF NOT EXISTS payments (
    id TEXT PRIMARY KEY,
    idempotency_key TEXT UNIQUE NOT NULL,
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    currency TEXT NOT NULL CHECK (currency = 'USD'),
    rail TEXT NOT NULL CHECK (rail IN ('ACH', 'FEDWIRE', 'SWIFT')),
    beneficiary_ref TEXT NOT NULL,
    created_by TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('APPROVAL_PENDING', 'APPROVED', 'MOCK_SUBMITTED', 'MOCK_SETTLED')
    ),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS approvals (
    payment_id TEXT NOT NULL REFERENCES payments(id),
    approved_by TEXT NOT NULL,
    approved_at TEXT NOT NULL,
    PRIMARY KEY (payment_id, approved_by)
);

CREATE TABLE IF NOT EXISTS gateway_events (
    id TEXT PRIMARY KEY,
    payment_id TEXT NOT NULL REFERENCES payments(id),
    event_type TEXT NOT NULL CHECK (event_type = 'MOCK_SUBMISSION'),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS journal (
    id TEXT PRIMARY KEY,
    payment_id TEXT NOT NULL REFERENCES payments(id),
    account TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('DEBIT', 'CREDIT')),
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    created_at TEXT NOT NULL
);
