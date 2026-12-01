"""Sign-in for an assistant: what the service keeps as its own authorization server

An assistant's client can connect by sending its person through the service's
own sign-in, instead of being handed a token (`stiflyt2/oauth.py`, ADR-007).
Four tables in `access`, beside the people and the tokens made by hand:

- `oauth_client`: a client as it describes itself at an address of its own
  (its name, and where it may send a person back to), read from there when a
  person is sent here by it and kept for an hour. Only clients whose address
  is at a host the settings name are read at all.
- `oauth_code`: what a person's "allow" hands the client, good once and for a
  few minutes, to be exchanged for tokens.
- `oauth_grant`: a connection: this person has let this client work as them at
  this endpoint. It is what is listed, and what is withdrawn.
- `oauth_token`: the short-lived token a connection works with, and the longer
  one it gets the next with. Only digests are kept, as for the tokens made by
  hand.

Unlike `access.person` and `access.token`, which only the database's owner
changes, the service itself writes these: letting a client in is something a
person does in the pages. A token of this kind is good at the endpoint it was
given for and nowhere else.
"""
from alembic import op

revision = "0031"
down_revision = "0030"

UP = r"""
CREATE TABLE access.oauth_client (
    id            text PRIMARY KEY,             -- the address of its description of itself
    name          text NOT NULL CHECK (name <> ''),
    redirect_uris text[] NOT NULL CHECK (cardinality(redirect_uris) BETWEEN 1 AND 10),
    fetched_at    timestamptz NOT NULL DEFAULT now(),
    last_used_at  timestamptz                   -- when a person last let it in
);

CREATE TABLE access.oauth_grant (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         text NOT NULL REFERENCES access.person(email) ON UPDATE CASCADE ON DELETE CASCADE,
    client_id     text NOT NULL REFERENCES access.oauth_client(id) ON DELETE CASCADE,
    client_name   text NOT NULL,                -- as it called itself when it was let in
    resource      text NOT NULL CHECK (resource IN ('/mcp', '/practice/mcp')),      -- the endpoint it is for
    created_at    timestamptz NOT NULL DEFAULT now(),
    last_used_at  timestamptz,
    revoked_at    timestamptz
);
CREATE INDEX ON access.oauth_grant (email) WHERE revoked_at IS NULL;

CREATE TABLE access.oauth_code (
    digest        text PRIMARY KEY,             -- sha256 of the code; the code itself is handed over once
    email         text NOT NULL REFERENCES access.person(email) ON UPDATE CASCADE ON DELETE CASCADE,
    client_id     text NOT NULL REFERENCES access.oauth_client(id) ON DELETE CASCADE,
    redirect_uri  text NOT NULL,
    challenge     text NOT NULL,                -- PKCE, S256: the client proves it is the one that asked
    resource      text NOT NULL CHECK (resource IN ('/mcp', '/practice/mcp')),
    expires_at    timestamptz NOT NULL,
    used_at       timestamptz,
    grant_id      bigint REFERENCES access.oauth_grant(id) ON DELETE SET NULL    -- the connection it became: withdrawn if the code comes twice
);

CREATE TABLE access.oauth_token (
    digest        text PRIMARY KEY,
    grant_id      bigint NOT NULL REFERENCES access.oauth_grant(id) ON DELETE CASCADE,
    kind          text NOT NULL CHECK (kind IN ('access', 'refresh')),
    created_at    timestamptz NOT NULL DEFAULT now(),
    expires_at    timestamptz NOT NULL,
    used_at       timestamptz                   -- a refresh token: when it was exchanged for the next
);
CREATE INDEX ON access.oauth_token (grant_id);
CREATE INDEX ON access.oauth_token (expires_at);

GRANT SELECT, INSERT, UPDATE, DELETE ON access.oauth_client, access.oauth_grant, access.oauth_code, access.oauth_token
    TO stiflyt2_api;
"""

DOWN = r"""
DROP TABLE access.oauth_token, access.oauth_code, access.oauth_grant, access.oauth_client;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
