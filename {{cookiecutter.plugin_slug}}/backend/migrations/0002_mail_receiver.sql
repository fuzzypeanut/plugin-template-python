-- The example of a provided service (fp.mail.receiver): records made from email.
CREATE TABLE mail_destination (
    organization text NOT NULL,
    destination text NOT NULL,
    open boolean NOT NULL,
    PRIMARY KEY (organization, destination)
);

CREATE TABLE mail_record (
    organization text NOT NULL,
    id uuid NOT NULL,
    destination text NOT NULL,
    test boolean NOT NULL,
    subject text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (organization, id)
);

-- One row for each delivery, kept as long as its record. The primary key makes a repeated delivery have one effect.
CREATE TABLE mail_delivery (
    organization text NOT NULL,
    caller text NOT NULL,
    delivery uuid NOT NULL,
    content_digest text NOT NULL,
    message text NOT NULL,
    route uuid NOT NULL,
    test boolean NOT NULL,
    record uuid NOT NULL,
    sender text NOT NULL,
    subject text NOT NULL,
    body text NOT NULL,
    incomplete boolean NOT NULL,
    received_at timestamptz NOT NULL,
    stored_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (organization, caller, delivery),
    FOREIGN KEY (organization, record) REFERENCES mail_record (organization, id)
);
CREATE INDEX mail_delivery_conversation ON mail_delivery (organization, caller, route, message);
CREATE INDEX mail_delivery_record ON mail_delivery (organization, record);
CREATE INDEX mail_record_newest ON mail_record (organization, created_at DESC);
