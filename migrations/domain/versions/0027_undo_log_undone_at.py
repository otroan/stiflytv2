"""An index on when a change was taken back

The mark the pages ask their route tiles with (`routes.lines_version`), and the mark kept answers are held to
(`api/kept.py`), ask for the latest time a change was taken back: without an index that read all of core.undo_log
(570,000 rows, 70–360 ms), on every page every minute. Only the rows that were taken back are in it.
"""
from alembic import op

revision = "d0027"
down_revision = "d0026"


def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS undo_log_undone_at ON core.undo_log (undone_at) WHERE undone_at IS NOT NULL")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS core.undo_log_undone_at")
