"""Indexes for the marks kept answers are held to: when an operation was taken back, and when heights were fetched

`api/kept.py` keeps heavy answers until the data changes, and asks for the latest of these each time it is asked.
"""
from alembic import op

revision = "0040"
down_revision = "0039"


def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS undo_log_undone_at ON ops.undo_log (undone_at) WHERE undone_at IS NOT NULL")
    op.execute("CREATE INDEX IF NOT EXISTS profile_fetched_at ON height.profile (fetched_at)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ops.undo_log_undone_at")
    op.execute("DROP INDEX IF EXISTS height.profile_fetched_at")
