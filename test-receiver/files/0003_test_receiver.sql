-- TEST ONLY: the modes of the test receiver, its attempts, and the parts that it read back.
CREATE TABLE test_mode (
    organization text NOT NULL,
    destination text NOT NULL,
    config jsonb NOT NULL,
    PRIMARY KEY (organization, destination)
);

CREATE TABLE test_attempt (
    organization text NOT NULL,
    id uuid NOT NULL,
    caller text NOT NULL,
    grant_id uuid NOT NULL,
    destination text NOT NULL,
    mode text NOT NULL,
    delivery uuid,
    outcome text,
    at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (organization, id)
);

CREATE TABLE test_part (
    organization text NOT NULL,
    caller text NOT NULL,
    delivery uuid NOT NULL,
    part text NOT NULL,
    grant_id uuid NOT NULL,
    expected text,
    state text NOT NULL DEFAULT 'waiting' CHECK (state IN ('waiting', 'read', 'failed')),
    code text,
    size bigint,
    sha256 text,
    attempts integer NOT NULL DEFAULT 0,
    due_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (organization, caller, delivery, part)
);
CREATE INDEX test_part_due ON test_part (due_at) WHERE state = 'waiting';
