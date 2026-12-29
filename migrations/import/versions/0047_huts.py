"""The huts: of what kind each is, whose, and when it is staffed, as UT.no says it (the feature `huts`)

`ops.utno_hut`: what was read from UT.no's open pages, by its own number: every hut on its list, and for DNT's huts and
those that are places of ours what its page says. It is a copy of somebody else's: overwritten by each reading, and
in no undo log. One that is no longer on the list is kept, with since when.

`ops.hut`: what a person says. Of a place of ours: which of UT.no's huts it is (or that it is none, `number` null
with `none`), and its kind and whose it is where UT.no does not have it or is wrong. Of a hut of UT.no's: that it is
not to be a place of ours (`skip`). Undone as the rest of operations is.
"""
from alembic import op

revision = "0047"
down_revision = "0046"

UP = """
CREATE TABLE ops.utno_hut (
    number      bigint PRIMARY KEY,
    geom        geometry(Point, 25833) NOT NULL,
    kind        text NOT NULL,
    whose       text NOT NULL CHECK (whose IN ('dnt', 'statskog', 'private')),
    name        text,
    page        jsonb,
    listed_at   timestamptz NOT NULL DEFAULT now(),
    read_at     timestamptz,
    gone_at     timestamptz
);
CREATE INDEX utno_hut_geom ON ops.utno_hut USING gist (geom);

CREATE TABLE ops.hut (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    place_id    uuid UNIQUE,
    number      bigint UNIQUE,
    none        boolean NOT NULL DEFAULT false,
    skip        boolean NOT NULL DEFAULT false,
    kind        text CHECK (kind IN ('staffed', 'self_service', 'unstaffed', 'food', 'day', 'emergency', 'rental', 'closed')),
    whose       text CHECK (whose IN ('dnt', 'statskog', 'private')),
    said_at     timestamptz NOT NULL DEFAULT now(),
    said_by     text NOT NULL,
    CHECK (place_id IS NOT NULL OR (skip AND number IS NOT NULL)),
    CHECK (NOT (none AND number IS NOT NULL))
);
CREATE TRIGGER undo_log AFTER INSERT OR UPDATE OR DELETE ON ops.hut
    FOR EACH ROW EXECUTE FUNCTION ops.log_for_undo();

GRANT SELECT, INSERT, UPDATE, DELETE ON ops.hut, ops.utno_hut TO stiflyt2_api;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("""
        DELETE FROM ops.undo_log WHERE tbl = 'hut';
        DELETE FROM access.person_feature WHERE feature = 'huts';
        DROP TABLE ops.hut;
        DROP TABLE ops.utno_hut""")
