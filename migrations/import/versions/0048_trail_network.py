"""The trail networks near the towns: a name, who looks after it, and a boundary (the feature `networks`)

What lies in one is Turrutebasen's, and is worked out as it is asked for (`ops/networks.py`): nothing of it is kept.
"""
from alembic import op

revision = "0048"
down_revision = "0047"

UP = """
CREATE TABLE ops.trail_network (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name        text NOT NULL UNIQUE,
    association text NOT NULL,
    geom        geometry(Polygon, 25833) NOT NULL,
    said_at     timestamptz NOT NULL DEFAULT now(),
    said_by     text NOT NULL
);
CREATE TRIGGER undo_log AFTER INSERT OR UPDATE OR DELETE ON ops.trail_network
    FOR EACH ROW EXECUTE FUNCTION ops.log_for_undo();
GRANT SELECT, INSERT, UPDATE, DELETE ON ops.trail_network TO stiflyt2_api;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("""
        DELETE FROM ops.undo_log WHERE tbl = 'trail_network';
        DELETE FROM access.person_feature WHERE feature = 'networks';
        DROP TABLE ops.trail_network""")
