"""The signs of the trail networks, as a person says them: where they stand, what they point to, and what becomes of them

`ops.net_site`: a place signs stand at: the spot on the trail (`at`), and where the post is, if a person has said
(`post`). `ops.net_sign`: a sign there, with up to three lines (`lines`): a place on the network's list, or words of its
own. What it says now is worked out from that; what hangs there, where it is known, is kept beside it (`hangs`).
`hung_number`: the sign of the sign database it was taken over from.

On the network: whether distances are shown to the tenth of a kilometre (else as the mountains' signs, to the half), and
what is walked against what the line measures.
"""
from alembic import op

revision = "0051"
down_revision = "0050"

UP = """
ALTER TABLE ops.trail_network ADD COLUMN tenths boolean NOT NULL DEFAULT true,
    ADD COLUMN factor real NOT NULL DEFAULT 1.05 CHECK (factor BETWEEN 1 AND 1.5);

CREATE TABLE ops.net_site (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    network_id  uuid NOT NULL REFERENCES ops.trail_network(id) ON DELETE CASCADE,
    name        text NOT NULL,
    back_text   text,
    at          geometry(Point, 25833) NOT NULL,
    post        geometry(Point, 25833),
    said_at     timestamptz NOT NULL DEFAULT now(),
    said_by     text NOT NULL
);
CREATE INDEX net_site_network ON ops.net_site (network_id);

CREATE TABLE ops.net_sign (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id     uuid NOT NULL REFERENCES ops.net_site(id) ON DELETE CASCADE,
    no          integer NOT NULL,
    lines       jsonb NOT NULL DEFAULT '[]',
    direction   text CHECK (direction IN ('venstre', 'høyre', 'begge', 'ingen')),
    two_sided   boolean NOT NULL DEFAULT false,
    state       text NOT NULL DEFAULT 'unknown' CHECK (state IN ('ok', 'renew', 'remove', 'new', 'unknown')),
    hangs       jsonb,
    hung_number text UNIQUE,
    put_up      date,
    checked     date,
    to_order    boolean NOT NULL DEFAULT false,
    why         text,
    up_order    bigint,
    said_at     timestamptz NOT NULL DEFAULT now(),
    said_by     text NOT NULL
);
CREATE INDEX net_sign_site ON ops.net_sign (site_id);

CREATE TRIGGER undo_log AFTER INSERT OR UPDATE OR DELETE ON ops.net_site
    FOR EACH ROW EXECUTE FUNCTION ops.log_for_undo();
CREATE TRIGGER undo_log AFTER INSERT OR UPDATE OR DELETE ON ops.net_sign
    FOR EACH ROW EXECUTE FUNCTION ops.log_for_undo();
GRANT SELECT, INSERT, UPDATE, DELETE ON ops.net_site, ops.net_sign TO stiflyt2_api;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("""
        DELETE FROM ops.undo_log WHERE tbl IN ('net_site', 'net_sign');
        DROP TABLE ops.net_sign;
        DROP TABLE ops.net_site;
        ALTER TABLE ops.trail_network DROP COLUMN tenths, DROP COLUMN factor""")
