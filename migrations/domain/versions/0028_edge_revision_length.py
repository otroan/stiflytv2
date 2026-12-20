"""The length of a stretch, kept with it

Every list of areas, every report, the signs and the planner summed the true length of each stretch (on the
ellipsoid) anew on every request: ~24,600 legs for the list of areas, 5.4 s. A revision of a stretch never changes
(its line least of all), so its length is worked out once, when it is written, by the database itself: a column
generated from the line, the same sum as before. Nothing writing a revision has to know of it.
"""
from alembic import op

revision = "d0028"
down_revision = "d0027"


def upgrade() -> None:
    # Rewrites the table once (28,600 revisions, a few seconds); the trigger that keeps revisions as they were is
    # not fired by it.
    op.execute("""ALTER TABLE core.edge_revision ADD COLUMN length_m double precision
                  GENERATED ALWAYS AS (ST_Length(ST_Transform(geom, 4326)::geography)) STORED""")


def downgrade() -> None:
    op.execute("ALTER TABLE core.edge_revision DROP COLUMN length_m")
