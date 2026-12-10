-- Migrations run as this plugin's migration role. The runtime role receives SELECT, INSERT,
-- UPDATE and DELETE on new tables through default privileges set at provisioning; never GRANT to
-- or name roles here, and never reference another application's database.
CREATE TABLE greeting (
    organization text NOT NULL,
    subject uuid NOT NULL,
    message text NOT NULL CHECK (char_length(message) BETWEEN 1 AND 200),
    revision bigint NOT NULL DEFAULT 1,
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (organization, subject)
);
