"""The places the signs of a trail network point to (the feature `networks`)

`ops.sign_place`: what a person says. A place with one name and one position, and all the words that signs have for it;
or, with `no_place`, words that are no place to come to (Rundtur). Undone as the rest of operations is.
"""
from alembic import op

revision = "0050"
down_revision = "0049"

UP = """
CREATE TABLE ops.sign_place (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    network_id  uuid NOT NULL REFERENCES ops.trail_network(id) ON DELETE CASCADE,
    name        text NOT NULL,
    main        boolean NOT NULL DEFAULT false,
    no_place    boolean NOT NULL DEFAULT false,
    words       text[] NOT NULL DEFAULT '{}',
    geom        geometry(Point, 25833),
    said_at     timestamptz NOT NULL DEFAULT now(),
    said_by     text NOT NULL,
    CHECK (NOT (no_place AND (main OR geom IS NOT NULL)))
);
CREATE UNIQUE INDEX sign_place_name ON ops.sign_place (network_id, lower(name));
CREATE TRIGGER undo_log AFTER INSERT OR UPDATE OR DELETE ON ops.sign_place
    FOR EACH ROW EXECUTE FUNCTION ops.log_for_undo();
GRANT SELECT, INSERT, UPDATE, DELETE ON ops.sign_place TO stiflyt2_api;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("""
        DELETE FROM ops.undo_log WHERE tbl = 'sign_place';
        DROP TABLE ops.sign_place""")
