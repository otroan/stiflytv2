"""What one may change: limited, for some, to areas and to the routes of associations

A person listed may be limited to some areas (their three letters) and to the
routes some associations maintain (as the routes name them, "DNT | DNT Oslo og
omegn"). None is no limit, as for everybody until now. What they may look at
is not limited. The limit is checked once for each change, from what the change
touched (`stiflyt2.scope`).
"""
from alembic import op

revision = "0036"
down_revision = "0035"


def upgrade() -> None:
    op.execute("""ALTER TABLE access.person
                  ADD COLUMN may_areas text[] CHECK (may_areas IS NULL OR cardinality(may_areas) > 0),
                  ADD COLUMN may_maintainers text[] CHECK (may_maintainers IS NULL OR cardinality(may_maintainers) > 0)""")


def downgrade() -> None:
    op.execute("ALTER TABLE access.person DROP COLUMN may_areas, DROP COLUMN may_maintainers")
