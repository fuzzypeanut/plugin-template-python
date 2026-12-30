-- The example of a used service: the chosen connection and the messages that wait for it.
CREATE TABLE connection (
    organization text PRIMARY KEY,
    grant_id uuid NOT NULL,
    provider text NOT NULL,
    destination text NOT NULL
);

CREATE TABLE outbox (
    organization text NOT NULL,
    id uuid NOT NULL,
    grant_id uuid NOT NULL,
    body text NOT NULL,
    state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued', 'accepted', 'held', 'failed', 'discarded')),
    code text,
    attempts integer NOT NULL DEFAULT 0,
    uncertain boolean NOT NULL DEFAULT false,
    sending boolean NOT NULL DEFAULT false,
    try_until timestamptz NOT NULL DEFAULT clock_timestamp() + interval '7 days',
    due_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (organization, id)
);
CREATE INDEX outbox_due ON outbox (due_at) WHERE state = 'queued';
CREATE INDEX outbox_newest ON outbox (organization, created_at DESC);
CREATE INDEX outbox_held ON outbox (organization, created_at) WHERE state = 'held';
