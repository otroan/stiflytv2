"""Trails without a route number: which of them are local, and not ours (the feature `unnumbered`)

Turrutebasen has some 10,000 km of trail that names DNT as its maintainer under no route number of any area. They are
listed by area for a person to look at; what is said to be a local trail is kept here, by Turrutebasen's own segment
id, so that it is not asked about again. Undone as the rest of operations is (ops.undo_log).

The feature is the editor role's; others are given it.
"""
from alembic import op

revision = "0045"
down_revision = "0044"

UP = """
CREATE TABLE ops.local_trail (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    segment_id  text NOT NULL UNIQUE,
    area        text NOT NULL,
    said_at     timestamptz NOT NULL DEFAULT now(),
    said_by     text NOT NULL
);
CREATE TRIGGER undo_log AFTER INSERT OR UPDATE OR DELETE ON ops.local_trail
    FOR EACH ROW EXECUTE FUNCTION ops.log_for_undo();
GRANT SELECT, INSERT, UPDATE, DELETE ON ops.local_trail TO stiflyt2_api;

UPDATE access.role SET features = array(SELECT DISTINCT unnest(features || '{unnumbered}') ORDER BY 1)
WHERE name = 'editor' AND NOT 'unnumbered' = ANY(features);
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("""
        UPDATE access.role SET features = array_remove(features, 'unnumbered');
        DELETE FROM access.person_feature WHERE feature = 'unnumbered';
        DROP TABLE ops.local_trail""")
