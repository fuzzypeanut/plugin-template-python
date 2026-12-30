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
    correlation text,
    address text,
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

-- What the receiver sent through a mail application on request: IDs and the last answer, no content.
CREATE TABLE test_message (
    organization text NOT NULL,
    operation uuid NOT NULL,
    grant_id uuid NOT NULL,
    provider text,
    address text,
    conversation uuid,
    requests integer NOT NULL DEFAULT 1,
    result jsonb NOT NULL,
    PRIMARY KEY (organization, operation)
);
CREATE INDEX test_message_conversation ON test_message (organization, conversation);

-- Attachments that the receiver uploaded in parts: what was stated and the last answer, no content.
CREATE TABLE test_attachment (
    organization text NOT NULL,
    attachment uuid NOT NULL,
    grant_id uuid NOT NULL,
    size bigint NOT NULL,
    sha256 text NOT NULL,
    requests integer NOT NULL DEFAULT 1,
    result jsonb NOT NULL,
    PRIMARY KEY (organization, attachment)
);
