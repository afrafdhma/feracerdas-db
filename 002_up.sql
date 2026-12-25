BEGIN;
CREATE TABLE app_user (
 username text PRIMARY KEY,
 password_hash text NOT NULL,
 role text NOT NULL CHECK (role IN ('admin','dispatcher','kurir'))
);
CREATE TABLE session_token (
 digest bytea PRIMARY KEY,
 username text NOT NULL REFERENCES app_user ON DELETE CASCADE,
 expires timestamptz NOT NULL
);
COMMIT;
