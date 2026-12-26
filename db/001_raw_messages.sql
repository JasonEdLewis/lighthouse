CREATE TABLE IF NOT EXISTS raw_messages (
    id SERIAL PRIMARY KEY,
    event_id TEXT UNIQUE NOT NULL,
    resident_id TEXT NOT NULL,
    community TEXT,
    channel TEXT,
    body TEXT NOT NULL,
    received_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);