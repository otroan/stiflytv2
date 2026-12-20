"""Where the routes go, a feature of its own: `lines`

`routes` was all of changing the routes. It is now what is said about them and
their states (names, codes, who maintains them, grading, descriptions, done,
discontinued, published, the manual list), and `lines` is where they go: their
lines, stretches, ends and junctions, where places lie, and which routes there
are (made or withdrawn). So one may be let change the one and not the other.

Nobody's access changes: every role that has `routes` gets `lines`, and so does
everybody who was given `routes` by name.
"""
from alembic import op

revision = "0038"
down_revision = "0037"


def upgrade() -> None:
    op.execute("""UPDATE access.role SET features = array(SELECT DISTINCT unnest(features || '{lines}') ORDER BY 1)
                  WHERE 'routes' = ANY(features) AND NOT 'lines' = ANY(features)""")
    op.execute("""INSERT INTO access.person_feature (email, feature, given, by)
                  SELECT email, 'lines', true, 'migration 0038' FROM access.person_feature
                  WHERE feature = 'routes' AND given
                  ON CONFLICT DO NOTHING""")


def downgrade() -> None:
    op.execute("UPDATE access.role SET features = array_remove(features, 'lines')")
    op.execute("DELETE FROM access.person_feature WHERE feature = 'lines'")
