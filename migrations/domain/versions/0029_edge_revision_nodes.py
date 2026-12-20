"""Stretches found by the junctions they run between

Nothing let a stretch be found by its two junctions: a question for the stretch between two nodes read all the
revisions (28,600) for each node asked about. The proposals of a large area asked that for each route end beside a
place, 10.8 s of their 16 s for Jotunheimen. Revisions are only ever added, so the indexes cost little.
"""
from alembic import op

revision = "d0029"
down_revision = "d0028"


def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS edge_revision_a_node ON core.edge_revision (a_node, b_node)")
    op.execute("CREATE INDEX IF NOT EXISTS edge_revision_b_node ON core.edge_revision (b_node)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS core.edge_revision_b_node")
    op.execute("DROP INDEX IF EXISTS core.edge_revision_a_node")
